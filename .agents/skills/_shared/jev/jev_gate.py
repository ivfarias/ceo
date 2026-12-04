#!/usr/bin/env python3
"""Generic Jev gate: one (state, questions) call per item, banded verdicts.

    jev_gate.py --gate GATE.json --items ITEMS.json --out OUT.json [--shadow] [--key KEY] [--key-file PATH]

GATE.json  {"questions": {qid: {type, instructions, criteria?}},
            "policy": {"noul_band": [0.35, 0.65], "choice_confidence": 0.8,
                       "flag_choices": {qid: [label, ...]}}}
ITEMS.json [{"id": str, "state": str | object}, ...]
OUT.json   {"verdict": clean|flag|escalate, "jev": ok|dead, "shadow": bool,
            "items": [{"id", "verdict", "answers", "reason"}], "usage", "wall_ms"}

Code owns the policy, Jev owns the judgment. A noul below the band is
clean, above it is flag, inside it escalates. A choice below the confidence
gate escalates; otherwise its label is flag when listed in `flag_choices`,
clean when not. Dead Jev (error, missing key) escalates every item and never
clears anything. Exit 0 clean, 3 flag, 5 escalate; `--shadow` logs the same
result and always exits 0, for gates still earning their replay evidence.
"""
import argparse
import json
import os
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import jev_client as jev  # noqa: E402

DEFAULT_POLICY = {"noul_band": [0.35, 0.65], "choice_confidence": 0.8, "flag_choices": {}}
EXIT = {"clean": 0, "flag": 3, "escalate": 5}
RANK = {"clean": 0, "escalate": 1, "flag": 2}


def policy_of(gate):
    policy = {**DEFAULT_POLICY, **(gate.get("policy") or {})}
    # labels each choice question defines, so an answer outside them escalates
    policy["criteria"] = {qid: list(q.get("criteria") or [])
                          for qid, q in (gate.get("questions") or {}).items() if q.get("type") == "choice"}
    return policy


def decide(answers, policy, expected=None):
    """Return (verdict, reasons) for one item's answers under the policy.
    Anything the policy cannot read (no answers, missing fields, an unknown
    label) escalates: a malformed answer never clears a gate. With `expected`
    (the gate's declared questions) every declared id must answer with its
    declared type and no extra ids may appear, so a partial or type-swapped
    response cannot clear either."""
    low, high = policy["noul_band"]
    verdicts, reasons = [], []
    answers = answers or {}
    if expected is not None:
        missing = sorted(set(expected) - set(answers))
        extra = sorted(set(answers) - set(expected))
        for qid in missing:
            verdicts.append("escalate"); reasons.append(f"{qid}: missing from response -> escalate")
        for qid in extra:
            verdicts.append("escalate"); reasons.append(f"{qid}: unexpected id in response -> escalate")
    for qid, answer in answers.items():
        kind = answer.get("type")
        if expected is not None and qid in expected and expected[qid].get("type") != kind:
            verdicts.append("escalate")
            reasons.append(f"{qid}: answer type {kind!r} != declared {expected[qid].get('type')!r} -> escalate")
            continue
        try:
            if kind == "noul":
                p = float(answer["noul"])
                v = "clean" if p < low else "flag" if p > high else "escalate"
                reasons.append(f"{qid}: noul={p:.2f} -> {v}")
            elif kind == "choice":
                conf, label = float(answer["confidence"]), answer["choice"]
                known = set(policy["flag_choices"].get(qid, [])) | set(policy.get("criteria", {}).get(qid, []))
                if conf < policy["choice_confidence"] or label is None:
                    v = "escalate"
                elif label in policy["flag_choices"].get(qid, []):
                    v = "flag"
                elif known and label not in known:
                    v = "escalate"
                else:
                    v = "clean"
                reasons.append(f"{qid}: choice={label} conf={conf:.2f} -> {v}")
            else:  # ceiling: score answers escalate until a gate needs them
                v = "escalate"
                reasons.append(f"{qid}: unsupported answer type {kind!r} -> escalate")
        except (KeyError, TypeError, ValueError) as exc:
            v = "escalate"
            reasons.append(f"{qid}: malformed answer ({exc.__class__.__name__}) -> escalate")
        verdicts.append(v)
    if not verdicts:
        return "escalate", ["no answers -> escalate"]
    return max(verdicts, key=RANK.get), reasons


def run_gate(gate, items, *, api_key, transport=None):
    started = time.monotonic()
    policy = policy_of(gate)
    questions = gate["questions"]
    out = {"verdict": "clean", "jev": "ok", "items": [], "usage": None}
    if not items:
        out["wall_ms"] = 0
        return out
    responses, error = [None] * len(items), None
    if not api_key:
        error = "TYPESAFE_API_KEY unavailable"
    else:
        try:
            responses, out["usage"] = jev.evaluate_many(
                [(item["state"], questions) for item in items],
                api_key=api_key, transport=transport)
        except jev.JevError as exc:  # per-item degrade: answered items still count
            error = str(exc)
            responses = list(getattr(exc, "responses", None) or responses)
            out["usage"] = getattr(exc, "usage", None)
    for item, response in zip(items, responses):
        if response is None:
            out["items"].append({"id": item["id"], "verdict": "escalate", "answers": {},
                                 "reason": [f"jev dead: {error}"]})
            continue
        verdict, reasons = decide(response.get("answers"), policy, expected=questions)
        out["items"].append({"id": item["id"], "verdict": verdict,
                             "answers": response.get("answers") or {}, "reason": reasons})
    if error:
        out["error"] = error
        out["jev"] = "dead" if all(r is None for r in responses) else "degraded"
    out["verdict"] = max((i["verdict"] for i in out["items"]), key=RANK.get)
    out["wall_ms"] = round((time.monotonic() - started) * 1000)
    return out


def resolve_key(explicit, key_file):
    """The live key: --key, then TYPESAFE_API_KEY, then --key-file, then the
    nearest `.env` walk. An unusable --key-file (missing or holding no key)
    prints one stderr line naming the path and exits 2 before any call."""
    if explicit or os.environ.get(jev.KEY_NAME):
        return jev.resolve_key(explicit)
    if key_file:
        value = jev._dotenv_value(key_file)
        if not value:
            print(f"jev_gate: --key-file holds no {jev.KEY_NAME} (or is missing): {key_file}", file=sys.stderr)
            sys.exit(2)
        return value
    return jev.resolve_key(None)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--gate", required=True)
    ap.add_argument("--items", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--shadow", action="store_true")
    ap.add_argument("--key", default=None, help="overrides TYPESAFE_API_KEY / .env lookup")
    ap.add_argument("--key-file", default=None,
                    help="reads TYPESAFE_API_KEY from this .env-style file; env and --key win")
    args = ap.parse_args(argv)
    gate = json.loads(Path(args.gate).read_text())
    items = json.loads(Path(args.items).read_text())
    out = run_gate(gate, items, api_key=resolve_key(args.key, args.key_file))
    out["shadow"] = args.shadow
    out["gate"] = Path(args.gate).stem
    Path(args.out).parent.mkdir(parents=True, exist_ok=True)
    Path(args.out).write_text(json.dumps(out, indent=2) + "\n")
    print(f"{out['gate']}: {out['verdict']} (jev {out['jev']}, {len(items)} items, {out['wall_ms']} ms)",
          file=sys.stderr)
    return 0 if args.shadow else EXIT[out["verdict"]]


if __name__ == "__main__":
    raise SystemExit(main())

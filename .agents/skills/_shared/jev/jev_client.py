#!/usr/bin/env python3
"""Vendored Jev (TypeSafe System One) client — stdlib only, no SDK.

The shared workflow uses this module with its sibling gate script. It
pins the model to ``jev-1.13.0``.

One call asks every typed question against the same state and returns
Choice / Score / Noul answers in parallel. The transport is injectable so
unit tests never touch the network; a live failure raises JevError and the
calling procedure decides its fallback (never a silent guess).

    python3 jev_client.py --check    # live smoke: one Noul, latency + usage
"""
import concurrent.futures as cf
import json
import os
import sys
import time
import urllib.error
import urllib.request

API_URL = "https://api.typesafe.ai/v1/systemone"
MODEL = "jev-1.13.0"
TIMEOUT = 30
KEY_NAME = "TYPESAFE_API_KEY"  # the one secret these scripts ever read
# Floor for the single retry backoff when the server names no wait.
# Docs (API reference: handling rate limits) say to back off and retry
# after a short delay on 429/529; SDKs do this by default.
BACKOFF_FLOOR_MS = 1000


class JevError(RuntimeError):
    """A call that produced no usable answers (auth, HTTP, shape)."""


def noul(instructions, criteria=None):
    question = {"type": "noul", "instructions": instructions}
    if criteria is not None:
        question["criteria"] = criteria
    return question


def choice(instructions, criteria):
    return {"type": "choice", "instructions": instructions, "criteria": criteria}


def score(instructions, criteria):
    return {"type": "score", "instructions": instructions, "criteria": criteria}


def _dotenv_value(path):
    """The key's value from one `.env` file, or None.

    Minimal `KEY=VALUE` parsing (optional `export ` prefix, single or
    double quotes, `#` comments, surrounding whitespace). Anything
    unreadable or malformed reads as absent, never an error — and the
    value is only ever returned in memory, never printed or logged.
    """
    try:
        with open(path, encoding="utf-8") as f:
            lines = f.read().splitlines()
    except (OSError, ValueError):
        return None
    for line in lines:
        text = line.strip()
        if not text or text.startswith("#") or "=" not in text:
            continue
        name, _, value = text.partition("=")
        name = name.strip()
        if name.startswith("export "):
            name = name[len("export "):].strip()
        if name != KEY_NAME:
            continue
        value = value.strip()
        if len(value) >= 2 and value[0] == value[-1] and value[0] in ("'", '"'):
            value = value[1:-1]
        return value or None
    return None


def _dotenv_search_dirs():
    """Where to look for a `.env`, nearest first: the working directory
    walking up, then this script's own directory walking up (so a checkout
    of the skill always finds its repo's `.env`). Yields candidate paths."""
    seen = set()
    for base in (os.getcwd(), os.path.dirname(os.path.abspath(__file__))):
        directory = os.path.abspath(base)
        while True:
            candidate = os.path.join(directory, ".env")
            if candidate not in seen:
                seen.add(candidate)
                yield candidate
            parent = os.path.dirname(directory)
            if parent == directory:
                break
            directory = parent


def resolve_key(explicit=None):
    """The live key: explicit argument first, then the environment, then
    the nearest `.env` holding TYPESAFE_API_KEY. None when nowhere set."""
    if explicit:
        return explicit
    env_key = os.environ.get(KEY_NAME)
    if env_key:
        return env_key
    for candidate in _dotenv_search_dirs():
        value = _dotenv_value(candidate)
        if value:
            return value
    return None


def _http_transport(url, headers, body, timeout):
    req = urllib.request.Request(url, data=body, headers=headers, method="POST")
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return resp.status, resp.read().decode("utf-8")
    except urllib.error.HTTPError as exc:
        return exc.code, exc.read().decode("utf-8", "replace")


def _send(state, questions, *, transport, api_key, model, timeout):
    """One HTTP attempt -> (status, text). Transport death is JevError."""
    key = resolve_key(api_key)
    if not key:
        raise JevError("TYPESAFE_API_KEY is absent (environment and .env) — refusing a live call")
    body = json.dumps({"state": state, "model": model,
                       "questions": questions}).encode("utf-8")
    headers = {"Authorization": f"Bearer {key}",
               "Content-Type": "application/json"}
    try:
        return (transport or _http_transport)(API_URL, headers, body, timeout)
    except OSError as exc:
        raise JevError(f"transport failure: {exc}") from exc


def _parse(text, status):
    """Raw body -> response dict; HTTP/shape failures are JevError."""
    if status != 200:
        raise JevError(f"HTTP {status}: {text[:300]}")
    try:
        data = json.loads(text)
    except ValueError as exc:
        raise JevError(f"malformed response: {exc}") from exc
    if not isinstance(data, dict) \
            or not isinstance(data.get("answers"), dict):
        raise JevError(f"response carries no answers: {text[:300]}")
    return data


def evaluate(state, questions, *, transport=None, api_key=None, model=MODEL,
             timeout=TIMEOUT):
    """POST one System One evaluation; return the raw response dict."""
    status, text = _send(state, questions, transport=transport,
                         api_key=api_key, model=model, timeout=timeout)
    return _parse(text, status)


def _retry_after_ms(text):
    """Server's requested wait — 0 when the body names none."""
    try:
        data = json.loads(text)
    except ValueError:
        return 0
    if not isinstance(data, dict):
        return 0
    value = data.get("retry_after_ms")
    if value is None and isinstance(data.get("error"), dict):
        value = data["error"].get("retry_after_ms")
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return 0
    return max(0, int(value))


def evaluate_many(items, *, max_workers=8, timeout=TIMEOUT, api_key=None,
                  model=MODEL, transport=None):
    """One call per (state, questions) item over stdlib threads, in input
    order. 429/529 waits the server's retry_after_ms (or a 1s floor) and
    retries ONCE (400/401/404/422 never retry); any item failure raises JevError naming the item index. Returns
    ([per-item response dicts], summed usage). `max_workers=8` is the only
    value with live evidence.
    """
    items = list(items)
    responses = [None] * len(items)
    failures = [None] * len(items)
    attempts = [0] * len(items)

    def one(index):
        state, questions = items[index]
        try:
            attempts[index] += 1
            status, text = _send(state, questions, transport=transport,
                                 api_key=api_key, model=model,
                                 timeout=timeout)
            if status in (429, 529):
                delay_ms = max(_retry_after_ms(text), BACKOFF_FLOOR_MS)
                time.sleep(delay_ms / 1000.0)
                attempts[index] += 1
                status, text = _send(state, questions, transport=transport,
                                     api_key=api_key, model=model,
                                     timeout=timeout)
            responses[index] = _parse(text, status)
        except JevError as exc:
            failures[index] = exc

    with cf.ThreadPoolExecutor(max_workers=max_workers) as pool:
        list(pool.map(one, range(len(items))))
    usage = {"input_tokens": 0, "output_tokens": 0,
             "calls": sum(attempts), "model": None}
    for response in responses:
        if response is None:
            continue
        part = response.get("usage") or {}
        usage["input_tokens"] += part.get("input_tokens") or 0
        usage["output_tokens"] += part.get("output_tokens") or 0
        if usage["model"] is None:
            usage["model"] = response.get("model")
    for index, exc in enumerate(failures):
        if exc is not None:
            err = JevError(f"item {index}: {exc}")
            err.item_index = index
            err.responses = responses
            err.failures = failures
            err.attempts = list(attempts)
            err.usage = dict(usage)
            raise err from exc
    return responses, usage


def check():
    started = time.monotonic()
    data = evaluate("ping", {"ok": noul("This state says ping.")})
    latency_ms = int((time.monotonic() - started) * 1000)
    print(json.dumps({"latency_ms": latency_ms,
                      "ok": data["answers"]["ok"],
                      "usage": data.get("usage")}, ensure_ascii=False))
    value = data["answers"]["ok"].get("noul")
    return 0 if isinstance(value, (int, float)) else 1


def main(argv=None):
    argv = sys.argv[1:] if argv is None else list(argv)
    if argv != ["--check"]:
        print("usage: jev_client.py [--check]", file=sys.stderr)
        return 2
    try:
        return check()
    except JevError as exc:
        print(f"jev unavailable: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())

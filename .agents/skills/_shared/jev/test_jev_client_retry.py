"""Jev client retries rate/overload responses with backoff (docs: API reference)."""
import importlib.util
import json
from pathlib import Path
import unittest
from unittest.mock import patch

SCRIPT = Path(__file__).resolve().parent / "jev_client.py"
SPEC = importlib.util.spec_from_file_location("skill_jev_client_retry", SCRIPT)
MODULE = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(MODULE)


def ok_payload():
    return 200, json.dumps({"model": "jev-1.13.0",
                            "answers": {"judgment": {"type": "noul", "noul": 0.1}},
                            "usage": {"input_tokens": 10, "output_tokens": 2}})


class RetryTest(unittest.TestCase):
    def test_retries_overloaded_once_then_succeeds(self):
        calls = []

        def transport(url, headers, body, timeout):
            calls.append(body)
            if len(calls) == 1:
                return 529, json.dumps({"error": "overloaded"})
            return ok_payload()

        with patch.object(MODULE.time, "sleep") as slept:
            responses, usage = MODULE.evaluate_many(
                [({"proposal": "P", "test": "T"},
                  {"judgment": MODULE.noul("Is `test` at risk from `proposal`?")})],
                api_key="fake-key", transport=transport)
        self.assertEqual(len(responses), 1)
        self.assertEqual(usage["calls"], 2)
        slept.assert_called_once()

    def test_rate_limit_without_server_delay_still_backs_off(self):
        def transport(url, headers, body, timeout):
            if not hasattr(transport, "n"):
                transport.n = 0
            transport.n += 1
            if transport.n == 1:
                return 429, "slow down"
            return ok_payload()

        with patch.object(MODULE.time, "sleep") as slept:
            MODULE.evaluate_many(
                [({"proposal": "P", "test": "T"},
                  {"judgment": MODULE.noul("Is `test` at risk from `proposal`?")})],
                api_key="fake-key", transport=transport)
        (delay,), _ = slept.call_args
        self.assertGreaterEqual(delay, 1.0)

    def test_client_error_never_retries(self):
        def transport(url, headers, body, timeout):
            return 400, json.dumps({"error": "bad question"})

        with self.assertRaises(MODULE.JevError):
            MODULE.evaluate_many(
                [({"proposal": "P", "test": "T"},
                  {"judgment": MODULE.noul("Is `test` at risk from `proposal`?")})],
                api_key="fake-key", transport=transport)


if __name__ == "__main__":
    unittest.main()

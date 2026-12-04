"""The key resolves from argument, environment, or the nearest `.env` — never an error to be missing."""
import importlib.util
import os
from pathlib import Path
import unittest
from unittest.mock import patch


SCRIPT = Path(__file__).resolve().parent / "jev_client.py"
SPEC = importlib.util.spec_from_file_location("jev_client_dotenv", SCRIPT)
MODULE = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(MODULE)


def write_env(directory, body):
    path = Path(directory) / ".env"
    path.write_text(body, encoding="utf-8")
    return str(path)


class DotenvValueTest(unittest.TestCase):
    def test_plain_quoted_and_export_forms(self):
        import tempfile
        with tempfile.TemporaryDirectory() as tmp:
            self.assertEqual(
                MODULE._dotenv_value(write_env(tmp, "TYPESAFE_API_KEY=abc123\n")), "abc123")
            self.assertEqual(
                MODULE._dotenv_value(write_env(tmp, 'TYPESAFE_API_KEY="abc123"\n')), "abc123")
            self.assertEqual(
                MODULE._dotenv_value(write_env(tmp, "TYPESAFE_API_KEY='abc123'\n")), "abc123")
            self.assertEqual(
                MODULE._dotenv_value(write_env(tmp, "export TYPESAFE_API_KEY=abc123\n")), "abc123")
            self.assertEqual(
                MODULE._dotenv_value(
                    write_env(tmp, "# comment\nOTHER=1\nTYPESAFE_API_KEY=with=equals\n")), "with=equals")

    def test_missing_key_or_file_reads_as_absent(self):
        import tempfile
        with tempfile.TemporaryDirectory() as tmp:
            self.assertIsNone(MODULE._dotenv_value(write_env(tmp, "OTHER=1\n")))
            self.assertIsNone(MODULE._dotenv_value(write_env(tmp, "TYPESAFE_API_KEY=\n")))
            self.assertIsNone(MODULE._dotenv_value(write_env(tmp, "# only a comment\n")))
            self.assertIsNone(MODULE._dotenv_value(os.path.join(tmp, "no-such-file")))


class ResolveKeyTest(unittest.TestCase):
    def test_precedence_is_argument_then_environment_then_dotenv(self):
        import tempfile
        with tempfile.TemporaryDirectory() as tmp:
            dotenv = write_env(tmp, "TYPESAFE_API_KEY=file-key\n")
            with patch.object(MODULE, "_dotenv_search_dirs", return_value=[dotenv]):
                with patch.dict(os.environ, {}, clear=True):
                    self.assertEqual(MODULE.resolve_key(), "file-key")
                with patch.dict(os.environ, {"TYPESAFE_API_KEY": "env-key"}, clear=True):
                    self.assertEqual(MODULE.resolve_key(), "env-key")
                    self.assertEqual(MODULE.resolve_key("arg-key"), "arg-key")
                with patch.dict(os.environ, {}, clear=True):
                    self.assertEqual(MODULE.resolve_key("arg-key"), "arg-key")

    def test_nothing_anywhere_resolves_to_none_without_raising(self):
        with patch.object(MODULE, "_dotenv_search_dirs", return_value=["/no/such/.env"]):
            with patch.dict(os.environ, {}, clear=True):
                self.assertIsNone(MODULE.resolve_key())

    def test_walk_finds_the_env_above_the_working_directory(self):
        import tempfile
        with tempfile.TemporaryDirectory() as tmp:
            write_env(tmp, "TYPESAFE_API_KEY=walk-key\n")
            deep = Path(tmp) / "a" / "b"
            deep.mkdir(parents=True)
            previous = os.getcwd()
            os.chdir(deep)
            try:
                with patch.dict(os.environ, {}, clear=True):
                    self.assertEqual(MODULE.resolve_key(), "walk-key")
            finally:
                os.chdir(previous)


if __name__ == "__main__":
    unittest.main()

"""Offline CLI contract regressions. No model or network connection is used."""

import contextlib
import datetime
import hashlib
import importlib.machinery
import importlib.util
import io
import json
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest import mock


CLI_PATH = Path(__file__).resolve().parents[1] / "cli" / "jev"


class CliReceiptTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        env = mock.patch.dict(os.environ, {"JEV_RECEIPTS": self.temp.name})
        env.start()
        self.addCleanup(env.stop)
        forbidden = os.environ.pop("JEV_FORBIDDEN_FILE", None)
        if forbidden is not None:
            self.addCleanup(os.environ.__setitem__, "JEV_FORBIDDEN_FILE", forbidden)
        loader = importlib.machinery.SourceFileLoader("jev_cli_test", str(CLI_PATH))
        spec = importlib.util.spec_from_loader(loader.name, loader)
        self.cli = importlib.util.module_from_spec(spec)
        loader.exec_module(self.cli)
        network = mock.patch.object(
            self.cli.urllib.request, "urlopen",
            side_effect=AssertionError("Network access is forbidden in this test"),
        )
        network.start()
        self.addCleanup(network.stop)

    def invoke(self, args):
        stdout, stderr = io.StringIO(), io.StringIO()
        with mock.patch.object(sys, "argv", ["jev", *args]):
            with contextlib.redirect_stdout(stdout), contextlib.redirect_stderr(stderr):
                try:
                    self.cli.main()
                except SystemExit as error:
                    return error.code, stdout.getvalue(), stderr.getvalue()
        return 0, stdout.getvalue(), stderr.getvalue()

    def test_same_second_receipts_preserve_both_calls(self):
        fixed = datetime.datetime(2026, 12, 30, 12, 0, 0, tzinfo=datetime.timezone.utc)
        with mock.patch.object(self.cli.datetime, "datetime") as clock:
            clock.now.return_value = fixed
            first = self.cli._receipt("verify", {"id": "first"}, {"verdict": "yes"})
            first_bytes = Path(first["path"]).read_bytes()
            second = self.cli._receipt("verify", {"id": "second"}, {"verdict": "no"})
        self.assertNotEqual(first["path"], second["path"])
        self.assertEqual(Path(first["path"]).read_bytes(), first_bytes)
        for receipt, expected_id in [(first, "first"), (second, "second")]:
            payload = Path(receipt["path"]).read_bytes()
            self.assertEqual(hashlib.sha256(payload).hexdigest(), receipt["sha256"])
            self.assertEqual(json.loads(payload)["request"]["id"], expected_id)

    def test_json_transport_error_returns_failure(self):
        with mock.patch.object(self.cli, "_get", return_value={"error": "offline-test"}):
            code, stdout, _ = self.invoke(["--json", "health"])
        self.assertEqual(code, 1)
        self.assertEqual(json.loads(stdout)["error"], "offline-test")

    def test_text_transport_error_returns_failure(self):
        with mock.patch.object(self.cli, "_get", return_value={"error": "offline-test"}):
            code, _, stderr = self.invoke(["health"])
        self.assertEqual(code, 1)
        self.assertIn("offline-test", stderr)

    def assert_policy_fail(self, as_json, hard):
        args = (["--json"] if as_json else []) + [
            "enforce", "--action", "send an email" if hard else "inspect a local receipt"
        ]
        with mock.patch.object(self.cli, "_verify_call", return_value={"verdict": "no"}) as verify:
            code, stdout, _ = self.invoke(args)
        self.assertEqual(code, 2)
        if hard:
            verify.assert_not_called()
        else:
            verify.assert_called_once()
        if as_json:
            result = json.loads(stdout)
            self.assertEqual(result["gate"], "FAIL")
            self.assertTrue(Path(result["receipt"]["path"]).is_file())
        else:
            self.assertIn('gate: "FAIL"', stdout)
        self.assertEqual(len(list(Path(self.temp.name).glob("*.json"))), 1)

    def test_json_hard_policy_failure_returns_failure(self):
        self.assert_policy_fail(True, True)

    def test_text_hard_policy_failure_returns_failure(self):
        self.assert_policy_fail(False, True)

    def test_json_model_policy_failure_returns_failure(self):
        self.assert_policy_fail(True, False)

    def test_text_model_policy_failure_returns_failure(self):
        self.assert_policy_fail(False, False)

    def test_allowed_action_preserves_success_and_receipt(self):
        with mock.patch.object(self.cli, "_verify_call", return_value={"verdict": "yes"}):
            code, stdout, _ = self.invoke(["--json", "enforce", "--action", "inspect a local receipt"])
        self.assertEqual(code, 0)
        result = json.loads(stdout)
        self.assertEqual(result["gate"], "PASS")
        receipt = result["receipt"]
        raw = Path(receipt["path"]).read_bytes()
        self.assertEqual(hashlib.sha256(raw).hexdigest(), receipt["sha256"])


if __name__ == "__main__":
    unittest.main()

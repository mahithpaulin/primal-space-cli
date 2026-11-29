import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from primal.terminal import run_command, safe_environment, terminal_payload


class TerminalPayloadTest(unittest.TestCase):
    def test_disabled_payload(self):
        self.assertEqual(terminal_payload({}), {"enabled": False})
        self.assertEqual(terminal_payload({"terminal_enabled": False}), {"enabled": False})

    def test_enabled_payload_describes_shell_and_host(self):
        payload = terminal_payload({"terminal_enabled": True})
        self.assertTrue(payload["enabled"])
        self.assertTrue(payload["shell"])
        self.assertTrue(payload["host"])

    def test_safe_environment_strips_primal_secrets(self):
        os.environ["PRIMAL_TEST_SECRET"] = "value"
        try:
            env = safe_environment()
            self.assertNotIn("PRIMAL_TEST_SECRET", env)
        finally:
            os.environ.pop("PRIMAL_TEST_SECRET", None)


class TerminalExecutionTest(unittest.TestCase):
    def test_command_captures_output_and_exit_code(self):
        result = run_command("printf 'hello'")
        self.assertEqual(result["status"], "completed")
        self.assertEqual(result["output"], "hello")
        self.assertEqual(result["exit_code"], 0)

    def test_failing_command_reports_failure(self):
        result = run_command("exit 3")
        self.assertEqual(result["status"], "failed")
        self.assertEqual(result["exit_code"], 3)

    def test_stderr_is_included(self):
        result = run_command("printf 'oops' >&2")
        self.assertIn("oops", result["output"])

    def test_timeout_is_reported(self):
        result = run_command("sleep 2", timeout=1)
        self.assertEqual(result["status"], "failed")
        self.assertEqual(result["error"], "terminal_timeout")


if __name__ == "__main__":
    unittest.main()

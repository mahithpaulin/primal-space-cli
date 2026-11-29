import os
import sys
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from primal import supervisor


class SupervisorPolicyTest(unittest.TestCase):
    def test_worker_runs_only_when_compute_is_allowed(self):
        base = {
            "device_id": "device",
            "token": "token",
            "compute_enabled": True,
            "compute_mode": "lend",
        }
        self.assertTrue(supervisor.worker_should_run(base))
        self.assertFalse(supervisor.worker_should_run({**base, "compute_enabled": False}))
        self.assertFalse(supervisor.worker_should_run({**base, "compute_mode": "off"}))
        self.assertFalse(supervisor.worker_should_run({**base, "worker_paused": True}))
        self.assertFalse(supervisor.worker_should_run({**base, "device_id": "", "token": ""}))

    def test_ensure_daemons_skips_unregistered_devices(self):
        with mock.patch.object(supervisor, "load_config", return_value={"device_id": "", "token": ""}):
            self.assertEqual(supervisor.ensure_daemons(), [])

    def test_ensure_daemons_restarts_missing_daemons(self):
        config = {
            "device_id": "device",
            "token": "token",
            "compute_enabled": True,
            "compute_mode": "lend",
        }
        with mock.patch.object(supervisor, "load_config", return_value=config):
            with mock.patch.object(supervisor, "running_pid", side_effect=lambda name: None):
                with mock.patch.object(supervisor, "start_daemon", side_effect=lambda name, argv: 42) as starter:
                    actions = supervisor.ensure_daemons()
        self.assertEqual(len(actions), 2)
        self.assertEqual(starter.call_count, 2)

    def test_ensure_daemons_keeps_running_daemons(self):
        config = {
            "device_id": "device",
            "token": "token",
            "compute_enabled": True,
            "compute_mode": "lend",
        }
        with mock.patch.object(supervisor, "load_config", return_value=config):
            with mock.patch.object(supervisor, "running_pid", return_value=7):
                with mock.patch.object(supervisor, "start_daemon") as starter:
                    self.assertEqual(supervisor.ensure_daemons(), [])
        starter.assert_not_called()


if __name__ == "__main__":
    unittest.main()

import subprocess
import unittest
from unittest.mock import MagicMock, patch

from abm.env import ToolStatus, check_node_env
from abm.process import stop_process_tree


class ProcessTests(unittest.TestCase):
    def test_already_exited_returns_true(self):
        proc = MagicMock()
        proc.poll.return_value = 0
        self.assertTrue(stop_process_tree(proc))

    @patch("abm.process.os.name", "nt")
    @patch("abm.process.subprocess.run")
    def test_graceful_stop_skips_force(self, run_mock):
        proc = MagicMock()
        proc.pid = 1234
        proc.poll.return_value = None
        proc.wait.return_value = 0

        self.assertTrue(stop_process_tree(proc, timeout=3.0))
        self.assertEqual(run_mock.call_count, 1)
        cmd = run_mock.call_args.args[0]
        self.assertNotIn("/F", cmd)

    @patch("abm.process.os.name", "nt")
    @patch("abm.process.subprocess.run")
    def test_force_fallback_when_graceful_times_out(self, run_mock):
        proc = MagicMock()
        proc.pid = 1234
        proc.poll.side_effect = [None, 1]
        proc.wait.side_effect = [subprocess.TimeoutExpired("wait", 1.8), 1]
        run_mock.return_value = MagicMock(returncode=0)

        self.assertTrue(stop_process_tree(proc, timeout=3.0))
        self.assertEqual(run_mock.call_count, 2)
        self.assertNotIn("/F", run_mock.call_args_list[0].args[0])
        self.assertIn("/F", run_mock.call_args_list[1].args[0])


    @patch("abm.process.os.name", "nt")
    @patch("abm.process.subprocess.run")
    def test_force_timeout_returns_false_if_still_alive(self, run_mock):
        proc = MagicMock()
        proc.pid = 1234
        proc.poll.return_value = None
        proc.wait.side_effect = subprocess.TimeoutExpired("wait", 1.5)
        run_mock.side_effect = subprocess.TimeoutExpired("taskkill", 1.5)

        self.assertFalse(stop_process_tree(proc, timeout=3.0))
        self.assertEqual(run_mock.call_count, 2)


class EnvTests(unittest.TestCase):
    def test_summary_ready(self):
        status = ToolStatus("C:/node.exe", "v22.0.0", "C:/npx.cmd")
        self.assertTrue(status.ready)
        self.assertIn("v22.0.0", status.summary())

    def test_summary_missing(self):
        status = ToolStatus(None, "", None)
        self.assertFalse(status.ready)
        self.assertIn("Node.js", status.summary())
        self.assertIn("npx", status.summary())

    @patch("abm.env.shutil.which", return_value=None)
    def test_check_node_env_missing(self, _which):
        status = check_node_env()
        self.assertFalse(status.ready)

    @patch("abm.env.shutil.which", side_effect=lambda name: f"C:/{name}.exe")
    @patch("abm.env.subprocess.run", side_effect=UnicodeDecodeError("utf-8", b"\xff", 0, 1, "bad"))
    def test_check_node_env_handles_decode_error(self, _run, _which):
        status = check_node_env()
        self.assertTrue(status.ready)
        self.assertEqual(status.node_version, "")


if __name__ == "__main__":
    unittest.main()

"""Synthetic harness failure tests; no process launch, Windows call, or audio."""
import io
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch
import acceptance

class CleanupTests(unittest.TestCase):
    def test_only_allowlisted_failure_reason_is_retained(self):
        self.assertEqual(acceptance.failure_reason(ValueError('PCM_TIME_COVERAGE_FAILED')),
                         'PCM_TIME_COVERAGE_FAILED')
        self.assertEqual(acceptance.failure_reason(ValueError('private arbitrary data')),
                         'UNCLASSIFIED_TEST_FAILURE')
        self.assertEqual(acceptance.failure_reason(ValueError('PCM_TIME_COVERAGE_FAILED secret')),
                         'UNCLASSIFIED_TEST_FAILURE')
    def child(self):
        return SimpleNamespace(_handle=123, stdin=io.StringIO(), stdout=io.StringIO(),
                               poll=Mock(return_value=None), terminate=Mock(), wait=Mock())
    def test_job_failure_does_not_skip_other_cleanup(self):
        child = self.child()
        job = SimpleNamespace(stop=Mock(side_effect=OSError()), handle=55,
                              k=SimpleNamespace(CloseHandle=Mock()))
        thread = Mock(); thread.is_alive.return_value = False
        with self.assertRaisesRegex(ValueError, '^JOB_CLEANUP_FAILED$'):
            acceptance.retire(child, job, thread)
        child.terminate.assert_called_once(); child.wait.assert_called_once()
        job.k.CloseHandle.assert_called_once_with(55)
        thread.join.assert_called_once()
        self.assertTrue(child.stdin.closed and child.stdout.closed)
    def test_player_assignment_failure_retires_partial_child(self):
        child = self.child()
        with patch.object(acceptance.subprocess, 'Popen', return_value=child), \
             patch('call_captions.job.Job', side_effect=OSError()):
            with self.assertRaises(OSError): acceptance.Player('synthetic.exe','A')
        child.terminate.assert_called_once(); child.wait.assert_called_once()
        self.assertTrue(child.stdin.closed and child.stdout.closed)
    def test_probe_assignment_failure_retires_partial_child(self):
        child = self.child(); source = SimpleNamespace(pid=99,created=111)
        with patch.object(acceptance.subprocess, 'Popen', return_value=child), \
             patch('call_captions.windows.identity', return_value=source), \
             patch('call_captions.job.Job', side_effect=OSError()):
            with self.assertRaises(OSError): acceptance.Probe('synthetic.exe', source)
        child.terminate.assert_called_once(); child.wait.assert_called_once()
        self.assertTrue(child.stdout.closed)

if __name__ == '__main__': unittest.main()

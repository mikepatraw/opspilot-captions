import unittest
from call_captions.session import Session, Source

class Child:
    def __init__(self):
        self.stops = 0
        self.starts = 0
    def start(self):
        self.starts += 1
    def stop(self):
        self.stops += 1

class SessionTests(unittest.TestCase):
    def test_only_explicit_start_spawns_and_stop_is_idempotent(self):
        calls = []
        child = Child()
        session = Session(lambda *args: calls.append(args) or child)
        self.assertEqual(calls, [])
        session.start(Source(123, 456, 'public-player.exe'), 'model', 'helper', True)
        self.assertEqual(len(calls), 1)
        self.assertEqual(child.starts, 1)
        self.assertEqual(calls[0][0], Source(123, 456, 'public-player.exe'))
        session.stop()
        session.stop()
        self.assertEqual(child.stops, 1)
        self.assertIsNone(session.process)

    def test_unsupported_and_invalid_sources_fail_without_spawn(self):
        calls = []
        session = Session(lambda *args: calls.append(args))
        for source, supported in [(Source(123, 456, 'player'), False),
                                  (Source(0, 456, 'player'), True),
                                  (Source(123, 0, 'player'), True),
                                  (None, True)]:
            with self.assertRaises(ValueError):
                session.start(source, 'model', 'helper', supported)
        self.assertEqual(calls, [])

    def test_duplicate_start_rejected_and_old_events_fenced_after_stop(self):
        child = Child()
        session = Session(lambda *args: child)
        generation = session.start(Source(123, 456, 'player'), 'm', 'h', True)
        with self.assertRaises(RuntimeError):
            session.start(Source(234, 567, 'other'), 'm', 'h', True)
        self.assertTrue(session.accepts(generation))
        session.stop()
        self.assertFalse(session.accepts(generation))

    def test_shutdown_failure_keeps_owner_and_blocks_replacement(self):
        class FailingChild(Child):
            def stop(self):
                raise OSError('synthetic shutdown failure')
        child = FailingChild()
        session = Session(lambda *args: child)
        old = session.start(Source(123, 456, 'player'), 'm', 'h', True)
        with self.assertRaises(OSError):
            session.stop()
        self.assertIs(session.process, child)
        self.assertFalse(session.accepts(old))
        with self.assertRaises(RuntimeError):
            session.start(Source(234, 567, 'other'), 'm', 'h', True)

    def test_owner_is_published_before_start_and_survives_admission_failure(self):
        session = None
        class FailingAdmission(Child):
            def start(self):
                self.assert_owned = session.process is self
                raise OSError('synthetic admission failure')
        child = FailingAdmission()
        session = Session(lambda *args: child)
        with self.assertRaises(OSError):
            session.start(Source(123, 456, 'player'), 'm', 'h', True)
        self.assertTrue(child.assert_owned)
        self.assertIs(session.process, child)
        session.stop()
        self.assertEqual(child.stops, 1)

if __name__ == '__main__':
    unittest.main()

import tempfile
from pathlib import Path
import unittest
from unittest.mock import patch

from hybridrsi.store import atomic, get


def locked(code):
    err = PermissionError("snapshot temporarily locked")
    err.winerror = code
    return err


class SnapshotContention(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.path = Path(temp.name) / "budget.json"
        atomic(self.path, {"used": 1})

    def test_retry_same_file_with_old_readable(self):
        original = Path.replace
        attempts = []

        def replace(source, dest):
            self.assertEqual(get(dest), {"used": 1})
            self.assertEqual(get(source), {"used": 2})
            attempts.append(source)
            if len(attempts) <= 3:
                raise locked((5, 32, 33)[len(attempts)-1])
            return original(source, dest)

        with patch.object(Path, "replace", replace), patch("hybridrsi.store.time.sleep") as sleep:
            atomic(self.path, {"used": 2})
        self.assertEqual(sleep.call_count, 3)
        self.assertEqual(len(set(attempts)), 1)
        self.assertEqual(get(self.path), {"used": 2})

    def test_permanent_lock_propagates_without_data_loss(self):
        with patch.object(Path, "replace", side_effect=locked(5)), patch("hybridrsi.store.time.sleep") as sleep:
            with self.assertRaises(PermissionError):
                atomic(self.path, {"used": 2})
            self.assertEqual(sleep.call_count, 15)
        self.assertEqual(get(self.path), {"used": 1})
        self.assertEqual(list(self.path.parent.iterdir()), [self.path])

    def test_inbox_busy_then_read(self):
        from hybridrsi.control import read
        with patch.object(Path,"read_text",side_effect=[locked(5),'{"op":"stop"}']),patch("hybridrsi.store.time.sleep") as wait:
            self.assertEqual(read(self.path),{"op":"stop"})
            wait.assert_called_once()

    def test_other_errors_are_not_retried(self):
        with patch.object(Path, "replace", side_effect=OSError("disk full")), patch("hybridrsi.store.time.sleep") as sleep:
            with self.assertRaises(OSError):
                atomic(self.path, {"used": 2})
            sleep.assert_not_called()
        with self.assertRaises(ValueError):
            atomic(self.path, {"used": float("nan")})
        self.assertEqual(get(self.path), {"used": 1})
        self.assertEqual(list(self.path.parent.iterdir()), [self.path])

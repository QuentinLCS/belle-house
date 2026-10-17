"""desktop_delivery.delivered_copy_present: metadata-only proof that a recorded delivery is still the file in Drive."""
import sys, tempfile, unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import desktop_delivery as desktop


class DeliveredCopyTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(); self.addCleanup(tmp.cleanup)
        self.folder = Path(tmp.name) / 'Week'; self.folder.mkdir()
        self.file = self.folder / 'hero.png'; self.file.write_bytes(b'x' * 10)
        self.body = {'destination': str(self.file), 'remote_id': 'ID1', 'bytes': 10}
        ids = patch.object(desktop, 'drive_id', side_effect=lambda p: 'ID1'); self.drive_id = ids.start(); self.addCleanup(ids.stop)

    def test_intact_copy_is_delivered_without_reading_its_bytes(self):
        with patch.object(desktop, 'sha', side_effect=AssertionError('bytes must not be read')):
            self.assertTrue(desktop.delivered_copy_present(self.body))

    def test_deleted_replaced_or_resized_copy_is_not_delivered(self):
        self.drive_id.side_effect = lambda p: 'ID2'
        self.assertFalse(desktop.delivered_copy_present(self.body))  # replaced: new Drive ID
        self.drive_id.side_effect = lambda p: 'ID1'
        self.assertFalse(desktop.delivered_copy_present({**self.body, 'bytes': 11}))  # edited: other size
        self.file.unlink()
        self.assertFalse(desktop.delivered_copy_present(self.body))  # deleted

    def test_unreachable_drive_folder_raises_instead_of_republishing(self):
        with self.assertRaisesRegex(OSError, 'Drive destination unavailable'):
            desktop.delivered_copy_present({**self.body, 'destination': str(self.folder.parent / 'Gone' / 'hero.png')})

    def test_copy_without_recorded_drive_id_is_unverifiable(self):
        with self.assertRaisesRegex(OSError, 'no recorded Drive ID'):
            desktop.delivered_copy_present({**self.body, 'remote_id': None})

    def test_unreadable_drive_identity_raises(self):
        self.drive_id.side_effect = OSError('Google Drive file identity unavailable')
        with self.assertRaises(OSError):
            desktop.delivered_copy_present(self.body)


if __name__ == '__main__':
    unittest.main()

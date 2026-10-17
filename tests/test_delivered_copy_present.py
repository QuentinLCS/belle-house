"""desktop_delivery.delivered_copy_present: metadata-only proof that a recorded delivery is still the file in Drive."""
import os, sys, tempfile, time, unittest
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import desktop_delivery as desktop


def stamp(t):
    return datetime.fromtimestamp(t, timezone.utc).isoformat()


class DeliveredCopyTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(); self.addCleanup(tmp.cleanup)
        self.folder = Path(tmp.name) / 'Week'; self.folder.mkdir()
        self.file = self.folder / 'hero.png'; self.file.write_bytes(b'x' * 10)
        self.handed = time.time()
        os.utime(self.file, (self.handed - 3, self.handed - 3))  # written just before the handoff was recorded
        self.body = {'destination': str(self.file), 'remote_id': 'ID1', 'bytes': 10, 'handed_at': stamp(self.handed)}
        ids = patch.object(desktop, 'drive_id', side_effect=lambda p: 'ID1'); self.drive_id = ids.start(); self.addCleanup(ids.stop)

    def test_intact_copy_is_delivered_without_reading_its_bytes(self):
        with patch.object(desktop, 'sha', side_effect=AssertionError('bytes must not be read')):
            self.assertTrue(desktop.delivered_copy_present(self.body))

    def test_deleted_replaced_or_resized_copy_is_not_delivered(self):
        self.drive_id.side_effect = lambda p: 'ID2'
        self.assertFalse(desktop.delivered_copy_present(self.body))  # replaced: new Drive ID
        self.drive_id.side_effect = lambda p: 'ID1'
        self.assertFalse(desktop.delivered_copy_present({**self.body, 'bytes': 11}))  # other size
        self.file.unlink()
        self.assertFalse(desktop.delivered_copy_present(self.body))  # deleted

    def test_copy_edited_in_drive_after_delivery_is_not_delivered(self):
        later = self.handed + 3600
        os.utime(self.file, (later, later))  # same size and ID, newer content time
        self.assertFalse(desktop.delivered_copy_present(self.body))
        readback = {'metadata': {'structuredContent': repr({'id': 'ID1', 'modified_time': stamp(self.handed + 10)})}}
        self.assertFalse(desktop.delivered_copy_present({**self.body, 'cloud_readback': repr(readback)}))
        os.utime(self.file, (self.handed + 9, self.handed + 9))  # within the observed sync delay of Drive's time
        self.assertTrue(desktop.delivered_copy_present({**self.body, 'cloud_readback': repr(readback)}))

    def test_wrapped_and_unwrapped_readbacks_both_pin_drive_modified_time(self):
        os.utime(self.file, (self.handed + 60, self.handed + 60))  # edited a minute after delivery, same size and ID
        meta = {'id': 'ID1', 'modified_time': stamp(self.handed)}
        for readback in ({'metadata': {'structuredContent': meta}}, {'metadata': meta},
                         {'metadata': {'id': 'ID1', 'modifiedTime': stamp(self.handed)}}, repr({'metadata': repr(meta)})):
            with self.subTest(readback=str(readback)[:60]):
                self.assertFalse(desktop.delivered_copy_present({**self.body, 'cloud_readback': readback}))

    def test_fresh_upload_without_recorded_id_is_vouched_for_only_by_its_exact_local_bytes(self):
        unbound = {**self.body, 'remote_id': None, 'sha256': desktop.sha(self.file)}
        self.assertTrue(desktop.delivered_copy_present(unbound))
        self.assertFalse(desktop.delivered_copy_present({**unbound, 'sha256': 'f' * 64}))  # same size, other bytes
        with patch.object(desktop, '_dataless', return_value=True):  # online-only: never downloaded to check
            with self.assertRaisesRegex(OSError, 'online-only'):
                desktop.delivered_copy_present(unbound)
        self.drive_id.side_effect = OSError('Google Drive file identity unavailable')  # not assigned yet: wait
        with self.assertRaises(OSError):
            desktop.delivered_copy_present(unbound)

    def test_unreachable_drive_folder_raises_instead_of_republishing(self):
        with self.assertRaisesRegex(OSError, 'Drive destination unavailable'):
            desktop.delivered_copy_present({**self.body, 'destination': str(self.folder.parent / 'Gone' / 'hero.png')})

    def test_delivery_without_a_recorded_content_time_is_unverifiable(self):
        with self.assertRaisesRegex(OSError, 'no recorded content time'):
            desktop.delivered_copy_present({k: v for k, v in self.body.items() if k != 'handed_at'})


if __name__ == '__main__':
    unittest.main()

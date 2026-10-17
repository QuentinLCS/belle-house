"""desktop_delivery.delivered_copy_present: proof that a recorded delivery is still exactly the file in Drive."""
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
        self.t = float(int(time.time()) - 600)  # whole seconds: exact through isoformat and utime
        os.utime(self.file, (self.t, self.t))
        self.body = {'destination': str(self.file), 'remote_id': 'ID1', 'bytes': 10, 'sha256': desktop.sha(self.file),
                     'handed_at': stamp(self.t + 2)}
        ids = patch.object(desktop, 'drive_id', side_effect=lambda p: 'ID1'); self.drive_id = ids.start(); self.addCleanup(ids.stop)

    def online_only(self):
        p = patch.object(desktop, '_dataless', return_value=True); p.start(); self.addCleanup(p.stop)

    def readback(self, modified, wrapped=True):
        meta = {'id': 'ID1', 'modified_time': stamp(modified)}
        return {'metadata': {'structuredContent': meta}} if wrapped else {'metadata': meta}

    # copies Drive keeps on this Mac: exact bytes
    def test_local_copy_is_delivered_only_with_its_exact_bytes(self):
        self.assertTrue(desktop.delivered_copy_present(self.body))
        self.file.write_bytes(b'y' * 10); os.utime(self.file, (self.t + 1, self.t + 1))  # same size, ID and time window
        self.assertFalse(desktop.delivered_copy_present(self.body))

    def test_deleted_replaced_or_resized_copy_is_not_delivered(self):
        self.drive_id.side_effect = lambda p: 'ID2'
        self.assertFalse(desktop.delivered_copy_present(self.body))  # replaced: new Drive ID
        self.drive_id.side_effect = lambda p: 'ID1'
        self.assertFalse(desktop.delivered_copy_present({**self.body, 'bytes': 11}))  # other size
        self.file.unlink()
        self.assertFalse(desktop.delivered_copy_present(self.body))  # deleted

    def test_unbound_local_copy_is_vouched_for_by_its_exact_bytes(self):
        unbound = {**self.body, 'remote_id': None}
        self.assertTrue(desktop.delivered_copy_present(unbound))
        self.assertFalse(desktop.delivered_copy_present({**unbound, 'sha256': 'f' * 64}))
        self.drive_id.side_effect = OSError('Google Drive file identity unavailable')  # not assigned yet: wait
        with self.assertRaises(OSError):
            desktop.delivered_copy_present(unbound)

    # online-only copies: content-version evidence, never a download
    def test_online_only_copy_uses_drive_modified_time_without_reading_bytes(self):
        self.online_only()
        with patch.object(desktop, 'sha', side_effect=AssertionError('online-only bytes must not be read')):
            for wrapped in (True, False):
                body = {**self.body, 'cloud_readback': self.readback(self.t, wrapped)}
                self.assertTrue(desktop.delivered_copy_present(body))
                os.utime(self.file, (self.t + 60, self.t + 60))  # edited in Drive a minute later
                self.assertFalse(desktop.delivered_copy_present(body))
                os.utime(self.file, (self.t, self.t))

    def test_online_only_copy_timestamp_boundaries(self):
        self.online_only()
        body = {**self.body, 'cloud_readback': self.readback(self.t)}
        for delay, delivered in ((0.7, True), (1.0, True), (1.2, False), (5.0, False)):
            with self.subTest(delay=delay):
                os.utime(self.file, (self.t + delay, self.t + delay))
                self.assertIs(desktop.delivered_copy_present(body), delivered)

    def test_online_only_copy_uses_a_content_verified_marker_exactly(self):
        self.online_only()
        marked = {**self.body, 'content_verified': {'mtime': self.t, 'sha256': self.body['sha256']}}
        self.assertTrue(desktop.delivered_copy_present(marked))
        os.utime(self.file, (self.t + 1, self.t + 1))  # any later edit moves the time
        self.assertFalse(desktop.delivered_copy_present(marked))
        stale = {**marked, 'content_verified': {'mtime': self.t + 1, 'sha256': 'f' * 64}}  # marker for other bytes
        with self.assertRaisesRegex(OSError, 'no content-version evidence'):
            desktop.delivered_copy_present(stale)

    def test_online_only_copy_without_evidence_or_id_is_unverifiable(self):
        self.online_only()
        with self.assertRaisesRegex(OSError, 'no content-version evidence'):  # the handoff time is not evidence
            desktop.delivered_copy_present(self.body)
        with self.assertRaisesRegex(OSError, 'online-only'):
            desktop.delivered_copy_present({**self.body, 'remote_id': None})

    def test_unreachable_drive_folder_raises_instead_of_republishing(self):
        with self.assertRaisesRegex(OSError, 'Drive destination unavailable'):
            desktop.delivered_copy_present({**self.body, 'destination': str(self.folder.parent / 'Gone' / 'hero.png')})


if __name__ == '__main__':
    unittest.main()

"""desktop_delivery.delivered_copy_present: proof that a recorded delivery is still exactly the file in Drive."""
import json, os, sqlite3, sys, tempfile, time, unittest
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
        self.t = float(int(time.time()) - 600)  # whole seconds: exact through utime
        os.utime(self.file, (self.t, self.t))
        self.body = {'destination': str(self.file), 'remote_id': 'ID1', 'bytes': 10, 'sha256': desktop.sha(self.file),
                     'handed_at': stamp(self.t + 2)}
        self.marker = {'mtime': self.t, 'sha256': self.body['sha256']}
        ids = patch.object(desktop, 'drive_id', side_effect=lambda p: 'ID1'); self.drive_id = ids.start(); self.addCleanup(ids.stop)

    def online_only(self):
        p = patch.object(desktop, '_dataless', return_value=True); p.start(); self.addCleanup(p.stop)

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

    # online-only copies: the marker of the last exact-byte check, never a download
    def test_online_only_copy_needs_its_byte_check_marker_and_never_reads_bytes(self):
        self.online_only()
        with patch.object(desktop, 'sha', side_effect=AssertionError('online-only bytes must not be read')):
            self.assertTrue(desktop.delivered_copy_present(self.body, self.marker))
            # Drive's readback (ID, name, parent, size, modified_time) is not content evidence
            readback = {'metadata': {'structuredContent': {'id': 'ID1', 'modified_time': stamp(self.t + 60)}}}
            os.utime(self.file, (self.t + 60, self.t + 60))
            with self.assertRaisesRegex(OSError, 'changed time since its last byte check'):
                desktop.delivered_copy_present({**self.body, 'cloud_readback': readback}, self.marker)
            with self.assertRaisesRegex(OSError, 'no content-version evidence'):
                desktop.delivered_copy_present({**self.body, 'cloud_readback': readback})

    def test_online_only_copy_newer_than_its_marker_is_unverifiable_not_delivered(self):
        self.online_only()
        for delay in (0.001, 1.0, 20.0):
            with self.subTest(delay=delay):
                os.utime(self.file, (self.t + delay, self.t + delay))
                with self.assertRaisesRegex(OSError, 'changed time since its last byte check'):
                    desktop.delivered_copy_present(self.body, self.marker)
        with self.assertRaisesRegex(OSError, 'no content-version evidence'):  # a marker for other bytes
            desktop.delivered_copy_present(self.body, {'mtime': self.t + 99, 'sha256': 'f' * 64})

    def test_online_only_copy_with_an_older_time_than_its_marker_is_unverifiable(self):
        self.online_only()
        os.utime(self.file, (self.t - 30, self.t - 30))  # other bytes carrying a restored, older time
        with self.assertRaisesRegex(OSError, 'changed time since its last byte check'):
            desktop.delivered_copy_present(self.body, self.marker)

    def test_online_only_copy_without_evidence_or_id_is_unverifiable(self):
        self.online_only()
        with self.assertRaisesRegex(OSError, 'no content-version evidence'):  # the handoff time is not evidence
            desktop.delivered_copy_present(self.body)
        with self.assertRaisesRegex(OSError, 'online-only'):
            desktop.delivered_copy_present({**self.body, 'remote_id': None}, self.marker)

    # markers: their own table, from an unchanged instance only, never inside the (identity-pinned) receipt
    def db(self):
        c = sqlite3.connect(':memory:'); c.execute('CREATE TABLE desktop_transfers(id,body)')
        c.execute('INSERT INTO desktop_transfers VALUES(?,?)', ('t', json.dumps(self.body)))
        return c

    def test_marker_follows_the_local_copy_once_drive_settles_its_time_without_touching_the_receipt(self):
        c = self.db(); raw = c.execute('SELECT body FROM desktop_transfers').fetchone()[0]
        os.utime(self.file, (self.t + 12, self.t + 12))  # Drive moved the time after the upload settled
        self.assertTrue(desktop.refresh_content_marker(c, 't', self.body, self.file))
        self.assertEqual(desktop.content_marker(c, 't'), {'sha256': self.body['sha256'], 'mtime': self.t + 12})
        self.assertEqual(c.execute('SELECT body FROM desktop_transfers').fetchone()[0], raw)  # pinned receipts stay valid
        self.assertFalse(desktop.refresh_content_marker(c, 't', self.body, self.file))  # already current
        self.file.write_bytes(b'y' * 10); os.utime(self.file, (self.t + 30, self.t + 30))
        self.assertFalse(desktop.refresh_content_marker(c, 't', self.body, self.file))  # other bytes: never marked,
        self.assertIsNone(desktop.content_marker(c, 't'))  # and the older marker stops vouching for them
        with patch.object(desktop, '_dataless', return_value=True):  # online-only: never read to refresh
            self.assertFalse(desktop.refresh_content_marker(c, 't', self.body, self.file))

    def test_bytes_that_no_longer_match_drop_the_old_marker(self):
        c = self.db()
        self.assertTrue(desktop.record_marker(c, 't', self.file, self.body['sha256'], 'test'))
        self.file.write_bytes(b'y' * 10)
        self.assertFalse(desktop.record_marker(c, 't', self.file, self.body['sha256'], 'test'))
        self.assertIsNone(desktop.content_marker(c, 't'))

    def test_an_online_only_copy_is_downloaded_before_its_stable_check(self):
        hydrated = []
        def hydrate(path):  # the download changes the placeholder's ctime, never its mtime
            hydrated.append(True); os.chmod(path, 0o600)
        real = os.fstat
        def fstat(fd):
            self.assertTrue(hydrated, 'the stable snapshot must start after the download')
            return real(fd)
        flags = iter([True])  # online-only at first, local once downloaded
        with patch.object(desktop, '_dataless', side_effect=lambda p: next(flags, False)), \
                patch.object(desktop, '_hydrate', side_effect=hydrate), patch.object(desktop.os, 'fstat', side_effect=fstat):
            self.assertEqual(desktop.stable_digest(self.file), (self.body['sha256'], self.t))

    def test_an_edit_while_hashing_never_produces_a_marker(self):
        c = self.db(); real = os.fstat; calls = []
        def fstat(fd):  # the copy is edited in Drive between the first and the last look
            st = real(fd); calls.append(st)
            if len(calls) % 2 == 0:  # every hashing attempt sees the edit
                os.utime(self.file, (self.t + 5, self.t + 5)); st = real(fd)
            return st
        with patch.object(desktop.os, 'fstat', side_effect=fstat):
            with self.assertRaisesRegex(OSError, 'changed while it was hashed'):
                desktop.record_marker(c, 't', self.file, self.body['sha256'], 'test')
            self.assertFalse(desktop.refresh_content_marker(c, 't', self.body, self.file))  # best effort: no marker, no error
        self.assertIsNone(desktop.content_marker(c, 't'))

    def test_unreachable_drive_folder_raises_instead_of_republishing(self):
        with self.assertRaisesRegex(OSError, 'Drive destination unavailable'):
            desktop.delivered_copy_present({**self.body, 'destination': str(self.folder.parent / 'Gone' / 'hero.png')})


if __name__ == '__main__':
    unittest.main()

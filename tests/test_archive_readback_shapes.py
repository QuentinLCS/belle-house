"""obsolete_schedule_archive reads cloud readbacks in every shape desktop_delivery.verify_cloud accepts and stores."""
import sqlite3, sys, unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import obsolete_schedule_archive as archive


class ReadbackShapeTests(unittest.TestCase):
    def setUp(self):
        c = sqlite3.connect(':memory:'); c.row_factory = sqlite3.Row
        self.row = c.execute("SELECT 'cloud_verified' AS status, 'J' AS job, 'hero:square' AS slot, 'S' AS sha256").fetchone()
        self.entry = {'job': 'J', 'id': 'FOLDER'}
        self.f = {'slot': 'hero:square', 'sha256': 'S', 'id': 'ID', 'bytes': 10, 'relative_path': 'Week/hero.png'}
        self.body = {'job': 'J', 'slot': 'hero:square', 'sha256': 'S', 'remote_id': 'ID', 'bytes': 10}

    def receipt(self, meta):
        return {**self.body, 'cloud_readback': {'metadata': meta}}

    def test_wrapped_unwrapped_and_aliased_readbacks_are_equivalent(self):
        canonical = {'id': 'ID', 'title': 'hero.png', 'size': 10, 'parent_ids': ['FOLDER']}
        aliased = {'id': 'ID', 'name': 'hero.png', 'size': '10', 'parents': ['FOLDER']}
        for meta in ({'structuredContent': canonical}, canonical, {'structuredContent': aliased}, aliased,
                     repr({'structuredContent': canonical})):
            with self.subTest(meta=str(meta)[:50]):
                self.assertTrue(archive.strict_old_receipt(self.row, self.receipt(meta), self.entry, self.f))

    def test_mismatches_are_still_refused(self):
        for meta in ({'id': 'OTHER', 'title': 'hero.png', 'size': 10, 'parent_ids': ['FOLDER']},
                     {'id': 'ID', 'name': 'other.png', 'size': 10, 'parents': ['FOLDER']},
                     {'id': 'ID', 'title': 'hero.png', 'size': 11, 'parent_ids': ['FOLDER']},
                     {'id': 'ID', 'title': 'hero.png', 'size': 10, 'parents': ['ELSEWHERE']}, {}):
            with self.subTest(meta=meta):
                self.assertFalse(archive.strict_old_receipt(self.row, self.receipt(meta), self.entry, self.f))


if __name__ == '__main__':
    unittest.main()

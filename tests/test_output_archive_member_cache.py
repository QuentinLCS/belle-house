"""Archive preview lookup reuses parsing without retaining stale membership."""
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import file_cache
import output_archive


class MemberCacheTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(); self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve(); self.store = SimpleNamespace(root=self.root)
        self.folder = self.root/'data/state/output-archives'; self.folder.mkdir(parents=True)
        self.receipt = self.folder/'receipt.json'; self.rel = 'outputs/job/final.png'
        self.body = {'status':'removed','members':{self.rel:{'sha256':'old','bytes':3}}}
        self.receipt.write_text(json.dumps(self.body))

    def test_repeated_lookup_parses_once_but_same_size_rewrite_invalidates(self):
        with patch.object(file_cache.json, 'loads', wraps=json.loads) as parser:
            self.assertEqual(output_archive.asset(self.store,self.rel)['sha256'],'old')
            self.assertEqual(output_archive.asset(self.store,self.rel)['sha256'],'old')
            self.assertEqual(parser.call_count,1)
            before=self.receipt.stat(); self.body['members'][self.rel]['sha256']='new'
            self.receipt.write_text(json.dumps(self.body))
            os.utime(self.receipt,ns=(before.st_atime_ns,before.st_mtime_ns))
            self.assertEqual(output_archive.asset(self.store,self.rel)['sha256'],'new')
            self.assertEqual(parser.call_count,2)

    def test_replaced_receipt_removed_membership_status_and_absence_are_current(self):
        self.assertIsNotNone(output_archive.member_record(self.store,self.rel))
        before=self.receipt.stat(); replacement=self.folder/'new.tmp'
        replacement.write_text(json.dumps({'status':'removed','members':{}}))
        os.utime(replacement,ns=(before.st_atime_ns,before.st_mtime_ns)); replacement.replace(self.receipt)
        self.assertIsNone(output_archive.member_record(self.store,self.rel))
        self.body['status']='uploaded'; self.receipt.write_text(json.dumps(self.body))
        self.assertIsNone(output_archive.member_record(self.store,self.rel))
        self.body['status']='removed'; self.receipt.write_text(json.dumps(self.body))
        self.assertIsNotNone(output_archive.member_record(self.store,self.rel))
        self.receipt.unlink()
        self.assertIsNone(output_archive.member_record(self.store,self.rel))


if __name__ == '__main__': unittest.main()

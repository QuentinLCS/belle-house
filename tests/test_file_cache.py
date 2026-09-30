import hashlib
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import file_cache


class FileCacheTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(); self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name); self.file = self.root / 'a.png'; self.file.write_bytes(b'one')
        self.cache = file_cache.FileCache(self.root / 'cache.sqlite3')

    def test_reuses_hash_across_processes_until_file_changes(self):
        self.assertEqual(self.cache.sha256(self.file), hashlib.sha256(b'one').hexdigest())
        fresh = file_cache.FileCache(self.root / 'cache.sqlite3')  # simulates the next worker tick
        with patch.object(file_cache, 'sha256', side_effect=AssertionError('should be cached')):
            self.assertEqual(fresh.sha256(self.file), hashlib.sha256(b'one').hexdigest())
        # Same size and restored mtime still invalidate through ctime/inode.
        st = self.file.stat(); self.file.write_bytes(b'two'); os.utime(self.file, ns=(st.st_atime_ns, st.st_mtime_ns))
        self.assertEqual(file_cache.FileCache(self.root / 'cache.sqlite3').sha256(self.file), hashlib.sha256(b'two').hexdigest())

    def test_file_changing_during_hash_is_not_cached(self):
        real = file_cache.sha256
        def racing(path):
            value = real(path); Path(path).write_bytes(b'changed during read'); return value
        with patch.object(file_cache, 'sha256', side_effect=racing):
            self.cache.sha256(self.file)
        self.assertEqual(file_cache.FileCache(self.root / 'cache.sqlite3').sha256(self.file),
                         hashlib.sha256(b'changed during read').hexdigest())

    def test_damaged_cache_falls_back_to_fresh_hash(self):
        (self.root / 'cache.sqlite3').write_bytes(b'not a database')
        self.assertEqual(file_cache.FileCache(self.root / 'cache.sqlite3').sha256(self.file), hashlib.sha256(b'one').hexdigest())

    def test_json_is_reparsed_after_change(self):
        f = self.root / 'audit.json'; f.write_text('{"a": 1}')
        self.assertEqual(file_cache.read_json(f), {'a': 1})
        f.write_text('{"a": 22}')
        self.assertEqual(file_cache.read_json(f), {'a': 22})


if __name__ == '__main__':
    unittest.main()

import copy
import sys
import hashlib
import importlib.util
import json
import tempfile
import unittest
from datetime import datetime
from pathlib import Path
import openpyxl

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
spec = importlib.util.spec_from_file_location('reader', ROOT / 'scripts/read_schedule.py')
reader = importlib.util.module_from_spec(spec)
spec.loader.exec_module(reader)

class ScheduleSafetyTests(unittest.TestCase):
    def setUp(self):
        self.config = json.loads((ROOT / 'config/workflow.json').read_text())

    def fixture(self, path, duplicate=False, bad_header=False):
        book = openpyxl.Workbook()
        sheet = book.active
        sheet.title = 'Posting Schedule'
        sheet.append(['Title']); sheet.append(['Campaign']); sheet.append([])
        headers = reader.HEADERS.copy()
        if bad_header:
            headers[3] = 'Renamed field'
        sheet.append(headers)
        row = [datetime(2026, 9, 28), 'Monday', 'Morning', 'Dior', 'Lifestyle', None,
               'Question card', 'NO', '9:00 AM', 'Engagement', 'Planned', None, None, None]
        sheet.append(row)
        if duplicate:
            sheet.append(row)
        book.save(path)

    def test_import_does_not_mutate_workbook_and_blocks_unknown_route(self):
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / 'source.xlsx'
            self.fixture(path)
            before = path.read_bytes()
            queue = reader.read_schedule(path, self.config)
            self.assertEqual(before, path.read_bytes())
            self.assertEqual(queue['jobs'][0]['source_row'], 5)
            self.assertIn('drive_destination_unverified', queue['jobs'][0]['issues'])
            self.assertEqual(queue['jobs'][0]['routing_hint']['week_end'], '2026-10-04')

    def test_duplicate_slot_is_rejected(self):
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / 'source.xlsx'; self.fixture(path, duplicate=True)
            with self.assertRaisesRegex(ValueError, 'Duplicate'):
                reader.read_schedule(path, self.config)

    def test_changed_schema_is_rejected(self):
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / 'source.xlsx'; self.fixture(path, bad_header=True)
            with self.assertRaisesRegex(ValueError, 'columns changed'):
                reader.read_schedule(path, self.config)

    def test_delta_detects_changes_and_removals_without_row_number_identity(self):
        old = {'jobs': [{'id':'a','brief_revision':'one'}, {'id':'b','brief_revision':'two'}]}
        new = {'jobs': [{'id':'a','brief_revision':'changed'}, {'id':'c','brief_revision':'three'}]}
        self.assertEqual(reader.compare(old, new), {'added':['c'],'changed':['a'],'removed':['b']})
        self.assertEqual(reader.compare(new,new), {'added':[],'changed':[],'removed':[]})

if __name__ == '__main__':
    unittest.main()

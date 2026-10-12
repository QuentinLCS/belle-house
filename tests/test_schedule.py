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

    def test_live_workbook_and_persisted_queue_expand_to_same_children(self):
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / 'source.xlsx'; self.fixture(path)
            cfg = copy.deepcopy(self.config); cfg.pop('multi_perfume_selections', None)
            parent_queue = reader.read_schedule(path, cfg)
            parent = parent_queue['jobs'][0]
            cfg['multi_perfume_selections'] = {parent['id']: {
                'source_revision': parent['brief_revision'],
                'products': [{'slug': 'first', 'product': 'First'}, {'slug': 'second', 'product': 'Second'}]}}
            before = path.read_bytes()
            self.assertEqual(reader.read_schedule(path, cfg), reader.expand_multi_perfume_jobs(parent_queue, cfg))
            self.assertEqual(path.read_bytes(), before)

    def test_changed_schema_is_rejected(self):
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / 'source.xlsx'; self.fixture(path, bad_header=True)
            with self.assertRaisesRegex(ValueError, 'columns changed'):
                reader.read_schedule(path, self.config)

    def test_optional_schedule_columns_and_category_are_source_faithful(self):
        from itertools import combinations
        core=reader.HEADERS[:11];optional=reader.HEADERS[11:]
        with tempfile.TemporaryDirectory() as d:
            path=Path(d)/'source.xlsx'
            self.fixture(path)
            baseline=reader.read_schedule(path,self.config)['jobs'][0]
            for count in range(4):
                for chosen in combinations(optional,count):
                    for category in (None,'Product Type','Category'):
                        book=openpyxl.Workbook();sheet=book.active;sheet.title='Posting Schedule'
                        sheet.append(['Title']);sheet.append(['Campaign']);sheet.append([])
                        headers=core+list(chosen)+([category] if category else [])
                        sheet.append(headers+[None,None])
                        values=[baseline['source'][h] for h in core+list(chosen)]
                        values[0]=datetime(2026,9,28)
                        sheet.append(values+(['handbag'] if category else []));book.save(path);book.close()
                        before=path.read_bytes();job=reader.read_schedule(path,self.config)['jobs'][0]
                        expected={h:baseline['source'][h] for h in core+list(chosen)}
                        if category:expected[category]='handbag'
                        self.assertEqual(job['source'],expected)
                        self.assertEqual(job['brief_revision'],reader.fingerprint(expected))
                        self.assertEqual(path.read_bytes(),before)
                        if len(chosen)==3 and not category:self.assertEqual(job['brief_revision'],baseline['brief_revision'])

    def test_header_changes_cannot_silently_discard_or_relabel_data(self):
        core=reader.HEADERS[:11]
        invalid=[core+['Mystery'],core+['Notes','Notes'],core+['VND Price(s)','Notes'],
                 core+['Product Type','Category'],core+['Category','Notes'],
                 core[:3]+['Notes']+core[3:],core+[None,'Notes']]
        with tempfile.TemporaryDirectory() as d:
            path=Path(d)/'source.xlsx'
            for headers in invalid:
                book=openpyxl.Workbook();sheet=book.active;sheet.title='Posting Schedule'
                sheet.append(['Title']);sheet.append(['Campaign']);sheet.append([]);sheet.append(headers)
                sheet.append([datetime(2026,9,28),'Monday','Morning','Dior','Lifestyle',None,'Task','NO','9:00 AM','Awareness','Planned'])
                book.save(path);book.close()
                with self.assertRaisesRegex(ValueError,'columns changed|category columns'):
                    reader.read_schedule(path,self.config)
            self.fixture(path);book=openpyxl.load_workbook(path);sheet=book['Posting Schedule']
            sheet.cell(5,15,'unheaded instruction');book.save(path);book.close()
            with self.assertRaisesRegex(ValueError,'unheaded'):
                reader.read_schedule(path,self.config)

    def test_delta_detects_changes_and_removals_without_row_number_identity(self):
        old = {'jobs': [{'id':'a','brief_revision':'one'}, {'id':'b','brief_revision':'two'}]}
        new = {'jobs': [{'id':'a','brief_revision':'changed'}, {'id':'c','brief_revision':'three'}]}
        self.assertEqual(reader.compare(old, new), {'added':['c'],'changed':['a'],'removed':['b']})
        self.assertEqual(reader.compare(new,new), {'added':[],'changed':[],'removed':[]})

if __name__ == '__main__':
    unittest.main()

class ExtraReelIntakeTests(unittest.TestCase):
    setUp=ScheduleSafetyTests.setUp
    fixture=ScheduleSafetyTests.fixture
    def test_extra_reel_keeps_regular_identity_and_remains_held(self):
        from folder_names import perfume_folder_name
        from seedance import posting_day_of
        with tempfile.TemporaryDirectory() as d:
            path=Path(d)/'source.xlsx';self.fixture(path)
            original=reader.read_schedule(path,self.config)['jobs'][0]
            book=openpyxl.load_workbook(path);sheet=book['Posting Schedule']
            row=[datetime(2026,9,28),'Monday','Extra Reel','Cartier Trinity Pendant (Mini)','Reel',None,'Product film','NO','4:30 PM','Awareness','Planned',None,None,None]
            sheet.append(row);book.save(path);book.close();before=path.read_bytes()
            jobs=reader.read_schedule(path,self.config)['jobs'];self.assertEqual(jobs[0],original)
            extra=jobs[1];self.assertEqual(extra['id'],'2026-09-28-extra-reel');self.assertEqual(extra['source']['Post Time'],'4:30 PM')
            self.assertEqual(extra['product_type'],'unresolved');self.assertEqual(extra['production_status'],'held_schedule_mapping')
            self.assertFalse(extra['source_ready']);self.assertIsNone(extra['drive_route']);self.assertFalse(extra['production_hold']['automatic_generation'])
            with self.assertRaises(ValueError):perfume_folder_name(extra,'Pendant')
            self.assertIsNone(posting_day_of(extra['id']));self.assertEqual(before,path.read_bytes())

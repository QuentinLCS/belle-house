"""Native Excel time cells in Post Time serialize as ISO strings; history stays byte-identical."""
import hashlib
import importlib.util
import json
import sys
import tempfile
import unittest
from datetime import date, datetime, time, timedelta, timezone
from pathlib import Path
from unittest import mock
from zoneinfo import ZoneInfo

import openpyxl

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
spec = importlib.util.spec_from_file_location('reader_native_time', ROOT / 'scripts/read_schedule.py')
reader = importlib.util.module_from_spec(spec)
spec.loader.exec_module(reader)
import delivery_schedule

# Computed with the pre-edit reader (sha256 d9f81d77…2c09); must never change.
GOLDEN_RAW_FINGERPRINT = '8e50f14efcf67c860117b242817607b23855367e83b3c7ae1abd5c9ac76fbd88'
GOLDEN_IMPORT_REVISION = '7250e91e49d0f6ca63fcc4f4da5d2ae06d9df1cc679f14aac0500c9419806248'

CONFIG = {'source_tab': 'Posting Schedule', 'source_file_id': 'fixture-source',
          'product_mappings': {}, 'folder_routes': {}, 'formats_approved': True}


def write_book(path, rows, graphic_task=False):
    book = openpyxl.Workbook()
    sheet = book.active
    sheet.title = 'Posting Schedule'
    sheet.append(['Title']); sheet.append(['Campaign']); sheet.append([])
    headers = reader.HEADERS.copy()
    if graphic_task:
        headers = headers[:3] + ['Graphic Task'] + headers[3:]
    sheet.append(headers)
    for row in rows:
        sheet.append(row)
    book.save(path)
    book.close()


def row(day, weekday, slot, post_time, task='Lifestyle photo', assignment=None, graphic_task=False):
    values = [day, weekday, slot, 'Dior Sauvage', 'Lifestyle', None, task, 'NO', post_time,
              'Awareness', 'Planned', None, None, None]
    return values[:3] + [assignment] + values[3:] if graphic_task else values


class NormalizeTests(unittest.TestCase):
    def test_native_time_becomes_iso_string_preserving_fraction_and_offset(self):
        self.assertEqual(reader.normalize(time(19, 30)), '19:30:00')
        self.assertEqual(reader.normalize(time(19, 30, tzinfo=timezone.utc)), '19:30:00+00:00')
        self.assertEqual(reader.normalize(time(19, 30, 0, 250000)), '19:30:00.250000')

    def test_historical_values_are_unchanged(self):
        self.assertEqual(reader.normalize(date(2026, 10, 1)), '2026-10-01')
        self.assertEqual(reader.normalize(datetime(2026, 10, 20)), '2026-10-20T00:00:00')
        for value in ('7:30 PM', '', None, 3, 1.5):
            self.assertIs(reader.normalize(value), value)

    def test_golden_historical_fingerprint(self):
        raw = {'Date': reader.normalize(datetime(2026, 10, 20)), 'Day': 'Tuesday', 'Post Slot': 'Evening',
               'Post Time': '7:30 PM', 'Notes': reader.normalize(date(2026, 10, 1)), 'Boost?': None}
        self.assertEqual(reader.fingerprint(raw), GOLDEN_RAW_FINGERPRINT)

    def test_timedelta_stays_unsupported(self):
        self.assertIsInstance(reader.normalize(timedelta(hours=19)), timedelta)
        with self.assertRaises(TypeError):
            reader.fingerprint({'Post Time': reader.normalize(timedelta(hours=19))})


class NativeTimeImportTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        patcher = mock.patch.object(reader, 'ROOT', Path(self.tmp.name))
        patcher.start()
        self.addCleanup(patcher.stop)
        self.path = Path(self.tmp.name) / 'source.xlsx'

    def test_historical_string_import_revision_unchanged(self):
        write_book(self.path, [row(datetime(2026, 10, 20), 'Tuesday', 'Evening', '7:30 PM')])
        job = reader.read_schedule(self.path, CONFIG)['jobs'][0]
        self.assertEqual(job['source']['Post Time'], '7:30 PM')
        self.assertEqual(job['brief_revision'], GOLDEN_IMPORT_REVISION)

    def test_scoped_import_with_native_times_and_both_exclusions(self):
        g = dict(graphic_task=True)
        write_book(self.path, [
            row(datetime(2026, 10, 20), 'Tuesday', 'Morning', time(9, 0), assignment='Quentin', **g),
            row(datetime(2026, 10, 20), 'Tuesday', 'Evening', time(19, 30), assignment='Quentin', **g),
            row(datetime(2026, 10, 20), 'Tuesday', 'Midday', time(12, 0), assignment='Simon', **g),
            row(datetime(2026, 10, 21), 'Wednesday', 'Extra Reel', time(18, 0), task='Use real footage',
                assignment='Quentin', **g),
            row(datetime(2026, 10, 27), 'Tuesday', 'Morning', time(9, 0), assignment='Quentin', **g),
        ], graphic_task=True)
        before = hashlib.sha256(self.path.read_bytes()).hexdigest()
        queue = reader.read_schedule(self.path, CONFIG, posting_dates={'2026-10-20', '2026-10-21'},
                                     excluded_graphic_tasks={'Simon'},
                                     excluded_production_modes={'real_original_footage'})
        self.assertEqual(hashlib.sha256(self.path.read_bytes()).hexdigest(), before)
        json.dumps(queue, ensure_ascii=False, sort_keys=True)

        jobs = {j['id']: j for j in queue['jobs']}
        self.assertEqual(sorted(jobs), ['2026-10-20-evening', '2026-10-20-morning'])
        evening = jobs['2026-10-20-evening']
        self.assertEqual(evening['source']['Post Time'], '19:30:00')
        self.assertEqual(evening['brief_revision'], reader.fingerprint(evening['source']))
        self.assertEqual(jobs['2026-10-20-morning']['source']['Post Time'], '09:00:00')

        [simon] = queue['skipped_assignments']
        self.assertEqual(simon['raw_row'][9], '12:00:00')
        self.assertEqual(simon['raw_date'], '2026-10-20T00:00:00')
        [footage] = queue['skipped_production_modes']
        self.assertEqual(footage['raw_row'][9], '18:00:00')
        self.assertEqual(footage['date'], '2026-10-21')
        [outside] = queue['out_of_scope']
        self.assertEqual(outside['date'], '2026-10-27')

        zone = ZoneInfo('Asia/Ho_Chi_Minh')
        self.assertEqual(delivery_schedule.posting_time(evening, zone), datetime(2026, 10, 20, 19, 30, tzinfo=zone))
        self.assertEqual(delivery_schedule.posting_time(jobs['2026-10-20-morning'], zone),
                         datetime(2026, 10, 20, 9, 0, tzinfo=zone))


if __name__ == '__main__':
    unittest.main()

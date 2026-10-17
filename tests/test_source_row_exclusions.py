"""Exact user-authorized source row exclusions (docs/source-row-exclusions.md)."""
import copy
import sys
import tempfile
import unittest
from datetime import datetime
from pathlib import Path
import openpyxl

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
from read_schedule import HEADERS, fingerprint, read_schedule

FILE_ID, TAB = '1UdXglbEYSvwaWBtGNWxq43bkP6d4CY_N', 'Posting Schedule Sep+Oct 26'
HEADER = ['Date', 'Day', 'Post Slot', 'Graphic Task ', 'Product / Topic', 'Content Type', 'Marketer Action',
          'Graphic Designer Task', 'Boost?', 'Post Time', 'Primary Goal', 'Status']
OCT28 = datetime(2026, 10, 28)
# Synthetic copies of the b36 cells; row 131 is the exact user-skipped Nishane row.
ROWS = {
    128: [OCT28, 'Wednesday', 'Morning', 'Simon', 'Hermès Cèdre Sambac Eau de Toilette (100 ml)',
          'New perfume / Product discovery', 'Publish.', 'Create.', 'NO', '9:00 AM', 'Awareness', 'Planned'],
    129: [OCT28, 'Wednesday', 'Midday', 'Quentin', 'Jacquemus Le Bambino (Small)', 'Handbag / Detail carousel',
          'Publish.', 'Create a detail carousel.', 'NO', '12:00 PM', 'Awareness', 'Planned'],
    130: [OCT28, 'Wednesday', 'Evening', 'Simon', 'Which treat would you unwrap?', 'Halloween campaign',
          'Publish.', 'Create.', 'YES', '19:30:00', 'Halloween enquiries + orders', 'Planned'],
    131: [OCT28, 'Wednesday', 'Evening ', 'None', 'Nishane review post. ', 'Enagegement/ leads ',
          'Title: A gift from me to you. Publish the post featuring the fragrance. Encourage them to Messenger '
          'for prices and availablity. ', 'None ', 'NO', '8:OO PM ', 'Enquiries', 'Planned '],
}
ROW131_SHA = 'f1b0fad92b063001a7e7dcb951832f09e86a17fa515f43fbe802da17e25cb077'
HEADER_SHA = '762c623254660cdaa60de3ee38adc2218580e56e5ba5baf6c51fbe72d9b86e94'
B36 = 'b36a2126c91efc565a5fc57f462844885a95012507e9148097045c7b51a4a1d7'


def record(raw_row, header=HEADER, row=131, day='2026-10-28', slot='evening'):
    cells = [v.isoformat() if isinstance(v, datetime) else v for v in raw_row]
    return {'revision': 'source-row-exclusion-r1', 'source_file_id': FILE_ID, 'source_tab': TAB,
            'source_row': row, 'posting_date': day, 'slot': slot, 'source_sha256_at_authorization': B36,
            'raw_header_sha256': fingerprint(header), 'raw_row_sha256': fingerprint(cells),
            'raw_header': list(header), 'raw_row': cells,
            'authorization': 'Quentin: skip the Oct 28 evening Nishane review row 131.',
            'reason': 'explicit_user_instruction_skip_exact_source_row'}


class SourceRowExclusionTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.path = Path(self.tmp.name) / 'source.xlsx'
        self.base = dict(source_tab=TAB, source_file_id=FILE_ID, product_mappings={},
                         folder_routes={}, formats_approved=True)
        self.cfg = {**self.base, 'source_row_exclusions': [record(ROWS[131])]}
        self.rows = copy.deepcopy(ROWS)

    def workbook(self, header=HEADER, title_extra=None):
        book = openpyxl.Workbook(); sheet = book.active; sheet.title = TAB
        sheet.cell(1, 1, 'Title')
        if title_extra:
            sheet.cell(1, 20, title_extra)
        for c, h in enumerate(header, 1):
            sheet.cell(4, c, h)
        for r, values in self.rows.items():
            for c, v in enumerate(values, 1):
                sheet.cell(r, c, v)
        book.save(self.path); book.close()

    def read(self, cfg=None, dates=('2026-10-28',)):
        return read_schedule(self.path, self.cfg if cfg is None else cfg, posting_dates=set(dates),
                             excluded_graphic_tasks={'Simon'}, excluded_production_modes={'real_original_footage'})

    def assertStale(self, cfg=None):
        with self.assertRaisesRegex(ValueError, 'Row 131: source row exclusion is stale'):
            self.read(cfg)

    def test_fixture_reproduces_authorized_fingerprints(self):
        r = record(ROWS[131])
        self.assertEqual((r['raw_row_sha256'], r['raw_header_sha256']), (ROW131_SHA, HEADER_SHA))

    def test_literal_none_assignment_holds_without_exclusion(self):
        self.workbook()
        with self.assertRaisesRegex(ValueError, 'Row 131: named Graphic Task assignment needs explicit review'):
            self.read(self.base)

    def test_exact_exclusion_unblocks_peer_and_retains_proof(self):
        self.workbook(); before = self.path.read_bytes(); cfg = copy.deepcopy(self.cfg)
        q = self.read()
        self.assertEqual([(j['id'], j['source_row']) for j in q['jobs']], [('2026-10-28-midday', 129)])
        self.assertEqual(q['jobs'][0]['product'], 'Jacquemus Le Bambino (Small)')
        self.assertEqual([x['source_row'] for x in q['skipped_assignments']], [128, 130])
        [skip] = q['skipped_source_rows']
        self.assertEqual((skip['source_row'], skip['date'], skip['slot']), (131, '2026-10-28', 'evening'))
        self.assertEqual((skip['raw_row_sha256'], skip['raw_header_sha256']), (ROW131_SHA, HEADER_SHA))
        self.assertEqual(skip['raw_row'][3], 'None'); self.assertEqual(skip['raw_header'], HEADER)
        self.assertEqual(skip['source_sha256_at_authorization'], B36)
        self.assertEqual(skip['source_sha256'], q['source_sha256'])
        self.assertEqual(skip['reason'], 'explicit_user_instruction_skip_exact_source_row')
        self.assertIn('row 131', skip['authorization']); self.assertFalse(skip['mapped_job'])
        self.assertEqual(q['posting_dates'], ['2026-10-28'])
        self.assertNotIn(131, [x['source_row'] for x in q['delivery_header_projection']['assignment_values']])
        self.assertEqual(self.path.read_bytes(), before); self.assertEqual(self.cfg, cfg)

    def test_any_changed_row_cell_is_stale(self):
        for column, value in [(3, 'Quentin'), (3, 'None '), (3, None), (0, datetime(2026, 10, 29)),
                              (2, 'Evening'), (4, 'Nishane review post.'), (11, 'Planned'), (12, 'extra')]:
            with self.subTest(column=column, value=value):
                self.rows = copy.deepcopy(ROWS)
                cells = self.rows[131]
                cells.extend([None] * (column + 1 - len(cells)))
                cells[column] = value
                self.workbook(); self.assertStale()

    def test_header_and_source_identity_mismatch_is_stale(self):
        self.workbook(header=HEADER[:-1] + ['Status ']); self.assertStale()
        self.workbook()
        for key, value in (('source_file_id', 'another-file'), ('source_tab', 'Another tab')):
            with self.subTest(key=key):
                cfg = copy.deepcopy(self.cfg); cfg['source_row_exclusions'][0][key] = value
                self.assertStale(cfg)

    def test_moved_or_deleted_row_is_stale(self):
        self.rows[132] = self.rows.pop(131); self.workbook(); self.assertStale()
        self.rows = copy.deepcopy(ROWS); del self.rows[131]; self.workbook()
        with self.assertRaisesRegex(ValueError, r'Row 131: source row exclusion is stale \(row deleted\)'):
            self.read()

    def test_unrelated_workbook_change_keeps_exact_row_excluded(self):
        self.rows[129][4] = 'Jacquemus Le Chiquito'
        self.workbook(title_extra='far right note widens every row')
        q = self.read()
        self.assertNotEqual(q['source_sha256'], B36)
        self.assertEqual(q['skipped_source_rows'][0]['raw_row_sha256'], ROW131_SHA)
        self.assertEqual([j['product'] for j in q['jobs']], ['Jacquemus Le Chiquito'])

    def test_other_day_scope_ignores_exclusion(self):
        self.rows[132] = [datetime(2026, 10, 29), 'Thursday', 'Morning', 'Quentin', 'Dior perfume', 'Reel',
                          'Publish.', 'Create.', 'NO', '9:00 AM', 'Awareness', 'Planned']
        self.workbook()
        self.assertEqual(self.read(dates=('2026-10-29',)), self.read(self.base, dates=('2026-10-29',)))
        self.assertNotIn('skipped_source_rows', self.read(dates=('2026-10-29',)))
        del self.rows[131]; self.workbook()  # out-of-scope records are never checked
        self.assertEqual(len(self.read(dates=('2026-10-29',))['jobs']), 1)

    def test_absent_and_empty_config_preserve_historical_output(self):
        del self.rows[131]; self.workbook()
        historical = self.read(self.base)
        self.assertEqual(self.read({**self.base, 'source_row_exclusions': []}), historical)
        self.assertNotIn('skipped_source_rows', historical)

    def test_malformed_or_duplicate_records_fail(self):
        self.workbook(); good = record(ROWS[131])
        cases = {'extra_key': {**good, 'note': 'x'}, 'missing_key': {k: v for k, v in good.items() if k != 'reason'},
                 'revision': {**good, 'revision': 'r2'}, 'row_bool': {**good, 'source_row': True},
                 'row_str': {**good, 'source_row': '131'}, 'row_header': {**good, 'source_row': 4},
                 'date': {**good, 'posting_date': '2026-10-29'}, 'slot': {**good, 'slot': 'midday'},
                 'row_hash': {**good, 'raw_row_sha256': '0' * 64}, 'audit_hash': {**good, 'source_sha256_at_authorization': 'b36'},
                 'untrimmed': {**good, 'raw_row': good['raw_row'] + [None]}, 'empty_reason': {**good, 'authorization': ' '}}
        for name, bad in cases.items():
            with self.subTest(name), self.assertRaisesRegex(ValueError, 'Invalid source row exclusion'):
                self.read({**self.base, 'source_row_exclusions': [bad]})
        with self.assertRaisesRegex(ValueError, 'duplicate exclusion for source row 131'):
            self.read({**self.base, 'source_row_exclusions': [good, copy.deepcopy(good)]})
        with self.assertRaisesRegex(ValueError, 'must be a list'):
            self.read({**self.base, 'source_row_exclusions': good})

    def test_simon_and_real_footage_exclusions_still_apply(self):
        self.rows[132] = [datetime(2026, 10, 29), 'Thursday', 'Extra Reel', 'Quentin', 'Dior perfume', 'Reel',
                          'Publish.', 'Use original product footage.', 'NO', '9:00 AM', 'Awareness', 'Planned']
        self.workbook()
        q = self.read(dates=('2026-10-28', '2026-10-29'))
        self.assertEqual([j['id'] for j in q['jobs']], ['2026-10-28-midday'])
        self.assertEqual([x['source_row'] for x in q['skipped_assignments']], [128, 130])
        self.assertEqual([x['source_row'] for x in q['skipped_production_modes']], [132])
        self.assertEqual([x['source_row'] for x in q['skipped_source_rows']], [131])

    def test_unscoped_parse_matches_raw_row_before_projection(self):
        header = HEADERS[:11]
        def plain(cells):
            return cells[:3] + cells[4:]
        self.rows = {129: plain(ROWS[129]), 130: plain(ROWS[130]), 131: plain(ROWS[131])}
        self.workbook(header=header)
        cfg = {**self.base, 'source_row_exclusions': [record(self.rows[131], header=header)]}
        with self.assertRaisesRegex(ValueError, 'Duplicate posting slot: 2026-10-28-evening'):
            read_schedule(self.path, self.base)
        q = read_schedule(self.path, cfg)
        self.assertEqual([j['source_row'] for j in q['jobs']], [129, 130])
        self.assertEqual(q['skipped_source_rows'][0]['raw_row'][3], 'Nishane review post. ')


if __name__ == '__main__':
    unittest.main()

"""AGENTS r128: only rows whose Graphic Task is exactly Quentin (after str.strip()) are produced.

Synthetic openpyxl workbooks in throwaway roots; the real parser, effective scope and live
snapshot run unmodified. Only the Drive-mount path lookup (desktop_delivery.config_paths) is
pointed at the temporary workbook for the live gates.
"""
import copy
import hashlib
import json
import sys
import tempfile
import unittest
from datetime import datetime
from pathlib import Path
from unittest.mock import patch

import openpyxl

TESTS = Path(__file__).resolve().parent
sys.path.insert(0, str(TESTS.parent / 'scripts'))
sys.path.insert(0, str(TESTS))
import assignment_delivery_source
import desktop_delivery
import production_scope
from read_schedule import expand_multi_perfume_jobs, fingerprint, read_schedule
from test_production_scope import CHILDREN, FRIDAY, exception, week_queue
import test_source_row_exclusions as row_exclusions

FID, TAB, DAY = 'workbook-file-id', 'Posting Schedule Sep+Oct 26', '2026-10-14'
HEADER = ['Date', 'Day', 'Post Slot', 'Graphic Task ', 'Product / Topic', 'Content Type', 'Marketer Action',
          'Graphic Designer Task', 'Boost?', 'Post Time', 'Primary Goal', 'Status']
WED = datetime(2026, 10, 14)
SIMON = 'explicit_user_instruction_skip_Simon_continue_Quentin'
BASE = dict(source_tab=TAB, source_file_id=FID, product_mappings={}, folder_routes={}, formats_approved=True)


def cells(slot, assignment, product='Perfume', when=WED):
    return [when, 'Wednesday', slot, assignment, product, 'New perfume', 'Publish.', 'Create.', 'NO', '9:00 AM',
            'Awareness', 'Planned']


def write(path, rows, header=HEADER):
    book = openpyxl.Workbook()
    sheet = book.active
    sheet.title = TAB
    sheet.cell(1, 1, 'Title')
    for c, h in enumerate(header, 1):
        sheet.cell(4, c, h)
    for r, values in rows.items():
        for c, v in enumerate(values, 1):
            if v is not None:
                sheet.cell(r, c, v)
    book.save(path)
    book.close()


def no_column(values):
    return values[:3] + values[4:]


class Workbook(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()
        self.path = self.root / 'source.xlsx'

    def read(self, cfg=None, dates=(DAY,), **policy):
        policy = policy or {'required_graphic_task': 'Quentin'}
        before = hashlib.sha256(self.path.read_bytes()).hexdigest()
        try:
            return read_schedule(self.path, BASE if cfg is None else cfg, posting_dates=set(dates),
                                 excluded_graphic_tasks={'Simon'},
                                 excluded_production_modes={'real_original_footage'}, **policy)
        finally:
            self.assertEqual(hashlib.sha256(self.path.read_bytes()).hexdigest(), before, 'workbook bytes changed')

    def legacy(self, cfg=None, dates=(DAY,)):
        """The unchanged Simon-only mode kept for pinned historical workbooks."""
        return read_schedule(self.path, BASE if cfg is None else cfg, posting_dates=set(dates),
                             excluded_graphic_tasks={'Simon'}, excluded_production_modes={'real_original_footage'})


class ParserTests(Workbook):
    def test_exact_quentin_after_strip_is_produced_with_raw_value_kept(self):
        values = {'morning': 'Quentin', 'midday': ' Quentin\t', 'evening': 'Quentin\xa0'}
        write(self.path, {5 + i: cells(s.title(), v) for i, (s, v) in enumerate(values.items())})
        q = self.read()
        self.assertEqual([j['id'] for j in q['jobs']], [f'{DAY}-{s}' for s in values])
        self.assertEqual(q['skipped_assignments'], [])
        self.assertEqual([v['raw_assignment'] for v in q['delivery_header_projection']['assignment_values']],
                         list(values.values()))
        self.assertEqual(q['required_graphic_task']['value'], 'Quentin')

    def test_every_other_value_is_excluded_and_recorded_not_held(self):
        cases = [(None, 'r128_graphic_task_blank'), ('   ', 'r128_graphic_task_blank'),
                 ('None', 'r128_graphic_task_literal_None'), (' None ', 'r128_graphic_task_literal_None'),
                 ('none', 'r128_graphic_task_other_assignee'), ('quentin', 'r128_graphic_task_other_assignee'),
                 ('QUENTIN', 'r128_graphic_task_other_assignee'),
                 ('Quentin Lechasles', 'r128_graphic_task_other_assignee'),
                 ('Quentin/Simon', 'r128_graphic_task_other_assignee'),
                 ('Quentin​', 'r128_graphic_task_other_assignee'),
                 ('Quéntin', 'r128_graphic_task_other_assignee'), ('Anna', 'r128_graphic_task_other_assignee'),
                 (0, 'r128_graphic_task_not_string'), (1.5, 'r128_graphic_task_not_string'),
                 (True, 'r128_graphic_task_not_string'), (datetime(2026, 1, 2), 'r128_graphic_task_not_string'),
                 ('Simon', SIMON), (' Simon ', SIMON)]
        for value, reason in cases:
            with self.subTest(value=value):
                write(self.path, {5: cells('Morning', 'Quentin'), 6: cells('Evening', value)})
                q = self.read()
                self.assertEqual([j['id'] for j in q['jobs']], [f'{DAY}-morning'])
                [skip] = q['skipped_assignments']
                self.assertEqual((skip['source_row'], skip['date'], skip['reason'], skip['mapped_job']),
                                 (6, DAY, reason, False))
                expected = value.isoformat() if isinstance(value, datetime) else value
                self.assertEqual(skip['raw_assignment'], expected)
                self.assertEqual(skip['raw_row'][3], expected)
                self.assertEqual(skip['issues'], [])
                json.dumps(q)  # JSON-serializable record

    def test_empty_string_cell_is_blank(self):
        write(self.path, {5: cells('Morning', 'Quentin'), 6: cells('Evening', '')})
        q = self.read()
        [skip] = q['skipped_assignments']
        self.assertIn(skip['raw_assignment'], (None, ''))
        self.assertEqual(skip['reason'], 'r128_graphic_task_blank')

    def test_excluded_rows_skip_slot_product_duplicate_and_column_checks(self):
        bad = cells('Afternoon', None, product=None) + [None, None, 'stray']
        for order in ((cells('Morning', 'Quentin'), cells('Morning', 'Anna')),
                      (cells('Morning', 'Anna'), cells('Morning', 'Quentin'))):
            with self.subTest(order=order[0][3]):
                write(self.path, {5: order[0], 6: order[1], 7: bad})
                q = self.read()
                self.assertEqual([(j['id'], j['product']) for j in q['jobs']], [(f'{DAY}-morning', 'Perfume')])
                issues = {x['source_row']: x['issues'] for x in q['skipped_assignments']}
                self.assertEqual(issues[7], ['unsupported_post_slot', 'nonempty_unheaded_source_columns'])
        # The same bad row under exactly Quentin still fails closed.
        write(self.path, {5: cells('Afternoon', 'Quentin')})
        with self.assertRaisesRegex(ValueError, 'unexpected slot'):
            self.read()

    def test_all_excluded_date_is_observed_with_no_jobs(self):
        write(self.path, {5: cells('Morning', None), 6: cells('Evening', 'Simon')})
        q = self.read()
        self.assertEqual((q['jobs'], q['posting_dates']), ([], [DAY]))
        self.assertEqual([x['source_row'] for x in q['skipped_assignments']], [5, 6])

    def test_out_of_scope_and_malformed_dates_stay_honest(self):
        write(self.path, {5: cells('Morning', 'Quentin'), 6: cells('Morning', None, when=datetime(2026, 10, 15))})
        q = self.read()
        self.assertEqual(q['skipped_assignments'], [])
        self.assertEqual([x['source_row'] for x in q['out_of_scope']], [6])
        write(self.path, {5: cells('Morning', 'Quentin'), 6: [None] + cells('Evening', 'Simon')[1:]})
        with self.assertRaisesRegex(ValueError, 'Row 6: nonempty row lacks a parseable date'):
            self.read()

    def test_missing_column_fails_closed_but_pinned_headerless_parse_is_unchanged(self):
        write(self.path, {5: no_column(cells('Morning', 'Quentin'))}, header=no_column(HEADER))
        with self.assertRaisesRegex(ValueError, 'AGENTS r128: Graphic Task column missing'):
            self.read()
        # Legacy historical mode (pinned predecessor workbooks such as Cartier R3) still parses.
        q = self.legacy()
        self.assertEqual([j['id'] for j in q['jobs']], [f'{DAY}-morning'])
        self.assertNotIn('delivery_header_projection', q)

    def test_policy_combinations_are_explicit(self):
        write(self.path, {5: cells('Morning', 'Quentin')})
        for kwargs in ({'required_graphic_task': 'Quentin'},
                       {'required_graphic_task': 'quentin', 'excluded_graphic_tasks': {'Simon'}},
                       {'required_graphic_task': 'Quentin', 'excluded_graphic_tasks': {'Simon'}, 'posting_dates': None}):
            with self.subTest(kwargs=kwargs), self.assertRaises(ValueError):
                read_schedule(self.path, BASE, **{'posting_dates': {DAY}, **kwargs})

    def test_simon_records_and_jobs_are_identical_to_the_legacy_mode(self):
        write(self.path, {5: cells('Morning', 'Quentin '), 6: cells('Midday', 'Simon '), 7: cells('Evening', 'Quentin')})
        new, old = self.read(), self.legacy()
        self.assertEqual(new['jobs'], old['jobs'])
        self.assertEqual(fingerprint(new['skipped_assignments']), fingerprint(old['skipped_assignments']))
        self.assertEqual(new['delivery_header_projection'], old['delivery_header_projection'])

    def test_row_exclusion_still_matches_first(self):
        rx = row_exclusions
        rows = copy.deepcopy(rx.ROWS)
        write(self.path, rows, header=rx.HEADER)
        cfg = {**BASE, 'source_file_id': rx.FILE_ID, 'source_row_exclusions': [rx.record(rx.ROWS[131])]}
        q = self.read(cfg, dates=('2026-10-28',))
        self.assertEqual([j['source_row'] for j in q['jobs']], [129])
        self.assertEqual([x['source_row'] for x in q['skipped_source_rows']], [131])
        self.assertEqual([(x['source_row'], x['reason']) for x in q['skipped_assignments']], [(128, SIMON), (130, SIMON)])
        # Without the record, r128 excludes row 131 itself instead of holding the date.
        q = self.read({**BASE, 'source_file_id': rx.FILE_ID}, dates=('2026-10-28',))
        self.assertEqual([j['source_row'] for j in q['jobs']], [129])
        self.assertIn((131, 'None', 'r128_graphic_task_literal_None'),
                      [(x['source_row'], x['raw_assignment'], x['reason']) for x in q['skipped_assignments']])

    def test_grouped_children_follow_the_parent_row(self):
        parent = f'{DAY}-evening'
        for value, produced in (('Quentin', True), ('', False), ('Simon', False)):
            with self.subTest(value=value):
                write(self.path, {5: cells('Evening', 'Quentin', product='A, B')})
                revision = self.read()['jobs'][0]['brief_revision']
                write(self.path, {5: cells('Evening', value, product='A, B')})
                cfg = {**BASE, 'product_selections': {parent: {'source_revision': revision, 'products': [
                    {'slug': 'a', 'product': 'A', 'product_type': 'perfume'},
                    {'slug': 'b', 'product': 'B', 'product_type': 'perfume'}]}}}
                q = self.read(cfg)
                children = [j for j in q['jobs'] if j.get('parent_job_id') == parent]
                self.assertEqual(len(children), 2 if produced else 0)
                self.assertTrue(all(j['source_row'] == 5 for j in children))
                self.assertEqual(bool(q.get('groups')), produced)


class MainCliTests(Workbook):
    """The read_schedule.py CLI on a current-format tab (Graphic Task column), real parser and real main.

    The CLI writes a proposal only: never data/queue.json, the review queue or any shared state.
    """

    def setUp(self):
        super().setUp()
        (self.root / 'config').mkdir()
        (self.root / 'data/state').mkdir(parents=True)
        (self.root / 'config/workflow.json').write_text(json.dumps({**BASE, 'planning': {'exceptions': []}}))
        (self.root / 'data/state/production-batches.json').write_text(json.dumps({'batches': [{
            'id': 'week-2026-10-12', 'week_start': '2026-10-12', 'status': 'active', 'authorization': 'test batch'}]}))
        # Canonical shared state that the CLI must never touch.
        (self.root / 'data/queue.json').write_text(json.dumps({'jobs': [{'id': 'history', 'brief_revision': 'old'}],
                                                                   'source_row_movements': []}))
        (self.root / 'data/review-queue.md').write_text('canonical review\n')
        day = lambda d: datetime(2026, 10, d)
        self.rows = {5: cells('Morning', 'Quentin', when=day(12)), 6: cells('Morning', 'Quentin', when=day(13)),
                     7: cells('Evening', 'Simon', when=day(13)), 8: cells('Morning', None, when=day(14)),
                     9: cells('Morning', ' Quentin ', when=day(16)), 10: cells('Midday', 'Quentin', when=day(26)),
                     11: cells('Evening', 'quentin', when=day(26))}

    def tree(self):
        return {str(p.relative_to(self.root)): (p.read_bytes() if p.is_file() else None)
                for p in sorted(self.root.rglob('*')) if 'outputs' not in p.parts}

    def run_main(self, *extra):
        import contextlib
        import io
        import read_schedule as rs
        argv = ['read_schedule.py', str(self.path), '--as-of', '2026-10-13', *extra]
        stdout = io.StringIO()
        with patch.object(rs, 'ROOT', self.root), patch.object(sys, 'argv', argv), \
                contextlib.redirect_stdout(stdout), contextlib.redirect_stderr(io.StringIO()):
            rs.main()
        return json.loads(stdout.getvalue())

    def test_default_writes_a_dated_proposal_and_reads_each_week_on_its_dates(self):
        write(self.path, self.rows)
        before, source = self.tree(), self.path.read_bytes()
        # The previous main route (unscoped legacy parse) cannot read this tab at all.
        with self.assertRaisesRegex(ValueError, 'Source columns changed'):
            read_schedule(self.path, BASE)
        printed = self.run_main()
        self.assertEqual(self.tree(), before)  # canonical queue, review and state byte-identical
        self.assertEqual(self.path.read_bytes(), source)
        out = self.root / 'outputs/schedule-proposals/2026-10-13/queue.proposal.json'
        self.assertEqual(printed['proposal'], str(out))
        self.assertTrue(printed['source_unchanged'] and printed['proposal_only'])
        self.assertTrue((out.parent / 'review-queue.proposal.md').is_file())
        proposal = json.loads(out.read_text())
        self.assertTrue(proposal['proposal_only'])
        self.assertEqual(proposal['source_sha256'], hashlib.sha256(source).hexdigest())
        weeks = proposal['planning']['weeks']
        self.assertEqual([w['week_start'] for w in weeks], ['2026-10-12', '2026-10-26'])
        self.assertEqual(weeks[0]['remaining_from'], '2026-10-13')
        # The all-excluded 14th has source rows: imported and accounted, never reported missing.
        self.assertEqual(weeks[0]['posting_dates'], ['2026-10-13', '2026-10-14', '2026-10-16'])
        self.assertEqual(weeks[0]['missing_dates'], ['2026-10-15', '2026-10-17', '2026-10-18'])
        self.assertEqual(weeks[1]['missing_dates'], [f'2026-10-{d}' for d in range(27, 32)] + ['2026-11-01'])
        first, second = proposal['week_imports']
        self.assertEqual((first['status'], second['status']), ('imported', 'imported'))
        self.assertEqual(first['import']['posting_dates'], ['2026-10-13', '2026-10-14', '2026-10-16'])
        self.assertEqual(second['import']['posting_dates'], ['2026-10-26'])
        self.assertEqual([j['id'] for j in first['import']['jobs']], ['2026-10-13-morning', '2026-10-16-morning'])
        self.assertEqual([(x['source_row'], x['raw_assignment'], x['reason']) for x in first['import']['skipped_assignments']],
                         [(7, 'Simon', SIMON), (8, None, 'r128_graphic_task_blank')])
        self.assertEqual([j['id'] for j in second['import']['jobs']], ['2026-10-26-midday'])
        self.assertEqual([(x['source_row'], x['reason']) for x in second['import']['skipped_assignments']],
                         [(11, 'r128_graphic_task_other_assignee')])
        self.assertEqual(second['import']['required_graphic_task']['value'], 'Quentin')
        self.assertNotIn('jobs', proposal)  # no merged queue: root reconciles each week import

    def test_failed_week_is_held_with_its_reason_and_the_other_week_continues(self):
        self.rows[12] = cells('Morning', 'Quentin', when=datetime(2026, 10, 16))  # duplicate 16th morning
        write(self.path, self.rows)
        before = self.tree()
        printed = self.run_main('--label', 'held-check')
        self.assertEqual(self.tree(), before)
        proposal = json.loads((self.root / 'outputs/schedule-proposals/2026-10-13-held-check/queue.proposal.json').read_text())
        held, normal = proposal['week_imports']
        self.assertEqual((held['week_start'], held['status']), ('2026-10-12', 'held'))
        self.assertIn('Duplicate posting slot: 2026-10-16-morning', held['reason'])
        self.assertNotIn('import', held)
        self.assertEqual((normal['status'], [j['id'] for j in normal['import']['jobs']]), ('imported', ['2026-10-26-midday']))
        self.assertEqual(printed['entries'], 1)

    def test_week_without_source_rows_is_not_imported(self):
        write(self.path, {r: v for r, v in self.rows.items() if v[0] < datetime(2026, 10, 20)})
        proposal = json.loads(Path(self.run_main()['proposal']).read_text())
        empty = proposal['week_imports'][1]
        self.assertEqual((empty['status'], empty['posting_dates']), ('no_source_rows', []))
        self.assertEqual(empty['missing_dates'], [f'2026-10-{d}' for d in range(26, 32)] + ['2026-11-01'])
        self.assertNotIn('import', empty)

    def test_shared_state_outputs_and_aliases_are_refused_before_any_write(self):
        write(self.path, self.rows)
        (self.root / 'alias').symlink_to(self.root / 'data', target_is_directory=True)
        (self.root / 'queue-link.json').symlink_to(self.root / 'data/queue.json')
        before = self.tree()
        for flag, path in (('--output', 'data/queue.json'), ('--report', 'data/review-queue.md'),
                           ('--output', 'data/state/queue.json'), ('--output', 'config/proposal.json'),
                           ('--output', 'alias/queue.json'), ('--report', 'alias/review-queue.md'),
                           ('--output', 'queue-link.json'), ('--output', 'outputs/../data/queue.json')):
            with self.subTest(flag=flag, path=path), self.assertRaises(SystemExit):
                self.run_main(flag, str(self.root / path))
            self.assertEqual(self.tree(), before)
            self.assertFalse((self.root / 'outputs').exists())


def job(job_id, row, **extra):
    raw = {'Product / Topic': 'Perfume', 'Post Slot': job_id[11:].title()}
    return {'id': job_id, 'source_row': row, 'date': job_id[:10], 'slot': job_id[11:], 'product': 'Perfume',
            'source': raw, 'brief_revision': fingerprint(raw), 'issues': [], 'drive_route': None, **extra}


class EffectiveScopeTests(unittest.TestCase):
    CFG = {'production_scope': {'exceptions': {}, 'primaries': {}}}

    def test_recorded_assignment_is_exact_and_absent_evidence_defers_to_live(self):
        cases = [('2026-10-12-morning', None, 'ordinary'),
                 ('2026-10-12-midday', {'source_row': 2, 'raw_assignment': 'Quentin '}, 'ordinary'),
                 ('2026-10-12-evening', {'source_row': 3, 'raw_assignment': ' Simon '}, SIMON),
                 ('2026-10-13-morning', {'source_row': 4, 'raw_assignment': ''}, 'r128_graphic_task_blank'),
                 ('2026-10-13-midday', {'source_row': 5, 'raw_assignment': None}, 'r128_graphic_task_blank'),
                 ('2026-10-13-evening', {'source_row': 6, 'raw_assignment': 'None'}, 'r128_graphic_task_literal_None'),
                 ('2026-10-14-morning', {'source_row': 7, 'raw_assignment': 'quentin'}, 'r128_graphic_task_other_assignee'),
                 ('2026-10-14-midday', {'source_row': 8, 'raw_assignment': 5}, 'r128_graphic_task_not_string'),
                 ('2026-10-14-evening', {'source_row': 9}, 'r128_source_assignment_invalid'),
                 ('2026-10-15-morning', 'Quentin', 'r128_source_assignment_invalid')]
        jobs = [job(i, n, **({} if a is None else {'source_assignment': a})) for n, (i, a, _) in enumerate(cases, 1)]
        scope = production_scope.effective_production({'jobs': jobs}, self.CFG)
        excluded = {e['job']: e for e in scope['excluded']}
        for job_id, _, expected in cases:
            with self.subTest(job=job_id):
                if expected == 'ordinary':
                    self.assertIn(job_id, {j['id'] for j in scope['ordinary']})
                else:
                    self.assertEqual(excluded[job_id]['reason'], expected)
        # Historical Simon exclusion keeps its exact shape; r128 records add row and raw value.
        self.assertEqual(excluded['2026-10-12-evening'], {'job': '2026-10-12-evening', 'reason': SIMON})
        self.assertEqual(excluded['2026-10-13-evening'], {'job': '2026-10-13-evening',
                         'reason': 'r128_graphic_task_literal_None', 'source_row': 6, 'raw_assignment': 'None'})

    def test_excluded_group_parent_excludes_children_draft_and_bindings(self):
        queue, cfg, parent = week_queue()
        blank = copy.deepcopy(parent)
        blank['source_assignment'] = {'source_row': 86, 'raw_assignment': ''}
        plain = [j for j in queue['jobs'] if not j.get('parent_job_id')]
        expanded = expand_multi_perfume_jobs({'jobs': plain + [blank]}, cfg)
        scope = production_scope.effective_production(expanded, {**cfg, **exception(parent)})
        self.assertEqual(scope['exception_drafts'], [])
        self.assertFalse({j['id'] for j in scope['ordinary']} & set(CHILDREN))
        self.assertEqual({e['job'] for e in scope['excluded']}, set(CHILDREN))
        self.assertIn('binding_on_excluded_source_row', {n['reason'] for n in scope['notices']})
        self.assertEqual(len(scope['ordinary']), 17)


class LoadEffectiveTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        (self.root / 'config').mkdir()
        (self.root / 'data').mkdir()
        self.queue, self.cfg, self.parent = week_queue()

    def load(self, cfg, queue):
        (self.root / 'config/workflow.json').write_text(json.dumps(cfg))
        (self.root / 'data/queue.json').write_text(json.dumps(queue))
        return production_scope.load_effective(self.root)[0]

    def primary(self):
        return {**self.cfg, 'production_scope': {'exceptions': {}, 'primaries': {FRIDAY: {
            'status': 'approved', 'authorization': 'test', 'source_row': 86,
            'brief_revision': self.parent['brief_revision'], 'job': CHILDREN[0]}}}}

    def test_positive_child_cannot_bypass_an_excluded_parent(self):
        queue = copy.deepcopy(self.queue)
        queue['groups'][0]['source_job']['source_assignment'] = {'source_row': 86, 'raw_assignment': 'Simon'}
        for child in queue['jobs']:
            if child.get('parent_job_id'):
                child['source_assignment'] = {'source_row': 86, 'raw_assignment': 'Quentin'}
        scope = self.load(self.primary(), queue)
        self.assertFalse({j['id'] for j in scope['ordinary']} & set(CHILDREN))
        self.assertEqual(production_scope.classify(scope, CHILDREN[0])[0], 'excluded')

    def test_conflicting_or_nonstring_child_is_held(self):
        self.assertEqual(production_scope.classify(self.load(self.primary(), self.queue), CHILDREN[0])[0], 'ordinary')
        for value in ('Simon', '', 7):
            with self.subTest(value=value):
                queue = copy.deepcopy(self.queue)
                child = next(j for j in queue['jobs'] if j['id'] == CHILDREN[0])
                child['source_assignment'] = {'source_row': 86, 'raw_assignment': value}
                bucket, entry = production_scope.classify(self.load(self.primary(), queue), CHILDREN[0])
                self.assertEqual((bucket, entry['reason']), ('held', 'r128_child_assignment_differs_from_parent'))


class LiveGateTests(Workbook):
    def setUp(self):
        super().setUp()
        (self.root / 'config').mkdir()
        (self.root / 'data').mkdir()
        self.cfg = {**BASE, 'production_scope': {'exceptions': {}, 'primaries': {}}}
        (self.root / 'config/workflow.json').write_text(json.dumps(self.cfg))
        write(self.path, {5: cells('Morning', 'Quentin'), 6: cells('Midday', ' Quentin '), 7: cells('Evening', None)})
        # Pre-column style queue: jobs carry no recorded source_assignment (like the 63 historical jobs).
        self.jobs = self.read()['jobs']
        (self.root / 'data/queue.json').write_text(json.dumps({'jobs': self.jobs}))
        p = patch.object(desktop_delivery, 'config_paths', lambda cfg: (self.root, self.path))
        p.start()
        self.addCleanup(p.stop)

    def require(self, job_id):
        return production_scope.require_new_production(self.root, job_id, purpose='test')

    def test_fresh_live_quentin_admits_queue_job_without_recorded_assignment(self):
        self.assertNotIn('source_assignment', self.jobs[0])
        self.assertEqual(self.require(f'{DAY}-morning')['status'], 'ordinary')
        self.assertEqual(self.require(f'{DAY}-midday')['status'], 'ordinary')

    def test_live_change_after_queueing_holds(self):
        for value in (None, '', 'None', 'Simon', 'quentin'):
            with self.subTest(value=value):
                write(self.path, {5: cells('Morning', value), 6: cells('Midday', ' Quentin '), 7: cells('Evening', None)})
                with self.assertRaisesRegex(ValueError, 'AGENTS r128'):
                    self.require(f'{DAY}-morning')
                live = assignment_delivery_source.snapshot(self.path, self.cfg, self.jobs)
                self.assertNotIn(f'{DAY}-morning', live['expected'])
                self.assertIn(f'{DAY}-midday', live['expected'])

    def test_removed_column_or_missing_workbook_holds(self):
        write(self.path, {r: no_column(cells(s, 'Quentin')) for r, s in ((5, 'Morning'), (6, 'Midday'))},
              header=no_column(HEADER))
        live = assignment_delivery_source.snapshot(self.path, self.cfg, self.jobs)
        self.assertIn(DAY, live['held_dates'])
        with self.assertRaisesRegex(ValueError, 'AGENTS r128'):
            self.require(f'{DAY}-morning')
        self.path.unlink()
        with self.assertRaisesRegex(ValueError, 'AGENTS r128'):
            self.require(f'{DAY}-morning')

    def test_recorded_exclusion_is_never_promoted_by_live_quentin(self):
        jobs = copy.deepcopy(self.jobs)
        jobs[0]['source_assignment'] = {'source_row': 5, 'raw_assignment': 'Simon'}
        (self.root / 'data/queue.json').write_text(json.dumps({'jobs': jobs}))
        with self.assertRaisesRegex(ValueError, f'AGENTS r110: {DAY}-morning is not ordinary'):
            self.require(f'{DAY}-morning')

    def test_live_row_carries_exact_assignment_for_source_gates(self):
        row = production_scope._live_row(self.cfg, self.jobs[1])
        self.assertEqual(row['raw_assignment'], ' Quentin ')
        write(self.path, {5: cells('Morning', 'Quentin'), 6: cells('Midday', 'Anna'), 7: cells('Evening', None)})
        with self.assertRaisesRegex(ValueError, 'live row/assignment/brief differs'):
            production_scope._live_row(self.cfg, self.jobs[1])


if __name__ == '__main__':
    unittest.main()

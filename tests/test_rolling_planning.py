import hashlib
import json
import sys
import tempfile
import unittest
from datetime import date
from pathlib import Path
from unittest import mock
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import read_schedule as rs
import state_patch as sp
from planning import planning_weeks, selected_week

EXCEPTION = {'id': 'nextweek-user-request-20261009', 'week_start': '2026-10-12', 'approved_on': '2026-10-09',
             'expires_on': '2026-10-18', 'status': 'approved', 'scope': 'planning_buffer_only',
             'authorization': 'User requests next week workflow'}
# The configured read-only source identity (config/workflow.json); main records it in every proposal.
SOURCE = {'source_tab': 'Posting Schedule Sep+Oct 26', 'source_file_id': '1UdXglbEYSvwaWBtGNWxq43bkP6d4CY_N'}
BATCH = {'id': 'week-2026-10-19', 'week_start': '2026-10-19', 'status': 'active',
         'authorization': "User's 12 October clarification"}


def starts(weeks):
    return [w['week_start'] for w in weeks]


class PlanningWeeksTests(unittest.TestCase):
    def test_oct12_exception_keeps_normal_week(self):
        weeks = planning_weeks(date(2026, 10, 12), [EXCEPTION])
        self.assertEqual(starts(weeks), ['2026-10-12', '2026-10-19'])
        self.assertEqual(weeks[0]['exception_id'], EXCEPTION['id'])
        self.assertEqual(weeks[1], {'week_start': '2026-10-19', 'exception_id': None,
                                    'sources': [{'kind': 'normal_target', 'id': None}],
                                    'remaining_from': '2026-10-19'})
        # Historical selection is unchanged.
        self.assertEqual(selected_week(date(2026, 10, 12), [EXCEPTION]), (date(2026, 10, 12), EXCEPTION['id']))

    def test_oct13_active_batch_survives_rollover(self):
        weeks = planning_weeks(date(2026, 10, 13), [EXCEPTION], [BATCH])
        self.assertEqual(starts(weeks), ['2026-10-12', '2026-10-19', '2026-10-26'])
        self.assertEqual(weeks[0]['remaining_from'], '2026-10-13')
        self.assertEqual(weeks[1]['sources'], [{'kind': 'active_batch', 'id': BATCH['id']}])
        self.assertEqual(weeks[2]['sources'], [{'kind': 'normal_target', 'id': None}])

    def test_started_batch_week_stays_without_catch_up(self):
        weeks = planning_weeks(date(2026, 10, 21), [EXCEPTION], [BATCH])
        self.assertEqual(starts(weeks), ['2026-10-19', '2026-11-02'])
        self.assertEqual(weeks[0]['remaining_from'], '2026-10-21')
        self.assertEqual(starts(planning_weeks(date(2026, 10, 26), [EXCEPTION], [BATCH])), ['2026-11-02'])

    def test_completed_or_cancelled_batch_drops(self):
        for status in ('completed', 'cancelled'):
            weeks = planning_weeks(date(2026, 10, 13), [EXCEPTION], [{**BATCH, 'status': status}])
            self.assertEqual(starts(weeks), ['2026-10-12', '2026-10-26'])

    def test_exception_expiry(self):
        self.assertEqual(starts(planning_weeks(date(2026, 10, 19), [EXCEPTION])), ['2026-10-26'])
        self.assertEqual(starts(planning_weeks(date(2026, 10, 8), [EXCEPTION])), ['2026-10-19'])

    def test_same_week_combines_provenance(self):
        weeks = planning_weeks(date(2026, 10, 12), [EXCEPTION],
                               [BATCH, {**BATCH, 'id': 'other', 'week_start': '2026-10-12'}])
        self.assertEqual(starts(weeks), ['2026-10-12', '2026-10-19'])
        self.assertEqual([s['kind'] for s in weeks[0]['sources']], ['exception', 'active_batch'])
        self.assertEqual([s['kind'] for s in weeks[1]['sources']], ['normal_target', 'active_batch'])
        self.assertEqual(weeks[0]['exception_id'], EXCEPTION['id'])

    def test_malformed_batches_fail_closed(self):
        bad = [{**BATCH, 'authorization': ' '}, {**BATCH, 'id': ''}, {**BATCH, 'status': 'paused'},
               {**BATCH, 'week_start': '2026-10-20'}, {**BATCH, 'week_start': 'soon'},
               {k: v for k, v in BATCH.items() if k != 'authorization'}, 'week-2026-10-19',
               {**BATCH, 'status': 'completed', 'authorization': ''}]
        for batch in bad:
            with self.assertRaises(ValueError, msg=batch):
                planning_weeks(date(2026, 10, 13), [], [batch])
        with self.assertRaises(ValueError):
            planning_weeks(date(2026, 10, 13), [], [BATCH, dict(BATCH)])

    def test_malformed_exceptions_fail_closed_and_unapproved_skip(self):
        with self.assertRaises(ValueError):
            planning_weeks(date(2026, 10, 12), [{**EXCEPTION, 'authorization': ''}])
        with self.assertRaises(ValueError):
            planning_weeks(date(2026, 10, 12), [{**EXCEPTION, 'expires_on': '2026-12-31'}])
        self.assertEqual(starts(planning_weeks(date(2026, 10, 12), [{**EXCEPTION, 'status': 'proposed'}])),
                         ['2026-10-19'])


def job(day, slot='morning'):
    return {'id': f'{day}-{slot}', 'date': day, 'slot': slot, 'product': 'P', 'source_row': 5,
            'brief_revision': 'r', 'source': {'Post Time': '9:00', 'Graphic Designer Task': 't'}}


class ReadScheduleCliTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(); self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        (self.root / 'config').mkdir(); (self.root / 'data/state').mkdir(parents=True)
        (self.root / 'config/workflow.json').write_text(json.dumps({**SOURCE, 'planning': {'exceptions': [EXCEPTION]}}))
        self.snapshot = self.root / 'snap.xlsm'; self.snapshot.write_bytes(b'x')
        days = ['2026-10-12', '2026-10-13', '2026-10-14', '2026-10-15', '2026-10-16', '2026-10-18',
                '2026-10-19', '2026-10-20', '2026-10-21', '2026-10-22', '2026-10-23', '2026-10-24', '2026-10-25',
                '2026-10-26']
        self.queue = {'jobs': [job(d) for d in days], 'groups': []}
        self.scope = {k: [] for k in ('ordinary', 'exception_drafts', 'held', 'excluded')}
        self.scope['notices'] = [{'severity': 'warning', 'message': 'undated once', 'date': None},
                                 {'severity': 'warning', 'message': 'held 13', 'date': '2026-10-13'}]

    def run_cli(self, *args):
        argv = ['read_schedule.py', str(self.snapshot), '--output', str(self.root / 'q.json'),
                '--report', str(self.root / 'r.md'), *args]
        present = {j['date'] for j in self.queue['jobs']} | {g['date'] for g in self.queue['groups']}
        sha = hashlib.sha256(self.snapshot.read_bytes()).hexdigest()
        # Each scoped week read returns only its own dates' jobs, like the real parser.
        def parse_week(path, cfg, posting_dates, **policy):
            return {'source_sha256': sha, 'jobs': [j for j in json.loads(json.dumps(self.queue['jobs']))
                                                   if j['date'] in posting_dates], 'groups': []}
        with mock.patch.object(rs, 'ROOT', self.root), mock.patch.object(sys, 'argv', argv), \
                mock.patch.object(rs, 'source_dates', return_value=(sha, present)), \
                mock.patch.object(rs, 'read_schedule', side_effect=parse_week) as parse, \
                mock.patch('production_scope.effective_production', return_value=self.scope), \
                mock.patch('builtins.print'):
            rs.main()
        self.parse = parse
        return json.loads((self.root / 'q.json').read_text())['planning'], (self.root / 'r.md').read_text()

    def enroll(self, *batches):
        (self.root / 'data/state/production-batches.json').write_text(json.dumps({'batches': list(batches)}))

    def test_weeks_with_registry_and_missing_day(self):
        self.enroll(BATCH)
        planning, text = self.run_cli('--as-of', '2026-10-13')
        self.assertEqual(planning['selected_week_start'], '2026-10-12')
        self.assertEqual(planning['exception_id'], EXCEPTION['id'])
        self.assertEqual(starts(planning['weeks']), ['2026-10-12', '2026-10-19', '2026-10-26'])
        first = planning['weeks'][0]
        self.assertEqual(first['posting_dates'], ['2026-10-13', '2026-10-14', '2026-10-15', '2026-10-16', '2026-10-18'])
        self.assertEqual(first['missing_dates'], ['2026-10-17'])
        self.assertEqual(planning['weeks'][2]['missing_dates'], [f'2026-10-{d}' for d in range(27, 32)] + ['2026-11-01'])
        self.assertEqual(text.count('## Week of '), 3)
        self.assertEqual(text.count('undated once'), 1)
        self.assertEqual(text.count('held 13'), 1)
        self.assertIn('Remaining from 2026-10-13; earlier days are not caught up.', text)
        self.assertNotIn('| 2026-10-12 |', text)
        # AGENTS r128: one scoped parse per planning week on exactly its reported dates, never the unscoped legacy parse.
        policy = {'excluded_graphic_tasks': {'Simon'}, 'excluded_production_modes': {'real_original_footage'},
                  'required_graphic_task': 'Quentin'}
        self.assertEqual([c.kwargs for c in self.parse.call_args_list],
                         [{'posting_dates': set(w['posting_dates']), **policy} for w in planning['weeks']])

    def test_normal_week_flag_plans_only_normal(self):
        self.enroll(BATCH)
        planning, _ = self.run_cli('--as-of', '2026-10-13', '--normal-week')
        self.assertEqual(starts(planning['weeks']), ['2026-10-26'])
        self.assertEqual(planning['selected_week_start'], '2026-10-26')

    def test_two_active_exceptions_keep_all_weeks(self):
        second = {**EXCEPTION, 'id': 'second-exception', 'week_start': '2026-10-19', 'expires_on': '2026-10-25'}
        (self.root / 'config/workflow.json').write_text(
            json.dumps({**SOURCE, 'planning': {'exceptions': [second, EXCEPTION]}}))
        with self.assertRaises(ValueError):
            selected_week(date(2026, 10, 12), [second, EXCEPTION])
        planning, text = self.run_cli('--as-of', '2026-10-12')
        self.assertEqual(starts(planning['weeks']), ['2026-10-12', '2026-10-19'])
        self.assertEqual([w['exception_id'] for w in planning['weeks']], [EXCEPTION['id'], 'second-exception'])
        self.assertEqual(planning['weeks'][1]['sources'], [{'kind': 'normal_target', 'id': None},
                                                           {'kind': 'exception', 'id': 'second-exception'}])
        self.assertEqual((planning['selected_week_start'], planning['exception_id']),
                         ('2026-10-12', EXCEPTION['id']))
        self.assertEqual(planning['selected_week_basis'], 'earliest_active_exception_display_only')
        self.assertEqual(text.count('## Week of '), 2)
        planning, _ = self.run_cli('--as-of', '2026-10-12', '--normal-week')
        self.assertEqual(starts(planning['weeks']), ['2026-10-19'])
        self.assertEqual((planning['selected_week_start'], planning['exception_id']), ('2026-10-19', None))
        self.assertNotIn('selected_week_basis', planning)

    def test_single_exception_metadata_unchanged(self):
        planning, _ = self.run_cli('--as-of', '2026-10-12')
        self.assertEqual((planning['selected_week_start'], planning['exception_id']),
                         ('2026-10-12', EXCEPTION['id']))
        self.assertNotIn('selected_week_basis', planning)

    def test_week_without_source_rows_reports_all_missing(self):
        self.queue['jobs'] = [j for j in self.queue['jobs'] if j['date'] < '2026-10-19']
        planning, text = self.run_cli('--as-of', '2026-10-12')
        empty = planning['weeks'][1]
        self.assertEqual(empty['posting_dates'], [])
        self.assertEqual(empty['missing_dates'], [f'2026-10-{d}' for d in range(19, 26)])
        self.assertIn('2026-10-19, 2026-10-20', text)
        # Phase 0 skips the scoped import for such a week; an empty scope still fails closed.
        with self.assertRaisesRegex(ValueError, 'nonempty'):
            rs.read_schedule(self.snapshot, {}, posting_dates=frozenset())

    def test_start_is_inspection_only(self):
        self.enroll(BATCH)
        planning, text = self.run_cli('--as-of', '2026-10-13', '--start', '2026-10-20', '--days', '3')
        self.assertTrue(planning['inspection_only'])
        self.assertEqual(planning['weeks'], [])
        # The inspection window is read on its own present dates only (AGENTS r128 scoped read).
        window = {'jobs': [j for j in self.queue['jobs'] if '2026-10-20' <= j['date'] <= '2026-10-22'], 'groups': []}
        self.assertEqual(text, rs.report(window, date(2026, 10, 20), 3, self.scope))

    def test_nonstandard_days_rejected_without_start(self):
        with self.assertRaises(SystemExit):
            self.run_cli('--as-of', '2026-10-13', '--days', '14')

    def test_malformed_registry_fails_closed(self):
        self.enroll({**BATCH, 'authorization': ''})
        with self.assertRaises(ValueError):
            self.run_cli('--as-of', '2026-10-13')
        (self.root / 'data/state/production-batches.json').write_text('[]')
        with self.assertRaises(ValueError):
            self.run_cli('--as-of', '2026-10-13')
        self.assertFalse((self.root / 'q.json').exists())


class RegistryPatchTests(unittest.TestCase):
    def test_registry_is_orchestrator_only(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp); (root / 'data/state').mkdir(parents=True)
            path = root / 'data/state/production-batches.json'
            with self.assertRaisesRegex(ValueError, 'Only the orchestrator'):
                sp.apply(path, 'product-intake', {'set': {'batches': [BATCH]}}, root, basis='test')
            sp.apply(path, 'orchestrator', {'set': {'batches': [BATCH]}}, root, basis='root enrollment')
            self.assertEqual(json.loads(path.read_text()), {'batches': [BATCH]})


if __name__ == '__main__':
    unittest.main()

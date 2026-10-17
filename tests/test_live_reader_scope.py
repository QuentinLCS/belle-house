"""AGENTS r128: every live delivery and maintenance reader uses the date-scoped exact-Quentin rows, never an unscoped
read_schedule of the current workbook (whose Graphic Task column the unscoped reader refuses)."""
import inspect, sys, unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import desktop_delivery as desktop
import desktop_prepared_delivery as prepared


class PreparedDeliveryReader(unittest.TestCase):
    JOB = {'id': 'job-1', 'date': '2026-10-20'}

    def check(self, live):
        cfg = {}
        with patch.object(desktop, 'uploads_enabled', return_value=True), patch.object(desktop, 'accepted', return_value=True), \
                patch.object(desktop, 'config_paths', return_value=(Path('.'), Path('source.xlsm'))), \
                patch('assignment_delivery_source.snapshot', return_value=live) as snap, \
                patch('read_schedule.read_schedule', side_effect=AssertionError('unscoped read')), \
                patch.object(desktop, 'source_matches', side_effect=lambda store, j, row: row == {'id': 'job-1'}), \
                patch.object(prepared.delivery_schedule, 'eligibility', return_value={'status': 'due'}), \
                patch.object(desktop, 'bulk_correction_grant', return_value=True), patch.object(desktop, 'destination'), \
                patch.object(prepared, 'closing'):
            store = type('S', (), {'connect': lambda self: None, 'inputs': lambda self: ({'jobs': []}, cfg)})()
            prepared.current_job_checks(store, self.JOB, cfg, Path('source.xlsm'))
            snap.assert_called_once_with(Path('source.xlsm'), cfg, [self.JOB])

    def test_the_job_is_checked_against_its_date_scoped_row(self):
        self.check({'expected': {'job-1': {'id': 'job-1'}}, 'held_dates': {}})

    def test_a_held_date_or_a_missing_row_refuses(self):
        with self.assertRaisesRegex(ValueError, 'Live source date held'):
            self.check({'expected': {}, 'held_dates': {'2026-10-20': 'Graphic Task column missing'}})
        with self.assertRaisesRegex(ValueError, 'Live source changed'):
            self.check({'expected': {}, 'held_dates': {}})  # e.g. assigned to someone else: absent, never matched


class MaintenanceReadsFreshRows(unittest.TestCase):
    JOBS = [{'id': 'a', 'date': '2026-10-20'}]

    def run_maintenance(self, snapshot):
        with patch('assignment_delivery_source.snapshot', side_effect=snapshot) as snap, \
                patch('celebrity_library.sync_library', return_value={'status': 'synced'}) as library, \
                patch('category_delivery.sync', return_value={}), \
                patch('scent_card_retirement.run', return_value={'status': 'retired'}) as retire:
            out = desktop._maintenance(object(), {}, self.JOBS, Path('source.xlsm'), True)
        return out, snap, library, retire

    def test_both_consumers_get_the_rows_read_at_the_maintenance_boundary(self):
        current = {'a': {'id': 'a', 'brief_revision': 'changed while other jobs were delivered'}}
        out, snap, library, retire = self.run_maintenance(lambda *a: {'expected': current, 'held_dates': {}})
        snap.assert_called_once_with(Path('source.xlsm'), {}, self.JOBS)
        self.assertEqual((library.call_args.args[2], retire.call_args.args[2]), (current, current))

    def test_a_failed_read_holds_both_source_bound_steps(self):
        from zipfile import BadZipFile
        from xml.etree.ElementTree import ParseError
        for error in (OSError('workbook unavailable'), BadZipFile('File is not a zip file'), ParseError('not well-formed')):
            with self.subTest(error=type(error).__name__):
                def unreadable(*a):raise error
                (library, category, retirement), _, sync, retire = self.run_maintenance(unreadable)
                self.assertEqual((library['status'], retirement['status'], category), ('held', 'held', {}))  # category still runs
                self.assertIn(str(error), library['reason'])
                sync.assert_not_called(); retire.assert_not_called()

    def test_a_malformed_workbook_date_is_held_by_the_reader_itself(self):
        import assignment_delivery_source as source
        from xml.etree.ElementTree import ParseError
        with patch.object(source, 'read_schedule', side_effect=ParseError('not well-formed')), \
                patch.object(source.Path, 'read_bytes', return_value=b'workbook'):
            live = source.snapshot('source.xlsm', {}, self.JOBS)
        self.assertEqual((live['expected'], list(live['held_dates'])), ({}, ['2026-10-20']))

    def test_the_tick_runs_maintenance_after_its_scheduled_loop(self):
        source = inspect.getsource(desktop._tick)
        self.assertGreater(source.index('_maintenance('), source.index('done.append(write_file(store,body))'))


class NoUnscopedLiveReads(unittest.TestCase):
    def test_live_routes_never_call_the_unscoped_reader(self):
        for fn in (prepared.current_job_checks, desktop.retire_scent_cards, desktop._tick, desktop._maintenance):
            with self.subTest(fn.__name__):
                self.assertNotIn('read_schedule(', inspect.getsource(fn))


if __name__ == '__main__':
    unittest.main()

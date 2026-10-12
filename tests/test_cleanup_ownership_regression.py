import json
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import desktop_delivery as desktop
import output_archive as archive
from dashboard import Store

MORNING = '2026-10-12-morning'
EVENING = '2026-10-12-evening'
SHARED = 'outputs/2026-10-12/exports'


class CleanupOwnershipRegressionTests(unittest.TestCase):
    """A delivered receipt in a shared day folder never adopts its neighbours."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(); self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name).resolve(); self.store = Store(self.root)
        (self.root / 'config').mkdir()
        (self.root / 'config/workflow.json').write_text('{}')
        (self.root / 'data').mkdir(exist_ok=True)
        (self.root / 'data/queue.json').write_text(json.dumps({'jobs': [{'id': MORNING}, {'id': EVENING}]}))
        self.shared = self.root / SHARED; self.shared.mkdir(parents=True)
        self.morning = self.image('morning-hero.png', 'red')
        with self.store.connect() as c: desktop.init(c)
        self.add_transfer('morning-hero', MORNING, self.morning)
        self.addCleanup(patch.stopall)
        patch.object(archive, 'active_files', return_value=set()).start()
        # Cloud proof is mocked; root discovery, scope pinning and borrow checks stay real.
        self.proof = patch.object(archive, 'current_cleanup_binding', side_effect=self.binding).start()

    def image(self, name, colour):
        from PIL import Image
        path = self.shared / name; Image.new('RGB', (12, 16), colour).save(path)
        return path

    def add_transfer(self, token, job, source, status='cloud_verified'):
        sha = desktop.sha(source)
        body = {'job': job, 'slot': 'hero:feed', 'signature': 'current', 'sha256': sha, 'source': str(source),
                'remote_id': 'remote-' + token, 'parent_id': 'parent', 'destination': str(self.root / 'drive' / (token + '.png')),
                'cloud_readback': {'checked_at': '2026-10-12T00:00:00Z', 'metadata': {'id': 'remote-' + token}}}
        with self.store.connect() as c:
            c.execute('INSERT INTO desktop_transfers VALUES(?,?,?,?,?,?,?,?)',
                      (token, job, 'hero:feed', sha, 'current', status, json.dumps(body), desktop.dd.stamp()))
            c.execute('INSERT OR REPLACE INTO desktop_slots VALUES(?,?,?)', (job, 'hero:feed', token))

    def binding(self, store, job, transfers, cfg=None, raw=None):
        expected = [{'slot': t['slot'], 'path': Path(json.loads(t['body'])['source']).relative_to(self.root).as_posix(),
                     'sha256': t['sha256'], 'transfer_id': t['id']} for t in transfers]
        return {'review_signature': 'current', 'expected_files': expected, 'expected_files_sha256': archive.digest(expected),
                'transfers': list(transfers), 'required_roles': ['hero'], 'fingerprint': archive.fingerprint(store, job),
                'verified_at': time.time(), 'proved_at_ns': time.time_ns()}

    def morning_holds(self, result):
        return [h['reason'] for h in result['holds'] if h.get('job') == MORNING]

    def test_undelivered_evening_file_beside_delivered_morning_is_preserved(self):
        evening = self.image('evening-hero.png', 'blue')
        for dry_run in (True, False):
            with self.subTest(dry_run=dry_run):
                result = archive.cleanup_delivered_outputs(self.store, dry_run=dry_run)
                self.assertTrue(evening.exists()); self.assertTrue(self.morning.exists())
                self.assertEqual(result['jobs'], [])
                self.assertTrue(any(h.get('path') == SHARED and 'evening-hero.png' in h['reason'] for h in result['holds']))
        self.assertIsNone(archive.record(self.store, MORNING))

    def test_unknown_leaf_in_nested_folder_holds_directory(self):
        (self.shared / 'drafts').mkdir(); (self.shared / 'drafts' / 'scratch.txt').write_text('unreceipted work')
        result = archive.cleanup_delivered_outputs(self.store)
        self.assertTrue((self.shared / 'drafts' / 'scratch.txt').exists()); self.assertTrue(self.morning.exists())
        self.assertEqual(result['jobs'], [])

    def test_file_added_after_initial_inventory_holds_directory(self):
        evening = self.shared / 'evening-hero.png'
        def render_during_proof(*args, **kwargs):
            binding = self.binding(*args, **kwargs); self.image(evening.name, 'blue')
            return binding
        self.proof.side_effect = render_during_proof
        result = archive.cleanup_delivered_outputs(self.store)
        self.assertTrue(evening.exists()); self.assertTrue(self.morning.exists())
        self.assertEqual(result['jobs'], []); self.assertIsNone(archive.record(self.store, MORNING))
        self.assertTrue(any('member set changed' in reason for reason in self.morning_holds(result)))

    def test_receipt_claim_at_deletion_boundary_holds_directory(self):
        real = archive.assert_cleanup_binding_current
        def evening_claims_morning_file(store, job, binding):
            real(store, job, binding)
            if job == MORNING: self.add_transfer('evening-claim', EVENING, self.morning, status='reserved')
        with patch.object(archive, 'assert_cleanup_binding_current', side_effect=evening_claims_morning_file):
            result = archive.cleanup_delivered_outputs(self.store)
        self.assertTrue(self.morning.exists()); self.assertEqual(result['jobs'], [])
        self.assertIsNone(archive.record(self.store, MORNING))
        self.assertTrue(any('other-job' in reason for reason in self.morning_holds(result)))

    def test_reference_created_at_deletion_boundary_holds_cleanup(self):
        real = archive.assert_cleanup_binding_current
        review = self.root / 'data/state/reviews' / (EVENING + '.json')
        def evening_reuses_morning_file(store, job, binding):
            real(store, job, binding)
            review.parent.mkdir(parents=True, exist_ok=True)
            review.write_text(json.dumps({'assets': [{'path': SHARED + '/morning-hero.png'}]}))
        with patch.object(archive, 'assert_cleanup_binding_current', side_effect=evening_reuses_morning_file):
            result = archive.cleanup_delivered_outputs(self.store)
        self.assertTrue(self.morning.exists()); self.assertEqual(result['jobs'], [])
        self.assertIsNone(archive.record(self.store, MORNING))
        self.assertTrue(any('another job' in reason for reason in self.morning_holds(result)))

    def test_fully_delivered_directory_can_be_cleaned(self):
        planned = archive.cleanup_delivered_outputs(self.store, dry_run=True)
        self.assertEqual([j['status'] for j in planned['jobs']], ['planned']); self.assertTrue(self.morning.exists())
        result = archive.cleanup_delivered_outputs(self.store)
        self.assertEqual([j['status'] for j in result['jobs']], ['removed']); self.assertFalse(self.shared.exists())
        self.assertEqual(archive.record(self.store, MORNING)['roots'], [SHARED])

    def test_retained_other_job_references_hold_dry_run_and_live_cleanup(self):
        rel = SHARED + '/morning-hero.png'
        retained = [('data/state/reviews/' + EVENING + '.json', {'assets': [{'path': rel}]}),
                    ('data/plans/2026-10-14-midday.json', {'job': '2026-10-14-midday', 'sources': [str(self.morning)]}),
                    ('outputs/2026-10-14-midday/composition-plan.json', {'job': '2026-10-14-midday', 'layers': [{'path': rel}]})]
        for name, value in retained:
            with self.subTest(reference=name):
                path = self.root / name; path.parent.mkdir(parents=True, exist_ok=True); path.write_text(json.dumps(value))
                for dry_run in (True, False):
                    result = archive.cleanup_delivered_outputs(self.store, dry_run=dry_run)
                    self.assertEqual(result['jobs'], []); self.assertTrue(self.morning.exists())
                    self.assertTrue(any('Output still' in reason for reason in self.morning_holds(result)))
                self.assertIsNone(archive.record(self.store, MORNING))
                path.unlink()
        result = archive.cleanup_delivered_outputs(self.store)
        self.assertEqual([j['status'] for j in result['jobs']], ['removed']); self.assertFalse(self.morning.exists())


if __name__ == '__main__':
    unittest.main()

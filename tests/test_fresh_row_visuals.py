import hashlib
import json
import sys
import tempfile
import unittest
import threading
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from unittest.mock import patch

from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import fresh_row_visuals
import image_request
import image_qa_legacy
from tests import image_fixtures as fx


class FreshRowVisualsTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.write('config/workflow.json', {'image_production_policy': {'fresh_per_source_row': True}})
        self.write('data/queue.json', {'jobs': [
            {'id': 'old', 'source_row': 1, 'date': '2026-09-28', 'slot': 'morning'},
            {'id': 'new', 'source_row': 2, 'date': '2026-10-09', 'slot': 'morning'},
            {'id': 'new--child', 'parent_job_id': 'new', 'source_row': 2, 'date': '2026-10-09', 'slot': 'morning'}]})
        self.master = self.root / 'master.png'
        Image.new('RGB', (40, 30), 'red').save(self.master)
        self.digest = hashlib.sha256(self.master.read_bytes()).hexdigest()
        self.write('data/state/image-context-history.json', {'entries': [
            {'job': 'old', 'master_sha256': self.digest, 'status': 'superseded'}]})

    def write(self, path, data):
        p = self.root / path
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(json.dumps(data))
        return p

    def test_cross_week_superseded_master_rejected_at_bind_without_receipt(self):
        request = self.write('request/request.json', {})
        with patch.object(image_request, 'verify_request', return_value=({'job': 'new', 'request_id': 'id'}, {})):
            with self.assertRaisesRegex(ValueError, 'fresh photographs'):
                image_request.bind(request, self.master, 'test', 'Original authentic product references sent.', self.root)
        self.assertFalse((request.parent / 'binding.json').exists())

    def test_same_source_row_children_and_same_job_allowed(self):
        self.write('data/state/image-context-history.json', {'entries': [
            {'job': 'new', 'master_sha256': self.digest}]})
        self.assertEqual(fresh_row_visuals.conflicts(self.root, 'new--child', self.digest), [])
        self.assertEqual(fresh_row_visuals.conflicts(self.root, 'new', self.digest), [])

    def test_fresh_master_binding_written(self):
        Image.new('RGB', (40, 30), 'blue').save(self.master)
        request = self.write('request/request.json', {})
        with patch.object(image_request, 'verify_request', return_value=({'job': 'new', 'request_id': 'id'}, {})):
            output = image_request.bind(request, self.master, 'test', 'Original authentic product references sent.', self.root)
        self.assertEqual(json.loads(output.read_text())['master']['sha256'],
                         hashlib.sha256(self.master.read_bytes()).hexdigest())

    def test_back_to_back_real_bindings_before_any_nomination(self):
        # Nothing is in the ledger, reviews or legacy registry: only the first
        # valid request/binding can prove this photograph belongs to another row.
        self.write('data/state/image-context-history.json', {'entries': []})
        first, master = fx.bound_master(self.root, 'old', 'hero', '#556677')
        contract = fx.r3_contract(self.root, 'new', 'hero')
        request = image_request.prepare(contract, root=self.root)
        with self.assertRaisesRegex(ValueError, 'already used by old'):
            image_request.bind(request, master, 'test image tool',
                               'Sent prompt.txt and model input 1 exactly as recorded.', self.root)
        self.assertFalse((request.parent / 'binding.json').exists())
        self.assertEqual(image_request.verify_chain(first, root=self.root)['job'], 'old')

    def test_stale_binding_does_not_establish_master_ownership(self):
        self.write('data/state/image-context-history.json', {'entries': []})
        binding, master = fx.bound_master(self.root, 'old', 'hero', '#556677')
        digest = hashlib.sha256(master.read_bytes()).hexdigest()
        request = json.loads(binding.read_text())['request']['path']
        (self.root / request).write_text('{}')
        self.assertEqual(fresh_row_visuals.conflicts(self.root, 'new', digest), [])

    def test_parallel_rows_cannot_both_claim_one_master(self):
        self.write('data/state/image-context-history.json', {'entries': []})
        requests = [image_request.prepare(fx.r3_contract(self.root, job, 'hero'), root=self.root)
                    for job in ('old', 'new')]
        master = fx.master(self.root / 'outputs/shared-master.png', '#556677')
        ready = threading.Barrier(2)

        def bind(request):
            ready.wait(timeout=5)
            try:
                image_request.bind(request, master, 'test image tool',
                                   'Sent prompt.txt and model input 1 exactly as recorded.', self.root)
                return 'bound'
            except ValueError as error:
                self.assertIn('fresh photographs', str(error))
                return 'rejected'

        with ThreadPoolExecutor(max_workers=2) as pool:
            outcomes = list(pool.map(bind, requests))
        self.assertEqual(sorted(outcomes), ['bound', 'rejected'])
        self.assertEqual(sum((r.parent / 'binding.json').exists() for r in requests), 1)

    def test_review_history_and_disabled_policy(self):
        self.write('data/state/image-context-history.json', {})
        self.write('data/state/reviews/old.json', {'assets': [
            {'role': 'hero', 'master_sha256': self.digest}]})
        self.assertEqual(fresh_row_visuals.conflicts(self.root, 'new', self.digest), ['old'])
        self.write('config/workflow.json', {})
        self.assertEqual(fresh_row_visuals.conflicts(self.root, 'new', self.digest), [])

    def test_unmapped_jobs_use_distinct_parent_identity(self):
        self.write('data/queue.json', {})
        self.assertEqual(fresh_row_visuals.conflicts(self.root, 'old--child', self.digest), [])
        self.assertEqual(fresh_row_visuals.conflicts(self.root, 'new', self.digest), ['old'])

    def test_new_legacy_registration_rejected_existing_exact_entry_retained(self):
        asset = {'id': 'new-hero', 'role': 'hero', 'path': str(self.master),
                 'master_sha256': self.digest, 'qa': {'status': 'passed', 'sha256': self.digest}}
        self.write('data/state/reviews/new.json', {'assets': [asset]})
        proposal = image_qa_legacy.propose(self.root)
        self.assertEqual(proposal['entries'], [])
        self.assertIn('cross-row', proposal['skipped'][0]['reason'])
        entry = {'job': 'new', 'asset_id': asset['id'], 'sha256': self.digest, 'master_sha256': self.digest}
        self.write('data/state/image-qa-legacy.json', {'entries': [entry]})
        self.assertEqual(len(image_qa_legacy.propose(self.root)['entries']), 1)
        asset['id'] = 'different-asset'
        self.write('data/state/reviews/new.json', {'assets': [asset]})
        self.assertEqual(image_qa_legacy.propose(self.root)['entries'], [])


if __name__ == '__main__':
    unittest.main()

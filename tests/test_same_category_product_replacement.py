"""New same-category products cannot inherit delivered identities or asserted history."""
import copy
import hashlib
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from PIL import Image
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import desktop_delivery as desktop
from dashboard import Store
from product_types import IDENTITY_FIELDS


class SameCategoryReplacementTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(); self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name); self.store = Store(self.root)
        ref = self.root / 'assets/old-original.png'; ref.parent.mkdir(); Image.new('RGB', (20, 20), 'red').save(ref)
        identity = {'product_type': 'handbag', 'identity': {k: {'value': k + ' verified', 'reference_ids': ['official']} for k in IDENTITY_FIELDS},
                    'references': [{'id': 'official', 'url': 'https://brand.test/exact', 'creator': 'Brand', 'permitted_use': 'reference_only',
                                    'path': 'assets/old-original.png', 'sha256': hashlib.sha256(ref.read_bytes()).hexdigest(), 'views': ['front']}]}
        secondary = self.root / 'assets/old-secondary.png'; Image.new('RGB', (20, 20), 'blue').save(secondary)
        identity['references'].append({**identity['references'][0], 'id': 'secondary', 'path': 'assets/old-secondary.png', 'sha256': hashlib.sha256(secondary.read_bytes()).hexdigest(), 'views': ['side']})
        old_source = {'job': 'bag', 'source_row': 66, 'brief_revision': 'old-brief', 'source_sha256': 'old-workbook', 'source_file_id': 'schedule'}
        self.previous = {'product_type': 'handbag', 'product_name': 'Old exact Chanel bag', 'handbag_identity': identity,
                         'source_binding': old_source, 'reference_path': 'assets/old-original.png', 'product_details_assessment': {'revision': 'old-facts'}}
        new_identity = copy.deepcopy(identity); new_identity['identity']['brand']['value'] = 'CELINE'; new_identity['identity']['variant']['value'] = '114493DGQ.38NO'
        source = {**old_source, 'brief_revision': 'new-brief', 'source_sha256': 'new-workbook'}
        self.job = {'id': 'bag', 'product_type': 'handbag', 'product': 'New scheduled Celine bag', 'source_row': 66, 'brief_revision': 'new-brief',
                    'route': {'id': 'new-leaf', 'parent_id': 'day', 'level': 'product', 'product_type': 'handbag', 'product_name': 'New exact Celine bag',
                              'verified_at': 'checked', 'verification_basis': 'remote identity readback', 'source_revision': 'new-brief'}}
        self.asset = {'role': 'detail', 'export_profile': 'square', 'asset_id': 'new-square', 'path': 'outputs/bag/new.png', 'file': {'sha256': 'new-export'}}
        self.evidence = {'product_type': 'handbag', 'product_name': 'New exact Celine bag', 'handbag_identity': new_identity, 'source_binding': source,
                         'assets': [{'asset_id': 'new-square', 'path': 'outputs/bag/new.png', 'sha256': 'new-export', 'generation_binding': 'new-binding', 'master_sha256': 'new-master'}]}
        snapshot = {'id': 'bag', 'product_type': 'handbag', 'product': 'Old scheduled Chanel bag', 'selected_product': self.previous['product_name'],
                    'brief_revision': 'old-brief', 'source_row': 66, 'source_snapshot_sha256': 'old-workbook'}
        self.history = {'mode': 'final_outputs_only', 'status': 'removed', 'final_transfer_ids': ['old-transfer'], 'snapshot': snapshot}
        self.old = {'job': 'bag', 'slot': 'detail:square', 'sha256': 'old-export', 'parent_id': 'old-leaf', 'remote_id': 'old-file',
                    'context': self.store.draft_context(snapshot, self.previous)}
        with self.store.connect() as c:
            desktop.init(c)
            c.execute('INSERT INTO desktop_transfers VALUES(?,?,?,?,?,?,?,?)', ('old-transfer', 'bag', 'detail:square', 'old-export', 'old-signature', 'cloud_verified', json.dumps(self.old), 'old-time'))
            c.execute('INSERT INTO desktop_slots VALUES(?,?,?)', ('bag', 'detail:square', 'old-transfer'))
        self.path = self.root / 'data/history/old-review.json'; self.path.parent.mkdir(parents=True)
        self.persist_history()
        self.addCleanup(patch.stopall)
        patch.object(self.store, 'evidence', side_effect=lambda _: self.evidence).start()
        patch('output_archive.record', side_effect=lambda *_: self.history).start()
        self.chain = patch('image_request.verify_chain', side_effect=lambda *a, **k: {'job': 'bag', 'contract': {'product_type': 'handbag', 'product': self.evidence['product_name'], 'handbag_identity': self.evidence['handbag_identity'], 'source_binding': self.evidence['source_binding']}}).start()

    def persist_history(self):
        self.path.write_text(json.dumps(self.previous))
        self.evidence['historical_product_replacement'] = {'review': {'path': 'data/history/old-review.json', 'sha256': hashlib.sha256(self.path.read_bytes()).hexdigest()}}

    def allowed(self, old=None, token='old-transfer'):
        return desktop.authenticated_product_replacement(self.store, self.job, self.asset, self.old if old is None else old, token)

    def test_distinct_sourced_product_new_leaf_creates_no_old_identity_inheritance(self):
        before = copy.deepcopy(self.history)
        self.assertTrue(self.allowed())
        with self.store.connect() as c:
            self.assertIsNone(desktop.old_slot(c, self.job, self.asset, store=self.store))
            self.assertEqual(c.execute('SELECT transfer_id FROM desktop_slots WHERE job=?', ('bag',)).fetchone()[0], 'old-transfer')
            self.assertEqual(c.execute('SELECT COUNT(*) FROM desktop_transfers').fetchone()[0], 1)
        self.assertEqual(before, self.history)

    def test_newly_pinned_valid_unrelated_identity_or_assessment_cannot_replace_history(self):
        for key in ('identity', 'assessment'):
            with self.subTest(key=key):
                saved = copy.deepcopy(self.previous)
                if key == 'identity': self.previous['handbag_identity']['identity']['model']['value'] = 'Unrelated valid sourced model'
                else: self.previous['product_details_assessment']['revision'] = 'newly asserted facts'
                self.persist_history(); self.assertFalse(self.allowed())
                self.previous = saved; self.persist_history()

    def test_unchanged_name_or_variant_is_not_new_product_authority(self):
        saved = copy.deepcopy(self.evidence)
        self.evidence['product_name'] = '  OLD exact CHANEL bag  '
        self.job['route']['product_name'] = self.evidence['product_name']; self.assertFalse(self.allowed())
        self.evidence = saved; self.job['route']['product_name'] = saved['product_name']
        self.evidence['handbag_identity'] = copy.deepcopy(self.previous['handbag_identity'])
        self.evidence['handbag_identity']['identity']['color']['value_vi'] = 'New translation only'
        self.assertFalse(self.allowed())

    def test_moved_source_or_unbound_historical_review_fails_closed(self):
        for field, value in [('job', 'other'), ('source_row', 67), ('brief_revision', 'invented'), ('source_sha256', 'invented'), ('source_file_id', 'other')]:
            with self.subTest(field=field):
                saved = copy.deepcopy(self.previous); self.previous['source_binding'][field] = value
                self.persist_history(); self.assertFalse(self.allowed()); self.previous = saved; self.persist_history()
        self.evidence['source_binding']['source_sha256'] = 'old-workbook'; self.assertFalse(self.allowed())

    def test_original_bytes_and_descriptor_are_live_requirements(self):
        descriptor = self.evidence['historical_product_replacement']['review']; descriptor['sha256'] = 'invented'; self.assertFalse(self.allowed())
        self.persist_history(); (self.root / 'assets/old-original.png').write_bytes(b'changed'); self.assertFalse(self.allowed())
        (self.root / 'assets/old-original.png').unlink(); self.assertFalse(self.allowed())

    def test_secondary_original_bytes_are_authenticated_even_when_primary_is_unchanged(self):
        (self.root / 'assets/old-secondary.png').write_bytes(b'changed secondary original')
        self.assertFalse(self.allowed())

    def test_old_parent_reuse_old_nonarchive_transfer_or_forged_body_fails(self):
        self.job['route']['id'] = 'old-leaf'; self.assertFalse(self.allowed()); self.job['route']['id'] = 'new-leaf'
        self.assertFalse(self.allowed(token='old-nonarchive-transfer'))
        self.assertFalse(self.allowed(old={**self.old, 'context': 'forged'}))
        with self.store.connect() as c: c.execute('DELETE FROM desktop_slots WHERE job=?', ('bag',))
        self.assertFalse(self.allowed())

    def test_receipt_sql_columns_and_body_job_cannot_be_substituted(self):
        with self.store.connect() as c:
            c.execute('UPDATE desktop_transfers SET slot=? WHERE id=?', ('wrong-slot', 'old-transfer'))
        self.assertFalse(self.allowed())
        forged = {**self.old, 'job': 'other-job'}
        with self.store.connect() as c:
            c.execute('UPDATE desktop_transfers SET slot=?,body=? WHERE id=?', ('detail:square', json.dumps(forged), 'old-transfer'))
        self.assertFalse(self.allowed(old=forged))

    def test_existing_cross_category_route_does_not_require_same_category_descriptor(self):
        self.history['snapshot']['product_type'] = 'perfume'; self.evidence.pop('historical_product_replacement')
        self.assertTrue(self.allowed())

    def test_current_source_identity_and_route_guards_remain_required(self):
        self.job['route']['source_revision'] = 'old-brief'; self.assertFalse(self.allowed())
        self.job['route']['source_revision'] = 'new-brief'
        with patch('image_request.verify_chain', return_value={'job': 'bag', 'contract': {'product_type': 'handbag', 'product': self.evidence['product_name'], 'handbag_identity': self.previous['handbag_identity'], 'source_binding': self.evidence['source_binding']}}):
            self.assertFalse(self.allowed())
        self.evidence['assets'][0]['sha256'] = 'other'; self.assertFalse(self.allowed())

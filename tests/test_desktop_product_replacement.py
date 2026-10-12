import copy
import json
import sqlite3
import sys
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import desktop_delivery as desktop


class ProductReplacementTests(unittest.TestCase):
    def setUp(self):
        self.c = sqlite3.connect(':memory:'); self.c.row_factory = sqlite3.Row
        self.addCleanup(self.c.close); desktop.init(self.c)
        self.source = {'job': 'job', 'brief_revision': 'new', 'source_row': 54,
                       'source_sha256': 'workbook', 'source_file_id': 'workbook-id'}
        self.route = {'id': 'new-leaf', 'parent_id': 'time', 'level': 'product', 'product_type': 'jewelry',
                      'product_name': 'Verified bracelet', 'source_revision': 'new',
                      'verified_at': 'today', 'verification_basis': 'exact ID/parent readback'}
        self.job = {'id': 'job', 'product_type': 'jewelry', 'brief_revision': 'new', 'route': self.route}
        self.asset = {'asset_id': 'a', 'role': 'hero', 'export_profile': 'square', 'path': 'outputs/job/a.png',
                      'sha256': 'new-sha', 'file': {'sha256': 'new-sha'},
                      'generation_binding': 'binding', 'master_sha256': 'master'}
        self.evidence = {'product_type': 'jewelry', 'product_name': 'Verified bracelet', 'source_binding': self.source,
                         'jewelry_identity': {'verified': 'facts'}, 'assets': [self.asset]}
        self.store = SimpleNamespace(root=Path('/fixture'), evidence=Mock(return_value=self.evidence))
        self.history = {'mode': 'final_outputs_only', 'status': 'removed', 'final_transfer_ids': ['old'], 'snapshot': {'product': 'Old perfume', 'brief_revision': 'old'}}
        self.chain = {'job': 'job', 'contract': {'product_type': 'jewelry', 'product': 'Verified bracelet',
                      'jewelry_identity': self.evidence['jewelry_identity'], 'source_binding': self.source}}
        self.body = {'job': 'job', 'parent_id': 'old-perfume', 'remote_id': 'old-remote', 'destination_name': 'old.png'}
        self.c.execute('INSERT INTO desktop_transfers VALUES(?,?,?,?,?,?,?,?)',
                       ('old', 'job', 'hero:square', 'oldsha', 'oldsig', 'cloud_verified', json.dumps(self.body), 'today'))
        self.c.execute('INSERT INTO desktop_slots VALUES(?,?,?)', ('job', 'hero:square', 'old'))
        self.addCleanup(patch.stopall)
        patch('output_archive.record', return_value=self.history).start()
        self.verify = patch('image_request.verify_chain', return_value=self.chain).start()

    def test_authenticated_new_product_does_not_inherit_old_remote_identity(self):
        self.assertIsNone(desktop.old_slot(self.c, self.job, self.asset, store=self.store))
        row = self.c.execute('SELECT * FROM desktop_transfers WHERE id=?', ('old',)).fetchone()
        self.assertEqual(json.loads(row['body']), self.body)
        self.assertEqual(self.c.execute('SELECT transfer_id FROM desktop_slots').fetchone()[0], 'old')
        self.verify.assert_called_once_with('binding', root=self.store.root, expected_master_sha256='master')

    def test_unknown_drift_same_product_stale_source_and_foreign_history_block(self):
        for fault in ('same-category', 'source', 'route-product', 'history', 'bytes', 'chain'):
            with self.subTest(fault=fault):
                with patch('output_archive.record', return_value=copy.deepcopy(self.history)) as history:
                    ev = copy.deepcopy(self.evidence); route = copy.deepcopy(self.route); chain = copy.deepcopy(self.chain)
                    if fault == 'same-category': history.return_value['snapshot']['product_type'] = 'jewelry'
                    if fault == 'source': ev['source_binding']['brief_revision'] = 'old'
                    if fault == 'route-product': route['product_name'] = 'other'
                    if fault == 'history': history.return_value['final_transfer_ids'] = ['unrelated']
                    if fault == 'bytes': ev['assets'][0]['sha256'] = 'changed'
                    if fault == 'chain': chain['contract']['jewelry_identity'] = {'wrong': 'variant'}
                    self.store.evidence.return_value = ev; self.verify.return_value = chain
                    with self.assertRaisesRegex(ValueError, 'route changed'):
                        desktop.old_slot(self.c, {**self.job, 'route': route}, self.asset, store=self.store)

    def test_route_drift_without_current_source_proof_blocks(self):
        with self.assertRaisesRegex(ValueError, 'route changed'):
            desktop.old_slot(self.c, self.job, self.asset)
        self.verify.assert_not_called()

    def test_nonremoved_or_nonfinal_history_and_wrong_job_category_block(self):
        for field, value in (('status', 'removing'), ('status', 'restoring'), ('mode', 'archive')):
            with self.subTest(field=field, value=value):
                history = {**self.history, field: value}
                with patch('output_archive.record', return_value=history):
                    with self.assertRaisesRegex(ValueError, 'route changed'):
                        desktop.old_slot(self.c, self.job, self.asset, store=self.store)
        with self.assertRaisesRegex(ValueError, 'route changed'):
            desktop.old_slot(self.c, {**self.job, 'product_type': 'handbag'}, self.asset, store=self.store)

    def test_same_parent_keeps_existing_identity_behavior(self):
        with patch('desktop_name_migration.effective_receipt', return_value=self.body):
            self.assertEqual(desktop.old_slot(self.c, {**self.job, 'route': {'id': 'old-perfume'}}, self.asset), self.body)
        self.verify.assert_not_called()

    def test_only_authenticated_new_leaf_skips_legacy_perfume_retirement(self):
        with patch('scent_card_retirement.retired_slot', side_effect=ValueError('closed-box retirement')) as retired:
            self.assertIsNone(desktop.old_slot(self.c, self.job, self.asset, store=self.store))
            retired.assert_not_called()
            with self.assertRaisesRegex(ValueError, 'closed-box retirement'):
                desktop.old_slot(self.c, {**self.job, 'route': {'id': 'old-perfume'}}, self.asset, store=self.store)
            retired.assert_called_once()

    def test_unproven_new_leaf_cannot_bypass_reconciliation(self):
        with patch('scent_card_retirement.retired_slot', side_effect=AssertionError('No old identity may escape')):
            with self.assertRaisesRegex(ValueError, 'route changed'):
                desktop.old_slot(self.c, self.job, self.asset)

    def test_no_prior_slot_preserves_legacy_retirement_guard(self):
        self.c.execute('DELETE FROM desktop_slots')
        with patch('scent_card_retirement.retired_slot', side_effect=ValueError('legacy retirement')) as retired:
            with self.assertRaisesRegex(ValueError, 'legacy retirement'):
                desktop.old_slot(self.c, self.job, self.asset, store=self.store)
            retired.assert_called_once()

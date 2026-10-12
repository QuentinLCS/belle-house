"""A new authenticated revision may use different roots from discarded history."""
import copy
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import output_archive as archive
from dashboard import Store


class ReplacementLifecycleTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(); self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name).resolve(); self.store = Store(self.root)
        self.raw = {'id': '2026-10-07-midday', 'brief_revision': 'new-source'}
        self.path = 'outputs/2026-10-07-midday/new/export.png'
        self.master = 'outputs/2026-10-07-midday/new/master.png'
        for rel in (self.path, self.master):
            p = self.root / rel; p.parent.mkdir(parents=True, exist_ok=True); p.write_bytes(b'current')
        self.ev = {'product_type': 'jewelry', 'product_name': 'Current bracelet',
                   'jewelry_identity': {'brand': {'value': 'verified'}},
                   'assets': [{'path': self.path, 'generation_binding': 'binding.json', 'master_sha256': 'current-sha'}]}
        self.chain = {'job': self.raw['id'], 'master_path': self.master,
                      'contract': {'product_type': 'jewelry', 'product': self.ev['product_name'],
                                   'jewelry_identity': self.ev['jewelry_identity'],
                                   'source_binding': {'job': self.raw['id'], 'brief_revision': 'new-source'}}}
        self.old = {'status': 'removed', 'mode': 'final_outputs_only', 'fingerprint': 'old',
                    'roots': ['outputs/old-perfume-shared'], 'remote_id': None, 'destination_name': 'finals',
                    'snapshot': {'id': self.raw['id'], 'assets': [], 'delivery_assets': [], 'delivery_files': []}}
        self.original = copy.deepcopy(self.old)
        self.addCleanup(patch.stopall)
        patch.object(self.store, 'evidence', return_value=self.ev).start()
        patch.object(archive, 'record', return_value=self.old).start()
        patch.object(archive, 'fingerprint', return_value='current').start()
        self.verify = patch('image_request.verify_chain', return_value=self.chain).start()

    def test_new_owned_roots_restore_live_decoration_without_mutating_history(self):
        self.assertIsNone(archive.archived_view(self.store, self.raw))
        self.verify.assert_called_once_with('binding.json', root=self.root, expected_master_sha256='current-sha')
        self.assertEqual(self.old, self.original)

    def test_absent_discarded_sources_do_not_resurrect_work(self):
        (self.root / self.path).unlink()
        view = archive.archived_view(self.store, self.raw)
        self.assertFalse(view['can_approve'])
        self.assertIn('explicit new work', view['delivery_holds'][0])
        self.verify.assert_not_called()

    def test_stale_identity_source_or_broken_chain_retains_hold(self):
        for mutation in ('source', 'identity', 'job', 'missing-master', 'broken-chain'):
            with self.subTest(mutation=mutation):
                chain = copy.deepcopy(self.chain)
                if mutation == 'source': chain['contract']['source_binding']['brief_revision'] = 'old-source'
                if mutation == 'identity': chain['contract']['jewelry_identity'] = {'other': 'variant'}
                if mutation == 'job': chain['job'] = 'other-job'
                if mutation == 'missing-master': chain['master_path'] = 'outputs/2026-10-07-midday/missing.png'
                self.verify.return_value = chain
                self.verify.side_effect = ValueError('broken chain') if mutation == 'broken-chain' else None
                self.assertIsNotNone(archive.archived_view(self.store, self.raw))
                self.assertEqual(self.old, self.original)

    def test_unrelated_or_empty_new_roots_do_not_resurrect_work(self):
        self.ev['assets'][0]['path'] = 'outputs/other-job/export.png'
        p = self.root / self.ev['assets'][0]['path']; p.parent.mkdir(); p.write_bytes(b'other')
        self.assertIsNotNone(archive.archived_view(self.store, self.raw))
        self.verify.assert_not_called()

    def test_unchanged_history_never_enters_new_work_detection(self):
        with patch.object(archive, 'fingerprint', return_value='old'):
            self.assertIsNotNone(archive.archived_view(self.store, self.raw))
        self.verify.assert_not_called()

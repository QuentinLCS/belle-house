"""The new square scent card replaces a receipt-bound legacy file, never a new slot."""
import json
import sqlite3
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import desktop_delivery as desktop
import drive_delivery as dd


class LegacyNotesDeliveryTests(unittest.TestCase):
    def setUp(self):
        self.c = sqlite3.connect(':memory:')
        self.c.row_factory = sqlite3.Row
        desktop.init(self.c)
        self.job = {'id': 'job', 'route': {'id': 'parent'}}
        self.alias = {'slot': 'notes:square', 'asset_id': 'extra-square',
                      'remote_id': 'old-drive-id', 'parent_id': 'parent',
                      'destination_name': '04-scent-list - Square - 1x1.png'}
        self.asset = {'asset_id': 'extra-square', 'role': 'notes', 'export_profile': 'square',
                      'required_export_profiles': ['square'], 'scent_card_design': 'square-blur-r1',
                      'photo_variant': 'scent-photo', 'source_photo_role': 'extra',
                      'variant_manifest': 'manifest.json', 'variant_manifest_sha256': 'a' * 64,
                      'legacy_notes_delivery': self.alias}
        self.body = {**self.alias, 'job': 'job', 'sha256': 'old-hash'}
        self.record()

    def tearDown(self):
        self.c.close()

    def record(self):
        self.c.execute('INSERT OR REPLACE INTO desktop_transfers VALUES (?,?,?,?,?,?,?,?)',
                       ('transfer', 'job', 'notes:square', 'old-hash', 'signature',
                        'cloud_verified', json.dumps(self.body), 'now'))
        self.c.execute('INSERT OR REPLACE INTO desktop_slots VALUES (?,?,?)',
                       ('job', 'notes:square', 'transfer'))
        self.c.commit()

    def test_matching_alias_preserves_slot_and_filename(self):
        self.assertEqual(dd.asset_slot(self.asset), 'notes:square')
        self.assertEqual(desktop.readable_filename(self.asset, '.png'), self.alias['destination_name'])
        self.assertEqual(desktop.old_slot(self.c, self.job, self.asset)['remote_id'], 'old-drive-id')
        plain = {k: v for k, v in self.asset.items() if k != 'legacy_notes_delivery'}
        self.assertEqual(dd.asset_slot(plain), 'notes:square:with-scent-photo')
        self.assertIn('-with-scent-photo', desktop.readable_filename(plain, '.png'))

    def test_alias_is_not_a_general_slot_or_filename_override(self):
        mutations = [{'role': 'celebrity'}, {'export_profile': 'story'}, {'photo_variant': 'context'},
                     {'source_photo_role': 'hero'}, {'scent_card_design': 'responsive-r1'},
                     {'required_export_profiles': ['square', 'story']}, {'notes_product': 'other'},
                     {'variant_manifest_sha256': 'bad'}, {'variant_manifest_sha256': []}, {'asset_id': 'different'},
                     {'legacy_notes_delivery': None},
                     {'legacy_notes_delivery': {**self.alias, 'slot': 'hero:square'}},
                     {'legacy_notes_delivery': {**self.alias, 'destination_name': '../escape.png'}}]
        for change in mutations:
            with self.subTest(change=change), self.assertRaises(ValueError):
                dd.asset_slot({**self.asset, **change})

    def test_missing_changed_or_competing_receipt_holds(self):
        for key in ('asset_id', 'remote_id', 'destination_name', 'parent_id', 'slot', 'job'):
            with self.subTest(key=key):
                original = self.body[key]
                self.body[key] = 'changed'
                self.record()
                with self.assertRaises(ValueError):
                    desktop.old_slot(self.c, self.job, self.asset)
                self.body[key] = original
        self.record()
        self.c.execute('INSERT INTO desktop_slots VALUES (?,?,?)',
                       ('job', 'notes:square:with-scent-photo', 'competing'))
        with self.assertRaisesRegex(ValueError, 'Competing'):
            desktop.old_slot(self.c, self.job, self.asset)
        self.c.execute('DELETE FROM desktop_slots')
        with self.assertRaisesRegex(ValueError, 'existing desktop receipt'):
            desktop.old_slot(self.c, self.job, self.asset)

    def test_plan_replaces_existing_identity_without_rename(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / 'outputs').mkdir()
            dest = root / 'destination'
            dest.mkdir()
            source = root / 'outputs/new.png'
            source.write_bytes(b'new image bytes')
            old = dest / self.alias['destination_name']
            old.write_bytes(b'old image bytes')
            self.body['sha256'] = desktop.sha(old)
            self.record()
            asset = {**self.asset, 'path': 'outputs/new.png', 'file': {'sha256': desktop.sha(source)}}
            job = {**self.job, 'review_signature': 'new-signature', 'review_context': 'same-context', 'source_sha256': 'f' * 64}
            class Store:
                def connect(inner): return self.c
                def inputs(inner): return {}, {'desktop_delivery': {'readable_filenames': True}}
            store = Store()
            store.root = root
            with patch('scent_card_variants.verify_card_asset') as verify, \
                    patch.object(desktop, 'drive_id', return_value='old-drive-id'), \
                    patch.object(dd, 'fallback_grant', return_value=None):
                plan = desktop.plan_file(store, job, asset, dest)
            verify.assert_called_once_with(root, asset, job_id='job')
            self.assertEqual(plan['slot'], 'notes:square')
            self.assertEqual(plan['remote_id'], 'old-drive-id')
            self.assertEqual(plan['destination'], str(old))
            self.assertIsNone(plan['rename_from'])
            self.assertNotIn('source_sha256', plan)  # only first-try plans record it; frozen plan shapes stay unchanged
            self.assertEqual(old.read_bytes(), b'old image bytes')
            # Simulate the completed handoff receipt; stable asset IDs make the alias durable.
            old.write_bytes(source.read_bytes())
            self.body = plan
            self.record()
            with patch('scent_card_variants.verify_card_asset'), \
                    patch.object(desktop, 'drive_id', return_value='old-drive-id'), \
                    patch.object(dd, 'fallback_grant', return_value=None):
                self.assertIsNone(desktop.plan_file(store, job, asset, dest))
                source.write_bytes(b'next revision')
                asset['file']['sha256'] = desktop.sha(source)
                revised = desktop.plan_file(store, job, asset, dest)
            self.assertEqual(revised['remote_id'], 'old-drive-id')
            self.assertIsNone(revised['rename_from'])

    def test_alias_manifest_must_verify_before_plan(self):
        class Store:
            root = Path('.')
        with patch('scent_card_variants.verify_card_asset', side_effect=ValueError('changed manifest')):
            with self.assertRaisesRegex(ValueError, 'changed manifest'):
                desktop.plan_file(Store(), self.job, self.asset, Path('.'))


if __name__ == '__main__':
    unittest.main()

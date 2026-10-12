"""Mandatory palette observations survive advisory, worker and fallback paths."""
import copy
import json
from datetime import datetime, timedelta, timezone
from unittest.mock import patch

from tests.test_image_qa_gate import GateFixture, JOB
from tests.test_advisory_visual_qa import ADVISORY
import drive_delivery as dd
import image_fixtures as fx
import set_palette_qa


class SetPaletteTests(GateFixture):
    def enable(self, advisory=False):
        self.bindings['extra'] = fx.bound_master(self.root, JOB, 'extra', '#556678', compared=[self.other_sha])
        self.add_photo('extra', 'extra', (39, 39))
        self.pass_qa(self.asset('extra'))
        self.config(palette_qa_policy={'enforce': True, 'revision': set_palette_qa.REVISION},
                    **({'desktop_delivery': {'advisory_visual_qa': ADVISORY}} if advisory else {}))
        self.save()

    def review(self, outcome='pass'):
        self.ev['palette_review'] = {
            'revision': set_palette_qa.REVISION, 'job': JOB,
            'context': self.context,
            'masters': {r: self.asset(r)['master_sha256'] for r in set_palette_qa.ROLES},
            'reviewer': 'independent-visual-reviewer', 'checked_at': '2026-10-03T09:00:00+07:00',
            'observed': {
                'hero': 'Cool blue and muted gray surround the bottle in the actual context image.',
                'detail': 'The studio photograph uses the same muted cool gray and blue surfaces.',
                'extra': 'The third photo repeats the muted blue background and cool gray support.',
                'comparison': 'All three observed images share blue and gray with consistent cool lighting.'},
            'outcome': outcome, 'diagnosis': 'Cohesive cool palette.' if outcome == 'pass' else 'Context is orange while studios are blue.'}
        self.save()

    def test_missing_and_failed_reviews_block_advisory_and_worker(self):
        self.enable(advisory=True)
        for outcome in (None, 'fail'):
            if outcome: self.review(outcome)
            full = self.j()
            self.assertFalse(dd.qa_ready(full))
            self.assertFalse(full['delivery_ready'])
            self.assertTrue(any('palette cohesion' in h for h in full['delivery_holds']))
            self.assertEqual(self.released(full), ('not_ready', False))
            self.store.delivery_view = True
            worker = self.j()
            self.assertFalse(dd.qa_ready(worker))
            self.assertEqual(full['delivery_holds'], worker['delivery_holds'])
            self.store.delivery_view = False

    def test_passed_palette_keeps_unrelated_visual_defects_advisory(self):
        self.enable(advisory=True); self.review()
        self.asset('hero')['qa'].update(status='failed', known_defects=['Small crop context clipped'])
        self.save(); j = self.j()
        self.assertEqual(self.released(j), ('policy_accepted_advisory_visual_qa', True))
        self.assertEqual(self.file(j, 'hero')['qa']['status'], 'failed')
        self.assertTrue(self.file(j, 'hero')['palette_qa_gate']['ok'])
        self.assertTrue(self.file(j, 'video')['release_qa_ok'])

    def test_review_hash_change_and_unreviewed_card_source_block(self):
        self.enable(); self.review()
        self.assertTrue(dd.qa_ready(self.j()))
        self.asset('hero')['master_sha256'] = '0' * 64
        self.save(); j = self.j()
        self.assertFalse(dd.qa_ready(j))
        self.assertIn('stale', ' '.join(self.file(j, 'detail')['palette_qa_gate']['issues']))
        self.review()  # Even a current set review cannot authorize an unseen card panel.
        self.asset('notes')['master_sha256'] = '1' * 64
        self.save(); j = self.j()
        self.assertFalse(dd.qa_ready(j))
        self.assertIn('outside', ' '.join(self.file(j, 'notes')['palette_qa_gate']['issues']))

    def test_saved_computed_gate_is_discarded_and_observations_required(self):
        self.enable(); self.review()
        self.ev['palette_review']['observed']['hero'] = 'blue'
        self.asset('hero')['palette_qa_required'] = False
        self.asset('hero')['palette_qa_gate'] = {'ok': True}
        self.save(); j = self.j()
        self.assertFalse(dd.qa_ready(j))
        self.assertTrue(self.file(j, 'hero')['palette_qa_required'])

    def test_master_bytes_and_context_change_invalidate_review(self):
        self.enable(); self.review()
        self.ev['palette_review']['context'] = 'old-product-context'
        self.save(); self.assertFalse(dd.qa_ready(self.j()))
        self.review()
        from PIL import Image
        Image.new('RGB', (1448, 1086), 'orange').save(self.bindings['hero'][1])
        j = self.j()
        self.assertFalse(dd.qa_ready(j))
        self.assertTrue(any('actual master' in issue for issue in self.file(j, 'detail')['palette_qa_gate']['issues']))

    def test_legacy_native_descriptor_and_exact_export_source_are_verified(self):
        self.enable(); self.review()
        a = self.asset('detail'); a.pop('generation_binding')
        contract = fx.write_json(self.root / 'outputs/legacy-contract.json', {'legacy': True})
        native = self.bindings['studio'][1]
        a['scene_contract'] = {'path': str(contract.relative_to(self.root)), 'sha256': fx.sha(contract),
                               'master_path': str(native.relative_to(self.root)), 'master_sha256': fx.sha(native)}
        self.save(); self.assertTrue(dd.qa_ready(self.j()))
        a.pop('scene_contract')
        manifest = self.root / a['export_manifest']
        data = json.loads(manifest.read_text())
        record = next(r for r in data['exports'] if r['output_sha256'] == a['qa']['sha256'])
        record['source'] = str(native)
        manifest.write_text(json.dumps(data)); self.save()
        self.assertTrue(dd.qa_ready(self.j()))
        record['source'] = str(self.root / 'outputs/missing-native.png')
        manifest.write_text(json.dumps(data)); self.save()
        self.assertFalse(dd.qa_ready(self.j()))

    def test_gate_is_exact_file_context_bound(self):
        self.enable(); self.review(); j = self.j()
        a = copy.deepcopy(self.file(j, 'hero'))
        self.assertFalse(set_palette_qa.release_ready(a, 'other'))
        a['file']['sha256'] = '0' * 64
        self.assertFalse(set_palette_qa.release_ready(a, self.context))

    def test_worker_skips_historical_palette_derivation_reads(self):
        self.enable(); self.review()
        history=copy.deepcopy(self.asset('hero'))
        history.update(id='retained-history',stage='historical',production_candidate=False)
        self.ev['assets'].append(history);self.save()
        import image_qa
        original=image_qa.derivation_issue
        calls=[]
        def record(root,asset):
            calls.append(asset.get('asset_id'))
            return original(root,asset)
        self.store.delivery_view=True
        with patch('image_qa.derivation_issue',side_effect=record):
            worker=self.j()
        self.assertNotIn('retained-history',calls)
        self.assertIn('hero',calls)
        retained=next(a for a in worker['assets'] if a['asset_id']=='retained-history')
        self.assertTrue(retained['palette_qa_required'])
        self.assertEqual(retained['palette_qa_gate']['status'],'not_evaluated_worker_only')
        self.assertFalse(retained['release_qa_ok'])
        self.assertTrue(dd.qa_ready(worker))

    def test_exact_failed_qa_fallback_cannot_bypass_palette_failure(self):
        self.enable(); self.review('fail')
        for a in self.ev['assets']:
            if a['role'] != 'video':
                a['qa'].update(status='failed', known_defects=['palette mismatch'], notes='Requires rework')
        self.save(); j = self.j()
        # Construct an otherwise current historical fallback, independently of the
        # dashboard delivery hold: the fallback evaluator must itself reject it.
        j['delivery_files'] = [a for a in j['delivery_files'] if a['role'] != 'video']
        j['delivery_ready'] = True
        grant = {'id': 'historical', 'basis': 'Earlier fallback authorization', 'job': JOB,
                 'signature': j['review_signature'], 'context': j['review_context'],
                 'files_digest': dd.scope_digest(j), 'qa_digest': dd.fallback_qa_digest(j),
                 'decision_version': j['decision']['version'],
                 'expires_at': (datetime.now(timezone.utc) + timedelta(hours=1)).isoformat()}
        cfg = {'desktop_delivery': {'fallback_exceptions': [grant]}}
        self.assertIsNone(dd.fallback_grant(j, cfg))
        for a in j['delivery_files']:
            a['palette_qa_gate']['ok'] = True
        self.assertEqual(dd.fallback_grant(j, cfg), grant)

import hashlib
import json
import sys
import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
from inspiration_selection import validate_generation_selection, preparation_lock, write_usage


class SelectionTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.contract = self.root / 'contract.json'
        self.digest = hashlib.sha256(b'original').hexdigest()
        self.time = '2026-10-06T00:00:00+00:00'
        files = [{'id': 'category', 'title': 'Perfumes', 'mime_type': 'application/vnd.google-apps.folder'},
                 {'id': 'a', 'mime_type': 'image/png'}, {'id': 'b', 'mime_type': 'image/png'}]
        (self.root / 'raw.json').write_text(json.dumps({'files': files[1:]}))
        self.inventory = {'checked_at': '2026-10-05T23:59:00+00:00', 'files': files,
                          'folder_listings': [{'folder_id': 'category', 'path': 'raw.json'}],
                          'visual_reviews': [{'file_id': 'a', 'sha256': self.digest},
                                             {'file_id': 'b', 'sha256': 'other'}]}
        self.d = {'product_type': 'perfume', 'job': 'perfume-a', 'role': 'studio', 'drive_reference_review': {
            'run_id': 'run', 'inventory_path': 'inventory.json', 'selected_file_ids': ['a']}}
        self.m = {'revision': 'inspiration-selection-r1', 'run_id': 'run', 'batch_id': 'batch',
                  'job': 'perfume-a', 'role': 'studio', 'reviewed_at': self.time, 'generation_event_id': 'event-perfume-a-studio-001',
                  'category_folder_ids': ['category'], 'candidate_reviews': [
                      {'file_id': f, 'sha256': h, 'reviewed_at': self.time,
                       'observation': 'Fresh inspection of directional light and physical support.'}
                      for f, h in [('a', self.digest), ('b', 'other')]],
                  'selected': {'file_id': 'a', 'original_sha256': self.digest, 'source_sha256': self.digest},
                  'planned_generations': [{'job': 'perfume-a', 'role': 'studio'}, {'job': 'perfume-a', 'role': 'extra'}],
                  'comparisons': [{'job': 'perfume-a', 'role': 'extra',
                                   'physical_differences': {'construction_support': 'Different support construction with a suspended arch.', 'viewpoint_depth': 'Lower viewpoint with deeper foreground and side light.'},
                                   'palette_coherence': 'Retains the same muted amber and warm neutral palette.'}]}
        for key in ('selection_reason', 'scene', 'light', 'support_viewpoint', 'palette_preservation', 'identity_preservation'):
            self.m[key] = 'A scene-specific observed adaptation with authentic product retained.'

    def validate(self, preparing=True):
        path = self.root / 'selection.json'
        path.write_text(json.dumps(self.m))
        self.d['inspiration_selection'] = {'manifest_path': path.name,
                                          'manifest_sha256': hashlib.sha256(path.read_bytes()).hexdigest()}
        return validate_generation_selection(self.d, self.contract, self.inventory, preparing=preparing,
                                             now=datetime(2026, 10, 6, 1, tzinfo=timezone.utc), root=self.root)

    def test_valid_single_selection(self):
        self.assertEqual(self.validate()['file_id'], 'a')

    def test_all_category_candidates_required(self):
        self.m['candidate_reviews'].pop()
        with self.assertRaisesRegex(ValueError, 'every relevant'):
            self.validate()

    def test_exactly_one_reference(self):
        self.d['drive_reference_review']['selected_file_ids'].append('b')
        with self.assertRaisesRegex(ValueError, 'exactly one'):
            self.validate()

    def test_new_reviews_and_original_bytes_required(self):
        self.m['candidate_reviews'][0]['reviewed_at'] = '2026-10-05T00:00:00+00:00'
        with self.assertRaisesRegex(ValueError, 'fresh timestamps'):
            self.validate()

    def test_comparison_cannot_omit_another_role(self):
        self.m['comparisons'] = []
        with self.assertRaisesRegex(ValueError, 'every other'):
            self.validate()

    def test_duplicate_id_or_same_original_under_another_id_rejected(self):
        for used in [{'file_id': 'a', 'original_sha256': 'other'},
                     {'file_id': 'different-id', 'original_sha256': self.digest}]:
            with self.subTest(used=used):
                (self.root / 'request.json').write_text(json.dumps({'inspiration_selection': {
                    **used, 'run_id': 'run', 'batch_id': 'other-batch'}}))
                with self.assertRaisesRegex(ValueError, 'already consumed'):
                    self.validate()

    def test_same_batch_reuse_in_another_run_rejected(self):
        (self.root / 'request.json').write_text(json.dumps({'inspiration_selection': {
            'file_id': 'a', 'original_sha256': self.digest, 'run_id': 'different', 'batch_id': 'batch'}}))
        with self.assertRaisesRegex(ValueError, 'already consumed'):
            self.validate()

    def test_derivative_cannot_evade_consumed_source_hash(self):
        self.m['selected'].update(file_id='b', original_sha256='other', source_file_id='a',
                                  source_sha256=self.digest,
                                  source_relation='This is an inspected crop derived from the original a image.')
        self.d['drive_reference_review']['selected_file_ids'] = ['b']
        (self.root / 'request.json').write_text(json.dumps({'inspiration_selection': {
            'file_id': 'different-id', 'original_sha256': self.digest, 'run_id': 'run'}}))
        with self.assertRaisesRegex(ValueError, 'already consumed'):
            self.validate()

    def test_historical_contract_without_selection_still_verifies(self):
        self.assertIsNone(validate_generation_selection(self.d, self.contract, self.inventory))
        with self.assertRaisesRegex(ValueError, 'fresh per-generation'):
            validate_generation_selection(self.d, self.contract, self.inventory, preparing=True)

    def test_historical_validation_does_not_reject_its_own_usage(self):
        metadata = self.validate()
        (self.root / 'request.json').write_text(json.dumps({'inspiration_selection': metadata}))
        self.assertEqual(self.validate(preparing=False), metadata)

    def test_old_r83_request_consumes_its_original(self):
        old = {'drive_reference_review': {'run_id': 'run', 'selected_file_ids': ['old-id']},
               'research_references': [{'drive_file_id': 'old-id', 'sha256': self.digest}]}
        cp = self.root / 'old.json'
        cp.write_text(json.dumps(old))
        (self.root / 'request.json').write_text(json.dumps({'contract': {
            'path': cp.name, 'sha256': hashlib.sha256(cp.read_bytes()).hexdigest()}}))
        with self.assertRaisesRegex(ValueError, 'already consumed'):
            self.validate()

    def test_missing_or_wrong_category_is_not_a_new_selection(self):
        for category in (None, 'unknown', 'handbag'):
            self.d['product_type'] = category
            with self.subTest(category=category), self.assertRaisesRegex(ValueError, 'product_type'):
                self.validate()

    def test_review_must_follow_listing_strictly(self):
        self.inventory['checked_at'] = self.time
        with self.assertRaisesRegex(ValueError, 'follow current listing'):
            self.validate()

    def test_usage_receipts_count_but_dependencies_do_not(self):
        metadata = self.validate()
        for dirname in ('node_modules',):
            folder = self.root / dirname
            folder.mkdir()
            (folder / 'inspiration-usage.json').write_text(json.dumps({'inspiration_selection': metadata}))
        self.validate()
        (self.root / 'inspiration-usage.json').write_text(json.dumps({'inspiration_selection': metadata}))
        with self.assertRaisesRegex(ValueError, 'already consumed'):
            self.validate()

    def test_project_scratch_and_tmp_requests_cannot_evade_usage(self):
        metadata = self.validate()
        for dirname in ('scratch', 'tmp', 'temp'):
            with self.subTest(dirname=dirname):
                folder = self.root / dirname
                folder.mkdir()
                receipt = folder / 'request.json'
                receipt.write_text(json.dumps({'inspiration_selection': metadata}))
                with self.assertRaisesRegex(ValueError, 'already consumed'):
                    self.validate()
                receipt.unlink()

    def test_durable_receipt_is_immutable_and_preserves_consumption(self):
        metadata = self.validate()
        with preparation_lock(self.root):
            receipt = write_usage(self.root, metadata, self.d['job'], self.d['role'])
            self.assertEqual(write_usage(self.root, metadata, self.d['job'], self.d['role']), receipt)
            with self.assertRaisesRegex(ValueError, 'different bindings'):
                write_usage(self.root, metadata, 'changed-job', self.d['role'])
        self.assertTrue(receipt.is_relative_to(self.root / 'data/state/reference-usage'))
        with self.assertRaisesRegex(ValueError, 'already consumed'):
            self.validate()
        request = self.root / 'request.json'
        request.write_text(json.dumps({'job': self.d['job'], 'role': self.d['role'], 'inspiration_selection': metadata}))
        self.assertEqual(validate_generation_selection(self.d, self.contract, self.inventory,
                         preparing=True, root=self.root, replay_path=receipt), metadata)

    def test_exact_immutable_replay_is_not_second_consumption(self):
        metadata = self.validate()
        receipt = self.root / 'inspiration-usage.json'
        receipt.write_text(json.dumps({'job': self.d['job'], 'role': self.d['role'],
                                      'inspiration_selection': metadata}))
        self.assertEqual(validate_generation_selection(self.d, self.contract, self.inventory,
                         preparing=True, root=self.root, replay_path=receipt), metadata)
        self.m['role'] = self.d['role'] = 'extra'
        self.m['comparisons'][0]['role'] = 'studio'
        self.validate(preparing=False)
        with self.assertRaisesRegex(ValueError, 'replay does not match'):
            validate_generation_selection(self.d, self.contract, self.inventory,
                                          preparing=True, root=self.root, replay_path=receipt)

    def test_lock_serializes_other_processes(self):
        import subprocess
        code = ('import fcntl,sys; f=open(sys.argv[1], "a"); '
                'fcntl.flock(f.fileno(),fcntl.LOCK_EX|fcntl.LOCK_NB)')
        lockpath = self.root / 'data/state/reference-selection.lock'
        with preparation_lock(self.root):
            blocked = subprocess.run([sys.executable, '-c', code, str(lockpath)], capture_output=True)
            self.assertNotEqual(blocked.returncode, 0)
        released = subprocess.run([sys.executable, '-c', code, str(lockpath)], capture_output=True)
        self.assertEqual(released.returncode, 0)

    def test_physical_comparison_needs_two_structured_axes(self):
        for axes in ('Two differences asserted in prose without concrete evidence.',
                     {'lighting': 'Different strong light from the low right side.'},
                     {'lighting': 'Concrete different right side light.', 'prop_color': 'Concrete color variation is insufficient.'}):
            self.m['comparisons'][0]['physical_differences'] = axes
            with self.subTest(axes=axes), self.assertRaisesRegex(ValueError, 'two concrete physical axes'):
                self.validate()

    def test_generation_event_cannot_be_recycled_for_a_different_reference(self):
        metadata = self.validate()
        metadata.update(file_id='elsewhere', source_file_id='elsewhere', original_sha256='different',
                        source_sha256='different', manifest_sha256='different')
        (self.root / 'request.json').write_text(json.dumps({'inspiration_selection': metadata}))
        with self.assertRaisesRegex(ValueError, 'Generation event'):
            self.validate()

    def variety(self):
        self.d.update(product='Exact fragrance', inspiration_usage_policy='product-reference-variety-r1')
        self.m.update(usage_policy='product-reference-variety-r1', reuse={'fallback': None})
        for review in self.m['candidate_reviews']:
            review['suitable'] = True

    def prior(self, fid='a', event='prior-event-fixture-001', filename='request.json', policy='product-reference-variety-r1'):
        from inspiration_selection import product_scope
        metadata = dict(run_id='old-run', batch_id='old-batch', file_id=fid,
                        original_sha256=self.digest if fid == 'a' else 'other',
                        generation_event_id=event, manifest_sha256=event + '-manifest',
                        usage_policy=policy, product_scope=product_scope(self.d))
        (self.root / filename).write_text(json.dumps({'job': 'old-job', 'role': 'hero',
                                                    'inspiration_selection': metadata}))
        return metadata

    def test_variety_reuse_balances_suitable_originals_and_deduplicates_events(self):
        self.variety()
        metadata = self.prior()
        (self.root / 'inspiration-usage.json').write_text(json.dumps({'inspiration_selection': metadata}))
        self.prior('b', 'prior-event-fixture-002', 'unused.json')
        # The second original has one recorded event; the first has request + receipt of one event.
        (self.root / 'second').mkdir()
        (self.root / 'unused.json').rename(self.root / 'second/request.json')
        self.assertEqual(self.validate()['file_id'], 'a')
        (self.root / 'second/request.json').unlink()
        with self.assertRaisesRegex(ValueError, 'role or set variety'):
            self.validate()

    def test_variety_suitable_reuse_can_outweigh_usage_preference(self):
        self.variety(); self.prior()
        with self.assertRaisesRegex(ValueError, 'role or set variety'):
            self.validate()
        self.m['reuse']['preference_reason'] = 'This original provides the low layered studio set that distinguishes this role from the other approved set constructions.'
        self.assertEqual(self.validate()['file_id'], 'a')
        self.m['candidate_reviews'][1].update(suitable=False, unsuitable_reason='The set lacks ingredient props required for this particular studio.')
        self.m['reuse'] = {}
        self.assertEqual(self.validate()['file_id'], 'a')

    def test_variety_candidate_suitability_cannot_be_omitted_or_asserted_without_reason(self):
        self.variety()
        del self.m['candidate_reviews'][0]['suitable']
        with self.assertRaisesRegex(ValueError, 'explicit candidate suitability'):
            self.validate()
        self.m['candidate_reviews'][0]['suitable'] = False
        with self.assertRaisesRegex(ValueError, 'concrete exclusion'):
            self.validate()

    def test_variety_keeps_fresh_event_and_conflicting_receipts_fail(self):
        self.variety(); metadata = self.prior()
        metadata['file_id'] = 'b'
        (self.root / 'inspiration-usage.json').write_text(json.dumps({'inspiration_selection': metadata}))
        with self.assertRaisesRegex(ValueError, 'Conflicting immutable'):
            self.validate()
        (self.root / 'inspiration-usage.json').unlink()
        self.m['generation_event_id'] = 'prior-event-fixture-001'
        with self.assertRaisesRegex(ValueError, 'Generation event'):
            self.validate()

    def test_variety_replay_and_historical_result_survive_later_consumption(self):
        self.variety(); metadata = self.validate()
        receipt = self.root / 'inspiration-usage.json'
        receipt.write_text(json.dumps({'job': self.d['job'], 'role': self.d['role'], 'inspiration_selection': metadata}))
        self.prior()
        self.assertEqual(self.validate(preparing=False), metadata)
        self.assertEqual(validate_generation_selection(self.d, self.contract, self.inventory,
                         preparing=True, root=self.root, replay_path=receipt), metadata)

    def test_uniqueness_policy_still_rejects_same_product_variety_history(self):
        self.variety(); self.prior()
        self.d['inspiration_usage_policy'] = 'product-reference-uniqueness-r1'
        with self.assertRaisesRegex(ValueError, 'fresh original'):
            self.validate()

    def test_variety_derivative_counts_original_lineage(self):
        self.variety(); self.prior()
        self.m['selected'].update(file_id='b', original_sha256='other', source_file_id='a',
                                  source_sha256=self.digest,
                                  source_relation='An inspected derivative preserving the original set construction.')
        self.d['drive_reference_review']['selected_file_ids'] = ['b']
        # Both originals now count the same prior event through selected lineage.
        self.assertEqual(self.validate()['file_id'], 'b')

    def test_new_direct_gate_accepts_variety_and_legacy_policies(self):
        from unittest.mock import patch
        from image_request import validate_new_direct_profile
        with patch('packaging_arrangement.check'):
            for policy in ('product-reference-variety-r1', 'product-reference-uniqueness-r1'):
                validate_new_direct_profile({'inspiration_usage_policy': policy,
                                             'product_type': 'perfume',
                                             'prompt_profile': 'framing-direct-reference-r5-role-palette'})
            with self.assertRaisesRegex(ValueError, 'product-scoped'):
                validate_new_direct_profile({'inspiration_usage_policy': 'unknown'})

    def test_malformed_usage_has_a_clean_error(self):
        (self.root / 'inspiration-usage.json').write_text('[')
        with self.assertRaisesRegex(ValueError, 'Cannot inspect immutable inspiration usage'):
            self.validate()

    def adapted(self, **recent):
        """AGENTS r117 marked perfume still with inspected recent same-category scenes."""
        self.d.update(framing_policy_revision='primary-object-framing-r1',
                      creative_adaptation_revision='creative-adaptation-r1')
        scenes = [{'week': 'current', 'product': 'Another fragrance', 'product_type': 'perfume', 'role': 'hero',
                   'source': 'request', 'source_id': 'outputs/other/requests/img-1/request.json',
                   'observation': 'Marble bust before a mountain vista on a classical terrace.'},
                  {'week': 'previous', 'product': 'Prior fragrance', 'product_type': 'perfume', 'role': 'hero',
                   'source': 'cloud', 'source_id': 'cloud-file-prior-hero',
                   'observation': 'Green tile bathroom shelf lit by a soft window from the left.'}]
        differences = {'construction_support': 'Bottle stands on a low lacquered tray, not a terrace balustrade.',
                       'viewpoint_depth': 'High oblique interior view with a near wall instead of a far vista.'}
        self.m['recent_category_scenes'] = {'inspected': scenes, 'physical_differences': differences, **recent}

    def test_creative_adaptation_records_inspected_recent_category_scenes(self):
        self.adapted()
        self.assertEqual(self.validate()['file_id'], 'a')
        library = {'week': 'previous', 'product': 'Library fragrance', 'product_type': 'perfume', 'role': 'studio',
                   'source': 'visual_library', 'source_id': 'drive-file-library',
                   'observation': 'Draped linen backdrop with scattered citrus slices on stone.'}
        self.adapted(inspected=[library])
        self.assertEqual(self.validate()['file_id'], 'a')  # library evidence alone; no prior request file needed
        self.adapted(inspected=[], none_reason='No other perfume scenes exist in this or the previous week yet.')
        del self.m['recent_category_scenes']['physical_differences']
        self.assertEqual(self.validate()['file_id'], 'a')
        palette = {'construction_support': 'Bottle stands on a low lacquered tray, not a terrace balustrade.',
                   'palette': 'Shifted from warm amber to a deep emerald set palette.'}
        for recent, message in (({'inspected': [{**library, 'product_type': 'handbag'}]}, 'same-category'),
                                ({'inspected': [{**library, 'week': 'last-month'}]}, 'concrete observation'),
                                ({'inspected': [{**library, 'observation': 'bust'}]}, 'concrete observation'),
                                ({'inspected': [library, library]}, 'distinct'),
                                ({'physical_differences': palette}, 'non-palette physical'),
                                ({'inspected': []}, 'none_reason')):
            self.adapted(**recent)
            with self.subTest(message=message), self.assertRaisesRegex(ValueError, message):
                self.validate()

    def test_recent_scenes_need_the_marker_primary_path_and_skip_replay(self):
        self.adapted(); del self.m['recent_category_scenes']
        with self.assertRaisesRegex(ValueError, 'needs recent_category_scenes'):
            self.validate()
        self.adapted(); del self.d['creative_adaptation_revision']
        with self.assertRaisesRegex(ValueError, 'requires creative_adaptation_revision'):
            self.validate()
        self.adapted(); del self.d['framing_policy_revision']
        with self.assertRaisesRegex(ValueError, 'primary-object generation'):
            self.validate(preparing=False)  # build, video and card paths reject rather than drop the marker
        self.adapted(inspected='not a list')
        metadata = self.validate(preparing=False)  # hash-pinned declaration; checked on initial preparation only
        receipt = self.root / 'inspiration-usage.json'
        receipt.write_text(json.dumps({'job': self.d['job'], 'role': self.d['role'], 'inspiration_selection': metadata}))
        self.assertEqual(validate_generation_selection(self.d, self.contract, self.inventory, preparing=True,
                                                       root=self.root, replay_path=receipt), metadata)

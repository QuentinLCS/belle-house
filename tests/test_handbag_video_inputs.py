"""Opt-in selected authentic handbag video inputs (handbag-selected-authentic-inputs-r1)."""
import base64
import copy
import hashlib
import json
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/'scripts'))
sys.path.insert(0, str(Path(__file__).resolve().parent))
from PIL import Image
import test_seedance as fixtures
import handbag_video_inputs as selected_inputs
from product_types import IDENTITY_FIELDS
from seedance import prepare_payload, sha, connect
from video_request_contract import compile_contract

# Facts cite originals like the live Bambino identity: front shows brand/colour/branding/handle, the
# side view the strap, the opened original the lining; construction cites all three.
CITES = {'material': ['front', 'inside'], 'hardware': ['front', 'side'], 'straps': ['side'],
         'construction': ['front', 'side', 'inside']}
VIEWS = {'front': ['front', 'handle'], 'side': ['front', 'side', 'strap'], 'inside': ['interior', 'closure']}


class SelectedHandbagInputs(unittest.TestCase):
    tearDown = fixtures.HDSubmission.tearDown

    def setUp(self):
        fixtures.HDSubmission.setUp(self)
        studio = {'sha256': sha(self.root/'source.jpg'), 'role': 'studio_alt', 'path': 'source.jpg'}
        mocked = patch('video_studio_selection.validate', return_value=(studio, self.root/'source.jpg'))
        mocked.start(); self.addCleanup(mocked.stop)

    def expected_tail(self, payload):
        guide = base64.b64decode(payload['content'][-1]['image_url']['url'].split(',', 1)[1])
        return sha(self.root/'source.jpg'), None, hashlib.sha256(guide).hexdigest()

    def image(self, name):
        data = (self.root/f'{name}.jpg').read_bytes()
        return {'type': 'image_url', 'image_url': {'url': 'data:image/jpeg;base64,' + base64.b64encode(data).decode()},
                'role': 'reference_image'}

    def original(self, name, colour):
        Image.new('RGB', (400, 600), colour).save(self.root/f'{name}.jpg')
        return {'id': name, 'url': 'https://example.com/' + name, 'creator': 'Brand', 'permitted_use': 'reference_only',
                'path': f'{name}.jpg', 'sha256': sha(self.root/f'{name}.jpg'), 'views': VIEWS[name]}

    def identity(self):
        refs = [self.original('front', 'black'), self.original('side', 'gray'), self.original('inside', 'beige')]
        facts = {key: {'value': 'Verified ' + key, 'reference_ids': CITES.get(key, ['front'])} for key in IDENTITY_FIELDS}
        facts['construction']['value'] = 'Magnetic flap; rear card-slot pocket; beige lined interior'
        return {'product_type': 'handbag', 'identity': facts, 'references': refs}

    def bag_plan(self, chosen=('front', 'side'), views=('front', 'side'), state='closed'):
        p = copy.deepcopy(self.plan); p['product_type'] = 'handbag'; p['handbag_views'] = list(views)
        p['handbag_identity'] = self.identity()
        canonical = {r['id']: r for r in p['handbag_identity']['references']}
        p['references'] = [{'path': canonical[i]['path'], 'sha256': canonical[i]['sha256'], 'role': 'reference_image',
                            'source_kind': 'official_product'} for i in chosen]
        p['shot_contract']['shots'] = [{'start': 0, 'end': 4, 'product_presence': 'visible',
            'action': 'Camera arcs from the closed front to the side gusset while the strap sways.',
            'product_views': list(views), 'branding_facing_camera': True,
            'product_box': [.25, .32, .75, .68], 'body_box': [.28, .44, .72, .66],
            'components': {'body': {'boxes': [[.28, .44, .72, .66]]}, 'handles': {'boxes': [[.32, .32, .68, .45]]},
                           'straps': {'boxes': [[.25, .4, .75, .68]]}}}]
        p[selected_inputs.KEY] = {'revision': selected_inputs.REVISION,
            'identity_sha256': selected_inputs.identity_sha256(p['handbag_identity']),
            'selected': [{k: canonical[i][k] for k in ('id', 'path', 'sha256')} for i in chosen],
            'visible_views': list(views), 'product_state': state,
            'support_attestation': 'Original front shows the closed front, handle and wordmark; side shows gusset and strap.'}
        p.setdefault('studio_selection', {})['selected_sha256'] = sha(self.root/'source.jpg')   # the mocked selected studio
        return p

    def test_closed_front_side_pair_sends_exactly_two_originals_and_keeps_every_fact(self):
        p = self.bag_plan(); payload = prepare_payload(p, self.root); text = payload['content'][0]['text']
        for n, name in ((1, 'front'), (2, 'side')):
            data = base64.b64decode(payload['content'][n]['image_url']['url'].split(',', 1)[1])
            self.assertEqual(hashlib.sha256(data).hexdigest(), sha(self.root/f'{name}.jpg'))
        self.assertNotIn(base64.b64encode((self.root/'inside.jpg').read_bytes()).decode(), json.dumps(payload))
        self.assertIn('image 1 = authentic original front (front, handle); image 2 = authentic original side', text)
        self.assertIn('Keep the bag closed throughout', text)
        self.assertIn('rear card-slot pocket; beige lined interior', text)  # canonical fact kept, never suppressed
        self.assertEqual(p['handbag_identity'], self.identity())
        self.assertFalse(self.db.exists())

    def test_unmarked_plans_keep_all_reference_rule_and_bytes(self):
        p = self.bag_plan(); del p[selected_inputs.KEY]
        with self.assertRaisesRegex(ValueError, 'Every handbag identity reference'):
            compile_contract(p, self.cfg, self.root)
        import test_handbag_video
        bag = test_handbag_video.HandbagVideo.bag(self)
        for primary, digest in ((False, '7b5c0b089d2b4b604b4075e017bfed6a41d7bbcabe9b62f0d8a1a8085c542f41'),
                                (True, '0fa68db20403faad048b2456aa9681ac0b9a37e54fbdb369c509e959525df3c8')):
            self.assertEqual(hashlib.sha256(compile_contract(bag, self.cfg, self.root, framing_primary=primary).encode()).hexdigest(), digest)

    def test_unknown_fact_never_supports_a_depicted_feature(self):
        for field in ('hardware', 'straps'):
            p = self.bag_plan()
            p['handbag_identity']['identity'][field].update(status='unknown', value='unknown', reference_ids=[])
            p[selected_inputs.KEY]['identity_sha256'] = selected_inputs.identity_sha256(p['handbag_identity'])
            with self.subTest(field=field), self.assertRaisesRegex(ValueError, 'No selected original shows the visible'):
                compile_contract(p, self.cfg, self.root)

    def test_replay_requires_the_plans_selected_studio(self):
        p = self.bag_plan()
        composition = self.composition(p)
        selected_inputs.require_submitted(p, composition, self.root)
        p['studio_selection']['selected_sha256'] = '0' * 64   # another plan's studio, same selected originals
        with self.assertRaisesRegex(ValueError, 'studio differs from the pinned plan'):
            selected_inputs.require_submitted(p, composition, self.root)

    def test_replay_requires_exactly_the_plans_declared_creative_input(self):
        p = self.bag_plan()
        composition = self.composition(p)
        selected_inputs.require_submitted(p, composition, self.root)   # no creative declared, none sent
        creative = sha(self.root/'inside.jpg')
        manifest = self.root/'insp/selection.json'; manifest.parent.mkdir()
        manifest.write_text(json.dumps({'selected': {'file_id': 'f1', 'original_sha256': creative}}))
        contract = self.root/'insp/contract.json'
        contract.write_text(json.dumps({'inspiration_selection': {'manifest_path': 'selection.json', 'manifest_sha256': sha(manifest)}}))
        declared = {**p, 'inspiration_input_revision': 'direct-drive-original-r1',
                    'inspiration_review_contract': {'path': 'insp/contract.json', 'sha256': sha(contract)}}
        full = {**composition, 'creative_input': {'sha256': creative}}
        full[selected_inputs.IMAGES] = composition[selected_inputs.IMAGES][:-1] + [creative, composition[selected_inputs.IMAGES][-1]]
        selected_inputs.require_submitted(declared, full, self.root)
        for name, creative_input in (('missing', None), ('empty', {}), ('hashless', {'path': 'x'}), ('other', {'sha256': '0' * 64})):
            bad = {k: v for k, v in full.items() if k != 'creative_input'}
            if creative_input is not None:
                bad['creative_input'] = creative_input
            with self.subTest(name), self.assertRaisesRegex(ValueError, 'creative input differs from the pinned plan'):
                selected_inputs.require_submitted(declared, bad, self.root)
        contract.write_text('{}')
        with self.assertRaisesRegex(ValueError, 'inspiration contract or selection changed'):
            selected_inputs.require_submitted(declared, full, self.root)

    def test_open_interior_needs_an_interior_original(self):
        p = self.bag_plan(chosen=('front', 'inside'), views=('front', 'interior'), state='open')
        p['handbag_identity']['identity']['straps']['reference_ids'] = ['front', 'side']
        p[selected_inputs.KEY]['identity_sha256'] = selected_inputs.identity_sha256(p['handbag_identity'])
        self.assertIn('Open the bag only as the authentic interior original shows', compile_contract(p, self.cfg, self.root))
        p = self.bag_plan(views=('front', 'interior'), state='open')
        with self.assertRaisesRegex(ValueError, 'do not show planned views: interior'):
            compile_contract(p, self.cfg, self.root)

    def test_side_and_interior_pair_cannot_carry_the_front_branding_payoff(self):
        # Mirrors originals 2 + 5: branding and colour cite only the front original.
        p = self.bag_plan(chosen=('side', 'inside'), views=('front', 'side', 'interior'), state='open')
        with self.assertRaisesRegex(ValueError, 'visible identity feature: color'):
            compile_contract(p, self.cfg, self.root)

    def test_fail_closed_mutations(self):
        def mutate(change):
            p = self.bag_plan(); record = p[selected_inputs.KEY]; shot = p['shot_contract']['shots'][0]
            if change == 'unknown_revision': record['revision'] = 'handbag-selected-authentic-inputs-r0'
            if change == 'extra_field': record['note'] = 'x'
            if change == 'not_a_record': p[selected_inputs.KEY] = ['front']
            if change == 'changed_canonical': p['handbag_identity']['identity']['model']['value'] = 'Other model'
            if change == 'dropped_canonical_fact_ref':
                p['handbag_identity']['identity']['construction']['reference_ids'] = ['front', 'side']
            if change == 'selected_hash': record['selected'][1]['sha256'] = '0' * 64
            if change == 'stray_original':
                Image.new('RGB', (400, 600), 'red').save(self.root/'stray.jpg')
                record['selected'][1] = {'id': 'side', 'path': 'stray.jpg', 'sha256': sha(self.root/'stray.jpg')}
                p['references'][1].update(path='stray.jpg', sha256=sha(self.root/'stray.jpg'))
            if change == 'extra_model_input': p['references'].append(dict(p['references'][0], path='inside.jpg', sha256=sha(self.root/'inside.jpg')))
            if change == 'input_order': p['references'].reverse()
            if change == 'duplicate': record['selected'][1] = dict(record['selected'][0]); p['references'][1] = dict(p['references'][0])
            if change == 'three_selected': record['selected'].append({'id': 'inside', 'path': 'inside.jpg', 'sha256': sha(self.root/'inside.jpg')})
            if change == 'missing_side_view':
                record['selected'] = record['selected'][:1]; p['references'] = p['references'][:1]
            if change == 'views_disagree': record['visible_views'] = ['front']
            if change == 'no_front':
                p['handbag_views'] = record['visible_views'] = shot['product_views'] = ['side']
            if change == 'closed_interior':
                p = self.bag_plan(chosen=('front', 'inside'), views=('front', 'interior'))
                p['handbag_identity']['identity']['straps']['reference_ids'] = ['front']
                p[selected_inputs.KEY]['identity_sha256'] = selected_inputs.identity_sha256(p['handbag_identity'])
            if change == 'open_without_interior': record['product_state'] = 'open'
            if change == 'unknown_state': record['product_state'] = 'ajar'
            if change == 'thin_attestation': record['support_attestation'] = 'ok'
            if change == 'strap_unsupported':
                p['handbag_identity']['identity']['straps']['reference_ids'] = ['inside']
                record['identity_sha256'] = selected_inputs.identity_sha256(p['handbag_identity'])
            if change == 'absence_outside_selection':
                p['handbag_identity']['identity']['straps']['reference_ids'] = ['side', 'inside']
                record['identity_sha256'] = selected_inputs.identity_sha256(p['handbag_identity'])
                shot['components']['straps'] = {'not_visible': True, 'reason': 'Strap tucked behind the bag', 'reference_ids': ['inside']}
                shot['product_box'] = [.28, .32, .72, .66]
            return p
        reasons = {'unknown_revision': 'Unknown handbag video input', 'extra_field': 'Unknown handbag video input',
                   'not_a_record': 'Unknown handbag video input', 'changed_canonical': 'another canonical handbag identity',
                   'dropped_canonical_fact_ref': 'another canonical handbag identity',
                   'selected_hash': 'distinct exact canonical reference', 'stray_original': 'distinct exact canonical reference',
                   'extra_model_input': 'exactly the selected originals', 'input_order': 'exactly the selected originals',
                   'duplicate': 'distinct exact canonical reference', 'three_selected': 'one or two',
                   'missing_side_view': 'do not show planned views: side', 'views_disagree': 'declare the planned views',
                   'no_front': 'declare the planned views', 'closed_interior': 'closed without interior',
                   'open_without_interior': 'open with an interior view', 'unknown_state': 'Product state',
                   'thin_attestation': 'Record why', 'strap_unsupported': 'visible straps',
                   'absence_outside_selection': 'absence of straps must rest on the selected'}
        for change, reason in reasons.items():
            with self.subTest(change=change), self.assertRaisesRegex(ValueError, reason):
                prepare_payload(mutate(change), self.root)
        self.assertFalse(self.db.exists())

    def test_whole_input_sequence_is_verified_not_just_the_leading_images(self):
        p = self.bag_plan(); payload = prepare_payload(p, self.root); tail = self.expected_tail(payload)
        content = payload['content']
        self.assertEqual(len(content), 1 + 2 + 1 + 1)  # text, front, side, studio, guide
        selected_inputs.verify_payload(p, content, *tail)
        studio, creative, guide = tail
        def changed(kind):
            c = copy.deepcopy(content)
            if kind == 'swapped': c[1], c[2] = c[2], c[1]
            if kind == 'truncated': del c[2]
            if kind == 'unselected_canonical_after_selected': c.insert(3, self.image('inside'))
            if kind == 'unselected_canonical_before_guide': c.insert(-1, self.image('inside'))
            if kind == 'trailing_extra': c.append(self.image('inside'))
            if kind == 'studio_replaced': c[3] = self.image('inside')
            if kind == 'guide_replaced': c[-1] = self.image('front')
            if kind == 'studio_missing': del c[3]
            if kind == 'second_text': c.insert(1, {'type': 'text', 'text': 'Also use the interior.'})
            if kind == 'text_not_first': c[0], c[1] = c[1], c[0]
            if kind == 'video_input': c.insert(3, {'type': 'video_url', 'video_url': {'url': 'https://example.com/v.mp4'}, 'role': 'reference_video'})
            if kind == 'extra_key': c[2]['detail'] = 'high'
            if kind == 'other_role': c[2]['role'] = 'first_frame'
            return c
        for kind in ('swapped', 'truncated', 'unselected_canonical_after_selected', 'unselected_canonical_before_guide',
                     'trailing_extra', 'studio_replaced', 'guide_replaced', 'studio_missing', 'second_text',
                     'text_not_first', 'video_input', 'extra_key', 'other_role'):
            with self.subTest(kind=kind), self.assertRaises(ValueError):
                selected_inputs.verify_payload(p, changed(kind), *tail)
        # An optional creative original is part of the sequence: it must be present exactly when declared.
        creative_sha = sha(self.root/'inside.jpg')
        with_creative = copy.deepcopy(content); with_creative.insert(-1, self.image('inside'))
        selected_inputs.verify_payload(p, with_creative, studio, creative_sha, guide)
        with self.assertRaises(ValueError): selected_inputs.verify_payload(p, content, studio, creative_sha, guide)
        with self.assertRaises(ValueError): selected_inputs.verify_payload(p, with_creative, studio, None, guide)
        for missing in ((None, None, guide), (studio, None, None)):
            with self.subTest(missing=missing), self.assertRaisesRegex(ValueError, 'incomplete'):
                selected_inputs.verify_payload(p, content, *missing)

    def test_prepare_payload_refuses_a_payload_whose_later_inputs_differ(self):
        import seedance
        p = self.bag_plan(); real = seedance.verify_creative_payload
        def add_unselected(payload, inspiration):  # runs inside prepare_payload, before the sequence check
            payload['content'].insert(3, self.image('inside')); return real(payload, inspiration)
        with patch('seedance.verify_creative_payload', side_effect=add_unselected), \
                self.assertRaisesRegex(ValueError, 'exactly the selected originals, studio'):
            prepare_payload(p, self.root)

    def test_model_input_disagreement_and_other_categories_refuse(self):
        p = self.bag_plan(); payload = prepare_payload(p, self.root); tail = self.expected_tail(payload)
        swapped = copy.deepcopy(payload['content']); swapped[1], swapped[2] = swapped[2], swapped[1]
        with self.assertRaisesRegex(ValueError, 'exactly the selected'):selected_inputs.verify_payload(p, swapped, *tail)
        with self.assertRaisesRegex(ValueError, 'exactly the selected'):selected_inputs.verify_payload(p, payload['content'][:2], *tail)
        perfume = copy.deepcopy(self.plan); perfume[selected_inputs.KEY] = p[selected_inputs.KEY]
        with self.assertRaisesRegex(ValueError, 'handbag plans only'):prepare_payload(perfume, self.root)
        encoded = dict(p, authentic_input_encoding_revision='lossless-png-webp-r1')  # encoding stays perfume-only
        with self.assertRaisesRegex(ValueError, 'encoding'):prepare_payload(encoded, self.root)

    def review(self, p, identity=None):
        (self.root/'data/state/reviews/2026-10-07-morning.json').write_text(json.dumps({'product_type': 'handbag',
            'handbag_identity': identity or p['handbag_identity'], 'product_details_assessment': {'revision': '15'},
            'motion_brief': {'revision': 'r6'}}))
        self.path.write_text(json.dumps(p)); self.cfg['pilot_video_authorization']['plan_sha256'] = sha(self.path)
        (self.root/'config/workflow.json').write_text(json.dumps(self.cfg))

    def test_submission_records_the_selection_for_replay(self):
        from seedance import submit
        p = self.bag_plan(); self.review(p)
        with patch('seedance.api', return_value={'id': 'task-bag'}) as api:
            self.assertEqual(submit(self.path, 'one', self.root, self.db)['status'], 'submitted')
        sent = api.call_args[0][1]['content']
        composition = json.loads((self.path.parent/'submitted-composition.json').read_text())
        self.assertEqual(composition[selected_inputs.KEY], p[selected_inputs.KEY])
        self.assertEqual(composition[selected_inputs.KEY + '_sha256'], selected_inputs.record_sha256(p[selected_inputs.KEY]))
        self.assertEqual(composition[selected_inputs.IMAGES], selected_inputs.payload_images(sent))
        self.assertEqual(composition[selected_inputs.IMAGES], [sha(self.root/'front.jpg'), sha(self.root/'side.jpg'),
                         sha(self.root/'source.jpg'), composition['guide_sha256']])
        selected_inputs.require_submitted(p, composition)
        for change in ('record', 'references', 'images_extra', 'images_order', 'images_missing', 'studio', 'guide', 'creative'):
            stale = copy.deepcopy(composition); images = stale[selected_inputs.IMAGES]
            if change == 'record': stale[selected_inputs.KEY]['product_state'] = 'open'
            if change == 'references': stale['product_references'] = stale['product_references'][:1]
            if change == 'images_extra': images.insert(2, sha(self.root/'inside.jpg'))
            if change == 'images_order': images[0], images[1] = images[1], images[0]
            if change == 'images_missing': stale.pop(selected_inputs.IMAGES)
            if change == 'studio': stale['studio_source'] = {}
            if change == 'guide': stale['guide_sha256'] = '0' * 64
            if change == 'creative': stale['creative_input'] = {'sha256': sha(self.root/'inside.jpg')}
            with self.subTest(change=change), self.assertRaises(ValueError):selected_inputs.require_submitted(p, stale)

    def assert_sent_nothing(self, api):
        api.assert_not_called()
        with connect(self.db) as c:
            row = c.execute('SELECT status, actual_usd FROM requests').fetchone()
        self.assertEqual((row['status'], row['actual_usd']), ('not_submitted', 0))

    def test_unselected_canonical_original_inserted_after_selected_never_reaches_post(self):
        # Reviewer's adversarial case: front + side, then an unselected canonical interior original, then studio and guide.
        import seedance
        p = self.bag_plan(); self.review(p); real = seedance.prepare_payload
        def prepare_then_insert(plan, root, **k):
            payload = real(plan, root, **k)
            payload['content'].insert(3, self.image('inside'))
            return payload
        with patch('seedance.prepare_payload', side_effect=prepare_then_insert), patch('seedance.api') as api:
            with self.assertRaisesRegex(ValueError, 'nothing was sent'):seedance.submit(self.path, 'one', self.root, self.db)
            self.assert_sent_nothing(api)

    def test_input_inserted_after_reservation_never_reaches_post(self):
        import seedance
        p = self.bag_plan(); self.review(p); real_prepare, real_reserve = seedance.prepare_payload, seedance.reserve
        prepared = {}
        def prepare(plan, root, **k):
            prepared['payload'] = real_prepare(plan, root, **k); return prepared['payload']
        def reserve_then_insert(*a, **k):
            budget = real_reserve(*a, **k)
            prepared['payload']['content'].insert(-1, self.image('inside'))  # same payload object the POST would send
            return budget
        with patch('seedance.prepare_payload', side_effect=prepare), patch('seedance.reserve', side_effect=reserve_then_insert), \
                patch('seedance.api') as api:
            with self.assertRaisesRegex(ValueError, 'nothing was sent'):seedance.submit(self.path, 'one', self.root, self.db)
            self.assert_sent_nothing(api)

    def test_composition_altered_before_post_sends_nothing(self):
        import seedance
        p = self.bag_plan(); self.review(p); real = seedance.refuse_joint_video; calls = []
        def joint(root, job, evidence, plan):  # second call runs after the composition is written, just before the POST
            calls.append(job)
            if len(calls) == 2:
                path = self.path.parent/'submitted-composition.json'; record = json.loads(path.read_text())
                record[selected_inputs.IMAGES] = record[selected_inputs.IMAGES][:2] + record[selected_inputs.IMAGES][-1:]
                path.write_text(json.dumps(record))
            return real(root, job, evidence, plan)
        with patch('seedance.refuse_joint_video', side_effect=joint), patch('seedance.api') as api:
            with self.assertRaisesRegex(ValueError, 'nothing was sent'):seedance.submit(self.path, 'one', self.root, self.db)
            self.assertEqual(len(calls), 2)
            self.assert_sent_nothing(api)

    def test_canonical_original_changed_after_reservation_sends_nothing(self):
        import seedance
        p = self.bag_plan(); self.review(p); real = seedance.prepare_payload
        def prepare_then_alter(plan, root, **k):
            payload = real(plan, root, **k)
            Image.new('RGB', (400, 600), 'white').save(self.root/'inside.jpg')  # unsent canonical original changes
            return payload
        with patch('seedance.prepare_payload', side_effect=prepare_then_alter), patch('seedance.api') as api:
            with self.assertRaisesRegex(ValueError, 'nothing was sent'):seedance.submit(self.path, 'one', self.root, self.db)
            api.assert_not_called()
        with connect(self.db) as c:self.assertEqual(c.execute('SELECT status FROM requests').fetchone()['status'], 'not_submitted')

    def test_changed_review_identity_blocks_before_reservation(self):
        from seedance import submit
        p = self.bag_plan(); other = copy.deepcopy(p['handbag_identity']); other['identity']['color']['value'] = 'Brown'
        self.review(p, other)
        with patch('seedance.reserve') as reserve, patch('seedance.api') as api, self.assertRaisesRegex(ValueError, 'identity differs'):
            submit(self.path, 'one', self.root, self.db)
        reserve.assert_not_called(); api.assert_not_called()

    def test_final_gate_requires_the_submitted_selection(self):
        import subprocess
        from handbag_video import gate
        from export_media import probe
        p = self.bag_plan(); self.path.write_text(json.dumps(p)); source = self.root/'native.mp4'; output = self.root/'story.mp4'
        for target, duration in [(source, 4), (output, 4.8)]:
            subprocess.run(['ffmpeg', '-v', 'error', '-f', 'lavfi', '-i', f'color=c=gray:s=96x128:r=24:d={duration}', '-c:v', 'libx264', '-pix_fmt', 'yuv420p', str(target)], check=True)
        manifest = {'exports': [{'profile': 'story', 'filename': 'story.mp4', 'source': str(source), 'source_sha256': sha(source), 'output_sha256': sha(output), 'output_info': probe(output), 'geometry': {'fit': 'crop', 'source_box': [0, 0, 96, 128]}, 'ending': {'fade_start_seconds': 2.4}}]}
        mp = self.root/'manifest.json'; mp.write_text(json.dumps(manifest)); pin = {'path': 'plan.json', 'sha256': sha(self.path)}
        job = {'id': p['job_id'], 'product_type': 'handbag', 'handbag_identity': p['handbag_identity'], 'product_details_assessment': {'revision': '15'}, 'video_generation_plan': pin, 'video_source_master': {'path': 'native.mp4', 'sha256': sha(source)}}
        asset = {'role': 'video', 'path': 'story.mp4', 'file': {'sha256': sha(output)}, 'video_source_plan': pin, 'video_export_manifest': {'path': 'manifest.json', 'sha256': sha(mp)}, 'export_profile': 'story', 'source_master_sha256': sha(source)}
        self.assertFalse(gate(self.root, job, asset, 'context')['ok'])  # no submitted composition
        composition = self.composition(p)
        (self.root/'submitted-composition.json').write_text(json.dumps(composition))
        self.assertFalse(gate(self.root, job, asset, 'context')['ok'])  # export not rendered against this composition
        manifest['exports'][0]['submitted_composition_sha256'] = sha(self.root/'submitted-composition.json')
        mp.write_text(json.dumps(manifest)); asset['video_export_manifest']['sha256'] = sha(mp)
        result = gate(self.root, job, asset, 'context'); self.assertTrue(result['ok'], result)
        self.assertEqual(result['binding']['selected_reference_ids'], ['front', 'side'])
        for change in ('references', 'images'):
            stale = copy.deepcopy(composition)
            if change == 'references': stale['product_references'] = p['references'][:1]
            else: stale[selected_inputs.IMAGES].insert(2, sha(self.root/'inside.jpg'))
            (self.root/'submitted-composition.json').write_text(json.dumps(stale))
            with self.subTest(change=change): self.assertFalse(gate(self.root, job, asset, 'context')['ok'])
        (self.root/'submitted-composition.json').write_text(json.dumps(composition))
        changed = copy.deepcopy(job); changed['handbag_identity']['identity']['color']['value'] = 'Brown'
        self.assertFalse(gate(self.root, changed, asset, 'context')['ok'])

    def composition(self, p):
        """The submitted composition seedance writes for this plan (fixture: no creative original)."""
        payload = prepare_payload(p, self.root)
        guide = base64.b64decode(payload['content'][-1]['image_url']['url'].split(',', 1)[1])
        return {'guide_sha256': hashlib.sha256(guide).hexdigest(), 'product_references': p['references'],
                'studio_source': {'sha256': sha(self.root/'source.jpg'), 'role': 'studio_alt', 'path': 'source.jpg'},
                **selected_inputs.composition(p, payload['content'])}

    def export_spec(self, p):
        import subprocess
        self.path.write_text(json.dumps(p))
        self.cfg.setdefault('video_source_policy', {})['default_export_profiles'] = ['story']
        (self.root/'config/workflow.json').write_text(json.dumps(self.cfg))
        source = self.root/'native.mp4'
        subprocess.run(['ffmpeg', '-v', 'error', '-f', 'lavfi', '-i', f'color=c=gray:s=96x128:r=24:d={p["parameters"]["duration"]}',
                        '-c:v', 'libx264', '-pix_fmt', 'yuv420p', str(source)], check=True)
        spec = {'job': p['job_id'], 'output_dir': 'rendered', 'assets': [{'id': 'bag-video', 'source': 'native.mp4',
                'profiles': ['story'], 'video_source_plan': {'path': 'plan.json', 'sha256': sha(self.path)},
                'video_source_master': {'path': 'native.mp4', 'sha256': sha(source)}, 'protected_box': [.3, .35, .7, .65]}]}
        path = self.root/'export-spec.json'; path.write_text(json.dumps(spec))
        return path

    def test_export_replays_the_submitted_composition(self):
        import export_media
        p = self.bag_plan(); spec = self.export_spec(p); composition_path = self.root/'submitted-composition.json'
        with patch.object(export_media, 'ROOT', self.root):
            with self.assertRaisesRegex(ValueError, 'need the submitted composition'):
                export_media.build_plan(spec)  # missing composition
            good = self.composition(p)
            for change in ('record', 'record_hash', 'selected_refs', 'images_extra', 'images_missing', 'guide'):
                stale = copy.deepcopy(good)
                if change == 'record': stale[selected_inputs.KEY]['product_state'] = 'open'
                if change == 'record_hash': stale[selected_inputs.KEY + '_sha256'] = '0' * 64
                if change == 'selected_refs': stale['product_references'] = list(reversed(p['references']))
                if change == 'images_extra': stale[selected_inputs.IMAGES].insert(2, sha(self.root/'inside.jpg'))
                if change == 'images_missing': stale.pop(selected_inputs.IMAGES)
                if change == 'guide': stale['guide_sha256'] = '0' * 64
                composition_path.write_text(json.dumps(stale))
                with self.subTest(change=change), self.assertRaisesRegex(ValueError, 'exact selected handbag video inputs'):
                    export_media.build_plan(spec)
            composition_path.write_text(json.dumps(good))
            plan = export_media.build_plan(spec); entry = plan['exports'][0]
            self.assertEqual(entry['submitted_composition_sha256'], sha(composition_path))
            changed = dict(good, prompt='edited after export planning'); composition_path.write_text(json.dumps(changed))
            with self.assertRaisesRegex(ValueError, 'Submitted composition changed during export'):
                export_media.render(entry, self.root/'story.mp4')
            dropped = {k: v for k, v in entry.items() if k != 'submitted_composition_sha256'}
            composition_path.write_text(json.dumps(good))
            with self.assertRaisesRegex(ValueError, 'Submitted composition changed during export'):
                export_media.render(dropped, self.root/'story.mp4')
            export_media.render(entry, self.root/'story.mp4')
            self.assertTrue((self.root/'story.mp4').is_file())

    def test_render_reauthenticates_every_canonical_original_before_encoding(self):
        import export_media
        p = self.bag_plan(); spec = self.export_spec(p)
        (self.root/'submitted-composition.json').write_text(json.dumps(self.composition(p)))
        output = self.root/'story.mp4'
        with patch.object(export_media, 'ROOT', self.root):
            entry = export_media.build_plan(spec)['exports'][0]
            for name, colour in (('inside', 'olive'), ('front', 'white')):  # unsent canonical, then a selected original
                original = (self.root/f'{name}.jpg').read_bytes()
                Image.new('RGB', (400, 600), colour).save(self.root/f'{name}.jpg')
                with self.subTest(original=name), self.assertRaisesRegex(ValueError, 'Handbag reference bytes changed'):
                    export_media.render(entry, output)
                self.assertFalse(output.exists())  # refused before any encoding
                (self.root/f'{name}.jpg').write_bytes(original)
            export_media.render(entry, output)
            self.assertTrue(output.is_file())

    def test_unmarked_handbag_video_export_is_unchanged(self):
        import export_media
        from tests import test_handbag_video
        p = test_handbag_video.HandbagVideo.bag(self)
        spec = self.export_spec(p)
        with patch.object(export_media, 'ROOT', self.root):
            entry = export_media.build_plan(spec)['exports'][0]
        self.assertNotIn('submitted_composition_sha256', entry)
        self.assertFalse((self.root/'submitted-composition.json').exists())

    def test_measured_framing_absence_must_rest_on_selected_originals(self):
        from handbag_video import measured_framing_passes
        import test_handbag_video
        asset = test_handbag_video.HandbagVideo.qa_asset(self)
        binding = asset['handbag_video_gate']; observed = asset['qa']['handbag_framing']
        binding['binding']['identity_reference_ids'] = {'handles': ['front'], 'straps': ['side', 'inside']}
        binding['binding']['selected_reference_ids'] = ['front', 'side']
        self.assertTrue(measured_framing_passes(observed, binding))
        sample = observed['measured_samples'][0]
        sample['components']['straps'] = {'not_visible': True, 'reason': 'Strap behind the bag', 'reference_ids': ['inside']}
        sample['product_box'] = [.28, .32, .72, .66]
        self.assertFalse(measured_framing_passes(observed, binding))
        binding['binding'].pop('selected_reference_ids')
        self.assertTrue(measured_framing_passes(observed, binding))  # unmarked plans keep their historical rule

    components = staticmethod(lambda: {'body': {'boxes': [[.28, .44, .72, .66]]}, 'handles': {'boxes': [[.32, .32, .68, .45]]},
                                       'straps': {'boxes': [[.25, .4, .75, .68]]}})


if __name__ == '__main__':
    unittest.main()

"""AGENTS r109: perfume studio sets keep the original's construction and sourced ingredients."""
import copy, hashlib, json, sys, tempfile, unittest
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import image_crop_guide as guide
import image_request as request
import studio_set
from tests.scope_evidence import current_queue

ROOT = Path(__file__).resolve().parents[1]
URL = 'https://example.test/perfume-notes'
NAME = 'Maison Example Peach Jasmine'
T = {'width_fraction': .12, 'height_fraction': .18}
INPUTS = [{'index': 1, 'use': 'identity_material_only'}, {'index': 2, 'use': 'creative_style_only'}]
NOTES = [{'id': 'n-peach', 'name': 'Peach'}, {'id': 'n-jasmine', 'name': 'Jasmine'},
         {'id': 'n-sandalwood', 'name': 'Sandalwood'}]
NEW_LINE = ('- Creative 2 studio set: keep its composition/backdrop/surfaces/layers/props/light; ignore its product '
            'size/placement. Replace all products/branding with one authentic bottle; ingredients become Peach, '
            'Jasmine, Sandalwood.')
PROFILES = {
    request.DIRECT_PROFILE_V5: (request.direct_prompt_v5, {'protected_region_normalized': [.395, .22, .605, .78],
                                                          'maximum_union_fraction': [.21, .56]}, studio_set.ROLES),
    request.DIRECT_PROFILE_V6: (request.direct_prompt_v6, {'revision': guide.TARGET_REVISION, 'target_footprint': T,
                                                          'target_footprint_normalized': [.44, .41, .56, .59]},
                                studio_set.ROLES),
    request.DIRECT_PROFILE_V7: (request.direct_prompt_v7, {'revision': guide.AUTHENTIC_LAYOUT_REVISION,
                                                          'placed_rectangle_normalized': [.44, .3, .56, .7]},
                                ('studio', 'detail', 'extra', 'studio_fifth')),
    request.DIRECT_PROFILE_V8: (request.direct_prompt_v8, {'revision': guide.COMPLETE_GROUP_REVISION,
                                                          'placed_rectangle_normalized': [.4, .3, .6, .7],
                                                          'complete_group': {'kind': 'bottle_closed_box'}},
                                studio_set.ROLES),
}


def assessment():
    return {'revision': 'assess-r1',
            'product': {'product_name': NAME, 'concentration': 'Eau de Parfum', 'size': '50 ml'},
            'sources': [{'id': 'src', 'url': URL}, {'id': 'other', 'url': 'https://other.test/notes'}],
            'selected_source_id': 'src',
            'notes': [*({**n, 'source_id': 'src', 'source_url': URL} for n in NOTES),
                      {'id': 'n-amber', 'name': 'Amber', 'source_id': 'other', 'source_url': 'https://other.test/notes'}]}


def spec(a=None, notes=NOTES):
    a = a or assessment()
    return {'assessment_revision': a['revision'], 'assessment_sha256': studio_set.digest(a),
            'notes': copy.deepcopy(notes)}


def contract(profile=request.DIRECT_PROFILE_V6, role='studio', **extra):
    return {'job': '2026-10-12-evening', 'role': role, 'product': NAME + ' Eau de Parfum 50 ml',
            'product_type': 'perfume', 'palette': ['charcoal', 'oxblood', 'amber'],
            'photo_workflow_revision': 'all-items-five-r1', 'prompt_profile': profile, 'framing_target': dict(T),
            **extra}


def marked(d, a=None, notes=NOTES):
    return {**d, 'studio_set_revision': studio_set.REVISION, 'studio_ingredients': spec(a, notes)}


class StudioSetTests(unittest.TestCase):
    def setUp(self):
        current_queue(self, '2026-10-12-evening')  # AGENTS r110: explicit current row for gated paths

    def write_review(self, root, review=None, a=None):
        path = root / 'data/state/reviews/2026-10-12-evening.json'
        path.parent.mkdir(parents=True, exist_ok=True)
        if review is None:
            review = {'product_type': 'perfume', 'product_name': NAME, 'scent_assessment': a or assessment()}
        path.write_text(json.dumps(review))

    def test_every_profile_and_studio_role_replaces_only_the_set_clauses(self):
        rest = lambda lines: [x for x in lines if not x.startswith(
            ('- Studio', '- Creative', '- Image ', '- Palette:', '- Shared set palette:'))]
        palette = '- Palette: charcoal, oxblood, amber' + studio_set.PALETTE
        for profile, (compile_prompt, meta, roles) in PROFILES.items():
            for role in roles:
                with self.subTest(profile=profile, role=role):
                    d = contract(profile, role)
                    before = compile_prompt(d, 'Exact perfume', INPUTS, ('guide', 'hash', meta)).splitlines()
                    after = compile_prompt(marked(d), 'Exact perfume', INPUTS, ('guide', 'hash', meta)).splitlines()
                    self.assertEqual(rest(after), rest(before))
                    self.assertEqual(len(after), len(before) - 1)  # studio line folds into the set clause
                    old = next(x for x in before if x.startswith(('- Creative', '- Image ')))
                    boxed = any('fully closed' in x for x in before)
                    line = NEW_LINE.replace('bottle;', 'bottle and closed box;') if boxed else NEW_LINE
                    self.assertIn(line + next((p for p in studio_set.PACKAGING if p in old), ''), after)
                    self.assertIn(palette, after)
                    self.assertNotIn('overrides creative colors', '\n'.join(after))
                    self.assertNotIn('remove depicted products', '\n'.join(after))
                    self.assertEqual(after[-1], before[-1])
                    self.assertLessEqual(len(' '.join(after).split()), 150)

    def test_scene_reference_clause_is_replaced_too(self):
        d = contract(revision='scene-contract-r5', posting_date='2026-10-12', photo_set_revision='five-photos-r1',
                     delivery_naming_revision='five-photos-r1',
                     scene_reference_revision='physical-support-pose-viewpoint-r1')
        compile_prompt, meta, _ = PROFILES[request.DIRECT_PROFILE_V6]
        prompt = compile_prompt(marked(d), 'Exact perfume', INPUTS, ('guide', 'hash', meta))
        self.assertIn(NEW_LINE, prompt)
        self.assertNotIn('support, product pose and viewpoint', prompt)

    def test_hero_bags_and_jewelry_cannot_opt_in_and_are_not_required(self):
        compile_prompt, meta, _ = PROFILES[request.DIRECT_PROFILE_V5]
        for d in (contract(request.DIRECT_PROFILE_V5, 'hero'),
                  contract(request.DIRECT_PROFILE_V5, product_type='handbag'),
                  contract(request.DIRECT_PROFILE_V5, product_type='jewelry')):
            with self.subTest(role=d['role'], kind=d['product_type']):
                self.assertFalse(studio_set.required(d))
                compile_prompt(d, 'Exact item', INPUTS, ('guide', 'hash', meta))
                with self.assertRaisesRegex(ValueError, 'perfume studio roles only'):
                    compile_prompt(marked(d), 'Exact item', INPUTS, ('guide', 'hash', meta))
        with self.assertRaisesRegex(ValueError, 'r5-r8'):
            studio_set.validate(marked(contract(request.DIRECT_PROFILE_V4)))

    def test_malformed_ingredient_fields_fail(self):
        d = contract()
        bad = [None, {}, {**spec(), 'extra': 1}, {**spec(), 'assessment_sha256': 'x'},
               {**spec(), 'assessment_revision': ''}, {**spec(), 'notes': []},
               {**spec(), 'notes': NOTES + [{'id': 'a', 'name': 'A'}, {'id': 'b', 'name': 'B'}]},
               {**spec(), 'notes': [NOTES[0], NOTES[0]]}, {**spec(), 'notes': [{'id': 'n', 'name': ' Peach'}]},
               {**spec(), 'notes': [{'id': 'n', 'name': 'Peach\nRose'}]},
               {**spec(), 'notes': [{'id': 'n', 'name': 'Peach', 'tier': 'top'}]},
               {**spec(), 'notes': [{'id': 'n', 'name': ' '.join(['word'] * 9)}]}]
        for value in bad:
            with self.subTest(value=value), self.assertRaises(ValueError):
                studio_set.validate({**d, 'studio_set_revision': studio_set.REVISION, 'studio_ingredients': value})
        for value in ({**d, 'studio_set_revision': 'studio-set-r0', 'studio_ingredients': spec()},
                      {**d, 'studio_ingredients': spec()}):
            with self.assertRaisesRegex(ValueError, 'Unsupported'):
                studio_set.validate(value)

    def test_source_identity_and_missing_facts(self):
        changed = assessment(); changed['notes'][0]['name'] = 'Peaches'
        sizeless = assessment(); del sizeless['product']['size']
        uncited = assessment(); uncited['sources'][0]['url'] = ''
        urlless = assessment(); urlless['notes'][0].pop('source_url')
        cases = [
            ({}, {**marked(contract()), 'studio_ingredients': {**spec(), 'assessment_revision': 'assess-r0'}}, 'changed'),
            ({}, {**marked(contract()), 'studio_ingredients': spec(changed)}, 'changed'),
            ({}, marked(contract(product='Other House Rose Eau de Parfum 50 ml')), 'differs'),
            ({}, marked(contract(product=NAME + ' Eau de Parfum 100 ml')), 'differs'),
            ({}, marked(contract(product=NAME + ' Eau de Toilette 50 ml')), 'differs'),
            ({}, marked(contract(product=NAME + ' Intense Eau de Parfum 50 ml')), 'differs'),
            ({}, marked(contract(product=NAME + ' Eau de Parfum 150 ml')), 'differs'),
            ({}, marked(contract(product=NAME + ' Eau de Parfum 50 ml Tester')), 'differs'),
            ({}, marked(contract(), notes=[{'id': 'n-rose', 'name': 'Rose'}]), 'not a verified note'),
            ({}, marked(contract(), notes=[{'id': 'n-peach', 'name': 'White Peach'}]), 'not a verified note'),
            ({}, marked(contract(), notes=[{'id': 'n-amber', 'name': 'Amber'}]), 'cited source'),
            ({'a': sizeless}, marked(contract(), sizeless), 'differs'),
            ({'a': uncited}, marked(contract(), uncited), 'cited source'),
            ({'a': urlless}, marked(contract(), urlless), 'cited source'),
            ({'review': {'product_type': 'perfume', 'product_name': NAME}}, marked(contract()), 'perfume scent assessment'),
            ({'review': {'product_type': 'handbag', 'product_name': NAME, 'scent_assessment': assessment()}},
             marked(contract()), 'perfume scent assessment'),
        ]
        for review, d, message in cases:
            with self.subTest(message=message, product=d['product']), tempfile.TemporaryDirectory() as td:
                root = Path(td); self.write_review(root, **review)
                with self.assertRaisesRegex(ValueError, message):
                    studio_set.require_new(d, root)
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            with self.assertRaisesRegex(ValueError, 'require the job review'):
                studio_set.require_new(marked(contract()), root)
            self.write_review(root)
            studio_set.require_new(marked(contract()), root)
            studio_set.require_new(marked(contract(product=NAME.upper() + '  eau de parfum 50ML')), root)
            studio_set.require_new(contract(role='hero'), root)
            studio_set.require_new(contract(product_type='handbag'), root)
            with self.assertRaisesRegex(ValueError, 'requires studio_set_revision'):
                studio_set.require_new(contract(), root)
        with tempfile.TemporaryDirectory() as td:
            root = Path(td); a = assessment(); a['product']['product_name'] = NAME + ' Eau de Parfum'
            self.write_review(root, {'product_type': 'perfume', 'product_name': NAME + ' Eau de Parfum',
                                     'scent_assessment': a})
            studio_set.require_new(marked(contract(), a), root)  # a name ending in its concentration is not repeated
            with self.assertRaisesRegex(ValueError, 'differs'):
                studio_set.require_new(marked(contract(product=NAME + ' Eau de Parfum Eau de Parfum 50 ml'), a), root)

    def test_new_prepare_cannot_forget_the_marker(self):
        from inspiration_selection import PRODUCT_POLICY
        with tempfile.TemporaryDirectory() as td, patch('photo_set.require_next_run_contract'):
            root = Path(td); cp = root / 'contract.json'
            base = contract(inspiration_usage_policy=PRODUCT_POLICY)
            for role in studio_set.ROLES:
                cp.write_text(json.dumps({**base, 'role': role}))
                with self.subTest(role=role), self.assertRaisesRegex(ValueError, 'requires studio_set_revision'):
                    request._prepare(cp, root, reference_run='run')
            self.write_review(root)
            for d in ({**base, 'role': 'hero'}, marked(base)):
                cp.write_text(json.dumps(d))
                with self.assertRaises(Exception) as caught:  # later fixture gates; the r109 gate passed
                    request._prepare(cp, root, reference_run='run')
                self.assertNotIn('studio_set_revision', str(caught.exception))
                self.assertNotIn('Studio ingredient', str(caught.exception))
            self.assertFalse((root / 'requests').exists())

    def test_unbound_stale_request_fails_preflight_bound_history_does_not(self):
        from inspiration_selection import PRODUCT_POLICY
        d = contract(inspiration_usage_policy=PRODUCT_POLICY)
        # Real requests always carry job; setUp's current_queue admits exactly this row (AGENTS r110).
        r = {'request_id': 'img-stale', 'job': d['job'], 'model_inputs': [], 'contract': {'path': 'contract.json'}}
        with tempfile.TemporaryDirectory() as td, patch('photo_set.require_next_run_contract'), \
                patch('generation_framing.validate'), patch('drive_reference_review.validate'):
            root = Path(td); folder = root / 'requests/img-stale'; folder.mkdir(parents=True)
            path = folder / 'request.json'; path.write_text('{}')
            with patch.object(request, 'verify_request', return_value=(r, d)):
                with self.assertRaisesRegex(ValueError, 'requires studio_set_revision.*reconcile tool history'):
                    request.preflight(path, root)
                (folder / 'binding.json').write_text('{}')
                with self.assertRaisesRegex(ValueError, 'Invalid binding'):
                    request.preflight(path, root)
                bound = {'request_id': 'img-stale', 'request_sha256': request.sha(path)}
                with patch.object(request, 'verify_chain', return_value={**bound, 'request_id': 'img-other'}), \
                        self.assertRaisesRegex(ValueError, 'does not belong'):
                    request.preflight(path, root)
                with patch.object(request, 'verify_chain', return_value=bound):
                    self.assertEqual(request.preflight(path, root)['status'], 'ready')
            (folder / 'binding.json').unlink(); self.write_review(root)
            with patch.object(request, 'verify_request', return_value=(r, marked(d))):
                self.assertEqual(request.preflight(path, root)['status'], 'ready')

    def test_marked_set_rejects_outpaint_edits_unmarked_keeps_them(self):
        lines = ['- Creative: original', '- Palette: charcoal']
        outpaint = INPUTS + [{'index': 3, 'use': 'composition_outpaint_only'}]
        with self.assertRaisesRegex(ValueError, 'composition_outpaint_only'):
            studio_set.apply(list(lines), marked(contract()), outpaint)
        unmarked = list(lines)
        studio_set.apply(unmarked, contract(), outpaint)
        self.assertEqual(unmarked, lines)

    def test_preflight_studio_binding_gate_is_perfume_only_scope_gate_is_universal(self):
        from inspiration_selection import PRODUCT_POLICY
        # AGENTS r110 runs for every unbound role/category; setUp's current_queue admits this exact job.
        r = {'request_id': 'img-other', 'job': '2026-10-12-evening', 'model_inputs': [],
             'contract': {'path': 'contract.json'}}
        others = (contract(role='hero', inspiration_usage_policy=PRODUCT_POLICY),
                  contract(product_type='handbag', inspiration_usage_policy=PRODUCT_POLICY),
                  contract(product_type='jewelry', inspiration_usage_policy=PRODUCT_POLICY))
        with tempfile.TemporaryDirectory() as td, patch('photo_set.require_next_run_contract'), \
                patch('generation_framing.validate'), patch('drive_reference_review.validate'):
            root = Path(td); folder = root / 'requests/img-other'; folder.mkdir(parents=True)
            path = folder / 'request.json'; path.write_text('{}')
            for bound in (False, True):
                if bound:
                    (folder / 'binding.json').write_text('{}')  # historical preflight never verified it
                for d in others:
                    with self.subTest(bound=bound, role=d['role'], kind=d['product_type']), \
                            patch.object(request, 'verify_request', return_value=(r, d)):
                        self.assertEqual(request.preflight(path, root)['status'], 'ready')

    def test_request_body_stamps_marker_and_keeps_direct_input_order(self):
        from PIL import Image
        with tempfile.TemporaryDirectory() as td:
            root = Path(td); g = root / 'guide.png'
            guide.render(g, product_type='perfume', revision=guide.TARGET_REVISION, target_footprint=T)
            product, creative = root / 'product.png', root / 'original.png'
            Image.new('RGB', (20, 30), 'black').save(product); Image.new('RGB', (30, 40), 'white').save(creative)
            d = contract(revision='scene-contract-r5', posting_date='2026-10-12', photo_set_revision='five-photos-r1',
                         delivery_naming_revision='five-photos-r1', feedback_revision='r109',
                         generation_contract_revision='r109',
                         framing_target_basis='Composition envelope planned from inspected authentic complete-item and contact proportions.',
                         framing_guidance={'revision': guide.TARGET_REVISION, 'master_size': [1536, 1152], 'product_type': 'perfume'},
                         crop_guide=[{'path': 'guide.png', 'sha256': guide.sha(g),
                                      'metadata': {'path': 'guide.json', 'sha256': guide.sha(g.with_suffix('.json'))}}],
                         product_inputs=[{'path': 'product.png', 'sha256': guide.sha(product), 'model_input': True,
                                          'use': 'identity_material_only'}],
                         research_references=[{'path': 'original.png', 'sha256': guide.sha(creative), 'model_input': True,
                                               'drive_file_id': 'actual-original'}],
                         drive_reference_review={'selected_file_ids': ['actual-original']})
            built = {}
            for key, value in (('plain', d), ('marked', marked(d))):
                cp = root / (key + '.json'); cp.write_text(json.dumps(value))
                with patch.object(request.direction, 'validate_scene_contract_r3', return_value=value), \
                        patch.object(request, 'compile_prompt', return_value='historical discarded staging'), \
                        patch('drive_reference_review.validate', return_value=[]):
                    built[key] = request.build_request(cp, root)
            body, prompt, _, _ = built['marked']
            self.assertEqual([x['use'] for x in body['model_inputs']],
                             ['identity_material_only', 'creative_style_only', 'composition_guide_only'])
            self.assertEqual(body['model_inputs'][1]['path'], 'original.png')
            self.assertEqual((body['studio_set_revision'], body['studio_ingredients']), (studio_set.REVISION, spec()))
            self.assertFalse(set(studio_set.FIELDS) & set(built['plain'][0]))
            self.assertNotIn('ingredients become', built['plain'][1])
            self.assertIn(NEW_LINE, prompt)
            self.assertLessEqual(len(prompt.split()), 150)

    def test_worst_case_names_notes_and_limits_fit_every_profile(self):
        name = 'KAYALI Lovefest Burning Cherry | 48 Eau de Parfum 100 ml'
        limits = [' '.join(['limit'] * 25)]
        longest = [{'id': 'a', 'name': 'Black Cherry'}, {'id': 'b', 'name': 'Rose Damascena'},
                   {'id': 'c', 'name': 'Palo Santo'}, {'id': 'd', 'name': 'Guaiac Wood'}]
        for profile, (compile_prompt, meta, roles) in PROFILES.items():
            for role in [r for r in ('studio_alt', 'studio_fifth') if r in roles]:
                with self.subTest(profile=profile, role=role):
                    d = marked(contract(profile, role, source_constraints=limits), notes=longest)
                    prompt = compile_prompt(d, name, INPUTS, ('guide', 'hash', meta))
                    self.assertIn('ingredients become Black Cherry, Rose Damascena, Palo Santo, Guaiac Wood.', prompt)
                    self.assertIn('- Source limits: ' + limits[0], prompt)
                    self.assertTrue(prompt.splitlines()[-1].startswith(('- Final', '- Diagram')))
                    self.assertLessEqual(len(prompt.split()), 150)
        compile_prompt, meta, _ = PROFILES[request.DIRECT_PROFILE_V6]
        d = marked(contract(role='studio_alt', source_constraints=limits), notes=longest)
        self.assertIn('fully closed matching retail box', compile_prompt(d, name, INPUTS, ('guide', 'hash', meta)))
        with self.assertRaisesRegex(ValueError, 'exceeds150'):
            compile_prompt(d, name + ' Extra' * 10, INPUTS, ('guide', 'hash', meta))

    def test_historical_direct_prompts_recompile_byte_identically(self):
        compilers = {profile: value[0] for profile, value in PROFILES.items()}
        compared = []
        for path in sorted((ROOT / 'data/references').glob('**/requests/*/request.json')):
            r = json.loads(path.read_text())
            if r.get('prompt_profile') not in compilers:
                continue
            contract_path, prompt_path = ROOT / r['contract']['path'], ROOT / r['prompt_path']
            if (not contract_path.is_file() or not prompt_path.is_file()
                    or hashlib.sha256(contract_path.read_bytes()).hexdigest() != r['contract']['sha256']):
                continue
            d = json.loads(contract_path.read_text())
            self.assertFalse(set(studio_set.FIELDS) & set(d), path)
            try:
                text = compilers[r['prompt_profile']](d, r['product'], r['model_inputs'], (None, None, r['framing_guidance']))
            except (ValueError, KeyError):
                continue  # Already outside the current compiler's accepted inputs; strict verify reports it.
            self.assertEqual(text, prompt_path.read_text(), path)
            compared.append(path)
        if not compared:
            self.skipTest('No local historical direct-reference requests')

    def test_actual_studio_contract_keeps_history_and_accepts_real_sourced_notes(self):
        folder = ROOT / 'data/references/next-week-20261009/art-direction/2026-10-14-evening'
        rp = folder / 'requests/img-2026-10-14-evening-studio-4daf426359e9/request.json'
        review_path = ROOT / 'data/state/reviews/2026-10-14-evening.json'
        if not rp.is_file() or not review_path.is_file():
            self.skipTest('Local 2026-10-14 studio request/review not available')
        r = json.loads(rp.read_text()); cp = ROOT / r['contract']['path']
        if hashlib.sha256(cp.read_bytes()).hexdigest() != r['contract']['sha256']:
            self.skipTest('Contract no longer matches its historical request')
        d = json.loads(cp.read_text()); framing = (None, None, r['framing_guidance'])
        historical = (ROOT / r['prompt_path']).read_text()
        self.assertEqual(request.direct_prompt_v6(d, r['product'], r['model_inputs'], framing), historical)
        a = json.loads(review_path.read_text())['scent_assessment']
        notes = [{'id': n['id'], 'name': n['name']} for n in a['notes'][:3]]
        changed = {**d, 'studio_set_revision': studio_set.REVISION, 'studio_ingredients': {
            'assessment_revision': a['revision'], 'assessment_sha256': studio_set.digest(a), 'notes': notes}}
        studio_set.require_new(changed, ROOT)
        prompt = request.direct_prompt_v6(changed, r['product'], r['model_inputs'], framing)
        keep = lambda text: [x for x in text.splitlines() if not x.startswith(('- Creative', '- Studio', '- Palette:'))]
        self.assertEqual(keep(prompt), keep(historical))
        self.assertIn('ingredients become ' + ', '.join(n['name'] for n in notes) + '.', prompt)
        self.assertNotIn('physical support, product pose and viewpoint', prompt)
        self.assertLessEqual(len(prompt.split()), 150)


if __name__ == '__main__':
    unittest.main()

"""r6 typed sourced-stack studio_alt framing edit (same source-scene-framing-edit-r1 marker)."""
import contextlib, copy, json, sys, tempfile, unittest
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import image_crop_guide as guide
import image_request as request
import packaging_arrangement as arrangement
import studio_set

ID, EDIT = 'identity_material_only', request.FRAMING_EDIT_USE
NAME = 'Jo Malone London Vanilla & Anise Cologne 100 ml'
T = {'width_fraction': .12, 'height_fraction': .24}
META = {'revision': guide.TARGET_REVISION, 'target_footprint': T, 'target_footprint_normalized': [.44, .38, .56, .62]}
PLAIN = [{'index': 1, 'use': ID}, {'index': 2, 'use': ID}, {'index': 3, 'use': 'creative_style_only'},
         {'index': 4, 'use': 'composition_guide_only'}]
INPUTS = [*PLAIN[:2], {'index': 3, 'use': EDIT}, {'index': 4, 'use': 'creative_style_only'},
          {'index': 5, 'use': 'composition_guide_only'}]
MODE = {'framing_repair_revision': request.FRAMING_EDIT_REVISION, 'edit_source': {'use': EDIT}}
# Real 2026-10-18-morning unmarked typed stack: 134 words, as the bound r2 attestation records.
PLAIN_PROMPT = (
    '- FRAMING FIRST: match final guide envelope 12.00% width/24.00% height, x44.00–56.00%, y38.00–62.00%. '
    'Scene fills remaining frame.\n'
    '- Jo Malone London Vanilla & Anise Cologne 100 ml: originals 1,2 govern appearance/geometry only. '
    'IGNORE their subject size/crop.\n'
    '- Creative 3 studio set: keep its composition/backdrop/surfaces/layers/props/light; ignore its product '
    'size/placement. Replace all products/branding with one authentic bottle and closed box; ingredients become '
    'Orchid, Jasmine.\n'
    '- Palette: charcoal, cream, amber for backdrop/surfaces/light; keep product/packaging and natural ingredient '
    'colors.\n'
    '- Center product body and complete union. Preserve proportions, attached parts, required '
    'packaging/support/contact. Original 1 governs compact stack: bottle upright on fully closed horizontal '
    'matching box; box grounded; whole box/ribbon/contacts visible.\n'
    '- Photorealistic4:3; no padding/filler/added text/logos.\n'
    '- Source limits: Preserve labels, silver cap, black ribbon and closure.\n'
    '- Final guide controls footprint size/position only, never item shape. Never render markings.\n')
EDIT_LINE = ('- EDIT image 3: double camera distance; roughly halve whole-group dimensions to fit guide. '
             'No resizing/padding; not identity/set authority.')


def stack(pair='a' * 64, bottle='b' * 64, **extra):
    """Typed sourced-stack r6 studio_alt shaped like the real 2026-10-18-morning contract."""
    return {'revision': 'scene-contract-r5', 'job': '2026-10-18-morning', 'role': 'studio_alt',
            'posting_date': '2026-10-18', 'product': NAME, 'product_type': 'perfume',
            'palette': ['charcoal', 'cream', 'amber'], 'photo_workflow_revision': 'all-items-five-r1',
            'photo_set_revision': 'five-photos-r1', 'delivery_naming_revision': 'five-photos-r1',
            'prompt_profile': request.DIRECT_PROFILE_V6, 'framing_target': dict(T), 'packaging_visible': True,
            'framing_guidance': {'revision': arrangement.GUIDE, 'master_size': [1536, 1152], 'product_type': 'perfume'},
            'product_inputs': [{'path': 'pair.webp', 'sha256': pair, 'model_input': True, 'use': ID},
                               {'path': 'bottle.png', 'sha256': bottle, 'model_input': True, 'use': ID}],
            'packaging_evidence': {
                'packaging_state': 'closed_assembled', 'bottle_position': arrangement.POSITION,
                'required_packages': 1, 'required': True, 'reference': {'path': 'refs/pair.webp', 'sha256': pair},
                'closed_reference_review': {'path': 'refs/closed.json', 'sha256': 'c' * 64},
                'arrangement': {'revision': arrangement.REVISION, 'kind': arrangement.KIND,
                                'review': {'path': 'refs/arrangement.json', 'sha256': 'd' * 64}}},
            'source_constraints': ['Preserve labels, silver cap, black ribbon and closure.'],
            'studio_set_revision': studio_set.REVISION,
            'studio_ingredients': {'assessment_revision': 'assess-r2', 'assessment_sha256': 'e' * 64,
                                   'notes': [{'id': 'orchid', 'name': 'Orchid'}, {'id': 'jasmine', 'name': 'Jasmine'}]},
            **extra}


def prompt_for(d, inputs=INPUTS, name=NAME):
    return request.direct_prompt_v6(d, name, inputs, ('guide', 'hash', META))


class StackPromptTests(unittest.TestCase):
    def test_unmarked_typed_r6_prompt_bytes_unchanged_and_reject_stray_edit(self):
        self.assertEqual(prompt_for(stack(), PLAIN), PLAIN_PROMPT)
        self.assertEqual(len(PLAIN_PROMPT.split()), 134)
        with self.assertRaisesRegex(ValueError, 'requires framing_repair_revision'):
            prompt_for(stack(), INPUTS)
        with self.assertRaisesRegex(ValueError, 'Sourced arrangement inputs'):
            arrangement.apply_prompt([], INPUTS)  # legacy order never admits an edit

    def test_marked_stack_keeps_r109_and_stack_orders_edit_creative_guide_and_fits(self):
        plain = PLAIN_PROMPT.splitlines()
        text = prompt_for({**stack(), **MODE})
        lines = text.splitlines()
        self.assertEqual(lines[0], plain[0][:-len(' Scene fills remaining frame.')])
        self.assertEqual(lines[1], EDIT_LINE)
        self.assertEqual(lines[2:], [x.replace('- Creative 3 ', '- Creative 4 ') for x in plain[1:]])
        self.assertTrue(lines[5].endswith(arrangement.STACK))
        self.assertEqual(len(text.split()), 149)  # real case: 134 - 4 generic scene words + 19 EDIT words
        with self.assertRaisesRegex(ValueError, 'exceeds150'):
            prompt_for({**stack(), **MODE}, name=NAME + ' Extra' * 2)  # 151 words: fail, never truncate

    def test_wrong_order_duplicates_and_missing_inputs_fail(self):
        c, g = 'creative_style_only', 'composition_guide_only'
        for uses in ([ID, ID, c, EDIT, g], [EDIT, ID, ID, c, g], [ID, ID, EDIT, EDIT, c, g],
                     [ID, ID, EDIT, c, c, g], [ID, EDIT, c, g], [ID, ID, c, g], [ID, ID, EDIT, c]):
            with self.subTest(uses=uses), self.assertRaises(ValueError):
                prompt_for({**stack(), **MODE}, [{'index': i + 1, 'use': u} for i, u in enumerate(uses)])

    def test_mode_admits_only_typed_r6_stack_and_r5_compiler_unchanged(self):
        marked = {**stack(), **MODE}
        self.assertTrue(request.validate_framing_edit(marked))
        self.assertFalse(request.validate_framing_edit(stack()))
        beside, untyped = copy.deepcopy(marked), copy.deepcopy(marked)
        del beside['packaging_evidence']['arrangement'], untyped['packaging_evidence']['arrangement']
        beside['packaging_evidence']['bottle_position'] = 'outside_beside'
        cases = [(beside, 'boxed r109'), (untyped, 'typed sourced arrangement'),
                 ({**marked, 'prompt_profile': request.DIRECT_PROFILE_V7}, 'boxed r109'),
                 ({**marked, 'prompt_profile': request.DIRECT_PROFILE_V8}, 'boxed r109'),
                 ({**marked, 'prompt_profile': request.DIRECT_PROFILE_V5}, 'r6 target-footprint only'),
                 ({**marked, 'role': 'hero'}, 'boxed r109'), ({**marked, 'role': 'studio'}, 'boxed r109'),
                 ({k: v for k, v in marked.items() if k not in studio_set.FIELDS}, 'boxed r109'),
                 ({**marked, 'framing_repair_revision': 'source-scene-framing-edit-r2'}, 'Unsupported framing_repair'),
                 ({k: v for k, v in marked.items() if k != 'edit_source'}, 'edit_source use')]
        for d, message in cases:
            with self.subTest(message=message), self.assertRaisesRegex(ValueError, message):
                request.validate_framing_edit(d)
        with patch('fourth_packaging_fallback.requested', return_value=True), \
                self.assertRaisesRegex(ValueError, 'boxed r109'):
            request.validate_framing_edit(marked)
        self.assertEqual(request.FRAMING_EDIT_COMPILER,
                         'image-prompt-compiler-framing-direct-reference-r5-source-scene-framing-edit-r1')
        self.assertNotEqual(request.FRAMING_EDIT_COMPILER_V6, request.FRAMING_EDIT_COMPILER)


class StackRequestTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory(); self.addCleanup(folder.cleanup)
        self.root = root = Path(folder.name); self.cp = root / 'contract.json'
        for name in ('pair.webp', 'bottle.png', 'scene.png', 'original.png', 'guide.png'):
            (root / name).write_bytes(name.encode())  # fake bytes: only hashes and bindings matter
        for name, master in (('binding.json', 'scene.png'), ('creative-binding.json', 'original.png')):
            (root / name).write_text(json.dumps({'master': {'path': master}}))
        self.h = h = lambda name: request.sha(root / name)
        self.prior = stack(h('pair.webp'), h('bottle.png'), feedback_revision='r109', generation_contract_revision='r109',
                           research_references=[{'path': 'original.png', 'sha256': h('original.png'),
                                                 'model_input': True, 'drive_file_id': 'fresh-original'}],
                           drive_reference_review={'selected_file_ids': ['fresh-original']})
        self.d = {**self.prior, 'framing_repair_revision': request.FRAMING_EDIT_REVISION,
                  'edit_source': {'use': EDIT, 'identity_authority': False, 'path': 'scene.png',
                                  'sha256': h('scene.png'), 'generation_binding': 'binding.json',
                                  'generation_binding_sha256': h('binding.json')}}
        self.chain = {'job': self.d['job'], 'role': 'studio_alt', 'request_id': 'img-r2', 'contract': self.prior}

    @contextlib.contextmanager
    def env(self, d, chain=None):
        descriptor = {'path': 'guide.png', 'sha256': self.h('guide.png'),
                      'use': 'composition_guide_only', 'identity_authority': False}
        with patch.object(request.direction, 'validate_scene_contract_r3', return_value=d), \
                patch.object(request, 'compile_prompt', return_value='historical discarded staging\n'), \
                patch('drive_reference_review.validate', return_value=[]), \
                patch('generation_framing.validate', return_value=(descriptor, '', META)), \
                patch.object(request, 'verify_chain', return_value=chain or self.chain) as verify:
            yield verify

    def build(self, d):
        self.cp.write_text(json.dumps(d))
        with self.env(d):
            return request.build_request(self.cp, self.root)

    def edit(self, d=None, chain=None):
        with self.env(d or self.d, chain) as verify:
            return request.edit_source_input(d or self.d, self.cp, self.root), verify

    def test_request_orders_inputs_uses_separate_r6_compiler_and_reverifies(self):
        body, prompt, request_id, _ = self.build(self.d)
        self.assertEqual([(x['index'], x['use'], x['path']) for x in body['model_inputs']],
                         [(1, ID, 'pair.webp'), (2, ID, 'bottle.png'), (3, EDIT, 'scene.png'),
                          (4, 'creative_style_only', 'original.png'), (5, 'composition_guide_only', 'guide.png')])
        self.assertEqual((body['framing_repair_revision'], body['compiler_revision'], body['prompt_profile']),
                         (request.FRAMING_EDIT_REVISION, request.FRAMING_EDIT_COMPILER_V6, request.DIRECT_PROFILE_V6))
        self.assertEqual((body['edit_source']['identity_authority'], body['edit_source']['prior_request_id']),
                         (False, 'img-r2'))
        self.assertEqual(prompt, prompt_for(self.d))
        (self.root / 'prompt.txt').write_text(prompt)
        record = {**body, 'request_id': request_id, 'prompt_path': 'prompt.txt'}
        path = self.root / 'request.json'
        with self.env(self.d):
            path.write_text(json.dumps(record))
            self.assertEqual(request._strict_verify_request(path, self.root)[0]['request_id'], request_id)
            for changed in ({**record, 'compiler_revision': request.FRAMING_EDIT_COMPILER},
                            {k: v for k, v in record.items() if k != 'framing_repair_revision'}):
                path.write_text(json.dumps(changed))
                with self.assertRaisesRegex(ValueError, 'compiled by'):
                    request._strict_verify_request(path, self.root)

    def test_unmarked_r6_request_keeps_compiler_inputs_and_prompt(self):
        body, prompt, _, _ = self.build(self.prior)
        self.assertEqual([x['use'] for x in body['model_inputs']], [ID, ID, 'creative_style_only', 'composition_guide_only'])
        self.assertEqual(body['compiler_revision'], request.DIRECT_COMPILER_V6)
        self.assertFalse({'framing_repair_revision', 'edit_source'} & set(body))
        self.assertEqual(prompt, PLAIN_PROMPT)

    def test_prior_source_must_be_same_typed_stack_pair_and_proof_pins(self):
        result, verify = self.edit()
        self.assertEqual((result['use'], result['identity_authority']), (EDIT, False))
        self.assertEqual(verify.call_args.kwargs['expected_master_sha256'], self.d['edit_source']['sha256'])

        def beside(p, pk): del pk['arrangement']; pk['bottle_position'] = 'outside_beside'
        def pair(p, pk): pk['reference']['sha256'] = p['product_inputs'][0]['sha256'] = 'f' * 64
        def bottle(p, pk): p['product_inputs'][1]['sha256'] = 'f' * 64
        def proof(p, pk): pk['arrangement']['review']['sha256'] = 'f' * 64
        def r5(p, pk): p['prompt_profile'] = request.DIRECT_PROFILE_V5
        for change in (beside, pair, bottle, proof, r5):
            prior = copy.deepcopy(self.prior); change(prior, prior['packaging_evidence'])
            with self.subTest(change.__name__), self.assertRaisesRegex(ValueError, 'same typed sourced stack'):
                self.edit(chain={**self.chain, 'contract': prior})
        creative = {**self.d['edit_source'], 'path': 'original.png', 'sha256': self.h('original.png'),
                    'generation_binding': 'creative-binding.json',
                    'generation_binding_sha256': self.h('creative-binding.json')}
        with self.assertRaisesRegex(ValueError, 'fresh direct creative'):
            self.edit({**self.d, 'edit_source': creative})


if __name__ == '__main__':
    unittest.main()

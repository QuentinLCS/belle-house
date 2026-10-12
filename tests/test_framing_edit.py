"""Opt-in r5 studio_alt framing edit of a bound generated scene (source-scene-framing-edit-r1)."""
import contextlib, json, sys, tempfile, unittest
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import image_request as request
import studio_set
from tests import test_studio_set_ingredients as base

EDIT = request.FRAMING_EDIT_USE
META = {'revision': 'test-guide', 'protected_region_normalized': [.395, .22, .605, .78],
        'maximum_union_fraction': [.21, .56]}
INPUTS = [{'index': 1, 'use': 'identity_material_only'}, {'index': 2, 'use': EDIT},
          {'index': 3, 'use': 'creative_style_only'}, {'index': 4, 'use': 'composition_guide_only'}]
PLAIN = [INPUTS[0], {'index': 2, 'use': 'creative_style_only'}, {'index': 3, 'use': 'composition_guide_only'}]
MODE = {'framing_repair_revision': request.FRAMING_EDIT_REVISION, 'edit_source': {'use': EDIT}}
EDIT_LINE = ('- EDIT image 2: zoom real camera out until complete bottle/closed-box/contact fits guide. '
             'Not identity/set authority.')
SET_LINE = ('- Creative 3 studio set: keep its composition/backdrop/surfaces/layers/props/light; ignore its product '
            'size/placement. Replace all products/branding with one authentic bottle and closed box; ingredients '
            'become Peach, Jasmine, Sandalwood. Bottle outside beside its authentic fully closed assembled retail box.')


def studio_alt(notes=base.NOTES, **extra):
    return base.marked(base.contract(request.DIRECT_PROFILE_V5, 'studio_alt', **extra), notes=notes)


def prompt_for(d, inputs=INPUTS, name='Exact perfume'):
    return request.direct_prompt_v5(d, name, inputs, ('guide', 'hash', META))


class FramingEditTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory(); self.addCleanup(folder.cleanup)
        self.root = root = Path(folder.name); self.cp = root / 'contract.json'
        for name in ('scene.png', 'product.png', 'original.png', 'guide.png'):
            (root / name).write_bytes(name.encode())  # fake bytes: only hashes and bindings matter
        for name, master in (('binding.json', 'scene.png'), ('creative-binding.json', 'original.png')):
            (root / name).write_text(json.dumps({'master': {'path': master}}))
        h = lambda name: request.sha(root / name)
        self.d = {**studio_alt(), 'framing_repair_revision': request.FRAMING_EDIT_REVISION,
                  'edit_source': {'use': EDIT, 'identity_authority': False, 'path': 'scene.png',
                                  'sha256': h('scene.png'), 'generation_binding': 'binding.json',
                                  'generation_binding_sha256': h('binding.json')},
                  'revision': 'scene-contract-r5', 'feedback_revision': 'r109', 'generation_contract_revision': 'r109',
                  'product_inputs': [{'path': 'product.png', 'sha256': h('product.png'), 'model_input': True,
                                      'use': 'identity_material_only'}],
                  'research_references': [{'path': 'original.png', 'sha256': h('original.png'), 'model_input': True,
                                           'drive_file_id': 'fresh-original'}],
                  'drive_reference_review': {'selected_file_ids': ['fresh-original']}}
        self.chain = {'job': self.d['job'], 'role': 'studio_alt', 'request_id': 'img-prior',
                      'contract': {'product': self.d['product'], 'product_type': 'perfume'}}

    @contextlib.contextmanager
    def env(self, d, chain=None):
        descriptor = {'path': 'guide.png', 'sha256': request.sha(self.root / 'guide.png'),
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

    def test_prompt_edits_scene_keeps_exact_r109_set_and_guide_first(self):
        plain = prompt_for(studio_alt(), PLAIN).splitlines()
        self.assertEqual(plain[0], '- FRAMING FIRST: wide camera; entire item/contact 18.9% width; x39.5–60.5%, '
                                   'y22.0–78.0%; maximum 21.0% width/56.0% height. Move camera back.')
        lines = prompt_for({**studio_alt(), **MODE}).splitlines()
        self.assertEqual(lines[:2], ['- FRAMING FIRST: entire item/contact 18.9% width; x39.5–60.5%, y22.0–78.0%; '
                                     'maximum 21.0% width/56.0% height.', EDIT_LINE])
        self.assertIn(SET_LINE, lines)
        self.assertEqual(lines[2:], [x.replace('- Creative 2 ', '- Creative 3 ') for x in plain[1:]])
        self.assertEqual(len(' '.join(lines).split()), len(' '.join(plain).split()) + 11)
        self.assertNotIn('preserve arrangement', '\n'.join(lines))

    def test_realistic_vanilla_and_lovefest_fit_150_and_overflow_still_fails(self):
        # Today's marked r5 studio_alt prompts are 134 (Vanilla28) and 137 (Lovefest) words.
        cases = (('Kayali Vanilla | 28 Eau de Parfum 50 ml', ('Vanilla', 'Brown Sugar', 'Tonka Bean'), 134),
                 ('Kayali Lovefest Burning Cherry | 48 Eau de Parfum 50 ml', ('Cherry', 'Rose', 'Palo Santo'), 137))
        for name, names, current in cases:
            notes = [{'id': f'n{i}', 'name': n} for i, n in enumerate(names)]

            def build(k, mode, label=name):
                d = studio_alt(notes, source_constraints=[' '.join(['sourced'] * k)])
                return prompt_for({**d, **MODE} if mode else d, INPUTS if mode else PLAIN, label)
            k = 12
            k += current - len(build(k, False).split())  # ~20-word source constraints
            with self.subTest(name=name):
                self.assertEqual(len(build(k, False).split()), current)
                text = build(k, True)
                self.assertEqual(len(text.split()), current + 11)
                self.assertLessEqual(len(text.split()), 150)
                self.assertIn('ingredients become ' + ', '.join(names) + '.', text)
                self.assertIn('- Source limits: ' + ' '.join(['sourced'] * k) + '\n', text)
                self.assertIn('; keep product/packaging and natural ingredient colors.', text)
                with self.assertRaisesRegex(ValueError, 'exceeds150'):
                    build(k, True, name + ' Extra' * 8)

    def test_mode_admits_only_boxed_r109_r5_studio_alt_contracts(self):
        self.assertTrue(request.validate_framing_edit(self.d))
        self.assertFalse(request.validate_framing_edit(studio_alt()))
        cases = [({**self.d, 'framing_repair_revision': 'source-scene-framing-edit-r0'}, 'Unsupported framing_repair'),
                 ({**self.d, 'role': 'studio'}, 'boxed r109'), ({**self.d, 'role': 'studio_fifth'}, 'boxed r109'),
                 ({**self.d, 'product_type': 'handbag'}, 'boxed r109'),
                 ({**self.d, 'prompt_profile': request.DIRECT_PROFILE_V6}, 'boxed r109'),
                 ({**self.d, 'packaging_evidence': {'packaging_state': 'unavailable_box_free'}}, 'boxed r109'),
                 ({k: v for k, v in self.d.items() if k not in studio_set.FIELDS}, 'boxed r109'),
                 ({k: v for k, v in self.d.items() if k != 'edit_source'}, 'edit_source use'),
                 ({**self.d, 'edit_source': {**self.d['edit_source'], 'use': 'composition_outpaint_only'}}, 'edit_source use')]
        for d, message in cases:
            with self.subTest(message=message), self.assertRaisesRegex(ValueError, message):
                request.validate_framing_edit(d)
        with self.assertRaisesRegex(ValueError, 'boxed r109'):
            self.build({**self.d, 'role': 'studio'})  # compile fails before prepare creates a request folder
        self.assertFalse((self.root / 'requests').exists())

    def test_prompt_requires_marker_one_edit_and_canonical_order(self):
        with self.assertRaisesRegex(ValueError, 'requires framing_repair_revision'):
            prompt_for(studio_alt())
        swapped = [INPUTS[0], {'index': 2, 'use': 'creative_style_only'}, {'index': 3, 'use': EDIT}, INPUTS[3]]
        for inputs in (swapped, PLAIN):
            with self.assertRaisesRegex(ValueError, 'originals, one generated scene'):
                prompt_for({**studio_alt(), **MODE}, inputs)

    def test_bound_generated_scene_accepted_and_binding_guards_hold(self):
        e = self.d['edit_source']
        result, verify = self.edit()
        self.assertEqual(result, {'path': 'scene.png', 'sha256': e['sha256'], 'use': EDIT, 'identity_authority': False,
                                  'generation_binding': {'path': 'binding.json', 'sha256': e['generation_binding_sha256']},
                                  'prior_request_id': 'img-prior'})
        self.assertEqual(verify.call_args.kwargs['expected_master_sha256'], e['sha256'])
        for change, message in (({'job': '2026-10-13-evening'}, 'same job and role'), ({'role': 'studio'}, 'same job and role'),
                                ({'contract': {'product': 'Other House Rose Eau de Parfum 50 ml', 'product_type': 'perfume'}},
                                 'same exact product'),
                                ({'contract': {'product': self.d['product'], 'product_type': 'handbag'}}, 'category differs')):
            with self.subTest(change=change), self.assertRaisesRegex(ValueError, message):
                self.edit(chain={**self.chain, **change})
        h = lambda name: request.sha(self.root / name)
        for edit, message in (({**e, 'preserve': 'keep the existing arrangement exactly'}, 'fixed operation'),
                              ({**e, 'identity_authority': True}, 'identity_authority must be false'),
                              ({**e, 'generation_binding_sha256': '0' * 64}, 'binding changed'),
                              ({**e, 'path': 'product.png', 'sha256': h('product.png')}, 'prior binding master path'),
                              ({**e, 'path': 'original.png', 'sha256': h('original.png'), 'generation_binding': 'creative-binding.json',
                                'generation_binding_sha256': h('creative-binding.json')}, 'fresh direct creative')):
            with self.subTest(message=message), self.assertRaisesRegex(ValueError, message):
                self.edit({**self.d, 'edit_source': edit})
        token = request._EDIT_DEPTH.set(1)
        try:
            with self.assertRaisesRegex(ValueError, 'one outpaint only'):
                self.edit()
        finally:
            request._EDIT_DEPTH.reset(token)
        (self.root / 'scene.png').write_bytes(b'changed generated scene')
        with self.assertRaisesRegex(ValueError, 'master changed'):
            self.edit()

    def test_request_orders_inputs_records_marker_and_reverifies(self):
        body, prompt, request_id, _ = self.build(self.d)
        self.assertEqual([(x['index'], x['use'], x['path']) for x in body['model_inputs']],
                         [(1, 'identity_material_only', 'product.png'), (2, EDIT, 'scene.png'),
                          (3, 'creative_style_only', 'original.png'), (4, 'composition_guide_only', 'guide.png')])
        self.assertEqual((body['framing_repair_revision'], body['compiler_revision'], body['prompt_profile']),
                         (request.FRAMING_EDIT_REVISION, request.FRAMING_EDIT_COMPILER, request.DIRECT_PROFILE_V5))
        self.assertEqual(body['edit_source']['prior_request_id'], 'img-prior')
        self.assertEqual(prompt.splitlines()[1], EDIT_LINE)
        self.assertIn(SET_LINE, prompt)
        self.assertNotIn('EDIT SOURCE', prompt)
        (self.root / 'prompt.txt').write_text(prompt)
        record = {**body, 'request_id': request_id, 'prompt_path': 'prompt.txt'}
        path = self.root / 'request.json'
        path.write_text(json.dumps(record))
        with self.env(self.d):
            self.assertEqual(request._strict_verify_request(path, self.root)[0]['request_id'], request_id)
            path.write_text(json.dumps({k: v for k, v in record.items() if k != 'framing_repair_revision'}))
            with self.assertRaisesRegex(ValueError, 'compiled by'):
                request._strict_verify_request(path, self.root)

    def test_absent_mode_keeps_history_and_old_outpaint_stays_rejected_by_r109(self):
        plain = {k: v for k, v in self.d.items() if k not in ('framing_repair_revision', 'edit_source')}
        body, prompt, _, _ = self.build(plain)
        self.assertEqual([x['use'] for x in body['model_inputs']],
                         ['identity_material_only', 'creative_style_only', 'composition_guide_only'])
        self.assertEqual(body['compiler_revision'], request.DIRECT_COMPILER_V5)
        self.assertFalse({'framing_repair_revision', 'edit_source'} & set(body))
        self.assertEqual(prompt, prompt_for(plain, PLAIN, plain['product']))
        self.assertTrue(prompt.startswith('- FRAMING FIRST: wide camera;'))
        old = {**self.d['edit_source'], 'use': 'composition_outpaint_only',
               'preserve': 'the existing table, props and light', 'operation': 'widen continuous real scenery evenly'}
        result, _ = self.edit({**plain, 'edit_source': old})
        self.assertEqual(list(result), ['path', 'sha256', 'use', 'identity_authority', 'generation_binding',
                                        'prior_request_id', 'preserve', 'operation'])
        with self.assertRaisesRegex(ValueError, 'requires use composition_outpaint_only'):
            self.edit({**plain, 'edit_source': self.d['edit_source']})  # new use without the marker
        with self.assertRaisesRegex(ValueError, 'rejects composition_outpaint_only'):
            self.build({**plain, 'edit_source': old})


if __name__ == '__main__':
    unittest.main()

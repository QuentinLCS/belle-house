"""Sourced closed-box stack opt-in (sourced-closed-box-arrangement-r1), tested on this copy only.

Every repository module is imported from this tree's scripts/; modules absent from the copy are
explicit stubs (arrangement_isolation). Evidence files are synthetic canonical records written
to a temporary root; no live repository path is read.
"""
import copy
import hashlib
import json
import os
import sys
import tempfile
import types
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))
import arrangement_isolation as iso  # noqa: E402

iso.install()
import desktop_retained_final_replacements as retained  # noqa: E402
import fourth_closed_box_qa as closed_qa  # noqa: E402
import image_request  # noqa: E402
import packaging_arrangement as arrangement  # noqa: E402
import studio_set  # noqa: E402

JOB = '2026-10-18-morning'
PRODUCT = 'Jo Malone London Vanilla & Anise Cologne 100 ml'
REVIEWER = 'fresh independent visual-QA worker'
WHEN = '2026-10-09T09:00:56+00:00'
SEEN = ('Native original: the cream-label bottle stands upright on the fully closed horizontal ribbon box; '
        'lid and floor contacts and every box corner are visible.')
URL = 'https://example.test/jo-malone/vanilla-anise'
NOTES = [{'id': 'vanilla', 'name': 'Vanilla'}, {'id': 'star-anise', 'name': 'Star Anise'},
         {'id': 'orchid', 'name': 'Orchid'}]
POLICY = {'enforce': True, 'revision': 'fourth-closed-box-r1'}
STACK_FIELDS = ('arrangement_observed', 'bottle_upright_on_closed_lid', 'whole_closed_box_and_ribbon', 'box_grounded')
FRAMING = ({}, '', {'revision': 'full-product-framing-r5-target-footprint',
                    'target_footprint': {'width_fraction': 0.12, 'height_fraction': 0.24},
                    'target_footprint_normalized': [0.44, 0.38, 0.56, 0.62]})
INPUTS = [{'index': 1, 'use': 'identity_material_only'}, {'index': 2, 'use': 'identity_material_only'},
          {'index': 3, 'use': 'creative_style_only'}, {'index': 4, 'use': 'composition_guide_only'}]
BESIDE = ' Bottle beside fully closed matching retail box.'
STACK = (' Original 1 governs compact stack: bottle upright on fully closed horizontal matching box;'
         ' box grounded; whole box/ribbon/contacts visible.')
EXPECTED = (
    '- FRAMING FIRST: match final guide envelope 12.00% width/24.00% height, x44.00–56.00%, y38.00–62.00%.'
    ' Scene fills remaining frame.\n'
    '- Jo Malone London Vanilla & Anise Cologne 100 ml: originals 1,2 govern appearance/geometry only.'
    ' IGNORE their subject size/crop.\n'
    '- Creative 3 studio set: keep its composition/backdrop/surfaces/layers/props/light; ignore its product'
    ' size/placement. Replace all products/branding with one authentic bottle and closed box; ingredients'
    ' become Vanilla, Star Anise, Orchid.\n'
    '- Palette: charcoal, cream, amber for backdrop/surfaces/light; keep product/packaging and natural'
    ' ingredient colors.\n'
    '- Center product body and complete union. Preserve proportions, attached parts, required'
    ' packaging/support/contact.' + STACK + '\n'
    '- Photorealistic4:3; no padding/filler/added text/logos.\n'
    '- Source limits: Preserve exact printed labels, silver domed cap, black ribbon and closure.\n'
    '- Final guide controls footprint size/position only, never item shape. Never render markings.\n')


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


class StackFixture(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()
        self.pair = iso.png(self.root / 'refs/pair.png', 64, 48)
        self.bottle = iso.png(self.root / 'refs/bottle.png', 32, 48)
        self.cp = self.root / 'contract/contract.json'
        self.cp.parent.mkdir()
        self.assessment = {
            'revision': 'scent-assessment-r2', 'selected_source_id': 'official',
            'sources': [{'id': 'official', 'url': URL}],
            'product': {'product_name': 'Jo Malone London Vanilla & Anise Cologne', 'concentration': 'Cologne',
                        'size': '100ml'},
            'notes': [dict(n, source_id='official', source_url=URL) for n in NOTES]}
        self.write(f'data/state/reviews/{JOB}.json', {
            'product_type': 'perfume', 'product_name': 'Jo Malone London Vanilla & Anise Cologne',
            'scent_assessment': self.assessment})
        self.build()

    def write(self, rel, data):
        path = self.root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(data))
        return path

    def pin(self, path):
        return {'path': str(Path(path).relative_to(self.root)), 'sha256': sha(path)}

    def build(self, origin=None, group=None, proof=None, facts=None):
        """Canonical origin -> complete group -> arrangement proof -> closed envelope -> contract."""
        source = {'path': 'refs/pair.png', 'sha256': sha(self.pair)}
        origin_path = self.write('qa/origin.json', {
            'revision': 'independent-packaging-original-review-r1', 'job': JOB,
            'outcome': 'pass_supported_exact100ml_closed_giftbox_pair', 'reviewer': REVIEWER, 'reviewed_at': WHEN,
            'media': [dict(source, native_inspected=True, use='complete_group_direct_original')], **(origin or {})})
        group_path = self.write('qa/group.json', {
            'revision': 'authentic-complete-group-review-r1', 'outcome': 'pass', 'native_inspected': True,
            'source_path': source['path'], 'source_sha256': source['sha256'],
            'included_parts': ['bottle', 'closed_matching_box', 'contact'], 'whole_group_visible': True,
            'original_margin_visible': True, 'crop_box_pixels': [0, 0, 64, 48],
            'packaging_review': self.pin(origin_path), **(group or {})})
        self.proof_path = self.write('qa/arrangement.json', {
            'revision': 'authentic-closed-box-arrangement-review-r1', 'job': JOB, 'outcome': 'pass',
            'arrangement_kind': 'bottle_on_closed_horizontal_box', 'native_inspected': True,
            'bottle_upright_on_closed_lid': True, 'whole_closed_box_and_ribbon': True, 'box_grounded': True,
            'original_margin_visible': True, 'reviewer': REVIEWER, 'reviewed_at': WHEN, 'observation': SEEN,
            'source_path': source['path'], 'source_sha256': source['sha256'], 'crop_box_pixels': [0, 0, 64, 48],
            'origin_review': self.pin(origin_path), 'complete_group_review': self.pin(group_path), **(proof or {})})
        authority = {'source_url': 'https://example.test/gallery/pair-2.webp', 'creator': 'synthetic seller gallery',
                     'permitted_use': 'Internal authentic identity reference only', 'product': PRODUCT,
                     'size': '100 ml', 'concentration': 'Cologne', 'edition': 'Cream-label silver-cap presentation'}
        self.facts = {'independent_review': True, 'reviewer': REVIEWER, 'checked_at': WHEN, 'observation': SEEN,
                      'outcome': 'pass', 'packaging_state': 'closed_assembled', 'actual_reference_inspected': True,
                      'closure_inferred_from_split': False, 'set_product': PRODUCT, **authority,
                      'reference': dict(source), **(facts or {})}
        closed_path = self.write('qa/closed.json', {
            'revision': 'fourth-closed-box-r1', 'job': JOB, 'outcome': 'pass', 'independent_review': True,
            'reviewer': REVIEWER, 'checked_at': WHEN, 'observation': SEEN, 'closed_reference_reviews': [self.facts]})
        self.d = {
            'revision': 'scene-contract-r5', 'job': JOB, 'role': 'studio_alt', 'posting_date': '2026-10-18',
            'product': PRODUCT, 'product_type': 'perfume', 'palette': ['charcoal', 'cream', 'amber'],
            'prompt_profile': 'framing-direct-reference-r6-target-footprint',
            'framing_guidance': {'revision': 'full-product-framing-r5-target-footprint'},
            'framing_target': {'width_fraction': 0.12, 'height_fraction': 0.24},
            'inspiration_usage_policy': 'product-reference-uniqueness-r1', **iso.FIVE,
            'studio_set_revision': 'studio-set-ingredients-r1',
            'studio_ingredients': {'assessment_revision': 'scent-assessment-r2',
                                   'assessment_sha256': studio_set.digest(self.assessment), 'notes': NOTES},
            'source_constraints': ['Preserve exact printed labels, silver domed cap, black ribbon and closure.'],
            'packaging_visible': True,
            'product_inputs': [
                {'path': '../refs/pair.png', 'sha256': source['sha256'], 'model_input': True,
                 'use': 'identity_material_only'},
                {'path': '../refs/bottle.png', 'sha256': sha(self.bottle), 'model_input': True,
                 'use': 'identity_material_only'}],
            'packaging_evidence': {
                'packaging_state': 'closed_assembled', 'bottle_position': 'outside_on_closed_box',
                'required_packages': 1, 'required': True, 'reference': dict(source, **authority),
                'closed_reference_review': self.pin(closed_path),
                'arrangement': {'revision': 'sourced-closed-box-arrangement-r1',
                                'kind': 'bottle_on_closed_horizontal_box', 'review': self.pin(self.proof_path)}}}

    def legacy(self):
        d = copy.deepcopy(self.d)
        d['packaging_evidence'].pop('arrangement')
        d['packaging_evidence']['bottle_position'] = 'outside_beside'
        return d

    def prepare(self, d=None, policy=POLICY):
        return closed_qa.validate_preparation(self.root, self.cp, self.d if d is None else d, policy)


class ContractGate(StackFixture):
    def test_repository_modules_come_from_this_copy_only(self):
        for module in (arrangement, closed_qa, image_request, retained, studio_set):
            self.assertEqual(Path(module.__file__).resolve(), (iso.SCRIPTS / f'{module.__name__}.py').resolve())
        for name in iso.STUBS:
            self.assertIs(sys.modules[name].__stub__, True, name)

    def test_valid_stack_passes_existing_and_new_gates(self):
        self.prepare()
        self.assertEqual(arrangement.validate(self.root, self.cp, self.d, POLICY)['source_sha256'], sha(self.pair))
        image_request.validate_new_direct_profile(self.d)
        studio_set.require_new(self.d, self.root)  # r109 sourced-note check still governs the props

    def test_invalid_marker_role_profile_or_position_fails(self):
        def drop(*keys):
            return lambda d, p: [d.pop(k) for k in keys]
        mutations = {
            'null marker': lambda d, p: p.update(arrangement=None),
            'other kind': lambda d, p: p['arrangement'].update(kind='bottle_beside_closed_box'),
            'other revision': lambda d, p: p['arrangement'].update(revision='sourced-closed-box-arrangement-r2'),
            'extra marker key': lambda d, p: p['arrangement'].update(note='trust me'),
            'untyped review': lambda d, p: p['arrangement'].update(review='qa/arrangement.json'),
            'hero role': lambda d, p: d.update(role='hero'),
            'fifth role': lambda d, p: d.update(role='studio_fifth'),
            'handbag': lambda d, p: d.update(product_type='handbag'),
            'implicit category': drop('product_type'),
            'r5 profile': lambda d, p: d.update(prompt_profile='framing-direct-reference-r5-role-palette'),
            'r8 profile': lambda d, p: d.update(prompt_profile='framing-direct-reference-r8-authentic-complete-group'),
            'untyped guide': lambda d, p: d.update(framing_guidance=None),
            'r104 scene narrowing': lambda d, p: d.update(scene_reference_revision='physical-support-pose-viewpoint-r2-scale'),
            'no r109 marker': drop('studio_set_revision', 'studio_ingredients'),
            'other r109 marker': lambda d, p: d.update(studio_set_revision='studio-set-ingredients-r2'),
            'before October 12': lambda d, p: d.update(posting_date='2026-10-11'),
            'untyped date': lambda d, p: d.update(posting_date=20261018),
            'not five-photo': drop('photo_workflow_revision'),
            'r4 contract': lambda d, p: d.update(revision='scene-contract-r4'),
            'packaging hidden': lambda d, p: d.update(packaging_visible=False),
            'packaging optional': lambda d, p: p.pop('required'),
            'box-free fallback': lambda d, p: p.update(packaging_state='unavailable_box_free'),
            'boolean package count': lambda d, p: p.update(required_packages=True),
            'two packages': lambda d, p: p.update(required_packages=2),
            'beside with marker': lambda d, p: p.update(bottle_position='outside_beside'),
            'second package': lambda d, p: p.update(additional_reference=dict(p['reference'])),
            'on-box without marker': lambda d, p: p.pop('arrangement'),
            'bottle before pair': lambda d, p: d['product_inputs'].reverse(),
            'third identity input': lambda d, p: d['product_inputs'].append(dict(d['product_inputs'][1], sha256='a' * 64)),
            'creative as second input': lambda d, p: d['product_inputs'][1].update(use='creative_style_only'),
            'untyped input': lambda d, p: d['product_inputs'].append('../refs/pair.png'),
        }
        for label, mutate in mutations.items():
            with self.subTest(label):
                d = copy.deepcopy(self.d)
                mutate(d, d['packaging_evidence'])
                with self.assertRaises(ValueError):
                    image_request.validate_new_direct_profile(d)
                with self.assertRaises(ValueError):
                    self.prepare(d)


class SourcedProof(StackFixture):
    def test_untrusted_or_malformed_proof_fails(self):
        bottle = {'path': 'refs/bottle.png', 'sha256': sha(self.bottle)}
        cases = {
            'failed outcome': dict(proof={'outcome': 'fail'}),
            'other job': dict(proof={'job': '2026-10-17-morning'}),
            'other kind': dict(proof={'arrangement_kind': 'bottle_beside_closed_box'}),
            'not native': dict(proof={'native_inspected': False}),
            'not upright': dict(proof={'bottle_upright_on_closed_lid': False}),
            'ribbon truthy only': dict(proof={'whole_closed_box_and_ribbon': 'yes'}),
            'box not grounded': dict(proof={'box_grounded': None}),
            'naive time': dict(proof={'reviewed_at': '2026-10-09T09:00:56'}),
            'untyped time': dict(proof={'reviewed_at': 20261009}),
            'blank reviewer': dict(proof={'reviewer': ' '}),
            'thin observation': dict(proof={'observation': 'Looks right.'}),
            'cropped original': dict(proof={'crop_box_pixels': [0, 0, 64, 47]}),
            'bottle as source': dict(proof={'source_path': bottle['path'], 'source_sha256': bottle['sha256']}),
            'source escapes root': dict(proof={'source_path': '../refs/pair.png'}),
            'unpinned origin': dict(proof={'origin_review': {'path': 'qa/origin.json', 'sha256': '0' * 64}}),
            'untyped origin pin': dict(proof={'origin_review': 'qa/origin.json'}),
            'group without contact': dict(group={'included_parts': ['bottle', 'closed_matching_box']}),
            'group cropped': dict(group={'crop_box_pixels': [8, 0, 64, 48]}),
            'origin by another reviewer': dict(origin={'reviewer': 'creator worker'}),
            'origin outcome generic': dict(origin={'outcome': 'pass'}),
            'origin media untyped': dict(origin={'media': 'refs/pair.png'}),
            'closed review pins bottle': dict(facts={'reference': bottle}),
        }
        for label, changes in cases.items():
            with self.subTest(label):
                self.build(**changes)
                with self.assertRaises(ValueError):
                    self.prepare()

    def test_policy_must_be_the_enforced_closed_box_policy(self):
        for policy in (None, {}, {'enforce': False, 'revision': 'fourth-closed-box-r1'},
                       {'enforce': True, 'revision': 'fourth-closed-box-r2'}):
            with self.subTest(policy=policy), self.assertRaises(ValueError):
                self.prepare(policy=policy)

    def test_changed_malformed_external_or_symlinked_proof_fails(self):
        review = self.d['packaging_evidence']['arrangement']
        self.proof_path.write_text(self.proof_path.read_text() + ' ')
        with self.assertRaises(ValueError):
            self.prepare()
        self.proof_path.write_text('[]')
        review['review'] = self.pin(self.proof_path)
        with self.assertRaises(ValueError):
            self.prepare()
        self.build()
        review = self.d['packaging_evidence']['arrangement']
        outside = tempfile.TemporaryDirectory()
        self.addCleanup(outside.cleanup)
        copied = Path(outside.name).resolve() / 'arrangement.json'
        copied.write_bytes(self.proof_path.read_bytes())
        review['review'] = {'path': str(copied), 'sha256': sha(copied)}
        with self.assertRaises(ValueError):
            self.prepare()
        link = self.root / 'qa/linked.json'
        os.symlink(self.proof_path, link)
        review['review'] = {'path': 'qa/linked.json', 'sha256': sha(self.proof_path)}
        with self.assertRaises(ValueError):
            self.prepare()


class StackPrompt(StackFixture):
    def compile(self, d=None, name=None, inputs=INPUTS):
        d = self.d if d is None else d
        return image_request.direct_prompt_v6(d, name or d['product'], inputs, FRAMING)

    def test_opted_in_r109_prompt_changes_only_the_pose_sentence(self):
        text = self.compile()
        self.assertEqual(text, EXPECTED)
        self.assertNotIn('beside', text.casefold())
        self.assertNotIn('outside', text.casefold())
        self.assertLessEqual(len(text.split()), 150)
        self.assertEqual(self.compile(self.legacy()).replace(BESIDE, STACK), EXPECTED)

    def test_over_budget_fails_rather_than_truncating(self):
        with self.assertRaisesRegex(ValueError, 'exceeds150words'):
            self.compile(name=' '.join(['Eau'] * 40))

    def test_inputs_must_be_pair_bottle_creative_then_guide(self):
        pair, bottle, creative, guide = INPUTS
        cases = {
            'no guide': [pair, bottle, creative],
            'creative before bottle': [pair, dict(creative, index=2), dict(bottle, index=3), guide],
            'two creatives': [pair, bottle, creative, dict(creative, index=4), dict(guide, index=5)],
            'single identity': [pair, dict(creative, index=2), dict(guide, index=3)],
            'guide before creative': [pair, bottle, dict(guide, index=3), dict(creative, index=4)],
        }
        for label, inputs in cases.items():
            with self.subTest(label), self.assertRaises(ValueError):
                self.compile(inputs=inputs)

    def test_marker_requires_r109_set_and_rejects_contradicting_limits(self):
        unmarked = copy.deepcopy(self.d)
        del unmarked['studio_set_revision'], unmarked['studio_ingredients']
        contradicting = copy.deepcopy(self.d)
        contradicting['source_constraints'] = ['Keep the bottle beside its closed box.']
        for d in (unmarked, contradicting):
            with self.subTest(constraints=d['source_constraints']), self.assertRaises(ValueError):
                self.compile(d)


class NativeStackQA(StackFixture):
    def evaluate(self, contract, drop=(), **changes):
        binding = self.write('outputs/binding.json', {'request_id': 'img-unit-studio_alt'})
        master = 'c' * 64
        product = {'independent_review': True, 'reviewer': REVIEWER, 'checked_at': WHEN, 'observation': SEEN,
                   'reference_sha256': sha(self.pair), 'product': PRODUCT, 'bottle_outside_package': True,
                   'packaging_fully_closed': True, 'recognizable_matching_package': True}
        report = {'revision': 'fourth-closed-box-r1', 'job': JOB, 'context': 'ctx', 'master_sha256': master,
                  'generation_binding_sha256': sha(binding), 'independent_review': True, 'reviewer': REVIEWER,
                  'checked_at': WHEN, 'observation': SEEN, 'outcome': 'pass', 'native_inspected': True,
                  'mobile_inspected': True, 'bottle_outside_package': True, 'packaging_fully_closed': True,
                  'recognizable_matching_package': True, 'closed_reference_reviews': [self.facts],
                  'products': [product],
                  'native_observation': 'Native master: bottle upright on the closed ribbon box lid; box rests on the plinth.',
                  'mobile_observation': 'Mobile view: whole box, ribbon and both contacts stay visible and grounded.',
                  'arrangement_observed': 'bottle_on_closed_horizontal_box', 'bottle_upright_on_closed_lid': True,
                  'whole_closed_box_and_ribbon': True, 'box_grounded': True, **changes}
        for key in drop:
            report.pop(key)
        proof = self.pin(self.write('qa/native.json', report))
        asset = {'master_sha256': master, 'file': {'sha256': 'd' * 64}, 'role': 'studio_alt',
                 'generation_binding': 'outputs/binding.json'}
        chain = {'job': JOB, 'role': 'studio_alt', 'contract': contract, 'contract_path': 'contract/contract.json'}
        with mock.patch.object(image_request, 'verify_chain', return_value=chain):
            return closed_qa.evaluate(self.root, {'id': JOB}, asset, 'ctx', POLICY, master, proof)

    def test_opted_in_native_qa_requires_every_stack_attestation(self):
        gate = self.evaluate(self.d)
        self.assertEqual((gate['ok'], gate['issues']), (True, []))
        for field in STACK_FIELDS:
            with self.subTest(missing=field):
                gate = self.evaluate(self.d, drop=(field,))
                self.assertFalse(gate['ok'])
                self.assertIn('on-box arrangement not confirmed', ' '.join(gate['issues']))
        self.assertFalse(self.evaluate(self.d, arrangement_observed='bottle_beside_closed_box')['ok'])
        self.assertFalse(self.evaluate(self.d, box_grounded='true')['ok'])

    def test_legacy_beside_box_native_qa_is_unchanged(self):
        gate = self.evaluate(self.legacy(), drop=STACK_FIELDS)
        self.assertTrue(gate['ok'], gate['issues'])


class StackPreflight(StackFixture):
    def preflight(self):
        request = {'request_id': 'img-unit-studio_alt', 'job': JOB, 'model_inputs': [],
                   'contract': {'path': 'contract/contract.json'}}
        with mock.patch.object(image_request, 'verify_request', return_value=(request, self.d)):
            return image_request.preflight(self.root / 'contract/requests/unit/request.json', self.root)

    def test_preflight_repins_stack_proof_and_requires_policy(self):
        self.write('config/workflow.json', {'fourth_closed_box_policy': POLICY})
        self.assertEqual(self.preflight()['status'], 'ready')
        self.proof_path.write_text(self.proof_path.read_text() + ' ')
        with self.assertRaises(ValueError):
            self.preflight()
        self.build()
        self.write('config/workflow.json', {})
        with self.assertRaises(ValueError):
            self.preflight()


class RetainedReplacementBranches(StackFixture):
    BINDING = {'job': 'bound-row', 'source_row': 91}

    def ordinary(self, **packaging):
        return {'job': '2026-10-11-evening', 'product_type': 'perfume', 'packaging_visible': True,
                'packaging_evidence': {'packaging_state': 'closed_assembled', 'bottle_position': 'outside_beside',
                                       'required_packages': 1, **packaging}}

    def new_assets(self, branch, contract):
        """Real retained new_assets; the identity-bridge stub stops it just after the closed-box gates."""
        asset = {'asset_id': 'a4', 'file': {'sha256': 'f' * 64}, 'slot': '04-square', 'role': 'studio_alt',
                 'generation_binding': 'outputs/binding.json', 'master_sha256': 'e' * 64}
        group = {'repair_branch': branch, 'selected_product_type': 'perfume', 'baseline': [{'slot': '04-square'}],
                 'replacements': [{'asset_id': 'a4', 'sha256': 'f' * 64, 'slot': '04-square'}],
                 'source_binding': self.BINDING, 'identity_bridge': {}}
        chain = {'job': contract['job'], 'role': 'studio_alt', 'contract_path': 'contract/contract.json',
                 'contract': dict(contract, source_schedule_binding=self.BINDING)}
        store = types.SimpleNamespace(root=self.root, inputs=lambda: (None, {'fourth_closed_box_policy': POLICY}))
        with mock.patch.object(image_request, 'verify_chain', return_value=chain), \
                mock.patch.object(closed_qa, 'validate_preparation') as prepared, \
                mock.patch.object(retained, 'pinned', side_effect=iso.Reached):
            try:
                retained.new_assets(store, group, {'id': contract['job'], 'assets': [asset], 'review_context': 'ctx'})
            finally:
                self.prepared = prepared.call_count

    def test_ordinary_legacy_branch_runs_without_unbound_import(self):
        with self.assertRaises(iso.Reached):
            self.new_assets(retained.PERFUME_ORDINARY_REVISION, self.ordinary())
        self.assertEqual(self.prepared, 1)

    def test_selected_fourth_accepts_legacy_beside_and_typed_stack(self):
        for contract in (self.ordinary(), self.d):
            with self.subTest(job=contract['job']):
                with self.assertRaises(iso.Reached):
                    self.new_assets(retained.SELECTED_REVISION, contract)
                self.assertEqual(self.prepared, 1)

    def test_ordinary_branch_rejects_other_or_untyped_positions(self):
        for position in ('inside_open_tray', 'outside_on_closed_box'):
            with self.subTest(position):
                with self.assertRaises(ValueError):
                    self.new_assets(retained.PERFUME_ORDINARY_REVISION, self.ordinary(bottle_position=position))
                self.assertEqual(self.prepared, 0)


if __name__ == '__main__':
    unittest.main()

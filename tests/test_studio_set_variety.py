"""AGENTS r116: opt-in studio-set-variety-r2 gives sourced ingredients to one or two studios per set."""
import json, sys, tempfile, unittest
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import image_request as request
import packaging_arrangement
import primary_object_generation as gen
import studio_set
from tests.scope_evidence import current_queue
from tests.test_studio_set_ingredients import NAME, NOTES, PROFILES, assessment, contract, spec

JOB = '2026-10-12-evening'
INPUTS = [{'index': 1, 'use': 'identity_material_only'}, {'index': 2, 'use': 'creative_style_only'},
          {'index': 3, 'use': 'composition_guide_only'}]
FRAMING = ({}, '', {'revision': gen.GUIDE_REVISION})
NAMES = 'Peach, Jasmine, Sandalwood'


def r2(role='studio', roles=('studio', 'studio_alt'), kind=None, **extra):
    d = contract(request.DIRECT_PROFILE_V5, role, framing_policy_revision=gen.REVISION, revision='scene-contract-r5', **extra)
    kind = kind or ('ingredients' if role in roles else 'creative')
    d.update(studio_set_revision=studio_set.VARIETY, studio_set_kind=kind, studio_ingredient_roles=list(roles))
    if kind == 'ingredients':
        d['studio_ingredients'] = spec()
    return d


def r1(role='studio'):
    return {**contract(request.DIRECT_PROFILE_V5, role, framing_policy_revision=gen.REVISION),
            'studio_set_revision': studio_set.REVISION, 'studio_ingredients': spec()}


def write_review(root):
    path = Path(root) / 'data/state/reviews' / (JOB + '.json')
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps({'product_type': 'perfume', 'product_name': NAME, 'scent_assessment': assessment()}))


class StudioSetVarietyTests(unittest.TestCase):
    def setUp(self):
        current_queue(self, JOB)  # AGENTS r110: explicit current row for gated paths

    def test_allocation_needs_one_or_two_distinct_canonical_studio_roles(self):
        bad = [[], ['studio', 'extra', 'studio_alt'], ['studio', 'studio'], ['hero'], ['studio', 'detail'],
               ['studio_alt', 'studio'], 'studio', [None], None]
        for roles in bad:
            with self.subTest(roles=roles), self.assertRaisesRegex(ValueError, 'studio_ingredient_roles requires'):
                studio_set.validate({**r2('extra'), 'studio_ingredient_roles': roles})
        for roles in (('studio',), ('studio', 'studio_fifth'), ('extra', 'studio_alt')):
            with self.subTest(roles=roles):
                self.assertEqual(studio_set.validate(r2('studio_alt', roles)), NAMES if 'studio_alt' in roles else '')

    def test_kind_must_match_allocation_and_creative_forbids_ingredients(self):
        cases = [(r2('studio', kind='creative'), 'must match'), (r2('extra', kind='ingredients'), 'must match'),
                 ({**r2('extra'), 'studio_set_kind': 'notes'}, 'ingredients or creative'),
                 ({k: v for k, v in r2('extra').items() if k != 'studio_set_kind'}, 'ingredients or creative'),
                 ({**r2('extra'), 'studio_ingredients': spec()}, 'forbids studio_ingredients')]
        for d, message in cases:
            with self.subTest(message=message, role=d['role']), self.assertRaisesRegex(ValueError, message):
                studio_set.validate(d)
        self.assertEqual(studio_set.validate(r2('extra')), '')  # marked creative is never the absent marker (None)
        self.assertEqual(studio_set.validate(r2('studio')), NAMES)

    def test_scope_primary_framing_and_r1_field_separation(self):
        for value in (None, {**spec(), 'notes': []}):
            with self.subTest(value=value), self.assertRaisesRegex(ValueError, 'studio_ingredients'):
                studio_set.validate({**r2('studio'), 'studio_ingredients': value})
        cases = [({**r2('studio'), 'framing_policy_revision': None}, 'primary-object framing'),
                 ({**r2('extra'), 'scene_exclusions': ['lunar_scenery']}, 'primary-object framing'),
                 ({**r1(), 'studio_set_kind': 'ingredients'}, 'require studio-set-variety-r2'),
                 ({**r1(), 'studio_ingredient_roles': ['studio']}, 'require studio-set-variety-r2'),
                 ({**r2('extra'), 'role': 'hero'}, 'perfume studio roles only'),
                 ({**r2('extra'), 'product_type': 'handbag'}, 'perfume studio roles only'),
                 ({**r2('extra'), 'studio_set_revision': 'studio-set-variety-r3'}, 'Unsupported')]
        for d, message in cases:
            with self.subTest(message=message), self.assertRaisesRegex(ValueError, message):
                studio_set.validate(d)
        self.assertEqual(studio_set.validate(r1()), NAMES)

    def test_sources_and_cross_contract_allocation(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td); folder = root / 'art-direction' / JOB; folder.mkdir(parents=True)
            cp = folder / 'studio_alt-contract.json'
            with self.assertRaisesRegex(ValueError, 'contract path'):
                studio_set.require_new(r2('extra'), root)
            studio_set.require_new(r2('extra'), root, cp)  # creative cites no scent assessment
            with self.assertRaisesRegex(ValueError, 'require the job review'):
                studio_set.require_new(r2('studio'), root, cp)
            write_review(root)
            studio_set.require_new(r2('studio'), root, cp)
            rose = {**r2('studio'), 'studio_ingredients': spec(notes=[{'id': 'n-rose', 'name': 'Rose'}])}
            with self.assertRaisesRegex(ValueError, 'not a verified note'):
                studio_set.require_new(rose, root, cp)
            with self.assertRaisesRegex(ValueError, 'differs from the contract product'):
                studio_set.require_new(r2('studio', product=NAME + ' Eau de Parfum 100 ml'), root, cp)
            sibling = folder / 'extra-contract.json'
            sibling.write_text(json.dumps(r2('extra', ('studio',))))
            with self.assertRaisesRegex(ValueError, 'studio_ingredient_roles differs'):
                studio_set.require_new(r2('studio_alt'), root, cp)
            studio_set.require_new(r2('studio_alt', ('studio',)), root, cp)
            sibling.write_text(json.dumps({**r2('extra'), 'job': '2026-10-13-midday'}))
            studio_set.require_new(r2('studio_alt'), root, cp)  # another product's set is independent
            record = root / 'elsewhere/requests/img-x/request.json'; record.parent.mkdir(parents=True)
            record.write_text(json.dumps({'job': JOB, 'studio_set_revision': studio_set.VARIETY,
                                          'studio_ingredient_roles': ['extra']}))
            with self.assertRaisesRegex(ValueError, 'studio_ingredient_roles differs'):
                studio_set.require_new(r2('studio_alt'), root, cp)
            record.write_text(json.dumps({'job': JOB, 'studio_set_revision': studio_set.REVISION}))
            studio_set.require_new(r2('studio_alt'), root, cp)  # r1 history carries no r2 allocation

    def test_unbound_preflight_checks_allocation_against_the_request_contract_folder(self):
        from inspiration_selection import PRODUCT_POLICY
        d = r2('extra', inspiration_usage_policy=PRODUCT_POLICY)
        r = {'request_id': 'img-r2', 'job': JOB, 'model_inputs': [], 'contract': {'path': 'job/contract.json'}}
        with tempfile.TemporaryDirectory() as td, patch('photo_set.require_next_run_contract'), \
                patch('generation_framing.validate'), patch('drive_reference_review.validate'), \
                patch('first_try_generation.require_new'), patch.object(request, 'validate_new_direct_profile'), \
                patch('source_identity_completion.require_fresh'), \
                patch.object(request, 'verify_request', return_value=(r, d)):  # source binding has its own tests
            root = Path(td); folder = root / 'job/requests/img-r2'; folder.mkdir(parents=True)
            path = folder / 'request.json'; path.write_text('{}')
            sibling = root / 'job/studio-contract.json'
            sibling.write_text(json.dumps(r2('studio', ('studio',))))
            with self.assertRaisesRegex(ValueError, 'studio_ingredient_roles differs'):
                request.preflight(path, root)
            sibling.unlink()
            self.assertEqual(request.preflight(path, root)['status'], 'ready')

    def test_request_body_carries_allocation_and_r1_body_gains_nothing(self):
        base = dict(revision='scene-contract-r5', feedback_revision='r116', generation_contract_revision='r116',
                    product_inputs=[{'path': 'product.png', 'sha256': 'b' * 64, 'model_input': True,
                                     'use': 'identity_material_only'}],
                    research_references=[{'path': 'original.png', 'sha256': 'a' * 64, 'model_input': True,
                                          'drive_file_id': 'orig'}],
                    drive_reference_review={'selected_file_ids': ['orig']})
        built = {}
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            for key, value in (('r1', {**r1('extra'), **base}), ('creative', {**r2('extra'), **base}),
                               ('ingredients', {**r2('studio'), **base}),
                               ('clusters', {**r2('studio'), **base, 'studio_ingredient_style': studio_set.STYLE})):
                cp = root / (key + '.json'); cp.write_text(json.dumps(value))
                with patch.object(request.direction, 'validate_scene_contract_r3', return_value=value), \
                        patch.object(request, 'compile_prompt', return_value='staging'), \
                        patch('drive_reference_review.validate', return_value=[]), \
                        patch('generation_framing.validate', return_value=None), \
                        patch('primary_object_generation.prompt', return_value='compiled'), \
                        patch('primary_object_generation.validate_contract'):
                    built[key] = request.build_request(cp, root)[0]
        self.assertEqual((built['creative']['studio_set_kind'], built['creative']['studio_ingredient_roles']),
                         ('creative', ['studio', 'studio_alt']))
        self.assertNotIn('studio_ingredients', built['creative'])
        self.assertEqual((built['ingredients']['studio_set_kind'], built['ingredients']['studio_ingredients']),
                         ('ingredients', spec()))
        self.assertEqual(built['r1']['studio_set_revision'], studio_set.REVISION)
        self.assertFalse({'studio_set_kind', 'studio_ingredient_roles'} & set(built['r1']))
        self.assertEqual(built['clusters']['studio_ingredient_style'], studio_set.STYLE)
        self.assertNotIn('studio_ingredient_style', set(built['r1']) | set(built['ingredients']))

    def test_primary_prompts_creative_has_no_ingredient_mandate_and_ingredients_keep_r1_bytes(self):
        old = gen.prompt(r1('extra'), 'Exact perfume', INPUTS, FRAMING)
        self.assertIn('replace depicted products/branding. No packaging. Ingredient props: ' + NAMES + '.\n', old)
        self.assertEqual(gen.prompt(r2('extra', ('extra',)), 'Exact perfume', INPUTS, FRAMING), old)
        creative = gen.prompt(r2('extra'), 'Exact perfume', INPUTS, FRAMING)
        self.assertIn('replace depicted products/branding. No packaging.' + studio_set.CREATIVE + '\n', creative)
        self.assertNotIn('Ingredient', creative)
        self.assertFalse([n for n in NOTES if n['name'] in creative])
        self.assertEqual(creative.replace(studio_set.CREATIVE, ''), old.replace(' Ingredient props: ' + NAMES + '.', ''))
        self.assertLessEqual(len(creative.split()), 150)
        meta = PROFILES[request.DIRECT_PROFILE_V5][1]
        with self.assertRaisesRegex(ValueError, 'compiles only through primary-object generation'):
            request.direct_prompt_v5(r2('extra'), 'Exact perfume', INPUTS[:2], ('guide', 'hash', meta))

    def test_cluster_style_is_opt_in_for_ingredient_studios_only(self):
        unmarked = gen.prompt(r2('studio'), 'Exact perfume', INPUTS, FRAMING)
        self.assertEqual(unmarked, gen.prompt(r1('studio'), 'Exact perfume', INPUTS, FRAMING))  # absent marker keeps r1 bytes
        marked = gen.prompt({**r2('studio'), 'studio_ingredient_style': studio_set.STYLE}, 'Exact perfume', INPUTS, FRAMING)
        clause = studio_set.CLUSTERS.format(NAMES)
        self.assertIn('No packaging.' + clause + '\n', marked)
        self.assertEqual(marked.replace(clause, ' Ingredient props: ' + NAMES + '.'), unmarked)
        self.assertLessEqual(len(marked.split()), 150)
        for d in ({**r2('extra'), 'studio_ingredient_style': studio_set.STYLE},
                  {**r1(), 'studio_ingredient_style': studio_set.STYLE},
                  {**r2('studio'), 'studio_ingredient_style': 'studio-ingredient-clusters-r2'}):
            with self.subTest(kind=d.get('studio_set_kind'), style=d['studio_ingredient_style']), \
                    self.assertRaisesRegex(ValueError, 'studio_ingredient_style requires'):
                studio_set.validate(d)

    def test_sourced_arrangement_recognizes_r2_explicitly(self):
        arrangement = {'revision': packaging_arrangement.REVISION, 'kind': packaging_arrangement.KIND, 'review': {}}
        d = {**r2('studio_alt'), 'packaging_evidence': {'arrangement': arrangement}}
        with self.assertRaisesRegex(ValueError, 'does not support studio-set-variety-r2'):
            packaging_arrangement.check(d)


    def test_r2_rejects_detail_and_non_r5_contracts(self):
        with self.assertRaisesRegex(ValueError, 'one or two distinct studio roles'):
            studio_set._allocation(r2('studio', roles=('detail',), kind='creative'))
        with self.assertRaisesRegex(ValueError, 'four r5 contract studio roles'):
            studio_set._allocation(r2('detail', roles=('studio',), kind='creative'))
        with self.assertRaisesRegex(ValueError, 'scene-contract-r5 all-items-five-r1'):
            studio_set._allocation({**r2('studio', roles=('studio',), kind='ingredients'),
                                    'revision': 'scene-contract-r4'})
        d = r2('studio', roles=('studio',), kind='ingredients')
        del d['photo_workflow_revision']
        with self.assertRaisesRegex(ValueError, 'scene-contract-r5 all-items-five-r1'):
            studio_set._allocation(d)


if __name__ == '__main__':
    unittest.main()

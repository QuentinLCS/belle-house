"""AGENTS r117 creative adaptation and r118 grouped bag/jewelry variants: opt-in, primary-object path only."""
import json, sys, tempfile, unittest
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import image_request as request
import primary_object_generation as gen
import studio_set
from tests.test_studio_set_ingredients import contract
from tests.test_studio_set_variety import FRAMING, INPUTS, NAMES, r1, r2

MARK = {'creative_adaptation_revision': gen.ADAPTATION}
LIMITS = {'source_constraints': [' '.join(['authentic'] * 25)]}
OLD = ': keep its rich set, surfaces, layers, props/light; ignore its product size/placement; replace depicted products/branding.'
BASE = dict(revision='scene-contract-r5', feedback_revision='r117', generation_contract_revision='r117',
            product_inputs=[{'path': 'product.png', 'sha256': 'b' * 64, 'model_input': True,
                             'use': 'identity_material_only'}],
            research_references=[{'path': 'original.png', 'sha256': 'a' * 64, 'model_input': True,
                                  'drive_file_id': 'orig'}],
            drive_reference_review={'selected_file_ids': ['orig']})


def hero():
    return contract(request.DIRECT_PROFILE_V5, 'hero', framing_policy_revision=gen.REVISION, revision='scene-contract-r5')


def without(d, key):
    return {k: v for k, v in d.items() if k != key}


def build(d):
    """build_request with contract validation and compilation stubbed; markers must reach the body or be rejected."""
    with tempfile.TemporaryDirectory() as td:
        cp = Path(td) / 'contract.json'; cp.write_text(json.dumps(d))
        with patch.object(request.direction, 'validate_scene_contract_r3', return_value=d), \
                patch.object(request, 'compile_prompt', return_value='staging'), \
                patch('drive_reference_review.validate', return_value=[]), \
                patch('generation_framing.validate', return_value=None), \
                patch('primary_object_generation.prompt', return_value='compiled'), \
                patch('primary_object_generation.validate_contract'):
            return request.build_request(cp, Path(td))[0]


class CreativeAdaptationTests(unittest.TestCase):
    def test_marker_changes_only_the_creative_line_within_150_words(self):
        for d in (r1('extra'), r2('extra'), {**r2('studio'), 'studio_ingredient_style': studio_set.STYLE}, hero()):
            with self.subTest(role=d['role'], kind=d.get('studio_set_kind')):
                old = gen.prompt({**d, **LIMITS}, 'Exact perfume', INPUTS, FRAMING).splitlines()
                new = gen.prompt({**d, **LIMITS, **MARK}, 'Exact perfume', INPUTS, FRAMING).splitlines()
                self.assertTrue(old[2].startswith('- Creative 2' + OLD))  # unmarked bytes keep the historical clause
                self.assertEqual((len(new), [i for i, (a, b) in enumerate(zip(old, new)) if a != b]), (len(old), [2]))
                self.assertTrue(new[2].startswith('- Creative 2' + gen.ADAPT))
                self.assertIn('originals 1 alone govern identity', new[1])  # direct authentic input kept
                self.assertLessEqual(len('\n'.join(new).split()), 150)
        creative = gen.prompt({**r2('extra'), **MARK}, 'Exact perfume', INPUTS, FRAMING)
        self.assertIn(gen.ADAPT_CREATIVE, creative)
        self.assertNotIn(studio_set.CREATIVE, creative)
        clusters = gen.prompt({**r2('studio'), 'studio_ingredient_style': studio_set.STYLE, **MARK}, 'Exact perfume', INPUTS, FRAMING)
        self.assertIn(studio_set.CLUSTERS.format(NAMES), clusters)

    def test_marker_rejects_unknown_value_copy_fidelity_and_reordered_inputs(self):
        cases = (({**r2('extra'), 'creative_adaptation_revision': 'creative-adaptation-r3'}, 'unsupported creative_adaptation'),
                 ({**r2('extra'), **MARK, 'scene_reference_revision': request.SCENE_REFERENCE_REVISION}, 'scene_reference_revision'))
        for d, message in cases:
            with self.subTest(message=message), self.assertRaisesRegex(ValueError, message):
                gen.prompt(d, 'Exact perfume', INPUTS, FRAMING)
        with self.assertRaisesRegex(ValueError, 'authentic originals first'):
            gen.prompt({**r2('extra'), **MARK}, 'Exact perfume', [INPUTS[1], INPUTS[0], INPUTS[2]], FRAMING)

"""AGENTS r119 creative-adaptation-r2: one authentic perfume bottle, real-world hero; r1 and unmarked bytes unchanged."""
import sys, unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import image_request as request
import primary_object_generation as gen
import studio_set
from tests.test_studio_set_ingredients import contract, spec
from tests.test_studio_set_variety import FRAMING, INPUTS, NAMES, r2

R1 = {'creative_adaptation_revision': gen.ADAPTATION}
R2 = {'creative_adaptation_revision': gen.ADAPTATION_R2}
LIMITS = {'source_constraints': [' '.join(['authentic'] * 25)]}
LONG_NAME = 'Bright Crystal Absolu Eau de Toilette 90 ml'
LONG_NOTES = [{'id': 'n-bergamot', 'name': 'Sicilian Bergamot'}, {'id': 'n-rose', 'name': 'Damask Rose Petals'},
              {'id': 'n-vanilla', 'name': 'Madagascar Vanilla'}, {'id': 'n-sandalwood', 'name': 'Sandalwood'}]
BOX = ' Show its authentic fully closed matching box.'
STUDIO = '- Deliberately constructed studio set; no lifestyle context.'
# Exact r117 bytes already executed; r2 must never alter them.
R1_HERO = ('- Final guide: natural focal scale; intact whole bottle, cap, base and label and visible contact inside its region. '
           'Secondary scenery may cross crop edges.\n'
           '- Exact perfume: originals 1 alone govern identity/proportions.\n'
           '- Creative 2: inspiration, not copy; use its light, materials, rich scene idea; adapt layout/support to this '
           'product; replace products/branding. No packaging.\n'
           '- Palette: charcoal, oxblood, amber for set only; preserve product/ingredient colors.\n'
           '- Genuine context hero.\n'
           '- Authentic attachments connected; never omit/invent. Photorealistic4:3; no padding/filler/added text/logos.\n'
           '- Last image is planning only; never render markings.\n')


def hero(**extra):
    return contract(request.DIRECT_PROFILE_V5, 'hero', framing_policy_revision=gen.REVISION, revision='scene-contract-r5', **extra)


def bag(role):
    return contract(request.DIRECT_PROFILE_V5, role, product_type='handbag', framing_policy_revision=gen.REVISION,
                    revision='scene-contract-r5')


def lines(d, name='Exact perfume', inputs=INPUTS):
    return gen.prompt(d, name, inputs, FRAMING).splitlines()


def worst_studio():
    d = {**r2('studio_alt', packaging_visible=True), 'studio_ingredient_style': studio_set.STYLE, **LIMITS, **R2}
    d['studio_ingredients'] = spec(notes=LONG_NOTES)
    return d


class CreativeAdaptationR2Tests(unittest.TestCase):
    def test_r1_and_bag_prompts_stay_byte_identical(self):
        self.assertEqual(gen.prompt({**hero(), **R1}, 'Exact perfume', INPUTS, FRAMING), R1_HERO)
        for d in (bag('hero'), bag('extra')):
            with self.subTest(role=d['role']):
                self.assertEqual(lines({**d, **R2}, 'Exact bag'), lines({**d, **R1}, 'Exact bag'))

    def test_r2_perfume_shows_one_bottle_and_removes_creative_bags_and_products(self):
        for d in (r2('extra'), {**r2('studio'), 'studio_ingredient_style': studio_set.STYLE}, hero()):
            with self.subTest(role=d['role']):
                old, new = lines({**d, **R1}), lines({**d, **R2})
                hero_line = {len(old) - 3} if d['role'] == 'hero' else set()
                changed = {i for i, (a, b) in enumerate(zip(old, new)) if a != b}
                self.assertEqual((len(new), changed), (len(old), {2, len(old) - 2, len(old) - 1} | hero_line))
                self.assertTrue(new[2].startswith('- Creative 2' + gen.ADAPT_R2))
                for phrase in ('remove all its bags/products/branding', 'exactly one authentic bottle',
                               'rich scene/decor', 'adapt layout/support'):
                    self.assertIn(phrase, new[2])
                self.assertNotIn('replace products/branding', new[2])
        self.assertIn(gen.ADAPT_CREATIVE, lines({**r2('extra'), **R2})[2])  # creative studio keeps adapted props
        clusters = lines({**r2('studio'), 'studio_ingredient_style': studio_set.STYLE, **R2})[2]
        self.assertIn(studio_set.CLUSTERS.format(NAMES), clusters)  # ingredient decor is not a product

    def test_r2_hero_is_real_world_context_and_studios_stay_studio(self):
        h = lines({**hero(), **R2})
        self.assertIn(gen.HERO_R2, h)
        self.assertNotIn('- Genuine context hero.', h)
        self.assertNotIn(STUDIO, h)
        self.assertIn('real-world location, never a constructed studio', gen.HERO_R2)
        for role in ('studio', 'extra'):
            with self.subTest(role=role):
                s = lines({**r2(role), **R2})
                self.assertIn(STUDIO, s)
                self.assertNotIn(gen.HERO_R2, s)

    def test_r2_box_stays_authentic_and_only_when_required(self):
        self.assertIn(gen.ADAPT_R2 + BOX, lines({**r2('studio_alt', packaging_visible=True), **R2})[2])
        self.assertIn(gen.ADAPT_R2 + ' No packaging.', lines({**r2('studio'), **R2})[2])

    def test_r2_worst_case_fits_150_words(self):
        d = worst_studio()
        self.assertEqual((len(LONG_NAME.split()), len(studio_set.validate(d).split())), (8, studio_set.MAX_WORDS))
        for case in (d, {**hero(packaging_visible=True), **LIMITS, **R2}):
            with self.subTest(role=case['role']):
                text = gen.prompt(case, LONG_NAME, INPUTS, FRAMING)
                self.assertIn(BOX, text)
                self.assertIn('- Source limits: ' + LIMITS['source_constraints'][0], text)
                self.assertLessEqual(len(text.split()), 150)
        self.assertIn(studio_set.CLUSTERS.format(studio_set.validate(d)), gen.prompt(d, LONG_NAME, INPUTS, FRAMING))

    def test_r2_keeps_direct_input_order_and_rejects_unknown_markers(self):
        self.assertIn('originals 1 alone govern identity', lines({**r2('extra'), **R2})[1])
        with self.assertRaisesRegex(ValueError, 'authentic originals first'):
            gen.prompt({**r2('extra'), **R2}, 'Exact perfume', [INPUTS[1], INPUTS[0], INPUTS[2]], FRAMING)
        for d, message in (({**r2('extra'), 'creative_adaptation_revision': 'creative-adaptation-r3'}, 'unsupported creative_adaptation'),
                           ({**r2('extra'), **R2, 'scene_reference_revision': request.SCENE_REFERENCE_REVISION}, 'scene_reference_revision')):
            with self.subTest(message=message), self.assertRaisesRegex(ValueError, message):
                gen.prompt(d, 'Exact perfume', INPUTS, FRAMING)

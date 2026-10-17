"""AGENTS r133 creative-restraint-r1: spacious sets, restrained accents and a neutral guide; unmarked prompts, guides, bodies and ids unchanged."""
import json, subprocess, sys, tempfile, unittest
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import generation_framing
import image_crop_guide as guide
import image_request as request
import packaging_arrangement
import primary_object_generation as gen
import studio_set
import variant_group as vg
import tests.test_physical_direction as physical
import tests.test_variant_group as grouped
from tests.test_boxed_group_centering import boxed as boxed_studio
from tests.test_creative_adaptation_r2 import BOX, LIMITS, LONG_NAME, R1, R1_HERO, R2, bag, hero, worst_studio
from tests.test_lighting_choice import BOXED, LIT, WORN, WORST, jewelry, light
from tests.test_studio_set_variety import INPUTS, NAMES, r2

ROOT = Path(__file__).resolve().parents[1]
CALM = {'creative_restraint_revision': gen.RESTRAINT}
LIT_WORST = {**LIT, **light(*WORST)}
CLUSTERED = {'studio_ingredient_style': studio_set.STYLE}


def framing_for(d):
    """Dummy guide metadata carrying the contract's optional guide markers; real guides are rendered in CreativeRestraintGuideTests."""
    meta = {'revision': gen.GUIDE_REVISION}
    if 'boxed_group_centering_revision' in d:
        meta['boxed_group_centering'] = gen.BOXED
    if 'creative_restraint_revision' in d:
        meta['creative_restraint_revision'] = gen.RESTRAINT
    return {}, '', meta


def text(d, name='Exact perfume', inputs=INPUTS):
    return gen.prompt(d, name, inputs, framing_for(d))


def calm_worst():
    """The 150-word clustered worst studio, boxed and lit, with restraint in place of the clusters style."""
    d = {**worst_studio(), **BOXED, **LIT_WORST, **CALM}
    del d['studio_ingredient_style']
    return d


class CreativeRestraintPromptTests(unittest.TestCase):
    def test_unmarked_prompts_keep_rich_and_cluster_bytes(self):
        self.assertEqual(text({**hero(), **R1}), R1_HERO)
        clustered = text({**r2('studio_alt', packaging_visible=True), **CLUSTERED, **R2, **BOXED, **LIT_WORST})
        self.assertIn(gen.ADAPT_R2_LIT + BOX + studio_set.CLUSTERS.format(NAMES), clustered)
        for part in (gen.CALM_R2_LIT, 'Restrained recognizable accents', 'scattered'):
            self.assertNotIn(part, clustered)

    def test_marked_swaps_only_the_rich_clause_without_adding_words(self):
        cases = (('perfume hero', {**hero(), **R2}, 'Exact perfume', [(gen.ADAPT_R2_LIT, gen.CALM_R2_LIT)]),
                 ('perfume r1 hero', {**hero(), **R1}, 'Exact perfume', [(gen.ADAPT_LIT, gen.CALM_LIT)]),
                 ('bag studio', {**bag('studio'), **R2}, 'Exact bag', [(gen.ADAPT_LIT, gen.CALM_LIT)]),
                 ('worn jewellery hero', {**jewelry('hero'), **R2, **WORN}, 'Exact bracelet', [(gen.ADAPT_LIT, gen.CALM_LIT)]),
                 ('creative studio', {**r2('extra'), **R2}, 'Exact perfume',
                  [(gen.ADAPT_R2_LIT, gen.CALM_R2_LIT), (gen.ADAPT_CREATIVE, gen.CALM_CREATIVE)]))
        for label, d, name, swaps in cases:
            with self.subTest(case=label):
                old = text({**d, **LIT_WORST}, name).splitlines()
                new = text({**d, **LIT_WORST, **CALM}, name).splitlines()
                line = old[2]
                for before, after in swaps:
                    self.assertIn(before, line)
                    line = line.replace(before, after)
                self.assertEqual(new, [*old[:2], line, *old[3:]])  # identity, box, light, role, limits and tail unchanged
                self.assertEqual(len(' '.join(new).split()), len(' '.join(old).split()))
                self.assertNotIn('rich', '\n'.join(new))

    def test_ingredient_studios_get_sparse_accents_instead_of_clusters(self):
        for role, extra in (('studio', {}), ('studio_alt', BOXED)):
            with self.subTest(role=role):
                base = {**r2(role, **({'packaging_visible': True} if extra else {})), **R2, **LIT_WORST, **extra}
                old = text({**base, **CLUSTERED}).splitlines()
                new = text({**base, **CALM}).splitlines()
                line = old[2].replace(gen.ADAPT_R2_LIT, gen.CALM_R2_LIT).replace(
                    studio_set.CLUSTERS.format(NAMES), gen.CALM_NOTES.format(NAMES))
                self.assertEqual(new, [*old[:2], line, *old[3:]])
                self.assertTrue(new[2].endswith(' Restrained recognizable accents: ' + NAMES + '; open space; avoid added scattered petals.'))
                self.assertEqual(len(' '.join(old).split()) - len(' '.join(new).split()), 4)  # 13+notes cluster words -> 9+notes

    def test_chosen_bag_subset_keeps_group_and_focus_with_restraint(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            for role in ('hero', 'studio_alt', 'studio'):
                with self.subTest(role=role):
                    d = {**grouped.contract(root, 3, role), **grouped.LIMITS, **LIT_WORST}
                    inputs = grouped.inputs(d)
                    old = text(d, grouped.NAME, inputs=inputs).splitlines()
                    new = text({**d, **CALM}, grouped.NAME, inputs=inputs).splitlines()
                    self.assertEqual(new, [*old[:2], old[2].replace(gen.ADAPT_LIT, gen.CALM_LIT), *old[3:]])
                    show = vg.clause(d, inputs)
                    if role in d['variant_group']['grouped_roles']:
                        self.assertTrue(show.startswith('- Show all 3 variants once each'))
                        self.assertIn(show, new)
                        self.assertIn("intact every variant's bag body", new[0])
                    else:  # focus role: one bag, no group line
                        self.assertIsNone(show)
                        self.assertNotIn("every variant's", new[0])
                    self.assertNotIn('bottle', '\n'.join(new))
                    self.assertLessEqual(len(' '.join(new).split()), 150)

    def test_worst_marked_cases_fit_150_words_and_extremes_fail_closed(self):
        d = calm_worst()
        boxed = text(d, LONG_NAME)
        for part in (gen.BOXED_LINE, gen.CALM_R2_LIT + BOX + gen.CALM_NOTES.format(studio_set.validate(d)),
                     '- Source limits: ' + LIMITS['source_constraints'][0]):
            self.assertIn(part, boxed)
        clustered = text({**worst_studio(), **BOXED, **LIT_WORST}, LONG_NAME)
        self.assertLess(len(boxed.split()), len(clustered.split()))
        self.assertLessEqual(len(boxed.split()), 150)
        hero_text = text({**hero(packaging_visible=True), **LIMITS, **R2, **LIT_WORST, **CALM,
                          **physical.phys(physical.LONGEST, pose='rotated_in_plane', viewpoint='close_frontal')}, LONG_NAME)
        self.assertIn(gen.CALM_R2_LIT + BOX, hero_text)
        self.assertLessEqual(len(hero_text.split()), 150)
        with self.assertRaisesRegex(ValueError, 'exceeds150words; shorten metadata, never truncate'):
            text({**d, **physical.phys(physical.LONGEST)}, LONG_NAME)

    def test_marker_requires_lighting_and_replaces_clusters_style(self):
        base = {**r2('extra'), **R2, **LIT_WORST}
        self.assertFalse(gen.restraint(base))
        self.assertTrue(gen.restraint({**base, **CALM}))
        cases = (({**base, 'creative_restraint_revision': 'creative-restraint-r2'}, 'unsupported creative_restraint_revision'),
                 ({**base, 'creative_restraint_revision': True}, 'unsupported creative_restraint_revision'),
                 ({**r2('extra'), **R2, **CALM}, 'creative restraint requires lighting choice'),
                 ({**r2('extra'), **LIT_WORST, **CALM}, 'requires creative adaptation'),
                 ({**r2('studio'), **CLUSTERED, **R2, **LIT_WORST, **CALM}, 'omit studio_ingredient_style'))
        for d, message in cases:
            with self.subTest(message=message), self.assertRaisesRegex(ValueError, message):
                gen.validate_contract(d)

    def test_prompt_rejects_guide_whose_marker_differs(self):
        d, worst = {**r2('extra'), **R2, **LIT_WORST}, calm_worst()
        cases = (({**d, **CALM}, d), (d, {**d, **CALM}),
                 (worst, {k: v for k, v in worst.items() if k not in CALM}))  # boxed guide kept, restraint missing
        for contract, guide_of in cases:
            with self.subTest(marked='creative_restraint_revision' in contract), \
                    self.assertRaisesRegex(ValueError, 'restrained prompt and guide must match'):
                gen.prompt(contract, 'Exact perfume', INPUTS, framing_for(guide_of))


class CreativeRestraintRequestTests(unittest.TestCase):
    build = physical.PhysicalDirectionRequestTests.build

    def test_request_body_carries_marker_only_when_marked(self):
        body, prompt, rid, _ = self.build({**LIT_WORST, **CALM}, framing_for(CALM)[2])
        self.assertEqual(body['creative_restraint_revision'], gen.RESTRAINT)
        self.assertEqual(body['framing_guidance']['creative_restraint_revision'], gen.RESTRAINT)
        self.assertIn(gen.CALM_R2_LIT, prompt)
        old_body, old_prompt, old_rid, _ = self.build(LIT_WORST)
        self.assertNotIn('creative_restraint_revision', old_body)
        self.assertIn(gen.ADAPT_R2_LIT, old_prompt)
        self.assertNotEqual(rid, old_rid)
        with self.assertRaisesRegex(ValueError, 'restrained prompt and guide must match'):
            self.build({**LIT_WORST, **CALM})  # an unmarked guide never compiles a marked contract

    def test_historical_compilers_reject_marker(self):
        d = {'job': 'j', 'role': 'studio', **CALM}
        with patch.object(request.direction, 'validate_scene_contract_r3', return_value=d), \
                patch.object(request, 'validate_necklace_role_palette'), patch.object(request, 'validate_scene_reference'), \
                patch.object(studio_set, 'validate'), patch.object(packaging_arrangement, 'check'), \
                self.assertRaisesRegex(ValueError, 'creative_restraint_revision compiles only through primary-object'):
            request.build_request(Path('contract.json'))


def bind(root, contract, name):
    """Pins an adjacent rendered PNG/JSON pair, as in tests/test_boxed_group_centering.py."""
    png = root / (name + '.png')
    return {**contract, 'framing_guidance': {'revision': gen.GUIDE_REVISION, 'product_type': 'perfume', 'master_size': [1536, 1152]},
            'crop_guide': [{'path': png.name, 'sha256': guide.sha(png),
                            'metadata': {'path': png.with_suffix('.json').name, 'sha256': guide.sha(png.with_suffix('.json'))}}]}


class CreativeRestraintGuideTests(unittest.TestCase):
    def test_marker_only_neutralizes_rich_wording_and_default_keeps_historical_bytes(self):
        for boxed in (False, True):
            with self.subTest(boxed=boxed):
                old = guide.metadata(1536, 1152, 'perfume', revision=gen.GUIDE_REVISION, boxed_group=boxed)
                self.assertEqual(guide.metadata(1536, 1152, 'perfume', revision=gen.GUIDE_REVISION, boxed_group=boxed, restrained_decor=False), old)
                self.assertNotIn('creative_restraint_revision', old)
                self.assertIn('Rich original scenery', old['guidance'])
                new = guide.metadata(1536, 1152, 'perfume', revision=gen.GUIDE_REVISION, boxed_group=boxed, restrained_decor=True)
                self.assertEqual(new, {**old, 'creative_restraint_revision': gen.RESTRAINT,
                                       'guidance': old['guidance'].replace('Rich original scenery', 'Original scenery')})
                self.assertNotIn('rich', new['guidance'].lower())
                unmarked = {k: v for k, v in new.items() if k != 'creative_restraint_revision'}
                self.assertEqual(gen.draw(unmarked).tobytes(), gen.draw(old).tobytes())  # only the marker changes pixels
                self.assertNotEqual(gen.draw(new).tobytes(), gen.draw(old).tobytes())
        for kwargs in ({'revision': guide.PRIMARY_REVISION}, {}):  # {} defaults to the historical r4 primary guide
            with self.subTest(**kwargs), self.assertRaisesRegex(ValueError, 'Restrained decor requires the primary-object guide'):
                guide.metadata(1536, 1152, restrained_decor=True, **kwargs)

    def test_render_bind_validate_prompt_and_cli(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            for name, d in (('plain', {**r2('studio'), **R2, **LIT_WORST}), ('boxed', {**boxed_studio(), **LIT_WORST})):
                flag = {'boxed_group': name == 'boxed'}
                guide.render(root / (name + '-calm.png'), revision=gen.GUIDE_REVISION, restrained_decor=True, **flag)
                guide.render(root / (name + '.png'), revision=gen.GUIDE_REVISION, **flag)
                marked = {**d, **CALM}
                with self.subTest(contract=name):
                    descriptor, guidance, meta = generation_framing.validate(bind(root, marked, name + '-calm'), root / 'contract.json', root, True)
                    self.assertEqual((descriptor['path'], meta['creative_restraint_revision']), (name + '-calm.png', gen.RESTRAINT))
                    self.assertNotIn('Rich', guidance)
                    if flag['boxed_group']:
                        self.assertIn('Center the intact bottle and its closed matching box together', guidance)
                    self.assertIn(gen.CALM_R2_LIT, gen.prompt(marked, 'Exact perfume', INPUTS, (descriptor, guidance, meta)))
                    for contract, png in ((marked, name), (d, name + '-calm')):
                        with self.assertRaisesRegex(ValueError, 'primary guide metadata differs'):
                            generation_framing.validate(bind(root, contract, png), root / 'contract.json', root, True)
            cli = root / 'cli.png'
            subprocess.run([sys.executable, str(ROOT / 'scripts/image_crop_guide.py'), str(cli),
                            '--revision', gen.GUIDE_REVISION, '--boxed-group', '--restrained-decor'], check=True)
            self.assertEqual(cli.read_bytes(), (root / 'boxed-calm.png').read_bytes())
            self.assertEqual(json.loads(cli.with_suffix('.json').read_text()), json.loads((root / 'boxed-calm.json').read_text()))


if __name__ == '__main__':
    unittest.main()

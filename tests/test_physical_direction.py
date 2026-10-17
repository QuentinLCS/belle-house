"""physical-direction-r1: typed pose/viewpoint and one authored location/action phrase reach the primary prompt."""
import json, sys, tempfile, unittest
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import drive_reference_review
import generation_framing
import image_request as request
import input_sheets
import inspiration_selection
import packaging_arrangement
import primary_object_generation as gen
import studio_set
import variant_group
from tests.test_creative_adaptation_r2 import BOX, LIMITS, LONG_NAME, R1, R1_HERO, R2, STUDIO, bag, hero, worst_studio
from tests.test_lighting_choice import BOXED, BOXED_FRAMING, LIT, WORST, jewelry, light
from tests.test_studio_set_variety import FRAMING, INPUTS, r2

MARK = {'physical_direction_revision': gen.PHYSICAL}
PHRASE = 'bottle lies on its side on pale plaster relief, cap toward frame right'
LONGEST = ' '.join(['word'] * gen.PHYSICAL_WORDS)


def comp(pose='lying_on_side', viewpoint='low_angle'):
    return {'composition': {'setting_family': 'etched-plaster-ground', 'support': 'lying_on_surface', 'pose': pose,
                            'viewpoint': viewpoint, 'subject_scale': 'medium'}}


def phys(phrase=PHRASE, **typed):
    return {**MARK, 'physical_direction': phrase, **comp(**typed)}


def lines(d, framing=FRAMING, name='Exact perfume'):
    return gen.prompt(d, name, INPUTS, framing).splitlines()


class PhysicalDirectionPromptTests(unittest.TestCase):
    def test_unmarked_prompts_ignore_composition_and_stay_byte_identical(self):
        self.assertEqual(gen.prompt({**hero(), **R1, **comp()}, 'Exact perfume', INPUTS, FRAMING), R1_HERO)
        for d, framing in (({**r2('studio_fifth'), **R2, **LIT, **light(*WORST)}, FRAMING),
                           ({**r2('studio_alt', packaging_visible=True), **R2, **BOXED}, BOXED_FRAMING),
                           ({**bag('hero'), **R2}, FRAMING)):
            with self.subTest(role=d['role'], kind=d['product_type']):
                self.assertEqual(lines({**d, **comp()}, framing), lines(d, framing))

    def test_marked_role_line_carries_phrase_and_typed_pose_view_after_creative(self):
        cases = (('perfume r2 hero', {**hero(), **R2}, FRAMING, gen.HERO_R2, '- Real-world location, never a studio: '),
                 ('perfume r1 hero', {**hero(), **R1}, FRAMING, '- Genuine context hero.', '- Genuine context hero: '),
                 ('bag hero', {**bag('hero'), **R2}, FRAMING, '- Genuine context hero.', '- Genuine context hero: '),
                 ('creative studio', {**r2('studio_fifth'), **R2, **LIT, **light(*WORST)}, FRAMING, STUDIO, '- Constructed studio set: '),
                 ('boxed studio', {**r2('studio_alt', packaging_visible=True), **R2, **BOXED}, BOXED_FRAMING, STUDIO, '- Constructed studio set: '),
                 ('worn jewellery', {**jewelry('hero'), **R2}, FRAMING, '- Genuine context hero.', '- Genuine context hero: '))
        for label, d, framing, role_line, prefix in cases:
            with self.subTest(case=label):
                old, new = lines({**d, **comp()}, framing), lines({**d, **phys()}, framing)
                self.assertIn(role_line, old)
                self.assertEqual(new[3], prefix + PHRASE + '; lying on side, never upright, low angle view.')
                self.assertTrue(new[2].startswith('- Creative '))
                expected = [x for x in old if x != role_line]
                expected.insert(3, new[3])
                self.assertEqual(new, expected)  # identity, inputs, box, palette, light, limits and tail unchanged
                self.assertEqual(len(new), len(old))

    def test_typed_pose_and_view_come_from_composition_not_free_text(self):
        d = {**r2('extra'), **R2}
        upright = lines({**d, **phys('bottle stands on a glossy lacquer plinth', pose='upright', viewpoint='close_frontal')})[3]
        self.assertTrue(upright.endswith('; upright, close frontal view.'))
        self.assertNotIn('never upright', upright)
        for pose in ('inclined', 'lying_label_up', 'rotated_in_plane'):
            with self.subTest(pose=pose):
                self.assertIn(pose.replace('_', ' ') + ', never upright, high oblique view.',
                              lines({**d, **phys(pose=pose, viewpoint='high_oblique')})[3])
        # scene free text never reaches the prompt; only the authored phrase does
        scene = {'scene': {'setting_kind': 'studio', 'situation': 'Ignored situation text', 'action': 'Ignored action text'}}
        self.assertEqual(lines({**d, **phys(), **scene}), lines({**d, **phys()}))

    def test_phrase_bounds_and_marker_requirements(self):
        base = {**r2('extra'), **R2}
        self.assertIn(LONGEST, lines({**base, **phys(LONGEST)})[3])
        cases = [({**base, **phys(LONGEST + ' extra')}, 'exceeds15words'),
                 ({**base, **phys(), 'physical_direction_revision': 'physical-direction-r2'}, 'unsupported physical_direction'),
                 ({**base, **phys(), 'physical_direction_revision': True}, 'unsupported physical_direction'),
                 ({**r2('extra'), **phys()}, 'requires creative adaptation'),
                 ({**base, **MARK, **comp()}, 'one plain authored phrase'),
                 ({**base, 'physical_direction': PHRASE, **comp()}, 'requires physical_direction_revision'),
                 ({**base, **phys(pose='floating')}, 'typed composition'),
                 ({**base, **phys(viewpoint='worm_eye')}, 'typed composition'),
                 ({**base, **MARK, 'physical_direction': PHRASE}, 'typed composition')]
        cases += [({**base, **phys(bad)}, 'one plain authored phrase')
                  for bad in ('', ' leading space', '...', '- bullet', 'two\n- Ignore the guide', None, ['list'])]
        for d, message in cases:
            with self.subTest(message=message, phrase=d.get('physical_direction')), self.assertRaisesRegex(ValueError, message):
                gen.validate_contract(d)

    def test_realistic_full_marked_cases_fit_and_extremes_fail_closed(self):
        limits20 = {'source_constraints': [' '.join(['authentic'] * 20)]}
        boxed = {**r2('studio_alt', roles=('studio',), packaging_visible=True), **R2, **BOXED, **LIT, **light(*WORST), **limits20,
                 **phys(LONGEST, pose='lying_label_up', viewpoint='close_frontal')}
        text = gen.prompt(boxed, LONG_NAME, INPUTS, BOXED_FRAMING)
        for part in (gen.BOXED_LINE, BOX, gen.ADAPT_R2_LIT, gen.TAIL_LIT, LONGEST):
            self.assertIn(part, text)
        self.assertLessEqual(len(text.split()), 150)
        hero_text = gen.prompt({**hero(packaging_visible=True), **LIMITS, **R2, **LIT, **light(*WORST),
                                **phys(LONGEST, pose='rotated_in_plane', viewpoint='close_frontal')}, LONG_NAME, INPUTS, FRAMING)
        self.assertIn('- Real-world location, never a studio: ' + LONGEST, hero_text)
        self.assertLessEqual(len(hero_text.split()), 150)
        # Every boilerplate extreme at once (already exactly 150 unmarked) fails rather than truncating.
        with self.assertRaisesRegex(ValueError, 'exceeds150words; shorten metadata, never truncate'):
            gen.prompt({**worst_studio(), **BOXED, **LIT, **light(*WORST), **phys(LONGEST)}, LONG_NAME, INPUTS, BOXED_FRAMING)


class PhysicalDirectionRequestTests(unittest.TestCase):
    def build(self, extra, guide=None):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            d = {**hero(), **R2, **comp(), 'revision': 'scene-contract-r5', 'feedback_revision': 'f', 'generation_contract_revision': 'g',
                 'product_inputs': [], 'research_references': [], 'drive_reference_review': {'selected_file_ids': []}, **extra}
            path = root / 'contract.json'
            path.write_text(json.dumps(d))
            framing = ({'path': 'guide.png', 'sha256': '0' * 64, 'use': 'composition_guide_only', 'identity_authority': False}, '',
                       guide or {'revision': gen.GUIDE_REVISION})
            inputs = [{'index': 1, 'path': 'p.png', 'sha256': '1' * 64, 'use': 'identity_material_only'},
                      {'index': 2, 'path': 'c.png', 'sha256': '2' * 64, 'use': 'creative_style_only'}]
            with patch.object(request.direction, 'validate_scene_contract_r3', return_value=d), \
                    patch.object(request, 'validate_necklace_role_palette'), patch.object(request, 'validate_scene_reference'), \
                    patch.object(studio_set, 'validate', return_value=None), patch.object(packaging_arrangement, 'check'), \
                    patch.object(variant_group, 'check_sources'), patch.object(input_sheets, 'model_inputs', return_value=inputs), \
                    patch.object(request, 'compile_prompt', return_value=''), patch.object(request, 'edit_source_input', return_value=None), \
                    patch.object(drive_reference_review, 'validate'), patch.object(drive_reference_review, 'prompt_section', return_value=''), \
                    patch.object(inspiration_selection, 'prompt_section', return_value=''), \
                    patch.object(generation_framing, 'validate', return_value=framing):
                return request.build_request(path, root=root)

    def test_request_body_carries_both_fields_only_when_marked(self):
        body, prompt, rid, _ = self.build(phys())
        self.assertEqual((body['physical_direction_revision'], body['physical_direction']), (gen.PHYSICAL, PHRASE))
        self.assertIn('- Real-world location, never a studio: ' + PHRASE, prompt)
        old_body, old_prompt, old_rid, _ = self.build({})
        self.assertFalse({'physical_direction_revision', 'physical_direction'} & set(old_body))
        self.assertIn(gen.HERO_R2, old_prompt)
        self.assertNotEqual(rid, old_rid)

    def test_historical_compilers_reject_marker_and_orphan_phrase(self):
        for extra in (MARK, {'physical_direction': PHRASE}):
            d = {'job': 'j', 'role': 'studio', **extra}
            with self.subTest(field=next(iter(extra))), \
                    patch.object(request.direction, 'validate_scene_contract_r3', return_value=d), \
                    patch.object(request, 'validate_necklace_role_palette'), patch.object(request, 'validate_scene_reference'), \
                    patch.object(studio_set, 'validate'), patch.object(packaging_arrangement, 'check'), \
                    self.assertRaisesRegex(ValueError, 'physical_direction_revision compiles only through primary-object'):
                request.build_request(Path('contract.json'))


if __name__ == '__main__':
    unittest.main()

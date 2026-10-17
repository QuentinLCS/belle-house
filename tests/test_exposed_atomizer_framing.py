"""exposed-atomizer-framing-r1: a marked perfume whose sourced presentation shows an exposed atomizer protects it instead of a cap."""
import sys, unittest
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import image_request as request
import packaging_arrangement
import primary_object_generation as gen
import studio_set
from tests.test_creative_adaptation_r2 import BOX, LONG_NAME, R1, R1_HERO, R2, bag, hero, worst_studio
from tests.test_lighting_choice import LIT, WORST, light
from tests.test_studio_set_variety import FRAMING, INPUTS, r2

MARK = {'primary_closure_revision': gen.CLOSURE}
BOXED = {'boxed_group_centering_revision': gen.BOXED}
BOXED_FRAMING = ({}, '', {'revision': gen.GUIDE_REVISION, 'boxed_group_centering': gen.BOXED})
# Frozen historical bytes: unmarked prompts must keep naming the cap.
CAP_LINE = '- Final guide: natural focal scale; intact whole bottle, cap, base and label and visible contact inside its region. Secondary scenery may cross crop edges.'
BOXED_CAP_LINE = '- Final guide: natural focal scale; center bottle and box as one group; intact whole bottle, cap, base and label and contact inside its region.'
FREE_TEXT = {'source_constraints': ['Exposed atomizer, no cap.'],
             'materials': {'opaque_regions': 'Exposed silver atomizer and collar; no cap.'}}


def lines(d, framing=FRAMING, name='Exact perfume'):
    return gen.prompt(d, name, INPUTS, framing).splitlines()


class ExposedAtomizerPromptTests(unittest.TestCase):
    def test_marked_ordinary_prompt_names_atomizer_and_changes_nothing_else(self):
        for d in ({**hero(), **R2}, {**r2('extra'), **R2}, {**r2('studio_fifth'), **R2, **LIT, **light(*WORST)}):
            with self.subTest(role=d['role'], lit='lighting_choice_revision' in d):
                old, new = lines(d), lines({**d, **MARK})
                self.assertEqual(old[0], CAP_LINE)
                self.assertEqual(new[0], CAP_LINE.replace('cap,', 'exposed atomizer,'))
                self.assertEqual(new[1:], old[1:])
                self.assertNotIn('cap', '\n'.join(new))
                self.assertNotIn('no cap', '\n'.join(new).lower())  # never asserts absence; it only names what to protect

    def test_marked_boxed_prompt_names_atomizer_in_group_line(self):
        d = {**r2('studio_alt', packaging_visible=True), **R2, **BOXED, **LIT, **light(*WORST)}
        old, new = lines(d, BOXED_FRAMING), lines({**d, **MARK}, BOXED_FRAMING)
        self.assertEqual(old[0], BOXED_CAP_LINE)
        self.assertEqual(new[0], BOXED_CAP_LINE.replace('cap,', 'exposed atomizer,'))
        self.assertIn('center bottle and box as one group', new[0])
        self.assertEqual(new[1:], old[1:])
        self.assertIn(BOX, new[2])

    def test_unmarked_bytes_ignore_free_text_caplessness(self):
        self.assertEqual(gen.prompt({**hero(), **R1}, 'Exact perfume', INPUTS, FRAMING), R1_HERO)
        self.assertEqual(lines({**hero(), **R2, **FREE_TEXT})[0], CAP_LINE)
        boxed = {**r2('studio_alt', packaging_visible=True), **R2, **BOXED, **FREE_TEXT}
        self.assertEqual(lines(boxed, BOXED_FRAMING)[0], BOXED_CAP_LINE)
        self.assertEqual(gen.BOXED_LINE, BOXED_CAP_LINE)

    def test_worst_marked_boxed_case_fits_150_words(self):
        d = {**worst_studio(), **BOXED, **LIT, **light(*WORST), **MARK}
        text = gen.prompt(d, LONG_NAME, INPUTS, BOXED_FRAMING)
        self.assertIn('exposed atomizer', text.splitlines()[0])
        self.assertIn(studio_set.CLUSTERS.format(studio_set.validate(d)), text)
        self.assertLessEqual(len(text.split()), 150)

    def test_marker_typed_value_category_and_adaptation(self):
        cases = [({**hero(), **R2, 'primary_closure_revision': 'exposed-atomizer-framing-r2'}, 'unsupported primary_closure'),
                 ({**hero(), **R2, 'primary_closure_revision': True}, 'unsupported primary_closure'),
                 ({**bag('studio'), **R2, **MARK}, 'perfume-only'),
                 ({**hero(), **R1, **MARK}, 'requires creative-adaptation-r2'),
                 ({**hero(), **MARK}, 'requires creative-adaptation-r2')]
        for d, message in cases:
            with self.subTest(message=message), self.assertRaisesRegex(ValueError, message):
                gen.validate_contract(d)

    def test_historical_compilers_reject_marker(self):
        d = {'job': 'j', 'role': 'studio', **MARK}
        with patch.object(request.direction, 'validate_scene_contract_r3', return_value=d), \
                patch.object(request, 'validate_necklace_role_palette'), patch.object(request, 'validate_scene_reference'), \
                patch.object(studio_set, 'validate'), patch.object(packaging_arrangement, 'check'), \
                self.assertRaisesRegex(ValueError, 'primary_closure_revision compiles only through primary-object'):
            request.build_request(Path('contract.json'))


if __name__ == '__main__':
    unittest.main()

"""AGENTS r138 print-orientation-r1: an off-upright product's logo/text rotates with it; unmarked and upright prompts keep their bytes."""
import json, sys, tempfile, unittest
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import image_request as request
import packaging_arrangement
import primary_object_generation as gen
import studio_set
import tests.test_physical_direction as physical
import tests.test_row_product_group as row
import tests.test_variant_group as grouped
from tests.test_creative_adaptation_r2 import LIMITS, LONG_NAME, R2, bag, hero
from tests.test_creative_restraint import CALM, LIT_WORST, framing_for, text  # noqa: F401
from tests.test_lighting_choice import BOXED, WORN, jewelry
from tests.test_studio_set_variety import r2

TURN = {'print_orientation_revision': gen.PRINT}
OFF_UPRIGHT = ('inclined', 'lying_label_up', 'lying_on_side', 'rotated_in_plane')


class PrintOrientationPromptTests(unittest.TestCase):
    def test_unmarked_and_upright_prompts_keep_their_bytes(self):
        d = {**r2('extra'), **R2, **LIT_WORST, **CALM}
        for pose in OFF_UPRIGHT:
            with self.subTest(pose=pose):
                self.assertNotIn('logo/text', text({**d, **physical.phys(pose=pose)}))
        upright = {**d, **physical.phys('bottle stands on a lacquer plinth', pose='upright', viewpoint='close_frontal')}
        self.assertEqual(text({**upright, **TURN}), text(upright))
        # Fixed baseline: the unmarked pose line is exactly the physical-direction-r1 line.
        self.assertEqual(text({**d, **physical.phys()}).splitlines()[3],
                         '- Constructed studio set: ' + physical.PHRASE + '; lying on side, never upright, low angle view.')

    def test_marked_off_upright_pose_appends_the_lock_to_its_pose_line_only(self):
        cases = (('perfume studio', {**r2('extra'), **R2, **LIT_WORST, **CALM}, 'Exact perfume', 'bottle'),
                 ('boxed perfume studio', {**r2('studio_alt', packaging_visible=True), **R2, **BOXED, **LIT_WORST, **CALM}, 'Exact perfume', 'bottle'),
                 ('perfume hero', {**hero(), **R2, **LIT_WORST, **CALM}, 'Exact perfume', 'bottle'),
                 ('bag studio', {**bag('studio'), **R2, **LIT_WORST, **CALM}, 'Exact bag', 'bag'),
                 ('worn jewellery hero', {**jewelry('hero'), **R2, **WORN, **LIT_WORST, **CALM}, 'Exact bracelet', 'piece'))
        for label, d, name, noun in cases:
            for pose in OFF_UPRIGHT:
                with self.subTest(case=label, pose=pose):
                    old = text({**d, **physical.phys(pose=pose)}, name).splitlines()
                    new = text({**d, **physical.phys(pose=pose), **TURN}, name).splitlines()
                    self.assertEqual(new[3], old[3][:-1] + '; logo/text rotate with ' + noun + ', never straightened.')
                    self.assertEqual(new[:3] + new[4:], old[:3] + old[4:])
                    self.assertEqual(len(' '.join(new).split()) - len(' '.join(old).split()), 6)

    def test_grouped_role_locks_each_shown_bag_and_focus_role_its_one_bag(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            for role in ('hero', 'studio_alt', 'studio'):
                with self.subTest(role=role):
                    d = {**grouped.contract(root, 3, role), 'creative_adaptation_revision': gen.ADAPTATION, **LIT_WORST,
                         **physical.phys('bags rest on a pale plinth', pose='inclined')}
                    inputs = grouped.inputs(d)
                    line = text({**d, **TURN}, grouped.NAME, inputs=inputs).splitlines()[3]
                    noun = 'each bag' if role in d['variant_group']['grouped_roles'] else 'bag'
                    self.assertTrue(line.endswith('; logo/text rotate with ' + noun + ', never straightened.'))

    def test_joint_row_locks_each_distinct_product(self):
        with tempfile.TemporaryDirectory() as td:
            for role in ('hero', 'studio'):
                with self.subTest(role=role):
                    d = {**row.joint(Path(td), role), 'creative_adaptation_revision': gen.ADAPTATION, **LIT_WORST,
                         **physical.phys('bags rest on a pale plinth', pose='lying_label_up')}
                    line = text({**d, **TURN}, row.NAME, inputs=row.inputs(d)).splitlines()[3]
                    self.assertTrue(line.endswith('; logo/text rotate with each bag, never straightened.'))

    def test_marker_validation(self):
        base = {**r2('extra'), **R2, **LIT_WORST, **physical.phys(pose='inclined')}
        self.assertFalse(gen.print_orientation(base))
        self.assertTrue(gen.print_orientation({**base, **TURN}))
        no_physical = {k: v for k, v in base.items() if k not in ('physical_direction_revision', 'physical_direction')}
        cases = (({**base, 'print_orientation_revision': 'print-orientation-r9'}, 'unsupported print_orientation_revision'),
                 ({**base, 'print_orientation_revision': True}, 'unsupported print_orientation_revision'),
                 ({**no_physical, **TURN}, 'print orientation requires physical direction'))
        for d, message in cases:
            with self.subTest(message=message), self.assertRaisesRegex(ValueError, message):
                gen.validate_contract(d)

    def test_long_marked_cases_fit_and_extremes_fail_closed(self):
        short = {**hero(packaging_visible=True), **LIMITS, **R2, **LIT_WORST, **CALM, **TURN,
                 **physical.phys('pumpkins on stone steps at dusk', pose='inclined', viewpoint='close_frontal')}
        self.assertLessEqual(len(text(short, LONG_NAME).split()), 150)
        with self.assertRaisesRegex(ValueError, 'exceeds150words; shorten metadata, never truncate'):
            text({**short, **physical.phys(physical.LONGEST, pose='inclined', viewpoint='close_frontal')}, LONG_NAME)


def turned_fixture(root, rotation='clockwise_90', source_index=0):
    """An authentic-original stand-in and its exact turned copy, as print-orientation-r2 pins them."""
    from PIL import Image
    import hashlib
    root = Path(root)
    src = root / 'front.png'
    Image.new('RGB', (6, 10), (200, 90, 90)).save(src)
    with Image.open(src) as im:
        im.putpixel((1, 1), (0, 0, 0))
        im.save(src)
    out = root / 'front-turned.png'
    with Image.open(src) as im:
        im.transpose(Image.Transpose.ROTATE_270 if rotation == 'clockwise_90' else Image.Transpose.ROTATE_90).save(out)
    h = lambda p: hashlib.sha256(p.read_bytes()).hexdigest()
    return ({'product_inputs': [{'path': 'front.png', 'sha256': h(src), 'model_input': True, 'use': 'identity_material_only'}],
             'print_orientation_revision': gen.PRINT_R2,
             'print_orientation_reference': {'path': 'front-turned.png', 'sha256': h(out), 'source_sha256': h(src), 'rotation': rotation}},
            root / 'contract.json')


class TurnedReferenceTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.base = {**r2('extra'), **R2, **LIT_WORST, **CALM, **physical.phys(pose='lying_on_side')}

    def test_exact_rotation_becomes_an_identity_input_and_the_pose_line_points_to_it(self):
        for rotation in ('clockwise_90', 'counterclockwise_90'):
            with self.subTest(rotation=rotation):
                extra, contract = turned_fixture(self.root, rotation)
                d = {**self.base, **extra}
                turned = gen.print_reference(d, contract, self.root)
                self.assertEqual((turned['use'], turned['derived'], turned['rotation']), ('identity_material_only', gen.TURN_DERIVATION, rotation))
                inputs = [{'index': 1, 'use': 'identity_material_only', 'sha256': 'a' * 64}, {'index': 2, **turned},
                          {'index': 3, 'use': 'creative_style_only'}, {'index': 4, 'use': 'composition_guide_only'}]
                lines = gen.prompt(d, 'Exact perfume', inputs, framing_for(d)).splitlines()
                self.assertTrue(lines[3].endswith('; lying on side, never upright, low angle view; logo/text exactly as original 2.'))
                self.assertIn('originals 1,2 alone govern identity/proportions.', lines[1])
                r1_line = text({**self.base, **TURN}).splitlines()[3]
                self.assertEqual(len(lines[3].split()), len(r1_line.split()) - 1)  # one word cheaper than r1

    def test_turned_copy_must_be_the_exact_rotation_of_a_model_input_original(self):
        from PIL import Image
        extra, contract = turned_fixture(self.root)
        d = {**self.base, **extra}
        ref = d['print_orientation_reference']
        with self.assertRaisesRegex(ValueError, 'exact pixel rotation'):
            gen.print_reference({**d, 'print_orientation_reference': {**ref, 'rotation': 'counterclockwise_90'}}, contract, self.root)
        with self.assertRaisesRegex(ValueError, 'exactly one authentic model-input original'):
            gen.print_reference({**d, 'print_orientation_reference': {**ref, 'source_sha256': 'b' * 64}}, contract, self.root)
        with Image.open(self.root / 'front-turned.png') as im:
            im.putpixel((0, 0), (1, 2, 3))
            im.save(self.root / 'front-turned.png')
        with self.assertRaisesRegex(ValueError, 'changed'):
            gen.print_reference(d, contract, self.root)

    def test_palette_transparency_and_profile_must_match_too(self):
        from PIL import Image
        import hashlib
        h = lambda q: hashlib.sha256(q.read_bytes()).hexdigest()
        src = self.root / 'pal.png'
        im = Image.new('P', (4, 6))
        im.putpalette([200, 20, 20] * 256)
        im.save(src, transparency=0)
        out = self.root / 'pal-turned.png'
        with Image.open(src) as a:
            t = a.transpose(Image.Transpose.ROTATE_270)
            t.putpalette([20, 20, 200] * 256)  # same indices, blue product
            t.save(out, transparency=0)
        d = {**self.base, 'product_inputs': [{'path': 'pal.png', 'sha256': h(src), 'model_input': True, 'use': 'identity_material_only'}],
             'print_orientation_revision': gen.PRINT_R2,
             'print_orientation_reference': {'path': 'pal-turned.png', 'sha256': h(out), 'source_sha256': h(src), 'rotation': 'clockwise_90'}}
        with self.assertRaisesRegex(ValueError, 'same palette'):
            gen.print_reference(d, self.root / 'contract.json', self.root)
        import turned_reference
        good = turned_reference.write(src, 'clockwise_90', self.root / 'pal-good.png')
        ok = {**d, 'print_orientation_reference': {**d['print_orientation_reference'], 'path': 'pal-good.png', 'sha256': h(good)}}
        self.assertEqual(gen.print_reference(ok, self.root / 'contract.json', self.root)['rotation'], 'clockwise_90')
        rgb = self.root / 'icc.png'
        Image.new('RGB', (4, 6), (9, 9, 9)).save(rgb, icc_profile=b'fake-profile')
        bare = self.root / 'icc-turned.png'
        with Image.open(rgb) as a:
            t = a.transpose(Image.Transpose.ROTATE_270)
            t.info.pop('icc_profile', None)  # Pillow would otherwise carry the profile through
            t.save(bare)
        d2 = {**self.base, 'product_inputs': [{'path': 'icc.png', 'sha256': h(rgb), 'model_input': True, 'use': 'identity_material_only'}],
              'print_orientation_revision': gen.PRINT_R2,
              'print_orientation_reference': {'path': 'icc-turned.png', 'sha256': h(bare), 'source_sha256': h(rgb), 'rotation': 'clockwise_90'}}
        with self.assertRaisesRegex(ValueError, 'colour profile'):
            gen.print_reference(d2, self.root / 'contract.json', self.root)

    def test_turned_copy_with_an_exif_orientation_is_refused(self):
        from PIL import Image
        import hashlib
        extra, contract = turned_fixture(self.root)
        out = self.root / 'front-turned.png'
        with Image.open(out) as im:
            exif = Image.Exif()
            exif[274] = 6
            im.save(self.root / 'oriented.png', exif=exif)
        h = hashlib.sha256((self.root / 'oriented.png').read_bytes()).hexdigest()
        d = {**self.base, **extra, 'print_orientation_reference': {**extra['print_orientation_reference'], 'path': 'oriented.png', 'sha256': h}}
        with self.assertRaisesRegex(ValueError, 'EXIF orientation'):
            gen.print_reference(d, contract, self.root)

    def test_r2_limits(self):
        extra, contract = turned_fixture(self.root)
        cases = (({**self.base, **extra, **physical.phys(pose='inclined')}, 'turned in the frame'),
                 ({**self.base, **{k: v for k, v in extra.items() if k != 'print_orientation_reference'}}, 'needs print_orientation_reference'),
                 ({**self.base, **extra, 'print_orientation_revision': gen.PRINT}, 'requires print-orientation-r2'),
                 ({**self.base, 'print_orientation_reference': extra['print_orientation_reference']}, 'requires print-orientation-r2'),
                 ({**self.base, **extra, 'input_sheets': {}}, 'single-identity'))
        for d, message in cases:
            with self.subTest(message=message), self.assertRaisesRegex(ValueError, message):
                gen.validate_contract(d)
        d = {**self.base, **extra}
        inputs = [{'index': 1, 'use': 'identity_material_only', 'sha256': 'a' * 64}, {'index': 2, 'use': 'creative_style_only'},
                  {'index': 3, 'use': 'composition_guide_only'}]
        with self.assertRaisesRegex(ValueError, 'exactly one turned original'):
            gen.prompt(d, 'Exact perfume', inputs, framing_for(d))  # an r2 prompt never compiles without the turned input


class PrintOrientationRequestTests(unittest.TestCase):
    build = physical.PhysicalDirectionRequestTests.build

    def test_request_body_carries_marker_only_when_marked(self):
        body, prompt, rid, _ = self.build({**physical.phys(pose='inclined'), **TURN})
        self.assertEqual(body['print_orientation_revision'], gen.PRINT)
        self.assertIn('; logo/text rotate with bottle, never straightened.', prompt)
        old_body, old_prompt, old_rid, _ = self.build(physical.phys(pose='inclined'))
        self.assertNotIn('print_orientation_revision', old_body)
        self.assertNotIn('logo/text', old_prompt)
        self.assertNotEqual(rid, old_rid)

    def test_historical_compilers_reject_marker(self):
        d = {'job': 'j', 'role': 'studio', **TURN}
        with patch.object(request.direction, 'validate_scene_contract_r3', return_value=d), \
                patch.object(request, 'validate_necklace_role_palette'), patch.object(request, 'validate_scene_reference'), \
                patch.object(studio_set, 'validate'), patch.object(packaging_arrangement, 'check'), \
                self.assertRaisesRegex(ValueError, 'print_orientation_revision compiles only through primary-object'):
            request.build_request(Path('contract.json'))


if __name__ == '__main__':
    unittest.main()

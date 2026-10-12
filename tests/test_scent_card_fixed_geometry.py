import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
from scent_card_geometry import ImageRegenerationRequired, SIDE_LIST_LEFT, side_geometry, surround_zones, validate_template


class FixedGeometry(unittest.TestCase):
    def test_list_start_is_constant_while_blur_preserves_real_photo(self):
        first = side_geometry(1000, [100, 200, 400, 700])
        second = side_geometry(2000, [300, 400, 970, 1400])
        self.assertEqual(first['content_left_x']/1000, second['content_left_x']/2000)
        self.assertEqual(first['content_left_x']/1000, SIDE_LIST_LEFT)
        self.assertGreater(second['blur_start_x'], 970)
        self.assertGreaterEqual(second['blur_end_x']-second['blur_start_x'], 40)

    def test_fractional_bounds_use_integer_start_after_true_support(self):
        geometry = side_geometry(2000, [300,400,970.4,1400])
        self.assertIs(type(geometry['blur_start_x']), int)
        self.assertEqual(geometry['blur_start_x'], 972)
        self.assertGreater(geometry['blur_start_x'], 970.4)

    def test_native_ramp_boundary_and_hint_roundtrip(self):
        self.assertEqual(side_geometry(1086, [100,200,536.0,700])['blur_start_x'], 537)
        for right in (536.01,536.28):
            with self.assertRaises(ImageRegenerationRequired):
                side_geometry(1086, [100,200,right,700])
        for side in (1000,1086,1440):
            with self.assertRaises(ImageRegenerationRequired) as failure:
                side_geometry(side, [100,200,side*.6,700])
            hint=failure.exception.request['required_geometry_normalized']['protected_right_max']*side
            geometry=side_geometry(side, [100,200,hint,700])
            self.assertGreaterEqual(geometry['blur_end_x']-geometry['blur_start_x'],side*.02)

    def test_incompatible_photo_requests_repair_with_true_bounds(self):
        actual = [100, 200, 600, 700]
        with self.assertRaises(ImageRegenerationRequired) as failure:
            side_geometry(1000, actual)
        self.assertEqual(failure.exception.request['actual_bounds_normalized'], [.1,.2,.6,.7])
        self.assertEqual(actual, [100,200,600,700])

    def test_surround_widths_never_follow_bottle_size(self):
        first = surround_zones(1000, [400,300,600,700])
        second = surround_zones(2000, [650,500,1350,1500])
        self.assertEqual(first, second)
        for zone in ('left','right'):
            self.assertAlmostEqual(first[zone][2]-first[zone][0], 88.2)

    def test_surround_incompatible_source_is_typed(self):
        with self.assertRaises(ImageRegenerationRequired):
            surround_zones(1000, [250,300,750,700])

    def test_unknown_template_and_changed_inset_rejected(self):
        validate_template(None, .1)
        validate_template('fixed-r67', .065)
        with self.assertRaises(ValueError): validate_template('fixed-r68', .065)
        with self.assertRaises(ValueError): validate_template('fixed-r67', .05)


if __name__ == '__main__': unittest.main()

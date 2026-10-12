import sys
import unittest
from pathlib import Path
from PIL import Image, ImageDraw

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
from scent_card_blur import UniformCardInk, _uniform_forced_ink


class UniformInkTests(unittest.TestCase):
    def fixture(self, forced=None):
        canvas = Image.new('RGBA', (120, 80), '#e9c0cf')
        ImageDraw.Draw(canvas).rectangle((60, 0, 119, 79), fill='#27191e')
        painter = UniformCardInk(forced)
        for box in [(10, 10, 35, 35), (75, 10, 100, 35)]:
            mask = Image.new('L', canvas.size)
            ImageDraw.Draw(mask).rectangle(box, fill=255)
            painter.add(mask)
        return canvas, painter

    def test_opposite_backgrounds_keep_one_color_and_authentic_pixels(self):
        canvas, painter = self.fixture()
        original = canvas.copy()
        receipt = painter.paint(canvas)
        expected = (0, 0, 0, 255) if receipt['ink'] == '#000000' else (255, 255, 255, 255)
        self.assertEqual(canvas.getpixel((15, 15)), expected)
        self.assertEqual(canvas.getpixel((80, 15)), expected)
        self.assertEqual(canvas.getpixel((50, 60)), original.getpixel((50, 60)))
        self.assertEqual(canvas.getpixel((110, 60)), original.getpixel((110, 60)))
        self.assertEqual({record['ink'] for _, _, record in painter.marks}, {receipt['ink']})
        self.assertTrue(any(not record['raw']['passed'] for _, _, record in painter.marks))

    def test_selected_palette_color_applies_to_every_mark(self):
        for color in ('#000000', '#FFFFFF'):
            canvas, painter = self.fixture(_uniform_forced_ink({}, color))
            receipt = painter.paint(canvas)
            self.assertEqual(receipt['ink'], color)
            self.assertEqual({record['ink'] for _, _, record in painter.marks}, {color})

    def test_measurement_sees_final_artwork_without_prior_ink(self):
        canvas, painter = self.fixture('#FFFFFF')
        # A later reflection/artwork layer darkens the first glyph region.
        ImageDraw.Draw(canvas).rectangle((10, 10, 35, 35), fill='black')
        painter.paint(canvas)
        self.assertEqual(painter.marks[0][2]['raw']['minimum_ratio'], 21)

    def test_mixed_local_overrides_cannot_create_current_mixed_ink(self):
        with self.assertRaisesRegex(ValueError, 'uniform ink'):
            _uniform_forced_ink({'notes': {'rose': '#000000', 'musk': '#FFFFFF'}})
        self.assertEqual(_uniform_forced_ink({'notes': {'rose': '#FFFFFF'}}), '#FFFFFF')
        with self.assertRaisesRegex(ValueError, 'conflicts'):
            _uniform_forced_ink({'logo': '#FFFFFF'}, '#000000')


if __name__ == '__main__':
    unittest.main()

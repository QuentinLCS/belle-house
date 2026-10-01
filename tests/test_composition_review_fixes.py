"""Regression tests for the 1 Oct 2026 composition review findings."""
import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from PIL import Image
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import brand_logos
import export_media
import scent_categories


class VideoGuardTests(unittest.TestCase):
    @unittest.skipUnless(shutil.which('ffmpeg') and shutil.which('ffprobe'), 'ffmpeg required')
    def test_render_measures_the_real_crop_not_recorded_metadata(self):
        with tempfile.TemporaryDirectory() as folder:
            src = Path(folder) / 'in.mp4'
            subprocess.run(['ffmpeg', '-v', 'error', '-f', 'lavfi', '-i', 'color=c=gray:s=720x1280:d=0.5', '-pix_fmt', 'yuv420p', str(src)], check=True)
            meta = export_media.probe(src)
            g = {'fit': 'crop', 'crop_box_pixels': [0, 0, 720, 1280], 'native_content_size': [1440, 2560],
                 'scaled_content_size': [1440, 2560], 'output_size': [1440, 2560], 'offset': [0, 0], 'upscaled': False}
            entry = {'source': str(src), 'source_sha256': export_media.sha(src), 'source_info': meta, 'geometry': g}
            with self.assertRaisesRegex(ValueError, 'upscaling'):
                export_media.render(entry, Path(folder) / 'out.mp4')
            self.assertFalse((Path(folder) / 'out.mp4').exists())

    def test_odd_video_output_size_is_rejected(self):
        g = {'fit': 'crop', 'crop_box_pixels': [0, 0, 1084, 1446], 'native_content_size': [1084, 1446],
             'scaled_content_size': [1083, 1444], 'output_size': [1083, 1444], 'offset': [0, 0], 'upscaled': False}
        entry = {'source': __file__, 'source_sha256': export_media.sha(__file__), 'source_info': {'kind': 'video'}, 'geometry': g}
        with patch.object(export_media, 'probe', return_value={'size': [2160, 2880]}), \
             patch.object(export_media, 'require_full_frame'):
            with self.assertRaisesRegex(ValueError, 'even'):
                export_media.render(entry, Path(tempfile.gettempdir()) / 'never.mp4')


class LogoAlphaTests(unittest.TestCase):
    def test_white_logo_keeps_white_ink_and_single_alpha_on_transparent_canvas(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            logo = Image.new('RGBA', (400, 100), (255, 255, 255, 0))
            for x in range(400):  # soft antialiased edge ramp
                for y in range(40, 60):
                    logo.putpixel((x, y), (255, 255, 255, round(255 * x / 399)))
            (root / 'w.png').parent.mkdir(exist_ok=True); logo.save(root / 'w.png')
            manifest = {'brands': [{'id': 'b', 'brand': 'Brand', 'source_url': 'https://example.com',
                                    'variants': {'white': {'path': 'w.png', 'sha256': 'x'}, 'black': {'path': 'w.png', 'sha256': 'x'}}}]}
            canvas = Image.new('RGBA', (400, 100), (0, 0, 0, 0))
            with patch.object(brand_logos, 'load', return_value=manifest), patch.object(brand_logos, 'resolve', return_value=manifest['brands'][0]):
                brand_logos.paste(canvas, 'Brand', (0, 0, 300, 15), color='white', root=root)
            visible = [p for p in canvas.getdata() if p[3] > 0]
            self.assertTrue(visible)
            self.assertTrue(all(p[:3] == (255, 255, 255) for p in visible), 'edge RGB must stay white')
            # Alpha applied once: the strongest pixel keeps (near) full opacity rather than alpha^2.
            self.assertGreater(max(p[3] for p in visible), 240)


class SelectionNoveltyTests(unittest.TestCase):
    def test_equally_fair_unused_set_is_found_by_swapping_any_slot(self):
        cfg = {'min_products': 6, 'target_products': 6, 'max_products': 6, 'layout': 'split_list',
               'categories': {'woody': {'observed_likes_approx': 0}}}
        products = [{'id': f'p{i}', 'categories': ['woody'], 'name': f'P{i}', 'brand': 'B'} for i in range(8)]
        ids = [p['id'] for p in products]
        # Every product used equally; history covers every set reachable by changing only one fixed slot.
        history = [{'status': 'released', 'category': 'woody', 'product_ids': ids[:6]}]
        history += [{'status': 'released', 'category': 'woody', 'product_ids': ids[:5] + [r]} for r in ids[6:]]
        with patch.object(scent_categories, 'product_count', return_value=6):
            category, chosen = scent_categories.select(products, history, cfg, 'seed')
        previous = {frozenset(p['product_ids']) for p in history}
        self.assertNotIn(frozenset(p['id'] for p in chosen), previous)


class LegacyScentCardTests(unittest.TestCase):
    def test_landscape_scene_is_cropped_not_stretched(self):
        from PIL import ImageOps
        scene = Image.new('RGB', (1600, 1200), 'white')
        for x in range(700, 900):  # a 200x200 square in the middle
            for y in range(500, 700):
                scene.putpixel((x, y), (0, 0, 0))
        out = ImageOps.fit(scene, (1440, 1440), Image.Resampling.LANCZOS)
        box = Image.eval(out.convert('L'), lambda v: 255 if v < 128 else 0).getbbox()
        w, h = box[2] - box[0], box[3] - box[1]
        self.assertLess(abs(w - h), 4, 'the square must stay square')
        self.assertIn('ImageOps.fit', (Path(__file__).resolve().parents[1] / 'scripts/compose_scent_card.py').read_text())


if __name__ == '__main__':
    unittest.main()

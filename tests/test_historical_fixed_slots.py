"""Synthetic compatibility tests; no source or review approval is created."""
import json
import unittest
from pathlib import Path
from PIL import Image
import test_historical_logo_corrections as ordinary
import test_celebrity_logo_corrections as celebrity
import historical_logo_corrections as corrections
from fixed_logo_slots import ANCHORS, photo_logo_overlay
from layout_spacing import safe_bounds


class FixedSlotCompatibility(unittest.TestCase):
    def fixture(self, celebrity_card=False):
        cls = celebrity.CelebrityLogoTests if celebrity_card else ordinary.HistoricalLogoTests
        f = cls(); f.setUp(); self.addCleanup(f.doCleanups)
        return f

    def rewrite(self, f, descriptor, obj):
        p = Path(descriptor['path']); p.write_text(json.dumps(obj)); return f.pin(p)

    def move_ordinary(self, f, anchor, offset=0):
        mark = Image.new('RGBA', (60, 25), (0, 0, 0, 255))
        layer, placement = photo_logo_overlay(mark, (400, 400), 'square', anchor=anchor, preserve_exact_size=True)
        if offset:
            layer = Image.new('RGBA', (400, 400)); b = placement['visible_bounds']
            layer.paste(mark, (b[0]+offset, b[1]))
        overlay = f.out/'new-layer.png'; layer.save(overlay)
        frame = Image.open(f.e['source']['path']).convert('RGBA')
        Image.alpha_composite(frame, layer).convert('RGB').save(f.out/'new.png')
        f.e['output'] = f.pin(f.out/'new.png')
        m = json.loads(Path(f.e['new_manifest']['path']).read_text())
        m['exports'][0].update(overlay=f.pin(overlay), output_sha256=f.e['output']['sha256'], logo_placement=placement)
        f.e['new_manifest'] = self.rewrite(f, f.e['new_manifest'], m)
        review = json.loads(Path(f.e['independent_review']['path']).read_text())
        review.update(new_sha256=f.e['output']['sha256'], new_manifest_sha256=f.e['new_manifest']['sha256'])
        f.e['independent_review'] = self.rewrite(f, f.e['independent_review'], review)

    def test_all_six_ordinary_complete_pixel_replays(self):
        for anchor in ANCHORS:
            with self.subTest(anchor=anchor):
                f = self.fixture(); self.move_ordinary(f, anchor)
                self.assertEqual(corrections.validate_pixels(f.store, f.e), Path(f.e['output']['path']).resolve())

    def test_false_anchor_claim_rejects_one_pixel_offset(self):
        for anchor in ANCHORS:
            with self.subTest(anchor=anchor):
                f = self.fixture(); self.move_ordinary(f, anchor, offset=1)
                with self.assertRaisesRegex(ValueError, 'original logo pixels'):
                    corrections.validate_pixels(f.store, f.e)

    def test_ordinary_correct_pixels_wrong_receipt_bounds_rejected(self):
        f = self.fixture(); self.move_ordinary(f, 'bottom-center')
        m = json.loads(Path(f.e['new_manifest']['path']).read_text())
        m['exports'][0]['logo_placement']['visible_bounds'][0] += 1
        f.e['new_manifest'] = self.rewrite(f, f.e['new_manifest'], m)
        with self.assertRaisesRegex(ValueError, 'canonical bounds'):
            corrections.validate_pixels(f.store, f.e)

    def test_story_and_odd_center_geometry_preserves_exact_size(self):
        mark = Image.new('RGBA', (61, 27), (255, 255, 255, 255))
        for size, profile in [((1081, 1921), 'story'), ((1441, 1441), 'square')]:
            safe = safe_bounds(size, story=profile == 'story')
            for anchor in ANCHORS:
                layer, receipt = photo_logo_overlay(mark, size, profile, anchor=anchor, preserve_exact_size=True)
                x = safe[0] if anchor.endswith('left') else safe[2]-61 if anchor.endswith('right') else round((safe[0]+safe[2]-61)/2)
                y = safe[1] if anchor.startswith('top') else safe[3]-27
                self.assertEqual(receipt['visible_bounds'], [x, y, x+61, y+27])
                self.assertEqual(layer.crop((x, y, x+61, y+27)).tobytes(), mark.tobytes())

    def test_celebrity_existing_fixed_receipt_passes(self):
        f = self.fixture(True)
        self.assertEqual(corrections.validate_pixels(f.store, f.e), Path(f.e['output']['path']).resolve())

    def test_all_six_celebrity_complete_pixel_replays(self):
        for anchor in ANCHORS:
            with self.subTest(anchor=anchor):
                f = self.fixture(True); proof = f.e['celebrity_proof']
                logo = Image.open(proof['original_logo']['path']).convert('RGBA')
                mark = logo.crop(logo.getchannel('A').getbbox())
                moved, placement = photo_logo_overlay(mark, (400, 400), 'square', anchor=anchor, preserve_exact_size=True)
                clean = Image.open(proof['clean_overlay']['path']).convert('RGBA')
                overlay = Image.alpha_composite(clean, moved); overlay.save(f.out/'new-layer.png')
                frame = Image.open(f.e['source']['path']).convert('RGBA')
                Image.alpha_composite(frame, overlay).convert('RGB').save(f.out/'new.png')
                f.e['output'] = f.pin(f.out/'new.png')
                m = json.loads(Path(f.e['new_manifest']['path']).read_text())
                m['exports'][0].update(overlay=f.pin(f.out/'new-layer.png'), output_sha256=f.e['output']['sha256'], logo_placement=placement)
                f.e['new_manifest'] = self.rewrite(f, f.e['new_manifest'], m)
                layout = json.loads(Path(proof['new_layout']['path']).read_text()); row = layout['layouts'][0]
                row['bounds']['logo'] = placement['visible_bounds']; row['logo_relocation']['new_logo_bounds'] = placement['visible_bounds']
                row['overlay_sha256'] = m['exports'][0]['overlay']['sha256']
                proof['new_layout'] = self.rewrite(f, proof['new_layout'], layout)
                ep = json.loads(Path(proof['export_proof']['path']).read_text())
                ep.update(sha256=f.e['output']['sha256'], export_manifest_sha256=f.e['new_manifest']['sha256'], layout_receipt_sha256=proof['new_layout']['sha256'], new_overlay_sha256=row['overlay_sha256'])
                proof['export_proof'] = self.rewrite(f, proof['export_proof'], ep)
                r = json.loads(Path(f.e['independent_review']['path']).read_text())
                r.update(new_sha256=f.e['output']['sha256'], new_manifest_sha256=f.e['new_manifest']['sha256'], placement={'visible_bounds':placement['visible_bounds']})
                r['evidence']['actual_export_proof'] = proof['export_proof']
                f.e['independent_review'] = self.rewrite(f, f.e['independent_review'], r)
                corrections.validate_pixels(f.store, f.e)

    def test_celebrity_legacy_receipt_without_anchor_unchanged(self):
        f = self.fixture(True)
        m = json.loads(Path(f.e['new_manifest']['path']).read_text()); m['exports'][0].pop('logo_placement')
        # Update only hash references that authentically bind this synthetic manifest.
        f.e['new_manifest'] = self.rewrite(f, f.e['new_manifest'], m)
        proof = f.e['celebrity_proof']
        ep = json.loads(Path(proof['export_proof']['path']).read_text()); ep['export_manifest_sha256'] = f.e['new_manifest']['sha256']
        proof['export_proof'] = self.rewrite(f, proof['export_proof'], ep)
        r = json.loads(Path(f.e['independent_review']['path']).read_text())
        r['new_manifest_sha256'] = f.e['new_manifest']['sha256']; r['evidence']['actual_export_proof'] = proof['export_proof']
        f.e['independent_review'] = self.rewrite(f, f.e['independent_review'], r)
        corrections.validate_pixels(f.store, f.e)

    def test_celebrity_false_canonical_and_arbitrary_anchors_rejected(self):
        for anchor in ['bottom-center', 'free-middle', 'manual:new-position']:
            with self.subTest(anchor=anchor):
                f = self.fixture(True)
                m = json.loads(Path(f.e['new_manifest']['path']).read_text()); m['exports'][0]['logo_placement'] = {'anchor': anchor}
                f.e['new_manifest'] = self.rewrite(f, f.e['new_manifest'], m)
                with self.assertRaisesRegex(ValueError, 'canonical'):
                    corrections.validate_pixels(f.store, f.e)

import sys
import json
import tempfile
import unittest
from pathlib import Path
from PIL import Image, ImageDraw, ImageChops
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
import compose_image_set as compose
from export_media import image_crop_frame, sha

class PhotoLogoPlacementTests(unittest.TestCase):
    def mark(self):
        return Image.new('RGBA',(160,65),(0,0,0,255))

    def test_crossing_dark_packaging_edge_moves_logo_to_clear_right(self):
        photo=Image.new('RGB',(600,600),'#ded3c3')
        ImageDraw.Draw(photo).rectangle((65,30,90,160),fill='black')
        layer,r=compose.select_photo_logo(photo,self.mark(),'square')
        self.assertEqual(r['anchor'],'top-right')
        self.assertTrue(r['screen_passed'])
        self.assertFalse(r['candidates'][0]['contrast_native']['passed'])

    def test_tiny_dark_patch_is_not_hidden_by_bright_region_mean(self):
        photo=Image.new('RGB',(600,600),'white')
        ImageDraw.Draw(photo).rectangle((55,48,59,52),fill='black')
        _,r=compose.select_photo_logo(photo,self.mark(),'square',anchor='top-left')
        self.assertEqual(r['status'],'screen_passed_pending_visual_qa')
        self.assertTrue(r['explicit_anchor_fallback'])
        left=next(c for c in r['candidates'] if c['anchor']=='top-left')
        self.assertEqual(left['contrast_native']['minimum_ratio'],1)

    def test_smooth_product_exclusion_disqualifies_quiet_corner(self):
        _,r=compose.select_photo_logo(Image.new('RGB',(600,600),'white'),self.mark(),'square',
                                      exclusion_boxes=[[30,30,200,160]])
        self.assertEqual(r['anchor'],'bottom-right')
        self.assertTrue(r['candidates'][0]['background_noise']['passed'])
        self.assertTrue(r['candidates'][0]['exclusion_intersections'])

    def test_no_clear_corner_is_explicit_rework(self):
        _,r=compose.select_photo_logo(Image.new('RGB',(600,600),'black'),self.mark(),'square')
        self.assertEqual(r['status'],'needs_rework')
        self.assertFalse(r['screen_passed'])
        self.assertTrue(r['visual_review_required'])

    def test_texture_fails_even_when_black_ink_contrast_is_good(self):
        photo=Image.new('RGB',(600,600),'white');d=ImageDraw.Draw(photo)
        for x in range(25,150,8):d.rectangle((x,25,x+3,105),fill='#777777')
        _,r=compose.select_photo_logo(photo,self.mark(),'square')
        left=r['candidates'][0]
        self.assertTrue(left['contrast_native']['passed'])
        self.assertFalse(left['background_noise']['passed'])
        self.assertEqual(r['anchor'],'top-right')

    def test_clean_left_stays_stable_and_background_is_unchanged(self):
        photo=Image.new('RGB',(600,600),'#eeeeee');before=photo.copy()
        layer,r=compose.select_photo_logo(photo,self.mark(),'square')
        self.assertEqual(r['anchor'],'top-left')
        self.assertIsNone(ImageChops.difference(photo,before).getbbox())
        output=photo.convert('RGBA');output.alpha_composite(layer)
        delta=ImageChops.difference(output.convert('RGB'),photo)
        delta.paste((0,0,0),r['visible_bounds'])
        self.assertIsNone(delta.getbbox())

    def test_story_safe_area_and_fixed_size_remain(self):
        photo=Image.new('RGB',(600,1000),'white')
        _,r=compose.select_photo_logo(photo,self.mark(),'story')
        self.assertGreaterEqual(r['visible_bounds'][1],145)
        self.assertEqual(r['visible_bounds'][2]-r['visible_bounds'][0],96)
        self.assertEqual(r['safe_bounds'][0],39)

    def test_selector_uses_actual_crop_and_transforms_source_exclusions(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);source=root/'source.png';logo=root/'logo.png'
            photo=Image.new('RGB',(1000,600),'white')
            ImageDraw.Draw(photo).rectangle((450,30,490,140),fill='black')
            photo.save(source);self.mark().save(logo)
            g={'crop_box_pixels':[400,0,1000,600],'scaled_content_size':[600,600],
               'output_size':[600,600]}
            entry={'asset_id':'hero','profile':'square','source':str(source),
                   'source_sha256':sha(source),'source_info':{'size':[1000,600]},'geometry':g}
            assets=[{'id':'hero','logo_exclusion_boxes':[[.44,.04,.55,.3]]}]
            receipts=compose.prepare_photo_logos({'exports':[entry]},assets,logo,root)
            r=receipts[('hero','square')]
            self.assertEqual(r['anchor'],'bottom-right')
            self.assertEqual(r['geometry'],g)
            self.assertEqual(r['source_sha256'],sha(source))
            self.assertEqual(r['source_exclusion_boxes_pixels'][0],[440,24,550,180])
            self.assertTrue(r['candidates'][0]['exclusion_intersections'])
            # The un-cropped master has a clean top-left, so native-corner selection would be wrong.
            _,native=compose.select_photo_logo(photo,self.mark(),'square')
            self.assertEqual(native['anchor'],'top-left')

    def test_invalid_exclusions_fail_instead_of_ignoring_them(self):
        with self.assertRaises(ValueError):
            compose.select_photo_logo(Image.new('RGB',(600,600),'white'),self.mark(),'square',
                                      exclusion_boxes=[[0,0,float('nan'),20]])

if __name__=='__main__':unittest.main()

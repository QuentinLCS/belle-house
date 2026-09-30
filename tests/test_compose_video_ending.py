import sys
import unittest
import tempfile
from PIL import Image
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
from compose_video_ending import ending_timing,card

class EndingTimingTests(unittest.TestCase):
    def test_variant_is_smaller_close_and_centered_below_main_title(self):
        with tempfile.TemporaryDirectory() as folder:
            logo=Path(folder)/'logo.png';Image.new('RGBA',(90,40),'white').save(logo)
            for size in [(720,1280),(720,960),(720,900),(720,720)]:
                im=card(size,'SAUVAGE','DIOR',logo,'#233D4B',subtitle='EAU FORTE')
                l=im.info['identity_layout'];a=l['title_bounds'];b=l['subtitle_bounds']
                self.assertLess(l['subtitle_font_size'],l['title_font_size'])
                self.assertAlmostEqual(l['brand_to_identity_gap'],l['identity_to_store_gap'],delta=1)
                self.assertGreater(b[1],a[3])
                self.assertLessEqual(b[1]-a[3],l['title_font_size']*.3)
                self.assertAlmostEqual((b[0]+b[2])/2,size[0]/2,delta=1)
            l=card((720,1280),'BOIS D’ARGENT','DIOR',logo,'#233D4B').info['identity_layout']
            self.assertIsNone(l['subtitle_bounds'])
    def test_longer_card_preserves_motion_cutoff(self):
        duration,start=ending_timing(4.041667,2.4,.25,.8)
        self.assertAlmostEqual(start,4.041667-1.6)
        self.assertAlmostEqual(duration,4.841667)
        self.assertLess(duration,5)

    def test_limits_apply_to_export_not_just_generated_source(self):
        for values in [(7.3,2.4,.25,.8,'short'),(3,2.4,.25,.8,'short'),(30,3.3,.25,.8,'feature')]:
            with self.assertRaises(ValueError):ending_timing(*values)
        self.assertAlmostEqual(ending_timing(6,2.4,.25,.8,'short')[0],6.8)
        self.assertAlmostEqual(ending_timing(12,3.3,.25,.8,'feature')[0],12.8)

    def test_invalid_timing_and_visible_frozen_extension_rejected(self):
        for values in [(4,1,.25,2),(4,5,.25,.8),(4,2,2,.8),(4,2,.25,-1),(float('nan'),2,.25,.8)]:
            with self.assertRaises(ValueError):ending_timing(*values)

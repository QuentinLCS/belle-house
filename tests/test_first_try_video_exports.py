import sys,unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
from first_try_video_exports import crop_geometry
class GenuineAdvisoryVideoCrop(unittest.TestCase):
 def test_square_uses_real_focal_box_and_discloses_loss(self):
  bounds=[166,242,554,990];g=crop_geometry([720,1280],[720,720],bounds)
  self.assertEqual(g['crop_box_pixels'],[0,256,720,976]);self.assertEqual(g['recorded_subject_bounds_focal_only'],bounds)
  self.assertEqual(g['measured_subject_edge_loss_pixels'],{'left':0,'top':14,'right':0,'bottom':14});self.assertEqual(g['primary_containment'],'known_advisory_or_unreviewed')
 def test_story_preserves_full_native_frame(self):
  g=crop_geometry([720,1280],[720,1280],[214,357,530,1014]);self.assertEqual(g['crop_box_pixels'],[0,0,720,1280])
 def test_real_bounds_and_no_upscale_fail_closed(self):
  for size,target,bounds in [([720,1280],[720,720],[0,0,721,1000]),([720,1280],[1080,1080],None)]:
   with self.assertRaises(ValueError):crop_geometry(size,target,bounds)
if __name__=='__main__':unittest.main()

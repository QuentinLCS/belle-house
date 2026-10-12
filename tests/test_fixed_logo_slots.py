import unittest,tempfile
from pathlib import Path
from PIL import Image,ImageDraw,ImageChops
from fixed_logo_slots import ANCHORS,photo_logo_overlay,select_photo_logo,write_slot_review
class FixedLogoSlotsTests(unittest.TestCase):
 def mark(self,alpha=255):return Image.new('RGBA',(160,65),(0,0,0,alpha))
 def test_each_of_six_slots_can_win_by_real_contrast(self):
  for anchor in ANCHORS:
   with self.subTest(anchor=anchor):
    photo=Image.new('RGB',(600,600),'black');_,pos=photo_logo_overlay(self.mark(),photo.size,'square',anchor);b=pos['visible_bounds'];ImageDraw.Draw(photo).rectangle((b[0]-10,b[1]-10,b[2]+10,b[3]+10),fill='white');_,r=select_photo_logo(photo,self.mark(),'square');self.assertEqual(r['anchor'],anchor);self.assertTrue(r['screen_passed']);self.assertEqual(len(r['candidates']),6)
 def test_six_safe_slots_use_same_visible_size_and_story_inset(self):
  sizes=[]
  for anchor in ANCHORS:
   layer,r=photo_logo_overlay(self.mark(),(600,1000),'story',anchor);b=r['visible_bounds'];safe=r['safe_bounds'];self.assertEqual(layer.getchannel('A').getbbox(),tuple(b));self.assertGreaterEqual(b[0],safe[0]);self.assertGreaterEqual(b[1],safe[1]);self.assertLessEqual(b[2],safe[2]);self.assertLessEqual(b[3],safe[3]);sizes.append([b[2]-b[0],b[3]-b[1]])
   if anchor.endswith('center'):self.assertAlmostEqual((b[0]+b[2])/2,300,delta=.5)
   if anchor.startswith('bottom'):self.assertEqual(b[3],961)
  self.assertTrue(all(s==sizes[0] for s in sizes));self.assertEqual(sizes[0][0],96)
 def test_best_contrast_wins_even_if_top_left_passes(self):
  photo=Image.new('RGB',(600,600),'#cccccc');_,pos=photo_logo_overlay(self.mark(),photo.size,'square','bottom-center');b=pos['visible_bounds'];ImageDraw.Draw(photo).rectangle((b[0]-10,b[1]-10,b[2]+10,b[3]+10),fill='white');_,r=select_photo_logo(photo,self.mark(),'square');self.assertEqual(r['anchor'],'bottom-center');self.assertTrue(next(x for x in r['candidates'] if x['anchor']=='top-left')['screen_passed'])
 def test_all_excluded_stays_rework_and_exact_ties_stable(self):
  photo=Image.new('RGB',(600,600),'white');_,r=select_photo_logo(photo,self.mark(),'square',exclusion_boxes=[[0,0,600,600]]);self.assertEqual(r['status'],'needs_rework');self.assertFalse(any(c['screen_passed'] for c in r['candidates']));_,r=select_photo_logo(photo,self.mark(),'square');self.assertEqual(r['anchor'],'top-left')
 def test_weak_alpha_does_not_abort_or_fabricate_contrast(self):
  _,r=select_photo_logo(Image.new('RGB',(600,600),'white'),self.mark(100),'square');self.assertEqual(r['status'],'needs_rework');self.assertEqual(len(r['candidates']),6);self.assertTrue(all(c['contrast_360']['status']=='unavailable' for c in r['candidates']))
 def test_preview_is_separate_and_no_photo_pixels_mutated(self):
  photo=Image.new('RGB',(600,600),'white');before=photo.copy();layer,r=select_photo_logo(photo,self.mark(),'square');self.assertIsNone(ImageChops.difference(photo,before).getbbox())
  with tempfile.TemporaryDirectory() as d:
   p=write_slot_review(photo,self.mark(),'square',r,Path(d)/'review.jpg');self.assertEqual(Image.open(p).size,(1080,1100));self.assertIsNone(ImageChops.difference(photo,before).getbbox())
 def test_explicit_passing_slot_retained_but_failure_searches_fixed_slots(self):
  photo=Image.new('RGB',(600,600),'white');_,r=select_photo_logo(photo,self.mark(),'square',anchor='bottom-center');self.assertEqual(r['anchor'],'bottom-center');self.assertEqual(len(r['candidates']),6);self.assertFalse(r['explicit_anchor_fallback'])
 def test_presized_mark_keeps_exact_visible_geometry(self):
  mark=self.mark();_,r=photo_logo_overlay(mark,(1000,1000),'square','bottom-center',preserve_exact_size=True)
  self.assertEqual(r['visible_bounds'][2]-r['visible_bounds'][0],160);self.assertEqual(r['visible_bounds'][3]-r['visible_bounds'][1],65)
 def test_vanished_mobile_alpha_is_failure_not_exception(self):
  from unittest.mock import patch
  original=Image.Image.resize
  def resize(im,size,*args,**kwargs):
   if size[0]==360 and im.mode=='RGBA':return Image.new('RGBA',size)
   return original(im,size,*args,**kwargs)
  with patch.object(Image.Image,'resize',resize):
   _,r=select_photo_logo(Image.new('RGB',(600,600),'white'),self.mark(),'square')
   self.assertEqual(r['status'],'needs_rework');self.assertTrue(all(c['contrast_360']['error']=='All mobile logo alpha vanished' for c in r['candidates']))
if __name__=='__main__':unittest.main()

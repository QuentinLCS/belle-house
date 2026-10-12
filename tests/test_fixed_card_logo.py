import unittest
from PIL import Image,ImageDraw,ImageChops
from scent_card_blur import UniformCardInk
from fixed_card_logo import place_card_logo
from fixed_logo_slots import ANCHORS
class CardSlotsTests(unittest.TestCase):
 def test_presized_logo_and_all_actual_reserved_content(self):
  canvas=Image.new('RGBA',(600,600),'white');ink=UniformCardInk('#000000');mask=Image.new('L',canvas.size);ImageDraw.Draw(mask).rectangle((35,35,155,100),fill=255);ink.add(mask);mark=Image.new('RGBA',(90,30),(0,0,0,255));r,check,preview,actual=place_card_logo(canvas,ink,mark,protected_boxes=[[230,150,370,430]],art_boxes=[[400,30,570,130]])
  self.assertEqual(len(r['candidates']),6);self.assertEqual(len(r['reserved_content_boxes']),3);self.assertIn(r['anchor'],ANCHORS);self.assertEqual(r['visible_bounds'][2]-r['visible_bounds'][0],90);self.assertEqual(r['visible_bounds'][3]-r['visible_bounds'][1],30);self.assertNotIn(r['anchor'],['top-left','top-right']);self.assertTrue(r['screen_passed'])
  before=canvas.copy();ink.paint(canvas);delta=ImageChops.difference(canvas.convert('RGB'),before.convert('RGB'))
  for m,_,_ in ink.marks:delta.paste((0,0,0),m.getbbox())
  self.assertIsNone(delta.getbbox());self.assertEqual(r['ink'],'#000000')
 def test_global_color_applies_to_every_mark(self):
  canvas=Image.new('RGBA',(600,600),'black');ink=UniformCardInk();mask=Image.new('L',canvas.size);ImageDraw.Draw(mask).rectangle((200,200,240,230),fill=255);ink.add(mask);r,*_=place_card_logo(canvas,ink,Image.new('RGBA',(90,30),(0,0,0,255)));self.assertEqual(r['ink'],'#FFFFFF');receipt=ink.paint(canvas);self.assertEqual(receipt['ink'],'#FFFFFF');self.assertEqual(canvas.getpixel((220,220)),(255,255,255,255))
 def test_no_available_slot_stays_advisory_and_no_resize(self):
  canvas=Image.new('RGBA',(600,600),'white');ink=UniformCardInk('#000000');mask=Image.new('L',canvas.size);ImageDraw.Draw(mask).rectangle((200,200,240,230),fill=255);ink.add(mask);r,*_=place_card_logo(canvas,ink,Image.new('RGBA',(90,30),(0,0,0,255)),art_boxes=[[0,0,600,600]]);self.assertEqual(r['status'],'needs_rework');self.assertFalse(r['screen_passed']);self.assertEqual(r['visible_bounds'][2]-r['visible_bounds'][0],90)

class CelebritySlotsTests(unittest.TestCase):
 def test_optin_moves_only_logo_preserving_original_mark_and_other_geometry(self):
  import tempfile
  from pathlib import Path
  from unittest.mock import patch
  from PIL import ImageFont
  import compose_image_set as c
  with tempfile.TemporaryDirectory() as d:
   p=Path(d);Image.new('RGBA',(60,180),(150,100,30,255)).save(p/'bottle.png');Image.new('RGBA',(120,40),(255,255,255,255)).save(p/'logo.png')
   layout={'bottle':[.8,.3,.12,.4],'logo':[.06,.87,.15],'person':[.06,.62,.6,.05],'perfume':[.06,.7,.6,.03],'brand':[.06,.76,.6,.02]};spec={'person':'Person','perfume':'Perfume','brand':'Dior','layouts':{'square':layout}};frame={'image':Image.new('RGBA',(1440,1440),(70,120,160,255)),'source_sha256':'a'*64,'geometry':{'crop_box_pixels':[0,0,1440,1440]},'protected_bounds':[500,100,750,550]}
   def brand(canvas,value,box,ink,align):
    x,y,w,h=box;bounds=[round(x),round(y),round(x+w*.4),round(y+h)];ImageDraw.Draw(canvas).rectangle(bounds,fill=ink);return {'bounds':bounds}
   with patch.object(c,'font',side_effect=lambda size,**kw:ImageFont.load_default(size=round(size))),patch.object(c.brand_logos,'paste',side_effect=brand):
    old=c.celebrity_overlay(spec,'square',p/'bottle.png',p/'logo.png',p/'old.png',frame)
    new=c.celebrity_overlay({**spec,'logo_placement_revision':'six-fixed-slots-r1'},'square',p/'bottle.png',p/'logo.png',p/'new.png',frame)
   self.assertEqual({k:v for k,v in old['bounds'].items() if k!='logo'},{k:v for k,v in new['bounds'].items() if k!='logo'});self.assertEqual(old['content_scale'],new['content_scale']);a=old['bounds']['logo'];b=new['bounds']['logo'];self.assertEqual([a[2]-a[0],a[3]-a[1]],[b[2]-b[0],b[3]-b[1]]);self.assertIn(new['logo_placement']['anchor'],ANCHORS)
   with Image.open(p/'old.png') as x,Image.open(p/'new.png') as y:
    delta=ImageChops.difference(x.convert('RGB'),y.convert('RGB'));delta.paste((0,0,0),a);delta.paste((0,0,0),b);self.assertIsNone(delta.getbbox())

if __name__=='__main__':unittest.main()

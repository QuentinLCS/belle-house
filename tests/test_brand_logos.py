import json,sys,tempfile,shutil,unittest
from pathlib import Path
from PIL import Image
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
import brand_logos as bl
class BrandLogoTests(unittest.TestCase):
 def test_aliases_resolve_one_brand_and_unknown_never_falls_back_to_font(self):
  self.assertEqual(bl.resolve('MFK')['id'],bl.resolve('Maison Francis Kurkdjian')['id'])
  self.assertEqual(bl.resolve('Dolce & Gabbana')['id'],bl.resolve('Dolce&Gabbana')['id'])
  with self.assertRaises(ValueError):bl.resolve('Unknown perfume company')
 def test_transparency_and_aspect_ratio_on_dark_background(self):
  canvas=Image.new('RGBA',(600,300),'#112233');r=bl.paste(canvas,'Dior',(100,40,400,150),'#FFFFFF');x,y,right,bottom=r['bounds']
  self.assertEqual(canvas.getpixel((0,0)),(17,34,51,255))
  source=bl.resolve('Dior')['variants']['white']['size']
  self.assertAlmostEqual((right-x)/(bottom-y),source[0]/source[1],delta=.05)
  self.assertEqual(r['variant'],'white')
 def test_tampered_logo_blocks_reuse(self):
  with tempfile.TemporaryDirectory() as tmp:
   root=Path(tmp);(root/'data/state').mkdir(parents=True);shutil.copytree(bl.ROOT/'assets/brand-logos',root/'assets/brand-logos');shutil.copy(bl.ROOT/bl.MANIFEST,root/bl.MANIFEST)
   b=bl.resolve('Dior',root);(root/b['variants']['black']['path']).write_bytes(b'bad')
   with self.assertRaises(ValueError):bl.resolve('Dior',root)
 def test_separate_brand_from_concentration(self):
  self.assertEqual(bl.split_label('DIOR · EAU DE PARFUM'),('Dior','EAU DE PARFUM'))
  with self.assertRaises(ValueError):bl.split_label('Diorish · EdP')

class ContrastAndSizingTests(unittest.TestCase):
 def test_optical_policy_records_visible_ink_and_respects_slot(self):
  canvas=Image.new('RGBA',(800,300),'white')
  for brand in ('Chanel','Dior','Creed','Vilhelm Parfumerie'):
   r=bl.paste(canvas,brand,(10,10,300,40))
   self.assertEqual(r['sizing']['mode'],'visible-ink-area-r1')
   self.assertGreater(r['sizing']['actual_ink_area'],0)
   x,y,right,bottom=r['bounds'];self.assertTrue(10<=x<right<=310 and 10<=y<bottom<=50)
 def test_theme_band_contrast_across_catalog(self):
  from collection_style import gradient_background,theme_band_style
  cfg=json.loads((bl.ROOT/'config/workflow.json').read_text())['category_roundups']
  for category in cfg['categories'].values():
   im=gradient_background((144,144),category,cfg)
   style=theme_band_style(im,(48,50,96,56),category)
   self.assertGreaterEqual(style['text_contrast'],4.5)
   self.assertGreaterEqual(style['gradient_contrast'],3)

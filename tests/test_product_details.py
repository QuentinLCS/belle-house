import copy,json,sys,tempfile,unittest
from pathlib import Path
from unittest.mock import patch
from PIL import Image
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
import product_details as details
import product_types
import compose_image_set as compositor
import scent_card_blur as blur
import scent_card_surround as surround
import scent_card_variants as variants

class ProductDetails(unittest.TestCase):
 def setUp(self):
  self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup);self.root=Path(self.tmp.name).resolve()
  Image.new('RGB',(120,100),'#67452A').save(self.root/'reference.png')
  product={'product_type':'handbag','name':'Fixture bag','references':[{'id':'official','url':'https://example.com/bag','creator':'Fixture owner','permitted_use':'user_supplied','rights_evidence':'Test owner permits fixture crop','path':'reference.png','sha256':details.sha(self.root/'reference.png'),'views':['front','back','side','detail']}], 'identity':{k:{'value':'Verified '+k,'reference_ids':['official']} for k in product_types.IDENTITY_FIELDS}}
  for field,value in [('material','Da bê mềm'),('handles','Quai cầm bằng da')]:
   product['identity'][field].update(value_vi=value,translation_review={'source_value':product['identity'][field]['value'],'value_vi':value,'reviewer':'fixture-translator','checked_at':'2026-10-03T12:00:00Z','independent_review':True})
  self.write('product.json',product)
  self.spec={'revision':details.REVISION,'product_type':'handbag','card_kind':'product_details','product_key':'fixture-bag','product':{'path':'product.json','sha256':details.sha(self.root/'product.json')},'palette':{'logo_color':'#000000'},'groups':[{'label_vi':'CHẤT LIỆU','facts':[{'id':'material','identity_field':'material','label_vi':'Da bê mềm','reference_ids':['official'],'illustration':{'reference_id':'official','box':[10,10,70,70]}}]},{'label_vi':'THIẾT KẾ','facts':[{'id':'handle','identity_field':'handles','label_vi':'Quai cầm bằng da','reference_ids':['official']}]}]}
  self.write('details.json',self.spec);self.compiled=details.compile_spec(self.root/'details.json',self.root/'compiled',self.root);self.notes=json.loads(self.compiled.read_text())
  self.patch=patch.object(compositor,'ROOT',self.root);self.patch.start();self.addCleanup(self.patch.stop)
  Image.new('RGB',(1440,1440),'#eeeeee').save(self.root/'scene.png');Image.new('RGBA',(160,64),'black').save(self.root/'logo.png');self.write('receipt.json',{})
 def write(self,path,obj):
  (self.root/path).write_text(json.dumps(obj,ensure_ascii=False))
 def test_reference_crop_pixels_and_text_only_facts(self):
  details.validate_renderer(self.notes['layers'],self.notes['descriptions'],self.root)
  with Image.open(self.root/'compiled/material.png') as im,Image.open(self.root/'reference.png') as original:
   self.assertEqual(im.tobytes(),original.convert('RGBA').crop((10,10,70,70)).tobytes())
  self.assertEqual(self.notes['layers'][1]['notes'][0]['illustration_kind'],'text_only')
 def test_reference_only_cannot_be_reused(self):
  product=json.loads((self.root/'product.json').read_text());product['references'][0]['permitted_use']='reference_only';self.write('product.json',product);self.spec['product']['sha256']=details.sha(self.root/'product.json');self.write('details.json',self.spec)
  with self.assertRaisesRegex(ValueError,'Reference-only'):details.load_spec(self.root/'details.json',self.root)
 def test_unknown_fact_and_tampered_copy_rejected(self):
  self.spec['groups'][0]['facts'][0]['identity_field']='scent_notes';self.write('details.json',self.spec)
  with self.assertRaisesRegex(ValueError,'Unsupported'):details.load_spec(self.root/'details.json',self.root)
 def test_referenced_fact_cannot_introduce_unreviewed_claim(self):
  self.spec['groups'][0]['facts'][0]['label_vi']='Giảm giá 50%';self.write('details.json',self.spec)
  with self.assertRaisesRegex(ValueError,'reviewed translation'):details.load_spec(self.root/'details.json',self.root)
 def test_exact_fact_copy_cannot_drift(self):
  notes=copy.deepcopy(self.notes);notes['layers'][0]['notes'][0]['label']='Da cá sấu'
  with self.assertRaisesRegex(ValueError,'copy changed'):details.validate_renderer(notes['layers'],notes['descriptions'],self.root)
 @patch.object(details,'validate_source_identity')
 def test_both_layouts_render_and_text_only_has_no_icon_gap(self,mock_source_identity):
  n=self.notes;scene=self.root/'scene.png';logo=self.root/'logo.png'
  evidence={'source':{'crop':[0,0,1440,1440],'protected_box':[100,400,500,1000]},'scene':{'size':[1440,1440]},'card_scene_sha256':'fixture'}
  with patch.object(blur,'_background',return_value=(Image.open(scene).convert('RGB'),evidence,187.2)):
   record=blur.render(scene,logo,n['layers'],(1440,1440),self.root/'blur.png',n['title'],n['subtitle'],n['palette'],descriptions=n['descriptions'],extension_path=self.root/'receipt.json',edge_padding_ratio=.065,layout_template='fixed-r67')
  self.assertEqual(record['text_ink'],'#000000');self.assertTrue(all(h['ink']=='#000000' for h in record['group_headings']));self.assertEqual(record['panel_split_normalized'],.5);self.assertEqual(record['card_kind'],'product_details');self.assertNotIn('sensory_descriptions',record)
  plain=next(p for p in record['notes'] if p['id']=='handle');self.assertIsNone(plain['icon_box']);self.assertIsNone(plain['reflection_box'])
  spec={'job':'fixture','variant':'context','source_asset_id':'fixture-hero','source_role':'hero','source':{'path':str(scene),'sha256':details.sha(scene)},'source_receipt':str(self.root/'receipt.json'),'notes_spec':str(self.compiled),'logo':str(logo),'output_dir':str(self.root/'surround'),'edge_padding_ratio':.065,**details.metadata(self.root/'details.json',self.spec,self.root)}
  self.write('surround.json',spec);evidence={k:spec[k] for k in ['job','variant','source_asset_id','source_role']};evidence.update(native_subject_box=[560,380,880,1100],native_protected_box=[550,370,890,1110],card_scene_sha256='fixture',source_receipt_path=str(self.root/'receipt.json'),source_receipt_sha256=details.sha(self.root/'receipt.json'))
  with patch.object(surround,'verify_source',return_value=(Image.open(scene).convert('RGB'),evidence)):
   output=surround.render(self.root/'surround.json')
  receipt=json.loads((output.parent.parent/'notes-layouts.json').read_text())[0]
  self.assertEqual(receipt['text_ink'],'#000000');self.assertTrue(all(h['ink']=='#000000' for h in receipt['group_headings']));self.assertEqual(receipt['card_kind'],'product_details');self.assertNotIn('scent_key',receipt);self.assertEqual(receipt['note_count'],2)
  self.assertTrue((self.root/'blur.png').exists());self.assertTrue(output.exists());self.assertTrue((output.parent/'square-360.png').exists())
 def manifest(self):
  entries=[];meta=details.metadata(self.root/'details.json',self.spec,self.root)
  for role in ['hero','studio','extra','studio_alt']:
   for design in [variants.DESIGN,variants.SURROUND]:
    key='extension_receipt' if design==variants.DESIGN else 'source_receipt'
    entries.append({**meta,'variant':role.replace('_','-'),'asset_id':role+design,'format_family':role+design,'source_asset_id':role,'source_photo_role':role,'source_path':'scene.png','master_sha256':details.sha(self.root/'scene.png'),'layout_design':design,'notes_spec':str(self.compiled.relative_to(self.root)),'notes_spec_sha256':details.sha(self.compiled),key:'receipt.json',key+'_sha256':details.sha(self.root/'receipt.json')})
  return {'revision':variants.DUAL_REVISION,'design':variants.DUAL_DESIGN,'layouts':[variants.DESIGN,variants.SURROUND],'job':'fixture','variants':entries}
 def test_other_valid_bag_identity_cannot_supply_card_facts(self):
  original=json.loads((self.root/'product.json').read_text())
  second=copy.deepcopy(original);second['identity']['model']['value']='Another verified model'
  self.write('product-b.json',second);other=copy.deepcopy(self.spec);other['product']={'path':'product-b.json','sha256':details.sha(self.root/'product-b.json')};self.write('details-b.json',other)
  details.load_spec(self.root/'details-b.json',self.root)
  self.write('binding.json',{'fixture':True});evidence={'original_binding':{'path':'binding.json','sha256':details.sha(self.root/'binding.json')}}
  with patch('image_request.verify_chain',return_value={'contract':{'product_type':'handbag','handbag_identity':original}}):
   with self.assertRaisesRegex(ValueError,'identity differs'):details.validate_source_identity(details.metadata(self.root/'details-b.json',other,self.root),evidence,self.root/'scene.png',self.root)
 def test_manifest_all_four_photos_both_layouts_without_scent_identity(self):
  manifest=self.manifest();self.write('manifest.json',manifest);loaded=variants.load_manifest(self.root/'manifest.json');self.assertEqual(len(loaded['variants']),8)
  selected=[{'role':role,'master_sha256':details.sha(self.root/'scene.png')} for role in ['hero','detail','extra','studio_alt']]
  self.assertEqual(variants.selected_photo_coverage(loaded,selected),[])
  manifest['variants'][0]['product_key']='other-bag';self.write('manifest.json',manifest)
  with self.assertRaisesRegex(ValueError,'metadata differs'):variants.load_manifest(self.root/'manifest.json')

if __name__=='__main__':unittest.main()

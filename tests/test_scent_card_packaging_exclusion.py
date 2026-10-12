import copy,sys,unittest,tempfile
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
from scent_card_surround import overlay_exclusion_box

class PackagingExclusionTests(unittest.TestCase):
 def setUp(self):
  self.e={'master_sha256':'native','native_subject_box':[40,20,70,80],'native_protected_box':[10,10,80,90],'original_binding':{'path':'bound.json'}}
  self.s={'job':'job','protect_packaging':True}
  import export_media
  temp=tempfile.TemporaryDirectory();self.addCleanup(temp.cleanup);root=Path(temp.name);ref=root/'box.jpg';ref.write_bytes(b'authentic-box-fixture')
  p=patch.object(export_media,'ROOT',root);p.start();self.addCleanup(p.stop)
  self.chain={'job':'job','role':'studio_alt','contract_path':str(root/'contract.json'),'contract':{'product_type':'perfume','product_inputs':[{'path':str(ref),'sha256':export_media.sha(ref),'model_input':True}], 'packaging_evidence':{'required':True,'role':'matching_closed_retail_box','independent_actual_box_and_bottle_review_required':True,'reference':{'path':str(ref),'sha256':export_media.sha(ref),'creator':'test','permitted_use':'reference','source_url':'https://example.test/box'}}}}
 def test_legacy_uses_original_bottle_geometry(self):
  with patch('image_request.verify_chain') as verify:
   self.assertEqual(overlay_exclusion_box({},self.e,Path('.')),self.e['native_subject_box']);verify.assert_not_called()
 def test_box_uses_union_without_mutating_product_bounds(self):
  original=copy.deepcopy(self.e)
  with patch('image_request.verify_chain',return_value=self.chain) as verify:
   self.assertEqual(overlay_exclusion_box(self.s,self.e,Path('.')),self.e['native_protected_box'])
   verify.assert_called_once_with('bound.json',root=Path('.'),expected_master_sha256='native')
  self.assertEqual(self.e,original)
 def test_all_observed_authenticated_package_roles_and_unknown_rejected(self):
  for role in ['matching_closed_retail_box','matching_retail_box','matching_reference_supported_split_cylinder_package']:
   self.chain['contract']['packaging_evidence']['role']=role
   with patch('image_request.verify_chain',return_value=self.chain):
    self.assertEqual(overlay_exclusion_box(self.s,self.e,Path('.')),self.e['native_protected_box'])
  self.chain['contract']['packaging_evidence']['role']='unknown_package'
  with patch('image_request.verify_chain',return_value=self.chain),self.assertRaises(ValueError):overlay_exclusion_box(self.s,self.e,Path('.'))
 def test_reject_mismatched_or_generic_chain(self):
  for chain in [{**self.chain,'job':'wrong'},{**self.chain,'role':'extra'},{**self.chain,'contract':{}}]:
   with patch('image_request.verify_chain',return_value=chain),self.assertRaises(ValueError):overlay_exclusion_box(self.s,self.e,Path('.'))
 def test_offset_carton_does_not_move_centered_bottle(self):
  from scent_card_surround import plan_layout
  layers=[{'label':'Notes','notes':[{'id':'a','label':'Rose','png':'unused.png'}]}]
  from PIL import Image
  with patch('scent_card_surround._scaled_icon',return_value=Image.new('RGBA',(30,30))):
   plan,resolved,zones=plan_layout(layers,(1000,1000),[400,250,600,700],native_exclusion_box=[250,200,650,750])
  self.assertEqual(zones['left'][2],82)
  with self.assertRaisesRegex(ValueError,'centered'):
   plan_layout(layers,(1000,1000),[500,250,700,700],native_exclusion_box=[250,200,700,750])
 def test_reject_missing_binding_or_union(self):
  with self.assertRaises(ValueError):overlay_exclusion_box(self.s,{**self.e,'original_binding':None},Path('.'))
  with patch('image_request.verify_chain',return_value=self.chain),self.assertRaises(ValueError):overlay_exclusion_box(self.s,{**self.e,'native_protected_box':[50,20,80,90]},Path('.'))
if __name__=='__main__':unittest.main()

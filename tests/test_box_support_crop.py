import copy,json,sys,tempfile,unittest
from pathlib import Path
from unittest.mock import patch
from PIL import Image
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
import export_media as export
from box_support_crop import validate

class BoxSupportCropTests(unittest.TestCase):
 def setUp(self):
  t=tempfile.TemporaryDirectory();self.addCleanup(t.cleanup);self.root=Path(t.name).resolve()
  p=patch.object(export,'ROOT',self.root);p.start();self.addCleanup(p.stop)
  self.cfg={'desktop_delivery':{'advisory_visual_qa':{'enabled':True,'authorization_basis':'User permits ordinary context crop with explicit defects'}}};self.write('config/workflow.json',self.cfg)
  self.source=self.root/'source.png';Image.new('RGB',(1447,1087),'#abcded').save(self.source)
  ref=self.root/'box.jpg';ref.write_bytes(b'authentic retail carton reference');binding=self.root/'binding.json';binding.write_text('{}')
  self.chain={'job':'job','role':'studio_alt','master_sha256':export.sha(self.source),'contract_path':str(self.root/'contract.json'),'contract':{'product_type':'perfume','product_inputs':[{'path':str(ref),'sha256':export.sha(ref),'model_input':True}],'packaging_evidence':{'required':True,'role':'matching_closed_retail_box','independent_actual_box_and_bottle_review_required':True,'reference':{'path':str(ref),'sha256':export.sha(ref),'creator':'retailer','permitted_use':'reference','source_url':'https://example.test/box'}}}}
  p=patch('image_request.verify_chain',return_value=self.chain);p.start();self.addCleanup(p.stop)
  self.report={'job':'job','role':'studio_alt','master':str(self.source),'master_sha256':export.sha(self.source),'source_size':[1447,1087],'subject_box_native':[645,242,1010,925],'packaging_box_native':[345,214,727,834],'protected_box_native':[0,214,1447,1087],'independent_review':True,'reviewer':'independent test fixture','checked_at':'2026-10-03T12:00:00+00:00','native_support_clipping':['left','right','bottom'],'full_hidden_support_bounds':None}
  self.mp=self.write('measurement.json',self.report)
  norm=lambda b:[v/[1447,1087][i%2] for i,v in enumerate(b)]
  self.item={'id':'studio_alt','source':str(self.source),'expected_sha256':export.sha(self.source),'generation_binding':str(binding),'campaign_image_role':'studio_alt','center_protected_union':True,'allow_peripheral_crop':True,'bottle_scale_policy':{'revision':'bottle-scale-r1'},'subject_box':norm(self.report['subject_box_native']),'protected_box':norm(self.report['protected_box_native']),'box_support_crop':{'revision':'box-support-crop-r1','measurement_report':{'path':str(self.mp),'sha256':export.sha(self.mp)}},'profiles':['square'],'fit':'crop'}
  self.meta={'kind':'image','size':[1447,1087]}
 def write(self,path,value):
  p=self.root/path;p.parent.mkdir(parents=True,exist_ok=True);p.write_text(json.dumps(value));return p
 def plan(self,item=None):
  p=self.write('spec.json',{'output_dir':str(self.root/'out'),'assets':[item or self.item]});return export.build_plan(p)
 def test_optional_support_clip_keeps_original_measurement_and_whole_product(self):
  original=self.mp.read_bytes();entry=self.plan()['exports'][0];g=entry['geometry'];export.render(entry,self.root/'render.png')
  self.assertEqual(self.mp.read_bytes(),original)
  self.assertEqual(g['peripheral_crop']['original_arrangement_box'],self.item['protected_box'])
  self.assertTrue(g['peripheral_crop']['arrangement_trimmed']);self.assertTrue(g['peripheral_crop']['clipped_support_edges'])
  self.assertEqual([round(v) for v in g['peripheral_crop']['product_packaging_union_pixels']],[345,214,1010,925])
  self.assertFalse(export.clipped_subject_edges(g['crop_box_pixels'],self.report['subject_box_native']))
  self.assertFalse(export.clipped_subject_edges(g['crop_box_pixels'],self.report['packaging_box_native']))
  self.assertEqual(entry['box_support_crop_spec']['protected_box'],self.item['protected_box'])
  self.assertIn('bottle_scale_measurement',entry)
 def test_default_strict_and_narrow_story_still_fail(self):
  item=copy.deepcopy(self.item);item.pop('box_support_crop');item['allow_peripheral_crop']=False
  with self.assertRaisesRegex(ValueError,'protected content'):self.plan(item)
  item=copy.deepcopy(self.item);item['profiles']=['story']
  with self.assertRaisesRegex(ValueError,'protected content'):self.plan(item)
 def test_scope_and_measurement_tampering_fail(self):
  for change in [{'campaign_image_role':'extra'},{'allow_subject_crop_advisory':True},{'protected_box':[.2,.2,.9,.9]},{'subject_box':[.4,.3,.6,.8]},{'center_protected_union':False}]:
   with self.subTest(change=change),self.assertRaises(ValueError):validate({**self.item,**change},self.chain,self.source,self.meta,self.root)
  with self.assertRaises(ValueError):validate(self.item,self.chain,self.source,{'kind':'video','size':[1447,1087]},self.root)
  self.report['packaging_box_native'][2]-=50;self.write('measurement.json',self.report)
  with self.assertRaisesRegex(ValueError,'measurement bytes'):self.plan()
 def test_policy_off_rejects_build_and_replay(self):
  entry=self.plan()['exports'][0];self.cfg['desktop_delivery']['advisory_visual_qa']['enabled']=False;self.write('config/workflow.json',self.cfg)
  with self.assertRaisesRegex(ValueError,'authorization'):self.plan()
  with self.assertRaisesRegex(ValueError,'authorization'):export.render(entry,self.root/'bad.png')
 def test_replay_rejects_clipped_carton_and_unmeasured_union(self):
  entry=self.plan()['exports'][0];entry['geometry']['crop_box_pixels'][0]+=200
  with self.assertRaisesRegex(ValueError,'geometry changed'):export.render(entry,self.root/'bad.png')
  entry=self.plan()['exports'][0];entry['box_support_crop_spec']['protected_box'][0]=.1
  with self.assertRaisesRegex(ValueError,'original support'):export.render(entry,self.root/'bad.png')
 def test_independent_identity_fields_required(self):
  for key,value in [('independent_review',False),('reviewer',''),('checked_at','2026-10-03'),('role','extra'),('job','different'),('source_size',[1448,1086])]:
   report={**self.report,key:value};self.write('measurement.json',report);item=copy.deepcopy(self.item);item['box_support_crop']['measurement_report']['sha256']=export.sha(self.mp)
   with self.subTest(key=key),self.assertRaises(ValueError):self.plan(item)

if __name__=='__main__':unittest.main()

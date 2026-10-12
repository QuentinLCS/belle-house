import hashlib,json,sys,tempfile,unittest
from unittest.mock import patch
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
from fourth_packaging_fallback import validate
from fourth_closed_box_qa import validate_preparation
class FallbackTests(unittest.TestCase):
 def setUp(self):
  self.tmp=tempfile.TemporaryDirectory();self.root=Path(self.tmp.name)
  def pin(name,body):
   p=self.root/name;p.write_bytes(body if isinstance(body,bytes) else json.dumps(body).encode());return {'path':name,'sha256':hashlib.sha256(p.read_bytes()).hexdigest()}
  self.pin=pin;bottle=pin('bottle.jpg',b'authentic');candidate=pin('candidate.jpg',b'wrong box')
  self.intake={'job':'job','size':'200mL','concentration':'EDP','edition':'current','checked_at':'2026-10-05T00:00:00+00:00','status':'no_authenticated_exact_closed_retail_box_found','usable_closed_originals':[],'widened_search':{'channels':['retail stores','forums','social instagram'],'queries':['exact variant box']},'visually_reviewed_candidates':[{**candidate,'status':'visually_reviewed','disposition':'rejected_wrong_size','observation':'Actual original clearly wrong size','source_url':'https://store.example/item','creator':'store','permitted_use':'reference_only'}],'blocked_leads':[{'status':'403'}]}
  self.report={'revision':'fourth-packaging-research-r1','job':'job','product':'Exact Perfume EDP 200ml','outcome':'unavailable','independent_review':True,'reviewer':'independent Codex','checked_at':'2026-10-05T00:00:00+00:00','observation':'Broader search found no usable authenticated closed exact retail box.','exact_variant':'Exact original EDP','size':'200mL','concentration':'EDP','edition':'current','source_context_fingerprint':'context','bottle_reference':bottle,'intake':pin('intake.json',self.intake)}
  self.contract={'job':'job','product':self.report['product'],'role':'studio_alt','packaging_visible':False,'packaging_fallback_identity':{k:self.report[k] for k in ['exact_variant','size','concentration','edition']},'packaging_evidence':{'packaging_state':'unavailable_box_free','bottle_position':'box_free','source_context_fingerprint':'context','packaging_research':pin('report.json',self.report)},'product_inputs':[{**bottle,'model_input':True}]}
  self.policy={'enforce':True,'revision':'fourth-closed-box-r1','box_free_when_unavailable':{'enabled':True,'authorization_basis':'User explicit fallback'}}
 def tearDown(self):self.tmp.cleanup()
 def refresh(self):
  self.report['intake']=self.pin('intake.json',self.intake);self.contract['packaging_evidence']['packaging_research']=self.pin('report.json',self.report)
 def check(self):return validate(self.root,self.root/'contract.json',self.contract,self.policy)
 def test_valid_mixed_blocked_and_inspected(self):
  self.assertEqual(len(self.check()['unresolved_leads']),1);validate_preparation(self.root,self.root/'contract.json',self.contract,self.policy)
 def test_negative_boundaries(self):
  mutations=[lambda:self.policy['box_free_when_unavailable'].update(enabled=False),lambda:self.policy['box_free_when_unavailable'].update(authorization_basis=''),lambda:self.contract.update(role='studio_fifth'),lambda:self.contract.update(product_type='handbag'),lambda:self.contract.update(packaging_visible=True),lambda:self.report.update(job='other'),lambda:self.report.update(size='100mL'),lambda:self.report.update(checked_at='2026-10-05'),lambda:self.intake.update(usable_closed_originals=[{'found':True}]),lambda:self.intake.update(visually_reviewed_candidates=[]),lambda:self.intake['widened_search'].update(channels=['stores']),lambda:self.intake['visually_reviewed_candidates'][0].update(status='uninspected'),lambda:self.intake['visually_reviewed_candidates'][0].update(disposition='usable'),lambda:self.contract['product_inputs'][0].update(model_input=False),lambda:self.contract['packaging_evidence'].update(source_context_fingerprint='stale')]
  for i,mut in enumerate(mutations):
   with self.subTest(i=i):
    self.tearDown();self.setUp();mut();self.refresh()
    with self.assertRaises(ValueError):self.check()
 def test_exact_native_qa_and_live_policy(self):
  self.report['raw_search_receipts']=[self.pin('search1.json',{'actual':'search'}),self.pin('search2.json',{'actual':'second search'})];self.refresh()
  self.assertEqual(self.check()['research'],self.contract['packaging_evidence']['packaging_research'])
  import fourth_closed_box_qa as gate
  binding=self.pin('binding.json',{})
  chain={'job':'job','role':'studio_alt','contract_path':'contract.json','contract':self.contract}
  asset={'master_sha256':'master','generation_binding':'binding.json','file':{'sha256':'output'}}
  report={**{k:self.report[k] for k in ['reviewer','checked_at','independent_review','observation']},'revision':gate.REVISION,'job':'job','context':'context','master_sha256':'master','generation_binding_sha256':binding['sha256'],'outcome':'pass','native_inspected':True,'mobile_inspected':True,'packaging_absent':True,'whole_bottle':True,'packaging_research':self.contract['packaging_evidence']['packaging_research'],'native_observation':'Actual native image contains the complete bottle and no package, tray or lid.','mobile_observation':'At mobile size the whole bottle stays distinct and recognizable without any packaging.'}
  def run():
   proof=self.pin('qa.json',report)
   with patch.object(gate.image_request,'verify_chain',return_value=chain),patch.object(gate.image_qa,'derivation_issue',return_value=None):return gate.evaluate(self.root,{'id':'job'},asset,'context',self.policy,'master',proof)
  assert run()['ok']
  report['packaging_absent']=False;assert not run()['ok']
  report['packaging_absent']=True;report['whole_bottle']=False;assert not run()['ok']
  report['whole_bottle']=True;self.policy['box_free_when_unavailable']['enabled']=False;assert not run()['ok']
 def test_availability_authenticates_fallback_live(self):
  self.report['raw_search_receipts']=[self.pin('search1.json',{'actual':'search'}),self.pin('search2.json',{'actual':'second search'})];self.refresh()
  import image_request,media_qa
  binding=self.pin('binding.json',{})
  chain={'job':'job','role':'studio_alt','contract_path':'contract.json','contract':self.contract}
  asset={'role':'studio_alt','master_sha256':'master','generation_binding':'binding.json','file':{'sha256':'output'},'fourth_closed_box_required':True,'image_provenance_gate':{'ok':True,'sha256':'output','context':'context'}}
  cfg={'fourth_closed_box_policy':self.policy,'desktop_delivery':{'required_deliverable_availability':{'enabled':True},'advisory_visual_qa':{'enabled':True,'authorization_basis':'User'}}}
  report={**{k:self.report[k] for k in ['reviewer','checked_at','independent_review','observation']},'revision':'fourth-closed-box-r1','job':'job','context':'context','master_sha256':'master','generation_binding_sha256':binding['sha256'],'outcome':'pass','native_inspected':True,'mobile_inspected':True,'packaging_absent':True,'packaging_research':self.contract['packaging_evidence']['packaging_research'],'native_observation':'Actual native image contains complete bottle without any invented packaging or tray.','mobile_observation':'The mobile photograph keeps the bottle distinct and shows no retail box, tray or lid.'}
  def run(proof=True):
   desc=self.pin('native.json',report) if proof else None
   with patch.object(image_request,'verify_chain',return_value=chain):return media_qa.availability_gate(self.root,{'id':'job'},asset,'context',cfg,'master',desc)
  assert run()['ok'];assert not run(False)['ok']
  report['packaging_absent']=False;assert not run()['ok']
  report['packaging_absent']=True;report['context']='stale';assert not run()['ok']
  report['context']='context';report['generation_binding_sha256']='stale';assert not run()['ok']
  report['generation_binding_sha256']=binding['sha256'];self.policy['box_free_when_unavailable']['enabled']=False;assert not run()['ok']
  self.policy['box_free_when_unavailable']['enabled']=True;asset['image_provenance_gate']['ok']=False;assert not run()['ok']
 def test_tampered_original(self):
  (self.root/'candidate.jpg').write_bytes(b'tamper')
  with self.assertRaises(ValueError):self.check()
 def test_unusable_oldtray_not_fallback(self):
  self.contract['packaging_evidence']['packaging_state']='open_tray'
  with self.assertRaises(ValueError):validate_preparation(self.root,self.root/'contract.json',self.contract,self.policy)
if __name__=='__main__':unittest.main()

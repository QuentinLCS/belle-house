import copy,hashlib,json,sys,tempfile,unittest
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
import scent_card_variants as variants
from dashboard import Store

class MissingAllCardsTests(unittest.TestCase):
 def setUp(self):
  self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup);self.root=Path(self.temp.name).resolve()
  p=patch('compose_image_set.ROOT',self.root);p.start();self.addCleanup(p.stop)
  self.cfg={'desktop_delivery':{'advisory_visual_qa':{'enabled':True,'authorization_basis':'User deliver finished with missing members explicit'}}}
  self.write('config/workflow.json',self.cfg);self.write('data/queue.json',{'jobs':[{'id':'job','brief_revision':'current'}]});self.write('data/state/reviews/job.json',{'scent_assessment':{'revision':'assessment'}})
  self.write('notes.json',{'assessment_revision':'assessment'});self.assets=[];self.chains={}
  self.manifest={'revision':variants.DUAL_REVISION,'design':variants.DUAL_DESIGN,'layouts':[variants.DESIGN,variants.SURROUND],'job':'job','advisory_existing_outputs':True,'all_scent_cards_missing':True,'variants':[],'missing_variants':[]}
  for role in ['hero','detail','extra','studio_alt']:
   source='studio' if role=='detail' else role;path=self.root/(source+'.png');path.write_bytes(source.encode());sha=variants.sha(path)
   a={'asset_id':role,'role':role,'stage':'draft','production_candidate':True,'master_sha256':sha,'generation_binding':source+'.json','file':{'sha256':sha,'path':str(path)}};self.assets.append(a)
   self.chains[source+'.json']={'job':'job','role':source,'contract_revision':'scene-contract-r4','master_sha256':sha,'master_path':source+'.png','contract':{'source_schedule_binding':{'brief_revision':'current'}}}
   for design in [variants.DESIGN,variants.SURROUND]:
    v={'status':'blocked','asset_id':source+'-'+design,'format_family':source+'-'+design,'source_asset_id':source+'-square','source_photo_role':source,'source_path':source+'.png','master_sha256':sha,'variant':source.replace('_','-'),'layout_design':design,'scent_key':'perfume','notes_spec':'notes.json','notes_spec_sha256':variants.sha(self.root/'notes.json'),'error':'Measured full support cannot fit current layout'}
    v['failure_evidence']={**v,'error_type':'ValueError'};self.manifest['missing_variants'].append(v)
  self.pin()
  p=patch('image_request.verify_chain',side_effect=lambda binding,**kw:copy.deepcopy(self.chains[str(binding)]));p.start();self.addCleanup(p.stop)
 def write(self,path,data):
  p=self.root/path;p.parent.mkdir(parents=True,exist_ok=True);p.write_text(json.dumps(data));return p
 def pin(self):
  p=self.write('missing.json',self.manifest)
  for a in self.assets:a['missing_scent_cards_manifest']={'path':'missing.json','sha256':variants.sha(p)}
 def test_exact_negative_evidence_keeps_eight_missing_members(self):
  m=variants.missing_card_coverage(self.assets,self.root);self.assertEqual(len(m['missing_variants']),8);self.assertEqual(m['variants'],[])
 def test_policy_off_manifest_tamper_and_mismatched_pins_reject(self):
  bad=copy.deepcopy(self.assets);bad[0]['missing_scent_cards_manifest']['sha256']='0'*64
  with self.assertRaises(ValueError):variants.missing_card_coverage(bad,self.root)
  self.cfg['desktop_delivery']['advisory_visual_qa']['enabled']=False;self.write('config/workflow.json',self.cfg)
  with self.assertRaisesRegex(ValueError,'authorization'):variants.missing_card_coverage(self.assets,self.root)
 def test_missing_duplicate_pairs_and_untyped_failures_reject(self):
  original=copy.deepcopy(self.manifest)
  for change in ['omit','duplicate','untyped']:
   self.manifest=copy.deepcopy(original)
   if change=='omit':self.manifest['missing_variants'].pop()
   elif change=='duplicate':self.manifest['missing_variants'][-1]=copy.deepcopy(self.manifest['missing_variants'][0])
   else:self.manifest['missing_variants'][0]['failure_evidence'].pop('error_type')
   self.pin()
   with self.assertRaises(ValueError):variants.missing_card_coverage(self.assets,self.root)
 def test_stale_assessment_source_revision_and_role_reject(self):
  self.write('data/state/reviews/job.json',{'scent_assessment':{'revision':'new'}})
  with self.assertRaisesRegex(ValueError,'assessment'):variants.missing_card_coverage(self.assets,self.root)
  self.write('data/state/reviews/job.json',{'scent_assessment':{'revision':'assessment'}})
  self.chains['studio.json']['role']='detail'
  with self.assertRaisesRegex(ValueError,'scope'):variants.missing_card_coverage(self.assets,self.root)
  self.chains['studio.json']['role']='studio';self.write('data/queue.json',{'jobs':[{'id':'job','brief_revision':'new'}]})
  with self.assertRaisesRegex(ValueError,'scope'):variants.missing_card_coverage(self.assets,self.root)
 def partial(self,assets=None):
  store=Store.__new__(Store);store.root=self.root;assets=assets or self.assets
  finals={a['role']:[a] for a in self.assets};finals['notes']=[]
  with patch('media_qa.release_ready',return_value=True),patch('drive_delivery.expand_formats',return_value=(self.assets,[])):
   return store.partial_release(None,{'id':'job'},self.cfg,{},'context','signature',['hero','detail','extra','studio_alt','notes'],finals,assets,'story',{'folder_id':'folder'},0,False,['Notes absent'],['notes'],[],[],self.assets,[],'',{},None)
 def test_partial_keeps_notes_pending_and_signature_binds_manifest(self):
  p=self.partial();self.assertEqual(p['pending_roles'],['notes']);self.assertEqual(len(p['deferred']['notes']),8);self.assertNotEqual(p['signature'],'signature');self.assertEqual(len(p['files']),4)
 def test_active_failed_or_rejected_card_never_dropped(self):
  for review in [{'choice':'reject'},{}]:
   self.assertIsNone(self.partial(self.assets+[{'role':'notes','stage':'draft','review':review,'qa':{'status':'failed'}}]))
 def test_historical_notes_remain_history_and_do_not_block_partial(self):
  self.assertIsNotNone(self.partial(self.assets+[{'role':'notes','stage':'historical','review':{'choice':'reject'}}]))

if __name__=='__main__':unittest.main()

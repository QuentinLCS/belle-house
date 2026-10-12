import copy,json,sys,tempfile,unittest
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
import legacy_missing_scent_cards as legacy
from desktop_delivery import sha
from dashboard import Store

class LegacyMissingTests(unittest.TestCase):
 def write(self,name,value):
  p=self.root/name;p.parent.mkdir(parents=True,exist_ok=True);p.write_text(json.dumps(value));return {'path':name,'sha256':sha(p)}
 def setUp(self):
  t=tempfile.TemporaryDirectory();self.addCleanup(t.cleanup);self.root=Path(t.name)
  self.job={'id':'2026-09-28-evening','brief_revision':'source'}
  self.cfg={'desktop_delivery':{'advisory_visual_qa':{'enabled':True,'authorization_basis':'Explicit obsolete-layout retirement and finished-photo release'}}}
  self.write('config/workflow.json',self.cfg)
  self.notes=[{'id':'old','role':'notes','stage':'draft','production_candidate':True,'path':'old.png','sha256':'old','master_sha256':'oldmaster'}]
  self.review={'scent_assessment':{'revision':'1'},'assets':[]};self.photos=[];bindings=[]
  for role in sorted(legacy.ROLES):
   p=self.root/(role+'.png');p.write_bytes(role.encode());h=sha(p)
   a={'id':role,'asset_id':role,'role':role,'path':p.name,'sha256':h,'master_sha256':h,'export_manifest':role+'.json','stage':'draft','production_candidate':True,'file':{'sha256':h},'qa':{'sha256':h,'context':'ctx','status':'passed'}}
   m=self.write(role+'.json',{'exports':[{'output_sha256':h,'source_sha256':h,'source':p.name}]})
   self.photos.append(a);bindings.append({'asset':legacy.identity(a),'manifest':m,'master':{'path':p.name,'sha256':h}})
  self.review['assets']=copy.deepcopy(self.photos+self.notes)
  old=self.write('original.json',self.review)
  self.review['assets'][-1].update(stage='historical',production_candidate=False)
  self.proof={'revision':legacy.REVISION,'job':self.job['id'],'brief_revision':'source','assessment_sha256':legacy.digest(self.review['scent_assessment']),'approved_designs':sorted(legacy.DESIGNS),'current_square_asset_ids':[],'observation':'Both current square designs have no actual output in the complete review.','original_review':old,'photos':bindings,'missing_variants':[{'source_asset_id':b['asset']['id'],'source_photo_role':b['asset']['role'],'master_sha256':b['master']['sha256'],'layout_design':d,'status':'not_produced'} for b in bindings for d in sorted(legacy.DESIGNS)]}
  self.pin()
 def pin(self):self.review[legacy.FIELD]=self.write('proof.json',self.proof)
 def validate(self):return legacy.validate(self.root,self.job,self.photos,self.review,self.cfg)
 def partial(self,blockers=None):
  store=Store.__new__(Store);store.root=self.root;store.evidence=lambda job:self.review
  finals={a['role']:[a] for a in self.photos};finals['notes']=[]
  roles=['notes']+(blockers or [])
  with patch('drive_delivery.expand_formats',return_value=(self.photos,[])):
   return store.partial_release(None,self.job,self.cfg,{},'ctx','signature',['hero','detail','extra','notes'],finals,self.review['assets'],'story',{'folder_id':'folder'},0,False,roles,roles,[],[],self.photos,[],'',{},None)
 def test_actual_absence_keeps_six_missing_and_changes_partial_signature(self):
  self.assertEqual(len(self.validate()['missing_variants']),6)
  p=self.partial();self.assertEqual(p['pending_roles'],['notes']);self.assertEqual(len(p['deferred']['notes']),6);self.assertNotEqual(p['signature'],'signature')
 def test_existing_or_active_cards_not_deferred(self):
  self.review['assets'][-1]['stage']='draft'
  with self.assertRaises(ValueError):self.validate()
  self.assertIsNone(self.partial())
  self.review['assets'][-1]['stage']='historical';self.review['assets'].append({'id':'new','role':'notes','scent_card_design':'square-blur-r1','stage':'historical'})
  with self.assertRaisesRegex(ValueError,'Current square'):self.validate()
 def test_scope_source_assessment_tampering_rejected(self):
  for key,value in [('id','2026-10-04-morning'),('brief_revision','other')]:
   old=self.job[key];self.job[key]=value
   with self.assertRaises(ValueError):self.validate()
   self.job[key]=old
  self.review['scent_assessment']['revision']='2'
  with self.assertRaises(ValueError):self.validate()
 def test_note_history_and_master_bytes_cannot_change(self):
  self.review['assets'][-1]['path']='changed'
  with self.assertRaisesRegex(ValueError,'history'):self.validate()
  self.review['assets'][-1]['path']='old.png';(self.root/'hero.png').write_bytes(b'changed')
  with self.assertRaisesRegex(ValueError,'Pinned'):self.validate()
 def test_missing_member_cannot_be_omitted_or_called_failed_render(self):
  self.proof['missing_variants'][0]['status']='blocked';self.pin()
  with self.assertRaises(ValueError):self.validate()
 def test_feedback_palette_and_other_role_blockers_still_hold(self):
  self.assertIsNone(self.partial(['hero']))
  self.photos[0]['comments']=['User correction pending'];self.assertIsNone(self.partial());self.photos[0].pop('comments')
  self.photos[0]['palette_qa_required']=True;self.photos[0]['palette_qa_gate']={'ok':False};self.assertIsNone(self.partial())
 def test_four_photo_and_policy_off_cannot_use_legacy_exception(self):
  self.photos.append({'id':'fourth','role':'studio_alt'})
  with self.assertRaises(ValueError):self.validate()
  self.photos.pop();self.cfg['desktop_delivery']['advisory_visual_qa']['enabled']=False
  with self.assertRaises(ValueError):self.validate()

import copy,hashlib,json,tempfile,unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
from PIL import Image
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
import photo_family_partial as mod

class PartialTests(unittest.TestCase):
 def setUp(self):
  self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup);self.root=Path(self.tmp.name)
  self.j={'id':'2026-10-15-midday','date':'2026-10-15','source_row':81,'brief_revision':'brief','product_type':'jewelry',**mod.MARKERS}
  self.cfg={'desktop_delivery':{'photo_family_partial_release':{'revision':mod.REVISION,'enabled':True,'authorization_basis':'Standing authorized delivery','jobs':{j:{'context':'ctx','source_row':81,'brief_revision':'brief'} for j in mod.JOBS}}}}
  self.assets=[];self.finals={r:[] for r in mod.ROLES};self.groups={};self.chains={}
  self.add_family('hero')
  self.case={'store':SimpleNamespace(root=self.root),'j':self.j,'cfg':self.cfg,'context':'ctx','sig':'whole','required':list(mod.ROLES)+['story'],'finals':self.finals,'assets':self.assets,'route':{'id':'dest'},'pending':0,'blockers':[],'blocker_roles':[],'holds':[],'hold_roles':[],'hold_records':[],'clean':lambda a:True}
 def pin(self,name,data):
  p=self.root/name;p.parent.mkdir(parents=True,exist_ok=True)
  if isinstance(data,dict):p.write_text(json.dumps(data))
  else:p.write_bytes(data)
  return {'path':str(p.relative_to(self.root)),'sha256':hashlib.sha256(p.read_bytes()).hexdigest()}
 def add_family(self,role):
  cohort=[];master=hashlib.sha256(role.encode()).hexdigest();binding=role+'-binding'
  chain={'job':self.j['id'],'role':'studio' if role=='detail' else role,'request_id':role+'request','contract_sha256':role+'contract','contract':{'revision':'scene-contract-r5','product_type':self.j['product_type'],**mod.MARKERS,'source_binding':{'job':self.j['id'],'source_row':81,'brief_revision':'brief'}}};self.chains[binding]=chain
  for profile in sorted(mod.PROFILES):
   aid=role+'-'+profile;native=self.root/(aid+'.png');mobile=self.root/(aid+'-mobile.png');Image.new('RGB',(40,40),(len(aid),0,0)).save(native);Image.new('RGB',(360,360)).save(mobile)
   nativepin=self.pin(aid+'.png',native.read_bytes());mobilepin=self.pin(aid+'-mobile.png',mobile.read_bytes());sha=nativepin['sha256']
   observed={'master_sha256':master,'request_id':chain['request_id'],'scene_contract_sha256':chain['contract_sha256']}
   qa={'status':'needs_review','sha256':sha,'context':'ctx','reviewer':'independent gpt-6.1-sol','checked_at':'2026-10-09','image_qa_revision':'image-observed-qa-r1','checks':{k:True for k in ('native_visual_inspection','actual_360_visual_inspection','label_fidelity','full_frame_crop','factual_content_complete')},'critical_findings':[],'observed':observed}
   qa['upfront_output_qa']=self.pin(aid+'-report.json',{'schema':'independent-upfront-derivative-qa-r1','job':self.j['id'],'assets':[{'asset_id':aid,'native':nativepin,'mobile':mobilepin,'qa_status':'passed','observations':'Complete authentic item and necessary contact inspected in actual native and mobile outputs.'}]})
   for key in ('source_qa','preview_index','frozen_preview'):qa[key]=self.pin(aid+'-'+key+'.json',{'fixture':key})
   proof=self.pin(aid+'-patch.json',{'assets':[{'id':aid,'qa':qa}]})
   a={'asset_id':aid,'role':role,'export_profile':profile,'stage':'draft','production_candidate':True,'product_type':self.j['product_type'],'file':{'sha256':sha},'sha256':sha,'master_sha256':master,'generation_binding':binding,'qa':copy.deepcopy(qa),'independent_upfront_qa':proof,'reuse_cleared':True,'image_provenance_gate':{'ok':True,'sha256':sha,'context':'ctx'}};cohort.append(a)
  self.groups[role]=cohort;self.assets+=cohort;self.finals[role]=[cohort[0]]
 def call(self):
  def expand(hits,assets,root,**kw):return self.groups[hits[0]['role']],[]
  with patch('drive_delivery.expand_formats',side_effect=expand),patch('image_request.verify_chain',side_effect=lambda b,**kw:self.chains[b]):return mod.partial(**self.case)
 def primary_call(self):
  for a in self.assets:
   a.update(format_family='primary-family',required_export_profiles=sorted(mod.PROFILES),primary_object_framing={'path':'report','sha256':'pin'})
   self.chains[a['generation_binding']]['master_path']=a['asset_id']+'.png'
  def expand(hits,assets,root,**kw):return hits,[hits[0]['role']+': incomplete required image format family']
  with patch('drive_delivery.expand_formats',side_effect=expand),patch('image_request.verify_chain',side_effect=lambda b,**kw:self.chains[b]),patch('primary_object_framing.load',return_value={}):return mod.partial(**self.case)
 def test_primary_members_keep_missing_profiles_and_role_pending(self):
  self.assets[:]=self.assets[:5];self.finals['hero']=[self.assets[0]]
  r=self.primary_call();self.assertEqual(len(r['files']),5);self.assertEqual(r['coverage']['released_ordinary_files'],5);self.assertEqual(r['coverage']['released_photographs'],0);self.assertEqual(r['coverage']['partially_released_photographs'],1);self.assertIn('hero',r['pending_roles']);self.assertEqual(len(r['coverage']['ordinary_role_coverage']['hero']['missing_profiles']),2);self.assertTrue(all(set(a['required_export_profiles'])==mod.PROFILES for a in r['files']))
 def test_primary_failed_bytes_and_ambiguous_profile_do_not_release(self):
  self.case['clean']=lambda a:a is not self.assets[0]
  self.assets.append(copy.deepcopy(self.assets[1]))
  r=self.primary_call();self.assertEqual(len(r['files']),5);self.assertNotIn(self.assets[0],r['files']);self.assertFalse(any(a['export_profile']==self.assets[1]['export_profile'] for a in r['files']));self.assertEqual(len(r['coverage']['ordinary_role_coverage']['hero']['missing_profiles']),2)
 def test_primary_mixed_source_or_weakened_membership_rejected(self):
  self.primary_call();self.assets[1]['master_sha256']='wrong'
  self.assertIsNone(self.primary_call())
  self.assets[1]['master_sha256']=self.assets[0]['master_sha256']
  self.primary_call()
  self.assets[1]['required_export_profiles']=['square']
  # primary_call deliberately initializes marker fixtures; invoke directly here.
  with patch('drive_delivery.expand_formats',return_value=(self.assets,[])):
   self.assertIsNone(mod.partial(**self.case))
 def test_complete_family_releases_honestly_with_advisory(self):
  r=self.call();self.assertEqual(len(r['files']),7);self.assertTrue(r['photo_family_partial']);self.assertEqual(r['coverage']['required_ordinary_files'],35);self.assertEqual(r['coverage']['released_photographs'],1);self.assertIn('studio_fifth',r['pending_roles']);self.assertIn('story',r['pending_roles']);self.assertEqual(r['scope'],mod.SCOPE)
 def test_opt_in_and_global_controls(self):
  mutations=[lambda:self.cfg['desktop_delivery'].clear(),lambda:self.cfg['desktop_delivery']['photo_family_partial_release'].update(enabled=False),lambda:self.cfg['desktop_delivery']['photo_family_partial_release'].update(extra=True),lambda:self.j.update(id='2026-10-09-midday'),lambda:self.j.update(photo_set_revision='four-photos-r1'),lambda:self.j.update(source_row=79),lambda:self.j.update(source_assignment={'raw_assignment':'Simon '}),lambda:self.case.update(pending=1),lambda:self.case.update(route=None),lambda:self.case.update(blockers=['global'],blocker_roles=[None]),lambda:self.assets[0].update(comments=['user comment']),lambda:self.assets[0].update(review={'choice':'reject'})]
  for mutate in mutations:
   with self.subTest(mutate=mutate):
    self.setUp();mutate();self.assertIsNone(self.call())
 def test_incomplete_or_mixed_source_cohort_excluded(self):
  self.groups['hero'].pop();self.assertIsNone(self.call());self.add_family('detail');r=self.call();self.assertEqual(r['coverage']['released_photographs'],1);self.assertIn('hero',r['pending_roles']);self.assertTrue(any(x['role']=='hero' for x in r['excluded']))
 def test_stale_critical_or_mobile_proof_refuses_release(self):
  for change in ('proof_bytes','provenance','chain','critical','mobile'):
   with self.subTest(change=change):
    self.setUp();a=self.assets[0]
    if change=='proof_bytes':(self.root/a['independent_upfront_qa']['path']).write_text('{}')
    elif change=='provenance':a['image_provenance_gate']['context']='old'
    elif change=='chain':self.chains[a['generation_binding']]['contract']['source_binding']['brief_revision']='old'
    else:
     p=self.root/a['independent_upfront_qa']['path'];d=json.loads(p.read_text());qa=d['assets'][0]['qa']
     if change=='critical':qa['checks']['full_frame_crop']=False
     else:
      report=json.loads((self.root/qa['upfront_output_qa']['path']).read_text());mob=report['assets'][0]['mobile'];Image.new('RGB',(359,360)).save(self.root/mob['path']);mob['sha256']=hashlib.sha256((self.root/mob['path']).read_bytes()).hexdigest();qa['upfront_output_qa']=self.pin(qa['upfront_output_qa']['path'],report)
     a['independent_upfront_qa']=self.pin(str(p.relative_to(self.root)),d)
    self.assertIsNone(self.call())
 def test_exact_advisory_statuses_keep_critical_checks(self):
  a=self.assets[0];p=self.root/a['independent_upfront_qa']['path'];d=json.loads(p.read_text());qa=d['assets'][0]['qa'];report=json.loads((self.root/qa['upfront_output_qa']['path']).read_text())
  for status in ('passed_with_advisory','passed_with_advisories','passed_with_advisory_logo_contrast','passed_with_unrecognized_advisory'):
   report['assets'][0]['qa_status']=status;qa['upfront_output_qa']=self.pin('status-report.json',report);a['independent_upfront_qa']=self.pin(str(p.relative_to(self.root)),d)
   self.assertEqual(bool(self.call()),status!='passed_with_unrecognized_advisory')
  qa['checks']['label_fidelity']=False;a['independent_upfront_qa']=self.pin(str(p.relative_to(self.root)),d);self.assertIsNone(self.call())
 def test_late_family_changes_scope_not_context(self):
  before=self.call()['signature'];self.add_family('detail');r=self.call();self.assertNotEqual(before,r['signature']);self.assertEqual(len(r['files']),14);self.assertEqual(self.case['context'],'ctx')
 def test_unknown_and_active_holds_are_not_bypassed(self):
  for kind in (None,'video_qa','palette'):
   with self.subTest(kind=kind):
    self.case.update(holds=['hold'],hold_roles=['hero'],hold_records=[{'kind':kind,'asset_id':self.assets[0]['asset_id'],'sha256':self.assets[0]['sha256']}]);self.assertIsNone(self.call())
 def test_card_source_not_in_released_family_is_missing(self):
  self.j['product_type']='perfume';self.assets.clear();self.finals={r:[] for r in mod.ROLES};self.case['finals']=self.finals;self.add_family('hero');self.case['required']=list(mod.ROLES)+['notes','video']
  self.assets.append({'asset_id':'old-card','stage':'draft','role':'notes','source_photo_role':'studio_fifth','master_sha256':'old','file':{'sha256':'old'}})
  r=self.call();self.assertEqual(r['coverage']['required_cards'],10);self.assertEqual(r['coverage']['released_cards'],0);self.assertEqual(len(r['missing_cards']),10);self.assertIn('notes',r['pending_roles'])

 def test_exact_independent_card_and_worker_coverage(self):
  self.j['product_type']='perfume';self.assets.clear();self.finals={r:[] for r in mod.ROLES};self.case['finals']=self.finals;self.add_family('hero');self.case['required']=list(mod.ROLES)+['notes','video']
  a=copy.deepcopy(self.assets[0]);a.update(asset_id='hero-card',role='notes',export_profile='square',source_photo_role='hero',photo_variant='context',scent_card_design='square-blur-r1',required_export_profiles=['square'])
  old=json.loads((self.root/a['independent_upfront_qa']['path']).read_text());qa=old['assets'][0]['qa'];report=json.loads((self.root/qa['upfront_output_qa']['path']).read_text());report['assets'][0]['asset_id']=a['asset_id'];qa['upfront_output_qa']=self.pin('hero-card-report.json',report);old['assets'][0]['id']=a['asset_id'];a['qa']=copy.deepcopy(qa);a['independent_upfront_qa']=self.pin('hero-card-patch.json',old);self.assets.append(a)
  evidence={'variant':{'master_sha256':a['master_sha256'],'source_photo_role':'hero'},'manifest':{}}
  with patch('scent_card_variants.verify_card_asset',return_value=evidence),patch('scent_card_variants.variant_design',return_value='square-blur-r1'),patch('scent_card_variants.card_key',return_value='perfume'):
   report['assets'][0]['qa_status']='passed_with_advisory_logo_contrast';qa['upfront_output_qa']=self.pin('hero-card-report.json',report);a['independent_upfront_qa']=self.pin('hero-card-patch.json',old)
   r=self.call();self.assertEqual(len(r['files']),8);self.assertEqual(r['coverage']['released_cards'],1);self.assertEqual(len(r['missing_cards']),9)
   self.case['gate_members']={id(x) for x in self.assets if x['role']!='notes'}
   with self.assertRaises(mod.CoverageChanged):self.call()


 def test_real_ordinary_expansion_retains_seven_profiles(self):
  import drive_delivery as dd
  ratios={'square':1,'feed':.75,'feed-4x5':.8,'story':.5625,'landscape':16/9,'collage-wide':2,'collage-left':2/3}
  rows=[]
  for profile in sorted(mod.PROFILES):
   path=self.root/('real-'+profile+'.png');h=288;w=round(h*ratios[profile]);Image.new('RGB',(w,h)).save(path);sha=hashlib.sha256(path.read_bytes()).hexdigest()
   rows.append({'asset_id':'real-'+profile,'role':'hero','export_profile':profile,'stage':'draft','format_family':'actual-family','required_export_profiles':sorted(mod.PROFILES),'master_sha256':'master','path':str(path.relative_to(self.root)),'sha256':sha,'file':{'sha256':sha,'width':w,'height':h}})
  expanded,issues=dd.expand_formats(rows[:1],rows,self.root,job={'product_type':'perfume'},ordinary_only=True)
  self.assertEqual(issues,[]);self.assertEqual(len(expanded),7)
  expanded,issues=dd.expand_formats([{**rows[0],'role':'notes'}],rows,self.root,job={'product_type':'perfume'},ordinary_only=True)
  self.assertTrue(issues);self.assertFalse(expanded)
 def test_uploaded_row_with_missing_transfer_stays_queued(self):
  import sqlite3,drive_delivery as dd
  c=sqlite3.connect(':memory:');c.row_factory=sqlite3.Row;self.addCleanup(c.close);dd.init(c)
  c.execute('INSERT INTO drive_deliveries VALUES(?,?,?,?,?,?,?)',('delivery',self.j['id'],'signature','uploaded','now','now','{}'))
  a=self.assets[0];j={'id':self.j['id'],'product_type':'jewelry','review_signature':'signature','delivery_files':[a],'delivery_assets':[a],'delivery_partial':True,'delivery_partial_scope':mod.SCOPE,'delivery_pending_roles':['studio_fifth']}
  with patch('drive_delivery.verified_transfer',return_value=None):self.assertEqual(dd.summary(c,j)['status'],'queued')
  with patch('drive_delivery.verified_transfer',return_value={'filename':'file','remote_id':'remote'}):self.assertEqual(dd.summary(c,j)['status'],'partial_uploaded')
 def test_source_schedule_binding_and_changed_workbook(self):
  chain=self.chains[self.assets[0]['generation_binding']];chain['contract']['source_schedule_binding']=chain['contract'].pop('source_binding')
  self.assertTrue(self.call())
  self.j['source_sha256']='current-workbook';chain['contract']['source_schedule_binding']['workbook_sha256']='current-workbook';self.assertTrue(self.call())
  self.j['source_sha256']='new-workbook';chain['contract']['source_schedule_binding']['source_sha256']='old-workbook';self.assertIsNone(self.call())


 def test_complete_ready_job_keeps_normal_delivery(self):
  from dashboard import Store
  store=Store.__new__(Store);store.root=self.root
  with patch('photo_family_partial.partial',side_effect=AssertionError('Complete job must skip incremental path')):
   result=store.partial_release(None,self.j,self.cfg,{},'ctx','whole',list(mod.ROLES),self.finals,self.assets,'story',{'id':'dest'},0,True,[],[],[],[],self.assets,[],None,{},None,[])
  self.assertIsNone(result)



 def test_explicit_companion_release_retains_independent_gates(self):
  self.j['product_type']='perfume';self.assets.clear();self.finals={r:[] for r in mod.ROLES};self.case['finals']=self.finals;self.add_family('hero');self.case['required']=list(mod.ROLES)+['notes']
  def card(aid,design):
   a=copy.deepcopy(self.assets[0]);a.update(asset_id=aid,role='notes',export_profile='square',source_photo_role='hero',photo_variant='context',scent_card_design=design,required_export_profiles=['square'],format_family=aid,card_coverage_manifest={'path':'coverage.json','sha256':'coverage'})
   old=json.loads((self.root/a['independent_upfront_qa']['path']).read_text());qa=old['assets'][0]['qa'];report=json.loads((self.root/qa['upfront_output_qa']['path']).read_text());report['assets'][0]['asset_id']=aid;qa['upfront_output_qa']=self.pin(aid+'-report.json',report);old['assets'][0]['id']=aid;a['qa']=copy.deepcopy(qa);a['independent_upfront_qa']=self.pin(aid+'-patch.json',old);return a
  p=card('primary','square-blur-r1');c=card('companion','square-surround-r1');d=card('unlinked','square-surround-r1');p['companion_format_families']=['companion'];c.update(companion_of='primary',production_candidate=False);d['production_candidate']=False
  self.assets.extend([p,c,d]);self.finals['notes']=[p]
  def verify(root,a,**kw):return {'variant':{'master_sha256':a['master_sha256'],'source_photo_role':'hero','format_family':a['format_family'],'design':a['scent_card_design']},'manifest':{}}
  with patch('scent_card_variants.verify_card_asset',side_effect=verify),patch('scent_card_variants.variant_design',side_effect=lambda m,v:v['design']),patch('scent_card_variants.card_key',return_value='perfume'):
   r=self.call();self.assertEqual(r['coverage']['released_cards'],2);self.assertEqual(len(r['missing_cards']),8);self.assertNotIn('unlinked',{a['asset_id'] for a in r['files']})
   self.case['gate_members']={id(a) for a in self.assets if a is not c}
   with self.assertRaises(mod.CoverageChanged):self.call()
   self.case.pop('gate_members');c['review']={'choice':'clear'};self.assertEqual(self.call()['coverage']['released_cards'],1)
   c['review']={};c['card_coverage_manifest']={'path':'old','sha256':'old'};self.assertEqual(self.call()['coverage']['released_cards'],1)
   c['card_coverage_manifest']=p['card_coverage_manifest'];self.finals['notes']=[p,c];self.assertEqual(self.call()['coverage']['released_cards'],1)


 def zero_photo_case(self,role='video'):
  self.j['product_type']='perfume';self.assets.clear();self.finals.clear();self.finals.update({r:[] for r in mod.ROLES})
  self.case['required']=list(mod.ROLES)+['notes',role]
  a={'asset_id':'approved-'+role,'role':role,'stage':'final','file':{'sha256':'a'*64},'reuse_cleared':True}
  self.assets.append(a);self.finals[role]=[a];self.groups[role]=[a];return a
 def test_zero_photo_qualified_video_keeps_all_missing_slots(self):
  a=self.zero_photo_case();r=self.call()
  self.assertIsNotNone(r);self.assertEqual(r['files'],[a]);self.assertEqual(r['coverage']['released_photographs'],0)
  self.assertEqual(r['coverage']['required_photographs'],5);self.assertEqual(r['coverage']['required_ordinary_files'],35)
  self.assertEqual(r['coverage']['released_ordinary_files'],0);self.assertEqual(r['coverage']['required_cards'],10)
  self.assertEqual(len(r['missing_cards']),10);self.assertEqual(r['coverage']['released_cards'],0)
  self.assertTrue(set(mod.ROLES+('notes',))<=set(r['pending_roles']));self.assertNotIn('video',r['pending_roles'])
 def test_zero_photo_retains_nonphoto_gates_and_no_source_cards(self):
  a=self.zero_photo_case();base=copy.copy(self.case)
  for changes in ({'clean':lambda a:False},{'pending':1},{'route':None},{'blockers':['global'],'blocker_roles':[None]},{'blockers':['video'],'blocker_roles':['video']}):
   self.case={**base,**changes};self.assertIsNone(self.call())
  self.case=base
  for feedback in ({'comments':['Reject']},{'review':{'choice':'reject'}}):
   a.update(feedback);self.assertIsNone(self.call())
   for k in feedback:a.pop(k)
  a['reuse_cleared']=False
  with patch('drive_delivery.source_cleared',return_value=False):self.assertIsNone(self.call())
  a['reuse_cleared']=True;self.groups['video']=[]
  self.assertIsNone(self.call());self.groups['video']=[a]
  self.case['gate_members']=set()
  with self.assertRaises(mod.CoverageChanged):self.call()
  self.case.pop('gate_members')
  c={'asset_id':'orphan-card','role':'notes','stage':'final','production_candidate':True,'source_photo_role':'hero','file':{'sha256':'b'*64}}
  self.assets.append(c);self.finals['notes']=[c]
  r=self.call();self.assertEqual(r['files'],[a]);self.assertEqual(r['coverage']['released_cards'],0)
  self.assertIn('orphan-card',{x['asset_id'] for x in r['excluded']})
 def test_zero_photo_celebrity_qualified_but_still_story_not_enabled(self):
  self.zero_photo_case('celebrity');self.assertIsNotNone(self.call())
  self.case['clean']=lambda a:False;self.assertIsNone(self.call())
  self.case['clean']=lambda a:True;self.zero_photo_case('story');self.assertIsNone(self.call())

if __name__=='__main__':unittest.main()

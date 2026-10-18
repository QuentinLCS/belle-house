import json, sys, tempfile, unittest
from pathlib import Path
from datetime import datetime, timezone, timedelta
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
import zlib
import seedance as _seedance
from seedance import connect
def reserve(request_id,*a,**k):
 # Budget unit tests: give each request its own posting day unless the test sets one.
 k.setdefault('posting_day','2030-01-%02d'%(zlib.crc32(request_id.encode())%28+1))
 return _seedance.reserve(request_id,*a,**k)
class Spend(unittest.TestCase):
 def setUp(self):
  self.t=tempfile.TemporaryDirectory();self.db=Path(self.t.name)/'spend.db'
  self.a={'balance_checked_at':datetime.now(timezone.utc).isoformat(),'verified_on':'2026-09-27','expires_at':(datetime.now(timezone.utc)+timedelta(days=30)).isoformat(),'model_activation_verified':True,'pack':'Dreamina-Seedance-2.0-pack-1000ktokens','remaining_pack_tokens':7000000}
  self.c={'monthly_generation_cap_usd':30,'video_format_policy':{'monthly_planned_allowance_usd':20}}
 def tearDown(self):self.t.cleanup()
 def test_six_second_reservation_scales_with_generation(self):
  self.assertEqual(reserve('six','sixhash',self.a,self.c,self.db,duration=6)['reserved_usd'],1.5)
 def test_unknown_blocks_duplicate_and_next(self):
  reserve('one','hash',self.a,self.c,self.db)
  for ident,h in [('one','hash'),('two','new')]:
   with self.assertRaises(ValueError):reserve(ident,h,self.a,self.c,self.db)
 def test_budget_buffer(self):
  self.c['video_format_policy']['monthly_planned_allowance_usd']=0.5
  with self.assertRaises(ValueError):reserve('one','hash',self.a,self.c,self.db)
 def test_reconciled_usage_allows_next(self):
  reserve('one','hash',self.a,self.c,self.db)
  with connect(self.db) as c:c.execute("UPDATE requests SET status='succeeded',actual_usd=.3")
  self.assertEqual(reserve('two','new',self.a,self.c,self.db)['reserved_usd'],1)
 def test_provider_confirmed_failure_does_not_lock_out_spending(self):
  reserve('one','hash',self.a,self.c,self.db)
  for status in ('failed','expired'):
   with connect(self.db) as c:c.execute("UPDATE requests SET status=?",(status,))
   reserve('next-'+status,'hash-'+status,self.a,self.c,self.db)
   with connect(self.db) as c:c.execute("DELETE FROM requests WHERE id=?",('next-'+status,))
  with connect(self.db) as c:
   c.execute("UPDATE requests SET status='unknown'")
  with self.assertRaises(ValueError):reserve('blocked','hash-b',self.a,self.c,self.db)
 def test_failed_reservation_still_counts_toward_monthly_budget(self):
  self.c['video_format_policy']['monthly_planned_allowance_usd']=1.5
  reserve('one','hash',self.a,self.c,self.db)
  with connect(self.db) as c:c.execute("UPDATE requests SET status='failed'")
  with self.assertRaises(ValueError):reserve('two','hash2',self.a,self.c,self.db)
 def test_existing_utc_labelled_rows_count_in_their_vietnam_month(self):
  from seedance import budget_month
  now=datetime.now(timezone.utc);self.c['video_format_policy']['monthly_planned_allowance_usd']=1.5
  # Old rows were labelled with the UTC month; the created time decides the business month.
  with connect(self.db) as c:
   c.execute('INSERT INTO requests(id,month,created,status,reserved_usd,actual_usd,pack_reserved,task_id,request_hash,usage_tokens,posting_day) VALUES(?,?,?,?,?,?,?,?,?,?,\'2029-12-01\')',('old','1999-01',now.isoformat(),'succeeded',1,1,0,'t','h-old',0))
  with self.assertRaises(ValueError):reserve('one','hash',self.a,self.c,self.db)
 def test_budget_month_uses_vietnam_time(self):
  from seedance import budget_month
  self.assertEqual(budget_month(datetime(2026,9,30,18,30,tzinfo=timezone.utc)),'2026-10')
  self.assertEqual(budget_month(datetime(2026,9,30,16,59,tzinfo=timezone.utc)),'2026-09')
 def test_attended_reservations_match_duration_and_keep_budget_and_duplicate_gates(self):
  # AGENTS r129: no balance waiver exists; duration, cap and one-shot rules still bind.
  for duration,amount in [(4,1),(5,1.25),(6,1.5),(7,1.75),(12,3)]:
   with self.subTest(duration=duration):
    self.assertEqual(reserve('d%d'%duration,'h%d'%duration,self.a,self.c,self.db,duration=duration)['reserved_usd'],amount)
    with connect(self.db) as c:c.execute("UPDATE requests SET status='not_submitted',actual_usd=0")
  self.c['monthly_generation_cap_usd']=1
  with self.assertRaisesRegex(ValueError,'budget'):reserve('replacement','hash',self.a,self.c,self.db,duration=6)
  self.c['monthly_generation_cap_usd']=30
  self.assertEqual(reserve('replacement','hash',self.a,self.c,self.db,duration=6)['reserved_usd'],1.5)
  with self.assertRaises(ValueError):reserve('replacement','hash',self.a,self.c,self.db,duration=6)

class HDSubmission(unittest.TestCase):
 def setUp(self):
  import json
  from PIL import Image
  from seedance import MODEL, HD_PARAMETERS, sha
  self.tmp=tempfile.TemporaryDirectory();self.root=Path(self.tmp.name);self.db=self.root/'spend.db'
  (self.root/'config').mkdir();(self.root/'data/state/reviews').mkdir(parents=True)
  (self.root/'prompt.txt').write_text('Original bottle, clear label, visible fabric motion and synchronized fabric sound.')
  Image.new('RGB',(400,600),'white').save(self.root/'source.jpg')
  now=datetime.now(timezone.utc)
  self.plan={'model':MODEL,'parameters':dict(HD_PARAMETERS),'job_id':'2026-10-07-morning','assessment_revision':'15','motion_revision':'r6','prompt_path':'prompt.txt','prompt_sha256':sha(self.root/'prompt.txt'),'references':[{'path':'source.jpg','sha256':sha(self.root/'source.jpg'),'role':'reference_image','source_kind':'official_product'}],'pricing':{'verified':True,'checked_at':now.isoformat(),'model':MODEL,'parameters':dict(HD_PARAMETERS),'usd_per_million_tokens':7,'pack_usd_per_million':4.3,'input_video':False,'audio_included':True,'sources':['https://docs.byteplus.com/en/docs/ModelArk/1544106']}}
  self.plan['shot_contract']={'revision':'video-shot-contract-r3','shots':[{'start':0,'end':4,'label_facing_camera':True,'camera_settled':True,'product_presence':'visible','action':'Hold supported bottle at fixed scale; fabric moves.'}]}
  # These historical fixtures exercise spend/authorization controls; fresh
  # inspiration and studio selection have separate dedicated contract tests.
  from unittest.mock import patch
  def historical_inspiration(plan,root,**kwargs):
   if not kwargs.get('preparing'):return None
   return {'job':plan['job_id'],'role':'video','prompt':'fixture only',
    'inspiration_selection':{'generation_event_id':'fixture-video-event-'+plan['job_id'],'file_id':'fixture'}}
  mocked=patch('seedance.video_inspiration',side_effect=historical_inspiration);mocked.start();self.addCleanup(mocked.stop)
  self.plan['studio_selection']={}
  mocked=patch('video_studio_selection.validate',return_value=({},self.root/'source.jpg'));mocked.start();self.addCleanup(mocked.stop)
  mocked=patch('video_studio_selection.prompt',return_value='');mocked.start();self.addCleanup(mocked.stop)
  from tests.scope_evidence import current_queue;current_queue(self,'2026-10-07-morning')  # AGENTS r110 explicit row
  self.path=self.root/'plan.json';self.path.write_text(json.dumps(self.plan))
  self.cfg={'paid_generation_enabled':True,'monthly_generation_cap_usd':30,'video_format_policy':{'monthly_planned_allowance_usd':20,'ending':{'extension_seconds':.8,'short_hold_seconds':2.4,'feature_hold_seconds':3.3}},'pilot_video_authorization':{'enabled':True,'request_id':'one','plan_sha256':sha(self.path),'max_reserved_usd':1}}
  (self.root/'config/workflow.json').write_text(json.dumps(self.cfg))
  (self.root/'data/state/reviews/2026-10-07-morning.json').write_text(json.dumps({'scent_assessment':{'revision':'15'},'motion_brief':{'revision':'r6'}}))
  (self.root/'data/state/byteplus-account.json').write_text(json.dumps({'balance_checked_at':now.isoformat(),'verified_on':now.date().isoformat(),'expires_at':(now+timedelta(days=30)).isoformat(),'model_activation_verified':True,'pack':'Dreamina-Seedance-2.0-pack-1000ktokens','remaining_pack_tokens':6900000}))
 def tearDown(self):self.tmp.cleanup()
 def test_master_switch_blocks_submission_before_reservation(self):
  from unittest.mock import patch
  from seedance import submit
  self.cfg['paid_generation_enabled']=False
  (self.root/'config/workflow.json').write_text(json.dumps(self.cfg))
  with patch('seedance.api') as mocked:
   with self.assertRaisesRegex(ValueError,'master switch'):submit(self.path,'one',self.root,self.db)
   mocked.assert_not_called()
  self.assertFalse(self.db.exists() and connect(self.db).execute('SELECT 1 FROM requests').fetchone())
 def test_switch_turned_off_during_preparation_sends_nothing(self):
  from unittest.mock import patch
  import seedance
  real=seedance.prepare_payload
  def prepare_then_switch_off(plan,root,**k):
   payload=real(plan,root,**k)
   self.cfg['paid_generation_enabled']=False;(self.root/'config/workflow.json').write_text(json.dumps(self.cfg))
   return payload
  with patch('seedance.prepare_payload',side_effect=prepare_then_switch_off),patch('seedance.api') as mocked:
   with self.assertRaisesRegex(ValueError,'nothing was sent'):seedance.submit(self.path,'one',self.root,self.db)
   mocked.assert_not_called()
  with connect(self.db) as c:r=c.execute('SELECT status,actual_usd FROM requests').fetchone()
  self.assertEqual((r['status'],r['actual_usd']),('not_submitted',0))
 def test_lowered_spending_limit_after_reservation_sends_nothing_and_releases_tokens(self):
  from unittest.mock import patch
  import seedance
  real=seedance.prepare_payload
  def prepare_then_revoke(plan,root,**k):
   payload=real(plan,root,**k)
   self.cfg['pilot_video_authorization']['max_reserved_usd']=0;(self.root/'config/workflow.json').write_text(json.dumps(self.cfg))
   return payload
  with patch('seedance.prepare_payload',side_effect=prepare_then_revoke),patch('seedance.api') as mocked:
   with self.assertRaisesRegex(ValueError,'nothing was sent'):seedance.submit(self.path,'one',self.root,self.db)
   mocked.assert_not_called()
  with connect(self.db) as c:r=c.execute('SELECT status,actual_usd,usage_tokens FROM requests').fetchone()
  self.assertEqual(tuple(r),('not_submitted',0,0))
  # The cancelled request is resolved and does not hold further spending.
  account=json.loads((self.root/'data/state/byteplus-account.json').read_text())
  seedance.reserve('two','hash-two',account,self.cfg,self.db,posting_day='2030-02-02')
 def test_plan_swapped_after_preparation_is_never_sent(self):
  from unittest.mock import patch
  import seedance
  real=seedance.prepare_payload
  def prepare_then_swap(plan,root,**k):
   payload=real(plan,root,**k)
   from seedance import sha;swapped=dict(self.plan,motion_note='different plan');self.path.write_text(json.dumps(swapped))
   self.cfg['pilot_video_authorization']['plan_sha256']=sha(self.path);(self.root/'config/workflow.json').write_text(json.dumps(self.cfg))
   return payload
  with patch('seedance.prepare_payload',side_effect=prepare_then_swap),patch('seedance.api') as mocked:
   with self.assertRaisesRegex(ValueError,'nothing was sent'):seedance.submit(self.path,'one',self.root,self.db)
   mocked.assert_not_called()
 def test_crop_guide_in_actual_payload(self):
  from seedance import prepare_payload
  payload=prepare_payload(self.plan,self.root)
  self.assertEqual(len(payload['content']),4)  # product, reviewed studio, final guide
  self.assertIn('EVERY product-visible frame',payload['content'][0]['text'])
  self.assertTrue(payload['content'][-1]['image_url']['url'].startswith('data:image/png;base64,'))
  self.assertTrue((self.root/'assets/planning/video-crop-guide.json').is_file())
  import json
  guide=json.loads((self.root/'assets/planning/video-crop-guide.json').read_text())
  self.assertEqual(list(guide['crop_boxes']),['story','feed','feed-4x5','square'])
  self.assertEqual(guide['shared_core'],[0,280,720,1000])
 def test_unsupported_modes_and_missing_audio_pricing(self):
  import copy
  from seedance import prepare_payload
  for field,value in [('resolution','480p'),('resolution','1080p'),('ratio','16:9'),('generate_audio',False),('duration',5)]:
   p=copy.deepcopy(self.plan);p['parameters'][field]=value
   with self.assertRaises(ValueError):prepare_payload(p,self.root)
  p=copy.deepcopy(self.plan);p['pricing']['audio_included']=False
  with self.assertRaises(ValueError):prepare_payload(p,self.root)
 def test_feature_reserves_three_and_posts_twelve_seconds_once(self):
  import json
  from unittest.mock import patch
  from seedance import submit,sha,connect
  self.plan.update(video_format='feature')
  self.plan['parameters']['duration']=12;self.plan['pricing']['parameters']['duration']=12
  self.plan['shot_contract']['shots'][-1]['end']=12
  self.path.write_text(json.dumps(self.plan))
  self.cfg['pilot_video_authorization'].update(plan_sha256=sha(self.path),max_reserved_usd=3)
  (self.root/'config/workflow.json').write_text(json.dumps(self.cfg))
  (self.root/'data/state/reviews/2026-10-07-morning.json').write_text(json.dumps({'scent_assessment':{'revision':'15'},'motion_brief':{'revision':'r6','format':'feature'}}))
  def reply(path,payload):
   self.assertEqual(payload['duration'],12)
   with connect(self.db) as c:self.assertEqual(c.execute('SELECT reserved_usd FROM requests').fetchone()[0],3)
   return {'id':'feature-task'}
  with patch('seedance.api',side_effect=reply) as mocked:
   self.assertEqual(submit(self.path,'one',self.root,self.db)['reserved_usd'],3)
   with self.assertRaises(ValueError):submit(self.path,'one',self.root,self.db)
   self.assertEqual(mocked.call_count,1)
 def test_feature_cannot_use_short_reservation_or_invade_buffer(self):
  from seedance import reserve
  self.c=None
  cfg={'monthly_generation_cap_usd':30,'video_format_policy':{'monthly_planned_allowance_usd':2.5}}
  account={'balance_checked_at':datetime.now(timezone.utc).isoformat(),'verified_on':'2026-09-27','expires_at':(datetime.now(timezone.utc)+timedelta(days=1)).isoformat(),'model_activation_verified':True,'pack':'Dreamina-Seedance-2.0-pack-1000ktokens','remaining_pack_tokens':7000000}
  with self.assertRaisesRegex(ValueError,'Protected monthly budget'):reserve('feature','hash',account,cfg,self.db,duration=12,posting_day='2026-10-09')
 def test_queued_joint_selection_without_markers_reserves_and_sends_nothing(self):
  # AGENTS r136: the queued selection alone proves a joint row; review and plan carry no row_product_group
  from unittest.mock import patch
  from production_scope import effective_production
  queue={'jobs':[{'id':'2026-10-07-morning','source_row':1,'product_selection':{'members':[{'slug':'a','product':'A'},{'slug':'b','product':'B'}]}}]}
  with patch('production_scope.load_effective',return_value=(effective_production(queue,{}),{})),patch('seedance.api') as mocked:
   with self.assertRaisesRegex(ValueError,'Joint row-product video is not supported'):_seedance.submit(self.path,'one',self.root,self.db)
   mocked.assert_not_called()
  self.assertFalse(self.db.exists() and connect(self.db).execute('SELECT 1 FROM requests').fetchone())
 def test_joint_selection_adopted_after_reservation_releases_it_and_sends_nothing(self):
  from unittest.mock import patch
  from production_scope import effective_production
  single={'jobs':[{'id':'2026-10-07-morning','source_row':1}]}
  joint={'jobs':[{**single['jobs'][0],'product_selection':{'members':[{'slug':'a','product':'A'},{'slug':'b','product':'B'}]}}]}
  def current(root):  # the queue gains the joint selection once the reservation is committed
   reserved=self.db.exists() and connect(self.db).execute('SELECT 1 FROM requests').fetchone()
   return effective_production(joint if reserved else single,{}),{}
  with patch('production_scope.load_effective',side_effect=current),patch('seedance.api') as mocked:
   with self.assertRaisesRegex(ValueError,'nothing was sent'):_seedance.submit(self.path,'one',self.root,self.db)
   mocked.assert_not_called()
  with connect(self.db) as c:r=c.execute('SELECT status,actual_usd FROM requests').fetchone()
  self.assertEqual((r['status'],r['actual_usd']),('not_submitted',0))
 def test_unreadable_workbook_after_reservation_releases_it_and_sends_nothing(self):
  # a half-synced .xlsm at the final check: no live evidence, the reservation is released, nothing is sent
  from unittest.mock import patch
  from zipfile import BadZipFile
  from xml.etree.ElementTree import ParseError
  for error in (BadZipFile('File is not a zip file'),ParseError('not well-formed (invalid token)')):
   with self.subTest(error=type(error).__name__):
    if self.db.exists():self.db.unlink()
    def live(cfg,raw):
     reserved=self.db.exists() and connect(self.db).execute('SELECT 1 FROM requests').fetchone()
     if reserved:raise error
     return {**raw,'raw_assignment':'Quentin'}
    with patch('production_scope._live_row',side_effect=live),patch('seedance.api') as mocked:
     with self.assertRaisesRegex(ValueError,'nothing was sent'):_seedance.submit(self.path,'one',self.root,self.db)
     mocked.assert_not_called()
    with connect(self.db) as c:self.assertEqual(c.execute('SELECT status FROM requests').fetchone()['status'],'not_submitted')
 def test_live_reassignment_after_reservation_releases_it_and_sends_nothing(self):
  # AGENTS r128: the exact-Quentin live row is re-read just before the sole POST
  from unittest.mock import patch
  def live(cfg,raw):
   reserved=self.db.exists() and connect(self.db).execute('SELECT 1 FROM requests').fetchone()
   return {**raw,'raw_assignment':'Simon' if reserved else 'Quentin'}
  with patch('production_scope._live_row',side_effect=live),patch('seedance.api') as mocked:
   with self.assertRaisesRegex(ValueError,'nothing was sent'):_seedance.submit(self.path,'one',self.root,self.db)
   mocked.assert_not_called()
  with connect(self.db) as c:r=c.execute('SELECT status,actual_usd FROM requests').fetchone()
  self.assertEqual((r['status'],r['actual_usd']),('not_submitted',0))
 def test_unexpected_lookup_error_after_reservation_releases_it(self):
  from unittest.mock import patch
  real=_seedance.refuse_joint_video;calls=[]
  def flaky(*a):
   calls.append(1)
   if len(calls)>1:raise KeyError('members')  # a malformed queue entry at the final check
   return real(*a)
  with patch('seedance.refuse_joint_video',side_effect=flaky),patch('seedance.api') as mocked:
   with self.assertRaisesRegex(ValueError,'nothing was sent'):_seedance.submit(self.path,'one',self.root,self.db)
   mocked.assert_not_called()
  with connect(self.db) as c:self.assertEqual(c.execute('SELECT status FROM requests').fetchone()['status'],'not_submitted')
 def test_source_mutation_blocks(self):
  from seedance import prepare_payload
  (self.root/'prompt.txt').write_text('Changed after authorization')
  with self.assertRaises(ValueError):prepare_payload(self.plan,self.root)
 def test_reservation_precedes_single_post_and_duplicate_is_blocked(self):
  from unittest.mock import patch
  from seedance import submit,connect
  def reply(*args):
   with connect(self.db) as c:
    r=c.execute('SELECT * FROM requests').fetchone();self.assertEqual(r['status'],'submission_unknown');self.assertEqual(r['reserved_usd'],1)
   return {'id':'task-test'}
  with patch('seedance.api',side_effect=reply) as mocked:
   result=submit(self.path,'one',self.root,self.db);self.assertEqual(result['status'],'submitted')
   with self.assertRaises(ValueError):submit(self.path,'one',self.root,self.db)
   self.assertEqual(mocked.call_count,1)
 def test_submitted_composition_records_the_animated_studio_and_its_gate(self):
  # AGENTS r140: video delivery re-checks the animated studio's identity gate from this pinned record.
  from unittest.mock import patch
  from seedance import submit
  selected={'sha256':'s'*64,'role':'studio','path':'source.jpg','generation_binding':{'path':'b.json','sha256':'b'*64},
            'assessment_revision':'15','identity_gate':{'path':'gate.json','sha256':'g'*64}}
  with patch('video_studio_selection.validate',return_value=(selected,self.root/'source.jpg')),patch('seedance.api',return_value={'id':'task-test'}):
   self.assertEqual(submit(self.path,'one',self.root,self.db)['status'],'submitted')
  composition=json.loads((self.path.parent/'submitted-composition.json').read_text())
  self.assertEqual(composition['studio_source'],{k:v for k,v in selected.items() if k!='assessment_revision'})
 def test_timeout_retains_reservation_without_retry(self):
  from unittest.mock import patch
  from seedance import submit,connect
  with patch('seedance.api',side_effect=TimeoutError) as mocked:
   with self.assertRaises(ValueError):submit(self.path,'one',self.root,self.db)
   with self.assertRaises(ValueError):submit(self.path,'one',self.root,self.db)
   self.assertEqual(mocked.call_count,1)
  with connect(self.db) as c:
   row=c.execute('SELECT * FROM requests').fetchone();self.assertEqual(row['status'],'submission_unknown');self.assertEqual(row['reserved_usd'],1)
 def test_stale_creative_context_never_posts(self):
  import json
  from unittest.mock import patch
  from seedance import submit
  (self.root/'data/state/reviews/2026-10-07-morning.json').write_text(json.dumps({'scent_assessment':{'revision':'16'},'motion_brief':{'revision':'r6'}}))
  with patch('seedance.api') as mocked:
   with self.assertRaises(ValueError):submit(self.path,'one',self.root,self.db)
   mocked.assert_not_called()
 def test_changed_feedback_blocks_before_spending(self):
  import json
  from unittest.mock import patch
  from seedance import submit
  (self.root/'memory').mkdir()
  (self.root/'memory/feedback-rules.json').write_text(json.dumps({'revision':'new'}))
  with patch('seedance.api') as mocked:
   with self.assertRaisesRegex(ValueError,'Feedback rules changed'):submit(self.path,'one',self.root,self.db)
   mocked.assert_not_called()
  self.assertFalse(self.db.exists())



class AutomaticVideo(unittest.TestCase):
 """Quentin's automatic short-video mode: no per-request sign-off, but strict policy gates."""
 JOB='2026-10-06-morning'
 def tearDown(self):self.tmp.cleanup()
 def setUp(self):
  HDSubmission.setUp(self)  # same fixture; the attended tests are not re-run here
  from seedance import sha
  self.plan['job_id']=self.JOB;self.path.write_text(json.dumps(self.plan))
  from tests.scope_evidence import current_queue;current_queue(self,self.JOB,self.JOB+'--perfume-a',self.JOB+'--perfume-b')
  (self.root/f'data/state/reviews/{self.JOB}.json').write_text(json.dumps({'scent_assessment':{'revision':'15'},'motion_brief':{'revision':'r6'}}))
  (self.root/'data/state/day-plans').mkdir(parents=True)
  self.day_plan(self.JOB)
  self.cfg['pilot_video_authorization']={'enabled':False}
  self.cfg['video_automation']={'enabled':True,'max_reserved_usd_per_request':1.75,'pricing_max_age_hours':168}
  self.write_cfg()
  self.request='auto-'+self.JOB+'-'+sha(self.path)[:12]
 def day_plan(self,job):
  (self.root/'data/state/day-plans/2026-10-06.json').write_text(json.dumps({'video_job':job}))
 def write_cfg(self):
  (self.root/'config/workflow.json').write_text(json.dumps(self.cfg))
 def submit(self,request=None):
  from unittest.mock import patch
  import seedance
  with patch('seedance.api',return_value={'id':'task-auto'}) as mocked:
   try:return seedance.submit(self.path,request or self.request,self.root,self.db),mocked
   except ValueError as e:return e,mocked
 def test_selected_job_generates_without_per_request_signoff(self):
  result,mocked=self.submit()
  self.assertEqual(result['status'],'submitted');mocked.assert_called_once()
 def choose_child(self,slug):
  from seedance import sha
  job=self.JOB+'--'+slug
  self.plan['shot_contract']['shots'][0]['action']+=' Distinct composition for '+slug+'.'
  self.plan['job_id']=job;self.path.write_text(json.dumps(self.plan))
  (self.root/f'data/state/reviews/{job}.json').write_text((self.root/f'data/state/reviews/{self.JOB}.json').read_text())
  self.day_plan(job);self.request='auto-'+job+'-'+sha(self.path)[:12]
  return job
 def test_child_selected_video_counts_against_parent_and_siblings_day(self):
  from seedance import posting_day_of
  self.choose_child('perfume-a')
  result,mocked=self.submit()
  self.assertEqual(result['status'],'submitted');mocked.assert_called_once()
  with connect(self.db) as c:
   self.assertEqual(c.execute('SELECT posting_day FROM requests').fetchone()['posting_day'],'2026-10-06')
   c.execute("UPDATE requests SET status='succeeded',actual_usd=.6,usage_tokens=87300")
  self.choose_child('perfume-b')
  err,mocked=self.submit();self.assertIn('already requested for this posting day',str(err));mocked.assert_not_called()
  self.assertEqual(posting_day_of(self.JOB),posting_day_of(self.plan['job_id']))
 def test_parent_request_also_blocks_later_selected_child(self):
  self.submit()
  with connect(self.db) as c:c.execute("UPDATE requests SET status='succeeded',actual_usd=.6,usage_tokens=87300")
  self.choose_child('perfume-a')
  err,mocked=self.submit();self.assertIn('already requested for this posting day',str(err));mocked.assert_not_called()
 def test_child_requires_exact_day_plan_selection_and_safe_slug(self):
  from seedance import posting_day_of
  self.choose_child('perfume-a');self.day_plan(self.JOB)
  err,mocked=self.submit();self.assertIn('day plan',str(err));mocked.assert_not_called()
  for suffix in ('--../bad','--bad--slug','--bad_underscore','--','--Bad','--good\n'):
   self.assertIsNone(posting_day_of(self.JOB+suffix))
 def test_second_automatic_request_for_the_same_day_is_refused(self):
  self.submit()
  with connect(self.db) as c:c.execute("UPDATE requests SET status='succeeded',actual_usd=.6,usage_tokens=87300")
  import copy;other=copy.deepcopy(self.plan);other['shot_contract']['shots'][0]['action']='A genuinely different second idea; bottle held steady.'
  self.path.write_text(json.dumps(other))
  from seedance import sha
  err,mocked=self.submit('auto-'+self.JOB+'-'+sha(self.path)[:12])
  self.assertIn('already requested for this posting day',str(err));mocked.assert_not_called()
 def test_refusals_never_call_the_api(self):
  cases=[('job not chosen by day plan',lambda:self.day_plan('2026-10-06-evening'),'day plan'),
         ('wrong request id',lambda:None,'request id')]
  for name,mutate,expect in cases:
   with self.subTest(name):
    self.setUp();mutate()
    err,mocked=self.submit('auto-wrong' if name=='wrong request id' else None)
    self.assertIsInstance(err,ValueError);mocked.assert_not_called()
 def test_mode_off_or_master_switch_off_refuses(self):
  self.cfg['video_automation']['enabled']=False;self.write_cfg()
  err,mocked=self.submit();self.assertIn('authorization',str(err));mocked.assert_not_called()
  self.cfg['video_automation']['enabled']=True;self.cfg['paid_generation_enabled']=False;self.write_cfg()
  err,mocked=self.submit();self.assertIn('master switch',str(err));mocked.assert_not_called()
 def test_features_still_need_attended_authorization(self):
  from seedance import automatic_authorized
  with self.assertRaisesRegex(ValueError,'shorts only'):
   automatic_authorized(self.cfg,dict(self.plan,video_format='feature'),self.request,'0'*64,12,self.root)
 def test_day_plan_changed_before_post_sends_nothing(self):
  from unittest.mock import patch
  import seedance
  real=seedance.reserve
  def reserve_then_replan(*a,**k):
   r=real(*a,**k);self.day_plan('2026-10-06-evening');return r
  with patch('seedance.reserve',side_effect=reserve_then_replan):
   err,mocked=self.submit()
  self.assertIn('nothing was sent',str(err));mocked.assert_not_called()


class AutomaticVideoReviewFindings(unittest.TestCase):
 JOB=AutomaticVideo.JOB
 def setUp(self):AutomaticVideo.setUp(self)
 def tearDown(self):self.tmp.cleanup()
 day_plan=AutomaticVideo.day_plan;write_cfg=AutomaticVideo.write_cfg;submit=AutomaticVideo.submit
 def test_budget_lowered_after_reservation_stops_the_post(self):
  from unittest.mock import patch
  import seedance
  real=seedance.reserve
  def reserve_then_cut_budget(*a,**k):
   r=real(*a,**k);self.cfg['video_format_policy']['monthly_planned_allowance_usd']=0;self.write_cfg();return r
  with patch('seedance.reserve',side_effect=reserve_then_cut_budget):
   err,mocked=self.submit()
  self.assertIn('nothing was sent',str(err));mocked.assert_not_called()
 def test_attended_feature_uses_up_the_day_for_automatic_shorts(self):
  with connect(self.db) as c:
   c.execute("INSERT INTO requests(id,month,created,status,reserved_usd,actual_usd,pack_reserved,task_id,request_hash,usage_tokens,posting_day) VALUES('attended-feature','2026-10',?,'succeeded',3,1.8,697675,'t','h-feature',260000,'2026-10-06')",(datetime.now(timezone.utc).isoformat(),))
  err,mocked=self.submit()
  self.assertIn('already requested for this posting day',str(err));mocked.assert_not_called()
 def test_relaxed_pricing_age_is_for_automatic_requests_only(self):
  from datetime import datetime,timedelta,timezone
  from seedance import prepare_payload
  self.plan['pricing']['checked_at']=(datetime.now(timezone.utc)-timedelta(days=6)).isoformat()
  prepare_payload(self.plan,self.root,automatic=True)  # within the 7-day automatic allowance
  with self.assertRaisesRegex(ValueError,'stale'):prepare_payload(self.plan,self.root,automatic=False)

 def test_attended_request_after_automatic_needs_an_explicit_reason(self):
  from seedance import spending_checks
  self.submit()
  with connect(self.db) as c:c.execute("UPDATE requests SET status='succeeded',actual_usd=.6,usage_tokens=87300")
  account=json.loads((self.root/'data/state/byteplus-account.json').read_text())
  with connect(self.db) as c:
   with self.assertRaisesRegex(ValueError,'already requested'):
    spending_checks(c,'attended-2','h2',account,self.cfg,4,posting_day='2026-10-06')
   self.cfg['pilot_video_authorization']={'enabled':True,'additional_video_basis':'Quentin asked for one replacement'}
   spending_checks(c,'attended-2','h2',account,self.cfg,4,posting_day='2026-10-06')
 def test_unassigned_history_holds_automatic_spending_until_backfilled(self):
  from seedance import backfill_posting_days
  with connect(self.db) as c:
   c.execute("INSERT INTO requests(id,month,created,status,reserved_usd,actual_usd,pack_reserved,task_id,request_hash,usage_tokens) VALUES('legacy','2026-10',?,'succeeded',1,.6,232559,'t','h-legacy',87300)",(datetime.now(timezone.utc).isoformat(),))
  err,mocked=self.submit();self.assertIn('backfill',str(err));mocked.assert_not_called()
  legacy=self.root/'outputs/2026-10-06-evening/video-r1';legacy.mkdir(parents=True)
  (legacy/'submission.json').write_text(json.dumps({'id':'legacy'}))
  self.assertEqual(backfill_posting_days(self.db,self.root),{'assigned':{'legacy':'2026-10-06'},'unassigned':[]})
  err,mocked=self.submit();self.assertIn('already requested for this posting day',str(err));mocked.assert_not_called()


# AGENTS r129: the prepaid balance snapshot no longer admits or refuses paid video. The account
# file is legacy model-activation evidence only; every other spending gate is unchanged.
def historical_accounts():
 now=datetime.now(timezone.utc)
 base={'model_activation_verified':True}
 full={'balance_checked_at':now.isoformat(),'verified_on':'2026-09-27','expires_at':(now+timedelta(days=30)).isoformat(),
  'pack':'Dreamina-Seedance-2.0-pack-1000ktokens','remaining_pack_tokens':7_000_000,**base}
 return {
  'thirty_day_old_snapshot':dict(full,balance_checked_at=(now-timedelta(days=30)).isoformat()),
  'only_verified_on_long_ago':{k:v for k,v in dict(full,verified_on='2026-09-27').items() if k!='balance_checked_at'},
  'no_balance_fields':dict(base),
  'zero_tokens':dict(full,remaining_pack_tokens=0),
  'one_token':dict(full,remaining_pack_tokens=1),
  'expired_package':dict(full,expires_at=(now-timedelta(days=1)).isoformat()),
  'malformed_dates':dict(full,balance_checked_at='not-a-date',expires_at='never',verified_on=''),
  'naive_expiry':dict(full,expires_at='2026-12-25T23:59:59'),
  'other_pack_name':dict(full,pack='some-other-pack'),
  'non_numeric_tokens':dict(full,remaining_pack_tokens='plenty'),
 }

class PrepaidSnapshotRemoved(unittest.TestCase):
 def setUp(self):
  self.t=tempfile.TemporaryDirectory();self.db=Path(self.t.name)/'spend.db'
  self.c={'monthly_generation_cap_usd':30,'video_format_policy':{'monthly_planned_allowance_usd':20}}
 def tearDown(self):self.t.cleanup()
 def test_historical_balance_state_no_longer_blocks_attended_or_automatic(self):
  auto=dict(self.c,video_automation={'enabled':True,'max_reserved_usd_per_request':1.75})
  for i,(name,account) in enumerate(historical_accounts().items()):
   with self.subTest(name):
    r=reserve('att-'+name,'h-att-'+name,account,self.c,self.db,posting_day='2030-03-%02d'%(i+1))
    self.assertEqual(r['reserved_usd'],1)
    with connect(self.db) as c:c.execute("UPDATE requests SET status='not_submitted',actual_usd=0")
    r=_seedance.reserve('auto-'+name,'h-auto-'+name,account,auto,self.db,duration=7,automatic_day='2030-04-%02d'%(i+1))
    self.assertEqual(r['reserved_usd'],1.75)
    with connect(self.db) as c:c.execute("UPDATE requests SET status='not_submitted',actual_usd=0")
 def test_large_recent_token_usage_does_not_block_within_usd_cap(self):
  recent=(datetime.now(timezone.utc)-timedelta(hours=2)).isoformat()
  with connect(self.db) as c:
   c.execute("INSERT INTO requests(id,month,created,status,reserved_usd,actual_usd,pack_reserved,task_id,request_hash,usage_tokens,posting_day) VALUES('big','2026-10',?,'succeeded',1,.6,232559,'t','h-big',9_000_000,'2029-12-01')",(recent,))
  self.assertEqual(reserve('next','h-next',historical_accounts()['zero_tokens'],self.c,self.db)['reserved_usd'],1)
 def test_leftover_confirmation_and_snapshot_settings_change_nothing(self):
  now=datetime.now(timezone.utc);account=historical_accounts()['thirty_day_old_snapshot']
  self.c['attended_quota_confirmation']={'request_id':'someone-else','confirmed_at':(now-timedelta(days=2)).isoformat(),
   'expires_at':(now-timedelta(days=1)).isoformat(),'source':'explicit_user_confirmation','basis':'old waiver','max_reserved_usd':1.25,'account_snapshot_sha256':'0'*64}
  self.c['video_automation']={'enabled':True,'max_reserved_usd_per_request':1.75,'balance_snapshot_max_age_days':0,'min_projected_pack_tokens':10**12}
  self.assertEqual(reserve('six','h6',account,self.c,self.db,duration=6)['reserved_usd'],1.5)
  with connect(self.db) as c:c.execute("UPDATE requests SET status='succeeded',actual_usd=.6")
  self.assertEqual(_seedance.reserve('auto','ha',account,self.c,self.db,duration=4,automatic_day='2030-05-01')['reserved_usd'],1)
  with connect(self.db) as c:c.execute("UPDATE requests SET status='succeeded',actual_usd=.6")
  # A confirmation grants nothing either: the posting-day ceiling still refuses a second request.
  self.c['attended_quota_confirmation'].update(request_id='second',expires_at=(now+timedelta(hours=1)).isoformat(),confirmed_at=now.isoformat())
  with self.assertRaisesRegex(ValueError,'already requested'):
   _seedance.reserve('second','h2',account,self.c,self.db,posting_day='2030-05-01')
 def test_receipt_claims_ledger_basis_and_no_balance_time(self):
  r=reserve('one','hash',historical_accounts()['no_balance_fields'],self.c,self.db)
  self.assertNotIn('balance_checked_at',r)
  self.assertEqual(r['quota_basis'],'monthly_usd_ledger_cap')
  self.assertEqual((r['protected_buffer_usd'],r['reserved_usd']),(10,1))
 def test_pack_reserved_ledger_column_is_still_recorded(self):
  account=historical_accounts()['no_balance_fields']
  reserve('four','h4',account,self.c,self.db,duration=4)
  with connect(self.db) as c:c.execute("UPDATE requests SET status='not_submitted',actual_usd=0")
  reserve('seven','h7',account,self.c,self.db,duration=7)
  with connect(self.db) as c:
   self.assertEqual(dict(c.execute('SELECT id,pack_reserved FROM requests').fetchall()),{'four':232559,'seven':406977})
 def test_missing_or_false_activation_still_refuses(self):
  for account in ({},{'model_activation_verified':False},{'model_activation_verified':None},
                  {'model_activation_verified':'true'},dict(historical_accounts()['thirty_day_old_snapshot'],model_activation_verified=False),[],None):
   with self.subTest(account=account),self.assertRaisesRegex(ValueError,'(?i)activat'):
    reserve('one','hash',account,self.c,self.db)
  self.assertFalse(connect(self.db).execute('SELECT 1 FROM requests').fetchone())
 def test_unchanged_spending_gates_still_refuse(self):
  account=historical_accounts()['zero_tokens']
  self.c['video_format_policy']['monthly_planned_allowance_usd']=0.5
  with self.assertRaisesRegex(ValueError,'Protected monthly budget'):reserve('cap','h',account,self.c,self.db)
  self.c['video_format_policy']['monthly_planned_allowance_usd']=20;self.c['monthly_generation_cap_usd']=31
  with self.assertRaisesRegex(ValueError,'Only 4–7'):reserve('three','h3',account,self.c,self.db,duration=3)
  with self.assertRaisesRegex(ValueError,'Automatic video mode is off'):
   _seedance.reserve('off','hoff',account,self.c,self.db,automatic_day='2030-06-01')
  with self.assertRaisesRegex(ValueError,'scheduled job id'):_seedance.reserve('noday','hnd',account,self.c,self.db)
  reserve('one','hash',account,self.c,self.db,posting_day='2030-06-02')
  with self.assertRaisesRegex(ValueError,'never resubmit'):reserve('one','other',account,self.c,self.db,posting_day='2030-06-03')
  with self.assertRaisesRegex(ValueError,'never resubmit'):reserve('dup','hash',account,self.c,self.db,posting_day='2030-06-03')
  with self.assertRaisesRegex(ValueError,'unresolved'):reserve('next','hn',account,self.c,self.db,posting_day='2030-06-04')
  with connect(self.db) as c:c.execute("UPDATE requests SET status='succeeded',actual_usd=.6")
  with self.assertRaisesRegex(ValueError,'already requested'):reserve('same-day','hs',account,self.c,self.db,posting_day='2030-06-02')
  self.c['pilot_video_authorization']={'additional_video_basis':'Quentin asked for one replacement'}
  self.assertEqual(reserve('same-day','hs',account,self.c,self.db,posting_day='2030-06-02')['reserved_usd'],1)


class PrepaidSnapshotRemovedSubmission(unittest.TestCase):
 """End to end with the provider mocked: historical balance state never blocks, other gates do."""
 def setUp(self):HDSubmission.setUp(self)
 def tearDown(self):self.tmp.cleanup()
 def account(self,data):
  path=self.root/'data/state/byteplus-account.json'
  if data is None:path.unlink(missing_ok=True)
  else:path.write_text(json.dumps(data))
 def test_stale_zero_expired_snapshot_submits_once_without_balance_claims(self):
  from unittest.mock import patch
  import seedance
  now=datetime.now(timezone.utc)
  self.account({'balance_checked_at':(now-timedelta(days=40)).isoformat(),'verified_on':'2026-09-27','expires_at':(now-timedelta(days=1)).isoformat(),
   'model_activation_verified':True,'pack':'Dreamina-Seedance-2.0-pack-1000ktokens','remaining_pack_tokens':0})
  with patch('seedance.api',return_value={'id':'task-ok'}) as mocked:
   result=seedance.submit(self.path,'one',self.root,self.db)
   with self.assertRaises(ValueError):seedance.submit(self.path,'one',self.root,self.db)
  self.assertEqual(mocked.call_count,1);self.assertEqual(result['status'],'submitted')
  receipt=json.loads((self.root/'submission.json').read_text())
  self.assertNotIn('balance_checked_at',receipt);self.assertEqual(receipt['quota_basis'],'monthly_usd_ledger_cap')
  self.assertEqual((receipt['reserved_usd'],receipt['task_id']),(1,'task-ok'))
 def test_activation_only_account_submits(self):
  from unittest.mock import patch
  import seedance
  self.account({'model_activation_verified':True})
  with patch('seedance.api',return_value={'id':'task-ok'}) as mocked:
   self.assertEqual(seedance.submit(self.path,'one',self.root,self.db)['status'],'submitted')
  mocked.assert_called_once()
 def test_missing_activation_evidence_never_reserves_or_posts(self):
  from unittest.mock import patch
  import seedance
  for data in (None,{'remaining_pack_tokens':7_000_000},{'model_activation_verified':False}):
   with self.subTest(data=data):
    self.account(data)
    with patch('seedance.api') as mocked:
     with self.assertRaises(ValueError):seedance.submit(self.path,'one',self.root,self.db)
     mocked.assert_not_called()
    self.assertFalse(self.db.exists() and connect(self.db).execute('SELECT 1 FROM requests').fetchone())
 def test_activation_withdrawn_after_reservation_sends_nothing(self):
  from unittest.mock import patch
  import seedance
  real=seedance.reserve
  for data in (None,{'model_activation_verified':False},'not json'):
   with self.subTest(data=data):
    with connect(self.db) as c:c.execute('DELETE FROM requests')
    self.account({'model_activation_verified':True})
    def reserve_then_withdraw(*a,**k):
     r=real(*a,**k)
     if data=='not json':(self.root/'data/state/byteplus-account.json').write_text('{')
     else:self.account(data)
     return r
    with patch('seedance.reserve',side_effect=reserve_then_withdraw),patch('seedance.api') as mocked:
     with self.assertRaisesRegex(ValueError,'nothing was sent'):seedance.submit(self.path,'one',self.root,self.db)
     mocked.assert_not_called()
    with connect(self.db) as c:self.assertEqual(c.execute('SELECT status FROM requests').fetchone()['status'],'not_submitted')


class PrepaidSnapshotRemovedAutomatic(unittest.TestCase):
 JOB=AutomaticVideo.JOB
 def setUp(self):AutomaticVideo.setUp(self)
 def tearDown(self):self.tmp.cleanup()
 day_plan=AutomaticVideo.day_plan;write_cfg=AutomaticVideo.write_cfg;submit=AutomaticVideo.submit
 def test_twenty_day_old_zero_balance_generates_selected_short(self):
  now=datetime.now(timezone.utc)
  (self.root/'data/state/byteplus-account.json').write_text(json.dumps({'balance_checked_at':(now-timedelta(days=20)).isoformat(),
   'verified_on':'2026-09-27','expires_at':(now-timedelta(hours=1)).isoformat(),'model_activation_verified':True,'pack':'other','remaining_pack_tokens':0}))
  for key in ('balance_snapshot_max_age_days','min_projected_pack_tokens'):self.cfg['video_automation'].pop(key,None)
  self.write_cfg()
  result,mocked=self.submit()
  self.assertEqual(result['status'],'submitted');mocked.assert_called_once()
  self.assertEqual(result['quota_basis'],'monthly_usd_ledger_cap');self.assertNotIn('balance_checked_at',result)
 def test_automatic_mode_switched_off_after_reservation_sends_nothing(self):
  from unittest.mock import patch
  import seedance
  real=seedance.reserve
  def reserve_then_disable(*a,**k):
   r=real(*a,**k);self.cfg['video_automation']['enabled']=False;self.write_cfg();return r
  with patch('seedance.reserve',side_effect=reserve_then_disable):
   err,mocked=self.submit()
  self.assertIn('nothing was sent',str(err));mocked.assert_not_called()
  with connect(self.db) as c:self.assertEqual(tuple(c.execute('SELECT status,actual_usd FROM requests').fetchone()),('not_submitted',0))
 def test_stale_pricing_still_refuses_automatic_submission(self):
  from seedance import sha
  self.plan['pricing']['checked_at']=(datetime.now(timezone.utc)-timedelta(days=8)).isoformat()
  self.path.write_text(json.dumps(self.plan));self.request='auto-'+self.JOB+'-'+sha(self.path)[:12]
  self.day_plan(self.JOB)
  err,mocked=self.submit();self.assertIn('Pricing verification is stale',str(err));mocked.assert_not_called()

 def test_unscheduled_job_or_unassigned_history_blocks_attended_spending_too(self):
  from seedance import spending_checks
  account=json.loads((self.root/'data/state/byteplus-account.json').read_text())
  with connect(self.db) as c:
   with self.assertRaisesRegex(ValueError,'scheduled job id'):
    spending_checks(c,'pilot-x','hx',account,self.cfg,4)
   c.execute("INSERT INTO requests(id,month,created,status,reserved_usd,actual_usd,pack_reserved,task_id,request_hash,usage_tokens) VALUES('legacy','2026-10',?,'succeeded',1,.6,232559,'t','h-legacy',87300)",(datetime.now(timezone.utc).isoformat(),))
   with self.assertRaisesRegex(ValueError,'backfill'):
    spending_checks(c,'attended-x','hy',account,self.cfg,4,posting_day='2026-10-08')


if __name__=='__main__':unittest.main()

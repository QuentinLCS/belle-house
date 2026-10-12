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
 def test_quota_and_staleness(self):
  self.a['remaining_pack_tokens']=1
  with self.assertRaises(ValueError):reserve('one','hash',self.a,self.c,self.db)
  self.a['balance_checked_at']=(datetime.now(timezone.utc)-timedelta(days=2)).isoformat()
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
 def test_snapshot_already_includes_older_usage(self):
  old=(datetime.now(timezone.utc)-timedelta(days=10)).isoformat()
  with connect(self.db) as c:
   c.execute('INSERT INTO requests(id,month,created,status,reserved_usd,actual_usd,pack_reserved,task_id,request_hash,usage_tokens,posting_day) VALUES(?,?,?,?,?,?,?,?,?,?,\'2029-12-01\')',('old','2000-01',old,'succeeded',1,.6,9_000_000,'t','h-old',9_000_000))
  self.a['remaining_pack_tokens']=300_000
  reserve('one','hash',self.a,self.c,self.db)  # the 10-day-old request is inside the snapshot
 def test_recent_requests_within_provider_lag_are_subtracted_using_actual_tokens(self):
  recent=(datetime.now(timezone.utc)-timedelta(days=2)).isoformat()
  with connect(self.db) as c:
   c.execute('INSERT INTO requests(id,month,created,status,reserved_usd,actual_usd,pack_reserved,task_id,request_hash,usage_tokens,posting_day) VALUES(?,?,?,?,?,?,?,?,?,?,\'2029-12-01\')',('recent','2000-01',recent,'succeeded',1,.6,232559,'t','h-recent',100_000))
  self.a['remaining_pack_tokens']=332_558
  with self.assertRaises(ValueError):reserve('one','hash',self.a,self.c,self.db)
  self.a['remaining_pack_tokens']=332_559
  reserve('one','hash',self.a,self.c,self.db)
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
 def test_attended_confirmation_is_request_snapshot_and_amount_bound(self):
  import json,hashlib
  now=datetime.now(timezone.utc);self.a['balance_checked_at']=(now-timedelta(days=2)).isoformat()
  confirmation={'request_id':'one','confirmed_at':now.isoformat(),'expires_at':(now+timedelta(hours=1)).isoformat(),
   'source':'explicit_user_confirmation','basis':'User confirms this attended request has prepaid coverage',
   'max_reserved_usd':1,'account_snapshot_sha256':hashlib.sha256(json.dumps(self.a,sort_keys=True).encode()).hexdigest()}
  self.c['attended_quota_confirmation']=confirmation
  with self.assertRaises(ValueError):reserve('other','hash',self.a,self.c,self.db)
  with self.assertRaises(ValueError):reserve('one','hash',self.a,self.c,self.db,duration=12)
  self.a['remaining_pack_tokens']+=1
  with self.assertRaises(ValueError):reserve('one','hash',self.a,self.c,self.db)
  self.a['remaining_pack_tokens']-=1
  confirmation['expires_at']=(now-timedelta(seconds=1)).isoformat()
  with self.assertRaises(ValueError):reserve('one','hash',self.a,self.c,self.db)
  confirmation['expires_at']=(now+timedelta(hours=1)).isoformat()
  result=reserve('one','hash',self.a,self.c,self.db)
  self.assertEqual(result['quota_basis'],'user_confirmation_with_conservative_prior_snapshot')
  self.assertEqual(result['balance_checked_at'],self.a['balance_checked_at'])
  with self.assertRaises(ValueError):reserve('one','hash',self.a,self.c,self.db)

 def test_attended_short_confirmation_matches_duration_without_waiving_other_gates(self):
  import hashlib
  now=datetime.now(timezone.utc)
  self.a['balance_checked_at']=(now-timedelta(days=2)).isoformat()
  confirmation={'request_id':'replacement','confirmed_at':now.isoformat(),'expires_at':(now+timedelta(hours=1)).isoformat(),
   'source':'explicit_user_confirmation','basis':'User waives a fresh balance check for this replacement',
   'max_reserved_usd':1.5,'account_snapshot_sha256':hashlib.sha256(json.dumps(self.a,sort_keys=True).encode()).hexdigest()}
  self.c['attended_quota_confirmation']=confirmation
  self.c['video_automation']={'enabled':True,'balance_snapshot_max_age_days':1,'min_projected_pack_tokens':1000000}
  with self.assertRaisesRegex(ValueError,'stale'):
   reserve('replacement','hash',self.a,self.c,self.db,duration=6,automatic_day='2030-01-01')
  for amount,duration in [(1,6),(1.75,6),(3,12)]:
   confirmation['max_reserved_usd']=amount
   with self.subTest(amount=amount,duration=duration),self.assertRaisesRegex(ValueError,'stale'):
    reserve('replacement','hash',self.a,self.c,self.db,duration=duration)
  confirmation['max_reserved_usd']=1.5
  with self.assertRaisesRegex(ValueError,'stale'):reserve('other','hash',self.a,self.c,self.db,duration=6)
  self.c['monthly_generation_cap_usd']=1
  with self.assertRaisesRegex(ValueError,'budget'):reserve('replacement','hash',self.a,self.c,self.db,duration=6)
  self.c['monthly_generation_cap_usd']=30
  result=reserve('replacement','hash',self.a,self.c,self.db,duration=6)
  self.assertEqual(result['reserved_usd'],1.5)
  self.assertEqual(result['balance_checked_at'],self.a['balance_checked_at'])
  with self.assertRaises(ValueError):reserve('replacement','hash',self.a,self.c,self.db,duration=6)

 def test_attended_seven_second_confirmation_boundary(self):
  import hashlib
  now=datetime.now(timezone.utc);self.a['balance_checked_at']=(now-timedelta(days=2)).isoformat()
  self.c['attended_quota_confirmation']={'request_id':'seven','confirmed_at':now.isoformat(),'expires_at':(now+timedelta(hours=1)).isoformat(),
   'source':'explicit_user_confirmation','basis':'Scoped balance refresh waiver','max_reserved_usd':1.75,
   'account_snapshot_sha256':hashlib.sha256(json.dumps(self.a,sort_keys=True).encode()).hexdigest()}
  self.assertEqual(reserve('seven','hash',self.a,self.c,self.db,duration=7)['reserved_usd'],1.75)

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
  # The cancelled request no longer consumes prepaid quota.
  account=json.loads((self.root/'data/state/byteplus-account.json').read_text());account['remaining_pack_tokens']=300_000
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
  self.cfg['video_automation']={'enabled':True,'max_reserved_usd_per_request':1.75,'balance_snapshot_max_age_days':14,'min_projected_pack_tokens':1_000_000,'pricing_max_age_hours':168}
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
 def test_stale_balance_is_projected_conservatively(self):
  from datetime import datetime,timedelta,timezone
  account=json.loads((self.root/'data/state/byteplus-account.json').read_text())
  account['balance_checked_at']=(datetime.now(timezone.utc)-timedelta(days=5)).isoformat();account['remaining_pack_tokens']=1_400_000
  (self.root/'data/state/byteplus-account.json').write_text(json.dumps(account))
  result,_=self.submit();self.assertEqual(result['quota_basis'],'ledger_projected_prior_snapshot')
 def test_too_old_or_too_low_balance_refuses(self):
  from datetime import datetime,timedelta,timezone
  path=self.root/'data/state/byteplus-account.json';account=json.loads(path.read_text())
  account['balance_checked_at']=(datetime.now(timezone.utc)-timedelta(days=20)).isoformat();path.write_text(json.dumps(account))
  err,mocked=self.submit();self.assertIn('stale',str(err));mocked.assert_not_called()
  account['balance_checked_at']=(datetime.now(timezone.utc)-timedelta(days=5)).isoformat();account['remaining_pack_tokens']=1_100_000;path.write_text(json.dumps(account))
  err,mocked=self.submit();self.assertIn('safety floor',str(err));mocked.assert_not_called()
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

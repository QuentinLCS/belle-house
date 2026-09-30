import unittest,tempfile,sys,sqlite3
from pathlib import Path
from datetime import datetime,timezone,timedelta
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
import automation_policy as p
class Policy(unittest.TestCase):
 def setUp(self):
  self.c=sqlite3.connect(':memory:');self.c.row_factory=sqlite3.Row;p.init(self.c)
  self.cfg={'automation_policy':{'workflow_approved':True,'worker_ready':True,'review_window_hours':24}}
  self.j={'id':'a','can_approve':True,'pending_events':0,'review_signature':'sig','review_context':'context','decision':{'version':0},'assets':[{'stage':'final','file':{'sha256':'h'},'qa':{'status':'passed','sha256':'h','context':'context'},'comments':[]}]}
  p.set_enabled(self.c,self.cfg,True,0);self.c.commit();self.t=datetime.now(timezone.utc)
 def test_window_and_restart(self):
  self.assertFalse(p.evaluate(self.c,self.cfg,self.j,self.t)['accepted'])
  self.assertFalse(p.evaluate(self.c,self.cfg,self.j,self.t+timedelta(hours=23))['accepted'])
  self.assertTrue(p.evaluate(self.c,self.cfg,self.j,self.t+timedelta(hours=24))['accepted'])
  self.j['review_signature']='new';self.assertFalse(p.evaluate(self.c,self.cfg,self.j,self.t+timedelta(hours=25))['accepted'])
 def test_image_batch_can_advance_without_marking_video_complete(self):
  self.j.update(delivery_ready=False,delivery_batch_ready=True,delivery_partial=True)
  cfg={'automation_policy':{'mode':'auto_accept_after_qa','workflow_approved':True}}
  self.assertTrue(p.evaluate(self.c,cfg,self.j,self.t)['accepted'])
  self.assertFalse(self.j['delivery_ready'])
  self.assertTrue(p.current(self.c,cfg,self.j))
  self.j['review_signature']='video-added'
  self.assertFalse(p.current(self.c,cfg,self.j))
  self.j['assets'][0]['qa']['status']='pending'
  self.assertFalse(p.evaluate(self.c,cfg,self.j,self.t)['accepted'])
 def test_rejection_comment_and_qa(self):
  for change in [{'comments':[{'text':'change it'}]},{'review':{'choice':'reject'}},{'qa':{'status':'passed','sha256':'old'}}]:
   old=self.j['assets'][0].copy();self.j['assets'][0].update(change)
   self.assertFalse(p.evaluate(self.c,self.cfg,self.j,self.t)['accepted']);self.j['assets'][0]=old
 def test_off_invalidates_acceptance(self):
  p.evaluate(self.c,self.cfg,self.j,self.t);self.c.commit()
  p.set_enabled(self.c,self.cfg,False,1);self.c.commit()
  self.assertFalse(p.evaluate(self.c,self.cfg,self.j,self.t+timedelta(days=2))['accepted'])
 def test_enable_requires_workflow_and_worker(self):
  self.c.commit()
  for k in ['workflow_approved','worker_ready']:
   cfg={'automation_policy':{**self.cfg['automation_policy'],k:False}}
   with self.assertRaises(ValueError):p.set_enabled(self.c,cfg,True,1)
   self.c.rollback()
 def test_feedback_resets_timer(self):
  p.evaluate(self.c,self.cfg,self.j,self.t);self.j['pending_events']=1
  self.assertFalse(p.evaluate(self.c,self.cfg,self.j,self.t+timedelta(days=2))['accepted'])
  self.j['pending_events']=0;self.j['decision']['version']+=1
  self.assertEqual(p.evaluate(self.c,self.cfg,self.j,self.t+timedelta(days=2))['status'],'waiting')
 def test_explicit_after_qa_mode_accepts_without_background_worker_or_human_vote(self):
  self.c.commit();cfg={'automation_policy':{'mode':'auto_accept_after_qa','workflow_approved':True,'worker_ready':False}}
  p.set_enabled(self.c,cfg,True,1);self.c.commit()
  result=p.evaluate(self.c,cfg,self.j,self.t)
  self.assertTrue(result['accepted']);self.assertTrue(p.current(self.c,cfg,self.j))
  self.assertEqual(self.j['decision'],{'version':0})
  self.j['assets'][0]['file']['sha256']='changed'
  self.assertFalse(p.current(self.c,cfg,self.j))
 def test_immediate_acceptance_still_requires_qa_and_holds_comments(self):
  cfg={'automation_policy':{'mode':'auto_accept_after_qa','workflow_approved':True,'worker_ready':False}}
  self.j['assets'][0]['comments']=[{'text':'Change this'}]
  self.assertFalse(p.evaluate(self.c,cfg,self.j,self.t)['accepted'])
if __name__=='__main__':unittest.main()

class PickedDeliveryPolicy(Policy):
 def test_automated_video_advisories_accept_but_rejection_and_changed_bytes_hold(self):
  from media_qa import AUTOMATED_VIDEO_CHECKS
  self.cfg['automation_policy']['mode']='auto_accept_after_qa'
  self.cfg['video_qa_policy']={'unavailable_perceptual_checks':'advisory','authorization_basis':'User automatic release'}
  a=self.j['assets'][0];a['role']='video'
  a['qa'].update(status='passed_automated',checks=dict.fromkeys(AUTOMATED_VIDEO_CHECKS,True),advisories=['audio_listening','normal_speed_playback'],known_defects=[],report='qa.json',report_sha256='report-hash')
  self.assertTrue(p.evaluate(self.c,self.cfg,self.j,self.t)['accepted'])
  self.assertTrue(p.current(self.c,self.cfg,self.j))
  a['review']={'choice':'reject'}
  self.assertFalse(p.current(self.c,self.cfg,self.j))
  a['review']={};a['file']['sha256']='new'
  self.assertFalse(p.current(self.c,self.cfg,self.j))
 def test_source_hold_never_starts_policy_acceptance(self):
  self.j['delivery_ready']=False
  self.assertEqual(p.evaluate(self.c,self.cfg,self.j,self.t)['status'],'not_ready')
 def test_picked_draft_requires_qa_even_without_final_stage(self):
  a=dict(self.j['assets'][0],stage='draft',qa={});self.j['delivery_assets']=[a]
  self.assertEqual(p.evaluate(self.c,self.cfg,self.j,self.t)['status'],'qa_pending')

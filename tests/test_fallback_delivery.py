import copy
import sys
import unittest
from datetime import datetime,timezone,timedelta
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
import drive_delivery as dd
import delivery_schedule as schedule

class FallbackTests(unittest.TestCase):
 def setUp(self):
  self.at=datetime(2026,10,1,tzinfo=timezone.utc)
  self.a={'asset_id':'a','role':'extra','file':{'sha256':'bytes'},'qa':{'status':'failed','sha256':'bytes','context':'ctx','known_defects':['base occluded'],'checks':{'whole_bottle_visible':False},'notes':'Actual export inspected'}}
  self.j={'id':'job','review_signature':'sig','review_context':'ctx','decision':{'version':1},'delivery_ready':True,'assets':[self.a]}
  self.p=patch.object(dd,'delivery_files',lambda j:j['assets']);self.p.start();self.addCleanup(self.p.stop)
  self.g={'id':'fallback','job':'job','signature':'sig','context':'ctx','files_digest':dd.scope_digest(self.j),'decision_version':1,'basis':'User: still upload this reviewed version','expires_at':(self.at+timedelta(hours=1)).isoformat()}
  self.cfg={'desktop_delivery':{'fallback_exceptions':[self.g]}}
  self.g['qa_digest']=dd.fallback_qa_digest(self.j)
 def ready(self):return dd.fallback_grant(self.j,self.cfg,self.at)
 def test_explicit_failed_qa_preserved(self):
  before=copy.deepcopy(self.a);self.assertEqual(self.ready(),self.g);self.assertEqual(self.a,before)
  self.assertFalse(dd.qa_ready(self.j))
 def test_missing_and_stale_grants(self):
  for key,value in [('job','other'),('signature','old'),('context','old'),('files_digest','old'),('decision_version',2),('basis',''),('expires_at','bad'),('expires_at','2026-10-02'),('expires_at',self.at.isoformat())]:
   with self.subTest(key=key,value=value):
    old=self.g[key];self.g[key]=value;self.assertIsNone(self.ready());self.g[key]=old
  self.cfg['desktop_delivery']['fallback_exceptions']=[];self.assertIsNone(self.ready())
 def test_missing_unreviewed_changed_and_inconsistent_qa(self):
  for key,value in [('status','pending'),('status','passed_automated'),('status','passed'),('sha256','changed'),('context','old'),('known_defects',[]),('checks',{}),('notes','')]:
   with self.subTest(key=key,value=value):
    old=self.a['qa'][key];self.a['qa'][key]=value;self.assertIsNone(self.ready());self.a['qa'][key]=old
  self.a['file']['sha256']='new';self.assertIsNone(self.ready())
 def test_feedback_incomplete_and_other_media_hold(self):
  for key,value in [('delivery_ready',False),('delivery_partial',True),('pending_events',1)]:
   j=copy.deepcopy(self.j);j[key]=value;self.assertIsNone(dd.fallback_grant(j,self.cfg,self.at))
  for key,value in [('comments',['fix']),('review',{'choice':'reject'}),('role','celebrity'),('role','video')]:
   a=copy.deepcopy(self.a);self.a[key]=value;self.assertIsNone(self.ready());self.a.clear();self.a.update(a)
 def test_passed_files_still_require_normal_qa(self):
  self.a['qa'].update(status='passed',known_defects=[]);self.g['qa_digest']=dd.fallback_qa_digest(self.j);self.assertIsNotNone(self.ready())
 def test_new_defect_on_same_bytes_invalidates_grant(self):
  self.a['qa']['known_defects'].append('label illegible');self.assertIsNone(self.ready())
 def test_explicit_registration_source_required(self):
  import sqlite3
  c=sqlite3.connect(':memory:');c.row_factory=sqlite3.Row;dd.init(c)
  self.assertFalse(dd.fallback_scope_current(c,self.j))
  dd.authorize_scope(c,self.j,'policy_acceptance','normal');self.assertFalse(dd.fallback_scope_current(c,self.j))
  dd.authorize_scope(c,self.j,'explicit_fallback_known_defects','user quote');self.assertTrue(dd.fallback_scope_current(c,self.j));c.close()
 def test_timing_is_not_overridden(self):
  import sqlite3
  c=sqlite3.connect(':memory:');c.row_factory=sqlite3.Row
  j={**self.j,'date':'2026-10-07','source':{}}
  cfg={**self.cfg,'delivery_policy':{'timezone':'Asia/Ho_Chi_Minh'}}
  self.assertEqual(schedule.eligibility(c,j,{'jobs':[j]},cfg,self.at)['status'],'missed_window')

if __name__=='__main__':unittest.main()

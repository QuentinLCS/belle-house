import json
import tempfile
import unittest
from pathlib import Path
from datetime import datetime, timezone
from unittest.mock import patch
import weekly_drive_retention as w

POLICY={'enabled':True,'revision':'completed-weeks-r1','mode':'permanent_delete','timezone':'Asia/Ho_Chi_Minh','authorization_basis':'User requested'}
NOW=datetime(2026,10,8,tzinfo=timezone.utc)
class RetentionTests(unittest.TestCase):
 def setUp(self):
  self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup)
  self.base=Path(self.temp.name);self.account=self.base/'GoogleDrive-quentin.lechasles@gmail.com';self.root=self.account/'My Drive'/'Graphic Designs '
  self.posts=self.root/'Facebook Posts';self.posts.mkdir(parents=True)
  self.cfg={'desktop_delivery':{'account_root':str(self.account),'delivery_root':str(self.root),'weekly_retention':POLICY,'verified_chains':{}}}
  self.ids={self.root:w.ROOT_ID,self.posts:w.POSTS_ID}
 def week(self,day,fid):
  names=w.folder_names(day);month=self.posts/names[1];month.mkdir(exist_ok=True);week=month/names[2];week.mkdir(exist_ok=True)
  self.ids[month]='month-'+names[1];self.ids[week]=fid;return week
 def test_sunday_monday_vietnam_boundary(self):
  job={'date':'2026-10-04'}
  w.deny_job(self.cfg,job,datetime(2026,10,4,16,59,59,tzinfo=timezone.utc))
  with self.assertRaises(ValueError):w.deny_job(self.cfg,job,datetime(2026,10,4,17,tzinfo=timezone.utc))
  w.deny_job(self.cfg,{'date':'2026-10-05'},NOW)
 def test_year_crossing(self):
  from datetime import date
  p=self.week(date(2026,12,28),'year-week')
  self.assertEqual(p.parent.name,'2026-12 - December 2026')
  self.assertEqual(len(w.scan(self.cfg,self.ids.__getitem__,datetime(2027,1,3,16,59,tzinfo=timezone.utc))['candidates']),0)
  self.assertEqual(len(w.scan(self.cfg,self.ids.__getitem__,datetime(2027,1,3,17,tzinfo=timezone.utc))['candidates']),1)
 def test_only_completed_canonical_weeks_and_no_mutation(self):
  from datetime import date
  old=self.week(date(2026,9,28),'old');self.week(date(2026,10,5),'current');self.week(date(2026,10,12),'future')
  (old.parent/'03-10-2026 to 04-10-2026').mkdir();(old/'keep.png').write_bytes(b'keep')
  result=w.scan(self.cfg,self.ids.__getitem__,NOW)
  self.assertEqual([e['id'] for e in result['candidates']],['old']);self.assertTrue(result['ignored']);self.assertEqual((old/'keep.png').read_bytes(),b'keep')
 def test_changed_known_week_rejected(self):
  from datetime import date
  p=self.week(date(2026,9,28),'changed');self.cfg['desktop_delivery']['verified_chains']={'x':[{'name':'Facebook Posts','id':w.POSTS_ID},{'name':p.parent.name,'id':self.ids[p.parent]},{'name':p.name,'id':'original'}]}
  with self.assertRaises(ValueError):w.scan(self.cfg,self.ids.__getitem__,NOW)
 def test_wrong_root_and_symlink_preserved(self):
  self.ids[self.root]='wrong'
  with self.assertRaises(ValueError):w.scan(self.cfg,self.ids.__getitem__,NOW)
  self.ids[self.root]=w.ROOT_ID
  (self.posts/'2026-09 - September 2026').symlink_to(self.base,target_is_directory=True)
  self.assertFalse(w.scan(self.cfg,self.ids.__getitem__,NOW)['candidates'])
 def test_path_write_guard_and_library_exemption(self):
  with self.assertRaises(ValueError):w.deny_path(self.cfg,self.posts/'2026-09 - September 2026'/'28-09-2026 to 04-10-2026'/'file.png',NOW)
  w.deny_path(self.cfg,self.root/'Perfume Bottles'/'file.png',NOW)
 def test_disabled_policy_unchanged(self):
  self.cfg['desktop_delivery']['weekly_retention']={'enabled':False}
  w.deny_job(self.cfg,{'date':'2000-01-01'},NOW);self.assertEqual(w.scan(self.cfg)['status'],'disabled')
 def test_metadata_wrong_parent_and_future_rejected(self):
  entry={'id':'week','name':'28-09-2026 to 04-10-2026','month_name':'2026-09 - September 2026','month_id':'month'}
  records=[{'id':i,'name':n,'mimeType':w.MIME,'trashed':False,'parents':[p]} for i,n,p in [(w.ROOT_ID,self.root.name,'source'),(w.POSTS_ID,'Facebook Posts',w.ROOT_ID),('month',entry['month_name'],w.POSTS_ID),('week',entry['name'],'month')]]
  records[-1].update(ownedByMe=True,capabilities={'canDelete':True})
  w.validate_metadata(self.cfg,entry,records,NOW)
  records[2]['parents']=['wrong']
  with self.assertRaises(ValueError):w.validate_metadata(self.cfg,entry,records,NOW)
 def test_preflight_requires_same_week_receipt_covering_every_due_week(self):
  # AGENTS r139: this week's completed session, at any age, while it still covers every due weekly folder.
  from datetime import date
  ids=self.ids.__getitem__
  with self.assertRaises(ValueError):w.require_preflight(self.base,self.cfg,NOW,ids)
  w.save(self.base/w.STATE,{'status':'completed','week_cutoff':'2026-10-05','completed_at':NOW.isoformat()})
  w.require_preflight(self.base,self.cfg,NOW,ids)
  w.require_preflight(self.base,self.cfg,datetime(2026,10,11,16,tzinfo=timezone.utc),ids)  # hours later, same week
  with self.assertRaisesRegex(ValueError,'for this week'):
   w.require_preflight(self.base,self.cfg,datetime(2026,10,11,17,tzinfo=timezone.utc),ids)  # next Monday cutoff
  with self.assertRaisesRegex(ValueError,'for this week'):  # a receipt completed after the check time proves nothing
   w.require_preflight(self.base,self.cfg,datetime(2026,10,7,tzinfo=timezone.utc),ids)
  self.week(date(2026,9,28),'old')
  with self.assertRaisesRegex(ValueError,'now due for retention'):w.require_preflight(self.base,self.cfg,NOW,ids)
  entry=w.scan(self.cfg,ids,NOW)['candidates'][0]
  for status in w.RESOLVED:
   w.save(self.base/w.STATE,{'status':'completed','week_cutoff':'2026-10-05','completed_at':NOW.isoformat(),'entries':{'old':{'status':status,'entry':entry}}})
   w.require_preflight(self.base,self.cfg,NOW,ids)
  w.save(self.base/w.STATE,{'status':'completed','week_cutoff':'2026-10-05','completed_at':NOW.isoformat(),'entries':{'old':{'status':'delete_planned','entry':entry}}})
  with self.assertRaisesRegex(ValueError,'now due for retention'):w.require_preflight(self.base,self.cfg,NOW,ids)
  w.save(self.base/w.STATE,{'status':'completed','week_cutoff':'2026-10-05','completed_at':NOW.isoformat(),'entries':{'old':{'status':'excluded_not_owned_or_inactive','entry':{**entry,'month_id':'other'}}}})
  with self.assertRaisesRegex(ValueError,'now due for retention'):w.require_preflight(self.base,self.cfg,NOW,ids)
  w.save(self.base/w.STATE,{'status':'completed','week_cutoff':'2026-10-05','completed_at':NOW.isoformat(),'entries':{'old':{'status':'excluded_not_owned_or_inactive','entry':entry}}})
  w.save(self.base/'data/state/weekly-drive-retention'/'x.json',{'entries':{'old':{'status':'delete_planned','entry':entry}}})
  with self.assertRaisesRegex(ValueError,'interrupted'):w.require_preflight(self.base,self.cfg,NOW,ids)
 def test_pending_journals_require_exact_404_and_absence(self):
  entry={'id':'old','month_id':'month'}
  path=self.base/'data/state/weekly-drive-retention/old.json'
  w.save(path,{'entries':{'old':{'status':'delete_planned','entry':entry}}})
  pending=w.pending_receipts(self.base);self.assertEqual(len(pending),1)
  command={'id':'old','receipt':str(path),'metadata_file_id':'old','metadata_response':{'isError':True,'message':'403 forbidden'},'parent_id':'month','top_k':1000,'parent_listing':{'files':[]}}
  with self.assertRaises(ValueError):w.reconcile_pending(self.base,pending,command)
  self.assertEqual(len(w.pending_receipts(self.base)),1)
  command['metadata_response']={'isError':True,'message':'404 not found'}
  w.reconcile_pending(self.base,pending,command)
  self.assertEqual(w.pending_receipts(self.base),[])
  self.assertEqual(json.loads(path.read_text())['entries']['old']['status'],'absent_after_interruption')
 def test_real_delivery_entrypoints_reject_retired_week_before_io(self):
  import desktop_delivery as desktop
  dest=self.posts/'1999-09 - September 1999'/'27-09-1999 to 03-10-1999'/'file.png'
  class Store:
   def inputs(inner):return {},self.cfg
  with self.assertRaisesRegex(ValueError,'Completed week'):desktop.destination({'date':'1999-09-28'},self.cfg)
  with self.assertRaisesRegex(ValueError,'Completed week'):desktop.plan_file(Store(),{}, {},dest)
  with self.assertRaisesRegex(ValueError,'Completed week'):desktop.write_file(Store(),{'destination':str(dest)})
class RecoveryReconcileTests(unittest.TestCase):
 def setUp(self):
  self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup)
  self.base=Path(self.temp.name)
 def _entry(self):
  return {'id':'wk1','name':'28-09-2026 to 04-10-2026','month_id':'m1','month_name':'2026-09 - September 2026','week_start':'2026-09-28','registered':False}
 def _receipt(self,entry):
  path=self.base/'data/state/weekly-drive-retention/s1.json'
  w.save(path,{'entries':{entry['id']:{'status':'delete_planned','entry':entry}}})
  return path
 def _live_meta(self,entry,**kw):
  m={'id':entry['id'],'name':entry['name'],'mimeType':w.MIME,'trashed':False,'parents':[entry['month_id']],'ownedByMe':True,'isError':False}
  m.update(kw);return m
 def _cmd(self,entry,rp,meta,**kw):
  c={'id':entry['id'],'receipt':str(rp),'metadata_file_id':entry['id'],'metadata_response':meta}
  c.update(kw);return c
 def test_recovery_still_present_owned(self):
  e=self._entry();p=self._receipt(e);pending=w.pending_receipts(self.base)
  r=w.reconcile_pending(self.base,pending,self._cmd(e,p,self._live_meta(e)))
  self.assertEqual(r,{'id':'wk1','outcome':'recovered_still_present'})
  self.assertEqual(w.pending_receipts(self.base),[])
  self.assertEqual(json.loads(p.read_text())['entries']['wk1']['status'],'recovered_still_present')
 def test_recovery_via_eligibility_search(self):
  e=self._entry();p=self._receipt(e);pending=w.pending_receipts(self.base)
  meta=self._live_meta(e);del meta['ownedByMe']
  elig={'request':{'link_id':w.LINK_ID,'item_type':'folder','topn':100,'special_filter_query_str':"'me' in owners and trashed = false and '"+e['month_id']+"' in parents"},'response':{'results':[{'id':e['id'],'mime_type':w.MIME,'parent_ids':[e['month_id']]}]}}
  r=w.reconcile_pending(self.base,pending,self._cmd(e,p,meta,eligibility=elig))
  self.assertEqual(r['outcome'],'recovered_still_present')
 def test_rejected_403(self):
  e=self._entry();p=self._receipt(e);pending=w.pending_receipts(self.base)
  with self.assertRaises(ValueError):w.reconcile_pending(self.base,pending,self._cmd(e,p,{'isError':True,'message':'403 forbidden'}))
  self.assertEqual(len(w.pending_receipts(self.base)),1)
 def test_rejected_ambiguous_error(self):
  e=self._entry();p=self._receipt(e);pending=w.pending_receipts(self.base)
  with self.assertRaises(ValueError):w.reconcile_pending(self.base,pending,self._cmd(e,p,{'isError':True,'message':'500 internal'}))
 def test_rejected_trashed_missing(self):
  e=self._entry();p=self._receipt(e);pending=w.pending_receipts(self.base)
  meta=self._live_meta(e);del meta['trashed']
  with self.assertRaises(ValueError):w.reconcile_pending(self.base,pending,self._cmd(e,p,meta))
 def test_rejected_trashed_true(self):
  e=self._entry();p=self._receipt(e);pending=w.pending_receipts(self.base)
  with self.assertRaises(ValueError):w.reconcile_pending(self.base,pending,self._cmd(e,p,self._live_meta(e,trashed=True)))
 def test_rejected_wrong_name(self):
  e=self._entry();p=self._receipt(e);pending=w.pending_receipts(self.base)
  with self.assertRaises(ValueError):w.reconcile_pending(self.base,pending,self._cmd(e,p,self._live_meta(e,name='wrong')))
 def test_rejected_wrong_parent(self):
  e=self._entry();p=self._receipt(e);pending=w.pending_receipts(self.base)
  with self.assertRaises(ValueError):w.reconcile_pending(self.base,pending,self._cmd(e,p,self._live_meta(e,parents=['x'])))
 def test_rejected_wrong_mime(self):
  e=self._entry();p=self._receipt(e);pending=w.pending_receipts(self.base)
  with self.assertRaises(ValueError):w.reconcile_pending(self.base,pending,self._cmd(e,p,self._live_meta(e,mimeType='text/plain')))
 def test_rejected_wrong_file_id_request(self):
  e=self._entry();p=self._receipt(e);pending=w.pending_receipts(self.base)
  cmd=self._cmd(e,p,self._live_meta(e));cmd['metadata_file_id']='wrong'
  with self.assertRaises(ValueError):w.reconcile_pending(self.base,pending,cmd)
 def test_rejected_not_owned_no_eligibility(self):
  e=self._entry();p=self._receipt(e);pending=w.pending_receipts(self.base)
  meta=self._live_meta(e);del meta['ownedByMe']
  with self.assertRaises(ValueError):w.reconcile_pending(self.base,pending,self._cmd(e,p,meta))
 def test_rejected_eligibility_excludes(self):
  e=self._entry();p=self._receipt(e);pending=w.pending_receipts(self.base)
  meta=self._live_meta(e);del meta['ownedByMe']
  elig={'request':{'link_id':w.LINK_ID,'item_type':'folder','topn':100,'special_filter_query_str':"'me' in owners and trashed = false and '"+e['month_id']+"' in parents"},'response':{'results':[]}}
  with self.assertRaises(ValueError):w.reconcile_pending(self.base,pending,self._cmd(e,p,meta,eligibility=elig))
 def test_existing_404_absent_path_unchanged(self):
  e=self._entry();p=self._receipt(e);pending=w.pending_receipts(self.base)
  cmd={'id':e['id'],'receipt':str(p),'metadata_file_id':e['id'],'metadata_response':{'isError':True,'message':'404 not found'},'parent_id':e['month_id'],'top_k':1000,'parent_listing':{'files':[]}}
  r=w.reconcile_pending(self.base,pending,cmd)
  self.assertEqual(r,{'id':'wk1','outcome':'absent_after_interruption'})
  self.assertEqual(w.pending_receipts(self.base),[])
 def test_pending_unchanged_after_all_rejections(self):
  e=self._entry();p=self._receipt(e)
  for bad in [{'isError':True,'message':'403'},self._live_meta(e,trashed=True),self._live_meta(e,name='x')]:
   pending=w.pending_receipts(self.base)
   with self.assertRaises(ValueError):w.reconcile_pending(self.base,pending,self._cmd(e,p,bad))
  self.assertEqual(len(w.pending_receipts(self.base)),1)
class SessionRecoveryFlowTests(unittest.TestCase):
 """Failed DELETE in session 1, recovery + re-authorize in session 2."""
 def setUp(self):
  self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup)
  self.base=Path(self.temp.name)
  self.account=self.base/'GoogleDrive-quentin.lechasles@gmail.com'
  self.root=self.account/'My Drive'/'Graphic Designs '
  self.posts=self.root/'Facebook Posts';self.posts.mkdir(parents=True)
  self.cfg={'desktop_delivery':{'account_root':str(self.account),'delivery_root':str(self.root),'weekly_retention':POLICY,'verified_chains':{}}}
  (self.base/'config').mkdir(parents=True,exist_ok=True)
  (self.base/'config/workflow.json').write_text(json.dumps(self.cfg))
  from datetime import date
  names=w.folder_names(date(2026,9,28))
  self.mn=names[1];self.wn=names[2]
  month=self.posts/self.mn;month.mkdir()
  self.wd=month/self.wn;self.wd.mkdir()
  self.mid='m-sept';self.wid='wk-exp'
  self.ids={self.root:w.ROOT_ID,self.posts:w.POSTS_ID,month:self.mid,self.wd:self.wid}
 def _run(self,commands):
  import io
  inp=io.StringIO('\n'.join(json.dumps(c) for c in commands)+'\n')
  out=io.StringIO()
  with patch('sys.stdin',inp),patch('sys.stdout',out),patch('desktop_delivery.drive_id',side_effect=lambda p:self.ids[p]):
   w._session_locked(self.base)
  return [json.loads(l) for l in out.getvalue().strip().split('\n') if l.strip()]
 def _meta4(self):
  return [{'id':w.ROOT_ID,'name':self.root.name,'mimeType':w.MIME,'trashed':False,'parents':['x']},
   {'id':w.POSTS_ID,'name':'Facebook Posts','mimeType':w.MIME,'trashed':False,'parents':[w.ROOT_ID]},
   {'id':self.mid,'name':self.mn,'mimeType':w.MIME,'trashed':False,'parents':[w.POSTS_ID]},
   {'id':self.wid,'name':self.wn,'mimeType':w.MIME,'trashed':False,'parents':[self.mid],'ownedByMe':True,'capabilities':{'canDelete':True}}]
 def _elig(self):
  return {'request':{'link_id':w.LINK_ID,'item_type':'folder','topn':100,'special_filter_query_str':"'me' in owners and trashed = false and '"+self.mid+"' in parents"},'response':{'results':[{'id':self.wid,'mime_type':w.MIME,'parent_ids':[self.mid]}]}}
 def test_failed_delete_then_recover_reauthorize_finish(self):
  out1=self._run([
   {'action':'authorize','id':self.wid,'metadata':self._meta4(),'eligibility':self._elig()},
   {'action':'record','id':self.wid,'delete_response':{'isError':True,'message':'500'},'parent_id':self.mid,'top_k':1000,'parent_listing':{'files':[]}},
  ])
  self.assertEqual(out1[0]['status'],'pending')
  self.assertEqual(out1[1]['status'],'authorized')
  self.assertEqual(out1[2]['status'],'held')
  pending=w.pending_receipts(self.base);self.assertEqual(len(pending),1)
  rp=pending[0]['receipt']
  out2=self._run([
   {'action':'reconcile','id':self.wid,'receipt':rp,'metadata_file_id':self.wid,'metadata_response':{'id':self.wid,'name':self.wn,'mimeType':w.MIME,'trashed':False,'parents':[self.mid],'ownedByMe':True,'isError':False}},
   {'action':'authorize','id':self.wid,'metadata':self._meta4(),'eligibility':self._elig()},
   {'action':'record','id':self.wid,'delete_response':{'isError':False},'parent_id':self.mid,'top_k':1000,'parent_listing':{'files':[]}},
   {'action':'finish'},
  ])
  self.assertEqual(out2[0]['status'],'pending')
  self.assertGreater(len(out2[0]['unresolved_previous']),0)
  self.assertEqual(out2[1],{'status':'recovered_still_present','id':self.wid})
  self.assertEqual(out2[2]['status'],'authorized')
  self.assertEqual(out2[3]['status'],'delete_acknowledged_and_absent')
  self.assertEqual(out2[4]['status'],'completed')
  self.assertEqual(out2[4]['deleted_count'],1)
  self.assertEqual(w.pending_receipts(self.base),[])
if __name__=='__main__':unittest.main()

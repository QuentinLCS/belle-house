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
class ManualConfirmationTests(unittest.TestCase):
 """AGENTS r141: one-off user attestation for the week of 19 October 2026; remote deletion stays unverified."""
 NOW=datetime(2026,10,19,5,tzinfo=timezone.utc)
 ATTEST=('done','2026-10-19T03:51:22.869Z','turn-item:message:e873b52d-8a7a-4730-b856-236374ba017b')
 def setUp(self):
  from datetime import date
  self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup)
  self.base=Path(self.temp.name);self.account=self.base/'GoogleDrive-quentin.lechasles@gmail.com';self.root=self.account/'My Drive'/'Graphic Designs '
  self.posts=self.root/'Facebook Posts';self.posts.mkdir(parents=True)
  self.cfg={'desktop_delivery':{'account_root':str(self.account),'delivery_root':str(self.root),'weekly_retention':POLICY,'verified_chains':{}}}
  (self.base/'config').mkdir();(self.base/'config/workflow.json').write_text(json.dumps(self.cfg))
  (xid,xname),(rid,rname)=w.MANUAL['excluded'],w.MANUAL['removed']
  sep=self.posts/w.folder_names(date(2026,9,21))[1];self.oct=self.posts/w.folder_names(date(2026,10,12))[1]
  (sep/xname).mkdir(parents=True);self.oct.mkdir()
  self.ids={self.root:w.ROOT_ID,self.posts:w.POSTS_ID,sep:'m-sep',sep/xname:xid,self.oct:'m-oct'}
  self.excluded={'id':xid,'name':xname,'path':str(sep/xname),'month_id':'m-sep','month_name':sep.name,'week_start':'2026-09-21','registered':False}
  self.removed={'id':rid,'name':rname,'path':str(self.oct/rname),'month_id':'m-oct','month_name':self.oct.name,'week_start':'2026-10-12','registered':True}
  d=self.base/w.RECEIPTS
  w.save(d/'exclusion.json',{'status':'completed','week_cutoff':'2026-10-12','candidates':[self.excluded],'completed_at':'2026-10-16T02:04:38+00:00',
   'entries':{xid:{'status':'excluded_not_owned_or_inactive','entry':self.excluded,'eligibility':{'response':{'structuredContent':{'results':[]}}}}}})
  w.save(d/'pre.json',{'status':'pending','week_cutoff':'2026-10-19','candidates':[self.excluded,self.removed],'started_at':'2026-10-19T03:43:34.197515+00:00','entries':{},'unresolved_previous':[]})
  (self.base/w.STATE).write_bytes((d/'exclusion.json').read_bytes())
  sha=lambda n:__import__('hashlib').sha256((d/n).read_bytes()).hexdigest()
  pin=patch.dict(w.MANUAL,{'pre_scan':(w.RECEIPTS+'/pre.json',sha('pre.json')),'exclusion':(w.RECEIPTS+'/exclusion.json',sha('exclusion.json'))})
  pin.start();self.addCleanup(pin.stop)
 def reader(self,p):return self.ids[p]
 def record(self,attest=None,at=None):
  return w.record_manual(self.base,*(attest or self.ATTEST),at or self.NOW,self.reader)
 def preflight(self,at=None):w.require_preflight(self.base,self.cfg,at or self.NOW,self.reader)
 def snapshot(self):return {p:p.read_bytes() for p in (self.base/'data/state').rglob('*.json')}
 def test_records_attestation_without_remote_claims_then_preflight_passes(self):
  before=self.snapshot();out=self.record()
  self.assertEqual(out['remote_verification'],w.UNVERIFIED_REMOTE)
  self.assertTrue(all(v is False for k,v in w.UNVERIFIED_REMOTE.items() if k not in('trash_state','deleted_by')))
  state=json.loads((self.base/w.STATE).read_text());m=state['manual_confirmation']
  self.assertEqual(state['status'],w.MANUAL_STATUS);self.assertEqual(m['user_attestation']['quote'],'done')
  self.assertEqual(m['user_attestation']['reported_at'],'2026-10-19T03:51:22.869000+00:00');self.assertIs(m['user_attestation']['cryptographic_proof'],False)
  self.assertEqual(m['local_observation']['observed_at'],self.NOW.isoformat())
  self.assertEqual(Path(out['receipt']),self.base/state['receipt']);self.assertEqual(Path(out['receipt']).read_bytes(),(self.base/w.STATE).read_bytes())
  x=state['entries'][self.excluded['id']];self.assertIs(x['fresh_ownership_claim'],False);self.assertEqual(x['entry'],self.excluded)
  self.assertEqual(state['entries'][self.removed['id']]['status'],'user_reported_deleted_absent_on_mount')
  for p,b in before.items():
   if p!=self.base/w.STATE:self.assertEqual(p.read_bytes(),b)  # pinned receipts and history untouched
  self.preflight();self.preflight(datetime(2026,10,25,16,59,tzinfo=timezone.utc))  # same week
  with self.assertRaisesRegex(ValueError,'not the pinned prior report'):self.record()  # one-off only
 def test_preflight_holds_after_recording(self):
  from datetime import date
  self.record()
  with self.assertRaisesRegex(ValueError,'only the week'):self.preflight(datetime(2026,10,25,17,tzinfo=timezone.utc))  # next Monday
  (self.oct/self.removed['name']).mkdir();self.ids[self.oct/self.removed['name']]=self.removed['id']
  with self.assertRaisesRegex(ValueError,'now due'):self.preflight()  # reappeared
  (self.oct/self.removed['name']).rmdir()
  new=self.oct/w.folder_names(date(2026,10,5))[2];new.mkdir();self.ids[new]='newly-due'
  with self.assertRaisesRegex(ValueError,'now due'):self.preflight()
  new.rmdir();self.preflight()
  self.ids[Path(self.excluded['path']).parent]='m-changed'  # exclusion no longer matches the current candidate
  with self.assertRaisesRegex(ValueError,'now due'):self.preflight()
  self.ids[Path(self.excluded['path']).parent]='m-sep'
  self.ids[self.oct]='m-other'
  with self.assertRaisesRegex(ValueError,'unchanged month'):self.preflight()
  self.ids[self.oct]='m-oct'
  w.save(self.base/w.RECEIPTS/'zz.json',{'entries':{'x':{'status':'delete_planned','entry':self.excluded}}})
  with self.assertRaisesRegex(ValueError,'interrupted'):self.preflight()
  (self.base/w.RECEIPTS/'zz.json').unlink();self.preflight()
  pre=self.base/w.MANUAL['pre_scan'][0];pre.write_bytes(pre.read_bytes()+b' ')
  with self.assertRaisesRegex(ValueError,'Pinned'):self.preflight()
 def test_preflight_rejects_tampered_record(self):
  out=self.record();state_path,receipt=self.base/w.STATE,Path(out['receipt'])
  good=json.loads(state_path.read_text());raw=state_path.read_bytes()
  def held(msg,body,both=True):
   w.save(state_path,body)
   if both:w.save(receipt,body)
   with self.assertRaisesRegex(ValueError,msg):self.preflight()
   state_path.write_bytes(raw);receipt.write_bytes(raw);self.preflight()
  def change(path,value):
   body=json.loads(raw);node=body
   for k in path[:-1]:node=node[k]
   if value is KeyError:del node[path[-1]]
   else:node[path[-1]]=value
   return body
  for path,value in [(('manual_confirmation',),KeyError),(('entries',),{}),(('entries',self.removed['id']),KeyError),
    (('entries',self.excluded['id'],'fresh_ownership_claim'),True),(('entries',self.excluded['id'],'status'),'delete_acknowledged_and_absent'),
    (('manual_confirmation','remote_verification','permanent_deletion_verified'),True),(('manual_confirmation','remote_verification','ownership_verified'),True),
    (('manual_confirmation','remote_verification','trash_state'),'empty'),(('manual_confirmation','remote_verification'),KeyError),
    (('manual_confirmation','user_attestation','quote'),'Done'),(('manual_confirmation','user_attestation','reported_at'),'2026-10-19T03:44:00+00:00'),
    (('manual_confirmation','user_attestation','message_item_id'),'other'),(('manual_confirmation','user_attestation','cryptographic_proof'),True),
    (('manual_confirmation','user_attestation'),KeyError),(('manual_confirmation','local_observation','removed_path_absent_on_mount'),False),
    (('manual_confirmation','pre_cleanup_scan','sha256'),'0'*64),(('revision',),'manual-user-attestation-20261019-r1'),
    (('basis',),'other'),(('candidates',),[]),(('unresolved_previous',),KeyError),(('ignored',),'none'),(('receipt',),w.RECEIPTS+'/exclusion.json'),
    (('extra',),True)]:
   with self.subTest(path=path,value=value):held('differs from its pinned r141 scope',change(path,value))
  for when in ('2000-01-01T00:00:00+00:00','2026-10-19T03:50:00+00:00','2026-10-19T06:00:00+00:00','2026-10-19T05:00:00',None):  # before attestation, future, naive, missing
   body=change(('completed_at',),KeyError if when is None else when)
   with self.subTest(completed_at=when):held('no valid completion time',body)
  held('differs from its pinned r141 scope',{**good,'status':'completed'})  # no relabelling as a connector session
  state_path.write_bytes(raw);receipt.write_bytes(raw+b' ')
  with self.assertRaisesRegex(ValueError,'immutable receipt'):self.preflight()
  receipt.unlink()
  with self.assertRaisesRegex(ValueError,'immutable receipt'):self.preflight()
  outside=self.base/'copy.json';outside.write_bytes(raw);receipt.symlink_to(outside)
  with self.assertRaisesRegex(ValueError,'immutable receipt'):self.preflight()
  receipt.unlink();receipt.write_bytes(raw);self.preflight()
 def test_refusals_write_nothing(self):
  from datetime import date
  def refused(msg,**kw):
   before=self.snapshot()
   with self.assertRaisesRegex(ValueError,msg):self.record(**kw)
   self.assertEqual(self.snapshot(),before)
  q,t,i=self.ATTEST
  refused('Exact pinned user attestation',attest=('Done',t,i))
  refused('Exact pinned user attestation',attest=(q,'2026-10-19T04:30:00+00:00',i))
  refused('Exact pinned user attestation',attest=(q,'2026-10-19T03:51:22.869',i))  # naive time
  refused('Exact pinned user attestation',attest=(q,t,'turn-item:message:other'))
  refused('Exact pinned user attestation',attest=(q,None,i))
  refused('precede the observation',at=datetime(2026,10,19,3,50,tzinfo=timezone.utc))
  refused('only the week',at=datetime(2026,10,26,5,tzinfo=timezone.utc))
  pre=self.base/w.MANUAL['pre_scan'][0];raw=pre.read_bytes();body=json.loads(raw);body['started_at']='2026-10-19T03:52:00+00:00';w.save(pre,body)
  with patch.dict(w.MANUAL,{'pre_scan':(w.MANUAL['pre_scan'][0],__import__('hashlib').sha256(pre.read_bytes()).hexdigest())}):
   refused('follow the pre-cleanup scan')
  pre.write_bytes(raw)
  (self.oct/self.removed['name']).mkdir();self.ids[self.oct/self.removed['name']]=self.removed['id']
  refused('now due');(self.oct/self.removed['name']).rmdir()
  self.oct.rename(self.base/'moved')
  refused('unchanged month');(self.base/'moved').rename(self.oct)
  new=self.oct/w.folder_names(date(2026,10,5))[2];new.mkdir();self.ids[new]='newly-due'
  refused('now due');new.rmdir()
  w.save(self.base/w.RECEIPTS/'zz.json',{'entries':{'x':{'status':'delete_planned','entry':self.excluded}}})
  refused('interrupted');(self.base/w.RECEIPTS/'zz.json').unlink()
  exc=self.base/w.MANUAL['exclusion'][0];body=json.loads(exc.read_text());body['entries'][self.excluded['id']]['entry']['month_id']='x'
  raw=exc.read_bytes();w.save(exc,body);refused('Pinned');exc.write_bytes(raw)
  (self.base/w.STATE).write_text('{}');refused('not the pinned prior report')
  self.ids[self.root]='wrong';(self.base/w.STATE).write_bytes(exc.read_bytes());refused('Wrong delivery root')
if __name__=='__main__':unittest.main()

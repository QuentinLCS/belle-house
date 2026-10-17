import json,plistlib,sqlite3,sys,tempfile,unittest
from datetime import datetime,timezone
from pathlib import Path
from unittest.mock import patch
from zoneinfo import ZoneInfo
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
import delivery_events as events
import delivery_schedule as schedule
import desktop_delivery as desktop

Z=ZoneInfo('Asia/Ho_Chi_Minh');POLICY={'mode':'calendar_horizon','timezone':'Asia/Ho_Chi_Minh'}
def at(*a):return datetime(*a,tzinfo=Z).astimezone(timezone.utc)

REAL_DELIVERED_COPY_PRESENT=desktop.delivered_copy_present  # before any test patches it

class HorizonTests(unittest.TestCase):
    def setUp(self):
        self.c=sqlite3.connect(':memory:');self.c.row_factory=sqlite3.Row;schedule.init(self.c)
    def status(self,day,when,cfg=None):
        job={'id':day+'-morning','date':day}
        return schedule.eligibility(self.c,job,{'jobs':[job]},cfg or {'delivery_policy':POLICY},when)['status']
    def test_local_date_horizon_at_any_hour_without_a_persisted_plan(self):
        for when in (at(2026,10,13,0,0),at(2026,10,13,23,59)):
            self.assertEqual([self.status(d,when) for d in ('2026-10-19','2026-10-20','2026-10-21')],['due','due','waiting'])
        self.assertEqual(self.c.execute('SELECT COUNT(*) FROM delivery_release_days').fetchone()[0],0)
    def test_past_date_never_releases_even_under_an_active_exception(self):
        grant={'id':'g','jobs':['2026-10-12-morning'],'basis':'User requested','scope':'all_revisions','expires_at':'2026-12-01T00:00:00+07:00'}
        cfg={'delivery_policy':POLICY,'desktop_delivery':{'immediate_exceptions':[grant]}}
        self.assertEqual(self.status('2026-10-12',at(2026,10,13,0,0),cfg),'past')
    def test_later_date_waits_for_posting_minus_seven_at_0900(self):
        h=schedule.calendar_horizon({'date':'2027-01-05'},{'delivery_policy':POLICY},at(2026,12,20,12))
        self.assertEqual((h['status'],h['release_at'],h['deadline']),('waiting','2026-12-29T09:00:00+07:00','2027-01-06T00:00:00+07:00'))

class Store:
    def __init__(self,root):self.root=root;self.jobs=[]
    def connect(self):
        c=sqlite3.connect(self.root/'t.sqlite3');c.row_factory=sqlite3.Row;return c
    def inputs(self):return {'jobs':self.jobs},{'delivery_policy':POLICY}

class EventTests(unittest.TestCase):
    DAYS=['2026-10-12','2026-10-15','2026-10-20','2026-10-22']
    def setUp(self):
        tmp=tempfile.TemporaryDirectory();self.addCleanup(tmp.cleanup);self.root=Path(tmp.name);self.home=self.root/'home'
        (self.root/'data/state').mkdir(parents=True);self.store=Store(self.root);self.calls=[];self.published=[]
        self.lock=(self.root/'data/state/desktop-delivery.lock').open('a');self.addCleanup(self.lock.close)
        (self.root/'data/state/delivery-runtime.json').write_text(json.dumps({'python':sys.executable,'path':'/usr/bin'}))
        with self.store.connect() as c:
            desktop.init(c)  # 10-15 was already delivered and its local source cleaned
            c.execute("INSERT INTO desktop_transfers VALUES('t','2026-10-15-morning','hero:square','s2026-10-15','sig','cloud_verified',?,'now')",(json.dumps({'signature':'sig','parent_id':'P','destination':'/D/f.png'}),))
            c.execute("INSERT INTO desktop_slots VALUES('2026-10-15-morning','hero:square','t')")
        self.live={'review_signature':'sig','route':{'id':'P'}};self.checked=[];self.result={'status':'handed_to_drive'}
        def current_job(store,job):
            self.checked.append(job)
            if isinstance(self.live,Exception):raise self.live
            return self.live,{}
        self.enroll(self.DAYS)
        self.loaded=set()
        def run(cmd,*a,**k):  # minimal launchd: print succeeds only for a bootstrapped label not booted out since
            self.calls.append(cmd);name=Path(cmd[-1]).stem if cmd[1]=='bootstrap' else cmd[-1].rsplit('/',1)[-1]
            if cmd[1]=='bootstrap':self.loaded.add(name)
            elif cmd[1]=='bootout':self.loaded.discard(name)
            return type('R',(),{'returncode':int(cmd[1]=='print' and name not in self.loaded),'stderr':'','stdout':''})()
        def publish(store,path,**k):
            self.published.append(path)
            if isinstance(self.result,Exception):raise self.result
            return self.result
        for p in (patch.object(events.Path,'home',return_value=self.home),patch.object(events.subprocess,'run',side_effect=run),
                  patch.object(events.ftd,'publish',side_effect=publish),patch.object(events.desktop,'probe_access',return_value={'ok':True}),patch.object(events.ftd,'current_job',side_effect=current_job),patch.object(events.desktop,'destination',return_value=Path('/D')),patch.object(events.desktop,'delivered_copy_present',return_value=True)):
            p.start();self.addCleanup(p.stop)
    def enroll(self,days,note='',sha='s'):
        m={'revision':'first-try-delivery-manifest-r1','authorization':{'path':'auth.json','sha256':'a'},
           'exports':[{'job':d+'-morning','slot':'hero:square','sha256':sha+d,'path':f'outputs/{d}.png'} for d in days]}
        mp=self.root/f'manifest-{len(days)}{note}.json';mp.write_text(json.dumps(m))
        (self.root/events.ENROLLMENT).write_text(json.dumps({'revision':'first-try-delivery-enrollment-r1','manifest':{'path':mp.name,'sha256':desktop.sha(mp)},'note':note}))
        self.store.jobs+=[{'id':d+'-morning','date':d} for d in days if d+'-morning' not in {j['id'] for j in self.store.jobs}]
    def finish(self,when):return events.workflow_finished(self.store,desktop_lock=self.lock,now=when)
    def release(self,when,day='2026-10-22'):return events.release_event(self.store,day,desktop_lock=self.lock,now=when)
    def event(self,day='2026-10-22'):return json.loads(events.event_path(self.root,day).read_text())
    def arm(self):
        self.finish(at(2026,10,13,12));self.published.clear();self.calls.clear()
    def test_finish_publishes_the_horizon_subset_and_arms_one_finite_wake(self):
        r=self.finish(at(2026,10,13,0,5))  # past 10-12 and delivered/cleaned 10-15 are never pinned
        self.assertEqual([e['job'] for p in self.published for e in json.loads(Path(p).read_text())['exports']],['2026-10-20-morning'])
        self.assertEqual([x['posting_date'] for x in r['armed']],['2026-10-22'])
        plist=plistlib.loads(events.plist_path('2026-10-22').read_bytes());wake=datetime.fromisoformat(r['armed'][0]['release_at']).astimezone()
        self.assertTrue(plist['LaunchOnlyOnce']);self.assertFalse({'StartInterval','RunAtLoad','KeepAlive'}&set(plist))
        self.assertEqual(plist['StartCalendarInterval'],{'Month':wake.month,'Day':wake.day,'Hour':wake.hour,'Minute':wake.minute})
        self.assertEqual(plist['ProgramArguments'][-3:],['release-event','--day','2026-10-22'])
        calls=len(self.calls);again=self.finish(at(2026,10,13,0,5))
        self.assertEqual((again['armed'][0]['wake'],[c[1] for c in self.calls[calls:]]),('unchanged',['print']))  # launchd confirms the loaded agent
        self.loaded.clear();self.assertEqual(self.finish(at(2026,10,13,0,5))['armed'][0]['wake'],'loaded')  # same bytes, unloaded agent: reloaded
    def test_publisher_exception_stops_the_remaining_due_dates(self):
        self.enroll(['2026-10-16','2026-10-17']);self.result=OSError('Drive write failed')
        r=self.finish(at(2026,10,13,0,5))
        self.assertEqual((len(self.published),r['published'],r['status']),(1,[],'blocked'))  # like blocked, as week mode
        self.assertIn('held_publish_exception',[x['status'] for x in r['held']])
        self.assertIn('held_after_blocked_publish',[x['status'] for x in r['held']])
    def test_an_armed_day_event_records_the_publisher_exception(self):
        self.enroll(['2026-10-22'],'-only');self.arm();self.result=OSError('Drive write failed')
        r=self.finish(at(2026,10,15,10))  # 2026-10-22 is now within today+7: published by this run, and it raises
        self.assertEqual(r['status'],'blocked')
        self.assertEqual((self.event()['status'],self.event()['publish_status']),('superseded_by_workflow','exception'))

    def test_database_error_from_the_publisher_stops_publishing_and_still_arms(self):
        self.result=sqlite3.OperationalError('database is locked')
        r=self.finish(at(2026,10,13,0,5))
        self.assertEqual(([x['posting_date'] for x in r['armed']],len(self.published)),(['2026-10-22'],1))
        self.assertIn({'posting_date':'2026-10-20','status':'held_publish_exception','reason':'database is locked'},r['held'])
    def test_saved_day_wake_holds_while_any_enrolled_job_is_missing_from_the_queue(self):
        self.arm();before=self.event()
        self.store.jobs=[j for j in self.store.jobs if j['id']!='2026-10-20-morning']  # another date's member
        r=self.release(at(2026,10,15,9,0))
        self.assertEqual((r['status'],r['unresolved_jobs'],self.published,self.event()),('held',['2026-10-20-morning'],[],before))
    def test_unverifiable_drive_copy_holds_publishing_but_still_arms_later_dates(self):
        with patch.object(events.desktop,'delivered_copy_present',side_effect=OSError('Google Drive file identity unavailable')):
            r=self.finish(at(2026,10,13,0,5))
        self.assertEqual((r['status'],r['published'],self.published),('held',[],[]))
        self.assertEqual([x['posting_date'] for x in r['armed']],['2026-10-22'])
    def rename(self,transfer,status='cloud_verified'):
        """A same-ID filename migration of a delivered transfer (the original receipt keeps the old name)."""
        import desktop_name_migration as names
        op={'remote_id':None,'parent_id':'P','sha256':None,'job':None,'asset_slot':None,'old_name':None,'new_name':'renamed.png'}
        with self.store.connect() as c:
            names.init(c);c.execute('INSERT INTO desktop_name_migrations VALUES(?,?,?,?,?,?)',('m-'+transfer,'x',transfer,status,json.dumps({'operation':op}),'now'))
        return lambda body,marker=None:body['destination']=='/D/renamed.png'  # only the renamed file exists in Drive
    def test_renamed_delivery_stays_delivered_and_an_unverified_rename_holds(self):
        present=self.rename('t')
        with patch.object(events.desktop,'delivered_copy_present',side_effect=present):
            r=self.finish(at(2026,10,13,0,5))
        published=[e['job'] for p in self.published for e in json.loads(Path(p).read_text())['exports']]
        self.assertNotIn('2026-10-15-morning',published)  # same Drive file under its new name
        self.assertEqual((r['status'],published),('workflow_finished',['2026-10-20-morning']))  # nothing else held
        self.published.clear()
        with self.store.connect() as c:c.execute("UPDATE desktop_name_migrations SET status='handed'")
        with patch.object(events.desktop,'delivered_copy_present',side_effect=present):
            r=self.finish(at(2026,10,13,0,5))
        self.assertEqual((r['published'],self.published),([],[]));self.assertIn('unverified_jobs_hold',{x['status'] for x in r['held']})
        self.assertEqual([x['posting_date'] for x in r['armed']],['2026-10-22'])  # later dates keep their wake
    def test_release_wake_holds_before_claiming_when_a_drive_copy_is_unverifiable(self):
        self.arm()
        with self.store.connect() as c:  # the armed date's member was handed meanwhile
            c.execute("INSERT INTO desktop_transfers VALUES('t22','2026-10-22-morning','hero:square','s2026-10-22','sig','cloud_verified',?,'now')",(json.dumps({'signature':'sig','parent_id':'P','destination':'/D/f.png'}),))
            c.execute("INSERT INTO desktop_slots VALUES('2026-10-22-morning','hero:square','t22')")
        with patch.object(events.desktop,'delivered_copy_present',side_effect=OSError('Google Drive file identity unavailable')):
            r=self.release(at(2026,10,15,9,0))
        self.assertEqual((r['status'],list(r['jobs']),self.published),('held',['2026-10-22-morning'],[]))
        self.assertEqual(self.event()['status'],'armed')
    def test_release_wake_skips_members_delivered_since_arming(self):
        self.arm()
        with self.store.connect() as c:  # the armed date's member was handed through another route meanwhile
            c.execute("INSERT INTO desktop_transfers VALUES('t22','2026-10-22-morning','hero:square','s2026-10-22','sig','cloud_verified',?,'now')",(json.dumps({'signature':'sig','parent_id':'P','destination':'/D/f.png'}),))
            c.execute("INSERT INTO desktop_slots VALUES('2026-10-22-morning','hero:square','t22')")
        r=self.release(at(2026,10,15,9,0))
        self.assertEqual((r['status'],r['publish'],self.published,self.event()['status']),('no_pending',None,[],'consumed'))

    def test_partially_delivered_day_wake_publishes_only_the_pending_member(self):
        m={'revision':'first-try-delivery-manifest-r1','authorization':{'path':'auth.json','sha256':'a'},
           'exports':[{'job':'2026-10-22-morning','slot':slot,'sha256':'s'+slot,'path':f'outputs/{slot}.png'} for slot in ('hero:square','hero:feed')]}
        mp=self.root/'manifest-two-slots.json';mp.write_text(json.dumps(m))
        (self.root/events.ENROLLMENT).write_text(json.dumps({'revision':'first-try-delivery-enrollment-r1','manifest':{'path':mp.name,'sha256':desktop.sha(mp)}}))
        self.store.jobs+=[{'id':'2026-10-22-morning','date':'2026-10-22'}]
        self.finish(at(2026,10,13,12));self.published.clear()
        with self.store.connect() as c:  # one of the two members was handed through another route meanwhile
            c.execute("INSERT INTO desktop_transfers VALUES('tsq','2026-10-22-morning','hero:square','shero:square','sig','cloud_verified',?,'now')",(json.dumps({'signature':'sig','parent_id':'P','destination':'/D/f.png'}),))
            c.execute("INSERT INTO desktop_slots VALUES('2026-10-22-morning','hero:square','tsq')")
        r=self.release(at(2026,10,15,9,0))
        self.assertEqual((r['status'],len(self.published)),('released',1))
        execution=json.loads(Path(self.published[0]).read_text())
        self.assertEqual([x['slot'] for x in execution['exports']],['hero:feed'])  # the delivered member is not resubmitted
        self.assertEqual(self.event()['execution']['path'],self.published[0])

    def test_a_disproved_local_copy_revokes_its_content_marker(self):
        copy=self.root/'drive/f.png';copy.parent.mkdir(parents=True);copy.write_bytes(b'edited in place')
        with self.store.connect() as c:
            c.execute("UPDATE desktop_transfers SET body=? WHERE id='t'",(json.dumps({'signature':'sig','parent_id':'P','destination':str(copy)}),))
            c.execute('CREATE TABLE IF NOT EXISTS desktop_content_markers(transfer_id TEXT PRIMARY KEY,sha256 TEXT,mtime REAL,verified_at TEXT,basis TEXT)')
            c.execute("INSERT INTO desktop_content_markers VALUES('t','s2026-10-15',1.0,'now','test')")
        with patch.object(events.desktop,'destination',return_value=copy.parent),patch.object(events.desktop,'delivered_copy_present',return_value=False):
            self.assertFalse(events._delivered(self.store,'2026-10-15-morning','hero:square','s2026-10-15',{}))
        with self.store.connect() as c:
            self.assertIsNone(events.desktop.content_marker(c,'t'))  # once evicted, the edited copy cannot pass on it

    def test_a_failed_check_revokes_the_marker_even_if_drive_evicts_the_copy_right_after(self):
        import os
        copy=self.root/'drive/f.png';copy.parent.mkdir(parents=True);copy.write_bytes(b'delivered bytes');os.utime(copy,(1000,1000))
        h=desktop.sha(copy)
        with self.store.connect() as c:
            c.execute("UPDATE desktop_transfers SET sha256=?,body=? WHERE id='t'",(h,json.dumps({'signature':'sig','parent_id':'P','destination':str(copy),'remote_id':'ID1','sha256':h})))
            c.execute('CREATE TABLE IF NOT EXISTS desktop_content_markers(transfer_id TEXT PRIMARY KEY,sha256 TEXT,mtime REAL,verified_at TEXT,basis TEXT)')
            c.execute("INSERT INTO desktop_content_markers VALUES('t',?,1000.0,'now','test')",(h,))
        copy.write_bytes(b'edited in place');os.utime(copy,(1000,1000))  # same size, ID and time; other bytes
        evicted=[False]
        def check(body,marker=None):  # the real check; Drive evicts the copy right after it
            try:return REAL_DELIVERED_COPY_PRESENT(body,marker)
            finally:evicted[0]=True
        with patch.object(events.desktop,'destination',return_value=copy.parent),patch.object(events.desktop,'delivered_copy_present',side_effect=check),\
             patch.object(events.desktop,'drive_id',return_value='ID1'),patch.object(events.desktop,'_dataless',side_effect=lambda p:evicted[0]):
            self.assertFalse(events._delivered(self.store,'2026-10-15-morning','hero:square',h,{}))  # local bytes disprove it
            live={}
            self.assertFalse(events._delivered(self.store,'2026-10-15-morning','hero:square',h,live))  # evicted: no marker vouches
        self.assertIn('no content-version evidence',live['2026-10-15-morning'])

    def test_wake_unlinks_its_own_plist_never_boots_itself_out_and_consumes_once(self):
        self.arm();r=self.release(at(2026,10,15,9,0))
        self.assertEqual((r['status'],r['self_bootout']),('released',False));self.assertFalse(events.plist_path('2026-10-22').exists())
        self.assertNotIn('bootout',[c[1] for c in self.calls]);self.assertEqual(self.event()['status'],'consumed')
        self.assertEqual(json.loads(Path(self.published[0]).read_text())['derived_from']['posting_date'],'2026-10-22')
        self.assertEqual(self.release(at(2026,10,15,9,1))['status'],'held');self.assertEqual(len(self.published),1)
    def test_next_year_or_after_posting_date_wake_never_publishes(self):
        self.arm()
        for when in (at(2027,10,15,9,0),at(2026,10,23,0,0)):self.assertEqual(self.release(when)['status'],'held')
        self.assertEqual((self.published,self.event()['status']),([],'armed'))
    def test_december_release_for_january_posting_survives_a_delay_across_new_year(self):
        self.enroll(['2027-01-05'],'-jan');self.finish(at(2026,12,20,12))
        self.assertEqual(self.event('2027-01-05')['release_at'],'2026-12-29T09:00:00+07:00')
        self.assertEqual(self.release(at(2027,1,2,10),'2027-01-05')['status'],'released')
    def test_changed_enrollment_or_subset_holds_without_consuming(self):
        self.arm();self.enroll(self.DAYS,'-v2')
        self.assertEqual(self.release(at(2026,10,15,9,0))['status'],'held');self.assertEqual(self.event()['status'],'armed')
        self.enroll(self.DAYS);Path(self.event()['subset']['path']).write_text('{}')
        with self.assertRaisesRegex(ValueError,'Missing/changed'):self.release(at(2026,10,15,9,0))
        self.assertEqual(self.published,[])
    def test_replacement_enrollment_cannot_silently_drop_a_pending_event_member(self):
        self.arm();old=self.event()['enrollment_sha256'];self.enroll(['2026-10-20'])
        r=self.finish(at(2026,10,13,12))
        self.assertEqual([(h['posting_date'],h['status']) for h in r['held']],[('2026-10-22','superseded_event_hold')])
        self.assertEqual(self.event()['enrollment_sha256'],old)
    def test_replacement_with_other_bytes_for_the_same_slot_holds_the_pending_member(self):
        self.arm();old=self.event()['enrollment_sha256'];self.enroll(self.DAYS,'-bytes',sha='t')
        r=self.finish(at(2026,10,13,12))
        self.assertIn({'posting_date':'2026-10-22','status':'superseded_event_hold','undelivered_slots':[['2026-10-22-morning','hero:square','s2026-10-22']],'event_enrollment_sha256':old},r['held'])
        self.assertEqual(self.event()['enrollment_sha256'],old)
    def test_busy_wake_keeps_the_event_actionable_without_any_retry_loop(self):
        self.arm();r=events.busy('2026-10-22')
        self.assertEqual((r['status'],r['plist_unlinked'],self.calls,self.event()['status']),('worker_busy',True,[],'armed'))
        r=self.finish(at(2026,10,15,10))
        self.assertIn('2026-10-22',[x['posting_date'] for x in r['published']]);self.assertEqual(self.event()['status'],'superseded_by_workflow')
    def test_no_enrollment_scans_and_writes_nothing_and_the_lock_is_required(self):
        (self.root/events.ENROLLMENT).unlink()
        self.assertEqual(self.finish(at(2026,10,13,12))['status'],'no_enrollment');self.assertFalse((self.root/'data/state/delivery-events').exists())
        with (self.root/'other.lock').open('a') as wrong,self.assertRaisesRegex(ValueError,'Wrong desktop lock'):
            events.workflow_finished(self.store,desktop_lock=wrong)

    def test_changed_row_or_route_never_skips_a_cleaned_delivery_and_is_checked_once_per_invocation(self):
        for live in ({'review_signature':'sig2','route':{'id':'P'}},{'review_signature':'sig','route':{'id':'P2'}}):
            self.live=live;self.published.clear();self.finish(at(2026,10,13,0,5))
            self.assertIn('2026-10-15-morning',[e['job'] for p in self.published for e in json.loads(Path(p).read_text())['exports']])
        self.checked.clear();cache={}
        for _ in range(2):events._delivered(self.store,'2026-10-15-morning','hero:square','s2026-10-15',cache)
        self.assertEqual(self.checked,['2026-10-15-morning'])
        self.finish(at(2026,10,13,0,5));self.assertEqual(len(self.checked),2)  # fresh at the next invocation
    def test_blocked_publish_stops_later_due_dates_but_still_arms_the_future_event(self):
        self.enroll(self.DAYS+['2026-10-19'],'-b');self.result={'status':'blocked','reason':'Interrupted transfer recovered','recovered':['x']}
        r=self.finish(at(2026,10,13,0,5))
        self.assertEqual((r['status'],len(self.published),[x['posting_date'] for x in r['armed']]),('blocked',1,['2026-10-22']))
        self.assertEqual([(h['posting_date'],h['status']) for h in r['held']],[('2026-10-20','held_after_blocked_publish')])
        self.assertTrue(events.plist_path('2026-10-22').exists())
    def test_blocked_wake_reports_blocked_and_never_resubmits(self):
        self.arm();self.result={'status':'blocked','reason':'Interrupted transfer recovered'}
        r=self.release(at(2026,10,15,9,0));e=self.event()
        self.assertEqual((r['status'],e['status'],e['publish_status']),('blocked','consumed','blocked'))
        self.assertEqual((self.release(at(2026,10,15,9,1))['status'],len(self.published)),('held',1))
    def test_unknown_or_unverifiable_job_holds_the_whole_run(self):
        self.live=ValueError('Live assignment/row/brief differs');r=self.finish(at(2026,10,13,0,5))
        self.assertEqual((r['status'],self.published,r['published']),('held',[],[]))  # no due date publishes
        self.assertIn(('2026-10-15-morning','live_binding_unverified'),[(h.get('job'),h['status']) for h in r['held']])
        self.assertTrue(all(h['status'] in ('unverified_jobs_hold','live_binding_unverified') for h in r['held']))
        self.published.clear()
        self.live={'review_signature':'sig','route':{'id':'P'}};self.store.jobs=[j for j in self.store.jobs if j['id']!='2026-10-20-morning']
        r=self.finish(at(2026,10,13,0,5))
        self.assertEqual((r['status'],r['held'],r['unresolved_jobs']),('held',[],['2026-10-20-morning']))
        self.published.clear();self.enroll(['2026-10-19','2026-10-20'],note='-due');self.store.jobs=[j for j in self.store.jobs if j['id']!='2026-10-20-morning']
        r=self.finish(at(2026,10,13,0,5))  # a known due date beside the unknown job publishes nothing
        self.assertEqual((self.published,r['published'],r['unresolved_jobs']),([],[],['2026-10-20-morning']))
        self.assertIn({'posting_date':'2026-10-19','status':'unresolved_jobs_hold','unresolved_jobs':['2026-10-20-morning']},r['held'])

if __name__=='__main__':unittest.main()

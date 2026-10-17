import json,plistlib,sqlite3,sys,tempfile,unittest
from datetime import date,datetime,timezone
from pathlib import Path
from unittest.mock import patch
from zoneinfo import ZoneInfo
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
import delivery_events as events
import delivery_schedule as schedule
import desktop_delivery as desktop
import weekly_delivery_events as weekly

Z=ZoneInfo('Asia/Ho_Chi_Minh')
WEEKLY={'mode':'weekly_horizon','timezone':'Asia/Ho_Chi_Minh'};DAILY={'mode':'calendar_horizon','timezone':'Asia/Ho_Chi_Minh'}
def at(*a):return datetime(*a,tzinfo=Z).astimezone(timezone.utc)
def utc(*a):return datetime(*a,tzinfo=timezone.utc)
def jobs(paths):return [e['job'] for p in paths for e in json.loads(Path(p).read_text())['exports']]

class WeeklyTimingTests(unittest.TestCase):
    def setUp(self):
        self.c=sqlite3.connect(':memory:');self.c.row_factory=sqlite3.Row;schedule.init(self.c)
    def status(self,day,when,policy=WEEKLY,grants=()):
        job={'id':day+'-morning','date':day};cfg={'delivery_policy':policy,'desktop_delivery':{'immediate_exceptions':list(grants)}}
        return schedule.eligibility(self.c,job,{'jobs':[job]},cfg,when)['status']
    def test_all_seven_days_release_together_at_the_previous_monday_0900_local(self):
        week=['2026-10-%d'%d for d in range(26,32)]+['2026-11-01']
        self.assertEqual({self.status(d,at(2026,10,19,8,59)) for d in week},{'waiting'})
        self.assertEqual({self.status(d,at(2026,10,19,9,0)) for d in week},{'due'})
        self.assertEqual(self.c.execute('SELECT COUNT(*) FROM delivery_release_days').fetchone()[0],0)
    def test_utc_instants_are_read_in_the_policy_zone(self):
        self.assertEqual([self.status('2026-10-26',w) for w in (utc(2026,10,18,23,30),utc(2026,10,19,1,59),utc(2026,10,19,2,0))],['waiting','waiting','due'])
    def test_rest_of_this_week_and_next_week_are_due_now_and_past_dates_never(self):
        now=at(2026,10,15,10)
        self.assertEqual([self.status(d,now) for d in ('2026-10-14','2026-10-15','2026-10-18','2026-10-23','2026-10-25','2026-10-26')],['past','due','due','due','due','waiting'])
        grant={'id':'g','jobs':['2026-10-14-morning'],'basis':'User requested','scope':'all_revisions','expires_at':'2026-12-01T00:00:00+07:00'}
        self.assertEqual(self.status('2026-10-14',now,grants=[grant]),'past')
        self.assertEqual(self.status('2026-10-23',now,DAILY),'waiting')  # r125 timing is unchanged
    def test_week_spanning_new_year_and_monday_only_windows(self):
        h=schedule.weekly_horizon({'date':'2027-01-02'},{'delivery_policy':WEEKLY},at(2026,12,20,12))
        self.assertEqual((h['week_start'],h['release_at'],h['deadline'],h['status']),('2026-12-28','2026-12-21T09:00:00+07:00','2027-01-03T00:00:00+07:00','waiting'))
        self.assertEqual(schedule.weekly_horizon({'date':'2027-01-04'},{'delivery_policy':WEEKLY},at(2026,12,28,9))['status'],'due')
        with self.assertRaisesRegex(ValueError,'Monday'):schedule.week_window(date(2026,10,27),Z)

class Store:
    def __init__(self,root):self.root=root;self.jobs=[];self.policy=WEEKLY
    def connect(self):
        c=sqlite3.connect(self.root/'t.sqlite3');c.row_factory=sqlite3.Row;return c
    def inputs(self):return {'jobs':self.jobs},{'delivery_policy':self.policy}

class WeeklyEventTests(unittest.TestCase):
    DAYS=['2026-10-14','2026-10-15','2026-10-16','2026-10-23','2026-10-26','2026-11-01']
    def setUp(self):
        tmp=tempfile.TemporaryDirectory();self.addCleanup(tmp.cleanup);self.root=Path(tmp.name);self.home=self.root/'home'
        (self.root/'data/state').mkdir(parents=True);self.store=Store(self.root);self.calls=[];self.published=[];self.library=[];self.loaded=set();self.fail_bootstrap=False
        self.lock=(self.root/'data/state/desktop-delivery.lock').open('a');self.addCleanup(self.lock.close)
        (self.root/'data/state/delivery-runtime.json').write_text(json.dumps({'python':sys.executable,'path':'/usr/bin'}))
        with self.store.connect() as c:desktop.init(c)
        self.deliver('2026-10-15');self.result={'status':'handed_to_drive'}  # delivered and cleaned before this run
        def run(cmd,*a,**k):  # minimal launchd: print succeeds only for a bootstrapped label not booted out since
            self.calls.append(cmd);name=Path(cmd[-1]).stem if cmd[1]=='bootstrap' else cmd[-1].rsplit('/',1)[-1];rc=0
            if cmd[1]=='print':rc=int(name not in self.loaded)
            elif cmd[1]=='bootout':self.loaded.discard(name)
            elif cmd[1]=='bootstrap' and self.fail_bootstrap:rc=1
            elif cmd[1]=='bootstrap':self.loaded.add(name)
            return type('R',(),{'returncode':rc,'stderr':'bootstrap failed' if rc else '','stdout':''})()
        def publish(store,path,**k):  # records submitted rows; only a full handoff marks exactly those rows delivered
            self.published.append(path);rows=json.loads(Path(path).read_text())['exports']
            if isinstance(self.result,Exception):raise self.result
            if self.result['status']=='handed_to_drive':
                for r in rows:self.deliver(r['job'][:10],r['sha256'])
            return self.result
        def library(store,lock,stopped):self.library.append(stopped);return {'status':'none'}
        for p in (patch.object(events.Path,'home',return_value=self.home),patch.object(events.subprocess,'run',side_effect=run),
                  patch.object(events.ftd,'publish',side_effect=publish),patch.object(events.desktop,'probe_access',return_value={'ok':True}),
                  patch.object(events.ftd,'current_job',return_value=({'review_signature':'sig','route':{'id':'P'}},{})),
                  patch.object(events.desktop,'destination',return_value=Path('/D')),patch.object(events.desktop,'delivered_copy_present',return_value=True),patch.object(events,'_library_boundary',side_effect=library)):
            p.start();self.addCleanup(p.stop)
        self.enroll(self.DAYS)
    def deliver(self,day,sha=None):
        with self.store.connect() as c:
            c.execute("INSERT OR REPLACE INTO desktop_transfers VALUES(?,?,'hero:square',?,'sig','cloud_verified',?,'now')",('t'+day,day+'-morning',sha or 's'+day,json.dumps({'signature':'sig','parent_id':'P','destination':'/D/f.png'})))
            c.execute("INSERT OR REPLACE INTO desktop_slots VALUES(?,'hero:square',?)",(day+'-morning','t'+day))
    def enroll(self,days,note='',shas={}):
        m={'revision':'first-try-delivery-manifest-r1','authorization':{'path':'auth.json','sha256':'a'},
           'exports':[{'job':d+'-morning','slot':'hero:square','sha256':shas.get(d,'s'+d),'path':f'outputs/{d}.png'} for d in days]}
        mp=self.root/f'manifest-{len(days)}{note}.json';mp.write_text(json.dumps(m))
        (self.root/events.ENROLLMENT).write_text(json.dumps({'revision':'first-try-delivery-enrollment-r1','manifest':{'path':mp.name,'sha256':desktop.sha(mp)},'note':note}))
        self.store.jobs+=[{'id':d+'-morning','date':d} for d in days if d+'-morning' not in {j['id'] for j in self.store.jobs}]
    def finish(self,when):return weekly.workflow_finished(self.store,desktop_lock=self.lock,now=when)
    def release(self,when,week='2026-10-26'):return weekly.release_week(self.store,week,desktop_lock=self.lock,now=when)
    def event(self,week='2026-10-26'):return json.loads(weekly.event_path(self.root,week).read_text())
    def arm(self):
        self.finish(at(2026,10,15,10));self.published.clear();self.calls.clear();self.library.clear()
    def day_arm(self):
        self.store.policy=DAILY;events.workflow_finished(self.store,desktop_lock=self.lock,now=at(2026,10,13,12))
        self.store.policy=WEEKLY;self.published.clear();self.calls.clear();self.library.clear()
        return {d:events.event_path(self.root,d).read_bytes() for d in ('2026-10-23','2026-10-26','2026-11-01')}
    def migration(self,r):return {x['posting_date']:x['status'] for x in r['day_event_migration']}
    def test_finish_publishes_every_released_week_and_arms_one_finite_wake_per_later_week(self):
        r=self.finish(at(2026,10,15,10))
        self.assertEqual(([x['week_start'] for x in r['published']],jobs(self.published)),(['2026-10-12','2026-10-19'],['2026-10-16-morning','2026-10-23-morning']))
        self.assertEqual((r['status'],r['coverage'],[x['week_start'] for x in r['armed']]),('workflow_finished','enrolled_manifest_only',['2026-10-26']))
        e=self.event();self.assertEqual((e['release_at'],e['deadline']),('2026-10-19T09:00:00+07:00','2026-11-02T00:00:00+07:00'))
        self.assertEqual(jobs([e['subset']['path']]),['2026-10-26-morning','2026-11-01-morning'])
        plist=plistlib.loads(weekly.plist_path('2026-10-26').read_bytes());wake=datetime.fromisoformat(e['release_at']).astimezone()
        self.assertTrue(plist['LaunchOnlyOnce']);self.assertFalse({'StartInterval','RunAtLoad','KeepAlive'}&set(plist))
        self.assertEqual(plist['StartCalendarInterval'],{'Month':wake.month,'Day':wake.day,'Hour':wake.hour,'Minute':wake.minute})
        self.assertEqual((plist['Label'],plist['ProgramArguments'][-3:]),(desktop.LABEL+'.weekly.2026-10-26',['release-week','--week','2026-10-26']))
        self.assertFalse((self.root/'data/state/delivery-events').exists())
        plist=plistlib.loads(weekly.plist_path(r['armed'][0]['week_start']).read_bytes())  # launchd cannot log on the external volume
        self.assertEqual((plist['StandardOutPath'],plist['StandardErrorPath']),(str(self.home/'Library/Logs/Belle House/desktop-worker.log'),)*2)
    def test_repeated_finish_publishes_nothing_twice_and_leaves_the_wake_untouched(self):
        self.arm();self.deliver('2026-10-16');self.deliver('2026-10-23')
        r=self.finish(at(2026,10,15,11))
        self.assertEqual((self.published,r['published'],r['armed'][0]['wake'],[c[1] for c in self.calls]),([],[],'unchanged',['print']))  # launchd confirms the loaded agent
    def test_week_wake_waits_for_0900_then_consumes_once(self):
        self.arm();r=self.release(at(2026,10,19,8,59))
        self.assertEqual((r['status'],r['plist_unlinked'],self.event()['status']),('held',False,'armed'));self.assertTrue(weekly.plist_path('2026-10-26').exists())
        r=self.release(at(2026,10,19,9,0))
        self.assertEqual((r['status'],r['self_bootout'],self.event()['status']),('released',False,'consumed'));self.assertFalse(weekly.plist_path('2026-10-26').exists())
        self.assertNotIn('bootout',[c[1] for c in self.calls]);self.assertEqual(json.loads(Path(self.published[0]).read_text())['derived_from']['week_start'],'2026-10-26')
        self.assertEqual((self.release(at(2026,10,19,9,1))['status'],len(self.published)),('held',1))
    def test_late_or_next_year_wake_never_publishes_and_an_unreleased_week_expires(self):
        self.arm()
        for when in (at(2027,10,19,9,0),at(2026,11,2,0,0)):self.assertEqual(self.release(when)['status'],'held')
        self.assertEqual((self.published,self.event()['status']),([],'armed'))
        self.assertIn({'week_start':'2026-10-26','status':'expired_without_release'},self.finish(at(2026,11,2,0,0))['held']);self.assertEqual(self.event()['status'],'expired')
    def test_delayed_wake_inside_the_week_submits_only_dates_not_yet_past(self):
        self.arm();self.assertEqual((self.release(at(2026,10,27,10))['status'],jobs(self.published)),('released',['2026-11-01-morning']))
        with self.store.connect() as c:
            st=lambda d:schedule.eligibility(c,{'id':d+'-morning','date':d},{'jobs':self.store.jobs},{'delivery_policy':WEEKLY},at(2026,10,27,10))['status']
            self.assertEqual((st('2026-10-26'),st('2026-11-01')),('past','due'))
    def test_day_wakes_retire_only_once_covered_and_a_rollback_rearms_them_unchanged(self):
        old=self.day_arm();self.assertTrue(events.plist_path('2026-10-23').exists())
        r=self.finish(at(2026,10,15,10))
        self.assertEqual(self.migration(r),{d:'migrated' for d in old})
        self.assertEqual({d:events.event_path(self.root,d).read_bytes() for d in old},old)
        self.assertFalse(any(events.plist_path(d).exists() for d in old))
        self.assertEqual(len(list((weekly.event_dir(self.root)/'day-migrations').glob('*.json'))),3)
        self.assertEqual(self.finish(at(2026,10,15,11))['day_event_migration'],[]);self.published.clear()
        r=events.release_event(self.store,'2026-10-23',desktop_lock=self.lock,now=at(2026,10,16,9))
        self.assertEqual((r['status'],self.published),('held',[]));self.assertIn('calendar_horizon',r['reason'])
        self.store.policy=DAILY;r=events.workflow_finished(self.store,desktop_lock=self.lock,now=at(2026,10,15,11))
        kept=('2026-10-26','2026-11-01')  # 23 October was exactly delivered by the weekly publish, so it is superseded
        self.assertEqual({x['posting_date']:x['wake'] for x in r['armed']},{d:'loaded' for d in kept})
        self.assertEqual({d:events.event_path(self.root,d).read_bytes() for d in kept},{d:old[d] for d in kept})
        w=self.release(at(2026,10,19,9))
        self.assertEqual((w['status'],self.event()['status']),('held','armed'));self.assertIn('weekly_horizon',w['reason'])
    def test_day_wake_with_an_uncovered_pending_member_stays_loaded(self):
        old=self.day_arm();self.enroll([d for d in self.DAYS if d!='2026-10-23'],'-v2')
        r=self.finish(at(2026,10,15,10))
        self.assertIn({'posting_date':'2026-10-23','status':'day_event_migration_hold','uncovered_members':[['2026-10-23-morning','hero:square','s2026-10-23']]},r['held'])
        self.assertEqual((r['status'],self.migration(r)),('held',{'2026-10-23':'day_event_migration_hold','2026-10-26':'migrated','2026-11-01':'migrated'}))
        self.assertTrue(events.plist_path('2026-10-23').exists());self.assertEqual(events.event_path(self.root,'2026-10-23').read_bytes(),old['2026-10-23'])
    def test_blocked_publish_stops_later_weeks_still_arms_and_keeps_uncovered_day_wakes(self):
        self.result={'status':'blocked','reason':'Interrupted transfer recovered','recovered':['x']};self.day_arm()
        r=self.finish(at(2026,10,15,10))
        self.assertEqual((r['status'],len(self.published),[x['week_start'] for x in r['armed']],self.library),('blocked',1,['2026-10-26'],[True]))
        self.assertIn({'week_start':'2026-10-19','status':'held_after_blocked_publish'},r['held'])
        self.assertEqual(self.migration(r),{'2026-10-23':'day_event_migration_hold','2026-10-26':'migrated','2026-11-01':'migrated'})
        self.assertTrue(events.plist_path('2026-10-23').exists())
    def test_blocked_week_wake_is_consumed_and_never_resubmitted(self):
        self.arm();self.result={'status':'blocked','reason':'Interrupted transfer recovered'}
        r=self.release(at(2026,10,19,9));e=self.event()
        self.assertEqual((r['status'],e['status'],e['publish_status'],self.library),('blocked','consumed','blocked',[True]))
        self.assertEqual((self.release(at(2026,10,19,9,1))['status'],len(self.published)),('held',1))
    def test_replacement_enrollment_cannot_drop_a_pending_week_member_and_a_stale_wake_holds(self):
        self.arm();before=self.event();self.enroll([d for d in self.DAYS if d!='2026-11-01'],'-v2')
        r=self.finish(at(2026,10,15,11));self.published.clear()
        self.assertIn({'week_start':'2026-10-26','status':'superseded_event_hold','undelivered_members':[['2026-11-01-morning','hero:square','s2026-11-01']],'event_enrollment_sha256':before['enrollment_sha256']},json.loads(json.dumps(r['held'])))
        self.assertEqual(self.event(),before)
        r=self.release(at(2026,10,19,9))
        self.assertEqual((r['status'],self.event()['status']),('held','armed'));self.assertIn('changed since arming',r['reason'])
        self.enroll(self.DAYS);Path(before['subset']['path']).write_text('{}')
        with self.assertRaisesRegex(ValueError,'Missing/changed'):self.release(at(2026,10,19,9))
        self.assertEqual(self.published,[])
    def test_late_additions_rearm_a_future_week_and_publish_a_released_week_through_workflow_finished(self):
        self.arm();self.enroll(self.DAYS+['2026-10-28'],'-late')
        r=self.finish(at(2026,10,16,10))
        self.assertEqual((r['armed'][0]['wake'],sorted(jobs([self.event()['subset']['path']]))),('unchanged',['2026-10-26-morning','2026-10-28-morning','2026-11-01-morning']))
        self.assertEqual(self.release(at(2026,10,19,9))['status'],'released');self.published.clear()
        self.enroll(self.DAYS+['2026-10-28','2026-10-30'],'-later')
        r=self.finish(at(2026,10,20,10))
        self.assertIn('2026-10-30-morning',jobs([x['subset']['path'] for x in r['published'] if x['week_start']=='2026-10-26']))
        self.assertEqual(self.event()['status'],'consumed')
    def test_busy_week_wake_keeps_the_event_armed_without_any_retry(self):
        self.arm();r=weekly.busy('2026-10-26')
        self.assertEqual((r['status'],r['plist_unlinked'],self.calls,self.event()['status']),('worker_busy',True,[],'armed'))
        r=self.finish(at(2026,10,19,10))
        self.assertIn('2026-10-26',[x['week_start'] for x in r['published']]);self.assertEqual(self.event()['status'],'superseded_by_workflow')
    def test_week_wake_submits_only_saved_members_neither_past_nor_delivered(self):
        self.enroll(self.DAYS+['2026-10-28'],'-x');self.arm();before=self.event();self.deliver('2026-11-01')  # delivered and cleaned
        r=self.release(at(2026,10,27,10));e=self.event()
        self.assertEqual((r['status'],jobs(self.published),self.published,e['status']),('released',['2026-10-28-morning'],[e['execution']['path']],'consumed'))
        lineage=json.loads(Path(self.published[0]).read_text())['derived_from']
        self.assertEqual((lineage['subset'],lineage['manifest'],lineage['week_start']),(before['subset'],before['manifest'],'2026-10-26'))
    def test_week_wake_with_nothing_pending_consumes_without_publishing(self):
        self.arm();self.deliver('2026-11-01');r=self.release(at(2026,10,27,10));e=self.event()
        self.assertEqual((r['status'],self.published,e['status'],e['publish_status']),('no_pending',[],'consumed','no_pending'))
        self.assertEqual(list(weekly.event_dir(self.root).glob('*-exec-*')),[])
    def test_delayed_finish_drops_past_members_from_the_saved_subset_too(self):
        self.arm();r=self.finish(at(2026,10,27,10))
        self.assertEqual((r['status'],jobs(self.published),self.event()['status']),('workflow_finished',['2026-11-01-morning'],'superseded_by_workflow'))
    def test_superseded_week_with_a_job_gone_from_the_queue_still_holds(self):
        self.arm();before=self.event();self.store.jobs=[j for j in self.store.jobs if j['id']!='2026-11-01-morning']
        r=self.finish(at(2026,10,27,10))
        self.assertIn({'week_start':'2026-10-26','status':'superseded_event_hold','undelivered_members':[['2026-11-01-morning','hero:square','s2026-11-01']],'event_enrollment_sha256':before['enrollment_sha256']},r['held'])
        self.assertEqual((self.published,self.event()),([],before))
    def test_changed_bytes_or_a_moved_date_never_retire_a_day_wake(self):
        old=self.day_arm();self.enroll(self.DAYS,'-v2',{'2026-10-26':'x'})
        next(j for j in self.store.jobs if j['id']=='2026-11-01-morning')['date']='2026-11-08'
        r=self.finish(at(2026,10,15,10))
        self.assertEqual([x['week_start'] for x in r['armed']],['2026-10-26','2026-11-02'])
        self.assertEqual(self.migration(r),{'2026-10-23':'migrated','2026-10-26':'day_event_migration_hold','2026-11-01':'day_event_migration_hold'})
        self.assertTrue(all(events.plist_path(d).exists() for d in ('2026-10-26','2026-11-01')))
        self.assertEqual({d:events.event_path(self.root,d).read_bytes() for d in old},old)
    def test_a_released_week_holds_behind_an_incompatible_day_wake_while_later_weeks_arm(self):
        self.day_arm();self.enroll(self.DAYS,'-v2',{'2026-10-23':'x'})
        r=self.finish(at(2026,10,15,10))
        self.assertIn({'week_start':'2026-10-19','status':'day_event_conflict_hold','day_events':[{'posting_date':'2026-10-23','unpublished_members':[['2026-10-23-morning','hero:square','s2026-10-23']]}]},r['held'])
        self.assertEqual((self.published,[x['week_start'] for x in r['armed']]),([],['2026-10-26']))
        self.assertTrue(events.plist_path('2026-10-23').exists())
    def test_publisher_exception_stops_publishing_still_arms_and_keeps_the_day_wake(self):
        self.result=OSError('Drive write interrupted');old=self.day_arm()
        r=self.finish(at(2026,10,15,10))
        self.assertEqual((r['status'],len(self.published),[x['week_start'] for x in r['armed']],self.library),('blocked',1,['2026-10-26'],[True]))
        self.assertIn({'week_start':'2026-10-12','status':'held_publish_exception','reason':'Drive write interrupted'},r['held'])
        self.assertIn({'week_start':'2026-10-19','status':'held_after_blocked_publish'},r['held'])
        self.assertEqual(self.migration(r)['2026-10-23'],'day_event_migration_hold')
        self.assertEqual((events.plist_path('2026-10-23').exists(),events.event_path(self.root,'2026-10-23').read_bytes()),(True,old['2026-10-23']))
    def test_database_error_from_the_publisher_stops_publishing_and_still_arms(self):
        self.result=sqlite3.OperationalError('database is locked')
        r=self.finish(at(2026,10,15,10))
        self.assertEqual((r['status'],len(self.published),[x['week_start'] for x in r['armed']]),('blocked',1,['2026-10-26']))
        self.assertIn({'week_start':'2026-10-12','status':'held_publish_exception','reason':'database is locked'},r['held'])
    def test_saved_week_wake_holds_while_any_enrolled_job_is_missing_from_the_queue(self):
        self.arm();before=self.event()
        self.store.jobs=[j for j in self.store.jobs if j['id']!='2026-10-23-morning']  # another week's member, not this subset's
        r=self.release(at(2026,10,19,9))
        self.assertEqual((r['status'],r['unresolved_jobs'],self.published,self.event()),('held',['2026-10-23-morning'],[],before))
    def test_partial_delivery_covers_only_exactly_delivered_members(self):
        old=self.day_arm();self.result={'status':'partial_delivery','deferred':[{'job':'2026-10-23-morning','slot':'hero:square','status':'waiting'}]}
        r=self.finish(at(2026,10,15,10))
        self.assertEqual((r['status'],jobs(self.published)),('held',['2026-10-23-morning']))
        self.assertEqual(self.migration(r),{'2026-10-23':'day_event_migration_hold','2026-10-26':'migrated','2026-11-01':'migrated'})
        self.assertEqual((events.plist_path('2026-10-23').exists(),events.event_path(self.root,'2026-10-23').read_bytes()),(True,old['2026-10-23']))
    def test_matching_plist_without_a_loaded_agent_is_reloaded(self):
        self.arm();self.loaded.clear()  # a crash between plist write and bootstrap
        r=self.finish(at(2026,10,15,11))
        self.assertEqual((r['armed'][0]['wake'],[c[1] for c in self.calls]),('loaded',['print','bootout','print','bootstrap']))
    def test_failed_bootstrap_holds_the_week_and_keeps_its_day_wakes(self):
        self.day_arm();self.fail_bootstrap=True
        with patch('time.sleep'):r=self.finish(at(2026,10,15,10))
        self.assertEqual((r['status'],r['armed'],weekly.plist_path('2026-10-26').exists()),('held',[],False))
        self.assertIn('bootstrap failed',next(x['reason'] for x in r['held'] if x.get('week_start')=='2026-10-26'))
        self.assertEqual(self.migration(r),{'2026-10-23':'migrated','2026-10-26':'day_event_migration_hold','2026-11-01':'day_event_migration_hold'})
        self.assertTrue(all(events.plist_path(d).exists() for d in ('2026-10-26','2026-11-01')))
    def replaced(self):  # day wakes migrated, week released, 26 October then replaced and published with new bytes
        self.day_arm();self.finish(at(2026,10,15,10));self.assertEqual(self.release(at(2026,10,19,9))['status'],'released')
        self.enroll(self.DAYS,'-v2',{'2026-10-26':'x'});self.assertEqual(self.finish(at(2026,10,20,10))['status'],'workflow_finished')
        self.enroll(self.DAYS+['2026-10-30'],'-v3',{'2026-10-26':'x'});self.published.clear()
        return next((weekly.event_dir(self.root)/'day-migrations').glob('2026-10-26.*.json'))
    def test_a_validly_migrated_day_wake_never_resurrects_its_old_bytes(self):
        receipt=self.replaced();before=receipt.read_bytes()
        r=self.finish(at(2026,10,21,10))
        self.assertEqual((r['status'],jobs(self.published),r['day_event_migration']),('workflow_finished',['2026-10-30-morning'],[]))
        self.assertEqual(receipt.read_bytes(),before)
    def test_a_corrupt_migration_receipt_holds_instead_of_skipping(self):
        receipt=self.replaced();receipt.write_text('{}')
        r=self.finish(at(2026,10,21,10));reason='Day event migration receipt invalid: '+str(receipt)
        self.assertIn({'week_start':'2026-10-26','status':'day_event_conflict_hold','day_events':[{'posting_date':'2026-10-26','reason':reason}]},r['held'])
        self.assertIn({'posting_date':'2026-10-26','status':'day_event_migration_hold','reason':reason},r['held'])
        self.assertEqual((r['status'],self.published,receipt.read_text()),('held',[],'{}'))
    def test_a_restored_day_plist_reactivates_the_migrated_day_event(self):
        receipt=self.replaced();before=receipt.read_bytes()
        p=events.plist_path('2026-10-26');p.parent.mkdir(parents=True,exist_ok=True);p.write_bytes(b'')  # rollback
        r=self.finish(at(2026,10,21,10))
        self.assertIn({'week_start':'2026-10-26','status':'day_event_conflict_hold','day_events':[{'posting_date':'2026-10-26','unpublished_members':[['2026-10-26-morning','hero:square','s2026-10-26']]}]},r['held'])
        self.assertEqual((r['status'],self.published,self.migration(r)['2026-10-26'],receipt.read_bytes()),('held',[],'day_event_migration_hold',before))
    def test_namespaces_and_modes_never_cross(self):
        self.arm();self.assertEqual(self.release(at(2026,10,19,9),'2026-10-23')['reason'],'No matching saved week event')
        self.assertFalse(events.event_path(self.root,'2026-10-26').exists());self.assertNotEqual(weekly.label('2026-10-26'),events.label('2026-10-26'))
        with self.assertRaisesRegex(ValueError,'calendar_horizon delivery mode is not active'):events.workflow_finished(self.store,desktop_lock=self.lock,now=at(2026,10,15,10))
        self.store.policy=DAILY
        with self.assertRaisesRegex(ValueError,'weekly_horizon delivery mode is not active'):self.finish(at(2026,10,15,10))
        self.assertEqual(self.published,[])
    def test_delivered_member_no_longer_in_drive_is_published_again(self):
        with patch.object(events.desktop,'delivered_copy_present',return_value=False):
            r=self.finish(at(2026,10,15,10))
        self.assertIn('2026-10-15-morning',jobs(self.published))  # recorded as delivered, but its Drive copy is gone
    def test_unverifiable_drive_copy_holds_publishing_but_still_arms_later_weeks(self):
        with patch.object(events.desktop,'delivered_copy_present',side_effect=OSError('Google Drive file identity unavailable')):
            r=self.finish(at(2026,10,15,10))
        self.assertEqual((r['status'],r['published'],self.published),('held',[],[]))
        self.assertIn('unverified_jobs_hold',{x['status'] for x in r['held']})
        self.assertTrue(r['armed'])  # later weeks still get their release wake
    def rename(self,transfer,status='cloud_verified'):
        """A same-ID filename migration of a delivered transfer (the original receipt keeps the old name)."""
        import desktop_name_migration as names
        op={'remote_id':None,'parent_id':'P','sha256':None,'job':None,'asset_slot':None,'old_name':None,'new_name':'renamed.png'}
        with self.store.connect() as c:
            names.init(c);c.execute('INSERT INTO desktop_name_migrations VALUES(?,?,?,?,?,?)',('m-'+transfer,'x',transfer,status,json.dumps({'operation':op}),'now'))
        return lambda body,marker=None:body['destination']=='/D/renamed.png'  # only the renamed file exists in Drive
    def test_renamed_delivery_stays_delivered_and_an_unverified_rename_holds(self):
        present=self.rename('t2026-10-15')
        with patch.object(events.desktop,'delivered_copy_present',side_effect=present):
            r=self.finish(at(2026,10,15,10))
        self.assertNotIn('2026-10-15-morning',jobs(self.published))  # same Drive file under its new name
        self.assertEqual(r['status'],'workflow_finished');self.assertIn('2026-10-16-morning',jobs(self.published))  # nothing else held
        self.published.clear()
        with self.store.connect() as c:c.execute("UPDATE desktop_name_migrations SET status='handed'")
        with patch.object(events.desktop,'delivered_copy_present',side_effect=present):
            r=self.finish(at(2026,10,15,10))
        self.assertEqual((r['published'],self.published),([],[]));self.assertIn('unverified_jobs_hold',{x['status'] for x in r['held']})
        self.assertTrue(r['armed'])  # later weeks keep their release wake
    def test_release_wake_holds_before_claiming_when_a_drive_copy_is_unverifiable(self):
        self.arm();self.deliver('2026-10-26')  # one member of the armed week was handed meanwhile
        with patch.object(events.desktop,'delivered_copy_present',side_effect=OSError('Google Drive file identity unavailable')):
            r=self.release(at(2026,10,19,9,0))
        self.assertEqual((r['status'],list(r['jobs']),self.published),('held',['2026-10-26-morning'],[]))
        self.assertEqual(self.event()['status'],'armed')  # nothing claimed: workflow-finished can still publish it
    def test_unknown_manifest_job_holds_the_run(self):
        self.store.jobs=[j for j in self.store.jobs if j['id']!='2026-10-23-morning']
        r=self.finish(at(2026,10,15,10))
        self.assertEqual((r['status'],r['unresolved_jobs']),('held',['2026-10-23-morning']))
        # the released weeks of this date publish when nothing is unresolved; with an unknown job none of them does
        self.assertEqual((r['published'],self.published),([],[]))
        self.assertEqual({x['status'] for x in r['held'] if x.get('week_start') in ('2026-10-12','2026-10-19')},{'unresolved_jobs_hold'})
    def test_no_enrollment_writes_nothing_and_the_lock_is_required(self):
        (self.root/events.ENROLLMENT).unlink()
        self.assertEqual(self.finish(at(2026,10,15,10))['status'],'no_enrollment');self.assertFalse(weekly.event_dir(self.root).exists())
        with (self.root/'other.lock').open('a') as wrong,self.assertRaisesRegex(ValueError,'Wrong desktop lock'):weekly.workflow_finished(self.store,desktop_lock=wrong)
    def test_tick_never_publishes_an_enrollment_in_either_event_mode(self):
        self.assertTrue(desktop.event_mode_hold(self.store)['reason'].startswith('weekly_horizon: '))
        self.store.policy=DAILY
        self.assertEqual(desktop.event_mode_hold(self.store)['reason'],'calendar_horizon: the first-try enrollment publishes only through workflow-finished or its saved release event')
        self.store.policy={'mode':'legacy'};self.assertIsNone(desktop.event_mode_hold(self.store))
        self.store.policy=WEEKLY;(self.root/events.ENROLLMENT).unlink();self.assertIsNone(desktop.event_mode_hold(self.store))

if __name__=='__main__':unittest.main()

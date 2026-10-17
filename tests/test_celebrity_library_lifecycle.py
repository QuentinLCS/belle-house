"""celebrity-library-obligations-r1 (r3): durable exact mirror obligations consumed at existing locked boundaries.

Real sqlite store and real lock file. The global reconcile_ids is never used: only the exact obligation's
current dated transfer is bound. Drive identity, bytes and the mirror itself are stubbed; the stub writes the
library slot rows a real mirror would, so consumption must be proven against exact bytes.
No polling, no queue or journal scan, no automatic retry; dry runs write nothing.
"""
import contextlib
import fcntl
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
SNAPSHOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(SNAPSHOT/'scripts'))
import celebrity_library as library
import delivery_events as events
import desktop_delivery as desktop
import desktop_required_delivery as required
import drive_delivery as dd
from test_desktop_delivery import Store

JOB='2027-01-11-morning'  # required-only: no first-try enrollment or manifest exists
SLOT='celebrity:square'
SHA='a'*64


class Lifecycle(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory();self.addCleanup(tmp.cleanup);self.root=Path(tmp.name)
        (self.root/'data/state').mkdir(parents=True);(self.root/'D').mkdir()
        self.store=Store(self.root)
        with self.store.connect() as c:desktop.init(c)
        self.lock=(self.root/'data/state/desktop-delivery.lock').open('a');self.addCleanup(self.lock.close)
        fcntl.flock(self.lock,fcntl.LOCK_EX|fcntl.LOCK_NB)  # the worker's held lock, as in desktop_delivery.main
        self.drive_ids={}  # destination name -> Drive ID once Google Drive has assigned one
        p=patch.object(desktop,'drive_id',side_effect=self.drive_id);p.start();self.addCleanup(p.stop)
        p=patch.object(desktop,'sha',side_effect=lambda path:self.bytes.get(Path(path).name));p.start();self.addCleanup(p.stop)
        self.bytes={}
        self.mirror=patch.object(library,'mirror_processed',side_effect=self.mirror_result);self.mirror_mock=self.mirror.start();self.addCleanup(self.mirror.stop)
        self.outcome={'status':'checked','jobs':{JOB:{'status':'handed_to_drive_advisory','changed_files':1}}}
        self.library_bytes=None  # None: the stub mirrors each exact obligation's bytes; else the sha it writes instead
        self.exact_calls=[]

    def drive_id(self,path):
        if Path(path).name not in self.drive_ids:raise OSError('Drive has not assigned an ID yet')
        return self.drive_ids[Path(path).name]

    def mirror_result(self,store,job_ids,dry_run=False,exact=None):
        self.exact_calls.append(list(exact or []))
        if isinstance(self.outcome,Exception):raise self.outcome
        if ((self.outcome.get('jobs') or {}).get(JOB) or {}).get('status') in ('handed_to_drive','handed_to_drive_advisory'):
            self.library_copy(exact or [])
        return self.outcome

    def library_copy(self,exact):
        with self.store.connect() as c:
            for job,slot,sha in exact:
                token='lib-'+slot+'-'+sha[:6]
                c.execute('INSERT OR REPLACE INTO desktop_transfers VALUES(?,?,?,?,?,?,?,?)',(token,job,'library:'+slot,self.library_bytes or sha,'sig','handed_to_drive','{}','now'))
                c.execute('INSERT OR REPLACE INTO desktop_slots VALUES(?,?,?)',(job,'library:'+slot,token))

    def handoff(self,job=JOB,slot=SLOT,sha=SHA,token='t-dated',remote_id=None,name='card.png'):
        """What desktop.write_file leaves behind: a handed transfer owning the dated slot."""
        body={'job':job,'slot':slot,'sha256':sha,'destination':str(self.root/'D'/name),'destination_name':name,'remote_id':remote_id}
        self.bytes[name]=sha;(self.root/'D'/name).write_bytes(sha.encode())  # the dated copy on the Drive mount
        if remote_id:self.drive_ids[name]=remote_id
        with self.store.connect() as c:
            c.execute('INSERT INTO desktop_transfers VALUES(?,?,?,?,?,?,?,?)',(token,job,slot,sha,'sig','handed_to_drive',json.dumps(body),'now'))
            c.execute('INSERT OR REPLACE INTO desktop_slots VALUES(?,?,?)',(job,slot,token))

    def obligations(self):
        with self.store.connect() as c:
            if not c.execute("SELECT 1 FROM sqlite_master WHERE name='celebrity_library_obligations'").fetchone():return {}
            return {(r['job'],r['slot'],r['sha256']):r['status'] for r in c.execute('SELECT * FROM celebrity_library_obligations')}

    def consume(self,lock=None):return library.consume_obligations(self.store,lock or self.lock)


class ObligationTests(Lifecycle):
    def test_required_only_job_waits_for_id_then_later_bind_consumes_once_without_root(self):
        library.record_obligations(self.store,JOB,[(SLOT,SHA)]);self.handoff()
        r=self.consume()  # immediately after the required handoff: no Drive ID yet
        self.assertEqual(r['jobs'][JOB]['status'],'waiting_for_drive_id');self.mirror_mock.assert_not_called()
        self.assertEqual(self.obligations(),{(JOB,SLOT,SHA):'pending'})
        self.drive_ids['card.png']='file-1'  # Google Drive assigns the ID later
        with patch.object(desktop,'reconcile_ids') as reconcile:
            # A later existing locked boundary with no enrollment (not a manifest member, no root follow-up call).
            out=events.workflow_finished(self.store,desktop_lock=self.lock)
        self.assertEqual(out['status'],'no_enrollment')
        self.assertEqual(out['celebrity_library']['jobs'][JOB]['status'],'consumed')
        reconcile.assert_not_called()  # r3: only the exact obligation transfer is bound
        self.assertEqual(self.mirror_mock.call_args.args[1],[JOB])
        with self.store.connect() as c:
            self.assertEqual(json.loads(c.execute("SELECT body FROM desktop_transfers WHERE id='t-dated'").fetchone()[0])['remote_id'],'file-1')
            row=c.execute('SELECT * FROM celebrity_library_obligations').fetchone()
        self.assertEqual((row['status'],row['transfer_id']),('consumed','t-dated'))
        self.assertEqual(self.consume(),{'status':'no_obligations'});self.assertEqual(self.mirror_mock.call_count,1)

    def test_other_job_slot_or_library_slot_never_activate_and_new_bytes_supersede(self):
        library.record_obligations(self.store,JOB,[(SLOT,SHA)])
        self.handoff(job='2027-01-12-evening',token='t-other',remote_id='x',name='other.png')  # other job
        self.handoff(slot='celebrity:story',token='t-story',remote_id='y',name='story.png')  # other slot
        self.assertEqual(self.consume()['jobs'][JOB]['status'],'waiting_for_drive_id');self.mirror_mock.assert_not_called()
        self.handoff(sha='b'*64,token='t-bytes',remote_id='z',name='new.png')  # the dated slot now holds other bytes
        r=self.consume()['jobs'][JOB]
        self.assertEqual((r['status'],r['formats'][SLOT]['state']),('invalidated','superseded'));self.mirror_mock.assert_not_called()
        self.assertEqual(self.obligations(),{(JOB,SLOT,SHA):'superseded'})
        with self.assertRaisesRegex(ValueError,'dated slots only'):
            library.record_obligations(self.store,JOB,[('library:'+SLOT,SHA)])

    def test_all_recorded_formats_must_be_bound_before_one_mirror(self):
        library.record_obligations(self.store,JOB,[(SLOT,SHA),('celebrity:story','c'*64)])
        self.handoff(remote_id='file-1')
        self.assertEqual(self.consume()['jobs'][JOB],{'status':'waiting_for_drive_id','pending_slots':['celebrity:story']})
        self.handoff(slot='celebrity:story',sha='c'*64,token='t-story',name='story.png');self.drive_ids['story.png']='file-2'
        self.assertEqual(self.consume()['jobs'][JOB]['status'],'consumed');self.assertEqual(self.mirror_mock.call_count,1)

    def test_failed_or_changed_source_mirror_is_held_and_never_retried(self):
        for outcome in ({'status':'checked','jobs':{JOB:{'status':'source_changed'}}},
                        {'status':'checked','jobs':{JOB:{'status':'blocked','reason':'Scheduled celebrity copy changed; library update held'}}},
                        {'status':'no_current_jobs','past_date_not_mirrored':[JOB]},
                        ValueError('Celebrity library parent identity changed')):
            with self.subTest(outcome=str(outcome)[:40]):
                with self.store.connect() as c:c.execute('DELETE FROM celebrity_library_obligations') if c.execute("SELECT 1 FROM sqlite_master WHERE name='celebrity_library_obligations'").fetchone() else None
                self.mirror_mock.reset_mock();self.outcome=outcome
                library.record_obligations(self.store,JOB,[(SLOT,SHA)])
                with self.store.connect() as c:c.execute('DELETE FROM desktop_slots');c.execute('DELETE FROM desktop_transfers')
                self.handoff(remote_id='file-1')
                self.assertEqual(self.consume()['jobs'][JOB]['status'],'held')
                self.assertEqual(self.obligations(),{(JOB,SLOT,SHA):'held'})
                self.assertEqual(self.consume(),{'status':'no_obligations'});self.assertEqual(self.mirror_mock.call_count,1)

    def test_interrupted_mirror_is_held_not_retried(self):
        library.record_obligations(self.store,JOB,[(SLOT,SHA)]);self.handoff(remote_id='file-1')
        with self.store.connect() as c:c.execute("UPDATE celebrity_library_obligations SET status='mirroring'")
        self.assertEqual(self.consume()['jobs'][JOB],{'status':'held','reason':'interrupted_mirror'})
        self.mirror_mock.assert_not_called();self.assertEqual(self.obligations(),{(JOB,SLOT,SHA):'held'})

    def test_new_bytes_supersede_the_older_obligation(self):
        library.record_obligations(self.store,JOB,[(SLOT,SHA)])
        library.record_obligations(self.store,JOB,[(SLOT,'d'*64)])
        self.assertEqual(self.obligations(),{(JOB,SLOT,SHA):'superseded',(JOB,SLOT,'d'*64):'pending'})

    def test_dry_run_reports_ready_but_activates_and_writes_nothing(self):
        library.record_obligations(self.store,JOB,[(SLOT,SHA)]);self.handoff(remote_id='file-1')
        with patch.object(desktop,'reconcile_ids') as reconcile:
            self.assertEqual(library.consume_obligations(self.store,self.lock,dry_run=True)['jobs'][JOB]['status'],'ready')
        reconcile.assert_not_called();self.mirror_mock.assert_not_called();self.assertEqual(self.obligations(),{(JOB,SLOT,SHA):'pending'})

    def test_nothing_recorded_is_read_only(self):
        with patch.object(desktop,'reconcile_ids') as reconcile:self.assertEqual(self.consume(),{'status':'no_obligations'})
        reconcile.assert_not_called()
        with self.store.connect() as c:
            self.assertIsNone(c.execute("SELECT 1 FROM sqlite_master WHERE name='celebrity_library_obligations'").fetchone())


class LockTests(Lifecycle):
    def test_wrong_handle_or_lock_held_by_another_owner_changes_nothing(self):
        library.record_obligations(self.store,JOB,[(SLOT,SHA)]);self.handoff(remote_id='file-1')
        with (self.root/'other.lock').open('a') as wrong,self.assertRaisesRegex(ValueError,'Wrong desktop lock'):
            self.consume(wrong)
        with (self.root/'data/state/desktop-delivery.lock').open('a') as second,self.assertRaises(BlockingIOError):
            self.consume(second)  # same file, but another open description than the worker's held lock
        self.mirror_mock.assert_not_called();self.assertEqual(self.obligations(),{(JOB,SLOT,SHA):'pending'})

    def test_exact_bind_commits_before_the_mirror_and_never_reenters_the_consumer(self):
        library.record_obligations(self.store,JOB,[(SLOT,SHA)]);self.handoff();self.drive_ids['card.png']='file-1'
        seen=[]
        def mirror(store,job_ids,dry_run=False,exact=None):
            with store.connect() as c:  # a fresh connection sees the committed ID and activation
                seen.append((json.loads(c.execute("SELECT body FROM desktop_transfers WHERE id='t-dated'").fetchone()[0])['remote_id'],
                             c.execute('SELECT status FROM celebrity_library_obligations').fetchone()[0]))
            self.library_copy(exact);return self.outcome
        self.mirror_mock.side_effect=mirror
        with patch.object(library,'consume_obligations',wraps=library.consume_obligations) as consumer:
            self.assertEqual(consumer(self.store,self.lock)['jobs'][JOB]['status'],'consumed')
        self.assertEqual(seen,[('file-1','mirroring')]);self.assertEqual(consumer.call_count,1)


class RenamedDatedCopyTests(Lifecycle):
    def rename(self,status):
        import desktop_name_migration as names
        op={'remote_id':'file-1','parent_id':None,'sha256':SHA,'job':JOB,'asset_slot':SLOT,'old_name':'card.png','new_name':'renamed.png'}
        with self.store.connect() as c:
            names.init(c);c.execute('INSERT INTO desktop_name_migrations VALUES(?,?,?,?,?,?)',('m1','x','t-dated',status,json.dumps({'operation':op}),'now'))

    def test_obligation_follows_an_authenticated_rename_and_holds_an_unresolved_one(self):
        self.handoff(remote_id='file-1')
        (self.root/'D'/'card.png').rename(self.root/'D'/'renamed.png');self.drive_ids['renamed.png']='file-1';self.bytes['renamed.png']=SHA
        self.rename('cloud_verified')
        with self.store.connect() as c:
            self.assertEqual(library.verify_exact(c,JOB,SLOT,SHA),('ready','t-dated','exact dated copy bound'))  # the renamed copy
        with self.store.connect() as c:c.execute("UPDATE desktop_name_migrations SET status='handed'")
        with self.store.connect() as c:
            state,_,detail=library.verify_exact(c,JOB,SLOT,SHA)
        self.assertEqual(state,'held');self.assertIn('filename migration unresolved',detail)


class BoundaryTests(Lifecycle):
    def test_release_event_and_blocked_workflow_boundaries(self):
        self.assertEqual(events._library_boundary(self.store,self.lock,True),{'status':'held_after_blocked_publish'})
        library.record_obligations(self.store,JOB,[(SLOT,SHA)]);self.handoff(remote_id='file-1')
        self.assertEqual(events._library_boundary(self.store,self.lock,True),{'status':'held_after_blocked_publish'})
        self.assertEqual(self.obligations(),{(JOB,SLOT,SHA):'pending'})
        with (self.root/'other.lock').open('a') as wrong:
            self.assertEqual(events._library_boundary(self.store,wrong,False)['status'],'held')
        self.assertEqual(events._library_boundary(self.store,self.lock,False)['jobs'][JOB]['status'],'consumed')


class DeliverRequiredTests(Lifecycle):
    def run_request(self,role,lock=True):
        (self.root/'config').mkdir(exist_ok=True);(self.root/'config/workflow.json').write_text('{}')
        cfg={'automatic_upload_enabled':True,'automation_policy':{'authorization_basis':'auto'},
             'desktop_delivery':{'enabled':True,'required_deliverable_availability':{'enabled':True},'celebrity_library':{'enabled':True}}}
        asset={'asset_id':'card','role':role,'export_profile':'square','file':{'sha256':SHA}}
        job={'id':JOB,'date':'2027-01-11','review_signature':'b'*64,'route':{'id':'P'}}
        self.store.inputs=lambda:({'jobs':[job]},cfg)
        request={'job':JOB,'signature':'b'*64,'config_sha256':'c'*64,'files':[{'asset_id':'card','sha256':SHA}]}
        plan={'sha256':SHA,'destination':str(self.root/'D/card.png'),'parent_id':'P'}
        recorded_before_write=[]
        def write_file(store,body):
            recorded_before_write.append(dict(self.obligations()))
            self.handoff(slot='celebrity:'+asset['export_profile'],sha=SHA) if role=='celebrity' else None
            return 't-dated'
        with contextlib.ExitStack() as s:
            for target,name,value in ((required.subprocess,'run',type('R',(),{'returncode':0})()),
                    (dd,'get_job',job),(desktop,'source_matches',True),(dd,'delivery_files',[asset]),
                    (required.automation_policy,'evaluate',{'accepted':True,'status':'policy_acceptance'}),
                    (dd,'authorize_scope',None),(dd,'enqueue',None),(required.delivery_schedule,'eligibility',{'status':'due'}),
                    (required.quality,'dependency_paths',[]),(required.quality,'capture','seal'),(required.quality,'conclude','c'),
                    (required.quality,'current',job),(desktop,'accepted',True),(desktop,'destination',self.root/'D'),
                    (desktop,'plan_file',plan),(desktop,'config_paths',(self.root,self.root/'source.xlsm'))):
                s.enter_context(patch.object(target,name,return_value=value))
            s.enter_context(patch.object(desktop,'write_file',side_effect=write_file))
            s.enter_context(patch('campaign_file_holds.require_allowed'))
            s.enter_context(patch('read_schedule.read_schedule',return_value={'jobs':[job]}))
            s.enter_context(patch('scene_proof_cache.proof_session',return_value=contextlib.nullcontext()))
            s.enter_context(patch.object(desktop,'sha',side_effect=lambda p:'c'*64 if Path(p).name=='workflow.json' else self.bytes.get(Path(p).name)))
            return required.run(self.store,request,desktop_lock=self.lock if lock else None),recorded_before_write

    def test_obligation_is_committed_before_the_dated_write_and_waits_honestly(self):
        r,before=self.run_request('celebrity')
        self.assertEqual(before,[{(JOB,SLOT,SHA):'pending'}])  # durable before any handoff
        self.assertEqual(r['status'],'handed_to_drive')
        self.assertEqual(r['celebrity_library']['boundary']['jobs'][JOB]['status'],'waiting_for_drive_id')
        self.mirror_mock.assert_not_called()
        self.drive_ids['card.png']='file-1'
        self.assertEqual(self.consume()['jobs'][JOB]['status'],'consumed')

    def test_without_lock_only_records(self):
        r,_=self.run_request('celebrity',lock=False)
        self.assertEqual(r['celebrity_library'],{'obligations':[{'job':JOB,'slot':SLOT,'sha256':SHA,'status':'pending'}]})
        self.mirror_mock.assert_not_called()

    def test_ordinary_request_is_a_boundary_for_open_obligations(self):
        library.record_obligations(self.store,JOB,[(SLOT,SHA)])  # left open by an earlier celebrity handoff
        with patch.object(library,'consume_obligations',wraps=library.consume_obligations) as consumer:
            r,_=self.run_request('hero')
        self.assertEqual(consumer.call_count,1);self.assertNotIn('obligations',r['celebrity_library'])
        self.assertIn('boundary',r['celebrity_library'])

    def test_non_celebrity_request_records_nothing(self):
        r,_=self.run_request('hero')
        self.assertNotIn('celebrity_library',r);self.assertEqual(self.obligations(),{})


class R3RepairTests(Lifecycle):
    """Independent review r2 findings: (1) global reconcile, (2) stale activation, (3) dry-run mutation."""
    def projection(self):
        with self.store.connect() as c:return list(c.iterdump())

    def test_unrelated_handed_transfer_is_never_read_bound_or_rewritten(self):
        self.handoff(job='2020-01-01-evening',slot='hero:square',sha='e'*64,token='t-unrelated',name='unrelated.png')
        self.drive_ids['unrelated.png']='unrelated-cloud-id'  # its ID is available: a global reconcile would bind it
        with self.store.connect() as c:before=c.execute("SELECT body,updated FROM desktop_transfers WHERE id='t-unrelated'").fetchone()
        library.record_obligations(self.store,JOB,[(SLOT,SHA)]);self.handoff()
        touched=[]
        desktop.drive_id.side_effect=lambda path:(touched.append(Path(path).name),self.drive_id(path))[1]
        desktop.sha.side_effect=lambda path:(touched.append(Path(path).name),self.bytes.get(Path(path).name))[1]
        self.assertEqual(self.consume()['jobs'][JOB]['status'],'waiting_for_drive_id')
        self.drive_ids['card.png']='file-1'
        self.assertEqual(self.consume()['jobs'][JOB]['status'],'consumed')
        with self.store.connect() as c:after=c.execute("SELECT body,updated FROM desktop_transfers WHERE id='t-unrelated'").fetchone()
        self.assertEqual(tuple(before),tuple(after));self.assertIsNone(json.loads(after[0])['remote_id'])
        self.assertNotIn('unrelated.png',touched);self.assertEqual(set(touched),{'card.png'})

    def test_transfer_queries_are_keyed_by_exact_job_and_slot(self):
        library.record_obligations(self.store,JOB,[(SLOT,SHA)]);self.handoff(remote_id='file-1')
        statements=[];connect=self.store.connect
        def traced():
            c=connect();c.set_trace_callback(statements.append);return c
        with patch.object(self.store,'connect',side_effect=traced):
            self.assertEqual(self.consume()['jobs'][JOB]['status'],'consumed')
        journal=[q for q in statements if 'desktop_transfers' in q and not q.lstrip().upper().startswith('INSERT')]
        self.assertTrue(journal)
        for q in journal:  # every journal read/write names one exact slot owner or one exact transfer id
            self.assertTrue("WHERE s.job=" in q or "WHERE id=" in q,q)

    def test_activated_format_replaced_while_sibling_waits_is_never_consumed(self):
        library.record_obligations(self.store,JOB,[(SLOT,SHA),('celebrity:story','c'*64)])
        self.handoff(remote_id='file-1')  # square bound; story not yet handed
        self.assertEqual(self.consume()['jobs'][JOB],{'status':'waiting_for_drive_id','pending_slots':['celebrity:story']})
        self.assertEqual(self.obligations()[(JOB,SLOT,SHA)],'activated')
        self.handoff(sha='f'*64,token='t-square-2',remote_id='file-9',name='card2.png')  # square replaced by other bytes
        self.handoff(slot='celebrity:story',sha='c'*64,token='t-story',remote_id='file-2',name='story.png')
        r=self.consume()['jobs'][JOB]
        self.assertEqual((r['status'],r['formats'][SLOT]['state']),('invalidated','superseded'))
        self.mirror_mock.assert_not_called();self.assertEqual(self.obligations()[(JOB,SLOT,SHA)],'superseded')
        r=self.consume()['jobs'][JOB]  # next boundary: only the still-exact story obligation is mirrored
        self.assertEqual(r['status'],'consumed');self.assertEqual(self.exact_calls,[[(JOB,'celebrity:story','c'*64)]])
        self.assertEqual(self.obligations(),{(JOB,SLOT,SHA):'superseded',(JOB,'celebrity:story','c'*64):'consumed'})

    def test_activated_copy_whose_local_bytes_or_drive_id_changed_is_held(self):
        for change,reason in ((lambda:self.bytes.__setitem__('card.png','9'*64),'dated copy bytes changed'),
                              (lambda:self.drive_ids.__setitem__('card.png','other-file'),'dated copy Drive ID changed')):
            with self.subTest(reason):
                with self.store.connect() as c:
                    for t in ('desktop_slots','desktop_transfers','celebrity_library_obligations'):c.execute('DELETE FROM '+t) if t!='celebrity_library_obligations' or c.execute("SELECT 1 FROM sqlite_master WHERE name=?",(t,)).fetchone() else None
                library.record_obligations(self.store,JOB,[(SLOT,SHA),('celebrity:story','c'*64)]);self.handoff(remote_id='file-1')
                self.assertEqual(self.consume()['jobs'][JOB]['status'],'waiting_for_drive_id')
                change()
                r=self.consume()['jobs'][JOB]
                self.assertEqual((r['status'],r['formats'][SLOT]),('invalidated',{'state':'held','reason':reason}))
                self.assertEqual(self.obligations()[(JOB,SLOT,SHA)],'held');self.mirror_mock.assert_not_called()

    def test_mirror_claiming_success_without_exact_library_bytes_is_held(self):
        library.record_obligations(self.store,JOB,[(SLOT,SHA)]);self.handoff(remote_id='file-1')
        self.library_bytes='0'*64  # the mirror reports handed_to_drive but the library slot holds other bytes
        r=self.consume()['jobs'][JOB]
        self.assertEqual((r['status'],r['mirror']['exact_library_proof']),('held',False))
        self.assertEqual(self.obligations(),{(JOB,SLOT,SHA):'held'})

    def test_mirror_success_without_any_library_slot_is_held(self):
        library.record_obligations(self.store,JOB,[(SLOT,SHA)]);self.handoff(remote_id='file-1')
        self.mirror_mock.side_effect=lambda store,job_ids,dry_run=False,exact=None:self.outcome  # writes no library row
        self.assertEqual(self.consume()['jobs'][JOB]['status'],'held')

    def test_dated_slot_replaced_during_the_mirror_is_held(self):
        library.record_obligations(self.store,JOB,[(SLOT,SHA)]);self.handoff(remote_id='file-1')
        def mirror(store,job_ids,dry_run=False,exact=None):
            self.library_copy(exact);self.handoff(sha='f'*64,token='t-race',remote_id='file-9',name='race.png');return self.outcome
        self.mirror_mock.side_effect=mirror
        r=self.consume()['jobs'][JOB]
        self.assertEqual((r['status'],r['mirror']['dated_still_exact']),('held',False))

    def test_dry_run_leaves_the_full_sqlite_projection_identical(self):
        library.record_obligations(self.store,JOB,[(SLOT,SHA)]);self.handoff()  # unbound: a real run would bind
        self.drive_ids['card.png']='file-1'
        library.record_obligations(self.store,'2027-01-12-evening',[(SLOT,'b'*64)])
        with self.store.connect() as c:c.execute("UPDATE celebrity_library_obligations SET status='mirroring' WHERE job='2027-01-12-evening'")
        before=self.projection()
        with patch.object(library.delivery_notifications,'notify_once') as notify:
            r=library.consume_obligations(self.store,self.lock,dry_run=True)
        # A dry run never binds: the unbound ID is reported honestly instead of being written.
        self.assertEqual(r['jobs'],{JOB:{'status':'waiting_for_drive_id','pending_slots':[SLOT]},'2027-01-12-evening':{'status':'would_hold','reason':'interrupted_mirror'}})
        self.assertEqual(self.projection(),before);self.mirror_mock.assert_not_called();notify.assert_not_called()
        self.consume()  # only a real locked run changes state
        self.assertEqual(self.obligations()[('2027-01-12-evening',SLOT,'b'*64)],'held')


if __name__=='__main__':unittest.main()

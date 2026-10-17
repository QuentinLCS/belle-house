import json
import sqlite3
import sys
import tempfile
import unittest
from datetime import datetime,timezone,timedelta
from pathlib import Path
from unittest.mock import patch
from contextlib import ExitStack
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
import desktop_delivery as desktop
import delivery_schedule as schedule
import drive_delivery as dd

class ScheduleTests(unittest.TestCase):
    def setUp(self):
        self.c=sqlite3.connect(':memory:');self.c.row_factory=sqlite3.Row;schedule.init(self.c)
        self.jobs=[{'id':'morning','date':'2026-10-12','source':{'Post Time':'9:00 AM'}}]
        self.policy={'timezone':'Asia/Ho_Chi_Minh','release_window_local':{'start':'09:00','end':'11:00'}}
    def test_full_168_hours_and_persisted_random_time(self):
        a=schedule.release(self.c,self.jobs,self.policy);b=schedule.release(self.c,self.jobs,self.policy)
        self.assertEqual(a,b)
        self.assertTrue(a['at'].startswith('2026-10-04'))
        self.assertLessEqual(datetime.fromisoformat(a['close']),datetime.fromisoformat(a['deadline']))
    def test_unknown_time_uses_midnight_and_schedule_changes_hold(self):
        self.jobs[0]['source']['Post Time']=None
        a=schedule.release(self.c,self.jobs,self.policy)
        self.assertEqual(datetime.fromisoformat(a['deadline']).hour,0)
        self.jobs[0]['source']['Post Time']='7:30 PM'
        self.assertEqual(schedule.release(self.c,self.jobs,self.policy)['status'],'schedule_changed')
    def test_future_and_missed_windows_never_catch_up(self):
        cfg={'delivery_policy':self.policy};q={'jobs':self.jobs};a=schedule.release(self.c,self.jobs,self.policy)
        self.assertEqual(schedule.eligibility(self.c,self.jobs[0],q,cfg,datetime.fromisoformat(a['at'])-timedelta(seconds=1))['status'],'waiting')
        self.assertEqual(schedule.eligibility(self.c,self.jobs[0],q,cfg,datetime.fromisoformat(a['close'])+timedelta(seconds=1))['status'],'missed_window')
    def test_exception_is_explicit_job_scoped_and_expires(self):
        at=datetime(2026,9,28,tzinfo=timezone.utc)
        cfg={'delivery_policy':self.policy,'desktop_delivery':{'immediate_exceptions':[{'id':'grant','jobs':['morning'],'basis':'User requested','scope':'all_revisions','expires_at':(at+timedelta(hours=1)).isoformat()}]}}
        self.assertEqual(schedule.eligibility(self.c,self.jobs[0],{'jobs':self.jobs},cfg,at)['status'],'due')
        self.assertNotEqual(schedule.eligibility(self.c,self.jobs[0],{'jobs':self.jobs},cfg,at+timedelta(hours=2))['status'],'due')
    def test_malformed_or_unscoped_exceptions_never_apply(self):
        at=datetime(2026,9,28,tzinfo=timezone.utc);later=(at+timedelta(hours=1)).isoformat()
        good={'id':'g','jobs':['morning'],'basis':'User requested','scope':'all_revisions','expires_at':later}
        bad=[{**good,'scope':None},{**good,'basis':' '},{**good,'expires_at':'2026-09-28T01:00:00'},
             {**good,'jobs':[]},{**good,'scope':'exact_signatures'},{**good,'scope':[]},{**good,'scope':{}},{**good,'scope':'exact_signatures','signatures':{'other':'x'}}]
        for grant in bad:
            cfg={'delivery_policy':self.policy,'desktop_delivery':{'immediate_exceptions':[grant]}}
            self.assertNotEqual(schedule.eligibility(self.c,self.jobs[0],{'jobs':self.jobs},cfg,at)['status'],'due',grant)
            self.assertEqual(schedule.active_grants(cfg,at)[0]['status'],'ignored_malformed')
    def test_exact_signature_grant_only_covers_the_reviewed_revision(self):
        at=datetime(2026,9,28,tzinfo=timezone.utc)
        grant={'id':'g','jobs':['morning'],'basis':'User requested this correction','scope':'exact_signatures',
               'signatures':{'morning':'sig-1'},'expires_at':(at+timedelta(hours=1)).isoformat()}
        cfg={'delivery_policy':self.policy,'desktop_delivery':{'immediate_exceptions':[grant]}}
        job={**self.jobs[0],'review_signature':'sig-1'}
        self.assertEqual(schedule.eligibility(self.c,job,{'jobs':self.jobs},cfg,at)['status'],'due')
        self.assertNotEqual(schedule.eligibility(self.c,{**job,'review_signature':'sig-2'},{'jobs':self.jobs},cfg,at)['status'],'due')
    def test_replan_requires_changed_schedule_and_never_catches_up(self):
        first=schedule.release(self.c,self.jobs,self.policy)
        with self.assertRaisesRegex(ValueError,'unchanged'):schedule.replan(self.c,self.jobs,self.policy,'reason')
        self.jobs[0]['source']['Post Time']='7:30 PM'
        self.assertEqual(schedule.release(self.c,self.jobs,self.policy)['status'],'schedule_changed')
        with self.assertRaisesRegex(ValueError,'reason'):schedule.replan(self.c,self.jobs,self.policy,' ')
        fresh=schedule.replan(self.c,self.jobs,self.policy,'Post time moved in the source schedule')
        self.assertEqual(fresh['status'],'scheduled')
        self.assertEqual(schedule.release(self.c,self.jobs,self.policy),fresh)
        self.assertEqual(self.c.execute('SELECT old_body FROM delivery_release_replans').fetchone()[0],json.dumps(first))
        # A replanned window that already passed is still missed, never caught up.
        cfg={'delivery_policy':self.policy}
        self.assertEqual(schedule.eligibility(self.c,self.jobs[0],{'jobs':self.jobs},cfg,datetime.fromisoformat(fresh['close'])+timedelta(seconds=1))['status'],'missed_window')

class Store:
    def __init__(self,root):self.root=root;self.db=root/'test.sqlite3'
    def connect(self):
        c=sqlite3.connect(self.db);c.row_factory=sqlite3.Row;return c
    def inputs(self):
        # Uploads on by default; tests of the master switch override this.
        return {'jobs':[]},{'automatic_upload_enabled':True,'desktop_delivery':{'enabled':True}}

class IndependentLibraryTests(unittest.TestCase):
    def test_unavailable_workbook_holds_campaigns_but_runs_checked_library(self):
        from unittest.mock import Mock
        with tempfile.TemporaryDirectory() as directory:
            actual=Store(Path(directory))
            with actual.connect() as c:desktop.init(c)
            store=Mock(wraps=actual,root=Path(directory))
            cfg={'automatic_upload_enabled':True,'desktop_delivery':{'enabled':True}}
            store.inputs.return_value=({'jobs':[]},cfg)
            with patch.object(desktop.shutil,'which',return_value='/bin/ffprobe'), \
                 patch.object(desktop,'config_paths',return_value=(Path(directory),Path(directory)/'source.xlsm')), \
                 patch('read_schedule.read_schedule',side_effect=OSError(11,'Resource deadlock avoided')), \
                 patch.object(desktop,'reconcile_ids') as reconcile, \
                 patch('category_delivery.sync',return_value={'cutouts':{'p':'checked'}}) as library, \
                 patch.object(desktop,'accepted') as accepted:
                result=desktop.tick(store,dry_run=True)
            self.assertEqual(result['jobs']['status'],'held_schedule_unavailable')
            self.assertEqual(result['status'],'partial')
            library.assert_called_once_with(store,cfg,dry_run=True)
            reconcile.assert_called_once_with(store)
            accepted.assert_not_called()

class WriteTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup);self.root=Path(self.tmp.name);self.store=Store(self.root)
        with self.store.connect() as c:desktop.init(c)
        self.source=self.root/'output.png';self.source.write_bytes(b'new image')
        self.dest=self.root/'drive.png';self.dest.write_bytes(b'old image');self.inode=self.dest.stat().st_ino
        self.body={'job':'j','slot':'hero:feed','asset_id':'a','sha256':desktop.sha(self.source),'source':str(self.source),'destination':str(self.dest),'destination_name':'drive.png','signature':'s','context':'c','parent_id':'parent','remote_id':'same-id','previous':{'sha256':desktop.sha(self.dest)},'bytes':9}
    @patch.object(desktop,'drive_id',return_value='same-id')
    def test_revision_preserves_inode_and_does_not_claim_remote_verification(self,_):
        token=desktop.write_file(self.store,self.body)
        self.assertEqual(self.dest.stat().st_ino,self.inode);self.assertEqual(self.dest.read_bytes(),b'new image')
        with self.store.connect() as c:r=c.execute('SELECT * FROM desktop_transfers WHERE id=?',(token,)).fetchone()
        self.assertEqual(r['status'],'handed_to_drive');self.assertEqual(json.loads(r['body'])['remote_id'],'same-id')
        self.assertEqual((self.root/'data/state/desktop-staging'/token/'previous-content').read_bytes(),b'old image')
    @patch.object(desktop,'drive_id',return_value='wrong-id')
    def test_wrong_remote_identity_cannot_overwrite(self,_):
        with self.assertRaises(ValueError):desktop.write_file(self.store,self.body)
        self.assertEqual(self.dest.read_bytes(),b'old image')
        with self.store.connect() as c:self.assertEqual(c.execute('SELECT status FROM desktop_transfers').fetchone()[0],'needs_attention')
    @patch.object(desktop,'drive_id',return_value='same-id')
    def test_second_write_is_never_repeated(self,_):
        desktop.write_file(self.store,self.body)
        self.body['previous']['sha256']=desktop.sha(self.dest)
        with self.assertRaisesRegex(ValueError,'already exists'):desktop.write_file(self.store,self.body)
    def test_changed_source_and_destination_hold(self):
        self.source.write_bytes(b'changed')
        with self.assertRaisesRegex(ValueError,'Source changed'):desktop.write_file(self.store,self.body)
        self.source.write_bytes(b'new image');self.dest.write_bytes(b'other edit')
        with self.assertRaisesRegex(ValueError,'Destination changed'):desktop.write_file(self.store,self.body)
    @patch.object(desktop,'drive_id',return_value='same-id')
    def test_new_file_never_overwrites_unrecorded_existing_file(self,_):
        self.body.update(previous=None,remote_id=None)
        with self.assertRaises(FileExistsError):desktop.write_file(self.store,self.body)
        self.assertEqual(self.dest.read_bytes(),b'old image')

    def _torn_copy(self):
        real=desktop.shutil.copyfileobj;calls=[]
        def copy(src,out,*a):
            calls.append(1)
            if len(calls)==1:out.write(b'ne');out.flush();raise OSError('disk vanished mid-write')
            return real(src,out,*a)
        return copy
    @patch.object(desktop,'drive_id',return_value='same-id')
    def test_failed_in_place_write_restores_previous_bytes_into_same_file(self,_):
        with patch.object(desktop.shutil,'copyfileobj',side_effect=self._torn_copy()):
            with self.assertRaisesRegex(OSError,'mid-write'):desktop.write_file(self.store,self.body)
        self.assertEqual(self.dest.read_bytes(),b'old image');self.assertEqual(self.dest.stat().st_ino,self.inode)
        with self.store.connect() as c:r=c.execute('SELECT status,body FROM desktop_transfers').fetchone()
        self.assertEqual(r['status'],'needs_attention')
        self.assertEqual(json.loads(r['body'])['recovery']['outcome'],'restored_previous')
    def _interrupted(self,dest_bytes):
        """Simulate a process killed mid-write: reserved row, backup present, no except handler ran."""
        token='crashed';staging=self.root/'data/state/desktop-staging'/token;staging.mkdir(parents=True)
        (staging/'previous-content').write_bytes(b'old image');(staging/'content').write_bytes(b'new image')
        self.dest.write_bytes(dest_bytes)
        body={**self.body,'phase':'writing','dest_inode':self.inode}
        with self.store.connect() as c:
            c.execute('INSERT INTO desktop_transfers VALUES(?,?,?,?,?,?,?,?)',(token,'j','hero:feed',body['sha256'],'s','reserved',json.dumps(body),'t'))
        return token
    @patch.object(desktop,'drive_id',return_value='same-id')
    def test_crash_mid_write_is_restored_on_next_run(self,_):
        token=self._interrupted(b'ned image')  # 'ne' of the new bytes written over 'old image'
        self.assertEqual(desktop.recover_interrupted(self.store)[token]['outcome'],'restored_previous')
        self.assertEqual(self.dest.read_bytes(),b'old image');self.assertEqual(self.dest.stat().st_ino,self.inode)
        self.assertEqual(desktop.recover_interrupted(self.store),{})  # needs_attention now; never re-run
    @patch.object(desktop,'drive_id',return_value='other-id')
    def test_recovery_never_overwrites_a_file_with_different_identity(self,_):
        token=self._interrupted(b'ned image')
        self.assertEqual(desktop.recover_interrupted(self.store)[token]['outcome'],'torn_file_identity_or_backup_mismatch_not_restored')
        self.assertEqual(self.dest.read_bytes(),b'ned image')
    @patch.object(desktop,'drive_id',return_value='same-id')
    def test_recovery_never_overwrites_a_manual_edit_made_after_the_crash(self,_):
        token=self._interrupted(b'someone fixed this by hand')
        self.assertEqual(desktop.recover_interrupted(self.store)[token]['outcome'],'unexplained_destination_bytes_left_for_review')
        self.assertEqual(self.dest.read_bytes(),b'someone fixed this by hand')
    @patch.object(desktop,'drive_id',return_value='same-id')
    def test_recovery_does_not_write_while_uploads_are_switched_off(self,_):
        token=self._interrupted(b'ned image')
        self.store.inputs=lambda:({'jobs':[]},{'automatic_upload_enabled':False,'desktop_delivery':{'enabled':True}})
        self.assertEqual(desktop.recover_interrupted(self.store)[token]['outcome'],'upload_switch_off_not_restored')
        self.assertEqual(self.dest.read_bytes(),b'ned image')
    @patch.object(desktop,'drive_id',return_value='same-id')
    def test_recovery_never_overwrites_an_edit_made_while_it_is_checking(self,_):
        token=self._interrupted(b'ned image')
        real=self.store.inputs
        def edit_then_inputs():
            self.dest.write_bytes(b'someone fixed this by hand')  # same inode, same Drive ID
            return real()
        self.store.inputs=edit_then_inputs
        self.assertEqual(desktop.recover_interrupted(self.store)[token]['outcome'],'unexplained_destination_bytes_left_for_review')
        self.assertEqual(self.dest.read_bytes(),b'someone fixed this by hand')
    @patch.object(desktop,'drive_id',return_value='same-id')
    def test_recovery_never_overwrites_an_edit_made_during_the_final_switch_check(self,_):
        token=self._interrupted(b'ned image');calls=[];real=self.store.inputs
        def inputs():
            calls.append(1)
            if len(calls)==2:self.dest.write_bytes(b'manual edit, same inode')  # during the last switch read
            return real()
        self.store.inputs=inputs
        outcome=desktop.recover_interrupted(self.store)[token]['outcome']
        self.assertNotEqual(outcome,'restored_previous')
        self.assertEqual(self.dest.read_bytes(),b'manual edit, same inode')
    @patch.object(desktop,'drive_id',return_value='same-id')
    def test_recovery_rechecks_upload_switch_right_before_restoring(self,_):
        token=self._interrupted(b'ned image');calls=[]
        def inputs():
            calls.append(1)  # on at the first check, off by the moment of writing
            return {'jobs':[]},{'automatic_upload_enabled':len(calls)==1,'desktop_delivery':{'enabled':True}}
        self.store.inputs=inputs
        self.assertEqual(desktop.recover_interrupted(self.store)[token]['outcome'],'upload_switch_off_not_restored')
        self.assertEqual(self.dest.read_bytes(),b'ned image')
    def test_switch_turned_off_during_staging_changes_nothing(self):
        calls=[]
        def inputs():
            calls.append(1)  # on for the entry check, off by the time the destination would change
            return {'jobs':[]},{'automatic_upload_enabled':len(calls)==1,'desktop_delivery':{'enabled':True}}
        self.store.inputs=inputs
        with patch.object(desktop,'drive_id',return_value='same-id'):
            with self.assertRaisesRegex(ValueError,'turned off'):desktop.write_file(self.store,self.body)
        self.assertEqual(self.dest.read_bytes(),b'old image')
    def test_path_swapped_after_open_is_never_overwritten(self):
        replacement=b'replacement placed by someone else'
        def swap(path):
            if Path(path)==self.dest and not self.swapped:
                self.swapped=True;self.dest.unlink();self.dest.write_bytes(replacement)
            return 'same-id'
        self.swapped=False
        with patch.object(desktop,'drive_id',side_effect=swap):
            with self.assertRaises(ValueError):desktop.write_file(self.store,self.body)
        self.assertEqual(self.dest.read_bytes(),replacement)
    @patch.object(desktop,'drive_id',return_value='same-id')
    def test_completed_but_unrecorded_write_is_left_alone(self,_):
        token=self._interrupted(b'new image')
        self.assertEqual(desktop.recover_interrupted(self.store)[token]['outcome'],'write_completed_receipt_missing')
        self.assertEqual(self.dest.read_bytes(),b'new image')
    @patch.object(desktop,'drive_id',return_value='same-id')
    def test_tick_blocks_after_recovering_an_interrupted_transfer(self,_):
        self._interrupted(b'new')
        class S(Store):
            def inputs(s):return {'jobs':[]},{'automatic_upload_enabled':True,'desktop_delivery':{'enabled':True}}
        with patch.object(desktop.shutil,'which',return_value='/usr/bin/ffprobe'), \
             patch.object(desktop.subprocess,'run',return_value=type('R',(),{'returncode':0})()):
            result=desktop.tick(S(self.root))
        self.assertEqual(result['status'],'blocked');self.assertIn('recovered',result)
    @patch.object(desktop,'drive_id',return_value='same-id')
    def test_staging_keeps_backup_for_retention_window_and_never_touches_unresolved(self,_):
        token=desktop.write_file(self.store,self.body)
        folder=self.root/'data/state/desktop-staging'/token
        self.assertFalse((folder/'content').exists());self.assertTrue((folder/'previous-content').exists())
        unresolved=self._interrupted(b'new')
        self.assertEqual(desktop.prune_staging(self.store,14)['removed_dirs'],0)
        later=datetime.now(timezone.utc)+timedelta(days=15)
        self.assertEqual(desktop.prune_staging(self.store,14,now=later)['removed_dirs'],1)
        self.assertFalse(folder.exists());self.assertTrue((self.root/'data/state/desktop-staging'/unresolved).exists())
    def test_log_signature_ignores_timestamps_and_rotation_keeps_one_backup(self):
        a={'status':'running','checked_at':'1','jobs':{'x':{'inventory':{'checked_at':'1','n':2}}}}
        b={'status':'running','checked_at':'2','jobs':{'x':{'inventory':{'checked_at':'2','n':2}}}}
        self.assertEqual(desktop.log_signature(a),desktop.log_signature(b))
        self.assertNotEqual(desktop.log_signature(a),desktop.log_signature({**a,'status':'blocked'}))
        log=self.root/'worker.log';log.write_bytes(b'x'*20)
        desktop.rotate_log(log,max_bytes=10);self.assertFalse(log.exists());self.assertTrue((self.root/'worker.log.1').exists())

    @patch.object(desktop,'drive_id',return_value='same-id')
    def test_readable_rename_preserves_inode_and_identity(self,_):
        new=self.root/'03-scent-photo-square.png'
        self.body.update(rename_from=str(self.dest),destination=str(new),destination_name=new.name)
        token=desktop.write_file(self.store,self.body)
        self.assertFalse(self.dest.exists())
        self.assertEqual(new.stat().st_ino,self.inode)
        self.assertEqual(new.read_bytes(),b'new image')
        with self.store.connect() as c:
            b=json.loads(c.execute('SELECT body FROM desktop_transfers WHERE id=?',(token,)).fetchone()[0])
        self.assertEqual(b['remote_id'],'same-id')
        self.assertIn('renamed_at',b)

    @patch.object(desktop,'drive_id',return_value='same-id')
    def test_readable_rename_stops_on_name_collision(self,_):
        new=self.root/'03-scent-photo-square.png';new.write_bytes(b'other person file')
        self.body.update(rename_from=str(self.dest),destination=str(new),destination_name=new.name)
        with self.assertRaisesRegex(ValueError,'Rename precondition'):desktop.write_file(self.store,self.body)
        self.assertEqual(new.read_bytes(),b'other person file')
        self.assertEqual(self.dest.read_bytes(),b'old image')


class SourceTests(unittest.TestCase):
    def test_reconciliation_is_exact_revision_and_export_specific(self):
        with tempfile.TemporaryDirectory() as tmp:
            store=Store(Path(tmp));folder=store.root/'data/state';folder.mkdir(parents=True)
            job={'id':'a','brief_revision':'old','review_signature':'s'};live={'brief_revision':'new'}
            self.assertFalse(desktop.source_matches(store,job,live))
            (folder/'delivery-source-reconciliations.json').write_text(json.dumps([{'job':'a','old_revision':'old','live_revision':'new','signature':'s','basis':'unused prices removed'}]))
            self.assertTrue(desktop.source_matches(store,job,live))
            self.assertFalse(desktop.source_matches(store,job,{'brief_revision':'changed-again'}))
            job['review_signature']='new-image';self.assertFalse(desktop.source_matches(store,job,live))

class CloudTests(WriteTests):
    @patch.object(desktop,'drive_id',return_value='same-id')
    def test_remote_metadata_check_is_separate_and_rejects_wrong_parent(self,_):
        token=desktop.write_file(self.store,self.body)
        m={'id':'same-id','name':'drive.png','parents':['wrong'],'size':9}
        with self.assertRaises(ValueError):desktop.verify_cloud(self.store,token,m)
        m['parents']=['parent'];desktop.verify_cloud(self.store,token,m)
        with self.store.connect() as c:self.assertEqual(c.execute('SELECT status FROM desktop_transfers').fetchone()[0],'cloud_verified')

class WorkerEnvironmentTests(unittest.TestCase):
    def test_delivered_day_does_not_starve_next_day_but_only_one_changed_day_runs(self):
        with tempfile.TemporaryDirectory() as tmp:
            store=Store(Path(tmp));state=store.root/'data/state';state.mkdir(parents=True)
            (state/'folder-routes.json').write_text('{"routes": {}}')
            jobs=[{'id':str(i),'date':f'2026-09-{28+i:02d}','brief_revision':'r'} for i in range(3)]
            cfg={'automatic_upload_enabled':True,'desktop_delivery':{'enabled':True}}
            store.inputs=lambda:({'jobs':[]},cfg)
            store.state=lambda:{'jobs':jobs}
            planned=[]
            def plan(_store,job,asset,dest):
                planned.append(job['id'])
                return None if job['id']=='0' else {'job':job['id']}
            with ExitStack() as stack:
                for target,value in [
                    ('desktop_delivery.shutil.which','ffprobe'),
                    ('desktop_delivery.config_paths',(store.root,store.root/'schedule.xlsm')),
                    ('read_schedule.read_schedule',{'jobs':jobs}),
                    ('desktop_delivery.reconcile_ids',None),
                    ('desktop_delivery.accepted',True),
                    ('desktop_delivery.delivery_schedule.eligibility',{'status':'due'}),
                    ('desktop_delivery.destination',store.root),
                    ('desktop_delivery.dd.delivery_files',[{'id':'photo'}]),
                    ('celebrity_library.sync_library',{}),
                    ('category_delivery.sync',{}),
                ]:stack.enter_context(patch(target,return_value=value))
                stack.enter_context(patch.object(desktop,'plan_file',side_effect=plan))
                result=desktop.tick(store,dry_run=True)
            self.assertEqual(planned,['0','1'])
            self.assertEqual(result['jobs']['0']['changed_files'],0)
            self.assertEqual(result['jobs']['1']['changed_files'],1)
            self.assertNotIn('2',result['jobs'])

    def test_invalid_destination_does_not_starve_valid_next_day(self):
        with tempfile.TemporaryDirectory() as tmp:
            store=Store(Path(tmp));state=store.root/'data/state';state.mkdir(parents=True)
            (state/'folder-routes.json').write_text('{"routes": {}}')
            jobs=[{'id':str(i),'date':f'2026-09-{28+i:02d}','brief_revision':'r'} for i in range(3)]
            cfg={'automatic_upload_enabled':True,'desktop_delivery':{'enabled':True}}
            store.inputs=lambda:({'jobs':[]},cfg)
            store.state=lambda:{'jobs':jobs}
            planned=[]
            def plan(_store,job,asset,dest):
                planned.append(job['id'])
                return None if job['id']=='0' else {'job':job['id']}
            with ExitStack() as stack:
                for target,value in [
                    ('desktop_delivery.shutil.which','ffprobe'),
                    ('desktop_delivery.config_paths',(store.root,store.root/'schedule.xlsm')),
                    ('read_schedule.read_schedule',{'jobs':jobs}),
                    ('desktop_delivery.reconcile_ids',None),
                    ('desktop_delivery.accepted',True),
                    ('desktop_delivery.delivery_schedule.eligibility',{'status':'due'}),
                    ('desktop_delivery.destination',store.root),
                    ('desktop_delivery.dd.delivery_files',[{'id':'photo'}]),
                    ('celebrity_library.sync_library',{}),
                    ('category_delivery.sync',{}),
                ]:stack.enter_context(patch(target,return_value=value))
                stack.enter_context(patch.object(desktop,'destination',side_effect=[ValueError('Missing first destination'),store.root]))
                stack.enter_context(patch.object(desktop,'plan_file',side_effect=plan))
                result=desktop.tick(store,dry_run=True)
            self.assertEqual(planned,['1'])
            self.assertEqual(result['jobs']['0']['status'],'held_preflight')
            self.assertIn('Missing first destination',result['jobs']['0']['reason'])
            self.assertEqual(result['jobs']['1']['changed_files'],1)
            self.assertNotIn('2',result['jobs'])

    @patch.object(desktop.shutil,'which',return_value=None)
    def test_missing_video_probe_reports_block_instead_of_silently_skipping_video_sets(self,_):
        class FakeStore:
            def inputs(self):return {'jobs':[]},{'automatic_upload_enabled':True,'desktop_delivery':{'enabled':True}}
        result=desktop.tick(FakeStore())
        self.assertEqual(result['status'],'blocked')
        self.assertIn('ffprobe',result['reason'])

    def test_global_upload_master_switch_stops_worker(self):
        for cfg in ({'automatic_upload_enabled':False,'desktop_delivery':{'enabled':True}},
                    {'desktop_delivery':{'enabled':True}},
                    {'automatic_upload_enabled':True,'desktop_delivery':{'enabled':False}}):
            class FakeStore:
                def inputs(self,cfg=cfg):return {'jobs':[]},cfg
            self.assertEqual(desktop.tick(FakeStore())['status'],'disabled')


class InstallTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup);self.root=Path(self.tmp.name)
        (self.root/'data/state').mkdir(parents=True);self.store=Store(self.root)
        self.home=self.root/'home';(self.home/'Library/LaunchAgents').mkdir(parents=True)
        self.plist=self.home/'Library/LaunchAgents'/f'{desktop.LABEL}.plist';self.plist.write_bytes(b'previous-agent')
        self.calls=[];self.stuck=False;real=desktop.subprocess.run
        def run(cmd,*a,**k):
            if cmd[0]=='launchctl':
                # 'print' fails once the job is unloaded, as on a real system.
                self.calls.append(cmd);return type('R',(),{'returncode':(0 if self.stuck else 1) if cmd[1]=='print' else int(self.stuck),'stderr':'','stdout':''})()
            return real(cmd,*a,**k)
        for p in (patch.object(desktop.Path,'home',return_value=self.home),patch.object(desktop.subprocess,'run',side_effect=run),
                  patch.object(desktop.shutil,'which',return_value='/usr/bin/true')):
            p.start();self.addCleanup(p.stop)
    def test_failed_drive_probe_leaves_the_live_worker_untouched(self):
        with self.assertRaisesRegex(ValueError,'left untouched'):
            desktop.install(self.store,sys.executable,probe=lambda *a:{'ok':False,'error':'Google Drive file identity unavailable'})
        self.assertEqual(self.plist.read_bytes(),b'previous-agent');self.assertEqual(self.calls,[])
    def test_verified_runtime_is_recorded_and_leftover_polling_removed(self):
        def probe(*a):return {'ok':True}
        result=desktop.install(self.store,sys.executable,probe=probe)
        self.assertEqual(result['drive_access'],'verified_under_launchd')
        self.assertEqual((result['polling_agent'],[c[1] for c in self.calls]),('unloaded_and_removed',['bootout','print']))
        self.assertFalse(self.plist.exists())  # a leftover polling agent goes; none is ever bootstrapped
        self.assertEqual(json.loads((self.root/'data/state/delivery-runtime.json').read_text())['python'],sys.executable)
    def test_install_never_creates_a_polling_agent(self):
        self.plist.unlink();result=desktop.install(self.store,sys.executable,probe=lambda *a:{'ok':True})
        self.assertEqual((result['polling_agent'],[c[1] for c in self.calls],list(self.plist.parent.iterdir())),('unloaded_without_plist',['bootout','print'],[]))
    def test_agent_still_loaded_after_bootout_is_never_labelled_absent(self):
        self.stuck=True
        with patch('time.sleep'),self.assertRaisesRegex(ValueError,'still loaded'):
            desktop.install(self.store,sys.executable,probe=lambda *a:{'ok':True})
        self.assertEqual(self.plist.read_bytes(),b'previous-agent');self.assertFalse((self.root/'data/state/delivery-runtime.json').exists())
    def test_probe_runner_creates_launchagents_dir_and_always_cleans_up(self):
        import shutil as sh;sh.rmtree(self.home/'Library/LaunchAgents')
        r=desktop.run_access_probe(self.store,Path(sys.executable),'/usr/bin',timeout=0)
        self.assertFalse(r['ok'])  # no launchd here: times out honestly
        probe=self.home/'Library/LaunchAgents'/f'{desktop.PROBE_LABEL}.plist'
        self.assertFalse(probe.exists());self.assertIn('bootstrap',[c[1] for c in self.calls])
    def test_transient_bootstrap_failure_is_retried_after_unload_completes(self):
        results=iter([1,0])  # 'launchctl print' still sees the old job once, then it is gone
        boots=iter([5,0])    # first bootstrap hits the race, the retry succeeds
        def run(cmd,*a,**k):
            self.calls.append(cmd)
            code={'print':lambda:next(results,1),'bootstrap':lambda:next(boots,0)}.get(cmd[1],lambda:0)()
            return type('R',(),{'returncode':code,'stderr':'Bootstrap failed: 5','stdout':''})()
        with patch.object(desktop.subprocess,'run',side_effect=run),patch('time.sleep'):
            self.assertEqual(desktop.launchd_reload('gui/1','label',self.plist).returncode,0)
        self.assertEqual([c[1] for c in self.calls].count('bootstrap'),2)
    def test_probe_reports_failure_honestly(self):
        self.store.inputs=lambda:({'jobs':[]},{'desktop_delivery':{'account_root':'/nowhere','delivery_root':'/nowhere/x','source_workbook':'/nowhere/y'}})
        r=desktop.probe_access(self.store,'n1')
        self.assertFalse(r['ok']);self.assertEqual(json.loads((self.root/'data/state/runtime-access-probe.json').read_text())['nonce'],'n1')

if __name__=='__main__':unittest.main()

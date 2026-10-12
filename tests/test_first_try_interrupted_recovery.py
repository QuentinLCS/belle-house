import json
import sqlite3
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import ANY, patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
import desktop_delivery as desktop
import first_try_delivery as first_try
import output_archive

BLOCKED='Interrupted transfer recovered; reconcile before further delivery'


class Store:
    """Throwaway root only; never the live Store defaults."""
    def __init__(self,root,jobs=()):self.root=root;self.db=root/'test.sqlite3';self.jobs=list(jobs);self.uploads=True
    def connect(self):
        c=sqlite3.connect(self.db);c.row_factory=sqlite3.Row;return c
    def inputs(self):
        return {'jobs':self.jobs},{'automatic_upload_enabled':self.uploads,
            'desktop_delivery':{'enabled':True,'output_archive':{'mode':'final_outputs_only'}}}


class InterruptedFixture(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory();self.addCleanup(tmp.cleanup);self.root=Path(tmp.name)
        self.store=Store(self.root,[{'id':'j'}])
        with self.store.connect() as c:desktop.init(c)
        self.source=self.root/'output.png';self.source.write_bytes(b'new image')
        self.dest=self.root/'drive.png';self.dest.write_bytes(b'old image');self.inode=self.dest.stat().st_ino
        drive=patch.object(desktop,'drive_id',return_value='same-id');drive.start();self.addCleanup(drive.stop)
    def interrupted(self,dest_bytes=b'ned image'):
        """A run killed mid in-place write: reserved row, verified backup, torn destination ('ne' over 'old image')."""
        token='crashed';staging=self.root/'data/state/desktop-staging'/token;staging.mkdir(parents=True)
        (staging/'previous-content').write_bytes(b'old image');(staging/'content').write_bytes(b'new image')
        body={'job':'j','slot':'hero:feed','asset_id':'a','sha256':desktop.sha(self.source),'source':str(self.source),
            'destination':str(self.dest),'destination_name':'drive.png','signature':'s','context':'c','parent_id':'parent',
            'remote_id':'same-id','previous':{'sha256':desktop.sha(self.dest)},'bytes':9,'phase':'writing','dest_inode':self.inode}
        self.dest.write_bytes(dest_bytes)
        with self.store.connect() as c:
            c.execute('INSERT INTO desktop_transfers VALUES(?,?,?,?,?,?,?,?)',(token,'j','hero:feed',body['sha256'],'s','reserved',json.dumps(body),'t'))
        return token
    def row(self,token):
        with self.store.connect() as c:r=c.execute('SELECT status,body FROM desktop_transfers WHERE id=?',(token,)).fetchone()
        return r['status'],json.loads(r['body'])
    def assert_untouched(self,token):
        status,body=self.row(token)
        self.assertEqual(status,'reserved');self.assertNotIn('recovery',body);self.assertEqual(self.dest.read_bytes(),b'ned image')


class FinalOutputsOnlyTickTests(InterruptedFixture):
    def enroll(self):
        from first_try_cleanup import ENROLLMENT,REVISION
        path=self.root/ENROLLMENT;path.parent.mkdir(parents=True,exist_ok=True)
        path.write_text(json.dumps({'revision':REVISION,'jobs':{'j':{'root_registered':True,'no_active_production':True,'quality_pass_claimed':False}}}))
    def tick(self,dry_run=False):
        with patch.object(output_archive,'archived_view',return_value=None) as view, \
             patch.object(output_archive,'run',return_value={'status':'dry_run','jobs':[]}) as cleanup, \
             patch.object(desktop,'recover_interrupted',wraps=desktop.recover_interrupted) as recover:
            return desktop.tick(self.store,dry_run=dry_run),view,cleanup,recover
    def test_recovers_torn_write_and_blocks_before_completion_cleanup(self):
        token=self.interrupted();self.enroll()
        result,view,cleanup,recover=self.tick()
        self.assertEqual(result,{'status':'blocked','reason':BLOCKED,'recovered':{token:ANY}})
        self.assertEqual(result['recovered'][token]['outcome'],'restored_previous')
        self.assertEqual(self.dest.read_bytes(),b'old image');self.assertEqual(self.dest.stat().st_ino,self.inode)
        self.assertEqual(self.row(token)[0],'needs_attention')
        recover.assert_called_once_with(self.store);view.assert_not_called();cleanup.assert_not_called()
    def test_declined_restoration_with_uploads_off_is_reported_and_still_blocks(self):
        token=self.interrupted();self.enroll();self.store.uploads=False
        result,view,cleanup,_=self.tick()
        self.assertEqual(result['status'],'blocked');self.assertEqual(result['reason'],BLOCKED)
        self.assertEqual(result['recovered'][token]['outcome'],'upload_switch_off_not_restored')
        self.assertEqual(self.dest.read_bytes(),b'ned image');self.assertEqual(self.row(token)[0],'needs_attention')
        cleanup.assert_not_called()
    def test_check_dry_run_neither_recovers_nor_writes(self):
        token=self.interrupted();self.enroll()
        result,_,cleanup,recover=self.tick(dry_run=True)
        recover.assert_not_called();self.assert_untouched(token)
        self.assertEqual(result['status'],'first_try_completion_checkpoint')
        cleanup.assert_called_once_with(self.store,[{'id':'j'}],ANY,dry_run=True)
    def test_no_interrupted_transfer_continues_to_checkpoint(self):
        result,_,cleanup,recover=self.tick()
        recover.assert_called_once_with(self.store)
        self.assertEqual(result['status'],'first_try_completion_enrollment_required');cleanup.assert_not_called()
    def test_recovered_row_is_not_recovered_again_on_the_next_run(self):
        token=self.interrupted();self.tick()
        self.dest.write_bytes(b'reviewer edit')
        result,_,_,_=self.tick()
        self.assertEqual(result['status'],'first_try_completion_enrollment_required');self.assertEqual(self.dest.read_bytes(),b'reviewer edit')
        self.assertEqual(self.row(token)[0],'needs_attention')


class PublishRecoveryTests(InterruptedFixture):
    def setUp(self):
        super().setUp()
        path=self.root/'data/state/desktop-delivery.lock';path.parent.mkdir(parents=True,exist_ok=True);path.touch()
        self.lock=open(path,'a+');self.addCleanup(self.lock.close)
        self.manifest=self.root/'data/state/missing-first-try-manifest.json'  # retained source already gone
    def publish(self):
        with patch.object(first_try,'validate_manifest',wraps=first_try.validate_manifest) as validate, \
             patch.object(first_try.subprocess,'run') as drive, \
             patch.object(desktop,'write_file') as write, \
             patch.object(desktop,'recover_interrupted',wraps=desktop.recover_interrupted) as recover:
            return first_try.publish(self.store,self.manifest,desktop_lock=self.lock),validate,drive,write,recover
    def test_wrong_lock_is_rejected_before_any_recovery(self):
        token=self.interrupted()
        other=open(self.root/'other.lock','a+');self.addCleanup(other.close)
        with patch.object(desktop,'recover_interrupted',wraps=desktop.recover_interrupted) as recover:
            with self.assertRaisesRegex(ValueError,'Wrong desktop lock handle'):first_try.publish(self.store,self.manifest,desktop_lock=other)
        recover.assert_not_called();self.assert_untouched(token)
    def test_recovers_before_manifest_validation_and_publishes_nothing(self):
        token=self.interrupted()
        result,validate,drive,write,recover=self.publish()
        self.assertEqual(result,{'status':'blocked','reason':BLOCKED,'recovered':{token:ANY}})
        self.assertEqual(result['recovered'][token]['outcome'],'restored_previous')
        self.assertEqual(self.dest.read_bytes(),b'old image');self.assertEqual(self.row(token)[0],'needs_attention')
        recover.assert_called_once_with(self.store);validate.assert_not_called();drive.assert_not_called();write.assert_not_called()
    def test_declined_restoration_with_uploads_off_is_reported(self):
        token=self.interrupted();self.store.uploads=False
        result,validate,_,write,_=self.publish()
        self.assertEqual(result['reason'],BLOCKED);self.assertEqual(result['recovered'][token]['outcome'],'upload_switch_off_not_restored')
        self.assertEqual(self.dest.read_bytes(),b'ned image');validate.assert_not_called();write.assert_not_called()
    def test_lock_then_recovery_then_validation_without_interruption(self):
        calls=[];real_lock=first_try.require_lock;real_recover=desktop.recover_interrupted
        def lock(*a):calls.append('lock');return real_lock(*a)
        def recover(store):calls.append('recover');return real_recover(store)
        def validate(*a):calls.append('validate');return {'manifest':{'path':'m','sha256':'x'},'authorization':{},'members':[]}
        with patch.object(first_try,'require_lock',side_effect=lock), patch.object(desktop,'recover_interrupted',side_effect=recover), \
             patch.object(first_try,'validate_manifest',side_effect=validate), \
             patch.object(first_try.subprocess,'run',return_value=type('R',(),{'returncode':0})()):
            result=first_try.publish(self.store,self.manifest,desktop_lock=self.lock)
        self.assertEqual(calls,['lock','recover','validate']);self.assertEqual(result['status'],'handed_to_drive');self.assertEqual(result['changed_files'],0)
    def test_missing_manifest_without_interruption_still_fails_validation(self):
        with self.assertRaises(FileNotFoundError):first_try.publish(self.store,self.manifest,desktop_lock=self.lock)
    def test_check_validation_path_never_recovers(self):
        token=self.interrupted()
        with patch.object(desktop,'recover_interrupted') as recover:
            with self.assertRaises(FileNotFoundError):first_try.validate_manifest(self.store,self.manifest)
        recover.assert_not_called();self.assert_untouched(token)


if __name__=='__main__':unittest.main()

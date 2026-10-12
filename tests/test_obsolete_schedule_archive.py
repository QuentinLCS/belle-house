import json
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
import obsolete_schedule_archive as archive
import desktop_delivery as desktop

class ArchiveTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup);self.root=Path(self.tmp.name)
        self.base=self.root/'mount';self.base.mkdir();self.source=self.base/'source.xlsm';self.source.write_bytes(b'workbook')
        (self.root/'data/state').mkdir(parents=True);(self.root/'data/queue.json').write_text('{"jobs":[]}');(self.root/'data/state/folder-routes.json').write_text('{"routes":{}}')
        self.before=self.base/'Facebook Posts/month/week/day/old';self.before.mkdir(parents=True);(self.before/'photo.png').write_bytes(b'photo')
        self.ids={self.before:'old',self.before.parent:'day',self.before.parent.parent:'week',self.before.parent.parent.parent:'month',self.base/'Facebook Posts':'posts',self.before/'photo.png':'photo'}
        rel=str(self.before.relative_to(self.base));self.after=self.base/'Superseded Schedule/2026-10-04'/rel
        self.e={'id':'old','name':'old','parent_id':'day','source_relative_path':rel,'archive_relative_path':str(self.after.relative_to(self.base)),'source_chain':[{'name':n,'id':v} for n,v in [('Facebook Posts','posts'),('month','month'),('week','week'),('day','day'),('old','old')]],'files':[{'relative_path':'photo.png','id':'photo','sha256':desktop.sha(self.before/'photo.png'),'bytes':5}]}
        self.m={'revision':archive.REVISION,'source_file_id':'source','source_sha256':desktop.sha(self.source),'account_root':'account','delivery_root':str(self.base),'queue_sha256':desktop.sha(self.root/'data/queue.json'),'routes_sha256':desktop.sha(self.root/'data/state/folder-routes.json'),'entries':[self.e]}
        self.cfg={'source_file_id':'source','automatic_upload_enabled':True,'desktop_delivery':{'enabled':True,'account_root':'account','delivery_root':str(self.base),'obsolete_schedule_archive':{'enabled':True,'id':'grant','basis':'Actual user instruction','expires_at':'2099-01-01T00:00:00+00:00','manifest':{'path':'unused','sha256':'a'*64}}}}
        (self.root/'config').mkdir();(self.root/'config/workflow.json').write_text(json.dumps(self.cfg))
        import sqlite3
        from contextlib import closing
        with closing(sqlite3.connect(self.root/'data/state/dashboard.sqlite3')) as c:
            c.execute('CREATE TABLE desktop_transfers(id TEXT,status TEXT,sha256 TEXT,body TEXT)')
            c.execute('INSERT INTO desktop_transfers VALUES(?,?,?,?)',('receipt','handed_to_drive',self.e['files'][0]['sha256'],json.dumps({'destination':str(self.before/'photo.png'),'parent_id':'old','remote_id':'photo','sha256':self.e['files'][0]['sha256']})))
            c.commit()
        self.e['files'][0]['transfer_receipt_ids']=['receipt']
        self.store=SimpleNamespace(root=self.root)
        def ident(p):
            p=Path(p)
            if p==self.after:return 'old'
            if p==self.after/'photo.png':return 'photo'
            return self.ids.get(p,'unknown')
        for target,value in [('desktop_delivery.config_paths',lambda cfg:(self.base,self.source)),('desktop_delivery.drive_id',ident),('historical_logo_corrections.read',lambda root,desc:self.m),('read_schedule.read_schedule',lambda source,cfg:{'jobs':[]}),('read_schedule.expand_multi_perfume_jobs',lambda q,c:q),('migrate_folder_order.exclusive_rename',lambda a,b:a.rename(b))]:
            pp=patch(target,value);pp.start();self.addCleanup(pp.stop)
    def run_archive(self,dry=False):return archive.run(self.store,self.cfg,dry_run=dry)
    def test_dry_run_preserves_source(self):
        self.assertEqual(self.run_archive(True)['status'],'dry_run');self.assertTrue(self.before.exists());self.assertFalse(self.after.exists())
    def test_move_and_recover_preserve_bytes_and_deny_old_path(self):
        self.assertEqual(self.run_archive()['status'],'completed');self.assertFalse(self.before.exists());self.assertEqual((self.after/'photo.png').read_bytes(),b'photo')
        self.assertEqual(self.run_archive()['status'],'completed')
        with self.assertRaises(ValueError):archive.deny_archived_target(self.root,self.before/'photo.png')
    def test_disabled_fresh_config_prevents_move(self):
        fresh=json.loads((self.root/'config/workflow.json').read_text());fresh['automatic_upload_enabled']=False
        (self.root/'config/workflow.json').write_text(json.dumps(fresh))
        with self.assertRaisesRegex(ValueError,'authorization'):self.run_archive()
        self.assertTrue(self.before.exists())
    def test_forged_receipt_rejected(self):
        self.e['files'][0]['transfer_receipt_ids']=['missing']
        with self.assertRaisesRegex(ValueError,'receipt'):self.run_archive()
    def test_ancestor_scope_rejected(self):
        self.e['source_relative_path']='Facebook Posts/month/week/day'
        with self.assertRaisesRegex(ValueError,'hierarchy'):self.run_archive()
    def test_tampered_recovery_journal_rejected(self):
        self.run_archive();journal=next((self.root/'data/state/obsolete-schedule-archives').glob('*.json'))
        r=json.loads(journal.read_text());r['entries']['old']['before']='wrong';journal.write_text(json.dumps(r))
        with self.assertRaisesRegex(ValueError,'journal'):self.run_archive()
    def test_final_inventory_config_change_prevents_move(self):
        original=archive.inventory;calls=[]
        def changed(*args):
            original(*args);calls.append(1)
            if len(calls)==3:
                cfg=json.loads((self.root/'config/workflow.json').read_text());cfg['automatic_upload_enabled']=False
                (self.root/'config/workflow.json').write_text(json.dumps(cfg))
        with patch.object(archive,'inventory',changed):
            with self.assertRaisesRegex(ValueError,'move boundary'):self.run_archive()
        self.assertTrue(self.before.exists())
    def test_final_inventory_source_change_prevents_move(self):
        original=archive.inventory;calls=[]
        def changed(*args):
            original(*args);calls.append(1)
            if len(calls)==3:self.source.write_bytes(b'changed during inventory')
        with patch.object(archive,'inventory',changed):
            with self.assertRaisesRegex(ValueError,'move boundary'):self.run_archive()
        self.assertTrue(self.before.exists())
    def test_extra_file_rejected(self):
        (self.before/'extra').write_text('x')
        with self.assertRaisesRegex(ValueError,'inventory'):self.run_archive()
    def test_changed_bytes_rejected(self):
        (self.before/'photo.png').write_bytes(b'other')
        with self.assertRaisesRegex(ValueError,'bytes'):self.run_archive()
    def test_current_route_rejected(self):
        with patch('folder_names.resolve_route',return_value={'id':'old'}),patch('read_schedule.read_schedule',return_value={'jobs':[{'id':'active'}]}):
            with self.assertRaisesRegex(ValueError,'Current'):self.run_archive()
    def test_changed_source_rejected(self):
        self.source.write_bytes(b'changed')
        with self.assertRaisesRegex(ValueError,'source/account'):self.run_archive()
    def test_changed_queue_rejected(self):
        (self.root/'data/queue.json').write_text('{"jobs":[],"changed":true}')
        with self.assertRaisesRegex(ValueError,'queue/routes'):self.run_archive()
    def test_unsafe_archive_rejected(self):
        self.e['archive_relative_path']='Facebook Posts/other'
        with self.assertRaisesRegex(ValueError,'outside'):self.run_archive()
    def test_symlink_rejected(self):
        (self.before/'link').symlink_to(self.source)
        with self.assertRaisesRegex(ValueError,'symlink'):self.run_archive()
    def test_unjournaled_destination_not_recovered(self):
        self.after.parent.mkdir(parents=True);self.before.rename(self.after)
        with self.assertRaisesRegex(ValueError,'missing|Unpinned'):self.run_archive()
    def test_postrename_crash_recovered(self):
        import migrate_folder_order
        def crash(a,b):a.rename(b);raise OSError('simulated crash')
        with patch.object(migrate_folder_order,'exclusive_rename',crash):
            with self.assertRaises(OSError):self.run_archive()
        self.assertEqual(self.run_archive()['status'],'completed')
    def test_both_paths_rejected(self):
        self.after.mkdir(parents=True)
        with self.assertRaisesRegex(ValueError,'Both|Unpinned'):self.run_archive()

if __name__=='__main__':unittest.main()

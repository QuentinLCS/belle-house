import copy
import hashlib
import json
import sqlite3
import tempfile
import unittest
from contextlib import contextmanager
from pathlib import Path
from unittest.mock import patch
import desktop_name_migration as migration
import desktop_delivery as desktop
import fifth_name_migration

class Fixture:
    def __init__(self,root,cfg):self.root=root;self.cfg=cfg
    def inputs(self):return {},self.cfg
    @contextmanager
    def connect(self):
        c=sqlite3.connect(self.root/'db.sqlite');c.row_factory=sqlite3.Row
        try:yield c;c.commit()
        except:c.rollback();raise
        finally:c.close()

class RenameTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup);self.root=Path(self.tmp.name)
        self.base=self.root/'drive';self.parent=self.base/'parent';self.parent.mkdir(parents=True)
        self.before=self.parent/'03b-studio-alternative.png';self.before.write_bytes(b'authentic finished bytes')
        self.sha=desktop.sha(self.before);self.inode=self.before.stat().st_ino
        self.cfg={'source_file_id':'workbook','automatic_upload_enabled':True,'desktop_delivery':{'enabled':True,
                   'account_root':str(self.root),'delivery_root':str(self.base)}}
        self.store=Fixture(self.root,self.cfg)
        self.body={'job':'job','slot':'studio_alt:square','asset_id':'asset','remote_id':'file','parent_id':'parent',
                   'sha256':self.sha,'destination_name':self.before.name,'destination':str(self.before),'bytes':self.before.stat().st_size}
        self.remote={'id':'file','parents':['parent'],'name':self.before.name,'trashed':False}
        self.record={'receipt':self.body,'source_transfer_id':'transfer','remote':self.remote,'parent_id':'parent',
            'asset':{'role':'studio_alt','export_profile':'square','asset_id':'asset','file':{'sha256':self.sha}},
            'byte_readback':{'remote_id':'file','parent_id':'parent','sha256':self.sha,'checked_at':'2026-10-04T10:00:00+07:00','method':'desktop_mount_readback'},
            'suffix':'.png','job':'job','asset_slot':'studio_alt:square'}
        self.inventory={'parent_id':'parent','complete':True,'files':[self.remote]}
        self.manifest={'revision':migration.REVISION,'account_root':str(self.root),'delivery_root':str(self.base),'source_file_id':'workbook',
            'parents':[{'parent_id':'parent','chain':[{'name':'parent','id':'parent'}]}],
            'records':[self.record],'inventories':[self.inventory]}
        self.pin()
        with self.store.connect() as c:
            c.execute('CREATE TABLE desktop_transfers(id TEXT PRIMARY KEY,job TEXT,slot TEXT,sha256 TEXT,status TEXT,body TEXT)')
            c.execute('INSERT INTO desktop_transfers VALUES(?,?,?,?,?,?)',('transfer','job','studio_alt:square',self.sha,'cloud_verified',json.dumps(self.body)))
            migration.init(c)
        self.addCleanup(patch.stopall)
        patch.object(desktop,'config_paths',return_value=(self.base,self.root/'workbook')).start()
        patch.object(desktop,'drive_id',side_effect=self.reader).start()
    def reader(self,path):
        path=Path(path)
        if path==self.parent:return 'parent'
        if path==self.base:return 'base'
        if path.stat().st_ino==self.inode:return 'file'
        return 'unknown'
    def pin(self):
        self.manifest['plan']=fifth_name_migration.plan(self.manifest['records'],self.manifest['inventories'])
        path=self.root/'manifest.json';path.write_text(json.dumps(self.manifest))
        self.cfg['desktop_delivery']['name_migration']={'enabled':True,'id':'grant','basis':'User requested sequential names',
            'expires_at':'2099-01-01T00:00:00+00:00','manifest':{'path':str(path),'sha256':desktop.sha(path)}}
    def row(self):
        with self.store.connect() as c:return c.execute('SELECT * FROM desktop_name_migrations').fetchone()
    def cloud(self,token):
        row=self.row();body=json.loads(row['body']);op=body['operation'];download=self.root/'download.png';download.write_bytes(b'authentic finished bytes')
        return {'checked_at':migration.stamp(),'metadata':{'id':'file','parents':['parent'],'name':op['new_name'],
            'trashed':False,'size':len(download.read_bytes()),'md5Checksum':hashlib.md5(download.read_bytes()).hexdigest()},
            'download':{'path':str(download),'sha256':self.sha,'remote_id':'file'}}
    def test_same_id_rename_preserves_original_receipt_and_cloud_required(self):
        result=migration.run(self.store);self.assertEqual(result['status'],'pending_cloud_readback')
        row=self.row();body=json.loads(row['body']);dest=Path(body['after'])
        self.assertEqual(dest.stat().st_ino,self.inode);self.assertEqual(desktop.sha(dest),self.sha);self.assertFalse(self.before.exists())
        with self.store.connect() as c:
            original=json.loads(c.execute('SELECT body FROM desktop_transfers').fetchone()[0]);self.assertEqual(original,self.body)
            with self.assertRaisesRegex(ValueError,'cloud readback'):migration.effective_receipt(c,'transfer',original)
        bad=self.cloud(row['id']);bad['metadata']['name']='wrong'
        with self.assertRaisesRegex(ValueError,'Cloud name'):migration.verify_cloud(self.store,row['id'],bad)
        migration.verify_cloud(self.store,row['id'],self.cloud(row['id']))
        with self.store.connect() as c:self.assertEqual(migration.effective_receipt(c,'transfer',original)['destination_name'],dest.name)
        self.assertEqual(migration.run(self.store)['status'],'cloud_verified')
        self.cfg['desktop_delivery']['name_migration']['expires_at']='2000-01-01T00:00:00+00:00'
        self.assertEqual(migration.run(self.store)['status'],'cloud_verified')
    def test_future_delivery_preserves_migrated_name_without_mutating_original_receipt(self):
        migration.run(self.store);token=self.row()['id'];migration.verify_cloud(self.store,token,self.cloud(token))
        with self.store.connect() as c:
            c.execute('CREATE TABLE desktop_slots(job TEXT,slot TEXT,transfer_id TEXT)')
            c.execute('INSERT INTO desktop_slots VALUES(?,?,?)',('job','studio_alt:square','transfer'))
        source=self.root/'outputs/master.png';source.parent.mkdir();source.write_bytes(b'authentic finished bytes')
        asset={**self.record['asset'],'path':'outputs/master.png'}
        job={'id':'job','product':'Perfume','review_signature':'sig','review_context':'ctx','route':{'id':'parent'}}
        self.cfg['desktop_delivery']['readable_filenames']=True
        self.assertIsNone(desktop.plan_file(self.store,job,asset,self.parent))
        source.write_bytes(b'new authorized finished bytes');asset['file']={'sha256':desktop.sha(source)}
        plan=desktop.plan_file(self.store,job,asset,self.parent)
        self.assertEqual(plan['delivery_naming_revision'],'five-photos-r1')
        self.assertTrue(plan['destination_name'].startswith('04-studio-with-box'))
        self.assertIsNone(plan['rename_from'])
    def test_dry_run_no_mutation(self):
        self.assertEqual(migration.run(self.store,dry_run=True)['status'],'planned');self.assertTrue(self.before.exists());self.assertIsNone(self.row())
    def test_collision_and_changed_inventory_prevent_all_writes(self):
        (self.parent/'unexpected.png').write_bytes(b'unknown')
        with self.assertRaisesRegex(ValueError,'inventory changed'):migration.run(self.store)
        self.assertTrue(self.before.exists());self.assertIsNone(self.row())
    def test_receipt_and_bytes_change_rejected(self):
        self.before.write_bytes(b'user edited')
        with self.assertRaisesRegex(ValueError,'bytes changed'):migration.run(self.store)
        self.assertIsNone(self.row())
    def test_source_receipt_mismatch(self):
        with self.store.connect() as c:c.execute("UPDATE desktop_transfers SET body='{}'")
        with self.assertRaisesRegex(ValueError,'receipt changed'):migration.run(self.store)
        self.assertTrue(self.before.exists())
    def test_interrupted_rename_reconciles_without_retry(self):
        import migrate_folder_order
        real=migrate_folder_order.exclusive_rename
        def interrupted(a,b):real(a,b);raise OSError('simulated crash after rename')
        with patch.object(migrate_folder_order,'exclusive_rename',side_effect=interrupted):
            with self.assertRaises(OSError):migration.run(self.store)
        row=self.row();self.assertEqual(row['status'],'needs_attention')
        self.assertEqual(migration.run(self.store)['status'],'pending_readback_or_reconciliation')
        self.assertEqual(migration.reconcile(self.store,row['id'])['status'],'handed_to_drive')
        migration.verify_cloud(self.store,row['id'],self.cloud(row['id']))
    def test_no_change_failure_requires_new_manifest(self):
        with patch('migrate_folder_order.exclusive_rename',side_effect=OSError('before rename')):
            with self.assertRaises(OSError):migration.run(self.store)
        self.assertEqual(migration.reconcile(self.store,self.row()['id'])['status'],'no_change')
        with self.assertRaisesRegex(ValueError,'prior batch'):migration.run(self.store)
        self.assertTrue(self.before.exists())
    def test_legacy_alias_survives_migration_and_repeated_content_updates(self):
        before=self.parent/'04-scent-list - Square - 1x1.png';self.before.rename(before);self.before=before
        self.body.update(slot='notes:square',destination_name=before.name,destination=str(before))
        alias={k:self.body[k] for k in ('slot','asset_id','remote_id','parent_id','destination_name')}
        asset={**self.record['asset'],'role':'notes','required_export_profiles':['square'],
               'scent_card_design':'square-blur-r1','photo_variant':'scent-photo','source_photo_role':'extra',
               'variant_manifest':'manifest.json','variant_manifest_sha256':'a'*64,'legacy_notes_delivery':alias}
        self.remote['name']=before.name;self.record.update(asset=asset,asset_slot='notes:square');self.pin()
        with self.store.connect() as c:
            c.execute('UPDATE desktop_transfers SET slot=?,body=?',('notes:square',json.dumps(self.body)))
            c.execute('CREATE TABLE desktop_slots(job TEXT,slot TEXT,transfer_id TEXT)')
            c.execute('INSERT INTO desktop_slots VALUES(?,?,?)',('job','notes:square','transfer'))
        migration.run(self.store);token=self.row()['id'];migration.verify_cloud(self.store,token,self.cloud(token))
        source=self.root/'outputs/card.png';source.parent.mkdir();source.write_bytes(b'updated authentic card bytes')
        asset={**asset,'path':'outputs/card.png','file':{'sha256':desktop.sha(source)}}
        job={'id':'job','product':'Perfume','review_signature':'sig','review_context':'ctx','route':{'id':'parent'}}
        self.cfg['desktop_delivery']['readable_filenames']=True
        with patch('scent_card_variants.verify_card_asset'):
            plan=desktop.plan_file(self.store,job,asset,self.parent)
            self.assertEqual(plan['name_migration_id'],token)
            self.assertTrue(plan['destination_name'].startswith('06-scent-list'))
            Path(plan['destination']).write_bytes(source.read_bytes())
            with self.store.connect() as c:
                c.execute('INSERT INTO desktop_transfers VALUES(?,?,?,?,?,?)',('replacement','job','notes:square',asset['file']['sha256'],'cloud_verified',json.dumps(plan)))
                c.execute("UPDATE desktop_slots SET transfer_id='replacement'")
            self.assertIsNone(desktop.plan_file(self.store,job,asset,self.parent))
            plan['name_migration_id']='unproven'
            with self.store.connect() as c:c.execute("UPDATE desktop_transfers SET body=? WHERE id='replacement'",(json.dumps(plan),))
            with self.assertRaisesRegex(ValueError,'alias does not match'):desktop.plan_file(self.store,job,asset,self.parent)
    def test_newer_current_receipt_for_same_id_must_be_bound(self):
        with self.store.connect() as c:
            c.execute('CREATE TABLE desktop_slots(job TEXT,slot TEXT,transfer_id TEXT)')
            c.execute('INSERT INTO desktop_transfers VALUES(?,?,?,?,?,?)',('newer','job','studio_alt:square',self.sha,'cloud_verified',json.dumps(self.body)))
            c.execute('INSERT INTO desktop_slots VALUES(?,?,?)',('job','studio_alt:square','newer'))
        with self.assertRaisesRegex(ValueError,'newer current receipt'):migration.run(self.store)
        self.assertTrue(self.before.exists());self.assertIsNone(self.row())
    def test_empty_operations_do_not_hold_worker(self):
        self.manifest['records']=[];self.pin()
        self.assertEqual(migration.run(self.store)['status'],'no_changes')
        self.assertIsNone(self.row())
    def test_account_change_before_rename_fails_closed(self):
        original=migration.policy;count=0
        def changing(store, **kwargs):
            nonlocal count
            count+=1
            if count==3:self.cfg['desktop_delivery']['account_root']='different-account'
            return original(store,**kwargs)
        with patch.object(migration,'policy',side_effect=changing):
            with self.assertRaisesRegex(ValueError,'account/source/root changed'):migration.run(self.store)
        self.assertTrue(self.before.exists());self.assertEqual(self.row()['status'],'needs_attention')
    def test_switch_off_and_expired_authorization(self):
        self.cfg['automatic_upload_enabled']=False
        with self.assertRaisesRegex(ValueError,'enabled desktop'):migration.run(self.store)
        self.cfg['automatic_upload_enabled']=True;self.cfg['desktop_delivery']['name_migration']['expires_at']='2000-01-01T00:00:00+00:00'
        with self.assertRaisesRegex(ValueError,'authorization'):migration.run(self.store)

if __name__=='__main__':unittest.main()

"""Exact desktop retirement never removes current cards or ordinary media."""
import json
import copy
import sqlite3
import tempfile
import unittest
from pathlib import Path
from datetime import datetime,timezone,timedelta
from unittest.mock import patch
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
import desktop_delivery as desktop
import scent_card_retirement as retirement

class Store:
    def __init__(self,root,cfg):self.root=root;self.cfg=cfg
    def inputs(self):return {},self.cfg
    def connect(self):
        c=sqlite3.connect(self.root/'db.sqlite3');c.row_factory=sqlite3.Row;return c

class RetirementTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
        self.root=Path(self.tmp.name);self.folder=self.root/'drive';self.folder.mkdir()
        self.old=self.folder/'04-scent-list - Portrait - 3x4.png';self.old.write_bytes(b'old portrait')
        self.source=self.root/'historical.png';self.source.write_bytes(self.old.read_bytes())
        self.new=self.root/'new.png';self.new.write_bytes(b'new square')
        self.newdest=self.folder/'04-scent-list - Square - 1x1.png';self.newdest.write_bytes(b'new square')
        self.e={'job':'j','slot':'notes:feed','transfer_id':'old-transfer','remote_id':'old-id','parent_id':'parent','destination_name':self.old.name,'sha256':desktop.sha(self.old),'replacement_signature':'replacement'}
        self.p={'enabled':True,'id':'retire-exact','basis':'User: old layouts should be removed','expires_at':(datetime.now(timezone.utc)+timedelta(hours=1)).isoformat(),'entries':[self.e]}
        self.cfg={'automatic_upload_enabled':True,'desktop_delivery':{'enabled':True,'scent_card_retirement':self.p}}
        self.store=Store(self.root,self.cfg)
        self.a={'asset_id':'new','role':'notes','scent_card_design':'square-blur-r1','export_profile':'square','photo_variant':'context','file':{'path':'new.png','sha256':desktop.sha(self.new)}}
        self.j={'id':'j','review_signature':'replacement','delivery_assets':[self.a],'delivery_files':[self.a],'route':{'id':'parent'}}
        with self.store.connect() as c:
            desktop.init(c);retirement.init(c)
            for token,slot,path,remote,source in [('old-transfer','notes:feed',self.old,'old-id',self.source),('new-transfer','notes:square:with-context',self.newdest,'new-id',self.new)]:
                sha=desktop.sha(path);body={'job':'j','slot':slot,'asset_id':'old' if token=='old-transfer' else 'new','sha256':sha,'remote_id':remote,'parent_id':'parent','destination_name':path.name,'destination':str(path),'source':str(source)}
                c.execute('INSERT INTO desktop_transfers VALUES(?,?,?,?,?,?,?,?)',(token,'j',slot,sha,'replacement','cloud_verified',json.dumps(body),'now'))
                c.execute('INSERT INTO desktop_slots VALUES(?,?,?)',('j',slot,token))
        for name,value in [('drive_delivery.get_job',self.j),('desktop_delivery.accepted',True),('desktop_delivery.destination',self.folder),('desktop_delivery.source_matches',True)]:
            p=patch(name,return_value=value);p.start();self.addCleanup(p.stop)
        p=patch('desktop_delivery.drive_id',side_effect=lambda path:'parent' if Path(path)==self.folder else 'old-id' if Path(path)==self.old else 'new-id');p.start();self.addCleanup(p.stop)

    def run_retirement(self,dry=False):return retirement.run(self.store,self.cfg,{'j':{}},dry_run=dry)

    def test_exact_retirement_preserves_history_and_current_square(self):
        result=self.run_retirement();self.assertEqual(result['files'][0]['status'],'local_retired')
        self.assertFalse(self.old.exists());self.assertTrue(self.newdest.exists());self.assertTrue(self.source.exists())
        with self.store.connect() as c:
            self.assertIsNone(c.execute("SELECT 1 FROM desktop_slots WHERE slot='notes:feed'").fetchone())
            self.assertEqual(c.execute("SELECT status FROM desktop_transfers WHERE id='old-transfer'").fetchone()[0],'retired_from_drive')
        self.assertEqual(self.run_retirement()['files'][0]['status'],'local_retired')

    def test_dry_run_and_switch_off_do_not_remove(self):
        self.assertEqual(self.run_retirement(True)['files'][0]['status'],'planned');self.assertTrue(self.old.exists())
        self.cfg['automatic_upload_enabled']=False
        self.assertEqual(self.run_retirement()['files'][0]['status'],'held');self.assertTrue(self.old.exists())

    def test_changed_identity_bytes_or_feedback_holds(self):
        self.old.write_bytes(b'changed')
        self.assertEqual(self.run_retirement()['files'][0]['status'],'held');self.assertTrue(self.old.exists())
        self.old.write_bytes(self.source.read_bytes())
        with patch('desktop_delivery.drive_id',return_value='other-id'):
            self.assertEqual(self.run_retirement()['files'][0]['status'],'held')
        with patch('desktop_delivery.accepted',return_value=False):
            self.assertEqual(self.run_retirement()['files'][0]['status'],'held')

    def test_pending_replacement_or_current_square_cannot_be_removed(self):
        with self.store.connect() as c:c.execute("UPDATE desktop_transfers SET status='reserved' WHERE id='new-transfer'")
        self.assertEqual(self.run_retirement()['files'][0]['status'],'held')
        with self.store.connect() as c:c.execute("UPDATE desktop_transfers SET status='cloud_verified' WHERE id='new-transfer'")
        self.e.update(slot='notes:square:with-context',transfer_id='new-transfer',remote_id='new-id',destination_name=self.newdest.name,sha256=desktop.sha(self.newdest),allow_missing_replacement=True,missing_replacement_basis='Remove old even where one replacement is missing')
        self.assertEqual(self.run_retirement()['files'][0]['status'],'held');self.assertTrue(self.newdest.exists())

    def test_ordinary_media_bad_scope_and_naive_expiry_rejected(self):
        self.e['slot']='hero:feed'
        with self.assertRaises(ValueError):self.run_retirement()
        self.e['slot']='notes:feed';self.p['expires_at']='2027-01-01T12:00:00'
        with self.assertRaises(ValueError):self.run_retirement()
        self.p['expires_at']=(datetime.now(timezone.utc)-timedelta(seconds=1)).isoformat()
        self.assertEqual(self.run_retirement()['status'],'off_or_expired');self.assertTrue(self.old.exists())

    def test_recovery_does_not_retry_a_present_reserved_file(self):
        b=retirement.plan(self.store,self.p,self.e,{'j':{}});token=retirement.token_for(self.p,self.e)
        with self.store.connect() as c:c.execute('INSERT INTO scent_card_retirements VALUES(?,?,?,?)',(token,'reserved',json.dumps(b),'now'))
        self.assertEqual(retirement.recover(self.store)[0]['status'],'needs_attention');self.assertTrue(self.old.exists())
        self.assertEqual(self.run_retirement()['files'][0]['status'],'needs_attention')

    def test_current_non_square_selected_slot_is_protected(self):
        self.j['delivery_files'].append({'asset_id':'old','role':'notes','export_profile':'feed','file':{'sha256':self.e['sha256']}})
        self.assertEqual(self.run_retirement()['files'][0]['status'],'held');self.assertTrue(self.old.exists())

    def test_corresponding_missing_square_can_retire_with_other_new_cards(self):
        self.e.update(slot='notes:square',allow_missing_replacement=True,missing_replacement_basis='User: remove old even with missing new card')
        with self.store.connect() as c:
            b=json.loads(c.execute("SELECT body FROM desktop_transfers WHERE id='old-transfer'").fetchone()[0]);b['slot']='notes:square'
            c.execute("UPDATE desktop_transfers SET slot='notes:square',body=? WHERE id='old-transfer'",(json.dumps(b),))
            c.execute("UPDATE desktop_slots SET slot='notes:square' WHERE transfer_id='old-transfer'")
        self.assertEqual(self.run_retirement()['files'][0]['status'],'local_retired');self.assertTrue(self.newdest.exists())

    def superseded_surround_entry(self):
        slot=retirement.dd.asset_slot({'role':'notes','export_profile':'square','photo_variant':'scent-photo','scent_card_design':retirement.dd.SURROUND})
        target=self.old.with_name('04-scent-list - Layout 2-with-scent-photo - Square - 1x1.png')
        self.old.rename(target);self.old=target
        self.e.update(slot=slot,destination_name=target.name,superseded_current_square=True,
            allow_missing_replacement=True,missing_replacement_basis='User: remove superseded old Layout2 even while corresponding fresh output is missing')
        with self.store.connect() as c:
            b=json.loads(c.execute("SELECT body FROM desktop_transfers WHERE id='old-transfer'").fetchone()[0])
            b.update(slot=slot,destination_name=target.name,destination=str(target))
            c.execute("UPDATE desktop_transfers SET slot=?,body=? WHERE id='old-transfer'",(slot,json.dumps(b)))
            c.execute("UPDATE desktop_slots SET slot=? WHERE transfer_id='old-transfer'",(slot,))
        return slot

    def test_superseded_surround_requires_both_explicit_flags_and_missing_basis(self):
        slot=self.superseded_surround_entry()
        for key in ('superseded_current_square','allow_missing_replacement','missing_replacement_basis'):
            value=self.e.pop(key)
            with self.subTest(key=key),self.assertRaises(ValueError):retirement.scope(self.cfg)
            self.e[key]=value
        for bad in ('notes:feed:with-scent-photo:layout-'+retirement.dd.SURROUND,
                'notes:square:layout-'+retirement.dd.SURROUND,
                slot+':other',slot.replace(':layout-',':layout-unknown:layout-'),
                slot.replace(':layout-',':product-other:layout-'),slot.replace(retirement.dd.SURROUND,'arbitrary-layout')):
            self.e['slot']=bad
            with self.subTest(slot=bad),self.assertRaises(ValueError):retirement.scope(self.cfg)
        self.e['slot']=slot

    def test_exact_superseded_surround_can_retire_but_old_hash_cannot_return(self):
        self.superseded_surround_entry()
        self.assertEqual(self.run_retirement()['files'][0]['status'],'local_retired')
        self.assertFalse(self.old.exists());self.assertTrue(self.newdest.exists())
        a={'role':'notes','asset_id':'old','export_profile':'square','photo_variant':'scent-photo',
            'scent_card_design':retirement.dd.SURROUND,'file':{'sha256':self.e['sha256']}}
        with self.store.connect() as c:
            with self.assertRaisesRegex(ValueError,'retired'):desktop.old_slot(c,self.j,a)

    def test_current_surround_is_protected_even_with_superseded_instruction(self):
        slot=self.superseded_surround_entry()
        selected={**self.a,'asset_id':'selected-current-surround','photo_variant':'scent-photo',
            'scent_card_design':retirement.dd.SURROUND,'file':{'path':'historical.png','sha256':self.e['sha256']}}
        self.j['delivery_files'].append(selected)
        result=self.run_retirement()['files'][0]
        self.assertEqual(result['status'],'held');self.assertEqual(result['reason'],'Current replacement cannot be retired')
        self.assertTrue(self.old.exists());self.assertTrue(self.newdest.exists())

    def test_retired_non_square_cannot_be_recreated_by_normal_old_slot(self):
        self.run_retirement()
        with self.store.connect() as c:
            with self.assertRaisesRegex(ValueError,'was retired'):
                desktop.old_slot(c,self.j,{'role':'notes','asset_id':'old','export_profile':'feed','file':{'sha256':self.e['sha256']}})

    def test_recovery_holds_when_parent_identity_is_missing(self):
        b=retirement.plan(self.store,self.p,self.e,{'j':{}});token=retirement.token_for(self.p,self.e)
        with self.store.connect() as c:c.execute('INSERT INTO scent_card_retirements VALUES(?,?,?,?)',(token,'reserved',json.dumps(b),'now'))
        self.old.unlink()
        with patch('desktop_delivery.drive_id',return_value='moved-folder'):
            self.assertEqual(retirement.recover(self.store)[0]['status'],'needs_attention')
        with self.store.connect() as c:
            with self.assertRaisesRegex(ValueError,'retirements'):retirement.assert_migration_safe(c)

    def test_maintenance_reads_live_source_under_normal_worker_gates(self):
        queue=[{'id':'j','date':'2026-10-20'}]
        with patch('desktop_delivery.config_paths',return_value=(self.folder,self.root/'source.xlsm')), \
                patch.object(self.store,'inputs',return_value=({'jobs':queue},self.cfg)), \
                patch('assignment_delivery_source.snapshot',return_value={'expected':{'j':{'id':'j'}},'held_dates':{}}) as read_source, \
                patch('desktop_delivery.reconcile_ids') as reconcile, \
                patch('scent_card_retirement.run',return_value={'status':'dry_run'}) as run:
            self.assertEqual(desktop.retire_scent_cards(self.store,dry_run=True),{'status':'dry_run'})
            # AGENTS r128: the date-scoped exact-Quentin rows of the queue's dates, never an unscoped workbook read
            read_source.assert_called_once_with(self.root/'source.xlsm',self.cfg,queue)
            reconcile.assert_called_once();run.assert_called_once_with(self.store,self.cfg,{'j':{'id':'j'}},dry_run=True)
        self.cfg['automatic_upload_enabled']=False
        self.assertEqual(desktop.retire_scent_cards(self.store),{'status':'disabled'})

    def test_snapshot_reuse_rechecks_feedback_and_shared_inputs(self):
        self.store.decision = lambda c, job: {'version':1}
        self.j['decision'] = {'version':1};cache = {}
        (self.root/'config').mkdir();config_path=self.root/'config/workflow.json';config_path.write_text('{}')
        with self.store.connect() as c:c.execute('CREATE TABLE events(job TEXT,handled TEXT)')
        first = retirement.validated_job(self.store,'j',cache)
        self.assertIs(retirement.validated_job(self.store,'j',cache),first)
        self.store.decision = lambda c, job: {'version':2}
        with self.assertRaisesRegex(ValueError,'feedback changed'):retirement.validated_job(self.store,'j',cache)
        self.store.decision = lambda c, job: {'version':1}
        config_path.write_text('{"changed":true}')
        with self.assertRaisesRegex(ValueError,'validation input changed'):retirement.validated_job(self.store,'j',cache)

    def test_cache_ignores_only_own_runtime_sqlite_mutations(self):
        self.store.db = self.root/'db.sqlite3'
        self.store.decision = lambda c, job: {'version':1}
        self.j['decision'] = {'version':1}
        evidence_db = self.root/'source-evidence.sqlite3'
        with sqlite3.connect(evidence_db) as c:c.execute('CREATE TABLE evidence(value TEXT)')
        wal = Path(str(self.store.db)+'-wal');shm = Path(str(self.store.db)+'-shm')
        connection = self.store.connect();self.addCleanup(connection.close)
        connection.execute('PRAGMA journal_mode=WAL')
        self.cfg['runtime_database'] = str(self.store.db)
        self.cfg['runtime_companions'] = [str(wal),str(shm)]
        self.j['evidence'] = {'source_database':str(evidence_db)}
        with self.store.connect() as c:c.execute('CREATE TABLE events(job TEXT,handled TEXT)')
        cache = {};first = retirement.validated_job(self.store,'j',cache)
        self.assertNotIn(str(self.store.db.resolve()),cache['j']['identities'])
        self.assertIn(str(evidence_db.resolve()),cache['j']['identities'])
        with self.store.connect() as c:
            c.execute('INSERT INTO scent_card_retirements VALUES(?,?,?,?)',('local-test','local_retired','{}','now'))
        self.assertTrue(wal.is_file());self.assertTrue(shm.is_file())
        self.assertIs(retirement.validated_job(self.store,'j',cache),first)
        with self.store.connect() as c:c.execute('INSERT INTO events VALUES(?,NULL)',('j',))
        with self.assertRaisesRegex(ValueError,'feedback changed'):retirement.validated_job(self.store,'j',cache)
        with self.store.connect() as c:c.execute('DELETE FROM events')
        with sqlite3.connect(evidence_db) as c:c.execute("INSERT INTO evidence VALUES('changed')")
        with self.assertRaisesRegex(ValueError,'provenance input changed'):retirement.validated_job(self.store,'j',cache)

    def test_rollback_journal_db_write_is_safe_but_automation_toggle_holds(self):
        self.store.db=self.root/'db.sqlite3';self.cfg['database']=str(self.store.db)
        self.store.decision=lambda c,job:{'version':1};self.j['decision']={'version':1}
        with self.store.connect() as c:
            c.execute('CREATE TABLE events(job TEXT,handled TEXT)')
            c.execute('CREATE TABLE automation_settings(id INTEGER,version INTEGER,enabled INTEGER)')
            c.execute('INSERT INTO automation_settings VALUES(1,1,1)')
        cache={};first=retirement.validated_job(self.store,'j',cache)
        with self.store.connect() as c:c.execute("INSERT INTO scent_card_retirements VALUES('test','local_retired','{}','now')")
        self.assertIs(retirement.validated_job(self.store,'j',cache),first)
        with self.store.connect() as c:c.execute('UPDATE automation_settings SET version=2,enabled=0')
        with self.assertRaisesRegex(ValueError,'automation settings changed'):retirement.validated_job(self.store,'j',cache)

    def absence_fixture(self):
        token=self.run_retirement()['files'][0]['id']
        request={'link_id':'personal-verified','topn':100,'special_filter_query_str':"trashed = false and 'parent' in parents"}
        response={'structuredContent':{'results':[{'id':'new-id','title':self.newdest.name,'parent_ids':['parent'],'size':str(self.new.stat().st_size),'mime_type':'image/png'}]},'isError':False}
        return token,request,response

    def test_complete_parent_absence_is_truthful_and_keeps_tombstone(self):
        token,request,response=self.absence_fixture()
        result=retirement.verify_cloud_absent(self.store,[token],request,response)
        self.assertEqual(result['cloud_absent_from_parent_verified'],1)
        with self.store.connect() as c:
            row=c.execute('SELECT status,body FROM scent_card_retirements WHERE id=?',(token,)).fetchone()
            self.assertEqual(row['status'],'cloud_absent_from_parent_verified')
            b=json.loads(row['body']);proof=b['cloud_absence_readback']
            self.assertEqual(proof['request'],request);self.assertEqual(proof['response'],response)
            self.assertIn('No Trash',proof['basis']);self.assertNotIn('trashed',proof)
            self.assertEqual(proof['replacements'][0]['sha256'],self.a['file']['sha256'])
            with self.assertRaisesRegex(ValueError,'retired'):retirement.retired_slot(c,self.j,{'role':'notes','export_profile':'feed'})
        retirement.verify_cloud_absent(self.store,[token],request,response)
        retirement.verify_cloud(self.store,token,{'id':'old-id','trashed':True})
        retirement.verify_cloud_absent(self.store,[token],request,response)
        with self.store.connect() as c:
            row=c.execute('SELECT status,body FROM scent_card_retirements WHERE id=?',(token,)).fetchone()
            self.assertEqual(row['status'],'cloud_trashed')
            self.assertEqual(len(json.loads(row['body'])['cloud_absence_history']),3)

    def test_absence_rejects_incomplete_wrong_parent_and_live_old_ids(self):
        token,request,response=self.absence_fixture()
        cases=[]
        x=copy.deepcopy(request);x['topn']=1;cases.append((x,response))
        x=copy.deepcopy(response);x['structuredContent']['next_page_token']='more';cases.append((request,x))
        x=copy.deepcopy(request);x['special_filter_query_str']="trashed = false and 'other' in parents";cases.append((x,response))
        x=copy.deepcopy(response);x['structuredContent']['results'][0]['parent_ids']=['other'];cases.append((request,x))
        x=copy.deepcopy(response);x['structuredContent']['results'].append({'id':'old-id','title':self.old.name,'parent_ids':['parent']});cases.append((request,x))
        x=copy.deepcopy(response);x['structuredContent']['results']=[];cases.append((request,x))
        x=copy.deepcopy(response);x['structuredContent']['results'][0]['size']='1';cases.append((request,x))
        x=copy.deepcopy(response);x['isError']=True;cases.append((request,x))
        for key in ('cursor','pagination_token','partial','error','warnings'):
            x=copy.deepcopy(response);x['structuredContent'][key]='unproven';cases.append((request,x))
        x=copy.deepcopy(request);x['query']='only-new-layout';cases.append((x,response))
        for req,resp in cases:
            with self.subTest(req=req,resp=resp),self.assertRaises(ValueError):retirement.verify_cloud_absent(self.store,[token],req,resp)
        with self.store.connect() as c:self.assertEqual(c.execute('SELECT status FROM scent_card_retirements WHERE id=?',(token,)).fetchone()[0],'local_retired')

    def test_image_filter_requires_exact_actual_png_retained_target(self):
        token,request,response=self.absence_fixture();request['item_type']='image'
        with self.assertRaisesRegex(ValueError,'PNG'):retirement.verify_cloud_absent(self.store,[token],request,response)
        from PIL import Image
        Image.new('RGB',(3,3),'red').save(self.source)
        with self.store.connect() as c:
            b=json.loads(c.execute('SELECT body FROM scent_card_retirements WHERE id=?',(token,)).fetchone()[0])
            b['entry']['sha256']=desktop.sha(self.source)
            c.execute('UPDATE scent_card_retirements SET body=? WHERE id=?',(json.dumps(b),token))
        self.assertEqual(retirement.verify_cloud_absent(self.store,[token],request,response)['scope'],'active image files in bound parent')
        wrong=copy.deepcopy(response);wrong['structuredContent']['results'][0]['mime_type']='application/octet-stream'
        with self.assertRaisesRegex(ValueError,'replacement'):retirement.verify_cloud_absent(self.store,[token],request,wrong)
        data=bytearray(self.source.read_bytes());offset=data.index(b'IDAT');length=int.from_bytes(data[offset-4:offset],'big');data[offset+4+length]^=1
        self.source.write_bytes(data)
        with self.store.connect() as c:
            row=c.execute('SELECT body FROM scent_card_retirements WHERE id=?',(token,)).fetchone();b=json.loads(row['body']);b['entry']['sha256']=desktop.sha(self.source)
            c.execute('UPDATE scent_card_retirements SET body=? WHERE id=?',(json.dumps(b),token))
        with self.assertRaisesRegex(ValueError,'PNG'):retirement.verify_cloud_absent(self.store,[token],request,response)

    def test_interrupted_absent_file_recovers_once_and_unbinds_old_slot(self):
        b=retirement.plan(self.store,self.p,self.e,{'j':{}});token=retirement.token_for(self.p,self.e)
        with self.store.connect() as c:c.execute('INSERT INTO scent_card_retirements VALUES(?,?,?,?)',(token,'reserved',json.dumps(b),'now'))
        self.old.unlink()
        self.assertEqual(retirement.recover(self.store)[0]['status'],'local_retired')
        self.assertEqual(retirement.recover(self.store),[])
        self.assertTrue(self.newdest.exists())

    def test_matching_orphaned_backup_is_reused(self):
        with self.store.connect() as c:
            b=json.loads(c.execute("SELECT body FROM desktop_transfers WHERE id='old-transfer'").fetchone()[0]);b['source']=None
            c.execute("UPDATE desktop_transfers SET body=? WHERE id='old-transfer'",(json.dumps(b),))
        token=retirement.token_for(self.p,self.e)
        backup=self.root/'.codex/task-evidence/belle-house-scent-card-retirement'/token/'historical.png'
        backup.parent.mkdir(parents=True);backup.write_bytes(self.source.read_bytes())
        with patch('scent_card_retirement.Path.home',return_value=self.root):
            self.assertEqual(self.run_retirement()['files'][0]['status'],'local_retired')
        self.assertEqual(backup.read_bytes(),self.source.read_bytes())

    def test_symlink_swap_after_validation_does_not_unlink_the_symlink_or_source(self):
        original=retirement.plan;calls=[]
        def swap(*args,**kwargs):
            result=original(*args,**kwargs);calls.append(1)
            if len(calls)==2:
                self.old.unlink();self.old.symlink_to(self.source)
            return result
        with patch('scent_card_retirement.plan',side_effect=swap):
            self.assertEqual(self.run_retirement()['files'][0]['status'],'held')
        self.assertTrue(self.old.is_symlink());self.assertTrue(self.source.exists());self.assertTrue(self.newdest.exists())

    def test_exact_parent_trash_search_proof_without_fabricated_trashed(self):
        token=self.run_retirement()['files'][0]['id']
        response={'structuredContent':{'files':[{'id':'old-id','title':self.e['destination_name']}]}}
        with self.assertRaises(ValueError):retirement.verify_cloud_search(self.store,[token],"trashed = false and 'parent' in parents",response)
        for invalid in ({'structuredContent':{'files':[]}}, {'structuredContent':{'files':[{'id':'old-id','title':'wrong-name'}]}}):
            with self.assertRaises(ValueError):retirement.verify_cloud_search(self.store,[token],"trashed = true and 'parent' in parents",invalid)
        self.assertEqual(retirement.verify_cloud_search(self.store,[token],"trashed = true and 'parent' in parents",response)['cloud_trashed'],1)

    def test_cloud_verification_requires_exact_id_and_trashed(self):
        token=self.run_retirement()['files'][0]['id']
        for metadata in ({'id':'old-id','trashed':False},{'id':'other','trashed':True}):
            with self.assertRaises(ValueError):retirement.verify_cloud(self.store,token,metadata)
        retirement.verify_cloud(self.store,token,{'id':'old-id','trashed':True})
        self.assertEqual(self.run_retirement()['files'][0]['status'],'cloud_trashed')

if __name__=='__main__':unittest.main()

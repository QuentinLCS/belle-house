import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
import celebrity_library as library
import desktop_delivery as desktop
import drive_delivery as dd
from test_desktop_delivery import Store


class LibraryTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
        self.root=Path(self.tmp.name);self.store=Store(self.root)
        with self.store.connect() as c:desktop.init(c)
        self.parent=self.root/'drive';self.parent.mkdir()

    @patch.object(desktop,'drive_id',side_effect=lambda p:'id-'+p.name)
    def test_folder_creation_is_idempotent_and_identity_bound(self,_):
        a=library.ensure_folder(self.store,self.parent,'id-drive','Celebrities')
        self.assertEqual(a,library.ensure_folder(self.store,self.parent,'id-drive','Celebrities'))
        self.assertEqual(a[1],'id-Celebrities')
        with patch.object(desktop,'drive_id',side_effect=lambda p:'id-drive' if p==self.parent else 'wrong'):
            with self.assertRaisesRegex(ValueError,'ID changed'):
                library.ensure_folder(self.store,self.parent,'id-drive','Celebrities')

    @patch.object(desktop,'drive_id',return_value='parent')
    def test_dry_run_creates_nothing_and_unknown_folder_is_not_adopted(self,_):
        self.assertIsNone(library.ensure_folder(self.store,self.parent,'parent','Celebrities',True))
        self.assertFalse((self.parent/'Celebrities').exists())
        (self.parent/'Celebrities').mkdir()
        with self.assertRaisesRegex(ValueError,'Unrecorded'):
            library.ensure_folder(self.store,self.parent,'parent','Celebrities')

    @patch.object(desktop,'drive_id',return_value='parent')
    def test_interrupted_creation_and_symlinks_hold(self,_):
        with self.store.connect() as c:
            library.init(c)
            c.execute('INSERT INTO celebrity_library_folders VALUES(?,?,?,?,?)',
                (str(self.parent/'Celebrities'),'parent','reserved',None,None))
        with self.assertRaisesRegex(ValueError,'reconciliation'):
            library.ensure_folder(self.store,self.parent,'parent','Celebrities')
        (self.parent/'unsafe').symlink_to(self.root)
        with self.assertRaisesRegex(ValueError,'Unsafe'):
            library.ensure_folder(self.store,self.parent,'parent','unsafe')

    def test_folder_waits_for_drive_identity_without_recreating_it(self):
        def pending(p):
            if p==self.parent:return 'parent'
            raise OSError('not synced')
        with patch.object(desktop,'drive_id',side_effect=pending):
            self.assertIsNone(library.ensure_folder(self.store,self.parent,'parent','Celebrities'))
            inode=(self.parent/'Celebrities').stat().st_ino
            self.assertIsNone(library.ensure_folder(self.store,self.parent,'parent','Celebrities'))
        with patch.object(desktop,'drive_id',side_effect=lambda p:'parent' if p==self.parent else 'folder-id'):
            self.assertEqual(library.ensure_folder(self.store,self.parent,'parent','Celebrities')[1],'folder-id')
        self.assertEqual((self.parent/'Celebrities').stat().st_ino,inode)

    def test_library_slots_are_independent_and_revisions_preserve_library_id(self):
        source=self.root/'outputs/card.png';source.parent.mkdir();source.write_bytes(b'first')
        dest=self.parent/'library';dest.mkdir()
        a={'asset_id':'card','role':'celebrity','export_profile':'square','path':'outputs/card.png','file':{'sha256':desktop.sha(source)}}
        j={'id':'j','date':'2026-09-28','slot':'morning','product':'Dior','review_signature':'s','review_context':{},'route':{'id':'dated'}}
        self.store.inputs=lambda:({}, {'automatic_upload_enabled':True,'desktop_delivery':{'enabled':True,'readable_filenames':True}})
        # A different original receipt must never be reused for a library copy.
        with self.store.connect() as c:
            c.execute('INSERT INTO desktop_transfers VALUES(?,?,?,?,?,?,?,?)',('original','j','celebrity:square',a['file']['sha256'],'s','cloud_verified',json.dumps({'destination_name':'original.png','remote_id':'original-id'}),'now'))
            c.execute('INSERT INTO desktop_slots VALUES(?,?,?)',('j','celebrity:square','original'))
        with patch.object(desktop,'drive_id',return_value='library-file-id'):
            p=desktop.plan_file(self.store,j,a,dest,library=True,parent_id='library-parent')
            self.assertEqual(p['slot'],'library:celebrity:square');self.assertIsNone(p['previous'])
            desktop.write_file(self.store,p)
            target=Path(p['destination']);inode=target.stat().st_ino
            self.assertIsNone(desktop.plan_file(self.store,j,a,dest,library=True,parent_id='library-parent'))
            source.write_bytes(b'revised');a['file']['sha256']=desktop.sha(source)
            p=desktop.plan_file(self.store,j,a,dest,library=True,parent_id='library-parent')
            desktop.write_file(self.store,p)
            self.assertEqual(target.stat().st_ino,inode);self.assertEqual(target.read_bytes(),b'revised')
            with self.assertRaisesRegex(ValueError,'route changed'):
                desktop.plan_file(self.store,j,a,dest,library=True,parent_id='other-parent')
        with self.store.connect() as c:
            self.assertEqual(c.execute("SELECT transfer_id FROM desktop_slots WHERE slot='celebrity:square'").fetchone()[0],'original')

    def test_unreleased_or_unaccepted_sets_cannot_create_library(self):
        j={'id':'j','date':'2099-01-01'};self.store.state=lambda:{'jobs':[j]}
        cfg={'desktop_delivery':{'celebrity_library':{'enabled':True}}}
        with patch.object(library.dd,'delivery_files',return_value=[{'role':'celebrity'}]), \
             patch.object(desktop,'accepted',return_value=True), \
             patch.object(library,'qa_passed',return_value=True), \
             patch.object(desktop,'source_matches',return_value=True), \
             patch.object(library,'original_released',return_value=False), \
             patch.object(library,'library_destination') as make:
            r=library.sync_library(self.store,cfg,{})
            self.assertEqual(r['j']['status'],'waiting_for_scheduled_delivery');make.assert_not_called()
            with patch.object(desktop,'accepted',return_value=False):
                self.assertEqual(library.sync_library(self.store,cfg,{}),{});make.assert_not_called()

    def test_failed_qa_fallback_card_never_enters_library(self):
        j={'id':'j','date':'2026-10-07','review_context':'ctx'};self.store.state=lambda:{'jobs':[j]}
        cfg={'desktop_delivery':{'celebrity_library':{'enabled':True}}}
        failed={'role':'celebrity','export_profile':'square','file':{'sha256':'h'},
                'qa':{'status':'failed','sha256':'h','context':'ctx','known_defects':['name overlaps face']}}
        with patch.object(library.dd,'delivery_files',return_value=[failed]), \
             patch.object(desktop,'accepted',return_value=True), \
             patch.object(library,'original_released') as released, \
             patch.object(library,'library_destination') as make:
            r=library.sync_library(self.store,cfg,{})
            self.assertEqual(r['j']['status'],'skipped_qa_not_passed');self.assertEqual(r['j']['formats'],['square'])
            released.assert_not_called();make.assert_not_called()
            self.assertEqual(library.summary(None,j)['status'],'not_eligible_qa_not_passed')
            failed['qa']={'status':'passed','sha256':'h','context':'ctx'}
            self.assertTrue(library.qa_passed(j,failed))

    def test_flat_library_has_one_folder_and_self_identifying_files(self):
        j={'date':'2026-09-28','slot':'morning','celebrity':{'claim_verified':True,'person':'Pierre Niney'},'evidence':{'product_name':'Dior Bois d’Argent'}}
        a={'path':'outputs/card.png','export_profile':'story'}
        self.assertEqual(library.filename(j,a),'Pierre Niney - Dior Bois d’Argent - 2026-09-28 - Morning - Story - 9x16.png')
        with patch.object(desktop,'config_paths',return_value=(self.parent,self.root/'schedule.xlsm')), \
             patch.object(library,'ensure_folder',return_value=(self.parent/'Celebrities','library-id')) as folders:
            self.assertEqual(library.library_destination(self.store,j,{}),(self.parent/'Celebrities','library-id'))
            folders.assert_called_once_with(self.store,self.parent,dd.ROOT_ID,'Celebrities',False)

    def test_accepted_campaign_card_uses_same_archive_route_without_second_claim_gate(self):
        j={'celebrity':{'claim_verified':False,'person':'John David Washington'},
           'evidence':{'product_name':'Tom Ford Bois Pacifique'}}
        with patch.object(desktop,'config_paths',return_value=(self.parent,self.root/'schedule.xlsm')), \
             patch.object(library,'ensure_folder',return_value=(self.parent/'Celebrities','library-id')):
            self.assertEqual(library.library_destination(self.store,j,{}),
                             (self.parent/'Celebrities','library-id'))
            j['celebrity']['person']=''
            with self.assertRaisesRegex(ValueError,'Missing'):
                library.library_destination(self.store,j,{})


if __name__=='__main__':unittest.main()

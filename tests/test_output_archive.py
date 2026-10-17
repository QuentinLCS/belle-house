import hashlib
import json
import sqlite3
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import desktop_delivery as desktop
import output_archive as archive
from dashboard import Store


class ArchiveTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(); self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name).resolve(); self.store = Store(self.root)
        self.job = '2026-10-01-morning'
        self.tree = self.root / 'outputs' / self.job
        self.tree.mkdir(parents=True)
        from PIL import Image
        Image.new('RGB', (12, 16), 'red').save(self.tree / 'export.png')
        (self.tree / 'masters').mkdir()
        (self.tree / 'masters' / 'prompt.json').write_text('{"retained":true}')
        (self.root / 'config').mkdir()
        (self.root / 'config/workflow.json').write_text('{}')
        (self.root / 'data/queue.json').write_text(json.dumps({'jobs': [{'id': self.job}]}))
        self.parent = self.root / 'drive' / 'Output Archives'; self.parent.mkdir(parents=True)
        self.asset = {'asset_id': 'a', 'role': 'hero', 'export_profile': 'feed',
                      'path': f'outputs/{self.job}/export.png',
                      'file': self.store.asset(f'outputs/{self.job}/export.png')}
        self.snapshot = {'id': self.job, 'delivery_files': [self.asset], 'assets': [self.asset],
                         'delivery_assets': [self.asset], 'required_roles': ['hero'], 'photo_set_complete': True,
                         'delivery': {'status': 'uploaded'}, 'review_signature': 'retained',
                         'can_approve': True, 'delivery_ready': True, 'pending_events': []}
        with self.store.connect() as c:
            desktop.init(c)
            c.execute('INSERT INTO desktop_transfers VALUES(?,?,?,?,?,?,?,?)',
                      ('t', self.job, desktop.dd.asset_slot(self.asset), self.asset['file']['sha256'],
                       'retained', 'cloud_verified', '{}', desktop.dd.stamp()))
            c.execute('INSERT INTO desktop_slots VALUES(?,?,?)',
                      (self.job, desktop.dd.asset_slot(self.asset), 't'))
        body={'job':self.job,'slot':desktop.dd.asset_slot(self.asset),'signature':'retained',
              'source':str((self.root/self.asset['path']).resolve()),'sha256':self.asset['file']['sha256'],
              'remote_id':'final-file','parent_id':'parent','destination':str(self.parent/'final.png'),
              'cloud_readback':{'checked_at':'2026-10-06T00:00:00Z','metadata':{'id':'final-file'}}}
        with self.store.connect() as c:c.execute("UPDATE desktop_transfers SET body=? WHERE id='t'",(json.dumps(body),))
        self.addCleanup(patch.stopall)
        patch.object(self.store,'decorate',side_effect=lambda *args,**kwargs:archive.archived_view(self.store,args[1]) or self.snapshot).start()
        patch.object(archive, 'active_files', return_value=set()).start()
        patch.object(desktop, 'drive_id', side_effect=lambda p: 'parent' if Path(p) == self.parent else 'zip-id').start()

    def package(self):
        return archive.package(self.store, self.snapshot, self.parent, 'parent')

    def verified(self):
        r = self.package(); p = Path(r['destination'])
        metadata = {'id': 'zip-id', 'name': p.name, 'parents': ['parent'], 'size': p.stat().st_size,
                    'md5Checksum': hashlib.md5(p.read_bytes()).hexdigest()}
        archive.verify(self.store, self.job, metadata)
        return archive.record(self.store, self.job)

    def test_complete_tree_stays_local_until_cloud_bytes_verified(self):
        r = self.package()
        self.assertTrue(self.tree.exists())
        self.assertEqual(r['status'], 'awaiting_cloud_verification')
        with zipfile.ZipFile(r['destination']) as z:
            self.assertIn(f'outputs/{self.job}/masters/prompt.json', z.namelist())
        self.assertFalse(list(self.root.glob('*.zip')))
        self.assertEqual(archive.cleanup(self.store, self.job)['status'], 'awaiting_cloud_verification')

    def test_verified_archive_removes_all_local_outputs_and_restores_exactly(self):
        before = {str(p.relative_to(self.root)): p.read_bytes() for p in self.tree.rglob('*') if p.is_file()}
        r = self.verified(); archive.cleanup(self.store, self.job)
        self.assertFalse(self.tree.exists()); self.assertTrue(Path(r['destination']).exists())
        self.assertEqual(archive.cleanup(self.store, self.job)['status'], 'removed')
        archive.restore(self.store, self.job)
        self.assertEqual(before, {str(p.relative_to(self.root)): p.read_bytes() for p in self.tree.rglob('*') if p.is_file()})
        self.assertEqual(archive.record(self.store, self.job)['status'], 'restored_for_rework')

    def test_metadata_without_remote_checksum_never_authorizes_delete(self):
        r = self.package()
        with self.assertRaises(ValueError):
            archive.verify(self.store, self.job, {'id': 'zip-id', 'name': Path(r['destination']).name,
                'parents': ['parent'], 'size': r['bytes']})
        self.assertTrue(self.tree.exists())

    def test_wrong_cloud_identity_checksum_and_error_are_rejected(self):
        r = self.package(); good = {'id': 'zip-id', 'name': Path(r['destination']).name,
            'parents': ['parent'], 'size': r['bytes'], 'md5Checksum': r['md5']}
        for change in [{'id': 'other'}, {'parents': ['other']}, {'size': 1},
                       {'md5Checksum': '0'*32}, {'trashed': True}, {'isError': True}]:
            with self.subTest(change=change), self.assertRaises(ValueError):
                archive.verify(self.store, self.job, {**good, **change})
        self.assertTrue(self.tree.exists())

    def test_changed_added_removed_local_member_holds_entire_tree(self):
        self.verified(); (self.tree / 'new.txt').write_text('new revision')
        with self.assertRaises(ValueError): archive.cleanup(self.store, self.job)
        self.assertTrue((self.tree / 'export.png').exists())

    def test_job_feedback_changed_after_package_holds_cleanup(self):
        self.verified()
        (self.root / 'data/state/reviews').mkdir()
        (self.root / f'data/state/reviews/{self.job}.json').write_text('{"new":true}')
        with self.assertRaises(ValueError): archive.cleanup(self.store, self.job)
        self.assertTrue(self.tree.exists())

    def test_unsafe_symlink_or_hardlink_never_packaged(self):
        (self.tree / 'escape').symlink_to(self.root / 'config')
        with self.assertRaises(ValueError): self.package()
        self.assertFalse(list(self.parent.glob('*.zip')))

    def test_active_files_hold_entire_archive(self):
        with patch.object(archive, 'active_files', return_value={str(self.tree / 'export.png')}):
            with self.assertRaises(ValueError): self.package()

    def test_pending_partial_and_library_handoff_are_not_complete(self):
        for change in [{'delivery_partial': True}, {'delivery_pending_roles': ['video']},
                       {'pending_events': ['feedback']}, {'required_roles':['hero','celebrity']}, {'required_roles':['hero','video']}]:
            with self.subTest(change=change), self.assertRaises(ValueError):
                archive.package(self.store, {**self.snapshot, **change}, self.parent, 'parent')
        with self.store.connect() as c:
            c.execute("UPDATE desktop_transfers SET status='handed_to_drive'")
        with self.assertRaises(ValueError): self.package()

    def test_celebrity_guidance_is_not_a_pending_deliverable(self):
        snapshot = {**self.snapshot, 'required_roles': ['hero'],
                    'celebrity_pending': 'Create and pick the additional celebrity image.'}
        result = archive.package(self.store, snapshot, self.parent, 'parent')
        self.assertEqual(result['status'], 'awaiting_cloud_verification')

    def test_story_selected_source_can_expand_into_photo_story_format(self):
        snapshot = {**self.snapshot, 'required_roles': ['hero', 'story'],
                    'delivery_assets': [self.asset, {**self.asset, 'role': 'story'}]}
        result = archive.package(self.store, snapshot, self.parent, 'parent')
        self.assertEqual(result['status'], 'awaiting_cloud_verification')

    def test_job_cleanup_records_an_outside_dependency_seen_only_by_the_last_refresh(self):
        import reusable_inputs
        from unittest.mock import patch
        art=self.root/'outputs/library/art.png';art.parent.mkdir(parents=True);art.write_bytes(b'reusable artwork')
        real=reusable_inputs.refresh
        def late(root,index,**k):  # a spec in the job's tree gained the declaration after discovery
            fresh=real(root,index,**k)
            fresh[str(art)]={'sha256':set(),'declared_by':[{'source':str(self.tree/'notes-spec.json'),'field':'layers[].notes[].png'}]}
            return fresh
        with patch.object(reusable_inputs,'refresh',side_effect=late):
            result=archive.cleanup_delivered_outputs(self.store)
        self.assertEqual(result['jobs'][0]['status'],'removed');self.assertFalse(self.tree.exists())
        self.assertIn(str(art),reusable_inputs.discover(self.root))

    def test_rewritten_job_cleanup_record_keeps_the_outside_inputs_it_carried(self):
        import reusable_inputs
        art=self.root/'outputs/library/art.png';art.parent.mkdir(parents=True);art.write_bytes(b'reusable artwork')
        carried={'path':'outputs/library/art.png','sha256':None,'declared_by':[{'source':'gone','field':'layers[].notes[].png'}]}
        real=archive.retained_inputs
        def prior_then_real(store,record_job,roots,protected,index):  # the record being replaced carried the art
            archive.save(store,{'job':record_job,'retained_library_inputs':[carried]})
            return real(store,record_job,roots,protected,index)
        from unittest.mock import patch
        with patch.object(archive,'retained_inputs',side_effect=prior_then_real):
            result=archive.cleanup_delivered_outputs(self.store)
        self.assertEqual(result['jobs'][0]['status'],'removed')
        self.assertIn(str(art),reusable_inputs.discover(self.root))

    def test_final_only_cleanup_removes_masters_without_creating_archive(self):
        result = archive.cleanup_delivered_outputs(self.store)
        self.assertFalse(self.tree.exists())
        self.assertEqual(result['jobs'][0]['status'], 'removed')
        self.assertFalse(list(self.parent.iterdir()))

    def test_worker_library_scan_accepts_retained_delivery_history(self):
        archive.cleanup_delivered_outputs(self.store)
        history=archive.archived_view(self.store,{'id':self.job})
        import celebrity_library
        with patch.object(self.store,'state',return_value={'jobs':[history]}):
            result=celebrity_library.sync_library(self.store,{'desktop_delivery':{'celebrity_library':{'enabled':True}}},{},dry_run=True)
        self.assertEqual(result,{})

    def test_final_only_cleanup_preserves_unverified_job(self):
        with self.store.connect() as c:c.execute("UPDATE desktop_transfers SET status='handed_to_drive'")
        archive.cleanup_delivered_outputs(self.store)
        self.assertTrue(self.tree.exists())

    def test_final_cleanup_finds_numbered_proposals_from_exact_source_job(self):
        folder=self.root/'outputs/logo-rollout-r77/ordinary-proposals-r1/0001'
        folder.mkdir(parents=True)
        (folder/'historical-export-entry.json').write_text(json.dumps({'source':str(self.tree/'master.png')}))
        (folder/'trial.png').write_bytes(b'obsolete trial')
        archive.cleanup_delivered_outputs(self.store)
        self.assertFalse(folder.exists())

    def test_numbered_proposal_with_two_job_owners_is_preserved(self):
        folder=self.root/'outputs/logo-rollout-r77/ordinary-proposals-r1/0001'
        folder.mkdir(parents=True)
        (folder/'historical-export-entry.json').write_text(json.dumps({'source':str(self.tree/'master.png'),
            'overlay':{'path':str(self.root/'outputs/2026-10-15-morning/overlay.png')}}))
        archive.cleanup_delivered_outputs(self.store)
        self.assertTrue(folder.exists())

    def test_newly_discovered_outputs_are_removed_after_prior_cleanup(self):
        archive.cleanup_delivered_outputs(self.store)
        folder=self.root/'outputs/logo-rollout-r81'/self.job;folder.mkdir(parents=True)
        (folder/'trial.png').write_bytes(b'obsolete')
        archive.cleanup_delivered_outputs(self.store)
        self.assertFalse(folder.exists())

    def fresh_cleanup_revision(self):
        from PIL import Image
        self.tree.mkdir(parents=True,exist_ok=True)
        Image.new('RGB',(12,16),'blue').save(self.tree/'export.png')
        Image.new('RGB',(12,16),'green').save(self.tree/'extra.png')
        (self.tree/'active-master.txt').write_text('fresh undelivered production')
        assets=[]
        for name,role in [('export.png','hero'),('extra.png','extra')]:
            rel=f'outputs/{self.job}/{name}'
            assets.append({'asset_id':role,'role':role,'export_profile':'feed','path':rel,'file':self.store.asset(rel)})
        self.snapshot={**self.snapshot,'assets':assets,'delivery_assets':assets,'delivery_files':assets,
                       'review_signature':'fresh-review','required_roles':['hero','extra'],'photo_set_complete':True}
        review=self.root/'data/state/reviews'/f'{self.job}.json';review.parent.mkdir(parents=True,exist_ok=True)
        review.write_text(json.dumps({'product_name':'Fresh exact product','assets':assets}))
        return assets

    def add_cleanup_transfer(self,asset,token,signature='fresh-review',status='cloud_verified'):
        slot=desktop.dd.asset_slot(asset)
        body={'job':self.job,'slot':slot,'signature':signature,'sha256':asset['file']['sha256'],
              'source':str(self.root/asset['path']),'remote_id':'remote-'+slot,'parent_id':'verified-parent',
              'destination':str(self.root/'drive'/('final-'+token+'.png')),
              'cloud_readback':{'checked_at':'2026-10-06T00:00:00Z','metadata':{'id':'remote-'+slot}}}
        with self.store.connect() as c:
            c.execute('INSERT INTO desktop_transfers VALUES(?,?,?,?,?,?,?,?)',
                      (token,self.job,slot,asset['file']['sha256'],signature,status,json.dumps(body),desktop.dd.stamp()))
            c.execute('INSERT OR REPLACE INTO desktop_slots VALUES(?,?,?)',(self.job,slot,token))

    def test_partial_new_transfer_cannot_remove_new_individual_or_shared_work(self):
        archive.cleanup_delivered_outputs(self.store)
        old_journal=archive.journal(self.store,self.job).read_bytes()
        assets=self.fresh_cleanup_revision()
        self.add_cleanup_transfer(assets[1],'old-extra',signature='old-review')
        self.add_cleanup_transfer(assets[0],'one-new')
        shared=self.root/'outputs/fresh-shared-batch';shared.mkdir()
        (shared/'plan.json').write_text(json.dumps({'job':self.job}))
        (shared/'active-render.txt').write_text('must stay until the complete new set is verified')
        result=archive.cleanup_delivered_outputs(self.store)
        self.assertTrue(self.tree.exists());self.assertTrue(shared.exists())
        self.assertTrue(result['holds']);self.assertEqual(result['jobs'],[])
        self.assertEqual(archive.journal(self.store,self.job).read_bytes(),old_journal)
        self.assertTrue(any('signature' in h['reason'] for h in result['holds']))

    def test_complete_new_signature_exact_set_can_cleanup_and_retains_old_journal(self):
        archive.cleanup_delivered_outputs(self.store)
        old_journal=archive.journal(self.store,self.job).read_bytes()
        assets=self.fresh_cleanup_revision()
        for index,asset in enumerate(assets):self.add_cleanup_transfer(asset,'all-new-'+str(index))
        shared=self.root/'outputs/fresh-shared-batch';shared.mkdir()
        (shared/'batch.json').write_text(json.dumps({'job':self.job}))
        (shared/'obsolete-trial.txt').write_text('discard after complete current set proof')
        result=archive.cleanup_delivered_outputs(self.store)
        self.assertFalse(self.tree.exists());self.assertFalse(shared.exists());self.assertEqual(result['status'],'complete')
        r=archive.record(self.store,self.job)
        self.assertEqual(r['cleanup_binding']['review_signature'],'fresh-review')
        self.assertEqual(len(r['cleanup_binding']['expected_files']),2)
        history=archive.journal(self.store,self.job).parent/'history'
        self.assertIn(old_journal,[p.read_bytes() for p in history.glob('*.json')])
        self.assertFalse(list(self.root.rglob('*.zip')))

    def test_missing_required_role_deferred_or_unverified_current_set_stays(self):
        assets=self.fresh_cleanup_revision()
        for index,asset in enumerate(assets):self.add_cleanup_transfer(asset,'fresh-'+str(index))
        for changes in [{'photo_set_complete':False},{'delivery_partial':True},
                        {'delivery_pending_roles':['notes']},{'missing_scent_card_variants':[{'asset_id':'missing'}]},
                        {'pending_events':1},{'required_roles':['hero','extra','notes']},
                        {'delivery_blockers':['Missing required second card layout']},
                        {'delivery_holds':['Unresolved current source identity']}]:
            before=dict(self.snapshot);self.snapshot.update(changes)
            archive.cleanup_delivered_outputs(self.store);self.assertTrue(self.tree.exists())
            self.snapshot=before
        with self.store.connect() as c:c.execute("UPDATE desktop_transfers SET status='handed_to_drive' WHERE id='fresh-1'")
        archive.cleanup_delivered_outputs(self.store);self.assertTrue(self.tree.exists())

    def test_old_signature_same_bytes_and_wrong_source_hash_cannot_authorize_cleanup(self):
        assets=self.fresh_cleanup_revision()
        for index,asset in enumerate(assets):self.add_cleanup_transfer(asset,'fresh-'+str(index),signature='old-review')
        archive.cleanup_delivered_outputs(self.store);self.assertTrue(self.tree.exists())
        with self.store.connect() as c:
            for row in c.execute("SELECT * FROM desktop_transfers WHERE id LIKE 'fresh-%'").fetchall():
                body=json.loads(row['body']);body['signature']='fresh-review'
                c.execute('UPDATE desktop_transfers SET signature=?,body=? WHERE id=?',('fresh-review',json.dumps(body),row['id']))
            c.execute("UPDATE desktop_transfers SET sha256=? WHERE id='fresh-1'",('0'*64,))
        archive.cleanup_delivered_outputs(self.store);self.assertTrue(self.tree.exists())

    def test_missing_cloud_receipt_and_late_review_change_hold_before_delete(self):
        assets=self.fresh_cleanup_revision()
        for index,asset in enumerate(assets):self.add_cleanup_transfer(asset,'fresh-'+str(index))
        with self.store.connect() as c:
            row=c.execute("SELECT body FROM desktop_transfers WHERE id='fresh-1'").fetchone();body=json.loads(row[0]);body.pop('cloud_readback')
            c.execute("UPDATE desktop_transfers SET body=? WHERE id='fresh-1'",(json.dumps(body),))
        archive.cleanup_delivered_outputs(self.store);self.assertTrue(self.tree.exists())
        self.add_cleanup_transfer(assets[1],'proper-cloud')
        real=archive.assert_cleanup_binding_current
        def changed(store,job,binding):
            p=self.root/'data/state/reviews'/f'{job}.json';review=json.loads(p.read_text());review['new_work']='started before deletion';p.write_text(json.dumps(review))
            return real(store,job,binding)
        with patch.object(archive,'assert_cleanup_binding_current',side_effect=changed):
            archive.cleanup_delivered_outputs(self.store)
        self.assertTrue(self.tree.exists())

    def test_stale_initial_queue_or_configuration_cannot_form_cleanup_proof(self):
        assets=self.fresh_cleanup_revision()
        for index,asset in enumerate(assets):self.add_cleanup_transfer(asset,'fresh-'+str(index))
        with self.store.connect() as c:
            rows=c.execute('SELECT t.* FROM desktop_slots s JOIN desktop_transfers t ON s.transfer_id=t.id').fetchall()
        queue,cfg=self.store.inputs()
        wrong=dict(queue['jobs'][0]);wrong['brief_revision']='stale-source'
        with self.assertRaisesRegex(ValueError,'source row changed'):
            archive.current_cleanup_binding(self.store,self.job,rows,cfg,wrong)
        with self.assertRaisesRegex(ValueError,'configuration changed'):
            archive.current_cleanup_binding(self.store,self.job,rows,{'not':'current'},queue['jobs'][0])
        self.assertTrue(self.tree.exists())

    def test_actual_store_signature_changed_review_rejects_old_cloud_receipts(self):
        assets=self.fresh_cleanup_revision()
        raw={'id':self.job,'date':'2026-10-01','brief_revision':'current-source-v2'}
        (self.root/'data/queue.json').write_text(json.dumps({'jobs':[raw]}))
        def real_signature_view(c,job,cfg,routes):
            from folder_names import resolve_route
            signature=self.store.signature(job,self.store.evidence(job['id']),self.store.decision(c,job['id']),resolve_route(routes,job,cfg))
            return {**self.snapshot,'review_signature':signature}
        with patch.object(self.store,'decorate',side_effect=real_signature_view):
            with self.store.connect() as c:current=real_signature_view(c,raw,{}, {})
            for index,asset in enumerate(assets):self.add_cleanup_transfer(asset,'signed-'+str(index),signature=current['review_signature'])
            with self.store.connect() as c:
                rows=c.execute('SELECT t.* FROM desktop_slots s JOIN desktop_transfers t ON s.transfer_id=t.id').fetchall()
            proof=archive.current_cleanup_binding(self.store,self.job,rows)
            self.assertEqual(proof['review_signature'],current['review_signature'])
            review=self.root/'data/state/reviews'/f'{self.job}.json';ev=json.loads(review.read_text());ev['product_name']='Another exact current product';review.write_text(json.dumps(ev))
            with self.assertRaisesRegex(ValueError,'signature'):
                archive.current_cleanup_binding(self.store,self.job,rows)
            self.assertTrue(self.tree.exists())

    def test_new_unselected_render_created_during_current_proof_is_preserved(self):
        assets=self.fresh_cleanup_revision()
        for index,asset in enumerate(assets):self.add_cleanup_transfer(asset,'signed-'+str(index))
        real=archive.current_cleanup_binding
        def render_during_proof(*args,**kwargs):
            binding=real(*args,**kwargs)
            (self.tree/'new-unselected-master.png').write_bytes(b'new active work after complete-set proof')
            return binding
        with patch.object(archive,'current_cleanup_binding',side_effect=render_during_proof):
            result=archive.cleanup_delivered_outputs(self.store)
        self.assertTrue((self.tree/'new-unselected-master.png').exists())
        self.assertTrue(any('member set changed' in h['reason'] for h in result['holds']))

    def test_cached_individual_proof_cannot_delete_new_shared_render(self):
        assets=self.fresh_cleanup_revision()
        for index,asset in enumerate(assets):self.add_cleanup_transfer(asset,'signed-'+str(index))
        shared=self.root/'outputs/shared-current';shared.mkdir()
        (shared/'batch.json').write_text(json.dumps({'job':self.job}))
        real=archive.save
        def new_shared_after_individual_cleanup(store,r):
            result=real(store,r)
            if r['job']==self.job and r['status']=='removed':
                (shared/'new-active-master.png').write_bytes(b'new shared work after individual delivery proof')
            return result
        with patch.object(archive,'save',side_effect=new_shared_after_individual_cleanup):
            result=archive.cleanup_delivered_outputs(self.store)
        self.assertFalse(self.tree.exists())
        self.assertTrue((shared/'new-active-master.png').exists())
        self.assertTrue(any('New shared output' in h['reason'] for h in result['holds']))

    def test_verified_replacement_backup_is_removed_immediately(self):
        folder=self.root/'data/state/desktop-staging/t';folder.mkdir(parents=True)
        (folder/'previous-content').write_bytes(b'old discarded render')
        desktop.prune_staging(self.store,14)
        self.assertFalse(folder.exists())

    def test_open_replacement_backup_is_preserved_until_reader_closes(self):
        folder=self.root/'data/state/desktop-staging/t';folder.mkdir(parents=True)
        backup=folder/'previous-content';backup.write_bytes(b'open reviewed image')
        with patch.object(archive,'active_files',return_value={str(backup)}):desktop.prune_staging(self.store,14)
        self.assertTrue(backup.exists())
        desktop.prune_staging(self.store,14);self.assertFalse(folder.exists())

    def test_superseded_backup_is_removed_only_after_current_replacement_verified(self):
        with self.store.connect() as c:
            c.execute("UPDATE desktop_transfers SET body=?",(json.dumps({'remote_id':'same-file'}),))
            c.execute('INSERT INTO desktop_transfers VALUES(?,?,?,?,?,?,?,?)',('older',self.job,'old','hash','sig','handed_to_drive',json.dumps({'remote_id':'same-file'}),'now'))
        folder=self.root/'data/state/desktop-staging/older';folder.mkdir(parents=True)
        (folder/'previous-content').write_bytes(b'obsolete backup')
        with self.store.connect() as c:c.execute("UPDATE desktop_transfers SET status='handed_to_drive' WHERE id='t'")
        desktop.prune_staging(self.store,14);self.assertTrue(folder.exists())
        with self.store.connect() as c:c.execute("UPDATE desktop_transfers SET status='cloud_verified' WHERE id='t'")
        desktop.prune_staging(self.store,14);self.assertFalse(folder.exists())

    def test_final_cleanup_finds_search_trials_from_result_provenance(self):
        folder=self.root/'outputs/logo-rollout-r77/remaining-card-search-r2/0001';folder.mkdir(parents=True)
        (folder/'result.json').write_text(json.dumps({'job':self.job,'original_source':str(self.tree/'master.png')}))
        (folder/'trial.png').write_bytes(b'discarded trial')
        archive.cleanup_delivered_outputs(self.store);self.assertFalse(folder.exists())

    def test_revision_numbered_card_folder_uses_job_and_ignores_asset_ids(self):
        folder=self.root/'outputs/logo-rollout-r81/cards/941-r1';folder.mkdir(parents=True)
        (folder/'r81-proof.json').write_text(json.dumps({'job':self.job,'original_asset':{'id':self.job+'-notes-square'},'source':str(self.tree/'master.png')}))
        (folder/'square.png').write_bytes(b'obsolete card')
        archive.cleanup_delivered_outputs(self.store);self.assertFalse(folder.exists())

    def test_shared_logo_batch_is_discarded_after_every_referenced_job_delivered(self):
        folder=self.root/'outputs/logo-rollout-r77';folder.mkdir()
        (folder/'batch.json').write_text(json.dumps({'job':self.job,'source':str(self.tree/'master.png')}))
        (folder/'contact-sheet.png').write_bytes(b'obsolete shared trial sheet')
        archive.cleanup_delivered_outputs(self.store);self.assertFalse(folder.exists())

    def test_two_batches_sharing_an_outside_input_keep_it_declared_after_one_run(self):
        import reusable_inputs
        art=self.root/'outputs/library/art.png';art.parent.mkdir(parents=True);art.write_bytes(b'reusable artwork')
        for name in ('logo-rollout-r77','scent-completeness-r79'):
            folder=self.root/'outputs'/name;folder.mkdir()
            (folder/'batch.json').write_text(json.dumps({'job':self.job}))
            (folder/'notes-spec.json').write_text(json.dumps({'layers':[{'notes':[{'png':'outputs/library/art.png'}]}]}))
            (folder/'contact-sheet.png').write_bytes(b'obsolete shared sheet')
        self.assertIn(str(art),reusable_inputs.discover(self.root))  # declared by both batches
        archive.cleanup_delivered_outputs(self.store)
        self.assertFalse((self.root/'outputs/logo-rollout-r77').exists() or (self.root/'outputs/scent-completeness-r79').exists())
        self.assertTrue(art.exists());self.assertIn(str(art),reusable_inputs.discover(self.root))  # still protected afterwards

    def test_outside_dependency_seen_only_by_the_last_refresh_is_recorded(self):
        import reusable_inputs
        from unittest.mock import patch
        art=self.root/'outputs/library/art.png';art.parent.mkdir(parents=True);art.write_bytes(b'reusable artwork')
        folder=self.root/'outputs/logo-rollout-r77';folder.mkdir()
        (folder/'batch.json').write_text(json.dumps({'job':self.job}))
        (folder/'contact-sheet.png').write_bytes(b'obsolete shared sheet')
        real=reusable_inputs.refresh
        def late(root,index,**k):  # the batch's spec gained the declaration after discovery
            fresh=real(root,index,**k)
            fresh[str(art)]={'sha256':set(),'declared_by':[{'source':str(folder/'notes-spec.json'),'field':'layers[].notes[].png'}]}
            return fresh
        with patch.object(reusable_inputs,'refresh',side_effect=late):
            archive.cleanup_delivered_outputs(self.store)
        self.assertFalse(folder.exists())
        self.assertIn(str(art),reusable_inputs.discover(self.root))  # carried by the cleanup record

    def test_rewritten_cleanup_record_keeps_the_outside_inputs_it_carried(self):
        import reusable_inputs
        art=self.root/'outputs/library/art.png';art.parent.mkdir(parents=True);art.write_bytes(b'reusable artwork')
        prior={'job':'cleanup-batch:logo-rollout-r77','retained_library_inputs':[{'path':'outputs/library/art.png','sha256':None,
               'declared_by':[{'source':'gone','field':'layers[].notes[].png'}]}]}
        archive.save(self.store,prior)  # its declaring spec was deleted by that earlier cleanup
        folder=self.root/'outputs/logo-rollout-r77';folder.mkdir()
        (folder/'batch.json').write_text(json.dumps({'job':self.job}))
        (folder/'contact-sheet.png').write_bytes(b'obsolete shared sheet')
        archive.cleanup_delivered_outputs(self.store)
        self.assertFalse(folder.exists())
        self.assertIn(str(art),reusable_inputs.discover(self.root))

    def test_shared_logo_batch_with_undelivered_owner_is_preserved(self):
        folder=self.root/'outputs/logo-rollout-r77';folder.mkdir()
        (folder/'batch.json').write_text(json.dumps({'jobs':[{'job':self.job},{'job':'2026-10-20-morning'}]}))
        archive.cleanup_delivered_outputs(self.store);self.assertTrue(folder.exists())

    def test_shared_historical_batch_cleanup_does_not_depend_on_rollout_name(self):
        folder=self.root/'outputs/scent-completeness-r79';folder.mkdir()
        (folder/'batch.json').write_text(json.dumps({'job':self.job}))
        (folder/'contact-sheet.png').write_bytes(b'obsolete shared sheet')
        archive.cleanup_delivered_outputs(self.store);self.assertFalse(folder.exists())

    def test_review_update_does_not_retain_older_delivered_batch_copies(self):
        folder=self.root/'outputs/old-shared-batch';folder.mkdir()
        (folder/'batch.json').write_text(json.dumps({'job':self.job}))
        (folder/'old.png').write_bytes(b'delivered trial')
        with patch.object(archive,'cleanup_shared_batches',return_value=([],[])):archive.cleanup_delivered_outputs(self.store)
        review=self.root/f'data/state/reviews/{self.job}.json';review.parent.mkdir(parents=True,exist_ok=True)
        review.write_text('{"new_qa":true}')
        archive.cleanup_delivered_outputs(self.store);self.assertFalse(folder.exists())

    def test_new_render_after_review_update_is_preserved(self):
        folder=self.root/'outputs/old-shared-batch';folder.mkdir()
        (folder/'batch.json').write_text(json.dumps({'job':self.job}))
        with patch.object(archive,'cleanup_shared_batches',return_value=([],[])):archive.cleanup_delivered_outputs(self.store)
        review=self.root/f'data/state/reviews/{self.job}.json';review.parent.mkdir(parents=True,exist_ok=True)
        review.write_text('{"new_qa":true}');(folder/'new-master.png').write_bytes(b'new work')
        archive.cleanup_delivered_outputs(self.store);self.assertTrue((folder/'new-master.png').exists())

    def test_released_collection_copy_binds_all_five_delivered_elements(self):
        elements=('metal','wood','water','fire','earth');assets=[];plans={};ledger=[]
        with self.store.connect() as c:c.execute('DELETE FROM desktop_slots')
        for element in elements:
            asset={**self.asset,'asset_id':element,'role':'collection-'+element,'export_profile':'square','sha256':self.asset['file']['sha256']}
            assets.append(asset);self.add_cleanup_transfer(asset,'collection-'+element,signature='collection-review')
            plans[element]={'id':'plan-'+element,'sha256':asset['sha256']}
            ledger.append({'id':'plan-'+element,'status':'released','category':'element-'+element,'exports':[{'path':asset['path'],'sha256':asset['sha256'],'profile':'square'}]})
        (self.root/'data/queue.json').write_text(json.dumps({'jobs':[{'id':self.job,'brief_revision':'source'}]}))
        (self.root/'data/state/reviews').mkdir(exist_ok=True)
        (self.root/f'data/state/reviews/{self.job}.json').write_text(json.dumps({'assets':assets,'collection_reuse':{'kind':'five-elements','source_revision':'source','plans':plans}}))
        (self.root/'data/state/category-roundups.json').write_text(json.dumps({'plans':ledger}))
        (self.root/'config/workflow.json').write_text(json.dumps({'category_roundups':{'ledger':'data/state/category-roundups.json'}}))
        with self.store.connect() as c:rows=c.execute('SELECT t.* FROM desktop_slots s JOIN desktop_transfers t ON t.id=s.transfer_id').fetchall()
        binding=archive.input_library_binding(self.store,self.job,rows)
        self.assertIsNotNone(binding);self.assertEqual(len(binding['expected_files']),5)
        plans.pop('earth')
        (self.root/f'data/state/reviews/{self.job}.json').write_text(json.dumps({'assets':assets,'collection_reuse':{'kind':'five-elements','source_revision':'source','plans':plans}}))
        self.assertIsNone(archive.input_library_binding(self.store,self.job,rows))

    def test_future_render_batch_without_delivery_receipts_is_preserved(self):
        folder=self.root/'outputs/fifth-studio-r80/2026-10-20-morning';folder.mkdir(parents=True)
        (folder/'manifest.json').write_text(json.dumps({'job':'2026-10-20-morning'}))
        (folder/'master.png').write_bytes(b'undelivered master')
        archive.cleanup_delivered_outputs(self.store);self.assertTrue((folder/'master.png').exists())

    def test_historical_prefixed_delivery_folder_is_owned_by_exact_job(self):
        folder=self.root/'outputs/logo-rollout-r81/celebrity-nomination'/('02-historical-'+self.job);folder.mkdir(parents=True)
        (folder/'export.png').write_bytes((self.tree/'export.png').read_bytes())
        with self.store.connect() as c:
            body=json.loads(c.execute("SELECT body FROM desktop_transfers WHERE id='t'").fetchone()[0]);body['source']=str(folder/'export.png')
            c.execute('UPDATE desktop_transfers SET body=?',(json.dumps(body),))
        self.asset['path']=str((folder/'export.png').relative_to(self.root));self.asset['file']=self.store.asset(self.asset['path'])
        archive.cleanup_delivered_outputs(self.store);self.assertFalse(folder.exists())

    def test_receipt_binds_unnamed_photos_directory_to_delivered_job(self):
        folder=self.root/'outputs/logo-rollout-r77/special-advisory/photos';folder.mkdir(parents=True)
        (folder/'export.png').write_bytes((self.tree/'export.png').read_bytes())
        with self.store.connect() as c:
            body=json.loads(c.execute("SELECT body FROM desktop_transfers WHERE id='t'").fetchone()[0]);body['source']=str(folder/'export.png')
            c.execute('UPDATE desktop_transfers SET body=?',(json.dumps(body),))
        self.asset['path']=str((folder/'export.png').relative_to(self.root));self.asset['file']=self.store.asset(self.asset['path'])
        archive.cleanup_delivered_outputs(self.store);self.assertFalse(folder.exists())

    def test_final_cleanup_removes_dedicated_delivered_category_tree(self):
        folder=self.root/'outputs/category-tests/sweet';folder.mkdir(parents=True)
        (folder/'export.png').write_bytes((self.tree/'export.png').read_bytes())
        with self.store.connect() as c:
            body=json.loads(c.execute("SELECT body FROM desktop_transfers WHERE id='t'").fetchone()[0]);body['source']=str((folder/'export.png').resolve())
            c.execute("UPDATE desktop_transfers SET body=?",(json.dumps(body),))
        self.asset['path']=str((folder/'export.png').relative_to(self.root));self.asset['file']=self.store.asset(self.asset['path'])
        archive.cleanup_delivered_outputs(self.store);self.assertFalse(folder.exists())

    def test_category_receipt_cannot_adopt_unknown_nested_master(self):
        folder=self.root/'outputs/category-tests/demo';(folder/'binding/masters').mkdir(parents=True)
        (folder/'binding/export.png').write_bytes((self.tree/'export.png').read_bytes())
        (folder/'binding/masters/master.png').write_bytes(b'undelivered category master')
        with self.store.connect() as c:
            body=json.loads(c.execute("SELECT body FROM desktop_transfers WHERE id='t'").fetchone()[0]);body['source']=str((folder/'binding/export.png').resolve())
            c.execute("UPDATE desktop_transfers SET body=?",(json.dumps(body),))
        self.asset['path']=str((folder/'binding/export.png').relative_to(self.root));self.asset['file']=self.store.asset(self.asset['path'])
        r=archive.cleanup_delivered_outputs(self.store)
        self.assertTrue((folder/'binding/masters/master.png').exists());self.assertTrue((folder/'binding/export.png').exists())
        held=[h for h in r['holds'] if h.get('path')=='outputs/category-tests/demo']
        self.assertEqual(len(held),1);self.assertIn('binding/masters/master.png',held[0]['reason'])

    def test_category_tree_of_only_delivered_receipts_is_removed(self):
        folder=self.root/'outputs/category-roundups/sweet/binding';folder.mkdir(parents=True)
        (folder/'export.png').write_bytes((self.tree/'export.png').read_bytes())
        with self.store.connect() as c:
            body=json.loads(c.execute("SELECT body FROM desktop_transfers WHERE id='t'").fetchone()[0]);body['source']=str((folder/'export.png').resolve())
            c.execute("UPDATE desktop_transfers SET body=?",(json.dumps(body),))
        self.asset['path']=str((folder/'export.png').relative_to(self.root));self.asset['file']=self.store.asset(self.asset['path'])
        r=archive.cleanup_delivered_outputs(self.store)
        self.assertFalse((self.root/'outputs/category-roundups/sweet').exists())
        self.assertNotIn('outputs/category-roundups/sweet',[h.get('path') for h in r['holds']])

    def test_cloud_verification_uses_verified_same_id_rename(self):
        body={'job':self.job,'slot':desktop.dd.asset_slot(self.asset),'remote_id':'file','parent_id':'parent',
            'destination_name':'old.png','destination':str(self.parent/'old.png'),'sha256':self.asset['file']['sha256'],'bytes':10}
        from desktop_name_migration import init
        with self.store.connect() as c:
            init(c)
            c.execute("UPDATE desktop_transfers SET body=?,status='handed_to_drive'",(json.dumps(body),))
            op={'job':self.job,'asset_slot':body['slot'],'remote_id':'file','parent_id':'parent',
                'sha256':body['sha256'],'old_name':'old.png','new_name':'new.png'}
            c.execute('INSERT INTO desktop_name_migrations VALUES(?,?,?,?,?,?)',('rename','manifest','t','cloud_verified',json.dumps({'operation':op}),'now'))
        desktop.verify_cloud(self.store,'t',{'id':'file','name':'new.png','parents':['parent'],'size':10})
        with self.store.connect() as c:self.assertEqual(c.execute("SELECT status FROM desktop_transfers WHERE id='t'").fetchone()[0],'cloud_verified')

    def test_dry_run_writes_nothing(self):
        before = self.store.db.read_bytes()
        r = archive.package(self.store, self.snapshot, self.parent, 'parent', dry_run=True)
        self.assertEqual(r['status'], 'planned')
        self.assertEqual(before, self.store.db.read_bytes())
        self.assertFalse(list(self.parent.iterdir()))
        self.assertFalse((self.root / 'data/state/output-archives').exists())

    def test_archive_tamper_and_existing_target_prevent_restore(self):
        r = self.verified(); archive.cleanup(self.store, self.job)
        self.tree.mkdir(); (self.tree / 'new.txt').write_text('keep')
        with self.assertRaises(ValueError): archive.restore(self.store, self.job)
        self.assertEqual((self.tree / 'new.txt').read_text(), 'keep')
        import shutil
        shutil.rmtree(self.tree)
        with Path(r['destination']).open('ab') as f: f.write(b'tampered')
        with self.assertRaises(ValueError): archive.restore(self.store, self.job)
        self.assertFalse(self.tree.exists())

    def test_dashboard_identity_history_and_media_without_extraction(self):
        rel = self.asset['path']; before = self.store.asset(rel)
        self.verified(); archive.cleanup(self.store, self.job)
        with patch.object(archive, 'restore', side_effect=AssertionError('No implicit restore')):
            self.assertEqual(self.store.asset(rel), before)
            with self.store.connect() as c:
                view = self.store.decorate(c, {'id': self.job}, {}, {})
            self.assertEqual(view['review_signature'], 'retained')
            self.assertEqual(view['delivery']['status'], 'uploaded')
            self.assertFalse(view['can_approve'])
            self.assertEqual(archive.media(self.store, rel), archive.media(self.store, rel))
        self.assertFalse(self.tree.exists())

    def test_interrupted_quarantine_is_retained_then_resumed(self):
        self.verified()
        with patch.object(archive, 'remove_quarantine', side_effect=OSError('crash')):
            with self.assertRaises(OSError): archive.cleanup(self.store, self.job)
        r = archive.record(self.store, self.job)
        self.assertEqual(r['status'], 'removing')
        self.assertTrue(Path(r['quarantine']).exists())
        archive.cleanup(self.store, self.job)
        self.assertEqual(archive.record(self.store, self.job)['status'], 'removed')

    def test_archive_and_sources_changed_during_quarantine_are_not_deleted(self):
        self.verified(); original = archive.remove_quarantine
        def changed(store, r):
            p = Path(r['quarantine']) / 'outputs' / self.job / 'export.png'
            p.write_bytes(b'concurrent edit')
            return original(store, r)
        with patch.object(archive, 'remove_quarantine', side_effect=changed):
            with self.assertRaises(ValueError): archive.cleanup(self.store, self.job)
        r = archive.record(self.store, self.job)
        self.assertTrue(Path(r['quarantine']).exists())

    def test_cross_job_dependencies_prevent_removing_borrowed_sources(self):
        reviews = self.root / 'data/state/reviews'; reviews.mkdir()
        (reviews / 'other-job.json').write_text(json.dumps({'preview_path': self.asset['path']}))
        with self.assertRaises(ValueError): self.package()
        self.assertTrue(self.tree.exists())

    def test_retained_output_inventory_does_not_require_live_render_bytes(self):
        folder = self.root / 'outputs' / 'historical-audit'; folder.mkdir()
        (folder / 'inventory.json').write_text(json.dumps({'rows': [{'path': self.asset['path']}]}))
        self.assertEqual(self.package()['status'], 'awaiting_cloud_verification')

    def test_explicit_output_composition_plan_still_holds_borrowed_sources(self):
        folder = self.root / 'outputs' / 'other-production'; folder.mkdir()
        (folder / 'composition-plan.json').write_text(json.dumps({'source': self.asset['path']}))
        with self.assertRaises(ValueError): self.package()

    def test_job_directories_across_batch_rollouts_are_included(self):
        extra = self.root / 'outputs/rollout-r99' / ('001-' + self.job)
        extra.mkdir(parents=True); (extra / 'intermediate.txt').write_text('all outputs')
        r = self.package()
        self.assertIn(str((extra / 'intermediate.txt').relative_to(self.root)), r['members'])

    def test_numbered_logo_render_directory_uses_its_bound_job_receipt(self):
        extra = self.root / 'outputs/rollout' / '2033'; extra.mkdir(parents=True)
        (extra / 'logo-relocation.json').write_text(json.dumps({'revision': 'scent-card-logo-only-r77', 'job': self.job}))
        (extra / 'square.png').write_bytes(b'bound job output')
        self.assertIn('outputs/rollout/2033', archive.roots_for(self.store, self.job))
        (self.root/'outputs/other').mkdir()
        self.assertNotIn('outputs/rollout/2033', archive.roots_for(self.store, 'other'))
        self.assertIn('outputs/rollout/2033/square.png', self.package()['members'])

    def test_unrelated_drive_chain_changes_do_not_invalidate_archived_history(self):
        self.verified(); archive.cleanup(self.store, self.job)
        (self.root / 'config/workflow.json').write_text(json.dumps({'desktop_delivery': {'verified_chains': [{'unrelated': True}]}}))
        view = archive.archived_view(self.store, {'id': self.job})
        self.assertFalse(view['output_archive']['restore_required'])

    def test_low_disk_headroom_prevents_zip_creation(self):
        from collections import namedtuple
        usage = namedtuple('usage', 'total used free')(100, 90, 10)
        with patch.object(archive.shutil, 'disk_usage', return_value=usage), self.assertRaises(ValueError):
            self.package()
        self.assertFalse(list(self.parent.iterdir()))

    def test_delayed_drive_id_is_reconciled_without_a_second_zip(self):
        with patch.object(desktop, 'drive_id', side_effect=lambda p: 'parent' if Path(p) == self.parent else (_ for _ in ()).throw(OSError('pending'))):
            r = self.package()
        self.assertEqual(r['status'], 'awaiting_drive_id')
        archive.reconcile(self.store, self.job)
        self.assertEqual(archive.record(self.store, self.job)['status'], 'awaiting_cloud_verification')
        self.assertEqual(len(list(self.parent.glob('*.zip'))), 1)

    def test_crash_after_quarantine_deletion_recovers_without_recreating_outputs(self):
        self.verified(); original = archive.remove_quarantine
        def crash_after_delete(store, r):
            original(store, r); raise OSError('crash after unlink')
        with patch.object(archive, 'remove_quarantine', side_effect=crash_after_delete):
            with self.assertRaises(OSError): archive.cleanup(self.store, self.job)
        archive.cleanup(self.store, self.job)
        self.assertFalse(self.tree.exists())
        self.assertEqual(archive.record(self.store, self.job)['status'], 'removed')

    def test_streamed_remote_fetch_verifies_without_a_downloaded_archive(self):
        import io
        r = self.package(); p = Path(r['destination']); data = p.read_bytes()
        receipt = {'tool': 'google_drive_fetch', 'observed_at': desktop.dd.stamp(),
            'request': {'url': 'https://drive.google.com/file/d/zip-id/view',
                'download_raw_file': True, 'include_base64': False, 'link_id': 'personal'},
            'result': {'isError': False, 'structuredContent': {'id': 'zip-id',
                'parent_ids': ['parent'], 'file_name': p.name, 'title': p.name,
                    'file_size_bytes': len(data), 'file_uri': {'file_id': 'sediment://file_mock', 'file_name': p.name,
                    'download_url': 'https://sdmntprkoreacentral.oaiusercontent.com/signed'}}}}
        receipt_path = self.root / 'data/state/raw-fetch.json'; receipt_path.write_text(json.dumps(receipt))
        descriptor = {'path': str(receipt_path.relative_to(self.root)), 'sha256': desktop.sha(receipt_path)}
        metadata = {'id': 'zip-id', 'name': p.name, 'parents': ['parent'], 'size': len(data)}
        with patch('urllib.request.OpenerDirector.open', return_value=io.BytesIO(data)):
            archive.verify(self.store, self.job, metadata, fetch_receipt=descriptor)
        self.assertEqual(archive.record(self.store, self.job)['status'], 'cloud_verified')
        self.assertFalse(list((self.root / 'data').rglob('*.zip')))

    def test_archived_job_cannot_be_accepted_for_another_upload(self):
        self.verified(); archive.cleanup(self.store, self.job)
        view = archive.archived_view(self.store, {'id': self.job})
        with patch.object(self.store, 'connect', side_effect=AssertionError('Must skip upload')):
            self.assertFalse(desktop.accepted(self.store, view))

    def test_archive_sweep_only_follows_a_healthy_worker_tick(self):
        from unittest.mock import Mock
        store = Mock(root=self.root)
        store.inputs.return_value = ({'jobs': []}, {'automatic_upload_enabled': True, 'desktop_delivery': {'enabled': True}})
        store.state.return_value = {'jobs': []}
        for status in ['disabled', 'blocked', 'name_migration', 'partial']:
            with patch.object(desktop, '_tick', return_value={'status': status}), patch.object(archive, 'run') as run:
                desktop.tick(store); run.assert_not_called()
        with patch.object(desktop, '_tick', return_value={'status': 'running'}), patch.object(archive, 'run', return_value={'status': 'no_completed_job_ready'}) as run:
            result = desktop.tick(store)
        run.assert_called_once_with(store, [], store.inputs()[1], dry_run=False)
        self.assertEqual(result['output_archive']['status'], 'no_completed_job_ready')

    def test_busy_worker_lock_blocks_attended_archive_commands(self):
        import fcntl
        import io
        from contextlib import redirect_stdout
        lockpath = self.root / 'data/state/desktop-delivery.lock'
        with lockpath.open('a') as lock:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            with patch('dashboard.Store', return_value=self.store), patch.object(sys, 'argv', ['desktop_delivery.py', 'cleanup-outputs']), redirect_stdout(io.StringIO()) as out:
                desktop.main()
            self.assertEqual(json.loads(out.getvalue())['status'], 'worker_busy')
        self.assertFalse((self.root / 'data/state/output-archives').exists())

    def test_mid_delete_crash_resumes_only_unchanged_remaining_members(self):
        self.verified()
        def partial_delete(store, r):
            (Path(r['quarantine']) / self.asset['path']).unlink()
            raise OSError('crash midway through deletion')
        with patch.object(archive, 'remove_quarantine', side_effect=partial_delete):
            with self.assertRaises(OSError): archive.cleanup(self.store, self.job)
        archive.cleanup(self.store, self.job)
        self.assertEqual(archive.record(self.store, self.job)['status'], 'removed')

    def test_restore_multiple_roots_can_resume_after_partial_install(self):
        extra = self.root / 'outputs/rollout' / ('001-' + self.job)
        extra.mkdir(parents=True); (extra / 'source.txt').write_text('source')
        self.verified(); archive.cleanup(self.store, self.job)
        original = archive.exclusive_rename; calls = []
        def interrupted(source, target):
            calls.append(target)
            if len(calls) == 2: raise OSError('crash')
            original(source, target)
        with patch.object(archive, 'exclusive_rename', side_effect=interrupted):
            with self.assertRaises(OSError): archive.restore(self.store, self.job)
        archive.restore(self.store, self.job)
        self.assertTrue((extra / 'source.txt').exists())
        self.assertTrue((self.tree / 'export.png').exists())

    def test_quarantine_and_other_job_trees_are_excluded_from_discovery(self):
        nested = self.root / 'outputs/.archive-restore/old' / self.job
        nested.mkdir(parents=True); (nested / 'keep.txt').write_text('unresolved')
        r = self.package()
        self.assertFalse(any('.archive-restore' in member for member in r['members']))

    def test_restored_job_does_not_starve_other_cleanup(self):
        self.verified(); archive.cleanup(self.store, self.job); archive.restore(self.store, self.job)
        with patch.object(archive, 'package', side_effect=AssertionError('Pinned restored job must be skipped')):
            r = archive.run(self.store, [self.snapshot], {'automatic_upload_enabled': True, 'desktop_delivery': {'enabled': True,'output_archive':{'enabled':True}}})
        self.assertEqual(r['status'], 'no_completed_job_ready')

    def test_raw_download_rejects_untrusted_hosts_credentials_and_downgrade(self):
        for url in ['https://localhost/file', 'http://sdmnt.oaiusercontent.com/file',
                    'https://oaiusercontent.com.evil.test/file', 'https://user:secret@sdmnt.oaiusercontent.com/file']:
            with self.subTest(url=url),self.assertRaises(ValueError):archive.checked_download_url(url)
        archive.checked_download_url('https://sdmntprkoreacentral.oaiusercontent.com/file')

    def test_new_archive_preserves_prior_immutable_manifest(self):
        old=self.verified();archive.cleanup(self.store,self.job);archive.restore(self.store,self.job)
        (self.tree/'export.png').write_bytes(b'new finished export')
        self.asset['file']=self.store.asset(self.asset['path'])
        with self.store.connect() as c:c.execute('UPDATE desktop_transfers SET sha256=?',(self.asset['file']['sha256'],))
        new=self.package()
        self.assertNotEqual(old['destination'],new['destination'])
        self.assertTrue(Path(old['destination']).is_file())
        self.assertTrue(list((self.root/'data/state/output-archives/history').glob('*.json')))

    def test_cross_job_dot_relative_references_are_protected(self):
        reviews=self.root/'data/state/reviews';reviews.mkdir()
        (reviews/'other-job.json').write_text(json.dumps({'source':'./'+self.asset['path']}))
        with self.assertRaises(ValueError):self.package()

    def test_archived_master_claims_still_prevent_reuse_on_a_new_row(self):
        import fresh_row_visuals
        config={'image_production_policy':{'fresh_per_source_row':True}}
        (self.root/'config/workflow.json').write_text(json.dumps(config))
        folder=self.root/'data/state/output-archives';folder.mkdir()
        (folder/'receipt.json').write_text(json.dumps({'status':'removed',
            'master_claims':[{'job':self.job,'master_sha256':'known-master'}]}))
        self.assertEqual(fresh_row_visuals.conflicts(self.root,'new-row','known-master'),[self.job])

    def test_attended_verification_requires_pinned_live_tool_metadata(self):
        r=self.package();metadata={'id':'zip-id','name':Path(r['destination']).name,
            'parents':['parent'],'size':r['bytes'],'md5Checksum':r['md5'],'trashed':False}
        with self.assertRaises(ValueError):archive.verify_request(self.store,{'job':self.job,'metadata':metadata})
        receipt={'tool':'google_drive_get_file_metadata','observed_at':desktop.dd.stamp(),
            'request':{'fileId':'zip-id','link_id':'personal'},'result':{'isError':False,'structuredContent':metadata}}
        p=self.root/'data/state/metadata-receipt.json';p.write_text(json.dumps(receipt))
        request={'job':self.job,'metadata_receipt':{'path':str(p.relative_to(self.root)),'sha256':desktop.sha(p)}}
        archive.verify_request(self.store,request)
        self.assertEqual(archive.record(self.store,self.job)['status'],'cloud_verified')

    def test_interrupted_owned_zip_packaging_recovers_after_exact_readback(self):
        original=archive.inventory;calls=[]
        def crash(store,roots,base=None):
            calls.append(roots)
            if len(calls)==2:raise OSError('crash after ZIP close')
            return original(store,roots,base)
        with patch.object(archive,'inventory',side_effect=crash):
            with self.assertRaises(OSError):self.package()
        self.assertEqual(archive.record(self.store,self.job)['status'],'packaging')
        r=archive.recover_packaging(self.store,self.job)
        self.assertEqual(r['status'],'awaiting_cloud_verification')
        self.assertTrue(self.tree.exists())
        self.assertEqual(len(list(self.parent.glob('*.zip'))),1)

    def test_delivered_category_examples_include_their_full_output_trees(self):
        target=self.root/'outputs/category-tests/demo';target.parent.mkdir(parents=True)
        self.tree.rename(target)
        rel=(target/'export.png').relative_to(self.root).as_posix()
        body={'source':str(target/'export.png'),'sha256':self.asset['file']['sha256'],'bytes':self.asset['file']['bytes']}
        with self.store.connect() as c:
            c.execute('DELETE FROM desktop_slots')
            c.execute('UPDATE desktop_transfers SET job=?,slot=?,body=?',('category-examples','example-demo',json.dumps(body)))
            c.execute('INSERT INTO desktop_slots VALUES(?,?,?)',('category-examples','example-demo','t'))
        candidates=archive.library_candidates(self.store,set())
        self.assertEqual(len(candidates),1)
        r=archive.package(self.store,candidates[0],self.parent,'parent')
        self.assertIn(rel,r['members'])
        self.assertIn('outputs/category-tests/demo/masters/prompt.json',r['members'])

    def test_category_worker_skips_archived_examples_without_reading_missing_sources(self):
        import category_delivery
        folder=self.root/'data/state/output-archives';folder.mkdir()
        r={'job':'category-examples','status':'removed','fingerprint':archive.fingerprint(self.store,'category-examples')}
        archive.save(self.store,r)
        with patch.object(category_delivery,'checked_examples',side_effect=AssertionError('Missing local source must not become regeneration')):
            result=category_delivery.sync_examples(self.store,{}, {'examples':{'enabled':True}},self.root/'drive')
        self.assertEqual(result['status'],'archived_delivered')

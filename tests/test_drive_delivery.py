import json
import unittest
from datetime import datetime,timezone,timedelta
from test_dashboard import DashboardTests
import drive_delivery as delivery

class FormatExpansionTests(unittest.TestCase):
    def test_comparison_notes_have_distinct_product_slots_and_names(self):
        import desktop_delivery
        base=[dict(a,role='notes') for a in self.family()]
        other=[dict(a,asset_id='her-'+a['asset_id'],format_family='her',
                    photo_variant='scent-photo',notes_product='aventus-for-her',
                    companion_of='chosen') for a in base]
        base[0]['companion_format_families']=['her']
        files,issues=delivery.expand_formats([base[0]],base+other)
        self.assertFalse(issues)
        self.assertEqual(len({delivery.asset_slot(a) for a in files}),10)
        self.assertIn('aventus-for-her',desktop_delivery.readable_filename(other[0],'.png'))
        with self.assertRaises(ValueError):
            delivery.asset_slot(dict(other[0],notes_product='../escape'))

    def test_scent_photo_companions_have_distinct_slots_and_complete_families(self):
        import desktop_delivery
        base=[dict(a,role='notes') for a in self.family()]
        companion=[dict(a,asset_id='alt-'+a['asset_id'],format_family='context-family',
                        photo_variant='context',companion_of='chosen') for a in base]
        base[0]['companion_format_families']=['context-family']
        files,issues=delivery.expand_formats([base[0]],base+companion)
        self.assertFalse(issues);self.assertEqual(len(files),10)
        self.assertEqual(len({delivery.asset_slot(a) for a in files}),10)
        self.assertEqual(desktop_delivery.readable_filename(companion[0],'.png'),'04-scent-list-with-context - Portrait - 3x4.png')
        self.assertEqual(desktop_delivery.readable_filename(base[0],'.png'),'04-scent-list - Portrait - 3x4.png')
        self.assertTrue(delivery.expand_formats([base[0]],base+companion[:-1])[1])
        self.assertTrue(delivery.expand_formats([base[0]],base)[1])

    def family(self):
        dimensions={'feed':(30,40),'square':(40,40),'feed-4x5':(32,40),'story':(18,32),'landscape':(32,18)}
        return [{'asset_id':p,'role':'hero','format_family':'chosen','export_profile':p,'stage':'draft',
                 'sha256':p,'file':{'sha256':p,'width':size[0],'height':size[1]}} for p,size in dimensions.items()]

    def test_all_current_formats_not_old_attempts(self):
        family=self.family();old={**family[0],'asset_id':'old','format_family':'previous'}
        files,issues=delivery.expand_formats([family[0]],family+[old])
        self.assertEqual(len(files),5);self.assertFalse(issues)
        self.assertNotIn('old',[a['asset_id'] for a in files])

    def test_historical_same_family_cannot_reenter_replacement_delivery(self):
        family=self.family()
        old={**family[0],'asset_id':'historical-same-family','stage':'historical',
             'master_sha256':'superseded','creative_revision':'old'}
        files,issues=delivery.expand_formats([family[0]],family+[old])
        self.assertFalse(issues)
        self.assertEqual(len(files),len(family))
        # Excluding history never satisfies an actually absent required profile.
        missing=family.pop()
        files,issues=delivery.expand_formats([family[0]],family+[{**missing,'stage':'historical'}])
        self.assertTrue(any('incomplete required' in x for x in issues))
        self.assertNotIn(missing['asset_id'],[a['asset_id'] for a in files])

    def test_missing_modified_and_rejected_format_are_not_silently_delivered(self):
        for change in [lambda x:x.pop(),lambda x:x[1]['file'].update(sha256='changed'),
                       lambda x:x[1].update(review={'choice':'reject'})]:
            family=self.family();change(family)
            self.assertTrue(delivery.expand_formats([family[0]],family)[1])

    def test_padding_warning_and_legacy_manifest_block_delivery(self):
        import tempfile
        from pathlib import Path
        family=self.family()
        family[0]['layout_review_required']=True
        self.assertTrue(delivery.expand_formats([family[0]],family)[1])
        family[0]['layout_review_required']=False
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            family[0]['export_manifest']='export.json'
            (root/'export.json').write_text(json.dumps({'exports':[{
                'output_sha256':family[0]['sha256'],
                'geometry':{'fit':'contain','offset':[0,10],
                            'output_size':[30,40],'scaled_content_size':[30,20]}}]}))
            issues=delivery.expand_formats([family[0]],family,root)[1]
            self.assertTrue(any('Padded media' in x for x in issues))

    def test_format_scope_changes_when_any_export_changes(self):
        family=self.family();j={'delivery_assets':[family[0]],'delivery_files':family}
        before=delivery.scope_digest(j);family[1]['file']['sha256']='new'
        self.assertNotEqual(before,delivery.scope_digest(j))


class DriveDeliveryTests(DashboardTests):
    def setup_delivery(self):
        self.job['slot']='morning'
        (self.root/'data/queue.json').write_text(json.dumps({'jobs':[self.job]}))
        self.picked_set()
        (self.root/'data/state/folder-routes.json').write_text(json.dumps({'routes':{
            self.job['date']:{'id':'day','name':'01 - Monday 28-09-2026','parent_id':'week'}}}))
        self.cfg={'drive_delivery':{'attended_pilot':{'authorized':True,'job':self.job['id'],
                    'expires_at':(datetime.now(timezone.utc)+timedelta(days=1)).isoformat(),'authorization':'Test authorization'}}}
        (self.root/'config/workflow.json').write_text(json.dumps(self.cfg))
        self.act('approve_delivery')
        ids=['year','month','week','day'];parents=[delivery.ROOT_ID]+ids[:-1]
        names=['Facebook Posts','2026-09 - September 2026','28-09-2026 to 04-10-2026','01 - Monday 28-09-2026']
        self.evidence={'checked_at':delivery.stamp(),'email':delivery.EMAIL,'link_id':delivery.PERSONAL,
            'chain':[{'id':i,'title':n,'parent_ids':[p],'mime_type':'application/vnd.google-apps.folder'} for i,n,p in zip(ids,names,parents)],
            'listing_parent_id':'day','listing_complete':True,'files':[]}

    def test_approval_queues_and_verified_upload_is_not_repeated(self):
        self.setup_delivery();self.assertEqual(self.j()['delivery']['status'],'queued')
        command=delivery.reserve_next(self.store,self.job['id'],self.evidence)
        token=command['transfer_id'];args=command['arguments']
        self.assertEqual(args['link_id'],delivery.PERSONAL)
        delivery.submitted(self.store,token,{'structuredContent':{'id':'remote1'}})
        from pathlib import Path
        delivery.verify(self.store,token,{'id':'remote1','title':args['file_name'],'parent_ids':['day'],
            'size':Path(args['file_uri']).stat().st_size,'mime_type':args['mime_type']})
        self.assertEqual(self.j()['delivery']['uploaded'],1)
        second=delivery.reserve_next(self.store,self.job['id'],self.evidence)
        self.assertNotEqual(second['transfer_id'],token)

    def test_uncertain_post_cannot_repeat(self):
        self.setup_delivery();command=delivery.reserve_next(self.store,self.job['id'],self.evidence)
        delivery.submitted(self.store,command['transfer_id'],{'isError':True,'content':[{'text':'timeout'}]})
        with self.assertRaisesRegex(ValueError,'reconcile'):delivery.reserve_next(self.store,self.job['id'],self.evidence)

    def test_reserved_before_post_blocks_second_worker(self):
        self.setup_delivery();delivery.reserve_next(self.store,self.job['id'],self.evidence)
        with self.assertRaisesRegex(ValueError,'reserved'):delivery.reserve_next(self.store,self.job['id'],self.evidence)

    def test_wrong_account_parent_name_and_stale_reads_fail(self):
        self.setup_delivery()
        for edit in [lambda x:x.update(email='someone@example.com'),
                     lambda x:x['chain'][-1].update(parent_ids=['other']),
                     lambda x:x['chain'][-1].update(title='Monday 28/9'),
                     lambda x:x.update(checked_at=(datetime.now(timezone.utc)-timedelta(minutes=11)).isoformat())]:
            e=json.loads(json.dumps(self.evidence));edit(e)
            with self.assertRaises(ValueError):delivery.reserve_next(self.store,self.job['id'],e)

    def test_revocation_and_nonpilot_cannot_upload(self):
        self.setup_delivery();self.act('revoke_approval')
        with self.assertRaisesRegex(ValueError,'approval'):delivery.reserve_next(self.store,self.job['id'],self.evidence)
        self.act('approve_delivery');self.cfg['drive_delivery']['attended_pilot']['job']='another'
        (self.root/'config/workflow.json').write_text(json.dumps(self.cfg))
        with self.assertRaisesRegex(ValueError,'scheduled'):delivery.reserve_next(self.store,self.job['id'],self.evidence)

    def test_readback_wrong_destination_not_verified(self):
        self.setup_delivery();command=delivery.reserve_next(self.store,self.job['id'],self.evidence)
        delivery.submitted(self.store,command['transfer_id'],{'structuredContent':{'id':'remote1'}})
        with self.assertRaises(ValueError):delivery.verify(self.store,command['transfer_id'],{'id':'remote1','parents':['other']})
        self.assertEqual(self.j()['delivery']['uploaded'],0)

class ReplacementTests(DriveDeliveryTests):
    def delivered_hero(self):
        from pathlib import Path
        self.setup_delivery()
        command=delivery.reserve_next(self.store,self.job['id'],self.evidence)
        self.original_token=command['transfer_id'];args=command['arguments']
        self.remote={'id':'existing','title':args['file_name'],'parent_ids':['day'],
                     'size':Path(args['file_uri']).stat().st_size,'mime_type':'image/png'}
        delivery.submitted(self.store,self.original_token,{'id':'existing'})
        delivery.verify(self.store,self.original_token,self.remote)
        self.evidence['files']=[self.remote.copy()]
        self.evidence['file_metadata']={'existing':{'checked_at':delivery.stamp(),'metadata':self.remote.copy()}}

    def revise(self, name='hero-r2', color='green', approve=True):
        from PIL import Image
        path=self.root/'data/state/reviews/2026-09-28-morning.json'
        e=json.loads(path.read_text());a=next(a for a in e['assets'] if a['role']=='hero')
        a.update(id=name,path=f'outputs/{name}.png')
        Image.new('RGB',(30,40),color).save(self.root/a['path'])
        path.write_text(json.dumps(e));self.act('review_draft',{'asset_id':name,'choice':'pick'})
        if approve:self.act('approve_delivery')

    def test_new_candidate_replaces_same_remote_and_retires_old_receipt(self):
        from pathlib import Path
        self.delivered_hero();self.revise()
        command=delivery.reserve_next(self.store,self.job['id'],self.evidence)
        self.assertEqual(command['tool'],'google_drive_update_file')
        args=command['arguments'];self.assertEqual(args['fileId'],'existing')
        self.assertNotIn('addParents',args);self.assertNotIn('removeParents',args)
        token=command['transfer_id'];delivery.submitted(self.store,token,{'id':'existing'})
        delivery.verify(self.store,token,{**self.remote,'title':args['name'],'size':Path(args['file_uri']).stat().st_size})
        with self.store.connect() as c:
            old=c.execute('SELECT status,body FROM drive_transfers WHERE id=?',(self.original_token,)).fetchone()
            self.assertEqual(old['status'],'superseded')
            self.assertEqual(json.loads(old['body'])['superseded_by'],token)
        # Next run skips the verified replacement and prepares a different role.
        next_command=delivery.reserve_next(self.store,self.job['id'],self.evidence)
        self.assertEqual(next_command['tool'],'google_drive_upload_file')
        self.assertNotEqual(next_command['transfer_id'],token)

    def test_requires_new_approval(self):
        self.delivered_hero();self.revise(approve=False)
        with self.assertRaisesRegex(ValueError,'approval'):
            delivery.reserve_next(self.store,self.job['id'],self.evidence)

    def test_requests_fresh_metadata_without_reserving_or_writing(self):
        self.delivered_hero();self.revise();self.evidence.pop('file_metadata')
        command=delivery.reserve_next(self.store,self.job['id'],self.evidence)
        self.assertEqual(command['status'],'needs_metadata')
        self.assertEqual(command['arguments']['fileId'],'existing')
        with self.store.connect() as c:
            self.assertEqual(c.execute('SELECT COUNT(*) FROM drive_transfers').fetchone()[0],1)

    def test_remote_missing_moved_changed_or_stale_blocks_replacement(self):
        self.delivered_hero();self.revise()
        for change in [lambda e:e.update(files=[]),
                       lambda e:e['file_metadata']['existing']['metadata'].update(parent_ids=['elsewhere']),
                       lambda e:e['file_metadata']['existing']['metadata'].update(title='someone renamed it'),
                       lambda e:e['file_metadata']['existing']['metadata'].update(size=1),
                       lambda e:e['file_metadata']['existing']['metadata'].update(trashed=True),
                       lambda e:e['file_metadata']['existing'].update(checked_at=(datetime.now(timezone.utc)-timedelta(minutes=11)).isoformat())]:
            e=json.loads(json.dumps(self.evidence));change(e)
            with self.assertRaises(ValueError):delivery.reserve_next(self.store,self.job['id'],e)

    def test_uncertain_replacement_cannot_be_bypassed_by_a_new_revision(self):
        self.delivered_hero();self.revise()
        command=delivery.reserve_next(self.store,self.job['id'],self.evidence)
        delivery.submitted(self.store,command['transfer_id'],{'isError':True})
        self.revise('hero-r3','red')
        with self.assertRaisesRegex(ValueError,'reconcile'):
            delivery.reserve_next(self.store,self.job['id'],self.evidence)

    def test_wrong_remote_id_does_not_retire_predecessor(self):
        self.delivered_hero();self.revise()
        command=delivery.reserve_next(self.store,self.job['id'],self.evidence)
        result=delivery.submitted(self.store,command['transfer_id'],{'id':'different'})
        self.assertEqual(result['status'],'uncertain')
        with self.store.connect() as c:
            self.assertEqual(c.execute('SELECT status FROM drive_transfers WHERE id=?',(self.original_token,)).fetchone()[0],'verified')

    def test_legacy_receipt_is_matched_without_guessing_from_new_filename(self):
        self.delivered_hero()
        with self.store.connect() as c:
            r=c.execute('SELECT body FROM drive_transfers WHERE id=?',(self.original_token,)).fetchone()
            body=json.loads(r['body']);body.pop('role');body.pop('export_profile')
            c.execute('UPDATE drive_transfers SET body=? WHERE id=?',(json.dumps(body),self.original_token))
        self.revise()
        self.assertEqual(delivery.reserve_next(self.store,self.job['id'],self.evidence)['arguments']['fileId'],'existing')

    def test_roles_and_formats_have_separate_slots(self):
        self.assertEqual(delivery.transfer_slot({'role':'detail','export_profile':'story'}),('detail','story'))
        self.assertEqual(delivery.transfer_slot({'filename':'2026-09-28_morning_perfume_02-detail_story_c1b9e6157aaf.png'}),('detail','story'))
        self.assertIsNone(delivery.transfer_slot({'filename':'some unrelated image.png'}))

    def test_failed_readback_keeps_prior_revision_current(self):
        self.delivered_hero();self.revise()
        command=delivery.reserve_next(self.store,self.job['id'],self.evidence)
        token=command['transfer_id'];delivery.submitted(self.store,token,{'id':'existing'})
        with self.assertRaises(ValueError):delivery.verify(self.store,token,{**self.remote,'parent_ids':['wrong']})
        with self.store.connect() as c:
            self.assertEqual(c.execute('SELECT status FROM drive_transfers WHERE id=?',(self.original_token,)).fetchone()[0],'verified')
            self.assertEqual(c.execute('SELECT status FROM drive_transfers WHERE id=?',(token,)).fetchone()[0],'submitted')

    def test_duplicate_slot_receipts_stop_instead_of_choosing_arbitrarily(self):
        self.delivered_hero();self.revise()
        with self.store.connect() as c:
            r=c.execute('SELECT * FROM drive_transfers WHERE id=?',(self.original_token,)).fetchone()
            body=json.loads(r['body']);body['remote_id']='duplicate'
            c.execute('INSERT INTO drive_transfers VALUES(?,?,?,?,?)',('duplicate',r['delivery_id'],'verified',delivery.stamp(),json.dumps(body)))
        with self.assertRaisesRegex(ValueError,'Ambiguous'):
            delivery.reserve_next(self.store,self.job['id'],self.evidence)

class ChatAuthorizationTests(DriveDeliveryTests):
    def prepare_chat(self):
        self.setup_delivery()
        self.act('revoke_approval')
        self.cfg['drive_delivery']['qa_batch_authorization']={'jobs':[self.job['id']], 'basis':'Test user instruction', 'expires_at':(datetime.now(timezone.utc)+timedelta(days=1)).isoformat()}
        (self.root/'config/workflow.json').write_text(json.dumps(self.cfg))
        p=self.root/f'data/state/reviews/{self.job["id"]}.json';ev=json.loads(p.read_text());context=self.j()['review_context']
        for a in ev['assets']:
            current=next(x for x in self.j()['assets'] if x['asset_id']==a.get('id',a['path']))
            a['qa']={'status':'passed','sha256':current['file']['sha256'],'context':context}
        p.write_text(json.dumps(ev))
        with self.store.connect() as c:c.execute('UPDATE events SET handled=?',(delivery.stamp(),))
        delivery.authorize_after_qa(self.store,self.job['id'])

    def test_chat_authorization_does_not_forge_website_approval(self):
        self.prepare_chat();self.assertFalse(self.j()['approval_current'])
        self.assertTrue(self.j()['chat_delivery_authorized'])
        self.assertEqual(delivery.reserve_next(self.store,self.job['id'],self.evidence)['tool'],'google_drive_upload_file')

    def test_changed_file_or_context_or_new_decision_invalidates_chat(self):
        self.prepare_chat()
        self.act('revoke_approval')
        self.assertFalse(self.j()['chat_delivery_authorized'])
        with self.assertRaisesRegex(ValueError,'approval'):delivery.reserve_next(self.store,self.job['id'],self.evidence)

    def test_changed_bytes_invalidate_chat_authorization(self):
        self.prepare_chat()
        a=self.j()['delivery_files'][0]
        from PIL import Image
        Image.new('RGB',(30,40),'yellow').save(self.root/a['path'])
        self.assertFalse(self.j()['chat_delivery_authorized'])
        with self.assertRaises(ValueError):delivery.reserve_next(self.store,self.job['id'],self.evidence)

    def test_expired_or_unscoped_authorization_is_rejected(self):
        self.prepare_chat();self.cfg['drive_delivery']['qa_batch_authorization']['jobs']=[]
        (self.root/'config/workflow.json').write_text(json.dumps(self.cfg))
        with self.assertRaises(ValueError):delivery.authorize_after_qa(self.store,self.job['id'])
        with self.assertRaises(ValueError):delivery.reserve_next(self.store,self.job['id'],self.evidence)

class StoryAliasTests(FormatExpansionTests):
    def test_story_alias_avoids_duplicate_upload_but_requires_exact_match(self):
        family=self.family();target=next(a for a in family if a['export_profile']=='story')
        alias={**target,'asset_id':'alias','role':'story','alias_of':target['asset_id']}
        files,issues=delivery.expand_formats([family[0],alias],family+[alias])
        self.assertEqual(len(files),5);self.assertFalse(issues)
        alias['file']={**target['file'],'sha256':'wrong'}
        self.assertTrue(delivery.expand_formats([family[0],alias],family+[alias])[1])

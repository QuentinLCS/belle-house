import copy
import json
import sqlite3
import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import patch

import desktop_retained_final_replacements as retained


class ClosingConnection(sqlite3.Connection):
    def __exit__(self, *args):
        try: return super().__exit__(*args)
        finally: self.close()


class FixtureStore:
    def __init__(self, root):
        self.root = root
        c = self.connect()
        c.executescript('CREATE TABLE desktop_transfers(id TEXT PRIMARY KEY,job TEXT,slot TEXT,sha256 TEXT,signature TEXT,status TEXT,body TEXT,updated TEXT);'
                        'CREATE TABLE desktop_slots(job TEXT,slot TEXT,transfer_id TEXT,PRIMARY KEY(job,slot));')
        c.close()

    def connect(self):
        c = sqlite3.connect(self.root/'db.sqlite3',factory=ClosingConnection); c.row_factory = sqlite3.Row
        return c

    def inputs(self):
        return {}, {'automatic_upload_enabled':True,'desktop_delivery':{'enabled':True}}


class RetainedFamilyTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(); self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name); self.store = FixtureStore(self.root)
        self.drive = self.root/'drive'; self.drive.mkdir()
        self.jid = '2026-10-09-morning'; self.entries = []; self.assets = []
        self.counter = 0
        for role in sorted(retained.PHOTO_ROLES):
            for profile in sorted(retained.PROFILES): self.add_slot(role+':'+profile,role,profile)
        for role in ('hero','studio','extra','studio_alt','studio_fifth'):
            for design in sorted(retained.DESIGNS):
                self.add_slot('notes:square:with-'+role+':'+design,'notes','square',role,design)
        self.archive = {'job':self.jid,'mode':'final_outputs_only','status':'removed',
                        'snapshot':{'delivery_assets':self.assets},'final_transfer_ids':[e['transfer_id'] for e in self.entries]}
        self.archive_path = self.root/'archive.json'; self.save(self.archive_path,self.archive)
        folder=self.root/'folder.json'
        self.save(folder,{'isError':False,'structuredContent':{'value':{
            'url':'https://drive.google.com/drive/folders/parent','method':'public-drive-dom-exhaustive-row-inventory',
            'checked_at':datetime.now(timezone.utc).isoformat(),'counts':[str(len(self.entries))],
            'rows':[{'id':self.proof(e)['remote_id'],'name':self.proof(e)['destination_name']} for e in self.entries]}}})
        inventory = {'revision':'exact-current-family-enumeration-r1','job':self.jid,'complete':True,
                     'checked_at':datetime.now(timezone.utc).isoformat(),
                     'raw_folder_responses':[retained.pin(folder)],
                     'files':[{'slot':e['slot'],**{k:self.proof(e)[k] for k in ('remote_id','parent_id','destination_name')}} for e in self.entries]}
        inv = self.root/'inventory.json'; self.save(inv,inventory)
        self.group = {'job':self.jid,'cleanup_record':retained.pin(self.archive_path),
                      'baseline':self.entries,'cloud_inventory':retained.pin(inv)}
        self.addCleanup(patch.stopall)
        patch.object(retained.desktop,'drive_id',side_effect=lambda p:'parent' if Path(p) == self.drive else 'remote-'+Path(p).stem).start()

    def save(self,path,obj): path.write_text(json.dumps(obj))

    def proof(self,e): return json.loads(Path(e['cloud_proof']['path']).read_text())

    def add_slot(self,slot,role,profile,source_role=None,design=None):
        n = self.counter; self.counter += 1; tid = 'transfer-'+str(n)
        path = self.drive/(str(n)+'.png'); path.write_bytes(('original-'+str(n)).encode())
        sha = retained.desktop.sha(path); aid = 'asset-'+str(n); rel = 'outputs/old/'+str(n)+'.png'
        asset = {'id':aid,'asset_id':aid,'role':role,'export_profile':profile,'path':rel,'file':{'sha256':sha}}
        semantic = {'role':role,'export_profile':profile}
        if source_role:
            for obj in (asset,semantic): obj.update(source_photo_role=source_role,scent_card_design=design,master_sha256='master-'+source_role)
        body = {'job':self.jid,'slot':slot,'asset_id':aid,'sha256':sha,'signature':'signature','phase':'handed',
                'remote_id':'remote-'+str(n),'parent_id':'parent','destination_name':path.name,
                'destination':str(path),'bytes':path.stat().st_size,'source':str(self.root/rel)}
        with self.store.connect() as c:
            c.execute('INSERT INTO desktop_transfers VALUES(?,?,?,?,?,?,?,?)',(tid,self.jid,slot,sha,'signature','cloud_verified',json.dumps(body),'now'))
            c.execute('INSERT INTO desktop_slots VALUES(?,?,?)',(self.jid,slot,tid))
        fetched = datetime.now(timezone.utc).isoformat()
        original = self.root/('remote-original-'+str(n)+'.png'); original.write_bytes(path.read_bytes())
        headers=self.root/('headers-'+str(n)+'.txt');headers.write_text('HTTP/2 200\ncontent-type: image/png\n')
        raw = self.root/('raw-'+str(n)+'.json');url='https://drive.google.com/uc?export=download&id='+body['remote_id']
        self.save(raw,{'request':{'method':'GET','url':url,'tls_verification':True},'returncode':0,'fetched_at':fetched,
                       'curl':{'exitcode':0,'http_code':200,'ssl_verify_result':0,'proxy_ssl_verify_result':0,
                               'url':url,'method':'GET','url_effective':url,'size_download':body['bytes'],'filename_effective':str(original)},
                       'headers':retained.pin(headers)})
        self.raw_pin = retained.pin(raw)
        response = self.root/('response-'+str(n)+'.json')
        self.save(response,{'file_id':body['remote_id'],'parent_id':'parent','name':path.name,'fetched_at':fetched,
                            'original_sha256':sha,'source_response':self.raw_pin})
        proof = self.root/('proof-'+str(n)+'.json')
        self.save(proof,{'revision':'exact-cloud-byte-readback-r1','method':'exact_id_download',
                        **{k:body[k] for k in ('remote_id','parent_id','destination_name','sha256','bytes')},
                        'fetched_at':fetched,'original':retained.pin(original),'download_receipt':retained.pin(response)})
        entry = {'slot':slot,'transfer_id':tid,'mapping':{'snapshot_list':'delivery_assets','snapshot_index':len(self.assets)},
                 'semantic':semantic,'cloud_proof':retained.pin(proof)}
        self.assets.append(asset); self.entries.append(entry)

    def test_complete_authentic_full_family(self):
        _, owners = retained.baseline(self.store,self.group)
        self.assertEqual(set(owners),{e['slot'] for e in self.entries})

    def test_omitted_slot_is_not_a_partial_permission(self):
        self.group['baseline'] = self.entries[:-1]
        with self.assertRaisesRegex(ValueError,'historical receipt inventory'): retained.baseline(self.store,self.group)

    def test_unlisted_effective_slot_fails(self):
        with self.store.connect() as c:
            r = dict(c.execute('SELECT * FROM desktop_transfers LIMIT 1').fetchone()); b=json.loads(r['body']); b['slot']='unknown:square'
            c.execute('INSERT INTO desktop_transfers VALUES(?,?,?,?,?,?,?,?)',('extra',self.jid,b['slot'],r['sha256'],r['signature'],'cloud_verified',json.dumps(b),'now'))
            c.execute('INSERT INTO desktop_slots VALUES(?,?,?)',(self.jid,b['slot'],'extra'))
        with self.assertRaisesRegex(ValueError,'Full effective slot inventory'): retained.baseline(self.store,self.group)

    def test_changed_effective_owner_fails_even_with_same_bytes(self):
        with self.store.connect() as c:
            r=dict(c.execute('SELECT * FROM desktop_transfers LIMIT 1').fetchone())
            c.execute('INSERT INTO desktop_transfers VALUES(?,?,?,?,?,?,?,?)',('new-owner',r['job'],r['slot'],r['sha256'],r['signature'],r['status'],r['body'],'now'))
            c.execute('UPDATE desktop_slots SET transfer_id=? WHERE job=? AND slot=?',('new-owner',r['job'],r['slot']))
        with self.assertRaisesRegex(ValueError,'Effective file owner changed'): retained.baseline(self.store,self.group)

    def test_altered_card_pairing_fails(self):
        self.entries[-1]['semantic']['source_photo_role']='hero'
        with self.assertRaisesRegex(ValueError,'historical card pairing'): retained.baseline(self.store,self.group)

    def test_hydrated_local_file_is_not_cloud_byte_evidence(self):
        e=self.entries[0]; p=Path(e['cloud_proof']['path']); v=self.proof(e);v['method']='desktop_hydration';self.save(p,v);e['cloud_proof']=retained.pin(p)
        with self.assertRaisesRegex(ValueError,'not remote readback'): retained.baseline(self.store,self.group)

    def test_download_response_wrong_exact_id_fails(self):
        e=self.entries[0];v=self.proof(e);p=Path(v['download_receipt']['path']);r=json.loads(p.read_text());r['file_id']='other';self.save(p,r)
        v['download_receipt']=retained.pin(p);p=Path(e['cloud_proof']['path']);self.save(p,v);e['cloud_proof']=retained.pin(p)
        with self.assertRaisesRegex(ValueError,'download response binding'): retained.baseline(self.store,self.group)

    def test_remote_original_byte_mutation_fails(self):
        e=self.entries[0];v=self.proof(e);Path(v['original']['path']).write_bytes(b'changed')
        with self.assertRaisesRegex(ValueError,'evidence changed'): retained.baseline(self.store,self.group)

    def test_symlink_destination_fails(self):
        p=self.drive/'0.png'; other=self.root/'elsewhere';p.rename(other);p.symlink_to(other)
        with self.assertRaisesRegex(ValueError,'desktop identity/bytes'): retained.baseline(self.store,self.group)

    def test_caller_flag_has_no_authority(self):
        with self.assertRaisesRegex(ValueError,'No locked retained worker'): retained.authorize_write(self.store,{'retained_final_replacement':True})

    def test_unregistered_acceptance_json_fails(self):
        p=self.root/'forged.json';self.save(p,{'revision':retained.REVISION})
        with self.assertRaisesRegex(ValueError,'Root-registered'): retained.registered_acceptance(self.store,{'manifest':{'sha256':'x'},'acceptance':retained.pin(p)})

    def test_worker_retained_hook_uses_existing_descriptor_and_preserves_inode(self):
        from campaign_file_holds import require_allowed
        original = self.drive/'0.png'; inode=original.stat().st_ino
        with self.store.connect() as c:
            old=json.loads(c.execute('SELECT body FROM desktop_transfers WHERE id=?',('transfer-0',)).fetchone()[0])
        source=self.root/'outputs/new.png';source.parent.mkdir();source.write_bytes(b'new-authenticated-render')
        body={**old,'source':str(source),'sha256':retained.desktop.sha(source),'bytes':source.stat().st_size,
              'previous':old,'rename_from':None,'retained_final_replacement':{'manifest':'test'}}
        state=self.root/'data/state';state.mkdir(parents=True)
        calls=[]
        def authorized(store, b):
            calls.append(original.read_bytes())
            self.assertEqual(original.stat().st_ino,inode)
        with patch.object(retained,'authorize_write',side_effect=authorized), \
             patch.object(retained,'recheck_before_write',side_effect=authorized), \
             patch.object(retained,'check_authority',side_effect=authorized), \
             patch('campaign_file_holds.require_allowed'), \
             patch('historical_logo_corrections.deny_superseded'):
            token=retained.desktop.write_file(self.store,body)
        self.assertEqual(original.stat().st_ino,inode)
        self.assertEqual(original.read_bytes(),b'new-authenticated-render')
        self.assertGreaterEqual(len(calls),4)
        self.assertTrue(all(b == b'original-0' for b in calls))
        with self.store.connect() as c:
            self.assertEqual(c.execute('SELECT transfer_id FROM desktop_slots WHERE job=? AND slot=?',(self.jid,old['slot'])).fetchone()[0],token)

    def test_worker_rechecks_authority_before_destination_mutation(self):
        original=self.drive/'0.png';before=original.read_bytes()
        with self.store.connect() as c: old=json.loads(c.execute('SELECT body FROM desktop_transfers WHERE id=?',('transfer-0',)).fetchone()[0])
        source=self.root/'outputs/new.png';source.parent.mkdir();source.write_bytes(b'new')
        (self.root/'data/state').mkdir(parents=True)
        body={**old,'source':str(source),'sha256':retained.desktop.sha(source),'bytes':3,
              'previous':old,'rename_from':None,'retained_final_replacement':{'manifest':'test'}}
        with patch.object(retained,'authorize_write'), \
             patch.object(retained,'recheck_before_write',side_effect=ValueError('authority drift')), \
             patch('campaign_file_holds.require_allowed'), patch('historical_logo_corrections.deny_superseded'):
            with self.assertRaisesRegex(ValueError,'authority drift'): retained.desktop.write_file(self.store,body)
        self.assertEqual(original.read_bytes(),before)

    def replacement_fixture(self):
        assets=[];items=[];context='context'; master='new-master'
        identity=self.root/'identity.png';identity.write_bytes(b'authentic identity')
        bridge=self.root/'bridge.json';self.save(bridge,{'exact_variant':{'product_name':'Exact EDP 200mL','concentration':'EDP','size':'200mL'}})
        ev={'concentration':'EDP','size':'200mL'}
        self.store.evidence=lambda jid:ev
        source_report=self.root/'actual-independent-report.json';self.save(source_report,{'test_fixture':'actual independent report'})
        def facts(a):
            native=self.root/(a['asset_id']+'.png');native.write_bytes(a['asset_id'].encode());sha=retained.desktop.sha(native)
            a['file']['sha256']=sha;a['qa']['sha256']=sha
            a['qa']['observed']={'master_sha256':master,'request_id':'request','scene_contract_sha256':'contract'}
            if a['role']=='notes':
                a['card_scene_sha256']='scene-'+a['asset_id'];a['qa']['observed']['card_scene_sha256']=a['card_scene_sha256']
            proof=self.root/(a['asset_id']+'-qa.json')
            self.save(proof,{'revision':'retained-replacement-file-qa-r1','job':self.jid,'asset_id':a['asset_id'],'sha256':sha,
                'context':context,'master_sha256':master,'request_id':'request','scene_contract_sha256':'contract',
                'independent_review':True,'reviewer_model':'claude-opus-5-5','reviewer':'qa-agent','native_inspected':True,
                'mobile_inspected':True,'whole_product_contained':True,'source_report':retained.pin(source_report),
                'native':retained.pin(native),'mobile':retained.pin(native),
                **({'card_scene_sha256':a['card_scene_sha256']} if a['role']=='notes' else {})})
            return sha,retained.pin(proof)
        for profile in sorted(retained.PROFILES):
            role='detail';slot=role+':'+profile;aid='new-'+profile
            assets.append({'asset_id':aid,'role':role,'export_profile':profile,'master_sha256':master,
                           'generation_binding':'binding.json','file':{'sha256':aid},
                           'qa':{'sha256':aid,'context':context,'status':'passed','checks':{'full_frame_crop':True},
                                 'image_qa_revision':'image-observed-qa-r1','observed':{'actual':'inspected'}}})
            sha,proof=facts(assets[-1]);items.append({'asset_id':aid,'slot':slot,'sha256':sha,'independent_qa':proof})
        for design in sorted(retained.DESIGNS):
            aid='new-'+design
            assets.append({'asset_id':aid,'role':'notes','export_profile':'square','master_sha256':master,
                           'source_photo_role':'studio','photo_variant':'studio','scent_card_design':design,
                           'generation_binding':'binding.json','file':{'sha256':aid},
                           'qa':{'sha256':aid,'context':context,'status':'passed','checks':{'full_frame_crop':True},
                                 'image_qa_revision':'image-observed-qa-r1','observed':{'actual':'inspected'}}})
            sha,proof=facts(assets[-1]);items.append({'asset_id':aid,'slot':retained.dd.asset_slot(assets[-1]),'sha256':sha,'independent_qa':proof})
        group={'job':self.jid,'source_binding':{'job':self.jid},'replacements':items,
               'baseline':[{'slot':i['slot']} for i in items], 'identity_bridge':retained.pin(bridge),'identity_reference':retained.pin(identity)}
        job={'id':self.jid,'review_context':context,'assets':assets}
        chain={'job':self.jid,'role':'studio','request_id':'request','contract_sha256':'contract','contract_path':'contract.json',
               'contract':{'source_binding':group['source_binding'],'product':'Exact EDP 200mL',
                           'product_inputs':[{'path':'identity.png','sha256':retained.desktop.sha(identity),
                                              'model_input':True,'use':'identity_material_only'}]}}
        return group,job,chain

    def test_new_partial_group_refused_despite_individual_qa(self):
        group,job,chain=self.replacement_fixture();group['replacements'].pop()
        with patch('image_request.verify_chain',return_value=chain),patch.object(retained.dd,'source_cleared',return_value=True),patch('scent_card_variants.verify_card_asset'):
            with self.assertRaisesRegex(ValueError,'both exact cards'): retained.new_assets(self.store,group,job)

    def test_new_source_for_other_product_row_refused(self):
        group,job,chain=self.replacement_fixture();chain['job']='different-row'
        with patch('image_request.verify_chain',return_value=chain),patch.object(retained.dd,'source_cleared',return_value=True):
            with self.assertRaisesRegex(ValueError,'another current product row'): retained.new_assets(self.store,group,job)

    def test_new_asset_feedback_hold_refused(self):
        group,job,chain=self.replacement_fixture();job['assets'][0]['comments']=['Reject this crop']
        with self.assertRaisesRegex(ValueError,'feedback gate failed'): retained.new_assets(self.store,group,job)

    def test_new_whole_item_visual_failure_refused_under_advisory_policy(self):
        group,job,chain=self.replacement_fixture();job['assets'][0]['qa']['checks']['full_frame_crop']=False
        with patch('image_request.verify_chain',return_value=chain),patch.object(retained.dd,'source_cleared',return_value=True):
            with self.assertRaisesRegex(ValueError,'observed new-file QA'): retained.new_assets(self.store,group,job)

    def test_stale_observed_qa_refused_even_when_normal_advisory_provenance_is_ready(self):
        from media_qa import release_ready
        group,job,chain=self.replacement_fixture();a=job['assets'][0]
        a['visual_qa_advisory']={'enabled':True,'authorization_basis':'explicit advisory delivery'}
        a['image_provenance_gate']={'ok':True,'sha256':a['file']['sha256'],'context':job['review_context']}
        a['qa']['sha256']='stale-other-file'
        self.assertTrue(release_ready(a,job['review_context']))
        with patch('image_request.verify_chain',return_value=chain),patch.object(retained.dd,'source_cleared',return_value=True):
            with self.assertRaisesRegex(ValueError,'observed new-file QA'):retained.new_assets(self.store,group,job)

    def test_unrelated_raw_folder_json_cannot_support_adapter_attestation(self):
        p=self.root/'unrelated.json';self.save(p,{'isError':False,'structuredContent':{'files':[]}})
        inventory=json.loads(Path(self.group['cloud_inventory']['path']).read_text());inventory['raw_folder_responses']=[retained.pin(p)]
        with self.assertRaisesRegex(ValueError,'Unsupported raw folder'):retained.cloud_members(inventory)

    def test_saturated_public_dom_count_is_not_exhaustive(self):
        p=self.root/'capped.json';self.save(p,{'isError':False,'structuredContent':{'value':{
            'method':'public-drive-dom-exhaustive-row-inventory','url':'https://drive.google.com/drive/folders/parent',
            'checked_at':datetime.now(timezone.utc).isoformat(),'counts':['50'],
            'rows':[{'id':str(n),'name':str(n)} for n in range(50)]}}})
        with self.assertRaisesRegex(ValueError,'potentially capped'):retained.cloud_members({'raw_folder_responses':[retained.pin(p)]})

    def test_connector_complete_membership_is_derived_from_raw_request_response(self):
        p=self.root/'connector.json';self.save(p,{'request':{'link_id':'link','url':'https://drive.google.com/drive/folders/parent','top_k':1000},
            'fetched_at':datetime.now(timezone.utc).isoformat(),'response':{'isError':False,'structuredContent':{
                'files':[{'id':'real-id','title':'real-name.png'}]}}})
        found=retained.cloud_members({'raw_folder_responses':[retained.pin(p)]})
        self.assertEqual(found,{'real-id':{'remote_id':'real-id','parent_id':'parent','destination_name':'real-name.png'}})
        v=json.loads(p.read_text());v['response']['structuredContent']['next_page_token']='more';self.save(p,v)
        with self.assertRaisesRegex(ValueError,'pagination'):retained.cloud_members({'raw_folder_responses':[retained.pin(p)]})

    def test_library_alias_requires_original_archive_member_bytes(self):
        asset={'id':'asset','role':'celebrity','export_profile':'square','path':'outputs/normal.png','file':{'sha256':'same'}}
        body={'asset_id':'asset','slot':'library:celebrity:square','sha256':'same','source':'/root/outputs/historical.png'}
        entry={'slot':body['slot'],'semantic':{'role':'celebrity','export_profile':'square'},
               'mapping':{'source_member_alias':{'path':'outputs/historical.png','sha256':'same'}}}
        archive={'members':{'outputs/historical.png':{'sha256':'same'}}}
        before=copy.deepcopy(asset)
        retained.semantics(entry,asset,body,archive);self.assertEqual(before,asset)
        archive['members']['outputs/historical.png']['sha256']='other'
        with self.assertRaisesRegex(ValueError,'archive-member alias'):retained.semantics(entry,asset,body,archive)

    def test_genuine_absolute_original_asset_path_matches_exact_receipt(self):
        asset={'id':'asset','role':'celebrity','export_profile':'square','path':'/root/outputs/exact.png','file':{'sha256':'same'}}
        body={'asset_id':'asset','slot':'celebrity:square','sha256':'same','source':'/root/outputs/exact.png'}
        entry={'slot':body['slot'],'semantic':{'role':'celebrity','export_profile':'square'},'mapping':{}}
        retained.semantics(entry,asset,body)
        body['source']='/other/outputs/exact.png'
        with self.assertRaisesRegex(ValueError,'archive-member alias'):retained.semantics(entry,asset,body)

    def test_hero_story_alias_preserves_original_role_and_requires_same_master(self):
        entries=copy.deepcopy(self.entries)
        for e in entries:
            if e['semantic']['role']=='hero':e['semantic']['master_sha256']='authentic-hero'
            if e['slot']=='hero:story':e['semantic']['role']='story'
        retained.family_semantics(entries)
        self.assertEqual(next(e for e in entries if e['slot']=='hero:story')['semantic']['role'],'story')
        next(e for e in entries if e['slot']=='hero:story')['semantic']['master_sha256']='different'
        with self.assertRaisesRegex(ValueError,'same-master'):retained.family_semantics(entries)


if __name__ == '__main__': unittest.main()

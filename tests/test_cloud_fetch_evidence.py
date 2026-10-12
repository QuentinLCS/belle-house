import copy,json,hashlib,unittest
from datetime import datetime,timezone,timedelta
from pathlib import Path
from test_desktop_name_migration import RenameTests
import cloud_fetch_evidence as fetch
import desktop_name_migration as migration
import fifth_name_migration

class FetchTests(RenameTests):
    def proof(self,name,when=None,mutate=None):
        when=when or migration.stamp();download=self.root/'fresh-download.png';download.write_bytes(b'authentic finished bytes');uri={'download_url':'https://example.test/private-ephemeral','file_id':'sediment://opaque','file_name':name}
        payload={'id':'file','parent_ids':['parent'],'file_name':name,'title':name,'file_size_bytes':download.stat().st_size,'mime_type':'image/png','file_uri':uri}
        payload['structuredContent']=copy.deepcopy(payload)
        tool={'observed_at':when,'tool':'google_drive_fetch','request':{'link_id':'connector-link','url':'https://drive.google.com/file/d/file/view','download_raw_file':True,'include_base64':False},'result':{'isError':False,'structuredContent':payload}}
        dom={'checked_at':when,'url':'https://drive.google.com/drive/folders/parent','title':'Actual normal parent - Google Drive','dom_ids':['file'],'records':[{'id':'file','parent_ids':['parent'],'name':name,'size':download.stat().st_size}]}
        if mutate:mutate(tool,dom)
        def pin(path,value):path.write_text(json.dumps(value));return {'path':str(path),'sha256':hashlib.sha256(path.read_bytes()).hexdigest()}
        tp=pin(self.root/'fetch.json',tool);dp=pin(self.root/'normal-parent.json',dom)
        evidence={'path':str(download),'sha256':self.sha,'remote_id':'file','bytes':download.stat().st_size,'tool_receipt_path':tp['path'],'tool_receipt_sha256':tp['sha256'],'observed_at':when}
        ep=pin(self.root/'download-evidence.json',evidence)
        return {'revision':'drive-raw-fetch-proof-r1','tool_receipt':tp,'download_evidence':ep,'normal_parent':dp}
    def test_fetch_matches_actual_normalized_schema_without_md5_or_trash(self):
        p=self.proof(self.before.name);r=fetch.verify(self.root,p,remote_id='file',parent_id='parent',name=self.before.name,sha256=self.sha)
        self.assertEqual(r['sha256'],self.sha);self.assertNotIn('trashed',r);self.assertNotIn('md5Checksum',r)
    def test_planner_accepts_missing_trash_only_with_pinned_fetch_and_parent(self):
        self.remote.pop('trashed');self.record['authenticated_fetch']=self.proof(self.before.name)
        plan=fifth_name_migration.plan([self.record],[self.inventory],root=self.root);self.assertEqual(len(plan['operations']),1)
        with self.assertRaises(ValueError):fifth_name_migration.plan([self.record],[self.inventory])
        self.remote['trashed']=True
        with self.assertRaises(ValueError):fifth_name_migration.plan([self.record],[self.inventory],root=self.root)
    def test_post_rename_fresh_fetch_verifies_without_fabricated_fields(self):
        migration.run(self.store);row=self.row();readback=self.cloud(row['id']);readback['metadata'].pop('trashed');readback['metadata'].pop('md5Checksum');proof=self.proof(readback['metadata']['name']);e=json.loads(Path(proof['download_evidence']['path']).read_text());readback['download']={k:e[k] for k in ('path','sha256','remote_id')};readback['authenticated_fetch']=proof;readback['checked_at']=migration.stamp()
        self.assertEqual(migration.verify_cloud(self.store,row['id'],readback)['status'],'cloud_verified')
    def test_present_bad_md5_or_trash_cannot_downgrade_to_fetch(self):
        migration.run(self.store);row=self.row()
        for field,value in [('trashed',True),('md5Checksum','wrong')]:
            readback=self.cloud(row['id']);readback['authenticated_fetch']=self.proof(readback['metadata']['name']);readback['metadata'][field]=value
            with self.subTest(field=field),self.assertRaises(ValueError):migration.verify_cloud(self.store,row['id'],readback)
    def test_mixed_identity_and_membership_rejected(self):
        cases=[lambda t,d:t['request'].update(url='https://drive.google.com/file/d/other/view'),lambda t,d:t['result']['structuredContent'].update(id='other'),lambda t,d:t['result']['structuredContent']['structuredContent'].update(file_name='different'),lambda t,d:d.update(url='https://drive.google.com/drive/trash'),lambda t,d:d.update(dom_ids=[]),lambda t,d:d.update(dom_ids=['file','file']),lambda t,d:d['records'][0].update(name='different'),lambda t,d:t['request'].update(download_raw_file=False),lambda t,d:t['result'].update(isError=True),lambda t,d:t['result']['structuredContent']['file_uri'].update(download_url='http://example.test/insecure')]
        for i,mutate in enumerate(cases):
            with self.subTest(case=i):
                p=self.proof(self.before.name,mutate=mutate)
                with self.assertRaises(ValueError):fetch.verify(self.root,p,remote_id='file',parent_id='parent',name=self.before.name,sha256=self.sha)
    def test_stale_fetch_or_dom_after_handoff_rejected(self):
        minimum=datetime.now(timezone.utc)-timedelta(seconds=1)
        p=self.proof(self.before.name,when=(minimum-timedelta(seconds=1)).isoformat())
        with self.assertRaises(ValueError):fetch.verify(self.root,p,remote_id='file',parent_id='parent',name=self.before.name,sha256=self.sha,minimum=minimum)
        p=self.proof(self.before.name,mutate=lambda t,d:d.update(checked_at=(minimum-timedelta(seconds=1)).isoformat()))
        with self.assertRaises(ValueError):fetch.verify(self.root,p,remote_id='file',parent_id='parent',name=self.before.name,sha256=self.sha,minimum=minimum)
    def test_raw_nested_and_membership_conflicts_fail_closed(self):
        for location in ('outer','nested','dom'):
            for field,value in [('trashed',True),('md5Checksum','wrong'),('sha256Checksum','wrong')]:
                def mutate(tool,dom):
                    obj=dom['records'][0] if location=='dom' else tool['result']['structuredContent']
                    if location=='nested':obj=obj['structuredContent']
                    obj[field]=value
                with self.subTest(location=location,field=field):
                    p=self.proof(self.before.name,mutate=mutate)
                    with self.assertRaises(ValueError):fetch.verify(self.root,p,remote_id='file',parent_id='parent',name=self.before.name,sha256=self.sha)
    def test_planner_rejects_stale_proof_and_conflicting_present_checksum(self):
        self.remote.pop('trashed')
        self.record['authenticated_fetch']=self.proof(self.before.name,when='2000-01-01T00:00:00+00:00')
        with self.assertRaises(ValueError):fifth_name_migration.plan([self.record],[self.inventory],root=self.root)
        self.record['authenticated_fetch']=self.proof(self.before.name)
        for field in ('md5Checksum','sha256Checksum'):
            self.remote[field]='wrong'
            with self.assertRaises(ValueError):fifth_name_migration.plan([self.record],[self.inventory],root=self.root)
            self.remote.pop(field)
    def test_checksum_conflict_with_explicit_live_metadata_rejected(self):
        self.record['authenticated_fetch']=self.proof(self.before.name)
        for key in ('md5Checksum','sha256Checksum'):
            self.remote[key]='wrong'
            with self.assertRaises(ValueError):fifth_name_migration.plan([self.record],[self.inventory],root=self.root)
            self.remote.pop(key)
    def test_completed_manifest_does_not_revalidate_expired_observations(self):
        from unittest.mock import patch
        migration.run(self.store);row=self.row();migration.verify_cloud(self.store,row['id'],self.cloud(row['id']))
        with patch.object(fifth_name_migration,'plan',side_effect=ValueError('expired observation')):
            self.assertEqual(migration.run(self.store)['status'],'cloud_verified')
    def test_postrename_optional_sha256_is_verified(self):
        migration.run(self.store);row=self.row();r=self.cloud(row['id']);r['metadata']['sha256Checksum']='wrong'
        with self.assertRaises(ValueError):migration.verify_cloud(self.store,row['id'],r)
        r['metadata']['sha256Checksum']=self.sha
        self.assertEqual(migration.verify_cloud(self.store,row['id'],r)['status'],'cloud_verified')
    def test_pinned_receipt_and_download_tampering_rejected(self):
        p=self.proof(self.before.name);Path(p['tool_receipt']['path']).write_text('{}')
        with self.assertRaises(ValueError):fetch.verify(self.root,p,remote_id='file',parent_id='parent',name=self.before.name,sha256=self.sha)
        p=self.proof(self.before.name);(self.root/'fresh-download.png').write_bytes(b'edited')
        with self.assertRaises(ValueError):fetch.verify(self.root,p,remote_id='file',parent_id='parent',name=self.before.name,sha256=self.sha)

if __name__=='__main__':unittest.main()

"""Isolated retirement dispatch tests; provenance validators have separate real receipt checks."""
import copy
import json
import unittest
from unittest.mock import patch
import test_scent_card_retirement as fixtures
from test_scent_card_retirement import desktop, retirement
import fourth_card_retirement as card

class FourthCardTests(unittest.TestCase):
    def setUp(self):
        fixtures.RetirementTests.setUp(self)
        self.job='2026-10-08-midday';self.j.update(id=self.job,review_context='context')
        self.oldasset={'id':'old','role':'notes','export_profile':'square','scent_card_design':'square-surround-r1','photo_variant':'studio-alt','source_photo_role':'studio_alt','scent_key':'perfume','master_sha256':'old-master','path':'historical.png','sha256':self.e['sha256'],'generation_binding':'old-binding.json'}
        target=self.old.with_name(desktop.readable_filename(self.oldasset,'.png'));self.old.rename(target);self.old=target
        self.fourth={'asset_id':'fourth','role':'studio_alt','export_profile':'square','master_sha256':'new-master','file':{'path':'fourth.png','sha256':''},'fourth_closed_box_required':True}
        (self.root/'fourth.png').write_bytes(b'current fourth');self.fourth['file']['sha256']=desktop.sha(self.root/'fourth.png');self.fourth['fourth_closed_box_gate']={'ok':True,'revision':'fourth-closed-box-r1','context':'context','master_sha256':'new-master','sha256':self.fourth['file']['sha256']}
        self.fourthdest=self.folder/'07-studio.png';self.fourthdest.write_bytes(b'current fourth')
        self.missing={'asset_id':'missing','status':'blocked','source_photo_role':'studio_alt','master_sha256':'new-master','scent_key':'perfume','layout_design':'square-surround-r1','variant':'studio-alt','notes_spec':'notes.json','notes_spec_sha256':'notes-hash','error':'Cannot fit unchanged scene'}
        self.missing['failure_evidence']={**self.missing,'error_type':'ValueError','traceback':'Recorded actual compositor failure'}
        self.manifest={'revision':'scent-card-variants-r2','design':'square-surround-r1','missing_variants':[self.missing]};(self.root/'missing.json').write_text(json.dumps(self.manifest));self.a.update(variant_manifest='missing.json',variant_manifest_sha256=desktop.sha(self.root/'missing.json'))
        self.j['delivery_files'].append(self.fourth);self.j['delivery_assets']=self.j['delivery_files']
        self.e.update(job=self.job,kind=card.KIND,slot=retirement.dd.asset_slot(self.oldasset),destination_name=target.name,allow_missing_replacement=True,missing_replacement_basis='Replace superseded fourth cards',missing_card_asset_id='missing',missing_card_manifest={'path':'missing.json','sha256':self.a['variant_manifest_sha256']})
        self.save_old()
        with self.store.connect() as c:
            for token,slot,path in [('old-transfer',self.e['slot'],self.old),('new-transfer',retirement.dd.asset_slot(self.a),self.newdest)]:
                b=json.loads(c.execute('SELECT body FROM desktop_transfers WHERE id=?',(token,)).fetchone()[0]);b.update(job=self.job,slot=slot,destination_name=path.name,destination=str(path));c.execute('UPDATE desktop_transfers SET job=?,slot=?,body=? WHERE id=?',(self.job,slot,json.dumps(b),token));c.execute('UPDATE desktop_slots SET job=?,slot=? WHERE transfer_id=?',(self.job,slot,token))
            body={'job':self.job,'slot':'studio_alt:square','remote_id':'new-id','parent_id':'parent','destination':str(self.fourthdest),'destination_name':self.fourthdest.name,'sha256':self.fourth['file']['sha256']}
            c.execute('INSERT INTO desktop_transfers VALUES(?,?,?,?,?,?,?,?)',('fourth-transfer',self.job,'studio_alt:square',body['sha256'],'replacement','cloud_verified',json.dumps(body),'now'));c.execute('INSERT INTO desktop_slots VALUES(?,?,?)',(self.job,'studio_alt:square','fourth-transfer'))
        for name,value in [('scent_card_variants.verify_card_asset',{'manifest':self.manifest}),('scent_card_variants.selected_photo_coverage',[self.missing]),('image_request.verify_chain',{'job':self.job,'role':'studio_alt'})]:
            p=patch(name,return_value=value);p.start();self.addCleanup(p.stop)
    def save_old(self):
        p=self.root/'old.json';p.write_text(json.dumps(self.oldasset));self.e['historical_asset']={'path':'old.json','sha256':desktop.sha(p)}
    def run_retirement(self,dry=False):return retirement.run(self.store,self.cfg,{self.job:{}},dry_run=dry)
    def test_exact_card_only_retirement_preserves_current_photos_cards_and_history(self):
        self.assertEqual(self.run_retirement(True)['files'][0]['status'],'planned')
        self.assertEqual(self.run_retirement()['files'][0]['status'],'local_retired');self.assertTrue(self.newdest.exists());self.assertTrue(self.fourthdest.exists());self.assertTrue(self.source.exists())
    def test_retained_sources_and_current_master_refused(self):
        for key,value in [('source_photo_role','hero'),('source_photo_role','extra'),('master_sha256','new-master')]:
            old=self.oldasset[key];self.oldasset[key]=value;self.save_old();self.assertEqual(self.run_retirement()['files'][0]['status'],'held');self.oldasset[key]=old;self.save_old()
    def test_stale_evidence_and_changed_product_scope_refused(self):
        (self.root/'old.json').write_text('{}');self.assertEqual(self.run_retirement()['files'][0]['status'],'held');self.save_old();self.e['job']='2026-10-05-morning'
        with self.assertRaises(ValueError):retirement.scope(self.cfg)
    def test_missing_failure_wrong_scent_layout_master_and_rendered_target_refused(self):
        for key,value in [('scent_key','other'),('layout_design','square-blur-r1'),('master_sha256','other'),('status','rendered'),('failure_evidence',{})]:
            original=copy.deepcopy(self.missing[key]);self.missing[key]=value;self.assertEqual(self.run_retirement()['files'][0]['status'],'held');self.missing[key]=original
    def test_closed_fourth_handoff_mandatory_even_without_fourth_cards(self):
        self.fourth['fourth_closed_box_required']=False;self.assertEqual(self.run_retirement()['files'][0]['status'],'held');self.fourth['fourth_closed_box_required']=True
        with self.store.connect() as c:c.execute("UPDATE desktop_transfers SET status='reserved' WHERE id='fourth-transfer'")
        self.assertEqual(self.run_retirement()['files'][0]['status'],'held')
    def test_wrong_remote_identity_and_current_slot_protected(self):
        for key in ('remote_id','parent_id','transfer_id'):
            original=self.e[key];self.e[key]='wrong';self.assertEqual(self.run_retirement()['files'][0]['status'],'held');self.e[key]=original
        self.j['delivery_files'].append({**self.oldasset,'asset_id':'selected','file':{'path':'historical.png','sha256':self.e['sha256']}});self.assertEqual(self.run_retirement()['files'][0]['status'],'held')
    def test_chain_role_and_job_cannot_be_forged(self):
        with patch('image_request.verify_chain',return_value={'job':self.job,'role':'hero'}):self.assertEqual(self.run_retirement()['files'][0]['status'],'held')
    def test_tombstone_only_selected_new_fourth_card_can_refill(self):
        self.run_retirement();a={**self.oldasset,'asset_id':'fresh','master_sha256':'new-master','file':self.a['file']}
        with self.store.connect() as c:
            with self.assertRaises(ValueError):retirement.retired_slot(c,self.j,a,root=self.root)
            self.j['delivery_files'].append(a);self.assertTrue(retirement.retired_slot(c,self.j,a,root=self.root))
            with self.assertRaises(ValueError):retirement.retired_slot(c,self.j,{**a,'file':{'sha256':self.e['sha256']}},root=self.root)

    def test_both_layouts_and_paired_scent_use_canonical_slots(self):
        for design in ('square-blur-r1','square-surround-r1'):
            self.oldasset.update(scent_card_design=design,notes_product='aventus-for-her',scent_key='aventus-for-her')
            self.missing.update(layout_design=design,notes_product='aventus-for-her',scent_key='aventus-for-her')
            self.missing['failure_evidence']={**self.missing,'error_type':'ValueError','traceback':'Recorded actual compositor failure'}
            self.e.update(slot=retirement.dd.asset_slot(self.oldasset),destination_name=desktop.readable_filename(self.oldasset,'.png'))
            self.save_old()
            self.assertEqual(card.validate_missing(self.store,self.j,self.e)['missing']['layout_design'],design)
    def test_recovery_present_reserved_path_is_not_deleted(self):
        b=retirement.plan(self.store,self.p,self.e,{self.job:{}});token=retirement.token_for(self.p,self.e)
        with self.store.connect() as c:c.execute('INSERT INTO scent_card_retirements VALUES(?,?,?,?)',(token,'reserved',json.dumps(b),'now'))
        self.assertEqual(retirement.recover(self.store)[0]['status'],'needs_attention');self.assertTrue(self.old.exists())
    def test_cloud_readback_requires_fourth_and_current_cards(self):
        self.run_retirement();token=retirement.token_for(self.p,self.e)
        request={'link_id':'personal','topn':100,'special_filter_query_str':"trashed = false and 'parent' in parents"}
        with self.assertRaises(ValueError):retirement.verify_cloud_absent(self.store,[token],request,{'structuredContent':{'results':[]}})

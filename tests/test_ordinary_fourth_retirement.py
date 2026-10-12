"""Isolated exact-receipt cleanup tests; no production state or Drive writes."""
import copy
import json
import unittest
from unittest.mock import patch
import test_scent_card_retirement as fixtures
from test_scent_card_retirement import desktop, retirement
import ordinary_fourth_retirement as fourth


class OrdinaryFourthTests(unittest.TestCase):
    def setUp(self):
        fixtures.RetirementTests.setUp(self)
        self.job='2026-10-08-midday'
        target=self.old.with_name(desktop.readable_filename({'role':'studio_alt','export_profile':'story'},'.png'))
        self.old.rename(target);self.old=target
        self.receipt=self.root/'missing.json'
        self.receipt.write_text(json.dumps({'job':self.job,'source':{'sha256':'master'}}))
        self.e.update(job=self.job,kind=fourth.KIND,slot='studio_alt:story',destination_name=target.name,
            allow_missing_replacement=True,missing_replacement_basis='User: replace delivered fourths too',
            missing_profile_receipt={'path':'missing.json','sha256':desktop.sha(self.receipt)})
        self.a.update(role='studio_alt',master_sha256='master',generation_binding='binding.json',
            export_manifest='manifest.json',fourth_closed_box_required=True,
            ordinary_photo_missing_receipt='missing.json',ordinary_photo_missing_receipt_sha256=desktop.sha(self.receipt),
            fourth_closed_box_gate={'ok':True,'revision':'fourth-closed-box-r1','context':'context','master_sha256':'master','sha256':desktop.sha(self.new)})
        for k in ('scent_card_design','photo_variant'):self.a.pop(k,None)
        self.j.update(id=self.job,review_context='context')
        with self.store.connect() as c:
            for token,slot,path in [('old-transfer','studio_alt:story',self.old),('new-transfer','studio_alt:square',self.newdest)]:
                b=json.loads(c.execute('SELECT body FROM desktop_transfers WHERE id=?',(token,)).fetchone()[0])
                b.update(job=self.job,slot=slot,destination_name=path.name,destination=str(path))
                c.execute('UPDATE desktop_transfers SET job=?,slot=?,body=? WHERE id=?',(self.job,slot,json.dumps(b),token))
                c.execute('UPDATE desktop_slots SET job=?,slot=? WHERE transfer_id=?',(self.job,slot,token))
        p=patch('ordinary_photo_missing.validate',return_value=['story']);self.validate=p.start();self.addCleanup(p.stop)

    def run_retirement(self,dry=False):return retirement.run(self.store,self.cfg,{self.job:{}},dry_run=dry)

    def test_exact_missing_fourth_retires_only_old_member_and_is_idempotent(self):
        self.assertEqual(self.run_retirement(True)['files'][0]['status'],'planned');self.assertTrue(self.old.exists())
        self.assertEqual(self.run_retirement()['files'][0]['status'],'local_retired')
        self.validate.assert_called();self.assertFalse(self.old.exists());self.assertTrue(self.newdest.exists());self.assertTrue(self.source.exists())
        self.assertEqual(self.run_retirement()['files'][0]['status'],'local_retired')

    def test_changed_product_job_other_roles_and_bad_kind_rejected(self):
        for key,value in [('job','2026-10-05-morning'),('slot','hero:story'),('slot','notes:square:with-studio-alt'),('kind','other'),('destination_name','other.png')]:
            original=self.e[key];self.e[key]=value
            with self.subTest(key=key,value=value),self.assertRaises(ValueError):retirement.scope(self.cfg)
            self.e[key]=original
        self.assertTrue(self.old.exists())

    def test_missing_gate_or_open_box_or_incomplete_handoff_holds(self):
        for change in ({'fourth_closed_box_required':False},{'fourth_closed_box_gate':{}},{'master_sha256':'other'}):
            old=copy.deepcopy(self.a);self.a.update(change)
            self.assertEqual(self.run_retirement()['files'][0]['status'],'held');self.a.clear();self.a.update(old)
        with self.store.connect() as c:c.execute("UPDATE desktop_transfers SET status='reserved' WHERE id='new-transfer'")
        self.assertEqual(self.run_retirement()['files'][0]['status'],'held');self.assertTrue(self.old.exists())

    def test_stale_missing_receipt_and_renderable_target_hold(self):
        self.receipt.write_text('{}');self.assertEqual(self.run_retirement()['files'][0]['status'],'held')
        self.receipt.write_text(json.dumps({'job':self.job,'source':{'sha256':'master'}}))
        self.validate.return_value=['feed'];self.assertEqual(self.run_retirement()['files'][0]['status'],'held')
        self.validate.side_effect=ValueError('Geometry changed');self.assertEqual(self.run_retirement()['files'][0]['status'],'held')
        self.assertTrue(self.old.exists())

    def test_all_current_slots_and_remote_ids_are_protected(self):
        current={**self.a,'export_profile':'story','file':{'path':'historical.png','sha256':self.e['sha256']}}
        self.j['delivery_files'].append(current)
        self.assertEqual(self.run_retirement()['files'][0]['status'],'held');self.assertTrue(self.old.exists())

    def test_exact_old_receipt_hash_parent_and_id_required(self):
        for field in ('remote_id','parent_id','sha256','transfer_id','replacement_signature'):
            old=self.e[field];self.e[field]='0'*64 if field=='sha256' else 'wrong'
            self.assertEqual(self.run_retirement()['files'][0]['status'],'held');self.e[field]=old
        self.assertTrue(self.old.exists())

    def test_recovery_never_unlinks_present_reserved_path(self):
        b=retirement.plan(self.store,self.p,self.e,{self.job:{}});token=retirement.token_for(self.p,self.e)
        with self.store.connect() as c:c.execute('INSERT INTO scent_card_retirements VALUES(?,?,?,?)',(token,'reserved',json.dumps(b),'now'))
        self.assertEqual(retirement.recover(self.store)[0]['status'],'needs_attention');self.assertTrue(self.old.exists())

    def test_tombstone_only_accepts_fresh_current_authenticated_member(self):
        self.run_retirement()
        fresh={**self.a,'asset_id':'fresh-story','export_profile':'story'}
        with self.store.connect() as c:
            with self.assertRaises(ValueError):retirement.retired_slot(c,self.j,fresh)
            self.j['delivery_files'].append(fresh)
            self.assertTrue(retirement.retired_slot(c,self.j,fresh))
            old={**fresh,'file':{'sha256':self.e['sha256']}}
            with self.assertRaises(ValueError):retirement.retired_slot(c,self.j,old)

    def test_cloud_absence_requires_current_fourth_not_only_cards(self):
        self.run_retirement();token=retirement.token_for(self.p,self.e)
        request={'link_id':'personal','topn':100,'special_filter_query_str':"trashed = false and 'parent' in parents"}
        response={'structuredContent':{'results':[]}}
        with self.assertRaisesRegex(ValueError,'replacement ID/name/size'):
            retirement.verify_cloud_absent(self.store,[token],request,response)
        response['structuredContent']['results']=[{'id':'new-id','title':self.newdest.name,'parent_ids':['parent'],'size':self.new.stat().st_size}]
        self.assertEqual(retirement.verify_cloud_absent(self.store,[token],request,response)['cloud_absent_from_parent_verified'],1)

    def test_cloud_absence_rejects_mixed_retirement_kinds(self):
        self.run_retirement();token=retirement.token_for(self.p,self.e)
        with self.store.connect() as c:
            b=json.loads(c.execute('SELECT body FROM scent_card_retirements WHERE id=?',(token,)).fetchone()[0])
            b['entry'].pop('kind');b['entry'].update(slot='notes:feed',remote_id='old-card')
            c.execute('INSERT INTO scent_card_retirements VALUES(?,?,?,?)',('card-token','local_retired',json.dumps(b),'now'))
        request={'link_id':'personal','topn':100,'special_filter_query_str':"trashed = false and 'parent' in parents"}
        response={'structuredContent':{'results':[]}}
        with self.assertRaisesRegex(ValueError,'Mixed ordinary-fourth'):
            retirement.verify_cloud_absent(self.store,[token,'card-token'],request,response)

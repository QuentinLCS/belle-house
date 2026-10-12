import copy
import json
import tempfile
import unittest
from pathlib import Path
from tests import image_fixtures as fx
from tests.scope_evidence import current_queue
from tests.test_four_photo_sets import VARIETY
import image_request
import photo_set
import desktop_delivery
import fifth_photo_qa
import scent_card_variants

FIVE = {**copy.deepcopy(VARIETY), 'studio_fifth': {
    'setting_family': 'suspended-glass-arch', 'support':'suspended',
    'pose':'rotated_in_plane', 'viewpoint':'close_frontal', 'subject_scale':'medium'}}

class FifthTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
        self.root=Path(self.tmp.name);fx.config(self.root);fx.ledger(self.root,[])
        current_queue(self,'fifth-job')
    def contract(self, **kw):
        return fx.r3_contract(self.root,'fifth-job','studio_fifth',variety=FIVE,
            revision='scene-contract-r5',posting_date='2026-10-05',packaging_visible=False,**kw)
    def test_prepare_bind_replay(self):
        path=self.contract();request=image_request.prepare(path,root=self.root)
        record=json.loads(request.read_text());prompt=(self.root/record['prompt_path']).read_text()
        self.assertEqual(record['compiler_revision'],'image-prompt-compiler-r4')
        self.assertIn('photo 5 of 5',prompt);self.assertIn('No retail box',prompt)
        master=fx.master(self.root/'fifth.png','orange')
        binding=image_request.bind(request,master,'test-tool','Exact request and input supplied for this test.',root=self.root)
        self.assertEqual(image_request.verify_chain(binding,root=self.root)['role'],'studio_fifth')
    def test_no_box_and_cutoff_enforced(self):
        p=self.contract();d=json.loads(p.read_text());d['packaging_visible']=True;p.write_text(json.dumps(d))
        with self.assertRaisesRegex(ValueError,'packaging_visible'):image_request.prepare(p,root=self.root)
        d['packaging_visible']=False;d['posting_date']='2026-10-04';p.write_text(json.dumps(d))
        with self.assertRaisesRegex(ValueError,'2026-10-05'):image_request.prepare(p,root=self.root)
    def test_fifth_requires_physical_diversity(self):
        p=self.contract();d=json.loads(p.read_text());d['composition']=d['set_variety']['studio'];d['set_variety']['studio_fifth']=d['composition'];p.write_text(json.dumps(d))
        with self.assertRaisesRegex(ValueError,'two typed'):image_request.prepare(p,root=self.root)
    def test_opt_in_leaves_old_jobs_and_handbags_unchanged(self):
        cfg={'fifth_photo_policy':{'enabled':True,'revision':photo_set.FIFTH_REVISION}}
        self.assertEqual(photo_set.required_roles({'date':'2026-10-05'},config=cfg),photo_set.FIFTH_ASSET_ROLES)
        for job in ({'date':'2026-10-04'},{'date':'2026-10-05','product_type':'handbag'}):
            self.assertNotIn('studio_fifth',photo_set.required_roles(job,config=cfg))
        self.assertNotIn('studio_fifth',photo_set.required_roles({'date':'2026-10-05'}))
        with self.assertRaisesRegex(ValueError,'require a perfume'):
            photo_set.required_roles({'date':'2026-10-04'},selected={'studio_fifth':True})
        with self.assertRaisesRegex(ValueError,'require a perfume'):
            photo_set.required_roles({'date':'2026-10-05','product_type':'handbag','photo_set_revision':'five-photos-r1'})
    def test_naming_explicit(self):
        asset={'role':'studio_alt','export_profile':'square'}
        self.assertIn('03b-',desktop_delivery.readable_filename(asset,'.png'))
        asset['delivery_naming_revision']='five-photos-r1'
        self.assertIn('04-studio-with-box',desktop_delivery.readable_filename(asset,'.png'))
        asset['role']='studio_fifth'
        self.assertIn('05-studio-no-box',desktop_delivery.readable_filename(asset,'.png'))
    def test_both_cards_for_fifth_required(self):
        selected=[{'role':r,'master_sha256':str(i)*64} for i,r in enumerate(photo_set.FIFTH_ASSET_ROLES)]
        variants=[{'scent_key':'scent','source_photo_role':'studio' if a['role']=='detail' else a['role'],
                   'master_sha256':a['master_sha256'],'layout_design':design}
                  for a in selected for design in scent_card_variants.DESIGNS]
        manifest={'revision':'scent-card-variants-r2','variants':variants}
        self.assertEqual(scent_card_variants.selected_photo_coverage(manifest,selected),[])
        variants.pop()
        with self.assertRaisesRegex(ValueError,'every selected master'):scent_card_variants.selected_photo_coverage(manifest,selected)
    def test_dashboard_recomputes_fifth_when_other_policies_disabled(self):
        from unittest.mock import Mock
        import dashboard
        from media_qa import release_ready
        asset={'role':'studio_fifth','master_sha256':'a'*64,'file':{'sha256':'b'*64},
               'fifth_photo_gate':{'ok':True,'context':'ctx','sha256':'b'*64,'master_sha256':'a'*64}}
        store=Mock();store.root=self.root;store.evidence.return_value={}
        job={'id':'fifth-job','date':'2026-10-05'}
        dashboard.Store.image_gates(store,job,[asset],{'studio_fifth':[asset]},'ctx',{})
        self.assertFalse(asset['fifth_photo_gate']['ok'])
        self.assertFalse(release_ready(asset,'ctx'))
    def test_missing_box_free_review_fails_closed(self):
        asset={'role':'studio_fifth','master_sha256':'m','file':{'sha256':'f'}}
        self.assertFalse(fifth_photo_qa.release_ready(asset,'ctx'))
        gate=fifth_photo_qa.evaluate({'id':'j'},asset,'ctx','m',None)
        self.assertFalse(gate['ok'])

if __name__=='__main__':unittest.main()

class AdditiveFifthTests(unittest.TestCase):
    def test_retain_four_mixed_historical_bindings_and_reject_changed_selection(self):
        from tests.test_photo_set_expansion import ExpansionTests
        import photo_set_expansion
        import set_palette_qa
        fixture=ExpansionTests();fixture.setUp();self.addCleanup(fixture.doCleanups)
        plan_path,_,_,finals=fixture.prepare()
        root=fixture.root;old=json.loads(plan_path.read_text())
        fourth=finals['studio_alt'][0]
        records=copy.deepcopy(old['existing_masters'])
        records['studio_alt']={'path':fourth['master_path'],'sha256':fourth['master_sha256'],
            'provenance':{'kind':'generation_binding','path':fourth['generation_binding'],'sha256':fx.sha(fourth['generation_binding'])},
            'observed':{'reviewer':'independent-fifth-reviewer','checked_at':'2026-10-04T10:00:00+07:00',
                'independent_review':True,'composition':FIVE['studio_alt'],
                'description':'Native fourth photograph inspected with authentic full bottle and closed box beside it.'}}
        entries=[{'scent_key':'test-perfume','source_photo_role':'studio' if r=='detail' else r,
                  'master_sha256':rec['sha256'],'layout_design':layout}
                 for r,rec in records.items() for layout in scent_card_variants.DESIGNS]
        cards=fx.write_json(root/'retained-four-cards.json',{'job':fixture.job,'revision':'scent-card-variants-r2','variants':entries})
        plan=fx.write_json(root/'fifth-expansion.json',{'revision':'photo-set-expansion-r2','job':fixture.job,
             'new_role':'studio_fifth','palette':old['palette'],'set_variety':FIVE,'existing_masters':records,
             'retained_card_manifest':{'path':str(cards),'sha256':fx.sha(cards)}})
        contract=fx.r3_contract(root,fixture.job,'studio_fifth',revision='scene-contract-r5',variety=FIVE,
             posting_date='2026-10-07',packaging_visible=False,photo_set_expansion={'path':str(plan),'sha256':fx.sha(plan)})
        request=image_request.prepare(contract,root=root);master=fx.master(root/'fifth.png','orange')
        binding=image_request.bind(request,master,'test-tool','Exact request and references supplied for fifth test.',root=root)
        finals['studio_fifth']=[{'master_path':str(master),'master_sha256':fx.sha(master),'generation_binding':str(binding)}]
        self.assertEqual(set_palette_qa.master_issues(root,finals),[])
        finals['studio_alt'][0]['master_sha256']='0'*64
        self.assertTrue(set_palette_qa.master_issues(root,finals))


class FifthMigrationTests(unittest.TestCase):
    def test_exact_id_rename_and_collision(self):
        import fifth_name_migration as m
        cloud={'id':'file','name':'03b-studio-alternative.png','parents':['parent'],'trashed':False}
        record={'receipt':{'remote_id':'file','destination_name':cloud['name'],'parent_id':'parent','sha256':'a'*64,'job':'job','slot':'studio_alt:square','asset_id':'asset'},
                'byte_readback':{'remote_id':'file','parent_id':'parent','sha256':'a'*64,'checked_at':'2026-10-04T10:00:00+07:00','method':'desktop_mount_readback'},
                'remote':cloud,'asset':{'role':'studio_alt','export_profile':'square','asset_id':'asset','file':{'sha256':'a'*64}},'parent_id':'parent',
                'suffix':'.png','job':'job','asset_slot':'studio_alt:square'}
        inventory={'parent_id':'parent','complete':True,'files':[cloud]}
        output=m.plan([record],[inventory]);op=output['operations'][0]
        self.assertEqual(op['remote_id'],'file');self.assertEqual(op['old_name'],cloud['name'])
        wrong=copy.deepcopy(record);wrong['asset']['role']='hero'
        with self.assertRaisesRegex(ValueError,'original receipt'):m.plan([wrong],[inventory])
        inventory['files'].append({'id':'collision','name':op['new_name']})
        with self.assertRaisesRegex(ValueError,'collision'):m.plan([record],[inventory])

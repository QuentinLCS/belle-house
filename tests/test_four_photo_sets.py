"""Future four-photo sets preserve historical three-photo replay and exact release gates."""
import copy
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from tests import image_fixtures as fx
from tests.scope_evidence import current_queue
from tests.test_set_palette_qa import SetPaletteTests, JOB
import image_request
import image_set_direction as direction
import photo_set
import set_palette_qa
import compose_image_set
import desktop_delivery

VARIETY = {**copy.deepcopy(fx.SET_VARIETY), 'studio_alt': {
    'setting_family': 'folded-metal-studio', 'support': 'cradled_in_material',
    'pose': 'lying_on_side', 'viewpoint': 'high_oblique', 'subject_scale': 'medium'}}


class FourPhotoContracts(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(); self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name); fx.config(self.root); fx.ledger(self.root, [])
        current_queue(self, 'new-job', 'old-job')

    def contract(self, role='studio_alt', **kw):
        return fx.r3_contract(self.root, 'new-job', role, variety=VARIETY,
                              revision='scene-contract-r4', **kw)

    def test_fourth_prepares_binds_and_passes_compositor_provenance(self):
        contract = self.contract()
        request = image_request.prepare(contract, root=self.root)
        record = json.loads(request.read_text())
        self.assertEqual(record['compiler_revision'], 'image-prompt-compiler-r3')
        self.assertIn('photo 4 of 4', (self.root/record['prompt_path']).read_text())
        master = fx.master(self.root/'master.png', 'cyan')
        binding = image_request.bind(request, master, 'test-tool', 'Exact request and references supplied for test.', root=self.root)
        with patch.object(compose_image_set, 'ROOT', self.root):
            proof = compose_image_set.photo_provenance(self.root, master, 'studio_alt', binding=binding,
                job='new-job', policy={'enforce':True,'accepted_scene_contract_revisions':['scene-contract-r3','scene-contract-r4']})
        self.assertEqual(proof['mode'], 'request_bound')

    def test_fourth_requires_complete_four_compositions_and_studio(self):
        path = self.contract(); data=json.loads(path.read_text())
        data['set_variety'].pop('extra'); path.write_text(json.dumps(data))
        with self.assertRaisesRegex(ValueError, 'every required role'):
            image_request.prepare(path, root=self.root)
        path = self.contract(scene={'setting_kind':'location'})
        with self.assertRaisesRegex(ValueError, 'studio photographs'):
            image_request.prepare(path, root=self.root)

    def test_palette_change_does_not_make_duplicate_studio_distinct(self):
        path=self.contract(); data=json.loads(path.read_text())
        data['composition']=copy.deepcopy(data['set_variety']['studio'])
        data['set_variety']['studio_alt']=data['composition']; data['palette']=['pink']
        path.write_text(json.dumps(data))
        with self.assertRaisesRegex(ValueError, 'two typed composition differences'):
            image_request.prepare(path,root=self.root)

    def test_legacy_prompt_and_compiler_stay_identical(self):
        path=fx.r3_contract(self.root,'old-job','hero')
        request=image_request.prepare(path,root=self.root); record=json.loads(request.read_text())
        self.assertEqual(record['compiler_revision'], image_request.COMPILER_REVISION)
        self.assertIn('photo 1 of 3', (self.root/record['prompt_path']).read_text())
        image_request.verify_request(request,root=self.root)
        data=json.loads(path.read_text()); data['set_variety']['studio_alt']=VARIETY['studio_alt'];path.write_text(json.dumps(data))
        with self.assertRaisesRegex(ValueError,'every required role'):
            direction.validate_scene_contract_r3(path,root=self.root)

    def test_exact_grandfathering_cannot_hide_selected_fourth_or_new_job(self):
        cfg={'photo_set_policy':{'enabled':True,'revision':photo_set.REVISION,'legacy_job_ids':['old']}}
        self.assertEqual(photo_set.required_roles({'id':'old'},config=cfg),photo_set.LEGACY_ASSET_ROLES)
        self.assertEqual(photo_set.required_roles({'id':'new'},config=cfg),photo_set.ASSET_ROLES)
        self.assertEqual(photo_set.required_roles({'id':'old'},config=cfg,selected={'studio_alt':[]}),photo_set.ASSET_ROLES)
        self.assertEqual(photo_set.required_roles({'id':'old','photo_set_revision':photo_set.REVISION}),photo_set.ASSET_ROLES)

    def test_four_real_masters_bind_one_shared_plan_and_palette(self):
        finals={}
        for role, colour in zip(photo_set.SOURCE_ROLES, ['navy','blue','cyan','silver']):
            contract=self.contract(role)
            request=image_request.prepare(contract,root=self.root)
            master=fx.master(self.root/f'{role}.png',colour)
            binding=image_request.bind(request,master,'test-tool','Exact request and references supplied for test.',root=self.root)
            asset_role='detail' if role=='studio' else role
            finals[asset_role]=[{'master_path':str(master.relative_to(self.root)),
                'master_sha256':fx.sha(master),'generation_binding':str(binding)}]
        self.assertEqual(set_palette_qa.master_issues(self.root,finals),[])
        finals['studio_alt'][0]['master_sha256']=finals['detail'][0]['master_sha256']
        self.assertIn('Four-photo set must use four distinct photograph masters',set_palette_qa.master_issues(self.root,finals))

    def test_card_manifest_cannot_silently_omit_fourth_photo(self):
        from scent_card_variants import selected_photo_coverage, DESIGN, SURROUND, DUAL_REVISION
        selected=[{'role':r,'master_sha256':str(i+1)*64} for i,r in enumerate(photo_set.ASSET_ROLES)]
        variants=[{'source_photo_role':'studio' if a['role']=='detail' else a['role'],
                   'layout_design':design,'master_sha256':a['master_sha256'],'asset_id':a['role']+design,'scent_key':'test-perfume'}
                  for a in selected for design in (DESIGN,SURROUND)]
        manifest={'revision':DUAL_REVISION,'variants':variants[:6]}
        with self.assertRaisesRegex(ValueError,'both layouts of every selected master'):
            selected_photo_coverage(manifest,selected)
        manifest['variants']=variants
        self.assertEqual(selected_photo_coverage(manifest,selected),[])
        manifest.update(variants=variants[:6],missing_variants=[{**v,'status':'blocked','error':'Cannot safely fit bottle'} for v in variants[6:]])
        missing=selected_photo_coverage(manifest,selected)
        self.assertEqual(len(missing),2)
        self.assertTrue(all(v['source_photo_role']=='studio_alt' for v in missing))
        paired={'revision':DUAL_REVISION,'variants':variants+[{**v,'scent_key':'second-perfume','asset_id':'second-'+v['asset_id']} for v in variants]}
        self.assertEqual(selected_photo_coverage(paired,selected),[])
        paired['variants'].pop()
        with self.assertRaisesRegex(ValueError,'every selected master'):
            selected_photo_coverage(paired,selected)
        manifest['missing_variants'][0]['master_sha256']='0'*64
        with self.assertRaisesRegex(ValueError,'every selected master'):
            selected_photo_coverage(manifest,selected)

    def test_legacy_notes_cannot_bypass_four_photo_card_coverage(self):
        import drive_delivery
        photos=[{'role':r,'asset_id':r,'export_profile':'square'} for r in photo_set.ASSET_ROLES]
        legacy={'role':'notes','asset_id':'legacy','export_profile':'square'}
        _, issues=drive_delivery.expand_formats([*photos,legacy],[*photos,legacy],self.root)
        self.assertIn('Four-photo sets require a current square scent-card primary covering both layouts',issues)
        _, old_issues=drive_delivery.expand_formats([*photos[:3],legacy],[*photos[:3],legacy],self.root)
        self.assertNotIn('Four-photo sets require a current square scent-card primary covering both layouts',old_issues)

    def test_filename_preserves_existing_names(self):
        self.assertEqual(desktop_delivery.readable_filename({'role':'extra','export_profile':'square'},'.png'),'03-scent-photo - Square - 1x1.png')
        self.assertEqual(desktop_delivery.readable_filename({'role':'studio_alt','export_profile':'square'},'.png'),'03b-studio-alternative - Square - 1x1.png')


class FourPhotoPalette(SetPaletteTests):
    def test_future_missing_fourth_blocks_existing_three_review(self):
        self.enable(advisory=True);self.review()
        self.config(photo_set_policy={'enabled':True,'revision':photo_set.REVISION,'legacy_job_ids':[]}, palette_qa_policy={'enforce':True,'revision':set_palette_qa.REVISION})
        j=self.j()
        self.assertIn('studio_alt',j['required_roles'])
        self.assertFalse(j['delivery_ready'])
        self.assertFalse(self.file(j,'hero')['palette_qa_gate']['ok'])

    def test_unselected_backfill_draft_preserves_three_photo_membership(self):
        self.enable(advisory=True);self.review()
        self.config(photo_set_policy={'enabled':True,'revision':photo_set.REVISION,'legacy_job_ids':[JOB]},
                    palette_qa_policy={'enforce':True,'revision':set_palette_qa.REVISION})
        draft={**copy.deepcopy(self.asset('extra')),'id':'unselected-fourth','role':'studio_alt','stage':'draft',
               'production_candidate':False}
        self.ev['assets'].append(draft);self.save();j=self.j()
        self.assertNotIn('studio_alt',j['required_roles'])
        self.assertTrue(self.file(j,'hero')['palette_qa_gate']['ok'])
        draft['stage']='final';self.save()
        self.assertIn('studio_alt',self.j()['required_roles'])

    def test_missing_scale_observation_blocks_advisory_and_discards_saved_gate(self):
        self.enable(advisory=True); self.review()
        from tests.test_advisory_visual_qa import ADVISORY
        self.config(palette_qa_policy={'enforce':True,'revision':set_palette_qa.REVISION},
            bottle_scale_policy={'enforce':True,'revision':'bottle-scale-r1','legacy_master_sha256s':[]},
            desktop_delivery={'advisory_visual_qa':ADVISORY})
        self.asset('hero')['bottle_scale_qa_required']=False
        self.asset('hero')['bottle_scale_qa_gate']={'ok':True}
        self.save(); j=self.j()
        self.assertFalse(j['delivery_ready'])
        self.assertTrue(self.file(j,'hero')['bottle_scale_qa_required'])
        self.assertFalse(self.file(j,'hero')['bottle_scale_qa_gate']['ok'])
        self.assertFalse(self.file(j,'hero')['release_qa_ok'])
        self.store.delivery_view=True
        self.assertFalse(self.j()['delivery_ready'])

    def test_four_observations_hashes_and_derivatives_all_bound(self):
        masters={r:str(i+1)*64 for i,r in enumerate(photo_set.ASSET_ROLES)}
        asset={'role':'studio_alt','master_sha256':masters['studio_alt'],'file':{'sha256':'f'*64}}
        review={'revision':set_palette_qa.REVISION,'job':'new','context':'ctx','masters':masters,
                'reviewer':'fresh-reviewer','checked_at':'2026-10-03T09:00:00+07:00',
                'observed':{r:'Actual image uses matching cyan and silver studio surfaces.' for r in (*photo_set.ASSET_ROLES,'comparison')},
                'outcome':'pass','diagnosis':'Four photographs share cyan and silver.'}
        args=({'id':'new'},asset,'ctx',{'revision':set_palette_qa.REVISION},masters,review)
        self.assertTrue(set_palette_qa.evaluate(*args)['ok'])
        review['observed'].pop('studio_alt')
        self.assertFalse(set_palette_qa.evaluate(*args)['ok'])
        review['observed']['studio_alt']='Actual image uses matching cyan and silver studio surfaces.'
        review['masters']={r:v for r,v in masters.items() if r!='studio_alt'}
        self.assertFalse(set_palette_qa.evaluate(*args)['ok'])

"""Isolated handbag request -> real file binding -> observed QA -> release checks."""
import copy
import hashlib
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from PIL import Image
from tests import image_fixtures as fx
from tests.test_four_photo_sets import VARIETY
import image_request
import image_qa
import bottle_scale_qa as scale
import export_media
import media_qa
from product_types import IDENTITY_FIELDS


class HandbagPhotoTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
        self.root=Path(self.tmp.name);fx.config(self.root);fx.ledger(self.root,[])
        self.context={'revision':'isolated-handbag-test'}
        self.policy={'revision':'image-observed-qa-r1','enforce':True,'accepted_scene_contract_revisions':['scene-contract-r4']}
        self.scale_policy={'revision':scale.REVISION,'enforce':True}

    def contract(self,role='hero'):
        p=fx.r3_contract(self.root,'bag-job',role,variety=VARIETY,revision='scene-contract-r4')
        d=json.loads(p.read_text());ref=self.root/'assets/products/test/front.jpg'
        identity={'product_type':'handbag','identity':{k:{'value':'verified '+k,'reference_ids':['front']} for k in IDENTITY_FIELDS},
                  'references':[{'id':'front','url':'https://brand.example/bag','creator':'Brand','permitted_use':'reference_only','path':str(ref.relative_to(self.root)),'sha256':fx.sha(ref),'views':['front']}]}
        d.update(product_type='handbag',product='Verified Brand Bag',handbag_views=['front'],handbag_identity=identity)
        d['materials'].update(opaque_regions='Leather body, woven handles and metal hardware',transmitting_regions='none')
        d['scene']['action']='The handbag lies on the garment with every visible handle contained.'
        d['crop_plan']={'subject':'Full handbag body, visible handles and straps in the shared safe region.'}
        # Make category-specific fixture prose honest rather than reuse bottle language.
        for key in ('scene','space','lighting'):
            d[key]=json.loads(json.dumps(d[key]).replace('bottle','handbag'))
        p.write_text(json.dumps(d));return p,d

    def bound(self):
        p,d=self.contract();request=fx.historical_request(p,root=self.root)
        master=fx.master(self.root/'master.png','brown')
        binding=image_request.bind(request,master,'fixture-tool','Isolated simulated generation with exact references.',root=self.root)
        chain=image_request.verify_chain(binding,root=self.root)
        return p,d,request,master,binding,chain

    def fixture(self):
        p,d,request,master,binding,chain=self.bound();box=[500,240,948,850];size=[1448,1086]
        g=export_media.geometry(size,[1086,1086],[v/size[i%2] for i,v in enumerate(box)],subject_box=[v/size[i%2] for i,v in enumerate(box)])
        output=self.root/'square.png';Image.open(master).crop(g['crop_box_pixels']).save(output)
        manifest=fx.write_json(self.root/'exports.json',{'exports':[{'source':'master.png','source_sha256':fx.sha(master),'source_info':{'kind':'image','size':size},'output_sha256':fx.sha(output),'profile':'square','geometry':g}]})
        a={'asset_id':'bag-hero','role':'hero','product_type':'handbag','master_sha256':fx.sha(master),'generation_binding':str(binding),'export_manifest':'exports.json','export_profile':'square','file':{'sha256':fx.sha(output)},'image_qa_required':True,'bottle_scale_qa_required':True}
        observation='Independent fixture observation describes actual stitching, attached shadows and physical surfaces.'
        obs={k:{'observation':observation,'outcome':'pass'} for k in image_qa.OBSERVED_SECTIONS}
        obs.update(master_sha256=fx.sha(master),request_id=chain['request_id'],scene_contract_sha256=chain['contract_sha256'],outcome='pass',diagnosis='Isolated QA fixture, not a production visual review.')
        obs['lighting']['intended']=d['lighting']['dominant_effect'];obs['scene_transmission']['opaque_confirmed']=True
        obs['crop_context']['profiles_inspected']=['square'];obs['set_comparison']['masters']={'hero':fx.sha(master)};obs['week_comparison']['compared']=[]
        obs['handbag_identity']={k:{'observation':observation,'outcome':'pass'} for k in IDENTITY_FIELDS}
        obs['handbag_identity']['views']={'observed_views':['front'],'observation':observation,'outcome':'pass'}
        obs['bottle_scale']={'master_sha256':fx.sha(master),'source_size':size,'source_box_pixels':box,'body_box_pixels':[500,350,948,850],
            'component_boxes_pixels':{'body':[500,350,948,850],'handles':[610,240,830,400],'straps':None},
            'not_visible':{'straps':'No separate strap visible in this inspected front pose.'},'visibility_evidence':{'straps':{'basis':'not_visible_in_reviewed_pose','reference_ids':['front']}},
            'product_type':'handbag','includes_visible_handles_and_straps':True,'export_manifest_sha256':fx.sha(manifest),'reviewer':'independent-test-fixture','independent_review':True,'checked_at':'2026-10-03T10:00:00Z'}
        a['qa']={'status':'passed','sha256':fx.sha(output),'context':self.context,'image_qa_revision':self.policy['revision'],'checked_at':'2026-10-03T10:00:00Z','observed':obs,'known_defects':[]}
        job={'id':'bag-job','date':'2026-10-07','product_type':'handbag','handbag_identity':d['handbag_identity']}
        return a,job,d

    def gates(self,a,j):
        a['image_qa_gate']=image_qa.evaluate(self.root,j,a,self.context,self.policy,{'hero':a['master_sha256']},{'entries':[]},{})
        a['bottle_scale_qa_gate']=scale.evaluate(self.root,j,a,self.context,self.scale_policy)
        return media_qa.release_ready(a,self.context)

    def test_prepare_bind_exact_qa_and_release(self):
        a,j,d=self.fixture();self.assertTrue(self.gates(a,j),(a['image_qa_gate'],a['bottle_scale_qa_gate']))
        j['handbag_identity']=copy.deepcopy(j['handbag_identity']);j['handbag_identity']['identity']['variant']['value']='another variant'
        self.assertFalse(self.gates(a,j));self.assertIn('current selected product',' '.join(a['image_qa_gate']['issues']))

    def test_each_of_four_roles_compiles_category_prompt(self):
        for role in VARIETY:
            p,d=self.contract(role);body,prompt,_,_=image_request.build_request(p,root=self.root)
            self.assertEqual(body['compiler_revision'],'image-prompt-compiler-handbag-r1')
            self.assertNotIn('bottle',prompt.lower());self.assertIn('of 4',prompt);self.assertIn('handles',prompt)

    def test_export_category_is_derived_from_bound_source(self):
        p,d,request,master,binding,chain=self.bound()
        spec=fx.write_json(self.root/'export-spec.json',{'output_dir':'exports','assets':[{
            'id':'hero','source':'master.png','generation_binding':str(binding),
            'subject_box':[.35,.25,.65,.75],'protected_box':[.35,.25,.65,.75],'profiles':['square']} ]})
        with patch.object(export_media,'ROOT',self.root):
            plan=export_media.build_plan(spec)
            self.assertEqual(plan['exports'][0]['product_type'],'handbag')
            self.assertEqual(plan['exports'][0]['generation_binding_sha256'],fx.sha(binding))
            bad=json.loads(spec.read_text());bad['assets'][0]['product_type']='perfume';spec.write_text(json.dumps(bad))
            with self.assertRaisesRegex(ValueError,'category differs'):export_media.build_plan(spec)

    def test_current_handbag_cannot_use_legacy_exemption(self):
        a,j,d=self.fixture();self.scale_policy['legacy_master_sha256s']=[a['master_sha256']]
        self.assertTrue(scale.required(self.scale_policy,j,a))
        a.pop('generation_binding')
        legacy={(j['id'],a['asset_id']):{'job':j['id'],'role':a['role'],'sha256':a['file']['sha256'],'master_sha256':a['master_sha256']}}
        gate=image_qa.provenance_ready(self.root,j,a,self.context,self.policy,legacy)
        self.assertFalse(gate['ok'])

    def test_unseen_views_and_unbound_identity_reference_rejected(self):
        p,d=self.contract();d['handbag_views']=['back'];p.write_text(json.dumps(d))
        with self.assertRaisesRegex(ValueError,'requested views'):fx.historical_request(p,root=self.root)
        d['handbag_views']=['front'];d['product_inputs'][0]['model_input']=False;p.write_text(json.dumps(d))
        with self.assertRaisesRegex(ValueError,'bound model input'):fx.historical_request(p,root=self.root)

    def test_missing_component_and_long_strap_tiny_body_fail(self):
        a,j,d=self.fixture();o=a['qa']['observed']['bottle_scale'];o['includes_visible_handles_and_straps']=False
        self.assertFalse(self.gates(a,j));o['includes_visible_handles_and_straps']=True
        o['body_box_pixels']=[680,500,760,580];o['component_boxes_pixels']['body']=o['body_box_pixels'];o['component_boxes_pixels']['straps']=o['source_box_pixels']
        self.assertFalse(self.gates(a,j));self.assertIn('too small',' '.join(a['bottle_scale_qa_gate']['issues']))

    def test_actual_unseen_view_and_category_downgrade_fail(self):
        a,j,d=self.fixture();a['qa']['observed']['handbag_identity']['views']['observed_views']=['back']
        self.assertFalse(self.gates(a,j));a['product_type']='perfume'
        self.assertFalse(self.gates(a,j));self.assertIn('category differs',' '.join(a['image_qa_gate']['issues']))

    def test_unknown_optional_facts_need_honest_observations(self):
        p,d=self.contract();d['handbag_identity']['identity']['size']={'status':'unknown','value':'unknown','reference_ids':[]};p.write_text(json.dumps(d))
        _,prompt,_,_=image_request.build_request(p,root=self.root);self.assertIn('UNKNOWN FEATURES: size',prompt)
        from handbag_photo import observed_identity_issues
        obs={'handbag_identity':{k:{'observation':'A sufficiently detailed independent fixture observation.','outcome':'pass'} for k in IDENTITY_FIELDS}}
        obs['handbag_identity']['views']={'observed_views':['front'],'observation':'Only the reference-supported front is visible.','outcome':'pass'}
        self.assertTrue(observed_identity_issues(obs,d));obs['handbag_identity']['size']['unknown_not_invented']=True
        self.assertEqual(observed_identity_issues(obs,d),[])

    def test_legacy_untyped_and_explicit_perfume_prompts_equal(self):
        for rev in ('scene-contract-r3','scene-contract-r4'):
            kwargs={'revision':rev};kwargs.update({'variety':VARIETY} if rev.endswith('r4') else {})
            p=fx.r3_contract(self.root,'legacy-job','hero',**kwargs);body,prompt,request_id,d=image_request.build_request(p,root=self.root)
            explicit=copy.deepcopy(d);explicit['product_type']='perfume'
            self.assertEqual(image_request.compile_prompt(explicit,d['product'],body['model_inputs']),prompt)
            self.assertNotIn('product_type',body)
            self.assertEqual(body['compiler_revision'],'image-prompt-compiler-r3' if rev.endswith('r4') else 'image-prompt-compiler-r2')
            # Existing prepared bytes remain verifiable after the handbag extension.
            request=fx.historical_request(p,root=self.root);before=request.read_bytes();image_request.verify_request(request,root=self.root);self.assertEqual(request.read_bytes(),before)

    def test_unknown_category_rejected(self):
        p,d=self.contract();d['product_type']='shoe';p.write_text(json.dumps(d))
        with self.assertRaisesRegex(ValueError,'Unsupported'):fx.historical_request(p,root=self.root)

if __name__=='__main__':unittest.main()

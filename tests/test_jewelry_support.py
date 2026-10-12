"""Jewelry identity, four-role chains, truthful cards and fail-closed video dispatch."""
import copy
import json
import unittest
from unittest.mock import patch
from pathlib import Path
from tests import test_handbag_photo as bag_tests
from tests import test_product_details as detail_tests
from tests.test_four_photo_sets import VARIETY
from tests import image_fixtures as fx
import product_types as pt
import product_details as details
import image_request
import image_qa
import bottle_scale_qa as scale
import export_media
import photo_set
import video_request_contract
import folder_names
import desktop_delivery


class JewelryPhotoTests(unittest.TestCase):
    def setUp(self):
        bag_tests.HandbagPhotoTests.setUp(self)
        isolated = patch('drive_reference_review.validate', return_value=[])
        isolated.start(); self.addCleanup(isolated.stop)
    bound = bag_tests.HandbagPhotoTests.bound
    gates = bag_tests.HandbagPhotoTests.gates

    def contract(self, role='hero'):
        p,d=bag_tests.HandbagPhotoTests.contract(self,role)
        old=d.pop('handbag_identity');d.pop('handbag_views')
        d=json.loads(json.dumps(d).replace('handbag','bracelet').replace('Handbag','Bracelet'))
        identity={'product_type':'jewelry','references':old['references'],
                  'identity':{k:{'value':'verified '+k,'reference_ids':['front']} for k in pt.JEWELRY_IDENTITY_FIELDS}}
        d.update(product_type='jewelry',product='Exact verified bracelet',jewelry_identity=identity,jewelry_views=['front'])
        d['materials'].update(opaque_regions='Authenticated metal bracelet',transmitting_regions='none')
        d['scene']['action']='The complete bracelet rests on the surface with its reference-visible closure.'
        d['crop_plan']={'subject':'Complete authentic bracelet silhouette inside the shared safe region.'}
        p.write_text(json.dumps(d));return p,d

    def fixture(self):
        # Reuse chain/geometry setup, replacing bag anatomy with independent bracelet evidence.
        p,d,request,master,binding,chain=self.bound()
        box=[500,240,948,850];size=[1448,1086]
        g=export_media.geometry(size,[1086,1086],[v/size[i%2] for i,v in enumerate(box)],subject_box=[v/size[i%2] for i,v in enumerate(box)])
        from PIL import Image
        output=self.root/'square.png';Image.open(master).crop(g['crop_box_pixels']).save(output)
        manifest=fx.write_json(self.root/'exports.json',{'exports':[{'source':'master.png','source_sha256':fx.sha(master),'source_info':{'kind':'image','size':size},'output_sha256':fx.sha(output),'profile':'square','geometry':g}]})
        a={'asset_id':'bracelet-hero','role':'hero','product_type':'jewelry','master_sha256':fx.sha(master),'generation_binding':str(binding),'export_manifest':'exports.json','export_profile':'square','file':{'sha256':fx.sha(output)},'image_qa_required':True,'bottle_scale_qa_required':True}
        observation='Independent fixture inspection verifies authentic complete bracelet form and supported surfaces.'
        obs={k:{'observation':observation,'outcome':'pass'} for k in image_qa.OBSERVED_SECTIONS}
        obs.update(master_sha256=fx.sha(master),request_id=chain['request_id'],scene_contract_sha256=chain['contract_sha256'],outcome='pass',diagnosis='Simulated fixture only; never production visual approval.')
        obs['lighting']['intended']=d['lighting']['dominant_effect'];obs['scene_transmission']['opaque_confirmed']=True
        obs['crop_context']['profiles_inspected']=['square'];obs['set_comparison']['masters']={'hero':fx.sha(master)};obs['week_comparison']['compared']=[]
        obs['jewelry_identity']={k:{'observation':observation,'outcome':'pass'} for k in pt.JEWELRY_IDENTITY_FIELDS}
        obs['jewelry_identity']['views']={'observed_views':['front'],'observation':observation,'outcome':'pass'}
        obs['bottle_scale']={'master_sha256':fx.sha(master),'source_size':size,'source_box_pixels':box,
            'product_type':'jewelry','includes_complete_bracelet':True,
            'closure_visibility':{'visible':True,'reference_ids':['front'],'observation':observation},
            'export_manifest_sha256':fx.sha(manifest),'reviewer':'independent-test-fixture','independent_review':True,'checked_at':'2026-10-03T10:00:00Z'}
        a['qa']={'status':'passed','sha256':fx.sha(output),'context':self.context,'image_qa_revision':self.policy['revision'],'checked_at':'2026-10-03T10:00:00Z','observed':obs,'known_defects':[]}
        return a,{'id':'bag-job','date':'2026-10-07','product_type':'jewelry','jewelry_identity':d['jewelry_identity']},d

    def test_all_four_prompt_roles_and_replay(self):
        for role in VARIETY:
            p,d=self.contract(role);body,prompt,_,_=image_request.build_request(p,root=self.root)
            self.assertEqual(body['product_type'],'jewelry');self.assertEqual(body['compiler_revision'],'image-prompt-compiler-jewelry-r1')
            self.assertIn('of 4',prompt)
            for text in ('handbag','handles','straps','leather','scent studio','bottle'):
                self.assertNotIn(text,prompt.lower())
            request=fx.historical_request(p,root=self.root);image_request.verify_request(request,root=self.root)
        self.assertEqual(photo_set.required_roles({'product_type':'jewelry'}),photo_set.ASSET_ROLES)

    def test_outpaint_appendix_binds_bracelet_anatomy_and_original_identity(self):
        import os
        p,d,request,master,binding,chain=self.bound()
        edited=copy.deepcopy(d)
        edited['edit_source']={'path':os.path.relpath(master.resolve(),p.parent.resolve()),'sha256':fx.sha(master),
            'generation_binding':os.path.relpath(binding.resolve(),p.parent.resolve()),'generation_binding_sha256':fx.sha(binding),
            'use':'composition_outpaint_only','identity_authority':False,
            'preserve':'Preserve the complete bracelet silhouette, its metal finish and existing physical support.',
            'operation':'Extend only the actual surrounding photographic background beyond the source edges.'}
        path=p.parent/'jewelry-outpaint.json';path.write_text(json.dumps(edited))
        body,prompt,_,_=image_request.build_request(path,root=self.root)
        appendix=prompt.split('EDIT SOURCE (')[1]
        self.assertIn('depicted bracelet',appendix);self.assertIn('its bracelet',appendix)
        self.assertNotIn('bottle',appendix);self.assertNotIn('handbag',appendix)
        self.assertEqual(body['model_inputs'][-1]['sha256'],fx.sha(master))
        self.assertEqual(body['edit_source']['identity_authority'],False)
        prepared=fx.historical_request(path,root=self.root);image_request.verify_request(prepared,root=self.root)
        edited['jewelry_identity']['identity']['variant']['value']='another bracelet'
        path.write_text(json.dumps(edited))
        with self.assertRaisesRegex(ValueError,'jewelry identity differs'):
            image_request.build_request(path,root=self.root)

    def test_current_identity_cannot_drift_or_use_legacy(self):
        a,j,d=self.fixture();self.assertTrue(self.gates(a,j),(a.get('image_qa_gate'),a.get('bottle_scale_qa_gate')))
        j['jewelry_identity']=copy.deepcopy(j['jewelry_identity']);j['jewelry_identity']['identity']['variant']['value']='wrong variant'
        self.assertFalse(self.gates(a,j));self.assertIn('identity differs',' '.join(a['image_qa_gate']['issues']))
        a.pop('generation_binding');self.assertFalse(self.gates(a,j))

    def test_classifier_and_original_hash_cannot_guess_or_drift(self):
        self.assertEqual(pt.classify_schedule_product('Exact gold bracelet'), 'jewelry')
        self.assertEqual(pt.classify_schedule_product('ambiguous luxury name', explicit='jewellery'), 'jewelry')
        self.assertIsNone(pt.classify_schedule_product('Gucci'))
        p,d=self.contract();identity=d['jewelry_identity']
        ref=self.root/identity['references'][0]['path'];ref.write_bytes(ref.read_bytes()+b'changed')
        with self.assertRaisesRegex(ValueError,'bytes changed'):pt.validate_jewelry_identity(identity,self.root)

    def test_source_unknown_missing_views_and_perfume_leakage(self):
        p,d=self.contract();identity=d['jewelry_identity']
        for key in ('scent_assessment','scent_notes','note_tiers','concentration'):
            bad=copy.deepcopy(identity);bad[key]='fabricated'
            with self.assertRaises(ValueError):pt.validate_jewelry_identity(bad,self.root)
        bad=copy.deepcopy(identity);bad['identity']['handles']={'value':'invented bag anatomy','reference_ids':['front']}
        with self.assertRaisesRegex(ValueError,'Unsupported jewelry identity'):pt.validate_jewelry_identity(bad,self.root)
        for field in ('brand','model','variant','material','color'):
            bad=copy.deepcopy(identity);bad['identity'][field]={'status':'unknown','value':'unknown','reference_ids':[]}
            with self.assertRaises(ValueError):pt.validate_jewelry_identity(bad,self.root)
        identity['identity']['closure']={'status':'unknown','value':'unknown','reference_ids':[]}
        self.assertIs(pt.validate_jewelry_identity(identity,self.root),identity)
        with self.assertRaisesRegex(ValueError,'requested views'):pt.validate_jewelry_identity(identity,self.root,['back'])
        obs={'product_type':'jewelry','includes_complete_bracelet':True,'closure_visibility':{'visible':False,'reference_ids':[],'observation':'The unseen closure is concealed in this actual inspected pose.','unknown_not_invented':True}}
        self.assertTrue(scale.jewelry_measurement(obs,identity));obs['closure_visibility']['visible']=True
        with self.assertRaises(ValueError):scale.jewelry_measurement(obs,identity)

    def test_export_category_and_complete_measurement(self):
        p,d,request,master,binding,chain=self.bound()
        spec=fx.write_json(self.root/'spec.json',{'output_dir':'exports','assets':[{'id':'hero','source':'master.png','generation_binding':str(binding),'subject_box':[.35,.25,.65,.75],'protected_box':[.35,.25,.65,.75],'profiles':['square']}]})
        with patch.object(export_media,'ROOT',self.root):
            self.assertEqual(export_media.build_plan(spec)['exports'][0]['product_type'],'jewelry')
            bad=json.loads(spec.read_text());bad['assets'][0]['product_type']='handbag';spec.write_text(json.dumps(bad))
            with self.assertRaisesRegex(ValueError,'category differs'):export_media.build_plan(spec)

    def test_complete_bracelet_measurement_cannot_be_omitted(self):
        a,j,d=self.fixture();a['qa']['observed']['bottle_scale']['includes_complete_bracelet']=False
        self.assertFalse(self.gates(a,j))

    def test_video_pending_and_exact_product_route(self):
        with self.assertRaisesRegex(ValueError,'explicitly pending'):video_request_contract.compile_contract({'product_type':'jewelry'},{},self.root)
        j={'id':'j','product_type':'jewelry'};route={'level':'product','product_type':'jewelry','id':'real'}
        self.assertEqual(folder_names.resolve_route({'j':route},j,{}),route)
        self.assertIsNone(folder_names.resolve_route({'j':{**route,'product_type':'handbag'}},j,{}))
        self.assertIn('product-details',desktop_delivery.readable_filename({'role':'notes','product_type':'jewelry','card_kind':'product_details','product_key':'j','export_profile':'square','photo_variant':'studio'},'.png'))


class JewelryDetailsTests(unittest.TestCase):
    write=detail_tests.ProductDetails.write
    def setUp(self):
        detail_tests.ProductDetails.setUp(self)
        product=json.loads((self.root/'product.json').read_text());product['product_type']='jewelry'
        product['identity']={k:{'value':'Verified '+k,'reference_ids':['official']} for k in pt.JEWELRY_IDENTITY_FIELDS}
        for field,value in [('material','Vàng đã xác minh'),('closure','Khóa đã xác minh')]:
            product['identity'][field].update(value_vi=value,translation_review={'source_value':product['identity'][field]['value'],'value_vi':value,'reviewer':'independent-fixture','checked_at':'2026-10-06T01:00:00Z','independent_review':True})
        self.write('product.json',product);self.spec.update(product_type='jewelry',product_key='fixture-bracelet')
        self.spec['product']['sha256']=details.sha(self.root/'product.json')
        for group,field in zip(self.spec['groups'],('material','closure')):
            fact=group['facts'][0];fact.update(id=field,identity_field=field,label_vi=product['identity'][field]['value_vi'])
        self.write('details.json',self.spec);self.compiled=details.compile_spec(self.root/'details.json',self.root/'jewelry-compiled',self.root);self.notes=json.loads(self.compiled.read_text())
    def test_both_real_layouts_without_fragrance_metadata(self):
        # Existing renderer test checks real PNGs, 360px derivative, exact one-ink and 50/50 split.
        with patch.object(details,'validate_source_identity'):
            # Existing test expects handle id only; use an equivalent local alias for assertion.
            from tests.test_product_details import blur, surround, compositor
            n=self.notes;scene=self.root/'scene.png';logo=self.root/'logo.png'
            from PIL import Image
            evidence={'source':{'crop':[0,0,1440,1440],'protected_box':[100,400,500,1000]},'scene':{'size':[1440,1440]},'card_scene_sha256':'fixture'}
            with patch.object(blur,'_background',return_value=(Image.open(scene).convert('RGB'),evidence,187.2)):
                record=blur.render(scene,logo,n['layers'],(1440,1440),self.root/'jewelry-blur.png',n['title'],n['subtitle'],n['palette'],descriptions=n['descriptions'],extension_path=self.root/'receipt.json',edge_padding_ratio=.065,layout_template='fixed-r67')
            self.assertEqual(record['product_type'],'jewelry');self.assertEqual(record['panel_split_normalized'],.5);self.assertNotIn('sensory_descriptions',record)
            spec={'job':'fixture','variant':'context','source_asset_id':'fixture-hero','source_role':'hero','source':{'path':str(scene),'sha256':details.sha(scene)},'source_receipt':str(self.root/'receipt.json'),'notes_spec':str(self.compiled),'logo':str(logo),'output_dir':str(self.root/'jewelry-surround'),'edge_padding_ratio':.065,**details.metadata(self.root/'details.json',self.spec,self.root)}
            self.write('surround.json',spec);evidence={k:spec[k] for k in ['job','variant','source_asset_id','source_role']};evidence.update(native_subject_box=[560,380,880,1100],native_protected_box=[550,370,890,1110],card_scene_sha256='fixture',source_receipt_path=str(self.root/'receipt.json'),source_receipt_sha256=details.sha(self.root/'receipt.json'))
            with patch.object(surround,'verify_source',return_value=(Image.open(scene).convert('RGB'),evidence)):
                output=surround.render(self.root/'surround.json')
            receipt=json.loads((output.parent.parent/'notes-layouts.json').read_text())[0]
            self.assertEqual(receipt['product_type'],'jewelry');self.assertNotIn('scent_key',receipt)
            self.assertTrue((output.parent/'square-360.png').exists())
    def test_no_handles_notes_unknown_or_foreign_category_facts(self):
        for field in ('handles','scent_notes'):
            bad=copy.deepcopy(self.spec);bad['groups'][1]['facts'][0]['identity_field']=field;self.write('bad.json',bad)
            with self.assertRaises(ValueError):details.load_spec(self.root/'bad.json',self.root)
        bad=copy.deepcopy(self.spec);bad['product_type']='handbag';self.write('bad.json',bad)
        with self.assertRaisesRegex(ValueError,'category differ'):details.load_spec(self.root/'bad.json',self.root)
    def test_same_category_other_bracelet_cannot_supply_fact_sheet(self):
        original=json.loads((self.root/'product.json').read_text())
        other=copy.deepcopy(original);other['identity']['model']['value']='Another bracelet'
        self.write('other.json',other);spec=copy.deepcopy(self.spec);spec['product']={'path':'other.json','sha256':details.sha(self.root/'other.json')};self.write('other-details.json',spec)
        self.write('binding.json',{})
        with patch('image_request.verify_chain',return_value={'contract':{'product_type':'jewelry','jewelry_identity':original}}):
            with self.assertRaisesRegex(ValueError,'identity differs'):
                details.validate_source_identity(details.metadata(self.root/'other-details.json',spec,self.root),{'original_binding':{'path':'binding.json','sha256':details.sha(self.root/'binding.json')}},self.root/'scene.png',self.root)

if __name__=='__main__':unittest.main()

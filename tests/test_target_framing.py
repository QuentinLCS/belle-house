"""Target planning agrees with real strict format helpers; historical requests stay immutable."""
import copy, json, math, sys, tempfile, unittest
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
import image_crop_guide as guide
import generation_framing as framing
import image_request as request
from complete_card_family import choose_crop
from scent_card_geometry import side_geometry, surround_zones
from export_media import geometry

TARGET={'width_fraction':.23,'height_fraction':.52}
class TargetTests(unittest.TestCase):
    def contract(self,root,kind='perfume'):
        p=root/'guide.png';guide.render(p,product_type=kind,revision=guide.TARGET_REVISION,target_footprint=TARGET)
        return {'revision':'scene-contract-r5','photo_workflow_revision':'all-items-five-r1','photo_set_revision':'five-photos-r1','delivery_naming_revision':'five-photos-r1','posting_date':'2026-10-12','product_type':kind,'prompt_profile':request.DIRECT_PROFILE_V6,'framing_target':dict(TARGET),'framing_target_basis':'Composition envelope planned from inspected authentic complete-item and contact proportions.','framing_guidance':{'revision':guide.TARGET_REVISION,'master_size':[1536,1152],'product_type':kind},'crop_guide':[{'path':'guide.png','sha256':guide.sha(p),'metadata':{'path':'guide.json','sha256':guide.sha(p.with_suffix('.json'))}}]},p
    def test_real_helpers_agree_and_cards_are_perfume_only(self):
        profiles=json.loads((guide.ROOT/'config/export-profiles.json').read_text())['profiles']
        for width,height in [(344,258),(1448,1086),(1536,1152),(2048,1536)]:
            for kind in ['perfume','handbag','jewelry']:
                m=guide.metadata(width,height,kind,revision=guide.TARGET_REVISION,target_footprint={'width_fraction':.21 if width==344 else .23,'height_fraction':.52});box=m['target_footprint_box'];norm=m['target_footprint_normalized']
                for p in profiles.values():geometry((width,height),p['size'],protected=norm,subject_box=norm,mode='crop')
                if kind=='perfume':
                    for design,check in [('square-blur-r1',side_geometry),('square-surround-r1',surround_zones)]:
                        crop=choose_crop((width,height),box,box,design);check(height,[v-crop[i%2] for i,v in enumerate(box)])
                else:self.assertFalse(m['card_crops']);self.assertGreater(m['maximum_union_fraction'][0],.35)
                self.assertAlmostEqual((box[2]-box[0])/(box[3]-box[1]),m['envelope_pixel_aspect_ratio'])
    def test_invalid_targets_and_tampered_guide_rejected(self):
        for value in [0,-.1,1,True,float('nan'),float('inf'),.9]:
            with self.assertRaises(ValueError):guide.metadata(revision=guide.TARGET_REVISION,target_footprint={'width_fraction':value,'height_fraction':.52})
        with self.assertRaises(ValueError):guide.metadata(revision=guide.TARGET_REVISION,target_footprint={'width_fraction':.23})
        with tempfile.TemporaryDirectory() as td:
            root=Path(td);d,p=self.contract(root);framing.validate(d,root/'c.json',root,True)
            changed=copy.deepcopy(d);changed['framing_target']['height_fraction']=.51
            with self.assertRaisesRegex(ValueError,'metadata differs'):framing.validate(changed,root/'c.json',root,True)
            from PIL import Image
            im=Image.open(p);im.putpixel((750,570),(0,0,0));im.save(p);d['crop_guide'][0]['sha256']=guide.sha(p)
            mp=p.with_suffix('.json');m=json.loads(mp.read_text());m['sha256']=guide.sha(p);mp.write_text(json.dumps(m));d['crop_guide'][0]['metadata']['sha256']=guide.sha(mp)
            with self.assertRaisesRegex(ValueError,'pixels differ'):framing.validate(d,root/'c.json',root)
    def test_profile_pair_and_enrollment_gate(self):
        with tempfile.TemporaryDirectory() as td:
            root=Path(td);d,p=self.contract(root)
            changed=copy.deepcopy(d);changed['prompt_profile']=request.DIRECT_PROFILE_V5
            with self.assertRaisesRegex(ValueError,'requires target-footprint profile'):framing.validate(changed,root/'c.json',root,True)
            changed=copy.deepcopy(d);changed['framing_target_basis']=''
            with self.assertRaisesRegex(ValueError,'sourced composition basis'):framing.validate(changed,root/'c.json',root)
            changed=copy.deepcopy(d);changed.pop('photo_workflow_revision')
            with self.assertRaises(ValueError):framing.validate(changed,root/'c.json',root)
            changed=copy.deepcopy(d);changed['framing_guidance']['revision']=guide.PRIMARY_REVISION
            with self.assertRaisesRegex(ValueError,'requires target-footprint guide'):framing.validate(changed,root/'c.json',root)
    def test_original_input_order_and_prompt_authority(self):
        with tempfile.TemporaryDirectory() as td:
            root=Path(td);d,p=self.contract(root);product=root/'product.png';creative=root/'original.png'
            from PIL import Image
            Image.new('RGB',(20,30),'black').save(product);Image.new('RGB',(30,40),'white').save(creative)
            d.update(job='2026-10-12-morning',role='hero',product='Exact original product',palette=['black','charcoal','amber'],feedback_revision='r106',generation_contract_revision='r106',product_inputs=[{'path':'product.png','sha256':guide.sha(product),'model_input':True,'use':'identity_material_only'}],research_references=[{'path':'original.png','sha256':guide.sha(creative),'model_input':True,'drive_file_id':'actual-original'}],drive_reference_review={'selected_file_ids':['actual-original']},source_constraints=['Keep complete authentic cap and base.'])
            cp=root/'c.json';cp.write_text(json.dumps(d))
            with patch.object(request.direction,'validate_scene_contract_r3',return_value=d),patch.object(request,'compile_prompt',return_value='historical discarded staging'),patch('drive_reference_review.validate',return_value=[]):
                body,prompt,_,_=request.build_request(cp,root)
            self.assertEqual([x['use'] for x in body['model_inputs']],['identity_material_only','creative_style_only','composition_guide_only'])
            self.assertEqual(body['model_inputs'][1]['path'],'original.png');self.assertFalse(body['model_inputs'][1]['identity_authority']);self.assertEqual(body['compiler_revision'],request.DIRECT_COMPILER_V6)
            self.assertIn('IGNORE their subject size/crop',prompt);self.assertIn('IGNORE product size/placement',prompt);self.assertIn('Scene fills remaining frame',prompt);self.assertIn('23.00% width/52.00% height',prompt);self.assertLessEqual(len(prompt.split()),150)
            bad=copy.deepcopy(d);bad['framing_target']['width_fraction']=.22
            with self.assertRaisesRegex(ValueError,'must agree'):request.direct_prompt_v6(bad,d['product'],body['model_inputs'],framing.validate(d,cp,root))
    def test_r6_item_palette_packaging_and_input_requirements(self):
        with tempfile.TemporaryDirectory() as td:
            root=Path(td);d,p=self.contract(root);d.update(role='studio_alt',palette=['black','amber'])
            frame=framing.validate(d,root/'c.json',root);inputs=[{'index':1,'use':'identity_material_only'},{'index':2,'use':'creative_style_only'}]
            # Preserve the inherited perfume semantics even without an explicit category.
            d.pop('product_type')
            prompt=request.direct_prompt_v6(d,'Exact perfume',inputs,frame)
            self.assertIn('Show exactly one authentic item.',prompt);self.assertIn('overrides creative colors',prompt);self.assertIn('preserve authentic item/packaging colors',prompt);self.assertIn('fully closed matching retail box',prompt)
            d['packaging_evidence']={'packaging_state':'unavailable_box_free'}
            self.assertIn('No packaging.',request.direct_prompt_v6(d,'Exact perfume',inputs,frame))
            self.assertLessEqual(len(prompt.split()),150)
            d['role']='unknown'
            with self.assertRaisesRegex(ValueError,'Unsupported target photo role'):request.direct_prompt_v6(d,'Exact perfume',inputs,frame)
            d['role']='studio'
            with self.assertRaisesRegex(ValueError,'direct creative inputs'):request.direct_prompt_v6(d,'Exact perfume',inputs[:1],frame)

    def test_historical_r5_prompt_snapshot_and_current_gate(self):
        # Snapshot captured before r6 edits, retaining exact original files and request ids.
        evidence=Path('/Users/quentin/.codex/task-evidence/belle-next-week-20261009/framing-scale-fix/historical-before.json')
        if not evidence.exists():self.skipTest('Local historical receipt not available')
        import hashlib
        for entry in json.loads(evidence.read_text()):
            p=guide.ROOT/entry['path'];r,_=request.verify_request(p)
            self.assertEqual(hashlib.sha256(p.read_bytes()).hexdigest(),entry['request_sha256']);self.assertEqual(r['prompt_sha256'],entry['prompt_sha256']);self.assertEqual(request.preflight(p)['status'],'ready')

if __name__=='__main__':unittest.main()

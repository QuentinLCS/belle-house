import copy
import hashlib
import unittest
from scripts import image_request as ir
from scripts.image_crop_guide import NECKLACE_REVISION, TARGET_REVISION


class NecklaceRolePaletteTests(unittest.TestCase):
    def setUp(self):
        self.d={'product_type':'jewelry','role':'hero','palette':['silver','black'],
            'jewelry_identity':{'jewelry_configuration':{'kind':'necklace',
                'components':{k:{'included':True} for k in ('chain','clasp','pendant')}},
                'identity':{'brand':{'value':'Brand'},'model':{'value':'Necklace'}}}}
        self.inputs=[{'index':1,'use':'identity_material_only'},{'index':2,'use':'creative_style_only'}]
        self.frame=('guide','hash',{'protected_region_normalized':[.395,.22,.605,.78],
            'maximum_union_fraction':[.21,.56],'revision':NECKLACE_REVISION})

    def prompt(self,d):
        return ir.direct_prompt_v4(d,'Necklace',self.inputs,self.frame)

    def enrolled(self):
        return {**copy.deepcopy(self.d),'prompt_profile':ir.DIRECT_PROFILE_V4,
            'role_palette_revision':ir.NECKLACE_ROLE_PALETTE_REVISION,
            'revision':'scene-contract-r5','posting_date':'2026-10-12',
            'photo_workflow_revision':'all-items-five-r1','photo_set_revision':'five-photos-r1',
            'delivery_naming_revision':'five-photos-r1'}

    def test_legacy_replay_exact(self):
        self.assertEqual(hashlib.sha256(self.prompt(self.d).encode()).hexdigest(),
            '53c5684b888d5a06690c27c04cecbe6b78c233f3a33ef3e27a3bfc697ceb729a')

    def test_compact_real_tiffany_constraints_fit_every_role(self):
        d=self.enrolled()
        d['role_palette_revision']='necklace-role-palette-r2-compact'
        d['scene_reference_revision']=ir.SCENE_REFERENCE_REVISION
        d['jewelry_identity']['identity']={'brand':{'value':'Tiffany & Co.'},
            'model':{'value':'Return to Tiffany Heart Tag Pendant'}}
        d['source_constraints']=['Front engraved heart, integrated chain opening, authentic spring-ring clasp.']
        for role in ('hero','studio','extra','studio_alt','studio_fifth'):
            with self.subTest(role=role):
                p=self.prompt({**d,'role':role})
                self.assertLessEqual(len(p.split()),150)
                self.assertIn('Tiffany & Co. Return to Tiffany Heart Tag Pendant',p)
                self.assertIn('compact closed visible loop',p)
                self.assertIn('clasp/pendant exposed',p)
                self.assertIn('physical support, product pose and viewpoint',p)
                self.assertIn('authentic spring-ring clasp',p)
                self.assertTrue(p.splitlines()[-1].startswith('- Final image'))

    def test_compact_rejects_missing_inputs_and_edits(self):
        d={**self.enrolled(),'role_palette_revision':'necklace-role-palette-r2-compact'}
        for inputs in (self.inputs[:1],self.inputs[1:],self.inputs+[{'index':3,'use':'composition_outpaint_only'}]):
            with self.assertRaisesRegex(ValueError,'authentic identity and direct creative'):
                ir.direct_prompt_v4(d,'Necklace',inputs,self.frame)

    def test_compact_retains_component_and_guide_gates(self):
        d={**self.enrolled(),'role_palette_revision':'necklace-role-palette-r2-compact'}
        broken=copy.deepcopy(d)
        broken['jewelry_identity']['jewelry_configuration']['components']['clasp']['included']=False
        with self.assertRaisesRegex(ValueError,'sourced complete'):self.prompt(broken)
        with self.assertRaisesRegex(ValueError,'sourced complete'):
            ir.direct_prompt_v4(d,'Necklace',self.inputs,('guide','hash',{**self.frame[2],'revision':'bad'}))

    def test_scale_authority_r2_long_bag_and_necklace(self):
        d={**self.enrolled(),'scene_reference_revision':'physical-support-pose-viewpoint-r2-scale',
            'role_palette_revision':'necklace-role-palette-r2-compact'}
        d['jewelry_identity']['identity']={'brand':{'value':'Tiffany & Co.'},
            'model':{'value':'Return to Tiffany Heart Tag Pendant'}}
        d['source_constraints']=['Front engraved heart, integrated chain opening, authentic spring-ring clasp.']
        p=self.prompt(d)
        self.assertIn('genuine outdoor location with visible environmental context',p)
        self.assertIn('ignore its product size/placement',p)
        self.assertLessEqual(len(p.split()),150)
        bag={k:v for k,v in d.items() if k not in ('jewelry_identity','role_palette_revision')}
        bag.update(product_type='handbag',prompt_profile=ir.DIRECT_PROFILE_V5,
            source_constraints=['Preserve authentic printed labels, attached shoulder strap and continuous handle.'])
        p=ir.direct_prompt_v5(bag,'CELINE Ava Triomphe shoulder bag in smooth black calfskin with gold hardware',self.inputs,self.frame)
        self.assertIn('Authentic printed labels stay unchanged',p)
        self.assertLessEqual(len(p.split()),150)

    def test_scale_authority_r2_authentic_layout(self):
        from scripts.image_crop_guide import AUTHENTIC_LAYOUT_REVISION
        d={k:v for k,v in self.enrolled().items() if k not in ('jewelry_identity','role_palette_revision')}
        d.update(product_type='perfume',prompt_profile=ir.DIRECT_PROFILE_V7,
            scene_reference_revision='physical-support-pose-viewpoint-r2-scale',
            source_constraints=['Preserve authentic front label, transparent bottle and complete black cap.'])
        p=ir.direct_prompt_v7(d,'Yves Saint Laurent Black Opium Eau de Parfum 90ml',self.inputs,
            ('guide','hash',{'revision':AUTHENTIC_LAYOUT_REVISION,'placed_rectangle_normalized':[.45,.38,.55,.62]}))
        self.assertLessEqual(len(p.split()),150)
        self.assertIn('genuine outdoor location with visible environmental context',p)
        self.assertIn('ignore its product size/placement',p)
        with self.assertRaises(ValueError):
            ir.validate_scene_reference({**d,'scene_reference_revision':ir.SCENE_REFERENCE_REVISION})

    def test_new_hero_and_studio(self):
        for role in ('hero','studio','extra','studio_alt','studio_fifth'):
            with self.subTest(role=role):
                p=self.prompt({**self.enrolled(),'role':role})
                self.assertIn('- Hero: context only.' if role=='hero' else '- Studio only; no lifestyle context.',p)
                self.assertIn('override creative colors, preserve authentic item colors',p)
                self.assertIn('compact closed visible loop, pendant and clasp exposed',p)
                self.assertIn('Use image 2 for scene and lighting only',p)
                self.assertTrue(p.splitlines()[-1].startswith('- Final image'))
                self.assertLessEqual(len(p.split()),150)

    def test_reject_invalid_opt_in(self):
        for changes in ({'role_palette_revision':None},{'role_palette_revision':'unknown'},
                {'prompt_profile':ir.DIRECT_PROFILE_V5},{'role':'detail'},
                {'photo_workflow_revision':None},{'posting_date':'2026-10-11'},
                {'photo_set_revision':None}):
            with self.subTest(changes=changes),self.assertRaises(ValueError):
                self.prompt({**self.enrolled(),**changes})

    def test_combined_source_limits_word_gate(self):
        with self.assertRaisesRegex(ValueError,'exceeds150'):
            self.prompt({**self.enrolled(),'source_constraints':[' '.join(['word']*25)]})

    def test_scene_fidelity_all_three_profiles(self):
        sentence='Keep the creative image’s physical support, product pose and viewpoint; fit the framing guide.'
        d={**self.enrolled(),'scene_reference_revision':ir.SCENE_REFERENCE_REVISION}
        p=self.prompt(d)
        self.assertIn(sentence,p)
        self.assertIn('- Hero: context only.',p)
        self.assertLessEqual(len(p.split()),150)
        plain={k:v for k,v in d.items() if k not in ('jewelry_identity','role_palette_revision')}
        plain.update(product_type='perfume',role='studio_alt')
        meta={**self.frame[2]}
        for profile,compiler in ((ir.DIRECT_PROFILE_V5,ir.direct_prompt_v5),
                                 (ir.DIRECT_PROFILE_V6,ir.direct_prompt_v6)):
            with self.subTest(profile=profile):
                plain['prompt_profile']=profile
                if profile==ir.DIRECT_PROFILE_V6:
                    target={'width_fraction':.12,'height_fraction':.3}
                    plain['framing_target']=target
                    meta.update(revision=TARGET_REVISION,target_footprint=target,target_footprint_normalized=[.44,.35,.56,.65])
                p=compiler(plain,'Perfume',self.inputs,('guide','hash',meta))
                self.assertIn(sentence,p)
                self.assertIn('closed',p)  # Packaging suffix survives creative-clause replacement.
                self.assertIn('Studio',p)
                self.assertLessEqual(len(p.split()),150)

    def test_scene_fidelity_rejects_wrong_marker_profile_and_missing_role(self):
        for changes in ({'scene_reference_revision':'bad'},
                {'scene_reference_revision':ir.SCENE_REFERENCE_REVISION,'prompt_profile':ir.DIRECT_PROFILE_V7},
                {'scene_reference_revision':ir.SCENE_REFERENCE_REVISION,'role_palette_revision':None}):
            with self.subTest(changes=changes),self.assertRaises(ValueError):
                ir.validate_scene_reference({**self.enrolled(),**changes})


if __name__=='__main__':unittest.main()

import copy,json,sys,tempfile,unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
import primary_object_generation as gen,image_crop_guide as guide,generation_framing,image_request
ROOT=Path(__file__).resolve().parents[1]

class PrimaryGeneration(unittest.TestCase):
    def representatives(self):
        base=ROOT/'data/references/next-week-20261009/reuse-repairs-r111'
        return [base/'2026-10-14-evening/studio_alt-compact-r2/contract.json',base/'2026-10-18-midday/studio_fifth/contract.json',base/'2026-10-13-midday/extra-final-r3-compact10/contract.json']
    def adapted(self,path):
        d=json.loads(path.read_text());d['framing_policy_revision']='primary-object-framing-r1';d['prompt_profile']=gen.PROFILES[0] if d.get('product_type')=='jewelry' else gen.PROFILES[1]
        for k in ('necklace_loop_layout_revision','framing_repair_revision','edit_source'):d.pop(k,None)
        return d
    def test_representative_prompts_keep_rich_sets_and_limits(self):
        for path in self.representatives():
            with self.subTest(path=path):
                d=self.adapted(path);inputs=[{'index':1,'use':'identity_material_only'},{'index':2,'use':'creative_style_only'},{'index':3,'use':'composition_guide_only'}]
                d['source_constraints']=[' '.join(['authentic']*25)]
                text=gen.prompt(d,d['product'],inputs,({},'',{'revision':gen.GUIDE_REVISION}))
                self.assertLessEqual(len(text.split()),150);self.assertIn('ignore its product size/placement',text);self.assertIn('rich set',text);self.assertIn('natural focal scale',text)
                self.assertNotIn('9.0%',text)
                if d.get('product_type')=='perfume':self.assertIn('Ingredient props:',text)
    def test_future_gate_requires_marker_and_bound_legacy_gate_preserved(self):
        d=self.adapted(self.representatives()[0]);image_request.validate_new_direct_profile(d)
        d.pop('framing_policy_revision')
        with self.assertRaisesRegex(ValueError,'generation policy marker'):image_request.validate_new_direct_profile(d)
        image_request.validate_new_direct_profile(d,require_primary=False)
    def test_new_guide_roundtrip_and_no_implicit_optin(self):
        d=self.adapted(self.representatives()[0])
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);png=root/'guide.png';guide.render(png,revision=gen.GUIDE_REVISION,product_type='perfume')
            d['framing_guidance']={'revision':gen.GUIDE_REVISION,'product_type':'perfume','master_size':[1536,1152]};d['crop_guide']=[{'path':'guide.png','sha256':guide.sha(png),'metadata':{'path':'guide.json','sha256':guide.sha(png.with_suffix('.json'))}}]
            _,_,meta=generation_framing.validate(d,root/'contract.json',root,True)
            self.assertEqual(meta['framing_policy_revision'],gen.REVISION)
            d.pop('framing_policy_revision')
            with self.assertRaisesRegex(ValueError,'explicit new framing policy'):generation_framing.validate(d,root/'contract.json',root)
    def test_excess_prompt_fails_without_truncation(self):
        d=self.adapted(self.representatives()[0]);d['product']=' '.join(['longname']*100)
        inputs=[{'index':1,'use':'identity_material_only'},{'index':2,'use':'creative_style_only'},{'index':3,'use':'composition_guide_only'}]
        with self.assertRaisesRegex(ValueError,'exceeds150words'):gen.prompt(d,d['product'],inputs,({},'',{'revision':gen.GUIDE_REVISION}))

if __name__=='__main__':unittest.main()

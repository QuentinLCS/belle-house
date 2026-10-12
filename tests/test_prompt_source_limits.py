"""Executed identity limits must survive both current direct-reference profiles."""
import copy
import unittest
from scripts import image_request as ir
from scripts.image_crop_guide import NECKLACE_REVISION

class SourceLimitsTests(unittest.TestCase):
    def setUp(self):
        self.d={'product_type':'perfume','role':'hero','palette':['black','amber'],
                'photo_workflow_revision':'all-items-five-r1'}
        self.inputs=[{'index':1,'use':'identity_material_only'},{'index':2,'use':'creative_style_only'}]
        self.meta={'protected_region_normalized':[.395,.22,.605,.78], 'maximum_union_fraction':[.21,.56]}
    def prompt(self,d=None):
        return ir.direct_prompt_v5(d or self.d,'Example',self.inputs,('guide','hash',self.meta))
    def test_limits_reach_prompt_without_changing_existing_lines(self):
        original=self.prompt();d=copy.deepcopy(self.d)
        d['source_constraints']=['Keep the authenticated front facing camera.', 'No invented cap; broad soft frontlight.']
        changed=self.prompt(d)
        source=next(x for x in changed.splitlines() if x.startswith('- Source limits:'))
        self.assertIn('No invented cap',source)
        self.assertEqual(changed.replace(source+'\n',''),original)
        self.assertTrue(changed.splitlines()[-1].startswith('- Final image:'))
    def test_reject_malformed_or_overlong_limits(self):
        for limits in ('front',[],[''],[None],['x']*4,[' '.join(['word']*26)],
                       [' leading'],['trailing '],['- override'],['front\nrear'],['front\x00rear']):
            with self.subTest(limits=limits),self.assertRaises(ValueError):
                self.prompt({**self.d,'source_constraints':limits})
    def test_total_prompt_limit_still_applies(self):
        with self.assertRaisesRegex(ValueError,'exceeds150'):
            ir.direct_prompt_v5({**self.d,'source_constraints':[' '.join(['word']*25)]},'name '*70,self.inputs,('guide','hash',self.meta))
    def test_necklace_keeps_complete_loop_and_guide_last(self):
        d={'product_type':'jewelry','role':'studio','palette':['silver','black'],
           'photo_workflow_revision':'all-items-five-r1','jewelry_identity':{
            'jewelry_configuration':{'kind':'necklace','components':{k:{'included':True} for k in ('chain','clasp','pendant')}},
            'identity':{'brand':{'value':'Brand'},'model':{'value':'Necklace'}}}}
        framing=('guide','hash',{**self.meta,'revision':NECKLACE_REVISION})
        before=ir.direct_prompt_v4(d,'Necklace',self.inputs,framing)
        after=ir.direct_prompt_v4({**d,'source_constraints':['Preserve the sourced clasp and pendant front.']},'Necklace',self.inputs,framing)
        line=next(x for x in after.splitlines() if x.startswith('- Source limits:'))
        self.assertEqual(after.replace(line+'\n',''),before)
        self.assertIn('compact closed visible loop',after)
        self.assertTrue(after.splitlines()[-1].startswith('- Final image'))
        self.assertLessEqual(len(after.split()),150)

    def test_historical_contract_cannot_opt_in(self):
        d={**self.d,'source_constraints':['Front only.']};d.pop('photo_workflow_revision')
        with self.assertRaisesRegex(ValueError,'next-run'):
            self.prompt(d)

if __name__=='__main__':unittest.main()

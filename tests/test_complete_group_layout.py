"""Complete-group source authority, scope and deterministic planning checks."""
import copy, json, os, unittest
from pathlib import Path
from unittest.mock import patch
from PIL import Image, ImageOps
import complete_group_layout as group
import image_crop_guide as guide
import image_request as request

class CompleteGroupTests(unittest.TestCase):
    def setUp(self):
        self.cp=guide.ROOT/'data/references/next-week-20261009/art-direction/bags/2026-10-16-midday/02-studio/resume-first-r2-contract.json'
        if not self.cp.is_file():self.skipTest('Retained production evidence is not installed in this checkout')
        self.d=json.loads(self.cp.read_text()); original=self.d['product_inputs'][0]
        self.d.update(prompt_profile=request.DIRECT_PROFILE_V8,framing_layout_source={
            'path':original['path'],'sha256':original['sha256'],'complete_product_box':[55,155,400,545],
            'review_status':'visually_reviewed','whole_product_attestation':'Independent actual crop inspection confirms complete handle, authentic body, hardware, local contact and original margin.'})
        review=guide.ROOT/'data/references/next-week-20261009/independent-qa/2026-10-16-midday/studio/authentic-complete-group-review-r1.json'
        self.d['framing_complete_group']={'kind':'complete_handbag','review':{'path':os.path.relpath(review,self.cp.parent),'sha256':guide.sha(review)}}
        self.source,self.group=group.contract_source(self.d,self.cp,guide.ROOT)

    def test_thumbnail_is_exact_original_crop_and_source_unchanged(self):
        path=guide.ROOT/self.source['path']; before=path.read_bytes()
        m=guide.metadata(product_type='handbag',revision=guide.COMPLETE_GROUP_REVISION,target_footprint={'width_fraction':.12,'height_fraction':.18},layout_source=self.source,complete_group=self.group)
        with Image.open(path) as original:
            expected=ImageOps.contain(original.convert('RGB').crop([55,155,400,545]),(184,207),Image.Resampling.LANCZOS)
        actual=guide.planning_image(m)
        self.assertEqual(actual.crop(m['placed_rectangle']).tobytes(),expected.tobytes())
        self.assertEqual(actual.tobytes(),guide.planning_image(m).tobytes())
        self.assertEqual(before,path.read_bytes());self.assertIsNone(m['card_crop_policy']);self.assertEqual(m['card_crops'],{})

    def test_wrong_source_crop_review_group_and_packaging_rejected(self):
        for mutate in [lambda d:d['product_inputs'][0].update(path='other.jpg'),
                       lambda d:d['framing_layout_source'].update(complete_product_box=[56,155,400,545]),
                       lambda d:d['framing_complete_group']['review'].update(sha256='0'*64),
                       lambda d:d['framing_complete_group'].update(kind='bottle_closed_box'),
                       lambda d:d.update(packaging_visible=True)]:
            d=copy.deepcopy(self.d);mutate(d)
            with self.assertRaises(ValueError):group.contract_source(d,self.cp,guide.ROOT)

    def test_prompt_guide_authority_and_product_wording(self):
        m=guide.metadata(product_type='handbag',revision=guide.COMPLETE_GROUP_REVISION,target_footprint={'width_fraction':.12,'height_fraction':.18},layout_source=self.source,complete_group=self.group)
        inputs=[{'index':1,'use':'identity_material_only'},{'index':2,'use':'creative_style_only'},{'index':3,'use':'composition_guide_only'}]
        prompt=request.direct_prompt_v8(self.d,'Valentino VLogo Mini Hobo',inputs,({},'',m))
        self.assertIn('Complete bag, connected handles/straps',prompt)
        self.assertIn('Authentic printed labels stay unchanged',prompt)
        self.assertIn('ignore its product size/placement',prompt)
        self.assertNotIn('cap/glass',prompt);self.assertLessEqual(len(prompt.split()),150)
        box=copy.deepcopy(m);box['complete_group']['kind']='bottle_closed_box'
        boxed=request.direct_prompt_v8(self.d,'Perfume',inputs,({},'',box))
        self.assertIn('show only the authentic bottle and its matching box.',boxed)
        self.assertNotIn('show one authentic item.',boxed);self.assertNotIn('no packaging',boxed.lower())
        with self.assertRaises(ValueError):request.direct_prompt_v8(self.d,'Bag',inputs+[{'use':'composition_outpaint_only'}],({},'',m))
        with self.assertRaises(ValueError):guide.metadata(product_type='handbag',revision=guide.AUTHENTIC_LAYOUT_REVISION,target_footprint={'width_fraction':.12,'height_fraction':.18},layout_source=self.source)

if __name__=='__main__':unittest.main()

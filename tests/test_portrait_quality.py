import sys,json,tempfile,unittest
from pathlib import Path
from PIL import Image
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
import portrait_quality as q
import compose_image_set as compose

class PortraitQualityTests(unittest.TestCase):
    def test_native_crop_review_and_changed_source(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/'source.png';Image.new('RGB',(633,375),'gray').save(p)
            portrait={'protected_box':[.5,.2,.6,.4],'focal_point':[.55,.3]}
            review={'source_sha256':q.sha(p),'status':'passed','checked_at':'2026-09-28','notes':'Isolated fixture',**{k:True for k in q.CHECKS}}
            out=q.assess(p,portrait,review,{'story':{'size':[1440,2560]}})
            self.assertEqual(out['status'],'blocked');self.assertTrue(any('enlargement' in s for s in out['issues']))
            small={'story':{'size':[90,160]}}
            self.assertEqual(q.assess(p,portrait,review,small)['status'],'passed')
            self.assertEqual(q.assess(p,portrait,{},small)['status'],'blocked')
            Image.new('RGB',(633,375),'red').save(p)
            self.assertEqual(q.assess(p,portrait,review,small)['status'],'blocked')

    def test_failed_portrait_stops_before_any_render(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);Image.new('RGB',(633,375),'gray').save(root/'low.jpg')
            spec={'kind':'celebrity','output_dir':'out','portrait':{'source':'low.jpg'}}
            path=root/'spec.json';path.write_text(json.dumps(spec))
            with self.assertRaisesRegex(ValueError,'Portrait quality failed'):compose.compose(path)
            self.assertFalse((root/'out').exists())

    def test_export_must_bind_reviewed_source_and_native_pixels(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);p=root/'manifest.json'
            a={'export_manifest':'manifest.json','file':{'sha256':'output'}}
            e={'output_sha256':'output','source_sha256':'original','geometry':{'upscaled':False}}
            p.write_text(json.dumps({'exports':[e]}))
            self.assertTrue(q.asset_matches(root,a,'original'))
            self.assertFalse(q.asset_matches(root,a,'different'))
            e['geometry']['upscaled']=True;p.write_text(json.dumps({'exports':[e]}))
            self.assertFalse(q.asset_matches(root,a,'original'))


class PortraitFitTests(unittest.TestCase):
    def test_missing_and_stale_fit_cannot_pass(self):
        context={'assessment_revision':15}
        self.assertEqual(q.assess_fit('source',context,{})['status'],'blocked')
        review={'status':'passed','source_sha256':'source','assessment_revision':15,'checked_at':'2026-09-29',**{k:'Inspected fit rationale' for k in q.FIT_FIELDS}}
        self.assertEqual(q.assess_fit('source',context,review)['status'],'passed')
        self.assertEqual(q.assess_fit('other',context,review)['status'],'blocked')
        self.assertEqual(q.assess_fit('source',{'assessment_revision':16},review)['status'],'blocked')
        review['lighting']=''
        self.assertEqual(q.assess_fit('source',context,review)['status'],'blocked')


class CropBindingTests(unittest.TestCase):
    def test_moving_the_crop_invalidates_an_earlier_inspection(self):
        with tempfile.TemporaryDirectory() as folder:
            src=Path(folder)/'p.jpg';Image.new('RGB',(4000,3000),'#556677').save(src)
            profiles={'story':{'size':[1080,1920]},'square':{'size':[1440,1440]}}
            portrait={'focal_point':[.3,.5],'protected_box':[.2,.1,.4,.9],'profiles':['story','square']}
            review={'status':'passed','source_sha256':q.sha(src),'checked_at':'2026-10-01','notes':'n',**{k:True for k in q.CHECKS}}
            first=q.assess(src,portrait,review,profiles)
            review['crops_digest']=first['crops_digest']
            self.assertEqual(q.assess(src,portrait,review,profiles,require_crop_binding=True)['status'],'passed')
            moved={**portrait,'focal_point':[.7,.5],'protected_box':[.6,.1,.8,.9]}
            again=q.assess(src,moved,review,profiles)
            self.assertEqual(again['status'],'blocked');self.assertIn('Crops changed',' '.join(again['issues']))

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


class ReducedTargetTests(unittest.TestCase):
    """Explicit 1080-short-side targets must be honoured end to end, never silently defaulted."""
    REDUCED={'square':[1080,1080],'feed':[1080,1440],'feed-4x5':[1080,1350],'story':[1080,1920],'landscape':[1920,1080]}
    PORTRAIT={'protected_box':[.35,.2,.65,.5],'focal_point':[.5,.35]}

    def review(self,src,portrait,profiles):
        review={'status':'passed','source_sha256':q.sha(src),'checked_at':'2026-10-01','notes':'Isolated fixture',**{k:True for k in q.CHECKS}}
        review['crops_digest']=q.assess(src,portrait,review,profiles)['crops_digest']
        return review

    def test_error_reports_requested_reduced_target(self):
        with tempfile.TemporaryDirectory() as d:
            src=Path(d)/'p.jpg';Image.new('RGB',(1000,1000),'gray').save(src)
            out=q.assess(src,{'profile_sizes':{'square':[1080,1080]},'profiles':['square']},{},{'square':{'size':[1440,1440]}})
            message=' '.join(out['issues'])
            self.assertIn('[1080, 1080]',message);self.assertNotIn('1440',message)
            self.assertIn('crop_too_small',out['reasons'])

    def test_reduced_sizes_pass_but_defaults_fail_for_same_source(self):
        profiles=json.loads((Path(__file__).resolve().parents[1]/'config/export-profiles.json').read_text())['profiles']
        with tempfile.TemporaryDirectory() as d:
            src=Path(d)/'p.jpg';Image.new('RGB',(2000,2000),'gray').save(src)
            reduced={**self.PORTRAIT,'profile_sizes':self.REDUCED}
            ok=q.assess(src,reduced,self.review(src,reduced,profiles),profiles,require_crop_binding=True)
            self.assertEqual(ok['status'],'passed')
            for name,g in ok['crops'].items():self.assertEqual(g['output_size'],self.REDUCED[name])
            strict=q.assess(src,self.PORTRAIT,self.review(src,self.PORTRAIT,profiles),profiles)
            self.assertEqual(strict['status'],'blocked');self.assertIn('crop_too_small',strict['reasons'])
            # A 1079 short side is not a valid reduced export.
            bad={**reduced,'profile_sizes':{**self.REDUCED,'square':[1079,1079]}}
            self.assertIn('invalid_profiles',q.assess(src,bad,{},profiles)['reasons'])

    def test_compose_dashboard_and_delivery_honour_matching_reduced_sizes(self):
        import shutil
        from unittest.mock import patch
        from dashboard import Store
        repo=Path(__file__).resolve().parents[1]
        with tempfile.TemporaryDirectory() as d:
            root=Path(d).resolve()
            for sub in ['assets','outputs','config','data/state/reviews']:(root/sub).mkdir(parents=True)
            shutil.copy(repo/'config/export-profiles.json',root/'config/export-profiles.json')
            Image.new('RGB',(2000,2000),'#665544').save(root/'assets/portrait.jpg')
            Image.new('RGBA',(320,1000),(220,180,90,255)).save(root/'outputs/bottle.png')
            Image.new('RGBA',(240,100),(255,255,255,255)).save(root/'outputs/logo.png')
            layouts={n:{'bottle':[.75,.15,.20,.40],'logo':[.06,.55,.23],'person':[.06,.73,.6,.045],
                        'perfume':[.06,.81,.6,.03],'brand':[.06,.88,.6,.018]} for n in compose.PROFILES}
            source=root/'assets/portrait.jpg'
            portrait={'source':'../assets/portrait.jpg',**self.PORTRAIT,'profile_sizes':self.REDUCED,'profiles':list(compose.PROFILES)}
            fit={'status':'passed','source_sha256':q.sha(source),'assessment_revision':'scent-r1','checked_at':'2026-10-01',
                 **{k:'Isolated fit fixture' for k in q.FIT_FIELDS}}
            spec={'kind':'celebrity','output_dir':'celeb','person':'Person Name','perfume':'Exact perfume','brand':'Dior',
                  'bottle':'bottle.png','logo':'logo.png','portrait':portrait,'layouts':layouts,
                  'context':{'assessment_revision':'scent-r1'},'portrait_fit':fit}
            profiles=json.loads((root/'config/export-profiles.json').read_text())['profiles']
            review=self.review(source,portrait,{n:profiles[n] for n in compose.PROFILES})
            path=root/'outputs/spec.json'
            # Strict default sizes still fail before any render.
            path.write_text(json.dumps({**spec,'portrait':{k:v for k,v in portrait.items() if k!='profile_sizes'},'portrait_quality':review}))
            with self.assertRaisesRegex(ValueError,'Portrait quality failed'):compose.compose(path)
            self.assertFalse((root/'outputs/celeb').exists())
            path.write_text(json.dumps({**spec,'portrait_quality':review}))
            output=compose.compose(path)
            manifest=json.loads((output/'photos/manifest.json').read_text())
            assets=[]
            for e in manifest['exports']:
                rel=str((output/'photos'/e['filename']).relative_to(root))
                self.assertEqual(e['geometry']['output_size'],self.REDUCED[e['profile']]);self.assertFalse(e['geometry']['upscaled'])
                assets.append({'id':'celebrity-'+e['profile'],'role':'celebrity','path':rel,'stage':'final' if e['profile']=='feed' else 'draft',
                    'export_profile':e['profile'],'format_family':'celebrity-r1','sha256':e['output_sha256'],'reuse_cleared':True,
                    'export_manifest':str((output/'photos/manifest.json').relative_to(root)),'celebrity_revision':'celeb-r1'})
            assessment={'status':'verified','revision':'celeb-r1','source_revision':'one','person':'Person Name','exact_product':'Exact perfume',
                'sources':[{'kind':'first_person_use','inspected':True,'exact_product_match':True,'evidence_excerpt':'I wear it',
                            'published_on':'2020-01-01','url':'https://example.test/i'}],
                'portrait_source':{**portrait,'source':'assets/portrait.jpg'},'portrait_quality':review}
            ev={'assets':assets,'scent_assessment':{'revision':'scent-r1'},'celebrity_assessment':assessment}
            evp=root/'data/state/reviews/job.json';evp.write_text(json.dumps(ev))
            (root/'data/queue.json').write_text(json.dumps({'jobs':[{'id':'job','date':'2026-10-07','brief_revision':'one','product':'P','source':{}}]}))
            (root/'config/workflow.json').write_text(json.dumps({'celebrity_policy':{'portrait_quality_required':True,'usage_evidence_gate':'advisory'}}))
            def celebrity_state():
                j=Store(root).state()['jobs'][0]
                return j,[a for a in j['delivery_files'] if a['role']=='celebrity'],[b for b in j['delivery_blockers'] if b.lower().startswith('celebrity')]
            j,files,issues=celebrity_state()
            self.assertEqual(j['celebrity']['quality_check']['status'],'passed')
            self.assertEqual(len(files),5);self.assertTrue(all(a['portrait_quality_ok'] for a in files))
            self.assertEqual(issues,[]);self.assertEqual({a['portrait_fit']['status'] for a in files},{'passed'})
            # An assessment that no longer matches the composed sizes must block.
            for changed in [{k:v for k,v in ev['celebrity_assessment']['portrait_source'].items() if k!='profile_sizes'},
                            {**ev['celebrity_assessment']['portrait_source'],'profile_sizes':{**self.REDUCED,'story':[1260,2240]}}]:
                with self.subTest(sizes=changed.get('profile_sizes')):
                    evp.write_text(json.dumps({**ev,'celebrity_assessment':{**assessment,'portrait_source':changed}}))
                    j,files,issues=celebrity_state()
                    self.assertEqual(j['celebrity']['quality_check']['status'],'blocked')
                    self.assertTrue(issues);self.assertFalse(any(a['portrait_quality_ok'] for a in files))

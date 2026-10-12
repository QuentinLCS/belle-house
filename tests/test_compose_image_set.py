import sys
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from PIL import Image, ImageDraw
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
import compose_image_set as compose

class CardLayoutTests(unittest.TestCase):
    def test_sixteen_notes_preserve_tiers_copy_and_story_safe_area(self):
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder)
            Image.new('RGB',(1448,1086),'#e9b391').save(root/'scene.png')
            Image.new('RGBA',(100,80),'white').save(root/'logo.png')
            Image.new('RGBA',(120,100),'green').save(root/'icon.png')
            layers=[{'label':tier,'notes':[{'id':tier+str(i),'label':'Aroma',
                'english':'Aroma','png':str(root/'icon.png')} for i in range(count)]}
                for tier,count in [('TOP',3),('HEART',5),('BASE',8)]]
            ids=[n['id'] for layer in layers for n in layer['notes']]
            cue={'text':'Soft floral','source_url':'https://example.test/notes',
                 'basis':'general_note','checked_on':'2026-10-01'}
            descriptions={'summary':cue,'notes':{i:cue for i in ids}}
            with patch.object(compose,'ROOT',root):
                for name,profile in compose.ALL_PROFILES.items():
                    result=compose.scent_card(root/'scene.png',root/'logo.png',layers,
                        profile['size'],root/(name+'.png'),'TEST','Dior',
                        subject_box=[.36,.2,.64,.72],descriptions=descriptions)
                    self.assertEqual(result['note_count'],16)
                    self.assertEqual([n['id'] for n in result['notes']],ids)
                    self.assertTrue(all(n['description']==cue['text'] for n in result['notes']))
                    if name=='square':self.assertEqual(result['spacing']['row_height'],112)
                    if name=='story':
                        self.assertLessEqual(max(b[3] for n in result['notes'] for b in n['text_bounds']),profile['size'][1]*.8)

    def test_four_sections_keep_additional_notes_separate_in_all_formats(self):
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder)
            Image.new('RGB',(1536,1024),'#998877').save(root/'scene.png')
            Image.new('RGBA',(100,80),'white').save(root/'logo.png')
            Image.new('RGBA',(120,100),'green').save(root/'icon.png')
            layers=[{'label':label,'notes':[{'id':label+str(i),'label':'Aroma',
                'english':'Soft floral','png':str(root/'icon.png')} for i in range(count)]}
                for label,count in [('TOP',1),('HEART',1),('BASE',1),('ADDITIONAL',3)]]
            with patch.object(compose,'ROOT',root):
                for name,profile in compose.ALL_PROFILES.items():
                    result=compose.scent_card(root/'scene.png',root/'logo.png',layers,
                        profile['size'],root/(name+'.png'),'POPPY & BARLEY','Jo Malone · Cologne',
                        subject_box=[.35,.15,.65,.83])
                    self.assertEqual(result['note_count'],6)
                    self.assertEqual([n['id'] for n in result['notes']],
                        [n['id'] for layer in layers for n in layer['notes']])
                    for note in result['notes']:
                        for box in note['text_bounds']:
                            self.assertLessEqual(box[2],profile['size'][0])
                            self.assertLessEqual(box[3],profile['size'][1])

    def test_thirteen_notes_keep_all_tiers_and_fixed_pitch_in_every_format(self):
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder)
            Image.new('RGB',(1536,1024),'#998877').save(root/'scene.png')
            Image.new('RGBA',(100,80),'white').save(root/'logo.png')
            Image.new('RGBA',(120,100),'green').save(root/'icon.png')
            layers=[]
            for tier,count in [('HEAD',3),('HEART',4),('BASE',6)]:
                layers.append({'label':tier,'notes':[{'id':tier+str(i),'label':'Aroma '+str(i),
                    'english':'Warm and soft','png':str(root/'icon.png')} for i in range(count)]})
            with patch.object(compose,'ROOT',root):
                for name,profile in compose.ALL_PROFILES.items():
                    result=compose.scent_card(root/'scene.png',root/'logo.png',layers,profile['size'],root/(name+'.png'),
                                              'QUEEN OF SILK','CREED',subject_box=[.38,.19,.62,.83])
                    sparse=compose.scent_card(root/'scene.png',root/'logo.png',[{'label':'NOTES','notes':layers[0]['notes']}],
                                              profile['size'],root/(name+'-sparse.png'),'NAME','Dior',subject_box=[.38,.19,.62,.83])
                    self.assertEqual(result['note_count'],13)
                    identity=result['identity_layout']
                    self.assertLess(identity['brand_bounds'][3],identity['name_bounds'][1])
                    if identity['subtitle_bounds']:
                        gap=identity['subtitle_bounds'][1]-identity['name_bounds'][3]
                        self.assertGreater(gap,0)
                        self.assertLessEqual(gap,8)
                    self.assertEqual(result['spacing'],sparse['spacing'])
                    self.assertEqual([n['id'] for n in result['notes']],[n['id'] for l in layers for n in l['notes']])
                    for n in result['notes']:
                        self.assertTrue(all(b[2]<=profile['size'][0] and b[3]<=profile['size'][1] for b in n['text_bounds']))

    def test_celebrity_light_and_dark_gradient_keep_matching_monochrome_ink(self):
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder)
            Image.new('RGBA',(60,180),(150,100,30,255)).save(root/'bottle.png')
            Image.new('RGBA',(120,40),(255,255,255,255)).save(root/'logo.png')
            layout={'bottle':[.8,.3,.12,.4],'logo':[.06,.87,.15],
                'person':[.06,.62,.6,.05],'perfume':[.06,.7,.6,.03],'brand':[.06,.76,.6,.02]}
            for mode,ink in [('light','#000000'),('dark','#FFFFFF')]:
                spec={'person':'Person','perfume':'Perfume','brand':'Dior','layouts':{'square':layout},
                    'celebrity_layout_version':'legacy-gradient-r1',
                    'contrast':{'mode':mode,'start':.3,'end':.9,'max_alpha':255,'power':1.25}}
                target=root/(mode+'.png')
                result=compose.celebrity_overlay(spec,'square',root/'bottle.png',root/'logo.png',target)
                self.assertEqual(result['contrast']['ink'],ink)
                self.assertEqual(result['bounds']['bottle'][3],result['bounds']['logo'][3])
                with Image.open(target) as im:
                    self.assertEqual(im.getpixel((720,0))[3],0)
                    self.assertEqual(im.getpixel((720,1439)),(255,255,255,255) if mode=='light' else (0,0,0,255))
                    box=result['bounds']['logo']
                    self.assertEqual(im.getpixel(((box[0]+box[2])//2,(box[1]+box[3])//2))[:3],(0,0,0) if mode=='light' else (255,255,255))

    def test_celebrity_all_formats_use_shared_crop_with_unapproved_outputs(self):
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder)
            Image.new('RGB',(3072,4080),'#665544').save(root/'portrait.jpg')
            Image.new('RGBA',(320,1000),(220,180,90,255)).save(root/'bottle.png')
            Image.new('RGBA',(240,100),(255,255,255,255)).save(root/'logo.png')
            # Same public layout contract; isolated source files and output state.
            layouts={}
            for name in compose.PROFILES:
                layouts[name]={'bottle':[.75,.15,.20,.40],'logo':[.06,.55,.23],
                    'person':[.06,.73,.6,.045],'perfume':[.06,.81,.6,.03],
                    'brand':[.06,.88,.6,.018]}
            spec={'kind':'celebrity','output_dir':'result','person':'Person Name',
                'perfume':'Exact perfume','brand':'Dior','bottle':'bottle.png','logo':'logo.png',
                'portrait':{'source':'portrait.jpg','protected_box':[.48,.18,.82,.5],'focal_point':[.61,.37]},
                'layouts':layouts,'context':{'assessment_revision':'test'}}
            path=root/'spec.json';path.write_text(json.dumps(spec))
            from portrait_quality import CHECKS
            spec['portrait_quality']={'status':'passed','source_sha256':compose.sha(root/'portrait.jpg'),'checked_at':'2026-09-28','notes':'Synthetic isolated fixture',**{k:True for k in CHECKS}}
            spec['portrait_fit']={'status':'passed','source_sha256':compose.sha(root/'portrait.jpg'),'assessment_revision':'test','checked_at':'2026-09-29',**{k:'Synthetic isolated fit fixture' for k in compose.portrait_quality.FIT_FIELDS}}
            # A missing crops_digest is refused for a new composition...
            path.write_text(json.dumps(spec))
            with self.assertRaisesRegex(ValueError,'crops_digest'):compose.compose(path)
            # ...and the reviewer records the digest of the crops actually inspected.
            check=compose.portrait_quality.assess(root/'portrait.jpg',spec['portrait'],spec['portrait_quality'],compose.PROFILES)
            spec['portrait_quality']['crops_digest']=check['crops_digest']
            path.write_text(json.dumps(spec))
            output=compose.compose(path)
            manifest=json.loads((output/'photos/manifest.json').read_text())
            layouts=json.loads((output/'celebrity-layouts.json').read_text())['layouts']
            for layout in layouts:
                self.assertEqual(layout['celebrity_layout_version'],'photographic-blur-r1')
                self.assertEqual(layout['photographic_blur']['source_sha256'],compose.sha(root/'portrait.jpg'))
                self.assertFalse(layout['photographic_blur']['tint_added'])
                if layout['profile']=='square':
                    # The 3072px square crop resized to 1440 has face extents
                    # x=.48/.82 of 1440, y=.18/.50 of 4080 scaled by 1440/3072.
                    self.assertEqual(layout['photographic_blur']['protected_bounds'],[691,344,1181,956])
                self.assertEqual(layout['bounds']['bottle'][3],layout['bounds']['logo'][3])
                self.assertGreaterEqual(layout['bounds']['brand'][0],layout['content_safe_bounds'][0])
                self.assertGreaterEqual(layout['bounds']['brand'][0],min(layout['size'])*.065)
                self.assertLess(layout['bounds']['brand'][3],layout['bounds']['perfume'][1])
            self.assertEqual({e['profile'] for e in manifest['exports']},set(compose.PROFILES))
            for entry in manifest['exports']:
                self.assertEqual(entry['geometry']['fit'],'crop')
                self.assertEqual(entry['geometry']['offset'],[0,0])
                self.assertFalse(entry['approved_for_delivery'])
                self.assertTrue(entry['overlay']['sha256'])
            with self.assertRaises(ValueError):compose.compose(path)

    def test_celebrity_blur_preserves_palette_face_and_sharp_upper_photo(self):
        from PIL import ImageChops
        frame=Image.new('RGBA',(200,200),(45,105,165,255))
        support,mask=compose.celebrity_blur_support(frame,60,160,255,1,[80,45,120,100],8)
        result=Image.alpha_composite(frame,support)
        self.assertIsNone(ImageChops.difference(frame,result).getbbox())  # No tint or relighting.
        draw=ImageDraw.Draw(frame)
        for x in range(0,200,4):draw.rectangle((x,0,x+1,199),fill=(215,175,65,255))
        support,mask=compose.celebrity_blur_support(frame,60,160,255,1,[80,45,120,100],8)
        result=Image.alpha_composite(frame,support)
        self.assertEqual(mask.getpixel((20,40)),0)
        self.assertEqual(mask.getpixel((100,85)),0)
        self.assertEqual(result.crop((80,45,121,101)).tobytes(),frame.crop((80,45,121,101)).tobytes())
        self.assertNotEqual(result.getpixel((20,180)),frame.getpixel((20,180)))
        with self.assertRaisesRegex(ValueError,'no visible area'):
            compose.celebrity_blur_support(frame,60,160,255,1,[0,0,200,200],8)
        with self.assertRaisesRegex(ValueError,'outside the cropped frame'):
            compose.celebrity_blur_support(frame,60,160,255,1,[210,0,230,100],8)

    def test_celebrity_blur_keeps_content_geometry_and_requires_crop(self):
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder)
            Image.new('RGBA',(60,180),(150,100,30,255)).save(root/'bottle.png')
            Image.new('RGBA',(120,40),(255,255,255,255)).save(root/'logo.png')
            layout={'bottle':[.8,.3,.12,.4],'logo':[.06,.87,.15],
                    'person':[.06,.62,.6,.05],'perfume':[.06,.7,.6,.03],'brand':[.06,.76,.6,.02]}
            spec={'person':'Person','perfume':'Perfume','brand':'Dior','layouts':{'square':layout}}
            with self.assertRaisesRegex(ValueError,'exact inspected portrait crop'):
                compose.celebrity_overlay(spec,'square',root/'bottle.png',root/'logo.png',root/'missing.png')
            target=tuple(compose.profile_target({},'square',compose.PROFILES))
            frame={'image':Image.new('RGBA',target,(70,120,160,255)),'source_sha256':'a'*64,
                   'geometry':{'crop_box_pixels':[0,0,*target]},'protected_bounds':[500,100,750,550]}
            blur=compose.celebrity_overlay(spec,'square',root/'bottle.png',root/'logo.png',root/'blur.png',frame)
            old=compose.celebrity_overlay({**spec,'celebrity_layout_version':'legacy-gradient-r1'},'square',root/'bottle.png',root/'logo.png',root/'old.png')
            self.assertEqual(blur['bounds'],old['bounds'])
            self.assertEqual(blur['content_scale'],old['content_scale'])
            self.assertEqual(blur['photographic_blur']['source_sha256'],'a'*64)
            with self.assertRaisesRegex(ValueError,'Unknown celebrity_layout_version'):
                compose.celebrity_overlay({**spec,'celebrity_layout_version':'unknown'},'square',root/'bottle.png',root/'logo.png',root/'unknown.png',frame)
            with self.assertRaisesRegex(ValueError,'blur radius'):
                compose.celebrity_overlay({**spec,'contrast':{'blur_radius_ratio':1}},'square',root/'bottle.png',root/'logo.png',root/'radius.png',frame)

    def test_off_white_logo_paper_is_fully_transparent_and_ink_is_monochrome(self):
        with tempfile.TemporaryDirectory() as folder:
            source=Path(folder)/'logo.jpg'
            im=Image.new('RGB',(120,80),(254,254,254))
            d=ImageDraw.Draw(im)
            d.rectangle((15,15,35,65),fill=(30,30,30))
            d.rectangle((85,15,105,65),fill=(30,30,30))
            im.save(source,quality=95)
            black=compose.logo_image(source,'#000000')
            white=compose.logo_image(source,'#FFFFFF')
            self.assertEqual(black.getchannel('A').tobytes(),white.getchannel('A').tobytes())
            self.assertEqual(white.getpixel((white.width//2,white.height//2))[3],0)
            self.assertEqual(white.getchannel('A').getextrema(),(0,255))
            self.assertEqual(white.getchannel('R').getextrema(),(255,255))
            with self.assertRaises(ValueError):compose.logo_image(source,'#997744')
            transparent=Path(folder)/'transparent.png';white.save(transparent)
            reloaded=compose.logo_image(transparent,'#000000')
            self.assertEqual(reloaded.getchannel('A').tobytes(),white.getchannel('A').tobytes())

    def test_every_profile_retains_complete_pyramid_and_story_safe_bottom(self):
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder)
            Image.new('RGB',(1448,1086),'#b8a4bd').save(root/'scene.png')
            logo=Image.new('RGB',(100,60),'white');ImageDraw.Draw(logo).rectangle((10,10,90,50),fill='black');logo.save(root/'logo.jpg')
            Image.new('RGBA',(120,120),(120,70,20,255)).save(root/'icon.png')
            ids=['frankincense','myrrh','iris','patchouli','wood','honey','amber','musk','leather']
            def n(i):return {'id':i,'label':'Hương hổ phách','english':'Amber accord','png':'icon.png'}
            layers=[{'label':'HƯƠNG ĐẦU','notes':[n(ids[0])]}, {'label':'HƯƠNG GIỮA','notes':[n(i) for i in ids[1:4]]}, {'label':'HƯƠNG CUỐI','notes':[n(i) for i in ids[4:]]}]
            cue={'text':'Phấn mịn, hoa mềm','source_url':'https://example.com/source','basis':'general_note'}
            descriptions={'summary':{**cue,'text':'Hương gỗ · Hoa · Phấn mịn','basis':'brand_product'},'notes':{i:cue for i in ids}}
            with patch.object(compose,'ROOT',root):
                for name,profile in compose.ALL_PROFILES.items():
                    result=compose.scent_card(root/'scene.png',root/'logo.jpg',layers,profile['size'],root/(name+'.png'),'TEST PERFUME','Dior',descriptions=descriptions)
                    self.assertEqual([n['id'] for n in result['notes']],ids)
                    self.assertEqual(result['note_count'],9)
                    self.assertIsNone(result['footer'])
                    self.assertFalse(result['approved_for_delivery'])
                    self.assertTrue(result['sensory_bounds'])
                    self.assertTrue(all(n['description']==cue['text'] for n in result['notes']))
                    if name=='story':
                        self.assertLessEqual(max(b[3] for n in result['notes'] for b in n['text_bounds']), profile['size'][1]*.8)
                    for n_ in result['notes']:
                        for b in n_['text_bounds']:
                            self.assertGreaterEqual(b[0],0)
                            self.assertLessEqual(b[2],profile['size'][0])
                            self.assertLessEqual(b[3],profile['size'][1])
                # Sparse cards retain the same pitch instead of stretching to fill.
                dense=compose.scent_card(root/'scene.png',root/'logo.jpg',layers,[1440,1440],root/'dense.png','TEST','Dior')
                sparse_layers=[{'label':'NOTES','notes':[n(i) for i in ids[:5]]}]
                sparse=compose.scent_card(root/'scene.png',root/'logo.jpg',sparse_layers,[1440,1440],root/'sparse.png','TEST','Dior')
                self.assertEqual(sparse['spacing'],dense['spacing'])
                self.assertEqual(sparse['notes'][3]['icon_box'][1]-sparse['notes'][0]['icon_box'][1],sparse['spacing']['row_height'])
                incomplete={**descriptions,'notes':{}}
                with self.assertRaisesRegex(ValueError,'exact complete note list'):
                    compose.scent_card(root/'scene.png',root/'logo.jpg',layers,[1440,1440],root/'bad.png','TEST','Dior',descriptions=incomplete)
                unverified={**descriptions,'summary':{'text':'Tropical'}}
                with self.assertRaisesRegex(ValueError,'source URL'):
                    compose.scent_card(root/'scene.png',root/'logo.jpg',layers,[1440,1440],root/'bad.png','TEST','Dior',descriptions=unverified)


    def test_notes_photo_rejects_copied_hero_bytes_and_requires_paired_sources(self):
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder)
            for name,color in [('hero','red'),('studio','blue'),('notes','green')]:
                Image.new('RGB',(40,40),color).save(root/(name+'.png'))
            spec={'notes_source':'notes.png','paired_photo_sources':['hero.png','studio.png']}
            policy={'distinct_photo_required':True}
            self.assertEqual(compose.notes_photo(spec,root,policy),(root/'notes.png').resolve())
            (root/'notes.png').write_bytes((root/'hero.png').read_bytes())
            with self.assertRaisesRegex(ValueError,'must differ'):compose.notes_photo(spec,root,policy)
            with self.assertRaisesRegex(ValueError,'distinct notes_source'):compose.notes_photo({'studio_source':'studio.png'},root,policy)
            paired={'notes_source':'hero.png','notes_source_sha256':compose.sha(root/'hero.png'),
                    'notes_photo_variant':'context','notes_subject_box':[.2,.2,.8,.8],
                    'paired_photo_bindings':{'context':{'path':'hero.png','sha256':compose.sha(root/'hero.png')}}}
            policy['photo_pairing_choices']=['context','studio','scent-photo']
            self.assertEqual(compose.notes_photo(paired,root,policy),(root/'hero.png').resolve())
            paired['paired_photo_bindings']['context']['sha256']='stale'
            with self.assertRaisesRegex(ValueError,'current source binding'):compose.notes_photo(paired,root,policy)

if __name__=='__main__':unittest.main()

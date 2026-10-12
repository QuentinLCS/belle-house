import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch
from PIL import Image, ImageFilter
sys.path.insert(0, str(Path(__file__).resolve().parents[1]/'scripts'))
import scent_card_blur as b
import compose_image_set as c

FIXTURES=json.loads((Path(__file__).parent/'fixtures/responsive-scent-cards.json').read_text())

class BlurCards(unittest.TestCase):
    def test_sharp_source_and_full_strength_before_text(self):
        with tempfile.TemporaryDirectory() as folder:
            path=Path(folder)/'source.png'
            source=Image.effect_noise((1448,1086),80).convert('RGB');source.save(path)
            canonical=source.crop((0,0,1086,1086))
            receipt={'source':{'crop':[0,0,959,1086], 'subject_box':[40,100,400,800], 'protected_box':[30,100,450,900]},
                     'protected_left_width':959}
            with patch('scent_card_extension.load_extension',return_value=(canonical,receipt)):
                actual,evidence,left=b._background(path,'ignored',(1086,1086),[40/1448,100/1086,400/1448,800/1086])
            self.assertEqual(actual.crop((0,0,452,1086)).tobytes(),canonical.crop((0,0,452,1086)).tobytes())
            blurred=canonical.filter(ImageFilter.GaussianBlur(1086*.025))
            self.assertEqual(actual.crop((552,0,1086,1086)).tobytes(),blurred.crop((552,0,1086,1086)).tobytes())
            self.assertAlmostEqual(left,564*360/1086)
            self.assertEqual(evidence['content_left_x'],564)
            self.assertEqual(evidence['blur']['end_x']-evidence['blur']['start_x'],100)
            self.assertLess(evidence['blur']['end_x'],evidence['content_left_x'])
            receipt['source']['protected_box'][2]=453
            with patch('scent_card_extension.load_extension',return_value=(canonical,receipt)):
                with self.assertRaisesRegex(ValueError,'essential support'):
                    b._background(path,'ignored',(1086,1086),[40/1448,100/1086,400/1448,800/1086])
            receipt['card_geometry']={'blur_start_x':500,'blur_end_x':600,'content_left_x':620}
            with patch('scent_card_extension.load_extension',return_value=(canonical,receipt)):
                adaptive,evidence,left=b._background(path,'ignored',(1086,1086),[40/1448,100/1086,400/1448,800/1086])
            self.assertEqual(adaptive.crop((0,0,500,1086)).tobytes(),canonical.crop((0,0,500,1086)).tobytes())
            self.assertEqual(evidence['blur']['start_x'],500)
            with patch('scent_card_extension.load_extension',return_value=(canonical,receipt)):
                with self.assertRaisesRegex(ValueError,'Photographic blur'):
                    b._background(path,'ignored',(1086,1086),[40/1448,100/1086,400/1448,800/1086],blur_strength=.10)
            self.assertAlmostEqual(left,620*360/1086)
    def test_fixed_template_preserves_sharp_pixels_with_fractional_support(self):
        with tempfile.TemporaryDirectory() as folder:
            path=Path(folder)/'source.png'
            source=Image.effect_noise((400,300),80).convert('RGB');source.save(path)
            canonical=source.crop((0,0,300,300))
            receipt={'source':{'crop':[0,0,300,300], 'subject_box':[40,80,130,230], 'protected_box':[30,80,140.4,250]},
                     'protected_left_width':300}
            with patch('scent_card_extension.load_extension',return_value=(canonical,receipt)):
                actual,evidence,left=b._background(path,'ignored',(300,300),[40/400,80/300,130/400,230/300],layout_template='fixed-r67')
            self.assertEqual(evidence['blur']['start_x'],142)
            self.assertEqual(actual.crop((0,0,142,300)).tobytes(),canonical.crop((0,0,142,300)).tobytes())
            self.assertAlmostEqual(left,360*.52)

    def test_spacious_layout_beats_compact_layout_at_weaker_blur(self):
        with tempfile.TemporaryDirectory() as folder:
            icon=Path(folder)/'icon.png';Image.new('RGBA',(12,12),'green').save(icon)
            layers=[{'label':'Notes','notes':[{'id':'one','png':str(icon)}]}]
            def background(*args,blur_strength,**kwargs):
                image=Image.new('RGB',(360,360));image.info['strength']=blur_strength
                return image,{'source':{'crop':[0,0,360,360],'protected_box':[10,100,120,300]},
                              'scene':{'size':[360,360]},'card_scene_sha256':'scene'},190
            def layout(*args,columns,**kwargs):
                image=args[1]
                if columns==2 and image.info['strength']<.035:
                    raise ValueError('Insufficient text contrast')
                return {'columns':columns,'contrast_checks':[{'minimum_ratio':5}]},image
            with patch.object(b,'_validate_copy',return_value=layers[0]['notes']),patch.object(b,'_background',side_effect=background),patch.object(b,'_layout',side_effect=layout),patch.object(c,'sha',return_value='hash'):
                result=b.render(icon,icon,layers,(360,360),None,'','',descriptions={},extension_path=icon)
            self.assertEqual(result['columns'],2)
    def test_logo_corner_does_not_move_for_contrast(self):
        with tempfile.TemporaryDirectory() as folder:
            logo=Path(folder)/'logo.png';Image.new('RGBA',(64,32),'black').save(logo)
            f=FIXTURES[0];icons={n['id']:Image.new('RGBA',(30,30),'green') for l in f['layers'] for n in l['notes']}
            args=(c,Image.new('RGB',(1440,1440),'#151515'),logo,f['layers'],f['title'],f['subtitle'],f['descriptions'],icons,190,'#FFFFFF',10,0)
            cache={}
            _,first=b._layout(*args,logo_cache=cache)
            _,second=b._layout(*args,logo_cache=cache)
            self.assertEqual(first.tobytes(),second.tobytes())
            record,_=b._layout(*args)
            self.assertEqual(record['belle_house_bounds'][:2],[50,50])
    def test_contrast_rejects_both_inks_on_mixed_luminance(self):
        scene=Image.new('RGB',(40,20),'black');scene.paste('white',(20,0,40,20))
        for ink in ('#000000','#FFFFFF'):
            self.assertFalse(b._contrast(scene,ink,[0,0,40,20])['passed'])
    def test_non_square_fails_before_reading_or_writing(self):
        with self.assertRaisesRegex(ValueError,'only supports square'):
            b.render('missing','missing',[],(1440,1920),'must-not-exist.png','title','brand')
    def test_content_and_mobile_floor_preserved(self):
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder)
            Image.new('RGBA',(64,80),'green').save(root/'icon.png')
            Image.new('RGBA',(64,32),'black').save(root/'logo.png')
            f=FIXTURES[0]
            icons={n['id']:Image.open(root/'icon.png') for l in f['layers'] for n in l['notes']}
            left=564*360/1086
            r,_=b._layout(c,Image.new('RGB',(1440,1440),'#151515'),root/'logo.png',f['layers'],f['title'],f['subtitle'],f['descriptions'],icons,left,'#FFFFFF',10,0)
            expected=[(n['id'],l['label'],f['descriptions']['notes'][n['id']]['text']) for l in f['layers'] for n in l['notes']]
            self.assertEqual([(n['id'],n['tier'],n['description']) for n in r['notes']],expected)
            self.assertGreaterEqual(r['mobile_type_px_at_360']['label'],9)
            self.assertIsNone(r['mobile_type_px_at_360']['description'])
            self.assertEqual(r['spacing']['columns'],2)
            self.assertEqual(r['spacing']['ingredient_order'],['illustration','reflection','label'])
            self.assertEqual(r['spacing']['icon_height_at_360'],44)
            self.assertIsNone(r['brand_logo'])
            self.assertFalse(r['identity_layout']['rendered'])
            self.assertEqual(r['sensory_bounds'],[])
            self.assertLess(r['belle_house_bounds'][2],left*4)
            for note in r['notes']:
                self.assertLess(note['icon_box'][3],note['text_bounds'][0][1])
                self.assertEqual(note['reflection_box'][1],note['icon_box'][3])
                self.assertGreater(note['reflection_box'][3],note['text_bounds'][0][1])
                axis=(note['icon_box'][0]+note['icon_box'][2])/2
                for line in note['text_bounds']:self.assertLessEqual(abs((line[0]+line[2])/2-axis),1)
                self.assertFalse(note['description_rendered'])
            self.assertTrue(all(bounds[0]>=round(left*4) for bounds in r['text_bounds']))
            self.assertTrue(all(check['passed'] for check in r['contrast_checks']))
            self.assertEqual({check['ink'] for check in r['contrast_checks']}, {r['text_ink']})
            self.assertEqual(r['belle_house_ink'], r['text_ink'])
            self.assertEqual({heading['ink'] for heading in r['group_headings']}, {r['text_ink']})
            self.assertIsNone(r['tint'])
    def test_missing_sourced_descriptor_fails_closed(self):
        f=json.loads(json.dumps(FIXTURES[0]));f['descriptions']['notes'].pop(next(iter(f['descriptions']['notes'])))
        with self.assertRaisesRegex(ValueError,'complete sourced'):
            b._validate_copy(f['layers'],f['descriptions'])

    def test_dense_twelve_names_stay_complete(self):
        with tempfile.TemporaryDirectory() as folder:
            logo=Path(folder)/'logo.png';Image.new('RGBA',(64,32),'black').save(logo)
            groups=[('HƯƠNG ĐẦU',['Vải','Lan Nam Phi','Tiêu hồng']),
                    ('HƯƠNG GIỮA',['Mẫu đơn','Hồng Damask','Mộc lan','Tiêu Bourbon','Gừng']),
                    ('HƯƠNG CUỐI',['Nhài','Xạ hương','Hoắc hương','Hổ phách'])]
            layers=[];descriptions={'notes':{}};icons={}
            for group,names in groups:
                layer={'label':group,'notes':[]}
                for name in names:
                    ident=str(len(icons));layer['notes'].append({'id':ident,'label':name})
                    icons[ident]=Image.new('RGBA',(64,64),'green')
                    descriptions['notes'][ident]={'text':'Retained metadata only.'}
                layers.append(layer)
            r,_=b._layout(c,Image.new('RGB',(1440,1440),'#151515'),logo,layers,'Unused','Unused',descriptions,
                          icons,564*360/1086,'#FFFFFF',9,0,columns=3,icon_height=30)
            self.assertEqual([n['id'] for n in r['notes']],[str(i) for i in range(12)])
            self.assertTrue(all(not n['description_rendered'] for n in r['notes']))
            self.assertTrue(all(bounds[3]<=1440 for n in r['notes'] for bounds in n['text_bounds']))

    def test_mark_contrast_ignores_only_transparent_holes(self):
        bg=Image.new('RGB',(20,20),'white');bg.paste('black',(0,0,10,20))
        mark=Image.new('RGBA',(20,20),(255,255,255,0));mark.paste((255,255,255,255),(0,0,10,20))
        self.assertTrue(b._mark_contrast(bg,'#FFFFFF',mark,(0,0))['passed'])
        mark.putpixel((15,10),(255,255,255,255))
        self.assertFalse(b._mark_contrast(bg,'#FFFFFF',mark,(0,0))['passed'])

    def test_dense_thirteen_and_sixteen_complete_grids(self):
        cases=[(8,[['Hoa mộc tê','Hoa mộc lan','Nghệ tây'],['Hoa huệ','Chanh dây','Trầm hương','Hoắc hương Java'],
                    ['Vani Madagascar','Hương nhang','Một dược','Ambroxan','Gỗ tuyết tùng','Xạ hương']]),
               (9,[['Đào ngọt','Táo đỏ','Cam bergamot'],['Lan Nam Phi','Hoa nhài','Hoa hồng','Hoa sứ','Đào xuân'],
                    ['Rêu sồi','Hoắc hương','Vani','Praline','Xạ hương','Hợp hương KAYALI','Gỗ hổ phách','Tonka thanh nhẹ']])]
        with tempfile.TemporaryDirectory() as folder:
            logo=Path(folder)/'logo.png';Image.new('RGBA',(64,32),'black').save(logo)
            for font_size,groups in cases:
                layers=[];descriptions={'notes':{}};icons={}
                for group,names in zip(['HƯƠNG ĐẦU','HƯƠNG GIỮA','HƯƠNG CUỐI'],groups):
                    notes=[]
                    for name in names:
                        ident=str(len(icons));notes.append({'id':ident,'label':name})
                        icons[ident]=Image.new('RGBA',(64,64),'green');descriptions['notes'][ident]={'text':'Metadata only'}
                    layers.append({'label':group,'notes':notes})
                r,_=b._layout(c,Image.new('RGB',(1440,1440),'#151515'),logo,layers,'Unused','Unused',descriptions,
                              icons,564*360/1086,'#FFFFFF',font_size,0,columns=4,icon_height=26)
                self.assertEqual(len(r['notes']),sum(map(len,groups)))
                for n in r['notes']:
                    self.assertLessEqual(n['reflection_box'][3],354*4)
                    self.assertTrue(all(box[3]<=354*4 for box in n['text_bounds']))
                self.assertTrue(all(h['rule_bounds'][0]<h['rule_bounds'][2] for h in r['group_headings']))
                if sum(map(len,groups))==16:
                    dense,_=b._layout(c,Image.new('RGB',(1440,1440),'#151515'),logo,layers,'Unused','Unused',descriptions,
                              icons,238.34254143646407,'#FFFFFF',8,0,columns=3,icon_height=24)
                    self.assertEqual([n['label'] for n in dense['notes']],[name for group in groups for name in group])
                    self.assertTrue(all(box[3]<=354*4 for n in dense['notes'] for box in n['text_bounds']))


    def test_reflection_uncompressed_contact_and_progressive_alpha(self):
        icon=Image.new('RGBA',(20,40))
        for y in range(40):
            for x in range(20):icon.putpixel((x,y),(x,y,80,255))
        reflection=b._reflection(icon)
        self.assertEqual(reflection.size,(20,24))
        self.assertEqual(reflection.getpixel((5,0))[:3],icon.getpixel((5,39))[:3])
        self.assertEqual(reflection.getpixel((5,10))[:3],icon.getpixel((5,29))[:3])
        alpha=[reflection.getpixel((5,y))[3] for y in range(24)]
        self.assertGreater(alpha[0],100)
        self.assertEqual(alpha[-1],0)
        self.assertEqual(alpha,sorted(alpha,reverse=True))
    def test_faint_alpha_tail_does_not_separate_reflection(self):
        with tempfile.TemporaryDirectory() as folder:
            logo=Path(folder)/'logo.png';Image.new('RGBA',(64,32),'black').save(logo)
            icon=Image.new('RGBA',(200,200),(0,255,0,1));icon.paste((0,255,0,255),(30,30,170,150))
            layers=[{'label':'NOTES','notes':[{'id':'one','label':'Leaf'}]}]
            r,canvas=b._layout(c,Image.new('RGB',(1440,1440),'#151515'),logo,layers,'','',{'notes':{'one':{'text':'Metadata'}}},
                              {'one':icon},190,'#FFFFFF',10,0)
            note=r['notes'][0]
            self.assertEqual(note['visible_alpha_threshold'],20)
            self.assertLess(note['visible_alpha_crop'][3],note['scaled_icon_size_before_visible_trim'][1])
            self.assertEqual(note['icon_box'][3],note['reflection_box'][1])
            self.assertEqual(note['icon_box'][0],note['reflection_box'][0])
            center=round((note['icon_box'][0]+note['icon_box'][2])/2)
            self.assertGreater(canvas.getpixel((center,note['reflection_box'][1]))[1],70)

    def test_plain_ink_retains_raw_failure_without_shadow_or_halo(self):
        mask=Image.new('L',(40,40));mask.paste(255,(12,12,28,28))
        mask=mask.filter(ImageFilter.GaussianBlur(1))
        for ink,base in [('#FFFFFF',200),('#000000',1)]:
            with self.subTest(ink=ink):
                canvas=Image.new('RGBA',mask.size)
                canvas.putdata([(base+(x+y)%40,)*3+(255,)
                                for y in range(40) for x in range(40)])
                before=canvas.copy()
                foreground=Image.new('RGBA',canvas.size,ink);foreground.putalpha(mask)
                expected=Image.alpha_composite(before,foreground)
                result=b._paint_supported_ink(canvas,mask,ink,1)
                # Checks all transparent pixels and antialiased edges, including
                # the region where the removed shadow/outline used to spread.
                self.assertEqual(canvas.tobytes(),expected.tobytes())
                self.assertFalse(result['raw']['passed'])
                self.assertFalse(result['passed'])
                self.assertEqual(result['minimum_ratio'],result['raw']['minimum_ratio'])
                self.assertTrue(result['requires_visual_readability_review'])
                self.assertIsNone(result['support'])

    def test_dense_advisory_retains_all_25_labels_illustrations_reflections_and_floors(self):
        names=['Cam bergamot','Galbanum','Gỗ tuyết tùng','Hương labdanum']
        layers=[];icons={};descriptions={'notes':{}}
        index=0
        for tier,count in [('Hương đầu',8),('Hương giữa',9),('Hương cuối',8)]:
            notes=[]
            for _ in range(count):
                ident=str(index);note={'id':ident,'label':names[index%4]};notes.append(note)
                icons[ident]=Image.new('RGBA',(80,80),'green');descriptions['notes'][ident]={'text':'Source-specific note'};index+=1
            layers.append({'label':tier,'notes':notes})
        with tempfile.TemporaryDirectory() as folder:
            logo=Path(folder)/'logo.png';Image.new('RGBA',(64,32),'black').save(logo)
            args=(c,Image.new('RGB',(1440,1440),'white'),logo,layers,'Exact product','Exact concentration',descriptions,icons,187.2,None,8,0)
            kwargs={'columns':4,'icon_height':20,'edge_padding_ratio':.065,'layout_template':'fixed-r67','logo_placement_revision':'six-fixed-slots-r1','allow_advisory_card_geometry':True}
            with self.assertRaisesRegex(ValueError,'overflows'):
                b._layout(*args,**kwargs)
            receipt,_=b._layout(*args,**kwargs,advisory_dense=True)
            self.assertEqual([n['label'] for n in receipt['notes']],[n['label'] for l in layers for n in l['notes']])
            self.assertEqual([n['tier'] for n in receipt['notes']],[l['label'] for l in layers for n in l['notes']])
            self.assertEqual(receipt['note_count'],25)
            self.assertEqual(receipt['mobile_type_px_at_360']['label'],8)
            self.assertEqual(receipt['spacing']['icon_height_at_360'],20)
            self.assertEqual(receipt['edge_padding_ratio'],.065)
            self.assertTrue(all(n['icon_box'] and n['reflection_box'] and n['text_bounds'] and n['label_overlaps_ingredient_art'] for n in receipt['notes']))
            with self.assertRaisesRegex(ValueError,'explicit advisory'):
                b._layout(*args,**{**kwargs,'allow_advisory_card_geometry':False},advisory_dense=True)

    def test_surround_dense_overlap_keeps_25_exact_notes_tiers_and_fixed_inset(self):
        from scent_card_surround import plan_layout
        with tempfile.TemporaryDirectory() as folder:
            icon=Path(folder)/'icon.png';Image.new('RGBA',(80,80),'green').save(icon)
            layers=[];index=0
            for tier,count in [('Hương đầu',8),('Hương giữa',9),('Hương cuối',8)]:
                notes=[]
                for _ in range(count):
                    notes.append({'id':str(index),'label':['Cam bergamot','Galbanum','Gỗ tuyết tùng','Hương labdanum'][index%4],'png':str(icon)});index+=1
                layers.append({'label':tier,'notes':notes})
            plan,_,zones=plan_layout(layers,(1086,1086),[400,100,700,1000],edge_padding_ratio=.065,layout_template='fixed-r67',allow_advisory_card_geometry=True)
            self.assertEqual(sorted(item['note']['id'] for section in plan for item in section['items']),sorted(str(i) for i in range(25)))
            self.assertTrue(all(section['edge_padding_ratio_applied']==.065 for section in plan))
            self.assertTrue(all(item['font_size']>=8 and item['height']>=16 for section in plan for item in section['items']))
            self.assertEqual({section['label'] for section in plan},{layer['label'] for layer in layers})
            self.assertTrue(any(section['content_reflow']=='advisory_dense_own_art_label_overlap' for section in plan))
            self.assertEqual(zones['left'][0],23.4)

    def test_top_left_mark_cannot_cover_protected_bottle(self):
        with tempfile.TemporaryDirectory() as folder:
            logo=Path(folder)/'logo.png';Image.new('RGBA',(64,32),'black').save(logo)
            with self.assertRaisesRegex(ValueError,'top-left'):
                b._layout(c,Image.new('RGB',(1440,1440),'#151515'),logo,[],'Unused','Unused',{},
                          {},180,'#FFFFFF',10,0,protected_box=[0,0,1440,350])

if __name__=='__main__':unittest.main()

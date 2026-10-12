import json
from pathlib import Path
import sys
import tempfile
import unittest
from PIL import Image
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
import scent_card_surround as s


class SurroundCards(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup);self.root=Path(self.temp.name)
        self.source=self.root/'source.png';Image.new('RGB',(400,300),'#9cabac').save(self.source)
        self.icon=self.root/'icon.png';Image.new('RGBA',(64,64),'green').save(self.icon)
        self.logo=self.root/'logo.png';Image.new('RGBA',(80,30),'black').save(self.logo)
        self.source_spec={'job':'job','variant':'context','source_asset_id':'hero','source_role':'hero',
                          'source':{'path':str(self.source),'sha256':s.sha(self.source),'crop':[50,0,350,300],
                                    'subject_box':[160,80,240,210],'protected_box':[155,75,245,220]}}

    def layers(self,groups):
        return [{'label':label,'notes':[{'id':f'{i}-{j}','label':name,'png':str(self.icon)} for j,name in enumerate(names)]} for i,(label,names) in enumerate(groups)]

    def test_exact_source_crop_and_tampered_scene_rejected(self):
        path=s.prepare_source(self.source_spec,self.root/'bound')
        scene,e=s.verify_source(self.root,path,self.source)
        self.assertEqual(scene.tobytes(),Image.open(self.source).convert('RGB').crop((50,0,350,300)).tobytes())
        self.assertEqual(e['native_subject_box'],[110,80,190,210])
        changed=Image.open(e['scene']['path']);changed.putpixel((0,0),(0,0,0));changed.save(e['scene']['path'])
        with self.assertRaisesRegex(ValueError,'scene changed'):s.verify_source(self.root,path,self.source)

    def test_source_bounds_tampering_and_clipped_bottle_fail(self):
        path=s.prepare_source(self.source_spec,self.root/'bound')
        receipt=json.loads(path.read_text());receipt['native_subject_box'][2]-=1;path.write_text(json.dumps(receipt))
        with self.assertRaisesRegex(ValueError,'bounds changed'):s.verify_source(self.root,path,self.source)
        clipped=json.loads(json.dumps(self.source_spec));clipped['source']['crop']=[0,0,200,200]
        with self.assertRaisesRegex(ValueError,'clips bottle'):s.prepare_source(clipped,self.root/'bad')
        self.assertFalse((self.root/'bad').exists())

    def test_flat_group_flows_without_inventing_or_repeating_headings(self):
        layers=self.layers([('CÁC NỐT HƯƠNG',['Vải','Hoa hồng','Gừng','Vani','Nhài','Cam'])])
        resolved=s.resolve_placements(layers)
        self.assertEqual(sum(p['show_heading'] for p in resolved),1)
        self.assertEqual({p['label'] for p in resolved},{'CÁC NỐT HƯƠNG'})
        self.assertEqual(sorted(n for p in resolved for n in p['note_ids']),sorted(n['id'] for n in layers[0]['notes']))
        duplicate=[{'zone':'left','group_index':0,'note_ids':['0-0','0-0']}]
        with self.assertRaisesRegex(ValueError,'exactly once'):s.resolve_placements(layers,duplicate)

    def test_sixteen_notes_fit_extended_canvas_without_omission(self):
        layers=self.layers([('HƯƠNG ĐẦU',['Đào ngọt','Táo đỏ','Cam bergamot']),
                            ('HƯƠNG GIỮA',['Lan Nam Phi','Hoa nhài','Hoa hồng','Hoa sứ','Đào xuân']),
                            ('HƯƠNG CUỐI',['Rêu sồi','Hoắc hương','Vani','Praline','Xạ hương','Hợp hương KAYALI','Gỗ hổ phách','Tonka thanh nhẹ'])])
        plan,_,_=s.plan_layout(layers,(1448,1448),[550,250,900,920])
        items=[item for group in plan for item in group['items']]
        self.assertEqual(len(items),16)
        self.assertEqual(len({item['note']['id'] for item in items}),16)
        self.assertTrue(all(item['height']>=24 and item['font_size']>=8 for item in items))
        with self.assertRaisesRegex(ValueError,'extension required'):
            s.plan_layout(layers,(1448,1448),[100,250,1348,920])

    def test_preflight_enforces_no_blur_topcenter_without_writing(self):
        receipt=s.prepare_source(self.source_spec,self.root/'bound')
        layers=self.layers([('NOTES',['Rose','Ginger','Musk'])])
        descriptor={'text':'Source description','source_url':'https://example.test/product','basis':'brand_product'}
        notes={'layers':layers,'descriptions':{'summary':descriptor,'notes':{n['id']:descriptor for l in layers for n in l['notes']}}}
        note_path=self.root/'notes.json';note_path.write_text(json.dumps(notes))
        spec={**self.source_spec,'source_receipt':str(receipt),'notes_spec':str(note_path),'logo':str(self.logo),'output_dir':str(self.root/'render'),'scent_key':'perfume'}
        spec_path=self.root/'spec.json';spec_path.write_text(json.dumps(spec))
        result=s.render(spec_path,preflight=True)
        self.assertEqual(result['background']['radius_native'],0)
        self.assertEqual(result['logo_anchor'],'top-center')
        self.assertEqual((result['logo_bounds'][0]+result['logo_bounds'][2])/2,720)
        self.assertEqual(len(result['group_headings']),1)
        self.assertEqual(result['uniform_ink']['mode'],'one_color_per_card')
        self.assertEqual({check['ink'] for check in result['contrast_checks']},{result['text_ink']})
        self.assertEqual({heading['ink'] for heading in result['group_headings']},{result['text_ink']})
        self.assertFalse((self.root/'render').exists())
        spec['background_mode']='local-blur';spec_path.write_text(json.dumps(spec))
        with self.assertRaisesRegex(ValueError,'no added blur'):s.render(spec_path,preflight=True)
        self.assertFalse((self.root/'render').exists())

    def test_zero_logo_headroom_reports_geometry_without_pillow_crash(self):
        self.source_spec['source']['subject_box']=[160,2,240,210]
        self.source_spec['source']['protected_box']=[155,0,245,220]
        receipt=s.prepare_source(self.source_spec,self.root/'bound')
        layers=self.layers([('NOTES',['Rose','Ginger','Musk'])])
        descriptor={'text':'Source description','source_url':'https://example.test/product','basis':'brand_product'}
        notes={'layers':layers,'descriptions':{'summary':descriptor,'notes':{n['id']:descriptor for l in layers for n in l['notes']}}}
        note_path=self.root/'notes.json';note_path.write_text(json.dumps(notes))
        spec={**self.source_spec,'source_receipt':str(receipt),'notes_spec':str(note_path),'logo':str(self.logo),'output_dir':str(self.root/'render'),'scent_key':'perfume'}
        spec_path=self.root/'spec.json';spec_path.write_text(json.dumps(spec))
        with self.assertRaisesRegex(ValueError,'logo lacks clear space'):
            s.render(spec_path,preflight=True)
        self.assertFalse((self.root/'render').exists())

    def test_requested_padding_never_shrinks_to_make_a_zone_fit(self):
        layers=self.layers([('NOTES',['Rose','Ginger','Musk'])])
        # At 5% the left zone is 40px; at 10% it is only 22px.
        bounds=[183,180,817,900]
        placements=[{'zone':'left','group_index':0,'note_ids':['0-0','0-1','0-2']}]
        plan,_,_=s.plan_layout(layers,(1000,1000),bounds,placements,edge_padding_ratio=.05)
        self.assertTrue(all(p['edge_padding_ratio_applied']==.05 for p in plan))
        with self.assertRaisesRegex(ValueError,'cannot fit'):
            s.plan_layout(layers,(1000,1000),bounds,placements,edge_padding_ratio=.10)


if __name__=='__main__':unittest.main()

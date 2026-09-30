import copy
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import scent_categories as sc
import category_delivery as cd
from PIL import Image, ImageDraw


class SelectionTests(unittest.TestCase):
    def test_question_folder_uses_headline_not_theme(self):
        cfg = {'headline': 'Bạn muốn tỏa hương như thế nào?'}
        plan = {'question': cfg['headline'], 'category': 'floral',
                'exports': [{'headline': {'text': cfg['headline']}}]}
        self.assertEqual(cd.question_folder(plan, cfg), cfg['headline'])
        plan['category'] = 'woody'
        self.assertEqual(cd.question_folder(plan, cfg), cfg['headline'])
        plan['exports'][0]['headline']['text'] = 'Different question'
        with self.assertRaises(ValueError): cd.question_folder(plan, cfg)

    def setUp(self):
        self.cfg = {'categories': {'sweet': {}, 'floral': {}}, 'min_products': 8, 'target_products': 8, 'max_products': 8}
        self.products = [{'id': str(i), 'categories': {'sweet': {}}} for i in range(16)]

    def test_prioritizes_unused_and_reservations(self):
        plan = {'category': 'floral', 'status': 'planned', 'product_ids': [str(i) for i in range(8)]}
        result = sc.select(self.products, [plan], self.cfg, 'seed')
        self.assertEqual({p['id'] for p in result[1]}, {str(i) for i in range(8,16)})
        self.assertEqual(result, sc.select(self.products, [plan], self.cfg, 'seed'))

    def test_cancelled_does_not_count_and_small_category_waits(self):
        self.assertIsNone(sc.select(self.products[:7], [], self.cfg, 'x'))
        cancelled = {'category': 'sweet', 'status': 'cancelled', 'product_ids': ['0']}
        self.assertEqual(sc.select(self.products, [cancelled], self.cfg, 'x'), sc.select(self.products, [], self.cfg, 'x'))

    def test_cycle_covers_all_before_repeat(self):
        plans = []
        for i in range(2):
            category, chosen = sc.select(self.products, plans, self.cfg, str(i))
            plans.append({'category': category, 'status': 'released', 'product_ids': [p['id'] for p in chosen]})
        self.assertEqual(len(set(plans[0]['product_ids']) | set(plans[1]['product_ids'])), 16)


class CatalogTests(unittest.TestCase):
    def test_faint_outlying_alpha_does_not_shift_visible_bottle(self):
        image=Image.new('RGBA',(600,600),(0,0,0,0))
        draw=ImageDraw.Draw(image)
        draw.rectangle((200,100,400,500),fill=(80,100,80,255))
        image.putpixel((0,0),(255,255,255,1))
        image.putpixel((599,599),(255,255,255,7))
        self.assertEqual(sc.visible_bottle_box(image),(200,100,401,501))
        self.assertEqual(image.getpixel((599,599))[3],7)

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(); self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        (self.root / 'assets/brand').mkdir(parents=True)
        (self.root / 'config').mkdir()
        source = Image.new('RGBA', (1200, 1800))
        ImageDraw.Draw(source).rectangle((300, 100, 900, 1700), fill='brown')
        source.save(self.root / 'assets/bottle.png')
        logo = Image.new('RGBA', (300, 100)); ImageDraw.Draw(logo).rectangle((10, 10, 290, 90), fill='black')
        logo.save(self.root / 'assets/brand/belle-house-logo-black-transparent.png')
        project = Path(__file__).resolve().parents[1]
        (self.root / 'config/export-profiles.json').write_bytes((project / 'config/export-profiles.json').read_bytes())
        self.cfg = json.loads((project / 'config/workflow.json').read_text())['category_roundups']
        self.cfg.update(default_layout='ring',min_products=8,target_products=8,max_products=8)
        font_path = Path(self.cfg['display_font']['path'])
        (self.root/font_path).parent.mkdir(parents=True, exist_ok=True)
        (self.root/font_path).write_bytes((project/font_path).read_bytes())
        import shutil
        shutil.copytree(project/'assets/brand-logos',self.root/'assets/brand-logos')
        (self.root/'data/state').mkdir(parents=True,exist_ok=True)
        shutil.copy(project/'data/state/brand-logos.json',self.root/'data/state/brand-logos.json')
        cutout_sha = sc.sha(self.root / 'assets/bottle.png')
        self.product = {'id': 'sample', 'active': True, 'brand': 'Dior', 'name': 'Example perfume', 'subtitle': 'Eau de parfum',
                        'source_url': 'https://example.com/product', 'source_revision': 'r1', 'categories': {'sweet': {'source_url': 'https://example.com/product', 'rationale': 'Test fixture'}},
                        'cutout': {'path': 'assets/bottle.png', 'sha256': cutout_sha, 'source_reference_ids': ['test'], 'source_hashes': [cutout_sha], 'material_assessment_revision': 'test-r1',
                                   'qa': {'sha256': cutout_sha, 'status': 'passed', 'observations': 'Synthetic fixture, not a real product inspection', **dict.fromkeys(sc.CHECKS, True)}}}

    def test_stale_cutout_and_missing_material_gate(self):
        sc.eligible(self.product, self.cfg, self.root)
        bad = copy.deepcopy(self.product); bad['cutout']['qa']['glass_on_light_dark_colour'] = False
        with self.assertRaises(ValueError): sc.eligible(bad, self.cfg, self.root)
        (self.root / 'assets/bottle.png').write_bytes(b'changed')
        with self.assertRaises(ValueError): sc.eligible(self.product, self.cfg, self.root)

    def test_render_all_formats_and_qa_binding(self):
        products = []
        for i in range(8):
            product = copy.deepcopy(self.product); product['id'] = str(i); product['name'] = 'A' if i%2 else 'Example perfume'; product['subtitle'] = '' if i%3 else 'Eau de parfum'; products.append(product)
        plan = {'id': 'test', 'category': 'sweet', 'profiles': self.cfg['profiles'], 'catalog_binding': sc.digest(products), 'product_ids': [p['id'] for p in products]}
        plan['mood_images'] = []
        for i in range(4):
            path=self.root/f'assets/mood-{i}.png';Image.new('RGB',(600,600),(i*50,40,80)).save(path)
            plan['mood_images'].append({'path':str(path.relative_to(self.root)),'sha256':sc.sha(path),'usage_status':'owned','source_url':'fixture','fit_rationale':'Synthetic test image'})
        result = sc.render(plan, products, self.cfg, self.root); plan.update(result)
        self.assertEqual(len(plan['exports']), 1)
        for export in plan['exports']:
            self.assertEqual(export['profile'], 'square')
            self.assertTrue(export['headline']['text'])
            self.assertGreaterEqual(export['headline']['font_size'],62)
            self.assertGreaterEqual(export['typography']['name'],30)
            self.assertGreaterEqual(export['typography']['brand'],25)
            for b in export['bounds']:
                x,y,r,bottom=b['bottle']
                self.assertTrue(abs((bottom-y)-1440*.15)<=1 or abs((r-x)-1440*.205)<=1)
            for row in range(3):
                self.assertEqual(len({b['bottle'][3] for b in export['bounds'] if b['row']==row}),1)
                self.assertEqual(len({b['brand_y'] for b in export['bounds'] if b['row']==row}),1)
            for col in range(3):
                centres=[(b['bottle'][0]+b['bottle'][2])/2 for b in export['bounds'] if b['column']==col]
                self.assertLessEqual(max(centres)-min(centres),1)
            for bounds in export['bounds']:
                self.assertLessEqual(bounds['text_bottom'], bounds['cell_bottom'])
            centre_bottom = max(m[3] for m in export['mood_bounds'])
            lower_bottle_top = min(b['bottle'][1] for b in export['bounds'] if b['row']==2)
            self.assertGreaterEqual(lower_bottle_top-centre_bottom,32)
            top_labels_bottom = max(b['text_bottom'] for b in export['bounds'] if b['row']==0)
            self.assertGreaterEqual(export['theme_band'][1]-top_labels_bottom,32)
            self.assertGreaterEqual(export['spacing']['measured_cell_gap'],32)
        single_plan = {**plan, 'center_mode':'single_photo', 'mood_images':plan['mood_images'][:1]}
        single_cfg = copy.deepcopy(self.cfg)
        single_cfg['categories']['sweet']['question'] = 'Mùi hương nào phù hợp với bản mệnh của bạn?'
        single_export = sc.render(single_plan,products,single_cfg,self.root)['exports'][0]
        self.assertEqual(len(single_export['mood_bounds']),1)
        self.assertEqual(single_export['headline']['font_size'],62)
        self.assertGreaterEqual(single_export['headline']['bounds'][0],1440*.04)
        self.assertLessEqual(single_export['headline']['bounds'][2],1440*.96)
        self.assertGreaterEqual(min(b['bottle'][1] for b in single_export['bounds'] if b['row']==2)-single_export['mood_bounds'][0][3],32)
        with self.assertRaises(ValueError): cd.family_ready(plan, {'products': products}, self.cfg, self.root)
        plan['qa'] = {'status': 'passed', 'observations': 'Synthetic test fixture', 'binding': sc.digest({'catalog': plan['catalog_binding'], 'exports': plan['exports'], 'logo': plan['logo_sha256'], 'moods': plan['mood_binding'], 'design': plan['design_binding']}),
                      **dict.fromkeys(['all_formats_inspected', 'labels_readable', 'whole_bottles', 'glass_and_edges', 'logo_contrast', 'mood_fit'], True)}
        cd.family_ready(plan, {'products': products}, self.cfg, self.root)
        demo=copy.deepcopy(plan);demo['demo_only']=True
        with self.assertRaises(ValueError):cd.family_ready(demo, {'products':products},self.cfg,self.root)
        changed=copy.deepcopy(self.cfg);changed['categories']['sweet']['header_colour']='#ABCDEF'
        with self.assertRaises(ValueError):cd.family_ready(plan, {'products':products},changed,self.root)
        with self.assertRaises(ValueError):sc.render(plan,products[:7],self.cfg,self.root)
        bad=copy.deepcopy(plan['exports'][0]);bad['bounds'][3]['bottle'][0]+=12
        with self.assertRaises(ValueError):sc.validate_layout(bad)
        bad=copy.deepcopy(plan['exports'][0]);bad['bounds'][1]['bottle_baseline']+=2
        with self.assertRaises(ValueError):sc.validate_layout(bad)
        bad=copy.deepcopy(plan['exports'][0])
        bottom_top=min(b['bottle'][1] for b in bad['bounds'] if b['row']==2)
        for mood in bad['mood_bounds'][2:]:mood[3]=bottom_top-1
        bad['spacing']['center_bounds'][3]=bottom_top-1
        with self.assertRaisesRegex(ValueError,'empty gutter'):sc.validate_layout(bad)
        bad=copy.deepcopy(plan['exports'][0]);middle=bad['bounds'][3]
        middle['cell'][3]=min(b['cell'][1] for b in bad['bounds'] if b['row']==2)-1
        with self.assertRaisesRegex(ValueError,'empty gutter'):sc.validate_layout(bad)
        bad=copy.deepcopy(plan['exports'][0]);bad['bounds'][0]['text_boxes'][0][2]=bad['bounds'][0]['cell'][2]+2
        with self.assertRaisesRegex(ValueError,'reserved grid cell'):sc.validate_layout(bad)
        plan['rejected'] = True
        with self.assertRaises(ValueError): cd.family_ready(plan, {'products': products}, self.cfg, self.root)


if __name__ == '__main__': unittest.main()

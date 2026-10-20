import copy
import unittest
from pathlib import Path
from PIL import Image
import test_scent_categories as fixtures
import scent_categories as sc
import collection_split as cs
import brand_logos

REV = 'split-list-stacked-lockup-r1'
LOCAL_LOGO = Path(__file__).resolve().parents[1] / 'assets/brand-logos/vilhelm-black.png'


@unittest.skipUnless(LOCAL_LOGO.exists(), 'needs the local authentic brand-logo library (assets/ is not in Git)')
class StackedLockupSlotTests(unittest.TestCase):
    def setUp(self):
        fixtures.CatalogTests.setUp(self)
        self.cfg.update(default_layout='split_list', min_products=6, target_products=6, max_products=6)
        brands = ['Tom Ford', 'Dior', 'Gucci', 'Jo Malone London', 'Tom Ford', 'Vilhelm Parfumerie']
        self.products = []
        for i, brand in enumerate(brands):
            p = copy.deepcopy(self.product); p.update(id=str(i), brand=brand, name='Perfume ' + str(i)); self.products.append(p)
        path = self.root / 'assets/mood.png'; Image.new('RGB', (600, 800), '#e9caaa').save(path)
        moods = [{'path': 'assets/mood.png', 'sha256': sc.sha(path), 'usage_status': 'owned', 'source_url': 'fixture', 'fit_rationale': 'Synthetic theme'}]
        self.plan = {'id': 'test', 'category': 'sweet', 'profiles': ['square'], 'layout': 'split_list', 'status': 'planned',
                     'product_ids': [p['id'] for p in self.products], 'catalog_binding': sc.digest(self.products),
                     'center_mode': 'single_photo', 'mood_images': moods}

    def render(self, plan):
        return sc.render(copy.deepcopy(plan), self.products, self.cfg, self.root)['exports'][0]

    def test_unmarked_render_is_unchanged_and_carries_no_slot(self):
        e = self.render(self.plan)
        self.assertNotIn('logo_slot_revision', e)
        self.assertTrue(all('logo_slot' not in b for b in e['bounds']))
        vil = e['bounds'][5]['brand_logo']
        self.assertTrue(vil['sizing']['limited_by_bounds'])
        self.assertEqual(vil['bounds'][3] - vil['bounds'][1], 30)
        bad = copy.deepcopy(e); bad['bounds'][0]['logo_slot'] = {'revision': REV, 'extended': False}
        with self.assertRaises(ValueError): cs.validate(bad)

    def test_marked_render_extends_only_the_undersized_stacked_lockup(self):
        plain = self.render(self.plan)
        marked = self.render({**self.plan, 'logo_slot_revision': REV})
        self.assertEqual(marked['logo_slot_revision'], REV)
        # A new content-addressed folder; the earlier render's bytes stay in place.
        self.assertNotEqual(marked['path'], plain['path'])
        self.assertEqual(sc.sha(self.root / plain['path']), plain['sha256'])
        for i in range(5):
            self.assertFalse(marked['bounds'][i]['logo_slot']['extended'])
            self.assertEqual(marked['bounds'][i]['brand_logo'], plain['bounds'][i]['brand_logo'])
            self.assertEqual(marked['bounds'][i]['text_boxes'], plain['bounds'][i]['text_boxes'])
        # Jo Malone is stacked but its widest band already clears the floor.
        jo = marked['bounds'][3]['logo_slot']
        self.assertEqual(jo['ink_bands'], 2); self.assertGreaterEqual(jo['common_wordmark_px'], cs.WORDMARK_FLOOR)
        row = marked['bounds'][5]; slot = row['logo_slot']; logo = row['brand_logo']
        self.assertTrue(slot['extended']); self.assertLess(slot['common_wordmark_px'], cs.WORDMARK_FLOOR)
        # Same ink target as every other row; proportions kept, nothing stretched.
        self.assertEqual(logo['sizing']['target_ink_area'], plain['bounds'][5]['brand_logo']['sizing']['target_ink_area'])
        self.assertFalse(logo['sizing']['limited_by_bounds'])
        w, h = logo['bounds'][2] - logo['bounds'][0], logo['bounds'][3] - logo['bounds'][1]
        source = brand_logos.resolve('Vilhelm Parfumerie', self.root)['variants']['black']['size']
        self.assertAlmostEqual(w / h, source[0] / source[1], delta=.06)
        band = cs.wordmark_band('Vilhelm Parfumerie', self.root)
        self.assertGreaterEqual(band['band_height'] * h / band['height'], 18)
        self.assertGreaterEqual(row['text_boxes'][0][1], logo['bounds'][3] + cs.NAME_GAP - 1)
        self.assertLessEqual(row['text_boxes'][-1][3], row['cell'][3])
        cs.validate(marked)
        bad = copy.deepcopy(marked); bad['bounds'][5]['text_boxes'][0][1] = logo['bounds'][3] - 5
        with self.assertRaises(ValueError): cs.validate(bad)
        bad = copy.deepcopy(marked); del bad['bounds'][2]['logo_slot']
        with self.assertRaises(ValueError): cs.validate(bad)

    def test_two_line_name_keeps_text_inside_the_row(self):
        self.products[5]['name'] = 'Mango Skin Extraordinarily Long Edition Name'
        self.plan['catalog_binding'] = sc.digest(self.products)
        row = self.render({**self.plan, 'logo_slot_revision': REV})['bounds'][5]
        self.assertGreater(len(row['text_boxes']), 3)
        self.assertLessEqual(row['text_boxes'][-1][3], row['cell'][3])

    def test_unknown_revision_and_released_plans_are_refused(self):
        with self.assertRaises(ValueError): self.render({**self.plan, 'logo_slot_revision': 'other'})
        with self.assertRaises(ValueError):
            sc.adopt_logo_slot({**self.plan, 'status': 'released', 'released_at': 'x'}, REV, self.cfg)
        with self.assertRaises(ValueError): sc.adopt_logo_slot({**self.plan, 'layout': 'ring'}, REV, self.cfg)
        with self.assertRaises(ValueError): sc.adopt_logo_slot(dict(self.plan), 'other', self.cfg)

    def test_adoption_keeps_selection_and_moves_prior_render_to_history(self):
        plan = copy.deepcopy(self.plan); plan.update(sc.render(plan, self.products, self.cfg, self.root))
        plan['qa'] = {'status': 'failed', 'known_defects': ['wordmark unreadable']}
        before = copy.deepcopy(plan)
        sc.adopt_logo_slot(plan, REV, self.cfg)
        self.assertEqual(plan['render_history'], [{k: before[k] for k in ('status', 'exports', 'logo_sha256', 'mood_binding', 'design_binding', 'qa')}])
        for k in ('product_ids', 'catalog_binding', 'mood_images', 'design_binding'):
            self.assertEqual(plan[k], before[k])
        again = copy.deepcopy(plan); sc.adopt_logo_slot(again, REV, self.cfg)
        self.assertEqual(again, plan)

    def test_paste_target_box_defaults_to_the_fit_box(self):
        a = Image.new('RGBA', (290, 30)); b = Image.new('RGBA', (290, 30))
        self.assertEqual(brand_logos.paste(a, 'Tom Ford', (0, 0, 290, 30), 'black', self.root),
                         brand_logos.paste(b, 'Tom Ford', (0, 0, 290, 30), 'black', self.root, target_box=(290, 30)))
        self.assertEqual(a.tobytes(), b.tobytes())


if __name__ == '__main__': unittest.main()

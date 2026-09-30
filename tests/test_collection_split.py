import copy
import json
import unittest
from pathlib import Path
from unittest.mock import patch
from PIL import Image
import test_scent_categories as fixtures
import scent_categories as sc
import category_delivery as cd


class SplitProductionTests(unittest.TestCase):
    def setUp(self):
        fixtures.CatalogTests.setUp(self)
        self.cfg.update(default_layout='split_list',min_products=6,target_products=6,max_products=6)
        self.products=[]
        for i in range(8):
            p=copy.deepcopy(self.product);p.update(id=str(i),name='Perfume '+str(i));self.products.append(p)
        path=self.root/'assets/mood.png';Image.new('RGB',(600,800),'#e9caaa').save(path)
        self.moods=[{'path':'assets/mood.png','sha256':sc.sha(path),'usage_status':'owned','source_url':'fixture','fit_rationale':'Synthetic theme'}]
        self.plan={'id':'test','category':'sweet','profiles':['square'],'layout':'split_list',
                   'product_ids':[p['id'] for p in self.products[:6]],'catalog_binding':sc.digest(self.products[:6]),
                   'center_mode':'single_photo','mood_images':self.moods}

    def test_real_split_release_requires_current_qa_and_exact_six(self):
        p=self.plan;p.update(sc.render(p,self.products[:6],self.cfg,self.root))
        e=p['exports'][0];self.assertFalse(e['demo_only']);self.assertEqual(len(e['bounds']),6)
        self.assertTrue(e['path'].startswith('outputs/category-roundups/'))
        self.assertEqual(e['artwork_corner_radius'],32)
        with self.assertRaises(ValueError):cd.family_ready(p,{'products':self.products},self.cfg,self.root)
        p['qa']={'status':'passed','observations':'Synthetic layout check',
                 'binding':sc.digest({'catalog':p['catalog_binding'],'exports':p['exports'],'logo':p['logo_sha256'],'moods':p['mood_binding'],'design':p['design_binding']}),
                 **dict.fromkeys(['all_formats_inspected','labels_readable','whole_bottles','glass_and_edges','logo_contrast','mood_fit'],True)}
        cd.family_ready(p,{'products':self.products},self.cfg,self.root)
        with self.assertRaises(ValueError):sc.render(p,self.products,self.cfg,self.root)
        bad=copy.deepcopy(e);bad['title_gradient']['minimum_text_contrast']=2
        with self.assertRaises(ValueError):sc.validate_layout(bad)
        bad=copy.deepcopy(e);bad['bounds'][1]['cell'][1]=bad['bounds'][0]['cell'][3]-1
        with self.assertRaises(ValueError):sc.validate_layout(bad)

    def test_six_selection_respects_all_historical_exposures(self):
        selected=sc.select(self.products,[],self.cfg,'seed')
        self.assertEqual(len(selected[1]),6)
        old={'status':'released','category':'sweet','product_ids':['0','1','2','3','4','5'],
             'counted_product_ids':[str(i) for i in range(8)]}
        # Removed bottles 6/7 must still count as historical appearances.
        with patch.object(sc.random,'Random',wraps=sc.random.Random):
            a=sc.select(self.products,[old],self.cfg,'s')
            b=sc.select(self.products,[{**old,'product_ids':old['counted_product_ids']}],self.cfg,'s')
        self.assertEqual(a,b)

    def test_migration_preserves_identity_history_and_rejects_unbound_selection(self):
        p={**self.plan,'layout':'ring','product_ids':[x['id'] for x in self.products],
           'status':'released','released_at':'2026-09-28T10:00:00+00:00',
           'question':sc.question_text(self.cfg,'sweet'),'counted_product_ids':[x['id'] for x in self.products]}
        sc.adopt_split(p,{'products':self.products},self.cfg,'Explicit user migration',self.root)
        self.assertEqual(p['id'],'test');self.assertEqual(len(p['product_ids']),6)
        self.assertEqual(len(p['counted_product_ids']),8);self.assertEqual(len(p['revision_history'][-1]['product_ids']),8)
        self.assertEqual(p['revision_of_release'],p['released_at']);self.assertNotIn('qa',p)
        sc.validate_selection_revision(p,[str(i) for i in range(8)])
        bad=copy.deepcopy(p);bad['product_ids'][0]='7'
        with self.assertRaises(ValueError):sc.validate_selection_revision(bad,[str(i) for i in range(8)])
        before=copy.deepcopy(p);sc.adopt_split(p,{'products':self.products},self.cfg,'Repeat',self.root)
        self.assertEqual(p,before)

if __name__=='__main__':unittest.main()

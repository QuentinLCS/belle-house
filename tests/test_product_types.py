import copy
import hashlib
import json
from pathlib import Path
import sys
import tempfile
import unittest
from datetime import datetime
import openpyxl
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
import product_types as pt
import product_library as pl
import bottle_library as bl
import read_schedule as rs

class ProductTypesTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup);self.root=Path(self.temp.name)
        from PIL import Image
        Image.new('RGB',(20,20),'red').save(self.root/'ref.png')
        self.product={'id':'bag-a','product_type':'handbag','identity':{k:{'value':k+' verified','reference_ids':['official']} for k in pt.IDENTITY_FIELDS},'references':[{'id':'official','url':'https://brand.test/exact-model','creator':'Brand','permitted_use':'reference_only','path':'ref.png','sha256':hashlib.sha256((self.root/'ref.png').read_bytes()).hexdigest(),'views':['front','back','side','detail']}]}
    def test_legacy_read_is_nonmutating(self):
        p={'brand':'Brand','name':'Perfume','size':'100ml'};before=json.dumps(p)
        self.assertEqual(pt.product_type(p),'perfume');self.assertEqual(json.dumps(p),before)
        self.assertEqual(bl.identity(p),'brand|perfume||100ml')
    def test_unknown_and_brand_alone_not_guessed(self):
        self.assertIsNone(pt.classify_schedule_product('Dior'))
        self.assertIsNone(pt.classify_schedule_product('Dior','shoes'))
        self.assertEqual(pt.classify_schedule_product('Dior shoulder bag'),'handbag')
        with self.assertRaises(ValueError):pt.product_type({'product_type':'unresolved'})
    def test_reference_authentication_and_atomic_return(self):
        self.assertIs(pt.validate_handbag_identity(self.product,self.root),self.product)
        self.assertEqual(pl.inventory({'products':[self.product]},self.root)[0],[self.product])
        (self.root/'ref.png').write_bytes(b'changed')
        with self.assertRaisesRegex(ValueError,'bytes changed'):pt.validate_handbag_identity(self.product,self.root)
    def test_missing_fact_reference_and_views_rejected(self):
        for mutate in [lambda p:p['identity']['straps'].update(reference_ids=['missing']),lambda p:p['references'][0].update(views=['back']),lambda p:p['references'].append(copy.deepcopy(p['references'][0])),lambda p:p['references'][0].update(permitted_use='licensed_reuse')]:
            p=copy.deepcopy(self.product);mutate(p)
            with self.assertRaises(ValueError):pt.validate_handbag_identity(p,self.root)
    def test_partial_views_and_explicit_unknown_optional_facts(self):
        p=copy.deepcopy(self.product);p['references'][0]['views']=['front'];p['identity']['size']={'status':'unknown','value':'unknown','reference_ids':[]}
        self.assertIs(pt.validate_handbag_identity(p,self.root),p)
        with self.assertRaises(ValueError):pt.validate_handbag_identity(p,self.root,required_views=['back'])
        p['identity']['material']={'status':'unknown','value':'unknown','reference_ids':[]}
        with self.assertRaises(ValueError):pt.validate_handbag_identity(p,self.root)
    def test_explicit_null_and_malformed_evidence_fail_closed(self):
        with self.assertRaises(ValueError):pt.product_type({'product_type':None})
        for mutate in [lambda p:p['references'][0].update(url='https:bogus'),lambda p:p['identity']['size'].update(reference_ids=[{}]),lambda p:p['references'].append(None)]:
            p=copy.deepcopy(self.product);mutate(p)
            with self.assertRaises(ValueError):pt.validate_handbag_identity(p,self.root)
        p=copy.deepcopy(self.product);p['identity']['size']=None
        self.assertEqual(pl.inventory({'products':[p]},self.root)[0],[])
    def test_hash_alone_cannot_certify_non_image_reference(self):
        (self.root/'ref.png').write_bytes(b'not an image')
        self.product['references'][0]['sha256']=hashlib.sha256(b'not an image').hexdigest()
        with self.assertRaisesRegex(ValueError,'decode'):pt.validate_handbag_identity(self.product,self.root)
    def test_unicode_whitespace_identity_normalized(self):
        p=copy.deepcopy(self.product);p['identity']['model']['value']='  MODEL   VERIFIED  '
        self.assertEqual(bl.identity(p),bl.identity(self.product))
    def test_bags_never_enter_bottle_library(self):
        self.assertEqual(bl.inventory({'products':[self.product]}, {},self.root),([],[]))
    def test_variant_identity_distinguishes_hardware(self):
        p=copy.deepcopy(self.product);p['identity']['hardware']['value']='different'
        self.assertNotEqual(bl.identity(p),bl.identity(self.product))
    def schedule(self,name='Dior',category=None):
        p=self.root/'source.xlsx';b=openpyxl.Workbook();s=b.active;s.title='Posting Schedule'
        s.append(['Title']);s.append(['Campaign']);s.append([]);s.append(rs.HEADERS+(['Product Type'] if category is not None else []));s.append([datetime(2026,10,5),'Monday','Morning',name,'Lifestyle',None,None,'NO','09:00',None,None,None,None,None]+([category] if category is not None else []));b.save(p)
        cfg={'source_tab':'Posting Schedule','source_file_id':'source','product_mappings':{},'folder_routes':{},'formats_approved':True};before=p.read_bytes();q=rs.read_schedule(p,cfg);self.assertEqual(before,p.read_bytes());return q,cfg
    def test_legacy_schedule_source_and_revision_stable(self):
        q,_=self.schedule();j=q['jobs'][0];self.assertNotIn('product_type',j);self.assertEqual(list(j['source']),rs.HEADERS);self.assertEqual(j['brief_revision'],rs.fingerprint(j['source']))
    def test_explicit_and_inferred_bag_are_local_and_source_bound(self):
        q,_=self.schedule('Lady Dior','handbag');j=q['jobs'][0];self.assertEqual(j['product_type'],'handbag');self.assertEqual(j['source']['Product Type'],'handbag')
        q,_=self.schedule('Dior shoulder bag');self.assertEqual(q['jobs'][0]['product_type'],'handbag')
    def test_unknown_explicit_category_held(self):
        q,_=self.schedule('Dior','shoes');self.assertEqual(q['jobs'][0]['product_type'],'unresolved');self.assertIn('product_type_unresolved',q['jobs'][0]['issues'])
    def test_mixed_selection_retains_ambiguous_child(self):
        q,cfg=self.schedule('A handbag and B');j=q['jobs'][0];cfg['product_selections']={j['id']:{'source_revision':j['brief_revision'],'products':[{'slug':'a','product':'A handbag','product_type':'handbag'},{'slug':'b','product':'B'}]}}
        expanded=rs.expand_multi_perfume_jobs(q,cfg);self.assertEqual(len(expanded['jobs']),2);self.assertEqual([x['product_type'] for x in expanded['jobs']],['handbag','unresolved']);self.assertIn('product_type_unresolved',expanded['jobs'][1]['issues']);self.assertEqual(expanded,rs.expand_multi_perfume_jobs(expanded,cfg))

if __name__=='__main__':unittest.main()

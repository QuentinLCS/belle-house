import copy
import hashlib
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
import collection_reuse as reuse
from desktop_delivery import readable_filename
from dashboard import Store

class ScheduledCollections(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.root=Path(self.temp.name)
        self.job={'brief_revision':'current'};self.plans=[]
        self.ev={'collection_reuse':{'source_revision':'current','kind':'five-elements','plans':{}},'assets':[]}
        for e in reuse.ELEMENTS:
            path=e+'.png';(self.root/path).write_bytes(e.encode());h=hashlib.sha256(e.encode()).hexdigest()
            self.plans.append({'id':e,'category':'element-'+e,'status':'released','exports':[{'profile':'square','path':path,'sha256':h}]})
            self.ev['collection_reuse']['plans'][e]={'id':e,'sha256':h}
            self.ev['assets'].append({'role':'collection-'+e,'path':path,'sha256':h,'export_profile':'square'})
    def tearDown(self):self.temp.cleanup()
    def validate(self):
        with patch('scent_categories.load',return_value=({}, {}, {'plans':self.plans})),patch('category_delivery.family_ready'):
            return reuse.validate(self.root,self.job,self.ev)
    def test_five_current_copies_do_not_modify_ledger(self):
        before=copy.deepcopy(self.plans);self.assertEqual(len(self.validate()),5);self.assertEqual(self.plans,before)
        for i,a in enumerate(self.ev['assets']):
            self.assertEqual(readable_filename(a,'.png'),f'{i+1:02d}-element-{reuse.ELEMENTS[i]} - Square - 1x1.png')
            self.assertTrue(Store.valid_format(a['role'],{'width':1440,'height':1440}))
            self.assertFalse(Store.valid_format(a['role'],{'width':1440,'height':1920}))
    def test_source_revision_and_changed_file_block(self):
        self.ev['collection_reuse']['source_revision']='stale'
        with self.assertRaises(ValueError):self.validate()
        self.ev['collection_reuse']['source_revision']='current';(self.root/'metal.png').write_bytes(b'changed')
        with self.assertRaises(ValueError):self.validate()
    def test_wrong_element_missing_duplicate_and_unreleased_block(self):
        for mutate in [lambda:self.plans[0].update(category='element-fire'),lambda:self.plans[0].update(status='draft'),lambda:self.ev['assets'].pop(),lambda:self.ev['assets'].append(dict(self.ev['assets'][0]))]:
            plans,ev=copy.deepcopy(self.plans),copy.deepcopy(self.ev);mutate()
            with self.assertRaises(ValueError):self.validate()
            self.plans,self.ev=plans,ev

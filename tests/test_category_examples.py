import copy
import json
import sys
import unittest
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
import category_delivery as cd

class CategoryExampleTests(unittest.TestCase):
 def setUp(self):
  self.root=Path(__file__).resolve().parents[1]
  self.example={'name':'EXAMPLE - Test - square.png','path':'outputs/category-tests/test.png','demo_only':True,'visual_review':'layout_test_inspected','sha256':'abc','profile':'square'}
  self.manifest={'authorization':'quentin-2026-09-28-share-layout-examples','exports':[self.example]}
 def test_explicit_demo_bytes_only(self):
  with patch.object(cd.categories,'sha',return_value='abc'),patch.object(cd.categories,'validate_layout'),patch('PIL.Image.open') as image:
   image.return_value.__enter__.return_value.size=(1440,1440)
   cd.checked_examples(self.root,self.manifest)
   for field,value in [('sha256','changed'),('path','outputs/category-roundups/real.png'),('demo_only',False),('name','real.png')]:
    bad=copy.deepcopy(self.manifest);bad['exports'][0][field]=value
    with self.assertRaises(ValueError):cd.checked_examples(self.root,bad)
 def test_no_implicit_sharing_and_no_duplicate_names(self):
  with self.assertRaises(ValueError):cd.checked_examples(self.root,{'exports':[self.example]})
  with self.assertRaises(ValueError):cd.checked_examples(self.root,{**self.manifest,'exports':[self.example,self.example]})
 def test_flat_real_filename_is_unique_and_identifiable(self):
  cfg={'categories':{'sweet':{'label':'Sweet'}}};p={'id':'weekly-001','posting_date':'2026-10-12','category':'sweet'}
  name=cd.roundup_filename(p,{'profile':'square'},cfg)
  self.assertEqual(name,'2026-10-12 - Sweet - weekly-001 - square.png');self.assertEqual(Path(name).name,name)
  self.assertNotEqual(name,cd.roundup_filename({**p,'id':'weekly-002'},{'profile':'square'},cfg))
if __name__=='__main__':unittest.main()

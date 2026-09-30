import sys,unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
from celebrity import assess
class CelebrityTests(unittest.TestCase):
 def record(self):
  return {'status':'verified','source_revision':'r1','revision':'c1','person':'Test person','exact_product':'Exact EDP','sources':[{'kind':'first_person_use','inspected':True,'exact_product_match':True,'evidence_excerpt':'I wear this fragrance.','published_on':'2025-01-01','url':'https://example.com/original'}],'portrait_rights':{'commercial_use_cleared':True,'evidence_url':'https://example.com/license'}}
 def test_exact_use_and_rights_are_separate(self):
  r=self.record();self.assertTrue(assess(r,{'brief_revision':'r1'})['production_eligible'])
  r['portrait_rights']['commercial_use_cleared']=False
  a=assess(r,{'brief_revision':'r1'});self.assertTrue(a['claim_verified']);self.assertFalse(a['production_eligible'])
 def test_ambassador_and_other_variant_are_not_personal_use(self):
  for field,value in [('kind','ambassador'),('exact_product_match',False),('inspected',False),('published_on',None)]:
   r=self.record();r['sources'][0][field]=value
   self.assertFalse(assess(r,{'brief_revision':'r1'})['production_eligible'])
 def test_stale_and_negative_never_generate(self):
  self.assertEqual(assess(self.record(),{'brief_revision':'r2'})['status'],'stale')
  self.assertFalse(assess({'status':'no_verified_match','source_revision':'r1'},{'brief_revision':'r1'})['production_eligible'])

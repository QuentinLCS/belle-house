"""Missing detail outputs retain exact bag facts and all four native sources."""
import copy,json,shutil,unittest
from test_missing_all_scent_cards import MissingAllCardsTests
from test_product_details import ProductDetails
import scent_card_variants as variants

class MissingHandbagCardsTests(MissingAllCardsTests):
 def setUp(self):
  super().setUp()
  fixture=ProductDetails();fixture.setUp();self.addCleanup(fixture.doCleanups)
  # This small synthetic fixture contains only evidence images/specs, no repo copy.
  for name in ['reference.png','product.json','details.json','compiled']:
   source=fixture.root/name;target=self.root/name
   if source.is_dir():shutil.copytree(source,target)
   else:shutil.copyfile(source,target)
  fixture.patch.stop()
  self.product=json.loads((self.root/'product.json').read_text())
  self.assessment={'path':'details.json','sha256':variants.sha(self.root/'details.json')}
  self.review={'product_type':'handbag','handbag_identity':self.product,'product_details_assessment':self.assessment}
  self.write('data/state/reviews/job.json',self.review)
  self.write('data/queue.json',{'jobs':[{'id':'job','brief_revision':'current','product_type':'handbag'}]})
  notes=json.loads((self.root/'compiled/product-details-compiled.json').read_text())
  for v in self.manifest['missing_variants']:
   v.pop('scent_key');v.update({k:notes[k] for k in ['card_kind','product_type','product_key','product_details_spec','product_details_spec_sha256']})
   v.update(notes_spec='compiled/product-details-compiled.json',notes_spec_sha256=variants.sha(self.root/'compiled/product-details-compiled.json'))
   v['failure_evidence']={**v,'error_type':'ValueError'}
  for c in self.chains.values():c['contract'].update(product_type='handbag',handbag_identity=copy.deepcopy(self.product))
  self.pin()
 def test_stale_assessment_source_revision_and_role_reject(self):
  self.review['product_details_assessment']['sha256']='0'*64;self.write('data/state/reviews/job.json',self.review)
  with self.assertRaises(ValueError):variants.missing_card_coverage(self.assets,self.root)
 def test_another_bag_or_perfume_source_rejects(self):
  for change in ['identity','category']:
   old=copy.deepcopy(self.chains['hero.json'])
   if change=='identity':self.chains['hero.json']['contract']['handbag_identity']['identity']['color']['value']='Another bag'
   else:self.chains['hero.json']['contract']['product_type']='perfume'
   with self.assertRaisesRegex(ValueError,'identity'):variants.missing_card_coverage(self.assets,self.root)
   self.chains['hero.json']=old
 def test_current_identity_change_rejects(self):
  self.review['handbag_identity']['identity']['model']['value']='Another model';self.write('data/state/reviews/job.json',self.review)
  with self.assertRaisesRegex(ValueError,'identity'):variants.missing_card_coverage(self.assets,self.root)
 def test_scent_labels_and_mixed_categories_reject(self):
  self.manifest['missing_variants'][0]['scent_key']='rose';self.pin()
  with self.assertRaisesRegex(ValueError,'scent'):variants.missing_card_coverage(self.assets,self.root)
 def test_reference_pixels_changed_reject(self):
  (self.root/'reference.png').write_bytes(b'changed')
  with self.assertRaises(ValueError):variants.missing_card_coverage(self.assets,self.root)
 def test_perfume_manifest_cannot_cover_authenticated_bag(self):
  self.write('data/state/reviews/job.json',{'scent_assessment':{'revision':'assessment'}})
  self.write('data/queue.json',{'jobs':[{'id':'job','brief_revision':'current'}]})
  for v in self.manifest['missing_variants']:
   for key in ['card_kind','product_type','product_key','product_details_spec','product_details_spec_sha256']:v.pop(key)
   v.update(scent_key='perfume',notes_spec='notes.json',notes_spec_sha256=variants.sha(self.root/'notes.json'))
   v['failure_evidence']={**v,'error_type':'ValueError'}
  self.pin()
  with self.assertRaisesRegex(ValueError,'cannot use perfume'):variants.missing_card_coverage(self.assets,self.root)
 def test_current_queue_category_conflict_rejects(self):
  self.write('data/queue.json',{'jobs':[{'id':'job','brief_revision':'current','product_type':'perfume'}]})
  with self.assertRaisesRegex(ValueError,'category'):variants.missing_card_coverage(self.assets,self.root)
if __name__=='__main__':unittest.main()

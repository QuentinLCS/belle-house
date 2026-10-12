"""Future five-item enrollment must not change existing production families."""
import copy
import json
import tempfile
import unittest
from pathlib import Path
import photo_set as ps
import reference_run
import desktop_delivery as desktop
import image_set_direction
import handbag_photo
import jewelry_photo
from product_types import list_cards_required
from tests import test_handbag_photo as bag_fixture
from tests import test_jewelry_support as jewelry_fixture
from tests.test_five_photo_sets import FIVE

FIELDS=ps.workflow_fields({'photo_workflow_revision':ps.ALL_ITEMS_WORKFLOW})

class AllItemsFiveTests(unittest.TestCase):
 def test_explicit_enrollment_only(self):
  for category in ('perfume','handbag','jewelry'):
   job={'date':'2026-10-12','product_type':category}
   self.assertEqual(ps.required_roles(job,evidence=FIELDS),ps.FIFTH_ASSET_ROLES)
  for category in ('handbag','jewelry'):
   old={'date':'2026-10-08','product_type':category,'photo_set_revision':ps.REVISION}
   self.assertEqual(ps.required_roles(old),ps.ASSET_ROLES)
   self.assertFalse(list_cards_required({**old,**FIELDS}))
 def test_current_week_cannot_be_enrolled(self):
  for category in ('perfume','handbag','jewelry'):
   with self.assertRaisesRegex(ValueError,'Current week is frozen'):
    ps.required_roles({'date':'2026-10-11','product_type':category},evidence=FIELDS)
 def test_integer_names_and_later_prefixes(self):
  for category in ('perfume','handbag','jewelry'):
   for n,role in enumerate(ps.FIFTH_ASSET_ROLES,1):
    name=desktop.readable_filename({'role':role,'export_profile':'square','product_type':category,**FIELDS},'.png')
    self.assertTrue(name.startswith(f'{n:02d}-'),name);self.assertNotIn('03b',name)
   self.assertTrue(desktop.readable_filename({'role':'video','export_profile':'story','product_type':category,**FIELDS},'.mp4').startswith('08-' if category=='perfume' else '07-'))
  self.assertTrue(desktop.readable_filename({'role':'notes','export_profile':'square',**FIELDS},'.png').startswith('06-'))
  with self.assertRaisesRegex(ValueError,'perfume-only'):
   desktop.readable_filename({'role':'notes','card_kind':'product_details','export_profile':'square','product_type':'jewelry',**FIELDS},'.png')
 def test_historical_names_preserved(self):
  for category in ('perfume','handbag','jewelry'):
   self.assertTrue(desktop.readable_filename({'role':'studio_alt','export_profile':'square','product_type':category},'.png').startswith('03b-'))
  self.assertTrue(desktop.readable_filename({'role':'studio_alt','export_profile':'square','delivery_naming_revision':'five-photos-r1'},'.png').startswith('04-studio-with-box'))
 def test_new_run_requires_five_but_active_old_run_is_unchanged(self):
  with tempfile.TemporaryDirectory() as tmp:
   root=Path(tmp);p=root/'data/state/active-reference-run.json';p.parent.mkdir(parents=True)
   old={'revision':'scene-contract-r4','posting_date':'2026-10-08'}
   p.write_text(json.dumps({'run_id':'old'}));ps.require_next_run_contract(old,root,'old')
   p.write_text(json.dumps({'run_id':'next',**FIELDS}))
   with self.assertRaises(ValueError):ps.require_next_run_contract(old,root,'next')
   new={**FIELDS,'revision':'scene-contract-r5','posting_date':'2026-10-12'}
   ps.require_next_run_contract(new,root,'next')
   with self.assertRaises(ValueError):ps.require_next_run_contract({**new,'posting_date':'2026-10-11'},root,'next')
   with self.assertRaises(ValueError):ps.require_next_run_contract(new,root,'old')
 def test_begin_enrolls_only_the_new_reference_run(self):
  import reference_run
  with tempfile.TemporaryDirectory() as tmp:
   root=Path(tmp);(root/'config').mkdir();(root/'config/workflow.json').write_text('{}')
   record=reference_run.begin(root)
   saved=json.loads((root/reference_run.ACTIVE).read_text())
   self.assertEqual(saved['run_id'],record['run_id'])
   self.assertEqual(ps.workflow_fields(saved),FIELDS)
 def test_authentic_bag_and_jewelry_fifth_contracts_and_prompts(self):
  for cls,compiler in [(bag_fixture.HandbagPhotoTests,handbag_photo),(jewelry_fixture.JewelryPhotoTests,jewelry_photo)]:
   fixture=cls();fixture.setUp();self.addCleanup(fixture.doCleanups)
   path,d=fixture.contract('extra')
   d.update(**FIELDS,revision='scene-contract-r5',role='studio_fifth',posting_date='2026-10-12',packaging_visible=False,set_variety=copy.deepcopy(FIVE),composition=copy.deepcopy(FIVE['studio_fifth']))
   if d['product_type']=='jewelry':d['jewelry_identity']['identity']['model']['value']='Verified bracelet model'
   path.write_text(json.dumps(d))
   image_set_direction.validate_scene_contract_r3(path,root=fixture.root,check_week=False)
   prompt=compiler.compile_prompt(d,'Authentic item',[{'index':1}])
   self.assertIn('photo 5 of 5',prompt);self.assertIn('All five photographs',prompt)
   del d['photo_workflow_revision'];path.write_text(json.dumps(d))
   with self.assertRaises(ValueError):image_set_direction.validate_scene_contract_r3(path,root=fixture.root,check_week=False)

if __name__=='__main__':unittest.main()

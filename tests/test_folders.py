import importlib.util
from pathlib import Path
from datetime import date
import unittest
spec=importlib.util.spec_from_file_location('folders',Path(__file__).resolve().parents[1]/'scripts/folder_names.py')
module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)
class FolderBoundaryTests(unittest.TestCase):
 def test_perfume_slot_date_and_no_day_fallback(self):
  job={'id':'2026-09-28-midday','date':'2026-09-28','slot':'midday'}
  self.assertEqual(module.perfume_folder_name(job,'Givenchy Gentleman Eau de Parfum'),'02 - Midday - Givenchy Gentleman Eau de Parfum - 28-09-2026')
  routes={job['date']:{'id':'day'}}
  self.assertIsNone(module.resolve_route(routes,job,{'folder_policy':{'per_perfume':True}}))
  routes[job['id']]={'id':'perfume','level':'perfume'}
  self.assertEqual(module.resolve_route(routes,job,{'folder_policy':{'per_perfume':True}})['id'],'perfume')
 def test_cross_month_belongs_to_monday(self):
  self.assertEqual(module.folder_names(date(2026,10,4)),['Facebook Posts','2026-09 - September 2026','28-09-2026 to 04-10-2026','07 - Sunday 04-10-2026'])
 def test_cross_year_belongs_to_monday(self):
  self.assertEqual(module.folder_names(date(2027,1,1)),['Facebook Posts','2026-12 - December 2026','28-12-2026 to 03-01-2027','05 - Friday 01-01-2027'])
 def test_next_monday_belongs_to_new_year(self):
  self.assertEqual(module.folder_names(date(2027,1,4))[:2],['Facebook Posts','2027-01 - January 2027'])
 def item(self,name='01 - Monday 28-09-2026',parent='week',id='day'):
  return {'id':id,'name':name,'parents':[parent],'mimeType':'application/vnd.google-apps.folder'}
 def test_exact_current_name_and_parent(self):
  item=self.item()
  self.assertEqual(module.match_day_folder(date(2026,9,28),'week',[item],'day'),item)
 def test_no_old_or_alternative_names(self):
  for name in ['Monday 28/9','Monday 28/09/2026','Monday 28/09','28/9','02 - Tuesday 28-09-2026']:
   with self.subTest(name=name),self.assertRaises(ValueError):
    module.match_day_folder(date(2026,9,28),'week',[self.item(name)])
 def test_same_day_name_in_another_year_does_not_match(self):
  with self.assertRaises(ValueError):module.match_day_folder(date(2026,9,28),'week',[self.item(parent='another-year')])
 def test_duplicate_or_renamed_saved_folder_does_not_create_new_route(self):
  for items in [[self.item(),self.item(id='duplicate')],[self.item('Monday 28/9'),self.item(id='replacement')]]:
   with self.assertRaises(ValueError):module.match_day_folder(date(2026,9,28),'week',items,'day')

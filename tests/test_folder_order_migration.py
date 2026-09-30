import importlib.util
from pathlib import Path
from datetime import date,timedelta
import sys
import unittest
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
from migrate_folder_order import mapped_path,ordered_name
ROOT=Path(__file__).resolve().parents[1]
spec=importlib.util.spec_from_file_location('ordered',ROOT/'scripts/folder_names.py');ordered=importlib.util.module_from_spec(spec);spec.loader.exec_module(ordered)

class OrderingTests(unittest.TestCase):
 def test_cross_month_and_year_weekdays_sort(self):
  for monday in [date(2026,9,28),date(2026,12,28)]:
   names=[ordered.folder_names(monday+timedelta(days=i))[-1] for i in range(7)]
   self.assertEqual(names,sorted(names))
 def test_slots_sort_chronologically(self):
  names=[ordered.perfume_folder_name({'date':'2026-09-28','slot':s},'Brand Perfume') for s in ['morning','midday','evening']]
  self.assertEqual(names,sorted(names))
 def test_prefix_not_added_twice(self):
  self.assertEqual(ordered_name('2026-09-28',{'name':'01 - Monday 28-09-2026'}),'01 - Monday 28-09-2026')
 def test_receipt_path_changes_once_and_libraries_remain(self):
  ops=[{'before':'/drive/week/Monday','final':'/drive/week/01 - Monday'},{'before':'/drive/week/Monday/Morning','final':'/drive/week/01 - Monday/01 - Morning'}]
  self.assertEqual(mapped_path('/drive/week/Monday/Morning/file.png',ops),'/drive/week/01 - Monday/01 - Morning/file.png')
  self.assertEqual(mapped_path('/drive/Celebrities/file.png',ops),'/drive/Celebrities/file.png')
  self.assertEqual(mapped_path('/drive/week/MondayElse/file.png',ops),'/drive/week/MondayElse/file.png')
if __name__=='__main__':unittest.main()

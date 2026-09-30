import sys
import unittest
from pathlib import Path
from datetime import date
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
from migrate_facebook_months import month_name
from migrate_folder_order import mapped_path
from folder_names import folder_names

class MonthNames(unittest.TestCase):
 def test_month_conversion_and_invalid_label(self):
  self.assertEqual(month_name('09 - September 2026'),'2026-09 - September 2026')
  self.assertIsNone(month_name('2026-09 - September 2026'))
  with self.assertRaises(ValueError):month_name('09 - October 2026')
 def test_year_boundary_sorts_chronologically(self):
  names=[folder_names(date(2027,1,4))[1],folder_names(date(2026,12,7))[1],folder_names(date(2026,9,7))[1]]
  self.assertEqual(sorted(names),[names[2],names[1],names[0]])
 def test_nested_receipt_path_changes_only_matching_prefix(self):
  op=[{'before':'/drive/2026/09 - September 2026','final':'/drive/Facebook Posts/2026-09 - September 2026'}]
  self.assertEqual(mapped_path('/drive/2026/09 - September 2026/week/file.png',op),'/drive/Facebook Posts/2026-09 - September 2026/week/file.png')
  self.assertEqual(mapped_path('/drive/Celebrities/file.png',op),'/drive/Celebrities/file.png')

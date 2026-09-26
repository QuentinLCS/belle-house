import importlib.util
from pathlib import Path
from datetime import date
import unittest
spec=importlib.util.spec_from_file_location('folders',Path(__file__).resolve().parents[1]/'scripts/folder_names.py')
module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)
class FolderBoundaryTests(unittest.TestCase):
 def test_cross_month_belongs_to_monday(self):
  self.assertEqual(module.folder_names(date(2026,10,4)),['2026','09 - September 2026','28-09-2026 to 04-10-2026','Sunday 04-10-2026'])
 def test_cross_year_belongs_to_monday(self):
  self.assertEqual(module.folder_names(date(2027,1,1)),['2026','12 - December 2026','28-12-2026 to 03-01-2027','Friday 01-01-2027'])
 def test_next_monday_belongs_to_new_year(self):
  self.assertEqual(module.folder_names(date(2027,1,4))[:2],['2027','01 - January 2027'])

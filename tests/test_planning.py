import sys
from pathlib import Path
import unittest
from datetime import date
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
from planning import target_week, batch_key

class PlanningTests(unittest.TestCase):
    def test_friday_saturday_sunday_skip_imminent_monday(self):
        for day in (25, 26, 27):
            self.assertEqual(target_week(date(2026, 9, day)), date(2026, 10, 5))
    def test_monday_exactly_seven_days(self):
        self.assertEqual(target_week(date(2026, 9, 28)), date(2026, 10, 5))
    def test_year_crossing_and_minimum_for_every_weekday(self):
        for day in range(24, 32):
            today = date(2026, 12, day)
            target = target_week(today)
            self.assertEqual(target.weekday(), 0)
            self.assertGreaterEqual((target-today).days, 7)
            self.assertLess((target-today).days, 14)
    def test_batch_identity_is_stable(self):
        self.assertEqual(batch_key('file',date(2026,10,5)), 'file:2026-10-05')
        with self.assertRaises(ValueError):
            batch_key('file',date(2026,10,6))

class ExceptionTests(unittest.TestCase):
    def exception(self):
        return {'id':'onboarding','week_start':'2026-09-28','approved_on':'2026-09-27',
                'expires_on':'2026-10-04','status':'approved','scope':'planning_buffer_only',
                'authorization':'Explicit user instruction in project chat'}
    def test_explicit_exception_expires_without_becoming_default(self):
        from planning import selected_week
        e=self.exception()
        self.assertEqual(selected_week(date(2026,9,27),[e]),(date(2026,9,28),'onboarding'))
        self.assertEqual(selected_week(date(2026,10,4),[e]),(date(2026,9,28),'onboarding'))
        self.assertEqual(selected_week(date(2026,10,5),[e]),(date(2026,10,12),None))
        self.assertEqual(selected_week(date(2026,9,26),[e]),(date(2026,10,5),None))
    def test_no_implicit_exception_or_other_gate_override(self):
        from planning import selected_week
        e=self.exception();e['status']='proposed'
        self.assertEqual(selected_week(date(2026,9,27),[e]),(date(2026,10,5),None))
        e['status']='approved';e['authorization']=''
        with self.assertRaises(ValueError): selected_week(date(2026,9,27),[e])
        e=self.exception();e['expires_on']='2026-12-31'
        with self.assertRaises(ValueError): selected_week(date(2026,9,27),[e])

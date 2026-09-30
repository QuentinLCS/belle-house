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

class DailyVideoTests(unittest.TestCase):
    def candidate(self, ident, day='2026-10-05', **values):
        return dict(id=ident,date=day,source_revision='r1',source_ready=True,motion_useful=True,
                    estimate_usd=.756,format='short',**values)
    def test_one_per_day_boost_wins_and_no_quota(self):
        from planning import select_daily_videos
        rows=[self.candidate('am'),self.candidate('pm',boosted=True),self.candidate('next','2026-10-06')]
        result=select_daily_videos(rows,1)
        self.assertEqual([x['id'] for x in result if x['format']=='short'],['pm'])
    def test_feature_uses_daily_slot_and_saved_selection_stays(self):
        from planning import select_daily_videos
        a=self.candidate('am'); a['format']='feature';a['estimate_usd']=2.268
        b=self.candidate('pm',boosted=True)
        result=select_daily_videos([a,b],20,saved=[a])
        self.assertEqual([x['format'] for x in result],['feature','still'])
        b['format']='feature'
        with self.assertRaises(ValueError):select_daily_videos([a,b],20,saved=[a,b])
    def test_stale_selection_and_unknown_cost_are_not_silently_replaced(self):
        from planning import select_daily_videos
        a=self.candidate('am');old=dict(a);old['source_revision']='old'
        with self.assertRaises(ValueError):select_daily_videos([a],20,saved=[old])
        a['estimate_usd']=float('nan')
        with self.assertRaises(ValueError):select_daily_videos([a],20)
    def test_source_not_ready_stays_still(self):
        from planning import select_daily_videos
        a=self.candidate('am');a['source_ready']=False
        self.assertEqual(select_daily_videos([a],20)[0]['format'],'still')

    def test_saved_unboosted_pilot_exposes_boost_replanning(self):
        from planning import select_daily_videos
        a=self.candidate('am');b=self.candidate('pm',boosted=True)
        result=select_daily_videos([a,b],20,saved=[a])
        self.assertEqual(result[1]['allocation']['status'],'replan_required')
        self.assertEqual(result[1]['allocation']['selected_job'],'am')
    def test_daily_exception_is_exact_not_a_global_bypass(self):
        from planning import daily_video_exception
        e={'id':'request','date':'2026-09-28','jobs':['am','pm'],'source_revisions':{'am':'a','pm':'b'},'authorization':'User asks additional feature','status':'approved'}
        p={'daily_exceptions':[e]}; selected=[('am','a','short'),('pm','b','feature')]
        self.assertEqual(daily_video_exception(p,e['date'],selected),'request')
        self.assertIsNone(daily_video_exception(p,'2026-09-29',selected))
        self.assertIsNone(daily_video_exception(p,e['date'],selected+[('noon','c','short')]))
        self.assertIsNone(daily_video_exception(p,e['date'],[('am','changed','short'),selected[1]]))

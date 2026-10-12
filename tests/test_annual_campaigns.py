import sys
import unittest
from datetime import date, datetime, timedelta
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
from annual_campaigns import annual_windows, campaign_for_date
from planning import new_plan_campaign, build_new_day_plan

class AnnualCampaignTests(unittest.TestCase):
    def test_six_inclusive_windows(self):
        for year in (2026, 2027):
            rows = annual_windows(year)
            self.assertEqual(len(rows), 6)
            for row in rows:
                start, end = date.fromisoformat(row['start']), date.fromisoformat(row['end'])
                self.assertEqual(row['inclusive_days'], 11 if row['id'] == 'halloween' else 14)
                for day in (start, end):
                    self.assertEqual(campaign_for_date(day)['active_event']['id'], row['id'])
                for day in (start-timedelta(days=1), end+timedelta(days=1)):
                    event = campaign_for_date(day)['active_event']
                    self.assertNotEqual(event['id'] if event else None, row['id'])
    def test_tet_and_unresolved_year(self):
        self.assertEqual(annual_windows(2026)[0]['start'], '2026-02-04')
        self.assertEqual(annual_windows(2027)[0]['start'], '2027-01-24')
        result = campaign_for_date(date(2028, 10, 20))
        self.assertEqual(result['active_event']['id'], 'vietnamese-womens-day')
        self.assertEqual(result['unresolved_events'][0]['id'], 'tet')
        self.assertNotIn('start', result['unresolved_events'][0])
    def test_leap_year_iwd(self):
        self.assertEqual(annual_windows(2027)[1]['start'], '2027-02-23')
        self.assertEqual(annual_windows(2028)[1]['start'], '2028-02-24')
    def test_overlap_fails(self):
        rows = annual_windows(2026)
        rows[4]['start'] = '2026-10-20'
        with patch('annual_campaigns.annual_windows', return_value=rows):
            with self.assertRaises(ValueError): campaign_for_date(date(2026, 10, 20))
    def test_categories_and_preservation(self):
        args = dict(posting_date=date(2026,10,21), as_of=date(2026,10,4))
        results = [new_plan_campaign(**args, product_type=t) for t in ('perfume','handbag')]
        self.assertEqual(results[0]['annual_campaign'], results[1]['annual_campaign'])
        self.assertEqual(results[0]['annual_campaign']['active_event']['id'], 'halloween')
        self.assertEqual(new_plan_campaign(**args, product_type=None, already_planned=True),
                         {'status':'preserved_existing','changes':{}})
        self.assertEqual(args, dict(posting_date=date(2026,10,21), as_of=date(2026,10,4)))
        with self.assertRaises(ValueError): new_plan_campaign(**args, product_type='unknown')
        with self.assertRaises(TypeError): new_plan_campaign(**args, product_type='perfume', already_planned='false')
    def test_real_builder_preserves_saved_bytes_and_inputs(self):
        import json
        from production_scope import effective_production
        jobs = {'new': {'product_type': 'handbag'}, 'old': {'product': 'Legacy'}}
        before = json.dumps(jobs)
        scope = effective_production({'jobs': [{'id': 'new', 'date': '2026-10-21', 'slot': 'morning',
                                                'product_type': 'handbag'}]}, {})
        plan = build_new_day_plan(date(2026,10,21), jobs, as_of=date(2026,10,4), scope=scope, existing_job_ids=('old',))
        self.assertEqual(plan['jobs']['new']['annual_campaign']['active_event']['id'], 'halloween')
        self.assertEqual(plan['jobs']['old'], jobs['old'])
        self.assertEqual(json.dumps(jobs), before)
        historical = {'jobs': jobs, 'date': '2026-10-21', 'fingerprint': 'unchanged'}
        saved_bytes = json.dumps(historical)
        copy = build_new_day_plan(date(2026,10,21), {}, as_of=date(2026,10,4), scope=None, existing_plan=historical)
        self.assertEqual(json.dumps(copy), saved_bytes)
        copy['jobs']['old']['product'] = 'changed copy'
        self.assertEqual(json.dumps(historical), saved_bytes)

    def test_past_and_timestamp(self):
        self.assertEqual(new_plan_campaign(date(2026,10,3), as_of=date(2026,10,4),product_type='perfume')['changes'], {})
        with self.assertRaises(TypeError): campaign_for_date(datetime(2026,10,21))
        with self.assertRaises(TypeError): new_plan_campaign(datetime(2026,10,21), as_of=date(2026,10,4),product_type='perfume')

if __name__ == '__main__': unittest.main()

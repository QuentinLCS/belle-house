"""Explicit production-mode exclusions preserve source evidence and strict imports."""
import json
import hashlib
import sys
import tempfile
import unittest
from datetime import datetime
from pathlib import Path
import openpyxl

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
from read_schedule import HEADERS, read_schedule

class ScopedFootageTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.path = Path(self.tmp.name) / 'source.xlsx'
        self.cfg = dict(source_tab='Posting Schedule', source_file_id='source',
                        product_mappings={}, folder_routes={}, formats_approved=True)
        self.scope = {'2026-10-13'}

    def row(self, task='Use original product footage.', slot='Morning', **values):
        return dict(date=values.pop('date', '2026-10-13'), slot=slot, task=task, **values)

    def workbook(self, rows, *, assignment=False, category=False, marker=False):
        book = openpyxl.Workbook(); sheet = book.active; sheet.title = 'Posting Schedule'
        for value in [['Title'], ['Campaign'], []]: sheet.append(value)
        headers = HEADERS[:11] + ['Notes']
        if assignment: headers.insert(3, 'Graphic Task ')
        if category: headers.append('Category')
        if marker: headers.append('Production Mode')
        sheet.append(headers)
        for r in rows:
            day = datetime.fromisoformat(r['date'])
            vals = [day, day.strftime('%A'), r['slot'], 'Dior perfume', r.get('content_type', 'Reel'),
                    r.get('marketer'), r['task'], 'NO', '9:00 AM', 'Awareness', 'Planned', r.get('notes')]
            if assignment: vals.insert(3, r.get('assignment', 'Quentin '))
            if category: vals.append(r.get('category', 'perfume'))
            if marker: vals.append(r.get('mode'))
            if r.get('unheaded'): vals.append('unheaded instruction')
            sheet.append(vals)
        book.save(self.path); book.close()

    def read(self, **kwargs):
        return read_schedule(self.path, self.cfg, posting_dates=self.scope,
                             excluded_production_modes={'real_original_footage'}, **kwargs)

    def test_actual_three_source_directives_nonmutating_and_evidence_preserved(self):
        source = json.loads((ROOT / 'tests/fixtures/real-footage-nextweek-20261009.json').read_text())
        self.scope = {x['date'] for x in source}
        self.workbook([self.row(x['designer_task'], x['slot'], date=x['date']) for x in source], assignment=True)
        before = self.path.read_bytes(); q = self.read(excluded_graphic_tasks={'Simon'})
        self.assertEqual(q['jobs'], []); self.assertEqual(len(q['skipped_production_modes']), 3)
        self.assertEqual(self.path.read_bytes(), before)
        for skipped, original in zip(q['skipped_production_modes'], source):
            self.assertFalse(skipped['mapped_job']); self.assertEqual(skipped['raw_row'][7], original['designer_task'])
            self.assertEqual(skipped['markers'][0]['field'], 'Graphic Designer Task')
            self.assertEqual(skipped['markers'][0]['directive'], 'Use original product footage')
            self.assertIn('generations_only', skipped['reason'])
        self.assertEqual(q, self.read(excluded_graphic_tasks={'Simon'}))

    def test_nonreel_footage_excluded_and_photorealistic_generation_retained(self):
        self.workbook([self.row('Designer: Use real product footage.', content_type='Product photograph'),
                       self.row('Generate a photorealistic product with authentic references and real contact.', 'Evening')])
        q = self.read(); self.assertEqual([j['slot'] for j in q['jobs']], ['evening'])
        self.assertEqual(len(q['skipped_production_modes']), 1)

    def test_explicit_content_type_and_standalone_production_markers(self):
        self.workbook([self.row('Product film', content_type='Reel / original footage')])
        q = self.read(); self.assertEqual(q['jobs'], [])
        self.assertEqual(q['skipped_production_modes'][0]['markers'][0]['field'], 'Content Type')
        self.workbook([self.row('REAL FOOTAGE')]); self.assertEqual(self.read()['jobs'], [])

    def test_skipped_parent_selection_cannot_create_generation_children(self):
        self.workbook([self.row()])
        baseline = read_schedule(self.path, self.cfg)['jobs'][0]
        self.cfg['product_selections'] = {baseline['id']: {'source_revision': baseline['brief_revision'],
            'products': [{'slug': 'one', 'product': 'Dior one'}, {'slug': 'two', 'product': 'Dior two'}]}}
        q = self.read(); self.assertEqual(q['jobs'], []); self.assertEqual(q['groups'], [])

    def test_negation_conditional_ambiguity_and_conflict_stay_for_review(self):
        samples = ['Do not use real footage.', "Don't use original footage.", 'Use original footage as a reference.',
                   'Use real footage if available.', 'Use real footage or AI.', 'Real footage?', 'Product film',
                   'AI instead of real footage.', 'Use real footage. Do not use original footage.',
                   'Use AI footage. Use original footage.', 'Use original footage. If unavailable, generate an AI video.',
                   'Use original product footage. Otherwise use AI.', 'Optional. Use original footage.',
                   'Use original product video.', 'Use real product clips.', 'Shoot the real product.']
        for sample in samples:
            with self.subTest(sample=sample):
                self.workbook([self.row(sample)]); q = self.read()
                self.assertEqual(len(q['jobs']), 1); self.assertEqual(q['skipped_production_modes'], [])
        self.workbook([self.row(mode='generation')], marker=True)
        self.assertEqual(len(self.read()['jobs']), 1)

    def test_cross_field_generation_conflict_does_not_drop_photo_deliverables(self):
        for fields in [dict(notes='Use original footage.'), dict(marketer='Use real footage.'),
                       dict(mode='original footage')]:
            with self.subTest(fields=fields):
                self.workbook([self.row('Generate an AI product photo set.', **fields)], marker='mode' in fields)
                q = self.read(); self.assertEqual(len(q['jobs']), 1)
                self.assertEqual(q['skipped_production_modes'], [])
                self.assertIn('production_mode_requires_explicit_review', q['jobs'][0]['issues'])
        for phrase in ['Please generate 3 AI product images.', 'Also create an AI photo carousel.', 'Or AI.',
                       'AI-generated stills are fine too.', 'Or a rendered photo set.',
                       'Gen\u00aderate AI photos.', 'i\u2060f unavailable, make photos.',
                       'Generating 3 AI product stills too.', 'A.I. photos are fine.', 'Or Midjourney/Seedance/CGI']:
            for field in ('notes', 'marketer'):
                with self.subTest(phrase=phrase, field=field):
                    self.workbook([self.row(**{field: phrase})]); q = self.read()
                    self.assertEqual(len(q['jobs']), 1); self.assertEqual(q['skipped_production_modes'], [])
                    self.assertIn('production_mode_requires_explicit_review', q['jobs'][0]['issues'])
        for phrase in ['Create a video cutdown.', 'Make stills from the video.', 'Without AI watermark.',
                       'Also create a photo carousel.', 'Generate product photos.', 'Make stills and visuals.']:
            with self.subTest(footage_compatible=phrase):
                self.workbook([self.row(notes=phrase)])
                self.assertEqual(self.read()['jobs'], [])

    def test_strict_and_scoped_without_policy_unchanged(self):
        self.workbook([self.row(slot='Extra Reel')])
        strict = read_schedule(self.path, self.cfg)
        scoped = read_schedule(self.path, self.cfg, posting_dates=self.scope)
        self.assertEqual(strict['jobs'], scoped['jobs']); self.assertNotIn('skipped_production_modes', strict)
        self.assertEqual(strict['jobs'][0]['production_status'], 'held_schedule_mapping')
        for policy in [set(), {'other'}, ['real_original_footage'], 'real_original_footage', {'real_original_footage', 'other'}]:
            with self.subTest(policy=policy), self.assertRaises(ValueError):
                read_schedule(self.path, self.cfg, posting_dates=self.scope, excluded_production_modes=policy)
        with self.assertRaises(ValueError):
            read_schedule(self.path, self.cfg, excluded_production_modes={'real_original_footage'})

    def test_structural_and_assignment_errors_not_hidden(self):
        for row, opts, error in [
            (self.row(assignment='Bob'), {'assignment': True}, 'assignment'),
            (self.row(slot='Afternoon'), {}, 'unexpected slot'),
            (self.row(unheaded=True), {}, 'unheaded'),
            (self.row(category='Shoes'), {'category': True}, 'category')]:
            with self.subTest(error=error):
                self.workbook([row], **opts)
                with self.assertRaisesRegex(ValueError, error): self.read()
        self.workbook([self.row(), self.row('Generate a photograph.')])
        with self.assertRaisesRegex(ValueError, 'Duplicate'): self.read()

    def test_dedicated_marker_after_assignment_and_category_is_raw_evidence(self):
        self.workbook([self.row('Make a product video.', mode=' Original product footage ')],
                      assignment=True, category=True, marker=True)
        q = self.read(); skipped = q['skipped_production_modes'][0]
        self.assertEqual(skipped['raw_row'][-1], ' Original product footage ')
        self.assertEqual(skipped['markers'][0]['field'], 'Production Mode')
        with self.assertRaisesRegex(ValueError, 'columns changed'): read_schedule(self.path, self.cfg)
        self.workbook([self.row('Generate a product photograph.')]); baseline = self.read()['jobs'][0]
        self.workbook([self.row('Generate a product photograph.', mode=None)], marker=True)
        self.assertEqual(self.read()['jobs'][0], baseline)
        self.workbook([self.row('Generate a product photograph.', mode='original footage or AI')], marker=True)
        q = self.read(); self.assertEqual(len(q['jobs']), 1)
        self.assertIn('production_mode_requires_explicit_review', q['jobs'][0]['issues'])

    def test_simon_precedence_and_raw_assignment_preserved(self):
        self.workbook([self.row(assignment=' Simon '), self.row('Generate a photo.', 'Evening')], assignment=True)
        q = self.read(excluded_graphic_tasks={'Simon'})
        self.assertEqual(q['skipped_production_modes'], [])
        self.assertEqual(q['skipped_assignments'][0]['raw_assignment'], ' Simon ')
        self.assertEqual(len(q['jobs']), 1)

    def test_footage_outside_date_scope_is_not_a_mode_skip(self):
        self.workbook([self.row(date='2026-10-14'), self.row('Generate a photo.')])
        q = self.read(); self.assertEqual(len(q['out_of_scope']), 1)
        self.assertEqual(q['skipped_production_modes'], []); self.assertEqual(len(q['jobs']), 1)

    def test_assignment_reconciliation_uses_same_scope_without_changing_ordinary_source(self):
        from assignment_delivery_source import snapshot
        self.workbook([self.row(), self.row('Generate a photograph.', 'Evening')], assignment=True)
        baseline = read_schedule(self.path, self.cfg, posting_dates=self.scope,
                                 excluded_graphic_tasks={'Simon'})
        q = snapshot(self.path, self.cfg, baseline['jobs'])
        ordinary = baseline['jobs'][1]
        self.assertEqual(q['held_dates'], {})
        self.assertEqual(q['expected'], {ordinary['id']: ordinary})
        self.assertEqual(q['source_sha256'], hashlib.sha256(self.path.read_bytes()).hexdigest())
        self.assertEqual(q['dates']['2026-10-13']['source_sha256'], baseline['source_sha256'])
        self.assertEqual(len(q['dates']['2026-10-13']['skipped_production_modes']), 1)

if __name__ == '__main__':
    unittest.main()

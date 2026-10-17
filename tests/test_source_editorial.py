"""AGENTS r126 source-bound editorial graphic: scope, dispatch, render, delivery and recovery.

Every test runs in a throwaway root. Live Drive reads are replaced only at the
workbook snapshot, mount paths and Drive-ID boundary; every gate under test is real.
"""
import copy
import hashlib
import json
import shutil
import sqlite3
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / 'scripts'))
from PIL import Image, ImageDraw

import assignment_delivery_source
import desktop_delivery as desktop
import drive_delivery as dd
import first_try_delivery as first
import first_try_generation
import production_scope as scope
import source_editorial as se
from folder_names import resolve_route
from obsolete_schedule_archive import current_route_ids

JOB, ORD, H120, H126 = '2026-10-21-midday', '2026-10-21-morning', '2026-10-26-morning', '2026-10-27-evening'
FID, TAB, SRC = 'workbook-file-id', 'Posting Schedule Sep+Oct 26', '5' * 64
TOPIC = 'Bvlgari — B.zero1 and Serpenti'
TASK = 'Key close-up against a subtle moonlit shadow. Keep the existing graphic/carousel format.'
LEAF = '02 - Midday - Bvlgari — B.zero1 and Serpenti - 21-10-2026'
FACT = 'Inspired by the Colosseum, the B.zero1 ring has a spiral design.'


def job(job_id, row, date, slot, product, brief, **extra):
    return {'id': job_id, 'source_row': row, 'date': date, 'slot': slot, 'product': product, 'brief_revision': brief,
            'source': {'Product / Topic': product, 'Graphic Designer Task': TASK if row == 104 else 'Task'},
            'source_file_id': FID, 'source_tab': TAB, 'source_sha256': SRC,
            'source_assignment': {'source_row': row, 'raw_assignment': 'Quentin'}, **extra}


class Store:
    """Throwaway root only."""
    def __init__(self, root):
        self.root = root
        self.db = root / 'test.sqlite3'
    def connect(self):
        c = sqlite3.connect(self.db)
        c.row_factory = sqlite3.Row
        return c
    def inputs(self):
        from read_schedule import expand_multi_perfume_jobs
        cfg = json.loads((self.root / 'config/workflow.json').read_text())
        return expand_multi_perfume_jobs(json.loads((self.root / 'data/queue.json').read_text()), cfg), cfg
    def evidence(self, job_id):
        return {}


def png(path, size, color, ink=None, root=None):
    path.parent.mkdir(parents=True, exist_ok=True)
    im = Image.new('RGBA' if ink else 'RGB', size, color)
    if ink:
        ImageDraw.Draw(im).rectangle([20, 20, size[0] - 20, size[1] - 20], fill=ink)
    im.save(path)
    return {'path': str(path.relative_to(root)) if root else str(path), 'sha256': se.sha_file(path)}


class Env(unittest.TestCase):
    ASSETS = ('docs/first-try-delivery-authorization.json', 'assets/brand/belle-house-logo-black-transparent.png',
              'assets/brand/belle-house-logo-white-transparent.png', se.SERIF)

    def setUp(self):
        missing = [name for name in self.ASSETS if not (REPO / name).is_file()]
        if missing:  # assets/ is gitignored, so a clean checkout (CI) has no brand logos or fonts
            self.skipTest('needs the gitignored ' + ', '.join(missing))
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = root = Path(tmp.name).resolve()
        # editorial logic is tested on a minimal inventory; R83Tests runs the real r83 inventory validation
        self.r83 = patch('drive_reference_review.validate_active_run_inventory', return_value=None)
        self.r83_calls = self.r83.start()
        self.addCleanup(self.r83.stop)
        self.store = Store(root)
        with self.store.connect() as c:
            dd.init(c)
            desktop.init(c)
        rel = lambda p: str(p.relative_to(root))
        # Authority, logos and fonts are exact copies of the repository bytes.
        for name in self.ASSETS:
            (root / name).parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(REPO / name, root / name)
        logos = root / 'assets/brand-logos/bvlgari'
        variants = {}
        for variant, ink in (('black', (0, 0, 0, 255)), ('white', (255, 255, 255, 255))):
            p = logos / f'{variant}.png'
            png(p, (600, 150), (0, 0, 0, 0), ink)
            variants[variant] = {'path': rel(p), 'sha256': se.sha_file(p), 'size': [600, 150]}
        original = logos / 'original.png'
        png(original, (600, 150), (0, 0, 0, 0), (0, 0, 0, 255))
        (root / 'data/state').mkdir(parents=True, exist_ok=True)
        (root / 'data/state/brand-logos.json').write_text(json.dumps({'brands': [{
            'id': 'bvlgari', 'brand': 'Bvlgari', 'aliases': ['BVLGARI'], 'path': rel(original),
            'source_sha256': se.sha_file(original), 'source_url': 'https://www.bulgari.com/', 'variants': variants,
            'qa': {'status': 'passed', 'variants': variants}}]}))
        receipt = root / 'outputs/rolling/receipt.json'
        receipt.parent.mkdir(parents=True)
        receipt.write_text(json.dumps({'source_binding': {'id': JOB, 'source_row': 104, 'brief_revision': 'b' * 64,
                                                          'source_file_id': FID, 'source_tab': TAB, 'source_sha256': SRC}}))
        fact = root / 'outputs/facts/bzero1.html'
        fact.parent.mkdir(parents=True)
        fact.write_text('<p>' + FACT + '</p>')
        self.binding = {
            'kind': se.KIND, 'revision': se.REVISION, 'status': 'approved', 'source_row': 104, 'brief_revision': 'b' * 64,
            'source_file_id': FID, 'source_tab': TAB, 'source_sha256': SRC, 'assignment': 'Quentin',
            'instruction_receipt': {'path': rel(receipt), 'sha256': se.sha_file(receipt)},
            'supersedes_hold_reason': se.HOLD_REASON, 'format_decision': copy.deepcopy(se.FORMAT),
            'depicts': {'kind': 'symbolic', 'items': []},
            'lines': [{'role': 'collection', 'text': 'B.zero1', 'basis': {'kind': 'sheet_quote', 'column': 'Product / Topic'}},
                      {'role': 'collection', 'text': 'Serpenti', 'basis': {'kind': 'sheet_quote', 'column': 'Product / Topic'}},
                      {'role': 'styling', 'text': 'Inspired by the Colosseum',
                       'basis': {'kind': 'pinned_fact', 'url': 'https://www.bulgari.com/b-zero1', 'path': rel(fact),
                                 'sha256': se.sha_file(fact), 'excerpt': FACT}}],
            'brands': ['Bvlgari'], 'slug': 'buying-guide-key'}
        self.jobs = [job(JOB, 104, '2026-10-21', 'midday', TOPIC, 'b' * 64, product_type='jewelry',
                         production_hold={'reason': se.HOLD_REASON, 'automatic_generation': False, 'automatic_delivery': False}),
                     job(ORD, 103, '2026-10-21', 'morning', 'Dior Sauvage', 'c' * 64),
                     job(H120, 120, '2026-10-26', 'morning', 'Scent guided post', 'd' * 64),
                     job(H126, 126, '2026-10-27', 'evening', 'Pick your Halloween personality.', 'e' * 64)]
        self.holds = {H120: {'source_row': 120, 'brief_revision': 'd' * 64, 'source_sha256': SRC, 'reason': 'eight sections'},
                      H126: {'source_row': 126, 'brief_revision': 'e' * 64, 'source_sha256': SRC, 'reason': 'five slides'}}
        # Drive mount and the five-level destination chain.
        self.account = root / 'GoogleDrive-test'
        self.drive = self.account / 'Graphic Designs'
        from folder_names import folder_names
        from datetime import date
        names = folder_names(date(2026, 10, 21)) + [LEAF]
        self.ids = {str(self.drive): dd.ROOT_ID}
        here, chain = self.drive, []
        for i, name in enumerate(names):
            here = here / name
            here.mkdir(parents=True)
            fid = ['fb-id', 'month-id', 'week-id', 'day-id', 'leaf-id'][i]
            self.ids[str(here)] = fid
            chain.append({'name': name, 'id': fid})
        self.leaf, self.chain = here, chain
        self.cfg = {'source_file_id': FID, 'source_tab': TAB, 'automatic_upload_enabled': True,
                    'production_scope': {'exceptions': {}, 'primaries': {}, 'editorials': {JOB: self.binding},
                                         'source_holds': copy.deepcopy(self.holds)},
                    'desktop_delivery': {'enabled': True, 'readable_filenames': True, 'delivery_root': str(self.drive),
                                         'account_root': str(self.account), 'verified_chains': {JOB: chain}}}
        self.write_config()
        (root / 'data/queue.json').write_text(json.dumps({'jobs': self.jobs}))
        self.bsha = se.digest(self.binding)
        self.route = {'level': 'source_editorial', 'job': JOB, 'binding_sha256': self.bsha, 'folder_name': LEAF,
                      'id': 'leaf-id', 'parent_id': 'day-id'}
        (root / 'data/state/folder-routes.json').write_text(json.dumps({'routes': {JOB: self.route}}))
        # Live workbook rows (the date-cohort snapshot boundary).
        self.live = {j['id']: {k: copy.deepcopy(j[k]) for k in ('id', 'source_row', 'date', 'slot', 'product',
                                                               'brief_revision', 'source')} for j in self.jobs}
        self.assign = {j['id']: 'Quentin' for j in self.jobs}
        self.live_sha = SRC
        self._patch(assignment_delivery_source, 'snapshot', self.snapshot)
        self._patch(desktop, 'config_paths', lambda cfg: (self.drive, root / 'source.xlsx'))
        self._patch(desktop, 'drive_id', self.drive_id)
        real_destination = desktop.destination  # its id_reader default is bound at definition time
        self._patch(desktop, 'destination', lambda job, cfg, id_reader=None: real_destination(job, cfg, id_reader or self.drive_id))
        self._patch(first, '_check_eligibility', lambda *a, **k: None)
        self.build()

    def _patch(self, target, name, new):
        p = patch.object(target, name, new)
        p.start()
        self.addCleanup(p.stop)

    def write_config(self):
        (self.root / 'config').mkdir(exist_ok=True)
        (self.root / 'config/workflow.json').write_text(json.dumps(self.cfg))

    def snapshot(self, source, cfg, jobs):
        expected = {j['id']: copy.deepcopy(self.live[j['id']]) for j in jobs if j['id'] in self.live}
        dates = {j['date']: {'delivery_header_projection': {'assignment_values': [
            {'source_row': r['source_row'], 'raw_assignment': self.assign[r['id']]}
            for r in self.live.values() if r['date'] == j['date']]}} for j in jobs}
        return {'expected': expected, 'dates': dates, 'held_dates': {}, 'source_sha256': self.live_sha}

    def drive_id(self, path):
        try:
            return self.ids[str(Path(path))]
        except KeyError:
            raise OSError('no id: ' + str(path))

    def build(self):
        root = self.root
        self.creative = png(root / 'outputs/creative/original.png', (800, 800), (40, 40, 60), root=root)
        (root / 'outputs/ref').mkdir(parents=True)
        (root / 'outputs/ref/inventory.json').write_text(json.dumps({'visual_reviews': [
            {'file_id': 'drive-1', 'sha256': self.creative['sha256']}]}))
        (root / 'outputs/ref/selection.json').write_text(json.dumps({'revision': 'inspiration-selection-r1',
            'selected': {'file_id': 'drive-1', 'original_sha256': self.creative['sha256']}}))
        self.inventory = {'path': 'outputs/ref/inventory.json', 'sha256': se.sha_file(root / 'outputs/ref/inventory.json')}
        self.selection = {'path': 'outputs/ref/selection.json', 'sha256': se.sha_file(root / 'outputs/ref/selection.json')}
        guide = root / 'outputs/editorial/guide.png'
        self.guide = {'path': 'outputs/editorial/guide.png', **se.write_guide(guide)}
        self.request = se.prepare(root, JOB, creative=self.creative, guide=self.guide,
                                  selection_manifest=self.selection, inventory=self.inventory,
                                  out_dir=root / 'outputs/editorial')
        self.register('authorized')
        master = root / 'outputs/editorial/master.png'
        im = Image.new('RGB', (1024, 1024), (12, 14, 30))
        ImageDraw.Draw(im).ellipse([150, 380, 500, 760], fill=(150, 140, 110))
        im.save(master)
        self.chain_pin = se.bind(root, self.request['path'], master, attestation='Worker sent exactly this request once.')
        self.receipt = se.render(root, JOB, self.chain_pin, root / 'outputs/editorial/render')
        self.member = se.member_record(root, JOB, self.receipt, asset_id='editorial-square')
        self.write_manifest([self.member])

    def register(self, status, request_id=None):
        (self.root / 'data/state/first-try-generation-attempts.json').write_text(json.dumps(
            {'revision': 'first-try-generation-attempts-r1',
             'attempts': [{'job': JOB, 'role': se.ROLE, 'request_id': request_id or self.request['request_id'], 'status': status}]}))

    def write_manifest(self, members, name='manifest.json'):
        p = self.root / 'data/state' / name
        p.write_text(json.dumps({'revision': first.REVISION, 'authorization': first.AUTH, 'exports': members}))
        self.manifest = p
        return p

    def marker(self):
        return {'revision': first.REVISION, 'manifest': {'path': str(self.manifest), 'sha256': se.sha_file(self.manifest)},
                'authorization': first.AUTH}

    def body(self):
        validated = first.validate_manifest(self.store, self.manifest)
        j, cfg = first.current_job(self.store, JOB)
        return desktop.plan_file(self.store, j, validated['members'][0]['asset'], desktop.destination(j, cfg),
                                 first_try_authority=self.marker())

    def edit(self, rel, data=b' tampered'):
        p = self.root / rel
        p.write_bytes(p.read_bytes() + data)

    def rebind(self, **changes):
        self.binding = {**self.binding, **changes}
        self.cfg['production_scope']['editorials'][JOB] = self.binding
        self.write_config()

    def effective(self):
        return scope.load_effective(self.root)[0]


class ScopeTests(Env):
    def test_absent_keys_keep_projection_byte_identical(self):
        queue = {'jobs': copy.deepcopy(self.jobs)}
        base = scope.effective_production(queue, {'production_scope': {'exceptions': {}, 'primaries': {}}})
        self.assertNotIn('editorial_drafts', base)
        self.assertEqual(sorted(base), ['exception_drafts', 'excluded', 'held', 'notices', 'ordinary', 'revision'])
        self.assertEqual([j['id'] for j in base['ordinary']], [JOB, ORD, H120, H126])
        # An unrelated, empty editorial policy adds only its empty bucket.
        other = scope.effective_production(queue, {'production_scope': {'exceptions': {}, 'primaries': {}, 'editorials': {}}})
        self.assertEqual({k: v for k, v in other.items() if k != 'editorial_drafts'}, base)
        self.assertEqual(other['editorial_drafts'], [])

    def test_valid_binding_is_editorial_never_ordinary(self):
        s = self.effective()
        self.assertEqual([d['id'] for d in s['editorial_drafts']], [JOB])
        self.assertEqual(s['editorial_drafts'][0]['binding_sha256'], self.bsha)
        self.assertEqual(scope.classify(s, JOB)[0], 'editorial_drafts')
        self.assertEqual(scope.classify(s, ORD)[0], 'ordinary')
        with self.assertRaisesRegex(ValueError, 'not ordinary new production'):
            scope.require_new_production(self.root, JOB, purpose='image preparation')
        ed = scope.require_editorial(self.root, JOB, purpose='test')
        self.assertEqual(ed['binding_sha256'], self.bsha)
        self.assertEqual(ed['raw_job']['id'], JOB)

    def test_stale_queue_source_fields_hold(self):
        for field, value in (('brief_revision', 'f' * 64), ('source_sha256', '6' * 64), ('source_file_id', 'x'),
                             ('source_tab', 'Other'), ('source_row', 105)):
            with self.subTest(field=field):
                jobs = copy.deepcopy(self.jobs)
                jobs[0][field] = value
                s = scope.effective_production({'jobs': jobs}, self.cfg)
                self.assertEqual(scope.classify(s, JOB), ('held', {'job': JOB, 'reason': 'editorial_binding_mismatch',
                                                                    'group': None, 'date': '2026-10-21', 'slot': 'midday'}))

    def test_stale_live_row_and_receipt_refuse(self):
        cases = [('live brief', lambda: self.live[JOB].update(brief_revision='f' * 64)),
                 ('live workbook', lambda: setattr(self, 'live_sha', '6' * 64)),
                 ('receipt bytes', lambda: self.edit(self.binding['instruction_receipt']['path']))]
        for name, change in cases:
            with self.subTest(name):
                saved = (copy.deepcopy(self.live), self.live_sha, (self.root / self.binding['instruction_receipt']['path']).read_bytes())
                change()
                with self.assertRaisesRegex(ValueError, 'AGENTS r126'):
                    scope.require_editorial(self.root, JOB, purpose='test')
                self.live, self.live_sha = saved[0], saved[1]
                (self.root / self.binding['instruction_receipt']['path']).write_bytes(saved[2])
        receipt = self.root / self.binding['instruction_receipt']['path']
        data = json.loads(receipt.read_text())
        data['source_binding']['source_row'] = 99
        receipt.write_text(json.dumps(data))
        self.rebind(instruction_receipt={'path': self.binding['instruction_receipt']['path'], 'sha256': se.sha_file(receipt)})
        with self.assertRaisesRegex(ValueError, 'source_binding differs'):
            scope.require_editorial(self.root, JOB, purpose='test')

    def test_assignment_and_footage(self):
        for raw in ('', 'Other', ' Simon '):
            with self.subTest(raw=raw):
                jobs = copy.deepcopy(self.jobs)
                jobs[0]['source_assignment']['raw_assignment'] = raw
                bucket, entry = scope.classify(scope.effective_production({'jobs': jobs}, self.cfg), JOB)
                self.assertEqual(bucket, 'excluded')  # AGENTS r128: blank, other assignees and Simon are all excluded
        jobs = copy.deepcopy(self.jobs)
        s = scope.effective_production({'jobs': jobs, 'skipped_production_modes': [{'source_row': 104, 'reason': 'real_original_footage'}]}, self.cfg)
        self.assertEqual(scope.classify(s, JOB)[0], 'excluded')
        self.assign[JOB] = 'Simon'
        with self.assertRaisesRegex(ValueError, 'live assignment is not Quentin'):
            scope.require_editorial(self.root, JOB, purpose='test')

    def test_hold_scoping(self):
        jobs = copy.deepcopy(self.jobs)
        jobs[0]['production_hold'] = {'reason': 'another_reason'}
        self.assertEqual(scope.classify(scope.effective_production({'jobs': jobs}, self.cfg), JOB)[1]['reason'],
                         'editorial_binding_mismatch')
        jobs[0].pop('production_hold')
        self.assertEqual(scope.classify(scope.effective_production({'jobs': jobs}, self.cfg), JOB)[0], 'editorial_drafts')
        jobs[1]['production_hold'] = {'reason': 'unrelated'}
        base = scope.effective_production({'jobs': jobs}, {'production_scope': {'exceptions': {}, 'primaries': {}}})
        self.assertEqual(scope.classify(base, ORD)[0], 'ordinary')

    def test_format_and_content_rejections(self):
        bad = {
            'profiles': {'format_decision': {**se.FORMAT, 'profiles': ['square', 'feed']}},
            'recovered': {'format_decision': {**se.FORMAT, 'recovered_history': True}},
            'items': {'depicts': {'kind': 'symbolic', 'items': ['B.zero1 ring']}},
            'quote': {'lines': [{'role': 'collection', 'text': 'Divas Dream', 'basis': {'kind': 'sheet_quote', 'column': 'Product / Topic'}}]},
            # Otherwise valid (sheet-quoted substring beside both collections): only the role refuses it.
            'cta': {'lines': self.binding['lines'][:2] + [{'role': 'cta', 'text': 'Bvlgari', 'basis': {'kind': 'sheet_quote', 'column': 'Product / Topic'}}]},
            'excerpt': {'lines': [{**self.binding['lines'][2], 'text': 'Made of solid gold'}]},
            'brands': {'brands': ['Bvlgari', 'Chanel']},
            'authority_field': {'cta_authority': {'path': 'x', 'sha256': '0' * 64}},
        }
        for name, change in bad.items():
            with self.subTest(name):
                with self.assertRaisesRegex(ValueError, 'CTA stays in the caption' if name == 'cta' else 'AGENTS r126'):
                    se.validate_binding(self.jobs[0], {**self.binding, **change})
        fact = self.root / self.binding['lines'][2]['basis']['path']
        fact.write_text('<p>other</p>')
        with self.assertRaisesRegex(ValueError, 'pinned fact missing or changed'):
            scope.require_editorial(self.root, JOB, purpose='test')

    def test_conflicts_hold_every_record(self):
        cfg = copy.deepcopy(self.cfg)
        cfg['production_scope']['source_holds'][JOB] = {'source_row': 104, 'brief_revision': 'b' * 64, 'source_sha256': SRC, 'reason': 'x'}
        s = scope.effective_production({'jobs': self.jobs}, cfg)
        self.assertEqual(scope.classify(s, JOB)[1]['reason'], 'scope_binding_conflict')
        jobs = copy.deepcopy(self.jobs) + [job('2026-10-21-midday-dup', 107, '2026-10-21', 'midday', 'Dior Homme', 'g' * 64)]
        s = scope.effective_production({'jobs': jobs}, self.cfg)
        self.assertEqual(scope.classify(s, JOB)[1]['reason'], 'editorial_slot_conflict')
        self.assertEqual(scope.classify(s, '2026-10-21-midday-dup')[1]['reason'], 'editorial_slot_conflict')
        self.assertEqual(s['editorial_drafts'], [])

    def test_rows_120_and_126_exact_holds_fail_closed(self):
        s = self.effective()
        for job_id in (H120, H126):
            self.assertEqual(scope.classify(s, job_id)[1]['reason'], 'source_bound_editorial_pending')
            with self.assertRaisesRegex(ValueError, 'source_bound_editorial_pending'):
                scope.require_editorial(self.root, job_id, purpose='test')
            with self.assertRaisesRegex(ValueError, 'source_bound_editorial_pending'):
                scope.require_new_production(self.root, job_id, purpose='image preparation')
        jobs = copy.deepcopy(self.jobs)
        jobs[2]['brief_revision'] = '9' * 64
        s = scope.effective_production({'jobs': jobs}, self.cfg)
        self.assertEqual(scope.classify(s, H120)[1]['reason'], 'source_hold_stale')
        self.assertTrue(any(n['reason'] == 'source_hold_stale' for n in s['notices']))
        with self.assertRaisesRegex(ValueError, 'source_bound_editorial_pending'):
            se.prepare(self.root, H126, creative=self.creative, guide=self.guide,
                       selection_manifest=self.selection, inventory=self.inventory, out_dir=self.root / 'outputs/x')


class BuyingGuideCorrectionTests(Env):
    """AGENTS r134: unbinding returns the buying guide to ordinary; the delivered editorial is history only."""
    def unbind(self, clear_hold=True):
        self.cfg['production_scope']['editorials'].pop(JOB)
        self.write_config()
        if clear_hold:
            self.jobs[0].pop('production_hold')
            (self.root / 'data/queue.json').write_text(json.dumps({'jobs': self.jobs}))

    def test_unbound_buying_guide_is_ordinary_and_nothing_else_moves(self):
        self.unbind()
        s = self.effective()
        self.assertEqual(scope.classify(s, JOB)[0], 'ordinary')
        self.assertEqual(s['editorial_drafts'], [])
        self.assertEqual(scope.classify(s, ORD)[0], 'ordinary')
        for job_id in (H120, H126):
            self.assertEqual(scope.classify(s, job_id)[1]['reason'], 'source_bound_editorial_pending')
        with self.assertRaisesRegex(ValueError, r'not a bound source editorial \(ordinary\)'):
            scope.require_editorial(self.root, JOB, purpose='test')

    def test_ordinary_jewellery_never_inherits_the_editorial_leaf(self):
        self.unbind()
        routes = {JOB: self.route}
        self.assertIsNone(resolve_route(routes, self.jobs[0], self.cfg))
        # The leaf holding the delivered file stays current while its route entry and job id remain.
        self.assertIn('leaf-id', current_route_ids(routes, self.jobs, self.cfg))

    def test_unbinding_before_reenrollment_refuses_the_whole_enrolled_manifest(self):
        self.unbind()
        with self.assertRaisesRegex(ValueError, r'not a bound source editorial \(ordinary\)'):
            first.validate_manifest(self.store, self.manifest)

    def test_binding_removed_without_clearing_the_hold_cannot_deliver(self):
        self.unbind(clear_hold=False)
        self.assertEqual(scope.classify(self.effective(), JOB)[0], 'ordinary')
        with self.assertRaisesRegex(ValueError, 'Nonproduction source'):
            first.current_job(self.store, JOB)


class R83Tests(Env):
    """Fresh preparation and unattempted dispatch run the whole r83 inventory check, as the carousel route does."""
    def test_a_reviews_only_inventory_never_prepares_or_dispatches(self):
        self.r83.stop()  # the real validator from here on
        (self.root / 'data/state/active-reference-run.json').write_text(json.dumps(
            {'status': 'active', 'run_id': 'run-1', 'started_at': '2026-10-17T00:00:00+00:00'}))
        with self.assertRaisesRegex(ValueError, 'Complete recursive Drive inventory required'):
            se.prepare(self.root, JOB, creative=self.creative, guide=self.guide, selection_manifest=self.selection,
                       inventory=self.inventory, out_dir=self.root / 'outputs/editorial-r83')
        with self.assertRaisesRegex(ValueError, 'Complete recursive Drive inventory required'):
            se.preflight_dispatch(self.root, self.request['path'])
        (self.root / 'data/state/active-reference-run.json').unlink()
        with self.assertRaisesRegex(ValueError, 'No active workflow run'):
            se.preflight_dispatch(self.root, self.request['path'])


class DispatchTests(Env):
    def preflight(self):
        return se.preflight_dispatch(self.root, self.request['path'])

    def test_idempotent_prepare_and_registry_untouched(self):
        registry = self.root / 'data/state/first-try-generation-attempts.json'
        before = registry.read_bytes()
        again = se.prepare(self.root, JOB, creative=self.creative, guide=self.guide, selection_manifest=self.selection,
                           inventory=self.inventory, out_dir=self.root / 'outputs/editorial')
        self.assertEqual(again, self.request)
        other = png(self.root / 'outputs/creative/other.png', (800, 800), (10, 90, 10), root=self.root)
        inv = self.root / 'outputs/ref/inventory.json'
        inv.write_text(json.dumps({'visual_reviews': [{'file_id': 'drive-1', 'sha256': other['sha256']}]}))
        sel = self.root / 'outputs/ref/selection.json'
        sel.write_text(json.dumps({'revision': 'inspiration-selection-r1', 'selected': {'file_id': 'drive-1', 'original_sha256': other['sha256']}}))
        with self.assertRaisesRegex(ValueError, 'already prepared with other inputs'):
            se.prepare(self.root, JOB, creative=other, guide=self.guide,
                       selection_manifest={'path': 'outputs/ref/selection.json', 'sha256': se.sha_file(sel)},
                       inventory={'path': 'outputs/ref/inventory.json', 'sha256': se.sha_file(inv)},
                       out_dir=self.root / 'outputs/editorial')
        self.assertEqual(registry.read_bytes(), before)

    def test_registry_states(self):
        registry = self.root / 'data/state/first-try-generation-attempts.json'
        request = Path(self.request['path'])
        before = (registry.read_bytes(), request.read_bytes())
        result = self.preflight()
        self.assertEqual(result['request_id'], self.request['request_id'])
        self.assertFalse(result['automatic_retry'])
        self.assertEqual((registry.read_bytes(), request.read_bytes()), before)
        for status in ('attempted', 'uncertain', 'failed'):
            with self.subTest(status):
                self.register(status)
                with self.assertRaisesRegex(ValueError, 'Root must register exactly one unattempted'):
                    self.preflight()
        registry.unlink()
        with self.assertRaisesRegex(ValueError, 'Root must register'):
            self.preflight()
        self.register('attempted', request_id='0' * 64)
        with self.assertRaisesRegex(ValueError, 'already attempted'):
            self.preflight()

    def test_drift_between_prepare_and_dispatch_never_reaches_the_registry(self):
        root = self.root
        swap = lambda body: {**body, 'inputs': list(reversed(body['inputs']))}
        third = lambda body: {**body, 'inputs': body['inputs'] + [{'kind': 'guide', **self.guide}]}
        def rewrite(fn):
            request = Path(self.request['path'])
            d = json.loads(request.read_text())
            body = fn(d['body'])
            request.write_bytes(se.canonical({'request_id': se.digest(body), 'body': body}))
        cases = {
            'live brief': lambda: self.live[JOB].update(brief_revision='f' * 64),
            'live workbook': lambda: setattr(self, 'live_sha', '6' * 64),
            'live Simon (row leaves the scoped read)': lambda: self.live.pop(JOB),
            'live real footage (row leaves the scoped read)': lambda: self.live.pop(JOB),
            'new exact source hold': lambda: (self.cfg['production_scope']['source_holds'].update(
                {JOB: {'source_row': 104, 'brief_revision': 'b' * 64, 'source_sha256': SRC, 'reason': 'x'}}), self.write_config()),
            'binding edited': lambda: self.rebind(slug='buying-guide-key-two'),
            'binding removed': lambda: (self.cfg['production_scope']['editorials'].pop(JOB), self.write_config()),
            'receipt bytes': lambda: self.edit(self.binding['instruction_receipt']['path']),
            'creative bytes': lambda: self.edit(self.creative['path']),
            'selection bytes': lambda: self.edit(self.selection['path'], b' '),
            'inventory bytes': lambda: self.edit(self.inventory['path'], b' '),
            'guide bytes': lambda: self.edit(self.guide['path']),
            'input order swapped': lambda: rewrite(swap),
            'third input': lambda: rewrite(third),
            'request edited after prepare': lambda: Path(self.request['path']).write_text(
                Path(self.request['path']).read_text().replace('subtle moonlit', 'bright moonlit')),
        }
        for name, change in cases.items():
            with self.subTest(name):
                snapshot = {p: p.read_bytes() for p in root.rglob('*') if p.is_file() and p.suffix != '.sqlite3'}
                saved = (copy.deepcopy(self.live), self.live_sha, copy.deepcopy(self.cfg), copy.deepcopy(self.binding))
                change()
                with patch.object(first_try_generation, 'require_new', wraps=first_try_generation.require_new) as gate:
                    with self.assertRaises(ValueError):
                        self.preflight()
                    gate.assert_not_called()
                for p, data in snapshot.items():
                    p.write_bytes(data)
                self.live, self.live_sha, self.cfg, self.binding = saved
                self.write_config()
        self.assertTrue(self.preflight()['request_id'])

    def test_role_and_shape_refuse_before_registry(self):
        body = json.loads(Path(self.request['path']).read_text())['body']
        for role in ('hero', 'studio', 'studio_fifth', 'detail'):
            with self.subTest(role):
                bad = {**body, 'role': role}
                p = self.root / f'outputs/editorial/role-{role}.json'
                p.write_bytes(se.canonical({'request_id': se.digest(bad), 'body': bad}))
                with patch.object(first_try_generation, 'require_new') as gate:
                    with self.assertRaisesRegex(ValueError, 'only the editorial-scene role'):
                        se.preflight_dispatch(self.root, p)
                    gate.assert_not_called()
        ordinary = self.root / 'outputs/editorial/ordinary.json'
        ordinary.write_text(json.dumps({'request_id': 'x', 'contract': {}, 'prompt': 'p'}))
        with self.assertRaisesRegex(ValueError, 'request shape'):
            se.preflight_dispatch(self.root, ordinary)


class RenderTests(Env):
    def test_render_receipt_output_and_chain(self):
        receipt = json.loads((self.root / self.receipt['path']).read_text())
        out = self.root / receipt['output']['path']
        with Image.open(out) as im:
            self.assertEqual(im.size, (1440, 1440))
        self.assertIs(receipt['quality_pass_claimed'], False)
        self.assertEqual([x['text'] for x in receipt['lines']], ['B.zero1', 'Serpenti', 'Inspired by the Colosseum'])
        self.assertNotIn('cta', json.dumps(receipt['lines']).lower().replace('collection', ''))
        self.assertEqual(receipt['logos']['brand']['brand'], 'Bvlgari')
        self.assertLessEqual(len(se.compile_prompt(self.binding).split()), 150)
        master = self.root / json.loads((self.root / self.chain_pin['path']).read_text())['master']['path']
        master.write_bytes(master.read_bytes() + b'x')
        with self.assertRaisesRegex(ValueError, 'editorial master missing or changed'):
            se.verify_chain(self.chain_pin, root=self.root, expected_master_sha256=receipt['master_sha256'])

    def test_missing_brand_logo_has_no_typed_fallback(self):
        (self.root / 'data/state/brand-logos.json').write_text(json.dumps({'brands': []}))
        with self.assertRaisesRegex(ValueError, 'Verified brand logo required'):
            se.render(self.root, JOB, self.chain_pin, self.root / 'outputs/editorial/render2')
        self.assertFalse((self.root / 'outputs/editorial/render2/01-buying-guide-key-square.png').exists())

    def test_render_never_overwrites(self):
        with self.assertRaisesRegex(ValueError, 'fresh path'):
            se.render(self.root, JOB, self.chain_pin, self.root / 'outputs/editorial/render')

    def test_binding_rehash_breaks_chain(self):
        self.rebind(slug='buying-guide-key-two')
        with self.assertRaisesRegex(ValueError, 'binding changed after the master was bound'):
            se.verify_chain(self.chain_pin, root=self.root,
                            expected_master_sha256=json.loads((self.root / self.receipt['path']).read_text())['master_sha256'])


class KnownDefectTests(Env):
    def test_member_must_retain_recorded_render_defects(self):
        import fixed_logo_slots
        real = fixed_logo_slots.select_photo_logo
        def advisory(*a, **k):
            layer, slot = real(*a, **k)
            return layer, {**slot, 'status': 'needs_rework'}
        with patch.object(fixed_logo_slots, 'select_photo_logo', advisory):
            receipt = se.render(self.root, JOB, self.chain_pin, self.root / 'outputs/editorial/render-advisory')
        defect = 'belle_house_logo_best_fixed_slot_needs_rework'
        self.assertEqual(json.loads((self.root / receipt['path']).read_text())['known_defects'], [defect])
        member = se.member_record(self.root, JOB, receipt, asset_id='editorial-square')
        self.assertEqual(member['known_defects'], [defect])
        se.verify_member(self.root, JOB, member)
        with self.assertRaisesRegex(ValueError, 'retain every known defect'):
            se.verify_member(self.root, JOB, {**member, 'known_defects': []})
        se.verify_member(self.root, JOB, {**member, 'known_defects': [defect, 'added_member_advisory']})
        se.verify_member(self.root, JOB, {**self.member, 'known_defects': ['added_member_advisory']})


class DeliveryTests(Env):
    def tampers(self):
        receipt = json.loads((self.root / self.receipt['path']).read_text())
        chain = json.loads((self.root / self.chain_pin['path']).read_text())
        def logo_variant():
            path = self.root / 'data/state/brand-logos.json'
            d = json.loads(path.read_text())
            p = self.root / d['brands'][0]['variants']['white']['path']
            png(p, (600, 150), (0, 0, 0, 0), (255, 255, 254, 255))
            sha = se.sha_file(p)
            d['brands'][0]['variants']['white']['sha256'] = sha
            d['brands'][0]['qa']['variants']['white']['sha256'] = sha
            path.write_text(json.dumps(d))
        return {
            'render receipt bytes': lambda: self.edit(self.receipt['path'], b' '),
            'master bytes': lambda: self.edit(chain['master']['path']),
            'editorial chain bytes': lambda: self.edit(self.chain_pin['path'], b' '),
            'BVLGARI logo variant replaced': logo_variant,
            'Belle House logo': lambda: self.edit(receipt['logos']['belle_house']['path']),
            'font': lambda: self.edit(se.SERIF),
            'live binding re-hashed': lambda: self.rebind(lines=self.binding['lines'][:2]),
            'live row brief': lambda: self.live[JOB].update(brief_revision='f' * 64),
            'member output bytes': lambda: self.edit(self.member['path']),
        }

    def restore(self, snapshot, saved):
        for p, data in snapshot.items():
            p.write_bytes(data)
        self.live, self.live_sha, self.cfg, self.binding = saved
        self.write_config()

    def capture(self):
        return ({p: p.read_bytes() for p in self.root.rglob('*') if p.is_file() and p.suffix != '.sqlite3'},
                (copy.deepcopy(self.live), self.live_sha, copy.deepcopy(self.cfg), copy.deepcopy(self.binding)))

    def test_editorial_member_validates_through_real_route_and_destination(self):
        validated = first.validate_manifest(self.store, self.manifest)
        member = validated['members'][0]
        self.assertEqual(member['destination'], str(self.leaf))
        self.assertEqual(member['asset']['source_editorial'], self.member['source_editorial'])
        self.assertEqual(dd.asset_slot(member['asset']), 'editorial:square')
        self.assertEqual(member['job']['route'], self.route)
        body = self.body()
        self.assertEqual(body['source_editorial'], self.member['source_editorial'])
        self.assertEqual(body['destination_name'], '01-buying-guide-key - Square - 1x1.png')
        self.assertTrue(first.recheck_before_write(self.store, body))

    def test_tampering_after_validation_refuses_at_every_entry(self):
        validated = first.validate_manifest(self.store, self.manifest)
        asset = validated['members'][0]['asset']
        body = self.body()
        handed = {**body, 'phase': 'handed'}
        reserved = {**body, 'phase': 'reserved'}
        entries = {
            'plan_file -> authorize_plan': lambda: desktop.plan_file(self.store, validated['members'][0]['job'], asset,
                                                                     self.leaf, first_try_authority=self.marker()),
            'recheck_before_write': lambda: first.recheck_before_write(self.store, body),
            'write_file entry': lambda: desktop.write_file(self.store, dict(body)),
            'check_authority reserved': lambda: first.check_authority(self.store, reserved),
            'check_authority handed (cleanup proof)': lambda: first.check_authority(self.store, handed),
        }
        for tamper, change in self.tampers().items():
            for entry, call in entries.items():
                with self.subTest(tamper=tamper, entry=entry):
                    snapshot, saved = self.capture()
                    change()
                    with self.assertRaises(ValueError):
                        call()
                    self.restore(snapshot, saved)
        self.assertEqual(list(self.leaf.iterdir()), [])
        self.assertTrue(first.recheck_before_write(self.store, body))  # every tamper was restored
        changed = {**body, 'source_editorial': {**body['source_editorial'], 'binding_sha256': '0' * 64}}
        with self.assertRaisesRegex(ValueError, 'Editorial provenance changed'):
            first.recheck_before_write(self.store, changed)

    def test_tamper_inside_write_after_entry_check_restores_nothing(self):
        """New-file path: provenance drifts after the entry recheck; inner check_authority refuses."""
        body = self.body()
        real = desktop.set_phase
        def drift(store, token, b, phase, **extra):
            real(store, token, b, phase, **extra)
            if phase == 'writing':
                self.edit(self.receipt['path'], b' ')
        with patch.object(desktop, 'set_phase', drift):
            with self.assertRaises(ValueError):
                desktop.write_file(self.store, body)
        dest = self.leaf / body['destination_name']
        self.assertEqual(dest.read_bytes(), b'')  # O_EXCL file created, no bytes written
        with self.store.connect() as c:
            row = c.execute('SELECT status, body FROM desktop_transfers').fetchone()
        self.assertEqual(row['status'], 'needs_attention')
        self.assertEqual(json.loads(row['body'])['recovery']['outcome'], 'editorial_provenance_failed_left_for_review')

    def test_tamper_inside_replacement_write_keeps_previous_bytes(self):
        body = self.body()
        dest = self.leaf / body['destination_name']
        old = b'previous delivered bytes'
        dest.write_bytes(old)
        self.ids[str(dest)] = 'file-id'
        body.update(previous={'sha256': se.sha_file(dest)}, remote_id='file-id')
        real = desktop.set_phase
        def drift(store, token, b, phase, **extra):
            real(store, token, b, phase, **extra)
            if phase == 'writing':
                self.live[JOB]['brief_revision'] = 'f' * 64
        with patch.object(desktop, 'set_phase', drift):
            with self.assertRaises(ValueError):
                desktop.write_file(self.store, body)
        self.assertEqual(dest.read_bytes(), old)
        with self.store.connect() as c:
            recovery = json.loads(c.execute('SELECT body FROM desktop_transfers').fetchone()['body'])['recovery']
        self.assertEqual(recovery['outcome'], 'editorial_provenance_failed_left_for_review')

    def test_successful_new_file_handoff_and_handed_authority(self):
        body = self.body()
        token = desktop.write_file(self.store, body)
        dest = self.leaf / body['destination_name']
        self.assertEqual(se.sha_file(dest), self.member['sha256'])
        with self.store.connect() as c:
            stored = json.loads(c.execute('SELECT body FROM desktop_transfers WHERE id=?', (token,)).fetchone()['body'])
        self.assertTrue(first.check_authority(self.store, stored))
        self.edit(self.receipt['path'], b' ')
        with self.assertRaises(ValueError):
            first.check_authority(self.store, stored)

    def test_wrong_chain_dispatch(self):
        import image_request
        bad = {**self.member, 'generation_binding': {'path': self.chain_pin['path'], 'sha256': self.chain_pin['sha256']}}
        self.write_manifest([bad])
        with patch.object(image_request, 'verify_chain') as ordinary_chain:
            with self.assertRaisesRegex(ValueError, 'must not carry generation_binding'):
                first.validate_manifest(self.store, self.manifest)
            ordinary_chain.assert_not_called()
        # An ordinary member with the provenance key added goes to the editorial verifier and refuses.
        out = self.root / 'outputs/ordinary/hero-square.png'
        png(out, (100, 100), (1, 2, 3))
        src = png(self.root / 'outputs/ordinary/master.png', (100, 100), (3, 2, 1), root=self.root)
        ordinary = {'job': ORD, 'asset_id': 'hero-square', 'slot': 'hero:square', 'role': 'hero', 'export_profile': 'square',
                    'path': 'outputs/ordinary/hero-square.png', 'sha256': se.sha_file(out), 'bytes': out.stat().st_size,
                    'source': src, 'quality_pass_claimed': False, 'known_defects': [],
                    'generation_binding': {'path': src['path'], 'sha256': src['sha256']}}
        j = {'id': ORD, 'evidence': {}}
        with patch.object(image_request, 'verify_chain') as ordinary_chain:
            with self.assertRaisesRegex(ValueError, 'AGENTS r126'):
                first.asset(self.root, j, {**ordinary, 'source_editorial': self.member['source_editorial']})
            without_chain = {k: v for k, v in ordinary.items() if k != 'generation_binding'}
            with self.assertRaisesRegex(ValueError, 'not a bound source editorial'):
                first.asset(self.root, j, {**without_chain, 'source_editorial': self.member['source_editorial'],
                                           'role': 'editorial', 'export_profile': 'square', 'slot': 'editorial:square',
                                           'slug': 'buying-guide-key'})
            ordinary_chain.assert_not_called()
        with patch.object(image_request, 'verify_chain', return_value={'job': ORD, 'role': 'hero'}) as ordinary_chain:
            a = first.asset(self.root, j, ordinary)
        ordinary_chain.assert_called_once()
        self.assertNotIn('source_editorial', a)

    def test_member_honesty_role_and_job(self):
        for name, change in (('quality pass', {'quality_pass_claimed': True}), ('role', {'role': 'hero'}),
                             ('profile', {'export_profile': 'feed', 'slot': 'editorial:feed'})):
            with self.subTest(name):
                self.write_manifest([{**self.member, **change}])
                with self.assertRaises(ValueError):
                    first.validate_manifest(self.store, self.manifest)
        self.write_manifest([{**self.member, 'job': ORD}])
        with self.assertRaisesRegex(ValueError, 'not a bound source editorial|Live assignment'):
            first.validate_manifest(self.store, self.manifest)
        self.write_manifest([{**self.member, 'job': H120}])
        with self.assertRaisesRegex(ValueError, 'Current effective production excludes job'):
            first.validate_manifest(self.store, self.manifest)

    def test_plan_file_body_shape(self):
        body = self.body()
        self.assertIn('source_editorial', body)
        self.assertNotIn('cloud_derived_half_card', body)
        self.assertNotIn('cloud_derived_ordinary', body)
        ordinary_marker = dict(first_try_authority=None)
        a = {'asset_id': 'x', 'role': 'hero', 'export_profile': 'square', 'path': self.member['path'],
             'file': {'path': self.member['path'], 'sha256': self.member['sha256']}}
        with patch.object(desktop, 'old_slot', return_value=None):
            plain = desktop.plan_file(self.store, {'id': ORD, 'date': '2026-10-21', 'slot': 'morning', 'product': 'Dior',
                                                   'review_signature': 's', 'review_context': 'c', 'route': {'id': 'r'}},
                                      a, self.leaf, **ordinary_marker)
        self.assertNotIn('source_editorial', plain)
        validated = first.validate_manifest(self.store, self.manifest)
        asset = {**validated['members'][0]['asset'], 'cloud_derived_half_card': {'x': 1}}
        with self.assertRaisesRegex(ValueError, 'must not carry'):
            desktop.plan_file(self.store, validated['members'][0]['job'], asset, self.leaf, first_try_authority=self.marker())


class InputPinTests(Env):
    """verify_chain re-derives the whole request body: every exact input pin is re-checked after binding."""

    def interrupted(self, *args, **kwargs):
        return RecoveryTests.interrupted(self, *args, **kwargs)

    def torn(self, body):
        return RecoveryTests.torn(self, body)

    def drifts(self):
        return {'creative original bytes': lambda: self.edit(self.creative['path']),
                'guide bytes': lambda: self.edit(self.guide['path']),
                'selection manifest bytes': lambda: self.edit(self.selection['path'], b' '),
                'inventory bytes': lambda: self.edit(self.inventory['path'], b' ')}

    def master_sha(self):
        return json.loads((self.root / self.receipt['path']).read_text())['master_sha256']

    def test_render_receipt_retains_exact_request_and_input_pins(self):
        receipt = json.loads((self.root / self.receipt['path']).read_text())
        chain = json.loads((self.root / self.chain_pin['path']).read_text())
        self.assertEqual(receipt['request'], chain['request'])
        self.assertEqual(receipt['inputs'], {'creative': {k: self.creative[k] for k in ('path', 'sha256')},
                                             'guide': {k: self.guide[k] for k in ('path', 'sha256')},
                                             'selection_manifest': self.selection, 'inventory': self.inventory})
        verified = se.verify_chain(self.chain_pin, root=self.root, expected_master_sha256=self.master_sha())
        self.assertEqual(verified['inputs'], receipt['inputs'])

    def test_input_drift_refuses_chain_manifest_and_delivery(self):
        body = self.body()
        entries = {
            'verify_chain': lambda: se.verify_chain(self.chain_pin, root=self.root, expected_master_sha256=self.master_sha()),
            'render': lambda: se.render(self.root, JOB, self.chain_pin, self.root / 'outputs/editorial/render-drift'),
            'validate_manifest': lambda: first.validate_manifest(self.store, self.manifest),
            'recheck_before_write': lambda: first.recheck_before_write(self.store, body),
            'write_file entry': lambda: desktop.write_file(self.store, dict(body)),
            'check_authority reserved': lambda: first.check_authority(self.store, {**body, 'phase': 'reserved'}),
            'check_authority handed': lambda: first.check_authority(self.store, {**body, 'phase': 'handed'}),
        }
        for drift, change in self.drifts().items():
            for entry, call in entries.items():
                with self.subTest(drift=drift, entry=entry):
                    snapshot = {p: p.read_bytes() for p in self.root.rglob('*') if p.is_file() and p.suffix != '.sqlite3'}
                    change()
                    with patch.object(se, '_rederive', wraps=se._rederive) as rederive:
                        with self.assertRaises(ValueError):
                            call()
                    rederive.assert_called()  # refused by the full re-derivation, not by an unrelated check
                    for p in set(self.root.rglob('*')) - set(snapshot):
                        if p.is_file() and not p.name.startswith(self.store.db.name):  # keep the SQLite fixture
                            p.unlink()
                    for p, data in snapshot.items():
                        p.write_bytes(data)
        self.assertEqual(list(self.leaf.iterdir()), [])
        self.assertTrue(first.recheck_before_write(self.store, body))  # every drift was restored

    def restore(self, snapshot, entries):
        """Fixture reset between drifts: clear transfer rows (keeping the SQLite file), new files and new directories."""
        c = self.store.connect()
        try:
            with c:
                c.execute('DELETE FROM desktop_transfers')
        finally:
            c.close()
        for p in sorted(set(self.root.rglob('*')) - entries, key=lambda p: len(p.parts), reverse=True):
            if p.name.startswith(self.store.db.name):  # keep the SQLite fixture
                continue
            if p.is_dir() and not p.is_symlink():
                p.rmdir()  # deepest first; new directories hold only new entries
            else:
                p.unlink()
        for p, data in snapshot.items():
            p.write_bytes(data)

    def test_input_drift_recovery_restores_nothing(self):
        for drift, change in self.drifts().items():
            with self.subTest(drift):
                body = self.body()
                entries = set(self.root.rglob('*'))
                snapshot = {p: p.read_bytes() for p in entries if p.is_file() and p.suffix != '.sqlite3'}
                try:
                    token, dest, new, old = self.torn(body)
                    torn = dest.read_bytes()
                    change()
                    outcome = desktop.recover_interrupted(self.store)[token]
                    self.assertEqual(outcome['outcome'], 'editorial_provenance_failed_left_for_review')
                    self.assertEqual(dest.read_bytes(), torn)
                    self.assertEqual(self.row(token)[0], 'needs_attention')
                finally:
                    self.restore(snapshot, entries)

    def row(self, token):
        return RecoveryTests.row(self, token)

    def test_receipt_with_other_input_pins_is_refused(self):
        path = self.root / self.receipt['path']
        receipt = json.loads(path.read_text())
        for field in ('guide', 'creative', 'selection_manifest', 'inventory'):
            with self.subTest(field):
                bad = copy.deepcopy(receipt)
                bad['inputs'][field]['sha256'] = '0' * 64
                path.write_bytes(se.canonical(bad))
                pinned = {'path': self.receipt['path'], 'sha256': se.sha_file(path)}
                member = {**self.member, 'source_editorial': {**self.member['source_editorial'], 'render_receipt': pinned}}
                with self.assertRaisesRegex(ValueError, 'request/input pins differ'):
                    se.verify_member(self.root, JOB, member)
        missing = {k: v for k, v in receipt.items() if k != 'inputs'}
        path.write_bytes(se.canonical(missing))
        member = {**self.member, 'source_editorial': {**self.member['source_editorial'],
                                                     'render_receipt': {'path': self.receipt['path'], 'sha256': se.sha_file(path)}}}
        with self.assertRaisesRegex(ValueError, 'request/input pins differ'):
            se.verify_member(self.root, JOB, member)


class MarkerTests(Env):
    def test_member_markers_rejected_by_manifest_and_plan(self):
        validated = first.validate_manifest(self.store, self.manifest)
        j, asset = validated['members'][0]['job'], validated['members'][0]['asset']
        for key in ('cloud_derived_half_card', 'cloud_derived_ordinary'):
            with self.subTest(key):
                self.write_manifest([{**self.member, key: {'journal': 'x'}}])
                with self.assertRaisesRegex(ValueError, 'must not carry ' + key):
                    first.validate_manifest(self.store, self.manifest)
                with self.assertRaisesRegex(ValueError, 'must not carry'):
                    first.authorize_plan(self.store, j, asset, self.marker())

    def spies(self):
        import cloud_derived_half_card
        import cloud_derived_ordinary
        return (patch.object(first, 'completed_derived', wraps=first.completed_derived),
                patch.object(cloud_derived_half_card, 'completed'), patch.object(cloud_derived_ordinary, 'completed'))

    def test_handed_body_markers_never_reach_completed_derived(self):
        body = {**self.body(), 'phase': 'handed'}
        variants = {'half card': {**body, 'cloud_derived_half_card': {'x': 1}},
                    'ordinary': {**body, 'cloud_derived_ordinary': {'x': 1}},
                    'stripped provenance': {k: v for k, v in {**body, 'cloud_derived_half_card': {'x': 1}}.items()
                                            if k != 'source_editorial'}}
        for name, handed in variants.items():
            with self.subTest(name):
                a, b, c = self.spies()
                with a as derived, b as half, c as ordinary:
                    with self.assertRaisesRegex(ValueError, 'Editorial transfer must not carry cloud-derived markers'):
                        first.check_authority(self.store, handed)
                    derived.assert_not_called(); half.assert_not_called(); ordinary.assert_not_called()

    def test_ordinary_derived_dispatch_unchanged(self):
        body = {'job': ORD, 'slot': 'notes:square:with-context', 'asset_id': 'n', 'phase': 'handed',
                'cloud_derived_half_card': {'x': 1}, 'first_try_delivery': {}}
        with patch.object(first, 'completed_derived', return_value='derived-ok') as derived:
            self.assertEqual(first.check_authority(self.store, body), 'derived-ok')
        derived.assert_called_once_with(self.store, body)
        body = {**body, 'cloud_derived_ordinary': {'x': 1}}
        body.pop('cloud_derived_half_card')
        with patch.object(first, 'completed_derived', return_value='ordinary-ok') as derived:
            self.assertEqual(first.check_authority(self.store, body), 'ordinary-ok')
        derived.assert_called_once_with(self.store, body, 'cloud_derived_ordinary')


class RecoveryTests(Env):
    def interrupted(self, body, phase='reserved', token=None):
        token = token or 'crashed-' + phase
        body = {**body, 'phase': phase}
        with self.store.connect() as c:
            c.execute('INSERT INTO desktop_transfers VALUES(?,?,?,?,?,?,?,?)',
                      (token, body['job'], body['slot'], body['sha256'], body['signature'], 'reserved', json.dumps(body), 't'))
        return token

    def row(self, token):
        with self.store.connect() as c:
            r = c.execute('SELECT status, body FROM desktop_transfers WHERE id=?', (token,)).fetchone()
        return r['status'], json.loads(r['body'])

    def torn(self, body):
        """Writing phase over a previous file: verified backup, torn destination."""
        dest = self.leaf / body['destination_name']
        new = (self.root / self.member['path']).read_bytes()
        old = bytes(255 - b for b in new)
        dest.write_bytes(new[:64] + old[64:])
        self.ids[str(dest)] = 'file-id'
        body = {**body, 'previous': {'sha256': hashlib.sha256(old).hexdigest()},
                'remote_id': 'file-id', 'dest_inode': dest.stat().st_ino}
        token = self.interrupted(body, 'writing')
        staging = self.root / 'data/state/desktop-staging' / token
        staging.mkdir(parents=True)
        (staging / 'previous-content').write_bytes(old)
        (staging / 'content').write_bytes(new)
        return token, dest, new, old

    def test_reserved_valid_and_tampered(self):
        body = self.body()
        token = self.interrupted(body)
        listing = sorted(p.name for p in self.leaf.iterdir())
        self.assertEqual(desktop.recover_interrupted(self.store), {token: {'checked_at': unittest.mock.ANY,
                                                                          'phase': 'reserved', 'outcome': 'no_destination_change'}})
        self.assertEqual(self.row(token)[0], 'needs_attention')
        lock = self.root / 'data/state/desktop-delivery.lock'
        lock.touch()
        with open(lock, 'a+') as handle:
            token2 = self.interrupted(body, token='crashed-later')  # a later dead run
            result = first.publish(self.store, self.manifest, desktop_lock=handle)
        self.assertEqual(result['status'], 'blocked')
        self.assertIn(token2, result['recovered'])
        # Tampered provenance: reported, row needs attention, destination untouched.
        self.edit(self.receipt['path'], b' ')
        token3 = 'crashed-tampered'
        with self.store.connect() as c:
            c.execute('INSERT INTO desktop_transfers VALUES(?,?,?,?,?,?,?,?)',
                      (token3, body['job'], body['slot'], body['sha256'], body['signature'], 'reserved', json.dumps({**body, 'phase': 'reserved'}), 't'))
        outcome = desktop.recover_interrupted(self.store)[token3]
        self.assertEqual(outcome['outcome'], 'editorial_provenance_failed_left_for_review')
        self.assertIn('render receipt', outcome['error'])
        self.assertEqual(self.row(token3)[0], 'needs_attention')
        self.assertEqual(sorted(p.name for p in self.leaf.iterdir()), listing)

    def test_torn_replacement_tampered_is_not_restored(self):
        token, dest, new, old = self.torn(self.body())
        torn = dest.read_bytes()
        self.edit(self.receipt['path'], b' ')
        outcome = desktop.recover_interrupted(self.store)[token]
        self.assertEqual(outcome['outcome'], 'editorial_provenance_failed_left_for_review')
        self.assertEqual(dest.read_bytes(), torn)
        self.assertEqual(self.row(token)[0], 'needs_attention')

    def test_torn_replacement_valid_restores_previous(self):
        token, dest, new, old = self.torn(self.body())
        self.assertEqual(desktop.recover_interrupted(self.store)[token]['outcome'], 'restored_previous')
        self.assertEqual(dest.read_bytes(), old)

    def test_stripped_marker_is_still_checked(self):
        body = {k: v for k, v in self.body().items() if k != 'source_editorial'}
        token = self.interrupted(body)
        outcome = desktop.recover_interrupted(self.store)[token]
        self.assertEqual(outcome['outcome'], 'editorial_provenance_failed_left_for_review')
        self.assertIn('Editorial provenance changed', outcome['error'])

    def test_ordinary_recovery_never_calls_the_editorial_check(self):
        dest = self.root / 'drive.png'
        dest.write_bytes(b'ned image')
        self.ids[str(dest)] = 'same-id'
        token = 'ordinary'
        staging = self.root / 'data/state/desktop-staging' / token
        staging.mkdir(parents=True)
        (staging / 'previous-content').write_bytes(b'old image')
        (staging / 'content').write_bytes(b'new image')
        body = {'job': ORD, 'slot': 'hero:feed', 'asset_id': 'a', 'sha256': hashlib.sha256(b'new image').hexdigest(),
                'source': 'x', 'destination': str(dest), 'destination_name': 'drive.png', 'signature': 's', 'context': 'c',
                'parent_id': 'p', 'remote_id': 'same-id', 'previous': {'sha256': hashlib.sha256(b'old image').hexdigest()},
                'bytes': 9, 'phase': 'writing', 'dest_inode': dest.stat().st_ino}
        reserved = {**body, 'phase': 'reserved'}
        with self.store.connect() as c:
            c.execute('INSERT INTO desktop_transfers VALUES(?,?,?,?,?,?,?,?)', (token, ORD, 'hero:feed', body['sha256'], 's', 'reserved', json.dumps(body), 't'))
            c.execute('INSERT INTO desktop_transfers VALUES(?,?,?,?,?,?,?,?)', ('ordinary-r', ORD, 'hero:feed', body['sha256'], 's', 'reserved', json.dumps(reserved), 't'))
        with patch.object(first, 'recover_editorial_check') as check:
            result = desktop.recover_interrupted(self.store)
        check.assert_not_called()
        self.assertEqual(result[token]['outcome'], 'restored_previous')
        self.assertEqual(result['ordinary-r']['outcome'], 'no_destination_change')
        self.assertEqual(dest.read_bytes(), b'old image')


class RouteTests(Env):
    def test_resolve_route_editorial_keyword(self):
        routes = {JOB: self.route}
        raw = self.jobs[0]
        ok = {'job': JOB, 'binding_sha256': self.bsha}
        self.assertEqual(resolve_route(routes, raw, {}, editorial=ok), self.route)
        product = {'level': 'product', 'product_type': 'jewelry', 'id': 'p', 'parent_id': 'd'}
        for name, rts, ed in (('jewellery product route', {JOB: product}, ok),
                              ('another job', {JOB: {**self.route, 'job': ORD}}, ok),
                              ('stale binding', routes, {**ok, 'binding_sha256': '0' * 64}),
                              ('missing route', {'2026-10-21': {'level': 'day', 'id': 'd'}}, ok)):
            with self.subTest(name):
                self.assertIsNone(resolve_route(rts, raw, {}, editorial=ed))

    def test_resolve_route_without_keyword_never_returns_editorial(self):
        ordinary = {**self.jobs[1]}
        day = {'level': 'day', 'id': 'day-id'}
        self.assertIsNone(resolve_route({'2026-10-21': {**self.route}}, ordinary, {'folder_policy': {'per_perfume': False}}))
        self.assertIsNone(resolve_route({ORD: {**self.route, 'job': ORD}, '2026-10-21': day}, ordinary, {}))
        self.assertIsNone(resolve_route({ORD: {**self.route, 'job': ORD}}, ordinary, {'folder_policy': {'per_perfume': True}}))
        self.assertIsNone(resolve_route({JOB: self.route}, self.jobs[0], {}))  # dashboard/historical callers
        perfume = {'level': 'perfume', 'id': 'pf'}
        product = {'level': 'product', 'product_type': 'jewelry', 'id': 'p'}
        cases = [({ORD: perfume}, ordinary, {'folder_policy': {'per_perfume': True}}, perfume),
                 ({ORD: day}, ordinary, {'folder_policy': {'per_perfume': True}}, None),
                 ({'2026-10-21': day}, ordinary, {}, day),
                 ({ORD: perfume, '2026-10-21': day}, ordinary, {}, perfume),
                 ({JOB: product}, self.jobs[0], {}, product),
                 ({JOB: perfume}, self.jobs[0], {}, None),
                 ({ORD: perfume}, {**ordinary, 'parent_job_id': 'g'}, {}, perfume)]
        for routes, j, cfg, expected in cases:
            self.assertEqual(resolve_route(routes, j, cfg), expected)

    def test_destination_refusals(self):
        j, cfg = first.current_job(self.store, JOB)
        self.assertEqual(desktop.destination(j, cfg), self.leaf)
        product = {'level': 'product', 'product_type': 'jewelry', 'id': 'leaf-id', 'parent_id': 'day-id', 'product_name': 'x'}
        for name, job_view in (('editorial route for an ordinary job', {**self.jobs[1], 'route': {**self.route, 'job': ORD}}),
                               ('jewellery route for the editorial job', {**j, 'route': product}),
                               ('binding mismatch', {**j, 'editorial_binding_sha256': '0' * 64}),
                               ('folder name', {**j, 'route': {**self.route, 'folder_name': LEAF + ' x'}})):
            with self.subTest(name):
                with self.assertRaises(ValueError):
                    desktop.destination(job_view, cfg)
        self.assertEqual(se.leaf_name(self.jobs[0]), LEAF)

    def test_obsolete_archive_keeps_bound_editorial_leaf(self):
        routes = {JOB: self.route, '2026-10-20': {'level': 'day', 'id': 'old-day'}}
        self.assertIn('leaf-id', current_route_ids(routes, self.jobs, {}))
        self.assertNotIn('leaf-id', current_route_ids(routes, self.jobs[1:], {}))

    def test_provisioning(self):
        import desktop_folder_provision as folders
        request = {'revision': folders.SOURCE_EDITORIAL_REVISION, 'basis': 'Root binds the r126 Bvlgari leaf', 'job': JOB,
                   'binding_sha256': self.bsha, 'source_file_id': FID, 'source_sha256': SRC, 'source_row': 104,
                   'brief_revision': 'b' * 64, 'parent_chain': self.chain[:4], 'folder_name': LEAF}
        with self.assertRaisesRegex(ValueError, 'Unowned source editorial folder collision'):
            folders.provision(self.root, self.cfg, request, id_reader=self.drive_id)
        self.leaf.rmdir()
        self.ids.pop(str(self.leaf))
        with self.assertRaisesRegex(ValueError, 'Requested leaf name differs'):
            folders.provision(self.root, self.cfg, {**request, 'folder_name': LEAF.replace('—', '-')}, id_reader=self.drive_id)
        self.assertEqual(folders.provision(self.root, self.cfg, request, dry_run=True, id_reader=self.drive_id)['status'], 'validated')
        self.assertFalse(self.leaf.exists())
        result = folders.provision(self.root, self.cfg, request, id_reader=self.drive_id)
        self.assertEqual(result['jobs'][JOB]['status'], 'awaiting_drive_identity')
        self.ids[str(self.leaf)] = 'new-leaf'
        result = folders.provision(self.root, self.cfg, request, id_reader=self.drive_id)
        self.assertEqual(result['jobs'][JOB]['route'], {'id': 'new-leaf', 'parent_id': 'day-id', 'level': 'source_editorial',
                                                        'job': JOB, 'binding_sha256': self.bsha, 'folder_name': LEAF})
        self.leaf.rmdir()
        with self.assertRaisesRegex(ValueError, 'disappeared'):
            folders.provision(self.root, self.cfg, request, id_reader=self.drive_id)
        self.rebind(slug='other-slug')
        with self.assertRaisesRegex(ValueError, 'binding changed'):
            folders.provision(self.root, self.cfg, request, id_reader=self.drive_id)


class NamingTests(unittest.TestCase):
    def test_editorial_name_and_existing_names(self):
        self.assertEqual(desktop.readable_filename({'role': 'editorial', 'export_profile': 'square', 'slug': 'buying-guide-key'}, '.png'),
                         '01-buying-guide-key - Square - 1x1.png')
        for bad in ({'role': 'editorial', 'export_profile': 'feed', 'slug': 'k'}, {'role': 'editorial', 'export_profile': 'square', 'slug': '../x'}):
            with self.assertRaises(ValueError):
                desktop.readable_filename(bad, '.png')
        self.assertEqual(desktop.readable_filename({'role': 'hero', 'export_profile': 'square'}, '.png'), '01-context - Square - 1x1.png')
        self.assertEqual(desktop.readable_filename({'role': 'detail', 'export_profile': 'feed'}, '.png'), '02-scent-studio - Portrait - 3x4.png')
        self.assertEqual(desktop.readable_filename({'role': 'video', 'export_profile': 'story'}, '.mp4'), '06-video - Story - 9x16.mp4')


if __name__ == '__main__':
    unittest.main()

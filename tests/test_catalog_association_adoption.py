import contextlib
import copy
import hashlib
import io
import json
import os
import shutil
import sys
import tempfile
import unittest
from datetime import datetime
from pathlib import Path
from unittest.mock import patch

from PIL import Image, ImageDraw

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import bottle_library as bl
import catalog_association_adoption as caa
import scent_categories as sc
import state_patch as sp

FID = 'file-current'
TAB = 'Posting Schedule Sep+Oct 26'
TOPIC = 'Seasons post. Summer: Brand Y Swim - 100ml; Winter: Brand Z Ani - 100ml; Spring: Brand X Bloom 100ml; Autumn: Brand A Amber 100ml.'
FRAGMENTS = {'x-bloom': 'Brand X Bloom 100ml', 'y-swim': 'Brand Y Swim - 100ml', 'z-ani': 'Brand Z Ani - 100ml', 'a-amber': 'Brand A Amber 100ml'}
NEW = ('x-bloom', 'y-swim', 'z-ani')
OLD = 'a-amber'
PARENT = '2026-10-16-evening'
W = 'outputs/w/'


def digest(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def dump(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(caa.serialize(value))


class AdoptionTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(); self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name).resolve()
        self.raw_row = ['2026-10-16T00:00:00', 'Friday', 'Evening', 'Quentin', TOPIC, 'Featured', 'Publish', 'Creative', 'YES', '7:30 PM', 'Sales', 'Planned']

    # ---- fixture ----
    def build(self, catalog_proposal=None, catalog=None, row=None, config=None, intake_proposal=None, evidence=None):
        root = self.root
        cfg = {'catalog': caa.SCENT_CATALOG, 'full_schedule_intake': caa.FULL_INTAKE, 'categories': {'floral': {}}}
        dump(root / 'config/workflow.json', {'source_file_id': FID, 'category_roundups': cfg, **(config or {})})
        import openpyxl
        book = openpyxl.Workbook(); sheet = book.active; sheet.title = TAB
        sheet.cell(1, 1, 'Date')
        cells = list(row or self.raw_row); cells[0] = datetime(2026, 10, 16)
        for i, value in enumerate(cells, 1):
            sheet.cell(88, i, value)
        workbook = root / 'outputs/snapshot.xlsx'; workbook.parent.mkdir(parents=True, exist_ok=True); book.save(workbook)
        # openpyxl stamps the save time into the file: a rebuild of the same row reuses the first bytes, so its hash is stable.
        saved = self.__dict__.setdefault('_workbooks', {}).setdefault(repr(cells), workbook.read_bytes())
        workbook.write_bytes(saved)
        source = {'workbook': {'path': 'outputs/snapshot.xlsx', 'sha256': digest(workbook)}, 'source_file_id': FID, 'source_tab': TAB,
                  'source_row': 88, 'source_cell': 'E88', 'assignment_cell': 'D88', 'raw_assignment': 'Quentin', 'job_id': PARENT,
                  'date': '2026-10-16', 'slot': 'evening', 'raw_product_topic': TOPIC, 'raw_row': self.raw_row, 'scope': 'four-product supplement'}
        ref = {k: v for k, v in source.items() if k != 'raw_row'}
        # Eligible existing bottle (must stay eligible) and the inactive existing entry.
        bottle = Image.new('RGBA', (300, 600)); ImageDraw.Draw(bottle).rectangle((80, 40, 220, 560), fill=(90, 60, 30, 255))
        (root / 'assets').mkdir(exist_ok=True); bottle.save(root / 'assets/bottle.png'); cut = digest(root / 'assets/bottle.png')
        ready = {'id': 'ready', 'active': True, 'brand': 'Ready', 'name': 'Bottle', 'subtitle': 'EDP', 'size': '50 ml', 'source_url': 'https://e/r',
                 'source_revision': 'r1', 'production_jobs': ['2026-10-01-morning'], 'categories': {'floral': {'source_url': 'https://e/r', 'rationale': 'fixture'}},
                 'cutout': {'path': 'assets/bottle.png', 'sha256': cut, 'source_reference_ids': ['r'], 'source_hashes': [cut], 'material_assessment_revision': 'm1',
                            'qa': {'sha256': cut, 'status': 'passed', 'observations': 'fixture', **dict.fromkeys(sc.CHECKS, True)}}}
        amber = {'id': OLD, 'presentation_key': OLD, 'active': False, 'brand': 'Brand A', 'name': 'Amber', 'subtitle': 'EDT', 'size': '100 ml',
                 'source_url': 'https://e/a', 'source_revision': 'r0', 'production_jobs': ['2026-10-07-morning--a-amber'], 'categories': {},
                 'cutout': {'status': 'candidate_hold'}, 'proposal_status': 'candidate_hold'}
        catalog_doc = {'revision': 8, 'products': [ready, amber]}
        if catalog: catalog(catalog_doc)
        dump(root / caa.SCENT_CATALOG, catalog_doc)
        intake_doc = {'schema_version': 1, 'checked_at': '2026-09-28T00:00:00+00:00', 'source': {'id': 'old'}, 'summary': {'n': 1},
                      'products': [{'intake_key': 'ready', 'resolved_product_id': 'ready', 'name': 'Bottle'}], 'missing_products': [],
                      'unresolved_source_entries': [], 'resolved_presentation_count': 1}
        dump(root / caa.FULL_INTAKE, intake_doc)
        new_products, supplement, presentations = [], [], []
        for slug, fragment in FRAGMENTS.items():
            job = f'{PARENT}--{slug}'
            original = root / f'data/references/{slug}.jpg'; original.parent.mkdir(parents=True, exist_ok=True); original.write_bytes(slug.encode() * 50)
            view = {'id': slug + '-front', 'path': f'data/references/{slug}.jpg', 'sha256': digest(original),
                    'source_url': 'https://brand.example/' + slug, 'original_media_url': 'https://brand.example/img/' + slug, 'creator': 'brand official'}
            binding = {'job': job, 'source_row': 86, 'source_file_id': 'file-old', 'parent_job_id': PARENT,
                       'product_selection': {'slug': slug, 'product': fragment, 'product_type': 'perfume'}}
            review = root / f'data/state/reviews/{job}.json'
            dump(review, {'product_name': fragment, 'source_binding': binding, 'assets': [{'production_candidate': True}]})
            review_ref = {'path': f'data/state/reviews/{job}.json', 'sha256': digest(review)}
            presentations.append({'id': slug, 'job': job, 'review': review_ref, 'authentic_views': [view]})
            supplement.append({'intake_key': slug, 'resolved_product_id': slug, 'existing_match_id': slug, 'status': 'source_identity_candidate_cutout_pending',
                               'brand': 'B', 'name': slug, 'subtitle': 'EDP', 'size': '100 ml', 'source_url': 'https://e/' + slug, 'source_revision': 's1',
                               'source_references': [{**ref, 'source_product_fragment': fragment}], 'historical_review': review_ref,
                               'historical_source_binding': binding, 'readiness': dict(caa.PENDING_READINESS), 'stock_status': 'not_verified',
                               'category_candidate': {'key': 'floral', 'status': 'factual_candidate_not_new_active_membership'}})
            if slug in NEW:
                new_products.append({'id': slug, 'presentation_key': slug, 'active': False, 'brand': 'B', 'name': slug, 'subtitle': 'EDP', 'size': '100 ml',
                                     'source_url': 'https://e/' + slug, 'source_revision': 's1', 'production_jobs': [job], 'categories': {},
                                     'proposal_status': 'candidate_hold', 'stock_status': 'not_verified', 'bottle_references': {'views': [dict(view)]},
                                     'identity_note': 'fixture', 'source_association_evidence': {'review': review_ref, 'current_source': {**ref, 'source_product_fragment': fragment}},
                                     'cutout': {'status': 'candidate_hold', 'release_ready': False, 'candidate_cutout_path': None,
                                                'source_reference_ids': [view['id']], 'source_hashes': [view['sha256']],
                                                'source_assets': [{'path': view['path'], 'sha256': view['sha256']}],
                                                'qa': {'status': 'not_performed_no_cutout'}, 'generation_attempts': 0}})
        pins = {'expected_catalog': {'path': caa.SCENT_CATALOG, 'sha256': digest(root / caa.SCENT_CATALOG)},
                'expected_intake': {'path': caa.FULL_INTAKE, 'sha256': digest(root / caa.FULL_INTAKE)}}
        cp = {'schema': caa.CATALOG_SCHEMA, **pins, 'source': source, 'new_products': new_products,
              'append_production_jobs': [{'product_id': OLD, 'expected_product_sha256': sc.digest(amber), 'jobs': [f'{PARENT}--{OLD}'], 'preserve_all_other_fields': True}],
              'preserve_existing_product_bytes_semantically': True, 'no_activation_or_asset_registration': True}
        ip = {'schema': caa.INTAKE_SCHEMA, 'expected_intake': pins['expected_intake'], 'current_source': source, 'append_products': supplement,
              'global_source_and_freshness_unchanged': True, 'four_pending_cutouts_explicit': True, 'no_full_sheet_refresh_claim': True}
        ev = {'schema': caa.EVIDENCE_SCHEMA, 'source': source, 'presentations': presentations}
        if catalog_proposal: catalog_proposal(cp)
        if intake_proposal: intake_proposal(ip)
        if evidence: evidence(ev)
        for name, value in (('catalog.json', cp), ('intake.json', ip), ('evidence.json', ev)):
            dump(root / W / name, value)
        self.args = ((W + 'catalog.json', digest(root / W / 'catalog.json')), (W + 'intake.json', digest(root / W / 'intake.json')),
                     (W + 'evidence.json', digest(root / W / 'evidence.json')), pins['expected_catalog']['sha256'], pins['expected_intake']['sha256'])
        pinner = patch.dict(caa.PINS, {'catalog_proposal': self.args[0][1], 'intake_proposal': self.args[1][1],
                                       'evidence': self.args[2][1], 'workbook': source['workbook']['sha256']})
        pinner.start(); self.addCleanup(pinner.stop)

    def run_adoption(self, apply=False):
        return caa.run(self.root, *self.args, apply=apply, basis='test adoption' if apply else '')

    def state_bytes(self):
        return {p: (self.root / p).read_bytes() for p in (caa.SCENT_CATALOG, caa.FULL_INTAKE)}

    def assert_holds(self, message, apply=True):
        before = self.state_bytes()
        with self.assertRaisesRegex(ValueError, message):
            self.run_adoption(apply=apply)
        self.assertEqual(self.state_bytes(), before)
        self.assertFalse((self.root / 'data/state/state-patches.jsonl').exists())
        self.assertFalse((self.root / caa.RECEIPTS).exists())

    # ---- behaviour ----
    def test_dry_run_proves_the_change_and_writes_nothing(self):
        self.build(); before = self.state_bytes()
        result = self.run_adoption()
        self.assertEqual((result['status'], result['state']), ('dry_run', 'fresh'))
        self.assertEqual(result['validation']['missing_before'], 4)
        self.assertEqual(result['validation']['missing_after'], 0)
        self.assertEqual(result['validation']['eligible_count'], 1)
        self.assertEqual(self.state_bytes(), before)
        self.assertFalse((self.root / caa.RECEIPTS).exists())

    def test_apply_is_additive_read_back_and_replays_exactly(self):
        self.build()
        catalog_before = json.loads((self.root / caa.SCENT_CATALOG).read_text())
        intake_before = json.loads((self.root / caa.FULL_INTAKE).read_text())
        result = self.run_adoption(apply=True)
        self.assertEqual((result['status'], result['writes']), ('adopted', [caa.SCENT_CATALOG, caa.FULL_INTAKE]))
        catalog = json.loads((self.root / caa.SCENT_CATALOG).read_text())
        self.assertEqual(catalog['revision'], catalog_before['revision'])
        self.assertEqual(catalog['products'][0], catalog_before['products'][0])
        amber = catalog['products'][1]
        self.assertEqual({**amber, 'production_jobs': amber['production_jobs'][:-1]}, catalog_before['products'][1])
        self.assertEqual(amber['production_jobs'][-1], f'{PARENT}--{OLD}')
        self.assertIs(amber['active'], False)
        self.assertEqual([p['id'] for p in catalog['products'][2:]], list(NEW))
        self.assertTrue(all(p['active'] is False and p['categories'] == {} for p in catalog['products'][2:]))
        intake = json.loads((self.root / caa.FULL_INTAKE).read_text())
        self.assertEqual({k: v for k, v in intake.items() if k != 'source_supplements'}, intake_before)
        self.assertEqual([p['intake_key'] for p in intake['source_supplements'][0]['products']], list(FRAGMENTS))
        self.assertEqual(bl.coverage(catalog, self.root), [])
        cfg = json.loads((self.root / 'config/workflow.json').read_text())['category_roundups']
        self.assertEqual([p['id'] for p in sc.inventory(catalog, cfg, self.root)[0]], ['ready'])
        receipt = json.loads((self.root / result['receipt']['path']).read_text())
        self.assertEqual(receipt['catalog']['after_sha256'], digest(self.root / caa.SCENT_CATALOG))
        self.assertEqual(receipt['intake']['after_sha256'], digest(self.root / caa.FULL_INTAKE))
        journal = (self.root / 'data/state/state-patches.jsonl').read_bytes(); after = self.state_bytes()
        receipt_bytes = (self.root / result['receipt']['path']).read_bytes()
        replay = self.run_adoption(apply=True)
        self.assertEqual((replay['status'], replay['writes'], replay['receipt']['status']), ('already_adopted', [], 'existing'))
        self.assertEqual(self.state_bytes(), after)
        self.assertEqual((self.root / 'data/state/state-patches.jsonl').read_bytes(), journal)
        self.assertEqual((self.root / result['receipt']['path']).read_bytes(), receipt_bytes)

    def test_interrupted_between_the_two_writes_resumes_exactly(self):
        self.build()
        real = sp.apply
        def crash(path, *a, **k):
            if Path(path).name == Path(caa.FULL_INTAKE).name:
                raise OSError('simulated crash before intake write')
            return real(path, *a, **k)
        with patch.object(sp, 'apply', crash), self.assertRaises(caa.AdoptionPartial) as caught:
            self.run_adoption(apply=True)
        self.assertEqual({k: v['state'] for k, v in caught.exception.documents.items() if k != 'receipt'},
                         {'catalog': 'adopted', 'intake': 'pinned'})
        self.assertNotEqual(digest(self.root / caa.SCENT_CATALOG), self.args[3])
        self.assertEqual(digest(self.root / caa.FULL_INTAKE), self.args[4])
        self.assertFalse((self.root / caa.RECEIPTS).exists())
        self.assertEqual(self.run_adoption()['state'], 'resume')
        result = self.run_adoption(apply=True)
        self.assertEqual((result['state'], result['writes']), ('resume', [caa.FULL_INTAKE]))
        self.assertEqual(result['receipt']['status'], 'written')

    def test_mixed_or_foreign_states_hold(self):
        self.build()
        self.run_adoption(apply=True)
        adopted_intake = (self.root / caa.FULL_INTAKE).read_bytes()
        backup = self.root / 'data/state/state-patch-backups/scent-category-catalog.json' / (self.args[3][:16] + '.json')
        (self.root / caa.SCENT_CATALOG).write_bytes(backup.read_bytes())  # catalog before, intake after
        with self.assertRaisesRegex(ValueError, 'mixed'):
            self.run_adoption(apply=True)
        shutil.rmtree(self.root / caa.RECEIPTS)  # a receipt beside pinned documents would hold (see below)
        self.build()  # fresh fixture, then an unrelated edit on top of an adopted catalog
        self.run_adoption(apply=True)
        catalog = json.loads((self.root / caa.SCENT_CATALOG).read_text()); catalog['products'][2]['identity_note'] = 'edited'
        dump(self.root / caa.SCENT_CATALOG, catalog)
        with self.assertRaisesRegex(ValueError, 'mixed'):
            self.run_adoption(apply=True)
        self.assertEqual((self.root / caa.FULL_INTAKE).read_bytes(), adopted_intake)

    def test_changed_document_or_proposal_pins_hold(self):
        self.build(); self.args = (self.args[0], self.args[1], self.args[2], '0' * 64, self.args[4])
        self.assert_holds('Expected catalog/intake pins')
        self.build()
        catalog = json.loads((self.root / caa.SCENT_CATALOG).read_text()); catalog['products'][0]['name'] = 'Other'
        dump(self.root / caa.SCENT_CATALOG, catalog)
        self.assert_holds('mixed or unrelated')
        self.build(); (self.root / W / 'evidence.json').write_text('{}')
        self.assert_holds('evidence changed')
        self.build(); self.args = ((self.args[0][0], '1' * 64), *self.args[1:])
        self.assert_holds('not the reviewed proposal')

    def test_changed_review_original_or_workbook_holds(self):
        self.build(); (self.root / 'data/references/y-swim.jpg').write_bytes(b'altered')
        self.assert_holds('original changed')
        self.build(); review = self.root / f'data/state/reviews/{PARENT}--z-ani.json'
        review.write_text(review.read_text().replace('Brand Z', 'Brand Q'))
        self.assert_holds('review changed')
        self.build(); (self.root / 'outputs/snapshot.xlsx').write_bytes(b'not a workbook')
        self.assert_holds('Workbook snapshot changed')

    def test_wrong_assignee_cell_or_source_file_holds(self):
        row = list(self.raw_row); row[3] = 'Simon'; self.raw_row = row
        self.build()
        self.assert_holds('not assigned to Quentin')
        self.raw_row[3] = 'Quentin'; self.build(row=[*self.raw_row[:4], TOPIC + ' edited', *self.raw_row[5:]])
        self.assert_holds('differs from the pinned raw row')
        self.build(config={'source_file_id': 'another-file'})
        self.assert_holds('configured workbook')
        self.build(catalog_proposal=lambda cp: cp['source'].update(assignment_cell='C88'),
                   intake_proposal=lambda ip: ip['current_source'].update(assignment_cell='C88'))
        self.assert_holds('D/E of the pinned row')

    def test_active_category_or_cutout_claims_hold(self):
        for mutate, message in ((lambda p: p.update(active=True), 'active:false'),
                                (lambda p: p.update(categories={'floral': {'source_url': 'x', 'rationale': 'y'}}), 'category'),
                                (lambda p: p['cutout'].update(path='assets/bottle.png'), 'cutout path'),
                                (lambda p: p['cutout'].update(qa={'status': 'passed'}), 'cutout path'),
                                (lambda p: p.update(extra=True), 'unexpected')):
            self.build(catalog_proposal=lambda cp: mutate(cp['new_products'][0]))
            self.assert_holds(message)
        self.build(intake_proposal=lambda ip: ip['append_products'][0]['readiness'].update(active=True))
        self.assert_holds('cutout-pending')

    def test_existing_entry_changes_and_duplicate_associations_hold(self):
        self.build(catalog_proposal=lambda cp: cp['append_production_jobs'][0].update(expected_product_sha256='2' * 64))
        self.assert_holds('changed since the proposal')
        self.build(catalog=lambda c: c['products'][0]['production_jobs'].append(f'{PARENT}--x-bloom'))
        self.assert_holds('already associated')
        self.build(catalog=lambda c: c['products'][1]['production_jobs'].append(f'{PARENT}--{OLD}'))
        self.assert_holds('already associated with a-amber')
        self.build(catalog_proposal=lambda cp: cp['new_products'][0].update(id='ready', presentation_key='ready'))
        self.assert_holds('Exactly four distinct presentations')
        self.build(catalog=lambda c: c['products'].append({'id': 'alias', 'presentation_key': 'y-swim', 'active': False, 'categories': {}, 'cutout': {}}))
        self.assert_holds('Exact presentation already exists')

    def test_append_catalog_never_replaces_an_existing_id(self):
        self.build()
        current = json.loads((self.root / caa.SCENT_CATALOG).read_text())
        op = json.loads((self.root / W / 'catalog.json').read_text())
        clash = copy.deepcopy(op['new_products'][0]); clash.update(id='ready', presentation_key='ready')
        with self.assertRaisesRegex(ValueError, 'Catalog id already exists: ready'):
            caa.append_catalog(current, {'adoption_id': 'a', 'new_products': [clash], 'append_production_jobs': []})

    def test_state_patch_admits_only_the_additive_operations(self):
        self.build(); path = self.root / caa.SCENT_CATALOG; pin = self.args[3]
        with self.assertRaisesRegex(ValueError, 'accepts only'):
            sp.apply(path, 'orchestrator', {'set': {'products': []}}, self.root, expect_sha256=pin, basis='x')
        with self.assertRaisesRegex(ValueError, 'accepts only'):
            sp.apply(path, 'orchestrator', {'replace_document': {'products': []}}, self.root, expect_sha256=pin, basis='x')
        with self.assertRaisesRegex(ValueError, 'Only the orchestrator'):
            sp.apply(path, 'product-intake', {'append_catalog_associations': {}}, self.root, expect_sha256=pin, basis='x')
        with self.assertRaisesRegex(ValueError, 'expected SHA-256'):
            sp.apply(path, 'orchestrator', {'append_catalog_associations': {}}, self.root, basis='x')
        with self.assertRaisesRegex(ValueError, 'accepts only'):
            sp.apply(self.root / caa.FULL_INTAKE, 'orchestrator', {'append_catalog_associations': {}}, self.root, expect_sha256=self.args[4], basis='x')
        self.assertEqual(digest(path), pin)

    def test_coverage_checks_supplement_products(self):
        intake = {'products': [], 'source_supplements': [{'products': [{'intake_key': 'k', 'resolved_product_id': 'k', 'name': 'K'}]}]}
        self.assertEqual([m['job'] for m in bl.coverage({'products': []}, self.root, intake=intake)], ['intake:k'])
        self.assertEqual(bl.coverage({'products': [{'id': 'k'}]}, self.root, intake=intake), [])

    # ---- R2: truthful partial writes ----
    def journal_bytes(self):
        path = self.root / 'data/state/state-patches.jsonl'
        return path.read_bytes() if path.exists() else b''

    def cli(self, command='apply'):
        argv = ['catalog_association_adoption.py', command, '--root', str(self.root),
                '--catalog-proposal', self.args[0][0], '--catalog-proposal-sha256', self.args[0][1],
                '--intake-proposal', self.args[1][0], '--intake-proposal-sha256', self.args[1][1],
                '--evidence', self.args[2][0], '--evidence-sha256', self.args[2][1],
                '--expect-catalog-sha256', self.args[3], '--expect-intake-sha256', self.args[4], '--basis', 'test adoption']
        out = io.StringIO()
        with patch.object(sys, 'argv', argv), contextlib.redirect_stdout(out):
            try:
                caa.main(); code = 0
            except SystemExit as exc:
                code = exc.code
        return code, json.loads(out.getvalue())

    def test_failure_after_the_first_write_reports_partial_then_recovers_idempotently(self):
        self.build()
        real = sp.apply
        def fail_second(path, *a, **k):
            if Path(path).name == Path(caa.FULL_INTAKE).name:
                raise ValueError('injected failure on the second state_patch.apply')
            return real(path, *a, **k)
        with patch.object(sp, 'apply', fail_second):
            code, out = self.cli()
        self.assertEqual((code, out['status']), (3, 'partial'))
        self.assertEqual(out['documents']['catalog']['state'], 'adopted')
        self.assertEqual(out['documents']['intake']['state'], 'pinned')
        self.assertFalse(out['documents']['receipt']['present'])
        self.assertIn('injected failure', out['reason'])
        self.assertEqual(self.run_adoption()['state'], 'resume')
        code, out = self.cli()
        self.assertEqual((code, out['status'], out['writes'], out['receipt']['status']), (0, 'adopted', [caa.FULL_INTAKE], 'written'))
        after, journal = self.state_bytes(), self.journal_bytes()
        receipt = (self.root / out['receipt']['path']).read_bytes()
        code, out = self.cli()
        self.assertEqual((code, out['status'], out['writes'], out['receipt']['status']), (0, 'already_adopted', [], 'existing'))
        self.assertEqual((self.state_bytes(), self.journal_bytes(), (self.root / out['receipt']['path']).read_bytes()), (after, journal, receipt))

    def test_failure_before_the_first_replace_holds_with_nothing_changed(self):
        self.build(); before = self.state_bytes()
        def refuse(path, *a, **k):
            raise ValueError('State changed since the patch was prepared; re-read and rebuild it')
        with patch.object(sp, 'apply', refuse):
            code, out = self.cli()
        self.assertEqual((code, out['status'], out['documents_changed_by_this_run']), (2, 'held', False))
        self.assertIn('no document or receipt changed', out['reason'])
        self.assertEqual(self.state_bytes(), before)
        self.assertFalse((self.root / caa.RECEIPTS).exists())

    def test_receipt_failure_after_both_writes_is_partial_and_rerun_writes_it(self):
        self.build()
        with patch.object(caa.os, 'link', side_effect=OSError('injected receipt failure')):
            code, out = self.cli()
        self.assertEqual((code, out['status']), (3, 'partial'))
        self.assertEqual((out['documents']['catalog']['state'], out['documents']['intake']['state']), ('adopted', 'adopted'))
        self.assertFalse(out['documents']['receipt']['present'])
        journal = self.journal_bytes()
        code, out = self.cli()
        self.assertEqual((code, out['status'], out['writes'], out['receipt']['status']), (0, 'already_adopted', [], 'written'))
        self.assertEqual(self.journal_bytes(), journal)

    # ---- R2: the receipt path is never followed or aliased ----
    def test_symlinked_or_aliased_receipt_is_never_replayed(self):
        self.build()
        path = self.root / self.run_adoption(apply=True)['receipt']['path']
        moved = path.parent / 'mutable-receipt.json'
        os.replace(path, moved); os.symlink(moved.name, path)
        state, journal = self.state_bytes(), self.journal_bytes()
        for apply in (True, False):
            with self.assertRaisesRegex(ValueError, 'symlinked path'):
                self.run_adoption(apply=apply)
        code, out = self.cli()
        self.assertEqual((code, out['status']), (2, 'held'))
        path.unlink(); os.link(moved, path)  # hard-link alias of a mutable copy
        with self.assertRaisesRegex(ValueError, 'single-link regular file'):
            self.run_adoption(apply=True)
        path.unlink(); path.mkdir()
        with self.assertRaisesRegex(ValueError, 'single-link regular file'):
            self.run_adoption(apply=True)
        self.assertEqual((self.state_bytes(), self.journal_bytes()), (state, journal))

    def test_dangling_receipt_symlink_holds_before_any_write(self):
        self.build(); before = self.state_bytes()
        receipt = self.root / f'{caa.RECEIPTS}/{self.run_adoption()["adoption_id"]}.json'
        receipt.parent.mkdir(parents=True); os.symlink('nowhere.json', receipt)
        for apply in (False, True):
            with self.assertRaisesRegex(ValueError, 'symlinked path'):
                self.run_adoption(apply=apply)
        self.assertEqual(self.state_bytes(), before)
        self.assertEqual(self.journal_bytes(), b'')
        self.assertTrue(receipt.is_symlink() and not receipt.exists())

    def test_receipt_without_adopted_documents_holds(self):
        self.build()
        result = self.run_adoption(apply=True)
        receipt = (self.root / result['receipt']['path']).read_bytes()
        self.build()  # pinned documents again, stale receipt left behind
        path = self.root / result['receipt']['path']; path.parent.mkdir(parents=True, exist_ok=True); path.write_bytes(receipt)
        before = self.state_bytes()
        with self.assertRaisesRegex(ValueError, 'A receipt exists but the documents are fresh'):
            self.run_adoption(apply=True)
        self.assertEqual(self.state_bytes(), before)

    # ---- R2: attribution ----
    def test_forum_media_attributed_to_the_brand_holds(self):
        def forum(doc, views):
            view = views(doc)
            view.update(source_url='https://www.reddit.com/r/fragrancedeals/comments/x/', original_media_url='https://i.postimg.cc/x.jpg')
        self.build(catalog_proposal=lambda cp: forum(cp, lambda d: d['new_products'][1]['bottle_references']['views'][0]),
                   evidence=lambda ev: forum(ev, lambda d: next(p for p in d['presentations'] if p['id'] == 'y-swim')['authentic_views'][0]))
        self.assert_holds('forum/seller media but is attributed to the brand')
        self.build(catalog_proposal=lambda cp: cp['new_products'][1]['bottle_references']['views'][0].update(creator='unknown photographer (forum)'))
        self.assert_holds('differs from the evidence')
        unknown = 'unknown photographer (forum/seller media); not brand official'
        def corrected(doc, views):
            forum(doc, views); views(doc).update(creator=unknown)
        self.build(catalog_proposal=lambda cp: corrected(cp, lambda d: d['new_products'][1]['bottle_references']['views'][0]),
                   evidence=lambda ev: corrected(ev, lambda d: next(p for p in d['presentations'] if p['id'] == 'y-swim')['authentic_views'][0]))
        self.assertEqual(self.run_adoption()['state'], 'fresh')


if __name__ == '__main__':
    unittest.main()

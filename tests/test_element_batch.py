import copy
from datetime import datetime
import json
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import bottle_library as bl
import category_delivery as cd
import scent_categories as sc
import test_scent_categories as fixtures
from PIL import Image


class ElementBatchTests(unittest.TestCase):
    def setUp(self):
        fixtures.CatalogTests.setUp(self)
        self.now = datetime.fromisoformat('2026-09-29T11:00:00+07:00')
        self.products = []
        for i in range(16):
            product = copy.deepcopy(self.product)
            product.update(id=str(i), name='Sample '+str(i))
            for element in sc.ELEMENT_IDS:
                product['categories'][element] = {'source_url':'https://example.com/exact-product',
                        'rationale':'Synthetic editorial-fit fixture', 'basis':'editorial_fit'}
            self.products.append(product)
        for i, element in enumerate(sc.ELEMENT_IDS):
            path = self.root / f'assets/art-{i}.png'
            Image.new('RGB', (600, 600), (40*i, 50, 100)).save(path)
            self.cfg['categories'][element].update(kind='five_elements',
                    question='Mùi hương nào phù hợp với bản mệnh của bạn?', center_mode='single_photo',
                    mood_images=[{'path':str(path.relative_to(self.root)), 'sha256':sc.sha(path),
                        'usage_status':'owned', 'source_url':'fixture', 'fit_rationale':'Synthetic theme-art fixture'}])
        self.catalog = {'products':self.products}
        sc.write_json(self.root / 'config/workflow.json', {'category_roundups':self.cfg})
        sc.write_json(self.root / self.cfg['catalog'], self.catalog)
        sc.write_json(self.root / self.cfg['ledger'], {'plans':[]})
        review_path = self.root / 'tmp/full-sheet-review.json'
        sc.write_json(review_path, {'scope':'all_google_sheet_products', 'source_url':'https://example.com/sheet',
                'candidates':[{'product_id':product['id']} for product in self.products]})
        self.spec = {'type':'explicit_five_element_library_batch', 'purpose':'library_use_only',
                'batch_id':'five-elements-2026-09-29', 'source_scope':'all_google_sheet_products',
                'candidate_review':{'path':str(review_path.relative_to(self.root)), 'sha256':sc.sha(review_path)},
                'selections':{element:[str(i) for i in range(8)] for element in sc.ELEMENT_IDS},
                'release_at':'2026-09-29T10:00:00+07:00', 'release_deadline':'2026-10-01T10:00:00+07:00',
                'authorization':{'id':sc.ELEMENT_BATCH_AUTHORIZATION, 'source':'Quentin explicit current chat',
                    'instruction':'Create five real element layouts from all Sheet perfumes and upload them automatically after QA.',
                    'early_upload':True, 'scope':list(sc.ELEMENT_IDS)}}
        self.live = {'status':'checked', 'issues':[], 'missing_catalog_jobs':[],
                'files':[{'product_id':product['id'], 'status':'current'} for product in self.products]}

    def create(self, spec=None, live=None):
        with patch.object(bl, 'planning_inventory', return_value=live or self.live):
            return sc.create_element_batch(spec or self.spec, self.root, self.now)

    def test_exact_five_plans_are_atomic_idempotent_and_not_scheduled(self):
        result = self.create()
        self.assertEqual(result['status'], 'planned')
        self.assertEqual(len(result['plans']), 5)
        cfg, catalog, ledger = sc.load(self.root)
        for plan in result['plans']:
            self.assertNotIn('posting_date', plan)
            self.assertEqual(plan['posting_date_status'], 'not_scheduled')
            self.assertEqual(plan['created_on'], '2026-09-29')
            self.assertEqual(plan['cadence_scope'], sc.ELEMENT_BATCH_CADENCE)
            self.assertEqual(len(sc.current_products(plan, catalog, cfg, self.root)), 8)
            cd.checked_batch_release(plan, ledger, catalog, cfg, self.root, self.live)
            self.assertTrue(cd.roundup_filename(plan, {'profile':'square'}, cfg).startswith('2026-09-29 - '))
        self.assertEqual(self.create()['status'], 'existing')
        self.assertEqual(len(sc.load(self.root)[2]['plans']), 5)
        changed = copy.deepcopy(self.spec); changed['batch_id'] = 'another-batch'
        with self.assertRaisesRegex(ValueError, 'already has a persisted batch'):self.create(changed)

    def test_wrong_scope_duplicates_missing_authorization_and_unbounded_window_reject(self):
        variants = []
        bad = copy.deepcopy(self.spec); bad['selections'].pop(sc.ELEMENT_IDS[0]); variants.append(bad)
        bad = copy.deepcopy(self.spec); bad['selections']['sweet'] = list(range(8)); variants.append(bad)
        bad = copy.deepcopy(self.spec); bad['selections'][sc.ELEMENT_IDS[0]][1] = '0'; variants.append(bad)
        bad = copy.deepcopy(self.spec); bad['authorization']['early_upload'] = False; variants.append(bad)
        bad = copy.deepcopy(self.spec); bad['authorization']['id'] = 'general-autoproduction'; variants.append(bad)
        bad = copy.deepcopy(self.spec); bad['release_deadline'] = '2026-11-01T10:00:00+07:00'; variants.append(bad)
        bad = copy.deepcopy(self.spec); bad['source_scope'] = 'currently_available_cutouts'; variants.append(bad)
        bad = copy.deepcopy(self.spec); bad['posting_date'] = '2026-10-01'; variants.append(bad)
        for bad in variants:
            with self.subTest(spec=bad), self.assertRaises(ValueError):self.create(bad)
        self.assertEqual(sc.load(self.root)[2]['plans'], [])

    def test_missing_sourced_fit_or_duplicate_perfume_sizes_cannot_fill_batch(self):
        bad = copy.deepcopy(self.catalog); bad['products'][0]['categories'].pop(sc.ELEMENT_IDS[0])
        sc.write_json(self.root / self.cfg['catalog'], bad)
        with self.assertRaisesRegex(ValueError, 'sourced editorial-fit'):self.create()
        bad = copy.deepcopy(self.catalog); bad['products'][1].update(name=bad['products'][0]['name'], size='50 ml')
        sc.write_json(self.root / self.cfg['catalog'], bad)
        with self.assertRaisesRegex(ValueError, 'bottle sizes'):self.create()
        self.assertEqual(sc.load(self.root)[2]['plans'], [])

    def test_missing_unselected_sheet_jobs_and_uncertain_drive_inventory_hold(self):
        variants = []
        missing = copy.deepcopy(self.live); missing['missing_catalog_jobs'] = [{'job':'future-unselected'}]; variants.append(missing)
        uncertain = copy.deepcopy(self.live); uncertain['issues'] = [{'name':'unknown.png'}]; variants.append(uncertain)
        stale = copy.deepcopy(self.live); stale['files'][0]['status'] = 'awaiting_current_revision'; variants.append(stale)
        unselected = copy.deepcopy(self.live); unselected['files'][-1]['status'] = 'awaiting_current_revision'; variants.append(unselected)
        failed = copy.deepcopy(self.live); failed['status'] = 'read_failed_last_good_preserved'; variants.append(failed)
        for live in variants:
            with self.subTest(live=live):
                self.assertEqual(self.create(live=live)['status'], 'waiting_for_library_reconciliation')
                self.assertEqual(sc.load(self.root)[2]['plans'], [])

    def test_unselected_sheet_cutouts_need_current_visual_qa_too(self):
        bad = copy.deepcopy(self.catalog)
        bad['products'][-1]['cutout']['qa']['label_fidelity'] = False
        sc.write_json(self.root / self.cfg['catalog'], bad)
        self.assertEqual(self.create()['status'], 'waiting_for_all_sheet_bottles')
        self.assertEqual(sc.load(self.root)[2]['plans'], [])
        sc.write_json(self.root / self.cfg['catalog'], self.catalog)
        plan = self.create()['plans'][0]
        cfg, _, ledger = sc.load(self.root)
        with self.assertRaisesRegex(ValueError, 'Full-sheet'):
            cd.checked_batch_release(plan, ledger, bad, cfg, self.root, self.live)

    def test_review_selection_or_early_authorization_changes_hold_delivery(self):
        plan = self.create()['plans'][0]
        cfg, catalog, ledger = sc.load(self.root)
        changed = copy.deepcopy(plan); changed['early_release_authorization']['scope'] = 'all future collections'
        with self.assertRaisesRegex(ValueError, 'authorization changed'):cd.checked_batch_release(changed, ledger, catalog, cfg, self.root, self.live)
        changed = copy.deepcopy(ledger); changed['plans'][1]['product_ids'][0] = '8'
        with self.assertRaisesRegex(ValueError, 'selection'):cd.checked_batch_release(plan, changed, catalog, cfg, self.root, self.live)
        missing = copy.deepcopy(self.live); missing['missing_catalog_jobs'] = [{'job':'new-future-job'}]
        with self.assertRaisesRegex(ValueError, 'Full-sheet'):cd.checked_batch_release(plan, ledger, catalog, cfg, self.root, missing)
        (self.root / self.spec['candidate_review']['path']).write_text('{}')
        with self.assertRaisesRegex(ValueError, 'evidence changed'):cd.checked_batch_release(plan, ledger, catalog, cfg, self.root, self.live)

    def test_weekly_default_stays_one_plan_and_batch_exposure_remains_global(self):
        self.create()
        with patch.object(bl, 'planning_inventory', return_value=self.live):
            weekly = sc.create_plan('2026-10-02', self.root)
            again = sc.create_plan('2026-10-03', self.root)
        self.assertEqual(weekly['id'], again['id'])
        self.assertEqual(weekly['cadence_scope'], 'weekly')
        self.assertEqual(set(weekly['product_ids']), {str(i) for i in range(8,16)})
        self.assertEqual(len(sc.load(self.root)[2]['plans']), 6)

    def test_early_release_keeps_exact_file_qa_and_counts_only_actual_handoff_once(self):
        self.create()
        cfg, catalog, ledger = sc.load(self.root); plan = ledger['plans'][0]
        products = sc.current_products(plan, catalog, cfg, self.root)
        plan.update(sc.render(plan, products, cfg, self.root))
        self.assertTrue(cd.release_window_ready(plan, self.now))
        with self.assertRaisesRegex(ValueError, 'visual QA'):cd.family_ready(plan, catalog, cfg, self.root)
        plan['qa'] = {'status':'passed', 'observations':'Synthetic fixture only',
                'binding':sc.digest({'catalog':plan['catalog_binding'], 'exports':plan['exports'], 'logo':plan['logo_sha256'],
                                    'moods':plan['mood_binding'], 'design':plan['design_binding']}),
                **dict.fromkeys(('all_formats_inspected', 'labels_readable', 'whole_bottles', 'glass_and_edges', 'logo_contrast', 'mood_fit'), True)}
        sc.write_json(self.root / cfg['ledger'], ledger)
        store = type('Store', (), {'root':self.root})()
        drive = self.root / 'fake-drive'; drive.mkdir()
        def folder(store, parent, parent_id, name, dry_run):
            path = Path(parent) / name; path.mkdir(exist_ok=True)
            return path, 'folder-id'
        def file_plan(store, job, slot, source, destination, parent_id, name, binding):
            return {'signature':binding, 'source':str(source), 'parent_id':parent_id} if slot.startswith('roundup:') else None
        with patch.object(cd, 'enabled', return_value=True), patch.object(cd.desktop, 'config_paths', return_value=(drive, None)), \
                patch.object(cd.celebrity_library, 'ensure_folder', side_effect=folder), patch.object(cd, 'sync_examples', return_value={}), \
                patch('brand_logos.sync', return_value={}), patch.object(bl, 'drive_inventory', return_value=self.live), \
                patch.object(bl, 'planning_inventory', return_value=self.live), patch.object(cd, 'plan_file', side_effect=file_plan), \
                patch.object(cd, 'notify'), patch.object(cd.desktop, 'drive_id', return_value='folder-id'), \
                patch.object(cd.desktop, 'write_file') as write, patch.object(cd, 'datetime') as clock:
            clock.now.return_value = self.now; clock.fromisoformat.side_effect = datetime.fromisoformat
            result = cd.sync(store, {'category_roundups':{'enabled':True}})
            self.assertEqual(result['roundups'][plan['id']]['status'], 'handed_to_drive')
            self.assertEqual(write.call_count, 1)
            cd.sync(store, {'category_roundups':{'enabled':True}})
            self.assertEqual(write.call_count, 1)
        saved = sc.load(self.root)[2]['plans']
        self.assertEqual(saved[0]['counted_product_ids'], plan['product_ids'])
        self.assertEqual(sum(p['status'] == 'released' for p in saved), 1)
        self.assertTrue(all('counted_product_ids' not in p for p in saved[1:]))
        path = self.root / plan['exports'][0]['path']; path.write_bytes(b'changed')
        with self.assertRaises(ValueError):cd.family_ready(plan, catalog, cfg, self.root)


if __name__ == '__main__':unittest.main()

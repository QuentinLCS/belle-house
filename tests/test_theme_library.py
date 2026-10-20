"""theme-library-r1: exact-byte Theme Collections copies of delivered thematic carousels."""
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
import desktop_delivery as desktop  # noqa: E402
import drive_delivery as dd  # noqa: E402
import theme_layouts  # noqa: E402
import theme_library as tl  # noqa: E402
from dashboard import Store  # noqa: E402

JOB = '2026-10-27-evening'
BINDING_SHA = 'b' * 64
CHAIN_NAMES = ['Facebook Posts', '2026-10 - October 2026', '26-10-2026 to 01-11-2026', '02 - Tuesday 27-10-2026',
               '03 - Evening - Pick your Halloween personality. - 27-10-2026']
TID = lambda index: sha(b'orig-%d' % index)
MEMBERS = [('cover', 'cover'), ('the-sweet-one', 'persona')]


def png(seed, size=(1080, 1350)):
    import io
    from PIL import Image
    out = io.BytesIO()
    Image.new('RGB', size, (seed * 40 % 256, 20, 90)).save(out, 'PNG')
    return out.getvalue()


def sha(data):
    return hashlib.sha256(data).hexdigest()


class FakeDrive:
    """Drive IDs by path; new paths get a deterministic ID, explicit overrides model moves or replacements."""

    def __init__(self, root, workbook, workbook_id):
        self.ids = {str(root): dd.ROOT_ID, str(workbook): workbook_id}

    def __call__(self, path):
        path = Path(path)
        if not path.exists():
            raise OSError('Google Drive file identity unavailable: ' + str(path))
        return self.ids.setdefault(str(path), 'id-' + sha(str(path).encode())[:16])


class Harness(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        (self.root / 'config').mkdir()
        shutil.copy(REPO / 'config/theme-layouts.json', self.root / 'config/theme-layouts.json')
        (self.root / 'data/state').mkdir(parents=True)
        (self.root / 'data/queue.json').write_text(json.dumps({'jobs': []}))
        self.account = self.root / ('GoogleDrive-' + dd.EMAIL)
        self.delivery = self.account / 'Graphic Designs'
        self.delivery.mkdir(parents=True)
        self.workbook = self.account / 'wb.xlsm'
        self.workbook.write_bytes(b'wb')
        self.ledger = self.root / 'data/state/category-roundups.json'
        self.ledger.write_text(json.dumps({'plans': [], 'appearances': {'x': 1}}))
        (self.root / 'data/state/scent-category-catalog.json').write_text(json.dumps({'products': []}))
        self.cfg = {
            'automatic_upload_enabled': True, 'source_file_id': 'wb-id',
            'desktop_delivery': {'enabled': True, 'account_root': str(self.account), 'delivery_root': str(self.delivery),
                                 'source_workbook': str(self.workbook), 'verified_chains': {}},
            'category_roundups': {'enabled': True, 'roundup_folder': 'Theme Collections', 'library_folder': 'Perfume Bottles',
                                  'catalog': 'data/state/scent-category-catalog.json', 'ledger': 'data/state/category-roundups.json',
                                  'default_layout': 'split_list',
                                  'categories': {'sweet': {'label': 'Sweet', 'question': 'Bạn muốn tỏa hương như thế nào?'}},
                                  'theme_library': {'enabled': True, 'revision': tl.REVISION, 'manifest': 'data/state/theme-library.json',
                                                    'authorization_basis': 'Quentin test instruction'}},
            'production_scope': {'carousels': {JOB: {'kind': 'source_product_carousel', 'slug': 'halloween-personality',
                                                     'members': [{'id': i, 'kind': k} for i, k in MEMBERS]}}},
        }
        self.fake = FakeDrive(self.delivery, self.workbook, 'wb-id')
        self.patches = [patch.object(desktop, 'drive_id', self.fake), patch.object(tl, 'notify'),
                        patch('production_scope.require_carousel', side_effect=lambda *a, **k: {'binding_sha256': BINDING_SHA})]
        for p in self.patches:
            p.start()
        self.addCleanup(lambda: [p.stop() for p in self.patches])
        self.store = Store(root=self.root)
        with self.store.connect() as c:
            desktop.init(c)
        self.leaf = self.delivery
        chain = []
        for name in CHAIN_NAMES:
            self.leaf = self.leaf / name
            self.leaf.mkdir()
            chain.append({'name': name, 'id': self.fake(self.leaf)})
        self.cfg['desktop_delivery']['verified_chains'][JOB] = chain
        self.write_cfg()
        self.originals = {}
        auth = self.pin_json('docs/first-try-delivery-authorization.json', {'authorization': 'test'})
        exports, bodies = [], []
        for index, (member_id, _) in enumerate(MEMBERS, 1):
            data = png(index)
            name = f'0{index}-{member_id} - Portrait - 4x5.png'
            (self.leaf / name).write_bytes(data)
            master = sha(b'master' + member_id.encode())
            chain_pin = self.pin_json(f'outputs/c/{member_id}/chain.json', {'job': JOB, 'member_id': member_id, 'binding_sha256': BINDING_SHA,
                                                                            'master': {'sha256': master}})
            render_pin = self.pin_json(f'outputs/c/{member_id}/render.json', {'chain': chain_pin, 'output_sha256': sha(data), 'master_sha256': master,
                                                                              'member_id': member_id, 'job': JOB, 'binding_sha256': BINDING_SHA})
            marker = {'binding_sha256': BINDING_SHA, 'carousel_chain': chain_pin, 'member_id': member_id, 'render_receipt': render_pin,
                      'revision': 'source-product-carousel-r1'}
            exports.append({'job': JOB, 'sha256': sha(data), 'role': 'carousel-%02d' % index, 'source_carousel': marker,
                            'quality_pass_claimed': False})
            bodies.append((index, member_id, name, data, marker))
        manifest_pin = self.pin_json('data/state/weekly-delivery-events/exec.manifest.json', {'authorization': auth, 'exports': exports})
        with self.store.connect() as c:
            for index, member_id, name, data, marker in bodies:
                slot = 'carousel-%02d:carousel-4x5' % index
                body = {'job': JOB, 'slot': slot, 'sha256': sha(data), 'destination': str(self.leaf / name), 'destination_name': name,
                        'parent_id': self.fake(self.leaf), 'remote_id': self.fake(self.leaf / name), 'bytes': len(data),
                        'first_try_delivery': {'revision': 'first-try-delivery-manifest-r1', 'manifest': manifest_pin, 'authorization': auth},
                        'source_carousel': marker, 'quality_pass_claimed': False,
                        'known_defects': [f'Heading overlaps bottle on {member_id}', 'Wordmark small at 360']}
                tid = TID(index)
                c.execute('INSERT INTO desktop_transfers VALUES(?,?,?,?,?,?,?,?)', (tid, JOB, slot, sha(data), 'sig', 'cloud_verified', json.dumps(body), 'now'))
                c.execute('INSERT INTO desktop_slots VALUES(?,?,?)', (JOB, slot, tid))
                self.originals[index] = (self.leaf / name, data, body)
        spec = [{'id': '2026-10-27-halloween-personality', 'job': JOB, 'layout': 'atmospheric-scene-carousel-r1', 'edition': 'e1',
                 'subject': {'kind': 'persona', 'id': 'halloween-personality'}, 'folder': 'Pick Your Halloween Personality'}]
        self.manifest = tl.propose(self.store, self.cfg, spec)
        self.write_manifest(self.manifest)

    # -- helpers -----------------------------------------------------------------------------
    def pin_json(self, rel, value):
        path = self.root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        data = json.dumps(value).encode()
        path.write_bytes(data)
        return {'path': rel, 'sha256': sha(data)}

    def write_cfg(self):
        (self.root / 'config/workflow.json').write_text(json.dumps(self.cfg))

    def write_manifest(self, manifest):
        (self.root / 'data/state/theme-library.json').write_text(json.dumps(manifest))

    def series_dir(self):
        return self.delivery / 'Theme Collections' / 'Pick Your Halloween Personality'

    def library_rows(self):
        with self.store.connect() as c:
            return [dict(r) for r in c.execute("SELECT * FROM desktop_transfers WHERE job LIKE 'theme-library:%' ORDER BY slot")]

    def original_rows(self):
        with self.store.connect() as c:
            return [tuple(r) for r in c.execute("SELECT * FROM desktop_transfers WHERE job=? ORDER BY id", (JOB,))]

    def held(self, result):
        return result['series']['2026-10-27-halloween-personality']


class ThemeLayoutCatalogueTests(unittest.TestCase):
    def test_defaults_retained_and_pending_candidate_unusable(self):
        self.assertEqual(theme_layouts.default_for('real_square_collection', REPO), 'split-artwork-list-r1')
        data = theme_layouts.load(REPO)
        self.assertEqual(data['layouts']['ring-eight-r1']['status'], 'retained')
        theme_layouts.require_usable('atmospheric-scene-carousel-r1', 'thematic_carousel', REPO)
        with self.assertRaises(ValueError):
            theme_layouts.require_usable('atmospheric-scene-framed-text-r1', 'thematic_carousel', REPO)
        with self.assertRaises(ValueError):
            theme_layouts.require_usable('atmospheric-scene-carousel-r1', 'real_square_collection', REPO)
        self.assertTrue(theme_layouts.check_against_runtime(REPO))

    def test_silent_default_switch_refused(self):
        data = copy.deepcopy(theme_layouts.load(REPO))
        data['layouts']['atmospheric-scene-carousel-r1']['status'] = 'default'
        with self.assertRaises(ValueError):
            theme_layouts.validate(data)


class ThemeLibraryTests(Harness):
    def test_complete_family_exact_bytes_once_without_counts(self):
        ledger = self.ledger.read_bytes()
        originals = self.original_rows()
        result = tl.sync(self.store)
        self.assertEqual(self.held(result)['status'], 'handed_to_drive', result)
        self.assertEqual(self.held(result)['changed_files'], 2)
        rows = self.library_rows()
        self.assertEqual([r['slot'] for r in rows], ['theme:01', 'theme:02'])
        for row, index in zip(rows, (1, 2)):
            body = json.loads(row['body'])
            path, data, original = self.originals[index]
            self.assertEqual(row['status'], 'handed_to_drive')
            self.assertEqual(Path(body['destination']).read_bytes(), data)
            self.assertEqual(Path(body['destination']).parent, self.series_dir())
            self.assertEqual(body['known_defects'], original['known_defects'])
            self.assertIs(body['quality_pass_claimed'], False)
            self.assertNotIn('first_try_delivery', body)
            self.assertEqual('2026-10-27 - halloween-personality - atmospheric-scene-carousel-r1 e1 - %02d of 02 - %s - Portrait 4x5.png'
                             % (index, MEMBERS[index - 1][0]), body['destination_name'])
        self.assertEqual(self.ledger.read_bytes(), ledger)
        self.assertEqual(self.original_rows(), originals)
        with self.store.connect() as c:  # Drive had not assigned IDs yet at handoff
            for row in c.execute("SELECT id,body FROM desktop_transfers WHERE job LIKE 'theme-library:%'").fetchall():
                body = json.loads(row['body']); body['remote_id'] = None
                c.execute('UPDATE desktop_transfers SET body=? WHERE id=?', (json.dumps(body), row['id']))
        again = tl.sync(self.store)
        self.assertEqual(self.held(again), {'status': 'mirrored', 'files': 2, 'changed_files': 0})
        self.assertTrue(all(json.loads(r['body'])['remote_id'] for r in self.library_rows()))
        self.assertEqual(len(self.library_rows()), 2)

    def test_dry_run_and_switches_write_nothing(self):
        result = tl.sync(self.store, dry_run=True)
        self.assertEqual(self.held(result)['status'], 'planned')
        self.assertFalse((self.delivery / 'Theme Collections').exists())
        for mutate in (lambda c: c['category_roundups']['theme_library'].update(enabled=False),
                       lambda c: c.update(automatic_upload_enabled=False),
                       lambda c: c['category_roundups'].update(enabled=False),
                       lambda c: c['category_roundups']['theme_library'].update(authorization_basis='ROOT_FILL: quote')):
            cfg = copy.deepcopy(self.cfg)
            mutate(cfg)
            (self.root / 'config/workflow.json').write_text(json.dumps(cfg))
            self.assertIn(tl.sync(self.store)['status'], ('disabled', 'switch_off'))
        self.assertFalse((self.delivery / 'Theme Collections').exists())
        self.assertEqual(self.library_rows(), [])

    def assert_series_held(self, reason_part):
        result = tl.sync(self.store)
        status = self.held(result)
        self.assertEqual(status['status'], 'held', result)
        self.assertIn(reason_part, status['reason'])
        self.assertFalse(self.series_dir().exists())
        self.assertEqual(self.library_rows(), [])

    def test_superseded_original_holds_whole_family(self):
        with self.store.connect() as c:
            c.execute("UPDATE desktop_slots SET transfer_id='newer' WHERE job=? AND slot='carousel-02:carousel-4x5'", (JOB,))
        self.assert_series_held('superseded')

    def test_uncertain_or_unverified_original_holds(self):
        with self.store.connect() as c:
            c.execute("UPDATE desktop_transfers SET status='handed_to_drive' WHERE id=?", (TID(2),))
        self.assert_series_held('not cloud verified')
        with self.store.connect() as c:
            c.execute("UPDATE desktop_transfers SET status='cloud_verified' WHERE id=?", (TID(2),))
            c.execute("INSERT INTO desktop_transfers VALUES('x',?,'carousel-09:carousel-4x5','s','s','needs_attention','{}','now')", (JOB,))
        self.assert_series_held('uncertain')

    def test_changed_or_missing_original_bytes_hold(self):
        path = self.originals[2][0]
        path.write_bytes(b'changed')
        self.assert_series_held('bytes changed')
        path.write_bytes(png(1, (1080, 1080)))
        pinned = self.originals[2][2]['sha256']
        with patch.object(desktop, 'sha', side_effect=lambda p: pinned if Path(p) == path else sha(Path(p).read_bytes())):
            self.assert_series_held('native 1080x1350 PNG')  # even pinned bytes cannot admit a non-native format
        path.unlink()
        self.assert_series_held('missing')

    def test_altered_chain_with_wrong_master_is_refused(self):
        chain_path = self.root / 'outputs/c/the-sweet-one/chain.json'
        chain = json.loads(chain_path.read_text())
        chain['master']['sha256'] = 'f' * 64
        chain_path.write_text(json.dumps(chain))
        self.assert_series_held('Carousel chain bytes differ')
        # A manifest re-pinned to another master cannot be vouched for by the untouched receipt chain either.
        chain_path.write_text(json.dumps({**chain, 'master': {'sha256': self.manifest['series'][0]['members'][1]['master_sha256']}}))
        bad = copy.deepcopy(self.manifest)
        bad['series'][0]['members'][1]['master_sha256'] = 'f' * 64
        self.write_manifest(bad)
        result = tl.sync(self.store)
        self.assertEqual(self.held(result)['status'], 'held')
        self.assertEqual(self.library_rows(), [])

    def test_original_byte_hold_is_not_bypassed_by_library_namespace(self):
        held_sha = self.originals[2][2]['sha256']
        with patch('campaign_file_holds.held', side_effect=lambda root, cfg, job, digest: job == JOB and digest == held_sha):
            self.assert_series_held('Persistent r81 file hold')

    def test_print_marked_master_refused(self):
        with patch('identity_gate.master_marked', return_value=True):
            self.assert_series_held('Print-marked')

    def test_binding_drift_view_profile_and_truncated_family_hold(self):
        self.cfg['production_scope']['carousels'][JOB]['view_profile'] = 'handbag-exact-views-r1'
        self.write_cfg()
        self.assert_series_held('Only thematic source carousels')
        del self.cfg['production_scope']['carousels'][JOB]['view_profile']
        self.cfg['production_scope']['carousels'][JOB]['scene_theme'] = 'changed'
        self.write_cfg()
        self.assert_series_held('binding changed')
        del self.cfg['production_scope']['carousels'][JOB]['scene_theme']
        self.write_cfg()
        bad = copy.deepcopy(self.manifest)
        bad['series'][0]['members'] = bad['series'][0]['members'][:1]
        self.write_manifest(bad)
        self.assert_series_held('complete carousel family')

    def test_moved_route_holds(self):
        level = self.leaf.parent
        self.fake.ids[str(level)] = 'replaced-folder'
        self.assert_series_held('route folder moved')

    def test_unrecorded_series_folder_holds_and_examples_reserved(self):
        tl.sync(self.store, dry_run=True)
        self.series_dir().mkdir(parents=True)
        status = self.held(tl.sync(self.store))
        self.assertEqual(status['status'], 'held')
        self.assertIn('Unrecorded', status['reason'])
        self.assertEqual(self.library_rows(), [])
        bad = copy.deepcopy(self.manifest)
        bad['series'][0]['folder'] = 'examples'
        with self.assertRaisesRegex(ValueError, 'reserved'):
            tl.validate_manifest(bad, self.root)

    def test_bound_question_folder_and_second_edition_coexist(self):
        import celebrity_library
        root, _ = desktop.config_paths(self.cfg)
        parent = celebrity_library.ensure_folder(self.store, root, dd.ROOT_ID, 'Theme Collections')
        question = 'Bạn muốn tỏa hương như thế nào?'
        celebrity_library.ensure_folder(self.store, *parent, question)  # an existing roundup question folder
        older = Path(parent[0]) / question / '2026-10-12 - Sweet - weekly-001 - square.png'
        older.write_bytes(b'existing roundup square')
        manifest = copy.deepcopy(self.manifest)
        first = manifest['series'][0]
        first['folder'] = question
        second = copy.deepcopy(first)
        second.update(id='2026-10-27-halloween-personality-e2', edition='e2')
        manifest['series'].append(second)
        self.write_manifest(manifest)
        result = tl.sync(self.store)
        self.assertEqual({k: v['status'] for k, v in result['series'].items()},
                         {first['id']: 'handed_to_drive', second['id']: 'handed_to_drive'}, result)
        names = sorted(p.name for p in (Path(parent[0]) / question).iterdir())
        self.assertEqual(len(names), 5)
        self.assertEqual(older.read_bytes(), b'existing roundup square')
        clash = copy.deepcopy(manifest)
        clash['series'][1]['edition'] = 'e1'
        with self.assertRaisesRegex(ValueError, 'share one library filename'):
            tl.validate_manifest(clash, self.root)

    def test_held_family_creates_no_folder_and_planted_file_is_not_adopted(self):
        with self.store.connect() as c:
            c.execute("UPDATE desktop_transfers SET status='handed_to_drive' WHERE id=?", (TID(2),))
        tl.sync(self.store)
        self.assertFalse((self.delivery / 'Theme Collections').exists())  # nothing is created for a held family
        with self.store.connect() as c:
            c.execute("UPDATE desktop_transfers SET status='cloud_verified' WHERE id=?", (TID(2),))
        import celebrity_library
        root, _ = desktop.config_paths(self.cfg)
        parent = celebrity_library.ensure_folder(self.store, root, dd.ROOT_ID, 'Theme Collections')
        celebrity_library.ensure_folder(self.store, *parent, 'Pick Your Halloween Personality')
        series = self.manifest['series'][0]
        planted = self.series_dir() / tl.library_name(series, series['members'][1], 2)
        planted.write_bytes(b'someone else')
        status = self.held(tl.sync(self.store))
        self.assertEqual(status['status'], 'held')
        self.assertIn('Unrecorded', status['reason'])
        self.assertEqual(planted.read_bytes(), b'someone else')
        self.assertEqual(self.library_rows(), [])

    def test_redirected_body_is_refused_before_any_write(self):
        self.assertEqual(self.held(tl.sync(self.store, dry_run=True))['status'], 'planned')
        # Create folders but hold before files: plant a lookalike folder with the same basename elsewhere.
        cfg, manifest = self.cfg, self.manifest
        tl.library_root(self.store, cfg, False)
        root, _ = desktop.config_paths(cfg)
        parent = celebrity = None
        import celebrity_library
        parent = celebrity_library.ensure_folder(self.store, root, dd.ROOT_ID, 'Theme Collections')
        target_folder = celebrity_library.ensure_folder(self.store, *parent, 'Pick Your Halloween Personality')
        target = tl.canonical_target(self.store, cfg, manifest['series'][0])
        self.assertEqual((target['folder'], target['folder_id']), tuple(target_folder))
        series, member = manifest['series'][0], manifest['series'][0]['members'][0]
        auth = tl.original_authority(self.store, cfg, series, member)
        _, manifest_sha = tl.load_manifest(self.root, cfg)
        body = tl.build_body(manifest_sha, series, member, auth, target)
        decoy = self.delivery / 'Elsewhere' / 'Pick Your Halloween Personality'
        decoy.mkdir(parents=True)
        redirected = {**body, 'destination': str(decoy / body['destination_name']), 'parent_id': self.fake(decoy)}
        with self.assertRaisesRegex(ValueError, 'canonical'):
            desktop.write_file(self.store, redirected)
        self.assertFalse((decoy / body['destination_name']).exists())
        self.assertEqual(self.library_rows(), [])
        stripped = {k: v for k, v in body.items() if k != 'theme_library'}
        with self.assertRaises((ValueError, KeyError)):
            desktop.write_file(self.store, stripped)
        for key in ('first_try_delivery', 'prepared_delivery'):
            with self.assertRaises(ValueError):
                desktop.write_file(self.store, {**body, key: {'revision': 'x'}})
        self.assertEqual(self.library_rows(), [])

    def test_change_between_reservation_and_copy_leaves_empty_file_for_review(self):
        calls = {'n': 0}
        real = tl.original_authority

        def flip(store, cfg, series, member):
            calls['n'] += 1
            if calls['n'] == 5:  # 2 plan checks; write_file: pre-reservation, post-reservation, then the opened descriptor
                self.originals[1][0].write_bytes(b'replaced during the transfer')
            return real(store, cfg, series, member)
        with patch.object(tl, 'original_authority', side_effect=flip):
            result = tl.sync(self.store)
        status = self.held(result)
        self.assertEqual(status['status'], 'held', result)
        rows = self.library_rows()
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]['status'], 'needs_attention')
        body = json.loads(rows[0]['body'])
        self.assertEqual(body['recovery']['outcome'], 'partial_new_file_left_for_review')
        self.assertEqual(Path(body['destination']).read_bytes(), b'')  # nothing copied after the switch turned off
        self.cfg['category_roundups']['theme_library']['enabled'] = True
        self.write_cfg()
        again = self.held(tl.sync(self.store))
        self.assertEqual(again['status'], 'held')
        self.assertIn('Uncertain', again['reason'])
        self.assertEqual(len(self.library_rows()), 1)  # never retried

    def test_live_row_reassigned_before_copy_writes_no_bytes(self):
        calls = {'n': 0}

        def live(*args, **kwargs):
            calls['n'] += 1
            if calls['n'] == 4:  # plan, pre-reservation, post-reservation, then the opened-descriptor boundary
                raise ValueError('source-product-carousel-r1: live row/assignment/brief differs; held')
            return {'binding_sha256': BINDING_SHA}
        with patch('production_scope.require_carousel', side_effect=live):
            status = self.held(tl.sync(self.store))
        self.assertEqual(status['status'], 'held')
        rows = self.library_rows()
        self.assertEqual([r['status'] for r in rows], ['needs_attention'])
        self.assertEqual(Path(json.loads(rows[0]['body'])['destination']).read_bytes(), b'')

    def test_dry_run_creates_no_reservation_table(self):
        with self.store.connect() as c:
            c.execute('DROP TABLE IF EXISTS celebrity_library_folders')
        self.assertEqual(self.held(tl.sync(self.store, dry_run=True))['status'], 'planned')
        with self.store.connect() as c:
            self.assertIsNone(c.execute("SELECT 1 FROM sqlite_master WHERE name='celebrity_library_folders'").fetchone())

    def run_cli(self, argv, **patches):
        calls = []
        hook = lambda store, dry_run: calls.append(dry_run) or {'status': 'checked'}
        with patch.object(sys, 'argv', ['desktop_delivery.py', *argv]), patch('dashboard.Store', return_value=self.store), \
                patch.object(desktop, 'rotate_log'), patch.object(desktop, 'theme_library_maintenance', side_effect=hook), \
                patch.object(desktop, 'event_mode_hold', return_value=patches.get('held')), \
                patch('first_try_delivery.pending_manifest', return_value=patches.get('manifest')), \
                patch('first_try_delivery.publish', return_value=patches.get('publish', {'status': 'released'})):
            desktop.main()
        return calls, json.loads((self.root / 'data/state/desktop-delivery-status.json').read_text())

    def test_cli_event_hold_tick_honours_dry_run(self):
        calls, status = self.run_cli(['tick', '--dry-run'], held={'status': 'held', 'reason': 'event mode'})
        self.assertEqual(calls, [True])
        self.assertEqual(status['theme_library'], {'status': 'checked'})
        calls, _ = self.run_cli(['tick'], held={'status': 'held', 'reason': 'event mode'})
        self.assertEqual(calls, [False])

    def test_cli_no_library_after_blocked_publish(self):
        calls, status = self.run_cli(['tick'], manifest='m.json', publish={'status': 'blocked', 'reason': 'recovered'})
        self.assertEqual(calls, [])
        self.assertEqual(status['theme_library'], {'status': 'held_after_blocked_publish'})
        calls, _ = self.run_cli(['tick'], manifest='m.json', publish={'status': 'released'})
        self.assertEqual(calls, [False])

    def test_cli_attended_command(self):
        with patch('theme_library.sync', return_value={'status': 'planned'}) as sync:
            self.run_cli(['theme-library', '--dry-run'])
        sync.assert_called_once_with(self.store, dry_run=True)

    def test_recover_labels_inconsistent_theme_journal(self):
        body = {'job': 'theme-library:x', 'slot': 'theme:01', 'sha256': 'a' * 64, 'destination': str(self.root / 'nope.png'),
                'previous': None, 'phase': 'writing', 'theme_library': {'revision': tl.REVISION, 'series_id': 'y', 'index': 1}}
        with self.store.connect() as c:
            c.execute("INSERT INTO desktop_transfers VALUES('t','theme-library:x','theme:01',?,'s','reserved',?,'now')", ('a' * 64, json.dumps(body)))
        result = desktop.recover(self.store, 't')
        self.assertEqual(result['outcome'], 'theme_library_provenance_failed_left_for_review')

    def test_mirrored_copy_survives_original_age_out_and_is_never_resent(self):
        tl.sync(self.store)
        for path, _, _ in self.originals.values():
            path.unlink()
        self.assertEqual(self.held(tl.sync(self.store))['status'], 'mirrored')
        copy_path = Path(json.loads(self.library_rows()[0]['body'])['destination'])
        self.assertTrue(copy_path.is_file())
        copy_path.write_bytes(b'edited')
        result = self.held(tl.sync(self.store))
        self.assertEqual(result['status'], 'held')
        self.assertIn('never re-sent', result['reason'])
        self.assertEqual(copy_path.read_bytes(), b'edited')
        self.assertEqual(len(self.library_rows()), 2)

    def test_same_series_id_with_new_edition_does_not_count_old_copies(self):
        tl.sync(self.store)
        changed = copy.deepcopy(self.manifest)
        changed['series'][0]['edition'] = 'e2'
        self.write_manifest(changed)
        status = self.held(tl.sync(self.store))
        self.assertEqual(status['status'], 'held')
        self.assertIn('another layout, edition or member', status['reason'])
        self.assertEqual(len(self.library_rows()), 2)

    def test_propose_pins_authenticated_renamed_destination(self):
        old = self.originals[2][2]
        new_name = '02-the-sweet-one - renamed - 4x5.png'
        with self.store.connect() as c:
            op = {'remote_id': old['remote_id'], 'parent_id': old['parent_id'], 'sha256': old['sha256'], 'job': JOB,
                  'asset_slot': old['slot'], 'old_name': old['destination_name'], 'new_name': new_name}
            c.execute("INSERT INTO desktop_name_migrations(id,source_transfer_id,status,body) VALUES('m1',?,'cloud_verified',?)",
                      (TID(2), json.dumps({'operation': op})))
        self.originals[2][0].rename(self.leaf / new_name)
        self.fake.ids[str(self.leaf / new_name)] = old['remote_id']
        spec = [{**{k: self.manifest['series'][0][k] for k in ('id', 'job', 'layout', 'edition', 'subject', 'folder')}}]
        manifest = tl.propose(self.store, self.cfg, spec)
        self.assertEqual(manifest['series'][0]['members'][1]['destination_name'], new_name)
        self.write_manifest(manifest)
        self.assertEqual(self.held(tl.sync(self.store))['status'], 'handed_to_drive')

    def test_interrupted_reservation_anywhere_holds_attended_sync(self):
        with self.store.connect() as c:
            c.execute("INSERT INTO desktop_transfers VALUES('r','other','s','a','s','reserved','{}','now')")
        self.assertEqual(tl.sync(self.store)['status'], 'held')
        self.assertEqual(self.library_rows(), [])

    def test_no_store_state_replay(self):
        with patch.object(Store, 'state', side_effect=AssertionError('Store.state replay')):
            self.assertEqual(self.held(tl.sync(self.store))['status'], 'handed_to_drive')


class WorkerHookTests(unittest.TestCase):
    def test_maintenance_isolates_errors(self):
        with patch('theme_library.sync', side_effect=RuntimeError('boom')):
            self.assertEqual(desktop.theme_library_maintenance(object(), False), {'status': 'held', 'reason': 'boom'})

    def test_final_outputs_only_tick_runs_library_before_cleanup(self):
        order = []
        store = type('S', (), {})()
        store.root = Path(tempfile.mkdtemp())
        store.inputs = lambda: ({'jobs': []}, {'desktop_delivery': {'output_archive': {'mode': 'final_outputs_only'}}})
        with patch.object(desktop, 'recover_interrupted', return_value={}), \
                patch.object(desktop, 'theme_library_maintenance', side_effect=lambda *a: order.append('theme') or {'status': 'checked'}):
            result = desktop.tick(store)
        self.assertEqual(order, ['theme'])
        self.assertEqual(result['theme_library'], {'status': 'checked'})
        self.assertEqual(result['status'], 'first_try_completion_enrollment_required')

    def test_event_boundary_skips_after_blocked_publish(self):
        import delivery_events
        self.assertEqual(delivery_events._theme_library_boundary(object(), True), {'status': 'held_after_blocked_publish'})
        with patch.object(desktop, 'theme_library_maintenance', return_value={'status': 'checked'}) as hook:
            self.assertEqual(delivery_events._theme_library_boundary(object(), False), {'status': 'checked'})
        hook.assert_called_once()

    def test_no_enrollment_workflow_finished_still_runs_library_boundary(self):
        import delivery_events
        import weekly_delivery_events
        with patch.object(delivery_events, 'require_lock'), patch.object(delivery_events, 'enrollment', return_value=None), \
                patch.object(delivery_events, '_library_boundary', return_value={}), \
                patch.object(desktop, 'theme_library_maintenance', return_value={'status': 'checked'}) as hook:
            store = type('S', (), {'root': Path(tempfile.mkdtemp())})()
            self.assertEqual(delivery_events.workflow_finished(store, desktop_lock=None)['theme_library'], {'status': 'checked'})
            with patch.object(weekly_delivery_events, 'require_lock'):
                self.assertEqual(weekly_delivery_events.workflow_finished(store, desktop_lock=None)['theme_library'], {'status': 'checked'})
        self.assertEqual(hook.call_count, 2)

    def test_library_runs_before_pending_local_cleanup(self):
        import completed_artifact_cleanup
        import first_try_delivery
        order = []
        root = Path(tempfile.mkdtemp())
        (root / 'data/state').mkdir(parents=True)
        fake_store = type('S', (), {'root': root, 'connect': lambda self: sqlite3.connect(':memory:'), 'inputs': lambda self: ({'jobs': []}, {})})()
        with patch('dashboard.Store', return_value=fake_store), patch.object(desktop, 'init'), patch.object(desktop, 'rotate_log'), \
                patch.object(desktop, 'event_mode_hold', return_value=None), patch.object(first_try_delivery, 'pending_manifest', return_value=None), \
                patch.object(completed_artifact_cleanup, 'pending', return_value=True), \
                patch.object(completed_artifact_cleanup, 'run_pending', side_effect=lambda *a, **k: order.append('cleanup') or {'status': 'local_cleanup_done'}), \
                patch.object(desktop, 'theme_library_maintenance', side_effect=lambda *a, **k: order.append('theme') or {'status': 'checked'}), \
                patch.object(desktop, 'save_status') as saved, patch('sys.argv', ['desktop_delivery.py', 'tick']):
            desktop.main()
        self.assertEqual(order, ['theme', 'cleanup'])
        self.assertEqual(saved.call_args[0][1]['theme_library'], {'status': 'checked'})

    def test_state_patch_accepts_exact_manifest_target_only(self):
        import state_patch
        self.assertEqual(state_patch.target_kind(REPO / 'data/state/theme-library.json', REPO), 'orchestrator_state')
        with self.assertRaises(ValueError):
            state_patch.target_kind(REPO / 'data/state/theme-library-other.json', REPO)



class ThemeLibraryReviewRegressionTests(Harness):
    def test_id_reconciliation_leaves_other_receipts_untouched(self):
        with self.store.connect() as c:
            other = {'job': '2026-10-20-morning', 'slot': 'hero', 'sha256': self.originals[1][2]['sha256'],
                     'destination': str(self.originals[1][0]), 'remote_id': None}
            c.execute("INSERT INTO desktop_transfers VALUES('other','2026-10-20-morning','hero',?,'s','handed_to_drive',?,'then')",
                      (other['sha256'], json.dumps(other)))
        before = dict(self.store.connect().execute("SELECT * FROM desktop_transfers WHERE id='other'").fetchone())
        self.assertEqual(self.held(tl.sync(self.store))['status'], 'handed_to_drive')
        with self.store.connect() as c:
            for row in c.execute("SELECT id,body FROM desktop_transfers WHERE job LIKE 'theme-library:%'").fetchall():
                body = json.loads(row['body']); body['remote_id'] = None
                c.execute('UPDATE desktop_transfers SET body=? WHERE id=?', (json.dumps(body), row['id']))
        self.assertEqual(self.held(tl.sync(self.store))['status'], 'mirrored')
        self.assertTrue(all(json.loads(r['body'])['remote_id'] for r in self.library_rows()))
        self.assertEqual(dict(self.store.connect().execute("SELECT * FROM desktop_transfers WHERE id='other'").fetchone()), before)

    def test_cli_dry_run_cleanup_fallback_stays_dry(self):
        import completed_artifact_cleanup
        flags = {'theme': [], 'cleanup': [], 'tick': []}
        with patch.object(sys, 'argv', ['desktop_delivery.py', 'tick', '--dry-run']), patch('dashboard.Store', return_value=self.store), \
                patch.object(desktop, 'rotate_log'), patch.object(desktop, 'event_mode_hold', return_value=None), \
                patch('first_try_delivery.pending_manifest', return_value=None), \
                patch.object(completed_artifact_cleanup, 'pending', return_value=True), \
                patch.object(completed_artifact_cleanup, 'run_pending', side_effect=lambda s, lock, dry_run: flags['cleanup'].append(dry_run)), \
                patch.object(desktop, 'theme_library_maintenance', side_effect=lambda s, dry_run: flags['theme'].append(dry_run) or {'status': 'planned'}), \
                patch.object(desktop, 'tick', side_effect=lambda s, dry_run=False: flags['tick'].append(dry_run) or {'status': 'dry_run'}):
            desktop.main()
        self.assertEqual(flags, {'theme': [True], 'cleanup': [True], 'tick': [True]})


class ThemeLibraryEditionTests(Harness):
    """Adaptive B replaces the scheduled slots in place; e1 copies stay, e2 is a new edition in the same folder."""
    B = 'atmospheric-scene-scooped-frame-adaptive-r1'

    def set_b_status(self, status):
        path = self.root / 'config/theme-layouts.json'
        data = json.loads(path.read_text())
        data['layouts'][self.B]['status'] = status
        path.write_text(json.dumps(data))

    def make_b_usable(self):
        self.set_b_status('available')

    def setUp(self):
        super().setUp()
        self.set_b_status('selected_direction_pending_renderer')  # independent of the live catalogue's adoption state

    def replace_scheduled_slots(self):
        """What the first-try route leaves after an in-place B replacement: same file IDs, new bytes, new render receipts."""
        auth = self.originals[1][2]['first_try_delivery']['authorization']
        exports, bodies = [], []
        for index, (member_id, _) in enumerate(MEMBERS, 1):
            path, _, old = self.originals[index]
            data = png(index + 7)
            path.write_bytes(data)
            chain_pin = old['source_carousel']['carousel_chain']  # same chain and master: display layer only
            master = json.loads((self.root / chain_pin['path']).read_text())['master']['sha256']
            render_pin = self.pin_json(f'outputs/b/{member_id}/render.json', {'chain': chain_pin, 'output_sha256': sha(data), 'master_sha256': master,
                                                                              'member_id': member_id, 'job': JOB, 'binding_sha256': BINDING_SHA})
            marker = {**old['source_carousel'], 'render_receipt': render_pin}
            exports.append({'job': JOB, 'sha256': sha(data), 'role': 'carousel-%02d' % index, 'source_carousel': marker,
                            'quality_pass_claimed': False})
            bodies.append((index, data, marker, old))
        manifest_pin = self.pin_json('data/state/weekly-delivery-events/b.manifest.json', {'authorization': auth, 'exports': exports})
        with self.store.connect() as c:
            for index, data, marker, old in bodies:
                body = {**old, 'sha256': sha(data), 'bytes': len(data), 'source_carousel': marker,
                        'first_try_delivery': {**old['first_try_delivery'], 'manifest': manifest_pin},
                        'known_defects': ['B card advisory only'], 'previous': {'sha256': old['sha256']}}
                tid = sha(b'b-%d' % index)
                c.execute('INSERT INTO desktop_transfers VALUES(?,?,?,?,?,?,?,?)', (tid, JOB, old['slot'], sha(data), 'sig', 'cloud_verified', json.dumps(body), 'now'))
                c.execute('UPDATE desktop_slots SET transfer_id=? WHERE job=? AND slot=?', (tid, JOB, old['slot']))
        return {index: data for index, data, _, _ in bodies}

    def e2_spec(self, **overrides):
        return [{'id': '2026-10-27-halloween-personality-b', 'job': JOB, 'layout': self.B, 'edition': 'e2',
                 'subject': {'kind': 'persona', 'id': 'halloween-personality'}, 'folder': 'Pick Your Halloween Personality', **overrides}]

    def test_e1_stays_mirrored_and_e2_copies_b_bytes(self):
        self.assertEqual(self.held(tl.sync(self.store))['status'], 'handed_to_drive')
        e1_rows = self.library_rows()
        e1_bytes = {r['slot']: Path(json.loads(r['body'])['destination']).read_bytes() for r in e1_rows}
        adopted = json.loads((self.root / 'data/state/theme-library.json').read_text())
        new_bytes = self.replace_scheduled_slots()
        self.assertEqual(self.held(tl.sync(self.store))['status'], 'mirrored')  # e1 never re-checks replaced originals
        with self.assertRaisesRegex(ValueError, 'not usable|selected_direction'):
            tl.propose(self.store, self.cfg, self.e2_spec(), keep=adopted)  # B is unusable until the catalogue says so
        self.make_b_usable()
        manifest = tl.propose(self.store, self.cfg, self.e2_spec(), keep=adopted)
        self.assertEqual(manifest['series'][0], adopted['series'][0])  # e1 kept byte-for-byte, still pinned to old transfers
        self.write_manifest(manifest)
        result = tl.sync(self.store)
        self.assertEqual(result['series']['2026-10-27-halloween-personality']['status'], 'mirrored')
        self.assertEqual(result['series']['2026-10-27-halloween-personality-b']['status'], 'handed_to_drive', result)
        rows = self.library_rows()
        self.assertEqual(len(rows), 4)
        for row in rows:
            body = json.loads(row['body'])
            data = Path(body['destination']).read_bytes()
            self.assertEqual(Path(body['destination']).parent, self.series_dir())
            if row['job'].endswith('-b'):
                self.assertEqual(data, new_bytes[body['theme_library']['index']])
                self.assertIn(self.B + ' e2', body['destination_name'])
                self.assertEqual(body['known_defects'], ['B card advisory only'])
            else:
                self.assertEqual(data, e1_bytes[row['slot']])  # history untouched
        self.assertEqual(self.held(tl.sync(self.store)), {'status': 'mirrored', 'files': 2, 'changed_files': 0})

    def test_keep_refuses_reused_series_id_and_reproposing_e1_would_hold(self):
        tl.sync(self.store)
        adopted = json.loads((self.root / 'data/state/theme-library.json').read_text())
        self.replace_scheduled_slots()
        self.make_b_usable()
        with self.assertRaisesRegex(ValueError, 'new series id'):
            tl.propose(self.store, self.cfg, self.e2_spec(id=adopted['series'][0]['id']), keep=adopted)
        # Without --keep, re-pinning e1 to the B transfers is refused at sync: a copy is never replaced.
        repinned = tl.propose(self.store, self.cfg, [{**self.e2_spec()[0], 'id': adopted['series'][0]['id'],
                                                       'layout': 'atmospheric-scene-carousel-r1', 'edition': 'e1'}])
        self.write_manifest(repinned)
        status = self.held(tl.sync(self.store))
        self.assertEqual(status['status'], 'held')
        self.assertIn('never replaces a copy', status['reason'])

class SquareEditionTests(ThemeLibraryEditionTests):
    """AGENTS r147 proposal: the scheduled slots are replaced in place by 1080x1080 squares under the same stable
    carousel-NN:carousel-4x5 slots; a square edition copies them as Square 1x1 files, and portrait editions are unchanged."""
    SQ = 'atmospheric-scene-scooped-frame-adaptive-square-r1'

    def add_square_layout(self):
        path = self.root / 'config/theme-layouts.json'
        data = json.loads(path.read_text())
        data['layouts'][self.SQ] = {**data['layouts'][self.B], 'status': 'available',
                                    'format': {'profile': 'carousel-1x1', 'size': [1080, 1080]}}
        path.write_text(json.dumps(data))

    def square_slots(self):
        here = sys.modules[__name__]
        real = here.png
        with patch.object(here, 'png', side_effect=lambda seed, size=(1080, 1080): real(seed, size)):
            return self.replace_scheduled_slots()

    def spec(self, layout, edition='e4', sid='2026-10-27-halloween-personality-square'):
        return [{**self.e2_spec()[0], 'id': sid, 'layout': layout, 'edition': edition}]

    def test_square_edition_copies_square_bytes_beside_kept_portrait_editions(self):
        tl.sync(self.store)
        adopted = json.loads((self.root / 'data/state/theme-library.json').read_text())
        new_bytes = self.square_slots()
        self.add_square_layout()
        manifest = tl.propose(self.store, self.cfg, self.spec(self.SQ), keep=adopted)
        self.assertEqual(manifest['series'][0], adopted['series'][0])  # e1 unchanged, no source_profile key
        self.assertNotIn('source_profile', manifest['series'][0])
        self.assertEqual(manifest['series'][1]['source_profile'], 'carousel-1x1')
        self.assertEqual([m['slot'] for m in manifest['series'][1]['members']], ['carousel-01:carousel-4x5', 'carousel-02:carousel-4x5'])
        self.write_manifest(manifest)
        result = tl.sync(self.store)
        self.assertEqual(result['series']['2026-10-27-halloween-personality-square']['status'], 'handed_to_drive', result)
        rows = [r for r in self.library_rows() if r['job'].endswith('-square')]
        self.assertEqual(len(rows), 2)
        for row in rows:
            body = json.loads(row['body'])
            self.assertTrue(body['destination_name'].endswith(' - Square 1x1.png'), body['destination_name'])
            self.assertIn(self.SQ + ' e4', body['destination_name'])
            self.assertEqual(Path(body['destination']).read_bytes(), new_bytes[body['theme_library']['index']])

    def test_profile_and_actual_originals_must_agree(self):
        tl.sync(self.store)
        adopted = json.loads((self.root / 'data/state/theme-library.json').read_text())
        self.add_square_layout()
        early = tl.propose(self.store, self.cfg, self.spec(self.SQ), keep=adopted)  # originals still portrait
        self.write_manifest(early)
        status = tl.sync(self.store)['series']['2026-10-27-halloween-personality-square']
        self.assertEqual(status['status'], 'held')
        self.assertIn('native 1080x1080 PNG', status['reason'])
        self.square_slots()
        self.make_b_usable()
        portrait = tl.propose(self.store, self.cfg, self.spec(self.B, 'e2', 'portrait-on-square'), keep=adopted)
        self.assertNotIn('source_profile', portrait['series'][1])
        self.write_manifest(portrait)
        status = tl.sync(self.store)['series']['portrait-on-square']
        self.assertEqual(status['status'], 'held')
        self.assertIn('native 1080x1350 PNG', status['reason'])
        lying = copy.deepcopy(early)
        lying['series'][1]['source_profile'] = 'carousel-4x5'
        with self.assertRaisesRegex(ValueError, 'source profile unsupported'):
            tl.validate_manifest(lying, self.root)
        mismatched = copy.deepcopy(early)
        mismatched['series'][1]['layout'] = self.B
        with self.assertRaisesRegex(ValueError, 'format differs from its layout'):
            tl.validate_manifest(mismatched, self.root)


if __name__ == '__main__':
    unittest.main()

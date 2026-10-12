"""Observed image QA in the real release path: Store.state() -> automation / drive delivery."""
import json
import sqlite3
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
sys.path.insert(0, str(Path(__file__).resolve().parent))
from dashboard import Store
import automation_policy
import drive_delivery as dd
import state_patch
import image_fixtures as fx

JOB = '2026-10-07-morning'
POLICY = {'revision': 'image-observed-qa-r1', 'enforce': True, 'scene_contract_revision': 'scene-contract-r3'}
OTHER = '2026-10-06-evening'


class GateFixture(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(); self.addCleanup(self.tmp.cleanup); self.root = Path(self.tmp.name).resolve()
        for d in ['data/state/reviews', 'config', 'assets', 'outputs']:
            (self.root / d).mkdir(parents=True, exist_ok=True)
        (self.root / 'data/queue.json').write_text(json.dumps({'jobs': [{'id': JOB, 'date': '2026-10-07', 'brief_revision': 'one', 'product': 'P', 'source': {}}]}))
        (self.root / 'data/state/folder-routes.json').write_text(json.dumps({'routes': {'2026-10-07': {'id': 'folder', 'name': 'Wednesday'}}}))
        # Another set of the same ISO week, already in the ledger before this set's QA.
        other = fx.master(self.root / f'outputs/{OTHER}/masters/hero.png', '#101010')
        self.other_sha = fx.sha(other)
        self.ledger = [fx.ledger_entry(OTHER, 'hero', self.other_sha, {**fx.SET_VARIETY['studio'], 'setting_family': 'florist-bench'})]
        fx.ledger(self.root, self.ledger)
        self.cfg = {}
        self.config()
        self.store = Store(self.root)
        original = self.store.probe
        p = patch.object(self.store, 'probe', side_effect=lambda f: {'width': 90, 'height': 160, 'duration': 5} if f.suffix == '.mp4' else original(f))
        p.start(); self.addCleanup(p.stop)
        # Real bound masters for hero and studio (detail).
        self.bindings = {}
        for role, colour in [('hero', '#556677'), ('studio', '#775566')]:
            self.bindings[role] = fx.bound_master(self.root, JOB, role, colour, compared=[self.other_sha])
        self.ev = {'assets': []}
        self.add_photo('hero', 'hero', (30, 40)); self.add_photo('detail', 'studio', (40, 40))
        self.add_photo('notes', 'studio', (40, 40), card=True)
        (self.root / 'outputs/video.mp4').write_bytes(b'video fixture')
        self.ev['assets'].append({'id': 'video', 'role': 'video', 'path': 'outputs/video.mp4', 'stage': 'final', 'reuse_cleared': True})
        self.save(); self.context = self.j()['review_context']
        for a in self.ev['assets']:
            self.pass_qa(a)
        self.save()

    def config(self, **extra):
        cfg = {'celebrity_policy': {'usage_evidence_gate': 'advisory'},
               'image_set_direction_policy': {'context_ledger': 'data/state/image-context-history.json'}, **extra}
        (self.root / 'config/workflow.json').write_text(json.dumps(cfg)); self.cfg = cfg

    def add_photo(self, role, master_role, size, card=False):
        binding, master = self.bindings[master_role]
        path = self.root / f'outputs/{JOB}/render/{role}.png'
        path.parent.mkdir(parents=True, exist_ok=True)
        Image.new('RGB', size, 'gray' if role != 'notes' else 'white').save(path)
        rel = str(path.relative_to(self.root))
        if card:
            receipt = fx.write_json(self.root / f'outputs/{JOB}/render/notes-layouts.json', [{'sha256': fx.sha(path), 'scene_sha256': fx.sha(master)}])
            link = {'layout_receipt': str(receipt.relative_to(self.root))}
        else:
            manifest = self.root / f'outputs/{JOB}/render/manifest.json'
            data = json.loads(manifest.read_text()) if manifest.exists() else {'exports': []}
            w, h = size
            data['exports'].append({'asset_id': role, 'output_sha256': fx.sha(path), 'source_sha256': fx.sha(master),
                                    'source_info': {'size': [1448, 1086]},
                                    'geometry': {'fit': 'crop', 'offset': [0, 0], 'crop_box_pixels': [0, 0, w * 27, h * 27],
                                                 'scaled_content_size': [w, h], 'output_size': [w, h]}})
            fx.write_json(manifest, data)
            link = {'export_manifest': str(manifest.relative_to(self.root))}
        if card:
            link['photo_variant'] = master_role  # this card's panel is the studio photograph
        self.ev['assets'].append({'id': role, 'role': role, 'path': rel, 'stage': 'final', 'reuse_cleared': True,
                                  'export_profile': 'square', 'master_sha256': fx.sha(master),
                                  'generation_binding': str(binding.relative_to(self.root)), **link})

    def asset(self, role): return next(a for a in self.ev['assets'] if a['role'] == role)
    def pass_qa(self, a, **extra):
        a['qa'] = {'status': 'passed', 'sha256': fx.sha(self.root / a['path']), 'context': self.context,
                   'checked_at': '2026-10-02T09:00:00+00:00', 'checks': {'label_fidelity': True}, 'known_defects': [], **extra}
    def save(self): (self.root / f'data/state/reviews/{JOB}.json').write_text(json.dumps(self.ev))
    def j(self): return self.store.state()['jobs'][0]
    def file(self, j, role): return next(a for a in j['delivery_files'] if a['role'] == role)

    def observed(self, a):
        chain = __import__('image_request').verify_chain(self.root / a['generation_binding'], root=self.root)
        return {
            'master_sha256': a['master_sha256'], 'request_id': chain['request_id'], 'scene_contract_sha256': chain['contract_sha256'],
            'lighting': {'intended': chain['contract']['lighting']['dominant_effect'],
                         'observation': 'Warm lamp pool is visible on the right garment fold; window side drops to deep blue with a hard edge.',
                         'outcome': 'pass'},
            'background_realism': {'observation': 'Compartment wall has worn paint and uneven focus falloff; no painted panorama.', 'outcome': 'pass'},
            'scene_transmission': {'observation': 'Navy fabric and the dark wall read through the clear body with slight distortion.', 'outcome': 'pass'},
            'crop_context': {'profiles_inspected': ['square'], 'observation': 'Window edge and latch survive in the square crop at thumbnail size.', 'outcome': 'pass'},
            'set_comparison': {'masters': {'hero': self.asset('hero')['master_sha256'], 'detail': self.asset('detail')['master_sha256']},
                               'observation': 'Hero lies overhead in a berth; studio stands upright on smoked glass: support and view differ.', 'outcome': 'pass'},
            'week_comparison': {'compared': [self.other_sha], 'nearest': {'master_sha256': self.other_sha,
                                'difference': 'Monday florist bench is upright at eye level in daylight; this is overhead night interior.'},
                                'observation': 'Compared with every current master of the week on one contact sheet.', 'outcome': 'pass'},
            'outcome': 'pass', 'diagnosis': 'No defect found; lamp pool weaker than planned but readable.',
        }

    def observe_all(self, mutate=None):
        for role in ('hero', 'detail', 'notes'):
            a = self.asset(role)
            obs = self.observed(a)
            if mutate: mutate(role, obs)
            self.pass_qa(a, image_qa_revision=POLICY['revision'], observed=obs)
        self.save()

    def released(self, j):
        """Automation and drive-delivery views of the same decorated state."""
        c = sqlite3.connect(':memory:'); c.row_factory = sqlite3.Row; automation_policy.init(c)
        c.execute('INSERT INTO automation_settings VALUES(1,1,1)')
        cfg = {**self.cfg, 'automation_policy': {'mode': 'auto_accept_after_qa', 'workflow_approved': True}}
        try:
            return automation_policy.evaluate(c, cfg, j)['status'], dd.qa_ready(j)
        finally:
            c.close()


class ObservedImageQATests(GateFixture):
    def test_before_activation_release_is_unchanged(self):
        j = self.j()
        self.assertTrue(j['delivery_ready'])
        self.assertTrue(all(a['release_qa_ok'] for a in j['delivery_files']))
        self.assertNotIn('image_qa_required', self.file(j, 'hero'))
        self.assertEqual(self.released(j), ('policy_accepted', True))

    def test_bare_passed_image_qa_is_denied_everywhere_once_enforced(self):
        self.config(image_qa_policy=POLICY); j = self.j()
        hero = self.file(j, 'hero')
        self.assertTrue(hero['image_qa_required']); self.assertFalse(hero['release_qa_ok'])
        self.assertIn('lacks image_qa_revision', ' '.join(hero['image_qa_gate']['issues']))
        self.assertTrue(any('observed image QA incomplete' in h for h in j['delivery_holds']))
        self.assertEqual(self.released(j), ('not_ready', False))
        self.assertTrue(self.file(j, 'video')['release_qa_ok'])  # video is outside this gate

    def test_complete_observed_qa_releases(self):
        self.config(image_qa_policy=POLICY); self.observe_all(); j = self.j()
        for role in ('hero', 'detail', 'notes'):
            self.assertTrue(self.file(j, role)['image_qa_gate']['ok'], self.file(j, role)['image_qa_gate']['issues'])
        self.assertTrue(j['delivery_ready'])
        self.assertEqual(self.released(j), ('policy_accepted', True))

    def assertDenied(self, fragment):
        j = self.j(); issues = ' '.join(i for a in j['delivery_files'] for i in (a.get('image_qa_gate') or {}).get('issues', []))
        self.assertIn(fragment, issues)
        self.assertEqual(self.released(j), ('not_ready', False))

    def test_omitted_revision_cannot_bypass(self):
        self.config(image_qa_policy=POLICY); self.observe_all()
        self.asset('hero')['qa'].pop('image_qa_revision'); self.save()
        self.assertDenied('lacks image_qa_revision')

    def test_observations_for_another_master_are_denied(self):
        self.config(image_qa_policy=POLICY)
        self.observe_all(lambda role, o: o.update(master_sha256=self.asset('detail')['master_sha256']) if role == 'hero' else None)
        self.assertDenied('different master')

    def test_wrong_request_binding_for_declared_master_is_denied(self):
        self.config(image_qa_policy=POLICY); self.observe_all()
        self.asset('hero')['generation_binding'] = self.asset('detail')['generation_binding']; self.save()
        self.assertDenied('differ from the bound generation result')

    def test_file_not_derived_from_declared_master_is_denied(self):
        self.config(image_qa_policy=POLICY); self.observe_all()
        manifest = self.root / self.asset('hero')['export_manifest']
        data = json.loads(manifest.read_text()); data['exports'][0]['source_sha256'] = self.other_sha; manifest.write_text(json.dumps(data))
        self.assertDenied('derived from a different master')

    def test_historical_list_export_and_card_receipts_do_not_crash_state(self):
        self.config(image_qa_policy=POLICY); self.observe_all()
        manifest = self.root / self.asset('hero')['export_manifest']
        manifest.write_text(json.dumps(json.loads(manifest.read_text())['exports']))
        notes = self.asset('notes')
        notes['export_manifest'] = notes.pop('layout_receipt')
        self.save()
        self.assertTrue(self.j()['delivery_ready'])
        crops = json.loads(manifest.read_text())
        original_geometry = crops[0]['geometry'].copy()
        for geometry in [{**original_geometry, 'fit': 'contain'}, None]:
            with self.subTest(list_crop_geometry=geometry):
                crops[0]['geometry'] = geometry; manifest.write_text(json.dumps(crops))
                self.assertFalse(self.j()['delivery_ready'])
        crops[0]['geometry'] = original_geometry; manifest.write_text(json.dumps(crops))
        data = json.loads((self.root / notes['export_manifest']).read_text())
        data[0]['scene_sha256'] = self.other_sha
        (self.root / notes['export_manifest']).write_text(json.dumps(data))
        self.assertDenied('derived from a different master')

    def test_malformed_derivation_receipts_block_without_crashing_state(self):
        self.config(image_qa_policy=POLICY); self.observe_all()
        manifest = self.root / self.asset('hero')['export_manifest']
        for payload in ['{', 'null', '{"exports":null}', '{"exports":[null]}']:
            with self.subTest(payload=payload):
                manifest.write_text(payload)
                self.assertDenied('export manifest')

    def test_derivation_exact_matches_and_invalid_receipt_shapes(self):
        import image_qa
        path = self.root / 'outputs/derivation.json'
        asset = {'file': {'sha256': 'output'}, 'master_sha256': 'master',
                 'export_manifest': 'outputs/derivation.json'}
        valid = {'output_sha256': 'output', 'source_sha256': 'master'}
        cases = [([valid], None), ({'exports': [valid]}, None),
                 ([{'sha256': 'output', 'scene_sha256': 'master'}], None),
                 ([{**valid, 'source_sha256': 'wrong'}], 'different master'),
                 ([{**valid, 'output_sha256': 'OUTPUT'}], 'exact file'),
                 ([{'output_sha256': 'output'}], 'different master'),
                 ([valid, {**valid, 'source_sha256': 'wrong'}], 'ambiguously'),
                 ([valid, None], 'record objects'), ({'exports': {}}, 'record objects')]
        for payload, expected in cases:
            with self.subTest(payload=payload):
                path.write_text(json.dumps(payload)); issue = image_qa.derivation_issue(self.root, asset)
                if expected is None: self.assertIsNone(issue)
                else: self.assertIn(expected, issue)
        path.write_text(json.dumps([{'source_sha256': 'master'}]))
        self.assertIn('sha256 are required', image_qa.derivation_issue(self.root, {**asset, 'file': {}}))
        self.assertIn('path string', image_qa.derivation_issue(self.root, {**asset, 'export_manifest': []}))
        receipt_asset = {**asset, 'layout_receipt': asset['export_manifest']}; receipt_asset.pop('export_manifest')
        for payload in ['{', '{}', '[null]', '[{"sha256":"output","scene_sha256":"wrong"}]']:
            with self.subTest(layout=payload):
                path.write_text(payload)
                self.assertIsNotNone(image_qa.derivation_issue(self.root, receipt_asset))

    def test_plan_copied_as_observation_is_denied(self):
        self.config(image_qa_policy=POLICY)
        def copy_plan(role, o):
            o['lighting']['observation'] = 'As planned: ' + o['lighting']['intended']
        self.observe_all(copy_plan)
        self.assertDenied('repeats the plan')

    def test_quoting_the_plan_with_own_observation_passes(self):
        self.config(image_qa_policy=POLICY)
        def confirm(role, o):
            o['lighting']['observation'] = ('Confirmed: ' + o['lighting']['intended'] + ' Actual master: the lamp pool is '
                                            'smaller than planned but the window side still drops to deep blue.')
        self.observe_all(confirm)
        self.assertTrue(self.j()['delivery_ready'])

    def test_chain_from_another_job_or_photo_role_is_denied(self):
        self.config(image_qa_policy=POLICY); self.observe_all()
        self.asset('notes').pop('photo_variant'); self.save()  # original card: derives from the third photograph
        self.assertDenied('this notes derives from the extra photograph')
        self.asset('notes')['photo_variant'] = 'studio'
        other, m = fx.bound_master(self.root, OTHER, 'hero', '#334455', compared=[])
        hero = self.asset('hero'); hero.update(generation_binding=str(other.relative_to(self.root)), master_sha256=fx.sha(m))
        manifest = self.root / hero['export_manifest']; data = json.loads(manifest.read_text())
        data['exports'][0]['source_sha256'] = fx.sha(m); manifest.write_text(json.dumps(data))
        hero['qa']['observed'] = self.observed(hero); self.save()
        self.assertDenied(f'belongs to job {OTHER}, not {JOB}')

    def test_reviewer_failure_and_missing_sections_are_denied(self):
        self.config(image_qa_policy=POLICY)
        self.observe_all(lambda role, o: o['background_realism'].update(outcome='fail'))
        self.assertDenied('background_realism: reviewer recorded a failure')
        self.observe_all(lambda role, o: o.pop('scene_transmission'))
        self.assertDenied('scene_transmission: observation and pass/fail outcome required')

    def test_set_comparison_goes_stale_when_a_sibling_master_changes(self):
        self.config(image_qa_policy=POLICY); self.observe_all()
        self.asset('detail')['master_sha256'] = self.other_sha; self.save()
        self.assertDenied('set comparison is stale')

    def test_week_comparison_missing_or_stale(self):
        self.config(image_qa_policy=POLICY)
        later = fx.master(self.root / 'outputs/2026-10-08-evening/masters/hero.png', '#202020')
        # Recorded before this review, but not compared: missing.
        fx.ledger(self.root, self.ledger + [fx.ledger_entry('2026-10-08-evening', 'hero', fx.sha(later), fx.SET_VARIETY['extra'],
                                                             recorded_at='2026-10-02T08:00:00+00:00')])
        self.observe_all()
        self.assertDenied('week comparison is missing 1 current master')
        # Recorded after the review: not required, so the release is clean again.
        fx.ledger(self.root, self.ledger + [fx.ledger_entry('2026-10-08-evening', 'hero', fx.sha(later), fx.SET_VARIETY['extra'],
                                                             recorded_at='2026-10-03T08:00:00+00:00')])
        self.assertTrue(self.j()['delivery_ready'])
        # Compared master had already been superseded when reviewed: stale.
        fx.ledger(self.root, [{**self.ledger[0], 'status': 'superseded', 'superseded_at': '2026-10-01T12:00:00+00:00'}])
        self.assertDenied('week comparison is stale')

    def test_reused_master_retired_for_one_job_remains_current_for_another(self):
        self.config(image_qa_policy=POLICY); self.observe_all()
        current = self.ledger[0]
        retired = {**current, 'job': '2026-10-11-evening', 'status': 'superseded',
                   'superseded_at': '2026-10-01T12:00:00+00:00'}
        future = {**current, 'job': '2026-10-11-evening', 'recorded_at': '2026-10-03T12:00:00+00:00'}
        for entries in ([current, retired], [retired, current], [current, retired, future]):
            with self.subTest(order=[e['job'] for e in entries]):
                fx.ledger(self.root, entries)
                self.assertTrue(self.j()['delivery_ready'])

    def test_reused_master_week_filter_and_temporal_boundaries(self):
        import image_qa
        at = '2026-10-02T09:00:00+00:00'
        current = self.ledger[0]
        own = {**current, 'job': JOB}
        expired = {**current, 'status': 'superseded', 'superseded_at': at}
        future = {**current, 'recorded_at': '2026-10-03T09:00:00+00:00'}
        cases = [
            ([current, own], [], False, True),  # Own use cannot cancel another job's due use.
            ([expired, own], [], False, False),
            ([expired, {**current, 'iso_week': '2026-W40'}], [], False, False),
            ([expired, {**expired, 'job': JOB}], [self.other_sha], True, False),
            ([future], [self.other_sha], True, False),
            ([current], ['unknown'], True, True),
            ([{**expired, 'superseded_at': '2026-10-02T09:00:01+00:00'}], [self.other_sha], False, False),
            ([{**current, 'recorded_at': at}], [self.other_sha], False, False),
        ]
        for entries, compared, stale, missing in cases:
            for order in (entries, list(reversed(entries))):
                with self.subTest(entries=order, compared=compared):
                    observed = self.observed(self.asset('hero'))
                    observed['week_comparison']['compared'] = compared
                    issues = image_qa.observed_issues(self.asset('hero'), None, observed, {},
                        {'entries': order}, '2026-W41', JOB, at, ['square'])
                    self.assertEqual(any(i.startswith('week comparison is stale') for i in issues), stale)
                    self.assertEqual(any(i.startswith('week comparison is missing') for i in issues), missing)

    def test_evidence_cannot_supply_its_own_gate(self):
        self.config(image_qa_policy=POLICY)
        self.asset('hero').update(image_qa_gate={'ok': True, 'sha256': fx.sha(self.root / self.asset('hero')['path']), 'context': self.context})
        self.save()
        self.assertFalse(self.file(self.j(), 'hero')['release_qa_ok'])
        patch_file = self.root / 'patch.json'
        patch_file.write_text(json.dumps({'assets': [{'id': 'hero', 'image_qa_gate': {'ok': True}}]}))
        with self.assertRaisesRegex(ValueError, 'may not set QA'):
            state_patch.apply(self.root / f'data/state/reviews/{JOB}.json', 'compositor', json.loads(patch_file.read_text()), root=self.root, basis='test')


class LegacyRegistryTests(GateFixture):
    def register(self, mutate=None, registry_sha=True):
        entries = [{'job': JOB, 'asset_id': a['id'], 'role': a['role'], 'sha256': fx.sha(self.root / a['path']),
                    'master_sha256': a['master_sha256'], 'basis': 'pre-r3 production QA (legacy, not the observed standard)'}
                   for a in self.ev['assets'] if a['role'] in ('hero', 'detail', 'notes')]
        if mutate: mutate(entries)
        reg = fx.write_json(self.root / 'data/state/image-qa-legacy.json', {'schema': 'image-qa-legacy-r1', 'entries': entries})
        self.config(image_qa_policy={**POLICY, 'legacy_registry': 'data/state/image-qa-legacy.json',
                                     'legacy_registry_sha256': fx.sha(reg) if registry_sha else '0' * 64})

    def test_exact_legacy_scope_passes_and_is_labelled_legacy(self):
        self.register(); j = self.j()
        hero = self.file(j, 'hero')
        self.assertEqual(hero['image_qa_gate']['mode'], 'legacy_compatibility'); self.assertTrue(hero['release_qa_ok'])
        self.assertEqual(self.released(j), ('policy_accepted', True))

    def test_changed_bytes_fall_out_of_the_legacy_scope(self):
        self.register()
        Image.new('RGB', (30, 40), 'black').save(self.root / self.asset('hero')['path'])
        self.pass_qa(self.asset('hero')); self.save()  # even a fresh bare pass on the new bytes
        j = self.j(); hero = self.file(j, 'hero')
        self.assertEqual(hero['image_qa_gate']['mode'], 'observed')
        self.assertIn('legacy entry does not match', ' '.join(hero['image_qa_gate']['issues']))
        self.assertEqual(self.released(j), ('not_ready', False))

    def test_new_master_derivation_cannot_reuse_legacy_entry(self):
        self.register(lambda entries: [e.update(master_sha256=self.other_sha) for e in entries if e['role'] == 'hero'])
        self.assertFalse(self.file(self.j(), 'hero')['release_qa_ok'])

    def test_registry_changed_after_activation_grants_nothing(self):
        self.register(registry_sha=False)
        hero = self.file(self.j(), 'hero')
        self.assertIn('Legacy registry changed', ' '.join(hero['image_qa_gate']['issues']))
        self.assertFalse(hero['release_qa_ok'])

    def test_retained_legacy_studio_with_new_observed_hero_releases(self):
        """Selective regeneration: one new master beside retained, legacy-registered siblings."""
        self.register(lambda entries: entries.__setitem__(slice(None), [e for e in entries if e['role'] == 'detail']))
        self.observe_all()
        self.asset('detail')['qa'].pop('observed'); self.asset('detail')['qa'].pop('image_qa_revision'); self.save()
        j = self.j()
        self.assertEqual(self.file(j, 'detail')['image_qa_gate']['mode'], 'legacy_compatibility')
        self.assertEqual(self.file(j, 'hero')['image_qa_gate']['mode'], 'observed')
        self.assertTrue(self.file(j, 'hero')['image_qa_gate']['ok'], self.file(j, 'hero')['image_qa_gate']['issues'])
        self.assertTrue(j['delivery_ready'])
        self.assertEqual(self.released(j), ('policy_accepted', True))

    def test_legacy_entry_does_not_override_a_failed_qa_record(self):
        self.register()
        self.asset('hero')['qa'].update(status='failed', known_defects=['pale packshot interior blocks the sea']); self.save()
        self.assertFalse(self.file(self.j(), 'hero')['release_qa_ok'])


class LegacyMasterDerivativeTests(LegacyRegistryTests):
    """A retained historical master gets a new deterministic derivative (e.g. card typography)."""
    def rerender_detail(self, registry_role='detail', registry_job=JOB, record=True):
        detail = self.asset('detail')
        self.original = getattr(self, 'original', fx.sha(self.root / detail['path']))
        self.register(lambda entries: entries.__setitem__(slice(None), [
            {**e, 'role': registry_role, 'job': registry_job, 'sha256': self.original} for e in entries if e['asset_id'] == 'detail']))
        path = self.root / detail['path']
        Image.new('RGB', (40, 40), 'darkgray').save(path)  # new bytes, same master, no new photograph
        if record:
            manifest = self.root / detail['export_manifest']; data = json.loads(manifest.read_text())
            data['exports'].append({**data['exports'][1], 'output_sha256': fx.sha(path)}); manifest.write_text(json.dumps(data))
        detail.pop('generation_binding', None)
        obs = self.observed(self.asset('hero'))
        obs.update(master_sha256=detail['master_sha256'], legacy_master=True)
        obs.pop('request_id'); obs.pop('scene_contract_sha256'); obs['lighting'].pop('intended')
        self.pass_qa(detail, image_qa_revision=POLICY['revision'], observed=obs); self.save()
        return detail

    def gate(self): return self.file(self.j(), 'detail')['image_qa_gate']

    def test_new_derivative_of_registered_master_releases_without_inventing_a_request(self):
        self.rerender_detail()
        gate = self.gate()
        self.assertEqual(gate['mode'], 'legacy_master_derivative')
        self.assertTrue(gate['ok'], gate['issues']); self.assertNotIn('request_id', gate)
        self.assertTrue(self.file(self.j(), 'detail')['release_qa_ok'])

    def test_master_must_be_registered_for_the_same_job_and_source_photograph(self):
        self.rerender_detail(registry_role='hero')  # same master hash, registered as the hero photograph
        self.assertIn('does not authorize this master', ' '.join(self.gate()['issues']))
        self.rerender_detail(registry_job=OTHER)
        self.assertIn('does not authorize this master', ' '.join(self.gate()['issues']))
        self.assertFalse(self.file(self.j(), 'detail')['release_qa_ok'])

    def test_derivative_needs_a_receipt_and_fresh_honest_observed_qa(self):
        self.rerender_detail(record=False)
        self.assertIn('export manifest does not record this exact file', ' '.join(self.gate()['issues']))
        detail = self.rerender_detail()
        detail['qa']['observed']['request_id'] = 'invented'; self.save()
        self.assertIn('claim no request/contract', ' '.join(self.gate()['issues']))
        detail['qa'].pop('observed'); self.save()
        self.assertIn('observed QA block missing', ' '.join(self.gate()['issues']))
        self.assertFalse(self.file(self.j(), 'detail')['release_qa_ok'])

    def test_registry_entries_are_keyed_by_job_as_asset_ids_recur(self):
        import image_qa
        self.register(lambda entries: entries.append({**entries[0], 'job': OTHER, 'sha256': '0' * 64}))
        legacy, _ = image_qa.load_legacy(self.root, self.cfg['image_qa_policy'])
        self.assertIn((JOB, 'hero'), legacy); self.assertIn((OTHER, 'hero'), legacy)
        self.assertEqual(self.file(self.j(), 'hero')['image_qa_gate']['mode'], 'legacy_compatibility')


class LegacyProposalTests(GateFixture):
    def test_proposal_skips_unbound_and_audit_flagged_masters_and_installs_cleanly(self):
        import image_qa_legacy
        hero = self.asset('hero')
        report = fx.write_json(self.root / 'audit.json', {'lv': [{'scenes': [
            {'role': 'hero', 'diagnostic_status': 'concern_not_independently_conclusive',
             'master': {'sha256': hero['master_sha256']}, 'observation': 'pale packshot interior'}]}]})
        self.asset('notes')['qa']['sha256'] = 'stale'; self.save()
        data = image_qa_legacy.propose(self.root, exclude=image_qa_legacy.failed_masters(report))
        kept = {e['asset_id'] for e in data['entries']}
        self.assertEqual(kept, {'detail'})  # hero excluded by audit; notes QA not bound to bytes; video out of scope
        reasons = {s['asset_id']: s['reason'] for s in data['skipped']}
        self.assertTrue(reasons['hero'].startswith('excluded master: concern_not_independently_conclusive'))
        self.assertEqual(reasons['notes'], 'qa not bound to current bytes')
        # Installed as-is by the root: only the registered file passes the gate.
        reg = fx.write_json(self.root / 'data/state/image-qa-legacy.json', data)
        self.config(image_qa_policy={**POLICY, 'legacy_registry': 'data/state/image-qa-legacy.json', 'legacy_registry_sha256': fx.sha(reg)})
        j = self.j()
        self.assertTrue(self.file(j, 'detail')['release_qa_ok'])
        self.assertFalse(self.file(j, 'hero')['release_qa_ok'])
        self.assertEqual(self.released(j), ('not_ready', False))

    def test_basis_is_historical_qa_and_root_may_reinclude_an_inconclusive_master(self):
        import image_qa_legacy
        hero = self.asset('hero')
        report = fx.write_json(self.root / 'audit.json', {'scenes': [
            {'diagnostic_status': 'concern_not_independently_conclusive', 'master': {'sha256': hero['master_sha256']}}]})
        data = image_qa_legacy.propose(self.root, exclude=image_qa_legacy.failed_masters(report),
                                       include={hero['master_sha256']: 'root accepted the inconclusive concern after review'})
        entry = next(e for e in data['entries'] if e['asset_id'] == 'hero')
        self.assertEqual(entry['root_reincluded'], 'root accepted the inconclusive concern after review')
        self.assertNotIn(hero['master_sha256'], data['excluded_masters'])
        self.assertTrue(all('Historically passed exact-file QA' in e['basis'] and 'Released' not in e['basis'] for e in data['entries']))
        self.assertEqual(next(e for e in data['entries'] if e['role'] == 'notes')['photo_variant'], 'studio')

if __name__ == '__main__':
    unittest.main()

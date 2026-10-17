"""automatic-input-copies-r1 bundles stay protected from every local cleanup owner until root retires them.

Real bundles are staged by input_sheets.auto_contract in temporary projects (data/references and outputs). Cleanup
runs through the real reusable_inputs discovery, completed_artifact_cleanup.apply and output_archive routes. Retirement
is proved by the real output_archive.current_cleanup_binding -> first_try_cleanup.binding over real sqlite rows (events,
workers, slot transfers, cloud receipts), using the existing binding-safety fixture, which stubs only its system
boundaries (authority, current_job, fingerprint, photo_set roles, card requirement)."""
import contextlib, hashlib, json, os, sqlite3, sys, tempfile, unittest
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import image_request as request
import input_sheets as sheets
import output_archive as archive
import reusable_inputs
import completed_artifact_cleanup as leaf
from test_completed_cleanup_safety import ApplyTestBase, OBSOLETE_REV
from test_first_try_cleanup_binding_safety import BindingTestBase, JOB as PROOF_JOB, make_pin_file
from test_reusable_input_protection import DeliveredBase, MORNING, JOB
from tests.test_automatic_input_copies import ANTIGONA, policy, tree
from tests.test_input_copies import grouped

FIELD = reusable_inputs.AUTO_FIELD
KEPT = reusable_inputs.KEPT_FIELD


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def make_bundle(root, area, role='hero', cap=None, name='contract.json', job=None):
    """A real staged automatic bundle beside a grouped contract at root/area; returns (source, derived, folder)."""
    sub = root / area
    sub.mkdir(parents=True, exist_ok=True)
    path, d = grouped(sub, ANTIGONA, role, fmt='PNG')
    prefix = area.rstrip('/') + '/'
    for v in d['variant_group']['variants']:
        for r in v['identity']['references']:
            r['path'] = prefix + r['path']
    for key in ('source', 'stock_check'):
        d['variant_group']['availability'][key]['path'] = prefix + d['variant_group']['availability'][key]['path']
    d['handbag_identity'] = d['variant_group']['variants'][0]['identity']
    if job:
        d['job'] = job
    target = sub / name
    if target != path:
        path.unlink()
    target.write_text(json.dumps(d))
    if not (root / sheets.POLICY_PATH).exists():
        policy(root)
    with patch.object(sheets, 'AUTO_SHEET_PIXELS', cap or sheets.AUTO_SHEET_PIXELS):
        derived, created = sheets.auto_contract(target, root)
    return target, derived, created[0][0]


def dependencies(root, source, derived, folder):
    m = json.loads((folder / 'manifest.json').read_text())
    paths = {folder / 'derivation.json', folder / 'manifest.json', source, derived, root / sheets.POLICY_PATH}
    paths |= {root / o['path'] for o in m['originals']}
    paths |= {folder / c['path'] for c in m['copies']} | {folder / s['path'] for s in m['sheets']}
    return {os.path.normpath(str(p)) for p in paths}


def independent(root, source, folder):
    """Authentic originals, source draft and standing policy: protected regardless of retirement."""
    m = json.loads((folder / 'manifest.json').read_text())
    paths = {source, root / sheets.POLICY_PATH} | {root / o['path'] for o in m['originals']}
    return {os.path.normpath(str(p)) for p in paths}


def fields(entry, receipt):
    return {d['field'] for d in entry['declared_by'] if os.path.normpath(str(d['source'])) == os.path.normpath(str(receipt))}


def member(p, basis='test-obsolete-trace'):
    st = p.lstat()
    return {'path': str(p), 'device': st.st_dev, 'inode': st.st_ino, 'size': st.st_size, 'mtime_ns': st.st_mtime_ns,
            'ctime_ns': st.st_ctime_ns, 'sha256': sha(p), 'allocated_bytes': st.st_size, 'artifact_basis': basis}


class Project(unittest.TestCase):
    def project(self):
        td = tempfile.TemporaryDirectory()
        self.addCleanup(td.cleanup)
        return Path(td.name).resolve()


class DiscoveryTests(Project):
    def test_every_dependency_class_is_declared_in_references_and_outputs(self):
        for area, cap in (('data/references/run-a/prep', None), ('outputs/2026-10-14-midday/prep', 1_600_000)):
            with self.subTest(area=area):
                root = self.project()
                source, derived, folder = make_bundle(root, area, cap=cap)
                m = json.loads((folder / 'manifest.json').read_text())
                self.assertEqual(bool(m['copies']), cap is not None)
                expected = dependencies(root, source, derived, folder)
                declared = reusable_inputs.discover(root)
                self.assertLessEqual(expected, set(declared))
                kept = independent(root, source, folder)
                for p in expected:  # every declaration is pinned and exact, named by this receipt
                    self.assertTrue(declared[p]['sha256'] == {sha(p)})
                    prefix = KEPT if p in kept else FIELD
                    self.assertTrue(all(d['field'].startswith(prefix) for d in declared[p]['declared_by']))
                unrelated = root / area / 'brand-variants.html'
                self.assertNotIn(str(unrelated), declared)  # no broad folder or filename protection

    def test_data_references_gains_no_notes_spec_scanning(self):
        root = self.project()
        art = root / 'data/references/run-a/orris.png'
        art.parent.mkdir(parents=True)
        art.write_bytes(b'art')
        (root / 'data/references/run-a/spec.json').write_text(json.dumps({'layers': [{'notes': [{'png': str(art)}]}]}))
        self.assertNotIn(str(art), reusable_inputs.discover(root))
        # a registered root inside data/references keeps its existing spec scanning
        self.assertIn(str(art), reusable_inputs.discover(root, extra_roots=[root / 'data/references/run-a']))

    def test_damaged_missing_or_linked_receipts_protect_the_whole_bundle_and_its_contract(self):
        def truncate(r): r.write_text(r.read_text()[:40])
        def non_object(r): r.write_text('[]')
        def foreign(r): r.write_text(json.dumps({**json.loads(r.read_text()), 'schema': 'other'}))
        def linked(r):
            outside = r.parent.parent.parent / 'elsewhere.json'
            outside.write_text(r.read_text()); r.unlink(); r.symlink_to(outside)
        def missing(r): r.unlink()
        for damage in (truncate, non_object, foreign, linked, missing):
            with self.subTest(damage=damage.__name__):
                root = self.project()
                source, derived, folder = make_bundle(root, 'data/references/run-a/prep')
                damage(folder / 'derivation.json')
                declared = reusable_inputs.discover(root)
                files = {os.path.normpath(str(p)) for p in folder.rglob('*') if p.is_file() and not p.is_symlink()}
                self.assertTrue(files)
                self.assertLessEqual(files | {str(derived)}, set(declared))
                self.assertTrue(all(any(d['field'].startswith(FIELD + 'unverified') for d in declared[p]['declared_by'])
                                    for p in files))

    def test_changed_manifest_holds_every_cleanup(self):
        # the originals outside the bundle are only listed in the manifest: once it changes, nothing knows them
        root = self.project()
        source, derived, folder = make_bundle(root, 'data/references/run-a/prep', cap=1_600_000)
        manifest = folder / 'manifest.json'
        manifest.write_text(manifest.read_text().replace('"copies"', '"copies" ', 1))
        with self.assertRaisesRegex(ValueError, 'provenance is unverifiable'):
            reusable_inputs.discover(root)


class RefreshTests(Project):
    def test_deletion_boundary_sees_new_changed_and_unretired_bundles(self):
        root = self.project()
        (root / 'outputs').mkdir()
        index = reusable_inputs.discover(root)  # data/references does not exist yet
        source, derived, folder = make_bundle(root, 'data/references/run-a/prep')
        self.assertIn(str(folder / 'sheet-1.png'), reusable_inputs.refresh(root, index))
        # manifest rewritten after discovery, receipt and directories unchanged
        index = reusable_inputs.discover(root)
        manifest = folder / 'manifest.json'
        manifest.write_text(manifest.read_text().replace('"sheets"', '"sheets" ', 1))
        with self.assertRaisesRegex(ValueError, 'provenance is unverifiable'):  # the deletion boundary holds too
            reusable_inputs.refresh(root, index)
        # a new bundle beside an already indexed one
        root = self.project()
        make_bundle(root, 'data/references/run-a/prep')
        index = reusable_inputs.discover(root)
        _, _, second = make_bundle(root, 'data/references/run-a/prep', role='studio_alt', name='contract-alt.json')
        self.assertIn(str(second / 'sheet-1.png'), reusable_inputs.refresh(root, index))


class LeafCohortLifecycleTests(ApplyTestBase):
    def apply_members(self, members, roots, journal='auto.jsonl'):
        pin = self.make_manifest(members, name=journal + '.manifest.json')
        return leaf.apply(self.store, manifest=pin, authorization=self.auth_pin, registered_roots=roots,
                          journal=str(self.journal_dir / journal), desktop_lock=None)

    def test_active_bundle_cannot_be_deleted_even_when_enrolled(self):
        source, derived, folder = make_bundle(self.root, 'data/references/run-a/prep')
        run = self.root / 'data/references/run-a'
        targets = [folder / 'sheet-1.png', folder / 'sheet-2.png', folder / 'manifest.json', folder / 'derivation.json', derived]
        trace = run / 'trace.txt'
        trace.write_text('disposable')
        for name, chosen in (('one sheet', targets[:1]), ('whole bundle', targets), ('mixed with a trace', [trace, targets[0]])):
            with self.subTest(enrolled=name):
                before = {str(p): sha(p) for p in chosen}
                with self.assertRaisesRegex(ValueError, 'Reusable library input is not disposable'):
                    self.apply_members([member(p) for p in chosen], [str(run)], journal=name.replace(' ', '-') + '.jsonl')
                self.assertEqual({str(p): sha(p) for p in chosen}, before)
                self.assertFalse((self.journal_dir / (name.replace(' ', '-') + '.jsonl')).exists())
        alias = run / 'alias.png'
        os.link(folder / 'sheet-1.png', alias)  # a hardlink is the same protected file
        with self.assertRaisesRegex(ValueError, 'Reusable library input is not disposable'):
            self.apply_members([member(alias)], [str(run)], journal='alias.jsonl')
        self.assertTrue(all(p.exists() for p in targets))


class ArchiveLifecycleTests(DeliveredBase):
    def test_mixed_job_folder_keeps_active_bundle_and_tombstone_releases_after_retirement(self):
        source, derived, folder = make_bundle(self.root, JOB + '/prep')
        expected = dependencies(self.root, source, derived, folder) - {os.path.normpath(str(self.root / sheets.POLICY_PATH))}
        result = archive.cleanup_delivered_outputs(self.store)
        self.assertEqual([j['status'] for j in result['jobs']], ['removed'])
        self.assertFalse(self.hero.exists())  # ordinary delivered leaves still go
        self.assertTrue(all(os.path.exists(p) for p in expected))  # every active bundle dependency stays
        kept = {os.path.normpath(str(self.root / x['path'])): x for x in archive.record(self.store, MORNING)['retained_library_inputs']}
        self.assertLessEqual(expected, set(kept))
        self.assertTrue(all(d['field'].startswith((FIELD, KEPT)) for p in expected for d in kept[p]['declared_by']))
        self.assertLessEqual(expected, set(reusable_inputs.discover(self.root, store=self.store)))  # both protect
        # a retirement entry backed only by this suite's stubbed archive binding (not a technical completion proof)
        # releases nothing: only the real first-try completion proof can
        plan = self.write_json('data/state/pins/plan.json', {'job': MORNING})
        receipt = folder / 'derivation.json'
        self.write_json(reusable_inputs.COMPLETION, {'revision': reusable_inputs.COMPLETION_REVISION, 'jobs': {
            '2026-10-14-midday': {'root_registered': True, 'no_active_production': True, 'quality_pass_claimed': False,
                                  'required_slot_plan': {'path': str(plan), 'sha256': sha(plan)},
                                  'retired_automatic_input_bundles': [{
                                      'receipt': {'path': str(receipt), 'sha256': sha(receipt)},
                                      'derived': {'path': str(derived), 'sha256': sha(derived)},
                                      'completion_plan': {'path': str(plan), 'sha256': sha(plan)}}]}}})
        self.assertLessEqual(expected, set(reusable_inputs.discover(self.root, store=self.store)))


class CompletionProofRetirementTests(BindingTestBase):
    """Bundles of the fixture's job, retired only through the real store-aware completion proof."""
    def setUp(self):
        super().setUp()
        self.store.inputs = lambda: ({'jobs': [{'id': PROOF_JOB, **self.raw}]}, self.cfg)
        with contextlib.closing(sqlite3.connect(str(self.db_path))) as c, c:
            for t in self.transfers:
                c.execute('INSERT INTO desktop_slots VALUES (?,?,?)', (PROOF_JOB, t['slot'], t['id']))
        self.source, self.derived, self.folder = make_bundle(self.root, 'outputs/batch/prep', job=PROOF_JOB)
        self.sheet = str(self.folder / 'sheet-1.png')

    def entry(self, folder=None, derived=None, **change):
        receipt = (folder or self.folder) / 'derivation.json'
        e = {'receipt': {'path': str(receipt), 'sha256': sha(receipt)},
             'derived': {'path': str(derived or self.derived), 'sha256': sha(derived or self.derived)},
             'completion_plan': self.plan_pin}
        e.update(change)
        return e

    def retire(self, *entries, **record):
        self.enrollment['jobs'][PROOF_JOB].update({'retired_automatic_input_bundles': list(entries), **record})
        (self.root / reusable_inputs.COMPLETION).write_text(json.dumps(self.enrollment))

    def sql(self, statement, *args):
        with contextlib.closing(sqlite3.connect(str(self.db_path))) as c, c:
            c.execute(statement, args)

    def test_real_completion_proof_releases_only_the_exact_retired_bundle(self):
        self.assertTrue(archive.current_cleanup_binding(self.store, PROOF_JOB, self.transfers)['technical_availability_complete'])
        other_src, other_derived, other_folder = make_bundle(self.root, 'outputs/batch/prep', role='studio_alt',
                                                             name='contract-alt.json', job=PROOF_JOB)
        mine = dependencies(self.root, self.source, self.derived, self.folder)
        theirs = dependencies(self.root, other_src, other_derived, other_folder)
        self.retire(self.entry())
        self.assertLessEqual(mine, set(reusable_inputs.discover(self.root)))  # no Store: no proof, nothing retires
        declared = reusable_inputs.discover(self.root, store=self.store)
        released = mine - theirs - independent(self.root, self.source, self.folder)
        self.assertTrue(released)
        self.assertFalse(released & set(declared))
        self.assertLessEqual(independent(self.root, self.source, self.folder), set(declared))
        self.assertLessEqual(theirs, set(declared))  # the active sibling keeps shared originals and policy protected

    def test_stale_active_partial_or_forged_evidence_keeps_protection(self):
        cases = {
            'reserved transfer': lambda: self.sql("UPDATE desktop_transfers SET status='reserved' WHERE id='tid-hero:square'"),
            'unhandled event': lambda: self.sql('INSERT INTO events (job,action,payload,created) VALUES (?,?,?,?)',
                                                PROOF_JOB, 'feedback', '{}', '2026-01-01'),
            'running worker': lambda: self.sql('INSERT INTO worker VALUES (?,?)', PROOF_JOB, json.dumps({'status': 'running'})),
            'pending first-try production': lambda: (self.root / 'data/state/first-try-delivery-pending.json').write_text('{}'),
            'current row changed': lambda: setattr(self.store, 'inputs', lambda: (
                {'jobs': [{'id': PROOF_JOB, **self.raw, 'brief_revision': 'br2'}]}, self.cfg)),
            'review changed': lambda: (self.root / f'data/state/reviews/{PROOF_JOB}.json').write_text('{"changed": true}'),
            'cloud receipt not verified': lambda: self.sql("UPDATE desktop_transfers SET status='handed_to_drive' WHERE id='tid-detail:square'"),
            'entry names another plan': lambda: self.retire(self.entry(completion_plan={**self.plan_pin, 'sha256': '0' * 64})),
            'receipt changed after retirement': lambda: (self.folder / 'derivation.json').write_text(
                (self.folder / 'derivation.json').read_text().replace('"note"', '"note" ', 1)),
            'boolean as integer': lambda: self.retire(self.entry(), root_registered=1),
            'no entry': lambda: self.retire(),
        }
        for name, make_stale in cases.items():
            with self.subTest(case=name):
                self.setUp()
                self.retire(self.entry())
                self.assertNotIn(self.sheet, reusable_inputs.discover(self.root, store=self.store))  # baseline releases
                make_stale()
                self.assertIn(self.sheet, reusable_inputs.discover(self.root, store=self.store))

    def test_a_binding_without_technical_completion_never_retires(self):
        self.retire(self.entry())
        for proof in ({'completion_plan': self.plan_pin}, {'completion_plan': self.plan_pin, 'technical_availability_complete': 1}):
            with patch.object(reusable_inputs, '_completion_proof', return_value=proof):
                self.assertIn(self.sheet, reusable_inputs.discover(self.root, store=self.store))

    def test_forged_receipt_job_keeps_protection(self):
        r = self.folder / 'derivation.json'
        r.write_text(json.dumps({**json.loads(r.read_text()), 'job': 'another-job'}))
        self.retire(self.entry())
        self.assertIn(self.sheet, reusable_inputs.discover(self.root, store=self.store))

    def test_boundary_refresh_reproves_and_tombstones_release_only_under_the_same_proof(self):
        expected = dependencies(self.root, self.source, self.derived, self.folder)
        kept = reusable_inputs.protected_within(self.root, ['outputs/batch/prep'], reusable_inputs.discover(self.root))
        tomb = self.root / 'data/state/output-archives/batch.json'
        tomb.parent.mkdir(parents=True, exist_ok=True)
        tomb.write_text(json.dumps({'retained_library_inputs': [kept[k] for k in sorted(kept)]}))
        self.retire(self.entry())
        index = reusable_inputs.discover(self.root, store=self.store)
        self.assertFalse(expected & {p for p in index if p in expected and str(self.root / 'outputs/batch/prep') in p
                                     and 'orig-' not in p and 'contract' not in p})
        self.assertNotIn(self.sheet, index)  # bundle and tombstone both released by the proof
        self.assertIn(self.sheet, reusable_inputs.discover(self.root))  # the tombstone still protects without a Store
        self.sql('INSERT INTO events (job,action,payload,created) VALUES (?,?,?,?)', PROOF_JOB, 'feedback', '{}', '2026-01-02')
        self.assertIn(self.sheet, reusable_inputs.refresh(self.root, index, store=self.store))  # re-proved at the boundary
        self.assertIn(self.sheet, reusable_inputs.discover(self.root, store=self.store))

    def test_retired_bundle_still_protects_originals_and_policy_independently(self):
        receipt = self.folder / 'derivation.json'
        kept = independent(self.root, self.source, self.folder)
        disposable = dependencies(self.root, self.source, self.derived, self.folder) - kept
        self.assertTrue(disposable and {self.sheet, str(receipt), str(self.derived)} <= disposable)
        active = reusable_inputs.protected_within(self.root, ['outputs/batch/prep'], reusable_inputs.discover(self.root))
        policy = os.path.normpath(str(self.root / sheets.POLICY_PATH))  # outside this registered area
        self.assertLessEqual((kept | disposable) - {policy}, {os.path.normpath(str(self.root / v['path'])) for v in active.values()})
        tomb = self.root / 'data/state/output-archives/batch.json'
        tomb.parent.mkdir(parents=True, exist_ok=True)  # durable record written while the bundle was still active
        tomb.write_text(json.dumps({'retained_library_inputs': [active[k] for k in sorted(active)]}))
        self.retire(self.entry())
        index = reusable_inputs.discover(self.root, store=self.store)
        self.assertFalse(disposable & set(index))  # copies, sheets, manifest, derivation and derived contract release
        for p in kept:  # originals, source draft and policy stay declared by the retired bundle itself
            self.assertTrue(fields(index[p], receipt) and all(f.startswith(KEPT) for f in fields(index[p], receipt)))
        tomb.unlink()  # independent of the durable record too
        self.assertLessEqual(kept, set(reusable_inputs.discover(self.root, store=self.store)))
        (self.root / 'data/state/cleanup-retained-receipts').mkdir(parents=True, exist_ok=True)
        auth = make_pin_file(self.pins, 'cleanup-auth.json', {'revision': 'completed-job-local-cleanup-r1'})
        original = Path(sorted(kept - {os.path.normpath(str(self.source)), policy})[0])
        pin = make_pin_file(self.pins, 'original.json', {'revision': OBSOLETE_REV, 'no_deletions': True,
                                                         'count': 1, 'members': [member(original)]})
        with patch('desktop_prepared_delivery.require_lock'), patch('output_archive.active_files', return_value=set()), \
                self.assertRaisesRegex(ValueError, 'Reusable library input is not disposable'):
            leaf.apply(self.store, manifest=pin, authorization=auth, registered_roots=[str(original.parent)],
                       journal=str(self.root / 'data/state/cleanup-retained-receipts/original.jsonl'), desktop_lock=None)
        self.assertTrue(original.exists())

    def test_retired_bundle_losing_provenance_outside_its_cleanup_still_holds(self):
        self.retire(self.entry())
        manifest = self.folder / 'manifest.json'
        manifest.unlink()  # gone without any cleanup journal: nobody persisted the originals
        with self.assertRaisesRegex(ValueError, 'provenance is unverifiable'):
            reusable_inputs.discover(self.root, store=self.store)
        receipt = self.folder / 'derivation.json'
        receipt.write_text(receipt.read_text() + ' ')  # changed receipt: no longer the retired one
        with self.assertRaisesRegex(ValueError, 'provenance is unverifiable'):
            reusable_inputs.discover(self.root, store=self.store)
        receipt.unlink()  # and gone without a journal either
        with self.assertRaisesRegex(ValueError, 'provenance is unverifiable'):
            reusable_inputs.discover(self.root, store=self.store)

    def test_manifest_only_retirement_cleanup_keeps_originals_protected(self):
        (self.root / 'data/state/cleanup-retained-receipts').mkdir(parents=True, exist_ok=True)
        auth = make_pin_file(self.pins, 'cleanup-auth.json', {'revision': 'completed-job-local-cleanup-r1'})
        manifest = self.folder / 'manifest.json'
        originals = {os.path.normpath(str(self.root / o['path'])) for o in json.loads(manifest.read_text())['originals']}
        self.retire(self.entry())
        pin = make_pin_file(self.pins, 'manifest-only.json', {'revision': OBSOLETE_REV, 'no_deletions': True,
                                                             'count': 1, 'members': [member(manifest)]})
        with patch('desktop_prepared_delivery.require_lock'), patch('output_archive.active_files', return_value=set()):
            leaf.apply(self.store, manifest=pin, authorization=auth, registered_roots=[str(self.root / 'outputs/batch/prep')],
                       journal=str(self.root / 'data/state/cleanup-retained-receipts/manifest-only.jsonl'), desktop_lock=None)
        self.assertFalse(manifest.exists()); self.assertTrue((self.folder / 'derivation.json').exists())
        declared = reusable_inputs.discover(self.root, store=self.store)  # receipt kept, manifest gone: no hold
        self.assertLessEqual(originals, set(declared))  # recorded by the cleanup before it deleted the manifest

    def test_leaf_cohort_refuses_active_bundle_and_prunes_it_only_after_the_proof(self):
        (self.root / 'data/state/cleanup-retained-receipts').mkdir(parents=True, exist_ok=True)
        auth = make_pin_file(self.pins, 'cleanup-auth.json', {'revision': 'completed-job-local-cleanup-r1'})
        run = self.root / 'outputs/batch/prep'
        targets = [self.folder / 'sheet-1.png', self.folder / 'manifest.json', self.folder / 'derivation.json', self.derived]

        def apply(journal):
            pin = make_pin_file(self.pins, journal + '.json', {'revision': OBSOLETE_REV, 'no_deletions': True,
                                                               'count': len(targets), 'members': [member(p) for p in targets]})
            with patch('desktop_prepared_delivery.require_lock'), patch('output_archive.active_files', return_value=set()):
                return leaf.apply(self.store, manifest=pin, authorization=auth, registered_roots=[str(run)],
                                  journal=str(self.root / 'data/state/cleanup-retained-receipts' / (journal + '.jsonl')),
                                  desktop_lock=None)

        with self.assertRaisesRegex(ValueError, 'Reusable library input is not disposable'):
            apply('active')
        self.assertTrue(all(p.exists() for p in targets))
        self.retire(self.entry())
        originals = [self.root / o['path'] for o in json.loads((self.folder / 'manifest.json').read_text())['originals']]
        apply('retired')
        self.assertFalse(any(p.exists() for p in targets))
        self.assertTrue(self.source.exists() and (self.root / sheets.POLICY_PATH).exists())  # never enrolled, never pruned
        # the leftover bundle folder no longer holds cleanup, and what was kept stays protected
        declared = reusable_inputs.discover(self.root, store=self.store)
        self.assertLessEqual({str(self.source), str(self.root / sheets.POLICY_PATH)}, set(declared))
        self.assertLessEqual({os.path.normpath(str(p)) for p in originals}, set(declared))


class RequestIdPreviewTests(Project):
    def test_request_id_names_the_derived_contract_and_writes_nothing(self):
        root = self.project()
        path, d = grouped(root, ANTIGONA, fmt='PNG')
        self.assertIsNone(sheets.auto_preview(path, root))  # no adopted policy: source compiles as before
        policy(root)
        before = tree(root)
        derived = sheets.auto_preview(path, root)
        self.assertEqual(derived, sheets._names(path.resolve(), path.read_bytes())[0])
        self.assertEqual(tree(root), before)
        with patch.object(request, 'ROOT', root), patch.object(sys, 'argv', ['image_request.py', 'request-id', str(path)]):
            with self.assertRaises(SystemExit) as caught:
                request.main()
        self.assertIn('automatic derived contract ' + os.path.relpath(derived, root), str(caught.exception))
        self.assertEqual(tree(root), before)
        sheets.auto_contract(path, root)
        self.assertEqual(sheets.auto_preview(path, root), derived)  # reused bundle verified read-only
        folder = sheets._names(path.resolve(), path.read_bytes())[1]
        (folder / 'derivation.json').unlink()
        with self.assertRaisesRegex(ValueError, 'incomplete or inconsistent'):
            sheets.auto_preview(path, root)
        marked = {**d, 'input_sheets': {'revision': sheets.REVISION}}
        path.write_text(json.dumps(marked))
        self.assertIsNone(sheets.auto_preview(path, root))  # existing markers keep their route


if __name__ == '__main__':
    unittest.main()

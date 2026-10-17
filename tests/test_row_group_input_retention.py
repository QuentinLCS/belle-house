"""automatic-input-copies-r2 (row_product_group) bundles get the same cleanup retention as r1 bundles.

Real r2 bundles are staged by input_sheets.auto_contract from a joint row contract in temporary projects. Discovery,
refresh and retirement run through the real reusable_inputs routes; retirement is proved by the real
output_archive.current_cleanup_binding -> first_try_cleanup.binding over the existing binding-safety fixture (which
stubs only its system boundaries). r1 bundles keep their existing behaviour."""
import contextlib, json, os, sqlite3, sys, tempfile, unittest
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import input_sheets as sheets
import reusable_inputs
import completed_artifact_cleanup as leaf
from test_completed_cleanup_safety import ApplyTestBase
import test_first_try_cleanup_binding_safety as binding_fixture
from test_first_try_cleanup_binding_safety import BindingTestBase
from tests.test_automatic_input_cleanup import sha, make_bundle, dependencies, fields, member
from tests.test_row_product_group import JOB as PROOF_JOB, joint, picture, write_policy

FIELD = reusable_inputs.AUTO_FIELD
KEPT = reusable_inputs.KEPT_FIELD
R2 = sheets.AUTO_ROW_REVISION


def make_row_bundle(root, area, role='studio', name='contract.json', job=None):
    """A real staged r2 bundle beside a joint row contract at root/area; returns (source, derived, folder)."""
    sub = root / area
    sub.mkdir(parents=True, exist_ok=True)
    d = joint(sub, role, 2, 3)  # 6 originals + creative + guide: over the five-input limit
    prefix = area.rstrip('/') + '/'
    for i, x in enumerate(d['product_inputs']):  # contract-relative
        x['sha256'] = picture(sub / x['path'], (40 + i, 30), i)
    for m in d['row_product_group']['members']:  # root-relative identity evidence
        for r in m['identity']['references']:
            r['sha256'] = sha(sub / r['path'])
            r['path'] = prefix + r['path']
    d['handbag_identity'] = d['row_product_group']['members'][0]['identity']
    if job:
        d['job'] = job
    target = sub / name
    target.write_text(json.dumps(d))
    if not (root / sheets.POLICY_PATH_R2).exists():
        write_policy(root, R2)
    derived, created = sheets.auto_contract(target, root)
    assert created and f'.{R2}-' in derived.name, derived
    return target, derived, created[0][0]


def independent(root, source, folder):
    """Authentic originals, source draft and the r2 standing policy: protected regardless of retirement."""
    m = json.loads((folder / 'manifest.json').read_text())
    paths = {source, root / sheets.POLICY_PATH_R2} | {root / o['path'] for o in m['originals']}
    return {os.path.normpath(str(p)) for p in paths}


def row_dependencies(root, source, derived, folder):
    m = json.loads((folder / 'manifest.json').read_text())
    paths = {folder / 'derivation.json', folder / 'manifest.json', derived} | independent(root, source, folder)
    paths |= {folder / c['path'] for c in m['copies']} | {folder / s['path'] for s in m['sheets']}
    return {os.path.normpath(str(p)) for p in paths}


def bundle_files(folder):
    return {os.path.normpath(str(p)) for p in folder.rglob('*') if p.is_file() and not p.is_symlink()}


class Project(unittest.TestCase):
    def project(self):
        td = tempfile.TemporaryDirectory()
        self.addCleanup(td.cleanup)
        return Path(td.name).resolve()


class ConstantsTests(unittest.TestCase):
    def test_recognized_revisions_and_schema_match_the_writer(self):
        self.assertEqual(reusable_inputs.AUTO_REVISIONS,
                         (sheets.AUTO_REVISION, sheets.AUTO_ROW_REVISION, sheets.AUTO_ADDITIONAL_REVISION))
        self.assertEqual(reusable_inputs.AUTO_RECEIPT, sheets.DERIVATION_SCHEMA)


class DiscoveryTests(Project):
    def test_valid_r2_bundle_declares_every_dependency_exactly(self):
        for area in ('data/references/run-a/prep', 'outputs/2026-10-21-midday/prep'):
            with self.subTest(area=area):
                root = self.project()
                source, derived, folder = make_row_bundle(root, area)
                receipt = folder / 'derivation.json'
                self.assertEqual(json.loads(receipt.read_text())['revision'], R2)
                expected = row_dependencies(root, source, derived, folder)
                declared = reusable_inputs.discover(root)
                self.assertLessEqual(expected, set(declared))
                kept = independent(root, source, folder)
                for p in expected:  # pinned, exact and named by this receipt only
                    self.assertEqual(declared[p]['sha256'], {sha(p)})
                    prefix = KEPT if p in kept else FIELD
                    self.assertTrue(fields(declared[p], receipt))
                    self.assertTrue(all(f.startswith(prefix) for f in fields(declared[p], receipt)), p)
                # the r2 derived contract outside the bundle is declared as a pinned disposable member, not unverified
                self.assertEqual(fields(declared[str(derived)], receipt), {FIELD + 'derived'})
                self.assertTrue(all('unverified' not in d['field'] for v in declared.values() for d in v['declared_by']))

    def test_malformed_unknown_or_mismatched_r2_receipt_holds_bundle_and_known_siblings(self):
        outside = {}

        def truncate(r): r.write_text(r.read_text()[:40])
        def non_object(r): r.write_text('[]')
        def foreign_schema(r): r.write_text(json.dumps({**json.loads(r.read_text()), 'schema': 'other'}))
        def unknown_revision(r): r.write_text(json.dumps({**json.loads(r.read_text()), 'revision': 'automatic-input-copies-r3'}))
        def missing_marker(r):
            data = json.loads(r.read_text()); data.pop('marker'); r.write_text(json.dumps(data))
        def r1_name(r):  # an r2 receipt naming the r1 sibling is not a recognized pair
            data = json.loads(r.read_text())
            data['derived']['path'] = data['derived']['path'].replace(R2, sheets.AUTO_REVISION)
            r.write_text(json.dumps(data))
        def external_path(r):  # an unverified receipt never makes an outside path trusted or declared
            data = json.loads(r.read_text())
            target = r.parents[3] / 'elsewhere.json'
            target.write_text('{}')
            outside['path'] = os.path.normpath(str(target))
            data['derived'] = {'path': str(target), 'sha256': sha(target)}
            r.write_text(json.dumps(data))
        def linked(r):
            other = r.parents[3] / 'linked.json'
            other.write_text(r.read_text()); r.unlink(); r.symlink_to(other)
        def missing(r): r.unlink()
        for damage in (truncate, non_object, foreign_schema, unknown_revision, missing_marker, r1_name, external_path,
                       linked, missing):
            with self.subTest(damage=damage.__name__):
                outside.clear()
                root = self.project()
                source, derived, folder = make_row_bundle(root, 'data/references/run-a/prep')
                r1_sibling = derived.with_name(derived.name.replace(R2, sheets.AUTO_REVISION))
                r1_sibling.write_text('{}')  # a known r1 sibling with the same stem and tag is held too
                damage(folder / 'derivation.json')
                declared = reusable_inputs.discover(root)
                files = bundle_files(folder)
                self.assertTrue(files)
                self.assertLessEqual(files | {str(derived), str(r1_sibling)}, set(declared))
                for p in files | {str(derived), str(r1_sibling)}:
                    self.assertTrue(any(d['field'].startswith(FIELD + 'unverified') for d in declared[p]['declared_by']))
                if outside:
                    self.assertNotIn(outside['path'], declared)
                # source draft and native originals live outside the bundle: never taken from the bad receipt, they are
                # recovered from the draft beside the bundle and the bundle's own manifest
                kept = {p for p, v in declared.items() if any(d['field'].startswith(KEPT) for d in v['declared_by'])}
                self.assertEqual(kept, independent(root, source, folder) - {os.path.normpath(str(root / sheets.POLICY_PATH_R2))})

    def test_changed_r2_manifest_protects_every_bundle_file_and_the_derived_contract(self):
        root = self.project()
        source, derived, folder = make_row_bundle(root, 'data/references/run-a/prep')
        manifest = folder / 'manifest.json'
        manifest.write_text(manifest.read_text().replace('"copies"', '"copies" ', 1))
        declared = reusable_inputs.discover(root)
        self.assertLessEqual(bundle_files(folder) | {str(derived)}, set(declared))
        self.assertIn(os.path.normpath(str(root / sheets.POLICY_PATH_R2)), declared)  # policy independent of manifest


class R1UnchangedTests(Project):
    def test_valid_r1_bundle_declarations_are_unchanged(self):
        root = self.project()
        source, derived, folder = make_bundle(root, 'data/references/run-a/prep')
        declared = reusable_inputs.discover(root)
        expected = dependencies(root, source, derived, folder)
        self.assertEqual({p for p, v in declared.items()
                          if fields(v, folder / 'derivation.json')}, expected)
        self.assertFalse(any(R2 in p for p in declared))

    def test_r1_receipt_keeps_its_historical_derived_check(self):
        """r1 never gained the r2 sibling-name check: a pinned r1 receipt naming another derived path verifies as before."""
        root = self.project()
        source, derived, folder = make_bundle(root, 'data/references/run-a/prep')
        moved = derived.with_name('renamed.json')
        moved.write_bytes(derived.read_bytes())
        receipt = folder / 'derivation.json'
        data = json.loads(receipt.read_text())
        data['derived']['path'] = str(moved.relative_to(root))
        receipt.write_text(json.dumps(data))
        declared = reusable_inputs.discover(root)
        self.assertEqual(fields(declared[str(moved)], receipt), {FIELD + 'derived'})
        self.assertTrue(all('unverified' not in d['field'] for v in declared.values() for d in v['declared_by']))

    def test_damaged_r1_receipt_still_holds_its_r1_sibling(self):
        root = self.project()
        source, derived, folder = make_bundle(root, 'data/references/run-a/prep')
        (folder / 'derivation.json').write_text('[]')
        declared = reusable_inputs.discover(root)
        self.assertLessEqual(bundle_files(folder) | {str(derived)}, set(declared))


class RefreshTests(Project):
    def test_boundary_refresh_sees_new_and_damaged_r2_bundles(self):
        root = self.project()
        (root / 'outputs').mkdir()
        index = reusable_inputs.discover(root)
        source, derived, folder = make_row_bundle(root, 'outputs/batch/prep')
        fresh = reusable_inputs.refresh(root, index)
        self.assertLessEqual(row_dependencies(root, source, derived, folder), set(fresh))
        index = reusable_inputs.discover(root)
        receipt = folder / 'derivation.json'
        receipt.write_text(json.dumps({**json.loads(receipt.read_text()), 'revision': 'unknown'}))
        fresh = reusable_inputs.refresh(root, index)
        self.assertTrue(any(d['field'] == FIELD + 'unverified_bundle.derived' for d in fresh[str(derived)]['declared_by']))

    def test_unverified_bundle_keeps_source_draft_and_originals_or_holds(self):
        root = self.project()
        source, derived, folder = make_row_bundle(root, 'outputs/batch/prep')
        kept = independent(root, source, folder) - {os.path.normpath(str(root / sheets.POLICY_PATH_R2))}
        (folder / 'derivation.json').write_text('{not json')
        self.assertLessEqual(kept, set(reusable_inputs.discover(root)))
        manifest = folder / 'manifest.json'
        good = manifest.read_bytes()
        # readable but incomplete or changed manifests no longer match the derived contract's pin: cleanup holds
        for damaged in (b'{not json', b'{"originals": []}', b'{"originals": [{"path": null}]}'):
            with self.subTest(manifest=damaged):
                manifest.write_bytes(damaged)
                with self.assertRaisesRegex(ValueError, 'provenance is unverifiable'):
                    reusable_inputs.discover(root)
        manifest.write_bytes(good)
        derived.unlink()  # nothing independent pins the manifest any more
        with self.assertRaisesRegex(ValueError, 'provenance is unverifiable'):
            reusable_inputs.discover(root)


class LeafCohortTests(ApplyTestBase):
    def test_active_r2_derived_contract_and_bundle_cannot_be_deleted(self):
        source, derived, folder = make_row_bundle(self.root, 'data/references/run-a/prep')
        run = self.root / 'data/references/run-a'
        for name, chosen in (('derived contract', [derived]), ('sheet', [sorted(folder.glob('sheet-*.png'))[0]]),
                             ('source draft', [source])):
            with self.subTest(enrolled=name):
                before = {str(p): sha(p) for p in chosen}
                journal = name.replace(' ', '-') + '.jsonl'
                pin = self.make_manifest([member(p) for p in chosen], name=journal + '.manifest.json')
                with self.assertRaisesRegex(ValueError, 'Reusable library input is not disposable'):
                    leaf.apply(self.store, manifest=pin, authorization=self.auth_pin, registered_roots=[str(run)],
                               journal=str(self.journal_dir / journal), desktop_lock=None)
                self.assertEqual({str(p): sha(p) for p in chosen}, before)


class CompletionProofRetirementTests(BindingTestBase):
    """An r2 bundle of the fixture's job, retired only through the real store-aware completion proof. The fixture
    reads its JOB at runtime; it is set to the joint child id that row_product_group requires."""
    def setUp(self):
        swap = patch.object(binding_fixture, 'JOB', PROOF_JOB)
        swap.start()
        self.addCleanup(swap.stop)
        super().setUp()
        self.store.inputs = lambda: ({'jobs': [{'id': PROOF_JOB, **self.raw}]}, self.cfg)
        with contextlib.closing(sqlite3.connect(str(self.db_path))) as c, c:
            for t in self.transfers:
                c.execute('INSERT INTO desktop_slots VALUES (?,?,?)', (PROOF_JOB, t['slot'], t['id']))
        self.source, self.derived, self.folder = make_row_bundle(self.root, 'outputs/batch/prep')
        self.receipt = self.folder / 'derivation.json'

    def entry(self, **change):
        e = {'receipt': {'path': str(self.receipt), 'sha256': sha(self.receipt)},
             'derived': {'path': str(self.derived), 'sha256': sha(self.derived)},
             'completion_plan': self.plan_pin}
        e.update(change)
        return e

    def retire(self, *entries):
        self.enrollment['jobs'][PROOF_JOB].update({'retired_automatic_input_bundles': list(entries)})
        (self.root / reusable_inputs.COMPLETION).write_text(json.dumps(self.enrollment))

    def sql(self, statement, *args):
        with contextlib.closing(sqlite3.connect(str(self.db_path))) as c, c:
            c.execute(statement, args)

    def test_proof_releases_only_disposable_members_and_keeps_originals_source_and_policy(self):
        kept = independent(self.root, self.source, self.folder)
        disposable = row_dependencies(self.root, self.source, self.derived, self.folder) - kept
        self.assertIn(str(self.derived), disposable)
        self.retire(self.entry())
        self.assertLessEqual(disposable, set(reusable_inputs.discover(self.root)))  # no Store: nothing retires
        index = reusable_inputs.discover(self.root, store=self.store)
        self.assertFalse(disposable & set(index))
        for p in kept:
            self.assertTrue(fields(index[p], self.receipt))
            self.assertTrue(all(f.startswith(KEPT) for f in fields(index[p], self.receipt)))

    def test_stale_or_mismatched_evidence_keeps_protection(self):
        cases = {
            'unhandled event': lambda: self.sql('INSERT INTO events (job,action,payload,created) VALUES (?,?,?,?)',
                                                PROOF_JOB, 'feedback', '{}', '2026-01-01'),
            'cloud receipt not verified': lambda: self.sql(
                "UPDATE desktop_transfers SET status='handed_to_drive' WHERE id='tid-detail:square'"),
            'entry names another plan': lambda: self.retire(self.entry(completion_plan={**self.plan_pin, 'sha256': '0' * 64})),
            'derived pin differs': lambda: self.retire(self.entry(derived={'path': str(self.derived), 'sha256': '0' * 64})),
            'forged receipt job': lambda: (self.receipt.write_text(json.dumps({**json.loads(self.receipt.read_text()),
                                                                               'job': 'another-job'})),
                                           self.retire(self.entry())),
        }
        for name, make_stale in cases.items():
            with self.subTest(case=name):
                self.setUp()
                self.retire(self.entry())
                self.assertNotIn(str(self.derived), reusable_inputs.discover(self.root, store=self.store))  # baseline
                make_stale()
                self.assertIn(str(self.derived), reusable_inputs.discover(self.root, store=self.store))

    def test_boundary_refresh_reproves_the_r2_retirement(self):
        self.retire(self.entry())
        index = reusable_inputs.discover(self.root, store=self.store)
        self.assertNotIn(str(self.derived), index)
        self.sql('INSERT INTO events (job,action,payload,created) VALUES (?,?,?,?)', PROOF_JOB, 'feedback', '{}', '2026-01-02')
        self.assertIn(str(self.derived), reusable_inputs.refresh(self.root, index, store=self.store))


if __name__ == '__main__':
    unittest.main()

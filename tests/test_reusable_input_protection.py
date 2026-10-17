"""Declared reusable library inputs survive local cleanup; disposable leaves still go.

Real temp Store, sqlite, files and journals. Only system boundaries are mocked
(cloud proof, lsof, desktop lock). Each test owns its tempfile tree only.
"""
import json
import os
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import desktop_delivery as desktop
import output_archive as archive
import reusable_inputs
from dashboard import Store
from test_completed_cleanup_safety import ApplyTestBase, make_artifact, file_sha256
import completed_artifact_cleanup as leaf

MORNING = '2026-10-12-morning'
EVENING = '2026-10-12-evening'
JOB = 'outputs/' + MORNING


def case_insensitive_tmp():
    """Probe the actual temp volume; never assume either case behaviour."""
    with tempfile.TemporaryDirectory() as d:
        Path(d, 'probe.png').write_bytes(b'x')
        return os.path.exists(os.path.join(d, 'PROBE.PNG'))


CASE_INSENSITIVE = case_insensitive_tmp()


class DeliveredBase(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(); self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name).resolve(); self.store = Store(self.root)
        (self.root / 'config').mkdir(); (self.root / 'config/workflow.json').write_text('{}')
        (self.root / 'data').mkdir(exist_ok=True)
        (self.root / 'data/queue.json').write_text(json.dumps({'jobs': [{'id': MORNING}, {'id': EVENING}]}))
        self.tree = self.root / JOB; self.tree.mkdir(parents=True)
        self.hero = self.write(JOB + '/exports/hero.png', b'delivered hero')
        self.art = self.write(JOB + '/note-icons-r1/orriswood.png', b'reusable orris art')
        self.prompt = self.write(JOB + '/note-icons-r1/orriswood-prompt.txt', b'trace')
        self.preview = self.write(JOB + '/edge-preview.jpg', b'preview')
        with self.store.connect() as c: desktop.init(c)
        sha = desktop.sha(self.hero)
        body = {'job': MORNING, 'slot': 'hero:feed', 'signature': 'current', 'sha256': sha, 'source': str(self.hero),
                'remote_id': 'remote-hero', 'parent_id': 'parent', 'destination': str(self.root / 'drive/hero.png'),
                'cloud_readback': {'checked_at': '2026-10-12T00:00:00Z', 'metadata': {'id': 'remote-hero'}}}
        with self.store.connect() as c:
            c.execute('INSERT INTO desktop_transfers VALUES(?,?,?,?,?,?,?,?)',
                      ('hero', MORNING, 'hero:feed', sha, 'current', 'cloud_verified', json.dumps(body), desktop.dd.stamp()))
            c.execute('INSERT INTO desktop_slots VALUES(?,?,?)', (MORNING, 'hero:feed', 'hero'))
        self.addCleanup(patch.stopall)
        patch.object(archive, 'active_files', return_value=set()).start()
        self.proof = patch.object(archive, 'current_cleanup_binding', side_effect=self.binding).start()

    def write(self, rel, data):
        p = self.root / rel; p.parent.mkdir(parents=True, exist_ok=True); p.write_bytes(data); return p

    def write_json(self, rel, value):
        p = self.root / rel; p.parent.mkdir(parents=True, exist_ok=True); p.write_text(json.dumps(value)); return p

    def binding(self, store, job, transfers, cfg=None, raw=None):
        expected = [{'slot': t['slot'], 'path': Path(json.loads(t['body'])['source']).relative_to(self.root).as_posix(),
                     'sha256': t['sha256'], 'transfer_id': t['id']} for t in transfers]
        return {'review_signature': 'current', 'expected_files': expected, 'expected_files_sha256': archive.digest(expected),
                'transfers': list(transfers), 'required_roles': ['hero'], 'fingerprint': archive.fingerprint(store, job),
                'verified_at': time.time(), 'proved_at_ns': time.time_ns()}

    def spec(self, rel, png, **note):
        return self.write_json(rel, {'layers': [{'notes': [{'id': 'orris', 'png': png, **note}]}]})

    def holds(self, result):
        return [h['reason'] for h in result['holds']]


class DeliveredOutputTests(DeliveredBase):

    def test_in_tree_spec_keeps_art_and_removes_every_other_leaf(self):
        spec = self.spec(JOB + '/notes-spec-ready-r1.json', JOB + '/note-icons-r1/orriswood.png',
                         sha256=desktop.sha(self.art))
        planned = archive.cleanup_delivered_outputs(self.store, dry_run=True)
        self.assertEqual(planned['jobs'][0]['library_inputs_retained'], 1)
        result = archive.cleanup_delivered_outputs(self.store)
        self.assertEqual([j['status'] for j in result['jobs']], ['removed'])
        self.assertTrue(self.art.exists())
        for gone in (self.hero, self.prompt, self.preview, spec, self.tree / 'exports'):
            self.assertFalse(gone.exists(), gone)
        r = archive.record(self.store, MORNING)
        self.assertEqual([x['path'] for x in r['retained_library_inputs']], [JOB + '/note-icons-r1/orriswood.png'])
        self.assertEqual(r['retained_library_inputs'][0]['sha256'], desktop.sha(self.art))
        self.assertNotIn(JOB + '/note-icons-r1/orriswood.png', r['members'])

    def test_persisted_declaration_survives_after_declaring_spec_removed(self):
        self.spec(JOB + '/notes-spec.json', JOB + '/note-icons-r1/orriswood.png')
        archive.cleanup_delivered_outputs(self.store)
        record_path = archive.journal(self.store, MORNING); before = record_path.read_bytes()
        self.assertIn(str(self.art), reusable_inputs.discover(self.root))
        again = archive.cleanup_delivered_outputs(self.store)
        self.assertTrue(self.art.exists()); self.assertEqual(again['jobs'], []); self.assertEqual(again['holds'], [])
        self.assertEqual(record_path.read_bytes(), before)
        self.assertIsNotNone(archive.archived_view(self.store, {'id': MORNING}))

    def test_other_job_review_absolute_path_protects_leaf_without_whole_job_hold(self):
        self.write_json('data/state/reviews/' + EVENING + '.json',
                        {'scent_assessment': {'notes': [{'visual': {'path': str(self.art), 'status': 'selected'}}]}})
        result = archive.cleanup_delivered_outputs(self.store)
        self.assertEqual([j['status'] for j in result['jobs']], ['removed'])
        self.assertTrue(self.art.exists()); self.assertFalse(self.hero.exists()); self.assertFalse(self.prompt.exists())

    def test_linked_provenance_descriptor_is_kept_with_its_art(self):
        receipt = self.write_json(JOB + '/note-icons-r1/orriswood-receipt.json', {'output': 'orriswood.png'})
        self.write_json('assets/scents/library/orris-notes-spec.json', {'illustration_bindings': [{
            'note_id': 'orris', 'path': str(self.art), 'sha256': desktop.sha(self.art),
            'generation_receipt': {'path': JOB + '/note-icons-r1/orriswood-receipt.json', 'sha256': desktop.sha(receipt)}}]})
        archive.cleanup_delivered_outputs(self.store)
        self.assertTrue(self.art.exists()); self.assertTrue(receipt.exists())
        self.assertFalse(self.prompt.exists()); self.assertFalse(self.hero.exists())

    def test_declared_pin_mismatch_holds_and_removes_nothing(self):
        self.spec('assets/scents/library/spec.json', str(self.art), sha256='0' * 64)
        result = archive.cleanup_delivered_outputs(self.store)
        self.assertEqual(result['jobs'], []); self.assertIsNone(archive.record(self.store, MORNING))
        self.assertTrue(all(p.exists() for p in (self.art, self.hero, self.prompt, self.preview)))
        self.assertTrue(any('declared pin' in reason for reason in self.holds(result)))

    def test_symlinked_declared_path_holds(self):
        link = self.tree / 'note-icons-r1/linked.png'; os.symlink(self.art, link)
        self.spec('assets/scents/library/spec.json', str(link))
        result = archive.cleanup_delivered_outputs(self.store)
        self.assertEqual(result['jobs'], []); self.assertTrue(self.hero.exists()); self.assertTrue(self.art.exists())
        self.assertTrue(any('Symlinked reusable library input' in reason for reason in self.holds(result)))

    def test_ordinary_disposable_cleanup_and_non_authoritative_fields(self):
        self.write(JOB + '/note-icons/rose.png', b'undeclared lookalike')
        self.write_json(JOB + '/rose-notes-spec.json', {'notes': [{'png': JOB + '/note-icons/rose.png'}]})
        review = self.write_json('data/state/reviews/' + EVENING + '.json', {'scent_assessment': {
            'notes': [{'visual': {'candidates': [{'png': str(self.art)}]}, 'preview_path': str(self.preview)}],
            'historical_assessments': [{'notes': [{'visual': {'path': str(self.prompt)}}]}]}})
        self.write_json('outputs/other/candidate-spec.json', {'illustration_bindings': [
            {'path': str(self.art), 'status': 'existing_exact_named_art_candidate_requires_reuse_review'}]})
        declared = reusable_inputs.discover(self.root)
        self.assertFalse({str(self.art), str(self.preview), str(self.prompt), str(self.tree / 'note-icons/rose.png')} & set(declared))
        # Generic review references still hold through the unchanged borrow guard; they never protect.
        review.unlink()
        result = archive.cleanup_delivered_outputs(self.store)
        self.assertEqual([j['status'] for j in result['jobs']], ['removed'])
        self.assertFalse(self.tree.exists())
        self.assertEqual(archive.record(self.store, MORNING)['retained_library_inputs'], [])

    def test_declaration_created_at_deletion_boundary_holds(self):
        real = archive.assert_cleanup_binding_current
        def declare_late(store, job, binding):
            real(store, job, binding)
            # Outside the cleanup roots and unseen by the borrow guard: only the bounded
            # review rescan following a pinned planned spec can see it.
            spec = self.spec('outputs/rolling-x/late-notes-spec.json', str(self.art))
            self.write_json('data/state/reviews/' + EVENING + '.json', {'scent_assessment': {
                'planned_notes_specs': [{'path': str(spec), 'sha256': desktop.sha(spec)}]}})
        with patch.object(archive, 'assert_cleanup_binding_current', side_effect=declare_late):
            result = archive.cleanup_delivered_outputs(self.store)
        self.assertEqual(result['jobs'], []); self.assertTrue(self.hero.exists()); self.assertTrue(self.art.exists())
        self.assertIsNone(archive.record(self.store, MORNING))
        self.assertTrue(any('declarations changed' in reason for reason in self.holds(result)))

    def test_index_once_per_invocation(self):
        self.spec(JOB + '/notes-spec.json', JOB + '/note-icons-r1/orriswood.png')
        with patch.object(reusable_inputs, 'discover', wraps=reusable_inputs.discover) as full:
            archive.cleanup_delivered_outputs(self.store)
        self.assertEqual(full.call_count, 1)

    def test_shared_batch_keeps_cross_tree_art_and_removes_the_rest(self):
        batch = self.root / 'outputs/scent-completeness-r79'
        self.write_json('outputs/scent-completeness-r79/batch.json', {'job': MORNING})
        sheet = self.write('outputs/scent-completeness-r79/contact-sheet.png', b'sheet')
        art = self.write('outputs/scent-completeness-r79/missing-note-art-r2/cardamom.png', b'cardamom')
        self.spec('outputs/rolling-x/card-notes-spec.json', 'outputs/scent-completeness-r79/missing-note-art-r2/cardamom.png')
        result = archive.cleanup_delivered_outputs(self.store)
        self.assertEqual([s['status'] for s in result['shared_batches']], ['removed'])
        self.assertTrue(art.exists()); self.assertFalse(sheet.exists()); self.assertFalse((batch / 'batch.json').exists())
        r = archive.record(self.store, 'cleanup-batch:scent-completeness-r79')
        self.assertEqual([x['path'] for x in r['retained_library_inputs']],
                         ['outputs/scent-completeness-r79/missing-note-art-r2/cardamom.png'])

    def test_undeclared_shared_batch_is_still_fully_removed(self):
        folder = self.root / 'outputs/scent-completeness-r79'
        self.write_json('outputs/scent-completeness-r79/batch.json', {'job': MORNING})
        self.write('outputs/scent-completeness-r79/contact-sheet.png', b'obsolete')
        archive.cleanup_delivered_outputs(self.store)
        self.assertFalse(folder.exists())

    def test_unreadable_review_fails_closed(self):
        self.write('data/state/reviews/' + EVENING + '.json', b'{not json')
        result = archive.cleanup_delivered_outputs(self.store)
        self.assertEqual(result['jobs'], []); self.assertTrue(self.hero.exists())
        self.assertTrue(any('Unreadable review' in reason for reason in self.holds(result)))

    def test_protected_leaf_changed_during_removal_stops(self):
        self.spec(JOB + '/notes-spec.json', JOB + '/note-icons-r1/orriswood.png')
        real = reusable_inputs.remove_except
        def touch_then_remove(directory, protected, root):
            os.utime(self.art, ns=(1, 1)); return real(directory, protected, root)
        with patch.object(reusable_inputs, 'remove_except', side_effect=touch_then_remove):
            result = archive.cleanup_delivered_outputs(self.store)
        self.assertTrue(self.art.exists()); self.assertEqual(archive.record(self.store, MORNING)['status'], 'removing')
        self.assertTrue(any('changed during cleanup' in reason for reason in self.holds(result)))


class LeafCohortBase(ApplyTestBase):
    def manifest_apply(self, members, journal='lib.jsonl', roots=None):
        pin = self.make_manifest(members)
        return leaf.apply(self.store, manifest=pin, authorization=self.auth_pin,
                          registered_roots=roots or [str(self.artifacts_dir)],
                          journal=str(self.journal_dir / journal), desktop_lock=None)

    def lines(self, journal='lib.jsonl'):
        p = self.journal_dir / journal
        return [json.loads(x) for x in p.read_text().splitlines() if x] if p.exists() else []


class LeafCohortTests(LeafCohortBase):

    def test_mixed_cohort_with_declared_member_refuses_atomically(self):
        first, m1 = make_artifact(self.artifacts_dir, 'a-trace.json', b'{}')
        art, m2 = make_artifact(self.artifacts_dir, 'z-clove.png', b'clove art')
        spec = self.root / 'assets/scents/lib/spec.json'; spec.parent.mkdir(parents=True)
        spec.write_text(json.dumps({'layers': [{'notes': [{'png': str(art)}]}]}))
        with self.assertRaisesRegex(ValueError, 'Reusable library input is not disposable'):
            self.manifest_apply([m1, m2])
        self.assertTrue(first.exists()); self.assertTrue(art.exists()); self.assertEqual(self.lines(), [])

    def test_declared_input_in_explicit_registered_root_outside_outputs(self):
        run = self.root / 'data/references/run-x'; run.mkdir(parents=True)
        art, m = make_artifact(run, 'iris.png', b'iris art')
        review = self.root / 'data/state/reviews/2026-10-20-evening.json'; review.parent.mkdir(parents=True)
        review.write_text(json.dumps({'scent_assessment': {'current_card_illustration_bindings': [
            {'id': 'iris', 'path': str(art), 'sha256': file_sha256(art)}]}}))
        with self.assertRaisesRegex(ValueError, 'Reusable library input is not disposable'):
            self.manifest_apply([m], roots=[str(run)])
        self.assertTrue(art.exists())

    def test_sole_declaring_member_is_journaled_before_unlink(self):
        keep = self.root / 'outputs/other/orris.png'; keep.parent.mkdir(parents=True); keep.write_bytes(b'orris')
        spec_path = self.artifacts_dir / 'notes-spec.json'
        spec_path.write_text(json.dumps({'illustration_bindings': [{'path': str(keep), 'sha256': file_sha256(keep)}]}))
        _, m = make_artifact(self.artifacts_dir, 'notes-spec.json', spec_path.read_bytes())
        _, other = make_artifact(self.artifacts_dir, 'trace.txt', b'trace')
        self.manifest_apply([m, other])
        phases = [x.get('phase') for x in self.lines()[1:]]
        self.assertEqual(phases[0], 'library_inputs_declared')
        self.assertLess(phases.index('library_inputs_declared'), phases.index('unlink_intent'))
        self.assertEqual(self.lines()[1]['inputs'][0]['path'], str(keep))
        self.assertFalse(spec_path.exists()); self.assertTrue(keep.exists())
        self.assertIn(str(keep), reusable_inputs.discover(self.root))

    def test_ordinary_leaf_cohort_unchanged(self):
        p, m = make_artifact(self.artifacts_dir, 'trace.png')
        self.manifest_apply([m])
        self.assertFalse(p.exists())
        self.assertEqual([x.get('phase') for x in self.lines()[1:]], ['unlink_intent', 'deleted', 'cohort_completed'])


class R2DeliveredOutputTests(DeliveredBase):
    """Independent review r1 P1 reproductions: aliases and external specs after the index."""

    def declare_at_boundary(self, write):
        real = archive.assert_cleanup_binding_current
        def late(store, job, binding):
            real(store, job, binding)
            if job == MORNING:
                write()
        with patch.object(archive, 'assert_cleanup_binding_current', side_effect=late):
            return archive.cleanup_delivered_outputs(self.store)

    def assert_held_untouched(self, result):
        self.assertEqual(result['jobs'], []); self.assertIsNone(archive.record(self.store, MORNING))
        self.assertTrue(all(p.exists() for p in (self.art, self.hero, self.prompt, self.preview)))
        self.assertTrue(any('declarations changed' in reason for reason in self.holds(result)), self.holds(result))

    @unittest.skipUnless(CASE_INSENSITIVE, 'temp volume is case-sensitive; case aliases are distinct files here')
    def test_case_alias_declaration_protects_actual_file_before_any_unlink(self):
        self.spec('assets/scents/library/spec.json', JOB + '/note-icons-r1/ORRISWOOD.PNG', sha256=desktop.sha(self.art))
        result = archive.cleanup_delivered_outputs(self.store)
        self.assertEqual([j['status'] for j in result['jobs']], ['removed'], self.holds(result))
        self.assertTrue(self.art.exists()); self.assertEqual(os.listdir(self.art.parent), ['orriswood.png'])
        self.assertFalse(self.hero.exists()); self.assertFalse(self.prompt.exists())
        kept = archive.record(self.store, MORNING)['retained_library_inputs']
        self.assertEqual([(x['path'], x['aliases']) for x in kept],
                         [(JOB + '/note-icons-r1/orriswood.png', [JOB + '/note-icons-r1/ORRISWOOD.PNG'])])

    @unittest.skipUnless(CASE_INSENSITIVE, 'temp volume is case-sensitive; case aliases are distinct files here')
    def test_case_alias_pin_mismatch_holds_before_any_unlink(self):
        self.spec('assets/scents/library/spec.json', JOB + '/NOTE-ICONS-R1/OrrisWood.png', sha256='0' * 64)
        result = archive.cleanup_delivered_outputs(self.store)
        self.assertEqual(result['jobs'], []); self.assertTrue(all(p.exists() for p in (self.art, self.hero, self.prompt)))
        self.assertTrue(any('declared pin' in reason for reason in self.holds(result)))

    @unittest.skipIf(CASE_INSENSITIVE, 'temp volume is case-insensitive; covered by the alias tests above')
    def test_case_sensitive_volume_does_not_casefold(self):
        other = self.write(JOB + '/note-icons-r1/ORRISWOOD.PNG', b'different file')
        self.spec('assets/scents/library/spec.json', JOB + '/note-icons-r1/ORRISWOOD.PNG')
        archive.cleanup_delivered_outputs(self.store)
        self.assertTrue(other.exists()); self.assertFalse(self.art.exists())

    def test_new_spec_in_other_outputs_tree_after_index_holds_before_removal(self):
        self.write_json('outputs/rolling-active-other/existing.json', {'note': 'indexed tree'})
        result = self.declare_at_boundary(lambda: self.spec('outputs/rolling-active-other/notes-spec.json', str(self.art)))
        self.assert_held_untouched(result)

    def test_new_spec_in_new_nested_subtree_after_index_holds(self):
        self.write_json('outputs/rolling-active-other/existing.json', {})
        result = self.declare_at_boundary(
            lambda: self.spec('outputs/rolling-active-other/new/deeper/notes-spec.json', JOB + '/note-icons-r1/orriswood.png'))
        self.assert_held_untouched(result)

    def test_existing_json_rewritten_into_spec_after_index_holds(self):
        existing = self.write_json('outputs/rolling-active-other/card/notes-spec.json', {'title': 'not yet a spec'})
        result = self.declare_at_boundary(
            lambda: existing.write_text(json.dumps({'illustration_bindings': [{'path': str(self.art)}]})))
        self.assert_held_untouched(result)

    @unittest.skipUnless(CASE_INSENSITIVE, 'temp volume is case-sensitive')
    def test_new_alias_spec_in_data_plans_after_index_holds(self):
        (self.root / 'data/plans').mkdir(parents=True, exist_ok=True)
        result = self.declare_at_boundary(
            lambda: self.spec('data/plans/notes-spec.json', JOB.upper() + '/NOTE-ICONS-R1/ORRISWOOD.PNG'))
        self.assertEqual(result['jobs'], []); self.assertTrue(self.art.exists()); self.assertTrue(self.hero.exists())

    def test_spec_in_area_created_after_index_is_seen_by_refresh(self):
        self.assertFalse((self.root / 'data/plans').exists())
        index = reusable_inputs.discover(self.root)
        self.spec('data/plans/notes-spec.json', str(self.art))
        self.assertNotIn(str(self.art), index)
        self.assertIn(str(self.art), reusable_inputs.refresh(self.root, index))

    def test_unchanged_boundary_recheck_parses_no_json(self):
        self.write_json('outputs/rolling-active-other/notes-spec.json', {'layers': []})
        index = reusable_inputs.discover(self.root)
        with patch.object(reusable_inputs, '_read_spec', wraps=reusable_inputs._read_spec) as parsed:
            reusable_inputs.refresh(self.root, index)
        self.assertEqual(parsed.call_count, 0)


class R2LeafCohortTests(LeafCohortBase):
    @unittest.skipUnless(CASE_INSENSITIVE, 'temp volume is case-sensitive; case aliases are distinct files here')
    def test_case_alias_declared_member_refuses_before_journal_or_unlink(self):
        first, m1 = make_artifact(self.artifacts_dir, 'a-trace.json', b'{}')
        art, m2 = make_artifact(self.artifacts_dir, 'z-clove.png', b'clove art')
        spec = self.root / 'assets/scents/lib/spec.json'; spec.parent.mkdir(parents=True)
        spec.write_text(json.dumps({'layers': [{'notes': [{'png': str(self.artifacts_dir / 'Z-CLOVE.PNG')}]}]}))
        with self.assertRaisesRegex(ValueError, 'Reusable library input is not disposable'):
            self.manifest_apply([m1, m2])
        self.assertTrue(first.exists()); self.assertTrue(art.exists()); self.assertEqual(self.lines(), [])

    def test_external_spec_added_while_hashing_refuses_before_journal(self):
        first, m1 = make_artifact(self.artifacts_dir, 'a-trace.json', b'{}')
        art, m2 = make_artifact(self.artifacts_dir, 'z-clove.png', b'clove art')
        (self.root / 'outputs/rolling-other').mkdir(parents=True)
        real = leaf.sha
        def declare_during_hash(path):
            spec = self.root / 'outputs/rolling-other/notes-spec.json'
            if not spec.exists():
                spec.write_text(json.dumps({'illustration_bindings': [{'path': str(art)}]}))
            return real(path)
        with patch.object(leaf, 'sha', side_effect=declare_during_hash):
            with self.assertRaisesRegex(ValueError, 'Reusable library input is not disposable'):
                self.manifest_apply([m1, m2])
        self.assertTrue(first.exists()); self.assertTrue(art.exists()); self.assertEqual(self.lines(), [])

    @unittest.skipUnless(CASE_INSENSITIVE, 'temp volume is case-sensitive')
    def test_alias_declarer_member_still_journals_its_declaration(self):
        keep = self.root / 'outputs/other/orris.png'; keep.parent.mkdir(parents=True); keep.write_bytes(b'orris')
        spec_path = self.artifacts_dir / 'notes-spec.json'
        spec_path.write_text(json.dumps({'illustration_bindings': [{'path': str(keep)}]}))
        _, m = make_artifact(self.artifacts_dir, 'notes-spec.json', spec_path.read_bytes())
        m['path'] = str(self.artifacts_dir / 'NOTES-SPEC.JSON')
        self.manifest_apply([m])
        self.assertEqual(self.lines()[1]['phase'], 'library_inputs_declared')
        self.assertFalse(spec_path.exists()); self.assertTrue(keep.exists())
        self.assertIn(str(keep), reusable_inputs.discover(self.root))


if __name__ == '__main__':
    unittest.main()

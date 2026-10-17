"""Cleanup records written before the project moved still protect files at their current location."""
import json, os, sys, tempfile, unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import reusable_inputs


class RelocatedRecordTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(); self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name) / 'Volumes' / 'Belle House'
        (self.root / 'outputs/library').mkdir(parents=True)
        (self.root / 'outputs/library/original.png').write_bytes(b'original')
        self.old = '/Users/quentin/Projects/Github/Belle House'  # where the project lived when the journal was written
        journals = self.root / 'data/state/cleanup-retained-receipts'; journals.mkdir(parents=True)
        (self.root / reusable_inputs.RELOCATIONS).write_text(json.dumps({'previous_roots': [self.old]}))
        # an external original in an unrelated folder that happens to share the project's name
        self.external = Path(tmp.name) / 'codex/task-evidence/Belle House/original.png'
        self.external.parent.mkdir(parents=True); self.external.write_bytes(b'external original')
        bundle = self.old + '/outputs/batch/prep/input-auto/contract-0123456789ab/derivation.json'
        item = {'path': self.old + '/outputs/library/original.png', 'sha256': reusable_inputs._sha(str(self.root / 'outputs/library/original.png')),
                'declared_by': [{'source': bundle, 'field': reusable_inputs.KEPT_FIELD + 'originals'}]}
        outside = {'path': str(self.external), 'sha256': reusable_inputs._sha(str(self.external)),
                   'declared_by': [{'source': bundle, 'field': reusable_inputs.KEPT_FIELD + 'originals'}]}
        lines = [{'phase': 'library_inputs_declared', 'inputs': [item, outside]},
                 {'phase': 'bundle_dependencies_declared', 'bundle': bundle, 'inputs': [item]}]
        (journals / 'retire.jsonl').write_text('\n'.join(json.dumps(x) for x in lines) + '\n')
        self.bundle_now = str(self.root / 'outputs/batch/prep/input-auto/contract-0123456789ab/derivation.json')

    def test_saved_protections_land_on_the_current_paths(self):
        out = {}
        reusable_inputs._durable(out, str(self.root))
        self.assertIn(os.path.join(str(self.root), 'outputs/library/original.png'), out)  # moved with the project
        self.assertIn(str(self.external), out)  # same folder name, not the project: kept at its own path
        self.assertFalse(any(p.startswith(str(self.root)) and p.endswith('Belle House/original.png') for p in out))

    def test_without_a_recorded_previous_root_nothing_is_rerooted(self):
        (self.root / reusable_inputs.RELOCATIONS).unlink()
        out = {}
        reusable_inputs._durable(out, str(self.root))
        self.assertIn(self.old + '/outputs/library/original.png', out)
        self.assertNotIn(os.path.join(str(self.root), 'outputs/library/original.png'), out)

    def test_damaged_relocation_record_holds_cleanup_instead_of_dropping_protection(self):
        record = self.root / reusable_inputs.RELOCATIONS
        for content in ('{"previous_roots": ["/Users/quentin/Proj', '[]', '{"previous_roots": "not a list"}',
                        '{"previous_roots": ["relative/path"]}'):
            with self.subTest(content=content):
                record.write_text(content)
                with self.assertRaisesRegex(ValueError, 'relocation record .*cleanup held'):
                    reusable_inputs.discover(str(self.root))

    @unittest.skipIf(os.geteuid() == 0, 'root reads files whatever their mode')
    def test_unreadable_relocation_record_holds_cleanup(self):
        record = self.root / reusable_inputs.RELOCATIONS
        record.chmod(0)
        try:
            with self.assertRaisesRegex(ValueError, 'relocation record unreadable'):
                reusable_inputs.discover(str(self.root))
        finally:
            record.chmod(0o644)

    @unittest.skipIf(os.geteuid() == 0, 'root reads files whatever their mode')
    def test_a_warm_cache_still_sees_the_record_become_unreadable(self):
        record = self.root / reusable_inputs.RELOCATIONS
        self.assertEqual(reusable_inputs._previous_roots(str(self.root)), [self.old])  # warm
        record.chmod(0)
        try:
            with self.assertRaisesRegex(ValueError, 'relocation record unreadable'):
                reusable_inputs._previous_roots(str(self.root))
        finally:
            record.chmod(0o644)

    def test_live_spec_naming_the_old_absolute_path_protects_the_moved_file(self):
        (self.root / 'data/state/cleanup-retained-receipts/retire.jsonl').unlink()  # only the live declaration protects it
        spec = self.root / 'outputs/batch/notes-spec.json'; spec.parent.mkdir(parents=True)
        spec.write_text(json.dumps({'layers': [{'notes': [{'png': self.old + '/outputs/library/original.png'}]}]}))
        declared = reusable_inputs.discover(str(self.root))
        moved = os.path.join(str(self.root), 'outputs/library/original.png')
        self.assertIn(moved, declared)
        self.assertEqual(reusable_inputs.protected_within(str(self.root), ['outputs/library'], declared).keys(),
                         {'outputs/library/original.png'})  # the cleanup boundary sees it at its current place


    def test_review_planned_spec_recorded_under_the_old_root_is_still_read(self):
        (self.root / 'data/state/cleanup-retained-receipts/retire.jsonl').unlink()  # only the live declaration protects it
        spec = self.root / 'docs/planned-spec.json'; spec.parent.mkdir(parents=True)  # not scanned: only the review names it
        spec.write_text(json.dumps({'layers': [{'notes': [{'png': 'outputs/library/original.png'}]}]}))
        reviews = self.root / 'data/state/reviews'; reviews.mkdir(parents=True)
        (reviews / 'job.json').write_text(json.dumps({'scent_assessment': {'planned_notes_specs': [
            {'path': self.old + '/docs/planned-spec.json', 'sha256': reusable_inputs._sha(str(spec))}]}}))
        declared = reusable_inputs.discover(str(self.root))
        self.assertIn(os.path.join(str(self.root), 'outputs/library/original.png'), declared)


    def test_planned_spec_is_the_candidate_holding_its_pinned_bytes(self):
        (self.root / 'data/state/cleanup-retained-receipts/retire.jsonl').unlink()
        moved = self.root / 'docs/planned-spec.json'; moved.parent.mkdir(parents=True)
        moved.write_text(json.dumps({'layers': [{'notes': [{'png': 'outputs/library/original.png'}]}]}))
        stale_root = Path(str(self.root) + '-old'); (stale_root / 'docs').mkdir(parents=True)
        (stale_root / 'docs/planned-spec.json').write_text('{"stale": true}')  # the old location still exists, other bytes
        (self.root / reusable_inputs.RELOCATIONS).write_text(json.dumps({'previous_roots': [str(stale_root)]}))
        reviews = self.root / 'data/state/reviews'; reviews.mkdir(parents=True)
        (reviews / 'job.json').write_text(json.dumps({'scent_assessment': {'planned_notes_specs': [
            {'path': str(stale_root / 'docs/planned-spec.json'), 'sha256': reusable_inputs._sha(str(moved))}]}}))
        self.assertIn(os.path.join(str(self.root), 'outputs/library/original.png'), reusable_inputs.discover(str(self.root)))

    def test_bundle_dependency_record_is_recognised_after_the_move(self):
        self.assertTrue(reusable_inputs._dependencies_persisted(str(self.root), self.bundle_now))
        self.assertFalse(reusable_inputs._dependencies_persisted(str(self.root), self.bundle_now.replace('0123456789ab', 'ffffffffffff')))


if __name__ == '__main__':
    unittest.main()

"""Resume edge-cases for completed_artifact_cleanup.apply.

Covers:
  - unlink_intent durable in journal but leaf still on disk (re-run deletes it)
  - leaf absent with intent+deleted but no cohort_completed (re-run completes)

Run:  '/Users/quentin/Projects/Github/Belle House/.venv/bin/python' -m pytest tests/test_completed_cleanup_resume.py -v
"""
import json
import sys
import uuid
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import completed_artifact_cleanup as cleanup

from test_completed_cleanup_safety import (
    ApplyTestBase, make_artifact, OBSOLETE_REV,
)


class TestResumeIntentLeafStillExists(ApplyTestBase):
    """Journal has unlink_intent but process died before unlink; leaf survives."""

    def test_leaf_deleted_on_resume(self):
        p, m = make_artifact(self.artifacts_dir, 'survivor.png')
        pin = self.make_manifest([m])
        journal_path = self.journal_dir / 'intent-exists.jsonl'
        header = {
            'revision': cleanup.REVISION, 'manifest': pin,
            'authorization': self.auth_pin,
            'registered_roots': [str(self.artifacts_dir)],
        }
        intent = {
            'phase': 'unlink_intent', 'path': str(p), 'sha256': m['sha256'],
            'identity': list(cleanup.expected(m)),
            'allocated_bytes': m['allocated_bytes'],
            'completion_basis': 'root-reviewed-obsolete-artifact',
            'receipts': [{'artifact_basis': m['artifact_basis']}],
        }
        with journal_path.open('w') as f:
            f.write(json.dumps(header) + '\n')
            f.write(json.dumps(intent) + '\n')
        self.assertTrue(p.exists(), 'Leaf must exist before resume')
        result = self.run_apply(pin, journal_name='intent-exists.jsonl')
        self.assertFalse(p.exists(), 'Leaf must be removed on resume')
        self.assertEqual(result['status'], 'completed')
        lines = [json.loads(l) for l in journal_path.read_text().splitlines() if l]
        phases = [x.get('phase') for x in lines[1:]]
        self.assertIn('deleted', phases)
        self.assertIn('cohort_completed', phases)


class TestResumeIntentDeletedNoCohort(ApplyTestBase):
    """Journal has intent+deleted but crashed before cohort_completed."""

    def test_cohort_completed_on_resume(self):
        p, m = make_artifact(self.artifacts_dir, 'gone.png')
        pin = self.make_manifest([m])
        journal_path = self.journal_dir / 'no-cohort.jsonl'
        header = {
            'revision': cleanup.REVISION, 'manifest': pin,
            'authorization': self.auth_pin,
            'registered_roots': [str(self.artifacts_dir)],
        }
        intent = {
            'phase': 'unlink_intent', 'path': str(p), 'sha256': m['sha256'],
            'identity': list(cleanup.expected(m)),
            'allocated_bytes': m['allocated_bytes'],
            'completion_basis': 'root-reviewed-obsolete-artifact',
            'receipts': [{'artifact_basis': m['artifact_basis']}],
        }
        deleted_entry = {'phase': 'deleted', 'path': str(p), 'at': '2026-01-01T00:00:00+00:00'}
        with journal_path.open('w') as f:
            f.write(json.dumps(header) + '\n')
            f.write(json.dumps(intent) + '\n')
            f.write(json.dumps(deleted_entry) + '\n')
        p.unlink()
        result = self.run_apply(pin, journal_name='no-cohort.jsonl')
        self.assertEqual(result['status'], 'completed')
        self.assertEqual(result['files_removed_this_call'], 0)
        lines = [json.loads(l) for l in journal_path.read_text().splitlines() if l]
        phases = [x.get('phase') for x in lines[1:]]
        self.assertEqual(phases.count('cohort_completed'), 1)


class TestUnregisteredGeneratedRoot(ApplyTestBase):
    """Leaf inside generated_images/<UUID> without run_registration is refused."""

    def test_unregistered_generated_root_preserves_leaf(self):
        fake_home = self.root / 'home'
        gen_dir = fake_home / '.codex' / 'generated_images' / str(uuid.uuid4())
        gen_dir.mkdir(parents=True)
        leaf, m = make_artifact(gen_dir, 'output.png')
        pin = self.make_manifest([m])
        with patch.object(Path, 'home', return_value=fake_home):
            with self.assertRaisesRegex(ValueError, 'Unregistered cleanup root'):
                self.run_apply(pin)
        self.assertTrue(leaf.exists(), 'Leaf must survive unregistered-root refusal')

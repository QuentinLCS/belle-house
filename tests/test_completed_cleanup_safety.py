"""Safety tests for completed_artifact_cleanup.apply and completed_job_proofs.

Covers: durable journal ordering, resume after interrupt, reappeared-deleted
rejection, changed-identity refusal, canonical state protection, unregistered
root refusal, atomicity (bad second member preserves first), and DB safety
guards (unresolved delivery, unhandled event, active worker, slot mismatch).

Uses real temp files and sqlite; mocks only system boundaries (desktop lock,
lsof-based active_files).  No production state or Home data touched.

Run:  python -m pytest tests/test_completed_cleanup_safety.py -v
"""
import hashlib
import json
import os
import sqlite3
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import completed_artifact_cleanup as cleanup


def file_sha256(path):
    h = hashlib.sha256()
    with open(path, 'rb') as f:
        for block in iter(lambda: f.read(1 << 20), b''):
            h.update(block)
    return h.hexdigest()


def make_pin(directory, name, content):
    p = directory / name
    p.write_text(json.dumps(content))
    return {'path': str(p), 'sha256': file_sha256(p)}


def make_artifact(directory, name, data=b'test-artifact-content'):
    p = directory / name
    p.write_bytes(data)
    st = p.lstat()
    return p, {
        'path': str(p),
        'device': st.st_dev, 'inode': st.st_ino,
        'size': st.st_size, 'mtime_ns': st.st_mtime_ns, 'ctime_ns': st.st_ctime_ns,
        'sha256': file_sha256(p),
        'allocated_bytes': st.st_size,
        'artifact_basis': 'test-obsolete-trace',
    }


def init_db(path):
    c = sqlite3.connect(str(path))
    c.row_factory = sqlite3.Row
    c.executescript('''
        CREATE TABLE IF NOT EXISTS desktop_transfers(
            id TEXT PRIMARY KEY, job TEXT, slot TEXT, sha256 TEXT,
            signature TEXT, status TEXT, body TEXT, updated TEXT);
        CREATE TABLE IF NOT EXISTS desktop_slots(
            job TEXT, slot TEXT, transfer_id TEXT, PRIMARY KEY(job, slot));
        CREATE TABLE IF NOT EXISTS events(
            id INTEGER PRIMARY KEY AUTOINCREMENT, job TEXT NOT NULL,
            action TEXT NOT NULL, payload TEXT NOT NULL,
            created TEXT NOT NULL, handled TEXT);
        CREATE TABLE IF NOT EXISTS worker(
            job TEXT PRIMARY KEY, body TEXT NOT NULL);
    ''')
    c.close()
    return path


class FakeStore:
    def __init__(self, root, db_path):
        self.root = Path(root)
        self.db = str(db_path)

    def connect(self):
        c = sqlite3.connect(self.db, timeout=10)
        c.row_factory = sqlite3.Row
        return c


OBSOLETE_REV = 'belle-obsolete-detached-simulation-traces-r1'


class ApplyTestBase(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name).resolve()
        self.journal_dir = self.root / 'data/state/cleanup-retained-receipts'
        self.journal_dir.mkdir(parents=True)
        self.artifacts_dir = self.root / 'outputs/test-batch'
        self.artifacts_dir.mkdir(parents=True)
        self.pin_dir = self.root / 'data/state/pins'
        self.pin_dir.mkdir(parents=True)
        self.db_path = init_db(self.root / 'data/state/dashboard.sqlite3')
        self.store = FakeStore(self.root, self.db_path)
        self.auth_pin = make_pin(self.pin_dir, 'auth.json',
                                 {'revision': 'completed-job-local-cleanup-r1'})
        self._patches = [
            patch('desktop_prepared_delivery.require_lock'),
            patch('output_archive.active_files', return_value=set()),
        ]
        for p in self._patches:
            p.start()
            self.addCleanup(p.stop)

    def make_manifest(self, members, revision=OBSOLETE_REV, name='manifest.json', **extra):
        content = {'revision': revision, 'no_deletions': True,
                   'count': len(members), 'members': members, **extra}
        return make_pin(self.pin_dir, name, content)

    def run_apply(self, manifest_pin, journal_name='test.jsonl', **kwargs):
        journal = str(self.journal_dir / journal_name)
        return cleanup.apply(
            self.store, manifest=manifest_pin, authorization=self.auth_pin,
            registered_roots=[str(self.artifacts_dir)],
            journal=journal, desktop_lock=None, **kwargs)


class TestJournalPhases(ApplyTestBase):
    def test_unlink_intent_before_deleted_before_completed(self):
        _, m = make_artifact(self.artifacts_dir, 'a.png')
        pin = self.make_manifest([m])
        self.run_apply(pin, journal_name='phases.jsonl')
        lines = [json.loads(l) for l in
                 (self.journal_dir / 'phases.jsonl').read_text().splitlines() if l]
        phases = [x.get('phase') for x in lines[1:]]
        self.assertEqual(phases, ['unlink_intent', 'deleted', 'cohort_completed'])
        self.assertEqual(lines[1]['sha256'], m['sha256'])
        self.assertFalse((self.artifacts_dir / 'a.png').exists())

    def test_resume_after_interrupt_with_prior_intent(self):
        p, m = make_artifact(self.artifacts_dir, 'b.png')
        pin = self.make_manifest([m])
        journal_path = self.journal_dir / 'resume.jsonl'
        header = {'revision': cleanup.REVISION, 'manifest': pin,
                  'authorization': self.auth_pin,
                  'registered_roots': [str(self.artifacts_dir)]}
        intent = {'phase': 'unlink_intent', 'path': str(p), 'sha256': m['sha256'],
                  'identity': list(cleanup.expected(m))}
        with journal_path.open('w') as f:
            f.write(json.dumps(header) + '\n')
            f.write(json.dumps(intent) + '\n')
        p.unlink()
        self.run_apply(pin, journal_name='resume.jsonl')
        lines = [json.loads(l) for l in journal_path.read_text().splitlines() if l]
        phases = [x.get('phase') for x in lines[1:]]
        self.assertIn('deleted', phases)
        self.assertIn('cohort_completed', phases)


class TestReappearedDeletedLeaf(ApplyTestBase):
    def test_reappeared_deleted_leaf_rejected(self):
        p, m = make_artifact(self.artifacts_dir, 'ghost.png')
        pin = self.make_manifest([m])
        journal_path = self.journal_dir / 'ghost.jsonl'
        header = {'revision': cleanup.REVISION, 'manifest': pin,
                  'authorization': self.auth_pin,
                  'registered_roots': [str(self.artifacts_dir)]}
        with journal_path.open('w') as f:
            f.write(json.dumps(header) + '\n')
            f.write(json.dumps({'phase': 'unlink_intent', 'path': str(p),
                                'sha256': m['sha256'],
                                'identity': list(cleanup.expected(m))}) + '\n')
            f.write(json.dumps({'phase': 'deleted', 'path': str(p),
                                'at': '2026-01-01T00:00:00+00:00'}) + '\n')
        p.write_bytes(b'imposter')
        with self.assertRaisesRegex(ValueError, 'reappeared'):
            self.run_apply(pin, journal_name='ghost.jsonl')


class TestChangedIdentity(ApplyTestBase):
    def test_changed_leaf_identity_refused(self):
        p, m = make_artifact(self.artifacts_dir, 'drift.png')
        p.write_bytes(b'different-size-content-here')
        pin = self.make_manifest([m])
        with self.assertRaisesRegex(ValueError, 'identity changed'):
            self.run_apply(pin)


class TestProtectedCanonicalState(ApplyTestBase):
    def test_canonical_state_protected(self):
        bad_dir = self.root / 'data/state/decisions'
        bad_dir.mkdir(parents=True)
        _, m = make_artifact(bad_dir, 'secret.json', b'{"important": true}')
        pin = self.make_manifest([m])
        with self.assertRaisesRegex(ValueError, 'Canonical state is protected'):
            cleanup.apply(
                self.store, manifest=pin, authorization=self.auth_pin,
                registered_roots=[str(bad_dir)],
                journal=str(self.journal_dir / 'protected.jsonl'),
                desktop_lock=None)


class TestUnregisteredRoot(ApplyTestBase):
    def test_unregistered_root_refused(self):
        rogue = self.root / 'outputs/other-batch'
        rogue.mkdir(parents=True)
        _, m = make_artifact(rogue, 'stray.png')
        pin = self.make_manifest([m])
        with self.assertRaisesRegex(ValueError, 'Unregistered cleanup root'):
            self.run_apply(pin)


class TestAtomicCohortValidation(ApplyTestBase):
    def test_bad_second_member_preserves_first_file(self):
        _, m1 = make_artifact(self.artifacts_dir, 'keep.png')
        _, m2 = make_artifact(self.artifacts_dir, 'bad.png')
        m2_bad = {**m2, 'inode': m2['inode'] + 999999}
        pin = self.make_manifest([m1, m2_bad])
        with self.assertRaises(ValueError):
            self.run_apply(pin)
        self.assertTrue((self.artifacts_dir / 'keep.png').exists(),
                        'First file must survive when second member fails')


class TestCompletedJobProofs(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.base = Path(self.tmp.name).resolve()
        self.db_path = init_db(self.base / 'test.sqlite3')
        self.conn = sqlite3.connect(str(self.db_path))
        self.conn.row_factory = sqlite3.Row
        self.addCleanup(self.conn.close)
        self.pin_dir = self.base / 'pins'
        self.pin_dir.mkdir()

    def _proof_pin(self, job, transfer_ids):
        content = {
            'revision': 'completed-job-artifact-proof-r1', 'job': job,
            'complete_required_slots': True,
            'required_slots': [{'slot': f's{i}', 'sha256': 'abc', 'transfer_id': tid}
                               for i, tid in enumerate(transfer_ids)],
            'transfer_ids': transfer_ids,
            'source_row': 'R1', 'brief_revision': 'br1'}
        return make_pin(self.pin_dir, f'{job}-proof.json', content)

    def _data(self, job, transfer_ids):
        return {'revision': cleanup.JOB_COHORT, 'completed_jobs': {
            job: {'proof': self._proof_pin(job, transfer_ids),
                  'transfer_ids': transfer_ids,
                  'source_row': 'R1', 'brief_revision': 'br1'}}}

    def _insert_verified(self, tid, job, slot='s0'):
        body = json.dumps({
            'sha256': 'abc', 'remote_id': 'r1', 'parent_id': 'p1',
            'destination_name': 'f.png', 'bytes': 100,
            'cloud_readback': {'checked_at': '2026-01-01T00:00:00Z',
                               'metadata': {'id': 'r1', 'parents': ['p1'],
                                            'name': 'f.png', 'size': 100}}})
        self.conn.execute('INSERT INTO desktop_transfers VALUES (?,?,?,?,?,?,?,?)',
                          (tid, job, slot, 'abc', 'sig', 'cloud_verified', body, '2026-01-01'))
        # A delivered transfer is its slot's current owner; proof replay requires it still to be.
        self.conn.execute('INSERT OR REPLACE INTO desktop_slots VALUES (?,?,?)', (job, slot, tid))
        self.conn.commit()

    def test_superseded_slot_owner_rejected(self):
        self._insert_verified('t1', 'j1')
        self._insert_verified('t2', 'j1')   # a later delivery now owns slot s0
        with self.assertRaisesRegex(ValueError, 'no longer the pinned current owner'):
            cleanup.completed_job_proofs(self.conn, self._data('j1', ['t1']))

    def test_unresolved_delivery_blocks(self):
        self.conn.execute('INSERT INTO desktop_transfers VALUES (?,?,?,?,?,?,?,?)',
                          ('t1', 'j1', 's0', 'abc', 'sig', 'reserved', '{}', '2026-01-01'))
        self.conn.commit()
        with self.assertRaisesRegex(ValueError, 'Unresolved delivery'):
            cleanup.completed_job_proofs(self.conn, self._data('j1', ['t1']))

    def test_unhandled_event_blocks(self):
        self._insert_verified('t1', 'j1')
        self.conn.execute('INSERT INTO events (job,action,payload,created) VALUES (?,?,?,?)',
                          ('j1', 'test', '{}', '2026-01-01'))
        self.conn.commit()
        with self.assertRaisesRegex(ValueError, 'Unhandled job event'):
            cleanup.completed_job_proofs(self.conn, self._data('j1', ['t1']))

    def test_active_worker_blocks(self):
        self._insert_verified('t1', 'j1')
        self.conn.execute('INSERT INTO worker VALUES (?,?)',
                          ('j1', json.dumps({'status': 'running'})))
        self.conn.commit()
        with self.assertRaisesRegex(ValueError, 'Active production worker'):
            cleanup.completed_job_proofs(self.conn, self._data('j1', ['t1']))

    def test_idle_worker_allowed(self):
        self._insert_verified('t1', 'j1')
        self.conn.execute('INSERT INTO worker VALUES (?,?)',
                          ('j1', json.dumps({'status': 'idle'})))
        self.conn.commit()
        result = cleanup.completed_job_proofs(self.conn, self._data('j1', ['t1']))
        self.assertIn('j1', result)

    def test_required_slot_sha256_mismatch_rejected(self):
        body = json.dumps({
            'sha256': 'wrong', 'remote_id': 'r1', 'parent_id': 'p1',
            'destination_name': 'f.png', 'bytes': 100,
            'cloud_readback': {'checked_at': '2026-01-01T00:00:00Z',
                               'metadata': {'id': 'r1', 'parents': ['p1'],
                                            'name': 'f.png', 'size': 100}}})
        self.conn.execute('INSERT INTO desktop_transfers VALUES (?,?,?,?,?,?,?,?)',
                          ('t1', 'j1', 's0', 'wrong', 'sig', 'cloud_verified', body, '2026-01-01'))
        self.conn.execute('INSERT INTO desktop_slots VALUES (?,?,?)', ('j1', 's0', 't1'))   # current owner, wrong bytes
        self.conn.commit()
        with self.assertRaisesRegex(ValueError, 'Required slot bytes differ'):
            cleanup.completed_job_proofs(self.conn, self._data('j1', ['t1']))


if __name__ == '__main__':
    unittest.main()

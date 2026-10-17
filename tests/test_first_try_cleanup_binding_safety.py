"""Safety tests for first_try_cleanup.binding.

Uses real temp sqlite and files; mocks only system boundaries
(authority, current_job, fingerprint, photo_set roles, product_types cards).

Run:  '/Users/quentin/Projects/Github/Belle House/.venv/bin/python' -m pytest tests/test_first_try_cleanup_binding_safety.py -v
"""
import contextlib
import hashlib
import json
import sqlite3
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch, MagicMock

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))

from test_completed_cleanup_safety import init_db, file_sha256

REVISION = 'first-try-cleanup-completion-r1'
JOB = 'test-job-1'
PROFILES = {'square', 'feed', 'feed-4x5', 'story', 'landscape', 'collage-left', 'collage-wide'}
ROLES = ('hero', 'detail', 'extra', 'studio_alt')
AUTH_SHA = 'baae0b35bddc57bb3b8f65f02db9757c72a6d6f0658929a0b9fbc1c17c10eb57'


def make_pin_file(directory, name, content):
    p = directory / name
    p.write_text(json.dumps(content))
    return {'path': str(p), 'sha256': file_sha256(p)}


class FakeStore:
    def __init__(self, root, db_path):
        self.root = Path(root)
        self.db = str(db_path)
        self._opened = []

    def connect(self):
        c = sqlite3.connect(self.db, timeout=10)
        c.row_factory = sqlite3.Row
        self._opened.append(c)
        return c

    def inputs(self):
        return {'jobs': []}, {}

    def evidence(self, job):
        return {}


class BindingTestBase(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name).resolve()
        (self.root / 'data/state').mkdir(parents=True)
        (self.root / 'data/state/reviews').mkdir(parents=True)
        self.outputs = self.root / 'outputs/batch'
        self.outputs.mkdir(parents=True)
        self.pins = self.root / 'data/state/pins'
        self.pins.mkdir(parents=True)
        self.db_path = init_db(self.root / 'data/state/dashboard.sqlite3')
        self.store = FakeStore(self.root, self.db_path)
        self.addCleanup(lambda: [c.close() for c in self.store._opened])
        review = self.root / f'data/state/reviews/{JOB}.json'
        review.write_text('{}')
        self.review_sha = file_sha256(review)
        self.auth_pin = make_pin_file(self.pins, 'auth.json', {
            'revision': 'first-try-delivery-authorization-r1',
            'future_default': {
                'generation_attempts_per_photograph': 1,
                'visual_quality_blocks_exports_or_uploads': False,
            },
        })
        self.members = []
        self.output_files = []
        for role in ROLES:
            for profile in sorted(PROFILES):
                slot = f'{role}:{profile}'
                name = f'{slot.replace(":", "_")}.png'
                fp = self.outputs / name
                fp.write_bytes(b'\x89PNG' + slot.encode())
                sha = file_sha256(fp)
                self.members.append({
                    'slot': slot, 'sha256': sha,
                    'path': f'outputs/batch/{name}',
                    'review_signature': 'sig-' + slot,
                })
                self.output_files.append((fp, sha, slot))
        self.plan = {
            'revision': REVISION, 'job': JOB,
            'complete_required_membership': True,
            'source_row': 'R1', 'brief_revision': 'br1',
            'review_sha256': self.review_sha,
            'members': self.members,
            'required_roles': list(ROLES),
        }
        self.plan_pin = make_pin_file(self.pins, 'plan.json', self.plan)
        self.enrollment = {
            'revision': REVISION,
            'jobs': {JOB: {
                'root_registered': True, 'no_active_production': True,
                'quality_pass_claimed': False,
                'authorization': self.auth_pin,
                'required_slot_plan': self.plan_pin,
                'retained_evidence': [],
            }},
        }
        (self.root / 'data/state/first-try-cleanup-completion.json').write_text(
            json.dumps(self.enrollment))
        self.raw = {'source_row': 'R1', 'brief_revision': 'br1', 'product_type': 'perfume'}
        self.cfg = {'test': True}
        self.route_id = 'folder-abc'
        self.job_record = {
            'id': JOB, 'route': {'id': self.route_id},
            'review_signature': 'rsig',
        }
        self.transfers = []
        for fp, sha, slot in self.output_files:
            tid = f'tid-{slot}'
            body = json.dumps({
                'job': JOB, 'slot': slot, 'sha256': sha,
                'source': str(fp), 'signature': f'sig-{slot}',
                'remote_id': 'r1', 'parent_id': self.route_id,
                'destination': f'/drive/{slot}', 'destination_name': fp.name,
                'bytes': fp.stat().st_size, 'cloud_readback': {'checked_at': '2026-01-01'},
                'quality_pass_claimed': False, 'known_defects': [],
            })
            with contextlib.closing(sqlite3.connect(str(self.db_path))) as c, c:
                c.execute('INSERT INTO desktop_transfers VALUES (?,?,?,?,?,?,?,?)',
                          (tid, JOB, slot, sha, f'sig-{slot}', 'cloud_verified', body, '2026-01-01T00:00:00Z'))
            self.transfers.append({'id': tid, 'slot': slot, 'sha256': sha,
                                   'status': 'cloud_verified', 'signature': f'sig-{slot}',
                                   'body': body, 'updated': '2026-01-01T00:00:00Z', 'job': JOB})
        self._patches = [
            patch('first_try_delivery.authority'),
            patch('first_try_delivery.current_job', return_value=(self.job_record, self.cfg)),
            patch('first_try_delivery.check_authority'),
            patch('output_archive.fingerprint', return_value='fp0'),
            patch('photo_set.required_roles', return_value=list(ROLES)),
            patch('product_types.list_cards_required', return_value=False),
        ]
        for p in self._patches:
            p.start()
            self.addCleanup(p.stop)

    def call_binding(self):
        import first_try_cleanup
        return first_try_cleanup.binding(self.store, JOB, self.transfers, self.cfg, self.raw)


class TestThroughCleanup(BindingTestBase):
    """End to end: output_archive.current_cleanup_binding reaches first_try_cleanup.binding with the store's own
    current queue row and configuration, and returns its technical proof as the cleanup binding."""
    def setUp(self):
        super().setUp()
        self.raw = {**self.raw, 'id': JOB}  # the queue row the cleanup inventory finds by job id

    def serve(self, raw):
        self.store.inputs = lambda: ({'jobs': [raw]}, self.cfg)

    def test_cleanup_gets_the_technical_completion_proof(self):
        import output_archive
        self.serve(self.raw)
        result = output_archive.current_cleanup_binding(self.store, JOB, self.transfers)
        self.assertTrue(result['technical_availability_complete'])
        self.assertFalse(result['quality_pass_claimed'])
        self.assertEqual(result, self.call_binding() | {'proved_at_ns': result['proved_at_ns']})

    def test_a_row_changed_since_the_initial_inventory_is_refused(self):
        import output_archive
        self.serve({**self.raw, 'brief_revision': 'changed'})
        with self.assertRaisesRegex(ValueError, 'Current source row changed after its initial cleanup inventory'):
            output_archive.current_cleanup_binding(self.store, JOB, self.transfers, self.cfg, self.raw)
        self.serve(self.raw)
        with self.assertRaisesRegex(ValueError, 'Cleanup configuration changed'):
            output_archive.current_cleanup_binding(self.store, JOB, self.transfers, {**self.cfg, 'x': 1}, self.raw)


class TestUnresolvedDeliveryHolds(BindingTestBase):
    def test_reserved_transfer_blocks_binding(self):
        with contextlib.closing(sqlite3.connect(str(self.db_path))) as c, c:
            c.execute("UPDATE desktop_transfers SET status='reserved' WHERE id='tid-hero:square'")
        with self.assertRaisesRegex(ValueError, 'Unresolved delivery'):
            self.call_binding()
        for fp, _, _ in self.output_files:
            self.assertTrue(fp.exists(), 'Outputs must survive held binding')


class TestActiveFeedbackHolds(BindingTestBase):
    def test_unhandled_event_blocks_binding(self):
        with contextlib.closing(sqlite3.connect(str(self.db_path))) as c, c:
            c.execute('INSERT INTO events (job,action,payload,created) VALUES (?,?,?,?)',
                      (JOB, 'feedback', '{}', '2026-01-01'))
        with self.assertRaisesRegex(ValueError, 'Active production feedback'):
            self.call_binding()


class TestActiveWorkerHolds(BindingTestBase):
    def test_running_worker_blocks_binding(self):
        with contextlib.closing(sqlite3.connect(str(self.db_path))) as c, c:
            c.execute('INSERT INTO worker VALUES (?,?)',
                      (JOB, json.dumps({'status': 'running'})))
        with self.assertRaisesRegex(ValueError, 'Active production worker'):
            self.call_binding()


class TestMissingOrdinaryProfile(BindingTestBase):
    def test_missing_profile_slot_rejected(self):
        self.plan['members'] = [m for m in self.members if m['slot'] != 'hero:square']
        (self.root / 'data/state/pins/plan.json').write_text(json.dumps(self.plan))
        self.plan_pin = make_pin_file(self.pins, 'plan.json', self.plan)
        self.enrollment['jobs'][JOB]['required_slot_plan'] = self.plan_pin
        (self.root / 'data/state/first-try-cleanup-completion.json').write_text(
            json.dumps(self.enrollment))
        with self.assertRaisesRegex(ValueError, 'Required ordinary format omitted'):
            self.call_binding()


class TestRetainedProofInOutputs(BindingTestBase):
    def test_retained_evidence_in_outputs_refused(self):
        bad = self.outputs / 'retained.json'
        bad.write_text('{}')
        bad_pin = {'path': str(bad), 'sha256': file_sha256(bad)}
        self.enrollment['jobs'][JOB]['retained_evidence'] = [bad_pin]
        (self.root / 'data/state/first-try-cleanup-completion.json').write_text(
            json.dumps(self.enrollment))
        with self.assertRaisesRegex(ValueError, 'Required evidence remains in removable outputs'):
            self.call_binding()


class TestFirstTryStudioAlias(BindingTestBase):
    """all-items-five-r1 first-try exports keep source role `studio` for the 02 slot."""
    def setUp(self):
        super().setUp()
        self.raw['photo_workflow_revision'] = 'all-items-five-r1'
        marker = {'manifest': self.auth_pin, 'authorization': self.auth_pin}
        for m in self.members:
            m['slot'] = m['slot'].replace('detail:', 'studio:', 1)
        for t in self.transfers:
            if t['slot'].startswith('detail:'):
                body = json.loads(t['body'])
                t['slot'] = body['slot'] = t['slot'].replace('detail:', 'studio:', 1)
                body['first_try_delivery'] = marker
                t['body'] = json.dumps(body)
        self.write_plan()

    def write_plan(self):
        self.plan['members'] = self.members
        self.plan_pin = make_pin_file(self.pins, 'plan.json', self.plan)
        self.enrollment['jobs'][JOB]['required_slot_plan'] = self.plan_pin
        (self.root / 'data/state/first-try-cleanup-completion.json').write_text(
            json.dumps(self.enrollment))

    def test_complete_seven_studio_profiles_accepted(self):
        result = self.call_binding()
        self.assertTrue(result['technical_availability_complete'])
        self.assertFalse(result['quality_pass_claimed'])

    def test_missing_studio_profile_rejected(self):
        self.members = [m for m in self.members if m['slot'] != 'studio:square']
        self.write_plan()
        with self.assertRaisesRegex(ValueError, 'Required ordinary format omitted'):
            self.call_binding()

    def test_detail_and_studio_slots_rejected(self):
        self.members.append({**self.members[0], 'slot': 'detail:square'})
        self.write_plan()
        with self.assertRaisesRegex(ValueError, 'Competing detail and studio slots'):
            self.call_binding()

    def test_studio_without_first_try_receipt_rejected(self):
        t = next(t for t in self.transfers if t['slot'] == 'studio:square')
        body = json.loads(t['body']); del body['first_try_delivery']; t['body'] = json.dumps(body)
        with self.assertRaisesRegex(ValueError, 'Studio alias requires first-try delivery'):
            self.call_binding()

    def test_other_workflow_unchanged(self):
        del self.raw['photo_workflow_revision']
        with self.assertRaisesRegex(ValueError, 'Required ordinary format omitted'):
            self.call_binding()

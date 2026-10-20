"""Cleanup lifecycle, 19 October 2026: live-publish hold, theme-library pins, enrollment retirement, cohort builders.

Real temp files and sqlite; only the desktop lock, lsof and the launchd plist location are patched.
Run from the repo root: .venv/bin/python -m unittest tests.test_cleanup_lifecycle_20261019
"""
import hashlib
import json
import os
import sqlite3
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import completed_artifact_cleanup as cleanup  # noqa: E402
import first_try_enrollment_retirement as retirement  # noqa: E402
import cloud_copy_cohort  # noqa: E402
import completed_job_cohort  # noqa: E402
import completion_cleanup  # noqa: E402
import output_archive  # noqa: E402
from test_completed_cleanup_safety import FakeStore, init_db, make_pin, file_sha256  # noqa: E402

COHORT = 'belle-completed-exact-cloud-duplicate-deletion-cohort-r1'


class Base(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()
        for d in ('data/state/cleanup-retained-receipts', 'data/state/pins', 'data/state/delivery-events',
                  'data/state/weekly-delivery-events/day-migrations', 'outputs/run/2026-10-30-midday', 'launchd'):
            (self.root / d).mkdir(parents=True)
        self.db = init_db(self.root / 'data/state/dashboard.sqlite3')
        self.store = FakeStore(self.root, self.db)
        self.queue = {'jobs': [{'id': '2026-10-30-midday', 'source_row': 7, 'brief_revision': 'b1'}]}
        self.store.inputs = lambda: (self.queue, {})
        self.auth = make_pin(self.root / 'data/state/pins', 'auth.json', {'revision': 'completed-job-local-cleanup-r1'})
        for p in (patch('desktop_prepared_delivery.require_lock'), patch('output_archive.active_files', return_value=set()),
                  patch('delivery_events.plist_path', side_effect=lambda day: self.root / 'launchd' / f'{day}.plist')):
            p.start()
            self.addCleanup(p.stop)
        self.counter = 0
        # A simulated Google Drive delivery root: each transfer's exact bytes sit at its destination with a Drive ID.
        self.drive_root = self.root / 'drive'
        self.drive_root.mkdir()
        (self.root / 'config').mkdir(exist_ok=True)
        (self.root / 'config/workflow.json').write_text(json.dumps({'desktop_delivery': {'delivery_root': str(self.drive_root)}}))
        self.drive_ids = {}
        drive = patch('desktop_delivery.drive_id', side_effect=lambda path: self.drive_ids.get(os.path.realpath(str(path)), 'unknown'))
        drive.start()
        self.addCleanup(drive.stop)
        git = ['git', '-C', str(self.root), '-c', 'user.email=t@t', '-c', 'user.name=t']
        subprocess.run(git[:3] + ['init', '-q'], check=True)
        (self.root / 'scripts').mkdir()
        (self.root / 'scripts/x.py').write_text('print(1)')
        subprocess.run(git + ['add', 'scripts/x.py'], check=True)
        subprocess.run(git + ['commit', '-qm', 'base'], check=True)

    def file(self, rel, data=None):
        self.counter += 1
        p = self.root / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(data if data is not None else f'artifact-{self.counter}'.encode())
        return p

    def transfer(self, path, job='2026-10-30-midday', slot='hero:square', tid=None, status='cloud_verified', current=True):
        tid = tid or hashlib.sha256(f'{job}{slot}{path}'.encode()).hexdigest()
        digest, size = file_sha256(path), path.stat().st_size
        dest = self.drive_root / tid[:12] / path.name
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_bytes(path.read_bytes())
        self.drive_ids[os.path.realpath(str(dest))] = 'r-' + tid[:6]
        body = {'job': job, 'slot': slot, 'sha256': digest, 'remote_id': 'r-' + tid[:6], 'parent_id': 'p1',
                'destination': str(dest), 'destination_name': path.name, 'bytes': size,
                'cloud_readback': {'metadata': {'id': 'r-' + tid[:6], 'parents': ['p1'], 'name': path.name, 'size': size}}}
        with sqlite3.connect(self.db) as c:
            c.execute('INSERT INTO desktop_transfers VALUES(?,?,?,?,?,?,?,?)',
                      (tid, job, slot, digest, 'sig', status, json.dumps(body), '2026-10-19T00:00:00+00:00'))
            if current:
                c.execute('INSERT OR REPLACE INTO desktop_slots VALUES(?,?,?)', (job, slot, tid))
        return tid, body

    def review(self, job, data=None):
        path = self.root / f'data/state/reviews/{job}.json'
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(data if data is not None else {'assets': []}))
        return file_sha256(path)

    def attempts(self, job):
        path = self.root / 'data/state/first-try-generation-attempts.json'
        ledger = json.loads(path.read_text()).get('attempts', []) if path.exists() else []
        return completed_job_cohort.attempts_sha256(ledger, job)

    def member(self, p, receipts=(), **extra):
        st = p.lstat()
        m = {'path': str(p), 'device': st.st_dev, 'inode': st.st_ino, 'size': st.st_size, 'mtime_ns': st.st_mtime_ns,
             'ctime_ns': st.st_ctime_ns, 'sha256': file_sha256(p), 'allocated_bytes': st.st_size, **extra}
        if receipts:
            m['receipt_basis'] = [{'transfer_id': t, 'job': '2026-10-30-midday', 'slot': 'hero:square'} for t in receipts]
        return m

    def apply(self, members, name='m.json', journal='j.jsonl', revision=COHORT, **extra):
        pin = make_pin(self.root / 'data/state/pins', name, {'revision': revision, 'no_deletions': True,
                                                             'count': len(members), 'members': members, **extra})
        return cleanup.apply(self.store, manifest=pin, authorization=self.auth,
                             registered_roots=[str(self.root / 'outputs/run')],
                             journal=str(self.root / 'data/state/cleanup-retained-receipts' / journal), desktop_lock=None)

    def enroll(self):
        manifest = self.file('data/state/first-try-manifests/m.json', json.dumps({'exports': []}).encode())
        (self.root / 'data/state/first-try-delivery-pending.json').write_text(json.dumps(
            {'revision': 'first-try-delivery-enrollment-r1', 'manifest': {'path': 'data/state/first-try-manifests/m.json',
                                                                          'sha256': file_sha256(manifest)}}))

    def day_event(self, day='2026-10-30', migrated=True, plist=False):
        p = self.root / 'data/state/delivery-events' / f'{day}.event.json'
        p.write_text(json.dumps({'revision': 'calendar-horizon-events-r1', 'status': 'armed', 'posting_date': day}))
        raw = p.read_bytes()
        sha = hashlib.sha256(raw).hexdigest()
        if migrated:
            (self.root / 'data/state/weekly-delivery-events/day-migrations' / f'{day}.{sha[:16]}.json').write_text(json.dumps(
                {'revision': 'weekly-horizon-events-r1', 'posting_date': day, 'day_event': {'path': str(p), 'sha256': sha}}))
        if plist:
            (self.root / 'launchd' / f'{day}.plist').write_text('x')
        return p


class LivePublishHold(Base):
    def test_enrollment_holds_before_any_journal_or_unlink(self):
        p = self.file('outputs/run/2026-10-30-midday/hero.png')
        tid, _ = self.transfer(p)
        self.enroll()
        with self.assertRaisesRegex(ValueError, 'first-try publish is live'):
            self.apply([self.member(p, [tid])])
        self.assertTrue(p.exists())
        self.assertFalse((self.root / 'data/state/cleanup-retained-receipts/j.jsonl').exists())

    def test_enrollment_created_mid_run_stops_further_unlinks_and_resume_finishes_after_retirement(self):
        a, b = self.file('outputs/run/2026-10-30-midday/a.png'), self.file('outputs/run/2026-10-30-midday/b.png')
        ta, _ = self.transfer(a, slot='a')
        tb, _ = self.transfer(b, slot='b')
        members = [self.member(a, [ta]), self.member(b, [tb])]
        for m, slot in zip(members, ('a', 'b')):
            m['receipt_basis'][0]['slot'] = slot
        real_unlink, calls = Path.unlink, []

        def unlink(path, *args, **kwargs):
            real_unlink(path, *args, **kwargs)
            calls.append(path)
            if len(calls) == 1:
                self.enroll()
        with patch.object(Path, 'unlink', unlink):
            with self.assertRaisesRegex(ValueError, 'first-try publish is live'):
                self.apply(members)
        self.assertEqual(sum(x.exists() for x in (a, b)), 1)
        (self.root / 'data/state/first-try-delivery-pending.json').unlink()
        result = self.apply(members)
        self.assertEqual(result['status'], 'completed')
        self.assertFalse(a.exists() or b.exists())

    def test_library_declaration_added_mid_run_is_honoured_in_the_next_directory(self):
        a = self.file('outputs/run/2026-10-30-midday/first/a.png')
        b = self.file('outputs/run/2026-10-30-midday/second/b.png')
        ta, _ = self.transfer(a, slot='a')
        tb, _ = self.transfer(b, slot='b')
        members = [self.member(a, [ta]), self.member(b, [tb])]
        for m, slot in zip(members, ('a', 'b')):
            m['receipt_basis'][0]['slot'] = slot

        def declare():
            (self.root / 'assets/scents/library').mkdir(parents=True)
            (self.root / 'assets/scents/library/spec.json').write_text(json.dumps(
                {'layers': [{'notes': [{'png': str(b.relative_to(self.root))}]}]}))   # b becomes a reusable note art
        with self.assertRaisesRegex(ValueError, 'Reusable library input is not disposable'):
            self.hooked_apply(members, declare)
        self.assertFalse(a.exists())
        self.assertTrue(b.exists())

    def test_library_declaration_in_a_registered_external_root_mid_run_is_honoured(self):
        # data/references is scanned for bundles only; a registered root there gets spec scanning only through
        # its registration, which repeated refreshes must keep.
        ext = self.root / 'data/references/run-x'
        files = [self.file(f'data/references/run-x/{d}/{n}.png') for d, n in (('first', 'a'), ('second', 'b'), ('third', 'c'))]
        members = []
        for f, slot in zip(files, 'abc'):
            tid, _ = self.transfer(f, slot=slot)
            m = self.member(f, [tid])
            m['receipt_basis'][0]['slot'] = slot
            members.append(m)
        pin = make_pin(self.root / 'data/state/pins', 'ext.json', {'revision': COHORT, 'no_deletions': True,
                                                                  'count': 3, 'members': members})
        real_unlink, calls = Path.unlink, []

        def unlink(path, *args, **kwargs):
            real_unlink(path, *args, **kwargs)
            calls.append(path)
            if len(calls) == 2:   # after two refreshes, declare c inside the registered external root
                (ext / 'specs').mkdir()
                (ext / 'specs/notes.json').write_text(json.dumps({'layers': [{'notes': [{'png': str(files[2].relative_to(self.root))}]}]}))
        with patch.object(Path, 'unlink', unlink), self.assertRaisesRegex(ValueError, 'Reusable library input is not disposable'):
            cleanup.apply(self.store, manifest=pin, authorization=self.auth, registered_roots=[str(ext)],
                          journal=str(self.root / 'data/state/cleanup-retained-receipts/ext.jsonl'), desktop_lock=None)
        self.assertTrue(files[2].exists())

    def test_exact_copy_receipt_downgraded_mid_run_stops_before_its_unlink(self):
        a, b = self.file('outputs/run/2026-10-30-midday/a.png'), self.file('outputs/run/2026-10-30-midday/b.png')
        ta, _ = self.transfer(a, slot='a')
        tb, _ = self.transfer(b, slot='b')
        members = [self.member(a, [ta]), self.member(b, [tb])]
        for m, slot in zip(members, ('a', 'b')):
            m['receipt_basis'][0]['slot'] = slot
        real_unlink, calls = Path.unlink, []

        def unlink(path, *args, **kwargs):
            real_unlink(path, *args, **kwargs)
            calls.append(path)
            if len(calls) == 1:
                with sqlite3.connect(self.db) as c:   # another process marks the remaining copy's receipt uncertain
                    c.execute("UPDATE desktop_transfers SET status='needs_attention'")
        with patch.object(Path, 'unlink', unlink), self.assertRaisesRegex(ValueError, 'Cloud receipt identity differs'):
            self.apply(members)
        self.assertEqual(sum(x.exists() for x in (a, b)), 1)

    def three(self):
        files = [self.file(f'outputs/run/2026-10-30-midday/{n}.png') for n in 'abc']
        members = []
        for f, slot in zip(files, 'abc'):
            tid, _ = self.transfer(f, slot=slot)
            m = self.member(f, [tid])
            m['receipt_basis'][0]['slot'] = slot
            members.append(m)
        return files, members

    def hooked_apply(self, members, hook, **extra):
        real_unlink, calls = Path.unlink, []

        def unlink(path, *args, **kwargs):
            real_unlink(path, *args, **kwargs)
            calls.append(path)
            if len(calls) == 1:
                hook()
        with patch.object(Path, 'unlink', unlink):
            return self.apply(members, **extra)

    def test_later_member_receipt_downgraded_is_caught_at_its_own_unlink(self):
        files, members = self.three()

        def downgrade_c():
            with sqlite3.connect(self.db) as c:
                c.execute("UPDATE desktop_transfers SET status='needs_attention' WHERE slot='c'")
        with self.assertRaisesRegex(ValueError, 'Cloud receipt identity differs'):
            self.hooked_apply(members, downgrade_c)
        self.assertEqual([f.exists() for f in files], [False, False, True])

    def test_active_directory_starting_to_use_a_member_mid_run_stops_it(self):
        files, members = self.three()
        active = self.root / 'outputs/active'
        active.mkdir(parents=True)
        with self.assertRaisesRegex(ValueError, 'still used by an active job or plan'):
            self.hooked_apply(members, lambda: (active / 'plan.json').write_text(json.dumps({'input': str(files[1])})),
                              excluded_directories=[str(active)])
        self.assertTrue(files[1].exists() and files[2].exists())

    def test_member_inside_an_active_directory_is_refused(self):
        inside = self.file('outputs/run/active/copy.png')
        tid, _ = self.transfer(inside, slot='x')
        m = self.member(inside, [tid])
        m['receipt_basis'][0]['slot'] = 'x'
        with self.assertRaisesRegex(ValueError, 'inside an active directory'):
            self.apply([m], excluded_directories=[str(self.root / 'outputs/run/active')])
        self.assertTrue(inside.exists())

    def test_weekly_event_armed_holds_consumed_passes(self):
        p = self.file('outputs/run/2026-10-30-midday/hero.png')
        tid, _ = self.transfer(p)
        week = self.root / 'data/state/weekly-delivery-events/2026-10-26.event.json'
        week.write_text(json.dumps({'status': 'armed'}))
        with self.assertRaisesRegex(ValueError, 'weekly event armed'):
            self.apply([self.member(p, [tid])])
        week.write_text(json.dumps({'status': 'consumed'}))
        self.assertEqual(self.apply([self.member(p, [tid])], journal='k.jsonl')['status'], 'completed')

    def test_day_event_semantics_follow_the_owner(self):
        p = self.file('outputs/run/2026-10-30-midday/hero.png')
        tid, _ = self.transfer(p)
        self.day_event(migrated=False)
        self.assertTrue(cleanup.live_publish(self.root))
        self.day_event(migrated=True, plist=True)   # rollback restored the wake: still active
        self.assertTrue(cleanup.live_publish(self.root))
        (self.root / 'launchd/2026-10-30.plist').unlink()
        self.assertEqual(cleanup.live_publish(self.root), [])
        self.assertEqual(self.apply([self.member(p, [tid])])['status'], 'completed')

    def test_wake_restored_mid_run_stops_further_unlinks(self):
        a, b = self.file('outputs/run/2026-10-30-midday/a.png'), self.file('outputs/run/2026-10-30-midday/b.png')
        ta, _ = self.transfer(a, slot='a')
        tb, _ = self.transfer(b, slot='b')
        members = [self.member(a, [ta]), self.member(b, [tb])]
        for m, slot in zip(members, ('a', 'b')):
            m['receipt_basis'][0]['slot'] = slot
        self.day_event(migrated=True)
        real_unlink, calls = Path.unlink, []

        def unlink(path, *args, **kwargs):
            real_unlink(path, *args, **kwargs)
            calls.append(path)
            if len(calls) == 1:
                (self.root / 'launchd/2026-10-30.plist').write_text('restored')   # rollback re-armed the day wake
        with patch.object(Path, 'unlink', unlink):
            with self.assertRaisesRegex(ValueError, 'first-try publish is live'):
                self.apply(members)
        self.assertEqual(sum(x.exists() for x in (a, b)), 1)

    def test_migration_receipt_removed_mid_run_stops_further_unlinks(self):
        a, b = self.file('outputs/run/2026-10-30-midday/a.png'), self.file('outputs/run/2026-10-30-midday/b.png')
        ta, _ = self.transfer(a, slot='a')
        tb, _ = self.transfer(b, slot='b')
        members = [self.member(a, [ta]), self.member(b, [tb])]
        for m, slot in zip(members, ('a', 'b')):
            m['receipt_basis'][0]['slot'] = slot
        self.day_event(migrated=True)
        real_unlink, calls = Path.unlink, []

        def unlink(path, *args, **kwargs):
            real_unlink(path, *args, **kwargs)
            calls.append(path)
            if len(calls) == 1:
                for r in (self.root / 'data/state/weekly-delivery-events/day-migrations').glob('*.json'):
                    real_unlink(r)   # migration evidence withdrawn: the day event is active again
        with patch.object(Path, 'unlink', unlink):
            with self.assertRaisesRegex(ValueError, 'first-try publish is live'):
                self.apply(members)
        self.assertEqual(sum(x.exists() for x in (a, b)), 1)

    def test_corrupt_migration_receipt_holds(self):
        e = self.day_event(migrated=False)
        sha = hashlib.sha256(e.read_bytes()).hexdigest()
        (self.root / 'data/state/weekly-delivery-events/day-migrations' / f'2026-10-30.{sha[:16]}.json').write_text('{"x":1}')
        with self.assertRaises(ValueError):
            cleanup.live_publish(self.root)


class ThemeLibraryPins(Base):
    def theme(self, chain_path):
        p = self.file('outputs/run/2026-10-30-midday/slide.png')
        tid, body = self.transfer(p, slot='carousel-01:carousel-4x5')
        body['first_try_delivery'] = {'manifest': {'path': 'data/state/first-try-manifests/old.json', 'sha256': 'x'}}
        body['source_carousel'] = {'carousel_chain': {'path': chain_path, 'sha256': 'y'}}
        with sqlite3.connect(self.db) as c:
            c.execute('UPDATE desktop_transfers SET body=? WHERE id=?', (json.dumps(body), tid))
        (self.root / 'data/state/theme-library.json').write_text(json.dumps(
            {'series': [{'members': [{'transfer_id': tid}]}]}))
        return tid

    def test_relative_pin_refused(self):
        chain = self.file('outputs/run/2026-10-30-midday/chain.json')
        tid, _ = self.transfer(chain, slot='odd')
        self.theme('outputs/run/2026-10-30-midday/chain.json')
        m = self.member(chain, [tid])
        m['receipt_basis'][0]['slot'] = 'odd'
        with self.assertRaisesRegex(ValueError, 'theme-library'):
            self.apply([m])
        self.assertTrue(chain.exists())

    def test_pre_move_absolute_pin_refused(self):
        chain = self.file('outputs/run/2026-10-30-midday/chain.json')
        old = self.root.parent / (self.root.name + '-oldroot')
        os.symlink(self.root, old)
        self.addCleanup(old.unlink)
        protected = set()
        cleanup._add_paths(self.root, [str(old / 'outputs/run/2026-10-30-midday/chain.json')], protected)
        with self.assertRaisesRegex(ValueError, 'theme-library'):
            cleanup.require_not_protected(chain, protected)

    def test_unknown_theme_transfer_holds(self):
        (self.root / 'data/state/theme-library.json').write_text(json.dumps({'series': [{'members': [{'transfer_id': 'nope'}]}]}))
        with sqlite3.connect(self.db) as c:
            c.row_factory = sqlite3.Row
            with self.assertRaisesRegex(ValueError, 'original receipt missing'):
                cleanup.theme_library_pins(self.root, c)


class Retirement(Base):
    def setUp(self):
        super().setUp()
        with sqlite3.connect(self.db) as c:
            pass
        self.exports = []
        for slot in ('hero:square', 'hero:story'):
            p = self.file(f'outputs/run/2026-10-30-midday/{slot.replace(":", "-")}.png')
            tid, _ = self.transfer(p, slot=slot)
            self.exports.append({'job': '2026-10-30-midday', 'slot': slot, 'sha256': file_sha256(p)})
        manifest = self.file('data/state/first-try-manifests/m.json', json.dumps({'exports': self.exports}).encode())
        self.enrollment = self.root / 'data/state/first-try-delivery-pending.json'
        self.enrollment.write_text(json.dumps({'revision': 'first-try-delivery-enrollment-r1', 'manifest': {
            'path': 'data/state/first-try-manifests/m.json', 'sha256': file_sha256(manifest)}}))
        self.manifest = manifest

    def test_fully_delivered_retires_with_exact_tombstone(self):
        before = self.enrollment.read_bytes()
        proof = retirement.check(self.store)
        self.assertTrue(proof['retirable'])
        result = retirement.retire(self.store, None, proof['members_sha256'])
        self.assertFalse(self.enrollment.exists())
        tomb = json.loads((self.root / result['tombstone']).read_text())
        self.assertEqual(tomb['enrollment_text'].encode(), before)
        self.assertTrue(self.manifest.exists())
        self.assertEqual(cleanup.live_publish(self.root), [])

    def test_superseded_or_unverified_owner_not_retirable(self):
        p = self.file('outputs/run/2026-10-30-midday/new.png')
        self.transfer(p, slot='hero:story', tid='newer', status='handed_to_drive')
        proof = retirement.check(self.store)
        self.assertFalse(proof['retirable'])
        self.assertEqual([u['slot'] for u in proof['undelivered']], ['hero:story'])
        with self.assertRaisesRegex(ValueError, 'not fully delivered'):
            retirement.retire(self.store, None, proof['members_sha256'])
        self.assertTrue(self.enrollment.exists())

    def test_historical_verified_bytes_do_not_count_when_current_owner_differs(self):
        p = self.root / 'outputs/run/2026-10-30-midday/hero-story.png'
        newer = self.file('outputs/run/2026-10-30-midday/newer.png')
        self.transfer(newer, slot='hero:story', tid='newer-owner')   # current owner, different bytes, also verified
        proof = retirement.check(self.store)
        self.assertFalse(proof['retirable'])
        self.assertTrue(p.exists())

    def test_wrong_migration_receipt_keeps_day_event_active(self):
        e = self.day_event(migrated=False)
        sha = hashlib.sha256(e.read_bytes()).hexdigest()
        (self.root / 'data/state/weekly-delivery-events/day-migrations' / f'2026-10-30.{sha[:16]}.json').write_text(json.dumps(
            {'revision': 'weekly-horizon-events-r1', 'posting_date': '2026-10-30', 'day_event': {'path': str(e), 'sha256': '0' * 64}}))
        with self.assertRaises(ValueError):
            retirement.check(self.store)
        self.assertTrue(self.enrollment.exists())

    def test_reserved_transfer_or_active_event_blocks(self):
        self.day_event(migrated=False)
        self.assertFalse(retirement.check(self.store)['retirable'])
        (self.root / 'data/state/delivery-events/2026-10-30.event.json').unlink()
        p = self.file('outputs/run/2026-10-30-midday/x.png')
        self.transfer(p, slot='other', tid='res', status='reserved', current=False)
        with self.assertRaisesRegex(ValueError, 'Unresolved transfer'):
            retirement.check(self.store)

    def test_membership_drift_refuses_and_interrupted_retirement_resumes(self):
        proof = retirement.check(self.store)
        with self.assertRaisesRegex(ValueError, 'differs from the reviewed proof'):
            retirement.retire(self.store, None, '0' * 64)
        self.assertTrue(self.enrollment.exists())
        real_unlink = Path.unlink

        def crash(path, *a, **k):
            if path == self.enrollment:
                raise OSError('interrupted between tombstone and unlink')
            return real_unlink(path, *a, **k)
        with patch.object(Path, 'unlink', crash), self.assertRaises(OSError):
            retirement.retire(self.store, None, proof['members_sha256'])
        self.assertTrue(self.enrollment.exists())
        self.assertEqual(retirement.retire(self.store, None, proof['members_sha256'])['status'], 'retired')
        self.assertFalse(self.enrollment.exists())

    def test_conflicting_tombstone_holds(self):
        proof = retirement.check(self.store)
        tomb = self.root / retirement.TOMBSTONES / (proof['enrollment']['sha256'][:16] + '.json')
        tomb.parent.mkdir(parents=True)
        tomb.write_text('{"revision": "other"}')
        with self.assertRaisesRegex(ValueError, 'does not match this enrollment'):
            retirement.retire(self.store, None, proof['members_sha256'])
        self.assertTrue(self.enrollment.exists())


class Builders(Base):
    def test_cloud_copy_cohort_only_exact_delivered_bytes(self):
        delivered = self.file('outputs/run/review/copy.png')
        tid, _ = self.transfer(delivered)
        self.file('outputs/run/review/master.png')
        incomplete = self.file('outputs/run/review/incomplete.png')
        tid2, body = self.transfer(incomplete, slot='x')
        body['cloud_readback'] = {}
        with sqlite3.connect(self.db) as c:
            c.execute('UPDATE desktop_transfers SET body=? WHERE id=?', (json.dumps(body), tid2))
        wrong = self.file('outputs/run/review/wrong-parent.png')
        tid3, body3 = self.transfer(wrong, slot='z')
        body3['cloud_readback']['metadata']['parents'] = ['other']
        with sqlite3.connect(self.db) as c:
            c.execute('UPDATE desktop_transfers SET body=? WHERE id=?', (json.dumps(body3), tid3))
        active = self.file('outputs/active/proof.json', json.dumps({'uses': 'outputs/run/review/kept.png'}).encode())
        kept = self.file('outputs/run/review/kept.png')
        self.transfer(kept, slot='y')
        os.symlink(delivered, self.root / 'outputs/run/review/link.png')
        result = cloud_copy_cohort.build(self.root, ['outputs/run'], ['outputs/active'])
        self.assertEqual([m['path'] for m in result['members']], [str(delivered)])
        self.assertEqual(result['skipped']['cloud_proof_incomplete'], 2)
        self.assertEqual(result['skipped']['active_reference'], 1)
        self.assertEqual(result['members'][0]['receipt_basis'][0]['transfer_id'], tid)
        self.assertTrue(active.exists())

    def job_setup(self):
        job = '2026-10-30-midday'
        export = self.file(f'outputs/run/{job}/exports/hero-square.png')
        master = self.file(f'outputs/run/{job}/masters/hero.png')
        code = self.file(f'outputs/run/{job}/snapshot/edited.PY', b'print(2)')   # not in git history: kept
        self.copy = self.file(f'outputs/run/{job}/snapshot/x.py', b'print(1)')   # committed bytes: removable
        self.backup = self.file(f'outputs/run/{job}-backup/m.png')
        other = self.file('outputs/run/2026-10-30-midday--other/m.png')
        tid, _ = self.transfer(export)
        manifest = self.file('data/state/first-try-manifests/m.json', json.dumps(
            {'exports': [{'job': job, 'slot': 'hero:square', 'sha256': file_sha256(export)}]}).encode())
        exports = json.loads(manifest.read_text())['exports']
        return job, export, master, code, other, self.declare(job, manifest, exports)

    def declare(self, job, manifest, exports, review=None):
        return [{'manifest': {'path': str(manifest), 'sha256': file_sha256(manifest)}, 'basis': 'test declaration',
                 'jobs': {job: {'source_row': 7, 'brief_revision': 'b1', 'slots_sha256': completed_job_cohort.slots_sha256(exports),
                                'review_sha256': self.review(job, review), 'attempts_sha256': self.attempts(job)}}}]

    def test_job_cohort_exports_and_masters_leave_together_from_db_proof(self):
        job, export, master, code, other, pin = self.job_setup()
        out = self.root / 'data/state/cleanup-retained-receipts/jobs'
        result = completed_job_cohort.build(self.root, pin, [], out,
                                            queue={job: {'source_row': 7, 'brief_revision': 'b1'}})
        self.assertEqual(sorted(m['path'] for m in result['members']), sorted([str(export), str(master), str(self.copy)]))
        self.assertEqual(result['skipped']['code_or_workbook'], 1)
        pin2 = make_pin(self.root / 'data/state/pins', 'jm.json', result)
        export.unlink()   # an export already gone (e.g. earlier leaf cleanup) must not strand the master
        result['members'] = [m for m in result['members'] if m['path'] != str(export)]
        result['count'] = len(result['members'])
        pin2 = make_pin(self.root / 'data/state/pins', 'jm2.json', result)
        applied = cleanup.apply(self.store, manifest=pin2, authorization=self.auth,
                                registered_roots=[str(self.root / 'outputs/run')],
                                journal=str(self.root / 'data/state/cleanup-retained-receipts/job.jsonl'), desktop_lock=None)
        self.assertEqual(applied['status'], 'completed')
        self.assertFalse(master.exists() or self.copy.exists())
        self.assertTrue(code.exists() and other.exists() and self.backup.exists())

    def test_review_named_originals_inside_a_job_tree_are_kept_and_refused(self):
        job, export, master, code, other, decl = self.job_setup()
        original = self.file(f'outputs/run/{job}/intake/official.jpg')
        single = self.file(f'outputs/run/{job}/intake/bottle.png')
        marked = self.file(f'outputs/run/{job}/intake/marked.jpg')
        manifest = self.root / 'data/state/first-try-manifests/m.json'
        decl = self.declare(job, manifest, json.loads(manifest.read_text())['exports'], review={
            'reference_path': f'outputs/run/{job}/intake/bottle.png', 'official_url': 'https://example.com/p',
            'handbag_identity': {'references': [{'path': f'outputs/run/{job}/intake/official.jpg'}]},
            'assets': [{'path': f'outputs/run/{job}/masters/hero.png'},
                       {'path': f'outputs/run/{job}/intake/marked.jpg', 'permitted_use': 'reference_only'}]})
        result = completed_job_cohort.build(self.root, decl, [], self.root / 'data/state/x',
                                            queue={job: {'source_row': 7, 'brief_revision': 'b1'}})
        paths = [m['path'] for m in result['members']]
        self.assertNotIn(str(original), paths)
        self.assertNotIn(str(marked), paths)
        self.assertNotIn(str(single), paths)
        self.assertIn(str(master), paths)
        self.assertEqual(result['skipped']['review_original'], 3)
        forced = {**result, 'members': [self.member(original, owner_jobs=[job], reusable_original=False,
                                                    artifact_basis='x', sha256=None)], 'count': 1}
        pin = make_pin(self.root / 'data/state/pins', 'forced.json', forced)
        with self.assertRaisesRegex(ValueError, 'retained review names'):
            cleanup.apply(self.store, manifest=pin, authorization=self.auth, registered_roots=[str(self.root / 'outputs/run')],
                          journal=str(self.root / 'data/state/cleanup-retained-receipts/f.jsonl'), desktop_lock=None)
        self.assertTrue(original.exists())

    def test_masters_borrowed_by_active_work_are_kept_and_refused(self):
        job, export, master, code, other, decl = self.job_setup()
        self.review('2026-11-02-morning', {'assets': [{'path': f'outputs/run/{job}/masters/hero.png', 'role': 'creative_original'}]})
        plan = self.file('data/plans/owned.json', json.dumps({'job': '2026-11-02-morning', 'uses': str(export.relative_to(self.root))}).encode())
        self.file('data/plans/odd-owner.json', json.dumps({'job': {'id': 'x'}, 'uses': 'nothing'}).encode())   # non-string owner
        q = {job: {'source_row': 7, 'brief_revision': 'b1'}}
        result = completed_job_cohort.build(self.root, decl, [], self.root / 'data/state/x', queue=q)
        paths = [m['path'] for m in result['members']]
        self.assertNotIn(str(master), paths)
        self.assertNotIn(str(export), paths)
        self.assertEqual(result['skipped']['active_consumer'], 2)
        forced = {**result, 'members': [self.member(master, owner_jobs=[job], reusable_original=False, artifact_basis='x', sha256=None)], 'count': 1}
        pin = make_pin(self.root / 'data/state/pins', 'borrowed.json', forced)
        with self.assertRaisesRegex(ValueError, 'still used by an active job'):
            cleanup.apply(self.store, manifest=pin, authorization=self.auth, registered_roots=[str(self.root / 'outputs/run')],
                          journal=str(self.root / 'data/state/cleanup-retained-receipts/b.jsonl'), desktop_lock=None)
        self.assertTrue(master.exists() and plan.exists())

    def test_listed_active_plan_outside_plans_and_assets_protects_and_unreadable_one_holds(self):
        job, export, master, code, other, decl = self.job_setup()
        self.file('outputs/pending/composition-plan.json', json.dumps({'uses': str(master)}).encode())
        q = {job: {'source_row': 7, 'brief_revision': 'b1'}}
        result = completed_job_cohort.build(self.root, decl, [], self.root / 'data/state/x', queue=q,
                                            active_plans=['outputs/pending/composition-plan.json'])
        self.assertNotIn(str(master), [m['path'] for m in result['members']])
        forced = {**result, 'members': [self.member(master, owner_jobs=[job], reusable_original=False, artifact_basis='x', sha256=None)], 'count': 1}
        pin = make_pin(self.root / 'data/state/pins', 'listed.json', forced)
        with self.assertRaisesRegex(ValueError, 'still used by an active job'):
            cleanup.apply(self.store, manifest=pin, authorization=self.auth, registered_roots=[str(self.root / 'outputs/run')],
                          journal=str(self.root / 'data/state/cleanup-retained-receipts/l.jsonl'), desktop_lock=None)
        self.assertTrue(master.exists())
        with self.assertRaisesRegex(ValueError, 'Listed active plan is unreadable'):
            completed_job_cohort.build(self.root, decl, [], self.root / 'data/state/y', queue=q,
                                       active_plans=['outputs/pending/missing.json'])

    def test_listed_active_plan_inside_a_completed_job_tree_is_itself_kept(self):
        job, export, master, code, other, decl = self.job_setup()
        plan = self.file(f'outputs/run/{job}/active-plan.json', json.dumps({'uses': 'nothing'}).encode())
        result = completed_job_cohort.build(self.root, decl, [], self.root / 'data/state/x',
                                            queue={job: {'source_row': 7, 'brief_revision': 'b1'}},
                                            active_plans=[f'outputs/run/{job}/active-plan.json'])
        self.assertNotIn(str(plan), [m['path'] for m in result['members']])

    def test_symlinked_listed_active_plan_is_refused(self):
        job, export, master, code, other, decl = self.job_setup()
        target = self.file('outside/plan.json', json.dumps({'uses': str(master)}).encode())
        (self.root / 'outputs/pending').mkdir(parents=True)
        os.symlink(target, self.root / 'outputs/pending/plan.json')
        os.symlink(target.parent, self.root / 'outputs/linked-dir')
        for rel in ('outputs/pending/plan.json', 'outputs/linked-dir/plan.json'):
            with self.assertRaisesRegex(ValueError, 'must not be a symlink'):
                completed_job_cohort.build(self.root, decl, [], self.root / 'data/state/x',
                                           queue={job: {'source_row': 7, 'brief_revision': 'b1'}}, active_plans=[rel])
        self.file('outputs/pending2/plan.json', b'{}')
        for rel, message in (('outputs/linked-dir/../pending2/plan.json', 'without \\.\\.'),
                             (str(self.root / 'outputs/pending2/plan.json'), 'project-relative')):
            with self.assertRaisesRegex(ValueError, message):
                completed_job_cohort.build(self.root, decl, [], self.root / 'data/state/x',
                                           queue={job: {'source_row': 7, 'brief_revision': 'b1'}}, active_plans=[rel])

    def test_declaration_manifest_inside_a_job_tree_is_never_a_member(self):
        job = '2026-10-30-midday'
        export = self.file(f'outputs/run/{job}/exports/hero-square.png')
        self.transfer(export)
        manifest = self.file(f'outputs/run/{job}/first-try-manifest.json', json.dumps(
            {'exports': [{'job': job, 'slot': 'hero:square', 'sha256': file_sha256(export)}]}).encode())
        decl = self.declare(job, manifest, json.loads(manifest.read_text())['exports'])
        result = completed_job_cohort.build(self.root, decl, [], self.root / 'data/state/x',
                                            queue={job: {'source_row': 7, 'brief_revision': 'b1'}})
        self.assertIn(str(export), [m['path'] for m in result['members']])
        self.assertNotIn(str(manifest), [m['path'] for m in result['members']])
        self.assertEqual(result['skipped']['declaration_manifest'], 1)

    def test_any_cohort_naming_an_adopted_declaration_manifest_is_refused_before_deleting_it(self):
        job = '2026-10-30-midday'
        manifest = self.file(f'outputs/run/{job}/first-try-manifest.json', b'{"exports": []}')
        (self.root / 'data/state/completion-cleanup.json').write_text(json.dumps(
            {'complete_manifests': [{'manifest': {'path': str(manifest.relative_to(self.root)), 'sha256': file_sha256(manifest)}}]}))
        member = self.member(manifest, owner_jobs=[job], reusable_original=False, artifact_basis='phase-2', sha256=None)
        pin = make_pin(self.root / 'data/state/pins', 'decl.json', {'revision': cleanup.JOB_COHORT, 'no_deletions': True,
                                                                     'count': 1, 'members': [member]})
        with self.assertRaisesRegex(ValueError, 'declaration manifest is not disposable'):
            cleanup.apply(self.store, manifest=pin, authorization=self.auth, registered_roots=[str(self.root / 'outputs/run')],
                          journal=str(self.root / 'data/state/cleanup-retained-receipts/decl.jsonl'), desktop_lock=None)
        self.assertTrue(manifest.exists())

    def test_plan_without_a_job_owner_keeps_what_it_names(self):
        job, export, master, code, other, decl = self.job_setup()
        self.file('data/plans/generic-export.json', json.dumps({'source': str(master.relative_to(self.root))}).encode())
        result = completed_job_cohort.build(self.root, decl, [], self.root / 'data/state/x',
                                            queue={job: {'source_row': 7, 'brief_revision': 'b1'}})
        self.assertNotIn(str(master), [m['path'] for m in result['members']])

    def test_plan_relative_source_is_kept(self):
        job, export, master, code, other, decl = self.job_setup()
        self.file('data/plans/export.json', json.dumps({'source': f'../../outputs/run/{job}/masters/hero.png'}).encode())
        result = completed_job_cohort.build(self.root, decl, [], self.root / 'data/state/x',
                                            queue={job: {'source_row': 7, 'brief_revision': 'b1'}})
        self.assertNotIn(str(master), [m['path'] for m in result['members']])

    def test_document_relative_sources_in_active_directories_and_listed_plans_are_kept(self):
        job, export, master, code, other, decl = self.job_setup()
        q = {job: {'source_row': 7, 'brief_revision': 'b1'}}
        self.file('outputs/active/export-spec.json', json.dumps({'source': f'../run/{job}/masters/hero.png'}).encode())
        result = completed_job_cohort.build(self.root, decl, ['outputs/active'], self.root / 'data/state/x', queue=q)
        self.assertNotIn(str(master), [m['path'] for m in result['members']])
        forced = {**result, 'excluded_directories': [str(self.root / 'outputs/active')], 'count': 1,
                  'members': [self.member(master, owner_jobs=[job], reusable_original=False, artifact_basis='x', sha256=None)]}
        pin = make_pin(self.root / 'data/state/pins', 'rel.json', forced)
        with self.assertRaisesRegex(ValueError, 'still used by an active job'):
            cleanup.apply(self.store, manifest=pin, authorization=self.auth, registered_roots=[str(self.root / 'outputs/run')],
                          journal=str(self.root / 'data/state/cleanup-retained-receipts/rel.jsonl'), desktop_lock=None)
        self.assertTrue(master.exists())
        self.file('outputs/pending/plan.json', json.dumps({'source': f'../run/{job}/exports/hero-square.png'}).encode())
        result = completed_job_cohort.build(self.root, decl, [], self.root / 'data/state/y', queue=q,
                                            active_plans=['outputs/pending/plan.json'])
        self.assertNotIn(str(export), [m['path'] for m in result['members']])

    def test_reopened_job_with_an_old_removal_record_still_protects_what_it_borrows(self):
        job, export, master, code, other, decl = self.job_setup()
        reopened = '2026-11-02-morning'
        self.review(reopened, {'assets': [{'path': f'outputs/run/{job}/masters/hero.png'}]})
        archive = self.root / 'data/state/output-archives'
        archive.mkdir(parents=True, exist_ok=True)
        output_archive.save(self.store, {'job': reopened, 'status': 'removed', 'mode': 'final_outputs_only', 'members': {}})
        result = completed_job_cohort.build(self.root, decl, [], self.root / 'data/state/x',
                                            queue={job: {'source_row': 7, 'brief_revision': 'b1'}})
        self.assertNotIn(str(master), [m['path'] for m in result['members']])

    def staged(self, name):
        job, export, master, code, other, decl = self.job_setup()
        result = completed_job_cohort.build(self.root, decl, [], self.root / f'data/state/cleanup-retained-receipts/{name}',
                                            queue={job: {'source_row': 7, 'brief_revision': 'b1'}})
        return job, export, master, make_pin(self.root / 'data/state/pins', name + '.json', result)

    def apply_with_hook(self, pin, name, hook):
        real_unlink, calls = Path.unlink, []

        def unlink(path, *args, **kwargs):
            real_unlink(path, *args, **kwargs)
            calls.append(path)
            if len(calls) == 1:
                hook()
        with patch.object(Path, 'unlink', unlink):
            cleanup.apply(self.store, manifest=pin, authorization=self.auth, registered_roots=[str(self.root / 'outputs/run')],
                          journal=str(self.root / f'data/state/cleanup-retained-receipts/{name}.jsonl'), desktop_lock=None)
        return calls

    def test_plan_that_starts_borrowing_mid_run_stops_further_unlinks(self):
        job, export, master, pin = self.staged('plan')
        members = json.loads(Path(pin['path']).read_text())['members']
        nxt = members[1]['path']
        with self.assertRaisesRegex(ValueError, 'still used by an active job or plan'):
            self.apply_with_hook(pin, 'plan', lambda: self.file('data/plans/new.json', json.dumps(
                {'job': '2026-11-03-morning', 'input': nxt}).encode()))
        self.assertTrue(Path(nxt).exists())

    def test_declaration_adopted_mid_run_stops_before_that_manifest(self):
        job, export, master, pin = self.staged('adopt')
        nxt = Path(json.loads(Path(pin['path']).read_text())['members'][1]['path'])
        with self.assertRaisesRegex(ValueError, 'declaration manifest is not disposable'):
            self.apply_with_hook(pin, 'adopt', lambda: (self.root / 'data/state/completion-cleanup.json').write_text(json.dumps(
                {'complete_manifests': [{'manifest': {'path': str(nxt.relative_to(self.root)), 'sha256': file_sha256(nxt)}}]})))
        self.assertTrue(nxt.exists())

    def test_dashboard_event_mid_run_stops_further_unlinks(self):
        job, export, master, pin = self.staged('event')

        def event():
            with sqlite3.connect(self.db) as c:
                c.execute("INSERT INTO events(job,action,payload,created) VALUES(?,?,?,?)", (job, 'comment_draft', '{}', 'now'))
        with self.assertRaisesRegex(ValueError, 'Unhandled job event'):
            self.apply_with_hook(pin, 'event', event)

    def test_replaced_slot_owner_is_refused(self):
        job, export, master, pin = self.staged('owner')
        newer = self.file(f'outputs/run/{job}/exports/hero-square-v2.png')
        self.transfer(newer, job=job, slot='hero:square', tid='t2')   # verified, but different bytes now own the slot
        with self.assertRaisesRegex(ValueError, 'no longer the pinned current owner'):
            cleanup.apply(self.store, manifest=pin, authorization=self.auth, registered_roots=[str(self.root / 'outputs/run')],
                          journal=str(self.root / 'data/state/cleanup-retained-receipts/owner.jsonl'), desktop_lock=None)
        self.assertTrue(master.exists())

    def test_brief_changed_after_build_is_refused_at_apply(self):
        job, export, master, pin = self.staged('brief')
        self.queue['jobs'][0]['brief_revision'] = 'b2'
        with self.assertRaisesRegex(ValueError, 'source row or brief changed'):
            cleanup.apply(self.store, manifest=pin, authorization=self.auth, registered_roots=[str(self.root / 'outputs/run')],
                          journal=str(self.root / 'data/state/cleanup-retained-receipts/brief.jsonl'), desktop_lock=None)
        self.assertTrue(master.exists())

    def test_held_job_borrowing_a_master_excludes_it_instead_of_stranding_the_cohort(self):
        job, export, master, code, other, decl = self.job_setup()
        held_job = '2026-10-31-midday'
        decl[0]['jobs'][held_job] = {'source_row': 9, 'brief_revision': 'x', 'slots_sha256': 'missing',
                                     'review_sha256': self.review(held_job, {'uses': f'outputs/run/{job}/masters/hero.png'}),
                                     'attempts_sha256': self.attempts(held_job)}
        result = completed_job_cohort.build(self.root, decl, [], self.root / 'data/state/x',
                                            queue={job: {'source_row': 7, 'brief_revision': 'b1'}})
        self.assertIn(held_job, result['held_jobs'])
        self.assertNotIn(str(master), [m['path'] for m in result['members']])
        pin = make_pin(self.root / 'data/state/pins', 'held.json', result)
        self.assertEqual(cleanup.apply(self.store, manifest=pin, authorization=self.auth, registered_roots=[str(self.root / 'outputs/run')],
                                       journal=str(self.root / 'data/state/cleanup-retained-receipts/held.jsonl'), desktop_lock=None)['status'], 'completed')
        self.assertTrue(master.exists())
        self.assertFalse(export.exists())

    def test_queue_brief_changed_mid_run_stops_further_unlinks(self):
        job, export, master, pin = self.staged('queue')
        (self.root / 'data/queue.json').write_text(json.dumps(self.queue))

        def rebrief():
            self.queue['jobs'][0]['brief_revision'] = 'b2'
            (self.root / 'data/queue.json').write_text(json.dumps(self.queue))   # the queue file the store reads changed
        with self.assertRaisesRegex(ValueError, 'source row or brief changed'):
            self.apply_with_hook(pin, 'queue', rebrief)

    def test_work_reopened_during_apply_stops_further_unlinks(self):
        job, export, master, code, other, decl = self.job_setup()
        result = completed_job_cohort.build(self.root, decl, [], self.root / 'data/state/cleanup-retained-receipts/z',
                                            queue={job: {'source_row': 7, 'brief_revision': 'b1'}})
        pin = make_pin(self.root / 'data/state/pins', 'reopen.json', result)
        real_unlink, calls = Path.unlink, []

        def unlink(path, *args, **kwargs):
            real_unlink(path, *args, **kwargs)
            calls.append(path)
            if len(calls) == 1:
                self.review(job, {'assets': [{'path': 'new-master.png'}]})   # root reopens the job mid-run
        with patch.object(Path, 'unlink', unlink), self.assertRaisesRegex(ValueError, 'review changed'):
            cleanup.apply(self.store, manifest=pin, authorization=self.auth, registered_roots=[str(self.root / 'outputs/run')],
                          journal=str(self.root / 'data/state/cleanup-retained-receipts/re.jsonl'), desktop_lock=None)
        self.assertEqual(len(calls), 1)

    def test_resuming_a_cohort_after_its_code_copy_was_removed(self):
        job, export, master, code, other, decl = self.job_setup()
        result = completed_job_cohort.build(self.root, decl, [], self.root / 'data/state/cleanup-retained-receipts/r',
                                            queue={job: {'source_row': 7, 'brief_revision': 'b1'}})
        pin = make_pin(self.root / 'data/state/pins', 'resume.json', result)
        kwargs = dict(manifest=pin, authorization=self.auth, registered_roots=[str(self.root / 'outputs/run')],
                      journal=str(self.root / 'data/state/cleanup-retained-receipts/resume.jsonl'), desktop_lock=None)
        self.assertEqual(cleanup.apply(self.store, **kwargs)['status'], 'completed')
        self.assertFalse(self.copy.exists())
        self.assertEqual(cleanup.apply(self.store, **kwargs)['files_removed_this_call'], 0)

    def test_code_copy_edited_after_cohort_build_is_refused(self):
        job, export, master, code, other, pin = self.job_setup()
        result = completed_job_cohort.build(self.root, pin, [], self.root / 'data/state/cleanup-retained-receipts/j3',
                                            queue={job: {'source_row': 7, 'brief_revision': 'b1'}})
        member = next(m for m in result['members'] if m['path'] == str(self.copy))
        self.copy.write_bytes(b'print(3)')
        st = self.copy.lstat()
        member.update(size=st.st_size, mtime_ns=st.st_mtime_ns, ctime_ns=st.st_ctime_ns, inode=st.st_ino)
        result['members'] = [member]
        result['count'] = 1
        pin2 = make_pin(self.root / 'data/state/pins', 'jm3.json', result)
        with self.assertRaisesRegex(ValueError, 'not preserved in reachable git history'):
            cleanup.apply(self.store, manifest=pin2, authorization=self.auth, registered_roots=[str(self.root / 'outputs/run')],
                          journal=str(self.root / 'data/state/cleanup-retained-receipts/c.jsonl'), desktop_lock=None)
        self.assertTrue(self.copy.exists())

    def test_undeclared_partial_or_changed_row_is_held(self):
        job, export, master, code, other, decl = self.job_setup()
        queue = {job: {'source_row': 7, 'brief_revision': 'b1'}}
        partial = [{**decl[0], 'jobs': {job: {**decl[0]['jobs'][job], 'slots_sha256': completed_job_cohort.slots_sha256(
            [{'slot': 'hero:square', 'sha256': 'x'}, {'slot': 'studio:square', 'sha256': 'y'}])}}}]
        for declarations, q, reason in (([], queue, None), (partial, queue, 'slot set differs'),
                                        (decl, {job: {'source_row': 8, 'brief_revision': 'b1'}}, 'source row or brief changed')):
            result = completed_job_cohort.build(self.root, declarations, [], self.root / 'data/state/x', queue=q)
            self.assertEqual(result['members'], [])
            if reason:
                self.assertIn(reason, result['held_jobs'][job])

    def test_reopened_work_after_the_declaration_is_held(self):
        job, export, master, code, other, decl = self.job_setup()
        q = {job: {'source_row': 7, 'brief_revision': 'b1'}}
        out = self.root / 'data/state/x'
        self.review(job, {'assets': [{'path': 'new-master.png'}]})                     # review changed
        self.assertIn('review changed', completed_job_cohort.build(self.root, decl, [], out, queue=q)['held_jobs'][job])
        decl = self.declare(job, self.root / 'data/state/first-try-manifests/m.json',
                            [{'job': job, 'slot': 'hero:square', 'sha256': file_sha256(export)}])
        new = self.file(f'outputs/run/{job}/exports/new.png')
        self.transfer(new, job=job, slot='studio:square', status='handed_to_drive')     # new pending deliverable
        self.assertIn('not cloud verified', completed_job_cohort.build(self.root, decl, [], out, queue=q)['held_jobs'][job])
        with sqlite3.connect(self.db) as c:
            c.execute("DELETE FROM desktop_slots WHERE slot='studio:square'")
        ledger = self.root / 'data/state/first-try-generation-attempts.json'
        ledger.write_text(json.dumps({'attempts': [{'job': job, 'request_id': 'r1', 'status': 'completed'}]}))
        # A new completed generation, not yet exported or adopted: the declared ledger no longer matches.
        self.assertIn('attempt ledger changed', completed_job_cohort.build(self.root, decl, [], out, queue=q)['held_jobs'][job])
        ledger.write_text(json.dumps({'attempts': [{'job': job, 'request_id': 'r1', 'status': 'reserved'}]}))
        decl[0]['jobs'][job]['attempts_sha256'] = self.attempts(job)
        self.assertIn('not terminal', completed_job_cohort.build(self.root, decl, [], out, queue=q)['held_jobs'][job])
        ledger.write_text(json.dumps({'attempts': [{'job': job, 'request_id': 'r1', 'status': 'failed', 'reconciliation': {'x': 1}}]}))
        decl[0]['jobs'][job]['attempts_sha256'] = self.attempts(job)
        self.assertEqual(completed_job_cohort.build(self.root, decl, [], out, queue=q)['held_jobs'], {})

    def test_studio_allocation_tombstone_follows_the_exact_used_contract(self):
        job = '2026-10-30-midday'
        export = self.file(f'outputs/run/{job}/exports/studio-square.png')
        lost = self.file(f'outputs/run/{job}/exports/hero-square.png')
        self.transfer(export, slot='studio:square')
        self.transfer(lost, slot='hero:square')
        contract = self.file(f'outputs/run/{job}/contracts/studio.json', json.dumps({
            'role': 'studio', 'studio_set_revision': 'studio-set-variety-r2', 'studio_set_kind': 'ingredients',
            'studio_ingredient_roles': ['studio'], 'studio_ingredients': {'notes': [{'id': 'n1', 'name': 'Rose'}]}}).encode())
        self.file(f'outputs/run/{job}/contracts/decoy.json', json.dumps({'studio_set_kind': 'creative'}).encode())
        request = self.file(f'outputs/run/{job}/requests/r1.json', json.dumps(
            {'contract': {'path': str(contract.relative_to(self.root)), 'sha256': file_sha256(contract)}}).encode())
        binding = self.file(f'outputs/run/{job}/requests/binding.json', json.dumps(
            {'request_id': 'r1', 'request': {'path': str(request.relative_to(self.root)), 'sha256': file_sha256(request)}}).encode())
        exports = [{'job': job, 'slot': 'studio:square', 'role': 'studio', 'sha256': file_sha256(export),
                    'generation_binding': {'path': str(binding.relative_to(self.root)), 'sha256': file_sha256(binding)}},
                   {'job': job, 'slot': 'hero:square', 'role': 'hero', 'sha256': file_sha256(lost),
                    'contract': {'path': f'outputs/run/{job}/contracts/missing.json', 'sha256': '0' * 64}}]
        manifest = self.file('data/state/first-try-manifests/m.json', json.dumps({'exports': exports}).encode())
        result = completed_job_cohort.build(self.root, self.declare(job, manifest, exports), [], self.root / 'data/state/x',
                                            queue={job: {'source_row': 7, 'brief_revision': 'b1'}})
        proof = json.loads(Path(result['completed_jobs'][job]['proof']['path']).read_text())
        studio = next(x for x in proof['studio_allocation'] if x['role'] == 'studio')
        self.assertEqual((studio['status'], studio['studio_set_kind'], studio['studio_ingredient_note_ids'], studio['request_id']),
                         ('known', 'ingredients', ['n1'], 'r1'))
        self.assertEqual(studio['contract']['sha256'], file_sha256(contract))
        self.assertEqual(next(x for x in proof['studio_allocation'] if x['role'] == 'hero')['status'], 'unknown')
        self.assertEqual(len(proof['studio_allocation']), 2)   # the decoy contract no photograph used is not recorded

    def test_active_directory_inside_a_job_tree_is_kept(self):
        job, export, master, code, other, decl = self.job_setup()
        experiment = self.file(f'outputs/run/{job}/experiment/keep.png')
        result = completed_job_cohort.build(self.root, decl, [f'outputs/run/{job}/experiment'], self.root / 'data/state/x',
                                            queue={job: {'source_row': 7, 'brief_revision': 'b1'}})
        self.assertNotIn(str(experiment), [m['path'] for m in result['members']])
        self.assertIn(str(master), [m['path'] for m in result['members']])
        result = completed_job_cohort.build(self.root, decl, [f'outputs/run/{job}'], self.root / 'data/state/y',
                                            queue={job: {'source_row': 7, 'brief_revision': 'b1'}})
        self.assertEqual(result['members'], [])

    def test_job_with_undelivered_member_is_held(self):
        job, export, master, code, other, pin = self.job_setup()
        with sqlite3.connect(self.db) as c:
            c.execute("UPDATE desktop_transfers SET status='handed_to_drive'")
        result = completed_job_cohort.build(self.root, pin, [], self.root / 'data/state/cleanup-retained-receipts/j2',
                                            queue={job: {'source_row': 7, 'brief_revision': 'b1'}})
        self.assertIn(job, result['held_jobs'])
        self.assertEqual(result['members'], [])



class CloseSequence(Base):
    """completion_cleanup.close: retire only a fully delivered enrollment, then remove the job together and leave the
    read-side record archived_view understands, so the job never reads as missing work."""
    def setUp(self):
        super().setUp()
        self.job = '2026-10-30-midday'
        self.active = '2026-10-31-midday'
        self.export = self.file(f'outputs/run/{self.job}/exports/hero-square.png')
        self.export_sha = file_sha256(self.export)
        self.master = self.file(f'outputs/run/{self.job}/masters/hero.png')
        self.active_master = self.file(f'outputs/run/{self.active}/masters/hero.png')
        active_export = self.file(f'outputs/run/{self.active}/exports/hero-square.png')
        exports = []
        self.contract = self.file(f'outputs/run/{self.job}/contracts/hero.json', json.dumps(
            {'role': 'hero', 'studio_set_kind': 'creative', 'studio_ingredient_roles': ['studio']}).encode())
        for job, path in ((self.job, self.export), (self.active, active_export)):
            tid, body = self.transfer(path, job=job)
            body['source'] = str(path)
            with sqlite3.connect(self.db) as c:
                c.execute('UPDATE desktop_transfers SET body=? WHERE id=?', (json.dumps(body), tid))
            exports.append({'job': job, 'slot': 'hero:square', 'role': 'hero', 'sha256': file_sha256(path),
                            **({'contract': {'path': str(self.contract.relative_to(self.root)), 'sha256': file_sha256(self.contract)}}
                               if job == self.job else {})})
        manifest = self.file('data/state/first-try-manifests/m.json', json.dumps({'exports': exports}).encode())
        (self.root / 'data/state/first-try-delivery-pending.json').write_text(json.dumps({
            'revision': 'first-try-delivery-enrollment-r1',
            'manifest': {'path': 'data/state/first-try-manifests/m.json', 'sha256': file_sha256(manifest)}}))
        self.code_copy = self.file(f'outputs/run/{self.job}/snapshot/x.py', b'print(1)')   # committed bytes
        jobs = {job: {'source_row': row, 'brief_revision': brief, 'attempts_sha256': self.attempts(job),
                      'review_sha256': self.review(job, {'assets': [{'id': 'hero-square', 'role': 'hero', 'stage': 'final',
                                                                     'path': str(path.relative_to(self.root))}]}),
                      'slots_sha256': completed_job_cohort.slots_sha256([e for e in exports if e['job'] == job])}
                for job, row, brief, path in ((self.job, 7, 'b1', self.export), (self.active, 8, 'b2', active_export))}
        self.declaration = [{'manifest': {'path': 'data/state/first-try-manifests/m.json', 'sha256': file_sha256(manifest)},
                             'basis': 'root declared these jobs complete', 'jobs': jobs}]
        self.configure({self.active: 'revision in progress'})
        queue = {'jobs': [{'id': self.job, 'source_row': 7, 'brief_revision': 'b1'},
                          {'id': self.active, 'source_row': 8, 'brief_revision': 'b2'}]}
        self.store.inputs = lambda: (queue, {'delivery_policy': {}})
        self.store.evidence = lambda job: json.loads((self.root / f'data/state/reviews/{job}.json').read_text())
        self.store.decision = lambda c, job: {'version': 0}
        for p in (patch('dashboard.Store', side_effect=lambda **kw: self.store),):
            p.start()
            self.addCleanup(p.stop)

    def configure(self, active_jobs):
        (self.root / 'data/state/completion-cleanup.json').write_text(json.dumps({
            'revision': 'completion-cleanup-r1', 'authorization': self.auth, 'complete_manifests': self.declaration,
            'active_jobs': active_jobs, 'active_directories': []}))

    def test_partial_manifest_holds_everything(self):
        with sqlite3.connect(self.db) as c:
            c.execute("UPDATE desktop_transfers SET status='handed_to_drive' WHERE job=?", (self.active,))
        result = completion_cleanup.close(self.store, None, apply=True)
        self.assertEqual(result['status'], 'held')
        self.assertTrue((self.root / 'data/state/first-try-delivery-pending.json').exists())
        self.assertTrue(self.export.exists() and self.master.exists())

    def test_close_retires_cleans_completed_job_keeps_active_and_records_read_side(self):
        result = completion_cleanup.close(self.store, None, apply=True)
        self.assertEqual(result['status'], 'cleaned', result)
        self.assertFalse((self.root / 'data/state/first-try-delivery-pending.json').exists())
        self.assertFalse(self.export.exists() or self.master.exists() or self.code_copy.exists())
        self.assertTrue(self.active_master.exists())
        self.assertEqual(result['archive_records'], {'recorded': [self.job], 'held': {}})
        view = output_archive.archived_view(self.store, {'id': self.job, 'source_row': 7, 'brief_revision': 'b1'})
        self.assertEqual(view['output_archive']['status'], 'removed')
        self.assertFalse(view['output_archive']['restore_required'])
        self.assertTrue(view['technical_availability_complete'] and view['photo_set_complete'])
        self.assertFalse(view['quality_pass_claimed'])
        # What the dashboard frontend dereferences on every job (web/app.js).
        self.assertEqual(view['evidence']['assets'][0]['id'], 'hero-square')
        self.assertEqual(view['decision']['version'], 0)
        self.assertEqual(view['selection_progress']['percent'], 100)
        self.assertIn('reference', view)
        self.assertIn('screenshot', view)
        asset = view['assets'][0]   # what web/app.js draftTile reads on each asset
        self.assertEqual((asset['asset_id'], asset['comments'], asset['review']), ('hero-square', [], None))
        self.assertEqual(asset['file']['url'], '/media?path=' + str(self.export.relative_to(self.root)))
        record = output_archive.record(self.store, self.job)
        rel = str(self.export.relative_to(self.root))
        self.assertEqual(record['members'][rel]['sha256'], self.export_sha)
        self.assertTrue(record['members'][rel]['remote_id'])
        self.assertEqual(view['delivery_assets'][0]['file']['url'], '/media?path=' + rel)
        self.assertEqual(output_archive.member_record(self.store, rel)['job'], self.job)
        self.assertIsNone(output_archive.record(self.store, self.active))
        record = output_archive.record(self.store, self.job)
        first_proof = json.loads(Path(record['technical_completion']['completion_plan']['path']).read_text())
        self.assertEqual(first_proof['studio_allocation'][0]['studio_set_kind'], 'creative')
        leftover = self.file(f'outputs/run/{self.job}/late-trace.json', b'{"trace": 1}')
        leftover_bytes = leftover.lstat().st_blocks * 512
        late_copy = self.file('outputs/run/review/late-copy.png', b'')
        late_copy.write_bytes((self.root / 'data/state/first-try-manifests/m.json').read_bytes()[:0] + b'late')
        self.transfer(late_copy, slot='late', current=False)   # an exact cloud copy found after the first close
        again = completion_cleanup.close(self.store, None, apply=True)   # idempotent second close
        self.assertEqual(again['status'], 'cleaned', again)
        self.assertFalse(late_copy.exists())
        self.assertFalse((output_archive.journal(self.store, self.job).parent / 'history').exists())
        self.assertFalse(leftover.exists())
        again_record = output_archive.record(self.store, self.job)
        self.assertEqual(again_record['technical_completion'], record['technical_completion'])   # known allocation kept
        self.assertEqual(again_record['local_bytes_removed'], record['local_bytes_removed'] + leftover_bytes)
        self.assertTrue(again_record['roots'])
        proofs = [json.loads(p.read_text()) for p in (self.root / 'data/state/cleanup-retained-receipts/completion-cleanup/proofs').glob(f'proof-{self.job}-*.json')]
        # The contract is gone, yet the second close reproduces the identical proof (allocation carried forward).
        self.assertEqual(len(proofs), 1)
        self.assertEqual(proofs[0]['studio_allocation'][0]['status'], 'known')
        self.assertTrue(self.active_master.exists())

    def test_interrupted_close_recovers_allocation_and_byte_accounting(self):
        tree = self.root / f'outputs/run/{self.job}'
        expected = sum(p.lstat().st_blocks * 512 for p in tree.rglob('*') if p.is_file())
        real_unlink, calls = Path.unlink, []

        def unlink(path, *args, **kwargs):
            if path.is_relative_to(tree):
                calls.append(path)
                if path == self.contract or len(calls) == 3:
                    real_unlink(path, *args, **kwargs)
                    raise OSError('interrupted mid-cohort')
            return real_unlink(path, *args, **kwargs)
        with patch.object(Path, 'unlink', unlink), self.assertRaises(OSError):
            completion_cleanup.close(self.store, None, apply=True)
        self.assertIsNone(output_archive.record(self.store, self.job))   # no record yet: the cohort never finished
        result = completion_cleanup.close(self.store, None, apply=True)
        self.assertEqual(result['status'], 'cleaned', result)
        record = output_archive.record(self.store, self.job)
        proof = json.loads(Path(record['technical_completion']['completion_plan']['path']).read_text())
        self.assertEqual(proof['studio_allocation'][0]['status'], 'known')
        self.assertEqual(record['local_bytes_removed'], expected)
        self.assertFalse(any(p.is_file() for p in tree.rglob('*')))

    def test_event_arriving_after_apply_holds_the_completion_record(self):
        real_apply = completion_cleanup.cleanup.apply

        def apply_then_event(*a, **k):
            result = real_apply(*a, **k)
            with sqlite3.connect(self.db) as c:
                c.execute("INSERT INTO events(job,action,payload,created) VALUES(?,?,?,?)", (self.job, 'comment_draft', '{}', 'now'))
            return result
        with patch.object(completion_cleanup.cleanup, 'apply', apply_then_event):
            result = completion_cleanup.close(self.store, None, apply=True)
        self.assertIn('Unhandled job event', result['archive_records']['held'][self.job])
        self.assertIsNone(output_archive.record(self.store, self.job))

    def test_copy_named_only_by_a_job_cleaned_in_the_same_close_is_removed(self):
        copy = self.file('outputs/run/review/hero-copy.png', self.export.read_bytes())   # exact copy of a delivered export
        review = json.loads((self.root / f'data/state/reviews/{self.job}.json').read_text())
        review['celebrity_preview'] = str(copy.relative_to(self.root))   # named only by the job being cleaned
        self.declaration[0]['jobs'][self.job]['review_sha256'] = self.review(self.job, review)
        self.configure({self.active: 'revision in progress'})
        result = completion_cleanup.close(self.store, None, apply=True)
        self.assertEqual(result['status'], 'cleaned', result)
        self.assertFalse(copy.exists())

    def test_staged_manifest_names_cover_the_whole_payload(self):
        work = self.root / 'data/state/cleanup-retained-receipts/completion-cleanup'
        a = {'members': [], 'excluded_directories': []}
        b = {'members': [], 'excluded_directories': ['outputs/new-active']}
        self.assertNotEqual(completion_cleanup._payload(a), completion_cleanup._payload(b))
        target = work / 'x-manifest.json'
        completion_cleanup._write_pinned(target, a)
        target.write_bytes(b'{"trunc')                     # interrupted or corrupt write at the content-addressed name
        pin = completion_cleanup._write_pinned(target, a)   # rewritten atomically with the only valid bytes for it
        self.assertEqual(target.read_bytes(), completion_cleanup._payload(a))
        self.assertEqual(pin['sha256'], file_sha256(target))

    def test_removed_bytes_counts_only_confirmed_or_absent_paths(self):
        journals = self.root / 'data/state/cleanup-retained-receipts'
        gone = str(self.root / f'outputs/run/{self.job}/gone.png')
        failed = self.file(f'outputs/run/{self.job}/failed.png')
        recreated = self.file(f'outputs/run/{self.job}/recreated.png')
        rows = [{'phase': 'unlink_intent', 'path': gone, 'allocated_bytes': 10},
                {'phase': 'unlink_intent', 'path': str(failed), 'allocated_bytes': 100},
                {'phase': 'unlink_intent', 'path': str(recreated), 'allocated_bytes': 1000},
                {'phase': 'deleted', 'path': str(recreated)}]
        (journals / 'completion-cleanup-jobs-test.jsonl').write_text(''.join(json.dumps(r) + '\n' for r in rows))
        self.assertEqual(completion_cleanup.removed_bytes(journals, self.job), 1010)
        # A new file later recreated at the removed path and removed by a later close counts again, once.
        again = [{'phase': 'unlink_intent', 'path': str(recreated), 'allocated_bytes': 7, 'identity': [9, 9]},
                 {'phase': 'deleted', 'path': str(recreated)}]
        (journals / 'completion-cleanup-jobs-later.jsonl').write_text(''.join(json.dumps(r) + '\n' for r in again))
        self.assertEqual(completion_cleanup.removed_bytes(journals, self.job), 1017)
        # A stale failed intent in a journal that sorts last must not count again once a later close removed the file.
        retried = self.file(f'outputs/run/{self.job}/retried.png')
        (journals / 'completion-cleanup-jobs-a.jsonl').write_text(json.dumps(
            {'phase': 'unlink_intent', 'path': str(retried), 'allocated_bytes': 100, 'identity': [2]}) + '\n'
            + json.dumps({'phase': 'deleted', 'path': str(retried)}) + '\n')
        (journals / 'completion-cleanup-jobs-z.jsonl').write_text(json.dumps(
            {'phase': 'unlink_intent', 'path': str(retried), 'allocated_bytes': 100, 'identity': [1]}) + '\n')
        retried.unlink()
        self.assertEqual(completion_cleanup.removed_bytes(journals, self.job), 1117)

    def test_config_only_protection_change_before_apply_is_refused(self):
        real_apply = completion_cleanup.cleanup.apply

        def protect_then_apply(store, **k):
            self.configure({self.active: 'x', self.job: 'protected after staging'})   # root adds the job, nothing else changes
            return real_apply(store, **k)
        with patch.object(completion_cleanup.cleanup, 'apply', protect_then_apply), \
                self.assertRaisesRegex(ValueError, 'config changed since this cohort was staged'):
            completion_cleanup.close(self.store, None, apply=True)
        self.assertTrue(self.master.exists() and self.export.exists())

    def test_config_changed_during_cohort_construction_is_refused(self):
        real_build = completed_job_cohort.build

        def build_then_protect(*a, **k):
            result = real_build(*a, **k)
            self.configure({self.active: 'x', self.job: 'protected while cohorts were being built'})
            return result
        with patch.object(completed_job_cohort, 'build', build_then_protect), \
                self.assertRaisesRegex(ValueError, 'config changed since this cohort was staged'):
            completion_cleanup.close(self.store, None, apply=True)
        self.assertTrue(self.master.exists() and self.export.exists())

    def test_zero_member_close_does_not_record_a_job_protected_during_construction(self):
        completion_cleanup.close(self.store, None, apply=True)            # first close removes everything
        record = output_archive.journal(self.store, self.job)
        record.unlink()                                                  # forget the record: only a zero-member cohort remains
        real_build = completed_job_cohort.build

        def build_then_protect(*a, **k):
            result = real_build(*a, **k)
            self.configure({self.active: 'x', self.job: 'reopened'})
            return result
        with patch.object(completed_job_cohort, 'build', build_then_protect), \
                self.assertRaisesRegex(ValueError, 'config changed since this cohort was staged'):
            completion_cleanup.close(self.store, None, apply=True)
        self.assertFalse(record.exists())

    def test_config_change_after_the_first_record_holds_the_next(self):
        self.configure({})   # both declared jobs are cleaned in one close
        real_save, saved = output_archive.save, []

        def save_then_protect(store, record):
            real_save(store, record)
            saved.append(record['job'])
            if len(saved) == 1:
                self.configure({self.active: 'reopened after the first record'})
        with patch.object(output_archive, 'save', save_then_protect), \
                self.assertRaisesRegex(ValueError, 'config changed since this cohort was staged'):
            completion_cleanup.close(self.store, None, apply=True)
        self.assertEqual(saved, [self.job])
        self.assertIsNone(output_archive.record(self.store, self.active))

    def test_config_change_mid_run_stops_further_unlinks(self):
        tree = self.root / f'outputs/run/{self.job}'
        real_unlink, calls = Path.unlink, []

        def unlink(path, *args, **kwargs):
            real_unlink(path, *args, **kwargs)
            if Path(path).is_relative_to(tree):
                calls.append(path)
                if len(calls) == 1:
                    self.configure({self.active: 'x', self.job: 'protected mid-run'})
        with patch.object(Path, 'unlink', unlink), self.assertRaisesRegex(ValueError, 'config changed'):
            completion_cleanup.close(self.store, None, apply=True)
        self.assertEqual(len(calls), 1)

    def test_truncated_proof_from_an_interrupted_close_is_recovered(self):
        completion_cleanup.close(self.store, None, apply=False)   # dry run writes nothing durable
        proofs = self.root / 'data/state/cleanup-retained-receipts/completion-cleanup/proofs'
        real_apply = completion_cleanup.cleanup.apply
        with patch.object(completion_cleanup.cleanup, 'apply', side_effect=OSError('disk full')), self.assertRaises(OSError):
            completion_cleanup.close(self.store, None, apply=True)
        for proof in proofs.glob('proof-*.json'):
            proof.write_bytes(b'{"tr')                       # the interruption left it truncated
        result = completion_cleanup.close(self.store, None, apply=True)
        self.assertEqual(result['status'], 'cleaned', result)
        self.assertFalse(self.master.exists())

    def test_undeclared_job_is_never_cleaned(self):
        self.declaration[0]['jobs'].pop(self.job)
        self.configure({self.active: 'revision in progress'})
        result = completion_cleanup.close(self.store, None, apply=True)
        self.assertEqual(result['status'], 'cleaned', result)
        self.assertTrue(self.master.exists())
        self.assertIsNone(output_archive.record(self.store, self.job))

    def test_active_list_changes_take_effect_at_the_next_close(self):
        self.configure({self.active: 'x', self.job: 'reopened before apply'})
        completion_cleanup.close(self.store, None, apply=True)
        self.assertTrue(self.master.exists())          # newly active: kept
        self.configure({})
        completion_cleanup.close(self.store, None, apply=True)
        self.assertFalse(self.master.exists() or self.active_master.exists())   # released: cleaned at the next close


if __name__ == '__main__':
    unittest.main()

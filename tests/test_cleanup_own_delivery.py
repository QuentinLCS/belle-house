"""Exact cloud-copy cleanup r2 (20 October 2026): a job's own delivered bytes are its output, not an input.

Quentin: once a deliverable is uploaded to Google Drive and verified, nothing should be kept locally for it; keep
what undelivered work, retained replacements and hash-pinned provenance still need. Real temp files and sqlite; the
desktop lock, lsof, the launchd plist location and the Drive file-ID xattr are patched.
Run from the repo root: .venv/bin/python -m unittest tests.test_cleanup_own_delivery
"""
import json
import os
import sqlite3
import sys
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import celebrity_library  # noqa: E402
import cleanup_restore  # noqa: E402
import cloud_copy_cohort  # noqa: E402
import completed_artifact_cleanup as cleanup  # noqa: E402
from test_cleanup_lifecycle_20261019 import Base  # noqa: E402
from test_completed_cleanup_safety import file_sha256, make_pin  # noqa: E402

JOB = '2026-10-30-midday'
OTHER = '2026-11-03-morning'
R2 = cleanup.OWN_DELIVERY_COHORT
R1 = 'belle-completed-exact-cloud-duplicate-deletion-cohort-r1'


class OwnDelivery(Base):
    def export(self, name='hero-square.png', job=JOB, slot=None):
        import io
        from PIL import Image
        self.counter += 1
        buf = io.BytesIO()
        Image.new('RGB', (1440, 1440), (self.counter % 256, 40, 90)).save(buf, 'PNG')   # distinct real square bytes
        p = self.file(f'outputs/run/{job}/exports/{name}', buf.getvalue())
        tid, body = self.transfer(p, job=job, slot=slot or 'hero:' + name)
        return p, tid

    def build(self, active_plans=()):
        return cloud_copy_cohort.build(self.root, ['outputs/run'], [], active_plans=active_plans)

    def stage(self, result, name='c'):
        return make_pin(self.root / 'data/state/pins', name + '.json', result)

    def clean(self, pin, name='c', hook=None):
        real, calls = Path.unlink, []

        def unlink(path, *args, **kwargs):
            real(path, *args, **kwargs)
            calls.append(path)
            if hook and len(calls) == 1:
                hook()
        with patch.object(Path, 'unlink', unlink):
            return cleanup.apply(self.store, manifest=pin, authorization=self.auth, registered_roots=[str(self.root / 'outputs/run')],
                                 journal=str(self.root / f'data/state/cleanup-retained-receipts/{name}.jsonl'), desktop_lock=None)

    def obligation(self, sha, status='pending'):
        with sqlite3.connect(self.db) as c:
            celebrity_library.init_obligations(c)
            c.execute('INSERT INTO celebrity_library_obligations VALUES(?,?,?,?,NULL,?,?,NULL)',
                      (JOB, 'celebrity:story', sha, status, 'now', 'now'))


class Build(OwnDelivery):
    def test_own_review_no_longer_keeps_its_delivered_export(self):
        export, tid = self.export()
        self.review(JOB, {'assets': [{'path': str(export.relative_to(self.root))}]})
        result = self.build()
        self.assertEqual(result['revision'], R2)
        self.assertEqual([m['path'] for m in result['members']], [str(export)])
        self.assertEqual(result['members'][0]['receipt_basis'][0]['job'], JOB)
        out = self.clean(self.stage(result))
        self.assertEqual(out['files_removed_this_call'], 1)
        self.assertFalse(export.exists())
        intent = [json.loads(x) for x in (self.root / 'data/state/cleanup-retained-receipts/c.jsonl').read_text().splitlines()
                  if json.loads(x).get('phase') == 'unlink_intent']
        self.assertEqual(intent[0]['receipts'][0]['transfer_id'], tid)
        self.assertEqual(intent[0]['receipts'][0]['remote_id'], 'r-' + tid[:6])

    def test_another_jobs_review_keeps_the_copy(self):
        export, _ = self.export()
        self.review(OTHER, {'inputs': [str(export)]})
        result = self.build()
        self.assertEqual(result['members'], [])
        self.assertEqual(result['skipped']['active_consumer'], 1)

    def test_other_job_naming_a_hardlink_alias_keeps_the_copy(self):
        export, _ = self.export()
        alias = self.root / 'outputs/elsewhere/alias.png'
        alias.parent.mkdir(parents=True)
        os.link(export, alias)
        self.review(OTHER, {'inputs': [str(alias)]})
        self.assertEqual(self.build()['members'], [])

    def test_bytes_delivered_by_one_job_but_named_by_another_are_kept(self):
        p = self.file(f'outputs/run/{OTHER}/inputs/borrowed.png')
        self.transfer(p, job=JOB, slot='hero:square')     # JOB delivered these bytes; OTHER's review uses the file
        self.review(OTHER, {'inputs': [str(p)]})
        self.assertEqual(self.build()['members'], [])

    def test_job_ids_that_differ_from_the_transfer_job_keep_the_copy(self):
        export, _ = self.export()
        self.review(JOB + '--child', {'assets': [str(export)]})
        self.assertEqual(self.build()['members'], [])

    def test_a_plan_of_the_delivering_job_keeps_its_export(self):
        export, _ = self.export()
        source = self.root / 'outputs/run/repair-inputs/hero-square.png'   # e.g. a cloud-derived replacement's source
        source.parent.mkdir(parents=True)
        source.write_bytes(export.read_bytes())
        self.file('data/plans/derived.json', json.dumps({'job': JOB, 'source': str(source)}).encode())
        result = self.build()
        self.assertEqual([m['path'] for m in result['members']], [str(export)])   # only the review-named copy goes
        self.assertEqual(result['skipped']['active_consumer'], 1)

    def test_root_listed_active_plan_keeps_its_owners_export(self):
        export, _ = self.export()
        self.file('outputs/pending/p.json', json.dumps({'uses': str(export)}).encode())
        self.assertEqual(self.build(active_plans=['outputs/pending/p.json'])['members'], [])

    def test_listed_active_plan_outside_plans_and_assets_is_read(self):
        export, _ = self.export()
        self.file('outputs/active-work/plan.json', json.dumps({'uses': str(export)}).encode())
        self.assertEqual(self.build(active_plans=['outputs/active-work/plan.json'])['members'], [])

    def test_unreadable_listed_active_plan_holds(self):
        self.export()
        self.file('outputs/active-work/plan.json', b'{not json')
        with self.assertRaisesRegex(ValueError, 'Listed active plan is unreadable'):
            self.build(active_plans=['outputs/active-work/plan.json'])
        with self.assertRaisesRegex(ValueError, 'Listed active plan is unreadable'):
            self.build(active_plans=['outputs/active-work/missing.json'])

    def test_owed_celebrity_library_mirror_keeps_the_card(self):
        export, _ = self.export('celebrity-story.png')
        self.obligation(file_sha256(export))
        result = self.build()
        self.assertEqual(result['members'], [])
        self.assertEqual(result['skipped']['library_mirror_owed'], 1)
        with sqlite3.connect(self.db) as c:
            c.execute("UPDATE celebrity_library_obligations SET status='consumed'")
        self.assertEqual(len(self.build()['members']), 1)


class Apply(OwnDelivery):
    def test_other_job_starting_to_use_the_next_copy_mid_run_stops_before_it(self):
        a, _ = self.export('a.png')
        b, _ = self.export('b.png')
        self.review(JOB, {'assets': [{'path': str(a)}, {'path': str(b)}]})
        pin = self.stage(self.build())
        first = json.loads(Path(pin['path']).read_text())['members'][0]['path']
        second = str(b) if first == str(a) else str(a)
        with self.assertRaisesRegex(ValueError, 'still used by an active job or plan.*' + OTHER):
            self.clean(pin, hook=lambda: self.review(OTHER, {'inputs': [second]}))
        self.assertTrue(Path(second).exists())

    def test_mirror_obligation_opened_mid_run_stops_before_that_card(self):
        a, _ = self.export('a.png')
        b, _ = self.export('b.png')
        pin = self.stage(self.build())
        first = json.loads(Path(pin['path']).read_text())['members'][0]['path']
        second = str(b) if first == str(a) else str(a)
        with self.assertRaisesRegex(ValueError, 'library mirror still owed'):
            self.clean(pin, hook=lambda: self.obligation(file_sha256(Path(second))))
        self.assertTrue(Path(second).exists())

    def test_listed_plan_outside_scanned_areas_starting_to_use_a_copy_mid_run_stops_it(self):
        a, _ = self.export('a.png')
        b, _ = self.export('b.png')
        plan = self.file('outputs/active-work/plan.json', b'{}')
        result = self.build(active_plans=['outputs/active-work/plan.json'])
        pin = self.stage(result)
        first = json.loads(Path(pin['path']).read_text())['members'][0]['path']
        second = str(b) if first == str(a) else str(a)
        with self.assertRaisesRegex(ValueError, 'still used by an active job or plan.*None'):
            self.clean(pin, hook=lambda: plan.write_text(json.dumps({'uses': second, 'pad': 'x' * 40})))
        self.assertTrue(Path(second).exists())

    def test_staged_manifest_with_an_unsafe_listed_plan_is_refused_before_any_journal(self):
        export, _ = self.export()
        result = self.build()
        for bad in ('/etc/plan.json', 'outputs/../outputs/plan.json'):
            pin = self.stage({**result, 'active_plans': [bad]}, 'bad')
            with self.assertRaisesRegex(ValueError, 'Listed active plan must be'):
                self.clean(pin, 'bad')
            self.assertFalse((self.root / 'data/state/cleanup-retained-receipts/bad.jsonl').exists())
            Path(pin['path']).unlink()
        self.assertTrue(export.exists())

    def test_r1_manifests_keep_the_strict_rule(self):
        export, tid = self.export()
        self.review(JOB, {'assets': [str(export)]})
        member = self.member(export, receipts=[tid])
        member['receipt_basis'][0]['slot'] = 'hero:hero-square.png'
        with self.assertRaisesRegex(ValueError, 'still used by an active job or plan'):
            self.apply([member], revision=R1)
        self.assertTrue(export.exists())

    def test_manifest_cannot_claim_the_borrower_as_owner(self):
        export, tid = self.export()
        self.review(OTHER, {'inputs': [str(export)]})
        member = self.member(export, receipts=[tid])
        member['receipt_basis'][0].update(job=OTHER, slot='hero:hero-square.png')   # transfer belongs to JOB
        with self.assertRaisesRegex(ValueError, 'Cloud receipt identity differs'):
            self.apply([member], revision=R2)
        self.assertTrue(export.exists())

    def test_other_job_naming_a_symlink_to_the_copy_keeps_it(self):
        export, _ = self.export()
        link = self.root / 'outputs/elsewhere/link.png'
        link.parent.mkdir(parents=True)
        os.symlink(export, link)
        self.review(OTHER, {'inputs': [str(link)]})
        self.assertEqual(self.build()['members'], [])

    def test_r2_member_used_by_another_job_is_refused_even_if_staged(self):
        export, tid = self.export()
        self.review(OTHER, {'inputs': [str(export)]})
        member = self.member(export, receipts=[tid])
        member['receipt_basis'][0]['slot'] = 'hero:hero-square.png'
        with self.assertRaisesRegex(ValueError, 'still used by an active job or plan'):
            self.apply([member], revision=R2)
        self.assertTrue(export.exists())


class Restore(OwnDelivery):
    def setUp(self):
        super().setUp()
        self.export_path, self.tid = self.export()
        self.data = self.export_path.read_bytes()
        with sqlite3.connect(self.db) as c:
            self.drive = Path(json.loads(c.execute('SELECT body FROM desktop_transfers WHERE id=?', (self.tid,)).fetchone()[0])['destination'])
        self.clean(self.stage(self.build()))
        self.assertFalse(self.export_path.exists())
        self.journal = self.root / 'data/state/cleanup-retained-receipts/c.jsonl'
        self.ids = {str(self.drive): 'r-' + self.tid[:6]}
        p = patch('desktop_delivery.drive_id', side_effect=lambda path: self.ids.get(os.path.realpath(str(path)), 'unknown'))
        p.start()
        self.addCleanup(p.stop)

    def test_dashboard_keeps_the_removed_copys_identity_and_drive_preview(self):
        import types
        import output_archive
        rel = self.export_path.relative_to(self.root).as_posix()
        info = output_archive.asset(self.store, rel)
        self.assertEqual((info['sha256'], info['bytes']), (file_sha256(self.drive), len(self.data)))
        self.assertEqual((info['width'], info['height']), (1440, 1440))
        from dashboard import Store
        self.assertTrue(Store.valid_format('detail', info))   # still a valid square export after removal
        self.store.files = types.SimpleNamespace(sha256=file_sha256)
        self.assertEqual(output_archive.media(self.store, rel), self.data)
        self.drive.write_bytes(b'replaced on drive')
        with self.assertRaisesRegex(ValueError, 'Drive copy'):
            output_archive.media(self.store, rel)
        self.assertIsNone(output_archive.asset(self.store, 'outputs/run/never-deleted.png'))

    def test_dry_run_then_apply_restores_exact_bytes(self):
        plan = cleanup_restore.plan(self.root, self.journal)
        self.assertEqual([i['status'] for i in plan], ['restorable'])
        self.assertFalse(self.export_path.exists())
        self.assertEqual(cleanup_restore.restore(plan[0])['status'], 'restored')
        self.assertEqual(self.export_path.read_bytes(), self.data)
        self.assertEqual([i['status'] for i in cleanup_restore.plan(self.root, self.journal)], ['present'])
        self.assertEqual(list(self.export_path.parent.glob('.restore-*')), [])

    def test_drive_id_or_bytes_changed_is_not_restorable(self):
        self.ids[str(self.drive)] = 'someone-else'
        self.assertEqual([i['status'] for i in cleanup_restore.plan(self.root, self.journal)], ['not_restorable'])
        self.ids[str(self.drive)] = 'r-' + self.tid[:6]
        self.drive.write_bytes(b'replaced on drive since')
        item = cleanup_restore.plan(self.root, self.journal)[0]
        self.assertEqual(item['status'], 'not_restorable')
        self.assertIn('other bytes', item['reasons'][0])

    def test_never_overwrites_a_file_that_appeared_meanwhile(self):
        item = cleanup_restore.plan(self.root, self.journal)[0]
        self.export_path.write_bytes(b'new local work')
        self.assertEqual(cleanup_restore.restore(item)['status'], 'present')
        self.assertEqual(self.export_path.read_bytes(), b'new local work')
        with patch('os.path.lexists', return_value=False):   # appears between the check and the link
            self.assertEqual(cleanup_restore.restore(item)['status'], 'present')
        self.assertEqual(self.export_path.read_bytes(), b'new local work')
        self.assertEqual(list(self.export_path.parent.glob('.restore-*')), [])

    def test_a_path_journaled_twice_by_a_resumed_run_is_restored_once(self):
        lines = self.journal.read_text().splitlines()
        intent = next(x for x in lines if json.loads(x).get('phase') == 'unlink_intent')
        self.journal.write_text('\n'.join(lines + [intent]) + '\n')
        plan = cleanup_restore.plan(self.root, self.journal)
        self.assertEqual([i['status'] for i in plan], ['restorable'])

    def test_verified_filename_migration_restores_from_the_new_name(self):
        renamed = self.drive.with_name('03-studio - Square - 1x1.png')
        self.drive.rename(renamed)
        self.ids = {str(renamed): 'r-' + self.tid[:6]}
        with sqlite3.connect(self.db) as c:
            body = json.loads(c.execute('SELECT body FROM desktop_transfers WHERE id=?', (self.tid,)).fetchone()[0])
            op = {'remote_id': body['remote_id'], 'parent_id': body['parent_id'], 'sha256': body['sha256'], 'job': body['job'],
                  'asset_slot': body['slot'], 'old_name': body['destination_name'], 'new_name': renamed.name}
            c.execute('CREATE TABLE IF NOT EXISTS desktop_name_migrations(id TEXT PRIMARY KEY,manifest_sha256 TEXT,'
                      'source_transfer_id TEXT,status TEXT,body TEXT,updated TEXT)')
            c.execute('INSERT INTO desktop_name_migrations VALUES(?,?,?,?,?,?)',
                      ('m1', 'x', self.tid, 'cloud_verified', json.dumps({'operation': op}), 'now'))
        item = cleanup_restore.plan(self.root, self.journal)[0]
        self.assertEqual((item['status'], item['source']), ('restorable', str(renamed)))
        with sqlite3.connect(self.db) as c:
            c.execute("UPDATE desktop_name_migrations SET status='handed'")
        item = cleanup_restore.plan(self.root, self.journal)[0]
        self.assertEqual(item['status'], 'not_restorable')
        self.assertIn('cloud readback', item['reasons'][0])

    def test_journal_outside_the_receipts_folder_is_refused(self):
        stray = self.root / 'outputs/j.jsonl'
        stray.write_text(self.journal.read_text())
        with self.assertRaisesRegex(ValueError, 'Journal must be in'):
            cleanup_restore.plan(self.root, stray)

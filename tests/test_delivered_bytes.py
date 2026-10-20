"""Removed delivered copies read from their exact Drive copy (delivered_bytes, 20 October 2026).

Quentin chose a Drive fallback: once a deliverable is verified on Drive its local copy goes, and verifiers that re-read
it read the Drive copy instead. Real temp files and sqlite; the Drive item-ID reader is simulated (test base).
Run from the repo root: .venv/bin/python -m unittest tests.test_delivered_bytes
"""
import json
import os
import sqlite3
import sys
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import cloud_copy_cohort  # noqa: E402
import completed_artifact_cleanup as cleanup  # noqa: E402
import delivered_bytes  # noqa: E402
import first_try_delivery  # noqa: E402
from test_cleanup_own_delivery import JOB, OTHER, OwnDelivery  # noqa: E402
from test_completed_cleanup_safety import file_sha256  # noqa: E402


class Removed(OwnDelivery):
    def remove(self, name='hero-square.png'):
        """Deliver an export, let r2 cleanup remove it, return (path, sha, Drive copy)."""
        export, tid = self.export(name)
        digest = file_sha256(export)
        with sqlite3.connect(self.db) as c:
            dest = Path(json.loads(c.execute('SELECT body FROM desktop_transfers WHERE id=?', (tid,)).fetchone()[0])['destination'])
        self.clean(self.stage(self.build(), name), name)
        self.assertFalse(export.exists())
        return export, digest, dest, tid


class Reader(Removed):
    def test_reads_exact_drive_bytes_and_keeps_the_recorded_path(self):
        export, digest, dest, _ = self.remove()
        self.assertEqual(delivered_bytes.physical(self.root, export, digest), dest)
        self.assertEqual(delivered_bytes.read_bytes(self.root, export, digest), dest.read_bytes())
        self.assertEqual(delivered_bytes.sha256(self.root, export), digest)
        logical, content = first_try_delivery.delivered_pin(self.root, {'path': str(export.relative_to(self.root)), 'sha256': digest})
        self.assertEqual((logical, content), (export.resolve(), dest))

    def test_refuses_another_id_other_bytes_size_symlink_or_outside_root(self):
        export, digest, dest, _ = self.remove()
        good = dest.read_bytes()
        self.drive_ids[os.path.realpath(str(dest))], saved = 'someone-else', self.drive_ids[os.path.realpath(str(dest))]
        with self.assertRaisesRegex(delivered_bytes.Unavailable, 'another Drive ID'):
            delivered_bytes.resolve(self.root, export, digest)
        self.drive_ids[os.path.realpath(str(dest))] = saved
        dest.write_bytes(good[:-1] + bytes([good[-1] ^ 1]))   # replaced in place: same ID and size, other bytes
        with self.assertRaisesRegex(delivered_bytes.Unavailable, 'other bytes'):
            delivered_bytes.resolve(self.root, export, digest)
        dest.write_bytes(good + b'x')
        with self.assertRaisesRegex(delivered_bytes.Unavailable, 'another size'):
            delivered_bytes.resolve(self.root, export, digest)
        dest.write_bytes(good)
        with self.assertRaisesRegex(delivered_bytes.Unavailable, 'other bytes than expected'):
            delivered_bytes.resolve(self.root, export, '0' * 64)
        dest.rename(dest.with_name('real.png'))
        os.symlink(dest.with_name('real.png'), dest)
        with self.assertRaisesRegex(delivered_bytes.Unavailable, 'missing on the Drive mount'):
            delivered_bytes.resolve(self.root, export, digest)
        dest.unlink()
        dest.with_name('real.png').rename(dest)
        cfg = json.loads((self.root / 'config/workflow.json').read_text())
        cfg['desktop_delivery']['delivery_root'] = str(self.root / 'elsewhere')
        (self.root / 'config/workflow.json').write_text(json.dumps(cfg))
        with self.assertRaisesRegex(delivered_bytes.Unavailable, 'outside the Drive delivery root'):
            delivered_bytes.resolve(self.root, export, digest)

    def test_proof_is_reused_while_unchanged_and_rehashed_after_any_change(self):
        export, digest, dest, _ = self.remove()
        delivered_bytes.resolve(self.root, export, digest)
        with patch('delivered_bytes._hash_instance', side_effect=AssertionError('re-hashed')):
            delivered_bytes.resolve(self.root, export, digest)   # cached against identity incl. ctime
        os.utime(dest, None)                                     # any identity change forces a fresh hash
        with patch('delivered_bytes._hash_instance', return_value=('0' * 64, [0])):
            with self.assertRaisesRegex(delivered_bytes.Unavailable, 'other bytes'):
                delivered_bytes.resolve(self.root, export, digest)

    def test_destructive_boundary_rehashes_despite_a_matching_proof(self):
        export, digest, dest, tid = self.remove()
        size = dest.stat().st_size
        delivered_bytes.verify_transfer_copy(self.root, tid, digest, size, 'x')   # writes a proof
        with patch('delivered_bytes._hash_instance', return_value=('0' * 64, [0])):
            delivered_bytes.verify_transfer_copy(self.root, tid, digest, size, 'x')   # cached
            with self.assertRaisesRegex(delivered_bytes.Unavailable, 'other bytes'):
                delivered_bytes.verify_transfer_copy(self.root, tid, digest, size, 'x', fresh=True)

    def test_a_copy_swapped_while_hashed_is_refused(self):
        export, digest, dest, _ = self.remove()
        real = os.fstat
        calls = []

        def fstat(fd):
            st = real(fd)
            calls.append(1)
            if len(calls) == 2:   # after hashing: another instance now
                return os.stat_result((st.st_mode, st.st_ino + 1) + tuple(st)[2:])
            return st
        with patch('delivered_bytes.os.fstat', side_effect=fstat):
            with self.assertRaisesRegex(delivered_bytes.Unavailable, 'changed while it was hashed'):
                delivered_bytes._hash_instance(dest)

    def test_a_present_local_file_is_never_a_removed_copy(self):
        export, digest, dest, _ = self.remove()
        export.write_bytes(b'new local work')
        self.assertIsNone(delivered_bytes.record(self.root, export))
        with self.assertRaises(delivered_bytes.Unavailable):
            delivered_bytes.verified(self.root, export, digest)
        self.assertEqual(delivered_bytes.physical(self.root, export), export)

    def test_unverified_filename_migration_holds(self):
        export, digest, dest, tid = self.remove()
        with sqlite3.connect(self.db) as c:
            c.execute('CREATE TABLE IF NOT EXISTS desktop_name_migrations(id TEXT PRIMARY KEY,manifest_sha256 TEXT,'
                      'source_transfer_id TEXT,status TEXT,body TEXT,updated TEXT)')
            c.execute('INSERT INTO desktop_name_migrations VALUES(?,?,?,?,?,?)', ('m1', 'x', tid, 'handed', '{}', 'now'))
        with self.assertRaisesRegex(delivered_bytes.Unavailable, 'unresolved'):
            delivered_bytes.resolve(self.root, export, digest)


class Precondition(OwnDelivery):
    def test_a_receipt_whose_drive_copy_now_holds_other_bytes_is_kept(self):
        export, tid = self.export()
        with sqlite3.connect(self.db) as c:
            dest = Path(json.loads(c.execute('SELECT body FROM desktop_transfers WHERE id=?', (tid,)).fetchone()[0])['destination'])
        dest.write_bytes(b'a later replacement overwrote this Drive item')
        result = self.build()
        self.assertEqual(result['members'], [])
        self.assertEqual(result['skipped']['drive_copy_unverified'], 1)

    def test_drive_copy_changed_after_staging_stops_before_unlink(self):
        export, tid = self.export()
        pin = self.stage(self.build())
        with sqlite3.connect(self.db) as c:
            dest = Path(json.loads(c.execute('SELECT body FROM desktop_transfers WHERE id=?', (tid,)).fetchone()[0])['destination'])
        dest.write_bytes(b'overwritten on Drive since staging')
        with self.assertRaisesRegex(ValueError, 'Drive copy no longer holds these bytes'):
            self.clean(pin)
        self.assertTrue(export.exists())

    def test_celebrity_card_waits_for_its_library_mirror(self):
        card, tid = self.export('celebrity-story.png', slot='celebrity:story')
        result = self.build()
        self.assertEqual((result['members'], result['skipped']['celebrity_mirror_pending']), ([], 1))
        mirror = self.root / 'outputs/library-copy.png'
        mirror.write_bytes(card.read_bytes())
        self.transfer(mirror, job=JOB, slot='library:celebrity:story')
        self.assertIn(str(card), [m['path'] for m in self.build()['members']])

    def test_an_own_asset_also_cited_as_a_source_in_the_same_review_is_kept(self):
        export, tid = self.export()
        rel = str(export.relative_to(self.root))
        self.review(JOB, {'assets': [{'path': rel}, {'path': 'outputs/run/derived.png', 'source': {'path': rel}}]})
        self.assertEqual(self.build()['members'], [])   # the second occurrence is an input of the derived asset
        self.review(JOB, {'assets': [{'path': rel}, {'path': 'outputs/run/derived.png'}]})
        self.assertEqual([m['path'] for m in self.build()['members']], [str(export)])

    def test_a_reviews_non_asset_reference_is_an_input_that_keeps_the_file(self):
        export, tid = self.export()
        relocation = self.file(f'outputs/run/{JOB}/relocation/logo-relocation.json',
                               json.dumps({'original_asset': {'path': str(export.relative_to(self.root))}}).encode())
        self.review(JOB, {'assets': [{'path': 'outputs/run/relocated.png'}],   # the export is not an asset of this review
                          'relocated': {'original_asset': {'path': str(export.relative_to(self.root))}}})
        self.assertEqual(self.build()['members'], [])
        self.review(JOB, {'assets': [{'path': str(export.relative_to(self.root))}]})
        self.assertEqual([m['path'] for m in self.build()['members']], [str(export)])
        self.assertTrue(relocation.exists())


class OverwriteGuard(Removed):
    def test_bytes_about_to_be_overwritten_go_back_first(self):
        export, digest, dest, tid = self.remove()
        backup = self.root / 'data/state/desktop-staging/t/previous-content'
        backup.parent.mkdir(parents=True)
        backup.write_bytes(dest.read_bytes())
        remote = self.drive_ids[os.path.realpath(str(dest))]
        self.assertEqual(delivered_bytes.restore_before_overwrite(self.root, remote, digest, backup),
                         [str(export.relative_to(self.root))])
        self.assertEqual(file_sha256(export), digest)
        self.assertIsNone(delivered_bytes.record(self.root, export))
        self.assertEqual(delivered_bytes.mappings_for_remote(self.root, remote), [])

    def test_backup_with_other_bytes_restores_nothing(self):
        export, digest, dest, tid = self.remove()
        backup = self.root / 'data/state/desktop-staging/t/previous-content'
        backup.parent.mkdir(parents=True)
        backup.write_bytes(b'not the removed bytes')
        remote = self.drive_ids[os.path.realpath(str(dest))]
        with self.assertRaisesRegex(delivered_bytes.Unavailable, 'Backup bytes differ'):
            delivered_bytes.restore_before_overwrite(self.root, remote, digest, backup)
        self.assertFalse(export.exists())
        self.assertIsNotNone(delivered_bytes.record(self.root, export))


    def test_a_recreated_target_with_the_old_bytes_drops_the_record(self):
        export, digest, dest, tid = self.remove()
        good = dest.read_bytes()
        backup = self.root / 'data/state/desktop-staging/t/previous-content'
        backup.parent.mkdir(parents=True)
        backup.write_bytes(good)
        remote = self.drive_ids[os.path.realpath(str(dest))]
        export.write_bytes(b'recreated with other bytes')
        with self.assertRaisesRegex(delivered_bytes.Unavailable, 'recreated with other bytes'):
            delivered_bytes.restore_before_overwrite(self.root, remote, digest, backup)
        self.assertEqual(export.read_bytes(), b'recreated with other bytes')   # never overwritten
        self.assertEqual(len(delivered_bytes.mappings_for_remote(self.root, remote)), 1)
        export.write_bytes(good)
        self.assertEqual(delivered_bytes.restore_before_overwrite(self.root, remote, digest, backup),
                         [str(export.relative_to(self.root))])
        self.assertEqual(delivered_bytes.mappings_for_remote(self.root, remote), [])


class Planner(Removed):
    def test_category_planner_is_a_no_op_for_a_removed_delivered_export_and_refuses_a_write(self):
        import category_delivery
        export, digest, dest, tid = self.remove()

        class Store:
            root = self.root

            def connect(inner):
                c = sqlite3.connect(self.db)
                c.row_factory = sqlite3.Row
                return c
        with sqlite3.connect(self.db) as c:
            slot = c.execute('SELECT slot FROM desktop_transfers WHERE id=?', (tid,)).fetchone()[0]
        self.assertIsNone(category_delivery.plan_file(Store(), JOB, slot, export, dest.parent, 'p1', dest.name, 'sig'))
        with sqlite3.connect(self.db) as c:
            c.execute('DELETE FROM desktop_slots')
        with self.assertRaisesRegex(ValueError, 'restore it'):
            category_delivery.plan_file(Store(), JOB, 'other', export, self.drive_root, 'p1', 'new-name.png', 'sig')

    def test_a_removed_shared_example_decodes_from_its_drive_copy(self):
        import category_delivery
        import io
        from PIL import Image
        buf = io.BytesIO()
        Image.new('RGB', (1440, 1440), (9, 8, 7)).save(buf, 'PNG')
        example = self.file('outputs/category-tests/EXAMPLE.png', buf.getvalue())
        self.transfer(example, job='category-examples', slot='example:square')
        (self.root / 'config/export-profiles.json').write_text(json.dumps({'profiles': {'square': {'size': [1440, 1440]}}}))
        digest = file_sha256(example)
        result = cloud_copy_cohort.build(self.root, ['outputs/category-tests'], [])
        self.assertEqual([m['path'] for m in result['members']], [str(example)])
        cleanup.apply(self.store, manifest=self.stage(result, 'ex'), authorization=self.auth,
                      registered_roots=[str(self.root / 'outputs/category-tests')],
                      journal=str(self.root / 'data/state/cleanup-retained-receipts/ex.jsonl'), desktop_lock=None)
        self.assertFalse(example.exists())
        manifest = {'authorization': 'quentin-2026-09-28-share-layout-examples',
                    'exports': [{'name': 'EXAMPLE - Test - square.png', 'path': 'outputs/category-tests/EXAMPLE.png',
                                 'demo_only': True, 'visual_review': 'layout_test_inspected', 'sha256': digest, 'profile': 'square'}]}
        with patch.object(category_delivery.categories, 'validate_layout'):
            self.assertTrue(category_delivery.checked_examples(self.root, manifest))
            manifest['exports'][0]['sha256'] = '0' * 64
            with self.assertRaises(ValueError):
                category_delivery.checked_examples(self.root, manifest)

    def test_unused_other_job(self):
        self.assertNotEqual(JOB, OTHER)

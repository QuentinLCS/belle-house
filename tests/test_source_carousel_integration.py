"""source-product-carousel-r1 delivery, recovery, routes and regressions through the real first-try gates.

Shares the throwaway-root fixture of test_source_carousel. Only the workbook snapshot, mount paths,
Drive IDs and release timing are replaced; no model, provider, network or Drive call happens.
"""
import copy
import hashlib
import json
import sys
import unittest
from pathlib import Path
from unittest.mock import ANY, patch

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_source_carousel as base  # fixture module; only Env and helpers are used below

import desktop_delivery as desktop
import drive_delivery as dd
import first_try_delivery as first
import source_carousel as sc
from folder_names import resolve_route
from obsolete_schedule_archive import current_route_ids

JOB, ORD, LEAF = base.JOB, base.ORD, base.LEAF


class DeliveryTests(base.Env):
    def tampers(self, mid='vampire'):
        receipt = json.loads((self.root / self.receipts[mid]['path']).read_text())
        chain = json.loads((self.root / self.chains[mid]['path']).read_text())

        def logo_variant():
            path = self.root / 'data/state/brand-logos.json'
            d = json.loads(path.read_text())
            entry = next(b for b in d['brands'] if b['id'] == 'otherbrand')
            p = self.root / entry['variants']['white']['path']
            base.png(p, (600, 150), (0, 0, 0, 0), (255, 255, 254, 255))
            sha = sc.sha_file(p)
            entry['variants']['white']['sha256'] = sha
            entry['qa']['variants']['white']['sha256'] = sha
            path.write_text(json.dumps(d))
        return {
            'render receipt bytes': lambda: self.edit(self.receipts[mid]['path'], b' '),
            'master bytes': lambda: self.edit(chain['master']['path']),
            'carousel chain bytes': lambda: self.edit(self.chains[mid]['path'], b' '),
            'brand logo variant replaced': logo_variant,
            'Belle House logo': lambda: self.edit(receipt['logos']['belle_house']['path']),
            'font': lambda: self.edit(sc.SERIF),
            'authentic original bytes': lambda: self.edit(self.identities['beta']['originals'][0]['path']),
            'factual review bytes': lambda: self.edit(self.identities['beta']['review']['path'], b' '),
            'live binding re-hashed': lambda: self.rebind(caption_claims=[]),
            'live row brief': lambda: self.live[JOB].update(brief_revision='f' * 64),
            'live sheet quote removed': lambda: self.live[JOB]['source'].update(
                {'Graphic Designer Task': base.TASK.replace('Beta Rouge', 'Beta Rose')}),
            'member output bytes': lambda: self.edit(self.members[mid]['path']),
        }

    def capture(self):
        return ({p: p.read_bytes() for p in self.root.rglob('*') if p.is_file() and p.suffix != '.sqlite3'},
                (copy.deepcopy(self.live), self.live_sha, copy.deepcopy(self.cfg), copy.deepcopy(self.binding)))

    def restore(self, snapshot, saved):
        for p, data in snapshot.items():
            p.write_bytes(data)
        self.live, self.live_sha, self.cfg, self.binding = saved
        self.write_config()

    def test_members_validate_with_unique_slots_names_and_route(self):
        validated = first.validate_manifest(self.store, self.manifest)
        self.assertEqual(len(validated['members']), 3)
        slots, names = [], []
        for member in validated['members']:
            self.assertEqual(member['destination'], str(self.leaf))
            self.assertEqual(member['job']['route'], self.route)
            self.assertEqual(member['job']['carousel_binding_sha256'], self.bsha)
            self.assertNotIn('editorial_binding_sha256', member['job'])
            slots.append(dd.asset_slot(member['asset']))
            names.append(desktop.readable_filename(member['asset'], '.png'))
        self.assertEqual(slots, ['carousel-01:carousel-4x5', 'carousel-02:carousel-4x5', 'carousel-03:carousel-4x5'])
        self.assertEqual(names, ['01-pick-your-personality - Portrait - 4x5.png', '02-the-witch - Portrait - 4x5.png',
                                 '03-the-vampire - Portrait - 4x5.png'])
        body = self.body('vampire')
        self.assertEqual(body['source_carousel'], self.members['vampire']['source_carousel'])
        self.assertEqual(body['destination_name'], '03-the-vampire - Portrait - 4x5.png')
        for marker in ('source_editorial', 'cloud_derived_half_card', 'cloud_derived_ordinary', 'generation_binding'):
            self.assertNotIn(marker, body)
        self.assertTrue(first.recheck_before_write(self.store, body))

    def test_duplicate_slot_and_member_identity_refused(self):
        twin = {**self.members['vampire'], 'asset_id': 'vampire-again'}
        self.write_manifest([self.members['vampire'], twin])
        with self.assertRaisesRegex(ValueError, 'Duplicate current slot'):
            first.validate_manifest(self.store, self.manifest)
        for name, change in (('role of another member', {'role': 'carousel-02', 'slot': 'carousel-02:carousel-4x5'}),
                             ('ordinary profile', {'export_profile': 'feed-4x5', 'slot': 'carousel-03:feed-4x5'}),
                             ('slug', {'slug': 'the-witch'}), ('quality pass', {'quality_pass_claimed': True}),
                             ('member id', {'member_id': 'witch'})):
            with self.subTest(name):
                self.write_manifest([{**self.members['vampire'], **change}])
                with self.assertRaises(ValueError):
                    first.validate_manifest(self.store, self.manifest)
        self.write_manifest([{**self.members['vampire'], 'job': ORD}])
        with self.assertRaises(ValueError):
            first.validate_manifest(self.store, self.manifest)

    def test_tampering_after_validation_refuses_at_every_entry(self):
        validated = first.validate_manifest(self.store, self.manifest)
        hit = next(m for m in validated['members'] if m['asset']['asset_id'] == 'vampire-4x5')
        body = self.body('vampire')
        entries = {
            'manifest asset': lambda: first.validate_manifest(self.store, self.manifest),
            'plan_file -> authorize_plan': lambda: desktop.plan_file(self.store, hit['job'], hit['asset'], self.leaf,
                                                                     first_try_authority=self.marker()),
            'recheck_before_write': lambda: first.recheck_before_write(self.store, body),
            'write_file entry': lambda: desktop.write_file(self.store, dict(body)),
            'check_authority reserved': lambda: first.check_authority(self.store, {**body, 'phase': 'reserved'}),
            'check_authority handed': lambda: first.check_authority(self.store, {**body, 'phase': 'handed'}),
        }
        for tamper, change in self.tampers().items():
            for entry, call in entries.items():
                with self.subTest(tamper=tamper, entry=entry):
                    snapshot, saved = self.capture()
                    change()
                    with self.assertRaises(ValueError):
                        call()
                    self.restore(snapshot, saved)
        self.assertEqual(list(self.leaf.iterdir()), [])
        self.assertTrue(first.recheck_before_write(self.store, body))

    def test_one_items_drift_holds_only_its_member(self):
        self.edit(self.identities['beta']['originals'][0]['path'])
        with self.assertRaises(ValueError):
            first.validate_manifest(self.store, self.manifest)
        self.write_manifest([self.members['cover'], self.members['witch']])
        self.assertEqual(len(first.validate_manifest(self.store, self.manifest)['members']), 2)
        cov = sc.coverage(self.root, JOB, [self.members['cover'], self.members['witch']])
        self.assertEqual({m['id'] for m in cov['missing']}, {'vampire', 'ghost', 'pumpkin'})
        self.assertIn('authentic original', next(m['reason'] for m in cov['missing'] if m['id'] == 'vampire'))

    def test_stripped_marker_fails_closed_at_every_gate(self):
        stripped = {k: v for k, v in self.members['vampire'].items() if k != 'source_carousel'}
        self.write_manifest([stripped])
        with self.assertRaisesRegex(ValueError, 'source_carousel provenance required'):
            first.validate_manifest(self.store, self.manifest)
        self.write_manifest([self.members[m] for m in base.BUILT])
        body = self.body('vampire')
        bare = {k: v for k, v in body.items() if k != 'source_carousel'}
        with self.assertRaisesRegex(ValueError, 'Carousel provenance changed'):
            first.recheck_before_write(self.store, bare)
        with self.assertRaisesRegex(ValueError, 'Carousel provenance changed'):
            first.check_authority(self.store, {**bare, 'phase': 'handed'})
        validated = first.validate_manifest(self.store, self.manifest)
        hit = next(m for m in validated['members'] if m['asset']['asset_id'] == 'vampire-4x5')
        asset = {k: v for k, v in hit['asset'].items() if k != 'source_carousel'}
        with self.assertRaisesRegex(ValueError, 'Carousel provenance changed before plan'):
            desktop.plan_file(self.store, hit['job'], asset, self.leaf, first_try_authority=self.marker())

    def test_foreign_markers_never_reach_other_verifiers(self):
        import image_request
        import source_editorial
        member = self.members['vampire']
        for key, value in (('generation_binding', dict(self.chains['vampire'])),
                           ('source_editorial', {'revision': source_editorial.REVISION}),
                           ('cloud_derived_half_card', {'x': 1}), ('cloud_derived_ordinary', {'x': 1})):
            with self.subTest(key):
                self.write_manifest([{**member, key: value}])
                with patch.object(image_request, 'verify_chain') as ordinary, \
                        patch.object(source_editorial, 'verify_member') as editorial:
                    with self.assertRaisesRegex(ValueError, 'must not carry'):
                        first.validate_manifest(self.store, self.manifest)
                    ordinary.assert_not_called()
                    editorial.assert_not_called()
        self.write_manifest([self.members[m] for m in base.BUILT])
        body = self.body('vampire')
        for key in ('source_editorial', 'cloud_derived_half_card', 'cloud_derived_ordinary'):
            with self.subTest(body=key), self.assertRaisesRegex(ValueError, 'must not carry'):
                first.check_authority(self.store, {**body, key: {'x': 1}})

    def test_successful_new_file_handoff_and_handed_authority(self):
        body = self.body('witch')
        token = desktop.write_file(self.store, body)
        dest = self.leaf / body['destination_name']
        self.assertEqual(dest.name, '02-the-witch - Portrait - 4x5.png')
        self.assertEqual(sc.sha_file(dest), self.members['witch']['sha256'])
        with self.store.connect() as c:
            stored = json.loads(c.execute('SELECT body FROM desktop_transfers WHERE id=?', (token,)).fetchone()['body'])
        self.assertTrue(first.check_authority(self.store, stored))
        self.edit(self.receipts['witch']['path'], b' ')
        with self.assertRaises(ValueError):
            first.check_authority(self.store, stored)

    def test_tamper_inside_write_restores_nothing(self):
        body = self.body('vampire')
        real = desktop.set_phase

        def drift(store, token, b, phase, **extra):
            real(store, token, b, phase, **extra)
            if phase == 'writing':
                self.edit(self.receipts['vampire']['path'], b' ')
        with patch.object(desktop, 'set_phase', drift):
            with self.assertRaises(ValueError):
                desktop.write_file(self.store, body)
        self.assertEqual((self.leaf / body['destination_name']).read_bytes(), b'')
        with self.store.connect() as c:
            row = c.execute('SELECT status, body FROM desktop_transfers').fetchone()
        self.assertEqual(row['status'], 'needs_attention')
        self.assertEqual(json.loads(row['body'])['recovery']['outcome'], 'carousel_provenance_failed_left_for_review')


class RecoveryTests(base.Env):
    def interrupted(self, body, phase='reserved', token=None):
        token = token or 'crashed-' + phase
        body = {**body, 'phase': phase}
        with self.store.connect() as c:
            c.execute('INSERT INTO desktop_transfers VALUES(?,?,?,?,?,?,?,?)',
                      (token, body['job'], body['slot'], body['sha256'], body['signature'], 'reserved', json.dumps(body), 't'))
        return token

    def row(self, token):
        with self.store.connect() as c:
            r = c.execute('SELECT status, body FROM desktop_transfers WHERE id=?', (token,)).fetchone()
        return r['status'], json.loads(r['body'])

    def torn(self, body, mid='vampire'):
        dest = self.leaf / body['destination_name']
        new = (self.root / self.members[mid]['path']).read_bytes()
        old = bytes(255 - b for b in new)
        dest.write_bytes(new[:64] + old[64:])
        self.ids[str(dest)] = 'file-id'
        body = {**body, 'previous': {'sha256': hashlib.sha256(old).hexdigest()},
                'remote_id': 'file-id', 'dest_inode': dest.stat().st_ino}
        token = self.interrupted(body, 'writing')
        staging = self.root / 'data/state/desktop-staging' / token
        staging.mkdir(parents=True)
        (staging / 'previous-content').write_bytes(old)
        (staging / 'content').write_bytes(new)
        return token, dest, new, old

    def test_reserved_valid_and_tampered(self):
        body = self.body('vampire')
        token = self.interrupted(body)
        self.assertEqual(desktop.recover_interrupted(self.store),
                         {token: {'checked_at': ANY, 'phase': 'reserved', 'outcome': 'no_destination_change'}})
        self.edit(self.receipts['vampire']['path'], b' ')
        token2 = self.interrupted(body, token='crashed-tampered')
        listing = sorted(p.name for p in self.leaf.iterdir())
        outcome = desktop.recover_interrupted(self.store)[token2]
        self.assertEqual(outcome['outcome'], 'carousel_provenance_failed_left_for_review')
        self.assertIn('render receipt', outcome['error'])
        self.assertEqual(self.row(token2)[0], 'needs_attention')
        self.assertEqual(sorted(p.name for p in self.leaf.iterdir()), listing)

    def test_torn_replacement_tampered_is_not_restored(self):
        token, dest, new, old = self.torn(self.body('vampire'))
        torn = dest.read_bytes()
        self.edit(self.identities['beta']['review']['path'], b' ')
        outcome = desktop.recover_interrupted(self.store)[token]
        self.assertEqual(outcome['outcome'], 'carousel_provenance_failed_left_for_review')
        self.assertEqual(dest.read_bytes(), torn)
        self.assertEqual(self.row(token)[0], 'needs_attention')

    def test_torn_replacement_valid_restores_previous(self):
        token, dest, new, old = self.torn(self.body('vampire'))
        self.assertEqual(desktop.recover_interrupted(self.store)[token]['outcome'], 'restored_previous')
        self.assertEqual(dest.read_bytes(), old)

    def test_stripped_marker_and_slot_alone_are_still_checked(self):
        body = {k: v for k, v in self.body('vampire').items() if k != 'source_carousel'}
        token = self.interrupted(body)
        outcome = desktop.recover_interrupted(self.store)[token]
        self.assertEqual(outcome['outcome'], 'carousel_provenance_failed_left_for_review')
        self.assertIn('Carousel provenance changed', outcome['error'])

    def test_ordinary_and_editorial_recovery_never_call_the_carousel_check(self):
        dest = self.root / 'drive.png'
        dest.write_bytes(b'ned image')
        self.ids[str(dest)] = 'same-id'
        token = 'ordinary'
        staging = self.root / 'data/state/desktop-staging' / token
        staging.mkdir(parents=True)
        (staging / 'previous-content').write_bytes(b'old image')
        (staging / 'content').write_bytes(b'new image')
        body = {'job': ORD, 'slot': 'hero:feed', 'asset_id': 'a', 'sha256': hashlib.sha256(b'new image').hexdigest(),
                'source': 'x', 'destination': str(dest), 'destination_name': 'drive.png', 'signature': 's', 'context': 'c',
                'parent_id': 'p', 'remote_id': 'same-id', 'previous': {'sha256': hashlib.sha256(b'old image').hexdigest()},
                'bytes': 9, 'phase': 'writing', 'dest_inode': dest.stat().st_ino}
        editorial = {**body, 'slot': 'editorial:square', 'phase': 'reserved'}
        with self.store.connect() as c:
            c.execute('INSERT INTO desktop_transfers VALUES(?,?,?,?,?,?,?,?)', (token, ORD, 'hero:feed', body['sha256'], 's', 'reserved', json.dumps(body), 't'))
            c.execute('INSERT INTO desktop_transfers VALUES(?,?,?,?,?,?,?,?)', ('editorial', ORD, 'editorial:square', body['sha256'], 's', 'reserved', json.dumps(editorial), 't'))
        with patch.object(first, 'recover_carousel_check') as carousel, \
                patch.object(first, 'recover_editorial_check', side_effect=ValueError('editorial checked')) as editorial_check:
            result = desktop.recover_interrupted(self.store)
        carousel.assert_not_called()
        editorial_check.assert_called_once()
        self.assertEqual(result[token]['outcome'], 'restored_previous')
        self.assertEqual(result['editorial']['outcome'], 'editorial_provenance_failed_left_for_review')
        self.assertEqual(dest.read_bytes(), b'old image')


class RouteTests(base.Env):
    def test_resolve_route_carousel_keyword_only(self):
        routes = {JOB: self.route}
        raw = self.jobs[0]
        ok = {'job': JOB, 'binding_sha256': self.bsha}
        self.assertEqual(resolve_route(routes, raw, {}, carousel=ok), self.route)
        for name, rts, cd in (('another job', {JOB: {**self.route, 'job': ORD}}, ok),
                              ('stale binding', routes, {**ok, 'binding_sha256': '0' * 64}),
                              ('editorial level', {JOB: {**self.route, 'level': 'source_editorial'}}, ok),
                              ('day route', {'2026-10-27': {'level': 'day', 'id': 'd'}}, ok)):
            with self.subTest(name):
                self.assertIsNone(resolve_route(rts, raw, {}, carousel=cd))
        self.assertIsNone(resolve_route(routes, raw, {}))
        self.assertIsNone(resolve_route({'2026-10-27': {**self.route}}, self.jobs[1], {}))
        self.assertIsNone(resolve_route(routes, raw, {}, editorial=ok))
        day = {'level': 'day', 'id': 'day-id'}
        self.assertEqual(resolve_route({'2026-10-27': day}, self.jobs[1], {}), day)

    def test_destination_refusals(self):
        j, cfg = first.current_job(self.store, JOB)
        self.assertEqual(desktop.destination(j, cfg), self.leaf)
        for name, view in (('carousel route for an ordinary job', {**self.jobs[1], 'route': {**self.route, 'job': ORD}}),
                           ('binding mismatch', {**j, 'carousel_binding_sha256': '0' * 64}),
                           ('editorial binding only', {**{k: v for k, v in j.items() if k != 'carousel_binding_sha256'},
                                                       'editorial_binding_sha256': self.bsha}),
                           ('folder name', {**j, 'route': {**self.route, 'folder_name': LEAF + ' x'}})):
            with self.subTest(name), self.assertRaises(ValueError):
                desktop.destination(view, cfg)
        self.assertEqual(sc.leaf_name(self.jobs[0]), LEAF)

    def test_obsolete_archive_keeps_bound_carousel_leaf(self):
        routes = {JOB: self.route, '2026-10-20': {'level': 'day', 'id': 'old-day'}}
        self.assertIn('leaf-id', current_route_ids(routes, self.jobs, {}))
        self.assertNotIn('leaf-id', current_route_ids(routes, self.jobs[1:], {}))

    def test_row_movement_never_projects_a_carousel_job(self):
        import source_row_movement
        j, cfg = first.current_job(self.store, JOB)
        with self.assertRaisesRegex(ValueError, 'carousel members never use row movement'):
            source_row_movement.project_job(self.root, {}, cfg, j, '9' * 64)
        self.assertIs(source_row_movement.project_job(self.root, {}, cfg, j, j['source_sha256']), j)

    def test_provisioning(self):
        import desktop_folder_provision as folders
        request = {'revision': folders.SOURCE_CAROUSEL_REVISION, 'basis': 'Root binds the row-127 carousel leaf', 'job': JOB,
                   'binding_sha256': self.bsha, 'source_file_id': base.FID, 'source_sha256': base.SRC, 'source_row': 127,
                   'brief_revision': base.BRIEF, 'parent_chain': self.chain[:4], 'folder_name': LEAF}
        with self.assertRaisesRegex(ValueError, 'Unowned source carousel folder collision'):
            folders.provision(self.root, self.cfg, request, id_reader=self.drive_id)
        self.leaf.rmdir()
        self.ids.pop(str(self.leaf))
        with self.assertRaisesRegex(ValueError, 'Requested leaf name differs'):
            folders.provision(self.root, self.cfg, {**request, 'folder_name': LEAF + ' x'}, id_reader=self.drive_id)
        with self.assertRaisesRegex(ValueError, 'not a bound source editorial'):
            folders.provision(self.root, self.cfg, {**request, 'revision': folders.SOURCE_EDITORIAL_REVISION},
                              id_reader=self.drive_id)
        self.assertEqual(folders.provision(self.root, self.cfg, request, dry_run=True, id_reader=self.drive_id)['status'],
                         'validated')
        self.assertFalse(self.leaf.exists())
        result = folders.provision(self.root, self.cfg, request, id_reader=self.drive_id)
        self.assertEqual(result['jobs'][JOB]['status'], 'awaiting_drive_identity')
        self.ids[str(self.leaf)] = 'new-leaf'
        result = folders.provision(self.root, self.cfg, request, id_reader=self.drive_id)
        self.assertEqual(result['jobs'][JOB]['route'], {'id': 'new-leaf', 'parent_id': 'day-id', 'level': 'source_carousel',
                                                        'job': JOB, 'binding_sha256': self.bsha, 'folder_name': LEAF})
        self.rebind(caption_claims=[])
        with self.assertRaisesRegex(ValueError, 'binding changed'):
            folders.provision(self.root, self.cfg, request, id_reader=self.drive_id)


class RegressionTests(base.Env):
    def test_ordinary_asset_and_names_unchanged(self):
        import image_request
        out = self.root / 'outputs/ordinary/hero-square.png'
        base.png(out, (100, 100), (1, 2, 3))
        src = base.png(self.root / 'outputs/ordinary/master.png', (100, 100), (3, 2, 1), root=self.root)
        ordinary = {'job': ORD, 'asset_id': 'hero-square', 'slot': 'hero:square', 'role': 'hero', 'export_profile': 'square',
                    'path': 'outputs/ordinary/hero-square.png', 'sha256': sc.sha_file(out), 'bytes': out.stat().st_size,
                    'source': src, 'quality_pass_claimed': False, 'known_defects': [],
                    'generation_binding': {'path': src['path'], 'sha256': src['sha256']}}
        j = {'id': ORD, 'evidence': {}}
        with patch.object(image_request, 'verify_chain', return_value={'job': ORD, 'role': 'hero'}) as ordinary_chain, \
                patch.object(sc, 'verify_member') as carousel:
            a = first.asset(self.root, j, ordinary)
        ordinary_chain.assert_called_once()
        carousel.assert_not_called()
        self.assertNotIn('source_carousel', a)
        # A carousel marker on an ordinary record is routed to the carousel verifier and refused.
        with patch.object(image_request, 'verify_chain') as ordinary_chain:
            with self.assertRaises(ValueError):
                first.asset(self.root, j, {**ordinary, 'source_carousel': self.members['vampire']['source_carousel']})
            ordinary_chain.assert_not_called()
        self.assertEqual(desktop.readable_filename({'role': 'hero', 'export_profile': 'square'}, '.png'), '01-context - Square - 1x1.png')
        self.assertEqual(desktop.readable_filename({'role': 'editorial', 'export_profile': 'square', 'slug': 'buying-guide-key'}, '.png'),
                         '01-buying-guide-key - Square - 1x1.png')
        for bad in ({'role': 'carousel-11', 'export_profile': 'carousel-4x5', 'slug': 'x'},
                    {'role': 'carousel-01', 'export_profile': 'feed-4x5', 'slug': 'x'},
                    {'role': 'carousel-01', 'export_profile': 'carousel-4x5', 'slug': '../x'}):
            with self.subTest(bad), self.assertRaisesRegex(ValueError, 'Invalid source carousel filename'):
                desktop.readable_filename(bad, '.png')

    def test_planning_and_report_buckets(self):
        import planning
        s = self.effective()
        self.assertEqual(scope_bucket(s, JOB), 'carousel_drafts')
        source = Path(planning.__file__).read_text()
        self.assertIn("'carousel_uses_root_managed_route' if kind == 'carousel_drafts'", source)


def scope_bucket(s, job_id):
    import production_scope
    return production_scope.classify(s, job_id)[0]


if __name__ == '__main__':
    unittest.main()

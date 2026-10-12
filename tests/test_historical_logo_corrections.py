import json
import sqlite3
import sys
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import patch
from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/'scripts'))
import desktop_delivery as desktop
import historical_logo_corrections as logos
from layout_spacing import safe_bounds


class Store:
    def __init__(self, root, cfg):
        self.root = root; self.cfg = cfg; self.db = root/'test.sqlite'
        with self.connect() as c: desktop.init(c)
    def connect(self):
        c = sqlite3.connect(self.db); c.row_factory = sqlite3.Row; return c
    def inputs(self): return {'jobs': []}, self.cfg


class HistoricalLogoTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(); self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.out = self.root/'outputs'; self.out.mkdir()
        canonical = self.root/'assets/brand/belle-house-logo-master.jpg'
        canonical.parent.mkdir(parents=True); canonical.write_bytes(b'isolated synthetic logo fixture')
        account = self.root/('GoogleDrive-'+logos.dd.EMAIL)
        mount = account/'Belle House'; parent = mount/'Historical'; parent.mkdir(parents=True)
        self.dest = parent/'01-context - Square - 1x1.png'
        self.cfg = {'automatic_upload_enabled': True, 'desktop_delivery': {
            'enabled': True, 'account_root': str(account), 'delivery_root': str(mount)}}
        self.store = Store(self.root, self.cfg)
        self.ids = {str(mount): logos.dd.ROOT_ID, str(parent): 'parent', str(self.dest): 'remote'}
        self.mock = patch.object(desktop, 'drive_id', side_effect=lambda p: self.ids[str(p)])
        self.mock.start(); self.addCleanup(self.mock.stop)
        source = self.out/'source.png'; Image.new('RGB', (400, 400), '#dadada').save(source)
        old_layer = Image.new('RGBA', (400, 400)); mark = Image.new('RGBA', (60, 25), (0, 0, 0, 255))
        old_layer.alpha_composite(mark, (5, 5)); old_overlay = self.out/'old-layer.png'; old_layer.save(old_overlay)
        new_layer = Image.new('RGBA', (400, 400)); safe = safe_bounds((400, 400))
        new_layer.alpha_composite(mark, (safe[2]-60, safe[1])); new_overlay = self.out/'new-layer.png'; new_layer.save(new_overlay)
        for name, layer in [('old.png', old_layer), ('new.png', new_layer)]:
            im = Image.open(source).convert('RGBA'); im.alpha_composite(layer); im.convert('RGB').save(self.out/name)
        self.dest.write_bytes((self.out/'old.png').read_bytes())
        g = {'fit': 'crop', 'crop_box_pixels': [0, 0, 400, 400], 'native_content_size': [400, 400],
             'scaled_content_size': [400, 400], 'output_size': [400, 400], 'offset': [0, 0]}
        entry = {'source': str(source), 'source_sha256': desktop.sha(source), 'geometry': g,
                 'profile': 'square', 'source_info': {'kind': 'image', 'size': [400, 400]},
                 'overlay': self.pin(old_overlay), 'output_sha256': desktop.sha(self.out/'old.png')}
        old_manifest = self.write('old-manifest.json', {'exports': [entry]})
        new_entry = {**entry, 'overlay': self.pin(new_overlay), 'output_sha256': desktop.sha(self.out/'new.png'),
                     'logo_placement': {'anchor': 'top-right'}}
        new_manifest = self.write('new-manifest.json', {'exports': [new_entry]})
        archive = self.write('archive.json', {'assets': [{'id': 'old-hero', 'role': 'hero', 'export_profile': 'square',
                'path': str(self.out/'old.png'), 'master_sha256': desktop.sha(source), 'export_manifest': str(old_manifest)}]})
        old = {'transfer_id': 'original', 'job': 'historical-job', 'slot': 'hero:square', 'asset_id': 'old-hero',
               'sha256': desktop.sha(self.dest), 'remote_id': 'remote', 'parent_id': 'parent',
               'destination_name': self.dest.name, 'destination': str(self.dest)}
        attestation = self.write('attestation.json', {'revision': 'independent-logo-only-attestation-r77',
                'independent': True, 'reviewer': 'synthetic test fixture, not a user vote', 'status': 'passed',
                'scope': logos.ATTESTATION_SCOPE, 'logo_only': True, 'authentic_belle_house_mark': True,
                'manifest_sha256': desktop.sha(old_manifest), 'entry_index': 0,
                'overlay_sha256': desktop.sha(old_overlay), 'current_sha256': old['sha256'],
                'source_sha256': desktop.sha(source), 'canonical_logo_path': str(canonical),
                'canonical_logo_sha256': desktop.sha(canonical)})
        review = self.write('review.json', {'revision': logos.REVISION, 'independent_review': True,
                'reviewer': 'synthetic independent QA fixture', 'outcome': 'pass', 'old_sha256': old['sha256'],
                'new_sha256': new_entry['output_sha256'], 'master_sha256': desktop.sha(source),
                'new_manifest_sha256': desktop.sha(new_manifest), 'native_inspected': True, 'mobile_inspected': True,
                'logo_clear_space_passed': True, 'native_observation': 'Synthetic fixture has clear space around the native logo.',
                'mobile_observation': 'Synthetic fixture retains readable mobile mark on plain ground.',
                'checked_at': datetime.now(timezone.utc).isoformat()})
        self.e = {'old': old, 'archive_review': self.pin(archive), 'source': self.pin(source),
                  'old_manifest': self.pin(old_manifest), 'new_manifest': self.pin(new_manifest),
                  'output': self.pin(self.out/'new.png'), 'logo_only_attestation': self.pin(attestation),
                  'independent_review': self.pin(review), 'destination_chain': [{'name': 'Historical', 'id': 'parent'}]}
        receipt = {k: v for k, v in old.items() if k != 'transfer_id'}
        receipt.update(context='historical-context', source=str(self.out/'old.png'))
        with self.store.connect() as c:
            c.execute('INSERT INTO desktop_transfers VALUES(?,?,?,?,?,?,?,?)',
                      ('original', old['job'], old['slot'], old['sha256'], 'historical-signature', 'cloud_verified', json.dumps(receipt), 'old'))
            c.execute('INSERT INTO desktop_slots VALUES(?,?,?)', (old['job'], old['slot'], 'original'))
        self.repin_policy()

    def pin(self, path): return {'path': str(path), 'sha256': desktop.sha(path)}
    def write(self, name, value):
        p = self.out/name; p.write_text(json.dumps(value)); return p
    def repin_policy(self):
        manifest = self.write('operation.json', {'revision': logos.REVISION, 'entries': [self.e]})
        self.cfg['desktop_delivery']['historical_logo_corrections'] = {
            'enabled': True, 'id': 'synthetic-test-grant', 'basis': 'Synthetic test authorization in isolated storage',
            'expires_at': (datetime.now(timezone.utc)+timedelta(hours=1)).isoformat(), 'manifest': self.pin(manifest)}

    def test_real_replay_and_inplace_history(self):
        result = logos.run(self.store, self.cfg)
        self.assertEqual(result['entries'][0]['status'], 'handed_to_drive')
        token = result['entries'][0]['transfer_id']
        self.assertEqual(desktop.sha(self.dest), self.e['output']['sha256'])
        with self.store.connect() as c:
            self.assertEqual(c.execute('SELECT transfer_id FROM desktop_slots').fetchone()[0], token)
            self.assertEqual(c.execute('SELECT status FROM desktop_transfers WHERE id="original"').fetchone()[0], 'cloud_verified')
            with self.assertRaisesRegex(ValueError, 'Superseded'):
                logos.deny_superseded(c, 'remote', self.e['old']['sha256'])
        self.assertEqual(logos.run(self.store, self.cfg)['entries'][0]['status'], 'already_handed')

    def test_current_slot_never_overwritten_and_missing_slot_never_recreated(self):
        for slot in ('new-current-transfer', None):
            with self.subTest(slot=slot):
                with self.store.connect() as c:
                    if slot: c.execute('UPDATE desktop_slots SET transfer_id=?', (slot,))
                    else: c.execute('DELETE FROM desktop_slots')
                    body = {'job': self.e['old']['job'], 'slot': self.e['old']['slot'], 'remote_id': 'remote',
                            'sha256': 'new-sha', 'historical_logo_correction': {'entry': self.e}}
                    c.execute('DELETE FROM desktop_logo_supersessions')
                    logos.record_completed(c, body, 'logo-transfer')
                    rows = c.execute('SELECT transfer_id FROM desktop_slots').fetchall()
                    self.assertEqual([r[0] for r in rows], [slot] if slot else [])

    def test_destination_mutation_and_wrong_parent_hold(self):
        self.ids[str(self.dest)] = 'different-id'
        result = logos.run(self.store, self.cfg)
        self.assertEqual(result['entries'][0]['status'], 'held')
        self.assertEqual(desktop.sha(self.dest), self.e['old']['sha256'])
        self.ids[str(self.dest)] = 'remote'; self.e['old']['parent_id'] = 'wrong'
        self.repin_policy()
        self.assertEqual(logos.run(self.store, self.cfg)['entries'][0]['status'], 'held')

    def test_nonlogo_change_rejected_even_with_rehashed_output_manifest(self):
        p = Path(self.e['output']['path']); im = Image.open(p); im.putpixel((200, 200), (0, 0, 0)); im.save(p)
        self.e['output'] = self.pin(p)
        mp = Path(self.e['new_manifest']['path']); m = json.loads(mp.read_text()); m['exports'][0]['output_sha256'] = desktop.sha(p)
        mp.write_text(json.dumps(m)); self.e['new_manifest'] = self.pin(mp)
        with self.assertRaisesRegex(ValueError, 'replay'):
            logos.validate_pixels(self.store, self.e)

    def test_changed_logo_size_or_extra_art_rejected(self):
        mp = Path(self.e['new_manifest']['path']); m = json.loads(mp.read_text())
        op = Path(m['exports'][0]['overlay']['path']); im = Image.open(op); im.putpixel((250, 250), (0, 0, 0, 255)); im.save(op)
        m['exports'][0]['overlay'] = self.pin(op); mp.write_text(json.dumps(m)); self.e['new_manifest'] = self.pin(mp)
        with self.assertRaisesRegex(ValueError, 'logo pixels'):
            logos.validate_pixels(self.store, self.e)

    def test_manual_safe_position_needs_exact_independent_placement_binding(self):
        mp = Path(self.e['new_manifest']['path']); m = json.loads(mp.read_text()); e = m['exports'][0]
        op = Path(e['overlay']['path']); layer = Image.open(op).convert('RGBA'); mark = layer.crop(layer.getchannel('A').getbbox())
        layer = Image.new('RGBA', layer.size); layer.paste(mark, (200, 300)); layer.save(op)
        output = Path(self.e['output']['path']); canvas = Image.open(self.e['source']['path']).convert('RGBA')
        canvas.alpha_composite(layer); canvas.convert('RGB').save(output)
        self.e['output'] = self.pin(output)
        e.update(overlay=self.pin(op), output_sha256=desktop.sha(output),
                 logo_placement={'anchor': 'manual:bottom-middle', 'visible_bounds': [200, 300, 260, 325]})
        mp.write_text(json.dumps(m)); self.e['new_manifest'] = self.pin(mp)
        rp = Path(self.e['independent_review']['path']); r = json.loads(rp.read_text())
        r.update(new_sha256=desktop.sha(output), new_manifest_sha256=desktop.sha(mp))
        rp.write_text(json.dumps(r)); self.e['independent_review'] = self.pin(rp)
        with self.assertRaisesRegex(ValueError, 'native/mobile'):
            logos.validate_pixels(self.store, self.e)
        r['placement'] = e['logo_placement']; rp.write_text(json.dumps(r)); self.e['independent_review'] = self.pin(rp)
        self.assertEqual(logos.validate_pixels(self.store, self.e), output.resolve())
        e['logo_placement']['visible_bounds'][1] = 0; mp.write_text(json.dumps(m)); self.e['new_manifest'] = self.pin(mp)
        with self.assertRaisesRegex(ValueError, 'original-size integer bounds'):
            logos.validate_pixels(self.store, self.e)

    def test_stale_qa_and_missing_attestation_hold(self):
        p = Path(self.e['independent_review']['path']); r = json.loads(p.read_text()); r['new_sha256'] = '0'*64
        p.write_text(json.dumps(r)); self.e['independent_review'] = self.pin(p)
        with self.assertRaisesRegex(ValueError, 'native/mobile'):
            logos.validate_pixels(self.store, self.e)
        self.e['logo_only_attestation']['sha256'] = '0'*64
        with self.assertRaisesRegex(ValueError, 'Pinned'):
            logos.validate_pixels(self.store, self.e)

    def test_expiry_disabled_dryrun_and_no_source_workbook_requirement(self):
        self.assertEqual(logos.run(self.store, self.cfg, dry_run=True)['entries'][0]['status'], 'planned')
        self.assertEqual(desktop.sha(self.dest), self.e['old']['sha256'])
        self.cfg['automatic_upload_enabled'] = False
        self.assertEqual(logos.run(self.store, self.cfg)['status'], 'disabled')
        self.cfg['desktop_delivery']['historical_logo_corrections']['expires_at'] = '2000-01-01T00:00:00+00:00'
        self.assertEqual(logos.run(self.store, self.cfg)['status'], 'inactive')

    def test_grant_changed_before_write_rejected(self):
        p, _ = logos.policy(self.store, self.cfg); body = logos.plan(self.store, self.cfg, p, self.e)
        self.cfg['desktop_delivery']['historical_logo_corrections']['id'] = 'changed'
        with self.assertRaisesRegex(ValueError, 'grant changed'):
            desktop.write_file(self.store, body)
        self.assertEqual(desktop.sha(self.dest), self.e['old']['sha256'])

    def test_late_expiry_stops_reserved_write_without_changing_target(self):
        p, _ = logos.policy(self.store, self.cfg); body = logos.plan(self.store, self.cfg, p, self.e)
        original = logos.authorize_write
        def expire(store, planned):
            original(store, planned)
            self.cfg['desktop_delivery']['historical_logo_corrections']['expires_at'] = '2000-01-01T00:00:00+00:00'
        with patch.object(logos, 'authorize_write', side_effect=expire):
            with self.assertRaisesRegex(ValueError, 'expired before write'):
                desktop.write_file(self.store, body)
        self.assertEqual(desktop.sha(self.dest), self.e['old']['sha256'])
        with self.store.connect() as c:
            self.assertEqual(c.execute("SELECT status FROM desktop_transfers WHERE id!='original'").fetchone()[0], 'needs_attention')

    def test_held_current_nomination_cannot_bypass_normal_gates(self):
        job = {'id': self.e['old']['job']}
        self.store.inputs = lambda: ({'jobs': [job]}, self.cfg)
        self.store.decorate = lambda *a: {'delivery_files': [], 'delivery_assets': []}
        self.store.evidence = lambda *a: {'assets': [{'id': 'held-current', 'role': 'hero',
                   'export_profile': 'square', 'stage': 'draft', 'production_candidate': True}]}
        route = self.root/'data/state/folder-routes.json'; route.parent.mkdir(parents=True)
        route.write_text(json.dumps({'routes': {}}))
        with patch('dashboard.resolve_route', return_value={'id': 'parent'}):
            with self.assertRaisesRegex(ValueError, 'normal delivery readiness'):
                logos.validate_target(self.store, self.cfg, self.e)

    def test_same_id_manual_edit_after_validation_is_preserved(self):
        p, _ = logos.policy(self.store, self.cfg); body = logos.plan(self.store, self.cfg, p, self.e)
        original = logos.authorize_write
        def edit(store, planned):
            original(store, planned)
            self.dest.write_bytes(b'manual edit with same remote ID')
        with patch.object(logos, 'authorize_write', side_effect=edit):
            with self.assertRaisesRegex(ValueError, 'target changed immediately'):
                desktop.write_file(self.store, body)
        self.assertEqual(self.dest.read_bytes(), b'manual edit with same remote ID')

    def test_manual_edit_between_boundary_check_and_open_is_preserved(self):
        p, _ = logos.policy(self.store, self.cfg); body = logos.plan(self.store, self.cfg, p, self.e)
        original = logos.recheck_before_write
        calls = []
        def edit(store, planned):
            original(store, planned)
            calls.append(1)
            if len(calls) == 2:
                self.dest.write_bytes(b'manual edit immediately before opened descriptor')
        with patch.object(logos, 'recheck_before_write', side_effect=edit):
            with self.assertRaisesRegex(ValueError, 'opened descriptor'):
                desktop.write_file(self.store, body)
        self.assertEqual(self.dest.read_bytes(), b'manual edit immediately before opened descriptor')

    def test_expiry_or_same_id_edit_during_writing_journal_stops_write(self):
        for mutation in ('expiry', 'master_switch', 'bytes'):
            with self.subTest(mutation=mutation):
                self.repin_policy()
                with self.store.connect() as c:
                    c.execute("DELETE FROM desktop_transfers WHERE id!='original'")
                p, _ = logos.policy(self.store, self.cfg); body = logos.plan(self.store, self.cfg, p, self.e)
                original = desktop.set_phase
                def change(store, token, planned, phase, **extra):
                    original(store, token, planned, phase, **extra)
                    if phase == 'writing':
                        if mutation == 'expiry':
                            self.cfg['desktop_delivery']['historical_logo_corrections']['expires_at'] = '2000-01-01T00:00:00+00:00'
                        elif mutation == 'master_switch':
                            self.cfg['automatic_upload_enabled'] = False
                        else:
                            self.dest.write_bytes(b'manual writing-phase bytes')
                with patch.object(desktop, 'set_phase', side_effect=change):
                    with self.assertRaises(ValueError): desktop.write_file(self.store, body)
                self.assertEqual(self.dest.read_bytes(), (self.out/'old.png').read_bytes() if mutation != 'bytes' else b'manual writing-phase bytes')
                self.cfg['automatic_upload_enabled'] = True

    def test_repeated_or_uncertain_transfer_never_retried(self):
        p, _ = logos.policy(self.store, self.cfg); body = logos.plan(self.store, self.cfg, p, self.e)
        with self.store.connect() as c:
            c.execute("UPDATE desktop_transfers SET status='needs_attention' WHERE id='original'")
        self.assertEqual(logos.run(self.store, self.cfg)['entries'][0]['status'], 'held')
        self.assertEqual(desktop.sha(self.dest), self.e['old']['sha256'])


if __name__ == '__main__': unittest.main()

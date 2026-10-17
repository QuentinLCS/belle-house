import copy
import fcntl
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path

from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import brand_logos
import state_patch as sp


def logo(path, ink, size=(40, 12)):
    path.parent.mkdir(parents=True, exist_ok=True)
    im = Image.new('RGBA', size, (0, 0, 0, 0))
    for x in range(4, size[0] - 4):
        for y in range(3, size[1] - 3):
            im.putpixel((x, y), (*ink, 255))
    im.save(path)
    return path


class BrandRegistryAdoptionTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(); self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name).resolve()
        (self.root / 'data/state').mkdir(parents=True)
        self.registry = self.root / 'data/state/brand-logos.json'
        self.registry.write_text(json.dumps({'schema_version': 1, 'revision': 'r1', 'sizing_revision': 'visible-ink-area-r1',
                                             'brands': [self.entry('acme', 'Acme', ['ACME'])]}, ensure_ascii=False, indent=2) + '\n')
        self.journal = self.root / 'data/state/state-patches.jsonl'

    def entry(self, bid, brand, aliases):
        folder = self.root / 'assets/brand-logos' / bid
        source = logo(folder / 'source.png', (20, 20, 20))
        variants = {name: {'path': str(logo(folder / f'{name}.png', ink).relative_to(self.root)),
                           'sha256': brand_logos.sha(folder / f'{name}.png'), 'size': [40, 12]}
                    for name, ink in (('black', (0, 0, 0)), ('white', (255, 255, 255)))}
        return {'id': bid, 'brand': brand, 'aliases': aliases, 'path': str(source.relative_to(self.root)),
                'source_sha256': brand_logos.sha(source), 'source_url': 'https://example.test/' + bid,
                'method': 'Official artwork unchanged', 'variants': variants,
                'qa': {'status': 'passed', 'variants': copy.deepcopy(variants), 'observations': 'Native and compact previews inspected.',
                       'checked_on': '2026-10-13'},
                'usage': 'Brand identification', 'checked_on': '2026-10-13', 'optical_scale': 1}

    def bvlgari(self):
        return self.entry('bvlgari', 'Bvlgari', ['BVLGARI', 'Bulgari'])

    def adopt(self, patch, **kwargs):
        kwargs.setdefault('expect_sha256', sp.sha(self.registry.read_bytes()))
        kwargs.setdefault('basis', 'Independently verified Bvlgari logo proposal')
        return sp.apply(self.registry, kwargs.pop('role', 'orchestrator'), patch, self.root, wait_seconds=0, **kwargs)

    def assert_rejected(self, patch, message=None, **kwargs):
        before = self.registry.read_bytes()
        with self.assertRaisesRegex(ValueError, message or ''):
            self.adopt(patch, **kwargs)
        self.assertEqual(self.registry.read_bytes(), before)
        self.assertFalse(self.journal.exists())
        self.assertFalse((self.root / 'data/state/state-patch-backups').exists())

    def test_root_appends_verified_entry_under_the_desktop_lock(self):
        before = self.registry.read_bytes(); legacy = json.loads(before)['brands'][0]
        self.assertEqual(sp.lock_path(sp.target_kind(self.registry, self.root), self.registry, self.root),
                         self.root / 'data/state/desktop-delivery.lock')
        with sp.desktop_transaction(self.root, wait_seconds=0) as lock:
            record = self.adopt({'add_brands': [self.bvlgari()], 'revision': 'r2-bvlgari'}, desktop_lock=lock)
            with (self.root / 'data/state/desktop-delivery.lock').open('a') as rival:
                with self.assertRaises(BlockingIOError):
                    fcntl.flock(rival, fcntl.LOCK_EX | fcntl.LOCK_NB)
        after = self.registry.read_bytes(); state = json.loads(after)
        self.assertEqual(state['brands'][0], legacy)
        self.assertEqual(state['revision'], 'r2-bvlgari')
        self.assertEqual([b['id'] for b in state['brands']], ['acme', 'bvlgari'])
        for name in ('Bvlgari', 'BVLGARI', 'Bulgari'):
            self.assertEqual(brand_logos.resolve(name, self.root)['id'], 'bvlgari')
        self.assertEqual(brand_logos.resolve('Acme', self.root)['id'], 'acme')
        rows = [json.loads(line) for line in self.journal.read_text().splitlines()]
        self.assertEqual([r['phase'] for r in rows], ['intent', 'applied'])
        for row in rows:
            self.assertEqual((row['before_sha256'], row['after_sha256']), (sp.sha(before), sp.sha(after)))
            self.assertEqual((row['operation'], row['brands_added']), ('add_brands', ['bvlgari']))
        backup = self.root / 'data/state/state-patch-backups/brand-logos.json' / (sp.sha(before)[:16] + '.json')
        self.assertEqual(backup.read_bytes(), before)

    def test_waits_for_the_worker_and_rejects_a_foreign_lock_handle(self):
        patch = {'add_brands': [self.bvlgari()], 'revision': 'r2'}
        with (self.root / 'data/state/desktop-delivery.lock').open('a') as worker:
            fcntl.flock(worker, fcntl.LOCK_EX)
            self.assert_rejected(patch, 'stayed locked')
        with (self.root / 'data/state/other.lock').open('a') as foreign:
            self.assert_rejected(patch, 'Wrong desktop transaction lock', desktop_lock=foreign)

    def test_only_root_with_exact_expected_hash(self):
        patch = {'add_brands': [self.bvlgari()], 'revision': 'r2'}
        for role in (*sp.OWNERSHIP, 'unknown'):
            with self.subTest(role=role):
                self.assert_rejected(patch, 'Only the orchestrator', role=role)
        self.assert_rejected(patch, 'expected SHA-256', expect_sha256=None)
        self.assert_rejected(patch, 'changed since', expect_sha256='0' * 64)
        self.assert_rejected(patch, 'basis', basis=' ')

    def test_exact_target_only(self):
        other = self.root / 'data/state/brand-logos-copy.json'; other.write_bytes(self.registry.read_bytes())
        with self.assertRaisesRegex(ValueError, 'patchable'):
            sp.apply(other, 'orchestrator', {'add_brands': [self.bvlgari()], 'revision': 'r2'}, self.root,
                     expect_sha256=sp.sha(other.read_bytes()), basis='Wrong target')
        real = self.root / 'data/state/real-brand-logos.json'; os.replace(self.registry, real)
        self.registry.symlink_to(real)
        with self.assertRaisesRegex(ValueError, 'symlink'):
            sp.apply(self.registry, 'orchestrator', {'add_brands': [self.bvlgari()], 'revision': 'r2'}, self.root,
                     expect_sha256=sp.sha(real.read_bytes()), basis='Symlinked target')
        self.registry.unlink()
        with self.assertRaisesRegex(ValueError, 'must already exist'):
            sp.apply(self.registry, 'orchestrator', {'add_brands': [self.bvlgari()], 'revision': 'r2'}, self.root,
                     expect_sha256='0' * 64, basis='Missing registry')
        self.assertFalse(self.registry.exists())

    def test_malformed_or_mixed_patches(self):
        entry = self.bvlgari()
        for patch in ({'add_brands': [entry]}, {'add_brands': [entry], 'revision': 'r2', 'set': {'x': 1}},
                      {'set': {'brands': []}}, {'assets': [{'id': 'x'}]}, {'replace_document': {}},
                      {'add_brands': [], 'revision': 'r2'}, {'add_brands': [entry, 'x'], 'revision': 'r2'},
                      {'add_brands': [entry], 'revision': ' '}, [entry]):
            with self.subTest(patch=str(patch)[:60]):
                self.assert_rejected(patch)
        self.assert_rejected({'add_brands': [entry], 'revision': 'r1'}, 'new registry revision')
        self.assert_rejected({'add_brands': [{**entry, 'endorsed': True}], 'revision': 'r2'}, 'unsupported fields')
        self.assert_rejected({'add_brands': [{k: v for k, v in entry.items() if k != 'usage'}], 'revision': 'r2'}, 'missing')

    def test_identity_collisions(self):
        self.assert_rejected({'add_brands': [self.entry('acme', 'Other', [])], 'revision': 'r2'}, 'Duplicate brand-logo id')
        self.assert_rejected({'add_brands': [self.entry('bvlgari', 'Bvlgari', ['A.C.M.E'])], 'revision': 'r2'}, 'ambiguous')
        self.assert_rejected({'add_brands': [self.bvlgari(), self.entry('bulgari', 'Bulgari', [])], 'revision': 'r2'}, 'ambiguous')
        self.assert_rejected({'add_brands': [self.entry('bvlgari', 'Bvlgari', ['', 'Bulgari'])], 'revision': 'r2'}, 'non-empty')
        self.assert_rejected({'add_brands': [self.entry('bvlgari', '***', [])], 'revision': 'r2'}, 'non-empty')

    def test_paths_are_confined_to_brand_logo_assets(self):
        outside = logo(self.root / 'outside/black.png', (0, 0, 0))
        entry = self.bvlgari(); folder = self.root / 'assets/brand-logos/bvlgari'
        cases = {'absolute': str(outside), 'escape': 'assets/brand-logos/../../outside/black.png',
                 'other_tree': 'outside/black.png'}
        for name, path in cases.items():
            bad = copy.deepcopy(entry); bad['variants']['black']['path'] = path; bad['qa']['variants'] = copy.deepcopy(bad['variants'])
            with self.subTest(name):
                self.assert_rejected({'add_brands': [bad], 'revision': 'r2'}, 'under assets/brand-logos')
        link = folder / 'linked.png'; link.symlink_to(outside)
        bad = copy.deepcopy(entry); bad['variants']['black'].update(path=str(link.relative_to(self.root)), sha256=brand_logos.sha(outside))
        bad['qa']['variants'] = copy.deepcopy(bad['variants'])
        self.assert_rejected({'add_brands': [bad], 'revision': 'r2'}, 'symlink')
        (self.root / 'assets/brand-logos/linked-dir').symlink_to(self.root / 'outside')
        bad['variants']['black']['path'] = 'assets/brand-logos/linked-dir/black.png'; bad['qa']['variants'] = copy.deepcopy(bad['variants'])
        self.assert_rejected({'add_brands': [bad], 'revision': 'r2'}, 'symlink')
        bad = copy.deepcopy(entry); bad['path'] = 'assets/brand-logos/bvlgari/missing.svg'
        self.assert_rejected({'add_brands': [bad], 'revision': 'r2'}, 'missing or outside')

    def test_changed_source_or_variant_bytes(self):
        entry = self.bvlgari(); folder = self.root / 'assets/brand-logos/bvlgari'
        logo(folder / 'source.png', (90, 90, 90))
        self.assert_rejected({'add_brands': [entry], 'revision': 'r2'}, 'source artwork')
        entry = self.bvlgari(); logo(folder / 'white.png', (250, 250, 250))
        self.assert_rejected({'add_brands': [entry], 'revision': 'r2'}, 'white variant does not match')
        # A changed legacy file also holds adoption rather than rewriting the old record.
        entry = self.bvlgari(); logo(self.root / 'assets/brand-logos/acme/black.png', (10, 10, 10))
        self.assert_rejected({'add_brands': [entry], 'revision': 'r2'}, 'acme black variant does not match')

    def test_qa_and_native_metadata_must_be_truthful(self):
        entry = self.bvlgari()
        stale = copy.deepcopy(entry); stale['qa']['variants']['black']['sha256'] = '1' * 64
        failed = copy.deepcopy(entry); failed['qa']['status'] = 'pending'
        empty = copy.deepcopy(entry); empty['qa']['observations'] = '  '
        for bad in (stale, failed):
            self.assert_rejected({'add_brands': [bad], 'revision': 'r2'}, 'passed visual QA')
        self.assert_rejected({'add_brands': [empty], 'revision': 'r2'}, 'observations')
        missing = copy.deepcopy(entry); del missing['variants']['white']; missing['qa']['variants'] = copy.deepcopy(missing['variants'])
        self.assert_rejected({'add_brands': [missing], 'revision': 'r2'}, 'black and white')
        size = copy.deepcopy(entry); size['variants']['black']['size'] = [80, 24]; size['qa']['variants'] = copy.deepcopy(size['variants'])
        self.assert_rejected({'add_brands': [size], 'revision': 'r2'}, 'size metadata')
        opaque = self.root / 'assets/brand-logos/bvlgari/white.png'
        Image.new('RGB', (40, 12), (255, 255, 255)).save(opaque)
        flat = copy.deepcopy(entry); flat['variants']['white']['sha256'] = brand_logos.sha(opaque); flat['qa']['variants'] = copy.deepcopy(flat['variants'])
        self.assert_rejected({'add_brands': [flat], 'revision': 'r2'}, 'transparent PNG')


if __name__ == '__main__':
    unittest.main()

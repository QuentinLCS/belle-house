"""source-product-carousel-r1 verify_identity: a pinned factual review that later gained only motion_brief/assets.

The exact pin decides first, unchanged. Only on a hash mismatch of data/state/reviews/<job>.json may the single
root-installed preimage data/state/retained-review-preimages/<pinned sha256>.json vouch for the pin, and only when
the live review equals it outside the top-level motion_brief and assets keys. Any other drift, a missing, tampered
or symlinked preimage, a backup or output copy, or a non-review path still refuses. Throwaway roots only; the
resolver writes nothing. The ReplayTests class needs PIL (the shared Env fixture) and is skipped without it.
"""
import hashlib
import json
import os
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / 'scripts'))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import source_carousel as sc
import state_patch

JOB = '2026-10-25-morning'
REVIEW_REL = f'data/state/reviews/{JOB}.json'
RETAINED = 'data/state/retained-review-preimages'  # root-installed, keyed by the full pinned sha256


def sha(data):
    return hashlib.sha256(data).hexdigest()


def dumps(value):
    return json.dumps(value, indent=2, ensure_ascii=False).encode()


class Root(unittest.TestCase):
    PRODUCT = 'Testbrand Alpha Blossom & Honey'
    ALIASES = []
    DECLARED = 'Testbrand'

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()
        (self.root / 'data/state/reviews').mkdir(parents=True)
        self.originals = []
        for k in range(2):
            p = self.root / f'assets/products/alpha/view-{k}.png'
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_bytes(b'authentic-original-%d' % k)
            self.originals.append({'path': str(p.relative_to(self.root)), 'sha256': sha(p.read_bytes())})
        (self.root / 'data/state/brand-logos.json').write_text(json.dumps({'brands': [
            {'id': 'testbrand', 'brand': 'TESTBRAND', 'aliases': list(self.ALIASES), 'qa': {'status': 'passed'}}]}))
        self.pinned = {'product_name': self.PRODUCT, 'concentration': 'Cologne', 'size': '100ml',
                       'reference_path': 'assets/products/alpha/view-0.png', 'identity_note': 'exact bottle',
                       'bottle_references': {'views': [dict(o, view=f'v{k}') for k, o in enumerate(self.originals)]},
                       'scent_assessment': {'notes': [{'id': 'n1', 'name': 'nectarine'}, {'id': 'n2', 'name': 'honey'}]},
                       'product_type': 'perfume', 'photo_set_revision': 'five-photos-r1', 'flag': True,
                       'assets': [{'id': 'hero-square', 'path': 'outputs/x/hero.png'}]}
        self.pinned_bytes = dumps(self.pinned)
        self.review = self.root / REVIEW_REL
        self.review.write_bytes(self.pinned_bytes)
        self.item = {'id': 'alpha', 'section': None, 'sheet_name': None, 'brand': self.DECLARED,
                     'identity': {'brand': self.DECLARED, 'product_name': self.PRODUCT, 'concentration': 'Cologne',
                                  'size': '100 ml', 'review': {'path': REVIEW_REL, 'sha256': sha(self.pinned_bytes)},
                                  'originals': [dict(o) for o in self.originals]}}
        self.baseline = sc.verify_identity(self.root, self.item)

    # helpers
    def retained(self, digest=None):
        return self.root / RETAINED / ((digest or sha(self.pinned_bytes)) + '.json')

    def install(self, data=None, digest=None):
        p = self.retained(digest)
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(self.pinned_bytes if data is None else data)
        return p

    def live(self, change):
        value = json.loads(self.pinned_bytes)
        change(value)
        self.review.write_bytes(dumps(value))

    def files(self):
        return {str(p): (p.is_symlink(), sha(p.read_bytes()) if p.is_file() and not p.is_symlink() else None)
                for p in sorted(self.root.rglob('*'))}

    def refused(self, regex=None):
        with self.assertRaisesRegex(ValueError, regex or 'factual review alpha'):
            sc.verify_identity(self.root, self.item)


class ExactPinTests(Root):
    def test_exact_pin_needs_no_retained_store(self):
        self.assertEqual(getattr(sc, 'RETAINED_REVIEWS', None), RETAINED)
        self.assertFalse((self.root / RETAINED).exists())
        self.assertEqual(self.baseline, {'review': self.item['identity']['review'], 'originals': self.originals,
                                         'brand_basis': 'review_product_name_prefix', 'subtitle': None})
        self.install(b'{"unrelated": true}')  # an installed preimage never overrides an exact pin
        self.assertEqual(sc.verify_identity(self.root, self.item), self.baseline)

    def test_today_refusals_without_a_preimage(self):
        before = self.files()
        for name, data in (('appended space', self.pinned_bytes + b' '), ('motion_brief only',
                           dumps({**self.pinned, 'motion_brief': {'revision': 'x'}}))):
            with self.subTest(name):
                self.review.write_bytes(data)
                self.refused('factual review alpha missing or changed')
        self.review.unlink()
        self.refused('factual review alpha missing or changed')
        self.review.write_bytes(self.pinned_bytes)
        self.assertEqual(self.files(), before)


class MetadataOnlyTests(Root):
    def test_motion_brief_and_assets_changes_resolve_to_the_original_identity(self):
        self.install()
        cases = {
            'add motion_brief': lambda v: v.update(motion_brief={'revision': 'motion-r3', 'shots': [1, 2]}),
            'add video assets': lambda v: v['assets'].extend({'id': f'video-{k}'} for k in range(4)),
            'both, as root did': lambda v: (v.update(motion_brief={'r': 1}), v['assets'].append({'id': 'video'})),
            'remove assets': lambda v: v.pop('assets'),
            'assets becomes another type': lambda v: v.update(assets={'replaced': True}),
        }
        for name, change in cases.items():
            with self.subTest(name):
                self.live(change)
                before = self.files()
                self.assertEqual(sc.verify_identity(self.root, self.item), self.baseline)
                self.assertEqual(sc.member_status(self.root, {'items': [self.item]}, {'item_ids': ['alpha']}),
                                 ('runnable', None))
                self.assertEqual(self.files(), before)

    def test_pinned_motion_brief_removed_live(self):
        self.pinned = {**self.pinned, 'motion_brief': {'revision': 'old'}}
        self.pinned_bytes = dumps(self.pinned)
        self.review.write_bytes(self.pinned_bytes)
        self.item['identity']['review']['sha256'] = sha(self.pinned_bytes)
        baseline = sc.verify_identity(self.root, self.item)
        self.install()
        self.live(lambda v: v.pop('motion_brief'))
        self.assertEqual(sc.verify_identity(self.root, self.item), baseline)


class FactualDriftTests(Root):
    def test_every_other_change_refuses(self):
        self.install()
        cases = {
            'product name': lambda v: v.update(product_name=self.PRODUCT + ' Intense'),
            'size': lambda v: v.update(size='50ml'),
            'concentration': lambda v: v.update(concentration='Eau de Parfum'),
            'subtitle added': lambda v: v.update(subtitle='Night Edition'),
            'brand added': lambda v: v.update(brand='Testbrand'),
            'product type': lambda v: v.update(product_type='handbag'),
            'operational marker': lambda v: v.update(photo_set_revision='five-photos-r2'),
            'True becomes 1': lambda v: v.update(flag=1),
            'new unknown key': lambda v: v.update(celebrity_assessment={}),
            'identity note': lambda v: v.update(identity_note='other bottle'),
            'note changed': lambda v: v['scent_assessment']['notes'][1].update(name='acacia honey'),
            'reference order': lambda v: v['bottle_references']['views'].reverse(),
            'reference hash': lambda v: v['bottle_references']['views'][1].update(sha256='f' * 64),
            'nested assets key elsewhere': lambda v: v['scent_assessment'].update(assets=[]),
            'metadata plus factual': lambda v: v.update(motion_brief={}, size='50ml'),
        }
        for name, change in cases.items():
            with self.subTest(name):
                self.live(change)
                self.refused('factual review alpha')

    def test_duplicate_keys_refused_in_live_review_and_preimage(self):
        self.install()
        body = self.pinned_bytes.decode()
        self.review.write_bytes(('{"motion_brief": {}, "motion_brief": {},' + body[1:]).encode())
        self.refused('duplicate key')
        # A preimage whose own bytes repeat a key is refused even though its hash is the pin.
        dup = ('{"product_name": "Elsewhere",' + body[1:]).encode()
        self.pinned_bytes = dup
        self.item['identity']['review']['sha256'] = sha(dup)
        self.install(dup)
        self.live(lambda v: v.update(motion_brief={}))
        self.refused('duplicate key')


class PreimageStoreTests(Root):
    def setUp(self):
        super().setUp()
        self.live(lambda v: v.update(motion_brief={'revision': 'motion-r3'}))

    def test_missing_tampered_or_misnamed_preimage_refused(self):
        self.refused('missing or changed')
        p = self.install(self.pinned_bytes + b' ')
        self.refused('retained factual review preimage')
        p.unlink()
        self.install(digest='e' * 64)  # exact bytes under another name are never searched for
        self.refused('missing or changed')

    def test_backup_and_output_copies_are_ignored(self):
        for rel in (f'data/state/state-patch-backups/{JOB}.json/{sha(self.pinned_bytes)[:16]}.json',
                    'outputs/preflight/recovered-factual-review.json',
                    f'data/state/retained-review-preimages/{JOB}.json'):
            p = self.root / rel
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_bytes(self.pinned_bytes)
        self.refused('missing or changed')

    def test_symlinked_leaf_or_parent_refused(self):
        genuine = self.root / 'elsewhere/preimage.json'
        genuine.parent.mkdir()
        genuine.write_bytes(self.pinned_bytes)
        leaf = self.retained()
        leaf.parent.mkdir(parents=True)
        leaf.symlink_to(genuine)
        self.refused('retained factual review preimage')
        leaf.unlink()
        leaf.parent.rmdir()
        store = self.root / 'elsewhere/store'
        store.mkdir()
        (store / leaf.name).write_bytes(self.pinned_bytes)
        leaf.parent.symlink_to(store, target_is_directory=True)
        self.refused('retained factual review preimage')

    def test_symlinked_live_review_or_reviews_dir_refused(self):
        self.install()
        sc.verify_identity(self.root, self.item)
        moved = self.root / 'elsewhere/review.json'
        moved.parent.mkdir()
        shutil.move(self.review, moved)
        self.review.symlink_to(moved)
        self.refused('factual review alpha')
        self.review.unlink()
        reviews = self.review.parent
        shutil.move(reviews, self.root / 'elsewhere/reviews')
        shutil.move(moved, self.root / 'elsewhere/reviews' / self.review.name)
        reviews.symlink_to(self.root / 'elsewhere/reviews', target_is_directory=True)
        self.refused('factual review alpha')

    def test_only_a_direct_review_path_may_resolve(self):
        self.install()
        for rel in (f'data/state/reviews/nested/{JOB}.json', f'outputs/data/state/reviews/{JOB}.json',
                    f'data/state/{JOB}.json'):
            with self.subTest(rel):
                p = self.root / rel
                p.parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(self.review, p)
                self.item['identity']['review']['path'] = rel
                self.refused('factual review alpha missing or changed')
        self.item['identity']['review']['path'] = 'data/state/reviews/../reviews/' + JOB + '.json'
        self.refused('needs an exact pin')


class AliasTests(Root):
    """The brand alias fix is unchanged: a registered alias prefix still decides the brand of a resolved review."""
    PRODUCT = 'TB Maison Alpha Blossom & Honey'
    ALIASES = ['TB Maison']

    def test_alias_prefix_resolves_after_metadata_change(self):
        self.assertEqual(self.baseline['brand_basis'], 'review_product_name_prefix')
        self.install()
        self.live(lambda v: v.update(motion_brief={}))
        self.assertEqual(sc.verify_identity(self.root, self.item), self.baseline)
        registry = self.root / 'data/state/brand-logos.json'
        d = json.loads(registry.read_text())
        d['brands'][0]['aliases'] = []
        registry.write_text(json.dumps(d))
        self.refused('identity_brand_unsupported')


class RetentionTests(Root):
    def test_backup_pruning_keeps_the_retained_store(self):
        kept = self.install()
        folder = self.root / f'data/state/state-patch-backups/{JOB}.json'
        folder.mkdir(parents=True)
        rows, before = [], self.pinned_bytes
        for k in range(4):
            after = dumps({**self.pinned, 'motion_brief': {'k': k}})
            (folder / (sha(before)[:16] + '.json')).write_bytes(before)
            rows.append({'file': REVIEW_REL, 'before_sha256': sha(before), 'after_sha256': sha(after),
                         'at': f'2026-10-14T0{k}:00:00+07:00', 'phase': 'applied'})
            before = after
        self.review.write_bytes(before)
        (self.root / 'data/state/state-patches.jsonl').write_text(''.join(json.dumps(r) + '\n' for r in rows))
        self.assertEqual(state_patch.prune_backups(self.root, keep=2)['removed_files'], 2)
        self.assertFalse((folder / (sha(self.pinned_bytes)[:16] + '.json')).exists())  # the backup is gone...
        self.assertEqual(kept.read_bytes(), self.pinned_bytes)  # ...the retained preimage is not
        self.assertEqual(sc.verify_identity(self.root, self.item), self.baseline)


try:
    import PIL  # noqa: F401
    import test_source_carousel as base
except ImportError:  # the shared Env fixture renders real images
    base = None


@unittest.skipIf(base is None, 'PIL unavailable: the immutable request/chain/member replay needs the Env fixture')
class ReplayTests(base.Env if base else unittest.TestCase):
    """Immutable requests, chains, receipts and members replay unchanged after a metadata-only review update."""

    def test_metadata_update_replays_every_existing_request(self):
        review = self.reviews['alpha']
        old = review.read_bytes()
        before = {mid: (sc.verify_member(self.root, base.JOB, self.members[mid]),
                        sc.preflight_dispatch(self.root, self.requests[mid]['path'])) for mid in base.BUILT}
        review.write_bytes(json.dumps({**json.loads(old), 'motion_brief': {'r': 1}, 'assets': [{'id': 'v'}]}).encode())
        for mid in ('witch',):
            with self.assertRaises(ValueError):
                sc.verify_member(self.root, base.JOB, self.members[mid])
        store = self.root / RETAINED
        store.mkdir(parents=True)
        (store / (sha(old) + '.json')).write_bytes(old)
        for mid in base.BUILT:
            with self.subTest(mid):
                after = (sc.verify_member(self.root, base.JOB, self.members[mid]),
                         sc.preflight_dispatch(self.root, self.requests[mid]['path']))
                self.assertEqual(after, before[mid])
        review.write_bytes(json.dumps({**json.loads(old), 'size': '100 ml'}).encode())
        with self.assertRaises(ValueError):
            sc.verify_member(self.root, base.JOB, self.members['witch'])


if __name__ == '__main__':
    unittest.main()

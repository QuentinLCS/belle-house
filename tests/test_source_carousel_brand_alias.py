"""source-product-carousel-r1 verify_member: declared item brands resolve through brand_logos.resolve.

A sheet spelling (e.g. "Kayali") renders through the registry's one canonical entry ("KAYALI"); the receipt
records that canonical entry. verify_member must compare the ordered registry-resolved (id, brand) entries,
never an arbitrary casefold of the raw strings. Every other check (receipt pin, verify_receipt, counts, order,
source identity) still refuses. Throwaway roots only; no model, provider, network, Drive or state write.
"""
import hashlib
import json
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_source_carousel as base  # fixture module; only Env and helpers are used below

import brand_logos
import first_try_delivery as first
import source_carousel as sc

JOB = base.JOB


class AliasEnv(base.Env):
    CANONICAL = 'TESTBRAND'  # registry canonical spelling, like KAYALI
    ALIASES = []
    DECLARED = 'Testbrand'   # sheet/binding spelling, like Kayali

    def registry(self, change):
        path = self.root / 'data/state/brand-logos.json'
        d = json.loads(path.read_text())
        change(d)
        path.write_text(json.dumps(d))

    def make_binding(self):
        def canonical(d):
            entry = next(b for b in d['brands'] if b['id'] == 'testbrand')
            entry['brand'], entry['aliases'] = self.CANONICAL, list(self.ALIASES)
        self.registry(canonical)
        for ident in self.identities.values():
            if ident and ident['brand'] == 'Testbrand':
                ident['brand'] = self.DECLARED
        binding = base.Env.make_binding(self)
        for item in binding['items']:
            if item['brand'] == 'Testbrand':
                item['brand'] = self.DECLARED
        return binding

    def files(self):
        return {str(p): hashlib.sha256(p.read_bytes()).hexdigest()
                for p in sorted(self.root.rglob('*')) if p.is_file() and p.suffix != '.sqlite3'}

    def receipt(self, mid):
        return json.loads((self.root / self.receipts[mid]['path']).read_text())

    def forged(self, mid, brands):
        """The exact receipt with only logos.brands replaced, re-pinned so every earlier check still passes."""
        r = self.receipt(mid)
        r['logos']['brands'] = brands
        path = self.root / self.receipts[mid]['path'].replace('render-receipt.json', 'forged-receipt.json')
        path.write_bytes(sc.canonical(r))
        member = json.loads(json.dumps(self.members[mid]))
        member['source_carousel']['render_receipt'] = {'path': str(path.relative_to(self.root)), 'sha256': sc.sha_file(path)}
        return member

    def logo_for(self, bid, variant):
        entry = next(b for b in brand_logos.load(self.root)['brands'] if b['id'] == bid)
        v = entry['variants'][variant]
        return {'id': bid, 'brand': entry['brand'], 'sha256': v['sha256'], 'path': v['path'], 'variant': variant}


class CaseVariantTests(AliasEnv):
    """Kayali (sheet) vs KAYALI (registry canonical): same entry, different exact spelling."""

    def test_receipt_records_registry_canonical(self):
        self.assertEqual([(b['id'], b['brand']) for b in self.receipt('witch')['logos']['brands']],
                         [('testbrand', 'TESTBRAND')])
        self.assertEqual(next(x for x in self.binding['items'] if x['id'] == 'alpha')['brand'], 'Testbrand')

    def test_alias_accepts_the_same_exact_receipt_and_writes_nothing(self):
        before, binding = self.files(), sc.digest(self.binding)
        for mid in base.BUILT:
            with self.subTest(mid):
                self.assertEqual(sc.verify_member(self.root, JOB, self.members[mid])['member_id'], mid)
        self.assertEqual(len(first.validate_manifest(self.store, self.manifest)['members']), 3)
        self.assertTrue(first.recheck_before_write(self.store, self.body('witch')))
        self.assertEqual(self.files(), before)
        self.assertEqual(sc.digest(self.binding), binding)
        self.assertEqual(sc.digest(json.loads((self.root / 'config/workflow.json').read_text())
                                   ['production_scope']['carousels'][JOB]), binding)

    def test_wrong_brand_with_valid_receipt_refused(self):
        variant = self.receipt('witch')['logos']['brands'][0]['variant']
        foreign = {**self.receipt('witch')['logos']['brands'][0], **self.logo_for('otherbrand', variant)}
        brand_logos.verify_receipt(foreign, self.root)  # its own receipt and hash are genuine
        with self.assertRaisesRegex(ValueError, 'rendered brand logos differ'):
            sc.verify_member(self.root, JOB, self.forged('witch', [foreign]))

    def test_declared_spelling_in_receipt_is_not_casefolded_into_a_match(self):
        logo = {**self.receipt('witch')['logos']['brands'][0], 'brand': 'Testbrand'}
        brand_logos.verify_receipt(logo, self.root)  # resolves, so only the canonical comparison can refuse it
        with self.assertRaisesRegex(ValueError, 'rendered brand logos differ'):
            sc.verify_member(self.root, JOB, self.forged('witch', [logo]))

    def test_wrong_count_refused(self):
        logo = self.receipt('witch')['logos']['brands'][0]
        for name, brands in (('none', []), ('duplicated', [logo, logo]),
                             ('extra item', [logo, {**logo, **self.logo_for('otherbrand', logo['variant'])}])):
            with self.subTest(name), self.assertRaisesRegex(ValueError, 'rendered brand logos differ'):
                sc.verify_member(self.root, JOB, self.forged('witch', brands))
        with self.assertRaisesRegex(ValueError, 'rendered brand logos differ'):  # a product-free cover gains a logo
            sc.verify_member(self.root, JOB, self.forged('cover', [logo]))

    def test_order_is_exact_item_order(self):
        items = {x['id']: x for x in self.binding['items']}
        expected = sc.expected_brand_logos(self.root, [items['alpha'], items['beta']])
        self.assertEqual(expected, [('testbrand', 'TESTBRAND'), ('otherbrand', 'Otherbrand')])
        self.assertEqual(sc.expected_brand_logos(self.root, [items['beta'], items['alpha']]), expected[::-1])
        self.assertNotEqual(expected[::-1], expected)

    def test_missing_registry_entry_refused(self):
        def rename(d):
            next(b for b in d['brands'] if b['id'] == 'testbrand')['brand'] = 'Elsewhere'
        self.registry(rename)
        with self.assertRaisesRegex(ValueError, 'no single verified registry entry'):
            sc.verify_member(self.root, JOB, self.members['witch'])

    def test_ambiguous_registry_alias_refused(self):
        def duplicate(d):
            twin = json.loads(json.dumps(next(b for b in d['brands'] if b['id'] == 'testbrand')))
            twin.update(id='testbrand-twin', brand='Twinbrand', aliases=['Testbrand'])
            d['brands'].append(twin)
        self.registry(duplicate)
        with self.assertRaisesRegex(ValueError, 'no single verified registry entry'):
            sc.verify_member(self.root, JOB, self.members['witch'])

    def test_changed_receipt_or_logo_pin_refused(self):
        logo = self.receipt('witch')['logos']['brands'][0]
        other = 'white' if logo['variant'] == 'black' else 'black'
        for name, forged in (('hash', {**logo, 'sha256': 'f' * 64}),
                             ('path', {**logo, 'path': self.logo_for('testbrand', other)['path']}),
                             ('id', {**logo, 'id': 'otherbrand'})):
            with self.subTest(name), self.assertRaises(ValueError):
                sc.verify_member(self.root, JOB, self.forged('witch', [forged]))
        self.edit(self.receipts['witch']['path'], b' ')
        with self.assertRaisesRegex(ValueError, 'render receipt missing or changed'):
            sc.verify_member(self.root, JOB, self.members['witch'])

    def test_changed_logo_library_or_source_identity_refused(self):
        entry = next(b for b in brand_logos.load(self.root)['brands'] if b['id'] == 'testbrand')
        snapshot = self.files()
        for name, change in (('logo variant bytes', lambda: self.edit(entry['variants']['black']['path'])),
                             ('factual review bytes', lambda: self.edit(self.identities['alpha']['review']['path'], b' ')),
                             ('authentic original', lambda: self.edit(self.identities['alpha']['originals'][0]['path']))):
            with self.subTest(name):
                saved = {p: Path(p).read_bytes() for p in snapshot}
                change()
                with self.assertRaises(ValueError):
                    sc.verify_member(self.root, JOB, self.members['witch'])
                for p, data in saved.items():
                    Path(p).write_bytes(data)
        sc.verify_member(self.root, JOB, self.members['witch'])


class DeclaredAliasTests(AliasEnv):
    """A sheet spelling that is a declared registry alias, not a case variant."""
    ALIASES = ['Testbrand Maison']
    DECLARED = 'Testbrand Maison'

    def test_declared_alias_accepted(self):
        before = self.files()
        self.assertEqual([(b['id'], b['brand']) for b in self.receipt('witch')['logos']['brands']],
                         [('testbrand', 'TESTBRAND')])
        self.assertEqual(sc.verify_member(self.root, JOB, self.members['witch'])['member_id'], 'witch')
        self.assertEqual(self.files(), before)

    def test_removed_alias_refused(self):
        self.registry(lambda d: next(b for b in d['brands'] if b['id'] == 'testbrand').update(aliases=[]))
        with self.assertRaises(ValueError):
            sc.verify_member(self.root, JOB, self.members['witch'])


if __name__ == '__main__':
    unittest.main()

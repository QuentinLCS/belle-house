"""AGENTS r137: the approved focus-alone replacement of a group-revision job keeps the shared model label only under
its exact adopted variant-group-revision receipt. Fixtures live in temporary roots; no live receipt is read."""
import copy, hashlib, json, sys, tempfile, unittest
from pathlib import Path
from unittest import mock
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import first_try_delivery
import variant_group as vg
from first_try_delivery import _check_source_binding

JOB = '2026-10-24-midday'
SHA = 'a' * 64
PIN = {'path': 'assets/x.jpg', 'sha256': SHA, 'origin': 'https://example.com/x', 'observation': 'Inspected variant listing with every colour.'}
BINDING = {'job': JOB, 'source_row': 115, 'brief_revision': 'br1', 'source_sha256': 'abc', 'source_file_id': 'f1'}
CFG = {'source_file_id': 'f1'}
LABEL, NAME = 'Jacquemus Le Chiquito Mini', 'Jacquemus Le Chiquito Mini, black'


def ident(color, variant, brand='Jacquemus', model='Le Chiquito (signature mini)'):
    facts = {'brand': brand, 'model': model, 'variant': variant, 'size': 'Mini', 'material': 'Leather', 'color': color, 'hardware': 'Gold-tone'}
    return {'product_type': 'handbag', 'identity': {k: {'value': v, 'reference_ids': ['r']} for k, v in facts.items()}}


BLACK, PINK, LILAC = ident('Black', 'Black/Grizzly'), ident('Pink', 'Pink P00704871'), ident('Lilac', 'Lilac')


def group(roles, variants):
    return {'revision': 'variant-group-r1', 'availability': {'basis': 'brand_verified', 'source': PIN, 'stock_check': PIN},
            'grouped_roles': roles, 'focus': 'black', 'variants': [{'id': i, 'identity': copy.deepcopy(v)} for i, v in variants]}


ORIGINAL = group(['studio_alt', 'studio_fifth'], [('black', BLACK), ('pink', PINK), ('lilac', LILAC)])
REVISED = group(['studio_alt'], [('black', BLACK), ('pink', PINK)])


def contract(role='studio_fifth', product=LABEL, identity=BLACK, g=REVISED, job=JOB):
    return {'job': job, 'role': role, 'product': product, 'product_type': 'handbag', 'handbag_identity': copy.deepcopy(identity),
            'source_schedule_binding': {**BINDING, 'job': job}, 'variant_group': copy.deepcopy(g)}


def job_record(name=NAME, identity=BLACK, job=JOB, row=115):
    return {'id': job, 'product_type': 'handbag', 'source_row': row, 'brief_revision': 'br1', 'source_sha256': 'abc',
            'evidence': {'product_name': name, 'product_type': 'handbag', 'handbag_identity': copy.deepcopy(identity)}}


def sha(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


class Store:
    def __init__(self, root):
        self.root = root


class Fixture(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name).resolve()
        self.dir = self.root / 'outputs/authoring/contracts' / JOB
        self.dir.mkdir(parents=True)
        self.contracts = {r: contract(r, product=LABEL) for r in ('studio_alt', 'studio_fifth')}
        for r, c in self.contracts.items():
            (self.dir / f'{r}.json').write_text(json.dumps(c))
        self.write_receipt()

    def tearDown(self):
        self.tmp.cleanup()

    def rel(self, p):
        return str(Path(p).relative_to(self.root))

    def receipt_body(self, job=JOB):
        return {'schema': vg.GROUP_REVISION_SCHEMA, 'revision': vg.GROUP_REVISION, 'job': job, 'exact_user_reply': 'go',
                'basis': 'Quentin approved fewer bag variants for the replacement sets.', 'effective_from': '2026-10-15',
                'original_group_sha256': vg._canonical_sha(ORIGINAL), 'new_group_sha256': vg._canonical_sha(REVISED),
                'focus': 'black', 'availability_sha256': vg._canonical_sha(REVISED['availability']),
                'variant_identity_sha256': {v['id']: vg._canonical_sha(v['identity']) for v in REVISED['variants']},
                'contracts': [{'role': r, 'path': self.rel(self.dir / f'{r}.json'), 'content_sha256': vg.content_sha(c)}
                              for r, c in self.contracts.items()]}

    def write_receipt(self, body=None, job=JOB, raw=None):
        path = self.root / vg.revision_receipt_path(job)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(raw if raw is not None else json.dumps(body or self.receipt_body(job)))
        return path

    def check(self, c=None, role=None, j=None, path=None, store='default', cfg=CFG):
        c = c or copy.deepcopy(self.contracts['studio_fifth'])
        chain = {'contract': c, 'role': role or c['role'],
                 'contract_path': path if path is not None else self.rel(self.dir / f'{c["role"]}.json')}
        return _check_source_binding(Store(self.root) if store == 'default' else store, j or job_record(), chain, cfg)

    def rejects(self, *args, pattern='differs', **kw):
        with self.assertRaisesRegex(ValueError, pattern):
            self.check(*args, **kw)


class RevisionFocusLabel(Fixture):
    def test_listed_focus_source_contract_accepts_shared_label(self):
        self.assertIsNone(self.check())

    def test_revised_grouped_role_still_accepts_without_the_receipt(self):
        (self.root / vg.revision_receipt_path(JOB)).unlink()
        self.assertIsNone(self.check(copy.deepcopy(self.contracts['studio_alt'])))

    def test_full_name_focus_needs_no_receipt(self):
        (self.root / vg.revision_receipt_path(JOB)).unlink()
        self.assertIsNone(self.check(contract(product=NAME)))

    def test_missing_receipt_rejects(self):
        (self.root / vg.revision_receipt_path(JOB)).unlink()
        self.rejects()

    def test_malformed_receipt_rejects_with_detail(self):
        for raw in ('{not json', '[]', json.dumps({**self.receipt_body(), 'extra': 1}),
                    json.dumps({k: v for k, v in self.receipt_body().items() if k != 'basis'}),
                    json.dumps({**self.receipt_body(), 'schema': 'variant-group-revision-receipt-r0'})):
            self.write_receipt(raw=raw)
            self.rejects(pattern='receipt rejected')

    def test_stale_receipt_rejects(self):
        body = self.receipt_body()
        for mutate in (lambda b: b.update(new_group_sha256='0' * 64),
                       lambda b: b.update(focus='pink'),
                       lambda b: b.update(availability_sha256='0' * 64),
                       lambda b: b['variant_identity_sha256'].update(black='0' * 64),
                       lambda b: b['contracts'][1].update(content_sha256='0' * 64)):
            b = copy.deepcopy(body);mutate(b)
            self.write_receipt(b)
            self.rejects(pattern='receipt rejected')

    def test_contract_changed_after_receipt_rejects(self):
        c = copy.deepcopy(self.contracts['studio_fifth']);c['note'] = 'edited after adoption'
        self.rejects(c, pattern='receipt rejected')

    def test_unlisted_contract_rejects(self):
        other = self.dir / 'studio_fifth-copy.json'
        other.write_text(json.dumps(self.contracts['studio_fifth']))
        self.rejects(path=self.rel(other), pattern='receipt rejected')
        b = self.receipt_body();b['contracts'] = [e for e in b['contracts'] if e['role'] == 'studio_alt']
        self.write_receipt(b)
        self.rejects(pattern='receipt rejected')

    def test_only_the_approved_focus_role_of_a_revision_job(self):
        for role in ('hero', 'studio', 'extra'):
            self.rejects(contract(role))
        self.rejects(role='studio_alt')  # chain role differs from the contract role
        other = '2026-10-23-midday'
        self.write_receipt(self.receipt_body(other), job=other)
        self.rejects(contract(job=other), j=job_record(job=other))
        self.rejects(j=job_record(job='2026-10-22-midday'))  # contract job differs from the queue job

    def test_missing_store_or_contract_path_rejects_cleanly(self):
        for store in (None, object()):
            self.rejects(store=store)
        for path in ('', 7):
            self.rejects(path=path)
        # A grouped role keeps the unchanged grouped rule even without a store.
        self.assertIsNone(self.check(copy.deepcopy(self.contracts['studio_alt']), store=None))

    def test_identity_colour_brand_and_suffix_mismatch_reject(self):
        self.rejects(j=job_record(identity=PINK))
        self.rejects(j=job_record('Jacquemus Le Chiquito Mini, pink'))
        self.rejects(j=job_record('Jacquemus Le Chiquito Mini black'))
        self.rejects(j=job_record('Jacquemus Le Chiquito Mini, black, black'))
        self.rejects(j=job_record('Jacquemus Le Bambino Mini, black'))
        for product in ('Jacquemus Le Chiquito', 'Celine Le Chiquito Mini', 'jacquemus le chiquito mini', LABEL + ' '):
            c = contract(product=product)
            self.contracts['studio_fifth'] = c
            self.write_receipt()
            self.rejects(c)

    def test_source_binding_drift_still_rejects(self):
        self.rejects(j=job_record(row=116), pattern='row differs')
        self.rejects(cfg={'source_file_id': 'f2'}, pattern='identity changed')

    def test_historical_grouped_contract_never_consults_the_receipt(self):
        old = contract('studio_fifth', g=ORIGINAL)
        with mock.patch.object(vg, 'revision_change', side_effect=AssertionError('consulted')) as rc:
            self.assertIsNone(self.check(old))
            self.assertIsNone(self.check(copy.deepcopy(self.contracts['studio_alt'])))
        rc.assert_not_called()

    def test_no_mutation(self):
        c, j = copy.deepcopy(self.contracts['studio_fifth']), job_record()
        before = (copy.deepcopy(c), copy.deepcopy(j), sha(self.root / vg.revision_receipt_path(JOB)),
                  {p.name: sha(p) for p in self.dir.iterdir()})
        self.check(c, j=j)
        self.assertEqual(before, (c, j, sha(self.root / vg.revision_receipt_path(JOB)), {p.name: sha(p) for p in self.dir.iterdir()}))


class DerivedR3Contract(Fixture):
    """An r3 derived contract counts only when its own derivation receipt proves source and derived bytes."""
    def derive(self, receipt=True, stale=False):
        source = self.dir / 'studio_fifth.json'
        bundle = self.dir / 'input-auto' / 'b1'
        bundle.mkdir(parents=True, exist_ok=True)
        d = {**copy.deepcopy(self.contracts['studio_fifth']),
             'input_sheets': {'revision': vg.DERIVED, 'manifest': {'path': 'input-auto/b1/manifest.json', 'sha256': SHA}}}
        derived = self.dir / f'studio_fifth.{vg.DERIVED}-0446189cb09d.json'
        derived.write_text(json.dumps(d))
        if receipt:
            (bundle / 'derivation.json').write_text(json.dumps({
                'schema': 'automatic-input-copies-derivation-r1', 'revision': vg.DERIVED, 'job': JOB, 'role': 'studio_fifth',
                'source': {'path': self.rel(source), 'sha256': sha(source)},
                'derived': {'path': self.rel(derived), 'sha256': '0' * 64 if stale else sha(derived)}}))
        return d, self.rel(derived)

    def test_proven_derivation_accepts(self):
        d, path = self.derive()
        self.assertIsNone(self.check(d, path=path))

    def test_missing_or_stale_derivation_rejects(self):
        d, path = self.derive(receipt=False)
        self.rejects(d, path=path, pattern='receipt rejected')
        d, path = self.derive(stale=True)
        self.rejects(d, path=path, pattern='receipt rejected')


class OtherCategoriesUnchanged(unittest.TestCase):
    def test_perfume_and_jewelry_names_stay_exact(self):
        store = Store(Path(tempfile.gettempdir()))
        perfume = {'id': JOB, 'source_row': 115, 'brief_revision': 'br1', 'source_sha256': 'abc',
                   'evidence': {'product_name': 'Rose', 'concentration': 'EDP', 'size': '50ml'}}
        c = {'job': JOB, 'role': 'studio_fifth', 'product': 'Rose', 'source_schedule_binding': dict(BINDING)}
        with self.assertRaisesRegex(ValueError, 'product differs'):
            _check_source_binding(store, perfume, {'contract': c, 'role': 'studio_fifth', 'contract_path': 'x.json'}, CFG)
        c['product'] = 'Rose EDP 50 ml'
        self.assertIsNone(_check_source_binding(store, perfume, {'contract': c, 'role': 'studio_fifth', 'contract_path': 'x.json'}, CFG))
        jid = {'product_type': 'jewelry', 'identity': {'brand': {'value': 'Cartier'}}}
        jewel = {**perfume, 'product_type': 'jewelry', 'evidence': {'product_name': 'Cartier Love ring, gold', 'jewelry_identity': jid}}
        c = {'job': JOB, 'role': 'studio_fifth', 'product': 'Cartier Love ring', 'product_type': 'jewelry', 'jewelry_identity': jid,
             'source_schedule_binding': dict(BINDING)}
        with self.assertRaisesRegex(ValueError, 'product name differs'):
            _check_source_binding(store, jewel, {'contract': c, 'role': 'studio_fifth', 'contract_path': 'x.json'}, CFG)


if __name__ == '__main__':
    unittest.main()

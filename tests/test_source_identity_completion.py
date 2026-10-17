"""source-identity-completion-r1: only the ten pinned Bvlgari generations complete a missing source_file_id."""
import hashlib, inspect, json, sys, tempfile, unittest
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import source_identity_completion as c
from first_try_delivery import _check_source_binding

JOB, ROLE, BSHA = c.BZ, 'hero', 'b' * 64
NAME = 'Bvlgari B.zero1 mini necklace 359730, 18K yellow gold'
IDENT = {'identity': {'brand': {'value': 'Bvlgari'}}}
BINDING = {'job': JOB, 'parent_job': c.PARENT, 'source_row': c.SOURCE_ROW, 'brief_revision': c.BRIEFS[JOB],
           'source_sha256': c.SOURCE_SHA256, 'parent_source_revision': c.PARENT_SOURCE_REVISION}
COMPLETED = {**BINDING, 'source_file_id': c.SOURCE_FILE_ID}
CFG = {'source_file_id': c.SOURCE_FILE_ID}
RECEIPT = 'outputs/buying-guide-20261015/source-identity-completion/' + JOB + '.json'


class Store:
    def __init__(self, root):
        self.root = Path(root)

    def evidence(self, job):
        p = self.root / f'data/state/reviews/{job}.json'
        return json.loads(p.read_text()) if p.is_file() else {}


def write(root, rel, body):
    p = Path(root) / rel
    p.parent.mkdir(parents=True, exist_ok=True)
    text = json.dumps(body, indent=2) + '\n'
    p.write_text(text)
    return hashlib.sha256(text.encode()).hexdigest()


class Completion(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.store = Store(self.root)
        live = write(self.root, c.LIVE_IDENTITY, {'source_file_id': c.SOURCE_FILE_ID, 'config_source_file_id': c.SOURCE_FILE_ID,
                                                  'workbook': {'sha256': c.SOURCE_SHA256}})
        generations = {role: dict(zip(('request_id', 'request_sha256', 'contract_sha256', 'master_sha256'), pinned), binding_sha256=BSHA)
                       for role, pinned in c.GENERATIONS[JOB].items()}
        self.receipt = {'revision': c.REVISION, 'job': JOB, 'current_binding': COMPLETED, 'generations': generations,
                        'live_identity': {'path': c.LIVE_IDENTITY, 'sha256': live},
                        'authorization': {'basis': 'test', 'policy': c.POLICY, 'historical_metadata_claim': c.CLAIM}}
        self.enroll(self.receipt)

    def enroll(self, receipt, review_binding=COMPLETED):
        sha = write(self.root, RECEIPT, receipt)
        write(self.root, f'data/state/reviews/{JOB}.json', {'source_identity_completion': {'path': RECEIPT, 'sha256': sha},
                                                           'source_binding': review_binding})
        pins = patch.dict(c.RECEIPTS, {JOB: sha})
        pins.start()
        self.addCleanup(pins.stop)

    def j(self, **kw):
        base = {'id': JOB, 'product_type': 'jewelry', 'source_row': c.SOURCE_ROW, 'brief_revision': c.BRIEFS[JOB],
                'source_sha256': c.SOURCE_SHA256, 'source_file_id': c.SOURCE_FILE_ID, 'parent_job_id': c.PARENT,
                'parent_source_revision': c.PARENT_SOURCE_REVISION,
                'evidence': {'product_name': NAME, 'jewelry_identity': IDENT}}
        base.update(kw)
        return base

    def chain(self, binding=BINDING, extra=None, **kw):
        request_id, request_sha, contract_sha, master = c.GENERATIONS[JOB][ROLE]
        contract = {'product_type': 'jewelry', 'product': NAME, 'jewelry_identity': IDENT, 'source_binding': binding, **(extra or {})}
        base = {'job': JOB, 'role': ROLE, 'request_id': request_id, 'request_sha256': request_sha, 'contract_sha256': contract_sha,
                'binding_sha256': BSHA, 'master_sha256': master, 'contract': contract}
        base.update(kw)
        return base

    def test_exact_receipt_completes_only_the_missing_key(self):
        self.assertEqual(c.complete(self.store, self.j(), CFG, self.chain(), BINDING), COMPLETED)
        self.assertIsNone(_check_source_binding(self.store, self.j(), self.chain(), CFG))

    def test_present_wrong_null_or_empty_id_is_refused_on_the_normal_path(self):
        for value in ('wrong-id', None, ''):
            binding = {**BINDING, 'source_file_id': value}
            self.assertFalse(c.applies(self.chain(binding), binding))
            with self.assertRaisesRegex(ValueError, 'Source workbook identity changed'):
                _check_source_binding(self.store, self.j(), self.chain(binding), CFG)

    def test_unpinned_receipt_constant_refuses(self):
        with patch.dict(c.RECEIPTS, {JOB: None}):
            with self.assertRaisesRegex(ValueError, 'adopted receipt descriptor'):
                _check_source_binding(self.store, self.j(), self.chain(), CFG)

    def test_changed_or_unlisted_job_refuses(self):
        with self.assertRaisesRegex(ValueError, 'outside the ten pinned generations'):
            c.complete(self.store, self.j(id=c.SV), CFG, self.chain(), BINDING)
        other = {**BINDING, 'job': 'other-job'}
        with self.assertRaisesRegex(ValueError, 'Source workbook identity changed'):
            _check_source_binding(self.store, self.j(id='other-job'), self.chain(other, job='other-job'), CFG)

    def test_changed_source_refuses(self):
        cases = ((self.j(source_sha256='f' * 64), CFG, BINDING, 'row, brief, workbook hash'),
                 (self.j(), {'source_file_id': 'other'}, BINDING, 'config/queue source_file_id'),
                 (self.j(source_file_id='other'), CFG, BINDING, 'config/queue source_file_id'),
                 (self.j(), CFG, {**BINDING, 'brief_revision': 'a' * 64}, 'executed binding differs'),
                 (self.j(), CFG, {**BINDING, 'workbook_sha256': c.SOURCE_SHA256}, 'executed binding differs'))
        for j, cfg, binding, message in cases:
            with self.subTest(message=message), self.assertRaisesRegex(ValueError, message):
                c.complete(self.store, j, cfg, self.chain(binding), binding)

    def test_changed_generation_tuple_refuses(self):
        for kw in ({'master_sha256': '0' * 64}, {'binding_sha256': 'c' * 64}, {'request_sha256': '1' * 64}):
            with self.subTest(**kw), self.assertRaisesRegex(ValueError, 'immutable generation changed'):
                c.complete(self.store, self.j(), CFG, self.chain(**kw), BINDING)

    def test_changed_receipt_refuses(self):
        (self.root / RECEIPT).write_text((self.root / RECEIPT).read_text() + ' ')
        with self.assertRaisesRegex(ValueError, 'receipt missing, outside project or changed'):
            c.complete(self.store, self.j(), CFG, self.chain(), BINDING)
        studio = dict(self.receipt['generations']['studio'], contract_sha256='2' * 64)
        self.enroll({**self.receipt, 'generations': {**self.receipt['generations'], 'studio': studio}})
        with self.assertRaisesRegex(ValueError, 'receipt generation differs: studio'):
            c.complete(self.store, self.j(), CFG, self.chain(), BINDING)
        self.enroll({**self.receipt, 'note': 'extra'})
        with self.assertRaisesRegex(ValueError, 'unsupported receipt'):
            c.complete(self.store, self.j(), CFG, self.chain(), BINDING)

    def test_review_binding_and_live_identity_must_match(self):
        self.enroll(self.receipt, review_binding=BINDING)
        with self.assertRaisesRegex(ValueError, 'review binding differs'):
            c.complete(self.store, self.j(), CFG, self.chain(), BINDING)
        self.enroll(self.receipt)
        write(self.root, c.LIVE_IDENTITY, {'source_file_id': 'other', 'config_source_file_id': 'other', 'workbook': {'sha256': c.SOURCE_SHA256}})
        with self.assertRaisesRegex(ValueError, 'live workbook identity missing or changed'):
            c.complete(self.store, self.j(), CFG, self.chain(), BINDING)

    def test_dual_binding_is_never_completed(self):
        chain = self.chain(extra={'source_schedule_binding': BINDING})
        self.assertFalse(c.applies(chain, BINDING))
        with self.assertRaisesRegex(ValueError, 'Source workbook identity changed'):
            _check_source_binding(self.store, self.j(), chain, CFG)

    def test_complete_bound_history_is_unchanged(self):
        with patch.object(c, 'complete', side_effect=AssertionError('completion must not run')):
            self.assertIsNone(_check_source_binding(self.store, self.j(), self.chain(COMPLETED), CFG))


class FreshPreparation(unittest.TestCase):
    ROW = {'id': JOB, 'source_row': c.SOURCE_ROW, 'brief_revision': c.BRIEFS[JOB], 'source_sha256': c.SOURCE_SHA256,
           'source_file_id': c.SOURCE_FILE_ID}

    def check(self, contract, bucket='ordinary', row=None):
        with patch('production_scope.load_effective', return_value=({}, CFG)), \
                patch('production_scope.classify', return_value=(bucket, row or self.ROW)):
            return c.require_fresh({'job': JOB, **contract}, Path('.'))

    def test_fresh_ordinary_needs_a_complete_current_binding(self):
        self.assertIsNone(self.check({'source_binding': COMPLETED}))
        with self.assertRaisesRegex(ValueError, 'needs a complete source binding'):
            self.check({})
        for value in (None, '', 'wrong-id'):
            with self.subTest(value=value), self.assertRaisesRegex(ValueError, 'source_file_id missing or differs'):
                self.check({'source_binding': {**COMPLETED, 'source_file_id': value}})
        with self.assertRaisesRegex(ValueError, 'source_file_id missing or differs'):
            self.check({'source_binding': BINDING})
        with self.assertRaisesRegex(ValueError, 'differs from the current row'):
            self.check({'source_binding': {**COMPLETED, 'source_row': 104}})
        self.assertIsNone(self.check({}, bucket='held'))

    def test_a_product_selection_child_also_binds_its_parent_row(self):
        child = {**self.ROW, 'parent_job_id': 'parent-row', 'parent_source_revision': 'parent-rev'}
        bound = {**COMPLETED, 'parent_job': 'parent-row', 'parent_source_revision': 'parent-rev'}
        for key in ('source_binding', 'source_schedule_binding'):
            self.assertIsNone(self.check({key: bound}, row=child))
        for name, binding in (('omitted', {k: v for k, v in COMPLETED.items() if k not in ('parent_job', 'parent_source_revision')}), ('wrong parent', {**bound, 'parent_job': 'wrong'}),
                              ('wrong revision', {**bound, 'parent_source_revision': 'wrong'}),
                              ('null revision', {**bound, 'parent_source_revision': None})):
            with self.subTest(name), self.assertRaisesRegex(ValueError, 'parent_job or parent_source_revision'):
                self.check({'source_binding': binding}, row=child)

    def test_gate_runs_only_in_fresh_prepare_and_unbound_preflight(self):
        import image_request
        for fn in (image_request.build_request, image_request._strict_verify_request, image_request.verify_chain, image_request.bind):
            self.assertNotIn('require_source_identity', inspect.getsource(fn))
        preflight = inspect.getsource(image_request.preflight)
        self.assertGreater(preflight.index('require_source_identity('), preflight.index('if not bound:'))
        self.assertIn('require_source_identity(', inspect.getsource(image_request._prepare))


if __name__ == '__main__':
    unittest.main()

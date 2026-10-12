"""Tests for delivery_schedule eligibility and source-binding enforcement in first_try_delivery."""
import hashlib,json,sqlite3,sys,tempfile,unittest
from datetime import datetime,timedelta,timezone
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
import delivery_schedule
from unittest.mock import patch, MagicMock

TZ='Asia/Ho_Chi_Minh'
POLICY={'timezone':TZ,'release_window_local':{'start':'09:00','end':'11:00'}}

class EligibilityStore:
    def __init__(self,root,queue=None,cfg=None):
        self.root=Path(root);self.db=self.root/'state.db';self.db.parent.mkdir(parents=True,exist_ok=True)
        self._queue=queue or {'jobs':[]};self._cfg=cfg or {}
    def connect(self):
        c=sqlite3.connect(str(self.db),timeout=5);c.row_factory=sqlite3.Row;return c
    def inputs(self):
        return self._queue,self._cfg
    def evidence(self,job):
        p=self.root/f'data/state/reviews/{job}.json'
        return json.loads(p.read_text()) if p.is_file() else {}

def _seed_release(c,day,at,close,job_id=None):
    delivery_schedule.init(c)
    jid=job_id or day+'-morning'
    body={'day':day,'at':at.isoformat(),'close':close.isoformat(),
          'deadline':(at-timedelta(hours=1)).isoformat(),'status':'scheduled'}
    fp=delivery_schedule.fingerprint([{'id':jid,'date':day,'source':{'Post Time':'09:00'}}],POLICY)
    c.execute('INSERT OR REPLACE INTO delivery_release_days VALUES(?,?,?)',(day,fp,json.dumps(body)))


class TestEligibility(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.root=Path(self.tmp.name)
    def tearDown(self):
        self.tmp.cleanup()

    def _store(self,job_id='2026-11-01-morning',date='2026-11-01',grants=None):
        job={'id':job_id,'date':date,'source':{'Post Time':'09:00'},'review_signature':'sig1'}
        cfg={'delivery_policy':POLICY,'desktop_delivery':{}}
        if grants:cfg['desktop_delivery']['immediate_exceptions']=grants
        return EligibilityStore(self.root,{'jobs':[job]},cfg),job

    def test_waiting_blocks(self):
        from first_try_delivery import _check_eligibility
        store,job=self._store()
        future=datetime.now(timezone.utc)+timedelta(hours=2)
        with store.connect() as c:_seed_release(c,'2026-11-01',future,future+timedelta(hours=2))
        with self.assertRaises(ValueError,msg='waiting should block') as ctx:
            _check_eligibility(store,job,store.inputs()[1])
        self.assertIn('waiting',str(ctx.exception))

    def test_missed_blocks(self):
        from first_try_delivery import _check_eligibility
        store,job=self._store()
        past=datetime.now(timezone.utc)-timedelta(hours=4)
        with store.connect() as c:_seed_release(c,'2026-11-01',past,past+timedelta(hours=2))
        with self.assertRaises(ValueError,msg='missed should block') as ctx:
            _check_eligibility(store,job,store.inputs()[1])
        self.assertIn('missed',str(ctx.exception))

    def test_due_allows(self):
        from first_try_delivery import _check_eligibility
        store,job=self._store()
        past=datetime.now(timezone.utc)-timedelta(hours=1)
        with store.connect() as c:_seed_release(c,'2026-11-01',past,past+timedelta(hours=3))
        _check_eligibility(store,job,store.inputs()[1])

    def test_expired_grant_rejects(self):
        from first_try_delivery import _check_eligibility
        grant={'id':'g1','jobs':['2026-11-01-morning'],'basis':'test','scope':'all_revisions',
               'expires_at':(datetime.now(timezone.utc)-timedelta(hours=1)).isoformat()}
        store,job=self._store(grants=[grant])
        past=datetime.now(timezone.utc)-timedelta(hours=4)
        with store.connect() as c:_seed_release(c,'2026-11-01',past,past+timedelta(hours=2))
        with self.assertRaises(ValueError):
            _check_eligibility(store,job,store.inputs()[1])

    def test_wrong_signature_grant_rejects(self):
        from first_try_delivery import _check_eligibility
        grant={'id':'g2','jobs':['2026-11-01-morning'],'basis':'test','scope':'exact_signatures',
               'signatures':{'2026-11-01-morning':'wrong_sig'},
               'expires_at':(datetime.now(timezone.utc)+timedelta(hours=2)).isoformat()}
        store,job=self._store(grants=[grant])
        past=datetime.now(timezone.utc)-timedelta(hours=4)
        with store.connect() as c:_seed_release(c,'2026-11-01',past,past+timedelta(hours=2))
        with self.assertRaises(ValueError):
            _check_eligibility(store,job,store.inputs()[1])

    def test_exact_signature_grant_allows(self):
        from first_try_delivery import _check_eligibility
        grant={'id':'g3','jobs':['2026-11-01-morning'],'basis':'test','scope':'exact_signatures',
               'signatures':{'2026-11-01-morning':'sig1'},
               'expires_at':(datetime.now(timezone.utc)+timedelta(hours=2)).isoformat()}
        store,job=self._store(grants=[grant])
        _check_eligibility(store,job,store.inputs()[1])

    def test_all_revisions_grant_allows(self):
        from first_try_delivery import _check_eligibility
        grant={'id':'g4','jobs':['2026-11-01-morning'],'basis':'test','scope':'all_revisions',
               'expires_at':(datetime.now(timezone.utc)+timedelta(hours=2)).isoformat()}
        store,job=self._store(grants=[grant])
        _check_eligibility(store,job,store.inputs()[1])



REVISION = 'first-try-delivery-manifest-r1'
JOB = 'test-job-scope'
AUTH_SHA = 'baae0b35bddc57bb3b8f65f02db9757c72a6d6f0658929a0b9fbc1c17c10eb57'


class FakeStore:
    def __init__(self, root, db_path, evidence=None, queue_jobs=None, cfg=None):
        self.root = Path(root)
        self._db = str(db_path)
        self._evidence = evidence or {}
        self._queue_jobs = queue_jobs or []
        self._cfg = cfg or {}
        self._opened = []

    def connect(self):
        c = sqlite3.connect(self._db, timeout=10)
        c.row_factory = sqlite3.Row
        self._opened.append(c)
        return c

    def inputs(self):
        return {'jobs': self._queue_jobs}, self._cfg

    def evidence(self, job):
        return self._evidence


class TestCheckSourceBindingPerfume(unittest.TestCase):
    """P1: perfume product identity via _check_source_binding."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.store = FakeStore(self.root, self.root / 'test.db')

    def _j(self, **ev_override):
        evidence = {
            'product_name': 'Versace Bright Crystal',
            'concentration': 'Eau de Toilette',
            'size': '90 ml',
            'product_type': 'perfume',
            **ev_override,
        }
        return {'id': JOB, 'product_type': 'perfume', 'source_row': 1,
                'brief_revision': 'br1', 'evidence': evidence}

    def _chain(self, product='Versace Bright Crystal Eau de Toilette 90 ml', **extra):
        return {'contract': {
            'product': product, 'product_type': 'perfume',
            'source_schedule_binding': {
                'job': JOB, 'source_row': 1, 'brief_revision': 'br1',
                'source_sha256': 'abc', 'source_file_id': 'f1',
            },
            **extra,
        }}

    def test_matching_product_passes(self):
        from first_try_delivery import _check_source_binding
        _check_source_binding(self.store, self._j(), self._chain(), {'source_file_id': 'f1'})

    def test_case_spacing_normalization(self):
        from first_try_delivery import _check_source_binding
        j = self._j(product_name='versace bright crystal', size='90ml')
        chain = self._chain(product='Versace  Bright  Crystal  Eau de Toilette 90 ml')
        _check_source_binding(self.store, j, chain, {'source_file_id': 'f1'})

    def test_no_duplicate_concentration_suffix(self):
        from first_try_delivery import _check_source_binding
        j = self._j(product_name='Bright Crystal Eau de Toilette')
        chain = self._chain(product='Bright Crystal Eau de Toilette 90 ml')
        _check_source_binding(self.store, j, chain, {'source_file_id': 'f1'})

    def test_mismatched_product_fails(self):
        from first_try_delivery import _check_source_binding
        chain = self._chain(product='Dior Sauvage Eau de Parfum 100 ml')
        with self.assertRaises(ValueError):
            _check_source_binding(self.store, self._j(), chain, {'source_file_id': 'f1'})

    def test_missing_evidence_fields_fails(self):
        from first_try_delivery import _check_source_binding
        j = self._j(concentration='')
        with self.assertRaises(ValueError):
            _check_source_binding(self.store, j, self._chain(), {'source_file_id': 'f1'})


class TestCheckSourceBindingHandbag(unittest.TestCase):
    """P1: handbag identity check."""

    def test_matching_handbag_identity(self):
        from first_try_delivery import _check_source_binding
        identity = {'identity': {'brand': {'value': 'Chanel'}, 'model': {'value': 'Classic'}}}
        j = {'id': JOB, 'product_type': 'handbag', 'source_row': 1, 'brief_revision': 'br1',
             'evidence': {'product_name': 'Chanel Classic', 'handbag_identity': identity, 'product_type': 'handbag'}}
        chain = {'contract': {'product': 'Chanel Classic', 'product_type': 'handbag',
                              'handbag_identity': identity,
                              'source_schedule_binding': {'job': JOB, 'source_row': 1, 'brief_revision': 'br1'}}}
        store = FakeStore(Path('.'), Path('.') / 'x.db')
        _check_source_binding(store, j, chain, {})

    def test_mismatched_handbag_identity_fails(self):
        from first_try_delivery import _check_source_binding
        j = {'id': JOB, 'product_type': 'handbag', 'source_row': 1, 'brief_revision': 'br1',
             'evidence': {'product_name': 'Chanel Classic', 'handbag_identity': {'a': 1}, 'product_type': 'handbag'}}
        chain = {'contract': {'product': 'Chanel Classic', 'product_type': 'handbag',
                              'handbag_identity': {'b': 2},
                              'source_schedule_binding': {'job': JOB, 'source_row': 1, 'brief_revision': 'br1'}}}
        with self.assertRaises(ValueError):
            _check_source_binding(FakeStore(Path('.'), Path('.') / 'x.db'), j, chain, {})

    def test_empty_handbag_identity_fails(self):
        from first_try_delivery import _check_source_binding
        j = {'id': JOB, 'product_type': 'handbag', 'source_row': 1, 'brief_revision': 'br1',
             'evidence': {'product_name': 'X', 'handbag_identity': {}, 'product_type': 'handbag'}}
        chain = {'contract': {'product': 'X', 'product_type': 'handbag',
                              'handbag_identity': {},
                              'source_schedule_binding': {'job': JOB, 'source_row': 1, 'brief_revision': 'br1'}}}
        with self.assertRaises(ValueError):
            _check_source_binding(FakeStore(Path('.'), Path('.') / 'x.db'), j, chain, {})


class TestCheckBindingFields(unittest.TestCase):
    """P3: binding field validation."""

    def _j(self):
        return {'id': JOB, 'source_row': 1, 'brief_revision': 'br1', 'source_sha256': 'abc'}

    def test_valid_binding(self):
        from first_try_delivery import _check_binding_fields
        binding = {'job': JOB, 'source_row': 1, 'brief_revision': 'br1',
                   'source_sha256': 'abc', 'source_file_id': 'f1'}
        _check_binding_fields(self._j(), binding, {'source_file_id': 'f1'})

    def test_empty_binding_rejected(self):
        from first_try_delivery import _check_binding_fields
        with self.assertRaises(ValueError):
            _check_binding_fields(self._j(), {}, {})

    def test_none_binding_rejected(self):
        from first_try_delivery import _check_binding_fields
        with self.assertRaises(ValueError):
            _check_binding_fields(self._j(), None, {})

    def test_conflicting_hash_aliases(self):
        from first_try_delivery import _check_binding_fields
        binding = {'job': JOB, 'source_row': 1, 'brief_revision': 'br1',
                   'source_sha256': 'abc', 'workbook_sha256': 'xyz'}
        with self.assertRaises(ValueError):
            _check_binding_fields(self._j(), binding, {})

    def test_agreeing_hash_aliases_pass(self):
        from first_try_delivery import _check_binding_fields
        binding = {'job': JOB, 'source_row': 1, 'brief_revision': 'br1',
                   'source_sha256': 'abc', 'workbook_sha256': 'abc', 'source_file_id': 'f1'}
        _check_binding_fields(self._j(), binding, {'source_file_id': 'f1'})

    def test_stale_brief_rejected(self):
        from first_try_delivery import _check_binding_fields
        binding = {'job': JOB, 'source_row': 1, 'brief_revision': 'old',
                   'source_sha256': 'abc'}
        with self.assertRaises(ValueError):
            _check_binding_fields(self._j(), binding, {})

    def test_wrong_file_id_rejected(self):
        from first_try_delivery import _check_binding_fields
        binding = {'job': JOB, 'source_row': 1, 'brief_revision': 'br1',
                   'source_sha256': 'abc', 'source_file_id': 'wrong'}
        with self.assertRaises(ValueError):
            _check_binding_fields(self._j(), binding, {'source_file_id': 'f1'})



class TestCloudDerivedRuntimeBranch(unittest.TestCase):
    """P4: cloud-derived completed stays independent path without inspect.getsource."""

    @patch('first_try_delivery.completed_derived')
    @patch('first_try_delivery.recheck_before_write')
    def test_cloud_derived_handed_calls_completed_derived(self, mock_recheck, mock_completed):
        from first_try_delivery import check_authority
        body = {'cloud_derived_half_card': {'some': 'data'}, 'phase': 'handed',
                'first_try_delivery': {'revision': REVISION}}
        check_authority(MagicMock(), body)
        mock_completed.assert_called_once()
        mock_recheck.assert_not_called()

    @patch('first_try_delivery.completed_derived')
    @patch('first_try_delivery.recheck_before_write')
    def test_non_derived_handed_calls_recheck_no_release(self, mock_recheck, mock_completed):
        from first_try_delivery import check_authority
        body = {'phase': 'handed', 'first_try_delivery': {'revision': REVISION}}
        check_authority(MagicMock(), body)
        mock_recheck.assert_called_once()
        _, kwargs = mock_recheck.call_args
        self.assertFalse(kwargs.get('check_release', True))
        mock_completed.assert_not_called()

    @patch('first_try_delivery.completed_derived')
    @patch('first_try_delivery.recheck_before_write')
    def test_writing_phase_calls_recheck_with_release(self, mock_recheck, mock_completed):
        from first_try_delivery import check_authority
        body = {'phase': 'writing', 'first_try_delivery': {'revision': REVISION}}
        check_authority(MagicMock(), body)
        mock_recheck.assert_called_once()
        _, kwargs = mock_recheck.call_args
        self.assertTrue(kwargs.get('check_release', False))
        mock_completed.assert_not_called()


from first_try_delivery import _check_source_binding, publish

class TestDualSourceBindings(unittest.TestCase):
    def _j(self, **kw):
        base = {'id': 'test-job', 'source_row': 5, 'brief_revision': 'abc', 'source_sha256': 'def',
                'evidence': {'product_name': 'Test', 'concentration': 'EDP', 'size': '50 ml'}}
        base.update(kw); return base

    def _cfg(self, **kw):
        base = {'source_file_id': 'fid1'}; base.update(kw); return base

    def _contract(self, binding, key='source_schedule_binding'):
        return {key: binding, 'product': 'Test EDP 50 ml'}

    def _chain(self, contract):
        return {'contract': contract, 'job': 'test-job', 'role': 'hero'}

    def _binding(self, **kw):
        base = {'job': 'test-job', 'source_row': 5, 'brief_revision': 'abc',
                'source_sha256': 'def', 'source_file_id': 'fid1'}
        base.update(kw); return base

    def test_schedule_binding_empty_with_valid_source_binding_rejected(self):
        contract = {'source_schedule_binding': {}, 'source_binding': self._binding(), 'product': 'Test EDP 50 ml'}
        with self.assertRaisesRegex(ValueError, 'non-empty dict'):
            _check_source_binding(None, self._j(), self._chain(contract), self._cfg())

    def test_schedule_binding_none_with_valid_source_binding_rejected(self):
        contract = {'source_schedule_binding': None, 'source_binding': self._binding(), 'product': 'Test EDP 50 ml'}
        with self.assertRaisesRegex(ValueError, 'non-empty dict'):
            _check_source_binding(None, self._j(), self._chain(contract), self._cfg())

    def test_stale_secondary_source_binding_rejected(self):
        contract = {'source_schedule_binding': self._binding(),
                    'source_binding': self._binding(brief_revision='old'), 'product': 'Test EDP 50 ml'}
        with self.assertRaisesRegex(ValueError, 'Conflicting source bindings|brief differs'):
            _check_source_binding(None, self._j(), self._chain(contract), self._cfg())

    def test_consistent_dual_binding_accepted(self):
        contract = {'source_schedule_binding': self._binding(),
                    'source_binding': self._binding(), 'product': 'Test EDP 50 ml'}
        _check_source_binding(None, self._j(), self._chain(contract), self._cfg())

    @unittest.mock.patch('current_schedule_adoption.verify')
    def test_neither_field_calls_adoption(self, mock_verify):
        from photo_set import workflow_fields
        mock_verify.return_value = (self._binding(), {})
        store = unittest.mock.MagicMock()
        j = self._j(); j['evidence']['photo_workflow_revision'] = 'all-items-five-r1'
        contract = {'product': 'Test EDP 50 ml'}
        _check_source_binding(store, j, self._chain(contract), self._cfg())
        mock_verify.assert_called_once()
        adopted_j = mock_verify.call_args[0][1]
        self.assertEqual(adopted_j['id'], 'test-job')


class TestPublishEligibilityAndRecheck(unittest.TestCase):
    @unittest.mock.patch('first_try_delivery.validate_manifest')
    @unittest.mock.patch('first_try_delivery.current_job')
    @unittest.mock.patch('desktop_delivery.recover_interrupted', return_value={})
    @unittest.mock.patch('subprocess.run')
    @unittest.mock.patch('first_try_delivery.require_lock')
    @unittest.mock.patch('desktop_delivery.plan_file', return_value=None)
    @unittest.mock.patch('desktop_delivery.destination', return_value=Path('/tmp/dest'))
    @unittest.mock.patch('drive_delivery.asset_slot', return_value='hero:square')
    def test_already_delivered_skips_timing(self, mock_slot, mock_dest, mock_plan, mock_lock, mock_run, mock_recover, mock_cj, mock_vm):
        mock_run.return_value = unittest.mock.Mock(returncode=0)
        j = {'id': 'j1', 'evidence': {}, 'route': {'id': 'r1'}, 'review_signature': 's1', 'review_context': 'c1',
             'product_type': 'perfume', 'product': 'X', 'date': '2026-01-01', 'slot': 'morning'}
        mock_cj.return_value = (j, {'source_file_id': 'f1', 'desktop_delivery': {'enabled': True}})
        mock_vm.return_value = {'manifest': {'path': '/m', 'sha256': 'abc'}, 'authorization': {}, 'members': [
            {'job': j, 'asset': {'asset_id': 'a1', 'role': 'hero'}, 'destination': '/tmp/dest', 'record': {}}]}
        store = unittest.mock.MagicMock()
        with unittest.mock.patch('first_try_delivery._timing_status') as mock_ts, \
             unittest.mock.patch('first_try_delivery._check_eligibility', side_effect=ValueError('expired')) as mock_elig:
            result = publish(store, '/manifest.json', desktop_lock=unittest.mock.MagicMock())
        self.assertEqual(result['status'], 'handed_to_drive')
        self.assertEqual(result['changed_files'], 0)
        self.assertEqual(result['already_delivered_files'], 1)
        self.assertEqual(result['deferred_files'], 0)
        mock_ts.assert_not_called()
        mock_elig.assert_not_called()

    @unittest.mock.patch('first_try_delivery.validate_manifest')
    @unittest.mock.patch('first_try_delivery.current_job')
    @unittest.mock.patch('desktop_delivery.recover_interrupted', return_value={})
    @unittest.mock.patch('subprocess.run')
    @unittest.mock.patch('first_try_delivery.require_lock')
    @unittest.mock.patch('desktop_delivery.plan_file')
    @unittest.mock.patch('desktop_delivery.destination', return_value=Path('/tmp/dest'))
    @unittest.mock.patch('first_try_delivery._timing_status')
    @unittest.mock.patch('first_try_delivery._check_eligibility')
    @unittest.mock.patch('first_try_delivery.recheck_before_write')
    @unittest.mock.patch('desktop_delivery.write_file', return_value={'id': 't1'})
    def test_waiting_deferred_due_writes_partial(self, mock_write, mock_recheck, mock_elig, mock_ts, mock_dest, mock_plan, mock_lock, mock_run, mock_recover, mock_cj, mock_vm):
        mock_run.return_value = unittest.mock.Mock(returncode=0)
        j1 = {'id': 'j1', 'evidence': {}, 'route': {'id': 'r1'}, 'review_signature': 's1', 'review_context': 'c1',
              'product_type': 'perfume', 'product': 'X', 'date': '2026-01-01', 'slot': 'morning'}
        j2 = {'id': 'j2', 'evidence': {}, 'route': {'id': 'r2'}, 'review_signature': 's2', 'review_context': 'c2',
              'product_type': 'perfume', 'product': 'Y', 'date': '2026-01-01', 'slot': 'evening'}
        cfg = {'source_file_id': 'f1', 'desktop_delivery': {'enabled': True}}
        mock_cj.side_effect = [(j1, cfg), (j2, cfg)]
        body1 = {'job': 'j1', 'asset_id': 'a1', 'slot': 'hero:square', 'sha256': 'h1'}
        body2 = {'job': 'j2', 'asset_id': 'a2', 'slot': 'hero:square', 'sha256': 'h2'}
        mock_plan.side_effect = [body1, body2]
        mock_ts.side_effect = [{'status': 'waiting'}, {'status': 'due'}]
        mock_vm.return_value = {'manifest': {'path': '/m', 'sha256': 'abc'}, 'authorization': {}, 'members': [
            {'job': j1, 'asset': {'asset_id': 'a1', 'role': 'hero'}, 'destination': '/tmp/dest', 'record': {}},
            {'job': j2, 'asset': {'asset_id': 'a2', 'role': 'hero'}, 'destination': '/tmp/dest', 'record': {}}]}
        store = unittest.mock.MagicMock()
        result = publish(store, '/manifest.json', desktop_lock=unittest.mock.MagicMock())
        self.assertEqual(result['status'], 'partial_delivery')
        self.assertEqual(result['requested_files'], 2)
        self.assertEqual(result['changed_files'], 1)
        self.assertEqual(result['deferred_files'], 1)
        self.assertEqual(result['deferred'][0]['status'], 'waiting')
        self.assertEqual(result['deferred'][0]['job'], 'j1')
        self.assertEqual(mock_elig.call_count, 1)
        mock_write.assert_called_once()
        mock_recheck.assert_called_once()

if __name__=='__main__':unittest.main()

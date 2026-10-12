import copy,json,sqlite3,sys,unittest,tempfile,hashlib
from pathlib import Path
ROOT=Path('/Users/quentin/Projects/Github/Belle House');sys.path.insert(0,str(ROOT/'scripts'));sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
import current_schedule_adoption as adopt
import image_request,read_schedule,photo_set,dashboard,file_cache,drive_delivery

ENROLLMENT=Path('/Users/quentin/.codex/task-evidence/jewelry-20261009/bright-current-schedule-adoption-r1-enrollment.json')
def fixture():
    cfg=json.loads((ROOT/'config/workflow.json').read_text());routes=json.loads((ROOT/'data/state/folder-routes.json').read_text())['routes'];queue=read_schedule.expand_multi_perfume_jobs(json.loads((ROOT/'data/queue.json').read_text()),{**cfg,'folder_routes':routes})
    j=copy.deepcopy(next(x for x in queue['jobs'] if x['id']==adopt.JOB));e=json.loads((ROOT/f'data/state/reviews/{adopt.JOB}.json').read_text());j.update(photo_set.validate_enrollment(e,j['date']))
    a=next(x for x in e['assets'] if x.get('master_sha256')==adopt.MASTER and x.get('role')=='detail' and x.get('production_candidate'));chain=image_request.verify_chain(a['generation_binding'],root=ROOT,expected_master_sha256=adopt.MASTER)
    proposal=json.loads(ENROLLMENT.read_text())['review_patch'];e.update(proposal)
    # Keep the historical pilot integration fixture isolated from later enrollments.
    e['current_schedule_adoptions']={adopt.MASTER:copy.deepcopy(proposal['current_schedule_adoptions'][adopt.MASTER])}
    store=dashboard.Store.__new__(dashboard.Store);store.root=ROOT;store.db=ROOT/'data/state/dashboard.sqlite3'
    def connect():
        c=sqlite3.connect('file:'+str(store.db)+'?mode=ro',uri=True);c.row_factory=sqlite3.Row;return c
    store.connect=connect
    original_evidence=store.evidence
    store.evidence=lambda job:copy.deepcopy(e) if job==adopt.JOB else original_evidence(job)
    cache=file_cache.FileCache.__new__(file_cache.FileCache);cache.db=ROOT/'data/state/file-cache.sqlite3';cache.memory={};cache._connect=lambda:sqlite3.connect('file:'+str(cache.db)+'?mode=ro',uri=True);store.files=cache
    return store,j,cfg,chain,e

class CurrentAdoption(unittest.TestCase):
    def test_exact_current_variant_and_missing_historical_metadata(self):
        store,j,cfg,chain,e=fixture();binding,pin=adopt.verify(store,j,cfg,chain)
        self.assertEqual(binding,e['source_binding']);self.assertNotIn('source_binding',chain['contract']);self.assertNotIn('source_schedule_binding',chain['contract'])
    def test_no_enrollment_or_changed_pin_rejected(self):
        for changed in (None,{'path':'data/references/next-week-20261009/current-schedule-adoption/bright-studio-repair03-r1.json','sha256':'0'*64}):
            store,j,cfg,c,e=fixture();e['current_schedule_adoptions']={} if changed is None else {adopt.MASTER:changed}
            store.evidence=lambda job:e
            with self.assertRaises(ValueError):adopt.verify(store,j,cfg,c)
    def test_present_binding_even_empty_cannot_be_overridden(self):
        for field in ('source_binding','source_schedule_binding'):
            store,j,cfg,c,e=fixture();c['contract'][field]={}
            with self.assertRaises(ValueError):adopt.verify(store,j,cfg,c)
    def test_changed_live_source_row_brief_workbook_file_assignment_rejected(self):
        for key in ('source_row','brief_revision','source_sha256','source_assignment'):
            store,j,cfg,c,e=fixture();j[key]='changed'
            with self.assertRaises(ValueError):adopt.verify(store,j,cfg,c)
        store,j,cfg,c,e=fixture();cfg['source_file_id']='changed'
        with self.assertRaises(ValueError):adopt.verify(store,j,cfg,c)
    def test_changed_identity_master_binding_request_or_markers_rejected(self):
        store,j,cfg,c,e=fixture();e['size']='50 ml';store.evidence=lambda job:e
        with self.assertRaises(ValueError):adopt.verify(store,j,cfg,c)
        for key in ('master_sha256','binding_sha256','request_sha256'):
            store,j,cfg,c,e=fixture();c[key]='0'*64
            with self.assertRaises(ValueError):adopt.verify(store,j,cfg,c)
        store,j,cfg,c,e=fixture();j.pop('photo_set_revision')
        with self.assertRaises(ValueError):adopt.verify(store,j,cfg,c)
    def test_actual_bright_partial_pipeline_with_proposed_root_enrollment(self):
        store,j,cfg,c,e=fixture();view=drive_delivery.get_job(store,adopt.JOB)
        self.assertEqual(view.get('delivery_partial_scope'),'reviewed_photo_families',view.get('delivery_holds'))
        coverage=view.get('delivery_coverage')
        self.assertEqual(coverage['released_ordinary_files'],7)
        self.assertEqual(coverage['released_cards'],2)
        self.assertEqual(coverage['required_ordinary_files'],35)
        self.assertFalse(view['photo_set_complete'])

REPAIR_ENROLLMENT=Path('/Users/quentin/.codex/task-evidence/belle-resume-20261009/remaining-reuse-repairs/bright-exact-three-adoption-r2-enrollment.json')
REPAIR_BINDINGS={
    'hero':'hero-compact-r2/requests/img-2026-10-12-morning-hero-8909bc6124f8/binding.json',
    'extra':'extra-compact-r2/requests/img-2026-10-12-morning-extra-fa39ac54aaf1/binding.json',
    'studio_fifth':'studio_fifth-compact-r2/requests/img-2026-10-12-morning-studio_fifth-1917ae294656/binding.json',
}
def repair_fixture(role):
    store,j,cfg,pilot,e=fixture()
    proposal=json.loads(REPAIR_ENROLLMENT.read_text())
    e['current_schedule_adoptions']=copy.deepcopy(proposal['patch']['set']['current_schedule_adoptions'])
    assert len(e['current_schedule_adoptions'])==4
    assert e['current_schedule_adoptions'][adopt.MASTER]==json.loads(ENROLLMENT.read_text())['review_patch']['current_schedule_adoptions'][adopt.MASTER]
    store.evidence=lambda job:copy.deepcopy(e)
    chain=image_request.verify_chain('data/references/next-week-20261009/reuse-repairs-r111/'+adopt.JOB+'/'+REPAIR_BINDINGS[role],root=ROOT)
    return store,j,cfg,chain,e

class ExactRepairAdoption(unittest.TestCase):
    def test_exact_three_and_unchanged_pilot(self):
        for role in REPAIR_BINDINGS:
            with self.subTest(role=role):
                store,j,cfg,c,e=repair_fixture(role)
                binding,pin=adopt.verify(store,j,cfg,c)
                self.assertEqual(binding,e['source_binding'])
                self.assertEqual(pin,e['current_schedule_adoptions'][c['master_sha256']])
        store,j,cfg,c,e=repair_fixture('hero');pilot=fixture()[3];adopt.verify(store,j,cfg,pilot)
    def test_every_generation_pin_and_role_fail_closed(self):
        for role in REPAIR_BINDINGS:
            for key in ('role','request_id','request_sha256','contract_sha256','binding_sha256','master_sha256'):
                with self.subTest(role=role,key=key):
                    store,j,cfg,c,e=repair_fixture(role);c[key]='changed'
                    with self.assertRaisesRegex(ValueError,'outside exact reviewed'):
                        adopt.verify(store,j,cfg,c)
    def test_current_row_variant_binding_and_enrollment_fail_closed(self):
        for role in REPAIR_BINDINGS:
            for key in ('source_row','brief_revision','source_sha256','source_assignment'):
                store,j,cfg,c,e=repair_fixture(role);j[key]='changed'
                with self.assertRaisesRegex(ValueError,'current schedule changed|assignment changed'):
                    adopt.verify(store,j,cfg,c)
            for field in ('source_binding','source_schedule_binding'):
                store,j,cfg,c,e=repair_fixture(role);c['contract'][field]={}
                with self.assertRaisesRegex(ValueError,'present historical binding'):
                    adopt.verify(store,j,cfg,c)
            store,j,cfg,c,e=repair_fixture(role);e['size']='50 ml'
            with self.assertRaisesRegex(ValueError,'current authentic variant changed'):
                adopt.verify(store,j,cfg,c)
            store,j,cfg,c,e=repair_fixture(role);e['current_schedule_adoptions'].pop(c['master_sha256'])
            with self.assertRaisesRegex(ValueError,'explicit root enrollment missing'):
                adopt.verify(store,j,cfg,c)
            store,j,cfg,c,e=repair_fixture(role);e['current_schedule_adoptions'][c['master_sha256']]['sha256']='0'*64
            with self.assertRaisesRegex(ValueError,'proof bytes changed'):
                adopt.verify(store,j,cfg,c)
    def test_held_alternate_and_cross_enrolled_proof_rejected(self):
        store,j,cfg,c,e=repair_fixture('hero')
        alt=image_request.verify_chain('data/references/next-week-20261009/reuse-repairs-r111/'+adopt.JOB+'/studio_alt-compact-r2/requests/img-2026-10-12-morning-studio_alt-16c523596275/binding.json',root=ROOT)
        with self.assertRaisesRegex(ValueError,'explicit root enrollment missing'):
            adopt.verify(store,j,cfg,alt)
        store,j,cfg,c,e=repair_fixture('extra')
        hero=image_request.verify_chain('data/references/next-week-20261009/reuse-repairs-r111/'+adopt.JOB+'/'+REPAIR_BINDINGS['hero'],root=ROOT)
        e['current_schedule_adoptions'][c['master_sha256']]=e['current_schedule_adoptions'][hero['master_sha256']]
        with self.assertRaisesRegex(ValueError,'immutable generation changed'):
            adopt.verify(store,j,cfg,c)
    def test_revision_policy_and_claim_cannot_cross_branches(self):
        for role in ('studio','hero'):
            for field in ('revision','policy','historical_metadata_claim'):
                with self.subTest(role=role,field=field):
                    store,j,cfg,c,e=fixture() if role=='studio' else repair_fixture(role)
                    pin=e['current_schedule_adoptions'][c['master_sha256']]
                    proof=json.loads((ROOT/pin['path']).read_text())
                    if field=='revision':proof[field]='current-schedule-master-adoption-r2' if role=='studio' else 'current-schedule-master-adoption-r1'
                    else:
                        other=json.loads((ROOT/('data/references/next-week-20261009/current-schedule-adoption/bright-hero-repair04-r2.json' if role=='studio' else 'data/references/next-week-20261009/current-schedule-adoption/bright-studio-repair03-r1.json')).read_text())
                        proof['authorization'][field]=other['authorization'][field]
                    # Only a disposable proof is written; shared review/queue stays read-only.
                    with tempfile.TemporaryDirectory(prefix='adoption-test-') as d:
                        scratch=Path(d);reference=scratch/adopt.IDENTITY['reference_path'];reference.parent.mkdir(parents=True);reference.symlink_to(ROOT/adopt.IDENTITY['reference_path'])
                        store.root=scratch
                        p=scratch/'proof.json';p.write_text(json.dumps(proof))
                        e['current_schedule_adoptions'][c['master_sha256']]={'path':'proof.json','sha256':hashlib.sha256(p.read_bytes()).hexdigest()}
                        store.evidence=lambda job:copy.deepcopy(e)
                        with self.assertRaisesRegex(ValueError,'unsupported adoption revision|reuse authority missing'):
                            adopt.verify(store,j,cfg,c)
    def test_four_family_partial_pipeline_with_in_memory_enrollment(self):
        store,j,cfg,c,e=repair_fixture('hero');view=drive_delivery.get_job(store,adopt.JOB)
        coverage=view['delivery_coverage']
        self.assertEqual(coverage['released_ordinary_files'],28)
        self.assertEqual(coverage['released_cards'],8)
        self.assertFalse(view['photo_set_complete'])

if __name__=='__main__':unittest.main()

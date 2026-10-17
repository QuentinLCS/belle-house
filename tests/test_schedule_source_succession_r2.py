import copy,hashlib,json,shutil,sys,tempfile,unittest
from pathlib import Path
from unittest.mock import patch
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'scripts'))
import first_try_delivery as ftd
import schedule_source_succession as s

MASTER='722a51a54231bd6f8a4a34b81f84b4ef932728f2559c6fc25b139cfdc5b78f3a'
JOB='2026-10-19-morning'
BINDING=ROOT/'outputs/fifth-studio-r80/2026-10-19-morning/scene-contracts/requests/img-2026-10-19-morning-studio_fifth-4e5a31dd0083/binding.json'
PROOF='data/state/source-successions/2026-10-19-morning-studio_fifth-r2.json'
PATCH=ROOT/'data/state/source-successions/2026-10-19-morning-review-patch-proposal.json'
PRED='data/references/source-succession-r2/2026-10-19-morning/predecessor.xlsm'
SUCC='data/references/repetition-fix-20261012/source-succession/successor.xlsx'
BOX='assets/products/rolling-20261013/2026-10-19-morning/box-research-resume/'
FILES=(PRED,SUCC,PROOF,s.R2_GENERATIONS[MASTER]['product_intake']['path'],BOX+'sephora-2.png',BOX+'closed-box-reference-review.json')
MISSING=[p for p in (*FILES,'data/state/reviews/'+JOB+'.json','data/queue.json',str(BINDING.relative_to(ROOT))) if not (ROOT/p).is_file()]

class Store:
    def __init__(self,root):self.root=root

@unittest.skipIf(MISSING,'Local r2 fixtures missing: '+', '.join(MISSING))
class R2Succession(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        import image_request
        cls.chain=image_request.verify_chain(BINDING,root=ROOT,expected_master_sha256=MASTER)
        cls.cfg=json.loads((ROOT/'config/workflow.json').read_text())
        queue=json.loads((ROOT/'data/queue.json').read_text())
        cls.raw=[x for x in queue['jobs'] if x['id']==JOB][0]
        # Root's proposed patch is applied in memory only; shared reviews are never written here.
        cls.evidence={**json.loads((ROOT/'data/state/reviews'/(JOB+'.json')).read_text()),**json.loads(PATCH.read_text())['set']}

    def setUp(self):
        self.tmp=Path(tempfile.mkdtemp());self.addCleanup(shutil.rmtree,self.tmp)
        for rel in FILES:
            (self.tmp/rel).parent.mkdir(parents=True,exist_ok=True);shutil.copyfile(ROOT/rel,self.tmp/rel)
        self.contract=copy.deepcopy(self.chain['contract'])
        self.contract['product_intake_binding']={**self.contract['product_intake_binding'],'path':s.R2_GENERATIONS[MASTER]['product_intake']['path']}

    def j(self,**evidence):return {**self.raw,'evidence':{**copy.deepcopy(self.evidence),**evidence}}
    def ch(self,**k):return {**self.chain,'contract':self.contract,**k}
    def run_check(self,j=None,chain=None,cfg=None,root=None):
        return ftd._check_source_binding(Store(root or self.tmp),j or self.j(),chain or self.ch(),cfg or self.cfg)
    def rewrite_proof(self,mutate):
        p=self.tmp/PROOF;proof=json.loads(p.read_text());mutate(proof)
        p.chmod(0o644);b=json.dumps(proof,ensure_ascii=False).encode();p.write_bytes(b)
        return self.j(current_schedule_successions={MASTER:{'path':PROOF,'sha256':hashlib.sha256(b).hexdigest()}})
    def rejects(self,pattern,**k):
        with self.assertRaisesRegex(ValueError,pattern):self.run_check(**k)

    def test_exact_replay_against_real_project_returns_advisory(self):
        self.assertEqual(self.run_check(root=ROOT,chain=self.chain),s.ADVISORY_R2)
        self.assertEqual(hashlib.sha256((ROOT/PROOF).read_bytes()).hexdigest(),self.evidence['current_schedule_successions'][MASTER]['sha256'])

    def test_bound_request_stays_byte_identical(self):
        spec=s.R2_GENERATIONS[MASTER]
        for k in s.GENERATION_KEYS:self.assertEqual(self.chain[k],spec[k])

    def test_proof_rebuilds_byte_for_byte_from_pinned_workbooks(self):
        proof=json.loads((ROOT/PROOF).read_text())
        rebuilt=s.propose_r2(ROOT,self.cfg,MASTER,proof['predecessor']['workbook'],proof['successor']['workbook'],proof['authorization']['basis'])
        self.assertEqual(rebuilt,proof)
        self.assertIsNone(proof['predecessor']['raw_assignment']);self.assertEqual(proof['successor']['raw_assignment'],'Quentin')

    def test_wrong_master_or_request_rejected(self):
        self.rejects('product differs',chain=self.ch(master_sha256='0'*64))
        self.rejects('outside exact reviewed r2',chain=self.ch(request_sha256='0'*64))

    def test_enrollment_required(self):
        self.rejects('root enrollment missing',j=self.j(current_schedule_successions={}))

    def test_wrong_source_workbook_rejected(self):
        j=self.rewrite_proof(lambda p:p['predecessor'].update(workbook={'path':SUCC,'sha256':s.SUCCESSOR['sha256']}))
        self.rejects('workbook pin differs',j=j)
        j=self.rewrite_proof(lambda p:p['predecessor'].update(source_file_id=s.SUCCESSOR['source_file_id']))
        self.rejects('source identity differs',j=j)

    def test_wrong_identity_rejected(self):
        self.rejects('concentration differs',j=self.j(concentration='Extrait de Parfum'))
        self.rejects('size differs',j=self.j(size='50 ml'))
        self.rejects('bottle references differ',j=self.j(bottle_references={}))
        self.contract['product']='KAYALI Vanilla | 28 100 ml'
        self.rejects('legacy product string differs')

    def refs(self,mutate):
        refs=copy.deepcopy(self.evidence['bottle_references']);mutate(refs);return self.j(bottle_references=refs)

    def test_intake_references_unchanged_still_accepted(self):
        intake=json.loads((ROOT/s.R2_GENERATIONS[MASTER]['product_intake']['path']).read_text())
        self.assertEqual(self.run_check(j=self.j(bottle_references=intake['bottle_references'])),s.ADVISORY_R2)

    def test_appended_reviewed_closed_box_accepted(self):
        views=self.evidence['bottle_references']['views']
        self.assertGreater(len(views),1);self.assertEqual(views[-1]['object'],'packaging')
        self.assertEqual(self.run_check(),s.ADVISORY_R2)

    def test_original_view_alteration_or_removal_rejected(self):
        self.rejects('original views changed',j=self.refs(lambda r:r['views'][0].update(sha256='0'*64)))
        self.rejects('original views changed',j=self.refs(lambda r:r['views'][0]['inspected_details'].append('Different cap')))
        self.rejects('original views changed',j=self.refs(lambda r:r['views'].pop(0)))
        self.rejects('original views changed',j=self.refs(lambda r:r['views'].reverse()))
        self.rejects('original views changed',j=self.refs(lambda r:r['missing_views'].remove('side')))

    def test_identity_material_capability_changes_rejected(self):
        for key,value in (('product','KAYALI Vanilla | 28'),('material_assessment',{}),('supported_shots',['uncapped spray']),('revision','x')):
            self.rejects('bottle references differ',j=self.refs(lambda r:r.update({key:value})))
        self.rejects('bottle references differ',j=self.refs(lambda r:r.update(extra=1)))

    def test_appended_view_must_be_reviewed_exact_closed_packaging(self):
        box=lambda **k:(lambda r:r['views'][-1].update(k))
        self.rejects('not exact closed packaging',j=self.refs(box(object='bottle')))
        self.rejects('not exact closed packaging',j=self.refs(box(packaging_state='open_tray')))
        self.rejects('not exact closed packaging',j=self.refs(box(size='50 ml')))
        self.rejects('duplicates a reference',j=self.refs(lambda r:r['views'].append(copy.deepcopy(r['views'][0]) | {'object':'packaging','packaging_state':'closed_assembled'})))
        self.rejects('appended view bytes differ',j=self.refs(box(sha256='0'*64)))
        self.rejects('review missing',j=self.refs(lambda r:r['views'][-1].pop('closed_reference_review')))
        review=self.tmp/BOX/'closed-box-reference-review.json';data=json.loads(review.read_text());data['outcome']='fail'
        b=json.dumps(data).encode();review.write_bytes(b)
        self.rejects('not independently passed',j=self.refs(box(closed_reference_review={'path':BOX+'closed-box-reference-review.json','sha256':hashlib.sha256(b).hexdigest()})))

    REVIEW=BOX+'closed-box-reference-review.json'
    def rewrite_review(self,mutate):
        p=self.tmp/self.REVIEW;data=json.loads((ROOT/self.REVIEW).read_text());mutate(data)
        b=json.dumps(data,ensure_ascii=False).encode();p.write_bytes(b)
        return self.refs(lambda r:r['views'][-1].update(closed_reference_review={'path':self.REVIEW,'sha256':hashlib.sha256(b).hexdigest()}))
    def entry(self,**k):return lambda d:d['closed_reference_reviews'][0].update(k)

    def test_unrelated_box_cannot_borrow_same_job_review(self):
        rel=BOX+'unrelated-100ml-box.png';(self.tmp/rel).write_bytes(b'unrelated 100 ml packaging')
        sha=hashlib.sha256(b'unrelated 100 ml packaging').hexdigest()
        def borrow(r):
            v=copy.deepcopy(r['views'][-1]);v.update(id='unrelated-100ml-box',path=rel,sha256=sha);r['views'].append(v)
        self.rejects('review does not cover this exact view',j=self.refs(borrow))
        def swap(r):r['views'][-1].update(path=rel,sha256=sha)
        self.rejects('review does not cover this exact view',j=self.refs(swap))

    def test_altered_review_entry_rejected(self):
        self.rejects('does not cover this exact view',j=self.rewrite_review(lambda d:d['closed_reference_reviews'][0]['reference'].update(sha256='0'*64)))
        self.rejects('does not cover this exact view',j=self.rewrite_review(lambda d:d['closed_reference_reviews'][0]['reference'].update(path=BOX+'sephora-1.png')))
        self.rejects('does not cover this exact view',j=self.rewrite_review(lambda d:d['closed_reference_reviews'].append(copy.deepcopy(d['closed_reference_reviews'][0]))))
        for k,v in (('outcome','fail'),('independent_review',False),('packaging_state','open_tray'),('actual_reference_inspected',False),('closure_inferred_from_split',True)):
            self.rejects('not an inspected closed pass',j=self.rewrite_review(self.entry(**{k:v})))
        for k,v in (('size','50 ml'),('concentration','Extrait de Parfum'),('product','KAYALI Vanilla | 28'),('set_product','KAYALI Déjà Vu White Flower | 57 Eau de Parfum 50 ml')):
            self.rejects('identity differs from verified intake',j=self.rewrite_review(self.entry(**{k:v})))
        for k in s.REVIEW_LINK_KEYS:
            self.rejects('provenance differs',j=self.rewrite_review(self.entry(**{k:'https://example.invalid/other'})))
        self.rejects('not independently passed',j=self.rewrite_review(lambda d:d.update(job='2026-10-20-morning')))
        for bad in ({},{'0':1},'x',[]):
            self.rejects('does not cover this exact view',j=self.rewrite_review(lambda d:d.update(closed_reference_reviews=bad)))
        def minimal(d):
            for k in list(d):
                if k not in ('job','outcome','independent_review'):d.pop(k)
        self.rejects('does not cover this exact view',j=self.rewrite_review(minimal))
        self.rejects('not an inspected closed pass',j=self.rewrite_review(lambda d:d['closed_reference_reviews'].__setitem__(0,{'reference':d['closed_reference_reviews'][0]['reference']})))

    def test_pinned_file_rejects_symlink_ancestor_and_escape(self):
        (self.tmp/'assets/alias').symlink_to(self.tmp/BOX,target_is_directory=True)
        alias='assets/alias/sephora-2.png'
        self.rejects('appended view bytes differ',j=self.refs(lambda r:r['views'][-1].update(path=alias)))
        rev=self.refs(lambda r:r['views'][-1]['closed_reference_review'].update(path='assets/alias/closed-box-reference-review.json'))
        self.rejects('review missing',j=rev)
        self.rejects('appended view bytes differ',j=self.refs(lambda r:r['views'][-1].update(path='assets/../'+BOX+'sephora-2.png')))
        self.rejects('appended view bytes differ',j=self.refs(lambda r:r['views'][-1].update(path=str(self.tmp/BOX/'sephora-2.png'))))

    def test_current_binding_and_assignment_must_match(self):
        self.rejects('current reviewed/queue binding differs',j=self.j(source_binding={**self.evidence['source_binding'],'source_row':92}))
        j=self.j();j['source_assignment']={**j['source_assignment'],'raw_assignment':'Simon'}
        self.rejects('current assignment differs',j=j)

    def test_semantic_shared_field_change_rejected(self):
        real=s._raw_cells
        def changed(path,tab,row):
            out=real(path,tab,row)
            if tab==s.SUCCESSOR['source_tab']:out['Marketer Action']='Use a summer beach angle.'
            return out
        j=self.rewrite_proof(lambda p:p['successor']['raw_cells'].update({'Marketer Action':'Use a summer beach angle.'}))
        with patch.object(s,'_raw_cells',side_effect=changed):self.rejects('shared source field changed',j=j)

    def test_unwhitelisted_header_delta_rejected(self):
        real=s._raw_cells
        def extra(path,tab,row):
            out=real(path,tab,row)
            if tab==s.SUCCESSOR['source_tab']:out['Notes']='New Halloween note'
            return out
        j=self.rewrite_proof(lambda p:p['successor']['raw_cells'].update({'Notes':'New Halloween note'}))
        with patch.object(s,'_raw_cells',side_effect=extra):self.rejects('raw header delta outside whitelist',j=j)

    def test_pinned_snapshot_must_equal_live_parse(self):
        j=self.rewrite_proof(lambda p:p['predecessor']['raw_cells'].update({'Status':'Done'}))
        self.rejects('differs from pinned snapshot',j=j)

    def test_old_assignment_must_be_absent(self):
        real=s._scoped_r2
        def present(path,cfg,ident,job,day):
            row,a,h=real(path,cfg,ident,job,day)
            return (row,'Quentin','Graphic Task ') if ident is s.R2_PREDECESSOR else (row,a,h)
        j=self.rewrite_proof(lambda p:p['predecessor'].update(raw_assignment='Quentin'))
        with patch.object(s,'_scoped_r2',side_effect=present):self.rejects('predecessor assignment must be absent',j=j)

    def test_no_retry_or_pass_claim_allowed(self):
        self.rejects('advisory differs',j=self.rewrite_proof(lambda p:p['creative_advisory'].update(retry_authorized=True)))
        self.rejects('advisory differs',j=self.rewrite_proof(lambda p:p['creative_advisory'].update(quality_pass_claimed=True)))

    def test_verification_writes_nothing(self):
        before={p:(p.stat().st_mtime_ns,p.read_bytes()) for p in self.tmp.rglob('*') if p.is_file()}
        self.run_check()
        self.assertEqual(before,{p:(p.stat().st_mtime_ns,p.read_bytes()) for p in self.tmp.rglob('*') if p.is_file()})

class Routing(unittest.TestCase):
    """No generic bypass; r1 routing and constants unchanged."""
    def contract(self,product):
        return {'product':product,'product_type':'perfume','source_schedule_binding':{'job':'2026-10-17-morning'}}
    def j(self,**ev):
        return {'id':'2026-10-17-morning','product_type':'perfume','evidence':{'product_type':'perfume','product_name':'Jo Malone English Pear & Freesia','concentration':'Cologne','size':'100 ml',**ev}}

    def test_legacy_product_outside_r2_keeps_original_error(self):
        chain={'master_sha256':'2172c40032d2edff0558e9253afe2945b1cb420df70e21fe59d0f405f628703a','contract':self.contract('Jo Malone English Pear & Freesia 100 ml')}
        with patch.object(s,'verify_r2') as r2,self.assertRaisesRegex(ValueError,'product differs from current perfume evidence'):
            ftd._check_source_binding(Store(ROOT),self.j(),chain,{})
        r2.assert_not_called()

    def test_r1_master_routes_to_r1_verify_only(self):
        m='2172c40032d2edff0558e9253afe2945b1cb420df70e21fe59d0f405f628703a'
        chain={'master_sha256':m,'contract':self.contract('Jo Malone English Pear & Freesia Cologne 100 ml')}
        with patch.object(s,'verify',return_value=({},{})) as r1,patch.object(s,'verify_r2') as r2:
            self.assertIsNone(ftd._check_source_binding(Store(ROOT),self.j(current_schedule_successions={m:{}}),chain,{}))
        r1.assert_called_once();r2.assert_not_called()

    def test_r1_rejects_r2_master(self):
        chain={k:'x' for k in s.GENERATION_KEYS}|{'master_sha256':MASTER,'contract':{}}
        with self.assertRaisesRegex(ValueError,'outside exact reviewed succession'):s.verify(Store(ROOT),{'id':JOB,'evidence':{}},{},chain)

    def test_r1_pins_unchanged(self):
        self.assertEqual(s.REVISION,'schedule-source-succession-r1')
        self.assertEqual(s.PREDECESSOR['sha256'],'c1bd94f9589d51ac5f656a26f901b7cc714c143877fed56d358ea34bc341efa5')
        self.assertEqual(set(s.GENERATIONS),{'2172c40032d2edff0558e9253afe2945b1cb420df70e21fe59d0f405f628703a','55ff2b22603b5da1e5e672c25a2c7adeb4242e972d79e67c63071a76eccca820'})
        self.assertEqual(set(s.R2_GENERATIONS),{MASTER,*RETAINED.values()})
        self.assertEqual(s.R2_GENERATIONS[MASTER]['advisory'],s.ADVISORY_R2)
        self.assertFalse(set(s.GENERATIONS)&set(s.R2_GENERATIONS))

# Retained current studio_fifth masters allowlisted beside Deja; proofs are the job-local root handoff proposals.
RETAINED={'2026-10-19-evening':'5301353b8ceb482cab5d200a8b138b4574c68d2dc9c0c12aaf05dd31488a0672','2026-10-20-morning':'75007e02ae7b6dc33ce04bf49a5ad5cab7e2d051baa2570734e873357ca52e79',
 '2026-10-20-evening':'c32f99803fbb1b76b1b6d62d83b8cc3d8be3bd3cbfb746f2a39edb495949b15a','2026-10-21-morning':'56ae1ba67f7a5d2f7d041d9358897262dba13eec4180abf9098b4002ae792edc'}
HANDOFF='outputs/rolling-20261013/{}/source-succession-resume/'
def _retained_files(job):
    spec=s.R2_GENERATIONS[RETAINED[job]];ev=json.loads((ROOT/'data/state/reviews'/(job+'.json')).read_text()) if (ROOT/'data/state/reviews'/(job+'.json')).is_file() else {}
    box=((ev.get('bottle_references') or {}).get('views') or [{}])[-1]
    return (PRED,SUCC,spec['product_intake']['path'],spec['contract_path'],box.get('path') or '-',(box.get('closed_reference_review') or {}).get('path') or '-',
        HANDOFF.format(job)+'source-succession-r2.PROPOSAL.json',HANDOFF.format(job)+'review-enrollment-patch.CONDITIONAL.PROPOSAL.json','data/state/reviews/'+job+'.json','data/queue.json')
RMISSING=[p for job in RETAINED for p in _retained_files(job) if not (ROOT/p).is_file()]

@unittest.skipIf(RMISSING,'Local retained-fifth fixtures missing: '+', '.join(RMISSING))
class RetainedFifthSuccession(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        import image_request
        cls.cfg=json.loads((ROOT/'config/workflow.json').read_text())
        queue={x['id']:x for x in json.loads((ROOT/'data/queue.json').read_text())['jobs']}
        cls.cases={}
        for job,master in RETAINED.items():
            spec=s.R2_GENERATIONS[master]
            binding=ROOT/Path(spec['contract_path']).parent/'requests'/spec['request_id']/'binding.json'
            chain=image_request.verify_chain(binding,root=ROOT,expected_master_sha256=master)
            patch_set=json.loads((ROOT/HANDOFF.format(job)/'review-enrollment-patch.CONDITIONAL.PROPOSAL.json').read_text())['set']
            # Root's conditional patch is applied in memory only; shared reviews are never written here.
            cls.cases[job]={'master':master,'spec':spec,'chain':chain,'raw':queue[job],'files':_retained_files(job),
                'evidence':{**json.loads((ROOT/'data/state/reviews'/(job+'.json')).read_text()),**patch_set}}

    def setUp(self):
        self.tmp=Path(tempfile.mkdtemp());self.addCleanup(shutil.rmtree,self.tmp)
        for job,c in self.cases.items():
            for rel in c['files']:
                (self.tmp/rel).parent.mkdir(parents=True,exist_ok=True);shutil.copyfile(ROOT/rel,self.tmp/rel)
        # Install each proof with the canonical in-root intake pin; the recorded spelling is tested separately.
        self.desc={job:self.write_proof(job,lambda p:None) for job in RETAINED}

    def case(self,job):return self.cases[job]
    def j(self,job,**evidence):
        c=self.case(job);return {**c['raw'],'evidence':{**copy.deepcopy(c['evidence']),'current_schedule_successions':{c['master']:self.desc[job]},**evidence}}
    def ch(self,_job,**k):
        c=self.case(_job);contract=copy.deepcopy(c['chain']['contract'])
        # The historical contract pins its intake by absolute path; the temp root holds the same bytes relatively.
        contract['product_intake_binding']={**contract['product_intake_binding'],'path':c['spec']['product_intake']['path']}
        return {**c['chain'],'contract':contract,**k}
    def run_check(self,job,j=None,chain=None,root=None):
        return ftd._check_source_binding(Store(root or self.tmp),j or self.j(job),chain or self.ch(job),self.cfg)
    def rejects(self,job,pattern,**k):
        with self.assertRaisesRegex(ValueError,pattern):self.run_check(job,**k)
    def refs(self,job,mutate):
        refs=copy.deepcopy(self.case(job)['evidence']['bottle_references']);mutate(refs);return self.j(job,bottle_references=refs)
    def write_proof(self,job,mutate):
        c=self.case(job);rel=c['evidence']['current_schedule_successions'][c['master']]['path']
        proof=json.loads((ROOT/HANDOFF.format(job)/'source-succession-r2.PROPOSAL.json').read_text())
        proof['identity']['product_intake']=dict(c['spec']['product_intake']);mutate(proof)
        p=self.tmp/rel;p.parent.mkdir(parents=True,exist_ok=True);b=json.dumps(proof,ensure_ascii=False).encode();p.write_bytes(b)
        return {'path':rel,'sha256':hashlib.sha256(b).hexdigest()}
    def rewrite_proof(self,job,mutate):
        return self.j(job,current_schedule_successions={self.case(job)['master']:self.write_proof(job,mutate)})

    def test_all_four_retained_fifths_verify_with_their_advisory(self):
        for job in RETAINED:
            with self.subTest(job=job):
                self.assertEqual(self.run_check(job),self.case(job)['spec']['advisory'])
                self.assertEqual(self.case(job)['evidence']['bottle_references']['views'][-1]['object'],'bottle_and_packaging')
        self.assertIn('support_plate_clipped_at_master_top',s.R2_GENERATIONS[RETAINED['2026-10-21-morning']]['advisory'])

    def test_bound_requests_stay_byte_identical(self):
        for job,c in self.cases.items():
            with self.subTest(job=job):
                for k in s.GENERATION_KEYS:self.assertEqual(c['chain'][k],c['spec'][k])
                self.assertEqual(hashlib.sha256((ROOT/c['spec']['contract_path']).read_bytes()).hexdigest(),c['spec']['contract_sha256'])

    def test_proposals_rebuild_from_pinned_workbooks(self):
        for job,c in self.cases.items():
            with self.subTest(job=job):
                proof=json.loads((ROOT/HANDOFF.format(job)/'source-succession-r2.PROPOSAL.json').read_text())
                rebuilt=s.propose_r2(ROOT,self.cfg,c['master'],proof['predecessor']['workbook'],proof['successor']['workbook'],proof['authorization']['basis'])
                # Earlier handoffs recorded the same pinned intake by absolute path; only that spelling may differ.
                self.assertEqual(rebuilt['identity']['product_intake'],c['spec']['product_intake'])
                self.assertEqual((ROOT/proof['identity']['product_intake']['path']).resolve(),(ROOT/c['spec']['product_intake']['path']).resolve())
                for side in (rebuilt,proof):side['identity'].pop('product_intake')
                self.assertEqual(rebuilt,proof)

    def test_other_job_master_or_unlisted_master_rejected(self):
        a,b='2026-10-19-evening','2026-10-20-morning'
        self.rejects(a,'outside exact reviewed r2',chain=self.ch(a,master_sha256=RETAINED[b]))
        self.rejects(a,'outside exact reviewed r2',chain=self.ch(a,request_sha256='0'*64))
        self.rejects(a,'product differs',chain=self.ch(a,master_sha256='0'*64))
        self.rejects(a,'outside exact reviewed r2',j=self.j(b),chain=self.ch(b,job=a))

    def test_wrong_source_rejected(self):
        for job in RETAINED:
            with self.subTest(job=job):
                ev=self.case(job)['evidence']
                self.rejects(job,'current reviewed/queue binding differs',j=self.j(job,source_binding={**ev['source_binding'],'source_row':self.case(job)['spec']['rows'][0]}))
                self.rejects(job,'root enrollment missing',j=self.j(job,current_schedule_successions={}))
                self.rejects(job,'row/brief succession differs',j=self.rewrite_proof(job,lambda p:p['successor']['binding'].update(brief_revision='0'*64)))
                self.rejects(job,'differs from pinned snapshot',j=self.rewrite_proof(job,lambda p:p['predecessor']['raw_cells'].update({'Status':'Done'})))
                self.rejects(job,'advisory differs',j=self.rewrite_proof(job,lambda p:p['creative_advisory'].update(retry_authorized=True)))

    def test_recorded_absolute_intake_pin_resolving_to_spec_accepted(self):
        for job in RETAINED:
            with self.subTest(job=job):
                pin=self.case(job)['spec']['product_intake']
                self.assertEqual(self.run_check(job,j=self.rewrite_proof(job,lambda p:p['identity']['product_intake'].update(path=str(self.tmp/pin['path'])))),self.case(job)['spec']['advisory'])

    def test_proof_intake_pin_must_resolve_to_spec(self):
        job='2026-10-20-evening';other=s.R2_GENERATIONS[RETAINED['2026-10-20-morning']]['product_intake']
        self.rejects(job,'identity pins differ',j=self.rewrite_proof(job,lambda p:p['identity']['product_intake'].update(path=other['path'])))
        self.rejects(job,'identity pins differ',j=self.rewrite_proof(job,lambda p:p['identity']['product_intake'].update(sha256=other['sha256'])))
        self.rejects(job,'identity pins differ',j=self.rewrite_proof(job,lambda p:p['identity']['product_intake'].update(extra=1)))

    def test_appended_view_object_and_state_still_strict(self):
        box=lambda **k:(lambda r:r['views'][-1].update(k))
        for job in RETAINED:
            with self.subTest(job=job):
                for bad in ('bottle','bottle_and_box','packaging_and_bottle',None):
                    self.rejects(job,'not exact closed packaging',j=self.refs(job,box(object=bad)))
                self.rejects(job,'not exact closed packaging',j=self.refs(job,box(packaging_state='open_tray')))
                self.rejects(job,'not exact closed packaging',j=self.refs(job,box(size='50 ml')))
                self.rejects(job,'not exact closed packaging',j=self.refs(job,box(use='republish')))
                self.rejects(job,'appended view bytes differ',j=self.refs(job,box(sha256='0'*64)))
                self.rejects(job,'review missing',j=self.refs(job,lambda r:r['views'][-1].pop('closed_reference_review')))
                self.rejects(job,'original views changed',j=self.refs(job,lambda r:r['views'][0].update(object='bottle_and_packaging')))

    def test_combined_view_cannot_borrow_another_jobs_review(self):
        a,b='2026-10-20-morning','2026-10-20-evening'
        other=self.case(b)['evidence']['bottle_references']['views'][-1]['closed_reference_review']
        self.rejects(a,'not independently passed',j=self.refs(a,lambda r:r['views'][-1].update(closed_reference_review=copy.deepcopy(other))))
        def swap(r):
            v=self.case(b)['evidence']['bottle_references']['views'][-1];r['views'][-1].update(path=v['path'],sha256=v['sha256'])
        self.rejects(a,'review does not cover this exact view',j=self.refs(a,swap))

    def rewrite_review(self,job,mutate):
        v=self.case(job)['evidence']['bottle_references']['views'][-1];rel=v['closed_reference_review']['path']
        data=json.loads((ROOT/rel).read_text());mutate(data)
        b=json.dumps(data,ensure_ascii=False).encode();(self.tmp/rel).write_bytes(b)
        return self.refs(job,lambda r:r['views'][-1].update(closed_reference_review={'path':rel,'sha256':hashlib.sha256(b).hexdigest()}))

    def test_combined_view_review_checks_unchanged(self):
        for job in RETAINED:
            v=self.case(job)['evidence']['bottle_references']['views'][-1]
            def entry(**k):
                def m(d):
                    hits=[e for e in d['closed_reference_reviews'] if e.get('reference')=={'path':v['path'],'sha256':v['sha256']}]
                    self.assertEqual(len(hits),1);hits[0].update(k)
                return m
            with self.subTest(job=job):
                for k,val in (('outcome','fail'),('independent_review',False),('packaging_state','open_tray'),('actual_reference_inspected',False),('closure_inferred_from_split',True)):
                    self.rejects(job,'not an inspected closed pass',j=self.rewrite_review(job,entry(**{k:val})))
                for k,val in (('size','50 ml'),('concentration','Extrait de Parfum'),('product','KAYALI Vanilla | 28')):
                    self.rejects(job,'identity differs from verified intake',j=self.rewrite_review(job,entry(**{k:val})))
                for k in s.REVIEW_LINK_KEYS:
                    self.rejects(job,'provenance differs',j=self.rewrite_review(job,entry(**{k:'https://example.invalid/other'})))
                self.rejects(job,'not independently passed',j=self.rewrite_review(job,lambda d:d.update(outcome='fail')))
                self.rejects(job,'not independently passed',j=self.rewrite_review(job,lambda d:d.update(job='2026-10-19-morning')))

    def test_verification_writes_nothing(self):
        before={p:(p.stat().st_mtime_ns,p.read_bytes()) for p in self.tmp.rglob('*') if p.is_file()}
        for job in RETAINED:self.run_check(job)
        self.assertEqual(before,{p:(p.stat().st_mtime_ns,p.read_bytes()) for p in self.tmp.rglob('*') if p.is_file()})

if __name__=='__main__':unittest.main()

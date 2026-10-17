"""r3: the four exact retained Cartier Trinity B6068115 masters under the row 95 -> row 96 succession.

Isolated fixtures: the immutable contracts, current review and appended reference bytes are copied read-only into a
temporary root; workbook parsing is stubbed with the queue's recorded rows. Nothing in the project is written.
"""
import copy,hashlib,json,shutil,sys,tempfile,unittest
from pathlib import Path
from unittest.mock import patch
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'scripts'))
import first_try_delivery as ftd
import schedule_source_succession as s

JOB=s.R3_JOB
MASTERS={spec['role']:m for m,spec in s.R3_GENERATIONS.items()}
REVIEW='data/state/reviews/'+JOB+'.json'
PRED={'path':'data/references/source-succession-r3/'+JOB+'/predecessor.xlsm','sha256':s.R3_PREDECESSOR['sha256']}
SUCC={'path':'data/references/repetition-fix-20261012/source-succession/successor.xlsx','sha256':s.SUCCESSOR['sha256']}
PROOF='data/state/source-successions/'+JOB+'-{}-r3.json'
BASIS='Root-reviewed retained Cartier four under equal row 95/96 brief and source columns.'
MISSING=[p for p in (REVIEW,'data/queue.json',*(spec['contract_path'] for spec in s.R3_GENERATIONS.values())) if not (ROOT/p).is_file()]

class Store:
    def __init__(self,root):self.root=root

def _fake_pinned(root,d,sha):
    s.require(isinstance(d,dict) and set(d)=={'path','sha256'} and d['sha256']==sha,'workbook pin differs')
    return Path('/fixture')/sha

@unittest.skipIf(MISSING,'Local Cartier r3 fixtures missing: '+', '.join(MISSING))
class CartierRetained(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        queue=json.loads((ROOT/'data/queue.json').read_text())
        cls.raw=[x for x in queue['jobs'] if x['id']==JOB][0]
        cls.review=json.loads((ROOT/REVIEW).read_text())
        cls.contracts={}
        for m,spec in s.R3_GENERATIONS.items():
            b=(ROOT/spec['contract_path']).read_bytes()
            assert hashlib.sha256(b).hexdigest()==spec['contract_sha256'],'immutable contract bytes differ: '+spec['contract_path']
            cls.contracts[m]=b
        n=len(json.loads(cls.contracts[MASTERS['hero']])['jewelry_identity']['references'])
        cls.appended=[r['path'] for r in cls.review['jewelry_identity']['references'][n:]]

    def setUp(self):
        self.tmp=Path(tempfile.mkdtemp());self.addCleanup(shutil.rmtree,self.tmp)
        for m,spec in s.R3_GENERATIONS.items():self.put(spec['contract_path'],self.contracts[m])
        for rel in self.appended:self.put(rel,(ROOT/rel).read_bytes())
        source=copy.deepcopy(self.raw['source'])
        self.rows={s.R3_PREDECESSOR['sha256']:{'id':JOB,'source_row':95,'date':self.raw['date'],'slot':self.raw['slot'],'product':self.raw['product'],'brief_revision':self.raw['brief_revision'],'source':copy.deepcopy(source)},
            s.SUCCESSOR['sha256']:{'id':JOB,'source_row':96,'date':self.raw['date'],'slot':self.raw['slot'],'product':self.raw['product'],'brief_revision':self.raw['brief_revision'],'source':copy.deepcopy(source)}}
        self.assignments={s.R3_PREDECESSOR['sha256']:(None,None),s.SUCCESSOR['sha256']:('Quentin','Graphic Task ')}
        self.cells={s.R3_PREDECESSOR['source_tab']:dict(source),s.SUCCESSOR['source_tab']:{**source,'Graphic Task ':'Quentin'}}
        for target,fake in (('_pinned',_fake_pinned),('_scoped_r2',self.fake_scoped),('_raw_cells',self.fake_cells)):
            p=patch.object(s,target,side_effect=fake);p.start();self.addCleanup(p.stop)
        self.cfg={'source_file_id':s.SUCCESSOR['source_file_id'],'source_tab':s.SUCCESSOR['source_tab']}
        self.evidence={**copy.deepcopy(self.review),'source_binding':{'job':JOB,'source_row':96,'brief_revision':s.R3_BRIEF,'source_sha256':s.SUCCESSOR['sha256'],'source_file_id':s.SUCCESSOR['source_file_id']}}
        self.evidence['current_schedule_successions']={m:self.write_proof(m) for m in s.R3_GENERATIONS}

    def put(self,rel,data):
        p=self.tmp/rel;p.parent.mkdir(parents=True,exist_ok=True);p.write_bytes(data)
    def fake_scoped(self,path,cfg,ident,job,day):
        a,h=self.assignments[ident['sha256']];return copy.deepcopy(self.rows[ident['sha256']]),a,h
    def fake_cells(self,path,tab,row):return dict(self.cells[tab])
    def write_proof(self,master,mutate=None,evidence=None,rel=None):
        proof=s.propose_r3(self.tmp,self.cfg,master,dict(PRED),dict(SUCC),evidence or self.evidence,BASIS)
        if mutate:mutate(proof)
        rel=rel or PROOF.format(s.R3_GENERATIONS[master]['role']);b=json.dumps(proof,ensure_ascii=False).encode();self.put(rel,b)
        return {'path':rel,'sha256':hashlib.sha256(b).hexdigest()}
    def chain(self,master,**k):
        spec=s.R3_GENERATIONS[master]
        return {**{x:spec[x] for x in s.GENERATION_KEYS},'contract':json.loads(self.contracts[master]),**k}
    def j(self,**evidence):return {**copy.deepcopy(self.raw),'evidence':{**copy.deepcopy(self.evidence),**evidence}}
    def run_check(self,master=None,j=None,chain=None,cfg=None):
        master=master or MASTERS['studio_alt']
        return ftd._check_source_binding(Store(self.tmp),j or self.j(),chain or self.chain(master),cfg or self.cfg)
    def rejects(self,pattern,**k):
        with self.assertRaisesRegex(ValueError,pattern):self.run_check(**k)
    def reproof(self,mutate,master=None):
        # Each negative probe gets its own proof file so the canonical enrolled proof stays byte-identical for later probes.
        master=master or MASTERS['studio_alt'];self.probes=getattr(self,'probes',0)+1
        rel=PROOF.format(s.R3_GENERATIONS[master]['role']).replace('.json','-probe{}.json'.format(self.probes))
        return self.j(current_schedule_successions={**self.evidence['current_schedule_successions'],master:self.write_proof(master,mutate,rel=rel)})

    # Positive

    def test_all_four_retained_masters_verify_with_advisory(self):
        for role,m in MASTERS.items():
            with self.subTest(role=role):self.assertEqual(self.run_check(master=m),s.ADVISORY_R3)
        self.assertEqual(MASTERS['studio_alt'],'cc0590622f71d6cbadff3732d96f33952a30070ffeec21e8c31ff00caffad3ff')
        self.assertEqual(set(MASTERS),{'hero','studio','extra','studio_alt'})

    def test_enriched_identity_appends_only_official_references(self):
        proof=s.propose_r3(self.tmp,self.cfg,MASTERS['hero'],dict(PRED),dict(SUCC),self.evidence,BASIS)
        self.assertEqual(proof['identity']['appended_reference_ids'],['cartier-b6068115-worn-02','cartier-b6068115-worn-03'])
        self.assertNotEqual(proof['identity']['historical_identity_sha256'],proof['identity']['current_identity_sha256'])

    def test_unenriched_identity_with_its_own_proof_accepted(self):
        hist=json.loads(self.contracts[MASTERS['studio']])['jewelry_identity']
        ev={**self.evidence,'jewelry_identity':copy.deepcopy(hist)}
        m=MASTERS['studio'];desc=self.write_proof(m,evidence=ev)
        self.assertEqual(self.run_check(master=m,j=self.j(jewelry_identity=copy.deepcopy(hist),current_schedule_successions={m:desc})),s.ADVISORY_R3)

    def test_predecessor_with_quentin_assignment_column_accepted(self):
        self.assignments[s.R3_PREDECESSOR['sha256']]=('Quentin','Graphic Task')
        self.cells[s.R3_PREDECESSOR['source_tab']]['Graphic Task']='Quentin'
        m=MASTERS['extra'];j=self.j(current_schedule_successions={m:self.write_proof(m)})
        self.assertEqual(self.run_check(master=m,j=j),s.ADVISORY_R3)

    def test_verification_writes_nothing(self):
        before={p:(p.stat().st_mtime_ns,p.read_bytes()) for p in self.tmp.rglob('*') if p.is_file()}
        for m in MASTERS.values():self.run_check(master=m)
        self.assertEqual(before,{p:(p.stat().st_mtime_ns,p.read_bytes()) for p in self.tmp.rglob('*') if p.is_file()})

    # Exact generation and proof pins

    def test_generation_pins_exact(self):
        m=MASTERS['studio_alt']
        for k in ('request_sha256','contract_sha256','binding_sha256','request_id'):
            with self.subTest(k=k):self.rejects('outside exact reviewed r3',chain=self.chain(m,**{k:'0'*64}))
        self.rejects('outside exact reviewed r3',chain=self.chain(m,role='studio'))
        self.rejects('outside exact reviewed r3',chain=self.chain(m,master_sha256=MASTERS['hero']))
        self.rejects('outside exact reviewed r3',j={**self.j(),'id':'2026-10-19-morning'},chain=self.chain(m,job='2026-10-19-morning'))

    def test_unlisted_jewelry_master_keeps_original_checks(self):
        with patch.object(s,'verify_r3') as r3,self.assertRaisesRegex(ValueError,'jewelry_identity differs|product name differs'):
            self.run_check(chain=self.chain(MASTERS['hero'],master_sha256='0'*64))
        r3.assert_not_called()

    def test_enrollment_and_proof_bytes_required(self):
        self.rejects('root enrollment missing',j=self.j(current_schedule_successions={}))
        m=MASTERS['studio_alt'];desc=dict(self.evidence['current_schedule_successions'][m],sha256='0'*64)
        self.rejects('proof missing, outside project or bytes changed',j=self.j(current_schedule_successions={m:desc}))
        desc=dict(self.evidence['current_schedule_successions'][m],path='../'+self.evidence['current_schedule_successions'][m]['path'])
        self.rejects('proof missing, outside project or bytes changed',j=self.j(current_schedule_successions={m:desc}))

    def test_proof_for_other_master_or_revision_rejected(self):
        m=MASTERS['studio_alt'];other=self.evidence['current_schedule_successions'][MASTERS['extra']]
        self.rejects('unsupported proof or changed generation',j=self.j(current_schedule_successions={m:other}))
        self.rejects('unsupported proof or changed generation',j=self.reproof(lambda p:p.update(revision=s.REVISION_R2)))
        self.rejects('unsupported proof or changed generation',j=self.reproof(lambda p:p.update(extra=1)))

    # Source row, workbook, brief and assignment

    def test_historical_source_binding_shape_and_pins(self):
        c=self.chain(MASTERS['studio_alt']);c['contract']['source_binding']['source_row']=96
        self.rejects('historical binding differs',chain=c)
        c=self.chain(MASTERS['studio_alt']);c['contract']['source_schedule_binding']=copy.deepcopy(c['contract']['source_binding'])
        self.rejects('exactly one historical source binding',chain=c)
        c=self.chain(MASTERS['studio_alt']);c['contract'].pop('source_binding')
        self.rejects('exactly one historical source binding',chain=c)

    def test_workbook_and_source_identity_pins(self):
        self.rejects('workbook pin differs',j=self.reproof(lambda p:p['predecessor'].update(workbook=dict(SUCC))))
        self.rejects('source identity differs',j=self.reproof(lambda p:p['predecessor'].update(source_tab='Posting Schedule Sep+Oct 26')))
        self.rejects('source identity differs',j=self.reproof(lambda p:p['successor'].update(source_file_id=s.R3_PREDECESSOR['source_file_id'])))
        self.rejects('current config source differs',cfg={**self.cfg,'source_file_id':s.R3_PREDECESSOR['source_file_id']})

    def test_row_and_brief_succession_exact(self):
        self.rejects('row/brief succession differs',j=self.reproof(lambda p:p['successor']['binding'].update(source_row=97)))
        self.rejects('row/brief succession differs',j=self.reproof(lambda p:p['successor']['binding'].update(brief_revision='0'*64)))
        self.rows[s.SUCCESSOR['sha256']]['source_row']=97
        self.rejects('differs from pinned snapshot')

    def test_current_review_binding_and_assignment(self):
        self.rejects('current reviewed/queue binding differs',j=self.j(source_binding=copy.deepcopy(self.review['source_binding'])))
        j=self.j();j['source_assignment']={**j['source_assignment'],'raw_assignment':'Simon'}
        self.rejects('current assignment differs',j=j)
        j=self.j();j['source_row']=95
        self.rejects('date/slot/product/brief changed',j=j)

    def test_successor_assignment_must_be_quentin(self):
        self.assignments[s.SUCCESSOR['sha256']]=('Simon','Graphic Task ')
        self.cells[s.SUCCESSOR['source_tab']]['Graphic Task ']='Simon'
        self.rejects('scoped assignment differs|differs from pinned snapshot')
        m=MASTERS['studio_alt'];j=self.j(current_schedule_successions={m:self.write_proof(m)})
        self.rejects('scoped assignment differs',j=j)

    def test_brief_or_source_column_change_rejected(self):
        for side in (s.R3_PREDECESSOR,s.SUCCESSOR):
            with self.subTest(side=side['source_tab']):
                cells,row=copy.deepcopy(self.cells[side['source_tab']]),copy.deepcopy(self.rows[side['sha256']])
                self.cells[side['source_tab']]['Marketer Action']='Use a summer beach angle.'
                self.rows[side['sha256']]['source']['Marketer Action']='Use a summer beach angle.'
                m=MASTERS['studio_alt'];j=self.j(current_schedule_successions={m:self.write_proof(m)})
                self.rejects('parsed source columns differ',j=j)
                self.cells[side['source_tab']],self.rows[side['sha256']]=cells,row

    def test_header_delta_outside_assignment_rejected(self):
        self.cells[s.SUCCESSOR['source_tab']]['Notes']='New Halloween note'
        m=MASTERS['studio_alt'];j=self.j(current_schedule_successions={m:self.write_proof(m)})
        self.rejects('raw header delta outside assignment column',j=j)

    def test_pinned_snapshot_must_equal_live_parse(self):
        self.rejects('differs from pinned snapshot',j=self.reproof(lambda p:p['predecessor']['raw_cells'].update({'Status':'Done'})))
        self.rejects('declared delta differs',j=self.reproof(lambda p:p['delta'].update(successor_extra_headers=[])))

    # Historical product string and both identity presentations

    def test_historical_product_string_exact(self):
        c=self.chain(MASTERS['studio_alt']);c['contract']['product']=s.R3_REVIEW_PRODUCT
        self.rejects('historical product string differs',chain=c)
        c=self.chain(MASTERS['hero']);c['contract']['product']=s._R3_REPAIR_PRODUCT
        self.rejects('historical product string differs',master=MASTERS['hero'],chain=c)
        c=self.chain(MASTERS['studio']);c['contract']['product']+=' '
        self.rejects('historical product string differs',master=MASTERS['studio'],chain=c)

    def test_current_product_name_exact(self):
        for name in (s._R3_REPAIR_PRODUCT,'Cartier Trinity bracelet, on chain B6069815','cartier trinity bracelet, on chain b6068115'):
            with self.subTest(name=name):self.rejects('current jewelry product differs',j=self.j(product_name=name))

    def test_identity_facts_must_equal_historical(self):
        def ident(mutate):
            i=copy.deepcopy(self.evidence['jewelry_identity']);mutate(i);return self.j(jewelry_identity=i)
        self.rejects('identity differs from historical',j=ident(lambda i:i['identity']['variant'].update(value='B6069815, diamonds')))
        self.rejects('identity differs from historical',j=ident(lambda i:i['jewelry_configuration']['components']['pendant'].update(included=True)))
        self.rejects('identity differs from historical',j=ident(lambda i:i.update(variant_group={})))
        self.rejects('historical references changed',j=ident(lambda i:i['references'][0].update(sha256='0'*64)))
        self.rejects('historical references changed',j=ident(lambda i:i['references'].pop(0)))
        c=self.chain(MASTERS['studio_alt']);c['contract']['jewelry_identity']['identity']['variant']['value']='B6069815, diamonds'
        self.rejects('identity differs from historical',chain=c)

    def test_appended_reference_must_be_exact_official(self):
        def ref(mutate):
            i=copy.deepcopy(self.evidence['jewelry_identity']);mutate(i['references'][-1]);return self.j(jewelry_identity=i)
        self.rejects('not an exact official',j=ref(lambda r:r.update(url='https://example.invalid/trinity')))
        self.rejects('not an exact official',j=ref(lambda r:r.update(creator='Reseller')))
        self.rejects('not an exact official',j=ref(lambda r:r.update(permitted_use='republish')))
        self.rejects('not an exact official',j=ref(lambda r:r.update(id='cartier-b6068115-01')))
        self.rejects('appended reference bytes differ',j=ref(lambda r:r.update(sha256='0'*64)))
        self.rejects('appended reference bytes differ',j=ref(lambda r:r.update(path='../'+r['path'])))

    def test_identity_snapshot_pins_current_identity(self):
        i=copy.deepcopy(self.evidence['jewelry_identity'])
        extra=copy.deepcopy(i['references'][-1]);extra.update(id='cartier-b6068115-worn-09')
        self.put('assets/extra-ref.jpg',b'other official bytes');extra.update(path='assets/extra-ref.jpg',sha256=hashlib.sha256(b'other official bytes').hexdigest())
        i['references'].append(extra)
        self.rejects('identity pins differ',j=self.j(jewelry_identity=i))
        hist=json.loads(self.contracts[MASTERS['studio_alt']])['jewelry_identity']
        self.rejects('identity pins differ',j=self.j(jewelry_identity=copy.deepcopy(hist)))
        self.rejects('identity pins differ',j=self.reproof(lambda p:p['identity'].update(model_code='B6069815')))

    def test_no_retry_or_pass_claim(self):
        self.rejects('advisory differs',j=self.reproof(lambda p:p['creative_advisory'].update(retry_authorized=True)))
        self.rejects('advisory differs',j=self.reproof(lambda p:p['creative_advisory'].update(quality_pass_claimed=True)))
        self.rejects('succession authority missing',j=self.reproof(lambda p:p['authorization'].update(basis=' ')))

class Isolation(unittest.TestCase):
    def test_r3_disjoint_and_r1_r2_unchanged(self):
        self.assertFalse(set(s.R3_GENERATIONS)&(set(s.GENERATIONS)|set(s.R2_GENERATIONS)))
        self.assertEqual(s.REVISION,'schedule-source-succession-r1');self.assertEqual(s.REVISION_R2,'schedule-source-succession-r2')
        self.assertEqual(len(s.R3_GENERATIONS),4)
        self.assertTrue(all(spec['job']==s.R3_JOB for spec in s.R3_GENERATIONS.values()))

    def test_perfume_and_handbag_never_route_to_r3(self):
        m=next(iter(s.R3_GENERATIONS))
        with patch.object(s,'verify_r3') as r3:
            with self.assertRaises(ValueError):
                ftd._check_source_binding(Store(ROOT),{'id':s.R3_JOB,'product_type':'handbag','evidence':{'product_type':'handbag','handbag_identity':{'a':1},'product_name':'x'}},
                    {'master_sha256':m,'contract':{'product_type':'handbag','handbag_identity':{'a':2},'product':'x'}},{})
        r3.assert_not_called()

# Real replay once root has enrolled the proofs and an exact in-project predecessor copy exists.
ENROLLED=[m for m,spec in s.R3_GENERATIONS.items() if (ROOT/PROOF.format(spec['role'])).is_file()]
@unittest.skipUnless(len(ENROLLED)==4 and not MISSING,'Root has not enrolled all four r3 proofs')
class RealReplay(unittest.TestCase):
    def test_enrolled_replay_against_project(self):
        import image_request
        cfg=json.loads((ROOT/'config/workflow.json').read_text())
        raw=[x for x in json.loads((ROOT/'data/queue.json').read_text())['jobs'] if x['id']==JOB][0]
        evidence=json.loads((ROOT/REVIEW).read_text())
        for m,spec in s.R3_GENERATIONS.items():
            with self.subTest(role=spec['role']):
                chain=image_request.verify_chain(ROOT/Path(spec['contract_path']).parent/'requests'/spec['request_id']/'binding.json',root=ROOT,expected_master_sha256=m)
                self.assertEqual(ftd._check_source_binding(Store(ROOT),{**raw,'evidence':evidence},chain,cfg),s.ADVISORY_R3)

if __name__=='__main__':unittest.main()

"""source-row-movement-r1: row-index-only hops between two pinned workbooks of one Drive file/tab.

Synthetic openpyxl workbooks, receipts, proofs and queues live in a temporary root; nothing in the project
is written. The optional real-pin test copies the two genuine pinned workbooks into the temporary root.
"""
import copy,hashlib,json,os,shutil,sys,tempfile,unittest
from datetime import datetime
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'scripts'))
import openpyxl
import source_row_movement as m
import state_patch
from assignment_delivery_source import snapshot

FID='synthetic-file-id';TAB='Posting Schedule Sep+Oct 26'
HEADER=['Date','Day','Post Slot','Graphic Task','Product / Topic','Content Type','Marketer Action','Graphic Designer Task','Boost?','Post Time','Primary Goal','Status','Production Mode']
DATES=['2026-10-19','2026-10-20']
CFG={'source_file_id':FID,'source_tab':TAB,'product_mappings':{},'folder_routes':{},'formats_approved':True}
BASIS='Root-reviewed: one inserted row moved scoped jobs; content unchanged.'

def row(day,slot,product,owner='Quentin',action='Ask a light preference question.',mode=None):
    d=datetime(2026,10,day)
    return [d,d.strftime('%A'),slot,owner,product,'Lifestyle / Engagement',action,'Question card.','NO','9:00 AM','Engagement','Planned',mode]

def base():
    return [row(18,'Morning','Filler Eighteen'),row(19,'Morning','Kayali 57'),row(19,'Midday','Cartier Trinity'),
        row(19,'Evening','Simon post',owner='Simon'),row(20,'Morning','Eden Apple'),row(20,'Evening','Footage post',mode='real/original footage')]

def extra(day=25,slot='Morning'):
    return row(day,slot,'Out of scope '+str(day))

def exclusion(path,source_row,day,slot,file_id=FID,tab=TAB):
    """An exact source-row-exclusion-r1 record for one row of the workbook at path."""
    from read_schedule import fingerprint
    sheet=m._sheet(Path(path).read_bytes(),tab);header,cells=sheet[m.HEADER_ROW],sheet[source_row]
    return {'revision':'source-row-exclusion-r1','source_file_id':file_id,'source_tab':tab,'source_row':source_row,'posting_date':day,'slot':slot,
        'source_sha256_at_authorization':hashlib.sha256(Path(path).read_bytes()).hexdigest(),'raw_header':header,'raw_header_sha256':fingerprint(header),
        'raw_row':cells,'raw_row_sha256':fingerprint(cells),'authorization':'Fixture: skip this exact row.','reason':'explicit_user_instruction_skip_exact_source_row'}

class Fixture(unittest.TestCase):
    def setUp(self):
        self.tmp=Path(tempfile.mkdtemp());self.addCleanup(shutil.rmtree,self.tmp)
        m._verified.clear()

    def put(self,rel,data):
        p=self.tmp/rel;p.parent.mkdir(parents=True,exist_ok=True);p.write_bytes(data);return p

    def save(self,rel,rows,header=HEADER,tab=TAB,lead=3):
        wb=openpyxl.Workbook();ws=wb.active;ws.title=tab
        for i in range(lead):ws.append(['Belle House schedule line '+str(i)])
        ws.append(header)
        for r in rows:ws.append(r)
        p=self.tmp/rel;p.parent.mkdir(parents=True,exist_ok=True);wb.save(p)
        return p

    def side(self,name,rows,file_id=FID,**k):
        rel='data/references/movement-tests/'+name+'.xlsx';p=self.save(rel,rows,**k)
        sha=hashlib.sha256(p.read_bytes()).hexdigest()
        receipt=json.dumps({'source_file_id':file_id,'sha256':sha,'method':'drivefs_read'}).encode()
        rrel='data/references/movement-tests/'+name+'.receipt.json';self.put(rrel,receipt)
        return {'workbook':{'path':rel,'sha256':sha},'acquisition':{'method':'drivefs_read','modified_time':'2026-10-13T13:19:20Z','receipt':{'path':rrel,'sha256':hashlib.sha256(receipt).hexdigest()}}}

    def write(self,proof,name):
        b=json.dumps(proof,ensure_ascii=False).encode();rel=m.PROOFS+name+'.json';self.put(rel,b)
        return {'path':rel,'sha256':hashlib.sha256(b).hexdigest()}

    def hop(self,pred,succ,name='hop',dates=DATES,mutate=None,cfg=CFG):
        proof=m.propose(self.tmp,cfg,FID,TAB,pred,succ,list(dates),BASIS)
        if mutate:mutate(proof)
        return self.write(proof,name)

    def queue(self,side,dates=DATES):
        """Queue jobs as root adopted them at `side`, plus an out-of-scope job and unrelated metadata."""
        from read_schedule import read_schedule
        p=self.tmp/side['workbook']['path']
        parsed=read_schedule(p,CFG,posting_dates=set(dates),excluded_graphic_tasks={'Simon'},excluded_production_modes={'real_original_footage'})
        sheet=m._sheet(p.read_bytes(),TAB);jobs=[]
        for j in parsed['jobs']:
            jobs.append({**j,'source_file_id':FID,'source_tab':TAB,'source_sha256':side['workbook']['sha256'],
                'source_assignment':{'source_row':j['source_row'],'raw_assignment':'Quentin','raw_row':sheet[j['source_row']],'usage':'Assignment/source evidence only; outside brief fingerprint'},
                'historical_queue_job':{'id':j['id'],'source_row':j['source_row']-3,'brief_revision':'historical-'+j['id']}})
        jobs.insert(0,{'id':'2026-10-18-morning','date':'2026-10-18','slot':'morning','source_row':5,'source_sha256':'older','product':'Filler Eighteen'})
        return {'source_tab':TAB,'jobs':jobs,'planning':{'as_of':'2026-10-13'},'scoped_source_history':[{'basis':'earlier'}],'latest_source_sha256':'unchanged'}

    def job(self,queue,job):
        return copy.deepcopy([j for j in queue['jobs'] if j['id']==job][0])

    def adopt(self,queue,descriptor):
        out=m.adopt_queue(self.tmp,CFG,(json.dumps(queue)).encode(),descriptor,BASIS)
        return out,out['patch']['replace_document']

class HopProof(Fixture):
    def test_insertion_above_shifts_every_scoped_row(self):
        a=self.side('a',base());b=self.side('b',[extra(17)]+base())
        proof=m.verify_hop(self.tmp,CFG,self.hop(a,b))
        self.assertEqual([(r['job'],r['from_row'],r['to_row']) for r in proof['rows']],
            [('2026-10-19-morning',6,7),('2026-10-19-midday',7,8),('2026-10-20-morning',9,10)])
        self.assertTrue(all(r['raw_assignment']=='Quentin' for r in proof['rows']))

    def test_newer_live_exclusion_cannot_invalidate_a_proof_made_without_one(self):
        a=self.side('a',base());b=self.side('b',[extra(17)]+base());d=self.hop(a,b);before=(self.tmp/d['path']).read_bytes()
        # A later workbook puts an unassigned 19 Oct row at index 7, where a and b hold other 19 Oct rows.
        c=self.save('live/c.xlsx',[extra(17),base()[0],row(19,'Evening','Review post',owner=None),*base()[1:]])
        live={**CFG,'source_row_exclusions':[exclusion(c,7,'2026-10-19','evening')]}
        proof=m.verify_hop(self.tmp,live,d)
        self.assertEqual([(r['job'],r['from_row'],r['to_row']) for r in proof['rows']],
            [('2026-10-19-morning',6,7),('2026-10-19-midday',7,8),('2026-10-20-morning',9,10)])
        self.assertEqual((self.tmp/d['path']).read_bytes(),before)

    def test_mixed_shift_has_no_fixed_delta(self):
        r=base();a=self.side('a',r)
        b=self.side('b',[r[1],extra(25),r[2],r[3],extra(26),r[4],r[5]])
        proof=m.verify_hop(self.tmp,CFG,self.hop(a,b))
        self.assertEqual([r['to_row']-r['from_row'] for r in proof['rows']],[-1,0,1])

    def test_semantic_and_cohort_changes_refuse(self):
        a=self.side('a',base())
        def edit(i,**k):
            r=base();old=r[i];r[i]=row(old[0].day,old[2],old[4],**{'owner':old[3],'action':old[6],'mode':old[12],**k});return [extra(17)]+r
        def slot(i,day,s):
            r=base();r[i]=row(day,s,r[i][4]);return [extra(17)]+r
        r=base()
        cases={'brief':(edit(1,action='Changed brief.'),'job source content changed'),
            'product':([extra(17),r[0],row(19,'Morning','Other perfume'),*r[2:]],'job source content changed'),
            'slot':(slot(1,19,'Evening'),'Duplicate posting slot|added, removed or reordered'),
            'date':(slot(1,20,'Midday'),'added, removed or reordered'),
            'to Simon':(edit(1,owner='Simon'),'exclusions changed|added, removed'),
            'other owner':(edit(1,owner='Bob'),'explicit review'),
            'empty owner':(edit(1,owner=None),'not exactly Quentin'),
            'owner whitespace':(edit(1,owner='Quentin '),'job source content changed'),
            'footage marker':(edit(1,mode='real/original footage'),'exclusions changed|added, removed'),
            'production mode cell':(edit(1,mode='generation'),'job source content changed'),
            'duplicate slot':([extra(17)]+r+[row(19,'Morning','Duplicate')],'Duplicate posting slot'),
            'reordered':([extra(17),r[0],r[2],r[1],*r[3:]],'added, removed or reordered'),
            'added':([extra(17)]+r+[row(20,'Midday','New job')],'added, removed or reordered'),
            'removed':([extra(17)]+r[:4]+r[5:],'added, removed or reordered'),
            'exclusion edited':(edit(3,action='Simon changed text.'),'exclusions changed')}
        for name,(rows,pattern) in cases.items():
            with self.subTest(name):
                b=self.side('b-'+name.replace(' ','-'),rows)
                with self.assertRaisesRegex(ValueError,pattern):m.propose(self.tmp,CFG,FID,TAB,a,b,DATES,BASIS)

    def test_header_changes_refuse(self):
        a=self.side('a',base())
        renamed=[h if h!='Status' else 'State' for h in HEADER]
        inserted=HEADER[:12]+['Extra']+HEADER[12:]
        for name,k,pattern in (('renamed',{'header':renamed},'Source columns changed'),('inserted',{'header':inserted},'Source columns changed|unheaded'),
                               ('moved row',{'lead':4},'Source columns changed|header')):
            with self.subTest(name):
                b=self.side('b-'+name.replace(' ','-'),base(),**k)
                with self.assertRaisesRegex(ValueError,pattern):m.propose(self.tmp,CFG,FID,TAB,a,b,DATES,BASIS)

    def test_source_identity_refuses(self):
        a=self.side('a',base())
        with self.assertRaisesRegex(ValueError,'acquisition receipt'):m.propose(self.tmp,CFG,FID,TAB,a,self.side('other-id',[extra(17)]+base(),file_id='another-file'),DATES,BASIS)
        with self.assertRaisesRegex(ValueError,'tab missing'):m.propose(self.tmp,CFG,FID,TAB,a,self.side('other-tab',[extra(17)]+base(),tab='Other tab'),DATES,BASIS)
        with self.assertRaisesRegex(ValueError,'identical workbook bytes'):m.propose(self.tmp,CFG,FID,TAB,a,a,DATES,BASIS)
        with self.assertRaisesRegex(ValueError,'basis required'):m.propose(self.tmp,CFG,FID,TAB,a,self.side('b',[extra(17)]+base()),DATES,' ')

    def test_pins_and_proof_tampering_refuse(self):
        a=self.side('a',base());b=self.side('b',[extra(17)]+base())
        d=self.hop(a,b)
        with self.assertRaisesRegex(ValueError,'proof differs'):m.verify_hop(self.tmp,CFG,self.hop(a,b,'edited-row',mutate=lambda p:p['rows'][0].update(to_row=99)))
        with self.assertRaisesRegex(ValueError,'proof differs'):m.verify_hop(self.tmp,CFG,self.hop(a,b,'edited-cells',mutate=lambda p:p['rows'][0]['raw_cells'].__setitem__(6,'Other')))
        with self.assertRaisesRegex(ValueError,'bytes changed'):m.verify_hop(self.tmp,CFG,{**d,'sha256':'0'*64})
        with self.assertRaisesRegex(ValueError,'authority'):m.verify_hop(self.tmp,CFG,self.hop(a,b,'policy',mutate=lambda p:p['authorization'].update(policy='anything')))
        with self.assertRaisesRegex(ValueError,'authority'):m.verify_hop(self.tmp,CFG,self.hop(a,b,'basis',mutate=lambda p:p['authorization'].update(basis='')))
        # A workbook changed after the proof was cached still fails its pin.
        m.verify_hop(self.tmp,CFG,d);(self.tmp/b['workbook']['path']).write_bytes(b'changed')
        with self.assertRaisesRegex(ValueError,'workbook bytes changed'):m.verify_hop(self.tmp,CFG,d)

    def test_path_rules_refuse(self):
        a=self.side('a',base());b=self.side('b',[extra(17)]+base())
        outside={**b,'workbook':{**b['workbook'],'path':'outputs/b.xlsx'}};self.put('outputs/b.xlsx',(self.tmp/b['workbook']['path']).read_bytes())
        with self.assertRaisesRegex(ValueError,'project path under data/references/'):m.propose(self.tmp,CFG,FID,TAB,a,outside,DATES,BASIS)
        link=self.tmp/'data/references/link';os.symlink(self.tmp/'data/references/movement-tests',link)
        linked={**b,'workbook':{**b['workbook'],'path':'data/references/link/b.xlsx'}}
        with self.assertRaisesRegex(ValueError,'symlink'):m.propose(self.tmp,CFG,FID,TAB,a,linked,DATES,BASIS)
        with self.assertRaisesRegex(ValueError,'project path'):m.propose(self.tmp,CFG,FID,TAB,a,{**b,'workbook':{**b['workbook'],'path':'data/references/../../b.xlsx'}},DATES,BASIS)

class ChainAndAdoption(Fixture):
    def setUp(self):
        super().setUp()
        self.a=self.side('a',base());self.b=self.side('b',[extra(17)]+base());self.c=self.side('c',[extra(16),extra(17)]+base())
        self.ab=self.hop(self.a,self.b,'ab');self.bc=self.hop(self.b,self.c,'bc')

    def test_adoption_moves_only_three_fields_and_keeps_history(self):
        q=self.queue(self.a);out,new=self.adopt(q,self.ab)
        self.assertFalse(out['applied']);self.assertEqual(out['moved_jobs'][0],{'job':'2026-10-19-morning','from_row':6,'to_row':7})
        for old,j in zip(q['jobs'],new['jobs']):
            if old['date'] not in DATES:self.assertEqual(old,j);continue
            self.assertEqual({k for k in old if old[k]!=j[k]},{'source_row','source_sha256','source_assignment'})
            self.assertEqual(j['historical_queue_job'],old['historical_queue_job'])
            self.assertEqual(j['source_assignment']['raw_row'],old['source_assignment']['raw_row'])
        self.assertEqual({k:new[k] for k in ('planning','latest_source_sha256','source_tab')},{k:q[k] for k in ('planning','latest_source_sha256','source_tab')})
        self.assertEqual(new['scoped_source_history'][:1],q['scoped_source_history'])
        self.assertEqual(new['scoped_source_history'][1]['superseded_queue_jobs'],[j for j in q['jobs'] if j['date'] in DATES])
        self.assertEqual(new['source_row_movements'],{'revision':m.ENROLLMENT,'hops':[self.ab]})
        # The real state_patch API: queue accepts only orchestrator replace_document (applied by root with --expect-sha256).
        state_patch.check('orchestrator','queue',out['patch'])
        with self.assertRaisesRegex(ValueError,'replace_document'):state_patch.check('orchestrator','queue',{'set':{'jobs':new['jobs']}})
        with self.assertRaisesRegex(ValueError,'Only the orchestrator'):state_patch.check('compositor','queue',out['patch'])

    def test_adoption_refusals(self):
        q=self.queue(self.a);_,new=self.adopt(q,self.ab)
        with self.assertRaisesRegex(ValueError,'already enrolled'):self.adopt(new,self.ab)
        with self.assertRaisesRegex(ValueError,'extend the enrolled chain head'):self.adopt(new,self.hop(self.a,self.c,'ac'))
        with self.assertRaisesRegex(ValueError,'differs from the hop predecessor'):self.adopt(self.queue(self.b),self.ab)
        stray=self.queue(self.a);stray['jobs'].append({'id':'2026-10-20-midday','date':'2026-10-20','slot':'midday'})
        with self.assertRaisesRegex(ValueError,'absent from the hop cohort'):self.adopt(stray,self.ab)
        edited=self.queue(self.a);edited['jobs'][1]['brief_revision']='other'
        with self.assertRaisesRegex(ValueError,'content differs'):self.adopt(edited,self.ab)
        grouped=self.queue(self.a);grouped['groups']=[{'id':'2026-10-19-evening','date':'2026-10-19'}]
        with self.assertRaisesRegex(ValueError,'multi-perfume group'):self.adopt(grouped,self.ab)
        with self.assertRaisesRegex(ValueError,'config source differs'):m.adopt_queue(self.tmp,{**CFG,'source_file_id':'bridged'},json.dumps(q).encode(),self.ab,BASIS)

    def test_chain_rejects_gaps_repeats_and_shape(self):
        q=self.queue(self.a)
        with self.assertRaisesRegex(ValueError,'gap'):m.chain(self.tmp,{**q,'source_row_movements':{'revision':m.ENROLLMENT,'hops':[self.bc,self.ab]}})
        with self.assertRaisesRegex(ValueError,'repeats'):m.chain(self.tmp,{**q,'source_row_movements':{'revision':m.ENROLLMENT,'hops':[self.ab,self.hop(self.b,self.a,'ba')]}})
        with self.assertRaisesRegex(ValueError,'enrollment shape'):m.chain(self.tmp,{**q,'source_row_movements':{'revision':m.ENROLLMENT,'hops':[]}})

    def test_two_hop_chain_projects_from_either_earlier_workbook(self):
        _,q1=self.adopt(self.queue(self.a),self.ab);_,q2=self.adopt(q1,self.bc)
        j=self.job(q2,'2026-10-19-midday');self.assertEqual((j['source_row'],j['source_sha256']),(9,self.c['workbook']['sha256']))
        for side,rowno in ((self.b,8),(self.a,7)):
            p=m.project_job(self.tmp,q2,CFG,j,side['workbook']['sha256'])
            self.assertEqual((p['source_row'],p['source_sha256'],p['source_assignment']['source_row']),(rowno,side['workbook']['sha256'],rowno))
            self.assertEqual({k for k in j if j[k]!=p[k]},{'source_row','source_sha256','source_assignment'})
        self.assertIs(m.project_job(self.tmp,q2,CFG,j,j['source_sha256']),j)
        self.assertIs(m.project_job(self.tmp,q2,CFG,j,'f'*64),j)  # not on the chain: existing checks decide
        older=self.job(q1,'2026-10-19-midday')
        self.assertIs(m.project_job(self.tmp,q2,CFG,older,self.c['workbook']['sha256']),older)  # never forward

    def test_projection_refusals(self):
        _,q=self.adopt(self.queue(self.a),self.ab);j=self.job(q,'2026-10-19-morning');pred=self.a['workbook']['sha256']
        other={**j,'id':'2026-10-21-morning','date':'2026-10-21'}
        with self.assertRaisesRegex(ValueError,'job missing from hop'):m.project_job(self.tmp,q,CFG,other,pred)
        with self.assertRaisesRegex(ValueError,'differs from hop'):m.project_job(self.tmp,q,CFG,{**j,'source_row':j['source_row']+1},pred)
        with self.assertRaisesRegex(ValueError,'editorial'):m.project_job(self.tmp,q,CFG,{**j,'editorial_binding_sha256':'x'},pred)
        with self.assertRaisesRegex(ValueError,'config source differs'):m.project_job(self.tmp,q,{**CFG,'source_file_id':'bridged'},j,pred)
        with self.assertRaisesRegex(ValueError,'assignment differs'):m.project_job(self.tmp,q,CFG,{**j,'source_assignment':{**j['source_assignment'],'raw_assignment':'Simon'}},pred)

    def test_review_source_binding_projects_only_on_the_chain(self):
        _,q=self.adopt(self.queue(self.a),self.ab);j=self.job(q,'2026-10-19-morning');pred,succ=self.a['workbook']['sha256'],self.b['workbook']['sha256']
        head={'job':j['id'],'source_row':7,'brief_revision':j['brief_revision'],'source_sha256':succ,'source_file_id':FID}
        p=m.project_job(self.tmp,q,CFG,{**j,'evidence':{'source_binding':head}},pred)
        self.assertEqual(p['evidence']['source_binding'],{**head,'source_row':6,'source_sha256':pred})
        old={**head,'source_row':6,'source_sha256':pred}
        self.assertEqual(m.project_job(self.tmp,q,CFG,{**j,'evidence':{'source_binding':old}},pred)['evidence']['source_binding'],old)
        with self.assertRaisesRegex(ValueError,'differs from the verified chain'):m.project_job(self.tmp,q,CFG,{**j,'evidence':{'source_binding':{**head,'source_row':8}}},pred)
        with self.assertRaisesRegex(ValueError,'Conflicting workbook hash aliases'):m.project_job(self.tmp,q,CFG,{**j,'evidence':{'source_binding':{**head,'workbook_sha256':pred}}},pred)

    def test_check_report(self):
        _,q=self.adopt(self.queue(self.a),self.ab)
        report=m.check(self.tmp,q,CFG)
        self.assertEqual([x['job'] for x in report['adopted_jobs']],['2026-10-19-morning','2026-10-19-midday','2026-10-20-morning'])
        self.assertEqual(report['nodes'],[self.a['workbook']['sha256'],self.b['workbook']['sha256']])

class LiveCheck(Fixture):
    def setUp(self):
        super().setUp()
        self.a=self.side('a',base());self.b=self.side('b',[extra(17)]+base());self.ab=self.hop(self.a,self.b)
        _,self.q=self.adopt(self.queue(self.a),self.ab)

    def live(self,rows,name):
        p=self.save('live/'+name+'.xlsx',rows);raw=self.job(self.q,'2026-10-19-morning')
        return raw,p,snapshot(p,CFG,[raw])

    def run_live(self,rows,name):
        raw,p,live=self.live(rows,name)
        return m.live_check(self.tmp,self.q,CFG,raw,p,live)

    def test_unrelated_edits_keep_the_adopted_job(self):
        r=base()
        rows=[row(17,'Morning','Edited unrelated'),r[0],r[1],row(19,'Midday','Other job product changed'),r[3],r[4],r[5]]
        self.assertEqual(self.run_live(rows,'unrelated')['source_row'],7)

    def test_own_row_drift_holds(self):
        r=base();own=lambda **k:[extra(17),r[0],row(19,'Morning','Kayali 57',**k),*r[2:]]
        for name,rows,pattern in (('production mode',own(mode='generation'),'live row content'),
                                  ('owner whitespace',own(owner='Quentin '),'live row content'),
                                  ('brief',own(action='Changed.'),'live row moved or changed'),
                                  ('relocated',[extra(16),extra(17)]+r,'live row moved or changed'),
                                  ('exclusion',[extra(17),r[0],r[1],r[2],row(19,'Evening','Simon edited',owner='Simon'),r[4],r[5]],'exclusions changed')):
            with self.subTest(name):
                with self.assertRaisesRegex(ValueError,pattern):self.run_live(rows,name.replace(' ','-'))

    def test_unadopted_jobs_are_untouched(self):
        raw,p,live=self.live([extra(17)]+base(),'plain')
        self.assertIsNone(m.live_check(self.tmp,{'jobs':[]},CFG,raw,p,live))
        self.assertIsNone(m.live_check(self.tmp,self.q,CFG,{**raw,'source_sha256':'other'},p,live))

REAL_PRED=ROOT/'data/references/repetition-fix-20261012/source-succession/successor.xlsx'
REAL_SUCC=ROOT/'outputs/rolling-20261013/source-delivery-diagnosis-r10/fresh-personal-workbook.xlsx'
REAL_SHAS=('77219b88c1a2c7ca61c88cabaa8360d42b0eb0493716cc48afc74ec149973581','c704b24c7e9944a40b485fab3653039a6ae5f290fb9245662a8f8d98ad2de147')

@unittest.skipUnless(REAL_PRED.is_file() and REAL_SUCC.is_file(),'genuine pinned workbooks missing')
class RealPins(Fixture):
    """The genuine 77219 -> c704 pins, copied into the temporary root. Not a claim that c704 is current."""
    def test_real_pins_move_rows_only(self):
        cfg={**json.loads((ROOT/'config/workflow.json').read_text())}
        sides=[]
        for name,src,sha in (('pred',REAL_PRED,REAL_SHAS[0]),('succ',REAL_SUCC,REAL_SHAS[1])):
            data=src.read_bytes();self.assertEqual(hashlib.sha256(data).hexdigest(),sha)
            rel='data/references/real/'+name+'.xlsx';self.put(rel,data)
            receipt=json.dumps({'source_file_id':cfg['source_file_id'],'sha256':sha}).encode();self.put('data/references/real/'+name+'.json',receipt)
            sides.append({'workbook':{'path':rel,'sha256':sha},'acquisition':{'method':'drive_connector_download','modified_time':'fixture','receipt':{'path':'data/references/real/'+name+'.json','sha256':hashlib.sha256(receipt).hexdigest()}}})
        dates=[f'2026-10-{d}' for d in range(19,28)]
        proof=m.propose(self.tmp,cfg,cfg['source_file_id'],cfg['source_tab'],sides[0],sides[1],dates,BASIS)
        self.assertTrue(proof['rows'])
        self.assertTrue(all(r['to_row']-r['from_row']==1 for r in proof['rows']),[(r['job'],r['from_row'],r['to_row']) for r in proof['rows']])

if __name__=='__main__':
    unittest.main()

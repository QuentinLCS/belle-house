"""source-row-movement-r1 historical parse context: a newer live source_row_exclusions record never re-parses
the frozen workbooks of an r1 proof, while live and current parsing stay strict.

Synthetic cases use a temporary root. Real cases read the project read-only: the enrolled proofs, pinned
workbooks, receipts, config, queue, first-try manifest, generation requests and the desktop transfer journal
(opened mode=ro). They write nothing in the project, publish nothing and call no provider; destination files
live in a temporary directory and Drive IDs are mocked.
"""
import copy,hashlib,json,shutil,sqlite3,sys,tempfile,unittest
from pathlib import Path
from unittest.mock import patch
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'scripts'));sys.path.insert(0,str(ROOT/'tests'))
import openpyxl
import source_row_movement as m
from read_schedule import read_schedule
from assignment_delivery_source import snapshot
from test_source_row_movement import Fixture,base,extra,row,exclusion,CFG,DATES,BASIS,TAB,FID

def scoped(path,cfg,dates):
    return read_schedule(Path(path),cfg,posting_dates=set(dates),excluded_graphic_tasks={'Simon'},excluded_production_modes={'real_original_footage'})

class SyntheticContext(Fixture):
    def setUp(self):
        super().setUp()
        self.a=self.side('a',base());self.b=self.side('b',[extra(17)]+base());self.ab=self.hop(self.a,self.b)
        self.c=self.save('live/c.xlsx',[extra(17),base()[0],row(19,'Evening','Review post',owner=None),*base()[1:]])
        self.record=exclusion(self.c,7,'2026-10-19','evening')
        self.live={**CFG,'source_row_exclusions':[self.record]}

    def test_verify_check_and_projection_keep_working_under_the_live_exclusion(self):
        before=(self.tmp/self.ab['path']).read_bytes()
        m.verify_hop(self.tmp,self.live,self.ab)
        out=m.adopt_queue(self.tmp,self.live,json.dumps(self.queue(self.a)).encode(),self.ab,BASIS)
        q=out['patch']['replace_document']
        self.assertEqual(m.check(self.tmp,q,self.live)['hops'],[self.ab])
        j=self.job(q,'2026-10-19-morning')
        self.assertEqual(m.project_job(self.tmp,q,self.live,j,self.a['workbook']['sha256'])['source_row'],6)
        self.assertEqual((self.tmp/self.ab['path']).read_bytes(),before)

    def test_live_parse_stays_strict(self):
        parsed=scoped(self.c,self.live,DATES)
        self.assertEqual([(x['source_row'],x['raw_row_sha256'],x['mapped_job']) for x in parsed['skipped_source_rows']],[(7,self.record['raw_row_sha256'],False)])
        self.assertNotIn('2026-10-19-evening',[j['id'] for j in parsed['jobs']])
        for name,path in (('older a',self.tmp/self.a['workbook']['path']),('older b',self.tmp/self.b['workbook']['path'])):
            with self.subTest(name),self.assertRaisesRegex(ValueError,'source row exclusion is stale'):scoped(path,self.live,DATES)
        moved=self.save('live/moved.xlsx',[extra(16),extra(17),base()[0],row(19,'Evening','Review post',owner=None),*base()[1:]])
        edited=self.save('live/edited.xlsx',[extra(17),base()[0],row(19,'Evening','Review post ',owner=None),*base()[1:]])
        for name,path,cfg in (('moved',moved,self.live),('edited',edited,self.live),('identity',self.c,{**self.live,'source_file_id':'other-file'})):
            with self.subTest(name),self.assertRaisesRegex(ValueError,'source row exclusion is stale'):scoped(path,cfg,DATES)

    def test_propose_refuses_only_scopes_an_exclusion_applies_to(self):
        with self.assertRaisesRegex(ValueError,'cannot record source row exclusions; omit 2026-10-19'):
            m.propose(self.tmp,self.live,FID,TAB,self.a,self.b,DATES,BASIS)
        # Outside the exclusion's date the proposal is byte-for-byte the historical one.
        self.assertEqual(m.propose(self.tmp,self.live,FID,TAB,self.a,self.b,['2026-10-20'],BASIS),m.propose(self.tmp,CFG,FID,TAB,self.a,self.b,['2026-10-20'],BASIS))
        with self.assertRaisesRegex(ValueError,'Invalid source row exclusion'):
            m.propose(self.tmp,{**CFG,'source_row_exclusions':[{**self.record,'raw_row_sha256':'0'*64}]},FID,TAB,self.a,self.b,['2026-10-20'],BASIS)

    def test_a_proof_that_omitted_an_assigned_row_fails_closed(self):
        # As if derived with an exclusion: a real Quentin job left out. Verification never honours exclusions.
        d=self.hop(self.a,self.b,name='omitted',mutate=lambda p:p['rows'].pop(0))
        rec=exclusion(self.tmp/self.b['workbook']['path'],7,'2026-10-19','morning')
        for cfg in (CFG,{**CFG,'source_row_exclusions':[rec]}):
            m._verified.clear()
            with self.subTest(excluded=bool(cfg.get('source_row_exclusions'))),self.assertRaisesRegex(ValueError,'proof differs from the recomputed workbooks'):
                m.verify_hop(self.tmp,cfg,d)

    def test_cache_ignores_only_row_exclusions(self):
        with patch.object(m,'_derive',wraps=m._derive) as spy:
            m.verify_hop(self.tmp,CFG,self.ab);m.verify_hop(self.tmp,self.live,self.ab)
            self.assertEqual(spy.call_count,1)
            m.verify_hop(self.tmp,{**CFG,'unrelated_parser_key':1},self.ab)
            self.assertEqual(spy.call_count,2)

    def test_tampering_still_refuses_under_the_live_config(self):
        m.verify_hop(self.tmp,self.live,self.ab)
        bad=self.side('bad',[extra(17),base()[0],row(19,'Morning','Kayali 57',owner='Quentin '),*base()[2:]])
        with self.assertRaisesRegex(ValueError,'job source content changed'):m.propose(self.tmp,CFG,FID,TAB,self.a,bad,['2026-10-19'],BASIS)
        wb=self.tmp/self.b['workbook']['path'];data=wb.read_bytes();wb.write_bytes(data+b' ')
        with self.assertRaisesRegex(ValueError,'workbook bytes changed'):m.verify_hop(self.tmp,self.live,self.ab)
        wb.write_bytes(data);p=self.tmp/self.ab['path'];p.write_bytes(p.read_bytes()+b' ')
        with self.assertRaisesRegex(ValueError,'movement proof bytes changed'):m.verify_hop(self.tmp,self.live,self.ab)

# ---- Real, read-only ---------------------------------------------------------------------------------------

HOP1={'path':'data/state/source-row-movements/1UdXglbEYSvw-77219b88c1a2-to-fd47de0376a7.json','sha256':'fcd346af164e96f601ac0a2da77eaeb930877e6f6bc537330515484b9b4356d1'}
HOP2={'path':'data/state/source-row-movements/1UdXglbEYSvw-fd47de0376a7-to-b36a2126c91e-excluding-oct28.json','sha256':'8b0d27eede443300def1969f13a45ba05c407446c40c96a9007d7e7e6efd1f5d'}
B36=ROOT/'data/references/source-row-movements/current-b36a2126c91efc56.xlsx'
B36_SHA='b36a2126c91efc565a5fc57f462844885a95012507e9148097045c7b51a4a1d7'
P77='77219b88c1a2c7ca61c88cabaa8360d42b0eb0493716cc48afc74ec149973581'
NISHANE='f1b0fad92b063001a7e7dcb951832f09e86a17fa515f43fbe802da17e25cb077'
JOBS=('2026-10-19-morning','2026-10-19-midday','2026-10-19-evening','2026-10-20-morning','2026-10-20-evening')

def _sha(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()

def _real_ready():
    try:
        q=json.loads((ROOT/'data/queue.json').read_text())
        return (q.get('source_row_movements',{}).get('hops')==[HOP1,HOP2] and all(_sha(ROOT/d['path'])==d['sha256'] for d in (HOP1,HOP2))
                and _sha(B36)==B36_SHA and (ROOT/'data/state/first-try-delivery-pending.json').is_file() and (ROOT/'data/state/dashboard.sqlite3').is_file())
    except (OSError,ValueError):
        return False

class ReadOnlyStore:
    """dashboard.Store's inputs/evidence/connect without its initializer: no mkdir, no CREATE TABLE, journal mode=ro."""
    def __init__(self,root):self.root=root
    def inputs(self):
        from read_schedule import expand_multi_perfume_jobs
        cfg=json.loads((self.root/'config/workflow.json').read_text())
        routes=json.loads((self.root/'data/state/folder-routes.json').read_text()).get('routes',cfg.get('folder_routes',{}))
        return expand_multi_perfume_jobs(json.loads((self.root/'data/queue.json').read_text()),{**cfg,'folder_routes':routes}),cfg
    def evidence(self,job):
        p=self.root/f'data/state/reviews/{job}.json'
        return json.loads(p.read_text()) if p.exists() else {}
    def connect(self):
        c=sqlite3.connect((self.root/'data/state/dashboard.sqlite3').as_uri()+'?mode=ro',uri=True);c.row_factory=sqlite3.Row
        return c

@unittest.skipUnless(_real_ready(),'enrolled real hops, b36 pin or first-try journal unavailable')
class RealHistoricalProofs(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.store=ReadOnlyStore(ROOT);cls.queue,cls.cfg=cls.store.inputs()
        enr=json.loads((ROOT/'data/state/first-try-delivery-pending.json').read_text())
        cls.manifest=json.loads((ROOT/enr['manifest']['path']).read_text())
        cls.marker={'revision':'first-try-delivery-manifest-r1','manifest':enr['manifest'],'authorization':cls.manifest['authorization']}
        protected=['config/workflow.json','data/queue.json','data/state/first-try-delivery-pending.json',enr['manifest']['path'],str(B36.relative_to(ROOT))]
        for d in (HOP1,HOP2):
            proof=json.loads((ROOT/d['path']).read_text());protected.append(d['path'])
            for side in ('predecessor','successor'):protected+=[proof[side]['workbook']['path'],proof[side]['acquisition']['receipt']['path']]
        cls.protected={p:_sha(ROOT/p) for p in sorted(set(protected))}

    def setUp(self):
        m._verified.clear();self.tmp=Path(tempfile.mkdtemp());self.addCleanup(shutil.rmtree,self.tmp)
        self.addCleanup(lambda:self.assertEqual({p:_sha(ROOT/p) for p in self.protected},self.protected))

    def current(self,job):
        import first_try_delivery as ftd
        with patch.object(ftd.desktop,'config_paths',return_value=(Path(self.cfg['desktop_delivery']['delivery_root']),B36)):
            return ftd.current_job(self.store,job)

    def test_live_config_keeps_the_exact_nishane_skip(self):
        rows=[(r['source_row'],r['posting_date'],r['raw_row_sha256']) for r in self.cfg.get('source_row_exclusions') or []]
        self.assertIn((131,'2026-10-28',NISHANE),rows)

    def test_enrolled_hops_verify_under_the_live_config(self):
        for d in (HOP1,HOP2):
            with self.subTest(d['path']):m.verify_hop(ROOT,self.cfg,d)
        self.assertEqual(m.check(ROOT,json.loads((ROOT/'data/queue.json').read_text()),self.cfg)['hops'],[HOP1,HOP2])

    def test_delivered_oct19_20_current_job_and_historical_requests(self):
        import first_try_delivery as ftd
        anchors=[];real=m.project_job
        def spy(root,queue,cfg,j,anchor):
            out=real(root,queue,cfg,j,anchor)
            if out is not j:anchors.append((j['id'],anchor,out['source_row']))
            return out
        cache={}
        with patch.object(m,'project_job',side_effect=spy):
            for job in JOBS:
                members=[r for r in self.manifest['exports'] if r['job']==job]
                with self.subTest(job):
                    self.assertTrue(members)
                    j,cfg=self.current(job)
                    self.assertEqual((j['source_sha256'],cfg.get('source_row_exclusions')),(B36_SHA,self.cfg.get('source_row_exclusions')))
                    for r in members:ftd.asset(ROOT,j,r,decode=False,source_cache=cache,store=self.store,cfg=cfg)
        # At least one real generation binding was proven through both hops back to the 77219 workbook.
        self.assertTrue([a for a in anchors if a[1]==P77],anchors)

    def test_delivered_slot_skip_and_changed_controls(self):
        import first_try_delivery as ftd,desktop_delivery as desktop
        for job in JOBS:
            members=[r for r in self.manifest['exports'] if r['job']==job and r['role']!='video']
            r=next((x for x in members if x['slot']=='hero:square'),members[0])
            with self.subTest(job,slot=r['slot']):
                j,cfg=self.current(job);a=ftd.asset(ROOT,j,r,decode=False,store=self.store,cfg=cfg)
                with self.store.connect() as c:old=desktop.old_slot(c,j,a,store=self.store)
                self.assertEqual(old['sha256'],r['sha256'])
                dest=self.tmp/job;dest.mkdir();done=dest/old['destination_name'];done.write_bytes((ROOT/r['path']).read_bytes())
                def plan(jj=j,remote=old['remote_id']):
                    with patch.object(desktop,'drive_id',return_value=remote):
                        return desktop.plan_file(self.store,jj,a,dest,first_try_authority=self.marker)
                self.assertIsNone(plan())  # same bytes, name, route and file ID: skipped
                with self.assertRaisesRegex(ValueError,'Existing file ID changed'):plan(remote='changed-file-id')
                # A changed route never reuses the prior file: it holds for reconciliation (or, on an authenticated
                # replacement leaf, refuses to overwrite the unrecorded existing name).
                with self.assertRaisesRegex(ValueError,'Scheduled product route changed|Unrecorded destination file exists'):plan({**j,'route':{**j['route'],'id':'changed-parent'}})
                with patch.object(desktop,'readable_filename',return_value='renamed.png'):
                    renamed=plan()
                self.assertEqual((renamed['rename_from'],renamed['destination_name']),(str(done),'renamed.png'))
                done.write_bytes(b'changed outside this workflow')
                with self.assertRaisesRegex(ValueError,'Existing Drive bytes changed'):plan()
                self.assertEqual(sorted(p.name for p in dest.iterdir()),[old['destination_name']])

    def test_live_oct28_keeps_exact_skip_and_le_bambino(self):
        raw=next(j for j in self.queue['jobs'] if j['id']=='2026-10-28-midday')
        live=snapshot(B36,self.cfg,[raw])
        self.assertEqual(live['held_dates'],{})
        got=live['expected']['2026-10-28-midday']
        self.assertEqual(got['source_row'],129);self.assertIn('Le Bambino',got['product'])
        skipped=live['dates']['2026-10-28']['skipped_source_rows']
        self.assertEqual([(x['source_row'],x['raw_row_sha256'],x['mapped_job']) for x in skipped],[(131,NISHANE,False)])
        self.assertNotIn('2026-10-28-evening',live['expected'])
        # Not adopted by a hop (hop 2 omits 28 Oct): the job keeps the legacy live owner checks.
        self.assertIsNone(m.live_check(ROOT,json.loads((ROOT/'data/queue.json').read_text()),self.cfg,raw,B36,live))

    def test_live_oct28_changes_hold(self):
        raw=next(j for j in self.queue['jobs'] if j['id']=='2026-10-28-midday')
        def variant(name,edit):
            wb=openpyxl.load_workbook(B36,data_only=True,keep_links=False)
            if edit:edit(wb[self.cfg['source_tab']])
            p=self.tmp/(name+'.xlsx');wb.save(p);wb.close();return p
        control=snapshot(variant('control',None),self.cfg,[raw])
        self.assertEqual((control['held_dates'],control['expected']['2026-10-28-midday']['source_row']),({},129))
        def cell(ws):ws.cell(131,5).value=str(ws.cell(131,5).value).strip()
        def header(ws):ws.cell(4,1).value='Date '
        cases=(('row-131-cell',cell,self.cfg),('inserted-above',lambda ws:ws.insert_rows(130),self.cfg),('row-131-deleted',lambda ws:ws.delete_rows(131),self.cfg),
               ('header',header,self.cfg),('source-identity',None,{**self.cfg,'source_file_id':'other-file'}))
        for name,edit,cfg in cases:
            with self.subTest(name):
                held=snapshot(variant(name,edit),cfg,[raw])['held_dates']
                self.assertRegex(held.get('2026-10-28',''),'source row exclusion is stale')

if __name__=='__main__':
    unittest.main()

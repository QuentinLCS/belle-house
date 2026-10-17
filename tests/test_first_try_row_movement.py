"""first_try_delivery with source-row-movement-r1: current_job per-job live equality and generation-binding
projection through the enrolled verified hop chain. Temporary fixtures only; nothing in the project is written."""
import copy,json,sqlite3,sys,unittest
from contextlib import contextmanager
from pathlib import Path
from unittest.mock import patch
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'scripts'));sys.path.insert(0,str(ROOT/'tests'))
import first_try_delivery as ftd
import desktop_delivery as desktop
import schedule_source_succession as s
import production_scope
import folder_names
from test_source_row_movement import Fixture,base,extra,row,CFG,FID

JOB='2026-10-19-morning'

class Store:
    def __init__(self,root,queue,evidence=None):
        self.root=root;self.queue=queue;self._evidence=evidence or {}
    def inputs(self):return copy.deepcopy(self.queue),dict(CFG)
    def evidence(self,job):return copy.deepcopy(self._evidence)

class Moved(Fixture):
    def setUp(self):
        super().setUp()
        self.a=self.side('a',base());self.b=self.side('b',[extra(17)]+base());self.ab=self.hop(self.a,self.b)
        self.plain=self.queue(self.a);_,self.q=self.adopt(self.plain,self.ab)
        self.pred,self.succ=self.a['workbook']['sha256'],self.b['workbook']['sha256']

    def j(self,queue=None,**k):
        j=self.job(queue or self.q,JOB)
        return {**j,'product_type':'perfume','evidence':{'product_name':'Kayali 57','concentration':'Eau de Parfum','size':'100 ml'},**k}

    def binding(self,**k):
        return {'job':JOB,'source_row':6,'brief_revision':self.job(self.q,JOB)['brief_revision'],'source_sha256':self.pred,'source_file_id':FID,**k}

    def chain(self,key='source_schedule_binding',product='Kayali 57 Eau de Parfum 100 ml',master='0'*64,**binding):
        return {'contract':{'product':product,'product_type':'perfume',key:self.binding(**binding)},'master_sha256':master}

class BindingProjection(Moved):
    def test_historical_bindings_pass_only_through_the_enrolled_chain(self):
        for key in ('source_schedule_binding','source_binding'):
            with self.subTest(key):
                self.assertIsNone(ftd._check_source_binding(Store(self.tmp,self.q),self.j(),self.chain(key),CFG))
                unenrolled={k:v for k,v in self.q.items() if k!='source_row_movements'}
                with self.assertRaisesRegex(ValueError,'Source binding row differs'):
                    ftd._check_source_binding(Store(self.tmp,unenrolled),self.j(unenrolled),self.chain(key),CFG)

    def test_current_binding_and_unmoved_jobs_keep_existing_behaviour(self):
        self.assertIsNone(ftd._check_source_binding(Store(self.tmp,self.q),self.j(),self.chain(source_row=7,source_sha256=self.succ),CFG))
        with self.assertRaisesRegex(ValueError,'Source binding row differs'):
            ftd._check_source_binding(Store(self.tmp,self.plain),self.j(self.plain),self.chain(source_row=7,source_sha256=self.succ),CFG)
        with self.assertRaisesRegex(ValueError,'Source workbook bytes changed'):
            ftd._check_source_binding(Store(self.tmp,self.q),self.j(),self.chain(source_row=7,source_sha256='f'*64),CFG)

    def test_aliases_wrong_row_and_tampered_proof_refuse(self):
        with self.assertRaisesRegex(ValueError,'Conflicting workbook hash aliases'):
            ftd._check_source_binding(Store(self.tmp,self.q),self.j(),self.chain(workbook_sha256=self.succ),CFG)
        with self.assertRaisesRegex(ValueError,'Source binding row differs'):
            ftd._check_source_binding(Store(self.tmp,self.q),self.j(),self.chain(source_row=5),CFG)
        with self.assertRaisesRegex(ValueError,'job differs from hop'):
            ftd._check_source_binding(Store(self.tmp,self.q),self.j(source_row=8),self.chain(),CFG)
        (self.tmp/self.ab['path']).write_bytes(b'{}')
        with self.assertRaisesRegex(ValueError,'movement proof bytes changed'):
            ftd._check_source_binding(Store(self.tmp,self.q),self.j(),self.chain(),CFG)

    def test_r2_and_r3_compose_only_through_the_verified_successor_anchor(self):
        r2=next(iter(s.R2_GENERATIONS));r3=next(iter(s.R3_GENERATIONS))
        with patch.dict(s.SUCCESSOR,{'sha256':self.pred}):
            with patch.object(s,'verify_r2',return_value=('nb','descriptor','r2 advisory')) as v:
                self.assertEqual(ftd._check_source_binding(Store(self.tmp,self.q),self.j(),self.chain(product='legacy',master=r2),CFG),'r2 advisory')
                seen=v.call_args[0][1]
                self.assertEqual((seen['source_row'],seen['source_sha256'],seen['source_assignment']['source_row']),(6,self.pred,6))
                j=self.j(self.plain)
                ftd._check_source_binding(Store(self.tmp,self.plain),j,self.chain(product='legacy',master=r2),CFG)
                self.assertIs(v.call_args[0][1],j)  # already at the anchor: the exact existing input
            jewel=self.j(product_type='jewelry')
            with patch.object(s,'verify_r3',return_value=('nb','descriptor','r3 advisory')) as v:
                self.assertEqual(ftd._check_source_binding(Store(self.tmp,self.q),jewel,{'contract':{'product':'x','product_type':'jewelry','source_binding':self.binding()},'master_sha256':r3},CFG),'r3 advisory')
                self.assertEqual(v.call_args[0][1]['source_row'],6)
        # The real SUCCESSOR is not on this chain: r2 sees the unprojected job and its own checks fail as before.
        with patch.object(s,'verify_r2',return_value=('nb','descriptor','r2 advisory')) as v:
            j=self.j()
            ftd._check_source_binding(Store(self.tmp,self.q),j,self.chain(product='legacy',master=r2),CFG)
            self.assertIs(v.call_args[0][1],j)

class CurrentJob(Moved):
    def current(self,queue,rows,name):
        live=self.save('live/'+name+'.xlsx',rows)
        (self.tmp/'data/state').mkdir(parents=True,exist_ok=True);(self.tmp/'data/state/folder-routes.json').write_text('{"routes":{}}')
        with patch.object(production_scope,'load_effective',return_value=({'effective':True},None)),\
             patch.object(production_scope,'classify',return_value=('ordinary',None)),\
             patch.object(ftd.desktop,'config_paths',return_value=(None,live)),\
             patch.object(folder_names,'resolve_route',return_value={'id':'route'}):
            return ftd.current_job(Store(self.tmp,queue),JOB)

    def test_unrelated_live_edits_keep_the_adopted_job(self):
        r=base();rows=[row(17,'Morning','Edited unrelated'),r[0],r[1],row(19,'Midday','Other job changed'),*r[3:]]
        j,_=self.current(self.q,rows,'unrelated')
        self.assertEqual((j['source_row'],j['source_sha256']),(7,self.succ))

    def test_own_row_drift_and_relocation_hold(self):
        r=base()
        with self.assertRaisesRegex(ValueError,'live row content'):
            self.current(self.q,[extra(17),r[0],row(19,'Morning','Kayali 57',mode='generation'),*r[2:]],'mode')
        with self.assertRaisesRegex(ValueError,'Live assignment/row/brief differs'):
            self.current(self.q,[extra(16),extra(17)]+r,'relocated')

    def test_unadopted_queue_keeps_legacy_checks(self):
        j,_=self.current(self.plain,base(),'legacy')
        self.assertEqual(j['source_row'],6)
        with self.assertRaisesRegex(ValueError,'Live assignment/row/brief differs'):
            self.current(self.plain,[extra(17)]+base(),'legacy-moved')

class DbStore(Store):
    @contextmanager
    def connect(self):
        c=sqlite3.connect(self.root/'desktop.sqlite3');c.row_factory=sqlite3.Row
        try:yield c;c.commit()
        finally:c.close()

class DeliveredSlot(Moved):
    """A slot delivered before the adopted movement is not re-uploaded under the new source signature."""
    current=CurrentJob.current
    def test_event_accounting_counts_a_delivery_made_before_an_adopted_move(self):
        import delivery_events as events
        old,_=self.current(self.plain,base(),'before')
        j,cfg=self.current(self.q,[extra(17)]+base(),'after')
        self.assertNotEqual(j['review_signature'],old['review_signature'])
        dest=self.tmp/'drive/leaf';dest.mkdir(parents=True);done=dest/'01-hero-square.png';done.write_bytes(b'first-try hero bytes')
        h=desktop.sha(done)
        store=DbStore(self.tmp,self.q)
        def record(**change):
            body={'job':JOB,'slot':'hero:square','sha256':h,'signature':old['review_signature'],'destination':str(done),
                  'destination_name':done.name,'parent_id':'route','remote_id':'file-1','source_sha256':old['source_sha256'],**change}
            with store.connect() as c:
                c.execute('DROP TABLE IF EXISTS desktop_transfers');c.execute('DROP TABLE IF EXISTS desktop_slots')
                c.execute('CREATE TABLE desktop_transfers(id TEXT PRIMARY KEY,job TEXT,slot TEXT,sha256 TEXT,signature TEXT,status TEXT,body TEXT,updated TEXT)')
                c.execute('CREATE TABLE desktop_slots(job TEXT,slot TEXT,transfer_id TEXT)')
                c.execute('INSERT INTO desktop_transfers VALUES(?,?,?,?,?,?,?,?)',('t1',JOB,'hero:square',h,body['signature'],'cloud_verified',json.dumps(body),'now'))
                c.execute('INSERT INTO desktop_slots VALUES(?,?,?)',(JOB,'hero:square','t1'))
        def delivered():
            with patch.object(events.ftd,'current_job',return_value=(j,cfg)),patch.object(events.desktop,'destination',return_value=dest),\
                 patch.object(desktop,'drive_id',return_value='file-1'):
                return events._delivered(store,JOB,'hero:square',h,{})
        record();self.assertTrue(delivered())  # the publisher skips this identical file; the accounting agrees
        record(source_sha256=None);self.assertFalse(delivered())  # no recorded version: never assumed to be a move
        record(signature='other');self.assertFalse(delivered())  # a projection that does not reproduce it: still pending
        record(source_sha256=j['source_sha256']);self.assertFalse(delivered())  # recorded at the current version: no move

    def test_completed_receipt_check_accepts_a_delivery_made_before_an_adopted_move(self):
        old,_=self.current(self.plain,base(),'before')
        j,cfg=self.current(self.q,[extra(17)]+base(),'after')
        out=self.tmp/'outputs/hero-square.png';out.parent.mkdir(parents=True,exist_ok=True);out.write_bytes(b'first-try hero bytes')
        dest=self.tmp/'drive/leaf';dest.mkdir(parents=True,exist_ok=True);h=desktop.sha(out)
        manifest=self.tmp/'manifest.json';manifest.write_text(json.dumps({'exports':[{'job':JOB,'asset_id':'hero-square','slot':'hero:square','sha256':h,'path':'outputs/hero-square.png'}]}))
        def receipt(**change):
            return {'job':JOB,'asset_id':'hero-square','slot':'hero:square','sha256':h,'source':str(out),'signature':old['review_signature'],
                    'destination':str(dest/'01-hero-square.png'),'parent_id':'route','phase':'handed','source_sha256':old['source_sha256'],
                    'first_try_delivery':{'revision':ftd.REVISION,'manifest':{'path':'manifest.json','sha256':desktop.sha(manifest)},'authorization':{}},**change}
        store=Store(self.tmp,self.q)
        def check(body,job=j):
            with patch.object(ftd,'authority'),patch.object(ftd,'current_job',return_value=(job,cfg)),\
                 patch.object(ftd.desktop,'destination',return_value=dest),patch.object(ftd.desktop,'uploads_enabled',return_value=True):
                return ftd.recheck_before_write(store,body,check_release=False)
        self.assertTrue(check(receipt()))  # cleanup accepts the receipt delivered before the adopted movement
        for change,why in (({'source_sha256':None},'recorded no schedule version'),({'phase':'writing'},'new write always binds')):
            with self.subTest(change=change),self.assertRaisesRegex(ValueError,'Current row/route changed: .*'+why):check(receipt(**change))
        with self.assertRaisesRegex(ValueError,'Current row/route changed: .*raw row or route'):  # a changed route is not a row movement
            check(receipt(),job={**j,'route':{'id':'route-2'}})
        with self.assertRaisesRegex(ValueError,'Current row/route changed: no verified row movement'):  # nor is a changed brief
            check(receipt(),job={**j,'brief_revision':'another brief'})

    def test_exact_existing_destination_is_skipped_despite_new_signature(self):
        old,_=self.current(self.plain,base(),'before')
        j,_=self.current(self.q,[extra(17)]+base(),'after')
        self.assertEqual((old['source_row'],j['source_row'],j['source_sha256']),(6,7,self.succ))
        self.assertNotEqual(j['review_signature'],old['review_signature'])
        out=self.tmp/'outputs/hero-square.png';out.parent.mkdir(parents=True,exist_ok=True);out.write_bytes(b'first-try hero bytes')
        dest=self.tmp/'drive/leaf';dest.mkdir(parents=True);done=dest/'01-hero-square.png';done.write_bytes(out.read_bytes())
        h=desktop.sha(out);inode=done.stat().st_ino
        a={'asset_id':'hero-square','role':'hero','export_profile':'square','path':'outputs/hero-square.png','file':{'sha256':h}}
        prior={'job':JOB,'asset_id':a['asset_id'],'slot':'hero:square','sha256':h,'signature':old['review_signature'],'context':old['review_context'],
               'destination':str(done),'destination_name':done.name,'parent_id':'route','remote_id':'file-1'}
        store=DbStore(self.tmp,self.q)
        with store.connect() as c:
            c.execute('CREATE TABLE desktop_transfers(id TEXT PRIMARY KEY,job TEXT,slot TEXT,sha256 TEXT,status TEXT,body TEXT)')
            c.execute('CREATE TABLE desktop_slots(job TEXT,slot TEXT,transfer_id TEXT)')
            c.execute('INSERT INTO desktop_transfers VALUES(?,?,?,?,?,?)',('t1',JOB,'hero:square',h,'cloud_verified',json.dumps(prior)))
            c.execute('INSERT INTO desktop_slots VALUES(?,?,?)',(JOB,'hero:square','t1'))
        marker={'revision':ftd.REVISION,'manifest':{'path':'m','sha256':'0'*64},'authorization':{}}
        def plan(asset,remote='file-1'):
            with patch.object(ftd,'authorize_plan') as auth,patch.object(desktop,'drive_id',return_value=remote):
                r=desktop.plan_file(store,j,asset,dest,first_try_authority=marker)
            self.assertIs(auth.call_args[0][1],j)  # authority is checked against the adopted job
            return r
        self.assertIsNone(plan(a))
        with store.connect() as c:
            self.assertEqual([tuple(r) for r in c.execute('SELECT id,status FROM desktop_transfers')],[('t1','cloud_verified')])
        self.assertEqual((sorted(p.name for p in dest.iterdir()),done.stat().st_ino,desktop.sha(done)),([done.name],inode,h))
        # Controls: the skip depends on the prior file identity and exact bytes, never on the old signature.
        with self.assertRaisesRegex(ValueError,'Existing file ID changed'):plan(a,remote='file-2')
        out.write_bytes(b'revised hero bytes');revised=plan({**a,'file':{'sha256':desktop.sha(out)}})
        self.assertEqual((revised['destination'],revised['remote_id'],revised['previous']['sha256'],revised['signature']),(str(done),'file-1',h,j['review_signature']))
        self.assertEqual(revised['source_sha256'],j['source_sha256'])  # a first-try plan records the version it was made from

if __name__=='__main__':
    unittest.main()

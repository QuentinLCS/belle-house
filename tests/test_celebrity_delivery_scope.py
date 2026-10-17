"""current-celebrity-only-r1: five current celebrity cards deliver although the whole job stays not ready.

Isolated temporary SQLite store and files only; leaf proofs (live r81 evaluate, library eligibility,
timing) are stubbed per test so each hold is exercised on its own. No live Store, config, state or upload.
"""
import contextlib
import copy
import fcntl
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
SNAPSHOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(SNAPSHOT/'scripts'))
import automation_policy
import celebrity_advisory
import celebrity_library
import desktop_delivery as desktop
import desktop_required_delivery as required
import drive_delivery as dd
from test_desktop_delivery import Store

JOB='2026-10-19-morning'
SIG='9'*64
CTX='c'*64
CFG_SHA='7'*64
PROFILES=['square','feed','feed-4x5','story','landscape']
FAMILY='2026-10-19-morning-celebrity-whiteflower-composition-r1'


def card(profile):
    sha=(profile.replace('-','')+'0'*64)[:64].replace('f','a').replace('e','b').replace('d','c')
    sha=''.join(ch if ch in '0123456789abcdef' else '1' for ch in sha)
    return {'asset_id':FAMILY+'-'+profile,'role':'celebrity','stage':'draft','export_profile':profile,'format_family':FAMILY,
            'export_manifest':'outputs/m.json','export_manifest_sha256':'e'*64,'path':'outputs/'+profile+'.png','file':{'sha256':sha},
            'portrait_quality_ok':True,'qa':{'status':'failed','sha256':sha,'context':CTX,'known_defects':['brand mark small on mobile'],
            'critical_findings':[],'inspection_scope':'full_card_native_mobile'}}


def config():
    return {'automatic_upload_enabled':True,'delivery_policy':{'mode':'calendar_horizon','timezone':'Asia/Ho_Chi_Minh'},
            'automation_policy':{'mode':'auto_accept_after_qa','workflow_approved':True,'authorization_basis':'auto'},
            'desktop_delivery':{'enabled':True,'required_deliverable_availability':{'enabled':True},
                'advisory_visual_qa':{'enabled':True,'authorization_basis':'finished images'},
                'current_celebrity_advisory':{'enabled':True,'revision':celebrity_advisory.REVISION},
                'celebrity_library':{'enabled':True,'advisory':{'enabled':True,'revision':celebrity_library.ADVISORY_REVISION,
                    'effective_from':celebrity_library.ADVISORY_EFFECTIVE_FROM,'authorization_basis':'all should be uploaded'}}}}


class Scoped(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory();self.addCleanup(tmp.cleanup);self.root=Path(tmp.name)
        (self.root/'data/state').mkdir(parents=True);(self.root/'config').mkdir();(self.root/'D').mkdir()
        self.store=Store(self.root);self.cfg=config()
        with self.store.connect() as c:
            desktop.init(c);dd.init(c);automation_policy.init(c)
            c.execute('INSERT INTO automation_settings VALUES(1,1,1)')  # automatic acceptance on, as live
        self.lock=(self.root/'data/state/desktop-delivery.lock').open('a');self.addCleanup(self.lock.close)
        fcntl.flock(self.lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        self.cards=[card(p) for p in PROFILES]
        # Actual shape: no user picks, whole job not ready, only the feed card nominated, five siblings expanded.
        self.job={'id':JOB,'date':'2026-10-19','slot':'morning','product':'KAYALI','source_row':95,'brief_revision':'b1',
                  'review_signature':SIG,'review_context':CTX,'decision':{'version':0,'draft_reviews':{}},
                  'delivery_ready':False,'delivery_batch_ready':False,'can_approve':False,'pending_events':0,
                  'delivery_assets':[c for c in self.cards if c['export_profile']=='feed'],'delivery_files':self.cards,
                  'route':{'id':'P'},'evidence':{}}
        self.store.inputs=lambda:({'jobs':[self.job]},self.cfg)
        self.gate_ok=True;self.eligibility=lambda store,j,a,cfg,advisory=False:{'mode':'advisory','assignment':{'source_row':95,'raw_assignment':'Quentin','brief_revision':'b1'}}
        self.due='due';self.writes=[]
        for target,name,fn in ((celebrity_advisory,'evaluate',lambda *a:{'ok':self.gate_ok,'issues':[] if self.gate_ok else ['portrait fit stale']}),
                               (celebrity_library,'full_card_advisory',lambda store,j,a,cfg,authority:self.eligibility(store,j,a,cfg,advisory=True)),
                               (dd,'get_job',lambda store,jid:copy.deepcopy(self.job)),
                               (__import__('delivery_schedule'),'eligibility',lambda *a,**k:{'status':self.due})):
            p=patch.object(target,name,side_effect=fn);p.start();self.addCleanup(p.stop)

    def request(self,scoped=True,files=None):
        r={'job':JOB,'signature':SIG,'config_sha256':CFG_SHA,'files':files or [{'asset_id':c['asset_id'],'sha256':c['file']['sha256']} for c in self.cards]}
        if scoped:r['scope']={'revision':'current-celebrity-only-r1'}
        return r

    def run_request(self,request,writer=None,reconcile=None,sha=None,drive_id=None):
        def write(store,body):
            if 'celebrity_only_scope' in body:
                import celebrity_delivery_scope
                celebrity_delivery_scope.recheck_before_write(store,body)  # the same hook write_file runs
            self.writes.append(copy.deepcopy(body));return 't-'+body['slot']
        def plan(store,j,a,dest,**kw):
            return {'job':j['id'],'asset_id':a['asset_id'],'slot':dd.asset_slot(a),'sha256':a['file']['sha256'],'parent_id':'P',
                    'destination':str(self.root/'D'/(a['export_profile']+'.png')),'signature':j['review_signature']}
        with contextlib.ExitStack() as s:
            for target,name,value in ((required.subprocess,'run',type('R',(),{'returncode':0})()),(desktop,'source_matches',True),
                    (required.quality,'dependency_paths',[]),(required.quality,'capture',{'authority':{},'files':{JOB:{}}}),
                    (desktop,'destination',self.root/'D'),(desktop,'config_paths',(self.root,self.root/'source.xlsm'))):
                s.enter_context(patch.object(target,name,return_value=value))
            s.enter_context(patch.object(desktop,'reconcile_ids',**({'side_effect':reconcile} if reconcile else {'return_value':None})))
            s.enter_context(patch.object(required.quality,'verify',return_value=None))
            s.enter_context(patch.object(desktop,'plan_file',side_effect=plan))
            s.enter_context(patch.object(desktop,'write_file',side_effect=writer or write))
            s.enter_context(patch.object(desktop,'sha',side_effect=sha or (lambda p:CFG_SHA if Path(p).name=='workflow.json' else 'x')))
            if drive_id:s.enter_context(patch.object(desktop,'drive_id',side_effect=drive_id))
            s.enter_context(patch('campaign_file_holds.require_allowed'))
            s.enter_context(patch('read_schedule.read_schedule',return_value={'jobs':[self.job]}))
            s.enter_context(patch('scene_proof_cache.proof_session',return_value=contextlib.nullcontext()))
            s.enter_context(patch.object(celebrity_library,'consume_obligations',return_value={'status':'checked'}))
            return required.run(self.store,request,desktop_lock=self.lock)


class ActualBlockedRoute(Scoped):
    def test_unscoped_request_still_blocks_on_whole_job_acceptance(self):
        """The exact live failure is preserved for the ordinary route: no picks, not ready, not accepted."""
        with self.assertRaisesRegex(ValueError,'Backfill acceptance: .*not_ready'):
            self.run_request(self.request(scoped=False))
        self.assertEqual(self.writes,[])

    def test_scoped_request_delivers_exactly_the_five_cards_while_the_job_stays_not_ready(self):
        before=copy.deepcopy(self.job)
        r=self.run_request(self.request())
        self.assertEqual(r['status'],'handed_to_drive');self.assertEqual(len(self.writes),5)
        self.assertEqual(sorted(b['slot'] for b in self.writes),sorted('celebrity:'+p for p in PROFILES))
        scope=r['celebrity_only_scope']
        self.assertEqual((scope['whole_job_accepted'],scope['quality_pass_claimed']),(False,False))
        self.assertEqual(scope['qa_preserved']['feed'],{'status':'failed','known_defects':['brand mark small on mobile'],'mode':'advisory'})
        for body in self.writes:
            m=body['celebrity_only_scope'];self.assertEqual(m['digest'],scope['digest']);self.assertEqual(m['config_sha256'],CFG_SHA)
        self.assertEqual(self.job,before)  # no picks, readiness or decision invented
        with self.store.connect() as c:
            self.assertIsNone(c.execute('SELECT 1 FROM drive_scopes').fetchone())  # no whole-job scope authorization
            self.assertIsNone(c.execute('SELECT 1 FROM drive_deliveries').fetchone())
            self.assertIsNone(c.execute("SELECT 1 FROM automation_reviews WHERE status LIKE 'policy_accepted%'").fetchone())
        self.assertFalse(desktop.accepted(self.store,self.job))


class Holds(Scoped):
    def assertHeld(self,pattern,request=None):
        with self.assertRaisesRegex(ValueError,pattern):self.run_request(request or self.request())
        self.assertEqual(self.writes,[])

    def test_source_proof_or_critical_qa_hold(self):
        self.gate_ok=False;self.assertHeld('source proof failed')
        self.gate_ok=True
        def critical(*a,**k):raise ValueError('Explicit empty critical_findings required')
        self.eligibility=critical;self.assertHeld('critical_findings')

    def test_a_passed_card_still_needs_its_full_card_evidence(self):
        # the strict QA-passed shortcut of the ordinary library path never satisfies this scope
        with patch.object(celebrity_library,'qa_passed',return_value=True):
            def no_full_card(*a,**k):raise ValueError('Fresh full-card native/mobile QA required, not logo-only review')
            self.eligibility=no_full_card;self.assertHeld('full-card')

    def test_missing_or_extra_or_wrong_hash_files_hold(self):
        files=[{'asset_id':c['asset_id'],'sha256':c['file']['sha256']} for c in self.cards]
        self.assertHeld('exactly the five',self.request(files=files[:4]))
        wrong=copy.deepcopy(files);wrong[0]['sha256']='0'*64
        self.assertHeld('Backfill files differ|exactly the five',self.request(files=wrong))
        self.job['delivery_files']=self.cards[:4]
        self.assertHeld('Backfill files differ')  # requested fifth card is no longer current
        self.assertHeld('five current celebrity profiles',self.request(files=files[:4]))  # the four left cannot opt in

    def test_comment_rejection_or_pending_feedback_hold(self):
        self.cards[1]['comments']=['wrong person'];self.assertHeld('feedback remains blocking')
        self.cards[1].pop('comments');self.cards[2]['review']={'choice':'reject'};self.assertHeld('feedback remains blocking')
        self.cards[2].pop('review');self.job['pending_events']=1;self.assertHeld('Feedback is pending')

    def test_mixed_family_or_two_nominations_hold(self):
        self.cards[3]['export_manifest']='outputs/other.json';self.assertHeld('one current nominated family')
        self.cards[3]['export_manifest']='outputs/m.json';self.job['delivery_assets']=self.cards[:2];self.assertHeld('Exactly one nominated')

    def test_authority_config_and_timing_hold(self):
        self.cfg['desktop_delivery']['celebrity_library']['advisory']['enabled']=False;self.assertHeld('r130')
        self.cfg=config();self.cfg['desktop_delivery']['current_celebrity_advisory']['enabled']=False;self.assertHeld('r81')
        self.cfg=config();self.due='past';self.assertHeld('not due: past')

    def test_assignment_change_holds(self):
        def simon(*a,**k):raise ValueError('Live Graphic Task is not exactly Quentin')
        self.eligibility=simon;self.assertHeld('Quentin')

    def test_non_celebrity_cannot_opt_in(self):
        hero={'asset_id':'hero-square','role':'hero','export_profile':'square','file':{'sha256':'d'*64}}
        self.job['delivery_files']=self.cards+[hero]
        files=[{'asset_id':c['asset_id'],'sha256':c['file']['sha256']} for c in self.cards]+[{'asset_id':'hero-square','sha256':'d'*64}]
        self.assertHeld('exactly the five',self.request(files=files))

    def test_malformed_scope_is_rejected_before_any_store_read(self):
        bad=self.request();bad['scope']={'revision':'current-celebrity-only-r0'}
        self.assertHeld('Exact celebrity-only scope|Exact bounded',bad)
        bad=self.request();bad['scope']={'revision':'current-celebrity-only-r1','extra':True}
        self.assertHeld('Exact celebrity-only scope|Exact bounded',bad)

    def test_change_between_plan_and_second_write_blocks(self):
        import celebrity_delivery_scope
        def flip(store,body):
            celebrity_delivery_scope.recheck_before_write(store,body)
            self.writes.append(body)
            if len(self.writes)==1:self.cards[4]['comments']=['new feedback']  # arrives after the first write
            return 't'
        with self.assertRaisesRegex(ValueError,'feedback remains blocking'):self.run_request(self.request(),writer=flip)
        self.assertEqual(len(self.writes),1)


class JournalMarker(Scoped):
    def planned(self):
        self.run_request(self.request());return copy.deepcopy(self.writes[0])

    def test_real_write_file_rejects_forged_or_out_of_scope_markers_before_staging(self):
        import celebrity_delivery_scope as scope
        body=self.planned()
        cases={'digest':lambda b:b['celebrity_only_scope'].update(digest='0'*64),
               'whole job claim':lambda b:b['celebrity_only_scope'].update(whole_job_accepted=True),
               'pass claim':lambda b:b['celebrity_only_scope'].update(quality_pass_claimed=True),
               'other slot':lambda b:b.update(slot='hero:square'),
               'other bytes':lambda b:b.update(sha256='0'*64),
               'library slot':lambda b:b.update(slot='library:'+b['slot'])}
        for name,change in cases.items():
            with self.subTest(name):
                b=copy.deepcopy(body);change(b)
                with patch.object(desktop,'sha',side_effect=lambda p:CFG_SHA):
                    with self.assertRaises(ValueError):desktop.write_file(self.store,b)
                self.assertFalse((self.root/'data/state/desktop-staging').exists())
        # A consistent marker whose live authority changed (new feedback) is also refused by the real writer.
        self.cards[0]['comments']=['changed'];b=copy.deepcopy(body)
        with patch.object(desktop,'sha',side_effect=lambda p:CFG_SHA):
            with self.assertRaisesRegex(ValueError,'feedback remains blocking'):desktop.write_file(self.store,b)
        with self.store.connect() as c:self.assertIsNone(c.execute('SELECT 1 FROM desktop_transfers').fetchone())

    def test_config_change_since_plan_refuses_the_write(self):
        body=self.planned()
        with patch.object(desktop,'sha',side_effect=lambda p:'8'*64):
            with self.assertRaisesRegex(ValueError,'Configuration changed'):desktop.write_file(self.store,body)

    def test_recovery_leaves_a_forged_marker_for_review_and_restores_nothing(self):
        body=self.planned();body['celebrity_only_scope']['digest']='0'*64
        dest=self.root/'D'/'feed.png';dest.write_bytes(b'torn');token='t-forged'
        backup=self.root/'data/state/desktop-staging'/token;backup.mkdir(parents=True);(backup/'previous-content').write_bytes(b'old')
        body.update(phase='writing',previous={'sha256':'x'},destination=str(dest))
        with self.store.connect() as c:
            c.execute('INSERT INTO desktop_transfers VALUES(?,?,?,?,?,?,?,?)',(token,JOB,body['slot'],body['sha256'],SIG,'reserved',json.dumps(body),'now'))
        r=desktop.recover(self.store,token)
        self.assertEqual(r['outcome'],'celebrity_scope_provenance_failed_left_for_review')
        self.assertEqual(dest.read_bytes(),b'torn')


class LibraryProof(Scoped):
    def setUp(self):
        super().setUp()
        import celebrity_delivery_scope
        self.scope_module=celebrity_delivery_scope

    def handed(self,mark=True,skip=None):
        self.run_request(self.request())
        with self.store.connect() as c:
            for b in self.writes:
                if b['slot']==skip:continue
                body=dict(b) if mark else {k:v for k,v in b.items() if k!='celebrity_only_scope'}
                c.execute('INSERT INTO desktop_transfers VALUES(?,?,?,?,?,?,?,?)',('t-'+b['slot'],JOB,b['slot'],b['sha256'],SIG,'handed_to_drive',json.dumps(body),'now'))
                c.execute('INSERT OR REPLACE INTO desktop_slots VALUES(?,?,?)',(JOB,b['slot'],'t-'+b['slot']))

    def test_proof_only_after_all_five_exact_scoped_dated_handoffs(self):
        self.assertFalse(self.scope_module.dated_proof(self.store,self.job))  # nothing handed yet
        self.handed(skip='celebrity:story')
        self.assertFalse(self.scope_module.dated_proof(self.store,self.job))  # four of five
        with self.store.connect() as c:c.execute('DELETE FROM desktop_slots');c.execute('DELETE FROM desktop_transfers')
        self.writes=[];self.handed()
        self.assertTrue(self.scope_module.dated_proof(self.store,self.job))
        self.cards[0]['comments']=['changed']  # authority no longer re-derives
        self.assertFalse(self.scope_module.dated_proof(self.store,self.job))

    def test_ordinary_unmarked_transfers_give_no_scoped_proof(self):
        self.handed(mark=False)
        self.assertFalse(self.scope_module.dated_proof(self.store,self.job))

    def test_library_sync_accepts_scoped_proof_only_for_scoped_runs(self):
        self.handed()
        self.store.state=lambda:{'jobs':[copy.deepcopy(self.job)]}
        with patch.object(celebrity_library,'original_released',return_value=False):
            scoped=celebrity_library.sync_library(self.store,self.cfg,{JOB:self.job},job_ids=frozenset({JOB}))
            strict=celebrity_library.sync_library(self.store,self.cfg,{JOB:self.job})
        self.assertEqual(scoped[JOB]['status'],'waiting_for_scheduled_delivery')  # passed acceptance, reached the dated-original gate
        self.assertEqual(strict,{})  # the unscoped tick never uses the scoped proof


class ScopedReconciliation(Scoped):
    """The scoped route binds only the exact requested dated slots' current owners, never the global journal."""
    def transfer(self,token,job,slot,sha,name):
        dest=self.root/'D'/name;dest.write_bytes(sha.encode())
        body={'job':job,'slot':slot,'sha256':sha,'destination':str(dest),'destination_name':name,'remote_id':None,'parent_id':'P'}
        with self.store.connect() as c:
            c.execute('INSERT INTO desktop_transfers VALUES(?,?,?,?,?,?,?,?)',(token,job,slot,sha,'sig','handed_to_drive',json.dumps(body),'2020-01-01T00:00:00+00:00'))
            c.execute('INSERT OR REPLACE INTO desktop_slots VALUES(?,?,?)',(job,slot,token))

    def row(self,token):
        with self.store.connect() as c:return tuple(c.execute('SELECT * FROM desktop_transfers WHERE id=?',(token,)).fetchone())

    def setUp(self):
        super().setUp()
        self.old='0'*63+'1'  # an older version currently owning the requested square slot
        self.transfer('t-unrelated','2020-01-01-evening','hero:square','e'*64,'unrelated.png')
        self.transfer('t-old-square',JOB,'celebrity:square',self.old,'old-square.png')
        self.bytes={'workflow.json':CFG_SHA,'unrelated.png':'e'*64,'old-square.png':self.old}
        self.ids={'unrelated.png':'unrelated-cloud-id','old-square.png':'old-square-id'}  # both IDs available now
        self.touched=[]

    def sha(self,p):
        self.touched.append(Path(p).name);return self.bytes.get(Path(p).name,'x')

    def drive_id(self,p):
        self.touched.append(Path(p).name)
        if Path(p).name not in self.ids:raise OSError('no Drive ID')
        return self.ids[Path(p).name]

    def test_scoped_route_never_calls_global_reconcile_and_binds_only_the_exact_owned_slot(self):
        before=self.row('t-unrelated')
        def forbidden(store):raise AssertionError('global reconcile_ids reached from the scoped route')
        r=self.run_request(self.request(),reconcile=forbidden,sha=self.sha,drive_id=self.drive_id)
        self.assertEqual((r['status'],len(self.writes)),('handed_to_drive',5))
        self.assertEqual(self.row('t-unrelated'),before)  # metadata, remote_id None and updated untouched
        self.assertIsNone(json.loads(before[6])['remote_id'])
        self.assertNotIn('unrelated.png',self.touched)  # never read for bytes or Drive identity
        self.assertEqual(json.loads(self.row('t-old-square')[6])['remote_id'],'old-square-id')  # exact owned preimage bound
        self.assertEqual({n for n in self.touched if n!='workflow.json'},{'old-square.png'})

    def test_unscoped_route_still_uses_the_existing_global_reconcile(self):
        calls=[]
        with patch.object(automation_policy,'evaluate',return_value={'accepted':True,'status':'policy_accepted'}), \
             patch.object(dd,'authorize_scope'),patch.object(dd,'enqueue'), \
             patch.object(required.quality,'conclude',return_value={'job':self.job,'accepted':True}), \
             patch.object(required.quality,'current',side_effect=lambda store,c,jid:copy.deepcopy(self.job)):
            self.run_request(self.request(scoped=False),reconcile=lambda store:calls.append('reconcile_ids'))
        self.assertEqual(calls,['reconcile_ids'])


if __name__=='__main__':unittest.main()

"""celebrity-library-advisory-r1: opt-in library copies of full-card advisory celebrity cards.

Run from the snapshot directory with the live scripts/tests appended for read-only imports;
the snapshot celebrity_library.py is loaded first (asserted below).
"""
import copy
import hashlib
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
SNAPSHOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(SNAPSHOT/'scripts'))
import celebrity_library as library
import celebrity_advisory
import desktop_delivery as desktop
import drive_delivery as dd
from test_desktop_delivery import Store

JOB='2027-01-04-evening'  # a future job: no job list or whitelist exists
CTX='ctx-current'
DIGEST='c'*64
PROFILES=['feed','feed-4x5','landscape','square','story']


def authority(**over):
    return {'enabled':True,'revision':library.ADVISORY_REVISION,'effective_from':'2026-10-14T00:00:00+07:00',
            'authorization_basis':'Quentin: "all should be uploaded no matter what"',**over}


def config(advisory=None):
    cfg={'automatic_upload_enabled':True,
         'desktop_delivery':{'enabled':True,'readable_filenames':True,
             'advisory_visual_qa':{'enabled':True,'authorization_basis':'finished images'},
             'current_celebrity_advisory':{'enabled':True,'revision':celebrity_advisory.REVISION},
             'celebrity_library':{'enabled':True}}}
    if advisory is not None:cfg['desktop_delivery']['celebrity_library']['advisory']=advisory
    return cfg


class Fixture(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
        self.root=Path(self.tmp.name);(self.root/'config').mkdir();(self.root/'outputs').mkdir()
        profiles={n:{'size':[10,10]} for n in PROFILES};profiles['collage-left']={'size':[10,15],'optional':True}
        (self.root/'config/export-profiles.json').write_text(json.dumps({'profiles':profiles}))
        self.review={'scope':'full_card_native_mobile','context':CTX,'quality_pass_claimed':False,
                     'outputs':[{'file':{'sha256':DIGEST},'scope':'full_card_native_mobile','critical_findings':[]}]}
        self.write_review()
        self.cfg=config(authority())
        self.raw={'id':JOB,'date':'2027-01-04','slot':'evening','product':'P','source_row':200,'brief_revision':'b1',
                  'source_assignment':{'source_row':200,'raw_assignment':' Quentin '}}
        self.j={**self.raw,'review_context':CTX,'review_signature':'sig','celebrity':{'person':'A Person'},
                'evidence':{'product_name':'Brand Perfume'}}
        self.a={'asset_id':'card-square','role':'celebrity','stage':'final','export_profile':'square','path':'outputs/card.png',
                'file':{'sha256':DIGEST},'portrait_quality_ok':True,
                'qa':{'status':'failed','sha256':DIGEST,'context':CTX,'checked_at':'2026-10-14T03:33:10+00:00',
                      'notes':'Brand mark too small on mobile','known_defects':['brand mark unreadable at 390px'],
                      'critical_findings':[],'inspection_scope':'full_card_native_mobile',
                      'independent_critical_review':{'path':'outputs/review.json','sha256':self.review_sha,
                                                     'checked_at':'2026-10-14T03:36:17+00:00'}}}
        self.evidence={'celebrity_assessment':{'portrait_source':{'source':'p.png','profiles':list(PROFILES)},
                                               'portrait_quality':{'crops_digest':'d'*64}}}
        self.live_row={**self.raw,'source_assignment':None}
        self.live_assignment='Quentin'
        self.held={}
        self.store=Store(self.root)
        with self.store.connect() as c:desktop.init(c)
        self.store.evidence=lambda jid:self.evidence
        self.store.inputs=lambda:({'jobs':[self.raw]},self.cfg)
        self.store.state=lambda:{'jobs':[self.j]}
        self.gate={'ok':True,'revision':celebrity_advisory.REVISION,'issues':[]}
        self.eval_patch=patch.object(celebrity_advisory,'evaluate',side_effect=lambda *a:copy.deepcopy(self.gate))
        self.eval_patch.start();self.addCleanup(self.eval_patch.stop)
        for name,fn in {'config_paths':lambda cfg:(self.root,self.root/'source.xlsm'),
                        'source_matches':lambda store,j,live:live.get('brief_revision')==j['brief_revision']}.items():
            p=patch.object(desktop,name,side_effect=fn);p.start();self.addCleanup(p.stop)
        p=patch('assignment_delivery_source.snapshot',side_effect=self.snapshot);self.snap=p.start();self.addCleanup(p.stop)

    def write_review(self):
        path=self.root/'outputs/review.json';path.write_text(json.dumps(self.review))
        self.review_sha=hashlib.sha256(path.read_bytes()).hexdigest()

    def snapshot(self,source,cfg,jobs):
        return {'expected':{JOB:self.live_row},'held_dates':self.held,'source_sha256':'s'*64,
                'dates':{'2027-01-04':{'delivery_header_projection':{'assignment_values':[
                    {'source_row':200,'raw_assignment':self.live_assignment}]}}}}

    def eligible(self):
        return library.library_eligibility(self.store,self.j,self.a,self.cfg,advisory=True)

    def held_reason(self):
        with self.assertRaises(ValueError) as ctx:self.eligible()
        return str(ctx.exception)


class EligibilityTests(Fixture):
    def test_snapshot_module_is_loaded_not_live(self):
        self.assertTrue(Path(library.__file__).resolve().is_relative_to(SNAPSHOT))

    def test_strict_default_unchanged_for_failed_card_with_known_defects(self):
        self.cfg=config()  # no library advisory authority, even with r81 enabled
        self.a['celebrity_advisory_gate']={'ok':True,'revision':celebrity_advisory.REVISION,'context':CTX,
            'sha256':DIGEST,'current_fit_authenticated':True}
        self.assertFalse(library.qa_passed(self.j,self.a))
        self.assertIsNone(self.eligible());self.snap.assert_not_called()

    def test_strict_pass_stays_strict_without_marker(self):
        with patch.object(library,'qa_passed',return_value=True):
            self.assertEqual(self.eligible(),{'mode':'qa_passed'})

    def test_opt_in_accepts_future_card_and_preserves_failed_qa(self):
        before=copy.deepcopy(self.a)
        r=self.eligible()
        self.assertEqual(self.a,before)
        self.assertEqual((r['mode'],r['revision'],r['qa_status_preserved']),('advisory',library.ADVISORY_REVISION,'failed'))
        self.assertEqual(r['known_defects_preserved'],['brand mark unreadable at 390px'])
        self.assertIs(r['quality_pass_claimed'],False)
        self.assertEqual(r['assignment']['raw_assignment'],'Quentin')
        self.assertEqual(r['independent_critical_review']['sha256'],self.review_sha)
        self.assertNotIn('2026-10-19',Path(library.__file__).read_text())  # no job whitelist

    def test_malformed_or_early_authority_grants_nothing(self):
        for bad in (authority(enabled='true'),authority(enabled=1),authority(revision='celebrity-library-advisory-r0'),
                    authority(authorization_basis=' '),authority(authorization_basis=None),
                    authority(effective_from='2026-10-01T00:00:00+07:00'),authority(effective_from='2026-10-14T00:00:00'),
                    authority(effective_from='garbage'),'yes'):
            self.cfg=config(bad)
            self.assertIsNone(library.advisory_authority(self.cfg),bad);self.assertIsNone(self.eligible())
        self.cfg=config(authority(effective_from='2026-10-13T17:00:00+00:00'))  # same instant
        self.assertEqual(self.eligible()['mode'],'advisory')

    def test_qa_scope_and_critical_fields_hold(self):
        cases={
            'status pending':lambda q:q.update(status='pending'),
            'status missing':lambda q:q.pop('status'),
            'stale context':lambda q:q.update(context='old'),
            'stale hash':lambda q:q.update(sha256='d'*64),
            'logo only':lambda q:q.update(scope='logo_only_with_unchanged_source_evidence'),
            'native only scope':lambda q:q.update(inspection_scope='native_only'),
            'missing scope':lambda q:q.pop('inspection_scope'),
            'missing critical':lambda q:q.pop('critical_findings'),
            'null critical':lambda q:q.update(critical_findings=None),
            'critical present':lambda q:q.update(critical_findings=['wrong face']),
            'old checked_at backfill':lambda q:q.update(checked_at='2026-10-04T10:00:00+00:00'),
            'naive checked_at':lambda q:q.update(checked_at='2026-10-14T10:00:00'),
            'no critical review':lambda q:q.pop('independent_critical_review'),
            'review hash changed':lambda q:q['independent_critical_review'].update(sha256='e'*64),
            'review predates':lambda q:q['independent_critical_review'].update(checked_at='2026-10-13T00:00:00+00:00'),
            'review outside root':lambda q:q['independent_critical_review'].update(path='../../etc/hosts'),
        }
        for name,change in cases.items():
            with self.subTest(name):
                saved=copy.deepcopy(self.a['qa'])
                try:change(self.a['qa']);self.held_reason()
                finally:self.a['qa']=saved

    def test_review_document_must_clear_this_exact_card(self):
        for name,change in {'critical in review':lambda r:r['outputs'][0].update(critical_findings=['face altered']),
                            'logo-only review':lambda r:r.update(scope='logo_only'),
                            'other file':lambda r:r['outputs'][0].update(file={'sha256':'f'*64}),
                            'pass claimed':lambda r:r.update(quality_pass_claimed=True),
                            'stale context':lambda r:r.update(context='old')}.items():
            with self.subTest(name):
                saved=copy.deepcopy(self.review);change(self.review);self.write_review()
                self.a['qa']['independent_critical_review']['sha256']=self.review_sha
                self.held_reason();self.review=saved;self.write_review()
                self.a['qa']['independent_critical_review']['sha256']=self.review_sha
        self.assertEqual(self.eligible()['mode'],'advisory')

    def test_source_proof_is_rerun_live_not_trusted_from_stored_gate(self):
        self.a['celebrity_advisory_gate']={'ok':True,'revision':celebrity_advisory.REVISION,'context':CTX,
            'sha256':DIGEST,'current_fit_authenticated':True}
        for issue in ('Passed exact portrait/crop required','Authentic portrait and inspected export crop must still match',
                      'Current source-bound portrait fit missing','Exact campaign export source-use provenance required',
                      'Celebrity feedback remains blocking'):
            self.gate={'ok':False,'revision':celebrity_advisory.REVISION,'issues':[issue]}
            self.assertIn(issue,self.held_reason())

    def test_real_evaluate_rejects_fabricated_gate_with_missing_portrait(self):
        self.a['celebrity_advisory_gate']={'ok':True,'revision':celebrity_advisory.REVISION,'context':CTX,
            'sha256':DIGEST,'current_fit_authenticated':True}
        self.eval_patch.stop()  # the genuine evaluator: no portrait original exists in this root
        try:self.assertIn('Source proof failed',self.held_reason())
        finally:self.eval_patch.start()

    def test_all_five_portrait_crops_required(self):
        for name,change in {'subset':lambda e:e['celebrity_assessment']['portrait_source'].update(profiles=['square','story']),
                            'optional added':lambda e:e['celebrity_assessment']['portrait_source'].update(profiles=PROFILES+['collage-left']),
                            'duplicate':lambda e:e['celebrity_assessment']['portrait_source'].update(profiles=PROFILES[:4]+['square']),
                            'no digest':lambda e:e['celebrity_assessment']['portrait_quality'].pop('crops_digest')}.items():
            with self.subTest(name):
                saved=copy.deepcopy(self.evidence)
                try:change(self.evidence);self.held_reason()
                finally:self.evidence=saved
        del self.evidence['celebrity_assessment']['portrait_source']['profiles']  # default = the five
        self.assertEqual(self.eligible()['mode'],'advisory')

    def test_fallback_grant_cards_stay_out(self):
        with patch.object(dd,'fallback_grant',return_value={'id':'grant'}):
            self.assertIn('Fallback',self.held_reason())

    def test_assignment_must_be_trimmed_quentin_on_queue_and_live_row(self):
        for value in (None,'',' ','Simon','quentin','Quentin, Simon','None'):
            with self.subTest(queued=value):
                self.raw['source_assignment']={'source_row':200,'raw_assignment':value}
                self.assertIn('Quentin',self.held_reason())
        self.raw['source_assignment']={'source_row':200,'raw_assignment':'Quentin'}
        for value in (None,'','Simon','Quentin Simon'):
            with self.subTest(live=value):
                self.live_assignment=value;self.assertIn('Quentin',self.held_reason())
        self.live_assignment=' Quentin ';self.assertEqual(self.eligible()['mode'],'advisory')

    def test_owner_footage_brief_and_held_dates_reject(self):
        cases={'row':lambda:self.live_row.update(source_row=201),'slot':lambda:self.live_row.update(slot='midday'),
               'product':lambda:self.live_row.update(product='Other'),'missing':lambda:setattr(self,'live_row',None),
               'held date':lambda:self.held.update({'2027-01-04':'unreadable'}),
               'footage':lambda:self.raw.update(production_mode='real_original_footage'),
               'brief':lambda:self.live_row.update(brief_revision='b2'),
               'job row moved':lambda:self.j.update(source_row=199)}
        for name,change in cases.items():
            with self.subTest(name):
                raw,row,j=copy.deepcopy(self.raw),copy.deepcopy(self.live_row),copy.deepcopy(self.j)
                try:change();self.held_reason()
                finally:self.raw,self.live_row,self.j,self.held=raw,row,j,{}
                self.store.state=lambda:{'jobs':[self.j]}

    def test_no_legacy_full_workbook_parser(self):
        with patch('read_schedule.read_schedule',side_effect=AssertionError('legacy parser called')):
            self.assertEqual(self.eligible()['mode'],'advisory')
        self.assertEqual(self.snap.call_args.args[2],[self.raw])


class SyncTests(Fixture):
    def setUp(self):
        super().setUp()
        self.b={**copy.deepcopy(self.a),'asset_id':'card-story','export_profile':'story','file':{'sha256':DIGEST}}
        self.assets=[self.a,self.b];self.written=[]
        stubs={'accepted':lambda store,j:True,'uploads_enabled':lambda cfg:True,
               'plan_file':lambda store,j,a,dest,**kw:{'job':j['id'],'asset_id':a['asset_id'],'slot':'library:celebrity:'+a['export_profile'],
                   'sha256':a['file']['sha256'],'parent_id':kw['parent_id'],'signature':j['review_signature']},
               'write_file':self.write}
        for name,fn in stubs.items():
            p=patch.object(desktop,name,side_effect=fn);p.start();self.addCleanup(p.stop)
        for target,name,fn in ((dd,'delivery_files',lambda j:self.assets),(dd,'get_job',lambda store,jid:self.j),
                               (library,'original_released',lambda *a:True),
                               (library,'library_destination',lambda *a,**k:(self.root/'Celebrities','lib-id'))):
            p=patch.object(target,name,side_effect=fn);p.start();self.addCleanup(p.stop)
        p=patch.object(library.delivery_notifications,'notify_once');self.notify=p.start();self.addCleanup(p.stop)
        self.after_first=None

    def write(self,store,body):
        self.written.append(copy.deepcopy(body))
        if self.after_first and len(self.written)==1:self.after_first()
        return 'transfer-%d'%len(self.written)

    def sync(self,dry_run=False):
        return library.sync_library(self.store,self.cfg,{JOB:self.live_row},dry_run=dry_run,job_ids=frozenset({JOB}))[JOB]

    def test_strict_default_skips_before_release_checks(self):
        self.cfg=config()
        with patch.object(library,'original_released') as released, patch.object(library,'library_destination') as make:
            r=self.sync()
        self.assertEqual((r['status'],r['formats']),('skipped_qa_not_passed',['square','story']))
        released.assert_not_called();make.assert_not_called();self.assertEqual(self.written,[])

    def test_advisory_copy_records_marker_and_preserved_failed_qa(self):
        before=copy.deepcopy(self.assets)
        r=self.sync()
        self.assertEqual(r['status'],'handed_to_drive_advisory');self.assertIs(r['quality_pass_claimed'],False)
        self.assertEqual(r['library_advisory']['square']['qa_status_preserved'],'failed')
        self.assertEqual(len(self.written),2);self.assertEqual(self.assets,before)
        for body in self.written:
            self.assertNotIn('library_eligibility',body);self.assertIs(body['quality_pass_claimed'],False)
            self.assertEqual(body['library_advisory']['known_defects_preserved'],['brand mark unreadable at 390px'])
            self.assertEqual(body['library_advisory']['revision'],library.ADVISORY_REVISION)
        # live source snapshot refreshed at planning and before each write
        self.assertGreaterEqual(self.snap.call_count,4)

    def test_dry_run_writes_and_notifies_nothing(self):
        r=self.sync(dry_run=True)
        self.assertEqual(r['status'],'planned_advisory');self.assertEqual(self.written,[]);self.notify.assert_not_called()

    def test_strict_pass_bodies_carry_no_advisory_marker(self):
        with patch.object(library,'qa_passed',return_value=True):r=self.sync()
        self.assertEqual(r['status'],'handed_to_drive');self.assertNotIn('library_advisory',r)
        for body in self.written:self.assertNotIn('library_advisory',body);self.assertNotIn('library_eligibility',body)

    def test_one_held_format_holds_whole_job(self):
        self.b['qa']['critical_findings']=['face altered']
        r=self.sync()
        self.assertEqual(r['status'],'held_library_advisory');self.assertEqual(list(r['formats']),['story'])
        self.assertEqual(self.written,[])

    def test_original_not_released_or_changed_holds(self):
        with patch.object(library,'original_released',return_value=False):
            self.assertEqual(self.sync()['status'],'waiting_for_scheduled_delivery')
        with patch.object(library,'original_released',side_effect=ValueError('Scheduled celebrity copy changed; library update held')):
            r=self.sync()
        self.assertEqual(r['status'],'blocked');self.assertIn('changed',r['reason']);self.assertEqual(self.written,[])

    def test_authority_withdrawn_before_second_file_blocks(self):
        def withdraw():self.cfg=config(authority(enabled=False))
        self.after_first=withdraw
        r=self.sync()
        self.assertEqual(r['status'],'blocked');self.assertEqual(len(self.written),1)

    def test_assignment_changed_before_second_file_blocks(self):
        def reassign():self.live_assignment='Simon'
        self.after_first=reassign
        r=self.sync();self.assertEqual(r['status'],'blocked');self.assertEqual(len(self.written),1)

    def test_feedback_before_second_file_blocks(self):
        def comment():self.j=dict(self.j,review_signature='sig-after-comment')
        self.after_first=comment
        r=self.sync();self.assertEqual(r['status'],'blocked');self.assertEqual(len(self.written),1)

    def test_summary_reports_advisory_distinct_from_pass(self):
        with patch.object(dd,'asset_slot',side_effect=lambda a:'celebrity:'+a['export_profile']):
            with self.store.connect() as c:
                self.assertEqual(library.summary(c,self.j)['status'],'not_eligible_qa_not_passed')
                self.assertEqual(library.summary(c,self.j,config())['status'],'not_eligible_qa_not_passed')
                for n,a in enumerate(self.assets):
                    body={'library_advisory':{'revision':library.ADVISORY_REVISION,'qa_status_preserved':'failed'}}
                    c.execute('INSERT INTO desktop_transfers VALUES(?,?,?,?,?,?,?,?)',
                              ('t%d'%n,JOB,'library:celebrity:'+a['export_profile'],DIGEST,'sig','cloud_verified',json.dumps(body),'now'))
                    c.execute('INSERT INTO desktop_slots VALUES(?,?,?)',(JOB,'library:celebrity:'+a['export_profile'],'t%d'%n))
                s=library.summary(c,self.j,self.cfg)
        self.assertEqual(s,{'required':2,'handed_to_drive':2,'advisory':2,'quality_pass_claimed':False,
                            'status':'advisory_handed_to_drive'})


if __name__=='__main__':unittest.main()

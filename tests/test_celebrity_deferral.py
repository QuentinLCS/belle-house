"""Opt-in base-set release while a required celebrity card (and/or absent video) is pending."""
import copy
import hashlib
import json
import sqlite3
import sys
import tempfile
import unittest
from datetime import datetime, timezone, timedelta
from pathlib import Path
from unittest.mock import patch
from PIL import Image
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
from dashboard import Store
import automation_policy
import drive_delivery as dd

JOB='2026-10-07-morning'
CELEBRITY={'status':'verified','revision':'celeb-r1','source_revision':'one','person':'Person Name',
    'exact_product':'Exact perfume','sources':[{'kind':'first_person_use','inspected':True,'exact_product_match':True,
    'evidence_excerpt':'I wear it','published_on':'2020-01-01','url':'https://example.test/interview'}]}


def sha(path):return hashlib.sha256(Path(path).read_bytes()).hexdigest()


class DeferralFixture(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup);self.root=Path(self.tmp.name)
        for d in ['data/state/reviews','config','assets','outputs']:(self.root/d).mkdir(parents=True)
        self.job={'id':JOB,'date':'2026-10-07','brief_revision':'one','product':'Perfume','source':{}}
        (self.root/'data/queue.json').write_text(json.dumps({'jobs':[self.job]}))
        (self.root/'data/state/folder-routes.json').write_text(json.dumps({'routes':{'2026-10-07':{'id':'folder','name':'Wednesday'}}}))
        self.config({})
        self.store=Store(self.root)
        original=self.store.probe
        p=patch.object(self.store,'probe',side_effect=lambda f:{'width':90,'height':160,'duration':5} if f.suffix=='.mp4' else original(f))
        p.start();self.addCleanup(p.stop)
        self.ev={'assets':[]}
        for role,size in [('hero',(30,40)),('notes',(40,40)),('detail',(40,40))]:self.add(role,size)
        self.add('video',None)
        self.save();self.context=self.j()['review_context']
        for a in self.ev['assets']:self.pass_qa(a)
        self.save()

    # -- fixture helpers ------------------------------------------------------------------
    def config(self,desktop):
        # Production uses the advisory usage-evidence gate (AGENTS.md).
        (self.root/'config/workflow.json').write_text(json.dumps({'desktop_delivery':desktop,'celebrity_policy':{'usage_evidence_gate':'advisory'}}))
    def add(self,role,size,colour='gray',**extra):
        path=f'outputs/{role}.mp4' if role=='video' else f'outputs/{role}.png'
        if role=='video':(self.root/path).write_bytes(b'video fixture')
        else:Image.new('RGB',size,colour).save(self.root/path)
        asset={'id':role,'role':role,'path':path,'stage':'final','reuse_cleared':True,**extra}
        self.ev['assets'].append(asset);return asset
    def asset(self,role):return next(a for a in self.ev['assets'] if a['role']==role)
    def drop(self,role):self.ev['assets']=[a for a in self.ev['assets'] if a['role']!=role]
    def pass_qa(self,a,status='passed',**extra):
        a['qa']={'status':status,'sha256':sha(self.root/a['path']),'context':self.context,**extra}
    def save(self):(self.root/f'data/state/reviews/{JOB}.json').write_text(json.dumps(self.ev))
    def j(self):return self.store.state()['jobs'][0]
    def with_celebrity(self,card=None):
        self.ev['celebrity_assessment']=CELEBRITY
        if card:
            a=self.add('celebrity',(30,40),celebrity_revision='celeb-r1')
            if card=='passed':self.pass_qa(a)
            elif card=='failed':self.pass_qa(a,'failed',known_defects=['Name overlaps the face'],checks={'text_clear':False},notes='Inspected')
        self.save()
    def both_flags(self):
        self.config({'release_images_while_video_pending':True,'release_images_while_celebrity_pending':True})

class CelebrityDeferralTests(DeferralFixture):
    # -- signatures that must not move ----------------------------------------------------
    def test_normal_signature_unchanged_by_opt_in(self):
        before=self.j()
        self.assertTrue(before['delivery_ready']);self.assertFalse(before['delivery_partial'])
        self.both_flags();after=self.j()
        self.assertEqual(before['review_signature'],after['review_signature'])
        self.assertEqual(dd.scope_digest(before),dd.scope_digest(after))
        self.assertTrue(after['delivery_ready']);self.assertFalse(after['delivery_partial'])
        # A fully passed celebrity card is not "pending": no deferral, normal signature.
        self.with_celebrity('passed');full=self.j()
        self.assertFalse(full['delivery_partial']);self.assertIn('celebrity',{a['role'] for a in full['delivery_files']})
        self.config({});self.assertEqual(self.j()['review_signature'],full['review_signature'])

    def test_existing_video_only_signature_unchanged(self):
        self.drop('video');self.save()
        self.config({'release_images_while_video_pending':True});before=self.j()
        self.assertTrue(before['delivery_partial']);self.assertEqual(before['delivery_pending_roles'],['video'])
        self.both_flags();after=self.j()
        self.assertEqual(before['review_signature'],after['review_signature'])
        self.assertEqual(after['delivery_pending_roles'],['video']);self.assertEqual(after['delivery_excluded'],[])
        self.assertNotIn('full_set',after)

    # -- celebrity deferral ---------------------------------------------------------------
    def test_absent_celebrity_defers_only_when_opted_in(self):
        self.with_celebrity()
        off=self.j()
        self.assertIn('celebrity',off['required_roles']);self.assertFalse(off['delivery_batch_ready'])
        self.config({'release_images_while_celebrity_pending':True});j=self.j()
        self.assertTrue(j['delivery_partial']);self.assertTrue(j['delivery_batch_ready']);self.assertFalse(j['delivery_ready'])
        self.assertEqual(j['delivery_pending_roles'],['celebrity'])
        self.assertIn('celebrity',j['required_roles'])
        self.assertTrue(any(x.startswith('Celebrity image') for x in j['delivery_blockers']))
        self.assertEqual({a['role'] for a in j['delivery_files']},{'hero','notes','detail','video'})
        self.assertEqual({a['role'] for a in j['delivery_assets']},{'hero','notes','detail','video'})
        self.assertIn('celebrity',j['delivery_deferred'])
        self.assertNotEqual(j['review_signature'],off['review_signature'])
        self.assertEqual(j['full_set']['review_signature'],off['review_signature'])
        self.assertEqual(j['selection_progress']['total'],5)

    def test_absent_video_and_pending_celebrity_together(self):
        self.drop('video');self.with_celebrity();self.both_flags();j=self.j()
        self.assertTrue(j['delivery_partial']);self.assertEqual(j['delivery_pending_roles'],['video','celebrity'])
        self.assertEqual({a['role'] for a in j['delivery_files']},{'hero','notes','detail'})
        self.config({'release_images_while_celebrity_pending':True})
        self.assertFalse(self.j()['delivery_batch_ready'])  # video deferral still needs its own opt-in

    def test_existing_unready_video_is_never_dropped(self):
        self.with_celebrity();self.both_flags()
        self.asset('video')['qa']['status']='pending';self.save()
        j=self.j();self.assertFalse(j['delivery_partial']);self.assertFalse(j['delivery_batch_ready'])

    def test_failed_card_is_excluded_with_reasons_and_revision_invalidates(self):
        self.with_celebrity('failed');self.both_flags();j=self.j()
        self.assertTrue(j['delivery_partial']);self.assertNotIn('celebrity',{a['role'] for a in j['delivery_files']})
        [excluded]=j['delivery_excluded']
        card=self.asset('celebrity')
        self.assertEqual(excluded['asset_id'],'celebrity');self.assertEqual(excluded['sha256'],sha(self.root/card['path']))
        self.assertIn('qa_failed',excluded['reasons']);self.assertIn('known_defects',excluded['reasons'])
        # The worker's whole-set fallback path stays closed for a partial batch.
        self.assertIsNone(dd.fallback_grant(j,{'desktop_delivery':{'fallback_exceptions':[]}}))
        Image.new('RGB',(30,40),'white').save(self.root/card['path'])
        self.assertNotEqual(self.j()['review_signature'],j['review_signature'])

    def test_non_celebrity_problems_still_hold_the_base_set(self):
        self.with_celebrity();self.both_flags()
        self.assertTrue(self.j()['delivery_partial'])
        hero=self.asset('hero');keep=copy.deepcopy(hero)
        cases=[('qa pending',lambda:hero['qa'].update(status='pending')),
               ('qa failed',lambda:hero['qa'].update(status='failed',known_defects=['x'])),
               ('source hold',lambda:hero.update(reuse_cleared=False)),
               ('wrong format',lambda:Image.new('RGB',(40,40)).save(self.root/hero['path'])),
               ('stale bytes',lambda:Image.new('RGB',(30,40),'red').save(self.root/hero['path']))]
        for name,change in cases:
            with self.subTest(name):
                change();self.save()
                self.assertFalse(self.j()['delivery_batch_ready'])
                hero.clear();hero.update(copy.deepcopy(keep));Image.new('RGB',(30,40),'gray').save(self.root/hero['path']);self.save()
        self.assertTrue(self.j()['delivery_partial'])

    def test_comments_rejections_and_pending_events_hold(self):
        self.asset('hero')['stage']='draft';self.with_celebrity();self.both_flags()
        def act(action,data):
            j=self.j();self.store.act(JOB,action,data,j['decision']['version'],j['review_signature'])
        def handled():
            with self.store.connect() as c:c.execute('UPDATE events SET handled=?',('now',))
        act('review_draft',{'asset_id':'hero','choice':'pick'})
        self.assertFalse(self.j()['delivery_batch_ready'])  # unhandled pick event
        handled();self.assertTrue(self.j()['delivery_partial'])
        act('comment_draft',{'asset_id':'hero','text':'Fix the shadow'})
        self.assertFalse(self.j()['delivery_batch_ready'])
        handled();self.assertFalse(self.j()['delivery_batch_ready'])  # comment stays bound to these bytes
        self.store=Store(self.root)
        with self.store.connect() as c:c.execute('DELETE FROM decisions')
        probe=patch.object(self.store,'probe',side_effect=lambda f:{'width':90,'height':160,'duration':5} if f.suffix=='.mp4' else Store.probe(self.store,f))
        probe.start();self.addCleanup(probe.stop)
        act('review_draft',{'asset_id':'hero','choice':'pick'});handled()
        self.assertTrue(self.j()['delivery_partial'])
        act('review_draft',{'asset_id':'hero','choice':'reject'});handled()
        self.assertFalse(self.j()['delivery_batch_ready'])

    def test_subset_policy_acceptance_and_card_arrival_invalidates_it(self):
        self.with_celebrity();self.both_flags()
        cfg={'automation_policy':{'mode':'auto_accept_after_qa','workflow_approved':True}}
        c=sqlite3.connect(':memory:');c.row_factory=sqlite3.Row;automation_policy.init(c)
        automation_policy.set_enabled(c,cfg,True,0);c.commit()
        j=self.j()
        self.assertTrue(automation_policy.evaluate(c,cfg,j)['accepted']);self.assertTrue(automation_policy.current(c,cfg,j))
        self.assertFalse(j['delivery_ready'])
        # Acceptance binds the subset: a QA-passed card arriving changes the signature.
        card=self.add('celebrity',(30,40),celebrity_revision='celeb-r1');self.pass_qa(card);self.save()
        full=self.j()
        self.assertFalse(full['delivery_partial']);self.assertFalse(automation_policy.current(c,cfg,full))
        self.assertTrue(automation_policy.evaluate(c,cfg,full)['accepted'])
        c.close()

    def test_contextual_pending_reasons(self):
        self.ev['celebrity_assessment']={**CELEBRITY,'portrait_source':{}};self.save()
        (self.root/'config/workflow.json').write_text(json.dumps({'celebrity_policy':{'portrait_quality_required':True}}))
        self.assertEqual(self.j()['celebrity_pending_reason'],'no_candidate')
        Image.new('RGB',(600,800),'gray').save(self.root/'assets/small.jpg')
        (self.root/'config/export-profiles.json').write_text(json.dumps({'profiles':{'feed':{'size':[1440,1920]}}}))
        self.ev['celebrity_assessment']['portrait_source']={'source':'assets/small.jpg'};self.save()
        j=self.j();self.assertEqual(j['celebrity_pending_reason'],'crop_failed');self.assertIn('feed',j['celebrity_pending'])
        Image.new('RGB',(1500,2000),'gray').save(self.root/'assets/large.jpg')
        self.ev['celebrity_assessment']['portrait_source']={'source':'assets/large.jpg'};self.save()
        self.assertEqual(self.j()['celebrity_pending_reason'],'inspection_pending')
        from portrait_quality import CHECKS
        self.ev['celebrity_assessment']['portrait_quality']={'status':'passed','source_sha256':sha(self.root/'assets/large.jpg'),
            'checked_at':'2026-10-01','notes':'fixture',**{k:True for k in CHECKS}};self.save()
        j=self.j();self.assertEqual(j['celebrity_pending_reason'],'awaiting_composition')
        self.assertEqual(sum('Celebrity' in x for x in j['delivery_blockers']),1)


class CelebrityFeedbackAndContextTests(DeferralFixture):
    """Root review regressions: handled feedback, real fallback precedence, researched candidates, partial summaries."""
    def act(self,action,data):
        j=self.j();self.store.act(JOB,action,data,j['decision']['version'],j['review_signature'])
    def handled(self):
        with self.store.connect() as c:c.execute('UPDATE events SET handled=?',('now',))
    def second_card(self,stage='draft',**extra):
        Image.new('RGB',(30,40),'navy').save(self.root/'outputs/celebrity-r2.png')
        a={'id':'celebrity-r2','role':'celebrity','path':'outputs/celebrity-r2.png','stage':stage,'reuse_cleared':True,
           'celebrity_revision':'celeb-r1',**extra}
        self.pass_qa(a,'failed',known_defects=['Logo too small'],checks={'logo':False},notes='Inspected')
        self.ev['assets'].append(a);self.save();return a

    def test_handled_comment_or_rejection_on_celebrity_still_holds(self):
        for action,data in [('comment_draft',{'text':'Face is cropped'}),('review_draft',{'choice':'reject'})]:
            with self.subTest(action):
                self.setUp()
                self.with_celebrity('failed');self.both_flags()
                self.asset('celebrity').update(stage='draft',production_candidate=True);self.save()
                self.assertTrue(self.j()['delivery_partial'])
                self.act(action,{'asset_id':'celebrity',**data});self.handled()
                j=self.j()
                self.assertFalse(j['delivery_partial']);self.assertFalse(j['delivery_batch_ready'])
                self.assertEqual(j['pending_events'],0)

    def test_superseded_feedback_does_not_block_new_revision(self):
        self.with_celebrity('failed');self.both_flags()
        old=self.asset('celebrity');old.update(stage='draft',production_candidate=True);self.save()
        self.act('comment_draft',{'asset_id':'celebrity','text':'Redo the layout'});self.handled()
        self.assertFalse(self.j()['delivery_partial'])
        old['stage']='archived';self.second_card(production_candidate=True)
        j=self.j();self.assertTrue(j['delivery_partial']);self.assertEqual(j['delivery_pending_roles'],['celebrity'])
        # Also when the old commented draft stays a draft but a newer revision is the chosen final.
        old['stage']='draft';self.ev['assets'][-1]['stage']='final';self.save()
        j=self.j();self.assertTrue(j['delivery_partial'])
        self.assertEqual([x['asset_id'] for x in j['delivery_excluded']],['celebrity-r2'])

    def test_non_celebrity_incomplete_format_family_stays_blocking(self):
        self.with_celebrity();self.both_flags();self.assertTrue(self.j()['delivery_partial'])
        hero=self.asset('hero');hero.update(format_family='hero-r1',export_profile='feed',sha256=hero['qa']['sha256']);self.save()
        j=self.j();self.assertFalse(j['delivery_batch_ready'])
        self.assertTrue(any('incomplete required image format family' in b for b in j['delivery_blockers']))

    def test_researched_candidates_are_not_reported_as_missing_research(self):
        def research(*statuses):
            return {'candidates':[{'path':f'outputs/c{i}.jpg','size':[1000,667],'quality_geometry':{'status':st,
                'crops':{'square':{'upscaled':st=='blocked'},'story':{'upscaled':st=='blocked'}}}} for i,st in enumerate(statuses)],
                'limitations':'Search covered one publisher only.'}
        (self.root/'config/workflow.json').write_text(json.dumps({'celebrity_policy':{'portrait_quality_required':True,'usage_evidence_gate':'advisory'}}))
        self.ev['celebrity_assessment']={**CELEBRITY,'portrait_status':'needs_portrait','portrait_research':research('blocked','blocked')};self.save()
        j=self.j();self.assertEqual(j['celebrity_pending_reason'],'recorded_candidates_failed')
        self.assertIn('2 researched',j['celebrity_pending']);self.assertIn('square, story',j['celebrity_pending'])
        self.assertIn('not proof',j['celebrity_pending']);self.assertNotIn('No portrait candidate',j['celebrity_pending'])
        self.ev['celebrity_assessment']['portrait_research']=research('blocked','passed');self.save()
        self.assertEqual(self.j()['celebrity_pending_reason'],'candidate_selection_pending')
        self.ev['celebrity_assessment'].pop('portrait_research');self.save()
        self.assertEqual(self.j()['celebrity_pending_reason'],'no_candidate')

    def test_partial_summaries_stay_labelled_partial(self):
        self.with_celebrity();self.both_flags();j=self.j()
        self.assertEqual((j['delivery']['partial'],j['delivery']['pending_roles']),(True,['celebrity']))
        with self.store.connect() as c:
            dd.enqueue(c,j)
            for a in j['delivery_files']:
                c.execute("INSERT INTO drive_transfers VALUES(?,?,?,?,?)",(a['asset_id'],'d','verified','now',json.dumps(
                    {'job':JOB,'asset_id':a['asset_id'],'sha256':a['file']['sha256'],'parent_id':'folder','filename':a['asset_id'],'remote_id':'r-'+a['asset_id']})))
            c.execute("UPDATE drive_deliveries SET status='uploaded'")
        d=self.j()['delivery']
        self.assertEqual(d['status'],'uploaded');self.assertTrue(d['partial']);self.assertEqual(d['pending_roles'],['celebrity'])
        self.assertEqual(d['scope'],'partial_base_set')
        import desktop_delivery as desktop
        with self.store.connect() as c:
            desktop.init(c)
            a=j['delivery_files'][0]
            c.execute('INSERT INTO desktop_transfers VALUES(?,?,?,?,?,?,?,?)',('t',JOB,dd.asset_slot(a),a['file']['sha256'],'s','cloud_verified',json.dumps({'remote_id':'r','destination_name':'n'}),'now'))
            c.execute('INSERT INTO desktop_slots VALUES(?,?,?)',(JOB,dd.asset_slot(a),'t'))
            summary=desktop.delivery_summary(c,j)
        self.assertEqual((summary['partial'],summary['pending_roles']),(True,['celebrity']))


class RealCelebrityFallbackPrecedenceTests(DeferralFixture):
    """A genuine exact whole-set grant (real portrait/fit evidence, no fallback_grant mock) beats deferral."""
    def compose_failed_card(self):
        import shutil
        import compose_image_set as compose
        from portrait_quality import CHECKS,FIT_FIELDS,assess
        repo=Path(__file__).resolve().parents[1]
        shutil.copy(repo/'config/export-profiles.json',self.root/'config/export-profiles.json')
        root=self.root.resolve()
        Image.new('RGB',(3072,4080),'#665544').save(root/'assets/portrait.jpg')
        Image.new('RGBA',(320,1000),(220,180,90,255)).save(root/'outputs/bottle.png')
        Image.new('RGBA',(240,100),(255,255,255,255)).save(root/'outputs/logo.png')
        portrait={'protected_box':[.48,.18,.82,.5],'focal_point':[.61,.37]}
        source=root/'assets/portrait.jpg'
        review={'status':'passed','source_sha256':sha(source),'checked_at':'2026-10-01','notes':'Isolated fixture',**{k:True for k in CHECKS}}
        review['crops_digest']=assess(source,portrait,review,compose.PROFILES)['crops_digest']
        fit={'status':'passed','source_sha256':sha(source),'assessment_revision':'scent-r1','checked_at':'2026-10-01',**{k:'Isolated fit fixture' for k in FIT_FIELDS}}
        layouts={n:{'bottle':[.75,.15,.20,.40],'logo':[.06,.55,.23],'person':[.06,.73,.6,.045],'perfume':[.06,.81,.6,.03],'brand':[.06,.88,.6,.018]} for n in compose.PROFILES}
        spec={'kind':'celebrity','output_dir':'celeb','person':'Person Name','perfume':'Exact perfume','brand':'Dior','bottle':'bottle.png','logo':'logo.png',
              'portrait':{'source':'../assets/portrait.jpg',**portrait},'layouts':layouts,'context':{'assessment_revision':'scent-r1'},
              'portrait_quality':review,'portrait_fit':fit}
        (root/'outputs/spec.json').write_text(json.dumps(spec))
        output=compose.compose(root/'outputs/spec.json')
        manifest=json.loads((output/'photos/manifest.json').read_text())
        # Fallback grants never cover video, so this set uses a still story.
        self.drop('video');self.ev['story_plan']={'format':'still'};self.add('story',(90,160))
        # A new scent revision changes the review context: re-record base QA for it.
        self.ev['scent_assessment']={'revision':'scent-r1'}
        self.ev['celebrity_assessment']={**CELEBRITY,'portrait_source':{'source':'assets/portrait.jpg',**portrait},'portrait_quality':review}
        self.save();self.context=self.j()['review_context']
        for a in self.ev['assets']:self.pass_qa(a)
        for e in manifest['exports']:
            rel=str((output/'photos'/e['filename']).relative_to(root))
            card={'id':'celebrity-'+e['profile'],'role':'celebrity','path':rel,'stage':'final' if e['profile']=='feed' else 'draft',
                  'export_profile':e['profile'],'format_family':'celebrity-r1','sha256':e['output_sha256'],'reuse_cleared':True,
                  'export_manifest':str((output/'photos/manifest.json').relative_to(root)),'celebrity_revision':'celeb-r1'}
            self.pass_qa(card,'failed',known_defects=['Name crowds the chin'],checks={'text_clear':False},notes='Actual export inspected')
            self.ev['assets'].append(card)
        self.save()

    def grant(self,j,**overrides):
        g={'id':'celebrity-fallback','job':JOB,'signature':j['full_set']['review_signature'],'context':j['review_context'],
           'files_digest':j['full_set']['files_digest'],'qa_digest':j['full_set']['qa_digest'],'decision_version':j['decision']['version'],
           'basis':'User: "Same for celebrities" (isolated test)','expires_at':(datetime.now(timezone.utc)+timedelta(hours=1)).isoformat(),**overrides}
        cfg=json.loads((self.root/'config/workflow.json').read_text());cfg['desktop_delivery']['fallback_exceptions']=[g]
        (self.root/'config/workflow.json').write_text(json.dumps(cfg));return g

    def setUp(self):
        super().setUp()
        self.compose_failed_card()
        self.both_flags()
        cfg=json.loads((self.root/'config/workflow.json').read_text())
        cfg['celebrity_policy']['portrait_quality_required']=True
        (self.root/'config/workflow.json').write_text(json.dumps(cfg))

    def test_exact_grant_takes_precedence_then_expiry_and_source_qa_invalidate(self):
        deferred=self.j()
        self.assertTrue(deferred['delivery_partial']);self.assertEqual(len(deferred['delivery_excluded']),5)
        self.assertTrue(all(x['reasons'][:1]==['qa_failed'] for x in deferred['delivery_excluded']))
        g=self.grant(deferred)
        full=self.j()
        self.assertFalse(full['delivery_partial']);self.assertTrue(full['delivery_ready'])
        self.assertEqual(full['review_signature'],deferred['full_set']['review_signature'])
        self.assertEqual(sum(a['role']=='celebrity' for a in full['delivery_files']),5)
        self.assertEqual(dd.fallback_grant(full,json.loads((self.root/'config/workflow.json').read_text())),g)
        self.assertFalse(dd.qa_ready(full))  # failed QA stays failed
        # Video stays excluded: the same grant cannot cover a set that contains a video file.
        with_video={**full,'delivery_files':full['delivery_files']+[{'asset_id':'v','role':'video','file':{'sha256':'x'},'qa':{}}]}
        self.assertIsNone(dd.fallback_grant(with_video,json.loads((self.root/'config/workflow.json').read_text())))
        # Expired grant: back to base-only deferral.
        self.grant(deferred,expires_at=(datetime.now(timezone.utc)-timedelta(minutes=1)).isoformat())
        self.assertTrue(self.j()['delivery_partial'])
        # Source portrait review no longer passed: the grant cannot apply; card is deferred again.
        self.grant(deferred)
        self.ev['celebrity_assessment']['portrait_quality']={**self.ev['celebrity_assessment']['portrait_quality'],'status':'pending'};self.save()
        j=self.j()
        self.assertEqual(j['celebrity']['quality_check']['status'],'blocked')
        self.assertTrue(j['delivery_partial']);self.assertIsNone(dd.fallback_grant({**j,'delivery_partial':False},json.loads((self.root/'config/workflow.json').read_text())))


class PartialReceiptTests(unittest.TestCase):
    def test_worker_receipt_records_pending_roles_and_exclusions(self):
        import desktop_delivery as desktop
        from test_desktop_delivery import Store as DesktopStore
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);store=DesktopStore(root)
            with store.connect() as c:desktop.init(c);dd.init(c)
            src=root/'outputs/hero.png';src.parent.mkdir();src.write_bytes(b'hero')
            dest=root/'drive';dest.mkdir()
            store.inputs=lambda:({}, {'desktop_delivery':{'readable_filenames':True}})
            a={'asset_id':'hero','role':'hero','export_profile':'feed','path':'outputs/hero.png','file':{'sha256':desktop.sha(src)}}
            j={'id':'j','date':'2026-10-07','slot':'morning','product':'P','review_signature':'s','review_context':'ctx',
               'route':{'id':'dated'},'decision':{'version':1},'delivery_assets':[a],'delivery_files':[a],'delivery_partial':True,
               'delivery_pending_roles':['celebrity'],'delivery_excluded':[{'asset_id':'card','sha256':'c','reasons':['qa_failed'],'role':'celebrity'}]}
            body=desktop.plan_file(store,j,a,dest)
            self.assertEqual(body['partial_release'],{'pending_roles':['celebrity'],'excluded':[{'asset_id':'card','sha256':'c','reasons':['qa_failed']}]})
            self.assertIsNone(body['fallback_acceptance'])
            j['delivery_partial']=False
            self.assertNotIn('partial_release',desktop.plan_file(store,j,a,dest))


class CelebrityFallbackTests(unittest.TestCase):
    def setUp(self):
        self.at=datetime(2026,10,1,tzinfo=timezone.utc)
        self.card={'asset_id':'card','role':'celebrity','file':{'sha256':'bytes'},'portrait_quality_ok':True,
            'portrait_fit':{'status':'passed'},'qa':{'status':'failed','sha256':'bytes','context':'ctx',
            'known_defects':['Name too close to chin'],'checks':{'text_clear':False},'notes':'Inspected export'}}
        self.j={'id':'job','review_signature':'sig','review_context':'ctx','decision':{'version':1},'delivery_ready':True,
                'delivery_files':[self.card],'delivery_assets':[self.card],'celebrity':{'quality_check':{'status':'passed'}}}
        self.g={'id':'g','job':'job','signature':'sig','context':'ctx','decision_version':1,'basis':'User: base version',
                'expires_at':(self.at+timedelta(hours=1)).isoformat()}
        self.cfg={'desktop_delivery':{'fallback_exceptions':[self.g]}}
    def ready(self):
        self.g.update(files_digest=dd.scope_digest(self.j),qa_digest=dd.fallback_qa_digest(self.j))
        return dd.fallback_grant(self.j,self.cfg,self.at)
    def test_failed_card_with_passed_portrait_and_exact_grant(self):
        self.assertEqual(self.ready(),self.g)
        self.cfg['desktop_delivery']['fallback_exceptions']=[];self.assertIsNone(self.ready())
    def test_source_portrait_and_fit_must_have_passed(self):
        for change in [lambda:self.card.update(portrait_quality_ok=False),lambda:self.card.pop('portrait_quality_ok'),
                       lambda:self.card.update(portrait_fit={'status':'not_recorded'}),lambda:self.card.pop('portrait_fit'),
                       lambda:self.j['celebrity'].update(quality_check={'status':'blocked'}),lambda:self.j.pop('celebrity')]:
            keep=copy.deepcopy((self.card,self.j));change()
            self.assertIsNone(self.ready())
            self.card.clear();self.card.update(keep[0]);self.j.clear();self.j.update(keep[1]);self.j['delivery_files']=self.j['delivery_assets']=[self.card]
    def test_unknown_qa_video_and_partial_stay_unsupported(self):
        for q in [{},{'status':'pending','sha256':'bytes','context':'ctx'},{**self.card['qa'],'known_defects':[]}]:
            keep=self.card['qa'];self.card['qa']=q;self.assertIsNone(self.ready());self.card['qa']=keep
        self.card['role']='video';self.assertIsNone(self.ready());self.card['role']='celebrity'
        self.j['delivery_partial']=True;self.assertIsNone(self.ready())


if __name__=='__main__':unittest.main()

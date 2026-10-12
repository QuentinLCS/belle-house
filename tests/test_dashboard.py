import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from PIL import Image
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
from dashboard import Store, Conflict

class DashboardTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup);self.root=Path(self.tmp.name)
        for d in ['data/state/reviews','config','assets','outputs']:(self.root/d).mkdir(parents=True)
        self.job={'id':'2026-09-28-morning','date':'2026-09-28','brief_revision':'one','product':'Perfume','source':{}}
        (self.root/'data/queue.json').write_text(json.dumps({'jobs':[self.job]}))
        (self.root/'config/workflow.json').write_text('{}')
        (self.root/'data/state/folder-routes.json').write_text(json.dumps({'routes':{'2026-09-28':{'id':'folder','name':'Monday'}}}))
        self.store=Store(self.root)
    def j(self):return self.store.state()['jobs'][0]
    def act(self,action,data={}):
        j=self.j();return self.store.act(self.job['id'],action,data,j['decision']['version'],j['review_signature'])
    def finals(self,duration=4):
        assets=[]
        for role,size in [('hero',(30,40)),('notes',(40,40)),('detail',(40,40))]:
            p=f'outputs/{role}.png';Image.new('RGB',size).save(self.root/p)
            assets.append({'role':role,'path':p,'stage':'final','reuse_cleared':True})
        (self.root/'outputs/story.mp4').write_bytes(b'test video fixture')
        assets.append({'role':'video','path':'outputs/story.mp4','stage':'final','reuse_cleared':True})
        (self.root/'data/state/reviews/2026-09-28-morning.json').write_text(json.dumps({'assets':assets}))
        original=self.store.probe
        self.probe=patch.object(self.store,'probe',side_effect=lambda p: {'width':90,'height':160,'duration':duration} if p.suffix=='.mp4' else original(p))
        self.probe.start();self.addCleanup(self.probe.stop)
    def drafts(self):
        assets=[]
        for i in range(2):
            path=f'outputs/draft-{i}.png';Image.new('RGB',(30,40),('red','blue')[i]).save(self.root/path)
            assets.append({'id':str(i),'role':'hero','path':path,'stage':'draft'})
        (self.root/'data/state/reviews/2026-09-28-morning.json').write_text(json.dumps({'assets':assets}))
    def test_unresolved_intake_does_not_stop_other_products(self):
        pending={**self.job,'id':'2026-10-13-extra-reel','date':'2026-10-13',
                 'product':'Unclassified scheduled product','product_type':'unresolved'}
        perfume={**pending,'id':'2026-10-13-morning','product_type':'perfume'}
        (self.root/'data/queue.json').write_text(json.dumps({'jobs':[pending,perfume]}))
        (self.root/'config/workflow.json').write_text(json.dumps({
            'fifth_photo_policy':{'enabled':True,'revision':'five-photos-r1'}}))
        before=(self.root/'data/queue.json').read_bytes()
        jobs={j['id']:j for j in self.store.state()['jobs']}
        self.assertEqual(jobs[pending['id']]['product_type'],'unresolved')
        self.assertFalse(jobs[pending['id']]['delivery_batch_ready'])
        self.assertTrue(any('Resolve the product category' in b for b in jobs[pending['id']]['delivery_blockers']))
        self.assertIn('studio_fifth',jobs[perfume['id']]['required_roles'])
        self.assertEqual(before,(self.root/'data/queue.json').read_bytes())
        pending['photo_set_revision']='five-photos-r1'
        (self.root/'data/queue.json').write_text(json.dumps({'jobs':[pending,perfume]}))
        self.assertFalse(self.store.state()['jobs'][0]['delivery_batch_ready'])

    def test_unresolved_category_cannot_release_existing_images_as_partial_set(self):
        self.finals()
        self.job['product_type']='unresolved'
        (self.root/'data/queue.json').write_text(json.dumps({'jobs':[self.job]}))
        (self.root/'config/workflow.json').write_text(json.dumps({
            'desktop_delivery':{'release_images_while_video_pending':True},
            'fourth_closed_box_policy':{'enforce':True}}))
        p=self.root/'data/state/reviews/2026-09-28-morning.json'
        evidence=json.loads(p.read_text())
        evidence['assets']=[a for a in evidence['assets'] if a['role']!='video']
        context=self.store.draft_context(self.job,evidence)
        import hashlib
        for a in evidence['assets']:
            a['qa']={'status':'passed','sha256':hashlib.sha256((self.root/a['path']).read_bytes()).hexdigest(),'context':context}
        p.write_text(json.dumps(evidence))
        j=self.j()
        self.assertFalse(j['delivery_ready'])
        self.assertFalse(j['delivery_batch_ready'])
        self.assertFalse(j['can_approve'])
        self.assertFalse(j['delivery_partial'])
        import automation_policy
        cfg={'automation_policy':{'workflow_approved':True,'mode':'auto_accept_after_qa'}}
        with self.store.connect() as c:
            c.execute('INSERT OR REPLACE INTO automation_settings VALUES(1,1,1)')
            self.assertFalse(automation_policy.evaluate(c,cfg,j)['accepted'])
    def test_boost_requires_current_explained_allocation_matching_story_type(self):
        self.finals()
        self.job['source']['Boost?']='YES'
        (self.root/'data/queue.json').write_text(json.dumps({'jobs':[self.job]}))
        (self.root/'config/workflow.json').write_text(json.dumps({'video_format_policy':{'require_boost_allocation_audit':True}}))
        self.assertTrue(any('allocation is unresolved' in x for x in self.j()['delivery_blockers']))
        p=self.root/'data/state/reviews/2026-09-28-morning.json';ev=json.loads(p.read_text())
        ev['story_plan']={'format':'short','allocation':{'revision':'boost-audit-v2','source_revision':'one','status':'selected','reason':'Verified boost priority'}}
        p.write_text(json.dumps(ev))
        self.assertFalse(any('allocation is unresolved' in x for x in self.j()['delivery_blockers']))
        ev['story_plan']['format']='still';p.write_text(json.dumps(ev))
        self.assertTrue(any('allocation is unresolved' in x for x in self.j()['delivery_blockers']))
        ev['story_plan']['allocation']['status']='deferred_budget';p.write_text(json.dumps(ev))
        self.assertFalse(any('allocation is unresolved' in x for x in self.j()['delivery_blockers']))
    def test_missing_video_releases_only_complete_checked_images(self):
        self.finals()
        (self.root/'config/workflow.json').write_text(json.dumps({'desktop_delivery':{'release_images_while_video_pending':True}}))
        p=self.root/'data/state/reviews/2026-09-28-morning.json';ev=json.loads(p.read_text())
        ev['assets']=[a for a in ev['assets'] if a['role']!='video']
        p.write_text(json.dumps(ev))
        j=self.j()
        for a in ev['assets']:
            import hashlib
            a['qa']={'status':'passed','sha256':hashlib.sha256((self.root/a['path']).read_bytes()).hexdigest(),'context':j['review_context']}
        p.write_text(json.dumps(ev));j=self.j()
        self.assertFalse(j['delivery_ready'])
        self.assertTrue(j['delivery_batch_ready'])
        self.assertEqual(j['delivery_pending_roles'],['video'])
        self.assertEqual({a['role'] for a in j['delivery_files']},{'hero','notes','detail'})
        ev['assets'][0]['qa']['status']='pending';p.write_text(json.dumps(ev))
        self.assertFalse(self.j()['delivery_batch_ready'])
        ev['assets']=ev['assets'][1:];p.write_text(json.dumps(ev))
        self.assertFalse(self.j()['delivery_batch_ready'])
    def test_legacy_scent_display_shapes_do_not_change_source_context(self):
        e={'product_name':'Sauvage','scent_assessment':{'product':{'product_name':'Sauvage'},'character':'Fresh, aromatic','quick_view':{'palette':[{'hex':'#51788F','label':'Water'}]}}}
        before=self.store.draft_context(self.job,e)
        a=self.store.assessment(e)
        self.assertEqual(a['character'],['Fresh, aromatic'])
        self.assertEqual(a['quick_view']['palette'][0]['color'],'#51788F')
        self.assertEqual(self.store.draft_context(self.job,e),before)
    def test_pick_and_comment_durable_with_exact_hash_and_medium(self):
        self.drafts();self.act('review_draft',{'asset_id':'0','choice':'pick'})
        self.act('comment_draft',{'asset_id':'0','text':'Keep this lighting'})
        a=Store(self.root).state()['jobs'][0]['assets'][0]
        self.assertEqual(a['review']['choice'],'pick')
        self.assertEqual(a['comments'][0]['sha256'],a['file']['sha256'])
        self.assertEqual(a['comments'][0]['medium'],'images')
        self.assertEqual(len(self.store.events(True)),2)
        self.assertFalse(self.j()['approval_current'])
    def test_only_one_pick_per_role(self):
        self.drafts()
        for i in ['0','1']:self.act('review_draft',{'asset_id':i,'choice':'pick'})
        self.assertEqual([a['review']['choice'] for a in self.j()['assets']],['clear','pick'])
        self.act('review_draft',{'asset_id':'1','choice':'reject'})
        self.assertEqual(self.j()['assets'][1]['review']['choice'],'reject')
    def test_archived_pick_does_not_complete_replacement_role(self):
        self.drafts();self.act('review_draft',{'asset_id':'0','choice':'pick'})
        p=self.root/'data/state/reviews/2026-09-28-morning.json'
        e=json.loads(p.read_text());e['assets'][0]['stage']='archived';p.write_text(json.dumps(e))
        self.assertEqual(self.j()['selection_progress']['selected'],0)
        self.assertFalse(self.j()['delivery_assets'])
    def test_changed_draft_invalidates_pick_and_comment(self):
        self.drafts();self.act('review_draft',{'asset_id':'0','choice':'pick'})
        self.act('comment_draft',{'asset_id':'0','text':'Nice'})
        Image.new('RGB',(30,40),'green').save(self.root/'outputs/draft-0.png')
        self.assertIsNone(self.j()['assets'][0]['review']);self.assertEqual(self.j()['assets'][0]['comments'],[])
    def test_added_candidate_preserves_existing_pick(self):
        self.drafts();self.act('review_draft',{'asset_id':'0','choice':'pick'})
        p=self.root/'data/state/reviews/2026-09-28-morning.json';e=json.loads(p.read_text())
        e['assets'].append({'id':'2','role':'notes','path':'outputs/draft-1.png','stage':'draft'});p.write_text(json.dumps(e))
        self.assertEqual(self.j()['assets'][0]['review']['choice'],'pick')
    def test_stale_tabs_cannot_overwrite_choices(self):
        self.drafts();j=self.j();self.act('review_draft',{'asset_id':'0','choice':'pick'})
        with self.assertRaises(Conflict):self.store.act(self.job['id'],'review_draft',{'asset_id':'0','choice':'reject'},0,j['review_signature'])
    def test_missing_or_final_asset_cannot_be_picked(self):
        with self.assertRaises(ValueError):self.act('review_draft',{'asset_id':'missing','choice':'pick'})
        self.finals()
        with self.assertRaises(ValueError):self.act('review_draft',{'asset_id':'outputs/hero.png','choice':'pick'})
    def test_empty_review_cannot_approve(self):
        with self.assertRaises(ValueError):self.act('approve_delivery')
        self.assertFalse(self.j()['approval_current'])
    def test_approval_invalidates_on_file_change(self):
        self.finals();self.act('approve_delivery');self.assertTrue(self.j()['approval_current'])
        Image.new('RGB',(30,40),'red').save(self.root/'outputs/hero.png')
        self.assertFalse(self.j()['approval_current'])
    def test_over_eight_seconds_is_rejected(self):
        self.finals(8.1);self.assertFalse(self.j()['can_approve'])
    def test_required_audio_blocks_silent_final_without_forging_review(self):
        self.finals()
        (self.root/'config/workflow.json').write_text(json.dumps({'video_audio_policy':{'required':True}}))
        self.assertFalse(self.j()['can_approve'])
        with patch.object(self.store,'probe',return_value={'width':90,'height':160,'duration':4,'audio':True}):
            self.assertTrue(self.store.asset('outputs/story.mp4')['audio'])
        self.assertFalse(self.j()['approval_current'])
    def test_feature_requires_matching_plan_and_asset_and_invalidates_approval(self):
        self.finals(12);self.assertFalse(self.j()['can_approve'])
        p=self.root/'data/state/reviews/2026-09-28-morning.json'
        evidence=json.loads(p.read_text());evidence['assets'][-1]['video_format']='feature'
        p.write_text(json.dumps(evidence));self.assertFalse(self.j()['can_approve'])
        evidence['motion_brief']={'format':'feature','revision':'feature-1'}
        p.write_text(json.dumps(evidence));self.assertTrue(self.j()['can_approve'])
        self.act('approve_delivery');self.assertTrue(self.j()['approval_current'])
        evidence['motion_brief']['format']='short'
        p.write_text(json.dumps(evidence));self.assertFalse(self.j()['approval_current'])
        self.assertFalse(self.j()['can_approve'])
    def test_short_duration_boundaries(self):
        for duration,expected in [(3.99,False),(4,True),(6.8,True),(8,True),(8.01,False)]:
            self.assertEqual(Store.valid_format('video',{'width':90,'height':160,'duration':duration},'short'),expected)

    def test_feature_duration_boundaries_and_ratio(self):
        for duration,expected in [(9.99,False),(10,True),(30,True),(30.01,False)]:
            with self.subTest(duration=duration):
                self.assertEqual(Store.valid_format('video',{'width':90,'height':160,'duration':duration},'feature'),expected)
        self.assertFalse(Store.valid_format('video',{'width':160,'height':90,'duration':12},'feature'))
        self.assertFalse(Store.valid_format('video',{'width':90,'height':160,'duration':12},'unknown'))
    def test_missing_story_and_wrong_ratio_block_delivery(self):
        self.finals();(self.root/'outputs/story.mp4').unlink();self.assertFalse(self.j()['can_approve'])
        self.assertFalse(Store.valid_format('hero',{'width':40,'height':40}))
    def test_traversal_and_source_data_not_served(self):
        self.assertIsNone(self.store.asset('../outside.jpg'))
        self.assertIsNone(self.store.asset('data/queue.json'))
    def test_old_controls_are_rejected(self):
        for action in ['save_brief','feedback','answer','reference','request_work']:
            with self.subTest(action=action),self.assertRaises(ValueError):self.act(action)
    def test_changed_schedule_blocks_stale_action_and_pick(self):
        self.drafts();self.act('review_draft',{'asset_id':'0','choice':'pick'});j=self.j()
        self.job['brief_revision']='two';(self.root/'data/queue.json').write_text(json.dumps({'jobs':[self.job]}))
        with self.assertRaises(Conflict):self.store.act(self.job['id'],'review_draft',{'asset_id':'0','choice':'reject'},j['decision']['version'],j['review_signature'])
        self.assertIsNone(self.j()['assets'][0]['review'])
    def recommendations(self):
        refs=[{'id':m,'medium':m,'title':m,'source_url':'https://example.com/source',
               'media_url':'https://example.com/'+m,'revision':1} for m in ['images','videos']]
        (self.root/'data/state/recommendations.json').write_text(json.dumps(refs))
    def refact(self,action,ident,**data):
        r=next(r for r in self.store.state()['recommendations'] if r['id']==ident)
        return self.act(action,{'reference_id':ident,'reference_version':r['version'],'fingerprint':r['fingerprint'],**data})
    def test_temporal_analysis_preserves_votes_and_ignores_stale_evidence(self):
        self.recommendations()
        self.refact('review_reference','videos',choice='like')
        before=next(r for r in self.store.state()['recommendations'] if r['id']=='videos')
        path=self.root/'data/state/reference-analyses.json'
        path.write_text(json.dumps({'videos':{'reference_fingerprint':before['fingerprint'],
                                             'status':'segment_assessed','label':'Ending assessed'}}))
        after=next(r for r in self.store.state()['recommendations'] if r['id']=='videos')
        self.assertEqual(after['choice'],'like')
        self.assertEqual(after['fingerprint'],before['fingerprint'])
        self.assertEqual(after['version'],before['version'])
        self.assertEqual(after['temporal_assessment']['status'],'segment_assessed')
        path.write_text(json.dumps({'videos':{'reference_fingerprint':'stale','status':'full_temporal_assessment'}}))
        after=next(r for r in self.store.state()['recommendations'] if r['id']=='videos')
        self.assertEqual(after['temporal_assessment'],{})
        self.assertEqual(after['choice'],'like')

    def test_reference_feedback_persists_separately_and_can_undo(self):
        self.recommendations()
        self.refact('review_reference','images',choice='like')
        self.refact('review_reference','videos',choice='dislike')
        self.refact('comment_reference','images',text='Keep the soft light')
        refs=Store(self.root).state()['recommendations']
        self.assertEqual([r['choice'] for r in refs],['like','dislike'])
        self.assertEqual(refs[0]['comments'][0]['medium'],'images')
        self.assertEqual(refs[1]['comments'],[])
        self.refact('review_reference','images',choice='clear')
        self.assertEqual(self.store.state()['recommendations'][0]['choice'],'clear')
        self.assertEqual(len(self.store.events(True)),4)
    def test_reference_changes_and_cross_job_stale_feedback_are_rejected(self):
        self.recommendations();r=self.store.state()['recommendations'][0]
        self.refact('review_reference','images',choice='like')
        with self.assertRaises(Conflict):
            self.act('review_reference',{'reference_id':r['id'],'reference_version':r['version'],'fingerprint':r['fingerprint'],'choice':'dislike'})
        p=self.root/'data/state/recommendations.json';refs=json.loads(p.read_text());refs[0]['revision']=2;p.write_text(json.dumps(refs))
        self.assertIsNone(self.store.state()['recommendations'][0]['choice'])
        self.assertEqual(self.store.events()[0]['payload']['choice'],'like')
    def test_taste_feedback_does_not_approve_or_revoke_finished_delivery(self):
        self.recommendations();self.refact('review_reference','images',choice='like')
        self.assertFalse(self.j()['approval_current'])
        self.finals();self.act('approve_delivery')
        self.refact('review_reference','videos',choice='like')
        self.assertTrue(self.j()['approval_current'])
    def test_assessment_is_pending_or_bound_to_exact_variant(self):
        self.assertEqual(self.j()['assessment']['status'],'pending')
        p=self.root/'data/state/reviews/2026-09-28-morning.json'
        product={'product_name':'Perfume','concentration':'EDP','size':'100 ml','official_url':'https://example.com/edp'}
        ev={**product,'scent_assessment':{'product':product.copy(),'revision':'1','notes':[{'name':'Iris'}]}}
        p.write_text(json.dumps(ev));self.assertEqual(self.j()['assessment']['status'],'available')
        ev['concentration']='Extrait';p.write_text(json.dumps(ev))
        self.assertEqual(self.j()['assessment']['status'],'stale')
        self.assertNotIn('notes',self.j()['assessment'])
    def test_assessment_revision_invalidates_draft_pick_and_stale_review(self):
        self.drafts();self.act('review_draft',{'asset_id':'0','choice':'pick'});j=self.j()
        p=self.root/'data/state/reviews/2026-09-28-morning.json';ev=json.loads(p.read_text())
        ev['scent_assessment']={'revision':'2','notes':[{'name':'Corrected note'}]};p.write_text(json.dumps(ev))
        self.assertIsNone(self.j()['assets'][0]['review'])
        with self.assertRaises(Conflict):self.store.act(self.job['id'],'review_draft',{'asset_id':'0','choice':'pick'},j['decision']['version'],j['review_signature'])

    def test_still_story_can_complete_without_video_but_wrong_ratio_blocks(self):
        self.finals()
        p=self.root/'data/state/reviews/2026-09-28-morning.json';e=json.loads(p.read_text())
        Image.new('RGB',(90,160)).save(self.root/'outputs/still.png')
        e['assets'][-1]={'role':'story','path':'outputs/still.png','stage':'final','reuse_cleared':True}
        e['story_plan']={'format':'still'};p.write_text(json.dumps(e))
        self.assertTrue(self.j()['can_approve']);self.assertIn('story',self.j()['required_roles'])
        self.act('approve_delivery')
        Image.new('RGB',(100,100)).save(self.root/'outputs/still.png')
        self.assertFalse(self.j()['can_approve']);self.assertFalse(self.j()['approval_current'])

    def test_daily_cap_blocks_two_perfumes_and_feature_does_not_escape(self):
        self.finals();p=self.root/'data/state/reviews/2026-09-28-morning.json'
        e=json.loads(p.read_text());e['story_plan']={'format':'short'};p.write_text(json.dumps(e))
        (self.root/'config/workflow.json').write_text(json.dumps({'video_format_policy':{'max_video_perfumes_per_posting_day':1}}))
        self.assertTrue(self.j()['can_approve']);self.act('approve_delivery')
        other={**self.job,'id':'2026-09-28-evening'}
        (self.root/'data/queue.json').write_text(json.dumps({'jobs':[self.job,other]}))
        (self.root/'data/state/reviews/2026-09-28-evening.json').write_text(json.dumps({'story_plan':{'format':'feature'}}))
        self.assertFalse(self.j()['can_approve']);self.assertFalse(self.j()['approval_current'])
        self.assertTrue(self.j()['daily_video_conflict'])

    def test_celebrity_is_additional_and_requires_current_evidence_and_rights(self):
        self.finals()
        p=self.root/'data/state/reviews/2026-09-28-morning.json';e=json.loads(p.read_text())
        Image.new('RGB',(90,120)).save(self.root/'outputs/celebrity.png')
        e['assets'].append({'role':'celebrity','path':'outputs/celebrity.png','stage':'final','reuse_cleared':True,'celebrity_revision':'c1'})
        p.write_text(json.dumps(e));self.assertFalse(self.j()['can_approve'])
        e['celebrity_assessment']={'revision':'c1','source_revision':'one','status':'verified','person':'Test person','exact_product':'Perfume','sources':[{'kind':'first_person_use','inspected':True,'exact_product_match':True,'evidence_excerpt':'I wear this perfume.','published_on':'2025-01-01','url':'https://example.com/interview'}],'portrait_rights':{'commercial_use_cleared':True,'evidence_url':'https://example.com/permission'}}
        p.write_text(json.dumps(e));self.assertTrue(self.j()['can_approve'])
        self.assertEqual(len(self.j()['required_roles']),5)
        self.act('approve_delivery')
        e['celebrity_assessment']['revision']='c2';p.write_text(json.dumps(e))
        self.assertFalse(self.j()['can_approve']);self.assertFalse(self.j()['approval_current'])

    def test_every_eligible_perfume_requires_card_without_weekly_cap(self):
        self.finals()
        p=self.root/'data/state/reviews/2026-09-28-morning.json';e=json.loads(p.read_text())
        e['celebrity_assessment']={'revision':'c1','source_revision':'one','status':'verified','person':'Test person','exact_product':'Perfume','sources':[{'kind':'first_person_use','inspected':True,'exact_product_match':True,'evidence_excerpt':'I wear this perfume.','published_on':'2025-01-01','url':'https://example.com/interview'}],'portrait_rights':{'commercial_use_cleared':True,'evidence_url':'https://example.com/permission'}}
        p.write_text(json.dumps(e))
        self.assertIn('celebrity',self.j()['required_roles'])
        self.assertFalse(self.j()['can_approve'])
        Image.new('RGB',(90,120)).save(self.root/'outputs/celebrity.png')
        e['assets'].append({'role':'celebrity','path':'outputs/celebrity.png','stage':'final','reuse_cleared':True,'celebrity_revision':'c1'})
        p.write_text(json.dumps(e));self.act('approve_delivery')
        signature=self.j()['review_signature']
        jobs=[self.job]
        for day in ['29','30']:
            other={**self.job,'id':f'2026-09-{day}-morning','date':f'2026-09-{day}'};jobs.append(other)
            (self.root/f"data/state/reviews/{other['id']}.json").write_text(json.dumps(e))
        (self.root/'data/queue.json').write_text(json.dumps({'jobs':jobs}))
        (self.root/'data/state/folder-routes.json').write_text(json.dumps({'routes':{j['date']:{'id':'folder','name':'Day'} for j in jobs}}))
        # Preserve this set's already reviewed destination.
        routes=json.loads((self.root/'data/state/folder-routes.json').read_text())
        routes['routes'][self.job['date']]={'id':'folder','name':'Monday'}
        (self.root/'data/state/folder-routes.json').write_text(json.dumps(routes))
        self.assertEqual(self.j()['review_signature'],signature)
        self.assertTrue(self.j()['approval_current'])
        self.assertTrue(all(j['can_approve'] for j in self.store.state()['jobs']))

    def test_celebrity_draft_claim_change_invalidates_only_its_binding(self):
        self.drafts()
        p=self.root/'data/state/reviews/2026-09-28-morning.json';e=json.loads(p.read_text())
        e['assets'][1].update(role='celebrity',celebrity_revision='c1')
        e['celebrity_assessment']={'revision':'c1'};p.write_text(json.dumps(e))
        self.act('review_draft',{'asset_id':'0','choice':'pick'})
        self.act('review_draft',{'asset_id':'1','choice':'pick'})
        e['celebrity_assessment']['revision']='c2';p.write_text(json.dumps(e))
        self.assertEqual(self.j()['assets'][0]['review']['choice'],'pick')
        self.assertIsNone(self.j()['assets'][1]['review'])

    def picked_set(self):
        self.finals()
        p=self.root/'data/state/reviews/2026-09-28-morning.json';e=json.loads(p.read_text())
        for a in e['assets']:a.update(id=a['role'],stage='draft')
        p.write_text(json.dumps(e))
        for role in ['hero','detail','notes','video']:self.act('review_draft',{'asset_id':role,'choice':'pick'})
        return p,e

    def test_picked_files_appear_and_approve_without_stage_promotion(self):
        self.picked_set();j=self.j()
        self.assertTrue(j['can_approve']);self.assertTrue(j['delivery_ready'])
        self.assertEqual([a['role'] for a in j['delivery_assets']],['hero','detail','notes','video'])
        self.assertTrue(all(a['stage']=='draft' for a in j['delivery_assets']))
        self.assertNotIn('extra',j['required_roles']);self.assertFalse(j['approval_current'])
        self.act('approve_delivery');event=self.store.events()[-1]
        self.assertEqual({f['asset_id'] for f in event['payload']['files']},{'hero','detail','notes','video'})
        self.assertTrue(self.j()['approval_current'])

    def test_changed_pick_or_file_invalidates_delivery_selection(self):
        self.picked_set();self.act('approve_delivery')
        self.act('review_draft',{'asset_id':'hero','choice':'clear'})
        self.assertFalse(self.j()['approval_current']);self.assertFalse(self.j()['can_approve'])
        self.assertNotIn('hero',[a['role'] for a in self.j()['delivery_assets']])
        self.act('review_draft',{'asset_id':'hero','choice':'pick'});self.act('approve_delivery')
        Image.new('RGB',(30,40),'green').save(self.root/'outputs/hero.png')
        self.assertFalse(self.j()['can_approve']);self.assertFalse(self.j()['approval_current'])

    def test_source_hold_does_not_force_another_creative_review(self):
        p,e=self.picked_set();e['assets'][-1]['reuse_cleared']=False;p.write_text(json.dumps(e))
        self.assertTrue(self.j()['can_approve']);self.assertFalse(self.j()['delivery_ready'])
        self.assertTrue(self.j()['delivery_holds'])
        self.act('approve_delivery');self.assertTrue(self.j()['approval_current'])
        self.assertFalse(self.j()['delivery_ready'])
        self.assertFalse(json.loads(p.read_text())['assets'][-1]['reuse_cleared'])

    def test_optional_fourth_only_enters_set_when_selected(self):
        p,e=self.picked_set();Image.new('RGB',(40,40)).save(self.root/'outputs/extra.png')
        e['assets'].append({'id':'extra','role':'extra','path':'outputs/extra.png','stage':'draft','reuse_cleared':True});p.write_text(json.dumps(e))
        self.assertNotIn('extra',self.j()['required_roles'])
        self.act('review_draft',{'asset_id':'extra','choice':'pick'})
        self.assertIn('extra',self.j()['required_roles']);self.assertEqual(len(self.j()['delivery_assets']),5)
        self.act('review_draft',{'asset_id':'extra','choice':'clear'})
        self.assertNotIn('extra',self.j()['required_roles'])

    def test_verified_match_counts_before_portrait_clearance_and_generation(self):
        p,e=self.picked_set();self.act('approve_delivery')
        e['celebrity_assessment']={'revision':'c1','source_revision':'one','status':'verified','person':'Test person','exact_product':'Perfume','sources':[{'kind':'first_person_use','inspected':True,'exact_product_match':True,'evidence_excerpt':'I wear this perfume.','published_on':'2025-01-01','url':'https://example.com/interview'}],'portrait_rights':{'commercial_use_cleared':False}}
        p.write_text(json.dumps(e));j=self.j()
        self.assertEqual(j['selection_progress'],{'selected':4,'total':5,'percent':80})
        self.assertIn('celebrity',j['required_roles']);self.assertNotIn('extra',j['required_roles'])
        self.assertFalse(j['can_approve']);self.assertFalse(j['approval_current']);self.assertFalse(j['delivery_ready'])
        self.assertTrue(any('portrait cleared' in x for x in j['delivery_blockers']))
        with self.assertRaises(ValueError):self.act('approve_delivery')
        e['celebrity_assessment']['portrait_rights']={'commercial_use_cleared':True,'evidence_url':'https://example.com/permission'}
        p.write_text(json.dumps(e));self.assertEqual(self.j()['selection_progress']['percent'],80)
        self.assertIn('Create and pick',self.j()['celebrity_pending'])
        Image.new('RGB',(90,120)).save(self.root/'outputs/celebrity.png')
        e['assets'].append({'id':'celebrity','role':'celebrity','path':'outputs/celebrity.png','stage':'draft','reuse_cleared':True,'celebrity_revision':'c1'});p.write_text(json.dumps(e))
        self.assertFalse(self.j()['can_approve']);self.assertEqual(self.j()['selection_progress']['percent'],80)
        self.act('review_draft',{'asset_id':'celebrity','choice':'pick'})
        self.assertEqual(self.j()['selection_progress'],{'selected':5,'total':5,'percent':100})
        self.assertTrue(self.j()['can_approve']);self.assertEqual(len(self.j()['delivery_assets']),5)
        self.act('review_draft',{'asset_id':'celebrity','choice':'clear'})
        self.assertEqual(self.j()['selection_progress']['percent'],80)

    def test_unverified_lead_or_negative_research_does_not_invent_required_match(self):
        p,e=self.picked_set()
        for status in ['not_researched','lead','no_verified_match','verified']:
            e['celebrity_assessment']={'status':status,'person':'Possible person','source_revision':'one'}
            p.write_text(json.dumps(e));j=self.j()
            self.assertNotIn('celebrity',j['required_roles'])
            self.assertEqual(j['selection_progress'],{'selected':4,'total':4,'percent':100})


    def test_celebrity_advisory_allows_manual_pick_and_approval_without_faking_evidence(self):
        (self.root/'config/workflow.json').write_text(json.dumps({'celebrity_policy':{'usage_evidence_gate':'advisory'}}))
        p,e=self.picked_set()
        e['celebrity_assessment']={'revision':'c1','source_revision':'one','status':'lead','portrait_rights':{'commercial_use_cleared':False}}
        Image.new('RGB',(90,120)).save(self.root/'outputs/celebrity.png')
        e['assets'].append({'id':'celebrity','role':'celebrity','path':'outputs/celebrity.png','stage':'draft','reuse_cleared':False,'celebrity_revision':'c1'})
        p.write_text(json.dumps(e))
        self.assertFalse(self.j()['can_approve'])
        self.act('review_draft',{'asset_id':'celebrity','choice':'pick'})
        j=self.j()
        self.assertEqual(j['selection_progress']['percent'],100)
        self.assertTrue(j['can_approve']);self.assertTrue(j['delivery_ready'])
        self.assertFalse(j['celebrity']['claim_verified']);self.assertFalse(j['celebrity']['production_eligible'])
        self.assertFalse(j['delivery_assets'][-1]['reuse_cleared'])
        self.act('approve_delivery');self.assertTrue(self.j()['approval_current'])
        Image.new('RGB',(90,120),'red').save(self.root/'outputs/celebrity.png')
        self.assertFalse(self.j()['approval_current']);self.assertFalse(self.j()['can_approve'])

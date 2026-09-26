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
    def test_five_seconds_is_rejected(self):
        self.finals(5);self.assertFalse(self.j()['can_approve'])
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

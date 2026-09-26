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
    def test_saves_answers_durably_and_queues_event(self):
        (self.root/'data/state/reviews/2026-09-28-morning.json').write_text(json.dumps({'questions':[{'id':'q','title':'Which plan?'}]}))
        self.act('answer',{'question_id':'q','text':'Plan A'})
        self.assertEqual(Store(self.root).state()['jobs'][0]['decision']['answers']['q'],'Plan A')
        self.assertEqual(self.store.events(True)[0]['action'],'answer')
    def test_stale_tabs_cannot_overwrite_answers(self):
        j=self.j();self.act('request_work')
        with self.assertRaises(Conflict):self.store.act(self.job['id'],'request_work',{},0,j['review_signature'])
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
    def test_brief_save_keeps_story_required(self):
        self.act('save_brief',{'product':'Dior','direction':'quiet_morning','notes':'Soft light','extra':False})
        self.assertTrue(self.j()['decision']['video'])
    def test_changed_schedule_blocks_stale_action(self):
        j=self.j();self.job['brief_revision']='two';(self.root/'data/queue.json').write_text(json.dumps({'jobs':[self.job]}))
        with self.assertRaises(Conflict):self.store.act(self.job['id'],'request_work',{},0,j['review_signature'])

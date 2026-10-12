"""Whole executed video text stays concise without changing unmarked requests."""
import copy
import hashlib
import json
import sys
import unittest
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
import seedance
import video_checklist
from video_request_contract import compile_contract
from tests import test_seedance_direct_creative as direct_fixtures
from tests import test_seedance as legacy_fixtures


class ChecklistCompiler(unittest.TestCase):
    def setUp(self):
        self.plan={'product_type':'perfume','video_prompt_revision':video_checklist.REVISION,
            'inspiration_input_revision':seedance.DIRECT_CREATIVE_REVISION,'parameters':{'duration':4},
            'references':[{}],'checklist_audio':'Quiet room tone','shot_contract':{'revision':'video-shot-contract-r3',
            'shots':[{'start':0,'end':4,'product_presence':'visible','label_facing_camera':True,'action':'Hold supported bottle'}]}}
        self.config={'video_format_policy':{'ending':{'extension_seconds':.8,'short_hold_seconds':2.4,'feature_hold_seconds':3.3}}}
        self.guide={'revision':'video-four-formats-r5-primary','protected_region_normalized':[.2,.3,.8,.7],
                    'maximum_union_fraction':[.6000000000000001,.39999999999999997]}
        self.review={'product_name':'Verified Perfume'};self.contract={'palette':['charcoal','amber']}

    def compile(self):
        compile_contract(self.plan,self.config)
        return video_checklist.compile_checklist(self.plan,self.config,self.guide,self.review,self.contract)

    def test_authoritative_geometry_payoff_and_roles(self):
        text=self.compile()
        self.assertLessEqual(len(text.split()),150)
        for clause in ['x20–80%, y30–70%','60% width and 40% height','1.4–2.4s','editor dissolve 2.4s',
                       'Images 1: exact Verified Perfume','Image 2 primary studio','image 3 secondary compatible',
                       'image 4 guide only','cap, bottle, base and contact','every visible frame','no forward dolly or zoom-in']:
            self.assertIn(clause,text)
        self.assertNotIn('60.000000',text)

    def test_malformed_actual_guide_geometry_rejected(self):
        mutations=[('protected_region_normalized',None),('protected_region_normalized',[.2,.3,.8]),
            ('protected_region_normalized',[True,.3,.8,.7]),('protected_region_normalized',[.2,.3,float('nan'),.7]),
            ('protected_region_normalized',[.1,.3,.8,.7]),('maximum_union_fraction',[.5,.4]),
            ('maximum_union_fraction',[float('inf'),.4]),('revision','video-four-formats-r4-margin')]
        original=copy.deepcopy(self.guide)
        for key,value in mutations:
            with self.subTest(key=key,value=value):
                self.guide=copy.deepcopy(original);self.guide[key]=value
                with self.assertRaisesRegex(ValueError,'actual current guide geometry'):self.compile()

    def test_strict_150_and_151_words_without_truncation(self):
        self.review['product_name']=' '.join(['Name']*25)
        self.contract['palette']=['amber','charcoal','olive','silver','copper','ivory','moss','gold']
        self.plan['shot_contract']['shots'][0]['action']=' '.join(['Hold']*12)
        self.plan['shot_contract']['shots'][0]['end']=1.4
        self.plan['shot_contract']['shots'].append({'start':1.4,'end':4,'product_presence':'visible',
            'label_facing_camera':True,'action':' '.join(['Hold']*12)})
        self.plan['checklist_audio']='Tone'
        text=self.compile();extra=150-len(text.split())
        self.assertGreaterEqual(extra,0);self.assertLess(extra,14)
        self.plan['checklist_audio']=' '.join(['Tone']*(extra+1))
        self.assertEqual(len(self.compile().split()),150)
        self.plan['checklist_audio']+=' Tone'
        with self.assertRaisesRegex(ValueError,'exceeds 150 words'):self.compile()

    def test_short_fields_and_authoritative_palette(self):
        for key,value in [('checklist_audio',''),('checklist_audio','none'),('checklist_audio',' '.join(['Tone']*16))]:
            self.plan[key]=value
            with self.assertRaises(ValueError):self.compile()
        self.plan['checklist_audio']='Quiet room tone'
        for palette in (None,[],['amber',''],['amber',3]):
            self.contract['palette']=palette
            with self.assertRaises(ValueError):self.compile()
        self.contract['palette']=['amber']
        self.plan['shot_contract']['shots'][0]['action']=' '.join(['Hold']*13)
        with self.assertRaisesRegex(ValueError,'12 words'):self.compile()

    def test_structured_timing_and_payoff_gates_remain(self):
        self.plan['shot_contract']['shots']=[{'start':0,'end':1.41,'product_presence':'visible',
             'label_facing_camera':True,'action':'Lateral drift'}, {'start':1.41,'end':4,'product_presence':'visible',
             'label_facing_camera':True,'action':'Hold front label'}]
        with self.assertRaisesRegex(ValueError,'1s'):self.compile()
        self.plan['shot_contract']['shots'][0]['end']=1.4
        self.plan['shot_contract']['shots'][1]['start']=1.4
        self.assertIn('1.4–2.4s',self.compile())
        self.plan['shot_contract']['shots'][0]['start']=.1
        with self.assertRaisesRegex(ValueError,'contiguous'):self.compile()


class ChecklistPayload(unittest.TestCase):
    sync=direct_fixtures.DirectCreativeTests.sync

    def setUp(self):
        direct_fixtures.DirectCreativeTests.setUp(self)
        self.plan['video_prompt_revision']=video_checklist.REVISION
        self.plan['checklist_audio']='Quiet room tone; no speech or music'
        self.plan['shot_contract']['shots'][0]['action']='Hold complete supported bottle; light glides'
        p=self.root/'data/state/reviews'/f"{self.plan['job_id']}.json"
        d=json.loads(p.read_text());d['product_name']='Verified Perfume';p.write_text(json.dumps(d))
        mock=patch('video_studio_selection.validate',return_value=({},self.root/'studio.jpg',{'palette':['charcoal','amber']}))
        mock.start();self.addCleanup(mock.stop)
        direct_fixtures.DirectCreativeTests.sync(self)

    def test_final_payload_and_composition_are_complete_checklist(self):
        payload=seedance.prepare_payload(self.plan,self.root)
        text=payload['content'][0]['text']
        self.assertLessEqual(len(text.split()),150)
        self.assertNotIn('AUTHORITATIVE SHOT AND FRAMING CONTRACT',text)
        self.assertNotIn('SCENE, MATERIALS AND AUDIO',text)
        self.assertEqual(len(payload['content']),5)
        with patch('seedance.api',return_value={'id':'offline-checklist'}) as api:
            seedance.submit(self.path,'one',self.root,self.db);api.assert_called_once()
        composition=json.loads((self.path.parent/'submitted-composition.json').read_text())
        self.assertEqual(composition['prompt'],text)
        self.assertEqual(composition['video_prompt_revision'],video_checklist.REVISION)

    def test_two_original_indices_and_live_review_identity(self):
        self.plan['references'].append(dict(self.plan['references'][0]))
        self.plan['product_name']='Untrusted plan identity'
        text=seedance.prepare_payload(self.plan,self.root)['content'][0]['text']
        self.assertIn('Images 1,2: exact Verified Perfume',text)
        for clause in ('Image 3 primary studio','image 4 secondary compatible','image 5 guide only'):self.assertIn(clause,text)
        self.assertNotIn('Untrusted',text)

    def test_bad_marker_or_input_dependency_never_spends(self):
        for value in (None,'',True,1,'framing-direct-video-checklist-r2'):
            with self.subTest(value=value):
                self.plan['video_prompt_revision']=value
                self.sync()
                with patch('seedance.reserve') as reserve,patch('seedance.api') as api:
                    with self.assertRaisesRegex(ValueError,'Unsupported'):seedance.submit(self.path,'one',self.root,self.db)
                    reserve.assert_not_called();api.assert_not_called()
        self.plan['video_prompt_revision']=video_checklist.REVISION;self.plan.pop('inspiration_input_revision')
        with self.assertRaisesRegex(ValueError,'direct original creative'):seedance.prepare_payload(self.plan,self.root)

    def test_non_perfume_profile_never_silently_falls_back(self):
        self.plan['product_type']='handbag'
        with self.assertRaisesRegex(ValueError,'perfume plans only'):seedance.prepare_payload(self.plan,self.root)

    def test_full_151_word_payload_rejects_before_reservation(self):
        p=self.root/'data/state/reviews'/f"{self.plan['job_id']}.json"
        d=json.loads(p.read_text());d['product_name']=' '.join(['Name']*25);p.write_text(json.dumps(d))
        self.plan['shot_contract']['shots']=[{'start':0,'end':1.4,'product_presence':'visible',
            'label_facing_camera':True,'action':' '.join(['Hold']*12)},
            {'start':1.4,'end':4,'product_presence':'visible','label_facing_camera':True,'action':' '.join(['Hold']*12)}]
        self.plan['checklist_audio']='Tone'
        palette=['amber','charcoal','olive','silver','copper','ivory','moss','gold']
        with patch('video_studio_selection.validate',return_value=({},self.root/'studio.jpg',{'palette':palette})):
            text=seedance.prepare_payload(self.plan,self.root)['content'][0]['text']
            extra=151-len(text.split());self.assertLess(extra,15)
            self.plan['checklist_audio']=' '.join(['Tone']*(extra+1));self.sync()
            with patch('seedance.reserve') as reserve,patch('seedance.api') as api:
                with self.assertRaisesRegex(ValueError,'exceeds 150 words'):seedance.submit(self.path,'one',self.root,self.db)
                reserve.assert_not_called();api.assert_not_called()
        self.assertFalse((self.root/'data/state/reference-usage').exists())


class LegacyPayloadGoldens(unittest.TestCase):
    def test_unmarked_payloads_match_prechange_goldens(self):
        goldens=json.loads((Path(__file__).parent/'fixtures/video-checklist-legacy-goldens.json').read_text())
        for name,cls in [('plain',legacy_fixtures.HDSubmission),('direct_without_checklist',direct_fixtures.DirectCreativeTests)]:
            with self.subTest(name=name):
                fixture=cls('runTest');fixture.setUp()
                try:
                    payload=seedance.prepare_payload(fixture.plan,fixture.root)
                    self.assertEqual(hashlib.sha256(payload['content'][0]['text'].encode()).hexdigest(),goldens[name]['text_sha256'])
                    self.assertEqual(hashlib.sha256(json.dumps(payload,sort_keys=True).encode()).hexdigest(),goldens[name]['payload_sha256'])
                finally:fixture.doCleanups();fixture.tmp.cleanup()

import copy
import hashlib
import json
import subprocess
from unittest.mock import patch
import sys
import unittest
from pathlib import Path

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
sys.path.insert(0,str(Path(__file__).resolve().parent))
import test_seedance as fixtures
from product_types import IDENTITY_FIELDS
from seedance import prepare_payload, sha
from video_request_contract import compile_contract
from media_qa import release_ready
from handbag_video import gate, measured_framing_passes

class HandbagVideo(unittest.TestCase):
    setUp=fixtures.HDSubmission.setUp
    tearDown=fixtures.HDSubmission.tearDown

    def bag(self):
        p=copy.deepcopy(self.plan);p['product_type']='handbag';p['handbag_views']=['front']
        p['handbag_identity']={'product_type':'handbag','identity':{key:{'value':'Verified '+key,'reference_ids':['front']} for key in IDENTITY_FIELDS},'references':[{'id':'front','url':'https://example.com/original','creator':'Brand','permitted_use':'reference_only','path':'source.jpg','sha256':sha(self.root/'source.jpg'),'views':['front']}]}
        p['shot_contract']['shots']=[{'start':0,'end':4,'product_presence':'visible','action':'Camera tracks the supported handbag while its attached strap sways gently.','product_views':['front'],'branding_facing_camera':True,'product_box':[.25,.32,.75,.68],'body_box':[.28,.44,.72,.66]}]
        p['shot_contract']['shots'][0]['components']=self.components()
        (self.root/'prompt.txt').write_text('Warm studio setting, truthful leather grain and quiet fabric sound.')
        p['prompt_sha256']=sha(self.root/'prompt.txt');return p

    def test_bound_bag_payload_and_guide(self):
        p=self.bag();payload=prepare_payload(p,self.root);text=payload['content'][0]['text']
        self.assertIn('Verified hardware',text);self.assertIn('handles and every visible strap',text)
        self.assertIn('2.4s',text);self.assertNotIn('bottle',text.lower());self.assertNotIn('front label',text.lower())
        self.assertEqual(payload['duration'],4);self.assertEqual(payload['ratio'],'9:16');self.assertTrue(payload['generate_audio'])
        self.assertFalse(self.db.exists())

    def test_missing_view_and_unverified_fact_block(self):
        for change in ('view','fact','input','payoff','crop','body'):
            p=self.bag();shot=p['shot_contract']['shots'][0]
            if change=='view':p['handbag_views']=['back']
            if change=='fact':p['handbag_identity']['identity']['material']['reference_ids']=[]
            if change=='input':p['references']=[]
            if change=='payoff':shot['branding_facing_camera']=False
            if change=='crop':shot['product_box']=[.1,.32,.75,.68]
            if change=='body':shot['body_box']=[.4,.5,.6,.6]
            with self.subTest(change=change),self.assertRaises(ValueError):prepare_payload(p,self.root)
        self.assertFalse(self.db.exists())

    def components(self):
        return {'body':{'boxes':[[.28,.44,.72,.66]]},'handles':{'boxes':[[.32,.32,.68,.45]]},'straps':{'boxes':[[.25,.4,.75,.68]]}}

    def qa_asset(self):
        binding={'ok':True,'product_type':'handbag','sha256':'bytes','context':'context','shot_contract_revision':'video-shot-contract-r3','binding':{'export_sha256':'bytes','actual_duration':4.8,'profile':'story','crop_geometry_sha256':'crop','frame_count':115,'fps':24,'outro_start':2.4,'handbag_views':['front'],'identity_reference_ids':{'handles':['front'],'straps':['front']}}}
        samples=[{'time_seconds':i/24,'product_box':[.25,.32,.75,.68],'body_box':[.28,.44,.72,.66],'components':self.components(),'product_views':['front']} for i in range(58)]
        observed={'independent_review':True,'reviewer':'fresh-reviewer','evidence':'Exact exported video measured in all product-visible frames','temporal_coverage':{'method':'full_native_frame_review','reviewed_intervals':[[0,4.8]],'reviewed_frame_ranges':[[0,114]]},'product_presence_timeline':[{'start':0,'end':2.4,'presence':'visible'},{'start':2.4,'end':4.8,'presence':'ending'}],'whole_product_contained':True,'body_prominent':True,'measured_samples':samples,**{k:binding['binding'][k] for k in ['export_sha256','actual_duration','profile','crop_geometry_sha256']}}
        q={'status':'passed','sha256':'bytes','context':'context','checks':{'branding_payoff_visual':True,'whole_handbag_crop_visual':True,'body_prominence_visual':True},'product_payoff':{'branding_facing_camera':True,'continuous_seconds':1,'interval':[1.4,2.4],'ends_before_outro':True,'evidence':'Reviewed continuous last live-action second'},'handbag_framing':observed}
        return {'role':'video','handbag_video_required':True,'handbag_video_gate':binding,'file':{'sha256':'bytes'},'qa':q}

    def test_exact_temporal_framing_and_omission_bypasses(self):
        a=self.qa_asset();self.assertTrue(release_ready(a,'context'))
        for change in ('coverage','one_sample','negative_time','past_end','hash','crop','component','union','gap','outro','early_payoff','fake_absence_ref','unseen_view'):
            candidate=copy.deepcopy(a);o=candidate['qa']['handbag_framing']
            if change=='coverage':o['temporal_coverage']='I reviewed it'
            if change=='one_sample':o['measured_samples']=o['measured_samples'][:1]
            if change=='negative_time':o['measured_samples'][0]['time_seconds']=-1
            if change=='past_end':o['measured_samples'][-1]['time_seconds']=99
            if change=='hash':o['export_sha256']='other'
            if change=='crop':o['crop_geometry_sha256']='other'
            if change=='component':del o['measured_samples'][0]['components']['straps']
            if change=='union':o['measured_samples'][0]['components']['straps']['boxes']=[[.1,.1,.9,.9]]
            if change=='gap':o['product_presence_timeline'][0]['start']=.1
            if change=='early_payoff':candidate['qa']['product_payoff']['interval']=[0,1]
            if change=='unseen_view':o['measured_samples'][0]['product_views']=['back']
            if change=='fake_absence_ref':
                o['measured_samples'][0]['components']['handles']={'not_visible':True,'reason':'Behind bag','reference_ids':['fake']}
                o['measured_samples'][0]['components']['straps']['boxes']=[[.25,.32,.75,.68]]
            if change=='outro':candidate['qa']['product_payoff']['interval']=[2,3]
            with self.subTest(change=change):self.assertFalse(release_ready(candidate,'context'))
        self.assertFalse(release_ready({'role':'video','product_type':'handbag','file':{'sha256':'bytes'},'qa':{'status':'passed','sha256':'bytes','context':'context'}},'context'))
        a.pop('handbag_video_gate');self.assertFalse(release_ready(a,'context'))
        self.assertFalse(measured_framing_passes({'measured_samples':[{'time_seconds':1.5,'product_box':[.25,.32,.75,.68],'body_box':[.28,.44,.72,.66]}]}))

    def test_strap_omission_and_larger_strap_union_block_planning(self):
        p=self.bag();del p['shot_contract']['shots'][0]['components']['straps']
        with self.assertRaisesRegex(ValueError,'inventory'):compile_contract(p,self.cfg,self.root)
        p=self.bag();p['shot_contract']['shots'][0]['components']['straps']['boxes']=[[.1,.1,.9,.9]]
        with self.assertRaisesRegex(ValueError,'union'):compile_contract(p,self.cfg,self.root)

    def test_changed_current_identity_blocks_before_spend(self):
        from seedance import submit
        p=self.bag();self.path.write_text(json.dumps(p));self.cfg['pilot_video_authorization']['plan_sha256']=sha(self.path)
        (self.root/'config/workflow.json').write_text(json.dumps(self.cfg))
        identity=copy.deepcopy(p['handbag_identity']);identity['identity']['model']['value']='Other model'
        (self.root/'data/state/reviews/2026-10-07-morning.json').write_text(json.dumps({'product_type':'handbag','handbag_identity':identity,'product_details_assessment':{'revision':'15'},'motion_brief':{'revision':'r6'}}))
        with patch('seedance.reserve') as reserve,patch('seedance.api') as api,self.assertRaisesRegex(ValueError,'identity differs'):
            submit(self.path,'one',self.root,self.db)
        reserve.assert_not_called();api.assert_not_called()

    def test_gate_derives_contract_and_authenticates_current_export(self):
        p=self.bag();self.path.write_text(json.dumps(p));source=self.root/'native.mp4';output=self.root/'story.mp4'
        for target,duration in [(source,4),(output,4.8)]:
            subprocess.run(['ffmpeg','-v','error','-f','lavfi','-i',f'color=c=gray:s=96x128:r=24:d={duration}','-c:v','libx264','-pix_fmt','yuv420p',str(target)],check=True)
        from export_media import probe
        manifest={'exports':[{'profile':'story','filename':'story.mp4','source':str(source),'source_sha256':sha(source),'output_sha256':sha(output),'output_info':probe(output),'geometry':{'fit':'crop','source_box':[0,0,96,128]},'ending':{'fade_start_seconds':2.4}}]}
        mp=self.root/'manifest.json';mp.write_text(json.dumps(manifest));pin={'path':'plan.json','sha256':sha(self.path)}
        j={'id':p['job_id'],'product_type':'handbag','handbag_identity':p['handbag_identity'],'product_details_assessment':{'revision':'15'},'video_generation_plan':pin,'video_source_master':{'path':'native.mp4','sha256':sha(source)}}
        a={'role':'video','path':'story.mp4','file':{'sha256':sha(output)},'video_source_plan':pin,'video_export_manifest':{'path':'manifest.json','sha256':sha(mp)},'export_profile':'story','source_master_sha256':sha(source)}
        result=gate(self.root,j,a,'context');self.assertTrue(result['ok'],result);self.assertEqual(result['shot_contract_revision'],'video-shot-contract-r3')
        a.pop('video_source_plan');self.assertFalse(gate(self.root,j,a,'context')['ok'])

    def test_perfume_compiled_contract_bytes_unchanged(self):
        self.assertEqual(hashlib.sha256(compile_contract(self.plan,self.cfg).encode()).hexdigest(),'e8e5d1e007a021ce41800538b2b278a11dd0a42aacd6dcd024ba5c495d36432e')

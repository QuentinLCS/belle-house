"""Video inspiration is creative-only, immutable and mandatory for new spending."""
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import seedance
REAL_VIDEO_INSPIRATION = seedance.video_inspiration


class VideoInspirationTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(); self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.contract = self.root / 'inspiration.json'
        self.inventory = self.root / 'inventory.json'; self.inventory.write_text('{}')
        self.d = {'job':'job', 'role':'video', 'product_type':'handbag',
                  'inspiration_selection':{'manifest_path':'selection.json'},
                  'drive_reference_review':{'run_id':'run', 'inventory_path':'inventory.json'}}
        self.contract.write_text(json.dumps(self.d))
        self.plan = {'job_id':'job','product_type':'handbag',
                     'inspiration_review_contract':{'path':'inspiration.json','sha256':seedance.sha(self.contract)}}

    def test_historical_payload_binding_absent_has_no_direction(self):
        self.assertIsNone(seedance.video_inspiration({'job_id':'job'}, self.root))
        with self.assertRaisesRegex(ValueError, 'requires inspiration_review_contract'):
            seedance.video_inspiration({'job_id':'job'}, self.root, preparing=True)

    def test_exact_selection_and_replay_forwarded_without_identity_input(self):
        with patch('drive_reference_review.validate') as validate, \
             patch('inspiration_selection.validate_generation_selection', return_value={'file_id':'original'}), \
             patch('inspiration_selection.prompt_section', return_value='Creative adaptation'):
            usage = self.root/'inspiration-usage.json'
            result = seedance.video_inspiration(self.plan,self.root,preparing=True,replay_path=usage)
            self.assertEqual(result['role'],'video')
            self.assertEqual(result['inspiration_selection'],{'file_id':'original'})
            self.assertEqual(result['prompt'],'Creative adaptation')
            self.assertEqual(validate.call_args.kwargs['replay_path'],usage)
            self.assertTrue(validate.call_args.kwargs['preparing'])

    def test_foreign_job_role_category_and_tamper_rejected(self):
        for field,value in (('job','foreign'),('role','hero'),('product_type','perfume')):
            changed={**self.d,field:value};self.contract.write_text(json.dumps(changed))
            self.plan['inspiration_review_contract']['sha256']=seedance.sha(self.contract)
            with self.assertRaisesRegex(ValueError,'exact job'):
                seedance.video_inspiration(self.plan,self.root)
        self.contract.write_text('{}')
        with self.assertRaisesRegex(ValueError,'changed'):
            seedance.video_inspiration(self.plan,self.root)


class SubmissionConsumptionTests(unittest.TestCase):
    def setUp(self):
        from tests.test_seedance import HDSubmission
        HDSubmission.setUp(self); self.addCleanup(self.tmp.cleanup)
        self.plan['studio_selection'] = {}; self.path.write_text(json.dumps(self.plan))
        self.cfg['pilot_video_authorization']['plan_sha256'] = seedance.sha(self.path)
        (self.root/'config/workflow.json').write_text(json.dumps(self.cfg))
        guide = self.root/'assets/planning/video-crop-guide.png'; guide.parent.mkdir(parents=True)
        guide.write_bytes(b'fixture guide')
        guide.with_suffix('.json').write_text(json.dumps({'revision':'fixture','crop_boxes':{},'product_safe_box':[]}))
        self.inspiration = {'job':self.plan['job_id'],'role':'video','inspiration_selection':{'file_id':'one','generation_event_id':'fixture-unique-video-event'},'prompt':'adaptation'}
        self.payload = {'duration':4,'content':[{'type':'text','text':'fixture prompt'}]}

    def prepared(self,plan,root,**kwargs):
        import base64
        from video_crop_guide import REVISION
        guide=kwargs['guide_path'];guide.write_bytes(b'fixture guide')
        guide.with_suffix('.json').write_text(json.dumps({'revision':REVISION,'sha256':seedance.sha(guide),'crop_boxes':{},'product_safe_box':[]}))
        return {'duration':4,'content':[{'type':'text','text':'fixture prompt'},
            {'type':'image_url','image_url':{'url':'data:image/png;base64,'+base64.b64encode(guide.read_bytes()).decode()}}]}

    def test_usage_precedes_reservation_and_uncertain_post_retains_it(self):
        original = seedance.reserve
        def reserve(*args, **kwargs):
            usage=next((self.root/'data/state/reference-usage').rglob('inspiration-usage.json'))
            self.assertEqual(json.loads(usage.read_text())['inspiration_selection'],self.inspiration['inspiration_selection'])
            return original(*args,**kwargs)
        with patch('seedance.prepare_payload',side_effect=self.prepared), \
             patch('seedance.video_inspiration',return_value=self.inspiration), \
             patch('video_studio_selection.validate'), patch('seedance.reserve',side_effect=reserve), \
             patch('seedance.api',side_effect=TimeoutError) as api:
            with self.assertRaisesRegex(ValueError,'uncertain'):
                seedance.submit(self.path,'one',self.root,self.db)
            api.assert_called_once()
            usage=next((self.root/'data/state/reference-usage').rglob('inspiration-usage.json'))
            retained = usage.read_bytes()
            with self.assertRaises(ValueError):
                seedance.submit(self.path,'one',self.root,self.db)
            self.assertEqual(usage.read_bytes(),retained)
            api.assert_called_once()

    def test_missing_new_selection_blocks_budget_and_post(self):
        with patch('seedance.prepare_payload',side_effect=self.prepared), \
             patch('seedance.video_inspiration',side_effect=REAL_VIDEO_INSPIRATION), \
             patch('seedance.reserve') as reserve, patch('seedance.api') as api:
            with self.assertRaisesRegex(ValueError,'requires inspiration_review_contract'):
                seedance.submit(self.path,'one',self.root,self.db)
            reserve.assert_not_called(); api.assert_not_called()

    def test_actual_payload_guide_mismatch_blocks_before_spending(self):
        def mismatched(plan,root,**kwargs):
            payload=self.prepared(plan,root,**kwargs)
            kwargs['guide_path'].write_bytes(b'foreign concurrent guide')
            return payload
        with patch('seedance.prepare_payload',side_effect=mismatched), \
             patch('seedance.reserve') as reserve, patch('seedance.api') as api:
            with self.assertRaisesRegex(ValueError,'differs'):
                seedance.submit(self.path,'one',self.root,self.db)
            reserve.assert_not_called();api.assert_not_called()

    def test_late_guide_mutation_blocks_post_and_keeps_durable_usage(self):
        original=seedance.reserve
        def reserve(*args,**kwargs):
            result=original(*args,**kwargs)
            next(self.root.glob('prepared-guide-*/prepared-guide.png')).write_bytes(b'late mutation')
            return result
        with patch('seedance.prepare_payload',side_effect=self.prepared), \
             patch('seedance.video_inspiration',return_value=self.inspiration), \
             patch('seedance.reserve',side_effect=reserve), patch('seedance.api') as api:
            with self.assertRaisesRegex(ValueError,'nothing was sent'):
                seedance.submit(self.path,'one',self.root,self.db)
            api.assert_not_called()
        self.assertEqual((self.root/'submitted-guide.png').read_bytes(),b'fixture guide')
        import shutil
        for path in self.root.glob('prepared-guide-*'):shutil.rmtree(path)
        self.assertEqual(len(list((self.root/'data/state/reference-usage').rglob('inspiration-usage.json'))),1)

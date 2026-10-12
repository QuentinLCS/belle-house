import json,sys,tempfile,unittest
from pathlib import Path
from unittest.mock import patch
from PIL import Image
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
import scent_card_extension as blur
import scent_card_surround_extension as surround
import image_crop_guide as guide

class CardPreparationTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.root=Path(self.tmp.name)
        self.source=self.root/'source.png';Image.new('RGB',(160,120),(45,67,89)).save(self.source)
        self.spec={'job':'job','variant':'context','source_asset_id':'hero-square','source_role':'hero','source':{'path':str(self.source),'sha256':blur.sha(self.source),'crop':[50,0,160,120],'subject_box':[60,25,95,95],'protected_box':[55,20,99,110]},'output_dir':str(self.root/'request')}
    def tearDown(self):self.tmp.cleanup()
    def spec_path(self,spec):
        p=self.root/'spec.json';p.write_text(json.dumps(spec));return p
    def contract(self):
        p=self.root/'guide.png';guide.render(p)
        inventory=self.root/'inventory.json';inventory.write_text('{}')
        d={'job':'job','role':'card-blur-context','product_type':'perfume','inspiration_selection':{'manifest_path':'selection.json','manifest_sha256':'fixture'},'drive_reference_review':{'inventory_path':'inventory.json','run_id':'fresh'},'framing_guidance':{'revision':guide.required_revision('perfume'),'master_size':[1536,1152],'product_type':'perfume'},'crop_guide':[{'path':'guide.png','sha256':guide.sha(p),'metadata':{'path':'guide.json','sha256':guide.sha(p.with_suffix('.json'))}}]}
        cp=self.root/'review.json';cp.write_text(json.dumps(d));self.spec['inspiration_review_contract']={'path':str(cp),'sha256':blur.sha(cp)}
    def test_missing_review_fails_before_writes(self):
        for module in (blur,surround):
            with patch.object(module,'ROOT',self.root),self.assertRaisesRegex(ValueError,'Evidence path'):
                module.prepare(self.spec_path(self.spec))
        self.assertFalse((self.root/'request').exists())
    def test_future_request_final_guide_and_historical_loader(self):
        self.contract()
        selection={'run_id':'fresh','batch_id':'batch','file_id':'file','original_sha256':'hash','generation_event_id':'card-event-fixture-001'}
        with patch.object(blur,'ROOT',self.root),patch('drive_reference_review.validate',return_value=[]) as drive,patch('inspiration_selection.validate_generation_selection',return_value=selection),patch('inspiration_selection.prompt_section',return_value='Fixture inspiration adaptation.\n'):
            request=blur.prepare(self.spec_path(self.spec));d=json.loads(request.read_text())
            self.assertTrue(drive.call_args.kwargs['preparing'])
            self.assertEqual(drive.call_args.kwargs['run_id'],'fresh')
            self.assertEqual(d['inspiration_selection'],selection)
            self.assertTrue(list((self.root/'data/state/reference-usage').rglob('inspiration-usage.json')))
            self.assertEqual(d['model_inputs'][-1]['use'],'composition_guide_only')
            self.assertFalse(d['model_inputs'][-1]['identity_authority'])
            self.assertEqual(len(d['model_inputs']),2)
            self.assertNotIn('Compose an exact4:3 master',d['prompt'])
            self.assertTrue(d['prompt'].startswith('PRIMARY SQUARE SOURCE-PRESERVATION'))
            self.assertEqual(d['preparation_revision'],blur.PRIMARY_PREPARATION_REVISION)
            with Image.open(d['model_inputs'][-1]['path']) as actual_guide:
                self.assertEqual(actual_guide.size,(120,120))
            self.assertEqual(blur.preflight(request),request)
            self.assertEqual(drive.call_args.kwargs['replay_path'],request)
            blur._request(request)
            d['model_inputs'][-1]['identity_authority']=True;request.write_text(json.dumps(d))
            with self.assertRaisesRegex(ValueError,'guide input'):blur._request(request)
    def test_historical_request_loads_but_cannot_submit_again(self):
        request=blur._prepare(self.spec_path(self.spec))
        blur._request(request)
        with self.assertRaisesRegex(ValueError,'current primary square guide'):
            blur.preflight(request)

    def test_new_source_only_never_clips_even_advisory(self):
        s=self.spec['source'];s['crop']=[40,0,160,120];s['subject_box']=[20,25,95,95];s['protected_box']=[15,20,99,110]
        with patch('card_availability.authorized',return_value=True):
            # Historical evidence remains loadable and truthful.
            blur._source_only_spec(self.spec,self.root)
            with self.assertRaisesRegex(ValueError,'must fit crop'):blur._source_only_spec(self.spec,self.root,creating=True)

    def test_contained_square_opt_in_preserves_exact_source_pixels_and_replay(self):
        self.spec['source_crop_revision']='contained-square-r1'
        self.spec['source']['crop']=[50,10,160,120]
        with patch('card_availability.authorized',return_value=True):
            receipt_path=blur.source_only(self.spec_path(self.spec))
            scene,receipt=blur.load_extension(receipt_path,self.source)
        expected=Image.open(self.source).convert('RGB').crop([50,10,160,120])
        self.assertEqual(scene.size,(110,110))
        self.assertEqual(scene.tobytes(),expected.tobytes())
        self.assertEqual(receipt['source_crop_revision'],'contained-square-r1')
        changed=json.loads(receipt_path.read_text());changed.pop('source_crop_revision')
        receipt_path.write_text(json.dumps(changed))
        with patch('card_availability.authorized',return_value=True),self.assertRaisesRegex(ValueError,'differs from specification: source_crop_revision'):
            blur.load_extension(receipt_path,self.source)

    def test_smaller_square_requires_opt_in_and_complete_protected_contact(self):
        self.spec['source']['crop']=[50,10,160,120]
        with patch('card_availability.authorized',return_value=True):
            with self.assertRaisesRegex(ValueError,'full-height square'):
                blur._source_only_spec(self.spec,self.root,creating=True)
            self.spec['source_crop_revision']='unknown'
            with self.assertRaisesRegex(ValueError,'Unsupported source-only crop'):
                blur._source_only_spec(self.spec,self.root,creating=True)
            self.spec['source_crop_revision']='contained-square-r1'
            for key,box in [('subject_box',[60,5,95,95]),('subject_box',[60,25,95,121]),('protected_box',[45,20,99,110])]:
                original=self.spec['source'][key]
                self.spec['source'][key]=box
                with self.assertRaises(ValueError):blur._source_only_spec(self.spec,self.root)
                self.spec['source'][key]=original
            for crop in [[50,10,159,120],[50,-1,160,109],[50,11,160,121]]:
                self.spec['source']['crop']=crop
                with self.assertRaises(ValueError):blur._source_only_spec(self.spec,self.root,creating=True)

    def test_contained_square_does_not_waive_blur_protection(self):
        import scent_card_blur as renderer
        self.spec['source_crop_revision']='contained-square-r1'
        self.spec['source']['crop']=[50,10,160,120]
        self.spec['allow_advisory_card_geometry']=True
        with patch('card_availability.authorized',return_value=True):
            receipt=blur.source_only(self.spec_path(self.spec))
            bounds=[v/(160 if i%2==0 else 120) for i,v in enumerate(self.spec['source']['subject_box'])]
            with self.assertRaisesRegex(ValueError,'Blur reaches'):
                renderer._background(self.source,receipt,(110,110),bounds,allow_advisory_card_geometry=True)

    def test_crop_revision_alone_enforces_strict_blur_and_custom_geometry(self):
        import scent_card_blur as renderer
        self.spec['source_crop_revision']='contained-square-r1'
        self.spec['source']['crop']=[50,10,160,120]
        self.spec['allow_advisory_card_geometry']=True
        with patch('card_availability.authorized',return_value=True):
            receipt=blur._source_only(self.spec_path(self.spec),creating=False)
            bounds=[v/(160 if i%2==0 else 120) for i,v in enumerate(self.spec['source']['subject_box'])]
            with self.assertRaisesRegex(ValueError,'Blur reaches'):
                renderer._background(self.source,receipt,(110,110),bounds,allow_advisory_card_geometry=True)
            self.spec['card_geometry']={'blur_start_x':45,'blur_end_x':60,'content_left_x':70}
            with self.assertRaisesRegex(ValueError,'blur must start after'):
                blur._source_only_spec(self.spec,self.root)

    def test_future_source_blur_never_overlaps_product_under_advisory(self):
        import scent_card_blur as renderer
        self.spec['source']['crop']=[40,0,160,120]
        self.spec['allow_advisory_card_geometry']=True
        with patch('card_availability.authorized',return_value=True):
            receipt=blur.source_only(self.spec_path(self.spec))
            bounds=[v/(160 if i%2==0 else 120) for i,v in enumerate(self.spec['source']['subject_box'])]
            with self.assertRaisesRegex(ValueError,'Blur reaches'):
                renderer._background(self.source,receipt,(120,120),bounds,allow_advisory_card_geometry=True)

    def test_future_surround_source_rejects_clipping(self):
        import scent_card_surround as renderer
        self.spec['source']['crop']=[40,0,160,120]
        self.spec['source']['subject_box']=[20,25,95,95]
        self.spec['source']['protected_box']=[15,20,99,110]
        with patch('card_availability.authorized',return_value=True):
            with self.assertRaisesRegex(ValueError,'clips'):
                renderer.prepare_source(self.spec,self.root/'source-surround')
        self.assertFalse((self.root/'source-surround').exists())

if __name__=='__main__':unittest.main()

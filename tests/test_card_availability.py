import copy,json,sys,tempfile,unittest
from pathlib import Path
from unittest.mock import patch
from PIL import Image
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
import card_availability as availability
import scent_card_extension as extension
import scent_card_blur as blur
import scent_card_surround as surround

class CardAvailabilityTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup)
        self.root=Path(self.temp.name);(self.root/'config').mkdir()
        self.policy={'desktop_delivery':{'advisory_visual_qa':{'enabled':True,'authorization_basis':'User requires available versions'},'required_deliverable_availability':{'enabled':True}}}
        self.write_policy();self.patcher=patch.object(availability,'ROOT',self.root);self.patcher.start();self.addCleanup(self.patcher.stop)
        self.source=self.root/'source.png';Image.new('RGB',(400,300),(40,70,100)).save(self.source)
        self.spec={'job':'j','variant':'studio','source_asset_id':'s','source_role':'studio','output_dir':str(self.root/'bound'),'source':{'path':str(self.source),'sha256':extension.sha(self.source),'crop':[50,0,350,300],'subject_box':[10,50,300,260],'protected_box':[5,40,360,280]}}
    def write_policy(self): (self.root/'config/workflow.json').write_text(json.dumps(self.policy))
    def bind(self, historical=False):
        path=self.root/'spec.json';path.write_text(json.dumps(self.spec));return extension._source_only(path) if historical else extension.source_only(path)
    def test_strict_crop_fails_advisory_retains_actual_bounds_and_exact_pixels(self):
        with self.assertRaisesRegex(ValueError,'must fit crop'):self.bind()
        before=self.source.read_bytes();self.spec['allow_advisory_card_geometry']=True
        with self.assertRaisesRegex(ValueError,'must fit crop'):self.bind()
        receipt=self.bind(historical=True);scene,e=extension.load_extension(receipt,self.source)
        self.assertEqual(e['source'],{**self.spec['source'],'path':str(self.source.resolve())});self.assertTrue(e['advisory_geometry']['protected_box']['source_clipped'])
        self.assertEqual(scene.tobytes(),Image.open(self.source).convert('RGB').crop(self.spec['source']['crop']).tobytes());self.assertEqual(self.source.read_bytes(),before)
        with self.assertRaises(ValueError):blur._background(self.source,receipt,(300,300),[.025,50/300,.75,260/300],layout_template='fixed-r67')
        _,e,_=blur._background(self.source,receipt,(300,300),[.025,50/300,.75,260/300],layout_template='fixed-r67',allow_advisory_card_geometry=True)
        self.assertEqual(e['blur']['start_x'],129);self.assertTrue(e['advisory_geometry_issues'])
    def test_disabled_live_policy_rejects_creation_and_replay(self):
        self.spec['allow_advisory_card_geometry']=True;receipt=self.bind(historical=True)
        self.policy['desktop_delivery']['required_deliverable_availability']['enabled']=False;self.write_policy()
        with self.assertRaisesRegex(ValueError,'live authorized'):extension.load_extension(receipt,self.source)
    def test_tampered_source_and_bounds_fail(self):
        self.spec['allow_advisory_card_geometry']=True;receipt=self.bind(historical=True)
        Image.new('RGB',(400,300),'red').save(self.source)
        with self.assertRaises(ValueError):extension.load_extension(receipt,self.source)
    def test_malformed_actual_bounds_never_advisory(self):
        self.spec['allow_advisory_card_geometry']=True;self.spec['source']['subject_box']=[-1,20,100,250]
        with self.assertRaisesRegex(ValueError,'Malformed'):self.bind()
    def test_policy_requires_boolean_and_authorization_basis(self):
        with self.assertRaises(ValueError):availability.authorized({'allow_advisory_card_geometry':'yes'})
        self.policy['desktop_delivery']['advisory_visual_qa']['authorization_basis']=' ';self.write_policy()
        with self.assertRaises(ValueError):availability.authorized({'allow_advisory_card_geometry':True})

    def test_surround_clipped_actual_bounds_and_spec_tampering(self):
        with self.assertRaisesRegex(ValueError,'clips'):surround.prepare_source(self.spec,self.root/'strict')
        self.spec['allow_advisory_card_geometry']=True
        with self.assertRaisesRegex(ValueError,'clips'):surround.prepare_source(self.spec,self.root/'future-surround')
        receipt=surround._prepare_source(self.spec,self.root/'surround')
        scene,e=surround.verify_source(self.root,receipt,self.source)
        self.assertEqual(e['native_protected_box'],[-45,40,310,280])
        self.assertEqual(scene.tobytes(),Image.open(self.source).convert('RGB').crop(self.spec['source']['crop']).tobytes())
        pin=Path(e['specification']['path']);pin.write_text('{}')
        with self.assertRaisesRegex(ValueError,'spec changed'):surround.verify_source(self.root,receipt,self.source)

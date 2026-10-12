"""Focused authentic-layout derivation, authority and historical replay checks."""
import copy,hashlib,json,tempfile,unittest
from pathlib import Path
from unittest.mock import patch
from PIL import Image,ImageOps
import authentic_layout as layout
import image_crop_guide as guide
import image_request as request
TARGET={'width_fraction':.18,'height_fraction':.30}
SOURCE={'path':'assets/products/future-r80/2026-10-12-morning/official-front.jpg','sha256':guide.sha(guide.ROOT/'assets/products/future-r80/2026-10-12-morning/official-front.jpg'),'complete_product_box':[178,350,672,900],'review_status':'visually_reviewed','whole_product_attestation':'Root independently inspected complete authentic cap, glass bottle and base with clear margins.'}
class LayoutTests(unittest.TestCase):
    def test_exact_thumbnail_ratio_center_and_unchanged_source(self):
        p=guide.ROOT/SOURCE['path'];before=p.read_bytes()
        m=guide.metadata(revision=guide.AUTHENTIC_LAYOUT_REVISION,target_footprint=TARGET,layout_source=SOURCE)
        im=guide.planning_image(m);b=m['placed_rectangle']
        with Image.open(p) as src:expected=ImageOps.contain(src.convert('RGB').crop(SOURCE['complete_product_box']),(276,345),Image.Resampling.LANCZOS)
        self.assertEqual(im.crop(b).tobytes(),expected.tobytes());self.assertEqual(m['thumbnail_size'],[276,307])
        self.assertLess(abs(276/494-307/550),1/494);self.assertLessEqual(abs((b[1]+b[3])/2-576),.5)
        self.assertEqual(im.tobytes(),guide.planning_image(m).tobytes());self.assertEqual(before,p.read_bytes())
    def test_source_bounds_membership_hash_and_scope(self):
        d={'framing_layout_source':SOURCE,'product_inputs':[dict(SOURCE,model_input=True,use='identity_material_only')]}
        self.assertEqual(layout.contract_source(d,guide.ROOT/'c.json',guide.ROOT),SOURCE)
        bad=copy.deepcopy(d);bad['product_inputs'][0]['path']='other.jpg'
        with self.assertRaises(ValueError):layout.contract_source(bad,guide.ROOT/'c.json',guide.ROOT)
        for box in [[True,350,672,900],[178.,350,672,900],[178,350,851,900],[672,350,178,900]]:
            with self.assertRaises(ValueError):layout.crop_source(dict(SOURCE,complete_product_box=box),guide.ROOT)
        with self.assertRaises(ValueError):layout.crop_source(dict(SOURCE,sha256='0'*64),guide.ROOT)
        with self.assertRaises(ValueError):guide.metadata(product_type='handbag',revision=guide.AUTHENTIC_LAYOUT_REVISION,target_footprint=TARGET,layout_source=SOURCE)
    def test_direct_original_order_base_layout_and_word_limit(self):
        m=guide.metadata(revision=guide.AUTHENTIC_LAYOUT_REVISION,target_footprint=TARGET,layout_source=SOURCE)
        d={'photo_workflow_revision':'all-items-five-r1','photo_set_revision':'five-photos-r1','delivery_naming_revision':'five-photos-r1','posting_date':'2026-10-12','prompt_profile':request.DIRECT_PROFILE_V7,'job':'2026-10-12-morning','role':'studio','product':'Versace Bright Crystal','revision':'scene-contract-r5','feedback_revision':'r105','generation_contract_revision':'r105','palette':['black','charcoal','warm gold'],'product_inputs':[{'path':SOURCE['path'],'sha256':SOURCE['sha256'],'model_input':True,'use':'identity_material_only'}],'research_references':[{'path':SOURCE['path'],'sha256':SOURCE['sha256'],'model_input':True,'drive_file_id':'direct-original'}],'drive_reference_review':{'selected_file_ids':['direct-original']},'source_constraints':['Keep complete authentic cap and base.']}
        frame=({'path':'guide.png','sha256':'0'*64,'use':'composition_guide_only','identity_authority':False},'',m)
        with tempfile.TemporaryDirectory() as td:
            cp=Path(td)/'c.json';cp.write_text(json.dumps(d))
            with patch.object(request.direction,'validate_scene_contract_r3',return_value=d),patch.object(request,'compile_prompt',return_value='discarded'),patch('drive_reference_review.validate',return_value=[]),patch('generation_framing.validate',return_value=frame):
                body,prompt,_,_=request.build_request(cp,guide.ROOT)
        self.assertEqual([x['use'] for x in body['model_inputs']],['identity_material_only','creative_style_only','composition_guide_only'])
        self.assertEqual(body['model_inputs'][0]['sha256'],SOURCE['sha256']);self.assertFalse(body['model_inputs'][-1]['identity_authority']);self.assertEqual(body['compiler_revision'],request.DIRECT_COMPILER_V7)
        self.assertIn('FINAL IMAGE as BASE LAYOUT',prompt);self.assertIn('keep displayed product size/location',prompt);self.assertIn('17.97% width/26.65% height',prompt);self.assertIn('exactly one authentic item',prompt);self.assertLessEqual(len(prompt.split()),150)
    def test_executed_r6_replay_exact(self):
        p=Path('/Users/quentin/.codex/task-evidence/belle-next-week-20261009/framing-scale-fix/r6-before-r7.json')
        self.assertTrue(p.is_file(),'Required live historical replay receipt')
        saved=json.loads(p.read_text());rp=guide.ROOT/saved['path'];r,_=request.verify_request(rp)
        self.assertEqual(guide.sha(rp),saved['request_sha256']);self.assertEqual(r['prompt_sha256'],saved['prompt_sha256'])
if __name__=='__main__':unittest.main()

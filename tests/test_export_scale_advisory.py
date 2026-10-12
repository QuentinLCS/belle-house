import copy,json,tempfile,unittest,sys
from pathlib import Path
from unittest.mock import patch
from PIL import Image
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
import export_media as e
from bottle_scale_qa import VisualScaleDefect

class ExportScaleAdvisory(unittest.TestCase):
    def test_contained_low_prominence_render_rechecks_live_authorization(self):
        with tempfile.TemporaryDirectory() as td:
            root=Path(td);Image.new('RGB',(1448,1086),'red').save(root/'master.png')
            box=[.45,.45,.55,.55]
            spec={'output_dir':'exports','assets':[{'id':'extra','source':'master.png','subject_box':box,'protected_box':box,'allow_peripheral_crop':True,'allow_subject_crop_advisory':True,'bottle_scale_policy':{'revision':'bottle-scale-r1'},'campaign_image_role':'extra','profiles':['square']}]}
            sp=root/'spec.json';sp.write_text(json.dumps(spec))
            with patch.object(e,'advisory_crop_enabled',return_value=True):
                plan=e.build_plan(sp);entry=plan['exports'][0]
                self.assertEqual(entry['bottle_scale_policy'],{'revision':'bottle-scale-r1'})
                self.assertFalse(entry['bottle_scale_measurement']['passed'])
                self.assertTrue(entry['bottle_scale_measurement']['advisory_visual_failure'])
                self.assertEqual([round(v,6) for v in entry['bottle_scale_measurement']['source_box_pixels']],[651.6,488.7,796.4,597.3])
                e.execute(plan)
                altered=copy.deepcopy(entry);altered['bottle_scale_measurement']['source_box_pixels'][0]+=1
                with self.assertRaisesRegex(ValueError,'measurement changed'):e.render(altered,root/'tampered.png')
            with patch.object(e,'advisory_crop_enabled',return_value=False),self.assertRaises(ValueError):e.render(entry,root/'blocked.png')
    def test_small_contained_bottle_is_explicit_visual_failure_only(self):
        size=[1000,1000];box=[.45,.45,.55,.55]
        g=e.geometry(size,[1000,1000],box,subject_box=box,allow_peripheral_crop=True)
        policy={'revision':'bottle-scale-r1'}
        with patch.object(e,'advisory_crop_enabled',return_value=True):
            with self.assertRaises(VisualScaleDefect):e.photo_scale_receipt(size,box,g,policy)
            r=e.photo_scale_receipt(size,box,g,policy,allow_advisory=True)
            self.assertFalse(r['passed']);self.assertAlmostEqual(r['prominence_fraction'],.1)
        with patch.object(e,'advisory_crop_enabled',return_value=False),self.assertRaises(VisualScaleDefect):e.photo_scale_receipt(size,box,g,policy,allow_advisory=True)
    def test_malformed_bounds_policy_and_technical_geometry_stay_hard(self):
        size=[1000,1000];box=[.45,.45,.55,.55];g=e.geometry(size,size,box,subject_box=box,allow_peripheral_crop=True)
        with patch.object(e,'advisory_crop_enabled',return_value=True):
            for badbox,policy,geom in [([.6,.4,.5,.6],{'revision':'bottle-scale-r1'},g),(box,{'revision':'unknown'},g),(box,{'revision':'bottle-scale-r1','minimum_fraction':0},g),(box,{'revision':'bottle-scale-r1'},{**g,'offset':[1,0]})]:
                with self.assertRaises(ValueError) as cm:e.photo_scale_receipt(size,badbox,geom,policy,allow_advisory=True)
                self.assertNotIsInstance(cm.exception,VisualScaleDefect)
if __name__=='__main__':unittest.main()

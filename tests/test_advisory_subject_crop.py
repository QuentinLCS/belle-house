"""Advisory visual release must not authorize slicing the actual product."""
import json,tempfile,unittest,sys
from pathlib import Path
from unittest.mock import patch
from PIL import Image
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
import export_media as e

class CompleteProductCrop(unittest.TestCase):
    size=(1448,1086)
    box=(538/1448,83/1086,915/1448,914/1086)
    def test_sycomore_cap_and_base_rejected_even_with_advisory_policy(self):
        for enabled in (False,True):
            with patch.object(e,'advisory_crop_enabled',return_value=enabled):
                with self.assertRaisesRegex(ValueError,'remove protected content'):
                    e.geometry(self.size,(2880,1440),self.box,subject_box=self.box,
                               allow_peripheral_crop=True,allow_subject_crop_advisory=True)
    def test_saved_clipped_plan_cannot_render(self):
        g={'fit':'crop','offset':[0,0],'crop_box_pixels':[0,182,1448,906],
           'scaled_content_size':[2880,1440],'output_size':[2880,1440],
           'subject_centering':{'source_box_pixels':[538,83,915,914]},
           'subject_crop_advisory':{'enabled':True,'clipped_edges':['top','bottom']}}
        for kind in ('image','video'):
            with self.assertRaisesRegex(ValueError,'complete product'):
                e.require_full_frame(g,self.size,media_kind=kind)
    def test_whole_product_safe_geometry_unchanged(self):
        box=(.45,.3,.55,.7)
        a=e.geometry(self.size,(1440,1440),box,subject_box=box,allow_peripheral_crop=True)
        b=e.geometry(self.size,(1440,1440),box,subject_box=box,allow_peripheral_crop=True,allow_subject_crop_advisory=True)
        self.assertEqual(a,b)
    def test_no_clipped_file_is_written(self):
        with tempfile.TemporaryDirectory() as td:
            root=Path(td);Image.new('RGB',self.size,'red').save(root/'master.png')
            spec={'output_dir':'exports','assets':[{'id':'extra','source':'master.png',
                'subject_box':self.box,'protected_box':self.box,'allow_peripheral_crop':True,
                'allow_subject_crop_advisory':True,'campaign_image_role':'extra','profiles':['collage-wide']}]}
            p=root/'spec.json';p.write_text(json.dumps(spec))
            with self.assertRaisesRegex(ValueError,'remove protected content'):e.build_plan(p)
            self.assertFalse((root/'exports/extra-collage-wide.png').exists())

if __name__=='__main__':unittest.main()

"""Actual-format crop feasibility without changing historical framing or pixels."""
import json,tempfile,unittest
from pathlib import Path
from PIL import Image
from complete_card_family import choose_crop,crop_source_options
from scent_card_variants import DESIGN,SURROUND,sha
from scent_card_geometry import side_geometry,surround_zones,ImageRegenerationRequired
from scent_card_extension import source_only,load_extension
SUBJECT=[530,361,920,787];UNION=[530,361,920,807];SIZE=(1448,1086);POLICY='contained-square-r1'
class CropTests(unittest.TestCase):
    def check(self,crop,subject=SUBJECT,protected=UNION,size=SIZE):
        self.assertTrue(all(type(v) is int for v in crop));x,y,r,b=crop
        self.assertTrue(0<=x<r<=size[0] and 0<=y<b<=size[1]);self.assertEqual(r-x,b-y)
        for box in [subject,protected]:self.assertTrue(x<=box[0]<box[2]<=r and y<=box[1]<box[3]<=b)
    def test_default_unchanged(self):
        self.assertEqual(choose_crop(SIZE,SUBJECT,UNION,DESIGN),[362,0,1448,1086])
        self.assertEqual(choose_crop(SIZE,SUBJECT,UNION,SURROUND),[182,0,1268,1086])
        with self.assertRaises(ValueError):choose_crop((500,700),[200,200,300,400],[200,200,300,400],DESIGN)
        with self.assertRaises(ValueError):choose_crop(SIZE,SUBJECT,UNION,DESIGN,policy='unknown')
    def test_largest_blur_strict_rounding_and_deterministic_tie(self):
        crop=choose_crop(SIZE,SUBJECT,UNION,DESIGN,policy=POLICY);self.assertEqual(crop,[404,21,1448,1065]);self.check(crop)
        self.assertEqual(crop,choose_crop(SIZE,SUBJECT,UNION,DESIGN,policy=POLICY))
        local=[v-crop[i%2] for i,v in enumerate(UNION)];side_geometry(1044,local)
        with self.assertRaises(ImageRegenerationRequired):side_geometry(1045,[530-403,361,920-403,807])
    def test_surround_fullheight_and_impossible_fails(self):
        crop=choose_crop(SIZE,SUBJECT,UNION,SURROUND,policy=POLICY);self.assertEqual(crop,[182,0,1268,1086]);self.check(crop)
        surround_zones(1086,[v-crop[i%2] for i,v in enumerate(UNION)])
        for design in [DESIGN,SURROUND]:
            with self.assertRaisesRegex(ValueError,'No genuine contained square'):choose_crop(SIZE,[100,361,1400,807],[100,361,1400,807],design,policy=POLICY)
    def test_float_subject_outside_protected_and_invalid_bounds(self):
        subject=[510.2,350.2,920.3,787.5];protected=[530,361,919,807]
        crop=choose_crop(SIZE,subject,protected,DESIGN,policy=POLICY);self.check(crop,subject,protected)
        for bad in [[-1,361,920,807],[530,361,1449,807],[530,361,float('nan'),807]]:
            with self.assertRaises(ValueError):choose_crop(SIZE,SUBJECT,bad,DESIGN,policy=POLICY)
    def test_chosen_crop_exact_source_only_pixels_and_receipt(self):
        crop=choose_crop(SIZE,SUBJECT,UNION,DESIGN,policy=POLICY)
        with tempfile.TemporaryDirectory() as td:
            root=Path(td);src=root/'master.png';pixels=bytes(channel for y in range(SIZE[1]) for x in range(SIZE[0]) for channel in (x%251,y%253,(x*3+y*5)%256));image=Image.frombytes('RGB',SIZE,pixels);image.save(src);before=src.read_bytes()
            self.assertEqual(crop_source_options({},DESIGN),{'allow_advisory_card_geometry':True})
            options=crop_source_options({'source_crop_policy':POLICY},DESIGN)
            self.assertEqual(options,{'allow_advisory_card_geometry':False,'source_crop_revision':POLICY})
            self.assertEqual(crop_source_options({'source_crop_policy':POLICY},SURROUND),{'allow_advisory_card_geometry':False})
            spec={**options,'job':'2026-10-12-morning','variant':'studio','source_asset_id':'studio','source_role':'studio','source_crop_revision':POLICY,'source':{'path':str(src),'sha256':sha(src),'subject_box':SUBJECT,'protected_box':UNION,'crop':crop},'output_dir':str(root/'out')}
            sp=root/'spec.json';sp.write_text(json.dumps(spec));rp=source_only(sp);scene,receipt=load_extension(rp,src)
            self.assertEqual(scene.tobytes(),image.crop(crop).tobytes());self.assertEqual(receipt['source_crop_revision'],POLICY);self.assertEqual(src.read_bytes(),before)
if __name__=='__main__':unittest.main()

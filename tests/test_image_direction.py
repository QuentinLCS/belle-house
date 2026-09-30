import json
import sys
import tempfile
import unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
from image_crop_guide import build
from image_set_direction import validate
class ImageDirectionTests(unittest.TestCase):
 def test_shared_core_is_inside_every_current_profile(self):
  d=build();l,t,r,b=d['shared_core'];self.assertGreater(r,l);self.assertGreater(b,t)
  profiles=json.loads((Path(__file__).resolve().parents[1]/'config/export-profiles.json').read_text())['profiles']
  self.assertEqual(set(d['crop_boxes']),set(profiles))
  for name,(x,y,x2,y2) in d['crop_boxes'].items():
   a,c=map(int,profiles[name]['ratio'].split(':'));self.assertAlmostEqual((x2-x)/(y2-y),a/c)
   self.assertGreaterEqual(l,x);self.assertGreaterEqual(t,y);self.assertLessEqual(r,x2);self.assertLessEqual(b,y2)
 def test_duplicate_poses_and_missing_context_are_rejected(self):
  valid={'palette':'cream','context_family':'garden','context_rationale':'fits researched scent','reference_inventory':'inventory.json','user_examples':'review.json','scenes':[['hero','garden','supported lean'],['studio','flowers','upright three-quarter'],['extra','silk','lying overhead']]}
  with tempfile.TemporaryDirectory() as td:
   p=Path(td)/'direction.json';p.write_text(json.dumps(valid));validate(p)
   valid['scenes'][2][2]='upright frontal';p.write_text(json.dumps(valid))
   with self.assertRaisesRegex(ValueError,'Only one'):validate(p)
   valid['scenes'][2][2]='lying overhead';valid.pop('context_rationale');p.write_text(json.dumps(valid))
   with self.assertRaisesRegex(ValueError,'context'):validate(p)
if __name__=='__main__':unittest.main()

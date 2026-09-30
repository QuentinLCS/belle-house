import unittest,sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
from image_set_direction import validate_lighting
class LightingDirectionTests(unittest.TestCase):
 def plan(self):
  return {'recent_set_comparison':'Avoid repeated warm diagonal backlight','shots':{r:{'setup':r,'key_direction':'left','hardness':'hard','fill':'weak','colour':'neutral','atmosphere':'none','reflection':'one supported key reflection','realism_checks':['contact shadows']} for r in ['hero','studio','extra']}}
 def test_clear_air_beam_rejected(self):
  p=self.plan();p['shots']['hero']['airborne_beams']=True
  with self.assertRaises(ValueError):validate_lighting(p)
 def test_haze_beam_allowed(self):
  p=self.plan();p['shots']['hero'].update(airborne_beams=True,atmosphere='fine haze behind product');validate_lighting(p)
 def test_missing_role_rejected(self):
  p=self.plan();del p['shots']['extra']
  with self.assertRaises(ValueError):validate_lighting(p)
 def test_intentional_repetition_allowed(self):
  p=self.plan()
  for s in p['shots'].values():s['setup']='window'
  with self.assertRaises(ValueError):validate_lighting(p)
  p['repetition_reason']='Matched sequence requested';validate_lighting(p)

class SceneContractTests(unittest.TestCase):
 def test_hash_and_placeholders(self):
  import tempfile,json,hashlib
  from image_set_direction import validate_scene_contract
  with tempfile.TemporaryDirectory() as folder:
   root=Path(folder);asset=root/'reference';asset.write_text('evidence')
   record={'path':str(asset),'sha256':hashlib.sha256(asset.read_bytes()).hexdigest(),'lesson':'Selective illumination','review_status':'visually_reviewed'}
   d={k:'specific decision' for k in ['palette','scene','materials','crop_plan','recent_set_comparison']}
   d['lighting']={k:'specific decision' for k in ['key_direction','hardness','fill','colour','atmosphere','reflection']}
   d['lighting']['sources']=[dict(position='left',visibility='hidden',colour='neutral',dominance='key')]
   d.update({k:[record] for k in ['product_inputs','research_references','prompt','crop_guide']})
   p=root/'contract.json';p.write_text(json.dumps(d));validate_scene_contract(p)
   asset.write_text('changed')
   with self.assertRaises(ValueError):validate_scene_contract(p)
   asset.write_text('evidence');d['materials']='REQUIRED glass assessment';p.write_text(json.dumps(d))
   with self.assertRaises(ValueError):validate_scene_contract(p)

class SetVarietyTests(unittest.TestCase):
 def test_one_axis_change_is_not_enough(self):
  from image_set_direction import validate_set_variety
  shots={r:dict(setting='barley floor',pose='lying',viewpoint='overhead',framing='close') for r in ['hero','studio','extra']}
  shots['hero']['setting']='barley field'
  with self.assertRaises(ValueError):validate_set_variety(shots)
  shots['hero']=dict(setting='jacket at gate',pose='pocket tilt',viewpoint='eye level',framing='environment')
  shots['studio']=dict(setting='ingredient studio',pose='upright',viewpoint='front',framing='still life')
  validate_set_variety(shots)

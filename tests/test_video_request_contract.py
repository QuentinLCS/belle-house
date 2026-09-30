import sys,unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
from video_request_contract import compile_contract
class Contract(unittest.TestCase):
 def setUp(self):
  self.c={'video_format_policy':{'ending':{'extension_seconds':.8,'short_hold_seconds':2.4,'feature_hold_seconds':3.3}}}
  self.p={'parameters':{'duration':4},'shot_contract':{'revision':'video-shot-contract-r3','shots':[{'start':0,'end':.5,'product_presence':'absent','action':'Leaves move.'},{'start':.5,'end':.8,'product_presence':'reveal','action':'Reveal bottle.','reveal_mechanism':'Lateral branch movement'},{'start':.8,'end':4,'label_facing_camera':True,'camera_settled':True,'product_presence':'visible','action':'Fixed-scale readable bottle; foliage moves.'}]}}
 def test_valid_and_ending_aware(self):
  text=compile_contract(self.p,self.c);self.assertIn('2.4s',text);self.assertIn('x20–80%',text)
 def test_late_reveal_rejected(self):
  self.p['shot_contract']['shots'][1]['end']=2
  self.p['shot_contract']['shots'][2]['start']=2
  with self.assertRaisesRegex(ValueError,'1s'):compile_contract(self.p,self.c)
 def test_missing_timeline_rejected(self):
  self.p.pop('shot_contract')
  with self.assertRaises(ValueError):compile_contract(self.p,self.c)
 def test_gap_rejected(self):
  self.p['shot_contract']['shots'][1]['start']=.7
  with self.assertRaisesRegex(ValueError,'contiguous'):compile_contract(self.p,self.c)
 def test_reveal_requires_physical_mechanism(self):
  del self.p['shot_contract']['shots'][1]['reveal_mechanism']
  with self.assertRaisesRegex(ValueError,'mechanism'):compile_contract(self.p,self.c)

 def test_side_view_is_not_payoff(self):
  for flag in ['label_facing_camera']:
   p=__import__('copy').deepcopy(self.p);p['shot_contract']['shots'][-1][flag]=False
   with self.assertRaisesRegex(ValueError,'1s'):compile_contract(p,self.c)

 def test_readable_motion_is_allowed(self):
  self.p['shot_contract']['shots'][-1]['camera_settled']=False
  self.assertIn('smooth motion',compile_contract(self.p,self.c))

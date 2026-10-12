import sys,tempfile,unittest
from pathlib import Path
from PIL import Image
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
from scent_card_surround import plan_layout

class DenseAdvisoryTests(unittest.TestCase):
    def test_strict_fails_dense_preserves_complete_tiers_and_safe_fixed_zones(self):
        with tempfile.TemporaryDirectory() as directory:
            icon=Path(directory)/'icon.png';Image.new('RGBA',(64,64),'green').save(icon)
            layers=[{'label':tier,'notes':[{'id':f'{tier}-{i}','label':'Black Cherry','png':str(icon)} for i in range(count)]} for tier,count in [('Top',14),('Heart',1),('Base',1)]]
            bounds=[100,60,200,240];before=list(bounds)
            args=(layers,(300,300),bounds)
            with self.assertRaises(ValueError):plan_layout(*args,edge_padding_ratio=.065,layout_template='fixed-r67')
            plan,resolved,zones=plan_layout(*args,edge_padding_ratio=.065,layout_template='fixed-r67',allow_advisory_card_geometry=True)
            self.assertEqual(bounds,before)
            expected={(g['label'],n['id'],n['label']) for g in layers for n in g['notes']}
            actual=[(g['label'],n['note']['id'],n['note']['label']) for g in plan for n in g['items']]
            self.assertEqual(set(actual),expected);self.assertEqual(len(actual),16)
            self.assertTrue(all(g['content_reflow']=='advisory_dense_tiers_split_across_fixed_sides' for g in plan))
            self.assertTrue(all(g['edge_padding_ratio_applied']==.065 for g in plan))
            self.assertTrue(all(n['font_size']>=8 and n['height']>=16 for g in plan for n in g['items']))
            self.assertEqual(zones['left'][0],23.4);self.assertEqual(zones['right'][2],336.6)

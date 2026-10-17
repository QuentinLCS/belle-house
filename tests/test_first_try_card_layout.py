"""First-try half cards keep note names below their art whenever a strict layout fits."""
import sys,tempfile,unittest
from pathlib import Path
from unittest.mock import patch
from PIL import Image
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
import first_try_image_exports as adapter
from scent_card_variants import DESIGN

LOGO=Path(__file__).resolve().parents[1]/'assets/brand/belle-house-logo-master.jpg'
# Thirteen notes in three tiers, as on the Kayali Eden Juicy Apple card that overlapped.
TIERS=[('HƯƠNG ĐẦU',['Táo đỏ','Vải','Lý chua đen','Bưởi chùm hồng']),
       ('HƯƠNG GIỮA',['Quả mọng rừng','Hoa mâm xôi','Hoa nhài','Hoa hồng tháng Năm']),
       ('HƯƠNG CUỐI',['Đường','Xạ hương','Hoa vani','Hổ phách','Rêu'])]

def notes(directory,tiers):
    source={'text':'x','source_url':'https://example.com','basis':'general_note'}
    layers,described=[],{}
    for t,(label,names) in enumerate(tiers):
        items=[]
        for i,name in enumerate(names):
            path=Path(directory)/f'{t}-{i}.png';Image.new('RGBA',(400,360),(200,40,40,255)).save(path)
            items.append({'id':f'n{t}{i}','label':name,'png':str(path)});described[f'n{t}{i}']=source
        layers.append({'label':label,'notes':items})
    return {'layers':layers,'descriptions':{'summary':source,'notes':described}}

def _assets_present():
    import compose_image_set
    return LOGO.is_file() and (compose_image_set.DISPLAY_FONT_ROOT / compose_image_set.DISPLAY_FONT['path']).is_file()


@unittest.skipUnless(_assets_present(), 'needs the gitignored assets/ logo and display font')
class FirstTryCardLayoutTests(unittest.TestCase):
    def render(self,tiers):
        with tempfile.TemporaryDirectory() as d:
            scene=Image.new('RGB',(1600,1600),(190,165,140))
            return adapter.card(scene,LOGO,notes(d,tiers),DESIGN,[150,300,600,1300])[1]
    def assert_labels_below_art(self,result):
        for note in result['notes']:
            self.assertGreaterEqual(min(box[1] for box in note['text_bounds']),note['icon_box'][3],note['label'])
    def test_thirteen_notes_use_strict_layout(self):
        result=self.render(TIERS)
        self.assertFalse(any(n['label_overlaps_ingredient_art'] for n in result['notes']))
        self.assertEqual(result['spacing']['columns'],4);self.assertGreater(result['spacing']['icon_height_at_360'],20)
        self.assertEqual(result['advisory_geometry_issues'],[]);self.assert_labels_below_art(result)
    def test_eleven_notes_use_strict_layout(self):
        result=self.render([TIERS[0],(TIERS[1][0],TIERS[1][1][:3]),(TIERS[2][0],TIERS[2][1][:4])])
        self.assertEqual(result['note_count'],11);self.assertFalse(any(n['label_overlaps_ingredient_art'] for n in result['notes']));self.assert_labels_below_art(result)
    def test_dense_overlap_only_after_every_strict_candidate(self):
        import scent_card_blur as b
        calls=[];real=b._layout
        def layout(*args,**kwargs):
            calls.append(kwargs['advisory_dense'])
            if not kwargs['advisory_dense']:raise ValueError('Ingredient reflection overflows square')
            return real(*args,**kwargs)
        with patch.object(b,'_layout',side_effect=layout):result=self.render(TIERS)
        self.assertEqual(calls,[False]*(len(calls)-1)+[True]);self.assertGreater(len(calls),20)
        self.assertTrue(all(n['label_overlaps_ingredient_art'] for n in result['notes']))
        self.assertEqual(len(result['advisory_geometry_issues']),1);self.assertIn('overlap',result['advisory_geometry_issues'][0])
    def test_short_list_keeps_generous_layout(self):
        result=self.render([TIERS[0]])
        self.assertEqual((result['spacing']['columns'],result['spacing']['icon_height_at_360']),(2,44));self.assert_labels_below_art(result)

if __name__=='__main__':unittest.main()

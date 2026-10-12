import sys
import unittest
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
from PIL import Image, ImageDraw

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
from scent_card_logo_capture import capture, observer
from scent_card_blur import UniformCardInk
from scent_card_logo_relocation import _move, rect


class LogoRelocationTests(unittest.TestCase):
    def fixture(self):
        background=Image.new('RGBA',(360,360),'#eeeeee')
        logo=Image.new('RGBA',(360,360));d=ImageDraw.Draw(logo)
        d.rectangle((24,24,73,43),fill='black')
        original=Image.alpha_composite(background,logo)
        record={'canvas':[360,360],'layout_version':'square-blur-r1',
                'text_bounds':[[220,24,330,44]],'notes':[],'group_headings':[],
                'extension_receipt':{'source':{'crop':[0,0,360,360],
                    'protected_box':[100,100,200,300]},'scene':{'size':[360,360]}}}
        return record,{}, {'clean':background,'logo':logo,'original':original,'ink':'#000000'}

    def test_rectangle_rejects_malformed_and_nonfinite(self):
        for value in ([1,2,3], [1,2,3,4,5], [3,2,1,4], [1,4,3,2],
                      [1,2,float('inf'),4], [1,2,float('nan'),4], [True,2,3,4],
                      ['1',2,3,4], [1,2,1,4]):
            with self.subTest(value=value),self.assertRaises(ValueError):rect(value)

    def test_actual_inset_is_not_caller_relaxable(self):
        with self.assertRaisesRegex(ValueError,'6.5%'):_move(*self.fixture(),[0,0],[])

    def test_fractional_and_boolean_translation_rejected(self):
        for xy in ([24.5,50],[True,50],[24],None):
            with self.subTest(xy=xy),self.assertRaises(ValueError):_move(*self.fixture(),xy,[])

    def test_collision_includes_immediate_clear_space(self):
        # Mark ends x199; extra subject startsx200 and intersects only clear space.
        with self.assertRaisesRegex(ValueError,'clear space'):
            _move(*self.fixture(),[150,50],[[200,45,205,80]])

    def test_existing_labels_and_product_cannot_be_overwritten(self):
        for xy in ([220,24],[120,120]):
            with self.subTest(xy=xy),self.assertRaisesRegex(ValueError,'retained content'):
                _move(*self.fixture(),xy,[])

    def test_extra_exclusion_is_strict(self):
        with self.assertRaises(ValueError):_move(*self.fixture(),[24,60],[[1,2,3]])

    def test_nonlogo_tampering_is_rejected(self):
        record,v,c=self.fixture();c['clean'].putpixel((359,359),(0,0,0,255))
        with self.assertRaisesRegex(ValueError,'Nonlogo pixels'):_move(record,v,c,[24,60],[])

    def test_valid_translation_preserves_all_other_pixels(self):
        record,v,c=self.fixture();new,box,screen=_move(record,v,c,[24,60],[])
        self.assertEqual(box,[24,60,74,80]);self.assertTrue(screen['passed'])
        self.assertEqual(new.getpixel((24,24)),c['clean'].getpixel((24,24)))
        self.assertEqual(new.getpixel((24,60)),(0,0,0,255))

    def test_capture_is_context_local_and_restored_after_exception(self):
        self.assertIsNone(observer())
        with self.assertRaisesRegex(RuntimeError,'test'):
            with capture([1,1,3,3],[]):
                self.assertIsNotNone(observer())
                with ThreadPoolExecutor(max_workers=1) as pool:self.assertIsNone(pool.submit(observer).result())
                raise RuntimeError('test')
        self.assertIsNone(observer())

    def test_observation_does_not_change_paint_or_global_ink(self):
        def render(sink=None):
            canvas=Image.new('RGBA',(40,40),'#eeeeee');p=UniformCardInk()
            for box,threshold in [((1,1,10,8),3),((1,20,30,27),4.5)]:
                mask=Image.new('L',canvas.size);ImageDraw.Draw(mask).rectangle(box,fill=255);p.add(mask,threshold)
            if sink is None:receipt=p.paint(canvas)
            else:
                with capture([1,1,11,9],sink):receipt=p.paint(canvas)
            return canvas,receipt
        default,receipt=render();sink=[];observed,new_receipt=render(sink)
        self.assertEqual(default.tobytes(),observed.tobytes());self.assertEqual(receipt,new_receipt)
        self.assertEqual(len(sink),1)
        self.assertEqual(Image.alpha_composite(sink[0]['clean'],sink[0]['logo']).tobytes(),default.tobytes())


if __name__=='__main__':unittest.main()

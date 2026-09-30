import importlib.util
import json
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest
from unittest.mock import patch
from PIL import Image

spec = importlib.util.spec_from_file_location('export_media', Path(__file__).resolve().parents[1] / 'scripts/export_media.py')
export = importlib.util.module_from_spec(spec)
spec.loader.exec_module(export)


class GeometryTests(unittest.TestCase):
    def test_portrait_crop_from_landscape(self):
        g = export.geometry([1920, 1080], [1440, 2560], [.4, .1, .6, .9])
        self.assertEqual(g['fit'], 'crop')
        self.assertEqual(g['native_content_size'], [594, 1056])
        self.assertTrue(g['upscaled'])

    def test_complete_card_requires_reflow_instead_of_padding(self):
        with self.assertRaisesRegex(ValueError, 'protected content'):
            export.geometry([1440, 1440], [1440, 2560])

    def test_forced_unsafe_crop_rejected(self):
        with self.assertRaisesRegex(ValueError, 'protected content'):
            export.geometry([1920, 1080], [1440, 2560], [.1, .1, .9, .9], mode='crop')

    def test_padding_modes_rejected_for_images_too(self):
        for mode in ('contain', 'safe-frame'):
            with self.assertRaisesRegex(ValueError, 'padded canvas'):
                export.geometry([1448,1086], [1440,2560], [.265,.25,.72,.818], mode=mode)

    def test_bottle_center_overrides_prop_biased_focal_point(self):
        g=export.geometry([1448,1086],[1440,2560],[.44,.26,.57,.79],
                          [.472,.5],subject_box=[637/1448,278/1086,821/1448,857/1086])
        x,y,r,b=g['crop_box_pixels']
        self.assertAlmostEqual((729-x)/(r-x),.5,delta=.01)
        self.assertEqual(g['offset'],[0,0])
    def test_wide_source_can_trim_to_center_off_axis_bottle(self):
        g=export.geometry([1672,941],[2560,1440],[.03,.02,.97,.98],
                          subject_box=[.356,.056,.594,.88],allow_peripheral_crop=True)
        export.require_full_frame(g,[1672,941])
        x,y,r,b=g['crop_box_pixels']
        self.assertAlmostEqual((.475*1672-x)/(r-x),.5,delta=.01)
        self.assertEqual((r-x)*1440,(b-y)*2560)

    def test_real_studio_arrangement_does_not_fit_centered_story(self):
        with self.assertRaisesRegex(ValueError,'protected content'):
            export.geometry([1448,1086],[1440,2560],[.265,.25,.72,.818],
                            [.472,.5],subject_box=[637/1448,278/1086,821/1448,857/1086])

    def test_tampered_crop_cannot_shift_bottle_or_cut_it(self):
        g=export.geometry([1448,1086],[1440,2560],[.44,.26,.57,.79],
                          subject_box=[637/1448,278/1086,821/1448,857/1086])
        g['crop_box_pixels']=[386,14,980,1070]
        with self.assertRaisesRegex(ValueError,'centered'):
            export.require_full_frame(g,[1448,1086])
        g['crop_box_pixels']=[700,14,1294,1070]
        with self.assertRaisesRegex(ValueError,'cuts the bottle'):
            export.require_full_frame(g,[1448,1086])

    def test_allowed_peripheral_crop_keeps_bottle_centered_without_bars(self):
        g=export.geometry([1448,1086],[1440,2560],[.265,.25,.72,.818],
                          [.472,.5],subject_box=[637/1448,278/1086,821/1448,857/1086],
                          allow_peripheral_crop=True)
        self.assertEqual(g['crop_box_pixels'],[432,14,1026,1070])
        self.assertEqual(g['offset'],[0,0])
        self.assertEqual(g['scaled_content_size'],g['output_size'])
        self.assertTrue(g['peripheral_crop']['arrangement_trimmed'])
        self.assertEqual((729-432)/594,.5)

    def test_peripheral_permission_does_not_allow_cutting_bottle(self):
        with self.assertRaisesRegex(ValueError,'protected content'):
            export.geometry([1448,1086],[1440,2560],[.1,.1,.9,.9],
                            subject_box=[.1,.1,.9,.9],allow_peripheral_crop=True)
        with self.assertRaisesRegex(ValueError,'bottle bounds'):
            export.geometry([1448,1086],[1440,2560],allow_peripheral_crop=True)

    def test_invalid_bounds_rejected(self):
        for box in ([.8, 0, .2, 1], [0, 0, float('nan'), 1], [-1, 0, 1, 1]):
            with self.assertRaises(ValueError):
                export.geometry([1920, 1080], [1440, 2560], box)

    def test_shifted_focal_point(self):
        g = export.geometry([1600, 900], [1440, 2560], [.12, .3, .2, .6], [.18, .5])
        self.assertEqual(g['fit'], 'crop')
        self.assertLess(g['crop_box_pixels'][0], 200)


class ExportTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.profile = self.root / 'profiles.json'
        self.profile.write_text(json.dumps({'profiles': {'story': {'size': [90, 160]}, 'square': {'size': [160, 160]}}}))
        self.patcher = patch.object(export, 'PROFILES', self.profile)
        self.patcher.start()

    def tearDown(self):
        self.patcher.stop()
        self.tmp.cleanup()

    def make_spec(self, source, **extras):
        p = self.root / 'spec.json'
        p.write_text(json.dumps({'output_dir': 'out', 'profiles':list(json.loads(self.profile.read_text())['profiles']), 'assets': [{'id': 'sample', 'source': source, **extras}]}))
        return p

    def test_preserved_source_and_manifest_and_overlay(self):
        im = Image.new('RGB', (160, 160), 'blue'); im.putpixel((0, 0), (255, 0, 0)); im.save(self.root / 'source.png')
        Image.new('RGBA', (90, 160), (255, 0, 0, 64)).save(self.root / 'overlay.png')
        original = export.sha(self.root / 'source.png')
        p = self.make_spec('source.png', protected_box=[.3,.1,.7,.9], overlays={'story': {'path': 'overlay.png'}})
        plan = export.build_plan(p)
        output = export.execute(plan)
        self.assertEqual(export.sha(self.root / 'source.png'), original)
        with Image.open(output / 'sample-story.png') as im:
            self.assertEqual(im.size, (90, 160))
        with Image.open(output / 'sample-square.png') as im:
            self.assertEqual(im.getpixel((0, 0)), (255, 0, 0))
        receipt = json.loads((output / 'manifest.json').read_text())
        self.assertFalse(receipt['delivery_approval'])
        self.assertEqual(receipt['new_model_calls'], 0)
        self.assertIn('output_sha256', receipt['exports'][0])
        with self.assertRaisesRegex(ValueError, 'already exists'):
            export.build_plan(p)

    def test_image_fills_edges_and_legacy_padded_plan_is_rejected(self):
        Image.new('RGB', (160,160), 'blue').save(self.root/'source.png')
        plan=export.build_plan(self.make_spec('source.png', protected_box=[.3,.1,.7,.9]))
        output=export.execute(plan)
        with Image.open(output/'sample-story.png') as im:
            for xy in [(0,0),(89,0),(0,159),(89,159)]:
                self.assertEqual(im.getpixel(xy),(0,0,255))
        entry=plan['exports'][0]
        entry['geometry'].update(fit='contain',offset=[0,10],scaled_content_size=[90,140])
        with self.assertRaisesRegex(ValueError,'Padded media'):
            export.render(entry,self.root/'bad.png')
        self.assertFalse((self.root/'bad.png').exists())

    def test_video_rejects_padding_and_opaque_end_card(self):
        (self.root/'source.mp4').write_bytes(b'fixture')
        meta={'kind':'video','size':[320,180],'duration':1,'audio':False}
        with patch.object(export,'probe',return_value=meta):
            with self.assertRaisesRegex(ValueError,'padded canvas'):
                export.build_plan(self.make_spec('source.mp4',fit='contain'))
            with self.assertRaisesRegex(ValueError,'protected content'):
                export.build_plan(self.make_spec('source.mp4'))
            Image.new('RGBA',(90,160),'white').save(self.root/'card.png')
            with self.assertRaisesRegex(ValueError,'opaque end card'):
                export.build_plan(self.make_spec('source.mp4',protected_box=[.42,.1,.58,.9],overlays={'story':{'path':'card.png','end_seconds':1}}))

    def test_source_change_removes_partial_batch(self):
        Image.new('RGB', (160, 160), 'blue').save(self.root / 'source.png')
        plan = export.build_plan(self.make_spec('source.png', protected_box=[.3,.1,.7,.9]))
        Image.new('RGB', (160, 160), 'red').save(self.root / 'source.png')
        with self.assertRaisesRegex(ValueError, 'Source changed'):
            export.execute(plan)
        self.assertFalse((self.root / 'out').exists())
        self.assertFalse(list(self.root.glob('.media-export-*')))

    def test_video_defaults_use_four_video_profiles_not_image_profiles(self):
        names=['story','feed','feed-4x5','square','landscape','collage-wide']
        self.profile.write_text(json.dumps({'profiles':{n:{'size':[720,720]} for n in names}}))
        (self.root/'source.mp4').write_bytes(b'fixture')
        p=self.make_spec('source.mp4',protected_box=[.4,.4,.6,.6])
        spec=json.loads(p.read_text());spec.pop('profiles');p.write_text(json.dumps(spec))
        with patch.object(export,'probe',return_value={'kind':'video','size':[720,1280],'duration':4,'audio':True}):
            plan=export.build_plan(p)
        self.assertEqual([e['profile'] for e in plan['exports']],['story','feed','feed-4x5','square'])

    def test_video_export_caps_size_at_native_crop_without_padding(self):
        (self.root/'source.mp4').write_bytes(b'fixture')
        self.profile.write_text(json.dumps({'profiles':{'story':{'size':[1440,2560]}}}))
        with patch.object(export,'probe',return_value={'kind':'video','size':[1280,720],'duration':4,'audio':False}):
            plan=export.build_plan(self.make_spec('source.mp4',protected_box=[.4,.1,.6,.9]))
        g=plan['exports'][0]['geometry']
        self.assertEqual(g['output_size'],[396,704])
        self.assertEqual(g['requested_output_size'],[1440,2560])
        self.assertEqual(g['scaled_content_size'],g['native_content_size'])
        self.assertEqual(g['offset'],[0,0])
        self.assertFalse(g['upscaled'])

    @unittest.skipUnless(shutil.which('ffmpeg') and shutil.which('ffprobe'), 'ffmpeg required')
    def test_video_audio_duration_and_timed_overlay(self):
        subprocess.run(['ffmpeg', '-v', 'error', '-f', 'lavfi', '-i', 'testsrc2=size=320x180:rate=24', '-f', 'lavfi', '-i', 'sine=frequency=440', '-t', '1', '-c:v', 'libx264', '-pix_fmt', 'yuv420p', '-c:a', 'aac', str(self.root / 'source.mp4')], check=True)
        layer=Image.new('RGBA', (90,160), (0,0,0,0))
        layer.paste((255,0,0,255),(35,70,55,90));layer.save(self.root/'end.png')
        p = self.make_spec('source.mp4', protected_box=[.42, .1, .58, .9], overlays={'story': {'path': 'end.png', 'start_seconds': .5, 'end_seconds': 1}})
        plan = export.build_plan(p); out = export.execute(plan)
        info = export.probe(out / 'sample-story.mp4')
        self.assertEqual(info['size'], [90, 160]); self.assertTrue(info['audio'])
        self.assertAlmostEqual(info['duration'], 1, places=1)
        frames = []
        for t in ('0.1', '0.8'):
            raw = subprocess.run(['ffmpeg', '-v', 'error', '-ss', t, '-i', str(out / 'sample-story.mp4'), '-frames:v', '1', '-f', 'rawvideo', '-pix_fmt', 'rgb24', '-'], check=True, capture_output=True).stdout
            frames.append(tuple(raw[(80 * 90 + 45) * 3:(80 * 90 + 45) * 3 + 3]))
        self.assertNotEqual(frames[0], frames[1])
        self.assertGreater(frames[1][0], 240); self.assertLess(frames[1][1], 15)


if __name__ == '__main__':
    unittest.main()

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
    def test_box_union_centering_preserves_actual_bottle_and_carton(self):
        size=[1448,1086]
        bottle=[244/1448,296/1086,799/1448,901/1086]
        union=[244/1448,140/1086,1305/1448,901/1086]
        with self.assertRaisesRegex(ValueError,'protected content'):
            export.geometry(size,[1440,1440],union,subject_box=bottle)
        g=export.geometry(size,[1440,1440],union,subject_box=bottle,center_protected_union=True)
        export.require_full_frame(g,size,media_kind='image')
        self.assertEqual([round(x) for x in g['subject_centering']['source_box_pixels']],[244,296,799,901])
        self.assertEqual([round(x) for x in g['subject_centering']['centering_box_pixels']],[244,140,1305,901])
        self.assertFalse(export.clipped_subject_edges(g['crop_box_pixels'],[244,140,1305,901]))
        from bottle_scale_qa import require_prominence
        require_prominence(size,bottle,g,{'revision':'bottle-scale-r1'})
        with self.assertRaisesRegex(ValueError,'protected content'):
            export.geometry(size,[1440,2560],union,subject_box=bottle,center_protected_union=True)

    def test_union_centering_rejects_reduced_union_and_crop_override(self):
        for kw in [{'allow_peripheral_crop':True},{'allow_subject_crop_advisory':True}]:
            with self.assertRaisesRegex(ValueError,'strict measured'):
                export.geometry([1448,1086],[1440,1440],[.1,.1,.9,.9],subject_box=[.2,.2,.5,.8],center_protected_union=True,**kw)
        with self.assertRaisesRegex(ValueError,'excludes measured'):
            export.geometry([1448,1086],[1440,1440],[.3,.1,.9,.9],subject_box=[.2,.2,.5,.8],center_protected_union=True)
        g=export.geometry([1448,1086],[1440,1440],[.15,.1,.85,.9],subject_box=[.2,.2,.5,.8],center_protected_union=True)
        with self.assertRaisesRegex(ValueError,'Invalid or clipped'):
            export.require_full_frame(g,[1448,1086],media_kind='video')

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

    def test_wide_crop_uses_existing_center_tolerance_when_exact_center_clips(self):
        # Actual first-wave bounds: exact-center widths yield heights 710/700,
        # clipping these 713/712px bottles. Both fit within the existing 1% rule.
        for pixels, expected in [([545,190,928,903], [0,180,1448,904]),
                                 ([421,179,982,891], [0,178,1428,892])]:
            with self.subTest(pixels=pixels):
                subject=[pixels[0]/1448,pixels[1]/1086,pixels[2]/1448,pixels[3]/1086]
                g=export.geometry([1448,1086],[2880,1440],subject,subject_box=subject)
                self.assertEqual(g['crop_box_pixels'],expected)
                for actual,measured in zip(g['subject_centering']['source_box_pixels'],pixels):
                    self.assertAlmostEqual(actual,measured)
                self.assertEqual(g['offset'],[0,0])
                self.assertEqual(g['subject_centering']['centering_mode'],'tolerance_fallback')
                self.assertAlmostEqual(g['subject_centering']['horizontal_actual'],.5,delta=.01)
                self.assertTrue(g['upscaled'])  # Larger export canvas is not native detail.
                export.require_full_frame(g,[1448,1086])

    def test_center_tolerance_cannot_rescue_off_center_or_too_tall_bottles(self):
        # First needs more than 1% horizontal drift at the only height that fits;
        # second is genuinely taller than any 2:1 crop of this source (835>724).
        for pixels in ([559,180,941,904], [545,90,928,925]):
            with self.subTest(pixels=pixels):
                subject=[pixels[0]/1448,pixels[1]/1086,pixels[2]/1448,pixels[3]/1086]
                with self.assertRaisesRegex(ValueError,'protected content'):
                    export.geometry([1448,1086],[2880,1440],subject,subject_box=subject)

    def test_center_tolerance_does_not_shrink_unwaived_protected_bounds(self):
        subject=[545/1448,190/1086,928/1448,903/1086]
        with self.assertRaisesRegex(ValueError,'protected content'):
            export.geometry([1448,1086],[2880,1440],[0,0,1,1],subject_box=subject)

    def test_center_tolerance_records_explicit_peripheral_crop(self):
        subject=[545/1448,190/1086,928/1448,903/1086]
        g=export.geometry([1448,1086],[2880,1440],[0,0,1,1],
                          subject_box=subject,allow_peripheral_crop=True)
        self.assertEqual(g['crop_box_pixels'],[0,180,1448,904])
        self.assertEqual(g['peripheral_crop']['original_arrangement_box'],[0,0,1,1])
        self.assertTrue(g['peripheral_crop']['arrangement_trimmed'])
        export.require_full_frame(g,[1448,1086])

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
        with self.assertRaisesRegex(ValueError,'cuts the complete product'):
            export.require_full_frame(g,[1448,1086])

    def test_allowed_peripheral_crop_keeps_bottle_centered_without_bars(self):
        g=export.geometry([1448,1086],[1440,2560],[.265,.25,.72,.818],
                          [.472,.5],subject_box=[637/1448,278/1086,821/1448,857/1086],
                          allow_peripheral_crop=True)
        self.assertEqual(g['crop_box_pixels'],[432,14,1026,1070])
        self.assertNotIn('centering_mode',g['subject_centering'])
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

    def test_box_centering_requires_authentication_at_build_and_execute(self):
        Image.new('RGB',(160,160),'blue').save(self.root/'source.png')
        kwargs={'profiles':['square'],'campaign_image_role':'studio_alt','center_protected_union':True,
                'subject_box':[.2,.2,.5,.8],'protected_box':[.15,.1,.85,.9]}
        with self.assertRaisesRegex(ValueError,'authenticated bottle-and-box'):
            export.build_plan(self.make_spec('source.png',**kwargs))
        binding=self.root/'binding.json';binding.write_text('{}')
        ref=self.root/'box.jpg';ref.write_bytes(b'authentic-source-fixture')
        chain={'role':'studio_alt','contract_path':str(self.root/'contract.json'),'contract':{'product_type':'perfume','product_inputs':[{'path':str(ref),'sha256':export.sha(ref),'model_input':True}], 'packaging_evidence':{'required':True,'role':'matching_closed_retail_box','independent_actual_box_and_bottle_review_required':True,'reference':{'path':str(ref),'sha256':export.sha(ref),'creator':'test','permitted_use':'research','source_url':'https://example.test/box'}}}}
        root_patch=patch.object(export,'ROOT',self.root);root_patch.start();self.addCleanup(root_patch.stop)
        with patch('image_request.verify_chain',return_value=chain):
            plan=export.build_plan(self.make_spec('source.png',generation_binding=str(binding),**kwargs))
            entry=plan['exports'][0]
            export.render(entry,self.root/'good.png')
            chain['contract']['packaging_evidence']['role']='matching_retail_box'
            export.render(entry,self.root/'supported-cylinder.png')
            chain['contract']['packaging_evidence']['role']='matching_reference_supported_split_cylinder_package'
            export.render(entry,self.root/'supported-split-cylinder.png')
            chain['contract']['packaging_evidence']['role']='matching_closed_retail_box'
            binding.write_text('{"changed":true}')
            with self.assertRaisesRegex(ValueError,'exact authenticated'):
                export.render(entry,self.root/'bad.png')
        binding.write_text('{}')
        for field,value in [('product_type','handbag'),('packaging_evidence',{'required':True})]:
            bad={**chain,'contract':{**chain['contract'],field:value}}
            with patch('image_request.verify_chain',return_value=bad):
                with self.assertRaisesRegex(ValueError,'authenticated bottle-and-box'):
                    export.render(entry,self.root/'bad.png')
        with patch('image_request.verify_chain',return_value={'role':'studio_alt','contract':{}}):
            with self.assertRaisesRegex(ValueError,'authenticated bottle-and-box'):
                export.render(entry,self.root/'bad.png')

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

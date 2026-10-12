# Historical immutable request fixtures deliberately use the legacy internal builder.
import copy
import json
from pathlib import Path
import sys
import tempfile
import unittest
from PIL import Image
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
import scent_card_extension as ext
import scent_card_variants as variants

class ExtensionTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory(); self.root=Path(self.tmp.name)
        self.source=self.root/'source.png';Image.new('RGB',(160,120),(45,67,89)).save(self.source)
        self.source_before=(self.source.read_bytes(),self.source.stat().st_mtime_ns)
        self.spec={'job':'job','variant':'context','source_asset_id':'hero-square','source_role':'hero',
                   'source':{'path':str(self.source),'sha256':ext.sha(self.source),'crop':[50,0,160,120],
                             'subject_box':[60,25,95,95],'protected_box':[55,20,99,110]},
                   'output_dir':str(self.root/'request'),'feedback_revision':'r48'}
        sp=self.root/'spec.json';sp.write_text(json.dumps(self.spec));self.request=ext._prepare(sp)
        self.raw=self.root/'raw.png';Image.new('RGB',(128,128),(100,80,60)).save(self.raw)
        self.receipt=ext.bind(self.request,self.raw,'image_gen','Test fixture attestation only; no model was invoked.')
    def tearDown(self):self.tmp.cleanup()
    def test_full_retained_crop_and_original_untouched(self):
        scene,e=ext.load_extension(self.receipt,self.source)
        self.assertEqual(scene.size,(120,120));self.assertEqual(scene.getpixel((109,119)),(45,67,89))
        self.assertEqual(scene.getpixel((110,119)),(100,80,60))
        self.assertEqual((self.source.read_bytes(),self.source.stat().st_mtime_ns),self.source_before)
        self.assertNotEqual(e['master_sha256'],e['card_scene_sha256'])
    def test_right_reframe_reuses_verified_parent_and_original_left_scenery(self):
        parent,e=ext.load_extension(self.receipt,self.source)
        original_request=self.request.read_bytes()
        path=ext.reframe(self.receipt,self.source,5,
                         {'blur_start_x':55,'blur_end_x':67,'content_left_x':70},self.root/'reframe')
        scene,evidence=ext.load_extension(path,self.source)
        self.assertEqual(evidence['source']['crop'],[45,0,160,120])
        expected=parent.copy();expected.paste(parent.crop((0,0,115,120)),(5,0))
        expected.paste(Image.open(self.source).convert('RGB').crop((45,0,160,120)),(0,0))
        self.assertEqual(scene.tobytes(),expected.tobytes())
        self.assertEqual(evidence['new_model_calls'],0)
        self.assertNotIn('request',evidence)
        self.assertEqual(self.request.read_bytes(),original_request)
        self.assertEqual((self.source.read_bytes(),self.source.stat().st_mtime_ns),self.source_before)

    def test_reframe_pixel_and_shift_tampering_and_unavailable_scenery_rejected(self):
        path=ext.reframe(self.receipt,self.source,5,
                         {'blur_start_x':55,'blur_end_x':67,'content_left_x':70},self.root/'reframe')
        receipt=json.loads(path.read_text());image=Path(receipt['scene']['path'])
        changed=Image.open(image);changed.putpixel((119,119),(1,2,3));changed.save(image)
        receipt['scene']['sha256']=ext.sha(image);path.write_text(json.dumps(receipt))
        with self.assertRaisesRegex(ValueError,'exact deterministic composite'):ext.load_extension(path,self.source)
        with self.assertRaisesRegex(ValueError,'left scenery'):
            ext.reframe(self.receipt,self.source,51,
                        {'blur_start_x':55,'blur_end_x':67,'content_left_x':70},self.root/'bad')
        self.assertFalse((self.root/'bad').exists())
    def test_reframe_rejects_nested_parent_and_changed_geometry_evidence(self):
        geometry={'blur_start_x':55,'blur_end_x':67,'content_left_x':70}
        path=ext.reframe(self.receipt,self.source,5,geometry,self.root/'reframe')
        with self.assertRaisesRegex(ValueError,'direct authenticated'):
            ext.reframe(path,self.source,0,geometry,self.root/'nested')
        self.assertFalse((self.root/'nested').exists())
        original=path.read_bytes()
        for mutate in (
            lambda r:r.update(right_shift_px=6),
            lambda r:r['card_geometry'].update(blur_start_x=40),
            lambda r:r.update(source_asset_id='other-photo'),
        ):
            with self.subTest(mutate=mutate):
                receipt=json.loads(original);mutate(receipt);path.write_text(json.dumps(receipt))
                with self.assertRaises(ValueError):ext.load_extension(path,self.source)
                path.write_bytes(original)
        parent_before=self.receipt.read_bytes()
        self.receipt.write_bytes(parent_before+b' ')
        with self.assertRaisesRegex(ValueError,'changed evidence'):ext.load_extension(path,self.source)
        self.receipt.write_bytes(parent_before)

    def test_reframe_never_clips_source_subject(self):
        parent,evidence=ext.load_extension(self.receipt,self.source)
        evidence=copy.deepcopy(evidence)
        evidence['source']['protected_box'][2]=149
        with self.assertRaisesRegex(ValueError,'clip the bottle'):
            ext._reframed_pixels(parent,evidence,self.source,50)
    def test_every_evidence_mutation_rejected(self):
        request=json.loads(self.request.read_text());receipt=json.loads(self.receipt.read_text())
        targets=[self.source,self.request,Path(receipt['raw_extension']['path']),Path(request['prompt_file']['path']),
                 Path(request['model_inputs'][0]['path']),Path(receipt['scene']['path'])]
        for target in targets:
            with self.subTest(target=target.name):
                old=target.read_bytes();target.write_bytes(old+b'tampered')
                with self.assertRaises((ValueError,OSError)):ext.load_extension(self.receipt,self.source)
                target.write_bytes(old)
    def test_forged_scene_rehash_still_rejected(self):
        receipt=json.loads(self.receipt.read_text());scene=Path(receipt['scene']['path'])
        im=Image.open(scene).convert('RGB');im.putpixel((115,10),(0,0,0));im.save(scene)
        receipt['scene']['sha256']=ext.sha(scene);self.receipt.write_text(json.dumps(receipt))
        with self.assertRaisesRegex(ValueError,'deterministic composite'):ext.load_extension(self.receipt,self.source)
    def test_receipt_source_binding_mutation_rejected(self):
        receipt=json.loads(self.receipt.read_text());receipt['source_asset_id']='other';self.receipt.write_text(json.dumps(receipt))
        with self.assertRaisesRegex(ValueError,'source_asset_id'):ext.load_extension(self.receipt,self.source)
    def test_missing_request_or_raw_hash_rejected(self):
        original=self.receipt.read_text()
        for field in ('request','raw_extension'):
            receipt=json.loads(original);receipt[field].pop('sha256');self.receipt.write_text(json.dumps(receipt))
            with self.assertRaisesRegex(ValueError,'exact hash'):ext.load_extension(self.receipt,self.source)
        self.receipt.write_text(original)
    def test_optional_card_geometry_is_bound_and_tamper_rejected(self):
        spec=copy.deepcopy(self.spec)
        spec['output_dir']=str(self.root/'geometry-request')
        spec['card_geometry']={'blur_start_x':55,'blur_end_x':67,'content_left_x':70}
        sp=self.root/'geometry-spec.json';sp.write_text(json.dumps(spec))
        request=ext._prepare(sp)
        receipt=ext.bind(request,self.raw,'image_gen','Test fixture attestation only; no model was invoked.')
        _,e=ext.load_extension(receipt,self.source)
        self.assertEqual(e['card_geometry'],spec['card_geometry'])
        data=json.loads(receipt.read_text());data['card_geometry']['blur_start_x']=56
        receipt.write_text(json.dumps(data))
        with self.assertRaisesRegex(ValueError,'card_geometry'):ext.load_extension(receipt,self.source)

    def test_invalid_card_geometry_stops_before_creating_request(self):
        for geometry in ({'blur_start_x':49,'blur_end_x':67,'content_left_x':70},
                         {'blur_start_x':55,'blur_end_x':70,'content_left_x':70},
                         {'blur_start_x':55,'blur_end_x':67,'content_left_x':120},
                         {'blur_start_x':55.0,'blur_end_x':67,'content_left_x':70}):
            with self.subTest(geometry=geometry):
                spec=copy.deepcopy(self.spec);spec['output_dir']=str(self.root/'invalid-geometry')
                spec['card_geometry']=geometry
                sp=self.root/'invalid-geometry-spec.json';sp.write_text(json.dumps(spec))
                with self.assertRaisesRegex(ValueError,'Card geometry'):ext._prepare(sp)
                self.assertFalse((self.root/'invalid-geometry').exists())
    def test_non_square_generation_not_stretched(self):
        self.receipt.unlink();(self.receipt.parent/'card-scene.png').unlink()
        Image.new('RGB',(128,64)).save(self.raw)
        with self.assertRaisesRegex(ValueError,'square'):ext.bind(self.request,self.raw,'image_gen','Test fixture only; no actual model request.')
    def test_two_variants_real_renderer_and_later_failure_preflight(self):
        from unittest.mock import patch
        fixtures=json.loads((Path(__file__).parent/'fixtures/responsive-scent-cards.json').read_text())
        note_spec=copy.deepcopy(fixtures[0])
        icon=self.root/'icon.png';Image.new('RGBA',(32,32),'green').save(icon)
        logo=self.root/'logo.png';Image.new('RGBA',(64,32),'black').save(logo)
        for group in note_spec['layers']:
            for note in group['notes']:note['png']=str(icon)
        notes=self.root/'notes.json';notes.write_text(json.dumps(note_spec))
        spec2=copy.deepcopy(self.spec);spec2.update(variant='studio',source_asset_id='studio-square',source_role='studio',output_dir=str(self.root/'second-request'))
        path2=self.root/'second-spec.json';path2.write_text(json.dumps(spec2))
        request2=ext._prepare(path2);receipt2=ext.bind(request2,self.raw,'image_gen','Test fixture only; no model was invoked.')
        manifest={'revision':variants.REVISION,'design':variants.DESIGN,'job':'job','variants':[]}
        for index,(variant,source_id,role,receipt) in enumerate([('context','hero-square','hero',self.receipt),('studio','studio-square','studio',receipt2)]):
            manifest['variants'].append({'variant':variant,'asset_id':'notes-'+variant,'format_family':'family-'+variant,
                'source_asset_id':source_id,'source_photo_role':role,'master_sha256':ext.sha(self.source),
                'source_path':str(self.source),'extension_receipt':str(receipt),'extension_receipt_sha256':ext.sha(receipt)})
        mp=self.root/'manifest.json';mp.write_text(json.dumps(manifest))
        base={'notes_spec':str(notes),'logo':str(logo),'subtitle':note_spec['subtitle'],'identity_name':note_spec['title'],'context':{}}
        bp=self.root/'base.json';bp.write_text(json.dumps(base))
        with patch('compose_image_set.photo_provenance',return_value={'mode':'test_fixture'}):
            out=variants.compose_variants(mp,bp,self.root/'rendered')
        for variant in ('context','studio'):
            records=json.loads((out/variant/'notes-layouts.json').read_text())
            self.assertEqual(len(records),1);self.assertEqual(records[0]['profile'],'square')
            self.assertEqual(records[0]['layout_version'],'square-blur-r1')
            self.assertTrue(Path(records[0]['path']).is_file())
        # A later variant with changed source evidence must stop before the family directory exists.
        manifest['variants'][1]['extension_receipt_sha256']='0'*64;mp.write_text(json.dumps(manifest))
        with patch('compose_image_set.photo_provenance',return_value={'mode':'test_fixture'}):
            with self.assertRaises(ValueError):variants.compose_variants(mp,bp,self.root/'must-not-exist')
        self.assertFalse((self.root/'must-not-exist').exists())

    def test_dynamic_four_unique_sources(self):
        item={'variant':'v0','asset_id':'a0','format_family':'f0','source_asset_id':'s0','source_photo_role':'extra',
              'master_sha256':'a'*64,'source_path':'photo.png','extension_receipt':'receipt.json','extension_receipt_sha256':'b'*64}
        data={'revision':variants.REVISION,'design':variants.DESIGN,'job':'job','variants':[
            {**item,**{k:k+str(i) for k in ('variant','asset_id','format_family','source_asset_id')}} for i in range(4)]}
        p=self.root/'manifest.json';p.write_text(json.dumps(data));self.assertEqual(len(variants.load_manifest(p)['variants']),4)
        for field in ('variant','asset_id','format_family','source_asset_id'):
            bad=copy.deepcopy(data);bad['variants'][3][field]=bad['variants'][0][field];p.write_text(json.dumps(bad))
            with self.assertRaisesRegex(ValueError,'duplicate'):variants.load_manifest(p)
        bad=copy.deepcopy(data);bad['variants'][0]['variant']='../escape';p.write_text(json.dumps(bad))
        with self.assertRaises(ValueError):variants.load_manifest(p)

if __name__=='__main__':unittest.main()

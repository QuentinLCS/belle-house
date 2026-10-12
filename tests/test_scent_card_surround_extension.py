# Historical immutable request fixtures deliberately use the legacy internal builder.
import json
from pathlib import Path
import sys
import tempfile
import unittest
from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import scent_card_surround_extension as ext


class SurroundExtensionTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.source = self.root / 'source.png'
        im = Image.new('RGB', (160, 120), (45, 67, 89))
        im.putpixel((159, 119), (250, 10, 20))
        im.save(self.source)
        self.before = self.source.read_bytes()
        self.spec = {'job': 'job', 'variant': 'studio', 'source_asset_id': 'studio-square',
                     'source_role': 'studio', 'source': {'path': str(self.source),
                     'sha256': ext.sha(self.source), 'subject_box': [40, 20, 130, 100],
                     'protected_box': [30, 15, 140, 115]},
                     'output_dir': str(self.root / 'request'), 'feedback_revision': 56}
        self.raw = self.root / 'raw.png'
        Image.new('RGB', (128, 128), (100, 80, 60)).save(self.raw)

    def make(self):
        specpath = self.root / 'spec.json'
        specpath.write_text(json.dumps(self.spec))
        request = ext._prepare(specpath)
        receipt = ext.bind(request, self.raw, 'fixture',
                           'Test fixture operator attestation; no model invoked.')
        return request, receipt

    def test_downward_original_exact_and_input_is_original_bytes(self):
        request, receipt = self.make()
        scene, e = ext.load_extension(receipt, self.source)
        self.assertEqual(scene.size, (160, 160))
        self.assertEqual(scene.crop((0, 0, 160, 120)).tobytes(), Image.open(self.source).tobytes())
        self.assertEqual(scene.getpixel((159, 119)), (250, 10, 20))
        self.assertEqual(scene.getpixel((159, 120)), (100, 80, 60))
        self.assertEqual(self.source.read_bytes(), self.before)
        data = json.loads(request.read_text())
        self.assertEqual(Path(data['model_inputs'][0]['path']).read_bytes(), self.before)
        self.assertEqual(e['native_subject_box'], [40, 20, 130, 100])

    def test_larger_centered_canvas_offsets_bound_boxes_without_upscale(self):
        self.spec.update(canvas_size=[240, 240], placement=[40, 30])
        _, receipt = self.make()
        scene, e = ext.load_extension(receipt, self.source)
        self.assertEqual(scene.crop((40, 30, 200, 150)).tobytes(), Image.open(self.source).tobytes())
        self.assertEqual(e['native_protected_box'], [70, 45, 180, 145])

    def test_invalid_geometry_and_support_fail_before_request_creation(self):
        for edit in ({'placement': [1, 0]}, {'canvas_size': [150, 150]},
                     {'canvas_size': [160, 161]}, {'placement': [0.0, 0]}):
            with self.subTest(edit=edit):
                spec = {**self.spec, **edit}
                sp = self.root / 'bad.json'; sp.write_text(json.dumps(spec))
                with self.assertRaises(ValueError): ext._prepare(sp)
                self.assertFalse((self.root / 'request').exists())

    def test_changed_bound_assets_and_receipt_geometry_rejected(self):
        request, receipt = self.make()
        req = json.loads(request.read_text()); rec = json.loads(receipt.read_text())
        targets = [self.source, request, Path(req['model_inputs'][0]['path']),
                   Path(req['prompt_file']['path']), Path(rec['raw_extension']['path']),
                   Path(rec['scene']['path'])]
        for target in targets:
            original = target.read_bytes()
            target.write_bytes(original + b'changed')
            with self.assertRaises(ValueError): ext.load_extension(receipt, self.source)
            target.write_bytes(original)
        rec['placement'] = [0, 1]; receipt.write_text(json.dumps(rec))
        with self.assertRaisesRegex(ValueError, 'placement'):
            ext.load_extension(receipt, self.source)

    def test_rehashed_forged_scene_still_fails_composite_proof(self):
        _, receipt = self.make(); rec = json.loads(receipt.read_text())
        path = Path(rec['scene']['path']); im = Image.open(path)
        im.putpixel((150, 150), (0, 0, 0)); im.save(path)
        rec['scene']['sha256'] = ext.sha(path); receipt.write_text(json.dumps(rec))
        with self.assertRaisesRegex(ValueError, 'deterministic composite'):
            ext.load_extension(receipt, self.source)

    def test_non_square_raw_rejected_without_binding(self):
        sp = self.root / 'spec.json'; sp.write_text(json.dumps(self.spec))
        request = ext._prepare(sp)
        Image.new('RGB', (128, 127)).save(self.raw)
        with self.assertRaisesRegex(ValueError, 'square'):
            ext.bind(request, self.raw, 'fixture', 'Fixture attestation with no model invoked.')
        self.assertFalse((request.parent / 'card-scene.png').exists())


if __name__ == '__main__':
    unittest.main()

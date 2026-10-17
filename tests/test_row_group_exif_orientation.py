"""automatic-input-copies-r2 row groups read EXIF orientation 0 (out of range, 'unspecified') as native.

The real Bvlgari Serpenti Viper 362421 official PNGs carry orientation 0, which Pillow and viewers never transform.
Only r2 row groups accept it, through probe, render and replay alike; 2-8 and other values stay refused, and r1,
manual sheets and every other route keep refusing anything but absent or 1. Originals are only read."""
import hashlib, json, sys, tempfile, unittest
from pathlib import Path
from unittest.mock import patch
from PIL import Image
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import image_request as request
import input_sheets as sheets
import tests.test_row_product_group as rows  # module import: its TestCases are not re-collected here
import tests.test_automatic_input_copies as r1auto

ROOT = Path(__file__).resolve().parents[1]


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def tagged(orientation, first_untagged=3):
    """rows.picture with EXIF orientation on originals from seed first_untagged on, like the real Bvlgari pair
    (first member untagged, second member tagged)."""
    def picture(path, size, seed):
        exif = Image.Exif()
        exif[0x0112] = orientation
        image = Image.new('RGB', size, (seed * 37 % 255, seed * 91 % 255, 120))
        image.save(path, **({'exif': exif.tobytes()} if seed >= first_untagged else {}))
        return sha(path)
    return picture


def orientations(d, root):
    out = []
    for x in d['product_inputs']:
        with Image.open(root / x['path']) as im:
            out.append(im.getexif().get(0x0112))
    return out


class RowGroupOrientationZero(unittest.TestCase):
    def preparation(self, orientation):
        with patch.object(rows, 'picture', tagged(orientation)):
            return rows.Preparation.project(self, sheets.AUTO_ROW_REVISION)

    def test_real_prepare_accepts_orientation_zero_and_replays_without_touching_originals(self):
        root, path, d = self.preparation(0)
        self.assertEqual(orientations(d, root), [None] * 3 + [0] * 3)
        before = {x['path']: (root / x['path']).read_bytes() for x in d['product_inputs']}
        record = request.prepare(path, root=root, reference_run='run-1')
        body = json.loads(Path(record).read_text()) if not isinstance(record, dict) else record
        self.assertEqual(body['input_sheets']['revision'], sheets.AUTO_ROW_REVISION)
        self.assertLessEqual(len(body['model_inputs']), sheets.MAX_INPUTS)
        self.assertEqual(request._strict_verify_request(record, root)[0]['request_id'], body['request_id'])
        self.assertEqual({p: (root / p).read_bytes() for p in before}, before)  # originals unchanged, tag kept
        derived = root / body['contract']['path']
        marked = json.loads(derived.read_text())
        got = sheets.model_inputs(marked, derived, root)  # independent read-only replay
        self.assertEqual(sorted(t['sha256'] for x in got for t in x['tiles']), sorted(x['sha256'] for x in d['product_inputs']))
        manifest = json.loads((derived.parent / marked['input_sheets']['manifest']['path']).read_text())
        for sheet in manifest['sheets']:  # every tile is the original's stored pixels, never transposed
            with Image.open(derived.parent / Path(marked['input_sheets']['manifest']['path']).parent / sheet['path']) as canvas:
                canvas = canvas.convert('RGBA')
                for t in sheet['tiles']:
                    with Image.open(root / d['product_inputs'][t['original']]['path']) as original:
                        self.assertEqual(canvas.crop(tuple(t['box'])).tobytes(), original.convert('RGBA').tobytes())

    def test_genuine_rotations_mirrors_and_unknown_values_stay_refused_for_r2(self):
        for value in (2, 3, 4, 5, 6, 7, 8, 9, 255):
            with self.subTest(orientation=value):
                root, path, _ = self.preparation(value)
                with self.assertRaisesRegex(ValueError, 'EXIF orientation would rotate'):
                    request.prepare(path, root=root, reference_run='run-1')
                self.assertFalse(list(root.rglob('request.json')))
                self.assertFalse((path.parent / 'input-auto').exists())
                self.assertFalse(list(path.parent.glob('*.automatic-input-copies-r2-*.json')))

    def test_replay_also_reads_zero_only_under_r2(self):
        with patch.object(rows, 'picture', tagged(0)):
            root, path, d = rows.AutomaticRowInputs.project(self)
        rows.write_policy(root, sheets.AUTO_ROW_REVISION)
        derived, created = sheets.auto_contract(path, root)
        self.assertEqual(len(created), 2)
        marked = json.loads(derived.read_text())
        sheets.model_inputs(marked, derived, root)
        self.assertEqual(sheets.auto_contract(path, root), (derived, []))  # verified reuse replays the same way
        with patch.object(sheets, '_unspecified_ok', return_value={}):  # without the r2 reading, replay refuses
            with self.assertRaisesRegex(ValueError, 'EXIF orientation would rotate'):
                sheets.model_inputs(marked, derived, root)

    def test_r1_grouped_and_every_default_decoder_still_refuse_zero(self):
        td = tempfile.TemporaryDirectory(); self.addCleanup(td.cleanup)
        root = Path(td.name).resolve()
        exif = Image.Exif()
        exif[0x0112] = 0
        path, _ = r1auto.normalized_group(root, r1auto.FIVE, exif=exif.tobytes())
        r1auto.policy(root)
        with self.assertRaisesRegex(ValueError, 'EXIF orientation'):
            sheets.stage_auto(path, root, root / 'auto-out')
        self.assertFalse((root / 'auto-out').exists())
        for value, ok in ((0, True), (1, True), (6, False), (9, False)):
            image = root / f'o{value}.png'
            e = Image.Exif(); e[0x0112] = value
            Image.new('RGB', (8, 6), (1, 2, 3)).save(image, exif=e.tobytes())
            digest = sha(image)
            calls = {'_probe': lambda **k: sheets._probe(image, digest, **k),
                     '_decode': lambda **k: sheets._decode(image, digest, **k),
                     '_native': lambda **k: sheets._native(image, digest, **k),
                     '_normalized_copy': lambda **k: sheets._normalized_copy(image, digest, 256, sheets.srgb_profile(), {}, **k)}
            for name, call in calls.items():
                with self.subTest(decoder=name, orientation=value):
                    if value == 1:
                        call(); call(unspecified_ok=True)
                        continue
                    with self.assertRaisesRegex(ValueError, 'EXIF orientation would rotate'):
                        call()  # r1, copies, normalized, manual sheets and carousels: unchanged
                    if ok:
                        call(unspecified_ok=True)
                    else:
                        with self.assertRaisesRegex(ValueError, 'EXIF orientation would rotate'):
                            call(unspecified_ok=True)
        self.assertEqual(sheets._unspecified_ok(sheets.AUTO_REVISION), {})
        self.assertEqual(sheets._unspecified_ok(sheets.AUTO_ROW_REVISION), {'unspecified_ok': True})

    @unittest.skipUnless(rows.PROPOSAL.is_file(), 'Bvlgari intake proposal not present')
    def test_real_bvlgari_originals_probe_and_render_under_r2_read_only(self):
        proposal = json.loads(rows.PROPOSAL.read_text())
        refs = [r for m in proposal['members'] for r in m['identity']['references']]
        if any(not (ROOT / r['path']).is_file() for r in refs):
            self.skipTest('Bvlgari originals not present')
        before = {r['path']: sha(ROOT / r['path']) for r in refs}
        tagged_zero = 0
        for r in refs:
            path = ROOT / r['path']
            self.assertEqual(before[r['path']], r['sha256'])
            with Image.open(path) as im:
                value = im.getexif().get(0x0112)
            self.assertIn(value, (None, 0))
            if value == 0:
                tagged_zero += 1
                with self.assertRaisesRegex(ValueError, 'EXIF orientation would rotate'):
                    sheets._probe(path, r['sha256'])  # historical reading unchanged
            sheets._probe(path, r['sha256'], unspecified_ok=True)
            sheets._decode(path, r['sha256'], unspecified_ok=True)[2].close()
        self.assertEqual(tagged_zero, 3)  # Serpenti Viper 362421
        self.assertEqual({r['path']: sha(ROOT / r['path']) for r in refs}, before)


if __name__ == '__main__':
    unittest.main()

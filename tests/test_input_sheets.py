"""Authentic input sheets (AGENTS r120 exception to r118): marked grouped bag/jewellery roles only."""
import hashlib, json, sys, tempfile, unittest
from pathlib import Path
from unittest.mock import patch
from PIL import Image
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import image_request as request
import input_sheets as sheets
import primary_object_generation as gen
import request_verification_memo as memo
import variant_group as vg
from tests.test_reference_adaptation import without
from tests.test_variant_group import FRAMING, LIMITS, NAME, contract, inputs

BACKGROUND = tuple(sheets.LAYOUT['background'])
GUIDE = ({'path': 'guide.png', 'sha256': 'c' * 64, 'use': 'composition_guide_only', 'identity_authority': False},
         '', {'revision': gen.GUIDE_REVISION})


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def translucent():
    """5x3 RGBA original; alpha 0 keeps nonzero colour, so a masked or premultiplied paste would show."""
    im = Image.new('RGBA', (5, 3))
    im.putdata([(10 * i, 200 - 9 * i, 33, 17 * i) for i in range(15)])
    return im


class InputSheetTests(unittest.TestCase):
    def staged(self, role='hero'):
        """Nine variants (eleven originals, one translucent and odd-sized) staged in a fresh project."""
        td = tempfile.TemporaryDirectory()
        self.addCleanup(td.cleanup)
        root = Path(td.name)
        d = contract(root, 9, role)
        entry = d['product_inputs'][4]
        translucent().save(root / entry['path'])
        for ref in (r for v in d['variant_group']['variants'] for r in v['identity']['references']):
            if ref['path'] == entry['path']:
                ref['sha256'] = sha(root / entry['path'])
        entry['sha256'] = sha(root / entry['path'])
        path = root / 'contract.json'
        path.write_text(json.dumps(d))
        d['input_sheets'] = sheets.stage(path, root)
        path.write_text(json.dumps(d))
        return root, path, d, (path.parent / d['input_sheets']['manifest']['path']).resolve()

    def repin(self, d, manifest, edit):
        data = json.loads(manifest.read_text())
        edit(data)
        manifest.write_text(json.dumps(data))
        d['input_sheets']['manifest']['sha256'] = sha(manifest)

    def test_sheets_copy_every_original_natively_with_alpha_and_neutral_margins(self):
        root, path, d, manifest = self.staged()
        m = json.loads(manifest.read_text())
        self.assertEqual([o['sha256'] for o in m['originals']], [x['sha256'] for x in d['product_inputs']])
        self.assertEqual([[t['original'] for t in s['tiles']] for s in m['sheets']],
                         [[0, 1, 2, 3], [4, 5, 6, 7], [8, 9, 10]])  # stable, complete, no duplicates
        for s in m['sheets']:
            with Image.open(manifest.parent / s['path']) as im:
                im.load()
                self.assertEqual((im.format, im.mode, list(im.size), sha(manifest.parent / s['path'])),
                                 ('PNG', 'RGBA', s['size'], s['sha256']))
                blank = im.copy()
                for t in s['tiles']:
                    with Image.open(root / m['originals'][t['original']]['path']) as src:
                        self.assertEqual(im.crop(t['box']).tobytes(), src.convert('RGBA').tobytes())
                    blank.paste(BACKGROUND, t['box'])
                self.assertEqual(set(blank.getdata()), {BACKGROUND})
        with Image.open(manifest.parent / 'sheet-2.png') as im:
            x, y = m['sheets'][1]['tiles'][0]['box'][:2]
            self.assertEqual(im.getpixel((x, y)), (0, 200, 33, 0))  # alpha 0 colour survives exactly
        got = sheets.model_inputs(d, path, root)
        self.assertEqual([x['sha256'] for x in got], [s['sha256'] for s in m['sheets']])
        with self.assertRaisesRegex(ValueError, 'immutable'):
            sheets.stage(path, root)

    def test_tampered_sheet_rectangle_source_or_omitted_original_is_rejected(self):
        def pixel(root, d, manifest):
            sheet = manifest.parent / 'sheet-2.png'
            with Image.open(sheet) as im:
                im = im.copy()
            x, y = json.loads(manifest.read_text())['sheets'][1]['tiles'][0]['box'][:2]
            im.putpixel((x, y), (0, 200, 33, 255))  # same colour, alpha changed
            im.save(sheet)
            self.repin(d, manifest, lambda m: m['sheets'][1].update(sha256=sha(sheet)))
        cases = (
            (pixel, 'pixels differ'),
            (lambda root, d, manifest: self.repin(d, manifest, lambda m: m['sheets'][0]['tiles'][1]['box'].__setitem__(0, 33)), 'manifest differs'),
            (lambda root, d, manifest: self.repin(d, manifest, lambda m: m['sheets'][2]['tiles'].pop()), 'manifest differs'),
            (lambda root, d, manifest: self.repin(d, manifest, lambda m: m['originals'][3].update(sha256='0' * 64)), 'manifest differs'),
            (lambda root, d, manifest: manifest.write_text(manifest.read_text() + ' '), 'manifest bytes changed'),
            (lambda root, d, manifest: Image.new('RGB', (8, 8), 'red').save(root / 'v3-0.png'), 'original bytes changed'),
            (lambda root, d, manifest: (manifest.parent / 'sheet-3.png').unlink(), 'sheet 3 missing'),
        )
        for mutate, message in cases:
            root, path, d, manifest = self.staged()
            mutate(root, d, manifest)
            with self.subTest(message=message), self.assertRaisesRegex(ValueError, message):
                sheets.model_inputs(d, path, root)

    def test_request_sends_three_sheets_then_creative_then_guide_and_compact_tile_prompt(self):
        for role in ('hero', 'studio_alt'):
            with self.subTest(role=role):
                root, path, d, _ = self.staged(role)
                body, _, request_id, _ = self.compile(root, path, d)
                self.assertEqual([(x['index'], x['use']) for x in body['model_inputs']],
                                 [(1, 'identity_material_only'), (2, 'identity_material_only'), (3, 'identity_material_only'),
                                  (4, 'creative_style_only'), (5, 'composition_guide_only')])
                sheets.require_count(body['model_inputs'])
                self.assertEqual(body['input_sheets'], d['input_sheets'])
                old, _, old_id, _ = self.compile(root, path, without(d, 'input_sheets'))
                self.assertEqual((len(old['model_inputs']), 'input_sheets' in old), (13, False))
                self.assertNotEqual(old_id, request_id)
                with self.assertRaisesRegex(ValueError, '13 model inputs exceed the image tool limit of 5; never drop'):
                    sheets.require_count(old['model_inputs'])
                lines = gen.prompt({**d, **LIMITS}, NAME, body['model_inputs'], FRAMING).splitlines()
                self.assertIn(sheets.SHOW.format(9, '1.1,1.2|1.3|1.4|2.1|2.2|2.3|2.4|3.1|3.2,3.3'), lines)
                self.assertIn("intact every variant's bag body", lines[0])
                self.assertIn('originals 1,2,3 alone govern identity', lines[1])
                self.assertLessEqual(len(' '.join(lines).split()), 150)

    def compile(self, root, path, d):
        """build_request with contract validation and prompt text stubbed; sheets and identities run for real."""
        path.write_text(json.dumps(d))
        with patch.object(request.direction, 'validate_scene_contract_r3', return_value=d), \
                patch.object(request, 'compile_prompt', return_value='staging'), \
                patch('drive_reference_review.validate', return_value=[]), \
                patch('generation_framing.validate', return_value=GUIDE), \
                patch('primary_object_generation.prompt', return_value='compiled'), \
                patch('primary_object_generation.validate_contract'):
            return request.build_request(path, root)

    def test_focus_roles_unmarked_prompts_and_memo_stay_unchanged(self):
        root, path, d, _ = self.staged()
        plain = without(d, 'input_sheets')
        focus = {**plain, 'role': 'studio', 'product_inputs': d['product_inputs'][:2]}  # focus variant v1 only
        self.assertIsNone(sheets.clause(focus, inputs(focus)))
        self.assertEqual(gen.prompt(focus, NAME, inputs(focus), FRAMING),
                         gen.prompt(without(focus, 'variant_group'), NAME, inputs(focus), FRAMING))
        with self.assertRaisesRegex(ValueError, 'grouped bag/jewellery roles'):
            sheets.model_inputs({**focus, 'input_sheets': d['input_sheets']}, path, root)
        self.assertIn(vg.clause(plain, inputs(plain)) + '\n', gen.prompt(plain, NAME, inputs(plain), FRAMING))
        record = root / 'request.json'
        record.write_text(json.dumps({'schema': request.REQUEST_SCHEMA, 'input_sheets': d['input_sheets']}))
        with self.assertRaisesRegex(ValueError, 'Uncacheable'):  # marked replay never memoizes; strict and read-only
            memo.dependencies(record, root, request.__file__)

    def test_unbound_preflight_rejects_more_than_five_inputs_and_bound_history_is_exempt(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            folder = root / 'requests' / 'img-x'
            folder.mkdir(parents=True)
            record = folder / 'request.json'
            record.write_text('{}')
            r = {'request_id': 'img-x', 'job': 'j', 'role': 'hero', 'contract': {'path': 'contract.json'},
                 'model_inputs': [{'index': i + 1} for i in range(6)]}
            with patch.object(request, 'verify_request', return_value=(r, {})), \
                    patch('studio_set.required', return_value=False):
                with self.assertRaisesRegex(ValueError, '6 model inputs exceed'):
                    request.preflight(record, root)
                (folder / 'binding.json').write_text('{}')
                with patch.object(request, 'verify_chain', return_value={'request_id': 'img-x', 'request_sha256': sha(record)}), \
                        patch('photo_set.require_next_run_contract'), \
                        patch.object(request, 'validate_new_direct_profile'), \
                        patch('packaging_arrangement.requested', return_value=False), \
                        patch('generation_framing.validate'), patch('drive_reference_review.validate'):
                    self.assertEqual(request.preflight(record, root)['status'], 'ready')

    def test_partition_never_mixes_icc_profiles_and_balances_within_three_sheets(self):
        a, b = b'icc-a', b'icc-b'
        cases = (([a] * 10, [4, 3, 3]),  # NIKI: one profile keeps the historical split
                 ([a] * 3 + [b] * 3, [3, 3]),  # Hobo: the old 2/2/2 split put a and b on sheet 2
                 ([None, None, a, None], [2, 1, 1]),  # bucket: untagged, official ICC, untagged
                 ([None] * 5, [2, 2, 1]))  # LOVE
        for profiles, sizes in cases:
            with self.subTest(sizes=sizes):
                chunks = sheets._partition(profiles)
                self.assertEqual(sum(chunks, []), list(range(len(profiles))))  # complete, ordered, no duplicates
                self.assertEqual([len(c) for c in chunks], sizes)
                self.assertTrue(all(len({profiles[i] for i in c}) == 1 for c in chunks))
        with self.assertRaisesRegex(ValueError, '4 contiguous colour-profile runs exceed 3 sheets'):
            sheets._partition([a, b, a, b, b])


if __name__ == '__main__':
    unittest.main()

"""Single-identity authentic input sheets (authentic-input-sheets-identity-r1): one existing jewelry or
handbag identity whose required originals alone exceed the image tool limit. Grouped r1 behaviour is
covered unchanged by tests/test_input_sheets.py and tests/test_variant_group.py."""
import hashlib, json, sys, tempfile, unittest
from pathlib import Path
from unittest.mock import patch
from PIL import Image
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import image_request as request
import input_sheets as sheets
import primary_object_generation as gen
import variant_group as vg
from tests.test_reference_adaptation import without
from tests.test_variant_group import FRAMING, NAME, contract, identity

BACKGROUND = tuple(sheets.LAYOUT['background'])
GUIDE = ({'path': 'guide.png', 'sha256': 'c' * 64, 'use': 'composition_guide_only', 'identity_authority': False},
         '', {'revision': gen.GUIDE_REVISION})
LIMITS = {'source_constraints': [' '.join(['authentic'] * 25)], 'creative_adaptation_revision': gen.ADAPTATION}


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def translucent():
    """5x3 RGBA original; alpha 0 keeps nonzero colour, so a masked or premultiplied paste would show."""
    im = Image.new('RGBA', (5, 3))
    im.putdata([(10 * i, 200 - 9 * i, 33, 17 * i) for i in range(15)])
    return im


def earrings(ids):
    part = {'included': True, 'reference_ids': [ids[0]], 'observation': 'observed in the official pair original'}
    return {'revision': 'jewelry-earrings-r1', 'kind': 'earrings', 'kind_reference_ids': [ids[0]],
            'components': {c: dict(part) for c in ('body', 'post', 'clasp', 'drop')},
            'pair': {'count': 2, 'symmetry': 'matched', 'reference_ids': [ids[0]],
                     'observation': 'official pair view shows two matching earrings'}}


def single(root, kind='jewelry', count=5, role='hero', profiles=None, translucent_at=None):
    """One existing identity (no variant_group) with `count` distinct originals, all direct product_inputs."""
    root = Path(root)
    d = without(contract(root, 2, role, kind), 'variant_group')
    key, views = vg.KEYS[kind]
    ident = identity(root, kind, 1)
    template, refs = ident['references'][0], []
    for i in range(count):
        name, icc = f'o{i}.png', profiles[i] if profiles else None
        if i == translucent_at:
            translucent().save(root / name)
        else:
            Image.new('RGB', (8 + i % 3, 7 + i), (i * 40, 90, 200 - i * 30)).save(root / name, **({'icc_profile': icc} if icc else {}))
        refs.append({**template, 'path': name, 'sha256': sha(root / name), 'id': f'official-{i}'})
    ident['references'] = refs
    for fact in ident['identity'].values():
        fact['reference_ids'] = [r['id'] for r in refs]
    if kind == 'jewelry':
        ident['jewelry_configuration'] = earrings([r['id'] for r in refs])
    d[key], d[views] = ident, ['front']
    d['product_inputs'] = [{'path': r['path'], 'sha256': r['sha256'], 'model_input': True, 'use': 'identity_material_only'}
                           for r in refs]
    path = root / 'contract.json'
    path.write_text(json.dumps(d))
    return path, d


class SingleIdentitySheetTests(unittest.TestCase):
    def project(self):
        td = tempfile.TemporaryDirectory()
        self.addCleanup(td.cleanup)
        return Path(td.name)

    def staged(self, kind='jewelry', count=5, role='hero', profiles=None, translucent_at=None):
        root = self.project()
        path, d = single(root, kind, count, role, profiles, translucent_at)
        d['input_sheets'] = sheets.stage(path, root, identity=True)
        path.write_text(json.dumps(d))
        return root, path, d, (path.parent / d['input_sheets']['manifest']['path']).resolve()

    def repin(self, d, path, manifest, edit):
        data = json.loads(manifest.read_text())
        edit(data)
        manifest.write_text(json.dumps(data))
        d['input_sheets']['manifest']['sha256'] = sha(manifest)
        path.write_text(json.dumps(d))

    def compile(self, root, path, d):
        """build_request with contract/drive/framing validation and prompt text stubbed; sheets run for real."""
        path.write_text(json.dumps(d))
        with patch.object(request.direction, 'validate_scene_contract_r3', return_value=d), \
                patch.object(request, 'compile_prompt', return_value='staging'), \
                patch('drive_reference_review.validate', return_value=[]), \
                patch('generation_framing.validate', return_value=GUIDE), \
                patch('primary_object_generation.prompt', return_value='compiled'), \
                patch('primary_object_generation.validate_contract'):
            return request.build_request(path, root)

    def assert_native(self, root, manifest, m):
        for s in m['sheets']:
            with Image.open(manifest.parent / s['path']) as im:
                im.load()
                self.assertEqual((im.format, im.mode, list(im.size), sha(manifest.parent / s['path'])),
                                 ('PNG', 'RGBA', s['size'], s['sha256']))
                blank = im.copy()
                for t in s['tiles']:
                    original = m['originals'][t['original']]
                    with Image.open(root / original['path']) as src:
                        self.assertEqual(list(src.size), original['size'])
                        self.assertEqual(im.crop(t['box']).tobytes(), src.convert('RGBA').tobytes())
                        self.assertEqual(im.info.get('icc_profile'), src.info.get('icc_profile'))
                    blank.paste(BACKGROUND, t['box'])
                self.assertEqual(set(blank.getdata()), {BACKGROUND})

    def test_jewelry_identity_packs_all_references_natively_in_order(self):
        root, path, d, manifest = self.staged(translucent_at=2)
        m = json.loads(manifest.read_text())
        refs = d['jewelry_identity']['references']
        self.assertEqual(d['input_sheets']['revision'], sheets.IDENTITY_REVISION)
        self.assertEqual(set(m), {'schema', 'revision', 'job', 'role', 'identity_field', 'identity_sha256',
                                  'layout', 'originals', 'sheets'})
        self.assertEqual((m['revision'], m['identity_field']), (sheets.IDENTITY_REVISION, 'jewelry_identity'))
        self.assertEqual(m['identity_sha256'], sheets._canonical_sha(d['jewelry_identity']))
        self.assertEqual([o['sha256'] for o in m['originals']], [r['sha256'] for r in refs])
        self.assertEqual([o['sha256'] for o in m['originals']], [x['sha256'] for x in d['product_inputs']])
        self.assertEqual([[t['original'] for t in s['tiles']] for s in m['sheets']], [[0, 1], [2, 3], [4]])
        self.assert_native(root, manifest, m)
        with Image.open(manifest.parent / 'sheet-2.png') as im:
            x, y = m['sheets'][1]['tiles'][0]['box'][:2]
            self.assertEqual(im.getpixel((x, y)), (0, 200, 33, 0))  # alpha-0 colour survives exactly
        got = sheets.model_inputs(d, path, root)
        self.assertEqual([x['sha256'] for x in got], [s['sha256'] for s in m['sheets']])
        self.assertEqual([t['sha256'] for x in got for t in x['tiles']], [r['sha256'] for r in refs])
        self.assertIsNone(sheets.clause(d, got))
        again = sheets.stage(path, root, root / 'again', identity=True)  # deterministic bytes
        self.assertEqual(again['manifest']['sha256'], d['input_sheets']['manifest']['sha256'])
        with self.assertRaisesRegex(ValueError, 'immutable'):
            sheets.stage(path, root, identity=True)

    def test_handbag_identity_request_sends_every_original_in_sheets_then_creative_then_guide(self):
        # One profile run: a spare sheet is used only while it shrinks the largest chunk (r120 partition),
        # so four originals take two sheets and seven take three; never a forced extra sheet.
        for count, chunks in ((4, [[0, 1], [2, 3]]), (7, [[0, 1, 2], [3, 4], [5, 6]])):
            with self.subTest(count=count):
                root, path, d, manifest = self.staged('handbag', count, 'studio_alt')
                m = json.loads(manifest.read_text())
                refs = d['handbag_identity']['references']
                self.assertEqual(m['identity_field'], 'handbag_identity')
                self.assertEqual([[t['original'] for t in s['tiles']] for s in m['sheets']], chunks)
                self.assertEqual([o['sha256'] for o in m['originals']], [r['sha256'] for r in refs])
                self.assert_native(root, manifest, m)
                body, _, request_id, _ = self.compile(root, path, d)
                uses = [x['use'] for x in body['model_inputs']]
                self.assertEqual(uses, ['identity_material_only'] * len(chunks) + ['creative_style_only', 'composition_guide_only'])
                self.assertLessEqual(len(chunks), 3)
                self.assertLessEqual(len(uses), 5)
                sheets.require_count(body['model_inputs'])
                self.assertEqual([x['sha256'] for x in body['model_inputs'][:len(chunks)]], [s['sha256'] for s in m['sheets']])
                self.assertEqual(body['model_inputs'][-2]['drive_file_id'], d['drive_reference_review']['selected_file_ids'][0])
                self.assertEqual(body['input_sheets'], d['input_sheets'])
                sent = [t['sha256'] for x in body['model_inputs'] for t in x.get('tiles', ())]
                self.assertEqual(sent, [r['sha256'] for r in refs])  # every original, reference order, once
                old, _, old_id, _ = self.compile(root, path, without(d, 'input_sheets'))
                self.assertEqual(([x['use'] for x in old['model_inputs']][:count], 'input_sheets' in old),
                                 (['identity_material_only'] * count, False))
                self.assertNotEqual(old_id, request_id)
                with self.assertRaisesRegex(ValueError, f'{count + 2} model inputs exceed the image tool limit of 5; never drop'):
                    sheets.require_count(old['model_inputs'])

    def test_real_prompt_keeps_identity_line_adds_no_line_and_stays_within_150_words(self):
        root, path, d, _ = self.staged()
        got = sheets.model_inputs(d, path, root)
        inputs = [{'index': i + 1, **x} for i, x in enumerate(got)]
        inputs += [{'index': 4, 'use': 'creative_style_only'}, {'index': 5, 'use': 'composition_guide_only'}]
        marked = gen.prompt({**d, **LIMITS}, NAME, inputs, FRAMING)
        plain = gen.prompt(without({**d, **LIMITS}, 'input_sheets'), NAME, inputs, FRAMING)
        self.assertEqual(marked, plain)  # no packing line; sheets are the sole identity authority
        lines = marked.splitlines()
        self.assertIn('earring pair, both matching, with authentic fastenings', lines[0])
        self.assertIn('originals 1,2,3 alone govern identity', lines[1])
        self.assertTrue(lines[2].startswith('- Creative 4'))
        self.assertNotIn("every variant's", marked)
        self.assertLessEqual(len(marked.split()), 150)

    def test_icc_profiles_stay_on_their_own_sheets_and_four_profiles_are_refused(self):
        a, b = b'icc-profile-a', b'icc-profile-b'
        root, path, d, manifest = self.staged(count=6, profiles=[a, a, b, b, None, None])
        m = json.loads(manifest.read_text())
        self.assertEqual([[t['original'] for t in s['tiles']] for s in m['sheets']], [[0, 1], [2, 3], [4, 5]])
        self.assert_native(root, manifest, m)
        root = self.project()
        path, _ = single(root, count=5, profiles=[a, b, b'icc-c', None, a])
        with self.assertRaisesRegex(ValueError, '4 distinct colour profiles exceed 3 sheets'):
            sheets.stage(path, root, identity=True)
        self.assertFalse((root / 'input-sheets').exists())

    def test_tampered_identity_manifest_sheet_or_source_is_rejected(self):
        def pixel(root, path, d, manifest):
            sheet = manifest.parent / 'sheet-1.png'
            with Image.open(sheet) as im:
                im = im.copy()
            x, y = json.loads(manifest.read_text())['sheets'][0]['tiles'][0]['box'][:2]
            r, g, b_, _ = im.getpixel((x, y))
            im.putpixel((x, y), (r, g, b_, 254))  # alpha only
            im.save(sheet)
            self.repin(d, path, manifest, lambda m: m['sheets'][0].update(sha256=sha(sheet)))

        def fact(root, path, d, manifest):
            d['jewelry_identity']['identity']['color']['value'] = 'rose tone'
            path.write_text(json.dumps(d))

        def reorder(root, path, d, manifest):
            d['product_inputs'].insert(0, d['product_inputs'].pop(2))
            path.write_text(json.dumps(d))

        def drop(root, path, d, manifest):
            d['product_inputs'].pop()
            path.write_text(json.dumps(d))

        def identity_shortened(root, path, d, manifest):
            d['jewelry_identity']['references'].pop()
            path.write_text(json.dumps(d))

        cases = (
            (pixel, 'pixels differ'),
            (fact, 'manifest differs'),  # identity_sha256 pins the complete adopted identity
            (reorder, 'exactly the identity authentic originals, in reference order'),
            (drop, 'exactly the identity authentic originals'),
            (identity_shortened, 'exactly the identity authentic originals'),
            (lambda root, path, d, m: self.repin(d, path, m, lambda x: x['sheets'][0]['tiles'][1]['box'].__setitem__(0, 33)), 'manifest differs'),
            (lambda root, path, d, m: self.repin(d, path, m, lambda x: x['sheets'][2]['tiles'].pop()), 'manifest differs'),
            (lambda root, path, d, m: self.repin(d, path, m, lambda x: x['originals'][3].update(sha256='0' * 64)), 'manifest differs'),
            (lambda root, path, d, m: self.repin(d, path, m, lambda x: x.update(identity_sha256='0' * 64)), 'manifest differs'),
            (lambda root, path, d, m: self.repin(d, path, m, lambda x: x.update(identity_field='handbag_identity')), 'manifest differs'),
            (lambda root, path, d, m: m.write_text(m.read_text() + ' '), 'manifest bytes changed'),
            (lambda root, path, d, m: Image.new('RGB', (8, 8), 'red').save(root / 'o4.png'), 'original bytes changed'),
            (lambda root, path, d, m: (m.parent / 'sheet-3.png').unlink(), 'sheet 3 missing'),
        )
        for mutate, message in cases:
            root, path, d, manifest = self.staged()
            mutate(root, path, d, manifest)
            with self.subTest(message=message), self.assertRaisesRegex(ValueError, message):
                sheets.model_inputs(json.loads(path.read_text()), path, root)

    def test_outside_project_originals_and_manifests_are_refused(self):
        with tempfile.TemporaryDirectory() as outside:
            root, path, d, manifest = self.staged()
            foreign = Path(outside) / 'manifest.json'
            foreign.write_bytes(manifest.read_bytes())
            moved = {**d, 'input_sheets': {'revision': sheets.IDENTITY_REVISION,
                                           'manifest': {'path': str(foreign), 'sha256': sha(foreign)}}}
            with self.assertRaisesRegex(ValueError, 'outside project'):
                sheets.model_inputs(moved, path, root)
            stray = Path(outside) / 'o0.png'
            stray.write_bytes((root / 'o0.png').read_bytes())
            for target in (d['jewelry_identity']['references'][0], d['product_inputs'][0]):
                target['path'] = str(stray)
            path.write_text(json.dumps(d))
            with self.assertRaisesRegex(ValueError, 'Authentic original outside project'):
                sheets.model_inputs(d, path, root)
            with self.assertRaisesRegex(ValueError, 'existing local project file'):
                sheets.stage(path, root, root / 'elsewhere', identity=True)
            self.assertFalse((root / 'elsewhere').exists())

    def test_direct_originals_that_already_fit_are_never_sheeted(self):
        root = self.project()
        path, d = single(root, count=3)
        with self.assertRaisesRegex(ValueError, 'Direct originals already fit'):
            sheets.stage(path, root, identity=True)
        self.assertFalse((root / 'input-sheets').exists())
        root, path, d, _ = self.staged()  # a valid five-original marker, then two references removed on both sides
        del d['jewelry_identity']['references'][3:], d['product_inputs'][3:]
        with self.assertRaisesRegex(ValueError, 'Direct originals already fit'):
            sheets.model_inputs(d, path, root)

    def test_cross_use_and_unsupported_categories_are_refused(self):
        root, path, d, _ = self.staged()
        r1 = {**d, 'input_sheets': {**d['input_sheets'], 'revision': sheets.REVISION}}
        with self.assertRaisesRegex(ValueError, 'variant_group bag/jewellery roles'):
            sheets.model_inputs(r1, path, root)
        with self.assertRaisesRegex(ValueError, 'variant_group bag/jewellery roles'):
            sheets.clause(r1, [])
        path.write_text(json.dumps(without(d, 'input_sheets')))
        with self.assertRaisesRegex(ValueError, 'variant_group bag/jewellery roles'):
            sheets.stage(path, root, root / 'unmarked')  # no group and no explicit identity opt-in
        self.assertFalse((root / 'unmarked').exists())
        perfume = {**d, 'product_type': 'perfume'}
        with self.assertRaisesRegex(ValueError, 'explicit jewelry or handbag contract'):
            sheets.model_inputs(perfume, path, root)
        grouped_root = self.project()
        grouped = contract(grouped_root, 9, 'hero')
        gpath = grouped_root / 'contract.json'
        gpath.write_text(json.dumps(grouped))
        with self.assertRaisesRegex(ValueError, 'single identity without variant_group'):
            sheets.stage(gpath, grouped_root, identity=True)
        with self.assertRaisesRegex(ValueError, 'single identity without variant_group'):
            sheets.clause({**grouped, 'input_sheets': d['input_sheets']}, [])
        self.assertFalse((grouped_root / 'input-sheets').exists())

    def test_unmarked_single_identity_keeps_direct_inputs_and_no_marker(self):
        root = self.project()
        path, d = single(root)
        self.assertIsNone(sheets.model_inputs(d, path, root))
        self.assertIsNone(sheets.clause(d, []))
        body, prompt, _, _ = self.compile(root, path, d)
        self.assertEqual([x['use'] for x in body['model_inputs']],
                         ['identity_material_only'] * 5 + ['creative_style_only', 'composition_guide_only'])
        self.assertEqual([x['sha256'] for x in body['model_inputs'][:5]], [x['sha256'] for x in d['product_inputs']])
        self.assertNotIn('input_sheets', body)
        with self.assertRaisesRegex(ValueError, '7 model inputs exceed'):
            sheets.require_count(body['model_inputs'])


if __name__ == '__main__':
    unittest.main()

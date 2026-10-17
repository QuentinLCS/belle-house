"""smaller-input-copies-r1: explicitly authorized smaller AI-input copies for grouped roles only.

r1 and identity-r1 stay covered, unchanged, by tests/test_input_sheets.py and
tests/test_input_sheets_identity.py; these tests only add the separate copy route."""
import hashlib, json, sys, tempfile, unittest
from pathlib import Path
from unittest.mock import patch
from PIL import Image
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import input_sheets as sheets
import primary_object_generation as gen
import tests.test_input_sheets as r1tests  # module import: its TestCase is not re-collected here
from tests.test_input_sheets import BACKGROUND, IDENTITY_ONLY
from tests.test_reference_adaptation import without
from tests.test_variant_group import FRAMING, LIMITS, NAME, contract, identity

A, B = b'icc-profile-2b3a-fixture', b'icc-profile-61bb-fixture'
NORMAL, BIG = (288, 384), (358, 480)  # 2880x3840 and 3584x4800 at 1/10 scale
SIX = [(A, NORMAL), (B, NORMAL), (B, NORMAL), (B, NORMAL), (A, NORMAL), (A, BIG)]
FOUR = [(B, NORMAL), (B, NORMAL), (B, NORMAL), (A, NORMAL)]
ANTIGONA = [SIX, SIX, FOUR, [(B, NORMAL)] * 3, SIX, SIX, FOUR]  # 35 originals, 15 profile runs, the real order
EDGE = 256
GRADIENT = Image.linear_gradient('L')


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def picture(size, k, mode='RGB'):
    """Distinct, structured pixels so resampling is meaningful."""
    r = GRADIENT.resize(size)
    g = GRADIENT.rotate(90).resize(size)
    b = Image.new('L', size, (k * 37) % 256)
    image = Image.merge('RGB', (r, g, b))
    if mode == 'RGB':
        return image
    if mode == 'L':
        return r
    if mode == 'LA':
        return Image.merge('LA', (r, g))
    image.putalpha(g)
    return image  # RGBA with gradient alpha, including alpha 0 pixels that keep their colour


def grouped(root, spec, role='hero', fmt='JPEG'):
    """Variants of [(icc or None, size[, mode])] originals; JPEG like the real Givenchy files."""
    d, variants, k = contract(root, 2, role), [], 0
    for n, originals in enumerate(spec, 1):
        ident = identity(root, 'handbag', n)
        template, refs = ident['references'][0], []
        for i, item in enumerate(originals):
            icc, size, mode = (*item, 'RGB')[:3]
            ext = 'jpg' if fmt == 'JPEG' and mode in ('RGB', 'L') else 'png'
            name = f'orig-{n}-{i}.{ext}'
            extra = {'icc_profile': icc} if icc else {}
            picture(size, k, mode).save(root / name, **({'quality': 90, **extra} if ext == 'jpg' else extra))
            refs.append({**template, 'path': name, 'sha256': sha(root / name), 'id': f'ref-{n}-{i}'})
            k += 1
        ident['references'] = refs
        for fact in ident['identity'].values():
            fact['reference_ids'] = [r['id'] for r in refs]
        variants.append({'id': f'v{n}', 'identity': ident})
    d['variant_group']['variants'], d['handbag_identity'] = variants, variants[0]['identity']
    shown = variants if role in d['variant_group']['grouped_roles'] else variants[:1]
    d['product_inputs'] = [{'path': r['path'], 'sha256': r['sha256'], 'model_input': True, 'use': 'identity_material_only'}
                           for v in shown for r in v['identity']['references']]
    path = root / 'contract.json'
    path.write_text(json.dumps(d))
    return path, d


def authorize(root, d, roles=('hero', 'studio_alt'), **scope):
    receipt = {'schema': sheets.AUTHORIZATION_SCHEMA, 'exact_user_reply': 'Use smaller input copies; preserve all originals',
               'scope': {'job': d['job'], 'roles': list(roles), 'variants': len(d['variant_group']['variants']),
                         'authentic_originals': len(d['product_inputs']), **scope}}
    path = root / 'authorization.json'
    path.write_text(json.dumps(receipt))
    return path


def originals_hashes(root, d):
    return {r['path']: sha(root / r['path']) for v in d['variant_group']['variants'] for r in v['identity']['references']}


class InputCopyTests(unittest.TestCase):
    def project(self):
        td = tempfile.TemporaryDirectory()
        self.addCleanup(td.cleanup)
        return Path(td.name)

    def staged(self, spec=ANTIGONA, role='hero', edge=EDGE):
        root = self.project()
        path, d = grouped(root, spec, role)
        d['input_sheets'] = sheets.stage_copies(path, root, authorize(root, d), edge, root / 'copies-out')
        path.write_text(json.dumps(d))
        return root, path, d, (path.parent / d['input_sheets']['manifest']['path']).resolve()

    def repin(self, d, manifest, edit):
        data = json.loads(manifest.read_text())
        edit(data)
        manifest.write_text(json.dumps(data))
        d['input_sheets']['manifest']['sha256'] = sha(manifest)

    def compile(self, root, path, d):
        """build_request with contract validation and prompt text stubbed; copies, sheets and identities run for real."""
        return r1tests.InputSheetTests.compile(self, root, path, d)

    def test_antigona_type_group_packs_every_original_variant_order_and_mapping_in_three_sheets(self):
        root = self.project()
        path, d = grouped(root, ANTIGONA)
        before = originals_hashes(root, d)
        marker = sheets.stage_copies(path, root, authorize(root, d), EDGE, root / 'copies-out')
        self.assertEqual(list(marker), ['revision', 'copies', 'authorization', 'manifest'])
        self.assertEqual((marker['revision'], marker['copies']), (sheets.COPY_REVISION, {'max_edge': EDGE}))
        d['input_sheets'] = marker
        path.write_text(json.dumps(d))
        folder = root / 'copies-out'
        m = json.loads((folder / 'manifest.json').read_text())
        self.assertEqual(originals_hashes(root, d), before)  # native originals byte-identical
        self.assertEqual((m['schema'], m['revision'], m['description']), (sheets.COPY_SCHEMA, sheets.COPY_REVISION, sheets.COPY_NOTE))
        self.assertIn('not lossless original pixels', m['description'])
        self.assertEqual(m['authorization'], {'path': 'authorization.json', 'sha256': sha(root / 'authorization.json')})
        # every original, exact variant order, variant identity and ref mapping
        refs = [(v['id'], r) for v in d['variant_group']['variants'] for r in v['identity']['references']]
        self.assertEqual(len(m['originals']), 35)
        self.assertEqual([(o['variant'], o['ref_id'], o['path'], o['sha256']) for o in m['originals']],
                         [(vid, r['id'], r['path'], r['sha256']) for vid, r in refs])
        self.assertEqual([o['sha256'] for o in m['originals']], [x['sha256'] for x in d['product_inputs']])
        starts = [0, 6, 12, 16, 19, 25, 31, 35]
        self.assertEqual([(v['id'], v['originals'], v['identity_sha256']) for v in m['variants']],
                         [(f'v{n + 1}', list(range(starts[n], starts[n + 1])),
                           sheets._canonical_sha(d['variant_group']['variants'][n]['identity'])) for n in range(7)])
        profiles = [icc for spec in ANTIGONA for icc, _ in spec]
        ia = [i for i, p in enumerate(profiles) if p == A]
        ib = [i for i, p in enumerate(profiles) if p == B]
        self.assertEqual((len(ia), len(ib)), (14, 21))
        self.assertEqual([[t['original'] for t in s['tiles']] for s in m['sheets']], [ia, ib[:11], ib[11:]])
        self.assertEqual(m['packing'], sheets.PROFILE_PACKING)
        # copies: deterministic LANCZOS in the native mode, native aspect, ICC unchanged, nothing upscaled
        for o, c in zip(m['originals'], m['copies']):
            with Image.open(root / o['path']) as src, Image.open(folder / c['path']) as im:
                im.load()
                expected = sheets.copy_size(src.size, EDGE)
                self.assertEqual((list(src.size), c['size'], list(im.size), c['resampled']), (o['size'], list(expected), list(expected), True))
                self.assertEqual((im.format, im.mode, c['mode']), ('PNG', src.mode, src.mode))
                self.assertEqual(im.info.get('icc_profile'), src.info.get('icc_profile'))
                self.assertEqual(c['icc_sha256'], o['icc_sha256'])
                self.assertEqual(im.tobytes(), src.resize(expected, Image.Resampling.LANCZOS).tobytes())
                self.assertEqual(sha(folder / c['path']), c['sha256'])
        self.assertEqual({tuple(c['size']) for c in m['copies']}, {(192, 256), (191, 256)})  # 358*256/480 = 190.9
        # sheets: lossless copies of the copies, one profile each, neutral elsewhere
        for s in m['sheets']:
            with Image.open(folder / s['path']) as im:
                im.load()
                self.assertEqual((im.format, im.mode, list(im.size), sha(folder / s['path'])), ('PNG', 'RGBA', s['size'], s['sha256']))
                self.assertLessEqual(s['size'][0] * s['size'][1], sheets.COPY_SHEET_PIXELS)
                self.assertEqual({profiles[t['original']] for t in s['tiles']}, {im.info['icc_profile']})
                blank = im.copy()
                for t in s['tiles']:
                    c = m['copies'][t['original']]
                    self.assertEqual((t['sha256'], t['copy_sha256']), (m['originals'][t['original']]['sha256'], c['sha256']))
                    with Image.open(folder / c['path']) as small:
                        self.assertEqual(im.crop(t['box']).tobytes(), small.convert('RGBA').tobytes())
                    blank.paste(BACKGROUND, t['box'])
                self.assertEqual(set(blank.getdata()), {BACKGROUND})
        # deterministic: a second explicit stage gives identical bytes
        again = sheets.stage_copies(path, root, root / 'authorization.json', EDGE, root / 'again')
        self.assertEqual(again['manifest']['sha256'], marker['manifest']['sha256'])
        for f in [c['path'] for c in m['copies']] + [s['path'] for s in m['sheets']]:
            self.assertEqual(sha(root / 'again' / f), sha(folder / f))
        # replay and request: three sheets, creative next, guide last; image.tile groups per variant
        got = sheets.model_inputs(d, path, root)
        self.assertEqual([(x['sha256'], x['input_copies']) for x in got], [(s['sha256'], sheets.COPY_REVISION) for s in m['sheets']])
        body, _, request_id, _ = self.compile(root, path, d)
        self.assertEqual([x['use'] for x in body['model_inputs']], IDENTITY_ONLY)
        sheets.require_count(body['model_inputs'])
        self.assertEqual(body['input_sheets'], marker)
        sent = sorted(t['sha256'] for x in body['model_inputs'] for t in x.get('tiles', ()))
        self.assertEqual(sent, sorted(o['sha256'] for o in m['originals']))
        where = {t['original']: f"{s['index']}.{t['tile']}" for s in m['sheets'] for t in s['tiles']}
        groups = '|'.join(','.join(where[i] for i in range(starts[n], starts[n + 1])) for n in range(7))
        self.assertTrue(groups.startswith('1.1,2.1,2.2,2.3,1.2,1.3|'))  # variant 1 keeps its own reference order
        lines = gen.prompt({**d, **LIMITS}, NAME, body['model_inputs'], FRAMING).splitlines()
        self.assertIn(sheets.SHOW.format(7, groups), lines)
        self.assertLessEqual(len(' '.join(lines).split()), 150)
        old, _, old_id, _ = self.compile(root, path, without(d, 'input_sheets'))
        self.assertEqual((len(old['model_inputs']), 'input_sheets' in old), (37, False))
        self.assertNotEqual(old_id, request_id)
        self.assertEqual(originals_hashes(root, d), before)

    def test_no_upscale_and_native_aspect(self):
        cases = {((2880, 3840), 1024): (768, 1024), ((3584, 4800), 1024): (765, 1024), ((4800, 3584), 1024): (1024, 765),
                 ((300, 300), 256): (256, 256), ((200, 150), 256): (200, 150), ((256, 100), 256): (256, 100),
                 ((1, 5000), 256): (1, 256), ((5000, 10), 256): (256, 1)}
        for (size, edge), expected in cases.items():
            with self.subTest(size=size):
                got = sheets.copy_size(size, edge)
                self.assertEqual(got, expected)
                self.assertLessEqual(max(got), max(size))
                w, h = size
                if got != size:  # long edge is max_edge in the native orientation
                    self.assertEqual((max(got), got[0] >= got[1]), (edge, w >= h))
                    ideal = min(w, h) * edge / max(w, h)
                    if ideal >= 0.5:  # the short edge is the exactly rounded native ratio
                        self.assertLessEqual(abs(min(got) - ideal), 0.5)
                    else:  # 1x5000: ideal 0.0512 rounds to 0, so the documented minimum-one-pixel clamp applies
                        self.assertEqual(min(got), 1)

    def test_profiled_greyscale_original_is_refused_before_staging(self):
        spec = [[(None, (300, 200), 'RGB'), (A, (280, 300), 'L')], [(None, (400, 300), 'RGB'), (None, (120, 90), 'RGB')]]
        root = self.project()
        path, d = grouped(root, spec, fmt='PNG')
        with self.assertRaisesRegex(ValueError, 'GRAY profile cannot keep it on an RGBA sheet'):
            sheets.stage_copies(path, root, authorize(root, d), EDGE, root / 'out')
        self.assertFalse((root / 'out').exists())

    def test_alpha_modes_profiles_and_unresampled_small_original(self):
        # greyscale originals carry no profile here: an embedded one cannot stay on the RGBA sheet (tested below)
        spec = [[(None, (300, 200), 'RGBA'), (None, (280, 300), 'LA')], [(None, (400, 300), 'L'), (A, (120, 90), 'RGB')]]
        root = self.project()
        path, d = grouped(root, spec, fmt='PNG')
        d['input_sheets'] = sheets.stage_copies(path, root, authorize(root, d), EDGE, root / 'out')
        path.write_text(json.dumps(d))
        m = json.loads((root / 'out/manifest.json').read_text())
        self.assertEqual([(c['mode'], c['resampled']) for c in m['copies']],
                         [('RGBA', True), ('LA', True), ('L', True), ('RGB', False)])
        for o, c in zip(m['originals'], m['copies']):
            with Image.open(root / o['path']) as src, Image.open(root / 'out' / c['path']) as im:
                im.load()
                self.assertEqual((im.mode, im.info.get('icc_profile')), (src.mode, src.info.get('icc_profile')))
                want = src if not c['resampled'] else src.resize(tuple(c['size']), Image.Resampling.LANCZOS)
                self.assertEqual(im.tobytes(), want.tobytes())
        rgba = m['copies'][0]
        with Image.open(root / 'out' / rgba['path']) as small:
            self.assertLess(small.getchannel('A').getextrema()[0], 255)  # alpha kept, not flattened
            tile = next(t for s in m['sheets'] for t in s['tiles'] if t['original'] == 0)
            sheet = next(s for s in m['sheets'] if tile in s['tiles'])
            with Image.open(root / 'out' / sheet['path']) as im:
                self.assertEqual(im.crop(tile['box']).tobytes(), small.convert('RGBA').tobytes())
        self.assertEqual(len(sheets.model_inputs(d, path, root)), len(m['sheets']))

    def test_unsupported_representation_refused_before_writing(self):
        def palette(root, d):
            Image.new('P', (300, 300), 3).save(root / 'orig-1-0.png')
            return 'only single-frame'

        def cmyk(root, d):
            Image.new('CMYK', (300, 300), (1, 2, 3, 4)).save(root / 'orig-1-0.png'.replace('png', 'jpg'))
            return 'only single-frame'

        def rotated(root, d):
            exif = Image.Exif()
            exif[0x0112] = 6
            picture((300, 300), 1).save(root / 'orig-1-0.jpg', exif=exif)
            return 'EXIF orientation'

        for mutate in (palette, cmyk, rotated):
            with self.subTest(mutate=mutate.__name__):
                root = self.project()
                spec = [[(None, (300, 300))] * 2, [(None, (300, 300))] * 2]
                path, d = grouped(root, spec, fmt='PNG' if mutate is palette else 'JPEG')
                message = mutate(root, d)
                name = d['product_inputs'][0]['path']
                for x in [d['product_inputs'][0], d['variant_group']['variants'][0]['identity']['references'][0]]:
                    x['sha256'] = sha(root / name)
                d['handbag_identity'] = d['variant_group']['variants'][0]['identity']
                path.write_text(json.dumps(d))
                with self.assertRaisesRegex(ValueError, message):
                    sheets.stage_copies(path, root, authorize(root, d), EDGE, root / 'out')
                self.assertFalse((root / 'out').exists())

    def test_tampered_copy_sheet_manifest_policy_variant_or_source_is_rejected(self):
        def rewrite(folder_file, edit):
            with Image.open(folder_file) as im:
                im.load()
                icc, im = im.info.get('icc_profile'), im.copy()
            edit(im)
            im.save(folder_file, **({'icc_profile': icc} if icc else {}))

        def copy_pixel(root, d, manifest):
            rewrite(manifest.parent / 'copies/copy-03.png', lambda im: im.putpixel((0, 0), (0, 0, 0)))
            return 'Input copy 3 pixels differ'

        def copy_icc(root, d, manifest):
            f = manifest.parent / 'copies/copy-02.png'
            before = f.read_bytes()
            with Image.open(f) as im:
                im.load()
                bare = im.copy()
            self.assertTrue(bare.info.pop('icc_profile', None))  # Pillow would otherwise re-write the inherited profile
            bare.save(f)
            with Image.open(f) as im:  # same pixels, profile genuinely removed, so the file really changed
                self.assertEqual((im.info.get('icc_profile'), im.mode, im.size, im.tobytes()),
                                 (None, bare.mode, bare.size, bare.tobytes()))
            self.assertNotEqual(f.read_bytes(), before)
            return 'Input copy 2 pixels differ'

        def copy_reencoded(root, d, manifest):
            f = manifest.parent / 'copies/copy-01.png'
            with Image.open(f) as im:
                im.load()
                im.copy().save(f, compress_level=1, icc_profile=im.info['icc_profile'])
            return 'manifest differs'  # same pixels, different recorded bytes

        def sheet_pixel(root, d, manifest):
            rewrite(manifest.parent / 'sheet-2.png', lambda im: im.putpixel((40, 40), (1, 2, 3, 4)))
            return 'Input sheet 2 pixels differ'

        def field(edit):
            def mutate(root, d, manifest):
                self.repin(d, manifest, edit)
                return 'manifest differs'
            return mutate

        def swap(m):
            tiles = m['sheets'][0]['tiles']
            tiles[0]['original'], tiles[1]['original'] = tiles[1]['original'], tiles[0]['original']

        def marker_edge(root, d, manifest):
            d['input_sheets']['copies']['max_edge'] = 300
            return 'Input copy 1 pixels differ'

        def marker_key(root, d, manifest):
            d['input_sheets']['note'] = 'lossless'
            return 'requires {revision, copies'

        def escape(root, d, manifest):
            outside = root.parent / (root.name + '-outside.json')
            outside.write_bytes(manifest.read_bytes())
            self.addCleanup(outside.unlink)
            d['input_sheets']['manifest']['path'] = '../' + outside.name
            return 'outside project'

        def original(root, d, manifest):
            picture((288, 384), 99).save(root / d['product_inputs'][4]['path'], quality=90)
            return 'Authentic original bytes changed'

        def authorization(root, d, manifest):
            (root / 'authorization.json').write_text((root / 'authorization.json').read_text() + ' ')
            return 'authorization bytes changed'

        cases = (copy_pixel, copy_icc, copy_reencoded, sheet_pixel, marker_edge, marker_key, escape, original, authorization,
                 field(lambda m: m['sheets'][0]['tiles'][1]['box'].__setitem__(0, 33)),
                 field(swap),
                 field(lambda m: m['sheets'][2]['tiles'].pop()),
                 field(lambda m: m['originals'][3].update(sha256='0' * 64)),
                 field(lambda m: m['originals'][0].update(variant='v2')),
                 field(lambda m: m['variants'][1]['originals'].reverse()),
                 field(lambda m: m['copies'][0].update(size=[193, 256])),
                 field(lambda m: m['copy_policy'].update(resample='PIL.Image.Resampling.BICUBIC')),
                 field(lambda m: m.update(description='Lossless original pixels.')),
                 field(lambda m: m.update(revision=sheets.REVISION)),
                 lambda root, d, manifest: (manifest.write_text(manifest.read_text() + ' '), 'manifest bytes changed')[1],
                 lambda root, d, manifest: ((manifest.parent / 'copies/copy-01.png').unlink(), 'Input copy 1 missing')[1],
                 lambda root, d, manifest: ((manifest.parent / 'sheet-3.png').unlink(), 'Input sheet 3 missing')[1])
        for mutate in cases:
            root, path, d, manifest = self.staged()
            message = mutate(root, d, manifest)
            with self.subTest(message=message), self.assertRaisesRegex(ValueError, message):
                sheets.model_inputs(d, path, root)

    def test_missing_extra_or_reordered_originals_are_refused(self):
        def drop(d):
            d['product_inputs'].pop()

        def extra(d):
            d['product_inputs'].append(dict(d['product_inputs'][0]))

        def reorder(d):
            d['product_inputs'][1], d['product_inputs'][2] = d['product_inputs'][2], d['product_inputs'][1]

        for edit in (drop, extra, reorder):
            with self.subTest(edit=edit.__name__):
                root = self.project()
                path, d = grouped(root, ANTIGONA[:3])
                auth = authorize(root, d)
                edit(d)
                path.write_text(json.dumps(d))
                with self.assertRaisesRegex(ValueError, "exactly the shown variants' authentic originals"):
                    sheets.stage_copies(path, root, auth, EDGE, root / 'out')
                self.assertFalse((root / 'out').exists())
        # a consistent reorder after staging (references and inputs together) no longer matches the manifest
        root, path, d, manifest = self.staged(ANTIGONA[:3])
        refs = d['variant_group']['variants'][1]['identity']['references']
        refs[0], refs[1] = refs[1], refs[0]
        d['product_inputs'][6], d['product_inputs'][7] = d['product_inputs'][7], d['product_inputs'][6]
        with self.assertRaisesRegex(ValueError, 'Input copy 7 pixels differ'):
            sheets.model_inputs(d, path, root)

    def test_authorization_must_pin_this_exact_job_role_and_counts(self):
        cases = {'wrong job': ({'job': '2026-10-14-morning'}, None), 'role not listed': ({'roles': ['studio_alt']}, None),
                 'variant count': ({'variants': 6}, None), 'original count': ({'authentic_originals': 34}, None),
                 'bool count': ({'variants': True}, None), 'schema': (None, {'schema': 'other'}),
                 'empty reply': (None, {'exact_user_reply': ' '}), 'no scope': (None, {'scope': None})}
        for name, (scope, top) in cases.items():
            with self.subTest(name=name):
                root = self.project()
                path, d = grouped(root, ANTIGONA[:3])
                receipt = authorize(root, d, **(scope or {}))
                if top:
                    receipt.write_text(json.dumps({**json.loads(receipt.read_text()), **top}))
                with self.assertRaisesRegex(ValueError, 'authorization does not explicitly cover'):
                    sheets.stage_copies(path, root, receipt, EDGE, root / 'out')
                self.assertFalse((root / 'out').exists())
        root = self.project()
        path, d = grouped(root, ANTIGONA[:3])
        (root / 'authorization.json').write_text('not json')
        with self.assertRaisesRegex(ValueError, 'authorization is not JSON'):
            sheets.stage_copies(path, root, root / 'authorization.json', EDGE, root / 'out')
        outside = self.project() / 'authorization.json'
        outside.write_text(authorize(root, d).read_text())
        for receipt in (outside, root / 'missing.json'):
            with self.assertRaisesRegex(ValueError, 'authorization missing or outside project'):
                sheets.stage_copies(path, root, receipt, EDGE, root / 'out')
        self.assertFalse((root / 'out').exists())

    def test_copy_route_is_explicit_grouped_only_and_bounded(self):
        root = self.project()
        path, d = grouped(root, ANTIGONA, role='studio')  # focus role: only the focus variant
        with self.assertRaisesRegex(ValueError, 'applies only to grouped roles'):
            sheets.stage_copies(path, root, authorize(root, d, roles=('studio',)), EDGE, root / 'out')
        single = without(d, 'variant_group')
        path.write_text(json.dumps(single))
        with self.assertRaisesRegex(ValueError, 'variant_group bag/jewellery roles'):
            sheets.stage_copies(path, root, root / 'authorization.json', EDGE, root / 'out')
        path, d = grouped(root, ANTIGONA[:3])
        for edge in (True, 100, 4096, '1024', 512.0):
            with self.subTest(edge=edge), self.assertRaisesRegex(ValueError, 'explicit integer max_edge'):
                sheets.stage_copies(path, root, authorize(root, d), edge, root / 'out')
        self.assertFalse((root / 'out').exists())
        self.assertIsNone(sheets.model_inputs(d, path, root))  # unmarked: no sheets, no copies

    def test_copy_manifest_never_passes_as_lossless_r1_and_r1_markers_stay_strict(self):
        root, path, d, manifest = self.staged(ANTIGONA[:3])
        relabelled = {**d, 'input_sheets': {'revision': sheets.REVISION, 'manifest': d['input_sheets']['manifest']}}
        with self.assertRaisesRegex(ValueError, 'pixels differ from its authentic originals|manifest differs'):
            sheets.model_inputs(relabelled, path, root)
        widened = {**d, 'input_sheets': {**d['input_sheets'], 'revision': sheets.REVISION}}
        with self.assertRaisesRegex(ValueError, 'input_sheets requires {revision: authentic-input-sheets-r1'):
            sheets.model_inputs(widened, path, root)
        for revision in (sheets.REVISION, sheets.IDENTITY_REVISION):
            with self.subTest(revision=revision), self.assertRaisesRegex(ValueError, 'input_sheets requires'):
                sheets.model_inputs({**d, 'input_sheets': {'revision': revision, 'copies': {'max_edge': EDGE},
                                                           'manifest': d['input_sheets']['manifest']}}, path, root)

    def test_r1_stage_never_falls_back_to_copies(self):
        root = self.project()
        path, d = grouped(root, [[(A, (64, 64)), (B, (64, 64))], [(b'icc-c', (64, 64)), (b'icc-d', (64, 64))]])
        with patch.object(sheets, 'stage_copies', side_effect=AssertionError('fallback')), \
                patch.object(sheets, '_expected_copies', side_effect=AssertionError('fallback')):
            with self.assertRaisesRegex(ValueError, '4 distinct colour profiles exceed 3 sheets'):
                sheets.stage(path, root)
            self.assertFalse((root / 'input-sheets').exists())
            self.assertFalse((root / 'input-copies').exists())
            root2 = self.project()
            path2, _ = grouped(root2, [[(A, (64, 64))] * 3, [(A, (64, 64))] * 2])
            marker = sheets.stage(path2, root2)
        self.assertEqual(set(marker), {'revision', 'manifest'})
        m = json.loads((path2.parent / marker['manifest']['path']).read_text())
        self.assertEqual(set(m), {'schema', 'revision', 'job', 'role', 'variant_group_sha256', 'layout', 'originals', 'sheets'})
        self.assertEqual(m['revision'], sheets.REVISION)

    def test_out_folder_must_be_new_and_inside_the_project(self):
        root = self.project()
        path, d = grouped(root, ANTIGONA[:3])
        auth = authorize(root, d)
        outside = self.project() / 'out'
        with self.assertRaisesRegex(ValueError, 'immutable'):
            sheets.stage_copies(path, root, auth, EDGE, outside)
        self.assertFalse(outside.exists())
        (root / 'existing').mkdir()
        with self.assertRaisesRegex(ValueError, 'immutable'):
            sheets.stage_copies(path, root, auth, EDGE, root / 'existing')
        self.assertEqual(list((root / 'existing').iterdir()), [])
        marker = sheets.stage_copies(path, root, auth, EDGE)
        self.assertTrue(marker['manifest']['path'].startswith('input-copies/'))
        with self.assertRaisesRegex(ValueError, 'immutable'):
            sheets.stage_copies(path, root, auth, EDGE)

    def test_sheet_pixel_cap_refuses_instead_of_shrinking(self):
        root = self.project()
        path, d = grouped(root, ANTIGONA[:3])
        with patch.object(sheets, 'COPY_SHEET_PIXELS', 10_000), \
                self.assertRaisesRegex(ValueError, 'choose an explicitly smaller max_edge'):
            sheets.stage_copies(path, root, authorize(root, d), EDGE, root / 'out')
        self.assertFalse((root / 'out').exists())


if __name__ == '__main__':
    unittest.main()

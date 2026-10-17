"""Authentic input sheets (AGENTS r120 exception to r118): marked grouped bag/jewellery roles only."""
import hashlib, io, json, sys, tempfile, unittest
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
from tests.test_variant_group import FRAMING, LIMITS, NAME, contract, identity, inputs

BACKGROUND = tuple(sheets.LAYOUT['background'])
IDENTITY_ONLY = ['identity_material_only'] * 3 + ['creative_style_only', 'composition_guide_only']
GUIDE = ({'path': 'guide.png', 'sha256': 'c' * 64, 'use': 'composition_guide_only', 'identity_authority': False},
         '', {'revision': gen.GUIDE_REVISION})


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def group(root, sizes, role, profiles=None):
    """Variants with the given original counts; each original a distinct PNG, ICC-tagged from profiles in order."""
    d, variants, k = contract(root, 2, role), [], 0
    for n, count in enumerate(sizes, 1):
        ident = identity(root, 'handbag', n)
        template, refs = ident['references'][0], []
        for i in range(count):
            name, icc = f'g{n}-{i}.png', profiles[k] if profiles else None
            Image.new('RGB', (8 + k % 3, 8), (k * 7, n * 30, i * 40)).save(root / name, **({'icc_profile': icc} if icc else {}))
            refs.append({**template, 'path': name, 'sha256': sha(root / name), 'id': f'official-{n}-{i}'})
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

    def staged_group(self, sizes, role, profiles=None):
        td = tempfile.TemporaryDirectory()
        self.addCleanup(td.cleanup)
        root = Path(td.name)
        path, d = group(root, sizes, role, profiles)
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
        self.assertEqual(set(m), {'schema', 'revision', 'job', 'role', 'variant_group_sha256', 'layout',
                                  'originals', 'sheets'})  # historical shape: no packing key when contiguous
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
        with self.assertRaisesRegex(ValueError, 'Direct originals already fit'):  # 2 focus originals need no sheets
            sheets.model_inputs({**focus, 'input_sheets': d['input_sheets']}, path, root)
        with self.assertRaisesRegex(ValueError, 'variant_group bag/jewellery roles'):
            sheets.model_inputs({**without(plain, 'variant_group'), 'input_sheets': d['input_sheets']}, path, root)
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
        # More than three runs gather each profile, first-appearance order, logical order within it.
        self.assertEqual(sheets._partition([a, b, a, b, b]), [[0, 2], [1, 3], [4]])
        with self.assertRaisesRegex(ValueError, '4 distinct colour profiles exceed 3 sheets'):
            sheets._partition([a, b, b'icc-c', None, a])

    def test_interleaved_profiles_pack_every_original_natively_with_logical_variant_mapping(self):
        a, b = b'icc-profile-a', b'icc-profile-b'
        runs = [3, 2] * 6 + [2, 2, 1]  # 15 contiguous runs over two profiles, 35 originals
        profiles = [(a, b)[n % 2] for n, length in enumerate(runs) for _ in range(length)]
        self.assertEqual(len(profiles), 35)
        root, path, d, manifest = self.staged_group([5] * 7, 'hero', profiles)
        m = json.loads(manifest.read_text())
        self.assertEqual(m['packing'], sheets.PROFILE_PACKING)
        self.assertEqual([o['sha256'] for o in m['originals']], [x['sha256'] for x in d['product_inputs']])
        ia, ib = [i for i, p in enumerate(profiles) if p == a], [i for i, p in enumerate(profiles) if p == b]
        self.assertEqual([[t['original'] for t in s['tiles']] for s in m['sheets']], [ia[:11], ia[11:], ib])
        for s in m['sheets']:
            with Image.open(manifest.parent / s['path']) as im:
                im.load()
                self.assertEqual(im.info.get('icc_profile'), profiles[s['tiles'][0]['original']])
                blank = im.copy()
                for t in s['tiles']:
                    self.assertEqual((t['sha256'], profiles[t['original']]),
                                     (m['originals'][t['original']]['sha256'], im.info['icc_profile']))
                    with Image.open(root / m['originals'][t['original']]['path']) as src:
                        self.assertEqual(src.info.get('icc_profile'), profiles[t['original']])
                        self.assertEqual(im.crop(t['box']).tobytes(), src.convert('RGBA').tobytes())
                    blank.paste(BACKGROUND, t['box'])
                self.assertEqual(set(blank.getdata()), {BACKGROUND})
        again = sheets.stage(path, root, root / 'again')  # deterministic: identical manifest and sheet bytes
        self.assertEqual(again['manifest']['sha256'], d['input_sheets']['manifest']['sha256'])
        body, _, _, _ = self.compile(root, path, d)
        self.assertEqual([x['use'] for x in body['model_inputs']], IDENTITY_ONLY)
        where = {t['original']: f"{s['index']}.{t['tile']}" for s in m['sheets'] for t in s['tiles']}
        groups = '|'.join(','.join(where[5 * v + i] for i in range(5)) for v in range(7))
        self.assertTrue(groups.startswith('1.1,1.2,1.3,3.1,3.2|'))  # variant 1 spans sheets in its own order
        lines = gen.prompt({**d, **LIMITS}, NAME, body['model_inputs'], FRAMING).splitlines()
        self.assertIn(sheets.SHOW.format(7, groups), lines)
        self.assertLessEqual(len(' '.join(lines).split()), 150)

    def test_more_than_three_distinct_profiles_are_refused_without_writing(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            path, _ = group(root, [2, 2], 'hero', [b'icc-a', b'icc-b', b'icc-c', b'icc-d'])
            with self.assertRaisesRegex(ValueError, '4 distinct colour profiles exceed 3 sheets'):
                sheets.stage(path, root)
            self.assertFalse((root / 'input-sheets').exists())

    def test_focus_role_packs_only_its_own_six_originals_as_sole_identity_authority(self):
        root, path, d, manifest = self.staged_group([6, 2, 3], 'studio')
        m = json.loads(manifest.read_text())
        focus = [r['sha256'] for r in d['variant_group']['variants'][0]['identity']['references']]
        unshown = {r['sha256'] for v in d['variant_group']['variants'][1:] for r in v['identity']['references']}
        self.assertEqual([o['sha256'] for o in m['originals']], focus)
        self.assertEqual([[t['original'] for t in s['tiles']] for s in m['sheets']], [[0, 1], [2, 3], [4, 5]])
        self.assertNotIn('packing', m)
        body, _, request_id, _ = self.compile(root, path, d)
        self.assertEqual([x['use'] for x in body['model_inputs']], IDENTITY_ONLY)
        sent = [t['sha256'] for x in body['model_inputs'] for t in x.get('tiles', ())]
        self.assertEqual(sent, focus)
        self.assertFalse(unshown & set(sent))
        self.assertIsNone(sheets.clause(d, body['model_inputs']))
        marked = gen.prompt({**d, **LIMITS}, NAME, body['model_inputs'], FRAMING)
        single = without(without({**d, **LIMITS}, 'input_sheets'), 'variant_group')
        self.assertEqual(marked, gen.prompt(single, NAME, body['model_inputs'], FRAMING))  # no group line or unshown variant
        self.assertIn('originals 1,2,3 alone govern identity', marked.splitlines()[1])
        self.assertNotIn("every variant's", marked)
        old, _, old_id, _ = self.compile(root, path, without(d, 'input_sheets'))
        self.assertEqual((len(old['model_inputs']), 'input_sheets' in old), (8, False))
        self.assertNotEqual(old_id, request_id)
        with self.assertRaisesRegex(ValueError, '8 model inputs exceed'):
            sheets.require_count(old['model_inputs'])


#: normalized-input-copies-r1 fixtures: real, distinct, valid RGB ICC profiles (sRGB with distinct device
#: manufacturer header fields), profileless RGB and RGBA, so >3 profiles exercise the new opt-in route.
EDGE = 256
BIG, TALL, SMALL = (300, 200), (200, 300), (40, 30)
P3 = Path('/System/Library/ColorSync/Profiles/Display P3.icc')
DROP = object()


def rgb_profiles(count=5):
    base = sheets.srgb_profile()
    out = []
    for k in range(count):
        p = bytearray(base)
        p[48:52] = b'BH%02d' % k  # device manufacturer: distinct bytes, still a valid RGB profile
        out.append(bytes(p))
    return out


PROFILES = rgb_profiles()
MIXED = [[(PROFILES[0], BIG, 'RGB'), (None, SMALL, 'RGBA')],
         [(PROFILES[1], BIG, 'RGB'), (PROFILES[2], SMALL, 'RGBA')],
         [(PROFILES[3], TALL, 'RGB'), (None, BIG, 'RGB')],
         [(PROFILES[4], SMALL, 'RGB'), (PROFILES[0], BIG, 'RGBA')]]  # 8 originals, 4 variants, 5 ICC + profileless


def picture(size, k, mode, colour=None):
    if colour is not None:
        image = Image.new('RGB', size, colour)
    else:
        image = Image.new('RGB', size)
        image.putdata([((x * 7 + k * 13) % 256, (y * 5 + k * 29) % 256, (x * y + k * 41) % 256)
                       for y in range(size[1]) for x in range(size[0])])
    if mode == 'RGBA':
        image.putalpha(Image.linear_gradient('L').resize(size))  # includes alpha 0 pixels that keep their colour
    elif mode != 'RGB':
        image = image.convert(mode)
    return image


def normalized_group(root, spec, role='hero', exif=None):
    """Variants of [(icc or None, size, mode[, colour])] originals; CMYK as JPEG, everything else PNG."""
    d, variants, k = contract(root, 2, role), [], 0
    for n, originals in enumerate(spec, 1):
        ident = identity(root, 'handbag', n)
        template, refs = ident['references'][0], []
        for i, item in enumerate(originals):
            icc, size, mode, colour = (*item, None)[:4]
            name = f'n{n}-{i}.' + ('jpg' if mode == 'CMYK' else 'png')
            extra = {'icc_profile': icc} if icc else {}
            if exif is not None and k == 0:
                extra['exif'] = exif
            picture(size, k, mode, colour).save(root / name, **extra)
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


def receipt(root, d, role='hero', schema=None, reply='Use these input copies; preserve originals', **override):
    scope = {'job': d['job'], 'roles': [role], 'variants': len(d['variant_group']['variants']),
             'authentic_originals': len(d['product_inputs']), 'max_edge': EDGE, 'colour_normalization': 'sRGB',
             'model_input_only': True, 'native_originals_preserved': True}
    for key, value in override.items():
        if value is DROP:
            scope.pop(key)
        else:
            scope[key] = value
    path = root / 'normalized-receipt.json'
    path.write_text(json.dumps({'schema': schema or sheets.AUTHORIZATION_SCHEMA, 'exact_user_reply': reply, 'scope': scope}))
    return path


def native_hashes(root, d):
    return {r['path']: sha(root / r['path']) for v in d['variant_group']['variants'] for r in v['identity']['references']}


class NormalizedInputCopyTests(unittest.TestCase):
    def project(self):
        td = tempfile.TemporaryDirectory()
        self.addCleanup(td.cleanup)
        return Path(td.name)

    def staged(self, spec=MIXED, role='hero'):
        root = self.project()
        path, d = normalized_group(root, spec, role)
        d['input_sheets'] = sheets.stage_normalized(path, root, receipt(root, d, role), EDGE, root / 'normalized')
        path.write_text(json.dumps(d))
        return root, path, d, (path.parent / d['input_sheets']['manifest']['path']).resolve()

    def repin(self, d, manifest, edit):
        InputSheetTests.repin(self, d, manifest, edit)

    def test_target_profile_is_valid_deterministic_srgb(self):
        from PIL import ImageCms
        a, b = sheets.srgb_profile(), sheets.srgb_profile()
        self.assertEqual(a, b)
        self.assertEqual(ImageCms.ImageCmsProfile(io.BytesIO(a)).profile.xcolor_space.strip(), 'RGB')
        self.assertEqual(len({*PROFILES, a}), 6)  # fixtures are five distinct valid profiles plus the target

    def test_existing_routes_still_refuse_more_than_three_profiles_and_write_nothing(self):
        root = self.project()
        path, d = normalized_group(root, MIXED)
        auth = receipt(root, d)
        with self.assertRaisesRegex(ValueError, '6 distinct colour profiles exceed 3 sheets'):
            sheets.stage(path, root)
        with self.assertRaisesRegex(ValueError, '6 distinct colour profiles exceed 3 sheets'):
            sheets.stage_copies(path, root, auth, EDGE, root / 'copies')
        self.assertFalse((root / 'input-sheets').exists() or (root / 'copies').exists())

    def test_normalized_route_packs_every_original_in_order_with_srgb_alpha_and_no_upscale(self):
        root = self.project()
        path, d = normalized_group(root, MIXED)
        before = native_hashes(root, d)
        auth = receipt(root, d)
        marker = sheets.stage_normalized(path, root, auth, EDGE, root / 'normalized')
        self.assertEqual(list(marker), ['revision', 'copies', 'authorization', 'manifest'])
        self.assertEqual((marker['revision'], marker['copies']), (sheets.NORMALIZED_REVISION, {'max_edge': EDGE, 'colour': 'sRGB'}))
        self.assertEqual(marker['authorization'], {'path': 'normalized-receipt.json', 'sha256': sha(auth)})
        d['input_sheets'] = marker
        path.write_text(json.dumps(d))
        folder = root / 'normalized'
        m = json.loads((folder / 'manifest.json').read_text())
        target = sheets.srgb_profile()
        self.assertEqual(native_hashes(root, d), before)  # native originals byte-identical
        self.assertEqual((m['schema'], m['revision'], m['description']),
                         (sheets.NORMALIZED_SCHEMA, sheets.NORMALIZED_REVISION, sheets.NORMALIZED_NOTE))
        self.assertEqual(m['copy_policy']['target_icc_sha256'], hashlib.sha256(target).hexdigest())
        self.assertEqual(set(m['runtime']), {'pillow', 'littlecms'})
        refs = [(v['id'], r) for v in d['variant_group']['variants'] for r in v['identity']['references']]
        self.assertEqual([(o['variant'], o['ref_id'], o['path'], o['sha256']) for o in m['originals']],
                         [(vid, r['id'], r['path'], r['sha256']) for vid, r in refs])
        self.assertEqual([o['sha256'] for o in m['originals']], [x['sha256'] for x in d['product_inputs']])
        self.assertEqual([o['source_profile'] for o in m['originals']],
                         ['embedded', 'assumed_srgb_profileless', 'embedded', 'embedded', 'embedded',
                          'assumed_srgb_profileless', 'embedded', 'embedded'])
        self.assertEqual([o['icc_sha256'] for o in m['originals']],
                         [hashlib.sha256(p).hexdigest() if p else None for p, *_ in sum(MIXED, [])])
        self.assertEqual([v['originals'] for v in m['variants']], [[0, 1], [2, 3], [4, 5], [6, 7]])
        sizes = {BIG: [256, 171], TALL: [171, 256], SMALL: [40, 30]}
        for o, c, (icc, native, mode) in zip(m['originals'], m['copies'], sum(MIXED, [])):
            self.assertEqual((c['size'], c['mode'], c['resampled'], c['colour_transformed']),
                             (sizes[native], mode, native != SMALL, icc is not None))
            with Image.open(folder / c['path']) as im, Image.open(root / o['path']) as src:
                im.load()
                self.assertEqual((im.format, im.info.get('icc_profile'), hashlib.sha256(im.tobytes()).hexdigest(),
                                  sha(folder / c['path'])), ('PNG', target, c['pixel_sha256'], c['sha256']))
                self.assertLessEqual(max(im.size), EDGE)
                if native == SMALL and mode == 'RGBA':
                    self.assertEqual(im.getchannel('A').tobytes(), src.getchannel('A').tobytes())  # alpha untouched
                if native == SMALL and icc is None:
                    self.assertEqual(im.tobytes(), src.tobytes())  # profileless: assumed sRGB, no transform, no resize
        self.assertEqual([[t['original'] for t in s['tiles']] for s in m['sheets']], [[0, 1, 2], [3, 4, 5], [6, 7]])
        for s in m['sheets']:
            with Image.open(folder / s['path']) as im:
                im.load()
                self.assertEqual((im.mode, im.info.get('icc_profile'), list(im.size)), ('RGBA', target, s['size']))
                blank = im.copy()
                for t in s['tiles']:
                    with Image.open(folder / m['copies'][t['original']]['path']) as c:
                        self.assertEqual(im.crop(t['box']).tobytes(), c.convert('RGBA').tobytes())
                    self.assertEqual(t['copy_sha256'], m['copies'][t['original']]['sha256'])
                    blank.paste(BACKGROUND, t['box'])
                self.assertEqual(set(blank.getdata()), {BACKGROUND})
        got = sheets.model_inputs(d, path, root)
        self.assertEqual([x['sha256'] for x in got], [s['sha256'] for s in m['sheets']])
        self.assertTrue(all(x['input_copies'] == sheets.NORMALIZED_REVISION for x in got))
        again = sheets.stage_normalized(path, root, auth, EDGE, root / 'again')
        self.assertEqual(again['manifest']['sha256'], marker['manifest']['sha256'])  # deterministic bytes
        with self.assertRaisesRegex(ValueError, 'immutable'):
            sheets.stage_normalized(path, root, auth, EDGE, root / 'normalized')
        self.assertEqual(native_hashes(root, d), before)

    @unittest.skipUnless(P3.is_file(), 'Display P3 profile not available on this host')
    def test_wide_gamut_profile_is_actually_converted_and_profileless_is_not(self):
        p3 = P3.read_bytes()
        spec = [[(p3, SMALL, 'RGB', (200, 100, 50)), (None, SMALL, 'RGB', (200, 100, 50))]] * 2
        root, path, d, manifest = self.staged(spec)
        m = json.loads(manifest.read_text())
        with Image.open(manifest.parent / m['copies'][0]['path']) as tagged, \
                Image.open(manifest.parent / m['copies'][1]['path']) as plain:
            self.assertNotEqual(tagged.getpixel((0, 0)), (200, 100, 50))
            self.assertEqual(plain.getpixel((0, 0)), (200, 100, 50))

    def test_request_sends_three_normalized_sheets_then_creative_then_guide_and_maps_every_variant(self):
        root, path, d, manifest = self.staged()
        m = json.loads(manifest.read_text())
        body, _, _, _ = InputSheetTests.compile(self, root, path, d)
        self.assertEqual([x['use'] for x in body['model_inputs']], IDENTITY_ONLY)
        sheets.require_count(body['model_inputs'])
        self.assertEqual(body['input_sheets'], d['input_sheets'])
        where = {t['original']: f"{s['index']}.{t['tile']}" for s in m['sheets'] for t in s['tiles']}
        groups = '|'.join(','.join(where[i] for i in v['originals']) for v in m['variants'])
        lines = gen.prompt({**d, **LIMITS}, NAME, body['model_inputs'], FRAMING).splitlines()
        self.assertIn(sheets.SHOW.format(4, groups), lines)
        self.assertLessEqual(len(' '.join(lines).split()), 150)

    def test_authorization_must_cover_job_role_counts_edge_and_srgb(self):
        root = self.project()
        path, d = normalized_group(root, MIXED)
        cover = 'does not explicitly cover'
        cases = ((dict(schema='other-receipt'), cover), (dict(reply='  '), cover), (dict(job='2026-10-15-midday'), cover),
                 (dict(roles=['studio_alt']), cover), (dict(variants=5), cover), (dict(authentic_originals=7), cover),
                 (dict(max_edge=512), cover), (dict(max_edge='256'), cover), (dict(colour_normalization='Display P3'), cover),
                 (dict(colour_normalization=DROP), cover), (dict(model_input_only=False), cover),
                 (dict(native_originals_preserved=DROP), cover))
        for override, message in cases:
            with self.subTest(override=override), self.assertRaisesRegex(ValueError, message):
                sheets.stage_normalized(path, root, receipt(root, d, **override), EDGE, root / 'out')
        with self.assertRaisesRegex(ValueError, 'authorization missing'):
            sheets.stage_normalized(path, root, root / 'absent.json', EDGE, root / 'out')
        with self.assertRaisesRegex(ValueError, 'explicit integer max_edge'):
            sheets.stage_normalized(path, root, receipt(root, d, max_edge=4096), 4096, root / 'out')
        self.assertFalse((root / 'out').exists())

    def test_focus_role_and_single_identity_are_refused(self):
        root = self.project()
        path, d = normalized_group(root, [[(PROFILES[0], SMALL, 'RGB')] * 3 + [(PROFILES[1], SMALL, 'RGB')] * 3,
                                          [(None, SMALL, 'RGB')]], role='studio')
        with self.assertRaisesRegex(ValueError, 'applies only to grouped roles'):
            sheets.stage_normalized(path, root, receipt(root, d, role='studio'), EDGE, root / 'out')
        plain = without(d, 'variant_group')
        path.write_text(json.dumps(plain))
        with self.assertRaisesRegex(ValueError, 'applies only to variant_group'):
            sheets.stage_normalized(path, root, receipt(root, d, role='studio'), EDGE, root / 'out')
        self.assertFalse((root / 'out').exists())

    def test_unreadable_or_non_rgb_profiles_and_unsupported_modes_fail_without_writing(self):
        from PIL import ImageCms
        lab = ImageCms.ImageCmsProfile(ImageCms.createProfile('LAB')).tobytes()
        orientation = Image.Exif()
        orientation[0x0112] = 6
        rest = [(PROFILES[1], SMALL, 'RGB')] * 4
        cases = (([(b'not-an-icc-profile', SMALL, 'RGB')], None, 'unreadable; refused, never stripped'),
                 ([(lab, SMALL, 'RGB')], None, 'not an RGB colour space'),
                 ([(None, SMALL, 'L')], None, 'mode L refused'),
                 ([(None, SMALL, 'CMYK')], None, 'mode CMYK refused'),
                 ([(None, SMALL, 'RGB')], orientation.tobytes(), 'EXIF orientation'))
        for first, exif, message in cases:
            with self.subTest(message=message):
                root = self.project()
                path, d = normalized_group(root, [first, rest], exif=exif)
                with self.assertRaisesRegex(ValueError, message):
                    sheets.stage_normalized(path, root, receipt(root, d), EDGE, root / 'out')
                self.assertFalse((root / 'out').exists())

    def test_replay_rejects_tampered_copies_sheets_manifest_sources_receipt_and_marker(self):
        def resave(folder, name, edit=None, icc=None):
            file = folder / name
            with Image.open(file) as im:
                im = im.copy()
            if edit:
                edit(im)
            im.save(file, icc_profile=icc or sheets.srgb_profile())

        def flip(im):
            im.putpixel((0, 0), tuple(255 - v for v in im.getpixel((0, 0))[:3]) + im.getpixel((0, 0))[3:])

        def drop_variant(root, d, manifest):
            d['variant_group']['variants'].pop()
            d['product_inputs'] = d['product_inputs'][:-2]

        cases = (
            (lambda root, d, m: resave(m.parent, 'copies/copy-001.png', flip), 'Normalized copy 1 pixels or profile differ'),
            (lambda root, d, m: resave(m.parent, 'copies/copy-001.png', icc=PROFILES[3]), 'Normalized copy 1 pixels or profile differ'),
            (lambda root, d, m: (m.parent / 'copies/copy-002.png').unlink(), 'Normalized copy 2 missing'),
            (lambda root, d, m: resave(m.parent, 'sheet-2.png', flip), 'Input sheet 2 pixels differ'),
            (lambda root, d, m: self.repin(d, m, lambda x: x['originals'][3].update(sha256='0' * 64)), 'manifest differs'),
            (lambda root, d, m: self.repin(d, m, lambda x: x['runtime'].update(littlecms='0.0')), 'manifest differs'),
            (lambda root, d, m: self.repin(d, m, lambda x: x['copies'][0].update(icc_sha256='0' * 64)), 'manifest differs'),
            (lambda root, d, m: m.write_text(m.read_text() + ' '), 'manifest bytes changed'),
            (lambda root, d, m: picture(BIG, 99, 'RGB').save(root / 'n2-0.png', icc_profile=PROFILES[1]), 'original bytes changed'),
            (lambda root, d, m: (root / 'normalized-receipt.json').write_text('{}'), 'authorization bytes changed'),
            (lambda root, d, m: d['input_sheets']['copies'].update(max_edge=300), 'does not explicitly cover'),
            (lambda root, d, m: d['input_sheets']['copies'].update(colour='Display P3'), 'requires {revision, copies: {max_edge, colour: sRGB}'),
            (lambda root, d, m: d['input_sheets'].update(note='lossless'), 'requires {revision, copies: {max_edge, colour: sRGB}'),
            (drop_variant, 'does not explicitly cover'),
            (lambda root, d, m: d.update(input_sheets={'revision': sheets.REVISION, 'manifest': d['input_sheets']['manifest']}),
             'distinct colour profiles exceed 3 sheets'),
            (lambda root, d, m: d.update(input_sheets={**d['input_sheets'], 'revision': sheets.COPY_REVISION}),
             'requires {revision, copies: {max_edge}'),
        )
        for mutate, message in cases:
            root, path, d, manifest = self.staged()
            mutate(root, d, manifest)
            with self.subTest(message=message), self.assertRaisesRegex(ValueError, message):
                sheets.model_inputs(d, path, root)


if __name__ == '__main__':
    unittest.main()

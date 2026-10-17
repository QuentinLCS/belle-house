"""automatic-input-copies-r1: standing-policy stage-auto for grouped bag/jewellery roles.

Arithmetic tests use the real Chiquito (90 originals, 3 ICC) and Bambino (109 originals, 5 profile keys) header
sizes probed read-only on 14 October 2026; staging tests use small real images with a lowered sheet cap, so no
production-sized canvas is ever allocated. The four existing revisions keep their own suites unchanged."""
import hashlib, json, os, sys, tempfile, unittest
from pathlib import Path
from unittest.mock import patch
from PIL import Image
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import input_sheets as sheets
import primary_object_generation as gen
import tests.test_input_sheets as r1tests  # module import: its TestCases are not re-collected here
from tests.test_input_copies import A, B, authorize, grouped
from tests.test_input_copies import ANTIGONA as FAKE_ICC_ANTIGONA  # fixture bytes, not parseable ICC profiles
from tests.test_input_sheets import IDENTITY_ONLY, PROFILES, normalized_group, receipt
from tests.test_variant_group import FRAMING, LIMITS, NAME, contract

QUOTE = ('when copies are too big, fix it automatically rather than asking everytime, same method here, '
         'use opus for code changes and review with gpt')
CHIQUITO = [(2445, 3260, 'RGB', 0, 6), (1094, 1237, 'RGB', 1, 5), (2445, 3260, 'RGB', 0, 5), (2000, 2000, 'RGB', 0, 6), (1094, 1237, 'RGB', 1, 5), (2445, 3260, 'RGB', 0, 6), (683, 1024, 'RGB', 0, 3), (2445, 3260, 'RGB', 0, 11), (1500, 1500, 'RGB', 2, 8), (1500, 2000, 'RGB', 2, 4), (2000, 2000, 'RGB', 0, 3), (2445, 3260, 'RGB', 0, 2), (2445, 3261, 'RGB', 0, 3), (2445, 3260, 'RGB', 0, 1), (2444, 3260, 'RGB', 0, 1), (2445, 3261, 'RGB', 0, 3), (2445, 3260, 'RGB', 0, 6), (1120, 1120, 'RGBA', 0, 3), (1867, 2800, 'RGB', 0, 6), (1120, 1120, 'RGBA', 0, 3)]
BAMBINO = [(2445, 3260, 'RGB', 0, 30), (1000, 1350, 'RGB', 1, 4), (560, 746, 'RGB', 2, 1), (560, 746, 'RGB', 3, 1), (560, 746, 'RGB', 2, 4), (560, 746, 'RGB', 3, 1), (1400, 1000, 'RGB', 1, 2), (794, 566, 'RGB', 1, 1), (800, 570, 'RGB', 1, 2), (1500, 2100, 'RGB', 0, 5), (868, 906, 'RGBA', 0, 1), (1638, 2048, 'RGB', 4, 1), (1536, 2048, 'RGB', 4, 4), (1500, 2100, 'RGB', 0, 6), (881, 1175, 'RGB', 1, 2), (2445, 3260, 'RGB', 1, 2), (2445, 3260, 'RGB', 0, 6), (2445, 3260, 'RGB', 1, 5), (1000, 1334, 'RGB', 0, 4), (1000, 1333, 'RGB', 0, 1), (1000, 1334, 'RGB', 0, 10), (1000, 1500, 'RGB', 1, 3), (1500, 2100, 'RGB', 0, 5), (1000, 1350, 'RGB', 1, 4), (1067, 1600, 'RGB', 1, 2), (1067, 1600, 'RGB', 0, 2)]

SMALL3 = [[(PROFILES[0], (120, 90), 'RGB'), (PROFILES[1], (90, 120), 'RGBA')],
          [(PROFILES[2], (100, 100), 'RGB'), (PROFILES[0], (60, 80), 'RGB')]]  # 4 originals, 3 profiles
FIVE = [[(PROFILES[0], (120, 90), 'RGB'), (PROFILES[1], (90, 120), 'RGBA')],
        [(PROFILES[2], (100, 100), 'RGB'), (PROFILES[3], (60, 80), 'RGB')],
        [(PROFILES[4], (70, 70), 'RGB'), (None, (50, 40), 'RGBA')]]  # 6 originals, 6 profile keys


def valid(spec):
    """The Antigona-shaped fixture with its two fixture profile byte strings replaced by two distinct valid RGB profiles."""
    swap = {A: PROFILES[0], B: PROFILES[1]}
    return [[(swap.get(icc, icc), *rest) for icc, *rest in variant] for variant in spec]


ANTIGONA = valid(FAKE_ICC_ANTIGONA)


def expand(rle):
    out = []
    for w, h, mode, profile, count in rle:
        out += [((w, h), mode, b'profile-%d' % profile)] * count
    return out


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def policy(root, **change):
    receipt = {'schema': sheets.POLICY_SCHEMA, 'policy': sheets.AUTO_REVISION, 'exact_user_reply': QUOTE,
               'effective_from': '2026-10-14', 'scope': json.loads(json.dumps(sheets.AUTO_SCOPE))}
    receipt.update(change)
    path = root / sheets.POLICY_PATH
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(receipt))
    return path


def tree(root):
    return {str(p.relative_to(root)): (p.stat().st_mtime_ns, sha(p)) for p in sorted(root.rglob('*')) if p.is_file()}


class ArithmeticTests(unittest.TestCase):
    def decide(self, rle, budget):
        rows = expand(rle)
        with patch.object(sheets.Image, 'new', side_effect=AssertionError('no canvas during the decision')):
            return sheets._decide([r[0] for r in rows], [r[1] for r in rows], [r[2] for r in rows], budget)

    def test_chiquito_keeps_icc_and_picks_the_largest_fitting_integer_edge(self):
        strategy, edge, chunks, d = self.decide(CHIQUITO, 3)
        self.assertEqual(len(sum(chunks, [])), 90)
        self.assertEqual(sorted(sum(chunks, [])), list(range(90)))  # every original once, none dropped
        self.assertEqual((strategy, edge, [len(c) for c in chunks]), ('copies', 730, [68, 10, 12]))
        self.assertEqual(d['native_sheet_pixels'], [578440750, 17413704, 31588480])  # matches the blocker evidence
        self.assertLessEqual(max(d['sheet_pixels']), sheets.AUTO_SHEET_PIXELS)
        self.assertGreater(max(d['next_larger_edge_sheet_pixels']), sheets.AUTO_SHEET_PIXELS)  # 731 overflows
        self.assertEqual(d['next_larger_edge_sheet_pixels'], sheets._fit([r[0] for r in expand(CHIQUITO)], chunks, 731))
        # the scout's 1024/768 fail and 720 fits; the ladder 1024/768/512/256 would have halved the area at 512
        rows = [r[0] for r in expand(CHIQUITO)]
        self.assertEqual(sheets._fit(rows, chunks, 1024)[0], 76523520)
        self.assertEqual(sheets._fit(rows, chunks, 720)[0], 38949120)

    def test_chiquito_normalizes_only_when_its_three_profiles_exceed_a_smaller_budget(self):
        strategy, edge, chunks, d = self.decide(CHIQUITO, 2)
        self.assertEqual((strategy, edge, [len(c) for c in chunks], d['native_sheet_pixels']), ('normalized', 866, [45, 45], None))

    def test_bambino_needs_srgb_and_fits_at_1024_in_three_even_sheets(self):
        strategy, edge, chunks, d = self.decide(BAMBINO, 3)
        self.assertEqual((strategy, edge, [len(c) for c in chunks]), ('normalized', 1024, [37, 36, 36]))
        self.assertEqual((d['distinct_profiles'], d['next_larger_edge_sheet_pixels']), (5, None))
        self.assertEqual(sum(chunks, []), list(range(109)))

    def test_cap_equality_accepts_and_one_pixel_over_moves_on(self):
        rows = [((1000, 1000), 'RGB', None)] * 4
        sizes, modes, icc = [r[0] for r in rows], [r[1] for r in rows], [r[2] for r in rows]
        native = sheets._fit(sizes, sheets._partition(icc, 3), None)
        with patch.object(sheets, 'AUTO_SHEET_PIXELS', max(native)):
            self.assertEqual(sheets._decide(sizes, modes, icc, 3)[0], 'native')
        with patch.object(sheets, 'AUTO_SHEET_PIXELS', max(native) - 1):
            strategy, edge, chunks, _ = sheets._decide(sizes, modes, icc, 3)
            self.assertEqual(strategy, 'copies')
            self.assertLessEqual(max(sheets._fit(sizes, chunks, edge)), max(native) - 1)
            self.assertGreater(max(sheets._fit(sizes, chunks, edge + 1)), max(native) - 1)

    def test_no_edge_fits_is_infeasible_and_unsupported_modes_are_terminal(self):
        rows = [((4000, 4000), 'RGB', None)] * 12
        with patch.object(sheets, 'AUTO_SHEET_PIXELS', 1000):
            with self.assertRaises(sheets.Infeasible):
                sheets._decide([r[0] for r in rows], [r[1] for r in rows], [r[2] for r in rows], 3)
        with patch.object(sheets, 'AUTO_SHEET_PIXELS', 1000):
            with self.assertRaisesRegex(ValueError, 'mode P is refused, never converted') as caught:
                sheets._decide([(4000, 4000)] * 2, ['RGB', 'P'], [None, None], 3)
            self.assertNotIsInstance(caught.exception, sheets.Infeasible)
        with self.assertRaisesRegex(ValueError, 'normalized copies accept only RGB/RGBA; mode L') as caught:
            sheets._decide([(10, 10)] * 4, ['RGB', 'L', 'RGB', 'RGB'], [b'a', b'b', b'c', b'd'], 3)
        self.assertNotIsInstance(caught.exception, sheets.Infeasible)

    def test_greyscale_originals_keep_no_gray_profile_on_native_or_copied_sheets(self):
        for mode in ('L', 'LA'):
            with self.subTest(mode), self.assertRaisesRegex(ValueError, 'GRAY profile cannot keep it on an RGBA sheet'):
                sheets._decide([(10, 10)] * 2, [mode, 'RGB'], [b'gray', b'rgb'], 3)  # native: each keeps its own profile
        with patch.object(sheets, 'AUTO_SHEET_PIXELS', 1000), self.assertRaisesRegex(ValueError, 'GRAY profile'):
            sheets._decide([(4000, 4000)] * 2, ['L', 'L'], [b'gray', b'gray'], 3)  # copies too
        self.assertEqual(sheets._decide([(10, 10)] * 2, ['L', 'RGB'], [None, b'rgb'], 3)[0], 'native')  # no profile: allowed


class AutomaticInputCopyTests(unittest.TestCase):
    def project(self):
        td = tempfile.TemporaryDirectory()
        self.addCleanup(td.cleanup)
        return Path(td.name)

    def compile(self, root, path, d):
        return r1tests.InputSheetTests.compile(self, root, path, d)

    def auto(self, root, path, out='auto-out'):
        marker = sheets.stage_auto(path, root, root / out)
        d = json.loads(path.read_text())
        d['input_sheets'] = marker
        path.write_text(json.dumps(d))
        return d, root / out / 'manifest.json'

    def test_direct_originals_fit_returns_no_marker_and_writes_nothing(self):
        root = self.project()
        path, d = grouped(root, [[(None, (10, 10))], [(None, (12, 10))], [(None, (10, 12))]], fmt='PNG')  # 3 + creative + guide
        policy(root)
        before = tree(root)
        self.assertIsNone(sheets.stage_auto(path, root))
        self.assertEqual(tree(root), before)

    def test_native_sheets_equal_r1_lossless_layout_and_request_maps_every_variant(self):
        root = self.project()
        path, d = grouped(root, ANTIGONA, fmt='PNG')
        policy(root)
        originals = {r['path']: sha(root / r['path']) for v in d['variant_group']['variants'] for r in v['identity']['references']}
        d, manifest = self.auto(root, path)
        self.assertEqual(d['input_sheets']['choice'], {'strategy': 'native', 'max_edge': None})
        m = json.loads(manifest.read_text())
        self.assertEqual((m['schema'], m['revision'], m['copies'], m['copy_policy']), (sheets.AUTO_SCHEMA, sheets.AUTO_REVISION, [], None))
        self.assertEqual(m['policy'], {'path': sheets.POLICY_PATH, 'sha256': sha(root / sheets.POLICY_PATH)})
        self.assertFalse((manifest.parent / 'copies').exists())
        r1, canvases = sheets._expected({k: v for k, v in d.items() if k != 'input_sheets'}, root, path, sheets.REVISION)
        self.assertEqual([[t['original'] for t in s['tiles']] for s in m['sheets']],
                         [[t['original'] for t in s['tiles']] for s in r1['sheets']])
        for s, (canvas, icc) in zip(m['sheets'], canvases):
            with Image.open(manifest.parent / s['path']) as im:
                self.assertEqual((im.tobytes(), im.info.get('icc_profile')), (canvas.tobytes(), icc))
        self.assertEqual([(o['path'], o['sha256']) for o in m['originals']], [(x['path'], x['sha256']) for x in d['product_inputs']])
        body, _, _, _ = self.compile(root, path, d)
        self.assertEqual([x['use'] for x in body['model_inputs']], IDENTITY_ONLY)
        sheets.require_count(body['model_inputs'])
        self.assertEqual({x.get('input_strategy') for x in body['model_inputs'][:3]}, {'native'})
        clause = sheets.clause(d, body['model_inputs'])
        r1_inputs = [{'index': i + 1, **{k: x[k] for k in ('tiles',)}} for i, x in enumerate(body['model_inputs'][:3])]
        self.assertEqual(clause, sheets.clause({**d, 'input_sheets': {'revision': sheets.REVISION}}, r1_inputs))
        self.assertIn(clause, gen.prompt({**d, **LIMITS}, NAME, body['model_inputs'], FRAMING).splitlines())
        self.assertEqual({r['path']: sha(root / r['path']) for v in d['variant_group']['variants'] for r in v['identity']['references']}, originals)

    def test_copies_strategy_matches_smaller_copies_r1_at_the_largest_fitting_edge(self):
        root = self.project()
        path, d = grouped(root, ANTIGONA)
        policy(root)
        native = sheets._plan(d, path, root)['decision']['native_sheet_pixels']
        cap = max(native) // 2
        with patch.object(sheets, 'AUTO_SHEET_PIXELS', cap):
            d2, manifest = self.auto(root, path)
            m = json.loads(manifest.read_text())
            edge = d2['input_sheets']['choice']['max_edge']
            self.assertEqual(d2['input_sheets']['choice']['strategy'], 'copies')
            self.assertEqual(m['decision']['max_edge'], edge)
            self.assertLessEqual(max(m['decision']['sheet_pixels']), cap)
            self.assertGreater(max(m['decision']['next_larger_edge_sheet_pixels']), cap)
            self.assertEqual(m['copy_policy'], {'max_edge': edge, **sheets.COPY_POLICY})
            got = sheets.model_inputs(d2, path, root)
            self.assertEqual(len(got), 3)
        # the scoped explicit route at the same edge yields the same copy pixels, ICC and sheets
        explicit = sheets.stage_copies(path, root, authorize(root, d), edge, root / 'explicit')
        e = json.loads((root / 'explicit' / 'manifest.json').read_text())
        self.assertTrue(explicit)
        for a, b in zip(m['copies'], e['copies']):
            with Image.open(manifest.parent / a['path']) as x, Image.open(root / 'explicit' / b['path']) as y:
                self.assertEqual((x.mode, x.size, x.info.get('icc_profile'), x.tobytes()), (y.mode, y.size, y.info.get('icc_profile'), y.tobytes()))
        for a, b in zip(m['sheets'], e['sheets']):
            self.assertEqual(([t['box'] for t in a['tiles']], a['size']), ([t['box'] for t in b['tiles']], b['size']))
            with Image.open(manifest.parent / a['path']) as x, Image.open(root / 'explicit' / b['path']) as y:
                self.assertEqual(x.tobytes(), y.tobytes())

    def test_normalized_strategy_only_above_the_profile_budget_matches_normalized_r1(self):
        root = self.project()
        path, d = normalized_group(root, FIVE)
        policy(root)
        d2, manifest = self.auto(root, path)
        m = json.loads(manifest.read_text())
        self.assertEqual(d2['input_sheets']['choice'], {'strategy': 'normalized', 'max_edge': 1024})
        self.assertEqual((m['decision']['distinct_profiles'], m['decision']['native_sheet_pixels']), (6, None))
        self.assertEqual([o['source_profile'] for o in m['originals']], ['embedded'] * 5 + ['assumed_srgb_profileless'])
        self.assertEqual([c['colour_transformed'] for c in m['copies']], [True] * 5 + [False])
        self.assertTrue(all(not c['resampled'] for c in m['copies']))  # never upscaled
        auth = receipt(root, d, max_edge=1024)
        sheets.stage_normalized(path, root, auth, 1024, root / 'explicit')
        e = json.loads((root / 'explicit' / 'manifest.json').read_text())
        for a, b in zip(m['copies'], e['copies']):
            with Image.open(manifest.parent / a['path']) as x, Image.open(root / 'explicit' / b['path']) as y:
                self.assertEqual((x.mode, x.info.get('icc_profile'), x.tobytes()), (y.mode, y.info.get('icc_profile'), y.tobytes()))
        self.assertEqual(len(sheets.model_inputs(d2, path, root)), 3)
        # three profiles fit the default budget: ICC kept, never normalized merely because copies exist
        root3 = self.project()
        path3, _ = normalized_group(root3, SMALL3)
        policy(root3)
        self.assertEqual(sheets._plan(json.loads(path3.read_text()), path3, root3)['strategy'], 'native')

    def test_non_product_inputs_shrink_the_sheet_budget_or_refuse(self):
        root = self.project()
        path, d = normalized_group(root, SMALL3)
        policy(root)
        d['drive_reference_review'] = {**d.get('drive_reference_review', {}), 'selected_file_ids': ['a', 'b']}
        plan = sheets._plan(d, path, root)
        self.assertEqual((plan['decision']['sheet_budget'], plan['strategy'], len(plan['chunks'])), (2, 'normalized', 2))
        self.assertEqual(plan['decision']['non_product_inputs'], {'creative': 2, 'guide': 1, 'edit_source': 0})
        d['edit_source'] = {}
        self.assertEqual(sheets._plan(d, path, root)['decision']['sheet_budget'], 1)
        d['drive_reference_review']['selected_file_ids'] = ['a', 'b', 'c']
        with self.assertRaisesRegex(ValueError, '5 non-product inputs leave no room') as caught:
            sheets._plan(d, path, root)
        self.assertNotIsInstance(caught.exception, sheets.Infeasible)

    def test_policy_must_be_the_exact_adopted_receipt_at_its_fixed_path(self):
        root = self.project()
        path, d = grouped(root, ANTIGONA, fmt='PNG')
        cases = {'missing': None, 'schema': {'schema': 'scoped-user-instruction-receipt-r1'},
                 'policy': {'policy': sheets.COPY_REVISION}, 'reply': {'exact_user_reply': ' '},
                 'scope': {'scope': {**sheets.AUTO_SCOPE, 'sheet_max_pixels': 80_000_000}},
                 'bool': {'scope': {**sheets.AUTO_SCOPE, 'model_input_only': 1}},
                 'extra': {'note': 'x'}}
        for name, change in cases.items():
            with self.subTest(name=name):
                target = root / sheets.POLICY_PATH
                if change is None:
                    target.unlink(missing_ok=True)
                else:
                    policy(root, **change)
                with self.assertRaisesRegex(ValueError, 'standing policy'):
                    sheets.stage_auto(path, root, root / 'auto-out')
                self.assertFalse((root / 'auto-out').exists())
        # a valid receipt elsewhere is ignored; only POLICY_PATH counts
        policy(root).rename(root / 'elsewhere.json')
        with self.assertRaisesRegex(ValueError, 'standing policy missing'):
            sheets.stage_auto(path, root, root / 'auto-out')
        # the standing policy never authorizes the scoped routes
        (root / sheets.POLICY_PATH).parent.mkdir(parents=True, exist_ok=True)
        with self.assertRaisesRegex(ValueError, 'authorization does not explicitly cover'):
            sheets.stage_copies(path, root, policy(root), 256, root / 'copies')

    def test_focus_identity_and_marked_contracts_are_refused(self):
        root = self.project()
        policy(root)
        path, d = grouped(root, ANTIGONA, role='studio')
        with self.assertRaisesRegex(ValueError, 'covers only grouped roles; focus role studio'):
            sheets.stage_auto(path, root)
        single = {k: v for k, v in d.items() if k != 'variant_group'}
        path.write_text(json.dumps(single))
        with self.assertRaisesRegex(ValueError, 'covers only variant_group grouped roles'):
            sheets.stage_auto(path, root)
        path, d = grouped(root, ANTIGONA, fmt='PNG')
        self.auto(root, path)
        with self.assertRaisesRegex(ValueError, 'never restages a contract'):
            sheets.stage_auto(path, root, root / 'again')

    def test_integrity_failures_are_terminal_never_a_smaller_candidate(self):
        def tampered(root, path, d):
            (root / d['product_inputs'][3]['path']).write_bytes(b'changed')

        def truncated(root, path, d):  # header decodes, pixel data does not; hashes re-pinned
            name = d['product_inputs'][3]['path']
            data = (root / name).read_bytes()
            (root / name).write_bytes(data[:len(data) // 2])
            new = sha(root / name)
            for v in d['variant_group']['variants']:
                for r in v['identity']['references']:
                    if r['path'] == name:
                        r['sha256'] = new
            d['handbag_identity'] = d['variant_group']['variants'][0]['identity']
            for x in d['product_inputs']:
                if x['path'] == name:
                    x['sha256'] = new
            path.write_text(json.dumps(d))

        def bomb(root, path, d):
            pass

        for name, damage in {'tampered': tampered, 'truncated': truncated, 'bomb': bomb}.items():
            with self.subTest(name=name):
                root = self.project()
                path, d = grouped(root, ANTIGONA, fmt='PNG')
                policy(root)
                damage(root, path, d)
                calls = []
                real = sheets._auto_render
                with patch.object(sheets, '_auto_render', side_effect=lambda *a: calls.append(a[0]['max_edge']) or real(*a)), \
                        patch.object(Image, 'MAX_IMAGE_PIXELS', 100 if name == 'bomb' else Image.MAX_IMAGE_PIXELS):
                    with self.assertRaises(Exception) as caught:
                        sheets.stage_auto(path, root, root / 'auto-out')
                self.assertNotIsInstance(caught.exception, sheets.Infeasible)
                if name == 'bomb':
                    self.assertIsInstance(caught.exception, Image.DecompressionBombError)
                self.assertLessEqual(len(calls), 1)  # never a second candidate
                self.assertFalse((root / 'auto-out').exists())
                self.assertEqual([p.name for p in root.iterdir() if p.name.startswith('.auto-out')], [])
                self.assertFalse((root / 'auto-out.staging-lock').exists())

    def test_profile_and_orientation_refusals_are_terminal(self):
        root = self.project()
        bad = [[(PROFILES[0], (40, 30), 'RGB'), (b'not an icc profile', (40, 30), 'RGB')],
               [(PROFILES[1], (40, 30), 'RGB'), (PROFILES[2], (40, 30), 'RGB')]]
        path, _ = normalized_group(root, bad)
        policy(root)
        with self.assertRaisesRegex(ValueError, 'unreadable; refused, never stripped'):
            sheets.stage_auto(path, root, root / 'auto-out')
        self.assertFalse((root / 'auto-out').exists())
        root = self.project()
        exif = Image.Exif()
        exif[0x0112] = 6
        path, _ = normalized_group(root, FIVE, exif=exif.tobytes())
        policy(root)
        with self.assertRaisesRegex(ValueError, 'EXIF orientation'):
            sheets.stage_auto(path, root, root / 'auto-out')

    def test_malformed_or_mismatched_profiles_are_terminal_on_every_strategy(self):
        cases = {'native': None, 'copies': 'reduced cap', 'normalized': None}
        for strategy in cases:
            with self.subTest(strategy=strategy):
                root = self.project()
                if strategy == 'normalized':  # six distinct keys force normalization; one of them is not a profile
                    bad = [[(PROFILES[0], (40, 30), 'RGB'), (PROFILES[1], (40, 30), 'RGB')],
                           [(PROFILES[2], (40, 30), 'RGB'), (PROFILES[3], (40, 30), 'RGB')],
                           [(PROFILES[4], (40, 30), 'RGB'), (b'not an icc profile', (40, 30), 'RGB')]]
                    path, _ = normalized_group(root, bad)
                else:  # the reviewer's case: six-original variants whose embedded profiles are fixture bytes
                    path, _ = grouped(root, FAKE_ICC_ANTIGONA, fmt='PNG')
                policy(root)
                with patch.object(sheets, 'AUTO_SHEET_PIXELS', 2_000 if cases[strategy] else sheets.AUTO_SHEET_PIXELS), \
                        patch.object(sheets.Image, 'new', side_effect=AssertionError('no canvas before the profile check')), \
                        patch.object(sheets, '_decide', side_effect=AssertionError('no decision before the profile check')):
                    with self.assertRaisesRegex(ValueError, 'embedded ICC profile is unreadable; refused, never stripped') as caught:
                        sheets.stage_auto(path, root, root / 'auto-out')
                self.assertNotIsInstance(caught.exception, sheets.Infeasible)
                self.assertFalse((root / 'auto-out').exists())
                self.assertEqual([p.name for p in root.iterdir() if 'auto-out' in p.name], [])
        # a readable profile of the wrong colour space for the original's mode is refused, not converted
        root = self.project()
        path, _ = grouped(root, [[(PROFILES[0], (40, 30), 'L')] * 3, [(PROFILES[1], (40, 30), 'RGB')] * 3], fmt='PNG')
        policy(root)
        before = {p: sha(p) for p in root.glob('orig-*')}
        with self.assertRaisesRegex(ValueError, 'colour space RGB does not match mode L; refused, never converted'):
            sheets.stage_auto(path, root, root / 'auto-out')
        self.assertEqual({p: sha(p) for p in root.glob('orig-*')}, before)  # originals and their bytes untouched
        self.assertFalse((root / 'auto-out').exists())

    def test_publication_never_replaces_a_destination_created_during_staging(self):
        root = self.project()
        path, _ = grouped(root, ANTIGONA, fmt='PNG')
        policy(root)
        destination = root / 'auto-out'
        real, seen = sheets._rename_noreplace, {}

        def outsider_first(source, target):
            Path(target).mkdir()  # an empty directory created by someone else right before publication
            seen['inode'] = os.stat(target).st_ino
            return real(source, target)

        with patch.object(sheets, '_rename_noreplace', side_effect=outsider_first):
            with self.assertRaisesRegex(ValueError, 'appeared while staging; it is left untouched and nothing is overwritten'):
                sheets.stage_auto(path, root, destination)
        self.assertEqual((os.stat(destination).st_ino, list(destination.iterdir())), (seen['inode'], []))
        self.assertEqual(sorted(p.name for p in root.iterdir() if 'auto-out' in p.name), ['auto-out'])  # no temp, no lock
        destination.rmdir()  # reconciled by its owner: a later stage publishes normally
        self.assertTrue(sheets.stage_auto(path, root, destination))
        self.assertTrue((destination / 'manifest.json').is_file())

    def test_exclusive_rename_primitive_refuses_existing_targets_and_unknown_platforms(self):
        root = self.project()
        for name, setup in (('empty', lambda p: p.mkdir()), ('full', lambda p: (p.mkdir(), (p / 'keep').write_text('x'))),
                            ('file', lambda p: p.write_text('x'))):
            with self.subTest(target=name):
                source, target = root / f'src-{name}', root / f'dst-{name}'
                source.mkdir()
                (source / 'payload').write_text('new')
                setup(target)
                inode = os.stat(target).st_ino
                with self.assertRaisesRegex(ValueError, 'left untouched'):
                    sheets._rename_noreplace(source, target)
                self.assertEqual((os.stat(target).st_ino, (source / 'payload').read_text()), (inode, 'new'))
        source, target = root / 'src-ok', root / 'dst-ok'
        source.mkdir()
        sheets._rename_noreplace(source, target)
        self.assertTrue(target.is_dir() and not source.exists())
        with patch.object(sheets.sys if hasattr(sheets, 'sys') else __import__('sys'), 'platform', 'sunos5'):
            with self.assertRaisesRegex(ValueError, 'No exclusive no-replace rename on this platform'):
                sheets._rename_noreplace(root / 'dst-ok', root / 'elsewhere')
        self.assertTrue(target.is_dir())

    def test_publication_is_atomic_exclusive_and_immutable(self):
        root = self.project()
        path, d = grouped(root, ANTIGONA, fmt='PNG')
        policy(root)
        real, seen = sheets._png, []

        def fail_second_sheet(image, icc):
            seen.append(image.size)
            if len(seen) == 2:
                raise OSError('disk full')
            return real(image, icc)

        with patch.object(sheets, '_png', side_effect=fail_second_sheet):
            with self.assertRaisesRegex(OSError, 'disk full'):
                sheets.stage_auto(path, root, root / 'auto-out')
        self.assertEqual(sorted(p.name for p in root.iterdir() if 'auto-out' in p.name), [])
        (root / 'auto-out.staging-lock').write_text('')
        with self.assertRaisesRegex(ValueError, 'another stage holds this destination'):
            sheets.stage_auto(path, root, root / 'auto-out')
        (root / 'auto-out.staging-lock').unlink()
        (root / 'auto-out').mkdir()
        with self.assertRaisesRegex(ValueError, 'immutable'):
            sheets.stage_auto(path, root, root / 'auto-out')
        with self.assertRaisesRegex(ValueError, 'outside the project'):
            sheets.stage_auto(path, root, Path(tempfile.gettempdir()) / 'escape-auto-out')

    def test_streaming_allocates_one_bounded_canvas_per_sheet_and_decodes_each_original_once(self):
        root = self.project()
        path, d = grouped(root, ANTIGONA)
        policy(root)
        cap = max(sheets._plan(d, path, root)['decision']['native_sheet_pixels']) // 2
        news, decodes, real_new, real_native = [], [], Image.new, sheets._native
        with patch.object(sheets, 'AUTO_SHEET_PIXELS', cap), \
                patch.object(sheets.Image, 'new', side_effect=lambda mode, size, *a: news.append(size) or real_new(mode, size, *a)), \
                patch.object(sheets, '_native', side_effect=lambda p, s: decodes.append(p) or real_native(p, s)):
            with patch.object(sheets, '_decode', side_effect=AssertionError('native decode not expected')):
                sheets._plan(d, path, root)
                self.assertEqual((news, decodes), ([], []))  # the decision allocates and decodes nothing
                sheets.stage_auto(path, root, root / 'auto-out')
        self.assertEqual(len(news), 3)
        self.assertTrue(all(w * h <= cap for w, h in news))
        self.assertEqual(len(decodes), 35)
        self.assertEqual(len(set(decodes)), 35)

    def test_replay_is_read_only_and_rejects_tampering_noncanonical_choice_and_runtime(self):
        root = self.project()
        path, d = grouped(root, ANTIGONA)
        policy(root)
        cap = max(sheets._plan(d, path, root)['decision']['native_sheet_pixels']) // 2
        with patch.object(sheets, 'AUTO_SHEET_PIXELS', cap):
            d, manifest = self.auto(root, path)
            before = tree(root)
            first = sheets.model_inputs(d, path, root)
            self.assertEqual(sheets.model_inputs(d, path, root), first)
            self.assertEqual(tree(root), before)  # strictly read-only
            folder = manifest.parent
            edge = d['input_sheets']['choice']['max_edge']

            def expect(message, contract=None):
                with self.assertRaisesRegex(ValueError, message):
                    sheets.model_inputs(contract or d, path, root)

            expect('marker choice differs', {**d, 'input_sheets': {**d['input_sheets'], 'choice': {'strategy': 'copies', 'max_edge': edge - 1}}})
            expect('marker choice differs', {**d, 'input_sheets': {**d['input_sheets'], 'choice': {'strategy': 'normalized', 'max_edge': edge}}})
            expect('requires', {**d, 'input_sheets': {**d['input_sheets'], 'extra': 1}})
            with patch.object(sheets, '_runtime', return_value={'pillow': '0', 'littlecms': '0'}):
                expect('manifest differs')
            copy = folder / 'copies' / 'copy-001.png'
            saved = copy.read_bytes()
            with Image.open(copy) as im:
                im.load()
                im.putpixel((0, 0), (255, 1, 2))
                im.save(copy, icc_profile=im.info.get('icc_profile'))
            expect('copies/copy-001.png pixels or profile differ')
            copy.write_bytes(saved)
            (folder / 'sheet-2.png').rename(folder / 'moved.png')
            expect('sheet-2.png missing')
            (folder / 'moved.png').rename(folder / 'sheet-2.png')
            outside = Path(tempfile.mkdtemp()) / 'sheet-2.png'
            self.addCleanup(outside.unlink, missing_ok=True)
            outside.write_bytes((folder / 'sheet-2.png').read_bytes())
            (folder / 'sheet-2.png').rename(folder / 'moved.png')
            (folder / 'sheet-2.png').symlink_to(outside)  # identical bytes, but a link out of the project
            expect('sheet-2.png missing, a link or outside project')
            (folder / 'sheet-2.png').unlink()
            (folder / 'moved.png').rename(folder / 'sheet-2.png')
            data = json.loads(manifest.read_text())
            data['originals'][0]['variant'] = 'v2'
            manifest.write_text(json.dumps(data))
            d['input_sheets']['manifest']['sha256'] = sha(manifest)
            expect('manifest differs')
        policy(root, effective_from='2026-10-15')
        expect('standing policy pin differs')
        (root / sheets.POLICY_PATH).unlink()
        expect('standing policy missing')

    def test_existing_markers_keep_their_routes(self):
        root = self.project()
        path, d = grouped(root, ANTIGONA, fmt='PNG')
        policy(root)
        d['input_sheets'] = sheets.stage(path, root)
        self.assertEqual(sheets.model_inputs(d, path, root)[0].get('input_copies'), None)
        with self.assertRaisesRegex(ValueError, 'requires {revision: authentic-input-sheets-r1'):
            sheets.model_inputs({**d, 'input_sheets': {**d['input_sheets'], 'revision': 'automatic-input-copies-r0'}}, path, root)


if __name__ == '__main__':
    unittest.main()

"""AGENTS r142: one exact handbag in distinct sourced views (source carousel view_profile handbag-exact-views-r1).

Every test runs in a throwaway root. Live Drive reads are replaced only at the workbook snapshot, mount paths and
Drive-ID boundary; every gate under test is real. No model, provider or network call.
"""
import copy
import json
import shutil
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / 'scripts'))
from PIL import Image, ImageDraw

import assignment_delivery_source
import desktop_delivery as desktop
import drive_delivery as dd
import first_try_delivery as first
import identity_gate
import production_scope as scope
import source_carousel as sc
from tests.test_source_carousel import Store, find_asset, light, line, png, quote

JOB, ORD = '2026-10-26-midday', '2026-10-26-evening'
FID, TAB, SRC, BRIEF = 'workbook-file-id', 'Posting Schedule Sep+Oct 26', '5' * 64, '3' * 64
PRODUCT = 'Jacquemus Le Bisou Chaîne (Small)'
TASK = ('1080×1350 carousel: Bag front, chain detail and side profile. Bright neutral background, original product '
        'colours, readable name, Message Belle House. No faces.')
MARKETER = 'Introduce this new handbag. Messenger CTA. No campaign discount.'
VIEWS = (('front', 'bag-front', 'front', 'Bag front'), ('chain', 'chain-detail', 'chain_detail', 'chain detail'),
         ('side', 'side-profile', 'side', 'side profile'))
# Reference tags as an adopted review records them; only the exact view tag counts.
REFS = (('front', ['front']), ('oblique', ['three_quarter', 'chain_overview', 'oblique_edge']),
        ('chain', ['chain_attachment', 'chain_detail']), ('side', ['side']))
LIGHTS = (light('broad_soft', 'neutral white', ['warm white', 'pale grey']),
          light('hard_raking', 'cool daylight', ['light grey'], ('fill', 'neutral white')),
          light('high_key', 'neutral white', ['bone white']))


def job(job_id, row, slot, product, brief, task, **extra):
    return {'id': job_id, 'source_row': row, 'date': '2026-10-26', 'slot': slot, 'product': product,
            'brief_revision': brief, 'source': {'Product / Topic': product, 'Graphic Designer Task': task,
                                                'Marketer Action': MARKETER},
            'source_file_id': FID, 'source_tab': TAB, 'source_sha256': SRC,
            'source_assignment': {'source_row': row, 'raw_assignment': 'Quentin'}, **extra}


class HandbagEnv(unittest.TestCase):
    ASSETS = ('docs/first-try-delivery-authorization.json', sc.BELLE_HOUSE['black'], sc.BELLE_HOUSE['white'], sc.SERIF)
    REF_IDS = ('front', 'oblique', 'chain', 'side')

    def setUp(self):
        missing = [n for n in self.ASSETS if not any((b / n).is_file() for b in (REPO, *REPO.parents))]
        if missing:
            self.skipTest('needs the gitignored ' + ', '.join(missing))
        # These tests exercise the retired r142 replacement route itself (its view machinery also serves companions);
        # AGENTS r149 refuses it by default (BindingTests.test_r149_holds_a_replacement_view_carousel).
        guard = patch.object(scope, 'REFUSE_REPLACEMENT_VIEW_CAROUSELS', False)
        guard.start()
        self.addCleanup(guard.stop)
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = root = Path(tmp.name).resolve()
        p = patch('drive_reference_review.validate_active_run_inventory', return_value=None)
        p.start()
        self.addCleanup(p.stop)
        self.store = Store(root)
        with self.store.connect() as c:
            dd.init(c)
            desktop.init(c)
        rel = lambda x: str(x.relative_to(root))
        for name in self.ASSETS:
            (root / name).parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(find_asset(name), root / name)
        logos, variants = root / 'assets/brand-logos/jacquemus', {}
        for variant, ink in (('black', (0, 0, 0, 255)), ('white', (255, 255, 255, 255))):
            x = logos / f'{variant}.png'
            png(x, (600, 150), (0, 0, 0, 0), ink)
            variants[variant] = {'path': rel(x), 'sha256': sc.sha_file(x), 'size': [600, 150]}
        original = logos / 'original.png'
        png(original, (600, 150), (0, 0, 0, 0), (0, 0, 0, 255))
        (root / 'data/state/reviews').mkdir(parents=True)
        (root / 'data/state/brand-logos.json').write_text(json.dumps({'brands': [
            {'id': 'jacquemus', 'brand': 'Jacquemus', 'aliases': ['JACQUEMUS'], 'path': rel(original),
             'source_sha256': sc.sha_file(original), 'source_url': 'https://example.com/jacquemus',
             'variants': variants, 'qa': {'status': 'passed', 'variants': variants}}]}))
        self.refs = {rid: png(root / f'outputs/intake/{rid}.png', (300 + 10 * k, 300), (180, 20 + 10 * k, 30), root=root)
                     for k, (rid, _) in enumerate(REFS)}
        self.review_doc = {'product_type': 'handbag', 'product_name': PRODUCT, 'handbag_identity': {
            'product_type': 'handbag', 'product_name': PRODUCT,
            'identity': {'brand': {'value': 'Jacquemus', 'reference_ids': ['front']},
                         'color': {'value': 'Red', 'reference_ids': ['front']}},
            'references': [{'id': rid, **self.refs[rid], 'views': views, 'permitted_use': 'reference_only'}
                           for rid, views in REFS]}}
        self.write_review(self.review_doc)
        receipt = root / 'outputs/bisou/instruction-receipt.json'
        receipt.parent.mkdir(parents=True)
        receipt.write_text(json.dumps({'source_binding': {'id': JOB, 'source_row': 122, 'brief_revision': BRIEF,
                                                          'source_file_id': FID, 'source_tab': TAB, 'source_sha256': SRC}}))
        self.receipt_pin = {'path': rel(receipt), 'sha256': sc.sha_file(receipt)}
        self.jobs = [job(JOB, 122, 'midday', PRODUCT, BRIEF, TASK, product_type='handbag'),
                     job(ORD, 123, 'evening', 'Dior Sauvage', 'c' * 64, 'Task')]
        self.binding = self.make_binding()
        leaf = sc.leaf_name(self.jobs[0])
        self.account = root / 'GoogleDrive-test'
        self.drive = self.account / 'Graphic Designs'
        from datetime import date
        from folder_names import folder_names
        here, chain = self.drive, []
        self.ids = {str(self.drive): dd.ROOT_ID}
        for name, fid in zip(folder_names(date(2026, 10, 26)) + [leaf], ['fb', 'month', 'week', 'day', 'leaf-id']):
            here = here / name
            here.mkdir(parents=True)
            self.ids[str(here)] = fid
            chain.append({'name': name, 'id': fid})
        self.cfg = {'source_file_id': FID, 'source_tab': TAB, 'automatic_upload_enabled': True,
                    'production_scope': {'exceptions': {}, 'primaries': {}, 'carousels': {JOB: self.binding}},
                    'desktop_delivery': {'enabled': True, 'readable_filenames': True, 'delivery_root': str(self.drive),
                                         'account_root': str(self.account), 'verified_chains': {JOB: chain}}}
        self.write_config()
        (root / 'data/queue.json').write_text(json.dumps({'jobs': self.jobs}))
        (root / 'data/state/folder-routes.json').write_text(json.dumps({'routes': {JOB: {
            'level': 'source_carousel', 'job': JOB, 'binding_sha256': sc.digest(self.binding), 'folder_name': leaf,
            'id': 'leaf-id', 'parent_id': 'day'}}}))
        self.live = {j['id']: {k: copy.deepcopy(j[k]) for k in ('id', 'source_row', 'date', 'slot', 'product',
                                                               'brief_revision', 'source')} for j in self.jobs}
        for target, name, new in ((assignment_delivery_source, 'snapshot', self.snapshot),
                                  (desktop, 'config_paths', lambda cfg: (self.drive, root / 'source.xlsx')),
                                  (desktop, 'drive_id', self.drive_id), (first, '_check_eligibility', lambda *a, **k: None)):
            q = patch.object(target, name, new)
            q.start()
            self.addCleanup(q.stop)
        real = desktop.destination
        q = patch.object(desktop, 'destination', lambda j, cfg, id_reader=None: real(j, cfg, id_reader or self.drive_id))
        q.start()
        self.addCleanup(q.stop)
        self.creative = png(root / 'outputs/creative/original.png', (800, 1000), (230, 228, 222), root=root)
        (root / 'outputs/ref').mkdir(parents=True)
        (root / 'outputs/ref/inventory.json').write_text(json.dumps({'visual_reviews': [
            {'file_id': 'drive-1', 'sha256': self.creative['sha256']}]}))
        (root / 'outputs/ref/selection.json').write_text(json.dumps({'revision': 'inspiration-selection-r1',
            'selected': {'file_id': 'drive-1', 'original_sha256': self.creative['sha256']}}))
        self.inventory = {'path': 'outputs/ref/inventory.json', 'sha256': sc.sha_file(root / 'outputs/ref/inventory.json')}
        self.selection = {'path': 'outputs/ref/selection.json', 'sha256': sc.sha_file(root / 'outputs/ref/selection.json')}
        g = root / 'outputs/bisou/guide-view.png'
        self.guide = {'path': rel(g), **sc.write_guide(g, 'view')}

    def write_review(self, doc):
        path = self.root / f'data/state/reviews/{JOB}.json'
        path.write_text(json.dumps(doc))
        self.review_pin = {'path': f'data/state/reviews/{JOB}.json', 'sha256': sc.sha_file(path)}

    def make_binding(self, ref_ids=None):
        ident = {'brand': 'Jacquemus', 'product_name': PRODUCT, 'product_type': 'handbag', 'colour': 'Red',
                 'review': dict(self.review_pin), 'originals': [self.refs[r] for r in (ref_ids or self.REF_IDS)]}
        members = []
        for i, (mid, slug, kind, text) in enumerate(VIEWS, 1):
            lines = [line('item', PRODUCT, 'Product / Topic')]
            members.append({'id': mid, 'index': i, 'kind': 'view', 'section': None, 'slug': slug, 'item_ids': ['bisou'],
                            'view': {'kind': kind, **quote(text)}, 'text_lines': lines, 'decor': [],
                            'lighting': copy.deepcopy(LIGHTS[i - 1])})
        return {'kind': sc.KIND, 'revision': sc.REVISION, 'status': 'approved', 'view_profile': sc.HANDBAG_VIEWS,
                'source_row': 122, 'brief_revision': BRIEF, 'source_file_id': FID, 'source_tab': TAB,
                'source_sha256': SRC, 'assignment': 'Quentin', 'instruction_receipt': dict(self.receipt_pin),
                'supersedes_hold_reason': None,
                'format_decision': {'kind': 'root_carousel_choice', 'size': [1080, 1350], 'profile': sc.PROFILE,
                                    'member_count': 3, 'item_count': 1, 'recovered_history': False,
                                    'basis': {'kind': 'sheet_quote', 'column': 'Graphic Designer Task',
                                              'text': 'Bag front, chain detail and side profile'}},
                'sections': [], 'items': [{'id': 'bisou', 'section': None, 'sheet_name': quote(PRODUCT, 'Product / Topic'),
                                           'brand': 'Jacquemus', 'identity': ident}],
                'members': members, 'caption_claims': [quote('Messenger CTA', 'Marketer Action')],
                'slug': 'bisou-chaine-details', 'scene_theme': quote('Bright neutral background')}

    def write_config(self):
        (self.root / 'config').mkdir(exist_ok=True)
        (self.root / 'config/workflow.json').write_text(json.dumps(self.cfg))

    def rebind(self, binding):
        self.binding = binding
        self.cfg['production_scope']['carousels'][JOB] = binding
        self.write_config()

    def snapshot(self, source, cfg, jobs):
        expected = {j['id']: copy.deepcopy(self.live[j['id']]) for j in jobs if j['id'] in self.live}
        dates = {j['date']: {'delivery_header_projection': {'assignment_values': [
            {'source_row': r['source_row'], 'raw_assignment': 'Quentin'} for r in self.live.values()
            if r['date'] == j['date']]}} for j in jobs}
        return {'expected': expected, 'dates': dates, 'held_dates': {}, 'source_sha256': SRC}

    def live_row(self):
        return {**self.live[JOB], 'source_file_id': FID, 'source_tab': TAB, 'source_sha256': SRC,
                'raw_assignment': 'Quentin'}

    def drive_id(self, path):
        try:
            return self.ids[str(Path(path))]
        except KeyError:
            raise OSError('no id: ' + str(path))

    def prepare(self, mid):
        return sc.prepare(self.root, JOB, mid, creative=self.creative, guide=self.guide,
                          selection_manifest=self.selection, inventory=self.inventory,
                          out_dir=self.root / 'outputs/bisou/requests')

    def register(self, requests, status='authorized'):
        rows = [{'job': JOB, 'role': sc.scene_role(i), 'request_id': requests[mid]['request_id'], 'status': status}
                for i, (mid, *_) in enumerate(VIEWS, 1) if mid in requests]
        (self.root / 'data/state/first-try-generation-attempts.json').write_text(json.dumps(
            {'revision': 'first-try-generation-attempts-r1', 'attempts': rows}))

    def generate(self, mid, request):
        """Stand-in for the one first-try call: a bright master with a red bag shape."""
        master = self.root / f'outputs/bisou/{mid}/master.png'
        master.parent.mkdir(parents=True, exist_ok=True)
        im = Image.new('RGB', (1024, 1280), (236, 234, 230))
        ImageDraw.Draw(im).rounded_rectangle([280, 380, 760, 700], 60, fill=(170, 20, 30))
        im.save(master)
        chain = sc.bind(self.root, request['path'], master, attestation='Worker sent exactly this request once.')
        return chain, sc.render(self.root, JOB, chain, self.root / f'outputs/bisou/{mid}/render')

    def build(self, mids=('front', 'chain', 'side')):
        self.requests = {mid: self.prepare(mid) for mid in mids}
        self.register(self.requests)
        for mid in mids:
            sc.preflight_dispatch(self.root, self.requests[mid]['path'])
        self.receipts = {mid: self.generate(mid, self.requests[mid])[1] for mid in mids}

    def qa(self, mid, receipt, **changes):
        r = json.loads((self.root / receipt['path']).read_text())
        kind = next(k for m, _, k, _ in VIEWS if m == mid)
        doc = {'revision': sc.VIEW_QA_REVISION, 'job': JOB, 'member_id': mid, 'view': kind,
               'output': {'path': r['output']['path'], 'sha256': r['output_sha256']}, 'master_sha256': r['master_sha256'],
               'reviewer': 'fresh visual-qa agent', 'creator': 'image-creator agent',
               'inspected': {'native': True, 'mobile_360': True}, 'identity': 'passed', 'view_matches': True,
               'people_present': False, 'invented_parts': False, 'findings': ['soft shadow slightly busy'],
               'reviewed_at': '2026-10-20T03:00:00Z', **changes}
        path = self.root / f'outputs/bisou/{mid}/qa-{len(list(path_glob(self.root, mid)))}.json'
        path.write_text(json.dumps(doc))
        return {'path': str(path.relative_to(self.root)), 'sha256': sc.sha_file(path)}


def path_glob(root, mid):
    return (root / f'outputs/bisou/{mid}').glob('qa-*.json')


class BindingTests(HandbagEnv):
    def test_marked_binding_is_a_carousel_draft_not_ordinary(self):
        effective = scope.load_effective(self.root)[0]
        self.assertEqual(scope.classify(effective, JOB)[0], 'carousel_drafts')
        self.assertEqual(scope.classify(effective, ORD)[0], 'ordinary')
        self.assertEqual(sc.validate_binding(self.jobs[0], self.binding, self.live_row(), self.root),
                         sc.digest(self.binding))

    def test_r149_holds_a_replacement_view_carousel(self):
        with patch.object(scope, 'REFUSE_REPLACEMENT_VIEW_CAROUSELS', True):
            effective = scope.load_effective(self.root)[0]
        self.assertEqual(scope.classify(effective, JOB)[0], 'held')
        self.assertIn('single_product_carousel_replaces_family', json.dumps(effective))
        self.assertEqual(scope.classify(effective, ORD)[0], 'ordinary')

    def test_refusals(self):
        def two_items(b):
            b['items'].append({**copy.deepcopy(b['items'][0]), 'id': 'other'})
            b['format_decision']['item_count'] = 2

        def unmarked(b):
            del b['view_profile']

        def drop_side(b):
            b['members'].pop()
            b['format_decision']['member_count'] = 2

        def swap_kinds(b):  # kinds swapped, quotes left in place: kind/quote correlation broken
            b['members'][0]['view']['kind'], b['members'][1]['view']['kind'] = 'chain_detail', 'front'

        def swap_views(b):  # whole views swapped: each kind keeps its quote, the sheet order breaks
            b['members'][0]['view'], b['members'][1]['view'] = b['members'][1]['view'], b['members'][0]['view']

        def extra_view(b):
            b['members'].append({**copy.deepcopy(b['members'][2]), 'id': 'back', 'index': 4, 'slug': 'back'})
            b['format_decision']['member_count'] = 4

        def perfume_identity(b):
            ident = b['items'][0]['identity']
            for k in ('product_type', 'colour'):
                del ident[k]
            ident.update(concentration='Eau de Parfum', size='50 ml')

        cases = {
            'two items, never variants': two_items,
            'duplicate view kind': lambda b: b['members'][2]['view'].update(kind='front'),
            'unknown view kind': lambda b: b['members'][2]['view'].update(kind='back'),
            'view not quoted from the sheet': lambda b: b['members'][2]['view'].update(text='back view'),
            'views out of sheet order': lambda b: b['members'].__setitem__(slice(0, 2), [
                {**b['members'][1], 'index': 1}, {**b['members'][0], 'index': 2}]),
            'decor on a view': lambda b: b['members'][0]['decor'].append(quote('original product colours')),
            'sheet-quoted cta line on a slide': lambda b: b['members'][2]['text_lines'].append(
                line('cta', 'Message Belle House')),
            'cta not quoted': lambda b: b['members'][0]['text_lines'].append(line('cta', 'Message us now')),
            'side dropped, member_count 2': drop_side,
            'front/chain kinds swapped with their quotes left': swap_kinds,
            'front/chain views swapped': swap_views,
            'a fourth view': extra_view,
            'side kind quoting the chain words': lambda b: b['members'][2]['view'].update(text='chain detail'),
            'front quoting a looser substring': lambda b: b['members'][0]['view'].update(text='front'),
            'item line not the sheet name': lambda b: b['members'][0]['text_lines'][0].update(text='Jacquemus'),
            'unknown profile value': lambda b: b.update(view_profile='handbag-views-r0'),
            'prompt profile beside views': lambda b: b.update(prompt_profile=sc.COMPACT_PROFILE),
            'view members without the marker': unmarked,
            'perfume identity in a view binding': perfume_identity,
            'persona kind in a view binding': lambda b: b['members'][0].update(kind='persona'),
        }
        sc.validate_binding(self.jobs[0], self.binding, self.live_row(), self.root)  # the unchanged binding passes
        for name, change in cases.items():
            with self.subTest(name):
                b = copy.deepcopy(self.binding)
                change(b)
                with self.assertRaises(ValueError):
                    sc.validate_binding(self.jobs[0], b, self.live_row(), self.root)

    def test_cta_is_refused_even_when_the_sheet_asks(self):
        b = copy.deepcopy(self.binding)
        b['members'][2]['text_lines'].append(line('cta', 'Message Belle House'))
        self.assertIn('Message Belle House', TASK)
        with self.assertRaisesRegex(ValueError, 'line role not allowed for a view member'):
            sc.validate_binding(self.jobs[0], b, self.live_row(), self.root)

    def test_kind_and_quote_must_correlate(self):
        b = copy.deepcopy(self.binding)
        b['members'][0]['view']['kind'], b['members'][1]['view']['kind'] = 'chain_detail', 'front'
        with self.assertRaisesRegex(ValueError, 'view 1 must be exactly kind front quoting "Bag front"'):
            sc.validate_binding(self.jobs[0], b, self.live_row(), self.root)
        b = copy.deepcopy(self.binding)
        b['members'].pop()
        b['format_decision']['member_count'] = 2
        with self.assertRaisesRegex(ValueError, 'exactly the sheet views Bag front, chain detail, side profile'):
            sc.validate_binding(self.jobs[0], b, self.live_row(), self.root)

    def test_handbag_identity_never_accepted_by_an_unmarked_binding(self):
        b = copy.deepcopy(self.binding)
        del b['view_profile']
        for m in b['members']:
            del m['view']
            m['kind'] = 'persona'
        with self.assertRaisesRegex(ValueError, 'item identity keys differ'):
            sc.validate_binding(self.jobs[0], b, self.live_row(), self.root)

    def test_queue_row_must_be_a_handbag(self):
        raw = {**self.jobs[0], 'product_type': 'perfume'}
        with self.assertRaisesRegex(ValueError, 'handbag queue row'):
            sc.validate_binding(raw, self.binding)


class ViewEvidenceTests(HandbagEnv):
    REF_IDS = ('front', 'oblique', 'chain')  # no side-tagged original: the oblique/three-quarter view never counts

    def test_missing_side_holds_only_the_side_member(self):
        status = {m['id']: sc.member_status(self.root, self.binding, m) for m in self.binding['members']}
        self.assertEqual(status['front'], ('runnable', None))
        self.assertEqual(status['chain'], ('runnable', None))
        self.assertEqual(status['side'][0], 'held')
        self.assertIn('view_unsupported: side', status['side'][1])
        with self.assertRaisesRegex(ValueError, 'view_unsupported'):
            self.prepare('side')
        self.assertFalse((self.root / 'outputs/bisou/requests/side').exists())

    def test_identity_must_match_the_adopted_handbag_review(self):
        def item(**changes):
            x = copy.deepcopy(self.binding['items'][0])
            x['identity'].update(changes)
            return x
        with self.assertRaisesRegex(ValueError, 'identity_variant_mismatch.*colour'):
            sc.verify_identity(self.root, item(colour='Black'))
        with self.assertRaisesRegex(ValueError, 'identity_variant_mismatch.*product_name'):
            sc.verify_identity(self.root, item(product_name='Jacquemus Le Bisou'))
        stray = png(self.root / 'outputs/intake/stray.png', (300, 300), (1, 2, 3), root=self.root)
        with self.assertRaisesRegex(ValueError, 'not an inspected reference'):
            sc.verify_identity(self.root, item(originals=[stray]))
        doc = copy.deepcopy(self.review_doc)
        doc['handbag_identity']['identity']['brand']['value'] = 'Otherbrand'
        self.write_review(doc)
        with self.assertRaisesRegex(ValueError, 'identity_brand_mismatch'):
            sc.verify_identity(self.root, item(review=self.review_pin))
        doc = {**copy.deepcopy(self.review_doc), 'product_type': 'perfume'}
        self.write_review(doc)
        with self.assertRaisesRegex(ValueError, 'identity_category_mismatch'):
            sc.verify_identity(self.root, item(review=self.review_pin))

    def test_a_changed_original_holds(self):
        (self.root / self.refs['front']['path']).write_bytes(b'not the original')
        self.assertEqual(sc.member_status(self.root, self.binding, self.binding['members'][0])[0], 'held')


class PromptTests(HandbagEnv):
    def test_view_prompt_and_body(self):
        for mid, _, kind, text in VIEWS:
            with self.subTest(mid):
                body = sc.read_request(self.prepare(mid)['path'])[1]
                prompt = body['prompt']
                self.assertLessEqual(len(prompt.split()), sc.PROMPT_LIMIT)
                self.assertIn(sc.VIEW_FRAMING[kind], prompt)
                self.assertIn('No people, faces, hands or bodies', prompt)
                self.assertIn('Set: Bright neutral background.', prompt)
                self.assertIn('invent no parts', prompt)
                self.assertNotRegex(prompt.lower(), 'perfume|bottle|halloween')
                self.assertEqual((body['view_profile'], body['view'], body['automatic_retry']),
                                 (sc.HANDBAG_VIEWS, kind, False))
                # four originals exceed three direct inputs: one lossless sheet, then creative, then guide
                self.assertEqual([x['kind'] for x in body['inputs']], ['authentic_sheet', 'creative_original', 'guide'])
                self.assertIn(f'including the {text}', prompt)

    def test_direct_originals_name_the_view_image(self):
        self.rebind(self.make_binding(('front', 'chain', 'side')))
        prompt = sc.read_request(self.prepare('side')['path'])[1]['prompt']
        self.assertIn('Images 1-3 are its authentic originals; image 3 shows the side profile', prompt)
        self.assertEqual([x['kind'] for x in sc.read_request(self.prepare('front')['path'])[1]['inputs']],
                         ['authentic_original'] * 3 + ['creative_original', 'guide'])

    def test_adopted_length_identity_fits_and_overflow_fails_without_truncating(self):
        colour = 'Red / Gold: authentic red leather, gold-tone chain/logo/zipper hardware'  # as adopted for row 122
        doc = copy.deepcopy(self.review_doc)
        doc['handbag_identity']['identity']['color']['value'] = colour
        next(r for r in doc['handbag_identity']['references'] if r['id'] == 'chain')['views'].append('front')
        self.write_review(doc)
        b = self.make_binding(('front', 'chain', 'side'))
        b['items'][0]['identity']['colour'] = colour
        self.rebind(b)
        for mid, *_ in VIEWS:
            with self.subTest(mid):
                prompt = sc.read_request(self.prepare(mid)['path'])[1]['prompt']
                self.assertLessEqual(len(prompt.split()), sc.PROMPT_LIMIT)
        doc['handbag_identity']['identity']['color']['value'] = colour + ' with polished edges and many more words here'
        self.write_review(doc)
        b = copy.deepcopy(b)
        b['items'][0]['identity']['colour'] = doc['handbag_identity']['identity']['color']['value']
        b['items'][0]['identity']['review'] = dict(self.review_pin)
        self.rebind(b)
        with self.assertRaisesRegex(ValueError, 'prompt exceeds 150 words for member chain'):
            sc.prepare(self.root, JOB, 'chain', creative=self.creative, guide=self.guide,
                       selection_manifest=self.selection, inventory=self.inventory,
                       out_dir=self.root / 'outputs/bisou/requests-long')
        self.assertFalse((self.root / 'outputs/bisou/requests-long').exists())

    def test_two_supporting_originals_are_both_named(self):
        doc = copy.deepcopy(self.review_doc)  # as adopted for row 122: the chain detail original is also a front view
        next(r for r in doc['handbag_identity']['references'] if r['id'] == 'chain')['views'].append('front')
        self.write_review(doc)
        self.rebind(self.make_binding(('front', 'chain', 'side')))
        prompt = sc.read_request(self.prepare('front')['path'])[1]['prompt']
        self.assertIn('Images 1-3 are its authentic originals; images 1 and 2 show the Bag front', prompt)
        self.assertLessEqual(len(prompt.split()), sc.PROMPT_LIMIT)


class DeliveryTests(HandbagEnv):
    def test_full_route_to_a_desktop_plan(self):
        self.build()
        records = []
        for mid in self.receipts:
            qa = self.qa(mid, self.receipts[mid])
            records.append(sc.member_record(self.root, JOB, self.receipts[mid], asset_id=f'{mid}-4x5', visual_qa=qa))
        side = json.loads((self.root / self.receipts['side']['path']).read_text())
        name = next(x for x in side['lines'] if x['role'] == 'item')
        self.assertEqual((name['display_text'], name['brand_prefix_removed'].casefold()),
                         ('Le Bisou Chaîne (Small)', 'jacquemus'))
        self.assertEqual([x['role'] for x in side['lines']], ['item'])  # no CTA is ever drawn
        self.assertEqual([b['brand'] for b in side['logos']['brands']], ['Jacquemus'])
        self.assertIn('visual_qa:soft shadow slightly busy', records[0]['known_defects'])
        self.assertNotIn(sc.VIEW_QA_MISSING, records[0]['known_defects'])
        self.assertFalse(records[0]['quality_pass_claimed'])
        for record in records:
            sc.verify_member(self.root, JOB, record)
        cov = sc.coverage(self.root, JOB, records)
        self.assertEqual((cov['partial'], len(cov['present'])), (False, 3))
        manifest = self.root / 'data/state/manifest.json'
        manifest.write_text(json.dumps({'revision': first.REVISION, 'authorization': first.AUTH, 'exports': records}))
        validated = first.validate_manifest(self.store, manifest)
        hit = next(m for m in validated['members'] if m['asset']['asset_id'] == 'side-4x5')
        j, cfg = first.current_job(self.store, JOB)
        marker = {'revision': first.REVISION, 'authorization': first.AUTH,
                  'manifest': {'path': str(manifest), 'sha256': sc.sha_file(manifest)}}
        body = desktop.plan_file(self.store, j, hit['asset'], desktop.destination(j, cfg), first_try_authority=marker)
        self.assertEqual(body['slot'], 'carousel-03:carousel-4x5')
        self.assertIn('visual_qa', body['source_carousel'])
        # a later change to the QA record fails every gate
        (self.root / records[2]['source_carousel']['visual_qa']['path']).write_text('{}')
        with self.assertRaises(ValueError):
            sc.verify_member(self.root, JOB, records[2])

    def test_view_qa_verdicts_are_advisory_never_a_hold(self):
        self.build(('front',))
        r = self.receipts['front']
        for name, changes, defect in (
                ('identity failed', {'identity': 'failed'}, 'visual_qa_failed:identity_failed'),
                ('wrong view', {'view_matches': False}, 'visual_qa_failed:view_mismatch'),
                ('face shown', {'people_present': True}, 'visual_qa_failed:people_present'),
                ('invented part', {'invented_parts': True}, 'visual_qa_failed:invented_parts'),
                ('mobile not inspected', {'inspected': {'native': True, 'mobile_360': False}},
                 'visual_qa_failed:mobile_360_not_inspected')):
            with self.subTest(name):
                record = sc.member_record(self.root, JOB, r, asset_id='front-4x5',
                                          visual_qa=self.qa('front', r, **changes))
                self.assertIn(defect, record['known_defects'])
                self.assertFalse(record['quality_pass_claimed'])
                sc.verify_member(self.root, JOB, record)  # deliverable, the defect recorded truthfully
                with self.assertRaisesRegex(ValueError, 'retain every known defect'):
                    sc.verify_member(self.root, JOB, {**record, 'known_defects': [
                        d for d in record['known_defects'] if d != defect]})

    def test_unreviewed_slide_delivers_with_its_missing_review_recorded(self):
        self.build(('front',))
        r = self.receipts['front']
        record = sc.member_record(self.root, JOB, r, asset_id='front-4x5')
        self.assertIn(sc.VIEW_QA_MISSING, record['known_defects'])
        self.assertNotIn('visual_qa', record['source_carousel'])
        sc.verify_member(self.root, JOB, record)
        with self.assertRaisesRegex(ValueError, 'retain every known defect'):
            sc.verify_member(self.root, JOB, {**record, 'known_defects': list(json.loads(
                (self.root / r['path']).read_text())['known_defects'])})

    def test_a_supplied_qa_record_must_be_this_slides_independent_record(self):
        self.build(('front',))
        r = self.receipts['front']
        for name, changes, message in (
                ('self review', {'reviewer': 'image-creator agent'}, 'reviewer other than the creator'),
                ('other slide', {'output': {'path': 'outputs/x.png', 'sha256': '0' * 64}}, 'not pinned'),
                ('other view', {'view': 'side'}, 'not pinned'),
                ('verdict not typed', {'people_present': 'no'}, 'verdict fields differ')):
            with self.subTest(name):
                with self.assertRaisesRegex(ValueError, message):
                    sc.member_record(self.root, JOB, r, asset_id='front-4x5', visual_qa=self.qa('front', r, **changes))
        record = sc.member_record(self.root, JOB, r, asset_id='front-4x5', visual_qa=self.qa('front', r))
        stripped = copy.deepcopy(record)  # dropping the pin drops its recorded findings: caught
        del stripped['source_carousel']['visual_qa']
        with self.assertRaisesRegex(ValueError, 'retain every known defect'):
            sc.verify_member(self.root, JOB, stripped)
        dropped = {**record, 'known_defects': []}
        with self.assertRaisesRegex(ValueError, 'retain every known defect'):
            sc.verify_member(self.root, JOB, dropped)

    def test_missing_side_stays_declared_and_held_in_coverage(self):
        self.rebind(self.make_binding(('front', 'oblique', 'chain')))
        self.build(('front', 'chain'))
        records = [sc.member_record(self.root, JOB, self.receipts[m], asset_id=f'{m}-4x5') for m in ('front', 'chain')]
        cov = sc.coverage(self.root, JOB, records)
        self.assertEqual([m['id'] for m in cov['required_members']], ['front', 'chain', 'side'])
        self.assertTrue(cov['partial'])
        self.assertEqual([m['id'] for m in cov['missing']], ['side'])
        self.assertIn('view_unsupported: side', cov['missing'][0]['reason'])

    def test_one_attempt_per_view_and_binding_changes_invalidate(self):
        self.build(('front',))
        self.register(self.requests, status='attempted')
        with self.assertRaisesRegex(ValueError, 'Root must register exactly one unattempted dispatch'):
            sc.preflight_dispatch(self.root, self.requests['front']['path'])
        b = copy.deepcopy(self.binding)
        b['members'][0]['lighting']['palette'] = ['pure white']
        self.rebind(b)
        with self.assertRaisesRegex(ValueError, 'binding changed'):
            sc.verify_chain(json.loads((self.root / self.receipts['front']['path']).read_text())['chain'],
                            root=self.root, expected_master_sha256=json.loads(
                                (self.root / self.receipts['front']['path']).read_text())['master_sha256'])


class PrintMarkedTests(HandbagEnv):
    """r140 markers are read by content: a print-marked master never passes this route, at any entry point."""

    def mark(self, sha):
        return identity_gate.mark_master(self.root, {'master': {'sha256': sha}, 'request_id': 'ordinary-request',
                                                     'request': {'path': 'outputs/x/request.json', 'sha256': '1' * 64}})

    def master(self, mid):
        master = self.root / f'outputs/bisou/{mid}/master.png'
        master.parent.mkdir(parents=True, exist_ok=True)
        Image.new('RGB', (1024, 1280), (236, 234, 230)).save(master)
        return master

    def test_bind_refuses_a_marked_master_and_writes_no_chain(self):
        request = self.prepare('front')
        master = self.master('front')
        self.mark(sc.sha_file(master))
        with self.assertRaisesRegex(ValueError, 'AGENTS r140'):
            sc.bind(self.root, request['path'], master, attestation='Worker sent exactly this request once.')
        self.assertEqual(list(Path(request['path']).parent.glob('chain-*.json')), [])

    def test_render_refuses_a_master_marked_after_binding(self):
        request = self.prepare('front')
        master = self.master('front')
        chain = sc.bind(self.root, request['path'], master, attestation='Worker sent exactly this request once.')
        self.mark(sc.sha_file(master))
        out = self.root / 'outputs/bisou/front/render'
        with self.assertRaisesRegex(ValueError, 'AGENTS r140'):
            sc.render(self.root, JOB, chain, out)
        self.assertFalse(out.exists())

    def test_enrollment_and_every_delivery_gate_refuse_a_later_marker(self):
        self.build(('front',))
        r = self.receipts['front']
        record = sc.member_record(self.root, JOB, r, asset_id='front-4x5', visual_qa=self.qa('front', r))
        manifest = self.root / 'data/state/manifest.json'
        manifest.write_text(json.dumps({'revision': first.REVISION, 'authorization': first.AUTH, 'exports': [record]}))
        first.validate_manifest(self.store, manifest)
        self.mark(record['source']['sha256'])  # the marker appears after enrollment
        with self.assertRaisesRegex(ValueError, 'AGENTS r140'):
            sc.member_record(self.root, JOB, r, asset_id='front-4x5')
        with self.assertRaisesRegex(ValueError, 'AGENTS r140'):
            sc.verify_member(self.root, JOB, record)
        with self.assertRaisesRegex(ValueError, 'AGENTS r140'):
            sc.coverage(self.root, JOB, [record])
        with self.assertRaises(ValueError):
            first.validate_manifest(self.store, manifest)


if __name__ == '__main__':
    unittest.main()

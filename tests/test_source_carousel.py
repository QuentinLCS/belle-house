"""source-product-carousel-r1: binding, scope, identity, prompt/guide/inputs, dispatch, render and coverage.

Every test runs in a throwaway root. Live Drive reads are replaced only at the workbook snapshot,
mount paths and Drive-ID boundary; every gate under test is real. No model, provider or network call.
"""
import copy
import json
import os
import shutil
import socket
import sqlite3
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
import production_scope as scope
import source_carousel as sc
from drive_reference_review import validate_active_run_inventory as REAL_VALIDATE_INVENTORY

JOB, ORD, SEC = '2026-10-27-evening', '2026-10-27-morning', '2026-10-26-morning'
FID, TAB, SRC = 'workbook-file-id', 'Posting Schedule Sep+Oct 26', '5' * 64
BRIEF, SEC_BRIEF = 'a' * 64, 'd' * 64
TOPIC = 'Pick your Halloween personality.'
TASK = ('Carousel, 1080x1350, 5 slides. Slide 1 cover: Pick your Halloween personality. '
        'The Witch: Testbrand Alpha Noir Eau de Parfum with black candles and a cauldron. '
        'The Vampire: Beta Rouge with red velvet and a crystal goblet. '
        'The Ghost: Gamma Blanc with white lace and an old lantern. '
        'The Pumpkin Queen: Delta Ambre with carved pumpkins and autumn leaves.')
MARKETER = 'Comment your Halloween personality below. Messenger for 10% until 31 October.'
LEAF = '03 - Evening - Pick your Halloween personality. - 27-10-2026'
# (member id, slug, persona, item id, sheet name, brand, decor, original count, has identity)
PERSONAS = (('witch', 'the-witch', 'The Witch', 'alpha', 'Testbrand Alpha Noir Eau de Parfum', 'Testbrand',
             ['black candles', 'a cauldron'], 4, True),
            ('vampire', 'the-vampire', 'The Vampire', 'beta', 'Beta Rouge', 'Otherbrand',
             ['red velvet', 'a crystal goblet'], 1, True),
            ('ghost', 'the-ghost', 'The Ghost', 'gamma', 'Gamma Blanc', 'Testbrand',
             ['white lace', 'an old lantern'], 1, True),
            ('pumpkin', 'the-pumpkin-queen', 'The Pumpkin Queen', 'delta', 'Delta Ambre', 'Otherbrand',
             ['carved pumpkins', 'autumn leaves'], 1, False))
BUILT = ('cover', 'witch', 'vampire')


def find_asset(rel):
    """Read-only lookup of a repository asset (the task snapshot carries no assets/)."""
    for base in (REPO, *REPO.parents):
        if (base / rel).is_file():
            return base / rel
    raise FileNotFoundError(rel)


def quote(text, column='Graphic Designer Task'):
    return {'text': text, 'basis': {'kind': 'sheet_quote', 'column': column}}


def line(role, text, column='Graphic Designer Task'):
    return {'role': role, **quote(text, column)}


def light(setup, key, palette, *others):
    """r124 chosen light: key source first; the palette colours the set only."""
    return {'lighting_choice_revision': 'lighting-choice-r1', 'light_setup': setup,
            'sources': [{'role': 'key', 'colour': key}] + [{'role': r, 'colour': c} for r, c in others],
            'palette': list(palette)}


# Deliberately varied: neutral, cool, mixed and coloured keys; no quota and no warm default.
LIGHTS = (light('broad_soft', 'neutral white', ['charcoal', 'slate grey']),
          light('hard_raking', 'cool blue moonlight', ['deep navy', 'silver'], ('rim', 'pale cyan')),
          light('practical_mixed', 'neutral daylight', ['plum', 'black'], ('practical', 'warm candle amber')),
          light('coloured_source', 'violet gel', ['ink black', 'violet']),
          light('low_key_selective', 'cool white', ['graphite', 'bone']))


def job(job_id, row, date, slot, product, brief, task='Task', **extra):
    return {'id': job_id, 'source_row': row, 'date': date, 'slot': slot, 'product': product, 'brief_revision': brief,
            'source': {'Product / Topic': product, 'Graphic Designer Task': task, 'Marketer Action': MARKETER},
            'source_file_id': FID, 'source_tab': TAB, 'source_sha256': SRC,
            'source_assignment': {'source_row': row, 'raw_assignment': 'Quentin'}, **extra}


class Store:
    """Throwaway root only."""
    def __init__(self, root):
        self.root = root
        self.db = root / 'test.sqlite3'

    def connect(self):
        c = sqlite3.connect(self.db)
        c.row_factory = sqlite3.Row
        return c

    def inputs(self):
        from read_schedule import expand_multi_perfume_jobs
        cfg = json.loads((self.root / 'config/workflow.json').read_text())
        return expand_multi_perfume_jobs(json.loads((self.root / 'data/queue.json').read_text()), cfg), cfg

    def evidence(self, job_id):
        return {}


def png(path, size, color, ink=None, root=None):
    path.parent.mkdir(parents=True, exist_ok=True)
    im = Image.new('RGBA' if ink else 'RGB', size, color)
    if ink:
        ImageDraw.Draw(im).rectangle([20, 20, size[0] - 20, size[1] - 20], fill=ink)
    im.save(path)
    return {'path': str(path.relative_to(root)) if root else str(path), 'sha256': sc.sha_file(path)}


def section_binding():
    """Root's exact row-121 shape: 8 section members of 3 items, 24 declared items, 15 without intake."""
    task = ' '.join(f'Section {s}: Theme {s} title.' + ''.join(f' Scent {s}-{k} Parfum.' for k in (1, 2, 3))
                    for s in range(1, 9))
    raw = job(SEC, 121, '2026-10-26', 'morning', 'Scent guided post', SEC_BRIEF, task=task)
    fake = {'path': 'data/state/reviews/x.json', 'sha256': 'a' * 64}
    items, n = [], 0
    for s in range(1, 9):
        for k in (1, 2, 3):
            n += 1
            ident = None if n > 9 else {'brand': 'Testbrand', 'product_name': f'Scent {s}-{k}', 'concentration': 'Parfum',
                                        'size': '50 ml', 'review': fake, 'originals': [{**fake, 'sha256': f'{n:064x}'}]}
            items.append({'id': f's{s}-{k}', 'section': s, 'sheet_name': quote(f'Scent {s}-{k} Parfum'),
                          'brand': 'Testbrand', 'identity': ident})
    members = [{'id': f'section-{s}', 'index': s, 'kind': 'section', 'section': s, 'slug': f'section-{s}',
                'item_ids': [f's{s}-{k}' for k in (1, 2, 3)],
                'text_lines': [line('section', f'Theme {s} title')] + [line('item', f'Scent {s}-{k} Parfum') for k in (1, 2, 3)],
                'decor': [], 'lighting': copy.deepcopy(LIGHTS[s % len(LIGHTS)])} for s in range(1, 9)]
    entry = {'kind': sc.KIND, 'revision': sc.REVISION, 'status': 'approved', 'source_row': 121, 'brief_revision': SEC_BRIEF,
             'source_file_id': FID, 'source_tab': TAB, 'source_sha256': SRC, 'assignment': 'Quentin',
             'instruction_receipt': {'path': 'outputs/rolling/sec-receipt.json', 'sha256': 'b' * 64},
             'supersedes_hold_reason': None,
             'format_decision': {'kind': 'root_carousel_choice', 'size': [1080, 1350], 'profile': sc.PROFILE,
                                 'member_count': 8, 'item_count': 24, 'recovered_history': False,
                                 'basis': {'kind': 'root_choice', 'note': 'Root presentation choice: eight section slides, '
                                                                          'not an inferred sheet slide count.'}},
             'sections': [{'index': s, 'title': quote(f'Theme {s} title')} for s in range(1, 9)],
             'items': items, 'members': members, 'caption_claims': [], 'slug': 'scent-guide', 'scene_theme': None}
    return raw, entry


class Env(unittest.TestCase):
    BUILT = BUILT
    ASSETS = ('docs/first-try-delivery-authorization.json', sc.BELLE_HOUSE['black'], sc.BELLE_HOUSE['white'], sc.SERIF)

    def setUp(self):
        missing = [name for name in self.ASSETS if not any((base / name).is_file() for base in (REPO, *REPO.parents))]
        if missing:  # assets/ is gitignored, so a clean checkout (CI) has no brand logos or fonts
            self.skipTest('needs the gitignored ' + ', '.join(missing))
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = root = Path(tmp.name).resolve()
        # carousel logic is tested on a minimal inventory; R83Tests runs the real r83 inventory validation
        self.r83 = patch('drive_reference_review.validate_active_run_inventory', return_value=None)
        self.r83_calls = self.r83.start()
        self.addCleanup(self.r83.stop)
        self.store = Store(root)
        with self.store.connect() as c:
            dd.init(c)
            desktop.init(c)
        rel = lambda p: str(p.relative_to(root))
        for name in self.ASSETS:
            (root / name).parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(find_asset(name), root / name)
        brands = []
        for bid, brand in (('testbrand', 'Testbrand'), ('otherbrand', 'Otherbrand')):
            logos = root / 'assets/brand-logos' / bid
            variants = {}
            for variant, ink in (('black', (0, 0, 0, 255)), ('white', (255, 255, 255, 255))):
                p = logos / f'{variant}.png'
                png(p, (600, 150), (0, 0, 0, 0), ink)
                variants[variant] = {'path': rel(p), 'sha256': sc.sha_file(p), 'size': [600, 150]}
            original = logos / 'original.png'
            png(original, (600, 150), (0, 0, 0, 0), (0, 0, 0, 255))
            brands.append({'id': bid, 'brand': brand, 'aliases': [], 'path': rel(original),
                           'source_sha256': sc.sha_file(original), 'source_url': 'https://example.com/' + bid,
                           'variants': variants, 'qa': {'status': 'passed', 'variants': variants}})
        (root / 'data/state/reviews').mkdir(parents=True, exist_ok=True)
        (root / 'data/state/brand-logos.json').write_text(json.dumps({'brands': brands}))
        receipt = root / 'outputs/rolling/carousel-receipt.json'
        receipt.parent.mkdir(parents=True)
        receipt.write_text(json.dumps({'source_binding': {'id': JOB, 'source_row': 127, 'brief_revision': BRIEF,
                                                          'source_file_id': FID, 'source_tab': TAB, 'source_sha256': SRC}}))
        self.receipt_pin = {'path': rel(receipt), 'sha256': sc.sha_file(receipt)}
        self.identities, self.reviews = {}, {}
        for i, (_, _, _, item, name, brand, _, count, has) in enumerate(PERSONAS):
            originals = [png(root / f'outputs/products/{item}/view-{k}.png', (200 + 20 * k, 320),
                             (40 * i + 20, 60 + 10 * k, 90), root=root) for k in range(count)]
            review = root / f'data/state/reviews/fixture-{item}.json'
            # Like real perfume reviews: no top-level brand field; the sourced product name begins with the brand.
            base_name = name.replace(' Eau de Parfum', '')
            product = base_name if base_name.startswith(brand + ' ') else brand + ' ' + base_name
            review.write_text(json.dumps({'product_name': product, 'concentration': 'Eau de Parfum', 'size': '50ml',
                                          'bottle_references': {'views': originals},
                                          **({'subtitle': 'Night Edition'} if item == 'beta' else {})}))
            self.reviews[item] = review
            self.identities[item] = ({'brand': brand, 'product_name': product, 'concentration': 'Eau de Parfum',
                                      'size': '50 ml', 'review': {'path': rel(review), 'sha256': sc.sha_file(review)},
                                      'originals': originals} if has else None)
        self.binding = self.make_binding()
        self.jobs = [job(JOB, 127, '2026-10-27', 'evening', TOPIC, BRIEF, task=TASK),
                     job(ORD, 126, '2026-10-27', 'morning', 'Dior Sauvage', 'c' * 64)]
        self.account = root / 'GoogleDrive-test'
        self.drive = self.account / 'Graphic Designs'
        from folder_names import folder_names
        from datetime import date
        names = folder_names(date(2026, 10, 27)) + [LEAF]
        self.ids = {str(self.drive): dd.ROOT_ID}
        here, chain = self.drive, []
        for i, name in enumerate(names):
            here = here / name
            here.mkdir(parents=True)
            fid = ['fb-id', 'month-id', 'week-id', 'day-id', 'leaf-id'][i]
            self.ids[str(here)] = fid
            chain.append({'name': name, 'id': fid})
        self.leaf, self.chain = here, chain
        self.cfg = {'source_file_id': FID, 'source_tab': TAB, 'automatic_upload_enabled': True,
                    'production_scope': {'exceptions': {}, 'primaries': {}, 'carousels': {JOB: self.binding}},
                    'desktop_delivery': {'enabled': True, 'readable_filenames': True, 'delivery_root': str(self.drive),
                                         'account_root': str(self.account), 'verified_chains': {JOB: chain}}}
        self.write_config()
        (root / 'data/queue.json').write_text(json.dumps({'jobs': self.jobs}))
        self.bsha = sc.digest(self.binding)
        self.route = {'level': 'source_carousel', 'job': JOB, 'binding_sha256': self.bsha, 'folder_name': LEAF,
                      'id': 'leaf-id', 'parent_id': 'day-id'}
        (root / 'data/state/folder-routes.json').write_text(json.dumps({'routes': {JOB: self.route}}))
        self.live = {j['id']: {k: copy.deepcopy(j[k]) for k in ('id', 'source_row', 'date', 'slot', 'product',
                                                               'brief_revision', 'source')} for j in self.jobs}
        self.assign = {j['id']: 'Quentin' for j in self.jobs}
        self.live_sha = SRC
        self._patch(assignment_delivery_source, 'snapshot', self.snapshot)
        self._patch(desktop, 'config_paths', lambda cfg: (self.drive, root / 'source.xlsx'))
        self._patch(desktop, 'drive_id', self.drive_id)
        real_destination = desktop.destination
        self._patch(desktop, 'destination', lambda job, cfg, id_reader=None: real_destination(job, cfg, id_reader or self.drive_id))
        self._patch(first, '_check_eligibility', lambda *a, **k: None)
        self.build()

    def make_binding(self):
        members = [{'id': 'cover', 'index': 1, 'kind': 'cover', 'section': None, 'slug': 'pick-your-personality',
                    'item_ids': [], 'text_lines': [line('title', TOPIC, 'Product / Topic')],
                    'decor': [quote('carved pumpkins')], 'lighting': copy.deepcopy(LIGHTS[0])}]
        items = []
        for i, (mid, slug, persona, item, name, brand, decor, _, _) in enumerate(PERSONAS, 2):
            items.append({'id': item, 'section': None, 'sheet_name': quote(name), 'brand': brand,
                          'identity': copy.deepcopy(self.identities[item])})
            members.append({'id': mid, 'index': i, 'kind': 'persona', 'section': None, 'slug': slug, 'item_ids': [item],
                            'text_lines': [line('persona', persona), line('item', name)],
                            'decor': [quote(d) for d in decor], 'lighting': copy.deepcopy(LIGHTS[i - 1])})
        return {'kind': sc.KIND, 'revision': sc.REVISION, 'status': 'approved', 'source_row': 127, 'brief_revision': BRIEF,
                'source_file_id': FID, 'source_tab': TAB, 'source_sha256': SRC, 'assignment': 'Quentin',
                'instruction_receipt': dict(self.receipt_pin), 'supersedes_hold_reason': None,
                'format_decision': {'kind': 'root_carousel_choice', 'size': [1080, 1350], 'profile': sc.PROFILE,
                                    'member_count': 5, 'item_count': 4, 'recovered_history': False,
                                    'basis': {'kind': 'sheet_quote', 'column': 'Graphic Designer Task', 'text': '5 slides'}},
                'sections': [], 'items': items, 'members': members,
                'caption_claims': [quote('Messenger for 10% until 31 October', 'Marketer Action')],
                'slug': 'halloween-personality', 'scene_theme': quote('Halloween', 'Product / Topic')}

    def _patch(self, target, name, new):
        p = patch.object(target, name, new)
        p.start()
        self.addCleanup(p.stop)

    def write_config(self):
        (self.root / 'config').mkdir(exist_ok=True)
        (self.root / 'config/workflow.json').write_text(json.dumps(self.cfg))

    def snapshot(self, source, cfg, jobs):
        expected = {j['id']: copy.deepcopy(self.live[j['id']]) for j in jobs if j['id'] in self.live}
        dates = {j['date']: {'delivery_header_projection': {'assignment_values': [
            {'source_row': r['source_row'], 'raw_assignment': self.assign[r['id']]}
            for r in self.live.values() if r['date'] == j['date']]}} for j in jobs}
        return {'expected': expected, 'dates': dates, 'held_dates': {}, 'source_sha256': self.live_sha}

    def drive_id(self, path):
        try:
            return self.ids[str(Path(path))]
        except KeyError:
            raise OSError('no id: ' + str(path))

    def kind(self, mid):
        return next(m['kind'] for m in self.binding['members'] if m['id'] == mid)

    def prepare(self, mid, **changes):
        args = dict(creative=self.creative, guide=self.guides[self.kind(mid)], selection_manifest=self.selection,
                    inventory=self.inventory, out_dir=self.root / 'outputs/carousel')
        args.update(changes)
        return sc.prepare(self.root, JOB, mid, **args)

    def build(self):
        root = self.root
        self.creative = png(root / 'outputs/creative/original.png', (800, 1000), (40, 40, 60), root=root)
        (root / 'outputs/ref').mkdir(parents=True)
        (root / 'outputs/ref/inventory.json').write_text(json.dumps({'visual_reviews': [
            {'file_id': 'drive-1', 'sha256': self.creative['sha256']}]}))
        (root / 'outputs/ref/selection.json').write_text(json.dumps({'revision': 'inspiration-selection-r1',
            'selected': {'file_id': 'drive-1', 'original_sha256': self.creative['sha256']}}))
        self.inventory = {'path': 'outputs/ref/inventory.json', 'sha256': sc.sha_file(root / 'outputs/ref/inventory.json')}
        self.selection = {'path': 'outputs/ref/selection.json', 'sha256': sc.sha_file(root / 'outputs/ref/selection.json')}
        self.guides = {}
        for kind in ('cover', 'persona', 'section'):
            p = root / f'outputs/carousel/guide-{kind}.png'
            self.guides[kind] = {'path': str(p.relative_to(root)), **sc.write_guide(p, kind)}
        self.requests = {mid: self.prepare(mid) for mid in self.BUILT}
        self.register({mid: 'authorized' for mid in self.BUILT})
        self.chains, self.receipts, self.members = {}, {}, {}
        for mid in self.BUILT:
            master = root / f'outputs/carousel/{mid}/master.png'
            im = Image.new('RGB', (1024, 1280), (12, 14, 30))
            ImageDraw.Draw(im).ellipse([330, 300, 700, 820], fill=(150, 140, 110))
            im.save(master)
            self.chains[mid] = sc.bind(root, self.requests[mid]['path'], master, attestation='Worker sent exactly this request once.')
            self.receipts[mid] = sc.render(root, JOB, self.chains[mid], root / f'outputs/carousel/{mid}/render')
            self.members[mid] = sc.member_record(root, JOB, self.receipts[mid], asset_id=f'{mid}-4x5')
        self.write_manifest([self.members[m] for m in self.BUILT])

    def requests_body(self, mid):
        return sc.read_request(self.requests[mid]['path'])[1]

    def index(self, mid):
        return next(m['index'] for m in self.binding['members'] if m['id'] == mid)

    def register(self, statuses, request_ids=None):
        rows = [{'job': JOB, 'role': sc.scene_role(self.index(mid)),
                 'request_id': (request_ids or {}).get(mid) or self.requests[mid]['request_id'], 'status': status}
                for mid, status in statuses.items()]
        (self.root / 'data/state/first-try-generation-attempts.json').write_text(json.dumps(
            {'revision': 'first-try-generation-attempts-r1', 'attempts': rows}))

    def write_manifest(self, members, name='manifest.json'):
        p = self.root / 'data/state' / name
        p.write_text(json.dumps({'revision': first.REVISION, 'authorization': first.AUTH, 'exports': members}))
        self.manifest = p
        return p

    def marker(self):
        return {'revision': first.REVISION, 'manifest': {'path': str(self.manifest), 'sha256': sc.sha_file(self.manifest)},
                'authorization': first.AUTH}

    def body(self, mid='vampire'):
        validated = first.validate_manifest(self.store, self.manifest)
        hit = next(m for m in validated['members'] if m['asset']['asset_id'] == f'{mid}-4x5')
        j, cfg = first.current_job(self.store, JOB)
        return desktop.plan_file(self.store, j, hit['asset'], desktop.destination(j, cfg), first_try_authority=self.marker())

    def edit(self, rel, data=b' tampered'):
        p = self.root / rel
        p.write_bytes(p.read_bytes() + data)

    def rebind(self, binding=None, **changes):
        self.binding = {**(binding or self.binding), **changes}
        self.cfg['production_scope']['carousels'][JOB] = self.binding
        self.write_config()

    def effective(self):
        return scope.load_effective(self.root)[0]


class ScopeTests(Env):
    def test_absent_key_keeps_projection_byte_identical(self):
        queue = {'jobs': copy.deepcopy(self.jobs)}
        for policy in ({'exceptions': {}, 'primaries': {}},
                       {'exceptions': {}, 'primaries': {}, 'editorials': {}, 'source_holds': {}}):
            with self.subTest(policy=sorted(policy)):
                base = scope.effective_production(queue, {'production_scope': copy.deepcopy(policy)})
                self.assertNotIn('carousel_drafts', base)
                self.assertEqual(scope.classify(base, JOB)[0], 'ordinary')
                other = scope.effective_production(queue, {'production_scope': {**copy.deepcopy(policy), 'carousels': {}}})
                self.assertEqual(json.dumps({k: v for k, v in other.items() if k != 'carousel_drafts'}, sort_keys=True),
                                 json.dumps(base, sort_keys=True))
                self.assertEqual(other['carousel_drafts'], [])

    def test_valid_binding_is_carousel_never_ordinary_or_editorial(self):
        s = self.effective()
        self.assertEqual([d['id'] for d in s['carousel_drafts']], [JOB])
        self.assertEqual(s['carousel_drafts'][0]['members'], 5)
        self.assertNotIn(JOB, [j['id'] for j in s['ordinary']])
        self.assertNotIn('editorial_drafts', s)
        with self.assertRaisesRegex(ValueError, 'not ordinary new production'):
            scope.require_new_production(self.root, JOB, purpose='image preparation')
        with self.assertRaisesRegex(ValueError, 'not a bound source editorial'):
            scope.require_editorial(self.root, JOB, purpose='editorial delivery')
        self.assertEqual(scope.require_carousel(self.root, JOB, purpose='x')['binding_sha256'], self.bsha)
        with self.assertRaisesRegex(ValueError, 'not a bound source carousel'):
            scope.require_carousel(self.root, ORD, purpose='x')

    def test_r149_a_single_product_carousel_never_replaces_the_family(self):
        one = copy.deepcopy(self.binding)
        one['items'] = one['items'][:1]
        one['members'] = one['members'][:2]
        one['format_decision'].update(item_count=1, member_count=2)
        self.rebind(one)
        s = self.effective()
        self.assertEqual(scope.classify(s, JOB)[0], 'held')
        self.assertIn('single_product_carousel_replaces_family', json.dumps(s))
        self.assertEqual(s['carousel_drafts'], [])
        with patch.object(scope, 'REFUSE_REPLACEMENT_VIEW_CAROUSELS', False):
            self.assertEqual(scope.classify(self.effective(), JOB)[0], 'carousel_drafts')  # the binding itself validates

    def test_scope_conflicts_and_unknown_jobs(self):
        hold = {'source_row': 127, 'brief_revision': BRIEF, 'source_sha256': SRC, 'reason': 'five slides'}
        for key, value in (('source_holds', {JOB: hold}), ('editorials', {JOB: {'kind': 'x'}}),
                           ('primaries', {JOB: {'status': 'approved'}})):
            with self.subTest(key):
                cfg = copy.deepcopy(self.cfg)
                cfg['production_scope'][key] = value
                s = scope.effective_production({'jobs': copy.deepcopy(self.jobs)}, cfg)
                self.assertEqual(scope.classify(s, JOB), ('held', unittest.mock.ANY))
                self.assertEqual(scope.classify(s, JOB)[1]['reason'], 'scope_binding_conflict')
                self.assertEqual(s['carousel_drafts'], [])
        cfg = copy.deepcopy(self.cfg)
        cfg['production_scope']['carousels']['2026-10-28-evening'] = copy.deepcopy(self.binding)
        s = scope.effective_production({'jobs': copy.deepcopy(self.jobs)}, cfg)
        self.assertTrue(any(n['reason'] == 'binding_without_source_row' and '2026-10-28-evening' in n['message']
                            for n in s['notices']))
        self.assertEqual([d['id'] for d in s['carousel_drafts']], [JOB])

    def test_shared_slot_holds_every_record(self):
        jobs = copy.deepcopy(self.jobs) + [job('2026-10-27-evening-b', 128, '2026-10-27', 'evening', 'Dior', 'e' * 64)]
        s = scope.effective_production({'jobs': jobs}, self.cfg)
        self.assertEqual(s['carousel_drafts'], [])
        reasons = {h['job']: h['reason'] for h in s['held']}
        self.assertEqual(reasons[JOB], 'carousel_slot_conflict')
        # The rival is held too (the r110 duplicate-slot hold may already have claimed it); none is chosen.
        self.assertIn(reasons['2026-10-27-evening-b'], ('carousel_slot_conflict', 'duplicate_perfume_in_slot'))
        self.assertNotIn('2026-10-27-evening-b', [j['id'] for j in s['ordinary']])
        self.assertTrue(any(n['reason'] == 'carousel_slot_conflict' for n in s['notices']))

    def test_live_source_drift_holds(self):
        drifts = {
            'live brief': lambda: self.live[JOB].update(brief_revision='f' * 64),
            'live workbook sha': lambda: setattr(self, 'live_sha', '6' * 64),
            'live persona quote removed': lambda: self.live[JOB]['source'].update(
                {'Graphic Designer Task': TASK.replace('The Ghost', 'The Spectre')}),
            'live assignment': lambda: self.assign.update({JOB: 'Simon'}),
            'instruction receipt bytes': lambda: self.edit(self.receipt_pin['path'], b' '),
        }
        for name, change in drifts.items():
            with self.subTest(name):
                saved = (copy.deepcopy(self.live), self.live_sha, dict(self.assign))
                change()
                with self.assertRaises(ValueError):
                    scope.require_carousel(self.root, JOB, purpose='x')
                self.live, self.live_sha, self.assign = saved
                if name == 'instruction receipt bytes':
                    p = self.root / self.receipt_pin['path']
                    p.write_bytes(p.read_bytes()[:-1])
        self.assertEqual(scope.require_carousel(self.root, JOB, purpose='x')['binding_sha256'], self.bsha)

    def test_binding_schema_rejections(self):
        raw = self.jobs[0]
        b = self.binding

        def items(fn):
            x = copy.deepcopy(b)
            fn(x)
            return x
        cases = {
            'item dropped': items(lambda x: (x['items'].pop(), x['format_decision'].update(item_count=3))),
            'declared item_count differs': items(lambda x: x['format_decision'].update(item_count=5)),
            'item renamed off the sheet': items(lambda x: x['items'][1]['sheet_name'].update(text='Beta Rose')),
            'items out of sheet order': items(lambda x: x['items'].reverse()),
            'item depicted twice': items(lambda x: x['members'][2].update(item_ids=['alpha'])),
            'persona with two items': items(lambda x: x['members'][1].update(item_ids=['alpha', 'beta'])),
            'cover not first': items(lambda x: x['members'].reverse()),
            'cover depicts a product': items(lambda x: x['members'][0].update(item_ids=['alpha'])),
            'size is not 1080x1350': items(lambda x: x['format_decision'].update(size=[1440, 1800])),
            'recovered history': items(lambda x: x['format_decision'].update(recovered_history=True)),
            'cta line role': items(lambda x: x['members'][1]['text_lines'].append(line('cta', 'Messenger', 'Marketer Action'))),
            'item line omitted': items(lambda x: x['members'][1].update(text_lines=[line('persona', 'The Witch')])),
            'caption from a design column': items(lambda x: x['caption_claims'].append(quote('5 slides'))),
            'catalog cutout key': items(lambda x: x['items'][0]['identity'].update(cutout={'path': 'x', 'sha256': 'a' * 64})),
            'identity brand differs': items(lambda x: x['items'][0]['identity'].update(brand='Otherbrand')),
            'decor not quoted': items(lambda x: x['members'][1]['decor'].append(quote('a golden skull'))),
            'chosen light missing': items(lambda x: x['members'][0].pop('lighting')),
            'fill listed before key': items(lambda x: x['members'][2]['lighting']['sources'].reverse()),
            'untyped light setup': items(lambda x: x['members'][3]['lighting'].update(light_setup='default_warm')),
            'duplicate member slug': items(lambda x: x['members'][2].update(slug='the-witch')),
            'unknown hold reason': items(lambda x: x.update(supersedes_hold_reason='')),
            'assignment': items(lambda x: x.update(assignment='Simon')),
        }
        for name, entry in cases.items():
            with self.subTest(name):
                with self.assertRaises(ValueError):
                    sc.validate_binding(raw, entry)
        self.assertEqual(sc.validate_binding(raw, b), self.bsha)
        with self.assertRaisesRegex(ValueError, 'another production hold'):
            sc.validate_binding({**raw, 'production_hold': {'reason': 'x'}}, b)
        self.assertEqual(sc.validate_binding({**raw, 'production_hold': {'reason': 'pending'}},
                                             {**b, 'supersedes_hold_reason': 'pending'}),
                         sc.digest({**b, 'supersedes_hold_reason': 'pending'}))

    def test_root_exact_section_shape_keeps_all_24_items(self):
        raw, entry = section_binding()
        sc.validate_binding(raw, entry)
        self.assertEqual(len(entry['items']), 24)
        self.assertEqual([len(m['item_ids']) for m in entry['members']], [3] * 8)
        self.assertEqual(sum(x['identity'] is None for x in entry['items']), 15)
        self.assertEqual(len({sc.slot(m['index']) for m in entry['members']}), 8)
        for name, change in (('one item dropped', lambda x: x['members'][7]['item_ids'].pop()),
                             ('item outside its section', lambda x: x['items'][0].update(section=2)),
                             ('two-item section', lambda x: (x['items'].pop(), x['format_decision'].update(item_count=23))),
                             ('slide count without root choice', lambda x: x['format_decision'].update(
                                 basis={'kind': 'inferred', 'note': 'eight'})),
                             ('section title not quoted', lambda x: x['sections'][0]['title'].update(text='Theme 1'))):
            with self.subTest(name):
                bad = copy.deepcopy(entry)
                change(bad)
                with self.assertRaises(ValueError):
                    sc.validate_binding(raw, bad)
        held = [sc.member_status(self.root, entry, m) for m in entry['members']]
        self.assertTrue(all(status == 'held' for status, _ in held))  # fake pins: nothing becomes runnable
        self.assertIn('identity_missing', held[7][1])
        # A section prompt for three source-backed items stays within 150 words, three direct originals.
        member = entry['members'][0]
        inputs = [{'kind': 'authentic_original', 'item': i, 'path': 'p', 'sha256': 'a' * 64} for i in member['item_ids']]
        inputs += [{'kind': 'creative_original'}, {'kind': 'guide'}]
        prompt = sc.compile_prompt(entry, member, inputs)
        self.assertLessEqual(len(prompt.split()), sc.PROMPT_LIMIT)
        self.assertIn('exactly three authentic perfume bottles', prompt)

    def test_root_exact_persona_shape(self):
        members = self.binding['members']
        self.assertEqual([m['kind'] for m in members], ['cover', 'persona', 'persona', 'persona', 'persona'])
        self.assertEqual([sc.role(m['index']) for m in members], [f'carousel-0{i}' for i in range(1, 6)])
        self.assertEqual(len({sc.scene_role(m['index']) for m in members}), 5)
        self.assertEqual(len(self.binding['items']), 4)


class DispatchTests(Env):
    def test_idempotent_prepare_inputs_and_registry_untouched(self):
        registry = (self.root / 'data/state/first-try-generation-attempts.json').read_bytes()
        self.assertEqual(self.prepare('vampire'), self.requests['vampire'])
        self.assertEqual((self.root / 'data/state/first-try-generation-attempts.json').read_bytes(), registry)
        kinds = {}
        for mid in BUILT:
            _, body = sc.read_request(self.requests[mid]['path'])
            kinds[mid] = [x['kind'] for x in body['inputs']]
            self.assertLessEqual(len(body['inputs']), sc.MAX_INPUTS)
            self.assertLessEqual(len(body['prompt'].split()), sc.PROMPT_LIMIT)
            self.assertIs(body['automatic_retry'], False)
            self.assertEqual(body['first_try_workflow_revision'], 'first-try-workflow-r1')
            self.assertEqual(body['role'], sc.scene_role(self.index(mid)))
        self.assertEqual(kinds['cover'], ['creative_original', 'guide'])
        self.assertEqual(kinds['vampire'], ['authentic_original', 'creative_original', 'guide'])
        self.assertEqual(kinds['witch'], ['authentic_sheet', 'creative_original', 'guide'])
        _, cover = sc.read_request(self.requests['cover']['path'])
        self.assertIn('Show no perfume', cover['prompt'])
        self.assertEqual(cover['identities'], {})
        _, vampire = sc.read_request(self.requests['vampire']['path'])
        self.assertIn('never ingredients or scent claims: red velvet; a crystal goblet', vampire['prompt'])
        self.assertIn('Otherbrand Beta Rouge Eau de Parfum 50 ml', vampire['prompt'])
        self.assertEqual(vampire['identities']['beta']['originals'], self.identities['beta']['originals'])
        # r124 chosen light is pinned in every request and stated before the creative original.
        for mid in BUILT:
            _, body = sc.read_request(self.requests[mid]['path'])
            member = next(m for m in self.binding['members'] if m['id'] == mid)
            self.assertEqual(body['lighting_choice_revision'], 'lighting-choice-r1')
            self.assertEqual(body['lighting'], member['lighting'])
            key = f"key {member['lighting']['sources'][0]['colour']}"
            self.assertLess(body['prompt'].index(key), body['prompt'].index('creative original'))
            self.assertIn('colours backdrop, surfaces and props only', body['prompt'])
        self.assertIn('Light: hard raking, key cool blue moonlight; rim pale cyan', self.requests_body('witch')['prompt'])
        self.assertIn('authentic bottle and natural decor colours never change', vampire['prompt'])
        other = png(self.root / 'outputs/creative/other.png', (800, 1000), (90, 40, 60), root=self.root)
        with self.assertRaises(ValueError):
            self.prepare('vampire', creative=other)

    def test_lossless_sheet_and_4x5_guides(self):
        _, body = sc.read_request(self.requests['witch']['path'])
        sheet = body['inputs'][0]
        with Image.open(self.root / sheet['path']) as im:
            canvas = im.convert('RGBA')
        for rect, original in zip(sheet['rectangles'], self.identities['alpha']['originals']):
            self.assertEqual(rect['sha256'], original['sha256'])
            with Image.open(self.root / original['path']) as o:
                self.assertEqual(canvas.crop(tuple(rect['box'])).tobytes(), o.convert('RGBA').tobytes())
        for kind in ('cover', 'persona', 'section'):
            data = sc.guide_bytes(kind)
            self.assertEqual(data, sc.guide_bytes(kind))
            import io
            with Image.open(io.BytesIO(data)) as g:
                self.assertEqual(g.size, (1024, 1280))
                self.assertEqual(g.size[0] * 5, g.size[1] * 4)
        self.assertNotEqual(sc.guide_bytes('persona'), sc.guide_bytes('section'))

    def test_identity_missing_and_variant_mismatch_hold_only_that_member(self):
        with self.assertRaisesRegex(ValueError, 'identity_missing: delta'):
            self.prepare('pumpkin')
        review = self.reviews['gamma']
        data = json.loads(review.read_text())
        review.write_text(json.dumps({**data, 'size': '100 ml'}))
        b = copy.deepcopy(self.binding)
        b['items'][2]['identity']['review']['sha256'] = sc.sha_file(review)
        self.rebind(b)
        with self.assertRaisesRegex(ValueError, 'identity_variant_mismatch: gamma size'):
            self.prepare('ghost')
        status = {m['id']: sc.member_status(self.root, self.binding, m)[0] for m in self.binding['members']}
        self.assertEqual(status, {'cover': 'runnable', 'witch': 'runnable', 'vampire': 'runnable',
                                  'ghost': 'held', 'pumpkin': 'held'})
        # An original outside the factual review's inspected views is never identity evidence.
        stray = png(self.root / 'outputs/products/gamma/stray.png', (100, 100), (1, 2, 3), root=self.root)
        b = copy.deepcopy(self.binding)
        review.write_text(json.dumps(data))
        b['items'][2]['identity']['review']['sha256'] = sc.sha_file(review)
        b['items'][2]['identity']['originals'] = [stray]
        self.rebind(b)
        with self.assertRaisesRegex(ValueError, 'not an inspected reference'):
            self.prepare('ghost')

    def test_reference_contradicting_the_presentation_holds_only_that_member(self):
        review = self.reviews['gamma']
        data = json.loads(review.read_text())
        for change, why in (({'size': '100 ml'}, 'shows 100 ml, not 50 ml'), ({'exact_product_match': False}, 'not the exact product'),
                            ({'object': 'editorial_material'}, 'is a editorial_material')):
            with self.subTest(change=change):
                views = [dict(v) for v in data['bottle_references']['views']]
                views[0].update(change)
                review.write_text(json.dumps({**data, 'bottle_references': {'views': views}}))
                b = copy.deepcopy(self.binding)
                b['items'][2]['identity']['review']['sha256'] = sc.sha_file(review)
                self.rebind(b)
                with self.assertRaisesRegex(ValueError, 'reference_presentation_mismatch: gamma .*' + why):
                    self.prepare('ghost')
                status = {m['id']: sc.member_status(self.root, self.binding, m)[0] for m in self.binding['members']}
                self.assertEqual((status['ghost'], status['witch'], status['vampire']), ('held', 'runnable', 'runnable'))
        # packaging or label alone never vouches for the bottle the prompt preserves
        for objects in (['packaging'], ['label', 'packaging']):
            with self.subTest(objects=objects):
                views = [{**v, 'object': objects[k % len(objects)]} for k, v in enumerate(data['bottle_references']['views'])]
                review.write_text(json.dumps({**data, 'bottle_references': {'views': views}}))
                b = copy.deepcopy(self.binding)
                b['items'][2]['identity']['review']['sha256'] = sc.sha_file(review)
                self.rebind(b)
                with self.assertRaisesRegex(ValueError, 'reference_presentation_mismatch: gamma has no selected original showing the bottle'):
                    self.prepare('ghost')
        views = [{**v, 'object': 'packaging'} for v in data['bottle_references']['views']]
        views[0]['object'] = 'Bottle_and_Packaging'  # one bottle-bearing original is enough, whatever its case
        review.write_text(json.dumps({**data, 'bottle_references': {'views': views}}))
        b = copy.deepcopy(self.binding)
        b['items'][2]['identity']['review']['sha256'] = sc.sha_file(review)
        self.rebind(b)
        self.assertEqual(sc.member_status(self.root, self.binding, next(m for m in self.binding['members'] if m['id'] == 'ghost'))[0], 'runnable')
        # unstated, unverified or descriptive evidence is unchanged
        views = [dict(v) for v in data['bottle_references']['views']]
        views[0].update({'size': 'unverified', 'exact_product_match': 'Matches the official presentation', 'object': 'bottle'})
        review.write_text(json.dumps({**data, 'bottle_references': {'views': views}}))
        b = copy.deepcopy(self.binding)
        b['items'][2]['identity']['review']['sha256'] = sc.sha_file(review)
        self.rebind(b)
        self.assertEqual(sc.member_status(self.root, self.binding, next(m for m in self.binding['members'] if m['id'] == 'ghost'))[0], 'runnable')

    def test_registry_states(self):
        path = self.requests['vampire']['path']
        self.register({})
        with self.assertRaisesRegex(ValueError, 'Root must register'):
            sc.preflight_dispatch(self.root, path)
        self.register({'vampire': 'authorized'})
        result = sc.preflight_dispatch(self.root, path)
        self.assertIs(result['automatic_retry'], False)
        self.assertEqual(result['role'], 'carousel-scene-03')
        self.register({'vampire': 'attempted'})
        with self.assertRaises(ValueError):
            sc.preflight_dispatch(self.root, path)
        self.register({'vampire': 'authorized'}, request_ids={'vampire': '0' * 64})
        with self.assertRaises(ValueError):
            sc.preflight_dispatch(self.root, path)

    def test_drift_between_prepare_and_dispatch_refuses(self):
        path = self.requests['witch']['path']
        _, body = sc.read_request(path)
        drifts = {
            'creative bytes': lambda: self.edit(self.creative['path']),
            'guide bytes': lambda: self.edit(self.guides['persona']['path']),
            'lossless sheet bytes': lambda: self.edit(body['inputs'][0]['path']),
            'authentic original bytes': lambda: self.edit(self.identities['alpha']['originals'][2]['path']),
            'factual review bytes': lambda: self.edit(self.identities['alpha']['review']['path'], b' '),
            'selection manifest': lambda: self.edit(self.selection['path'], b' '),
            'live brief': lambda: self.live[JOB].update(brief_revision='f' * 64),
            'binding re-hashed': lambda: self.rebind(caption_claims=[]),
            'live chosen light changed': lambda: self.rebind(members=[
                {**m, 'lighting': copy.deepcopy(LIGHTS[3])} if m['id'] == 'witch' else m for m in self.binding['members']]),
        }
        for name, change in drifts.items():
            with self.subTest(name):
                files = {p: p.read_bytes() for p in self.root.rglob('*') if p.is_file() and p.suffix != '.sqlite3'}
                saved = (copy.deepcopy(self.live), copy.deepcopy(self.cfg), copy.deepcopy(self.binding))
                change()
                with self.assertRaises(ValueError):
                    sc.preflight_dispatch(self.root, path)
                for p, data in files.items():
                    p.write_bytes(data)
                self.live, self.cfg, self.binding = saved
                self.write_config()
        self.assertEqual(sc.preflight_dispatch(self.root, path)['member_id'], 'witch')
        edited = json.loads(Path(path).read_text())
        edited['body']['prompt'] += ' extra'
        Path(path).write_text(json.dumps(edited))
        with self.assertRaisesRegex(ValueError, 'edited after preparation'):
            sc.preflight_dispatch(self.root, path)

    def test_no_external_calls(self):
        def refuse(*args, **kwargs):
            raise AssertionError('network call attempted')
        with patch.object(socket.socket, 'connect', refuse), patch.object(socket, 'create_connection', refuse):
            sc.preflight_dispatch(self.root, self.requests['cover']['path'])
            sc.verify_member(self.root, JOB, self.members['witch'])
            sc.coverage(self.root, JOB, list(self.members.values()))

    def test_ordinary_and_editorial_roles_never_accepted(self):
        data = json.loads(Path(self.requests['cover']['path']).read_text())
        for bad in ('hero', 'editorial-scene', 'studio'):
            body = {**data['body'], 'role': bad}
            p = self.root / f'outputs/carousel/bad-{bad}.json'
            p.write_bytes(sc.canonical({'request_id': sc.digest(body), 'body': body}))
            with self.subTest(bad), self.assertRaisesRegex(ValueError, 'only a carousel-scene role'):
                sc.read_request(p)


class R83Tests(Env):
    """Fresh preparation and unattempted dispatch need the whole r83 inventory: complete, fresh, this run's, reviewed."""
    def setUp(self):
        super().setUp()
        self.r83_calls.side_effect = REAL_VALIDATE_INVENTORY

    def r83_inventory(self, name, run='run-1', active='run-1', shift=0, **change):
        from datetime import datetime, timedelta, timezone
        from drive_reference_review import FOLDER_ID
        now = datetime.now(timezone.utc) - timedelta(hours=shift)
        at = lambda minutes: (now - timedelta(minutes=minutes)).isoformat()
        ref = self.root / 'outputs/r83' / name
        ref.mkdir(parents=True)
        size = (self.root / self.creative['path']).stat().st_size
        meta = {'id': 'drive-1', 'title': 'original.png', 'mime_type': 'image/png', 'modified_time': '2026-10-01T00:00:00Z', 'size': size}
        (ref / 'raw-root.json').write_text(json.dumps({'id': FOLDER_ID, 'files': [meta]}))
        (ref / 'download-1.json').write_text(json.dumps({'id': 'drive-1', 'modified_time': meta['modified_time'], 'file_size_bytes': size}))
        body = {'complete': True, 'folder_id': FOLDER_ID, 'run_id': run, 'drive_connected_at': at(90), 'checked_at': at(70),
                'folder_listings': [{'folder_id': FOLDER_ID, 'method': 'fetch', 'path': 'raw-root.json',
                                     'sha256': sc.sha_file(ref / 'raw-root.json'), 'fetched_at': at(80)}],
                'files': [meta],
                'visual_reviews': [{'file_id': 'drive-1', 'run_id': run, 'status': 'visually_reviewed', 'fetched_at': at(60),
                                    'reviewed_at': at(50), 'path': '../../creative/original.png', 'sha256': self.creative['sha256'],
                                    'modified_time': meta['modified_time'],
                                    'observation': 'Low warm key light from the left over a dark satin backdrop.',
                                    'download_receipt': {'path': 'download-1.json', 'sha256': sc.sha_file(ref / 'download-1.json')}}]}
        for key, value in change.items():
            if key == 'review_status':
                body['visual_reviews'][0]['status'] = value
            else:
                body[key] = value
        (ref / 'inventory.json').write_text(json.dumps(body))
        state = self.root / 'data/state'
        state.mkdir(parents=True, exist_ok=True)
        (state / 'active-reference-run.json').write_text(json.dumps({'status': 'active', 'run_id': active, 'started_at': at(120)}))
        return {'path': f'outputs/r83/{name}/inventory.json', 'sha256': sc.sha_file(ref / 'inventory.json')}

    def test_fresh_preparation_needs_a_complete_current_run_reviewed_inventory(self):
        good = self.r83_inventory('good')
        self.prepare('vampire', inventory=good, out_dir=self.root / 'outputs/carousel-good')
        for name, why, kwargs in (('incomplete', 'Complete recursive Drive inventory required', {'complete': False}),
                                  ('stale', 'Refresh Drive reference listing', {'shift': 30}),
                                  ('wrong-run', 'current workflow run ID', {'active': 'run-2'}),
                                  ('unreviewed', 'new visual review in this run', {'review_status': 'not_reviewed'})):
            with self.subTest(name), self.assertRaisesRegex(ValueError, why):
                self.prepare('vampire', inventory=self.r83_inventory(name, **kwargs), out_dir=self.root / f'outputs/carousel-{name}')

    def test_unattempted_dispatch_rechecks_the_whole_inventory(self):
        # the shared fixture's requests pin a reviews-only inventory: dispatch now refuses it
        self.r83_inventory('active-run-only')  # writes the active workflow run
        with self.assertRaisesRegex(ValueError, 'Complete recursive Drive inventory required'):
            sc.preflight_dispatch(self.root, self.requests['witch']['path'])

    def test_a_fresh_request_dispatches_until_its_run_ends(self):
        request = self.prepare('vampire', inventory=self.r83_inventory('fresh'), out_dir=self.root / 'outputs/carousel-fresh')
        self.register({'vampire': 'authorized'}, request_ids={'vampire': request['request_id']})
        self.assertEqual(sc.preflight_dispatch(self.root, request['path'])['request_id'], request['request_id'])
        # a later workflow run (or a listing over 24 hours old) needs a new preparation: dispatch refuses
        (self.root / 'data/state/active-reference-run.json').write_text(json.dumps(
            {'status': 'active', 'run_id': 'run-2', 'started_at': '2026-10-17T00:00:00+00:00'}))
        with self.assertRaisesRegex(ValueError, 'current workflow run ID'):
            sc.preflight_dispatch(self.root, request['path'])


class RenderTests(Env):
    def test_render_size_logos_and_honest_receipt(self):
        for mid in BUILT:
            receipt = json.loads((self.root / self.receipts[mid]['path']).read_text())
            with Image.open(self.root / receipt['output']['path']) as im:
                self.assertEqual(im.size, (1080, 1350))
            self.assertIs(receipt['quality_pass_claimed'], False)
            self.assertTrue(receipt['visual_review_required'])
            self.assertEqual(receipt['member_id'], mid)
            self.assertEqual([x['text'] for x in receipt['lines'] if x['role'] != 'subtitle'],
                             [x['text'] for x in next(m for m in self.binding['members'] if m['id'] == mid)['text_lines']])
        brands = lambda mid: [b['brand'] for b in json.loads((self.root / self.receipts[mid]['path']).read_text())['logos']['brands']]
        self.assertEqual(brands('cover'), [])
        self.assertEqual(brands('witch'), ['Testbrand'])
        self.assertEqual(brands('vampire'), ['Otherbrand'])
        self.assertEqual(self.members['vampire']['slot'], 'carousel-03:carousel-4x5')
        self.assertEqual(self.members['vampire']['role'], 'carousel-03')
        self.assertEqual(len({m['slot'] for m in self.members.values()}), 3)
        self.assertEqual(len({m['asset_id'] for m in self.members.values()}), 3)

    def test_render_never_overwrites_and_missing_logo_fails(self):
        with self.assertRaisesRegex(ValueError, 'fresh path'):
            sc.render(self.root, JOB, self.chains['vampire'], self.root / 'outputs/carousel/vampire/render')
        reg = self.root / 'data/state/brand-logos.json'
        d = json.loads(reg.read_text())
        reg.write_text(json.dumps({'brands': [x for x in d['brands'] if x['id'] != 'otherbrand']}))
        with self.assertRaisesRegex(ValueError, 'Verified brand logo required'):
            sc.render(self.root, JOB, self.chains['vampire'], self.root / 'outputs/carousel/vampire/render-2')


class CoverageTests(Env):
    def test_partial_coverage_is_honest_and_keeps_present_members(self):
        cov = sc.coverage(self.root, JOB, [self.members[m] for m in BUILT])
        self.assertEqual([m['id'] for m in cov['required_members']], ['cover', 'witch', 'vampire', 'ghost', 'pumpkin'])
        self.assertEqual([p['id'] for p in cov['present']], ['cover', 'vampire', 'witch'])
        missing = {m['id']: m['reason'] for m in cov['missing']}
        self.assertEqual(missing['ghost'], 'not_rendered_or_not_enrolled')
        self.assertIn('identity_missing: delta', missing['pumpkin'])
        self.assertTrue(cov['partial'])
        self.assertEqual(cov['items_declared'], 4)
        self.assertEqual(cov['items_missing_identity'], ['delta'])
        self.assertIs(cov['quality_pass_claimed'], False)
        # Present members still validate for delivery while two members stay missing.
        validated = first.validate_manifest(self.store, self.manifest)
        self.assertEqual(len(validated['members']), 3)
        with self.assertRaises(ValueError):
            sc.coverage(self.root, JOB, [{**self.members['witch'], 'quality_pass_claimed': True}])


def export_examples(test, mids):
    """Optional: copy actual rendered slides and receipts for human inspection (no visual QA is claimed)."""
    target = os.environ.get('CAROUSEL_RENDER_EXAMPLES')
    if not target:
        return
    folder = Path(target) / type(test).__name__
    folder.mkdir(parents=True, exist_ok=True)
    for mid in mids:
        receipt = json.loads((test.root / test.receipts[mid]['path']).read_text())
        shutil.copyfile(test.root / receipt['output']['path'], folder / Path(receipt['output']['path']).name)
        shutil.copyfile(test.root / test.receipts[mid]['path'], folder / f'{mid}-render-receipt.json')


class ThemeTests(Env):
    def test_theme_comes_only_from_the_bound_sheet_quote(self):
        for mid in self.BUILT:
            self.assertIn('Photorealistic 4:5 portrait Halloween scene', self.requests_body(mid)['prompt'])
        self.register({'witch': 'authorized'})
        self.assertEqual(sc.preflight_dispatch(self.root, self.requests['witch']['path'])['member_id'], 'witch')
        with self.assertRaisesRegex(ValueError, 'scene theme is not an exact substring'):
            sc.validate_binding(self.jobs[0], {**self.binding, 'scene_theme': quote('Christmas')})
        with self.assertRaises(ValueError):
            sc.validate_binding(self.jobs[0], {**self.binding, 'scene_theme': quote('Pick your Halloween personality.',
                                                                                     'Product / Topic')})
        self.rebind(scene_theme=None)  # live binding drift: the replayed themed request no longer re-derives
        with self.assertRaises(ValueError):
            sc.preflight_dispatch(self.root, self.requests['witch']['path'])


class BrandTests(Env):
    def rebrand_gamma_review(self, **changes):
        review = self.reviews['gamma']
        data = {**json.loads(review.read_text()), **changes}
        review.write_text(json.dumps(data))
        b = copy.deepcopy(self.binding)
        b['items'][2]['identity']['review']['sha256'] = sc.sha_file(review)
        if 'product_name' in changes:
            b['items'][2]['identity']['product_name'] = changes['product_name']
        self.rebind(b)

    def test_foreign_or_unsupported_brand_is_refused(self):
        b = copy.deepcopy(self.binding)
        b['items'][2].update(brand='Otherbrand')
        b['items'][2]['identity']['brand'] = 'Otherbrand'
        self.rebind(b)  # same name, concentration and size: never enough to vouch for another brand
        with self.assertRaisesRegex(ValueError, 'identity_brand_unsupported: gamma'):
            self.prepare('ghost')
        self.rebind(self.make_binding())
        self.rebrand_gamma_review(brand='Otherbrand')
        with self.assertRaisesRegex(ValueError, 'identity_brand_mismatch: gamma'):
            self.prepare('ghost')
        self.rebrand_gamma_review(brand='TESTBRAND')
        self.assertEqual(self.prepare('ghost')['member_id'], 'ghost')

    def test_only_registered_aliases_prefix_a_review_name(self):
        self.rebrand_gamma_review(product_name='TB Maison Gamma Blanc')
        with self.assertRaisesRegex(ValueError, 'identity_brand_unsupported'):
            self.prepare('ghost')
        reg = self.root / 'data/state/brand-logos.json'
        d = json.loads(reg.read_text())
        next(x for x in d['brands'] if x['id'] == 'testbrand')['aliases'] = ['TB Maison']
        reg.write_text(json.dumps(d))
        self.rebrand_gamma_review(product_name='TB Maison Gamma Blanc')
        self.assertEqual(self.prepare('ghost')['member_id'], 'ghost')


class DisplayTests(Env):
    def test_brand_prefix_removed_only_when_verified_and_subtitle_only_when_sourced(self):
        lines = lambda mid: json.loads((self.root / self.receipts[mid]['path']).read_text())['lines']
        witch = {x['role']: x for x in lines('witch')}
        self.assertEqual(witch['item']['text'], 'Testbrand Alpha Noir Eau de Parfum')  # full quote retained
        self.assertEqual(witch['item']['display_text'], 'Alpha Noir Eau de Parfum')
        self.assertEqual(witch['item']['brand_prefix_removed'], 'Testbrand')
        self.assertNotIn('subtitle', witch)  # no sourced subtitle, none fabricated
        vampire = {x['role']: x for x in lines('vampire')}
        self.assertEqual(vampire['item']['display_text'], 'Beta Rouge')
        self.assertIsNone(vampire['item']['brand_prefix_removed'])
        self.assertEqual(vampire['subtitle']['text'], 'Night Edition')
        self.assertEqual(vampire['subtitle']['basis']['kind'], 'review_subtitle')
        self.assertLess(vampire['subtitle']['font_size'], vampire['item']['font_size'])
        for mid in self.BUILT:
            receipt = json.loads((self.root / self.receipts[mid]['path']).read_text())
            for x in receipt['lines']:
                floor = sc.TYPE['subtitle' if x['role'] == 'subtitle' else 'name'][1] * 1350 * 360 / 1080
                self.assertGreaterEqual(x['mobile_px_at_360'], round(floor, 2) - .01)
            self.assertIs(receipt['quality_pass_claimed'], False)
        export_examples(self, self.BUILT)


class SectionEnv(Env):
    """Root's row-121 shape at fixture scale: one section of three source-backed items and no scene theme."""
    BUILT = ('cover', 'section-1')

    def make_binding(self):
        b = super().make_binding()
        items = [x for x in b['items'] if x['id'] in ('alpha', 'beta', 'gamma')]
        for x in items:
            x['section'] = 1
        b['items'], b['scene_theme'], b['caption_claims'] = items, None, []
        b['sections'] = [{'index': 1, 'title': quote('Carousel')}]
        b['members'] = [b['members'][0], {
            'id': 'section-1', 'index': 2, 'kind': 'section', 'section': 1, 'slug': 'section-one',
            'item_ids': [x['id'] for x in items],
            'text_lines': [line('section', 'Carousel')] + [line('item', x['sheet_name']['text']) for x in items],
            'decor': [], 'lighting': copy.deepcopy(LIGHTS[2])}]
        b['format_decision'] = {**b['format_decision'], 'member_count': 2, 'item_count': 3,
                                'basis': {'kind': 'root_choice', 'note': 'Fixture section presentation chosen by root.'}}
        return b


class SectionTests(SectionEnv):
    def test_unthemed_section_prompt_and_readable_three_item_layout(self):
        section = self.requests_body('section-1')
        self.assertNotIn('Halloween', section['prompt'])
        self.assertTrue(section['prompt'].startswith('Photorealistic 4:5 portrait scene for "Carousel"'))
        self.assertTrue(self.requests_body('cover')['prompt'].startswith('Photorealistic 4:5 portrait scene for a carousel cover'))
        self.assertEqual([x['kind'] for x in section['inputs']], ['authentic_sheet'] * 3 + ['creative_original', 'guide'])
        receipt = json.loads((self.root / self.receipts['section-1']['path']).read_text())
        self.assertEqual([b['brand'] for b in receipt['logos']['brands']], ['Testbrand', 'Otherbrand', 'Testbrand'])
        items = [x for x in receipt['lines'] if x['role'] == 'item']
        self.assertEqual([x['display_text'] for x in items], ['Alpha Noir Eau de Parfum', 'Beta Rouge', 'Gamma Blanc'])
        for x in items:
            self.assertGreaterEqual(x['mobile_px_at_360'], round(sc.TYPE['name'][1] * 1350 / 3, 2) - .01)
        self.assertEqual(sc.verify_member(self.root, JOB, self.members['section-1'])['member_id'], 'section-1')
        self.assertIs(receipt['quality_pass_claimed'], False)
        export_examples(self, self.BUILT)

    def test_overflow_keeps_full_text_at_floor_and_reports_it(self):
        im = Image.new('RGBA', (300, 100))
        draw = ImageDraw.Draw(im)
        text = 'Extraordinarily Long Unbreakable Perfumename With Many Additional Words'
        font, size, wrapped, overflow = sc._fit(draw, text, self.root / sc.SERIF, True, 120, 40, 40, 30, 2)
        self.assertTrue(overflow)
        self.assertEqual(size, 30)
        self.assertEqual(' '.join(wrapped), text)  # nothing dropped or truncated


class GeometryTests(Env):
    SIZES = ((1086, 1448), (1448, 1086), (1920, 1080), (1500, 1000), (1028, 1285), (1023, 1279), (1024, 1280))

    def test_exif_rotated_master_is_cropped_as_displayed(self):
        out = self.root / 'outputs/geo-exif'
        request = self.prepare('ghost', out_dir=out)
        master = out / 'ghost/master.jpg'
        im = Image.new('RGB', (1000, 800), (20, 30, 40))  # stored landscape, displayed portrait (orientation 6)
        exif = Image.Exif(); exif[0x0112] = 6
        im.save(master, exif=exif)
        chain = sc.bind(self.root, request['path'], master, attestation='Worker sent exactly this request once.')
        receipt = json.loads((self.root / sc.render(self.root, JOB, chain, out / 'render')['path']).read_text())
        self.assertEqual(receipt['geometry']['source_size'], [800, 1000])  # the displayed orientation
        with Image.open(self.root / receipt['output']['path']) as output:
            self.assertEqual(output.convert('RGBA').getextrema()[3], (255, 255))  # no transparent padding

    def test_any_decodable_ratio_renders_a_genuine_4x5_crop(self):
        for w, h in self.SIZES:
            with self.subTest(size=(w, h)):
                out = self.root / f'outputs/geo-{w}x{h}'
                request = self.prepare('ghost', out_dir=out)
                master = out / 'ghost/master.png'
                im = Image.new('RGB', (w, h), (20, 30, 40))
                ImageDraw.Draw(im).rectangle([w // 3, h // 3, 2 * w // 3, 2 * h // 3], fill=(200, 180, 120))
                im.save(master)
                chain = sc.bind(self.root, request['path'], master, attestation='Worker sent exactly this request once.')
                rendered = sc.render(self.root, JOB, chain, out / 'render')
                receipt = json.loads((self.root / rendered['path']).read_text())
                g = receipt['geometry']
                x0, y0, x1, y1 = g['crop_box_pixels']
                self.assertEqual((x1 - x0) * 5, (y1 - y0) * 4)
                self.assertTrue(0 <= x0 and 0 <= y0 and x1 <= w and y1 <= h)
                self.assertEqual(x1 - x0, 4 * min(w // 4, h // 5))
                self.assertEqual(g['source_size'], [w, h])
                self.assertIsNone(g['primary_object_bounds'])
                with Image.open(self.root / receipt['output']['path']) as output:
                    self.assertEqual(output.size, (1080, 1350))
                trimmed = max(w - (x1 - x0), h - (y1 - y0)) > 4
                self.assertEqual('source_not_4x5_centered_genuine_crop_primary_bounds_unmeasured' in receipt['known_defects'],
                                 trimmed)
                self.assertEqual('source_crop_upscaled_to_1080x1350' in receipt['known_defects'], x1 - x0 < 1080)
                member = sc.member_record(self.root, JOB, rendered, asset_id=f'ghost-{w}x{h}')
                self.assertEqual(sc.verify_member(self.root, JOB, member)['member_id'], 'ghost')

    def test_undecodable_or_missing_media_fails_honestly(self):
        out = self.root / 'outputs/geo-bad'
        request = self.prepare('ghost', out_dir=out)
        bad = out / 'ghost/master.png'
        bad.write_bytes(b'not an image')
        with self.assertRaises((OSError, ValueError)):
            sc.bind(self.root, request['path'], bad, attestation='Worker sent exactly this request once.')
        with self.assertRaises((OSError, ValueError)):
            sc.bind(self.root, request['path'], out / 'ghost/missing.png', attestation='Worker sent exactly this request once.')
        self.assertEqual(list((out / 'ghost').glob('chain-*.json')), [])


def icc_profile(tag):
    """A real sRGB profile when Pillow's colour management is present, else deterministic stand-in bytes.

    Only byte preservation is tested here; no colour conversion is performed or claimed.
    """
    try:
        from PIL import ImageCms
        data = ImageCms.ImageCmsProfile(ImageCms.createProfile('sRGB')).tobytes()
        return data + tag.encode() if tag != 'A' else data
    except Exception:
        return ('stand-in-icc-' + tag).encode() * 24


def icc_png(path, size, color, icc, root):
    path.parent.mkdir(parents=True, exist_ok=True)
    Image.new('RGB', size, color).save(path, format='PNG', **({'icc_profile': icc} if icc else {}))
    return {'path': str(path.relative_to(root)), 'sha256': sc.sha_file(path)}


class SheetICCTests(Env):
    def test_identical_profile_kept_absent_deterministic_mixed_refused(self):
        a, b = icc_profile('A'), icc_profile('B')
        same = [icc_png(self.root / f'outputs/icc/same-{k}.png', (120 + k, 90), (30 * k, 60, 90), a, self.root) for k in range(3)]
        data, rects, icc_sha = sc.sheet_bytes(self.root, same)
        import hashlib, io
        with Image.open(io.BytesIO(data)) as sheet:
            self.assertEqual(sheet.info.get('icc_profile'), a)  # exact bytes, not converted or dropped
            canvas = sheet.convert('RGBA')
        self.assertEqual(icc_sha, hashlib.sha256(a).hexdigest())
        for rect, original in zip(rects, same):
            self.assertEqual(rect['icc_sha256'], icc_sha)
            with Image.open(self.root / original['path']) as o:
                self.assertEqual(o.info.get('icc_profile'), a)
                self.assertEqual(canvas.crop(tuple(rect['box'])).tobytes(), o.convert('RGBA').tobytes())
        bare = [icc_png(self.root / f'outputs/icc/bare-{k}.png', (100, 80 + k), (10, 20 * k, 30), None, self.root) for k in range(2)]
        first, rects, icc_sha = sc.sheet_bytes(self.root, bare)
        self.assertEqual(first, sc.sheet_bytes(self.root, bare)[0])
        self.assertIsNone(icc_sha)
        with Image.open(io.BytesIO(first)) as sheet:
            self.assertIsNone(sheet.info.get('icc_profile'))
        other = icc_png(self.root / 'outputs/icc/other.png', (100, 80), (5, 5, 5), b, self.root)
        for name, originals in (('two profiles', [same[0], other]), ('profile beside none', [same[0], bare[0]])):
            with self.subTest(name), self.assertRaisesRegex(ValueError, 'different ICC colour profiles'):
                sc.sheet_bytes(self.root, originals)

    def test_greyscale_original_with_its_own_profile_is_refused_not_put_on_an_rgba_sheet(self):
        def grey(name, icc):
            path = self.root / f'outputs/icc/{name}.png'; path.parent.mkdir(parents=True, exist_ok=True)
            Image.new('L', (90, 70), 120).save(path, format='PNG', **({'icc_profile': icc} if icc else {}))
            return {'path': str(path.relative_to(self.root)), 'sha256': sc.sha_file(path)}
        profiled = [grey(f'grey-icc-{k}', b'stand-in-gray-icc' * 24) for k in range(2)]
        with self.assertRaisesRegex(ValueError, 'GRAY profile cannot keep it on an RGBA sheet'):
            sc.sheet_bytes(self.root, profiled)
        self.assertIsNone(sc.sheet_bytes(self.root, [grey(f'grey-bare-{k}', None) for k in range(2)])[2])  # no profile: kept as is

    def test_direct_originals_carry_no_sheet_fields(self):
        _, body = sc.read_request(self.requests['vampire']['path'])
        direct = [x for x in body['inputs'] if x['kind'] == 'authentic_original']
        self.assertEqual([set(x) for x in direct], [{'kind', 'item', 'path', 'sha256'}])

    def test_icc_bearing_item_sheet_pins_profile_and_replay_detects_drift(self):
        import hashlib, io
        a = icc_profile('A')
        originals = [icc_png(self.root / f'outputs/products/alpha-icc/view-{k}.png', (200 + 20 * k, 320), (20, 60 + 10 * k, 90),
                             a, self.root) for k in range(4)]
        review = self.reviews['alpha']
        review.write_text(json.dumps({**json.loads(review.read_text()), 'bottle_references': {'views': originals}}))
        b = copy.deepcopy(self.binding)
        b['items'][0]['identity'].update(originals=originals,
                                         review={'path': self.identities['alpha']['review']['path'], 'sha256': sc.sha_file(review)})
        self.rebind(b)
        request = self.prepare('witch', out_dir=self.root / 'outputs/icc-carousel')
        _, body = sc.read_request(request['path'])
        sheet = body['inputs'][0]
        self.assertEqual(sheet['kind'], 'authentic_sheet')
        self.assertEqual(sheet['icc_sha256'], hashlib.sha256(a).hexdigest())
        path = self.root / sheet['path']
        with Image.open(path) as im:
            self.assertEqual(im.info.get('icc_profile'), a)
            pixels = im.convert('RGBA')
        self.register({'witch': 'authorized'}, request_ids={'witch': request['request_id']})
        self.assertEqual(sc.preflight_dispatch(self.root, request['path'])['member_id'], 'witch')
        pinned = path.read_bytes()
        # Image.convert copies info, and Pillow's PNG writer falls back to info['icc_profile'], so the profile must be
        # removed (or replaced) explicitly; otherwise the "drifted" sheet is byte-identical and nothing has changed.
        for name, profile in (('ICC stripped', None), ('ICC replaced', icc_profile('B'))):
            with self.subTest(name):
                drifted = pixels.copy()
                drifted.info.pop('icc_profile', None)
                out = io.BytesIO()
                drifted.save(out, format='PNG', **({'icc_profile': profile} if profile else {}))
                with Image.open(io.BytesIO(out.getvalue())) as check:
                    self.assertEqual(check.info.get('icc_profile'), profile)  # the drift is real
                    self.assertEqual(check.convert('RGBA').tobytes(), pixels.tobytes())  # pixels unchanged
                self.assertNotEqual(out.getvalue(), pinned)
                path.write_bytes(out.getvalue())
                with self.assertRaisesRegex(ValueError, 'lossless sheet missing or changed'):
                    sc.preflight_dispatch(self.root, request['path'])
                path.write_bytes(pinned)
        self.assertEqual(sc.preflight_dispatch(self.root, request['path'])['member_id'], 'witch')  # pinned bytes replay


if __name__ == '__main__':
    unittest.main()

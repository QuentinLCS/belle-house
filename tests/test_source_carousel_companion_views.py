"""r144 proposal: row 129's exact front/strap/interior carousel as a companion of its already-delivered ordinary job.

Every test runs in a throwaway root. Live Drive reads are replaced only at the workbook snapshot, mount paths and
Drive-ID boundary; every gate under test is real. No model, provider or network call.
"""
import copy
import json
import shutil
import sys
import tempfile
import unittest
from datetime import date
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
from folder_names import folder_names, product_folder_name
from tests.test_source_carousel import Store, find_asset, light, line, png, quote

JOB, ORD = '2026-10-28-midday', '2026-10-28-evening'
FID, TAB, SRC, BRIEF = 'workbook-file-id', 'Posting Schedule Sep+Oct 26', '5' * 64, '3' * 64
PRODUCT = 'Jacquemus Le Bambino (Small)'  # the sheet's Product / Topic
REVIEW_NAME = 'Jacquemus Le Bambino Small'  # the adopted review's product_name
COLOUR = 'Black; preserve own authentic gallery color'
# Physical row 129, exactly, including its trailing space; it has no "No faces." sentence.
TASK = ('1080×1350 carousel: Bag front, strap and interior. Bright neutral background, original product colours, '
        'readable name, Message Belle House. ')
MARKETER = ('Introduce this new handbag. Ask which detail viewers like. On Store listing; estimated '
            '21,293,559–23,321,517 VND. Confirm variant, stock and final selling price. Messenger CTA. '
            'No campaign discount.')
VIEWS = (('front', 'bag-front', 'front', 'Bag front'), ('strap', 'strap', 'strap', 'strap'),
         ('interior', 'interior', 'interior', 'interior'))
# Adopted review tags of the five canonical originals, as recorded for row 129.
REFS = (('r1', ['front', 'handle']), ('r2', ['front', 'side', 'strap']), ('r3', ['rear', 'pocket']),
        ('r4', ['detail', 'strap']), ('r5', ['interior', 'closure']))
LIGHTS = (light('broad_soft', 'neutral daylight white', ['off-white', 'pale grey']),
          light('window_daylight', 'neutral daylight white', ['off-white', 'pale grey']),
          light('broad_soft', 'neutral daylight white', ['off-white', 'pale grey']))
KEY = JOB + sc.COMPANION_SUFFIX


def job(job_id, row, slot, product, brief, task, **extra):
    return {'id': job_id, 'source_row': row, 'date': '2026-10-28', 'slot': slot, 'product': product,
            'brief_revision': brief, 'source': {'Product / Topic': product, 'Graphic Designer Task': task,
                                                'Marketer Action': MARKETER},
            'source_file_id': FID, 'source_tab': TAB, 'source_sha256': SRC,
            'source_assignment': {'source_row': row, 'raw_assignment': 'Quentin'}, **extra}


class CompanionEnv(unittest.TestCase):
    ASSETS = ('docs/first-try-delivery-authorization.json', sc.BELLE_HOUSE['black'], sc.BELLE_HOUSE['white'], sc.SERIF)
    REF_IDS = ('r1', 'r2', 'r5')

    def setUp(self):
        missing = [n for n in self.ASSETS if not any((b / n).is_file() for b in (REPO, *REPO.parents))]
        if missing:
            self.skipTest('needs the gitignored ' + ', '.join(missing))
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
        self.refs = {rid: png(root / f'assets/intake/{rid}.png', (300 + 10 * k, 400), (20 + 5 * k, 20, 20), root=root)
                     for k, (rid, _) in enumerate(REFS)}
        # As adopted for row 129: handbag_identity carries no product_name of its own.
        self.review_doc = {'product_type': 'handbag', 'product_name': REVIEW_NAME, 'handbag_identity': {
            'product_type': 'handbag',
            'identity': {'brand': {'value': 'Jacquemus', 'reference_ids': ['r1']},
                         'color': {'value': COLOUR, 'reference_ids': ['r1']}},
            'references': [{'id': rid, **self.refs[rid], 'views': views, 'permitted_use': 'reference_only'}
                           for rid, views in REFS]}}
        self.write_review(self.review_doc)
        receipt = root / 'outputs/bambino/instruction-receipt.json'
        receipt.parent.mkdir(parents=True)
        receipt.write_text(json.dumps({'source_binding': {'id': JOB, 'source_row': 129, 'brief_revision': BRIEF,
                                                          'source_file_id': FID, 'source_tab': TAB, 'source_sha256': SRC}}))
        self.receipt_pin = {'path': rel(receipt), 'sha256': sc.sha_file(receipt)}
        self.grant_pin = self.write_grant()
        self.jobs = [job(JOB, 129, 'midday', PRODUCT, BRIEF, TASK, product_type='handbag'),
                     job(ORD, 130, 'evening', 'Dior Sauvage', 'c' * 64, 'Task')]
        self.binding = self.make_binding()
        self.account = root / 'GoogleDrive-test'
        self.drive = self.account / 'Graphic Designs'
        self.ids = {str(self.drive): dd.ROOT_ID}
        here, parents = self.drive, []
        for name, fid in zip(folder_names(date(2026, 10, 28)), ['fb', 'month', 'week', 'day']):
            here = here / name
            here.mkdir(parents=True)
            self.ids[str(here)] = fid
            parents.append({'name': name, 'id': fid})
        self.day = here
        self.product_leaf_name = product_folder_name(self.jobs[0], REVIEW_NAME)
        self.leaf_name = sc.leaf_name(self.jobs[0], companion=True)
        self.chains = {}
        for key, name, fid in ((JOB, self.product_leaf_name, 'product-leaf'), (KEY, self.leaf_name, 'carousel-leaf')):
            (here / name).mkdir()
            self.ids[str(here / name)] = fid
            self.chains[key] = parents + [{'name': name, 'id': fid}]
        self.product_route = {'id': 'product-leaf', 'parent_id': 'day', 'level': 'product',
                              'product_name': REVIEW_NAME, 'product_type': 'handbag'}
        self.cfg = {'source_file_id': FID, 'source_tab': TAB, 'automatic_upload_enabled': True,
                    'production_scope': {'exceptions': {}, 'primaries': {}, 'carousels': {JOB: self.binding}},
                    'desktop_delivery': {'enabled': True, 'readable_filenames': True, 'delivery_root': str(self.drive),
                                         'account_root': str(self.account), 'verified_chains': dict(self.chains)}}
        self.write_config()
        (root / 'data/queue.json').write_text(json.dumps({'jobs': self.jobs}))
        self.write_routes()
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
        g = root / 'outputs/bambino/guide-view.png'
        self.guide = {'path': rel(g), **sc.write_guide(g, 'view')}

    # -- fixtures -------------------------------------------------------------------------------------------------
    def write_review(self, doc):
        path = self.root / f'data/state/reviews/{JOB}.json'
        path.write_text(json.dumps(doc))
        self.review_pin = {'path': f'data/state/reviews/{JOB}.json', 'sha256': sc.sha_file(path)}

    def write_grant(self, **changes):
        doc = {'revision': sc.COMPANION_GRANT_REVISION, 'job': JOB, 'source_row': 129, 'brief_revision': BRIEF,
               'members': ['front', 'strap', 'interior'], 'attempts_per_member': 1,
               'user_quote': 'Yes, make the three carousel slides for the 28th.',
               'message_reference': 'test message item', 'granted_at': '2026-10-20T03:00:00Z',
               'recorded_by': 'root', 'scope_note': 'Three first tries for carousel-scene-01..03 only.', **changes}
        path = self.root / f'outputs/bambino/grant-{len(list((self.root / "outputs/bambino").glob("grant-*")))}.json'
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(doc))
        return {'path': str(path.relative_to(self.root)), 'sha256': sc.sha_file(path)}

    def make_binding(self, ref_ids=None, grant=None):
        ident = {'brand': 'Jacquemus', 'product_name': REVIEW_NAME, 'product_type': 'handbag', 'colour': COLOUR,
                 'review': dict(self.review_pin), 'originals': [self.refs[r] for r in (ref_ids or self.REF_IDS)]}
        members = []
        for i, (mid, slug, kind, text) in enumerate(VIEWS, 1):
            members.append({'id': mid, 'index': i, 'kind': 'view', 'section': None, 'slug': slug, 'item_ids': ['bambino'],
                            'view': {'kind': kind, **quote(text)},
                            'text_lines': [line('item', PRODUCT, 'Product / Topic')], 'decor': [],
                            'lighting': copy.deepcopy(LIGHTS[i - 1])})
        return {'kind': sc.KIND, 'revision': sc.REVISION, 'status': 'approved',
                'view_profile': sc.HANDBAG_STRAP_INTERIOR,
                sc.COMPANION_KEY: {'revision': sc.COMPANION_REVISION, 'user_grant': dict(grant or self.grant_pin)},
                'source_row': 129, 'brief_revision': BRIEF, 'source_file_id': FID, 'source_tab': TAB,
                'source_sha256': SRC, 'assignment': 'Quentin', 'instruction_receipt': dict(self.receipt_pin),
                'supersedes_hold_reason': None,
                'format_decision': {'kind': 'root_carousel_choice', 'size': [1080, 1350], 'profile': sc.PROFILE,
                                    'member_count': 3, 'item_count': 1, 'recovered_history': False,
                                    'basis': {'kind': 'sheet_quote', 'column': 'Graphic Designer Task',
                                              'text': 'Bag front, strap and interior'}},
                'sections': [], 'items': [{'id': 'bambino', 'section': None, 'sheet_name': quote(PRODUCT, 'Product / Topic'),
                                           'brand': 'Jacquemus', 'identity': ident}],
                'members': members, 'caption_claims': [quote('Messenger CTA', 'Marketer Action')],
                'slug': 'bambino-details', 'scene_theme': quote('Bright neutral background')}

    def write_config(self):
        (self.root / 'config').mkdir(exist_ok=True)
        (self.root / 'config/workflow.json').write_text(json.dumps(self.cfg))

    def write_routes(self):
        (self.root / 'data/state/folder-routes.json').write_text(json.dumps({'routes': {
            JOB: self.product_route,
            KEY: {'level': 'source_carousel', 'job': JOB, 'binding_sha256': sc.digest(self.binding),
                  'folder_name': self.leaf_name, 'id': 'carousel-leaf', 'parent_id': 'day'}}}))

    def rebind(self, binding):
        self.binding = binding
        self.cfg['production_scope']['carousels'][JOB] = binding
        self.write_config()
        self.write_routes()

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

    def prepare(self, mid, out='requests'):
        return sc.prepare(self.root, JOB, mid, creative=self.creative, guide=self.guide,
                          selection_manifest=self.selection, inventory=self.inventory,
                          out_dir=self.root / 'outputs/bambino' / out)

    def build(self, mids=('front', 'strap', 'interior')):
        self.requests = {mid: self.prepare(mid) for mid in mids}
        rows = [{'job': JOB, 'role': sc.scene_role(i), 'request_id': self.requests[mid]['request_id'],
                 'status': 'authorized'} for i, (mid, *_) in enumerate(VIEWS, 1) if mid in self.requests]
        (self.root / 'data/state/first-try-generation-attempts.json').write_text(json.dumps(
            {'revision': 'first-try-generation-attempts-r1', 'attempts': rows}))
        self.receipts = {}
        for mid in mids:
            sc.preflight_dispatch(self.root, self.requests[mid]['path'])
            master = self.root / f'outputs/bambino/{mid}/master.png'
            master.parent.mkdir(parents=True, exist_ok=True)
            im = Image.new('RGB', (1024, 1280), (236, 234, 230))
            ImageDraw.Draw(im).rounded_rectangle([300, 420, 720, 680], 50, fill=(15, 15, 15))
            im.save(master)
            chain = sc.bind(self.root, self.requests[mid]['path'], master, attestation='Worker sent this request once.')
            self.receipts[mid] = sc.render(self.root, JOB, chain, self.root / f'outputs/bambino/{mid}/render')


class ScopeTests(CompanionEnv):
    def test_job_stays_ordinary_and_gains_a_companion_draft(self):
        effective = scope.load_effective(self.root)[0]
        self.assertEqual(scope.classify(effective, JOB)[0], 'ordinary')
        draft = next(d for d in effective['carousel_drafts'] if d['id'] == JOB)
        self.assertEqual((draft['companion'], draft['route_key'], draft['members']), (True, KEY, 3))
        self.assertEqual(effective['held'], [])
        self.assertFalse([n for n in effective['notices'] if n['severity'] == 'hold'])
        cd = scope.require_carousel(self.root, JOB, purpose='test')
        self.assertEqual((cd['binding_sha256'], cd['route_key']), (sc.digest(self.binding), KEY))

    def test_new_ordinary_preparation_is_superseded(self):
        for purpose in ('image preparation', 'video submission'):
            with self.subTest(purpose), self.assertRaisesRegex(ValueError, 'ordinary_preparation_superseded_by_source_carousel'):
                scope.require_new_production(self.root, JOB, purpose=purpose)

    def test_invalid_companion_never_holds_the_ordinary_job(self):
        b = copy.deepcopy(self.binding)
        b[sc.COMPANION_KEY] = {'revision': sc.COMPANION_REVISION, 'user_grant': None}  # ungranted preview
        self.rebind(b)
        effective = scope.load_effective(self.root)[0]
        self.assertEqual(scope.classify(effective, JOB)[0], 'ordinary')
        self.assertFalse([d for d in effective['carousel_drafts'] if d['id'] == JOB])
        self.assertIn('carousel_binding_mismatch', [n['reason'] for n in effective['notices']])
        with self.assertRaisesRegex(ValueError, 'not a bound source carousel'):
            scope.require_carousel(self.root, JOB, purpose='test')
        with self.assertRaisesRegex(ValueError, 'ordinary_preparation_superseded_by_source_carousel'):
            scope.require_new_production(self.root, JOB, purpose='image preparation')

    def test_a_held_job_gets_no_companion(self):
        jobs = [{**self.jobs[0], 'product_type': None}, self.jobs[1]]  # an unresolved category is held, never ordinary
        projection = scope.effective_production({'jobs': jobs}, self.cfg)
        self.assertEqual(scope.classify(projection, JOB)[0], 'held')
        self.assertFalse([d for d in projection['carousel_drafts'] if d['id'] == JOB])
        self.assertIn('carousel_companion_without_ordinary', [n['reason'] for n in projection['notices']])

    def test_removing_marker_or_profile_never_authorizes_additional_images_or_reclassifies_history(self):
        for profile in (sc.HANDBAG_STRAP_INTERIOR, sc.HANDBAG_VIEWS, None):
            with self.subTest(profile=profile):
                self.setUp()
                history=[{'job':JOB,'role':role,'request_id':str(i)*64,'status':'completed'}
                         for i,role in enumerate(('hero','studio','extra','studio_alt','studio_fifth'),1)]
                (self.root/'data/state/first-try-generation-attempts.json').write_text(json.dumps(
                    {'revision':'first-try-generation-attempts-r1','attempts':history}))
                b=copy.deepcopy(self.binding);del b[sc.COMPANION_KEY]
                if profile is None:del b[sc.VIEW_PROFILE_KEY]
                else:b[sc.VIEW_PROFILE_KEY]=profile
                self.rebind(b);(self.root/self.grant_pin['path']).unlink()
                effective=scope.load_effective(self.root)[0]
                self.assertEqual(scope.classify(effective,JOB)[0],'ordinary')
                self.assertFalse([d for d in effective['carousel_drafts'] if d['id']==JOB])
                for member in ('front','strap','interior'):
                    with self.assertRaisesRegex(ValueError,'not a bound source carousel'):
                        self.prepare(member)
                with self.assertRaisesRegex(ValueError,'explicit user grant'):
                    sc.validate_binding(self.jobs[0],b,root=self.root)


class GrantTests(CompanionEnv):
    def test_bind_rechecks_live_grant_source_review_and_inputs_without_new_attempt_checks(self):
        for mutation in ('grant','source','review','original','creative','guide','selection'):
            with self.subTest(mutation=mutation):
                self.setUp();request=self.prepare('front')
                registry=self.root/'data/state/first-try-generation-attempts.json'
                row={'job':JOB,'role':sc.scene_role(1),'request_id':request['request_id'],'status':'authorized'}
                registry.write_text(json.dumps({'revision':'first-try-generation-attempts-r1','attempts':[row]}))
                sc.preflight_dispatch(self.root,request['path'])
                row['status']='completed'
                registry.write_text(json.dumps({'revision':'first-try-generation-attempts-r1','attempts':[row]}))
                master=self.root/'outputs/bambino/master.png';Image.new('RGB',(1024,1280)).save(master)
                if mutation=='source':self.live[JOB]['brief_revision']='f'*64
                else:
                    descriptors={'grant':self.grant_pin,'review':self.review_pin,'original':self.refs['r1'],
                                 'creative':self.creative,'guide':self.guide,'selection':self.selection}
                    path=self.root/descriptors[mutation]['path'];path.write_bytes(path.read_bytes()+b'changed')
                chain=Path(request['path']).parent/f"chain-{request['request_id']}.json"
                with self.assertRaises(ValueError):
                    sc.bind(self.root,request['path'],master,attestation='Exact authorized immutable request was sent once.')
                self.assertFalse(chain.exists())

    def test_bind_of_completed_call_replays_without_inventory_freshness_or_new_attempt_authority(self):
        request=self.prepare('front')
        registry=self.root/'data/state/first-try-generation-attempts.json'
        registry.write_text(json.dumps({'revision':'first-try-generation-attempts-r1','attempts':[
            {'job':JOB,'role':sc.scene_role(1),'request_id':request['request_id'],'status':'completed'}]}))
        master=self.root/'outputs/bambino/master.png';Image.new('RGB',(1024,1280)).save(master)
        with patch('drive_reference_review.validate_active_run_inventory',side_effect=AssertionError('not new preparation')):
            chain=sc.bind(self.root,request['path'],master,attestation='Exact authorized immutable request was sent once.')
        self.assertTrue((self.root/chain['path']).is_file())

    def test_every_rooted_gate_needs_the_exact_user_grant(self):
        sc.validate_binding(self.jobs[0], self.binding, self.live_row(), self.root)
        cases = {'other members': {'members': ['front', 'strap']},
                 'reordered members': {'members': ['strap', 'front', 'interior']},
                 'two attempts each': {'attempts_per_member': 2},
                 'other job': {'job': ORD}, 'other row': {'source_row': 122},
                 'blank quote': {'user_quote': ' '}, 'other revision': {'revision': 'grant-r0'}}
        for name, change in cases.items():
            with self.subTest(name):
                b = self.make_binding(grant=self.write_grant(**change))
                with self.assertRaisesRegex(ValueError, 'user grant'):
                    sc.validate_binding(self.jobs[0], b, self.live_row(), self.root)
        with self.subTest('changed grant bytes'):
            (self.root / self.grant_pin['path']).write_text('{}')
            with self.assertRaises(ValueError):
                sc.validate_binding(self.jobs[0], self.binding, self.live_row(), self.root)
            with self.assertRaises(ValueError):
                self.prepare('front')
            self.assertFalse((self.root / 'outputs/bambino/requests').exists())

    def test_companion_shape(self):
        for name, value in (('null grant', {'revision': sc.COMPANION_REVISION, 'user_grant': None}),
                            ('other revision', {'revision': 'x', 'user_grant': self.grant_pin}),
                            ('extra key', {'revision': sc.COMPANION_REVISION, 'user_grant': self.grant_pin, 'x': 1}),
                            ('plain string', sc.COMPANION_REVISION)):
            with self.subTest(name), self.assertRaisesRegex(ValueError, sc.COMPANION_KEY):
                sc.validate_binding(self.jobs[0], {**self.binding, sc.COMPANION_KEY: value})
        unmarked = {k: v for k, v in self.binding.items() if k != 'view_profile'}
        with self.assertRaisesRegex(ValueError, 'binding keys differ'):
            sc.validate_binding(self.jobs[0], unmarked)


class ExactViewTests(CompanionEnv):
    def test_refusals(self):
        rest = ' Bright neutral background, original product colours, readable name, Message Belle House. '

        def task(text):
            return lambda b, r: r['source'].update({'Graphic Designer Task': text + rest})

        cases = {
            'inferred "strap detail" wording': lambda b, r: b['members'][1]['view'].update(text='strap detail'),
            'r1 kind on this profile': lambda b, r: b['members'][1]['view'].update(kind='chain_detail'),
            'kind and quote swapped': lambda b, r: (b['members'][1]['view'].update(kind='interior'),
                                                    b['members'][2]['view'].update(kind='strap')),
            'a fourth view': lambda b, r: (b['members'].append({**copy.deepcopy(b['members'][2]), 'id': 'base',
                                                                'index': 4, 'slug': 'base'}),
                                           b['format_decision'].update(member_count=4)),
            'basis is not the profile phrase': lambda b, r: b['format_decision']['basis'].update(text='Bag front'),
            'root_choice basis': lambda b, r: b['format_decision'].update(basis={'kind': 'root_choice', 'note': 'x'}),
            'sheet lists another view': task('1080×1350 carousel: Bag front, strap and interior, base.'),
            'sheet list continues': task('1080×1350 carousel: Bag front, strap and interior and base.'),
            'view quoted outside the list': task('Bag front strap. 1080×1350 carousel: Bag front, strap and interior.'),
            'cta line': lambda b, r: b['members'][0]['text_lines'].append(line('cta', 'Message Belle House')),
            'decor on a view': lambda b, r: b['members'][2]['decor'].append(quote('original product colours')),
            'unknown profile': lambda b, r: b.update(view_profile='handbag-exact-views-front-strap-r0'),
            'r1 profile on this sheet': lambda b, r: b.update(view_profile=sc.HANDBAG_VIEWS),
        }
        messages = {'sheet lists another view': 'needs the exact sheet list', 'sheet list continues': 'needs the exact sheet list',
                    'view quoted outside the list': 'view quote must come from the exact sheet list',
                    'inferred "strap detail" wording': 'not an exact substring of Graphic Designer Task: strap detail',
                    'r1 kind on this profile': 'view 2 must be exactly kind strap quoting "strap"',
                    'basis is not the profile phrase': 'needs the exact sheet list',
                    'root_choice basis': 'needs its exact sheet_quote basis'}
        sc.validate_binding(self.jobs[0], self.binding, self.live_row(), self.root)
        for name, change in cases.items():
            with self.subTest(name):
                b, row = copy.deepcopy(self.binding), copy.deepcopy(self.live_row())
                change(b, row)
                with self.assertRaisesRegex(ValueError, messages.get(name, '')):
                    sc.validate_binding({**self.jobs[0], 'source': row['source']}, b, row, self.root)

    def test_only_the_exact_tag_supports_a_view(self):
        b = self.make_binding(('r1', 'r3', 'r4'))  # no interior-tagged original
        status = {m['id']: sc.member_status(self.root, b, m) for m in b['members']}
        self.assertEqual((status['front'][0], status['strap'][0]), ('runnable', 'runnable'))
        self.assertEqual(status['interior'][0], 'held')
        self.assertIn('view_unsupported: interior', status['interior'][1])
        b = self.make_binding(('r1', 'r3', 'r5'))  # 'detail'/'closure' never stand in for strap
        self.assertIn('view_unsupported: strap', sc.member_status(self.root, b, b['members'][1])[1])

    def test_an_unsent_canonical_original_changed_refuses(self):
        item = self.binding['items'][0]
        sent = {o['path'] for o in item['identity']['originals']}
        review = json.loads((self.root / item['identity']['review']['path']).read_text())
        unsent = [r for r in review['handbag_identity']['references'] if r['path'] not in sent]
        self.assertTrue(unsent)
        (self.root / unsent[0]['path']).write_bytes(b'replaced')
        with self.assertRaisesRegex(ValueError, 'canonical original .* missing or changed'):
            sc.verify_identity(self.root, item)

    def test_malformed_canonical_references_refuse(self):
        item = self.binding['items'][0]
        path = self.root / item['identity']['review']['path']
        original = path.read_text()
        for name, change in (('string', lambda refs: refs.append('r9.jpg')),
                             ('no sha256', lambda refs: refs.append({'id': 'r9', 'path': refs[0]['path']}))):
            review = json.loads(original)
            change(review['handbag_identity']['references'])
            path.write_text(json.dumps(review))
            with self.subTest(name), self.assertRaises(ValueError):
                sc.verify_identity(self.root, {**item, 'identity': {**item['identity'], 'review': {'path': item['identity']['review']['path'], 'sha256': sc.sha_file(path)}}})
        path.write_text(original)

    def test_identity_without_its_own_product_name_is_named_by_the_review(self):
        item = self.binding['items'][0]
        self.assertEqual(sc.verify_identity(self.root, item)['review'], self.review_pin)
        doc = copy.deepcopy(self.review_doc)
        doc['handbag_identity']['product_name'] = 'Jacquemus Le Bambino Mini'  # a present name must still agree
        self.write_review(doc)
        with self.assertRaisesRegex(ValueError, 'identity_variant_mismatch.*product_name'):
            sc.verify_identity(self.root, {**item, 'identity': {**item['identity'], 'review': self.review_pin}})


class PromptTests(CompanionEnv):
    def test_prompts_name_the_view_originals_and_stay_within_limit(self):
        expect = {'front': 'images 1 and 2 show the Bag front', 'strap': 'image 2 shows the strap',
                  'interior': 'image 3 shows the interior'}
        for mid, _, kind, _ in VIEWS:
            with self.subTest(mid):
                body = sc.read_request(self.prepare(mid)['path'])[1]
                prompt = body['prompt']
                self.assertLessEqual(len(prompt.split()), sc.PROMPT_LIMIT)
                self.assertIn('Images 1-3 are its authentic originals; ' + expect[mid], prompt)
                self.assertIn(sc.VIEW_PROFILES[sc.HANDBAG_STRAP_INTERIOR]['framing'][kind], prompt)
                self.assertIn('hardware, handle, strap and lettering; invent no parts', prompt)
                self.assertIn(f'exactly one handbag, {REVIEW_NAME}, {COLOUR}.', prompt)
                self.assertIn('Set: Bright neutral background.', prompt)
                self.assertIn('No people, faces, hands or bodies', prompt)
                self.assertNotRegex(prompt.lower(), r'\bchain\b|perfume|bottle|message')
                self.assertEqual((body['view_profile'], body['view'], body['automatic_retry']),
                                 (sc.HANDBAG_STRAP_INTERIOR, kind, False))
                self.assertEqual([x['kind'] for x in body['inputs']],
                                 ['authentic_original'] * 3 + ['creative_original', 'guide'])
                self.assertEqual([x['sha256'] for x in body['inputs'][:3]],
                                 [self.refs[r]['sha256'] for r in self.REF_IDS])


class DeliveryTests(CompanionEnv):
    def test_ordinary_route_and_signature_are_untouched(self):
        j, _ = first.current_job(self.store, JOB)
        self.assertEqual(j['route'], self.product_route)
        self.assertNotIn('carousel_route_key', j)
        expected = dd.digest({'raw': self.store.inputs()[0]['jobs'][0], 'route': self.product_route})
        self.assertEqual(j['review_signature'], expected)
        self.assertEqual(desktop.destination(j, self.cfg), self.day / self.product_leaf_name)
        c, _ = first.current_job(self.store, JOB, carousel_member=True)
        self.assertEqual((c['route']['id'], c['carousel_route_key']), ('carousel-leaf', KEY))
        self.assertEqual(desktop.destination(c, self.cfg), self.day / self.leaf_name)
        self.assertNotEqual(self.leaf_name, self.product_leaf_name)
        self.assertEqual(self.leaf_name, '02 - Midday - Jacquemus Le Bambino (Small) - Carousel - 28-10-2026')
        self.assertEqual((first.delivery_key(self.store, JOB, False), first.delivery_key(self.store, JOB, True)),
                         (JOB, KEY))

    def test_carousel_members_plan_into_their_own_leaf(self):
        self.build()
        records = [sc.member_record(self.root, JOB, self.receipts[m], asset_id=f'{m}-4x5') for m in self.receipts]
        for record in records:
            sc.verify_member(self.root, JOB, record)
            self.assertIn(sc.VIEW_QA_MISSING, record['known_defects'])
            self.assertFalse(record['quality_pass_claimed'])
        self.assertEqual([r['slot'] for r in records], [f'carousel-0{i}:carousel-4x5' for i in (1, 2, 3)])
        manifest = self.root / 'data/state/manifest.json'
        manifest.write_text(json.dumps({'revision': first.REVISION, 'authorization': first.AUTH, 'exports': records}))
        validated = first.validate_manifest(self.store, manifest)
        self.assertEqual({m['destination'] for m in validated['members']}, {str(self.day / self.leaf_name)})
        hit = validated['members'][1]
        marker = {'revision': first.REVISION, 'authorization': first.AUTH,
                  'manifest': {'path': str(manifest), 'sha256': sc.sha_file(manifest)}}
        body = desktop.plan_file(self.store, hit['job'], hit['asset'], desktop.destination(hit['job'], self.cfg),
                                 first_try_authority=marker)
        self.assertEqual((body['slot'], body['parent_id']), ('carousel-02:carousel-4x5', 'carousel-leaf'))
        first.recheck_before_write(self.store, body, check_release=False)
        side = json.loads((self.root / self.receipts['interior']['path']).read_text())
        name = next(x for x in side['lines'] if x['role'] == 'item')
        self.assertEqual(name['display_text'], 'Le Bambino (Small)')
        self.assertEqual([x['role'] for x in side['lines']], ['item'])  # no CTA is ever drawn

    def test_provisioning_never_touches_the_product_leaf(self):
        import desktop_folder_provision as folders
        (self.day / self.leaf_name).rmdir()
        self.ids.pop(str(self.day / self.leaf_name))
        bsha = sc.digest(self.binding)
        request = {'revision': folders.SOURCE_CAROUSEL_REVISION, 'basis': 'Root binds the row-129 companion leaf',
                   'job': JOB, 'binding_sha256': bsha, 'source_file_id': FID, 'source_sha256': SRC, 'source_row': 129,
                   'brief_revision': BRIEF, 'parent_chain': self.chains[JOB][:4], 'folder_name': self.leaf_name}
        with self.assertRaisesRegex(ValueError, 'Requested leaf name differs'):
            folders.provision(self.root, self.cfg, {**request, 'folder_name': self.product_leaf_name},
                              id_reader=self.drive_id)
        self.assertEqual(folders.provision(self.root, self.cfg, request, id_reader=self.drive_id)['jobs'][JOB]['status'],
                         'awaiting_drive_identity')
        self.ids[str(self.day / self.leaf_name)] = 'product-leaf'  # a leaf reporting the product folder's ID
        with self.assertRaisesRegex(ValueError, 'product leaf Drive ID'):
            folders.provision(self.root, self.cfg, request, id_reader=self.drive_id)
        self.ids[str(self.day / self.leaf_name)] = 'new-carousel-leaf'
        result = folders.provision(self.root, self.cfg, request, id_reader=self.drive_id)['jobs'][JOB]
        self.assertEqual((result['route_key'], result['route']['id'], result['route']['folder_name']),
                         (KEY, 'new-carousel-leaf', self.leaf_name))
        self.assertEqual(json.loads((self.root / 'data/state/folder-routes.json').read_text())['routes'][JOB],
                         self.product_route)  # provisioning writes no route; root binds KEY only
        cfg = copy.deepcopy(self.cfg)
        del cfg['desktop_delivery']['verified_chains'][JOB]
        with self.assertRaisesRegex(ValueError, "own verified product chain"):
            folders.provision(self.root, cfg, request, id_reader=self.drive_id)


if __name__ == '__main__':
    unittest.main()

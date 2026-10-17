"""AGENTS r136 joint ordinary rows: one source row naming several items is one shared five-photo family.

Covers queue expansion (one joint child, historical split unchanged), the row_product_group contract and
compiler, the separate automatic-input-copies-r2 scope, fresh-preparation and delivery member proofs and the
unsupported joint video. Fixtures live in temporary directories; nothing in shared state is read or written,
except a read-only check of the real Bvlgari proposal originals when they are present."""
import copy, hashlib, json, sys, tempfile, unittest
from pathlib import Path
from unittest.mock import patch
from PIL import Image
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import image_request as request
import input_sheets as sheets
import primary_object_generation as gen
import row_product_group as rpg
import variant_group as vg
from read_schedule import expand_multi_perfume_jobs, fingerprint
from production_scope import effective_production
from first_try_delivery import _check_source_binding
from tests.test_reference_adaptation import BASE, build, without
from tests.test_variant_group import FRAMING, LIMITS, identity as variant_identity, contract as variant_contract
from tests.test_input_sheets import GUIDE

ROOT = Path(__file__).resolve().parents[1]
PARENT = '2026-10-21-midday'
JOB = PARENT + '--b-zero1-serpenti'
NAME = 'Bvlgari B.zero1 and Serpenti Viper mini necklaces'
PROPOSAL = ROOT / 'outputs/bvlgari-joint-20261015/intake/joint-member-identities.PROPOSAL.json'
QUOTE = 'Yes, replace them with one combined set'


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def member_identity(root, n, images=3, brand='Valentino Garavani', model=None):
    """A complete handbag identity on its own originals; distinct models, so never same-model variants."""
    ident = variant_identity(root, 'handbag', n, images=images, model=model or f'Model {n}')
    ident['identity']['brand']['value'] = brand
    return ident


def joint(root, role='hero', n=2, images=3):
    members = [{'id': f'item-{i}', 'product': f'Valentino Garavani Model {i} Bag', 'identity': member_identity(root, i, images)}
               for i in range(1, n + 1)]
    d = variant_contract(root, 2, role)
    d.pop('variant_group')
    d.update(job=JOB, product=NAME, handbag_identity=members[0]['identity'],
             product_inputs=[{'path': r['path'], 'sha256': r['sha256'], 'model_input': True, 'use': 'identity_material_only'}
                             for m in members for r in m['identity']['references']],
             row_product_group={'revision': rpg.REVISION, 'parent_job': PARENT, 'members': members})
    return d


def inputs(d):
    ids = [{'index': i + 1, 'sha256': x['sha256'], 'use': 'identity_material_only'} for i, x in enumerate(d['product_inputs'])]
    return ids + [{'index': len(ids) + 1, 'use': 'creative_style_only'}, {'index': len(ids) + 2, 'use': 'composition_guide_only'}]


def queued(d, **change):
    job = {'id': d['job'], 'parent_job_id': PARENT, 'product': d['product'], 'product_type': d['product_type'],
           'source_row': 105, 'brief_revision': 'br1', 'source_sha256': 'abc',
           'product_selection': {'slug': 'b-zero1-serpenti', 'product': d['product'], 'product_type': d['product_type'],
                                 'joint_revision': 'row-joint-selection-r1',
                                 'members': [{'slug': m['id'], 'product': m['product'], 'product_type': d['product_type']}
                                             for m in d['row_product_group']['members']]}}
    job.update(change)
    return job


def evidence(d):
    key = vg.KEYS[d['product_type']][0]
    return {'product_name': d['product'], 'product_type': d['product_type'], key: copy.deepcopy(d[key]),
            'row_product_group': copy.deepcopy(d['row_product_group'])}


class Expansion(unittest.TestCase):
    def setUp(self):
        raw = {'Product / Topic': 'Bvlgari B.zero1 & Serpenti', 'Content Type': 'Buying Guide'}
        self.parent = {'id': PARENT, 'date': '2026-10-21', 'slot': 'midday', 'product': raw['Product / Topic'],
                       'source_row': 105, 'source': raw, 'brief_revision': fingerprint(raw), 'issues': []}
        self.products = [{'slug': 'b-zero1-359730', 'product': 'Bvlgari B.zero1 mini necklace 359730, 18K yellow gold',
                          'product_type': 'jewelry'},
                         {'slug': 'serpenti-viper-362421', 'product': 'Bvlgari Serpenti Viper mini pendant necklace 362421, 18K yellow gold',
                          'product_type': 'jewelry'}]
        self.joint = {'slug': 'b-zero1-serpenti', 'product': NAME, 'product_type': 'jewelry'}
        self.routes = {f'{PARENT}--{s}': {'level': 'product', 'product_type': 'jewelry'}
                       for s in ('b-zero1-serpenti', 'b-zero1-359730', 'serpenti-viper-362421')}

    def expand(self, joint=True, products=None, parent=None):
        selection = {'source_revision': self.parent['brief_revision'], 'products': copy.deepcopy(products or self.products)}
        if joint:
            selection['joint'] = copy.deepcopy(joint if isinstance(joint, dict) else self.joint)
        return expand_multi_perfume_jobs({'jobs': [copy.deepcopy(parent or self.parent)]},
                                         {'product_selections': {PARENT: selection}, 'folder_routes': self.routes})

    def test_joint_selection_emits_one_child_pinning_every_member(self):
        result = self.expand()
        self.assertEqual([j['id'] for j in result['jobs']], [JOB])
        child, group = result['jobs'][0], result['groups'][0]
        self.assertEqual((group['status'], group['child_job_ids'], group['deliverable']), ('expanded', [JOB], False))
        self.assertEqual((child['product'], child['product_type'], child['parent_job_id']), (NAME, 'jewelry', PARENT))
        self.assertEqual(child['product_selection']['members'], self.products)
        self.assertEqual(child['brief_revision'], fingerprint({'parent_job_id': PARENT,
                         'parent_source_revision': self.parent['brief_revision'], 'selection': child['product_selection']}))
        self.assertNotIn('drive_destination_unverified', child['issues'])
        self.assertEqual(result, expand_multi_perfume_jobs(result, {'product_selections': {PARENT: {
            'source_revision': self.parent['brief_revision'], 'products': self.products, 'joint': self.joint}},
            'folder_routes': self.routes}))  # idempotent
        scope = effective_production(result, {})
        self.assertEqual([j['id'] for j in scope['ordinary']], [JOB])

    def queue_root(self):
        """A root whose saved queue holds only the parent: the joint child exists only after expansion."""
        tmp = tempfile.TemporaryDirectory(); self.addCleanup(tmp.cleanup); root = Path(tmp.name)
        (root / 'config').mkdir(); (root / 'data/state/reviews').mkdir(parents=True)
        (root / 'config/workflow.json').write_text(json.dumps({'product_selections': {PARENT: {
            'source_revision': self.parent['brief_revision'], 'products': self.products, 'joint': self.joint}},
            'folder_routes': self.routes}))
        (root / 'data/queue.json').write_text(json.dumps({'jobs': [self.parent]}))
        return root

    def test_an_expanded_child_reaches_its_live_assignment_check(self):
        from production_scope import require_new_production
        root = self.queue_root(); seen = []
        def live(cfg, raw):
            seen.append(raw['id']); return {**raw, 'raw_assignment': 'Quentin'}
        with patch('production_scope._live_row', side_effect=live):
            self.assertEqual(require_new_production(root, JOB, purpose='test')['status'], 'ordinary')
        self.assertEqual(seen, [JOB])  # checked against the expanded child, not refused as missing

    def test_video_is_refused_from_the_queued_selection_without_any_marker(self):
        import seedance
        root = self.queue_root()
        with self.assertRaisesRegex(ValueError, 'Joint row-product video is not supported'):
            seedance.refuse_joint_video(root, JOB, {}, {'product_type': 'jewelry'})
        seedance.refuse_joint_video(root, 'another-job', {}, {})  # a job that is not a joint child passes

    def test_unmarked_selection_still_splits_byte_identically(self):
        result = self.expand(joint=False)
        self.assertEqual([j['id'] for j in result['jobs']], [f'{PARENT}--b-zero1-359730', f'{PARENT}--serpenti-viper-362421'])
        for child, item in zip(result['jobs'], self.products):
            self.assertEqual(child['product_selection'], item)  # no members/joint keys leak into history
            self.assertEqual(child['brief_revision'], fingerprint({'parent_job_id': PARENT,
                             'parent_source_revision': self.parent['brief_revision'], 'selection': item}))

    def test_member_or_label_change_changes_the_joint_brief(self):
        before = self.expand()['jobs'][0]['brief_revision']
        products = copy.deepcopy(self.products); products[1]['product'] += ' (corrected)'
        self.assertNotEqual(self.expand(products=products)['jobs'][0]['brief_revision'], before)
        self.assertNotEqual(self.expand(joint={**self.joint, 'product': NAME + ' set'})['jobs'][0]['brief_revision'], before)

    def test_unsupported_or_invalid_joint_rows_hold_and_never_split(self):
        perfume = [{**p, 'product_type': 'perfume'} for p in self.products]
        mixed = [self.products[0], {**self.products[1], 'product_type': 'handbag'}]
        cases = ((dict(joint={**self.joint, 'product_type': 'perfume'}, products=perfume), 'joint_product_type_unsupported'),
                 (dict(products=mixed), 'joint_product_type_unsupported'),
                 (dict(products=[{k: v for k, v in p.items() if k != 'product_type'} for p in self.products]), 'joint_product_type_unsupported'),
                 (dict(joint={**self.joint, 'slug': 'b-zero1-359730'}), 'invalid_joint_selection'),
                 (dict(joint={**self.joint, 'extra': 1}), 'invalid_joint_selection'),
                 (dict(joint={**self.joint, 'product': 'a/b'}), 'invalid_joint_selection'),
                 (dict(products=[self.products[0], {**self.products[1], 'slug': 'b-zero1-359730'}]), 'invalid_or_duplicate_product_selection'),
                 (dict(products=self.products[:1]), 'selection_requires_multiple_products'))
        for kwargs, reason in cases:
            with self.subTest(reason=reason, kwargs=kwargs):
                result = self.expand(**kwargs)
                self.assertEqual(result['jobs'], [])
                self.assertEqual((result['groups'][0]['status'], result['groups'][0]['reason']), ('held', reason))

    def test_stale_parent_source_holds_the_joint_child(self):
        stale = copy.deepcopy(self.parent)
        stale['source']['Notes'] = 'edited'
        stale['brief_revision'] = fingerprint(stale['source'])
        result = self.expand(parent=stale)
        self.assertEqual(result['jobs'], [])
        self.assertEqual(result['groups'][0]['reason'], 'source_changed_reselect_products')


class Contract(unittest.TestCase):
    def setUp(self):
        td = tempfile.TemporaryDirectory(); self.addCleanup(td.cleanup)
        self.root = Path(td.name).resolve(); self.path = self.root / 'contract.json'

    def test_every_role_shows_every_member_within_150_words(self):
        for n in (2, 3, 4):
            for role in vg.ROLES:
                with self.subTest(n=n, role=role):
                    d = {**joint(self.root, role, n), **LIMITS}
                    self.assertIs(rpg.check_sources(d, self.path, self.root), d['row_product_group'])
                    lines = gen.prompt(d, NAME, inputs(d), FRAMING).splitlines()
                    groups = '|'.join(','.join(str(3 * i + k) for k in (1, 2, 3)) for i in range(n))
                    self.assertIn(rpg.SHOW.format(n, groups), lines)
                    self.assertIn("intact each product's bag body", lines[0])
                    self.assertNotIn('variant', ' '.join(lines))
                    self.assertLessEqual(len(' '.join(lines).split()), 150)

    def test_unmarked_and_variant_group_prompts_keep_their_bytes(self):
        d = joint(self.root)
        lead = {**without(d, 'row_product_group'), 'product_inputs': d['product_inputs'][:3]}
        marked = gen.prompt(d, NAME, inputs(d), FRAMING)
        line = rpg.clause(d, inputs(d))
        self.assertEqual(marked.replace("each product's ", '').replace(line + '\n', ''),
                         gen.prompt(without(d, 'row_product_group'), NAME, inputs(d), FRAMING))
        self.assertNotIn("each product's", gen.prompt(lead, NAME, inputs(lead), FRAMING))
        v = variant_contract(self.root, 3, 'hero')
        self.assertIn("every variant's", gen.prompt(v, NAME, inputs(v), FRAMING))
        self.assertIsNone(rpg.validate(v))

    def test_bad_member_sets_are_rejected(self):
        root = self.root
        def member(d, i):
            return d['row_product_group']['members'][i]
        cases = (
            (lambda d: d['row_product_group'].update(members=d['row_product_group']['members'][:1]), 'two or more'),
            (lambda d: member(d, 1).update(id='item-1'), 'ids must be unique'),
            (lambda d: member(d, 1).update(product=' Valentino Garavani Model 1 Bag'.strip().upper()), 'products must be distinct'),
            (lambda d: member(d, 1).update(product='Two  spaces'), 'normalized exact product'),
            (lambda d: member(d, 1).update(identity=copy.deepcopy(member(d, 0)['identity'])), 'conflate|shares an authentic original'),
            (lambda d: member(d, 1)['identity']['identity']['brand'].update(value='Celine'), 'one brand'),
            (lambda d: d.update(handbag_identity=member(d, 1)['identity']), 'lead'),
            (lambda d: member(d, 1)['identity'].update(product_type='jewelry'), 'explicit handbag'),
            (lambda d: d['row_product_group'].update(parent_job='2026-10-22-midday'), 'parent_job'),
            (lambda d: d['row_product_group'].update(revision='row-product-group-r0'), REVISION_MSG),
            (lambda d: d.update(variant_group={}), 'at most one'),
            (lambda d: d.update(product_type='perfume'), 'handbag or jewelry'),
            (lambda d: member(d, 1)['identity']['references'].append(member(d, 0)['identity']['references'][0]), 'shares an authentic original'),
            (lambda d: d['product_inputs'].pop(4), 'every member'),
            (lambda d: d['product_inputs'].insert(0, d['product_inputs'].pop(4)), 'in member order'),
            (lambda d: (root / 'v2-1.png').write_bytes(b'changed'), 'reference bytes changed'),
            (lambda d: member(d, 1)['identity']['identity']['color'].update(reference_ids=[]), 'references: color'),
        )
        for mutate, message in cases:
            d = joint(root)
            mutate(d)
            with self.subTest(message=message), self.assertRaisesRegex(ValueError, message):
                rpg.check_sources(d, self.path, root)

    def test_request_body_carries_the_group_and_unsupported_compiler_rejects(self):
        d = joint(self.root)
        with patch('row_product_group.check_sources') as check:
            self.assertEqual(build(d)['row_product_group'], d['row_product_group'])
        check.assert_called_once()
        self.assertNotIn('row_product_group', build(without(d, 'row_product_group')))
        with self.assertRaisesRegex(ValueError, 'row_product_group compiles only'):
            build(without(d, 'framing_policy_revision'))

    def test_siblings_share_one_group_and_a_lead_only_sibling_is_refused(self):
        d = joint(self.root)
        folder = self.root / 'contracts'; folder.mkdir()
        path = folder / 'hero.json'; path.write_text(json.dumps(d))
        (folder / 'studio.json').write_text(json.dumps({**d, 'role': 'studio'}))
        usage = self.root / 'data/state/reference-usage/x'; usage.mkdir(parents=True)
        (usage / 'inspiration-usage.json').write_text(json.dumps({'job': d['job'], 'role': 'hero', 'inspiration_selection': {}}))
        rpg.check_siblings(d, self.root, path)  # usage receipts carry no group and are not compared
        (folder / 'extra.json').write_text(json.dumps(without({**d, 'role': 'extra'}, 'row_product_group')))
        with self.assertRaisesRegex(ValueError, 'one shared group per row'):
            rpg.check_siblings(d, self.root, path)
        (folder / 'extra.json').unlink()
        other = copy.deepcopy(d['row_product_group']); other['members'].reverse()
        request_dir = self.root / 'requests' / 'img-x'; request_dir.mkdir(parents=True)
        (request_dir / 'request.json').write_text(json.dumps({'job': d['job'], 'model_inputs': [], 'row_product_group': other}))
        with self.assertRaisesRegex(ValueError, 'one shared group per row'):
            rpg.check_siblings(d, self.root, path)

    def test_queued_and_reviewed_members_bind_the_contract(self):
        d = joint(self.root)
        self.assertIs(rpg.require_job(d, queued(d), evidence(d)), d['row_product_group'])
        lead_only = without(d, 'row_product_group')
        cases = ((d, queued(d, product_selection={**queued(d)['product_selection'], 'members': queued(d)['product_selection']['members'][:1]}), evidence(d), 'differ from the queued'),
                 (lead_only, queued(d), evidence(d), 'never a lead-only'),
                 (d, {**queued(d), 'product_selection': {'slug': 'item-1', 'product': 'x'}}, None, 'not a queued joint'),
                 (d, queued(d, parent_job_id='2026-10-21-evening'), evidence(d), 'parent/job differs'),
                 (d, queued(d, product='Other label'), evidence(d), 'product/type differs'),
                 (d, queued(d), {**evidence(d), 'row_product_group': {**d['row_product_group'], 'members': d['row_product_group']['members'][::-1]}}, 'current reviewed members'),
                 (d, queued(d), {**evidence(d), 'product_name': 'Other'}, 'review product_name'))
        for contract, job, ev, message in cases:
            with self.subTest(message=message), self.assertRaisesRegex(ValueError, message):
                rpg.require_job(contract, job, ev)
        self.assertIsNone(rpg.require_job(lead_only, {'id': JOB, 'product_selection': {'slug': 'x', 'product': 'y'}}))

    def test_fresh_preparation_refuses_a_lead_only_contract_for_a_joint_child(self):
        d = joint(self.root)
        scope = {'ordinary': [queued(d)]}
        with patch('production_scope.load_effective', return_value=(scope, {})):
            review = self.root / 'data/state/reviews'; review.mkdir(parents=True)
            (review / f'{JOB}.json').write_text(json.dumps(evidence(d)))
            self.assertIs(rpg.require_current(d, self.root), d['row_product_group'])
            with self.assertRaisesRegex(ValueError, 'never a lead-only'):
                rpg.require_current(without(d, 'row_product_group'), self.root)
            (review / f'{JOB}.json').write_text(json.dumps({**evidence(d), 'row_product_group': None}))
            with self.assertRaisesRegex(ValueError, 'current reviewed members'):
                rpg.require_current(d, self.root)

    @unittest.skipUnless(PROPOSAL.is_file(), 'Bvlgari intake proposal not present')
    def test_real_bvlgari_members_authenticate_and_compile_within_150_words(self):
        proposal = json.loads(PROPOSAL.read_text())
        members = [{'id': m['id'], 'product': m['product'], 'identity': m['identity']} for m in proposal['members']]
        if any(not (ROOT / r['path']).is_file() for m in members for r in m['identity']['references']):
            self.skipTest('Bvlgari originals not present')
        d = {**BASE, 'job': JOB, 'role': 'studio_alt', 'product': NAME, 'product_type': 'jewelry',
             'palette': ['ink blue', 'charcoal', 'smoked grey'], 'photo_workflow_revision': 'all-items-five-r1',
             'prompt_profile': gen.PROFILES[0], 'framing_policy_revision': gen.REVISION,
             'jewelry_identity': members[0]['identity'], 'jewelry_views': ['front', 'whole_item', 'closure'],
             'product_inputs': [{'path': str(ROOT / r['path']), 'sha256': r['sha256'], 'model_input': True,
                                 'use': 'identity_material_only'} for m in members for r in m['identity']['references']],
             'row_product_group': {'revision': rpg.REVISION, 'parent_job': PARENT, 'members': members},
             'creative_adaptation_revision': gen.ADAPTATION_R2, 'lighting_choice_revision': gen.LIGHTING,
             'creative_restraint_revision': gen.RESTRAINT,
             'lighting': {'light_setup': 'backlight_rim', 'sources': [{'colour': 'cool white'}]},
             'physical_direction_revision': gen.PHYSICAL, 'physical_direction': ' '.join(['necklaces'] * 15),
             'composition': {'pose': 'inclined', 'viewpoint': 'eye_level'},
             'source_constraints': [proposal['worn_view_proposal']['compact_source_constraints']]}
        self.assertIs(rpg.check_sources(d, ROOT / 'contract.json', ROOT), d['row_product_group'])
        text = gen.prompt(d, NAME, inputs(d), ({}, '', {'revision': gen.GUIDE_REVISION, 'creative_restraint_revision': gen.RESTRAINT}))
        self.assertIn('Show all 2 distinct products together', text)
        self.assertIn("each product's central pendant/design", text)
        self.assertLessEqual(len(text.split()), 150)


REVISION_MSG = 'requires ' + rpg.REVISION


def picture(path, size, seed):
    Image.new('RGB', size, (seed * 37 % 255, seed * 91 % 255, 120)).save(path)
    return sha(path)


def write_policy(root, revision):
    path, scope = sheets.POLICIES[revision]
    target = root / path
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(json.dumps({'schema': sheets.POLICY_SCHEMA, 'policy': revision, 'exact_user_reply': QUOTE,
                                  'effective_from': '2026-10-15', 'scope': scope}))
    return target


class AutomaticRowInputs(unittest.TestCase):
    def project(self):
        td = tempfile.TemporaryDirectory(); self.addCleanup(td.cleanup)
        root = Path(td.name).resolve()
        d = joint(root, 'studio', 2, 3)  # 6 originals + creative + guide = 8 direct inputs
        for i, x in enumerate(d['product_inputs']):
            x['sha256'] = picture(root / x['path'], (40 + i, 30), i)
        for m in d['row_product_group']['members']:
            for r in m['identity']['references']:
                r['sha256'] = sha(root / r['path'])
        d['handbag_identity'] = d['row_product_group']['members'][0]['identity']
        path = root / 'contract.json'; path.write_text(json.dumps(d))
        return root, path, d

    def test_r1_policy_alone_never_routes_a_row_group(self):
        root, path, d = self.project()
        write_policy(root, sheets.AUTO_REVISION)
        self.assertEqual(sheets.auto_contract(path, root), (path, []))
        with self.assertRaisesRegex(ValueError, 'exceed the image tool limit'):
            sheets.require_count(inputs(d))

    def test_r2_policy_derives_every_role_and_replays_honestly(self):
        root, path, d = self.project()
        write_policy(root, sheets.AUTO_ROW_REVISION)
        before = path.read_bytes()
        derived, created = sheets.auto_contract(path, root)
        self.assertEqual(path.read_bytes(), before)  # the source draft is never written
        self.assertIn('.automatic-input-copies-r2-', derived.name)
        self.assertEqual(len(created), 2)
        marked = json.loads(derived.read_text())
        self.assertEqual(marked['input_sheets']['revision'], sheets.AUTO_ROW_REVISION)
        self.assertEqual(marked['input_sheets']['policy']['path'], sheets.POLICY_PATH_R2)
        manifest = json.loads((derived.parent / marked['input_sheets']['manifest']['path']).read_text())
        self.assertEqual((manifest['schema'], manifest['revision']), (sheets.AUTO_ROW_SCHEMA, sheets.AUTO_ROW_REVISION))
        self.assertNotIn('variant_group_sha256', manifest)
        self.assertEqual([m['id'] for m in manifest['members']], ['item-1', 'item-2'])
        self.assertEqual([o['member'] for o in manifest['originals']], ['item-1'] * 3 + ['item-2'] * 3)
        got = sheets.model_inputs(marked, derived, root)
        self.assertLessEqual(len(got) + 2, sheets.MAX_INPUTS)
        self.assertEqual({x['input_copies'] for x in got}, {sheets.AUTO_ROW_REVISION})
        tiles = sorted(t['sha256'] for x in got for t in x['tiles'])
        self.assertEqual(tiles, sorted(x['sha256'] for x in d['product_inputs']))  # every original, none dropped
        numbered = [{'index': i + 1, **x} for i, x in enumerate(got)]
        line = sheets.clause(marked, numbered)
        self.assertTrue(line.startswith('- Show all 2 distinct products together'))
        self.assertIn(line, gen.prompt({**marked, **LIMITS}, NAME, numbered + [
            {'index': len(got) + 1, 'use': 'creative_style_only'}, {'index': len(got) + 2, 'use': 'composition_guide_only'}], FRAMING))
        self.assertEqual(sheets.auto_contract(path, root), (derived, []))  # reused, verified, never restaged
        with patch.object(request.direction, 'validate_scene_contract_r3', return_value=marked), \
                patch.object(request, 'compile_prompt', return_value='staging'), \
                patch('drive_reference_review.validate', return_value=[]), \
                patch('generation_framing.validate', return_value=GUIDE), \
                patch('primary_object_generation.prompt', return_value='compiled'), \
                patch('primary_object_generation.validate_contract'):
            body = request.build_request(derived, root)[0]
        sheets.require_count(body['model_inputs'])
        self.assertEqual((body['row_product_group'], body['input_sheets']), (d['row_product_group'], marked['input_sheets']))

    def test_variant_group_with_only_the_r2_policy_keeps_its_r1_route(self):
        from tests.test_input_copies import grouped
        from tests.test_automatic_input_copies import ANTIGONA
        td = tempfile.TemporaryDirectory(); self.addCleanup(td.cleanup)
        root = Path(td.name).resolve()
        path, _ = grouped(root, ANTIGONA, fmt='PNG')
        write_policy(root, sheets.AUTO_ROW_REVISION)
        self.assertEqual(sheets.auto_contract(path, root), (path, []))  # r2 never covers variant groups

    def test_no_manual_or_other_route_for_a_row_group(self):
        root, path, d = self.project()
        write_policy(root, sheets.AUTO_ROW_REVISION)
        with self.assertRaisesRegex(ValueError, 'only through image_request prepare|no standalone'):
            sheets.stage_auto(path, root, root / 'out')
        with self.assertRaisesRegex(ValueError, 'no manual or other input-sheet route'):
            sheets.stage(path, root, root / 'out2')
        with self.assertRaisesRegex(ValueError, 'no manual or other input-sheet route'):
            sheets.model_inputs({**d, 'input_sheets': {'revision': sheets.REVISION, 'manifest': {'path': 'x', 'sha256': 'y'}}}, path, root)
        v = variant_contract(root, 2, 'hero')
        with self.assertRaisesRegex(ValueError, 'covers only row_product_group'):
            sheets._source({**v, 'input_sheets': {'revision': sheets.AUTO_ROW_REVISION}})

    def test_r1_scope_and_receipt_path_are_unchanged(self):
        self.assertEqual(sheets.POLICY_PATH, 'data/state/authorizations/automatic-input-copies-r1.json')
        self.assertEqual(sheets.AUTO_SCOPE['contracts'], 'variant_group grouped roles of explicit handbag or jewelry '
                                                         'contracts; focus roles and single identities excluded')
        self.assertEqual({k: v for k, v in sheets.AUTO_ROW_SCOPE.items() if k != 'contracts'},
                         {k: v for k, v in sheets.AUTO_SCOPE.items() if k != 'contracts'})


class Preparation(unittest.TestCase):
    """The real prepare -> auto_contract -> build_request route; only gates independent of the row group are stubbed."""
    def project(self, revision):
        from contextlib import ExitStack
        from tests.test_automatic_input_preparation import gates
        td = tempfile.TemporaryDirectory(); self.addCleanup(td.cleanup)
        root = Path(td.name).resolve()
        d = joint(root, 'studio_alt', 2, 3)
        for i, x in enumerate(d['product_inputs']):
            x['sha256'] = picture(root / x['path'], (40 + i, 30), i)
        for m in d['row_product_group']['members']:
            for r in m['identity']['references']:
                r['sha256'] = sha(root / r['path'])
        d['handbag_identity'] = d['row_product_group']['members'][0]['identity']
        Image.new('RGB', (16, 12), (40, 80, 120)).save(root / 'original.png')
        Image.new('RGB', (16, 12), (1, 2, 3)).save(root / 'guide.png')
        d['research_references'][0]['sha256'] = sha(root / 'original.png')
        d['first_try_workflow_revision'] = 'first-try-workflow-r1'
        (root / 'inventory.json').write_text('{}')
        d['drive_reference_review'] = {**d['drive_reference_review'], 'inventory_path': 'inventory.json'}
        d['inspiration_selection'] = {'manifest_path': 'selection.json'}
        path = root / 'studio_alt.json'
        path.write_text(json.dumps(d))
        reviews = root / 'data/state/reviews'; reviews.mkdir(parents=True)
        (reviews / f'{JOB}.json').write_text(json.dumps(evidence(d)))
        if revision:
            write_policy(root, revision)
        stack = ExitStack(); self.addCleanup(stack.close)
        gates(root, stack)
        stack.enter_context(patch('source_identity_completion.require_fresh'))
        stack.enter_context(patch('production_scope.load_effective', return_value=({'ordinary': [queued(d)]}, {})))
        return root, path, d

    def test_joint_role_prepares_through_r2_and_replays(self):
        root, path, d = self.project(sheets.AUTO_ROW_REVISION)
        source = path.read_bytes()
        record = request.prepare(path, root=root, reference_run='run-1')
        self.assertEqual(path.read_bytes(), source)
        body = json.loads(Path(record).read_text()) if not isinstance(record, dict) else record
        self.assertEqual(body['row_product_group'], d['row_product_group'])
        self.assertEqual(body['input_sheets']['revision'], sheets.AUTO_ROW_REVISION)
        self.assertLessEqual(len(body['model_inputs']), sheets.MAX_INPUTS)
        self.assertIn('.automatic-input-copies-r2-', body['contract']['path'])
        self.assertEqual(request._strict_verify_request(record, root)[0]['request_id'], body['request_id'])  # exact replay

    def test_without_the_r2_receipt_the_joint_role_fails_the_count_honestly(self):
        root, path, d = self.project(sheets.AUTO_REVISION)  # only the r1 receipt is adopted
        with self.assertRaisesRegex(ValueError, 'exceed the image tool limit'):
            request.prepare(path, root=root, reference_run='run-1')
        self.assertFalse(list(root.rglob('request.json')))
        self.assertFalse((path.parent / 'input-auto').exists())

    def test_a_lead_only_contract_for_the_joint_child_is_refused_before_any_write(self):
        root, path, d = self.project(sheets.AUTO_ROW_REVISION)
        lead = without(d, 'row_product_group')
        lead['product_inputs'] = lead['product_inputs'][:3]
        path.write_text(json.dumps(lead))
        with self.assertRaisesRegex(ValueError, 'never a lead-only'):
            request.prepare(path, root=root, reference_run='run-1')
        self.assertFalse(list(root.rglob('request.json')))


class Delivery(unittest.TestCase):
    class Store:
        root = Path('.')

    def chain(self, d):
        return {'contract': d, 'role': d['role']}

    def joint_contract(self):
        td = tempfile.TemporaryDirectory(); self.addCleanup(td.cleanup)
        d = joint(Path(td.name))
        d['source_schedule_binding'] = {'job': JOB, 'source_row': 105, 'brief_revision': 'br1', 'source_sha256': 'abc',
                                        'source_file_id': 'f1'}
        return d

    def check(self, d, j):
        return _check_source_binding(self.Store(), j, self.chain(d), {'source_file_id': 'f1'})

    def test_every_member_must_match_the_queue_and_review(self):
        d = self.joint_contract()
        self.assertIsNone(self.check(d, {**queued(d), 'evidence': evidence(d)}))
        changed = copy.deepcopy(evidence(d)); changed['row_product_group']['members'][1]['identity']['identity']['color']['value'] = 'red'
        missing = queued(d); missing['product_selection']['members'].pop()
        cases = (({**queued(d), 'evidence': changed}, d, 'current reviewed members'),
                 ({**missing, 'evidence': evidence(d)}, d, 'differ from the queued'),
                 ({**queued(d), 'evidence': evidence(d)}, without(d, 'row_product_group'), 'never a lead-only'),
                 ({**queued(d), 'evidence': evidence(d), 'brief_revision': 'br2'}, d, 'brief differs'))
        for j, contract, message in cases:
            with self.subTest(message=message), self.assertRaisesRegex(ValueError, message):
                self.check(contract, j)

    def test_a_single_item_job_never_accepts_a_row_group(self):
        d = self.joint_contract()
        j = {**queued(d), 'product_selection': {'slug': 'item-1', 'product': d['product'], 'product_type': 'handbag'},
             'evidence': {k: v for k, v in evidence(d).items() if k != 'row_product_group'}}
        with self.assertRaisesRegex(ValueError, 'not a queued joint'):
            self.check(d, j)
        self.assertIsNone(self.check(without(d, 'row_product_group'), j))  # historical single-item delivery unchanged


class Video(unittest.TestCase):
    def test_joint_video_is_explicitly_unsupported(self):
        import seedance
        with self.assertRaisesRegex(ValueError, 'Joint row-product video is not supported'):
            seedance.prepare_payload({'product_type': 'handbag', 'row_product_group': {}})
        from planning import build_new_day_plan
        from datetime import date
        from production_scope import REVISION
        scope = {'revision': REVISION, 'ordinary': [{'id': JOB, 'product_selection': {'members': []}}],
                 'exception_drafts': [], 'notices': []}
        with self.assertRaisesRegex(ValueError, 'Joint row-product video'):
            build_new_day_plan(date(2026, 10, 21), {}, as_of=date(2026, 10, 15), scope=scope, video_job=JOB)


if __name__ == '__main__':
    unittest.main()

"""automatic-input-copies-r3 (exactly five one-off additional-generation grouped roles) and variant-group-revision-r1.

The real prepare -> build_request -> input_sheets route runs, with the same stubbed independent gates as the r1
preparation tests. The first-try authority gate, variant sources, sibling checks, the count gate, staging, the
in-memory preview and the read-only replay run for real on small fixtures."""
import hashlib, json, os, sys, tempfile, unittest
from contextlib import ExitStack
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import image_request as request
import input_sheets as sheets
import reusable_inputs
import variant_group as vg
from tests.test_automatic_input_copies import QUOTE, policy as r1_policy, tree
from tests.test_automatic_input_preparation import gates
from tests.test_input_copies import grouped

JOB, ROLE = '2026-10-22-midday', 'studio'
SPEC = [[(None, (40, 30)), (None, (30, 40))], [(None, (36, 36)), (None, (20, 30))],
        [(None, (30, 20)), (None, (25, 25))], [(None, (22, 28))]]  # 7 originals + creative + guide
ATTEMPTS = 'data/state/first-try-generation-attempts.json'


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def r3_policy(root, **change):
    receipt = {'schema': sheets.ADDITIONAL_POLICY_SCHEMA, 'policy': sheets.AUTO_ADDITIONAL_REVISION,
               'exact_user_reply': QUOTE, 'effective_from': '2026-10-15',
               'scope': json.loads(json.dumps(sheets.AUTO_ADDITIONAL_SCOPE))}
    receipt.update(change)
    path = root / sheets.POLICY_PATH_R3
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(receipt))
    return path


def additional(root, job=JOB, role=ROLE, name='contract.json', spec=SPEC):
    """An unmarked additional-generation contract whose grouped role is `role`, without its authority pin yet."""
    path, d = grouped(root, spec, 'hero', fmt='PNG')
    from PIL import Image
    Image.new('RGB', (16, 12), (40, 80, 120)).save(root / 'original.png')
    Image.new('RGB', (16, 12), (1, 2, 3)).save(root / 'guide.png')
    d['research_references'][0]['sha256'] = sha(root / 'original.png')
    (root / 'inventory.json').write_text('{}')
    d['drive_reference_review'] = {**d['drive_reference_review'], 'inventory_path': 'inventory.json'}
    d['inspiration_selection'] = {'manifest_path': 'selection.json'}
    d.update(job=job, role=role, first_try_workflow_revision='first-try-workflow-r1',
             additional_generation_request_identity='authority-excluded-request-id-r1')
    d['variant_group']['grouped_roles'] = sorted({role, 'studio_fifth'}, key=vg.ROLES.index)
    if path.name != name:
        path.unlink()
        path = root / name
    path.write_text(json.dumps(d))
    return path, d


def authorize(root, path, request_id, name='authority.json'):
    """Write the exact one-request authority naming request_id and pin it into the source contract."""
    d = json.loads(path.read_text())
    (root / name).write_text(json.dumps({
        'revision': 'explicit-additional-generation-r1', 'job': d['job'], 'role': d['role'], 'explicit_user_request': True,
        'additional_attempts': 1, 'request_id': request_id,
        'authorization_basis': 'Quentin 2026-10-15 "go": exactly the 18 audited replacements'}))
    d['additional_generation_authorization'] = {'path': name, 'sha256': sha(root / name)}
    path.write_text(json.dumps(d))
    return d


class R3Tests(unittest.TestCase):
    def project(self):
        td = tempfile.TemporaryDirectory()
        self.addCleanup(td.cleanup)
        return Path(td.name).resolve()

    def preview_id(self, root, path):
        with ExitStack() as stack:
            gates(root, stack)
            overlay = sheets.preview(path, root)
            self.assertIsNotNone(overlay)
            if 'bytes' not in overlay:
                return request.build_request(overlay['path'], root)[2], overlay
            return request.build_request(path, root, overlay=overlay)[2], overlay

    def prepare(self, root, path):
        with ExitStack() as stack:
            gates(root, stack)
            return request.prepare(path, root=root, reference_run='run-1')

    def ready(self):
        """A prepared-ready r3 project: policies adopted, preview id, authority naming it, pinned source."""
        root = self.project()
        path, _ = additional(root)
        r1_policy(root)
        r3_policy(root)
        rid, overlay = self.preview_id(root, path)
        authorize(root, path, rid)
        return root, path, rid, overlay

    def test_preview_id_is_the_exact_prepared_id_and_preview_writes_nothing(self):
        root = self.project()
        path, _ = additional(root)
        r1_policy(root)
        r3_policy(root)
        before = tree(root)
        rid, overlay = self.preview_id(root, path)
        self.assertEqual(tree(root), before)  # fully read-only: no bundle, lock, temp or derived file
        self.assertTrue(rid.startswith(f'img-{JOB}-{ROLE}-'))
        self.assertIn(f'.{sheets.AUTO_ADDITIONAL_REVISION}-', overlay['path'].name)
        authorize(root, path, rid)
        rid_pinned, overlay_pinned = self.preview_id(root, path)  # the authority pin changes neither name nor id
        self.assertEqual((rid_pinned, overlay_pinned['path']), (rid, overlay['path']))
        source = path.read_bytes()
        record_path = self.prepare(root, path)
        record = json.loads(record_path.read_text())
        self.assertEqual(path.read_bytes(), source)  # the canonical source is never written
        self.assertEqual(record['request_id'], rid)
        derived = root / record['contract']['path']
        self.assertEqual(derived, overlay_pinned['path'])
        self.assertEqual(derived.read_bytes(), overlay_pinned['bytes'])  # identical derived bytes, manifest pin included
        self.assertEqual(record['model_inputs'][:len(overlay_pinned['inputs'])],
                         [{'index': i + 1, **x} for i, x in enumerate(overlay_pinned['inputs'])])
        self.assertEqual(len(record['model_inputs']), 5)
        manifest = json.loads((derived.parent / record['input_sheets']['manifest']['path']).read_text())
        self.assertEqual((manifest['schema'], manifest['revision']),
                         (sheets.AUTO_ADDITIONAL_SCHEMA, sheets.AUTO_ADDITIONAL_REVISION))
        self.assertNotIn('additional_generation_authorization', json.dumps(manifest))
        self.assertEqual(manifest['source_contract_authority_excluded_sha256'],
                         sheets._authority_excluded_sha(json.loads(source)))
        folder = derived.parent / 'input-auto' / f"contract-{derived.stem.rsplit('-', 1)[1]}"
        receipt = json.loads((folder / 'derivation.json').read_text())
        self.assertEqual(receipt['source'], {'path': 'contract.json', 'sha256': sha(path)})
        self.assertEqual(receipt['authorization'], json.loads(source)['additional_generation_authorization'])
        # replay of the existing bundle (request-id after prepare) still yields the same id, writing nothing
        before = tree(root)
        self.assertEqual(self.preview_id(root, path)[0], rid)
        with ExitStack() as stack:
            gates(root, stack)
            self.assertEqual(request._strict_verify_request(record_path, root)[0]['request_id'], rid)
        self.assertEqual(tree(root), before)

    def test_a_preview_mismatch_publishes_nothing(self):
        root, path, rid, _ = self.ready()
        runtimes = iter([{'pillow': 'preview'}] + [{'pillow': 'staged'}] * 10)
        before = tree(root)
        with patch.object(sheets, '_runtime', side_effect=lambda: next(runtimes)):
            with self.assertRaisesRegex(ValueError, 'differs from its read-only preview'):
                self.prepare(root, path)
        after = {k: v for k, v in tree(root).items() if 'reference-selection' not in k}
        self.assertEqual(after, {k: v for k, v in before.items() if 'reference-selection' not in k})
        self.assertFalse((root / 'input-auto').exists() and any((root / 'input-auto').iterdir()))
        self.assertFalse((root / 'requests').exists())

    def test_consumed_or_uncertain_authority_never_stages(self):
        for status in ('attempted', 'uncertain'):
            with self.subTest(status=status):
                root, path, rid, _ = self.ready()
                (root / ATTEMPTS).write_text(json.dumps({'revision': 'first-try-generation-attempts-r1', 'attempts': [
                    {'job': JOB, 'role': ROLE, 'request_id': 'img-old', 'status': 'attempted'},
                    {'job': JOB, 'role': ROLE, 'request_id': rid, 'status': status}]}))
                with self.assertRaisesRegex(ValueError, 'already consumed'):
                    self.prepare(root, path)
                self.assertFalse((root / 'input-auto').exists())
                self.assertFalse((root / 'requests').exists())

    def test_a_different_authority_holds_the_existing_bundle_and_a_second_source_is_refused(self):
        root, path, rid, _ = self.ready()
        record = json.loads(self.prepare(root, path).read_text())
        authorize(root, path, rid, name='authority-b.json')  # same content, another authority pin
        before = tree(root)
        with self.assertRaisesRegex(ValueError, 'never reused or overwritten for a different source'):
            self.prepare(root, path)
        with self.assertRaisesRegex(ValueError, 'never reused or overwritten for a different source'):
            self.preview_id(root, path)
        self.assertEqual({k: v for k, v in tree(root).items() if 'reference-selection' not in k},
                         {k: v for k, v in before.items() if 'reference-selection' not in k})
        # one-off: another source contract for the same job/role never gets a second r3 bundle
        other, _ = additional(root, name='second.json')
        with self.assertRaisesRegex(ValueError, 'one-off and never prepares another source'):
            sheets.preview(other, root)
        self.assertEqual(record['input_sheets']['revision'], sheets.AUTO_ADDITIONAL_REVISION)

    def test_request_cleanup_never_resets_the_one_off_limit(self):
        root, path, rid, _ = self.ready()
        request = self.prepare(root, path)
        record = json.loads(request.read_text())
        from inspiration_selection import write_usage  # what production preparation writes beside the request
        write_usage(root, record['inspiration_selection'], record['job'], record['role'], contract=record['contract'])
        request.unlink()  # completed-output cleanup removed the immutable request
        other, _ = additional(root, name='second.json')
        with self.assertRaisesRegex(ValueError, 'one-off and never prepares another source'):
            sheets.preview(other, root)

    def test_a_bundle_staged_before_an_interruption_still_holds_another_source(self):
        root, path, rid, _ = self.ready()
        self.prepare(root, path).unlink()  # interrupted: the bundle is staged, no request or usage receipt remains
        self.assertEqual(list((root / 'data/state/reference-usage').rglob('*.json')), [])
        self.assertEqual(len(list(sheets._staged_receipts(root))), 1)
        other, _ = additional(root, name='second.json')
        with self.assertRaisesRegex(ValueError, 'one-off and never prepares another source'):
            sheets.preview(other, root)

    def test_gate_regenerations_are_never_packed_and_fail_the_count_honestly(self):
        # AGENTS r140: an oversized gate regeneration is held, even on a role r3 lists (GPT r140 branch review).
        root = self.project()
        path, _ = additional(root)
        r1_policy(root)
        r3_policy(root)
        d = json.loads(path.read_text())
        (root / 'gate-auth.json').write_text(json.dumps({'revision': 'identity-gate-regeneration-r1'}))
        d['additional_generation_authorization'] = {'path': 'gate-auth.json', 'sha256': sha(root / 'gate-auth.json')}
        path.write_text(json.dumps(d))
        before = tree(root)
        self.assertIsNone(sheets.preview(path, root))
        self.assertEqual(sheets.auto_contract(path, root), (path, []))
        self.assertEqual(tree(root), before)  # nothing staged or derived
        with patch('first_try_generation.require_new'):
            with self.assertRaisesRegex(ValueError, 'exceed the image tool limit of 5'):
                self.prepare(root, path)
        self.assertFalse((root / 'input-auto').exists())
        self.assertFalse([p for p in root.rglob('*') if f'.{sheets.AUTO_ADDITIONAL_REVISION}-' in p.name])
        # A tampered or missing authority pin stops here rather than falling through to packing.
        (root / 'gate-auth.json').write_text(json.dumps({'revision': 'explicit-additional-generation-r1'}))
        with self.assertRaisesRegex(ValueError, 'Missing/changed pinned input'):
            sheets.preview(path, root)
        (root / 'gate-auth.json').unlink()
        with self.assertRaisesRegex(ValueError, 'Missing/changed pinned input'):
            sheets.auto_contract(path, root)

    def test_exact_five_role_scope_and_every_other_route_unchanged(self):
        self.assertEqual(len(sheets.AUTO_ADDITIONAL_ROLES), 5)
        for job, role in sheets.AUTO_ADDITIONAL_ROLES:
            self.assertEqual(sheets._auto_revision({'job': job, 'role': role, sheets.ADDITIONAL_FIELD: sheets.ADDITIONAL_IDENTITY}),
                             sheets.AUTO_ADDITIONAL_REVISION)
        for job, role in [('2026-10-19-midday', 'studio'), ('2026-10-22-midday', 'studio_alt'),
                          ('2026-10-24-midday', 'studio'), ('2026-10-22-evening', 'studio'), ('2026-10-14-midday', 'hero')]:
            with self.subTest(job=job, role=role):  # outside the five: the historical r1 refusal, nothing staged
                root = self.project()
                path, _ = additional(root, job=job, role=role)
                r1_policy(root)
                r3_policy(root)
                with patch('first_try_generation.require_new'):
                    with self.assertRaisesRegex(ValueError, 'does not derive additional-generation contracts'):
                        self.prepare(root, path)
                self.assertIsNone(sheets.preview(path, root))
                self.assertFalse((root / 'input-auto').exists())
        # a scoped name whose role is the focus of a revised group: r3 covers grouped roles only, like r1; nothing is
        # derived and the five-input count then fails honestly
        root = self.project()
        path, d = additional(root)
        d['variant_group']['grouped_roles'] = ['studio_fifth']
        path.write_text(json.dumps(d))
        r3_policy(root)
        self.assertIsNone(sheets.preview(path, root))
        with self.assertRaisesRegex(ValueError, 'covers only grouped roles'):
            sheets._auto_scope(d, path, root)
        # a row group or an unmarked contract never reaches r3
        self.assertEqual(sheets._auto_revision({'job': JOB, 'role': ROLE, 'row_product_group': {},
                                                sheets.ADDITIONAL_FIELD: sheets.ADDITIONAL_IDENTITY}), sheets.AUTO_ROW_REVISION)
        self.assertEqual(sheets._auto_revision({'job': JOB, 'role': ROLE}), sheets.AUTO_REVISION)
        # manual stage routes refuse a listed role
        root = self.project()
        path, _ = additional(root)
        for call in (lambda: sheets.stage(path, root), lambda: sheets.stage_auto(path, root)):
            with self.assertRaisesRegex(ValueError, 'only through image_request prepare'):
                call()

    def test_receipt_must_be_adopted_and_exact(self):
        root = self.project()
        path, _ = additional(root)
        r1_policy(root)
        self.assertIsNone(sheets.preview(path, root))  # not adopted: no derivation; the count gate fails honestly
        for change in ({'scope': {**sheets.AUTO_ADDITIONAL_SCOPE, 'roles': sheets.AUTO_ADDITIONAL_SCOPE['roles'] + [
                            {'job': '2026-10-25-morning', 'role': 'extra'}]}},
                       {'schema': sheets.POLICY_SCHEMA}, {'policy': sheets.AUTO_REVISION}):
            with self.subTest(change=list(change)):
                r3_policy(root, **change)
                with self.assertRaisesRegex(ValueError, 'does not match the exact adopted schema'):
                    sheets.preview(path, root)
        # the r1 receipt and scope are untouched by r3
        r3_policy(root)
        self.assertEqual(sheets._policy(root)['path'], sheets.POLICY_PATH)
        self.assertNotIn('roles', sheets.AUTO_SCOPE)

    def test_r3_bundle_is_protected_and_names_its_own_sibling(self):
        root = self.project()
        area = root / 'outputs/feedback/prep'
        area.mkdir(parents=True)
        path, _ = additional(area)
        r1_policy(root)
        r3_policy(root)
        # paths in the fixture are relative to its own folder: make them project-relative like real contracts
        d = json.loads(path.read_text())
        for v in d['variant_group']['variants']:
            for r in v['identity']['references']:
                r['path'] = 'outputs/feedback/prep/' + r['path']
        for key in ('source', 'stock_check'):
            d['variant_group']['availability'][key]['path'] = 'outputs/feedback/prep/' + d['variant_group']['availability'][key]['path']
        d['handbag_identity'] = d['variant_group']['variants'][0]['identity']
        path.write_text(json.dumps(d))
        derived, created = sheets.auto_contract(path, root)
        folder = created[0][0]
        receipt = folder / 'derivation.json'
        declared = reusable_inputs.discover(root)
        self.assertEqual({x['field'] for x in declared[str(derived)]['declared_by'] if x['source'] == str(receipt)},
                         {reusable_inputs.AUTO_FIELD + 'derived'})
        self.assertIn(os.path.normpath(str(root / sheets.POLICY_PATH_R3)), declared)
        for p in folder.rglob('*.png'):
            self.assertIn(str(p), declared)
        # an r3 receipt naming another sibling is unverified: the whole bundle and every guessed sibling stay
        data = json.loads(receipt.read_text())
        data['derived']['path'] = data['derived']['path'].replace(sheets.AUTO_ADDITIONAL_REVISION, sheets.AUTO_REVISION)
        receipt.write_text(json.dumps(data))
        declared = reusable_inputs.discover(root)
        self.assertTrue(any('unverified' in x['field'] for x in declared[str(derived)]['declared_by']))


GIVENCHY = [[(None, (40, 30)), (None, (30, 40)), (None, (36, 36)), (None, (20, 30)), (None, (30, 20)), (None, (25, 25))],
            [(None, (22, 28))], [(None, (28, 22))], [(None, (26, 26))]]  # focus v1: 6 originals; v4 not kept
CHIQUITO = [[(None, (40, 30)), (None, (30, 40)), (None, (36, 36)), (None, (20, 30)), (None, (30, 20))],
            [(None, (22, 28))], [(None, (28, 22))]]  # focus v1: 5 originals; v3 not kept
CASES = {'givenchy': ('2026-10-22-midday', 'studio', GIVENCHY, ('v1', 'v2', 'v3')),
         'chiquito': ('2026-10-24-midday', 'studio_alt', CHIQUITO, ('v1', 'v2'))}


class FocusTests(unittest.TestCase):
    """r3 focus packing for exactly the two approved focus-alone studio_fifth replacements."""

    def project(self, case, receipt=True):
        job, grouped_role, spec, keep = CASES[case]
        td = tempfile.TemporaryDirectory()
        self.addCleanup(td.cleanup)
        root = Path(td.name).resolve()
        path, d = additional(root, job=job, role='studio_fifth', name='studio_fifth.json', spec=spec)
        original = {**d['variant_group'], 'grouped_roles': ['studio', 'studio_fifth']}
        history = root / 'old/requests/img-old/request.json'
        history.parent.mkdir(parents=True)
        history.write_text(json.dumps({'schema': 'image-request-r1', 'job': job, 'role': 'studio_fifth',
                                       'variant_group': original}))
        new = {**original, 'variants': [v for v in original['variants'] if v['id'] in keep], 'grouped_roles': [grouped_role]}
        refs = lambda variants: [{'path': r['path'], 'sha256': r['sha256'], 'model_input': True, 'use': 'identity_material_only'}
                                 for v in variants for r in v['identity']['references']]
        d.update(variant_group=new, product_inputs=refs(new['variants'][:1]))  # the focus bag alone
        path.write_text(json.dumps(d))
        sibling = root / f'{grouped_role}.json'
        g = {**d, 'role': grouped_role, 'product_inputs': refs(new['variants'])}
        sibling.write_text(json.dumps(g))
        self.receipt_body = {
            'schema': vg.GROUP_REVISION_SCHEMA, 'revision': vg.GROUP_REVISION, 'job': job, 'exact_user_reply': 'go',
            'basis': 'Quentin approved the 18 replacements including fewer bag variants', 'effective_from': '2026-10-15',
            'original_group_sha256': vg._canonical_sha(original), 'new_group_sha256': vg._canonical_sha(new),
            'focus': 'v1', 'availability_sha256': vg._canonical_sha(new['availability']),
            'variant_identity_sha256': {v['id']: vg._canonical_sha(v['identity']) for v in new['variants']},
            'contracts': [{'role': grouped_role, 'path': sibling.name, 'content_sha256': vg.content_sha(g)},
                          {'role': 'studio_fifth', 'path': path.name, 'content_sha256': vg.content_sha(d)}]}
        if receipt:
            self.adopt(root)
        r1_policy(root)
        r3_policy(root)
        return root, path, d, new

    def adopt(self, root, **change):
        target = root / vg.revision_receipt_path(json.loads(json.dumps(self.receipt_body))['job'])
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(json.dumps({**self.receipt_body, **change}))

    preview_id = R3Tests.preview_id
    prepare = R3Tests.prepare

    def test_focus_preview_id_is_the_prepared_id_and_only_focus_originals_are_sent(self):
        for case in CASES:
            with self.subTest(case=case):
                root, path, d, new = self.project(case)
                focus = {r['sha256'] for r in new['variants'][0]['identity']['references']}
                others = {r['sha256'] for v in d['variant_group']['variants'][1:] for r in v['identity']['references']}
                self.assertGreater(len(focus) + 2, sheets.MAX_INPUTS)  # 8 and 7 direct inputs: oversized
                originals = {r['path']: sha(root / r['path']) for v in new['variants'] for r in v['identity']['references']}
                before = tree(root)
                rid, overlay = self.preview_id(root, path)
                self.assertEqual(tree(root), before)  # request-id stages nothing
                authorize(root, path, rid)
                rid_pinned, overlay = self.preview_id(root, path)
                self.assertEqual(rid_pinned, rid)  # the authority pin never changes the id
                record_path = self.prepare(root, path)
                record = json.loads(record_path.read_text())
                self.assertEqual(record['request_id'], rid)
                derived = root / record['contract']['path']
                self.assertEqual(derived.read_bytes(), overlay['bytes'])  # exactly what the preview rendered
                inputs = record['model_inputs']
                self.assertLessEqual(len(inputs), sheets.MAX_INPUTS)
                sent = {t['sha256'] for x in inputs for t in x.get('tiles', ())}
                self.assertEqual(sent, focus)  # every focus original, nothing of an unshown variant
                self.assertFalse(sent & others)
                self.assertEqual([x['use'] for x in inputs][-2:], ['creative_style_only', 'composition_guide_only'])
                manifest = json.loads((derived.parent / record['input_sheets']['manifest']['path']).read_text())
                self.assertEqual((manifest['shown'], manifest['focus'], [v['id'] for v in manifest['variants']]),
                                 ('focus', 'v1', ['v1']))
                self.assertEqual(manifest['variant_group_sha256'], vg._canonical_sha(new))  # the full revised group
                self.assertEqual(manifest['group_revision'], {'path': vg.revision_receipt_path(d['job']),
                                                              'sha256': sha(root / vg.revision_receipt_path(d['job']))})
                self.assertEqual({p: sha(root / p) for p in originals}, originals)  # originals untouched
                with ExitStack() as stack:  # read-only replay through the actual derivation receipt
                    gates(root, stack)
                    self.assertEqual(request._strict_verify_request(record_path, root)[0]['request_id'], rid)

    def test_focus_packing_requires_the_adopted_exact_group_receipt(self):
        root, path, d, _ = self.project('givenchy', receipt=False)
        before = tree(root)
        with self.assertRaisesRegex(ValueError, 'only under the adopted'):
            sheets.preview(path, root)
        listed = self.receipt_body['contracts']
        for change, message in [({'contracts': listed[1:]}, 'exactly the approved'),
                                ({'contracts': [listed[0], {**listed[1], 'content_sha256': '0' * 64}]}, 'not a contract listed'),
                                ({'new_group_sha256': '1' * 64}, 'not the new group')]:
            with self.subTest(change=list(change)):
                self.adopt(root, **change)
                with self.assertRaisesRegex(ValueError, message):
                    sheets.preview(path, root)
        (root / vg.revision_receipt_path(d['job'])).unlink()
        self.assertEqual(tree(root), before)
        self.assertFalse((root / 'input-auto').exists())

    def test_focus_is_scoped_to_the_two_approved_roles_and_r1_r2_stay_grouped_only(self):
        self.assertEqual(sheets.AUTO_ADDITIONAL_FOCUS_ROLES,
                         (('2026-10-22-midday', 'studio_fifth'), ('2026-10-24-midday', 'studio_fifth')))
        self.assertTrue(set(sheets.AUTO_ADDITIONAL_FOCUS_ROLES) <= set(sheets.AUTO_ADDITIONAL_ROLES))
        self.assertNotIn('focus_roles', sheets.AUTO_SCOPE)
        self.assertNotIn('focus_roles', sheets.AUTO_ROW_SCOPE)
        # Cartier studio_fifth (listed for r3, grouped by approval) as a focus role: never packed; the count fails honestly
        root, path, d, _ = self.project('givenchy')
        cartier = {**d, 'job': '2026-10-19-midday'}
        path.write_text(json.dumps(cartier))
        self.assertIsNone(sheets.preview(path, root))
        with self.assertRaisesRegex(ValueError, 'covers only grouped roles'):
            sheets._auto_scope(cartier, path, root)
        # the same focus contract without the additional-generation identity is an r1 focus role: refused as before
        plain = {k: v for k, v in d.items() if k != sheets.ADDITIONAL_FIELD}
        self.assertEqual(sheets._auto_revision(plain), sheets.AUTO_REVISION)
        with self.assertRaisesRegex(ValueError, 'covers only grouped roles'):
            sheets._auto_scope(plain, path, root)

    def test_focus_consumed_authority_and_one_per_role_hold(self):
        root, path, d, _ = self.project('chiquito')
        rid, _ = self.preview_id(root, path)
        authorize(root, path, rid)
        (root / ATTEMPTS).write_text(json.dumps({'revision': 'first-try-generation-attempts-r1', 'attempts': [
            {'job': d['job'], 'role': 'studio_fifth', 'request_id': rid, 'status': 'uncertain'}]}))
        with self.assertRaisesRegex(ValueError, 'already consumed'):
            self.prepare(root, path)
        self.assertFalse((root / 'input-auto').exists())
        (root / ATTEMPTS).unlink()
        self.prepare(root, path)
        second = path.with_name('second.json')
        second.write_text(path.read_text())
        with self.assertRaisesRegex(ValueError, 'one-off and never prepares another source|not a contract listed'):
            sheets.preview(second, root)


class GroupRevisionTests(unittest.TestCase):
    """variant-group-revision-r1: a per-job receipt lets only the listed replacements carry a 2-3 variant subset."""

    def setUp(self):
        td = tempfile.TemporaryDirectory()
        self.addCleanup(td.cleanup)
        self.root = Path(td.name).resolve()
        self.folder = self.root / 'new'
        self.folder.mkdir()
        _, self.old = grouped(self.root, SPEC, 'hero', fmt='PNG')
        self.old['job'] = JOB
        self.original = self.old['variant_group']
        history = self.root / 'old/requests/img-old/request.json'
        history.parent.mkdir(parents=True)
        history.write_text(json.dumps({'schema': 'image-request-r1', 'job': JOB, 'role': 'studio',
                                       'variant_group': self.original}))
        keep = [v for v in self.original['variants'] if v['id'] in ('v1', 'v3')]
        self.new = {**self.original, 'variants': keep, 'grouped_roles': ['studio']}
        self.contracts = {}
        for role in ('studio', 'studio_fifth'):
            d = {**self.old, 'role': role, 'variant_group': self.new,
                 'additional_generation_request_identity': 'authority-excluded-request-id-r1',
                 'additional_generation_authorization': {'path': 'a.json', 'sha256': '0' * 64}}
            p = self.folder / f'{role}.json'
            p.write_text(json.dumps(d))
            self.contracts[role] = (p, d)

    def receipt(self, **change):
        r = {'schema': vg.GROUP_REVISION_SCHEMA, 'revision': vg.GROUP_REVISION, 'job': JOB, 'exact_user_reply': 'go',
             'basis': 'Quentin approved the 18 replacements including fewer bag variants',
             'effective_from': '2026-10-15', 'original_group_sha256': vg._canonical_sha(self.original),
             'new_group_sha256': vg._canonical_sha(self.new), 'focus': 'v1',
             'availability_sha256': vg._canonical_sha(self.new['availability']),
             'variant_identity_sha256': {v['id']: vg._canonical_sha(v['identity']) for v in self.new['variants']},
             'contracts': [{'role': role, 'path': str(p.relative_to(self.root)), 'content_sha256': vg.content_sha(d)}
                           for role, (p, d) in self.contracts.items()]}
        r.update(change)
        path = self.root / vg.revision_receipt_path(JOB)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(r))
        return r

    def check(self, role='studio'):
        p, d = self.contracts[role]
        vg.check_siblings(d, self.root, p)

    def test_without_a_receipt_the_strict_check_stands(self):
        with self.assertRaisesRegex(ValueError, 'one group per product set'):
            self.check()

    def test_listed_replacements_agree_and_historical_requests_stay_untouched(self):
        self.receipt()
        history = self.root / 'old/requests/img-old/request.json'
        before = history.read_bytes()
        self.check('studio')
        self.check('studio_fifth')
        self.assertEqual(history.read_bytes(), before)
        # the r3 derived sibling of a listed source is the same listed contract, proven by its own derivation receipt
        p, d = self.contracts['studio']
        derived = p.with_name(f'studio.{sheets.AUTO_ADDITIONAL_REVISION}-abcdef012345.json')
        bundle = self.folder / 'input-auto/studio-abcdef012345'
        bundle.mkdir(parents=True)
        (bundle / 'manifest.json').write_text('{}')
        marked = {**d, 'input_sheets': {'revision': sheets.AUTO_ADDITIONAL_REVISION, 'manifest': {
            'path': 'input-auto/studio-abcdef012345/manifest.json', 'sha256': sha(bundle / 'manifest.json')}}}
        derived.write_text(json.dumps(marked))
        receipt = {'schema': sheets.DERIVATION_SCHEMA, 'revision': sheets.AUTO_ADDITIONAL_REVISION, 'job': JOB,
                   'role': 'studio', 'source': {'path': 'new/studio.json', 'sha256': sha(p)},
                   'derived': {'path': str(derived.relative_to(self.root)), 'sha256': sha(derived)}}
        (bundle / 'derivation.json').write_text(json.dumps(receipt))
        vg.check_siblings(marked, self.root, derived)
        # a matching name without a receipt, or a receipt naming another source, is not a listed contract
        for change in ({'source': {'path': 'new/studio_fifth.json', 'sha256': sha(p)}},
                       {'derived': {'path': 'new/other.json', 'sha256': sha(derived)}}, {'revision': sheets.AUTO_REVISION}):
            with self.subTest(change=list(change)):
                (bundle / 'derivation.json').write_text(json.dumps({**receipt, **change}))
                with self.assertRaisesRegex(ValueError, 'not a contract listed'):
                    vg.check_siblings(marked, self.root, derived)
        (bundle / 'derivation.json').unlink()
        with self.assertRaisesRegex(ValueError, 'not a contract listed'):
            vg.check_siblings(marked, self.root, derived)

    def test_receipt_lists_exactly_the_approved_pair_and_the_focus_role_stays_focus(self):
        listed = [{'role': role, 'path': str(p.relative_to(self.root)), 'content_sha256': vg.content_sha(d)}
                  for role, (p, d) in self.contracts.items()]
        for contracts in (listed[:1], [listed[0], {**listed[1], 'role': 'studio_alt'}]):
            with self.subTest(roles=[c['role'] for c in contracts]):
                self.receipt(contracts=contracts)
                with self.assertRaisesRegex(ValueError, 'exactly the approved studio and studio_fifth'):
                    self.check()
        # grouping studio_fifth too (both grouped) is not the approved revision
        both = {**self.new, 'grouped_roles': ['studio', 'studio_fifth']}
        for role, (p, d) in self.contracts.items():
            d['variant_group'] = both
            p.write_text(json.dumps(d))
        self.new = both
        self.receipt()
        with self.assertRaisesRegex(ValueError, 'only grouped role'):
            self.check()

    def test_every_other_difference_still_fails(self):
        self.receipt()
        p, d = self.contracts['studio_fifth']
        # new siblings that disagree with each other
        third = {**self.new, 'variants': self.new['variants'][:1] + [self.original['variants'][1]]}
        p.write_text(json.dumps({**d, 'variant_group': third}))
        with self.assertRaisesRegex(ValueError, 'one group per product set'):
            self.check('studio')
        p.write_text(json.dumps(d))
        # a third group in immutable history
        other = self.root / 'other/requests/img-x/request.json'
        other.parent.mkdir(parents=True)
        other.write_text(json.dumps({'job': JOB, 'variant_group': third}))
        with self.assertRaisesRegex(ValueError, 'one group per product set'):
            self.check('studio')
        other.unlink()
        # an unlisted or edited contract
        q, e = self.contracts['studio']
        edited = {**e, 'palette': ['changed']}
        q.write_text(json.dumps(edited))
        with self.assertRaisesRegex(ValueError, 'not a contract listed'):
            vg.check_siblings(edited, self.root, q)

    def test_receipt_rechecks_focus_availability_identities_and_job(self):
        for change, message in [({'focus': 'v3'}, 'adopted focus'),
                                ({'variant_identity_sha256': {'v1': '0' * 64, 'v3': '0' * 64}}, 'adopted focus'),
                                ({'availability_sha256': '0' * 64}, 'adopted focus'),
                                ({'new_group_sha256': '1' * 64}, 'not the new group'),
                                ({'job': '2026-10-24-midday'}, 'not an exact'),
                                ({'extra': True}, 'not an exact')]:
            with self.subTest(change=list(change)):
                self.receipt(**change)
                with self.assertRaisesRegex(ValueError, message):
                    self.check()
        # an original that is not exactly the receipt's original, or a changed kept identity, still fails
        self.receipt(original_group_sha256='2' * 64)
        with self.assertRaisesRegex(ValueError, 'one group per product set'):
            self.check()

    def test_other_jobs_never_consult_a_receipt(self):
        self.receipt()
        for job in ('2026-10-19-midday', '2026-10-25-morning'):
            p, d = self.contracts['studio']
            moved = {**d, 'job': job}
            (self.root / 'old/requests/img-old/request.json').write_text(
                json.dumps({'job': job, 'variant_group': self.original}))
            with self.assertRaisesRegex(ValueError, 'one group per product set'):
                vg.check_siblings(moved, self.root, p)


if __name__ == '__main__':
    unittest.main()

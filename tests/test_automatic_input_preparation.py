"""automatic-input-copies-r1 in ordinary fresh preparation: image_request.prepare derives and stages once.

The real prepare -> build_request -> input_sheets route runs; only prerequisites independent of input preparation
(production scope, run/profile/brief/studio gates, framing guide, drive review, closed-box review, prompt text and
durable usage writing) are stubbed. First-try identity checks, variant sources, sibling checks, the count gate,
staging and read-only replay run for real on small fixtures."""
import hashlib, json, sys, tempfile, unittest
from contextlib import ExitStack
from pathlib import Path
from unittest.mock import patch
from PIL import Image
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import image_request as request
import input_sheets as sheets
import primary_object_generation as gen
from tests.test_automatic_input_copies import policy, tree
from tests.test_automatic_input_copies import ANTIGONA  # valid-profile Antigona-shaped fixture
from tests.test_input_copies import authorize, grouped
from tests.test_input_sheets import IDENTITY_ONLY
from tests.test_variant_group import FRAMING, LIMITS, NAME

SMALL = [[(None, (10, 10))], [(None, (12, 10))], [(None, (10, 12))]]  # 3 originals + creative + guide = 5


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def fresh(root, spec=ANTIGONA, role='hero'):
    """A fresh first-try grouped contract with a real creative original and a real guide file."""
    path, d = grouped(root, spec, role, fmt='PNG')
    Image.new('RGB', (16, 12), (40, 80, 120)).save(root / 'original.png')
    Image.new('RGB', (16, 12), (1, 2, 3)).save(root / 'guide.png')
    d['research_references'][0]['sha256'] = sha(root / 'original.png')
    d['first_try_workflow_revision'] = 'first-try-workflow-r1'
    (root / 'inventory.json').write_text('{}')
    d['drive_reference_review'] = {**d['drive_reference_review'], 'inventory_path': 'inventory.json'}
    d['inspiration_selection'] = {'manifest_path': 'selection.json'}  # validated by the stubbed selection gate
    path.write_text(json.dumps(d))
    return path, d


def gates(root, stack, fail_late=None):
    guide = ({'path': 'guide.png', 'sha256': sha(root / 'guide.png'), 'use': 'composition_guide_only', 'identity_authority': False},
             '', {'revision': gen.GUIDE_REVISION})
    for target, kwargs in [
            ('image_set_direction.validate_scene_contract_r3', {'side_effect': lambda p, **k: json.loads(Path(p).read_text())}),
            ('production_scope.require_new_production', {}), ('photo_set.require_next_run_contract', {}),
            ('source_identity_completion.require_fresh', {}),
            ('source_brief_props.require_current', {}), ('studio_set.require_new', {}),
            ('generation_framing.validate', {'return_value': guide}), ('drive_reference_review.validate', {'return_value': []}),
            ('inspiration_selection.write_usage', {}), ('inspiration_selection.prompt_section', {'return_value': ''}),
            ('inspiration_selection.validate_generation_selection', {'return_value': {'generation_event_id': 'event-0000000001'}}), ('primary_object_generation.prompt', {'return_value': 'compiled'}),
            ('primary_object_generation.validate_contract', {}),
            ('fourth_closed_box_qa.validate_preparation', {'side_effect': fail_late} if fail_late else {})]:
        stack.enter_context(patch(target, **kwargs))
    stack.enter_context(patch.object(request, 'validate_new_direct_profile'))
    stack.enter_context(patch.object(request, 'compile_prompt', return_value='staging'))


class AutomaticPreparationTests(unittest.TestCase):
    def project(self):
        td = tempfile.TemporaryDirectory()
        self.addCleanup(td.cleanup)
        return Path(td.name)

    def prepare(self, root, path, fail_late=None):
        with ExitStack() as stack:
            gates(root, stack, fail_late)
            return request.prepare(path, root=root, reference_run='run-1')

    def verify(self, root, record):
        with ExitStack() as stack:
            gates(root, stack)
            return request._strict_verify_request(record, root)

    def test_oversized_grouped_role_is_staged_derived_and_prepared_automatically(self):
        root = self.project()
        path, d = fresh(root)
        policy(root)
        source = path.read_bytes()
        record_path = self.prepare(root, path)
        record = json.loads(record_path.read_text())
        self.assertEqual(path.read_bytes(), source)  # the source draft is never written
        derived = root / record['contract']['path']
        self.assertEqual(derived.parent, path.parent)  # beside its source: every relative reference keeps its meaning
        self.assertEqual(derived.name, f'contract.{sheets.AUTO_REVISION}-{sha(path)[:12]}.json')
        marked = json.loads(derived.read_text())
        self.assertEqual({k: v for k, v in marked.items() if k != 'input_sheets'}, json.loads(source))
        self.assertEqual(record['input_sheets'], marked['input_sheets'])
        self.assertEqual(marked['input_sheets']['choice'], {'strategy': 'native', 'max_edge': None})
        folder = path.parent / 'input-auto' / f'contract-{sha(path)[:12]}'
        receipt = json.loads((folder / 'derivation.json').read_text())
        self.assertEqual((receipt['source'], receipt['derived']),
                         ({'path': 'contract.json', 'sha256': sha(path)}, {'path': derived.name, 'sha256': sha(derived)}))
        self.assertEqual(receipt['marker'], marked['input_sheets'])
        # five inputs: three sheets, the creative original, then the guide; every original of every variant mapped
        self.assertEqual([x['use'] for x in record['model_inputs']], IDENTITY_ONLY)
        self.assertEqual([x['path'] for x in record['model_inputs'][3:]], ['original.png', 'guide.png'])
        sent = sorted(t['sha256'] for x in record['model_inputs'] for t in x.get('tiles', ()))
        self.assertEqual(sent, sorted(x['sha256'] for x in d['product_inputs']))
        self.assertIn(sheets.clause(marked, record['model_inputs']),
                      gen.prompt({**marked, **LIMITS}, NAME, record['model_inputs'], FRAMING).splitlines())
        # verification re-derives the identical record and writes nothing
        before = tree(root)
        verified, _ = self.verify(root, record_path)
        self.assertEqual(verified['request_id'], record['request_id'])
        self.assertEqual(tree(root), before)
        # a second preparation reuses the verified bundle and meets request immutability; nothing is restaged
        with self.assertRaisesRegex(ValueError, 'already exists; requests are immutable'):
            self.prepare(root, path)
        self.assertEqual(tree(root), before)

    def test_copies_strategy_runs_through_preparation_with_a_reduced_cap(self):
        root = self.project()
        path, d = fresh(root)
        policy(root)
        native = max(sheets._plan(d, path, root)['decision']['native_sheet_pixels'])
        with patch.object(sheets, 'AUTO_SHEET_PIXELS', native // 2):
            record = json.loads(self.prepare(root, path).read_text())
            self.assertEqual(record['input_sheets']['choice']['strategy'], 'copies')
            self.assertEqual({x.get('input_strategy') for x in record['model_inputs'][:3]}, {'copies'})
            self.assertEqual(len(record['model_inputs']), 5)

    def test_without_the_adopted_policy_preparation_is_unchanged_and_fails_the_count_honestly(self):
        root = self.project()
        path, _ = fresh(root)
        before = tree(root)
        with patch.object(sheets, '_plan', side_effect=AssertionError('no automatic decision without the policy')):
            with self.assertRaisesRegex(ValueError, '37 model inputs exceed the image tool limit of 5; never drop'):
                self.prepare(root, path)
        self.assertEqual({k: v for k, v in tree(root).items() if not k.startswith('data/state/')}, before)

    def test_direct_focus_and_existing_markers_keep_their_routes(self):
        root = self.project()
        path, _ = fresh(root, SMALL)
        policy(root)
        record = json.loads(self.prepare(root, path).read_text())
        self.assertEqual((record['contract']['path'], 'input_sheets' in record), ('contract.json', False))
        self.assertFalse((root / 'input-auto').exists())
        # focus roles are not covered: the historical count refusal stands and nothing is staged
        root = self.project()
        path, _ = fresh(root, role='studio')
        policy(root)
        with self.assertRaisesRegex(ValueError, 'model inputs exceed the image tool limit of 5'):
            self.prepare(root, path)
        self.assertFalse((root / 'input-auto').exists())
        # an explicitly scoped marker stays on its own route, never re-routed or re-derived
        root = self.project()
        path, d = fresh(root)
        policy(root)
        d['input_sheets'] = sheets.stage_copies(path, root, authorize(root, d), 256, root / 'copies-out')
        path.write_text(json.dumps(d))
        record = json.loads(self.prepare(root, path).read_text())
        self.assertEqual((record['contract']['path'], record['input_sheets']['revision']), ('contract.json', sheets.COPY_REVISION))
        self.assertFalse((root / 'input-auto').exists())

    def test_a_source_already_pinned_by_an_immutable_request_is_never_switched(self):
        root = self.project()
        path, _ = fresh(root)
        policy(root)
        old = path.parent / 'requests' / 'img-old' / 'request.json'
        old.parent.mkdir(parents=True)
        old.write_text(json.dumps({'schema': request.REQUEST_SCHEMA, 'contract': {'path': 'contract.json', 'sha256': sha(path)}}))
        before = tree(root)
        with self.assertRaisesRegex(ValueError, 'model inputs exceed the image tool limit of 5'):
            self.prepare(root, path)
        self.assertEqual({k: v for k, v in tree(root).items() if not k.startswith('data/state/reference-selection')},
                         {k: v for k, v in before.items() if not k.startswith('data/state/reference-selection')})
        self.assertFalse((root / 'input-auto').exists())

    def test_first_try_identity_still_refuses_before_any_staging(self):
        root = self.project()
        path, d = fresh(root)
        policy(root)
        registry = root / 'data/state/first-try-generation-attempts.json'
        registry.write_text(json.dumps({'revision': 'first-try-generation-attempts-r1',
                                        'attempts': [{'job': d['job'], 'role': d['role'], 'request_id': 'img-earlier'}]}))
        with self.assertRaisesRegex(ValueError, 'Photograph already attempted'):
            self.prepare(root, path)
        self.assertFalse((root / 'input-auto').exists())
        # additional-generation contracts are held explicitly, never derived under a changing request id
        root = self.project()
        path, d = fresh(root)
        policy(root)
        d['additional_generation_request_identity'] = 'authority-excluded-request-id-r1'
        path.write_text(json.dumps(d))
        with patch('first_try_generation.require_new'):
            with self.assertRaisesRegex(ValueError, 'does not derive additional-generation contracts'):
                self.prepare(root, path)
        self.assertFalse((root / 'input-auto').exists())

    def test_failures_publish_no_request_derived_contract_or_staged_inputs(self):
        def corrupt(root, path, d):
            (root / d['product_inputs'][2]['path']).write_bytes(b'changed')

        def invalid_policy(root, path, d):
            policy(root, scope={**sheets.AUTO_SCOPE, 'sheet_max_pixels': 1})

        for name, damage, late, message in [
                ('corrupt original', corrupt, None, 'changed|sha256|bytes'),
                ('invalid policy', invalid_policy, None, 'standing policy'),
                ('late gate', None, ValueError('closed-box review missing'), 'closed-box review missing')]:
            with self.subTest(name=name):
                root = self.project()
                path, d = fresh(root)
                policy(root)
                if damage:
                    damage(root, path, d)
                source = path.read_bytes()
                with self.assertRaisesRegex(ValueError, message):
                    self.prepare(root, path, fail_late=late)
                self.assertEqual(path.read_bytes(), source)
                self.assertEqual(sorted(p.name for p in (root / 'input-auto').iterdir()) if (root / 'input-auto').exists() else [], [])
                self.assertEqual([p.name for p in root.glob('contract.*.json')], [])
                self.assertFalse((root / 'requests').exists())

    def test_incomplete_or_tampered_bundles_hold_without_overwriting(self):
        for name in ('receipt removed', 'derived edited', 'derived and receipt forged', 'stale claim'):
            with self.subTest(name=name):
                root = self.project()
                path, _ = fresh(root)
                policy(root)
                derived, folder = sheets._names(path, path.read_bytes())
                if name == 'stale claim':
                    folder.parent.mkdir(parents=True)
                    (folder.parent / (folder.name + '.staging-lock')).write_text('')
                else:
                    with patch.object(sheets, 'rollback'):  # keep the bundle of a failed preparation for this check
                        with self.assertRaises(ValueError):
                            self.prepare(root, path, fail_late=ValueError('stop before the request'))
                    if name == 'receipt removed':
                        (folder / 'derivation.json').unlink()
                    elif name == 'derived edited':
                        derived.write_text(derived.read_text().replace('"role"', '"role" ', 1))
                    else:  # a consistent receipt cannot launder a derived contract that is more than source + marker
                        forged = {**json.loads(derived.read_text()), 'palette': ['forged']}
                        derived.write_text(json.dumps(forged, ensure_ascii=False, indent=2) + '\n')
                        r = json.loads((folder / 'derivation.json').read_text())
                        r['derived']['sha256'] = sha(derived)
                        (folder / 'derivation.json').write_text(json.dumps(r))
                before = tree(root)
                with self.assertRaisesRegex(ValueError, 'incomplete or inconsistent; root reconciles'):
                    self.prepare(root, path)
                self.assertEqual({k: v for k, v in tree(root).items() if 'reference-selection' not in k},
                                 {k: v for k, v in before.items() if 'reference-selection' not in k})
                self.assertFalse((path.parent / 'requests').exists())

    def test_rollback_removes_only_objects_it_created(self):
        root = self.project()
        mine, other = root / 'mine', root / 'other'
        mine.mkdir()
        other.write_text('foreign')
        created = [(mine, sheets._identity(mine)), (other, (0, 0))]
        sheets.rollback(created)
        self.assertFalse(mine.exists())
        self.assertEqual(other.read_text(), 'foreign')


if __name__ == '__main__':
    unittest.main()

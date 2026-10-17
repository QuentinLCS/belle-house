"""bracelet-body-components-r1 tests (authored by claude-opus-5-5), portable across locations.

Code under test (BELLE_BRACELET_CODE):
  installed (default)  the repo's scripts/ (the merged runtime)
  snapshot             framing-wording-r1/snapshot/scripts first, then the repo's scripts/
  <path>               an explicit scripts directory first, then the repo's scripts/
Repo root: BELLE_ROOT, else the nearest ancestor of this file holding scripts/image_request.py and AGENTS.md.
Fixtures always live at <root>/outputs/rolling-20261013/2026-10-23-midday/preparation, wherever this file is.
Read-only: build_request and strict request verification write nothing.

  .venv/bin/python -m unittest -v tests/test_bracelet_primary_wording.py
  BELLE_BRACELET_CODE=snapshot .venv/bin/python -m unittest -v tests/test_bracelet_primary_wording.py
"""
import copy
import difflib
import hashlib
import json
import os
import sys
import unittest
from pathlib import Path


def _repo_root():
    explicit = os.environ.get('BELLE_ROOT')
    if explicit:
        root = Path(explicit).resolve()
        if not (root / 'scripts/image_request.py').is_file():
            raise RuntimeError(f'BELLE_ROOT={explicit} has no scripts/image_request.py')
        return root
    for parent in Path(__file__).resolve().parents:
        if (parent / 'scripts/image_request.py').is_file() and (parent / 'AGENTS.md').is_file():
            return parent
    raise RuntimeError('Cannot locate the Belle House repo root from this test file; set BELLE_ROOT')


ROOT = _repo_root()
PREP = ROOT / 'outputs/rolling-20261013/2026-10-23-midday/preparation'
WORDING = PREP / 'framing-wording-r1'
SNAP = WORDING / 'snapshot'
for fixture in (PREP / 'final-coordinator-handoff.PROPOSAL.json', PREP / 'contracts-r2', WORDING / 'baseline.json', SNAP / 'scripts'):
    if not fixture.exists():  # production artifacts (gitignored outputs/) are absent from a fresh clone
        raise unittest.SkipTest(f'Missing production fixture {fixture}')
MODE = os.environ.get('BELLE_BRACELET_CODE', 'installed')
CODE = {'installed': ROOT / 'scripts', 'snapshot': SNAP / 'scripts'}.get(MODE) or Path(MODE).resolve()
if not (CODE / 'primary_object_generation.py').is_file() or not (CODE / 'image_request.py').is_file():
    raise RuntimeError(f'BELLE_BRACELET_CODE={MODE} does not name a scripts directory with both modules')
for path in dict.fromkeys((str(ROOT / 'scripts'), str(CODE))):  # code under test ends up first
    if path in sys.path:
        sys.path.remove(path)
    sys.path.insert(0, path)
for name in ('image_request', 'primary_object_generation'):
    loaded = sys.modules.get(name)
    if loaded is not None and Path(loaded.__file__).resolve().parent != CODE.resolve():
        raise RuntimeError(f'{name} already imported from {loaded.__file__}; run this test file in its own process')

import image_request  # noqa: E402
import primary_object_generation as pog  # noqa: E402

ROLES = ('hero', 'studio', 'extra', 'studio_alt', 'studio_fifth')
OLD = 'complete bracelet body and defining chain'
NEW = 'complete bracelet body and authentic components'
HANDOFF = PREP / 'final-coordinator-handoff.PROPOSAL.json'
HANDOFF_SHA = '93e3de7cc07060e83d6f70837cadea7d3d3242439e701945693330c578c7cf31'
HISTORICAL = ROOT / 'outputs/rolling-20261013/lv-hidden-component-schema-investigation/author-r1/baseline.json'
GUIDE_PNG_SHA = '3708b50f4d69b2a405a469f08a481efe3b690c4edd1af2cf34a52585c76f215e'
LV_WORDS = {'hero': 129, 'studio': 149, 'extra': 124, 'studio_alt': 122, 'studio_fifth': 121}


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def load(path):
    return json.loads(Path(path).read_text())


def r2(role):
    return PREP / 'contracts-r2' / f'{role}.json'


def r3(role):
    return PREP / 'contracts-r3-wording' / f'{role}.json'


class Isolation(unittest.TestCase):
    def test_snapshot_modules_are_loaded(self):
        for module in (image_request, pog):
            self.assertEqual(Path(module.__file__).resolve().parent, CODE.resolve(), f'{MODE}: {module.__file__}')

    def test_patch_is_exactly_scoped(self):
        pins = {f['path']: f['sha256'] for f in load(WORDING / 'baseline.json')['files']}
        expected = {
            'primary_object_generation.py': (
                ["    adaptation(d);boxed_group(d);lighting(d);closure(d);physical(d)",
                 "    if kind=='jewelry' and cfg.get('kind')=='bracelet':primary='complete bracelet body and defining chain'"],
                ["# Opt-in bracelet-body-components-r1: a sourced bracelet's protected item names no chain or other part;",
                 "# absent marker keeps the historical bracelet line, prompts, request bodies and ids byte-identical.",
                 "BRACELET='bracelet-body-components-r1'",
                 "BRACELET_PRIMARY='complete bracelet body and authentic components'",
                 "def bracelet_primary(d):",
                 "    if 'bracelet_primary_revision' not in d:return False",
                 "    require(d['bracelet_primary_revision']==BRACELET,'unsupported bracelet_primary_revision')",
                 "    cfg=(d.get('jewelry_identity') or {}).get('jewelry_configuration') or {}",
                 "    require(d.get('product_type')=='jewelry' and cfg.get('kind')=='bracelet','bracelet primary wording applies only to sourced bracelet jewelry')",
                 "    require(bool(adaptation(d)),'bracelet primary wording requires creative adaptation')",
                 "    return True",
                 "    adaptation(d);boxed_group(d);lighting(d);closure(d);physical(d);bracelet_primary(d)",
                 "    if kind=='jewelry' and cfg.get('kind')=='bracelet':primary=BRACELET_PRIMARY if bracelet_primary(d) else 'complete bracelet body and defining chain'"]),
            'image_request.py': (
                [],
                ["    if 'bracelet_primary_revision' in d and 'framing_policy_revision' not in d:",
                 "        raise ValueError('bracelet_primary_revision compiles only through primary-object generation')"]),
        }
        for name, (removed, added) in expected.items():
            # Proof of the reviewed patch: pinned preimage vs reviewed snapshot, exactly these lines.
            before = WORDING / f'{name}.before'
            self.assertEqual(sha(before), pins[f'scripts/{name}'])
            diff = list(difflib.ndiff(before.read_text().splitlines(), (SNAP / 'scripts' / name).read_text().splitlines()))
            self.assertEqual([x[2:] for x in diff if x.startswith('- ')], removed, name)
            self.assertEqual([x[2:] for x in diff if x.startswith('+ ') and x[2:].strip()], added, name)
            # Code under test carries the reviewed hunks (not a full-file diff: parallel edits elsewhere are allowed).
            lines = (CODE / name).read_text().splitlines()
            for line in added:
                self.assertIn(line, lines, f'{CODE / name} lacks reviewed line: {line}')
            for line in removed:
                self.assertNotIn(line, lines, f'{CODE / name} still has replaced line: {line}')


class LVFive(unittest.TestCase):
    """Real compiler on the five LV contracts: first line is the only delta, all within budget."""

    @classmethod
    def setUpClass(cls):
        assert sha(HANDOFF) == HANDOFF_SHA, 'final coordinator handoff changed'
        cls.pins = load(HANDOFF)['contracts']
        cls.built = {}
        for role in ROLES:
            assert sha(r2(role)) == cls.pins[role]['sha256'], f'{role}: contracts-r2 changed'
            assert r3(role).is_file(), 'run tools/make_r3_wording.py first'
            cls.built[role] = (image_request.build_request(r2(role), ROOT), image_request.build_request(r3(role), ROOT))

    def test_copies_add_only_the_marker(self):
        for role in ROLES:
            marked = load(r3(role))
            self.assertEqual(marked.pop('bracelet_primary_revision'), 'bracelet-body-components-r1')
            self.assertEqual(marked, load(r2(role)), role)

    def test_unmarked_prompts_unchanged_by_snapshot(self):
        for role in ROLES:
            prompt = self.built[role][0][1]
            self.assertEqual(prompt, (PREP / 'dry-run-r2' / f'{role}.prompt.txt').read_text(), role)
            self.assertIn(OLD, prompt.splitlines()[0])

    def test_marked_first_line_only_delta(self):
        for role in ROLES:
            (old_body, old, _, _), (new_body, new, _, _) = self.built[role]
            old_lines, new_lines = old.splitlines(), new.splitlines()
            self.assertEqual(new_lines[0], old_lines[0].replace(OLD, NEW), role)
            self.assertNotIn('chain', new_lines[0], role)
            self.assertEqual(new_lines[1:], old_lines[1:], role)
            self.assertEqual(len(new.split()), len(old.split()), role)
            self.assertEqual(len(new.split()), LV_WORDS[role], role)
            self.assertLessEqual(len(new.split()), 150, role)
            self.assertEqual(new_body['model_inputs'], old_body['model_inputs'], role)
            self.assertLessEqual(len(new_body['model_inputs']), 5, role)
            self.assertEqual(new_body['framing_guidance'], old_body['framing_guidance'], role)
        studio = self.built['studio'][1][1]
        self.assertIn("every variant's " + NEW, studio.splitlines()[0])
        self.assertIn(pog.HIDDEN_FASTENING_LINE, studio.splitlines())
        for role in ('hero', 'extra', 'studio_alt', 'studio_fifth'):
            self.assertNotIn(pog.HIDDEN_FASTENING_LINE, self.built[role][1][1].splitlines(), role)

    def test_guide_bytes_and_metadata_unchanged(self):
        for role in ROLES:
            old, new = load(r2(role)), load(r3(role))
            self.assertEqual(pog.validate_guide(new, r3(role), ROOT), pog.validate_guide(old, r2(role), ROOT), role)
            self.assertEqual(new['crop_guide'], old['crop_guide'], role)
        self.assertEqual(sha(PREP / 'guides/primary.png'), GUIDE_PNG_SHA)


class Misuse(unittest.TestCase):
    def marked(self):
        d = load(r2('hero'))
        d['bracelet_primary_revision'] = pog.BRACELET
        return d

    def test_absent_marker_is_false(self):
        self.assertFalse(pog.bracelet_primary(load(r2('hero'))))

    def test_wrong_value_rejected(self):
        d = self.marked()
        d['bracelet_primary_revision'] = 'bracelet-body-components-r2'
        with self.assertRaisesRegex(ValueError, 'unsupported bracelet_primary_revision'):
            pog.validate_contract(d)

    def test_non_bracelet_kinds_rejected(self):
        for kind in ('necklace', 'pendant', 'ring', 'earrings'):
            d = self.marked()
            d['jewelry_identity']['jewelry_configuration']['kind'] = kind
            with self.assertRaisesRegex(ValueError, 'only to sourced bracelet jewelry'):
                pog.bracelet_primary(d)
        for product_type in ('perfume', 'handbag'):
            d = self.marked()
            d['product_type'] = product_type
            with self.assertRaisesRegex(ValueError, 'only to sourced bracelet jewelry'):
                pog.bracelet_primary(d)

    def test_requires_creative_adaptation(self):
        d = self.marked()
        d.pop('creative_adaptation_revision')
        with self.assertRaisesRegex(ValueError, 'requires creative adaptation'):
            pog.bracelet_primary(d)

    def test_historical_nonprimary_compile_rejects_marker(self):
        """A marked contract outside primary-object generation fails loudly, never silently ignored."""
        base = load(r2('hero'))
        for key in ('framing_policy_revision', 'creative_adaptation_revision', 'lighting_choice_revision',
                    'physical_direction_revision', 'physical_direction', 'variant_group', 'input_sheets'):
            base.pop(key, None)
        original = image_request.direction.validate_scene_contract_r3
        try:
            for marked, expect in ((True, True), (False, False)):
                d = copy.deepcopy(base)
                if marked:
                    d['bracelet_primary_revision'] = pog.BRACELET
                image_request.direction.validate_scene_contract_r3 = lambda *a, _d=d, **k: _d
                try:
                    image_request.build_request(r2('hero'), ROOT)
                    message = ''
                except Exception as error:  # the unmarked control may fail later for unrelated reasons
                    message = str(error)
                self.assertEqual('bracelet_primary_revision compiles only' in message, expect, message)
        finally:
            image_request.direction.validate_scene_contract_r3 = original


class Historical(unittest.TestCase):
    def test_fifteen_prepared_requests_strictly_reverify_unchanged(self):
        prepared = load(HISTORICAL)['prepared_requests']
        self.assertEqual(len(prepared), 15)
        for item in prepared:
            request, prompt = ROOT / item['path'], ROOT / item['prompt_path']
            self.assertEqual(sha(request), item['sha256'], item['path'])
            self.assertEqual(sha(prompt), item['prompt_sha256'], item['path'])
            record, contract = image_request._strict_verify_request(request, ROOT)
            self.assertNotIn('bracelet_primary_revision', contract)
            self.assertEqual(record['request_id'], load(request)['request_id'])


if __name__ == '__main__':
    unittest.main()

"""tools/family.py lineage for the 2026-10-26-midday normal bag family: r140 chains and the one explicit attempt.

Uses the package's real bound chains, failed identity gates and staged explicit-r1 contracts (read-only); forged
explicit authorities live in a temp directory and are pinned by absolute path. Skips when the gitignored package
data is absent. Run from the repo root: .venv/bin/python -m unittest tests.test_bisou_family_lineage
"""
import copy
import hashlib
import importlib.util
import json
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PKG = ROOT / 'outputs/bisou-normal-workflow-20261019'
sys.path.insert(0, str(ROOT / 'scripts'))
ROLES = ('hero', 'extra', 'studio_alt', 'studio', 'studio_fifth')
REPORT = PKG / 'validation/explicit-r1-report.json'


def load_family():
    spec = importlib.util.spec_from_file_location('bisou_family', PKG / 'tools/family.py')
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@unittest.skipUnless(REPORT.is_file() and (PKG / 'tools/family.py').is_file(), 'needs the gitignored Bisou package')
class ExplicitLineage(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.family = load_family()
        cls.report = json.loads(REPORT.read_text())['roles']

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.tmp = Path(tmp.name)

    def authority(self, which, **change):
        doc = json.loads((ROOT / self.report[which]['authority_proposal']['path']).read_text())
        doc.update(change)
        p = self.tmp / f'{which}-{len(list(self.tmp.iterdir()))}.json'
        p.write_text(json.dumps(doc))
        return {'path': str(p), 'sha256': hashlib.sha256(p.read_bytes()).hexdigest()}

    def contract(self, role, pin, **change):
        d = json.loads((ROOT / self.report[role]['contract']['path']).read_text())
        d['additional_generation_authorization'] = pin
        d.update(change)
        return d

    def run_lineage(self, role, d, request_id=None):
        rid = self.report[role]['request_id'] if request_id is None else request_id
        return self.family.lineage(role, d, PKG / f'contracts/{role}.json', request_id=rid)

    def refused(self, role, d, message, request_id=None):
        with self.assertRaises(SystemExit) as caught:
            self.run_lineage(role, d, request_id)
        self.assertIn(message, str(caught.exception))

    def test_staged_explicit_attempt_of_every_role_reaches_its_original(self):
        for role in ROLES:
            with self.subTest(role):
                self.assertIsNone(self.run_lineage(role, self.contract(role, self.authority(role))))

    def test_wrong_job_role_or_attempt_shape_is_refused(self):
        bad = {'other role': {'role': 'extra'}, 'other job': {'job': '2026-10-28-midday'},
               'not explicit': {'explicit_user_request': False}, 'two attempts': {'additional_attempts': 2},
               'bool attempts': {'additional_attempts': True}, 'empty basis': {'authorization_basis': ' '},
               'extra key': {'note': 'x'}}
        for name, change in bad.items():
            with self.subTest(name):
                self.refused('hero', self.contract('hero', self.authority('hero', **change)),
                             'not one explicit user-requested attempt of this photograph')

    def test_authority_for_another_request_is_refused(self):
        rid = self.report['hero']['request_id']
        self.refused('hero', self.contract('hero', self.authority('hero', request_id='img-x')), 'names another request')
        self.refused('hero', self.contract('hero', self.authority('hero')), 'names another request', request_id='img-y')
        self.refused('hero', self.contract('hero', self.authority('hero')), 'names another request', request_id='')
        self.assertIsNone(self.run_lineage('hero', self.contract('hero', self.authority('hero')), request_id=rid))

    def test_changed_identity_or_input_route_is_refused(self):
        d = self.contract('hero', self.authority('hero'))
        identity = copy.deepcopy(d['handbag_identity'])
        identity['colour'] = 'Gold'
        self.refused('hero', {**d, 'handbag_identity': identity}, 'changed the adopted handbag identity')
        self.refused('hero', {**d, 'input_sheets': {**d['input_sheets'], 'revision': 'authentic-input-sheets-r1'}},
                     'authentic-input-sheets route')

    def test_predecessor_must_be_a_failed_attempt_of_this_photograph(self):
        passing = PKG / 'gate/hero.r2.gate.json'   # an older passing record of the same master: never usable
        self.refused('hero', self.contract('hero', self.authority('hero', failed_gate={
            'path': str(passing.relative_to(ROOT)), 'sha256': hashlib.sha256(passing.read_bytes()).hexdigest()})),
            'names a gate that did not fail')
        extra_gate = self.report['extra']['failed_gate']
        self.refused('hero', self.contract('hero', self.authority('hero', failed_gate=extra_gate)),
                     'does not follow its failed attempt')
        # the failed attempt's own authority must be pinned exactly (studio follows its r140 chain attempt)
        self.refused('studio', self.contract('studio', self.authority('studio', previous_authorization=None)),
                     'does not follow its failed attempt')
        self.refused('hero', self.contract('hero', self.authority('hero', previous_authorization=
                     self.report['studio']['previous_authorization'])), 'does not follow its failed attempt')

    def test_explicit_link_only_at_the_head(self):
        """A missing pin is refused, and an explicit authority one link below the head is not an r140 link."""
        from unittest.mock import patch
        d = self.contract('studio', self.authority('studio'))
        self.refused('studio', {k: v for k, v in d.items() if k != 'additional_generation_authorization'},
                     'has no additional_generation_authorization')
        r140 = self.tmp / 'r140.json'
        r140.write_text(json.dumps({'revision': 'identity-gate-regeneration-r1', 'job': '2026-10-26-midday',
                                    'role': 'studio', 'failed_gate': {'path': 'unused', 'sha256': '0' * 64}}))
        head = {**d, 'additional_generation_authorization': {
            'path': str(r140), 'sha256': hashlib.sha256(r140.read_bytes()).hexdigest()}}
        below = d   # its authority is explicit
        gate = {'status': 'fail', 'job': '2026-10-26-midday', 'role': 'studio', 'request_id': 'r1',
                'binding': {'path': 'unused'}}
        previous = {'contract_path': 'not-the-original', 'contract_sha256': '0' * 64, 'request_id': 'r1',
                    'contract': below}
        with patch('identity_gate.load', return_value=gate), patch('image_request.verify_chain', return_value=previous):
            with self.assertRaises(SystemExit) as caught:
                self.family.lineage('studio', head, PKG / 'contracts/studio.json')
        self.assertIn('not an identity-gate regeneration', str(caught.exception))


@unittest.skipUnless((PKG / 'tools/family.py').is_file(), 'needs the gitignored Bisou package')
class R140LineageUnchanged(unittest.TestCase):
    def test_executed_r140_chains_still_reach_their_originals(self):
        family = load_family()
        for role, name in (('studio', 'studio.r140-chain.json'), ('studio', 'studio.r140-a2.json'),
                           ('studio_fifth', 'studio_fifth.r140-a2.json')):
            with self.subTest(name):
                d = json.loads((PKG / 'contracts' / name).read_text())
                self.assertIsNone(family.lineage(role, d, PKG / f'contracts/{role}.json'))

    def test_r140_link_for_another_role_is_refused(self):
        family = load_family()
        d = json.loads((PKG / 'contracts/studio.r140-chain.json').read_text())
        with self.assertRaises(SystemExit):
            family.lineage('studio_fifth', d, PKG / 'contracts/studio_fifth.json')


if __name__ == '__main__':
    unittest.main()

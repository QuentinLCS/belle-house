"""creative-replacement-r2: an exact sparse-scent studio audit plus the existing one-request authority."""
import json
import tempfile
import unittest
from pathlib import Path

from tests import image_fixtures as fx
from tests.test_creative_replacement import RETAINED
from tests.test_five_photo_sets import FIVE
import creative_replacement as cr
import first_try_generation as ftg
import image_set_direction as direction

BRIGHT, VANILLA = '2026-10-12-morning', '2026-10-13-evening'
ALLOCATIONS = {BRIGHT: ['extra', 'studio_alt'], VANILLA: ['studio', 'studio_alt']}
FINDING = 'Builds dense varied clusters of the named physical notes around the bottle base and set.'


def audited(job, role, prefix, digit):
    return {'job': job, 'role': role, 'photo_prefix': prefix, 'remote_id': f'remote-{job}-{role}',
            'current_native_square_sha256': digit * 64, 'receipt_match': True,
            'receipts': [{'transfer_id': f'transfer-{job}-{role}', 'slot': f'{role}:square', 'sha256': digit * 64,
                          'status': 'cloud_verified', 'remote_id': f'remote-{job}-{role}'}],
            'classification': 'replace_once_richer_physical_notes',
            'recommended_notes': [{'id': f'{job}-top-{n}', 'name': n, 'source_id': 'fragrantica-full'} for n in 'ab'],
            'proposed_product_ingredient_roles': ALLOCATIONS[job]}


AUDIT = {'revision': cr.AUDIT_REVISION, 'replacement_count': 3, 'affected_products': 2, 'quality_pass_claimed': False,
         'replacements': [audited(BRIGHT, 'extra', '03', 'a'), audited(VANILLA, 'studio', '02', 'b'),
                          audited(VANILLA, 'studio_alt', '04', 'c')],
         'allocations': ALLOCATIONS}


class CreativeReplacementR2Tests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(); self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name).resolve(); fx.config(self.root); fx.ledger(self.root, [])
        self.report = fx.write_json(self.root / 'evidence/sparse-audit.json', AUDIT)

    def marker(self, job=BRIGHT, role='extra', **over):
        audit = json.loads(self.report.read_text())
        photos = {a['role']: {'photo_prefix': a['photo_prefix'], 'remote_id': a['remote_id'],
                              'sha256': a['current_native_square_sha256'],
                              'transfer_ids': [x['transfer_id'] for x in a['receipts']],
                              'recommended_note_ids': [n['id'] for n in a['recommended_notes']]}
                  for a in audit['replacements'] if a['job'] == job}
        if role in photos:
            photos[role]['addresses_finding'] = FINDING
        return {'revision': cr.REVISION_R2, 'report': {'path': str(self.report), 'sha256': fx.sha(self.report)},
                'job': job, 'quality_pass_claimed': False, 'retained_axes_basis': cr.RETAINED_AXES_BASIS,
                'allocation': audit['allocations'][job], 'replacements': photos, **over}

    def authority(self, job, role, name='authority.json'):
        return {'path': name, 'sha256': fx.sha(fx.write_json(self.root / name, {
            'revision': 'explicit-additional-generation-r1', 'job': job, 'role': role, 'explicit_user_request': True,
            'additional_attempts': 1, 'request_id': f'img-{job}-{role}-000000000000',
            'authorization_basis': 'User authorized exactly ten sparse-ingredient studio replacements'}))}

    def contract(self, job=BRIGHT, role='extra', marker=None, variety=RETAINED, **kw):
        if 'additional_generation_authorization' not in kw:
            kw['additional_generation_authorization'] = self.authority(job, role)
        fields = {'creative_replacement': marker or self.marker(job, role), 'studio_ingredient_roles': ALLOCATIONS[job],
                  ftg.IDENTITY_FIELD: ftg.IDENTITY_REVISION, **kw}
        if marker is False:
            fields.pop('creative_replacement')
        return fx.r3_contract(self.root, job, role, revision='scene-contract-r5', posting_date=job[:10],
                              variety=variety, **fields)

    def check(self, path, check_week=True):
        return direction.validate_scene_contract_r3(path, root=self.root, check_week=check_week)

    def roles(self, path):
        return cr.validate(json.loads(Path(path).read_text()), path, root=self.root)

    def test_audited_target_exempts_only_retained_pairs(self):
        with self.assertRaisesRegex(ValueError, 'studio/studio_alt: need two typed'):
            self.check(self.contract(marker=False))
        path = self.contract(); self.check(path)
        self.assertEqual(self.roles(path), {'retained_roles': {'hero', 'studio', 'studio_alt', 'studio_fifth'},
                                            'planned_roles': {'extra'}})
        near = {**RETAINED, 'extra': {**RETAINED['studio'], 'setting_family': 'pale-silk-ledge'}}
        with self.assertRaisesRegex(ValueError, r'\bextra\b.*need two typed'):
            self.check(self.contract(variety=near))

    def test_same_product_second_replacement_stays_planned(self):
        with self.assertRaisesRegex(ValueError, 'studio/studio_alt: need two typed'):
            self.check(self.contract(VANILLA, 'studio'))
        path = self.contract(VANILLA, 'studio', variety=FIVE); self.check(path)
        self.assertEqual(self.roles(path)['planned_roles'], {'studio', 'studio_alt'})

    def test_rejects_unaudited_target_and_changed_copies(self):
        with self.assertRaisesRegex(ValueError, 'Replacement target and audited'):
            self.check(self.contract(BRIGHT, 'studio_alt'))
        forged = self.marker(BRIGHT, 'studio_alt')
        forged['replacements']['studio_alt'] = {**forged['replacements']['extra'], 'photo_prefix': '04',
                                                'addresses_finding': FINDING}
        with self.assertRaisesRegex(ValueError, 'audited replacements of this job'):
            self.check(self.contract(BRIGHT, 'studio_alt', marker=forged))
        changed = self.marker(); changed['replacements']['extra']['sha256'] = 'f' * 64
        with self.assertRaisesRegex(ValueError, 'differs from the audit'):
            self.check(self.contract(marker=changed))
        with self.assertRaisesRegex(ValueError, 'allocation differs from the audit'):
            self.check(self.contract(marker=self.marker(allocation=['extra']), studio_ingredient_roles=['extra']))

    def test_requires_the_existing_exact_authority(self):
        with self.assertRaisesRegex(ValueError, 'Exact input descriptor'):
            self.check(self.contract(additional_generation_authorization=None))
        with self.assertRaisesRegex(ValueError, ftg.IDENTITY_FIELD):
            self.check(self.contract(**{ftg.IDENTITY_FIELD: None}))
        with self.assertRaisesRegex(ValueError, 'Exact one-request'):
            self.check(self.contract(additional_generation_authorization=self.authority(BRIGHT, 'studio', 'foreign.json')))
        path = self.contract(); self.authority(BRIGHT, 'studio')  # pinned authority bytes change
        with self.assertRaisesRegex(ValueError, 'Missing/changed pinned input'):
            self.check(path)

    def test_report_pin_replay_and_pass_claim(self):
        path = self.contract(); self.report.write_text(self.report.read_text() + ' ')
        with self.assertRaisesRegex(ValueError, 'bytes changed'):
            self.check(path)
        path = self.contract(); self.report.unlink()
        self.check(path, check_week=False)  # immutable replay relies on the contract pin
        with self.assertRaisesRegex(ValueError, 'report missing'):
            self.check(path)
        fx.write_json(self.report, {**AUDIT, 'replacements': [{**AUDIT['replacements'][0], 'quality_pass_claimed': True},
                                                              *AUDIT['replacements'][1:]]})
        with self.assertRaisesRegex(ValueError, 'quality pass'):
            self.check(self.contract())

    def test_r1_never_accepts_an_r2_marker(self):
        with self.assertRaisesRegex(ValueError, 'needs exactly'):
            self.check(self.contract(marker=self.marker(revision=cr.REVISION)))
        with self.assertRaisesRegex(ValueError, 'needs exactly'):
            self.check(self.contract(marker={k: v for k, v in self.marker().items() if k != 'allocation'}))


if __name__ == '__main__':
    unittest.main()

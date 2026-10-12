"""creative-replacement-r3: an exact user-requested photograph audit plus the existing one-request authority."""
import json
import tempfile
import unittest
from pathlib import Path

from tests import image_fixtures as fx
from tests.test_creative_replacement import RETAINED
from tests.test_creative_replacement_r2 import AUDIT as SPARSE_AUDIT
import creative_replacement as cr
import first_try_generation as ftg
import image_set_direction as direction

PERFUME, BAG = '2026-10-14-morning', '2026-10-15-midday'
REASON = 'User flagged the repeated Greek statue view across this and last week.'
FINDING = 'Moves the bottle off the repeated statue plinth onto a low draped travertine step with no statue.'


def audited(job, role, prefix, digit):
    return {'job': job, 'role': role, 'photo_prefix': prefix, 'remote_id': f'remote-{job}-{role}',
            'current_native_square_sha256': digit * 64, 'decision_reason': REASON, 'receipt_match': True,
            'receipts': [{'transfer_id': f'transfer-{job}-{role}', 'slot': f'{role}:square', 'sha256': digit * 64,
                          'status': 'cloud_verified', 'remote_id': f'remote-{job}-{role}'}]}


AUDIT = {'revision': cr.EXACT_AUDIT_REVISION, 'quality_pass_claimed': False, 'replacement_count': 3,
         'affected_products': 2, 'replacements': [audited(PERFUME, 'hero', '01', 'a'), audited(BAG, 'studio', '02', 'b'),
                                                  audited(BAG, 'studio_fifth', '05', 'c')]}


class CreativeReplacementR3Tests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(); self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name).resolve(); fx.config(self.root); fx.ledger(self.root, [])
        self.report = fx.write_json(self.root / 'evidence/exact-photo-audit.json', AUDIT)

    def marker(self, job=PERFUME, role='hero', **over):
        audit = json.loads(self.report.read_text())
        photos = {a['role']: {'photo_prefix': a['photo_prefix'], 'remote_id': a['remote_id'],
                              'sha256': a['current_native_square_sha256'],
                              'transfer_ids': [x['transfer_id'] for x in a['receipts']],
                              'decision_reason': a['decision_reason']}
                  for a in audit['replacements'] if a['job'] == job}
        if role in photos:
            photos[role]['addresses_finding'] = FINDING
        return {'revision': cr.REVISION_R3, 'report': {'path': str(self.report), 'sha256': fx.sha(self.report)},
                'job': job, 'quality_pass_claimed': False, 'retained_axes_basis': cr.RETAINED_AXES_BASIS,
                'replacements': photos, **over}

    def authority(self, job, role, name='authority.json'):
        return {'path': name, 'sha256': fx.sha(fx.write_json(self.root / name, {
            'revision': 'explicit-additional-generation-r1', 'job': job, 'role': role, 'explicit_user_request': True,
            'additional_attempts': 1, 'request_id': f'img-{job}-{role}-000000000000',
            'authorization_basis': 'User asked to replace this exact repetitive photograph'}))}

    def contract(self, job=PERFUME, role='hero', marker=None, variety=RETAINED, **kw):
        if 'additional_generation_authorization' not in kw:
            kw['additional_generation_authorization'] = self.authority(job, role)
        fields = {'creative_replacement': marker or self.marker(job, role), 'first_try_workflow_revision': ftg.REVISION,
                  ftg.IDENTITY_FIELD: ftg.IDENTITY_REVISION, **kw}
        if marker is False:
            fields.pop('creative_replacement')
        return fx.r3_contract(self.root, job, role, revision='scene-contract-r5', posting_date=job[:10],
                              variety=variety, **fields)

    def with_hero_receipt(self, **receipt):
        hero = {**AUDIT['replacements'][0]}; hero['receipts'] = [{**hero['receipts'][0], **receipt}]
        fx.write_json(self.report, {**AUDIT, 'replacements': [hero, *AUDIT['replacements'][1:]]})

    def check(self, path, check_week=True):
        return direction.validate_scene_contract_r3(path, root=self.root, check_week=check_week)

    def roles(self, path):
        return cr.validate(json.loads(Path(path).read_text()), path, root=self.root)

    def test_hero_target_exempts_only_retained_pairs(self):
        with self.assertRaisesRegex(ValueError, 'studio/studio_alt: need two typed'):
            self.check(self.contract(marker=False))
        path = self.contract(); self.check(path)
        self.assertEqual(self.roles(path), {'retained_roles': {'studio', 'extra', 'studio_alt', 'studio_fifth'},
                                            'planned_roles': {'hero'}})
        near = {**RETAINED, 'hero': {**RETAINED['studio'], 'setting_family': 'greek-statue-plinth'}}
        with self.assertRaisesRegex(ValueError, 'hero/studio: need two typed'):
            self.check(self.contract(variety=near))

    def test_bag_roles_each_need_their_own_authority(self):
        path = self.contract(BAG, 'studio_fifth', product_type='handbag', packaging_visible=False)
        self.assertEqual(self.roles(path), {'retained_roles': {'hero', 'extra', 'studio_alt'},
                                            'planned_roles': {'studio', 'studio_fifth'}})
        foreign = self.authority(BAG, 'studio', 'foreign.json')
        with self.assertRaisesRegex(ValueError, 'Exact one-request'):
            self.roles(self.contract(BAG, 'studio_fifth', product_type='handbag', packaging_visible=False,
                                     additional_generation_authorization=foreign))

    def test_rejects_unaudited_target_job_and_changed_copies(self):
        with self.assertRaisesRegex(ValueError, 'target must be one of the audited'):
            self.check(self.contract(PERFUME, 'extra'))
        forged = self.marker(PERFUME, 'extra')
        forged['replacements']['extra'] = {**forged['replacements']['hero'], 'photo_prefix': '03',
                                           'addresses_finding': FINDING}
        with self.assertRaisesRegex(ValueError, 'audited replacements of this job'):
            self.check(self.contract(PERFUME, 'extra', marker=forged))
        unknown = self.marker(); unknown['replacements']['studio_sixth'] = dict(unknown['replacements']['hero'])
        with self.assertRaisesRegex(ValueError, 'target must be one of the audited'):
            self.check(self.contract(marker=unknown))
        shifted = self.marker(); shifted['replacements']['hero']['photo_prefix'] = '02'
        with self.assertRaisesRegex(ValueError, 'copy the audit prefix'):
            self.check(self.contract(marker=shifted))
        with self.assertRaisesRegex(ValueError, 'job, posting date'):
            self.check(self.contract(marker=self.marker(BAG, 'studio')))
        changed = self.marker(); changed['replacements']['hero']['sha256'] = 'f' * 64
        with self.assertRaisesRegex(ValueError, 'differs from the audit'):
            self.check(self.contract(marker=changed))

    def test_audit_rows_receipts_and_duplicates_fail_closed(self):
        for receipt in ({'status': 'uploaded'}, {'remote_id': 'remote-elsewhere-0'}, {'sha256': '0' * 64}):
            self.with_hero_receipt(**receipt)
            with self.assertRaisesRegex(ValueError, 'audit row 0'):
                self.check(self.contract())
        rows = AUDIT['replacements']
        fx.write_json(self.report, {**AUDIT, 'replacement_count': 4, 'replacements': [*rows, audited(BAG, 'studio_sixth', '06', 'd')]})
        with self.assertRaisesRegex(ValueError, 'audit row 3'):
            self.check(self.contract())
        fx.write_json(self.report, {**AUDIT, 'replacement_count': 4, 'replacements': [*rows, rows[1]]})
        with self.assertRaisesRegex(ValueError, 'repeats a job/role'):
            self.check(self.contract())
        fx.write_json(self.report, {**AUDIT, 'affected_products': 3})
        with self.assertRaisesRegex(ValueError, 'counts differ'):
            self.check(self.contract())

    def test_requires_the_existing_exact_authority(self):
        with self.assertRaisesRegex(ValueError, 'Exact input descriptor'):
            self.check(self.contract(additional_generation_authorization=None))
        for field in (ftg.IDENTITY_FIELD, 'first_try_workflow_revision'):
            with self.assertRaisesRegex(ValueError, f'{cr.REVISION_R3} requires'):
                self.check(self.contract(**{field: None}))
        with self.assertRaisesRegex(ValueError, 'Exact one-request'):
            self.check(self.contract(additional_generation_authorization=self.authority(PERFUME, 'studio', 'foreign.json')))
        path = self.contract(); self.authority(PERFUME, 'studio')  # pinned authority bytes change
        with self.assertRaisesRegex(ValueError, 'Missing/changed pinned input'):
            self.check(path)

    def test_no_quality_pass_report_pin_and_replay(self):
        with self.assertRaisesRegex(ValueError, 'never claims a quality pass'):
            self.check(self.contract(marker=self.marker(quality_pass_claimed=None)))
        bag = {**AUDIT['replacements'][2], 'receipts': [{**AUDIT['replacements'][2]['receipts'][0], 'quality_pass_claimed': True}]}
        fx.write_json(self.report, {**AUDIT, 'replacements': [*AUDIT['replacements'][:2], bag]})
        with self.assertRaisesRegex(ValueError, 'without a quality pass'):
            self.check(self.contract())
        fx.write_json(self.report, AUDIT)
        path = self.contract(); self.report.write_text(self.report.read_text() + ' ')
        with self.assertRaisesRegex(ValueError, 'bytes changed'):
            self.check(path)
        path = self.contract(); self.report.unlink()
        with self.assertRaisesRegex(ValueError, 'report missing'):
            self.check(path)
        (self.root / 'authority.json').unlink()
        self.check(path, check_week=False)  # immutable replay relies on the contract pin

    def test_r1_r2_markers_and_sparse_audit_stay_separate(self):
        for revision in (cr.REVISION, cr.REVISION_R2):
            with self.assertRaisesRegex(ValueError, 'needs exactly'):
                self.check(self.contract(marker=self.marker(revision=revision)))
        with self.assertRaisesRegex(ValueError, 'needs exactly'):
            self.check(self.contract(marker=self.marker(allocation=['studio'])))
        sparse = fx.write_json(self.root / 'evidence/sparse-audit.json', SPARSE_AUDIT)
        with self.assertRaisesRegex(ValueError, f'not an exact {cr.EXACT_AUDIT_REVISION}'):
            self.check(self.contract(marker=self.marker(report={'path': str(sparse), 'sha256': fx.sha(sparse)})))


if __name__ == '__main__':
    unittest.main()

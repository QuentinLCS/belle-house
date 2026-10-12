"""Bounded creative replacement: retained KEEP pairs are exempt, planned REDO roles are not."""
import copy
import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from tests import image_fixtures as fx
from tests.test_five_photo_sets import FIVE
import creative_replacement as cr
import image_set_direction as direction

JOB = '2026-10-12-evening'
# Truthful retained axes: studio and studio_alt are both upright and differ only by setting.
RETAINED = {**copy.deepcopy(FIVE), 'studio_alt': {**FIVE['studio'], 'setting_family': 'smoked-glass-plinth'}}
REASONS = {r: f'Audit reason for {r}: a concrete physical set description.' for r in FIVE}
COUNTS = {'ordinary_photographs': 5, 'creative_KEEP': 4, 'creative_REDO': 1}


class CreativeReplacementTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(); self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name).resolve(); fx.config(self.root); fx.ledger(self.root, [])
        photos = [{'number': n, 'decision': 'REDO' if r == 'studio_fifth' else 'KEEP', 'reason': REASONS[r],
                   'cloud_id': f'cloud-{n}-0123456789', 'ordinary_ids': [f'cloud-{n}-0123456789', f'ord-{n}'], 'card_ids': []}
                  for n, r in cr.NUMBER_ROLE.items()]
        self.report = fx.write_json(self.root / 'audit-report.json', {'counts': dict(COUNTS), 'sets': [{'job': JOB, 'photos': photos}]})
        for name, value in (('AUTHORIZED_REPORT_SHA256', fx.sha(self.report)), ('AUTHORIZED_COUNTS', COUNTS)):
            patcher = mock.patch.object(cr, name, value); patcher.start(); self.addCleanup(patcher.stop)

    def rewrite(self, mutate):
        data = json.loads(self.report.read_text()); mutate(data); fx.write_json(self.report, data)
        cr.AUTHORIZED_REPORT_SHA256 = fx.sha(self.report)  # the setUp patcher restores it

    def marker(self, **target):
        photos = {r: {'number': n, 'decision': 'REDO' if r == 'studio_fifth' else 'KEEP', 'reason': REASONS[r],
                      'cloud_id': f'cloud-{n}-0123456789'} for n, r in cr.NUMBER_ROLE.items()}
        photos['studio_fifth'].update(addresses_redo='Suspends the bottle from a glass arch instead of standing it on the reflective surface.', **target)
        return {'revision': cr.REVISION, 'report': {'path': str(self.report), 'sha256': fx.sha(self.report)}, 'job': JOB,
                'quality_pass_claimed': False, 'retained_axes_basis': cr.RETAINED_AXES_BASIS, 'photos': photos}

    def contract(self, variety=RETAINED, marker=None, posting_date='2026-10-12', **kw):
        extra = {} if marker is False else {'creative_replacement': marker or self.marker()}
        return fx.r3_contract(self.root, JOB, 'studio_fifth', revision='scene-contract-r5', posting_date=posting_date,
                              packaging_visible=False, variety=variety, **extra, **kw)

    def check(self, path, check_week=True):
        return direction.validate_scene_contract_r3(path, root=self.root, check_week=check_week)

    def test_retained_pairs_and_upright_are_exempt_only_with_the_marker(self):
        with self.assertRaisesRegex(ValueError, 'studio/studio_alt: need two typed'):
            self.check(self.contract(marker=False))
        self.check(self.contract())
        upright_new = {**RETAINED, 'studio_fifth': {'setting_family': 'mirror-shelf-niche', 'support': 'standing_on_surface',
                       'pose': 'upright', 'viewpoint': 'low_angle', 'subject_scale': 'close_detail'}}
        self.check(self.contract(variety=upright_new))  # one planned upright beside two retained upright
        self.check(self.contract(marker=self.marker(replaced_receipts=[{'remote_id': 'ord-05', 'sha256': 'a' * 64}])))

    def test_planned_role_still_needs_two_differences(self):
        near = {**RETAINED, 'studio_fifth': {**RETAINED['studio'], 'setting_family': 'smoked-glass-arch'}}
        with self.assertRaisesRegex(ValueError, 'studio/studio_fifth: need two typed'):
            self.check(self.contract(variety=near))

    def test_replay_survives_report_cleanup_but_preparation_does_not(self):
        path = self.contract(); self.report.unlink()
        self.check(path, check_week=False)
        with self.assertRaisesRegex(ValueError, 'report missing'):
            self.check(path)

    def test_report_bytes_changed(self):
        path = self.contract(); self.report.write_text(self.report.read_text() + ' ')
        with self.assertRaisesRegex(ValueError, 'bytes changed'):
            self.check(path)

    def test_fabricated_pass_claim(self):
        self.rewrite(lambda d: d['sets'][0]['photos'][4].update(quality_pass_claimed=True))
        with self.assertRaisesRegex(ValueError, 'claims a quality pass'):
            self.check(self.contract())

    def test_target_must_be_the_audited_redo(self):
        self.rewrite(lambda d: [p.update(decision={'KEEP': 'REDO', 'REDO': 'KEEP'}[p['decision']])
                                for p in d['sets'][0]['photos'] if p['number'] in ('04', '05')])
        with self.assertRaisesRegex(ValueError, 'differs from the audit'):
            self.check(self.contract())
        with self.assertRaisesRegex(ValueError, 'audited REDO'):
            self.check(self.contract(marker=self.marker(decision='KEEP')))

    def test_counts_date_receipts_and_double_marker_fail_closed(self):
        with self.assertRaisesRegex(ValueError, 'job, posting date'):
            self.check(self.contract(posting_date='2026-10-13'))
        with self.assertRaisesRegex(ValueError, 'outside the audited'):
            self.check(self.contract(marker=self.marker(replaced_receipts=[{'remote_id': 'elsewhere', 'sha256': '0' * 64}])))
        with self.assertRaisesRegex(ValueError, 'not both'):
            self.check(self.contract(photo_set_expansion={'path': 'x.json', 'sha256': '0' * 64}))
        self.rewrite(lambda d: d['counts'].update(creative_KEEP=3))
        with self.assertRaisesRegex(ValueError, 'counts differ'):
            self.check(self.contract())

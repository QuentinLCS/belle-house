import copy
import hashlib
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import export_media
import ordinary_photo_missing as gate


class MissingPhotoProfiles(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        (self.root / 'config').mkdir()
        self.write('config/workflow.json', {'desktop_delivery': {'advisory_visual_qa': {
            'enabled': True, 'authorization_basis': 'Deliver finished images; retain missing profiles'}}})
        Image.new('RGB', (1448, 1086), '#222222').save(self.root / 'source.png')
        self.source = self.pin('source.png')
        self.write('binding.json', {'fixture': True})
        self.chain = patch('image_request.verify_chain', return_value={'job': 'job', 'role': 'studio_alt'})
        self.chain.start()
        self.addCleanup(self.chain.stop)
        measurement = {'source_sha256': self.source['sha256'], 'size': [1448, 1086],
                       'subject_box_native': [396, 124, 1143, 1013],
                       'protected_box_native': [384, 124, 1156, 1025],
                       'reviewer': 'fresh-independent-reviewer', 'checked_at': '2026-10-03T08:28:31Z',
                       'independent_review': True}
        report = {k: v for k, v in measurement.items() if k not in {'source_sha256', 'size'}}
        report.update(job='job', role='studio_alt', master='source.png',
                      master_sha256=self.source['sha256'], source_size=[1448, 1086])
        self.write('measurement.json', report)
        self.item = {'profiles': sorted(gate.PROFILES), 'source': 'source.png',
                     'expected_sha256': self.source['sha256'], 'generation_binding': 'binding.json',
                     'campaign_image_role': 'studio_alt', 'fit': 'crop', 'allow_peripheral_crop': True,
                     'subject_box': [v / [1448, 1086][i % 2] for i, v in enumerate(measurement['subject_box_native'])],
                     'protected_box': [v / [1448, 1086][i % 2] for i, v in enumerate(measurement['protected_box_native'])]}
        self.spec = {'assets': [self.item], 'output_dir': 'photos'}
        self.write('spec.json', self.spec)
        attempts, entries = [], []
        definitions = json.loads(export_media.PROFILES.read_text())['profiles']
        for name in sorted(gate.PROFILES):
            spec = copy.deepcopy(self.spec)
            spec['assets'][0]['profiles'] = [name]
            self.write(name + '.json', spec)
            attempt = {'profile': name, 'spec': self.pin(name + '.json')}
            try:
                geometry = export_media.geometry([1448, 1086], definitions[name]['size'],
                    self.item['protected_box'], subject_box=self.item['subject_box'], allow_peripheral_crop=True)
            except ValueError as exc:
                attempt.update(status='blocked', error={'type': 'ValueError', 'message': str(exc)})
            else:
                attempt['status'] = 'rendered'
                entries.append({'profile': name, 'geometry': geometry, 'source_sha256': self.source['sha256'],
                                'output_sha256': hashlib.sha256(name.encode()).hexdigest()})
            attempts.append(attempt)
        rendered = [e['profile'] for e in entries]
        self.manifest = {'partial_export': True, 'missing_profiles': sorted(gate.PROFILES - set(rendered)),
                         'spec_sha256': self.pin('spec.json')['sha256'], 'exports': entries}
        self.write('manifest.json', self.manifest)
        self.receipt = {'revision': 'ordinary-photo-missing-r1', 'job': 'job', 'role': 'studio_alt',
                        'source': self.source, 'generation_binding': self.pin('binding.json'),
                        'full_export_spec': self.pin('spec.json'), 'measurement_report': self.pin('measurement.json'),
                        'measurement': measurement, 'required_profiles': sorted(gate.PROFILES),
                        'rendered_profiles': rendered, 'profile_attempts': attempts,
                        'export_manifest': self.pin('manifest.json')}
        self.group = [{'role': 'studio_alt', 'required_export_profiles': sorted(gate.PROFILES),
                       'ordinary_photo_missing_receipt': 'receipt.json', 'master_sha256': self.source['sha256'],
                       'generation_binding': 'binding.json',
                       'export_manifest': 'manifest.json', 'export_profile': e['profile'],
                       'file': {'sha256': e['output_sha256']}} for e in entries]
        self.refresh()

    def write(self, name, value):
        (self.root / name).write_text(json.dumps(value))

    def pin(self, name):
        return {'path': name, 'sha256': hashlib.sha256((self.root / name).read_bytes()).hexdigest()}

    def refresh(self):
        self.write('receipt.json', self.receipt)
        for member in self.group:
            member['ordinary_photo_missing_receipt_sha256'] = self.pin('receipt.json')['sha256']

    def validate(self):
        return gate.validate(self.group[0], self.group, {a['export_profile'] for a in self.group}, self.root)

    def test_safe_partial_family_reports_four_real_missing_profiles(self):
        self.assertEqual(self.validate(), ['collage-left', 'collage-wide', 'landscape', 'story'])

    def test_live_disabled_policy_blocks(self):
        self.write('config/workflow.json', {})
        with self.assertRaisesRegex(ValueError, 'live advisory'):
            self.validate()

    def test_changed_source_bytes_block(self):
        Image.new('RGB', (1448, 1086), 'red').save(self.root / 'source.png')
        with self.assertRaisesRegex(ValueError, 'bytes changed'):
            self.validate()

    def test_chain_for_other_job_blocks(self):
        with patch('image_request.verify_chain', return_value={'job': 'another-job', 'role': 'studio_alt'}):
            with self.assertRaisesRegex(ValueError, 'generation scope'):
                self.validate()

    def test_nonindependent_report_cannot_authorize_omission(self):
        report = json.loads((self.root / 'measurement.json').read_text())
        report['independent_review'] = False
        self.write('measurement.json', report)
        self.receipt['measurement_report'] = self.pin('measurement.json')
        self.receipt['measurement']['independent_review'] = False
        self.refresh()
        with self.assertRaisesRegex(ValueError, 'independently published'):
            self.validate()

    def test_rehashed_receipt_cannot_shrink_independent_bounds(self):
        self.receipt['measurement']['subject_box_native'] = [500, 400, 900, 700]
        self.refresh()
        with self.assertRaisesRegex(ValueError, 'independently published'):
            self.validate()

    def test_false_failure_reason_blocks(self):
        next(a for a in self.receipt['profile_attempts'] if a['status'] == 'blocked')['error']['message'] = 'disk full'
        self.refresh()
        with self.assertRaisesRegex(ValueError, 'cannot be reproduced'):
            self.validate()

    def test_changed_attempt_bounds_block_even_when_rehashed(self):
        attempt = self.receipt['profile_attempts'][0]
        spec = json.loads((self.root / attempt['spec']['path']).read_text())
        spec['assets'][0]['subject_box'] = [.4, .4, .6, .6]
        self.write(attempt['spec']['path'], spec)
        attempt['spec'] = self.pin(attempt['spec']['path'])
        self.refresh()
        with self.assertRaisesRegex(ValueError, 'more than'):
            self.validate()

    def test_required_profiles_cannot_be_reduced(self):
        self.group[0]['required_export_profiles'] = ['square']
        with self.assertRaisesRegex(ValueError, 'member partial evidence'):
            self.validate()

    def test_unrelated_selected_binding_blocks(self):
        self.group[0]['generation_binding'] = 'other-binding.json'
        with self.assertRaisesRegex(ValueError, 'member partial evidence'):
            self.validate()

    def test_expand_formats_checks_receipt_even_when_required_names_reduced(self):
        from drive_delivery import expand_formats
        selected = {'role': 'extra', 'asset_id': 'selected', 'format_family': 'family',
                    'required_export_profiles': ['square'], 'export_profile': 'square',
                    'ordinary_photo_missing_receipt': 'receipt.json', 'stage': 'draft',
                    'sha256': 'x', 'file': {'sha256': 'x', 'width': 1080, 'height': 1080}}
        with patch('ordinary_photo_missing.validate', side_effect=ValueError('seven profiles required')) as check:
            _, issues = expand_formats([selected], [selected], self.root)
        check.assert_called_once()
        self.assertTrue(any('seven profiles required' in issue for issue in issues))

    def test_present_advisory_crop_blocks(self):
        self.manifest['exports'][0]['geometry']['subject_crop_advisory'] = {'enabled': True}
        self.write('manifest.json', self.manifest)
        self.receipt['export_manifest'] = self.pin('manifest.json')
        self.refresh()
        with self.assertRaisesRegex(ValueError, 'unsafe'):
            self.validate()

    def test_renderable_profile_cannot_be_declared_missing(self):
        removed = self.group.pop()['export_profile']
        self.manifest['exports'] = [e for e in self.manifest['exports'] if e['profile'] != removed]
        self.manifest['missing_profiles'].append(removed)
        self.write('manifest.json', self.manifest)
        self.receipt['export_manifest'] = self.pin('manifest.json')
        self.receipt['rendered_profiles'].remove(removed)
        next(a for a in self.receipt['profile_attempts'] if a['profile'] == removed).update(
            status='blocked', error={'type': 'ValueError', 'message': gate.STRICT_ERROR})
        self.refresh()
        with self.assertRaisesRegex(ValueError, 'renderable profile'):
            self.validate()

    def studio_source_family(self):
        """Rebind every source receipt to studio; delivery members remain detail."""
        self.item['campaign_image_role'] = 'detail'
        self.write('spec.json', self.spec)
        self.receipt['full_export_spec'] = self.pin('spec.json')
        for attempt in self.receipt['profile_attempts']:
            name = attempt['profile']
            spec = copy.deepcopy(self.spec)
            spec['assets'][0]['profiles'] = [name]
            self.write(name + '.json', spec)
            attempt['spec'] = self.pin(name + '.json')
        report = json.loads((self.root / 'measurement.json').read_text())
        report['role'] = 'studio'
        self.write('measurement.json', report)
        self.receipt['measurement_report'] = self.pin('measurement.json')
        self.receipt['role'] = 'studio'
        self.manifest['spec_sha256'] = self.pin('spec.json')['sha256']
        self.write('manifest.json', self.manifest)
        self.receipt['export_manifest'] = self.pin('manifest.json')
        for member in self.group:
            member['role'] = 'detail'
        self.refresh()

    def test_detail_delivery_accepts_exact_studio_source(self):
        self.studio_source_family()
        with patch('image_request.verify_chain', return_value={'job': 'job', 'role': 'studio'}):
            self.assertEqual(self.validate(), ['collage-left', 'collage-wide', 'landscape', 'story'])

    def test_detail_delivery_rejects_other_source_roles(self):
        self.studio_source_family()
        for role in ('hero', 'detail', 'extra', 'studio_alt'):
            with self.subTest(role=role), patch('image_request.verify_chain', return_value={'job': 'job', 'role': role}):
                with self.assertRaisesRegex(ValueError, 'generation scope'):
                    self.validate()

    def test_detail_delivery_rejects_mixed_source_receipt_roles(self):
        self.studio_source_family()
        report = json.loads((self.root / 'measurement.json').read_text())
        report['role'] = 'detail'
        self.write('measurement.json', report)
        self.receipt['measurement_report'] = self.pin('measurement.json')
        self.refresh()
        with patch('image_request.verify_chain', return_value={'job': 'job', 'role': 'studio'}):
            with self.assertRaisesRegex(ValueError, 'independently published'):
                self.validate()

    def test_detail_delivery_rejects_mixed_asset_roles(self):
        self.studio_source_family()
        self.group[-1]['role'] = 'extra'
        with patch('image_request.verify_chain', return_value={'job': 'job', 'role': 'studio'}):
            with self.assertRaisesRegex(ValueError, 'Family member'):
                self.validate()


if __name__ == '__main__':
    unittest.main()

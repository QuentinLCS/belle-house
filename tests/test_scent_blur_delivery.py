"""Square-card selection and QA cannot inherit legacy acceptance accidentally."""
import copy
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import drive_delivery
import image_qa


class SquareCardDeliveryTests(unittest.TestCase):
    def fixture(self, count=4):
        assets = []
        for i in range(count):
            assets.append({'asset_id': f'card-{i}', 'role': 'notes', 'scent_card_design': 'square-blur-r1',
                           'format_family': f'family-{i}', 'photo_variant': f'source-{i}',
                           'source_asset_id': f'photo-{i}', 'source_photo_role': 'extra',
                           'variant_manifest': 'manifest.json', 'variant_manifest_sha256': 'pinned',
                           'export_profile': 'square', 'required_export_profiles': ['square'],
                           'stage': 'draft', 'sha256': f'bytes-{i}',
                           'file': {'sha256': f'bytes-{i}', 'width': 1080, 'height': 1080},
                           'companion_of': 'family-0' if i else None})
        assets[0]['companion_format_families'] = [a['format_family'] for a in assets[1:]]
        manifest = {'revision': 'scent-card-variants-r1', 'design': 'square-blur-r1', 'job': 'job', 'variants': copy.deepcopy(assets)}
        return assets, manifest

    def expand(self, assets, manifest):
        # Provenance verifier has its own integration tests. This isolates selection completeness.
        with patch('scent_card_variants.verify_card_asset', return_value={'manifest': manifest}):
            return drive_delivery.expand_formats([assets[0]], assets, Path('.'))

    def test_dynamic_four_variants_are_distinct_square_only(self):
        assets, manifest = self.fixture()
        files, issues = self.expand(assets, manifest)
        self.assertEqual(issues, [])
        self.assertEqual(len(files), 4)
        self.assertEqual(len({drive_delivery.asset_slot(a) for a in files}), 4)

    def test_legacy_seven_profile_family_remains_complete(self):
        sizes = {'square': (120,120), 'feed': (90,120), 'feed-4x5': (96,120),
                 'story': (90,160), 'landscape': (160,90), 'collage-wide': (160,80), 'collage-left': (80,120)}
        assets = [{'asset_id': profile, 'role': 'notes', 'format_family': 'legacy',
                   'required_export_profiles': list(sizes), 'export_profile': profile,
                   'stage': 'draft', 'sha256': profile,
                   'file': {'sha256': profile, 'width': size[0], 'height': size[1]}}
                  for profile, size in sizes.items()]
        files, issues = drive_delivery.expand_formats([assets[0]], assets)
        self.assertEqual(issues, [])
        self.assertEqual(len(files), 7)
        self.assertTrue(drive_delivery.expand_formats([assets[0]], assets[:-1])[1])

    def test_missing_companion_or_incomplete_primary_manifest_is_blocked(self):
        assets, manifest = self.fixture()
        self.assertTrue(self.expand(assets[:-1], manifest)[1])
        assets[0]['companion_format_families'].pop()
        self.assertTrue(self.expand(assets, manifest)[1])

    def test_different_manifest_or_non_square_sibling_is_blocked(self):
        assets, manifest = self.fixture()
        assets[1]['variant_manifest_sha256'] = 'other'
        self.assertTrue(self.expand(assets, manifest)[1])
        assets, manifest = self.fixture()
        extra = {**assets[0], 'asset_id': 'other-profile', 'export_profile': 'feed'}
        assets.append(extra)
        self.assertTrue(self.expand(assets, manifest)[1])

    def test_unverified_manifest_blocks_delivery(self):
        assets, _ = self.fixture()
        self.assertTrue(drive_delivery.expand_formats([assets[0]], assets)[1])
        with patch('scent_card_variants.verify_card_asset', side_effect=ValueError('stale extension')):
            self.assertTrue(drive_delivery.expand_formats([assets[0]], assets, Path('.'))[1])

    def test_old_legacy_pass_cannot_accept_new_design(self):
        asset = {'asset_id': 'old', 'role': 'notes', 'scent_card_design': 'square-blur-r1',
                 'master_sha256': 'same', 'file': {'sha256': 'same-output'}}
        legacy = {('job', 'old'): {'job': 'job', 'asset_id': 'old', 'role': 'notes',
                                'master_sha256': 'same', 'sha256': 'same-output'}}
        with patch('scent_card_variants.verify_card_asset', side_effect=ValueError('missing new evidence')):
            result = image_qa.evaluate('.', {'id': 'job', 'date': '2026-10-05'}, asset, 'context',
                                       {'revision': 'qa'}, {}, {'entries': []}, legacy)
        self.assertFalse(result['ok'])
        self.assertNotEqual(result['mode'], 'legacy_compatibility')

    def test_blur_requires_exact_scene_and_mobile_readability(self):
        asset = {'scent_card_design': 'square-blur-r1', 'master_sha256': 'base', 'card_scene_sha256': 'new'}
        observation = {'master_sha256': 'base', 'card_scene_sha256': 'old', 'legacy_master': True,
                       'lighting': {'observation': 'actual shadows and highlights unlike the planning words'}}
        issues = image_qa.observed_issues(asset, None, observation, {}, {'entries': []}, 'week', 'job', '', ['square'])
        self.assertTrue(any('different composited scene' in x for x in issues))
        self.assertTrue(any('blur_transition' in x for x in issues))
        self.assertTrue(any('360 px' in x for x in issues))
        self.assertTrue(any('supporting contact' in x for x in issues))
        self.assertTrue(any('before the content' in x for x in issues))


if __name__ == '__main__':
    unittest.main()

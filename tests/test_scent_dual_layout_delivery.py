"""Both layouts must preserve source identity and expand to distinct delivery slots."""
import copy
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import scent_card_variants as variants
import drive_delivery as delivery
import desktop_delivery as desktop
import image_qa


class DualLayoutTests(unittest.TestCase):
    def fixture(self, count=4):
        manifest = {'revision': variants.DUAL_REVISION, 'design': variants.DUAL_DESIGN,
                    'layouts': [variants.DESIGN, variants.SURROUND], 'job': 'job', 'variants': []}
        assets = []
        for i in range(count):
            for design in manifest['layouts']:
                receipt = 'extension_receipt' if design == variants.DESIGN else 'source_receipt'
                v = {'variant': f'photo-{i}', 'layout_design': design,
                     'asset_id': f'{design}-{i}', 'format_family': f'{design}-family-{i}',
                     'scent_key': 'perfume', 'notes_spec': 'notes.json', 'notes_spec_sha256': 'c' * 64,
                     'source_asset_id': f'source-{i}', 'source_photo_role': 'extra',
                     'source_path': f'photo-{i}.png', 'master_sha256': str(i) * 64,
                     receipt: f'{design}-{i}.json', receipt + '_sha256': 'a' * 64}
                manifest['variants'].append(v)
                assets.append({**v, 'role': 'notes', 'scent_card_design': design,
                               'photo_variant': v['variant'], 'export_profile': 'square',
                               'required_export_profiles': ['square'], 'stage': 'draft',
                               'variant_manifest': 'manifest.json', 'variant_manifest_sha256': 'b' * 64,
                               'sha256': f'file-{design}-{i}',
                               'file': {'sha256': f'file-{design}-{i}', 'width': 1440, 'height': 1440}})
        for a in assets[1:]: a['companion_of'] = assets[0]['format_family']
        assets[0]['companion_format_families'] = [a['format_family'] for a in assets[1:]]
        return manifest, assets

    def load(self, manifest):
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / 'manifest.json'
            p.write_text(json.dumps(manifest))
            return variants.load_manifest(p)

    def test_dynamic_photos_require_both_designs_once(self):
        for count in (1, 3, 4):
            manifest, assets = self.fixture(count)
            self.assertEqual(len(self.load(manifest)['variants']), count * 2)
            with patch.object(variants, 'verify_card_asset', return_value={'manifest': manifest}):
                files, issues = delivery.expand_formats([assets[0]], assets, Path('.'))
            self.assertEqual(issues, [])
            self.assertEqual(len(files), count * 2)
            self.assertEqual(len({delivery.asset_slot(a) for a in files}), count * 2)
            self.assertEqual(len({desktop.readable_filename(a, '.png') for a in files}), count * 2)

    def test_two_scents_can_share_photographs_without_mixing_notes(self):
        m, _ = self.fixture(3)
        other = copy.deepcopy(m['variants'])
        for v in other:
            v.update(scent_key='second-perfume', notes_spec='second-notes.json', notes_spec_sha256='d' * 64,
                     asset_id='second-' + v['asset_id'], format_family='second-' + v['format_family'])
        m['variants'].extend(other)
        self.assertEqual(len(self.load(m)['variants']), 12)
        m['variants'][-1]['notes_spec_sha256'] = 'c' * 64
        with self.assertRaisesRegex(ValueError, 'same original'): self.load(m)

    def test_missing_design_duplicate_or_different_source_blocks_manifest(self):
        mutations = [lambda m: m['variants'].pop(),
                     lambda m: m['variants'][1].update(master_sha256='f' * 64),
                     lambda m: m['variants'][1].update(source_photo_role='hero'),
                     lambda m: m['variants'][1].update(variant='renamed'),
                     lambda m: m['variants'][1].update(source_path='different.png'),
                     lambda m: m['variants'][1].update(layout_design=variants.DESIGN),
                     lambda m: m.update(layouts=[variants.DESIGN]),
                     lambda m: m['variants'][1].update(source_receipt_sha256='bad')]
        for mutate in mutations:
            m, _ = self.fixture()
            mutate(m)
            with self.subTest(mutate=mutate), self.assertRaises(ValueError): self.load(m)

    def test_omitted_or_wrong_design_companion_blocks_expansion(self):
        m, assets = self.fixture()
        with patch.object(variants, 'verify_card_asset', return_value={'manifest': m}):
            self.assertTrue(delivery.expand_formats([assets[0]], assets[:-1], Path('.'))[1])
            assets[1]['scent_card_design'] = variants.DESIGN
            self.assertTrue(delivery.expand_formats([assets[0]], assets, Path('.'))[1])

    def test_layout_one_slots_and_names_are_unchanged(self):
        _, assets = self.fixture(1)
        first, second = assets
        self.assertEqual(delivery.asset_slot(first), 'notes:square:with-photo-0')
        self.assertEqual(delivery.asset_slot(second), 'notes:square:with-photo-0:layout-square-surround-r1')
        self.assertEqual(desktop.readable_filename(first, '.png'), '04-scent-list-with-photo-0 - Square - 1x1.png')
        self.assertEqual(desktop.readable_filename(second, '.png'), '04-scent-list - Layout 2-with-photo-0 - Square - 1x1.png')
        second['legacy_notes_delivery'] = {'slot': 'notes:square'}
        with self.assertRaises(ValueError): delivery.asset_slot(second)

    def test_surround_cannot_inherit_legacy_exact_qa(self):
        asset = {'asset_id': 'old', 'role': 'notes', 'scent_card_design': variants.SURROUND,
                 'master_sha256': 'same', 'file': {'sha256': 'same-output'}}
        legacy = {('job', 'old'): {'job': 'job', 'asset_id': 'old', 'role': 'notes',
                                 'master_sha256': 'same', 'sha256': 'same-output'}}
        with patch.object(variants, 'verify_card_asset', side_effect=ValueError('missing surround evidence')):
            result = image_qa.evaluate(Path('.'), {'id': 'job', 'date': '2026-10-05'}, asset,
                                       'ctx', {'revision': 'image-observed-qa-r1'}, {}, {'entries': []}, legacy)
        self.assertFalse(result['ok'])
        self.assertNotEqual(result['mode'], 'legacy_compatibility')

    def test_real_surround_source_receipt_binds_output_and_scent_spec(self):
        from PIL import Image
        from scent_card_surround import prepare_source
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            source = root / 'source.png'
            Image.new('RGB', (120, 120), '#987654').save(source)
            notes = root / 'notes.json'
            notes.write_text('{"product": "first scent"}')
            receipt = prepare_source({'job': 'job', 'variant': 'photo-0', 'source_asset_id': 'source-0',
                                      'source_role': 'extra', 'source': {'path': str(source),
                                      'sha256': variants.sha(source), 'crop': [0, 0, 120, 120],
                                      'subject_box': [45, 30, 75, 80], 'protected_box': [40, 25, 80, 85]}},
                                     root / 'source-proof')
            proof = json.loads(receipt.read_text())
            manifest, assets = self.fixture(1)
            for v in manifest['variants']:
                v.update(source_path='source.png', master_sha256=variants.sha(source),
                         notes_spec='notes.json', notes_spec_sha256=variants.sha(notes))
            manifest['variants'][1].update(source_receipt=str(receipt.relative_to(root)),
                                           source_receipt_sha256=variants.sha(receipt))
            mp = root / 'manifest.json'
            mp.write_text(json.dumps(manifest))
            card = root / 'card.png'
            Image.new('RGB', (144, 144), '#fedcba').save(card)
            layout = {'layout_version': variants.SURROUND, 'profile': 'square',
                      'sha256': variants.sha(card), 'scene_sha256': variants.sha(source),
                      'card_scene_sha256': proof['scene']['sha256'],
                      'source_receipt_sha256': variants.sha(receipt), 'notes_spec_sha256': variants.sha(notes),
                      'background': {'mode': 'original', 'radius_native': 0, 'opaque_fill': False, 'tint': None},
                      'logo_anchor': 'top-center', 'prototype_only': False, 'job': 'job',
                      'source_asset_id': 'source-0', 'source_photo_role': 'extra', 'photo_variant': 'photo-0'}
            lp = root / 'layout.json'
            lp.write_text(json.dumps([layout]))
            asset = {**assets[1], **manifest['variants'][1], 'variant_manifest_sha256': variants.sha(mp),
                     'layout_receipt': 'layout.json', 'layout_receipt_sha256': variants.sha(lp),
                     'card_scene_sha256': proof['scene']['sha256'], 'file': {'sha256': variants.sha(card)}}
            from scene_proof_cache import proof_session
            with proof_session('integration-current-gates'):
                self.assertEqual(variants.verify_card_asset(root, asset, 'job')['layout'], layout)
                bad = {**asset, 'notes_product': 'another-scent'}
                with self.assertRaisesRegex(ValueError, 'product binding'): variants.verify_card_asset(root, bad, 'job')
                layout['background']['radius_native'] = 3
                lp.write_text(json.dumps([layout])); asset['layout_receipt_sha256'] = variants.sha(lp)
                with self.assertRaisesRegex(ValueError, 'unblurred'): variants.verify_card_asset(root, asset, 'job')
                notes.write_text('{"product": "wrong scent"}')
                with self.assertRaisesRegex(ValueError, 'specification bytes'): variants.verify_card_asset(root, asset, 'job')

    def test_permanent_dispatch_composes_both_layouts_with_each_pinned_spec(self):
        from PIL import Image
        import compose_image_set
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            Image.new('RGB', (120, 120), 'gray').save(root / 'photo-0.png')
            (root / 'notes.json').write_text('{}')
            (root / 'logo.png').write_bytes(b'logo')
            manifest, _ = self.fixture(1)
            for v in manifest['variants']:
                v['master_sha256'] = variants.sha(root / 'photo-0.png')
                v['notes_spec_sha256'] = variants.sha(root / 'notes.json')
                receipt_key = 'extension_receipt' if v['layout_design'] == variants.DESIGN else 'source_receipt'
                (root / v[receipt_key]).write_text('{}')
                v[receipt_key + '_sha256'] = variants.sha(root / v[receipt_key])
            mp = root / 'manifest.json'; mp.write_text(json.dumps(manifest))
            base = root / 'base.json'; base.write_text(json.dumps({'logo': 'logo.png', 'notes_spec': 'WRONG.json'}))
            evidence = {'job':'job','variant':'photo-0','source_asset_id':'source-0','source_role':'extra',
                        'master_sha256':variants.sha(root/'photo-0.png'),'source':{'subject_box':[40,20,80,90]}}
            calls = []
            def render(spec, notes_only=None):
                child = json.loads(Path(spec).read_text()); calls.append(child)
                dest = Path(child['output_dir']); (dest/'notes').mkdir(parents=True)
                blur = 'notes_source' in child
                image = dest/'notes'/('notes-square.png' if blur else 'square.png')
                image.write_bytes(b'test-output')
                (dest/'notes-layouts.json').write_text('[]')
                return dest if blur else image
            with patch.object(compose_image_set, 'ROOT', root), \
                    patch.object(compose_image_set, 'photo_provenance'), \
                    patch.object(compose_image_set, 'preflight_scent_cards'), \
                    patch.object(compose_image_set, 'compose', side_effect=render), \
                    patch.object(variants, 'load_extension', return_value=(None,evidence)), \
                    patch('scent_card_surround.verify_source', return_value=(None,evidence)), \
                    patch('scent_card_surround.render', side_effect=render):
                output = variants.compose_variants(mp, base, root/'render')
            self.assertEqual(len(calls),2)
            self.assertTrue(all(c['notes_spec']==str(root/'notes.json') for c in calls))
            self.assertTrue(all(c['edge_padding_ratio']==.065 for c in calls))
            self.assertNotEqual(calls[0]['output_dir'],calls[1]['output_dir'])
            result = json.loads((output/'variants-rendered.json').read_text())
            self.assertEqual({r['layout_design'] for r in result['outputs']}, variants.DESIGNS)
            with patch.object(compose_image_set, 'ROOT', root), \
                    patch.object(compose_image_set, 'photo_provenance'), \
                    patch.object(compose_image_set, 'preflight_scent_cards'), \
                    patch.object(compose_image_set, 'compose', side_effect=render), \
                    patch.object(variants, 'load_extension', return_value=(None,evidence)), \
                    patch('scent_card_surround.verify_source', return_value=(None,evidence)), \
                    patch('scent_card_surround.render', side_effect=ValueError('layout geometry fails')):
                with self.assertRaisesRegex(ValueError, 'geometry'):
                    variants.compose_variants(mp, base, root/'partial')
                self.assertFalse((root/'partial/variants-rendered.json').exists())
                status = json.loads((root/'partial/composition-status.json').read_text())
                self.assertEqual(status['status'], 'failed')
                self.assertEqual(status['completed'], 1)
                (root/manifest['variants'][1]['source_receipt']).write_text('changed')
                with self.assertRaisesRegex(ValueError, 'receipt changed'):
                    variants.compose_variants(mp, base, root/'never-created')
                self.assertFalse((root/'never-created').exists())

    def observation_fixture(self):
        a = {'scent_card_design': variants.SURROUND, 'master_sha256': 'master', 'card_scene_sha256': 'scene'}
        phrase = 'Independent review describes the actual photograph and visible product without copying a plan.'
        o = {key: {'outcome': 'pass', 'observation': phrase} for key in image_qa.OBSERVED_SECTIONS}
        o.update(master_sha256='master', card_scene_sha256='scene', legacy_master=True,
                 outcome='pass', diagnosis='No observed defects.',
                 text_readability={'outcome': 'pass', 'observation': phrase, 'mobile_width_px': 360},
                 surround_layout={'outcome': 'pass', 'observation': phrase, 'bottle_and_contact_clear': True,
                                  'no_added_blur': True, 'logo_top_center': True,
                                  'sourced_group_placement': True, 'ingredients_clear_of_product': True})
        o['crop_context']['profiles_inspected'] = ['square']
        o['set_comparison']['masters'] = {'extra': 'master'}
        o['week_comparison']['compared'] = []
        return a, o

    def test_surround_qa_requires_own_observations_not_blur_claims(self):
        a, o = self.observation_fixture()
        def check(): return image_qa.observed_issues(a, None, o, {'extra': 'master'}, {'entries': []},
                                                    '2026-W41', 'job', '2026-10-02', ['square'])
        self.assertEqual(check(), [])
        for field in ('no_added_blur', 'logo_top_center', 'sourced_group_placement', 'ingredients_clear_of_product'):
            o['surround_layout'][field] = False
            self.assertTrue(check())
            o['surround_layout'][field] = True
        o['blur_transition'] = o.pop('surround_layout')
        self.assertTrue(check())


if __name__ == '__main__': unittest.main()

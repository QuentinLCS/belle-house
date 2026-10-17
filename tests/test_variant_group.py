"""AGENTS r118 grouped same-model bag/jewelry variants: opt-in, primary-object stills only."""
import hashlib, json, sys, tempfile, unittest
from pathlib import Path
from unittest.mock import patch
from PIL import Image
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import image_request as request
import primary_object_generation as gen
import product_types
import variant_group as vg
from tests.test_reference_adaptation import BASE, build, without

FRAMING = ({}, '', {'revision': gen.GUIDE_REVISION})
NAME = 'Valentino Garavani Rockstud Small Grainy Calfskin Leather Top Handle Bag'
LIMITS = {'source_constraints': [' '.join(['authentic'] * 25)], 'creative_adaptation_revision': gen.ADAPTATION}


def write(root, name, content):
    path = Path(root) / name
    if isinstance(content, bytes):
        path.write_bytes(content)
    else:
        Image.new('RGB', (8, 8), content).save(path)
    return {'path': name, 'sha256': hashlib.sha256(path.read_bytes()).hexdigest()}


def identity(root, kind, n, images=1, model='Rockstud'):
    refs = [{**write(root, f'v{n}-{i}.png', (n * 25, i * 60, 90)), 'id': f'official-{n}-{i}', 'creator': 'Brand',
             'url': f'https://brand.test/{model}/{n}', 'permitted_use': 'reference_only', 'views': ['front', 'side']}
            for i in range(images)]
    fields = product_types.IDENTITY_FIELDS if kind == 'handbag' else product_types.JEWELRY_IDENTITY_FIELDS
    values = {'brand': 'Valentino Garavani', 'model': model, 'variant': f'SKU {n}', 'color': f'colour {n}'}
    return {'product_type': kind, 'references': refs,
            'identity': {k: {'value': values.get(k, k + ' verified'), 'reference_ids': [r['id'] for r in refs]}
                         for k in fields}}


def pin(root, name):
    return {**write(root, name, name.encode() * 4), 'origin': 'drive:1rYAwQU7TKWL3k0GG0iYAqxa1GYrP6ND0',
            'observation': 'categories and prices only; no stock colours or quantities'}


def contract(root, n=9, role='hero', kind='handbag'):
    """n verified variants grouped on hero and studio_alt; the first and last have two originals each."""
    variants = [{'id': f'v{i}', 'identity': identity(root, kind, i, images=2 if i in (1, n) else 1)}
                for i in range(1, n + 1)]
    grouped = ['hero', 'studio_alt']
    shown = variants if role in grouped else variants[:1]
    key, views = vg.KEYS[kind]
    return {**BASE, 'job': '2026-10-14-midday', 'role': role, 'product': NAME, 'product_type': kind,
            'palette': ['ivory', 'sage', 'walnut'], 'photo_workflow_revision': 'all-items-five-r1',
            'prompt_profile': request.DIRECT_PROFILE_V5, 'framing_policy_revision': gen.REVISION,
            key: variants[0]['identity'], views: ['front', 'side'],
            'product_inputs': [{'path': r['path'], 'sha256': r['sha256'], 'model_input': True,
                                'use': 'identity_material_only'} for v in shown for r in v['identity']['references']],
            'variant_group': {'revision': vg.REVISION, 'grouped_roles': grouped, 'variants': variants, 'focus': 'v1',
                              'availability': {'basis': 'brand_verified', 'source': pin(root, 'brand-variants.html'),
                                               'stock_check': pin(root, 'price-list.xlsm')}}}


def inputs(d):
    ids = [{'index': i + 1, 'sha256': x['sha256'], 'use': 'identity_material_only'}
           for i, x in enumerate(d['product_inputs'])]
    return ids + [{'index': len(ids) + 1, 'use': 'creative_style_only'},
                  {'index': len(ids) + 2, 'use': 'composition_guide_only'}]


def variant(d, i):
    return d['variant_group']['variants'][i]


class VariantGroupTests(unittest.TestCase):
    def setUp(self):
        self.td = tempfile.TemporaryDirectory()
        self.addCleanup(self.td.cleanup)
        self.root = Path(self.td.name)
        self.path = self.root / 'contract.json'

    def test_every_declared_variant_is_shown_compactly_within_150_words(self):
        for n in (2, 3, 4, 9):
            for role in ('hero', 'studio_alt'):
                with self.subTest(n=n, role=role):
                    d = {**contract(self.root, n, role), **LIMITS}
                    self.assertIs(vg.check_sources(d, self.path, self.root), d['variant_group'])
                    groups, first = [], 1
                    for i in range(1, n + 1):
                        size = 2 if i in (1, n) else 1
                        groups.append(','.join(str(j) for j in range(first, first + size)))
                        first += size
                    line = vg.SHOW.format(n, '|'.join(groups))  # every variant, direct input order
                    lines = gen.prompt(d, NAME, inputs(d), FRAMING).splitlines()
                    self.assertTrue(lines[lines.index(line) + 1].startswith('- Palette: '))
                    self.assertIn("intact every variant's bag body", lines[0])
                    self.assertIn("own originals' colors/details override palette", line)
                    self.assertLessEqual(len(' '.join(lines).split()), 150)

    def test_focus_roles_and_unmarked_contracts_keep_prompt_bytes(self):
        focus = contract(self.root, 9, 'studio')
        self.assertEqual(len(focus['product_inputs']), 2)  # only the focus variant's originals
        vg.check_sources(focus, self.path, self.root)
        self.assertEqual(gen.prompt(focus, NAME, inputs(focus), FRAMING),
                         gen.prompt(without(focus, 'variant_group'), NAME, inputs(focus), FRAMING))
        grouped = contract(self.root, 9, 'hero')
        new = gen.prompt(grouped, NAME, inputs(grouped), FRAMING)
        old = gen.prompt(without(grouped, 'variant_group'), NAME, inputs(grouped), FRAMING)
        line = vg.clause(grouped, inputs(grouped))
        self.assertEqual(new.replace("every variant's ", '').replace(line + '\n', ''), old)
        with self.assertRaisesRegex(ValueError, 'handbag or jewelry'):
            gen.validate_contract({**grouped, 'product_type': 'perfume'})

    def test_bad_missing_or_foreign_variant_identity_is_rejected(self):
        root = self.root
        cases = (
            (lambda d: variant(d, 3).update(identity=identity(root, 'handbag', 4, model='Roman Stud')), 'foreign model'),
            (lambda d: variant(d, 2).update(identity=variant(d, 1)['identity']), 'distinct sourced'),
            (lambda d: variant(d, 4)['identity']['identity']['color'].update(reference_ids=[]), 'references: color'),
            (lambda d: write(root, 'v6-0.png', (1, 2, 3)), 'reference bytes changed'),
            (lambda d: d['product_inputs'].pop(5), 'exactly the shown variants'),
            (lambda d: d['product_inputs'].insert(0, d['product_inputs'].pop(3)), 'in variant order'),
            (lambda d: d['variant_group'].update(variants=d['variant_group']['variants'][:1]), 'two or more'),
            (lambda d: d['variant_group'].update(focus='v2'), 'focus must name'),
            (lambda d: d['variant_group'].update(grouped_roles=['hero', 'studio', 'extra']), 'one or two'),
            (lambda d: d['variant_group']['availability'].pop('stock_check'), 'brand_verified'),
            (lambda d: write(root, 'price-list.xlsm', b'changed'), 'stock_check bytes changed'),
        )
        for mutate, message in cases:
            d = contract(root)
            mutate(d)
            with self.subTest(message=message), self.assertRaisesRegex(ValueError, message):
                vg.check_sources(d, self.path, root)
        jewelry = contract(root, 3, kind='jewelry')
        self.assertIs(vg.check_sources(jewelry, self.path, root), jewelry['variant_group'])
        variant(jewelry, 1)['identity']['identity']['brand']['value'] = 'Cartier'
        with self.assertRaisesRegex(ValueError, 'foreign brand'):
            vg.check_sources(jewelry, self.path, root)

    def test_requested_views_bind_shown_variants_while_unshown_siblings_still_authenticate(self):
        def interior(d, *indices):
            for i in indices:
                ref = variant(d, i)['identity']['references'][0]
                ref['views'] = [*ref['views'], 'interior']

        def focus():
            d = contract(self.root, 4, 'studio')  # focus v1 shown alone; v2-v4 unshown
            d['handbag_views'] = ['interior', 'front']
            return d
        d = focus()
        with self.assertRaisesRegex(ValueError, 'requested views: interior'):
            vg.check_sources(d, self.path, self.root)  # the shown focus original must itself cover the interior
        interior(d, 0)
        self.assertIs(vg.check_sources(d, self.path, self.root), d['variant_group'])  # unshown siblings lack interior
        cases = ((lambda d: write(self.root, 'v3-0.png', (1, 2, 3)), 'reference bytes changed'),
                 (lambda d: variant(d, 2)['identity']['references'][0].update(views=['side']), 'requested views: front'),
                 (lambda d: variant(d, 3)['identity']['identity']['color'].update(reference_ids=[]), 'references: color'))
        for mutate, message in cases:
            d = focus()
            interior(d, 0)
            mutate(d)
            with self.subTest(message=message), self.assertRaisesRegex(ValueError, message):
                vg.check_sources(d, self.path, self.root)  # unshown variants are still fully authenticated
        grouped = contract(self.root, 4, 'hero')
        grouped['handbag_views'] = ['interior', 'front']
        interior(grouped, 0, 1, 3)
        with self.assertRaisesRegex(ValueError, 'requested views: interior'):
            vg.check_sources(grouped, self.path, self.root)  # shown v3 lacks the requested interior
        interior(grouped, 2)
        self.assertIs(vg.check_sources(grouped, self.path, self.root), grouped['variant_group'])

    def test_request_body_carries_group_and_unsupported_compiler_rejects(self):
        d = contract(self.root)
        with patch('variant_group.check_sources') as check:
            self.assertEqual(build(d)['variant_group'], d['variant_group'])
        check.assert_called_once()
        self.assertNotIn('variant_group', build(without(d, 'variant_group')))  # unmarked body unchanged
        with self.assertRaisesRegex(ValueError, 'variant_group compiles only'):
            build(without(d, 'framing_policy_revision'))

    def test_marked_siblings_share_one_group_and_historical_siblings_are_ignored(self):
        d = contract(self.root)
        folder = self.root / 'contracts'
        folder.mkdir()
        path = folder / 'hero.json'
        path.write_text(json.dumps(d))
        (folder / 'studio.json').write_text(json.dumps({**d, 'role': 'studio'}))
        (folder / 'historical.json').write_text(json.dumps(without({**d, 'role': 'extra'}, 'variant_group')))
        vg.check_siblings(d, self.root, path)
        other = {**d['variant_group'], 'grouped_roles': ['hero']}
        request_dir = self.root / 'requests' / 'img-x'
        request_dir.mkdir(parents=True)
        (request_dir / 'request.json').write_text(json.dumps({'job': d['job'], 'variant_group': other}))
        with self.assertRaisesRegex(ValueError, 'one group per product set'):
            vg.check_siblings(d, self.root, path)


if __name__ == '__main__':
    unittest.main()

"""primary-contact-separate-r1: the actual primary_box and primary_contact_box are measured independently; their union is protected.
A contact-only rectangle never stands in for the primary object. Exports stay advisory; no pass, gate, retry or invented bounds."""
import json, os, shutil, sys, tempfile, unittest
from pathlib import Path
from unittest.mock import patch
from PIL import Image
SCRIPTS = Path(__file__).resolve().parents[1] / 'scripts'
paths = [str(SCRIPTS)] + ([os.environ['BELLE_CARD_TEST_DEPENDENCIES']] if os.environ.get('BELLE_CARD_TEST_DEPENDENCIES') else [])
sys.path[:0] = [p for p in paths if p not in sys.path[:len(paths)]]
import card_crop_planner as planner
import first_try_image_exports as adapter
from primary_object_generation import BOXED
from scent_card_variants import DESIGN, SURROUND
import tests.test_cloud_derived_ordinary as cdt
ROOT = Path(__file__).resolve().parents[1]
PROFILES = json.loads((ROOT / 'config/export-profiles.json').read_text())['profiles']
# Actual Osmanthe first-try measurements: bottle-only primary and a disjoint local contact strip below it.
SIZE = (1448, 1086)
HERO_PRIMARY, HERO_CONTACT = [598, 161, 850, 932], [586, 916, 872, 950]
STUDIO_PRIMARY, STUDIO_CONTACT = [475, 20, 979, 981], [687, 923, 995, 1018]
ZERO = {'left': 0, 'top': 0, 'right': 0, 'bottom': 0}
CONTACT_ONLY = 'No measured primary_box; primary-object clipping is unverified (primary_contact_box is contact-only evidence, never the full object).'
PRIMARY_ONLY = 'No measured primary_contact_box; necessary contact containment is unverified.'
NEITHER = 'No available primary measurement; genuine centered crop unreviewed.'
DEPENDENCIES = ('card_crop_planner.py', 'export_media.py', 'compose_image_set.py', 'scent_card_blur.py', 'scent_card_surround.py', 'fixed_card_logo.py', 'fixed_logo_slots.py')
SEASONAL_KEYS = {'fit', 'crop_box_pixels', 'output_size', 'scaled_content_size', 'native_content_size', 'offset', 'upscaled', 'measured_primary_edge_loss_pixels', 'protection_basis'}


def union(a, b):
    return [min(a[0], b[0]), min(a[1], b[1]), max(a[2], b[2]), max(a[3], b[3])]


class MeasuredBoundsTests(unittest.TestCase):
    def test_cases(self):
        for measure, expected, basis in [({'primary_box': HERO_PRIMARY, 'primary_contact_box': HERO_CONTACT}, (HERO_PRIMARY, HERO_CONTACT, union(HERO_PRIMARY, HERO_CONTACT)), 'primary_contact_union'),
                                         ({'primary_contact_box': HERO_CONTACT}, (None, HERO_CONTACT, HERO_CONTACT), 'contact_only_primary_unknown'),
                                         ({'primary_box': HERO_PRIMARY}, (HERO_PRIMARY, None, HERO_PRIMARY), 'primary_only_contact_unknown'),
                                         ({}, (None, None, None), 'none')]:
            with self.subTest(basis=basis):
                advisories = []
                got = adapter.measured_bounds(measure, SIZE, advisories)
                self.assertEqual((got, advisories), (expected, []))
                self.assertEqual(adapter.separate_losses([0, 0, 1448, 1086], *got)['measured_bounds_basis'], basis)
        # Contact containing the primary: the union is the contact itself (legacy/union-style bounds unchanged).
        self.assertEqual(adapter.measured_bounds({'primary_box': [600, 240, 800, 840], 'primary_contact_box': [580, 240, 820, 860]}, (1920, 1080), [])[2], [580, 240, 820, 860])

    def test_malformed_primary_beside_contact_is_advisory_alone_still_fails(self):
        advisories = []
        self.assertEqual(adapter.measured_bounds({'primary_box': [0, 0, 5000, 10], 'primary_contact_box': HERO_CONTACT}, SIZE, advisories), (None, HERO_CONTACT, HERO_CONTACT))
        self.assertEqual(len(advisories), 1)
        self.assertTrue(advisories[0].startswith('Malformed primary_box ignored') and 'unverified' in advisories[0])
        with self.assertRaisesRegex(ValueError, 'real native measurement'):
            adapter.measured_bounds({'primary_box': [0, 0, 5000, 10]}, SIZE, [])
        with self.assertRaisesRegex(ValueError, 'real native measurement'):
            adapter.measured_bounds({'primary_box': HERO_PRIMARY, 'primary_contact_box': [0, 0, 5000, 10]}, SIZE, [])

    def test_scalar_primary_beside_contact_is_advisory_alone_still_fails(self):
        # Formerly ignored scalar metadata (42, true) beside a valid contact raised TypeError from len().
        for scalar in (42, True):
            with self.subTest(primary=scalar):
                advisories = []
                self.assertEqual(adapter.measured_bounds({'primary_box': scalar, 'primary_contact_box': HERO_CONTACT}, SIZE, advisories), (None, HERO_CONTACT, HERO_CONTACT))
                self.assertEqual(len(advisories), 1)
                self.assertTrue(advisories[0].startswith('Malformed primary_box ignored') and 'unverified' in advisories[0])
                self.assertEqual(adapter.separate_losses([0, 0, 1448, 1086], None, HERO_CONTACT, HERO_CONTACT)['measured_bounds_basis'], 'contact_only_primary_unknown')
                with self.assertRaises(TypeError):
                    adapter.measured_bounds({'primary_box': scalar}, SIZE, [])
                for contact in (scalar, [0, 0, 5000, 10]):
                    with self.assertRaises((TypeError, ValueError)):
                        adapter.measured_bounds({'primary_box': HERO_PRIMARY, 'primary_contact_box': contact}, SIZE, [])
                    with self.assertRaises((TypeError, ValueError)):
                        adapter.measured_bounds({'primary_box': scalar, 'primary_contact_box': contact}, SIZE, [])

    def test_crop_geometry_output_unchanged_for_seasonal_r86(self):
        for target in ([1440, 1440], [1080, 1350], [1920, 1080]):
            g = adapter.crop_geometry(SIZE, target)
            self.assertEqual(set(g), SEASONAL_KEYS)
            self.assertIsNone(g['measured_primary_edge_loss_pixels'])
            self.assertNotIn('primary_measurement_revision', g)


class RunFixture(unittest.TestCase):
    def setUp(self):
        self.root = root = Path(tempfile.mkdtemp()).resolve()
        self.addCleanup(shutil.rmtree, root)
        (root / 'config').mkdir()
        (root / 'config/export-profiles.json').write_bytes((ROOT / 'config/export-profiles.json').read_bytes())
        # run() pins its actual renderer dependencies under ROOT/scripts at the end; stage the real bytes, never placeholders.
        (root / 'scripts').mkdir()
        for name in DEPENDENCIES:
            shutil.copyfile(SCRIPTS / name, root / 'scripts' / name)
        Image.effect_noise(SIZE, 64).convert('RGB').save(root / 'source.png')  # textured, so crop/byte comparisons are meaningful
        Image.new('RGBA', (8, 8)).save(root / 'logo.png')
        (root / 'binding.json').write_text('{}')
        (root / 'notes.json').write_text('{"layers": []}')
        self.logo_calls, self.card_calls = {}, {}

    def run_spec(self, measurements, profiles=(), designs=(), boxed=False, **extra):
        root = self.root
        (root / 'contract.json').write_text(json.dumps({'boxed_group_centering_revision': BOXED} if boxed else {}))
        pins = {k: {'path': v, 'sha256': adapter.sha(root / v)} for k, v in (('source', 'source.png'), ('logo', 'logo.png'), ('contract', 'contract.json'),
                                                                             ('generation_binding', 'binding.json'), ('notes_spec', 'notes.json'))}
        name = 'run%d' % (len(list((root / 'outputs').glob('*'))) if (root / 'outputs').exists() else 0)
        spec = {'job': 'j', 'role': 'studio_alt' if boxed else 'hero', 'product_type': 'perfume', 'output_dir': 'outputs/' + name, 'measurements': measurements,
                'profiles': list(profiles), 'card_designs': list(designs), **pins, **extra}
        (root / (name + '.json')).write_text(json.dumps(spec))
        chain = {'job': 'j', 'role': spec['role'], 'contract_sha256': pins['contract']['sha256']}
        crop = lambda src, g: Image.open(src).convert('RGBA').crop(tuple(g['crop_box_pixels'])).resize(tuple(g['output_size']))

        def logo(frame, mark, member, **kw):
            self.logo_calls[member] = kw['exclusion_boxes']
            return Image.new('RGBA', frame.size, (0, 0, 0, 0)), {'anchor': 'auto'}

        def card(scene, mark, notes, design, local):
            self.card_calls[design] = local
            return Image.new('RGBA', (1440, 1440)), {'advisory_geometry_issues': []}
        with patch.object(adapter, 'ROOT', root), patch('production_scope.load_effective', return_value=({'ordinary': [{'id': 'j'}]}, None)), \
                patch.object(adapter, 'verify_chain', return_value=chain), patch.object(adapter, 'image_crop_frame', side_effect=crop), \
                patch.object(adapter, 'select_photo_logo', side_effect=logo), patch.object(adapter, 'card', side_effect=card), \
                patch.object(adapter.c, 'logo_image', return_value=Image.new('RGBA', (8, 8))):
            result = adapter.run(root / (name + '.json'))
        for e in result['exports']:
            self.assertFalse(e['quality_pass_claimed'])
            self.assertEqual((e['quality_status'], e['visual_review_performed']), ('known_defects_or_unreviewed', False))
            self.assertEqual(e['geometry']['primary_measurement_revision'], adapter.MEASUREMENT)
        self.assertFalse(result['quality_pass_claimed'])
        self.assertEqual({k: v['sha256'] for k, v in result['renderer_dependencies'].items()}, {n: adapter.sha(SCRIPTS / n) for n in DEPENDENCIES})
        return {e['member']: e for e in result['exports']}


class OrdinaryRunTests(RunFixture):
    def test_osmanthe_hero_cap_cut_hidden_by_contact_only_measurement_is_now_protected(self):
        target = PROFILES['landscape']['size']
        # The bug: the existing contact-centred landscape crop loses 115 px of the actual cap while reporting contact zero.
        old = adapter.crop_geometry(SIZE, target, HERO_CONTACT)
        self.assertEqual(old['crop_box_pixels'], [8, 276, 1448, 1086])
        self.assertEqual((old['measured_primary_edge_loss_pixels'], adapter.loss(old['crop_box_pixels'], HERO_PRIMARY)['top']), (ZERO, 115))
        e = self.run_spec({'primary_box': HERO_PRIMARY, 'primary_contact_box': HERO_CONTACT}, profiles=['landscape'])['landscape']
        g = e['geometry']
        self.assertEqual(g['crop_box_pixels'], [8, 150, 1448, 960])
        self.assertEqual((g['measured_primary_edge_loss_pixels'], g['measured_contact_edge_loss_pixels'], g['measured_protection_edge_loss_pixels']), (ZERO, ZERO, ZERO))
        self.assertEqual((g['protection_box_pixels'], g['measured_bounds_basis']), ([586, 161, 872, 950], 'primary_contact_union'))
        self.assertFalse(any(d.startswith(('Actual measured', 'No measured', 'No available')) for d in e['known_defects']))
        # Logo exclusion covers the whole union (cap included), not only the contact strip.
        sx = target[0] / 1440
        self.assertEqual([round(v, 6) for v in self.logo_calls['landscape'][0]], [round(v, 6) for v in [(586 - 8) * sx, (161 - 150) * sx, (872 - 8) * sx, (950 - 150) * sx]])

    def test_osmanthe_studio_unavoidable_clipping_reported_separately(self):
        target = PROFILES['landscape']['size']
        self.assertEqual(adapter.loss(adapter.crop_geometry(SIZE, target, STUDIO_CONTACT)['crop_box_pixels'], STUDIO_PRIMARY)['top'], 256)
        e = self.run_spec({'primary_box': STUDIO_PRIMARY, 'primary_contact_box': STUDIO_CONTACT}, profiles=['landscape'])['landscape']
        g = e['geometry']
        self.assertEqual(g['crop_box_pixels'], adapter.crop_geometry(SIZE, target, union(STUDIO_PRIMARY, STUDIO_CONTACT))['crop_box_pixels'])
        p, k = g['measured_primary_edge_loss_pixels'], g['measured_contact_edge_loss_pixels']
        self.assertTrue(0 < p['top'] < 256 and p['bottom'] > 0 and k['bottom'] > 0 and k['top'] == 0)
        self.assertIn('Actual measured primary_box clipped: ' + json.dumps(p, sort_keys=True), e['known_defects'])
        self.assertIn('Actual measured primary_contact_box clipped: ' + json.dumps(k, sort_keys=True), e['known_defects'])
        self.assertNotIn('Actual measured primary/contact clipped', ' '.join(e['known_defects']))

    def test_contact_containing_primary_keeps_existing_crops_for_every_profile(self):
        primary, contact = [600, 300, 800, 900], [560, 280, 840, 960]
        exports = self.run_spec({'primary_box': primary, 'primary_contact_box': contact}, profiles=list(PROFILES))
        for member, e in exports.items():
            with self.subTest(member=member):
                old = adapter.crop_geometry(SIZE, PROFILES[member]['size'], contact)
                self.assertEqual(e['geometry']['crop_box_pixels'], old['crop_box_pixels'])
                self.assertEqual(e['geometry']['measured_protection_edge_loss_pixels'], old['measured_primary_edge_loss_pixels'])
                self.assertEqual(self.logo_calls[member], [adapter.mapped(contact, old['crop_box_pixels'], PROFILES[member]['size'])])
                expected = Image.open(self.root / 'source.png').convert('RGBA').crop(tuple(old['crop_box_pixels'])).resize(tuple(PROFILES[member]['size'])).convert('RGB')
                self.assertEqual(Image.open(self.root / e['native']['path']).convert('RGB').tobytes(), expected.tobytes())

    def test_contact_only_primary_unknown_and_crop_unchanged(self):
        target = PROFILES['square']['size']
        e = self.run_spec({'primary_contact_box': HERO_CONTACT}, profiles=['square'])['square']
        g = e['geometry']
        self.assertEqual(g['crop_box_pixels'], adapter.crop_geometry(SIZE, target, HERO_CONTACT)['crop_box_pixels'])
        self.assertIsNone(g['measured_primary_edge_loss_pixels'])
        self.assertEqual((g['measured_contact_edge_loss_pixels'], g['measured_bounds_basis']), (ZERO, 'contact_only_primary_unknown'))
        self.assertIn(CONTACT_ONLY, e['known_defects'])

    def test_primary_only_contact_unknown(self):
        e = self.run_spec({'primary_box': HERO_PRIMARY}, profiles=['square'])['square']
        g = e['geometry']
        self.assertEqual(g['crop_box_pixels'], adapter.crop_geometry(SIZE, PROFILES['square']['size'], HERO_PRIMARY)['crop_box_pixels'])
        self.assertIsNone(g['measured_contact_edge_loss_pixels'])
        self.assertEqual((g['measured_primary_edge_loss_pixels'], g['measured_bounds_basis']), (ZERO, 'primary_only_contact_unknown'))
        self.assertEqual(e['known_defects'].count(PRIMARY_ONLY), 1)

    def test_neither_measured_stays_unknown_without_invented_geometry(self):
        e = self.run_spec({}, profiles=['square'])['square']
        g = e['geometry']
        self.assertEqual(g['crop_box_pixels'], adapter.crop_geometry(SIZE, PROFILES['square']['size'])['crop_box_pixels'])
        for key in ('measured_primary_edge_loss_pixels', 'measured_contact_edge_loss_pixels', 'measured_protection_edge_loss_pixels', 'protection_box_pixels'):
            self.assertIsNone(g[key])
        self.assertEqual((g['measured_bounds_basis'], self.logo_calls['square']), ('none', []))
        self.assertIn(NEITHER, e['known_defects'])

    def test_malformed_primary_beside_contact_exports_with_advisory(self):
        e = self.run_spec({'primary_box': [0, 0, 5000, 10], 'primary_contact_box': HERO_CONTACT}, profiles=['square'], designs=[SURROUND])
        for member in ('square', SURROUND):
            d = e[member]['known_defects']
            self.assertTrue(any(x.startswith('Malformed primary_box ignored') for x in d))
            self.assertIn(CONTACT_ONLY, d)
            self.assertIsNone(e[member]['geometry']['measured_primary_edge_loss_pixels'])
        self.assertEqual(e['square']['geometry']['crop_box_pixels'], adapter.crop_geometry(SIZE, PROFILES['square']['size'], HERO_CONTACT)['crop_box_pixels'])
        with self.assertRaisesRegex(ValueError, 'real native measurement'):
            self.run_spec({'primary_box': [0, 0, 5000, 10]}, profiles=['square'])

    def test_scalar_primary_beside_contact_exports_contact_only_with_advisory(self):
        contact_only = self.run_spec({'primary_contact_box': HERO_CONTACT}, profiles=['square'], designs=[DESIGN])
        for scalar in (42, True):
            with self.subTest(primary=scalar):
                e = self.run_spec({'primary_box': scalar, 'primary_contact_box': HERO_CONTACT}, profiles=['square'], designs=[DESIGN, SURROUND])
                for member in ('square', DESIGN, SURROUND):
                    g, d = e[member]['geometry'], e[member]['known_defects']
                    self.assertTrue(any(x.startswith('Malformed primary_box ignored') for x in d))
                    self.assertIn(CONTACT_ONLY, d)
                    self.assertIsNone(g['measured_primary_edge_loss_pixels'])
                    self.assertEqual((g['protection_box_pixels'], g['measured_bounds_basis']), (HERO_CONTACT, 'contact_only_primary_unknown'))
                self.assertEqual(e['square']['geometry']['crop_box_pixels'], contact_only['square']['geometry']['crop_box_pixels'])
                self.assertEqual(e[DESIGN]['geometry']['half_card_centering']['status'], 'primary_box_missing')
                with self.assertRaises(TypeError):
                    self.run_spec({'primary_box': scalar}, profiles=['square'])


class CardAndBoxedRunTests(RunFixture):
    def test_half_card_and_surround_crops_unchanged_but_cards_protect_the_union(self):
        u = union(HERO_PRIMARY, HERO_CONTACT)
        e = self.run_spec({'primary_box': HERO_PRIMARY, 'primary_contact_box': HERO_CONTACT}, designs=[DESIGN, SURROUND])
        half, report = planner.half_card(SIZE, HERO_PRIMARY, HERO_CONTACT)
        self.assertEqual(e[DESIGN]['geometry']['crop_box_pixels'], half)
        self.assertEqual(e[DESIGN]['geometry']['half_card_centering'], report)
        # choose() already unions subject and protected, so passing the union plans exactly as before. Here no genuine
        # square fits the surround zones either way: the existing advisory fallback is kept, now centred on the union.
        for protected in (HERO_CONTACT, u):
            with self.assertRaisesRegex(ValueError, 'No genuine contained square'):
                planner.choose(SIZE, HERO_PRIMARY, protected, SURROUND)
        self.assertEqual(e[SURROUND]['geometry']['crop_box_pixels'], adapter.crop_geometry(SIZE, [1440, 1440], u)['crop_box_pixels'])
        self.assertTrue(any(d.startswith('No genuine contained square') for d in e[SURROUND]['known_defects']))
        for design in (DESIGN, SURROUND):
            crop = e[design]['geometry']['crop_box_pixels']
            self.assertEqual(self.card_calls[design], [u[i] - crop[i % 2] for i in range(4)])
            self.assertEqual(e[design]['geometry']['measured_primary_edge_loss_pixels'], adapter.loss(crop, HERO_PRIMARY))

    def test_half_card_contact_only_keeps_legacy_planning_and_unknown_primary(self):
        e = self.run_spec({'primary_contact_box': HERO_CONTACT}, designs=[DESIGN])[DESIGN]
        try:
            expected = planner.choose(SIZE, HERO_CONTACT, HERO_CONTACT, DESIGN)
        except ValueError:
            expected = adapter.crop_geometry(SIZE, [1440, 1440], HERO_CONTACT)['crop_box_pixels']
        self.assertEqual(e['geometry']['crop_box_pixels'], expected)
        self.assertEqual(e['geometry']['half_card_centering']['status'], 'primary_box_missing')
        self.assertIsNone(e['geometry']['measured_primary_edge_loss_pixels'])
        self.assertIn(CONTACT_ONLY, e['known_defects'])

    def test_half_card_primary_only_contact_advisory_not_duplicated(self):
        e = self.run_spec({'primary_box': HERO_PRIMARY}, designs=[DESIGN])[DESIGN]
        self.assertEqual(e['known_defects'].count(PRIMARY_ONLY), 1)

    def test_boxed_studio_centres_group_while_keeping_the_union(self):
        group = [400, 150, 1300, 960]
        target = PROFILES['feed']['size']
        e = self.run_spec({'primary_box': HERO_PRIMARY, 'primary_contact_box': HERO_CONTACT, 'complete_group_box': group}, profiles=['feed'], boxed=True)['feed']
        expected = adapter.boxed_crop(SIZE, target, union(HERO_PRIMARY, HERO_CONTACT), group, [])
        g = e['geometry']
        self.assertEqual((g['crop_box_pixels'], g['group_centering']), (expected['crop_box_pixels'], expected['group_centering']))
        self.assertEqual(g['measured_primary_edge_loss_pixels'], adapter.loss(g['crop_box_pixels'], HERO_PRIMARY))
        self.assertFalse(g['group_centering']['quality_pass_claimed'])
        # The contact-only shift bounds would differ from the union's: the cap is now part of the kept region.
        self.assertTrue(all(adapter.loss(g['crop_box_pixels'], union(HERO_PRIMARY, HERO_CONTACT))[s] == 0 for s in ('top', 'bottom')))

    def test_boxed_missing_group_centres_union(self):
        target = PROFILES['feed']['size']
        e = self.run_spec({'primary_box': HERO_PRIMARY, 'primary_contact_box': HERO_CONTACT}, profiles=['feed'], boxed=True)['feed']
        self.assertEqual(e['geometry']['crop_box_pixels'], adapter.crop_geometry(SIZE, target, union(HERO_PRIMARY, HERO_CONTACT))['crop_box_pixels'])
        self.assertEqual(e['geometry']['group_centering']['status'], 'complete_group_box_missing')
        self.assertTrue(any('No measured complete_group_box' in d for d in e['known_defects']))


class CloudDerivedSeparationTests(cdt.Fixture):
    """Cloud-derived ordinary keeps group centring and baked-logo handling; primary and contact losses are separate."""
    spec = cdt.ExporterTests.spec
    run_spec = cdt.ExporterTests.run_spec

    def test_group_centring_and_baked_logo_unchanged_with_separate_losses(self):
        primary, contact = [14, 1, 16, 4], [13, 6, 16, 8]
        r = self.run_spec(self.spec('separate', measurements={'group_box': [14, 2, 16, 7], 'baked_logo_box': [8, 1, 10, 2], 'primary_box': primary, 'primary_contact_box': contact}))
        e = {x['member']: x for x in r['exports']}
        sq = e['square']['geometry']
        self.assertEqual((sq['crop_box_pixels'], e['landscape']['geometry']['crop_box_pixels']), ([7, 0, 16, 9], [0, 0, 16, 9]))
        self.assertEqual(sq['group_centering']['residual_output_pixels'], [2.3, 0.0])
        self.assertEqual([x['geometry']['baked_logo']['classification'] for x in e.values()], ['retained_source_pixels'] * 2)
        self.assertEqual((sq['measured_primary_edge_loss_pixels'], sq['measured_contact_edge_loss_pixels']), (ZERO, ZERO))
        self.assertEqual((sq['protection_box_pixels'], sq['measured_bounds_basis']), ([13, 1, 16, 8], 'primary_contact_union'))
        for x in e.values():
            self.assertFalse(x['quality_pass_claimed'])
            self.assertFalse(any(d.startswith(('Actual measured', 'No measured')) for d in x['known_defects']))


if __name__ == '__main__':
    unittest.main()

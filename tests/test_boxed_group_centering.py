"""AGENTS r121: marked boxed perfume studios centre bottle + closed box as one group; unmarked bytes unchanged."""
import json, subprocess, sys, tempfile, unittest
from pathlib import Path
from unittest.mock import patch
from PIL import Image
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import first_try_image_exports as adapter
import generation_framing
import image_crop_guide as guide
import image_request as request
import packaging_arrangement
import primary_object_generation as gen
import studio_set
from tests.test_creative_adaptation_r2 import BOX, LIMITS, LONG_NAME, R1, R2, bag, hero, worst_studio
from tests.test_studio_set_variety import FRAMING, INPUTS, r2

ROOT = Path(__file__).resolve().parents[1]
MARK = {'boxed_group_centering_revision': gen.BOXED}
BOXED_FRAMING = ({}, '', {'revision': gen.GUIDE_REVISION, 'boxed_group_centering': gen.BOXED})
WIDE, CONTACT = (1920, 1080), [580, 240, 820, 860]


def boxed(role='studio_alt', **extra):
    return {**r2(role, packaging_visible=True), **R2, **MARK, **extra}


def plain(d):
    return {k: v for k, v in d.items() if k not in MARK}


class BoxedStudioPromptTests(unittest.TestCase):
    def test_marked_prompt_replaces_only_the_guide_line(self):
        old = gen.prompt(plain(boxed()), 'Exact perfume', INPUTS, FRAMING).splitlines()
        new = gen.prompt(boxed(), 'Exact perfume', INPUTS, BOXED_FRAMING).splitlines()
        self.assertEqual(new, [gen.BOXED_LINE] + old[1:])
        self.assertIn('Secondary scenery may cross crop edges.', old[0])  # unmarked keeps the old line
        self.assertIn(BOX, new[2])

    def test_worst_case_marked_ingredient_studio_fits_150_words(self):
        d = {**worst_studio(), **MARK}
        text = gen.prompt(d, LONG_NAME, INPUTS, BOXED_FRAMING)
        for part in (gen.BOXED_LINE, BOX, '- Source limits: ' + LIMITS['source_constraints'][0],
                     studio_set.CLUSTERS.format(studio_set.validate(d))):
            self.assertIn(part, text)
        self.assertLessEqual(len(text.split()), 150)
        unmarked_first = gen.prompt(worst_studio(), LONG_NAME, INPUTS, FRAMING).splitlines()[0]
        self.assertLessEqual(len(gen.BOXED_LINE.split()), len(unmarked_first.split()))

    def test_marker_applies_only_to_r2_boxed_perfume_studios(self):
        cases = [({**boxed(), 'boxed_group_centering_revision': 'boxed-group-centering-r2'}, 'unsupported boxed_group'),
                 ({**hero(packaging_visible=True), **R2, **MARK}, 'applies only'),
                 (boxed(packaging_visible=False), 'applies only'),
                 ({**bag('extra'), **R2, **MARK, 'packaging_visible': True}, 'applies only'),
                 ({**boxed(), **R1}, 'requires creative-adaptation-r2'),
                 ({k: v for k, v in boxed().items() if k != 'creative_adaptation_revision'}, 'requires creative-adaptation-r2')]
        for d, message in cases:
            with self.subTest(message=message, role=d['role']), self.assertRaisesRegex(ValueError, message):
                gen.validate_contract(d)

    def test_prompt_and_guide_must_agree(self):
        for d, framing in ((boxed(), FRAMING), (plain(boxed()), BOXED_FRAMING)):
            with self.subTest(marked='boxed_group_centering_revision' in d), self.assertRaisesRegex(ValueError, 'prompt and guide must match'):
                gen.prompt(d, 'Exact perfume', INPUTS, framing)

    def test_historical_compilers_reject_marker(self):
        d = {'job': 'j', 'role': 'studio_alt', **MARK}
        with patch.object(request.direction, 'validate_scene_contract_r3', return_value=d), \
                patch.object(request, 'validate_necklace_role_palette'), patch.object(request, 'validate_scene_reference'), \
                patch.object(studio_set, 'validate'), patch.object(packaging_arrangement, 'check'), \
                self.assertRaisesRegex(ValueError, 'boxed_group_centering_revision compiles only through primary-object'):
            request.build_request(Path('contract.json'))


class BoxedStudioGuideTests(unittest.TestCase):
    def test_unmarked_guide_unchanged_and_marked_guide_centres_the_pair(self):
        plain_meta = guide.metadata(1536, 1152, 'perfume', revision=gen.GUIDE_REVISION)
        marked = guide.metadata(1536, 1152, 'perfume', revision=gen.GUIDE_REVISION, boxed_group=True)
        self.assertNotIn('boxed_group_centering', plain_meta)
        self.assertIn('secondary packaging and decor may extend beyond it', plain_meta['guidance'])
        self.assertEqual({k: v for k, v in marked.items() if k not in ('boxed_group_centering', 'guidance')},
                         {k: v for k, v in plain_meta.items() if k != 'guidance'})
        self.assertEqual((marked['boxed_group_centering'], marked['guidance']), (gen.BOXED, gen.BOXED_GUIDANCE))
        self.assertNotIn('packaging', marked['guidance'])
        self.assertNotEqual(gen.draw(marked).tobytes(), gen.draw(plain_meta).tobytes())
        for kwargs, message in (({'product_type': 'handbag', 'revision': gen.GUIDE_REVISION}, 'perfume-only'),
                                ({'revision': guide.PRIMARY_REVISION}, 'requires the primary-object guide')):
            with self.subTest(message=message), self.assertRaisesRegex(ValueError, message):
                guide.metadata(1536, 1152, boxed_group=True, **kwargs)

    def test_render_bind_validate_and_cli(self):
        d = boxed()
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            guide.render(root / 'marked.png', revision=gen.GUIDE_REVISION, product_type='perfume', boxed_group=True)
            guide.render(root / 'plain.png', revision=gen.GUIDE_REVISION, product_type='perfume')

            def bind(contract, name):
                png = root / (name + '.png')
                return {**contract, 'framing_guidance': {'revision': gen.GUIDE_REVISION, 'product_type': 'perfume', 'master_size': [1536, 1152]},
                        'crop_guide': [{'path': png.name, 'sha256': guide.sha(png),
                                        'metadata': {'path': png.with_suffix('.json').name, 'sha256': guide.sha(png.with_suffix('.json'))}}]}
            descriptor, _, meta = generation_framing.validate(bind(d, 'marked'), root / 'contract.json', root, True)
            self.assertEqual((descriptor['path'], meta['boxed_group_centering']), ('marked.png', gen.BOXED))
            self.assertIn(gen.BOXED_LINE, gen.prompt(d, 'Exact perfume', INPUTS, (descriptor, '', meta)))
            for contract, name in ((d, 'plain'), (plain(d), 'marked')):
                with self.subTest(guide=name), self.assertRaisesRegex(ValueError, 'primary guide metadata differs'):
                    generation_framing.validate(bind(contract, name), root / 'contract.json', root, True)
            cli = root / 'cli.png'
            subprocess.run([sys.executable, str(ROOT / 'scripts/image_crop_guide.py'), str(cli),
                            '--revision', gen.GUIDE_REVISION, '--boxed-group'], check=True)
            self.assertEqual(cli.read_bytes(), (root / 'marked.png').read_bytes())
            self.assertEqual(json.loads(cli.with_suffix('.json').read_text()), json.loads((root / 'marked.json').read_text()))


class BoxedStudioExportTests(unittest.TestCase):
    def test_group_centre_replaces_bottle_centre(self):
        defects = []
        g = adapter.boxed_crop(WIDE, [1080, 1350], CONTACT, [600, 240, 1100, 840], defects)
        self.assertEqual(adapter.crop_geometry(WIDE, [1080, 1350], CONTACT)['crop_box_pixels'], [268, 0, 1132, 1080])  # bottle-centred default
        self.assertEqual(g['crop_box_pixels'], [418, 0, 1282, 1080])
        r = g['group_centering']
        self.assertEqual((r['residual_pixels'], r['constraints'], r['centered_within_tolerance'], r['status']), ([0, 0], [], True, 'group_centered'))
        self.assertFalse(any(g['measured_primary_edge_loss_pixels'].values()))
        self.assertEqual((r['quality_pass_claimed'], defects), (False, []))

    def test_minimal_primary_shift_and_source_clamp_are_recorded(self):
        defects = []
        g = adapter.boxed_crop(WIDE, [1080, 1920], CONTACT, [600, 240, 1300, 840], defects)
        self.assertEqual(g['crop_box_pixels'], [580, 4, 1183, 1076])
        self.assertEqual((g['group_centering']['constraints'], g['group_centering']['residual_pixels']), (['primary_contact_x'], [-68.5, 0]))
        self.assertFalse(any(g['measured_primary_edge_loss_pixels'].values()))
        self.assertTrue(any('misses crop centre' in x and 'primary_contact_x' in x for x in defects))
        defects = []
        g = adapter.boxed_crop(WIDE, [1440, 1440], [1500, 300, 1700, 800], [1500, 300, 1920, 800], defects)
        self.assertEqual(g['crop_box_pixels'], [840, 0, 1920, 1080])
        self.assertEqual(g['group_centering']['constraints'], ['source_edge_x', 'source_edge_y'])
        self.assertFalse(g['group_centering']['centered_within_tolerance'])
        self.assertEqual(len(defects), 1)

    def test_missing_group_stays_honest_bottle_contact_advisory(self):
        defects = []
        g = adapter.boxed_crop(WIDE, [1080, 1350], CONTACT, None, defects)
        r = g.pop('group_centering')
        self.assertEqual(g, adapter.crop_geometry(WIDE, [1080, 1350], CONTACT))
        self.assertEqual((r['status'], r['group_center_claimed'], r['quality_pass_claimed']), ('complete_group_box_missing', False, False))
        self.assertNotIn('complete_group_box_pixels', r)
        self.assertTrue(any('No measured complete_group_box' in x for x in defects))


class Stop(Exception):
    pass


class BoxedStudioRunTests(unittest.TestCase):
    """Malformed complete_group_box gates only marked ordinary profiles without an explicit crop."""

    def run_spec(self, **spec):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            (root / 'config').mkdir()
            (root / 'config/export-profiles.json').write_bytes((ROOT / 'config/export-profiles.json').read_bytes())
            Image.new('RGB', WIDE).save(root / 'source.png')
            Image.new('RGBA', (8, 8)).save(root / 'logo.png')
            for name, text in (('contract.json', json.dumps(MARK)), ('binding.json', '{}'), ('notes.json', '{"layers": []}')):
                (root / name).write_text(text)
            pins = {k: {'path': v, 'sha256': adapter.sha(root / v)} for k, v in (('source', 'source.png'), ('logo', 'logo.png'),
                    ('contract', 'contract.json'), ('generation_binding', 'binding.json'), ('notes_spec', 'notes.json'))}
            (root / 'spec.json').write_text(json.dumps({'job': 'j', 'role': 'studio_alt', 'product_type': 'perfume', 'output_dir': 'outputs/run',
                                                        'measurements': {'primary_contact_box': CONTACT, 'complete_group_box': [600, 240, 2000, 840]}, **pins, **spec}))
            chain = {'job': 'j', 'role': 'studio_alt', 'contract_sha256': pins['contract']['sha256']}
            with patch.object(adapter, 'ROOT', root), patch('production_scope.load_effective', return_value=({'ordinary': [{'id': 'j'}]}, None)), \
                    patch.object(adapter, 'verify_chain', return_value=chain), patch.object(adapter, 'implicit_card_crop', side_effect=Stop), \
                    patch.object(adapter, 'image_crop_frame', side_effect=Stop):
                adapter.run(root / 'spec.json')

    def test_card_only_and_explicit_crop_ignore_malformed_unused_group(self):
        for design in sorted(adapter.DESIGNS):
            with self.subTest(design=design), self.assertRaises(Stop):  # reached card crop planning, past group validation
                self.run_spec(card_designs=[design])
        name, profile = next(iter(json.loads((ROOT / 'config/export-profiles.json').read_text())['profiles'].items()))
        crop = adapter.crop_geometry(WIDE, profile['size'])['crop_box_pixels']
        with self.assertRaises(Stop):  # reached rendering with the explicit crop
            self.run_spec(profiles=[name], crops={name: crop})
        with self.assertRaisesRegex(ValueError, 'real native measurement required'):  # consumed group still rejected before writes
            self.run_spec(profiles=[name])


if __name__ == '__main__':
    unittest.main()

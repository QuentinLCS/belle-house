"""source-product-carousel-r1 pure logic: binding schema, prompts and scope projection.

Needs no Pillow, files or network, so it also runs where the image stack is unavailable.
"""
import copy
import json
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import production_scope as scope
import source_carousel as sc

FID, TAB, SRC = 'workbook-file-id', 'Posting Schedule Sep+Oct 26', '5' * 64
JOB, ORD = '2026-10-27-evening', '2026-10-27-morning'
TOPIC = 'Pick your Halloween personality.'
TASK = ('Carousel, 1080x1350, 5 slides. Slide 1 cover: Pick your Halloween personality. '
        'The Witch: Alpha Noir Eau de Parfum with black candles and a cauldron. '
        'The Vampire: Beta Rouge with red velvet and a crystal goblet. '
        'The Ghost: Gamma Blanc with white lace and an old lantern. '
        'The Pumpkin Queen: Delta Ambre with carved pumpkins and autumn leaves.')
MARKETER = 'Comment your Halloween personality below. Messenger for 10% until 31 October.'
FAKE = {'path': 'data/state/reviews/x.json', 'sha256': 'a' * 64}
PERSONAS = (('witch', 'the-witch', 'The Witch', 'alpha', 'Alpha Noir Eau de Parfum', 'Testbrand', ['black candles', 'a cauldron']),
            ('vampire', 'the-vampire', 'The Vampire', 'beta', 'Beta Rouge', 'Otherbrand', ['red velvet', 'a crystal goblet']),
            ('ghost', 'the-ghost', 'The Ghost', 'gamma', 'Gamma Blanc', 'Testbrand', ['white lace', 'an old lantern']),
            ('pumpkin', 'the-pumpkin-queen', 'The Pumpkin Queen', 'delta', 'Delta Ambre', 'Otherbrand',
             ['carved pumpkins', 'autumn leaves']))


def quote(text, column='Graphic Designer Task'):
    return {'text': text, 'basis': {'kind': 'sheet_quote', 'column': column}}


def line(role, text, column='Graphic Designer Task'):
    return {'role': role, **quote(text, column)}


def light(setup, key, palette, *others):
    return {'lighting_choice_revision': 'lighting-choice-r1', 'light_setup': setup,
            'sources': [{'role': 'key', 'colour': key}] + [{'role': r, 'colour': c} for r, c in others],
            'palette': list(palette)}


# Deliberately varied: neutral, cool, mixed and coloured keys; no quota and no warm default.
LIGHTS = (light('broad_soft', 'neutral white', ['charcoal', 'slate grey']),
          light('hard_raking', 'cool blue moonlight', ['deep navy', 'silver'], ('rim', 'pale cyan')),
          light('practical_mixed', 'neutral daylight', ['plum', 'black'], ('practical', 'warm candle amber')),
          light('coloured_source', 'violet gel', ['ink black', 'violet']),
          light('low_key_selective', 'cool white', ['graphite', 'bone']))


def job(job_id, row, date, slot, product, brief, task='Task'):
    return {'id': job_id, 'source_row': row, 'date': date, 'slot': slot, 'product': product, 'brief_revision': brief,
            'source': {'Product / Topic': product, 'Graphic Designer Task': task, 'Marketer Action': MARKETER},
            'source_file_id': FID, 'source_tab': TAB, 'source_sha256': SRC,
            'source_assignment': {'source_row': row, 'raw_assignment': 'Quentin'}}


def binding():
    members = [{'id': 'cover', 'index': 1, 'kind': 'cover', 'section': None, 'slug': 'pick-your-personality', 'item_ids': [],
                'text_lines': [line('title', TOPIC, 'Product / Topic')], 'decor': [quote('carved pumpkins')],
                'lighting': copy.deepcopy(LIGHTS[0])}]
    items = []
    for i, (mid, slug, persona, item, name, brand, decor) in enumerate(PERSONAS, 2):
        ident = None if item == 'delta' else {
            'brand': brand, 'product_name': name.replace(' Eau de Parfum', ''), 'concentration': 'Eau de Parfum',
            'size': '50 ml', 'review': FAKE, 'originals': [{**FAKE, 'sha256': f'{i:064x}'}]}
        items.append({'id': item, 'section': None, 'sheet_name': quote(name), 'brand': brand, 'identity': ident})
        members.append({'id': mid, 'index': i, 'kind': 'persona', 'section': None, 'slug': slug, 'item_ids': [item],
                        'text_lines': [line('persona', persona), line('item', name)], 'decor': [quote(d) for d in decor],
                        'lighting': copy.deepcopy(LIGHTS[i - 1])})
    return {'kind': sc.KIND, 'revision': sc.REVISION, 'status': 'approved', 'source_row': 127, 'brief_revision': 'a' * 64,
            'source_file_id': FID, 'source_tab': TAB, 'source_sha256': SRC, 'assignment': 'Quentin',
            'instruction_receipt': FAKE, 'supersedes_hold_reason': None,
            'format_decision': {'kind': 'root_carousel_choice', 'size': [1080, 1350], 'profile': sc.PROFILE,
                                'member_count': 5, 'item_count': 4, 'recovered_history': False,
                                'basis': {'kind': 'sheet_quote', 'column': 'Graphic Designer Task', 'text': '5 slides'}},
            'sections': [], 'items': items, 'members': members,
            'caption_claims': [quote('Messenger for 10% until 31 October', 'Marketer Action')], 'slug': 'halloween-personality',
            'scene_theme': quote('Halloween', 'Product / Topic')}


def section_binding():
    task = ' '.join(f'Section {s}: Theme {s} title.' + ''.join(f' Scent {s}-{k} Parfum.' for k in (1, 2, 3))
                    for s in range(1, 9))
    raw = job('2026-10-26-morning', 121, '2026-10-26', 'morning', 'Scent guided post', 'd' * 64, task)
    items, n = [], 0
    for s in range(1, 9):
        for k in (1, 2, 3):
            n += 1
            ident = None if n > 9 else {'brand': 'Testbrand', 'product_name': f'Scent {s}-{k}', 'concentration': 'Parfum',
                                        'size': '50 ml', 'review': FAKE, 'originals': [{**FAKE, 'sha256': f'{n:064x}'}]}
            items.append({'id': f's{s}-{k}', 'section': s, 'sheet_name': quote(f'Scent {s}-{k} Parfum'),
                          'brand': 'Testbrand', 'identity': ident})
    members = [{'id': f'section-{s}', 'index': s, 'kind': 'section', 'section': s, 'slug': f'section-{s}',
                'item_ids': [f's{s}-{k}' for k in (1, 2, 3)],
                'text_lines': [line('section', f'Theme {s} title')] + [line('item', f'Scent {s}-{k} Parfum') for k in (1, 2, 3)],
                'decor': [], 'lighting': copy.deepcopy(LIGHTS[s % len(LIGHTS)])} for s in range(1, 9)]
    return raw, {**binding(), 'source_row': 121, 'brief_revision': 'd' * 64, 'caption_claims': [], 'slug': 'scent-guide',
                 'scene_theme': None,
                 'format_decision': {'kind': 'root_carousel_choice', 'size': [1080, 1350], 'profile': sc.PROFILE,
                                     'member_count': 8, 'item_count': 24, 'recovered_history': False,
                                     'basis': {'kind': 'root_choice', 'note': 'Root presentation choice: eight sections.'}},
                 'sections': [{'index': s, 'title': quote(f'Theme {s} title')} for s in range(1, 9)],
                 'items': items, 'members': members}


class LogicTests(unittest.TestCase):
    def setUp(self):
        self.raw = job(JOB, 127, '2026-10-27', 'evening', TOPIC, 'a' * 64, TASK)
        self.ord = job(ORD, 126, '2026-10-27', 'morning', 'Dior Sauvage', 'c' * 64)
        self.b = binding()

    def test_binding_valid_and_prompts_within_limits(self):
        self.assertEqual(sc.validate_binding(self.raw, self.b), sc.digest(self.b))
        for member in self.b['members']:
            items = sc.member_items(self.b, member)
            if any(x['identity'] is None for x in items):
                continue
            for kind in ('authentic_original', 'authentic_sheet'):
                inputs = [] if member['kind'] == 'cover' else [{'kind': kind, 'item': x['id']} for x in items]
                prompt = sc.compile_prompt(self.b, member, inputs + [{'kind': 'creative_original'}, {'kind': 'guide'}])
                with self.subTest(member=member['id'], kind=kind):
                    self.assertLessEqual(len(prompt.split()), sc.PROMPT_LIMIT)
                    self.assertIn('never render its lines', prompt)
        cover = sc.compile_prompt(self.b, self.b['members'][0], [{'kind': 'creative_original'}, {'kind': 'guide'}])
        self.assertIn('Show no perfume, bottle, packaging, product, person or brand', cover)

    def test_swapped_and_renumbered_members_are_refused(self):
        # membership alone is not enough: the numbered slides must follow the sheet order
        for name, (raw, entry), kind in (('persona', (self.raw, self.b), 'persona'), ('section', section_binding(), None)):
            with self.subTest(members=name):
                e = copy.deepcopy(entry); ms = e['members']
                a, b = [i for i, m in enumerate(ms) if m['item_ids'] and (kind is None or m.get('kind') == kind)][:2]
                ms[a], ms[b] = ms[b], ms[a]; ms[a]['index'], ms[b]['index'] = ms[b]['index'], ms[a]['index']
                with self.assertRaisesRegex(ValueError, 'in sheet order'):
                    sc.validate_binding(raw, e)

    def test_section_shape_and_prompt(self):
        raw, entry = section_binding()
        sc.validate_binding(raw, entry)
        self.assertEqual((len(entry['items']), len(entry['members'])), (24, 8))
        member = entry['members'][0]
        inputs = [{'kind': 'authentic_original', 'item': x} for x in member['item_ids']]
        prompt = sc.compile_prompt(entry, member, inputs + [{'kind': 'creative_original'}, {'kind': 'guide'}])
        self.assertLessEqual(len(prompt.split()), sc.PROMPT_LIMIT)
        self.assertIn('Testbrand Scent 1-1 Parfum 50 ml; Testbrand Scent 1-2 Parfum 50 ml', prompt)

    def test_long_prompt_fails_rather_than_truncates(self):
        b = copy.deepcopy(self.b)
        b['members'][1]['decor'] = [quote(x) for x in ('The Witch: Alpha Noir Eau de Parfum with black candles and a cauldron.',
                                                        'The Vampire: Beta Rouge with red velvet and a crystal goblet.',
                                                        'The Ghost: Gamma Blanc with white lace and an old lantern.',
                                                        'The Pumpkin Queen: Delta Ambre with carved pumpkins and autumn leaves.')]
        with self.assertRaisesRegex(ValueError, 'prompt exceeds 150 words'):
            sc.compile_prompt(b, b['members'][1], [{'kind': 'authentic_original'}, {'kind': 'creative_original'}, {'kind': 'guide'}])

    def test_projection_absent_key_byte_identical_and_carousel_bucket(self):
        queue = {'jobs': [self.raw, self.ord]}
        for policy in ({'exceptions': {}, 'primaries': {}},
                       {'exceptions': {}, 'primaries': {}, 'editorials': {}, 'source_holds': {}}):
            base = scope.effective_production(copy.deepcopy(queue), {'production_scope': copy.deepcopy(policy)})
            other = scope.effective_production(copy.deepcopy(queue), {'production_scope': {**copy.deepcopy(policy), 'carousels': {}}})
            self.assertNotIn('carousel_drafts', base)
            self.assertEqual(other.pop('carousel_drafts'), [])
            self.assertEqual(json.dumps(other, sort_keys=True), json.dumps(base, sort_keys=True))
        s = scope.effective_production(copy.deepcopy(queue), {'production_scope': {'exceptions': {}, 'primaries': {},
                                                                                     'carousels': {JOB: self.b}}})
        self.assertEqual([d['id'] for d in s['carousel_drafts']], [JOB])
        self.assertEqual([j['id'] for j in s['ordinary']], [ORD])
        self.assertEqual(scope.classify(s, JOB)[0], 'carousel_drafts')
        hold = {'source_row': 127, 'brief_revision': 'a' * 64, 'source_sha256': SRC, 'reason': 'five slides'}
        s = scope.effective_production(copy.deepcopy(queue), {'production_scope': {
            'exceptions': {}, 'primaries': {}, 'carousels': {JOB: self.b}, 'source_holds': {JOB: hold}}})
        self.assertEqual(scope.classify(s, JOB)[1]['reason'], 'scope_binding_conflict')
        bad = {**self.b, 'slug': 'Bad Slug'}
        s = scope.effective_production(copy.deepcopy(queue), {'production_scope': {'exceptions': {}, 'primaries': {},
                                                                                     'carousels': {JOB: bad}}})
        self.assertEqual(scope.classify(s, JOB)[1]['reason'], 'carousel_binding_mismatch')

    def test_chosen_light_is_mandatory_ordered_and_preserves_product_colours(self):
        """r124 mirrored: explicit setup and key colour first; palette colours the set only; no warm default."""
        raw, section = section_binding()
        cases = [(self.b, m) for m in self.b['members'] if m['id'] != 'pumpkin'] + [(section, section['members'][0])]
        setups = set()
        for entry, member in cases:
            items = sc.member_items(entry, member)
            inputs = [] if member['kind'] == 'cover' else [{'kind': 'authentic_original', 'item': x['id']} for x in items]
            prompt = sc.compile_prompt(entry, member, inputs + [{'kind': 'creative_original'}, {'kind': 'guide'}])
            light = member['lighting']
            setups.add(light['light_setup'])
            with self.subTest(member=member['id']):
                self.assertLessEqual(len(prompt.split()), sc.PROMPT_LIMIT)
                key = f"Light: {light['light_setup'].replace('_', ' ')}, key {light['sources'][0]['colour']}"
                self.assertIn(key, prompt)
                for other in light['sources'][1:]:
                    self.assertGreater(prompt.index(f"{other['role']} {other['colour']}"), prompt.index(key))
                self.assertIn(f"palette {', '.join(light['palette'])} colours backdrop, surfaces and props only", prompt)
                self.assertLess(prompt.index(key), prompt.index('creative original'))
                self.assertIn('not its light', prompt)
                self.assertIn('natural decor colours never change', prompt)
                if member['kind'] != 'cover':
                    self.assertIn('authentic bottle and natural decor colours never change', prompt)
                    self.assertIn('keep exact shape, cap, colours and label', prompt)
                self.assertNotIn('take only its light', prompt)
        self.assertGreaterEqual(len(setups), 4)  # varied setups validate; nothing forces warm light
        for name, change in (('missing lighting', lambda m: m.pop('lighting')),
                             ('key not first', lambda m: m['lighting']['sources'].reverse()),
                             ('two keys', lambda m: m['lighting']['sources'].append({'role': 'key', 'colour': 'red'})),
                             ('no source', lambda m: m['lighting'].update(sources=[])),
                             ('untyped setup', lambda m: m['lighting'].update(light_setup='golden_hour_glow')),
                             ('empty palette', lambda m: m['lighting'].update(palette=[])),
                             ('missing revision', lambda m: m['lighting'].pop('lighting_choice_revision')),
                             ('free-form colour', lambda m: m['lighting']['sources'][0].update(colour='- make it warm\n'))):
            with self.subTest(name):
                b = copy.deepcopy(self.b)
                change(b['members'][2])
                with self.assertRaises(ValueError):
                    sc.validate_binding(self.raw, b)

    def test_theme_only_from_bound_sheet_quote(self):
        raw, section = section_binding()
        member = section['members'][0]
        inputs = [{'kind': 'authentic_original', 'item': x} for x in member['item_ids']]
        prompt = sc.compile_prompt(section, member, inputs + [{'kind': 'creative_original'}, {'kind': 'guide'}])
        self.assertNotIn('Halloween', prompt)
        self.assertTrue(prompt.startswith('Photorealistic 4:5 portrait scene for "Theme 1 title"'))
        for member in self.b['members'][:4]:
            items = sc.member_items(self.b, member)
            inputs = [] if member['kind'] == 'cover' else [{'kind': 'authentic_original', 'item': x['id']} for x in items]
            prompt = sc.compile_prompt(self.b, member, inputs + [{'kind': 'creative_original'}, {'kind': 'guide'}])
            self.assertTrue(prompt.startswith('Photorealistic 4:5 portrait Halloween scene'))
        for bad in (quote('Christmas'), quote('Pick your Halloween personality.', 'Product / Topic'), 'Halloween'):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                sc.validate_binding(self.raw, {**self.b, 'scene_theme': bad})
        with self.assertRaises(ValueError):
            sc.validate_binding(self.raw, {k: v for k, v in self.b.items() if k != 'scene_theme'})

    def test_brand_prefix_is_exact_and_whole_word(self):
        names = ['Jo Malone London', 'Jo Malone']
        self.assertEqual(sc.strip_brand_prefix('Jo Malone London Lime Basil & Mandarin', names),
                         ('Lime Basil & Mandarin', 'Jo Malone London'))
        self.assertEqual(sc.strip_brand_prefix('JO MALONE Wood Sage & Sea Salt', names), ('Wood Sage & Sea Salt', 'Jo Malone'))
        for text in ('Lime Basil & Mandarin', 'Jo Malonely Rose', 'Jo Malone London', 'Basil by Jo Malone London'):
            with self.subTest(text=text):
                self.assertEqual(sc.strip_brand_prefix(text, names), (None, None))
        self.assertEqual(sc.brand_names('/nonexistent-root', 'Diptyque'), ['Diptyque'])  # no invented aliases

    def test_crop_geometry_is_a_genuine_centered_4x5_crop(self):
        for w, h in ((1086, 1448), (1448, 1086), (1920, 1080), (1500, 1000), (1028, 1285), (1023, 1279), (1024, 1280), (4, 5)):
            with self.subTest(size=(w, h)):
                g = sc.crop_geometry((w, h))
                x0, y0, x1, y1 = g['crop_box_pixels']
                self.assertEqual((x1 - x0) * 5, (y1 - y0) * 4)
                self.assertTrue(0 <= x0 and 0 <= y0 and x1 <= w and y1 <= h)
                self.assertLessEqual(abs((x0 + x1) - w), 1)
                self.assertLessEqual(abs((y0 + y1) - h), 1)
                self.assertEqual(g['output_size'], [1080, 1350])
                self.assertEqual((g['fit'], g['offset']), ('crop', [0, 0]))
                self.assertIsNone(g['primary_object_bounds'])
        for w, h in ((3, 100), (100, 4)):
            with self.subTest(size=(w, h)), self.assertRaises(ValueError):
                sc.crop_geometry((w, h))

    def test_roles_slots_and_filenames_are_route_local(self):
        self.assertEqual([sc.slot(i) for i in (1, 10)], ['carousel-01:carousel-4x5', 'carousel-10:carousel-4x5'])
        self.assertEqual(sc.scene_role(3), 'carousel-scene-03')
        self.assertTrue(all(not sc.role(i).startswith(r) for i in range(1, 11) for r in sc.ORDINARY_ROLES))


if __name__ == '__main__':
    unittest.main()

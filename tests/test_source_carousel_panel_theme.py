"""Adaptive B text panels (source-carousel-panel-theme-b-r1) on the source-carousel fixture.

Opt-in display layer: the same verified chain, crop, fonts and authentic logos; a pinned, strictly validated theme;
delivery gates re-check the theme. The default render stays as it was.
"""
import copy
import json
import math
import sys
import unittest
from unittest.mock import patch
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / 'scripts'))
sys.path.insert(0, str(REPO / 'tests'))
from PIL import Image

import carousel_panel_theme as cpt
import first_try_delivery as first
import source_carousel as sc
from test_source_carousel import JOB, Env, SectionEnv

LIGHT = {'mood': 'light', 'card': '#F7E4E4', 'ink': '#5B1A2C', 'trim': '#C08792'}
DARK = {'mood': 'dark', 'card': '#2A1230', 'ink': '#F5EAEE', 'trim': '#9C6B9F'}


class ThemeMixin:
    def theme_entry(self, mid, palette, anchor='top-left', product_box=None):
        receipt = json.loads((self.root / self.receipts[mid]['path']).read_text())
        bounds = [71, 71, 244, 150] if anchor.startswith('top') else [71, 1245, 244, 1324]
        return {**palette, 'product_box': product_box, 'master_sha256': receipt['master_sha256'],
                'belle_house': {'anchor': anchor, 'ink': 'white' if palette['mood'] == 'dark' else 'black',
                                'visible_bounds': bounds, 'basis': 'fixture placement'}}

    def write_theme(self, members, name='theme.json', **overrides):
        board = self.root / 'outputs/board/adaptive-board.html'
        board.parent.mkdir(parents=True, exist_ok=True)
        if not board.exists():
            board.write_text('<html>approved board</html>')
        theme = {'revision': cpt.PANEL_THEME_REVISION, 'frame': dict(cpt.FRAME),
                 'approval': {'quote': "yes it's good", 'source': 'fixture approval',
                              'board': {'path': str(board.relative_to(self.root)), 'sha256': sc.sha_file(board)}},
                 'jobs': {JOB: {'binding_sha256': sc.digest(self.binding), 'members': members}}}
        theme.update(overrides)
        p = self.root / 'outputs/theme' / name
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(sc.canonical(theme))
        return {'path': str(p.relative_to(self.root)), 'sha256': sc.sha_file(p)}

    def render_b(self, mid, theme, folder):
        return sc.render(self.root, JOB, self.chains[mid], self.root / f'outputs/adaptive/{folder}', panel_theme=theme)

    def receipt(self, descriptor):
        return json.loads((self.root / descriptor['path']).read_text())


class AdaptivePersonaTests(ThemeMixin, Env):
    def setUp(self):
        super().setUp()
        self.theme = self.write_theme({'cover': self.theme_entry('cover', DARK),
                                       'witch': self.theme_entry('witch', LIGHT),
                                       'vampire': self.theme_entry('vampire', DARK)})

    def test_default_render_is_untouched_and_carries_no_theme(self):
        for mid in ('cover', 'witch', 'vampire'):
            r = self.receipt(self.receipts[mid])
            self.assertEqual(r['display_revision'], sc.DISPLAY_REVISION)
            self.assertNotIn('panel_theme', r)
            self.assertEqual(sc.verify_member(self.root, JOB, self.members[mid])['member_id'], mid)

    def test_adaptive_render_receipt_lines_logos_and_delivery_record(self):
        for mid in ('cover', 'witch', 'vampire'):
            d = self.render_b(mid, self.theme, mid)
            r = self.receipt(d)
            with Image.open(self.root / r['output']['path']) as im:
                self.assertEqual(im.size, (1080, 1350))
            self.assertEqual(r['revision'], sc.RENDER_REVISION)
            self.assertEqual(r['display_revision'], cpt.DISPLAY_REVISION)
            self.assertEqual(r['chain'], self.chains[mid])  # same chain: nothing re-hashed
            self.assertEqual({k: r['panel_theme'][k] for k in ('path', 'sha256')}, self.theme)
            self.assertEqual([x['text'] for x in r['lines'] if x['role'] != 'subtitle'],
                             [x['text'] for x in next(m for m in self.binding['members'] if m['id'] == mid)['text_lines']])
            self.assertIs(r['quality_pass_claimed'], False)
            self.assertNotIn('text_or_logo_crosses_card_trim', r['known_defects'])
            self.assertNotIn('trim_diamond_under_text_or_logo', r['known_defects'])
            for x in r['lines']:  # names and headings stay >= 13.5 px on a 360 px phone; subtitles are smaller
                self.assertGreaterEqual(x['mobile_px_at_360'], 9 if x['role'] == 'subtitle' else 13.5)
            expected = '#FFFFFF' if r['panel_theme']['member']['mood'] == 'dark' else '#000000'
            self.assertEqual(r['panel_theme']['contrast']['brand_logo'], cpt.contrast(expected, r['panel_theme']['member']['card']))
            member = sc.member_record(self.root, JOB, d, asset_id=f'{mid}-b')
            self.assertEqual(sc.verify_member(self.root, JOB, member)['member_id'], mid)
        self.assertEqual([b['variant'] for b in self.receipt({'path': f'outputs/adaptive/vampire/render-receipt.json'})['logos']['brands']], ['white'])

    def test_deterministic_bytes(self):
        a = self.receipt(self.render_b('witch', self.theme, 'a'))
        b = self.receipt(self.render_b('witch', self.theme, 'b'))
        self.assertEqual(a['output_sha256'], b['output_sha256'])

    def test_bad_themes_are_refused(self):
        good = self.theme_entry('witch', LIGHT)
        cases = [
            ({'revision': 'source-carousel-panel-theme-b-r0'}, {}, 'panel theme needs'),
            ({'frame': {**cpt.FRAME, 'corner_radius': 0.03}}, {}, 'approved B geometry'),
            ({'jobs': {JOB: {'binding_sha256': 'f' * 64, 'members': {'witch': good}}}}, {}, 'another carousel binding'),
            ({}, {'ghost': good}, 'no member witch'),
            ({}, {'witch': {**good, 'ink': '#D0C0C0'}}, 'text contrast'),
            ({}, {'witch': {**good, 'mood': 'dark'}}, 'tone does not match'),
            ({}, {'witch': {**good, 'card': '#f7e4e4'}}, 'uppercase'),
            ({}, {'witch': {**good, 'master_sha256': 'a' * 64}}, 'another master'),
            ({}, {'witch': {**good, 'belle_house': {**good['belle_house'], 'visible_bounds': [0, 0, 2000, 10]}}}, 'inside 1080x1350'),
            ({}, {'witch': {**good, 'extra': 1}}, 'needs exactly'),
        ]
        for k, (overrides, members, message) in enumerate(cases):
            theme = self.write_theme(members or {'witch': good}, name=f'bad-{k}.json', **overrides)
            with self.assertRaisesRegex(ValueError, message):
                self.render_b('witch', theme, f'bad-{k}')
        board = self.root / 'outputs/board/adaptive-board.html'
        theme = self.write_theme({'witch': good}, name='board.json')
        board.write_text('changed')
        with self.assertRaisesRegex(ValueError, 'approved panel board'):
            self.render_b('witch', theme, 'board')

    def test_delivery_gates_recheck_the_theme(self):
        d = self.render_b('vampire', self.theme, 'gate')
        member = sc.member_record(self.root, JOB, d, asset_id='vampire-4x5')
        self.write_manifest([self.members['cover'], self.members['witch'], member])
        self.assertTrue(self.body('vampire'))  # plan_file accepts the adaptive member
        p = self.root / self.theme['path']
        p.write_bytes(p.read_bytes().replace(b'#F5EAEE', b'#F5EAEF'))
        with self.assertRaisesRegex(ValueError, 'panel theme'):
            sc.verify_member(self.root, JOB, member)
        with self.assertRaises(ValueError):
            self.body('vampire')

    def test_receipt_must_keep_its_theme_entry(self):
        d = self.render_b('witch', self.theme, 'entry')
        r = self.receipt(d)
        cpt.verify_receipt_theme(self.root, JOB, sc.digest(self.binding), 'witch', r)
        with self.assertRaisesRegex(ValueError, 'differs from the pinned theme'):
            cpt.verify_receipt_theme(self.root, JOB, sc.digest(self.binding), 'witch',
                                     {**r, 'panel_theme': {**r['panel_theme'], 'member': {**r['panel_theme']['member'], 'card': '#FFFFFF'}}})
        with self.assertRaisesRegex(ValueError, 'lost its panel theme'):
            cpt.verify_receipt_theme(self.root, JOB, sc.digest(self.binding), 'witch',
                                     {k: v for k, v in r.items() if k != 'panel_theme'})
        with self.assertRaisesRegex(ValueError, 'mark ink differs'):
            cpt.verify_receipt_theme(self.root, JOB, sc.digest(self.binding), 'witch',
                                     {**r, 'logos': {**r['logos'], 'belle_house': {**r['logos']['belle_house'],
                                                                                    'path': sc.BELLE_HOUSE['white']}}})


class AdaptiveSectionTests(ThemeMixin, SectionEnv):
    def test_section_cards_equal_inside_trim_and_product_box_is_reported(self):
        theme = self.write_theme({'section-1': self.theme_entry('section-1', LIGHT, anchor='bottom-left')})
        r = self.receipt(self.render_b('section-1', theme, 'sec'))
        cards = [c for c in r['panel_theme']['cards'] if c['role'] == 'label']
        self.assertEqual(len(cards), 3)
        self.assertEqual(len({c['box'][3] - c['box'][1] for c in cards}), 1)
        mark = r['logos']['belle_house']['placement']['visible_bounds']
        self.assertTrue(all(c['box'][3] <= mark[1] for c in cards))  # labels end above the bottom mark
        items = [x for x in r['lines'] if x['role'] == 'item']
        self.assertEqual([x['display_text'] for x in items], ['Alpha Noir Eau de Parfum', 'Beta Rouge', 'Gamma Blanc'])
        self.assertTrue(all(len(x['lines']) <= 2 for x in items))
        self.assertNotIn('text_or_logo_crosses_card_trim', r['known_defects'])
        clash = self.write_theme({'section-1': self.theme_entry('section-1', LIGHT, anchor='bottom-left',
                                                                product_box=[100, 300, 980, 1000])}, name='clash.json')
        r2 = self.receipt(self.render_b('section-1', clash, 'sec-clash'))
        self.assertIn('panel_within_clearance_of_declared_product_box:label', r2['known_defects'])

    def test_long_names_wrap_without_shrinking_below_floor_or_dropping_words(self):
        from PIL import ImageDraw
        draw = ImageDraw.Draw(Image.new('RGBA', (400, 100)))
        text = 'Nectarine Blossom & Honey Extraordinarily Long'
        font, size, lines, over = cpt._lines_fit(draw, text, self.root / sc.SERIF, 47.5, 41, 260, 2)
        self.assertGreaterEqual(size, 41)
        self.assertEqual(' '.join(lines), text)


class FixedMarkR2Tests(ThemeMixin, Env):
    """r2: one fixed bottom-centre Belle House mark on every slide; compact persona cards keep the bottle clear."""

    VI = {'title': 'Hương thơm nào hợp với cá tính Halloween của bạn?', 'persona': 'Bí ẩn — Phù thủy'}

    def r2_entry(self, mid, palette, product_box=None):
        e = self.theme_entry(mid, palette, product_box=product_box)
        e['belle_house'] = {**e['belle_house'], 'anchor': 'bottom-center', 'visible_bounds': list(cpt.FIXED_MARK['visible_bounds'])}
        member = next(m for m in self.binding['members'] if m['id'] == mid)
        e['translations'] = {x['role']: {'source': x['text'], 'display': self.VI[x['role']]}
                             for x in member['text_lines'] if x['role'] in ('title', 'persona', 'section')}
        return e

    def r2_theme(self, members, name='r2.json'):
        return self.write_theme(members, name=name, revision=cpt.PANEL_THEME_REVISION_R2)

    def test_same_mark_bounds_on_every_slide_and_receipt_revision(self):
        theme = self.r2_theme({'cover': self.r2_entry('cover', DARK), 'witch': self.r2_entry('witch', LIGHT),
                               'vampire': self.r2_entry('vampire', DARK, product_box=[300, 200, 780, 960])})
        bounds = set()
        for mid in ('cover', 'witch', 'vampire'):
            d = self.render_b(mid, theme, 'r2-' + mid)
            r = self.receipt(d)
            self.assertEqual(r['display_revision'], cpt.DISPLAY_REVISION_R2)
            vb = r['logos']['belle_house']['placement']['visible_bounds']
            self.assertLessEqual(max(abs(a - b) for a, b in zip(vb, cpt.FIXED_MARK['visible_bounds'])), cpt.MARK_TOLERANCE)
            bounds.add(tuple(vb))
            for c in r['panel_theme']['cards']:
                self.assertLessEqual(c['box'][3], cpt.FIXED_MARK['visible_bounds'][1])  # every card above the mark
            self.assertFalse([x for x in r['known_defects'] if 'product_box' in x or 'belle_house' in x], r['known_defects'])
            member = sc.member_record(self.root, JOB, d, asset_id=f'{mid}-r2')
            self.assertEqual(sc.verify_member(self.root, JOB, member)['member_id'], mid)
        self.assertEqual(len(bounds), 1)  # identical position on cover and persona slides
        persona = self.receipt({'path': 'outputs/adaptive/r2-vampire/render-receipt.json'})
        card = persona['panel_theme']['cards'][0]['box']
        self.assertGreaterEqual(card[1], 960 + cpt.CLEARANCE)  # fixture card carries an extra subtitle line
        self.assertGreaterEqual(min(x['mobile_px_at_360'] for x in persona['lines'] if x['role'] != 'subtitle'), 13.5)

    def test_r2_refuses_a_moved_mark_and_gate_checks_rendered_bounds(self):
        moved = self.r2_entry('witch', LIGHT)
        moved['belle_house']['visible_bounds'] = [71, 1245, 244, 1324]
        with self.assertRaisesRegex(ValueError, 'fixed at bottom centre'):
            self.render_b('witch', self.r2_theme({'witch': moved}, name='moved.json'), 'moved')
        theme = self.r2_theme({'witch': self.r2_entry('witch', LIGHT)})
        r = self.receipt(self.render_b('witch', theme, 'gate'))
        shifted = copy.deepcopy(r)
        shifted['logos']['belle_house']['placement']['visible_bounds'] = [460, 1245, 633, 1324]
        with self.assertRaisesRegex(ValueError, 'fixed bottom-centre slot'):
            cpt.verify_receipt_theme(self.root, JOB, sc.digest(self.binding), 'witch', shifted)
        cpt.verify_receipt_theme(self.root, JOB, sc.digest(self.binding), 'witch', r)

    def test_vietnamese_headings_keep_their_source_quote_and_are_rechecked(self):
        theme = self.r2_theme({'cover': self.r2_entry('cover', DARK), 'witch': self.r2_entry('witch', LIGHT)})
        for mid, role in (('cover', 'title'), ('witch', 'persona')):
            r = self.receipt(self.render_b(mid, theme, 'vi-' + mid))
            line = next(x for x in r['lines'] if x['role'] == role)
            source = next(x['text'] for x in next(m for m in self.binding['members'] if m['id'] == mid)['text_lines'] if x['role'] == role)
            self.assertEqual((line['text'], line['display_text']), (source, self.VI[role]))
            self.assertEqual(line['translation'], {'language': 'vi', 'source': source, 'display': self.VI[role]})
            names = [x for x in r['lines'] if x['role'] == 'item']
            self.assertTrue(all('translation' not in x for x in names))  # product names stay exact
            forged = copy.deepcopy(r)
            next(x for x in forged['lines'] if x['role'] == role)['display_text'] = 'Something else'
            with self.assertRaisesRegex(ValueError, 'Vietnamese translations'):
                cpt.verify_receipt_theme(self.root, JOB, sc.digest(self.binding), mid, forged)
            extra = copy.deepcopy(r)  # a second heading line (e.g. English beside Vietnamese) is refused
            extra['lines'].append(copy.deepcopy(next(x for x in r['lines'] if x['role'] == role)))
            extra['lines'][-1]['display_text'] = source
            with self.assertRaisesRegex(ValueError, 'Vietnamese translations'):
                cpt.verify_receipt_theme(self.root, JOB, sc.digest(self.binding), mid, extra)
        r = self.receipt({'path': 'outputs/adaptive/vi-witch/render-receipt.json'})
        unknown = copy.deepcopy(r)
        unknown['lines'].append({'role': 'cta', 'text': 'Message us', 'display_text': 'Message us', 'lines': ['Message us']})
        with self.assertRaisesRegex(ValueError, 'receipt lines differ'):
            cpt.verify_receipt_theme(self.root, JOB, sc.digest(self.binding), 'witch', unknown)
        for other in ('title', 'section'):  # an untranslated heading of a role the member does not have
            stray = copy.deepcopy(r)
            stray['lines'].append({'role': other, 'text': 'EXTRA ENGLISH HEADING', 'display_text': 'EXTRA ENGLISH HEADING',
                                   'lines': ['EXTRA ENGLISH HEADING']})
            with self.assertRaisesRegex(ValueError, 'Vietnamese translations'):
                cpt.verify_receipt_theme(self.root, JOB, sc.digest(self.binding), 'witch', stray)
        empty = self.r2_entry('witch', LIGHT)
        empty['translations'] = {}
        with self.assertRaisesRegex(ValueError, 'cover exactly the heading roles'):
            self.render_b('witch', self.r2_theme({'witch': empty}, name='empty-vi.json'), 'empty-vi')
        bad = self.r2_entry('witch', LIGHT)
        bad['translations']['persona']['source'] = 'Not the sheet quote'
        with self.assertRaisesRegex(ValueError, 'exact sheet quote'):
            self.render_b('witch', self.r2_theme({'witch': bad}, name='bad-vi.json'), 'bad-vi')
        nfd = self.r2_entry('witch', LIGHT)
        import unicodedata
        nfd['translations']['persona']['display'] = unicodedata.normalize('NFD', self.VI['persona'])
        with self.assertRaisesRegex(ValueError, 'NFC'):
            self.render_b('witch', self.r2_theme({'witch': nfd}, name='nfd.json'), 'nfd')
        item = self.r2_entry('witch', LIGHT)
        item['translations']['item'] = {'source': 'x', 'display': 'y'}
        with self.assertRaisesRegex(ValueError, 'headings only'):
            self.render_b('witch', self.r2_theme({'witch': item}, name='item.json'), 'item')

    def test_r1_receipts_still_verify_beside_r2(self):
        r1 = self.write_theme({'witch': self.theme_entry('witch', LIGHT)}, name='r1.json')
        d = self.render_b('witch', r1, 'r1-keep')
        self.assertEqual(self.receipt(d)['display_revision'], cpt.DISPLAY_REVISION)
        member = sc.member_record(self.root, JOB, d, asset_id='witch-r1')
        self.assertEqual(sc.verify_member(self.root, JOB, member)['member_id'], 'witch')


class AdaptiveSectionR2Tests(ThemeMixin, SectionEnv):
    """r2 section header: sized by measured ink near the top, so a tall cap keeps >= 12 px clearance."""

    def test_r2_section_header_clears_a_high_cap_and_r1_header_is_unchanged(self):
        e = self.theme_entry('section-1', LIGHT, product_box=[100, 182, 980, 900])
        e['belle_house'] = {**e['belle_house'], 'anchor': 'bottom-center', 'visible_bounds': list(cpt.FIXED_MARK['visible_bounds'])}
        e['translations'] = {'section': {'source': 'Carousel', 'display': 'Vani / Ngọt ngào'}}
        theme = self.write_theme({'section-1': e}, name='r2-sec.json', revision=cpt.PANEL_THEME_REVISION_R2)
        r = self.receipt(self.render_b('section-1', theme, 'r2-sec'))
        header = next(c for c in r['panel_theme']['cards'] if c['role'] == 'header')
        self.assertLessEqual(header['box'][3] + cpt.CLEARANCE, 182)
        heading = next(x for x in r['lines'] if x['role'] == 'section')
        self.assertEqual(heading['display_text'], 'Vani / Ngọt ngào')
        ra = header['reading_area']
        b = heading['bounds']
        self.assertTrue(b[0] >= ra[0] and b[1] >= ra[1] and b[2] <= ra[2] and b[3] <= ra[3], (b, ra))
        self.assertFalse([d for d in r['known_defects'] if 'product_box' in d or 'trim' in d], r['known_defects'])
        r1 = self.receipt(self.render_b('section-1', self.write_theme({'section-1': self.theme_entry('section-1', LIGHT)},
                                                                       name='r1-sec.json'), 'r1-sec'))
        self.assertEqual(next(c for c in r1['panel_theme']['cards'] if c['role'] == 'header')['box'][1], round(3.6 * 10.8))


class SquareR3Tests(ThemeMixin, Env):
    """r3: 1080x1080 square slides from a pinned crop offset, fixed bottom-centre mark, Vietnamese headings."""
    VI = {'title': 'Hương thơm nào hợp với cá tính Halloween của bạn?', 'persona': 'Bí ẩn — Phù thủy'}

    def r3_entry(self, mid, palette, boxes, offset=None, anchor=None):
        e = self.theme_entry(mid, palette)
        e.pop('product_box')
        e['belle_house'] = {**e['belle_house'], 'anchor': 'bottom-center',
                            'visible_bounds': list(cpt.FIXED_MARK_SQUARE['visible_bounds'])}
        member = next(m for m in self.binding['members'] if m['id'] == mid)
        e['translations'] = {x['role']: {'source': x['text'], 'display': self.VI[x['role']]}
                             for x in member['text_lines'] if x['role'] in ('title', 'persona', 'section')}
        e['item_boxes'] = boxes
        e['crop_offset_y'] = 128 if offset is None else offset  # fixture masters are 1024x1280: offsets 0..256
        e['header_anchor'] = anchor
        return e

    def r3_theme(self, members, name='r3.json'):
        return self.write_theme(members, name=name, revision=cpt.PANEL_THEME_REVISION_R3)

    def test_square_size_profile_mark_and_gate(self):
        theme = self.r3_theme({'cover': self.r3_entry('cover', DARK, []),
                               'witch': self.r3_entry('witch', LIGHT, [[330, 300, 700, 820]], offset=200)})
        for mid in ('cover', 'witch'):
            d = self.render_b(mid, theme, 'sq-' + mid)
            r = self.receipt(d)
            with Image.open(self.root / r['output']['path']) as im:
                self.assertEqual(im.size, (1080, 1080))
            self.assertTrue(r['output']['path'].endswith('-carousel-1x1.png'))
            self.assertEqual((r['display_revision'], r['export_profile']), (cpt.DISPLAY_REVISION_R3, cpt.SQUARE_PROFILE))
            self.assertEqual(r['geometry']['crop_box_pixels'][1], 200 if mid == 'witch' else 128)
            vb = r['logos']['belle_house']['placement']['visible_bounds']
            self.assertLessEqual(max(abs(a - b) for a, b in zip(vb, cpt.FIXED_MARK_SQUARE['visible_bounds'])), cpt.MARK_TOLERANCE)
            self.assertEqual(r['chain'], self.chains[mid])  # same chain: nothing re-hashed
            cpt.verify_receipt_theme(self.root, JOB, sc.digest(self.binding), mid, r)
            shifted = copy.deepcopy(r)
            shifted['geometry']['crop_box_pixels'][1] += 10
            with self.assertRaisesRegex(ValueError, 'square receipt geometry'):
                cpt.verify_receipt_theme(self.root, JOB, sc.digest(self.binding), mid, shifted)
            portrait = copy.deepcopy(r)
            portrait['export_profile'] = 'carousel-4x5'
            with self.assertRaisesRegex(ValueError, 'square receipt profile'):
                cpt.verify_receipt_theme(self.root, JOB, sc.digest(self.binding), mid, portrait)
            for tamper in (lambda x: x['geometry']['crop_box_pixels'].__setitem__(0, -10000),
                           lambda x: x['geometry']['crop_box_pixels'].__setitem__(2, 1),
                           lambda x: x.__setitem__('native_size', [1, 1]),
                           lambda x: x['geometry'].__setitem__('scaled_content_size', [1080, 1350]),
                           lambda x: x['geometry'].__setitem__('scale', 9.0)):
                bad = copy.deepcopy(r)
                tamper(bad)
                with self.assertRaisesRegex(ValueError, 'square receipt geometry'):
                    cpt.verify_receipt_theme(self.root, JOB, sc.digest(self.binding), mid, bad)
            claimed = copy.deepcopy(r)
            claimed['output']['size'] = [1080, 1350]
            with self.assertRaisesRegex(ValueError, 'square receipt profile'):
                cpt.verify_receipt_theme(self.root, JOB, sc.digest(self.binding), mid, claimed)

    def test_square_product_name_lines_follow_the_bound_recipe(self):
        theme = self.r3_theme({'witch': self.r3_entry('witch', LIGHT, [[330, 300, 700, 820]], offset=200)}, name='names.json')
        r = self.receipt(self.render_b('witch', theme, 'sq-names'))
        cpt.verify_receipt_theme(self.root, JOB, sc.digest(self.binding), 'witch', r)
        dropped = copy.deepcopy(r)
        dropped['lines'] = [x for x in dropped['lines'] if x['role'] != 'item']
        swapped = copy.deepcopy(r)
        item = next(x for x in swapped['lines'] if x['role'] == 'item')
        item['lines'] = ['Another', 'Perfume']
        shown = copy.deepcopy(r)
        next(x for x in shown['lines'] if x['role'] == 'item')['display_text'] = 'Another Perfume'
        forged = copy.deepcopy(r)
        forged['lines'].append({'role': 'subtitle', 'text': 'Extrait', 'display_text': 'Extrait', 'lines': ['Extrait'],
                                'basis': {'kind': 'review_subtitle', 'review_sha256': '0' * 64}})
        for bad, why in ((dropped, 'product name lines'), (swapped, 'product name lines'), (shown, 'product name lines'),
                         (forged, 'subtitle lines')):
            with self.subTest(why=why), self.assertRaisesRegex(ValueError, 'square receipt ' + why):
                cpt.verify_receipt_theme(self.root, JOB, sc.digest(self.binding), 'witch', bad)

    def test_persona_review_subtitle_is_rendered_never_dropped(self):
        theme = self.r3_theme({'witch': self.r3_entry('witch', LIGHT, [[330, 300, 700, 760]], offset=200)}, name='sub.json')
        real = cpt.square_texts

        def with_subtitle(*a, **k):
            t = real(*a, **k)
            return {**t, 'subtitles': ['Eau de Parfum Intense']}
        with patch.object(cpt, 'square_texts', side_effect=with_subtitle):
            r = self.receipt(self.render_b('witch', theme, 'sq-sub'))
        subs = [x for x in r['lines'] if x['role'] == 'subtitle']
        self.assertEqual([x['text'] for x in subs], ['Eau de Parfum Intense'])
        card = next(c for c in r['panel_theme']['cards'] if c['role'] == 'persona')['box']
        self.assertTrue(card[1] <= subs[0]['bounds'][1] and subs[0]['bounds'][3] <= card[3])
        with self.assertRaisesRegex(ValueError, 'square receipt subtitle lines'):  # no review backs that subtitle
            cpt.verify_receipt_theme(self.root, JOB, sc.digest(self.binding), 'witch', r)
        real_identity = sc.verify_identity
        with patch.object(sc, 'verify_identity', side_effect=lambda root, item: {**real_identity(root, item),
                                                                                 'subtitle': 'Eau de Parfum Intense'}):
            cpt.verify_receipt_theme(self.root, JOB, sc.digest(self.binding), 'witch', r)

    def test_solver_needs_horizontal_containment_and_a_whole_pixel_offset(self):
        layout = {'header': {'top': 26, 'height': 120, 'width': 400}, 'labels': {'top': 748}}
        inside = [[100, 400, 300, 900], [400, 400, 600, 900], [700, 400, 1000, 900]]
        self.assertTrue(cpt.solve_square('section', layout, inside, (1080, 1350))['feasible'])
        wide = [[100, 400, 300, 900], [400, 400, 600, 900], [700, 400, 1100, 900]]
        out = cpt.solve_square('section', layout, wide, (1080, 1350))
        self.assertFalse(out['feasible'])
        self.assertFalse(out['items_contained'])
        # 1024 px wide master (scale 1080/1024): a non-negative real interval that holds no whole master pixel
        k = 1080 / 1024
        cap, base = 10, 702
        hi, lo = cap - cpt.SQUARE_EDGE_MARGIN / k, base - (748 - cpt.CLEARANCE) / k
        self.assertTrue(0 <= lo <= hi and math.floor(hi) < math.ceil(lo), (lo, hi))
        thin = cpt.solve_square('section', layout, [[0, cap, 100, base]], (1024, 1280))
        self.assertGreaterEqual(thin['slack'], 0)
        self.assertFalse(thin['feasible'])  # rounding the midpoint would have claimed a fit

    def test_item_box_clearance_and_infeasible_are_reported_never_squeezed(self):
        ok = self.r3_theme({'witch': self.r3_entry('witch', LIGHT, [[330, 300, 700, 820]], offset=200)}, name='ok.json')
        r = self.receipt(self.render_b('witch', ok, 'sq-ok'))
        self.assertFalse([d for d in r['known_defects'] if 'item_box' in d or 'infeasible' in d], r['known_defects'])
        tall = self.r3_theme({'witch': self.r3_entry('witch', LIGHT, [[330, 40, 700, 1240]], offset=0)}, name='tall.json')
        r2 = self.receipt(self.render_b('witch', tall, 'sq-tall'))
        self.assertIn('square_layout_infeasible_without_covering_a_product', r2['known_defects'])
        self.assertIn('panel_within_clearance_of_declared_item_box:persona', r2['known_defects'])
        names = [x for x in r2['lines'] if x['role'] == 'item']
        self.assertTrue(all(x['mobile_px_at_360'] >= 14.5 for x in names))  # text keeps its floor

    def test_r3_schema_refusals_and_r2_unaffected(self):
        moved = self.r3_entry('witch', LIGHT, [[330, 300, 700, 820]])
        moved['belle_house']['visible_bounds'] = list(cpt.FIXED_MARK['visible_bounds'])
        with self.assertRaisesRegex(ValueError, 'fixed at bottom centre'):
            self.render_b('witch', self.r3_theme({'witch': moved}, name='moved.json'), 'moved')
        far = self.r3_entry('witch', LIGHT, [[330, 300, 700, 820]], offset=999)
        with self.assertRaisesRegex(ValueError, 'square crop offset outside the source'):
            self.render_b('witch', self.r3_theme({'witch': far}, name='far.json'), 'far')
        missing = self.r3_entry('witch', LIGHT, [])
        with self.assertRaisesRegex(ValueError, 'one item box per depicted item'):
            self.render_b('witch', self.r3_theme({'witch': missing}, name='missing.json'), 'missing')
        r1 = self.write_theme({'witch': self.theme_entry('witch', LIGHT)}, name='r1-keep.json')
        d = self.render_b('witch', r1, 'r1-keep')
        member = sc.member_record(self.root, JOB, d, asset_id='witch-r1')
        self.assertEqual(sc.verify_member(self.root, JOB, member)['member_id'], 'witch')

    def test_square_member_keeps_its_stable_slot_and_is_named_square(self):
        import desktop_delivery as desktop
        import drive_delivery as dd
        theme = self.r3_theme({'witch': self.r3_entry('witch', LIGHT, [[330, 300, 700, 820]], offset=200)}, name='slot.json')
        member = sc.member_record(self.root, JOB, self.render_b('witch', theme, 'sq-slot'), asset_id='witch-square')
        self.assertEqual(member['export_profile'], 'carousel-1x1')
        self.assertEqual(member['slot'], sc.slot(member['member_index']))  # carousel-NN:carousel-4x5, the stable identity
        self.assertTrue(member['slot'].endswith(':carousel-4x5'))
        sc.verify_member(self.root, JOB, member)
        self.assertEqual(dd.asset_slot(member), member['slot'])
        self.assertTrue(desktop.readable_filename(member, '.png').endswith('-witch - Square - 1x1.png'))
        portrait = sc.member_record(self.root, JOB, self.render_b('witch', self.write_theme(
            {'witch': self.theme_entry('witch', LIGHT)}, name='slot-r1.json'), 'sq-slot-r1'), asset_id='witch-portrait')
        self.assertEqual((portrait['export_profile'], dd.asset_slot(portrait)), ('carousel-4x5', member['slot']))
        self.assertTrue(desktop.readable_filename(portrait, '.png').endswith('-witch - Portrait - 4x5.png'))
        lie = {**portrait, 'export_profile': 'carousel-1x1'}  # a portrait receipt cannot claim the square profile
        with self.assertRaisesRegex(ValueError, 'profile'):
            sc.verify_member(self.root, JOB, lie)
        with self.assertRaises(ValueError):
            desktop.readable_filename({**member, 'export_profile': 'carousel-9x9'}, '.png')


class SquareSectionSubtitleTests(ThemeMixin, SectionEnv):
    """r3 subtitles are exactly the verified review subtitles the renderer draws: no invented text, omission,
    duplicate or cross-item swap passes the gate."""
    SUBS = {'alpha': 'Extrait Intense', 'beta': 'Eau Fraiche'}

    def entry(self):
        e = self.theme_entry('section-1', LIGHT)
        e.pop('product_box')
        e['belle_house'] = {**e['belle_house'], 'anchor': 'bottom-center', 'visible_bounds': list(cpt.FIXED_MARK_SQUARE['visible_bounds'])}
        e['translations'] = {'section': {'source': 'Carousel', 'display': 'Hương cay'}}
        e['item_boxes'] = [[60, 420, 300, 760], [380, 420, 640, 760], [720, 420, 980, 760]]
        e['crop_offset_y'] = 128
        e['header_anchor'] = 'center'
        return e

    def with_review_subtitles(self):
        real = sc.verify_identity
        return patch.object(sc, 'verify_identity', side_effect=lambda root, item: {**real(root, item), 'subtitle': self.SUBS.get(item['id'])})

    def drawn_subtitles(self):
        real = cpt.square_texts

        def texts(root, verified, member, entry):
            t = real(root, verified, member, entry)
            return {**t, 'subtitles': [self.SUBS.get(x['id']) for x in t['items']]}
        return patch.object(cpt, 'square_texts', side_effect=texts)

    def test_subtitles_equal_the_verified_reviews_exactly(self):
        theme = self.write_theme({'section-1': self.entry()}, name='r3-sub.json', revision=cpt.PANEL_THEME_REVISION_R3)
        with self.drawn_subtitles():
            r = self.receipt(self.render_b('section-1', theme, 'r3-sub'))
        with self.with_review_subtitles():
            check = lambda x: cpt.verify_receipt_theme(self.root, JOB, sc.digest(self.binding), 'section-1', x)
            subs = [x for x in r['lines'] if x['role'] == 'subtitle']
            self.assertEqual([x['text'] for x in subs], ['Extrait Intense', 'Eau Fraiche'])
            check(r)
            first_i = r['lines'].index(subs[0])
            invented = copy.deepcopy(r)
            invented['lines'][first_i].update(text='Invented Extrait 500 ml', display_text='Invented Extrait 500 ml',
                                              lines=['Invented Extrait 500 ml'])
            omitted = copy.deepcopy(r)
            del omitted['lines'][first_i]
            duplicated = copy.deepcopy(r)
            duplicated['lines'].append(copy.deepcopy(subs[0]))
            swapped = copy.deepcopy(r)
            a, b = [i for i, x in enumerate(swapped['lines']) if x['role'] == 'subtitle']
            swapped['lines'][a]['basis'], swapped['lines'][b]['basis'] = swapped['lines'][b]['basis'], swapped['lines'][a]['basis']
            for name, bad in (('invented', invented), ('omitted', omitted), ('duplicated', duplicated), ('swapped', swapped)):
                with self.subTest(name), self.assertRaisesRegex(ValueError, 'square receipt subtitle lines'):
                    check(bad)
        with self.assertRaisesRegex(ValueError, 'square receipt subtitle lines'):  # a review without subtitles now
            cpt.verify_receipt_theme(self.root, JOB, sc.digest(self.binding), 'section-1', r)


class SquareLabelDensityTests(ThemeMixin, SectionEnv):
    """AGENTS r147 proposal: optional per-slide label_density for low-set bottles on square-composed masters. Cards and
    text stay inside the canvas, the fixed mark stays clear, names keep their 41.04 px floor and wrap to <= 2 lines,
    and anything that cannot fit is refused or flagged, never squeezed."""

    def entry(self, density=None, boxes=None):
        e = self.theme_entry('section-1', LIGHT)
        e.pop('product_box')
        e['belle_house'] = {**e['belle_house'], 'anchor': 'bottom-center', 'visible_bounds': list(cpt.FIXED_MARK_SQUARE['visible_bounds'])}
        e['translations'] = {'section': {'source': 'Carousel', 'display': 'Hương cay'}}
        e['item_boxes'] = boxes or [[60, 420, 300, 700], [380, 420, 640, 700], [720, 420, 980, 700]]
        e['crop_offset_y'] = 128
        e['header_anchor'] = 'center'
        if density is not None:
            e['label_density'] = density
        return e

    def render(self, density, name, **k):
        theme = self.write_theme({'section-1': self.entry(density, **k)}, name=name + '.json', revision=cpt.PANEL_THEME_REVISION_R3)
        return self.receipt(self.render_b('section-1', theme, name))

    def check_bounds(self, r):
        mark = r['logos']['belle_house']['placement']['visible_bounds']
        labels = [c['box'] for c in r['panel_theme']['cards'] if c['role'] == 'label']
        self.assertEqual(len(labels), 3)
        for b in labels:
            self.assertTrue(0 <= b[0] < b[2] <= 1080 and 0 <= b[1] < b[3] <= 1080 - cpt.SQUARE_BOTTOM_INSET, b)
            self.assertFalse(cpt._overlap(b, mark), (b, mark))  # the fixed footer mark is never covered
        for a, b in zip(labels, labels[1:]):
            self.assertLess(a[2], b[0])  # cards never touch
        items = [x for x in r['lines'] if x['role'] == 'item']
        for x in items:
            self.assertGreaterEqual(x['font_size'], 41.04)
            self.assertLessEqual(len(x['lines']), 2)
            bb = x['bounds']
            self.assertTrue(0 <= bb[0] < bb[2] <= 1080 and 0 <= bb[1] < bb[3] <= 1080, bb)
        for bl in r['logos']['brands']:
            self.assertTrue(all(0 <= v <= 1080 for v in bl['bounds']))
        self.assertFalse([d for d in r['known_defects'] if 'panel' in d or 'text' in d or 'trim' in d], r['known_defects'])
        return labels, mark

    def test_compact_row_is_shorter_inside_the_canvas_and_verifies(self):
        standard = self.render(None, 'std')
        compact = self.render('compact', 'compact')
        s_labels, _ = self.check_bounds(standard)
        c_labels, mark = self.check_bounds(compact)
        self.assertGreater(c_labels[0][1], s_labels[0][1])  # a shorter row starts lower
        self.assertEqual({b[3] for b in c_labels}, {mark[1] - round(1.2 * 10.8)})  # all end above the mark
        self.assertEqual([b[0] for b in c_labels], [b[0] for b in s_labels])  # same columns
        cpt.verify_receipt_theme(self.root, JOB, sc.digest(self.binding), 'section-1', compact)
        member = sc.member_record(self.root, JOB, self.render_b('section-1', self.write_theme(
            {'section-1': self.entry('compact')}, name='compact-rec.json', revision=cpt.PANEL_THEME_REVISION_R3), 'compact-rec'),
            asset_id='section-compact')
        sc.verify_member(self.root, JOB, member)

    def test_compact_split_keeps_the_mark_clear_and_the_middle_name_on_one_line(self):
        r = self.render('compact-split', 'split')
        labels, mark = self.check_bounds(r)
        left, mid, right = labels
        self.assertEqual(mid[3], mark[1] - round(1.2 * 10.8))  # only the middle card sits above the mark
        self.assertTrue(left[2] < mark[0] and right[0] > mark[2])  # outer cards are clear of the mark horizontally
        self.assertEqual(left[1], mid[1])
        self.assertEqual(right[1], mid[1])
        middle = [x for x in r['lines'] if x['role'] == 'item'][1]
        self.assertEqual(len(middle['lines']), 1)
        again = self.render('compact-split', 'split-again')
        self.assertEqual(r['output_sha256'], again['output_sha256'])  # deterministic replay
        cpt.verify_receipt_theme(self.root, JOB, sc.digest(self.binding), 'section-1', r)

    def test_unfit_names_and_bad_options_are_refused_or_flagged(self):
        real = cpt.square_texts

        def names(*new):
            def texts(*a, **k):
                t = real(*a, **k)
                return {**t, 'names': list(new)}
            return patch.object(cpt, 'square_texts', side_effect=texts)
        with names('Alpha', 'An Extraordinarily Long Middle Perfume Name Indeed', 'Gamma'), \
                self.assertRaisesRegex(ValueError, 'narrower than 160 px'):
            self.render('compact-split', 'split-long')
        with names('Alpha Noir Eau de Parfum Extraordinaire Intense Edition', 'Beta', 'Gamma'):
            r = self.render('compact', 'compact-long')
        self.assertTrue([d for d in r['known_defects'] if d.startswith('name_wraps_past_two_lines_in_dense_row:')], r['known_defects'])
        for bad in ('tight', None, ''):
            e = self.entry()
            e['label_density'] = bad
            with self.subTest(bad=bad), self.assertRaisesRegex(ValueError, 'label_density must be one of'):
                self.render_b('section-1', self.write_theme({'section-1': e}, name=f'bad-{bad}.json',
                                                            revision=cpt.PANEL_THEME_REVISION_R3), f'bad-{bad}')
        from PIL import ImageDraw
        d = ImageDraw.Draw(Image.new('RGB', (10, 10)))
        with self.assertRaisesRegex(ValueError, 'section-slide option'):
            cpt.square_layout(d, 'persona', {'heading': 'x', 'names': ['y'], 'subtitles': [None]},
                              self.root / sc.SERIF, sc.SANS, density='compact')


R3_GOLDEN = {
    "r3-cover": "0c157cfcdffc0c2ebaea9deafe5d6c72c4aea838e75ca78886a6a26b58347438",
    "r3-witch": "5df4b053170e385c50fd80516f1f68e56f7cc18e1802492890f798118c798547",
    "r3-section-None": "cd81f7639a8843e4e8b89863acf9159f9880f7534e2bf76e8fabf92dafea195b",
    "r3-section-compact": "c173a9930973460c17766ff75e8ca66a3960854bcbf9d984c6e1dde2a05b2945",
    "r3-section-compact-split": "8e0ff1b7ad8c7871fa7783c4227a684c302748168ea30754f90a259a28a5fd4d"
}  # r3 fixture outputs captured before r4 existed


class SquareR3GoldenTests(ThemeMixin, SectionEnv):
    """r4 is opt-in: the r3 square renderer (default, compact and compact-split) keeps its exact output bytes."""

    def test_r3_section_outputs_are_byte_identical_to_before_r4(self):
        dens = SquareLabelDensityTests.entry
        for d in (None, 'compact', 'compact-split'):
            theme = self.write_theme({'section-1': dens(self, d)}, name=f'g-{d}.json', revision=cpt.PANEL_THEME_REVISION_R3)
            r = self.receipt(self.render_b('section-1', theme, f'g-{d}'))
            self.assertEqual(r['output_sha256'], R3_GOLDEN['r3-section-' + str(d)], d)
            self.assertEqual(r['display_revision'], cpt.DISPLAY_REVISION_R3)
            self.assertEqual(r['logos']['belle_house']['placement']['visible_bounds'][:2], [454, 975])
        self.assertEqual(cpt.FIXED_MARK_SQUARE, {'anchor': 'bottom-center', 'visible_bounds': [454, 975, 627, 1054]})


class SquareR3GoldenPersonaTests(ThemeMixin, Env):
    def test_r3_cover_and_persona_outputs_are_byte_identical_to_before_r4(self):
        e = SquareR3Tests.r3_entry
        theme = self.write_theme({'cover': e(self, 'cover', DARK, []), 'witch': e(self, 'witch', LIGHT, [[330, 300, 700, 820]], offset=200)},
                                 name='gold.json', revision=cpt.PANEL_THEME_REVISION_R3)
        for mid in ('cover', 'witch'):
            self.assertEqual(self.receipt(self.render_b(mid, theme, 'gold-' + mid))['output_sha256'], R3_GOLDEN['r3-' + mid], mid)

    VI = SquareR3Tests.VI


class SquareUniformR4SectionTests(ThemeMixin, SectionEnv):
    """r4: one top-centred header box and three identical product cards at fixed positions; names at their floor in
    balanced <= 2 lines; the r4 mark (152x68) fixed lower; nothing covers the mark or leaves the canvas."""
    U = cpt.UNIFORM_R4

    def entry(self, **over):
        e = SquareLabelDensityTests.entry(self)
        e['belle_house'] = {**e['belle_house'], 'visible_bounds': list(cpt.FIXED_MARK_SQUARE_R4['visible_bounds'])}
        e['item_boxes'] = [[60, 420, 300, 760], [380, 420, 640, 760], [720, 420, 980, 760]]
        e.update(over)
        return e

    def theme(self, name='r4.json', **over):
        return self.write_theme({'section-1': self.entry(**over)}, name=name, revision=cpt.PANEL_THEME_REVISION_R4)

    def test_cards_header_mark_and_names_are_uniform_and_inside(self):
        r = self.receipt(self.render_b('section-1', self.theme(), 'r4'))
        self.assertEqual((r['display_revision'], r['panel_theme']['revision'], r['export_profile']),
                         (cpt.DISPLAY_REVISION_R4, cpt.PANEL_THEME_REVISION_R4, cpt.SQUARE_PROFILE))
        self.assertEqual(r['known_defects'], [] if not r['known_defects'] else [d for d in r['known_defects'] if d.startswith('source_crop_upscaled')])
        cards = {c['role']: [] for c in r['panel_theme']['cards']}
        for c in r['panel_theme']['cards']:
            cards[c['role']].append(c['box'])
        u = self.U
        bottom = cpt.FIXED_MARK_SQUARE_R4['visible_bounds'][1] - u['mark_gap']
        self.assertEqual(cards['label'], [[27, bottom - u['card_h'], 361, bottom], [373, bottom - u['card_h'], 707, bottom],
                                          [719, bottom - u['card_h'], 1053, bottom]])
        self.assertEqual({(b[2] - b[0], b[3] - b[1]) for b in cards['label']}, {(334, 158)})
        (hdr,) = cards['header']
        self.assertEqual((hdr[1], hdr[3] - hdr[1]), (u['header_top'], u['header_h']))
        self.assertLessEqual(abs((hdr[0] + hdr[2]) / 2 - 540), 0.5)  # top-centred
        mark = r['logos']['belle_house']['placement']['visible_bounds']
        self.assertLessEqual(max(abs(a - b) for a, b in zip(mark, cpt.FIXED_MARK_SQUARE_R4['visible_bounds'])), cpt.MARK_TOLERANCE)
        for b in cards['label'] + cards['header']:
            self.assertTrue(0 <= b[0] < b[2] <= 1080 and 0 <= b[1] < b[3] <= 1080)
            self.assertFalse(cpt._overlap(b, mark))
        for x in r['lines']:
            bb = x['bounds']
            self.assertTrue(0 <= bb[0] < bb[2] <= 1080 and 0 <= bb[1] < bb[3] <= 1080, bb)
            if x['role'] == 'item':
                self.assertEqual(x['font_size'], 41.04)
                self.assertLessEqual(len(x['lines']), 2)
        cpt.verify_receipt_theme(self.root, JOB, sc.digest(self.binding), 'section-1', r)
        again = self.receipt(self.render_b('section-1', self.theme(name='r4b.json'), 'r4b'))
        self.assertEqual(r['output_sha256'], again['output_sha256'])  # deterministic

    def test_member_record_keeps_stable_slot_square_name_and_gate(self):
        import desktop_delivery as desktop
        import drive_delivery as dd
        member = sc.member_record(self.root, JOB, self.render_b('section-1', self.theme(), 'r4-rec'), asset_id='section-r4')
        self.assertEqual((member['export_profile'], dd.asset_slot(member)), ('carousel-1x1', sc.slot(member['member_index'])))
        self.assertTrue(desktop.readable_filename(member, '.png').endswith(' - Square - 1x1.png'))
        sc.verify_member(self.root, JOB, member)
        moved = self.receipt(self.render_b('section-1', self.theme(), 'r4-moved'))
        moved['logos']['belle_house']['placement']['visible_bounds'] = list(cpt.FIXED_MARK_SQUARE['visible_bounds'])
        with self.assertRaisesRegex(ValueError, 'fixed bottom-centre slot'):
            cpt.verify_receipt_theme(self.root, JOB, sc.digest(self.binding), 'section-1', moved)

    def test_r4_refusals(self):
        for over, why in (({'header_anchor': 'left'}, 'always top-centred'), ({'label_density': 'compact'}, 'needs exactly'),
                          ({'belle_house': {**self.entry()['belle_house'], 'visible_bounds': list(cpt.FIXED_MARK_SQUARE['visible_bounds'])}},
                           'fixed at bottom centre')):
            with self.subTest(why=why), self.assertRaisesRegex(ValueError, why):
                self.render_b('section-1', self.theme(name=why[:6] + '.json', **over), 'bad-' + why[:6])
        real = cpt.square_texts
        with patch.object(cpt, 'square_texts', side_effect=lambda *a, **k: {**real(*a, **k), 'names': [
                'Alpha Noir Eau de Parfum Intense', 'Beta Rouge', 'Gamma'], 'subtitles': ['Extrait de Parfum', None, None]}):
            r = self.receipt(self.render_b('section-1', self.theme(name='sub.json'), 'r4-sub'))
        self.assertIn('name_exceeds_uniform_name_area:Testbrand Alpha Noir Eau de Parfum', r['known_defects'])  # reported, card never grows
        self.assertEqual({(c['box'][3] - c['box'][1]) for c in r['panel_theme']['cards'] if c['role'] == 'label'}, {158})
        with patch.object(cpt, 'square_texts', side_effect=lambda *a, **k: {**real(*a, **k), 'names': [
                'An Extraordinarily Long Perfume Name That Cannot Fit Two Lines', 'Beta', 'Gamma']}):
            r = self.receipt(self.render_b('section-1', self.theme(name='long.json'), 'r4-long'))
        self.assertTrue([d for d in r['known_defects'] if d.startswith('name_wraps_past_two_lines_in_dense_row:')
                         or d.startswith('name_exceeds_uniform_name_area:')], r['known_defects'])

    def test_balanced_wrap_with_the_pinned_serif(self):
        from PIL import ImageDraw
        d = ImageDraw.Draw(Image.new('RGB', (10, 10)))
        font = cpt._font(self.root / sc.SERIF, 41.04, True)
        inner = self.U['card_w'] - 2 * self.U['inner_pad']
        self.assertEqual(cpt.balanced_wrap(d, 'Eden Juicy Apple 01', font, inner), ['Eden Juicy', 'Apple 01'])
        self.assertEqual(cpt.balanced_wrap(d, 'Nectarine Blossom & Honey', font, inner), ['Nectarine Blossom', '& Honey'])
        self.assertEqual(cpt.balanced_wrap(d, 'Lime Basil & Mandarin', font, inner), ['Lime Basil', '& Mandarin'])
        self.assertEqual(cpt.balanced_wrap(d, 'Vanilla Candy Rock Sugar 42', font, inner), ['Vanilla Candy', 'Rock Sugar 42'])
        self.assertEqual(cpt.balanced_wrap(d, 'Grapefruit', font, inner), ['Grapefruit'])


class SquareUniformR4PersonaTests(ThemeMixin, Env):
    VI = SquareR3Tests.VI

    def test_persona_and_cover_keep_their_design_above_the_r4_mark(self):
        e = SquareR3Tests.r3_entry
        entries = {}
        for mid, pal, boxes, off in (('cover', DARK, [], None), ('witch', LIGHT, [[330, 300, 700, 820]], 200)):
            x = e(self, mid, pal, boxes, offset=off)
            x['belle_house'] = {**x['belle_house'], 'visible_bounds': list(cpt.FIXED_MARK_SQUARE_R4['visible_bounds'])}
            entries[mid] = x
        theme = self.write_theme(entries, name='r4p.json', revision=cpt.PANEL_THEME_REVISION_R4)
        bottom = cpt.FIXED_MARK_SQUARE_R4['visible_bounds'][1] - cpt.UNIFORM_R4['mark_gap']
        for mid in ('cover', 'witch'):
            r = self.receipt(self.render_b(mid, theme, 'r4p-' + mid))
            card = next(c['box'] for c in r['panel_theme']['cards'] if c['role'] in ('cover', 'persona'))
            self.assertEqual(card[3], bottom)
            self.assertFalse([d for d in r['known_defects'] if 'panel' in d or 'text' in d or 'trim' in d], r['known_defects'])
            self.assertEqual(r['display_revision'], cpt.DISPLAY_REVISION_R4)
            cpt.verify_receipt_theme(self.root, JOB, sc.digest(self.binding), mid, r)


class SharedLabelR5PersonaTests(ThemeMixin, Env):
    """r5: the single-item panel is THE shared product label: optional heading row, the brand logo centred ABOVE the
    name, the name centred below at Monday's type contract; every panel of a series has the same size."""
    VI = {'title': 'Hương thơm nào hợp với cá tính Halloween của bạn?', 'persona': 'Bí ẩn — Phù thủy'}

    def entries(self, lines=1):
        e = SquareR3Tests.r3_entry
        out = {}
        for mid, pal, boxes, off in (('cover', DARK, [], None), ('witch', LIGHT, [[330, 300, 700, 800]], 200),
                                     ('vampire', DARK, [[330, 300, 700, 800]], 200)):
            x = e(self, mid, pal, boxes, offset=off)
            x['belle_house'] = {**x['belle_house'], 'visible_bounds': list(cpt.FIXED_MARK_SQUARE_R4['visible_bounds'])}
            if mid != 'cover' and lines is not None:
                x['label_name_lines'] = lines
            out[mid] = x
        return out

    def test_brand_above_name_centred_in_a_fixed_panel(self):
        theme = self.write_theme(self.entries(lines=2), name='r5p.json', revision=cpt.PANEL_THEME_REVISION_R5)  # a subtitle needs 2
        one = self.receipt(self.render_b('vampire', self.write_theme(self.entries(lines=1), name='r5p1.json',
                                                                   revision=cpt.PANEL_THEME_REVISION_R5), 'r5p1'))
        self.assertTrue([d for d in one['known_defects'] if d.startswith('name_exceeds_uniform_name_area:')],
                        one['known_defects'])  # too small an area for name + subtitle is reported, never squeezed
        panels = []
        for mid in ('witch', 'vampire'):
            r = self.receipt(self.render_b(mid, theme, 'r5p-' + mid))
            self.assertEqual((r['display_revision'], r['export_profile']), (cpt.DISPLAY_REVISION_R5, cpt.SQUARE_PROFILE))
            self.assertFalse([d for d in r['known_defects'] if not d.startswith('source_crop_upscaled')], r['known_defects'])
            (panel,) = [c['box'] for c in r['panel_theme']['cards'] if c['role'] == 'persona']
            panels.append(panel)
            self.assertEqual((panel[2] - panel[0], panel[0] + panel[2]), (cpt.LABEL_R5['panel_w'], 1080))  # centred, fixed width
            self.assertEqual(panel[3], cpt.FIXED_MARK_SQUARE_R4['visible_bounds'][1] - cpt.UNIFORM_R4['mark_gap'])
            heading = next(x for x in r['lines'] if x['role'] == 'persona')
            name = next(x for x in r['lines'] if x['role'] == 'item')
            (brand,) = r['logos']['brands']
            b = brand['bounds']
            self.assertLess(heading['bounds'][3], b[1])  # heading row, then the brand ...
            self.assertLess(b[3], name['bounds'][1])  # ... ABOVE the name, never beside it
            for box in (b, name['bounds'], heading['bounds']):
                self.assertLessEqual(abs((box[0] + box[2]) / 2 - 540), 1.0)  # all centred on the panel
            self.assertEqual(name['font_size'], cpt.LABEL_R5['name_px'])
            self.assertLessEqual(b[3] - b[1], cpt.LABEL_R5['brand_h'])
            mark = r['logos']['belle_house']['placement']['visible_bounds']
            self.assertFalse(cpt._overlap(panel, mark))
            cpt.verify_receipt_theme(self.root, JOB, sc.digest(self.binding), mid, r)
            member = sc.member_record(self.root, JOB, self.render_b(mid, theme, 'r5p-rec-' + mid), asset_id=mid + '-r5')
            sc.verify_member(self.root, JOB, member)
        self.assertEqual(panels[0], panels[1])  # the same panel on every slide of the series

    def test_r5_cover_matches_r4_and_panel_options_are_strict(self):
        r4 = self.entries(lines=None)
        t4 = self.write_theme(r4, name='r4c.json', revision=cpt.PANEL_THEME_REVISION_R4)
        t5 = self.write_theme(self.entries(), name='r5c.json', revision=cpt.PANEL_THEME_REVISION_R5)
        self.assertEqual(self.receipt(self.render_b('cover', t4, 'c4'))['output_sha256'],
                         self.receipt(self.render_b('cover', t5, 'c5'))['output_sha256'])
        missing = self.write_theme(self.entries(lines=None), name='r5-missing.json', revision=cpt.PANEL_THEME_REVISION_R5)
        with self.assertRaisesRegex(ValueError, 'label_name_lines is set on single-item'):
            self.render_b('witch', missing, 'r5-missing')
        bad = self.entries(lines=3)
        with self.assertRaisesRegex(ValueError, 'label_name_lines must be 1 or 2'):
            self.render_b('witch', self.write_theme(bad, name='r5-bad.json', revision=cpt.PANEL_THEME_REVISION_R5), 'r5-bad')
        r4_with = self.entries()
        with self.assertRaisesRegex(ValueError, 'needs exactly'):  # r4 never takes the r5 option
            self.render_b('witch', self.write_theme(r4_with, name='r4-with.json', revision=cpt.PANEL_THEME_REVISION_R4), 'r4-with')


class SharedLabelR5SectionTests(ThemeMixin, SectionEnv):
    def test_r5_sections_are_the_r4_cards_byte_for_byte(self):
        e = SquareUniformR4SectionTests.entry(self)
        a = self.receipt(self.render_b('section-1', self.write_theme({'section-1': e}, name='s4.json',
                                                                      revision=cpt.PANEL_THEME_REVISION_R4), 's4'))
        b = self.receipt(self.render_b('section-1', self.write_theme({'section-1': e}, name='s5.json',
                                                                      revision=cpt.PANEL_THEME_REVISION_R5), 's5'))
        self.assertEqual(a['output_sha256'], b['output_sha256'])
        self.assertEqual(b['display_revision'], cpt.DISPLAY_REVISION_R5)
        with self.assertRaisesRegex(ValueError, 'single-item'):  # a three-item section never takes a panel option
            self.render_b('section-1', self.write_theme({'section-1': {**e, 'label_name_lines': 2}}, name='s5b.json',
                                                        revision=cpt.PANEL_THEME_REVISION_R5), 's5b')

    U = cpt.UNIFORM_R4


class SingleItemDefaultTests(unittest.TestCase):
    """The catalogue names the r5 layout as the single_item_carousel default; new themes resolve it from there."""

    def binding(self, *members, **extra):
        return {'members': [dict(m) for m in members], **extra}

    def test_default_resolves_for_single_item_carousels_only(self):
        cover = {'kind': 'cover', 'item_ids': []}
        one = {'kind': 'persona', 'item_ids': ['a']}
        single = self.binding(cover, one, {'kind': 'persona', 'item_ids': ['b']})
        d = cpt.default_single_item_theme(single)
        self.assertEqual((d['layout'], d['revision']), ('atmospheric-scene-single-item-product-label-square-r1',
                                                        cpt.PANEL_THEME_REVISION_R5))
        self.assertEqual(d['mark'], cpt.FIXED_MARK_SQUARE_R4)
        import theme_layouts
        self.assertEqual(theme_layouts.default_for('single_item_carousel'), d['layout'])
        layout = theme_layouts.require_usable(d['layout'], 'thematic_carousel')  # also usable for Theme Collections
        self.assertEqual(layout['format'], {'profile': 'carousel-1x1', 'size': [1080, 1080]})
        self.assertTrue(cpt.single_item_carousel(self.binding(one)))  # cover optional
        for bad in (self.binding(cover, {'kind': 'section', 'item_ids': ['a', 'b', 'c']}),  # three-item sections
                    self.binding(cover, {'kind': 'persona', 'item_ids': ['a', 'b']}),  # more than one item per slide
                    self.binding(cover, one, view_profile='handbag-exact-views-r1'),  # exact-view carousels
                    self.binding(cover), self.binding()):
            self.assertFalse(cpt.single_item_carousel(bad))
            with self.assertRaisesRegex(ValueError, 'not a single-item-per-page carousel'):
                cpt.default_single_item_theme(bad)
        for bad in (None, [], 'x', {'members': None}, {'members': ['persona']}, {'members': [{'kind': 'persona', 'item_ids': 'a'}]},
                    self.binding(cover, cover, one)):
            self.assertIs(cpt.single_item_carousel(bad), False)  # never raises, always a bool
            with self.assertRaisesRegex(ValueError, 'not a single-item-per-page carousel'):
                cpt.default_single_item_theme(bad)
        self.assertIs(cpt.single_item_carousel(self.binding(cover)), False)  # cover-only: False, not []
        self.assertIs(cpt.single_item_carousel(single), True)
        cat = theme_layouts.load()
        layout = cat['layouts'][d['layout']]
        self.assertEqual((layout['status'], cat['defaults']['single_item_carousel']), ('default', d['layout']))
        self.assertIn('single_item_carousel', layout['kinds'])
        self.assertTrue(theme_layouts.check_against_runtime())
        for k in ('atmospheric-scene-scooped-frame-adaptive-r1', 'atmospheric-scene-scooped-frame-adaptive-square-r1',
                  'atmospheric-scene-scooped-frame-adaptive-square-uniform-r1'):
            theme_layouts.require_usable(k, 'thematic_carousel')  # earlier layouts stay usable

if __name__ == '__main__':
    unittest.main()

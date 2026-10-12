"""Legacy r6 prompt bytes: contracts without the sourced arrangement compile exactly as before.

Expected texts are literal compiler outputs for synthetic canonical inputs, derived from the
pre-arrangement compiler. This file never imports packaging_arrangement, so it can also run
against the unpatched copy to confirm the expectations were not fitted to the patch.
"""
import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import arrangement_isolation as iso  # noqa: E402

iso.install()
import image_request  # noqa: E402
import studio_set  # noqa: E402

V6 = 'framing-direct-reference-r6-target-footprint'
TARGET = {'width_fraction': 0.12, 'height_fraction': 0.24}
FRAMING = ({}, '', {'revision': 'full-product-framing-r5-target-footprint', 'target_footprint': dict(TARGET),
                    'target_footprint_normalized': [0.44, 0.38, 0.56, 0.62]})
FRAME = ('- FRAMING FIRST: match final guide envelope 12.00% width/24.00% height, '
         'x44.00–56.00%, y38.00–62.00%. Scene fills remaining frame.\n')
PHOTO = '- Photorealistic4:3; no padding/filler/added text/logos.\n'
FINAL = '- Final guide controls footprint size/position only, never item shape. Never render markings.\n'
URL = 'https://example.test/jo-malone/vanilla-anise'
ASSESSMENT = {
    'revision': 'scent-assessment-r2', 'selected_source_id': 'official', 'sources': [{'id': 'official', 'url': URL}],
    'product': {'product_name': 'Jo Malone London Vanilla & Anise Cologne', 'concentration': 'Cologne', 'size': '100ml'},
    'notes': [{'id': i, 'name': n, 'source_id': 'official', 'source_url': URL}
              for i, n in (('vanilla', 'Vanilla'), ('star-anise', 'Star Anise'), ('orchid', 'Orchid'), ('musk', 'Musk'))]}


def inputs(identity):
    items = [{'index': i, 'use': 'identity_material_only'} for i in range(1, identity + 1)]
    return items + [{'index': identity + 1, 'use': 'creative_style_only'},
                    {'index': identity + 2, 'use': 'composition_guide_only'}]


def marked_fourth():
    return {'job': '2026-10-18-morning', 'role': 'studio_alt', 'product_type': 'perfume',
            'product': 'Jo Malone London Vanilla & Anise Cologne 100 ml', 'prompt_profile': V6,
            'palette': ['charcoal', 'cream', 'amber'], 'framing_target': dict(TARGET),
            'photo_workflow_revision': 'all-items-five-r1', 'photo_set_revision': 'five-photos-r1',
            'delivery_naming_revision': 'five-photos-r1',
            'packaging_evidence': {'packaging_state': 'closed_assembled', 'bottle_position': 'outside_beside',
                                   'required_packages': 1},
            'studio_set_revision': 'studio-set-ingredients-r1',
            'studio_ingredients': {'assessment_revision': 'scent-assessment-r2',
                                   'assessment_sha256': studio_set.digest(ASSESSMENT),
                                   'notes': [{'id': 'vanilla', 'name': 'Vanilla'}, {'id': 'star-anise', 'name': 'Star Anise'},
                                             {'id': 'orchid', 'name': 'Orchid'}]},
            'source_constraints': ['Preserve exact printed labels, silver domed cap, black ribbon and closure.']}


class LegacyPromptBytes(unittest.TestCase):
    def compile(self, d, identity):
        return image_request.direct_prompt_v6(d, d['product'], inputs(identity), FRAMING)

    def test_unmarked_historical_beside_box_fourth(self):
        d = {'job': '2026-10-14-evening', 'role': 'studio_alt', 'product_type': 'perfume',
             'product': 'Chanel Coco Mademoiselle Eau de Parfum Intense 100 ml', 'prompt_profile': V6,
             'palette': ['oxblood', 'ivory', 'brass'], 'framing_target': dict(TARGET),
             'packaging_evidence': {'packaging_state': 'closed_assembled', 'bottle_position': 'outside_beside',
                                    'required_packages': 1}}
        self.assertEqual(self.compile(d, 1), FRAME
            + '- Chanel Coco Mademoiselle Eau de Parfum Intense 100 ml: originals 1 govern appearance/geometry only. IGNORE their subject size/crop.\n'
            + '- Creative 2: scene/light only; IGNORE product size/placement; remove depicted products/branding. Show exactly one authentic item.\n'
            + '- Studio only; no lifestyle context.\n'
            + '- Palette: oxblood, ivory, brass; overrides creative colors; preserve authentic item/packaging colors.\n'
            + '- Center product body and complete union. Preserve proportions, attached parts, required packaging/support/contact. Bottle beside fully closed matching retail box.\n'
            + PHOTO + FINAL)

    def test_r109_marked_beside_box_fourth(self):
        self.assertEqual(self.compile(marked_fourth(), 2), FRAME
            + '- Jo Malone London Vanilla & Anise Cologne 100 ml: originals 1,2 govern appearance/geometry only. IGNORE their subject size/crop.\n'
            + '- Creative 3 studio set: keep its composition/backdrop/surfaces/layers/props/light; ignore its product size/placement.'
              ' Replace all products/branding with one authentic bottle and closed box; ingredients become Vanilla, Star Anise, Orchid.\n'
            + '- Palette: charcoal, cream, amber for backdrop/surfaces/light; keep product/packaging and natural ingredient colors.\n'
            + '- Center product body and complete union. Preserve proportions, attached parts, required packaging/support/contact. Bottle beside fully closed matching retail box.\n'
            + PHOTO
            + '- Source limits: Preserve exact printed labels, silver domed cap, black ribbon and closure.\n'
            + FINAL)

    def test_r109_marked_box_free_fifth(self):
        d = {'job': '2026-10-15-evening', 'role': 'studio_fifth', 'product_type': 'perfume',
             'product': 'Maison Margiela Replica By the Fireplace Eau de Toilette 100 ml', 'prompt_profile': V6,
             'palette': ['smoke', 'rust', 'cream'], 'framing_target': dict(TARGET),
             'studio_set_revision': 'studio-set-ingredients-r1',
             'studio_ingredients': {'assessment_revision': 'scent-assessment-r1', 'assessment_sha256': 'b' * 64,
                                    'notes': [{'id': 'chestnut', 'name': 'Chestnut'}, {'id': 'clove', 'name': 'Clove'},
                                              {'id': 'vanilla', 'name': 'Vanilla'}]}}
        self.assertEqual(self.compile(d, 1), FRAME
            + '- Maison Margiela Replica By the Fireplace Eau de Toilette 100 ml: originals 1 govern appearance/geometry only. IGNORE their subject size/crop.\n'
            + '- Creative 2 studio set: keep its composition/backdrop/surfaces/layers/props/light; ignore its product size/placement.'
              ' Replace all products/branding with one authentic bottle; ingredients become Chestnut, Clove, Vanilla.\n'
            + '- Palette: smoke, rust, cream for backdrop/surfaces/light; keep product/packaging and natural ingredient colors.\n'
            + '- Center product body and complete union. Preserve proportions, attached parts, required packaging/support/contact. No packaging.\n'
            + PHOTO + FINAL)

    def test_hero_is_untouched(self):
        d = {'job': '2026-10-16-morning', 'role': 'hero', 'product_type': 'perfume',
             'product': 'Viktor&Rolf Flowerbomb Eau de Parfum 50 ml', 'prompt_profile': V6,
             'palette': ['blush', 'ivory', 'gold'], 'framing_target': dict(TARGET)}
        self.assertEqual(self.compile(d, 1), FRAME
            + '- Viktor&Rolf Flowerbomb Eau de Parfum 50 ml: originals 1 govern appearance/geometry only. IGNORE their subject size/crop.\n'
            + '- Creative 2: scene/light only; IGNORE product size/placement; remove depicted products/branding. Show exactly one authentic item.\n'
            + '- Hero: context only.\n'
            + '- Palette: blush, ivory, gold; overrides creative colors; preserve authentic item/packaging colors.\n'
            + '- Center product body and complete union. Preserve proportions, attached parts, required packaging/support/contact.\n'
            + PHOTO + FINAL)

    def test_r109_note_checks_still_bind_the_marked_fourth(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            review = root / 'data/state/reviews/2026-10-18-morning.json'
            review.parent.mkdir(parents=True)
            review.write_text(json.dumps({'product_type': 'perfume', 'scent_assessment': ASSESSMENT,
                                          'product_name': 'Jo Malone London Vanilla & Anise Cologne'}))
            studio_set.require_new(marked_fourth(), root)
            unverified = marked_fourth()
            unverified['studio_ingredients']['notes'][2] = {'id': 'tonka', 'name': 'Tonka Bean'}
            repeated = marked_fourth()
            repeated['product'] = 'Jo Malone London Vanilla & Anise Cologne Cologne 100 ml'
            for d in (unverified, repeated):
                with self.subTest(product=d['product']), self.assertRaises(ValueError):
                    studio_set.require_new(d, root)


if __name__ == '__main__':
    unittest.main()

"""jewelry-components-hidden-clasp-r1: a bracelet whose fastening no inspected original shows stays
truthfully unknown, front views only, never an included boolean; r1, earrings and necklaces unchanged."""
import copy, sys, tempfile, unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import bottle_scale_qa as scale
import image_crop_guide as guide
import image_request as request
import primary_object_generation as gen
import product_types as pt
import variant_group as vg
import tests.test_variant_group as grouped
from tests.test_earrings_configuration import earrings, REFS as EAR_REFS

SEEN = 'observed directly on the authentic retailer original'
UNSEEN = 'Fastening is not visible in the inspected front and worn originals.'
UNKNOWN = {'value': 'unknown', 'status': 'unknown', 'reference_ids': []}


def part(included, *refs):
    return {'included': included, 'reference_ids': list(refs), 'observation': SEEN}


def hidden(*refs):
    refs = list(refs) or ['official-1-0']
    return {'revision': pt.HIDDEN_CLASP_REVISION, 'kind': 'bracelet', 'kind_reference_ids': refs[:1],
            'components': {'chain': part(False, *refs), 'band': part(False, *refs), 'pendant': part(False, *refs),
                           'bracelet': part(True, *refs),
                           'clasp': {'status': pt.HIDDEN_CLASP_STATUS, 'reference_ids': refs, 'observation': UNSEEN}}}


def known(*refs):
    return {'revision': pt.JEWELRY_CONFIGURATION_REVISION, 'kind': 'bracelet', 'kind_reference_ids': list(refs[:1]),
            'components': {k: part(k in ('bracelet', 'clasp'), *refs) for k in pt.JEWELRY_COMPONENTS}}


def make_hidden(identity, views=('front',)):
    """Dune shape: own front/worn originals, closure unknown, clasp unknown_not_visible."""
    for ref in identity['references']:
        ref['views'] = list(views)
    identity['identity']['closure'] = dict(UNKNOWN)
    identity['jewelry_configuration'] = hidden(*[r['id'] for r in identity['references']])
    return identity


def make_known(identity):
    identity['jewelry_configuration'] = known(*[r['id'] for r in identity['references']])
    return identity


def lv_group(root, role, views=('front',), n=7, dune=(5, 6)):
    """Seven variants grouped on hero/studio_alt; focus v1 keeps r1; variants at `dune` hide their clasp."""
    d = grouped.contract(root, n, role, kind='jewelry')
    for i, v in enumerate(d['variant_group']['variants']):
        # Reference labels cover 'side' so a side request reaches the hidden-clasp rule, not plain coverage.
        make_hidden(v['identity'], ('front', 'side')) if i in dune else make_known(v['identity'])
    d['jewelry_identity'] = d['variant_group']['variants'][0]['identity']
    d['jewelry_views'] = list(views)
    return d


class HiddenClaspSchemaTests(unittest.TestCase):
    def setUp(self):
        td = tempfile.TemporaryDirectory(); self.addCleanup(td.cleanup)
        self.root = Path(td.name); self.path = self.root / 'contract.json'

    def dune(self, views=('front',)):
        return make_hidden(grouped.identity(self.root, 'jewelry', 6, images=3), views)

    def test_fm1_dune_identity_validates_for_front(self):
        identity = self.dune()
        self.assertIs(pt.validate_jewelry_identity(identity, self.root, ('front',)), identity)
        for labels in (['front', 'monogram_detail'], ['worn'], ['worn', 'detail']):  # actual Dune labels
            with self.subTest(labels=labels):
                identity['references'][0]['views'] = labels + ['front']
                pt.validate_jewelry_identity(identity, self.root, ('front',))

    def test_fm2_non_front_views_expose_unknown_fastening(self):
        for views in (('front', 'detail'), ('back',), ('side',), ('top',), ('bottom',)):
            with self.subTest(views=views), self.assertRaisesRegex(ValueError, 'only front views'):
                pt.validate_jewelry_identity(self.dune(['front', 'side', 'back', 'detail', 'top', 'bottom']), self.root, views)

    def test_fm3_unknown_never_becomes_an_included_value(self):
        for value in (True, False, None):
            cfg = hidden(); cfg['components']['clasp']['included'] = value
            with self.subTest(value=value), self.assertRaisesRegex(ValueError, 'never an included value'):
                pt.validate_jewelry_configuration(cfg, ['official-1-0'], hidden_clasp=True)
        cfg = hidden(); cfg['components']['clasp']['status'] = 'unknown'
        with self.assertRaisesRegex(ValueError, 'never an included value'):
            pt.validate_jewelry_configuration(cfg, ['official-1-0'], hidden_clasp=True)

    def test_fm4_asserted_closure_contradicts_unknown_clasp(self):
        identity = self.dune()
        identity['identity']['closure'] = {'value': 'Two gold-tone studs', 'status': 'verified',
                                           'reference_ids': [identity['references'][0]['id']]}
        with self.assertRaisesRegex(ValueError, 'unknown closure fact'):
            pt.validate_jewelry_identity(identity, self.root, ('front',))

    def test_fm5_existing_fastening_evidence_must_use_r1(self):
        for label in ('closure', 'rear', 'back', 'interior', 'closure_or_interior_detail', 'Clasp'):
            identity = self.dune(); identity['references'][1]['views'] = ['front', label]
            with self.subTest(label=label), self.assertRaisesRegex(ValueError, 'Fastening evidence exists'):
                pt.validate_jewelry_identity(identity, self.root, ('front',))

    def test_fm6_other_kinds_and_components_stay_strict(self):
        ids = ['official-1-0']
        cases = {
            'ring': lambda c: c.update(kind='ring'), 'pendant': lambda c: c.update(kind='pendant'),
            'necklace': lambda c: c.update(kind='necklace'), 'earrings': lambda c: c.update(kind='earrings'),
            'chain not bool': lambda c: c['components']['chain'].pop('included'),
            'band truthy': lambda c: c['components']['band'].update(included=1),
            'bracelet excluded': lambda c: c['components']['bracelet'].update(included=False),
            'band borrowed': lambda c: c['components']['band'].update(included=True),
            'missing component': lambda c: c['components'].pop('pendant'),
            'clasp no evidence': lambda c: c['components']['clasp'].update(reference_ids=[]),
            'clasp unbound ref': lambda c: c['components']['clasp'].update(reference_ids=['invented']),
            'clasp short observation': lambda c: c['components']['clasp'].update(observation='hidden'),
            'clasp extra claim': lambda c: c['components']['clasp'].update(material='gold studs'),
            'extra key': lambda c: c.update(pair={}),
            'no kind evidence': lambda c: c.update(kind_reference_ids=[]),
        }
        for label, mutate in cases.items():
            cfg = hidden(); mutate(cfg)
            with self.subTest(label), self.assertRaises(ValueError):
                pt.validate_jewelry_configuration(cfg, ids, hidden_clasp=True)
        chain_bracelet = hidden(); chain_bracelet['components']['chain']['included'] = True  # r1 allows a chain bracelet
        pt.validate_jewelry_configuration(chain_bracelet, ids, hidden_clasp=True)

    def test_fm7_r1_messages_and_strictness_unchanged(self):
        cfg = known('a'); del cfg['components']['clasp']
        with self.assertRaisesRegex(ValueError, '^Each jewelry component needs explicit included/excluded evidence$'):
            pt.validate_jewelry_configuration(cfg, ['a'])
        cfg = known('a'); cfg['components']['clasp']['included'] = None
        with self.assertRaisesRegex(ValueError, '^Jewelry component applicability must be source observed: clasp$'):
            pt.validate_jewelry_configuration(cfg, ['a'], hidden_clasp=True)
        cfg = known('a'); cfg['components']['clasp'] = hidden('a')['components']['clasp']  # marker-free unknown
        with self.assertRaises(ValueError):
            pt.validate_jewelry_configuration(cfg, ['a'], hidden_clasp=True)

    def test_fm8_default_and_historical_guide_callers_fail_closed(self):
        with self.assertRaisesRegex(ValueError, 'primary-object, front-only caller'):
            pt.validate_jewelry_configuration(hidden())
        for revision in (guide.JEWELRY_REVISION, guide.NECKLACE_REVISION):
            with self.subTest(revision=revision), self.assertRaisesRegex(ValueError, 'primary-object, front-only caller'):
                guide.metadata(1536, 1152, 'jewelry', revision=revision, jewelry_configuration=hidden())

    def test_fm9_earrings_and_necklace_rules_unchanged(self):
        cfg = earrings()
        self.assertIs(pt.validate_jewelry_configuration(cfg, EAR_REFS), cfg)
        self.assertIs(pt.validate_jewelry_configuration(cfg, EAR_REFS, hidden_clasp=True), cfg)
        necklace = {'revision': pt.JEWELRY_CONFIGURATION_REVISION, 'kind': 'necklace', 'kind_reference_ids': ['a'],
                    'components': {k: part(k in ('chain', 'pendant'), 'a') for k in pt.JEWELRY_COMPONENTS}}
        d = {**grouped.contract(self.root, 2, 'studio', kind='jewelry'), 'prompt_profile': gen.PROFILES[0]}
        d.pop('variant_group'); d['jewelry_identity'] = {'jewelry_configuration': necklace}
        with self.assertRaisesRegex(ValueError, 'necklace retains sourced chain/clasp/pendant'):
            gen.validate_contract(d)

    def test_fm10_all_seven_variants_kept_and_views_bound_to_shown_variants(self):
        focus = lv_group(self.root, 'studio', views=('front', 'side'))
        self.assertEqual(len(focus['variant_group']['variants']), 7)
        self.assertIs(vg.check_sources(focus, self.path, self.root), focus['variant_group'])  # Dune unshown: front only
        group = lv_group(self.root, 'hero')
        self.assertIs(vg.check_sources(group, self.path, self.root), group['variant_group'])
        group = lv_group(self.root, 'hero', views=('front', 'side'))
        with self.assertRaisesRegex(ValueError, 'only front views'):
            vg.check_sources(group, self.path, self.root)
        sibling = self.root / 'sibling.json'
        trimmed = lv_group(self.root, 'hero')
        trimmed['variant_group']['variants'] = trimmed['variant_group']['variants'][:5]  # Dune silently dropped
        import json
        sibling.write_text(json.dumps(trimmed))
        with self.assertRaisesRegex(ValueError, 'variant_group differs'):
            vg.check_siblings(lv_group(self.root, 'hero'), self.root, self.path)

    def test_fm11_line_only_when_a_shown_identity_hides_its_clasp(self):
        prompt = lambda d: gen.prompt(d, grouped.NAME, grouped.inputs(d), grouped.FRAMING)
        focus = lv_group(self.root, 'studio')
        all_known = lv_group(self.root, 'studio', dune=())
        self.assertNotIn(gen.HIDDEN_FASTENING_LINE, prompt(focus))
        self.assertEqual(prompt(focus), prompt(all_known))  # Brown focus bytes unchanged
        group, plain = lv_group(self.root, 'hero'), lv_group(self.root, 'hero', dune=())
        lines = prompt(group).splitlines()
        self.assertEqual(lines.count(gen.HIDDEN_FASTENING_LINE), 1)
        self.assertEqual(lines[lines.index(gen.HIDDEN_FASTENING_LINE) - 1], vg.clause(group, grouped.inputs(group)))
        self.assertEqual(prompt(group).replace(gen.HIDDEN_FASTENING_LINE + '\n', ''), prompt(plain))
        self.assertNotIn(gen.HIDDEN_FASTENING_LINE, prompt(plain))

    def test_fm12_over_budget_fails_closed_without_truncation(self):
        d = {**lv_group(self.root, 'hero'), 'source_constraints': [' '.join(['authentic'] * 25)],
             'palette': [' '.join(['ivory'] * 30)]}
        with self.assertRaisesRegex(ValueError, 'prompt exceeds150words'):
            gen.prompt(d, grouped.NAME, grouped.inputs(d), grouped.FRAMING)

    def test_fm13_measurement_never_reports_unknown_clasp_visible(self):
        def case(cfg, closure, visible):
            identity = {'references': [{'id': 'a'}], 'jewelry_configuration': cfg, 'identity': {'closure': closure}}
            included = sorted(k for k, v in cfg['components'].items() if v.get('included') is True)
            obs = {'product_type': 'jewelry', 'includes_complete_jewelry': True, 'jewelry_configuration': cfg,
                   'included_components_measured': included,
                   'closure_visibility': {'visible': visible, 'reference_ids': closure['reference_ids'],
                                          'observation': 'Inspected the measured bracelet closure region in full.',
                                          'unknown_not_invented': True}}
            return scale.jewelry_measurement(obs, identity)
        verified = {'value': 'studs', 'status': 'verified', 'reference_ids': ['a']}
        self.assertTrue(case(known('a'), verified, True))
        excluded = known('a'); excluded['components']['clasp']['included'] = False
        self.assertTrue(case(excluded, verified, False))
        with self.assertRaisesRegex(ValueError, 'must not be depicted as visible'):
            case(excluded, verified, True)
        self.assertTrue(case(hidden('a'), dict(UNKNOWN), False))
        with self.assertRaisesRegex(ValueError, 'must not be depicted as visible'):
            case(hidden('a'), dict(UNKNOWN), True)

    def test_fm14_only_the_primary_route_accepts_the_marker(self):
        meta = gen.plain_guide_metadata(1536, 1152, 'jewelry', hidden())
        self.assertEqual(meta['jewelry_configuration'], hidden())
        d = lv_group(self.root, 'hero')
        self.assertEqual(gen.validate_contract(d), 'jewelry')
        dune_focus = copy.deepcopy(d); dune_focus.pop('variant_group')
        dune_focus['jewelry_identity'] = d['variant_group']['variants'][5]['identity']
        self.assertEqual(gen.validate_contract(dune_focus), 'jewelry')
        legacy = copy.deepcopy(d); legacy.pop('framing_policy_revision')
        with self.assertRaises(ValueError):
            request.validate_new_direct_profile(legacy)
        self.assertEqual(guide.required_revision('jewelry', hidden()), guide.JEWELRY_REVISION)
        with self.assertRaisesRegex(ValueError, 'primary-object, front-only caller'):
            guide.metadata(1536, 1152, 'jewelry', jewelry_configuration=hidden())

    def test_fm15_changed_dune_bytes_still_fail(self):
        identity = self.dune()
        grouped.write(self.root, identity['references'][2]['path'], (1, 2, 3))
        with self.assertRaisesRegex(ValueError, 'Jewelry reference bytes changed'):
            pt.validate_jewelry_identity(identity, self.root, ('front',))


if __name__ == '__main__':
    unittest.main()

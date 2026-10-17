"""jewelry-earrings-r1: earrings are their own sourced kind, never a pendant; r1 kinds and prompts are unchanged."""
import copy, hashlib, sys, tempfile, unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import bottle_scale_qa as scale
import primary_object_generation as gen
import product_types as pt
from tests.test_lighting_choice import compile_lines, jewelry
from tests.test_creative_adaptation_r2 import R2, bag

SEEN = 'observed directly on the authentic Dior original'


def part(included, *refs):
    return {'included': included, 'reference_ids': list(refs), 'observation': SEEN}


def earrings(drop=True, pair=None):
    """Shape of the 2026-10-25 suspended-crystal pair (drop included) or the 10-27 studs (drop excluded)."""
    return {'revision': pt.EARRINGS_CONFIGURATION_REVISION, 'kind': 'earrings', 'kind_reference_ids': ['pair-front'],
            'components': {'body': part(True, 'pair-front'), 'post': part(True, 'fastening'),
                           'clasp': part(True, 'fastening'), 'drop': part(drop, 'pair-front', 'detail')},
            'pair': pair or {'count': 2, 'symmetry': 'matched', 'reference_ids': ['pair-front'], 'observation': SEEN}}


def asymmetric():
    """Shape of the 2026-10-29 star-only plus star-and-DIOR pair."""
    members = [{'id': 'star', 'design': 'Star stud alone with one crystal; no lettering', 'reference_ids': ['pair-front']},
               {'id': 'star-dior', 'design': 'Star stud with crystal DIOR letters mounted below on a support',
                'reference_ids': ['pair-front', 'side']}]
    return earrings(drop=False, pair={'count': 2, 'symmetry': 'asymmetric', 'reference_ids': ['pair-front'],
                                      'observation': SEEN, 'members': members})


REFS = ['pair-front', 'fastening', 'detail', 'side']


def r1(kind, included):
    return {'revision': pt.JEWELRY_CONFIGURATION_REVISION, 'kind': kind, 'kind_reference_ids': ['pair-front'],
            'components': {k: part(k in included, 'pair-front') for k in pt.JEWELRY_COMPONENTS}}


class EarringsConfigurationTests(unittest.TestCase):
    def test_sourced_matched_stud_and_asymmetric_pairs_validate(self):
        for cfg in (earrings(), earrings(drop=False), asymmetric()):
            self.assertIs(pt.validate_jewelry_configuration(cfg, REFS), cfg)
            self.assertIs(pt.validate_jewelry_configuration(cfg), cfg)

    def test_earrings_never_borrow_pendant_or_legacy_components(self):
        cfg = earrings(); cfg['kind'] = 'pendant'
        with self.assertRaisesRegex(ValueError, 'earrings kind'):
            pt.validate_jewelry_configuration(cfg, REFS)
        legacy = r1('earrings', {'pendant'})  # r1 revision cannot carry the new kind
        with self.assertRaisesRegex(ValueError, 'jewelry kind'):
            pt.validate_jewelry_configuration(legacy, REFS)
        for false in ('chain', 'pendant', 'band', 'bracelet'):
            bad = earrings(); bad['components'][false] = part(True, 'pair-front')
            with self.subTest(component=false), self.assertRaisesRegex(ValueError, 'component'):
                pt.validate_jewelry_configuration(bad, REFS)
        bad = earrings(); del bad['components']['drop']
        with self.assertRaisesRegex(ValueError, 'component'):
            pt.validate_jewelry_configuration(bad, REFS)

    def test_applicability_must_be_explicit_observed_and_bound(self):
        mutations = {
            'body excluded': lambda c: c['components']['body'].update(included=False),
            'truthy not bool': lambda c: c['components']['post'].update(included=1),
            'no evidence': lambda c: c['components']['clasp'].update(reference_ids=[]),
            'short observation': lambda c: c['components']['drop'].update(observation='seen'),
            'extra claim': lambda c: c['components']['post'].update(material='gold'),
            'unknown component ref': lambda c: c['components']['drop'].update(reference_ids=['invented']),
            'unknown kind ref': lambda c: c.update(kind_reference_ids=['invented']),
            'unknown pair ref': lambda c: c['pair'].update(reference_ids=['invented']),
            'missing pair': lambda c: c.pop('pair'),
            'single earring': lambda c: c['pair'].update(count=1),
            'unsupported symmetry': lambda c: c['pair'].update(symmetry='mirrored'),
            'matched invents members': lambda c: c['pair'].update(members=asymmetric()['pair']['members']),
        }
        for label, mutate in mutations.items():
            bad = earrings(); mutate(bad)
            with self.subTest(label), self.assertRaises(ValueError):
                pt.validate_jewelry_configuration(bad, REFS)

    def test_asymmetric_pair_names_two_distinct_sourced_earrings(self):
        def broken(mutate):
            cfg = asymmetric(); mutate(cfg['pair']); return cfg
        cases = {
            'no members': lambda p: p.pop('members'),
            'one member': lambda p: p['members'].pop(),
            'mirrored design': lambda p: p['members'][1].update(design=' star stud ALONE with one crystal;  no lettering'),
            'duplicate id': lambda p: p['members'][1].update(id='star'),
            'unsourced member': lambda p: p['members'][1].update(reference_ids=[]),
            'member ref not authentic': lambda p: p['members'][1].update(reference_ids=['worn-face']),
            'vague design': lambda p: p['members'][0].update(design='star'),
        }
        for label, mutate in cases.items():
            with self.subTest(label), self.assertRaises(ValueError):
                pt.validate_jewelry_configuration(broken(mutate), REFS)

    def test_identity_binds_configuration_to_its_own_hashed_originals(self):
        from PIL import Image
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp); refs = []
            for key in REFS:
                path = root / (key + '.png'); Image.new('RGB', (8, 8), 'gold').save(path)
                refs.append({'id': key, 'url': 'https://www.dior.com/' + key, 'creator': 'Christian Dior',
                             'permitted_use': 'reference_only', 'path': path.name,
                             'sha256': hashlib.sha256(path.read_bytes()).hexdigest(), 'views': ['front']})
            facts = {k: {'value': 'verified ' + k, 'reference_ids': ['pair-front'], 'status': 'verified'}
                     for k in pt.JEWELRY_IDENTITY_FIELDS}
            identity = {'product_type': 'jewelry', 'identity': facts, 'references': refs, 'jewelry_configuration': asymmetric()}
            self.assertIs(pt.validate_jewelry_identity(identity, root), identity)
            identity['references'] = refs[:2]  # the side original that sources the DIOR support is gone
            with self.assertRaisesRegex(ValueError, 'bind authentic originals'):
                pt.validate_jewelry_identity(identity, root)

    def test_existing_measurement_binds_every_included_earring_component(self):
        identity = {'references': [{'id': k} for k in REFS], 'jewelry_configuration': earrings(),
                    'identity': {'closure': {'reference_ids': ['fastening'], 'status': 'verified'}}}
        obs = {'product_type': 'jewelry', 'includes_complete_jewelry': True, 'jewelry_configuration': earrings(),
               'included_components_measured': ['body', 'clasp', 'drop', 'post'],
               'closure_visibility': {'visible': True, 'reference_ids': ['fastening'],
                                      'observation': 'Push backs visible as on the authentic rear original.'}}
        self.assertTrue(scale.jewelry_measurement(obs, identity))
        obs['included_components_measured'] = ['body', 'clasp', 'post']  # suspended drop omitted
        with self.assertRaisesRegex(ValueError, 'every included component'):
            scale.jewelry_measurement(obs, identity)

    def test_primary_prompt_protects_the_pair_and_never_mirrors_asymmetry(self):
        def contract(cfg):
            return {**bag('studio'), **R2, 'product_type': 'jewelry', 'jewelry_identity': {'jewelry_configuration': cfg}}
        matched, asym = (compile_lines(contract(c), 'Exact Dior earrings') for c in (earrings(), asymmetric()))
        self.assertIn('intact earring pair, both matching, with authentic fastenings and visible contact', matched[0])
        self.assertIn('intact earring pair, each its own sourced design, never mirrored, with authentic fastenings', asym[0])
        self.assertEqual(matched[1:], asym[1:])
        bad = earrings(); bad['components']['chain'] = part(True, 'pair-front')
        with self.assertRaises(ValueError):
            compile_lines(contract(bad), 'Exact Dior earrings')

    def test_legacy_r1_kinds_keep_validation_and_prompt_bytes(self):
        for kind, included in (('bracelet', {'bracelet', 'clasp'}), ('ring', {'band'}),
                               ('necklace', {'chain', 'clasp', 'pendant'}), ('pendant', {'chain', 'clasp', 'pendant'})):
            cfg = r1(kind, included)
            self.assertEqual(pt.validate_jewelry_configuration(copy.deepcopy(cfg), REFS), cfg)
        with self.assertRaisesRegex(ValueError, 'contradict'):
            pt.validate_jewelry_configuration(r1('ring', {'band', 'chain'}), REFS)
        line = compile_lines({**jewelry('studio'), **R2}, 'Exact bracelet')[0]
        self.assertEqual(line, '- Final guide: natural focal scale; intact complete bracelet body and defining chain '
                               'and visible contact inside its region. Secondary scenery may cross crop edges.')


if __name__ == '__main__':
    unittest.main()

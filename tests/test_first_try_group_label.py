"""AGENTS r118: a grouped handbag role may carry the shared model label without the focus colour."""
import copy, sys, unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
from first_try_delivery import _check_source_binding

JOB = '2026-10-24-midday'
SHA = 'a' * 64
PIN = {'path': 'assets/x.jpg', 'sha256': SHA, 'origin': 'https://example.com/x', 'observation': 'Inspected variant listing with every colour.'}
BINDING = {'job': JOB, 'source_row': 115, 'brief_revision': 'br1', 'source_sha256': 'abc', 'source_file_id': 'f1'}
CFG = {'source_file_id': 'f1'}


class Store:
    root = Path('.')


def ident(color, variant, brand='Jacquemus', model='Le Chiquito (signature mini)'):
    facts = {'brand': brand, 'model': model, 'variant': variant, 'size': 'Mini', 'material': 'Leather', 'color': color, 'hardware': 'Gold-tone'}
    return {'product_type': 'handbag', 'identity': {k: {'value': v, 'reference_ids': ['r']} for k, v in facts.items()}}


BLACK = ident('Black', 'Black/Grizzly')
PINK = ident('Pink', 'Pink P00704871')


def contract(role='studio_alt', product='Jacquemus Le Chiquito Mini', identity=BLACK, group=True):
    d = {'job': JOB, 'role': role, 'product': product, 'product_type': 'handbag', 'handbag_identity': copy.deepcopy(identity),
         'source_schedule_binding': dict(BINDING)}
    if group:
        d['variant_group'] = {'revision': 'variant-group-r1', 'availability': {'basis': 'brand_verified', 'source': PIN, 'stock_check': PIN},
                              'grouped_roles': ['studio_alt', 'studio_fifth'], 'focus': 'black',
                              'variants': [{'id': 'black', 'identity': copy.deepcopy(BLACK)}, {'id': 'pink', 'identity': copy.deepcopy(PINK)}]}
    return d


def job(name='Jacquemus Le Chiquito Mini, black', identity=BLACK):
    return {'id': JOB, 'product_type': 'handbag', 'source_row': 115, 'brief_revision': 'br1', 'source_sha256': 'abc',
            'evidence': {'product_name': name, 'product_type': 'handbag', 'handbag_identity': copy.deepcopy(identity)}}


def check(c, j=None, role=None):
    return _check_source_binding(Store(), j or job(), {'contract': c, 'role': role or c['role']}, CFG)


class GroupLabel(unittest.TestCase):
    def test_grouped_roles_accept_shared_model_label(self):
        for role in ('studio_alt', 'studio_fifth'):
            self.assertIsNone(check(contract(role)))

    def test_focus_full_name_unchanged(self):
        for role in ('hero', 'studio', 'extra', 'studio_alt'):
            self.assertIsNone(check(contract(role, product='Jacquemus Le Chiquito Mini, black')))
        self.assertIsNone(check(contract('hero', product='Jacquemus Le Chiquito Mini, black', group=False)))

    def test_suffix_case_folds_but_prefix_is_exact(self):
        self.assertIsNone(check(contract(), job('Jacquemus Le Chiquito Mini, BLACK')))
        with self.assertRaises(ValueError):
            check(contract(product='jacquemus le chiquito mini'))

    def rejects(self, c, j=None, role=None):
        with self.assertRaisesRegex(ValueError, 'differ|variant|focus|brand|grouped'):
            check(c, j, role)

    def test_focus_roles_and_unmarked_contracts_reject_short_label(self):
        for role in ('hero', 'studio', 'extra'):
            self.rejects(contract(role))
        self.rejects(contract(group=False))

    def test_invalid_group_rejects(self):
        for mutate in (lambda g: g.pop('focus'), lambda g: g.update(revision='variant-group-r0'),
                       lambda g: g['variants'].pop(), lambda g: g.update(focus='pink'),
                       lambda g: g['variants'][1]['identity']['identity']['model'].update(value='Le Bambino'),
                       lambda g: g['variants'][1]['identity']['identity']['brand'].update(value='Celine'),
                       lambda g: g.update(grouped_roles='studio_alt')):
            c = contract();mutate(c['variant_group'])
            self.rejects(c)

    def test_wrong_suffix_or_names_reject(self):
        for name in ('Jacquemus Le Chiquito Mini, pink', 'Jacquemus Le Chiquito Mini black', 'Jacquemus Le Chiquito Mini,  black',
                     'Jacquemus Le Chiquito Mini, black ', 'Jacquemus Le Chiquito Mini, Black, black', 'Jacquemus Le Chiquito, black',
                     'Jacquemus Le Bambino Mini, black', 'Jacquemus Le Chiquito Mini (signature), black', 'Jacquemus Le Chiquito Mini - black'):
            self.rejects(contract(), job(name))
        for product in ('Jacquemus Le Chiquito', 'Jacquemus Le Chiquito Mini ', 'Jacquemus Le Chiquito Mini, Black Mini', 'Jacquemus Chiquito', '', None):
            self.rejects(contract(product=product))
        # Self-consistent name/label pairs still need a non-blank label starting with the sourced brand and a space.
        for product in ('Le Chiquito Mini', 'JacquemusLe Chiquito Mini', 'Celine Le Chiquito Mini', 'Jacquemus', ''):
            self.rejects(contract(product=product), job(product + ', black'))

    def test_brand_prefix_needs_whole_word(self):
        self.rejects(contract(product='JacquemusX Mini'), job('JacquemusX Mini, black'))

    def test_changed_identity_rejects(self):
        self.rejects(contract(), job(identity=PINK))
        self.rejects(contract(identity=PINK))

    def test_chain_role_must_match_contract_role(self):
        self.rejects(contract('studio_alt'), role='hero')
        self.rejects(contract('hero'), role='studio_alt')

    def test_blank_or_malformed_facts_reject(self):
        for color in ('', ' ', ' Black', None, 7):
            bad = ident(color, 'Black/Grizzly')
            c = contract(identity=bad)
            c['variant_group']['variants'][0]['identity'] = copy.deepcopy(bad)
            self.rejects(c, job('Jacquemus Le Chiquito Mini, ' + str(color), bad))
        bad = ident('Black', 'Black/Grizzly', brand='')
        c = contract(identity=bad)
        c['variant_group']['variants'][0]['identity'] = copy.deepcopy(bad)
        c['variant_group']['variants'][1]['identity']['identity']['brand']['value'] = ''
        self.rejects(c, job(identity=bad))
        self.rejects(contract(), job(None))

    def test_source_binding_drift_still_rejects(self):
        c = contract();c['source_schedule_binding']['source_row'] = 116
        with self.assertRaisesRegex(ValueError, 'row differs'):
            check(c)
        c = contract();c['source_schedule_binding']['source_file_id'] = 'f2'
        with self.assertRaisesRegex(ValueError, 'identity changed'):
            check(c)


if __name__ == '__main__':
    unittest.main()

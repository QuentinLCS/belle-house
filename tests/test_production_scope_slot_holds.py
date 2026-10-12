import copy
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
from read_schedule import expand_multi_perfume_jobs, fingerprint
from production_scope import effective_production


def row(job_id, source_row, product, **extra):
    raw = {'Product / Topic': product, 'Post Slot': job_id[11:].title()}
    return {'id': job_id, 'source_row': source_row, 'date': job_id[:10], 'slot': job_id[11:],
            'product': product, 'source': raw, 'brief_revision': fingerprint(raw), 'issues': [],
            'drive_route': None, **extra}


def expand(parent, products):
    cfg = {'product_selections': {parent['id']: {
        'source_revision': parent['brief_revision'], 'products': products}}}
    return expand_multi_perfume_jobs({'jobs': [parent]}, cfg), cfg


def ids(entries, key='id'):
    return {entry[key] for entry in entries}


class ExceptionWithNonPerfumeTests(unittest.TestCase):
    """AGENTS r110: bag/jewelry beside exception holds entire slot, no draft released."""

    def _exception_with_nonperfume(self, extra_type):
        parent = row('2026-10-14-morning', 50, 'Perfume X, Item Y, Perfume Z')
        products = [
            {'slug': 'perfume-x', 'product': 'Perfume X', 'product_type': 'perfume'},
            {'slug': 'item-y', 'product': 'Item Y', 'product_type': extra_type},
            {'slug': 'perfume-z', 'product': 'Perfume Z', 'product_type': 'perfume'},
        ]
        queue, cfg = expand(parent, products)
        x, y, z = (parent['id'] + '--' + s for s in ('perfume-x', 'item-y', 'perfume-z'))
        binding = {
            'kind': 'one_cohesive_master', 'status': 'approved',
            'authorization': 'root test', 'source_row': 50,
            'brief_revision': parent['brief_revision'],
            'depicted_job_ids': [x, z],
            'draft_job': parent['id'] + '##cohesive',
        }
        scope_cfg = {**cfg, 'production_scope': {
            'exceptions': {parent['id']: binding}, 'primaries': {}}}
        return queue, scope_cfg, x, y, z

    def test_handbag_beside_exception_holds_entire_slot(self):
        queue, cfg, x, y, z = self._exception_with_nonperfume('handbag')
        scope = effective_production(queue, cfg)
        self.assertEqual(scope['exception_drafts'], [])
        self.assertEqual(scope['ordinary'], [])
        held = {h['job']: h['reason'] for h in scope['held']}
        self.assertEqual(held[x], 'exception_member_single_master_only')
        self.assertEqual(held[z], 'exception_member_single_master_only')
        self.assertEqual(held[y], 'same_slot_ambiguous_with_exception')

    def test_jewelry_beside_exception_holds_entire_slot(self):
        queue, cfg, x, y, z = self._exception_with_nonperfume('jewelry')
        scope = effective_production(queue, cfg)
        self.assertEqual(scope['exception_drafts'], [])
        self.assertEqual(scope['ordinary'], [])
        held = {h['job']: h['reason'] for h in scope['held']}
        self.assertEqual(held[x], 'exception_member_single_master_only')
        self.assertEqual(held[z], 'exception_member_single_master_only')
        self.assertEqual(held[y], 'same_slot_ambiguous_with_exception')


class SeparateNonPerfumeSameSlotTests(unittest.TestCase):
    """AGENTS r110: separate bag/jewelry at same actual slot as exception draft holds draft."""

    def _draft_with_standalone_nonperfume(self, extra_type):
        slot_id = '2026-10-15-midday'
        parent = row(slot_id, 60, 'Perfume M, Perfume N')
        products = [
            {'slug': 'perfume-m', 'product': 'Perfume M', 'product_type': 'perfume'},
            {'slug': 'perfume-n', 'product': 'Perfume N', 'product_type': 'perfume'},
        ]
        queue, cfg = expand(parent, products)
        m, n = slot_id + '--perfume-m', slot_id + '--perfume-n'
        extra = {**row(slot_id, 61, 'Extra Item', product_type=extra_type),
                 'id': slot_id + '-extra'}
        queue['jobs'].append(extra)
        binding = {
            'kind': 'one_cohesive_master', 'status': 'approved',
            'authorization': 'root test', 'source_row': 60,
            'brief_revision': parent['brief_revision'],
            'depicted_job_ids': [m, n],
            'draft_job': slot_id + '##pair',
        }
        scope_cfg = {**cfg, 'production_scope': {
            'exceptions': {slot_id: binding}, 'primaries': {}}}
        return queue, scope_cfg, extra, slot_id + '##pair'

    def test_standalone_bag_same_slot_holds_draft(self):
        queue, cfg, bag, draft_id = self._draft_with_standalone_nonperfume('handbag')
        scope = effective_production(queue, cfg)
        self.assertEqual(scope['exception_drafts'], [])
        held = {h['job']: h['reason'] for h in scope['held']}
        self.assertEqual(held[bag['id']], 'same_slot_ambiguous_with_exception')
        self.assertEqual(held[draft_id], 'same_slot_ambiguous_with_exception')

    def test_standalone_jewelry_same_slot_holds_draft(self):
        queue, cfg, jewel, draft_id = self._draft_with_standalone_nonperfume('jewelry')
        scope = effective_production(queue, cfg)
        self.assertEqual(scope['exception_drafts'], [])
        held = {h['job']: h['reason'] for h in scope['held']}
        self.assertEqual(held[jewel['id']], 'same_slot_ambiguous_with_exception')
        self.assertEqual(held[draft_id], 'same_slot_ambiguous_with_exception')

    def test_bound_standalone_bag_blocks_draft(self):
        queue, cfg, bag, draft_id = self._draft_with_standalone_nonperfume('handbag')
        cfg['production_scope']['primaries'][bag['id']] = {
            'status': 'approved', 'authorization': 'root test',
            'source_row': 61, 'brief_revision': bag['brief_revision'],
            'job': bag['id'],
        }
        scope = effective_production(queue, cfg)
        self.assertEqual(scope['exception_drafts'], [])
        held = {h['job']: h['reason'] for h in scope['held']}
        self.assertEqual(held[bag['id']], 'binding_requires_expanded_source_group')
        self.assertEqual(held[draft_id], 'same_slot_ambiguous_with_exception')
        self.assertEqual(sum(1 for h in scope['held'] if h['job'] == bag['id']), 1)

    def test_bound_standalone_jewelry_blocks_draft(self):
        queue, cfg, jewel, draft_id = self._draft_with_standalone_nonperfume('jewelry')
        cfg['production_scope']['primaries'][jewel['id']] = {
            'status': 'approved', 'authorization': 'root test',
            'source_row': 61, 'brief_revision': jewel['brief_revision'],
            'job': jewel['id'],
        }
        scope = effective_production(queue, cfg)
        self.assertEqual(scope['exception_drafts'], [])
        held = {h['job']: h['reason'] for h in scope['held']}
        self.assertEqual(held[jewel['id']], 'binding_requires_expanded_source_group')
        self.assertEqual(held[draft_id], 'same_slot_ambiguous_with_exception')
        self.assertEqual(sum(1 for h in scope['held'] if h['job'] == jewel['id']), 1)


class PrimaryWithUnresolvedSiblingTests(unittest.TestCase):
    """AGENTS r110: bound primary with unresolved sibling holds the slot."""

    def test_primary_held_when_sibling_unresolved(self):
        parent = row('2026-10-13-evening', 45, 'Perfume A, Mystery B')
        products = [
            {'slug': 'perfume-a', 'product': 'Perfume A', 'product_type': 'perfume'},
            {'slug': 'mystery-b', 'product': 'Mystery B', 'product_type': 'unresolved'},
        ]
        queue, cfg = expand(parent, products)
        a, b = parent['id'] + '--perfume-a', parent['id'] + '--mystery-b'
        primary = {
            'status': 'approved', 'authorization': 'root chose A',
            'source_row': 45, 'brief_revision': parent['brief_revision'], 'job': a,
        }
        scope_cfg = {**cfg, 'production_scope': {
            'primaries': {parent['id']: primary}, 'exceptions': {}}}
        scope = effective_production(queue, scope_cfg)
        self.assertEqual(scope['ordinary'], [])
        held = {h['job']: h['reason'] for h in scope['held']}
        self.assertEqual(held[a], 'product_type_unresolved')
        self.assertEqual(held[b], 'product_type_unresolved')

    def test_primary_with_resolved_bag_sibling_proceeds(self):
        parent = row('2026-10-14-evening', 55, 'Perfume A, Bag B, Perfume C')
        products = [
            {'slug': 'perfume-a', 'product': 'Perfume A', 'product_type': 'perfume'},
            {'slug': 'bag-b', 'product': 'Bag B', 'product_type': 'handbag'},
            {'slug': 'perfume-c', 'product': 'Perfume C', 'product_type': 'perfume'},
        ]
        queue, cfg = expand(parent, products)
        a = parent['id'] + '--perfume-a'
        b = parent['id'] + '--bag-b'
        c = parent['id'] + '--perfume-c'
        primary = {
            'status': 'approved', 'authorization': 'root chose A',
            'source_row': 55, 'brief_revision': parent['brief_revision'], 'job': a,
        }
        scope_cfg = {**cfg, 'production_scope': {
            'primaries': {parent['id']: primary}, 'exceptions': {}}}
        scope = effective_production(queue, scope_cfg)
        self.assertIn(a, ids(scope['ordinary']))
        self.assertIn(b, ids(scope['ordinary']))
        self.assertEqual({h['job']: h['reason'] for h in scope['held']},
                         {c: 'excess_perfume_in_slot'})


class ExclusionsBeforeCountingTests(unittest.TestCase):
    """AGENTS r110: Simon and real-footage excluded before slot counting."""

    def test_simon_excluded_does_not_create_false_duplicate(self):
        real = row('2026-10-14-morning', 30, 'Perfume A')
        simon = {**row('2026-10-14-morning', 31, 'Perfume B',
                        source_assignment={'raw_assignment': 'Simon'}),
                 'id': '2026-10-14-morning-simon'}
        scope = effective_production({'jobs': [real, simon]}, {})
        self.assertEqual(ids(scope['ordinary']), {real['id']})
        self.assertEqual(ids(scope['excluded'], 'job'), {simon['id']})
        self.assertEqual(scope['held'], [])

    def test_footage_excluded_does_not_create_false_duplicate(self):
        real = row('2026-10-14-midday', 32, 'Perfume C')
        footage = {**row('2026-10-14-midday', 33, 'Perfume D'),
                   'id': '2026-10-14-midday-footage'}
        scope = effective_production(
            {'jobs': [real, footage],
             'skipped_production_modes': [{'source_row': 33,
                 'reason': 'explicit_user_instruction_generations_only_skip_real_original_footage'}]},
            {})
        self.assertEqual(ids(scope['ordinary']), {real['id']})
        self.assertEqual(ids(scope['excluded'], 'job'), {footage['id']})
        self.assertEqual(scope['held'], [])


class PerfumeOnlyControlTests(unittest.TestCase):
    """Perfume-only groups release normally — controls for the hold fixes."""

    def test_valid_exception_perfume_only_releases_draft(self):
        parent = row('2026-10-15-morning', 42, 'Perfume X, Perfume Y')
        products = [
            {'slug': 'perfume-x', 'product': 'Perfume X', 'product_type': 'perfume'},
            {'slug': 'perfume-y', 'product': 'Perfume Y', 'product_type': 'perfume'},
        ]
        queue, cfg = expand(parent, products)
        x, y = parent['id'] + '--perfume-x', parent['id'] + '--perfume-y'
        binding = {
            'kind': 'one_cohesive_master', 'status': 'approved',
            'authorization': 'root test', 'source_row': 42,
            'brief_revision': parent['brief_revision'],
            'depicted_job_ids': [x, y],
            'draft_job': parent['id'] + '##cohesive',
        }
        scope_cfg = {**cfg, 'production_scope': {
            'exceptions': {parent['id']: binding}, 'primaries': {}}}
        scope = effective_production(queue, scope_cfg)
        self.assertEqual(len(scope['exception_drafts']), 1)
        self.assertEqual(scope['exception_drafts'][0]['id'], parent['id'] + '##cohesive')
        self.assertEqual(scope['ordinary'], [])


class SlotHoldTests(unittest.TestCase):
    def test_valid_primary_bag_and_unknown_all_held(self):
        parent_id = '2026-11-01-morning'
        parent = {'id': parent_id, 'source_row': 50, 'date': '2026-11-01', 'slot': 'morning',
                  'product': 'Perfume X, Bag Y, Mystery Z',
                  'source': {'Product / Topic': 'Perfume X, Bag Y, Mystery Z', 'Post Slot': 'Morning'},
                  'brief_revision': '', 'issues': [], 'drive_route': None}
        parent['brief_revision'] = fingerprint(parent['source'])
        products = [
            {'slug': 'perfume-x', 'product': 'Perfume X', 'product_type': 'perfume'},
            {'slug': 'bag-y', 'product': 'Bag Y', 'product_type': 'handbag'},
            {'slug': 'mystery-z', 'product': 'Mystery Z', 'product_type': 'unresolved'},
        ]
        cfg = {'product_selections': {parent_id: {'source_revision': parent['brief_revision'], 'products': products}}}
        queue = expand_multi_perfume_jobs({'jobs': [parent]}, cfg)
        scope = effective_production(queue, cfg)
        perfume = parent_id + '--perfume-x'
        bag = parent_id + '--bag-y'
        mystery = parent_id + '--mystery-z'
        self.assertEqual(scope['ordinary'], [])
        held = {h['job']: h['reason'] for h in scope['held']}
        self.assertEqual(held, dict.fromkeys((perfume, bag, mystery), 'product_type_unresolved'))
        self.assertTrue(any(n['reason'] == 'product_type_unresolved' for n in scope['notices']))


if __name__ == '__main__':
    unittest.main()

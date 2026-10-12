import copy
import json
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
from read_schedule import expand_multi_perfume_jobs, fingerprint
from folder_names import resolve_route, perfume_folder_name
from desktop_delivery import source_matches


class MultiPerfumeTests(unittest.TestCase):
    def setUp(self):
        raw = {'Product / Topic': 'Perfume A and Perfume B', 'Notes': 'Original source'}
        self.parent = {'id': '2026-10-05-midday', 'date': '2026-10-05', 'slot': 'midday',
                       'product': raw['Product / Topic'], 'source_row': 5, 'source': raw,
                       'brief_revision': fingerprint(raw), 'issues': [], 'drive_route': {'id': 'old'}}
        self.queue = {'jobs': [self.parent]}
        self.cfg = {'multi_perfume_selections': {self.parent['id']: {
            'source_revision': self.parent['brief_revision'],
            'products': [{'slug': 'perfume-a', 'product': 'Perfume A'},
                         {'slug': 'perfume-b', 'product': 'Perfume B'}]}},
            'folder_policy': {'per_perfume': True}}

    def expand(self, queue=None, cfg=None):
        return expand_multi_perfume_jobs(queue or self.queue, cfg or self.cfg)

    def test_source_immutable_children_normal_and_expansion_idempotent(self):
        before = copy.deepcopy(self.queue)
        other = copy.deepcopy(self.parent)
        other.update(id='2026-10-05-evening', slot='evening', source_row=6)
        self.queue['jobs'].append(other)
        first = self.expand()
        self.assertEqual(self.queue['jobs'][0], before['jobs'][0])
        self.assertEqual(first, self.expand(first))
        self.assertEqual(first['jobs'][-1], other)
        self.assertEqual([j['id'] for j in first['jobs'][:2]],
                         ['2026-10-05-midday--perfume-a', '2026-10-05-midday--perfume-b'])
        for child in first['jobs'][:2]:
            self.assertEqual(child['source'], self.parent['source'])
            self.assertEqual(child['slot'], 'midday')
            self.assertEqual(child['parent_source_revision'], self.parent['brief_revision'])
        first['jobs'][0]['source']['Notes'] = 'Mutated child'
        self.assertEqual(first['jobs'][1]['source']['Notes'], 'Original source')
        self.assertFalse(first['groups'][0]['deliverable'])

    def test_sibling_selection_edits_do_not_invalidate_other_child(self):
        before = self.expand()
        self.cfg['multi_perfume_selections'][self.parent['id']]['products'][1]['product'] = 'Corrected B'
        after = self.expand(before)
        self.assertEqual(before['jobs'][0]['brief_revision'], after['jobs'][0]['brief_revision'])
        self.assertNotEqual(before['jobs'][1]['brief_revision'], after['jobs'][1]['brief_revision'])

    def test_changed_raw_source_holds_selection_and_removed_mapping_does_not_revive_parent(self):
        prior = self.expand()
        self.parent['source']['Notes'] = 'Edited'
        self.parent['brief_revision'] = fingerprint(self.parent['source'])
        changed = self.expand()
        self.assertEqual(changed['jobs'], [])
        self.assertEqual(changed['groups'][0]['reason'], 'source_changed_reselect_products')
        removed = expand_multi_perfume_jobs(prior, {})
        self.assertEqual(removed['jobs'], [])
        self.assertEqual(removed['groups'][0]['reason'], 'selection_removed')
        self.assertEqual(removed, expand_multi_perfume_jobs(removed, {}))

    def test_invalid_selection_holds_entire_group(self):
        for products in ([{'slug': '../bad', 'product': 'A'}, {'slug': 'b', 'product': 'B'}],
                         [{'slug': 'a', 'product': 'A'}, {'slug': 'a', 'product': 'B'}],
                         [{'slug': 'a', 'product': 'A'}, {'slug': 'b', 'product': ' a '}],
                         [{'slug': 'a', 'product': 'A  B'}, {'slug': 'b', 'product': 'A B'}],
                         [{'slug': 'a', 'product': ''}, {'slug': 'b', 'product': 'B'}]):
            with self.subTest(products=products):
                self.cfg['multi_perfume_selections'][self.parent['id']]['products'] = products
                result = self.expand()
                self.assertEqual(result['jobs'], [])
                self.assertEqual(result['groups'][0]['status'], 'held')

    def test_children_never_use_parent_or_day_routes(self):
        self.cfg['folder_routes'] = {self.parent['id']: {'level': 'perfume', 'id': 'parent'},
                                    self.parent['date']: {'level': 'day', 'id': 'day'}}
        children = self.expand()['jobs']
        names = set()
        for child in children:
            self.assertIsNone(child['drive_route'])
            self.assertIsNone(resolve_route(self.cfg['folder_routes'], child, self.cfg))
            self.assertIsNone(resolve_route(self.cfg['folder_routes'], child, {}))
            names.add(perfume_folder_name(child, child['product']))
        self.assertEqual(len(names), 2)
        self.assertTrue(all(n.startswith('02 - Midday - ') for n in names))

    def test_live_child_match_and_no_reconciliation_bypass(self):
        child = self.expand()['jobs'][0]
        child['review_signature'] = 'signature'
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / 'data/state').mkdir(parents=True)
            store = SimpleNamespace(root=root)
            self.assertTrue(source_matches(store, child, self.expand()['jobs'][0]))
            self.assertFalse(source_matches(store, child, {}))
            self.assertFalse(source_matches(store, child, self.parent))
            (root / 'data/state/delivery-source-reconciliations.json').write_text(json.dumps([
                {'job': child['id'], 'old_revision': child['brief_revision'], 'live_revision': 'changed',
                 'signature': 'signature', 'basis': 'Historical parent override'}]))
            self.assertFalse(source_matches(store, child, {'brief_revision': 'changed'}))

    def test_store_expands_and_exposes_held_groups_without_writing_queue(self):
        from dashboard import Store
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / 'config').mkdir()
            (root / 'data').mkdir()
            path = root / 'data/queue.json'
            path.write_text(json.dumps(self.queue))
            (root / 'config/workflow.json').write_text(json.dumps(self.cfg))
            store = Store(root)
            self.assertEqual(store.inputs()[0], self.expand())
            self.assertEqual(json.loads(path.read_text()), self.queue)
            self.cfg['multi_perfume_selections'][self.parent['id']]['source_revision'] = 'stale'
            (root / 'config/workflow.json').write_text(json.dumps(self.cfg))
            state = store.state()
            self.assertEqual(state['jobs'], [])
            self.assertEqual(state['groups'][0]['status'], 'held')


if __name__ == '__main__':
    unittest.main()

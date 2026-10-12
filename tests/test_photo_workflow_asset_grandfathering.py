"""Mixed five-photo sets keep historical delivery names during decoration."""
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from PIL import Image
from dashboard import Store
from desktop_delivery import readable_filename
import desktop_delivery as desktop
from drive_delivery import asset_slot
from photo_set import ALL_ITEMS_WORKFLOW, FIFTH_ASSET_ROLES, workflow_fields


class PhotoWorkflowAssetGrandfatheringTests(unittest.TestCase):
    def test_enrolled_job_does_not_relabel_historical_assets(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            for directory in ('data/state/reviews', 'config', 'outputs'):
                (root / directory).mkdir(parents=True)
            job = {'id': '2026-10-12-midday', 'date': '2026-10-12',
                   'slot': 'midday', 'brief_revision': 'source', 'source': {},
                   'product': 'Bag', 'product_type': 'handbag'}
            fields = workflow_fields({'photo_workflow_revision': ALL_ITEMS_WORKFLOW})
            assets = [
                {'role': 'studio_alt', 'product_type': 'handbag'},
                {'role': 'studio_fifth', 'product_type': 'handbag', **fields},
                {'role': 'video', 'product_type': 'handbag', **fields},
                {'role': 'notes', 'product_type': 'perfume', **fields},
                # A legacy perfume's explicit sequential naming remains intact.
                {'role': 'studio_alt', 'product_type': 'perfume',
                 'delivery_naming_revision': 'five-photos-r1'},
                {'role': 'detail', 'product_type': 'handbag'},
                {'role': 'extra', 'product_type': 'handbag'},
                {'role': 'video', 'product_type': 'handbag'},
                {'role': 'notes', 'product_type': 'perfume'},
                {'role': 'hero', 'product_type': 'handbag'},
            ]
            for index, asset in enumerate(assets):
                asset.update(id=str(index), path=f'outputs/{index}.png',
                             export_profile='square', stage='draft')
                Image.new('RGB', (40, 40)).save(root / asset['path'])
            review = root / 'data/state/reviews' / (job['id'] + '.json')
            bag_assets = [asset for asset in assets if asset['product_type'] == 'handbag']
            perfume_assets = [asset for asset in assets if asset['product_type'] == 'perfume']
            review.write_text(json.dumps({'assets': bag_assets, **fields}))
            original = review.read_bytes()
            perfume_job = {**job, 'id': '2026-10-12-morning', 'slot': 'morning',
                           'product': 'Perfume', 'product_type': 'perfume'}
            (review.parent / (perfume_job['id'] + '.json')).write_text(
                json.dumps({'assets': perfume_assets, **fields}))
            (root / 'data/queue.json').write_text(json.dumps({'jobs': [job, perfume_job]}))
            original_queue = (root / 'data/queue.json').read_bytes()
            (root / 'config/workflow.json').write_text(json.dumps(
                {'desktop_delivery': {'readable_filenames': True}}))
            store = Store(root)
            jobs = store.state()['jobs']
            decorated = next(item for item in jobs if item['id'] == job['id'])
            self.assertEqual(tuple(role for role in decorated['required_roles']
                                   if role != 'video'), FIFTH_ASSET_ROLES)
            by_id = {asset['asset_id']: asset for item in jobs for asset in item['assets']}
            self.assertNotIn('photo_workflow_revision', by_id['0'])
            self.assertNotIn('delivery_naming_revision', by_id['0'])
            self.assertTrue(readable_filename(by_id['0'], '.png').startswith('03b-'))
            for index, prefix in [(1, '05-'), (2, '07-'), (3, '06-')]:
                self.assertEqual(workflow_fields(by_id[str(index)]), fields)
                self.assertTrue(readable_filename(by_id[str(index)], '.png').startswith(prefix))
            self.assertNotIn('photo_workflow_revision', by_id['4'])
            self.assertTrue(readable_filename(by_id['4'], '.png').startswith('04-studio-with-box'))
            for index, prefix in [(5, '02-product-studio'), (6, '03-product-photo'),
                                  (7, '06-video'), (8, '04-scent-list'),
                                  (9, '01-context')]:
                self.assertNotIn('photo_workflow_revision', by_id[str(index)])
                self.assertTrue(readable_filename(by_id[str(index)], '.png').startswith(prefix))
            self.assertEqual(decorated['evidence']['assets'], bag_assets)
            self.assertEqual(review.read_bytes(), original)
            self.assertEqual((root / 'data/queue.json').read_bytes(), original_queue)
            # Exercise the actual prior-receipt path: no rename or transfer.
            old = by_id['0']
            destination = root / 'delivered'
            destination.mkdir()
            name = readable_filename(assets[0], '.png')
            content = (root / old['path']).read_bytes()
            (destination / name).write_bytes(content)
            receipt = {'job': job['id'], 'parent_id': 'product-folder',
                       'destination_name': name, 'remote_id': 'original-file',
                       'sha256': old['file']['sha256']}
            with store.connect() as connection:
                desktop.init(connection)
                connection.execute('INSERT INTO desktop_transfers VALUES(?,?,?,?,?,?,?,?)',
                                   ('old', job['id'], asset_slot(old), receipt['sha256'],
                                    'historical-signature', 'cloud_verified',
                                    json.dumps(receipt), 'historical-time'))
                connection.execute('INSERT INTO desktop_slots VALUES(?,?,?)',
                                   (job['id'], asset_slot(old), 'old'))
            with patch.object(desktop, 'drive_id', return_value='original-file'):
                self.assertIsNone(desktop.plan_file(
                    store, {**decorated, 'route': {'id': 'product-folder'}}, old, destination))
            self.assertEqual((destination / name).read_bytes(), content)
            with store.connect() as connection:
                receipts = connection.execute('SELECT body FROM desktop_transfers').fetchall()
                self.assertEqual([json.loads(row[0]) for row in receipts], [receipt])


if __name__ == '__main__':
    unittest.main()

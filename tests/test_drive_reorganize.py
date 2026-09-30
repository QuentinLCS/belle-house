import json
from test_drive_delivery import ReplacementTests
import drive_delivery as delivery
import drive_reorganize as moves

class RelocationTests(ReplacementTests):
    def test_observed_move_requires_exact_file_and_records_without_write(self):
        self.delivered_hero()
        route={'id':'perfume','parent_id':'day','level':'perfume','product_name':'Dior Test','name':'01 - Morning - Dior Test - 28-09-2026'}
        path=self.root/'data/state/folder-routes.json'
        data=json.loads(path.read_text());data['routes'][self.job['id']]=route;path.write_text(json.dumps(data))
        self.evidence['chain'].append({'id':'perfume','title':route['name'],'parent_ids':['day'],'mime_type':'application/vnd.google-apps.folder'})
        self.evidence.update(listing_parent_id='perfume',files=[],file_checked_at=delivery.stamp())
        after={**self.remote,'parent_ids':['perfume']}
        with self.assertRaisesRegex(ValueError,'differs'):
            moves.reserve(self.store,self.original_token,self.evidence,{**after,'size':1},'User request')
        result=moves.reserve(self.store,self.original_token,self.evidence,after,'User request')
        self.assertEqual(result['origin'],'observed_existing_move')
        self.assertNotIn('tool',result)
    def test_move_preserves_identity_and_blocks_uncertain_retry(self):
        self.delivered_hero()
        route={'id':'perfume','parent_id':'day','level':'perfume','product_name':'Dior Test','name':'01 - Morning - Dior Test - 28-09-2026'}
        path=self.root/'data/state/folder-routes.json'
        data=json.loads(path.read_text());data['routes'][self.job['id']]=route;path.write_text(json.dumps(data))
        self.evidence['chain'].append({'id':'perfume','title':route['name'],'parent_ids':['day'],'mime_type':'application/vnd.google-apps.folder'})
        self.evidence.update(listing_parent_id='perfume',files=[],file_checked_at=delivery.stamp())
        command=moves.reserve(self.store,self.original_token,self.evidence,self.remote,'User requested perfume folders')
        self.assertEqual(command['arguments']['fileId'],'existing')
        self.assertEqual(command['arguments']['removeParents'],'day')
        with self.assertRaisesRegex(ValueError,'already reserved'):
            moves.reserve(self.store,self.original_token,self.evidence,self.remote,'User requested perfume folders')
        with self.assertRaisesRegex(ValueError,'mismatch'):
            moves.verify(self.store,command['move_id'],self.remote)
        moves.verify(self.store,command['move_id'],{**self.remote,'parent_ids':['perfume']})
        j=delivery.get_job(self.store,self.job['id'])
        with self.store.connect() as c:
            a=next(a for a in delivery.delivery_files(j) if a['role']=='hero')
            receipt=delivery.verified_transfer(c,j,a)
            self.assertEqual(receipt['remote_id'],'existing')
            self.assertEqual(len(receipt['relocations']),1)
        self.assertEqual(moves.reserve(self.store,self.original_token,self.evidence,self.remote,'User request')['status'],'verified')
        self.revise()
        after={**self.remote,'parent_ids':['perfume']}
        self.evidence.update(files=[after],file_metadata={'existing':{'checked_at':delivery.stamp(),'metadata':after}})
        replacement=delivery.reserve_next(self.store,self.job['id'],self.evidence)
        self.assertEqual(replacement['tool'],'google_drive_update_file')
        self.assertEqual(replacement['arguments']['fileId'],'existing')
        self.assertNotIn('addParents',replacement['arguments'])

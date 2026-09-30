import copy
import json
from pathlib import Path
import sqlite3
import sys
import tempfile
import unittest
from unittest.mock import patch
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import bottle_library as bl
import scent_categories as sc
from test_scent_categories import CatalogTests


class BottleTests(CatalogTests):
    def test_bottle_without_categories_still_ready(self):
        p=copy.deepcopy(self.product);p['categories']={}
        self.assertEqual(bl.inventory({'products':[p]},self.cfg,self.root)[0],[p])
        self.assertEqual(sc.inventory({'products':[p]},self.cfg,self.root)[0],[])

    def test_aliases_do_not_duplicate_exact_presentation(self):
        a=copy.deepcopy(self.product);b=copy.deepcopy(a);b['id']='other'
        with self.assertRaises(ValueError):bl.inventory({'products':[a,b]},self.cfg,self.root)
        b['size']='50 ml'
        self.assertEqual(len(bl.inventory({'products':[a,b]},self.cfg,self.root)[0]),2)

    def test_collection_reuse_is_not_a_missing_bottle(self):
        folder=self.root/'data/state/reviews';folder.mkdir(parents=True,exist_ok=True)
        (folder/'collection.json').write_text(json.dumps({'collection_reuse':{'kind':'five-elements'},'assets':[{'role':'collection-metal','production_candidate':True}]}))
        self.assertEqual(bl.coverage({'products':[]},self.root),[])

    def test_flat_filename_includes_presentation(self):
        p={**self.product,'brand':'Example Brand','size':'100 ml'}
        self.assertEqual(bl.filename(p),'Example Brand - Example perfume - Eau de parfum - 100 ml.png')
        self.assertNotIn('/',bl.filename(p))

    def test_missing_produced_job_reported(self):
        directory=self.root/'data/state/reviews';directory.mkdir(parents=True)
        (directory/'job.json').write_text(json.dumps({'product_name':'A','assets':[{'production_candidate':True}]}))
        self.assertEqual(bl.coverage({'products':[]},self.root)[0]['job'],'job')
        self.assertEqual(bl.coverage({'products':[{'production_jobs':['job']}]},self.root),[])

    def test_original_changes_invalidate_cutout(self):
        p=copy.deepcopy(self.product);p['cutout']['source_assets']=[{'path':'assets/bottle.png','sha256':'wrong'}]
        with self.assertRaises(ValueError):sc.bottle_ready(p,self.cfg,self.root)

    def test_full_schedule_checks_each_product_even_in_shared_future_job(self):
        directory=self.root/'data/state';directory.mkdir(parents=True,exist_ok=True)
        (directory/'full-perfumes-schedule-intake.json').write_text(json.dumps({'products':[
            {'intake_key':'a','resolved_product_id':'a','name':'A'},
            {'intake_key':'b','resolved_product_id':'b','name':'B'}],
            'unresolved_source_entries':[]}))
        catalog={'products':[{'id':'a','production_jobs':['future-shared-row']}]}
        missing=bl.coverage(catalog,self.root)
        self.assertEqual([x['job'] for x in missing],['intake:b'])
        catalog['products'].append({'id':'b','production_jobs':['future-shared-row']})
        self.assertEqual(bl.coverage(catalog,self.root),[])

    def test_week_plan_idempotence(self):
        existing={'week':'2026-10-12','status':'planned','id':'saved'}
        with patch.object(sc,'load',return_value=({'enabled':True},{},{'plans':[existing]})):
            self.assertEqual(sc.create_plan('2026-10-16',self.root),existing)

class InventoryTests(unittest.TestCase):
    def test_unknown_file_and_changed_current_revision_are_distinct(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);folder=root/'drive';folder.mkdir();path=folder/'known.png';path.write_bytes(b'old')
            db=root/'test.db'
            class Store:
                def __init__(self):self.root=root
                def connect(self):
                    c=sqlite3.connect(db);c.row_factory=sqlite3.Row;return c
            store=Store()
            with store.connect() as c:
                c.executescript('CREATE TABLE desktop_slots(transfer_id TEXT,slot TEXT); CREATE TABLE desktop_transfers(id TEXT,body TEXT);')
                c.execute('INSERT INTO desktop_slots VALUES(?,?)',('one','library:bottle'))
                c.execute('INSERT INTO desktop_transfers VALUES(?,?)',('one',json.dumps({'destination':str(path),'sha256':sc.sha(path),'remote_id':'id-one','job':'cutout:p'})))
            catalog={'products':[{'id':'p','cutout':{'sha256':'new'}}]}
            with patch('desktop_delivery.drive_id',return_value='id-one'):
                report=bl.drive_inventory(store,{},(folder,'folder'),catalog,persist=False)
                self.assertEqual(report['files'][0]['status'],'awaiting_current_revision');self.assertFalse(report['issues'])
                (folder/'renamed.png').write_bytes(b'old')
                report=bl.drive_inventory(store,{},(folder,'folder'),catalog,persist=False)
                self.assertEqual(len(report['issues']),1)

    def test_sizes_do_not_fill_two_slots(self):
        products=[{'id':str(i),'name':'same' if i<2 else str(i),'brand':'Brand','subtitle':'EDP','size':str(i),'categories':{'sweet':{}}} for i in range(8)]
        cfg={'min_products':8,'target_products':8,'max_products':8,'categories':{'sweet':{}}}
        self.assertIsNone(sc.select(products,[],cfg,'seed'))

if __name__=='__main__':unittest.main()

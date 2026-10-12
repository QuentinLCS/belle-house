import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
import desktop_folder_provision as fp
from folder_names import folder_names,perfume_folder_name
from datetime import date

class FolderProvisionTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory(); self.addCleanup(self.tmp.cleanup)
        self.root=Path(self.tmp.name); self.mount=self.root/'mount';self.mount.mkdir()
        self.source=self.root/'source.xlsm';self.source.write_bytes(b'read only workbook')
        self.job={'id':'2026-10-05-morning','date':'2026-10-05','slot':'morning','brief_revision':'brief'}
        (self.root/'data/state/reviews').mkdir(parents=True)
        (self.root/'data/queue.json').write_text(json.dumps({'jobs':[self.job]}))
        (self.root/'data/state/reviews/2026-10-05-morning.json').write_text(json.dumps({'product_name':'New Product'}))
        self.chain=[{'name':n,'id':str(i)} for i,n in enumerate(folder_names(date(2026,10,5)))]
        self.ids={};here=self.mount
        for c in self.chain:
            here=here/c['name'];here.mkdir();self.ids[str(here)]=c['id']
        self.entry={'job':self.job['id'],'brief_revision':'brief','product_name':'New Product','folder_name':perfume_folder_name(self.job,'New Product'),'parent_chain':self.chain}
        self.target=here/self.entry['folder_name']
        import desktop_delivery as d
        self.request={'revision':'desktop-folder-provision-r1','basis':'User replacement','source_file_id':'source','source_sha256':d.sha(self.source),'jobs':[self.entry]}
        self.cfg={'automatic_upload_enabled':True,'source_file_id':'source','desktop_delivery':{'enabled':True,'verified_chains':{'old':self.chain+[{'id':'old','name':'Old Product'}]}}}
        self.p=patch('desktop_delivery.config_paths',return_value=(self.mount,self.source));self.p.start();self.addCleanup(self.p.stop)
    def reader(self,p):
        if str(p) in self.ids:return self.ids[str(p)]
        if p==self.target and p.exists():return 'new-id'
        raise OSError('not synced')
    def run_request(self,**kwargs):return fp.provision(self.root,self.cfg,self.request,id_reader=self.reader,**kwargs)
    def test_dry_run_create_and_idempotent_retry(self):
        self.assertEqual(self.run_request(dry_run=True)['status'],'validated');self.assertFalse(self.target.exists())
        result=self.run_request();self.assertEqual(result['jobs'][self.job['id']]['id'],'new-id')
        self.assertEqual(self.run_request()['jobs'],result['jobs']);self.assertEqual(self.source.read_bytes(),b'read only workbook')
    def test_stale_source_product_parent_and_collision_fail_before_creation(self):
        self.request['source_sha256']='bad'
        with self.assertRaises(ValueError):self.run_request()
        import desktop_delivery as d
        self.request['source_sha256']=d.sha(self.source)
        self.entry['product_name']='Wrong'
        with self.assertRaises(ValueError):self.run_request()
        self.entry['product_name']='New Product';self.ids[next(iter(self.ids))]='wrong'
        with self.assertRaises(ValueError):self.run_request()
        self.assertFalse(self.target.exists())
        self.ids[next(iter(self.ids))]='0';self.target.mkdir()
        with self.assertRaisesRegex(ValueError,'collision'):self.run_request()
    def test_disappeared_bound_folder_blocks_retry(self):
        self.run_request();self.target.rmdir()
        with self.assertRaisesRegex(ValueError,'disappeared'):
            self.run_request()
        self.assertFalse(self.target.exists())
    def test_bound_identity_unavailable_clears_route_and_rejects_replacement(self):
        self.run_request()
        def missing(p):
            if p==self.target:raise OSError('temporarily unavailable')
            return self.reader(p)
        result=fp.provision(self.root,self.cfg,self.request,id_reader=missing)
        item=result['jobs'][self.job['id']]
        self.assertEqual(item['previously_bound_id'],'new-id')
        for key in ('id','route','verified_chain'):self.assertNotIn(key,item)
        def replaced(p):return 'different-id' if p==self.target else self.reader(p)
        with self.assertRaisesRegex(ValueError,'identity changed'):
            fp.provision(self.root,self.cfg,self.request,id_reader=replaced)
        self.assertEqual(self.run_request()['jobs'][self.job['id']]['id'],'new-id')
    def test_unknown_drive_id_stays_pending(self):
        def reader(p):
            if p==self.target:raise OSError('pending')
            return self.reader(p)
        result=fp.provision(self.root,self.cfg,self.request,id_reader=reader)
        self.assertEqual(result['jobs'][self.job['id']]['status'],'awaiting_drive_identity')
        self.assertNotIn('route',result['jobs'][self.job['id']])

if __name__=='__main__':unittest.main()

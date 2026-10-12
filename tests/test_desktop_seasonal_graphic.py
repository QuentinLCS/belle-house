import copy
import importlib.util
import json
import sqlite3
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from datetime import datetime,timezone,timedelta
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
import desktop_seasonal_graphic as seasonal
import desktop_delivery as desktop
from tests.test_desktop_delivery import Store

class SeasonalTests(unittest.TestCase):
    def test_pins_reject_escape_symlink_and_changed_bytes(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);p=root/'input.json';p.write_text('{"scope":"fixture"}');pin=seasonal.pin(root,p)
            self.assertEqual(seasonal.read_pin(root,pin),{'scope':'fixture'})
            for name in ('/input.json','../input.json','./input.json'):
                with self.subTest(name=name),self.assertRaises(ValueError):seasonal.bytes_at(root,{**pin,'path':name})
            (root/'linked').symlink_to(root,target_is_directory=True)
            with self.assertRaises(OSError):seasonal.bytes_at(root,{**pin,'path':'linked/input.json'})
            p.write_text('{}')
            with self.assertRaises(ValueError):seasonal.read_pin(root,pin)

    def test_exact_signature_timing_never_uses_calendar(self):
        job={'id':seasonal.JOB,'review_signature':'s','date':'2026-10-16','source':{'Post Time':'7:30 PM'}}
        grant={'id':'fixture','basis':'Explicit source scope','jobs':[seasonal.JOB],'scope':'exact_signatures','signatures':{seasonal.JOB:'s'},'expires_at':(datetime.now(timezone.utc)+timedelta(hours=1)).isoformat()}
        cfg={'desktop_delivery':{'immediate_exceptions':[grant]}}
        with patch('delivery_schedule.eligibility',side_effect=AssertionError('No calendar mutation')):
            seasonal.timing(job,cfg)
            for mutate in (lambda g:g.update(scope='all_revisions'),lambda g:g.update(signatures={seasonal.JOB:'old'}),lambda g:g.update(expires_at='2026-10-17T00:00:00+00:00')):
                c=copy.deepcopy(cfg);mutate(c['desktop_delivery']['immediate_exceptions'][0])
                with self.subTest(mutate=mutate),self.assertRaises(ValueError):seasonal.timing(job,c)
            with self.assertRaises(ValueError):seasonal.timing(job,{'desktop_delivery':{'immediate_exceptions':[grant,grant]}})

    def test_source_group_and_normal_identity_collision(self):
        root=Path(__file__).resolve().parents[1];q=json.loads((root/'data/queue.json').read_text());g=seasonal.group_for(q)
        self.assertFalse(g['deliverable'])
        for change in (lambda x:x.update(deliverable=True),lambda x:x['source_job'].update(source_row=87),lambda x:x['source_job']['source_assignment'].update(raw_assignment='Simon')):
            bad=copy.deepcopy(q);parent=next(x for x in bad['groups'] if x['id']==seasonal.PARENT);change(parent)
            with self.assertRaises(ValueError):seasonal.group_for(bad)
        bad=copy.deepcopy(q);bad['jobs'].append({'id':seasonal.JOB})
        with self.assertRaises(ValueError):seasonal.group_for(bad)

    def test_scoped_provision_dry_run_keeps_parent_and_disk_unchanged(self):
        import desktop_folder_provision as folders
        root=Path(__file__).resolve().parents[1];q=json.loads((root/'data/queue.json').read_text());cfg=json.loads((root/'config/workflow.json').read_text());request=json.loads((root/'outputs/next-week-20261009/seasonal-combined-r1/seasonal-provision-request-r1.json').read_text())
        with tempfile.TemporaryDirectory() as tmp:
            scratch=Path(tmp);(scratch/'data/state').mkdir(parents=True);(scratch/'data/queue.json').write_text(json.dumps(q));(scratch/'data/state/folder-routes.json').write_bytes((root/'data/state/folder-routes.json').read_bytes())
            mount=scratch/'mount';mount.mkdir();here=mount;ids={}
            for step in request['parent_chain']:
                here=here/step['name'];here.mkdir();ids[str(here)]=step['id']
            before=(scratch/'data/queue.json').read_bytes()
            with patch.object(desktop,'config_paths',return_value=(mount,scratch/'source')),patch.object(seasonal,'live_source',return_value={}):
                r=folders.provision(scratch,cfg,request,dry_run=True,id_reader=lambda p:ids[str(p)])
                self.assertEqual(r['status'],'validated');self.assertFalse((here/seasonal.LEAF).exists());self.assertFalse((scratch/'data/state/folder-provisioning').exists());self.assertEqual((scratch/'data/queue.json').read_bytes(),before)
                bad=copy.deepcopy(request);bad['folder_name']='Unrelated collection'
                with self.assertRaises(ValueError):folders.provision(scratch,cfg,bad,dry_run=True,id_reader=lambda p:ids[str(p)])
                def read_leaf(value):return lambda p:ids.get(str(p),value)
                first=folders.provision(scratch,cfg,request,id_reader=read_leaf('A'))
                self.assertEqual(first['jobs'][seasonal.JOB]['id'],'A')
                missing=folders.provision(scratch,cfg,request,id_reader=read_leaf(None))
                self.assertNotIn('route',missing['jobs'][seasonal.JOB])
                self.assertEqual(missing['jobs'][seasonal.JOB]['previously_bound_id'],'A')
                with self.assertRaisesRegex(ValueError,'Drive ID changed'):folders.provision(scratch,cfg,request,id_reader=read_leaf('B'))

    def staged_desktop(self):
        if 'seasonal_authority' in __import__('inspect').signature(desktop.plan_file).parameters:return desktop
        import os
        path=Path(os.environ.get('BELLE_SEASONAL_STAGED_DESKTOP',''))
        if not path.is_file():self.skipTest('Hook not installed; pre-adoption integration requires explicit staged module path')
        spec=importlib.util.spec_from_file_location('seasonal_staged_desktop',path);module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module);return module

    def test_seasonal_cli_dry_run_refuses_before_run(self):
        import ast
        d=self.staged_desktop();tree=ast.parse(Path(d.__file__).read_text())
        branch=next(n for n in ast.walk(tree) if isinstance(n,ast.If) and ast.unparse(n.test)=="args.command == 'deliver-seasonal'")
        self.assertIsInstance(branch.body[0],ast.If)
        self.assertEqual(ast.unparse(branch.body[0].test),'args.dry_run')
        self.assertIsInstance(branch.body[0].body[0],ast.Raise)

    def test_staged_guards_refuse_unenrolled_seasonal_before_staging(self):
        d=self.staged_desktop()
        with tempfile.TemporaryDirectory() as tmp:
            store=Store(Path(tmp))
            for body in ({'job':seasonal.JOB},{'job':'normal','slot':'seasonal:square'}):
                with self.assertRaisesRegex(ValueError,'inactive'):d.write_file(store,body)
            self.assertFalse((store.root/'data/state/desktop-staging').exists())
            with self.assertRaisesRegex(ValueError,'authority'):d.plan_file(store,{'id':'normal'},{'role':'seasonal'},store.root)

    def test_staged_new_file_authority_is_checked_after_open(self):
        d=self.staged_desktop()
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);store=Store(root)
            with store.connect() as c:d.init(c)
            source=root/'source.png';source.write_bytes(b'approved exact bytes');dest=root/'new.png'
            body={'job':seasonal.JOB,'slot':'seasonal:square','asset_id':seasonal.ASSET,'sha256':d.sha(source),'source':str(source),'destination':str(dest),'destination_name':'new.png','signature':'sig','context':'ctx','parent_id':'parent','remote_id':None,'previous':None,'bytes':source.stat().st_size,'seasonal_graphic':{'fixture':True}}
            with patch.object(seasonal,'guard_write'),patch.object(seasonal,'authorize_write'),patch.object(seasonal,'recheck_before_write'),patch.object(seasonal,'check_authority',side_effect=ValueError('Authority withdrawn after open')) as authority,patch.object(d,'drive_id',return_value='parent'):
                with self.assertRaisesRegex(ValueError,'withdrawn'):d.write_file(store,body)
            authority.assert_called_once();self.assertFalse(dest.exists() and dest.read_bytes())

    def test_actual_frozen_proof_build_is_readonly_and_advisory(self):
        from dashboard import Store as RealStore
        root=Path(__file__).resolve().parents[1];store=RealStore.__new__(RealStore);store.root=root;store.db=root/'data/state/dashboard.sqlite3'
        def connect():
            c=sqlite3.connect('file:'+str(store.db)+'?mode=ro',uri=True);c.row_factory=sqlite3.Row;return c
        store.connect=connect;q,cfg=store.inputs();group=seasonal.group_for(q)
        with tempfile.TemporaryDirectory(dir=root/'outputs',prefix='seasonal-readonly-fixture-') as tmp:
            directory=Path(tmp);chain=seasonal.parent_chain(root,cfg,group)
            destination={'chain':chain+[{'name':seasonal.LEAF,'id':'TEST-FIXTURE-NOT-ENROLLED'}],'route':{'id':'TEST-FIXTURE-NOT-ENROLLED','parent_id':chain[-1]['id'],'level':'scheduled_editorial','source_revision':group['source_job']['brief_revision'],'verified_at':'test-only','verification_basis':'Unit fixture only; not live destination verification'}}
            recipe={'revision':seasonal.REVISION,'group_source':group,'frozen_preview':seasonal.pin(root,root/'outputs/next-week-20261009/seasonal-combined-r1/preview-four-season-r1/frozen-preview.json'),'independent_qa':seasonal.pin(root,root/'data/references/next-week-20261009/independent-qa/seasonal-combined/four-season-upfront-qa-r1.json'),'independent_patch':seasonal.pin(root,root/'data/references/next-week-20261009/independent-qa/seasonal-combined/four-season-visual-qa-patch-r1.json'),'destination':destination,'feedback_digest':seasonal.projection(store)}
            path=directory/'recipe.json';path.write_text(json.dumps(recipe));pin=seasonal.pin(root,path);basis='READ-ONLY TEST FIXTURE ONLY'
            config=copy.deepcopy(cfg);config['desktop_delivery']['scheduled_editorial_graphics']={'revision':seasonal.REVISION,'enabled':True,'basis':basis,'recipes':{seasonal.PARENT:pin}};store.inputs=lambda:(q,config)
            request={'recipe':pin,'signature':seasonal.dd.digest([seasonal.REVISION,pin,destination,basis]),'config_sha256':desktop.sha(root/'config/workflow.json')}
            before=seasonal.projection(store)
            with patch.object(seasonal.dd,'source_cleared',return_value=False):
                with self.assertRaisesRegex(ValueError,'source-use'):seasonal.build(store,request)
            with patch.object(seasonal.dd,'source_cleared',return_value=True):job,asset,_,_=seasonal.build(store,request)
            self.assertEqual(seasonal.projection(store),before);self.assertEqual(job['id'],seasonal.JOB);self.assertEqual(asset['qa']['status'],'needs_review');self.assertFalse(group['deliverable'])
            with self.assertRaises(ValueError):seasonal.build(store,{**request,'accepted':True})

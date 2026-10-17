"""Parent (week/day) provisioning: existing jewelry path plus exact ordinary perfume pins."""
import hashlib
import json
import sys
import tempfile
import unittest
from datetime import date
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
import desktop_folder_provision as fp
import drive_delivery as dd
from folder_names import folder_names


class ParentProvisionTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
        self.root=Path(self.tmp.name);self.mount=self.root/'mount';self.mount.mkdir()
        self.source=self.root/'source.xlsm';self.source.write_bytes(b'read only workbook')
        (self.root/'data/state/reviews').mkdir(parents=True)
        self.names=folder_names(date(2026,10,23))
        self.chain=[{'name':n,'id':'p%d'%i} for i,n in enumerate(self.names[:3])]
        self.ids={};here=self.mount
        for c in self.chain:here=here/c['name'];here.mkdir();self.ids[str(here)]=c['id']
        self.day=here/self.names[3]
        ref=self.root/'assets/products/lime/front.png';ref.parent.mkdir(parents=True);ref.write_bytes(b'bottle')
        self.ref_path='assets/products/lime/front.png'
        self.review={'product_name':'Jo Malone London Lime Basil & Mandarin Cologne','concentration':'Cologne',
                     'size':'100 ml','product_type':'perfume','reference_path':self.ref_path,
                     'bottle_references':{'product':{'name':'Jo Malone London Lime Basil & Mandarin Cologne',
                                                     'concentration':'Cologne','size':'100 ml'},
                                          'presentation_id':'lime-100ml',
                                          'views':[{'id':'front','path':self.ref_path,'object':'bottle',
                                                    'exact_product_match':True,
                                                    'sha256':hashlib.sha256(b'bottle').hexdigest()}]}}
        self.job={'id':'2026-10-23-morning','source_row':110,'date':'2026-10-23','slot':'morning',
                  'product':'Jo Malone Lime Basil & Mandarin Cologne (100 ml)','brief_revision':'brief','source':{'Row':110}}
        self.write()
        import desktop_delivery as d
        self.cfg={'automatic_upload_enabled':True,'source_file_id':'source',
                  'desktop_delivery':{'enabled':True,'verified_chains':{'thu':self.chain+[{'name':'04 - Thursday 22-10-2026','id':'thu'}]}}}
        self.request={'revision':'desktop-parent-folder-provision-r1','basis':'Exact row 110 Friday parent',
                      'source_file_id':'source','source_sha256':d.sha(self.source),'parent_chain':self.chain[:2],
                      'jobs':[self.entry()]}
        for p in (patch('desktop_delivery.config_paths',return_value=(self.mount,self.source)),
                  patch('read_schedule.read_schedule',side_effect=lambda *a,**k:{'jobs':[dict(self.live)]})):
            p.start();self.addCleanup(p.stop)
        self.live=dict(self.job)

    def write(self,jobs=None):
        (self.root/'data/queue.json').write_text(json.dumps({'jobs':jobs or [self.job]}))
        (self.root/f"data/state/reviews/{self.job['id']}.json").write_text(json.dumps(self.review))

    def entry(self):
        return {'job':self.job['id'],'brief_revision':'brief','product_name':self.review['product_name'],
                'product_type':'perfume','product_identity_sha256':dd.digest(fp.perfume_identity(self.review,self.root))}

    def reader(self,p):
        if str(p) in self.ids:return self.ids[str(p)]
        if p==self.day and p.exists():return 'day-id'
        raise OSError('pending')

    def run_request(self,**kw):return fp.provision(self.root,self.cfg,self.request,id_reader=self.reader,**kw)

    def assert_rejected(self,pattern):
        with self.assertRaisesRegex(ValueError,pattern):self.run_request()
        self.assertFalse(self.day.exists())

    def test_ordinary_perfume_creates_only_missing_day_parent(self):
        self.assertEqual(self.run_request(dry_run=True)['status'],'validated_parent_provision');self.assertFalse(self.day.exists())
        result=self.run_request()
        self.assertEqual(result['jobs'][self.job['id']]['parent_chain'],self.chain+[{'name':self.names[3],'id':'day-id'}])
        self.assertEqual(sorted(p.name for p in self.day.parent.iterdir()),[self.names[3]])
        self.assertEqual(list(self.day.iterdir()),[]);self.assertEqual(self.run_request()['jobs'],result['jobs'])

    def test_stale_or_missing_perfume_identity_rejected(self):
        for mutate in (lambda r:r.update(size='50 ml'),
                       lambda r:r['bottle_references']['product'].update(concentration='Eau de Parfum'),
                       lambda r:r['bottle_references']['views'][0].update(exact_product_match='yes'),
                       lambda r:r['bottle_references']['views'][0].update(object='packaging'),
                       lambda r:r['bottle_references']['views'][0].update(sha256='0'*64),
                       lambda r:r.pop('reference_path'),
                       lambda r:r.pop('concentration')):
            saved=json.loads(json.dumps(self.review));mutate(self.review);self.write()
            self.assert_rejected('Perfume|bottle reference|identity')
            self.review=saved;self.write()
        (self.root/self.ref_path).write_bytes(b'other bottle')
        self.assert_rejected('reference missing or changed')

    def test_reference_through_symlinked_ancestor_rejected(self):
        # Same bytes and declared SHA, reached through an ancestor directory symlink.
        with tempfile.TemporaryDirectory() as outside:
            for target in (Path(outside),self.root/'library'):
                target.mkdir(exist_ok=True);(target/'front.png').write_bytes(b'bottle')
                link=self.root/'assets/products/linked';link.symlink_to(target,target_is_directory=True)
                self.review['reference_path']=self.review['bottle_references']['views'][0]['path']='assets/products/linked/front.png'
                with self.assertRaisesRegex(ValueError,'reference missing or changed'):fp.perfume_identity(self.review,self.root)
                link.unlink()
        self.review['reference_path']=self.review['bottle_references']['views'][0]['path']=self.ref_path
        self.assertEqual(fp.perfume_identity(self.review,self.root)['reference']['path'],self.ref_path)

    def test_identity_pin_name_category_and_row_bindings(self):
        self.request['jobs'][0]['product_identity_sha256']='0'*64;self.assert_rejected('identity changed')
        self.request['jobs'][0]=self.entry();self.request['jobs'][0]['product_type']='jewelry';self.assert_rejected('identity changed')
        self.request['jobs'][0]=self.entry();self.request['jobs'][0]['product_name']='Other';self.assert_rejected('identity changed')
        self.request['jobs'][0]=self.entry();self.live['brief_revision']='new';self.assert_rejected('Live row changed')
        self.live=dict(self.job);self.review['product_type']='jewelry';self.write();self.assert_rejected('identity changed')

    def test_perfume_not_ordinary_production_is_held(self):
        with patch('production_scope.classify',return_value=('held',{'reason':'grouped_slot'})):
            self.assert_rejected('ordinary effective production')

    def test_existing_jewelry_parent_validation_unchanged(self):
        identity={'brand':'X'};self.job['product_type']='jewelry';self.live=dict(self.job)
        self.review={'product_name':'X Ring','product_type':'jewelry','jewelry_identity':identity};self.write()
        self.request['jobs'][0]={'job':self.job['id'],'brief_revision':'brief','product_name':'X Ring',
                                 'product_type':'jewelry','product_identity_sha256':dd.digest(identity)}
        with patch('product_types.validate_product_identity') as validate, \
             patch('production_scope.load_effective',side_effect=AssertionError('not used for jewelry')):
            self.assertEqual(self.run_request(dry_run=True)['status'],'validated_parent_provision')
            validate.assert_called_once()
            self.request['jobs'][0]['product_identity_sha256']='0'*64;self.assert_rejected('identity changed')
        self.job.pop('product_type');self.live=dict(self.job);self.write()
        self.request['jobs'][0]['product_identity_sha256']=dd.digest(identity);self.assert_rejected('identity changed')

    def test_unowned_day_collision_and_moved_week_rejected(self):
        self.day.mkdir();self.assert_rejected_existing()
        self.day.rmdir();self.ids[str(self.day.parent)]='wrong';self.assert_rejected('identity changed')

    def assert_rejected_existing(self):
        with self.assertRaisesRegex(ValueError,'Unowned existing parent collision'):self.run_request()


LEGACY_MASTER='a'*64


class LegacyPerfumeIdentityTests(unittest.TestCase):
    """Legacy string-product intake shape: accepted only through the exact allowlisted r2 succession."""
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
        self.root=Path(self.tmp.name).resolve();self.job='2026-10-20-morning'
        self.ref_path='assets/products/legacy/front.png'
        self.view={'id':'front-r80','path':self.ref_path,'object':'bottle','size':'100 ml',
                   'sha256':hashlib.sha256(b'bottle').hexdigest(),
                   'exact_product_match':{'official_product_id':1,'official_variant_id':2,'variant_title':'100ml'}}
        refs={'product':'Eden Sparkling Lychee | 39100ml','views':[self.view],'missing_views':[]}
        intake={'job':self.job,'product_name':'KAYALI Eden Sparkling Lychee | 39','concentration':'Eau de Parfum',
                'size':'100 ml','reference_path':self.ref_path,'bottle_references':refs}
        self.intake_pin=self.put('outputs/intake/legacy-intake-r2.json',json.dumps(intake).encode())
        self.proof_pin=self.put('data/state/source-successions/legacy-r2.json',b'{"revision":"schedule-source-succession-r2"}')
        self.put(self.ref_path,b'bottle')
        self.put('data/queue.json',json.dumps({'jobs':[{'id':self.job}]}).encode())
        self.put('config/workflow.json',b'{}')
        self.review={'product_name':intake['product_name'],'concentration':'Eau de Parfum','size':'100 ml',
                     'product_type':'perfume','reference_path':self.ref_path,
                     'bottle_references':json.loads(json.dumps(refs)),'source_binding':{'job':self.job},
                     'current_schedule_successions':{LEGACY_MASTER:dict(self.proof_pin)}}
        spec={'job':self.job,'request_id':'img-legacy','contract_path':'outputs/legacy/scene-contracts/contract.json',
              'product_intake':dict(self.intake_pin),'product_input_sha256':self.view['sha256']}
        import image_request,schedule_source_succession as s
        self.verify_r2=patch.object(s,'verify_r2',return_value=({},self.proof_pin,'advisory')).start()
        self.chain=patch.object(image_request,'verify_chain',return_value={'contract':{}}).start()
        patch.dict(s.R2_GENERATIONS,{LEGACY_MASTER:spec}).start();self.addCleanup(patch.stopall)

    def put(self,rel,data):
        p=self.root/rel;p.parent.mkdir(parents=True,exist_ok=True);p.write_bytes(data)
        return {'path':rel,'sha256':hashlib.sha256(data).hexdigest()}

    def rejects(self,pattern='legacy identity proof rejected'):
        with self.assertRaisesRegex(ValueError,pattern):fp.perfume_identity(self.review,self.root)

    def test_verified_legacy_pin_returns_bound_identity(self):
        identity=fp.perfume_identity(self.review,self.root)
        self.assertEqual(identity['reference'],{'id':'front-r80','path':self.ref_path,'sha256':self.view['sha256']})
        self.assertEqual(identity['identity_proof'],{'revision':'schedule-source-succession-r2','job':self.job,
            'master_sha256':LEGACY_MASTER,'succession_proof':self.proof_pin,'product_intake':self.intake_pin})
        self.verify_r2.assert_called_once()
        store,j,cfg,chain=self.verify_r2.call_args.args
        self.assertEqual((store.root,j['id'],j['evidence']),(self.root,self.job,self.review))
        self.assertEqual(self.chain.call_args.kwargs['expected_master_sha256'],LEGACY_MASTER)
        self.assertEqual(self.chain.call_args.args[0],Path('outputs/legacy/scene-contracts/requests/img-legacy/binding.json'))

    def test_failed_full_succession_verification_rejected(self):
        self.verify_r2.side_effect=ValueError('Schedule source succession: proof bytes changed');self.rejects('proof bytes changed')
        self.verify_r2.side_effect=None;self.chain.side_effect=ValueError('Master bytes differ');self.rejects('Master bytes differ')

    def test_arbitrary_or_unenrolled_legacy_refs_rejected(self):
        for mutate in (lambda r:r.pop('current_schedule_successions'),
                       lambda r:r['current_schedule_successions'].update({'b'*64:dict(self.proof_pin)}),
                       lambda r:r.update(current_schedule_successions={'b'*64:dict(self.proof_pin)}),
                       lambda r:r.update(source_binding={'job':'2026-10-21-morning'}),
                       lambda r:r.pop('source_binding')):
            saved=json.loads(json.dumps(self.review));mutate(self.review);self.rejects();self.review=saved
        self.verify_r2.assert_not_called()

    def test_missing_tampered_or_symlinked_proof_and_intake_rejected(self):
        proof=self.root/self.proof_pin['path'];intake=self.root/self.intake_pin['path']
        for target,data in ((proof,b'{"tampered":1}'),(intake,b'{}')):
            original=target.read_bytes();target.write_bytes(data);self.rejects('changed');target.write_bytes(original)
        original=proof.read_bytes();proof.unlink();self.rejects('missing');proof.write_bytes(original)
        with tempfile.TemporaryDirectory() as outside:
            for target in (intake,proof):
                original=target.read_bytes();moved=Path(outside)/target.name;moved.write_bytes(original)
                target.unlink();target.symlink_to(moved);self.rejects('symlinked');target.unlink();target.write_bytes(original)
            # Same bytes reached through an in-root ancestor directory symlink.
            real=self.root/'outputs/real-intake';(self.root/'outputs/intake').rename(real)
            (self.root/'outputs/intake').symlink_to(real,target_is_directory=True);self.rejects('symlinked')
        self.verify_r2.assert_not_called()

    def test_selected_view_must_be_exact_pinned_model_input(self):
        view=lambda r:r['bottle_references']['views'][0]
        for mutate in (lambda r:view(r)['exact_product_match'].update(official_variant_id=3),
                       lambda r:view(r).update(exact_product_match={}),
                       lambda r:view(r).update(exact_product_match=True),
                       lambda r:view(r).update(object='packaging'),
                       lambda r:view(r).update(sha256='0'*64),
                       lambda r:r.update(reference_path='assets/products/legacy/other.png'),
                       lambda r:r['bottle_references']['views'].append(dict(view(r),id='dup'))):
            saved=json.loads(json.dumps(self.review));mutate(self.review);self.rejects();self.review=saved
        (self.root/self.ref_path).write_bytes(b'other bottle');self.rejects('reference missing or changed')

    def test_modern_shape_with_relaxed_legacy_values_rejected(self):
        # A dict product never takes the legacy route, so an official-ID match stays insufficient there.
        self.review['bottle_references']['product']={'name':self.review['product_name'],'concentration':'Eau de Parfum','size':'100 ml'}
        self.rejects('Selected exact bottle reference required');self.verify_r2.assert_not_called()


ROOT=Path(__file__).resolve().parents[1]
LEGACY_JOBS=('2026-10-20-morning','2026-10-20-evening','2026-10-21-morning')
LEGACY_MISSING=[j for j in LEGACY_JOBS if not (ROOT/'data/state/reviews'/(j+'.json')).is_file()]


@unittest.skipIf(LEGACY_MISSING,'Local legacy review fixtures missing: '+', '.join(LEGACY_MISSING))
class CurrentLegacyReviewsReadOnly(unittest.TestCase):
    """Unpatched read-only run against the real pinned reviews; mutations are in memory only."""
    def load(self,job):return json.loads((ROOT/'data/state/reviews'/(job+'.json')).read_text())

    def test_current_reviews_verify_and_mutations_fail(self):
        for job in LEGACY_JOBS:
            with self.subTest(job=job):
                review=self.load(job);before=(ROOT/'data/state/reviews'/(job+'.json')).read_bytes()
                identity=fp.perfume_identity(review,ROOT)
                self.assertEqual(identity['reference']['path'],review['reference_path'])
                self.assertEqual(identity['identity_proof']['job'],job)
                for mutate in (lambda r:r['bottle_references']['views'][0]['exact_product_match'].update(official_variant_id=0),
                               lambda r:r.update(size='50 ml'),
                               lambda r:r.update(reference_path=r['reference_path'].replace('.png','-x.png'))):
                    changed=self.load(job);mutate(changed)
                    with self.assertRaises(ValueError):fp.perfume_identity(changed,ROOT)
                self.assertEqual((ROOT/'data/state/reviews'/(job+'.json')).read_bytes(),before)


if __name__=='__main__':unittest.main()

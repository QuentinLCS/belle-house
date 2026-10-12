"""Opt-in cloud-derived Layout 1 card source: current ordinary transfer, retained attestation, exact in-place target."""
import hashlib,json,os,shutil,sqlite3,sys,tempfile,unittest
from contextlib import closing
from pathlib import Path
from unittest.mock import patch
from PIL import Image
SCRIPTS=Path(__file__).resolve().parents[1]/'scripts'
# Isolated partial checkouts may name an unchanged scripts directory for remaining dependencies; this checkout always wins.
paths=[str(SCRIPTS)]+([os.environ['BELLE_CARD_TEST_DEPENDENCIES']] if os.environ.get('BELLE_CARD_TEST_DEPENDENCIES') else [])
sys.path[:0]=[p for p in paths if p not in sys.path[:len(paths)]]
import cloud_derived_half_card as cdh
import desktop_delivery as desktop
import first_try_delivery as ftd
import first_try_image_exports as fte
assert all(Path(m.__file__).parent==SCRIPTS for m in (cdh,desktop,ftd,fte))
JOB='2026-10-12-evening';PARENT='parent-1';SRC_ID='remote-src';TGT_ID='remote-card'
SIZES={'square':[6,6],'feed':[6,8],'feed-4x5':[8,10],'story':[9,16],'landscape':[16,9],'collage-wide':[16,8],'collage-left':[8,12]}
def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def png(p,size,color):p.parent.mkdir(parents=True,exist_ok=True);Image.new('RGB',size,color).save(p);return p

class Fixture(unittest.TestCase):
    def setUp(self):
        self.root=root=Path(tempfile.mkdtemp()).resolve();self.addCleanup(shutil.rmtree,root)
        (root/'config').mkdir();(root/'config/export-profiles.json').write_text(json.dumps({'profiles':{k:{'size':v} for k,v in SIZES.items()}}))
        self.src=png(root/'downloads/landscape.png',(16,9),(90,40,20));self.dest=root/'drive/folder'
        card=png(self.dest/'06-scent-list-with-extra - Square - 1x1.png',(6,6),(1,2,3))
        (root/'data/state').mkdir(parents=True);self.db=root/'data/state/dashboard.sqlite3'
        with closing(sqlite3.connect(self.db)) as c,c:desktop.init(c)
        self.bodies={'s1':self.body('extra:landscape',self.src,SRC_ID,self.dest/'03-studio - Landscape - 16x9.png',['source defect']),'t1':self.body('notes:square:with-extra',card,TGT_ID,card,['old card defect'])}
        for tid,slot in (('s1','extra:landscape'),('t1','notes:square:with-extra')):self.own(tid,slot,self.bodies[tid])
        lineage=root/'data/state/retained/tombstones.json';lineage.parent.mkdir(parents=True)
        # Original master/request files are intentionally absent; one record even has a null master hash.
        lineage.write_text(json.dumps({'attempts':[{'job':JOB,'role':'extra','request_id':'img-1','status':'completed','master':{'path':str(root/'outputs/gone/master.png'),'sha256':'a'*64},'binding':{'path':str(root/'outputs/gone/binding.json'),'sha256':'b'*64}},
            {'job':JOB,'role':'hero','request_id':'img-2','master_sha256':None,'generation_binding':None}]}))
        self.descriptor={'revision':cdh.REVISION,'job':JOB,'photo_role':'extra','card_design':'square-blur-r1',
            'source':{'path':'downloads/landscape.png','sha256':sha(self.src),'bytes':self.src.stat().st_size,'dimensions':[16,9],'transfer_id':'s1','slot':'extra:landscape','remote_id':SRC_ID,'parent_id':PARENT,'receipt_digest':cdh.receipt_digest(self.bodies['s1']),
                'cloud_readback':{'id':SRC_ID,'sha256':sha(self.src),'bytes':self.src.stat().st_size}},
            'target':{'slot':'notes:square:with-extra','transfer_id':'t1','remote_id':TGT_ID,'parent_id':PARENT,'sha256':sha(card),'bytes':card.stat().st_size,'destination_name':card.name,'receipt_digest':cdh.receipt_digest(self.bodies['t1'])},
            'original_lineage':{'evidence':{'path':'data/state/retained/tombstones.json','sha256':sha(lineage)},'collection':'attempts','request_id':'img-1'},
            'inherited_defects':{'source':['source defect'],'target':['old card defect']},'quality_pass_claimed':False}
        self.pin=self.describe()
    def body(self,slot,path,remote,dest,defects):
        n=Path(path).stat().st_size
        return {'job':JOB,'asset_id':slot,'slot':slot,'sha256':sha(path),'signature':'sig','source':str(path),'destination':str(dest),'destination_name':Path(dest).name,'rename_from':None,'parent_id':PARENT,'remote_id':remote,'previous':None,'bytes':n,'phase':'handed','known_defects':defects,
            'cloud_readback':{'metadata':{'structuredContent':{'id':remote,'name':Path(dest).name,'parent_ids':[PARENT],'size':n}}}}
    def own(self,tid,slot,body,status='cloud_verified'):
        with closing(sqlite3.connect(self.db)) as c,c:
            c.execute('INSERT OR REPLACE INTO desktop_transfers VALUES(?,?,?,?,?,?,?,?)',(tid,JOB,slot,body['sha256'],'sig',status,json.dumps(body),'2026-10-10T00:00:00+00:00'));c.execute('INSERT OR REPLACE INTO desktop_slots VALUES(?,?,?)',(JOB,slot,tid))
    def describe(self,name='descriptor.json',**top):
        d=json.loads(json.dumps(self.descriptor));d.update(top);p=self.root/'evidence'/name;p.parent.mkdir(exist_ok=True);p.write_text(json.dumps(d));return {'path':'evidence/'+name,'sha256':sha(p)}
    def resolve(self,pin=None,job=JOB,role='extra',slot=None):return cdh.resolve(self.root,pin or self.pin,job,role,slot)

class ResolverTests(Fixture):
    def test_valid_source_with_absent_originals_is_truthful_attestation(self):
        before=sha(self.db);r=self.resolve(slot='notes:square:with-extra');self.assertEqual(sha(self.db),before)
        self.assertFalse(r['generation_chain_verified']);self.assertFalse(r['quality_pass_claimed']);self.assertFalse(r['source']['is_original_master'])
        self.assertEqual(r['status'],'cloud_derived_ordinary_source_not_original_master');self.assertEqual(r['source']['path'],str(self.src))
        lin=r['original_lineage'];self.assertEqual(lin['status'],'retained_master_identity_attestation');self.assertFalse(lin['generation_chain_verified'])
        self.assertFalse(Path(lin['refs']['master']['path']).exists());self.assertEqual(lin['refs']['binding']['sha256'],'b'*64)
        self.assertEqual(r['inherited_defects'],['Inherited from cloud-derived ordinary source: source defect','Inherited from replaced card: old card defect'])
        # Studio photo maps to ordinary detail; target is the existing with-role card only.
        self.assertEqual(cdh.target_slot('studio'),'notes:square:with-studio');self.assertEqual(cdh.PHOTO_ROLES['studio'],'detail')
    def test_unavailable_master_identity_is_recorded_not_gated(self):
        self.descriptor.update(photo_role='hero');self.descriptor['original_lineage']['request_id']=None
        lin=cdh.lineage(self.root,self.descriptor['original_lineage'],JOB,'hero')
        self.assertEqual(lin['status'],'retained_record_original_master_identity_unavailable');self.assertIsNone(lin['refs']['master_sha256']);self.assertIsNone(lin['refs']['generation_binding'])
    def test_structured_journal_defects_compare_as_canonical_json(self):
        rec={'kind':'source_scene_advisory','observation':'Construction drift is advisory.','blocking_identity_or_geometry':False}
        self.bodies['s1']['visual_qa_advisory']={'qa':{'known_defects':[rec,'plain defect']}};self.own('s1','extra:landscape',self.bodies['s1'])
        text=cdh.normalize_defects([rec])[0];self.assertEqual(json.loads(text),rec);self.assertEqual(cdh.normalize_defects(['plain defect']),['plain defect'])
        self.descriptor['source']['receipt_digest']=cdh.receipt_digest(self.bodies['s1'])
        self.descriptor['inherited_defects']['source']=['source defect',text,'plain defect']
        self.assertIn('Inherited from cloud-derived ordinary source: '+text,self.resolve(self.describe('structured.json'))['inherited_defects'])
        self.descriptor['inherited_defects']['source']=['source defect','plain defect']
        with self.assertRaisesRegex(ValueError,'omits recorded journal defects'):self.resolve(self.describe('omitted.json'))
    def test_wrong_job_role_design_or_new_target(self):
        for kw in [{'job':'other'},{'role':'hero'},{'slot':'notes:square:with-extra:layout-square-surround-r1'}]:
            with self.assertRaises(ValueError):self.resolve(**kw)
        with self.assertRaisesRegex(ValueError,'design'):self.resolve(self.describe('d.json',card_design='square-surround-r1'))
        with closing(sqlite3.connect(self.db)) as c,c:c.execute("DELETE FROM desktop_slots WHERE slot='notes:square:with-extra'")
        with self.assertRaisesRegex(ValueError,'target slot owner'):self.resolve()
    def test_stale_owner_ids_hash_or_preimage_fail_closed(self):
        cases=[lambda:self.own('t2','notes:square:with-extra',self.bodies['t1']),
            lambda:self.own('t1','notes:square:with-extra',{**self.bodies['t1'],'remote_id':'moved'}),
            lambda:self.own('s1','extra:landscape',{**self.bodies['s1'],'sha256':'f'*64}),
            lambda:self.own('t1','notes:square:with-extra',{**self.bodies['t1'],'known_defects':['edited']}),
            lambda:self.own('t1','notes:square:with-extra',self.bodies['t1'],status='handed_to_drive'),
            lambda:self.own('x9','extra:square',{**self.bodies['s1'],'slot':'extra:square'})]
        for change in cases:
            snapshot=self.db.read_bytes()
            with self.subTest(change=cases.index(change)):
                change()
                with self.assertRaises(ValueError):self.resolve()
            self.db.write_bytes(snapshot)
        self.resolve()
    def test_malformed_evidence_and_source_byte_change(self):
        bad=[{'verified':True},{'quality_pass_claimed':None},{'source':{**self.descriptor['source'],'verified':True}},{'source':{**self.descriptor['source'],'slot':'notes:square'}},
             {'source':{**self.descriptor['source'],'cloud_readback':{'id':SRC_ID,'sha256':'0'*64,'bytes':1}}},{'inherited_defects':{'source':[],'target':['old card defect']}},
             {'original_lineage':{**self.descriptor['original_lineage'],'request_id':'img-404'}}]
        for i,top in enumerate(bad):
            with self.subTest(i=i),self.assertRaises(ValueError):self.resolve(self.describe('bad%d.json'%i,**top))
        with self.assertRaisesRegex(ValueError,'bytes changed'):self.resolve({**self.pin,'sha256':'0'*64})
        png(self.src,(16,9),(0,0,0))
        with self.assertRaisesRegex(ValueError,'bytes changed'):self.resolve()

class ExporterTests(Fixture):
    def spec(self,name,**kw):
        logo=png(self.root/'assets/logo.png',(4,4),(0,0,0));notes=self.root/'assets/notes.json';notes.write_text(json.dumps({'layers':[],'descriptions':{}}))
        for n in ['card_crop_planner.py','export_media.py','compose_image_set.py','scent_card_blur.py','scent_card_surround.py','fixed_card_logo.py','fixed_logo_slots.py','cloud_derived_half_card.py']:(self.root/'scripts').mkdir(exist_ok=True);(self.root/'scripts'/n).write_text('#')
        s={'job':JOB,'role':'extra','product_type':'perfume','card_designs':['square-blur-r1'],'source':{'path':'downloads/landscape.png','sha256':sha(self.src)},'logo':{'path':'assets/logo.png','sha256':sha(logo)},
           'notes_spec':{'path':'assets/notes.json','sha256':sha(notes)},'cloud_derived_half_card':self.pin,'output_dir':'outputs/'+name,'naming':{'square-blur-r1':'card.png'}};s.update(kw)
        p=self.root/'specs'/(name+'.json');p.parent.mkdir(exist_ok=True);p.write_text(json.dumps({k:v for k,v in s.items() if v is not None}));return p
    def run_spec(self,p):
        with patch.object(fte,'ROOT',self.root),patch('production_scope.load_effective',return_value=({'ordinary':[{'id':JOB}]},None)),\
             patch.object(fte,'verify_chain',side_effect=ValueError('original chain verified'))as chain,patch.object(fte,'card',return_value=(Image.new('RGB',(1440,1440)),{'advisory_geometry_issues':[]})):
            try:return fte.run(p),chain
            except ValueError as exc:exc.chain=chain;raise
    def test_derived_branch_never_verifies_chain_while_default_does(self):
        result,chain=self.run_spec(self.spec('derived'));chain.assert_not_called();e=result['exports'][0]
        self.assertNotIn('generation_binding',e);self.assertNotIn('contract',e);self.assertFalse(e['cloud_derived_provenance']['generation_chain_verified'])
        # Publisher consumes the pinned descriptor, never the resolved proof, from this field.
        self.assertEqual(e['cloud_derived_half_card'],self.pin)
        self.assertIn('Inherited from replaced card: old card defect',e['known_defects']);self.assertIn('cloud_derived_half_card.py',result['renderer_dependencies'])
        with self.assertRaisesRegex(ValueError,'original chain verified')as ctx:self.run_spec(self.spec('default',cloud_derived_half_card=None,generation_binding=self.pin,contract=self.pin))
        ctx.exception.chain.assert_called_once()
    def test_only_half_card_without_ordinary_profiles_or_binding(self):
        for i,kw in enumerate([{'profiles':['square']},{'card_designs':['square-surround-r1']},{'card_designs':['square-blur-r1','square-surround-r1']},{'product_type':'handbag'},{'generation_binding':self.pin},{'role':'hero'}]):
            with self.subTest(kw=kw),self.assertRaises(ValueError):self.run_spec(self.spec('bad%d'%i,**kw))
            self.assertFalse((self.root/'outputs'/('bad%d'%i)).exists())

class PublisherTests(Fixture):
    def setUp(self):
        super().setUp();out=png(self.root/'outputs/derived/card.png',(6,6),(9,9,9))
        self.r={'job':JOB,'asset_id':'card-1','slot':'notes:square:with-extra','role':'notes','export_profile':'square','scent_card_design':'square-blur-r1','photo_variant':'extra','source_photo_role':'extra',
            'path':'outputs/derived/card.png','sha256':sha(out),'bytes':out.stat().st_size,'quality_pass_claimed':False,'source':{'path':'downloads/landscape.png','sha256':sha(self.src)},'cloud_derived_half_card':self.pin,
            'known_defects':self.resolve()['inherited_defects']}
        m=self.root/'outputs/first-try.json';m.write_text(json.dumps({'revision':ftd.REVISION,'exports':[self.r]}))
        self.marker={'revision':ftd.REVISION,'manifest':{'path':'outputs/first-try.json','sha256':sha(m)},'authorization':{'path':'x','sha256':'y'}}
        self.j={'id':JOB,'product':'P','date':'2026-10-12','slot':'evening','product_type':'perfume','route':{'id':PARENT},'review_signature':'sig','review_context':'first-try-technical-r1','evidence':{}}
        cfg={'automatic_upload_enabled':True,'desktop_delivery':{'enabled':True}};db=self.db
        class Store:
            root=self.root
            def connect(s):c=sqlite3.connect(db);c.row_factory=sqlite3.Row;self.addCleanup(c.close);return c
            def inputs(s):return {'jobs':[]},cfg
        self.store=Store();ids=lambda p:TGT_ID if Path(p).name.startswith('06-scent') else PARENT
        for target in [patch.object(ftd,'authority'),patch.object(ftd,'current_job',return_value=(self.j,cfg)),patch.object(desktop,'drive_id',side_effect=ids),patch.object(desktop,'destination',return_value=self.dest),
                       patch('weekly_drive_retention.deny_path'),patch('campaign_file_holds.require_allowed'),patch('obsolete_schedule_archive.deny_archived_target'),patch('image_request.verify_chain',side_effect=AssertionError('no chain'))]:
            target.start();self.addCleanup(target.stop)
    def plan(self):
        a=ftd.asset(self.root,self.j,self.r);return a,desktop.plan_file(self.store,self.j,a,self.dest,first_try_authority=self.marker)
    def test_asset_refuses_pretended_binding_wrong_card_or_source(self):
        for kw in [{'generation_binding':self.pin},{'master_sha256':'a'*64},{'asset':{'generation_binding':self.pin}},{'role':'extra'},{'export_profile':'landscape'},{'scent_card_design':'square-surround-r1'},
                   {'source_photo_role':'hero'},{'known_defects':[]},{'source':self.marker['manifest']}]:
            with self.subTest(kw=list(kw)),self.assertRaises(ValueError):ftd.asset(self.root,self.j,{**self.r,**kw})
    def test_plan_and_write_require_exact_in_place_target(self):
        a,body=self.plan();self.assertEqual(body['cloud_derived_half_card'],a['cloud_derived_half_card'])
        self.assertEqual((body['remote_id'],body['destination_name'],body['rename_from']),(TGT_ID,'06-scent-list-with-extra - Square - 1x1.png',None))
        self.assertTrue(ftd.recheck_before_write(self.store,body));self.assertTrue(ftd.check_authority(self.store,{**body,'phase':'writing'}))
        for k,v in [('remote_id','other'),('parent_id','other'),('rename_from','/old'),('destination_name','new.png'),('previous',{**body['previous'],'sha256':'0'*64}),('cloud_derived_half_card',{**body['cloud_derived_half_card'],'generation_chain_verified':True})]:
            with self.subTest(k=k),self.assertRaises(ValueError):ftd.recheck_before_write(self.store,{**body,k:v})
        # A forged handed phase while the old card still owns the slot never bypasses the strict check.
        with self.assertRaisesRegex(ValueError,'successor'):ftd.check_authority(self.store,{**body,'phase':'handed'})
        self.own('t2','notes:square:with-extra',self.bodies['t1'])
        with self.assertRaisesRegex(ValueError,'target slot owner'):ftd.recheck_before_write(self.store,body)
        with self.assertRaisesRegex(ValueError,'target slot owner'):self.plan()
    def test_completed_successor_authority(self):
        _,body=self.plan();done={**body,'phase':'handed','handed_at':'t','cloud_readback':{'metadata':{'id':TGT_ID}}}
        self.own('n1','notes:square:with-extra',done)
        # The strict pre-write check now fails (old owner replaced); completed authority proves the exact successor.
        with self.assertRaises(ValueError):ftd.recheck_before_write(self.store,done)
        self.assertTrue(ftd.check_authority(self.store,done))
        for k,v in [('sha256','0'*64),('previous',{**body['previous'],'bytes':1}),('remote_id','other')]:
            with self.subTest(k=k),self.assertRaises(ValueError):ftd.check_authority(self.store,{**done,k:v})
        self.own('n1','notes:square:with-extra',done,status='handed_to_drive')
        with self.assertRaisesRegex(ValueError,'successor'):ftd.check_authority(self.store,done)

if __name__=='__main__':unittest.main()

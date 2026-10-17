"""Opt-in cloud-derived ordinary source: in-place genuine re-crop of existing studio_alt formats; no logo, master claim or card."""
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
import cloud_derived_ordinary as cdo
import desktop_delivery as desktop
import first_try_delivery as ftd
import first_try_image_exports as fte
assert all(Path(m.__file__).parent==SCRIPTS for m in (cdh,cdo,desktop,ftd,fte))
JOB='2026-10-12-evening';PARENT='parent-1';SRC_ID='remote-src';SQ_ID='remote-sq';SQ='studio_alt:square';LS='studio_alt:landscape'
SIZES={'square':[6,6],'feed':[6,8],'feed-4x5':[8,10],'story':[9,16],'landscape':[16,9],'collage-wide':[16,8],'collage-left':[8,12]}
DEPS=['card_crop_planner.py','export_media.py','compose_image_set.py','scent_card_blur.py','scent_card_surround.py','fixed_card_logo.py','fixed_logo_slots.py','cloud_derived_half_card.py','cloud_derived_ordinary.py']
def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def png(p,size,color):p.parent.mkdir(parents=True,exist_ok=True);Image.new('RGB',size,color).save(p);return p

class Fixture(unittest.TestCase):
    def setUp(self):
        self.root=root=Path(tempfile.mkdtemp()).resolve();self.addCleanup(shutil.rmtree,root)
        (root/'config').mkdir();(root/'config/export-profiles.json').write_text(json.dumps({'profiles':{k:{'size':v} for k,v in SIZES.items()}}))
        self.src=png(root/'downloads/studio-alt-landscape.png',(16,9),(90,40,20));self.dest=root/'drive/folder';self.dest.mkdir(parents=True)
        # The source slot's own Drive file is also a target: same bytes as the raw download.
        ls=self.dest/'04-studio-with-box - Landscape - 16x9.png';shutil.copyfile(self.src,ls);sq=png(self.dest/'04-studio-with-box - Square - 1x1.png',(6,6),(1,2,3))
        (root/'data/state').mkdir(parents=True);self.db=root/'data/state/dashboard.sqlite3'
        with closing(sqlite3.connect(self.db)) as c,c:desktop.init(c)
        self.bodies={'s1':self.body(LS,ls,SRC_ID,['source defect']),'t1':self.body(SQ,sq,SQ_ID,['old square defect'])}
        for tid,slot in (('s1',LS),('t1',SQ)):self.own(tid,slot,self.bodies[tid])
        lineage=root/'data/state/retained/tombstones.json';lineage.parent.mkdir(parents=True)
        lineage.write_text(json.dumps({'attempts':[{'job':JOB,'role':'studio_alt','request_id':'img-4','status':'completed','master':{'path':str(root/'outputs/gone/master.png'),'sha256':'a'*64}}]}))
        # Root's pinned raw-download audit: an immutable list of downloaded Drive file records (no provider transport invented).
        n=self.src.stat().st_size;name='04-studio-with-box - Landscape - 16x9.png'
        self.audit=[{'folder':{'id':PARENT},'file':{'id':SRC_ID,'title':name},'metadata':{'id':SRC_ID,'parent_ids':[PARENT],'file_size_bytes':n,'title':name,'modified_time':'2026-10-10T00:00:00Z'},
                     'path':'downloads/studio-alt-landscape.png','sha256':sha(self.src),'size':[16,9]}]
        raw=root/'evidence/raw-download.json';raw.parent.mkdir();raw.write_text(json.dumps(self.audit))
        self.descriptor={'revision':cdo.REVISION,'job':JOB,'photo_role':'studio_alt',
            'source':{'path':'downloads/studio-alt-landscape.png','sha256':sha(self.src),'bytes':n,'dimensions':[16,9],'transfer_id':'s1','slot':LS,'remote_id':SRC_ID,'parent_id':PARENT,'receipt_digest':cdh.receipt_digest(self.bodies['s1']),
                'raw_download':{'id':SRC_ID,'sha256':sha(self.src),'bytes':n,'evidence':{'path':'evidence/raw-download.json','sha256':sha(raw)}}},
            'targets':[self.target(SQ,'t1',SQ_ID,sq),self.target(LS,'s1',SRC_ID,ls)],
            'original_lineage':{'evidence':{'path':'data/state/retained/tombstones.json','sha256':sha(lineage)},'collection':'attempts','request_id':'img-4'},
            'inherited_defects':{'source':['source defect'],'targets':{SQ:['old square defect'],LS:['source defect']}},'quality_pass_claimed':False}
        self.pin=self.describe()
    def body(self,slot,path,remote,defects):
        n=Path(path).stat().st_size
        return {'job':JOB,'asset_id':slot,'slot':slot,'sha256':sha(path),'signature':'sig','source':str(path),'destination':str(path),'destination_name':Path(path).name,'rename_from':None,'parent_id':PARENT,'remote_id':remote,'previous':None,'bytes':n,'phase':'handed','known_defects':defects,
            'cloud_readback':{'metadata':{'structuredContent':{'id':remote,'name':Path(path).name,'parent_ids':[PARENT],'size':n}}}}
    def target(self,slot,tid,remote,path):return {'slot':slot,'transfer_id':tid,'remote_id':remote,'parent_id':PARENT,'sha256':sha(path),'bytes':path.stat().st_size,'destination_name':path.name,'receipt_digest':cdh.receipt_digest(self.bodies[tid])}
    def own(self,tid,slot,body,status='cloud_verified'):
        with closing(sqlite3.connect(self.db)) as c,c:
            c.execute('INSERT OR REPLACE INTO desktop_transfers VALUES(?,?,?,?,?,?,?,?)',(tid,JOB,slot,body['sha256'],'sig',status,json.dumps(body),'2026-10-10T00:00:00+00:00'));c.execute('INSERT OR REPLACE INTO desktop_slots VALUES(?,?,?)',(JOB,slot,tid))
    def describe(self,name='descriptor.json',**top):
        d=json.loads(json.dumps(self.descriptor));d.update(top);p=self.root/'evidence'/name;p.write_text(json.dumps(d));return {'path':'evidence/'+name,'sha256':sha(p)}
    def resolve(self,slot=SQ,pin=None,job=JOB,role='studio_alt'):return cdo.resolve(self.root,pin or self.pin,job,role,slot)

class ResolverTests(Fixture):
    def setUp(self):
        super().setUp();p=patch.object(ftd,'authority');self.authority=p.start();self.addCleanup(p.stop)
    def successor(self):
        proof=self.resolve(LS);out=png(self.root/'outputs/x/landscape.png',(16,9),(7,7,7))
        m=self.root/'outputs/x/first-try.json';m.write_text(json.dumps({'revision':ftd.REVISION,'exports':[{'job':JOB,'asset_id':'studio-alt-landscape','slot':LS,'path':'outputs/x/landscape.png','sha256':sha(out),'bytes':out.stat().st_size,cdo.KEY:self.pin}]}))
        marker={'revision':ftd.REVISION,'manifest':{'path':'outputs/x/first-try.json','sha256':sha(m)},'authorization':ftd.AUTH}
        done={**self.bodies['s1'],'asset_id':'studio-alt-landscape','sha256':sha(out),'bytes':out.stat().st_size,'source':str(out),'previous':self.bodies['s1'],cdo.KEY:proof,'first_try_delivery':marker,'handed_at':'t'}
        self.own('n1',LS,done,'handed_to_drive');return done
    def test_valid_cohort_targets_are_truthful_branded_derivatives(self):
        before=sha(self.db)
        for slot in (SQ,LS):
            r=self.resolve(slot);self.assertEqual((r['target']['slot'],r['status']),(slot,'cloud_derived_ordinary_source_not_original_master'))
            self.assertEqual([r[k] for k in ('generation_chain_verified','original_master','quality_pass_claimed')],[False]*3);self.assertNotIn('logo_reapplied',r)
            self.assertFalse(r['source']['is_original_master']);self.assertTrue(r['source']['branded']);self.assertFalse(r['original_lineage']['generation_chain_verified'])
            self.assertEqual(r['source']['raw_download']['id'],SRC_ID)
        self.assertEqual(self.resolve()['inherited_defects'],['Inherited from cloud-derived ordinary source: source defect','Inherited from replaced export: old square defect'])
        self.assertEqual(sha(self.db),before)
    def test_cards_notes_video_and_other_roles_are_excluded(self):
        for kw in [{'slot':'notes:square:with-studio-alt'},{'slot':'video:story'},{'slot':'studio_alt:story'},{'slot':'extra:square'},{'role':'extra'},{'role':'studio'},{'job':'other'}]:
            with self.subTest(kw=kw),self.assertRaises(ValueError):self.resolve(**kw)
        t=self.descriptor['targets']
        bad=[{'photo_role':'hero'},{'card_design':'square-blur-r1'},{'revision':cdh.REVISION},{'quality_pass_claimed':None},{'targets':[]},
             {'targets':[{**t[0],'slot':'notes:square:with-studio-alt'},t[1]]},{'targets':[t[0],{**t[1],'transfer_id':'other'}]},{'targets':[t[0],{**t[0],'slot':'studio_alt:story'}]},
             {'source':{**self.descriptor['source'],'slot':'notes:square'}}]
        for i,top in enumerate(bad):
            with self.subTest(i=i),self.assertRaises(ValueError):self.resolve(pin=self.describe('bad%d.json'%i,**top))
    def test_raw_download_proof_is_required_and_exact(self):
        s=self.descriptor['source'];raw=s['raw_download']
        bad=[None,{**raw,'id':'other'},{**raw,'sha256':'0'*64},{**raw,'bytes':1},{**raw,'evidence':{**raw['evidence'],'sha256':'0'*64}},{k:v for k,v in raw.items() if k!='evidence'},{**raw,'verified':True}]
        for i,value in enumerate(bad):
            source={k:v for k,v in s.items() if k!='raw_download'} if value is None else {**s,'raw_download':value}
            with self.subTest(i=i),self.assertRaises(ValueError):self.resolve(pin=self.describe('raw%d.json'%i,source=source))
    def test_raw_download_audit_contents_must_match_source(self):
        rec=self.audit[0];md=rec['metadata'];other={**rec,'metadata':{**md,'id':'unrelated'}}
        self.resolve(pin=self.describe('audit-ok.json'))  # an unrelated extra record is not a match
        bad=[{},[],[rec,rec],[{**rec,'file':{**rec['file'],'id':'other'}}],[{**rec,'folder':{'id':'other'}}],[{**rec,'metadata':{**md,'parent_ids':[PARENT,'x']}}],
             [{**rec,'metadata':{**md,'file_size_bytes':1}}],[{**rec,'path':'downloads/other.png'}],[{**rec,'sha256':'0'*64}],[{**rec,'size':[9,16]}],[other]]
        for i,audit in enumerate(bad):
            p=self.root/'evidence'/('audit%d.json'%i);p.write_text(json.dumps(audit))
            raw={**self.descriptor['source']['raw_download'],'evidence':{'path':'evidence/audit%d.json'%i,'sha256':sha(p)}}
            with self.subTest(i=i),self.assertRaisesRegex(ValueError,'raw download audit'):self.resolve(pin=self.describe('audit-d%d.json'%i,source={**self.descriptor['source'],'raw_download':raw}))
    def test_stale_source_or_target_fail_closed(self):
        cases=[lambda:self.own('t2',SQ,self.bodies['t1']),lambda:self.own('t1',SQ,{**self.bodies['t1'],'remote_id':'moved'}),
               lambda:self.own('s1',LS,{**self.bodies['s1'],'sha256':'f'*64}),lambda:self.own('t1',SQ,{**self.bodies['t1'],'known_defects':['edited']}),
               lambda:self.own('t1',SQ,self.bodies['t1'],status='handed_to_drive'),lambda:self.own('x9','studio_alt:feed',{**self.bodies['s1'],'slot':'studio_alt:feed'})]
        for i,change in enumerate(cases):
            snapshot=self.db.read_bytes()
            with self.subTest(i=i):
                change()
                with self.assertRaises(ValueError):self.resolve()
            self.db.write_bytes(snapshot)
        self.resolve();png(self.src,(16,9),(0,0,0))
        with self.assertRaisesRegex(ValueError,'bytes changed'):self.resolve()
    def test_source_slot_successor_only_from_this_descriptor(self):
        before=self.resolve();done=self.successor()
        # Cohort-stable: the remaining target resolves identically after the source slot was replaced in place.
        self.assertEqual(self.resolve(),before);self.assertTrue(self.authority.called)
        with self.assertRaisesRegex(ValueError,'target slot owner'):self.resolve(LS)
        def edit_retained():
            with closing(sqlite3.connect(self.db)) as c,c:c.execute('UPDATE desktop_transfers SET body=? WHERE id=?',(json.dumps({**self.bodies['s1'],'known_defects':['edited']}),'s1'))
        forged=[lambda:self.own('n1',LS,{**done,'previous':{**done['previous'],'sha256':'0'*64}},'handed_to_drive'),
                lambda:self.own('n1',LS,{**done,cdo.KEY:{**done[cdo.KEY],'descriptor':{'path':'evidence/other.json','sha256':'0'*64}}},'handed_to_drive'),
                lambda:self.own('n1',LS,{**done,'remote_id':'new-file'},'handed_to_drive'),lambda:self.own('n1',LS,done,'needs_attention'),
                lambda:self.own('n2',LS,{**done,'previous':done},'handed_to_drive'),edit_retained]
        # Same descriptor/preimage but unauthorized bytes, manifest, marker or name never pass.
        forged_png=png(self.root/'outputs/x/forged.png',(16,9),(8,8,8))
        m2=self.root/'outputs/x/other-first-try.json';m2.write_text(json.dumps({'revision':ftd.REVISION,'exports':[{**json.loads((self.root/'outputs/x/first-try.json').read_text())['exports'][0],cdo.KEY:{'path':'evidence/other.json','sha256':'0'*64}}]}))
        forged+=[lambda:self.own('n1',LS,{**done,'sha256':sha(forged_png),'bytes':forged_png.stat().st_size,'source':str(forged_png)},'handed_to_drive'),
                 lambda:self.own('n1',LS,{**done,'first_try_delivery':{**done['first_try_delivery'],'manifest':{'path':'outputs/x/other-first-try.json','sha256':sha(m2)}}},'handed_to_drive'),
                 lambda:self.own('n1',LS,{k:v for k,v in done.items() if k!='first_try_delivery'},'handed_to_drive'),
                 lambda:self.own('n1',LS,{**done,'destination_name':'renamed.png'},'handed_to_drive'),
                 lambda:self.own('n1',LS,{**done,cdo.KEY:{**done[cdo.KEY],'target':{**done[cdo.KEY]['target'],'destination_name':'renamed.png'}}},'handed_to_drive')]
        for i,change in enumerate(forged):
            snapshot=self.db.read_bytes()
            with self.subTest(i=i):
                change()
                with self.assertRaises(ValueError):self.resolve()
            self.db.write_bytes(snapshot)
        # Without the source slot listed as a target there is no successor route at all.
        only=self.describe('square-only.json',targets=[self.descriptor['targets'][0]],inherited_defects={'source':['source defect'],'targets':{SQ:['old square defect']}})
        with self.assertRaisesRegex(ValueError,'source slot owner changed'):self.resolve(pin=only)

class ExporterTests(Fixture):
    def spec(self,name,**kw):
        (self.root/'scripts').mkdir(exist_ok=True)
        for n in DEPS:(self.root/'scripts'/n).write_text('#')
        s={'job':JOB,'role':'studio_alt','product_type':'perfume','profiles':['square','landscape'],'source':{'path':'downloads/studio-alt-landscape.png','sha256':sha(self.src)},
           'cloud_derived_ordinary':self.pin,'measurements':{'group_box':[14,2,16,7],'baked_logo_box':[8,1,10,2]},'output_dir':'outputs/'+name};s.update(kw)
        p=self.root/'specs'/(name+'.json');p.parent.mkdir(exist_ok=True);p.write_text(json.dumps({k:v for k,v in s.items() if v is not None}));return p
    def run_spec(self,p,overlay=None):
        crop=lambda src,g:Image.open(src).convert('RGBA').crop(tuple(g['crop_box_pixels'])).resize(tuple(g['output_size']))
        with patch.object(fte,'ROOT',self.root),patch('production_scope.load_effective',return_value=({'ordinary':[{'id':JOB}]},None)),patch.object(fte,'image_crop_frame',side_effect=crop),\
             patch.object(fte,'verify_chain',side_effect=AssertionError('original chain verified')),patch.object(fte,'select_photo_logo',side_effect=overlay or AssertionError('logo re-applied')):
            return fte.run(p)
    def test_group_centred_genuine_crop_without_logo_or_master(self):
        r=self.run_spec(self.spec('ok'));e={x['member']:x for x in r['exports']};sq,ls=e['square'],e['landscape']
        # Group centre x=15 in a 16x9 source: the 9x9 square crop clamps at the right edge and the residual is recorded, not hidden.
        self.assertEqual((sq['geometry']['crop_box_pixels'],ls['geometry']['crop_box_pixels']),([7,0,16,9],[0,0,16,9]))
        self.assertEqual(sq['geometry']['group_centering']['residual_output_pixels'],[2.3,0.0]);self.assertFalse(sq['geometry']['group_centering']['centered_within_tolerance'])
        self.assertFalse(any(d.startswith('Source is an already-branded') for x in (sq,ls) for d in x['known_defects']))
        self.assertEqual([x['geometry']['baked_logo']['classification'] for x in (sq,ls)],['retained_source_pixels']*2)
        # Retained baked logo: exact source pixels (16x9 full-frame landscape is an identity crop).
        self.assertEqual(Image.open(self.root/ls['native']['path']).convert('RGB').tobytes(),Image.open(self.src).convert('RGB').tobytes())
        self.assertIn('Inherited from replaced export: old square defect',sq['known_defects']);self.assertIn('Inherited from replaced export: source defect',ls['known_defects'])
        for x in (sq,ls):
            self.assertEqual(x['cloud_derived_ordinary'],self.pin);self.assertNotIn('generation_binding',x);self.assertNotIn('contract',x);self.assertFalse(x['quality_pass_claimed'])
            self.assertFalse(x['cloud_derived_provenance']['original_master']);self.assertFalse(json.loads((self.root/x['layout']['path']).read_text())['logo_reapplied'])
        self.assertEqual(sq['cloud_derived_provenance']['target']['slot'],SQ);self.assertIsNone(r['logo']);self.assertIn('cloud_derived_ordinary.py',r['renderer_dependencies'])
    def test_explicit_crops_need_no_group_box_and_default_route_still_verifies(self):
        r=self.run_spec(self.spec('crops',measurements={'baked_logo_box':[1,1,3,2]},crops={'square':[0,0,9,9],'landscape':[0,0,16,9]}));sq=r['exports'][0]
        self.assertEqual(sq['geometry']['crop_box_pixels'],[0,0,9,9]);self.assertIsNone(sq['geometry']['group_centering'])
        with self.assertRaisesRegex(AssertionError,'original chain verified'):self.run_spec(self.spec('default',cloud_derived_ordinary=None,generation_binding=self.pin,contract=self.pin,logo=self.pin))
    def test_excluded_baked_logo_gets_exactly_one_authentic_overlay(self):
        mark=png(self.root/'brand/logo.png',(4,4),(255,255,255));calls=[]
        def overlay(frame,logo,member,**kw):calls.append(member);return Image.new('RGBA',frame.size,(0,0,0,0)),{'anchor':'auto'}
        with patch.object(fte.c,'logo_image',return_value=Image.new('RGBA',(4,4))):
            r=self.run_spec(self.spec('exclude',measurements={'group_box':[14,2,16,7],'baked_logo_box':[1,1,3,2]},logo={'path':'brand/logo.png','sha256':sha(mark)}),overlay)
        e={x['member']:x for x in r['exports']};self.assertEqual(calls,['square'])
        self.assertEqual((e['square']['geometry']['baked_logo']['classification'],e['landscape']['geometry']['baked_logo']['classification']),('excluded_authentic_overlay','retained_source_pixels'))
        self.assertTrue(json.loads((self.root/e['square']['layout']['path']).read_text())['logo_reapplied']);self.assertFalse(e['square']['quality_pass_claimed'])
    def test_partially_clipped_baked_logo_rejects_before_writes(self):
        with self.assertRaisesRegex(ValueError,'partially clips'):self.run_spec(self.spec('partial',measurements={'group_box':[14,2,16,7],'baked_logo_box':[6,1,8,2]}))
        self.assertFalse((self.root/'outputs/partial').exists())
    def test_clipped_secondary_box_with_intact_bottle_contact_keeps_explicit_crops_and_group_exclusions(self):
        mark=png(self.root/'brand/logo.png',(4,4),(255,255,255));calls={}
        def overlay(frame,logo,member,**kw):calls[member]=kw['exclusion_boxes'];return Image.new('RGBA',frame.size,(0,0,0,0)),{'anchor':'auto'}
        basis='visible_source_group_box; complete group unavailable because source clips secondary packaging'
        m={'group_box':[8,2,16,8],'group_box_basis':basis,'complete_group_box':None,'primary_contact_box':[9,3,12,8],'baked_logo_box':[1,1,3,2]}
        with patch.object(fte.c,'logo_image',return_value=Image.new('RGBA',(4,4))):
            r=self.run_spec(self.spec('secondary',measurements=m,crops={'square':[3,0,12,9],'landscape':[0,0,16,9]},logo={'path':'brand/logo.png','sha256':sha(mark)}),overlay)
        e={x['member']:x for x in r['exports']};sq,ls=e['square'],e['landscape']
        self.assertEqual((sq['geometry']['crop_box_pixels'],ls['geometry']['crop_box_pixels']),([3,0,12,9],[0,0,16,9]))
        # The secondary box is clipped on the right; the measured contact is intact. Only primary_contact_box is measured,
        # so primary-object clipping stays unknown rather than a contact-only zero (primary-contact-separate-r1).
        self.assertIsNone(sq['geometry']['measured_primary_edge_loss_pixels']);self.assertEqual(sq['geometry']['measured_contact_edge_loss_pixels'],{'left':0,'top':0,'right':0,'bottom':0})
        self.assertFalse(any(d.startswith('Actual measured') for x in (sq,ls) for d in x['known_defects']))
        self.assertTrue(all(any(d.startswith('No measured primary_box; primary-object clipping is unverified') for d in x['known_defects']) for x in (sq,ls)))
        g=sq['geometry']['group_centering'];self.assertEqual((g['group_box'],g['group_box_basis'],g['complete_group_box_pixels'],g['complete_group_claimed']),([8,2,16,8],basis,None,False))
        # Logo exclusion stays on the measured group, mapped into the explicit square crop; the retained landscape keeps source pixels.
        self.assertEqual(list(calls),['square']);self.assertEqual([[round(v,6) for v in b] for b in calls['square']],[[3.333333,1.333333,8.666667,5.333333]])
        self.assertEqual((sq['geometry']['baked_logo']['classification'],ls['geometry']['baked_logo']['classification']),('excluded_authentic_overlay','retained_source_pixels'))
        self.assertEqual(Image.open(self.root/ls['native']['path']).convert('RGB').tobytes(),Image.open(self.src).convert('RGB').tobytes())
    def test_missing_primary_stays_missing_beside_group_bounds(self):
        basis='visible_source_group_box; complete group unavailable because source clips secondary packaging'
        for name,extra in (('dancing',{}),('proxy',{'group_box_basis':basis,'complete_group_box':None})):
            with self.subTest(name=name):
                r=self.run_spec(self.spec(name,measurements={'group_box':[14,2,16,7],'baked_logo_box':[8,1,10,2],**extra}));sq=r['exports'][0]
                # The group still centres the crop but is never reported as the primary/contact measurement.
                self.assertEqual(sq['geometry']['crop_box_pixels'],[7,0,16,9]);self.assertIsNone(sq['geometry']['measured_primary_edge_loss_pixels'])
                self.assertIn('No measured primary_box or primary_contact_box; actual primary/contact clipping is unverified and no group_box is substituted.',sq['known_defects'])
                self.assertFalse(any(d.startswith('Actual measured primary/contact clipped') for d in sq['known_defects']))
                g=sq['geometry']['group_centering'];self.assertEqual((g['group_box'],g['residual_output_pixels']),([14,2,16,7],[2.3,0.0]))
                self.assertEqual(g.get('group_box_basis'),extra.get('group_box_basis'));self.assertEqual('complete_group_box_pixels' in g,bool(extra))
    def test_missing_bounds_or_forbidden_claims_fail_only_this_request(self):
        cases=[{'measurements':None},{'measurements':{'primary_box':[1,1,5,5]}},{'measurements':None,'crops':{'square':[0,0,9,9]}},{'logo':self.pin},{'card_designs':['square-blur-r1']},
               {'measurements':{'group_box':[14,2,16,7]}},{'measurements':{'group_box':[14,2,16,7],'baked_logo_box':[1,1,3,2]}},{'logo_color':'#ffffff'},
               {'generation_binding':self.pin},{'cloud_derived_half_card':self.pin},{'role':'extra'},{'product_type':'handbag'},{'profiles':None},{'profiles':['square','notes']}]
        for i,kw in enumerate(cases):
            with self.subTest(kw=kw),self.assertRaises(ValueError):self.run_spec(self.spec('bad%d'%i,**kw))
            self.assertFalse((self.root/'outputs'/('bad%d'%i)).exists())

class PublisherTests(Fixture):
    def setUp(self):
        super().setUp();self.records={}
        for slot,profile,size in ((SQ,'square',(6,6)),(LS,'landscape',(16,9))):
            out=png(self.root/'outputs/derived'/(profile+'.png'),size,(9,9,9))
            self.records[slot]={'job':JOB,'asset_id':'studio-alt-'+profile,'slot':slot,'role':'studio_alt','export_profile':profile,'path':'outputs/derived/'+profile+'.png','sha256':sha(out),'bytes':out.stat().st_size,'quality_pass_claimed':False,
                'source':{'path':'downloads/studio-alt-landscape.png','sha256':sha(self.src)},'cloud_derived_ordinary':self.pin,'known_defects':self.resolve(slot)['inherited_defects']}
        m=self.root/'outputs/first-try.json';m.write_text(json.dumps({'revision':ftd.REVISION,'exports':list(self.records.values())}))
        self.marker={'revision':ftd.REVISION,'manifest':{'path':'outputs/first-try.json','sha256':sha(m)},'authorization':{'path':'x','sha256':'y'}}
        self.j={'id':JOB,'product':'P','date':'2026-10-12','slot':'evening','product_type':'perfume','route':{'id':PARENT},'review_signature':'sig','review_context':'first-try-technical-r1','evidence':{}}
        cfg={'automatic_upload_enabled':True,'desktop_delivery':{'enabled':True}};db=self.db;ids={'04-studio-with-box - Square - 1x1.png':SQ_ID,'04-studio-with-box - Landscape - 16x9.png':SRC_ID}
        class Store:
            root=self.root
            def connect(s):c=sqlite3.connect(db);c.row_factory=sqlite3.Row;self.addCleanup(c.close);return c
            def inputs(s):return {'jobs':[]},cfg
        self.store=Store()
        for target in [patch.object(ftd,'authority'),patch.object(ftd,'current_job',return_value=(self.j,cfg)),patch.object(desktop,'drive_id',side_effect=lambda p:ids.get(Path(p).name,PARENT)),patch.object(desktop,'destination',return_value=self.dest),
                       patch('weekly_drive_retention.deny_path'),patch('campaign_file_holds.require_allowed'),patch('obsolete_schedule_archive.deny_archived_target'),patch('image_request.verify_chain',side_effect=AssertionError('no chain'))]:
            target.start();self.addCleanup(target.stop)
    def plan(self,slot):a=ftd.asset(self.root,self.j,self.records[slot]);return a,desktop.plan_file(self.store,self.j,a,self.dest,first_try_authority=self.marker)
    def handed(self,body,tid,status='handed_to_drive'):done={**body,'phase':'handed','handed_at':'t'};self.own(tid,body['slot'],done,status);return done
    def test_asset_refuses_cards_notes_video_or_claims(self):
        r=self.records[SQ]
        for kw in [{'generation_binding':self.pin},{'master_sha256':'a'*64},{'asset':{'generation_binding':self.pin}},{'cloud_derived_half_card':self.pin},{'scent_card_design':'square-blur-r1'},{'photo_variant':'studio-alt'},
                   {'role':'notes'},{'role':'video'},{'role':'extra'},{'source_photo_role':'studio'},{'export_profile':'landscape'},{'slot':'notes:square:with-studio-alt'},{'known_defects':[]},{'source':self.marker['manifest']}]:
            with self.subTest(kw=list(kw)),self.assertRaises(ValueError):ftd.asset(self.root,self.j,{**r,**kw})
    def test_plan_and_write_require_exact_in_place_target(self):
        a,body=self.plan(SQ);self.assertEqual(body[cdo.KEY],a[cdo.KEY]);self.assertNotIn('cloud_derived_half_card',body);self.assertNotIn('logo_reapplied',body[cdo.KEY])
        self.assertEqual((body['remote_id'],body['destination_name'],body['rename_from']),(SQ_ID,'04-studio-with-box - Square - 1x1.png',None))
        self.assertTrue(ftd.recheck_before_write(self.store,body));self.assertTrue(ftd.check_authority(self.store,{**body,'phase':'writing'}))
        for k,v in [('remote_id','other'),('parent_id','other'),('rename_from','/old'),('destination_name','new.png'),('previous',{**body['previous'],'sha256':'0'*64}),
                    (cdo.KEY,{**body[cdo.KEY],'generation_chain_verified':True}),(cdo.KEY,None)]:
            with self.subTest(k=k),self.assertRaises(ValueError):ftd.recheck_before_write(self.store,{**body,k:v})
        # A forged handed phase while the old export still owns the slot never bypasses the strict check.
        with self.assertRaisesRegex(ValueError,'successor'):ftd.check_authority(self.store,{**body,'phase':'handed'})
        self.own('t2',SQ,self.bodies['t1'])
        with self.assertRaisesRegex(ValueError,'target slot owner'):ftd.recheck_before_write(self.store,body)
        with self.assertRaisesRegex(ValueError,'target slot owner'):self.plan(SQ)
    def test_cohort_source_slot_replaced_first_then_remaining_target(self):
        _,ls_body=self.plan(LS);self.assertEqual((ls_body['remote_id'],ls_body['rename_from']),(SRC_ID,None))
        a_sq=ftd.asset(self.root,self.j,self.records[SQ])
        self.assertTrue(ftd.recheck_before_write(self.store,ls_body));self.handed(ls_body,'n1')
        # The pinned source bytes stay explained: the source slot's owner is this descriptor's exact in-place successor.
        _,sq_body=self.plan(SQ);self.assertEqual(sq_body[cdo.KEY],a_sq[cdo.KEY]);self.assertTrue(ftd.recheck_before_write(self.store,sq_body))
        self.own('n2',LS,{**ls_body,'phase':'handed','previous':{**ls_body['previous'],'sha256':'0'*64}})
        with self.assertRaisesRegex(ValueError,'source successor'):ftd.recheck_before_write(self.store,sq_body)
    def test_completed_successor_authority(self):
        _,body=self.plan(SQ);done=self.handed(body,'n3','cloud_verified')
        with self.assertRaises(ValueError):ftd.recheck_before_write(self.store,done)
        self.assertTrue(ftd.check_authority(self.store,done))
        for k,v in [('sha256','0'*64),('previous',{**body['previous'],'bytes':1}),('remote_id','other')]:
            with self.subTest(k=k),self.assertRaises(ValueError):ftd.check_authority(self.store,{**done,k:v})
        self.own('n3',SQ,done,status='handed_to_drive')
        with self.assertRaisesRegex(ValueError,'successor'):ftd.check_authority(self.store,done)

if __name__=='__main__':unittest.main()

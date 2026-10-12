import hashlib
import copy
import json
import shutil
import sys
import tempfile
import unittest
from datetime import date
from pathlib import Path
from unittest.mock import patch
from PIL import Image, ImageChops, ImageDraw
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
import desktop_delivery as desktop
import desktop_generated_master as gm
import desktop_seasonal_graphic as seasonal
import desktop_seasonal_master_first_try as ft
import drive_delivery as dd
import seasonal_first_try_exports as renderer
from export_media import image_crop_frame
from first_try_image_exports import crop_geometry
from fixed_logo_slots import ANCHORS
from folder_names import folder_names
from tests.test_desktop_generated_master import FixtureStore, BASIS, WORKFLOW

REPO=Path(__file__).resolve().parents[1]
DRAFT=gm.PARENT+'##seasonal-generated-draft-r2'
REQUEST_ID='img-seasonal-master-first-try-fixture'
CHILDREN=list(seasonal.MAPPING.values())
# Fixture-only small sizes with the real seven ratios; the renderer reads the pinned fixture config.
SIZES={'square':(180,180),'feed':(180,240),'feed-4x5':(180,225),'story':(180,320),'landscape':(320,180),'collage-left':(180,270),'collage-wide':(360,180)}
# The bound r4 fingerprint is never created: any read of its bytes would fail.
R4={'path':'outputs/next-week-20261009/seasonal-generated-draft-r4/master.png','sha256':'2'*64}
CHAIN=[{'name':n,'id':f'folder-{i}'} for i,n in enumerate(folder_names(date(2026,10,16)))]
GROUP={'id':gm.PARENT,'date':'2026-10-16','child_job_ids':CHILDREN,
       'source_job':{'source_row':86,'brief_revision':'brief-r86','date':'2026-10-16','slot':'evening','source':{'Post Time':'7:30 PM'}}}
BINDING={'kind':'one_cohesive_master','draft_job':DRAFT,'existing_master':R4,'depicted_job_ids':CHILDREN,'route':'root-managed-generated-master-format-exports-r2'}
DESTINATION={'chain':CHAIN+[{'name':seasonal.LEAF,'id':gm.OLD_PARENT}],
             'route':{'level':'scheduled_editorial','id':gm.OLD_PARENT,'parent_id':CHAIN[3]['id'],'source_revision':'brief-r86',
                      'verified_at':'2026-10-10T00:00:00+00:00','verification_basis':'Temporary unit fixture'}}
SCOPE={'exception_drafts':[{'id':DRAFT,'kind':'single_master_draft','parent_job_id':gm.PARENT,'source_row':86,'brief_revision':'brief-r86',
                            'date':'2026-10-16','slot':'evening','depicted_job_ids':CHILDREN,'route':BINDING['route'],'existing_master':R4,
                            'status':'master_exists_format_exports_only'}],
       'held':[{'group':gm.PARENT,'job':j,'reason':'exception_member_single_master_only'} for j in CHILDREN]}


def write(root,rel,data):
    p=root/rel;p.parent.mkdir(parents=True,exist_ok=True)
    p.write_bytes(data if isinstance(data,bytes) else json.dumps(data).encode());return seasonal.pin(root,p)


def png(root,rel,image):
    p=root/rel;p.parent.mkdir(parents=True,exist_ok=True);image.save(p);return seasonal.pin(root,p)


def creator(pins,inputs,**changes):
    return {'revision':ft.CREATOR,'draft_job':DRAFT,'request_id':REQUEST_ID,'role':gm.ROLE,'creator':'fixture-image-creator',
            'generated_at':'2026-10-10T08:00:00+00:00','generation_attempts':1,'executed_prompt_sha256':pins['prompt']['sha256'],
            'input_sha256s':[i['sha256'] for i in inputs],'output_master_sha256':pins['master']['sha256'],
            'attestation':'Fixture: exact prompt and ordered inputs executed once; output saved verbatim.',**changes}


def registry(pins,*extra,**changes):
    row={'job':DRAFT,'role':gm.ROLE,'request_id':REQUEST_ID,'status':'completed',
         'additional_generation_authorization':pins['additional_authority'],'master_sha256':pins['master']['sha256'],**changes}
    return {'revision':'first-try-generation-attempts-r1','attempts':[row,*extra]}


def build_board_input(root,jobs,board_rel='data/seasonal/board.png',prov_rel='data/seasonal/board-provenance.json'):
    sha=lambda rel:hashlib.sha256((Path(root)/rel).read_bytes()).hexdigest()
    colors=[(200,60,90),(40,140,220),(190,120,30),(30,40,80)];board=Image.new('RGB',(80,120));origs=[]
    for n,(job,c) in enumerate(zip(jobs,colors)):
        rel=f'data/seasonal/original-{n}.png';img=Image.new('RGB',(40,60),c);png(root,rel,img)
        x,y=(n%2)*40,(n//2)*60;board.paste(img,(x,y))
        origs.append({'job':job,'path':rel,'sha256':sha(rel),'pixel_rect':[x,y,x+40,y+60]})
    png(root,board_rel,board);bpin={'path':board_rel,'sha256':sha(board_rel)}
    write(root,prov_rel,json.dumps({'revision':'authentic-reference-board-r1','board':bpin,'originals':origs}).encode())
    return {'role':'authentic_board',**bpin,'provenance':{'path':prov_rel,'sha256':sha(prov_rel)}}


class SeasonalMasterFirstTryTests(unittest.TestCase):
    """Temporary roots only; never the real schedule, Drive, registry or outputs."""

    @classmethod
    def setUpClass(cls):
        tmp=tempfile.TemporaryDirectory();cls.addClassCleanup(tmp.cleanup)
        t=cls.template=Path(tmp.name).resolve()/'template'
        write(t,'data/state/folder-routes.json',{'routes':{}})
        write(t,ft.PROFILES,{'profiles':{p:{'size':list(s)} for p,s in SIZES.items()}})
        for name in (Path(ft.RENDERER).name,*renderer.DEPENDENCIES):write(t,'scripts/'+name,(REPO/'scripts'/name).read_bytes())
        logo=Image.new('RGBA',(300,120),(0,0,0,0));ImageDraw.Draw(logo).rectangle((20,20,280,100),fill=(0,0,0,255))
        logo_pin=png(t,ft.LOGO,logo)
        master=Image.frombytes('RGB',(320,240),bytes(v for y in range(240) for x in range(320) for v in (x*255//319,y*255//239,(x+y)%256)))
        pins={'master':png(t,'outputs/ft/master.png',master)}
        inputs=[build_board_input(t,CHILDREN)]
        sketch=png(t,'outputs/ft/input-sketch/sketch.png',Image.new('RGB',(64,48),(240,240,240)))
        inputs.append({'role':'user_sketch',**sketch,'original_attachment':{'path':'/Users/fixture/Downloads/four-seasons-sketch.png','sha256':sketch['sha256']}})
        inputs.append({'role':'creative_original','drive_file_id':'drive-creative-fixture',**png(t,'data/references/ft/creative.png',Image.new('RGB',(64,48),(90,120,60)))})
        inputs.append({'role':'guide',**png(t,'data/references/ft/guide.png',Image.new('RGB',(64,48),(255,255,255)))})
        pins['input_manifest']=write(t,'data/references/ft/inputs.json',{'revision':ft.INPUTS,'draft_job':DRAFT,'request_id':REQUEST_ID,'inputs':inputs})
        pins['prompt']=write(t,'data/references/ft/prompt.txt',b'One cohesive photograph of the four authentic perfumes together, following the sketch layout and the creative original scene.\n')
        cls.authority={'revision':ft.AUTHORITY,'job':DRAFT,'role':gm.ROLE,'explicit_user_request':True,'additional_attempts':1,
                       'request_id':REQUEST_ID,'authorization_basis':'Temporary unit fixture: one explicit regeneration'}
        pins['additional_authority']=write(t,'data/references/ft/authority.json',cls.authority)
        pins['creator_receipt']=write(t,'data/references/ft/creator.json',creator(pins,inputs))
        write(t,ft.REGISTRY,registry(pins))
        cls.spec={'revision':renderer.SPEC,'draft_job':DRAFT,'depicted_job_ids':CHILDREN,'request_id':REQUEST_ID,**pins,'logo':logo_pin,
                  'logo_color':'#000000','known_defects':['Fixture creator note: fine label text unverified at mobile size.'],'output_dir':'outputs/ft/exports'}
        write(t,'data/references/ft/spec.json',cls.spec)
        cls.manifest=renderer.render(t/'data/references/ft/spec.json',root=t)
        cls.pins={**pins,'export_manifest':seasonal.pin(t,t/'outputs/ft/exports/manifest.json'),'renderer':cls.manifest['renderer']}
        cls.inputs=inputs

    def setUp(self):
        # Environment only: source group/chain, scope, live workbook, feedback DB, clock, preflight and Drive xattrs.
        for p in (patch.object(seasonal,'group_for',side_effect=lambda q,e=None:copy.deepcopy(GROUP)),
                  patch.object(seasonal,'parent_chain',side_effect=lambda r,c,g:copy.deepcopy(CHAIN)),
                  patch('production_scope.effective_production',side_effect=lambda q,c:copy.deepcopy(SCOPE)),
                  patch.object(seasonal,'live_source',return_value={}),patch.object(gm,'feedback'),
                  patch.object(seasonal,'timing'),patch.object(gm,'global_preflight'),
                  patch.object(desktop,'config_paths',side_effect=lambda *a:(self.mount,self.root/'source.xlsm')),
                  patch.object(desktop,'drive_id',side_effect=self.drive_id)):
            p.start();self.addCleanup(p.stop)
        self.fresh()

    def fresh(self):
        tmp=tempfile.TemporaryDirectory();self.addCleanup(tmp.cleanup)
        root=self.root=Path(tmp.name).resolve()/'repo';shutil.copytree(self.template,root)
        write(root,'config/workflow.json',WORKFLOW)
        here=self.mount=root/'mount';self.ids={}
        for step in DESTINATION['chain']:
            here=here/step['name'];here.mkdir(parents=True);self.ids[str(here)]=step['id']
        self.leaf=here;self.r4={};self.inodes={};receipts={};self.r4_bodies={}
        cfg={'automatic_upload_enabled':True,
             'desktop_delivery':{'enabled':True,'verified_chains':{},
                                 'generated_master_exports':{'revision':gm.REVISION,'enabled':True,'basis':BASIS,
                                                             'recipes':{gm.PARENT:{'path':'outputs/r4/delivery-recipe.json','sha256':'b'*64}}}},
             'production_scope':{'exceptions':{gm.PARENT:copy.deepcopy(BINDING)}}}
        self.store=FixtureStore(root,cfg,{'jobs':[],'groups':[copy.deepcopy(GROUP)]})
        with self.store.connect() as c:
            desktop.init(c);dd.init(c)
            for p in gm.FORMATS:
                path=self.leaf/gm.filename(p);path.write_bytes(b'r4 export '+p.encode());self.r4[p]=path.read_bytes();self.inodes[p]=path.stat().st_ino
                remote=gm.OLD_REMOTE if p=='square' else 'r4-remote-'+p;self.ids[str(path)]=remote
                body={'job':DRAFT,'slot':gm.SLOT+p,'asset_id':'r4-'+p,'sha256':desktop.sha(path),'remote_id':remote,'parent_id':gm.OLD_PARENT,
                      'destination_name':gm.filename(p),'destination':str(path),'bytes':len(self.r4[p]),
                      'cloud_readback':{'checked_at':'2026-10-09T14:00:00+00:00'}}
                self.r4_bodies[p]=json.dumps(body)
                c.execute('INSERT INTO desktop_transfers VALUES(?,?,?,?,?,?,?,?)',('r4-'+p,DRAFT,gm.SLOT+p,body['sha256'],'r4-signature','cloud_verified',self.r4_bodies[p],'2026-10-09T13:00:00+00:00'))
                c.execute('INSERT INTO desktop_slots VALUES(?,?,?)',(DRAFT,gm.SLOT+p,'r4-'+p))
                receipts[p]={'transfer_id':'r4-'+p,'sha256':body['sha256'],'remote_id':remote,'body_digest':ft.receipt_digest(body)}
        self.base={'revision':ft.MANIFEST,'draft_job':DRAFT,'request_id':REQUEST_ID,'scope_binding':copy.deepcopy(BINDING),
                   'group_source':copy.deepcopy(GROUP),'destination':copy.deepcopy(DESTINATION),'feedback_digest':'fixture-feedback-digest',
                   **copy.deepcopy(self.pins),'current_receipts':receipts}
        lock=root/'data/state/desktop-delivery.lock';lock.touch();self.lock=lock.open('rb');self.addCleanup(self.lock.close)
        self.enroll()

    def enroll(self,**changes):
        pin=write(self.root,'outputs/ft/delivery-manifest.json',{**self.base,**changes})
        self.store.cfg['desktop_delivery']['seasonal_master_first_try']={'revision':ft.ENROLLMENT,'enabled':True,'basis':BASIS,'manifest':pin}
        self.request={'revision':ft.REVISION,'manifest':pin,'config_sha256':desktop.sha(self.root/'config/workflow.json')}

    def drive_id(self,path):
        p=Path(path)
        if str(p) in self.ids:return self.ids[str(p)]
        if p.parent==self.leaf and p.is_file() and not p.is_symlink():return 'drive-'+p.name
        raise OSError('Google Drive file identity unavailable: '+str(p))

    def run_gm(self,request=None):return gm.run(self.store,request or self.request,desktop_lock=self.lock)

    def assert_unchanged(self,extra_transfers=()):
        self.assertEqual(sorted(p.name for p in self.leaf.iterdir()),sorted(gm.filename(p) for p in gm.FORMATS))
        for p in gm.FORMATS:
            path=self.leaf/gm.filename(p);self.assertEqual((path.read_bytes(),path.stat().st_ino),(self.r4[p],self.inodes[p]))
        self.assertFalse((self.root/'data/state/desktop-staging').exists())
        with self.store.connect() as c:
            self.assertEqual(sorted(r[0] for r in c.execute('SELECT id FROM desktop_transfers')),sorted(['r4-'+p for p in gm.FORMATS]+list(extra_transfers)))

    def test_unreviewed_first_try_replaces_seven_current_files_in_place(self):
        real=desktop.write_file;seen=[]
        def write_then_validate(store,body):
            token=real(store,body)
            # Partial publish: pins already replaced by this request's own successors still validate.
            seen.append(len(gm.build(store,self.request)['assets']));return token
        with patch.object(desktop,'write_file',side_effect=write_then_validate):result=self.run_gm()
        self.assertEqual((result['status'],len(set(result['transfers'])),seen),('handed_to_drive',7,[7]*7))
        self.assertTrue(all(renderer.UNREVIEWED in a['known_defects'] for a in result['advisory']))
        exports={e['profile']:e for e in self.manifest['exports']}
        self.assertEqual(len(list(self.leaf.iterdir())),7)
        for p in gm.FORMATS:
            path=self.leaf/gm.filename(p)
            self.assertEqual((desktop.sha(path),path.stat().st_ino,self.drive_id(path)),
                             (exports[p]['native']['sha256'],self.inodes[p],self.base['current_receipts'][p]['remote_id']))
        with self.store.connect() as c:
            for p in gm.FORMATS:
                tid=c.execute('SELECT transfer_id FROM desktop_slots WHERE job=? AND slot=?',(DRAFT,gm.SLOT+p)).fetchone()[0]
                body=json.loads(c.execute('SELECT body FROM desktop_transfers WHERE id=?',(tid,)).fetchone()[0])
                self.assertEqual((body['generated_master_current'],body['generated_master_predecessor'],body['quality_pass_claimed'],
                                  body['qa_status'],body['remote_id'],body['previous']['sha256']),
                                 ('r4-'+p,None,False,'unreviewed',self.base['current_receipts'][p]['remote_id'],self.base['current_receipts'][p]['sha256']))
                self.assertEqual(tuple(c.execute('SELECT status,body FROM desktop_transfers WHERE id=?',('r4-'+p,)).fetchone()),
                                 ('cloud_verified',self.r4_bodies[p]))
        self.assertFalse((self.root/R4['path']).exists())
        again=self.run_gm()
        self.assertEqual((again['status'],again['transfers'],again['already_current']),('already_handed',[],[gm.SLOT+p for p in gm.FORMATS]))

    def test_foreign_successor_is_rejected_before_and_after_publication(self):
        foreign={'revision':ft.REVISION,'manifest':{'path':'outputs/other.json','sha256':'c'*64},'config_sha256':'d'*64}
        with self.store.connect() as c:
            c.execute('INSERT INTO desktop_transfers VALUES(?,?,?,?,?,?,?,?)',('foreign-square',DRAFT,gm.SLOT+'square','e'*64,'x','handed_to_drive',
                      json.dumps({'generated_master':foreign,'generated_master_current':'r4-square','remote_id':gm.OLD_REMOTE}),'2026-10-10T00:00:00+00:00'))
            c.execute('UPDATE desktop_slots SET transfer_id=? WHERE job=? AND slot=?',('foreign-square',DRAFT,gm.SLOT+'square'))
        with self.assertRaisesRegex(ValueError,'Foreign successor'):self.run_gm()
        self.assert_unchanged(['foreign-square'])
        self.fresh();self.run_gm()
        with self.store.connect() as c:
            tid=c.execute('SELECT transfer_id FROM desktop_slots WHERE job=? AND slot=?',(DRAFT,gm.SLOT+'feed')).fetchone()[0]
            body=json.loads(c.execute('SELECT body FROM desktop_transfers WHERE id=?',(tid,)).fetchone()[0])
            c.execute('UPDATE desktop_transfers SET body=? WHERE id=?',(json.dumps({**body,'generated_master':foreign}),tid))
        with self.assertRaisesRegex(ValueError,'Foreign successor'):gm.build(self.store,self.request)

    def test_missing_current_slot_fails_before_any_write(self):
        for profile in ('square','story'):
            with self.subTest(profile):
                self.fresh()
                with self.store.connect() as c:c.execute('DELETE FROM desktop_slots WHERE job=? AND slot=?',(DRAFT,gm.SLOT+profile))
                with self.assertRaisesRegex(ValueError,'Current generated-master slots'):self.run_gm()
                self.assert_unchanged()

    def test_wrong_source_binding_attempt_receipt_or_hash_fails_before_any_write(self):
        def reuse_fingerprint():
            binding={**BINDING,'existing_master':self.pins['master']}
            self.store.cfg['production_scope']['exceptions'][gm.PARENT]=binding;self.enroll(scope_binding=binding)
        def shift_crop():
            em=json.loads((self.root/self.pins['export_manifest']['path']).read_text());box=em['exports'][0]['geometry']['crop_box_pixels']
            em['exports'][0]['geometry']['crop_box_pixels']=[box[0]+1,box[1],box[2]+1,box[3]]
            self.enroll(export_manifest=write(self.root,'outputs/ft/exports-shifted.json',em))
        receipts=lambda:{**self.base['current_receipts'],'feed':{**self.base['current_receipts']['feed'],'body_digest':'0'*64}}
        cases=(('master bytes',lambda:(self.root/self.pins['master']['path']).write_bytes(b'tampered'),'pinned bytes changed'),
               ('sketch copy bytes',lambda:(self.root/self.inputs[1]['path']).write_bytes(b'tampered'),'pinned bytes changed'),
               ('root binding',lambda:self.store.cfg['production_scope']['exceptions'][gm.PARENT].update(route='other-route'),'Root exception binding changed'),
               ('r4 fingerprint reused',reuse_fingerprint,'must differ'),
               ('attempt not completed',lambda:write(self.root,ft.REGISTRY,registry(self.pins,status='authorized')),'attempt registry'),
               ('attempt missing',lambda:write(self.root,ft.REGISTRY,{'revision':'first-try-generation-attempts-r1','attempts':[]}),'attempt registry'),
               ('authority consumed twice',lambda:write(self.root,ft.REGISTRY,registry(self.pins,{'job':DRAFT,'role':gm.ROLE,'request_id':'img-other','status':'completed',
                   'additional_generation_authorization':self.pins['additional_authority'],'master_sha256':'1'*64})),'attempt registry'),
               ('authority job',lambda:self.enroll(additional_authority=write(self.root,'data/references/ft/authority-other.json',{**self.authority,'job':'other'})),'explicit user authority'),
               ('creator receipt master',lambda:self.enroll(creator_receipt=write(self.root,'data/references/ft/creator-other.json',
                   creator(self.pins,self.inputs,output_master_sha256='0'*64))),'Creator receipt'),
               ('prompt over 150 words',lambda:self.enroll(prompt=write(self.root,'data/references/ft/prompt-long.txt',b'word '*151)),'Executed prompt'),
               ('export native bytes',lambda:(self.root/self.manifest['exports'][1]['native']['path']).write_bytes(b'tampered'),'pinned bytes changed'),
               ('shifted crop',shift_crop,'genuine centered crop'),
               ('current receipt pin',lambda:self.enroll(current_receipts=receipts()),'Pinned current receipt changed'),
               ('destination leaf',lambda:self.enroll(destination={**DESTINATION,'route':{**DESTINATION['route'],'id':'another-leaf'}}),'Exact authenticated row-86 leaf'),
               ('stale config',lambda:write(self.root,'config/workflow.json',b'{"changed": true}'),'config changed'),
               ('enrollment drift',lambda:self.store.cfg['desktop_delivery']['seasonal_master_first_try'].update(enabled=False),'enrollment absent or changed'))
        for name,mutate,message in cases:
            with self.subTest(name):
                self.fresh();mutate()
                with self.assertRaisesRegex(ValueError,message):self.run_gm()
                self.assert_unchanged()

    def test_request_shapes_are_exclusive(self):
        mixed={**self.request,'recipe':self.request['manifest'],'signature':'0'*64}
        legacy_with_revision={'recipe':self.request['manifest'],'signature':'0'*64,'config_sha256':self.request['config_sha256'],'revision':gm.REVISION}
        unknown_revision={**self.request,'revision':'seasonal-master-first-try-request-r2'}
        for name,request,message in (('mixed shapes',mixed,'Exact seasonal first-try request'),
                                     ('legacy plus revision',legacy_with_revision,'Exact generated-master request'),
                                     ('unknown revision',unknown_revision,'Exact generated-master request')):
            with self.subTest(name):
                with self.assertRaisesRegex(ValueError,message):self.run_gm(request)
                self.assert_unchanged()

    def test_exports_are_genuine_centered_crops_outside_logo(self):
        master=self.template/self.pins['master']['path']
        with Image.open(master) as im:size=im.size
        self.assertEqual(([e['profile'] for e in self.manifest['exports']],self.manifest['quality_pass_claimed']),(list(gm.FORMATS),False))
        for e in self.manifest['exports']:
            with self.subTest(e['profile']):
                w,h=e['native']['dimensions'];self.assertEqual(e['geometry'],crop_geometry(size,[w,h]))
                layout=json.loads((self.template/e['layout']['path']).read_text());b=layout['visible_bounds']
                self.assertIn(layout['anchor'],ANCHORS);self.assertEqual(e['logo_anchor'],layout['anchor'])
                with Image.open(self.template/e['native']['path']) as im:native=im.convert('RGB')
                expected=image_crop_frame(master,e['geometry']).convert('RGB');self.assertEqual(native.size,(w,h))
                for image in (native,expected):ImageDraw.Draw(image).rectangle((b[0]-1,b[1]-1,b[2]+1,b[3]+1),fill=(0,0,0))
                self.assertIsNone(ImageChops.difference(native,expected).getbbox())
                with Image.open(self.template/e['mobile']['path']) as m:self.assertEqual(list(m.size),e['mobile']['dimensions'])
                self.assertEqual((e['quality_pass_claimed'],e['visual_review_performed'],e['quality_status']),(False,False,'unreviewed'))
                self.assertTrue({renderer.UNREVIEWED,renderer.UNMEASURED}<=set(e['known_defects']))

    def test_renderer_refuses_reused_output_or_unregistered_attempt(self):
        spec_path=self.root/'data/references/ft/spec.json'
        with self.assertRaisesRegex(ValueError,'Fresh immutable'):renderer.render(spec_path,root=self.root)
        write(self.root,'data/references/ft/spec.json',{**self.spec,'output_dir':'outputs/ft/exports-again'})
        write(self.root,ft.REGISTRY,registry(self.pins,status='authorized'))
        with self.assertRaisesRegex(ValueError,'attempt registry'):renderer.render(spec_path,root=self.root)
        self.assertFalse((self.root/'outputs/ft/exports-again').exists())


if __name__=='__main__':unittest.main()

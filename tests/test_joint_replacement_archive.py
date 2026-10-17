"""r2 successor-bound obsolete-folder archive (AGENTS r135 joint replacement). Tempdirs only.

The successor is a real joint jewelry row child: one complete 35-slot ordinary family (five photographs x
seven formats) enrolled through the live first-try enrollment. Every member passes the real
first_try_delivery.current_job / recheck_before_write authority, including the real row_product_group
and source-binding checks. Only I/O leaves are faked: the workbook snapshot and effective-production
reader (test-owned mutable state), DriveFS IDs and the cryptographic image-request replay, which here
re-reads the pinned binding and contract bytes.
"""
import fcntl
import functools
import hashlib
import json
import shutil
import sqlite3
import sys
import tempfile
import unittest
from contextlib import closing
from datetime import date, datetime
from pathlib import Path
from unittest.mock import patch
import openpyxl
REPO=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(REPO/'scripts'))
import obsolete_schedule_archive as archive
import desktop_delivery as desktop
import drive_delivery as dd
import first_try_delivery as ftd
from folder_names import folder_names, product_folder_name

PROFILES=('square','feed','feed-4x5','story','landscape','collage-left','collage-wide')
ROLES=('hero','studio','extra','studio_alt','studio_fifth')
COUNT=35
JOB='2026-10-21-midday--bvlgari-b-zero1-serpenti-viper'
PARENT='2026-10-21-midday'
OLD=('2026-10-21-midday--b-zero1-359730','2026-10-21-midday--serpenti-viper-362421')
TAB='Posting Schedule'
# The current source header, raw at row 4 of the source tab (Graphic Task with its trailing space).
HEADER=('Date','Day','Post Slot','Graphic Task ','Product / Topic','Content Type','Marketer Action','Graphic Designer Task','Boost?','Post Time','Primary Goal','Status')


def sheet_row(day,slot,task,product):
    return [day,day.strftime('%A'),slot,task,product,'Buying Guide','Publish.','Create.','NO','12:00 PM','Awareness','Planned']


def write_workbook(path,rows):
    book=openpyxl.Workbook();sheet=book.active;sheet.title=TAB;sheet.cell(1,1,'Title')
    for c,h in enumerate(HEADER,1):sheet.cell(4,c,h)
    for r,values in rows.items():
        for c,v in enumerate(values,1):
            if v is not None:sheet.cell(r,c,v)
    book.save(path);book.close()


def identity(model,variant,stones):
    facts={'brand':'BVLGARI','model':model,'variant':variant,'size':'standard','material':'18 kt yellow gold','color':'yellow gold','stones':stones}
    return {'product_type':'jewelry','identity':{k:{'value':v} for k,v in facts.items()},'jewelry_configuration':{'kind':'necklace'},'references':[]}


class Store:
    def __init__(self,root):self.root=root
    def inputs(self):
        return json.loads((self.root/'data/queue.json').read_text()),json.loads((self.root/'config/workflow.json').read_text())
    def evidence(self,job):
        return json.loads((self.root/'data/state/reviews'/f'{job}.json').read_text())


class SuccessorArchiveTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup);self.root=Path(self.tmp.name)
        self.base=self.root/'mount';self.base.mkdir();self.source=self.base/'source.xlsx'
        wed=datetime(2026,10,21)
        self.sheet={104:sheet_row(wed,'Morning','Quentin','Kayali Utopia Vanilla Coco | 21 (100 ml)'),
                    105:sheet_row(wed,'Midday','Quentin','Bvlgari — B.zero1 and Serpenti'),
                    106:sheet_row(wed,'Evening','Simon','Kayali - lovefest burning Cherry | 48')}
        write_workbook(self.source,self.sheet)
        for d in ('data/state/first-try-manifests','data/state/reviews','data/contracts','data/bindings','config','docs','outputs/joint'):
            (self.root/d).mkdir(parents=True,exist_ok=True)
        shutil.copyfile(REPO/ftd.AUTH['path'],self.root/ftd.AUTH['path'])
        self.ids={self.base:dd.ROOT_ID}
        lead,second=identity('B.zero1','359730','none'),identity('Serpenti Viper','362421','none')
        self.group={'revision':'row-product-group-r1','parent_job':PARENT,'members':[
            {'id':'b-zero1-359730','product':'BVLGARI B.zero1 necklace 359730','identity':lead},
            {'id':'serpenti-viper-362421','product':'BVLGARI Serpenti Viper necklace 362421','identity':second}]}
        product='BVLGARI B.zero1 and Serpenti Viper necklaces'
        self.raw={'id':JOB,'date':'2026-10-21','slot':'midday','product':product,'product_type':'jewelry','source_row':105,'brief_revision':'brief-1',
                  'source_sha256':desktop.sha(self.source),'parent_job_id':PARENT,'source_assignment':{'raw_assignment':'Quentin'},
                  'product_selection':{'members':[{'slug':m['id'],'product':m['product']} for m in self.group['members']]}}
        (self.root/'data/queue.json').write_text(json.dumps({'jobs':[self.raw]}))
        (self.root/'data/state/folder-routes.json').write_text('{"routes":{}}')
        self.review={'product_name':product,'jewelry_identity':lead,'row_product_group':self.group}
        self.review_path=self.root/'data/state/reviews'/f'{JOB}.json';self.review_path.write_text(json.dumps(self.review))
        # Live workbook row and effective production: mutable test state behind the snapshot readers.
        self.live={JOB:{k:self.raw[k] for k in ('id','date','slot','product','source_row','brief_revision')}}
        self.effective={'ordinary':{JOB}}
        names=folder_names(date(2026,10,21))
        self.route={'id':'newleaf','parent_id':'day','level':'product','product_type':'jewelry','product_name':product}
        leaf_names=names+[product_folder_name(self.raw,product)]
        here=self.base;chain=[]
        for name,i in zip(leaf_names,['posts','month','week','day','newleaf']):
            here=here/name;here.mkdir();self.ids[here]=i;chain.append({'name':name,'id':i})
        self.leaf=here;self.day=here.parent
        self.db=self.root/'data/state/dashboard.sqlite3'
        with closing(sqlite3.connect(self.db)) as c:
            c.execute('CREATE TABLE desktop_transfers(id TEXT PRIMARY KEY,job TEXT,slot TEXT,sha256 TEXT,signature TEXT,status TEXT,body TEXT,updated TEXT)')
            c.execute('CREATE TABLE desktop_slots(job TEXT,slot TEXT,transfer_id TEXT,PRIMARY KEY(job,slot))')
            c.commit()
        self.entries=[self._old(OLD[0],'bzero','02 - Midday - BVLGARI B.zero1 necklace 359730 - 21-10-2026'),
                      self._old(OLD[1],'viper','02 - Midday - BVLGARI Serpenti Viper necklace 362421 - 21-10-2026')]
        # One source-bound contract, binding and master per photograph role.
        bindings={}
        for role in ROLES:
            master=hashlib.sha256(f'master-{role}'.encode()).hexdigest()
            contract={'job':JOB,'role':role,'product':product,'product_type':'jewelry','jewelry_identity':lead,'row_product_group':self.group,
                      'source_schedule_binding':{'job':JOB,'source_row':105,'brief_revision':'brief-1','source_sha256':desktop.sha(self.source),'source_file_id':'source'}}
            cp=self.root/f'data/contracts/{role}.json';cp.write_text(json.dumps(contract))
            bp=self.root/f'data/bindings/{role}.json'
            bp.write_text(json.dumps({'contract':{'path':str(cp.relative_to(self.root)),'sha256':desktop.sha(cp)},'master_sha256':master}))
            bindings[role]=({'path':str(bp.relative_to(self.root)),'sha256':desktop.sha(bp)},{'path':f'outputs/masters/{role}.png','sha256':master})
        self.signature=dd.digest({'raw':self.raw,'route':self.route})
        exports=[];members=[];self.bodies=[]
        for n,(role,profile) in enumerate((r,p) for r in ROLES for p in PROFILES):
            slot=f'{role}:{profile}';name=f'{n:02d} - {role} {profile}.png';data=f'new{n}'.encode()
            out=self.root/f'outputs/joint/{n:02d}.png';out.write_bytes(data)
            p=self.leaf/name;p.write_bytes(data);self.ids[p]=f'new-{n}';digest=desktop.sha(p);tid=f'tnew{n}';aid=f'{JOB}-{role}-firsttry-{profile}'
            binding,source=bindings[role]
            exports.append({'asset_id':aid,'job':JOB,'role':role,'export_profile':profile,'slot':slot,'path':str(out.relative_to(self.root)),'sha256':digest,'bytes':len(data),
                            'source':source,'generation_binding':binding,'known_defects':[],'quality_pass_claimed':False})
            members.append({'slot':slot,'transfer_id':tid,'transfer_signature':self.signature,'remote_id':f'new-{n}','sha256':digest,'bytes':len(data),'destination_name':name})
            self.bodies.append((tid,slot,digest,{'job':JOB,'asset_id':aid,'slot':slot,'sha256':digest,'signature':self.signature,'source':str(out),'destination':str(p),
                            'destination_name':name,'parent_id':'newleaf','remote_id':f'new-{n}','bytes':len(data),'quality_pass_claimed':False,'known_defects':[],
                            'cloud_readback':{'metadata':{'structuredContent':{'id':f'new-{n}','title':name,'size':str(len(data)),'parent_ids':['newleaf']}}}}))
        exports.append({'asset_id':'other','job':'other','role':'hero','export_profile':'square','slot':'hero:square','sha256':'0'*64,'bytes':1})
        mpath=self.root/'data/state/first-try-manifests/joint.json';mpath.write_text(json.dumps({'revision':ftd.REVISION,'authorization':ftd.AUTH,'exports':exports}))
        self.manifest_desc={'path':'data/state/first-try-manifests/joint.json','sha256':desktop.sha(mpath)}
        for tid,slot,digest,body in self.bodies:
            body['first_try_delivery']={'revision':ftd.REVISION,'manifest':self.manifest_desc,'authorization':ftd.AUTH}
            self._row(tid,JOB,slot,digest,self.signature,'cloud_verified',body,slot_owner=True)
        self.epath=self.root/archive.ENROLLMENT_PATH
        self.epath.write_text(json.dumps({'revision':'first-try-delivery-enrollment-r1','manifest':self.manifest_desc}))
        leaf_rel=str(self.leaf.relative_to(self.base))
        self.successor={'revision':archive.SUCCESSOR_PROOF,'job':JOB,'required_member_count':COUNT,'required_slots':[x['slot'] for x in members],
            'leaf':{'id':'newleaf','relative_path':leaf_rel,'chain':chain},'members':members,
            'enrollment':{'path':archive.ENROLLMENT_PATH,'sha256':desktop.sha(self.epath)},'manifest':self.manifest_desc}
        self.m={'revision':archive.SUCCESSOR_REVISION,'archive_base':'Superseded Schedule','archive_date':'2026-10-15','source_file_id':'source','source_sha256':desktop.sha(self.source),
            'account_root':str(self.base),'delivery_root':str(self.base),'queue_sha256':desktop.sha(self.root/'data/queue.json'),
            'routes_sha256':desktop.sha(self.root/'data/state/folder-routes.json'),'entries':self.entries,'successor':self.successor}
        self.cfg={'source_file_id':'source','source_tab':TAB,'product_mappings':{},'formats_approved':True,'automatic_upload_enabled':True,'desktop_delivery':{'enabled':True,'account_root':str(self.base),'delivery_root':str(self.base),
            'verified_chains':{JOB:chain},
            'obsolete_schedule_archive':{'enabled':True,'id':'grant','basis':'Actual user instruction','expires_at':'2099-01-01T00:00:00+00:00','manifest':{'path':'unused','sha256':'b'*64}}}}
        (self.root/'config/workflow.json').write_text(json.dumps(self.cfg))
        self.store=Store(self.root)
        def ident(p):
            p=Path(p)
            if p in self.ids:return self.ids[p]
            arch=self.base/'Superseded Schedule/2026-10-15'
            if p.is_relative_to(arch):return self.ids.get(self.base/p.relative_to(arch),'unknown')
            return 'unknown'
        def verify_chain(binding,root=None,master_path=None,expected_master_sha256=None):
            # Stand-in for the request replay: re-reads the pinned binding and its pinned contract bytes.
            b=json.loads(Path(binding).read_text())
            if b['master_sha256']!=expected_master_sha256:raise ValueError('Generation master differs')
            return {**json.loads(ftd.pin(root,b['contract']).read_text()),'master_sha256':expected_master_sha256,
                    'contract':json.loads(ftd.pin(root,b['contract']).read_text())}
        snapshot=lambda source,cfg,jobs:{'expected':{j['id']:self.live.get(j['id'],{}) for j in jobs},'held_dates':[]}
        def expand(q,c):
            # Stand-in for the r136 joint expansion: the parent row becomes its one pinned joint child.
            return {**q,'jobs':[{**j,'id':JOB,'parent_job_id':PARENT,'brief_revision':'brief-1'} if j.get('id')==PARENT else j for j in q['jobs']]}
        self.route_map={JOB:self.route}
        classify=lambda eff,job:('ordinary',None) if job in eff['ordinary'] else ('held',None)
        for target,value in [('desktop_delivery.config_paths',lambda cfg:(self.base,self.source)),('desktop_delivery.drive_id',ident),
                             ('desktop_delivery.destination',functools.partial(desktop.destination,id_reader=ident)),
                             ('historical_logo_corrections.read',lambda root,desc:self.m),
                             ('read_schedule.expand_multi_perfume_jobs',expand),('migrate_folder_order.exclusive_rename',lambda a,b:a.rename(b)),
                             ('folder_names.resolve_route',lambda routes,j,cfg,**kw:dict(self.route_map[j['id']]) if j.get('id') in self.route_map else None),
                             ('assignment_delivery_source.snapshot',snapshot),('production_scope.load_effective',lambda root:(self.effective,None)),
                             ('production_scope.classify',classify),('image_request.verify_chain',verify_chain)]:
            pp=patch(target,value);pp.start();self.addCleanup(pp.stop)
        lock=(self.root/'data/state/desktop-delivery.lock').open('a');self.addCleanup(lock.close)
        fcntl.flock(lock,fcntl.LOCK_EX);self.lock=lock

    def _row(self,tid,job,slot,digest,sig,status,body,slot_owner=False):
        with closing(sqlite3.connect(self.db)) as c:
            c.execute('INSERT OR REPLACE INTO desktop_transfers VALUES(?,?,?,?,?,?,?,?)',(tid,job,slot,digest,sig,status,json.dumps(body),'t'))
            if slot_owner:c.execute('INSERT OR REPLACE INTO desktop_slots VALUES(?,?,?)',(job,slot,tid))
            c.commit()

    def _old(self,job,key,name):
        folder=self.day/name;folder.mkdir();f=folder/'01-hero.png';f.write_bytes(('old'+key).encode())
        self.ids[folder]=key;self.ids[f]=key+'-file';digest=desktop.sha(f);size=f.stat().st_size
        self._row('t'+key,job,'hero:square',digest,'sig'+key,'cloud_verified',
                  {'job':job,'slot':'hero:square','signature':'sig'+key,'destination':str(f),'parent_id':key,'remote_id':key+'-file','sha256':digest,'bytes':size,
                   'cloud_readback':{'metadata':{'structuredContent':{'id':key+'-file','title':'01-hero.png','size':str(size),'parent_ids':[key]}}}})
        rel=str(folder.relative_to(self.base))
        return {'id':key,'job':job,'name':name,'parent_id':'day','source_relative_path':rel,
                'archive_relative_path':'Superseded Schedule/2026-10-15/'+rel,
                'source_chain':[{'name':n,'id':i} for n,i in zip(rel.split('/'),['posts','month','week','day',key])],
                'files':[{'relative_path':'01-hero.png','slot':'hero:square','id':key+'-file','sha256':digest,'bytes':size,'transfer_receipt_ids':['t'+key],'transfer_signature':'sig'+key}]}

    def _update_body(self,tid,fn,status=None):
        with closing(sqlite3.connect(self.db)) as c:
            body=json.loads(c.execute('SELECT body FROM desktop_transfers WHERE id=?',(tid,)).fetchone()[0]);fn(body)
            c.execute('UPDATE desktop_transfers SET body=? WHERE id=?',(json.dumps(body),tid))
            if status:c.execute('UPDATE desktop_transfers SET status=? WHERE id=?',(status,tid))
            c.commit()

    def run_archive(self,dry=False):return archive.run(self.store,self.cfg,dry_run=dry)
    def old_paths(self):return [self.base/e['source_relative_path'] for e in self.entries]
    def assert_unmoved(self):
        for p in self.old_paths():self.assertTrue(p.is_dir(),p)
        self.assertFalse((self.base/'Superseded Schedule').exists())

    # Valid path.
    def test_dry_run_reports_successor_and_moves_nothing(self):
        r=self.run_archive(True)
        self.assertEqual((r['status'],r['folders'],r['files'],r['successor']['members']),('dry_run',2,2,COUNT));self.assert_unmoved()

    def test_move_to_explicit_date_preserves_ids_history_and_successor(self):
        with closing(sqlite3.connect(self.db)) as c:before_rows=c.execute('SELECT * FROM desktop_transfers ORDER BY id').fetchall()
        r=self.run_archive();self.assertEqual(r['status'],'completed')
        for e in self.entries:
            moved=self.base/e['archive_relative_path'];self.assertEqual((moved/'01-hero.png').read_bytes(),('old'+e['id']).encode())
            self.assertFalse((self.base/e['source_relative_path']).exists())
        self.assertEqual(len(list(self.leaf.iterdir())),COUNT)
        with closing(sqlite3.connect(self.db)) as c:self.assertEqual(c.execute('SELECT * FROM desktop_transfers ORDER BY id').fetchall(),before_rows)
        journal=json.loads(Path(r['receipt']).read_text())
        self.assertEqual(journal['revision'],archive.SUCCESSOR_REVISION)
        self.assertEqual(journal['entries']['bzero']['successor_proof']['leaf_id'],'newleaf')
        with self.assertRaises(ValueError):archive.deny_archived_target(self.root,self.old_paths()[0]/'01-hero.png')
        archive.deny_archived_target(self.root,self.leaf/'00.png')  # successor stays writable
        self.assertEqual(self.run_archive()['status'],'completed')  # idempotent recovery

    def test_detail_alias_family_is_the_same_complete_family(self):
        plans=archive.ordinary_family_plans()
        self.assertIn(frozenset(self.successor['required_slots']),plans)
        self.assertIn(frozenset(s.replace('studio:','detail:') for s in self.successor['required_slots']),plans)

    def test_postrename_crash_recovered(self):
        import migrate_folder_order
        def crash(a,b):a.rename(b);raise OSError('simulated crash')
        with patch.object(migrate_folder_order,'exclusive_rename',crash):
            with self.assertRaises(OSError):self.run_archive()
        self.assertEqual(self.run_archive()['status'],'completed')
        for e in self.entries:self.assertTrue((self.base/e['archive_relative_path']).is_dir())

    def test_requires_held_desktop_lock(self):
        fcntl.flock(self.lock,fcntl.LOCK_UN)
        with self.assertRaisesRegex(ValueError,'desktop lock'):self.run_archive()
        self.assert_unmoved()

    def test_r1_prefix_still_fixed(self):
        self.m['revision']=archive.REVISION
        # r1 history keeps its unscoped legacy read, which refuses the current Graphic Task header.
        with self.assertRaisesRegex(ValueError,'Source columns changed'):self.run_archive(True)
        with patch('read_schedule.read_schedule',lambda source,cfg:{'jobs':[]}):
            with self.assertRaisesRegex(ValueError,'hierarchy'):self.run_archive(True)

    def test_archive_path_must_match_bound_date(self):
        self.m['archive_date']='2026-10-16'
        with self.assertRaisesRegex(ValueError,'hierarchy'):self.run_archive(True)
        self.m['archive_date']='2026-13-40'
        with self.assertRaises(ValueError):self.run_archive(True)
        self.m['archive_base']='Facebook Posts'
        with self.assertRaisesRegex(ValueError,'explicit archive'):self.run_archive(True)

    # Fix 1: the actual live enrollment only.
    def test_arbitrary_copied_enrollment_rejected(self):
        copy=self.root/'data/state/historical-enrollment.json';shutil.copyfile(self.epath,copy)
        self.successor['enrollment']={'path':'data/state/historical-enrollment.json','sha256':desktop.sha(copy)}
        with self.assertRaisesRegex(ValueError,'live first-try enrollment'):self.run_archive(True)
        self.successor['enrollment']={'path':str(copy),'sha256':desktop.sha(copy)}
        with self.assertRaisesRegex(ValueError,'live first-try enrollment'):self.run_archive(True)

    def test_actual_enrollment_changed_to_exclude_successor_rejected(self):
        # The copied historical enrollment still matches the pin, but the real file now enrolls another manifest.
        other=self.root/'data/state/first-try-manifests/next.json'
        other.write_text(json.dumps({'revision':ftd.REVISION,'authorization':ftd.AUTH,'exports':[{'job':'other','slot':'hero:square'}]}))
        shutil.copyfile(self.epath,self.root/'data/state/historical-enrollment.json')
        self.epath.write_text(json.dumps({'revision':'first-try-delivery-enrollment-r1','manifest':{'path':str(other.relative_to(self.root)),'sha256':desktop.sha(other)}}))
        with self.assertRaisesRegex(ValueError,'exact live first-try enrollment'):self.run_archive(True)
        self.successor['enrollment']['sha256']=desktop.sha(self.epath)
        with self.assertRaisesRegex(ValueError,'stale'):self.run_archive(True)
        self.assert_unmoved()

    def test_symlinked_enrollment_rejected(self):
        copy=self.root/'data/state/historical-enrollment.json';shutil.copyfile(self.epath,copy)
        self.epath.unlink();self.epath.symlink_to(copy)
        with self.assertRaisesRegex(ValueError,'exact live first-try enrollment'):self.run_archive(True)

    # Fix 2: only the complete 35-slot ordinary family.
    def test_one_file_fake_completion_rejected(self):
        self.successor.update(required_member_count=1,required_slots=self.successor['required_slots'][:1],members=self.successor['members'][:1])
        with self.assertRaisesRegex(ValueError,'member count'):self.run_archive(True)

    def test_fake_35_nonordinary_slots_rejected(self):
        fake=[f'notes:square:with-{n}' for n in range(COUNT)]
        for x,s in zip(self.successor['members'],fake):x['slot']=s
        self.successor['required_slots']=fake
        with self.assertRaisesRegex(ValueError,'complete five-photograph'):self.run_archive(True)

    def test_mixed_studio_and_detail_spellings_rejected(self):
        slots=self.successor['required_slots'];slots[slots.index('studio:square')]='detail:square'
        next(x for x in self.successor['members'] if x['slot']=='studio:square')['slot']='detail:square'
        with self.assertRaisesRegex(ValueError,'complete five-photograph'):self.run_archive(True)

    def test_card_substituted_into_ordinary_slot_rejected(self):
        mpath=self.root/self.manifest_desc['path'];d=json.loads(mpath.read_text())
        d['exports'][0]['scent_card_design']='square-blur-r1';mpath.write_text(json.dumps(d))
        self._repin_manifest()
        with self.assertRaisesRegex(ValueError,'not an ordinary photograph'):self.run_archive(True)

    def _repin_manifest(self):
        mpath=self.root/self.manifest_desc['path'];self.manifest_desc['sha256']=desktop.sha(mpath)
        self.epath.write_text(json.dumps({'revision':'first-try-delivery-enrollment-r1','manifest':self.manifest_desc}))
        self.successor['enrollment']['sha256']=desktop.sha(self.epath)

    # Fix 3: current source/review authority, not just the same folder and transfer.
    def test_review_member_changed_while_folder_unchanged_rejected(self):
        self.review['row_product_group']['members'][1]['product']='BVLGARI Serpenti Viper necklace 999999'
        self.review_path.write_text(json.dumps(self.review))
        with self.assertRaisesRegex(ValueError,'row_product_group differs'):self.run_archive(True)
        self.assert_unmoved()

    def test_review_identity_changed_rejected(self):
        self.review['jewelry_identity']=identity('B.zero1','999999','none');self.review_path.write_text(json.dumps(self.review))
        with self.assertRaisesRegex(ValueError,'jewelry_identity differs'):self.run_archive(True)

    def test_live_source_row_changed_rejected(self):
        self.live[JOB]['product']='BVLGARI Divas Dream necklace'
        with self.assertRaisesRegex(ValueError,'Live assignment/row/brief differs'):self.run_archive(True)
        self.live[JOB]['product']=self.raw['product'];self.live[JOB]['brief_revision']='brief-2'
        with self.assertRaisesRegex(ValueError,'Live assignment/row/brief differs'):self.run_archive(True)

    def test_effective_production_excludes_successor_rejected(self):
        self.effective['ordinary']=set()
        with self.assertRaisesRegex(ValueError,'effective production'):self.run_archive(True)

    def test_queued_product_selection_changed_rejected_by_authority(self):
        # Called directly so the manifest's queue hash pin cannot be what refuses it.
        self.raw['product_selection']['members'][1]['product']='BVLGARI Serpenti Viper necklace 999999'
        (self.root/'data/queue.json').write_text(json.dumps({'jobs':[self.raw]}))
        with self.assertRaisesRegex(ValueError,'row_product_group members differ|review signature|Current row/route'):
            archive.verify_successor(self.store,self.base,self.successor,[self.raw],{},self.cfg,desktop)

    def test_generation_contract_changed_rejected(self):
        (self.root/'data/contracts/extra.json').write_text('{}')
        with self.assertRaisesRegex(ValueError,'Missing/changed pinned input'):self.run_archive(True)

    def test_local_source_export_changed_rejected(self):
        (self.root/'outputs/joint/03.png').write_bytes(b'changed')
        with self.assertRaisesRegex(ValueError,'Master switch/file changed'):self.run_archive(True)

    def test_transfer_from_other_manifest_rejected(self):
        self._update_body('tnew2',lambda b:b['first_try_delivery'].update(manifest={'path':'x','sha256':'c'*64}))
        with self.assertRaisesRegex(ValueError,'enrolled ordinary first-try member'):self.run_archive(True)

    # r132 weekly delivery: transfers pin the workflow-finished week subset or a release-week execution manifest.
    def _subset(self,today=date(2026,10,15)):
        import delivery_events,weekly_delivery_events as weekly
        ident=delivery_events.enrollment(self.root)
        with patch('delivery_events._delivered',return_value=False):groups,_=weekly.subsets(self.store,ident,today,{})
        d=groups['2026-10-19'];return {'path':str(Path(d['path']).resolve()),'sha256':d['sha256']}

    def _execution(self,subset,day=date(2026,10,19)):
        import weekly_delivery_events as weekly
        rows=json.loads(Path(subset['path']).read_text())['exports']
        d=weekly._execution(self.store,{'week_start':'2026-10-19','subset':subset},rows,day)
        return {'path':str(Path(d['path']).resolve()),'sha256':d['sha256']}

    def _variant(self,desc,change,name):
        body=json.loads(Path(desc['path']).read_text());change(body)
        p=self.root/'data/state/weekly-delivery-events'/name;p.write_text(json.dumps(body,indent=2,sort_keys=True))
        return {'path':str(p.resolve()),'sha256':desktop.sha(p)}

    def _point(self,desc,tids=None):
        for tid,*_ in self.bodies:
            if tids is None or tid in tids:self._update_body(tid,lambda b:b['first_try_delivery'].update(manifest=desc))

    def _enroll(self,manifest,indent=None):
        self.epath.write_text(json.dumps({'revision':'first-try-delivery-enrollment-r1','manifest':manifest},indent=indent))

    def test_weekly_subset_transfers_accepted(self):
        sub=self._subset();body=json.loads(Path(sub['path']).read_text())
        self.assertEqual([r['job'] for r in body['exports']],[JOB]*COUNT)  # 'other' is unresolved, never in a week
        self._point(sub)
        self.assertEqual(self.run_archive(True)['successor']['members'],COUNT)
        self.assertEqual(self.run_archive()['status'],'completed')

    def test_release_week_execution_transfers_accepted(self):
        sub=self._subset();self._point(self._execution(sub))
        self.assertEqual(self.run_archive(True)['successor']['members'],COUNT)

    def test_mixed_full_subset_and_execution_transfers_accepted(self):
        sub=self._subset();ex=self._execution(sub,date(2026,10,20))
        self._point(sub,{f'tnew{n}' for n in range(10,20)});self._point(ex,{f'tnew{n}' for n in range(20,COUNT)})
        self.assertEqual(self.run_archive()['status'],'completed')

    # r125 calendar_horizon, the rollback route: transfers pin a day subset or a day wake's execution manifest.
    def _day_subset(self,today=date(2026,10,15)):
        import delivery_events
        ident=delivery_events.enrollment(self.root)
        with patch('delivery_events._delivered',return_value=False):groups,_=delivery_events.subsets(self.store,ident,today,{})
        day,d=next((day,d) for day,d in groups.items() if JOB in Path(d['path']).read_text())
        return day,{'path':str(Path(d['path']).resolve()),'sha256':d['sha256']}

    def test_day_subset_and_day_wake_execution_transfers_accepted(self):
        import delivery_events
        day,sub=self._day_subset()
        rows=json.loads(Path(sub['path']).read_text())['exports']
        d=delivery_events._execution(self.store,{'posting_date':day,'subset':sub},rows)
        ex={'path':str(Path(d['path']).resolve()),'sha256':d['sha256']}
        self._point(sub,{f'tnew{n}' for n in range(10,20)});self._point(ex,{f'tnew{n}' for n in range(20,COUNT)})
        self.assertEqual(self.run_archive(True)['successor']['members'],COUNT)
        self.assertEqual(self.run_archive()['status'],'completed')

    def test_day_manifest_outside_the_successor_week_refused(self):
        day,sub=self._day_subset()
        body=json.loads(Path(sub['path']).read_text());body['derived_from']['posting_date']='2026-10-30'
        p=Path(sub['path']).with_name('outside.json');p.write_text(json.dumps(body,indent=2,sort_keys=True))
        moved={'path':str(p.resolve()),'sha256':desktop.sha(p)}
        self._point(moved,{'tnew7'})
        with self.assertRaisesRegex(ValueError,'lineage|outside the successor week'):self.run_archive(True)
        self.assert_unmoved()

    def test_subset_from_stale_enrollment_refused(self):
        self._enroll(self.manifest_desc,indent=2);sub=self._subset();self._enroll(self.manifest_desc)
        self.assertEqual(desktop.sha(self.epath),self.successor['enrollment']['sha256'])
        self._point(sub,{'tnew7'})
        with self.assertRaisesRegex(ValueError,'enrolled ordinary first-try member: .*lineage'):self.run_archive(True)
        self.assert_unmoved()

    def test_subset_of_other_parent_manifest_refused(self):
        mpath=self.root/self.manifest_desc['path'];d=json.loads(mpath.read_text())
        other=self.root/'data/state/first-try-manifests/other.json';other.write_text(json.dumps(d,indent=1))
        self._enroll({'path':str(other.relative_to(self.root)),'sha256':desktop.sha(other)});sub=self._subset();self._enroll(self.manifest_desc)
        self._point(sub)
        with self.assertRaisesRegex(ValueError,'lineage'):self.run_archive(True)

    def test_subset_member_mutated_refused(self):
        sub=self._subset()
        for n,(field,value) in enumerate((('known_defects',['rewritten']),('sha256','d'*64),('asset_id','other-asset'))):
            with self.subTest(field=field):
                bad=self._variant(sub,lambda b:b['exports'][3].update({field:value}),f'mutated-{n}.json')
                self._point(bad)
                with self.assertRaisesRegex(ValueError,'enrolled ordinary first-try member'):self.run_archive(True)
        self._point(sub);self.run_archive(True)  # restored

    def test_subset_wrong_week_refused(self):
        sub=self._subset()
        self._point(self._variant(sub,lambda b:b['derived_from'].update(week_start='2026-10-26'),'wrong-week.json'))
        with self.assertRaisesRegex(ValueError,'lineage'):self.run_archive(True)

    def test_subset_replaced_header_refused(self):
        sub=self._subset()
        self._point(self._variant(sub,lambda b:b.update(note='replaced'),'header.json'))
        with self.assertRaisesRegex(ValueError,'header'):self.run_archive(True)
        ex=self._execution(sub)
        self._point(self._variant(ex,lambda b:b.update(note='replaced'),'exec-header.json'))
        with self.assertRaisesRegex(ValueError,'pinned weekly subset'):self.run_archive(True)

    def test_execution_wrong_subset_pin_refused(self):
        sub=self._subset();ex=self._execution(sub)
        self._point(self._variant(ex,lambda b:b['derived_from']['subset'].update(sha256='e'*64),'exec-pin.json'))
        with self.assertRaisesRegex(ValueError,'Missing/changed pinned input'):self.run_archive(True)
        # An execution bound to a mutated (re-pinned) subset is refused by the subset lineage.
        bad=self._variant(sub,lambda b:b['exports'][0].update(known_defects=['x']),'bad-sub.json')
        self._point(self._variant(ex,lambda b:b['derived_from'].update(subset=bad),'exec-badsub.json'))
        with self.assertRaisesRegex(ValueError,'enrolled ordinary first-try member'):self.run_archive(True)

    def test_execution_lineage_and_date_bounded(self):
        sub=self._subset();ex=self._execution(sub)
        for name,change in (('date',lambda b:b['derived_from'].update(execution_date='2026-11-30')),
                            ('extra',lambda b:b['derived_from'].update(attested=True)),
                            ('member',lambda b:b['exports'][0].update(sha256='d'*64))):
            with self.subTest(name=name):
                self._point(self._variant(ex,change,f'exec-{name}.json'))
                with self.assertRaisesRegex(ValueError,'enrolled ordinary first-try member'):self.run_archive(True)

    # Existing successor receipt/DriveFS checks.
    def test_successor_not_cloud_verified_rejected(self):
        with closing(sqlite3.connect(self.db)) as c:c.execute("UPDATE desktop_transfers SET status='handed_to_drive' WHERE id='tnew3'");c.commit()
        with self.assertRaisesRegex(ValueError,'cloud_verified'):self.run_archive()
        self.assert_unmoved()

    def test_successor_slot_owner_changed_rejected(self):
        with closing(sqlite3.connect(self.db)) as c:c.execute("UPDATE desktop_slots SET transfer_id='tnew4' WHERE transfer_id='tnew3'");c.commit()
        with self.assertRaisesRegex(ValueError,'slot owner'):self.run_archive()

    def test_extra_current_successor_slot_rejected(self):
        self._row('textra',JOB,'celebrity:square','c'*64,'s','cloud_verified',{},slot_owner=True)
        with self.assertRaisesRegex(ValueError,'slot set'):self.run_archive()

    def test_successor_readback_parent_mismatch_rejected(self):
        self._update_body('tnew0',lambda b:b['cloud_readback']['metadata']['structuredContent'].update(parent_ids=['elsewhere']))
        with self.assertRaisesRegex(ValueError,'cloud readback'):self.run_archive()

    def test_successor_bytes_changed_rejected(self):
        name=self.successor['members'][5]['destination_name'];(self.leaf/name).write_bytes(b'changed')
        with self.assertRaisesRegex(ValueError,'Successor DriveFS'):self.run_archive()

    def test_successor_drive_id_changed_rejected(self):
        self.ids[self.leaf/self.successor['members'][5]['destination_name']]='other'
        with self.assertRaisesRegex(ValueError,'Successor DriveFS'):self.run_archive()

    def test_successor_missing_or_unknown_file_rejected(self):
        p=self.leaf/self.successor['members'][5]['destination_name'];data=p.read_bytes();p.unlink()
        with self.assertRaisesRegex(ValueError,'inventory'):self.run_archive()
        p.write_bytes(data);(self.leaf/'unknown.png').write_bytes(b'x')
        with self.assertRaisesRegex(ValueError,'inventory'):self.run_archive()

    def test_stale_enrollment_rejected(self):
        self.epath.write_text(json.dumps({'revision':'first-try-delivery-enrollment-r1','manifest':{'path':'x','sha256':'c'*64}}))
        with self.assertRaisesRegex(ValueError,'exact live first-try enrollment'):self.run_archive()
        self.successor['enrollment']['sha256']=desktop.sha(self.epath)
        with self.assertRaisesRegex(ValueError,'stale'):self.run_archive()

    def test_manifest_missing_successor_member_rejected(self):
        mpath=self.root/self.manifest_desc['path'];d=json.loads(mpath.read_text());d['exports']=d['exports'][1:];mpath.write_text(json.dumps(d))
        self._repin_manifest()
        with self.assertRaisesRegex(ValueError,'slot plan changed'):self.run_archive()

    def test_old_job_still_current_rejected(self):
        import read_schedule
        real=read_schedule.read_schedule
        def plus_old(*a,**kw):
            r=real(*a,**kw);r['jobs'].append({'id':OLD[0],'date':'2026-10-21'});return r
        with patch('read_schedule.read_schedule',plus_old):
            with self.assertRaisesRegex(ValueError,'still current'):self.run_archive()
        self.assert_unmoved()

    def test_successor_not_current_rejected(self):
        self.route['id']='otherleaf'
        with self.assertRaisesRegex(ValueError,'not current'):self.run_archive()

    def test_successor_overlapping_old_folder_rejected(self):
        self.successor['leaf']['id']=self.successor['leaf']['chain'][-1]['id']='bzero'
        with self.assertRaisesRegex(ValueError,'overlaps'):self.run_archive(True)
        self.successor['leaf']['id']=self.successor['leaf']['chain'][-1]['id']='newleaf'
        old=self.entries[0]['source_relative_path'];self.successor['leaf']['relative_path']=old
        self.successor['leaf']['chain'][-1]['name']=old.split('/')[-1]
        with self.assertRaisesRegex(ValueError,'overlaps archived folder'):self.run_archive(True)

    # Old folders.
    def test_unknown_file_in_old_folder_holds_move(self):
        (self.old_paths()[1]/'unknown.png').write_bytes(b'x')
        with self.assertRaisesRegex(ValueError,'inventory'):self.run_archive()
        self.assert_unmoved()

    # Fix 4: old history must be exact cloud_verified receipts with saved readback.
    def test_changed_old_receipt_signature_rejected(self):
        with closing(sqlite3.connect(self.db)) as c:c.execute("UPDATE desktop_transfers SET signature='rewritten' WHERE id='tbzero'");c.commit()
        with self.assertRaisesRegex(ValueError,'signature'):self.run_archive(True)

    def test_old_handed_status_rejected(self):
        self._update_body('tbzero',lambda b:None,status='handed_to_drive')
        with self.assertRaisesRegex(ValueError,'with cloud readback'):self.run_archive(True)
        self.assert_unmoved()

    def test_old_wrong_body_rejected(self):
        for key,value in (('bytes',999),('job','2026-10-21-midday'),('slot','hero:story')):
            with self.subTest(key=key):
                self._update_body('tviper',lambda b:b.update({key:value}))
                with self.assertRaisesRegex(ValueError,'with cloud readback'):self.run_archive(True)
                self._update_body('tviper',lambda b:b.update(bytes=len(b'oldviper'),job=OLD[1],slot='hero:square'))
        self.run_archive(True)  # restored

    def test_old_row_job_or_slot_mismatch_rejected(self):
        with closing(sqlite3.connect(self.db)) as c:c.execute("UPDATE desktop_transfers SET job='other' WHERE id='tviper'");c.commit()
        with self.assertRaisesRegex(ValueError,'with cloud readback'):self.run_archive(True)

    def test_old_cloud_metadata_mismatch_rejected(self):
        for change in ({'id':'other'},{'title':'renamed.png'},{'size':'1'},{'parent_ids':['day']}):
            with self.subTest(change=change):
                saved={}
                def apply(b,change=change):
                    meta=b['cloud_readback']['metadata']['structuredContent'];saved.update({k:meta[k] for k in change});meta.update(change)
                self._update_body('tbzero',apply)
                with self.assertRaisesRegex(ValueError,'with cloud readback'):self.run_archive(True)
                self._update_body('tbzero',lambda b:b['cloud_readback']['metadata']['structuredContent'].update(saved))
        self._update_body('tbzero',lambda b:b.pop('cloud_readback'))
        with self.assertRaisesRegex(ValueError,'with cloud readback'):self.run_archive(True)

    def test_old_file_requires_pinned_slot(self):
        del self.entries[0]['files'][0]['slot']
        with self.assertRaisesRegex(ValueError,'pinned slot'):self.run_archive(True)

    def test_r1_receipts_unchanged(self):
        # r1 still accepts a handed_to_drive receipt without readback.
        self._update_body('tbzero',lambda b:b.pop('cloud_readback'),status='handed_to_drive')
        e=self.entries[0];archive.verify_receipts(self.root,e,self.base/e['source_relative_path'])

    # Move boundary.
    def test_successor_change_at_move_boundary_prevents_second_move(self):
        original=archive.inventory;calls=[]
        def changed(path,*args):
            original(path,*args);calls.append(path)
            # Calls: planning 2; first folder pre-move, final, post-move (3-5); second folder pre-move 6, final 7.
            if len(calls)==7:
                self.review['row_product_group']['members'][1]['product']='BVLGARI Serpenti Viper necklace 999999'
                self.review_path.write_text(json.dumps(self.review))
        with patch.object(archive,'inventory',changed):
            with self.assertRaisesRegex(ValueError,'move boundary'):self.run_archive()
        self.assertTrue((self.base/self.entries[0]['archive_relative_path']).is_dir())
        self.assertTrue(self.old_paths()[1].is_dir())
        self.assertFalse((self.base/self.entries[1]['archive_relative_path']).exists())

    # Public `detail` is the studio photograph's canonical export spelling (first_try_delivery.asset).
    _ABSENT=object()
    def _detail_spelling(self,source_role='studio',spoof_role=None,spoof_source=None):
        """Rewrite the 35-member successor so the studio photograph exports as `detail:<profile>`, as real
        ordinary exports do, re-enrolling the manifest and re-pinning every transfer to it."""
        mpath=self.root/self.manifest_desc['path'];d=json.loads(mpath.read_text())
        for e in d['exports']:
            if e['job']!=JOB:continue
            if e['role'] in ('studio','detail'):
                e.update(role='detail',slot='detail:'+e['export_profile'])
                if source_role is self._ABSENT:e.pop('source_photo_role',None)
                else:e['source_photo_role']=source_role
            if e['role']==spoof_role:e['source_photo_role']=spoof_source
        mpath.write_text(json.dumps(d));self._repin_manifest()
        with closing(sqlite3.connect(self.db)) as c:
            c.execute('DELETE FROM desktop_slots WHERE job=?',(JOB,));c.execute('DELETE FROM desktop_transfers WHERE job=?',(JOB,));c.commit()
        for tid,slot,digest,body in self.bodies:
            body['slot']=slot=slot.replace('studio:','detail:');body['first_try_delivery']['manifest']=dict(self.manifest_desc)
            self._row(tid,JOB,slot,digest,self.signature,'cloud_verified',body,slot_owner=True)
        self.successor['required_slots']=[s.replace('studio:','detail:') for s in self.successor['required_slots']]
        for x in self.successor['members']:x['slot']=x['slot'].replace('studio:','detail:')
        return d

    def test_real_detail_exports_with_studio_source_role_accepted(self):
        d=self._detail_spelling()
        mine=[e for e in d['exports'] if e['job']==JOB]
        self.assertEqual(len(mine),COUNT)
        detail=[e for e in mine if e['role']=='detail']
        self.assertEqual(len(detail),7);self.assertTrue(all(e['source_photo_role']=='studio' for e in detail))
        self.assertFalse(any(e['role']=='studio' for e in mine))
        r=self.run_archive(True);self.assertEqual((r['status'],r['successor']['members']),('dry_run',COUNT))
        self.assertEqual(self.run_archive()['status'],'completed')
        for e in self.entries:self.assertTrue((self.base/e['archive_relative_path']).is_dir())

    def test_detail_without_source_role_still_accepted(self):
        self._detail_spelling(source_role=self._ABSENT)
        self.assertEqual(self.run_archive(True)['status'],'dry_run')

    def test_detail_with_other_source_role_rejected(self):
        for spoof in ('hero','extra','detail','studio_alt'):
            with self.subTest(spoof=spoof):
                self._detail_spelling(source_role=spoof)
                with self.assertRaisesRegex(ValueError,'not an ordinary photograph format: detail:'):self.run_archive(True)
                self.assert_unmoved()

    def test_non_detail_role_spoofing_source_role_rejected(self):
        for role,spoof in (('hero','studio'),('extra','hero'),('studio_alt','studio')):
            with self.subTest(role=role):
                self._detail_spelling(spoof_role=role,spoof_source=spoof)
                with self.assertRaisesRegex(ValueError,'not an ordinary photograph format: '+role+':'):self.run_archive(True)
                self._detail_spelling(spoof_role=role,spoof_source=role)  # restore the honest spelling
                self.assertEqual(self.run_archive(True)['status'],'dry_run')

    def test_studio_spelling_with_detail_source_role_rejected(self):
        mpath=self.root/self.manifest_desc['path'];d=json.loads(mpath.read_text())
        next(e for e in d['exports'] if e['job']==JOB and e['role']=='studio')['source_photo_role']='detail'
        mpath.write_text(json.dumps(d));self._repin_manifest()
        with self.assertRaisesRegex(ValueError,'not an ordinary photograph format: studio:'):self.run_archive(True)

    # r2 live schedule read: the real parser over the real Graphic Task header, scoped like production (r128).
    def _spy(self):
        import read_schedule
        real,calls=read_schedule.read_schedule,[]
        def spy(*a,**kw):calls.append(kw);return real(*a,**kw)
        pp=patch('read_schedule.read_schedule',spy);pp.start();self.addCleanup(pp.stop)
        return calls

    def _rewrite_sheet(self):
        write_workbook(self.source,self.sheet);self.m['source_sha256']=desktop.sha(self.source)

    def test_real_graphic_task_header_read_with_production_scope(self):
        import read_schedule
        with self.assertRaisesRegex(ValueError,'Source columns changed'):read_schedule.read_schedule(self.source,self.cfg)
        calls=self._spy();r=self.run_archive(True)
        self.assertEqual(r['status'],'dry_run')
        self.assertEqual(calls,[{'posting_dates':{'2026-10-21'},'excluded_graphic_tasks':{'Simon'},'required_graphic_task':'Quentin',
                                 'excluded_production_modes':{'real_original_footage'}}])
        scope=r['schedule_scope']
        self.assertEqual((scope['revision'],scope['posting_dates'],scope['required_graphic_task'],scope['skipped_assignments'],scope['live_jobs']),
                         (archive.SCOPED_READ,['2026-10-21'],'Quentin',1,2))
        live=read_schedule.read_schedule(self.source,{**self.cfg,'folder_routes':{}},posting_dates={'2026-10-21'},excluded_graphic_tasks={'Simon'},
                                         required_graphic_task='Quentin',excluded_production_modes={'real_original_footage'})
        self.assertEqual(live['delivery_header_projection']['raw_header'],'Graphic Task ')
        self.assertEqual([(x['source_row'],x['reason']) for x in live['skipped_assignments']],
                         [(106,'explicit_user_instruction_skip_Simon_continue_Quentin')])
        self.assertEqual(next(j for j in live['jobs'] if j['id']==JOB)['source_row'],105)

    def test_successor_row_not_assigned_to_quentin_rejected(self):
        for task in ('Simon','None',None):
            with self.subTest(task=task):
                self.sheet[105][3]=task;self._rewrite_sheet()
                with self.assertRaisesRegex(ValueError,'Quentin-assigned scoped source row'):self.run_archive(True)
                self.assert_unmoved()
        self.sheet[105][3]=' Quentin ';self._rewrite_sheet()
        self.assertEqual(self.run_archive(True)['status'],'dry_run')

    def test_successor_live_row_moved_or_stale_rejected(self):
        self.sheet[107]=self.sheet.pop(105);self._rewrite_sheet()
        with self.assertRaisesRegex(ValueError,'Quentin-assigned scoped source row'):self.run_archive(True)
        self.assert_unmoved()

    def test_unpinned_source_bytes_rejected_before_read(self):
        self.sheet[104][4]='Other perfume';write_workbook(self.source,self.sheet)
        calls=self._spy()
        with self.assertRaisesRegex(ValueError,'source/account binding'):self.run_archive(True)
        self.assertEqual(calls,[])

    def test_stale_queued_successor_date_rejected(self):
        self.raw['date']='2026-10-22';(self.root/'data/queue.json').write_text(json.dumps({'jobs':[self.raw]}))
        self.m['queue_sha256']=desktop.sha(self.root/'data/queue.json')
        with self.assertRaisesRegex(ValueError,'Queued successor posting date differs'):self.run_archive(True)

    def test_successor_missing_from_queue_rejected(self):
        (self.root/'data/queue.json').write_text(json.dumps({'jobs':[]}));self.m['queue_sha256']=desktop.sha(self.root/'data/queue.json')
        with self.assertRaisesRegex(ValueError,'missing/ambiguous in the current queue'):self.run_archive(True)

    def test_old_folder_scope_mismatch_rejected(self):
        self.entries[1]['job']='2026-10-22-midday--serpenti-viper-362421'
        with self.assertRaisesRegex(ValueError,'posting day differs'):self.run_archive(True)
        self.entries[1]['job']=OLD[1];self.entries[1]['source_relative_path']=self.entries[1]['source_relative_path'].replace('03 - Wednesday','04 - Wednesday')
        with self.assertRaisesRegex(ValueError,'posting day differs'):self.run_archive(True)
        self.assertFalse((self.base/'Superseded Schedule').exists())

    def _old_on_thursday(self):
        names=folder_names(date(2026,10,22));day=self.base.joinpath(*names);day.mkdir();self.ids[day]='day22'
        saved,self.day=self.day,day
        try:e=self._old('2026-10-22-evening--old-perfume','old22','03 - Evening - Old perfume - 22-10-2026')
        finally:self.day=saved
        e['parent_id']=e['source_chain'][3]['id']='day22';self.entries.append(e);return e

    def test_archive_folder_on_other_date_scopes_that_date(self):
        self._old_on_thursday()
        # Its posting day has no current source rows: fail closed, never silently skipped.
        with self.assertRaisesRegex(ValueError,'Scoped posting date has no current source rows'):self.run_archive(True)
        self.sheet[107]=sheet_row(datetime(2026,10,22),'Evening','Quentin','Other perfume');self._rewrite_sheet()
        calls=self._spy();r=self.run_archive(True)
        self.assertEqual((r['status'],r['folders'],r['schedule_scope']['posting_dates']),('dry_run',3,['2026-10-21','2026-10-22']))
        self.assertEqual(calls[0]['posting_dates'],{'2026-10-21','2026-10-22'})

    def test_current_route_on_other_date_is_never_archived(self):
        self._old_on_thursday()
        self.sheet[107]=sheet_row(datetime(2026,10,22),'Evening','Quentin','Other perfume');self._rewrite_sheet()
        self.route_map['2026-10-22-evening']={'id':'old22'}
        with self.assertRaisesRegex(ValueError,'Current queue/live route cannot be archived'):self.run_archive(True)
        self.assert_unmoved()


if __name__=='__main__':unittest.main()

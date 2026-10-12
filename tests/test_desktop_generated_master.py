import copy
import json
import shutil
import sys
import tempfile
import unittest
from datetime import date
from pathlib import Path
from unittest.mock import patch
from PIL import Image
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
import desktop_delivery as desktop
import desktop_generated_master as gm
import desktop_seasonal_graphic as seasonal
import drive_delivery as dd
from folder_names import folder_names
from tests.test_desktop_delivery import Store

SIZES={'square':(1440,1440),'feed':(1440,1920),'feed-4x5':(1440,1800),'story':(1440,2560),'landscape':(2560,1440),'collage-left':(1440,2160),'collage-wide':(2880,1440)}
DRAFT=gm.PARENT+'##single-master'
OLD_TID='old-collage-square-transfer'
OLD_BYTES=b'old four-photo collage square'
BASIS='Temporary unit fixture enrollment only'
WORKFLOW=b'{"fixture": true}'


class FixtureStore(Store):
    """Temporary root only; never the real schedule, Drive, QA or outputs."""
    def __init__(self,root,cfg,queue):super().__init__(root);self.cfg=cfg;self.queue=queue
    def inputs(self):return copy.deepcopy(self.queue),copy.deepcopy(self.cfg)


class GeneratedMasterTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory();self.addCleanup(tmp.cleanup);root=self.root=Path(tmp.name).resolve()
        self.write('config/workflow.json',WORKFLOW);self.write('data/state/folder-routes.json',{'routes':{}})
        children=list(seasonal.MAPPING.values());chain=[{'name':n,'id':f'folder-{i}'} for i,n in enumerate(folder_names(date(2026,10,16)))]
        group={'id':gm.PARENT,'date':'2026-10-16','child_job_ids':children,
               'source_job':{'source_row':86,'brief_revision':'brief-r86','date':'2026-10-16','slot':'evening','source':{'Post Time':'7:30 PM'}}}
        mount=root/'mount';here=mount;self.base_ids={}
        for step in chain+[{'name':seasonal.LEAF,'id':gm.OLD_PARENT}]:
            here=here/step['name'];here.mkdir(parents=True);self.base_ids[str(here)]=step['id']
        self.leaf=here;self.old=here/seasonal.FILENAME;self.old.write_bytes(OLD_BYTES);self.inode=self.old.stat().st_ino
        self.base_ids[str(self.old)]=gm.OLD_REMOTE;self.ids=dict(self.base_ids)
        master=self.png('outputs/gm/master.png',(80,80),(9,9,9));self.exports=[];audits={}
        for i,profile in enumerate(gm.FORMATS):
            (w,h),colour=SIZES[profile],(30*i,90,120)
            native=self.png(f'outputs/gm/{profile}.png',(w,h),colour);mobile=self.png(f'outputs/gm/{profile}-mobile.png',(360,int(h*360/w)),colour)
            audits[native['sha256']]={'status':'generated_output_provenance_checked','asset_id':'gm-'+profile}
            self.exports.append({'profile':profile,'asset_id':'gm-'+profile,'native':native,'mobile':mobile,'source_use_audit_digest':dd.digest(audits[native['sha256']])})
        self.write('data/state/source-use-audits.json',audits)
        binding={'draft_job':DRAFT,'existing_master':master,'depicted_job_ids':children,'route':'single_master_format_exports'}
        cfg={'automatic_upload_enabled':True,'desktop_delivery':{'enabled':True,'verified_chains':{}},'production_scope':{'exceptions':{gm.PARENT:binding}}}
        self.store=FixtureStore(root,cfg,{'jobs':[],'groups':[group]})
        old={'job':seasonal.JOB,'slot':gm.OLD_SLOT,'asset_id':seasonal.ASSET,'sha256':desktop.sha(self.old),'remote_id':gm.OLD_REMOTE,
             'parent_id':gm.OLD_PARENT,'destination_name':seasonal.FILENAME,'destination':str(self.old)}
        self.old_body=json.dumps(old)
        with self.store.connect() as c:
            desktop.init(c);dd.init(c)
            c.execute('INSERT INTO desktop_transfers VALUES(?,?,?,?,?,?,?,?)',(OLD_TID,seasonal.JOB,gm.OLD_SLOT,old['sha256'],'old-signature','cloud_verified',self.old_body,'2026-10-08T00:00:00+00:00'))
            c.execute('INSERT INTO desktop_slots VALUES(?,?,?)',(seasonal.JOB,gm.OLD_SLOT,OLD_TID))
        self.qa={'revision':gm.QA_REVISION,'master':master,'artifacts':[{k:e[k] for k in ('profile','native','mobile')} for e in self.exports],
                 'critical_findings':[],'advisory_findings':[{'kind':'logo','note':'Logo slightly soft at mobile size'},{'kind':'readability','note':'Fine label text at mobile size'}],
                 'verdict':'usable_advisory','checks':{k:True for k in gm.QA_CHECKS},'reviewer':'independent-reviewer','creator':'master-creator','checked_at':'2026-10-09T08:00:00+00:00'}
        self.recipe_base={'revision':gm.REVISION,'scope_binding':binding,'group_source':group,'master':master,
                          'creator_evidence':[self.write('data/references/gm/creator.json',{'creator':'master-creator'})],
                          'input_manifest':self.write('data/references/gm/inputs.json',{'master':master}),
                          'renderer':{'code':[self.write('data/references/gm/render.py',b'# fixture renderer\n')],'inputs':[master],
                                      'export_profiles':self.write('config/export-profiles.json',{'profiles':{p:{'size':list(s)} for p,s in SIZES.items()}})},
                          'exports':self.exports,'feedback_digest':'fixture-feedback-digest',
                          'predecessor':{'transfer_id':OLD_TID,**{k:old[k] for k in ('job','slot','sha256','remote_id','parent_id','destination_name')},
                                         'historical_body_digest':dd.digest(old),'effective_receipt_digest':dd.digest(old)},
                          'destination':{'chain':chain+[{'name':seasonal.LEAF,'id':gm.OLD_PARENT}],
                                         'route':{'level':'scheduled_editorial','id':gm.OLD_PARENT,'parent_id':chain[3]['id'],'source_revision':'brief-r86',
                                                  'verified_at':'2026-10-09T00:00:00+00:00','verification_basis':'Temporary unit fixture'}}}
        scope={'exception_drafts':[{'id':DRAFT,'kind':'single_master_draft','parent_job_id':gm.PARENT,'source_row':86,'brief_revision':'brief-r86',
                                    'date':'2026-10-16','slot':'evening','depicted_job_ids':children,'route':binding['route'],'existing_master':master,
                                    'status':'master_exists_format_exports_only'}],
               'held':[{'group':gm.PARENT,'job':j,'reason':'exception_member_single_master_only'} for j in children]}
        # Environment only: source group/chain, scope, live workbook, feedback DB, audit evidence, clock, preflight and Drive xattrs.
        for p in (patch.object(seasonal,'group_for',return_value=group),patch.object(seasonal,'parent_chain',return_value=chain),
                  patch('production_scope.effective_production',side_effect=lambda q,c:copy.deepcopy(scope)),
                  patch.object(seasonal,'live_source',return_value={}),patch.object(gm,'feedback'),patch.object(dd,'source_cleared',return_value=True),
                  patch.object(seasonal,'timing'),patch.object(gm,'global_preflight'),
                  patch.object(desktop,'config_paths',return_value=(mount,root/'source.xlsm')),patch.object(desktop,'drive_id',side_effect=self.drive_id)):
            p.start();self.addCleanup(p.stop)
        lock=root/'data/state/desktop-delivery.lock';lock.touch();self.lock=lock.open('rb');self.addCleanup(self.lock.close)
        self.enroll()

    def write(self,rel,data):
        p=self.root/rel;p.parent.mkdir(parents=True,exist_ok=True)
        p.write_bytes(data if isinstance(data,bytes) else json.dumps(data).encode());return seasonal.pin(self.root,p)

    def png(self,rel,size,colour):
        p=self.root/rel;p.parent.mkdir(parents=True,exist_ok=True);Image.new('RGB',size,colour).save(p);return seasonal.pin(self.root,p)

    def drive_id(self,path):
        p=Path(path)
        if str(p) in self.ids:return self.ids[str(p)]
        if p.parent==self.leaf and p.is_file() and not p.is_symlink():return 'drive-'+p.name  # Drive assigns IDs to new files
        raise OSError('Google Drive file identity unavailable: '+str(p))

    def enroll(self,qa=None,**changes):
        recipe={**self.recipe_base,'independent_qa':self.write('data/references/gm/qa.json',self.qa if qa is None else qa),**changes}
        pin=self.write('outputs/gm/recipe.json',recipe)
        self.store.cfg['desktop_delivery']['generated_master_exports']={'revision':gm.REVISION,'enabled':True,'basis':BASIS,'recipes':{gm.PARENT:pin}}
        self.request={'recipe':pin,'signature':dd.digest([gm.REVISION,pin,recipe['destination'],BASIS]),'config_sha256':desktop.sha(self.root/'config/workflow.json')}

    def point_old_slot(self,transfer_id):
        with self.store.connect() as c:c.execute('UPDATE desktop_slots SET transfer_id=? WHERE job=? AND slot=?',(transfer_id,seasonal.JOB,gm.OLD_SLOT))

    def reset(self):
        self.old.write_bytes(OLD_BYTES);self.ids=dict(self.base_ids);self.write('config/workflow.json',WORKFLOW);self.point_old_slot(OLD_TID);self.enroll()

    def run_gm(self):return gm.run(self.store,self.request,desktop_lock=self.lock)

    def assert_nothing_written(self,*extra):
        self.assertEqual(sorted(p.name for p in self.leaf.iterdir()),sorted([seasonal.FILENAME,*extra]))
        self.assertFalse((self.root/'data/state/desktop-staging').exists())
        with self.store.connect() as c:self.assertEqual([r[0] for r in c.execute('SELECT id FROM desktop_transfers')],[OLD_TID])

    def assert_old_square_current(self):
        self.assertEqual(self.old.read_bytes(),OLD_BYTES);self.assertEqual(self.old.stat().st_ino,self.inode)
        with self.store.connect() as c:
            self.assertEqual([tuple(r) for r in c.execute('SELECT job,slot,transfer_id FROM desktop_slots')],[(seasonal.JOB,gm.OLD_SLOT,OLD_TID)])
            self.assertEqual(tuple(c.execute('SELECT status,body FROM desktop_transfers WHERE id=?',(OLD_TID,)).fetchone()),('cloud_verified',self.old_body))

    def test_truthful_advisory_delivers_seven_formats_and_hands_over_square_slot(self):
        result=self.run_gm()
        self.assertEqual((result['status'],len(set(result['transfers'])),result['advisory']),('handed_to_drive',7,self.qa['advisory_findings']))
        self.assertEqual(self.old.stat().st_ino,self.inode)
        self.assertEqual({p.name:desktop.sha(p) for p in self.leaf.iterdir()},{gm.filename(e['profile']):e['native']['sha256'] for e in self.exports})
        with self.store.connect() as c:
            slots={(r['job'],r['slot']):r['transfer_id'] for r in c.execute('SELECT * FROM desktop_slots')}
            old=c.execute('SELECT status,body FROM desktop_transfers WHERE id=?',(OLD_TID,)).fetchone()
            square=json.loads(c.execute('SELECT body FROM desktop_transfers WHERE id=?',(slots.get((DRAFT,gm.SLOT+'square')),)).fetchone()[0])
        self.assertEqual(set(slots),{(DRAFT,gm.SLOT+p) for p in gm.FORMATS})
        self.assertEqual(tuple(old),('cloud_verified',self.old_body))
        self.assertEqual((square['remote_id'],square['generated_master_predecessor'],square['previous']),(gm.OLD_REMOTE,self.recipe_base['predecessor'],json.loads(self.old_body)))
        again=self.run_gm()
        self.assertEqual((again['status'],again['transfers'],again['already_current']),('already_handed',[],[gm.SLOT+p for p in gm.FORMATS]))

    def test_changed_master_artifact_mobile_or_qa_pin_fails_before_any_write(self):
        for rel in ('outputs/gm/master.png','outputs/gm/feed.png','outputs/gm/story-mobile.png','data/references/gm/qa.json'):
            path=self.root/rel;original=path.read_bytes()
            with self.subTest(rel=rel):
                path.write_bytes(original+b'tampered')
                try:
                    with self.assertRaisesRegex(ValueError,'pinned bytes changed'):self.run_gm()
                finally:path.write_bytes(original)
                self.assert_nothing_written();self.assert_old_square_current()
        self.enroll(master=self.png('outputs/gm/other-master.png',(80,80),(1,2,3)))
        with self.assertRaisesRegex(ValueError,'Root exception binding changed'):self.run_gm()
        self.assert_nothing_written();self.assert_old_square_current()

    def test_wrong_old_square_preimage_parent_or_stale_config_fails_before_any_write(self):
        pred=self.recipe_base['predecessor']
        cases=(('old remote pin',lambda:self.enroll(predecessor={**pred,'remote_id':'another-remote'}),'Exact old square predecessor pin'),
               ('old parent pin',lambda:self.enroll(predecessor={**pred,'parent_id':'another-parent'}),'Exact old square predecessor pin'),
               ('old receipt digest',lambda:self.enroll(predecessor={**pred,'historical_body_digest':'0'*64}),'Old square receipt changed'),
               ('old slot owner moved',lambda:self.point_old_slot('another-transfer'),'Old square slot owner changed'),
               ('old preimage bytes',lambda:self.old.write_bytes(b'edited outside workflow'),'identity or bytes changed outside'),
               ('old remote identity',lambda:self.ids.update({str(self.old):'another-remote'}),'identity or bytes changed outside'),
               ('leaf parent identity',lambda:self.ids.update({str(self.leaf):'another-parent'}),'Editorial destination moved'),
               ('stale config bytes',lambda:self.write('config/workflow.json',b'{"changed": true}'),'config changed'),
               ('enrollment drift',lambda:self.store.cfg['desktop_delivery']['generated_master_exports'].update(enabled=False),'enrollment absent or changed'))
        for name,mutate,message in cases:
            with self.subTest(name):
                mutate()
                with self.assertRaisesRegex(ValueError,message):self.run_gm()
                self.assert_nothing_written();self.reset();self.assert_old_square_current()

    def test_square_write_failure_keeps_old_pointer_and_preimage(self):
        real=shutil.copyfileobj
        def copy_into(src,dst,*args):
            if isinstance(getattr(dst,'name',None),int):raise OSError('simulated destination write failure')  # the opened Drive descriptor
            return real(src,dst,*args)
        with patch.object(desktop.shutil,'copyfileobj',side_effect=copy_into),self.assertRaisesRegex(OSError,'simulated'):self.run_gm()
        self.assert_old_square_current();self.assertEqual(sorted(p.name for p in self.leaf.iterdir()),[seasonal.FILENAME])
        with self.store.connect() as c:failed=c.execute('SELECT * FROM desktop_transfers WHERE id!=?',(OLD_TID,)).fetchall()
        self.assertEqual([(r['job'],r['slot'],r['status']) for r in failed],[(DRAFT,gm.SLOT+'square','needs_attention')])
        self.assertEqual(json.loads(failed[0]['body'])['recovery']['outcome'],'destination_unchanged')

    def test_new_format_filename_collision_is_rejected_before_any_write(self):
        for profile,make in (('feed',lambda p:p.write_bytes(b'unrecorded')),
                             ('collage-wide',lambda p:p.symlink_to(self.root/'missing.png'))):
            target=self.leaf/gm.filename(profile)
            with self.subTest(profile=profile):
                make(target)
                with self.assertRaisesRegex(ValueError,'Unrecorded destination file exists'):self.run_gm()
                self.assert_nothing_written(target.name);self.assert_old_square_current();target.unlink()

    def test_qa_must_be_independent_complete_and_exact_but_advisories_are_not_refused(self):
        checks=self.qa['checks'];artifacts=self.qa['artifacts']
        for name,change in (('advisory verdict without findings',{'advisory_findings':[]}),
                            ('critical finding',{'critical_findings':[{'kind':'logo','note':'Logo covers bottle cap'}]}),
                            ('depicted perfume incomplete',{'checks':{**checks,'all_depicted_perfumes_complete':False}}),
                            ('mobile inspection missing',{'checks':{k:v for k,v in checks.items() if k!='mobile_visual_inspection'}}),
                            ('self review',{'reviewer':'master-creator'}),
                            ('six of seven artifacts',{'artifacts':artifacts[:6]}),
                            ('compositor-shaped pins need root bridging',{'artifacts':[{**a,'native':{**a['native'],'width':1}} for a in artifacts]}),
                            ('unreviewed verdict',{'verdict':'needs_review'})):
            with self.subTest(name):
                self.enroll(qa={**self.qa,**change})
                with self.assertRaisesRegex(ValueError,'Independent upfront'):self.run_gm()
                self.assert_nothing_written();self.assert_old_square_current()
        self.enroll(qa={**self.qa,'verdict':'approved','advisory_findings':[]})
        self.assertEqual([a['export_profile'] for a in gm.build(self.store,self.request,live=True,upfront=True)['assets']],list(gm.FORMATS))

    def test_exports_must_be_exactly_the_seven_profiles_once_each(self):
        for name,exports in (('six',self.exports[:6]),
                             ('eight',self.exports+[{**self.exports[0],'asset_id':'gm-extra'}]),
                             ('repeated profile',self.exports[:6]+[self.exports[0]])):
            with self.subTest(name):
                self.enroll(exports=exports)
                with self.assertRaisesRegex(ValueError,'Exactly the seven master formats'):self.run_gm()
                self.assert_nothing_written();self.assert_old_square_current()

import copy
import sys
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import desktop_required_delivery as backfill


class RequiredDeliveryTests(unittest.TestCase):
    def setUp(self):
        self.request = {'job': 'job', 'signature': 'a' * 64, 'config_sha256': 'b' * 64,
                        'files': [{'asset_id': 'new-card', 'sha256': 'c' * 64}]}

    def test_malformed_request_never_reads_or_writes_store(self):
        mutations = [lambda x: x.update(files=[]), lambda x: x.update(files=[{}]),
                     lambda x: x.update(signature='bad'), lambda x: x.update(force=True),
                     lambda x: x['files'][0].update(sha256='bad'),
                     lambda x: x.update(files=x['files'] * 101)]
        for mutate in mutations:
            request = copy.deepcopy(self.request)
            mutate(request)
            store = Mock()
            with self.subTest(request=request), self.assertRaises(ValueError):
                backfill.run(store, request)
            store.inputs.assert_not_called()

    def test_disabled_uploads_never_plan_files(self):
        store = Mock()
        store.inputs.return_value = ({}, {'automatic_upload_enabled': False})
        with patch.object(backfill.desktop, 'plan_file') as plan:
            with self.assertRaisesRegex(ValueError, 'disabled'):
                backfill.run(store, self.request)
            plan.assert_not_called()

class PhotoFamilyBackfillTests(unittest.TestCase):
    def setUp(self):
        import photo_family_partial as f
        self.job={'id':'2026-10-15-evening','date':'2026-10-15','source_row':83,'brief_revision':'brief',**f.MARKERS,'review_context':'ctx','delivery_partial':True,'delivery_batch_ready':True,'delivery_ready':False,'delivery_partial_scope':f.SCOPE,'delivery_partial_revision':f.REVISION,'delivery_pending_roles':['notes']}
        missing=[{'asset_id':self.job['id']+'-pending-hero-square-blur-r1','error':'Missing card','source_photo_role':'hero','scent_card_design':'square-blur-r1','reason':'Pending'}]
        self.job.update(missing_scent_card_variants=missing,delivery_coverage={'required_photographs':5,'released_photographs':2,'required_ordinary_files':35,'released_ordinary_files':14,'required_cards':10,'missing_card_slots':missing})
        self.cfg={'desktop_delivery':{'photo_family_partial_release':{'revision':f.REVISION,'enabled':True,'authorization_basis':'Existing approved scope','jobs':{j:{'context':'ctx','source_row':83,'brief_revision':'brief'} for j in f.JOBS}}}}
    def test_current_authoritative_partial_and_strict_denials(self):
        self.assertTrue(backfill._reviewed_photo_family(self.job,self.cfg))
        mutations=[lambda j,c:c['desktop_delivery']['photo_family_partial_release'].update(enabled=False),lambda j,c:j.update(id='2026-10-09-evening'),lambda j,c:j.update(review_context='old'),lambda j,c:j.update(delivery_partial_scope='partial_base_set'),lambda j,c:j.update(delivery_partial=False),lambda j,c:j.update(delivery_partial_revision='old'),lambda j,c:j['delivery_coverage'].update(released_photographs=True),lambda j,c:j['delivery_coverage'].update(released_ordinary_files=13),lambda j,c:j.update(delivery_coverage=[]),lambda j,c:j.update(missing_scent_card_variants=[{'error':'legacy'}]),lambda j,c:j.update(delivery_pending_roles=[])]
        for change in mutations:
            j,c=copy.deepcopy(self.job),copy.deepcopy(self.cfg);change(j,c)
            with self.subTest(change=change):self.assertFalse(backfill._reviewed_photo_family(j,c))
    def test_all_five_photos_with_one_missing_card_still_partial(self):
        self.job['delivery_coverage'].update(released_photographs=5,released_ordinary_files=35,released_cards=9)
        self.assertTrue(backfill._reviewed_photo_family(self.job,self.cfg))
        self.assertEqual(len(self.job['missing_scent_card_variants']),1)
        self.assertIn('notes',self.job['delivery_pending_roles'])
    def test_primary_member_coverage_counts_actual_files_and_denies_tamper(self):
        import photo_family_partial as f
        released=sorted(f.PROFILES)[:5]
        rows={r:{'released_profiles':[],'missing_profiles':sorted(f.PROFILES)} for r in f.ROLES}
        rows['hero'].update(released_profiles=released,missing_profiles=sorted(f.PROFILES-set(released)),master_sha256='master',format_family='family')
        self.job.update(delivery_pending_roles=list(f.ROLES)+['notes'],delivery_files=[{'role':'hero','export_profile':p,'master_sha256':'master','format_family':'family','required_export_profiles':sorted(f.PROFILES)} for p in released])
        self.job['delivery_coverage'].update(ordinary_member_policy_revision='primary-object-framing-r1',ordinary_role_coverage=rows,released_photographs=0,released_ordinary_files=5,partially_released_photographs=1)
        self.assertTrue(backfill._reviewed_photo_family(self.job,self.cfg))
        for change in (lambda j:j['delivery_files'].pop(),lambda j:j['delivery_files'][0].update(master_sha256='wrong'),lambda j:j['delivery_coverage'].update(released_photographs=1),lambda j:j['delivery_pending_roles'].remove('hero'),lambda j:j['delivery_files'][0].update(required_export_profiles=['square'])):
            j=copy.deepcopy(self.job);change(j);self.assertFalse(backfill._reviewed_photo_family(j,self.cfg))
    def test_run_guard_retains_historical_denial_before_acceptance(self):
        import tempfile
        for historical in (False,True):
            j=copy.deepcopy(self.job);j.update(review_signature='a'*64,date='2026-10-15')
            if historical:j['id']='2026-10-09-evening'
            cfg=copy.deepcopy(self.cfg);cfg['desktop_delivery']['required_deliverable_availability']={'enabled':True}
            req={'job':j['id'],'signature':'a'*64,'config_sha256':'b'*64,'files':[{'asset_id':'approved','sha256':'c'*64}]}
            with tempfile.TemporaryDirectory() as tmp:
                store=Mock();store.root=Path(tmp);store.inputs.return_value=({},cfg)
                store.connect.return_value.__enter__=Mock(return_value=Mock());store.connect.return_value.__exit__=Mock(return_value=False)
                with patch.object(backfill.desktop,'uploads_enabled',return_value=True),patch.object(backfill.desktop,'sha',return_value='b'*64),patch.object(backfill.subprocess,'run',return_value=Mock(returncode=0)),patch.object(backfill.dd,'get_job',return_value=j),patch.object(backfill.desktop,'config_paths',return_value=(None,'source')),patch('read_schedule.read_schedule',return_value={'jobs':[j]}),patch.object(backfill.desktop,'source_matches',return_value=True),patch.object(backfill.dd,'delivery_files',return_value=[{'asset_id':'approved','file':{'sha256':'c'*64}}]),patch.object(backfill.automation_policy,'evaluate',side_effect=RuntimeError('Reached unchanged acceptance')) as evaluate,patch.object(backfill.desktop,'write_file') as write:
                    if historical:
                        with self.assertRaisesRegex(ValueError,'Complete required card'):backfill.run(store,req)
                        evaluate.assert_not_called()
                    else:
                        with self.assertRaisesRegex(RuntimeError,'unchanged acceptance'):backfill.run(store,req)
                    write.assert_not_called()

    def test_all_actual_missing_slot_shapes_include_studio_alias(self):
        import photo_family_partial as f
        missing=[{'asset_id':self.job['id']+'-pending-'+role+'-'+design,'error':'Exact reviewed card not available for current released master','source_photo_role':'studio' if role=='detail' else role,'scent_card_design':design,'reason':'Exact reviewed card not available for current released master'} for role in f.ROLES for design in sorted(f.DESIGNS)]
        self.job['missing_scent_card_variants']=missing;self.job['delivery_coverage']['missing_card_slots']=missing
        self.assertEqual(len(missing),10);self.assertTrue(backfill._reviewed_photo_family(self.job,self.cfg))
        missing[2]['source_photo_role']='detail';self.assertFalse(backfill._reviewed_photo_family(self.job,self.cfg))


class ZeroPhotoBackfillTests(PhotoFamilyBackfillTests):
    def test_zero_photo_actual_video_qa_and_missing_denominators(self):
        import photo_family_partial as f
        from types import SimpleNamespace
        self.job.update(product_type='perfume',review_signature='a'*64,delivery_pending_roles=list(f.ROLES)+['notes'])
        missing=[{'asset_id':self.job['id']+'-pending-'+role+'-'+design,'error':'Exact reviewed card not available for current released master','source_photo_role':'studio' if role=='detail' else role,'scent_card_design':design,'reason':'Exact reviewed card not available for current released master'} for role in f.ROLES for design in sorted(f.DESIGNS)]
        self.job.update(missing_scent_card_variants=missing,delivery_coverage={'required_photographs':5,'released_photographs':0,'required_ordinary_files':35,'released_ordinary_files':0,'required_cards':10,'released_cards':0,'missing_card_slots':missing})
        a={'asset_id':'video-approved','role':'video','product_type':'perfume','file':{'sha256':'b'*64},'reuse_cleared':True,'qa':{'status':'passed','sha256':'b'*64,'context':'ctx','known_defects':[]}}
        self.job['delivery_files']=[a];store=SimpleNamespace(root=Path('/unused'))
        self.assertTrue(backfill.dd.qa_ready(self.job))
        self.assertTrue(backfill._reviewed_photo_family(self.job,self.cfg,store))
        self.assertFalse(backfill._reviewed_photo_family(self.job,self.cfg))
        for change in (lambda j:j.update(delivery_files=[]),lambda j:j['delivery_files'][0].update(role='story'),lambda j:j['delivery_files'][0]['qa'].update(status='needs_review'),lambda j:j['delivery_files'][0].update(comments=['Hold']),lambda j:j['delivery_files'][0].update(review={'choice':'reject'}),lambda j:j.update(pending_events=1),lambda j:j.update(review_signature='bad'),lambda j:j['delivery_coverage'].update(released_cards=1),lambda j:j['missing_scent_card_variants'].__setitem__(0,copy.deepcopy(j['missing_scent_card_variants'][1]))):
            j=copy.deepcopy(self.job);change(j)
            with self.subTest(change=change):self.assertFalse(backfill._reviewed_photo_family(j,self.cfg,store))
        a['reuse_cleared']=False
        with patch.object(backfill.dd,'source_cleared',return_value=False):self.assertFalse(backfill._reviewed_photo_family(self.job,self.cfg,store))

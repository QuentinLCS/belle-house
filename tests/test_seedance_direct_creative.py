"""Actual Drive-original input provenance and one-shot spending boundaries."""
import base64
import json
import sys
import unittest
from datetime import datetime, timezone, timedelta
from pathlib import Path
from unittest.mock import patch
from PIL import Image
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import seedance
from tests.test_seedance_inspiration import REAL_VIDEO_INSPIRATION


class DirectCreativeTests(unittest.TestCase):
    def setUp(self):
        from tests.test_seedance import HDSubmission
        HDSubmission.setUp(self)
        self.addCleanup(self.tmp.cleanup)
        self.original_dir = self.root/'references'; self.original_dir.mkdir()
        Image.new('RGB', (400,600), 'green').save(self.original_dir/'a.jpg')
        Image.new('RGB', (400,600), 'blue').save(self.original_dir/'b.jpg')
        Image.new('RGB', (400,600), 'gray').save(self.root/'studio.jpg')
        now = datetime.now(timezone.utc)
        def time(minutes): return (now-timedelta(minutes=minutes)).isoformat()
        def write(name, value):
            path = self.original_dir/name; path.write_text(json.dumps(value)); return seedance.sha(path)
        from drive_reference_review import FOLDER_ID
        category = {'id':'category','title':'Perfumes','mime_type':'application/vnd.google-apps.folder'}
        files = [dict(id=f, title=f+'.jpg', mime_type='image/jpeg', modified_time=time(10),
                      size=str((self.original_dir/(f+'.jpg')).stat().st_size)) for f in ('a','b')]
        pages = []
        for folder, name, children in ((FOLDER_ID,'root.json',[category]),('category','category.json',files)):
            pages.append({'folder_id':folder,'path':name,'sha256':write(name, {'id':folder,'files':children}),
                          'fetched_at':time(6.5)})
        reviews = []
        for f in files:
            receipt = f['id']+'-download.json'
            digest = write(receipt, {'id':f['id'],'modified_time':f['modified_time'],'file_size_bytes':f['size']})
            reviews.append({'file_id':f['id'],'run_id':'run','status':'visually_reviewed','fetched_at':time(5),
                'reviewed_at':time(4),'path':f['id']+'.jpg','sha256':seedance.sha(self.original_dir/(f['id']+'.jpg')),
                'modified_time':f['modified_time'],'observation':'Directional studio light on a physically supported original photograph.',
                'download_receipt':{'path':receipt,'sha256':digest}})
        inventory = {'complete':True,'folder_id':FOLDER_ID,'run_id':'run','checked_at':time(6),
                     'drive_connected_at':time(7),'files':[category]+files,'folder_listings':pages,'visual_reviews':reviews}
        inventory_sha = write('inventory.json', inventory)
        (self.root/'data/state/active-reference-run.json').write_text(json.dumps({'status':'active','run_id':'run','started_at':time(8)}))
        job = self.plan['job_id']
        selection = {'revision':'inspiration-selection-r1','run_id':'run','batch_id':'batch','job':job,'role':'video',
            'reviewed_at':time(3),'generation_event_id':'direct-video-event-fixture','category_folder_ids':['category'],
            'candidate_reviews':[{'file_id':r['file_id'],'sha256':r['sha256'],'reviewed_at':r['reviewed_at'],
                'observation':r['observation']} for r in reviews],
            'selected':{'file_id':'a','original_sha256':reviews[0]['sha256'],'source_sha256':reviews[0]['sha256']},
            'planned_generations':[{'job':job,'role':'video'}],'comparisons':[]}
        for key in ('selection_reason','scene','light','support_viewpoint','palette_preservation','identity_preservation'):
            selection[key] = 'Specific observed creative application preserving the authentic product.'
        self.selection = selection
        self.d = {'job':job,'role':'video','product_type':'perfume','inspiration_input_revision':seedance.DIRECT_CREATIVE_REVISION,
            'drive_reference_review':{'folder_id':FOLDER_ID,'run_id':'run','inventory_path':'inventory.json',
                'inventory_sha256':inventory_sha,'selected_file_ids':['a']},
            'research_references':[{'drive_file_id':'a','path':'a.jpg','sha256':reviews[0]['sha256'],
                'drive_modified_time':files[0]['modified_time'],'reviewed_at':reviews[0]['reviewed_at'],
                'observation':reviews[0]['observation'],'review_status':'visually_reviewed','model_input':True,
                'use':'creative_style_only','identity_authority':False,
                'application':'Compatible observed light and texture from the actual original.',
                'selection_reason':'Fresh own-category original supplies distinct compatible light.',
                'permitted_use':'Direct creative reference input only, never product identity.'}]}
        self.plan['inspiration_input_revision'] = seedance.DIRECT_CREATIVE_REVISION
        self.plan['studio_selection'] = {'motion_adaptation':'Restrained motion maintaining complete original product and readable final payoff.'}
        for mock in (patch('seedance.video_inspiration',side_effect=REAL_VIDEO_INSPIRATION),
                     patch('video_studio_selection.validate',return_value=({},self.root/'studio.jpg'))):
            mock.start(); self.addCleanup(mock.stop)
        self.sync()

    def sync(self):
        p = self.original_dir/'selection.json'; p.write_text(json.dumps(self.selection))
        self.d['inspiration_selection'] = {'manifest_path':'selection.json','manifest_sha256':seedance.sha(p)}
        p = self.original_dir/'contract.json'; p.write_text(json.dumps(self.d))
        self.plan['inspiration_review_contract'] = {'path':str(p.relative_to(self.root)),'sha256':seedance.sha(p)}
        self.path.write_text(json.dumps(self.plan))
        self.cfg['pilot_video_authorization']['plan_sha256'] = seedance.sha(self.path)
        (self.root/'config/workflow.json').write_text(json.dumps(self.cfg))

    def test_actual_order_bytes_and_durable_composition(self):
        payload = seedance.prepare_payload(self.plan,self.root)
        actual = [base64.b64decode(c['image_url']['url'].split(',',1)[1]) for c in payload['content'][1:]]
        self.assertEqual(actual[:3],[(self.root/'source.jpg').read_bytes(),(self.root/'studio.jpg').read_bytes(),(self.original_dir/'a.jpg').read_bytes()])
        self.assertIn('DIRECT CREATIVE REFERENCE (image 3)',payload['content'][0]['text'])
        self.assertNotIn('PER-GENERATION INSPIRATION ADAPTATION',payload['content'][0]['text'])
        with patch('seedance.api',return_value={'id':'offline-task'}) as api:
            seedance.submit(self.path,'one',self.root,self.db)
            api.assert_called_once()
        usage = json.loads(next((self.root/'data/state/reference-usage').rglob('inspiration-usage.json')).read_text())
        composition = json.loads((self.path.parent/'submitted-composition.json').read_text())
        self.assertEqual(usage['creative_input'],composition['creative_input'])
        self.assertEqual(set(usage['creative_input']),{'revision','file_id','path','sha256','index'})

    def test_absent_marker_keeps_text_only_and_no_descriptor(self):
        del self.plan['inspiration_input_revision'];del self.d['inspiration_input_revision']
        self.d['research_references'][0]['model_input'] = False; self.sync()
        result = REAL_VIDEO_INSPIRATION(self.plan,self.root)
        self.assertNotIn('creative_input',result)
        payload = seedance.prepare_payload(self.plan,self.root)
        self.assertEqual(len(payload['content']),4)
        self.assertIn('PER-GENERATION INSPIRATION ADAPTATION',payload['content'][0]['text'])

    def test_marker_mismatch_derivative_and_nonidentity_guards(self):
        for change in ('plan_absent','contract_absent','derivative','identity','not_model_input'):
            with self.subTest(change=change):
                old_plan=json.loads(json.dumps(self.plan));old_d=json.loads(json.dumps(self.d));old_selection=json.loads(json.dumps(self.selection))
                if change=='plan_absent':self.plan.pop('inspiration_input_revision')
                elif change=='contract_absent':self.d.pop('inspiration_input_revision')
                elif change=='derivative':self.selection['selected'].update(source_file_id='b',source_sha256=seedance.sha(self.original_dir/'b.jpg'),source_relation='An inspected derivative relation to the different source original.')
                elif change=='identity':self.d['research_references'][0]['identity_authority']=True
                else:self.d['research_references'][0]['model_input']=False
                self.sync()
                with patch('seedance.reserve') as reserve,patch('seedance.api') as api:
                    with self.assertRaises(ValueError):seedance.submit(self.path,'one',self.root,self.db)
                    reserve.assert_not_called();api.assert_not_called()
                self.plan,self.d,self.selection=old_plan,old_d,old_selection;self.sync()

    def test_payload_tamper_blocks_before_usage_and_reservation(self):
        real = seedance.prepare_payload
        def tamper(*args,**kwargs):
            payload=real(*args,**kwargs);payload['content'][-2]=payload['content'][-3];return payload
        with patch('seedance.prepare_payload',side_effect=tamper),patch('seedance.reserve') as reserve,patch('seedance.api') as api:
            with self.assertRaisesRegex(ValueError,'creative image differs'):seedance.submit(self.path,'one',self.root,self.db)
            reserve.assert_not_called();api.assert_not_called()
        self.assertFalse((self.root/'data/state/reference-usage').exists())

    def test_late_original_mutation_blocks_post_preserves_usage(self):
        real=seedance.reserve
        def mutate(*args,**kwargs):
            result=real(*args,**kwargs);(self.original_dir/'a.jpg').write_bytes(b'changed');return result
        with patch('seedance.reserve',side_effect=mutate),patch('seedance.api') as api:
            with self.assertRaisesRegex(ValueError,'nothing was sent'):seedance.submit(self.path,'one',self.root,self.db)
            api.assert_not_called()
        self.assertTrue(next((self.root/'data/state/reference-usage').rglob('inspiration-usage.json')).exists())
        with seedance.connect(self.db) as c:
            self.assertEqual(c.execute('SELECT status FROM requests').fetchone()[0],'not_submitted')

    def test_inventory_copy_path_is_rejected(self):
        (self.original_dir/'copy.jpg').write_bytes((self.original_dir/'a.jpg').read_bytes())
        self.d['research_references'][0]['path']='copy.jpg';self.sync()
        with self.assertRaisesRegex(ValueError,'exact inspected inventory original path'):
            seedance.prepare_payload(self.plan,self.root)

    def test_unknown_or_null_marker_is_rejected(self):
        for value in (None, '', 1, 'direct-drive-original-r2'):
            with self.subTest(value=value):
                self.plan['inspiration_input_revision']=value
                with self.assertRaisesRegex(ValueError,'Unsupported'):
                    REAL_VIDEO_INSPIRATION(self.plan,self.root)

    def test_authentic_hash_cannot_be_creative(self):
        original=self.original_dir/'a.jpg'
        self.plan['references'][0].update(path=str(original.relative_to(self.root)),sha256=seedance.sha(original))
        self.sync()
        with self.assertRaisesRegex(ValueError,'authentic input or generated studio'):
            seedance.prepare_payload(self.plan,self.root)

    def test_selected_studio_cannot_duplicate_creative(self):
        with patch('video_studio_selection.validate',return_value=({},self.original_dir/'a.jpg')):
            with self.assertRaisesRegex(ValueError,'duplicates studio'):
                seedance.prepare_payload(self.plan,self.root)

    def test_registered_candidate_cannot_be_creative(self):
        p=self.root/'data/state/reviews'/f"{self.plan['job_id']}.json"
        d=json.loads(p.read_text());d['assets']=[{'role':'extra','master_path':'references/a.jpg',
            'master_sha256':seedance.sha(self.original_dir/'a.jpg')}];p.write_text(json.dumps(d))
        with self.assertRaisesRegex(ValueError,'authentic input or generated studio'):
            seedance.prepare_payload(self.plan,self.root)

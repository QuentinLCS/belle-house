"""Live availability policy preserves authentic sources and truthful visual failures."""
import copy
from unittest.mock import patch
from tests.test_image_qa_gate import GateFixture, POLICY
from media_qa import availability_gate, release_ready

class RequiredDeliverableReleaseTests(GateFixture):
    def setUp(self):
        # These are retained generation-chain fixtures, not new production submissions.
        with patch('drive_reference_review.validate', return_value=None):
            super().setUp()

    def enable(self, enabled=True):
        self.config(image_qa_policy=POLICY,
                    palette_qa_policy={'enforce': True, 'revision': 'set-palette-r1'},
                    desktop_delivery={'advisory_visual_qa': {'enabled': True, 'authorization_basis': 'User requires uploaded versions'},
                                      'required_deliverable_availability': {'enabled': enabled}})

    def test_live_exact_provenance_releases_failed_visuals_without_rewriting(self):
        self.enable()
        self.asset('hero')['qa']['status']='failed'
        self.asset('hero')['qa']['known_defects']=['palette mismatch']
        self.save()
        with patch('set_palette_qa.enforced', return_value=True), patch('set_palette_qa.master_issues',return_value=[]), patch('set_palette_qa.evaluate',return_value={'ok':False,'issues':['palette mismatch']}):
            j=self.j()
        a=self.file(j,'hero')
        self.assertTrue(a['image_provenance_gate']['ok'])
        self.assertTrue(a['required_deliverable_availability']['ok'])
        self.assertTrue(release_ready(a,j['review_context']))
        self.assertTrue(j['delivery_ready'])
        self.assertEqual(a['qa']['status'],'failed')
        self.assertTrue(j['visual_rework_queue'])
        self.assertFalse(j['visual_rework_queue'][0]['regenerate_before_delivery'])

    def test_disabled_live_policy_strips_forged_marker(self):
        self.enable(False)
        self.asset('hero')['required_deliverable_availability']={'enabled':True,'ok':True}
        self.save()
        with patch('set_palette_qa.enforced',return_value=True), patch('set_palette_qa.master_issues',return_value=[]), patch('set_palette_qa.evaluate',return_value={'ok':False,'issues':['palette mismatch']}):
            j=self.j()
        self.assertFalse(self.file(j,'hero')['required_deliverable_availability']['enabled'])
        self.assertFalse(j['delivery_ready'])

    def test_changed_source_and_missing_bytes_block(self):
        self.enable()
        self.asset('hero')['master_sha256']='0'*64
        self.asset('hero')['required_deliverable_availability']={'enabled':True,'ok':True}
        self.save()
        j=self.j()
        self.assertFalse(self.file(j,'hero')['required_deliverable_availability']['ok'])
        self.assertFalse(j['delivery_ready'])
        (self.root/self.asset('hero')['path']).unlink()
        self.assertFalse(self.j()['delivery_ready'])

    def test_selected_master_and_context_remain_exact(self):
        self.enable();j=self.j();a=copy.deepcopy(self.file(j,'hero'))
        self.assertFalse(availability_gate(self.root,j,a,j['review_context'],self.cfg,'0'*64)['ok'])
        self.assertFalse(release_ready(a,'different'))
        a['file']['sha256']='0'*64
        self.assertFalse(release_ready(a,j['review_context']))

    def test_visual_role_reviews_are_advisory_but_closed_source_is_not(self):
        self.enable(); j=self.j(); a=copy.deepcopy(self.file(j,'hero'))
        a['fifth_photo_gate']={'ok':False,'issues':['Missing independent native review']}
        a['bottle_scale_qa_required']=True
        a['bottle_scale_qa_gate']={'ok':False,'issues':['Small product']}
        self.assertTrue(release_ready(a,j['review_context']))
        a['fourth_closed_box_required']=True
        with patch('image_request.verify_chain',return_value={'job':j['id'],'role':'studio_alt','contract_path':'x','contract':{}}), patch('fourth_closed_box_qa._file',side_effect=ValueError('Closed reference bytes changed')):
            marker=availability_gate(self.root,j,a,j['review_context'],self.cfg,a['master_sha256'])
        self.assertFalse(marker['ok'])
        self.assertIn('Closed reference bytes changed',marker['issues'])
        a['required_deliverable_availability']=marker
        self.assertFalse(release_ready(a,j['review_context']))

    def test_historical_scene_intent_does_not_replace_original_reference_truth(self):
        import json, hashlib
        self.enable();j=self.j();a=copy.deepcopy(self.file(j,'hero'))
        a['fourth_closed_box_required']=True
        chain={'job':j['id'],'role':'studio_alt','contract_path':'historical.json',
               'contract':{'packaging_evidence':{'reference':{'sha256':'original'}}}}
        report={'revision':'fourth-closed-box-r1','job':j['id'],
                'master_sha256':a['master_sha256'],
                'generation_binding_sha256':hashlib.sha256((self.root/a['generation_binding']).read_bytes()).hexdigest(),
                'outcome':'fail','context':'historical-context'}
        path=self.root/'source-report.json';path.write_text(json.dumps(report))
        proof={'path':str(path),'sha256':hashlib.sha256(path.read_bytes()).hexdigest()}
        with patch('image_request.verify_chain',return_value=chain), patch('fourth_closed_box_qa.validate_references',return_value=[{'reference':'authenticated'}]) as refs:
            marker=availability_gate(self.root,j,a,j['review_context'],self.cfg,a['master_sha256'],proof)
        self.assertTrue(marker['ok'])
        self.assertEqual(refs.call_args.kwargs,{'native':False})
        self.assertEqual(marker['closed_reference_proof'],proof)
        with patch('image_request.verify_chain',return_value=chain), patch('fourth_closed_box_qa.validate_references',side_effect=ValueError('Original identity mismatch')):
            self.assertFalse(availability_gate(self.root,j,a,j['review_context'],self.cfg,a['master_sha256'],proof)['ok'])

import copy
import sys
import unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
from media_qa import release_ready,AUTOMATED_VIDEO_CHECKS

class MediaQA(unittest.TestCase):
    def setUp(self):
        self.policy={'unavailable_perceptual_checks':'advisory','authorization_basis':'User requests automatic upload'}
        self.a={'role':'video','file':{'sha256':'exact'},'qa':{
            'status':'passed_automated','sha256':'exact','context':'current',
            'known_defects':[],'report':'report.json','report_sha256':'report-hash',
            'advisories':['audio_listening','normal_speed_playback'],
            'checks':dict.fromkeys(AUTOMATED_VIDEO_CHECKS,True)}}
    def test_automated_checks_require_explicit_policy_and_keep_advisories(self):
        self.assertFalse(release_ready(self.a,'current'))
        self.assertTrue(release_ready(self.a,'current',self.policy))
        self.assertEqual(self.a['qa']['advisories'],['audio_listening','normal_speed_playback'])
    def test_changed_file_or_context_never_releases(self):
        self.assertFalse(release_ready(self.a,'stale',self.policy))
        self.a['file']['sha256']='changed'
        self.assertFalse(release_ready(self.a,'current',self.policy))
    def test_every_failed_or_missing_check_blocks(self):
        for key in AUTOMATED_VIDEO_CHECKS:
            for value in [False,None,'true']:
                a=copy.deepcopy(self.a);a['qa']['checks'][key]=value
                self.assertFalse(release_ready(a,'current',self.policy))
    def test_known_defect_or_other_unreviewed_requirement_blocks(self):
        for update in [{'known_defects':['bad label']},{'advisories':['bottle_fidelity']},{'report_sha256':None},{'status':'pending'}]:
            a=copy.deepcopy(self.a);a['qa'].update(update)
            self.assertFalse(release_ready(a,'current',self.policy))
    def test_exception_is_not_for_still_images(self):
        self.a['role']='hero';self.assertFalse(release_ready(self.a,'current',self.policy))

    def test_new_shot_contract_needs_measured_label_payoff(self):
        self.a['shot_contract_revision']='video-shot-contract-r2'
        self.assertFalse(release_ready(self.a,'current',self.policy))
        self.a['qa']['checks']['front_label_payoff_visual']=True
        self.a['qa']['product_payoff']={'camera_settled':True,'label_facing_camera':True,'continuous_seconds':2.4,'ends_before_outro':True,'evidence':'inspected frame contact sheet'}
        self.assertTrue(release_ready(self.a,'current',self.policy))
        self.a['qa']['product_payoff']['continuous_seconds']=.7
        self.assertFalse(release_ready(self.a,'current',self.policy))

if __name__=='__main__':unittest.main()

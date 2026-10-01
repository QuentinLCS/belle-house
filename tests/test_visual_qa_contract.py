"""The QA record format in agents/roles/visual-qa.md must satisfy the real release check."""
import sys
import unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
from media_qa import release_ready, AUTOMATED_VIDEO_CHECKS


class VisualQaContract(unittest.TestCase):
    file = {'sha256': 'f' * 64}
    def image_qa(self, **extra):
        return {'status': 'passed', 'sha256': 'f' * 64, 'context': 'ctx', 'checked_at': '2026-10-06T03:00:00+00:00',
                'checks': {'label_fidelity': True}, 'known_defects': [], 'notes': 'looked', **extra}

    def test_documented_image_record_releases(self):
        self.assertTrue(release_ready({'role': 'hero', 'file': self.file, 'qa': self.image_qa()}, 'ctx'))

    def test_wrong_bytes_context_or_defect_blocks(self):
        self.assertFalse(release_ready({'role': 'hero', 'file': self.file, 'qa': self.image_qa(sha256='0' * 64)}, 'ctx'))
        self.assertFalse(release_ready({'role': 'hero', 'file': self.file, 'qa': self.image_qa()}, 'other'))
        self.assertFalse(release_ready({'role': 'hero', 'file': self.file, 'qa': self.image_qa(known_defects=['clipped label'])}, 'ctx'))

    def test_documented_r3_video_record_releases_and_needs_payoff(self):
        payoff = {'label_facing_camera': True, 'continuous_seconds': 1.2, 'ends_before_outro': True, 'evidence': ['frames 2.4-3.6s']}
        qa = self.image_qa(checks={'front_label_payoff_visual': True}, product_payoff=payoff)
        video = {'role': 'video', 'shot_contract_revision': 'video-shot-contract-r3', 'file': self.file, 'qa': qa}
        self.assertTrue(release_ready(video, 'ctx'))
        video['qa'] = self.image_qa(checks={'front_label_payoff_visual': True})
        self.assertFalse(release_ready(video, 'ctx'))

    def test_documented_passed_automated_record_releases_under_advisory_policy(self):
        qa = self.image_qa(status='passed_automated', advisories=['audio_listening', 'normal_speed_playback'],
                           report='outputs/x/video-qa.json', report_sha256='a' * 64,
                           checks={**{k: True for k in AUTOMATED_VIDEO_CHECKS}})
        video = {'role': 'video', 'file': self.file, 'qa': qa}
        policy = {'unavailable_perceptual_checks': 'advisory', 'authorization_basis': 'Quentin 28 Sep'}
        self.assertTrue(release_ready(video, 'ctx', policy))

    def test_r3_video_passed_automated_needs_payoff_and_technical_checks(self):
        payoff = {'label_facing_camera': True, 'continuous_seconds': 1.1, 'ends_before_outro': True, 'evidence': ['frames']}
        checks = {**{k: True for k in AUTOMATED_VIDEO_CHECKS}, 'front_label_payoff_visual': True}
        qa = self.image_qa(status='passed_automated', advisories=['audio_listening'], report='r.json', report_sha256='a' * 64,
                           checks=checks, product_payoff=payoff)
        video = {'role': 'video', 'shot_contract_revision': 'video-shot-contract-r3', 'file': self.file, 'qa': qa}
        policy = {'unavailable_perceptual_checks': 'advisory', 'authorization_basis': 'Quentin 28 Sep'}
        self.assertTrue(release_ready(video, 'ctx', policy))
        video['qa'] = {**qa, 'product_payoff': {**payoff, 'continuous_seconds': 0.8}}
        self.assertFalse(release_ready(video, 'ctx', policy))


if __name__ == '__main__':
    unittest.main()

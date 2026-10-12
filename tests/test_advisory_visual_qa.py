"""Advisory delivery keeps failures factual while retaining identity gates."""
import copy
import sqlite3
import unittest
from tests.test_image_qa_gate import GateFixture, POLICY
import automation_policy
from media_qa import release_ready
from desktop_delivery import bulk_correction_grant
from datetime import datetime, timezone, timedelta

ADVISORY = {'enabled': True, 'authorization_basis': 'User: all finished images should upload; QA informs rework.'}

class AdvisoryVisualQATests(GateFixture):
    def enable(self):
        self.config(image_qa_policy=POLICY, desktop_delivery={'advisory_visual_qa': ADVISORY})

    def test_failed_and_missing_visual_qa_release_without_rewriting_qa(self):
        self.enable()
        self.asset('hero')['qa']['status'] = 'failed'
        self.asset('hero')['qa']['known_defects'] = ['text contrast']
        del self.asset('notes')['qa']
        self.save()
        j = self.j()
        self.assertEqual(self.released(j), ('policy_accepted_advisory_visual_qa', True))
        self.assertEqual(self.file(j, 'hero')['qa']['status'], 'failed')
        self.assertFalse(self.file(j, 'hero')['image_qa_gate']['ok'])
        self.assertTrue(self.file(j, 'hero')['image_provenance_gate']['ok'])
        self.assertNotIn('qa', self.file(j, 'notes'))

    def test_default_and_missing_basis_still_hold(self):
        for policy in ({}, {'enabled': True}, {'enabled': False, 'authorization_basis': 'x'}):
            self.config(image_qa_policy=POLICY, desktop_delivery={'advisory_visual_qa': policy})
            self.assertFalse(self.released(self.j())[1])

    def test_forged_saved_provenance_and_derivation_tampering_hold(self):
        self.enable()
        self.asset('notes')['image_provenance_gate'] = {'ok': True}
        self.asset('notes')['visual_qa_advisory'] = ADVISORY
        self.asset('notes')['master_sha256'] = '0' * 64
        self.save()
        j = self.j()
        self.assertFalse(self.file(j, 'notes')['image_provenance_gate']['ok'])
        self.assertFalse(self.released(j)[1])

    def test_video_qa_is_not_advisory(self):
        self.enable()
        self.asset('video')['qa']['status'] = 'failed'
        self.save()
        self.assertFalse(self.released(self.j())[1])

    def test_missing_file_and_source_clearance_still_hold(self):
        self.enable()
        self.asset('hero')['reuse_cleared'] = False
        self.save()
        self.assertFalse(self.released(self.j())[1])
        self.asset('hero')['reuse_cleared'] = True
        (self.root / self.asset('hero')['path']).unlink()
        self.save()
        self.assertFalse(self.released(self.j())[1])

    def test_gate_context_and_file_binding_remain_exact(self):
        self.enable()
        a = copy.deepcopy(self.file(self.j(), 'notes'))
        self.assertFalse(release_ready(a, 'other-context'))
        a['file']['sha256'] = '0' * 64
        self.assertFalse(release_ready(a, self.context))

    def test_disabling_mode_invalidates_existing_advisory_acceptance(self):
        self.enable(); j = self.j()
        cfg = {**self.cfg, 'automation_policy': {'mode':'auto_accept_after_qa', 'workflow_approved':True}}
        c = sqlite3.connect(':memory:'); c.row_factory = sqlite3.Row
        self.addCleanup(c.close); automation_policy.init(c)
        c.execute('INSERT INTO automation_settings VALUES(1,1,1)')
        self.assertTrue(automation_policy.evaluate(c,cfg,j)['accepted'])
        self.assertTrue(automation_policy.current(c,cfg,j))
        disabled = {**cfg, 'desktop_delivery': {'advisory_visual_qa': {**ADVISORY,'enabled':False}}}
        self.assertFalse(automation_policy.current(c,disabled,j))

    def test_bulk_corrections_are_exact_expiring_and_attended(self):
        j = {'id': 'x', 'review_signature': 'abc'}
        now = datetime.now(timezone.utc)
        g = {'id': 'one', 'basis': 'User: upload all current corrections', 'review_signatures': {'x': 'abc'}, 'expires_at': (now + timedelta(hours=1)).isoformat()}
        cfg = {'desktop_delivery': {'bulk_correction_exceptions': [g]}}
        self.assertEqual(bulk_correction_grant(j, cfg, now), g)
        self.assertIsNone(bulk_correction_grant({**j, 'review_signature': 'changed'}, cfg, now))
        self.assertIsNone(bulk_correction_grant(j, cfg, now + timedelta(hours=2)))
        g['expires_at'] = '2027-01-01T12:00:00'
        self.assertIsNone(bulk_correction_grant(j, cfg, now))

if __name__ == '__main__':unittest.main()

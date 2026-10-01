import fcntl
import json
import sys
import tempfile
import threading
import unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import state_patch as sp


class StatePatchTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(); self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        (self.root / 'config').mkdir(); (self.root / 'data/state/reviews').mkdir(parents=True)
        self.config = self.root / 'config/workflow.json'; self.config.write_text('{"a": 1}\n')
        self.job = self.root / 'data/state/reviews/2026-10-06-morning.json'
        self.job.write_text(json.dumps({'product_name': 'X', 'assets': [{'id': 'hero-square', 'stage': 'draft'}]}, indent=2) + '\n')

    def read(self, path):
        return json.loads(path.read_text())

    def test_roles_only_replace_the_keys_they_own(self):
        sp.apply(self.job, 'scent-assessor', {'set': {'scent_assessment': {'revision': 1}}}, self.root, basis='t')
        self.assertEqual(self.read(self.job)['scent_assessment'], {'revision': 1})
        with self.assertRaisesRegex(ValueError, 'does not own: product_name'):
            sp.apply(self.job, 'scent-assessor', {'set': {'product_name': 'Y'}}, self.root, basis='t')
        self.assertEqual(self.read(self.job)['product_name'], 'X')

    def test_only_the_orchestrator_changes_config(self):
        with self.assertRaisesRegex(ValueError, 'Only the orchestrator'):
            sp.apply(self.config, 'product-intake', {'set': {'a': 2}}, self.root, basis='t')
        sp.apply(self.config, 'orchestrator', {'set': {'a': 2}}, self.root, basis='day plan')
        self.assertEqual(self.read(self.config), {'a': 2})

    def test_other_files_are_never_patchable(self):
        other = self.root / 'data/state/category-roundups.json'; other.write_text('{}')
        with self.assertRaisesRegex(ValueError, 'Only config'):
            sp.apply(other, 'orchestrator', {'set': {'x': 1}}, self.root, basis='t')

    def test_compositor_upserts_and_visual_qa_only_sets_qa(self):
        sp.apply(self.job, 'compositor', {'assets': [{'id': 'hero-square', 'stage': 'final'}, {'id': 'hero-story', 'stage': 'draft'}]}, self.root, basis='t')
        ids = [a['id'] for a in self.read(self.job)['assets']]
        self.assertEqual(ids, ['hero-square', 'hero-story'])
        sp.apply(self.job, 'visual-qa', {'assets': [{'id': 'hero-square', 'qa': {'status': 'passed'}}]}, self.root, basis='t')
        self.assertEqual(self.read(self.job)['assets'][0], {'id': 'hero-square', 'stage': 'final', 'qa': {'status': 'passed'}})
        with self.assertRaisesRegex(ValueError, 'only set the "qa"'):
            sp.apply(self.job, 'visual-qa', {'assets': [{'id': 'hero-square', 'stage': 'final', 'qa': {}}]}, self.root, basis='t')
        with self.assertRaisesRegex(ValueError, 'cannot create'):
            sp.apply(self.job, 'visual-qa', {'assets': [{'id': 'new', 'qa': {}}]}, self.root, basis='t')
        with self.assertRaisesRegex(ValueError, 'may not change assets'):
            sp.apply(self.job, 'art-director', {'assets': [{'id': 'x'}]}, self.root, basis='t')

    def test_stale_patch_is_rejected_and_every_change_is_journaled_with_backup(self):
        before = sp.sha(self.job.read_bytes())
        sp.apply(self.job, 'product-intake', {'set': {'size': '100 ml'}}, self.root, basis='intake', expect_sha256=before)
        with self.assertRaisesRegex(ValueError, 'changed since'):
            sp.apply(self.job, 'product-intake', {'set': {'size': '50 ml'}}, self.root, basis='intake', expect_sha256=before)
        lines = [json.loads(l) for l in (self.root / 'data/state/state-patches.jsonl').read_text().splitlines()]
        self.assertEqual([l['phase'] for l in lines], ['intent', 'applied'])  # the stale patch left no trace
        record = lines[1]
        backup = self.root / 'data/state/state-patch-backups' / self.job.name / (record['before_sha256'][:16] + '.json')
        self.assertEqual(sp.sha(backup.read_bytes()), before)
        with self.assertRaisesRegex(ValueError, 'basis'):
            sp.apply(self.job, 'product-intake', {'set': {'size': '1'}}, self.root, basis=' ')

    def test_parallel_writers_never_lose_each_others_keys(self):
        roles = [('product-intake', 'size'), ('scent-assessor', 'scent_assessment'), ('celebrity-researcher', 'celebrity_assessment'),
                 ('motion-director', 'motion_brief'), ('art-director', 'scene_contracts')]
        threads = [threading.Thread(target=sp.apply, args=(self.job, r, {'set': {k: r}}, self.root), kwargs={'basis': 't'}) for r, k in roles]
        for t in threads: t.start()
        for t in threads: t.join()
        state = self.read(self.job)
        for r, k in roles:
            self.assertEqual(state[k], r)

    def test_config_waits_for_the_delivery_worker_lock(self):
        lock = (self.root / 'data/state/desktop-delivery.lock').open('a'); fcntl.flock(lock, fcntl.LOCK_EX)
        try:
            with self.assertRaisesRegex(ValueError, 'stayed locked'):
                sp.apply(self.config, 'orchestrator', {'set': {'a': 3}}, self.root, basis='t', wait_seconds=0)
        finally:
            lock.close()
        self.assertEqual(self.read(self.config), {'a': 1})


    def test_compositor_cannot_author_qa_or_approval(self):
        for field in ('qa', 'review', 'approved'):
            with self.assertRaisesRegex(ValueError, 'may not set QA or approval'):
                sp.apply(self.job, 'compositor', {'assets': [{'id': 'hero-square', field: {'status': 'passed'}}]}, self.root, basis='t')
        self.assertNotIn('qa', self.read(self.job)['assets'][0])

    def test_symlinked_target_is_refused(self):
        link = self.root / 'data/state/reviews/2026-10-07-morning.json'
        link.symlink_to(self.config)
        with self.assertRaisesRegex(ValueError, 'symlink'):
            sp.apply(link, 'orchestrator', {'set': {'a': 9}}, self.root, basis='t')
        self.assertEqual(self.read(self.config), {'a': 1})

    def test_unwritable_journal_aborts_before_any_change(self):
        journal = self.root / 'data/state/state-patches.jsonl'; journal.mkdir()  # cannot be opened for append
        with self.assertRaises(OSError):
            sp.apply(self.job, 'product-intake', {'set': {'size': '9 ml'}}, self.root, basis='t')
        self.assertNotIn('size', self.read(self.job))
        self.assertEqual([p.name for p in self.job.parent.iterdir() if p.name.endswith('.tmp')], [])

if __name__ == '__main__':
    unittest.main()

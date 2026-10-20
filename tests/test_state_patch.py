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

    def test_backup_pruning_keeps_recent_and_uncommitted_snapshots(self):
        for i in range(5):sp.apply(self.job,'scent-assessor',{'set':{'scent_assessment':{'revision':i}}},self.root,basis='reviewed revision')
        folder=self.root/'data/state/state-patch-backups'/self.job.name
        unknown=folder/('f'*16+'.json');unknown.write_text('{"unrecorded":true}')
        result=sp.prune_backups(self.root,keep=2)
        self.assertEqual(result['removed_files'],3)
        self.assertEqual(len(list(folder.glob('*.json'))),3)
        self.assertTrue(unknown.exists());self.assertEqual(self.read(self.job)['scent_assessment']['revision'],4)

    def test_backup_pruning_preserves_an_unresolved_intent(self):
        for i in range(4):sp.apply(self.job,'scent-assessor',{'set':{'scent_assessment':{'revision':i}}},self.root,basis='reviewed revision')
        journal=self.root/'data/state/state-patches.jsonl'
        rows=[json.loads(x) for x in journal.read_text().splitlines()]
        oldest=rows[0]
        with journal.open('a') as f:f.write(json.dumps({**oldest,'at':'interrupted','phase':'intent'})+'\n')
        sp.prune_backups(self.root,keep=2)
        self.assertTrue((self.root/'data/state/state-patch-backups'/self.job.name/(oldest['before_sha256'][:16]+'.json')).exists())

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

    def test_feedback_registry_is_orchestrator_only(self):
        path = self.root / 'memory/feedback-rules.json'
        path.parent.mkdir(); path.write_text('{"rules": []}')
        for role in sp.OWNERSHIP:
            if role == 'orchestrator':continue
            with self.assertRaisesRegex(ValueError, 'Only the orchestrator'):
                sp.apply(path, role, {'set': {'rules': ['new']}}, self.root, basis='test')
        sp.apply(path, 'orchestrator', {'set': {'rules': ['new']}}, self.root, basis='user feedback')
        self.assertEqual(self.read(path)['rules'], ['new'])

    def test_day_plan_first_write_is_orchestrator_only_and_journalled(self):
        path = self.root/'data/state/day-plans/2026-10-03.json'
        patch = {'set': {'video_job':'j'}}
        with self.assertRaisesRegex(ValueError,'Only the orchestrator'):
            sp.apply(path,'product-intake',patch,self.root,basis='test')
        sp.apply(path,'orchestrator',patch,self.root,basis='day plan')
        self.assertEqual(self.read(path),{'video_job':'j'})
        records=[json.loads(line) for line in (self.root/'data/state/state-patches.jsonl').read_text().splitlines()]
        self.assertEqual(records[-1]['file'],'data/state/day-plans/2026-10-03.json')
        self.assertTrue((self.root/'data/state/state-patch-backups/2026-10-03.json').is_dir())
        with self.assertRaises(ValueError):
            sp.apply(path,'orchestrator',{'assets':[{'id':'a'}]},self.root,basis='invalid')

    def test_day_plan_rejects_invalid_names_dates_and_symlinks(self):
        for name in ('x.json','2026-13-01.json','2026-02-29.json','.2026-10-03.json','../2026-10-03.json'):
            with self.assertRaises(ValueError):
                sp.apply(self.root/'data/state/day-plans'/name,'orchestrator',{'set':{'x':1}},self.root,basis='test')
        folder=self.root/'data/state/day-plans';folder.mkdir(exist_ok=True)
        link=folder/'2026-10-03.json';link.symlink_to(self.config)
        with self.assertRaisesRegex(ValueError,'symlink'):
            sp.apply(link,'orchestrator',{'set':{'x':1}},self.root,basis='test')

    def test_source_use_audits_are_orchestrator_only_and_preserve_existing_entries(self):
        path = self.root / 'data/state/source-use-audits.json'
        path.write_text('{"old": {"status": "retained"}}\n')
        before = path.read_bytes()
        patch = {'set': {'new': {'status': 'generated_output_provenance_checked'}}}
        for role in (*sp.OWNERSHIP, 'unknown-role'):
            with self.assertRaisesRegex(ValueError, 'Only the orchestrator'):
                sp.apply(path, role, patch, self.root, basis='test')
            self.assertEqual(path.read_bytes(), before)
        with self.assertRaisesRegex(ValueError, 'no assets'):
            sp.apply(path, 'orchestrator', {'assets': [{'id': 'x'}]}, self.root, basis='test')
        sp.apply(path, 'orchestrator', patch, self.root, basis='verified provenance',
                 expect_sha256=sp.sha(before))
        self.assertEqual(self.read(path)['old'], {'status': 'retained'})
        self.assertIn('new', self.read(path))
        with self.assertRaisesRegex(ValueError, 'changed since'):
            sp.apply(path, 'orchestrator', patch, self.root, basis='stale', expect_sha256=sp.sha(before))
        journal = (self.root / 'data/state/state-patches.jsonl').read_text()
        self.assertIn('source-use-audits.json', journal)
        self.assertTrue((self.root / 'data/state/state-patch-backups/source-use-audits.json' /
                         (sp.sha(before)[:16] + '.json')).exists())

    def test_completion_cleanup_config_is_orchestrator_only(self):
        path = self.root / 'data/state/completion-cleanup.json'
        for role in sp.OWNERSHIP:
            if role == 'orchestrator':continue
            with self.assertRaisesRegex(ValueError, 'Only the orchestrator'):
                sp.apply(path, role, {'set': {'revision': 'completion-cleanup-r1'}}, self.root, basis='t')
        self.assertFalse(path.exists())
        sp.apply(path, 'orchestrator', {'set': {'revision': 'completion-cleanup-r1', 'active_jobs': {}}}, self.root,
                 expect_sha256=sp.sha(b'{}'), basis='root adoption of completion-cleanup-r1')
        self.assertEqual(self.read(path), {'revision': 'completion-cleanup-r1', 'active_jobs': {}})

    def test_automatic_input_copies_receipt_is_the_only_orchestrator_authorization(self):
        auth = self.root / 'data/state/authorizations'; auth.mkdir(parents=True)
        path = auth / 'automatic-input-copies-r1.json'
        for role in sp.OWNERSHIP:
            with self.assertRaisesRegex(ValueError, 'Only the orchestrator'):
                sp.apply(path, role, {'set': {'revision': 'automatic-input-copies-r1'}}, self.root, basis='t')
        self.assertFalse(path.exists())
        sp.apply(path, 'orchestrator', {'set': {'revision': 'automatic-input-copies-r1'}}, self.root,
                 expect_sha256=sp.sha(b'{}'), basis='root adoption of the standing receipt')
        self.assertEqual(self.read(path), {'revision': 'automatic-input-copies-r1'})
        r2 = auth / 'automatic-input-copies-r2.json'  # AGENTS r136 row groups: its own exact orchestrator-only receipt
        with self.assertRaisesRegex(ValueError, 'Only the orchestrator'):
            sp.apply(r2, 'art-director', {'set': {'revision': 'automatic-input-copies-r2'}}, self.root, basis='t')
        sp.apply(r2, 'orchestrator', {'set': {'revision': 'automatic-input-copies-r2'}}, self.root,
                 expect_sha256=sp.sha(b'{}'), basis='root adoption of the row-group receipt')
        self.assertEqual(self.read(path), {'revision': 'automatic-input-copies-r1'})  # r1 untouched
        for name in ('automatic-input-copies-r3.json', 'variant-group-revision-2026-10-22-midday.json',
                     'variant-group-revision-2026-10-24-midday.json'):  # one-off replacement receipts: orchestrator only
            with self.assertRaisesRegex(ValueError, 'Only the orchestrator'):
                sp.apply(auth / name, 'art-director', {'set': {'x': 1}}, self.root, basis='t')
            sp.apply(auth / name, 'orchestrator', {'set': {'x': 1}}, self.root, expect_sha256=sp.sha(b'{}'), basis='t')
        for name in ('automatic-input-copies-r4.json', 'variant-group-revision-2026-10-19-midday.json',
                     'other-r1.json'):  # neighbouring authorizations stay closed
            (auth / name).write_text('{}')
            with self.assertRaisesRegex(ValueError, 'Only config'):
                sp.apply(auth / name, 'orchestrator', {'set': {'x': 1}}, self.root, basis='t')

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

class DocumentReplacementTests(unittest.TestCase):
    setUp=StatePatchTests.setUp
    read=StatePatchTests.read

    def test_review_replacement_removes_stale_fields_and_preserves_backup(self):
        before=self.job.read_bytes();replacement={'product_name':'New product','assets':[]}
        r=sp.apply(self.job,'orchestrator',{'replace_document':replacement},self.root,expect_sha256=sp.sha(before),basis='Intentional source replacement')
        self.assertEqual(self.read(self.job),replacement);self.assertEqual(r['operation'],'replace_document')
        backup=self.root/'data/state/state-patch-backups'/self.job.name/(sp.sha(before)[:16]+'.json')
        self.assertEqual(backup.read_bytes(),before)
        with self.assertRaisesRegex(ValueError,'changed since'):
            sp.apply(self.job,'orchestrator',{'replace_document':{}},self.root,expect_sha256=sp.sha(before),basis='Stale')
        self.assertEqual(self.read(self.job),replacement)

    def test_role_target_type_and_expected_hash_restrictions(self):
        for role in (*sp.OWNERSHIP,'unknown'):
            with self.subTest(role=role),self.assertRaisesRegex(ValueError,'Only the orchestrator'):
                sp.apply(self.job,role,{'replace_document':{}},self.root,expect_sha256=sp.sha(self.job.read_bytes()),basis='Denied')
        cases=[(self.config,{'replace_document':{}}),(self.job,{'replace_document':[]}),(self.job,{'replace_document':{},'set':{}}),
               (self.root/'data/queue.json',{'replace_document':{'jobs':[{'id':'x'},{'id':'x'}]}}),
               (self.root/'data/state/delivery-source-reconciliations.json',{'replace_document':{}}),
               (self.root/'data/state/delivery-source-reconciliations.json',{'replace_document':[1]})]
        for path,patch in cases:
            with self.subTest(path=path,patch=patch),self.assertRaises(ValueError):
                sp.apply(path,'orchestrator',patch,self.root,expect_sha256=sp.sha(b'{}'),basis='Denied')
        with self.assertRaisesRegex(ValueError,'expected SHA'):
            sp.apply(self.job,'orchestrator',{'replace_document':{}},self.root,basis='Missing binding')

    def test_desktop_transaction_reuses_handle_without_deadlock(self):
        queue=self.root/'data/queue.json';queue.write_text('{"jobs": []}')
        rec=self.root/'data/state/delivery-source-reconciliations.json';rec.write_text('[]')
        with sp.desktop_transaction(self.root,wait_seconds=0) as lock:
            sp.apply(self.config,'orchestrator',{'set':{'a':2}},self.root,basis='Root transaction',desktop_lock=lock,wait_seconds=0)
            sp.apply(queue,'orchestrator',{'replace_document':{'jobs':[{'id':'new'}]}},self.root,expect_sha256=sp.sha(queue.read_bytes()),basis='New queue',desktop_lock=lock,wait_seconds=0)
            sp.apply(rec,'orchestrator',{'replace_document':[{'job':'new'}]},self.root,expect_sha256=sp.sha(rec.read_bytes()),basis='New reconciliation',desktop_lock=lock,wait_seconds=0)
            sp.apply(self.job,'orchestrator',{'replace_document':{'assets':[]}},self.root,expect_sha256=sp.sha(self.job.read_bytes()),basis='Archived old review first',desktop_lock=lock,wait_seconds=0)
            self.assertFalse(lock.closed)
            with (self.root/'data/state/desktop-delivery.lock').open('a') as rival:
                with self.assertRaises(BlockingIOError):fcntl.flock(rival,fcntl.LOCK_EX|fcntl.LOCK_NB)
        self.assertEqual(self.read(queue)['jobs'],[{'id':'new'}]);self.assertEqual(self.read(rec),[{'job':'new'}])


class FolderRoutePatchTests(unittest.TestCase):
    setUp=StatePatchTests.setUp
    read=StatePatchTests.read

    def test_exact_target_orchestrator_hash_and_shared_lock(self):
        path=self.root/'data/state/folder-routes.json';path.write_text('{"routes": {"old": {"id": "old-id"}}}')
        original=path.read_bytes();digest=sp.sha(original)
        patch={'set':{'routes':{'old':{'id':'old-id'},'new':{'id':'new-id'}}}}
        for role in (*sp.OWNERSHIP,'unknown'):
            with self.subTest(role=role),self.assertRaisesRegex(ValueError,'Only the orchestrator'):
                sp.apply(path,role,patch,self.root,expect_sha256=digest,basis='Denied')
        with self.assertRaises(ValueError):
            sp.apply(path.with_name('folder-routes-other.json'),'orchestrator',patch,self.root,basis='Wrong target')
        with self.assertRaises(ValueError):
            sp.apply(path,'orchestrator',{'replace_document':{}},self.root,expect_sha256=digest,basis='No whole replacement')
        self.assertEqual(sp.lock_path(sp.target_kind(path,self.root),path,self.root),self.root/'data/state/desktop-delivery.lock')
        with sp.desktop_transaction(self.root,wait_seconds=0) as lock:
            sp.apply(path,'orchestrator',patch,self.root,expect_sha256=digest,basis='Verified new folders',desktop_lock=lock,wait_seconds=0)
        self.assertEqual(self.read(path)['routes']['new']['id'],'new-id')
        with self.assertRaisesRegex(ValueError,'changed since'):
            sp.apply(path,'orchestrator',patch,self.root,expect_sha256=digest,basis='Stale')
        backup=self.root/'data/state/state-patch-backups'/path.name/(digest[:16]+'.json')
        self.assertEqual(backup.read_bytes(),original)

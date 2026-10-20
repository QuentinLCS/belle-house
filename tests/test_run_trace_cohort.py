"""Phase 2 builder (scripts/run_trace_cohort.py): completion freshness, config pin, Store-backed discovery, handoff.

Real temp files, git and sqlite (fixtures from the cleanup lifecycle suite); only the desktop lock, lsof and the
launchd plist location are patched. Run from the repo root: .venv/bin/python -m unittest tests.test_run_trace_cohort
"""
import json
import sys
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import completed_artifact_cleanup as cleanup  # noqa: E402
import output_archive  # noqa: E402
import run_trace_cohort  # noqa: E402
from test_cleanup_lifecycle_20261019 import Base  # noqa: E402
from test_completed_cleanup_safety import file_sha256  # noqa: E402

JOB = '2026-10-30-midday'


class PhaseTwo(Base):
    def setUp(self):
        super().setUp()
        self.export = self.file(f'outputs/{JOB}-final/hero-square.png')   # a delivered final, outside the trace run
        self.tid, body = self.transfer(self.export, job=JOB, slot='hero:square')
        self.review_sha = self.review(JOB, {'assets': []})
        self.attempts_sha = self.attempts(JOB)
        self.trace = self.file('outputs/run/review-x/notes.json', json.dumps({'job': JOB, 'note': 'qa trace'}).encode())
        self.preview = self.file('outputs/run/review-x/preview.png')
        self.config = self.root / 'data/state/completion-cleanup.json'
        self.handoff = self.root / 'outputs/cleanup-20261019/phase2'
        self.configure()

    def configure(self, **extra):
        self.config.write_text(json.dumps({'revision': 'completion-cleanup-r1', 'authorization': self.auth,
                                           'active_jobs': {}, 'active_directories': [], **extra}))

    def record(self, with_plan=True):
        """The read-side record completion_cleanup writes (with_plan) or an older archive record (without)."""
        plan = None
        if with_plan:
            proof = {'revision': 'completed-job-artifact-proof-r1', 'job': JOB,
                     'snapshot': {'source_row': 7, 'brief_revision': 'b1'}, 'complete_required_membership': True,
                     'review_sha256': self.review_sha, 'attempts_sha256': self.attempts_sha,
                     'required_slots': [{'slot': 'hero:square', 'sha256': file_sha256(self.export), 'transfer_id': self.tid}],
                     'transfer_ids': [self.tid], 'quality_pass_claimed': False}
            path = self.file('data/state/cleanup-retained-receipts/completion-cleanup/proofs/p.json', json.dumps(proof).encode())
            plan = {'path': str(path), 'sha256': file_sha256(path)}
        record = {'revision': 'delivered-output-cleanup-r1', 'mode': 'final_outputs_only', 'job': JOB, 'status': 'removed',
                  'members': {}, 'final_transfer_ids': [self.tid],
                  'snapshot': {'id': JOB, 'source_row': 7, 'brief_revision': 'b1', 'photo_set_complete': True}}
        if plan:
            record['technical_completion'] = {'technical_availability_complete': True, 'quality_pass_claimed': False,
                                              'completion_plan': plan}
        output_archive.save(self.store, record)

    def build(self):
        return run_trace_cohort.build(self.root, self.config, self.handoff / 'proofs', store=self.store)

    def paths(self, result):
        return sorted(m['path'] for m in result['members'])

    def test_record_from_the_initial_clean_makes_its_traces_eligible_and_pins_the_config(self):
        self.record()
        result = self.build()
        self.assertEqual(self.paths(result), sorted([str(self.trace), str(self.preview)]))
        self.assertEqual(result['completion_config'], {'path': str(self.config.resolve()), 'sha256': file_sha256(self.config)})

    def test_reopened_job_is_held_review_attempts_or_brief(self):
        self.record()
        for change in ('review', 'attempts', 'brief'):
            with self.subTest(change=change):
                if change == 'review':
                    self.review(JOB, {'assets': [{'path': 'new-master.png'}]})
                elif change == 'attempts':
                    (self.root / 'data/state/first-try-generation-attempts.json').write_text(json.dumps(
                        {'attempts': [{'job': JOB, 'request_id': 'r9', 'status': 'completed'}]}))
                else:
                    self.queue['jobs'][0]['brief_revision'] = 'b2'
                result = self.build()
                self.assertEqual(result['members'], [])
                self.assertIn(JOB, result['proof_replay_failures'])
                # restore for the next case
                self.review(JOB, {'assets': []})
                (self.root / 'data/state/first-try-generation-attempts.json').unlink(missing_ok=True)
                self.queue['jobs'][0]['brief_revision'] = 'b1'

    def test_older_record_needs_a_root_redeclaration(self):
        self.record(with_plan=False)
        held = self.build()
        self.assertEqual(held['members'], [])
        self.assertIn('not re-declared', held['proof_replay_failures'][JOB])
        self.configure(archived_job_declarations={JOB: {'source_row': 7, 'brief_revision': 'b1',
                                                         'review_sha256': self.review_sha, 'attempts_sha256': self.attempts_sha}})
        result = self.build()
        self.assertEqual(self.paths(result), sorted([str(self.trace), str(self.preview)]))
        proof = json.loads(Path(result['completed_jobs'][JOB]['proof']['path']).read_text())
        self.assertTrue(Path(result['completed_jobs'][JOB]['proof']['path']).is_relative_to(self.handoff))
        self.assertEqual((proof['review_sha256'], proof['attempts_sha256']), (self.review_sha, self.attempts_sha))
        self.review(JOB, {'assets': [{'path': 'reopened.png'}]})   # stale declaration after a reopen: held again
        self.assertEqual(self.build()['members'], [])

    def test_last_studio_contract_of_a_fallback_proved_job_is_kept(self):
        self.record(with_plan=False)
        self.configure(archived_job_declarations={JOB: {'source_row': 7, 'brief_revision': 'b1',
                                                         'review_sha256': self.review_sha, 'attempts_sha256': self.attempts_sha}})
        contract = self.file('outputs/run/review-x/studio-contract.json', json.dumps(
            {'job': JOB, 'role': 'studio', 'studio_set_kind': 'ingredients', 'studio_ingredient_roles': ['studio'],
             'studio_ingredients': {'notes': [{'id': 'n1'}]}}).encode())
        result = self.build()
        self.assertNotIn(str(contract), self.paths(result))
        self.assertIn(str(self.preview), self.paths(result))
        # with a completion plan that records the allocation, the contract may go
        self.record(with_plan=True)
        plan = output_archive.record(self.store, JOB)['technical_completion']['completion_plan']
        proof = json.loads(Path(plan['path']).read_text())
        def allocate(entries):
            proof['studio_allocation'] = entries
            Path(plan['path']).write_text(json.dumps(proof))
            record = output_archive.record(self.store, JOB)
            record['technical_completion']['completion_plan']['sha256'] = file_sha256(Path(plan['path']))
            output_archive.save(self.store, record)
            return self.paths(self.build())
        pin = {'path': str(contract.relative_to(self.root)), 'sha256': file_sha256(contract)}
        exact = {'role': 'studio', 'status': 'known', 'studio_set_kind': 'ingredients',
                 'studio_ingredient_roles': ['studio'], 'studio_ingredient_note_ids': ['n1'], 'contract': pin}
        self.assertNotIn(str(contract), allocate([{**exact, 'status': 'unknown'}]))              # unknown entry
        self.assertNotIn(str(contract), allocate([{'role': 'studio', 'status': 'known', 'studio_set_kind': 'ingredients', 'contract': pin}]))  # incomplete
        self.assertNotIn(str(contract), allocate([{**exact, 'studio_ingredient_note_ids': ['n2']}]))  # other notes
        self.assertNotIn(str(contract), allocate([{k: v for k, v in exact.items() if k != 'contract'}]))  # no contract pin
        self.assertIn(str(contract), allocate([exact]))                                         # exact pinned facts

    def test_allocation_is_matched_per_photograph_and_pinned_contract(self):
        self.record()
        facts = {'studio_set_kind': 'creative', 'studio_ingredient_roles': ['studio'], 'studio_ingredients': {'notes': [{'id': 'n1'}]}}
        alt = self.file('outputs/run/review-x/studio-alt.json', json.dumps({'job': JOB, 'role': 'studio_alt', **facts}).encode())
        fifth = self.file('outputs/run/review-x/studio-fifth.json', json.dumps({'job': JOB, 'role': 'studio_fifth', **facts}).encode())
        alt_copy = self.file('outputs/run/review-y/studio-alt-copy.json', alt.read_bytes())        # identical bytes, other path
        stale = self.file('outputs/run/review-x/studio-extra.json', json.dumps({'job': JOB, 'role': 'extra', **facts}).encode())
        roleless = self.file('outputs/run/review-x/no-role.json', json.dumps({'job': JOB, **facts}).encode())
        plan = output_archive.record(self.store, JOB)['technical_completion']['completion_plan']
        proof = json.loads(Path(plan['path']).read_text())
        known = {'status': 'known', 'studio_set_kind': 'creative', 'studio_ingredient_roles': ['studio'], 'studio_ingredient_note_ids': ['n1']}
        proof['studio_allocation'] = [
            {**known, 'role': 'studio_alt', 'contract_role': 'studio_alt', 'contract': {'path': 'x', 'sha256': file_sha256(alt)}},
            # same job, same facts, other photograph: unknown, and even a known entry pinning alt's bytes must not serve it
            {'status': 'unknown', 'role': 'studio_fifth'},
            {**known, 'role': 'studio_fifth', 'contract_role': 'studio_fifth', 'contract': {'path': 'x', 'sha256': file_sha256(alt)}},
            {**known, 'role': 'extra', 'contract_role': 'extra', 'contract': {'path': 'x', 'sha256': '0' * 64}}]
        Path(plan['path']).write_text(json.dumps(proof))
        record = output_archive.record(self.store, JOB)
        record['technical_completion']['completion_plan']['sha256'] = file_sha256(Path(plan['path']))
        output_archive.save(self.store, record)
        paths = self.paths(self.build())
        self.assertIn(str(alt), paths)          # own job, role, exact pinned bytes, equal facts
        self.assertIn(str(alt_copy), paths)     # duplicate path with the exact same bytes, job, role and facts
        self.assertNotIn(str(fifth), paths)     # identical facts, but its own bytes are not the pinned contract
        self.assertNotIn(str(stale), paths)     # pin names other bytes
        self.assertNotIn(str(roleless), paths)  # no role

    def test_contract_without_its_own_job_or_with_another_roles_pin_is_kept(self):
        self.record()
        facts = {'studio_set_kind': 'creative', 'studio_ingredient_roles': ['studio'], 'studio_ingredients': {'notes': [{'id': 'n1'}]}}
        jobless = self.file('outputs/run/review-x/jobless.json', json.dumps({'role': 'studio_alt', **facts}).encode())
        swapped = self.file('outputs/run/review-x/swapped.json', json.dumps({'job': JOB, 'role': 'studio_fifth', **facts}).encode())
        plan = output_archive.record(self.store, JOB)['technical_completion']['completion_plan']
        proof = json.loads(Path(plan['path']).read_text())
        known = {'status': 'known', 'studio_set_kind': 'creative', 'studio_ingredient_roles': ['studio'], 'studio_ingredient_note_ids': ['n1']}
        proof['studio_allocation'] = [
            {**known, 'role': 'studio_alt', 'contract_role': 'studio_alt', 'contract': {'path': 'x', 'sha256': file_sha256(jobless)}},
            {**known, 'role': 'studio_alt', 'contract_role': 'studio_alt', 'contract': {'path': 'y', 'sha256': file_sha256(swapped)}}]
        Path(plan['path']).write_text(json.dumps(proof))
        record = output_archive.record(self.store, JOB)
        record['technical_completion']['completion_plan']['sha256'] = file_sha256(Path(plan['path']))
        output_archive.save(self.store, record)
        paths = self.paths(self.build())
        self.assertNotIn(str(jobless), paths)   # single-job unit and pinned bytes, but no job of its own: kept
        self.assertNotIn(str(swapped), paths)   # its exact bytes are pinned, but under another photograph's role: kept

    def test_another_jobs_allocation_never_admits_a_contract(self):
        self.record()   # JOB's plan; give it an allocation matching facts that belong to job B's contract
        plan = output_archive.record(self.store, JOB)['technical_completion']['completion_plan']
        proof = json.loads(Path(plan['path']).read_text())
        proof['studio_allocation'] = [{'role': 'studio', 'status': 'known', 'studio_set_kind': 'ingredients',
                                       'studio_ingredient_roles': ['studio'], 'studio_ingredient_note_ids': ['n1']}]
        Path(plan['path']).write_text(json.dumps(proof))
        record = output_archive.record(self.store, JOB)
        record['technical_completion']['completion_plan']['sha256'] = file_sha256(Path(plan['path']))
        output_archive.save(self.store, record)
        other = '2026-10-31-midday'   # B: re-declared older record, no allocation
        self.queue['jobs'].append({'id': other, 'source_row': 8, 'brief_revision': 'b2'})
        b_export = self.file(f'outputs/{other}-final/hero-square.png')
        b_tid, _ = self.transfer(b_export, job=other, slot='hero:square')
        output_archive.save(self.store, {'revision': 'delivered-output-cleanup-r1', 'mode': 'final_outputs_only', 'job': other,
                                         'status': 'removed', 'members': {}, 'final_transfer_ids': [b_tid],
                                         'snapshot': {'id': other, 'source_row': 8, 'brief_revision': 'b2'}})
        self.configure(archived_job_declarations={other: {'source_row': 8, 'brief_revision': 'b2',
                                                           'review_sha256': self.review(other, {'assets': []}),
                                                           'attempts_sha256': self.attempts(other)}})
        b_contract = self.file('outputs/run/review-x/b-contract.json', json.dumps(
            {'job': other, 'studio_set_kind': 'ingredients', 'studio_ingredient_roles': ['studio'],
             'studio_ingredients': {'notes': [{'id': 'n1'}]}}).encode())
        ambiguous = self.file('outputs/run/review-x/unowned-contract.json', json.dumps(
            {'studio_set_kind': 'ingredients', 'studio_ingredient_roles': ['studio'], 'studio_ingredients': {'notes': [{'id': 'n1'}]}}).encode())
        result = self.build()
        self.assertIn(other, result['completed_jobs'])
        self.assertNotIn(str(b_contract), self.paths(result))    # A's matching facts do not stand in for B
        self.assertNotIn(str(ambiguous), self.paths(result))     # the unit names two jobs: owner ambiguous

    def test_older_plan_without_pins_or_missing_needs_and_accepts_a_redeclaration(self):
        for variant in ('no-pins', 'missing'):
            with self.subTest(variant=variant):
                self.configure()
                self.record(with_plan=True)
                record = output_archive.record(self.store, JOB)
                plan = record['technical_completion']['completion_plan']
                if variant == 'no-pins':
                    old = json.loads(Path(plan['path']).read_text())
                    old.pop('review_sha256'); old.pop('attempts_sha256')
                    Path(plan['path']).write_text(json.dumps(old))
                    plan['sha256'] = file_sha256(Path(plan['path']))
                else:
                    plan['path'] = str(self.root / 'gone/plan.json')
                output_archive.save(self.store, record)
                self.assertEqual(self.build()['members'], [])
                self.configure(archived_job_declarations={JOB: {'source_row': 7, 'brief_revision': 'b1',
                                                                 'review_sha256': self.review_sha, 'attempts_sha256': self.attempts_sha}})
                self.assertEqual(self.paths(self.build()), sorted([str(self.trace), str(self.preview)]))

    def test_unresolved_attempt_pinned_by_a_redeclaration_is_held(self):
        self.record(with_plan=False)
        (self.root / 'data/state/first-try-generation-attempts.json').write_text(json.dumps(
            {'attempts': [{'job': JOB, 'request_id': 'r1', 'status': 'failed'}]}))   # failed, never reconciled
        self.configure(archived_job_declarations={JOB: {'source_row': 7, 'brief_revision': 'b1', 'review_sha256': self.review_sha,
                                                         'attempts_sha256': self.attempts(JOB)}})   # declared over that ledger
        result = self.build()
        self.assertEqual(result['members'], [])
        self.assertIn('not terminal', result['proof_replay_failures'][JOB])
        self.assertFalse((self.handoff / 'proofs').exists() and any((self.handoff / 'proofs').iterdir()))

    def test_applying_the_manifest_rechecks_config_and_freshness(self):
        self.record()
        result = self.build()
        pin = self.write_manifest(result, 'p2.json')
        self.configure(active_jobs={JOB: 'reopened after phase 2 was staged'})
        with self.assertRaisesRegex(ValueError, 'config changed since this cohort was staged'):
            self.apply_manifest(pin, 'p2a.jsonl')
        self.assertTrue(self.trace.exists())
        self.configure()
        result = self.build()
        self.review(JOB, {'assets': [{'path': 'reopened.png'}]})   # reopened after staging, config unchanged
        pin = self.write_manifest(result, 'p2b.json')
        with self.assertRaisesRegex(ValueError, 'review changed'):
            self.apply_manifest(pin, 'p2b.jsonl')
        self.review(JOB, {'assets': []})
        pin = self.write_manifest(self.build(), 'p2c.json')
        self.assertEqual(self.apply_manifest(pin, 'p2c.jsonl')['status'], 'completed')
        self.assertFalse(self.trace.exists() or self.preview.exists())
        self.assertTrue(self.export.exists())   # the delivered final is not a trace member

    def test_job_seen_only_in_a_held_unit_still_protects_what_it_uses(self):
        self.record()
        other = '2026-10-31-midday'   # proven-complete job A that only appears in a held unit (with active job B)
        self.queue['jobs'].append({'id': other, 'source_row': 8, 'brief_revision': 'b2'})
        used = self.file('outputs/run/review-x/shared.png')   # in C's eligible unit, used by A's review
        a_export = self.file(f'outputs/{other}-final/hero-square.png')
        a_tid, _ = self.transfer(a_export, job=other, slot='hero:square')
        a_review = self.review(other, {'assets': [{'path': str(used.relative_to(self.root))}]})
        proof = {'revision': 'completed-job-artifact-proof-r1', 'job': other,
                 'snapshot': {'source_row': 8, 'brief_revision': 'b2'}, 'complete_required_membership': True,
                 'review_sha256': a_review, 'attempts_sha256': self.attempts(other),
                 'required_slots': [{'slot': 'hero:square', 'sha256': file_sha256(a_export), 'transfer_id': a_tid}],
                 'transfer_ids': [a_tid], 'quality_pass_claimed': False}
        path = self.file('data/state/cleanup-retained-receipts/completion-cleanup/proofs/a.json', json.dumps(proof).encode())
        output_archive.save(self.store, {'revision': 'delivered-output-cleanup-r1', 'mode': 'final_outputs_only', 'job': other,
                                         'status': 'removed', 'members': {}, 'final_transfer_ids': [a_tid],
                                         'snapshot': {'id': other, 'source_row': 8, 'brief_revision': 'b2'},
                                         'technical_completion': {'quality_pass_claimed': False,
                                                                  'completion_plan': {'path': str(path), 'sha256': file_sha256(path)}}})
        self.file('outputs/run/held-unit/notes.json', json.dumps({'jobs': [{'job': other}, {'job': '2026-11-09-morning'}]}).encode())
        result = self.build()
        self.assertNotIn(str(used), self.paths(result))
        self.assertNotIn(other, result['completed_jobs'])
        pin = self.write_manifest(result, 'mixed.json')
        self.assertEqual(self.apply_manifest(pin, 'mixed.jsonl')['status'], 'completed')
        self.assertTrue(used.exists())
        self.assertFalse(self.trace.exists())

    def test_active_job_named_only_as_a_key_or_bare_id_holds_the_unit(self):
        """Sagh15 P1: planning.py writes result['jobs'][job_id]; a unit whose only mention of an active job is such a
        key (or a bare id list, or a '#'-qualified id) beside a proven job's `job` field is held, never deleted."""
        self.record()
        active = '2026-10-26-morning'
        self.configure(active_jobs={active: 'active carousel'})
        shapes = {
            'planning day plan': {'job': JOB, 'jobs': {active: {'slot': 'morning', 'product': 'Scent guided post'}}},
            'held_jobs summary': {'job': JOB, 'held_jobs': {active: 'carousel_uses_root_managed_route'}},
            'bare id list': {'job': JOB, 'active_jobs': [active]},
            'qualified companion key': {'job': JOB, 'routes': {active + '#source-carousel': {'level': 'source_carousel'}}},
            'qualified exception draft': {'job': JOB, 'drafts': [active + '##seasonal-draft']}}
        for name, doc in shapes.items():
            with self.subTest(name):
                unit = self.root / 'outputs/run/plan-unit'
                plan = self.file('outputs/run/plan-unit/day-plan.json', json.dumps(doc).encode())
                art = self.file('outputs/run/plan-unit/preview.png')
                named, unreadable = run_trace_cohort.owners(self.root, unit)
                self.assertEqual((named, unreadable), ({JOB, active}, False))
                result = self.build()
                self.assertNotIn(str(plan), self.paths(result))
                self.assertNotIn(str(art), self.paths(result))
                held = [h for h in result['held_units'] if h['unit'] == 'outputs/run/plan-unit']
                self.assertEqual(len(held), 1)
                self.assertIn(active, held[0]['jobs'])
                self.assertIn(str(self.trace), self.paths(result))   # the proven job's own unit stays eligible
                plan.unlink()
                art.unlink()

    def test_free_text_and_non_canonical_ids_are_not_owners(self):
        """Only canonical identifiers name a job: free text or another id shape does not (documented limit)."""
        unit = self.root / 'outputs/run/text-unit'
        self.file('outputs/run/text-unit/notes.json', json.dumps(
            {'job': JOB, 'note': 'compare with 2026-10-26-morning later', 'keys': {'2026-10-26': 1, 'morning': 2}}).encode())
        self.assertEqual(run_trace_cohort.owners(self.root, unit), ({JOB}, False))
        self.assertEqual([run_trace_cohort.job_ref(t) for t in (
                          '2026-10-26-morning', '2026-10-26-morning#x', '2026-10-26-morning##d',
                          '2026-10-21-midday--b-zero1-serpenti', '2026-10-19-morning-hero-firsttry-square',
                          'x2026-10-26-morning', '2026-10-26-noon', '')],
                         ['2026-10-26-morning', '2026-10-26-morning', '2026-10-26-morning',
                          '2026-10-21-midday--b-zero1-serpenti', '2026-10-19-morning-hero-firsttry-square',
                          None, None, None])

    def test_unknown_child_never_inherits_its_completed_parent(self):
        """An unlisted child or asset-style id beside its proven parent stays itself and holds the unit; even with no
        readable queue it is never normalized to the parent."""
        self.record()
        for name, ref in (('unknown child key', JOB + '--ghost'), ('asset-style key', JOB + '-hero-firsttry-square')):
            with self.subTest(name):
                unit = self.root / 'outputs/run/child-unit'
                doc = self.file('outputs/run/child-unit/index.json', json.dumps({'job': JOB, 'members': {ref: {}}}).encode())
                (self.root / 'data/queue.json').unlink(missing_ok=True)   # no queue on disk: still no normalization
                self.assertEqual(run_trace_cohort.owners(self.root, unit), ({JOB, ref}, False))
                result = self.build()
                self.assertNotIn(str(doc), self.paths(result))
                held = [h for h in result['held_units'] if h['unit'] == 'outputs/run/child-unit']
                self.assertEqual(len(held), 1)
                self.assertIn(ref, held[0]['jobs'])
                self.assertIn(str(self.trace), self.paths(result))
                doc.unlink()

    def test_cli_stages_into_a_new_handoff_directory(self):
        self.record()
        out = self.root / 'outputs/cleanup-20261019/phase2-new'
        with patch('dashboard.Store', side_effect=lambda **k: self.store):
            run_trace_cohort.main(['--root', str(self.root), '--config', str(self.config), '--out-dir', str(out)])
        manifest = json.loads((out / 'cohort-manifest.json').read_text())
        self.assertEqual(sorted(m['path'] for m in manifest['members']), sorted([str(self.trace), str(self.preview)]))

    def test_handoff_and_cleanup_package_are_never_members(self):
        self.record()
        own = self.file('outputs/cleanup-20261019/phase2/notes.json', json.dumps({'job': JOB}).encode())
        package = self.file('outputs/cleanup-20261019/review/notes.json', json.dumps({'job': JOB}).encode())
        result = self.build()
        self.assertNotIn(str(own), self.paths(result))
        self.assertNotIn(str(package), self.paths(result))

    def test_builder_uses_store_backed_discovery(self):
        import reusable_inputs
        seen = []
        real = reusable_inputs.discover

        def spy(root, extra_roots=(), store=None):
            seen.append(store)
            return real(root, extra_roots, store=store)
        self.record()
        with patch.object(reusable_inputs, 'discover', spy), patch('dashboard.Store', side_effect=lambda **k: self.store):
            run_trace_cohort.build(self.root, self.config, self.handoff / 'proofs')   # no store passed: one is made
        self.assertTrue(seen and all(s is self.store for s in seen))

    def write_manifest(self, result, name):
        from test_completed_cleanup_safety import make_pin
        return make_pin(self.root / 'data/state/pins', name, result)

    def apply_manifest(self, pin, journal):
        return cleanup.apply(self.store, manifest=pin, authorization=self.auth, registered_roots=[str(self.root / 'outputs/run')],
                             journal=str(self.root / 'data/state/cleanup-retained-receipts' / journal), desktop_lock=None)


if __name__ == '__main__':
    import unittest
    unittest.main()

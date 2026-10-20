"""Build completed-job cohorts for completed_artifact_cleanup (read-only except its content-addressed proof files).

Completeness is never inferred from a delivered manifest. A job qualifies only when root declared, in the adopted
data/state/completion-cleanup.json `complete_manifests`, that this exact manifest's slot set is the job's complete
required set (slots_sha256) for its exact source row and brief; the manifest still holds that slot set; the current
queue row still matches; and every slot is the exact current cloud_verified owner, with no unresolved transfer,
unhandled event or active worker. Its proof (completed-job-artifact-proof-r1) pins those receipts;
completed_artifact_cleanup.completed_job_proofs replays them from the database only, so exports and masters leave
together and nothing later needs the local exports.

Members are the regular files under outputs/<run>/<job>/ directories named exactly for the job, except anything in or
named by an excluded active directory, reusable library inputs, theme-library replay pins, and code not stored as a
git blob reachable from the repo's refs.
"""
import argparse
import json
import os
import sqlite3
import stat
import sys
from contextlib import closing
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import completed_artifact_cleanup as cleanup  # noqa: E402
from cloud_copy_cohort import active_references  # noqa: E402

PROOF_REVISION = 'completed-job-artifact-proof-r1'
CODE = cleanup.CODE_SUFFIXES


TERMINAL_ATTEMPTS = {'completed', 'cancelled_before_call', 'cancelled_unattempted'}


attempts_sha256 = cleanup.attempts_sha256


def _pinned_json(root, pin):
    path = Path(pin['path']) if os.path.isabs(pin['path']) else Path(root) / pin['path']
    cleanup.require(path.is_file() and not path.is_symlink() and cleanup.sha(path) == pin['sha256'], 'pin differs: ' + pin['path'])
    return json.loads(path.read_text())


def previous_allocation(root, job, proofs_dir=None):
    """Known allocation entries of every retained proof for the job (the read-side record's completion plan and any
    proof an interrupted close already wrote), so a contract removed by cleanup never downgrades to unknown."""
    import output_archive
    shim = type('S', (), {'root': Path(root)})()
    record = output_archive.record(shim, job) or {}
    plan = (record.get('technical_completion') or {}).get('completion_plan')
    candidates = [Path(plan['path'])] if plan else []
    if proofs_dir:
        candidates += sorted(Path(proofs_dir).glob(f'proof-{job}-*.json'))
    known = {}
    for path in candidates:
        try:
            proof = json.loads(path.read_text())
        except (ValueError, OSError):
            continue
        for x in proof.get('studio_allocation', []):
            if x.get('status') == 'known' and x.get('key'):
                known.setdefault(x['key'], x)
    return known


def studio_allocation(root, exports, previous=None):
    """AGENTS r114 compact tombstone, kept in the retained proof before any unlink: for each delivered photograph, the
    exact contract it used (manifest contract pin, else generation binding -> request -> contract, every hop hash-
    checked) and that contract's studio_set_kind, studio_ingredient_roles and studio_ingredients.notes[].id. A chain
    that no longer verifies is recorded as unknown, never guessed."""
    out, seen = [], set()
    for e in exports:
        key = (e.get('role'), json.dumps(e.get('contract') or e.get('generation_binding'), sort_keys=True))
        if key in seen or not (e.get('contract') or e.get('generation_binding')):
            continue
        seen.add(key)
        entry = {'key': cleanup.sha_bytes(json.dumps(key).encode()), 'role': e.get('role'), 'source_photo_role': e.get('source_photo_role')}
        try:
            pin = e.get('contract')
            if not pin:
                binding = _pinned_json(root, e['generation_binding'])
                entry['request_id'] = binding.get('request_id')
                pin = _pinned_json(root, binding['request'])['contract']
            contract = _pinned_json(root, pin)
            notes = (contract.get('studio_ingredients') or {}).get('notes') or []
            entry.update(status='known', contract={'path': pin['path'], 'sha256': pin['sha256']},
                         contract_role=contract.get('role'), studio_set_revision=contract.get('studio_set_revision'),
                         studio_set_kind=contract.get('studio_set_kind'),
                         studio_ingredient_roles=contract.get('studio_ingredient_roles'),
                         studio_ingredient_note_ids=[n.get('id') for n in notes if isinstance(n, dict)])
        except (ValueError, KeyError, TypeError, OSError) as exc:
            known = (previous or {}).get(entry['key'])
            # A contract this cleanup already removed keeps the allocation recorded before its removal.
            entry = dict(known) if known else {**entry, 'status': 'unknown', 'reason': str(exc)[:200]}
        out.append(entry)
    return out


def slots_sha256(exports):
    """The exact delivered slot set root declares complete for a job: sorted (slot, sha256) pairs."""
    return cleanup.sha_bytes(json.dumps(sorted([e['slot'], e['sha256']] for e in exports), separators=(',', ':')).encode())


def job_proof(c, job, exports, declared, manifest_pin, basis):
    slots = []
    for e in exports:
        row = c.execute('SELECT t.* FROM desktop_slots s JOIN desktop_transfers t ON t.id=s.transfer_id '
                        'WHERE s.job=? AND s.slot=?', (job, e['slot'])).fetchone()
        cleanup.require(row is not None and row['status'] == 'cloud_verified' and row['sha256'] == e['sha256'],
                        f'{job} {e["slot"]}: not the exact current cloud_verified owner')
        body = json.loads(row['body'])
        cleanup.require(body.get('cloud_readback') and body.get('remote_id') and body.get('parent_id')
                        and body.get('destination_name'), f'{job} {e["slot"]}: missing cloud receipt')
        slots.append({'slot': e['slot'], 'sha256': e['sha256'], 'transfer_id': row['id']})
    cleanup.require(not c.execute("SELECT 1 FROM desktop_transfers WHERE job=? AND status IN ('reserved','needs_attention')", (job,)).fetchone(), job + ': unresolved transfer')
    # New or reopened work since the declaration shows as a current slot that is not cloud verified.
    pending = c.execute("SELECT s.slot FROM desktop_slots s JOIN desktop_transfers t ON t.id=s.transfer_id "
                        "WHERE s.job=? AND t.status!='cloud_verified'", (job,)).fetchall()
    cleanup.require(not pending, job + ': current slot not cloud verified: ' + ', '.join(r[0] for r in pending))
    cleanup.require(not c.execute('SELECT 1 FROM events WHERE job=? AND handled IS NULL', (job,)).fetchone(), job + ': unhandled event')
    worker = c.execute('SELECT body FROM worker WHERE job=?', (job,)).fetchone()
    cleanup.require(not worker or json.loads(worker['body']).get('status') not in
                    ('running', 'generating', 'rendering', 'working', 'reserved'), job + ': active worker')
    slots.sort(key=lambda x: x['slot'])
    return {'revision': PROOF_REVISION, 'job': job,
            'snapshot': {'source_row': declared['source_row'], 'brief_revision': declared['brief_revision']},
            'complete_required_membership': True, 'membership_basis': basis,
            'declared_slots_sha256': declared['slots_sha256'], 'first_try_manifest': manifest_pin,
            'required_slots': slots, 'transfer_ids': [s['transfer_id'] for s in slots], 'quality_pass_claimed': False}


def build(root, declarations, excluded, out_dir, queue=None, active_jobs=(), active_plans=(), store=None):
    """declarations: root-adopted [{manifest: {path, sha256}, basis, jobs: {job: {source_row, brief_revision,
    slots_sha256}}}]. A job is eligible only when root declared that exact manifest's slot set complete for it, the
    manifest still holds exactly that slot set, the current queue row still has the declared source row and brief, and
    every slot is the exact current cloud_verified owner. Nothing is inferred from a manifest being delivered."""
    import reusable_inputs
    root = Path(root).resolve()
    outputs = root / 'outputs'
    cleanup.require(not outputs.is_symlink(), 'Symlinked outputs root')
    if queue is None:
        from dashboard import Store
        queue = {j['id']: j for j in Store(root=root).inputs()[0]['jobs']}
    wanted = {}
    for d in declarations:
        for job, declared in (d.get('jobs') or {}).items():
            cleanup.require(job not in wanted, job + ': declared complete by more than one manifest')
            wanted[job] = (d, declared)
    jobs = set(wanted) - set(active_jobs)
    # Declaration manifests are read on every close: never members, wherever root keeps them.
    declared_manifests, declared_ids = set(), set()
    for d in declarations:
        path = (d.get('manifest') or {}).get('path')
        if isinstance(path, str):
            p = path if os.path.isabs(path) else str(root / path)
            declared_manifests |= {os.path.normpath(p), os.path.normpath(os.path.realpath(p))}
            try:
                st = os.stat(p)
                declared_ids.add((st.st_dev, st.st_ino))
            except OSError:
                pass
    excluded_dirs = [root / e for e in excluded]

    def is_excluded(p):
        return any(p == d or p.is_relative_to(d) for d in excluded_dirs)
    active = active_references(root, [d for d in excluded_dirs if d.is_dir()])
    library_ids = reusable_inputs.identities(root, reusable_inputs.discover(root, store=store))
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    completed, members, skipped, held = {}, [], {'reusable_input': 0, 'theme_library_pin': 0, 'review_original': 0, 'active_consumer': 0, 'active_reference': 0, 'code_or_workbook': 0, 'not_regular': 0, 'declaration_manifest': 0}, {}
    attempts_path = root / 'data/state/first-try-generation-attempts.json'
    attempts = json.loads(attempts_path.read_text()).get('attempts', []) if attempts_path.is_file() else []
    with closing(sqlite3.connect(f'file:{root}/data/state/dashboard.sqlite3?mode=ro', uri=True)) as c:
        c.row_factory = sqlite3.Row
        protected = cleanup.theme_library_pins(root, c)
        originals, original_ids = cleanup.review_originals(root)
        reachable = cleanup.reachable_blobs(root)
        owned = {}
        for parent, dirs, _ in os.walk(outputs, followlinks=False):
            here = Path(parent)
            dirs[:] = [d for d in dirs if not (here / d).is_symlink() and not is_excluded(here / d)]
            for d in list(dirs):
                if d in jobs:
                    owned.setdefault(d, []).append(here / d); dirs.remove(d)
        for job in sorted(jobs):
            decl, declared = wanted[job]
            try:
                pin = decl['manifest']
                path = Path(pin['path']) if os.path.isabs(pin['path']) else root / pin['path']
                cleanup.require(cleanup.sha(path) == pin['sha256'], job + ': declared manifest bytes differ')
                mine = [e for e in json.loads(path.read_text())['exports'] if e['job'] == job]
                cleanup.require(mine and slots_sha256(mine) == declared['slots_sha256'], job + ': slot set differs from the declaration')
                raw = queue.get(job)
                cleanup.require(raw is not None and raw.get('source_row') == declared['source_row']
                                and raw.get('brief_revision') == declared['brief_revision'],
                                job + ': source row or brief changed since the completeness declaration')
                review = root / f'data/state/reviews/{job}.json'
                cleanup.require(review.is_file() and cleanup.sha(review) == declared['review_sha256'],
                                job + ': review changed since the completeness declaration')
                cleanup.require(attempts_sha256(attempts, job) == declared['attempts_sha256'],
                                job + ': generation-attempt ledger changed since the completeness declaration')
                open_attempts = [a.get('request_id') for a in attempts if a.get('job') == job and not (
                    a.get('status') in TERMINAL_ATTEMPTS or a.get('status') == 'failed' and a.get('reconciliation'))]
                cleanup.require(not open_attempts, job + ': generation attempt not terminal: ' + ', '.join(map(str, open_attempts)))
                proof = job_proof(c, job, mine, declared, pin, decl['basis'])
                proof['review_sha256'] = declared['review_sha256']
                proof['attempts_sha256'] = declared['attempts_sha256']
                proof['studio_allocation'] = studio_allocation(root, mine, previous_allocation(root, job, out_dir))
            except (ValueError, KeyError, TypeError, OSError) as exc:
                held[job] = str(exc); continue
            data = (json.dumps(proof, indent=1, sort_keys=True) + '\n').encode()
            proof_path = out_dir / f'proof-{job}-{cleanup.sha_bytes(data)[:16]}.json'
            from completion_cleanup import write_atomic
            write_atomic(proof_path, data)   # durable before any unlink; a truncated earlier copy is rewritten
            completed[job] = {'proof': {'path': str(proof_path), 'sha256': cleanup.sha(proof_path)},
                              'source_row': declared['source_row'], 'brief_revision': declared['brief_revision'],
                              'transfer_ids': proof['transfer_ids']}
        # Only jobs proven complete are exempt from consumer protection, exactly as apply replays it: a held job's
        # review still protects what it borrows.
        consumed, consumed_ids = cleanup.active_consumer_paths(root, set(completed), active_plans)
        for job in sorted(completed):
            for top in owned.get(job, []):
                for parent, dirs, files in os.walk(top, followlinks=False):
                    dirs[:] = [d for d in dirs if not (Path(parent) / d).is_symlink() and not is_excluded(Path(parent) / d)]
                    for name in sorted(files):
                        p = Path(parent) / name
                        st = p.lstat()
                        key = os.path.normpath(str(p))
                        if not stat.S_ISREG(st.st_mode):
                            skipped['not_regular'] += 1; continue
                        if key in declared_manifests or os.path.realpath(key) in declared_manifests or (st.st_dev, st.st_ino) in declared_ids:
                            skipped['declaration_manifest'] += 1; continue
                        duplicate = None
                        if p.suffix.lower() in CODE:
                            blob = cleanup.git_blob(root, p) if p.suffix.lower() not in {'.xlsx', '.xlsm'} else None
                            if blob is None or blob not in reachable:
                                skipped['code_or_workbook'] += 1; continue
                            duplicate = {'git_blob': blob}
                        if (st.st_dev, st.st_ino) in library_ids:
                            skipped['reusable_input'] += 1; continue
                        if key in protected or os.path.realpath(key) in protected:
                            skipped['theme_library_pin'] += 1; continue
                        if key in originals or os.path.realpath(key) in originals or (st.st_dev, st.st_ino) in original_ids:
                            skipped['review_original'] += 1; continue
                        if key in consumed or os.path.realpath(key) in consumed or (st.st_dev, st.st_ino) in consumed_ids:
                            skipped['active_consumer'] += 1; continue
                        if key in active or os.path.realpath(key) in active:
                            skipped['active_reference'] += 1; continue
                        members.append({'path': key, 'device': st.st_dev, 'inode': st.st_ino, 'size': st.st_size,
                                        'mtime_ns': st.st_mtime_ns, 'ctime_ns': st.st_ctime_ns, 'sha256': None,
                                        'allocated_bytes': st.st_blocks * 512, 'owner_jobs': [job], 'reusable_original': False,
                                        'artifact_basis': 'completed-job-directory:' + str(top.relative_to(root)),
                                        **({'source_duplicate': duplicate} if duplicate else {})})
    roots = sorted({str(outputs / Path(m['path']).relative_to(outputs).parts[0]) for m in members})
    return {'revision': cleanup.JOB_COHORT, 'no_deletions': True, 'completed_jobs': completed, 'active_plans': list(active_plans), 'held_jobs': held,
            'registered_roots': roots, 'excluded_directories': [str(d) for d in excluded_dirs], 'skipped': skipped,
            'live_publish_at_build': cleanup.live_publish(root),
            'logical_bytes': sum(m['size'] for m in members), 'allocated_bytes': sum(m['allocated_bytes'] for m in members),
            'quality_pass_claimed': False, 'count': len(members), 'members': members}


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--root', default=str(Path(__file__).resolve().parents[1]))
    ap.add_argument('--config', required=True, help='completion-cleanup config (adopted or proposed)')
    ap.add_argument('--out-dir', required=True)
    a = ap.parse_args(argv)
    cfg = json.loads(Path(a.config).read_text())
    result = build(a.root, cfg.get('complete_manifests', []), cfg.get('active_directories', []), a.out_dir,
                   active_jobs=cfg.get('active_jobs', {}))
    out = Path(a.out_dir) / 'cohort-manifest.json'
    cleanup.require(not out.exists(), 'Refusing to overwrite a staged manifest')
    out.write_text(json.dumps(result, indent=1, sort_keys=True) + '\n')
    print(json.dumps({k: result[k] for k in ('count', 'logical_bytes', 'allocated_bytes', 'skipped', 'held_jobs', 'live_publish_at_build')}, indent=1))


if __name__ == '__main__':
    main()

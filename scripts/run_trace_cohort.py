"""Phase 2 (prepared, not wired into close): run-level traces of finished work as a completed-job cohort.

Unit: each direct child, and the loose files, of each outputs/<run> folder outside the active directories (the
config's, plus outputs/cleanup-20261019 and this handoff). A unit is eligible only when every job it names (a `job`
field in its JSON, or a job-id path segment) has a removed output-archive record and a completion proof that carries
review_sha256 / attempts_sha256, replayed now exactly as apply will (completed_job_proofs with the current queue:
source row and brief, review, attempt ledger, pinned current slot owners, receipts, events, worker). Records written
by completion_cleanup pin such a proof (technical_completion.completion_plan); older records are eligible only when
root re-declares them under the adopted config's archived_job_declarations. Units naming an active, held, undeclared
or unknown job, or no job, or holding unreadable JSON, stay and are reported. Members are filtered by the same
protections the deletion engine re-checks. The manifest pins the exact config bytes (completion_config), so a config
changed before or during apply aborts it. Writes only proofs and the manifest into the handoff directory; root
reviews, adopts and applies.
"""
import argparse
import json
import os
import re
import sqlite3
import stat
import sys
from contextlib import closing
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import completed_artifact_cleanup as cleanup  # noqa: E402

JOB_ID = re.compile(r'\d{4}-\d{2}-\d{2}-(?:morning|midday|evening|extra)(?:-[\w-]+)?')


def job_ref(text):
    """The job a canonical identifier names, or None for any other text: the identifier itself, or the head of its
    '#' / '##' qualified forms (`<job>#source-carousel`, `<job>##<draft>`). It is never normalized to a parent or base
    job: an unknown child or an asset-style id (`<job>-hero-firsttry`) stays itself, has no completion record and so
    holds its unit."""
    head = text.split('#', 1)[0]
    return head if JOB_ID.fullmatch(head) else None


def owners(root, unit):
    """Jobs a unit names, as output_archive.cleanup_shared_batches reads them; unreadable JSON is reported.

    A JSON document names a job by a `job` field, by a key of a job-keyed map (planning.py writes
    result['jobs'][job_id]; summaries such as held_jobs do the same), by a string value that is exactly a canonical
    job identifier (lists such as active_jobs), or by an outputs/ path with a job-id segment. Naming more jobs only
    holds more units; noisy asset-style ids are held on purpose."""
    found, unreadable, outputs = set(), False, root / 'outputs'
    paths = [unit] if unit.is_file() else [Path(a, n) for a, _, ns in os.walk(unit, followlinks=False) for n in ns]
    for p in paths:
        found.update(part for part in p.relative_to(outputs).parts[1:] if JOB_ID.fullmatch(part))
        if p.suffix != '.json' or p.is_symlink():
            continue
        try:
            stack = [json.loads(p.read_text())]
        except (ValueError, UnicodeError, OSError):
            unreadable = True
            continue
        while stack:
            v = stack.pop()
            if isinstance(v, dict):
                if isinstance(v.get('job'), str):
                    found.add(v['job'])
                found.update(ref for ref in map(job_ref, (k for k in v if isinstance(k, str))) if ref)
                stack.extend(v.values())
            elif isinstance(v, list):
                stack.extend(v)
            elif isinstance(v, str) and job_ref(v):
                found.add(job_ref(v))
            elif isinstance(v, str) and (v.startswith('outputs/') or v.startswith(str(outputs) + '/')):
                q = Path(v) if os.path.isabs(v) else root / v
                if q.is_relative_to(outputs):
                    found.update(part for part in q.relative_to(outputs).parts if JOB_ID.fullmatch(part))
    return found, unreadable


def _write_atomic(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists() and not path.is_symlink() and path.read_bytes() == data:
        return
    cleanup.require(not path.is_symlink(), 'Symlinked staged file: ' + str(path))
    tmp = path.with_name('.' + path.name + '.tmp')
    with open(tmp, 'wb') as f:
        f.write(data)
        f.flush()
        os.fsync(f.fileno())
    os.replace(tmp, path)


def archived_descriptor(root, job, connection, queue, declarations, proofs_dir):
    """A completed_job_proofs descriptor whose proof carries review_sha256 / attempts_sha256, so the engine's
    declaration_current re-checks the current queue row and brief, review, attempt ledger and pinned current slot
    owners at apply time, or None.

    A record written by completion_cleanup pins exactly such a proof as technical_completion.completion_plan; it is
    used as is. An older record without one is eligible only when root re-declares the job under the adopted config's
    `archived_job_declarations` ({job: {source_row, brief_revision, review_sha256, attempts_sha256}}) and the record's
    own source binding matches it; a proof of that declaration over the record's final transfers is then written to
    proofs_dir. Anything else holds."""
    import output_archive
    from completed_job_cohort import TERMINAL_ATTEMPTS
    shim = type('S', (), {'root': root})()
    r = output_archive.record(shim, job)
    if not (r and r.get('status') == 'removed' and r.get('mode') == 'final_outputs_only' and r.get('final_transfer_ids')):
        return None
    # Unresolved work is never pinned as complete, whichever path proves the job (same rule as completed_job_cohort).
    ledger = Path(root) / 'data/state/first-try-generation-attempts.json'
    attempts = json.loads(ledger.read_text()).get('attempts', []) if ledger.is_file() else []
    open_attempts = [a.get('request_id') for a in attempts if a.get('job') == job and not (
        a.get('status') in TERMINAL_ATTEMPTS or a.get('status') == 'failed' and a.get('reconciliation'))]
    cleanup.require(not open_attempts, job + ': generation attempt not terminal: ' + ', '.join(map(str, open_attempts)))
    plan = (r.get('technical_completion') or {}).get('completion_plan')
    proof = None
    if plan and Path(plan['path']).is_file():
        candidate = json.loads(Path(plan['path']).read_text())
        if candidate.get('review_sha256') and candidate.get('attempts_sha256'):
            cleanup.require(cleanup.sha(Path(plan['path'])) == plan['sha256'], job + ': completion plan bytes differ')
            proof = candidate
    if proof is not None:
        descriptor = {'proof': dict(plan), 'source_row': proof['snapshot']['source_row'],
                      'brief_revision': proof['snapshot']['brief_revision'], 'transfer_ids': proof['transfer_ids']}
    else:   # no plan, a missing plan, or an older plan without declaration pins: root re-declaration required
        declared = (declarations or {}).get(job)
        cleanup.require(declared, job + ': archived without a declaration-pinned completion plan and not re-declared by root')
        snapshot = r.get('snapshot') or {}
        cleanup.require(snapshot.get('source_row') == declared['source_row'] and snapshot.get('brief_revision') == declared['brief_revision'],
                        job + ': archived source binding differs from the declaration')
        slots = []
        for tid in r['final_transfer_ids']:
            row = connection.execute('SELECT slot, sha256 FROM desktop_transfers WHERE id=?', (tid,)).fetchone()
            cleanup.require(row is not None, job + ': archived transfer missing: ' + tid)
            slots.append({'slot': row['slot'], 'sha256': row['sha256'], 'transfer_id': tid})
        proof = {'revision': 'completed-job-artifact-proof-r1', 'job': job,
                 'snapshot': {'source_row': declared['source_row'], 'brief_revision': declared['brief_revision']},
                 'complete_required_membership': True,
                 'membership_basis': 'Root re-declaration (archived_job_declarations) of an archived job: its final '
                                     'transfers stay the exact current cloud_verified owners',
                 'review_sha256': declared['review_sha256'], 'attempts_sha256': declared['attempts_sha256'],
                 'archive_record': {'path': str(output_archive.journal(shim, job)), 'sha256': cleanup.sha(output_archive.journal(shim, job))},
                 'required_slots': sorted(slots, key=lambda x: x['slot']), 'transfer_ids': list(r['final_transfer_ids']),
                 'quality_pass_claimed': False}
        data = (json.dumps(proof, indent=1, sort_keys=True) + '\n').encode()
        path = Path(proofs_dir) / f'proof-{job}-{cleanup.sha_bytes(data)[:16]}.json'
        _write_atomic(path, data)
        descriptor = {'proof': {'path': str(path), 'sha256': cleanup.sha(path)}, 'source_row': declared['source_row'],
                      'brief_revision': declared['brief_revision'], 'transfer_ids': proof['transfer_ids']}
    # Replayed exactly as apply will: current queue, review, attempts, slot owners, receipts, events, worker.
    cleanup.completed_job_proofs(connection, {'completed_jobs': {job: descriptor}}, root, queue)
    return descriptor


def _studio_facts(entry):
    """The AGENTS r114 tombstone facts of one photograph: kind, ingredient roles and cited note ids."""
    notes = entry.get('studio_ingredient_note_ids')
    if notes is None:
        notes = [n.get('id') for n in ((entry.get('studio_ingredients') or {}).get('notes') or []) if isinstance(n, dict)]
    return (entry.get('studio_set_kind'), tuple(entry.get('studio_ingredient_roles') or ()), tuple(sorted(map(str, notes))))


def _studio_contract(path):
    """None when path is not a studio contract; else (its own job or None, its facts). Unreadable JSON returns a
    value that never matches, so it is kept."""
    try:
        data = json.loads(Path(path).read_text())
    except (OSError, ValueError, UnicodeError):
        return (None, None, 'unreadable')
    if isinstance(data, dict) and any(k in data for k in ('studio_set_kind', 'studio_set_revision', 'studio_ingredient_roles')):
        return (data.get('job') if isinstance(data.get('job'), str) else None, data.get('role'), _studio_facts(data))
    return None


def build(root, config, proofs_dir, store=None, assume_complete=()):
    """config: the completion-cleanup config file (adopted, or a proposal for previews). The manifest pins its exact
    bytes as completion_config, so a config changed before or during apply (e.g. a new active job) aborts it.
    assume_complete (preview only): jobs counted as proven without a record, e.g. before the initial clean."""
    import reusable_inputs
    from cloud_copy_cohort import active_references
    root = Path(root).resolve()
    if store is None:
        from dashboard import Store
        store = Store(root=root)   # reusable-input retirements and the current queue need the Store
    config = Path(config)
    raw = config.read_bytes()
    cfg = json.loads(raw)
    config_pin = {'path': str(config.resolve()), 'sha256': cleanup.sha_bytes(raw)}
    active_directories = cfg.get('active_directories', [])
    active_jobs = cfg.get('active_jobs', {})
    active_plans = cfg.get('active_plans', [])
    declarations = cfg.get('archived_job_declarations', {})
    declared = cleanup.declaration_manifests(root, cfg.get('complete_manifests', []))
    adopted = cleanup.declaration_manifests(root)
    declared = (declared[0] | adopted[0], declared[1] | adopted[1])
    queue = cleanup.current_queue(store)
    proofs_dir = Path(proofs_dir).resolve()
    # The cleanup package and this handoff (its proofs) are never phase-2 members, whatever the config lists.
    active_directories = list(active_directories) + ['outputs/cleanup-20261019'] + (
        [str(proofs_dir.parent.relative_to(root))] if proofs_dir.parent.is_relative_to(root / 'outputs') else [])
    outputs = root / 'outputs'
    excluded = [root / d for d in active_directories]

    def is_excluded(p):
        return any(p == d or p.is_relative_to(d) or d.is_relative_to(p) for d in excluded)
    proofs, held, completed, members, replay_failures = {}, [], {}, [], {}
    with closing(sqlite3.connect(f'file:{root}/data/state/dashboard.sqlite3?mode=ro', uri=True)) as c:
        c.row_factory = sqlite3.Row

        def proven(job):
            if job not in proofs:
                proofs[job] = None
                if job in assume_complete:
                    proofs[job] = 'assumed'
                elif job not in active_jobs:
                    try:
                        proofs[job] = archived_descriptor(root, job, c, queue, declarations, proofs_dir)
                    except (ValueError, KeyError, TypeError, OSError) as exc:
                        replay_failures[job] = str(exc)[:200]
            return proofs[job]
        units = []
        for run in sorted(p for p in outputs.iterdir() if p.is_dir() and not p.is_symlink()):
            if any(run == d or run.is_relative_to(d) for d in excluded):   # units containing an active dir skip below
                continue
            for unit in sorted(run.iterdir()):
                if unit.is_symlink() or is_excluded(unit):
                    continue
                named, unreadable = owners(root, unit)
                missing = sorted(j for j in named if not proven(j))
                if unreadable or not named or missing:
                    held.append({'unit': str(unit.relative_to(root)), 'jobs': missing[:12],
                                 'reason': 'unreadable JSON' if unreadable else 'names no job' if not named
                                 else 'names a job without a replayable removed completion record'})
                    continue
                units.append((unit, named))
        # Exactly the jobs whose proofs the manifest carries (owners of eligible units) are exempt from consumer
        # protection, as apply replays it; a proven job seen only in a held unit still protects what it uses.
        cleaning = {j for _, named in units for j in named if proofs[j] != 'assumed'}
        protected = cleanup.theme_library_pins(root, c)
        originals, original_ids = cleanup.review_originals(root)
        consumed, consumed_ids = cleanup.active_consumer_paths(root, cleaning, active_plans)
        refs = active_references(root, [d for d in excluded if d.is_dir()])
        library_ids = reusable_inputs.identities(root, reusable_inputs.discover(root, store=store))
        reachable = cleanup.reachable_blobs(root)
        # Jobs whose completion proof already preserves the per-photo studio allocation (completion_cleanup proofs do;
        # fallback proofs for older records do not).
        allocated = {}
        for job in cleaning:
            try:
                entries = json.loads(Path(proofs[job]['proof']['path']).read_text()).get('studio_allocation') or []
                # Only known entries that pin their contract count: {(role, contract sha256): facts}.
                allocated[job] = {}
                for e in entries:
                    if not isinstance(e, dict) or e.get('status') != 'known':
                        continue
                    role, pin = e.get('contract_role') or e.get('role'), e.get('contract')
                    if role and isinstance(pin, dict) and isinstance(pin.get('sha256'), str):
                        allocated[job].setdefault((role, pin['sha256']), set()).add(_studio_facts(e))
            except (OSError, ValueError, KeyError, TypeError):
                allocated[job] = {}
        for unit, named in units:
            files = [unit] if unit.is_file() else [Path(a, n) for a, ds, ns in os.walk(unit, followlinks=False) for n in ns]
            for p in sorted(files):
                st = p.lstat()
                key = os.path.normpath(str(p))
                real = os.path.realpath(key)
                if (not stat.S_ISREG(st.st_mode) or is_excluded(p) or (st.st_dev, st.st_ino) in library_ids
                        or key in protected or real in protected or key in refs or real in refs
                        or key in originals or real in originals or (st.st_dev, st.st_ino) in original_ids
                        or key in consumed or real in consumed or (st.st_dev, st.st_ino) in consumed_ids
                        or cleanup.is_declaration(p, declared)):
                    continue
                if p.suffix == '.json':
                    contract = _studio_contract(p)
                    if contract is not None:
                        # AGENTS r114: the contract goes only when ITS job's retained proof has a known allocation entry
                        # recording exactly its kind, ingredient roles and cited note ids. Its job is the contract's own
                        # `job` field, else the unit's only named job; an ambiguous owner keeps the contract.
                        owner, role, facts = contract
                        # Narrow allow rule (deleting a studio contract is optional): the contract names its own job and
                        # role, that job owns this unit, and its retained proof has a known allocation entry for the same
                        # role whose contract pin is exactly this file's sha256 (identical content, any path) with equal
                        # facts. Anything missing or ambiguous keeps it; no reconstruction or fallback.
                        if not (owner in named and role and facts in allocated.get(owner, {}).get((role, cleanup.sha(p)), set())):
                            continue
                duplicate = None
                if p.suffix.lower() in cleanup.CODE_SUFFIXES:
                    blob = cleanup.git_blob(root, p) if p.suffix.lower() not in {'.xlsx', '.xlsm'} else None
                    if blob is None or blob not in reachable:
                        continue
                    duplicate = {'git_blob': blob}
                members.append({'path': key, 'device': st.st_dev, 'inode': st.st_ino, 'size': st.st_size,
                                'mtime_ns': st.st_mtime_ns, 'ctime_ns': st.st_ctime_ns, 'sha256': None,
                                'allocated_bytes': st.st_blocks * 512, 'owner_jobs': sorted(named),
                                'reusable_original': False, 'artifact_basis': 'completed-run-trace:' + str(unit.relative_to(root)),
                                **({'source_duplicate': duplicate} if duplicate else {})})
            for job in named:
                if proofs[job] != 'assumed':
                    completed[job] = proofs[job]
    return {'revision': cleanup.JOB_COHORT, 'no_deletions': True, 'completed_jobs': completed, 'held_units': held,
            'completion_config': config_pin, 'proof_replay_failures': replay_failures,
            'assumed_complete_for_preview': sorted(assume_complete), 'excluded_directories': [str(d) for d in excluded],
            'active_plans': list(active_plans), 'logical_bytes': sum(m['size'] for m in members),
            'allocated_bytes': sum(m['allocated_bytes'] for m in members), 'quality_pass_claimed': False,
            'count': len(members), 'members': members}


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--root', default=str(Path(__file__).resolve().parents[1]))
    ap.add_argument('--config', required=True, help='completion-cleanup config (the adopted one for a real proposal)')
    ap.add_argument('--assume-complete', action='store_true',
                    help="preview: count the config's declared jobs as proven (before the initial clean writes their records)")
    ap.add_argument('--out-dir', required=True, help='handoff directory: proofs/ and cohort-manifest.json are written here')
    a = ap.parse_args(argv)
    from dashboard import Store
    root = Path(a.root).resolve()
    cfg = json.loads(Path(a.config).read_text())
    assumed = {j for d in cfg.get('complete_manifests', []) for j in d.get('jobs', {})} if a.assume_complete else set()
    out_dir = Path(a.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    result = build(root, a.config, out_dir / 'proofs', store=Store(root=root), assume_complete=assumed)
    out = out_dir / 'cohort-manifest.json'
    cleanup.require(not out.exists(), 'Refusing to overwrite a staged manifest')
    out.write_text(json.dumps(result, indent=1, sort_keys=True) + '\n')
    reasons = {}
    for h in result['held_units']:
        reasons[h['reason']] = reasons.get(h['reason'], 0) + 1
    print(json.dumps({'count': result['count'], 'allocated_bytes': result['allocated_bytes'], 'held_units': reasons,
                      'proven_jobs': len(result['completed_jobs']), 'proof_replay_failures': len(result['proof_replay_failures'])}, indent=1))


if __name__ == '__main__':
    main()

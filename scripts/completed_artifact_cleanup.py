"""Locked, exact cloud-readback leaf cleanup; no QA, Drive writes or job inference.

Root enrolls pinned manifests and explicit external roots. Mixed-job folders are
allowed: each disposable leaf must independently equal cloud-verified bytes.
"""
import hashlib
import json
import os
import re
import stat
from contextlib import closing
from datetime import datetime, timezone
from pathlib import Path

REVISION = 'completed-artifact-cleanup-r1'
ENROLLMENT = 'data/state/completed-artifact-cleanup-pending.json'
ENROLLMENT_REVISION = 'completed-artifact-cleanup-enrollment-r1'
OBSOLETE = {'belle-obsolete-detached-simulation-traces-r1', 'belle-obsolete-historical-planning-dumps-r1', 'belle-obsolete-full-closure-dumps-r1'}
JOB_COHORT = 'belle-completed-job-artifacts-r1'
COHORTS = {'belle-completed-exact-cloud-duplicate-deletion-cohort-r1',
           'belle-completed-exact-cloud-bin-deletion-cohort-r1'}
RUN_REGISTRATION = 'belle-run-artifact-registration-r1'
UUID_NAME = re.compile(r'[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}')


def require(ok, message):
    if not ok:
        raise ValueError(message)


def sha(path):
    h = hashlib.sha256()
    with open(path, 'rb') as f:
        for block in iter(lambda: f.read(1024 * 1024), b''):
            h.update(block)
    return h.hexdigest()


def pinned(pin):
    p = Path(pin['path'])
    require(p.is_absolute() and not p.is_symlink() and sha(p) == pin['sha256'],
            'Cleanup manifest/authority pin changed: ' + str(p))
    return json.loads(p.read_text())


def identity(st):
    return (st.st_dev, st.st_ino, st.st_size, st.st_mtime_ns, st.st_ctime_ns)


def expected(member):
    return tuple(member[k] for k in ('device', 'inode', 'size', 'mtime_ns', 'ctime_ns'))


def checked_path(value, roots, generated=()):
    p = Path(value)
    require(p.is_absolute() and '..' not in p.parts and p != Path('/'), 'Unsafe cleanup path')
    require(p.parent in generated or any(p != r and p.is_relative_to(r) for r in roots), 'Unregistered cleanup root: ' + str(p))
    # Reject symlink ancestors too, including cloud filesystem redirects.
    for part in (p, *p.parents):
        require(not part.is_symlink(), 'Symlink cleanup path: ' + str(part))
    return p


def registered(values, project_root):
    base = Path.home() / '.codex/task-evidence'
    roots = [Path(v) for v in values]
    require(len(roots) == len(set(roots)), 'Explicit distinct external roots required')
    for r in roots:
        internal = any(r != project_root / area and r.is_relative_to(project_root / area)
                       for area in ('outputs', 'data/references', 'data/state'))
        require(r.is_absolute() and (r.parent == base or internal) and r.is_dir() and not r.is_symlink(),
                'Only explicitly registered disposable artifact roots allowed: ' + str(r))
        for ancestor in r.parents:
            require(not ancestor.is_symlink(), 'Symlink registered root')
    return roots


def generated_dir(d, entry, opened):
    st = d.lstat()
    require(stat.S_ISDIR(st.st_mode) and (st.st_dev, st.st_ino) == (entry['device'], entry['inode'])
            and not any(o == str(d) or o.startswith(str(d) + '/') for o in opened)
            and all(stat.S_ISREG(c.lstat().st_mode) for c in d.iterdir()),
            'Generated directory changed, nested or open: ' + str(d))


def run_dirs(pin, roots, other_pins):
    """Exact generated_images/<UUID> directories pinned to one run; never the parent."""
    base = Path.home() / '.codex/generated_images'
    for part in (base, *base.parents):
        require(not part.is_symlink(), 'Symlink generated root')
    reg = pinned(pin)
    require(reg.get('revision') == RUN_REGISTRATION and reg.get('root_registered') is True
            and reg.get('exclusive_to_run') is True and isinstance(reg.get('run_id'), str) and reg['run_id'],
            'Unregistered run artifact registration')
    dirs = {}
    for e in reg['generated_image_dirs']:
        d, out = Path(e['path']), Path(e['tool_output']['path'])
        require(str(d) == e['path'] and d.parent == base and UUID_NAME.fullmatch(d.name) and d not in dirs
                and str(out) == e['tool_output']['path'] and out.parent == d
                and isinstance(e['tool_output'].get('sha256'), str) and len(e['tool_output']['sha256']) == 64
                and isinstance(e.get('owner_job'), str) and e['owner_job'] and isinstance(e.get('request_id'), str) and e['request_id'],
                'Only exact generated_images/<UUID> run directories allowed: ' + str(d))
        require(not any(d.is_relative_to(r) or r.is_relative_to(d) for r in roots), 'Overlapping cleanup roots')
        generated_dir(d, e, set())
        dirs[d] = e
    require(dirs and len({(e['device'], e['inode']) for e in dirs.values()}) == len(dirs), 'Duplicate generated directory')
    for x in (pin, *other_pins):
        require(not any(Path(x['path']).is_relative_to(r) for r in (base, *roots)), 'Pin inside deletable root')
    return dirs


def receipt(connection, member):
    proofs = []
    require(member.get('receipt_basis') and not member.get('active_input_reference_paths'),
            'Missing receipt basis or active input dependency')
    for basis in member['receipt_basis']:
        row = connection.execute('SELECT * FROM desktop_transfers WHERE id=?',
                                 (basis['transfer_id'],)).fetchone()
        require(row is not None, 'Missing cloud transfer: ' + basis['transfer_id'])
        row = dict(row)
        require(row['status'] == 'cloud_verified' and row['sha256'] == member['sha256']
                and row['job'] == basis['job'] and row['slot'] == basis['slot'],
                'Cloud receipt identity differs: ' + basis['transfer_id'])
        body = json.loads(row['body'])
        readback = body.get('cloud_readback') or {}
        raw_metadata = readback.get('metadata') or {}
        metadata = raw_metadata.get('structuredContent') or raw_metadata
        require(body.get('sha256') == member['sha256'] and body.get('remote_id')
                and body.get('parent_id') and body.get('destination_name')
                and int(body.get('bytes', -1)) == member['size']
                and metadata.get('id') == body['remote_id']
                and body['parent_id'] in metadata.get('parents', metadata.get('parent_ids', []))
                and metadata.get('name', metadata.get('title')) == body['destination_name']
                and int(metadata.get('size', -1)) == member['size'], 'Incomplete cloud readback')
        require(not metadata.get('observed_download_sha256') or
                metadata['observed_download_sha256'] == member['sha256'], 'Recorded cloud hash differs')
        proofs.append({'transfer_id': row['id'], 'job': row['job'], 'slot': row['slot'],
                       'remote_id': body['remote_id'], 'name': body['destination_name'],
                       'parent_id': body['parent_id'], 'sha256': row['sha256'],
                       'bytes': member['size'], 'verified_at': readback.get('checked_at', row['updated'])})
    return proofs


def append(handle, body):
    handle.write(json.dumps(body, separators=(',', ':')) + '\n')
    handle.flush()
    os.fsync(handle.fileno())


def completed_job_proofs(connection, data):
    result = {}
    for job, descriptor in data['completed_jobs'].items():
        require(not connection.execute("SELECT 1 FROM desktop_transfers WHERE job=? AND status IN ('reserved','needs_attention')", (job,)).fetchone(), 'Unresolved delivery')
        require(not connection.execute('SELECT 1 FROM events WHERE job=? AND handled IS NULL', (job,)).fetchone(), 'Unhandled job event')
        worker = connection.execute('SELECT body FROM worker WHERE job=?', (job,)).fetchone()
        require(not worker or json.loads(worker['body']).get('status') not in
                ('running', 'generating', 'rendering', 'working', 'reserved'), 'Active production worker')
        proof = pinned(descriptor['proof'])
        require(proof.get('job') == job, 'Completion proof job differs')
        identity_proof = proof.get('snapshot', proof)
        require(identity_proof.get('source_row') == descriptor.get('source_row') and
                identity_proof.get('brief_revision') == descriptor.get('brief_revision'), 'Completion source binding differs')
        if proof.get('status') == 'removed':
            ids = proof.get('final_transfer_ids')
        else:
            require(proof.get('revision') in {'completed-job-artifact-proof-r1', 'belle-completed-job-tombstone-plan-r1'} and
                    (proof.get('complete_required_slots') is True or proof.get('complete_required_membership') is True) and proof.get('required_slots'),
                    'Incomplete job artifact proof')
            ids = proof.get('transfer_ids') or [item['transfer_id'] for item in proof.get('verified_slots', proof['required_slots'])]
        require(ids and set(ids) == set(descriptor['transfer_ids']), 'Completion receipt set differs')
        receipts = []
        for tid in ids:
            row = connection.execute('SELECT * FROM desktop_transfers WHERE id=?', (tid,)).fetchone()
            require(row is not None and row['job'] == job and row['status'] == 'cloud_verified', 'Job not cloud complete')
            body = json.loads(row['body'])
            require(body.get('cloud_readback') and body.get('remote_id') and body.get('parent_id') and body.get('destination_name'), 'Missing cloud receipt')
            receipts.append({'transfer_id': tid, 'slot': row['slot'], 'sha256': row['sha256'],
                             'remote_id': body['remote_id'], 'name': body['destination_name'],
                             'parent_id': body['parent_id'], 'bytes': body.get('bytes'), 'verified_at': row['updated']})
        if proof.get('required_slots'):
            actual = {x['transfer_id']: x for x in receipts}
            for item in proof['required_slots']:
                if isinstance(item, dict):
                    matches = [x for x in receipts if x['slot'] == item['slot'] and x['sha256'] == item['sha256']
                               and (not item.get('transfer_id') or x['transfer_id'] == item['transfer_id'])]
                    require(len(matches) == 1, 'Required slot bytes differ')
            require({x['slot'] if isinstance(x, dict) else x for x in proof['required_slots']}.issubset({x['slot'] for x in receipts}), 'Missing required job slots')
        result[job] = {'job': job, 'source_row': descriptor.get('source_row'),
                       'brief_revision': descriptor.get('brief_revision'), 'receipts': receipts}
    return result


def pending(root):
    path = Path(root) / ENROLLMENT
    if not path.exists():
        return None
    require(not path.is_symlink(), 'Symlink cleanup enrollment')
    data = json.loads(path.read_text())
    require(data.get('revision') == ENROLLMENT_REVISION and data.get('root_registered') is True,
            'Unregistered cleanup enrollment')
    return data


def run_pending(store, desktop_lock, dry_run=False):
    data = pending(store.root)
    require(data is not None, 'Missing cleanup enrollment')
    pinned(data['authorization'])
    results = []
    for item in data['cohorts']:
        journal = Path(item['journal'])
        require(journal.parent == store.root / 'data/state/cleanup-retained-receipts' and not journal.is_symlink(), 'Wrong cleanup journal')
        if journal.exists():
            records = [json.loads(line) for line in journal.read_text().splitlines() if line]
            if records and records[-1].get('phase') == 'cohort_completed' and records[-1].get('manifest') == item['manifest']:
                results.append({'status': 'already_completed', 'manifest': item['manifest']})
                continue
        if dry_run:
            pinned(item['manifest'])
            results.append({'status': 'enrolled_pending', 'manifest': item['manifest']})
        else:
            results.append(apply(store, manifest=item['manifest'], authorization=data['authorization'],
                                 registered_roots=data['registered_roots'], journal=str(journal), desktop_lock=desktop_lock,
                                 run_registration=data.get('run_registration')))
    if all(x['status'] in {'already_completed', 'completed'} for x in results):
        return None
    return {'revision': REVISION, 'status': 'enrolled_cleanup_checkpoint', 'cohorts': results,
            'unknown_and_unenrolled_artifacts_preserved': True, 'quality_pass_claimed': False}


def apply(store, *, manifest, authorization, registered_roots, journal, desktop_lock, run_registration=None):
    """Root-only apply. Journal survives interruption; missing unjournaled leaves fail.

    Hash each existing leaf once, before deletion. Exact receipt rows are read
    without Store.decorate. No recursive removal, empty-folder removal or QA.
    """
    import desktop_prepared_delivery as prepared
    import output_archive
    import reusable_inputs
    prepared.require_lock(store, desktop_lock)
    auth = pinned(authorization)
    require(auth.get('revision') == 'completed-job-local-cleanup-r1', 'Wrong cleanup authority')
    data = pinned(manifest)
    require(data.get('revision') in COHORTS | OBSOLETE | {JOB_COHORT} and
            (data.get('no_deletions') is True or data.get('no_deletion') is True),
            'Unsupported exact leaf cohort')
    roots = registered(registered_roots, store.root)
    gen = run_dirs(run_registration, roots, (manifest, authorization)) if run_registration else {}
    require(roots or gen, 'Explicit distinct external roots required')
    members = data['members']
    require(data['count'] == len(members) and len({m['path'] for m in members}) == len(members),
            'Duplicate or incomplete cohort')
    journal_path = Path(journal)
    require(journal_path.is_absolute() and journal_path.parent == store.root / 'data/state/cleanup-retained-receipts'
            and not journal_path.is_symlink(), 'Journal must be durable project state')
    journal_path.parent.mkdir(parents=True, exist_ok=True)
    header = {'revision': REVISION, 'manifest': manifest, 'authorization': authorization, 'registered_roots': registered_roots}
    if run_registration:
        header['run_registration'] = run_registration
    history = []
    if journal_path.exists():
        history = [json.loads(line) for line in journal_path.read_text().splitlines() if line]
        require(history and history[0] == header, 'Wrong resume journal')
    prior = {x['path']: x for x in history[1:] if x.get('phase') == 'unlink_intent'}
    deleted = {x['path'] for x in history[1:] if x.get('phase') == 'deleted'}
    opened = output_archive.active_files()
    # Index declared library inputs once before hashing; one change-aware recheck before any journal write.
    declared = reusable_inputs.discover(store.root, extra_roots=roots, store=store)
    plans = []
    with closing(store.connect()) as connection:
        completed = completed_job_proofs(connection, data) if data['revision'] == JOB_COHORT else {}
        for m in members:
            p = checked_path(m['path'], roots, gen)
            entry = gen.get(p.parent)
            if entry:
                generated_dir(p.parent, entry, opened)
                require(data['revision'] == JOB_COHORT and m.get('owner_jobs') == [entry['owner_job']]
                        and m.get('request_id') == entry['request_id'] and m['path'] == entry['tool_output']['path']
                        and m.get('sha256') == entry['tool_output']['sha256'], 'Generated image not bound to run registration: ' + str(p))
            if p.is_relative_to(store.root / 'data/state'):
                require(any(p.is_relative_to(store.root / 'data/state' / area) for area in
                            ('backups', 'state-patch-backups', 'drive-staging', 'cleanup-retained-receipts')), 'Canonical state is protected')
            require(str(p) not in opened, 'Artifact is open: ' + str(p))
            if data['revision'] in COHORTS:
                proofs = receipt(connection, m)
                basis_kind = 'cloud-verified-file'
            else:
                require(m.get('artifact_basis') and not m.get('active_input_reference_paths'), 'Missing ownership or active input dependency')
                require(p.suffix.lower() not in {'.py', '.js', '.ts', '.sh', '.xlsx', '.xlsm'}, 'Code/workbook is not disposable')
                if data['revision'] == JOB_COHORT:
                    require(m.get('reusable_original') is False and m.get('owner_jobs'), 'Original/unknown input retained')
                    require(all(job in completed for job in m['owner_jobs']), 'Unknown completed owner')
                    proofs = [{'job': job} for job in m['owner_jobs']]
                    basis_kind = 'completed-job'
                else:
                    proofs = [{'artifact_basis': m['artifact_basis']}]
                    basis_kind = 'root-reviewed-obsolete-artifact'
            if not p.exists():
                require(str(p) in prior and (m.get('sha256') is None or prior[str(p)]['sha256'] == m['sha256'])
                        and prior[str(p)]['identity'] == list(expected(m)), 'Unjournaled missing artifact')
                plans.append((m, p, proofs, False, basis_kind, prior[str(p)]["sha256"]))
                continue
            require(str(p) not in deleted, 'Previously removed artifact reappeared')
            before = p.lstat()
            require(stat.S_ISREG(before.st_mode) and identity(before) == expected(m), 'Artifact identity changed: ' + str(p))
            digest = sha(p)
            require((m.get('sha256') is None or digest == m['sha256']) and identity(p.lstat()) == identity(before), 'Artifact bytes changed: ' + str(p))
            if entry:
                generated_dir(p.parent, entry, opened)
            plans.append((m, p, proofs, True, basis_kind, digest))
    # Reusable library inputs are never disposable, whatever the manifest claims.
    # Match file identity, so case or link aliases cannot hide a declared member;
    # the change-aware refresh sees declarations added while members were hashed.
    paths = {str(p) for _, p, *_ in plans}
    member_ids = {(m['device'], m['inode']) for m, *_ in plans}
    fresh = reusable_inputs.refresh(store.root, declared, store=store)
    for index in (declared, fresh):
        ids = reusable_inputs.identities(store.root, index)
        clash = sorted(str(p) for m, p, _, exists, *_ in plans if exists and (m['device'], m['inode']) in ids)
        require(not clash, 'Reusable library input is not disposable: ' + (clash[0] if clash else ''))
    # Declarations held only by members become durable before their declarer is unlinked.
    def member(path):
        try:
            st = os.stat(path)
        except OSError:
            return path in paths
        return (st.st_dev, st.st_ino) in member_ids
    declared = fresh  # durable records come from the freshest index: a declaration seen only by the refresh counts too
    orphaning = {k: v for k, v in declared.items() if os.path.exists(k) and not member(k)
                 and all(member(d['source']) for d in v['declared_by'])}
    # A bundle losing its receipt or manifest loses the only list of what it retains (originals, source draft,
    # policy), even where another declarer exists today: record that list per bundle before any unlink. Discovery
    # requires this record before it stops holding for a bundle whose provenance is gone.
    bundles = sorted({os.path.normpath(str(p.parent / 'derivation.json')) for _, p, *_ in plans
                      if p.name in ('derivation.json', 'manifest.json') and p.parent.parent.name == 'input-auto'})
    retained = {b: [{'path': k, 'sha256': sha(k) if os.path.isfile(k) and not os.path.islink(k) else None,
                     'declared_by': v['declared_by']} for k, v in sorted(declared.items())
                    if os.path.exists(k) and not member(k) and any(
                        os.path.normpath(str(d.get('source'))) == b and str(d.get('field', '')).startswith(reusable_inputs.KEPT_FIELD)
                        for d in v['declared_by'])] for b in bundles}
    # Root owns the lock throughout. Refresh open files after hashing, then unlink
    # only exact stat identities; do not re-read/decode every media file.
    opened = output_archive.active_files()
    with journal_path.open('a') as log:
        if not history:
            append(log, header)
        if completed and not any(x.get('phase') == 'completed_job_proofs' for x in history):
            append(log, {'phase': 'completed_job_proofs', 'jobs': completed})
        if orphaning and not any(x.get('phase') == 'library_inputs_declared' for x in history):
            append(log, {'phase': 'library_inputs_declared', 'revision': reusable_inputs.REVISION, 'inputs': [
                {'path': k, 'sha256': sha(k) if os.path.isfile(k) and not os.path.islink(k) else None,
                 'declared_by': orphaning[k]['declared_by']} for k in sorted(orphaning)]})
        for b in bundles:
            if not any(x.get('phase') == 'bundle_dependencies_declared' and x.get('bundle') == b for x in history):
                append(log, {'phase': 'bundle_dependencies_declared', 'revision': reusable_inputs.REVISION, 'bundle': b,
                             'inputs': retained[b]})
        for m, p, proofs, exists, basis_kind, digest in plans:
            prepared.require_lock(store, desktop_lock)
            if exists:
                checked_path(str(p), roots, gen)
                if p.parent in gen:
                    opened = output_archive.active_files()
                    generated_dir(p.parent, gen[p.parent], opened)
                require(str(p) not in opened and identity(p.lstat()) == expected(m), 'Artifact changed or opened before unlink')
                append(log, {'phase': 'unlink_intent', 'path': str(p), 'sha256': digest,
                             'identity': list(expected(m)), 'allocated_bytes': m['allocated_bytes'],
                             'completion_basis': basis_kind, 'receipts': proofs})
                p.unlink()
                directory_fd = os.open(p.parent, os.O_RDONLY)
                try:
                    os.fsync(directory_fd)
                finally:
                    os.close(directory_fd)
            if str(p) not in deleted:
                append(log, {'phase': 'deleted', 'path': str(p), 'at': datetime.now(timezone.utc).isoformat()})
        append(log, {'phase': 'cohort_completed', 'manifest': manifest, 'count': len(members)})
    return {'revision': REVISION, 'status': 'completed', 'manifest': manifest,
            'files_removed_this_call': sum(x[3] for x in plans),
            'allocated_bytes_removed_this_call': sum(x[0]['allocated_bytes'] for x in plans if x[3]),
            'logical_bytes_removed_this_call': sum(x[0]['size'] for x in plans if x[3]),
            'journal': str(journal_path), 'quality_pass_claimed': False}

"""Close step after cloud readback: retire a fully delivered first-try enrollment, then remove completed local work.

Root runs this as the last Phase 7 step, after the remote readback that marks transfers cloud_verified, and at any
later close (idempotent; each run builds fresh, content-addressed cohorts from the current config and files):
  .venv/bin/python scripts/completion_cleanup.py close            # dry run: nothing written
  .venv/bin/python scripts/completion_cleanup.py close --apply    # takes the desktop lock (non-blocking)

1. If data/state/first-try-delivery-pending.json exists, retire it only when first_try_enrollment_retirement.check is
   retirable (every member the exact current cloud_verified owner, no active event). Otherwise nothing below runs.
2. With no live publish, jobs root declared complete in data/state/completion-cleanup.json `complete_manifests` (exact
   manifest pin, per job the complete slot set and its source row/brief) and not listed in `active_jobs` get one
   completed-job cohort (completed_job_cohort): their outputs/<run>/<job>/ files, exports and masters together, under a
   proof replayed from database receipts only; then the standard delivered-output-cleanup-r1 read-side record. A
   delivered manifest alone never makes a job complete; undeclared or changed jobs stay.
3. One exact cloud-copy cohort (cloud_copy_cohort) removes delivered-byte duplicates elsewhere under outputs/.
`active_directories`, every path their JSON names, reusable inputs, theme-library pins and code not in git history
are never members. Proofs and manifests go under data/state/cleanup-retained-receipts/completion-cleanup/, journals
beside it; completed_artifact_cleanup.apply holds on any change. Without the adopted config only step 1 runs.
Nothing is uploaded, regenerated, QA-replayed or deleted on Drive.
"""
import argparse
import fcntl
import json
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import completed_artifact_cleanup as cleanup  # noqa: E402
import first_try_enrollment_retirement as retirement  # noqa: E402

CONFIG = 'data/state/completion-cleanup.json'
REVISION = 'completion-cleanup-r1'


def _config(root, override=None):
    path = Path(override) if override else Path(root) / CONFIG
    if not path.exists():
        return None
    cleanup.require(not path.is_symlink(), 'Symlinked completion-cleanup config')
    raw = path.read_bytes()   # parsed and hashed from the same bytes: the pin always names the config that selected
    cfg = json.loads(raw)
    cfg['_pin'] = {'path': str(path), 'sha256': cleanup.sha_bytes(raw)}
    cleanup.require(cfg.get('revision') == REVISION and isinstance(cfg.get('authorization'), dict)
                    and isinstance(cfg.get('active_jobs', {}), dict) and isinstance(cfg.get('active_directories', []), list),
                    'Invalid completion-cleanup config')
    return cfg


def _payload(data):
    return (json.dumps(data, indent=1, sort_keys=True) + '\n').encode()


def write_atomic(path, data):
    """Content-addressed staging: reuse an existing file only if its bytes are exactly data; otherwise (absent,
    truncated, corrupt) write a temp file, fsync it and rename it into place, then fsync the directory."""
    path = Path(path)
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
    fd = os.open(path.parent, os.O_RDONLY)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


def _write_pinned(path, payload):
    """Named by the whole payload's hash, so bytes at that name can only be this payload; written atomically."""
    write_atomic(path, _payload(payload))
    return {'path': str(path), 'sha256': cleanup.sha(path)}


def close(store, lock=None, apply=False, config=None):
    import tempfile
    import completed_job_cohort
    import cloud_copy_cohort
    root = Path(store.root)
    result = {'revision': REVISION, 'apply': apply, 'quality_pass_claimed': False}
    preview = None
    if (root / retirement.ENROLLMENT).exists():
        proof = retirement.check(store)
        proof.pop('enrollment_text')
        result['retirement'] = {k: proof[k] for k in ('retirable', 'members', 'exactly_delivered', 'undelivered',
                                                      'active_events', 'members_sha256', 'enrollment')}
        if not proof['retirable']:
            return {**result, 'status': 'held', 'reason': 'Enrollment not fully cloud verified or an event is active'}
        if apply:
            result['retired'] = retirement.retire(store, lock, proof['members_sha256'])
        else:
            preview = {'manifest': proof['manifest'], 'enrollment': proof['enrollment']}  # dry run: as if retired
    live = [r for r in cleanup.live_publish(root) if not (preview and r.startswith('first-try enrollment is live'))]
    if live:
        return {**result, 'status': 'held', 'reason': '; '.join(live)}
    cleanup.require(not (apply and config), '--config previews only; apply reads the adopted ' + CONFIG)
    cfg = _config(root, config)
    if cfg is None:
        return {**result, 'status': 'cleanup_not_configured', 'reason': CONFIG + ' not adopted by root'}
    work = root / 'data/state/cleanup-retained-receipts/completion-cleanup'
    excluded = list(cfg.get('active_directories', []))
    active_jobs = cfg.get('active_jobs', {})
    # Active jobs keep every directory named for them, so their exports are not leaf-cleaned either.
    held_dirs = sorted({str(p.relative_to(root)) for job in active_jobs
                        for p in (root / 'outputs').glob('**/' + job) if p.is_dir() and not p.is_symlink()})
    # Every close builds fresh, content-addressed cohorts from the current config and files: a new exclusion applies
    # at once, newly eligible jobs are picked up, and a cohort interrupted earlier is never reused wholesale.
    scratch = tempfile.TemporaryDirectory()
    try:
        job_manifest = completed_job_cohort.build(root, cfg.get('complete_manifests', []), excluded + held_dirs,
                                                  work / 'proofs' if apply else scratch.name, active_jobs=active_jobs,
                                                  active_plans=cfg.get('active_plans', []), store=store)
        result['jobs'] = {'cleaned': sorted(job_manifest['completed_jobs']), 'held': job_manifest['held_jobs'],
                          'active': active_jobs, 'files': job_manifest['count'], 'allocated_bytes': job_manifest['allocated_bytes']}
        roots = sorted(str(p.relative_to(root)) for p in (root / 'outputs').iterdir() if p.is_dir() and not p.is_symlink()
                       and str(p.relative_to(root)) not in excluded)
        copy_manifest = cloud_copy_cohort.build(root, roots, excluded + held_dirs, cleaning=set(job_manifest['completed_jobs']),
                                                active_plans=cfg.get('active_plans', []), store=store)
    finally:
        scratch.cleanup()
    job_paths = {m['path'] for m in job_manifest['members']}
    copy_manifest['members'] = [m for m in copy_manifest['members'] if m['path'] not in job_paths]
    copy_manifest['count'] = len(copy_manifest['members'])
    # The jobs this close cleans are not consumers of copies elsewhere; apply replays these exact proofs before relying on that.
    copy_manifest['completed_jobs'] = job_manifest['completed_jobs']
    if apply:  # both cohorts apply only while this exact adopted config stands (state_patch uses its own lock)
        config_pin = cfg['_pin']
        job_manifest['completion_config'] = copy_manifest['completion_config'] = config_pin
    result['exact_copies'] = {'files': copy_manifest['count'], 'allocated_bytes': sum(m['allocated_bytes'] for m in copy_manifest['members'])}
    if not apply:
        return {**result, 'status': 'would_clean'}
    applied = []
    for label, data in (('jobs', job_manifest), ('exact-copies', copy_manifest)):
        if data['count']:
            name = label + '-' + cleanup.sha_bytes(_payload(data))[:16]   # the whole manifest: exclusions and plans too
            pin = _write_pinned(work / f'{name}-manifest.json', data)
            applied.append(cleanup.apply(store, manifest=pin, authorization=cfg['authorization'],
                                         registered_roots=sorted({str(root / 'outputs' / Path(m['path']).relative_to(root / 'outputs').parts[0])
                                                                  for m in data['members']}),
                                         journal=str(work.parent / f'completion-cleanup-{name}.jsonl'), desktop_lock=lock))
        if label == 'jobs' and data['completed_jobs']:  # read-side completion before any further cohort can hold
            result['archive_records'] = archive_records(store, data, work)
    return {**result, 'status': 'cleaned', 'applied': applied}


def removed_bytes(journals, job):
    """Cumulative bytes removed for a job across every completion-cleanup journal. Sizes are recorded only on
    unlink_intent lines (deleted lines carry the path), so intents are read, but each removal is counted once per exact
    file (path + identity) and only when confirmed: a deleted line following that intent, or, for a path with no
    confirmed removal at all, the path being absent now (an unlink that completed before its record). An unconfirmed
    intent whose path still exists (failed unlink) is not counted; a file recreated at the same path and removed again
    with confirmation counts again."""
    sizes, confirmed, latest = {}, set(), {}
    for journal in sorted(Path(journals).glob('completion-cleanup-jobs-*.jsonl')):
        pending = {}
        for line in journal.read_text().splitlines():
            entry = json.loads(line) if line else {}
            path = entry.get('path')
            if not path or job not in Path(path).parts:
                continue
            if entry.get('phase') == 'unlink_intent':
                key = (path, tuple(entry.get('identity') or ()))
                sizes[key] = entry.get('allocated_bytes', 0)
                pending[path] = key
                latest[path] = key
            elif entry.get('phase') == 'deleted' and path in pending:
                confirmed.add(pending[path])
    # Journal files are content-addressed, so their order is not chronological: an unconfirmed intent counts only for a
    # path with no confirmed removal anywhere (that removal already explains the absence). Undercounts, never doubles.
    confirmed_paths = {path for path, _ in confirmed}
    unconfirmed_gone = {key for path, key in latest.items()
                        if path not in confirmed_paths and not os.path.lexists(path)}
    return sum(sizes[key] for key in confirmed | unconfirmed_gone)


def archive_records(store, job_manifest, work):
    """The compact read-side record output_archive.archived_view already understands (delivered-output-cleanup-r1,
    final_outputs_only, removed, technical_completion with quality_pass_claimed false), so the dashboard and tick show
    each cleaned job as technically complete with its finals on Drive, never as missing work to regenerate."""
    cleanup.require_config(job_manifest)   # even a zero-member cohort records completion only under its staged config
    import drive_delivery as dd
    import output_archive
    root = Path(store.root)
    written, held = [], {}
    with store.connect() as c:
        for job, descriptor in sorted(job_manifest['completed_jobs'].items()):
            # Revalidate completion (review, attempts, pinned current slot owners, no unhandled event or active worker)
            # immediately before recording it; a job reopened since its files went stays without a completion record.
            try:
                cleanup.completed_job_proofs(c, {'completed_jobs': {job: descriptor}}, root, cleanup.current_queue(store))
            except ValueError as exc:
                held[job] = str(exc)
                continue
            old = output_archive.record(store, job)
            proof = json.loads(Path(descriptor['proof']['path']).read_text())
            finals, defects, signature, members = [], [], None, {}
            from urllib.parse import quote
            from desktop_name_migration import effective_receipt
            for slot in proof['required_slots']:
                row = c.execute('SELECT * FROM desktop_transfers WHERE id=?', (slot['transfer_id'],)).fetchone()
                body = effective_receipt(c, row['id'], json.loads(row['body']))
                signature = signature or row['signature']
                defects.extend(d for d in body.get('known_defects', []) if d not in defects)
                try:
                    rel = str(Path(body.get('source', '')).resolve().relative_to(root))
                except ValueError:
                    rel = None
                info = {'sha256': slot['sha256'], 'bytes': body.get('bytes')}
                if rel and rel.startswith('outputs/'):
                    # Receipt-backed member: previews resolve from the exact Drive copy (output_archive.asset/media).
                    members[rel] = {**info, 'probe': {}, 'remote_id': body.get('remote_id'),
                                    'destination': body.get('destination'), 'parent_id': body.get('parent_id')}
                    info = {**info, 'path': rel, 'url': '/media?path=' + quote(rel)}
                finals.append({**output_archive.receipt_asset_fields(slot['slot']), 'asset_id': slot['slot'], 'path': rel,
                               'file': info})
            raw = next((j for j in store.inputs()[0]['jobs'] if j['id'] == job), {'id': job})
            by_path = {f['path']: f['file'] for f in finals if f['path']}
            # The presentation fields Store.decorate adds and web/app.js reads (asset_id, review, comments).
            snapshot = {**raw, 'assets': [{**a, 'file': by_path.get(a.get('path')), 'asset_id': a.get('id') or a.get('path'),
                                           'review': None, 'comments': []} for a in store.evidence(job).get('assets', [])],
                        'delivery_assets': finals, 'delivery_files': finals,
                        'delivery': {'status': 'uploaded', 'uploaded': len(finals), 'total': len(finals)},
                        'required_roles': sorted({f['role'] for f in finals}), 'photo_set_complete': True,
                        'pending_events': 0, 'delivery_holds': [], 'delivery_blockers': [],
                        'worker': {'status': 'delivered_local_outputs_removed'}, 'review_signature': signature,
                        'can_approve': False, 'delivery_ready': False, 'delivery_batch_ready': False,
                        'technical_availability_complete': True, 'quality_pass_claimed': False, 'known_defects': defects,
                        'studio_allocation': proof.get('studio_allocation', [])}
            roots = sorted(set((old or {}).get('roots', [])) |
                           {(str(Path(m['path']).parent.relative_to(root)) + '/').split('/' + job + '/')[0] + '/' + job
                            for m in job_manifest['members'] if m['owner_jobs'] == [job]})
            # Files deliberately kept (exclusions, references, code not in git) are not library declarations.
            kept = sorted(str(Path(parent, name).relative_to(root)) for rel in roots if (root / rel).is_dir()
                          for parent, _, names in os.walk(root / rel, followlinks=False) for name in names)
            record = {'revision': 'delivered-output-cleanup-r1', 'mode': 'final_outputs_only', 'job': job, 'status': 'removed',
                      'project_root': str(root), 'roots': roots, 'members': members, 'snapshot': snapshot,
                      'fingerprint': output_archive.fingerprint(store, job), 'remote_id': None,
                      'destination_name': 'Delivered finals retained on Google Drive',
                      'created_at': (old or {}).get('created_at') or dd.stamp(), 'removed_at': dd.stamp(),
                      'final_transfer_ids': proof['transfer_ids'], 'local_bytes_removed': removed_bytes(work.parent, job),
                      'retained_library_inputs': [], 'kept_paths': kept,
                      'cloud_readback': {'checked_at': dd.stamp(), 'basis': 'completion-cleanup-r1: every declared slot is the exact '
                                         'current cloud_verified owner; no visual quality pass claimed'},
                      'technical_completion': {'technical_availability_complete': True, 'quality_pass_claimed': False,
                                               'known_defects': defects, 'completion_plan': descriptor['proof'],
                                               'retained_evidence': [descriptor['proof'], proof['first_try_manifest'],
                                                                     {'path': str(work.parent), 'kind': 'completion-cleanup-*.jsonl journals'}]}}
            identity = lambda r: (r.get('fingerprint'), r.get('final_transfer_ids'), (r.get('technical_completion') or {}).get('completion_plan'))
            # Per job, right before accepting or saving its record: a job made active since (state_patch has its own lock)
            # never receives a completion record.
            cleanup.require_config(job_manifest)
            if old and identity(old) == identity(record) and old.get('local_bytes_removed') == record['local_bytes_removed'] \
                    and old.get('roots') == record['roots'] and old.get('kept_paths') == record['kept_paths']:
                written.append(job)
                continue  # nothing changed since the last close
            if old and identity(old) != identity(record):
                hist = output_archive.journal(store, job).parent / 'history'
                hist.mkdir(parents=True, exist_ok=True)
                (hist / (output_archive.digest([job, old.get('created_at'), old.get('fingerprint'), identity(old)[2]]) + '.json')).write_text(json.dumps(old))
            output_archive.save(store, record)
            written.append(job)
    return {'recorded': written, 'held': held}


def main(argv=None):
    from dashboard import Store
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('command', choices=['close'])
    ap.add_argument('--apply', action='store_true')
    ap.add_argument('--config', help='dry run only: preview with a proposed config')
    a = ap.parse_args(argv)
    store = Store()
    if not a.apply:
        print(json.dumps(close(store, config=a.config), indent=1, sort_keys=True))
        return
    with (Path(store.root) / 'data/state/desktop-delivery.lock').open('a') as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            raise SystemExit('HOLD: desktop lock busy')
        print(json.dumps(close(store, lock, apply=True), indent=1, sort_keys=True))


if __name__ == '__main__':
    main()

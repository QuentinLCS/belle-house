"""Locked, exact cloud-readback leaf cleanup; no QA, Drive writes or job inference.

Root enrolls pinned manifests and explicit external roots. Mixed-job folders are
allowed: each disposable leaf must independently equal cloud-verified bytes.
"""
import copy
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
# r2: a job's own reference does not keep the exact bytes that job delivered and Drive verified (own_delivery_users).
OWN_DELIVERY_COHORT = 'belle-completed-exact-cloud-duplicate-deletion-cohort-r2'
COHORTS = {'belle-completed-exact-cloud-duplicate-deletion-cohort-r1',
           'belle-completed-exact-cloud-bin-deletion-cohort-r1', OWN_DELIVERY_COHORT}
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


def sha_bytes(data):
    return hashlib.sha256(data).hexdigest()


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


def _add_paths(root, payload, out):
    """Every path string in payload, as recorded and as resolved (a pre-move absolute path names its new place)."""
    stack = [payload]
    while stack:
        value = stack.pop()
        if isinstance(value, dict):
            stack.extend(value.values())
        elif isinstance(value, list):
            stack.extend(value)
        elif isinstance(value, str) and value and '\n' not in value and len(value) <= 4096:
            p = os.path.normpath(value if os.path.isabs(value) else os.path.join(str(root), value))
            out.add(p)
            out.add(os.path.normpath(os.path.realpath(p)))


def add_document_paths(root, document, payload, out):
    """Paths a work document names, read both from the project root and from the document's own folder: renderers
    such as export_media resolve spec-relative paths, so either reading keeps the file."""
    _add_paths(root, payload, out)
    _add_paths(Path(document).parent, payload, out)


def _live_files(root):
    root = Path(root)
    return [root / 'data/state/first-try-delivery-pending.json', root / 'data/state/theme-library.json',
            *sorted((root / 'data/state/delivery-events').glob('*.event.json')),
            *sorted((root / 'data/state/weekly-delivery-events').glob('*.event.json'))]


def live_state(root, extra_dirs=(), extra_files=()):
    """Stat signature of everything live_publish and theme_library_pins read: the enrollment, theme manifest, event
    files, day-migration receipts and the launchd plists of armed day events. Any change re-reads them."""
    import delivery_events
    root = Path(root)
    files = (list(_live_files(root)) + sorted((root / 'data/state/weekly-delivery-events/day-migrations').glob('*.json'))
             + sorted((root / 'data/state/reviews').glob('*.json')) + [root / 'data/state/first-try-generation-attempts.json',
                                                                         root / 'data/queue.json', root / 'config/workflow.json',
                                                                         root / 'data/state/completion-cleanup.json']
             + sorted(q for area in ('data/plans', 'assets') for q in (root / area).rglob('*.json'))
             + sorted(q for d in extra_dirs for q in Path(d).rglob('*.json'))
             + [Path(root) / f for f in extra_files])
    for event in sorted((root / 'data/state/delivery-events').glob('*.event.json')):
        try:
            day = json.loads(event.read_text()).get('posting_date')
        except (ValueError, OSError):
            day = None
        if isinstance(day, str):
            files.append(delivery_events.plist_path(day))
    out = []
    for f in files:
        try:
            out.append((str(f), identity(f.lstat())))
        except FileNotFoundError:
            out.append((str(f), None))
    return out


def live_publish(root):
    """Reasons a first-try publish can still replay local files (empty when none).

    first_try_delivery.validate_manifest pins every member and walks its whole
    generation chain (request, contract, inputs) before skipping delivered ones,
    so no leaf may go while an enrollment or an active event exists. Root retires
    a fully delivered enrollment first (first_try_enrollment_retirement.py).
    Event activity uses the owners' semantics: a weekly event is active while
    armed; an r125 day event stays 'armed' on disk forever and is inactive only
    when weekly_delivery_events._day_migrated proves its exact migration.
    """
    import types
    import weekly_delivery_events
    root = Path(root).resolve()  # migration receipts record absolute event paths
    reasons = []
    enrollment = root / 'data/state/first-try-delivery-pending.json'
    if os.path.lexists(enrollment):
        reasons.append('first-try enrollment is live: ' + str(enrollment))
    for event in sorted((root / 'data/state/weekly-delivery-events').glob('*.event.json')):
        require(not event.is_symlink(), 'Symlinked delivery event')
        if json.loads(event.read_text()).get('status') == 'armed':
            reasons.append('weekly event armed: ' + event.name)
    owner = types.SimpleNamespace(root=root)
    for event in sorted((root / 'data/state/delivery-events').glob('*.event.json')):
        require(not event.is_symlink(), 'Symlinked delivery event')
        raw = event.read_bytes()
        body = json.loads(raw)
        if body.get('status') == 'armed' and not weekly_delivery_events._day_migrated(owner, event, raw, body.get('posting_date')):
            reasons.append('day event armed and not migrated: ' + event.name)
    return reasons


def theme_library_pins(root, connection):
    """Local files theme_library.pinned_provenance replays for each enrolled member's original receipt."""
    root = Path(root)
    path = root / 'data/state/theme-library.json'
    out = set()
    if not os.path.lexists(path):
        return out
    require(not path.is_symlink(), 'Symlinked theme-library manifest')
    ids = set()
    for series in json.loads(path.read_text()).get('series') or []:
        for member in series.get('members') or []:
            require(isinstance(member.get('transfer_id'), str), 'Theme-library member without transfer id')
            ids.add(member['transfer_id'])
    for tid in sorted(ids):
        row = connection.execute('SELECT body FROM desktop_transfers WHERE id=?', (tid,)).fetchone()
        require(row is not None, 'Theme-library original receipt missing: ' + tid)
        body = json.loads(row['body'])
        _add_paths(root, [body.get('first_try_delivery'), body.get('source_carousel')], out)
    return out


# Typed, like reusable_inputs: review sections that hold product identity evidence, and any review entry carrying
# original-source markers (official/creator/Drive reference). Generated assets and history are never read here.
IDENTITY_SECTIONS = ('bottle_references', 'handbag_identity', 'jewelry_identity', 'intake_evidence', 'intake_candidate',
                     'variant_group', 'celebrity_assessment')
ORIGINAL_MARKERS = ('permitted_use', 'creator', 'source_url', 'drive_file_id')


def review_originals(root):
    """Paths and file identities of authentic product and creative originals that retained reviews name."""
    root = Path(root)
    paths = set()
    for review in sorted((root / 'data/state/reviews').glob('*.json')):
        require(not review.is_symlink(), 'Symlinked review')
        data = json.loads(review.read_text())
        if not isinstance(data, dict):
            continue
        for section in IDENTITY_SECTIONS:
            if section in data:
                _add_paths(root, data[section], paths)
        if isinstance(data.get('reference_path'), str):  # single-original perfume reviews: reference_path + official_url
            _add_paths(root, [data['reference_path']], paths)
        stack = [data]
        while stack:
            value = stack.pop()
            if isinstance(value, dict):
                if any(m in value for m in ORIGINAL_MARKERS):
                    _add_paths(root, [v for v in value.values() if isinstance(v, str)], paths)
                stack.extend(value.values())
            elif isinstance(value, list):
                stack.extend(value)
    ids = set()
    for p in paths:
        try:
            st = os.stat(p)
        except OSError:
            continue
        ids.add((st.st_dev, st.st_ino))
    return paths, ids


def declaration_manifests(root, declarations=None):
    """(paths, ids) of every completion declaration manifest: the given declarations, else the adopted
    completion-cleanup.json `complete_manifests`. Every close reads them again, so no cleanup route removes one."""
    root = Path(root)
    if declarations is None:
        config = root / 'data/state/completion-cleanup.json'
        declarations = json.loads(config.read_text()).get('complete_manifests', []) if config.is_file() else []
    paths, ids = set(), set()
    for d in declarations:
        path = (d.get('manifest') or {}).get('path') if isinstance(d, dict) else None
        if isinstance(path, str):
            p = path if os.path.isabs(path) else str(root / path)
            paths |= {os.path.normpath(p), os.path.normpath(os.path.realpath(p))}
            try:
                st = os.stat(p)
                ids.add((st.st_dev, st.st_ino))
            except OSError:
                pass
    return paths, ids


def is_declaration(path, declared):
    paths, ids = declared
    p = os.path.normpath(str(path))
    st = os.lstat(p)
    return p in paths or os.path.normpath(os.path.realpath(p)) in paths or (st.st_dev, st.st_ino) in ids


def listed_plan_path(root, rel):
    """The one path a root-listed active plan is read and watched at: relative to the project, without '..', and not
    a symlink or under one."""
    require(isinstance(rel, str) and rel and not os.path.isabs(rel) and '..' not in Path(rel).parts,
            'Listed active plan must be a project-relative path without ..: ' + str(rel))
    plan = os.path.normpath(str(Path(root).resolve() / rel))
    require(os.path.realpath(plan) == plan, 'Listed active plan must not be a symlink or under one: ' + rel)
    return plan


def consumer_jobs(root, cleaning=(), active_plans=()):
    """Which work uses each file: ({path: users}, {(device, inode): users}) over every path named by the review of any
    job outside this cohort (user: the job), by a data/plans or assets plan owned by any job outside it (user:
    'plan:<job>'; the review's non-asset references: 'input:<job>'), by a plan without a string job owner (user: None, unknown ownership) or by a plan root lists in
    active_plans (user: None). A review records a job's own outputs; a plan is pending work, so it keeps what it names
    even when its own job delivered those bytes. Plans are read from the project root and their own folder."""
    root = Path(root)
    paths = {}

    def add(job, payload, document=None):
        named = set()
        if document is None:
            _add_paths(root, payload, named)
        else:
            add_document_paths(root, document, payload, named)
        for p in named:
            paths.setdefault(p, set()).add(job)

    for review in sorted((root / 'data/state/reviews').glob('*.json')):
        job = review.stem
        if job in cleaning:  # an old removal record proves nothing about a reopened job: every other review counts
            continue
        data = json.loads(review.read_text())
        # Classified per occurrence: an asset's own path / file.path field is the job's output (user: the job); every
        # other occurrence of any path (receipts, QA evidence, downloads, relocation originals, sources) is an input
        # (user: 'input:<job>') that keeps the file, even when the same path is also an asset.
        stripped = copy.deepcopy(data)
        outputs = set()
        for a in (stripped.get('assets') or []) if isinstance(stripped, dict) else []:
            if isinstance(a, dict):
                _add_paths(root, [a.pop('path', None)], outputs)
                if isinstance(a.get('file'), dict):
                    _add_paths(root, [a['file'].pop('path', None)], outputs)
        inputs = set()
        _add_paths(root, stripped, inputs)
        for p in outputs:
            paths.setdefault(p, set()).add(job)
        for p in inputs:
            paths.setdefault(p, set()).add('input:' + job)
    for area in ('data/plans', 'assets'):
        for plan in (root / area).rglob('*.json'):
            try:
                value = json.loads(plan.read_text())
            except (ValueError, UnicodeError, OSError):
                continue
            owner = value.get('job', value.get('job_id')) if isinstance(value, dict) else None
            if not isinstance(owner, str):  # e.g. a generic export spec: unknown ownership keeps what it names
                add(None, value, plan)
            elif owner not in cleaning:
                add('plan:' + owner, value, plan)
    for rel in sorted(active_plans):  # root-listed active plans, wherever they live: the plan and all it names stay
        plan = listed_plan_path(root, rel)
        try:
            value = json.loads(Path(plan).read_text())
        except (ValueError, UnicodeError, OSError) as exc:
            raise ValueError('Listed active plan is unreadable: ' + str(rel)) from exc
        add(None, [plan])
        add(None, value, plan)
    ids = {}
    for p, jobs in paths.items():
        try:
            st = os.stat(p)
        except OSError:
            continue
        ids.setdefault((st.st_dev, st.st_ino), set()).update(jobs)
    return paths, ids


def active_consumer_paths(root, cleaning=(), active_plans=()):
    """Files still used by work that is not being cleaned (consumer_jobs, whoever uses them). Like
    output_archive.no_borrowed_sources, but it protects the files instead of holding a whole job behind a historical
    proposal."""
    paths, ids = consumer_jobs(root, cleaning, active_plans)
    return set(paths), set(ids)


def own_delivery_users(path, users, own_jobs):
    """Users of path (consumer_jobs) other than the reviews of own_jobs: the jobs whose verified cloud_verified transfer
    holds exactly these bytes. Their review naming that copy records an output, not an input; plans always keep it."""
    paths, ids = users
    p = os.path.normpath(str(path))
    st = os.lstat(p)
    found = set(paths.get(p, ())) | set(paths.get(os.path.normpath(os.path.realpath(p)), ())) | set(ids.get((st.st_dev, st.st_ino), ()))
    return found - set(own_jobs)


def require_used_only_by_owner(path, users, own_jobs):
    others = own_delivery_users(path, users, own_jobs)
    require(not others, 'Artifact is still used by an active job or plan: ' + os.path.normpath(str(path))
            + ' (' + ', '.join(sorted(str(j) for j in others)) + ')')


def open_library_obligations(connection):
    """sha256 of celebrity cards whose library mirror is still owed (celebrity_library r130): kept until consumed."""
    if not connection.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='celebrity_library_obligations'").fetchone():
        return set()
    return {r[0] for r in connection.execute(
        "SELECT sha256 FROM celebrity_library_obligations WHERE status IN ('pending','activated','mirroring')")}


def require_not_consumed(path, consumed):
    paths, ids = consumed
    p = os.path.normpath(str(path))
    st = os.lstat(p)
    require(p not in paths and os.path.realpath(p) not in paths and (st.st_dev, st.st_ino) not in ids,
            'Artifact is still used by an active job or plan: ' + p)


def require_config(data):
    """A cohort staged under an adopted completion-cleanup config applies only while that exact config stands: a
    protection added since (active job, directory or plan) stops the run."""
    pin = data.get('completion_config')
    if pin:
        path = Path(pin['path'])
        require(path.is_file() and not path.is_symlink() and sha(path) == pin['sha256'],
                'Completion-cleanup config changed since this cohort was staged; rebuild it')


def _union(a, b):
    return a[0] | b[0], a[1] | b[1]


def _consumption(root, completed, data):
    """(strict, users). Strict uses always keep a member. users is set for r2 own-delivery cohorts only: a use keeps
    the member unless it comes from a job whose verified transfer delivered exactly its bytes."""
    plans = data.get('active_plans', ())
    if data.get('revision') == OWN_DELIVERY_COHORT:
        return active_refs(root, data), consumer_jobs(root, set(completed), plans)
    return _union(active_consumer_paths(root, set(completed), plans), active_refs(root, data)), None


MEDIA_SUFFIXES = {'.png', '.jpg', '.jpeg', '.webp', '.mp4', '.mov'}


def celebrity_mirror_pending(connection, basis, digest):
    """A dated celebrity card stays local until its library mirror is done: a current library:celebrity slot owns
    exactly these bytes, cloud_verified (Quentin, 20 October 2026: wait for the mirror)."""
    if not any(str(b.get('slot', '')).startswith('celebrity') for b in basis):
        return False
    row = connection.execute(
        "SELECT 1 FROM desktop_slots s JOIN desktop_transfers t ON t.id=s.transfer_id "
        "WHERE s.slot LIKE 'library:celebrity:%' AND t.sha256=? AND t.status='cloud_verified'", (digest,)).fetchone()
    return row is None


def verified_drive_transfer(root, basis, digest, size, path, cache=False):
    """The first receipt-basis transfer whose effective Drive copy holds exactly these bytes now, or None."""
    import delivered_bytes
    rel = Path(path).resolve().relative_to(Path(root).resolve()).as_posix()
    for b in basis:
        try:
            delivered_bytes.verify_transfer_copy(root, b['transfer_id'], digest, size, rel, cache=cache)
            return b['transfer_id']
        except delivered_bytes.Unavailable:
            continue
    return None


def record_cloud_copy(connection, root, p, m, digest):
    """Before an own-delivery (r2) unlink: prove again that the chosen transfer's current Drive copy holds exactly these
    bytes, then record the copy's identity, probe and Drive location so the dashboard and delivered_bytes can read it."""
    import desktop_name_migration
    import output_archive
    from completion_cleanup import write_atomic
    from dashboard import probe_media
    import delivered_bytes
    rel = Path(p).resolve().relative_to(Path(root).resolve()).as_posix()
    transfer_id = m.get('drive_transfer_id')
    require(transfer_id in {b['transfer_id'] for b in m['receipt_basis']}, 'Cloud copy names no verified Drive transfer: ' + str(p))
    require(not celebrity_mirror_pending(connection, m['receipt_basis'], digest), 'Celebrity library mirror not done for: ' + str(p))
    try:
        dest = delivered_bytes.verify_transfer_copy(root, transfer_id, digest, m['size'], rel, fresh=True)
    except delivered_bytes.Unavailable as exc:
        raise ValueError('Drive copy no longer holds these bytes; kept: ' + str(exc)) from exc
    # The dashboard probes present files on every view; a removed one keeps exactly that probe, so it validates as before.
    probe = probe_media(Path(p)) if Path(p).suffix.lower() in MEDIA_SUFFIXES else {}
    basis = next(b for b in m['receipt_basis'] if b['transfer_id'] == transfer_id)
    row = connection.execute('SELECT body FROM desktop_transfers WHERE id=?', (transfer_id,)).fetchone()
    body = desktop_name_migration.effective_receipt(connection, transfer_id, json.loads(row['body']))
    record = {'revision': output_archive.CLOUD_COPY_MAPPING, 'path': rel, 'job': basis['job'], 'slot': basis['slot'],
              'transfer_id': transfer_id,
              'member': {'sha256': digest, 'bytes': m['size'], 'remote_id': body['remote_id'], 'destination': str(dest),
                         'transfer_id': transfer_id, 'probe': probe}}
    write_atomic(output_archive.cloud_copy_mapping_path(root, rel), (json.dumps(record, indent=1, sort_keys=True) + '\n').encode())


def _require_unused(p, m, consumed, users):
    require_not_consumed(p, consumed)
    if users is not None:
        require_used_only_by_owner(p, users, [b['job'] for b in m['receipt_basis']])


def _excluded(data):
    return [Path(d) for d in data.get('excluded_directories', [])]


def active_refs(root, data):
    """Paths named by JSON inside the cohort's excluded (active) directories, re-read at apply time; cohort manifests
    themselves (staged deletion lists) are not uses."""
    lists = COHORTS | OBSOLETE | {JOB_COHORT}
    paths = set()
    for d in _excluded(data):
        for parent, dirs, files in os.walk(d, followlinks=False):
            for name in files:
                if not name.endswith('.json'):
                    continue
                try:
                    value = json.loads((Path(parent) / name).read_text())
                except (ValueError, UnicodeError, OSError):
                    continue
                if isinstance(value, dict) and value.get('revision') in lists:
                    continue
                add_document_paths(root, Path(parent) / name, value, paths)
    ids = set()
    for p in paths:
        try:
            st = os.stat(p)
        except OSError:
            continue
        ids.add((st.st_dev, st.st_ino))
    return paths, ids


def require_not_original(path, originals):
    paths, ids = originals
    p = os.path.normpath(str(path))
    st = os.lstat(p)
    require(p not in paths and os.path.realpath(p) not in paths and (st.st_dev, st.st_ino) not in ids,
            'Artifact is an input a retained review names (authentic original or reference): ' + p)


def require_not_protected(path, protected):
    p = os.path.normpath(str(path))
    require(p not in protected and os.path.normpath(os.path.realpath(p)) not in protected,
            'Artifact is pinned by a theme-library original receipt: ' + p)


CODE_SUFFIXES = {'.py', '.js', '.ts', '.sh', '.xlsx', '.xlsm'}


def git_blob(root, path):
    import subprocess
    r = subprocess.run(['git', '-C', str(root), 'hash-object', '--no-filters', str(path)], capture_output=True, text=True)
    require(r.returncode == 0, 'git hash-object failed: ' + r.stderr.strip()[-200:])
    return r.stdout.strip()


def reachable_blobs(root):
    import subprocess
    r = subprocess.run(['git', '-C', str(root), 'rev-list', '--objects', '--all'], capture_output=True, text=True)
    require(r.returncode == 0, 'git rev-list failed: ' + r.stderr.strip()[-200:])
    return {line.split()[0] for line in r.stdout.splitlines() if line}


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


def attempts_sha256(attempts, job):
    """A job's whole generation-attempt ledger: any added or changed attempt, even a completed one, differs."""
    mine = sorted((a for a in attempts if a.get('job') == job), key=lambda a: json.dumps(a, sort_keys=True))
    return sha_bytes(json.dumps(mine, sort_keys=True, separators=(',', ':')).encode())


def current_queue(store):
    """The expanded current queue rows by job id (Store.inputs), or None when the store cannot provide it."""
    return {j['id']: j for j in store.inputs()[0]['jobs']} if hasattr(store, 'inputs') else None


def declaration_current(connection, root, job, proof, queue=None):
    """completion-cleanup-r1 proofs: the source row and brief, review, attempt ledger and slot ownership they were
    declared on still hold."""
    root = Path(root)
    require(queue is not None, job + ': declaration proof needs the current queue')
    raw = queue.get(job)
    snapshot = proof.get('snapshot') or {}
    require(raw is not None and raw.get('source_row') == snapshot.get('source_row')
            and raw.get('brief_revision') == snapshot.get('brief_revision'), job + ': source row or brief changed since the completeness proof')
    review = root / 'data/state/reviews' / f'{job}.json'
    require(review.is_file() and sha(review) == proof['review_sha256'], job + ': review changed since the completeness proof')
    ledger = root / 'data/state/first-try-generation-attempts.json'
    attempts = json.loads(ledger.read_text()).get('attempts', []) if ledger.is_file() else []
    require(attempts_sha256(attempts, job) == proof['attempts_sha256'], job + ': generation-attempt ledger changed since the completeness proof')
    pending = connection.execute("SELECT s.slot FROM desktop_slots s JOIN desktop_transfers t ON t.id=s.transfer_id "
                                 "WHERE s.job=? AND t.status!='cloud_verified'", (job,)).fetchall()
    require(not pending, job + ': current slot not cloud verified: ' + ', '.join(r[0] for r in pending))
    for slot in proof.get('required_slots', []):
        current = connection.execute('SELECT transfer_id FROM desktop_slots WHERE job=? AND slot=?', (job, slot['slot'])).fetchone()
        require(current is not None and current[0] == slot['transfer_id'], job + ' ' + slot['slot'] + ': no longer the pinned current owner')


def completed_job_proofs(connection, data, root=None, queue=None):
    result = {}
    for job, descriptor in data['completed_jobs'].items():
        require(not connection.execute("SELECT 1 FROM desktop_transfers WHERE job=? AND status IN ('reserved','needs_attention')", (job,)).fetchone(), 'Unresolved delivery')
        require(not connection.execute('SELECT 1 FROM events WHERE job=? AND handled IS NULL', (job,)).fetchone(), 'Unhandled job event')
        worker = connection.execute('SELECT body FROM worker WHERE job=?', (job,)).fetchone()
        require(not worker or json.loads(worker['body']).get('status') not in
                ('running', 'generating', 'rendering', 'working', 'reserved'), 'Active production worker')
        proof = pinned(descriptor['proof'])
        require(proof.get('job') == job, 'Completion proof job differs')
        if proof.get('review_sha256') or proof.get('attempts_sha256'):
            require(root is not None, job + ': declaration proof needs the project root')
            declaration_current(connection, root, job, proof, queue)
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
            # Every proof, old or new: the pinned transfer must still be the current owner of its slot (same bytes).
            current = connection.execute('SELECT transfer_id FROM desktop_slots WHERE job=? AND slot=?', (job, row['slot'])).fetchone()
            require(current is not None and current[0] == tid, job + ' ' + row['slot'] + ': no longer the pinned current owner')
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
    # Another connection's commit (dashboard event, transfer, slot change) bumps data_version on this open connection.
    watch = store.connect()
    watched = watch.execute('PRAGMA data_version').fetchone()[0]
    watched_plans = [listed_plan_path(store.root, rel) for rel in data.get('active_plans', ())]
    live_sig = live_state(store.root, _excluded(data), watched_plans)   # signature first, then validate: no unobserved window
    require_config(data)
    live = live_publish(store.root)
    require(not live, 'Cleanup holds while a first-try publish is live: ' + '; '.join(live))
    # Index declared library inputs once before hashing; one change-aware recheck before any journal write.
    declared = reusable_inputs.discover(store.root, extra_roots=roots, store=store)
    library_base = declared   # the full Index (its snapshot covers registered external roots); refresh() returns a dict
    plans = []
    preserved = None
    with closing(store.connect()) as connection:
        # Exact-copy cohorts may carry the completed-job descriptors their builder exempted; they are replayed as proofs.
        completed = completed_job_proofs(connection, data, store.root, current_queue(store)) if data.get('completed_jobs') else {}
        protected = theme_library_pins(store.root, connection)
        originals = review_originals(store.root)
        manifests = declaration_manifests(store.root)
        consumed, users = _consumption(store.root, completed, data)
        owed = open_library_obligations(connection) if data['revision'] == OWN_DELIVERY_COHORT else set()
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
            require(not any(p == d or p.is_relative_to(d) for d in _excluded(data)), 'Artifact is inside an active directory: ' + str(p))
            require(not (p.exists() and is_declaration(p, manifests)), 'Completion declaration manifest is not disposable: ' + str(p))
            if p.exists():
                require_not_protected(p, protected)
            if data['revision'] in COHORTS:
                proofs = receipt(connection, m)
                require(m['sha256'] not in owed, 'Celebrity library mirror still owed for: ' + str(p))
                basis_kind = 'cloud-verified-file'
            else:
                require(m.get('artifact_basis') and not m.get('active_input_reference_paths'), 'Missing ownership or active input dependency')
                if p.suffix.lower() in CODE_SUFFIXES and p.exists():  # a journaled, already removed copy resumes below
                    # A code copy goes only when its exact bytes are a git blob reachable from the repo's refs.
                    require(isinstance((m.get('source_duplicate') or {}).get('git_blob'), str) and p.suffix.lower() not in {'.xlsx', '.xlsm'},
                            'Code/workbook is not disposable')
                    preserved = preserved if preserved is not None else reachable_blobs(store.root)
                    require(git_blob(store.root, p) == m['source_duplicate']['git_blob'] in preserved,
                            'Code copy is not preserved in reachable git history: ' + str(p))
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
    # Authentic originals a retained review names never leave, whatever the manifest claims (identity, not path).
    for m, p, _, exists, *_ in plans:
        if exists:
            require_not_original(p, originals)
            _require_unused(p, m, consumed, users)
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
        # Reusable-input declarations can live anywhere under the indexed domain (outputs/ included), so they are
        # re-read (change-aware refresh) at each new directory and at least every 2 seconds; a member that became a
        # declared input is refused. Within one directory the window is the few milliseconds its unlinks take.
        import time
        library_dir, library_at = None, time.monotonic()
        for m, p, proofs, exists, basis_kind, digest in plans:
            prepared.require_lock(store, desktop_lock)
            if exists:
                checked_path(str(p), roots, gen)
                if p.parent in gen:
                    opened = output_archive.active_files()
                    generated_dir(p.parent, gen[p.parent], opened)
                require(str(p) not in opened and identity(p.lstat()) == expected(m), 'Artifact changed or opened before unlink')
                # An enrollment, event or theme manifest written after planning is re-read before this unlink.
                version = watch.execute('PRAGMA data_version').fetchone()[0]
                if live_state(store.root, _excluded(data), watched_plans) != live_sig or version != watched:
                    live_sig, watched = live_state(store.root, _excluded(data), watched_plans), version
                    live = live_publish(store.root)
                    require(not live, 'Cleanup holds while a first-try publish is live: ' + '; '.join(live))
                    with closing(store.connect()) as connection:
                        protected = theme_library_pins(store.root, connection)
                        if completed:  # reopened work since planning holds the rest (review, attempts, slots, events)
                            completed_job_proofs(connection, data, store.root, current_queue(store))
                    originals = review_originals(store.root)
                    manifests = declaration_manifests(store.root)
                    consumed, users = _consumption(store.root, completed, data)
                if data['revision'] in COHORTS:  # every copy's own cloud receipt, re-read immediately before its unlink
                    receipt(watch, m)
                if data['revision'] == OWN_DELIVERY_COHORT:
                    require(m['sha256'] not in open_library_obligations(watch), 'Celebrity library mirror still owed for: ' + str(p))
                require_config(data)   # every unlink: the exact adopted config this cohort was staged under
                if p.parent != library_dir or time.monotonic() - library_at > 2:
                    # Always from the original Index: declarations only accrue, so this sees every change since
                    # discovery across the whole domain, external roots included.
                    library_ids = reusable_inputs.identities(store.root, reusable_inputs.refresh(store.root, library_base, store=store))
                    library_dir, library_at = p.parent, time.monotonic()
                require((m['device'], m['inode']) not in library_ids, 'Reusable library input is not disposable: ' + str(p))
                require_not_protected(p, protected)
                require_not_original(p, originals)
                _require_unused(p, m, consumed, users)
                require(not is_declaration(p, manifests), 'Completion declaration manifest is not disposable: ' + str(p))
                if data['revision'] == OWN_DELIVERY_COHORT:
                    record_cloud_copy(watch, store.root, p, m, digest)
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
    watch.close()
    return {'revision': REVISION, 'status': 'completed', 'manifest': manifest,
            'files_removed_this_call': sum(x[3] for x in plans),
            'allocated_bytes_removed_this_call': sum(x[0]['allocated_bytes'] for x in plans if x[3]),
            'logical_bytes_removed_this_call': sum(x[0]['size'] for x in plans if x[3]),
            'journal': str(journal_path), 'quality_pass_claimed': False}

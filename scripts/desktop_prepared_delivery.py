"""Bounded desktop delivery using authenticated complete worker-gate snapshots.

No Store.decorate/state replacement and no accepted-flag override. Root prepares
policy acceptance; only desktop_delivery's locked LaunchAgent command calls run.
"""
import copy
import difflib
import fcntl
import hashlib
import json
import os
import shutil
import sqlite3
import subprocess
from contextlib import closing
from datetime import datetime, timezone
from pathlib import Path

import automation_policy
import delivery_schedule
import drive_delivery as dd
import desktop_delivery as desktop

REVISION = 'prepared-desktop-delivery-r1'
# These tables are immutable throughout delivery. Transfer/slot tables are not
# ignored: installed plan_file checks their effective receipts before each write.
STATIC_TABLES = ('decisions', 'events', 'automation_settings', 'reference_feedback', 'worker')
AUTH_TABLES = ('automation_reviews', 'drive_scopes', 'drive_chat_authorizations',
               'delivery_release_days', 'delivery_release_replans')
CONFIG_PATHS = {('automatic_upload_enabled',),
                ('desktop_delivery', 'immediate_exceptions'),
                ('desktop_delivery', 'bulk_correction_exceptions'),
                ('desktop_delivery', 'historical_logo_corrections')}


def require(condition, message):
    if not condition:
        raise ValueError(message)


def require_lock(store, handle):
    expected = store.root / 'data/state/desktop-delivery.lock'
    actual = os.fstat(handle.fileno()); target = expected.stat()
    require((actual.st_dev,actual.st_ino) == (target.st_dev,target.st_ino), 'Wrong desktop lock handle')
    fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)


def read(path):
    return json.loads(Path(path).read_text())


def pinned(descriptor):
    p = Path(descriptor['path'])
    require(p.is_absolute() and not p.is_symlink() and desktop.sha(p) == descriptor['sha256'],
            'Prepared evidence changed: ' + str(p))
    return p


def pin(path):
    return {'path': str(Path(path).resolve()), 'sha256': desktop.sha(path)}


def save_new(path, body):
    p = Path(path)
    fd = os.open(p, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, 'w') as f:
        json.dump(body, f, ensure_ascii=False, indent=2)
        f.write('\n'); f.flush(); os.fsync(f.fileno())
    fd = os.open(p.parent, os.O_RDONLY)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


def projection(c, tables):
    result = {}
    for table in tables:
        require(table in STATIC_TABLES + AUTH_TABLES, 'Unsupported projection')
        exists = c.execute('SELECT 1 FROM sqlite_master WHERE type=? AND name=?',
                           ('table', table)).fetchone()
        result[table] = (sorted([dict(r) for r in c.execute('SELECT * FROM ' + table)],
                               key=lambda row: json.dumps(row, sort_keys=True)) if exists else None)
    return result


def live_projection(store, tables):
    # sqlite's context manager commits but does not close; explicitly close here.
    with closing(store.connect()) as c:
        return projection(c, tables)


def check_config(manifest, root):
    transition = manifest['config_transition']
    before = read(pinned(transition['before']))
    active = read(pinned(transition['active']))
    expected = copy.deepcopy(before)
    require(transition['changes'], 'Explicit config transition required')
    seen = set()
    for change in transition['changes']:
        keys = tuple(change['keys'])
        require(keys in CONFIG_PATHS and keys not in seen, 'Config change exceeds allowed scope')
        seen.add(keys)
        obj = expected
        for key in keys[:-1]:
            obj = obj[key]
        require(obj.get(keys[-1]) == change['before'], 'Config prior value differs')
        if change.get('delete') is True:
            obj.pop(keys[-1], None)
        else:
            obj[keys[-1]] = change['after']
    require(expected == active, 'Unrelated config fields changed')
    require(desktop.sha(root / 'config/workflow.json') == transition['active']['sha256'],
            'Active config changed')
    require(active.get('automatic_upload_enabled') is True and
            active.get('desktop_delivery', {}).get('enabled') is True, 'Uploads not enabled')
    return active


class Guards:
    """Hash on first use and whenever filesystem identity/stat changes; never decode images."""
    def __init__(self, descriptors, absent_paths=()):
        self.absent_paths = absent_paths
        self.descriptors = descriptors
        self.seen = {}
    def check(self):
        for p in self.absent_paths:
            require(not Path(p).exists() and not Path(p).is_symlink(), 'Previously missing dependency appeared: '+str(p))
        for d in self.descriptors:
            p = Path(d['path'])
            st = p.stat()
            key = (st.st_dev, st.st_ino, st.st_size, st.st_mtime_ns, st.st_ctime_ns)
            if self.seen.get(str(p)) != key:
                pinned(d)
                self.seen[str(p)] = key


class ClosingConnection(sqlite3.Connection):
    def __exit__(self, *args):
        try:return super().__exit__(*args)
        finally:self.close()

class PreparedStore:
    """Preserve real inputs/DB; ensure installed with-connect calls close promptly."""
    def __init__(self, store):
        self.original=store;self.root=store.root;self.db=store.db
    def __getattr__(self,name):return getattr(self.original,name)
    def inputs(self):return self.original.inputs()
    def connect(self):
        c=sqlite3.connect(self.db,timeout=10,factory=ClosingConnection)
        c.row_factory=sqlite3.Row
        return c


def load(store, request):
    manifest_pin = request['manifest']
    manifest = read(pinned(manifest_pin))
    require(manifest['revision'] == REVISION, 'Wrong prepared revision')
    expiry = datetime.fromisoformat(manifest['expires_at'])
    require(expiry.tzinfo and datetime.now(timezone.utc) < expiry, 'Prepared authority expired')
    report = read(pinned(manifest['full_report']))
    require(report.get('read_only') is True and report.get('incomplete') is not True,
            'Incomplete final gate report')
    cfg = check_config(manifest, store.root)
    require('absent_paths' in manifest, 'Missing absent dependency inventory')
    for p in manifest['absent_paths']:
        rp=Path(p).resolve();require(rp.is_relative_to((store.root/'assets').resolve()) or rp.is_relative_to((store.root/'outputs').resolve()), 'Missing dependency outside asset namespaces')
    guards = Guards(manifest['guards'] + [manifest_pin, manifest['full_report']], manifest['absent_paths'])
    guards.check()
    # Report original config is explicitly transformed; immutable snapshot DB is
    # separately checked. Every other report guard must remain in live closure.
    bypath = {x['path']: x['sha256'] for x in manifest['guards']}
    dbpath = str(pinned(manifest['database_snapshot']))
    transition = manifest.get('code_transition')
    if transition:
        require(Path(transition['target']) == store.root / 'scripts/desktop_delivery.py', 'Only prepared dispatch code transition allowed')
        oldcode = pinned(transition['before']).read_text(); newcode = pinned(transition['after']).read_text()
        patchtext = ''.join(difflib.unified_diff(oldcode.splitlines(True),newcode.splitlines(True),fromfile='a/scripts/desktop_delivery.py',tofile='b/scripts/desktop_delivery.py'))
        require(pinned(transition['patch']).read_text() == patchtext, 'Dispatch patch replay differs')
        cr = read(pinned(transition['independent_review']))
        require(cr['status'] == 'passed' and cr['code_before'] == transition['before'] and cr['code_after'] == transition['after'] and cr['patch'] == transition['patch'], 'Dispatch transition not independently reviewed')
        require(desktop.sha(transition['target']) == transition['after']['sha256'], 'Installed dispatch differs')
    for g in report['guards']:
        if g['path'] == str(store.root / 'config/workflow.json'):
            require(g['sha256'] == manifest['config_transition']['before']['sha256'],
                    'Gate config differs from transition baseline')
        elif transition and g['path'] == transition['target']:
            require(g['sha256'] == transition['before']['sha256'] and bypath.get(g['path']) == transition['after']['sha256'], 'Dispatch guard transition differs')
        elif g['path'] == dbpath:
            require(g == manifest['database_snapshot'], 'Wrong gate DB snapshot')
        else:
            require(bypath.get(g['path']) == g['sha256'], 'Missing original gate guard')
    require(manifest.get('dependency_closure_review'), 'Independent source-dependency closure review required')
    closure_review = read(pinned(manifest['dependency_closure_review']))
    require(closure_review.get('status') == 'passed' and
            closure_review.get('guards_digest') == dd.digest(manifest['guards']) and
            closure_review.get('absent_paths_digest') == dd.digest(manifest['absent_paths']),
            'Source dependency closure not independently approved')
    rows = {x['job']: x for x in report['jobs']}
    jobs = {}
    plans = {}
    for item in manifest['jobs']:
        jid = item['job']; require(jid not in jobs and jid in rows, 'Duplicate/unknown full job')
        require(item['full_worker_job'] == rows[jid]['full_worker_job'], 'Unbound full worker job')
        j = read(pinned(item['full_worker_job']))
        require(j['id'] == jid and j['review_signature'] == rows[jid]['review_signature'] and
                j['review_context'] == rows[jid]['review_context'], 'Full snapshot identity differs')
        require('decision' in j and 'assets' in j and 'delivery_assets' in j and
                'pending_events' in j and not j.get('snapshot_only'), 'Filtered plan is not a full job')
        require(dd.qa_ready(j), 'Actual full snapshot gates not ready')
        jobs[jid] = j
        plans[jid] = item['plans']
        require(plans[jid], 'Empty prepared job')
        require(len({p['slot'] for p in plans[jid]}) == len(plans[jid]), 'Duplicate planned slot')
        actual_assets = {a['asset_id']: a for a in dd.delivery_files(j)}
        require(all(p['job'] == jid and p['asset_id'] in actual_assets and
                    p['sha256'] == actual_assets[p['asset_id']]['file']['sha256'] and
                    p['signature'] == j['review_signature'] for p in plans[jid]),
                'Plan not in complete authorized family')
    require(jobs, 'Empty bounded cohort')
    with closing(sqlite3.connect('file:' + dbpath + '?mode=ro', uri=True)) as c:
        c.row_factory = sqlite3.Row
        prior = projection(c, STATIC_TABLES)
    require(prior == live_projection(store, STATIC_TABLES), 'Decisions/events/settings differ from gate snapshot')
    from desktop_transfer_identity import validate_manifest_successors
    validate_manifest_successors(manifest)
    return manifest, cfg, jobs, plans, guards, prior


def prepare_acceptance(store, request, output, *, desktop_lock):
    """Root-only, called under desktop_transaction after reviewed config activation.

    Uses real full-job policy evaluation and scope authorization. No Drive writes.
    Root must pin the returned receipt in the one-shot request before launching.
    """
    require_lock(store, desktop_lock)
    store = PreparedStore(store)
    manifest, cfg, jobs, plans, guards, prior = load(store, request)
    require(not Path(output).exists(), 'Acceptance receipt exists')
    decisions = []
    with closing(store.connect()) as c:
        with c:
            c.execute('BEGIN IMMEDIATE')
            require(projection(c, STATIC_TABLES) == prior, 'Feedback changed before policy evaluation')
            for j in jobs.values():
                result = automation_policy.evaluate(c, cfg, j)
                require(result['accepted'], 'Real automation policy did not accept ' + j['id'])
                advisory = result['status'] == 'policy_accepted_advisory_visual_qa'
                basis = (cfg['desktop_delivery']['advisory_visual_qa']['authorization_basis']
                         if advisory else cfg['automation_policy']['authorization_basis'])
                dd.authorize_scope(c, j, 'policy_accepted_advisory_visual_qa' if advisory else 'policy_acceptance', basis)
                dd.enqueue(c, j)
                decisions.append({'job': j['id'], 'result': result})
    guards.check()
    require(live_projection(store, STATIC_TABLES) == prior, 'Feedback changed during root acceptance')
    result = {'revision': REVISION, 'manifest': request['manifest'], 'decisions': decisions,
              'projection': live_projection(store, STATIC_TABLES + AUTH_TABLES),
              'accepted_at': dd.stamp(), 'drive_writes': False}
    save_new(output, result)
    return pin(output)


def global_preflight(store, manifest):
    require(shutil.which('ffprobe'), 'ffprobe unavailable')
    require(subprocess.run(['pgrep', '-f', '/Google Drive.app/Contents/MacOS/Google Drive'],
                           capture_output=True).returncode == 0, 'Google Drive is not running')
    for name in ('folder-order-migration.json', 'facebook-month-migration.json'):
        p = store.root / 'data/state' / name
        require(not p.exists() or read(p).get('status') == 'completed', 'Folder migration unresolved')
    with closing(store.connect()) as c:
        unfinished = c.execute("SELECT id,status FROM desktop_transfers WHERE status IN ('reserved','needs_attention')").fetchall()
    if unfinished:
        raise ValueError('Unresolved desktop transfers require separately attended recovery: ' +
                         json.dumps([dict(r) for r in unfinished]))
    cfg = store.inputs()[1]
    from desktop_name_migration import run as name_run
    require(name_run(store, dry_run=True)['status'] in ('disabled','cloud_verified','no_changes'),
            'Name migration unresolved')
    desktop.config_paths(cfg)


def guard_authority(store, request, manifest, guards, acceptance):
    pinned(request['acceptance'])
    require(datetime.now(timezone.utc) < datetime.fromisoformat(manifest['expires_at']), 'Prepared run expired')
    guards.check(); check_config(manifest, store.root)
    require(live_projection(store, STATIC_TABLES + AUTH_TABLES) == acceptance['projection'],
            'Decision/event/acceptance/timing projection changed')


def plan_current(store, job, cfg, frozen_plans, *, complete=False):
    from campaign_file_holds import partition
    allowed, held = partition(store.root, cfg, job['id'], dd.delivery_files(job))
    byid = {a['asset_id']: a for a in allowed}
    dest = desktop.destination(job, cfg)
    result = []
    if complete:
        # One startup pass mirrors normal worker planning over the full allowed
        # family. Never silently add a newly changed slot to the approved cohort.
        for asset in allowed:
            candidate = desktop.plan_file(store,job,asset,dest)
            if candidate is not None:
                require(dd.source_cleared(store,asset), 'Current changed source-use evidence not cleared')
                candidate['persistent_file_exclusions'] = held
                result.append(candidate)
        require(sorted(result,key=lambda p:p['slot']) == sorted(frozen_plans,key=lambda p:p['slot']),
                'Complete live changed-file cohort differs from prepared plans')
        return result
    for frozen in frozen_plans:
        require(frozen['asset_id'] in byid, 'Prepared source now held')
        require(dd.source_cleared(store,byid[frozen['asset_id']]), 'Current exact source-use evidence not cleared')
        p = desktop.plan_file(store, job, byid[frozen['asset_id']], dest)
        require(p is not None, 'Prepared slot already changed; no replay')
        p['persistent_file_exclusions'] = held
        require(p == frozen, 'Live exact plan differs from reviewed plan')
        result.append(p)
    return result


def current_job_checks(store, j, cfg, workbook):
    require(desktop.uploads_enabled(cfg) and desktop.accepted(store, j), 'Current full-family acceptance missing')
    _, current_workbook = desktop.config_paths(cfg)
    require(current_workbook == workbook, 'Source workbook path or identity changed')
    from assignment_delivery_source import snapshot
    live = snapshot(workbook, cfg, [j])  # date-scoped exact-Quentin row (AGENTS r128), as every other delivery route
    require(j['date'] not in live['held_dates'], 'Live source date held: ' + str(live['held_dates'].get(j['date'])))
    require(desktop.source_matches(store, j, live['expected'].get(j['id'], {})), 'Live source changed')
    with closing(store.connect()) as c:
        require(delivery_schedule.eligibility(c, j, store.inputs()[0], cfg)['status'] == 'due', 'Timing window closed')
    require(desktop.bulk_correction_grant(j, cfg), 'Exact bounded bulk grant missing/expired')
    desktop.destination(j, cfg)


def completed_historical_preflight(store, cfg, policy, entry):
    """Authenticate an exact prior handoff without planning its old bytes again."""
    import historical_logo_corrections as historical
    from desktop_name_migration import require_current_identity_owner
    old = entry['old']
    with closing(store.connect()) as c:
        exists = c.execute("SELECT 1 FROM sqlite_master WHERE name='desktop_logo_supersessions'").fetchone()
        prior = c.execute('SELECT * FROM desktop_logo_supersessions WHERE remote_id=? AND old_sha256=?',
                          (old['remote_id'], old['sha256'])).fetchone() if exists else None
        if prior is None:
            return False  # Pending entries still take the unchanged actual old-byte plan.
        require(prior['new_sha256'] == entry['output']['sha256'], 'Historical completion has different new bytes')
        row = c.execute('SELECT * FROM desktop_transfers WHERE id=?', (prior['transfer_id'],)).fetchone()
        require(row and row['status'] in ('handed_to_drive', 'cloud_verified'), 'Historical completed receipt missing or unfinished')
        body = json.loads(row['body'])
        require(row['sha256'] == body.get('sha256') == entry['output']['sha256'] and body.get('phase') == 'handed', 'Historical completion was not handed')
        require(row['job'] == body.get('job') and row['slot'] == body.get('slot'), 'Historical completion row identity differs')
        require(all(body.get(k) == old[k] for k in ('job','slot','asset_id','remote_id','parent_id','destination','destination_name')),
                'Historical completed receipt target differs')
        marker = body.get('historical_logo_correction') or {}
        require(marker.get('entry') == entry and marker.get('manifest') == policy['manifest'],
                'Historical completion belongs to a different approved entry')
        require_current_identity_owner(c, row['id'], old['remote_id'])
        completed_id = row['id']
    # Reuse the actual target validator with the authentic completed receipt as
    # current target: account/root/chain/parent/file ID/new SHA and no newer owner.
    # The original entry and original receipt are never mutated or re-labelled.
    import delivered_bytes  # the completed output may be a removed delivered copy: proven from its Drive copy
    require(isinstance(entry.get('output'), dict) and isinstance(entry['output'].get('path'), str), 'Exact historical output required')
    try:
        delivered_bytes.verified(store.root, entry['output']['path'], entry['output'].get('sha256'))
    except delivered_bytes.Unavailable as exc:
        raise ValueError('Historical completion output missing or changed: ' + str(exc)) from exc
    output = (store.root / entry['output']['path']).resolve()
    require(body.get('source') == str(output), 'Historical completion source differs')
    current_entry = copy.deepcopy(entry)
    current_entry['old'] = {k: completed_id if k == 'transfer_id' else body[k] for k in old}
    historical.validate_target(store, cfg, current_entry)
    return True


def run(store, request, *, desktop_lock):
    # Same per-run authenticated scene-proof cache boundary as desktop.tick.
    from scene_proof_cache import proof_session
    with proof_session(dd.digest(store.inputs()[1])):
        return _run(store, request, desktop_lock=desktop_lock)


def _run(store, request, *, desktop_lock):
    """Called only by the desktop worker command while holding its existing lock."""
    global _ACTIVE
    require_lock(store, desktop_lock)
    store = PreparedStore(store)
    require(_ACTIVE is None, 'Nested prepared worker forbidden')
    manifest, cfg, jobs, plans, guards, prior = load(store, request)
    acceptance = read(pinned(request['acceptance']))
    require(acceptance['manifest'] == request['manifest'] and acceptance['revision'] == REVISION,
            'Acceptance receipt belongs to another prepared cohort')
    output = Path(request['result_path'])
    require(output.is_absolute() and not output.exists(), 'Fresh durable result path required')
    # Create a durable start record before any write; a crash never implies success.
    save_new(output.with_name(output.name + '.started'), {'manifest': request['manifest'], 'started': dd.stamp()})
    result = {'revision': REVISION, 'manifest': request['manifest'], 'status': 'running',
              'historical': None, 'transfers': [], 'cloud_verified': False}
    try:
        global_preflight(store, manifest)
        guard_authority(store, request, manifest, guards, acceptance)
        _, workbook = desktop.config_paths(cfg)
        # Check entire bounded normal cohort before historical or normal writes.
        for jid,j in jobs.items():
            current_job_checks(store,j,cfg,workbook)
            plan_current(store,j,cfg,plans[jid],complete=True)
        import historical_logo_corrections as historical
        policy, entries = historical.policy(store,cfg)
        require(policy and policy['manifest'] == manifest['historical']['manifest'] and
                len(entries) == manifest['historical']['count'] == 5, 'Historical exact-five scope differs')
        for e in entries:
            if not completed_historical_preflight(store,cfg,policy,e):
                historical.plan(store,cfg,policy,e)
        guard_authority(store,request,manifest,guards,acceptance)
        result['historical'] = historical.run(store,cfg,dry_run=False)
        require(len(result['historical']['entries']) == 5 and
                {x['remote_id'] for x in result['historical']['entries']} == {e['old']['remote_id'] for e in entries} and
                all(x['status'] in ('handed_to_drive','already_handed') for x in result['historical']['entries']),
                'Historical cohort incomplete; stop before normal writes')
        for jid,j in jobs.items():
            for frozen in plans[jid]:
                guard_authority(store,request,manifest,guards,acceptance)
                cfg = store.inputs()[1]
                current_job_checks(store,j,cfg,workbook)
                body = plan_current(store,j,cfg,[frozen])[0]
                dest = Path(body.get('rename_from') or body['destination'])
                require(desktop.drive_id(dest.parent) == body['parent_id'], 'Destination parent ID changed')
                if body['previous']:
                    st = dest.stat()
                    require(not dest.is_symlink() and desktop.drive_id(dest) == body['remote_id'] and
                            desktop.sha(dest) == body['previous']['sha256'], 'Destination changed before write')
                    require((st.st_dev,st.st_ino) == (dest.stat().st_dev,dest.stat().st_ino), 'Destination inode changed')
                require(desktop.sha(body['source']) == body['sha256'], 'Source changed before write')
                body['prepared_delivery'] = {'manifest':request['manifest'], 'acceptance':request['acceptance']}
                from desktop_transfer_identity import descriptor_for
                successor=descriptor_for(manifest,body)
                if successor is not None:body['transfer_successor']=successor
                _ACTIVE = {'store':store,'body':copy.deepcopy(body),'request':request,'manifest':manifest,
                           'guards':guards,'acceptance':acceptance,'job':j,'workbook':workbook}
                token = desktop.write_file(store,body)
                _ACTIVE = None
                result['transfers'].append({'job':jid,'slot':body['slot'],'sha256':body['sha256'],'parent_id':body['parent_id'],'remote_id':body.get('remote_id'),'transfer_id':token})
        result['status'] = 'handed_to_drive'
    except BaseException as exc:
        result['status'] = 'partial_or_blocked';result['error'] = str(exc)
        raise
    finally:
        _ACTIVE = None
        result['finished_at'] = dd.stamp()
        save_new(output,result)
    return result

# Set only by this module's locked worker run, never loaded from a caller flag.
_ACTIVE = None


def authorize_write(store, body):
    require(_ACTIVE is not None and _ACTIVE['store'] is store, 'No active prepared worker')
    expected = _ACTIVE['body']
    require(body == expected, 'Prepared write differs from live authenticated plan')
    recheck_before_write(store, body)


def check_authority(store, body):
    require(_ACTIVE is not None and _ACTIVE['store'] is store, 'No active prepared worker')
    require(all(body.get(k) == v for k,v in _ACTIVE['body'].items()), 'Prepared plan changed')
    guard_authority(store, _ACTIVE['request'], _ACTIVE['manifest'], _ACTIVE['guards'], _ACTIVE['acceptance'])
    current_job_checks(store, _ACTIVE['job'], store.inputs()[1], _ACTIVE['workbook'])
    asset=next(a for a in dd.delivery_files(_ACTIVE['job']) if a['asset_id']==body['asset_id'])
    require(dd.source_cleared(store,asset), 'Source-use evidence changed at write boundary')


def recheck_before_write(store, body):
    check_authority(store,body)
    p = Path(body.get('rename_from') if body.get('phase') in (None,'reserved','renaming') and body.get('rename_from') else body['destination'])
    require(desktop.drive_id(p.parent) == body['parent_id'], 'Prepared destination parent changed')
    if body['previous']:
        require(not p.is_symlink() and desktop.drive_id(p) == body['remote_id'] and
                desktop.sha(p) == body['previous']['sha256'], 'Prepared destination bytes/identity changed')
    else:
        # Once write_file has opened a new EXCL destination, identity belongs to
        # that descriptor; check_authority still protects policy/source/route.
        if body.get('phase') != 'writing':require(not p.exists(), 'New destination now exists')
    require(desktop.sha(body['source']) == body['sha256'], 'Prepared source changed')

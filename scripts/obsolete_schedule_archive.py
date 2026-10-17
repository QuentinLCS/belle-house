"""Reversible exact-folder archival, invoked only inside the desktop worker lock.

r1 archives under the fixed Superseded Schedule/2026-10-04 prefix. r2 (successor-bound) binds an
explicit archive base/date and a pinned replacement, the complete 35-slot ordinary family of the live
first-try enrollment: the folder moves only while every member is still the current cloud_verified slot
owner, passes the first-try current source/review authority recheck, and has exact DriveFS bytes and IDs.
Each member's transfer may pin the enrolled manifest or its verified r132 weekly subset/execution lineage.
"""
import fcntl
import json
import os
import re
import sqlite3
from contextlib import closing
from datetime import date, datetime, timezone
from pathlib import Path

REVISION = 'obsolete-schedule-folder-archive-r1'
SUCCESSOR_REVISION = 'obsolete-schedule-folder-archive-r2-successor'
SUCCESSOR_PROOF = 'successor-proof-r1'
R1_PREFIX = ('Superseded Schedule', '2026-10-04')


def save(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix('.tmp')
    with tmp.open('w') as f:
        json.dump(value, f, indent=2); f.write('\n'); f.flush(); os.fsync(f.fileno())
    tmp.replace(path)
    fd = os.open(path.parent, os.O_RDONLY)
    try: os.fsync(fd)
    finally: os.close(fd)


def relative(value):
    p = Path(value)
    if p.is_absolute() or not p.parts or any(x in ('.', '..') for x in p.parts):
        raise ValueError('Unsafe archive relative path')
    return p


def inventory(path, expected, id_reader, sha):
    actual = sorted(str(p.relative_to(path)) for p in path.rglob('*') if p.is_file())
    if any(p.is_symlink() for p in path.rglob('*')):
        raise ValueError('Archive source contains a symlink')
    names = [x['relative_path'] for x in expected]
    if len(names) != len(set(names)) or actual != sorted(names):
        raise ValueError('Archive exact file inventory changed')
    for x in expected:
        p = path / relative(x['relative_path'])
        if p.stat().st_size != x['bytes'] or id_reader(p) != x['id'] or sha(p) != x['sha256']:
            raise ValueError('Archive file identity or bytes changed: '+str(p))


def current_route_ids(routes, jobs, config):
    from folder_names import resolve_route
    current = {(resolve_route(routes,j,config) or {}).get('id') for j in jobs}
    # AGENTS r126 (and source-product-carousel-r1): a bound source-editorial or carousel leaf is never
    # obsolete while its job is current, although ordinary resolve_route never returns it.
    ids = {j['id'] for j in jobs}
    return current | {r.get('id') for r in routes.values()
                      if isinstance(r,dict) and r.get('level') in ('source_editorial','source_carousel') and r.get('job') in ids}


def deny_archived_target(root, target):
    for p in (Path(root)/'data/state/obsolete-schedule-archives').glob('*.json'):
        receipt = json.loads(p.read_text())
        for e in receipt.get('entries', {}).values():
            before = Path(e['before'])
            if Path(target) == before or Path(target).is_relative_to(before):
                raise ValueError('Archived obsolete schedule destination cannot be recreated')


def _readback(body):
    """Cloud readback metadata as verify_cloud accepts and stores it: wrapped ({'structuredContent': ...}) or not, as a
    dict or its repr, with title/name and parent_ids/parents aliases normalized."""
    import ast
    parse = lambda v: ast.literal_eval(v) if isinstance(v, str) else v
    try:
        metadata = parse(parse(body.get('cloud_readback') or {}).get('metadata') or {})
        m = parse(metadata.get('structuredContent', metadata)) or {}
    except (ValueError, SyntaxError, AttributeError):
        return {}
    if not isinstance(m, dict):
        return {}
    return {**m, 'title': m.get('title', m.get('name')), 'parent_ids': m.get('parent_ids', m.get('parents'))}


def strict_old_receipt(row, body, entry, f):
    """r2 history: an exact cloud_verified transfer of this old job/slot/bytes/ID into this folder,
    with its saved cloud readback. The old job is never required to be current."""
    meta = _readback(body)
    return (row['status'] == 'cloud_verified' and row['job'] == entry['job'] and row['slot'] == f['slot']
            and body.get('job') == entry['job'] and body.get('slot') == f['slot']
            and row['sha256'] == f['sha256'] and body.get('sha256') == f['sha256'] and body.get('remote_id') == f['id']
            and type(body.get('bytes')) is int and body['bytes'] == f['bytes']
            and meta.get('id') == f['id'] and meta.get('title') == Path(f['relative_path']).name
            and str(meta.get('size')) == str(f['bytes']) and entry['id'] in (meta.get('parent_ids') or []))


def verify_receipts(root, entry, before, pin_signature=False):
    db = Path(root)/'data/state/dashboard.sqlite3'
    with closing(sqlite3.connect(f'file:{db}?mode=ro', uri=True)) as c:
        c.row_factory = sqlite3.Row
        for f in entry['files']:
            ids = f.get('transfer_receipt_ids', [])
            if not ids or len(ids) != len(set(ids)):
                raise ValueError('Every archived file requires exact desktop receipt evidence')
            if pin_signature and not all(isinstance(f.get(k), str) and f[k] for k in ('slot', 'transfer_signature')):
                raise ValueError('Successor archive file requires its pinned slot and transfer signature')
            matched = False
            for rid in ids:
                row = c.execute('SELECT * FROM desktop_transfers WHERE id=?',(rid,)).fetchone()
                if not row:raise ValueError('Archive receipt absent')
                body = json.loads(row['body'])
                if body.get('destination') != str(before/relative(f['relative_path'])) or body.get('parent_id') != entry['id']:
                    raise ValueError('Archive receipt destination/parent mismatch')
                if pin_signature:
                    # r2: only an exact cloud_verified receipt with saved readback, carrying its pinned signature.
                    if strict_old_receipt(row, body, entry, f):
                        if row['signature'] != f['transfer_signature'] or body.get('signature') != row['signature']:
                            raise ValueError('Archive receipt signature changed')
                        matched = True
                elif row['status'] in ('handed_to_drive','cloud_verified') and row['sha256'] == f['sha256'] and body.get('sha256') == f['sha256'] and body.get('remote_id') == f['id']:
                    matched = True
            if not matched:raise ValueError('Archive file lacks completed exact ID/hash receipt'
                                            + (' with cloud readback' if pin_signature else ''))


def parent_chain(base, parent, reader):
    result=[];here=base
    for name in parent.relative_to(base).parts:
        here=here/name
        if here.is_symlink() or not here.is_dir():raise ValueError('Archive ancestor missing or unsafe')
        result.append({'name':name,'id':reader(here)})
    return result


def archive_prefix(m):
    """r1 keeps its historical fixed prefix; r2 binds an explicit single-name base and ISO date."""
    if m.get('revision') == REVISION:
        return R1_PREFIX
    base, day = m.get('archive_base'), m.get('archive_date')
    if (not isinstance(base, str) or not isinstance(day, str) or Path(base).name != base
            or base in ('', '.', '..', 'Facebook Posts') or not re.fullmatch(r'\d{4}-\d{2}-\d{2}', day)):
        raise ValueError('Successor archive requires explicit archive base and date')
    date.fromisoformat(day)
    return (base, day)


def require_desktop_lock(root):
    """A fresh descriptor must be unable to take the worker lock: the caller already holds it."""
    path = Path(root)/'data/state/desktop-delivery.lock'
    if not path.is_file():
        raise ValueError('Successor archive requires the held desktop lock')
    with path.open('a') as probe:
        try:
            fcntl.flock(probe, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            return
        fcntl.flock(probe, fcntl.LOCK_UN)
    raise ValueError('Successor archive requires the held desktop lock')


ENROLLMENT_PATH = 'data/state/first-try-delivery-pending.json'
# successor-proof-r1 supports only the normal ordinary replacement family: five photographs x seven formats.
FAMILY_MARKERS = ('scent_card_design', 'card_kind', 'card_design', 'notes_spec', 'photo_variant', 'video_format',
                  'cloud_derived_half_card', 'cloud_derived_ordinary', 'source_editorial', 'source_carousel', 'alias_of')


def ordinary_family_plans():
    """The two spellings of the one complete family: the studio source exports as `studio` or `detail`, never both."""
    from photo_set import FIFTH_ASSET_ROLES
    from photo_family_partial import PROFILES
    plans = []
    for studio in ('detail', 'studio'):
        roles = [studio if r == 'detail' else r for r in FIFTH_ASSET_ROLES]
        plans.append(frozenset(f'{r}:{p}' for r in roles for p in PROFILES))
    if any(len(p) != 35 for p in plans):
        raise ValueError('Ordinary replacement family constants changed')
    return plans


def successor_plan(m, entries):
    """Static validation of the pinned successor; returns it unchanged."""
    s = m.get('successor')
    if not isinstance(s, dict) or s.get('revision') != SUCCESSOR_PROOF or not isinstance(s.get('job'), str) or not s['job']:
        raise ValueError('Exact successor proof required')
    slots, members, leaf = s.get('required_slots'), s.get('members'), s.get('leaf')
    count = s.get('required_member_count')
    if (type(count) is not int or count != 35 or not isinstance(slots, list) or not isinstance(members, list)
            or len(slots) != count or len(set(slots)) != count or len(members) != count
            or sorted(x.get('slot') for x in members) != sorted(slots)):
        raise ValueError('Successor required slot plan/member count mismatch')
    if frozenset(slots) not in ordinary_family_plans():
        raise ValueError('Successor must be the complete five-photograph x seven-format ordinary family')
    e = s.get('enrollment')
    if not isinstance(e, dict) or set(e) != {'path', 'sha256'} or e['path'] != ENROLLMENT_PATH or not isinstance(e['sha256'], str):
        raise ValueError('Successor enrollment must be the live first-try enrollment')
    names = [x.get('destination_name') for x in members]
    if len(set(names)) != count or any(not isinstance(n, str) or Path(n).name != n or n in ('.', '..') for n in names):
        raise ValueError('Successor destination names must be unique safe leaf names')
    for x in members:
        if not all(isinstance(x.get(k), str) and x[k] for k in ('transfer_id', 'transfer_signature', 'remote_id', 'sha256')) or not isinstance(x.get('bytes'), int):
            raise ValueError('Successor member requires exact transfer, ID, hash and bytes')
    if not isinstance(leaf, dict) or not leaf.get('id') or len(leaf.get('chain') or []) != 5 or leaf['chain'][-1].get('id') != leaf['id']:
        raise ValueError('Successor leaf requires complete pinned ancestry')
    rel = relative(leaf.get('relative_path', ''))
    if rel.parts[0] != 'Facebook Posts' or len(rel.parts) != 5 or [n['name'] for n in leaf['chain']] != list(rel.parts):
        raise ValueError('Successor leaf must be an exact posting-day leaf')
    old_ids = {e['id'] for e in entries} | {f['id'] for e in entries for f in e['files']}
    if leaf['id'] in old_ids or {x['remote_id'] for x in members} & old_ids or s['job'] in {e.get('job') for e in entries}:
        raise ValueError('Successor overlaps archived scope')
    for e in entries:
        old = relative(e['source_relative_path'])
        if rel == old or rel.is_relative_to(old) or old.is_relative_to(rel):
            raise ValueError('Successor leaf overlaps archived folder')
    return s


def live_enrollment(root, s):
    """The actual root enrollment file (never a copy elsewhere), unlinked and byte-pinned."""
    from desktop_delivery import sha
    root = Path(root)
    path = root/ENROLLMENT_PATH
    if (any(p.is_symlink() for p in [path, *path.parents] if p.is_relative_to(root))
            or not path.is_file() or path.resolve() != root.resolve()/ENROLLMENT_PATH or sha(path) != s['enrollment']['sha256']):
        raise ValueError('Pinned successor enrollment is not the exact live first-try enrollment')
    return json.loads(path.read_text())


def transfer_manifest_lineage(store, s, marker_manifest, week, full_rows):
    """The manifest a successor transfer was published through, bounded to the live enrollment. Either the enrolled
    full manifest itself, or an r132 weekly subset of it (workflow-finished), or a release-week execution manifest
    of such a subset, or (r125 calendar_horizon, the rollback route) a day subset or a day wake's execution manifest.
    Lineage is re-derived from the pinned bytes with weekly_delivery_events.verify_subset: exact
    live enrollment SHA, current full-manifest pin, the successor's week, identical header, and every member
    exactly a current enrolled row. Returns the transfer manifest rows; never accepts an attestation."""
    import first_try_delivery as ftd
    if marker_manifest == s['manifest']:
        return full_rows
    import delivery_events
    import weekly_delivery_events as weekly
    ident = delivery_events.enrollment(store.root)
    if (ident is None or ident['sha256'] != s['enrollment']['sha256'] or ident['manifest']['sha256'] != s['manifest']['sha256']
            or ftd.pin(store.root, ident['manifest']) != ftd.pin(store.root, s['manifest'])):
        raise ValueError('Successor transfer manifest lineage is not the live enrollment')
    body = json.loads(ftd.pin(store.root, marker_manifest).read_text())
    lineage = body.get('derived_from')
    if not isinstance(lineage, dict):
        raise ValueError('Successor transfer manifest is not derived from the live enrollment')
    event = {'enrollment_sha256': ident['sha256'], 'manifest': ident['manifest'], 'week_start': week}
    if set(lineage) == {'enrollment_sha256', 'manifest', 'week_start'}:
        subset = body  # workflow-finished weekly subset: the transfer pins the subset itself
        event['subset'] = marker_manifest
    elif set(lineage) == {'enrollment_sha256', 'manifest', 'week_start', 'subset', 'execution_date'}:
        # release-week execution manifest: bound to its exact pinned subset and an execution date in that release.
        event['subset'] = lineage['subset']
        subset = json.loads(ftd.pin(store.root, lineage['subset']).read_text())
        day = date.fromisoformat(lineage['execution_date'])
        start = date.fromisoformat(week)
        if ({k: v for k, v in lineage.items() if k not in ('subset', 'execution_date')} != subset.get('derived_from')
                or {k: v for k, v in body.items() if k not in ('exports', 'derived_from')}
                != {k: v for k, v in subset.items() if k not in ('exports', 'derived_from')}
                or not (start.toordinal() - 7 <= day.toordinal() <= start.toordinal() + 6)
                or not body.get('exports') or any(r not in subset['exports'] for r in body['exports'])):
            raise ValueError('Successor execution manifest differs from its pinned weekly subset')
    elif set(lineage) in ({'enrollment_sha256', 'manifest', 'posting_date'},
                          {'enrollment_sha256', 'manifest', 'posting_date', 'subset'}):
        # r125 calendar_horizon (the r132 rollback route): a workflow-finished day subset, or a day wake's execution
        # manifest of one, for a posting date inside the successor's week; verified like the weekly lineage.
        day = date.fromisoformat(lineage['posting_date'])
        start = date.fromisoformat(week)
        if not start.toordinal() <= day.toordinal() <= start.toordinal() + 6:
            raise ValueError('Successor day manifest is outside the successor week')
        event = {'enrollment_sha256': ident['sha256'], 'manifest': ident['manifest'], 'posting_date': lineage['posting_date'],
                 'subset': lineage.get('subset', marker_manifest)}
        if 'subset' in lineage:
            subset = json.loads(ftd.pin(store.root, lineage['subset']).read_text())
            if ({k: v for k, v in lineage.items() if k != 'subset'} != subset.get('derived_from')
                    or {k: v for k, v in body.items() if k not in ('exports', 'derived_from')}
                    != {k: v for k, v in subset.items() if k not in ('exports', 'derived_from')}
                    or not body.get('exports') or any(r not in subset['exports'] for r in body['exports'])):
                raise ValueError('Successor day execution manifest differs from its pinned day subset')
    else:
        raise ValueError('Successor transfer manifest is not derived from the live enrollment')
    try:
        (delivery_events if 'posting_date' in event else weekly).verify_subset(store, event)
    except (ValueError, KeyError, TypeError) as exc:
        raise ValueError('Successor transfer manifest lineage invalid: '+str(exc)) from exc
    rows = body['exports']
    for r in rows:
        if r.get('job') == s['job'] and full_rows.get(r.get('slot')) != r:
            raise ValueError('Successor transfer manifest member is not the exact current enrolled member: '+str(r.get('slot')))
    return {r['slot']: r for r in rows if r.get('job') == s['job']}


SCOPED_READ = 'successor-scoped-schedule-read-r1'


def folder_posting_day(rel, job):
    """ISO posting date of an exact posting-day leaf path: its day folder, its approved Facebook Posts
    hierarchy (folder_names) and its job ID prefix must all agree, or the scope is refused."""
    from folder_names import folder_names
    parts = relative(rel).parts
    found = re.fullmatch(r'\d{2} - [A-Za-z]+ (\d{2})-(\d{2})-(\d{4})', parts[3]) if len(parts) == 5 else None
    try:
        day = date(int(found[3]), int(found[2]), int(found[1])) if found else None
    except ValueError:
        day = None
    if (day is None or list(parts[:4]) != folder_names(day)
            or not isinstance(job, str) or not job.startswith(day.isoformat()+'-')):
        raise ValueError('Archive scope posting day differs from its folder hierarchy or job: '+str(rel))
    return day.isoformat()


def successor_schedule_scope(m, queue_jobs):
    """r2 schedule scope: the queued successor's posting day and every archived folder's posting day."""
    s = m.get('successor') if isinstance(m.get('successor'), dict) else {}
    hits = [j for j in queue_jobs if j.get('id') == s.get('job')]
    if len(hits) != 1:
        raise ValueError('Successor job missing/ambiguous in the current queue')
    queued = hits[0]
    day = folder_posting_day((s.get('leaf') or {}).get('relative_path', ''), s.get('job'))
    if queued.get('date') != day:
        raise ValueError('Queued successor posting date differs from its leaf scope')
    entries = m.get('entries') or []
    return queued, {day} | {folder_posting_day(e.get('source_relative_path', ''), e.get('job')) for e in entries}


def scoped_successor_schedule(source, config, m, queue_jobs):
    """AGENTS r128: the live production read, never the unscoped legacy parser. Same explicit semantics as the
    delivery and production gates: posting-date scope, required Quentin, Simon and real-footage exclusions."""
    from read_schedule import read_schedule
    queued, dates = successor_schedule_scope(m, queue_jobs)
    live = read_schedule(source, config, posting_dates=set(dates), excluded_graphic_tasks={'Simon'},
                         required_graphic_task='Quentin', excluded_production_modes={'real_original_footage'})
    if (live.get('source_sha256') != m.get('source_sha256') or live.get('posting_dates') != sorted(dates)
            or (live.get('required_graphic_task') or {}).get('value') != 'Quentin'
            or live.get('excluded_graphic_tasks') != ['Simon'] or live.get('excluded_production_modes') != ['real_original_footage']
            or not live.get('delivery_header_projection') or any(j.get('date') not in dates for j in live.get('jobs', []))):
        raise ValueError('Successor scoped schedule read is stale or mismatched')
    hits = [j for j in live['jobs'] if j.get('id') == queued['id']]
    keys = ('id', 'date', 'slot', 'source_row', 'brief_revision')
    if len(hits) != 1 or any(hits[0].get(k) != queued.get(k) for k in keys):
        raise ValueError('Successor is not the current Quentin-assigned scoped source row')
    live['successor_schedule_scope'] = {'revision': SCOPED_READ, 'posting_dates': sorted(dates),
        'required_graphic_task': 'Quentin', 'excluded_graphic_tasks': ['Simon'],
        'excluded_production_modes': ['real_original_footage'], 'live_jobs': len(live['jobs']),
        'skipped_assignments': len(live.get('skipped_assignments', [])),
        'skipped_production_modes': len(live.get('skipped_production_modes', []))}
    return live


def verify_successor(store, base, s, jobs, routes, config, desktop):
    """Live successor proof: live enrollment/manifest pins, current source/review authority of every member
    through the first-try delivery recheck, slot owners, cloud receipts and DriveFS bytes."""
    import first_try_delivery as ftd
    from folder_names import resolve_route
    root = store.root
    enrollment = live_enrollment(root, s)
    if enrollment.get('revision') != 'first-try-delivery-enrollment-r1' or enrollment.get('manifest') != s.get('manifest'):
        raise ValueError('Successor enrollment is stale')
    manifest = ftd.pin(root, s['manifest'])
    if ftd.pending_manifest(root) != manifest:
        raise ValueError('Successor enrollment is stale')
    exports = json.loads(manifest.read_text()).get('exports', [])
    mine = [x for x in exports if x.get('job') == s['job']]
    by_slot = {x['slot']: x for x in mine}
    if len(by_slot) != len(mine) or sorted(by_slot) != sorted(s['required_slots']):
        raise ValueError('Successor manifest slot plan changed')
    for x in s['members']:
        e = by_slot[x['slot']]
        role, profile = x['slot'].split(':')
        if e.get('sha256') != x['sha256'] or e.get('bytes') != x['bytes']:
            raise ValueError('Successor manifest member bytes changed')
        # The studio photograph exports as public `detail` with source_photo_role `studio` (first_try_delivery.asset);
        # an absent source role keeps its historical meaning. Any other source role is refused.
        source_role = e.get('source_photo_role', 'studio' if role == 'detail' else role)
        if (e.get('role') != role or e.get('export_profile') != profile or source_role != ('studio' if role == 'detail' else role)
                or any(k in e or k in (e.get('asset') or {}) for k in FAMILY_MARKERS) or not e.get('generation_binding')):
            raise ValueError('Successor member is not an ordinary photograph format: '+x['slot'])
    hits = [j for j in jobs if j.get('id') == s['job']]
    if not hits or any((resolve_route(routes, j, config) or {}).get('id') != s['leaf']['id'] for j in hits):
        raise ValueError('Successor job/leaf is not current')
    # Current source row, assignment, effective production and review: the same authority every delivery uses.
    current, _ = ftd.current_job(store, s['job'])
    if (current.get('route') or {}).get('id') != s['leaf']['id']:
        raise ValueError('Successor job/leaf is not current')
    from delivery_schedule import week_start
    week = week_start(date.fromisoformat(current['date'])).isoformat()
    lineages = {}
    leaf = base/relative(s['leaf']['relative_path'])
    deny_archived_target(root, leaf)
    here = base
    for node in s['leaf']['chain']:
        here = here/node['name']
        if here.is_symlink() or not here.is_dir() or desktop.drive_id(here) != node['id']:
            raise ValueError('Successor leaf ancestry changed')
    db = Path(root)/'data/state/dashboard.sqlite3'
    with closing(sqlite3.connect(f'file:{db}?mode=ro', uri=True)) as c:
        c.row_factory = sqlite3.Row
        owned = {r['slot']: r['transfer_id'] for r in c.execute('SELECT slot,transfer_id FROM desktop_slots WHERE job=?', (s['job'],))}
        if sorted(owned) != sorted(s['required_slots']):
            raise ValueError('Successor current slot set differs from the required plan')
        for x in s['members']:
            if owned[x['slot']] != x['transfer_id']:
                raise ValueError('Successor slot owner changed: '+x['slot'])
            row = c.execute('SELECT * FROM desktop_transfers WHERE id=?', (x['transfer_id'],)).fetchone()
            if not row or row['status'] != 'cloud_verified' or row['job'] != s['job'] or row['slot'] != x['slot'] or row['sha256'] != x['sha256'] or row['signature'] != x['transfer_signature']:
                raise ValueError('Successor transfer is not the exact cloud_verified member: '+x['slot'])
            body = json.loads(row['body'])
            meta = _readback(body)
            if (body.get('remote_id') != x['remote_id'] or body.get('sha256') != x['sha256'] or body.get('bytes') != x['bytes']
                    or body.get('parent_id') != s['leaf']['id'] or body.get('destination') != str(leaf/x['destination_name'])
                    or meta.get('id') != x['remote_id'] or meta.get('title') != x['destination_name']
                    or str(meta.get('size')) != str(x['bytes']) or s['leaf']['id'] not in (meta.get('parent_ids') or [])):
                raise ValueError('Successor receipt/cloud readback mismatch: '+x['slot'])
            marker = body.get('first_try_delivery') or {}
            if marker.get('revision') != ftd.REVISION or not isinstance(marker.get('manifest'), dict):
                raise ValueError('Successor transfer is not the enrolled ordinary first-try member: '+x['slot'])
            key = json.dumps(marker['manifest'], sort_keys=True)
            if key not in lineages:
                try:
                    lineages[key] = transfer_manifest_lineage(store, s, marker['manifest'], week, by_slot)
                except (ValueError, OSError, KeyError, TypeError) as exc:
                    raise ValueError('Successor transfer is not the enrolled ordinary first-try member: '+x['slot']+': '+str(exc)) from exc
            if (lineages[key].get(x['slot']) != by_slot[x['slot']]
                    or body.get('job') != s['job'] or body.get('slot') != x['slot'] or body.get('signature') != row['signature']
                    or body.get('asset_id') != by_slot[x['slot']].get('asset_id') or any(k in body for k in FAMILY_MARKERS)):
                raise ValueError('Successor transfer is not the enrolled ordinary first-try member: '+x['slot'])
            # Exact plan authority: manifest membership, live row/route review signature, destination,
            # source export bytes and the source-bound contract/request/master chain. Never a bypass.
            ftd.recheck_before_write(store, body, check_release=False)
            if body['signature'] != current['review_signature']:
                raise ValueError('Successor review signature changed: '+x['slot'])
    present = sorted(p.name for p in leaf.iterdir())
    if any(p.is_symlink() or not p.is_file() for p in leaf.iterdir()) or present != sorted(x['destination_name'] for x in s['members']):
        raise ValueError('Successor leaf inventory differs from pinned members')
    for x in s['members']:
        p = leaf/x['destination_name']
        if p.stat().st_size != x['bytes'] or desktop.drive_id(p) != x['remote_id'] or desktop.sha(p) != x['sha256']:
            raise ValueError('Successor DriveFS file identity or bytes changed: '+x['destination_name'])
    return {'job': s['job'], 'leaf_id': s['leaf']['id'], 'members': len(s['members']), 'checked_at': datetime.now(timezone.utc).isoformat()}


def run(store, cfg, dry_run=False):
    import desktop_delivery as desktop
    from historical_logo_corrections import read
    from folder_names import resolve_route
    from read_schedule import read_schedule, expand_multi_perfume_jobs
    from migrate_folder_order import exclusive_rename
    policy = cfg.get('desktop_delivery', {}).get('obsolete_schedule_archive', {})
    if policy.get('enabled') is not True:
        return {'status':'disabled'}
    expiry = datetime.fromisoformat(policy.get('expires_at', ''))
    if expiry.tzinfo is None or not policy.get('id') or not policy.get('basis'):
        raise ValueError('Explicit bounded archive authorization required')
    if datetime.now(timezone.utc) >= expiry:
        return {'status':'expired'}
    if not desktop.uploads_enabled(cfg):
        raise ValueError('Archive requires desktop upload switches')
    m = read(store.root, policy.get('manifest'))
    base, source = desktop.config_paths(cfg)
    successor = m.get('revision') == SUCCESSOR_REVISION
    if (m.get('revision') not in (REVISION, SUCCESSOR_REVISION) or m.get('source_file_id') != cfg['source_file_id']
        or m.get('source_sha256') != desktop.sha(source)
        or m.get('account_root') != cfg['desktop_delivery']['account_root']
        or m.get('delivery_root') != str(base)):
        raise ValueError('Archive source/account binding changed')
    for name, key in [('data/queue.json','queue_sha256'),('data/state/folder-routes.json','routes_sha256')]:
        if desktop.sha(store.root/name) != m.get(key):
            raise ValueError('Archive current queue/routes changed')
    routes = json.loads((store.root/'data/state/folder-routes.json').read_text())['routes']
    config = {**cfg,'folder_routes':routes}
    if successor:
        # r2 only: the r128 scoped live read over the successor's and every archived folder's posting day.
        # The whole expanded queue still protects every current route on every date.
        queue = expand_multi_perfume_jobs(json.loads((store.root/'data/queue.json').read_text()), config)
        live = scoped_successor_schedule(source, config, m, queue['jobs'])
    else:
        live = read_schedule(source, config)
        queue = expand_multi_perfume_jobs(json.loads((store.root/'data/queue.json').read_text()), config)
    jobs = live['jobs']+queue['jobs']
    current = current_route_ids(routes, jobs, config)
    entries = m.get('entries', [])
    if not entries or len({e['id'] for e in entries}) != len(entries):
        raise ValueError('Unique exact archive folder scope required')
    prefix = archive_prefix(m)
    proof = None
    if successor:
        if not dry_run:
            require_desktop_lock(store.root)
        current_jobs = {j.get('id') for j in jobs}
        if any(not isinstance(e.get('job'), str) or e['job'] in current_jobs for e in entries):
            raise ValueError('Archived old job is still current')
        succ = successor_plan(m, entries)
        def prove():
            return verify_successor(store, base, succ, jobs, routes, config, desktop)
        proof = prove()
    journal = store.root/'data/state/obsolete-schedule-archives'/f"{policy['manifest']['sha256']}.json"
    receipt = json.loads(journal.read_text()) if journal.exists() else {'revision':m['revision'],'manifest':policy['manifest'],'entries':{}}
    if receipt.get('manifest') != policy['manifest'] or receipt.get('revision') != m['revision']:raise ValueError('Archive journal manifest mismatch')
    known_ancestors={x['relative_path']:x['id'] for x in m.get('existing_archive_ancestors',[])}
    created_ancestors=receipt.setdefault('created_archive_ancestors',{})
    def validate_archive_parents(parent):
        here=base
        for name in parent.relative_to(base).parts:
            here=here/name
            if not here.exists():break
            key=str(here.relative_to(base))
            if here.is_symlink() or not here.is_dir():raise ValueError('Unsafe archive ancestor')
            if key in known_ancestors:
                if desktop.drive_id(here)!=known_ancestors[key]:raise ValueError('Pinned archive ancestor identity changed')
            elif key in created_ancestors:
                observed=created_ancestors[key]
                if [here.stat().st_dev,here.stat().st_ino] != observed['dev_inode']:raise ValueError('Created archive ancestor identity changed')
                if observed.get('id') and desktop.drive_id(here)!=observed['id']:raise ValueError('Created archive Drive identity changed')
            else:raise ValueError('Unpinned existing archive ancestor')
    plans=[]
    for e in entries:
        if e['id'] in current or any(n.get('id') in current for n in e.get('source_chain',[])):
            raise ValueError('Current queue/live route cannot be archived')
        before = base / relative(e['source_relative_path'])
        after = base / relative(e['archive_relative_path'])
        if (relative(e['archive_relative_path']).parts[:2] != prefix
            or not after.is_relative_to(base.joinpath(*prefix))
            or after.relative_to(base.joinpath(*prefix)) != relative(e['source_relative_path'])
            or len(relative(e['source_relative_path']).parts) != 5
            or relative(e['source_relative_path']).parts[0] != 'Facebook Posts'
            or len(e.get('source_chain',[])) != 5):
            raise ValueError('Archive must preserve hierarchy outside active posting days')
        for p in (before,after):
            if not p.resolve().is_relative_to(base.resolve()) or any(x.is_symlink() for x in [p,*p.parents] if x.is_relative_to(base)):
                raise ValueError('Archive path escapes account or traverses symlink')
        validate_archive_parents(after.parent)
        prior = receipt['entries'].get(e['id'])
        if before.exists() and after.exists():
            raise ValueError('Both archive and original paths exist; reconcile manually')
        recovered = not before.exists() and after.exists() and prior and prior.get('status') in ('moving','completed')
        if prior and (prior.get('before') != str(before) or prior.get('after') != str(after) or prior.get('folder_id') != e['id'] or prior.get('file_inventory') != e['files'] or prior.get('original_chain') != e['source_chain']):raise ValueError('Archive journal does not match exact plan')
        if recovered and parent_chain(base,after.parent,desktop.drive_id) != prior.get('archive_parent_chain'):raise ValueError('Archive recovery ancestry changed')
        verify_receipts(store.root,e,before,pin_signature=successor)
        location = after if recovered else before
        if not location.is_dir() or desktop.drive_id(location)!=e['id']:
            raise ValueError('Archive folder missing or identity changed')
        if not recovered:
            here=base
            if not e.get('source_chain') or e['source_chain'][-1]['id']!=e['id']:
                raise ValueError('Complete original folder ancestry required')
            for node in e['source_chain']:
                if Path(node['name']).name!=node['name']:raise ValueError('Unsafe ancestry name')
                here=here/node['name']
                if desktop.drive_id(here)!=node['id']:raise ValueError('Original folder ancestry changed')
            if here!=before or before.name!=e['name'] or desktop.drive_id(before.parent)!=e['parent_id']:
                raise ValueError('Archive source parent/name mismatch')
        inventory(location,e['files'],desktop.drive_id,desktop.sha)
        plans.append((e,before,after,recovered))
    if dry_run:return {'status':'dry_run','folders':len(plans),'files':sum(len(e['files']) for e,_,_,_ in plans),**({'successor':proof,'schedule_scope':live['successor_schedule_scope']} if successor else {})}
    for e,before,after,recovered in plans:
        if recovered:
            receipt['entries'][e['id']]['status']='completed';save(journal,receipt);continue
        # Recheck source authority and complete bytes after planning, immediately before each move.
        if desktop.sha(source)!=m['source_sha256'] or desktop.sha(store.root/'data/queue.json')!=m['queue_sha256'] or desktop.sha(store.root/'data/state/folder-routes.json')!=m['routes_sha256']:
            raise ValueError('Archive authority changed during execution')
        if desktop.drive_id(before)!=e['id'] or desktop.drive_id(before.parent)!=e['parent_id']:
            raise ValueError('Archive folder changed before move')
        inventory(before,e['files'],desktop.drive_id,desktop.sha)
        mkdir_cfg=json.loads((store.root/'config/workflow.json').read_text())
        if mkdir_cfg!=cfg or not desktop.uploads_enabled(mkdir_cfg) or datetime.now(timezone.utc)>=expiry:raise ValueError('Archive authorization changed before directory creation')
        if successor:prove()
        here=base
        for name in after.parent.relative_to(base).parts:
            here=here/name
            if not here.exists():
                mkdir_cfg=json.loads((store.root/'config/workflow.json').read_text())
                if mkdir_cfg!=cfg or not desktop.uploads_enabled(mkdir_cfg) or datetime.now(timezone.utc)>=expiry:raise ValueError('Archive authorization changed before directory creation')
                here.mkdir()
                created_ancestors[str(here.relative_to(base))]={'dev_inode':[here.stat().st_dev,here.stat().st_ino]}
                save(journal,receipt)
        validate_archive_parents(after.parent)
        archive_parents=parent_chain(base,after.parent,desktop.drive_id)
        if after.parent.stat().st_dev != before.stat().st_dev:raise ValueError('Archive move must remain on same filesystem')
        receipt['entries'][e['id']]={'status':'moving','before':str(before),'after':str(after),'folder_id':e['id'],'original_parent_id':e['parent_id'],'original_chain':e['source_chain'],'file_inventory':e['files'],'archive_parent_chain':archive_parents,'started_at':datetime.now(timezone.utc).isoformat()}
        if successor:receipt['entries'][e['id']].update(job=e['job'],successor_proof=prove())
        save(journal,receipt)
        fresh=json.loads((store.root/'config/workflow.json').read_text())
        if fresh != cfg or not desktop.uploads_enabled(fresh) or datetime.now(timezone.utc)>=expiry:raise ValueError('Archive authorization changed before move')
        actual_base,actual_source=desktop.config_paths(fresh)
        if actual_base!=base or desktop.sha(actual_source)!=m['source_sha256']:raise ValueError('Archive source/root changed before move')
        if parent_chain(base,before,desktop.drive_id)!=e['source_chain'] or parent_chain(base,after.parent,desktop.drive_id)!=archive_parents:raise ValueError('Archive ancestry changed before move')
        if desktop.sha(store.root/'data/queue.json')!=m['queue_sha256'] or desktop.sha(store.root/'data/state/folder-routes.json')!=m['routes_sha256']:raise ValueError('Archive membership changed before move')
        inventory(before,e['files'],desktop.drive_id,desktop.sha)
        validate_archive_parents(after.parent)
        final_cfg=json.loads((store.root/'config/workflow.json').read_text())
        if final_cfg!=cfg or not desktop.uploads_enabled(final_cfg) or datetime.now(timezone.utc)>=expiry:raise ValueError('Archive authorization changed at move boundary')
        if desktop.sha(source)!=m['source_sha256'] or desktop.sha(store.root/'data/queue.json')!=m['queue_sha256'] or desktop.sha(store.root/'data/state/folder-routes.json')!=m['routes_sha256']:raise ValueError('Archive authority changed at move boundary')
        if successor:
            try:prove()
            except (ValueError,OSError,KeyError,TypeError) as exc:raise ValueError('Successor proof changed at move boundary: '+str(exc)) from exc
        exclusive_rename(before,after)
        for directory in (before.parent,after.parent):
            fd=os.open(directory,os.O_RDONLY)
            try:os.fsync(fd)
            finally:os.close(fd)
        if desktop.drive_id(after)!=e['id']:raise ValueError('Moved folder identity changed')
        inventory(after,e['files'],desktop.drive_id,desktop.sha)
        receipt['entries'][e['id']].update(status='completed',completed_at=datetime.now(timezone.utc).isoformat(),archive_parent_id_pending_cloud_verification=True)
        save(journal,receipt)
    return {'status':'completed','folders':len(plans),'receipt':str(journal),'cloud_verification':'pending separate parent/name readback','history':'All historical transfer rows and file bytes preserved'}

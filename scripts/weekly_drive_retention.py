"""Calendar retention and locked connector handoff; never recursively unlink Drive files."""
import argparse
import hashlib
import json
import os
import re
import sys
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

from folder_names import folder_names

ROOT = Path(__file__).resolve().parents[1]
POSTS_ID = '1tpknknlT_OKJ8E4RlufRzhCRbBBVcjrx'
ROOT_ID = '1WLJzQRwxq2w7FCY8HsXDjRIMOriXJVCY'
LINK_ID = 'link_6ab806675a8c8191be91b6baf6bfa899'
MIME = 'application/vnd.google-apps.folder'
STATE = 'data/state/weekly-drive-retention.json'


def policy(cfg):
    p = cfg.get('desktop_delivery', {}).get('weekly_retention', {})
    if p.get('enabled') is not True:
        return None
    if (p.get('revision') != 'completed-weeks-r1' or p.get('mode') != 'permanent_delete'
            or 'expires_at' in p or p.get('timezone') != 'Asia/Ho_Chi_Minh' or not p.get('authorization_basis')):
        raise ValueError('Invalid completed-week retention policy')
    return p


def monday(cfg, at=None):
    now = at or datetime.now(timezone.utc)
    if now.tzinfo is None:
        raise ValueError('Timezone-aware retention clock required')
    today = now.astimezone(ZoneInfo(policy(cfg)['timezone'])).date()
    return today - timedelta(days=today.weekday())


def week_start(name):
    if not re.fullmatch(r'\d{2}-\d{2}-\d{4} to \d{2}-\d{2}-\d{4}', name):
        raise ValueError('Noncanonical week name')
    start, end = [datetime.strptime(x, '%d-%m-%Y').date() for x in name.split(' to ')]
    if start.weekday() != 0 or end != start + timedelta(days=6) or folder_names(start)[2] != name:
        raise ValueError('Expected full Monday-Sunday week')
    return start


def deny_job(cfg, job, at=None):
    if policy(cfg) and date.fromisoformat(job['date']) < monday(cfg, at):
        raise ValueError('Completed week is retired by retention policy; no new production or delivery')


def deny_path(cfg, path, at=None):
    if not policy(cfg):
        return
    root = Path(cfg['desktop_delivery']['delivery_root'])
    try:
        parts = Path(path).absolute().relative_to(root.absolute()).parts
    except ValueError:
        return  # Reusable libraries have separate existing destination guards.
    if len(parts) >= 3 and parts[0] == 'Facebook Posts':
        start = week_start(parts[2])
        if parts[1] != folder_names(start)[1]:
            raise ValueError('Campaign month/week differs')
        if start < monday(cfg, at):
            raise ValueError('Completed week destination retired by retention policy')


def scan(cfg, id_reader=None, at=None):
    if not policy(cfg):
        return {'status': 'disabled', 'candidates': [], 'ignored': []}
    import desktop_delivery as desktop
    id_reader = id_reader or desktop.drive_id
    root = Path(cfg['desktop_delivery']['delivery_root'])
    account = Path(cfg['desktop_delivery']['account_root'])
    if account.name != 'GoogleDrive-quentin.lechasles@gmail.com' or not root.resolve().is_relative_to(account.resolve()):
        raise ValueError('Wrong personal Drive account')
    posts = root / 'Facebook Posts'
    if root.is_symlink() or posts.is_symlink() or not posts.is_dir() or id_reader(root) != ROOT_ID or id_reader(posts) != POSTS_ID:
        raise ValueError('Wrong delivery root or Facebook Posts identity')
    known = {}
    for chain in cfg['desktop_delivery'].get('verified_chains', {}).values():
        for i in (1, 2):
            key = tuple(x['name'] for x in chain[:i+1])
            if key in known and known[key] != chain[i]['id']:
                raise ValueError('Conflicting registered folder IDs')
            known[key] = chain[i]['id']
    candidates, ignored = [], []
    seen = {ROOT_ID, POSTS_ID}
    for month in sorted(posts.iterdir()):
        if month.is_symlink() or not month.is_dir():
            ignored.append({'name': month.name, 'reason': 'not_regular_month_folder'}); continue
        if not re.fullmatch(r'\d{4}-\d{2} - [A-Za-z]+ \d{4}', month.name):
            ignored.append({'name': month.name, 'reason': 'noncanonical_month'}); continue
        mid = id_reader(month)
        if mid in seen or (('Facebook Posts', month.name) in known and known[('Facebook Posts', month.name)] != mid):
            raise ValueError('Month identity changed or duplicated')
        seen.add(mid)
        for week in sorted(month.iterdir()):
            if week.is_symlink() or not week.is_dir():
                ignored.append({'name': week.name, 'reason': 'not_regular_week_folder'}); continue
            try:
                start = week_start(week.name)
                if folder_names(start)[1] != month.name:
                    raise ValueError('Week is outside Monday month')
            except ValueError as exc:
                ignored.append({'name': week.name, 'reason': str(exc)}); continue
            if start >= monday(cfg, at):
                continue
            wid = id_reader(week)
            key = ('Facebook Posts', month.name, week.name)
            if wid in seen or (key in known and known[key] != wid):
                raise ValueError('Week identity changed or duplicated')
            seen.add(wid)
            candidates.append({'id': wid, 'name': week.name, 'path': str(week),
                               'month_id': mid, 'month_name': month.name,
                               'week_start': start.isoformat(), 'registered': key in known})
    return {'status': 'pending' if candidates else 'nothing_due', 'week_cutoff': monday(cfg, at).isoformat(),
            'candidates': candidates, 'ignored': ignored}


def metadata(value):
    if value.get('isError'):
        raise ValueError('Connector metadata error')
    return value.get('structuredContent', value)


def validate_metadata(cfg, entry, records, at=None, eligibility=None):
    if not policy(cfg) or week_start(entry['name']) >= monday(cfg, at):
        raise ValueError('Week is not eligible')
    if folder_names(week_start(entry['name']))[1] != entry['month_name']:
        raise ValueError('Wrong Monday month')
    expected = [(ROOT_ID, Path(cfg['desktop_delivery']['delivery_root']).name, None),
                (POSTS_ID, 'Facebook Posts', ROOT_ID),
                (entry['month_id'], entry['month_name'], POSTS_ID),
                (entry['id'], entry['name'], entry['month_id'])]
    if len(records) != 4 or len({x[0] for x in expected}) != 4:
        raise ValueError('Four distinct folder identities required')
    for raw, (fid, name, parent) in zip(records, expected):
        m = metadata(raw)
        if (m.get('id') != fid or m.get('name', m.get('title')) != name
                or m.get('mimeType', m.get('mime_type')) != MIME or m.get('trashed') is True
                or (parent and m.get('parents', m.get('parent_ids')) != [parent])):
            raise ValueError('Fresh Drive ancestry metadata differs')
    last = metadata(records[-1])
    if eligibility is not None:
        matches = eligible_ids(entry, eligibility)
        if entry['id'] not in matches:
            raise ValueError('Weekly folder is not owned and active in fresh Drive search')
    elif last.get('ownedByMe') is not True or last.get('capabilities', {}).get('canDelete') is not True:
        raise ValueError('Owned deletable weekly folder required')


def eligible_ids(entry, evidence):
    expected = {'link_id': LINK_ID, 'item_type': 'folder', 'topn': 100,
                'special_filter_query_str': "'me' in owners and trashed = false and '" + entry['month_id'] + "' in parents"}
    if evidence.get('request') != expected:
        raise ValueError('Exact owner/active/parent search required')
    body = metadata(evidence['response'])
    results = body.get('results')
    if (not isinstance(results, list) or len(results) >= 100
            or any(body.get(k) for k in ('next_page_token','nextPageToken','incompleteSearch','truncated','partial'))):
        raise ValueError('Complete ownership search required')
    return {r['id'] for r in results if r.get('mime_type', r.get('mimeType')) == MIME
            and r.get('parent_ids', r.get('parents')) == [entry['month_id']]}


def save(path, body):
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix('.tmp')
    with tmp.open('w') as f:
        os.fchmod(f.fileno(), 0o600)
        f.write(json.dumps(body, indent=2) + '\n');f.flush();os.fsync(f.fileno())
    tmp.replace(path)
    fd = os.open(path.parent, os.O_RDONLY)
    try:os.fsync(fd)
    finally:os.close(fd)


RESOLVED = ('delete_acknowledged_and_absent', 'excluded_not_owned_or_inactive')

# AGENTS r141: one-off route for the week of 19 October 2026 only. Quentin deleted 12-10-2026 to 18-10-2026
# by hand and answered "done"; the connector session was unavailable. It records his attestation and the
# mount's absence, never a remote or permanent deletion, and reuses the 16 October connector exclusion of
# the September week without a fresh ownership claim.
MANUAL_STATUS = 'completed_by_user_attestation'
MANUAL_REVISION = 'manual-user-attestation-20261019-r2'
RECEIPTS = 'data/state/weekly-drive-retention'
MANUAL = {
    'week_cutoff': '2026-10-19',
    'attestation': {'quote': 'done', 'reported_at': '2026-10-19T03:51:22.869000+00:00',
                    'message_item_id': 'turn-item:message:e873b52d-8a7a-4730-b856-236374ba017b',
                    'timestamp_source': 'T3 Code user-message item updatedAt, read by root',
                    'channel': 'T3 Code conversation with root', 'recorded_by': 'root',
                    'cryptographic_proof': False},
    'pre_scan': (RECEIPTS + '/2026-10-19T03-43-34.197515+00-00.json',
                 'c403a3317f370dfd479b509b2594fde3950831028e1acb1ff6c12277b165d25f'),
    'exclusion': (RECEIPTS + '/2026-10-16T02-03-29.739774+00-00.json',
                  '560ad7660b73910e7b06a36cc9f80ce1bca5be82918a51b16e8903b320c82250'),
    'removed': ('1unrMaQoJ26K9b24gA2E7jSUrHaWAoCB-', '12-10-2026 to 18-10-2026'),
    'excluded': ('1_ccrDZMGrX9WMr6xYZoERF1enjnXO8EM', '21-09-2026 to 27-09-2026'),
}
UNVERIFIED_REMOTE = {'connector_delete_acknowledged': False, 'exact_id_metadata_404': False,
                     'parent_listing_readback': False, 'permanent_deletion_verified': False,
                     'trash_state': 'unverified', 'ownership_verified': False, 'deleted_by': 'unverified'}


def _pinned(root, rel, sha):
    raw = (root / rel).read_bytes()
    if hashlib.sha256(raw).hexdigest() != sha:
        raise ValueError('Pinned retention receipt changed: ' + rel)
    return json.loads(raw)


def _pin(key):
    return dict(zip(('receipt', 'sha256'), MANUAL[key]))


def manual_check(root, cfg, at=None, id_reader=None):
    """Re-prove the r141 scope from the pinned receipts and a fresh mount scan; trusts no saved report."""
    if monday(cfg, at).isoformat() != MANUAL['week_cutoff']:
        raise ValueError('Manual retention confirmation covers only the week of ' + MANUAL['week_cutoff']
                         + '; run the Codex Desktop retention session')
    if pending_receipts(root):
        raise ValueError('Reconcile interrupted weekly deletions in the Codex Desktop retention session first')
    pre, prior = _pinned(root, *MANUAL['pre_scan']), _pinned(root, *MANUAL['exclusion'])
    (rid, rname), (xid, xname) = MANUAL['removed'], MANUAL['excluded']
    by_id = {c['id']: c for c in pre.get('candidates', [])}
    if (pre.get('status') != 'pending' or pre.get('week_cutoff') != MANUAL['week_cutoff'] or pre.get('entries') != {}
            or pre.get('unresolved_previous') != [] or len(pre.get('candidates', [])) != 2 or set(by_id) != {rid, xid}
            or by_id[rid]['name'] != rname or by_id[xid]['name'] != xname):
        raise ValueError('Pre-cleanup scan differs from the manual confirmation scope')
    record = prior.get('entries', {}).get(xid, {})
    if (prior.get('status') != 'completed' or record.get('status') != 'excluded_not_owned_or_inactive'
            or record.get('entry') != by_id[xid]):
        raise ValueError('Prior connector exclusion differs from the pre-cleanup candidate')
    fresh = scan(cfg, id_reader=id_reader, at=at)
    if fresh['candidates'] != [record['entry']]:
        raise ValueError('Weekly folders now due for retention: ' + ', '.join(c['name'] for c in fresh['candidates'])
                         + '; run the Codex Desktop retention session')
    import desktop_delivery as desktop
    removed, posts = by_id[rid], Path(cfg['desktop_delivery']['delivery_root']) / 'Facebook Posts'
    week = Path(removed['path']); month = week.parent
    if (month.parent != posts or month.name != removed['month_name'] or week.name != rname or os.path.lexists(week)
            or month.is_symlink() or not month.is_dir() or (id_reader or desktop.drive_id)(month) != removed['month_id']):
        raise ValueError('Removed week must stay absent beneath its unchanged month folder on the mount')
    return removed, record, fresh, datetime.fromisoformat(pre['started_at'])


def _manual_order(pre_started, observed, now):
    attested = datetime.fromisoformat(MANUAL['attestation']['reported_at'])
    if observed.tzinfo is None or not pre_started < attested <= observed <= now:
        raise ValueError('The attestation must follow the pre-cleanup scan and precede the observation, '
                         'which cannot be in the future')


def _manual_body(removed, record, ignored, observed_at):
    """The one record r141 allows; require_preflight rebuilds it and compares it whole."""
    return {'status': MANUAL_STATUS, 'revision': MANUAL_REVISION, 'basis': 'AGENTS r141',
            'week_cutoff': MANUAL['week_cutoff'], 'started_at': observed_at, 'completed_at': observed_at,
            'receipt': RECEIPTS + '/' + observed_at.replace(':', '-') + '.json',
            'candidates': [record['entry']], 'ignored': ignored, 'unresolved_previous': [],
            'entries': {record['entry']['id']: {**record, 'fresh_ownership_claim': False, 'reused_from': _pin('exclusion')},
                        removed['id']: {'status': 'user_reported_deleted_absent_on_mount', 'entry': removed}},
            'manual_confirmation': {
                'user_attestation': dict(MANUAL['attestation']),
                'pre_cleanup_scan': _pin('pre_scan'),
                'local_observation': {'removed_path_absent_on_mount': True, 'removed_path': removed['path'],
                                      'month_folder_present_same_id': True, 'month_id': removed['month_id'],
                                      'observed_at': observed_at},
                'remote_verification': dict(UNVERIFIED_REMOTE)}}


def manual_validate(root, cfg, report, at=None, id_reader=None):
    """require_preflight's r141 branch: fresh scope proof, then the exact record and its immutable receipt."""
    removed, record, _, pre_started = manual_check(root, cfg, at, id_reader)
    try:
        observed_at = report['completed_at']
        _manual_order(pre_started, datetime.fromisoformat(observed_at), at or datetime.now(timezone.utc))
    except (KeyError, TypeError, ValueError) as exc:
        raise ValueError('Manual retention record has no valid completion time: ' + str(exc))
    ignored = report.get('ignored')
    if not isinstance(ignored, list) or report != _manual_body(removed, record, ignored, observed_at):
        raise ValueError('Manual retention record differs from its pinned r141 scope')
    receipt = root / report['receipt']
    if (receipt.is_symlink() or not receipt.is_file() or receipt.parent.resolve() != (root / RECEIPTS).resolve()
            or receipt.read_bytes() != (root / STATE).read_bytes()):
        raise ValueError('Manual retention record differs from its immutable receipt')


def record_manual(root, user_quote, reported_at, message_item, at=None, id_reader=None):
    """Root records the r141 attestation once, under the desktop lock; writes nothing when any check fails."""
    import state_patch
    root = Path(root)
    with state_patch.desktop_transaction(root, wait_seconds=1):
        cfg = json.loads((root / 'config/workflow.json').read_text())
        if not policy(cfg):
            raise ValueError('Retention policy disabled')
        now = at or datetime.now(timezone.utc)
        pinned = MANUAL['attestation']
        try:
            same_time = datetime.fromisoformat(reported_at) == datetime.fromisoformat(pinned['reported_at'])
        except (TypeError, ValueError):
            same_time = False
        if user_quote != pinned['quote'] or message_item != pinned['message_item_id'] or not same_time:
            raise ValueError('Exact pinned user attestation (quote, message item, time) required')
        state = root / STATE
        if not state.is_file() or hashlib.sha256(state.read_bytes()).hexdigest() != MANUAL['exclusion'][1]:
            raise ValueError('Current retention state is not the pinned prior report; nothing recorded')
        removed, record, fresh, pre_started = manual_check(root, cfg, now, id_reader)
        _manual_order(pre_started, now, now)
        body = _manual_body(removed, record, fresh['ignored'], now.isoformat())
        receipt = root / body['receipt']
        if receipt.exists():
            raise ValueError('Receipt already exists')
        save(receipt, body); save(state, body)
        return {'status': MANUAL_STATUS, 'receipt': str(receipt), 'remote_verification': UNVERIFIED_REMOTE}


def require_preflight(root, cfg, at=None, id_reader=None):
    """AGENTS r139: this week's completed session still covers every due weekly folder. Only the personal
    account's Codex Desktop connector can prove ownership or delete, so a run need not repeat the session
    itself; any newly due week, or an interrupted deletion, sends it back to that session."""
    if not policy(cfg):
        return
    path = root / STATE
    report = json.loads(path.read_text()) if path.exists() else {}
    now = at or datetime.now(timezone.utc)
    try:
        completed = datetime.fromisoformat(report['completed_at'])
    except (KeyError, ValueError, TypeError):
        completed = None
    if report.get('status') == MANUAL_STATUS:
        manual_validate(root, cfg, report, at, id_reader)  # AGENTS r141 one-off; next Monday holds for the session
        return
    if 'manual_confirmation' in report or report.get('revision') == MANUAL_REVISION:
        raise ValueError('Manual retention record differs from its pinned r141 scope')
    if (report.get('status') != 'completed' or report.get('week_cutoff') != monday(cfg, at).isoformat()
            or completed is None or completed > now):
        raise ValueError('Run the weekly retention session (Codex Desktop connector) for this week before beginning this workflow')
    if pending_receipts(root):
        raise ValueError('Reconcile interrupted weekly deletions in the Codex Desktop retention session first')
    entries = report.get('entries') or {}
    fresh = scan(cfg, id_reader=id_reader, at=at)
    uncovered = [c['name'] for c in fresh['candidates']
                 if entries.get(c['id'], {}).get('status') not in RESOLVED or entries[c['id']].get('entry') != c]
    if uncovered:
        raise ValueError('Weekly folders now due for retention: ' + ', '.join(uncovered) + '; run the Codex Desktop retention session')


def pending_receipts(root):
    pending = []
    for path in sorted((root / 'data/state/weekly-drive-retention').glob('*.json')):
        prior = json.loads(path.read_text())
        for fid, record in prior.get('entries', {}).items():
            if record.get('status') == 'delete_planned':
                pending.append({'receipt': str(path), 'id': fid, 'entry': record['entry']})
    return pending


def reconcile_pending(root, pending, command):
    match = next(x for x in pending if x['id'] == command['id'] and x['receipt'] == command['receipt'])
    entry = match['entry']
    if command.get('metadata_file_id') != entry['id']:
        raise ValueError('Wrong exact-ID recovery request')
    reply = command['metadata_response']
    if reply.get('isError') and re.search(r'\b404\b', json.dumps(reply)):
        check_absence(entry, command)
        path = Path(match['receipt']); body = json.loads(path.read_text())
        body['entries'][entry['id']].update(status='absent_after_interruption', recovery=command)
        save(path, body)
        pending.remove(match)
        return {'id': entry['id'], 'outcome': 'absent_after_interruption'}
    if reply.get('isError') is not False:
        raise ValueError('Recovery requires exact-ID 404 absence or successful live metadata; ambiguous/inaccessible errors stay held')
    m = metadata(reply)
    if (m.get('id') != entry['id']
            or m.get('name', m.get('title')) != entry['name']
            or m.get('mimeType', m.get('mime_type')) != MIME
            or m.get('trashed') is not False
            or m.get('parents', m.get('parent_ids')) != [entry['month_id']]):
        raise ValueError('Live metadata does not match recorded folder identity/parent/MIME or folder is trashed')
    eligibility = command.get('eligibility')
    if eligibility is not None:
        if entry['id'] not in eligible_ids(entry, eligibility):
            raise ValueError('Folder not owned/active in recovery ownership search')
    elif m.get('ownedByMe') is not True:
        raise ValueError('Owned folder required for still-present recovery')
    path = Path(match['receipt']); body = json.loads(path.read_text())
    body['entries'][entry['id']].update(status='recovered_still_present', recovery=command)
    save(path, body)
    pending.remove(match)
    return {'id': entry['id'], 'outcome': 'recovered_still_present'}


def check_absence(entry, command):
    listing = metadata(command['parent_listing']); files = listing.get('files')
    if (not isinstance(files, list) or command.get('parent_id') != entry['month_id']
            or command.get('top_k', 0) <= len(files)
            or any(listing.get(k) for k in ('next_page_token','nextPageToken','incompleteSearch','truncated','partial'))
            or any(f.get('id') == entry['id'] for f in files)):
        raise ValueError('Parent readback incomplete or deleted ID still present')


def session(root=ROOT):
    """Hold worker lock while the orchestrator performs the authenticated connector calls."""
    import state_patch
    with state_patch.desktop_transaction(root, wait_seconds=1):
        # macOS canonical TTY input truncates long JSON lines; keep exact connector receipts.
        previous = None
        if sys.stdin.isatty():
            import termios
            previous = termios.tcgetattr(sys.stdin.fileno())
            active = list(previous);active[3] &= ~(termios.ICANON | termios.ECHO)
            termios.tcsetattr(sys.stdin.fileno(), termios.TCSANOW, active)
        try:
            _session_locked(root)
        finally:
            if previous is not None:
                termios.tcsetattr(sys.stdin.fileno(), termios.TCSANOW, previous)


def _session_locked(root):
    cfg_path = root / 'config/workflow.json'
    cfg = json.loads(cfg_path.read_text())
    report = scan(cfg)
    if report['status'] == 'disabled':
        print(json.dumps(report), flush=True); return
    report['started_at'] = datetime.now(timezone.utc).isoformat()
    report['entries'] = {}
    report['unresolved_previous'] = pending_receipts(root)
    print(json.dumps(report), flush=True)
    path = root / STATE
    # Preserve immutable per-session receipts, including interrupted requests.
    receipt = root / 'data/state/weekly-drive-retention' / (report['started_at'].replace(':', '-') + '.json')
    save(receipt, report)
    for line in sys.stdin:
        try:
            command = json.loads(line)
            current = json.loads(cfg_path.read_text())
            if policy(current) != policy(cfg):
                raise ValueError('Retention authorization changed; stop')
            action = command['action']
            if action == 'reconcile':
                result = reconcile_pending(root, report['unresolved_previous'], command)
                if result['outcome'] == 'absent_after_interruption':
                    report['candidates'] = [e for e in report['candidates'] if e['id'] != result['id']]
                save(receipt, report)
                print(json.dumps({'status': result['outcome'], 'id': result['id']}), flush=True)
                continue
            if action == 'finish':
                if report['unresolved_previous']:
                    raise ValueError('Reconcile interrupted exact-ID deletions before finishing')
                pending = [e for e in report['candidates'] if report['entries'].get(e['id'], {}).get('status') not in ('delete_acknowledged_and_absent', 'excluded_not_owned_or_inactive')]
                if pending:
                    raise ValueError('Pending weekly deletions remain')
                report.update(status='completed', completed_at=datetime.now(timezone.utc).isoformat())
                save(receipt, report); save(path, report)
                print(json.dumps({'status': 'completed', 'deleted_count': sum(e['status'] == 'delete_acknowledged_and_absent' for e in report['entries'].values()), 'receipt': str(receipt)}), flush=True)
                return
            entry = next(e for e in report['candidates'] if e['id'] == command['id'])
            if action == 'authorize':
                if any(p['id'] == entry['id'] for p in report['unresolved_previous']):
                    raise ValueError('Interrupted deletion unresolved; do not resend DELETE')
                # Re-read actual mount identities after the connector metadata calls.
                fresh = scan(current)
                if entry not in fresh['candidates']:
                    raise ValueError('Mounted candidate changed')
                validate_metadata(current, entry, command['metadata'], eligibility=command['eligibility'])
                if entry['id'] in report['entries']:
                    raise ValueError('Already authorized in this session; reconcile before retry')
                report['entries'][entry['id']] = {'status': 'delete_planned', 'entry': entry, 'metadata': command['metadata'], 'eligibility': command['eligibility'], 'planned_at': datetime.now(timezone.utc).isoformat()}
                save(receipt, report)
                print(json.dumps({'status': 'authorized', 'tool': 'google_drive_delete_file', 'arguments': {'link_id': LINK_ID, 'url': 'https://drive.google.com/file/d/' + entry['id'] + '/view'}}), flush=True)
            elif action == 'exclude':
                if entry['id'] in report['entries'] or entry['id'] in eligible_ids(entry, command['eligibility']):
                    raise ValueError('Cannot exclude an authorized or owned active folder')
                report['entries'][entry['id']] = {'status': 'excluded_not_owned_or_inactive', 'entry': entry, 'eligibility': command['eligibility']}
                save(receipt, report)
                print(json.dumps({'status': 'excluded_not_owned_or_inactive', 'id': entry['id']}), flush=True)
            elif action == 'record':
                previous = report['entries'].get(entry['id'], {})
                if previous.get('status') != 'delete_planned':
                    raise ValueError('No exact planned deletion')
                response = command['delete_response']
                if response.get('isError') is not False:
                    raise ValueError('Successful delete acknowledgement required')
                check_absence(entry, command)
                previous.update(status='delete_acknowledged_and_absent', delete_response=response, parent_listing=command['parent_listing'], recorded_at=datetime.now(timezone.utc).isoformat())
                save(receipt, report)
                print(json.dumps({'status': previous['status'], 'id': entry['id']}), flush=True)
            else:
                raise ValueError('Unknown retention action')
        except (ValueError, KeyError, TypeError, StopIteration, OSError) as exc:
            print(json.dumps({'status': 'held', 'reason': str(exc)}), flush=True)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('command', choices=['scan', 'session', 'manual-confirm'])
    parser.add_argument('--user-quote', help='manual-confirm only (AGENTS r141)')
    parser.add_argument('--reported-at', help='manual-confirm only: ISO time of the user attestation')
    parser.add_argument('--message-item', help='manual-confirm only: T3 Code message item of the attestation')
    args = parser.parse_args()
    if args.command == 'session':
        session()
    elif args.command == 'manual-confirm':
        print(json.dumps(record_manual(ROOT, args.user_quote, args.reported_at, args.message_item), indent=2))
    else:
        print(json.dumps(scan(json.loads((ROOT / 'config/workflow.json').read_text())), indent=2))

"""Close a fully delivered first-try enrollment (AGENTS r125/r132: "Update/retire enrollment after remote reconciliation").

check (read-only): every member of the enrolled manifest is the current owner of its exact (job, slot) with the same
bytes and status cloud_verified; no manifest job has a reserved/needs_attention transfer; no weekly event is armed and
every armed r125 day event is migrated (weekly_delivery_events._day_migrated). Prints a proof with members_sha256.

retire (root, takes the desktop lock): re-runs check, requires the same members_sha256 root reviewed, writes an
immutable tombstone with the exact enrollment bytes under data/state/first-try-enrollment-retirements/, then unlinks
data/state/first-try-delivery-pending.json. The pinned manifest itself is never touched. Rollback: write the
tombstone's enrollment_text back to the enrollment path. Nothing is published, regenerated or uploaded.
"""
import argparse
import fcntl
import hashlib
import json
import os
import sys
from contextlib import closing
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from completed_artifact_cleanup import live_publish, require  # noqa: E402

REVISION = 'first-try-enrollment-retirement-r1'
ENROLLMENT = 'data/state/first-try-delivery-pending.json'
TOMBSTONES = 'data/state/first-try-enrollment-retirements'


def _sha(data):
    return hashlib.sha256(data).hexdigest()


def check(store):
    import first_try_delivery as first
    root = Path(store.root)
    path = root / ENROLLMENT
    require(path.is_file() and not path.is_symlink(), 'No first-try enrollment to retire')
    text = path.read_bytes()
    enrollment = json.loads(text)
    require(enrollment.get('revision') == 'first-try-delivery-enrollment-r1', 'Invalid first-try enrollment')
    manifest_path = first.pin(root, enrollment['manifest'])
    manifest = json.loads(manifest_path.read_text())
    exports = manifest.get('exports')
    require(isinstance(exports, list) and exports, 'Enrolled manifest has no exports')
    keys = [(e['job'], e['slot']) for e in exports]
    require(len(set(keys)) == len(keys), 'Duplicate manifest slot')
    members, undelivered = [], []
    with closing(store.connect()) as c:
        for e in exports:
            row = c.execute('SELECT t.* FROM desktop_slots s JOIN desktop_transfers t ON t.id=s.transfer_id '
                            'WHERE s.job=? AND s.slot=?', (e['job'], e['slot'])).fetchone()
            if row is None or row['status'] != 'cloud_verified' or row['sha256'] != e['sha256'] or row['job'] != e['job']:
                undelivered.append({'job': e['job'], 'slot': e['slot'], 'sha256': e['sha256'],
                                    'current': None if row is None else {'id': row['id'], 'status': row['status'], 'sha256': row['sha256']}})
                continue
            members.append([e['job'], e['slot'], e['sha256'], row['id']])
        for job in sorted({k[0] for k in keys}):
            require(not c.execute("SELECT 1 FROM desktop_transfers WHERE job=? AND status IN ('reserved','needs_attention')",
                                  (job,)).fetchone(), 'Unresolved transfer for ' + job)
    events = [r for r in live_publish(root) if not r.startswith('first-try enrollment is live')]
    members.sort()
    return {'revision': REVISION, 'enrollment': {'path': ENROLLMENT, 'sha256': _sha(text)},
            'enrollment_text': text.decode(), 'manifest': enrollment['manifest'], 'members': len(exports),
            'exactly_delivered': len(members), 'undelivered': undelivered, 'active_events': events,
            'members_sha256': _sha(json.dumps(members, separators=(',', ':')).encode()),
            'retirable': not undelivered and not events, 'quality_pass_claimed': False,
            'checked_at': datetime.now(timezone.utc).isoformat()}


def retire(store, lock, members_sha256):
    from desktop_prepared_delivery import require_lock
    require_lock(store, lock)
    proof = check(store)
    require(proof['retirable'], 'Enrollment is not fully delivered or an event is active')
    require(proof['members_sha256'] == members_sha256, 'Delivered membership differs from the reviewed proof')
    root = Path(store.root)
    tomb = root / TOMBSTONES / (proof['enrollment']['sha256'][:16] + '.json')
    tomb.parent.mkdir(parents=True, exist_ok=True)
    if tomb.exists():
        # Resume an interrupted retirement only when the tombstone is complete and names this exact enrollment.
        try:
            prior = json.loads(tomb.read_text())
        except ValueError:
            prior = {}
        require(prior.get('revision') == REVISION and prior.get('enrollment') == proof['enrollment']
                and prior.get('enrollment_text') == proof['enrollment_text']
                and prior.get('members_sha256') == members_sha256 and prior.get('retirable') is True,
                'An existing retirement tombstone does not match this enrollment; review it before retiring')
    else:
        fd = os.open(tomb, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        with os.fdopen(fd, 'w') as f:
            f.write(json.dumps({**proof, 'retired_at': datetime.now(timezone.utc).isoformat()}, indent=1, sort_keys=True) + '\n')
            f.flush()
            os.fsync(f.fileno())
    path = root / ENROLLMENT
    require(_sha(path.read_bytes()) == proof['enrollment']['sha256'], 'Enrollment changed before retirement')
    path.unlink()
    for d in (tomb.parent, path.parent):
        dfd = os.open(d, os.O_RDONLY)
        try:
            os.fsync(dfd)
        finally:
            os.close(dfd)
    return {'status': 'retired', 'tombstone': str(tomb.relative_to(root)), 'members': proof['members'],
            'members_sha256': proof['members_sha256'], 'manifest': proof['manifest']}


def main(argv=None):
    from dashboard import Store
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('command', choices=['check', 'retire'])
    ap.add_argument('--members-sha256', help='retire: the members_sha256 of the reviewed check')
    a = ap.parse_args(argv)
    store = Store()
    if a.command == 'check':
        result = check(store)
        result.pop('enrollment_text')
    else:
        require(a.members_sha256, '--members-sha256 required')
        with (Path(store.root) / 'data/state/desktop-delivery.lock').open('a') as lock:
            try:
                fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError:
                raise SystemExit('HOLD: desktop lock busy')
            result = retire(store, lock, a.members_sha256)
    print(json.dumps(result, indent=1, sort_keys=True))


if __name__ == '__main__':
    main()

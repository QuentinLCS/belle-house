#!/usr/bin/env python3
"""Locked, role-scoped writes to shared production state.

Production sub-agents never edit shared JSON directly. They write a patch file and
the orchestrator applies it here, which:
  * only lets each role touch the top-level keys it owns (see OWNERSHIP),
  * serialises writers with a lock (the desktop-delivery lock for config, a per-file
    lock otherwise), optionally rejects stale patches (--expect-sha256),
  * writes atomically and appends every change to data/state/state-patches.jsonl
    with the before/after hashes and the previous bytes kept under
    data/state/state-patch-backups/.

Patch format: {"set": {"key": value, ...}, "assets": [{"id": ..., ...}, ...]}
  set     replaces whole top-level keys (must be owned by the role).
  assets  upserts entries of the job's "assets" list by "id" (compositor), or for
          role "visual-qa" only updates the "qa" field of existing assets.
"""
import argparse
import fcntl
import hashlib
import json
import os
import time
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

# Top-level keys of data/state/reviews/<job>.json each role may replace.
OWNERSHIP = {
    'product-intake': {'product_name', 'official_url', 'concentration', 'size', 'reference_path',
                       'identity_note', 'captured_on', 'bottle_references'},
    'scent-assessor': {'scent_assessment', 'scent_card_descriptions'},
    'celebrity-researcher': {'celebrity_assessment'},
    'art-director': {'image_revision_notes', 'creative_revision', 'generation_contract_revision', 'scene_contracts'},
    'motion-director': {'motion_brief', 'motion_brief_history', 'story_plan'},
    'compositor': set(),
    'visual-qa': set(),
}
ASSET_ROLES = {'compositor', 'visual-qa'}
# Fields only independent QA (qa) or the review/acceptance system may set.
COMPOSITOR_FORBIDDEN = {'qa', 'review', 'approved', 'approval', 'policy_accepted', 'delivery_approved'}


def sha(data):
    return hashlib.sha256(data).hexdigest()


def stamp():
    return datetime.now(timezone.utc).isoformat()


def canonical(path, root):
    """Resolve once and refuse symlinked targets, so validation, locking and writing use one path."""
    if path.is_symlink():
        raise ValueError('Refusing to patch through a symlink')
    return path.resolve()


def target_kind(path, root):
    path = path.resolve()
    if path == (root / 'config/workflow.json').resolve():
        return 'config'
    reviews = (root / 'data/state/reviews').resolve()
    if path.parent == reviews and path.suffix == '.json' and not path.name.startswith('.'):
        return 'review'
    raise ValueError('Only config/workflow.json and data/state/reviews/<job>.json are patchable')


def check(role, kind, patch):
    if not isinstance(patch, dict) or set(patch) - {'set', 'assets'} or not patch:
        raise ValueError('Patch must be {"set": {...}} and/or {"assets": [...]}')
    if kind == 'config':
        if role != 'orchestrator':
            raise ValueError('Only the orchestrator may change config/workflow.json')
        if 'assets' in patch:
            raise ValueError('config/workflow.json has no assets list')
        return
    if role == 'orchestrator':
        return
    if role not in OWNERSHIP:
        raise ValueError('Unknown role: ' + role)
    extra = set(patch.get('set', {})) - OWNERSHIP[role]
    if extra:
        raise ValueError(f'Role {role} does not own: {", ".join(sorted(extra))}')
    if 'assets' in patch and role not in ASSET_ROLES:
        raise ValueError(f'Role {role} may not change assets')
    for asset in patch.get('assets', []):
        if not isinstance(asset, dict) or not asset.get('id'):
            raise ValueError('Every asset patch needs an "id"')
        if role == 'visual-qa' and set(asset) - {'id', 'qa'}:
            raise ValueError('visual-qa may only set the "qa" field of existing assets')
        if role == 'compositor' and set(asset) & COMPOSITOR_FORBIDDEN:
            raise ValueError('compositor may not set QA or approval fields: ' + ', '.join(sorted(set(asset) & COMPOSITOR_FORBIDDEN)))


def merge(current, role, patch):
    result = dict(current)
    result.update(patch.get('set', {}))
    if 'assets' in patch:
        assets = [dict(a) for a in result.get('assets', [])]
        index = {a.get('id'): i for i, a in enumerate(assets)}
        for change in patch['assets']:
            i = index.get(change['id'])
            if role == 'visual-qa':
                if i is None:
                    raise ValueError('visual-qa cannot create assets: ' + change['id'])
                assets[i]['qa'] = change['qa']
            elif i is None:
                index[change['id']] = len(assets)
                assets.append(dict(change))
            else:
                assets[i] = {**assets[i], **change}
        result['assets'] = assets
    return result


def lock_path(kind, path, root):
    # Config shares the delivery worker's lock so the worker never reads a half-applied change.
    return root / 'data/state/desktop-delivery.lock' if kind == 'config' else path.with_name('.' + path.name + '.lock')


def apply(path, role, patch, root=ROOT, expect_sha256=None, basis='', wait_seconds=120):
    root = Path(root).resolve()
    path = Path(path) if Path(path).is_absolute() else root / path
    path = canonical(path, root)
    kind = target_kind(path, root)
    check(role, kind, patch)
    if not basis.strip():
        raise ValueError('Record a basis (why this change is made)')
    lock_file = lock_path(kind, path, root)
    lock_file.parent.mkdir(parents=True, exist_ok=True)
    with lock_file.open('a') as lock:
        deadline = time.monotonic() + wait_seconds
        while True:
            try:
                fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
                break
            except BlockingIOError:
                if time.monotonic() > deadline:
                    raise ValueError('State file stayed locked; try again')
                time.sleep(1)
        before = path.read_bytes() if path.exists() else b'{}'
        if expect_sha256 and sha(before) != expect_sha256:
            raise ValueError('State changed since the patch was prepared; re-read and rebuild it')
        current = json.loads(before)
        updated = merge(current, role, patch)
        data = (json.dumps(updated, ensure_ascii=False, indent=2) + '\n').encode()
        json.loads(data)  # never write something unparsable
        backups = root / 'data/state/state-patch-backups' / path.name
        backups.mkdir(parents=True, exist_ok=True)
        (backups / (sha(before)[:16] + '.json')).write_bytes(before)
        record = {'at': stamp(), 'file': str(path.relative_to(root)), 'role': role, 'basis': basis,
                  'before_sha256': sha(before), 'after_sha256': sha(data),
                  'keys': sorted(patch.get('set', {})), 'assets': [a['id'] for a in patch.get('assets', [])]}
        journal_path = root / 'data/state/state-patches.jsonl'
        def journal(entry):
            with journal_path.open('a') as f:
                f.write(json.dumps(entry, ensure_ascii=False) + '\n'); f.flush(); os.fsync(f.fileno())
        # Durable intent first: an unwritable journal aborts before any change, and a crash
        # after replacement leaves an intent whose after_sha256 identifies the applied state.
        journal({**record, 'phase': 'intent'})
        import tempfile
        fd, tmp_name = tempfile.mkstemp(prefix='.' + path.name + '.', suffix='.tmp', dir=path.parent)
        try:
            with os.fdopen(fd, 'wb') as f:
                f.write(data); f.flush(); os.fsync(f.fileno())
            os.replace(tmp_name, path)
        except BaseException:
            Path(tmp_name).unlink(missing_ok=True); raise
        journal({**record, 'phase': 'applied'})
        return record


def qa_context(job, root=ROOT):
    """Read-only: the exact bindings a visual-qa record must carry for release."""
    import sys
    sys.path.insert(0, str(Path(root) / 'scripts'))
    from dashboard import Store
    j = next(x for x in Store(root).state()['jobs'] if x['id'] == job)
    return {'job': job, 'review_context': j['review_context'],
            'assets': [{'id': a['asset_id'], 'role': a['role'], 'path': a.get('path'), 'sha256': (a.get('file') or {}).get('sha256'),
                        'shot_contract_revision': a.get('shot_contract_revision')} for a in j['assets'] if a.get('file')]}


def main():
    import sys
    if len(sys.argv) == 3 and sys.argv[1] == 'qa-context':
        print(json.dumps(qa_context(sys.argv[2]), ensure_ascii=False, indent=2)); return
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument('file', help='config/workflow.json or data/state/reviews/<job>.json  (or: qa-context <job>)')
    p.add_argument('--role', required=True, help='orchestrator or one of: ' + ', '.join(OWNERSHIP))
    p.add_argument('--patch', required=True, help='patch JSON file written by the sub-agent')
    p.add_argument('--basis', required=True, help='why this change is made')
    p.add_argument('--expect-sha256', help='reject if the file changed since the patch was prepared')
    a = p.parse_args()
    record = apply(a.file, a.role, json.loads(Path(a.patch).read_text()), expect_sha256=a.expect_sha256, basis=a.basis)
    print(json.dumps(record, ensure_ascii=False, indent=2))


if __name__ == '__main__':
    main()

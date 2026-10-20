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

Also orchestrator-only: data/state/image-context-history.json (written by
image_set_direction.ledger_record), data/state/image-qa-legacy.json (root installation),
and data/state/source-use-audits.json (exact-file provenance decisions).

Patch format: {"set": {"key": value, ...}, "assets": [{"id": ..., ...}, ...]}
Orchestrator-only replacement: {"replace_document": object_or_list}. Restricted
to reviews, data/queue.json and delivery-source-reconciliations.json; requires
an expected SHA-256 and retains original bytes in the normal backup/journal.
Orchestrator-only brand-logo adoption: {"add_brands": [entry, ...], "revision": str}
on data/state/brand-logos.json appends new verified entries, keeps every existing
record unchanged, requires an expected SHA-256 and the desktop lock, and validates
the complete resulting registry against its actual files before any write.
Orchestrator-only catalog association adoption (catalog_association_adoption.py):
{"append_catalog_associations": {...}} on the scent-category catalog and
{"append_source_supplement": {...}} on the full schedule intake. Both append only,
keep every existing record unchanged except listed production_jobs appends, and
require an expected SHA-256.
Use desktop_transaction(root) and pass its desktop_lock handle to apply() for
worker exclusion across a root-owned sequence. Each file is atomic; this does
not promise crash-atomic multi-file rollback. Archive/verify old state first.
  set     replaces whole top-level keys (must be owned by the role).
  assets  upserts entries of the job's "assets" list by "id" (compositor), or for
          role "visual-qa" only updates the "qa" field of existing assets.
"""
import argparse
from contextlib import contextmanager, nullcontext
import fcntl
import hashlib
import json
import os
import re
import time
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

# Top-level keys of data/state/reviews/<job>.json each role may replace.
OWNERSHIP = {
    'product-intake': {'product_name', 'official_url', 'concentration', 'size', 'reference_path',
                       'identity_note', 'captured_on', 'bottle_references', 'product_type',
                       'handbag_identity', 'jewelry_identity', 'product_details_assessment'},
    'product-details-assessor': {'product_details_assessment'},
    'scent-assessor': {'scent_assessment', 'scent_card_descriptions'},
    'celebrity-researcher': {'celebrity_assessment'},
    'art-director': {'image_revision_notes', 'creative_revision', 'generation_contract_revision', 'scene_contracts'},
    'motion-director': {'motion_brief', 'motion_brief_history', 'story_plan'},
    'compositor': set(),
    'visual-qa': set(),
}
ASSET_ROLES = {'compositor', 'visual-qa'}
# Orchestrator-only shared files with fixed paths: the image context ledger and the legacy
# image-QA registry (pinned in config image_qa_policy), and exact-file source-use audits.
ORCHESTRATOR_FILES = ('data/state/image-context-history.json', 'data/state/image-qa-legacy.json',
                      'data/state/source-use-audits.json', 'memory/feedback-rules.json',
                      'data/state/active-reference-run.json', 'data/state/first-try-delivery-pending.json',
                      'data/state/first-try-generation-attempts.json', 'data/state/first-try-cleanup-completion.json',
                      'data/state/completed-artifact-cleanup-pending.json',
                      'data/state/completion-cleanup.json',  # completion-cleanup-r1: authority pin and active jobs/directories
                      'data/state/production-batches.json',
                      'data/state/theme-library.json',  # theme-library-r1 manifest; inert until config enables it
                      'data/state/authorizations/automatic-input-copies-r1.json',  # exact receipts, no directory
                      'data/state/authorizations/automatic-input-copies-r2.json',  # AGENTS r136 row groups
                      'data/state/authorizations/automatic-input-copies-r3.json',  # five listed additional roles
                      # one-off revised Givenchy/Chiquito replacement groups (variant_group.REVISION_JOBS)
                      'data/state/authorizations/variant-group-revision-2026-10-22-midday.json',
                      'data/state/authorizations/variant-group-revision-2026-10-24-midday.json')
# Fields only independent QA (qa) or the review/acceptance system may set.
COMPOSITOR_FORBIDDEN = {'qa', 'review', 'approved', 'approval', 'policy_accepted', 'delivery_approved',
                        'image_qa_gate', 'image_qa_required', 'palette_qa_gate', 'palette_qa_required', 'bottle_scale_qa_required', 'bottle_scale_qa_gate', 'fourth_closed_box_required', 'fourth_closed_box_gate', 'celebrity_advisory_gate'}
BRAND_REGISTRY = 'data/state/brand-logos.json'
SCENT_CATALOG = 'data/state/scent-category-catalog.json'
FULL_INTAKE = 'data/state/full-perfumes-schedule-intake.json'
ADDITIVE_OPS = {'scent_catalog': 'append_catalog_associations', 'full_intake': 'append_source_supplement'}
# Targets the desktop worker reads under its own lock; writers share that lock.
DESKTOP_LOCKED = {'config', 'queue', 'source_reconciliations', 'folder_routes', 'brand_logos'}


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
    if path == (root / 'data/state/folder-routes.json').resolve():
        return 'folder_routes'
    if path == (root / 'data/queue.json').resolve():
        return 'queue'
    if path == (root / 'data/state/delivery-source-reconciliations.json').resolve():
        return 'source_reconciliations'
    if path == (root / BRAND_REGISTRY).resolve():
        return 'brand_logos'
    if path == (root / SCENT_CATALOG).resolve():
        return 'scent_catalog'
    if path == (root / FULL_INTAKE).resolve():
        return 'full_intake'
    reviews = (root / 'data/state/reviews').resolve()
    if path.parent == reviews and path.suffix == '.json' and not path.name.startswith('.'):
        return 'review'
    if path in {(root / p).resolve() for p in ORCHESTRATOR_FILES}:
        return 'orchestrator_state'
    if path.parent == (root / 'data/state/day-plans').resolve() and re.fullmatch(r'\d{4}-\d{2}-\d{2}\.json', path.name):
        datetime.strptime(path.stem, '%Y-%m-%d')
        return 'orchestrator_state'
    raise ValueError('Only config/workflow.json, data/state/reviews/<job>.json and the image ledger/legacy registry/source-use audits, queue/source reconciliations, brand-logo registry and additive catalog/intake adoption are patchable')


def check(role, kind, patch):
    if kind in ADDITIVE_OPS:
        if role != 'orchestrator':
            raise ValueError('Only the orchestrator may change this shared file')
        if not isinstance(patch, dict) or set(patch) != {ADDITIVE_OPS[kind]} or not isinstance(patch[ADDITIVE_OPS[kind]], dict):
            raise ValueError('This file accepts only {"%s": {...}}' % ADDITIVE_OPS[kind])
        return
    if kind == 'brand_logos':
        if role != 'orchestrator':
            raise ValueError('Only the orchestrator may change this shared file')
        if not isinstance(patch, dict) or set(patch) != {'add_brands', 'revision'}:
            raise ValueError('Brand-logo registry patches must be exactly {"add_brands": [...], "revision": "..."}')
        if not isinstance(patch['add_brands'], list) or not patch['add_brands'] or any(not isinstance(b, dict) for b in patch['add_brands']):
            raise ValueError('add_brands must be a non-empty list of brand entries')
        if not isinstance(patch['revision'], str) or not patch['revision'].strip():
            raise ValueError('Brand-logo adoption requires a new registry revision')
        return
    if isinstance(patch,dict) and 'replace_document' in patch:
        if role!='orchestrator':raise ValueError('Only the orchestrator may replace a document')
        if kind not in {'review','queue','source_reconciliations'} or set(patch)!={'replace_document'}:
            raise ValueError('Document replacement is restricted to reviews, queue and source reconciliations and cannot be mixed')
        document=patch['replace_document']
        if kind=='source_reconciliations':
            if not isinstance(document,list) or any(not isinstance(r,dict) for r in document):
                raise ValueError('Source reconciliation document must be a list of objects')
        elif not isinstance(document,dict):
            raise ValueError('Review/queue document must be an object')
        if kind=='queue' and (not isinstance(document.get('jobs'),list) or any(not isinstance(j,dict) or not isinstance(j.get('id'),str) or not j['id'] for j in document['jobs']) or len({j['id'] for j in document['jobs']})!=len(document['jobs'])):
            raise ValueError('Queue document requires uniquely identified job objects')
        if kind=='review' and 'assets' in document and (not isinstance(document['assets'],list) or any(not isinstance(a,dict) or not a.get('id') for a in document['assets'])):
            raise ValueError('Review assets must be identified objects')
        return
    if kind in {'queue','source_reconciliations'}:
        raise ValueError('Queue/source reconciliation writes require orchestrator replace_document')
    if not isinstance(patch, dict) or set(patch) - {'set', 'assets'} or not patch:
        raise ValueError('Patch must be {"set": {...}} and/or {"assets": [...]}')
    if kind in ('config', 'orchestrator_state', 'folder_routes'):
        if role != 'orchestrator':
            raise ValueError('Only the orchestrator may change this shared file')
        if 'assets' in patch:
            raise ValueError('This file has no assets list')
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
    if 'replace_document' in patch:
        return patch['replace_document']
    if 'append_catalog_associations' in patch or 'append_source_supplement' in patch:
        import sys
        scripts = str(Path(__file__).resolve().parent)
        if scripts not in sys.path:
            sys.path.insert(0, scripts)
        import catalog_association_adoption as caa
        if 'append_catalog_associations' in patch:
            return caa.append_catalog(current, patch['append_catalog_associations'])
        return caa.append_supplement(current, patch['append_source_supplement'])
    if 'add_brands' in patch:
        if not isinstance(current.get('brands'), list):
            raise ValueError('Brand-logo registry has no brands list')
        if patch['revision'] == current.get('revision'):
            raise ValueError('Brand-logo adoption requires a new registry revision')
        return {**current, 'revision': patch['revision'], 'brands': [*current['brands'], *patch['add_brands']]}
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
    return root / 'data/state/desktop-delivery.lock' if kind in DESKTOP_LOCKED else path.with_name('.' + path.name + '.lock')


@contextmanager
def desktop_transaction(root=ROOT, wait_seconds=120):
    """Exclude the desktop worker during a root-owned sequence, not a multi-file rollback."""
    path=Path(root).resolve()/'data/state/desktop-delivery.lock'
    path.parent.mkdir(parents=True,exist_ok=True)
    with path.open('a') as handle:
        deadline=time.monotonic()+wait_seconds
        while True:
            try:
                fcntl.flock(handle,fcntl.LOCK_EX|fcntl.LOCK_NB);break
            except BlockingIOError:
                if time.monotonic()>deadline:raise ValueError('Desktop worker stayed locked; try again')
                time.sleep(1)
        yield handle


def apply(path, role, patch, root=ROOT, expect_sha256=None, basis='', wait_seconds=120, desktop_lock=None):
    root = Path(root).resolve()
    path = Path(path) if Path(path).is_absolute() else root / path
    path = canonical(path, root)
    kind = target_kind(path, root)
    check(role, kind, patch)
    if ('replace_document' in patch or kind == 'brand_logos' or kind in ADDITIVE_OPS) and (not isinstance(expect_sha256,str) or not re.fullmatch(r'[0-9a-f]{64}',expect_sha256)):
        raise ValueError('Document replacement and brand-logo/catalog adoption require an exact expected SHA-256')
    if (kind == 'brand_logos' or kind in ADDITIVE_OPS) and not path.is_file():
        raise ValueError('Registry/catalog/intake file must already exist')
    if not basis.strip():
        raise ValueError('Record a basis (why this change is made)')
    lock_file = lock_path(kind, path, root)
    lock_file.parent.mkdir(parents=True, exist_ok=True)
    borrowed=desktop_lock is not None and kind in DESKTOP_LOCKED
    if desktop_lock is not None:
        if role!='orchestrator':raise ValueError('Only orchestrator may reuse desktop transaction lock')
        expected_lock=root/'data/state/desktop-delivery.lock'
        try:
            info=os.fstat(desktop_lock.fileno());target=expected_lock.stat()
            if (info.st_dev,info.st_ino)!=(target.st_dev,target.st_ino):raise ValueError('Wrong desktop transaction lock handle')
        except (AttributeError,OSError) as exc:raise ValueError('Invalid desktop transaction lock handle') from exc
    with (nullcontext(desktop_lock) if borrowed else lock_file.open('a')) as lock:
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
        if kind == 'brand_logos':
            import sys
            scripts = str(Path(__file__).resolve().parent)
            if scripts not in sys.path:
                sys.path.insert(0, scripts)
            from brand_logos import validate_manifest
            if updated['brands'][:len(current['brands'])] != current['brands']:
                raise ValueError('Brand-logo adoption must keep every existing record unchanged')
            validate_manifest(updated, root)
        data = (json.dumps(updated, ensure_ascii=False, indent=2) + '\n').encode()
        json.loads(data)  # never write something unparsable
        backups = root / 'data/state/state-patch-backups' / path.name
        backups.mkdir(parents=True, exist_ok=True)
        (backups / (sha(before)[:16] + '.json')).write_bytes(before)
        record = {'at': stamp(), 'file': str(path.relative_to(root)), 'role': role, 'basis': basis,
                  'before_sha256': sha(before), 'after_sha256': sha(data),
                  'keys': sorted(patch.get('set', {})), 'assets': [a['id'] for a in patch.get('assets', [])],
                  **({'operation':'replace_document'} if 'replace_document' in patch else {}),
                  **({'operation':'add_brands','brands_added':[b['id'] for b in patch['add_brands']]} if 'add_brands' in patch else {}),
                  **({'operation':ADDITIVE_OPS[kind],'adoption_id':patch[ADDITIVE_OPS[kind]].get('adoption_id')} if kind in ADDITIVE_OPS else {})}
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
        try:
            cfg=json.loads((root/'config/workflow.json').read_text()) if (root/'config/workflow.json').is_file() else {}
            if cfg.get('desktop_delivery',{}).get('output_archive',{}).get('mode')=='final_outputs_only':
                prune_backups(root,keep=2,locked_path=path)
        except (ValueError,OSError) as exc:
            record['backup_cleanup']={'status':'held','reason':str(exc)}
        return record


def prune_backups(root=ROOT, keep=2, locked_path=None):
    """Bound successful state snapshots while retaining receipts and crash recovery.

    Only before-images of recorded applied patches are eligible. Unknown files,
    unpaired write intents and files whose state lock is busy are preserved.
    """
    root=Path(root).resolve()
    if keep<1:raise ValueError('Retain at least one state snapshot')
    journal=root/'data/state/state-patches.jsonl'
    if not journal.is_file():return {'removed_files':0,'local_bytes_removed':0}
    rows=[json.loads(line) for line in journal.read_text().splitlines() if line.strip()]
    applied={};intents={};completed=set()
    for i,r in enumerate(rows):
        key=(r.get('file'),r.get('before_sha256'),r.get('after_sha256'),r.get('at'))
        if r.get('phase')=='intent':intents[key]=r
        elif r.get('phase') in ('applied',None):
            completed.add(key);applied.setdefault(r['file'],{})[r['before_sha256']]=i
    unresolved={r['before_sha256'] for key,r in intents.items() if key not in completed}
    removed=total=0
    for rel,hashes in applied.items():
        path=root/rel
        if not path.is_relative_to(root) or path.is_symlink() or not path.is_file():continue
        if locked_path is not None and path!=Path(locked_path):continue
        try:kind=target_kind(path,root)
        except ValueError:continue
        folder=root/'data/state/state-patch-backups'/path.name
        if folder.is_symlink() or not folder.is_dir():continue
        handle=None
        try:
            if locked_path is None:
                handle=lock_path(kind,path,root).open('a')
                try:fcntl.flock(handle,fcntl.LOCK_EX|fcntl.LOCK_NB)
                except BlockingIOError:continue
            candidates=[]
            for digest,index in hashes.items():
                backup=folder/(digest[:16]+'.json')
                if digest not in unresolved and backup.is_file() and not backup.is_symlink():candidates.append((index,backup,digest))
            candidates.sort(key=lambda x:x[0],reverse=True)
            for _,backup,digest in candidates[keep:]:
                data=backup.read_bytes()
                if sha(data)!=digest:continue
                backup.unlink();removed+=1;total+=len(data)
        finally:
            if handle is not None:handle.close()
    return {'removed_files':removed,'local_bytes_removed':total,'retained_per_file':keep}


def qa_context(job, root=ROOT):
    """Read-only: the exact bindings a visual-qa record must carry for release."""
    import sys
    sys.path.insert(0, str(Path(root) / 'scripts'))
    from dashboard import Store
    from image_set_direction import iso_week, load_ledger, week_entries
    j = next(x for x in Store(root).state()['jobs'] if x['id'] == job)
    chosen = {a['role']: a.get('master_sha256') for a in j.get('delivery_files', []) if a['role'] in ('hero', 'detail', 'extra', 'studio_alt', 'studio_fifth')}
    week = iso_week(j['date'])
    _, ledger, _ = load_ledger(root)
    return {'job': job, 'review_context': j['review_context'],
            # Observed image QA binds these: the set's current masters and the week's current masters.
            'set_masters': chosen, 'iso_week': week,
            'week_masters': [{k: e.get(k) for k in ('job', 'role', 'master_sha256', 'master_path', 'composition', 'light_setup')}
                             for e in week_entries(ledger, week, exclude_job=job)],
            'assets': [{'id': a['asset_id'], 'role': a['role'], 'path': a.get('path'), 'sha256': (a.get('file') or {}).get('sha256'),
                        'master_sha256': a.get('master_sha256'), 'generation_binding': a.get('generation_binding'),
                        'image_qa_gate_issues': (a.get('image_qa_gate') or {}).get('issues'),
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

"""Reversible exact-folder archival, invoked only inside the desktop worker lock."""
import json
import os
import sqlite3
from contextlib import closing
from datetime import datetime, timezone
from pathlib import Path

REVISION = 'obsolete-schedule-folder-archive-r1'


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


def deny_archived_target(root, target):
    for p in (Path(root)/'data/state/obsolete-schedule-archives').glob('*.json'):
        receipt = json.loads(p.read_text())
        for e in receipt.get('entries', {}).values():
            before = Path(e['before'])
            if Path(target) == before or Path(target).is_relative_to(before):
                raise ValueError('Archived obsolete schedule destination cannot be recreated')


def verify_receipts(root, entry, before):
    db = Path(root)/'data/state/dashboard.sqlite3'
    with closing(sqlite3.connect(f'file:{db}?mode=ro', uri=True)) as c:
        c.row_factory = sqlite3.Row
        for f in entry['files']:
            ids = f.get('transfer_receipt_ids', [])
            if not ids or len(ids) != len(set(ids)):
                raise ValueError('Every archived file requires exact desktop receipt evidence')
            matched = False
            for rid in ids:
                row = c.execute('SELECT * FROM desktop_transfers WHERE id=?',(rid,)).fetchone()
                if not row:raise ValueError('Archive receipt absent')
                body = json.loads(row['body'])
                if body.get('destination') != str(before/relative(f['relative_path'])) or body.get('parent_id') != entry['id']:
                    raise ValueError('Archive receipt destination/parent mismatch')
                if row['status'] in ('handed_to_drive','cloud_verified') and row['sha256'] == f['sha256'] and body.get('sha256') == f['sha256'] and body.get('remote_id') == f['id']:
                    matched = True
            if not matched:raise ValueError('Archive file lacks completed exact ID/hash receipt')


def parent_chain(base, parent, reader):
    result=[];here=base
    for name in parent.relative_to(base).parts:
        here=here/name
        if here.is_symlink() or not here.is_dir():raise ValueError('Archive ancestor missing or unsafe')
        result.append({'name':name,'id':reader(here)})
    return result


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
    if (m.get('revision') != REVISION or m.get('source_file_id') != cfg['source_file_id']
        or m.get('source_sha256') != desktop.sha(source)
        or m.get('account_root') != cfg['desktop_delivery']['account_root']
        or m.get('delivery_root') != str(base)):
        raise ValueError('Archive source/account binding changed')
    for name, key in [('data/queue.json','queue_sha256'),('data/state/folder-routes.json','routes_sha256')]:
        if desktop.sha(store.root/name) != m.get(key):
            raise ValueError('Archive current queue/routes changed')
    routes = json.loads((store.root/'data/state/folder-routes.json').read_text())['routes']
    config = {**cfg,'folder_routes':routes}
    live = read_schedule(source, config)
    queue = expand_multi_perfume_jobs(json.loads((store.root/'data/queue.json').read_text()), config)
    current = {(resolve_route(routes,j,config) or {}).get('id') for j in live['jobs']+queue['jobs']}
    entries = m.get('entries', [])
    if not entries or len({e['id'] for e in entries}) != len(entries):
        raise ValueError('Unique exact archive folder scope required')
    journal = store.root/'data/state/obsolete-schedule-archives'/f"{policy['manifest']['sha256']}.json"
    receipt = json.loads(journal.read_text()) if journal.exists() else {'revision':REVISION,'manifest':policy['manifest'],'entries':{}}
    if receipt.get('manifest') != policy['manifest']:raise ValueError('Archive journal manifest mismatch')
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
        if (relative(e['archive_relative_path']).parts[:2] != ('Superseded Schedule','2026-10-04')
            or after.relative_to(base/'Superseded Schedule/2026-10-04') != relative(e['source_relative_path'])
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
        verify_receipts(store.root,e,before)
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
    if dry_run:return {'status':'dry_run','folders':len(plans),'files':sum(len(e['files']) for e,_,_,_ in plans)}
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

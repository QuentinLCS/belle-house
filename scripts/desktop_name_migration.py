"""Exact-ID filename changes; called only under desktop_delivery's worker lock.

Original transfer receipts and slot indices are immutable. Separate rename events
track local handoff and cloud verification. Interrupted renames never auto-retry.
"""
import hashlib
import json
import os
from datetime import datetime, timezone
from pathlib import Path

REVISION='desktop-name-migration-r1'


def init(c):
    c.execute('''CREATE TABLE IF NOT EXISTS desktop_name_migrations(
      id TEXT PRIMARY KEY,manifest_sha256 TEXT,source_transfer_id TEXT,status TEXT,body TEXT,updated TEXT)''')


def digest(value):
    return hashlib.sha256(json.dumps(value,sort_keys=True,separators=(',',':')).encode()).hexdigest()


def stamp():
    return datetime.now(timezone.utc).isoformat()


def pinned(root, descriptor):
    path=Path(descriptor.get('path',''))
    path=path if path.is_absolute() else root/path
    if path.is_symlink() or not path.is_file():raise ValueError('Migration evidence missing or symlinked')
    path=path.resolve()
    if not (path.is_relative_to(root.resolve()) or path.is_relative_to((Path.home()/'.codex/task-evidence').resolve())):
        raise ValueError('Migration evidence leaves approved storage')
    if hashlib.sha256(path.read_bytes()).hexdigest()!=descriptor.get('sha256'):
        raise ValueError('Pinned migration evidence bytes changed')
    return path


def policy(store, validate_current=True):
    import desktop_delivery as desktop
    cfg=store.inputs()[1];value=cfg.get('desktop_delivery',{}).get('name_migration',{})
    if (validate_current and not desktop.uploads_enabled(cfg)) or value.get('enabled') is not True:
        raise ValueError('Filename migration requires enabled desktop switches and explicit policy')
    expires=datetime.fromisoformat(value.get('expires_at',''))
    if not value.get('id') or not value.get('basis') or expires.tzinfo is None or (validate_current and datetime.now(timezone.utc)>=expires):
        raise ValueError('Current exact filename migration authorization required')
    path=pinned(store.root,value.get('manifest') or {})
    return cfg,value,json.loads(path.read_text())


def chain_path(base, parent_id, chains, reader):
    entries=[x for x in chains if x.get('parent_id')==parent_id]
    if len(entries)!=1 or not entries[0].get('chain'):raise ValueError('One exact parent ancestry required')
    here=base
    for part in entries[0]['chain']:
        name=part.get('name','')
        if not name or Path(name).name!=name or name in ('.','..') or '/' in name or '\\' in name:
            raise ValueError('Unsafe migration ancestor name')
        here=here/name
        if here.is_symlink() or not here.is_dir() or not here.resolve().is_relative_to(base.resolve()) or reader(here)!=part.get('id'):
            raise ValueError('Migration folder ancestry changed')
    if reader(here)!=parent_id:raise ValueError('Migration final parent differs')
    return here


def event(c, token, status, body):
    c.execute('UPDATE desktop_name_migrations SET status=?,body=?,updated=? WHERE id=?',
              (status,json.dumps(body),stamp(),token))


def effective_receipt(c, transfer_id, body):
    """Overlay names only for this exact historical transfer; never retarget a slot."""
    if not c.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='desktop_name_migrations'").fetchone():return body
    rows=c.execute("SELECT * FROM desktop_name_migrations WHERE source_transfer_id=? AND status!='no_change'",(transfer_id,)).fetchall()
    if not rows:return body
    if len(rows)!=1:raise ValueError('Competing filename migrations need reconciliation')
    row=rows[0];r=json.loads(row['body'])
    if row['status']!='cloud_verified':raise ValueError('Renamed file requires cloud readback before reuse')
    op=r['operation']
    if any(body.get(k)!=op[v] for k,v in [('remote_id','remote_id'),('parent_id','parent_id'),('sha256','sha256'),('job','job'),('slot','asset_slot'),('destination_name','old_name')]):
        raise ValueError('Filename receipt overlay source changed')
    return {**body,'destination_name':op['new_name'],'destination':str(Path(body['destination']).with_name(op['new_name'])),
            'delivery_naming_revision':'five-photos-r1','name_migration_id':row['id']}


def alias_name_matches(c, body, alias):
    """Permit only the original alias name's authenticated same-ID migration."""
    if body.get('destination_name')==alias.get('destination_name'):return True
    if body.get('delivery_naming_revision')!='five-photos-r1' or not body.get('name_migration_id'):return False
    if not c.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='desktop_name_migrations'").fetchone():return False
    row=c.execute('SELECT * FROM desktop_name_migrations WHERE id=?',(body['name_migration_id'],)).fetchone()
    if not row or row['status']!='cloud_verified':return False
    op=json.loads(row['body'])['operation']
    return (op['old_name']==alias.get('destination_name') and op['new_name']==body.get('destination_name')
            and all(body.get(k)==op[v] for k,v in [('job','job'),('slot','asset_slot'),('parent_id','parent_id'),('remote_id','remote_id')]))


def require_current_identity_owner(c, transfer_id, remote_id):
    if not c.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='desktop_slots'").fetchone():return
    rows=c.execute('SELECT s.transfer_id,t.body FROM desktop_slots s JOIN desktop_transfers t ON t.id=s.transfer_id')
    if any(json.loads(row['body']).get('remote_id')==remote_id and row['transfer_id']!=transfer_id for row in rows):
        raise ValueError('A newer current receipt owns this remote ID; bind that exact receipt instead')


def run(store, dry_run=False):
    import desktop_delivery as desktop
    from fifth_name_migration import plan
    from migrate_folder_order import exclusive_rename
    cfg=store.inputs()[1]
    with store.connect() as c:
        init(c)
        unresolved=c.execute("SELECT id,status FROM desktop_name_migrations WHERE status NOT IN ('cloud_verified','no_change')").fetchall()
    if unresolved:return {'status':'pending_readback_or_reconciliation','entries':[dict(x) for x in unresolved]}
    if cfg.get('desktop_delivery',{}).get('name_migration',{}).get('enabled') is not True:return {'status':'disabled'}
    cfg,grant,m=policy(store,validate_current=False)
    base,_=desktop.config_paths(cfg)
    if (m.get('revision')!=REVISION or m.get('delivery_root')!=str(base)
        or m.get('account_root')!=cfg['desktop_delivery']['account_root'] or m.get('source_file_id')!=cfg['source_file_id']):
        raise ValueError('Migration manifest account/source/root binding differs')
    manifest_sha=grant['manifest']['sha256']
    with store.connect() as c:
        done=c.execute('SELECT * FROM desktop_name_migrations WHERE manifest_sha256=?',(manifest_sha,)).fetchall()
    if done:
        expected=m.get('plan',{}).get('operations',[])
        if (len(done)!=len(expected) or any(r['status']!='cloud_verified' for r in done)
                or sorted(digest(json.loads(r['body'])['operation']) for r in done)!=sorted(digest(op) for op in expected)
                or any(json.loads(r['body'])['manifest']!=grant['manifest'] for r in done)):
            raise ValueError('Incomplete or differing prior batch requires reconciliation')
        return {'status':'cloud_verified','entries':[r['id'] for r in done]}
    proposal=plan(m['records'],m['inventories'],root=store.root)
    if proposal!=m.get('plan'):raise ValueError('Migration exact dry-run proposal changed')
    # Completed grants stay complete after expiry; new work still needs a live grant.
    if proposal['operations']:policy(store)
    operations=proposal['operations'];prepared=[]
    for op in operations:
        records=[x for x in m['records'] if x['receipt']['remote_id']==op['remote_id']]
        if len(records)!=1:raise ValueError('Unique migration source record required')
        record=records[0];tid=record.get('source_transfer_id')
        with store.connect() as c:
            row=c.execute('SELECT * FROM desktop_transfers WHERE id=?',(tid,)).fetchone()
            previous=c.execute("SELECT id FROM desktop_name_migrations WHERE source_transfer_id=? AND status!='no_change'",(tid,)).fetchone()
            require_current_identity_owner(c,tid,op['remote_id'])
        if previous or not row or row['status'] not in ('handed_to_drive','cloud_verified') or json.loads(row['body'])!=record['receipt']:
            raise ValueError('Original completed desktop receipt changed or already renamed')
        if row['job']!=op['job'] or row['slot']!=op['asset_slot'] or row['sha256']!=op['sha256']:
            raise ValueError('Desktop transfer index differs from source receipt')
        parent=chain_path(base,op['parent_id'],m['parents'],desktop.drive_id)
        before=parent/op['old_name'];after=parent/op['new_name']
        if record['receipt'].get('destination')!=str(before):raise ValueError('Receipt path is outside exact parent ancestry')
        if before.is_symlink() or not before.is_file() or desktop.drive_id(before)!=op['remote_id'] or desktop.sha(before)!=op['sha256']:
            raise ValueError('Migration source identity or bytes changed')
        if after.exists() or after.is_symlink():raise ValueError('Rename destination collision')
        st=before.stat()
        body={'operation':op,'source_transfer_id':tid,'manifest':grant['manifest'],'authorization':{'id':grant['id'],'basis':grant['basis']},
              'source_receipt_sha256':digest(record['receipt']),'before':str(before),'after':str(after),'inode':st.st_ino,'device':st.st_dev,'bytes':st.st_size,'checked_at':stamp()}
        prepared.append((digest([manifest_sha,tid,op]),body))
    # Exact complete inventories, before any mutation. Reject unknown concurrent files.
    for inventory in m['inventories']:
        parent=chain_path(base,inventory['parent_id'],m['parents'],desktop.drive_id)
        actual=[]
        for p in parent.iterdir():
            if p.is_symlink():raise ValueError('Symlink in migration folder')
            actual.append((p.name,desktop.drive_id(p)))
        expected=[(x['name'],x['id']) for x in inventory['files']]
        if len(expected)!=len(set(expected)) or sorted(actual)!=sorted(expected):raise ValueError('Complete parent inventory changed')
    if dry_run:return {'status':'planned','operations':operations}
    if not prepared:return {'status':'no_changes','entries':[]}
    # Reserve entire batch durably. Any interrupted phase blocks automatic replay.
    with store.connect() as c:
        for token,body in prepared:
            c.execute('INSERT INTO desktop_name_migrations VALUES(?,?,?,?,?,?)',(token,manifest_sha,body['source_transfer_id'],'reserved',json.dumps(body),stamp()))
    for token,body in prepared:
        try:
            current_cfg,current_grant,_=policy(store)
            if current_grant!=grant:raise ValueError('Filename authorization changed before rename')
            current_base,_=desktop.config_paths(current_cfg)
            if (current_base.resolve()!=base.resolve() or str(current_base)!=m['delivery_root']
                    or current_cfg['desktop_delivery']['account_root']!=m['account_root']
                    or current_cfg.get('source_file_id')!=m['source_file_id']):
                raise ValueError('Migration account/source/root changed before rename')
            with store.connect() as c:
                source_row=c.execute('SELECT * FROM desktop_transfers WHERE id=?',(body['source_transfer_id'],)).fetchone()
                require_current_identity_owner(c,body['source_transfer_id'],body['operation']['remote_id'])
            if not source_row or source_row['status'] not in ('handed_to_drive','cloud_verified') or digest(json.loads(source_row['body']))!=body['source_receipt_sha256']:
                raise ValueError('Source receipt changed before rename')
            op=body['operation'];parent=chain_path(base,op['parent_id'],m['parents'],desktop.drive_id)
            before=Path(body['before']);after=Path(body['after']);st=before.stat()
            if (before.is_symlink() or (st.st_ino,st.st_dev)!=(body['inode'],body['device'])
                    or desktop.drive_id(before)!=op['remote_id'] or desktop.sha(before)!=op['sha256']
                    or after.exists() or after.is_symlink()):raise ValueError('File changed immediately before rename')
            with store.connect() as c:event(c,token,'renaming',body)
            exclusive_rename(before,after) # macOS RENAME_EXCL; never overwrites a collision.
            fd=os.open(parent,os.O_RDONLY)
            try:os.fsync(fd)
            finally:os.close(fd)
            st=after.stat()
            if (before.exists() or after.is_symlink() or (st.st_ino,st.st_dev)!=(body['inode'],body['device'])
                    or desktop.drive_id(after)!=op['remote_id'] or desktop.sha(after)!=op['sha256']):
                raise ValueError('Renamed file identity or bytes differ')
            body['local_readback']={'checked_at':stamp(),'id':op['remote_id'],'parent_id':op['parent_id'],'name':op['new_name'],'sha256':op['sha256']}
            with store.connect() as c:event(c,token,'handed_to_drive',body)
        except Exception as exc:
            body['error']=str(exc)
            with store.connect() as c:event(c,token,'needs_attention',body)
            raise
    return {'status':'pending_cloud_readback','entries':[x[0] for x in prepared]}


def verify_cloud(store, token, readback):
    """Read-only remote evidence; verify metadata MD5 against downloaded exact bytes."""
    import desktop_delivery as desktop
    with store.connect() as c:row=c.execute('SELECT * FROM desktop_name_migrations WHERE id=?',(token,)).fetchone()
    if not row or row['status'] not in ('handed_to_drive','cloud_verified'):raise ValueError('Completed rename handoff required')
    body=json.loads(row['body']);op=body['operation'];m=readback.get('metadata') or {}
    manifest=json.loads(pinned(store.root,body['manifest']).read_text())
    cfg=store.inputs()[1];base,_=desktop.config_paths(cfg)
    if str(base)!=manifest['delivery_root'] or cfg['desktop_delivery']['account_root']!=manifest['account_root']:
        raise ValueError('Migration readback account/root changed')
    chain_path(base,op['parent_id'],manifest['parents'],desktop.drive_id)
    checked=datetime.fromisoformat(readback.get('checked_at',''))
    if checked.tzinfo is None or checked<datetime.fromisoformat(body['local_readback']['checked_at']) or checked>datetime.now(timezone.utc):
        raise ValueError('Cloud observation must follow local rename')
    source=pinned(store.root,readback.get('download') or {});data=source.read_bytes()
    if (m.get('id')!=op['remote_id'] or m.get('parents')!=[op['parent_id']] or m.get('name')!=op['new_name']
        or int(m.get('size',-1))!=body['bytes'] or hashlib.sha256(data).hexdigest()!=op['sha256']
        or (readback.get('download') or {}).get('remote_id')!=op['remote_id']
        or ('trashed' in m and m['trashed'] is not False)
        or ('sha256Checksum' in m and m['sha256Checksum']!=op['sha256'])
        or ('md5Checksum' in m and m['md5Checksum']!=hashlib.md5(data).hexdigest())):
        raise ValueError('Cloud name, ancestry or downloaded bytes differ from exact rename')
    if m.get('trashed') is not False or not m.get('md5Checksum'):
        from cloud_fetch_evidence import verify
        evidence=verify(store.root,readback.get('authenticated_fetch'),remote_id=op['remote_id'],
                        parent_id=op['parent_id'],name=op['new_name'],sha256=op['sha256'],size=body['bytes'],
                        minimum=datetime.fromisoformat(body['local_readback']['checked_at']))
        if evidence['download_path']!=str(source) or datetime.fromisoformat(evidence['checked_at'])>checked:
            raise ValueError('Readback must reference the exact fresh fetch download and observation')
    dest=Path(body['after'])
    if (dest.is_symlink() or desktop.drive_id(dest)!=op['remote_id'] or desktop.drive_id(dest.parent)!=op['parent_id']
        or desktop.sha(dest)!=op['sha256']):raise ValueError('Desktop readback changed before remote verification')
    if body.get('cloud_readback'):
        body.setdefault('prior_cloud_readbacks',[]).append(body['cloud_readback'])
    body['cloud_readback']={**readback,'verified_at':stamp()}
    with store.connect() as c:event(c,token,'cloud_verified',body)
    return {'status':'cloud_verified','id':token,'remote_id':op['remote_id']}


def reconcile(store, token):
    """Attended read-only reconciliation, never retry or reverse an interrupted rename."""
    import desktop_delivery as desktop
    with store.connect() as c:row=c.execute('SELECT * FROM desktop_name_migrations WHERE id=?',(token,)).fetchone()
    if not row or row['status'] not in ('reserved','renaming','needs_attention'):
        raise ValueError('Interrupted rename entry required')
    body=json.loads(row['body']);op=body['operation'];before=Path(body['before']);after=Path(body['after'])
    _,grant,m=policy(store)
    if grant['manifest']!=body['manifest']:raise ValueError('Reconciliation authorization differs from interrupted manifest')
    cfg=store.inputs()[1];base,_=desktop.config_paths(cfg)
    chain_path(base,op['parent_id'],m['parents'],desktop.drive_id)
    def matches(path):
        return (not path.is_symlink() and path.is_file() and path.stat().st_ino==body['inode']
                and path.stat().st_dev==body['device'] and desktop.drive_id(path)==op['remote_id']
                and desktop.sha(path)==op['sha256'])
    if not before.exists() and not before.is_symlink() and matches(after):
        body['local_readback']={'checked_at':stamp(),'id':op['remote_id'],'parent_id':op['parent_id'],'name':op['new_name'],'sha256':op['sha256']}
        status='handed_to_drive'
    elif not after.exists() and not after.is_symlink() and matches(before):
        status='no_change' # A new exact manifest/authorization is needed for another attempt.
    else:raise ValueError('Interrupted rename state is ambiguous; no mutation performed')
    body['reconciliation']={'checked_at':stamp(),'outcome':status,'writes_to_drive':False}
    with store.connect() as c:event(c,token,status,body)
    return {'id':token,'status':status}

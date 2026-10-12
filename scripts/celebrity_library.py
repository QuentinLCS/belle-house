"""Additional celebrity copies, released only after their scheduled originals.

Called by the existing desktop worker. No model calls or connector writes.
Folder reservations and independent library slots protect against duplicates.
"""
import json
import re
from pathlib import Path
import desktop_delivery as desktop
import drive_delivery as dd
import delivery_notifications
from media_qa import release_ready


def qa_passed(j,a):
    """Only cards whose own exact-file QA passed may enter the reusable library."""
    strict=dict(a)
    strict.pop('celebrity_advisory_gate',None)
    return release_ready(strict,j.get('review_context'),j.get('video_qa_policy'))


def init(c):
    c.execute('''CREATE TABLE IF NOT EXISTS celebrity_library_folders(
        path TEXT PRIMARY KEY,parent_id TEXT NOT NULL,status TEXT NOT NULL,
        inode INTEGER,remote_id TEXT)''')

def summary(c,j):
    assets=[a for a in dd.delivery_files(j) if a['role']=='celebrity']
    if 'celebrity' in j.get('delivery_pending_roles',[]):
        return {'required':0,'handed_to_drive':0,'status':'celebrity_pending'}
    if assets and not all(qa_passed(j,a) for a in assets):
        # e.g. an explicit fallback release: dated folder only, never the library.
        return {'required':0,'handed_to_drive':0,'status':'not_eligible_qa_not_passed'}
    handed=0
    tables_ready=c.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='desktop_slots'").fetchone()
    for a in assets if tables_ready else []:
        row=c.execute('SELECT t.sha256,t.status FROM desktop_slots s JOIN desktop_transfers t ON t.id=s.transfer_id WHERE s.job=? AND s.slot=?',
                      (j['id'],'library:'+dd.asset_slot(a))).fetchone()
        if row and row['status'] in ('handed_to_drive','cloud_verified') and a.get('file') and row['sha256']==a['file']['sha256']:
            handed+=1
    return {'required':len(assets),'handed_to_drive':handed,
            'status':'not_required' if not assets else 'handed_to_drive' if handed==len(assets) else 'pending'}


def component(text):
    value=re.sub(r'[/\\\x00-\x1f]', '-', str(text or '')).strip(' .')
    if not value or len(value.encode())>230:raise ValueError('Missing or oversized celebrity library folder name')
    return value


def ensure_folder(store,parent,parent_id,name,dry_run=False):
    """Bind new directories after Drive assigns IDs; never adopt unknown ones."""
    path=parent/component(name)
    if path.is_symlink() or path.parent!=parent or not path.resolve().is_relative_to(parent.resolve()):
        raise ValueError('Unsafe celebrity library path')
    if desktop.drive_id(parent)!=parent_id:raise ValueError('Celebrity library parent identity changed')
    with store.connect() as c:
        init(c)
        row=c.execute('SELECT * FROM celebrity_library_folders WHERE path=?',(str(path),)).fetchone()
        if row:
            if row['parent_id']!=parent_id or row['status']=='reserved':
                raise ValueError('Celebrity folder reservation needs reconciliation')
            if not path.is_dir() or path.stat().st_ino!=row['inode']:
                raise ValueError('Celebrity folder missing or replaced')
            try:remote=desktop.drive_id(path)
            except OSError:return None
            if row['remote_id'] and remote!=row['remote_id']:raise ValueError('Celebrity folder Drive ID changed')
            if not dry_run:c.execute("UPDATE celebrity_library_folders SET status='bound',remote_id=? WHERE path=?",(remote,str(path)))
            return path,remote
        if path.exists():raise ValueError('Unrecorded celebrity folder exists; reconcile before using it')
        if dry_run:return None
        c.execute('INSERT INTO celebrity_library_folders VALUES(?,?,?,?,?)',(str(path),parent_id,'reserved',None,None))
    path.mkdir() # Exclusive; interrupted reservations never silently retry.
    with store.connect() as c:
        c.execute("UPDATE celebrity_library_folders SET status='created',inode=? WHERE path=?",(path.stat().st_ino,str(path)))
    return ensure_folder(store,parent,parent_id,name)


def library_destination(store,j,cfg,dry_run=False):
    root,_=desktop.config_paths(cfg)
    info=j.get('celebrity',{})
    # This is a second destination for already accepted, released cards, not
    # a separate editorial approval. In particular, campaign associations and
    # advisory evidence policies must not pass the day route but fail here.
    # sync_library rechecks acceptance, current source and original exact bytes.
    component(info.get('person'))
    component(j.get('evidence',{}).get('product_name'))
    return ensure_folder(store,root,dd.ROOT_ID,'Celebrities',dry_run)


def filename(j,a):
    person=component(j.get('celebrity',{}).get('person'))
    product=component(j.get('evidence',{}).get('product_name'))
    profile=a.get('export_profile','')
    if not re.fullmatch('[a-z0-9-]+',profile):raise ValueError('Invalid celebrity format')
    suffix=Path(a['path']).suffix.lower()
    if suffix not in ('.png','.jpg','.jpeg'):raise ValueError('Celebrity library requires a finished image')
    return component(f"{person} - {product} - {j['date']} - {j['slot'].title()} - {desktop.format_label(profile)}{suffix}")


def original_released(store,j,a,cfg):
    dest=desktop.destination(j,cfg)
    with store.connect() as c:old=desktop.old_slot(c,j,a)
    if not old or old.get('sha256')!=a['file']['sha256'] or not old.get('remote_id'):return False
    path=dest/old['destination_name']
    if path.is_symlink() or not path.is_file():raise ValueError('Scheduled celebrity file is missing')
    if desktop.drive_id(path)!=old['remote_id'] or desktop.sha(path)!=old['sha256']:
        raise ValueError('Scheduled celebrity copy changed; library update held')
    return True


def sync_library(store,cfg,expected,dry_run=False):
    if not cfg.get('desktop_delivery',{}).get('celebrity_library',{}).get('enabled'):return {'status':'disabled'}
    results={}
    for j in store.state()['jobs']:
        assets=[a for a in dd.delivery_files(j) if a['role']=='celebrity']
        if not assets or not desktop.accepted(store,j):continue
        failed=[a.get('export_profile') for a in assets if not qa_passed(j,a)]
        if failed:
            # A fallback-released card keeps its failed QA; it stays out of the library.
            results[j['id']]={'status':'skipped_qa_not_passed','formats':failed,
                'reason':'Celebrity card did not pass exact-file QA; only its dated fallback copy may be released.'}
            continue
        try:
            if not desktop.source_matches(store,j,expected.get(j['id'],{})):
                results[j['id']]={'status':'source_changed'};continue
            # No advance release or catch-up exception: mirror only exact files
            # already released through the normal dated route and timing gate.
            if not all(original_released(store,j,a,cfg) for a in assets):
                results[j['id']]={'status':'waiting_for_scheduled_delivery'};continue
            target=library_destination(store,j,cfg,dry_run)
            if not target:
                results[j['id']]={'status':'waiting_for_folder_identity'};continue
            dest,parent_id=target
            plans=[desktop.plan_file(store,j,a,dest,library=True,parent_id=parent_id,filename=filename(j,a)) for a in assets]
            plans=[p for p in plans if p]
            done=[]
            for body in plans:
                if dry_run:continue
                fresh=dd.get_job(store,j['id']);current_cfg=store.inputs()[1]
                if (not desktop.uploads_enabled(current_cfg)
                    or not current_cfg['desktop_delivery'].get('celebrity_library',{}).get('enabled')
                    or not desktop.accepted(store,fresh) or fresh['review_signature']!=body['signature']):
                    raise ValueError('Acceptance or feedback changed before celebrity library delivery')
                current_assets={a['asset_id']:a for a in dd.delivery_files(fresh)}
                a=current_assets[body['asset_id']]
                if not qa_passed(fresh,a):raise ValueError('Celebrity card QA no longer passed')
                if not original_released(store,fresh,a,current_cfg):raise ValueError('Scheduled original no longer current')
                if library_destination(store,fresh,current_cfg)!=(dest,parent_id):raise ValueError('Library destination changed')
                if not done:
                    delivery_notifications.notify_once(store,current_cfg,
                        'celebrity-library:'+dd.digest([[p['job'],p['slot'],p['sha256'],p['parent_id']] for p in plans]),
                        'Belle House · Upload starting',f"Celebrity library · {fresh['celebrity']['person']} · {len(plans)} files. Google Drive will sync them.")
                done.append(desktop.write_file(store,body))
            results[j['id']]={'status':'planned' if dry_run else 'handed_to_drive','changed_files':len(plans),'transfers':done,'folder':str(dest),'parent_id':parent_id}
        except (ValueError,OSError) as exc:
            results[j['id']]={'status':'blocked','reason':str(exc)}
            if not dry_run:
                delivery_notifications.notify_once(store,cfg,'celebrity-library-blocked:'+dd.digest([j['id'],str(exc)]),
                    'Belle House · Celebrity library needs attention','A library copy was held. The dated originals are unchanged.')
    return results

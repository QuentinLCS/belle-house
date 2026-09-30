#!/usr/bin/env python3
"""Deterministic delivery through the signed-in Google Drive desktop app.

launchd calls tick every minute. No AI, OAuth extraction, browser, paid calls or
connector writes. Local handoff is NOT a claim of remote upload verification.
"""
import argparse
import fcntl
import hashlib
import json
import os
import plistlib
import re
import shutil
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path
import automation_policy
import drive_delivery as dd
import delivery_schedule
import delivery_notifications
from folder_names import folder_names, perfume_folder_name

ITEM_ID='com.google.drivefs.item-id#S'
LABEL='com.quentin.belle-house-delivery'


def sha(path):
    h=hashlib.sha256()
    with Path(path).open('rb') as f:
        for block in iter(lambda:f.read(1024*1024),b''):h.update(block)
    return h.hexdigest()


def drive_id(path):
    try:
        return subprocess.check_output(['/usr/bin/xattr','-p',ITEM_ID,str(path)],stderr=subprocess.DEVNULL,timeout=15).decode().strip('\x00\n')
    except (subprocess.CalledProcessError,subprocess.TimeoutExpired) as exc:
        raise OSError('Google Drive file identity unavailable: '+str(path)) from exc


def init(c):
    delivery_schedule.init(c)
    c.executescript('''CREATE TABLE IF NOT EXISTS desktop_transfers(
      id TEXT PRIMARY KEY,job TEXT,slot TEXT,sha256 TEXT,signature TEXT,status TEXT,body TEXT,updated TEXT);
      CREATE TABLE IF NOT EXISTS desktop_slots(job TEXT,slot TEXT,transfer_id TEXT,PRIMARY KEY(job,slot));''')


def save_status(root,body):
    p=root/'data/state/desktop-delivery-status.json';p.parent.mkdir(parents=True,exist_ok=True)
    tmp=p.with_suffix('.tmp');tmp.write_text(json.dumps({'checked_at':dd.stamp(),**body},indent=2));tmp.replace(p)


def config_paths(cfg):
    d=cfg['desktop_delivery'];account=Path(d['account_root'])
    if account.name!='GoogleDrive-'+dd.EMAIL:raise ValueError('Personal Google Drive desktop account required')
    root=Path(d['delivery_root']);source=Path(d['source_workbook'])
    for p in (root,source):
        if not p.resolve().is_relative_to(account.resolve()):raise ValueError('Path leaves the personal Drive mount')
    if drive_id(root)!=dd.ROOT_ID:raise ValueError('Delivery root ID does not match Belle House')
    if drive_id(source)!=cfg['source_file_id']:raise ValueError('Source workbook ID changed')
    return root,source


def destination(job,cfg,id_reader=drive_id):
    d=cfg['desktop_delivery'];root=Path(d['delivery_root']);account=Path(d['account_root']).resolve()
    if not root.resolve().is_relative_to(account) or id_reader(root)!=dd.ROOT_ID:
        raise ValueError('Wrong Drive mount/root')
    route=job.get('route') or {}
    if route.get('level')!='perfume':raise ValueError('Perfume folder route is required')
    names=folder_names(datetime.fromisoformat(job['date']).date())+[perfume_folder_name(job,route.get('product_name'))]
    chain=d.get('verified_chains',{}).get(job['id'])
    if not chain or len(chain)!=5:raise ValueError('Five-level destination chain is not bound; prepare this route first')
    here=root
    for name,expected in zip(names,chain):
        if expected['name']!=name:raise ValueError('Destination name differs from the saved route')
        here=here/name
        if here.is_symlink() or not here.resolve().is_relative_to(root.resolve()) or not here.is_dir() or id_reader(here)!=expected['id']:
            raise ValueError(f'Destination missing, moved or renamed: {here}')
    if chain[-1]['id']!=route['id'] or chain[-2]['id']!=route['parent_id']:raise ValueError('Destination route changed')
    return here


def accepted(store,job):
    cfg=store.inputs()[1]
    with store.connect() as c:
        return dd.qa_ready(job) and (automation_policy.current(c,cfg,job) or job.get('approval_current') or dd.chat_authorized(c,job)) and dd.scope_current(c,job)


def old_slot(c,job,asset,library=False):
    slot=('library:' if library else '')+dd.asset_slot(asset)
    row=c.execute('SELECT t.* FROM desktop_slots s JOIN desktop_transfers t ON t.id=s.transfer_id WHERE s.job=? AND s.slot=?',(job['id'],slot)).fetchone()
    if row:
        if row['status'] not in ('handed_to_drive','cloud_verified'):raise ValueError('Prior desktop transfer needs reconciliation')
        return json.loads(row['body'])
    if library:return None # Never reuse the scheduled copy's receipt or file ID.
    previous=dd.replacement_for(c,job['id'],asset,job['route']['id'])
    if previous:
        body=previous[1]
        return {'destination_name':body['filename'],'sha256':body['sha256'],'remote_id':body['remote_id'],'legacy_transfer_id':previous[0]}
    return None



def readable_filename(asset, suffix):
    roles={'hero':'01-context','detail':'02-scent-studio','extra':'03-scent-photo',
           'notes':'04-scent-list','celebrity':'05-celebrity','video':'06-video','story':'07-still-story'}
    from collection_reuse import ELEMENTS
    roles.update({'collection-'+name:f'{i+1:02d}-element-'+name for i,name in enumerate(ELEMENTS)})
    role=asset['role'];profile=asset.get('export_profile',role)
    if role not in roles or not re.fullmatch(r'[a-z0-9-]+',profile):raise ValueError('Invalid role/format filename')
    dd.asset_slot(asset)  # Validate variant before it becomes a path component.
    variant='-with-'+asset['photo_variant'] if asset.get('photo_variant') else ''
    if asset.get('notes_product'):variant='-'+asset['notes_product']+variant
    return roles[role]+variant+' - '+format_label(profile)+suffix.lower()

def format_label(profile):
    labels={'collage-left':'Facebook - Collage left - 2x3','collage-wide':'Facebook - Collage top - 2x1','square':'Square - 1x1','feed':'Portrait - 3x4','feed-4x5':'Portrait - 4x5','story':'Story - 9x16','landscape':'Landscape - 16x9'}
    return labels.get(profile,profile)


def plan_file(store,j,a,dest,library=False,parent_id=None,filename=None):
    if library and (a['role']!='celebrity' or not parent_id):raise ValueError('Invalid celebrity library target')
    if filename and (not library or Path(filename).name!=filename or '/' in filename or '\\' in filename):raise ValueError('Invalid library filename')
    slot=('library:' if library else '')+dd.asset_slot(a)
    with store.connect() as c:
        old=old_slot(c,j,a,library=library)
        pending=c.execute("SELECT id FROM desktop_transfers WHERE job=? AND status IN ('reserved','needs_attention')",(j['id'],)).fetchone()
        if pending:raise ValueError('Unfinished local transfer; inspect it before continuing')
    source=(store.root/a['path']).resolve()
    if not source.is_relative_to((store.root/'outputs').resolve()) or source.suffix.lower() not in ('.png','.jpg','.jpeg','.mp4'):
        raise ValueError('Only current finished image/video exports may leave the project')
    if sha(source)!=a['file']['sha256']:raise ValueError('Source export changed')
    naming=store.inputs()[1].get('desktop_delivery',{}).get('readable_filenames',False)
    desired=filename or (readable_filename(a,source.suffix) if naming else None)
    rename_from=None
    if old:
        if library and (old.get('parent_id')!=parent_id or Path(old['destination']).parent!=dest):
            raise ValueError('Celebrity library route changed')
        path=dest/old['destination_name']
        if path.is_symlink() or not path.is_file():raise ValueError('Previously delivered file missing; no duplicate will be created')
        remote=drive_id(path)
        if old.get('remote_id') and remote!=old['remote_id']:raise ValueError('Existing file ID changed')
        if not old.get('remote_id'):raise ValueError('Prior new file has no recorded Drive ID yet')
        if sha(path)!=old['sha256']:raise ValueError('Existing Drive bytes changed outside this workflow')
        name=desired or old['destination_name']
        if old['sha256']==a['file']['sha256'] and name==old['destination_name']:return None
        if name!=old['destination_name']:
            rename_from=str(path);path=dest/name
            if path.exists():raise ValueError('Readable filename already exists; do not overwrite or duplicate')
    else:
        slug=re.sub(r'[^a-z0-9]+','-',j['product'].lower()).strip('-')
        name=desired or f"{j['date']}_{j['slot']}_{slug}_{a['role']}_{a.get('export_profile',a['role'])}{source.suffix.lower()}"
        path=dest/name;remote=None
        if path.exists():raise ValueError('Unrecorded destination file exists; reconcile instead of duplicating')
    return {'job':j['id'],'asset_id':a['asset_id'],'slot':slot,'sha256':a['file']['sha256'],
        'signature':j['review_signature'],'context':j['review_context'],'source':str(source),'destination':str(path),
        'destination_name':name,'rename_from':rename_from,'parent_id':parent_id if library else j['route']['id'],'remote_id':remote,'previous':old,'bytes':source.stat().st_size}


def write_file(store,body):
    token=dd.digest([body['job'],body['slot'],body['sha256'],body['parent_id'],body['destination_name']])
    with store.connect() as c:
        if c.execute('SELECT 1 FROM desktop_transfers WHERE id=?',(token,)).fetchone():raise ValueError('Transfer already exists; never retry a write blindly')
    staging=store.root/'data/state/desktop-staging'/token;staging.mkdir(parents=True,exist_ok=True)
    frozen=staging/'content';shutil.copyfile(body['source'],frozen)
    if sha(frozen)!=body['sha256']:raise ValueError('Source changed during snapshot')
    dest=Path(body['destination'])
    previous_path=Path(body.get('rename_from') or dest)
    if body['previous']:
        shutil.copyfile(previous_path,staging/'previous-content')
        if sha(staging/'previous-content')!=body['previous']['sha256']:raise ValueError('Destination changed during backup')
    with store.connect() as c:
        c.execute('BEGIN IMMEDIATE')
        if c.execute('SELECT 1 FROM desktop_transfers WHERE id=?',(token,)).fetchone():raise ValueError('Transfer already exists; never retry a write blindly')
        c.execute('INSERT INTO desktop_transfers VALUES(?,?,?,?,?,?,?,?)',(token,body['job'],body['slot'],body['sha256'],body['signature'],'reserved',json.dumps(body),dd.stamp()))
    try:
        if body.get('rename_from'):
            if dest.exists() or previous_path.is_symlink() or drive_id(previous_path)!=body['remote_id'] or sha(previous_path)!=body['previous']['sha256']:
                raise ValueError('Rename precondition changed; stop for reconciliation')
            # macOS renamex_np RENAME_EXCL rejects collisions atomically and
            # preserves the original File Provider inode and identity.
            import ctypes
            libc=ctypes.CDLL(None,use_errno=True)
            if libc.renamex_np(os.fsencode(previous_path),os.fsencode(dest),4)!=0:
                raise OSError(ctypes.get_errno(),'Exclusive delivery rename failed')
            if drive_id(dest)!=body['remote_id']:raise ValueError('Drive identity changed during rename')
            body['renamed_at']=dd.stamp()
        flags=os.O_WRONLY|os.O_NOFOLLOW|(0 if body['previous'] else os.O_CREAT|os.O_EXCL)
        fd=os.open(dest,flags,0o600)
        with os.fdopen(fd,'wb') as out, frozen.open('rb') as src:
            # Retain the existing file inode and Google Drive ID; no atomic replacement.
            if body['previous'] and drive_id(dest)!=body['remote_id']:raise ValueError('Drive file identity changed before write')
            shutil.copyfileobj(src,out);out.truncate();out.flush();os.fsync(out.fileno())
        if sha(dest)!=body['sha256']:raise ValueError('Destination readback differs')
        try:current_id=drive_id(dest)
        except OSError:current_id=None
        if body['remote_id'] and current_id!=body['remote_id']:raise ValueError('Drive file ID changed during replacement')
        body.update(remote_id=current_id,handed_at=dd.stamp(),verification='Local exact-byte readback only; Google Drive desktop manages cloud synchronization')
        with store.connect() as c:
            c.execute('UPDATE desktop_transfers SET status=?,body=?,updated=? WHERE id=?',('handed_to_drive',json.dumps(body),dd.stamp(),token))
            c.execute('INSERT OR REPLACE INTO desktop_slots VALUES(?,?,?)',(body['job'],body['slot'],token))
        return token
    except Exception:
        with store.connect() as c:c.execute("UPDATE desktop_transfers SET status='needs_attention',updated=? WHERE id=?",(dd.stamp(),token))
        raise


def reconcile_ids(store):
    with store.connect() as c:
        for row in c.execute("SELECT * FROM desktop_transfers WHERE status='handed_to_drive'").fetchall():
            body=json.loads(row['body'])
            if body.get('remote_id'):continue
            p=Path(body['destination'])
            try:remote=drive_id(p)
            except OSError:continue
            if sha(p)!=body['sha256']:continue
            body['remote_id']=remote
            c.execute('UPDATE desktop_transfers SET body=?,updated=? WHERE id=?',(json.dumps(body),dd.stamp(),row['id']))


def source_matches(store,job,live):
    if live.get('brief_revision')==job['brief_revision']:return True
    path=store.root/'data/state/delivery-source-reconciliations.json'
    records=json.loads(path.read_text()) if path.exists() else []
    return any(r.get('job')==job['id'] and r.get('old_revision')==job['brief_revision']
        and r.get('live_revision')==live.get('brief_revision') and r.get('signature')==job['review_signature']
        and r.get('basis') for r in records)


def tick(store,dry_run=False):
    queue,cfg=store.inputs();d=cfg.get('desktop_delivery',{})
    if not d.get('enabled') and not dry_run:return {'status':'disabled'}
    if not shutil.which('ffprobe'):
        return {'status':'blocked','reason':'Video inspection tool ffprobe is unavailable to the background worker; reinstall its LaunchAgent'}
    migration = store.root / 'data/state/folder-order-migration.json'
    if migration.exists() and json.loads(migration.read_text()).get('status') != 'completed':
        return {'status':'blocked','reason':'Folder naming migration needs completion or reconciliation'}
    month_migration = store.root / 'data/state/facebook-month-migration.json'
    if month_migration.exists() and json.loads(month_migration.read_text()).get('status') != 'completed':
        return {'status':'blocked','reason':'Facebook Posts month migration needs completion or reconciliation'}
    if not dry_run and not subprocess.run(['pgrep','-f','/Google Drive.app/Contents/MacOS/Google Drive'],capture_output=True).returncode==0:
        return {'status':'blocked','reason':'Google Drive desktop is not running'}
    root,source=config_paths(cfg)
    from read_schedule import read_schedule
    try:
        live=read_schedule(source,cfg) # read-only Posting Schedule; never save XLSM or execute macros
    except OSError as exc:
        # A File Provider hydration failure must hold date-bound campaigns,
        # not unrelated, independently verified reusable library assets.
        # Never fall back to a stale workbook for scheduled delivery.
        reconcile_ids(store)
        from category_delivery import sync as sync_categories
        try:category_library=sync_categories(store,cfg,dry_run=dry_run)
        except (ValueError,OSError) as library_error:category_library={'held':str(library_error)}
        return {'status':'partial','schedule':{'status':'read_failed','reason':str(exc)},
                'jobs':{'status':'held_schedule_unavailable'},
                'celebrity_library':{'status':'held_schedule_unavailable'},
                'category_library':category_library,
                'cloud_verification':'Local handoff only; see Google Drive desktop for sync completion'}
    expected={j['id']:j for j in live['jobs']}
    with store.connect() as c:
        c.execute('BEGIN IMMEDIATE')
        routes=json.loads((store.root/'data/state/folder-routes.json').read_text())['routes']
        for raw in queue['jobs']:
            j=store.decorate(c,raw,cfg,routes)
            r=automation_policy.evaluate(c,cfg,j)
            if r['accepted']:
                dd.authorize_scope(c,j,'policy_acceptance',cfg['automation_policy']['authorization_basis']);dd.enqueue(c,j)
    reconcile_ids(store)
    jobs=store.state()['jobs'];results={};chosen_day=None
    for j in sorted(jobs,key=lambda x:(x['date'],x['id'])):
        if not accepted(store,j):continue
        if not source_matches(store,j,expected.get(j['id'],{})):
            results[j['id']]={'status':'source_changed'};continue
        with store.connect() as c:when=delivery_schedule.eligibility(c,j,queue,cfg)
        if when['status']!='due':results[j['id']]=when;continue
        if chosen_day and chosen_day!=j['date']:continue # one posting-day batch per tick
        try:
            dest=destination(j,cfg)
            # Plan the entire set before any write. A malformed format cannot partially release a set.
            plans=[plan_file(store,j,a,dest) for a in dd.delivery_files(j)]
            plans=[p for p in plans if p]
        except (ValueError, OSError) as exc:
            # No writes have occurred: hold this set without starving unrelated days.
            results[j['id']]={'status':'held_preflight','reason':str(exc)}
            continue
        # An already delivered day must not consume this tick's daily batch.
        # Otherwise a still-valid onboarding exception starves every later day.
        if plans:chosen_day=j['date']
        done=[]
        for body in plans:
            if dry_run:continue
            fresh=dd.get_job(store,j['id']);current_cfg=store.inputs()[1]
            if not current_cfg.get('desktop_delivery',{}).get('enabled') or not accepted(store,fresh) or fresh['review_signature']!=body['signature']:
                raise ValueError('Acceptance or feedback changed before delivery')
            with store.connect() as c:
                if delivery_schedule.eligibility(c,fresh,store.inputs()[0],current_cfg)['status']!='due':raise ValueError('Delivery window closed')
            destination(fresh,current_cfg)
            if not done:
                delivery_notifications.notify_once(store,current_cfg,
                    'upload-start:'+dd.digest([[p['job'],p['slot'],p['sha256'],p['parent_id']] for p in plans]),
                    'Belle House · Upload starting',
                    f"{j.get('evidence',{}).get('product_name') or j['product']} · {len(plans)} files. Google Drive will sync them to the shared folder.")
            done.append(write_file(store,body))
        results[j['id']]={'status':'planned' if dry_run else 'handed_to_drive','changed_files':len(plans),'transfers':done,'timing':when}
    from celebrity_library import sync_library
    library=sync_library(store,cfg,expected,dry_run=dry_run)
    from category_delivery import sync as sync_categories
    try:category_library=sync_categories(store,cfg,dry_run=dry_run)
    except (ValueError,OSError) as exc:category_library={'held':str(exc)}
    return {'status':'dry_run' if dry_run else 'running','jobs':results,'celebrity_library':library,'category_library':category_library,'cloud_verification':'Local handoff only; see Google Drive desktop for sync completion'}


def install(store):
    probe=shutil.which('ffprobe')
    if not probe:raise ValueError('Install ffprobe before enabling background delivery')
    worker_path=os.pathsep.join(dict.fromkeys([str(Path(probe).resolve().parent),str(Path(probe).parent),'/usr/bin','/bin','/usr/sbin','/sbin']))
    path=Path.home()/'Library/LaunchAgents'/f'{LABEL}.plist';path.parent.mkdir(parents=True,exist_ok=True)
    log=store.root/'data/state/desktop-worker.log'
    payload={'Label':LABEL,'ProgramArguments':[sys.executable,str(store.root/'scripts/desktop_delivery.py'),'tick'],
        'WorkingDirectory':str(store.root),'StartInterval':60,'RunAtLoad':True,'ProcessType':'Background',
        'StandardOutPath':str(log),'StandardErrorPath':str(log),'EnvironmentVariables':{'PYTHONUNBUFFERED':'1','PATH':worker_path}}
    path.write_bytes(plistlib.dumps(payload));os.chmod(path,0o600)
    subprocess.run(['launchctl','bootout',f'gui/{os.getuid()}/{LABEL}'],capture_output=True)
    subprocess.run(['launchctl','bootstrap',f'gui/{os.getuid()}',str(path)],check=True,capture_output=True)
    return {'installed':str(path),'interval_seconds':60}


def main():
    from dashboard import Store
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('command',choices=['tick','check','install','status'])
    args=parser.parse_args();s=Store()
    with s.connect() as c:init(c)
    if args.command=='install':print(json.dumps(install(s)));return
    if args.command=='status':print((s.root/'data/state/desktop-delivery-status.json').read_text());return
    with (s.root/'data/state/desktop-delivery.lock').open('a') as lock:
        try:fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        except BlockingIOError:return
        try:
            save_status(s.root,{'status':'checking' if args.command=='check' else 'running','trigger':'read_only_check' if args.command=='check' else 'local_scheduled_worker'})
            result=tick(s,dry_run=args.command=='check')
        except Exception as exc:
            import traceback
            traceback.print_exc()  # Local worker log: identify the failed read without exposing file contents.
            result={'status':'blocked','reason':str(exc)}
        if args.command=='tick' and result.get('status')=='blocked':
            delivery_notifications.notify_once(s,s.inputs()[1],
                'upload-blocked:'+dd.digest(result.get('reason','')),
                'Belle House · Upload needs attention',
                'Delivery is paused by a check. Open the local studio for details.')
        save_status(s.root,result);print(json.dumps(result))



def delivery_summary(c,j):
    """Local staging is displayed separately from remote verification."""
    if not c.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='desktop_transfers'").fetchone():return {}
    rows=[]
    for a in dd.delivery_files(j):
        slot=dd.asset_slot(a)
        r=c.execute('SELECT t.* FROM desktop_slots s JOIN desktop_transfers t ON t.id=s.transfer_id WHERE s.job=? AND s.slot=?',(j['id'],slot)).fetchone()
        if r and a.get('file') and r['sha256']==a['file']['sha256']:
            rows.append(dict(r))
    if not rows:return {}
    return {'handed_to_drive':sum(r['status'] in ('handed_to_drive','cloud_verified') for r in rows),
        'cloud_verified':sum(r['status']=='cloud_verified' for r in rows),'status':'drive_sync',
        'files':[{'id':json.loads(r['body'])['remote_id'],'name':json.loads(r['body'])['destination_name']}
                 for r in rows if r['status']=='cloud_verified'],
        'note':'Released locally to Google Drive desktop; sync is handled by Google, without an AI run.'}


def verify_cloud(store,token,metadata):
    """Optional remote readback audit. Never called to perform a transfer."""
    m=metadata.get('structuredContent',metadata)
    with store.connect() as c:
        row=c.execute('SELECT * FROM desktop_transfers WHERE id=?',(token,)).fetchone()
        if not row or row['status'] not in ('handed_to_drive','cloud_verified'):raise ValueError('No completed desktop handoff')
        b=json.loads(row['body'])
        if not b.get('remote_id') or m.get('id')!=b['remote_id'] or m.get('trashed') or m.get('title',m.get('name'))!=b['destination_name'] or m.get('parent_ids',m.get('parents'))!=[b['parent_id']] or int(m.get('size') or 0)!=b['bytes']:
            raise ValueError('Cloud file metadata differs from handed-off file')
        b['cloud_readback']={'checked_at':dd.stamp(),'metadata':metadata,'basis':'Remote metadata ID/name/parent/size; local SHA256 is not claimed as a remote checksum'}
        c.execute("UPDATE desktop_transfers SET status='cloud_verified',body=?,updated=? WHERE id=?",(json.dumps(b),dd.stamp(),token))

if __name__=='__main__':main()

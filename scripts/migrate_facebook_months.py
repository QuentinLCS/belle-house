#!/usr/bin/env python3
"""Reconcile the existing Facebook Posts folder and rename months in place.

Explicit plan/apply only; no uploads, folder copies or workbook changes.
"""
import argparse
import fcntl
import json
from pathlib import Path
import re
import shutil
import sqlite3
from datetime import datetime, timezone
import desktop_delivery as desktop
from migrate_folder_order import exclusive_rename, mapped_path
from folder_names import MONTHS
from scent_categories import write_json

ROOT=Path(__file__).resolve().parents[1]
POSTS_ID='1tpknknlT_OKJ8E4RlufRzhCRbBBVcjrx'

def month_name(name):
    match=re.fullmatch(r'(\d{2}) - ([A-Za-z]+) (\d{4})',name)
    if not match:return None
    number,label,year=match.groups();n=int(number)
    if not 1<=n<=12 or MONTHS[n-1]!=label:raise ValueError('Invalid month name: '+name)
    return f'{year}-{number} - {label} {year}'

def plan(root=ROOT):
    cfg=json.loads((root/'config/workflow.json').read_text())
    base,_=desktop.config_paths(cfg);posts=base/'Facebook Posts'
    if posts.is_symlink() or not posts.is_dir() or desktop.drive_id(posts)!=POSTS_ID:
        raise ValueError('Facebook Posts must be the same verified former year folder')
    operations=[]
    for before in sorted(posts.iterdir()):
        name=month_name(before.name)
        if not name:continue
        if before.is_symlink() or not before.is_dir():raise ValueError('Month is not a directory')
        after=before.with_name(name)
        if after.exists():raise ValueError('Month rename collision: '+str(after))
        identity=desktop.drive_id(before)
        if not identity:raise ValueError('Missing month Drive ID')
        for chain in cfg['desktop_delivery']['verified_chains'].values():
            if chain[1]['name']==before.name and chain[1]['id']!=identity:raise ValueError('Month identity differs from saved chain')
        operations.append({'before':str(before),'final':str(after),'name':name,'id':identity,'parent_id':POSTS_ID,'inode':before.stat().st_ino})
    return operations

def apply(root=ROOT):
    from dashboard import Store
    store=Store(root);journal=root/'data/state/facebook-month-migration.json'
    with (root/'data/state/desktop-delivery.lock').open('a') as lock:
        fcntl.flock(lock,fcntl.LOCK_EX)
        saved=json.loads(journal.read_text()) if journal.exists() else {}
        if saved.get('status')=='completed':return saved
        if saved.get('status') not in (None,'preparing'):raise ValueError('Interrupted migration: reconcile journal before retry')
        operations=plan(root)
        with store.connect() as c:
            from scent_card_retirement import assert_migration_safe
            assert_migration_safe(c)
            if c.execute("SELECT 1 FROM desktop_transfers WHERE status IN ('reserved','needs_attention')").fetchone():raise ValueError('Uncertain transfers must be reconciled first')
        backup=root/'data/state/facebook-month-backup';backup.mkdir(exist_ok=False)
        for file in ['config/workflow.json','data/state/folder-routes.json']:
            shutil.copy2(root/file,backup/Path(file).name)
        with store.connect() as c,sqlite3.connect(backup/'dashboard.sqlite3') as target:c.backup(target)
        record={'status':'renaming','basis':'User requested Facebook Posts / YYYY-MM - Month YYYY','operations':operations,'completed':[]}
        write_json(journal,record)
        for op in operations:
            before=Path(op['before']);after=Path(op['final'])
            if desktop.drive_id(before)!=op['id'] or desktop.drive_id(before.parent)!=POSTS_ID or before.stat().st_ino!=op['inode']:raise ValueError('Month changed before rename')
            exclusive_rename(before,after)
            if desktop.drive_id(after)!=op['id'] or after.stat().st_ino!=op['inode']:raise ValueError('Month identity changed during rename')
            record['completed'].append(op['id']);write_json(journal,record)
        cfg=json.loads((root/'config/workflow.json').read_text());base=Path(cfg['desktop_delivery']['delivery_root']);by_id={op['id']:op for op in operations}
        for chain in cfg['desktop_delivery']['verified_chains'].values():
            if chain[0]['id']!=POSTS_ID:raise ValueError('Unexpected root identity in saved chain')
            chain[0]['name']='Facebook Posts'
            if chain[1]['id'] in by_id:chain[1]['name']=by_id[chain[1]['id']]['name']
        cfg['desktop_delivery'].pop('year_folder_aliases',None)
        cfg['folder_policy'].update(status='approved_2026-09-29_facebook_posts_year_month',hierarchy=['Facebook Posts','year_month','week','day','perfume'],month_format='YYYY-MM - Month YYYY',year_resolution='Year is encoded in month prefix and full week/day dates; weeks belong to Monday month/year')
        cfg['folder_policy']['example'][:2]=['Facebook Posts','2026-09 - September 2026']
        write_json(root/'config/workflow.json',cfg)
        # Reconcile receipt paths for both the former 2026 prefix and the observed rename.
        path_ops=list(operations)
        path_ops += [{**op,'before':str(base/'2026'/Path(op['before']).name)} for op in operations]
        count=0
        with store.connect() as c:
            for row in c.execute('SELECT id,body FROM desktop_transfers').fetchall():
                body=json.loads(row['body']);before=body.get('destination')
                if not before:continue
                after=mapped_path(before,path_ops)
                if before!=after:
                    body.setdefault('folder_renames',[]).append({'before':before,'after':after,'basis':record['basis']})
                    body['destination']=after
                    c.execute('UPDATE desktop_transfers SET body=? WHERE id=?',(json.dumps(body),row['id']));count+=1
        # Actual ID/path verification after rename; source/media decisions remain untouched.
        for op in operations:
            if desktop.drive_id(Path(op['final']))!=op['id']:raise ValueError('Final month ID mismatch')
        record.update(status='completed',completed_at=datetime.now(timezone.utc).isoformat(),receipts_reconciled=count,folder_ids_preserved=True)
        write_json(journal,record);return record

if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('command',choices=['plan','apply']);args=parser.parse_args()
    print(json.dumps(plan() if args.command=='plan' else apply(),indent=2))

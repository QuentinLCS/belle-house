#!/usr/bin/env python3
"""Explicit, ID-preserving day/slot renames; never run by the upload worker.

Run plan first, then apply. An interrupted apply holds delivery for reconciliation.
"""
import argparse
import ctypes
from datetime import date
import fcntl
import json
import os
from pathlib import Path
import shutil
import sqlite3
import sys
import desktop_delivery as desktop
import drive_delivery as dd
import scent_categories as sc
from folder_names import folder_names

ROOT=Path(__file__).resolve().parents[1]
SLOTS=('morning','midday','evening')


def ordered_name(key, route):
    number=SLOTS.index(key.split('--',1)[0].rsplit('-',1)[1])+1 if route.get('level')=='perfume' else date.fromisoformat(key).weekday()+1
    prefix=f'{number:02d} - '
    return route['name'] if route['name'].startswith(prefix) else prefix+route['name']


def mapped_path(value, operations):
    result=Path(value)
    # Original longest prefix first; each final path already contains all renames.
    for op in sorted(operations,key=lambda x:len(x['before']),reverse=True):
        before=Path(op['before'])
        if result==before or result.is_relative_to(before):
            return str(Path(op['final'])/result.relative_to(before))
    return str(result)


def plan(root=ROOT):
    cfg=json.loads((root/'config/workflow.json').read_text())
    base,_=desktop.config_paths(cfg)
    routes=json.loads((root/'data/state/folder-routes.json').read_text())['routes']
    operations=[]
    for key,r in routes.items():
        day=date.fromisoformat(key[:10]);parents=folder_names(day)[:3]
        if r.get('level')=='perfume':
            old_day=routes[key[:10]]['name'];before=base.joinpath(*parents,old_day,r['name'])
            final=base.joinpath(*parents,ordered_name(key[:10],routes[key[:10]]),ordered_name(key,r))
        else:
            before=base.joinpath(*parents,r['name']);final=base.joinpath(*parents,ordered_name(key,r))
        if before==final:continue
        if before.is_symlink() or not before.is_dir() or desktop.drive_id(before)!=r['id'] or desktop.drive_id(before.parent)!=r['parent_id']:
            raise ValueError('Source folder identity or parent mismatch: '+key)
        immediate=before.with_name(ordered_name(key,r))
        if immediate.exists():raise ValueError('Rename destination already exists: '+str(immediate))
        operations.append({'key':key,'id':r['id'],'parent_id':r['parent_id'],'before':str(before),'immediate':str(immediate),'final':str(final),'name':ordered_name(key,r),'inode':before.stat().st_ino})
    operations.sort(key=lambda x:len(Path(x['before']).parts),reverse=True)
    return operations


def exclusive_rename(before,after):
    libc=ctypes.CDLL(None,use_errno=True)
    if libc.renamex_np(os.fsencode(before),os.fsencode(after),4)!=0:
        raise OSError(ctypes.get_errno(),'Exclusive folder rename failed')


def apply(root=ROOT):
    from dashboard import Store
    store=Store(root)
    journal=root/'data/state/folder-order-migration.json'
    with (root/'data/state/desktop-delivery.lock').open('a') as lock:
        fcntl.flock(lock,fcntl.LOCK_EX)
        if journal.exists():
            saved=json.loads(journal.read_text())
            if saved.get('status')=='completed':return {'status':'already_completed'}
            raise ValueError('Interrupted migration: inspect journal; do not retry blindly')
        operations=plan(root)
        if not operations:return {'status':'nothing_to_rename'}
        with store.connect() as c:
            from scent_card_retirement import assert_migration_safe
            assert_migration_safe(c)
            if c.execute("SELECT 1 FROM desktop_transfers WHERE status IN ('reserved','needs_attention')").fetchone():
                raise ValueError('Resolve uncertain file transfers before renaming folders')
        # Backups before any mutation; original receipts and decisions stay recoverable.
        backup=root/'data/state/folder-order-backup';backup.mkdir(exist_ok=False)
        for p in ['config/workflow.json','data/state/folder-routes.json','scripts/folder_names.py','data/state/delivery-source-reconciliations.json']:
            target=backup/Path(p).name;shutil.copy2(root/p,target)
        with store.connect() as c,sqlite3.connect(backup/'dashboard.sqlite3') as target:c.backup(target)
        old_jobs={j['id']:j for j in store.state()['jobs']}
        record={'status':'renaming','basis':'Quentin requested chronological alphabetical folder order, 28 September 2026','operations':operations,'completed':[]}
        sc.write_json(journal,record)
        for op in operations:
            before=Path(op['before']);after=Path(op['immediate'])
            if desktop.drive_id(before)!=op['id'] or desktop.drive_id(before.parent)!=op['parent_id'] or before.stat().st_ino!=op['inode']:
                raise ValueError('Folder changed immediately before rename')
            exclusive_rename(before,after)
            if desktop.drive_id(after)!=op['id'] or after.stat().st_ino!=op['inode']:
                raise ValueError('Folder identity changed after rename')
            record['completed'].append(op['id']);sc.write_json(journal,record)
        for op in operations:
            if desktop.drive_id(Path(op['final']))!=op['id']:raise ValueError('Final route mismatch')
        cfg=json.loads((root/'config/workflow.json').read_text());routes=json.loads((root/'data/state/folder-routes.json').read_text())
        byid={o['id']:o for o in operations}
        for r in routes['routes'].values():
            if r['id'] in byid:
                r['name']=byid[r['id']]['name'];r['verified_at']=dd.stamp()
        for chain in cfg['desktop_delivery']['verified_chains'].values():
            for r in chain:
                if r['id'] in byid:r['name']=byid[r['id']]['name']
        policy=cfg['folder_policy'];policy.update(status='approved_2026-09-28_chronological_prefixes',day_format='NN - Weekday DD-MM-YYYY',perfume_format='NN - Slot - Resolved perfume name - DD-MM-YYYY',day_order='01 Monday through 07 Sunday',slot_order='01 Morning, 02 Midday, 03 Evening')
        policy['example'][3]='01 - Monday 28-09-2026';policy['example'][4]='01 - Morning - Dior Bois d’Argent - 28-09-2026'
        sc.write_json(root/'config/workflow.json',cfg);sc.write_json(root/'data/state/folder-routes.json',routes)
        shutil.copy2(root/'data/state/folder_names_ordered.py',root/'scripts/folder_names.py')
        with store.connect() as c:
            for row in c.execute('SELECT id,body FROM desktop_transfers').fetchall():
                body=json.loads(row['body']);old=body.get('destination')
                if old and mapped_path(old,operations)!=old:
                    new=mapped_path(old,operations)
                    body.setdefault('folder_renames',[]).append({'before':old,'after':new,'at':dd.stamp(),'basis':record['basis']})
                    body['destination']=new
                    c.execute('UPDATE desktop_transfers SET body=?,updated=? WHERE id=?',(json.dumps(body),dd.stamp(),row['id']))
        # A route rename changes delivery signatures, not visual QA. Preserve the
        # exact prior source reconciliation only when source/media context is equal.
        new_jobs={j['id']:j for j in store.state()['jobs']}
        rec_path=root/'data/state/delivery-source-reconciliations.json';records=json.loads(rec_path.read_text());extra=[]
        for r in records:
            old=old_jobs.get(r['job']);new=new_jobs.get(r['job'])
            if old and new and r.get('signature')==old['review_signature'] and new['review_signature']!=old['review_signature']:
                if old['review_context']!=new['review_context'] or old['evidence']!=new['evidence'] or old['route']['id']!=new['route']['id']:
                    raise ValueError('Source/media changed while renaming')
                extra.append({**r,'signature':new['review_signature'],'folder_rename_from_signature':old['review_signature'],'checked_at':dd.stamp(),'basis':r['basis']+' Same folder IDs, media and source context; numeric folder prefixes only.'})
        sc.write_json(rec_path,records+extra)
        record.update(status='completed',completed_at=dd.stamp(),renamed=len(operations),source_reconciliations=len(extra));sc.write_json(journal,record)
        return {'status':'completed','renamed':len(operations),'folder_ids_preserved':True}


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('command',choices=['plan','apply']);args=p.parse_args()
    print(json.dumps(plan() if args.command=='plan' else apply(),ensure_ascii=False,indent=2))

if __name__=='__main__':main()

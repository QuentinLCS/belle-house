"""Merge a complete, read-only Drive folder listing into local reference history.

Caller lists the configured folder and descendants through the personal connector,
finishes pagination, then saves {complete: true, folder_id: ..., files: [...]}.
This script never fetches media or marks a reference visually reviewed.
"""
import argparse
import json
from datetime import datetime, timezone
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]


def merge(previous, listing, folder_id):
    if listing.get('complete') is not True or listing.get('folder_id')!=folder_id:
        raise ValueError('Complete listing of the configured reference folder required; last good inventory preserved')
    files=listing['files']
    if len({f['id'] for f in files})!=len(files):raise ValueError('Duplicate file IDs in listing')
    before={f['id']:f for f in previous.get('files',[])}
    after=[];changed=[];added=[]
    for f in files:
        old=before.get(f['id'])
        fingerprint=[f.get(k) for k in ('title','mime_type','modified_time','size')]
        is_changed=old and old.get('fingerprint')!=fingerprint
        if not old:added.append(f['id'])
        elif is_changed:changed.append(f['id'])
        after.append({**f,'fingerprint':fingerprint,
            'visual_review':old.get('visual_review','pending') if old and not is_changed else 'pending'})
    return {'folder_id':folder_id,'checked_at':datetime.now(timezone.utc).isoformat(),
        'complete':True,'files':after,'changes':{'added':added,'changed':changed,
        'removed':[i for i in before if i not in {f['id'] for f in files}]},
        'note':'Metadata inventory only; inspect actual media before applying creative lessons.'}


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('listing',type=Path);args=p.parse_args()
    cfg=json.loads((ROOT/'config/workflow.json').read_text())['sourcing']['shared_drive_reference_folder']
    target=ROOT/cfg['cache'];old=json.loads(target.read_text()) if target.exists() else {}
    result=merge(old,json.loads(args.listing.read_text()),cfg['id'])
    target.parent.mkdir(parents=True,exist_ok=True)
    if old:(target.parent/'drive-reference-inventory.previous.json').write_text(json.dumps(old,indent=2)+'\n')
    tmp=target.with_suffix('.tmp');tmp.write_text(json.dumps(result,indent=2)+'\n');tmp.replace(target)
    print(json.dumps({'files':len(result['files']),**{k:len(v) for k,v in result['changes'].items()}}))


if __name__=='__main__':main()

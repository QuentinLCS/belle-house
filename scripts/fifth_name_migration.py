"""Read-only exact-ID rename planner. Execution belongs to the desktop worker.

Input records pair a retained upload receipt with an observed cloud file and a
current asset descriptor. Full parent inventories are mandatory for collisions.
The result is a proposal, never evidence of a completed cloud rename.
"""
import hashlib
import json
import re
from pathlib import PurePath
from drive_delivery import asset_slot
from desktop_delivery import readable_filename


def plan(records, inventories, root=None):
    by_parent = {}
    for folder in inventories:
        parent=folder['parent_id']
        if parent in by_parent or folder.get('complete') is not True:
            raise ValueError('Unique complete parent inventories required')
        by_parent[parent]=folder['files']
    result=[];ids=set();targets=set()
    for item in records:
        receipt=item['receipt'];remote=item['remote'];asset=item['asset'];parent=item['parent_id']
        rid=receipt.get('remote_id');digest=receipt.get('sha256')
        if (item.get('job') != receipt.get('job') or not receipt.get('job')
                or item.get('asset_slot') != receipt.get('slot')
                or asset_slot(asset) != receipt.get('slot')
                or (asset.get('file') or {}).get('sha256') != digest
                or not receipt.get('asset_id') or asset.get('asset_id') != receipt['asset_id']
                or item.get('suffix') != PurePath(receipt.get('destination_name','')).suffix):
            raise ValueError('Asset job, slot, identity, bytes and suffix must match original receipt')
        if not rid or rid in ids or not re.fullmatch(r'[0-9a-f]{64}',str(digest)):
            raise ValueError('Unique remote ID and exact receipt SHA256 required')
        if (remote.get('id') != rid or remote.get('parents') != [parent]
                or remote.get('name') != receipt.get('destination_name')
                or ('trashed' in remote and remote['trashed'] is not False)
                or receipt.get('parent_id') != parent or parent not in by_parent):
            raise ValueError('Exact cloud bytes, name and single-parent ancestry must match receipt')
        if remote.get('trashed') is not False or any(k in remote for k in ('md5Checksum','sha256Checksum')):
            from cloud_fetch_evidence import verify
            proof=verify(root,item.get('authenticated_fetch'),remote_id=rid,parent_id=parent,
                         name=remote['name'],sha256=digest,size=receipt.get('bytes'))
            if ('md5Checksum' in remote and remote['md5Checksum']!=proof['observed_download_md5']
                    or 'sha256Checksum' in remote and remote['sha256Checksum']!=digest):
                raise ValueError('Present metadata checksum contradicts fetched bytes')
            if 'size' in remote and int(remote['size'])!=proof['size']:
                raise ValueError('Observed metadata size differs from raw fetch')
        readback=item.get('byte_readback') or {}
        if (readback.get('remote_id') != rid or readback.get('parent_id') != parent
                or readback.get('sha256') != digest or not readback.get('checked_at')
                or readback.get('method') not in {'cloud_download', 'desktop_mount_readback'}):
            raise ValueError('Exact observed file bytes must bind cloud identity separately from metadata')
        members=[x for x in by_parent[parent] if x.get('id') == rid]
        if len(members)!=1 or members[0] != remote:
            raise ValueError('Observed cloud member differs from complete parent inventory')
        target=readable_filename({**asset,'delivery_naming_revision':'five-photos-r1'},item['suffix'])
        key=(parent,target)
        if key in targets or any(x.get('name')==target and x.get('id')!=rid for x in by_parent[parent]):
            raise ValueError('Destination name collision; no replacement or merge allowed')
        ids.add(rid);targets.add(key)
        if target != remote['name']:
            result.append({'remote_id':rid,'parent_id':parent,'old_name':remote['name'],
                           'new_name':target,'sha256':digest,'operation':'rename_same_id',
                           'required_readback':['id','parents','name','observed_byte_sha256'],
                           'job':item['job'],'asset_slot':item['asset_slot']})
    return {'revision':'fifth-name-migration-plan-r1','status':'dry_run_only',
            'source_sha256':hashlib.sha256(json.dumps({'records':records,'inventories':inventories},sort_keys=True).encode()).hexdigest(),
            'operations':result,'executor':'desktop_delivery_only','historical_receipts':'preserve_unchanged'}

"""Explicit prepared replacement of a completed historical transfer, never retry.

The default identity and collision refusal remain unchanged. A single pinned
manifest exception may restore old content over a different current receipt.
"""
import copy
import json
import drive_delivery as dd
REVISION='explicit-prepared-transfer-successor-r1'
KEYS={'revision','base_token','historical_body_digest','current_transfer_id','current_receipt_digest','plan_digest'}
def require(v,msg):
    if not v:raise ValueError(msg)
def base_token(body):
    return dd.digest([body['job'],body['slot'],body['sha256'],body['parent_id'],body['destination_name']])
def plan_digest(body):
    return dd.digest({k:v for k,v in body.items() if k not in ('prepared_delivery','transfer_successor','phase')})
def planned_transfer_token(body, successor=None):
    """Pure shared identity for worker, launcher, progress and cloud expectations."""
    base=base_token(body)
    if body.get('retained_aborted_successor') is not None:
        require(successor is None and not body.get('prepared_delivery') and not body.get('transfer_successor'),'Mixed successor protocols forbidden')
        return planned_aborted_token(body,body['retained_aborted_successor'])
    if successor is None:return base
    require(isinstance(successor,dict) and set(successor)==KEYS and successor['revision']==REVISION,'Invalid explicit successor descriptor')
    require(all(isinstance(successor[k],str) and len(successor[k])==64 and all(c in '0123456789abcdef' for c in successor[k]) for k in KEYS-{'revision'}),'Invalid successor digests')
    require(successor['base_token']==base and successor['plan_digest']==plan_digest(body),'Successor differs from exact prepared plan')
    require(body.get('previous') and body['previous'].get('sha256')!=body['sha256'] and body.get('signature'),'Successor requires different current content and exact signature')
    require(successor['current_transfer_id']!=base,'Cannot retry same historical transfer')
    require(dd.digest(body['previous'])==successor['current_receipt_digest'],'Current previous receipt differs')
    return dd.digest([REVISION,base,successor['historical_body_digest'],successor['current_transfer_id'],successor['current_receipt_digest'],body['signature'],successor['plan_digest']])
def descriptor_for(manifest,body):
    values=manifest.get('transfer_successors',[])
    require(isinstance(values,list) and len(values)<=1,'Only one explicitly scoped successor is supported')
    matches=[v for v in values if v.get('base_token')==base_token(body)]
    require(len(matches)<=1,'Duplicate successor')
    if not matches:return None
    planned_transfer_token(body,matches[0]);return copy.deepcopy(matches[0])
def validate_manifest_successors(manifest):
    values=manifest.get('transfer_successors',[])
    require(isinstance(values,list) and len(values)<=1,'Only one explicitly scoped successor is supported')
    plans=[p for item in manifest['jobs'] for p in item['plans']]
    for value in values:
        require(isinstance(value,dict),'Invalid successor descriptor')
        matches=[p for p in plans if base_token(p)==value.get('base_token')]
        require(len(matches)==1,'Successor must bind exactly one planned file')
        planned_transfer_token(matches[0],value)
def write_transfer_token(store,body,c):
    """Validate current DB ownership and live prepared authority before reserving."""
    from desktop_name_migration import effective_receipt,require_current_identity_owner
    if body.get('seasonal_graphic'):
        from desktop_seasonal_graphic import guard_write
        guard_write(store,body)
    if body.get('generated_master'):
        from desktop_generated_master import reserve
        reserve(store,body,c)
    successor=body.get('transfer_successor');base=base_token(body)
    if body.get('retained_aborted_successor') or (body.get('retained_final_replacement') and base==ABORTED_BASE_TOKEN):
        return retained_aborted_write_token(store,body,c)
    if successor is None:return base
    require(body.get('prepared_delivery'),'Successor requires prepared delivery authority')
    from desktop_prepared_delivery import check_authority
    check_authority(store,body)
    token=planned_transfer_token(body,successor)
    historic=c.execute('SELECT * FROM desktop_transfers WHERE id=?',(base,)).fetchone()
    require(historic and historic['status']=='cloud_verified','Historical collision must be completed and cloud verified')
    old=json.loads(historic['body'])
    require(dd.digest(old)==successor['historical_body_digest'],'Historical receipt changed')
    require(historic['job']==body['job'] and historic['slot']==body['slot'] and historic['sha256']==body['sha256'] and base_token(old)==base,'Historical transfer identity differs')
    require(old.get('remote_id')==body.get('remote_id') and bool(body.get('remote_id')),'Historical collision belongs to another remote file')
    slot=c.execute('SELECT transfer_id FROM desktop_slots WHERE job=? AND slot=?',(body['job'],body['slot'])).fetchone()
    require(slot and slot[0]==successor['current_transfer_id'],'Current slot owner changed')
    current=c.execute('SELECT * FROM desktop_transfers WHERE id=?',(slot[0],)).fetchone()
    require(current and current['status']=='cloud_verified' and current['job']==body['job'] and current['slot']==body['slot'],'Current predecessor must be cloud verified')
    effective=effective_receipt(c,current['id'],json.loads(current['body']))
    require(current['sha256']==body['previous']['sha256'] and dd.digest(effective)==successor['current_receipt_digest'] and effective==body['previous'],'Current predecessor receipt changed')
    require(all(effective.get(k)==body.get(k) for k in ('remote_id','parent_id','destination','destination_name')),'Replacement route changed')
    require_current_identity_owner(c,current['id'],body['remote_id'])
    require(not c.execute('SELECT 1 FROM desktop_transfers WHERE id=?',(token,)).fetchone(),'Successor already exists; never retry blindly')
    return token


ABORTED_REVISION='retained-aborted-prewrite-successor-r1'
# This exception covers the single attended, proven unchanged prewrite abort.
# Other collisions continue to use the existing fail-closed identity policy.
ABORTED_BASE_TOKEN='b183fb3e8d3416dbb78a995f89487f715ada0bb6e95ffc750ecf1d1efa86d5cc'
ABORTED_FACTS=('job','slot','asset_id','sha256','signature','context','source','destination','destination_name','parent_id','remote_id','previous','bytes','rename_from')
ABORTED_KEYS={'revision','base_token','historical_body_digest','current_transfer_id','current_receipt_digest','manifest_sha256','acceptance_sha256','reconciliation','plan_digest'}

def aborted_plan_digest(body):
    return dd.digest({k:body.get(k) for k in ABORTED_FACTS})

def planned_aborted_token(body,descriptor):
    require(isinstance(descriptor,dict) and set(descriptor)==ABORTED_KEYS and descriptor['revision']==ABORTED_REVISION,'Invalid retained aborted successor descriptor')
    require(descriptor['base_token']==base_token(body)==ABORTED_BASE_TOKEN,'Unscoped aborted transfer collision')
    require(descriptor['plan_digest']==aborted_plan_digest(body) and descriptor['current_receipt_digest']==dd.digest(body.get('previous')), 'Aborted successor differs from exact preimage/plan')
    require(all(isinstance(descriptor[k],str) and len(descriptor[k])==64 and all(ch in '0123456789abcdef' for ch in descriptor[k]) for k in ABORTED_KEYS-{'revision','reconciliation'}),'Invalid aborted successor digests')
    marker=body.get('retained_final_replacement') or {}
    require(marker.get('manifest',{}).get('sha256')==descriptor['manifest_sha256'] and marker.get('acceptance',{}).get('sha256')==descriptor['acceptance_sha256'], 'Aborted successor belongs to another registered seal')
    reconciliation=descriptor['reconciliation'];require(isinstance(reconciliation,dict) and set(reconciliation)=={'path','sha256'} and isinstance(reconciliation['sha256'],str) and len(reconciliation['sha256'])==64,'Invalid reconciliation pin')
    return dd.digest([ABORTED_REVISION,descriptor['base_token'],descriptor['historical_body_digest'],descriptor['current_transfer_id'],descriptor['current_receipt_digest'],descriptor['manifest_sha256'],descriptor['acceptance_sha256'],reconciliation,descriptor['plan_digest']])

def retained_aborted_write_token(store,body,c):
    from desktop_name_migration import effective_receipt,require_current_identity_owner
    from desktop_retained_final_replacements import aborted_prewrite_descriptor
    require(body.get('retained_final_replacement') and not body.get('prepared_delivery') and not body.get('transfer_successor'), 'Aborted successor requires sole retained continuation authority')
    base=base_token(body);require(base==ABORTED_BASE_TOKEN, 'Only the exact attended abort is eligible')
    historical=c.execute('SELECT * FROM desktop_transfers WHERE id=?',(base,)).fetchone()
    require(historical and historical['status']=='aborted_unchanged','Historical collision is not an attended unchanged abort')
    old=json.loads(historical['body'])
    require(old.get('phase')=='reserved' and old.get('recovery',{}).get('outcome')=='no_destination_change' and 'dest_inode' not in old and 'written_at' not in old and 'handed_at' not in old,'Aborted predecessor entered or may have entered writing')
    require(all(old.get(k)==body.get(k) for k in ABORTED_FACTS),'Aborted predecessor differs from exact new file/source/QA/route/preimage')
    slot=c.execute('SELECT transfer_id FROM desktop_slots WHERE job=? AND slot=?',(body['job'],body['slot'])).fetchone();require(slot,'Current preimage owner absent')
    current=c.execute('SELECT * FROM desktop_transfers WHERE id=?',(slot[0],)).fetchone()
    require(current and current['status']=='cloud_verified' and current['job']==body['job'] and current['slot']==body['slot'], 'Current preimage must remain cloud verified')
    effective=effective_receipt(c,current['id'],json.loads(current['body']))
    require(effective==body['previous'] and current['sha256']==body['previous']['sha256'] and all(effective.get(k)==body.get(k) for k in ('remote_id','parent_id','destination','destination_name')), 'Current aborted preimage/route changed')
    require_current_identity_owner(c,current['id'],body['remote_id'])
    descriptor=aborted_prewrite_descriptor(store,body,dict(historical),current['id'])
    require(descriptor['historical_body_digest']==dd.digest(old) and descriptor['current_receipt_digest']==dd.digest(effective), 'Authenticated descriptor differs from actual receipts')
    if body.get('retained_aborted_successor') is not None:require(body['retained_aborted_successor']==descriptor, 'Aborted successor descriptor changed')
    token=planned_aborted_token(body,descriptor)
    for row in c.execute('SELECT id,body FROM desktop_transfers'):
        receipt=json.loads(row['body']);require(isinstance(receipt,dict),'Malformed transfer receipt during successor history check')
        sibling=receipt.get('retained_aborted_successor') or {}
        same_base=all(k in receipt for k in ('job','slot','sha256','parent_id','destination_name')) and base_token(receipt)==base
        require(not (row['id']==token or (row['id']!=base and same_base) or (isinstance(sibling,dict) and sibling.get('base_token')==base)), 'Prior aborted successor exists; attended reconciliation required, never retry under another seal')
    # Journal the deterministic proof in the new body; no existing row is changed.
    body['retained_aborted_successor']=copy.deepcopy(descriptor)
    return token

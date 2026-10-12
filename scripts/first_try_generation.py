"""One-attempt ordinary dispatch backed by root's retained attempt registry.
Historical bound request verification never calls this gate.
"""
import json
from pathlib import Path
from first_try_delivery import pin
REVISION='first-try-workflow-r1'
# Additional generation only: request_id hashes the request without the contract's own
# authority pin (image_request.request_identity), so that authority can name its exact id.
IDENTITY_FIELD='additional_generation_request_identity'
IDENTITY_REVISION='authority-excluded-request-id-r1'

def additional_authority(root,descriptor,d):
    """Pinned explicit-additional-generation-r1 authority for exactly this job/role."""
    a=json.loads(pin(root,descriptor).read_text())
    if (a.get('revision')!='explicit-additional-generation-r1' or a.get('job')!=d['job'] or a.get('role')!=d['role'] or a.get('explicit_user_request') is not True or a.get('additional_attempts')!=1 or not a.get('request_id') or not str(a.get('authorization_basis','')).strip()):raise ValueError('Exact one-request additional generation authority required')
    return a

def require_new(d,root,request_id=None,preparing=False):
    if d.get('first_try_workflow_revision')!=REVISION:raise ValueError('Fresh ordinary production requires first-try-workflow-r1')
    marked=IDENTITY_FIELD in d
    if marked and d[IDENTITY_FIELD]!=IDENTITY_REVISION:raise ValueError('Unsupported additional generation request identity')
    p=Path(root)/'data/state/first-try-generation-attempts.json'
    registry=json.loads(p.read_text()) if p.is_file() else {'revision':'first-try-generation-attempts-r1','attempts':[]}
    if registry.get('revision')!='first-try-generation-attempts-r1' or not isinstance(registry.get('attempts'),list):raise ValueError('Invalid retained first-try attempt registry')
    rows=[a for a in registry['attempts'] if a.get('job')==d['job'] and a.get('role')==d['role']]
    ids=[a.get('request_id') for a in rows]
    if len(ids)!=len(set(ids)) or any(not i for i in ids):raise ValueError('Ambiguous retained photograph attempts')
    current=[a for a in rows if a.get('request_id')==request_id] if request_id else []
    previous=[a for a in rows if a not in current]
    if previous or marked:
        descriptor=d.get('additional_generation_authorization')
        if not descriptor:raise ValueError('Photograph already attempted, including unsuccessful/uncertain calls; explicit further user request required')
        if not marked:raise ValueError('Additional generation requires '+IDENTITY_FIELD+' '+IDENTITY_REVISION)
        a=additional_authority(root,descriptor,d)
        if request_id and a['request_id']!=request_id:raise ValueError('Additional authority names another request')
        if any(x.get('request_id')==a['request_id'] for x in previous):raise ValueError('Additional generation authority already consumed')
    # Preparation may precede root's registration; any existing row must still be the unattempted one.
    if request_id and not (preparing and not current):
        if len(current)!=1 or current[0].get('status')!='authorized':raise ValueError('Root must register exactly one unattempted dispatch before preflight; attempted/uncertain calls cannot replay')
    return {'revision':REVISION,'automatic_retry':False,'attempt_limit':1}

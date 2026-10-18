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

# AGENTS r140: a master that failed its identity gate is regenerated without a new user request, at most
# MAX_GATE_ATTEMPTS attempts per photograph counting the attempt that started the chain.
GATE_REGENERATION='identity-gate-regeneration-r1'
MAX_GATE_ATTEMPTS=3
GATE_KEYS={'revision','job','role','request_id','failed_gate','previous_authorization','attempt','basis'}

def gate_regeneration(root,a,d):
    """One more attempt for exactly this job/role, earned by the failed gate of the attempt just before it."""
    if set(a)!=GATE_KEYS or a['job']!=d['job'] or a['role']!=d['role'] or not a['request_id'] or not str(a['basis']).strip() or type(a['attempt']) is not int:
        raise ValueError('identity-gate-regeneration-r1 needs exactly: '+', '.join(sorted(GATE_KEYS)))
    import identity_gate
    from image_request import verify_chain
    if d.get('print_orientation_revision') not in identity_gate.PRINT_REVISIONS:
        raise ValueError('A gate regeneration stays print-marked (print-orientation-r1 or r2), so its own result is gated too')
    gate=identity_gate.load(a['failed_gate'],root)
    if gate['status']!='fail' or (gate['job'],gate['role'])!=(d['job'],d['role']):
        raise ValueError('Regeneration needs a failed identity gate of this photograph')
    previous=verify_chain(Path(root)/gate['binding']['path'],root=root)
    if previous['request_id']!=gate['request_id'] or previous['master_sha256']!=gate['master_sha256']:
        raise ValueError('The failed gate does not belong to its verified attempt')
    if not identity_gate.required(previous['contract']):
        raise ValueError('Only a print-marked attempt earns an automatic gate regeneration')
    pinned=previous['contract'].get('additional_generation_authorization')
    if a['previous_authorization']!=pinned:
        raise ValueError("Pin the failed attempt's own authority exactly (null when it was a first try)")
    prior=1
    if pinned is not None:
        p=json.loads(pin(root,pinned).read_text())
        if p.get('request_id')!=gate['request_id']:raise ValueError('The previous authority names another request')
        prior=p['attempt'] if p.get('revision')==GATE_REGENERATION else 1
    if a['attempt']!=prior+1 or a['attempt']>MAX_GATE_ATTEMPTS:
        raise ValueError(f'Identity-gate regeneration allows at most {MAX_GATE_ATTEMPTS} attempts per photograph; hold the slot and report it')
    return {**a,'_failed_request_id':gate['request_id']}

RESOLVED=('completed','cancelled_unattempted','cancelled_before_call')

def unreconciled(row):
    """Any attempt whose outcome is not settled: an unattempted grant, an attempted or uncertain call, a failure with
    no recorded reconciliation, or any unknown status."""
    status=row.get('status')
    return status not in RESOLVED and not (status=='failed' and str(row.get('reconciliation') or '').strip())

def gate_bounds(root,a,descriptor,previous,current):
    """Registry evidence keeps automatic regeneration linear and bounded: the failed attempt is completed, no other
    attempt of the photograph is open, the failed attempt has no other regeneration, and the registered row pins
    this exact authority."""
    import identity_gate
    if not any(x.get('request_id')==a['_failed_request_id'] and x.get('status')=='completed' for x in previous):
        raise ValueError('Regenerate only after the failed attempt is recorded completed in the registry')
    if any(unreconciled(x) for x in previous):
        raise ValueError('Reconcile or cancel every open or uncertain attempt of this photograph before a gate regeneration')
    for x in previous:
        if not x.get('authority'):continue
        o=json.loads(pin(root,x['authority']).read_text())
        if o.get('revision')==GATE_REGENERATION and identity_gate.load(o['failed_gate'],root)['request_id']==a['_failed_request_id']:
            raise ValueError('This failed attempt already has its one regeneration')
    if current and current[0].get('authority')!=descriptor:
        raise ValueError('Register a gate regeneration with its exact authority pin')

def additional_authority(root,descriptor,d):
    """Pinned explicit-additional-generation-r1 authority for exactly this job/role, or an r140 gate regeneration."""
    a=json.loads(pin(root,descriptor).read_text())
    if a.get('revision')==GATE_REGENERATION:return gate_regeneration(root,a,d)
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
        if not request_id:
            # The early preparation check runs before the request id exists: the authority's own registered, unattempted
            # row is this request, not a prior attempt (root may register before or after preparing).
            current=[x for x in previous if x.get('request_id')==a['request_id'] and x.get('status')=='authorized']
            previous=[x for x in previous if x not in current]
        if any(x.get('request_id')==a['request_id'] for x in previous):raise ValueError('Additional generation authority already consumed')
        if a.get('revision')==GATE_REGENERATION:
            gate_bounds(root,a,descriptor,previous,current)
    # Preparation may precede root's registration; any existing row must still be the unattempted one.
    if request_id and not (preparing and not current):
        if len(current)!=1 or current[0].get('status')!='authorized':raise ValueError('Root must register exactly one unattempted dispatch before preflight; attempted/uncertain calls cannot replay')
    return {'revision':REVISION,'automatic_retry':False,'attempt_limit':1}

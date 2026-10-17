"""Root-enrolled technical availability proof; never an inferred quality pass."""
import json,time
from contextvars import ContextVar
from contextlib import contextmanager
from pathlib import Path
from datetime import datetime
import first_try_delivery as first
from desktop_prepared_delivery import require

REVISION='first-try-cleanup-completion-r1'
ENROLLMENT='data/state/first-try-cleanup-completion.json'
from photo_family_partial import PROFILES

_PIN_CACHE=ContextVar('first_try_cleanup_pin_cache',default=None)

@contextmanager
def pin_scope():
    """Only one cleanup call may share exact, freshly verified receipt hashes."""
    token=_PIN_CACHE.set({})
    try:yield
    finally:_PIN_CACHE.reset(token)

def pinned(root,descriptor):
    cache=_PIN_CACHE.get()
    if cache is None:return first.pin(root,descriptor)
    require(isinstance(descriptor,dict) and isinstance(descriptor.get('path'),str) and isinstance(descriptor.get('sha256'),str),'Exact input descriptor required')
    original=Path(descriptor['path']);original=original if original.is_absolute() else Path(root)/original
    require(not original.is_symlink(),'Symlinked receipt input')
    path=original.resolve();stat=path.stat()
    identity=(stat.st_dev,stat.st_ino,stat.st_size,stat.st_mtime_ns,stat.st_ctime_ns)
    key=(str(path),descriptor['sha256'])
    if cache.get(key)==identity:return path
    checked=first.pin(root,descriptor);after=checked.stat()
    require(identity==(after.st_dev,after.st_ino,after.st_size,after.st_mtime_ns,after.st_ctime_ns),'Receipt changed during verification')
    cache[key]=identity
    return checked

def binding(store,job,transfers,cfg,raw):
    path=store.root/ENROLLMENT
    if not path.exists():return None
    require(not path.is_symlink(),'Symlinked cleanup enrollment')
    enrolled=json.loads(path.read_text())
    require(enrolled.get('revision')==REVISION,'Invalid cleanup completion enrollment')
    record=enrolled.get('jobs',{}).get(job)
    if record is None:return None
    from output_archive import fingerprint,digest
    before=fingerprint(store,job)
    require(not (store.root/'data/state/first-try-delivery-pending.json').exists(),'Pending first-try production enrollment must be reconciled before cleanup')
    require(record.get('root_registered') is True and record.get('no_active_production') is True and record.get('quality_pass_claimed') is False,'Root technical completion required')
    first.authority(store.root,record['authorization'])
    plan=json.loads(pinned(store.root,record['required_slot_plan']).read_text())
    require(plan.get('revision')==REVISION and plan.get('job')==job and plan.get('complete_required_membership') is True,'Complete independent required-slot plan required')
    require(plan.get('source_row')==raw.get('source_row') and plan.get('brief_revision')==raw.get('brief_revision'),'Cleanup source plan changed')
    require(plan.get('review_sha256')==first.desktop.sha(store.root/f'data/state/reviews/{job}.json'),'Cleanup review plan changed')
    j,current_cfg=first.current_job(store,job)
    require(cfg==current_cfg,'Cleanup config changed')
    members=plan.get('members');require(isinstance(members,list) and members,'Required slots missing')
    byslot={x['slot']:x for x in members};require(len(byslot)==len(members),'Duplicate required slots')
    from photo_set import required_roles,workflow_fields
    evidence=store.evidence(job)
    roles=list(required_roles(raw,evidence,cfg))
    require(set(roles).issubset(plan.get('required_roles',[])),'Required photographs omitted')
    alias_slots=set()
    for role in roles:
        prefix=role
        if role=='detail' and (workflow_fields(raw) or workflow_fields(evidence)):
            # First-try exports retain studio; delivery names it as the detail slot.
            studio=any(s.startswith('studio:') for s in byslot)
            require(not (studio and any(s.startswith('detail:') for s in byslot)),'Competing detail and studio slots')
            if studio:
                prefix='studio';alias_slots={'studio:'+p for p in PROFILES}
        require(all(prefix+':'+profile in byslot for profile in PROFILES),'Required ordinary format omitted')
    from product_types import list_cards_required
    if list_cards_required(raw):
        for role in roles:
            variant='studio' if role=='detail' else role.replace('_','-')
            cards=[s for s in byslot if s.startswith('notes:square:with-'+variant) and (s=='notes:square:with-'+variant or s[len('notes:square:with-'+variant):].startswith(':'))]
            require(len([s for s in cards if ':layout-square-surround-r1' not in s])==1 and len([s for s in cards if ':layout-square-surround-r1' in s])==1,'Required perfume card layouts omitted')
    for role in set(plan['required_roles'])-set(roles)-{'notes'}:
        required=plan.get('role_profiles',{}).get(role)
        require(isinstance(required,list) and required and all(role+':'+p in byslot for p in required),'Planned additional role omitted')
    # Authority, slot plan and immutable evidence must survive output removal.
    retained=[]
    for descriptor in [record['authorization'],record['required_slot_plan'],*record.get('retained_evidence',[])]:
        p=pinned(store.root,descriptor)
        require(not p.is_relative_to((store.root/'outputs').resolve()),'Required evidence remains in removable outputs')
        retained.append(descriptor)
    with store.connect() as c:
        require(not c.execute("SELECT 1 FROM desktop_transfers WHERE job=? AND status IN ('reserved','needs_attention')",(job,)).fetchone(),'Unresolved delivery')
        require(not c.execute('SELECT 1 FROM events WHERE job=? AND handled IS NULL',(job,)).fetchone(),'Active production feedback')
        worker=c.execute('SELECT body FROM worker WHERE job=?',(job,)).fetchone()
        if worker:require(json.loads(worker['body']).get('status') not in ('running','generating','rendering','working','reserved'),'Active production worker')
        from desktop_name_migration import effective_receipt
        receipts={t['slot']:t for t in transfers}
        require(len(receipts)==len(transfers),'Duplicate current receipt slots')
        expected=[];matched=[];defects=[];technical=False
        for slot,m in byslot.items():
            t=receipts.get(slot);require(t is not None and t['status']=='cloud_verified' and t['sha256']==m['sha256'],'Every required slot needs exact cloud bytes')
            body=effective_receipt(c,t['id'],json.loads(t['body']))
            source=(store.root/m['path']).resolve()
            require(source.is_relative_to((store.root/'outputs').resolve()) and not (store.root/m['path']).is_symlink() and source.is_file() and first.desktop.sha(source)==m['sha256'],'Expected output changed')
            require(body.get('job')==job and body.get('slot')==slot and body.get('sha256')==m['sha256'] and Path(body.get('source','')).resolve()==source and body.get('signature')==t['signature'] and body.get('remote_id') and body.get('parent_id')==j['route']['id'] and body.get('destination') and body.get('cloud_readback'),'Exact owned cloud receipt required')
            marker=body.get('first_try_delivery')
            require(slot not in alias_slots or marker,'Studio alias requires first-try delivery')
            if marker:
                first.check_authority(store,body);require(body.get('quality_pass_claimed') is False,'First-try quality claim changed')
                for d in (marker['manifest'],marker['authorization']):
                    require(not pinned(store.root,d).is_relative_to((store.root/'outputs').resolve()),'Delivery proof would be removed')
                    retained.append(d)
                technical=True;defects.extend(body.get('known_defects',[]))
            else:require(t['signature']==m.get('review_signature'),'Baseline current receipt signature differs')
            expected.append({'slot':slot,'path':m['path'],'sha256':m['sha256'],'transfer_id':t['id']});matched.append(t)
    require(fingerprint(store,job)==before,'Current production changed')
    return {'review_signature':digest(expected),'expected_files':expected,'expected_files_sha256':digest(expected),'transfers':matched,'required_roles':plan['required_roles'],'current':j,'fingerprint':before,'verified_at':max(datetime.fromisoformat(t['updated']).timestamp() for t in matched),'technical_availability_complete':True,'quality_pass_claimed':False,'known_defects':defects,'retained_evidence':retained,'completion_plan':record['required_slot_plan'],'proved_at_ns':time.time_ns(),'completion_enrollment_sha256':first.desktop.sha(path)}

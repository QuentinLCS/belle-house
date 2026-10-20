"""Immutable Drive archives of completed jobs; mutations run under the desktop lock.

Archive handoff never authorizes deletion. Cloud metadata AND exact remote byte
proof are required. No writable links, implicit restoration, or paid regeneration.
"""
import copy
from contextvars import ContextVar
import hashlib
import json
import os
import re
import shutil
import stat
import subprocess
import tempfile
import time
import zipfile
from datetime import datetime, timezone, timedelta
from pathlib import Path, PurePosixPath

import desktop_delivery as desktop
import drive_delivery as dd
import reusable_inputs

_CLEANUP_CURRENT_REVIEW = ContextVar("cleanup_current_review", default=False)


def digest(value):
    return dd.digest(value)


def journal(store, job):
    return store.root / 'data/state/output-archives' / (digest(job) + '.json')


def record(store, job):
    p = journal(store, job)
    return json.loads(p.read_text()) if p.exists() else None


def save(store, r):
    p = journal(store, r['job']); p.parent.mkdir(parents=True, exist_ok=True)
    fd,name=tempfile.mkstemp(prefix=p.stem+'.',suffix='.tmp',dir=p.parent)
    tmp=Path(name)
    with os.fdopen(fd,'w') as f:
        json.dump(r, f, ensure_ascii=False); f.flush(); os.fsync(f.fileno())
    os.replace(tmp,p)
    fd = os.open(p.parent, os.O_RDONLY)
    try: os.fsync(fd)
    finally: os.close(fd)


def retained_inputs(store, record_job, roots, protected, index):
    """retained_library_inputs for a cleanup record about to be saved: the declared inputs kept inside its roots,
    the outside inputs whose only declarers it deletes (from the freshest index), and the outside inputs the record
    being replaced already carried, which may now be declared only by it."""
    items=[protected[k] for k in sorted(protected)]
    items+=[v for _,v in sorted(reusable_inputs.declared_only_within(store.root,roots,index).items())]
    seen={x['path'] for x in items}
    try:prior=json.loads(journal(store,record_job).read_text()).get('retained_library_inputs') or []
    except (OSError,ValueError):prior=[]
    for item in prior:
        rel=item.get('path') if isinstance(item,dict) else None
        here=reusable_inputs._current(store.root,rel) if isinstance(rel,str) else None  # also re-roots an old absolute path
        if here and os.path.isfile(here):
            rel=os.path.relpath(here,store.root)
            if rel not in seen:items.append({**item,'path':rel});seen.add(rel)
    return items


def fingerprint(store, job):
    queue, cfg = store.inputs()
    raw = next((j for j in queue['jobs'] if j['id'] == job), None)
    with store.connect() as c:
        decision = store.decision(c, job)
        events = [dict(r) for r in c.execute('SELECT id,action,payload FROM events WHERE job=? AND handled IS NULL', (job,))]
        slots=[]
        if c.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='desktop_slots'").fetchone():
            slots=[list(r) for r in c.execute('SELECT s.slot,t.id,t.sha256,t.status FROM desktop_slots s JOIN desktop_transfers t ON s.transfer_id=t.id WHERE s.job=? ORDER BY s.slot',(job,))]
    # Source/config changes hold archived history for explicit restore, not new QA.
    routes = store.root / 'data/state/folder-routes.json'
    relevant = {k: v for k, v in cfg.items() if k not in ('desktop_delivery', 'folder_routes')}
    desktop_cfg = cfg.get('desktop_delivery', {})
    relevant['desktop_delivery'] = {k: v for k, v in desktop_cfg.items()
        if k not in ('verified_chains', 'immediate_exceptions', 'bulk_correction_exceptions',
                     'name_migration', 'output_archive')}
    if relevant['desktop_delivery'] == {}: relevant.pop('desktop_delivery')
    own_routes = json.loads(routes.read_text()).get('routes', {}) if routes.exists() else {}
    own_route = own_routes.get(job) if isinstance(own_routes, dict) else None
    library_inputs={}
    if raw is None:
        policy=cfg.get('category_roundups',{})
        for path in (policy.get('ledger'),policy.get('catalog'),policy.get('examples',{}).get('manifest')):
            if path and (store.root/path).is_file():library_inputs[path]=json.loads((store.root/path).read_text())
    return digest({'job': raw, 'cfg': relevant, 'evidence': store.evidence(job),'slots':slots,'library_inputs':library_inputs,
                   'decision': decision, 'events': events,
                   'route': own_route})



def current_cleanup_binding(store, job, transfers, cfg=None, raw=None):
    """Deletion needs the complete current review, never an old receipt subset.

    Archived snapshots preserve history and previews; they cannot establish the
    required membership of fresh production. No archive/recovery copy is needed.
    """
    queue, current_cfg = store.inputs()
    if cfg is not None and cfg != current_cfg:
        raise ValueError('Cleanup configuration changed after its initial inventory')
    cfg = current_cfg
    current_raw = next((j for j in queue['jobs'] if j['id'] == job), None)
    if raw is not None and raw != current_raw:
        raise ValueError('Current source row changed after its initial cleanup inventory')
    raw = current_raw
    if raw is None:
        raise ValueError('No current source-bound review establishes the complete required cleanup set')
    # Root enrollment proves technical availability without rewriting visual QA.
    from first_try_cleanup import binding as first_try_binding
    technical = first_try_binding(store, job, transfers, cfg, raw)
    if technical is not None:
        return technical
    before = fingerprint(store, job)
    routes_path = store.root/'data/state/folder-routes.json'
    routes = json.loads(routes_path.read_text()).get('routes', {}) if routes_path.exists() else cfg.get('folder_routes', {})
    token = _CLEANUP_CURRENT_REVIEW.set(True)
    try:
        with store.connect() as c:
            current = store.decorate(c, raw, cfg, routes)
    finally:
        _CLEANUP_CURRENT_REVIEW.reset(token)
    if (current.get('photo_set_complete') is not True or current.get('delivery_partial')
            or current.get('delivery_pending_roles') or current.get('delivery_deferred')
            or current.get('missing_scent_card_variants') or current.get('pending_events')
            or current.get('delivery_blockers') or current.get('delivery_holds')):
        raise ValueError('Current required delivery set is incomplete or has active feedback')
    signature = current.get('review_signature')
    files = dd.delivery_files(current)
    required = current.get('required_roles')
    selected = current.get('delivery_assets', [])
    if (not signature or not files or not isinstance(required, list) or not required
            or not set(required).issubset({a.get('role') for a in selected if a.get('file')})):
        raise ValueError('Current review does not establish every required production role')
    by_slot = {}
    for transfer in transfers:
        if transfer['slot'] in by_slot:
            raise ValueError('Duplicate current delivery slot in cleanup receipts')
        by_slot[transfer['slot']] = transfer
    matched = {}; expected = []
    with store.connect() as c:
        if c.execute("SELECT 1 FROM desktop_transfers WHERE job=? AND status IN ('reserved','needs_attention')", (job,)).fetchone():
            raise ValueError('Current delivery has unresolved desktop transfers')
        for asset in files:
            rel = asset.get('path'); info = asset.get('file') or {}
            if not rel or not re.fullmatch(r'[a-f0-9]{64}', str(info.get('sha256', ''))):
                raise ValueError('Every current expected delivery file needs exact bytes')
            source = (store.root/rel).resolve()
            slots = [asset.get('archive_slot') or dd.asset_slot(asset)]
            if asset.get('role') == 'celebrity': slots.append('library:' + slots[0])
            for slot in slots:
                transfer = by_slot.get(slot)
                if (not transfer or transfer['status'] != 'cloud_verified'
                        or transfer['signature'] != signature or transfer['sha256'] != info['sha256']):
                    raise ValueError('Complete current review signature and exact-file cloud receipts required')
                from desktop_name_migration import effective_receipt
                body = effective_receipt(c, transfer['id'], json.loads(transfer['body']))
                if (body.get('job') != job or body.get('slot') != slot
                        or body.get('signature') != signature or body.get('sha256') != info['sha256']
                        or not body.get('source') or Path(body['source']).resolve() != source
                        or not body.get('remote_id') or not body.get('parent_id')
                        or not body.get('destination') or not body.get('cloud_readback')):
                    raise ValueError('Current cloud receipt does not bind exact job, source and destination')
                matched[transfer['id']] = transfer
                expected.append({'slot':slot, 'path':rel, 'sha256':info['sha256'], 'transfer_id':transfer['id']})
    try:
        verified_at = max(datetime.fromisoformat(r['updated']).timestamp() for r in matched.values())
    except (ValueError, TypeError, KeyError):
        raise ValueError('Current cloud receipts need valid verification timestamps')
    if fingerprint(store, job) != before:
        raise ValueError('Current cleanup review changed while establishing complete delivery proof')
    return {'review_signature':signature, 'expected_files':expected,
            'expected_files_sha256':digest(expected), 'transfers':list(matched.values()),
            'required_roles':required, 'current':current, 'fingerprint':before, 'verified_at':verified_at, 'proved_at_ns':time.time_ns()}



def assert_cleanup_binding_current(store, job, binding):
    if binding.get('technical_availability_complete'):
        from first_try_cleanup import ENROLLMENT
        path=store.root/ENROLLMENT
        if not path.is_file() or path.is_symlink() or desktop.sha(path)!=binding['completion_enrollment_sha256']:
            raise ValueError('Root technical cleanup enrollment changed before removal')
        from first_try_cleanup import pinned
        for descriptor in binding['retained_evidence']:
            pinned(store.root,descriptor)  # Restat every required proof immediately before removal.
    if fingerprint(store, job) != binding['fingerprint']:
        raise ValueError('Current production changed before output removal')
    for expected in binding['expected_files']:
        path = store.root/expected['path']
        if path.exists() and (path.is_symlink() or not path.is_file() or desktop.sha(path) != expected['sha256']):
            raise ValueError('Current expected output bytes changed before removal')



def output_cleanup_scope(store, roots, binding):
    """Pin every removable member; current final receipts cannot bless later renders."""
    members = {}
    for rel in roots:
        start = safe_output(store.root,rel)
        for parent,dirs,files in os.walk(start,followlinks=False):
            if any((Path(parent)/name).is_symlink() for name in dirs):
                raise ValueError('Symlinked cleanup directory')
            for name in files:
                path=Path(parent)/name
                if path.is_symlink() or not path.is_file():raise ValueError('Unsafe cleanup member')
                before=identity(path)
                hashed=desktop.sha(path)
                if identity(path)!=before:raise ValueError('Cleanup output changed while hashing')
                members[path.relative_to(store.root).as_posix()]={'sha256':hashed,'identity':before}
    return members


def assert_output_cleanup_scope(store, roots, binding, expected):
    if output_cleanup_scope(store,roots,binding)!=expected:
        raise ValueError('Cleanup member set changed after complete current delivery proof')



def guard_new_work_after_prior_cleanup(store,job,transfers,roots):
    old=record(store,job)
    if (not old or old.get('mode')!='final_outputs_only' or old.get('status')!='removed'
            or old.get('fingerprint')==fingerprint(store,job)
            or set(old.get('final_transfer_ids',[]))!={t['id'] for t in transfers}):return
    try:cutoff=datetime.fromisoformat(old['removed_at']).timestamp()
    except (ValueError,KeyError):raise ValueError('Prior cleanup cutoff is unavailable')
    if latest_output_change(store,roots)>cutoff:
        raise ValueError('New local production after changed review; current replacement receipts required')


def latest_output_change(store, roots):
    latest=0
    for rel in roots:
        for parent,_,files in os.walk(safe_output(store.root,rel),followlinks=False):
            for name in files:
                if name.startswith('.'):continue
                p=Path(parent)/name
                if p.is_symlink():continue
                info=p.stat();latest=max(latest,info.st_mtime,info.st_ctime)
    return latest


def historical_cleanup_binding(store,job,transfers,latest):
    """Prior disposal authorizes older copies, never newly produced files."""
    old=record(store,job)
    if (not old or old.get('mode')!='final_outputs_only' or old.get('status')!='removed'
            or set(old.get('final_transfer_ids',[]))!={t['id'] for t in transfers}):return None
    try:cutoff=datetime.fromisoformat(old['removed_at']).timestamp()
    except (ValueError,KeyError):return None
    if latest>cutoff:return None
    expected=[]
    for t in transfers:
        body=json.loads(t['body']);source=Path(body.get('source',''))
        if t['status']!='cloud_verified' or not body.get('cloud_readback'):return None
        try:rel=source.relative_to(store.root).as_posix()
        except ValueError:return None
        if source.exists() and (source.is_symlink() or desktop.sha(source)!=t['sha256']):return None
        expected.append({'slot':t['slot'],'path':rel,'sha256':t['sha256'],'transfer_id':t['id']})
    return {'scope':'older_copies_of_previously_discarded_delivered_job','review_signature':old['snapshot']['review_signature'],
        'expected_files':expected,'expected_files_sha256':digest(expected),'transfers':transfers,
        'required_roles':old['snapshot'].get('required_roles',[]),'fingerprint':fingerprint(store,job)}


def input_library_binding(store,job,transfers):
    """Library inputs establish batch provenance but are never removed here."""
    if not job.startswith(('brand-logo:','cutout:')):
        evidence=store.evidence(job);spec=evidence.get('collection_reuse',{})
        elements={'metal','wood','water','fire','earth'}
        if spec.get('kind')!='five-elements' or set(spec.get('plans',{}))!=elements:return None
        queue,cfg=store.inputs();raw=next((j for j in queue['jobs'] if j['id']==job),{})
        if not raw.get('brief_revision') or spec.get('source_revision')!=raw['brief_revision']:return None
        ledger_path=store.root/cfg.get('category_roundups',{}).get('ledger','data/state/category-roundups.json')
        if not ledger_path.is_file() or ledger_path.is_symlink():return None
        ledger=json.loads(ledger_path.read_text()).get('plans',[]);expected=[]
        if len(transfers)!=5:return None
        with store.connect() as c:
            if c.execute('SELECT 1 FROM events WHERE job=? AND handled IS NULL',(job,)).fetchone():return None
            if c.execute("SELECT 1 FROM desktop_transfers WHERE job=? AND status IN ('reserved','needs_attention')",(job,)).fetchone():return None
        for element in elements:
            binding=spec['plans'][element]
            plans=[p for p in ledger if p.get('id')==binding.get('id')]
            assets=[a for a in evidence.get('assets',[]) if a.get('role')=='collection-'+element]
            rows=[t for t in transfers if t['slot']=='collection-'+element+':square']
            if len(plans)!=1 or len(assets)!=1 or len(rows)!=1:return None
            plan=plans[0];exports=plan.get('exports',[]);asset=assets[0];t=rows[0];body=json.loads(t['body'])
            if plan.get('status')!='released' or plan.get('category')!='element-'+element or len(exports)!=1:return None
            export=exports[0];source=store.root/asset.get('path','');info=store.asset(asset.get('path',''))
            if (export.get('profile')!='square' or export.get('path')!=asset.get('path')
                    or export.get('sha256')!=binding.get('sha256') or asset.get('sha256')!=binding.get('sha256')
                    or t['sha256']!=binding.get('sha256') or t['status']!='cloud_verified'
                    or not body.get('cloud_readback') or not info or info['sha256']!=t['sha256']
                    or Path(body.get('source',''))!=source or body.get('sha256')!=t['sha256']):return None
            expected.append({'slot':t['slot'],'path':asset['path'],'sha256':t['sha256'],'transfer_id':t['id']})
        return {'scope':'retained_released_collection_sources','expected_files':expected,'fingerprint':fingerprint(store,job)}
    expected=[]
    for t in transfers:
        body=json.loads(t['body']);source=Path(body.get('source',''))
        if not source.is_relative_to(store.root/'assets') or not source.is_file() or source.is_symlink():return None
        if t['status']!='cloud_verified' or not body.get('cloud_readback') or desktop.sha(source)!=t['sha256']:return None
        expected.append({'slot':t['slot'],'path':source.relative_to(store.root).as_posix(),'sha256':t['sha256'],'transfer_id':t['id']})
    return {'scope':'retained_library_inputs','expected_files':expected,'fingerprint':fingerprint(store,job)}


def references(value):
    if isinstance(value, str):
        yield value
    elif isinstance(value, dict):
        for v in value.values(): yield from references(v)
    elif isinstance(value, list):
        for v in value: yield from references(v)


def no_borrowed_sources(store, job, roots, retained=()):
    def matches(value):
        value=os.path.normpath(value)
        if value.startswith(str(store.root)+'/'):value=value[len(str(store.root))+1:]
        if value in retained:return False  # Kept in place as a declared library input.
        return any(value==rel or value.startswith(rel+'/') for rel in roots)
    for p in (store.root / 'data/state/reviews').glob('*.json'):
        if p.stem == job: continue
        for value in references(json.loads(p.read_text())):
            if matches(value):
                raise ValueError('Output still referenced by another job: ' + p.stem)
    # Explicit future plans/patches outside reviews can also retain job sources.
    for directory in ('assets', 'data/plans'):
        for p in (store.root / directory).rglob('*.json'):
            value = json.loads(p.read_text())
            owner = value.get('job', value.get('job_id')) if isinstance(value, dict) else None
            if owner == job: continue
            if any(matches(s) for s in references(value)):
                raise ValueError('Output still referenced by a retained plan: ' + str(p.relative_to(store.root)))
    def other_job_references(value):
        if isinstance(value,dict):
            if value.get('job',value.get('job_id')) == job:return
            for child in value.values():yield from other_job_references(child)
        elif isinstance(value,list):
            for child in value:yield from other_job_references(child)
        elif isinstance(value,str):yield value
    # Submission/composition plans in another output tree can borrow a master.
    for p in (store.root/'outputs').rglob('*.json'):
        # Retained inventories, QA contexts and receipts refer to historical
        # paths without requiring live bytes. Production dependencies belong
        # to current reviews, data/plans or explicit output composition plans.
        if not re.search(r'(?:^|[-_])(?:plan|composition|submission)(?:[-_](?:plan|request))?$', p.stem, re.I):continue
        rel=p.relative_to(store.root).as_posix()
        if any(rel.startswith(prefix+'/') for prefix in roots) or any(part.startswith('.') for part in p.relative_to(store.root/'outputs').parts):continue
        if p.is_symlink():continue
        try:value=json.loads(p.read_text())
        except (ValueError,UnicodeError):continue
        if any(matches(s) for s in other_job_references(value)):
            raise ValueError('Output still used by a retained composition/submission: '+rel)


def completed(store, j):
    if (j.get('delivery_partial') or j.get('delivery_pending_roles') or j.get('delivery_holds')
            or j.get('pending_events')
            or j.get('photo_set_complete') is not True):
        raise ValueError('Job has pending deliverables, feedback or holds')
    files = dd.delivery_files(j)
    if not files: raise ValueError('Job has no completed deliverables')
    # Story sources can expand into the hero's 9:16 photo export. Roles
    # belong to selected sources; cloud receipts bind the actual expanded files.
    selected = j.get('delivery_assets', files)
    if not set(j.get('required_roles',[])).issubset({a.get('role') for a in selected if a.get('file')}):
        raise ValueError('Required production roles are still missing')
    with store.connect() as c:
        if c.execute("SELECT 1 FROM desktop_transfers WHERE job=? AND status IN ('reserved','needs_attention')", (j['id'],)).fetchone():
            raise ValueError('Unresolved desktop transfer')
        for a in files:
            slots = [a.get('archive_slot') or dd.asset_slot(a)]
            if a.get('role') == 'celebrity': slots.append('library:' + slots[0])
            for slot in slots:
                r = c.execute('SELECT t.* FROM desktop_slots s JOIN desktop_transfers t ON t.id=s.transfer_id WHERE s.job=? AND s.slot=?', (j['id'], slot)).fetchone()
                if not r or r['status'] != 'cloud_verified' or r['sha256'] != (a.get('file') or {}).get('sha256'):
                    raise ValueError('Every current delivery destination must be cloud verified')
    return digest([[a['path'], a['file']['sha256']] for a in files])


def safe_output(root, rel):
    p = PurePosixPath(rel)
    if p.is_absolute() or not p.parts or p.parts[0] != 'outputs' or len(p.parts) < 2 or '..' in p.parts or '\\' in rel:
        raise ValueError('Archive member must stay inside outputs')
    result = Path(root)
    for part in p.parts:
        result = result / part
        if result.is_symlink(): raise ValueError('Symlinked output namespace')
    if not result.resolve().is_relative_to((Path(root) / 'outputs').resolve()):
        raise ValueError('Output escaped project')
    return result


def roots_for(store, job, explicit=None):
    base = store.root / 'outputs'
    if base.is_symlink(): raise ValueError('Symlinked outputs root')
    if explicit:
        for rel in explicit:
            safe_output(store.root,rel)
            if not rel.startswith(('outputs/category-tests/','outputs/category-roundups/')):
                raise ValueError('Unsupported dedicated library output tree')
        return sorted(set(explicit))
    paths=output_root_index(store,{job}).get(job,[])
    if not paths: raise ValueError('No exclusively job-owned output directories found')
    return sorted(paths)


def output_root_index(store, jobs):
    """Scan shared batches once per cleanup, binding each tree to one exact job."""
    base=store.root/'outputs'
    if base.is_symlink():raise ValueError('Symlinked outputs root')
    result={}
    for folder,dirs,_ in os.walk(base,followlinks=False):
        dirs[:]=[name for name in dirs if not name.startswith('.')]
        p=Path(folder);owner=None
        named=re.sub(r'^\d+-(?:(?:historical|normal)-)?','',p.name)
        if p.name in jobs:owner=p.name
        elif named in jobs:owner=named
        receipt=p/'logo-relocation.json'
        numbered=bool(re.fullmatch(r'\d+(?:-r\d+)?',p.name))
        if numbered and not dirs and receipt.is_file() and not receipt.is_symlink():
            try:value=json.loads(receipt.read_text())
            except (ValueError,UnicodeError):value={}
            if value.get('revision')=='scent-card-logo-only-r77' and value.get('job') in jobs:owner=value['job']
        provenance=[p/name for name in ('historical-export-entry.json','render-input.json','result.json','asset-proposal.json','frozen-inventory-review.json','r81-proof.json','logo-relocation.json') if (p/name).is_file() and not (p/name).is_symlink()]
        if numbered and any(part.startswith('logo-rollout-') for part in p.parts) and provenance:
            owners=set()
            def job_fields(value):
                if isinstance(value,dict):
                    if isinstance(value.get('job'),str):owners.add(value['job'])
                    for child in value.values():job_fields(child)
                elif isinstance(value,list):
                    for child in value:job_fields(child)
            for proof in provenance:
                try:
                    payload=json.loads(proof.read_text());job_fields(payload)
                    values=list(references(payload))
                except (ValueError,UnicodeError):owners.add('invalid');continue
                for value in values:
                    if not (value.startswith('outputs/') or value.startswith(str(base)+'/')):continue
                    path=Path(value)
                    if not path.is_absolute():path=store.root/path
                    if path.is_relative_to(base):parts=path.relative_to(base).parts
                    else:continue
                    for part in parts:
                        if re.fullmatch(r'\d{4}-\d{2}-\d{2}-(?:morning|midday|evening|extra)(?:-[\w-]+)?',part):owners.add(part)
            if len(owners)==1 and next(iter(owners)) in jobs:owner=next(iter(owners))
        if owner:
            rel=p.relative_to(store.root).as_posix();safe_output(store.root,rel)
            result.setdefault(owner,[]).append(rel);dirs[:]=[]
    return result


def active_files():
    result = subprocess.run(['/usr/sbin/lsof', '-nP', '-Fn'], capture_output=True, text=True, timeout=30)
    if result.returncode not in (0, 1): raise ValueError('Cannot inspect active output files')
    return {line[1:] for line in result.stdout.splitlines() if line.startswith('n/')}


def cleanup_shared_batches(store, groups, opened, dry_run=False, current_bindings=None, declared=None):
    """Discard closed shared batches only when every source job is delivered."""
    results=[];holds=[];base=store.root/'outputs';index_error=None
    if declared is None:
        try:declared=reusable_inputs.discover(store.root,store=store)
        except (ValueError,OSError) as exc:declared={};index_error=str(exc)
    candidates=[p for p in base.iterdir() if p.is_dir() and not p.name.startswith('.')] if base.is_dir() else []
    category=base/'category-tests'
    report=category/'report.json'
    category_demo=False
    if report.is_file() and not report.is_symlink():
        try:
            category_demo=json.loads(report.read_text()).get('demo_only') is True
        except (ValueError,UnicodeError):pass
    else:category_demo=False
    for folder in candidates:
        rel=folder.relative_to(store.root).as_posix();safe_output(store.root,rel)
        if not folder.is_dir():continue
        owners={'category-examples'} if folder==category and category_demo else set()
        proofs=[];total=count=0;latest=0;invalid=False
        def visit(value):
            if isinstance(value,dict):
                if isinstance(value.get('job'),str):owners.add(value['job'])
                for child in value.values():visit(child)
            elif isinstance(value,list):
                for child in value:visit(child)
            elif isinstance(value,str):
                if not (value.startswith('outputs/') or value.startswith(str(base)+'/')):return
                path=Path(value)
                if not path.is_absolute():path=store.root/path
                if not path.is_relative_to(base):return
                for part in path.relative_to(base).parts:
                    if re.fullmatch(r'\d{4}-\d{2}-\d{2}-(?:morning|midday|evening|extra)(?:-[\w-]+)?',part):owners.add(part)
        for parent,dirs,files in os.walk(folder,followlinks=False):
            if any((Path(parent)/name).is_symlink() for name in dirs):invalid=True;break
            for name in files:
                p=Path(parent)/name
                if p.is_symlink():invalid=True;break
                info=p.stat();count+=1;total+=info.st_size
                if not name.startswith('.'):latest=max(latest,info.st_mtime,info.st_ctime)
                if p.suffix=='.json':
                    data=p.read_bytes()
                    try:visit(json.loads(data))
                    except (ValueError,UnicodeError):invalid=True;break
                    proofs.append({'path':p.relative_to(store.root).as_posix(),'sha256':hashlib.sha256(data).hexdigest()})
            if invalid:break
        reason=None
        initial_scope=None
        if not invalid:
            try:initial_scope=output_cleanup_scope(store,[rel],None)
            except (ValueError, KeyError, TypeError, OSError):invalid=True
        protected={};library_reason=None
        if not invalid:
            try:
                if index_error:raise ValueError(index_error)
                protected=reusable_inputs.protected_within(store.root,[rel],declared)
            except (ValueError,OSError) as exc:library_reason='Reusable library input hold: '+str(exc)
            if protected and not reusable_inputs.has_disposable(store.root,rel,protected):continue
            count-=len(protected);total-=sum(v['bytes'] for v in protected.values())
        if invalid:reason='Shared batch has unsafe or unreadable provenance'
        elif library_reason:reason=library_reason
        elif not owners or any(job not in groups or any(t['status']!='cloud_verified' for t in groups[job]) for job in owners):reason='Shared batch contains an undelivered or unknown job'
        elif any(x==str(folder) or x.startswith(str(folder)+'/') for x in opened):reason='Shared batch is in use'
        else:
            bindings={}
            for job in owners:
                try:
                    guard_new_work_after_prior_cleanup(store,job,groups[job],[rel])
                    binding = (current_bindings or {}).get(job)
                    if binding and any(v['identity'][4]>binding['proved_at_ns'] for v in initial_scope.values()):
                        raise ValueError('New shared output after current complete delivery proof')
                    if not binding or binding['fingerprint'] != fingerprint(store,job):
                        binding = current_cleanup_binding(store,job,groups[job])
                except (ValueError, KeyError, TypeError, OSError) as exc:
                    reason = 'Current complete delivery proof required: ' + str(exc);break
                try:
                    assert_cleanup_binding_current(store,job,binding)
                except (ValueError, KeyError, TypeError, OSError) as exc:
                    reason = str(exc);break
                bindings[job]=binding
                for t in groups[job]:
                    source=Path(json.loads(t['body']).get('source',''))
                    if source.is_relative_to(folder) and source.is_file():
                        reason='A current delivery source still needs individual cleanup';break
                if reason:break
        if reason:
            holds.append({'path':rel,'reason':reason,'bytes':total});continue
        try:
            scopes={job:initial_scope for job in owners}
            for job in owners:assert_output_cleanup_scope(store,[rel],bindings[job],initial_scope)
        except (ValueError, KeyError, TypeError, OSError) as exc:
            holds.append({'path':rel,'reason':str(exc),'bytes':total});continue
        if dry_run:results.append({'path':rel,'status':'planned','files':count,'bytes':total,'library_inputs_retained':len(protected)});continue
        r={'job':'cleanup-batch:'+folder.name,'revision':'delivered-shared-output-cleanup-r1',
            'mode':'discarded_shared_trials','status':'removing','roots':[rel],'owners':sorted(owners),
            'provenance':proofs,'members':{},'files':count,'bytes':total,'created_at':dd.stamp()}
        try:
            for job in owners:
                assert_cleanup_binding_current(store,job,bindings[job])
                assert_output_cleanup_scope(store,[rel],bindings[job],scopes[job])
            fresh=reusable_inputs.refresh(store.root,declared,store=store)
            if set(reusable_inputs.protected_within(store.root,[rel],fresh))!=set(protected):
                raise ValueError('Reusable library input declarations changed before removal')
            r['retained_library_inputs']=retained_inputs(store,r['job'],[rel],protected,fresh)
        except (ValueError, KeyError, TypeError, OSError) as exc:
            holds.append({'path':rel,'reason':str(exc),'bytes':total});continue
        save(store,r)
        reusable_inputs.forget_declarers(declared,store.root,[rel],r['retained_library_inputs'],'output-archive:'+r['job'])
        try:reusable_inputs.remove_except(folder,protected,store.root)
        except (ValueError,OSError) as exc:
            holds.append({'path':rel,'reason':'Leaf removal stopped: '+str(exc),'bytes':total});continue
        r.update(status='removed',removed_at=dd.stamp(),local_bytes_removed=total);save(store,r)
        results.append({'path':rel,'status':'removed','files':count,'local_bytes_removed':total,'library_inputs_retained':len(protected)})
    return results,holds


def identity(p):
    s = p.lstat()
    return [s.st_dev, s.st_ino, s.st_size, s.st_mtime_ns, s.st_ctime_ns]


def inventory(store, roots, base=None):
    members = {}; opened = active_files()
    for rel in roots:
        start = safe_output(store.root, rel) if base is None else Path(base) / rel
        if start.is_symlink() or not start.is_dir(): raise ValueError('Output directory missing or unsafe')
        for folder, dirs, files in os.walk(start, followlinks=False):
            for name in dirs:
                if (Path(folder) / name).is_symlink(): raise ValueError('Symlinked output directory')
            for name in files:
                p = Path(folder) / name; s = p.lstat()
                if not stat.S_ISREG(s.st_mode) or s.st_nlink != 1:
                    raise ValueError('Archive rejects symlinks, special files and hardlinks')
                if str(p) in opened: raise ValueError('Output is in use by an active process')
                member = p.relative_to(store.root if base is None else Path(base)).as_posix()
                safe_output(store.root, member)
                before = identity(p); h = desktop.sha(p)
                if identity(p) != before: raise ValueError('Output changed while hashing')
                members[member] = {'sha256': h, 'bytes': s.st_size}
    if not members: raise ValueError('No output files to archive')
    return members


def validate_zip(r):
    p = Path(r['destination'])
    if p.is_symlink() or p.parent.is_symlink() or not p.is_file(): raise ValueError('Archive missing or symlinked')
    if (r.get('remote_id') and desktop.drive_id(p) != r['remote_id']) or desktop.drive_id(p.parent) != r['parent_id']:
        raise ValueError('Archive Drive identity changed')
    if p.name != r['destination_name'] or p.stat().st_size != r['bytes'] or desktop.sha(p) != r['sha256']:
        raise ValueError('Archive bytes changed')
    with zipfile.ZipFile(p) as z:
        infos = z.infolist(); names = [x.filename for x in infos]
        if len(names) != len(set(names)) or set(names) != set(r['members']):
            raise ValueError('Archive member inventory changed')
        for info in infos:
            safe_output(r['project_root'], info.filename)
            mode = info.external_attr >> 16
            if info.is_dir() or (stat.S_IFMT(mode) and not stat.S_ISREG(mode)):
                raise ValueError('Archive contains an unsafe member')
            if info.file_size != r['members'][info.filename]['bytes']:
                raise ValueError('Archive member size changed')
    return p


def package(store, j, parent, parent_id, dry_run=False):
    binding = completed(store, j); job = j['id']; old = record(store, job)
    if old and old['status'] != 'restored_for_rework': return old
    if old and old.get('delivery_binding') == binding:
        return {**old, 'status': 'restored_for_rework'}
    roots = roots_for(store, job,j.get('archive_roots')); no_borrowed_sources(store, job, roots)
    if reusable_inputs.protected_within(store.root,roots,reusable_inputs.discover(store.root,store=store)):
        raise ValueError('Reusable library input inside archive root')
    members = inventory(store, roots)
    # Each nominated asset must be covered; shared/unnamed directories need an
    # explicit job ownership arrangement before cleanup can touch them.
    if any(a['path'] not in members for a in dd.delivery_files(j)):
        raise ValueError('Some current exports lack an exclusively owned job output directory')
    if dry_run: return {'job': job, 'status': 'planned', 'files': len(members), 'local_bytes': sum(x['bytes'] for x in members.values())}
    required = sum(v['bytes'] for v in members.values()) + len(members) * 512
    if shutil.disk_usage(store.root).free - required < 40 * 1024**3:
        raise ValueError('Archive cache would leave less than 40 GiB free')
    parent = Path(parent)
    if parent.is_symlink() or not parent.is_dir() or desktop.drive_id(parent) != parent_id:
        raise ValueError('Archive folder binding changed')
    fp=fingerprint(store,job)
    marker = digest({'members': members, 'fingerprint': fp})
    name = re.sub(r'[^a-zA-Z0-9_-]', '-', job) + '-' + marker + '.zip'
    destination = parent / name
    r = {'revision': 'output-archive-r1', 'job': job, 'status': 'packaging',
         'project_root': str(store.root.resolve()), 'roots': roots, 'members': members,
         'fingerprint': fp, 'delivery_binding': binding,
         'snapshot': copy.deepcopy(j), 'destination': str(destination), 'destination_name': name,
         'parent_id': parent_id, 'created_at': dd.stamp(), 'remote_id': None}
    r['master_claims']=[{'job':job,'master_sha256':a['master_sha256']}
        for a in j.get('assets',[]) if a.get('master_sha256')]
    import image_request
    for member in members:
        if Path(member).name!='binding.json':continue
        try:chain=image_request.verify_chain(safe_output(store.root,member),root=store.root)
        except (ValueError,KeyError,TypeError,OSError):continue
        r['master_claims'].append({'job':chain['job'],'master_sha256':chain['master_sha256']})
    if old:
        history=journal(store,job).parent/'history';history.mkdir(exist_ok=True)
        hp=history/(digest([job,old['sha256']])+'.json')
        if not hp.exists():
            with hp.open('x') as f:
                os.chmod(hp,0o600);json.dump(old,f);f.flush();os.fsync(f.fileno())
    save(store, r)  # Reservation precedes writing; interrupted archives never adopted.
    partial = destination.with_suffix('.zip.partial')
    with partial.open('xb') as f:
        r['partial_inode'] = identity(partial); r['partial_path'] = str(partial); save(store, r)
        with zipfile.ZipFile(f, 'w', compression=zipfile.ZIP_STORED, allowZip64=True) as z:
            for member in members:
                source=safe_output(store.root,member)
                fd=os.open(source,os.O_RDONLY|os.O_NOFOLLOW)
                with os.fdopen(fd,'rb') as original,z.open(member,'w',force_zip64=True) as out:
                    s=os.fstat(original.fileno())
                    if not stat.S_ISREG(s.st_mode) or s.st_nlink!=1:raise ValueError('Output changed to unsafe file')
                    h=hashlib.sha256();size=0
                    while block:=original.read(1024*1024):
                        h.update(block);size+=len(block);out.write(block)
                    if h.hexdigest()!=members[member]['sha256'] or size!=members[member]['bytes']:
                        raise ValueError('Output changed while streaming archive')
        f.flush(); os.fsync(f.fileno())
    exclusive_rename(partial, destination)
    if inventory(store, roots) != members: raise ValueError('Outputs changed during packaging; retain both copies')
    with destination.open('rb') as f: md5 = hashlib.file_digest(f, 'md5').hexdigest()
    r.update(bytes=destination.stat().st_size, sha256=desktop.sha(destination), md5=md5, handed_at=dd.stamp())
    validate_zip(r)
    # Member readback authenticates the archive, not only its container checksum.
    with zipfile.ZipFile(destination) as z:
        for member, info in members.items():
            with z.open(member) as f:
                if hashlib.file_digest(f, 'sha256').hexdigest() != info['sha256']:
                    raise ValueError('Archive member readback differs')
            info['probe'] = store.probe(safe_output(store.root, member)) if Path(member).suffix.lower() in {'.png','.jpg','.jpeg','.webp','.mp4','.mov'} else {}
    try: r['remote_id'] = desktop.drive_id(destination)
    except OSError: pass
    r['status'] = 'awaiting_cloud_verification' if r['remote_id'] else 'awaiting_drive_id'
    save(store, r)
    return r


def reconcile(store, job):
    r = record(store, job)
    if not r or r['status'] != 'awaiting_drive_id': return r
    validate_zip(r)
    try: r['remote_id'] = desktop.drive_id(Path(r['destination']))
    except OSError: return r
    r['status'] = 'awaiting_cloud_verification'; save(store, r); return r


def recover_packaging(store,job):
    """Recover only the journal-owned inode and a fully verified closed ZIP."""
    r=record(store,job)
    if not r or r['status']!='packaging':return r
    if fingerprint(store,job)!=r['fingerprint']:raise ValueError('Interrupted archive job changed')
    no_borrowed_sources(store,job,r['roots'])
    if inventory(store,r['roots'])!=plain_members(r):raise ValueError('Interrupted archive sources changed')
    destination=Path(r['destination']);partial=Path(r.get('partial_path',''))
    candidate=destination if destination.exists() else partial
    if candidate.is_symlink() or not candidate.is_file() or identity(candidate)[:2]!=r.get('partial_inode',[])[:2]:
        raise ValueError('Incomplete or unknown archive requires attended reconciliation')
    if desktop.drive_id(candidate.parent)!=r['parent_id']:raise ValueError('Archive parent changed')
    with zipfile.ZipFile(candidate) as z:
        infos=z.infolist()
        if len(infos)!=len(r['members']) or {i.filename for i in infos}!=set(r['members']):raise ValueError('Interrupted archive member list differs')
        for i in infos:
            if i.is_dir() or i.file_size!=r['members'][i.filename]['bytes']:raise ValueError('Interrupted ZIP member differs')
            with z.open(i) as f:
                if hashlib.file_digest(f,'sha256').hexdigest()!=r['members'][i.filename]['sha256']:raise ValueError('Interrupted ZIP member bytes differ')
    if candidate!=destination:exclusive_rename(candidate,destination)
    with destination.open('rb') as f:md5=hashlib.file_digest(f,'md5').hexdigest()
    r.update(bytes=destination.stat().st_size,sha256=desktop.sha(destination),md5=md5,handed_at=dd.stamp())
    for member,info in r['members'].items():
        info['probe']=store.probe(safe_output(store.root,member)) if Path(member).suffix.lower() in {'.png','.jpg','.jpeg','.webp','.mp4','.mov'} else {}
    try:r['remote_id']=desktop.drive_id(destination)
    except OSError:r['remote_id']=None
    r['status']='awaiting_cloud_verification' if r['remote_id'] else 'awaiting_drive_id'
    validate_zip(r);save(store,r);return r


def checked_download_url(value):
    from urllib.parse import urlsplit
    u=urlsplit(value)
    if (u.scheme!='https' or not u.hostname or not u.hostname.endswith('.oaiusercontent.com')
            or u.username or u.password or u.port not in (None,443)):
        raise ValueError('Raw archive URI is not the authenticated connector download service')
    return value


def stream_fetch(store, r, descriptor):
    """Hash authenticated raw cloud bytes without a second SSD copy or full RAM buffer."""
    from urllib.parse import urlsplit
    from urllib.request import build_opener, HTTPRedirectHandler
    from desktop_name_migration import pinned
    p = pinned(store.root, descriptor); t = json.loads(p.read_text())
    request = t.get('request', {}); result = t.get('result', {}); m = result.get('structuredContent', {})
    at = datetime.fromisoformat(t.get('observed_at', ''))
    if at.tzinfo is None or at > datetime.now(timezone.utc) or at < max(datetime.fromisoformat(r['handed_at']), datetime.now(timezone.utc) - timedelta(hours=24)):
        raise ValueError('Raw fetch proof is stale or predates archive handoff')
    if (t.get('tool') != 'google_drive_fetch' or request.get('url') != f"https://drive.google.com/file/d/{r['remote_id']}/view"
            or request.get('download_raw_file') is not True or request.get('include_base64') is not False
            or not request.get('link_id') or result.get('isError') is not False
            or m.get('id') != r['remote_id'] or m.get('parent_ids') != [r['parent_id']]
            or m.get('title') != r['destination_name'] or m.get('file_name') != r['destination_name']
            or m.get('file_size_bytes') != r['bytes']):
        raise ValueError('Raw fetch receipt differs from exact cloud archive')
    uri = m.get('file_uri', {}); url = urlsplit(uri.get('download_url', ''))
    if uri.get('file_name') != r['destination_name'] or not str(uri.get('file_id','')).startswith('sediment://file_'):
        raise ValueError('Invalid authenticated raw download URI')
    checked_download_url(uri.get('download_url',''))
    nested = m.get('structuredContent', {})
    for key in ('id', 'parent_ids', 'title', 'file_name', 'file_size_bytes', 'file_uri'):
        if key in nested and nested[key] != m.get(key): raise ValueError('Contradictory raw fetch receipt')
    h = hashlib.sha256(); count = 0
    class SafeRedirect(HTTPRedirectHandler):
        def redirect_request(self,req,fp,code,msg,headers,newurl):
            checked_download_url(newurl)
            return super().redirect_request(req,fp,code,msg,headers,newurl)
    with build_opener(SafeRedirect()).open(uri['download_url'],timeout=60) as response:
        while block := response.read(1024*1024):
            count += len(block)
            if count > r['bytes']: raise ValueError('Raw cloud archive exceeds pinned size')
            h.update(block)
    if count != r['bytes'] or h.hexdigest() != r['sha256']: raise ValueError('Raw cloud archive bytes differ')
    return {'tool_receipt': descriptor, 'sha256': h.hexdigest(), 'bytes': count, 'checked_at': dd.stamp()}


def verify(store, job, metadata, byte_proof=None, fetch_receipt=None):
    r = record(store, job)
    if not r or r['status'] not in ('awaiting_cloud_verification', 'cloud_verified'):
        raise ValueError('No completed archive handoff')
    m = metadata.get('structuredContent', metadata)
    if (metadata.get('isError') or m.get('isError') or m.get('trashed') or m.get('id') != r['remote_id']
            or m.get('name', m.get('title')) != r['destination_name']
            or m.get('parents', m.get('parent_ids')) != [r['parent_id']]
            or int(m.get('size') or 0) != r['bytes']):
        raise ValueError('Cloud archive metadata differs')
    streamed = stream_fetch(store, r, fetch_receipt) if fetch_receipt else None
    if byte_proof:
        from cloud_fetch_evidence import verify as verify_fetch
        verify_fetch(store.root, byte_proof, remote_id=r['remote_id'], parent_id=r['parent_id'],
                     name=r['destination_name'], sha256=r['sha256'], size=r['bytes'], minimum=datetime.fromisoformat(r['handed_at']))
    elif not streamed and not ((m.get('sha256Checksum') == r['sha256']) or (m.get('md5Checksum') == r['md5'])):
        raise ValueError('Exact remote archive byte proof required; ID/name/size alone is insufficient')
    if m.get('md5Checksum') and m['md5Checksum'] != r['md5'] or m.get('sha256Checksum') and m['sha256Checksum'] != r['sha256']:
        raise ValueError('Contradictory cloud archive checksum')
    validate_zip(r)
    r.update(status='cloud_verified', cloud_readback={'checked_at': dd.stamp(), 'metadata': metadata, 'byte_proof': byte_proof, 'streamed': streamed})
    save(store, r); return r


def verify_request(store, request):
    """CLI boundary: metadata comes from a pinned, recent actual connector result."""
    from desktop_name_migration import pinned
    from cloud_fetch_evidence import checked
    from urllib.parse import urlsplit
    job=request.get('job');r=record(store,job)
    if not r:raise ValueError('No archive for this job')
    descriptor=request.get('metadata_receipt')
    if not descriptor:raise ValueError('Actual pinned cloud metadata receipt required')
    receipt=json.loads(pinned(store.root,descriptor).read_text())
    observed=checked(receipt.get('observed_at'),max(datetime.fromisoformat(r['handed_at']),datetime.now(timezone.utc)-timedelta(hours=24)))
    req=receipt.get('request',{});result=receipt.get('result',{})
    if receipt.get('tool')!='google_drive_get_file_metadata' or req.get('fileId')!=r['remote_id'] or not req.get('link_id') or result.get('isError') is not False:
        raise ValueError('Actual exact-ID metadata tool readback required')
    m=result.get('structuredContent',{})
    if m.get('trashed') is not False:
        proof=request.get('normal_parent')
        if not proof:raise ValueError('Connector omitted trash status; live normal-parent membership proof required')
        dom=json.loads(pinned(store.root,proof).read_text());u=urlsplit(dom.get('url',''))
        checked(dom.get('checked_at'),observed)
        matches=[x for x in dom.get('records',[]) if x.get('id')==r['remote_id']]
        if (u.scheme!='https' or u.hostname!='drive.google.com' or u.path!=f"/drive/folders/{r['parent_id']}" or u.query or u.fragment
                or dom.get('dom_ids',[]).count(r['remote_id'])!=1 or len(matches)!=1
                or matches[0].get('parent_ids')!=[r['parent_id']] or matches[0].get('name')!=r['destination_name'] or matches[0].get('size')!=r['bytes']):
            raise ValueError('Actual archive membership in normal cloud parent required')
    return verify(store,job,result,byte_proof=request.get('byte_proof'),fetch_receipt=request.get('fetch_receipt'))


def plain_members(r):
    return {k: {'sha256': v['sha256'], 'bytes': v['bytes']} for k, v in r['members'].items()}


def remaining_quarantine(store, r):
    q=Path(r['quarantine']); actual={}; opened=active_files()
    for folder, dirs, files in os.walk(q, followlinks=False):
        for name in dirs:
            if (Path(folder)/name).is_symlink():raise ValueError('Symlinked quarantine directory')
        for name in files:
            p=Path(folder)/name;s=p.lstat();rel=p.relative_to(q).as_posix()
            if not stat.S_ISREG(s.st_mode) or s.st_nlink!=1 or str(p) in opened:
                raise ValueError('Unsafe or active quarantine member')
            before=identity(p);value={'sha256':desktop.sha(p),'bytes':s.st_size}
            if identity(p)!=before or plain_members(r).get(rel)!=value:
                raise ValueError('Quarantine contains changed or unarchived bytes')
            actual[rel]=value
    return actual


def remove_quarantine(store, r):
    q = Path(r['quarantine'])
    if q.is_symlink() or not q.resolve().is_relative_to((store.root / 'outputs/.archive-quarantine').resolve()):
        raise ValueError('Unsafe cleanup quarantine')
    actual=remaining_quarantine(store,r)
    if not r.get('quarantine_verified') and actual != plain_members(r):
        raise ValueError('Quarantined outputs changed; retain them for reconciliation')
    validate_zip(r)
    shutil.rmtree(q)


def cleanup(store, job):
    r = record(store, job)
    if not r or r['status'] not in ('cloud_verified', 'removing'): return r or {'status': 'not_archived'}
    if datetime.fromisoformat(r['cloud_readback']['checked_at'])<datetime.now(timezone.utc)-timedelta(hours=24):
        raise ValueError('Archive cloud verification expired; obtain fresh byte proof')
    if fingerprint(store, job) != r['fingerprint']: raise ValueError('Job changed; restore before rework')
    no_borrowed_sources(store, job, r['roots'])
    validate_zip(r)
    if r['status'] == 'cloud_verified':
        if inventory(store, r['roots']) != plain_members(r): raise ValueError('Local output tree changed since packaging')
        q = safe_output(store.root,'outputs/.archive-quarantine/'+digest([job,r['sha256']]))
        if q.exists(): raise ValueError('Unrecorded quarantine needs reconciliation')
        r.update(status='removing', quarantine=str(q)); save(store, r)
    q = safe_output(store.root,Path(r['quarantine']).relative_to(store.root).as_posix())
    if not q.exists() and r.get('quarantine_verified') and all(not safe_output(store.root, rel).exists() for rel in r['roots']):
        r.update(status='removed', removed_at=dd.stamp()); save(store, r); return r
    if r.get('quarantine_verified'):
        if any(safe_output(store.root,rel).exists() for rel in r['roots']):
            raise ValueError('New local outputs exist during interrupted cleanup')
        remove_quarantine(store,r)
        r.update(status='removed',removed_at=dd.stamp());save(store,r);return r
    q.mkdir(parents=True, exist_ok=True)
    for rel in r['roots']:
        source = safe_output(store.root, rel); target = q / rel
        if target.exists():
            if source.exists(): raise ValueError('Both live and quarantined output directories exist')
            continue
        if not source.exists(): raise ValueError('Output directory disappeared during cleanup')
        target.parent.mkdir(parents=True, exist_ok=True)
        os.rename(source, target)
    try:
        if inventory(store,r['roots'],base=q)!=plain_members(r):raise ValueError('Quarantined source changed')
    except ValueError:
        # Preserve new renderer bytes at their original paths when that can be
        # done exclusively; never replace a concurrently recreated live root.
        for rel in r['roots']:
            original=safe_output(store.root,rel);held=q/rel
            if held.exists() and not original.exists():exclusive_rename(held,original)
        if all(safe_output(store.root,rel).is_dir() for rel in r['roots']):
            r['status']='restored_for_rework';save(store,r)
        raise
    r['quarantine_verified'] = True; save(store, r)
    remove_quarantine(store, r)
    r.update(status='removed', removed_at=dd.stamp(), local_bytes_removed=sum(v['bytes'] for v in r['members'].values()))
    save(store, r); return r


def restore(store, job):
    r = record(store, job)
    if not r or r['status'] not in ('removed','restoring'): raise ValueError('Job is not a removed cloud archive')
    p = validate_zip(r)
    if r['status']=='removed' and any(safe_output(store.root, rel).exists() for rel in r['roots']):
        raise ValueError('Local outputs already exist; restore never overwrites them')
    base=safe_output(store.root,'outputs/.archive-restore/'+digest([job,r['sha256']]))
    if base.is_symlink():raise ValueError('Unsafe restore staging')
    if r['status']=='removed':
        if base.exists():raise ValueError('Unrecorded restore staging exists')
        r.update(status='restoring',restore_staging=str(base),restored_roots=[]);save(store,r)
    base.mkdir(parents=True,exist_ok=True)
    with zipfile.ZipFile(p) as z:
        for rel in r['roots']:
            target=safe_output(store.root,rel)
            expected={k:v for k,v in plain_members(r).items() if k.startswith(rel+'/')}
            if target.exists():
                if inventory(store,[rel])!=expected:raise ValueError('Partially restored local outputs changed')
                continue
            for member,info in r['members'].items():
                if not member.startswith(rel+'/'):continue
                staged=base/member
                if staged.is_symlink():raise ValueError('Symlinked restore staging member')
                staged.parent.mkdir(parents=True,exist_ok=True)
                if staged.exists() and desktop.sha(staged)==info['sha256']:continue
                partial=staged.with_name(staged.name+'.restore-partial')
                if partial.is_symlink():raise ValueError('Symlinked restore partial')
                with z.open(member) as source,partial.open('wb') as f:
                    shutil.copyfileobj(source,f,1024*1024);f.flush();os.fsync(f.fileno())
                if desktop.sha(partial)!=info['sha256']:raise ValueError('Restored member hash differs')
                os.replace(partial,staged)
            target.parent.mkdir(parents=True,exist_ok=True)
            exclusive_rename(base/rel,target)
            r['restored_roots'].append(rel);save(store,r)
    shutil.rmtree(base)
    r.update(status='restored_for_rework', restored_at=dd.stamp()); save(store, r)
    return r


def exclusive_rename(source, target):
    import ctypes
    import sys
    libc = ctypes.CDLL(None, use_errno=True)
    if sys.platform == 'darwin':
        result = libc.renamex_np(os.fsencode(source), os.fsencode(target), 0x4)  # RENAME_EXCL
    else:
        result = libc.renameat2(-100, os.fsencode(source), -100, os.fsencode(target), 1)
    if result: raise OSError(ctypes.get_errno(), 'Exclusive output restore failed', str(target))


def live_replacement_outputs(store, raw):
    """Recognize explicit, current source-bound work outside discarded roots."""
    import image_request
    import product_types
    evidence = store.evidence(raw['id'])
    try:
        category = product_types.product_type(evidence)
    except ValueError:
        return False
    for item in evidence.get('assets', []):
        if not item.get('generation_binding') or not item.get('master_sha256'):
            continue
        try:
            path = safe_output(store.root, item['path'])
            if not path.is_file() or path.is_symlink() or raw['id'] not in path.relative_to(store.root / 'outputs').parts:
                continue
            chain = image_request.verify_chain(item['generation_binding'], root=store.root,
                                               expected_master_sha256=item['master_sha256'])
            contract = chain['contract']
            source = contract.get('source_binding') or contract.get('source_schedule_binding') or {}
            if chain['job'] != raw['id'] or source.get('job', raw['id']) != raw['id']:
                continue
            if not raw.get('brief_revision') or source.get('brief_revision') != raw['brief_revision']:
                continue
            if contract.get('product') != evidence.get('product_name') or product_types.product_type(contract) != category:
                continue
            if category in ('handbag', 'jewelry') and contract.get(category + '_identity') != evidence.get(category + '_identity'):
                continue
            master = safe_output(store.root, chain['master_path'])
            if master.is_file() and not master.is_symlink() and raw['id'] in master.relative_to(store.root / 'outputs').parts:
                return True
        except (KeyError, ValueError, OSError, TypeError):
            continue
    return False


def archived_view(store, raw):
    if _CLEANUP_CURRENT_REVIEW.get():return None
    r = record(store, raw['id'])
    if not r or r['status'] not in ('removed', 'removing','restoring'): return None
    j = copy.deepcopy(r['snapshot']); unchanged = fingerprint(store, raw['id']) == r['fingerprint']
    for key in ('assets','delivery_assets','delivery_files'):
        j[key]=[receipt_asset_fields(a.get('asset_id',''))|a for a in j.get(key,[])]
    if r.get('mode')=='final_outputs_only' and not unchanged and (any(reusable_inputs.has_disposable(store.root,rel,[x['path'] for x in r.get('retained_library_inputs',[])]+r.get('kept_paths',[])) for rel in r['roots']) or live_replacement_outputs(store, raw)):return None
    # The dashboard frontend reads evidence, decision and selection_progress on every job; archived snapshots never
    # stored them. Fill them from the retained review and decision so a completed job renders as delivered.
    if hasattr(store, 'evidence') and hasattr(store, 'decision'):
        evidence = store.evidence(raw['id'])
        with store.connect() as c:
            decision = store.decision(c, raw['id'])
        j.setdefault('evidence', evidence)
        j.setdefault('decision', decision)
        if hasattr(store, 'assessment'):
            j.setdefault('assessment', store.assessment(evidence))
        if hasattr(store, 'asset'):
            j.setdefault('reference', store.asset(evidence.get('reference_path')))
            j.setdefault('screenshot', store.asset(evidence.get('screenshot_path')))
    j.setdefault('reference', None)
    j.setdefault('screenshot', None)
    roles = j.get('required_roles') or sorted({a.get('role') for a in j.get('delivery_assets', []) if a.get('role')})
    j.setdefault('selection_progress', {'selected': len(roles), 'total': len(roles), 'percent': 100 if roles else 0})
    j.update(output_archive={'status': r['status'], 'remote_id': r['remote_id'],
             'name': r['destination_name'], 'restore_required': not unchanged},
             can_approve=False, delivery_ready=False, delivery_batch_ready=False)
    if not unchanged:
        j.update(approval_current=False, policy_accepted=False,
                 delivery_holds=['Working outputs were discarded after delivery; explicit new work is required' if r.get('mode')=='final_outputs_only' else 'Archived outputs require explicit restore before rework'])
    return j


def receipt_asset_fields(slot):
    parts=slot.removeprefix('library:').split(':')
    return {'role':parts[0],**({'export_profile':parts[1]} if len(parts)>1 else {})}


CLOUD_COPY_MAPPING = 'cloud-copy-mapping-r1'


def cloud_copy_mapping_path(root, rel):
    """Per-file record of one exact copy removed because Drive holds its verified bytes (own-delivery cohort r2)."""
    return Path(root) / 'data/state/output-archives/cloud-copies' / (hashlib.sha256(rel.encode()).hexdigest()[:32] + '.json')


def member_record(store, rel):
    from file_cache import read_json
    safe_output(store.root, rel)
    folder = store.root / 'data/state/output-archives'
    for p in folder.glob('*.json') if folder.exists() else []:
        r = read_json(p)
        if r['status'] in ('removed', 'removing','restoring') and rel in r['members']: return r
    # A single removed copy of an otherwise unfinished job: its identity and Drive preview, never a job-level hold.
    p = cloud_copy_mapping_path(store.root, rel)
    if p.is_file() and not p.is_symlink():
        r = read_json(p)
        if r.get('revision') == CLOUD_COPY_MAPPING and r.get('path') == rel:
            return {'status': 'removed', 'mode': 'final_outputs_only', 'cloud_copy': True, 'members': {rel: r['member']}}
    return None


def asset(store, rel):
    r = member_record(store, rel)
    if not r: return None
    v = r['members'][rel]
    if not v.get('sha256'):return None
    from urllib.parse import quote
    return {'path': rel, 'url': '/media?path=' + quote(rel), 'sha256': v['sha256'], 'bytes': v['bytes'], **v.get('probe', {})}


def media(store, rel):
    r = member_record(store, rel)
    if not r: raise ValueError('No archived media member')
    if r['members'][rel]['bytes']>64*1024*1024:
        raise ValueError('Large archived media requires explicit job restoration')
    if r.get('cloud_copy'):  # a removed exact copy: its verified Drive copy, following a verified same-ID rename
        import delivered_bytes
        return delivered_bytes.read_bytes(store.root, rel, r['members'][rel]['sha256'])
    if r.get('mode')=='final_outputs_only':
        v=r['members'][rel]; p=Path(v.get('destination',''))
        if not v.get('remote_id') or desktop.drive_id(p)!=v['remote_id'] or store.files.sha256(p)!=v.get('sha256'):
            raise ValueError('Delivered final preview is unavailable or changed')
        return p.read_bytes()
    # Stable File Provider identity caches hashing; previews do not extract or
    # repeatedly scan a multi-GB archive. Destructive paths always rehash fresh.
    p=Path(r['destination'])
    if p.is_symlink() or not p.is_file() or desktop.drive_id(p)!=r['remote_id'] or desktop.drive_id(p.parent)!=r['parent_id']:
        raise ValueError('Archived preview identity changed')
    if p.stat().st_size!=r['bytes'] or store.files.sha256(p)!=r['sha256']:
        raise ValueError('Archived preview bytes changed')
    with zipfile.ZipFile(p) as z: data = z.read(rel)
    if hashlib.sha256(data).hexdigest() != r['members'][rel]['sha256']:
        raise ValueError('Archived preview bytes changed')
    return data


def current_slot_receipts(store):
    with store.connect() as c:
        return c.execute('SELECT t.* FROM desktop_slots s JOIN desktop_transfers t ON t.id=s.transfer_id ORDER BY s.job,s.slot').fetchall()


def inferred_directory_proof(store, rel, owner, rows):
    """One receipt names one file; a shared day folder can hold other slots' work.

    Every regular file under an inferred directory must be the exact source of
    current cloud-verified receipts of the owner with matching local bytes.
    Unknown, undelivered or other-job files hold the whole directory.
    """
    by_source={}
    for t in rows:
        try:body=json.loads(t['body'])
        except (ValueError,TypeError):continue
        if isinstance(body,dict) and body.get('source'):
            by_source.setdefault(Path(body['source']).resolve(),[]).append((t,body))
    start=safe_output(store.root,rel)
    if start.is_symlink() or not start.is_dir():raise ValueError('Inferred output directory missing or unsafe')
    proven={}
    for parent,dirs,files in os.walk(start,followlinks=False):
        if any((Path(parent)/name).is_symlink() for name in dirs):raise ValueError('Symlinked inferred output directory')
        for name in files:
            path=Path(parent)/name;member=path.relative_to(store.root).as_posix()
            if path.is_symlink() or not path.is_file():raise ValueError('Unsafe inferred output member')
            receipts=by_source.get(path.resolve(),[])
            if not receipts or any(t['job']!=owner or body.get('job')!=owner for t,body in receipts):
                raise ValueError('Shared output directory holds undelivered or other-job files: '+member)
            before=identity(path);hashed=desktop.sha(path)
            if identity(path)!=before:raise ValueError('Inferred output changed while hashing')
            if any(t['status']!='cloud_verified' or t['sha256']!=hashed or body.get('sha256')!=hashed
                   or not body.get('cloud_readback') for t,body in receipts):
                raise ValueError('Shared output directory file lacks exact cloud-verified bytes: '+member)
            proven[member]=hashed
    if not proven:raise ValueError('Inferred output directory has no delivered files')
    return proven


def cleanup_delivered_outputs(store, dry_run=False, jobs=None):
    from first_try_cleanup import pin_scope
    with pin_scope():
        return _cleanup_delivered_outputs(store,dry_run=dry_run,jobs=jobs)


def _cleanup_delivered_outputs(store, dry_run=False, jobs=None):
    """Keep verified delivered finals on Drive; discard local working outputs."""
    queue, cfg = store.inputs()
    known = {j['id']:j for j in queue['jobs']}
    rows = current_slot_receipts(store)
    allowed={j['id'] for j in jobs} if jobs else None
    groups = {}
    for row in rows:
        if allowed is None or row['job'] in allowed:groups.setdefault(row['job'],[]).append(row)
    owned=output_root_index(store,set(groups)); holds = []
    category_owners={}; directory_owners={}; inferred={}
    for t in rows:
        source=Path(json.loads(t['body']).get('source',''))
        try:parts=source.relative_to(store.root).parts
        except ValueError:continue
        if len(parts)>=4 and parts[:2] in (('outputs','category-tests'),('outputs','category-roundups')):
            category_owners.setdefault('/'.join(parts[:3]),set()).add(t['job'])
        elif len(parts)>=4 and parts[0]=='outputs' and parts[-2] in ('photos','notes','exports','renders'):
            directory_owners.setdefault('/'.join(parts[:-1]),set()).add(t['job'])
    # A receipt proves one file, never its neighbours: adopt a receipt-inferred
    # category tree or shared folder only when every file in it is a delivered
    # source of that same job. Only exact job-named roots skip this proof.
    for rel,owners in [*category_owners.items(),*directory_owners.items()]:
        if len(owners)!=1 or next(iter(owners)) not in groups or not safe_output(store.root,rel).is_dir():continue
        owner=next(iter(owners));existing=owned.setdefault(owner,[])
        if any(PurePosixPath(rel).is_relative_to(PurePosixPath(prior)) for prior in existing):continue
        try:inferred_directory_proof(store,rel,owner,rows)
        except (ValueError, KeyError, TypeError, OSError) as exc:
            holds.append({'job':owner,'path':rel,'reason':str(exc)});continue
        existing.append(rel);inferred.setdefault(owner,[]).append(rel)
    opened = active_files(); results = []; current_bindings = {}
    # Index declared library inputs once per invocation; unreadable canonical state holds.
    try:declared=reusable_inputs.discover(store.root,store=store);index_error=None
    except (ValueError,OSError) as exc:declared={};index_error=str(exc)
    for job, transfers in groups.items():
        if any(t['status']!='cloud_verified' for t in transfers):
            holds.append({'job':job,'reason':'Current delivery still needs cloud verification'});continue
        old=record(store,job)
        roots=owned.get(job,[])
        if not roots:continue
        try:
            if index_error:raise ValueError(index_error)
            protected=reusable_inputs.protected_within(store.root,roots,declared)
        except (ValueError,OSError) as exc:
            holds.append({'job':job,'reason':'Reusable library input hold: '+str(exc)});continue
        # Roots kept alive only by declared library inputs need no new record.
        if protected and not any(reusable_inputs.has_disposable(store.root,rel,protected) for rel in roots):continue
        try:
            guard_new_work_after_prior_cleanup(store,job,transfers,roots)
            output_scope = output_cleanup_scope(store,roots,None)
            binding = current_cleanup_binding(store,job,transfers,cfg,known.get(job))
            assert_output_cleanup_scope(store,roots,binding,output_scope)
        except (ValueError, KeyError, TypeError, OSError) as exc:
            holds.append({'job':job,'reason':'Current complete delivery proof required: ' + str(exc)});continue
        try:no_borrowed_sources(store,job,roots,{*protected,*(a for v in protected.values() for a in v['aliases'])})
        except (ValueError, OSError) as exc:
            holds.append({'job':job,'reason':str(exc)});continue
        current_bindings[job] = binding
        transfers = binding['transfers']
        if any(x==str(store.root/r) or x.startswith(str(store.root/r)+'/') or x==str(store.root/r).replace('/private/','/',1) for r in roots for x in opened):
            holds.append({'job':job,'reason':'Local output is in use'});continue
        members={}; total=0
        for rel in roots:
            for folder, dirs, names in os.walk(safe_output(store.root,rel),followlinks=False):
                for name in names:
                    p=Path(folder)/name; key=p.relative_to(store.root).as_posix()
                    if p.is_symlink() or key in protected:continue
                    st=p.stat()
                    members[key]={'bytes':st.st_size};total+=st.st_size
        if dry_run:
            results.append({'job':job,'status':'planned','files':len(members),'bytes':total,'library_inputs_retained':len(protected)});continue
        evidence=store.evidence(job); source_assets={a.get('path'):a for a in evidence.get('assets',[])}
        finals=[]
        for t in transfers:
            body=json.loads(t['body']); source=body.get('source')
            try:rel=Path(source).relative_to(store.root).as_posix() if source else None
            except ValueError:rel=None
            if rel and rel in members:
                info=store.asset(rel)
                if not info or info['sha256']!=t['sha256']:
                    holds.append({'job':job,'reason':'A delivered source has newer local bytes'});break
                with store.connect() as c:
                    from desktop_name_migration import effective_receipt
                    body=effective_receipt(c,t['id'],body)
                members[rel].update(sha256=t['sha256'],probe={k:v for k,v in info.items() if k not in ('path','url','sha256','bytes')},remote_id=body.get('remote_id'),destination=body.get('destination'),parent_id=body.get('parent_id'))
                finals.append({**receipt_asset_fields(t['slot']),**source_assets.get(rel,{}),'asset_id':t['slot'],'path':rel,'file':info})
        else:
            raw=known.get(job,{'id':job})
            snapshot={**raw,'assets':[{**a,'file':next((f['file'] for f in finals if f['path']==a.get('path')),None)} for a in evidence.get('assets',[])],
                'delivery_assets':finals,'delivery_files':finals,'delivery':{'status':'uploaded','uploaded':len(transfers),'total':len(transfers)},
                'selected_product':evidence.get('product_name',raw.get('product','')),'required_roles':binding['required_roles'],
                'photo_set_complete':True,'pending_events':0,'delivery_holds':[], 'delivery_blockers':[],
                'worker':{'status':'delivered_local_outputs_removed'},'review_signature':transfers[0]['signature'],
                'can_approve':False,'delivery_ready':False,'delivery_batch_ready':False}
            if binding.get('technical_availability_complete'):
                snapshot.update(technical_availability_complete=True, quality_pass_claimed=False,
                                known_defects=binding['known_defects'])
            if old and old.get('mode')=='final_outputs_only' and old.get('final_transfer_ids')==[t['id'] for t in transfers]:
                members={k:v for k,v in {**old.get('members',{}),**members}.items() if k not in protected}
                snapshot=old['snapshot']
            r={'revision':'delivered-output-cleanup-r1','mode':'final_outputs_only','job':job,'status':'removing',
                'project_root':str(store.root),'roots':roots,'members':members,'snapshot':snapshot,'fingerprint':fingerprint(store,job),
                'remote_id':None,'destination_name':'Delivered finals retained on Google Drive','created_at':dd.stamp(),
                'master_claims':[{'job':job,'master_sha256':a['master_sha256']} for a in evidence.get('assets',[]) if a.get('master_sha256')],
                'cleanup_binding':{k:binding[k] for k in ('review_signature','expected_files','expected_files_sha256','required_roles')},
                'cloud_readback':{'checked_at':dd.stamp(),'basis':'Complete current review signature and exact expected-file cloud_verified receipts; masters and intermediates explicitly discarded'},
                'final_transfer_ids':[t['id'] for t in transfers],'local_bytes_removed':0,
                'retained_library_inputs':[]}
            if binding.get('technical_availability_complete'):
                r['technical_completion']={k:binding[k] for k in ('technical_availability_complete',
                    'quality_pass_claimed','known_defects','retained_evidence','completion_plan')}
                r['cloud_readback']['basis']='Root-enrolled complete required-slot availability and exact local slot hashes and cloud readback; no remote checksum or visual quality pass claimed'
            if binding.get('scope')=='older_copies_of_previously_discarded_delivered_job':
                r['fingerprint']=old['fingerprint']
            if old and (old.get('mode')!='final_outputs_only' or old.get('fingerprint')!=r['fingerprint'] or old.get('final_transfer_ids')!=r['final_transfer_ids']):
                hp=journal(store,job).parent/'history';hp.mkdir(parents=True,exist_ok=True)
                retained=hp/(digest([job,old.get('sha256'),old.get('created_at'),old.get('fingerprint'),old.get('final_transfer_ids')])+'.json')
                if not retained.exists():retained.write_text(json.dumps(old))
            try:
                assert_cleanup_binding_current(store,job,binding)
                assert_output_cleanup_scope(store,roots,binding,output_scope)
                # Receipts can move after inventory; re-prove adopted folders from current slots.
                if inferred.get(job):
                    latest_rows=current_slot_receipts(store)
                    for rel in inferred[job]:inferred_directory_proof(store,rel,job,latest_rows)
                no_borrowed_sources(store,job,roots,{*protected,*(a for v in protected.values() for a in v['aliases'])})
                # Change-aware recheck of the whole indexed domain before any unlink.
                fresh=reusable_inputs.refresh(store.root,declared,store=store)
                if set(reusable_inputs.protected_within(store.root,roots,fresh))!=set(protected):
                    raise ValueError('Reusable library input declarations changed before removal')
                r['retained_library_inputs']=retained_inputs(store,job,roots,protected,fresh)
            except (ValueError, KeyError, TypeError, OSError) as exc:
                holds.append({'job':job,'reason':str(exc)});continue
            save(store,r)
            reusable_inputs.forget_declarers(declared,store.root,roots,r['retained_library_inputs'],'output-archive:'+job)
            try:
                for rel in roots:
                    p=safe_output(store.root,rel)
                    if p.is_dir():reusable_inputs.remove_except(p,protected,store.root)
            except (ValueError,OSError) as exc:
                holds.append({'job':job,'reason':'Leaf removal stopped: '+str(exc)});continue
            r.update(status='removed',removed_at=dd.stamp(),local_bytes_removed=total);save(store,r)
            results.append({'job':job,'status':'removed','files':len(members),'local_bytes_removed':total,'library_inputs_retained':len(protected)})
    shared,shared_holds=cleanup_shared_batches(store,groups,opened,dry_run=dry_run,current_bindings=current_bindings,declared=None if index_error else declared)
    holds.extend(shared_holds)
    staging=desktop.prune_staging(store,cfg.get('desktop_delivery',{}).get('staging_retention_days',14),opened=opened) if not dry_run else None
    from state_patch import prune_backups
    backups=prune_backups(store.root,keep=2) if not dry_run else None
    return {'status':'partial' if holds else 'complete','jobs':results,'shared_batches':shared,'holds':holds,'staging':staging,'state_backups':backups,'local_bytes_removed':sum(j.get('local_bytes_removed',0) for j in results+shared)}


def run(store, jobs, cfg, dry_run=False):
    """At most one full job archive operation per normal locked desktop tick."""
    if not desktop.uploads_enabled(cfg) or cfg.get('desktop_delivery', {}).get('output_archive', {}).get('enabled') is not True:
        return {'status': 'disabled'}
    if cfg.get("desktop_delivery",{}).get("output_archive",{}).get("mode")=="final_outputs_only":
        return cleanup_delivered_outputs(store,dry_run=dry_run,jobs=jobs)
    # Finish or verify one pending archive before allocating another cache copy.
    folder = store.root / 'data/state/output-archives'
    for path in folder.glob('*.json') if folder.exists() else []:
        r = json.loads(path.read_text())
        if r['status'] in ('packaging', 'awaiting_drive_id', 'awaiting_cloud_verification'):
            if not dry_run and r['status']=='packaging':r=recover_packaging(store,r['job'])
            if not dry_run and r['status'] == 'awaiting_drive_id': r = reconcile(store, r['job'])
            return {'status': r['status'], 'job': r['job'], 'remote_id': r.get('remote_id'),
                    'reason': 'Exact archive cloud byte verification required before local cleanup'}
    jobs=list(jobs)+library_candidates(store,{j['id'] for j in jobs})
    holds=[]
    for j in jobs:
        r = record(store, j['id'])
        if r and r['status'] in ('cloud_verified', 'removing'):
            if dry_run:return {'status':'planned_cleanup','job':j['id']}
            try:return concise(cleanup(store,j['id']))
            except (ValueError,OSError) as exc:
                holds.append({'job':j['id'],'reason':str(exc)});continue
        if r and r['status'] not in ('restored_for_rework',): continue
        if r and r['status']=='restored_for_rework':
            try:
                if completed(store,j)==r['delivery_binding']:continue
            except (ValueError,KeyError):continue
        try: completed(store, j); roots_for(store, j['id'],j.get('archive_roots'))
        except (ValueError, KeyError): continue
        if dry_run: return package(store, j, Path('/unused'), 'unused', dry_run=True)
        desktop.config_paths(cfg)
        root = Path(cfg['desktop_delivery']['account_root']) / 'My Drive'
        if root.is_symlink() or not root.is_dir(): raise ValueError('Private personal Drive root unavailable')
        parent_id = desktop.drive_id(root)
        import celebrity_library
        folder = celebrity_library.ensure_folder(store, root, parent_id, 'Belle House Output Archives')
        if not folder: return {'status': 'awaiting_archive_folder_id'}
        try:return concise(package(store, j, *folder))
        except (ValueError,OSError) as exc:
            reserved=record(store,j['id'])
            if reserved and reserved['status']=='packaging':
                return {'status':'held_packaging','job':j['id'],'reason':str(exc)}
            holds.append({'job':j['id'],'reason':str(exc)});continue
    return {'status': 'no_completed_job_ready','holds':holds}


def concise(r):
    return {k:r[k] for k in ('status','job','remote_id','destination_name','bytes','local_bytes_removed') if k in r}


def library_candidates(store,known):
    """Completed dedicated category output jobs that are outside the schedule queue."""
    groups={}
    with store.connect() as c:
        rows=c.execute('SELECT t.* FROM desktop_slots s JOIN desktop_transfers t ON t.id=s.transfer_id ORDER BY s.job,s.slot').fetchall()
    for row in rows:
        if row['job'] in known:continue
        groups.setdefault(row['job'],[]).append(row)
    result=[]
    for job,rows in groups.items():
        if any(r['status']!='cloud_verified' for r in rows):continue
        assets=[];roots=set()
        for row in rows:
            b=json.loads(row['body']);p=Path(b.get('source',''))
            try:rel=p.relative_to(store.root).as_posix()
            except ValueError:break
            parts=PurePosixPath(rel).parts
            if len(parts)<4 or parts[:2] not in (('outputs','category-tests'),('outputs','category-roundups')):break
            roots.add('/'.join(parts[:3]))
            info=store.asset(rel)
            if not info or info['sha256']!=row['sha256']:break
            assets.append({'asset_id':row['slot'],'archive_slot':row['slot'],'role':'archive','path':rel,'file':info})
        else:
            if assets:result.append({'id':job,'archive_roots':sorted(roots),'photo_set_complete':True,
                'assets':assets,'delivery_assets':assets,'delivery_files':assets,'delivery':{'status':'uploaded'}})
    return result

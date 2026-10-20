"""Calendar-horizon first-try delivery. Workflow completion publishes explicitly enrolled posting dates
today..today+7 (local date, any hour); each later date gets one saved event and one LaunchOnlyOnce
launchd wake at posting_date-7 09:00. No polling, generation, retry or connector upload."""
import hashlib,json,os,plistlib,sqlite3,subprocess
from datetime import date,datetime,timedelta,timezone
from pathlib import Path
from zoneinfo import ZoneInfo
import delivery_schedule
import desktop_delivery as desktop
import first_try_delivery as ftd
from desktop_prepared_delivery import require,require_lock
REVISION='calendar-horizon-events-r1'
PREFIX=desktop.LABEL+'.release'
ENROLLMENT='data/state/first-try-delivery-pending.json'

def label(day):return f'{PREFIX}.{day}'
def plist_path(day):return Path.home()/'Library/LaunchAgents'/f'{label(day)}.plist'
def event_path(root,day):return Path(root)/'data/state/delivery-events'/f'{day}.event.json'
def _read(p):return json.loads(Path(p).read_text()) if Path(p).is_file() else None

def _write(p,data):
    p.parent.mkdir(parents=True,exist_ok=True);tmp=p.with_suffix('.tmp')
    tmp.write_bytes(data if isinstance(data,bytes) else json.dumps(data,indent=2,sort_keys=True).encode());tmp.replace(p)

def enrollment(root):
    """Exact root enrollment lineage: enrollment bytes plus its pinned manifest. None when absent."""
    p=Path(root)/ENROLLMENT
    if not p.is_file():return None
    raw=p.read_bytes();manifest=ftd.pending_manifest(root)
    require(p.read_bytes()==raw,'Enrollment changed while reading')
    return {'sha256':hashlib.sha256(raw).hexdigest(),'manifest':{'path':str(manifest),'sha256':json.loads(raw)['manifest']['sha256']}}

def runtime(root):
    rt=_read(Path(root)/'data/state/delivery-runtime.json')
    require(rt and Path(rt.get('python','')).is_file() and rt.get('path'),'Delivery runtime missing; run install')
    return rt

def _probe(store,nonce):
    access=desktop.probe_access(store,nonce)
    require(access.get('ok'),'Drive runtime probe failed: '+str(access.get('error'))[:200]);return True

def _delivered(store,job,slot,sha,live):
    """Exact handed/verified slot still bound to the CURRENT row, route and owned destination (as recheck_before_write).
    ftd.current_job runs once per job per invocation (`live`); a failure is cached, reported and the slot stays pending."""
    from desktop_name_migration import effective_receipt
    carousel=str(slot).startswith('carousel-')  # r144 proposal: a companion's carousel slots have their own route
    try:key=ftd.delivery_key(store,job,carousel)
    except (ValueError,OSError,KeyError,TypeError) as exc:  # unreadable scope: this job holds, the run continues
        live[job]='Delivery route unresolved: '+str(exc);return False
    with store.connect() as c:
        row=c.execute('SELECT t.id,t.status,t.sha256,t.signature,t.body FROM desktop_slots s JOIN desktop_transfers t ON t.id=s.transfer_id WHERE s.job=? AND s.slot=?',(job,slot)).fetchone()
        if not row or row['sha256']!=sha or row['status'] not in ('handed_to_drive','cloud_verified'):return False
        try:b=effective_receipt(c,row['id'],json.loads(row['body'] or '{}'))  # an authenticated same-ID rename names the current file
        except ValueError as exc:  # unresolved or changed migration: unverifiable, never delivered, holds publishing
            live[key]='Filename migration unresolved: '+str(exc);return False
    if key not in live:
        try:j,cfg=ftd.current_job(store,job,**({'carousel_member':True} if carousel else {}));live[key]=(j['review_signature'],j['route']['id'],str(desktop.destination(j,cfg)),j,cfg)
        except (ValueError,OSError,KeyError) as exc:live[key]=str(exc)
    if isinstance(live[key],str):return False
    sig,parent,dest,j,cfg=live[key]
    if not (row['signature']==b.get('signature') and b.get('parent_id')==parent and str(Path(b.get('destination') or '.').parent)==dest):
        return False
    if sig!=row['signature'] and not ftd.moved_since(store,j,cfg,b.get('source_sha256'),row['signature']):
        return False  # any other change of the current row keeps the member pending
    with store.connect() as c:marker=desktop.content_marker(c,row['id'])
    try:present=desktop.delivered_copy_present(b,marker)  # the recorded file must still be the one in Drive
    except OSError as exc:  # unverifiable is not delivered, and it holds publishing (reported like a live-binding failure)
        live[key]='Drive copy unverifiable: '+str(exc);return False
    with store.connect() as c:
        if present:  # a local copy just proven byte-exact moves its marker to the time Drive settled on
            desktop.refresh_content_marker(c,row['id'],b,b['destination'])
        else:  # disproved (missing, replaced, resized or other bytes): never vouch for it again, local or evicted
            desktop.drop_content_marker(c,row['id'])
    return present

def subsets(store,ident,today,live):
    """Immutable per-date subsets of the pinned manifest. Past dates and exact delivered members are dropped
    before any source is pinned, so cleaned delivered outputs never block a later date."""
    raw=Path(ident['manifest']['path']).read_bytes()
    require(hashlib.sha256(raw).hexdigest()==ident['manifest']['sha256'],'Enrolled manifest changed')
    m=json.loads(raw);dates={j['id']:j['date'] for j in store.inputs()[0]['jobs']};groups={};unresolved=set()
    for r in m['exports']:
        day=dates.get(r['job'])
        if day is None:unresolved.add(r['job'])
        elif date.fromisoformat(day)>=today and not _delivered(store,r['job'],r['slot'],r['sha256'],live):groups.setdefault(day,[]).append(r)
    out={}
    for day,rows in sorted(groups.items()):
        body={**{k:v for k,v in m.items() if k!='exports'},'exports':rows,'derived_from':{'enrollment_sha256':ident['sha256'],'manifest':ident['manifest'],'posting_date':day}}
        data=json.dumps(body,indent=2,sort_keys=True).encode();digest=hashlib.sha256(data).hexdigest()
        p=event_path(store.root,day).with_name(f'{day}-{digest[:16]}.manifest.json')
        if not p.is_file():_write(p,data)
        require(desktop.sha(p)==digest,'Subset manifest changed: '+str(p))
        out[day]={'path':str(p),'sha256':digest}
    return out,sorted(unresolved)

def unresolved_jobs(store,ident):
    """Enrolled jobs missing from the current queue. Any one holds every publish of the enrollment, including a
    saved wake whose own subset is complete (AGENTS r125 unknown-job hold)."""
    raw=Path(ident['manifest']['path']).read_bytes()
    require(hashlib.sha256(raw).hexdigest()==ident['manifest']['sha256'],'Enrolled manifest changed')
    jobs={j['id'] for j in store.inputs()[0]['jobs']}
    return sorted({r['job'] for r in json.loads(raw)['exports'] if r['job'] not in jobs})

def verify_subset(store,event):
    """The saved subset must derive exactly from the event's pinned manifest and lineage, for its date only."""
    sub=json.loads(ftd.pin(store.root,event['subset']).read_text());orig=json.loads(ftd.pin(store.root,event['manifest']).read_text())
    require(sub.get('derived_from')=={'enrollment_sha256':event['enrollment_sha256'],'manifest':event['manifest'],'posting_date':event['posting_date']},'Subset lineage differs from saved event')
    require({k:v for k,v in sub.items() if k not in ('exports','derived_from')}=={k:v for k,v in orig.items() if k!='exports'},'Subset header differs from pinned manifest')
    dates={j['id']:j['date'] for j in store.inputs()[0]['jobs']}
    require(sub['exports'] and all(r in orig['exports'] and dates.get(r['job'])==event['posting_date'] for r in sub['exports']),'Subset member outside pinned manifest/date')

def _pending_slots(store,subset,live):
    # Exact members: a re-enrollment with other bytes for the same job and slot must not hide the pending original.
    rows=json.loads(ftd.pin(store.root,subset).read_text())['exports']
    return {(r['job'],r['slot'],r['sha256']) for r in rows if not _delivered(store,r['job'],r['slot'],r['sha256'],live)}

def retire(day):
    """Unload and unlink another date's wake. A wake never calls this for itself."""
    unloaded=subprocess.run(['launchctl','bootout',f'gui/{os.getuid()}/{label(day)}'],capture_output=True).returncode==0
    p=plist_path(day);existed=p.exists();p.unlink(missing_ok=True)
    return {'posting_date':day,'unloaded':unloaded,'plist_unlinked':existed}

def arm(store,day,subset,ident,rt,cfg):
    h=delivery_schedule.calendar_horizon({'date':day},cfg)
    event={'revision':REVISION,'posting_date':day,'label':label(day),'release_at':h['release_at'],'deadline':h['deadline'],
           'enrollment_sha256':ident['sha256'],'manifest':ident['manifest'],'subset':subset,'status':'armed'}
    if _read(event_path(store.root,day))!=event:_write(event_path(store.root,day),event)
    wake=datetime.fromisoformat(h['release_at']).astimezone()  # launchd fires in the Mac's own zone
    log=str(desktop.worker_log())
    data=plistlib.dumps({'Label':label(day),'ProgramArguments':[rt['python'],str(store.root/'scripts/desktop_delivery.py'),'release-event','--day',day],
        'WorkingDirectory':str(store.root),'StartCalendarInterval':{'Month':wake.month,'Day':wake.day,'Hour':wake.hour,'Minute':wake.minute},
        'LaunchOnlyOnce':True,'ProcessType':'Background','StandardOutPath':log,'StandardErrorPath':log,
        'EnvironmentVariables':{'PYTHONUNBUFFERED':'1','PATH':rt['path']}})
    p=plist_path(day);target=f'gui/{os.getuid()}/{label(day)}'
    # Matching plist bytes prove nothing alone (a crash between write and bootstrap leaves an unloaded file):
    # unchanged only when launchd reports the agent loaded, otherwise reload it.
    if p.is_file() and p.read_bytes()==data and subprocess.run(['launchctl','print',target],capture_output=True).returncode==0:return {**event,'wake':'unchanged'}
    p.parent.mkdir(parents=True,exist_ok=True);p.write_bytes(data);os.chmod(p,0o600)
    result=desktop.launchd_reload(f'gui/{os.getuid()}',label(day),p)
    if result.returncode:p.unlink(missing_ok=True);raise ValueError('launchctl bootstrap failed: '+result.stderr.strip()[-200:])
    return {**event,'wake':'loaded'}

def workflow_finished(store,*,desktop_lock,now=None):
    """Locked root trigger: publish due date subsets now, arm later ones, hold superseded events that would lose members."""
    require_lock(store,desktop_lock)
    ident=enrollment(store.root)
    if ident is None:return {'revision':REVISION,'status':'no_enrollment','celebrity_library':_library_boundary(store,desktop_lock,False),
                             'theme_library':_theme_library_boundary(store,False)}
    cfg=store.inputs()[1];require(cfg.get('delivery_policy',{}).get('mode')=='calendar_horizon','calendar_horizon delivery mode is not active')
    rt=runtime(store.root);now=now or datetime.now(timezone.utc)
    today=now.astimezone(ZoneInfo(cfg['delivery_policy'].get('timezone','Asia/Ho_Chi_Minh'))).date()
    live={};groups,unresolved=subsets(store,ident,today,live);out={'published':[],'armed':[],'held':[],'retired':[]};probed=stopped=False
    days=sorted(set(groups)|{p.name.split('.')[0] for p in event_path(store.root,'x').parent.glob('*.event.json')})
    for day in days:
        p=event_path(store.root,day);event=_read(p);subset=groups.get(day);armed=bool(event) and event.get('status')=='armed'
        try:
            if armed and datetime.fromisoformat(event['deadline'])<=now:
                _write(p,{**event,'status':'expired'});out['retired'].append(retire(day))
                out['held'].append({'posting_date':day,'status':'expired_without_release'});continue
            if armed and (event['enrollment_sha256'],event['subset'])!=(ident['sha256'],subset):
                lost=sorted(_pending_slots(store,event['subset'],live)-(_pending_slots(store,subset,live) if subset else set()))
                if lost:
                    out['held'].append({'posting_date':day,'status':'superseded_event_hold','undelivered_slots':[list(x) for x in lost],'event_enrollment_sha256':event['enrollment_sha256']});continue
            if subset is None:
                if armed:_write(p,{**event,'status':'superseded'});out['retired'].append(retire(day))
                continue
            if date.fromisoformat(day)>today+timedelta(days=7):
                out['armed'].append(arm(store,day,subset,ident,rt,cfg));continue
            if stopped:  # a blocked/recovered publisher stops this run; the saved event (if any) stays armed
                out['held'].append({'posting_date':day,'status':'held_after_blocked_publish'});continue
            if unresolved:  # an enrolled job missing from the queue holds every publish, not only the final status
                out['held'].append({'posting_date':day,'status':'unresolved_jobs_hold','unresolved_jobs':sorted(unresolved)});continue
            unverified=sorted(k for k,v in live.items() if isinstance(v,str))
            if unverified:  # an unverifiable job or Drive copy holds every publish; later dates still arm above
                out['held'].append({'posting_date':day,'status':'unverified_jobs_hold','jobs':unverified});continue
            if armed:_write(p,{**event,'status':'superseded_by_workflow'});out['retired'].append(retire(day))
            probed=probed or _probe(store,'workflow-finished')
            try:res=ftd.publish(store,subset['path'],desktop_lock=desktop_lock)
            except Exception as exc:  # any publisher error (e.g. a locked database), not only expected ones
                # The publisher may have written before raising: stop this run's publishing like blocked; no retry here.
                stopped=True;res={'status':'exception','reason':str(exc)}
                out['held'].append({'posting_date':day,'status':'held_publish_exception','reason':str(exc)})
            else:
                stopped=res.get('status')=='blocked'
                out['published'].append({'posting_date':day,'subset':subset,'publish':res})
            if armed:_write(p,{**event,'status':'superseded_by_workflow','publish_status':res.get('status')})  # as week events
        except (ValueError,OSError,KeyError,TypeError,sqlite3.Error) as exc:
            out['held'].append({'posting_date':day,'status':'held','reason':str(exc)})
    out['held']+=[{'job':k,'status':'live_binding_unverified','reason':v} for k,v in sorted(live.items()) if isinstance(v,str)]
    blocked=any(x['publish'].get('status')=='blocked' for x in out['published']) or any(
        x.get('status')=='held_publish_exception' for x in out['held'])  # an exception stops the run like blocked (r132)
    out['celebrity_library']=_library_boundary(store,desktop_lock,stopped)
    out['theme_library']=_theme_library_boundary(store,stopped)
    return {'revision':REVISION,'status':'blocked' if blocked else 'held' if out['held'] or unresolved else 'workflow_finished','enrollment_sha256':ident['sha256'],**out,'unresolved_jobs':unresolved,'quality_pass_claimed':False}

def _theme_library_boundary(store,stopped):
    """theme-library-r1 exact-byte library copies of delivered carousels, under the caller's held lock; isolated."""
    if stopped:return {'status':'held_after_blocked_publish'}
    import desktop_delivery
    return desktop_delivery.theme_library_maintenance(store,dry_run=False)

def _library_boundary(store,desktop_lock,stopped):
    """Consume only recorded exact celebrity mirror obligations under this held lock; reported apart from dated publishing."""
    if stopped:return {'status':'held_after_blocked_publish'}
    try:
        import celebrity_library
        return celebrity_library.consume_obligations(store,desktop_lock)
    except (ValueError,OSError,KeyError,TypeError) as exc:
        return {'status':'held','reason':str(exc)}

def release_event(store,day,*,desktop_lock,now=None):
    """One saved wake. It unlinks its own plist and never boots itself out (LaunchOnlyOnce already
    prevents a rerun this session), then publishes only its pinned subset when the saved event, the root
    enrollment lineage and the actual execution time in [release_at, end of posting date) all match."""
    require_lock(store,desktop_lock);now=now or datetime.now(timezone.utc)
    p=event_path(store.root,day);event=_read(p)
    valid=bool(event) and event.get('revision')==REVISION and event.get('posting_date')==day and event.get('label')==label(day)
    early=valid and now<datetime.fromisoformat(event['release_at'])
    plist=plist_path(day);unlinked=not early and plist.exists()
    if unlinked:plist.unlink()
    base={'revision':REVISION,'posting_date':day,'plist_unlinked':unlinked,'self_bootout':False}
    if not valid:return {**base,'status':'held','reason':'No matching saved event'}
    # AGENTS r132: a leftover per-date wake never publishes under another mode; its event stays as saved for rollback.
    if store.inputs()[1].get('delivery_policy',{}).get('mode')!='calendar_horizon':return {**base,'status':'held','reason':'Day wake runs only under calendar_horizon; saved event stays '+event['status']}
    if event['status']!='armed':return {**base,'status':'held','reason':'Saved event already '+event['status']}
    if early or now>=datetime.fromisoformat(event['deadline']):return {**base,'status':'held','reason':'Execution time outside saved release_at..end of posting date'}
    ident=enrollment(store.root)
    if ident is None or (ident['sha256'],ident['manifest'])!=(event['enrollment_sha256'],event['manifest']):
        return {**base,'status':'held','reason':'Root enrollment missing or changed since arming; this event never consumes another manifest'}
    verify_subset(store,event);runtime(store.root)
    unresolved=unresolved_jobs(store,ident)
    if unresolved:  # before claiming anything, as workflow-finished does; the saved event stays armed
        return {**base,'status':'held','reason':'Enrolled job missing from the queue; saved event stays armed for workflow-finished','unresolved_jobs':unresolved}
    live={};pending=_pending_slots(store,event['subset'],live)
    unverified=sorted(k for k,v in live.items() if isinstance(v,str))
    if unverified:  # before claiming or publishing anything, as workflow-finished does; the saved event stays armed
        return {**base,'status':'held','reason':'Unverifiable job or Drive copy; saved event stays armed for workflow-finished','jobs':{k:live[k] for k in unverified}}
    # Only members not exactly delivered since arming are submitted, through an immutable execution manifest.
    rows=[r for r in json.loads(ftd.pin(store.root,event['subset']).read_text())['exports'] if (r['job'],r['slot'],r['sha256']) in pending]
    if not rows:
        _write(p,{**event,'status':'consumed','claimed_at':now.isoformat(),'publish_status':'no_pending'})
        return {**base,'status':'no_pending','publish':None,'celebrity_library':_library_boundary(store,desktop_lock,False)}
    execution=_execution(store,event,rows);_probe(store,'release-'+day)
    _write(p,{**event,'status':'claimed','claimed_at':now.isoformat(),'execution':execution})
    result=ftd.publish(store,execution['path'],desktop_lock=desktop_lock)
    _write(p,{**event,'status':'consumed','claimed_at':now.isoformat(),'execution':execution,'publish_status':result.get('status')})
    library=_library_boundary(store,desktop_lock,result.get('status')=='blocked')
    return {**base,'status':'blocked' if result.get('status')=='blocked' else 'released','publish':result,'celebrity_library':library}

def _execution(store,event,rows):
    """Immutable execution manifest for one day wake: only the saved subset's pending rows, bound to that subset and
    the pinned manifest. Content-addressed, since transfers pin it for recheck and recovery."""
    sub=json.loads(ftd.pin(store.root,event['subset']).read_text())
    body={**{k:v for k,v in sub.items() if k!='exports'},'exports':rows,'derived_from':{**sub['derived_from'],'subset':event['subset']}}
    data=json.dumps(body,indent=2,sort_keys=True).encode();digest=hashlib.sha256(data).hexdigest()
    path=event_path(store.root,event['posting_date']).parent/f"{event['posting_date']}-exec-{digest[:16]}.manifest.json"
    if not path.is_file():_write(path,data)
    require(desktop.sha(path)==digest,'Day execution manifest changed: '+str(path))
    return {'path':str(path),'sha256':digest}

def busy(day):
    """Lock busy at the wake: no retry loop. The saved event stays armed, and the next locked
    workflow-finished publishes the date while it is inside its horizon."""
    p=plist_path(day);existed=p.exists();p.unlink(missing_ok=True)
    return {'revision':REVISION,'status':'worker_busy','posting_date':day,'event':'armed_pending','plist_unlinked':existed,'self_bootout':False,'action':'run workflow-finished'}

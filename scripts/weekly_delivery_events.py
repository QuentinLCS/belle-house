"""Weekly first-try delivery (AGENTS r132; opt-in delivery_policy.mode weekly_horizon). Every enrolled posting
date of a Monday-Sunday week releases together at the previous Monday 09:00 local. Workflow completion publishes
released weeks now (never a past date) and arms one saved event and one LaunchOnlyOnce `release-week` wake per
later week, in a namespace apart from the r125 per-date events. No polling, generation, retry or connector upload."""
import hashlib,json,os,plistlib,sqlite3,subprocess
from datetime import date,datetime,timezone
from pathlib import Path
from zoneinfo import ZoneInfo
import delivery_events as events
import delivery_schedule
import desktop_delivery as desktop
import first_try_delivery as ftd
from desktop_prepared_delivery import require,require_lock
REVISION='weekly-horizon-events-r1'
MODE='weekly_horizon'
COVERAGE='enrolled_manifest_only'  # queue rows outside the enrolled manifest are never counted as delivered
PREFIX=desktop.LABEL+'.weekly'

def label(week):return f'{PREFIX}.{week}'
def plist_path(week):return Path.home()/'Library/LaunchAgents'/f'{label(week)}.plist'
def event_dir(root):return Path(root)/'data/state/weekly-delivery-events'
def event_path(root,week):return event_dir(root)/f'{week}.event.json'
def migration_path(root,day,sha):return event_dir(root)/'day-migrations'/f'{day}.{sha[:16]}.json'
def _zone(cfg):return ZoneInfo(cfg.get('delivery_policy',{}).get('timezone','Asia/Ho_Chi_Minh'))
def _week(day):return delivery_schedule.week_start(date.fromisoformat(day)).isoformat()
def _rows(store,subset):return json.loads(ftd.pin(store.root,subset).read_text())['exports']
def _keys(rows):return {(r['job'],r['slot'],r['sha256']) for r in rows}

def _pending_rows(store,subset,live,today):
    """Exact saved members still to publish: dated today or later (a job missing from the queue stays pending, so it
    holds) and not exactly delivered. Only the saved subset's own rows are read, never the current manifest."""
    dates={j['id']:j['date'] for j in store.inputs()[0]['jobs']}
    return [r for r in _rows(store,subset) if (r['job'] not in dates or date.fromisoformat(dates[r['job']])>=today)
            and not events._delivered(store,r['job'],r['slot'],r['sha256'],live)]

def subsets(store,ident,today,live):
    """Immutable per-week subsets of the pinned manifest. Past dates and exact delivered members are dropped
    before any source is pinned, so cleaned delivered outputs never block a later week."""
    raw=Path(ident['manifest']['path']).read_bytes()
    require(hashlib.sha256(raw).hexdigest()==ident['manifest']['sha256'],'Enrolled manifest changed')
    m=json.loads(raw);dates={j['id']:j['date'] for j in store.inputs()[0]['jobs']};groups={};unresolved=set()
    for r in m['exports']:
        day=dates.get(r['job'])
        if day is None:unresolved.add(r['job'])
        elif date.fromisoformat(day)>=today and not events._delivered(store,r['job'],r['slot'],r['sha256'],live):groups.setdefault(_week(day),[]).append(r)
    out={}
    for week,rows in sorted(groups.items()):
        body={**{k:v for k,v in m.items() if k!='exports'},'exports':rows,'derived_from':{'enrollment_sha256':ident['sha256'],'manifest':ident['manifest'],'week_start':week}}
        data=json.dumps(body,indent=2,sort_keys=True).encode();digest=hashlib.sha256(data).hexdigest()
        p=event_dir(store.root)/f'{week}-{digest[:16]}.manifest.json'
        if not p.is_file():events._write(p,data)
        require(desktop.sha(p)==digest,'Week subset manifest changed: '+str(p))
        out[week]={'path':str(p),'sha256':digest}
    return out,sorted(unresolved)

def verify_subset(store,event):
    """The saved subset must derive exactly from the event's pinned manifest and lineage, for its week only."""
    sub=json.loads(ftd.pin(store.root,event['subset']).read_text());orig=json.loads(ftd.pin(store.root,event['manifest']).read_text())
    require(sub.get('derived_from')=={'enrollment_sha256':event['enrollment_sha256'],'manifest':event['manifest'],'week_start':event['week_start']},'Week subset lineage differs from saved event')
    require({k:v for k,v in sub.items() if k not in ('exports','derived_from')}=={k:v for k,v in orig.items() if k!='exports'},'Week subset header differs from pinned manifest')
    dates={j['id']:j['date'] for j in store.inputs()[0]['jobs']}
    require(sub['exports'] and all(r in orig['exports'] and r['job'] in dates and _week(dates[r['job']])==event['week_start'] for r in sub['exports']),'Week subset member outside pinned manifest/week')

def retire(week):
    """Unload and unlink another week's wake. A wake never calls this for itself."""
    unloaded=subprocess.run(['launchctl','bootout',f'gui/{os.getuid()}/{label(week)}'],capture_output=True).returncode==0
    p=plist_path(week);existed=p.exists();p.unlink(missing_ok=True)
    return {'week_start':week,'unloaded':unloaded,'plist_unlinked':existed}

def arm(store,week,subset,ident,rt,cfg):
    w=delivery_schedule.week_window(date.fromisoformat(week),_zone(cfg))
    event={'revision':REVISION,'week_start':week,'label':label(week),'release_at':w['release_at'],'deadline':w['deadline'],
           'enrollment_sha256':ident['sha256'],'manifest':ident['manifest'],'subset':subset,'coverage':COVERAGE,'status':'armed'}
    if events._read(event_path(store.root,week))!=event:events._write(event_path(store.root,week),event)
    wake=datetime.fromisoformat(w['release_at']).astimezone()  # launchd fires in the Mac's own zone
    log=str(desktop.worker_log())
    data=plistlib.dumps({'Label':label(week),'ProgramArguments':[rt['python'],str(store.root/'scripts/desktop_delivery.py'),'release-week','--week',week],
        'WorkingDirectory':str(store.root),'StartCalendarInterval':{'Month':wake.month,'Day':wake.day,'Hour':wake.hour,'Minute':wake.minute},
        'LaunchOnlyOnce':True,'ProcessType':'Background','StandardOutPath':log,'StandardErrorPath':log,
        'EnvironmentVariables':{'PYTHONUNBUFFERED':'1','PATH':rt['path']}})
    p=plist_path(week);target=f'gui/{os.getuid()}/{label(week)}'
    # Matching plist bytes prove nothing alone (a crash between write and bootstrap leaves an unloaded file):
    # unchanged only when launchd reports the agent loaded, otherwise reload it.
    if p.is_file() and p.read_bytes()==data and subprocess.run(['launchctl','print',target],capture_output=True).returncode==0:return {**event,'wake':'unchanged'}
    p.parent.mkdir(parents=True,exist_ok=True);p.write_bytes(data);os.chmod(p,0o600)
    result=desktop.launchd_reload(f'gui/{os.getuid()}',label(week),p)
    if result.returncode:p.unlink(missing_ok=True);raise ValueError('launchctl bootstrap failed: '+result.stderr.strip()[-200:])
    return {**event,'wake':'loaded'}

def _day_migrated(store,p,raw,day):
    """A preserved armed r125 day event counts as migrated only while its plist is absent and its receipt names this
    exact file, date and full SHA-256 of these immutable bytes. No receipt, or a plist restored by a rollback, leaves it
    active. A receipt present but unreadable or naming anything else raises, so callers hold instead of skipping."""
    sha=hashlib.sha256(raw).hexdigest();receipt=migration_path(store.root,day,sha)
    if not receipt.exists():return False
    try:r=json.loads(receipt.read_bytes())
    except ValueError:r=None
    require(isinstance(r,dict) and r.get('revision')==REVISION and r.get('posting_date')==day and r.get('day_event')=={'path':str(p),'sha256':sha},'Day event migration receipt invalid: '+str(receipt))
    return not events.plist_path(day).exists()

def _day_conflicts(store,week,keys,today,live):
    """Armed r125 day events of this week holding pending exact members the weekly publish would not carry.
    Publishing the replacement while they stay armed would leave two authorities for one date, so the week holds."""
    out=[]
    for p in sorted(events.event_path(store.root,'x').parent.glob('*.event.json')):
        raw=p.read_bytes();e=json.loads(raw);day=e.get('posting_date','')
        if e.get('revision')!=events.REVISION or e.get('status')!='armed' or day<today.isoformat() or _week(day)!=week:continue
        try:
            if _day_migrated(store,p,raw,day):continue
        except (ValueError,OSError) as exc:
            out.append({'posting_date':day,'reason':str(exc)});continue
        extra=_keys(_pending_rows(store,e['subset'],live,today))-keys
        if extra:out.append({'posting_date':day,'unpublished_members':[list(x) for x in sorted(extra)]})
    return out

def _execution(store,event,rows,today):
    """Immutable execution manifest for one wake: only the saved subset's pending rows, bound to that subset, the
    event week and the pinned manifest. Content-addressed, since transfers pin it for recheck and recovery."""
    sub=json.loads(ftd.pin(store.root,event['subset']).read_text())
    body={**{k:v for k,v in sub.items() if k!='exports'},'exports':rows,'derived_from':{**sub['derived_from'],'subset':event['subset'],'execution_date':today.isoformat()}}
    data=json.dumps(body,indent=2,sort_keys=True).encode();digest=hashlib.sha256(data).hexdigest()
    p=event_dir(store.root)/f"{event['week_start']}-exec-{digest[:16]}.manifest.json"
    if not p.is_file():events._write(p,data)
    require(desktop.sha(p)==digest,'Week execution manifest changed: '+str(p))
    return {'path':str(p),'sha256':digest}

def workflow_finished(store,*,desktop_lock,now=None):
    """Locked root trigger: publish every released week now, arm later ones, hold superseded events that would
    lose members, then retire r125 day wakes whose pending exact members are delivered or in an armed week."""
    require_lock(store,desktop_lock)
    ident=events.enrollment(store.root)
    if ident is None:return {'revision':REVISION,'status':'no_enrollment','celebrity_library':events._library_boundary(store,desktop_lock,False),
                             'theme_library':events._theme_library_boundary(store,False)}
    cfg=store.inputs()[1];require(cfg.get('delivery_policy',{}).get('mode')==MODE,'weekly_horizon delivery mode is not active')
    rt=events.runtime(store.root);now=now or datetime.now(timezone.utc);today=now.astimezone(_zone(cfg)).date()
    live={};groups,unresolved=subsets(store,ident,today,live);out={'published':[],'armed':[],'held':[],'retired':[]};probed=stopped=False;covered=set()
    weeks=sorted(set(groups)|{p.name.split('.')[0] for p in event_dir(store.root).glob('*.event.json')})
    for week in weeks:
        p=event_path(store.root,week);event=events._read(p);subset=groups.get(week);armed=bool(event) and event.get('status')=='armed'
        try:
            if armed and datetime.fromisoformat(event['deadline'])<=now:
                events._write(p,{**event,'status':'expired'});out['retired'].append(retire(week))
                out['held'].append({'week_start':week,'status':'expired_without_release'});continue
            if armed and (event['enrollment_sha256'],event['subset'])!=(ident['sha256'],subset):
                # Past and exactly delivered members leave both sides; a job gone from the queue stays and holds.
                lost=sorted(_keys(_pending_rows(store,event['subset'],live,today))-(_keys(_pending_rows(store,subset,live,today)) if subset else set()))
                if lost:
                    out['held'].append({'week_start':week,'status':'superseded_event_hold','undelivered_members':[list(x) for x in lost],'event_enrollment_sha256':event['enrollment_sha256']});continue
            if subset is None:
                if armed:events._write(p,{**event,'status':'superseded'});out['retired'].append(retire(week))
                continue
            keys=_keys(_rows(store,subset))
            if now<datetime.fromisoformat(delivery_schedule.week_window(date.fromisoformat(week),_zone(cfg))['release_at']):
                out['armed'].append(arm(store,week,subset,ident,rt,cfg));covered|={(*k,week) for k in keys};continue
            if stopped:  # a blocked/recovered publisher stops this run; the saved event (if any) stays armed
                out['held'].append({'week_start':week,'status':'held_after_blocked_publish'});continue
            if unresolved:  # an enrolled job missing from the queue holds every publish, not only the final status
                out['held'].append({'week_start':week,'status':'unresolved_jobs_hold','unresolved_jobs':sorted(unresolved)});continue
            unverified=sorted(k for k,v in live.items() if isinstance(v,str))
            if unverified:  # an unverifiable job or Drive copy holds every publish; later weeks still arm above
                out['held'].append({'week_start':week,'status':'unverified_jobs_hold','jobs':unverified});continue
            conflict=_day_conflicts(store,week,keys,today,live)
            if conflict:
                out['held'].append({'week_start':week,'status':'day_event_conflict_hold','day_events':conflict});continue
            if armed:out['retired'].append(retire(week))
            probed=probed or events._probe(store,'workflow-finished')
            try:res=ftd.publish(store,subset['path'],desktop_lock=desktop_lock)
            except Exception as exc:  # any publisher error (e.g. a locked database), not only expected ones
                # The publisher may have written before raising: stop this run's publishing; no retry here.
                stopped=True;res={'status':'exception','reason':str(exc)}
                out['held'].append({'week_start':week,'status':'held_publish_exception','reason':str(exc)})
            else:
                stopped=res.get('status')=='blocked';out['published'].append({'week_start':week,'subset':subset,'publish':res})
            if armed:events._write(p,{**event,'status':'superseded_by_workflow','publish_status':res.get('status')})
        except (ValueError,OSError,KeyError,TypeError,sqlite3.Error) as exc:
            out['held'].append({'week_start':week,'status':'held','reason':str(exc)})
    out['day_event_migration']=migrate_day_events(store,today,covered,live,now)
    out['held']+=[x for x in out['day_event_migration'] if x['status']!='migrated']
    out['held']+=[{'job':k,'status':'live_binding_unverified','reason':v} for k,v in sorted(live.items()) if isinstance(v,str)]
    out['celebrity_library']=events._library_boundary(store,desktop_lock,stopped)
    out['theme_library']=events._theme_library_boundary(store,stopped)
    return {'revision':REVISION,'status':'blocked' if stopped else 'held' if out['held'] or unresolved else 'workflow_finished','enrollment_sha256':ident['sha256'],**out,'unresolved_jobs':unresolved,'coverage':COVERAGE,'quality_pass_claimed':False}

def migrate_day_events(store,today,covered,live,now):
    """An armed r125 per-date wake is retired only when every still-pending exact member (job, slot, sha256) of its own
    pinned subset is in a weekly subset this run armed with a loaded wake for the week of the event's saved date, or its
    date is past (nothing can publish then). Members a weekly publish delivered are no longer pending; deferred, partial
    or failed members stay pending and hold. Day event files are never rewritten and a separate receipt is kept, so a
    rollback to calendar_horizon re-arms them unchanged. Only a validated receipt skips an event; a corrupt one holds."""
    out=[]
    for p in sorted(events.event_path(store.root,'x').parent.glob('*.event.json')):
        raw=p.read_bytes();event=json.loads(raw)
        if event.get('revision')!=events.REVISION or event.get('status')!='armed':continue
        day=event['posting_date'];sha=hashlib.sha256(raw).hexdigest();receipt=migration_path(store.root,day,sha)
        try:
            if _day_migrated(store,p,raw,day):continue
            past=date.fromisoformat(day)<today
            missing=[] if past else sorted(k for k in _keys(_pending_rows(store,event['subset'],live,today)) if (*k,_week(day)) not in covered)
        except (ValueError,OSError,KeyError) as exc:
            out.append({'posting_date':day,'status':'day_event_migration_hold','reason':str(exc)});continue
        if missing:
            out.append({'posting_date':day,'status':'day_event_migration_hold','uncovered_members':[list(x) for x in missing]});continue
        reason='past_posting_date_never_publishes' if past else 'pending_members_covered_by_weekly_subsets'
        retired=events.retire(day)
        if not receipt.is_file():events._write(receipt,{'revision':REVISION,'posting_date':day,'day_event':{'path':str(p),'sha256':sha},'reason':reason,'retired':retired,'migrated_at':now.isoformat()})
        out.append({'posting_date':day,'status':'migrated','reason':reason,**retired})
    return out

def release_week(store,week,*,desktop_lock,now=None):
    """One saved week wake. It unlinks its own plist and never boots itself out, then publishes when the mode, the
    saved event, the root enrollment lineage and the execution time in [previous Monday 09:00, end of the week) all
    match. Only the saved subset's members dated today or later and not exactly delivered are submitted, through an
    immutable execution manifest; with none left the event is consumed as no_pending and nothing is published."""
    require_lock(store,desktop_lock);now=now or datetime.now(timezone.utc)
    p=event_path(store.root,week);event=events._read(p)
    valid=bool(event) and event.get('revision')==REVISION and event.get('week_start')==week and event.get('label')==label(week)
    early=valid and now<datetime.fromisoformat(event['release_at'])
    plist=plist_path(week);unlinked=not early and plist.exists()
    if unlinked:plist.unlink()
    base={'revision':REVISION,'week_start':week,'plist_unlinked':unlinked,'self_bootout':False,'coverage':COVERAGE}
    if not valid:return {**base,'status':'held','reason':'No matching saved week event'}
    if store.inputs()[1].get('delivery_policy',{}).get('mode')!=MODE:return {**base,'status':'held','reason':'Week wake runs only under weekly_horizon; saved event stays '+event['status']}
    if event['status']!='armed':return {**base,'status':'held','reason':'Saved week event already '+event['status']}
    if early or now>=datetime.fromisoformat(event['deadline']):return {**base,'status':'held','reason':'Execution time outside saved release_at..end of week'}
    ident=events.enrollment(store.root)
    if ident is None or (ident['sha256'],ident['manifest'])!=(event['enrollment_sha256'],event['manifest']):
        return {**base,'status':'held','reason':'Root enrollment missing or changed since arming; this event never consumes another manifest'}
    verify_subset(store,event);events.runtime(store.root)
    unresolved=events.unresolved_jobs(store,ident)
    if unresolved:  # before claiming anything, as workflow-finished does; the saved event stays armed
        return {**base,'status':'held','reason':'Enrolled job missing from the queue; saved event stays armed for workflow-finished','unresolved_jobs':unresolved}
    live={};today=now.astimezone(_zone(store.inputs()[1])).date();rows=_pending_rows(store,event['subset'],live,today)
    conflict=_day_conflicts(store,week,_keys(rows),today,live)
    if conflict:return {**base,'status':'held','reason':'Armed r125 day event holds members this week would not publish; saved event stays armed','day_events':conflict}
    unverified=sorted(k for k,v in live.items() if isinstance(v,str))
    if unverified:  # before claiming or publishing anything, as workflow-finished does; the saved event stays armed
        return {**base,'status':'held','reason':'Unverifiable job or Drive copy; saved event stays armed for workflow-finished','jobs':{k:live[k] for k in unverified}}
    if not rows:
        events._write(p,{**event,'status':'consumed','claimed_at':now.isoformat(),'publish_status':'no_pending'})
        return {**base,'status':'no_pending','publish':None,'celebrity_library':events._library_boundary(store,desktop_lock,False)}
    execution=_execution(store,event,rows,today);events._probe(store,'release-week-'+week)
    events._write(p,{**event,'status':'claimed','claimed_at':now.isoformat(),'execution':execution})
    result=ftd.publish(store,execution['path'],desktop_lock=desktop_lock)
    events._write(p,{**event,'status':'consumed','claimed_at':now.isoformat(),'execution':execution,'publish_status':result.get('status')})
    library=events._library_boundary(store,desktop_lock,result.get('status')=='blocked')
    return {**base,'status':'blocked' if result.get('status')=='blocked' else 'released','publish':result,'celebrity_library':library}

def busy(week):
    """Lock busy at the wake: no retry loop. The saved event stays armed, and the next locked
    workflow-finished publishes the week once it is released."""
    p=plist_path(week);existed=p.exists();p.unlink(missing_ok=True)
    return {'revision':REVISION,'status':'worker_busy','week_start':week,'event':'armed_pending','plist_unlinked':existed,'self_bootout':False,'action':'run workflow-finished'}

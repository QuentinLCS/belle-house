"""Persisted daily release windows. No network or media generation."""
import json
import secrets
from datetime import datetime, time, timedelta, timezone
from zoneinfo import ZoneInfo


GRANT_SCOPES = {'exact_signatures','all_revisions'}
EVENT_MODES = ('calendar_horizon','weekly_horizon')  # AGENTS r125/r132: first-try publishes only through saved events


def init(c):
    c.execute('CREATE TABLE IF NOT EXISTS delivery_release_days(day TEXT PRIMARY KEY, fingerprint TEXT, body TEXT)')
    c.execute('CREATE TABLE IF NOT EXISTS delivery_release_replans(day TEXT, replaced_at TEXT, old_fingerprint TEXT, old_body TEXT, basis TEXT)')


def fingerprint(jobs, policy):
    from drive_delivery import digest
    zone=ZoneInfo(policy.get('timezone','Asia/Ho_Chi_Minh'))
    window=policy.get('release_window_local',{'start':'09:00','end':'11:00'})
    return digest([[(j['id'],j.get('source',{}).get('Post Time')) for j in sorted(jobs,key=lambda j:j['id'])],window,zone.key])


def grant_problem(grant):
    """Why a timing exception is malformed, or None. Malformed grants never apply."""
    if not isinstance(grant,dict) or not grant.get('id'):return 'missing id'
    jobs=grant.get('jobs')
    if not isinstance(jobs,list) or not jobs or not all(isinstance(j,str) and j for j in jobs):return 'jobs must be a non-empty list'
    if not isinstance(grant.get('basis'),str) or not grant['basis'].strip():return 'basis must quote the user instruction'
    try:expires=datetime.fromisoformat(grant.get('expires_at',''))
    except (TypeError,ValueError):return 'expires_at must be an ISO timestamp'
    if expires.tzinfo is None:return 'expires_at needs a timezone'
    scope=grant.get('scope')
    if not isinstance(scope,str) or scope not in GRANT_SCOPES:return 'scope must be exact_signatures or all_revisions'
    if scope=='exact_signatures':
        signatures=grant.get('signatures')
        if not isinstance(signatures,dict) or set(signatures)!=set(jobs) or not all(signatures.values()):
            return 'exact_signatures needs one review signature per job'
    return None


def active_grants(cfg, at=None):
    at=at or datetime.now(timezone.utc)
    out=[]
    for grant in cfg.get('desktop_delivery',{}).get('immediate_exceptions',[]):
        problem=grant_problem(grant)
        if problem:out.append({'id':grant.get('id') if isinstance(grant,dict) else None,'status':'ignored_malformed','problem':problem})
        elif at<datetime.fromisoformat(grant['expires_at']):
            out.append({'id':grant['id'],'status':'active','scope':grant['scope'],'jobs':grant['jobs'],'expires_at':grant['expires_at'],'basis':grant['basis']})
    return out


def posting_time(job, zone):
    raw=str(job.get('source',{}).get('Post Time') or '').strip()
    for fmt in ('%I:%M %p','%H:%M','%H:%M:%S'):
        try:
            clock=datetime.strptime(raw,fmt).time()
            break
        except ValueError:pass
    else:clock=time(0)
    return datetime.combine(datetime.fromisoformat(job['date']).date(),clock,zone)


def release(c, jobs, policy):
    init(c)
    zone=ZoneInfo(policy.get('timezone','Asia/Ho_Chi_Minh'))
    assert jobs and len({j['date'] for j in jobs})==1
    day=jobs[0]['date'];deadline=min(posting_time(j,zone) for j in jobs)-timedelta(hours=168)
    window=policy.get('release_window_local',{'start':'09:00','end':'11:00'})
    binding=fingerprint(jobs,policy)
    old=c.execute('SELECT fingerprint,body FROM delivery_release_days WHERE day=?',(day,)).fetchone()
    if old:
        body=json.loads(old['body'])
        if old['fingerprint']!=binding:
            # Never reroll after a schedule edit; hold until the changed batch is deliberately replanned.
            return {**body,'status':'schedule_changed'}
        return body
    release_day=datetime.fromisoformat(day).date()-timedelta(days=7)
    start=datetime.combine(release_day,time.fromisoformat(window['start']),zone)
    end=datetime.combine(release_day,time.fromisoformat(window['end']),zone)
    if end<=start:raise ValueError('Release window must start before it ends')
    while end>deadline:start-=timedelta(days=1);end-=timedelta(days=1)
    chosen=start+timedelta(seconds=secrets.randbelow(int((end-start).total_seconds())))
    body={'day':day,'at':chosen.isoformat(),'close':end.isoformat(),'deadline':deadline.isoformat(),'status':'scheduled'}
    c.execute('INSERT INTO delivery_release_days VALUES(?,?,?)',(day,binding,json.dumps(body)))
    return body


def eligibility(c, job, queue, cfg, at=None):
    at=at or datetime.now(timezone.utc)
    horizon={'calendar_horizon':calendar_horizon,'weekly_horizon':weekly_horizon}.get(cfg.get('delivery_policy',{}).get('mode'))
    # Event modes never release a past posting date, not even under a historical immediate exception.
    if horizon and horizon(job,cfg,at)['status']=='past':return horizon(job,cfg,at)
    for grant in cfg.get('desktop_delivery',{}).get('immediate_exceptions',[]):
        if grant_problem(grant):continue
        if (job['id'] in grant['jobs']
            and (grant['scope']=='all_revisions' or grant['signatures'].get(job['id'])==job.get('review_signature'))
            and at<datetime.fromisoformat(grant['expires_at'])):
            return {'status':'due','basis':grant['basis'],'exception':grant['id']}
    if horizon:return horizon(job,cfg,at)
    peers=[j for j in queue['jobs'] if j['date']==job['date']]
    plan=release(c,peers,cfg['delivery_policy'])
    if plan['status']!='scheduled':return plan
    if at<datetime.fromisoformat(plan['at']):return {**plan,'status':'waiting'}
    if at>datetime.fromisoformat(plan['close']):return {**plan,'status':'missed_window'}
    return {**plan,'status':'due'}


def replan(c, jobs, policy, basis):
    """Explicitly replace a day's release plan after its schedule changed.

    Refuses unchanged days. The fresh plan follows normal rules, so a window that has
    already passed stays missed: this is never a catch-up authorization.
    """
    if not basis or not basis.strip():raise ValueError('Replanning needs a recorded reason')
    init(c)
    day=jobs[0]['date']
    old=c.execute('SELECT fingerprint,body FROM delivery_release_days WHERE day=?',(day,)).fetchone()
    if not old:raise ValueError('No release plan exists for this day')
    if old['fingerprint']==fingerprint(jobs,policy):raise ValueError('Schedule unchanged; nothing to replan')
    c.execute('INSERT INTO delivery_release_replans VALUES(?,?,?,?,?)',(day,datetime.now(timezone.utc).isoformat(),old['fingerprint'],old['body'],basis))
    c.execute('DELETE FROM delivery_release_days WHERE day=?',(day,))
    return release(c,jobs,policy)


def week_start(day):
    """Monday of the posting date's Monday-Sunday week."""
    return day-timedelta(days=day.weekday())


def week_window(week, zone):
    """weekly-horizon-r1 (AGENTS r132): week W releases at W-7 09:00 local; its event closes at the end of W's Sunday."""
    if week.weekday()!=0:raise ValueError('Week must start on Monday: '+week.isoformat())
    return {'week_start':week.isoformat(),'release_at':datetime.combine(week-timedelta(days=7),time(9),zone).isoformat(),
            'deadline':datetime.combine(week+timedelta(days=7),time(0),zone).isoformat()}


def weekly_horizon(job, cfg, at=None):
    """Weekly release: every posting date of a week is due from the previous Monday 09:00 local through
    the end of that date; earlier it waits; past dates never release. No persisted plan."""
    at=at or datetime.now(timezone.utc)
    zone=ZoneInfo(cfg.get('delivery_policy',{}).get('timezone','Asia/Ho_Chi_Minh'))
    today=at.astimezone(zone).date();day=datetime.fromisoformat(job['date']).date()
    body={**week_window(week_start(day),zone),'posting_date':day.isoformat(),
          'deadline':datetime.combine(day+timedelta(days=1),time(0),zone).isoformat()}
    if day<today:return {**body,'status':'past'}
    return {**body,'status':'due' if at>=datetime.fromisoformat(body['release_at']) else 'waiting'}


def calendar_horizon(job, cfg, at=None):
    """Local-date horizon: today..today+7 is due at any hour; later dates wait for their
    posting_date-7 09:00 release; past dates never release. No persisted plan."""
    at=at or datetime.now(timezone.utc)
    zone=ZoneInfo(cfg.get('delivery_policy',{}).get('timezone','Asia/Ho_Chi_Minh'))
    today=at.astimezone(zone).date();day=datetime.fromisoformat(job['date']).date()
    body={'posting_date':day.isoformat(),'release_at':datetime.combine(day-timedelta(days=7),time(9),zone).isoformat(),
          'deadline':datetime.combine(day+timedelta(days=1),time(0),zone).isoformat()}
    if day<today:return {**body,'status':'past'}
    return {**body,'status':'waiting' if day>today+timedelta(days=7) else 'due'}

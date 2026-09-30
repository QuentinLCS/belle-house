"""Persisted daily release windows. No network or media generation."""
import json
import secrets
from datetime import datetime, time, timedelta, timezone
from zoneinfo import ZoneInfo


def init(c):
    c.execute('CREATE TABLE IF NOT EXISTS delivery_release_days(day TEXT PRIMARY KEY, fingerprint TEXT, body TEXT)')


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
    from drive_delivery import digest
    init(c)
    zone=ZoneInfo(policy.get('timezone','Asia/Ho_Chi_Minh'))
    assert jobs and len({j['date'] for j in jobs})==1
    day=jobs[0]['date'];deadline=min(posting_time(j,zone) for j in jobs)-timedelta(hours=168)
    window=policy.get('release_window_local',{'start':'09:00','end':'11:00'})
    binding=digest([[(j['id'],j.get('source',{}).get('Post Time')) for j in sorted(jobs,key=lambda j:j['id'])],window,zone.key])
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
    for grant in cfg.get('desktop_delivery',{}).get('immediate_exceptions',[]):
        if (job['id'] in grant.get('jobs',[]) and grant.get('basis')
            and (not grant.get('signatures') or grant['signatures'].get(job['id'])==job.get('review_signature'))
            and at<datetime.fromisoformat(grant['expires_at'])):
            return {'status':'due','basis':grant['basis'],'exception':grant['id']}
    peers=[j for j in queue['jobs'] if j['date']==job['date']]
    plan=release(c,peers,cfg['delivery_policy'])
    if plan['status']!='scheduled':return plan
    if at<datetime.fromisoformat(plan['at']):return {**plan,'status':'waiting'}
    if at>datetime.fromisoformat(plan['close']):return {**plan,'status':'missed_window'}
    return {**plan,'status':'due'}

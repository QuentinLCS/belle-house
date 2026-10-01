#!/usr/bin/env python3
"""One-shot, prepaid pilot submission with durable reservations; never retries POST."""
import argparse, base64, hashlib, json, math, re, sqlite3
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo
from pathlib import Path
from PIL import Image
from urllib.request import Request, build_opener
from byteplus import ROOT, BASE, MODEL, load_key, NoRedirect, opener

DB = ROOT/'data/state/video-spend.sqlite3'
BUSINESS_ZONE = ZoneInfo('Asia/Ho_Chi_Minh')
# Provider-confirmed terminal outcomes; the reservation still counts toward monthly spend.
RESOLVED = ('succeeded','failed','expired','failed_confirmed','not_submitted')
# The provider's balance page reconciles usage up to three days late (T+3).
BALANCE_LAG = timedelta(days=3)
def budget_month(at=None): return (at or datetime.now(timezone.utc)).astimezone(BUSINESS_ZONE).strftime('%Y-%m')
def stamp(): return datetime.now(timezone.utc).isoformat()
def sha(p): return hashlib.sha256(p.read_bytes()).hexdigest()
def connect(path=DB):
    path.parent.mkdir(parents=True,exist_ok=True)
    c=sqlite3.connect(path,timeout=10);c.row_factory=sqlite3.Row
    c.execute('CREATE TABLE IF NOT EXISTS requests (id TEXT PRIMARY KEY, month TEXT, created TEXT, status TEXT, reserved_usd REAL, actual_usd REAL, pack_reserved INTEGER, task_id TEXT, request_hash TEXT, usage_tokens INTEGER)')
    if 'posting_day' not in {r[1] for r in c.execute('PRAGMA table_info(requests)')}:
        c.execute('ALTER TABLE requests ADD COLUMN posting_day TEXT')  # one video per posting day, any mode
    return c

def backfill_posting_days(db=DB, root=ROOT):
    """Assign posting days to requests made before the column existed, from the binding submit()
    itself wrote: outputs/<YYYY-MM-DD-slot>/<plan dir>/submission.json with the same request id."""
    root=Path(root);assigned={}
    for f in root.glob('outputs/*/*/submission.json'):
        try:rid=json.loads(f.read_text()).get('id')
        except (OSError,ValueError):continue
        day=posting_day_of(f.parent.parent.name)
        if rid and day:assigned.setdefault(rid,set()).add(day)
    with connect(db) as c:
        c.execute('BEGIN IMMEDIATE');done={}
        for r in c.execute('SELECT id FROM requests WHERE posting_day IS NULL').fetchall():
            days=assigned.get(r['id'],set())
            if len(days)==1:
                day=days.pop();c.execute('UPDATE requests SET posting_day=? WHERE id=?',(day,r['id']));done[r['id']]=day
        missing=[r['id'] for r in c.execute('SELECT id FROM requests WHERE posting_day IS NULL').fetchall()]
    return {'assigned':done,'unassigned':missing}


def posting_day_of(job):
    return job[:10] if isinstance(job,str) and re.fullmatch(r'\d{4}-\d{2}-\d{2}-(morning|midday|evening)',job) else None

def automatic_policy(config):
    """Quentin's automatic short-video mode (1 Oct 2026); None when off."""
    auto=config.get('video_automation') or {}
    return auto if auto.get('enabled') is True else None


def spending_checks(c, request_id, request_hash, account, config, duration, automatic_day=None, recheck=False, posting_day=None):
    """Every budget/quota rule, evaluated inside the caller's BEGIN IMMEDIATE transaction.
    recheck=True re-evaluates an existing reservation just before the POST, excluding itself."""
    reserved_usd=reservation_for(duration)
    posting_day=posting_day or automatic_day
    today=datetime.now(timezone.utc)
    checked=datetime.fromisoformat(account.get('balance_checked_at',account['verified_on']+'T00:00:00+00:00'))
    age=(today-checked).total_seconds()
    confirmation=config.get('attended_quota_confirmation',{})
    attended=False
    if age>86400 and confirmation.get('request_id')==request_id:
        confirmed=datetime.fromisoformat(confirmation.get('confirmed_at',''))
        expires=datetime.fromisoformat(confirmation.get('expires_at',''))
        attended=bool(confirmation.get('basis') and confirmation.get('source')=='explicit_user_confirmation'
            and 0 <= (today-confirmed).total_seconds() <= 86400 and today<expires
            and reserved_usd<=confirmation.get('max_reserved_usd',0)<=1
            and confirmation.get('account_snapshot_sha256')==hashlib.sha256(json.dumps(account,sort_keys=True).encode()).hexdigest())
    auto=automatic_policy(config) if automatic_day else None
    if automatic_day and not auto:raise ValueError('Automatic video mode is off')
    # Automatic mode may rely on an older snapshot, projected down by every request since it (checked below).
    projected=bool(auto and age>86400 and 0<=age<=auto.get('balance_snapshot_max_age_days',0)*86400)
    if not (0 <= age <= 86400 or attended or projected): raise ValueError('Prepaid balance evidence is stale; refresh it or bind an attended user confirmation')
    if datetime.fromisoformat(account['expires_at']) <= today: raise ValueError('Prepaid package expired')
    if not account.get('model_activation_verified') or account.get('pack')!='Dreamina-Seedance-2.0-pack-1000ktokens': raise ValueError('Matching activated prepaid package required')
    cap=min(30,config['monthly_generation_cap_usd'],config['video_format_policy']['monthly_planned_allowance_usd'])
    pack=math.ceil(reserved_usd/4.3*1_000_000)
    others=[r for r in c.execute('SELECT * FROM requests').fetchall() if r['id']!=request_id]
    if not recheck and (c.execute('SELECT 1 FROM requests WHERE id=?',(request_id,)).fetchone() or any(r['request_hash']==request_hash for r in others)):
        raise ValueError('This request already has a reservation; inspect its status, never resubmit')
    if any(r['status'] not in RESOLVED or (r['status']=='succeeded' and r['actual_usd'] is None) for r in others):
        raise ValueError('An unresolved request exists; reconcile before further spending')
    if not posting_day:
        raise ValueError('Every paid request needs a scheduled job id (YYYY-MM-DD-slot) so the daily video ceiling applies')
    if any(r['posting_day'] is None for r in others):
        raise ValueError('Some earlier requests have no posting day; run `seedance.py backfill-posting-days` and reconcile before spending')
    if posting_day and any(r['status']!='not_submitted' and (r['posting_day']==posting_day or str(r['id']).startswith('auto-'+posting_day+'-')) for r in others):
        # One video per posting day in every mode. Only an attended authorization that records an
        # explicit reason (e.g. Quentin's requested replacement) may add another.
        if automatic_day or not (config.get('pilot_video_authorization') or {}).get('additional_video_basis','').strip():
            raise ValueError('A video was already requested for this posting day')
    month=budget_month(today)
    # Derive the Vietnam month from `created` for every row: older rows carry UTC month labels.
    used=sum(r['actual_usd'] if r['actual_usd'] is not None else r['reserved_usd'] for r in others
             if budget_month(datetime.fromisoformat(r['created']))==month)
    # The balance snapshot already reflects older usage; only subtract requests it may not include yet.
    reserved=sum(r['usage_tokens'] if r['usage_tokens'] is not None else r['pack_reserved'] for r in others
                 if datetime.fromisoformat(r['created'])>=checked-BALANCE_LAG)
    if used+reserved_usd>cap: raise ValueError('Protected monthly budget would be exceeded')
    if reserved+pack>account['remaining_pack_tokens']: raise ValueError('Insufficient verified prepaid tokens')
    if projected and account['remaining_pack_tokens']-reserved-pack<auto.get('min_projected_pack_tokens',float('inf')):
        raise ValueError('Projected prepaid balance would fall below the automatic safety floor; refresh the balance snapshot')
    return {'month':month,'pack':pack,'reserved_usd':reserved_usd,'checked':checked,
            'quota_basis':'user_confirmation_with_conservative_prior_snapshot' if attended else 'ledger_projected_prior_snapshot' if projected else 'recent_recorded_balance'}


def reserve(request_id, request_hash, account, config, db=DB, duration=4, automatic_day=None, posting_day=None):
    with connect(db) as c:
        c.execute('BEGIN IMMEDIATE')
        r=spending_checks(c,request_id,request_hash,account,config,duration,automatic_day,posting_day=posting_day)
        c.execute('INSERT INTO requests(id,month,created,status,reserved_usd,actual_usd,pack_reserved,task_id,request_hash,usage_tokens,posting_day) VALUES(?,?,?,?,?,?,?,?,?,?,?)',
                  (request_id,r['month'],stamp(),'submission_unknown',r['reserved_usd'],None,r['pack'],None,request_hash,None,posting_day or automatic_day))
    return {'reserved_usd':r['reserved_usd'],'estimated_usd':720*1280*24*duration/1024*7/1e6,'protected_buffer_usd':10,
            'quota_basis':r['quota_basis'],'balance_checked_at':r['checked'].isoformat()}

HD_PARAMETERS={'duration':4,'resolution':'720p','ratio':'9:16','generate_audio':True,'watermark':False}

def reservation_for(duration):
    # Bounded attended modes; adding a feature does not enable arbitrary paid calls.
    if type(duration) is not int or duration not in (4,5,6,7,12):
        raise ValueError('Only 4–7-second short masters or twelve-second feature supported')
    return duration * .25

def prepare_payload(plan, root=ROOT, automatic=False, guide_path=None):
    """Validate every input before reservation or network side effects."""
    parameters=plan.get('parameters',{})
    duration=parameters.get('duration')
    reservation_for(duration)
    if plan.get('model')!=MODEL or parameters!={**HD_PARAMETERS,'duration':duration}:
        raise ValueError('Only verified 720p portrait with audio is supported')
    if duration==12 and plan.get('video_format')!='feature':
        raise ValueError('Twelve-second generation requires an explicit feature plan')
    pricing=plan.get('pricing',{})
    if (pricing.get('verified') is not True or pricing.get('model')!=MODEL
        or pricing.get('parameters')!=parameters or pricing.get('usd_per_million_tokens')!=7
        or pricing.get('pack_usd_per_million')!=4.3
        or pricing.get('input_video') is not False or pricing.get('audio_included') is not True
        or not pricing.get('sources')):
        raise ValueError('Exact model/mode/audio and pack pricing evidence is required')
    root=Path(root).resolve()
    auto=automatic_policy(json.loads((root/'config/workflow.json').read_text())) if automatic else None
    max_age=3600*(auto.get('pricing_max_age_hours',24) if auto else 24)  # relaxed for automatic requests only
    checked=datetime.fromisoformat(pricing.get('checked_at',''))
    if checked.tzinfo is None or not 0 <= (datetime.now(timezone.utc)-checked).total_seconds() <= max_age:
        raise ValueError('Pricing verification is stale')
    def verified_file(name, expected):
        p=(root/name).resolve()
        if not p.is_relative_to(root) or not p.is_file() or sha(p)!=expected:
            raise ValueError('Input path or hash changed')
        return p
    prompt=verified_file(plan['prompt_path'],plan['prompt_sha256']).read_text()
    if not prompt.strip() or len(prompt.split())>1000: raise ValueError('Invalid prompt length')
    from video_request_contract import compile_contract
    contract=compile_contract(plan,json.loads((root/'config/workflow.json').read_text()))
    references=plan.get('references',[])
    if not 1 <= len(references) <= 2: raise ValueError('One or two original product references required')
    content=[{'type':'text','text':contract+'\nSCENE, MATERIALS AND AUDIO:\n'+prompt}]
    for ref in references:
        if ref.get('role')!='reference_image' or ref.get('source_kind') not in {'official_product','official_product_crop','verified_retailer_product'}:
            raise ValueError('Only original product references are supported; no previous generations')
        if ref.get('source_kind')=='verified_retailer_product':
            evidence=verified_file(ref.get('evidence_path',''),ref.get('evidence_sha256'))
            records=json.loads(evidence.read_text())
            if not isinstance(records,list) or not any(r.get('path')==ref.get('path') and r.get('sha256')==ref.get('sha256')
                and r.get('source_status')=='retailer_original' and r.get('exact_product_match')
                and r.get('inspected_details') and str(r.get('source_product_url','')).startswith('https://')
                for r in records):
                raise ValueError('Retailer reference requires inspected original evidence and official identity corroboration')
        p=verified_file(ref['path'],ref['sha256'])
        with Image.open(p) as im:
            w,h=im.size
            if im.format not in {'JPEG','PNG'} or not (300<=w<=6000 and 300<=h<=6000 and .4<=w/h<=2.5):
                raise ValueError('Reference image dimensions or format unsupported')
            mime='image/jpeg' if im.format=='JPEG' else 'image/png'
        data=p.read_bytes()
        if len(data)>=30*1024*1024: raise ValueError('Reference image too large')
        content.append({'type':'image_url','image_url':{'url':'data:'+mime+';base64,'+base64.b64encode(data).decode()},'role':'reference_image'})
    # Deterministic planning reference is separate from authentic product evidence.
    # Append to every new request; executed request payloads remain historical.
    from video_crop_guide import render as render_crop_guide
    guide_path=Path(guide_path) if guide_path else root/'assets/planning/video-crop-guide.png'
    guide=render_crop_guide(guide_path)
    content[0]['text'] += '\n\n' + guide['prompt']
    content.append({'type':'image_url','image_url':{'url':'data:image/png;base64,'+base64.b64encode(guide_path.read_bytes()).decode()},'role':'reference_image'})
    payload={'model':MODEL,**parameters,'content':content}
    if len(json.dumps(payload).encode())>=64*1024*1024: raise ValueError('Request too large')
    return payload

def api(path, payload=None):
    req=Request(BASE+path,data=json.dumps(payload).encode() if payload is not None else None,
                headers={'Authorization':'Bearer '+load_key(),'Content-Type':'application/json'},method='POST' if payload is not None else 'GET')
    with opener().open(req,timeout=60) as r: return json.loads(r.read(2_000_000))

def attended_authorized(cfg, request_id, plan_hash, duration):
    authorization=cfg.get('pilot_video_authorization',{})
    return bool(authorization.get('enabled') and authorization.get('request_id')==request_id
        and authorization.get('plan_sha256')==plan_hash
        and authorization.get('max_reserved_usd')==reservation_for(duration))


def automatic_authorized(cfg, plan, request_id, plan_hash, duration, root):
    """Automatic short video: the day plan must name this job, one request per posting day."""
    auto=automatic_policy(cfg)
    if not auto:return None
    job=plan['job_id'];day=job[:10]
    if not re.fullmatch(r'\d{4}-\d{2}-\d{2}-(morning|midday|evening)',job):raise ValueError('Automatic video needs a scheduled job id')
    if plan.get('video_format')=='feature' or not 4<=duration<=7:
        raise ValueError('Automatic mode covers 4–7 s shorts only; features need an attended authorization')
    if reservation_for(duration)>auto.get('max_reserved_usd_per_request',0):
        raise ValueError('Automatic request exceeds its per-request reservation cap')
    if request_id!='auto-'+job+'-'+plan_hash[:12]:
        raise ValueError('Automatic request id must be auto-<job>-<first 12 hex of plan sha256>')
    day_plan=Path(root)/'data/state/day-plans'/(day+'.json')
    try:chosen=json.loads(day_plan.read_text()).get('video_job')
    except (OSError,ValueError):chosen=None
    if chosen!=job:raise ValueError('The day plan does not select this job for the day\'s video')
    return day


def submit(plan_path, request_id, root=ROOT, db=DB):
    # Read the plan once: the payload and both authorization checks bind to these exact bytes.
    root=Path(root);plan_bytes=plan_path.read_bytes();plan_hash=hashlib.sha256(plan_bytes).hexdigest();p=json.loads(plan_bytes)
    cfg=json.loads((root/'config/workflow.json').read_text())
    if cfg.get('paid_generation_enabled') is not True:
        raise ValueError('Paid generation master switch is off (config paid_generation_enabled)')
    job=p.get('job_id')
    if not isinstance(job,str) or not re.fullmatch(r'[A-Za-z0-9_-]+',job):raise ValueError('Invalid job_id')
    try:attended=attended_authorized(cfg,request_id,plan_hash,p.get('parameters',{}).get('duration'))
    except ValueError:attended=False
    payload=prepare_payload(p,root,automatic=not attended)
    automatic_day=None if attended else automatic_authorized(cfg,p,request_id,plan_hash,payload['duration'],root)
    if not attended and not automatic_day:
        raise ValueError('Exact one-shot authorization and duration-matched reservation required')
    ev=json.loads((root/f'data/state/reviews/{job}.json').read_text())
    rules=root/'memory/feedback-rules.json'
    if rules.exists() and p.get('feedback_binding',{}).get('revision')!=json.loads(rules.read_text()).get('revision'):
        raise ValueError('Feedback rules changed; refresh the generation plan')
    if (p.get('assessment_revision')!=ev.get('scent_assessment',{}).get('revision')
        or p.get('motion_revision')!=ev.get('motion_brief',{}).get('revision')):
        raise ValueError('Creative context changed; prepare a new plan')
    h=hashlib.sha256(json.dumps(payload,sort_keys=True).encode()).hexdigest()
    if payload['duration']==12 and ev.get('motion_brief',{}).get('format')!='feature':
        raise ValueError('Current motion brief must select feature')
    budget=reserve(request_id,h,json.loads((root/'data/state/byteplus-account.json').read_text()),cfg,db,duration=payload['duration'],automatic_day=automatic_day,posting_day=posting_day_of(job))
    guide_path=root/'assets/planning/video-crop-guide.png'
    guide_record=json.loads(guide_path.with_suffix('.json').read_text())
    # Preserve the actual guide used, even when later requests revise the shared template.
    (plan_path.parent/'submitted-guide.png').write_bytes(guide_path.read_bytes())
    (plan_path.parent/'submitted-guide.json').write_text(json.dumps(guide_record,indent=2)+'\n')
    (plan_path.parent/'submitted-composition.json').write_text(json.dumps({
        'request_hash':h,'prompt':payload['content'][0]['text'],
        'guide_sha256':sha(guide_path),'guide_revision':guide_record['revision'],
        'crop_boxes':guide_record['crop_boxes'],'product_safe_box':guide_record['product_safe_box'],
        'product_references':p.get('references',[])},indent=2)+'\n')
    # Last gate before spending: the switch or authorization may have changed during preparation.
    fresh=json.loads((root/'config/workflow.json').read_text())
    try:
        still=attended_authorized(fresh,request_id,plan_hash,payload['duration']) if attended else automatic_authorized(fresh,p,request_id,plan_hash,payload['duration'],root)==automatic_day
        if still:
            # Re-run every budget/quota rule against fresh config and balance, excluding this reservation.
            with connect(db) as c:
                c.execute('BEGIN IMMEDIATE')
                spending_checks(c,request_id,h,json.loads((root/'data/state/byteplus-account.json').read_text()),fresh,payload['duration'],automatic_day,recheck=True,posting_day=posting_day_of(job))
    except ValueError:still=False
    if fresh.get('paid_generation_enabled') is not True or sha(plan_path)!=plan_hash or not still:
        # Proven non-submission: release both the dollar and the prepaid-token reservation (row kept for audit).
        with connect(db) as c:c.execute("UPDATE requests SET status='not_submitted',actual_usd=0,usage_tokens=0 WHERE id=?",(request_id,))
        raise ValueError('Paid generation was switched off or the authorization changed before submission; nothing was sent')
    # Reservation is committed BEFORE the sole POST; network/error/unknown responses retain it.
    try: reply=api('/contents/generations/tasks',payload)
    except Exception as e:
        raise ValueError('Submission outcome uncertain; reservation retained. Do not retry. Error type: '+type(e).__name__) from None
    task=reply.get('id')
    if not isinstance(task,str) or not re.fullmatch(r'[A-Za-z0-9_-]+',task): raise ValueError('Task ID unavailable; retain reservation and reconcile')
    with connect(db) as c:c.execute('UPDATE requests SET task_id=?,status=? WHERE id=?',(task,'submitted',request_id))
    (plan_path.parent/'submission.json').write_text(json.dumps({'id':request_id,'task_id':task,'submitted_at':stamp(),'request_hash':h,**budget},indent=2)+'\n')
    return {'status':'submitted','task_id':task,**budget}

def poll(request_id, output):
    with connect() as c: row=c.execute('SELECT * FROM requests WHERE id=?',(request_id,)).fetchone()
    if not row or not row['task_id']: raise ValueError('No task ID; manual reconciliation required')
    reply=api('/contents/generations/tasks/'+row['task_id'])
    output.parent.mkdir(parents=True,exist_ok=True);output.write_text(json.dumps(reply,indent=2)+'\n');output.chmod(0o600)
    status=reply.get('status');tokens=reply.get('usage',{}).get('completion_tokens')
    actual=tokens*7/1e6 if isinstance(tokens,int) and tokens>=0 else None
    with connect() as c:
        # Missing billing on success/failure stays reserved; no automatic release or retry.
        c.execute('UPDATE requests SET status=?,actual_usd=?,usage_tokens=? WHERE id=?',(status if status in {'succeeded','failed','expired','running','queued'} else 'unknown',actual,tokens,request_id))
    return {'status':status,'usage_tokens':tokens,'actual_usd':actual,'receipt_path':str(output)}

def main():
    p=argparse.ArgumentParser(description=__doc__);s=p.add_subparsers(dest='cmd',required=True)
    a=s.add_parser('submit');a.add_argument('plan',type=Path);a.add_argument('--request-id',required=True)
    a=s.add_parser('poll');a.add_argument('--request-id',required=True);a.add_argument('--receipt',type=Path,required=True)
    s.add_parser('status');s.add_parser('backfill-posting-days');args=p.parse_args()
    try:
        if args.cmd=='submit':r=submit(args.plan,args.request_id)
        elif args.cmd=='poll':r=poll(args.request_id,args.receipt)
        elif args.cmd=='backfill-posting-days':r=backfill_posting_days()
        else:
            with connect() as c:r=[dict(x) for x in c.execute('SELECT * FROM requests')]
        print(json.dumps(r,indent=2))
    except ValueError as e:p.exit(1,str(e)+'\n')
if __name__=='__main__':main()

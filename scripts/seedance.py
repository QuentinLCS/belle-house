#!/usr/bin/env python3
"""One-shot paid video submission with durable USD reservations; never retries POST."""
import argparse, base64, hashlib, json, math, re, sqlite3
from datetime import datetime, timezone
from zoneinfo import ZoneInfo
from pathlib import Path
from io import BytesIO
from PIL import Image
from urllib.request import Request, build_opener
from byteplus import ROOT, BASE, MODEL, load_key, NoRedirect, opener

DB = ROOT/'data/state/video-spend.sqlite3'
DIRECT_CREATIVE_REVISION = 'direct-drive-original-r1'
BUSINESS_ZONE = ZoneInfo('Asia/Ho_Chi_Minh')
# Provider-confirmed terminal outcomes; the reservation still counts toward monthly spend.
RESOLVED = ('succeeded','failed','expired','failed_confirmed','not_submitted')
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
    return job[:10] if isinstance(job,str) and re.fullmatch(r'\d{4}-\d{2}-\d{2}-(morning|midday|evening)(?:--[a-z0-9]+(?:-[a-z0-9]+)*)?',job) else None

def automatic_policy(config):
    """Quentin's automatic short-video mode (1 Oct 2026); None when off."""
    auto=config.get('video_automation') or {}
    return auto if auto.get('enabled') is True else None


def activation_evidence(root):
    """Legacy account file, consulted only for model_activation_verified (AGENTS r129)."""
    try:return json.loads((Path(root)/'data/state/byteplus-account.json').read_text())
    except (OSError,ValueError):raise ValueError('Seedance model activation evidence is unavailable') from None


def spending_checks(c, request_id, request_hash, account, config, duration, automatic_day=None, recheck=False, posting_day=None):
    """Every budget rule, evaluated inside the caller's BEGIN IMMEDIATE transaction.
    recheck=True re-evaluates an existing reservation just before the POST, excluding itself.
    The account's balance, package and expiry fields never admit or refuse a request (AGENTS r129)."""
    reserved_usd=reservation_for(duration)
    posting_day=posting_day or automatic_day
    today=datetime.now(timezone.utc)
    if automatic_day and not automatic_policy(config):raise ValueError('Automatic video mode is off')
    if not isinstance(account,dict) or account.get('model_activation_verified') is not True:
        raise ValueError('Verified Seedance model activation required')
    cap=min(30,config['monthly_generation_cap_usd'],config['video_format_policy']['monthly_planned_allowance_usd'])
    pack=math.ceil(reserved_usd/4.3*1_000_000)  # pack_reserved ledger column: accounting only, not admission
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
    if used+reserved_usd>cap: raise ValueError('Protected monthly budget would be exceeded')
    return {'month':month,'pack':pack,'reserved_usd':reserved_usd}


def reserve(request_id, request_hash, account, config, db=DB, duration=4, automatic_day=None, posting_day=None):
    with connect(db) as c:
        c.execute('BEGIN IMMEDIATE')
        r=spending_checks(c,request_id,request_hash,account,config,duration,automatic_day,posting_day=posting_day)
        c.execute('INSERT INTO requests(id,month,created,status,reserved_usd,actual_usd,pack_reserved,task_id,request_hash,usage_tokens,posting_day) VALUES(?,?,?,?,?,?,?,?,?,?,?)',
                  (request_id,r['month'],stamp(),'submission_unknown',r['reserved_usd'],None,r['pack'],None,request_hash,None,posting_day or automatic_day))
    # The only spending limit is the local USD ledger cap; no provider balance reading is claimed.
    return {'reserved_usd':r['reserved_usd'],'estimated_usd':720*1280*24*duration/1024*7/1e6,'protected_buffer_usd':10,
            'quota_basis':'monthly_usd_ledger_cap'}

HD_PARAMETERS={'duration':4,'resolution':'720p','ratio':'9:16','generate_audio':True,'watermark':False}

def reservation_for(duration):
    # Bounded attended modes; adding a feature does not enable arbitrary paid calls.
    if type(duration) is not int or duration not in (4,5,6,7,12):
        raise ValueError('Only 4–7-second short masters or twelve-second feature supported')
    return duration * .25

def video_inspiration(plan, root=ROOT, *, preparing=False, replay_path=None):
    """Pin video creative inspiration separately from authentic product inputs."""
    descriptor = plan.get('inspiration_review_contract')
    revision = plan.get('inspiration_input_revision')
    if 'inspiration_input_revision' in plan and revision != DIRECT_CREATIVE_REVISION:
        raise ValueError('Unsupported video inspiration input revision')
    if not descriptor:
        if preparing or revision:
            raise ValueError('New video submission requires inspiration_review_contract')
        return None
    root = Path(root).resolve()
    path = (root / descriptor['path']).resolve()
    if not path.is_relative_to(root) or not path.is_file() or sha(path) != descriptor.get('sha256'):
        raise ValueError('Video inspiration contract changed or escaped project')
    d = json.loads(path.read_text())
    if 'inspiration_input_revision' in d and d['inspiration_input_revision'] != DIRECT_CREATIVE_REVISION:
        raise ValueError('Unsupported video contract inspiration input revision')
    if d.get('inspiration_input_revision') != revision:
        raise ValueError('Video plan and inspiration contract input revisions differ')
    if not revision and any(r.get('model_input') for r in d.get('research_references', [])):
        raise ValueError('Direct video creative model input requires its explicit revision')
    from product_types import product_type
    if (d.get('job') != plan.get('job_id') or d.get('role') != 'video'
            or d.get('product_type') != product_type(plan) or not d.get('inspiration_selection')):
        raise ValueError('Video inspiration must bind this exact job, role and category')
    from drive_reference_review import validate
    verified_refs = validate(d, path, preparing=preparing, root=root,
             run_id=d.get('drive_reference_review', {}).get('run_id'), **({'replay_path': replay_path} if replay_path else {}))
    from inspiration_selection import prompt_section, validate_generation_selection
    inventory_path = (path.parent / d['drive_reference_review']['inventory_path']).resolve()
    selection = validate_generation_selection(d, path, json.loads(inventory_path.read_text()), root=root)
    result = {'job': d['job'], 'role': 'video', 'inspiration_selection': selection,
            'contract': {'path': str(path.relative_to(root)), 'sha256': descriptor['sha256']},
            'prompt': '' if revision else prompt_section(d, path)}
    if not revision:
        return result
    if selection.get('source_file_id') != selection.get('file_id') or selection.get('cross_category_selection'):
        raise ValueError('Direct video creative input requires an own-category original, not a derivative')
    ref = next((r for r in verified_refs if r.get('drive_file_id') == selection['file_id']), None)
    if not ref or ref.get('sha256') != selection.get('original_sha256'):
        raise ValueError('Direct video creative input differs from validated selection')
    creative_path = (path.parent / ref['path']).resolve()
    if not creative_path.is_relative_to(root):
        raise ValueError('Direct video creative input escaped project')
    data = creative_path.read_bytes()
    if hashlib.sha256(data).hexdigest() != ref['sha256'] or len(data) >= 30*1024*1024:
        raise ValueError('Direct video creative bytes changed or exceed supported size')
    with Image.open(BytesIO(data)) as im:
        w, h = im.size
        if im.format not in {'JPEG', 'PNG'} or not (300 <= w <= 6000 and 300 <= h <= 6000 and .4 <= w/h <= 2.5):
            raise ValueError('Direct video creative dimensions or format unsupported')
    forbidden = {r.get('sha256') for r in plan.get('references', []) + d.get('product_inputs', [])}
    review_path = root/'data/state/reviews'/f"{plan['job_id']}.json"
    if review_path.exists():
        from video_studio_selection import candidate_pool
        forbidden.update(candidate_pool(json.loads(review_path.read_text())))
    if ref['sha256'] in forbidden:
        raise ValueError('Creative original cannot be an authentic input or generated studio')
    result['creative_input'] = {'revision': revision, 'file_id': selection['file_id'],
        'path': str(creative_path.relative_to(root)), 'sha256': ref['sha256'],
        'index': len(plan.get('references', [])) + 2}
    return result


def verify_creative_payload(payload, inspiration):
    """Bind actual direct-input bytes to immutable provenance before spending."""
    creative = inspiration.get('creative_input') if inspiration else None
    if not creative:
        return None
    content = payload['content']
    if creative['index'] != len(content) - 2:
        raise ValueError('Actual creative image must precede the final guide')
    if content[-2].get('type') != 'image_url' or content[-2].get('role') != 'reference_image':
        raise ValueError('Actual creative image must be a reference-image input')
    url = content[-2].get('image_url', {}).get('url', '')
    if not re.fullmatch(r'data:image/(?:jpeg|png);base64,[A-Za-z0-9+/=]+', url):
        raise ValueError('Actual creative image encoding unsupported')
    digest = hashlib.sha256(base64.b64decode(url.split(',', 1)[1], validate=True)).hexdigest()
    if digest != creative['sha256']:
        raise ValueError('Actual creative image differs from its immutable descriptor')
    return creative


def prepare_payload(plan, root=ROOT, automatic=False, guide_path=None, *, authentic_encoding_evidence=None):
    """Validate every input before reservation or network side effects."""
    from authentic_video_encoding import opted_in as encoding_opted_in, encode as encode_authentic
    encode_original = encoding_opted_in(plan)
    encoded_evidence = []
    if plan.get('product_type') == 'jewelry':
        raise ValueError('Jewelry video explicitly pending; no perfume fallback or paid submission')
    from row_product_group import KEY as ROW_GROUP, UNSUPPORTED as ROW_VIDEO
    if ROW_GROUP in plan:
        raise ValueError(ROW_VIDEO)
    import handbag_video_inputs as selected_inputs
    from product_types import product_type as category_of
    if selected_inputs.KEY in plan and category_of(plan) != 'handbag':
        raise ValueError('Selected authentic video inputs support handbag plans only')
    from video_checklist import opted_in as checklist_opted_in
    concise = checklist_opted_in(plan)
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
    workflow=json.loads((root/'config/workflow.json').read_text())
    contract=compile_contract(plan,workflow,root=root,framing_primary=True)
    references=plan.get('references',[])
    if not 1 <= len(references) <= 2: raise ValueError('One or two original product references required')
    content=[{'type':'text','text':contract+'\nSCENE, MATERIALS AND AUDIO:\n'+prompt}]
    inspiration = video_inspiration(plan, root)
    if inspiration:
        content[0]['text'] += '\n' + inspiration['prompt']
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
        if encode_original:
            data, mime, encoded = encode_authentic(p.read_bytes(), ref)
            if encoded:
                encoded_evidence.append(dict(encoded, index=len(content)))
        else:
            with Image.open(p) as im:
                w,h=im.size
                if im.format not in {'JPEG','PNG'} or not (300<=w<=6000 and 300<=h<=6000 and .4<=w/h<=2.5):
                    raise ValueError('Reference image dimensions or format unsupported')
                mime='image/jpeg' if im.format=='JPEG' else 'image/png'
            data=p.read_bytes()
        if len(data)>=30*1024*1024: raise ValueError('Reference image too large')
        content.append({'type':'image_url','image_url':{'url':'data:'+mime+';base64,'+base64.b64encode(data).decode()},'role':'reference_image'})
    if encode_original:
        if not encoded_evidence:
            raise ValueError('Authentic encoding opt-in requires an actual WEBP original')
        if authentic_encoding_evidence is not None:
            authentic_encoding_evidence.extend(encoded_evidence)
    # Future video direction comes from the best actual studio, not the context hero.
    from video_studio_selection import validate as validate_studio, prompt as studio_prompt
    if concise:
        selected, studio_path, source_contract = validate_studio(plan, root, include_contract=True)
    else:
        selected, studio_path = validate_studio(plan, root)
    with Image.open(studio_path) as im:
        w,h=im.size
        if im.format not in {'JPEG','PNG'} or not (300<=w<=6000 and 300<=h<=6000 and .4<=w/h<=2.5):
            raise ValueError('Selected studio dimensions or format unsupported')
        studio_mime='image/jpeg' if im.format=='JPEG' else 'image/png'
    studio_bytes=studio_path.read_bytes()
    if len(studio_bytes)>=30*1024*1024: raise ValueError('Selected studio image too large')
    content[0]['text'] += studio_prompt(plan['studio_selection'], len(references)+1)
    content.append({'type':'image_url','image_url':{'url':'data:'+studio_mime+';base64,'+
                    base64.b64encode(studio_bytes).decode()},'role':'reference_image'})
    creative = inspiration.get('creative_input') if inspiration else None
    if creative:
        data = (root/creative['path']).read_bytes()
        if hashlib.sha256(data).hexdigest() != creative['sha256'] or creative['sha256'] == hashlib.sha256(studio_bytes).hexdigest():
            raise ValueError('Actual creative original changed or duplicates studio')
        with Image.open(BytesIO(data)) as im:
            mime = 'image/jpeg' if im.format == 'JPEG' else 'image/png'
        content[0]['text'] += (f"\nDIRECT CREATIVE REFERENCE (image {creative['index']}): "
            'Keep the selected studio physical support, product pose, palette and motion primary. '
            'Use this original only for compatible lighting, texture and camera mood; ignore its product scale and placement. '
            'Remove its depicted products and branding. Authentic originals remain the sole identity authority.\n')
        content.append({'type':'image_url','image_url':{'url':'data:'+mime+';base64,'+
                        base64.b64encode(data).decode()},'role':'reference_image'})
    # Deterministic planning reference is separate from authentic product evidence.
    # Append to every new request; executed request payloads remain historical.
    from video_crop_guide import render as render_crop_guide
    guide_path=Path(guide_path) if guide_path else root/'assets/planning/video-crop-guide.png'
    from product_types import product_type
    guide=render_crop_guide(guide_path,product_type=product_type(plan))
    content[0]['text'] = guide['prompt'] + '\n\n' + content[0]['text']
    content.append({'type':'image_url','image_url':{'url':'data:image/png;base64,'+base64.b64encode(guide_path.read_bytes()).decode()},'role':'reference_image'})
    payload={'model':MODEL,**parameters,'content':content}
    if concise:
        from video_checklist import compile_checklist
        review=json.loads((root/'data/state/reviews'/f"{plan['job_id']}.json").read_text())
        content[0]['text']=compile_checklist(plan,workflow,guide,review,source_contract)
    if creative and creative['sha256'] == hashlib.sha256(guide_path.read_bytes()).hexdigest():
        raise ValueError('Creative original cannot duplicate the planning guide')
    verify_creative_payload(payload, inspiration)
    if selected_inputs.KEY in plan:  # the whole actual input sequence: selected originals, studio, creative, guide
        selected_inputs.verify_payload(plan, payload['content'], hashlib.sha256(studio_bytes).hexdigest(),
                                       creative['sha256'] if creative else None, hashlib.sha256(guide_path.read_bytes()).hexdigest())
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
    if not posting_day_of(job):raise ValueError('Automatic video needs a scheduled job id')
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


def refuse_joint_video(root,job,evidence,plan):
    """AGENTS r136: never a lead-only video of a joint row. The queued selection decides, even when the
    review and the plan omit the group marker."""
    from row_product_group import KEY, UNSUPPORTED, selection_members
    from production_scope import load_effective, classify
    if KEY in evidence or KEY in plan:
        raise ValueError(UNSUPPORTED)
    if selection_members(classify(load_effective(root)[0] or {},job)[1]) is not None:
        raise ValueError(UNSUPPORTED)


def submit(plan_path, request_id, root=ROOT, db=DB):
    # Read the plan once: the payload and both authorization checks bind to these exact bytes.
    root=Path(root);plan_bytes=plan_path.read_bytes();plan_hash=hashlib.sha256(plan_bytes).hexdigest();p=json.loads(plan_bytes)
    cfg=json.loads((root/'config/workflow.json').read_text())
    if cfg.get('paid_generation_enabled') is not True:
        raise ValueError('Paid generation master switch is off (config paid_generation_enabled)')
    job=p.get('job_id')
    if not isinstance(job,str) or not re.fullmatch(r'[A-Za-z0-9_-]+',job):raise ValueError('Invalid job_id')
    # AGENTS r110: before any guide, usage or budget write; held/excess/exception jobs get no new video.
    from production_scope import require_new_production
    require_new_production(root,job,purpose='video submission')
    try:attended=attended_authorized(cfg,request_id,plan_hash,p.get('parameters',{}).get('duration'))
    except ValueError:attended=False
    import tempfile
    guide_path=Path(tempfile.mkdtemp(prefix='prepared-guide-',dir=plan_path.parent))/'prepared-guide.png'
    authentic_encoding = []
    payload=prepare_payload(p,root,automatic=not attended,guide_path=guide_path,
        **({'authentic_encoding_evidence': authentic_encoding} if p.get('authentic_input_encoding_revision') else {}))
    final_input=payload['content'][-1]
    guide_url=(final_input.get('image_url') or {}).get('url','')
    if not guide_url.startswith('data:image/png;base64,'):
        raise ValueError('Actual final video input must be the rendered crop guide')
    guide_bytes=base64.b64decode(guide_url.split(',',1)[1],validate=True)
    guide_hash=hashlib.sha256(guide_bytes).hexdigest()
    if guide_path.read_bytes()!=guide_bytes:
        raise ValueError('Actual payload crop guide differs from its prepared file')
    guide_record_path=guide_path.with_suffix('.json')
    guide_record_bytes=guide_record_path.read_bytes()
    guide_record=json.loads(guide_record_bytes)
    from video_crop_guide import REVISION as current_guide_revision
    if guide_record.get('revision') != current_guide_revision or guide_record.get('sha256') != guide_hash:
        raise ValueError('New video submission requires the current primary guide and exact actual bytes')
    automatic_day=None if attended else automatic_authorized(cfg,p,request_id,plan_hash,payload['duration'],root)
    if not attended and not automatic_day:
        raise ValueError('Exact one-shot authorization and duration-matched reservation required')
    ev=json.loads((root/f'data/state/reviews/{job}.json').read_text())
    rules=root/'memory/feedback-rules.json'
    if rules.exists() and p.get('feedback_binding',{}).get('revision')!=json.loads(rules.read_text()).get('revision'):
        raise ValueError('Feedback rules changed; refresh the generation plan')
    from product_types import product_type
    if product_type(p) == 'jewelry':
        raise ValueError('Jewelry video explicitly pending; no perfume fallback or paid submission')
    refuse_joint_video(root,job,ev,p)
    if product_type(p)!=product_type(ev):
        raise ValueError('Video plan product type does not match current product evidence')
    if product_type(p)=='handbag' and p.get('handbag_identity')!=ev.get('handbag_identity'):
        raise ValueError('Video plan handbag identity differs from current reviewed identity')
    assessment_key='product_details_assessment' if product_type(p)=='handbag' else 'scent_assessment'
    if (p.get('assessment_revision')!=ev.get(assessment_key,{}).get('revision')
        or p.get('motion_revision')!=ev.get('motion_brief',{}).get('revision')):
        raise ValueError('Creative context changed; prepare a new plan')
    h=hashlib.sha256(json.dumps(payload,sort_keys=True).encode()).hexdigest()
    from video_studio_selection import validate as validate_studio, submitted_source
    import handbag_video_inputs as selected_inputs
    studio_source=submitted_source(validate_studio(p,root)[0])  # AGENTS r140: the animated studio and its gate pin travel with the video
    if payload['duration']==12 and ev.get('motion_brief',{}).get('format')!='feature':
        raise ValueError('Current motion brief must select feature')
    from inspiration_selection import preparation_lock, write_usage
    local_usage_path = guide_path.parent/'inspiration-usage.json'
    with preparation_lock(root):
        inspiration = video_inspiration(p, root, preparing=True)
        creative_input = verify_creative_payload(payload, inspiration)
        usage = {**inspiration, 'request_id':request_id, 'request_hash':h, 'plan_sha256':plan_hash}
        usage_path=write_usage(root,inspiration['inspiration_selection'],job,'video',contract=inspiration.get('contract'),
                               **({'creative_input': creative_input} if creative_input else {}))
        # Consume before any budget reservation; uncertain/failed requests keep it.
        with local_usage_path.open('x') as stream:
            json.dump(usage, stream, ensure_ascii=False, sort_keys=True)
            stream.flush()
            import os
            os.fsync(stream.fileno())
        usage_hash = sha(usage_path)
    budget=reserve(request_id,h,activation_evidence(root),cfg,db,duration=payload['duration'],automatic_day=automatic_day,posting_day=posting_day_of(job))
    # Preserve the actual guide used, even when later requests revise the shared template.
    (plan_path.parent/'submitted-guide.png').write_bytes(guide_bytes)
    (plan_path.parent/'submitted-guide.json').write_bytes(guide_record_bytes)
    (plan_path.parent/'submitted-composition.json').write_text(json.dumps({
        'request_hash':h,'prompt':payload['content'][0]['text'],
        'guide_sha256':guide_hash,'guide_revision':guide_record['revision'],
        'crop_boxes':guide_record['crop_boxes'],'product_safe_box':guide_record['product_safe_box'],
        'product_references':p.get('references',[]),'studio_selection':p['studio_selection'],'studio_source':studio_source,
        **({'video_prompt_revision':p['video_prompt_revision']} if p.get('video_prompt_revision') else {}),
        **(selected_inputs.composition(p,payload['content']) if selected_inputs.KEY in p else {}),
        **({'authentic_input_encoding': authentic_encoding} if authentic_encoding else {}),
        **({'creative_input': creative_input} if creative_input else {})},indent=2)+'\n')
    # Last gate before spending: the switch or authorization may have changed during preparation.
    fresh=json.loads((root/'config/workflow.json').read_text())
    try:
        still=attended_authorized(fresh,request_id,plan_hash,payload['duration']) if attended else automatic_authorized(fresh,p,request_id,plan_hash,payload['duration'],root)==automatic_day
        if still and product_type(p)=='handbag':
            current_identity=json.loads((root/f'data/state/reviews/{job}.json').read_text()).get('handbag_identity')
            still=p.get('handbag_identity')==current_identity
        if still:
            if guide_record.get('revision') != current_guide_revision or payload['content'][-1] != final_input or sha(guide_path)!=guide_hash or guide_record_path.read_bytes()!=guide_record_bytes:
                raise ValueError('Prepared payload guide changed before submission')
            with preparation_lock(root):
                verify_creative_payload(payload, inspiration)
                if sha(usage_path) != usage_hash or video_inspiration(p, root, preparing=True, replay_path=usage_path) != inspiration:
                    raise ValueError('Video inspiration usage changed before submission')
            from video_studio_selection import validate as validate_studio
            validate_studio(p, root)  # exact current master/review/source again before the sole POST
            from production_scope import require_new_production
            require_new_production(root,job,purpose='video submission')  # live exact-Quentin row again (AGENTS r128)
            refuse_joint_video(root,job,json.loads((root/f'data/state/reviews/{job}.json').read_text()),p)  # adopted after the reservation: release it, send nothing
            if selected_inputs.KEY in p:  # fresh canonical originals, record, whole actual input sequence and its composition
                if hashlib.sha256(json.dumps(payload,sort_keys=True).encode()).hexdigest()!=h:
                    raise ValueError('Prepared payload changed before submission')
                selected_inputs.recheck(p,root,json.loads((root/f'data/state/reviews/{job}.json').read_text()).get('handbag_identity'),payload['content'],sha(validate_studio(p,root)[1]),
                    creative_input['sha256'] if creative_input else None,guide_hash,
                    json.loads((plan_path.parent/'submitted-composition.json').read_text()))
            # Re-run every budget rule against fresh config and activation, excluding this reservation.
            with connect(db) as c:
                c.execute('BEGIN IMMEDIATE')
                spending_checks(c,request_id,h,activation_evidence(root),fresh,payload['duration'],automatic_day,recheck=True,posting_day=posting_day_of(job))
    except (ValueError,OSError,KeyError,TypeError,AttributeError):still=False  # nothing was sent yet: release the reservation
    if fresh.get('paid_generation_enabled') is not True or sha(plan_path)!=plan_hash or not still:
        # Proven non-submission: release the reservation (row kept for audit).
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

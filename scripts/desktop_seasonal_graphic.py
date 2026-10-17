"""One explicit row-86 four-season editorial; not a normal product-set job."""
import copy
import hashlib
import io
import json
import os
import re
import stat
from datetime import datetime, timezone
from pathlib import Path, PurePosixPath
from PIL import Image
import drive_delivery as dd
import desktop_delivery as desktop
from desktop_prepared_delivery import require, require_lock, global_preflight

REVISION = 'source-bound-four-season-delivery-r1'
PARENT = '2026-10-16-evening'
JOB = PARENT + '##seasonal-graphic'
ASSET = PARENT + '-scheduled-four-seasons-square-r1'
LEAF = '03 - Evening - Four Seasons - 16-10-2026'
FILENAME = '01-four-seasons - Square - 1x1.png'
MAPPING = {'spring': PARENT+'--dior-sakura', 'summer': PARENT+'--louis-vuitton-afternoon-swim',
           'autumn': PARENT+'--hermes-ambre-narguile', 'winter': PARENT+'--nishane-ani'}
TABLES = ('decisions', 'events', 'reference_feedback', 'automation_settings')
SOURCE = 'explicit_source_bound_editorial'
PLAN_FIELDS = ('job','asset_id','slot','sha256','signature','context','source','destination','destination_name','rename_from','parent_id','remote_id','previous','bytes')
_ACTIVE = None


def bytes_at(root, descriptor):
    require(isinstance(descriptor, dict) and set(descriptor)=={'path','sha256'}, 'Exact editorial pin required')
    name, expected = descriptor['path'], descriptor['sha256']
    require(isinstance(name,str) and name and '\\' not in name and
            isinstance(expected,str) and re.fullmatch('[a-f0-9]{64}',expected), 'Invalid editorial pin')
    parts = tuple(name.split('/'))
    require(parts and not PurePosixPath(name).is_absolute() and '..' not in parts and '.' not in parts and '' not in parts,
            'Editorial pins must be repository relative')
    fd = os.open(root, os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW)
    try:
        for part in parts[:-1]:
            child = os.open(part, os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW, dir_fd=fd)
            os.close(fd); fd=child
        target = os.open(parts[-1], os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK, dir_fd=fd)
        with os.fdopen(target,'rb') as handle:
            require(stat.S_ISREG(os.fstat(handle.fileno()).st_mode), 'Editorial pin must be a regular file')
            raw=handle.read()
    finally: os.close(fd)
    require(hashlib.sha256(raw).hexdigest()==expected, 'Editorial pinned bytes changed: '+name)
    return raw


def read_pin(root, pin): return json.loads(bytes_at(root,pin))

def pin(root, path):
    p=Path(path);return {'path':str(p.relative_to(root)), 'sha256':desktop.sha(p)}

def projection(store):
    ids=[PARENT,JOB]+list(MAPPING.values());out={}
    with store.connect() as c:
        for table in TABLES:
            where=''
            if table in ('decisions','events'):
                where=' WHERE job IN ('+','.join('?' for _ in ids)+') OR job IS NULL OR job=""'
            rows=c.execute('SELECT * FROM '+table+where,ids if where else []).fetchall()
            out[table]=sorted([dict(r) for r in rows],key=lambda r:json.dumps(r,sort_keys=True))
    return dd.digest(out)


def group_for(queue, expected=None):
    groups=[g for g in queue.get('groups',[]) if g.get('id')==PARENT]
    require(len(groups)==1, 'Exact seasonal source group required')
    g=groups[0];s=g.get('source_job',{})
    require(g.get('kind')=='multi_perfume' and g.get('deliverable') is False and g.get('status')=='expanded'
            and not g.get('reason') and s.get('source_row')==86 and s.get('date')=='2026-10-16'
            and s.get('slot')=='evening' and
            str((s.get('source_assignment') or {}).get('raw_assignment') or '').strip()=='Quentin'
            and set(g.get('child_job_ids',[]))==set(MAPPING.values()), 'Seasonal source scope changed')
    if expected is not None: require(g==expected, 'Frozen seasonal group changed')
    require(JOB not in {x['id'] for x in queue.get('jobs',[])+queue.get('groups',[])}, 'Editorial identity collides')
    return g


def parent_chain(root,cfg,group):
    routes=json.loads((root/'data/state/folder-routes.json').read_text())['routes']
    chains=cfg['desktop_delivery'].get('verified_chains',{})
    require(JOB not in routes and JOB not in chains and JOB not in cfg.get('product_selections',{}), 'Editorial namespace collides')
    chain=None
    for child in group['child_job_ids']:
        c=chains.get(child);r=routes.get(child,{})
        require(isinstance(c,list) and len(c)==5 and r.get('level')=='perfume' and
                r.get('parent_id')==c[3]['id'] and r.get('id')==c[4]['id'], 'Child destination provenance changed')
        if chain is None:chain=c[:4]
        require(c[:4]==chain, 'Seasonal children no longer share authenticated day')
    from folder_names import folder_names
    from datetime import date
    require([x['name'] for x in chain]==folder_names(date.fromisoformat(group['date'])), 'Seasonal parent names changed')
    return chain


def live_source(root,cfg,group):
    from read_schedule import read_schedule
    _,source=desktop.config_paths(cfg);s=group['source_job']
    before=desktop.sha(source);require(before==s['source_sha256'], 'Seasonal workbook bytes changed')
    live=read_schedule(source,cfg,posting_dates={s['date']},excluded_graphic_tasks={'Simon'},required_graphic_task='Quentin',
                       excluded_production_modes={'real_original_footage'})
    require(desktop.sha(source)==before, 'Workbook changed during seasonal validation')
    candidates=[g for g in live.get('groups',[]) if g.get('id')==PARENT]
    require(len(candidates)==1, 'Seasonal live row missing')
    current=candidates[0]
    require(current.get('kind')==group['kind'] and current.get('child_job_ids')==group['child_job_ids'], 'Live seasonal expansion changed')
    a=current.get('source_job',{})
    for key in ('id','source_row','date','slot','product','brief_revision','source'):
        require(a.get(key)==s.get(key), 'Live seasonal source changed: '+key)
    # Scoped import keeps Graphic Task outside the brief and exposes its facts here.
    projection=live.get('delivery_header_projection') or {}
    expected=s.get('source_assignment') or {}
    raw=expected.get('raw_row') if isinstance(expected,dict) else None
    require(isinstance(expected,dict) and expected.get('source_row')==s['source_row']
            and isinstance(raw,list) and len(raw)>3 and raw[3]==expected.get('raw_assignment')
            and isinstance(expected.get('raw_assignment'),str) and expected['raw_assignment'].strip()=='Quentin',
            'Seasonal frozen assignment evidence invalid')
    require(isinstance(projection,dict) and projection.get('revision')=='delivery-graphic-task-column-projection-r1'
            and projection.get('column')==4 and isinstance(projection.get('raw_header'),str)
            and projection['raw_header'].strip()=='Graphic Task'
            and isinstance(projection.get('assignment_values'),list), 'Live seasonal assignment projection missing')
    rows=[r for r in projection['assignment_values'] if isinstance(r,dict) and r.get('source_row')==s['source_row']]
    require(len(rows)==1 and rows[0]=={'source_row':s['source_row'],'raw_date':raw[0],
            'raw_assignment':expected['raw_assignment']}, 'Live seasonal assignment changed')
    require(a.get('source_assignment') is None or a['source_assignment']==expected,
            'Live seasonal nested assignment conflicts')
    return live


def feedback(store,recipe,group):
    require(projection(store)==recipe['feedback_digest'], 'Seasonal approval or feedback changed')
    ids=[PARENT,JOB]+group['child_job_ids']
    with store.connect() as c:
        placeholders=','.join('?' for _ in ids)
        require(not c.execute(f'SELECT 1 FROM events WHERE handled IS NULL AND (job IN ({placeholders}) OR job IS NULL OR job="")',ids).fetchone(), 'Seasonal feedback pending')
        for jid in ids:
            d=store.decision(c,jid)
            require(not d.get('draft_comments') and not any((r or {}).get('choice') in ('reject','clear') or (r or {}).get('comments') for r in d.get('draft_reviews',{}).values()), 'Seasonal feedback veto')


def build(store,request,*,live=False):
    require(isinstance(request,dict) and set(request)=={'recipe','signature','config_sha256'}, 'Exact editorial request required')
    queue,cfg=store.inputs();p=cfg.get('desktop_delivery',{}).get('scheduled_editorial_graphics')
    require(isinstance(p,dict) and set(p)=={'revision','enabled','basis','recipes'} and p['revision']==REVISION
            and p['enabled'] is True and isinstance(p['basis'],str) and p['basis'].strip()
            and isinstance(p['recipes'],dict) and set(p['recipes'])=={PARENT}
            and p['recipes'][PARENT]==request['recipe'], 'Seasonal enrollment absent or changed')
    require(request['config_sha256']==desktop.sha(store.root/'config/workflow.json'), 'Seasonal config changed')
    recipe=read_pin(store.root,request['recipe'])
    require(set(recipe)=={'revision','group_source','frozen_preview','independent_qa','independent_patch','destination','feedback_digest'} and recipe['revision']==REVISION, 'Invalid editorial recipe')
    group=group_for(queue,recipe['group_source']);s=group['source_job']
    chain=parent_chain(store.root,cfg,group)
    dest=recipe['destination']
    require(set(dest)=={'chain','route'} and len(dest['chain'])==5 and dest['chain'][:4]==chain
            and dest['chain'][4]['name']==LEAF and dest['route'].get('level')=='scheduled_editorial'
            and dest['route'].get('id')==dest['chain'][4]['id'] and dest['route'].get('parent_id')==chain[3]['id']
            and dest['route'].get('source_revision')==s['brief_revision'] and dest['route'].get('verified_at')
            and dest['route'].get('verification_basis'), 'Explicit verified editorial leaf required')
    frozen=read_pin(store.root,recipe['frozen_preview'])
    rendered=read_pin(store.root,frozen['recipe']);index=read_pin(store.root,frozen['preview_index'])
    require(rendered.get('revision')=='scheduled-four-season-editorial-r1' and rendered.get('group_source')==group
            and rendered.get('profiles')==['square'] and rendered.get('canvas')==[1440,1440], 'Editorial renderer scope changed')
    for record in frozen['artifacts']:bytes_at(store.root,record)
    for record in rendered.get('renderer_files',[]):bytes_at(store.root,record)
    inputs=read_pin(store.root,rendered['input']);require(inputs['group_source']==group, 'Editorial inputs source differs')
    mappings=inputs['child_mappings'];require([m['season'] for m in mappings]==list(MAPPING), 'Season order changed')
    children={j['id']:j for j in queue['jobs']}
    import image_request
    for m in mappings:
        require(m['child_job']==MAPPING[m['season']], 'Season identity mapping changed')
        child=children[m['child_job']]
        require(child.get('parent_job_id')==PARENT and child.get('parent_source_revision')==s['brief_revision']
                and child.get('source_row')==86 and child.get('source_sha256')==s['source_sha256'], 'Child source binding changed')
        panel=[p for p in rendered['panels'] if p.get('season')==m['season']]
        require(len(panel)==1 and panel[0].get('child_job')==child['id'] and panel[0].get('master')==m['master']
                and panel[0].get('native_identity_contact_qa')==m['native_identity_contact_qa'], 'Rendered panel source differs')
        ev=store.evidence(child['id']);binding=ev.get('source_binding',{})
        require(ev.get('product_name')==m['name'] and ev.get('reference_path') in [r['path'] for r in m['authentic_identity_references']], 'Current child authentic identity changed')
        require(binding.get('job')==child['id'] and binding.get('brief_revision')==child['brief_revision']
                and binding.get('source_sha256')==s['source_sha256'] and binding.get('source_file_id')==cfg['source_file_id'], 'Current child identity source changed')
        bytes_at(store.root,m['generation_binding']);bytes_at(store.root,m['master']);bytes_at(store.root,m['native_identity_contact_qa'])
        for ref in m['authentic_identity_references']:bytes_at(store.root,{k:ref[k] for k in ('path','sha256')})
        verified=image_request.verify_chain(m['generation_binding']['path'],root=store.root,master_path=store.root/m['master']['path'],expected_master_sha256=m['master']['sha256'])
        require(verified['job']==child['id'], 'Child generation belongs to another job')
        cb=verified['contract'].get('source_schedule_binding') or verified['contract'].get('source_binding',{})
        require(cb.get('job')==child['id'] and cb.get('brief_revision')==child['brief_revision'] and cb.get('source_row')==86
                and cb.get('source_file_id')==cfg['source_file_id']
                and (cb.get('source_sha256') or cb.get('workbook_sha256'))==s['source_sha256'], 'Generated child source changed')
    report=read_pin(store.root,recipe['independent_qa']);patch=read_pin(store.root,recipe['independent_patch'])
    checks=('native_visual_inspection','actual_360_visual_inspection','complete_product_and_contact','authentic_label_fidelity','brand_and_vietnamese_text_readable','logo_no_item_overlap')
    require(report.get('revision')=='independent-upfront-derivative-qa-r1' and report.get('verdict')=='usable_advisory'
            and report.get('critical_findings')==[] and all(report.get('checks',{}).get(k) is True for k in checks)
            and report.get('index')==frozen['preview_index'] and report.get('checked_at') and report.get('reviewer')=='/root/week_visual_qa', 'Independent seasonal critical QA required')
    require(len(index)==1 and len(report.get('artifacts',[]))==1 and report['artifacts'][0]==index[0]
            and index[0]['asset_id']==ASSET and len(patch.get('assets',[]))==1 and patch['assets'][0]['id']==ASSET, 'Exact combined output review required')
    qa=patch['assets'][0]['qa'];record=index[0]
    require(qa.get('sha256')==record['native']['sha256'] and qa.get('checks')==report['checks']
            and qa.get('critical_findings')==[] and qa.get('reviewer')==report['reviewer']
            and qa.get('checked_at')==report['checked_at'] and qa.get('upfront_derivative_review')==recipe['independent_qa'], 'Combined QA patch binding changed')
    for key,size in (('native',(1440,1440)),('mobile',(360,360))):
        with Image.open(io.BytesIO(bytes_at(store.root,record[key]))) as image:require(image.size==size, 'Combined native/mobile dimensions changed')
    feedback(store,recipe,group)
    if live:live_source(store.root,cfg,group)
    signature=dd.digest([REVISION,request['recipe'],dest,p['basis']])
    require(request['signature']==signature, 'Editorial signature changed')
    asset={'asset_id':ASSET,'role':'seasonal','export_profile':'square','path':record['native']['path'],
           'file':{'sha256':record['native']['sha256'],'width':1440,'height':1440},'qa':qa,
           'visual_qa_advisory':{'authorization_basis':p['basis']}}
    require(dd.source_cleared(store,asset), 'Seasonal source-use evidence not cleared')
    job={'id':JOB,'kind':'scheduled_editorial','date':s['date'],'slot':s['slot'],'product':'Four Seasons',
         'source_row':86,'source':s['source'],'brief_revision':s['brief_revision'],'route':dest['route'],
         'review_signature':signature,'review_context':dd.digest([recipe['frozen_preview'],recipe['independent_qa']]),
         'delivery_assets':[asset],'delivery_files':[asset]}
    with store.connect() as c:
        for table in ('drive_scopes','drive_deliveries','desktop_slots'):
            require(not c.execute(f'SELECT 1 FROM {table} WHERE job=?',(PARENT,)).fetchone(), 'Normal parent has foreign delivery ownership')
    return job,asset,recipe,cfg


def destination(store,job,recipe,cfg):
    from weekly_drive_retention import deny_job,deny_path
    from folder_names import folder_names
    from datetime import date
    deny_job(cfg,job);mount,_=desktop.config_paths(cfg)
    chain=recipe['destination']['chain'];require([x['name'] for x in chain]==folder_names(date.fromisoformat(job['date']))+[LEAF], 'Seasonal destination names changed')
    here=mount
    for step in chain:
        here=here/step['name']
        require(not here.is_symlink() and here.is_dir() and here.resolve().is_relative_to(mount.resolve()) and desktop.drive_id(here)==step['id'], 'Editorial destination moved or changed')
    deny_path(cfg,here);return here


def timing(job,cfg):
    from delivery_schedule import grant_problem,posting_time
    from zoneinfo import ZoneInfo
    now=datetime.now(timezone.utc)
    grants=[g for g in cfg.get('desktop_delivery',{}).get('immediate_exceptions',[]) if not grant_problem(g)
            and g['scope']=='exact_signatures' and job['id'] in g['jobs'] and g['signatures'].get(job['id'])==job['review_signature']
            and now<datetime.fromisoformat(g['expires_at'])<=posting_time(job,ZoneInfo('Asia/Ho_Chi_Minh'))]
    require(len(grants)==1 and not any(isinstance(g,dict) and g.get('scope')=='all_revisions' and JOB in g.get('jobs',[]) for g in cfg.get('desktop_delivery',{}).get('immediate_exceptions',[])), 'One exact-signature seasonal timing grant required')


def own_digest(asset):return dd.digest([{'id':asset['asset_id'],'sha256':asset['file']['sha256']}])

def check_authority(store,body=None):
    require(_ACTIVE is not None, 'Seasonal authority inactive')
    job,asset,recipe,cfg=build(store,_ACTIVE['request'],live=True)
    require(desktop.uploads_enabled(cfg), 'Uploads disabled');timing(job,cfg)
    dest=destination(store,job,recipe,cfg)
    with store.connect() as c:
        scope=c.execute('SELECT * FROM drive_scopes WHERE job=?',(JOB,)).fetchone()
        require(scope and scope['source']==SOURCE and scope['signature']==job['review_signature'] and scope['files_digest']==own_digest(asset) and scope['basis']==cfg['desktop_delivery']['scheduled_editorial_graphics']['basis'], 'Exact editorial scope absent or changed')
    if body is not None:
        require(_ACTIVE.get('plan') and all(body.get(k)==_ACTIVE['plan'].get(k) for k in PLAN_FIELDS), 'Seasonal plan bytes or preimage changed')
        require(body.get('seasonal_graphic')==_ACTIVE['request'] and body['job']==JOB and body['slot']=='seasonal:square'
                and body['signature']==job['review_signature'] and body['sha256']==asset['file']['sha256']
                and Path(body['destination'])==dest/FILENAME and body['parent_id']==job['route']['id'], 'Seasonal planned authority changed')
    return job,asset,recipe,cfg


def authorize_plan(store,job,asset,dest,authority):
    require(_ACTIVE and authority==_ACTIVE['request'] and job['id']==JOB and asset['asset_id']==ASSET
            and asset['role']=='seasonal' and asset['export_profile']=='square', 'Seasonal plan authority required')
    current,_,recipe,cfg=check_authority(store)
    require(job['review_signature']==current['review_signature'] and Path(dest)==destination(store,current,recipe,cfg), 'Seasonal plan destination changed')
    return FILENAME


def guard_write(store,body):
    seasonal=body.get('seasonal_graphic') or body.get('job')==JOB or str(body.get('slot','')).startswith('seasonal:')
    if not seasonal:return
    require(not any(body.get(k) for k in ('prepared_delivery','retained_final_replacement','retained_aborted_successor','historical_logo_correction','transfer_successor')), 'Mixed seasonal transfer protocols forbidden')
    check_authority(store,body)


def authorize_write(store,body):guard_write(store,body)

def recheck_before_write(store,body):guard_write(store,body)


def run(store,request,*,desktop_lock):
    global _ACTIVE
    require_lock(store,desktop_lock);require(_ACTIVE is None, 'Nested seasonal delivery forbidden')
    global_preflight(store,{})
    job,asset,recipe,cfg=build(store,request,live=True);timing(job,cfg)
    require(desktop.uploads_enabled(cfg), 'Uploads disabled')
    dest=destination(store,job,recipe,cfg)
    digest=own_digest(asset);basis=cfg['desktop_delivery']['scheduled_editorial_graphics']['basis']
    with store.connect() as c:
        old=c.execute('SELECT * FROM drive_scopes WHERE job=?',(JOB,)).fetchone()
        require(not old or old['source']==SOURCE, 'Editorial scope identity collision')
        c.execute('INSERT OR REPLACE INTO drive_scopes VALUES(?,?,?,?,?,?)',(JOB,job['review_signature'],digest,SOURCE,basis,dd.stamp()))
    _ACTIVE={'request':copy.deepcopy(request)}
    try:
        plan=desktop.plan_file(store,job,asset,dest,seasonal_authority=request)
        if plan:
            _ACTIVE['plan']={k:copy.deepcopy(plan.get(k)) for k in PLAN_FIELDS}
            plan['seasonal_graphic']=copy.deepcopy(request);check_authority(store,plan)
            transfer=desktop.write_file(store,plan)
        else:transfer=None
        return {'status':'handed_to_drive' if plan else 'already_handed','job':JOB,'source_parent':PARENT,
                'transfers':[transfer] if transfer else [],'advisory':report_advisories(recipe,store.root),
                'parent_incomplete':True,'child_sets_incomplete':True,'boost_version_pending':True,'remote_readback_pending':True}
    finally:_ACTIVE=None


def report_advisories(recipe,root):return read_pin(root,recipe['independent_qa']).get('visual_advisories',[])

"""Technical first-try delivery. Root alone publishes under the existing desktop lock.
No quality pass is inferred; original defects and QA remain in the transfer journal.
"""
import re
import json,hashlib,subprocess
from pathlib import Path
from PIL import Image
import desktop_delivery as desktop
import drive_delivery as dd
from desktop_prepared_delivery import require,require_lock
REVISION='first-try-delivery-manifest-r1'
AUTH={'path':'docs/first-try-delivery-authorization.json','sha256':'baae0b35bddc57bb3b8f65f02db9757c72a6d6f0658929a0b9fbc1c17c10eb57'}

def pin(root,d):
    require(isinstance(d,dict) and isinstance(d.get('path'),str) and isinstance(d.get('sha256'),str),'Exact input descriptor required')
    p=Path(d['path']);p=p if p.is_absolute() else Path(root)/p
    require(not p.is_symlink() and p.is_file() and desktop.sha(p)==d['sha256'],'Missing/changed pinned input: '+str(p))
    return p.resolve()

def authority(root,d):
    require(d.get('sha256')==AUTH['sha256'],'First-try user authority differs')
    a=json.loads(pin(root,d).read_text());f=a['future_default']
    require(a['revision']=='first-try-delivery-authorization-r1' and f['generation_attempts_per_photograph']==1 and f['visual_quality_blocks_exports_or_uploads'] is False,'Invalid first-try authority')

def current_job(store,job):
    from folder_names import resolve_route
    from assignment_delivery_source import snapshot,owner_matches
    queue,cfg=store.inputs();hits=[x for x in queue['jobs'] if x['id']==job];require(len(hits)==1,'Current job missing/ambiguous')
    raw=hits[0]
    from production_scope import load_effective,classify
    effective,_=load_effective(store.root);require(effective is not None and classify(effective,job)[0]=='ordinary','Current effective production excludes job')
    _,source=desktop.config_paths(cfg);live=snapshot(source,cfg,[raw]);row=live['expected'].get(job,{})
    require(not live['held_dates'] and owner_matches(raw,row) and raw.get('brief_revision')==row.get('brief_revision'),'Live assignment/row/brief differs')
    require(str((raw.get('source_assignment') or {}).get('raw_assignment') or '').strip() in ('','Quentin') and raw.get('production_mode')!='real_original_footage','Excluded assignment/footage')
    require(raw.get('deliverable') is not False and not raw.get('production_hold'),'Nonproduction source')
    routes=json.loads((store.root/'data/state/folder-routes.json').read_text())['routes'];ev=store.evidence(job)
    j={**raw,'evidence':ev,'route':resolve_route(routes,raw,cfg),'review_signature':dd.digest({'raw':raw,'route':resolve_route(routes,raw,cfg)}),'review_context':'first-try-technical-r1'}
    return j,cfg

def _norm(text):
    return ' '.join(str(text or '').casefold().split())

def _variant(text):
    return re.sub(r'(\d) ?ml\b', r'\1 ml', _norm(text))

def _check_source_binding(store,j,chain,cfg):
    contract=chain['contract'];evidence=j['evidence']
    from product_types import product_type
    category=product_type(j)
    require(product_type(contract,legacy_default=True)==category,'Generation product category differs')
    if category=='perfume':
        name=_variant(evidence.get('product_name'));conc=_variant(evidence.get('concentration'));size=_variant(evidence.get('size'))
        require(name and conc and size,'Current perfume evidence missing product_name/concentration/size')
        expected=(name if name.endswith(' '+conc) else name+' '+conc)+' '+size
        require(_variant(contract.get('product'))==expected,'Generation contract product differs from current perfume evidence')
    elif category=='handbag':
        require(isinstance(evidence.get('handbag_identity'),dict) and evidence['handbag_identity'],'Current handbag evidence missing handbag_identity')
        require(contract.get('handbag_identity')==evidence['handbag_identity'],'Generation contract handbag_identity differs')
        require(contract.get('product')==evidence.get('product_name'),'Generation contract product name differs from current handbag evidence')
    elif category=='jewelry':
        require(isinstance(evidence.get('jewelry_identity'),dict) and evidence['jewelry_identity'],'Current jewelry evidence missing jewelry_identity')
        require(contract.get('jewelry_identity')==evidence['jewelry_identity'],'Generation contract jewelry_identity differs')
        require(contract.get('product')==evidence.get('product_name'),'Generation contract product name differs from current jewelry evidence')
    schedule_binding = contract.get('source_schedule_binding')
    alt_binding = contract.get('source_binding')
    has_schedule = 'source_schedule_binding' in contract
    has_alt = 'source_binding' in contract
    if has_schedule:
        _check_binding_fields(j, schedule_binding, cfg)
    if has_alt:
        _check_binding_fields(j, alt_binding, cfg)
    if has_schedule and has_alt:
        require(all(alt_binding.get(k) == schedule_binding.get(k) for k in ('job', 'source_row', 'brief_revision')), 'Conflicting source bindings')
        for k in ('source_sha256', 'workbook_sha256', 'source_file_id'):
            if schedule_binding.get(k) and alt_binding.get(k):
                require(schedule_binding[k] == alt_binding[k], 'Dual binding ' + k + ' differs')
    elif not has_schedule and not has_alt:
        from current_schedule_adoption import verify as verify_current_adoption
        from photo_set import workflow_fields
        markers = workflow_fields(evidence)
        j_adopt = {**j}
        for k, v in markers.items(): j_adopt.setdefault(k, v)
        verify_current_adoption(store, j_adopt, cfg, chain)


def _check_binding_fields(j,binding,cfg):
    require(isinstance(binding,dict) and binding,'Source binding must be a non-empty dict')
    require(binding.get('job')==j['id'],'Source binding job differs')
    require(binding.get('source_row')==j.get('source_row'),'Source binding row differs')
    require(binding.get('brief_revision')==j.get('brief_revision'),'Source binding brief differs')
    if binding.get('source_sha256') and binding.get('workbook_sha256'):
        require(binding['source_sha256']==binding['workbook_sha256'],'Conflicting workbook hash aliases')
    if j.get('source_sha256'):
        require((binding.get('source_sha256') or binding.get('workbook_sha256'))==j['source_sha256'],'Source workbook bytes changed')
    if cfg.get('source_file_id'):
        require(binding.get('source_file_id')==cfg['source_file_id'],'Source workbook identity changed')

def _check_eligibility(store,j,cfg,at=None):
    import delivery_schedule
    queue=store.inputs()[0]
    with store.connect() as c:
        status=delivery_schedule.eligibility(c,j,queue,cfg,at=at)
    require(status['status']=='due','Delivery timing not due: '+status['status'])

def _timing_status(store,j,cfg,at=None):
    import delivery_schedule
    queue=store.inputs()[0]
    with store.connect() as c:
        return delivery_schedule.eligibility(c,j,queue,cfg,at=at)

def cloud_derived(root,job,r):
    """Opt-in Layout 1 replacement source; read-only journal recheck, never verify_chain."""
    import cloud_derived_half_card as derived_source
    claims={'generation_binding','source_binding','binding','master_sha256','generation_chain'}
    require(r.get('role')=='notes' and r.get('scent_card_design')==derived_source.DESIGN and r.get('export_profile')=='square','Cloud-derived source is only for the square-blur-r1 card')
    require(not claims&(set(r)|set(r.get('asset') or {})),'Cloud-derived source must not claim generation binding/master')
    return derived_source.resolve(root,r['cloud_derived_half_card'],job,r.get('source_photo_role'),r['slot'])

def ordinary_derived(root,job,r):
    """Opt-in in-place re-crop of an existing ordinary studio_alt format; never a card, notes or video, never verify_chain."""
    import cloud_derived_ordinary as ordinary_source
    claims={'generation_binding','source_binding','binding','master_sha256','generation_chain','cloud_derived_half_card','scent_card_design','photo_variant','card_kind'}
    require(r.get('role') in ordinary_source.PHOTO_ROLES and r.get('source_photo_role',r['role'])==r['role'] and r.get('slot')==ordinary_source.slot(r['role'],r.get('export_profile')),'Cloud-derived ordinary source is only for the same ordinary studio_alt format')
    require(not claims&(set(r)|set(r.get('asset') or {})),'Cloud-derived ordinary source must not claim generation binding/master or a card')
    return ordinary_source.resolve(root,r['cloud_derived_ordinary'],job,r['role'],r['slot'])

def asset(root,j,r,decode=True,source_cache=None,store=None,cfg=None):
    p=pin(root,{'path':r['path'],'sha256':r['sha256']});require(p.is_relative_to((Path(root)/'outputs').resolve()),'Only finished project outputs may leave')
    require(p.stat().st_size==r['bytes'] and r.get('quality_pass_claimed') is False and isinstance(r.get('known_defects'),list),'Exact bytes and honest advisory required')
    source=pin(root,r['source'])
    if r.get('cloud_derived_ordinary') is not None:
        derived=ordinary_derived(root,j['id'],r)
        require(source==Path(derived['source']['path']) and r['source']['sha256']==derived['source']['sha256'],'Cloud-derived ordinary source differs')
        require(set(derived['inherited_defects'])<=set(r['known_defects']),'Cloud-derived inherited defects omitted')
    elif r.get('cloud_derived_half_card') is not None:
        derived=cloud_derived(root,j['id'],r)
        require(source==Path(derived['source']['path']) and r['source']['sha256']==derived['source']['sha256'],'Cloud-derived source differs')
        require(set(derived['inherited_defects'])<=set(r['known_defects']),'Cloud-derived inherited defects omitted')
    elif r['role']=='video':
        binding=r.get('source_binding') or r.get('binding')
        require(binding is not None,'Video source binding required')
        b=json.loads(pin(root,binding).read_text());require(b.get('job')==j['id'] and b.get('master',{}).get('sha256')==r['source']['sha256'] and b.get('task_id')==r.get('provider_task_id',b.get('task_id')),'Video job/master/task differs')
        records={k:json.loads(pin(root,b[k]).read_text()) for k in ('plan','submission','provider_receipt','submitted_composition')}
        require(records['plan'].get('job_id')==j['id'] and records['submission'].get('task_id')==b['task_id'] and records['provider_receipt'].get('id')==b['task_id'],'Video plan/provider task differs')
        for reference in records['plan'].get('references',[]):
            if reference.get('path') and reference.get('sha256'):pin(root,reference)
    else:
        import image_request
        binding=pin(root,r['generation_binding']);cache_key=(str(binding),r['source']['sha256'])
        chain=(source_cache or {}).get(cache_key)
        if chain is None:
            chain=image_request.verify_chain(binding,root=root,master_path=source,expected_master_sha256=r['source']['sha256'])
            if source_cache is not None:source_cache[cache_key]=chain
        require(chain['job']==j['id'],'Generation belongs to another item')
        expected='studio' if r['role']=='detail' else (r.get('source_photo_role') or r['role'])
        require(chain['role']==expected,'Generation role differs')
        if store is not None and cfg is not None:
            _check_source_binding(store,j,chain,cfg)
    if decode:
        if p.suffix.lower()=='.mp4':
            from export_media import probe
            info=probe(p);require(info['kind']=='video' and info['size'][0]>0 and info['size'][1]>0 and info.get('audio') is True,'Undecodable/silent video')
        else:
            with Image.open(p) as im:im.load();require(im.width>0 and im.height>0,'Undecodable image')
    a={**r.get('asset',{}),**r,**({'cloud_derived_half_card':derived} if r.get('cloud_derived_half_card') is not None else {}),**({'cloud_derived_ordinary':derived} if r.get('cloud_derived_ordinary') is not None else {}),'path':str(p.relative_to(root)),'product_type':j.get('product_type','perfume'),'file':{'path':str(p.relative_to(root)),'sha256':r['sha256']},'visual_qa_advisory':{'authorization_basis':'Quentin first-try delivery; visual success is not a prerequisite'},'qa':((r.get('existing_actual_qa') or {}).get('record') or {'status':r.get('qa_status','unreviewed'),'known_defects':r['known_defects']})}
    from photo_set import workflow_fields
    a.update(workflow_fields(j['evidence']))
    require(dd.asset_slot(a)==r['slot'],'Exact delivery slot differs')
    require(a['role']!='notes' or j.get('product_type','perfume')=='perfume','Perfume-only cards')
    return a

def validate_manifest(store,manifest_path,authorization_path=None):
    p=Path(manifest_path).resolve();m=json.loads(p.read_text());require(m.get('revision')==REVISION and isinstance(m.get('exports'),list) and m['exports'],'First-try manifest required')
    authority(store.root,m['authorization'])
    if authorization_path:require(Path(authorization_path).resolve()==pin(store.root,m['authorization']),'Authority path differs')
    seen=set();out=[];jobs={};source_cache={}
    for r in m['exports']:
        require((r['job'],r['slot']) not in seen,'Duplicate current slot');seen.add((r['job'],r['slot']))
        if r['job'] not in jobs:jobs[r['job']]=current_job(store,r['job'])
        j,cfg=jobs[r['job']];require(desktop.uploads_enabled(cfg),'Uploads disabled')
        a=asset(store.root,j,r,source_cache=source_cache,store=store,cfg=cfg);dest=desktop.destination(j,cfg)
        out.append({'job':j,'asset':a,'destination':str(dest),'record':r})
    return {'manifest':{'path':str(p),'sha256':desktop.sha(p)},'authorization':m['authorization'],'members':out}

def authorize_plan(store,j,a,marker):
    authority(store.root,marker['authorization']);p=pin(store.root,marker['manifest']);m=json.loads(p.read_text())
    hits=[r for r in m['exports'] if r['job']==j['id'] and r['asset_id']==a['asset_id'] and r['slot']==dd.asset_slot(a)]
    require(len(hits)==1 and hits[0]['sha256']==a['file']['sha256'],'Exact first-try member not authorized')
    if hits[0].get('cloud_derived_half_card') is not None:require(cloud_derived(store.root,j['id'],hits[0])==a.get('cloud_derived_half_card'),'Cloud-derived source/target changed before plan')
    if hits[0].get('cloud_derived_ordinary') is not None:require(ordinary_derived(store.root,j['id'],hits[0])==a.get('cloud_derived_ordinary'),'Cloud-derived ordinary source/target changed before plan')
    return hits[0]

def recheck_before_write(store,body,*,check_release=True):
    marker=body['first_try_delivery'];require(marker.get('revision')==REVISION,'Unsupported first-try transfer');authority(store.root,marker['authorization']);p=pin(store.root,marker['manifest']);m=json.loads(p.read_text());hits=[r for r in m['exports'] if r['job']==body['job'] and r['asset_id']==body['asset_id'] and r['slot']==body['slot']]
    require(len(hits)==1 and hits[0]['sha256']==body['sha256'] and (store.root/hits[0]['path']).resolve()==Path(body['source']).resolve(),'Transfer differs from exact authorized member')
    if hits[0].get('cloud_derived_half_card') is not None or body.get('cloud_derived_half_card') is not None:
        import cloud_derived_half_card as derived_source
        derived=cloud_derived(store.root,body['job'],hits[0]);require(body.get('cloud_derived_half_card')==derived,'Cloud-derived provenance changed');derived_source.check_target_body(derived,body)
    if hits[0].get('cloud_derived_ordinary') is not None or body.get('cloud_derived_ordinary') is not None:
        import cloud_derived_ordinary as ordinary_source
        require(hits[0].get('cloud_derived_ordinary') is not None,'Cloud-derived ordinary provenance changed');derived=ordinary_derived(store.root,body['job'],hits[0]);require(body.get('cloud_derived_ordinary')==derived,'Cloud-derived ordinary provenance changed');ordinary_source.check_target_body(derived,body)
    j,cfg=current_job(store,body['job'])
    require(j['review_signature']==body['signature'],'Current row/route changed')
    require(str(desktop.destination(j,cfg))==str(Path(body['destination']).parent) and j['route']['id']==body['parent_id'],'Owned destination changed')
    require(desktop.uploads_enabled(cfg) and desktop.sha(body['source'])==body['sha256'],'Master switch/file changed')
    r=hits[0]
    if r.get('generation_binding') and not r.get('cloud_derived_half_card') and not r.get('cloud_derived_ordinary') and r.get('role')!='video':
        import image_request
        chain=image_request.verify_chain(pin(store.root,r['generation_binding']),root=store.root,expected_master_sha256=r['source']['sha256'])
        _check_source_binding(store,j,chain,cfg)
    if check_release:
        _check_eligibility(store,j,cfg)
    return True

def check_authority(store,body):
    if body.get('cloud_derived_half_card') is not None and body.get('phase')=='handed':return completed_derived(store,body)
    if body.get('cloud_derived_ordinary') is not None and body.get('phase')=='handed':return completed_derived(store,body,'cloud_derived_ordinary')
    if body.get('phase')=='handed':
        return recheck_before_write(store,body,check_release=False)
    return recheck_before_write(store,body,check_release=True)

def completed_derived(store,body,key='cloud_derived_half_card'):
    import importlib
    marker=body['first_try_delivery'];require(marker.get('revision')==REVISION,'Unsupported first-try transfer');authority(store.root,marker['authorization']);p=pin(store.root,marker['manifest']);m=json.loads(p.read_text());hits=[r for r in m['exports'] if r['job']==body['job'] and r['asset_id']==body['asset_id'] and r['slot']==body['slot']]
    require(len(hits)==1 and hits[0]['sha256']==body['sha256'] and hits[0].get(key) is not None and (store.root/hits[0]['path']).resolve()==Path(body['source']).resolve(),'Successor differs from exact authorized member')
    return importlib.import_module(key).completed(store.root,body,hits[0][key])

def publish(store,manifest_path,authorization_path=None,*,desktop_lock):
    require_lock(store,desktop_lock)
    # Under the lock any reserved row belongs to a dead run; recover before reading the manifest so a missing source cannot hide it.
    recovered=desktop.recover_interrupted(store)
    if recovered:return {'status':'blocked','reason':'Interrupted transfer recovered; reconcile before further delivery','recovered':recovered}
    validated=validate_manifest(store,manifest_path,authorization_path)
    if subprocess.run(['pgrep','-f','/Google Drive.app/Contents/MacOS/Google Drive'],capture_output=True).returncode:raise ValueError('Google Drive desktop is not running')
    result=[];already_delivered=[];deferred=[]
    for x in validated['members']:
        require_lock(store,desktop_lock);j,cfg=current_job(store,x['job']['id'])
        marker={'revision':REVISION,'manifest':validated['manifest'],'authorization':validated['authorization']}
        body=desktop.plan_file(store,j,x['asset'],desktop.destination(j,cfg),first_try_authority=marker)
        if body is None:
            already_delivered.append({'job':x['job']['id'],'asset_id':x['asset']['asset_id'],'slot':dd.asset_slot(x['asset'])})
            continue
        status=_timing_status(store,j,cfg)
        if status['status']!='due':
            deferred.append({'job':body['job'],'asset_id':body['asset_id'],'slot':body['slot'],**status})
            continue
        _check_eligibility(store,j,cfg)
        recheck_before_write(store,body,check_release=True);result.append(desktop.write_file(store,body))
    final_status='partial_delivery' if deferred else 'handed_to_drive'
    return {'revision':REVISION,'status':final_status,'requested_files':len(validated['members']),'changed_files':len(result),'already_delivered_files':len(already_delivered),'deferred_files':len(deferred),'transfers':result,'deferred':deferred,'quality_pass_claimed':False,'cloud_verification':'Pending independent remote byte readback; local handoff is not cloud verification'}

def pending_manifest(root):
    """Durable root enrollment consumed by the normal locked desktop worker."""
    p=Path(root)/'data/state/first-try-delivery-pending.json'
    if not p.is_file():return None
    d=json.loads(p.read_text());require(d.get('revision')=='first-try-delivery-enrollment-r1','Invalid first-try enrollment')
    return pin(root,d['manifest'])

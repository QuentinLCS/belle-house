"""Technical first-try delivery. Root alone publishes under the existing desktop lock.
No quality pass is inferred; original defects and QA remain in the transfer journal.
"""
import re
import json,hashlib,os,subprocess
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

def delivered_pin(root,d):
    """(recorded path, content path) of a delivered output: local, or after cleanup removed it its verified exact Drive
    copy (delivered_bytes). Comparisons and records use the recorded path; reads use the content path."""
    require(isinstance(d,dict) and isinstance(d.get('path'),str) and isinstance(d.get('sha256'),str),'Exact input descriptor required')
    p=Path(d['path']);p=p if p.is_absolute() else Path(root)/p
    if os.path.lexists(p):
        q=pin(root,d);return q,q
    import delivered_bytes
    try:content=delivered_bytes.physical(root,p,d['sha256'])
    except delivered_bytes.Unavailable as exc:raise ValueError('Missing/changed pinned input: '+str(exc)) from exc
    return p.resolve(),content

def authority(root,d):
    require(d.get('sha256')==AUTH['sha256'],'First-try user authority differs')
    a=json.loads(pin(root,d).read_text());f=a['future_default']
    require(a['revision']=='first-try-delivery-authorization-r1' and f['generation_attempts_per_photograph']==1 and f['visual_quality_blocks_exports_or_uploads'] is False,'Invalid first-try authority')

def current_job(store,job,carousel_member=False):
    """The live job a member delivers under. A companion carousel (r144 proposal) shares its ordinary job's id: its
    carousel members (carousel_member=True) take the carousel route; every other member keeps the ordinary route,
    signature and product leaf exactly as before. Standalone carousel and editorial jobs are unchanged."""
    from folder_names import resolve_route
    from assignment_delivery_source import snapshot,owner_matches
    queue,cfg=store.inputs();hits=[x for x in queue['jobs'] if x['id']==job];require(len(hits)==1,'Current job missing/ambiguous')
    raw=hits[0]
    from production_scope import load_effective,classify
    effective,_=load_effective(store.root);require(effective is not None,'Current effective production excludes job')
    editorial=None;carousel=None
    if classify(effective,job)[0]=='editorial_drafts':
        # AGENTS r126: the one root-bound source editorial; live binding, never ordinary production.
        from production_scope import require_editorial
        editorial=require_editorial(store.root,job,purpose='editorial delivery')
        require(editorial['raw_job']==raw,'Editorial queue job differs')
    elif classify(effective,job)[0]=='carousel_drafts' or (carousel_member and companion_job(effective,job)):
        # source-product-carousel-r1: a root-bound source carousel; live binding, never ordinary production.
        from production_scope import require_carousel
        carousel=require_carousel(store.root,job,purpose='carousel delivery')
        require(carousel['raw_job']==raw,'Carousel queue job differs')
    else:
        require(classify(effective,job)[0]=='ordinary','Current effective production excludes job')
    _,source=desktop.config_paths(cfg);live=snapshot(source,cfg,[raw]);row=live['expected'].get(job,{})
    require(not live['held_dates'] and owner_matches(raw,row) and raw.get('brief_revision')==row.get('brief_revision'),'Live assignment/row/brief differs')
    # source-row-movement-r1: a job adopted through a hop also needs its own live raw row, header and date exclusions unchanged.
    from source_row_movement import live_check
    live_check(store.root,queue,cfg,raw,source,live)
    # AGENTS r128: a recorded assignment must be exactly Quentin; absent pre-column evidence relies on the live row above.
    from production_scope import _recorded_assignment_exclusion
    require(_recorded_assignment_exclusion(raw) is None and raw.get('production_mode')!='real_original_footage','Excluded assignment/footage')
    if editorial:
        hold=raw.get('production_hold')
        require(raw.get('deliverable') is not False and (not hold or hold.get('reason')==editorial['binding']['supersedes_hold_reason']),'Nonproduction source')
        routes=json.loads((store.root/'data/state/folder-routes.json').read_text())['routes'];ev=store.evidence(job)
        route=resolve_route(routes,raw,cfg,editorial={'job':job,'binding_sha256':editorial['binding_sha256']})
        j={**raw,'evidence':ev,'route':route,'review_signature':dd.digest({'raw':raw,'route':route}),'review_context':'first-try-technical-r1','editorial_binding_sha256':editorial['binding_sha256']}
        return j,cfg
    if carousel:
        hold=raw.get('production_hold')
        require(raw.get('deliverable') is not False and (not hold or hold.get('reason')==carousel['binding']['supersedes_hold_reason']),'Nonproduction source')
        routes=json.loads((store.root/'data/state/folder-routes.json').read_text())['routes'];ev=store.evidence(job)
        key=carousel['route_key'];companion={'route_key':key} if key!=job else {}  # standalone carousels: unchanged
        route=resolve_route(routes,raw,cfg,carousel={'job':job,'binding_sha256':carousel['binding_sha256'],**companion})
        j={**raw,'evidence':ev,'route':route,'review_signature':dd.digest({'raw':raw,'route':route}),'review_context':'first-try-technical-r1','carousel_binding_sha256':carousel['binding_sha256'],
           **({'carousel_route_key':key} if companion else {})}
        return j,cfg
    require(raw.get('deliverable') is not False and not raw.get('production_hold'),'Nonproduction source')
    routes=json.loads((store.root/'data/state/folder-routes.json').read_text())['routes'];ev=store.evidence(job)
    j={**raw,'evidence':ev,'route':resolve_route(routes,raw,cfg),'review_signature':dd.digest({'raw':raw,'route':resolve_route(routes,raw,cfg)}),'review_context':'first-try-technical-r1'}
    return j,cfg

def _norm(text):
    return ' '.join(str(text or '').casefold().split())

def _variant(text):
    return re.sub(r'(\d) ?ml\b', r'\1 ml', _norm(text))

def _moved(store,j,cfg,anchor):
    """source-row-movement-r1: j at an older workbook of the enrolled verified hop chain, for binding checks only."""
    if not anchor or anchor==j.get('source_sha256'):return j
    import source_row_movement
    inputs=getattr(store,'inputs',None)
    return source_row_movement.project_job(store.root,inputs()[0] if inputs else {},cfg,j,anchor)

# The keys current_job adds on top of the queue row; review_signature is digest({'raw': row, 'route': route}).
JOB_DERIVED_KEYS=('evidence','route','review_signature','review_context','editorial_binding_sha256','carousel_binding_sha256','carousel_route_key')

def companion_job(effective,job):
    """r144 proposal: True when this ordinary job has a valid companion carousel draft."""
    return any(d['id']==job and d.get('companion') for d in effective.get('carousel_drafts',[]))

def delivery_key(store,job,carousel_member):
    """Per-invocation cache key of current_job: a companion's carousel members are their own delivery context."""
    if not carousel_member:return job
    from production_scope import load_effective
    effective,_=load_effective(store.root)
    return job+'#source-carousel' if effective is not None and companion_job(effective,job) else job

def moved_since(store,j,cfg,anchor,signature):
    """A delivery made before an adopted, verified row movement: projecting the current job back to the schedule
    version recorded at its handoff (source_sha256) reproduces exactly the signature it was delivered under. Without a
    recorded version, or on any doubt, it is not."""
    return moved_since_reason(store,j,cfg,anchor,signature) is None

def moved_since_reason(store,j,cfg,anchor,signature):
    """None when moved_since holds, else why not (for the refusal message)."""
    if not anchor:return 'the delivery recorded no schedule version (source_sha256)'
    if anchor==j.get('source_sha256'):return 'the schedule version is unchanged, so the row itself changed'
    if j.get('editorial_binding_sha256'):
        return 'editorial members never use row movement'
    import source_row_movement
    raw={k:v for k,v in j.items() if k not in JOB_DERIVED_KEYS}
    # A carousel slide delivered before an adopted move (AGENTS r147 proposal) is recognised the same way: only the exact
    # anchored signature through the verified hop chain, with the current route; its provenance is checked separately.
    try:projected=source_row_movement.project_job(store.root,store.inputs()[0],cfg,raw,anchor,
                                                  allow_carousel=bool(j.get('carousel_binding_sha256')))
    except (ValueError,OSError,KeyError,TypeError) as exc:return 'no verified row movement back to that version ('+str(exc)+')'
    if projected.get('source_sha256')!=anchor:return 'the projection does not reach the recorded schedule version'
    if dd.digest({'raw':projected,'route':j['route']})!=signature:
        return 'the row projected to that version differs from what was delivered (raw row or route)'
    return None

def _binding_view(store,j,binding,cfg):
    if not isinstance(binding,dict):return j
    a,w=binding.get('source_sha256'),binding.get('workbook_sha256')
    require(not (a and w and a!=w),'Conflicting workbook hash aliases')
    return _moved(store,j,cfg,a or w)

def _check_source_binding(store,j,chain,cfg):
    contract=chain['contract'];evidence=j['evidence']
    from product_types import product_type
    category=product_type(j)
    # AGENTS r136: a joint row child proves ALL its queued and reviewed members, never the lead identity alone;
    # a single-item job never carries a row group. Lead identity and product name are checked below as usual.
    import row_product_group
    row_product_group.require_job(contract,j,evidence if row_product_group.selection_members(j) is not None else None)
    require(product_type(contract,legacy_default=True)==category,'Generation product category differs')
    succession=None
    if category=='perfume':
        name=_variant(evidence.get('product_name'));conc=_variant(evidence.get('concentration'));size=_variant(evidence.get('size'))
        require(name and conc and size,'Current perfume evidence missing product_name/concentration/size')
        expected=(name if name.endswith(' '+conc) else name+' '+conc)+' '+size
        if _variant(contract.get('product'))!=expected:
            # Only the exact verified r2 succession may keep its pinned legacy product string; no generic bypass.
            import schedule_source_succession as source_succession
            require(chain.get('master_sha256') in source_succession.R2_GENERATIONS and 'source_schedule_binding' in contract and 'source_binding' not in contract,'Generation contract product differs from current perfume evidence')
            succession=source_succession.verify_r2(store,_moved(store,j,cfg,source_succession.SUCCESSOR['sha256']),cfg,chain)
    elif category=='handbag':
        require(isinstance(evidence.get('handbag_identity'),dict) and evidence['handbag_identity'],'Current handbag evidence missing handbag_identity')
        require(contract.get('handbag_identity')==evidence['handbag_identity'],'Generation contract handbag_identity differs')
        if contract.get('product')!=evidence.get('product_name'):
            # AGENTS r118: a grouped role of a valid variant_group shows every variant under the shared label, which is
            # the current name minus only its final ", <verified focus color>"; validate proves focus == this identity.
            import variant_group
            try:group=variant_group.validate(contract)
            except (ValueError,TypeError,KeyError,AttributeError):group=None
            facts=evidence['handbag_identity'].get('identity')
            brand,color=((facts.get(k) or {}).get('value') if isinstance(facts,dict) and isinstance(facts.get(k),dict) else None for k in ('brand','color'))
            name,label=evidence.get('product_name'),contract.get('product')
            same=group is not None and chain.get('role')==contract.get('role')
            shared=same and all(isinstance(x,str) and x and x==x.strip() for x in (brand,color,name,label))
            suffix=', '+color if shared else ''
            shared=shared and name[-len(suffix):].casefold()==suffix.casefold() and name[:-len(suffix)]==label and label.startswith(brand+' ')
            ok=shared and contract.get('role') in group['grouped_roles']
            # AGENTS r137: the approved focus-alone replacement keeps its job's shared label only under the exact adopted
            # group-revision receipt listing this contract; consulted only when the grouped rule above does not apply.
            ok=ok or (shared and _revision_focus_label(store,j,chain,contract,group))
            require(ok,'Generation contract product name differs from current handbag evidence')
    elif category=='jewelry':
        import schedule_source_succession as source_succession
        if chain.get('master_sha256') in source_succession.R3_GENERATIONS:
            # Only the four exact retained Cartier masters; r3 checks identity and source together, no generic bypass.
            succession=source_succession.verify_r3(store,_moved(store,j,cfg,source_succession.SUCCESSOR['sha256']),cfg,chain)
        else:
            require(isinstance(evidence.get('jewelry_identity'),dict) and evidence['jewelry_identity'],'Current jewelry evidence missing jewelry_identity')
            require(contract.get('jewelry_identity')==evidence['jewelry_identity'],'Generation contract jewelry_identity differs')
            require(contract.get('product')==evidence.get('product_name'),'Generation contract product name differs from current jewelry evidence')
    schedule_binding = contract.get('source_schedule_binding')
    alt_binding = contract.get('source_binding')
    has_schedule = 'source_schedule_binding' in contract
    has_alt = 'source_binding' in contract
    if succession is not None:
        pass
    elif has_schedule and not has_alt and chain.get('master_sha256') in (evidence.get('current_schedule_successions') or {}):
        import schedule_source_succession as source_succession
        anchored=_moved(store, j, cfg, source_succession.SUCCESSOR['sha256'])
        if chain['master_sha256'] in source_succession.R2_GENERATIONS:
            succession=source_succession.verify_r2(store, anchored, cfg, chain)
        else:
            source_succession.verify(store, anchored, cfg, chain)
    elif has_schedule:
        _check_binding_fields(_binding_view(store, j, schedule_binding, cfg), schedule_binding, cfg)
    if has_alt and not (succession is not None and category=='jewelry'):
        # r3 already proved the historical source_binding against its exact row-96 successor.
        import source_identity_completion as identity_completion
        if identity_completion.applies(chain, alt_binding):
            # source-identity-completion-r1: only the ten pinned Bvlgari generations complete a missing source_file_id.
            alt_binding = identity_completion.complete(store, j, cfg, chain, alt_binding)
        _check_binding_fields(_binding_view(store, j, alt_binding, cfg), alt_binding, cfg)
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
    # r2 retains its source only with an explicit advisory the delivered record must carry.
    return succession[2] if succession else None


def _revision_focus_label(store,j,chain,contract,group):
    """True only for the listed focus role of a REVISION_JOBS job whose adopted receipt validates this exact contract
    (variant_group.revision_change, unchanged). Absent receipt: False; malformed, stale or unlisted: ValueError."""
    import variant_group
    job,role,path=contract.get('job'),contract.get('role'),chain.get('contract_path')
    pair=variant_group.REVISION_ROLES.get(job) if isinstance(job,str) else None
    root=getattr(store,'root',None) if store is not None else None
    if not (pair and role==pair['focus'] and job==j.get('id') and root is not None and isinstance(path,str) and path):
        return False
    try:
        receipt=variant_group.revision_change(contract,group,root,Path(root)/path)
    except (ValueError,TypeError,KeyError,AttributeError,OSError) as exc:
        raise ValueError('Generation contract product name differs from current handbag evidence; group revision receipt rejected: '+str(exc)) from exc
    return receipt is not None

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

EDITORIAL_SLOT='editorial:square'
CLOUD_MARKERS=('cloud_derived_half_card','cloud_derived_ordinary')

def _editorial(*records):
    """AGENTS r126 trigger: the provenance key or the editorial slot/role, so a stripped marker is still checked."""
    return any('source_editorial' in x or x.get('slot')==EDITORIAL_SLOT or x.get('role')=='editorial' for x in records if isinstance(x,dict))

def _editorial_member(store,body,hit):
    """Exact editorial member + body: no cloud-derived or ordinary chain markers, equal provenance, live verification."""
    import source_editorial
    present=[k for k in (*CLOUD_MARKERS,'generation_binding') if k in hit or k in body]
    require(not present,'Editorial transfer must not carry cloud-derived markers or an ordinary chain: '+', '.join(present))
    require('source_editorial' in hit and 'source_editorial' in body and body['source_editorial']==hit['source_editorial'],'Editorial provenance changed')
    require(body.get('slot')==EDITORIAL_SLOT and hit.get('slot')==EDITORIAL_SLOT,'Editorial slot differs')
    return source_editorial.verify_member(store.root,body['job'],hit)

CAROUSEL_PREFIX='carousel-'
CAROUSEL_FORBIDDEN=(*CLOUD_MARKERS,'generation_binding','source_editorial')

def _carousel(*records):
    """source-product-carousel-r1 trigger: the provenance key or a carousel- role/slot, so a stripped marker is still checked."""
    return any('source_carousel' in x or str(x.get('role') or '').startswith(CAROUSEL_PREFIX)
               or str(x.get('slot') or '').startswith(CAROUSEL_PREFIX) for x in records if isinstance(x,dict))

def _carousel_member(store,body,hit):
    """Exact carousel member + body: no cloud-derived, editorial or ordinary chain markers, equal provenance, live verification."""
    import source_carousel
    present=[k for k in CAROUSEL_FORBIDDEN if k in hit or k in body]
    require(not present,'Carousel transfer must not carry cloud-derived/editorial markers or an ordinary chain: '+', '.join(present))
    require('source_carousel' in hit and 'source_carousel' in body and body['source_carousel']==hit['source_carousel'],'Carousel provenance changed')
    require(body.get('slot')==hit.get('slot') and str(hit.get('slot') or '').startswith(CAROUSEL_PREFIX),'Carousel slot differs')
    return source_carousel.verify_member(store.root,body['job'],hit)

def asset(root,j,r,decode=True,source_cache=None,store=None,cfg=None):
    p,content=delivered_pin(root,{'path':r['path'],'sha256':r['sha256']});require(p.is_relative_to((Path(root)/'outputs').resolve()),'Only finished project outputs may leave')
    require(content.stat().st_size==r['bytes'] and r.get('quality_pass_claimed') is False and isinstance(r.get('known_defects'),list),'Exact bytes and honest advisory required')
    source,_=delivered_pin(root,r['source'])  # masters are local; a cloud-derived source may be a removed delivered copy
    carousel=_carousel(r)
    editorial=not carousel and _editorial(r)
    if carousel:
        import source_carousel
        source_carousel.verify_member(root,j['id'],r)
    elif editorial:
        import source_editorial
        source_editorial.verify_member(root,j['id'],r)
    elif r.get('cloud_derived_ordinary') is not None:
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
        _video_source_gate(root,r,j,source_cache)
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
        # AGENTS r140: a print-marked master's outputs deliver only with its passing identity gate, whatever renderer made them.
        import identity_gate
        identity_gate.require_for_export(root,chain.get('contract') or {},chain,r.get('identity_gate'))
        if store is not None and cfg is not None:
            advisory=_check_source_binding(store,j,chain,cfg)
            require(advisory is None or advisory in r['known_defects'],'Retained-source advisory omitted from known defects')
    if decode:
        if p.suffix.lower()=='.mp4':
            from export_media import probe
            info=probe(content);require(info['kind']=='video' and info['size'][0]>0 and info['size'][1]>0 and info.get('audio') is True,'Undecodable/silent video')
        else:
            with Image.open(content) as im:im.load();require(im.width>0 and im.height>0,'Undecodable image')
    a={**r.get('asset',{}),**r,**({'cloud_derived_half_card':derived} if r.get('cloud_derived_half_card') is not None else {}),**({'cloud_derived_ordinary':derived} if r.get('cloud_derived_ordinary') is not None else {}),'path':str(p.relative_to(root)),'product_type':j.get('product_type','perfume'),'file':{'path':str(p.relative_to(root)),'sha256':r['sha256']},'visual_qa_advisory':{'authorization_basis':'Quentin first-try delivery; visual success is not a prerequisite'},'qa':((r.get('existing_actual_qa') or {}).get('record') or {'status':r.get('qa_status','unreviewed'),'known_defects':r['known_defects']})}
    if not editorial and not carousel:
        from photo_set import workflow_fields
        a.update(workflow_fields(j['evidence']))
    require(dd.asset_slot(a)==r['slot'],'Exact delivery slot differs')
    require(a['role']!='notes' or j.get('product_type','perfume')=='perfume','Perfume-only cards')
    return a

def validate_manifest(store,manifest_path,authorization_path=None):
    p=Path(manifest_path).resolve();m=json.loads(p.read_text());require(m.get('revision')==REVISION and isinstance(m.get('exports'),list) and m['exports'],'First-try manifest required')
    authority(store.root,m['authorization'])
    if authorization_path:require(Path(authorization_path).resolve()==pin(store.root,m['authorization']),'Authority path differs')
    seen=set();names=set();out=[];jobs={};source_cache={}
    for r in m['exports']:
        require((r['job'],r['slot']) not in seen,'Duplicate current slot');seen.add((r['job'],r['slot']))
        key=(r['job'],_carousel(r))
        if key not in jobs:jobs[key]=current_job(store,r['job'],**({'carousel_member':True} if key[1] else {}))
        j,cfg=jobs[key];require(desktop.uploads_enabled(cfg),'Uploads disabled')
        a=asset(store.root,j,r,source_cache=source_cache,store=store,cfg=cfg);dest=desktop.destination(j,cfg)
        # Resolve the readable name before publishing; aliased roles must not share a destination file.
        name=desktop.readable_filename(a,Path(r['path']).suffix)
        require((r['job'],name) not in names,'Duplicate destination filename within job: '+name);names.add((r['job'],name))
        out.append({'job':j,'asset':a,'destination':str(dest),'record':r})
    return {'manifest':{'path':str(p),'sha256':desktop.sha(p)},'authorization':m['authorization'],'members':out}

def authorize_plan(store,j,a,marker):
    authority(store.root,marker['authorization']);p=pin(store.root,marker['manifest']);m=json.loads(p.read_text())
    hits=[r for r in m['exports'] if r['job']==j['id'] and r['asset_id']==a['asset_id'] and r['slot']==dd.asset_slot(a)]
    require(len(hits)==1 and hits[0]['sha256']==a['file']['sha256'],'Exact first-try member not authorized')
    if _carousel(hits[0],a):
        # source-product-carousel-r1: plan time verifies the exact carousel member, never a derived/editorial/ordinary chain.
        present=[k for k in CAROUSEL_FORBIDDEN if k in hits[0] or k in a]
        require(not present,'Carousel member must not carry cloud-derived/editorial markers or an ordinary chain: '+', '.join(present))
        require('source_carousel' in hits[0] and a.get('source_carousel')==hits[0]['source_carousel'],'Carousel provenance changed before plan')
        import source_carousel
        source_carousel.verify_member(store.root,j['id'],hits[0])
        return hits[0]
    if _editorial(hits[0],a):
        # AGENTS r126: plan time verifies the exact editorial member, never a derived or ordinary chain.
        present=[k for k in (*CLOUD_MARKERS,'generation_binding') if k in hits[0] or k in a]
        require(not present,'Editorial member must not carry cloud-derived markers or an ordinary chain: '+', '.join(present))
        require('source_editorial' in hits[0] and a.get('source_editorial')==hits[0]['source_editorial'],'Editorial provenance changed before plan')
        import source_editorial
        source_editorial.verify_member(store.root,j['id'],hits[0])
        return hits[0]
    if hits[0].get('cloud_derived_half_card') is not None:require(cloud_derived(store.root,j['id'],hits[0])==a.get('cloud_derived_half_card'),'Cloud-derived source/target changed before plan')
    if hits[0].get('cloud_derived_ordinary') is not None:require(ordinary_derived(store.root,j['id'],hits[0])==a.get('cloud_derived_ordinary'),'Cloud-derived ordinary source/target changed before plan')
    return hits[0]

def _video_source_gate(root,r,j=None,cache=None):
    """AGENTS r140: a video animated from a print-marked studio needs that studio's passing gate, read from the
    video's pinned submitted composition; checked at manifest validation and again before every write.
    AGENTS r143: a handbag video also replays its source through handbag_video.gate (below)."""
    binding=r.get('source_binding') or r.get('binding')
    require(binding is not None,'Video source binding required')
    b=json.loads(pin(root,binding).read_text())
    import video_studio_selection
    studio=video_studio_selection.require_delivered_gate(root,json.loads(pin(root,b['submitted_composition']).read_text()))
    if j is not None:_handbag_video_source_gate(root,j,r,b,cache)
    return studio

HANDBAG_VIDEO_EVIDENCE=('handbag_identity','product_details_assessment','video_generation_plan','video_source_master')

def _handbag_video_source_gate(root,j,r,b,cache=None):
    """AGENTS r143, source only: a handbag video leaves only when handbag_video.gate replays its source, as on the
    normal route: the adopted identity with every canonical original re-authenticated (sent or not), the current plan,
    assessment and working master, the replayed submitted composition and its exact export entry. Required when the
    video's own pinned plan, the current job or its review is a handbag, never from an optional record marker. Its .ok
    is a source check, not a visual pass (r113): known defects and failed or missing QA still deliver."""
    root=Path(root);evidence=j.get('evidence') or {}
    plan_path=pin(root,b['plan']) if isinstance(b.get('plan'),dict) else None
    plan=json.loads(plan_path.read_text()) if plan_path else {}
    import handbag_video,handbag_video_inputs as selected_inputs
    if not (selected_inputs.KEY in plan or plan.get('product_type')=='handbag' or 'handbag_identity' in plan
            or j.get('product_type')=='handbag' or evidence.get('product_type')=='handbag'):
        return None
    require(plan_path is not None,'Handbag video binding must pin its source plan')
    job={**j,**{k:evidence.get(k) for k in HANDBAG_VIDEO_EVIDENCE}}
    pin(root,job.get('product_details_assessment') or {})  # the adopted assessment's exact bytes; the gate compares its revision
    current=job.get('video_generation_plan') or {}
    require(pin(root,current)==plan_path and current.get('sha256')==b['plan']['sha256'],'Handbag video binding plan differs from the current reviewed plan')
    # The record's own export descriptors are combinable: the first-try record wins over its nested asset.
    a={**(r.get('asset') or {}),**r,'file':{'path':r['path'],'sha256':r['sha256']}}
    gate=handbag_video.gate(root,job,a,'first-try-technical-r1')
    require(gate.get('ok') is True and gate.get('sha256')==r['sha256'],'Handbag video source gate refused: '+'; '.join(gate.get('issues') or ['unknown']))
    # The composition the r140 studio gate read is the one seedance wrote beside this plan, replayed above.
    composition=pin(root,b['submitted_composition'])
    require(composition==(plan_path.parent/'submitted-composition.json').resolve(),'Handbag video binding names another submitted composition')
    if selected_inputs.KEY in plan:
        _,digest=selected_inputs.load_submitted(plan_path)
        require(b['submitted_composition']['sha256']==digest,'Handbag video binding composition differs from the replayed composition')
    # Provider task output -> rendered working master: identical, or a pinned normalization whose decoded frames match.
    raw=b['master'];working=job['video_source_master'];render=b.get('render_source_master') or raw
    # Both physical files must still match their pins, even when their recorded hashes are identical.
    pin(root,raw);pin(root,render)
    require(isinstance(r.get('source'),dict) and
            (r['source'].get('path'),r['source'].get('sha256'))==(raw.get('path'),raw.get('sha256')),
            'Handbag video record source differs from the provider task output binding')
    require(working.get('sha256')==gate['binding']['source_master_sha256'] and (render.get('path'),render.get('sha256'))==(working.get('path'),working.get('sha256')),
            'Handbag video rendered master differs from the provider task output binding')
    if render.get('sha256')!=raw.get('sha256'):_normalized_from_provider(root,b,raw,render,cache)
    return gate

def _frames_sha256(path,frames=None):
    """sha256 of the decoded first video stream (yuv420p), optionally its first frames only, with the frame count."""
    from export_media import probe
    w,h=probe(path)['size'];size=w*h*3//2
    cmd=['ffmpeg','-v','error','-i',str(path),'-map','0:v:0',*(['-frames:v',str(frames)] if frames else []),'-f','rawvideo','-pix_fmt','yuv420p','-']
    digest=hashlib.sha256();total=0
    with subprocess.Popen(cmd,stdout=subprocess.PIPE) as proc:
        for chunk in iter(lambda:proc.stdout.read(1<<20),b''):digest.update(chunk);total+=len(chunk)
    require(proc.returncode==0 and size>0 and total%size==0,'Undecodable video frames: '+str(path))
    return digest.hexdigest(),total//size

def _normalized_from_provider(root,b,raw,render,cache=None):
    """The working master's decoded frames are exactly the provider master's first frames (pinned normalization)."""
    n=json.loads(pin(root,b['normalization']).read_text())
    same=lambda x,y:isinstance(x,dict) and (x.get('path'),x.get('sha256'))==(y.get('path'),y.get('sha256'))
    require(same(n.get('provider_master'),raw) and same(n.get('render_source_master'),render) and type(n.get('working_frames')) is int and n['working_frames']>0,
            'Video normalization does not link the provider task output to the rendered master')
    key=('normalized-frames',raw['sha256'],render['sha256'],n['working_frames'])
    if cache is not None and cache.get(key):return
    working_sha,count=_frames_sha256(pin(root,render))
    provider_sha,provided=_frames_sha256(pin(root,raw),n['working_frames'])
    require(count==provided==n['working_frames'] and working_sha==provider_sha,'Rendered master frames are not the provider task output frames')
    if cache is not None:cache[key]=True

def recheck_before_write(store,body,*,check_release=True):
    marker=body['first_try_delivery'];require(marker.get('revision')==REVISION,'Unsupported first-try transfer');authority(store.root,marker['authorization']);p=pin(store.root,marker['manifest']);m=json.loads(p.read_text());hits=[r for r in m['exports'] if r['job']==body['job'] and r['asset_id']==body['asset_id'] and r['slot']==body['slot']]
    require(len(hits)==1 and hits[0]['sha256']==body['sha256'] and (store.root/hits[0]['path']).resolve()==Path(body['source']).resolve(),'Transfer differs from exact authorized member')
    carousel=_carousel(hits[0],body)
    editorial=not carousel and _editorial(hits[0],body)
    if carousel:
        # source-product-carousel-r1: before any derived block; no derived module is imported for a carousel transfer.
        _carousel_member(store,body,hits[0])
    elif editorial:
        # AGENTS r126: before any derived block; no derived module is imported for an editorial transfer.
        _editorial_member(store,body,hits[0])
    else:
        if hits[0].get('cloud_derived_half_card') is not None or body.get('cloud_derived_half_card') is not None:
            import cloud_derived_half_card as derived_source
            derived=cloud_derived(store.root,body['job'],hits[0]);require(body.get('cloud_derived_half_card')==derived,'Cloud-derived provenance changed');derived_source.check_target_body(derived,body)
        if hits[0].get('cloud_derived_ordinary') is not None or body.get('cloud_derived_ordinary') is not None:
            import cloud_derived_ordinary as ordinary_source
            require(hits[0].get('cloud_derived_ordinary') is not None,'Cloud-derived ordinary provenance changed');derived=ordinary_derived(store.root,body['job'],hits[0]);require(body.get('cloud_derived_ordinary')==derived,'Cloud-derived ordinary provenance changed');ordinary_source.check_target_body(derived,body)
    j,cfg=current_job(store,body['job'],**({'carousel_member':True} if carousel else {}))
    # A completed receipt delivered before an adopted row movement keeps its exact anchored signature; a new write
    # always binds the current one.
    if j['review_signature']!=body['signature']:
        why='a new write always binds the current row' if body.get('phase')!='handed' else moved_since_reason(
            store,j,cfg,body.get('source_sha256'),body['signature'])
        require(why is None,'Current row/route changed: '+str(why))
    require(str(desktop.destination(j,cfg))==str(Path(body['destination']).parent) and j['route']['id']==body['parent_id'],'Owned destination changed')
    require(desktop.uploads_enabled(cfg) and desktop.sha(body['source'])==body['sha256'],'Master switch/file changed')
    r=hits[0]
    if r.get('generation_binding') and not r.get('cloud_derived_half_card') and not r.get('cloud_derived_ordinary') and r.get('role')!='video' and not editorial and not carousel:
        import image_request
        chain=image_request.verify_chain(pin(store.root,r['generation_binding']),root=store.root,expected_master_sha256=r['source']['sha256'])
        import identity_gate  # AGENTS r140: re-checked before every write
        identity_gate.require_for_export(store.root,chain.get('contract') or {},chain,r.get('identity_gate'))
        advisory=_check_source_binding(store,j,chain,cfg)
        require(advisory is None or advisory in (r.get('known_defects') or []),'Retained-source advisory omitted from known defects')
    if r.get('role')=='video' and not r.get('cloud_derived_half_card') and not r.get('cloud_derived_ordinary') and not editorial and not carousel:
        _video_source_gate(store.root,r,j)  # AGENTS r140/r143: re-checked before every write
    if check_release:
        _check_eligibility(store,j,cfg)
    return True

def recover_editorial_check(store,body):
    """AGENTS r126, read-only: exact editorial provenance before interrupted-transfer recovery acts.

    Recovery never publishes, so release timing and route resolution are not rerun here;
    restoration keeps the existing inode/Drive-ID/backup checks.
    """
    marker=body['first_try_delivery'];require(marker.get('revision')==REVISION,'Unsupported first-try transfer');authority(store.root,marker['authorization']);p=pin(store.root,marker['manifest']);m=json.loads(p.read_text())
    hits=[r for r in m['exports'] if r['job']==body['job'] and r['asset_id']==body['asset_id'] and r['slot']==body['slot']]
    require(len(hits)==1 and hits[0]['sha256']==body['sha256'] and (store.root/hits[0]['path']).resolve()==Path(body['source']).resolve(),'Transfer differs from exact authorized member')
    _editorial_member(store,body,hits[0])
    return True

def recover_carousel_check(store,body):
    """source-product-carousel-r1, read-only: exact carousel provenance before interrupted-transfer recovery acts."""
    marker=body['first_try_delivery'];require(marker.get('revision')==REVISION,'Unsupported first-try transfer');authority(store.root,marker['authorization']);p=pin(store.root,marker['manifest']);m=json.loads(p.read_text())
    hits=[r for r in m['exports'] if r['job']==body['job'] and r['asset_id']==body['asset_id'] and r['slot']==body['slot']]
    require(len(hits)==1 and hits[0]['sha256']==body['sha256'] and (store.root/hits[0]['path']).resolve()==Path(body['source']).resolve(),'Transfer differs from exact authorized member')
    _carousel_member(store,body,hits[0])
    return True

def check_authority(store,body):
    if _carousel(body):
        require(not any(k in body for k in (*CLOUD_MARKERS,'source_editorial')),'Carousel transfer must not carry cloud-derived or editorial markers')
        return recheck_before_write(store,body,check_release=body.get('phase')!='handed')
    if _editorial(body):
        require(not any(k in body for k in CLOUD_MARKERS),'Editorial transfer must not carry cloud-derived markers')
        return recheck_before_write(store,body,check_release=body.get('phase')!='handed')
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
        require_lock(store,desktop_lock);j,cfg=current_job(store,x['job']['id'],**({'carousel_member':True} if _carousel(x['record']) else {}))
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

"""Opt-in reviewed photograph cohorts; full required membership remains unchanged."""
import hashlib
import json
from pathlib import Path
from PIL import Image

REVISION='reviewed-photo-families-r1'
SCOPE='reviewed_photo_families'
PROFILES={'square','feed','feed-4x5','story','landscape','collage-left','collage-wide'}
ROLES=('hero','detail','extra','studio_alt','studio_fifth')
DESIGNS={'square-blur-r1','square-surround-r1'}
JOBS=frozenset(['2026-10-12-morning','2026-10-12-midday','2026-10-12-evening','2026-10-13-morning','2026-10-13-midday','2026-10-13-evening','2026-10-14-morning','2026-10-14-midday','2026-10-14-evening','2026-10-15-midday','2026-10-15-evening','2026-10-16-midday','2026-10-16-evening--louis-vuitton-afternoon-swim','2026-10-16-evening--nishane-ani','2026-10-16-evening--dior-sakura','2026-10-16-evening--hermes-ambre-narguile','2026-10-17-morning','2026-10-17-midday','2026-10-18-morning','2026-10-18-midday','2026-10-18-evening'])
MARKERS={'photo_workflow_revision':'all-items-five-r1','photo_set_revision':'five-photos-r1','delivery_naming_revision':'five-photos-r1'}

class CoverageChanged(Exception):pass

def require(ok,message):
    if not ok:raise ValueError(message)

def pinned(root,pin):
    require(isinstance(pin,dict) and set(pin)=={'path','sha256'},'Exact proof pin required')
    root=Path(root).resolve();p=(root/pin['path']).resolve()
    require(p.is_relative_to(root) and p.is_file() and hashlib.sha256(p.read_bytes()).hexdigest()==pin['sha256'],'Proof bytes changed')
    return p

def independent_file(root,j,a,context,chain):
    """Consume original QA-owner records; do not infer a pass from advisory status."""
    descriptor=a.get('independent_upfront_qa')
    patch=json.loads(pinned(root,descriptor).read_text())
    rows=[x for x in patch['assets'] if x.get('id')==a['asset_id']]
    require(len(rows)==1,'One exact independently reviewed asset required')
    qa=rows[0]['qa'];observed=qa.get('observed') or {}
    require(qa.get('sha256')==a['file']['sha256'] and qa.get('image_qa_revision')=='image-observed-qa-r1'
        and isinstance(qa.get('reviewer'),str) and qa['reviewer'].strip() and qa.get('checked_at')
        and qa.get('critical_findings')==[], 'Independent critical QA missing')
    checks=qa.get('checks') or {}
    require(all(checks.get(k) is True for k in ('native_visual_inspection','actual_360_visual_inspection','label_fidelity','full_frame_crop','factual_content_complete')),'Actual independent native/mobile and complete-item checks required')
    require(observed.get('master_sha256')==a['master_sha256'] and observed.get('request_id')==chain['request_id']
        and observed.get('scene_contract_sha256')==chain['contract_sha256'],'Independent master/request/contract differs')
    report=json.loads(pinned(root,qa['upfront_output_qa']).read_text())
    require(report.get('schema')=='independent-upfront-derivative-qa-r1' and report.get('job')==j['id'],'Unsupported independent derivative report')
    hits=[x for x in report['assets'] if x.get('asset_id')==a['asset_id']]
    require(len(hits)==1 and hits[0].get('qa_status') in {'passed','passed_with_advisory','passed_with_advisories','passed_with_advisory_logo_contrast','passed_with_advisory_mobile_card_text_contrast'} and isinstance(hits[0].get('observations'),str) and len(hits[0]['observations'].strip())>=25,'Exact output has not passed critical visual review')
    row=hits[0];require(row['native']['sha256']==a['file']['sha256'],'Native reviewed bytes differ')
    import delivered_bytes
    delivered_bytes.verified(root,row['native']['path'],row['native']['sha256']);mobile=pinned(root,row['mobile'])  # native may be a removed delivered copy
    with Image.open(mobile) as im:require(im.width==360,'Actual360 preview required')
    for key in ('frozen_preview','preview_index','source_qa'):pinned(root,qa[key])
    require((a.get('qa') or {}).get('context')==context,'Current QA context required')
    return descriptor

def nominated_cards(current, finals):
    """Only explicit linked families share the selected primary's pinned manifest."""
    primary = finals.get('notes', [])
    if len(primary) != 1:return []
    p = primary[0];family = p.get('format_family');names = p.get('companion_format_families')
    if (not any(p is a for a in current) or p.get('role') != 'notes' or p.get('export_profile') != 'square'
        or p.get('companion_of') or (p.get('review') or {}).get('choice') in ('clear','reject') or p.get('comments')
        or not isinstance(family,str) or not family or not isinstance(names,list)
        or any(not isinstance(n,str) or not n or n==family for n in names) or len(names)!=len(set(names))):return []
    pin = p.get('card_coverage_manifest')
    legacy = p.get('variant_manifest'), p.get('variant_manifest_sha256')
    if not (isinstance(pin,dict) and set(pin)=={'path','sha256'}) and not all(isinstance(v,str) and v for v in legacy):return []
    out=[]
    for name in names:
        hits=[a for a in current if a.get('format_family')==name]
        if len(hits)!=1:continue
        a=hits[0]
        if (a.get('role')!='notes' or a.get('export_profile')!='square' or a.get('required_export_profiles')!=['square']
            or a.get('companion_of')!=family or (a.get('review') or {}).get('choice') in ('clear','reject') or a.get('comments')):continue
        if pin:
            if a.get('card_coverage_manifest')!=pin:continue
        elif (a.get('variant_manifest'),a.get('variant_manifest_sha256'))!=legacy:continue
        out.append(a)
    return out

def policy_for(j,cfg,context):
    from production_scope import _recorded_assignment_exclusion  # AGENTS r128: recorded assignment exactly Quentin
    p=cfg.get('desktop_delivery',{}).get('photo_family_partial_release')
    if (not isinstance(p,dict) or set(p)!={'revision','enabled','authorization_basis','jobs'}
        or p.get('revision')!=REVISION or p.get('enabled') is not True
        or not isinstance(p.get('authorization_basis'),str) or not p['authorization_basis'].strip()
        or not isinstance(p.get('jobs'),dict) or set(p['jobs'])!=JOBS or j.get('id') not in JOBS):return None
    pin=p['jobs'][j['id']]
    if (not isinstance(pin,dict) or set(pin)!={'context','source_row','brief_revision'}
        or pin['context']!=context or any(pin[k]!=j.get(k) for k in ('source_row','brief_revision'))
        or any(j.get(k)!=v for k,v in MARKERS.items())
        or not '2026-10-12'<=j.get('date','')<='2026-10-18'
        or j.get('deliverable') is False or j.get('production_hold')
        or _recorded_assignment_exclusion(j) is not None
        or j.get('production_mode')=='real_original_footage'):return None
    return p

def partial(store,j,cfg,context,sig,required,finals,assets,route,pending,blockers,blocker_roles,holds,hold_roles,hold_records,clean,gate_members=None):
    p=policy_for(j,cfg,context)
    if not p:return None
    try:return _partial(store,j,cfg,context,sig,required,finals,assets,route,pending,blockers,blocker_roles,holds,hold_roles,hold_records,clean,gate_members,p)
    except (OSError,ValueError,KeyError,TypeError):return None

def _partial(store,j,cfg,context,sig,required,finals,assets,route,pending,blockers,blocker_roles,holds,hold_roles,hold_records,clean,gate_members,p):
    import drive_delivery as dd
    import image_request
    from product_types import list_cards_required
    require(route and not pending and not any(r is None for r in blocker_roles+hold_roles),'Global hold')
    require(len(blockers)==len(blocker_roles) and len(holds)==len(hold_roles)==len(hold_records or []),'Typed hold coverage required')
    current=[a for a in assets if a.get('stage') in {'draft','final'}]
    require(not any(a.get('comments') or (a.get('review') or {}).get('choice')=='reject' for a in current),'Feedback holds the job')
    require(set(ROLES)<=set(required),'All five remain required')
    files=[];selected=[];families={};excluded=[];proofs=[];ordinary_coverage={}
    def key(a):return a.get('asset_id'),(a.get('file') or {}).get('sha256')
    def checked(a,source_role):
        require(clean(a) and (a.get('reuse_cleared') is True or dd.source_cleared(store,a)),'Source/release not cleared')
        g=a.get('image_provenance_gate') or {}
        require(g.get('ok') is True and g.get('sha256')==key(a)[1] and g.get('context')==context,'Source provenance differs')
        chain=image_request.verify_chain(a['generation_binding'],root=store.root,expected_master_sha256=a['master_sha256'])
        import identity_gate  # AGENTS r140: a print-marked master is released only through the gated first-try route
        identity_gate.refuse_ungated_route(chain.get('contract') or {},'photo-family partial release')
        require(a.get('product_type',j.get('product_type','perfume'))==j.get('product_type','perfume') and chain['contract'].get('product_type','perfume')==j.get('product_type','perfume'),'Product category differs')
        require(chain['job']==j['id'] and chain['role']==source_role and chain['contract'].get('revision')=='scene-contract-r5'
            and all(chain['contract'].get(k)==v for k,v in MARKERS.items()),'Wrong enrolled generation')
        binding=chain['contract'].get('source_schedule_binding') or chain['contract'].get('source_binding') or {}
        if 'source_schedule_binding' not in chain['contract'] and 'source_binding' not in chain['contract']:
            from current_schedule_adoption import verify as verify_current_adoption
            binding,adoption_pin=verify_current_adoption(store,j,cfg,chain)
            proofs.append(adoption_pin)
        alternate=chain['contract'].get('source_binding')
        if alternate and chain['contract'].get('source_schedule_binding'):
            require(all(alternate.get(k)==binding.get(k) for k in ('job','source_row','brief_revision')),'Conflicting source bindings')
        require(all(binding.get(k)==j.get(k) for k in ('source_row','brief_revision')) and binding.get('job')==j['id'],'Stale generation brief')
        if binding.get('source_sha256') and binding.get('workbook_sha256'):require(binding['source_sha256']==binding['workbook_sha256'],'Conflicting workbook hashes')
        if j.get('source_sha256'):require((binding.get('source_sha256') or binding.get('workbook_sha256'))==j['source_sha256'],'Source workbook bytes changed')
        if cfg.get('source_file_id'):require(binding.get('source_file_id')==cfg['source_file_id'],'Source workbook identity changed')
        proofs.append(independent_file(store.root,j,a,context,chain))
        return chain
    for role in ROLES:
        hits=finals.get(role,[]);reason='current photograph not selected exactly once'
        cohort=[]
        if len(hits)==1:
            primary=hits[0]
            if primary.get('primary_object_framing'):
                # Only this exact nominated source/family gets member-level release.
                # Keep every required profile on the assets; absence is coverage,
                # never permission to relabel a partial family as complete.
                candidates=[a for a in current if a.get('role')==role and a.get('format_family')==primary.get('format_family')]
                try:
                    require(primary.get('format_family') and candidates and any(a is primary for a in candidates),'Current nominated family required')
                    require(all(a.get('master_sha256')==primary.get('master_sha256') and a.get('generation_binding')==primary.get('generation_binding')
                        and a.get('primary_object_framing')==primary['primary_object_framing'] and set(a.get('required_export_profiles') or [])==PROFILES for a in candidates),'Primary member source/policy/required membership differs')
                    accepted=[]
                    for a in candidates:
                        try:
                            profile=a.get('export_profile')
                            require(profile in PROFILES and sum(x.get('export_profile')==profile for x in candidates)==1,'Ambiguous ordinary profile')
                            one,issues=dd.expand_formats([a],[a],store.root,job=j,ordinary_only=True)
                            require(len(one)==1 and one[0] is a and all(x==role+': incomplete required image format family' for x in issues),'Ordinary member framing/bytes invalid')
                            chain=checked(a,'studio' if role=='detail' else role)
                            from primary_object_framing import load
                            with Image.open(Path(store.root)/chain['master_path']) as im:size=im.size
                            load(a['primary_object_framing'],chain,size,store.root)
                            accepted.append(a)
                        except (OSError,ValueError,KeyError,TypeError) as exc:
                            excluded.append({'asset_id':key(a)[0],'sha256':key(a)[1],'role':role,'export_profile':a.get('export_profile'),'reasons':[str(exc)]})
                    require(accepted,'No exact independently passed primary member')
                    profiles={a['export_profile'] for a in accepted}
                    ordinary_coverage[role]={'released_profiles':sorted(profiles),'missing_profiles':sorted(PROFILES-profiles),'master_sha256':primary['master_sha256'],'format_family':primary['format_family']}
                    families[role]=primary['master_sha256'];selected+=hits;files+=accepted
                    continue
                except (OSError,ValueError,KeyError,TypeError) as exc:reason=str(exc)
                for a in candidates:
                    excluded.append({'asset_id':key(a)[0],'sha256':key(a)[1],'role':role,'export_profile':a.get('export_profile'),'reasons':[reason]})
                continue
            # Ordinary expansion never invokes full perfume card coverage.
            cohort,issues=dd.expand_formats(hits,assets,store.root,job=j,ordinary_only=True)
            try:
                require(not issues and len(cohort)==7 and {a.get('export_profile') for a in cohort}==PROFILES,'Complete seven ordinary formats required')
                require(len({(a.get('master_sha256'),a.get('generation_binding')) for a in cohort})==1,'One current source required')
                for a in cohort:checked(a,'studio' if role=='detail' else role)
                families[role]=hits[0]['master_sha256'];selected+=hits;files+=cohort
                ordinary_coverage[role]={'released_profiles':sorted(PROFILES),'missing_profiles':[],'master_sha256':hits[0]['master_sha256'],'format_family':hits[0].get('format_family')}
                continue
            except (OSError,ValueError,KeyError,TypeError) as exc:reason=str(exc)
        for a in current:
            if a.get('role')==role:excluded.append({'asset_id':key(a)[0],'sha256':key(a)[1],'role':role,'export_profile':a.get('export_profile'),'reasons':[reason]})
    card_keys=set();cards=[]
    if list_cards_required(j):
        from scent_card_variants import verify_card_asset,variant_design,card_key
        card_candidates=[a for a in current if a.get('role')=='notes' and (a.get('review') or {}).get('choice')!='clear'
            and (a.get('stage')=='final' or a.get('production_candidate') or (a.get('review') or {}).get('choice')=='pick')]
        nominees=nominated_cards(current,finals)
        for a in nominees:
            if not any(a is existing for existing in card_candidates):card_candidates.append(a)
        slots={}
        for candidate in card_candidates:
            try:slots.setdefault(dd.asset_slot(candidate),[]).append(candidate)
            except (ValueError,KeyError,TypeError):pass
        ambiguous={id(a) for group in slots.values() if len(group)>1 for a in group}
        for a in card_candidates:
            if id(a) in ambiguous:
                excluded.append({'asset_id':key(a)[0],'sha256':key(a)[1],'role':'notes','export_profile':'square','reasons':['Ambiguous current card slot']})
                continue
            source=a.get('source_photo_role');role='detail' if source=='studio' else source
            if role not in families or a.get('master_sha256')!=families[role]:
                excluded.append({'asset_id':key(a)[0],'sha256':key(a)[1],'role':'notes','export_profile':'square','reasons':['Card source is not the exact currently released master']})
                continue
            if gate_members is not None and id(a) not in gate_members:raise CoverageChanged()
            try:
                evidence=verify_card_asset(store.root,a,job_id=j['id']);v=evidence['variant']
                design=variant_design(evidence['manifest'],v);require(design in DESIGNS,'Unknown card layout')
                if any(a is nominee for nominee in nominees):require(v.get('format_family')==a.get('format_family'),'Nominated card family differs from manifest')
                require(v['master_sha256']==families[role] and v['source_photo_role']==source,'Card active source differs')
                checked(a,'studio' if role=='detail' else role)
                slot=dd.asset_slot(a);k=(role,design,card_key(v))
                require(k not in card_keys and slot not in {dd.asset_slot(x) for x in files+cards},'Duplicate card slot')
                card_keys.add(k);cards.append(a)
            except (OSError,ValueError,KeyError,TypeError) as exc:
                excluded.append({'asset_id':key(a)[0],'sha256':key(a)[1],'role':'notes','export_profile':'square','reasons':[str(exc)]})
    files+=cards;selected+=cards
    ordinary_count=len(files)-len(cards)
    complete_families={r for r,c in ordinary_coverage.items() if not c['missing_profiles']}
    active={key(a) for a in files};inactive_roles=set(required)-complete_families
    # Non-photograph roles keep their existing absence/unready deferral visible.
    for role in set(required)-set(ROLES)-{'notes'}:
        rows=finals.get(role,[])
        if len(rows)==1 and (families or role in {'video','celebrity'}):
            expanded,issues=dd.expand_formats(rows,assets,store.root,job=j,video_qa_policy=cfg.get('video_qa_policy'))
            if expanded and role not in blocker_roles+hold_roles and not issues and all(clean(a) and (a.get('reuse_cleared') is True or dd.source_cleared(store,a)) for a in expanded):
                files+=expanded;selected+=rows;active.update(key(a) for a in expanded);inactive_roles.discard(role)
                continue
        for a in current:
            if a.get('role')==role:excluded.append({'asset_id':key(a)[0],'sha256':key(a)[1],'role':role,'export_profile':a.get('export_profile'),'reasons':['Current non-photograph role remains pending']})
    require(files,'No reviewed deliverable')
    excluded_keys={(x['asset_id'],x['sha256']) for x in excluded}
    allowed_holds={'fourth_closed_box','source_use','bottle_scale','palette'}
    for role,record in zip(hold_roles,hold_records or []):
        require(role in inactive_roles and role not in families and record.get('kind') in allowed_holds and record.get('asset_id') and record.get('sha256')
            and (record['asset_id'],record['sha256']) in excluded_keys,'Unkeyed/active hold')
    require(all(r=='formats' or (r in inactive_roles and r not in families) for r in blocker_roles),'Active role blocker')
    if gate_members is not None and any(id(a) not in gate_members for a in files):raise CoverageChanged()
    missing_cards=[]
    if list_cards_required(j):
        for role in ROLES:
            for design in sorted(DESIGNS):
                if not any(k[0]==role and k[1]==design for k in card_keys):missing_cards.append({'asset_id':j['id']+'-pending-'+role+'-'+design,'error':'Exact reviewed card not available for current released master','source_photo_role':'studio' if role=='detail' else role,'scent_card_design':design,'reason':'Exact reviewed card not available for current released master'})
        if not missing_cards and 'notes' not in blocker_roles+hold_roles:inactive_roles.discard('notes')
    pending_roles=[r for r in required if r in inactive_roles]
    deferred={r:['Required role remains pending; approved sibling photographs may release.'] for r in pending_roles}
    coverage={'required_photographs':5,'released_photographs':len(complete_families),'required_ordinary_files':35,'released_ordinary_files':ordinary_count,'required_cards':10 if list_cards_required(j) else 0,'released_cards':len(cards),'missing_card_slots':missing_cards}
    if any(c['missing_profiles'] for c in ordinary_coverage.values()):
        coverage.update(ordinary_member_policy_revision='primary-object-framing-r1',ordinary_role_coverage={r:ordinary_coverage.get(r,{'released_profiles':[],'missing_profiles':sorted(PROFILES)}) for r in ROLES},partially_released_photographs=len(set(families)-complete_families))
    binding={'set':sig,'policy':{k:v for k,v in p.items() if k!='jobs'}|{'job':p['jobs'][j['id']]},'active':sorted(active),'excluded':sorted(excluded,key=lambda x:(str(x['asset_id']),str(x['sha256']))),'pending_roles':pending_roles,'proofs':sorted(proofs,key=lambda x:x['path']),'holds':hold_records,'coverage':coverage}
    signature=hashlib.sha256(json.dumps(binding,sort_keys=True,separators=(',',':')).encode()).hexdigest()
    return {'assets':selected,'files':files,'signature':signature,'pending_roles':pending_roles,'deferred':deferred,'excluded':excluded,'photo_family_partial':True,'scope':SCOPE,'policy_revision':REVISION,'coverage':coverage,'missing_cards':missing_cards}

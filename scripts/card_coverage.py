"""Additive five-photo coverage without rewriting per-card provenance."""
from pathlib import Path
PIN='card_coverage_manifest'

def valid_source_variant(root,item,siblings=()):
    # One already-executed r81 source spelling; never rename its source receipt.
    import re
    value=item.get('variant')
    if isinstance(value,str) and re.fullmatch(r'[a-z0-9]+(?:-[a-z0-9]+)*',value):return True
    if value!='studio_alt' or item.get('source_photo_role')!='studio_alt':return False
    if item.get('logo_placement_spec'):
        from fixed_card_logo_verify import read_spec
        path,spec=read_spec(root,item['logo_placement_spec'])
        surround='source_receipt' in spec
        return spec.get('variant' if surround else 'notes_photo_variant')==value and spec.get('source_role' if surround else 'notes_source_photo_role')=='studio_alt'
    # A missing sibling describes the same source, not an executed new render.
    keys=('variant','source_photo_role','source_asset_id','source_path','master_sha256')
    return any(s.get('logo_placement_spec') and all(s.get(k)==item.get(k) for k in keys) and valid_source_variant(root,s) for s in siblings)


def require(ok,message):
    if not ok:raise ValueError(message)

def verify_legacy_coverage(manifest,selected):
    from scent_card_variants import card_key,variant_design,DESIGNS
    from photo_set import LEGACY_ASSET_ROLES
    entries=[*manifest['variants'],*manifest.get('missing_variants',[])]
    scents={card_key(v) for v in entries}
    require(bool(scents) and None not in scents and '' not in scents,'Legacy cards need exact scent keys')
    expected={}
    for role in LEGACY_ASSET_ROLES:
        hits=[a for a in selected if a.get('role')==role]
        require(len(hits)==1 and hits[0].get('master_sha256'),'Legacy coverage requires one exact selected source per role')
        source_role='studio' if role=='detail' else role
        for scent in scents:
            for design in DESIGNS:expected[(scent,source_role,design)]=hits[0]['master_sha256']
    actual={}
    for v in entries:
        key=(card_key(v),v['source_photo_role'],variant_design(manifest,v))
        require(key not in actual,'Duplicate legacy scent/source/layout')
        actual[key]=v['master_sha256']
    require(actual==expected,'Legacy cards must bind both layouts of every exact current selected master')


def expand(root,primary,assets,selected):
    from scent_card_variants import inside_file,sha,load_manifest,verify_card_asset,selected_photo_coverage,variant_design,DUAL_REVISION
    root=Path(root).resolve();pin=primary.get(PIN)
    require(isinstance(pin,dict) and set(pin)=={'path','sha256'},'Exact additive coverage descriptor required')
    path=inside_file(root,pin['path']);require(sha(path)==pin['sha256'],'Additive card coverage manifest changed');manifest=load_manifest(path)
    from photo_set import REVISION, FIFTH_REVISION, ASSET_ROLES, FIFTH_ASSET_ROLES, LEGACY_ASSET_ROLES, required_roles
    revision=manifest.get('photo_set_revision')
    require(manifest.get('revision')==DUAL_REVISION and revision in {REVISION,FIFTH_REVISION,'three-photos-legacy-r1'},'Additive coverage requires an explicit four- or five-photo dual-layout revision')
    roles=FIFTH_ASSET_ROLES if revision==FIFTH_REVISION else (LEGACY_ASSET_ROLES if revision=='three-photos-legacy-r1' else ASSET_ROLES)
    require(all(sum(a.get('role')==role for a in selected)==1 for role in roles),'Additive coverage requires every selected photograph role exactly once')
    import json
    queue=json.loads((root/'data/queue.json').read_text())
    jobs=[j for j in queue.get('jobs',[]) if j.get('id')==manifest['job']]
    require(len(jobs)==1,'Current additive job identity required')
    review=json.loads((root/'data/state/reviews'/f"{manifest['job']}.json").read_text())
    config=json.loads((root/'config/workflow.json').read_text())
    membership={a.get('role'):True for a in selected}
    require(required_roles(jobs[0],review,config,membership)==roles,'Additive revision differs from current required role membership')
    if revision==FIFTH_REVISION:
        fifths=[a for a in selected if a.get('role')=='studio_fifth']
        require(len(fifths)==1 and fifths[0].get('generation_binding'),'Additive coverage requires one authenticated selected fifth photograph')
    else:
        if revision==REVISION:
            fourth=next(a for a in selected if a.get('role')=='studio_alt')
            require(fourth.get('generation_binding'),'Additive coverage requires an authenticated selected fourth photograph')
        else:
            from compose_image_set import legacy_masters
            legacy=legacy_masters(config.get('image_qa_policy',{}))
            for a in selected:
                if a.get('role') not in roles:continue
                source_role='studio' if a['role']=='detail' else a['role']
                if a.get('generation_binding'):
                    import image_request
                    chain=image_request.verify_chain(a['generation_binding'],root=root,expected_master_sha256=a.get('master_sha256'))
                    require(chain['job']==manifest['job'] and chain['role']==source_role,'Three-photo source request belongs to a different job or role')
                else:
                    require((manifest['job'],a.get('master_sha256'),source_role) in legacy,'Legacy additive source is absent from current pinned registry')
            verify_legacy_coverage(manifest,selected)
    missing=selected_photo_coverage(manifest,selected,root)
    variants=manifest['variants'];ids={v['asset_id'] for v in variants};primary_id=primary['asset_id'];require(primary_id in ids,'Selected primary is absent from additive coverage')
    require(set(primary.get('companion_format_families',[]))=={v['format_family'] for v in variants if v['asset_id']!=primary_id},'Primary companions differ from additive coverage')
    require(all(a.get('asset_id') in ids for a in assets if a.get(PIN)==pin and a.get('stage')!='historical'),'Orphan asset claims additive coverage')
    output=[]
    for variant in variants:
        hits=[a for a in assets if a.get('asset_id')==variant['asset_id']];require(len(hits)==1,'Missing or ambiguous additive coverage member');candidate=hits[0]
        if variant['asset_id']==primary_id:require(candidate==primary,'Selected primary differs from authenticated asset candidate')
        require(candidate.get(PIN)==pin,'All current card members must bind exact same additive coverage')
        require(candidate.get('scent_card_design')==variant_design(manifest,variant),'Additive card design differs')
        evidence=verify_card_asset(root,candidate,job_id=manifest['job'])
        require(evidence['variant']==variant,'Additive coverage changes authenticated per-card variant')
        require(candidate.get('format_family')==variant['format_family'],'Additive card family differs')
        if variant['asset_id']!=primary_id:require(candidate.get('companion_of')==primary['format_family'],'Additive card is not a selected primary companion')
        from drive_delivery import asset_slot
        try:asset_slot(candidate)
        except (TypeError,ValueError) as exc:raise ValueError('Additive card delivery identity invalid: '+str(exc)) from exc
        output.append(candidate)
    return {'manifest':manifest,'missing':missing,'assets':output}

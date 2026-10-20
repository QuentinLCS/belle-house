"""Exact existing output proof for a next-week standalone still-story alias."""
import hashlib
import json
import math
from pathlib import Path
from PIL import Image

REVISION='independent-exact-byte-story-r1'
JOBS={'2026-10-14-morning','2026-10-12-morning','2026-10-12-midday','2026-10-18-morning','2026-10-16-evening--hermes-ambre-narguile','2026-10-17-midday','2026-10-13-midday'}
TIFFANY_PRIMARY_JOB='2026-10-13-midday'
TIFFANY_PRIMARY_SOURCE='2026-10-13-midday-hero-primary-object-r1-ordinary-story'
TIFFANY_PRIMARY_REPORT={'path':'/Users/quentin/.codex/task-evidence/belle-primary-object-20261009/qa-jewelry/tiff13-hero-primary-object-source-qa-r1.json','sha256':'29915c593b04d0045920cfb6e0494f41c7ec3616378eb7d45921242516258a17'}
TIFFANY_PRIMARY_REPORT_COPY={'path':'outputs/next-week-20261009/2026-10-13-midday/compositor-primary-object-current-r1/independent-source-qa-hero.json','sha256':TIFFANY_PRIMARY_REPORT['sha256']}
TIFFANY_PRIMARY_CHAIN={'job':TIFFANY_PRIMARY_JOB,'role':'hero','master_sha256':'6791cc114b8f762d050b385fc7d009b434496f3eb66cbecf609768501cdb461b','request_id':'img-2026-10-13-midday-hero-acad3beb3053','request_sha256':'71d7977490a98dfc0a194772a8c277cfd62ea99ec3f00443f8cd410cbb5f112c','binding_sha256':'364d59f01e2ae98435c40df8bcc14f8ee9c2203ad059cd54ddd8a3dcf8e51a8d','contract_sha256':'6dcbbf1ec67ec0ee074bd499304723774c2d45947f33d07a92d3026ff9ae7024'}
ROLES={'hero','studio','extra','studio_alt','studio_fifth'}
MARKERS={'photo_workflow_revision':'all-items-five-r1','photo_set_revision':'five-photos-r1','delivery_naming_revision':'five-photos-r1'}
STATUSES={'passed','passed_with_advisory','passed_with_advisories','passed_with_advisory_logo_contrast','passed_with_advisory_mobile_card_text_contrast'}

def require(ok, message):
    if not ok:raise ValueError('Story byte reuse: '+message)

def claimed(asset):
    return asset.get('role')=='story' and asset.get('story_byte_reuse_revision')==REVISION

def source_role(asset):
    if not claimed(asset):return None
    role=asset.get('source_photo_role')
    return role if role in ROLES else None

def pin(root, descriptor):
    require(isinstance(descriptor,dict) and set(descriptor)=={'path','sha256'},'exact proof pin missing')
    root=Path(root).resolve();path=(root/descriptor['path']).resolve()
    require(path.is_relative_to(root) and path.is_file(),'proof outside project or missing')
    require(hashlib.sha256(path.read_bytes()).hexdigest()==descriptor['sha256'],'proof bytes changed')
    return path

def document(root, descriptor):return json.loads(pin(root,descriptor).read_text())

def verify(root,job,asset,chain,context):
    from primary_object_framing import active, reject_unsupported
    primary=job.get('id')==TIFFANY_PRIMARY_JOB
    if primary:
        require(active(asset) and asset.get('primary_object_framing')==TIFFANY_PRIMARY_REPORT,'Tiffany exact primary policy report required')
        require(all(chain.get(k)==v for k,v in TIFFANY_PRIMARY_CHAIN.items()),'Tiffany approved primary source lineage differs')
    else:reject_unsupported(asset,'story_byte_reuse')
    root=Path(root).resolve()
    require(claimed(asset),'not an opted-in dedicated byte alias')
    require(job.get('id') in JOBS,'job outside exact story proof enrollment')
    require('2026-10-12'<=job.get('date','')<='2026-10-18','date outside enrolled run')
    require(all(record.get(k)==v for record in (job,asset,chain['contract']) for k,v in MARKERS.items()),'five-photo enrollment missing')
    role=source_role(asset);qa=asset.get('qa') or {};reuse=qa.get('byte_reuse_evidence') or {}
    source_id=asset.get('byte_reuse_source_asset')
    require(role in ROLES and chain['role']==role and chain['job']==job['id'],'source role/job differs from authenticated request')
    require(isinstance(source_id,str) and source_id!=asset.get('asset_id') and reuse.get('source_asset_id')==source_id and reuse.get('source_photo_role')==role,'source alias identity missing')
    if primary:
        require(role=='hero' and source_id==TIFFANY_PRIMARY_SOURCE,'Tiffany primary source asset differs')
        require((asset.get('file') or {}).get('sha256')=='3c58870a451bb7581fbdfc151dc321ae68e9ea16d88178658109aafef01fd666','Tiffany approved Story bytes differ')
        require(qa.get('source_qa')==TIFFANY_PRIMARY_REPORT_COPY,'Tiffany primary source QA pin differs')
    require(asset.get('export_profile')=='story' and asset.get('required_export_profiles')==['story'],'not a standalone story crop')
    require(qa.get('context')==context,'current review context missing')
    descriptor=document(root,asset.get('independent_upfront_qa'))
    registered=[r for r in descriptor['assets'] if r.get('id')==asset.get('asset_id')]
    require(len(registered)==1,'pinned alias QA row missing')
    rq=registered[0]['qa']
    require(all(rq.get(k)==qa.get(k) for k in ('sha256','reviewer','checked_at','checks','critical_findings','upfront_output_qa','frozen_preview','source_qa','preview_index')),'pinned alias QA differs')
    if job['id']=='2026-10-17-midday':
        require(role=='studio_alt' and source_id=='2026-10-17-midday-studio_alt-master-r3-ordinary-r1-story','Tiffany exact source role/asset differs')
        require(reuse['original_visual_qa_patch']=={'path':'outputs/next-week-20261009/2026-10-17-midday/root-registration-studio_alt-master-r3-ordinary-r1/canonical-full-per-asset-qa-patch-r1.json','sha256':'ca63c1ac6ced4c264d5778158b058ff22aa7909725528611698034ee3232c164'},'Tiffany original independent QA differs')
        require(qa['source_qa']['sha256']=='72ca33123f0be518bb092820179e866b7bb6061f6cbf1c92881fb68eb4cb0e3c' and qa['upfront_output_qa']['sha256']=='343871e0899a9b507259883f5beb10504d84d50052af2e4dc5b5199e6cbefdf7','Tiffany original source/output QA differs')
    if job['id']=='2026-10-14-morning':
        require(role=='studio_fifth' and source_id=='2026-10-14-morning-studio_fifth-master-r3-final-ordinary-r1-story','Dancing exact source role/asset differs')
        require(reuse.get('original_visual_qa_patch')=={'path':'outputs/next-week-20261009/2026-10-14-morning/root-registration-studio_fifth-master-r3-final-r1/independent-full-per-asset-qa-patch-r1.json','sha256':'8048791aeab66c3a990646262380dc62de5b0ca1ac72ef5e3de85607817a79ad'},'Dancing original independent QA differs')
        require(qa.get('upfront_output_qa')=={'path':'outputs/next-week-20261009/2026-10-14-morning/compositor-studio_fifth-master-r3/independent-upfront-nine-output-qa-r1.json','sha256':'ad9631f8f22441fc0b8a44665334e728a7ba5dee84d2d4eb4b8524b7fbb7b4d9'},'Dancing original output QA differs')
        require(qa['source_qa']['sha256']=='49ff30c82b42175199f5e15874eaa59b3ae520f2997c4aafa352c15018325c90','Dancing original source QA differs')
        require(asset.get('master_sha256')=='f3d2a088f8a168c90a74c47aad54aa11e2165a191e3f9ee4a344a11e0256a26b' and chain['request_id']=='img-2026-10-14-morning-studio_fifth-c9e9dc5e62ca','Dancing approved source differs')
        require(chain['binding_sha256']=='10a7f4877389101f18146ebf58f4069d870a3bd63c6bea3aebe238f35400318b' and chain['request_sha256']=='2460cfffbc018bc78a5677ff3ca5e5fca51e5f5a9f4e8e1a9625e3b36b23928f','Dancing request/binding differs')
    original=document(root,reuse['original_visual_qa_patch'])
    hits=[r for r in original['assets'] if r.get('id')==source_id]
    require(len(hits)==1,'original independently reviewed source row missing')
    oq=hits[0]['qa'];sha=(asset.get('file') or {}).get('sha256');master=asset.get('master_sha256')
    require(qa.get('sha256')==oq.get('sha256')==sha and master==chain['master_sha256'],'exact native/master bytes differ')
    for record in (qa,oq):
        observed=record.get('observed') or {}
        require(record.get('image_qa_revision')=='image-observed-qa-r1' and record.get('critical_findings')==[] and record.get('reviewer') and record.get('checked_at'),'independent critical QA missing')
        require(all((record.get('checks') or {}).get(k) is True for k in ('native_visual_inspection','actual_360_visual_inspection','label_fidelity','full_frame_crop','factual_content_complete')),'actual independent native/mobile or complete-item check missing')
        require(observed.get('master_sha256')==master and observed.get('request_id')==chain['request_id'] and observed.get('scene_contract_sha256')==chain['contract_sha256'],'QA provenance differs')
    require(qa['reviewer']==oq['reviewer'] and qa['checked_at']==oq['checked_at'],'original reviewer/time changed')
    for key in ('upfront_output_qa','frozen_preview','preview_index','source_qa'):
        require(qa.get(key)==oq.get(key),'original '+key+' pin changed')
        pin(root,qa[key])
    report=document(root,qa['upfront_output_qa'])
    require(report.get('schema')=='independent-upfront-derivative-qa-r1' and report.get('job')==job['id'] and (role in report.get('roles',[]) if primary else report.get('role')==role),'unsupported original output report')
    rows=[r for r in report['assets'] if r.get('asset_id')==source_id]
    require(len(rows)==1,'original exact output row missing');row=rows[0]
    require(row.get('qa_status') in STATUSES and isinstance(row.get('observations'),str) and len(row['observations'].strip())>=25,'original output lacks critical visual pass')
    if primary:require(row.get('critical_findings')==[],'Tiffany exact Story retains critical findings')
    import delivered_bytes
    native_path=(Path(root)/row['native']['path']).resolve()
    delivered_bytes.verified(root,native_path,row['native']['sha256'])  # local, or a removed delivered copy's Drive bytes
    require(row['native']['sha256']==sha and Path(root/Path(asset['path'])).resolve()==native_path,'native output differs')
    mobile=pin(root,row['mobile'])
    with Image.open(mobile) as im:require(im.width==360,'actual 360 preview missing')
    frozen=document(root,qa['frozen_preview'])
    if primary:
        require(frozen.get('preview_index')==qa['preview_index'] and frozen.get('recipe')==qa.get('recipe')==oq.get('recipe'),'Tiffany primary combined frozen proof differs')
        recipe=document(root,qa['recipe'])
        require(recipe.get('fragment_pins')==frozen.get('fragment_pins'),'Tiffany primary frozen recipe fragments differ')
        artifacts=[frozen['preview_index']]
        for fragment in frozen['fragment_pins']:
            fragment_document=document(root,fragment)
            if Path(fragment['path']).name=='frozen-preview.json':artifacts+=fragment_document['artifacts']
    else:artifacts=frozen['artifacts']
    if job['id']=='2026-10-14-morning':
        require(frozen.get('preview_index')==qa['preview_index'] and frozen.get('recipe')==qa.get('recipe')==oq.get('recipe'),'Dancing combined frozen proof differs')
        recipe=document(root,qa['recipe'])
        artifacts=artifacts+[frozen['preview_index']]
        for fragment in recipe['fragment_freezes']:artifacts+=document(root,fragment)['artifacts']
    for descriptor in (row['native'],row['mobile'],qa['preview_index']):require(descriptor in artifacts,'reviewed file absent from frozen preview')
    manifest=Path(asset['export_manifest']);manifest_path=(Path(root)/manifest).resolve()
    require(manifest_path.is_relative_to(root) and manifest_path.is_file(),'export manifest outside project or missing')
    manifest_pin={'path':str(manifest),'sha256':hashlib.sha256(manifest_path.read_bytes()).hexdigest()}
    require(manifest_pin in artifacts,'export manifest absent from frozen preview')
    entries=json.loads(manifest_path.read_text())['exports'];entries=[e for e in entries if e.get('output_sha256')==sha]
    require(len(entries)==1,'ambiguous export bytes');entry=entries[0]
    require(entry.get('profile')=='story' and entry.get('source_sha256')==master,'export source/profile differs')
    source=(Path(root)/entry['source']).resolve()
    require(source.is_relative_to(Path(root).resolve()) and hashlib.sha256(source.read_bytes()).hexdigest()==master,'actual source bytes differ')
    size=entry['source_info']['size'];sw,sh=size
    if primary:
        from primary_object_framing import load, crop_observations
        source_qa=load(TIFFANY_PRIMARY_REPORT,chain,size,root)
        require(source_qa.get('source_geometry_pass') is True and source_qa.get('source_quality_pass') is True,'Tiffany primary source approval missing')
        box=source_qa['primary_contact_box']
        require(source_qa['ordinary']['story']['status']=='fits' and source_qa['ordinary']['story']['geometry']==entry['geometry'],'Tiffany reviewed primary Story geometry differs')
        spec=entry.get('primary_object_framing_spec') or {}
        require(spec.get('report')==TIFFANY_PRIMARY_REPORT and spec.get('generation_binding',{}).get('sha256')==chain['binding_sha256'],'Tiffany typed export proof differs')
        observations=crop_observations(source_qa,entry['geometry']['crop_box_pixels'],'story')
        require(entry['geometry'].get('primary_object_framing',{}).get('secondary_observations')==observations,'Tiffany accepted secondary crop observations differ')
        for key in ('status','advisory_rework','known_defects','check_scope','delivery_approval','observed'):
            require(qa.get(key)==oq.get(key)==rq.get(key),'Tiffany primary original QA/advisory fields changed')
    else:source_qa=document(root,qa['source_qa'])
    require(source_qa.get('job')==job['id'] and source_qa.get('role')==role and source_qa.get('master_sha256')==master,'source QA differs')
    if primary:pass
    elif job['id']=='2026-10-17-midday':
        require(master=='16bfcd93c4f8fb87a6a8a3e6d65de8bf2757040157c378d0d86d409d683a14a5' and chain['request_id']=='img-2026-10-17-midday-studio_alt-672560962720','Tiffany approved source differs')
        require(qa.get('status')==oq.get('status')==row.get('overall_quality_status')==report.get('verdict')=='usable_needs_rework','Tiffany advisory overall verdict changed')
        for key in ('advisory_rework','check_scope','delivery_approval','observed'):
            require(qa.get(key)==oq.get(key)==rq.get(key),'Tiffany original advisory fields changed')
        require(bool(oq.get('advisory_rework')) and qa.get('delivery_approval') is False,'Tiffany original rework advisories missing')
        verdict='source_geometry_pass_identity_pass_with_reference_advisory'
        require(source_qa.get('status')==source_qa.get('source_verdict')==verdict and source_qa.get('source_geometry_pass') is True and source_qa.get('independent_review') is True,'Tiffany independent source geometry missing')
        inspection=source_qa.get('inspection') or {}
        require(inspection.get('native_master_opened') is True and inspection.get('three_authentic_originals_opened') is True,'Tiffany authentic native inspection missing')
        require(source_qa.get('binding_sha256')==chain['binding_sha256'] and source_qa.get('request_sha256')==chain['request_sha256'],'Tiffany source request/binding differs')
        verification=source_qa['row']['verification']
        require(verification.get('request_id')==chain['request_id'] and verification.get('contract_sha256')==chain['contract_sha256'],'Tiffany source contract differs')
        measurement=source_qa['measurement'];scale=oq['observed']['bottle_scale'];box=source_qa['protected_box'];union=measurement['whole_product_union']
        require(source_qa['native_size']==measurement['source_size']==scale['source_size']==size and scale['master_sha256']==master and scale['export_manifest_sha256']==manifest_pin['sha256'],'Tiffany independent size/export evidence differs')
        require(box==measurement['protected_box']==scale['source_protected_box_pixels'] and union==source_qa['subject_box']==scale['source_box_pixels'],'Tiffany complete bracelet/contact bounds differ')
        require(box[0]<=union[0]<union[2]<=box[2] and box[1]<=union[1]<union[3]<=box[3],'Tiffany protected contact omits product')
        require(source_qa['ordinary']['story']['status']=='fits' and source_qa['ordinary']['story']['geometry']['crop_box_pixels']==entry['geometry']['crop_box_pixels'],'Tiffany approved story crop differs')
    elif job['id']=='2026-10-14-morning':
        require(source_qa.get('status')==source_qa.get('source_verdict')=='source_pass_actual_required_format_fit' and source_qa.get('source_geometry_pass') is True and source_qa.get('independent_review') is True,'Dancing independent source geometry missing')
        inspection=source_qa.get('inspection') or {}
        require(all(inspection.get(k) is True for k in ('native_master_opened','authentic_clean_official_opened','actual_creative_original_opened','actual_guide_opened')),'Dancing authentic native inspection missing')
        require(source_qa.get('binding_sha256')==chain['binding_sha256'] and source_qa.get('request_sha256')==chain['request_sha256'],'Dancing source request/binding differs')
        verification=source_qa['row']['verification']
        require(verification.get('request_id')==chain['request_id'] and verification.get('contract_sha256')==chain['contract_sha256'],'Dancing source contract differs')
        measurement=source_qa['measurement'];box=source_qa['protected_box'];union=source_qa['subject_box']
        require(source_qa['native_size']==measurement['source_size']==size and box==measurement['protected_box'] and union==measurement['whole_product_union']==measurement['subject_box'],'Dancing complete item/contact measurement differs')
        require(box[0]<=union[0]<union[2]<=box[2] and box[1]<=union[1]<union[3]<=box[3],'Dancing protected contact omits product')
        require(source_qa['ordinary']['story']['status']=='fits' and source_qa['ordinary']['story']['geometry']['crop_box_pixels']==entry['geometry']['crop_box_pixels'],'Dancing approved story crop differs')
        require(qa.get('status')==oq.get('status')==row.get('overall_quality_status')==report.get('verdict')=='usable_needs_rework' and qa.get('delivery_approval') is False,'Dancing original advisory verdict changed')
        for key in ('status','advisory_rework','known_defects','check_scope','delivery_approval','observed'):
            require(qa.get(key)==oq.get(key)==rq.get(key),'Dancing original QA/advisory fields changed')
    elif source_qa.get('schema')=='independent-native-source-qa-r1':
        require(source_qa.get('native_inspected') is True and source_qa.get('authentic_identity')=='passed' and source_qa.get('whole_item')=='passed' and source_qa.get('physical_contact')=='passed','native whole-item/contact not passed')
        box=source_qa['protected_box_pixels']
    elif job['id']=='2026-10-16-evening--hermes-ambre-narguile':
        require(source_qa.get('native_size')==size and source_qa.get('source_verdict')=='usable_pending_upfront_derivative_review','Hermes source geometry missing')
        require(source_qa['binding']['sha256']==chain['binding_sha256'] and source_qa['request']['sha256']==chain['request_sha256'],'Hermes source request/binding differs')
        pin(root,source_qa['binding']);pin(root,source_qa['request'])
        box=source_qa['protected_box']
        require((oq['observed'].get('bottle_scale') or {}).get('complete_union_box_pixels')==box,'Hermes independently observed union differs')
    else:
        require(source_qa.get('status')=='passed' and 'measurement' in source_qa and 'adapter_from' in source_qa,'unsupported source QA')
        prior=document(root,source_qa['adapter_from']);box=source_qa['measurement']['complete_union_box_pixels']
        if job['id']=='2026-10-18-morning':
            require(prior.get('job')==job['id'] and prior.get('role')==role and prior.get('master_sha256')==master and prior.get('native_size')==size and prior.get('protected_box')==box and (prior.get('ordinary') or {}).get('story',{}).get('status')=='fits','Anise source adapter union differs')
        else:
            require(prior.get('source_sha256')==master and prior.get('conservative_checked_union')==box,'source adapter union differs')
    require(len(box)==4 and all(isinstance(v,(int,float)) and not isinstance(v,bool) and math.isfinite(v) for v in box),'invalid protected bounds')
    require(0<=box[0]<box[2]<=sw and 0<=box[1]<box[3]<=sh,'invalid complete-item union')
    from export_media import require_full_frame
    geometry=entry['geometry'];require_full_frame(geometry,size,media_kind='image')
    x,y,r,b=geometry['crop_box_pixels']
    require(x<=box[0] and y<=box[1] and box[2]<=r and box[3]<=b,'complete item/contact clipped')
    if primary:
        return {'source_asset_id':source_id,'source_photo_role':role,'protected_box_pixels':box,'complete_group_box_pixels':source_qa['complete_group_box'],'geometry':geometry,'secondary_crop_observations':observations,'overall_quality_status':qa.get('status'),'advisory_rework':qa.get('advisory_rework'),'known_defects':qa.get('known_defects'),'basis':'Original independent exact-byte native/360 output QA and pinned primary/contact protection; only exact independently accepted peripheral chain crop, no new visual attestation'}
    if job['id'] in {'2026-10-17-midday','2026-10-14-morning'}:
        return {'source_asset_id':source_id,'source_photo_role':role,'protected_box_pixels':box,'geometry':geometry,'overall_quality_status':'usable_needs_rework','advisory_rework':qa['advisory_rework'],'basis':'Original independent exact-byte critical output checks; source/creative advisories retained, no new visual attestation'}
    return {'source_asset_id':source_id,'source_photo_role':role,'protected_box_pixels':box,'geometry':geometry,'basis':'Original independent exact-byte native/360 output approval; no new visual attestation'}

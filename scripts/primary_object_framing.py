"""Opt-in primary protection; full-group measurements remain separate and immutable."""
import hashlib,json,math
from datetime import datetime
from pathlib import Path

REVISION='primary-object-framing-r1'
GUIDE_REVISION='full-product-framing-r8-primary-object'
COMPILER='image-prompt-compiler-primary-object-framing-r1'
TAILS={'strap_tail','chain_tail','lace_tail','attached_tail'}

def require(ok,message):
    if not ok:raise ValueError('Primary-object framing: '+message)

def contains(outer,inner):return len(outer)==len(inner)==4 and outer[0]<=inner[0]<inner[2]<=outer[2] and outer[1]<=inner[1]<inner[3]<=outer[3]
def union(a,b):return [min(a[0],b[0]),min(a[1],b[1]),max(a[2],b[2]),max(a[3],b[3])]
def normalized(box,size):return [v/size[i%2] for i,v in enumerate(box)]
def edge_loss(crop,box):return dict(zip(('left','top','right','bottom'),(max(0,crop[0]-box[0]),max(0,crop[1]-box[1]),max(0,box[2]-crop[2]),max(0,box[3]-crop[3]))))
def active(record):return record.get('framing_policy_revision')==REVISION or record.get('framing_revision')==REVISION or bool(record.get('primary_object_framing'))
def reject_unsupported(record,builder):
    require(not active(record),builder+' does not yet carry the primary-object report; use the scoped policy renderer')

def validate_report(q,chain,size):
    from card_availability import validate_bounds
    require(q.get('framing_revision',q.get('framing_policy_revision'))==REVISION,'unsupported report revision')
    require(q.get('independent_review') is True and isinstance(q.get('reviewer'),str) and q['reviewer'].strip(),'independent source review required')
    require(q.get('primary_identity_intact') is True and q.get('all_attached_parts_accounted_for') is True,'primary identity and attached-part accounting required')
    try:require(bool(datetime.fromisoformat(q['checked_at']).tzinfo),'timezone required')
    except (KeyError,TypeError,ValueError):raise ValueError('Primary-object framing: dated independent review required')
    row=q.get('row') or {};verification=row.get('verification') or {}
    require(q.get('job',row.get('job'))==chain['job'] and q.get('role',row.get('role'))==chain['role'],'job or role differs')
    expected={'master_sha256':q.get('master_sha256',(q.get('master') or {}).get('sha256')),'request_sha256':q.get('request_sha256',(q.get('request') or {}).get('sha256')),'contract_sha256':q.get('contract_sha256',verification.get('contract_sha256',(q.get('scene_contract') or {}).get('sha256'))),'binding_sha256':q.get('binding_sha256'),'request_id':q.get('request_id',verification.get('request_id'))}
    require(all(expected[k]==chain[k] for k in expected),'immutable generation differs')
    require(q.get('native_size',q.get('source_size'))==list(size),'native source size differs')
    for key in ('primary_box','primary_contact_box','complete_group_box','complete_group_contact_box'):validate_bounds(q.get(key),size,key)
    require(contains(q['primary_contact_box'],q['primary_box']) and contains(q['complete_group_box'],q['primary_box']) and contains(q['complete_group_contact_box'],union(q['complete_group_box'],q['primary_contact_box'])),'primary/contact/full-group bounds inconsistent')
    require(isinstance(q.get('primary_definition'),str) and len(q['primary_definition'].strip())>=40,'actual primary definition required')
    from product_types import product_type
    kind=product_type(chain['contract']);q={**q,'product_type':kind}
    objects=q.get('secondary_objects')
    require(isinstance(objects,list),'secondary object accounting required')
    names=set()
    for obj in objects:
        name=obj.get('name',obj.get('kind'));require(isinstance(name,str) and name and name not in names,'unique secondary names required');names.add(name)
        validate_bounds(obj.get('box'),size,'secondary '+name)
        if obj.get('kind')!='decoration':require(contains(q['complete_group_contact_box'],obj['box']),'attached secondary or packaging outside original full group/contact')
        if obj.get('kind') in TAILS:
            require(not any(word in name.lower().replace('-',' ').split() for word in ('body','hardware','handle','handles')),'main body/hardware/handles cannot be tail permission')
            require(kind in ('handbag','jewelry'),'only actual attached secondary parts may use tail permission')
            cfg=(chain['contract'].get('jewelry_identity') or {}).get('jewelry_configuration') or {}
            require(kind!='jewelry' or cfg.get('kind') in ('necklace','pendant'),'bracelet chain/body cannot be secondary')
            require(obj.get('may_clip') is True and isinstance(obj.get('reason'),str) and len(obj['reason'].strip())>=25,'explicit minor secondary-tail classification required')
        elif obj.get('kind')=='required_closed_box':
            require(kind=='perfume' and chain['contract'].get('packaging_visible') is True and str(obj.get('identity_verdict','')).startswith('pass'),'authentic closed source packaging observation required')
        else:require(obj.get('kind')=='decoration','unknown secondary product component')
    if kind=='perfume' and chain['contract'].get('packaging_visible') is True:
        require(any(o.get('kind')=='required_closed_box' for o in objects),'required authentic closed box must be accounted for in source')
    return q

def load(descriptor,chain,size,root):
    root=Path(root).resolve();require(isinstance(descriptor,dict) and set(descriptor)=={'path','sha256'},'exact report descriptor required')
    raw=Path(descriptor['path']);p=(root/raw).resolve();evidence=(Path.home()/'.codex/task-evidence').resolve()
    require(not (root/raw).is_symlink() and p.is_file() and (p.is_relative_to(root) or p.is_relative_to(evidence)),'report missing/outside retained evidence')
    require(hashlib.sha256(p.read_bytes()).hexdigest()==descriptor['sha256'],'report bytes changed')
    q=validate_report(json.loads(p.read_text()),chain,size)
    prior=q.get('supersedes_report')
    if prior:
        old=(root/prior['path']).resolve();require(old!=p and old.is_file() and hashlib.sha256(old.read_bytes()).hexdigest()==prior['sha256'],'superseded report changed')
    return q

def crop_observations(q,crop,profile=None):
    require(contains(crop,q['primary_box']) and contains(crop,q['primary_contact_box']),'crop clips primary object or its necessary contact')
    observations=[]
    for obj in q['secondary_objects']:
        name=obj.get('name',obj['kind']);loss=edge_loss(crop,obj['box']);clipped=any(loss.values())
        if clipped and obj['kind'] in TAILS:
            reviews=q.get('secondary_edge_crop_reviews',[])
            matches=[v for v in reviews if v.get('profile')==profile and v.get('crop_box_pixels')==list(crop) and v.get('name')==name]
            require(len(matches)==1 and matches[0].get('verdict')=='minor_coherent' and matches[0].get('clipped_edges_pixels')==loss and len(str(matches[0].get('basis','')).strip())>=25,'secondary attached edge crop not independently accepted for this exact crop')
        observations.append({'name':name,'kind':obj['kind'],'source_box_pixels':obj['box'],'clipped_edges_pixels':loss,'secondary_loss_observation_only':obj['kind'] not in TAILS})
    return observations

def ordinary_crop(size,target,q,focal=(.5,.5),profile=None):
    from export_media import geometry
    group=q['complete_group_box'];center=(group[0]+group[2])/2/size[0]
    # Prefer the original group center, shifting the genuine crop minimally only
    # when asymmetric secondary geometry would otherwise cut the primary.
    probe=[max(0,center-.0001),.4999,min(1,center+.0001),.5001]
    g=geometry(size,target,probe,(center,focal[1]),'crop')
    x,y,r,b=g['crop_box_pixels'];cw,ch=r-x,b-y;contact=q['primary_contact_box']
    lo_x=max(0,math.ceil((contact[2]-cw)/2)*2);hi_x=min(size[0]-cw,math.floor(contact[0]/2)*2)
    lo_y=max(0,math.ceil((contact[3]-ch)/2)*2);hi_y=min(size[1]-ch,math.floor(contact[1]/2)*2)
    require(lo_x<=hi_x and lo_y<=hi_y,'primary/contact cannot fit actual output aspect')
    x=min(max(x,lo_x),hi_x);y=min(max(y,lo_y),hi_y)
    g['crop_box_pixels']=[x,y,x+cw,y+ch]
    observations=crop_observations(q,g['crop_box_pixels'],profile)
    g['subject_centering']={'source_box_pixels':q['primary_box'],'contact_box_pixels':q['primary_contact_box'],'centering_box_pixels':group,'centering_mode':'primary_object_group_focal','horizontal_target':.5,'tolerance':.01}
    g['primary_object_framing']={'revision':REVISION,'primary_box_pixels':q['primary_box'],'primary_contact_box_pixels':q['primary_contact_box'],'complete_group_box_pixels':group,'complete_group_contact_box_pixels':q['complete_group_contact_box'],'secondary_observations':observations,'profile':profile}
    g['primary_object_framing']['group_focal_shift_pixels']=[x+cw/2-(group[0]+group[2])/2,y+ch/2-focal[1]*size[1]]
    return g

def card_crop(size,q,design):
    from card_crop_planner import choose
    crop=(q.get('cards_primary_candidates',{}).get(design) or {}).get('candidate_crop')
    if crop is None:crop=choose(size,q['primary_box'],q['primary_contact_box'],design)
    validate_card_crop(size,q,crop,design)
    return crop

def validate_card_crop(size,q,crop,design):
    from card_availability import validate_bounds
    from scent_card_geometry import side_geometry,surround_zones
    validate_bounds(crop,size,'card crop');side=crop[2]-crop[0]
    require(all(type(v) is int for v in crop) and side==crop[3]-crop[1],'genuine integer square required')
    observations=crop_observations(q,crop,design)
    local=[v-crop[i%2] for i,v in enumerate(q['primary_contact_box'])]
    if design=='square-blur-r1':side_geometry(side,local)
    elif design=='square-surround-r1':
        surround_zones(side,local);require(abs((q['primary_box'][0]+q['primary_box'][2])/2-crop[0]-side/2)<=side*.01,'primary must be centered in surround fixed layout')
    else:raise ValueError('Primary-object framing: unknown fixed card design')
    return observations

def validate_card_source(spec,size,source_hash,root,design):
    from image_request import verify_chain
    binding=spec.get('original_binding') or {};root=Path(root).resolve();p=(root/binding.get('path','')).resolve()
    require(p.is_file() and hashlib.sha256(p.read_bytes()).hexdigest()==binding.get('sha256'),'exact original generation binding required')
    chain=verify_chain(p,root=root,expected_master_sha256=source_hash)
    import identity_gate  # AGENTS r140: cards of a print-marked master come only from the gated first-try exporter
    identity_gate.refuse_ungated_route(chain.get('contract') or {},'the standalone primary-object card builders')
    q=load(spec['primary_object_framing'],chain,size,root);source=spec['source']
    require(spec.get('job')==chain['job'] and spec.get('source_role')==chain['role'],'card scope differs')
    require(source.get('subject_box')==q['primary_box'] and source.get('protected_box')==q['primary_contact_box'] and source.get('complete_group_box')==q['complete_group_box'] and source.get('complete_group_contact_box')==q['complete_group_contact_box'],'typed card primary and original-group measurements differ')
    require(spec.get('allow_advisory_card_geometry') is False,'primary framing uses strict fixed card geometry')
    q['secondary_crop_observations']=validate_card_crop(size,q,source['crop'],design)
    return q

"""Exact replay verification for explicitly opted-in r81 card outputs only."""
import copy,json
from pathlib import Path
from PIL import Image
PIN='logo_placement_spec'
REVISION='six-fixed-slots-r1'

def pixel_proof_context(root,asset,record,variant,design,job_id,spec):
    """Only replay inputs: decorated QA and delivery decisions stay live outside memo."""
    file=asset.get('file') or {}
    output=file.get('path',asset.get('path'))
    variant_keys=(PIN,'variant','source_asset_id','source_photo_role','source_path',
                  'master_sha256','notes_spec','notes_spec_sha256',
                  'source_receipt','source_receipt_sha256','extension_receipt','extension_receipt_sha256')
    return {'root':str(root),'design':design,'job':job_id,
            'asset':{PIN:asset.get(PIN),'path':str((Path(root)/output).resolve()),
                     'sha256':file.get('sha256',asset.get('sha256'))},
            'record':record,'variant':{k:variant[k] for k in variant_keys if k in variant},'spec':spec}

def require(ok,message):
    if not ok:raise ValueError(message)

def read_spec(root,pin):
    from scent_card_variants import inside_file,sha
    require(isinstance(pin,dict) and set(pin)=={'path','sha256'},'R81 needs exact render-spec pin')
    path=inside_file(root,pin['path']);require(sha(path)==pin['sha256'],'R81 render specification changed')
    spec=json.loads(path.read_text());require(spec.get('logo_placement_revision')==REVISION,'R81 render specification is not explicitly opted in')
    return path,spec

def notes_identity(root,variant):
    from scent_card_variants import inside_file,sha
    if PIN not in variant:return variant['notes_spec']
    path,spec=read_spec(root,variant[PIN]);notes=inside_file(root,variant['notes_spec'])
    require(sha(notes)==variant['notes_spec_sha256'],'R81 paired notes bytes changed')
    require((path.parent/spec['notes_spec']).resolve()==notes,'R81 spec notes identity differs')
    return ('r81-exact-notes-bytes',variant['notes_spec_sha256'])

def verify(root,asset,record,variant,design,job_id):
    import compose_image_set as c
    from scent_card_variants import inside_file,sha
    from fixed_logo_slots import ANCHORS
    from scent_card_logo_capture import capture
    require(root==Path(c.ROOT).resolve(),'R81 replay needs the actual renderer project root')
    require(asset.get(PIN)==variant.get(PIN),'R81 asset and variant spec pins differ')
    sp,s=read_spec(root,variant.get(PIN));base=sp.parent
    require(s.get('job')==job_id,'R81 render spec job differs')
    surround=design=='square-surround-r1'
    require(('source_receipt' in s) if surround else s.get('scent_card_layout_version')==design,'R81 render spec layout differs')
    fields=[('variant' if surround else 'notes_photo_variant','variant'),('source_asset_id' if surround else 'notes_source_asset_id','source_asset_id'),('source_role' if surround else 'notes_source_photo_role','source_photo_role')]
    for sk,vk in fields:require(s.get(sk)==variant[vk],'R81 spec identity differs: '+sk)
    source=s['source']['path'] if surround else s['notes_source'];source_sha=s['source']['sha256'] if surround else s['notes_source_sha256']
    require((base/source).resolve()==inside_file(root,variant['source_path']) and source_sha==variant['master_sha256'],'R81 spec master differs')
    notes=inside_file(root,variant['notes_spec']);require((base/s['notes_spec']).resolve()==notes and sha(notes)==variant['notes_spec_sha256'],'R81 spec note bytes differ')
    rk='source_receipt' if surround else 'extension_receipt';sk=rk if surround else 'notes_extension_receipt'
    require((base/s[sk]).resolve()==inside_file(root,variant[rk]) and sha(base/s[sk])==variant[rk+'_sha256'],'R81 spec derivation differs')
    logo=(base/s['logo']).resolve();require(logo.is_relative_to(root) and sha(logo)==record['logo_sha256'],'R81 authentic logo source changed')
    placement=record.get('logo_placement',{});require(record.get('design_revision')=='r81-six-fixed-slots' and placement.get('card_logo_revision')==REVISION,'R81 receipt revision differs')
    anchor=placement.get('anchor');require(anchor in ANCHORS,'R81 logo is not a fixed slot')
    bounds=record.get('logo_bounds') if surround else record.get('belle_house_bounds');require(bounds==placement.get('visible_bounds'),'R81 visible logo bounds differ')
    if surround:require(record.get('logo_anchor')==anchor and record.get('spec_sha256')==sha(sp),'R81 surround spec/anchor differs')
    require(placement.get('edge_padding_ratio')==.065,'R81 must retain current 6.5% safe inset')
    from scent_card_variants import delivered_file
    expected_output=(asset.get('file') or {}).get('sha256',asset.get('sha256'))
    path,content=delivered_file(root,(asset.get('file') or {}).get('path',asset.get('path')),expected_output)
    require(sha(content)==expected_output==record['sha256'],'R81 output bytes changed')
    require(Path(record['path']).resolve()==path,'R81 output path differs from layout receipt')
    from scene_proof_cache import verified_replay, _dependencies, fresh_sha
    def dependencies():
        if s.get('scent_card_ink_overrides') or s.get('scent_card_ink_binding'):
            raise ValueError('Ink-bound external dependency schema requires strict native replay')
        hashes=_dependencies((base/s[sk]).resolve(),(base/source).resolve())
        files=[sp,notes,logo,content]
        n=json.loads(notes.read_text())
        for layer in n['layers']:
            for note in layer['notes']:
                files.append(root/note['png'])
        # Hash the complete local renderer/helper implementation and config family.
        # This also notices newly added helpers; no stat or mtime shortcut is used.
        files.extend(sorted((root/'scripts').glob('*.py')))
        files.extend(sorted((root/'config').glob('*.json')))
        files.extend([c.DISPLAY_FONT_ROOT/c.DISPLAY_FONT['path'],c.FONT/'Arial.ttf',c.FONT/'Arial Bold.ttf'])
        for item in files:
            resolved=Path(item).resolve();hashes[str(resolved)]=fresh_sha(resolved)
        return hashes
    def native_replay():
        sink=[]
        with capture(bounds,sink):
            if surround:
                from scent_card_surround import render
                replay=render(sp,preflight=True)
            else:
                n=json.loads(notes.read_text())
                replay=c.scent_card((base/source).resolve(),logo,n['layers'],c.ALL_PROFILES['square']['size'],None,s.get('identity_name',n['title']),s.get('identity_label',s['subtitle']),n.get('palette'),s.get('notes_subject_box'),n.get('descriptions'),design,(base/s[sk]).resolve(),s.get('edge_padding_ratio'),s.get('scent_card_ink_overrides'),s.get('scent_card_ink_binding'),s.get('scent_card_layout_template'),s.get('logo_placement_revision'),s.get('allow_advisory_card_geometry',False))
        actual=Image.open(content).convert('RGB');matches=[x for x in sink if x['original'].convert('RGB').tobytes()==actual.tobytes()]
        require(len(matches)==1,'R81 source replay does not exactly reconstruct the actual output')
        claimed=copy.deepcopy(placement);claimed.pop('review_artifact',None);observed=copy.deepcopy(replay['logo_placement']);observed.pop('review_artifact',None)
        require(claimed==observed,'R81 fixed-slot/content/contrast receipt differs from actual renderer replay')
        return {'exact_replay':True,'anchor':anchor,'screen_status':placement['status']}
    return verified_replay(pixel_proof_context(root,asset,record,variant,design,job_id,s),dependencies,native_replay)

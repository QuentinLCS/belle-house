"""Exact, source-replayed logo-only derivatives of authenticated square cards.

The original card validator remains authoritative for identity and source facts.
This exception permits only translation of the same mark, at its original size
and global ink. All other photographic and scripted pixels must remain unchanged.
"""
import copy
import hashlib
import json
import math
from pathlib import Path
from PIL import Image, ImageChops, ImageFilter, ImageStat

REVISION='scent-card-logo-only-r77'


def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def rect(value):
    if (not isinstance(value,(list,tuple)) or len(value)!=4
        or any(type(v) not in (int,float) or not math.isfinite(v) for v in value)
        or not (value[0]<value[2] and value[1]<value[3])):
        raise ValueError('Four finite increasing bounds required')
    return list(value)


def _source(root,asset):
    """(recorded path, content path): a delivered card cleanup removed locally is read from its exact Drive copy."""
    from scent_card_variants import delivered_file
    return delivered_file(root,(asset.get('file') or {}).get('path',asset.get('path')),(asset.get('file') or {}).get('sha256',asset.get('sha256')))


def _replay(root,original,spec_path,job):
    import compose_image_set as c
    import scent_card_surround as surround
    from scent_card_variants import verify_card_asset
    from scent_card_logo_capture import capture
    if original.get('logo_relocation_receipt'):
        raise ValueError('Nested logo relocation is not permitted; bind the original card')
    verified=verify_card_asset(root,original,job)
    source,source_content=_source(root,original);old_sha=(original.get('file') or {}).get('sha256',original.get('sha256'))
    if sha(source_content)!=old_sha:raise ValueError('Original delivered card changed')
    record=verified['layout'];spec=json.loads(Path(spec_path).read_text())
    if record.get('spec_sha256') and sha(spec_path)!=record['spec_sha256']:
        raise ValueError('Original surround render spec changed')
    if (Path(spec_path).parent/spec['output_dir']).resolve()!=source.parent.parent.resolve():
        raise ValueError('Spec does not identify the original render directory')
    bounds=record.get('belle_house_bounds',record.get('logo_bounds'))
    sink=[]
    with capture(bounds,sink):
        if record['layout_version']=='square-surround-r1':surround.render(spec_path,preflight=True)
        else:
            base=Path(spec_path).parent
            notes=json.loads((base/spec['notes_spec']).read_text())
            c.preflight_scent_cards(spec,base,(base/spec['notes_source']).resolve(),notes,{'square':c.ALL_PROFILES['square']})
    actual=Image.open(source_content).convert('RGBA')
    matches=[s for s in sink if s['original'].convert('RGB').tobytes()==actual.convert('RGB').tobytes()]
    if len(matches)!=1:raise ValueError('Exact original render replay failed')
    captured=matches[0]
    if Image.alpha_composite(captured['clean'],captured['logo']).convert('RGB').tobytes()!=actual.convert('RGB').tobytes():
        raise ValueError('Exact logo-free reconstruction failed')
    return verified,captured


def _protected(record,verified):
    bounds=[]
    def add(box):
        if not box:return
        b=list(box)
        if len(b)==4 and b[1]==b[3]:b[1]-=1;b[3]+=1
        if len(b)==4 and b[0]==b[2]:b[0]-=1;b[2]+=1
        bounds.append(rect(b))
    for box in record.get('text_bounds',[]):add(box)
    for note in record.get('notes',[]):
        for key in ('icon_box','reflection_box'):add(note.get(key))
        for b in note.get('text_bounds',[]):add(b)
    for heading in record.get('group_headings',[]):
        for b in heading.get('bounds',[]):add(b)
        add(heading.get('rule_bounds'))
    if record.get('overlay_exclusion_box'):add(record['overlay_exclusion_box'])
    elif record['layout_version']=='square-blur-r1':
        e=record['extension_receipt'];crop=e['source']['crop'];box=e['source']['protected_box'];scale=record['canvas'][0]/e['scene']['size'][0]
        add([(box[i]-crop[i%2])*scale for i in range(4)])
    else:
        e=verified['extension']
        box=e.get('native_protected_box',e.get('native_subject_box'))
        size=e.get('card_scene_size') or e.get('scene',{}).get('size')
        if not size:
            # Source verification authenticates the retained scene path/hash.
            p=e.get('card_scene_path') or e.get('scene_path')
            if p:
                with Image.open(p) as im:size=im.size
        if box is None or not size:raise ValueError('Authenticated surround protection geometry unavailable')
        add([v*record['canvas'][0]/size[0] for v in box])
    return bounds


def _move(record,verified,captured,xy,extra,*,best_six_advisory=None):
    from layout_spacing import safe_bounds
    from scent_card_blur import _mark_contrast
    if not isinstance(xy,(list,tuple)) or len(xy)!=2 or any(type(v) is not int for v in xy):
        raise ValueError('Integer logo translation required')
    clean=captured['clean'];original=captured['original'];old=captured['logo'];old_box=old.getchannel('A').getbbox()
    mark=old.crop(old_box);x,y=xy;box=[x,y,x+mark.width,y+mark.height];safe=safe_bounds(clean.size,ratio=.065)
    if not (safe[0]<=x<box[2]<=safe[2] and safe[1]<=y<box[3]<=safe[3]):
        raise ValueError('Translated logo exceeds the current 6.5% safe inset')
    if not isinstance(extra,list):raise ValueError('Inspected extra exclusions must be a list')
    protected=_protected(record,verified)+[rect(b) for b in extra]
    pad=math.ceil(min(clean.size)*.012);region=[max(0,x-pad),max(0,y-pad),min(clean.width,box[2]+pad),min(clean.height,box[3]+pad)]
    collisions=[b for b in protected if region[0]<b[2] and b[0]<region[2] and region[1]<b[3] and b[1]<region[3]]
    selection=None
    if best_six_advisory is not None:
        from fixed_logo_slots import select_photo_logo
        if not isinstance(best_six_advisory,dict) or set(best_six_advisory)!={'revision','selection'} or best_six_advisory['revision']!='best-six-advisory-r82':
            raise ValueError('Explicit exact best-six r82 receipt required')
        _,selection=select_photo_logo(clean,mark,'square',anchor='auto',color=captured['ink'],
            exclusion_boxes=protected,preserve_exact_size=True)
        if best_six_advisory['selection']!=selection:
            raise ValueError('Best-six ranking or source measurements differ')
        if box!=selection['visible_bounds']:
            raise ValueError('Translation is not the deterministic best canonical slot')
    if collisions and selection is None:
        raise ValueError('Translated logo clear space intersects retained content or inspected subjects')
    layer=Image.new('RGBA',clean.size);layer.alpha_composite(mark,(x,y));candidate=Image.alpha_composite(clean,layer)
    union=ImageChops.lighter(old.getchannel('A'),layer.getchannel('A')).point(lambda a:255 if a else 0)
    if ImageChops.multiply(ImageChops.difference(original.convert('RGB'),candidate.convert('RGB')),ImageChops.invert(union).convert('RGB')).getbbox() is not None:
        raise ValueError('Nonlogo pixels changed')
    native=_mark_contrast(clean,captured['ink'],mark,(x,y));small=layer.resize((360,360),Image.Resampling.LANCZOS);mb=small.getchannel('A').getbbox()
    mobile=_mark_contrast(clean.resize((360,360),Image.Resampling.LANCZOS),captured['ink'],small.crop(mb),mb[:2])
    patch=clean.crop(region).convert('L').resize((160,80),Image.Resampling.LANCZOS);deviation=ImageStat.Stat(patch).stddev[0]/255
    edges=patch.filter(ImageFilter.FIND_EDGES).crop((1,1,159,79));fraction=sum(edges.histogram()[32:])/(edges.width*edges.height)
    screen={'native_contrast':native,'mobile_contrast':mobile,'noise_stddev':deviation,'edge_fraction':fraction,
            'passed':native['passed'] and mobile['passed'] and deviation<=.16 and fraction<=.06,
            'visual_qa_required':True,'clear_space_bounds':region}
    if selection is not None:
        screen.update(exclusion_intersections=collisions,best_six_advisory=best_six_advisory,
            passed=screen['passed'] and not collisions,
            visual_status='screen_passed_pending_visual_qa' if selection['screen_passed'] else 'best_imperfect_advisory',
            visual_pass_claimed=False)
    return candidate,box,screen


def _layout(record,path,output_sha,box,receipt_path,receipt_sha,screen):
    r=copy.deepcopy(record)
    key='belle_house_bounds' if 'belle_house_bounds' in r else 'logo_bounds'
    old_box=r[key];r[key]=box
    if 'logo_anchor' in r:r['logo_anchor']='explicit-source-replayed-relocation'
    r.update(path=str(path),sha256=output_sha,logo_relocation={'revision':REVISION,'receipt':str(receipt_path),'receipt_sha256':receipt_sha,'original_bounds':old_box,'actual_bounds':box,'screen':screen})
    for check in r.get('contrast_checks',[]):
        if check.get('bounds')==old_box and check.get('threshold')==3:
            check.clear();check.update(screen['native_contrast'])
    r['uniform_ink']={'mode':'one_color_per_card','ink':r['text_ink'],
                      'selection':'frozen original whole-card ink; only logo placement changes'}
    return r


def prepare(root,original,job,spec_path,xy,extra,output_dir):
    from scent_card_variants import inside_file
    root=Path(root).resolve();spec_path=inside_file(root,spec_path);output_dir=Path(output_dir).resolve()
    if not output_dir.is_relative_to(root):raise ValueError('Production derivatives must remain in the project')
    if output_dir.exists():raise ValueError('Use a new immutable output directory')
    verified,captured=_replay(root,original,spec_path,job)
    candidate,box,screen=_move(verified['layout'],verified,captured,xy,extra)
    output_dir.mkdir(parents=True);path=output_dir/'square.png';candidate.convert('RGB').save(path)
    candidate.convert('RGB').resize((360,360),Image.Resampling.LANCZOS).save(output_dir/'square-360.png')
    receipt={'revision':REVISION,'job':job,'original_asset':copy.deepcopy(original),
        'original_spec':str(spec_path),'original_spec_sha256':sha(spec_path),'new_xy':list(xy),
        'inspected_extra_exclusions':extra,'output_sha256':sha(path),'actual_bounds':box,'screen':screen,
        'original_replay_exact':True,'nonlogo_pixel_changes':0,'independent_visual_qa_required':True}
    rp=output_dir/'logo-relocation.json';rp.write_text(json.dumps(receipt,ensure_ascii=False,indent=2)+'\n')
    layout=_layout(verified['layout'],path,sha(path),box,rp,sha(rp),screen)
    lp=output_dir/'notes-layouts.json';lp.write_text(json.dumps([layout],ensure_ascii=False,indent=2)+'\n')
    proposed={**copy.deepcopy(original),'path':str(path.relative_to(root)),'sha256':sha(path),
        'layout_receipt':str(lp.relative_to(root)),'layout_receipt_sha256':sha(lp),
        'logo_relocation_receipt':str(rp.relative_to(root)),'logo_relocation_receipt_sha256':sha(rp)}
    for key in ('file','qa','approval','release_qa_ok','visual_qa_advisory'):proposed.pop(key,None)
    return proposed


def verify(root,asset,job_id=None):
    from scent_card_variants import inside_file
    root=Path(root).resolve();rp=inside_file(root,asset['logo_relocation_receipt'])
    if sha(rp)!=asset.get('logo_relocation_receipt_sha256'):raise ValueError('Logo relocation receipt changed')
    receipt=json.loads(rp.read_text());original=receipt['original_asset']
    if receipt.get('revision')!=REVISION or receipt['job']!=(job_id or receipt['job']):raise ValueError('Wrong logo relocation identity')
    immutable=('id','asset_id','role','scent_card_design','export_profile','required_export_profiles','variant_manifest','variant_manifest_sha256',
        'source_asset_id','source_photo_role','master_sha256','card_scene_sha256','scent_key','notes_spec','notes_spec_sha256',
        'notes_product','format_family','photo_variant','card_kind','product_key','product_type',
        'product_details_spec','product_details_spec_sha256','scent_card_ink_overrides','scent_card_ink_binding',
        'assessment_revision','material_assessment_revision','generation_binding','scene_contract',
        'generation_contract_revision','source_kind','source_revision','reference_policy_revision')
    if any(asset.get(k)!=original.get(k) for k in immutable):raise ValueError('Logo relocation changes card identity or source binding')
    sp=inside_file(root,receipt['original_spec'])
    if sha(sp)!=receipt['original_spec_sha256']:raise ValueError('Original render specification changed')
    verified,captured=_replay(root,original,sp,receipt['job'])
    candidate,box,screen=_move(verified['layout'],verified,captured,receipt['new_xy'],receipt['inspected_extra_exclusions'],best_six_advisory=receipt.get('best_six_advisory'))
    path,content=_source(root,asset);expected=(asset.get('file') or {}).get('sha256',asset.get('sha256'))
    if sha(content)!=expected or expected!=receipt['output_sha256']:raise ValueError('Relocated card file changed')
    if candidate.convert('RGB').tobytes()!=Image.open(content).convert('RGB').tobytes():raise ValueError('Relocated card does not match source replay')
    if receipt['actual_bounds']!=box or receipt['screen']!=screen:raise ValueError('Relocation geometry or measured screen differs')
    lp=inside_file(root,asset['layout_receipt'])
    if sha(lp)!=asset.get('layout_receipt_sha256'):raise ValueError('Relocated layout receipt changed')
    expected_layout=_layout(verified['layout'],path,expected,box,rp,sha(rp),screen)
    if json.loads(lp.read_text())!=[expected_layout]:raise ValueError('Relocation changed other layout content or original global ink')
    return {**verified,'layout':expected_layout,'logo_relocation':receipt}

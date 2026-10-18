#!/usr/bin/env python3
"""Explicit second-layout scent cards with authenticated photographs and sourced notes."""
import argparse
import hashlib
import json
from functools import lru_cache
from itertools import product
from pathlib import Path
from PIL import Image, ImageDraw, ImageFilter, ImageChops
import compose_image_set as c
from scent_card_extension import _read_text, _open_image
from scene_proof_cache import record_hash
from scent_card_blur import UniformCardInk, _uniform_forced_ink, _paint_supported_ink, _reflection, _validate_copy, _validate_ink_overrides

VERSION='square-surround-r1'


def sha(path):
    value = hashlib.sha256(Path(path).read_bytes()).hexdigest()
    record_hash(path,value)
    return value


def intersects(a,b):
    return max(a[0],b[0])<min(a[2],b[2]) and max(a[1],b[1])<min(a[3],b[3])


def _legacy_render(spec_path):
    spec_path=Path(spec_path).resolve();spec=json.loads(spec_path.read_text())
    output=Path(spec['output_dir']).resolve()
    if output.exists():raise ValueError('Use a new immutable prototype directory')
    from card_availability import authorized
    advisory=authorized(spec)
    source=Path(spec['source']['path']).resolve()
    if sha(source)!=spec['source']['sha256']:raise ValueError('Source master changed')
    note_path=Path(spec['notes_spec']).resolve();notes=json.loads(note_path.read_text())
    all_notes=_validate_copy(notes['layers'],notes['descriptions'])
    if len(notes['layers'])!=3:raise ValueError('Surround placement requires three explicitly verified groups')
    if spec['placement_group_labels']!=[layer['label'] for layer in notes['layers']]:
        raise ValueError('Placement must explicitly bind the sourced group labels')
    if [len(layer['notes']) for layer in notes['layers']]!=[3,5,4]:
        raise ValueError('This preview geometry supports the inspected 3/5/4 group sizes only')
    image=Image.open(source).convert('RGB');crop=spec['source']['crop']
    if crop[2]-crop[0]!=crop[3]-crop[1] or not(0<=crop[0]<crop[2]<=image.width and 0<=crop[1]<crop[3]<=image.height):
        raise ValueError('A valid square crop inside the existing master is required')
    side=crop[2]-crop[0];native=image.crop(crop)
    subject=[spec['source']['subject_box'][i]-crop[i%2] for i in range(4)]
    protected=[spec['source']['protected_box'][i]-crop[i%2] for i in range(4)]
    if any(v<0 or v>side for v in subject+protected):raise ValueError('Bottle/contact must fit square crop')
    if abs((subject[0]+subject[2])/2-side/2)>side*.01:raise ValueError('Bottle is not centered within one percent')
    # Wide soft masks remain photographic; the original product/contact region
    # is excluded with a smooth falloff and then restored exactly.
    mask=Image.new('L',native.size);draw=ImageDraw.Draw(mask)
    left_limit=max(0,round(protected[0]-15));right_limit=min(side,round(protected[2]+15))
    draw.rectangle((0,0,left_limit,side),fill=255)
    draw.rectangle((right_limit,0,side,side),fill=255)
    draw.rectangle((0,round(protected[3]+10),side,side),fill=255)
    mask=mask.filter(ImageFilter.GaussianBlur(side*.035))
    exclusion=Image.new('L',native.size);ed=ImageDraw.Draw(exclusion)
    expanded=[round(protected[0]-25),round(protected[1]-25),round(protected[2]+25),round(protected[3]+25)]
    ed.rectangle(expanded,fill=255)
    exclusion=exclusion.filter(ImageFilter.GaussianBlur(side*.02))
    mask=ImageChops.multiply(mask,ImageChops.invert(exclusion))
    ImageDraw.Draw(mask).rectangle(tuple(round(v) for v in protected),fill=0)
    background_mode=spec.get('background_mode','local-blur')
    if background_mode not in {'original','local-blur'}:raise ValueError('Unsupported background mode')
    background=native.copy() if background_mode=='original' else Image.composite(native.filter(ImageFilter.GaussianBlur(side*.025)),native,mask)
    sharp_box=tuple(round(v) for v in protected)
    if ImageChops.difference(background.crop(sharp_box),native.crop(sharp_box)).getbbox():
        raise ValueError('Local blur touched the protected photograph')
    canvas=background.resize((1440,1440),Image.Resampling.LANCZOS).convert('RGBA')
    u=4;subject_out=[v*1440/side for v in subject]
    checks=[];text_boxes=[];positions=[];headings=[]

    def label(value,center,y,width,size):
        font=c.font(size*u,serif=True);draw=ImageDraw.Draw(canvas)
        mask=Image.new('L',canvas.size);md=ImageDraw.Draw(mask);boxes=[]
        for line in c.wrap(draw,value,font,width*u):
            bb=draw.textbbox((0,0),line,font=font,anchor='lt');w=bb[2]-bb[0]
            xy=(round(center*u-w/2-bb[0]),round(y*u))
            bounds=list(draw.textbbox(xy,line,font=font,anchor='lt'))
            if bounds[0]<8 or bounds[2]>1432 or bounds[3]>1432 or intersects(bounds,subject_out):
                raise ValueError('Text touches bottle or square boundary: '+value)
            md.text(xy,line,font=font,fill=255,anchor='lt');boxes.append(bounds);text_boxes.append(bounds)
            y+=max(size*1.12,(bounds[3]-bounds[1])/u+1)
        check=_paint_supported_ink(canvas,mask,None,u);checks.append(check)
        return boxes,y,check['ink']

    def heading(layer,cx,y,width):
        boxes,end,ink=label(layer['label'],cx,y,width,9.5)
        # A small centered rule keeps the hierarchy without decorative framing.
        yy=round((end+2)*u)
        ImageDraw.Draw(canvas).line((round((cx-12)*u),yy,round((cx+12)*u),yy),fill=ink,width=2)
        headings.append({'label':layer['label'],'bounds':boxes,'ink':ink,'rule_bounds':[round((cx-12)*u),yy,round((cx+12)*u),yy]})

    def ingredient(note,tier,cx,baseline,width,height,font_size=9):
        path=c.ROOT/note['png'];icon=Image.open(path).convert('RGBA')
        initial=icon.getbbox()
        if not initial:raise ValueError('Empty ingredient icon')
        icon=icon.crop(initial);icon.thumbnail((round(width*u),round(height*u)),Image.Resampling.LANCZOS)
        visible=icon.getchannel('A').point(lambda a:255 if a>20 else 0).getbbox()
        if not visible:raise ValueError('Invisible ingredient')
        icon=icon.crop(visible);x=round(cx*u-icon.width/2);y=round(baseline*u-icon.height)
        box=[x,y,x+icon.width,y+icon.height]
        if intersects(box,subject_out):raise ValueError('Ingredient touches bottle: '+note['label'])
        canvas.alpha_composite(icon,(x,y));reflection=_reflection(icon);ry=y+icon.height
        if ry+reflection.height>1440:raise ValueError('Reflection exceeds square')
        canvas.alpha_composite(reflection,(x,ry))
        bounds,_,_=label(note['label'],cx,baseline+2,width,font_size)
        positions.append({'id':note['id'],'label':note['label'],'tier':tier,'icon_box':box,
                          'reflection_box':[x,ry,x+reflection.width,ry+reflection.height],
                          'text_bounds':bounds,'visible_alpha_threshold':20,'icon_sha256':sha(path),
                          'description':notes['descriptions']['notes'][note['id']]['text'],'description_rendered':False})

    logo_anchor=spec.get('logo_anchor','top-left')
    if logo_anchor not in {'top-left','top-center'}:raise ValueError('Unsupported logo anchor')
    logo=Path(spec['logo']).resolve();logo_candidates=[]
    for ink in ['#000000','#FFFFFF']:
        mark=c.logo_image(logo,ink);mark.thumbnail((216,216),Image.Resampling.LANCZOS)
        xy=(round((1440-mark.width)/2),50) if logo_anchor=='top-center' else (50,50)
        bounds=[*xy,xy[0]+mark.width,xy[1]+mark.height]
        if intersects(bounds,subject_out):raise ValueError('Logo touches bottle')
        mask=Image.new('L',canvas.size);mask.paste(mark.getchannel('A'),xy);trial=canvas.copy()
        check=_paint_supported_ink(trial,mask,ink,u,threshold=3)
        logo_candidates.append((check['minimum_ratio'],trial,check,bounds))
    _,canvas,logo_check,logo_box=max(logo_candidates,key=lambda candidate:candidate[0]);checks.append(logo_check)
    top,heart,base=notes['layers']
    heading(top,60,75,96)
    for note,baseline in zip(top['notes'],[135,190,245]):ingredient(note,top['label'],60,baseline,84,40,9.5)
    heading(heart,300,87.5,96)
    for note,(cx,baseline) in zip(heart['notes'],[(275,140),(325,140),(275,196),(325,196),(300,252)]):
        ingredient(note,heart['label'],cx,baseline,46,36,9)
    heading(base,180,303,180)
    for note,cx in zip(base['notes'],[55,138,221,304]):ingredient(note,base['label'],cx,344,72,26,9)
    if {x['id'] for x in positions}!={n['id'] for n in all_notes}:raise ValueError('Incomplete verified note list')
    output.mkdir(parents=True)
    path=output/'miracle-surround.png';canvas.convert('RGB').save(path)
    canvas.convert('RGB').resize((360,360),Image.Resampling.LANCZOS).save(output/'miracle-surround-360.png')
    receipt={'layout_version':VERSION,'prototype_only':True,'approved_for_delivery':False,'review_required':True,
             'source':{'path':str(source),'sha256':sha(source),'size':list(image.size),'square_crop':crop,'resize':'uniform LANCZOS 1086square to1440square'},
             'source_crop_pixel_sha256':hashlib.sha256(native.tobytes()).hexdigest(),'subject_box':subject_out,
             'source_protected_box':protected,'protected_source_pixels_identical_before_resample':True,
             'background':{'mode':background_mode,'method':'original source crop, uniform resize only' if background_mode=='original' else 'local Gaussian blur with broad feather, protected source restored','radius_native':0 if background_mode=='original' else side*.025,'feather_native':0 if background_mode=='original' else side*.035,'opaque_fill':False,'tint':None,'generated_extension':False},
             'placement':{'left':top['label'],'right':heart['label'],'bottom':base['label']},
             'logo_anchor':logo_anchor,'logo_bounds':logo_box,'logo_sha256':sha(logo),'note_count':len(positions),'complete_list':True,
             'notes':positions,'group_headings':headings,'text_bounds':text_boxes,'contrast_checks':checks,
             'sensory_descriptions':notes['descriptions'],'notes_spec_sha256':sha(note_path),
             'renderer_sha256':sha(__file__),'shared_ingredient_renderer_sha256':sha(Path(__file__).with_name('scent_card_blur.py')),
             'spec_path':str(spec_path),'spec_sha256':sha(spec_path),'path':str(path),'sha256':sha(path),
             'limitations':['Preview only. Native and360px visual review required. Source-only crop limits the bottom illustration height.']}
    (output/'miracle-surround.json').write_text(json.dumps(receipt,ensure_ascii=False,indent=2)+'\n')
    return path

SOURCE_VERSION='scent-surround-source-r1'
EXTENSION_VERSION='scent-card-surround-extension-r1'


def _bound_box(box,size,name):
    if not isinstance(box,(list,tuple)) or len(box)!=4 or not all(isinstance(v,(int,float)) for v in box):
        raise ValueError('Inspected pixel bounds required: '+name)
    if not(0<=box[0]<box[2]<=size[0] and 0<=box[1]<box[3]<=size[1]):
        raise ValueError('Inspected bounds outside source: '+name)


def prepare_source(spec,output_dir):
    """Create future source evidence only when the complete real product fits."""
    return _prepare_source(spec,output_dir,creating=True)

def _prepare_source(spec,output_dir,*,creating=False):
    """Bind an original square crop; never fabricate an extension or alter a master."""
    from card_availability import authorized
    spec = {**spec}
    if creating: spec['source_containment_revision'] = 'full-product-framing-r1'
    if spec.get('source_containment_revision') not in (None, 'full-product-framing-r1'): raise ValueError('Unsupported source containment revision')
    strict = creating or spec.get('source_containment_revision') == 'full-product-framing-r1'
    advisory=authorized(spec)
    source=Path(spec['source']['path']).resolve()
    if sha(source)!=spec['source']['sha256']:raise ValueError('Source photograph changed')
    import identity_gate  # AGENTS r140: a print-marked master is carded only by the gated first-try exporter
    identity_gate.refuse_marked_master(spec['source']['sha256'],'the surround scent-card builder',c.ROOT)
    image=Image.open(source).convert('RGB')
    if spec.get('primary_object_framing'):
        from primary_object_framing import validate_card_source
        q=validate_card_source(spec,image.size,spec['source']['sha256'],c.ROOT,'square-surround-r1')
        spec['secondary_crop_observations']=q['secondary_crop_observations']
    for key in ('subject_box','protected_box'):_bound_box(spec['source'].get(key),image.size,key)
    crop=spec['source'].get('crop')
    if crop is None:
        cx=(spec['source']['subject_box'][0]+spec['source']['subject_box'][2])/2
        side=int(min(image.height,image.width,2*cx,2*(image.width-cx)))
        crop=[round(cx-side/2),0,round(cx-side/2)+side,side]
    if len(crop)!=4 or any(type(v) is not int for v in crop):raise ValueError('Integer square crop required')
    _bound_box(crop,image.size,'crop')
    if crop[2]-crop[0]!=crop[3]-crop[1]:raise ValueError('Source crop must be square')
    boxes={}
    for key in ('subject_box','protected_box'):
        bounds=spec['source'][key]
        if not(crop[0]<=bounds[0]<bounds[2]<=crop[2] and crop[1]<=bounds[1]<bounds[3]<=crop[3]) and (strict or not advisory):
            raise ValueError('Original square crop clips bottle/contact; card-stage extension required')
        boxes['native_'+key]=[bounds[i]-crop[i%2] for i in range(4)]
    for key in ('job','variant','source_asset_id','source_role'):
        if not spec.get(key):raise ValueError('Source identity required: '+key)
    binding=spec.get('original_binding')
    if binding:
        binding_path=(c.ROOT/binding['path']).resolve()
        if sha(binding_path)!=binding['sha256']:raise ValueError('Original photo binding changed')
        import identity_gate  # AGENTS r140: a print-marked master is carded only by the gated first-try exporter
        identity_gate.refuse_marked_binding(binding_path,'the surround scent-card builder',c.ROOT)
        binding={**binding,'path':str(binding_path)}
    directory=Path(output_dir).resolve();directory.mkdir(parents=True,exist_ok=False)
    scene=directory/'card-scene.png';native=image.crop(crop);native.save(scene)
    receipt={'revision':SOURCE_VERSION,'kind':'original-square-crop',
             **{key:spec[key] for key in ('job','variant','source_asset_id','source_role')},
             'source':{**spec['source'],'path':str(source),'size':list(image.size)},'crop':crop,
             'scene':{'path':str(scene),'sha256':sha(scene),'size':list(native.size)},**boxes,
             'original_binding':binding,'normalization':'RGB conversion and exact square crop; no blur or fill'}
    if 'source_containment_revision' in spec: receipt['source_containment_revision'] = spec['source_containment_revision']
    if 'primary_object_framing' in spec:
        receipt['primary_object_framing']=spec['primary_object_framing']
        receipt['secondary_crop_observations']=spec['secondary_crop_observations']
    retained=directory/'source-spec.json';retained.write_text(json.dumps(spec,indent=2)+'\n')
    from card_availability import diagnostics
    receipt.update(allow_advisory_card_geometry=advisory,advisory_geometry=diagnostics({**spec['source'],'crop':crop}),specification={'path':str(retained),'sha256':sha(retained)})
    path=directory/'source-receipt.json';path.write_text(json.dumps(receipt,ensure_ascii=False,indent=2)+'\n')
    verify_source(c.ROOT,path,source)
    return path


def verify_source(root,receipt_path,source_path):
    root=Path(root).resolve();receipt_path=(root/receipt_path).resolve();source_path=(root/source_path).resolve()
    receipt=json.loads(_read_text(receipt_path))
    if receipt.get('revision')==EXTENSION_VERSION:
        from scent_card_surround_extension import load_extension
        scene,evidence=load_extension(receipt_path,source_path)
        evidence={**evidence,'source_receipt_path':str(receipt_path),'source_receipt_sha256':sha(receipt_path)}
        return scene,evidence
    if receipt.get('revision')!=SOURCE_VERSION or receipt.get('kind')!='original-square-crop':
        raise ValueError('Unsupported surround source receipt')
    from card_availability import authorized, diagnostics
    advisory=authorized(receipt)
    containment = receipt.get('source_containment_revision')
    if containment not in (None, 'full-product-framing-r1'): raise ValueError('Unsupported source containment revision')
    if advisory or receipt.get('specification'):
        pin=receipt['specification'];retained=(receipt_path.parent/pin['path']).resolve()
        if sha(retained)!=pin['sha256']:raise ValueError('Surround source spec changed')
        original_spec=json.loads(retained.read_text())
        if original_spec.get('primary_object_framing')!=receipt.get('primary_object_framing'):raise ValueError('Primary source policy receipt differs')
        if original_spec.get('source_containment_revision') != containment: raise ValueError('Surround containment revision differs')
        if original_spec.get('allow_advisory_card_geometry',False)!=receipt.get('allow_advisory_card_geometry',False) or any(original_spec.get(k)!=receipt.get(k) for k in ('job','variant','source_asset_id','source_role')):raise ValueError('Surround retained spec differs')
        if any(original_spec['source'].get(k)!=receipt['source'].get(k) for k in ('sha256','subject_box','protected_box','crop')):raise ValueError('Surround retained bounds differ')
        if Path(original_spec['source']['path']).resolve()!=Path(receipt['source']['path']).resolve():raise ValueError('Surround retained source differs')
        for item in original_spec.get('source_evidence',[]):
            evidence_path=(retained.parent/item['path']).resolve()
            if sha(evidence_path)!=item['sha256']:raise ValueError('Surround source evidence changed')
    source=(receipt_path.parent/receipt['source']['path']).resolve()
    if source!=source_path or sha(source)!=receipt['source']['sha256']:raise ValueError('Surround source changed')
    for key in ('job','variant','source_asset_id','source_role'):
        if not receipt.get(key):raise ValueError('Missing surround source identity: '+key)
    if receipt.get('normalization')!='RGB conversion and exact square crop; no blur or fill':raise ValueError('Unsupported source normalization')
    original=_open_image(source).convert('RGB')
    if list(original.size)!=receipt['source']['size']:raise ValueError('Source dimensions changed')
    if receipt.get('primary_object_framing'):
        from primary_object_framing import validate_card_source
        q=validate_card_source(receipt,original.size,receipt['source']['sha256'],root,'square-surround-r1')
        if receipt.get('secondary_crop_observations')!=q['secondary_crop_observations']:raise ValueError('Secondary crop observations differ from pinned source')
    crop=receipt['crop'];_bound_box(crop,original.size,'crop')
    if any(type(v) is not int for v in crop) or crop[2]-crop[0]!=crop[3]-crop[1]:raise ValueError('Invalid source square crop')
    if receipt['source'].get('crop',crop)!=crop:raise ValueError('Source crop metadata differs')
    expected=original.crop(crop)
    for key in ('subject_box','protected_box'):
        box=receipt['source'][key];_bound_box(box,original.size,key)
        native=[box[i]-crop[i%2] for i in range(4)]
        if containment or not advisory:_bound_box(native,expected.size,'native_'+key)
        if native!=receipt['native_'+key]:raise ValueError('Source placement bounds changed')
    if advisory and receipt.get('advisory_geometry')!=diagnostics({**receipt['source'],'crop':crop}):raise ValueError('Surround diagnostics differ')
    scene_path=(receipt_path.parent/receipt['scene']['path']).resolve()
    if sha(scene_path)!=receipt['scene']['sha256']:raise ValueError('Surround square scene changed')
    scene=_open_image(scene_path).convert('RGB')
    if list(scene.size)!=receipt['scene']['size'] or scene.size!=expected.size or scene.tobytes()!=expected.tobytes():
        raise ValueError('Surround scene is not the exact source crop')
    binding=receipt.get('original_binding')
    if binding and sha((receipt_path.parent/binding['path']).resolve())!=binding['sha256']:raise ValueError('Original photo binding changed')
    if binding:
        import identity_gate
        identity_gate.refuse_marked_binding((receipt_path.parent/binding['path']).resolve(),'the surround scent-card builder',root)
    return scene,{**receipt,'master_sha256':receipt['source']['sha256'],'card_scene_sha256':receipt['scene']['sha256'],
                  'source_receipt_path':str(receipt_path),'source_receipt_sha256':sha(receipt_path)}


def overlay_exclusion_box(spec, evidence, root):
    """Box-only opt-in uses full protected union without inflating product bounds."""
    if evidence.get('primary_object_framing'):
        if spec.get('protect_packaging'):raise ValueError('Primary-policy card cannot stack legacy packaging overlay exclusion')
        return evidence['native_protected_box']
    if not spec.get('protect_packaging'):
        return evidence['native_subject_box']
    binding=evidence.get('original_binding') or {}
    if not binding.get('path'):
        raise ValueError('Packaging avoidance requires an authenticated original binding')
    import image_request
    chain=image_request.verify_chain(binding['path'],root=root,expected_master_sha256=evidence['master_sha256'])
    if chain['job']!=spec.get('job') or chain['role']!='studio_alt':
        raise ValueError('Packaging avoidance requires the matching bottle-and-box contract')
    from export_media import require_box_centering_source
    require_box_centering_source(chain)
    protected=evidence['native_protected_box'];subject=evidence['native_subject_box']
    if not (protected[0]<=subject[0] and protected[1]<=subject[1] and protected[2]>=subject[2] and protected[3]>=subject[3]):
        raise ValueError('Packaging exclusion must contain the full product')
    return protected


def resolve_placements(layers,placements=None):
    """Partition only the sourced notes; placement never creates fragrance tiers."""
    if placements is None:
        if len(layers)==1:
            ids=[n['id'] for n in layers[0]['notes']]
            count=len(ids);left=(count+2)//3;right=(count-left+1)//2
            chunks=[ids[:left],ids[left:left+right],ids[left+right:]]
            placements=[{'zone':zone,'group_index':0,'note_ids':chunk} for zone,chunk in zip(['left','right','bottom'],chunks) if chunk]
        else:
            placements=[{'zone':['left','right','bottom'][min(i,2)],'group_index':i,'note_ids':[n['id'] for n in layer['notes']]} for i,layer in enumerate(layers)]
    seen=[];resolved=[];heading_groups=set()
    for item in placements:
        if item.get('zone') not in {'left','right','bottom'}:raise ValueError('Unknown surround placement zone')
        index=item.get('group_index')
        if type(index) is not int or not 0<=index<len(layers):raise ValueError('Unknown verified source group')
        ids=item.get('note_ids');available={n['id']:n for n in layers[index]['notes']}
        if not ids or any(n not in available for n in ids):raise ValueError('Placement contains a note outside its sourced group')
        resolved.append({**item,'label':layers[index]['label'],'notes':[available[n] for n in ids],'show_heading':index not in heading_groups});seen.extend(ids);heading_groups.add(index)
    expected=[n['id'] for layer in layers for n in layer['notes']]
    if sorted(seen)!=sorted(expected) or len(set(seen))!=len(seen):raise ValueError('Surround placements must cover each verified note exactly once')
    return resolved


def _dense_wrap(draw,value,font,width):
    words=[]
    for word in value.split():
        while draw.textlength(word,font=font)>width:
            cuts=[i for i in range(3,len(word)-2) if draw.textlength(word[:i]+'-',font=font)<=width]
            if not cuts:raise ValueError('Unbreakable dense label too wide: '+value)
            cut=max(cuts);words.append(word[:cut]+'-');word=word[cut:]
        words.append(word)
    return c.wrap(draw,' '.join(words),font,width)


@lru_cache(maxsize=8192)
def _lines(value,width,font_size,advisory_overlap=False):
    draw=ImageDraw.Draw(Image.new('L',(1,1)));font=c.font(font_size*4,serif=True)
    lines=(_dense_wrap(draw,value,font,width*4) if advisory_overlap else c.wrap(draw,value,font,width*4));height=0
    for line in lines:
        bb=draw.textbbox((0,0),line,font=font,anchor='lt')
        height+=max(font_size*1.12,(bb[3]-bb[1])/4+1)
    return lines,height


@lru_cache(maxsize=1024)
def _scaled_file(path,mtime_ns,file_size,width,height):
    icon=Image.open(path).convert('RGBA');bounds=icon.getbbox()
    if not bounds:raise ValueError('Empty ingredient: '+path)
    icon=icon.crop(bounds);icon.thumbnail((round(width*4),round(height*4)),Image.Resampling.LANCZOS)
    visible=icon.getchannel('A').point(lambda a:255 if a>20 else 0).getbbox()
    if not visible:raise ValueError('Ingredient has no meaningful visible alpha: '+path)
    return icon.crop(visible)


def _scaled_icon(note,width,height):
    if note.get('illustration_kind')=='text_only':return Image.new('RGBA',(1,1),(0,0,0,0))
    path=(c.ROOT/note['png']).resolve();stat=path.stat()
    return _scaled_file(str(path),stat.st_mtime_ns,stat.st_size,width,height)


def _fit_zone(groups,rect,*,advisory_dense=False,advisory_overlap=False):
    if advisory_overlap and not advisory_dense:raise ValueError('Dense overlap requires advisory dense fit')
    x0,y0,x1,y1=rect;width=x1-x0
    if width<36 or y1-y0<44:raise ValueError('Insufficient surround note zone; card-stage extension required')
    options=[]
    for icon_height in ([44,42,40,38,36,34,32,30,28,26,24,22,20,18,16] if advisory_dense else [44,42,40,38,36,34,32,30,28,26,24]):
        for font_size in [10,9.5,9,8.5,8]:
            for columns in range(1,min(8,max(1,int(width//34)))+1):
                y=y0;sections=[];valid=True
                try:
                    for group in groups:
                        _,heading_height=_lines(group['label'],width-4,9.5) if group['show_heading'] else ([],0)
                        section={'label':group['label'],'show_heading':group['show_heading'],'heading_center':(x0+x1)/2,'heading_y':y,'heading_width':width-4,'heading_size':9.5,'items':[]}
                        y+=heading_height+5 if group['show_heading'] else 0
                        cell=width/columns
                        for offset in range(0,len(group['notes']),columns):
                            row=group['notes'][offset:offset+columns];row_end=y
                            # The final incomplete row is centered within its zone.
                            left=x0+(columns-len(row))*cell/2
                            baseline=y+icon_height
                            for index,note in enumerate(row):
                                icon=_scaled_icon(note,cell-6,icon_height)
                                _,label_height=_lines(note['label'],cell-6,font_size,advisory_overlap)
                                item_baseline=y if note.get('illustration_kind')=='text_only' else baseline
                                end=(max(baseline+icon.height*.6/4,y+2+label_height) if advisory_overlap and note.get('illustration_kind')!='text_only' else item_baseline+(label_height if note.get('illustration_kind')=='text_only' else max(icon.height*.6/4,2+label_height)))
                                row_end=max(row_end,end)
                                section['items'].append({'note':note,'center':left+(index+.5)*cell,'baseline':item_baseline,'width':cell-6,'height':icon_height,'font_size':font_size,**({'advisory_overlap':True,'label_y':y+2} if advisory_overlap else {})})
                            y=row_end+(2 if advisory_overlap else 6)
                        sections.append(section);y+=6
                    used=y-(8 if advisory_overlap else 12)
                    if used>y1+.01:valid=False
                except ValueError:
                    valid=False
                if valid:options.append((icon_height,font_size,-columns,sections))
            if options:return max(options,key=lambda option:option[:3])[3]
    raise ValueError(f'Complete surround notes do not fit {width:.1f}×{y1-y0:.1f}px mobile zone at24px illustration/8px label floors; card-stage extension required')


def _mixed_zone(groups,rect):
    """Strict floor fit with a full-width row for literal long-word labels."""
    x0,y0,x1,y1=rect;width=x1-x0;y=y0;sections=[]
    for group in groups:
        _,heading_height=_lines(group['label'],width-4,9.5)
        section={'label':group['label'],'show_heading':True,'heading_center':(x0+x1)/2,
                 'heading_y':y,'heading_width':width-4,'heading_size':9.5,'items':[]}
        y+=heading_height+5
        notes=group['notes'];best={len(notes):(0,[])}
        for offset in range(len(notes)-1,-1,-1):
            choices=[]
            for columns in (1,2):
                if offset+columns>len(notes):continue
                cell=width/columns;row=notes[offset:offset+columns];items=[];ends=[]
                try:
                    for index,note in enumerate(row):
                        icon=_scaled_icon(note,cell-6,24)
                        _,label_height=_lines(note['label'],cell-6,8)
                        text_only=note.get('illustration_kind')=='text_only'
                        ends.append(label_height if text_only else 24+max(icon.height*.6/4,2+label_height))
                        items.append({'note':note,'center':x0+(index+.5)*cell,'width':cell-6,
                                      'height':24,'font_size':8,'text_only':text_only})
                    tail_height,tail=best[offset+columns]
                    row_height=max(ends)+6
                    choices.append((row_height+tail_height,-columns,[(row_height,items)]+tail))
                except ValueError:continue
            if not choices:raise ValueError('Literal notes cannot fit strict mixed rows')
            height,_,rows=min(choices,key=lambda item:item[:2]);best[offset]=(height,rows)
        for row_height,items in best[0][1]:
            for item in items:
                text_only=item.pop('text_only')
                section['items'].append({**item,'baseline':y if text_only else y+24})
            y+=row_height
        sections.append(section);y+=6
    if y-12>y1+.01:raise ValueError('Strict mixed rows exceed fixed note zone')
    return sections,y-12


def _strict_mixed_sides(layers,zones):
    """Bounded deterministic tier splits, retaining every literal note once."""
    if not layers or any(not layer['notes'] for layer in layers):raise ValueError('Empty sourced tier')
    combinations=1
    for layer in layers:combinations*=len(layer['notes'])
    if combinations>4096:raise ValueError('Mixed-row search exceeds bounded tier rotations')
    options=[]
    for rotations in product(*(range(len(layer['notes'])) for layer in layers)):
        counts={'left':0,'right':0};resolved=[]
        for index,(layer,rotation) in enumerate(zip(layers,rotations)):
            notes=layer['notes'][rotation:]+layer['notes'][:rotation]
            assignment={'left':[],'right':[]}
            for note in notes:
                zone=min(counts,key=lambda name:(counts[name],name))
                assignment[zone].append(note);counts[zone]+=1
            for zone,notes in assignment.items():
                if notes:resolved.append({'zone':zone,'group_index':index,'label':layer['label'],
                    'notes':notes,'note_ids':[note['id'] for note in notes],'show_heading':True})
        try:
            plan=[];heights=[]
            for zone in ('left','right'):
                groups=[group for group in resolved if group['zone']==zone]
                if not groups:continue
                sections,used=_mixed_zone(groups,zones[zone]);heights.append(used)
                plan.extend({**section,'zone':zone,'edge_padding_ratio_applied':.065,
                    'content_reflow':'strict_mixed_rows_tiers_split_across_fixed_sides'} for section in sections)
            options.append((max(heights),sum(heights),rotations,plan,resolved))
        except ValueError:continue
    if not options:raise ValueError('No complete strict mixed-row fit in fixed surrounding zones')
    chosen=min(options,key=lambda item:item[:3])
    return chosen[3],chosen[4],zones


def plan_layout(layers,native_size,native_subject_box,placements=None,edge_padding_ratio=None,layout_template=None,*,native_exclusion_box=None,allow_advisory_card_geometry=False):
    """Fit content around the unchanged scene, adapting only overlay geometry."""
    from layout_spacing import safe_inset
    if native_size[0]!=native_size[1]:raise ValueError('Surround scene must be square')
    from scent_card_geometry import validate_template, surround_zones
    validate_template(layout_template, edge_padding_ratio)
    if layout_template: edge_padding_ratio=.065
    side=native_size[0];box=[v*360/side for v in native_subject_box]
    if abs((box[0]+box[2])/2-180)>3.6 and not allow_advisory_card_geometry:raise ValueError('Surround bottle must remain centered within one percent')
    exclusion=native_exclusion_box if native_exclusion_box is not None else native_subject_box
    box=[v*360/side for v in exclusion]
    try:
        fixed_zones=surround_zones(side,exclusion) if layout_template else None
    except __import__('scent_card_geometry').ImageRegenerationRequired:
        if not allow_advisory_card_geometry:raise
        from card_availability import fixed_surround_zones
        fixed_zones=fixed_surround_zones()
    original=resolve_placements(layers,placements)
    ratios=[edge_padding_ratio]
    if edge_padding_ratio is not None:
        safe_inset((1440,1440),ratio=edge_padding_ratio)
        # Restore the pre-trial fit range; retain the exact requested target
        # and report the actually applied inset separately in the receipt.
        if edge_padding_ratio <= .065 and not layout_template:
            ratios += [ratio for ratio in (.06,.055,.05) if ratio < edge_padding_ratio]
    failures=[]
    # Preserve left/right/bottom wherever the photographed space supports it.
    # When the requested inset cannot fit, reflow the complete bottom category into
    # side columns; never create pixels or alter the bottle to fit overlays.
    candidates=[original]
    if edge_padding_ratio is not None:
        bottom=[g for g in original if g['zone']=='bottom']
        if bottom:
            for destination in ['left','right']:
                candidates.append([{**g,'zone':destination,'show_heading':True} if g['zone']=='bottom' else g for g in original])
            divided=[g for g in original if g['zone']!='bottom']
            for g in bottom:
                split=(len(g['notes'])+1)//2
                for zone,notes in [('left',g['notes'][:split]),('right',g['notes'][split:])]:
                    if notes:divided.append({**g,'zone':zone,'notes':notes,'note_ids':[n['id'] for n in notes],'show_heading':True})
            candidates.append(divided)
    for candidate_index,resolved in enumerate(candidates):
        for ratio in ratios:
            inset=safe_inset((1440,1440),ratio=ratio)/4 if ratio is not None else 0
            has_bottom=any(group['zone']=='bottom' for group in resolved)
            bottom_y=box[3]+4
            side_bottom=min(298,bottom_y-12) if has_bottom else 360-max(inset,10)
            zones={name:list(rect) for name,rect in fixed_zones.items()} if fixed_zones else {'left':[max(8,inset),max(60,inset),box[0]-8,side_bottom],
                   'right':[box[2]+8,max(60,inset),min(352,360-inset),side_bottom],
                   'bottom':[max(10,inset),bottom_y,min(350,360-inset),360-inset]}
            if fixed_zones and not has_bottom:
                for zone in ('left','right'): zones[zone][3]=360-inset
            plan=[]
            try:
                for zone in ['left','right','bottom']:
                    groups=[group for group in resolved if group['zone']==zone]
                    if not groups:continue
                    for section in _fit_zone(groups,zones[zone]):
                        plan.append({**section,'zone':zone,'edge_padding_ratio_applied':ratio,
                                     'content_reflow':'bottom_category_to_sides' if candidate_index else 'original_zones'})
                return plan,resolved,zones
            except ValueError as exc:failures.append(str(exc))
    if fixed_zones and placements is None and not allow_advisory_card_geometry:
        # Same side-only fixed-zone reflow as above, retaining strict artwork,
        # reflection and literal-label floors; no dense/advisory overlap mode.
        zones={name:list(rect) for name,rect in fixed_zones.items()}
        for zone in ('left','right'):zones[zone][3]=360-safe_inset((1440,1440),ratio=.065)/4
        try:return _strict_mixed_sides(layers,zones)
        except ValueError as exc:failures.append(str(exc))
    if allow_advisory_card_geometry:
        # A second pass keeps exact tiers/labels and the fixed surrounding shape.
        # Split every tier, rather than moving a whole oversized tier to one side.
        from card_availability import fixed_surround_zones
        zones=fixed_surround_zones()
        for zone in ('left','right'):zones[zone][3]=360-360*.065
        resolved=[]
        counts={'left':0,'right':0}
        for group in original:
            assignments={'left':[],'right':[]}
            for note in group['notes']:
                zone=min(counts,key=lambda name:(counts[name],name))
                assignments[zone].append(note);counts[zone]+=1
            for zone,notes in assignments.items():
                if notes:resolved.append({**group,'zone':zone,'notes':notes,'note_ids':[n['id'] for n in notes],'show_heading':True})
        for overlap in (False,True):
            plan=[]
            try:
                for zone in ('left','right'):
                    groups=[group for group in resolved if group['zone']==zone]
                    for section in _fit_zone(groups,zones[zone],advisory_dense=True,advisory_overlap=overlap):
                        plan.append({**section,'zone':zone,'edge_padding_ratio_applied':.065,
                            'content_reflow':'advisory_dense_own_art_label_overlap' if overlap else 'advisory_dense_tiers_split_across_fixed_sides',
                            'geometry_advisory':'Strict complete-note fit failed; exact tiers/labels/art retained with16px nominal art and8px minimum labels; own-art label overlap is advisory' if overlap else 'Strict complete-note fit failed; exact sourced tiers repeated across fixed side zones; illustration floor16px and label floor8px at360px',
                            'strict_fit_failures':failures})
                return plan,resolved,zones
            except ValueError as exc:failures.append(str(exc))
    raise ValueError('Content cannot fit unchanged photograph at readable size; layout review required (legacy extension required): '+failures[-1])


def _render_dynamic(spec_path,preflight=False):
    spec_path=Path(spec_path).resolve()
    from scent_card_variants import read_ink_json, validate_ink_spec
    spec=read_ink_json(spec_path);ink_binding=validate_ink_spec(spec,spec_path)
    output=Path(spec['output_dir']).resolve()
    if output.exists() and not preflight:raise ValueError('Use a new immutable render directory')
    advisory_issues=[]
    logo_revision=spec.get('logo_placement_revision')
    if logo_revision not in (None,'six-fixed-slots-r1'):raise ValueError('Unknown card logo placement revision')
    six_slots=logo_revision=='six-fixed-slots-r1'
    if spec.get('background_mode','original')!='original' or (not six_slots and spec.get('logo_anchor','top-center')!='top-center'):
        raise ValueError('Production surround cards require no added blur and a top-center logo')
    from card_availability import authorized
    advisory=authorized(spec)
    source=Path(spec['source']['path']).resolve()
    if sha(source)!=spec['source']['sha256']:raise ValueError('Source photograph changed')
    scene,evidence=verify_source(c.ROOT,spec['source_receipt'],source)
    for key in ('job','variant','source_asset_id','source_role'):
        if spec.get(key)!=evidence.get(key):raise ValueError('Surround source identity differs: '+key)
    note_path=Path(spec['notes_spec']).resolve();notes=json.loads(note_path.read_text())
    all_notes=_validate_copy(notes['layers'],notes['descriptions'])
    if notes['descriptions'].get('card_kind')=='product_details':
        from product_details import validate_source_identity
        validate_source_identity(notes['descriptions'],evidence,source,c.ROOT)
    ink_overrides=_validate_ink_overrides(spec.get('scent_card_ink_overrides'),notes['layers'])
    if spec.get('layout_template'):
        from scent_card_geometry import surround_zones
        try:surround_zones(scene.width,evidence['native_protected_box'])
        except __import__('scent_card_geometry').ImageRegenerationRequired as exc:
            if not advisory:raise
            advisory_issues.append(str(exc))
    if advisory and evidence.get('allow_advisory_card_geometry') is not True:raise ValueError('Advisory render needs opted-in source')
    exclusion=overlay_exclusion_box(spec,evidence,c.ROOT)
    plan,resolved,zones=plan_layout(notes['layers'],scene.size,evidence['native_subject_box'],spec.get('placements'),spec.get('edge_padding_ratio'),spec.get('layout_template'),native_exclusion_box=exclusion,allow_advisory_card_geometry=advisory)
    for section in plan:
        if section.get('geometry_advisory'):advisory_issues.append(section['geometry_advisory'])
    canvas=scene.resize((1440,1440),Image.Resampling.LANCZOS).convert('RGBA');subject=[v*1440/scene.width for v in exclusion]
    from layout_spacing import safe_inset
    applied_ratio=plan[0]['edge_padding_ratio_applied'] if plan else spec.get('edge_padding_ratio')
    requested_ratio=spec.get('edge_padding_ratio')
    if (applied_ratio != requested_ratio and
            not (requested_ratio is not None and requested_ratio <= .065 and
                 applied_ratio in (.06,.055,.05) and applied_ratio < requested_ratio)):
        raise ValueError('Applied content inset differs from the requested inset')
    inset=safe_inset((1440,1440),ratio=applied_ratio) if applied_ratio is not None else 0
    logo_path=Path(spec['logo']).resolve();checks=[];text_boxes=[];headings=[];positions=[]
    uniform_ink=UniformCardInk(_uniform_forced_ink(ink_overrides, notes.get('palette',{}).get('logo_color')))

    def text(value,cx,y,width,font_size,override_ink=None,advisory_overlap=False):
        font=c.font(font_size*4,serif=True);draw=ImageDraw.Draw(canvas);mask=Image.new('L',canvas.size);md=ImageDraw.Draw(mask);boxes=[]
        for line in (_dense_wrap(draw,value,font,width*4) if advisory_overlap else c.wrap(draw,value,font,width*4)):
            bb=draw.textbbox((0,0),line,font=font,anchor='lt');xy=(round(cx*4-(bb[2]-bb[0])/2-bb[0]),round(y*4))
            bounds=list(draw.textbbox(xy,line,font=font,anchor='lt'))
            if bounds[0]<inset or bounds[1]<inset or bounds[2]>1440-inset or bounds[3]>1440-inset  :raise ValueError('Surround text exceeds safe geometry: '+value)
            if intersects(bounds,subject):
                if not advisory:raise ValueError('Surround text overlaps actual subject: '+value)
                advisory_issues.append('Text overlaps actual subject: '+value)
            md.text(xy,line,font=font,fill=255,anchor='lt');boxes.append(bounds);text_boxes.append(bounds)
            y+=max(font_size*1.12,(bounds[3]-bounds[1])/4+1)
        check=uniform_ink.add(mask);checks.append(check)
        return boxes,y,None

    logo_placement=None
    if not six_slots:
        candidates=[]
        logo_inks=['#000000']
        for ink in logo_inks:
            mark=c.logo_image(logo_path,ink)
            minimum_width=min(86,mark.width);minimum_height=min(20,mark.height)
            top=inset or 50
            available_height=max(0,int(subject[1]-top-8))
            if available_height<=0:raise ValueError('Top-center logo lacks clear space in unchanged photograph; card-stage extension required')
            mark.thumbnail((216,available_height),Image.Resampling.LANCZOS)
            if mark.width<minimum_width or mark.height<minimum_height:raise ValueError('Top-center logo lacks clear space in unchanged photograph')
            xy=(round((1440-mark.width)/2),top)
            bounds=[*xy,xy[0]+mark.width,xy[1]+mark.height]
            if intersects(bounds,subject):raise ValueError('Top-center logo needs clear space above bottle; card-stage extension required')
            mask=Image.new('L',canvas.size);mask.paste(mark.getchannel('A'),xy)
            candidates.append((mask,bounds))
        logo_mask,logo_bounds=candidates[0];logo_check=uniform_ink.add(logo_mask,threshold=3);checks.append(logo_check)
    for section in plan:
        if section['show_heading']:
            boxes,end,ink=text(section['label'],section['heading_center'],section['heading_y'],section['heading_width'],section['heading_size'],ink_overrides.get('headings',{}).get(section['label']))
            y=round((end+1)*4);cx=section['heading_center']
            rule=[round((cx-10)*4),y,round((cx+10)*4),y]
            if rule[0]<inset or rule[2]>1440-inset or y<inset or y>1440-inset:
                raise ValueError('Category rule exceeds safe geometry')
            if spec.get('protect_packaging') and intersects([rule[0],y-1,rule[2],y+1],subject) and not advisory:
                raise ValueError('Category rule overlaps protected packaging')
            rule_mask=Image.new('L',canvas.size);ImageDraw.Draw(rule_mask).line(tuple(rule),fill=255,width=2)
            checks.append(uniform_ink.add(rule_mask,threshold=3))
            headings.append({'label':section['label'],'zone':section['zone'],'bounds':boxes,'ink':ink,'rule_bounds':rule})
        for item in section['items']:
            if item['note'].get('illustration_kind')=='text_only' and notes['descriptions'].get('card_kind')=='product_details':
                note=item['note'];labels,end,ink=text(note['label'],item['center'],item['baseline'],item['width'],item['font_size'],ink_overrides.get('notes',{}).get(note['id']))
                positions.append({'id':note['id'],'label':note['label'],'tier':section['label'],'zone':section['zone'],'illustration_kind':'text_only','icon_box':None,'reflection_box':None,'text_bounds':labels,'description':notes['descriptions']['notes'][note['id']]['text'],'description_rendered':False})
                continue
            note=item['note'];icon=_scaled_icon(note,item['width'],item['height']);x=round(item['center']*4-icon.width/2);bottom=round(item['baseline']*4);y=bottom-icon.height
            box=[x,y,x+icon.width,bottom];reflection=_reflection(icon);rb=[x,bottom,x+reflection.width,bottom+reflection.height]
            if rb[2]>1440-inset or rb[3]>1440-inset or box[0]<inset or box[1]<inset:raise ValueError('Ingredient/reflection exceeds canvas')
            if intersects(box,subject) or intersects(rb,subject):
                if not advisory:raise ValueError('Ingredient/reflection overlaps bottle')
                advisory_issues.append('Ingredient/reflection overlaps actual subject: '+note['id'])
            canvas.alpha_composite(icon,(x,y));canvas.alpha_composite(reflection,(x,bottom));labels,_,_=text(note['label'],item['center'],item.get('label_y',item['baseline']+2),item['width'],item['font_size'],ink_overrides.get('notes',{}).get(note['id']),item.get('advisory_overlap',False))
            positions.append({'id':note['id'],'label':note['label'],'tier':section['label'],'zone':section['zone'],'icon_box':box,'reflection_box':rb,'text_bounds':labels,'label_size_at_360':item['font_size'],'icon_height_target_at_360':item['height'],'label_overlaps_ingredient_art':item.get('advisory_overlap',False),'visible_alpha_threshold':20,'icon_sha256':sha(c.ROOT/note['png']),'description':notes['descriptions']['notes'][note['id']]['text'],'description_rendered':False})
    if sorted(n['id'] for n in positions)!=sorted(n['id'] for n in all_notes):raise ValueError('Rendered notes incomplete')
    if six_slots:
        from fixed_card_logo import place_card_logo
        mark=c.logo_image(logo_path,'#000000');mark.thumbnail((216,216),Image.Resampling.LANCZOS)
        art=[box for item in positions for box in (item.get('icon_box'),item.get('reflection_box')) if box]
        logo_placement,logo_check,logo_preview,logo_mark=place_card_logo(canvas,uniform_ink,mark,
            protected_boxes=[subject],art_boxes=art,edge_padding_ratio=spec.get('edge_padding_ratio') or .065,
            anchor=spec.get('logo_anchor','auto'))
        logo_bounds=logo_placement['visible_bounds'];checks.append(logo_check)
    uniform_receipt=uniform_ink.paint(canvas)
    for heading in headings:heading['ink']=uniform_receipt['ink']
    record={'allow_advisory_card_geometry':advisory,'advisory_geometry_issues':advisory_issues,'design_revision':'r67-fixed-template' if spec.get('layout_template') else 'r66-uniform-text','text_ink':uniform_receipt['ink'],'uniform_ink':uniform_receipt,'layout_version':VERSION,'profile':'square','prototype_only':False,'approved_for_delivery':False,'review_required':True,
            'canvas':[1440,1440],'safe_inset_px':inset,'edge_padding_ratio':applied_ratio,'requested_edge_padding_ratio':spec.get('edge_padding_ratio'),'content_reflow':plan[0]['content_reflow'] if plan else None,'scene_sha256':sha(source),'master_sha256':sha(source),'card_scene_sha256':evidence['card_scene_sha256'],
            'source_receipt_path':evidence['source_receipt_path'],'source_receipt_sha256':evidence['source_receipt_sha256'],
            'source_asset_id':spec['source_asset_id'],'source_photo_role':spec['source_role'],'photo_variant':spec['variant'],'job':spec['job'],
            'background':{'mode':'original','radius_native':0,'opaque_fill':False,'tint':None},'logo_anchor':'top-center','logo_bounds':logo_bounds,'logo_sha256':sha(logo_path),
            'layout_template':spec.get('layout_template'),'note_count':len(positions),'complete_list':True,'notes':positions,'group_headings':headings,'text_bounds':text_boxes,'contrast_checks':checks,
            'placements':[{k:v for k,v in item.items() if k!='notes'} for item in resolved],'zones_at_360':zones,
            'scent_key':spec.get('scent_key'),'notes_product':spec.get('notes_product',notes.get('notes_product',notes.get('product'))),
            'sensory_descriptions':notes['descriptions'],'notes_spec_sha256':sha(note_path),'renderer_sha256':sha(__file__),
            'shared_ingredient_renderer_sha256':sha(Path(__file__).with_name('scent_card_blur.py')),'spec_sha256':sha(spec_path),
            'limitations':['Exact-file native and360px independent visual QA required; raw glyph contrast remains honestly recorded.']}
    if six_slots:record.update(logo_anchor=logo_placement['anchor'],logo_placement=logo_placement,design_revision='r81-six-fixed-slots')
    if spec.get('protect_packaging'):
        record.update(overlay_exclusion_kind='primary_object_and_contact' if evidence.get('primary_object_framing') else 'complete_bottle_and_packaging',overlay_exclusion_box=subject,measured_product_box=[v*1440/scene.width for v in evidence['native_subject_box']])
    if notes['descriptions'].get('card_kind')=='product_details':
        from product_details import FIELDS
        record.update({k:notes['descriptions'][k] for k in FIELDS})
        record['product_detail_facts']=record.pop('sensory_descriptions')
        record.pop('scent_key',None);record.pop('notes_product',None)
    if ink_overrides:record.update(scent_card_ink_overrides=ink_overrides,ink_binding=ink_binding)
    if preflight:return record
    output.mkdir(parents=True);(output/'notes').mkdir();path=output/'notes'/'square.png';canvas.convert('RGB').save(path)
    canvas.convert('RGB').resize((360,360),Image.Resampling.LANCZOS).save(output/'notes'/'square-360.png')
    if six_slots:
        from fixed_logo_slots import write_slot_review
        preview=write_slot_review(logo_preview,logo_mark,'square',logo_placement,output/'logo-six-slots.jpg')
        logo_placement['review_artifact']={'path':str(preview),'sha256':sha(preview),'purpose':'Diagnostic only, not delivery artwork'}
    record.update(path=str(path),sha256=sha(path));(output/'notes-layouts.json').write_text(json.dumps([record],ensure_ascii=False,indent=2)+'\n')
    return path


def render(spec_path,preflight=False):
    from scent_card_variants import read_ink_json, validate_ink_spec
    spec=read_ink_json(spec_path)
    validate_ink_spec(spec,Path(spec_path).resolve())
    if not preflight:  # building, either branch; preflight replays of existing cards are checked at delivery
        import identity_gate  # AGENTS r140: a print-marked master is carded only by the gated first-try exporter
        identity_gate.refuse_marked_master((spec.get('source') or {}).get('sha256'),'the surround scent-card builder',c.ROOT)
    if 'source_receipt' in spec:return _render_dynamic(spec_path,preflight)
    if preflight:raise ValueError('Production preflight requires a bound source receipt')
    return _legacy_render(spec_path)


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('spec');parser.add_argument('--preflight',action='store_true')
    args=parser.parse_args();result=render(args.spec,args.preflight)
    print(json.dumps(result,ensure_ascii=False,indent=2) if isinstance(result,dict) else result)

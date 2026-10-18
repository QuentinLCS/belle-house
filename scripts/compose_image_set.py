#!/usr/bin/env python3
"""Build branded crop families plus responsive complete scent cards from clean sources."""
import brand_logos
from layout_spacing import EDGE_INSET_RATIO
import argparse
import json
import math
from pathlib import Path
from PIL import Image, ImageOps, ImageDraw, ImageFont, ImageStat, ImageColor, ImageFilter, ImageChops
from export_media import build_plan, execute, sha, geometry, profile_target, image_crop_frame
import portrait_quality
ROOT = Path(__file__).resolve().parents[1]
FONT = Path('/System/Library/Fonts/Supplemental')
DISPLAY_FONT = json.loads((ROOT/'config/workflow.json').read_text())['category_roundups']['display_font']
DISPLAY_FONT_ROOT = ROOT
ALL_PROFILES = json.loads((ROOT/'config/export-profiles.json').read_text())['profiles']
PROFILES = {n:p for n,p in ALL_PROFILES.items() if not p.get('optional')}

def notes_photo(s, base, policy):
    source=(base/s.get('notes_source',s.get('studio_source',''))).resolve()
    pairing=s.get('notes_photo_variant')
    if s.get('scent_card_layout_version') == 'square-blur-r1':
        from scent_card_extension import load_extension
        if not s.get('notes_extension_receipt') or not s.get('notes_source_sha256'):
            raise ValueError('Square blur cards require exact source and extension evidence')
        _, extension = load_extension((base/s['notes_extension_receipt']).resolve(), source)
        if sha(source) != s['notes_source_sha256']:
            raise ValueError('Square blur card source bytes changed')
        for source_key, receipt_key in [('notes_source_asset_id','source_asset_id'),
                                       ('notes_source_photo_role','source_role'),
                                       ('notes_photo_variant','variant'), ('job','job')]:
            if not s.get(source_key) or s[source_key] != extension.get(receipt_key):
                raise ValueError('Square blur extension identity differs: ' + source_key)
        if s['notes_source_photo_role'] not in {'hero','studio','extra','studio_alt','studio_fifth'}:
            raise ValueError('Unsupported source photograph role')
        return source
    if pairing:
        if not policy.get('photo_pairing_choices') or pairing not in {'context','studio'}:
            raise ValueError('Unsupported scent-card photo pairing')
        if not s.get('notes_source_sha256') or not s.get('notes_subject_box'):
            raise ValueError('Photo pairing needs the exact source hash and inspected bottle bounds')
        match=s.get('paired_photo_bindings',{}).get(pairing,{})
        if match.get('sha256')!=sha(source) or (base/match.get('path','')).resolve()!=source:
            raise ValueError('Photo pairing must match the current source binding')
    elif policy.get('distinct_photo_required'):
        if not s.get('notes_source'):raise ValueError('A distinct notes_source is required; do not reuse hero/studio')
        other=s.get('paired_photo_sources',[]) or [a['source'] for a in s.get('assets',[]) if a['id'] in {'hero','studio'}]
        if len(other)<2:raise ValueError('Bind both hero and studio sources to check the distinct notes photo')
        if sha(source) in {sha((base/p).resolve()) for p in other}:raise ValueError('Notes photograph must differ from both hero and studio')
    if s.get('notes_source_sha256') and sha(source)!=s['notes_source_sha256']:raise ValueError('Notes photo bytes changed')
    return source


def image_policy():
    """Root-owned activation of the bound request chain (config image_qa_policy)."""
    return json.loads((ROOT/'config/workflow.json').read_text()).get('image_qa_policy',{})


def legacy_masters(policy):
    """(job, master, source photograph) the root registered as legacy; never inferred from missing fields."""
    import image_qa
    path=policy.get('legacy_registry')
    if not path:return set()
    p=(ROOT/path).resolve()
    if not p.is_file() or (policy.get('legacy_registry_sha256') and sha(p)!=policy['legacy_registry_sha256']):
        raise ValueError('Legacy image registry is missing or changed since the root activated it')
    return image_qa.legacy_master_sources(json.loads(p.read_text()).get('entries',[]))


def photo_provenance(base, source, role, contract=None, binding=None, policy=None, job=None):
    """Validate the evidence chain of one generated master before deriving anything from it.

    A request binding proves master -> request -> contract consistency (attested tool input,
    not proof of invocation). A bare contract is legacy (r2) and is still fully validated.
    Once the root enables image_qa_policy.enforce, a master without a bound r3 request is
    accepted only when the pinned registry authorizes that exact master for the spec's job
    and this source photograph (hero, studio or extra).
    """
    from image_set_direction import validate_scene_contract,ASSET_CONTRACT_ROLE
    import image_request
    policy=image_policy() if policy is None else policy
    source=Path(source).resolve();actual=sha(source);expected=ASSET_CONTRACT_ROLE.get(role)
    import identity_gate  # AGENTS r140: compose_image_set and its card builders carry no identity gate, bound or not
    identity_gate.refuse_marked_master(actual,'compose_image_set',ROOT)
    contract=(base/contract).resolve() if contract else None
    if binding:
        chain=image_request.verify_chain((base/binding).resolve(),root=ROOT,master_path=source,expected_master_sha256=actual)
        import identity_gate  # AGENTS r140: compose_image_set carries no identity gate
        identity_gate.refuse_ungated_route(chain.get('contract') or {},'compose_image_set')
        if contract and contract!=(ROOT/chain['contract_path']).resolve():raise ValueError(f'{role}: scene contract differs from the bound request')
        if expected and chain['role']!=expected:raise ValueError(f'{role}: bound request is for the {chain["role"]} photograph')
        if policy.get('enforce') and not job:raise ValueError(f'{role}: name the spec "job" so bound masters can be checked against it')
        if job and chain['job']!=job:raise ValueError(f'{role}: bound request belongs to job {chain["job"]}, not {job}')
        from photo_set import accepts_contract
        if not accepts_contract(policy, chain['contract_revision']):raise ValueError(f'{role}: contract revision is not current')
        record = {'role':role,'mode':'request_bound','master_sha256':actual,'request_id':chain['request_id'],
                'binding_path':chain['binding_path'],'binding_sha256':chain['binding_sha256'],
                'contract_path':chain['contract_path'],'contract_sha256':chain['contract_sha256'],'proof_level':chain['proof_level']}
        if chain['contract'].get('product_type') == 'jewelry':
            record['product_type'] = 'jewelry'
        if chain['contract'].get('product_type') == 'handbag':
            record['product_type'] = 'handbag'
        from photo_set import workflow_fields
        record.update(workflow_fields(chain['contract']))
        return record
    record={'role':role,'master_sha256':actual}
    if contract:
        d=validate_scene_contract(contract,root=ROOT,check_week=False)
        if d.get('revision') in {'scene-contract-r3','scene-contract-r4','scene-contract-r5'}:raise ValueError(f'{role}: a scene-contract-r3 master needs its generation binding')
        if expected and d.get('role') and d['role']!=expected:raise ValueError(f'{role}: scene contract is for the {d["role"]} photograph')
        record.update(mode='legacy_contract',contract_path=str(contract),contract_sha256=sha(contract))
    else:record['mode']='unbound'
    if policy.get('enforce'):
        # A retained historical master may get new deterministic derivatives, but only for the
        # job and source photograph the pinned registry authorizes it for; no request is invented.
        if not job:raise ValueError(f'{role}: name the spec "job" so legacy masters can be checked against it')
        if (job,actual,expected) not in legacy_masters(policy):
            raise ValueError(f'{role}: new product photographs require a bound scene-contract-r3 request (scripts/image_request.py)')
        record['legacy_registry_authorized']=True
    return record


def font(size, bold=False, serif=False):
    if serif:
        f=ImageFont.truetype(str(DISPLAY_FONT_ROOT/DISPLAY_FONT['path']),round(size));f.set_variation_by_axes([600]);return f
    return ImageFont.truetype(str(FONT/('Arial Bold.ttf' if bold else 'Arial.ttf')), round(size))


def logo_image(path, color=None):
    # Pure monochrome ink; transparency carries only the original mark's edges.
    color = (color or '#000000').upper()
    if color not in {'#000000', '#FFFFFF'}:
        raise ValueError('Belle House logo must be pure black or white')
    with Image.open(path) as im:
        if 'A' in im.getbands():
            alpha = im.getchannel('A')
        else:
            # The supplied JPEG paper is mostly 254, not 255. Inverting it
            # leaves a visible rectangular film. Remove paper/compression haze
            # and make the dark ink opaque, retaining antialiased edge coverage.
            alpha = ImageOps.grayscale(im).point(
                lambda value: max(0, min(255, round((240-value)*255/180))))
        bbox = alpha.getbbox()
        if not bbox: raise ValueError('Empty supplied logo')
        logo = Image.new('RGBA', alpha.crop(bbox).size, color)
        logo.putalpha(alpha.crop(bbox))
        return logo


def paste_logo(canvas, logo, x, y, width):
    layer = logo.copy(); layer.thumbnail((round(width), round(width)), Image.Resampling.LANCZOS)
    canvas.alpha_composite(layer, (round(x), round(y)))
    return [round(x), round(y), round(x)+layer.width, round(y)+layer.height]



from fixed_logo_slots import photo_logo_overlay, select_photo_logo, write_slot_review


def prepare_photo_logos(plan, assets, logo, overlays, default_anchor='auto', default_padding=EDGE_INSET_RATIO):
    """Build source-bound overlays after crop geometry is known, before export execution."""
    specs={a['id']:a for a in assets};receipts={};logo_hash=sha(logo)
    for entry in plan['exports']:
        asset=specs[entry['asset_id']];g=entry['geometry']
        frame=image_crop_frame(entry['source'],g)
        sw,sh=entry['source_info']['size'];cx,cy,cr,cb=g['crop_box_pixels']
        sx,sy=frame.width/(cr-cx),frame.height/(cb-cy)
        source_boxes=[]
        if g.get('subject_centering',{}).get('source_box_pixels'):
            source_boxes.append(g['subject_centering']['source_box_pixels'])
            if g.get('primary_object_framing'):source_boxes.append(g['primary_object_framing']['primary_contact_box_pixels'])
        for b in asset.get('logo_exclusion_boxes',[]):
            if (len(b)!=4 or any(not math.isfinite(v) or not 0<=v<=1 for v in b)
                    or b[0]>=b[2] or b[1]>=b[3]):
                raise ValueError('Logo exclusions must be inspected normalized source bounds')
            source_boxes.append([b[0]*sw,b[1]*sh,b[2]*sw,b[3]*sh])
        boxes=[[(b[0]-cx)*sx,(b[1]-cy)*sy,(b[2]-cx)*sx,(b[3]-cy)*sy] for b in source_boxes]
        color=asset.get('logo_color') or '#000000'
        layer,receipt=select_photo_logo(frame,logo_image(logo,color),entry['profile'],
            anchor=asset.get('logo_anchor',default_anchor),color=color,
            edge_padding_ratio=asset.get('edge_padding_ratio',default_padding),exclusion_boxes=boxes)
        review_path=write_slot_review(frame,logo_image(logo,color),entry['profile'],receipt,overlays/f'{entry["asset_id"]}-{entry["profile"]}-six-slots.jpg')
        receipt['review_artifact']={'path':str(review_path),'sha256':sha(review_path),'purpose':'Diagnostic six fixed slots; never delivery artwork'}
        op=overlays/f'{entry["asset_id"]}-{entry["profile"]}.png';layer.save(op)
        asset.setdefault('overlays',{})[entry['profile']]={'path':str(op),'spacing':receipt}
        receipts[(entry['asset_id'],entry['profile'])]={**receipt,'source_sha256':entry['source_sha256'],
            'logo_sha256':logo_hash,'overlay_sha256':sha(op),'geometry':g,
            'source_exclusion_boxes_pixels':source_boxes}
    if sha(logo)!=logo_hash:
        raise ValueError('Logo source changed during placement')
    return receipts


def wrap(draw, value, f, max_width):
    lines = ['']
    for word in value.split():
        trial = (lines[-1]+' '+word).strip()
        if draw.textlength(trial, font=f) <= max_width: lines[-1] = trial
        else:
            if not lines[-1]: raise ValueError('Unbreakable label too wide: '+value)
            lines.append(word)
    if any(draw.textlength(line, font=f)>max_width for line in lines): raise ValueError(f'Label too wide: {value}, width {max_width}')
    return lines


def photo_panel(scene, size, subject_box=None):
    """Exact-ratio photographic crop for arbitrary card panel dimensions."""
    sw,sh=scene.size;w,h=size;ratio=w/h
    cx=((subject_box[0]+subject_box[2])/2*sw) if subject_box else sw/2
    cw=min(sw,sh*ratio,2*cx,2*(sw-cx));ch=cw/ratio
    cy=((subject_box[1]+subject_box[3])/2*sh) if subject_box else sh/2
    x=cx-cw/2;y=min(max(cy-ch/2,0),sh-ch)
    if subject_box and not (x<=subject_box[0]*sw and subject_box[2]*sw<=x+cw and
                            y<=subject_box[1]*sh and subject_box[3]*sh<=y+ch):
        raise ValueError('Scent-card photo panel would crop the bottle; choose another panel/source')
    box=(max(0,x),max(0,y),min(sw,x+cw),min(sh,y+ch))
    return scene.resize(size,Image.Resampling.LANCZOS,box=box),{'crop_box_pixels':list(box),'output_size':list(size),'fit':'crop','stretched':False}


def scent_identity(card, title, label, x, y, width, ink, muted, title_size, unit=1):
    """One vertical hierarchy: authentic brand, name, then separate variant."""
    brand, subtitle = brand_logos.split_label(label)
    d=ImageDraw.Draw(card); logo_h=round(24*unit); gap=round(7*unit)
    logo_ink='#FFFFFF' if sum(ImageColor.getrgb(ink))>384 else '#000000'
    receipt=brand_logos.paste(card,brand,(x,y,min(width,250*unit),logo_h),logo_ink,align='left')
    name_y=y+logo_h+gap; size=round(title_size)
    while d.textlength(title,font=font(size,serif=True))>width and size>20*unit:size-=1
    if d.textlength(title,font=font(size,serif=True))>width:raise ValueError('Perfume name exceeds identity column')
    nf=font(size,serif=True);d.text((x,name_y),title,font=nf,fill=ink,anchor='lt')
    nb=list(d.textbbox((x,name_y),title,font=nf,anchor='lt'))
    sy=nb[3]+max(4,round(6*unit)); sb=None
    if subtitle:
        sf=font(21*unit)
        if d.textlength(subtitle,font=sf)>width:raise ValueError('Perfume subtitle exceeds identity column')
        d.text((x,sy),subtitle,font=sf,fill=muted,anchor='lt');sb=list(d.textbbox((x,sy),subtitle,font=sf,anchor='lt'))
    return receipt, {'order':['brand','name','subtitle'],'brand_bounds':receipt['bounds'],'name_bounds':nb,'subtitle_bounds':sb,'name':title,'subtitle':subtitle}, (sb[3] if sb else nb[3])


def scent_card(scene_path, logo_path, layers, size, output, title, subtitle, palette=None, subject_box=None, descriptions=None, layout_version=None, extension_path=None, edge_padding_ratio=None, ink_overrides=None, ink_binding=None, layout_template=None, logo_placement_revision=None, allow_advisory_card_geometry=False):
    if output is not None:  # building; read-only replays (output None) are checked at delivery
        import identity_gate  # AGENTS r140: a print-marked master is carded only by the gated first-try exporter
        identity_gate.refuse_marked_master(sha(Path(scene_path).resolve()), 'compose_image_set', ROOT)
    if (ink_overrides is not None or ink_binding is not None) and layout_version != "square-blur-r1":
        raise ValueError("Ink overrides are unsupported on older scent-card render paths")
    if layout_version not in (None, "legacy", "responsive-r1", "square-blur-r1"):
        raise ValueError("Unknown scent_card_layout_version: " + str(layout_version))
    if layout_version == "square-blur-r1":
        from scent_card_blur import render
        return render(scene_path, logo_path, layers, size, output, title, subtitle,
                      palette, subject_box, descriptions, extension_path, edge_padding_ratio, ink_overrides, ink_binding, layout_template, logo_placement_revision, allow_advisory_card_geometry)
    if layout_version == "responsive-r1":
        from scent_card_responsive import render
        return render(scene_path, logo_path, layers, size, output, title, subtitle, palette, subject_box, descriptions)
    # Copy is researched before rendering, never inferred from ingredient names.
    if descriptions:
        expected={n['id'] for layer in layers for n in layer['notes']}
        if set(descriptions.get('notes',{})) != expected:
            raise ValueError('Sensory descriptions must cover the exact complete note list')
        for item in [descriptions.get('summary',{}), *descriptions['notes'].values()]:
            if not item.get('text') or not item.get('source_url') or item.get('basis') not in {'brand_product','general_note'}:
                raise ValueError('Sensory copy requires text, source URL and explicit evidence basis')
    w,h=size; u=w/1440; vertical=h/w>1.1
    # Lists of 16+ notes use the compact fixed-pitch grid; sparse cards retain
    # their existing layout. Never stretch row spacing or omit notes.
    note_count=sum(len(layer['notes']) for layer in layers)
    dense=note_count>9
    exhaustive=note_count>=16
    with Image.open(scene_path) as im: scene=im.convert('RGB')
    palette=palette or {}
    card=Image.new('RGBA',(w,h),palette.get('background','#F2EEEB'));d=ImageDraw.Draw(card)
    ink=palette.get('ink','#332B36'); muted=palette.get('muted','#68596B'); rule=palette.get('rule','#C1B1C3')
    logo=logo_image(logo_path,palette.get('logo_color'))
    if vertical:
        story=h/w>1.65
        photo_h=round(h*(.24 if exhaustive else (.36 if story else (.37 if h/w<1.3 else .42))))
        taller_panel=False
        if subject_box:
            cx=(subject_box[0]+subject_box[2])/2*scene.width
            max_width=2*min(cx,scene.width-cx)
            minimum=math.ceil(w*(subject_box[3]-subject_box[1])*scene.height/max_width)+round(w*.025)
            taller_panel=minimum>photo_h
            photo_h=max(photo_h,minimum)
        # Keep actual cap and scent arrangement in the photo band; not a crop of a finished card.
        photo,panel_geometry=photo_panel(scene,(w,photo_h),subject_box)
        card.paste(photo,(0,0)); margin=round(w*.065)
        paste_logo(card,logo,margin,round(h*(.145 if story else .055)),round(w*.18))
        # Quiet full-width strip below the photograph gives type a stable background.
        title_y=photo_h+round((20 if taller_panel else 38)*u)
        brand_receipt,identity,identity_bottom=scent_identity(card,title,subtitle,margin,title_y,w-2*margin,ink,muted,38*u,u)
        left=margin;right=w-margin;top_y=identity_bottom+round(28*u);bottom=h-round(h*.20 if story else (35 if taller_panel else 65)*u)
        cols=4 if dense else 3; max_icon=round(140*u);label_size=31*u;secondary_size=22*u;head_size=27*u
    else:
        photo_w=round(w*((.35 if dense else .43) if w/h<1.4 else .40))
        # This mark sits on the card panel, not the dark photograph. Select
        # monochrome ink from that panel independently of photo branding.
        panel_rgb=ImageColor.getrgb(palette.get('background','#F2EEEB'))
        logo=logo_image(logo_path,'#000000' if sum(panel_rgb)>384 else '#FFFFFF')
        if subject_box:
            photo_w=max(photo_w,math.ceil(h*(subject_box[2]-subject_box[0])*scene.width/scene.height)+2)
        # Narrow photographic panel prioritizes the bottle, while full scent list is adjacent.
        photo,panel_geometry=photo_panel(scene,(photo_w,h),subject_box)
        card.paste(photo,(0,0));margin=round(min(w,h)*.045)
        left=photo_w+margin;right=w-margin
        lw=round(min(w,h)*.16);paste_logo(card,logo,left,margin,lw)
        title_y=margin+round(min(w,h)*.11)
        title_size=min(52,w*.034)
        brand_receipt,identity,identity_bottom=scent_identity(card,title,subtitle,left,title_y,right-left,ink,muted,title_size)
        top_y=identity_bottom+28;bottom=h-55
        narrow=w/h<1.4
        cols=(4 if dense else 3) if narrow else (6 if dense else 5)
        max_icon=115 if narrow else 160;label_size=26 if narrow else 30;secondary_size=19 if narrow else 23;head_size=25 if narrow else 29
    sensory_bounds=[]
    if descriptions:
        fs=round(24*u) if vertical else 24
        for line in wrap(d,descriptions['summary']['text'],font(fs,True),right-left):
            sensory_bounds.append(list(d.textbbox((left,top_y),line,font=font(fs,True))))
            d.text((left,top_y),line,font=font(fs,True),fill=ink)
            top_y+=round(fs*1.3)
        top_y+=round(22*u) if vertical else 22
    if exhaustive:
        # Exhaustive official lists use a deliberate compact, fixed-pitch grid.
        # Never omit disclosed notes or redistribute sparse lists.
        cols=(5 if vertical else 4) if w/h<1.4 else 6
        label_size=22*u if vertical else 21
        secondary_size=17*u if vertical else 17
        head_size=22*u if vertical else 22
        if vertical and not story: bottom=h-round(32*u)
    available=bottom-top_y; rows=sum(math.ceil(len(layer['notes'])/cols) for layer in layers)
    heading=round(head_size*2.1);gap=round(head_size*.65)
    # A sparse pyramid must not stretch to fill its panel. The same profile has
    # the same icon/text slots and row pitch, whatever its note count.
    icon_h=round(60*u) if vertical else (85 if w/h<1.4 else 100)
    row_h=round(160*u) if vertical else (195 if w/h<1.4 else 230)
    if len(layers)>=4 and not exhaustive:
        # A separate group of disclosed, unlayered notes must not be forced
        # into an invented pyramid. Give four-section cards a fixed compact pitch.
        icon_h=round(50*u) if vertical else 70
        row_h=round(140*u) if vertical else (180 if w/h<1.4 else 165)
    if exhaustive:
        icon_h=round(30*u) if vertical else 30
        row_h=round(115*u) if vertical else 112
        heading=round(40*u) if vertical else 40
        gap=round(12*u) if vertical else 12
    if len(layers)*heading+max(0,len(layers)-1)*gap+rows*row_h>available:
        raise ValueError(f'Note list exceeds fixed spacing for {w}x{h}: {rows} rows need {len(layers)*heading+max(0,len(layers)-1)*gap+rows*row_h}, available {available}; use a deliberate layout')
    col_w=(right-left)/cols
    positioned=[]; y=top_y
    for layer in layers:
        if d.textlength(layer['label'],font=font(head_size,True))>right-left:raise ValueError(f'Section heading too wide: {layer["label"]}, width {right-left}')
        d.text((left,y),layer['label'],font=font(head_size,True),fill=ink)
        d.line((left,y+heading*.72,right,y+heading*.72),fill=rule,width=1)
        y+=heading
        for i,note in enumerate(layer['notes']):
            x=round(left+(i%cols)*col_w);ny=round(y+(i//cols)*row_h)
            with Image.open(ROOT/note['png']) as icon:
                tile=icon.convert('RGBA');tile.thumbnail((round(col_w*.75),icon_h),Image.Resampling.LANCZOS)
            card.alpha_composite(tile,(x,ny+(icon_h-tile.height)//2))
            ly=ny+icon_h+8; all_bounds=[]
            secondary=descriptions['notes'][note['id']]['text'] if descriptions else note['english']
            for text,size_,bold,color in [(note['label'],label_size,True,ink),(secondary,secondary_size,False,muted)]:
                f=font(size_,bold)
                for line in wrap(d,text,f,col_w-14):
                    bounds=d.textbbox((x,ly),line,font=f)
                    if bounds[2]>right+1 or bounds[3]>min(bottom,ny+row_h)+1: raise ValueError(f'Note text overflows: {note["id"]} bounds={bounds} right={right} bottom={min(bottom,ny+row_h)} text={text}')
                    d.text((x,ly),line,font=f,fill=color);all_bounds.append(list(bounds));ly+=round(size_*1.18)
            positioned.append({'id':note['id'],'tier':layer['label'],'description':secondary if descriptions else None,'icon_box':[x,ny,x+tile.width,ny+icon_h],'text_bounds':all_bounds})
        y+=math.ceil(len(layer['notes'])/cols)*row_h+gap
    expected=[n['id'] for l in layers for n in l['notes']]
    if [n['id'] for n in positioned]!=expected:raise ValueError('Missing or reordered scent notes')
    card.convert('RGB').save(output)
    return {'canvas':size,'notes':positioned,'note_count':len(positioned),'complete_list':True,
            'identity_layout':identity,'footer':None,'spacing':{'mode':'fixed_per_profile','row_height':row_h,'section_gap':gap,'heading_height':heading,'icon_height':icon_h},'sensory_descriptions':descriptions,'brand_logo':brand_receipt,'sensory_bounds':sensory_bounds,'photo_geometry':panel_geometry,'scene_sha256':sha(scene_path),'logo_sha256':sha(logo_path),
            'icon_sha256':{n['id']:sha(ROOT/n['png']) for l in layers for n in l['notes']},
            'sha256':sha(output),'review_required':True,'approved_for_delivery':False}


def celebrity_blur_support(frame, start, end, maximum, power, protected_bounds, radius):
    """Blur only original photograph pixels; never tint or blur the face/content."""
    w,h=frame.size
    mask=Image.new('L',(w,h));draw=ImageDraw.Draw(mask)
    for y in range(start,h):
        draw.line((0,y,w,y),fill=round(maximum*min(1,(y-start)/max(1,end-start))**power))
    if protected_bounds:
        # A padded zero-blur core preserves native face detail. Feather only
        # outside that core so the transition cannot soften the inspected face.
        margin=round(min(w,h)*.02)
        x1,y1,x2,y2=protected_bounds
        if not (0<=x1<x2<=w and 0<=y1<y2<=h):
            raise ValueError('Inspected portrait protection bounds are outside the cropped frame')
        core=[max(0,x1-margin),max(0,y1-margin),min(w,x2+margin),min(h,y2+margin)]
        exclusion=Image.new('L',(w,h),255)
        ImageDraw.Draw(exclusion).rectangle(core,fill=0)
        exclusion=exclusion.filter(ImageFilter.GaussianBlur(max(1,margin/2)))
        ImageDraw.Draw(exclusion).rectangle(core,fill=0)
        mask=ImageChops.multiply(mask,exclusion)
    if mask.getbbox() is None:
        raise ValueError('Photographic blur has no visible area outside the protected portrait region')
    support=frame.convert('RGBA').filter(ImageFilter.GaussianBlur(radius))
    support.putalpha(mask)
    return support,mask


def celebrity_overlay(spec, profile, bottle_path, logo_path, output, portrait_frame=None):
    """Reflow the separate product, names and logo; never crop a finished card."""
    logo_revision=spec.get('logo_placement_revision')
    if logo_revision not in (None,'six-fixed-slots-r1'):raise ValueError('Unknown celebrity logo placement revision')
    six_slots=logo_revision=='six-fixed-slots-r1'
    if six_slots and not portrait_frame:raise ValueError('Fixed celebrity slots require authenticated actual portrait crop')
    w,h=profile_target(spec.get('portrait',{}),profile,PROFILES); layout=spec['layouts'][profile]
    layer=Image.new('RGBA',(w,h)); d=ImageDraw.Draw(layer)
    contrast=spec.get('contrast',{})
    tone=contrast.get('mode','dark')
    if tone not in {'dark','light'}:raise ValueError('Resolve celebrity ink mode before composing')
    ink='#000000' if tone=='light' else '#FFFFFF'
    rgb=(255,255,255) if tone=='light' else (0,0,0)
    start=round(h*layout.get('gradient_start',contrast.get('start',.36)))
    end=round(h*contrast.get('end',1))
    maximum=contrast.get('max_alpha',220);power=contrast.get('power',.75)
    if not 0<=start<end<=h or not 0<=maximum<=255 or power<=0:
        raise ValueError('Invalid photographic support transition geometry or opacity')
    version=spec.get('celebrity_layout_version','photographic-blur-r1')
    blur_receipt=None
    if version=='photographic-blur-r1':
        if not portrait_frame or portrait_frame['image'].size!=(w,h):
            raise ValueError('Photographic blur requires the exact inspected portrait crop')
        radius=min(w,h)*contrast.get('blur_radius_ratio',.024)
        if not 0<radius<=min(w,h)*.10:raise ValueError('Invalid photographic blur radius')
        layer,mask=celebrity_blur_support(portrait_frame['image'],start,end,maximum,power,
                                          portrait_frame['protected_bounds'],radius)
        import hashlib
        blur_receipt={'revision':version,'source_sha256':portrait_frame['source_sha256'],
                      'crop_geometry':portrait_frame['geometry'],'radius_px':radius,
                      'protected_bounds':portrait_frame['protected_bounds'],
                      'protection_basis':'Inspected portrait protected_box; may include face and additional portrait regions',
                      'mask_sha256':hashlib.sha256(mask.tobytes()).hexdigest(),
                      'tint_added':False,'protected_region_blurred':False}
    elif version=='legacy-gradient-r1':
        for y in range(start,h):
            alpha=round(maximum*min(1,(y-start)/max(1,end-start))**power)
            d.line((0,y,w,y),fill=(*rgb,alpha))
    else:raise ValueError('Unknown celebrity_layout_version: '+str(version))
    gradient=layer
    layer=Image.new('RGBA',(w,h));d=ImageDraw.Draw(layer)
    bottle=Image.open(bottle_path).convert('RGBA')
    # Ignore isolated alpha=1 extraction noise when finding the crop, preserving
    # the generated alpha values inside the subject rectangle.
    bbox=bottle.getchannel('A').point(lambda v:255 if v>1 else 0).getbbox()
    if not bbox:raise ValueError('Empty bottle cutout')
    bottle=bottle.crop(bbox)
    bx,by,bw,bh=layout['bottle']
    bottle.thumbnail((round(bw*w),round(bh*h)),Image.Resampling.LANCZOS)
    mark=logo_image(logo_path,ink)
    lx,ly,lw=layout['logo']
    mark.thumbnail((round(lw*w),round(lw*w)),Image.Resampling.LANCZOS)
    lx,ly=round(lx*w),round(ly*h)
    visible=lambda im:im.getchannel('A').point(lambda v:255 if v>1 else 0).getbbox()
    mb=visible(mark);bb=visible(bottle)
    if not mb or not bb:raise ValueError('Empty resized logo or bottle')
    logo_bottom=ly+mb[3]
    # Use visible alpha edges, not PNG padding or a separately guessed y value.
    # The old bottle y coordinate stays readable in historical specs only.
    bx,by=round(bx*w),logo_bottom-bb[3]
    layer.alpha_composite(bottle,(bx,by))
    original_logo=Image.new('RGBA',(w,h));original_logo.alpha_composite(mark,(lx,ly))
    if not six_slots:layer.alpha_composite(mark,(lx,ly))
    bounds={'bottle':[bx+bb[0],by+bb[1],bx+bb[2],by+bb[3]],
            'logo':[lx+mb[0],ly+mb[1],lx+mb[2],logo_bottom]}
    layout={k:list(v) if isinstance(v,list) else v for k,v in layout.items()}
    product_top=min(layout['perfume'][1],layout['brand'][1])
    layout['brand'][1]=product_top
    layout['perfume'][1]=product_top+(layout['brand'][3]*1.2*min(w,h)+9)/h
    for key,value,bold in [('person',spec['person'],True),('brand',spec['brand'],False),('perfume',spec['perfume'],False)]:
        if key=='brand':
            x,y,width,size=layout[key]
            brand_receipt=brand_logos.paste(layer,value,(x*w,y*h,width*w,size*min(w,h)*1.2),ink,align='left')
            bounds[key]=brand_receipt['bounds']
            continue
        x,y,width,size=layout[key]; f=font(size*min(w,h),bold=bold,serif=key=='perfume')
        while d.textlength(value,font=f)>width*w and f.size>14:
            f=font(f.size-1,bold=bold,serif=key=='perfume')
        if d.textlength(value,font=f)>width*w:raise ValueError('Celebrity title overflows')
        xy=(round(x*w),round(y*h));d.text(xy,value,font=f,fill=ink)
        bounds[key]=list(d.textbbox(xy,value,font=f))
    subtitle=spec.get('subtitle','')
    if subtitle:
        f=font(layout['perfume'][3]*min(w,h)*.65);x=round(layout['perfume'][0]*w);y=bounds['perfume'][3]+8
        if d.textlength(subtitle,font=f)>layout['perfume'][2]*w:raise ValueError('Celebrity subtitle overflows')
        d.text((x,y),subtitle,font=f,fill=ink,anchor='lt');bounds['subtitle']=list(d.textbbox((x,y),subtitle,font=f,anchor='lt'))
    for key,box in bounds.items():
        if box[0]<0 or box[1]<0 or box[2]>w or box[3]>h:
            raise ValueError(f'{profile}: {key} outside canvas')
    def overlap(a,b):return a[0]<b[2] and a[2]>b[0] and a[1]<b[3] and a[3]>b[1]
    keys=list(bounds)
    for i,a in enumerate(keys):
        for b in keys[i+1:]:
            if overlap(bounds[a],bounds[b]):raise ValueError(f'{profile}: {a} overlaps {b}')
    # Reflow content as one unit into the safe area, preserving its hierarchy and
    # bottle/logo baseline. The photographic support stays in portrait coordinates.
    from layout_spacing import safe_bounds
    safe=safe_bounds((w,h),profile=='story')
    union=[min(b[0] for b in bounds.values()),min(b[1] for b in bounds.values()),
           max(b[2] for b in bounds.values()),max(b[3] for b in bounds.values())]
    scale=min(1,(safe[2]-safe[0])/(union[2]-union[0]),(safe[3]-safe[1])/(union[3]-union[1]))
    cw,ch=round((union[2]-union[0])*scale),round((union[3]-union[1])*scale)
    tx=round(max(safe[0],min(union[0],safe[2]-cw)))
    ty=round(max(safe[1],min(union[1],safe[3]-ch)))
    tile=layer.crop(tuple(map(round,union))).resize((cw,ch),Image.Resampling.LANCZOS)
    gradient.alpha_composite(tile,(tx,ty));layer=gradient
    sx=cw/(union[2]-union[0]);sy=ch/(union[3]-union[1])
    transform=lambda b:[round(tx+(b[0]-union[0])*sx),round(ty+(b[1]-union[1])*sy),round(tx+(b[2]-union[0])*sx),round(ty+(b[3]-union[1])*sy)]
    bounds={key:transform(box) for key,box in bounds.items()}
    brand_receipt={**brand_receipt,'bounds':bounds['brand']}
    logo_bottom=bounds['logo'][3]
    logo_placement=None
    if six_slots:
        from fixed_logo_slots import select_photo_logo,write_slot_review
        old_mark=original_logo.crop(tuple(map(round,union))).resize((cw,ch),Image.Resampling.LANCZOS)
        old_mark=old_mark.crop(old_mark.getchannel('A').getbbox())
        actual=portrait_frame['image'].convert('RGBA');actual.alpha_composite(layer)
        exclusions=[box for key,box in bounds.items() if key!='logo']+[portrait_frame['protected_bounds']]
        moved,logo_placement=select_photo_logo(actual,old_mark,profile,anchor=spec.get('logo_anchor','auto'),
            color=ink,edge_padding_ratio=EDGE_INSET_RATIO,exclusion_boxes=exclusions,preserve_exact_size=True)
        review=write_slot_review(actual,old_mark,profile,logo_placement,Path(output).with_name(Path(output).stem+'-six-slots.jpg'))
        logo_placement['review_artifact']={'path':str(review),'sha256':sha(review),'purpose':'Diagnostic only, not delivery artwork'}
        layer.alpha_composite(moved);bounds['logo']=logo_placement['visible_bounds']
    layer.save(output)
    return {'profile':profile,'content_safe_bounds':safe,'content_scale':[sx,sy],'brand_logo':brand_receipt,'bounds':bounds,'size':[w,h],'bottle_alignment':'historical_bottle_position_preserved_logo_independent_fixed_slot' if six_slots else 'visible_bottom_matches_logo','shared_bottom_px':None if six_slots else logo_bottom,**({'logo_placement':logo_placement} if six_slots else {}),'celebrity_layout_version':version,'photographic_blur':blur_receipt,'contrast':{'mode':tone,'ink':ink,'gradient_start':start,'gradient_end':end,'max_alpha':maximum,'power':power},'overlay_sha256':sha(output),'approved_for_delivery':False}


def compose_celebrity(spec_path,s):
    base=spec_path.parent; root=(base/s['output_dir']).resolve()
    s={**s,'celebrity_layout_version':s.get('celebrity_layout_version','photographic-blur-r1')}
    if root.exists():raise ValueError('Output already exists; use a new revision')
    # Every exported profile must be among the inspected crops, bound by crops_digest.
    if set(s['portrait'].get('profiles',PROFILES))!=set(PROFILES):raise ValueError('Portrait inspection must cover every exported profile')
    quality=portrait_quality.assess((base/s['portrait']['source']).resolve(),s['portrait'],s.get('portrait_quality'),PROFILES,require_crop_binding=True)
    if quality['status']!='passed':raise ValueError('Portrait quality failed: '+'; '.join(quality['issues']))
    fit=portrait_quality.assess_fit(quality['source_sha256'],s.get('context',{}),s.get('portrait_fit'))
    if fit['status']!='passed':raise ValueError('Portrait fit failed: '+'; '.join(fit['issues']))
    if 'layouts' not in s:
        template=json.loads((ROOT/'templates/celebrity-card-layout.json').read_text())
        s={**s,'layouts':template['layouts']}
    contrast=dict(s.get('contrast',{'mode':'dark'}))
    if contrast.get('mode')=='auto':
        with Image.open((base/s['portrait']['source']).resolve()) as photo:
            gray=ImageOps.grayscale(ImageOps.exif_transpose(photo))
            level=ImageStat.Stat(gray.crop((0,round(gray.height*.5),gray.width,gray.height))).mean[0]
        contrast.update(mode='light' if level>=170 else 'dark',selection='lower-half mean luminance; visual review still required',sample_mean=level)
    s={**s,'contrast':contrast}
    if set(s['layouts'])!=set(PROFILES):raise ValueError('Celebrity layouts must cover all export profiles')
    root.mkdir(parents=True);overlays=root/'overlays';overlays.mkdir()
    bottle=(base/s['bottle']).resolve();logo=(base/s['logo']).resolve()
    paths={};records=[]
    for name in PROFILES:
        op=overlays/f'celebrity-{name}.png'
        portrait_frame=None
        if s.get('celebrity_layout_version')=='photographic-blur-r1':
            g=quality['crops'][name]
            with Image.open((base/s['portrait']['source']).resolve()) as source:
                original=ImageOps.exif_transpose(source).convert('RGBA')
                sw,sh=original.size
            cropped=image_crop_frame((base/s['portrait']['source']).resolve(),g)
            x,y,right,bottom=g['crop_box_pixels'];tw,th=cropped.size
            pb=s['portrait'].get('protected_box',[0,0,1,1])
            protected=[round((pb[0]*sw-x)*tw/(right-x)),round((pb[1]*sh-y)*th/(bottom-y)),
                       round((pb[2]*sw-x)*tw/(right-x)),round((pb[3]*sh-y)*th/(bottom-y))]
            portrait_frame={'image':cropped,'geometry':g,'source_sha256':quality['source_sha256'],'protected_bounds':protected}
        records.append(celebrity_overlay(s,name,bottle,logo,op,portrait_frame))
        paths[name]={'path':str(op)}
    asset={**s['portrait'],'expected_sha256':quality['source_sha256'],'id':'celebrity','source':str((base/s['portrait']['source']).resolve()),'fit':'crop','overlays':paths,'profiles':list(PROFILES)}
    crop_spec=root/'crop-spec.json'
    crop_spec.write_text(json.dumps({'output_dir':str(root/'photos'),'context':s['context'],'assets':[asset]},indent=2)+'\n')
    plan=build_plan(crop_spec)
    for entry in plan['exports']:
        inspected=quality['crops'][entry['profile']]
        if any(entry['geometry'].get(k)!=inspected.get(k) for k in ('crop_box_pixels','scaled_content_size','output_size')):
            raise ValueError('Celebrity export crop differs from the inspected photographic overlay crop')
    execute(plan)
    (root/'portrait-fit.json').write_text(json.dumps(fit,ensure_ascii=False,indent=2)+'\n')
    (root/'portrait-quality.json').write_text(json.dumps(quality,indent=2)+'\n')
    (root/'celebrity-layouts.json').write_text(json.dumps({'layouts':records,'bottle_sha256':sha(bottle),'logo_sha256':sha(logo),'context':s['context'],'new_model_calls':0},indent=2)+'\n')
    print(f'Created {len(records)} celebrity formats via shared exporter at {root}')
    return root


def card_layout_version(s):
    """Historical unversioned specs stay legacy; bound new requests use responsive-r1."""
    version=s.get('scent_card_layout_version')
    if version is None and (s.get('notes_generation_binding') or any(a.get('generation_binding') for a in s.get('assets',[]))):
        version='responsive-r1'
    if version not in (None,'legacy','responsive-r1','square-blur-r1'):
        raise ValueError('Unknown scent_card_layout_version: '+str(version))
    return version


def preflight_scent_cards(s, base, scene, notes_spec, profiles):
    """Measure every requested card before creating an output directory."""
    version=card_layout_version(s)
    from scent_card_variants import validate_ink_spec
    ink_binding=validate_ink_spec(s)
    if version in ('responsive-r1','square-blur-r1'):
        for name, profile in profiles.items():
            try:
                scent_card(scene,(base/s['logo']).resolve(),notes_spec['layers'],profile['size'],None,
                           s.get('identity_name',notes_spec['title']),s.get('identity_label',s['subtitle']),
                           notes_spec.get('palette'),s.get('notes_subject_box'),notes_spec.get('descriptions'),version,
                           (base/s['notes_extension_receipt']).resolve() if s.get('notes_extension_receipt') else None,
                           s.get('edge_padding_ratio'),s.get('scent_card_ink_overrides'),ink_binding,s.get('scent_card_layout_template'),s.get('logo_placement_revision'),s.get('allow_advisory_card_geometry',False))
            except ValueError as exc:
                from scent_card_geometry import ImageRegenerationRequired
                if isinstance(exc, ImageRegenerationRequired): raise
                raise ValueError(f'{name}: {exc}') from exc
    return version


def compose(spec_path, notes_only=False):
    spec_path=Path(spec_path).resolve()
    from scent_card_variants import read_ink_json, validate_ink_spec
    s=read_ink_json(spec_path);base=spec_path.parent;ink_binding=validate_ink_spec(s,spec_path)
    if s.get('scene_contract'):
        from image_set_direction import validate_scene_contract
        validate_scene_contract((base/s['scene_contract']).resolve())
    if s.get('kind')=='celebrity':return compose_celebrity(spec_path,s)
    if s.get('direction_spec'):
        from image_set_direction import validate
        validate((base/s['direction_spec']).resolve())
    from product_types import list_cards_required, require_perfume_list_cards
    cards=list_cards_required(s)
    if notes_only:require_perfume_list_cards(s)
    policy=json.loads((ROOT/'config/workflow.json').read_text()).get('scent_card_policy',{})
    # Every generated master is checked before anything is derived from it: each photo
    # asset's own contract/binding, and the master behind the scent-card panel.
    iq=image_policy();provenance={}
    for asset in ([] if notes_only else s['assets']):
        provenance[asset['id']]=photo_provenance(base,base/asset['source'],asset['id'],asset.get('scene_contract'),asset.get('generation_binding'),iq,s.get('job'))
    if any(proof.get('product_type','perfume') != 'perfume' for proof in provenance.values()):cards=False
    if notes_only and not cards:raise ValueError('List-card production is perfume-only')
    profiles={n:ALL_PROFILES[n] for n in s.get('profiles',list(ALL_PROFILES))}
    card_profiles={}
    if cards:
        notes_spec=json.loads((base/s['notes_spec']).resolve().read_text())
        if policy.get('sensory_descriptions_required') and not notes_spec.get('descriptions'):
            raise ValueError('New scent cards require researched sensory descriptions; refresh the notes spec')
        scene=notes_photo(s,base,policy)
        notes_role=s['notes_source_photo_role'] if s.get('scent_card_layout_version')=='square-blur-r1' else {'context':'context','studio':'studio'}.get(s.get('notes_photo_variant'),'scent-photo')
        match=next((a for a in s['assets'] if (base/a['source']).resolve()==scene),{})
        notes_contract=s.get('notes_scene_contract') or match.get('scene_contract')
        notes_binding=s.get('notes_generation_binding') or match.get('generation_binding')
        provenance['notes_source']=photo_provenance(base,scene,notes_role,notes_contract,notes_binding,iq,s.get('job'))
        require_perfume_list_cards(provenance['notes_source'],notes_spec)
        if notes_only and card_layout_version(s)=='square-blur-r1' and 'profiles' in s and s['profiles'] != ['square']:
            raise ValueError('Square blur notes-only composition requires profiles [square]')
        card_profiles={'square':ALL_PROFILES['square']} if card_layout_version(s)=='square-blur-r1' else profiles
        layout_version=preflight_scent_cards(s,base,scene,notes_spec,card_profiles)
    root=(base/s['output_dir']).resolve()
    if root.exists():raise ValueError('Output already exists; use a new revision')
    root.mkdir(parents=True)
    logo=(base/s['logo']).resolve();mark=logo_image(logo)
    overlays=root/'overlays';overlays.mkdir()
    asset_specs=[]
    photo_assets=list(s['assets'])
    if cards and not notes_only and policy.get('standalone_photo_exports') and not any(a['id']=='scent-photo' for a in photo_assets):
        if not s.get('notes_subject_box'):raise ValueError('Standalone third photograph needs inspected bottle bounds')
        photo_assets.append({'id':'scent-photo','source':str(scene),'expected_sha256':sha(scene),
            'subject_box':s['notes_subject_box'],'protected_box':s['notes_subject_box'],
            'allow_peripheral_crop':True,'fit':'crop','logo_color':notes_spec.get('palette',{}).get('logo_color','#000000')})
    if cards and not notes_only and 'scent-photo' not in provenance:
        provenance['scent-photo']=provenance['notes_source']
    for asset in ([] if notes_only else photo_assets):
        if not asset.get('subject_box'):
            raise ValueError('Photo exports require inspected bottle subject_box for centered crops')
        export_asset = {'allow_peripheral_crop':True,**asset,'source':str((base/asset['source']).resolve()),'overlays':{},'profiles':list(profiles)}
        proof = provenance.get(asset['id'], {})
        from photo_set import workflow_fields
        export_asset.update(workflow_fields(proof))
        if workflow_fields(proof):
            export_asset['generation_binding'] = str((ROOT/proof['binding_path']).resolve())
        if proof.get('product_type') == 'jewelry':
            export_asset.update(product_type='jewelry', generation_binding=str((ROOT/proof['binding_path']).resolve()))
        if proof.get('product_type') == 'handbag':
            export_asset.update(product_type='handbag', generation_binding=str((ROOT/proof['binding_path']).resolve()))
        asset_specs.append(export_asset)
    crop_spec=root/'crop-spec.json';crop_spec.write_text(json.dumps({'output_dir':str(root/'photos'),'context':s['context'],'assets':asset_specs},indent=2)+'\n')
    plan={'exports':[]}
    if asset_specs:
        preliminary=build_plan(crop_spec)
        placements=prepare_photo_logos(preliminary,asset_specs,logo,overlays,
            s.get('photo_logo_anchor','auto'),s.get('edge_padding_ratio',EDGE_INSET_RATIO))
        crop_spec.write_text(json.dumps({'output_dir':str(root/'photos'),'context':s['context'],'assets':asset_specs},indent=2)+'\n')
        plan=build_plan(crop_spec)
        for entry in plan['exports']:
            receipt=placements[(entry['asset_id'],entry['profile'])]
            if (entry['geometry']!=receipt['geometry'] or entry['source_sha256']!=receipt['source_sha256']
                    or entry['overlay']['sha256']!=receipt['overlay_sha256']):
                raise ValueError('Photo geometry/source/overlay changed after logo placement')
            entry['logo_placement']=receipt
        execute(plan)
    notes=root/'notes'
    if cards:notes.mkdir()
    records=[]
    for name,profile in card_profiles.items():
        path=notes/f'notes-{name}.png'
        record=scent_card(scene,logo,notes_spec['layers'],profile['size'],path,s.get('identity_name',notes_spec['title']),s.get('identity_label',s['subtitle']),notes_spec.get('palette'),s.get('notes_subject_box'),notes_spec.get('descriptions'),layout_version,
                          (base/s['notes_extension_receipt']).resolve() if s.get('notes_extension_receipt') else None,
                          s.get('edge_padding_ratio'),s.get('scent_card_ink_overrides'),ink_binding,s.get('scent_card_layout_template'),s.get('logo_placement_revision'),s.get('allow_advisory_card_geometry',False))
        record.update({'profile':name,'path':str(path),'context':s['context'],'notes_provenance':provenance['notes_source'], 'notes_spec_sha256':sha((base/s['notes_spec']).resolve())});records.append(record)
    if cards:(root/'notes-layouts.json').write_text(json.dumps(records,ensure_ascii=False,indent=2)+'\n')
    (root/'provenance.json').write_text(json.dumps(provenance,ensure_ascii=False,indent=2)+'\n')
    print(f'Created {len(plan["exports"])} branded photo crops and {len(records)} complete scent-card layouts at {root}')
    return root


def compose_pairings(spec_path):
    """Render three card families from explicitly bound current clean photos."""
    spec_path=Path(spec_path).resolve();base=spec_path.parent
    from scent_card_variants import read_ink_json, reject_common_ink
    s=read_ink_json(spec_path)
    from product_types import require_perfume_list_cards
    require_perfume_list_cards(s)
    reject_common_ink(s);root=(base/s['output_dir']).resolve()
    if root.exists():raise ValueError('Output already exists; use a new revision')
    bindings=s.get('paired_photo_bindings',{})
    if set(bindings)!={'context','studio'}:raise ValueError('Bind both current context and studio sources')
    version=card_layout_version(s)
    if version is None and any(b.get('generation_binding') for b in bindings.values()):
        version='responsive-r1'
    s['scent_card_layout_version']=version
    if version=='responsive-r1':
        note_spec=json.loads((base/s['notes_spec']).resolve().read_text())
        profiles={n:ALL_PROFILES[n] for n in s.get('profiles',list(ALL_PROFILES))}
        for variant in ['scent-photo','context','studio']:
            check=dict(s)
            if variant!='scent-photo':
                b=bindings[variant]
                check.update(notes_source=b['path'],notes_subject_box=b['subject_box'],notes_generation_binding=b.get('generation_binding'))
            preflight_scent_cards(check,base,(base/check['notes_source']).resolve(),note_spec,profiles)
    root.mkdir(parents=True)
    # Preserve spec-relative inputs when writing child specs.
    for key in ['notes_spec','logo','notes_source','studio_source','scene_contract','notes_scene_contract','notes_generation_binding']:
        if s.get(key):s[key]=str((base/s[key]).resolve())
    # The scent-photo pairing keeps the third master's own evidence when assets are dropped.
    notes_path=(base/s['notes_source']).resolve() if s.get('notes_source') else None
    third=next((a for a in s.get('assets',[]) if (base/a['source']).resolve()==notes_path),{})
    for key,field in [('notes_scene_contract','scene_contract'),('notes_generation_binding','generation_binding')]:
        if not s.get(key) and third.get(field):s[key]=str((base/third[field]).resolve())
    s['paired_photo_sources']=[str((base/p).resolve()) for p in s.get('paired_photo_sources',[])]
    s['assets']=[]
    s['paired_photo_bindings']={k:{**v,**{f:str((base/v[f]).resolve()) for f in ('path','scene_contract','generation_binding') if v.get(f)}} for k,v in bindings.items()}
    for variant in ['scent-photo','context','studio']:
        child={**s,'output_dir':str(root/variant)}
        if variant!='scent-photo':
            b=s['paired_photo_bindings'][variant]
            child.update(notes_photo_variant=variant,notes_source=b['path'],notes_source_sha256=b['sha256'],notes_subject_box=b['subject_box'],
                         notes_scene_contract=b.get('scene_contract'),notes_generation_binding=b.get('generation_binding'))
        else:child.pop('notes_photo_variant',None)
        path=root/(variant+'-spec.json');path.write_text(json.dumps(child,indent=2,ensure_ascii=False)+'\n')
        compose(path,True)
    return root


if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('spec');m=p.add_mutually_exclusive_group();m.add_argument('--notes-only',action='store_true');m.add_argument('--notes-pairings',action='store_true');args=p.parse_args()
    compose_pairings(args.spec) if args.notes_pairings else compose(args.spec,args.notes_only)

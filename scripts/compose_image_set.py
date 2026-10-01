#!/usr/bin/env python3
"""Build branded crop families plus responsive complete scent cards from clean sources."""
import brand_logos
import argparse
import json
import math
from pathlib import Path
from PIL import Image, ImageOps, ImageDraw, ImageFont, ImageStat, ImageColor
from export_media import build_plan, execute, sha, geometry, profile_target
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


def scent_card(scene_path, logo_path, layers, size, output, title, subtitle, palette=None, subject_box=None, descriptions=None):
    # Copy is researched before rendering, never inferred from ingredient names.
    if descriptions:
        expected={n['id'] for layer in layers for n in layer['notes']}
        if set(descriptions.get('notes',{})) != expected:
            raise ValueError('Sensory descriptions must cover the exact complete note list')
        for item in [descriptions.get('summary',{}), *descriptions['notes'].values()]:
            if not item.get('text') or not item.get('source_url') or item.get('basis') not in {'brand_product','general_note'}:
                raise ValueError('Sensory copy requires text, source URL and explicit evidence basis')
    w,h=size; u=w/1440; vertical=h/w>1.1
    # Longer source-backed lists get more columns, never stretched row spacing
    # or omitted notes. Sparse cards retain their existing layout.
    note_count=sum(len(layer['notes']) for layer in layers)
    dense=note_count>9
    exhaustive=note_count>18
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
        if vertical: bottom=h-round(32*u)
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


def celebrity_overlay(spec, profile, bottle_path, logo_path, output):
    """Reflow the separate product, names and logo; never crop a finished card."""
    w,h=profile_target(spec.get('portrait',{}),profile,PROFILES); layout=spec['layouts'][profile]
    layer=Image.new('RGBA',(w,h)); d=ImageDraw.Draw(layer)
    contrast=spec.get('contrast',{})
    tone=contrast.get('mode','dark')
    if tone not in {'dark','light'}:raise ValueError('Resolve gradient mode before composing')
    ink='#000000' if tone=='light' else '#FFFFFF'
    rgb=(255,255,255) if tone=='light' else (0,0,0)
    start=round(h*layout.get('gradient_start',contrast.get('start',.36)))
    end=round(h*contrast.get('end',1))
    maximum=contrast.get('max_alpha',220);power=contrast.get('power',.75)
    if not 0<=start<end<=h or not 0<=maximum<=255 or power<=0:
        raise ValueError('Invalid gradient geometry or opacity')
    for y in range(start,h):
        alpha=round(maximum*min(1,(y-start)/max(1,end-start))**power)
        d.line((0,y,w,y),fill=(*rgb,alpha))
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
    layer.alpha_composite(mark,(lx,ly))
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
    layer.save(output)
    return {'profile':profile,'brand_logo':brand_receipt,'bounds':bounds,'size':[w,h],'bottle_alignment':'visible_bottom_matches_logo','shared_bottom_px':logo_bottom,'contrast':{'mode':tone,'ink':ink,'gradient_start':start,'gradient_end':end,'max_alpha':maximum,'power':power},'overlay_sha256':sha(output),'approved_for_delivery':False}


def compose_celebrity(spec_path,s):
    base=spec_path.parent; root=(base/s['output_dir']).resolve()
    if root.exists():raise ValueError('Output already exists; use a new revision')
    # Every exported profile must be among the inspected crops, bound by crops_digest.
    if set(s['portrait'].get('profiles',PROFILES))!=set(PROFILES):raise ValueError('Portrait inspection must cover every exported profile')
    quality=portrait_quality.assess((base/s['portrait']['source']).resolve(),s['portrait'],s.get('portrait_quality'),PROFILES,require_crop_binding=True)
    if quality['status']!='passed':raise ValueError('Portrait quality failed: '+'; '.join(quality['issues']))
    fit=portrait_quality.assess_fit(quality['source_sha256'],s.get('context',{}),s.get('portrait_fit'))
    if fit['status']!='passed':raise ValueError('Portrait fit failed: '+'; '.join(fit['issues']))
    if 'layouts' not in s:
        s={**s,'layouts':json.loads((ROOT/'templates/celebrity-card-layout.json').read_text())['layouts']}
    contrast=dict(s.get('contrast',{'mode':'dark'}))
    if contrast.get('mode')=='auto':
        with Image.open((base/s['portrait']['source']).resolve()) as photo:
            gray=ImageOps.grayscale(photo)
            level=ImageStat.Stat(gray.crop((0,round(gray.height*.5),gray.width,gray.height))).mean[0]
        contrast.update(mode='light' if level>=170 else 'dark',selection='lower-half mean luminance; visual review still required',sample_mean=level)
    s={**s,'contrast':contrast}
    if set(s['layouts'])!=set(PROFILES):raise ValueError('Celebrity layouts must cover all export profiles')
    root.mkdir(parents=True);overlays=root/'overlays';overlays.mkdir()
    bottle=(base/s['bottle']).resolve();logo=(base/s['logo']).resolve()
    paths={};records=[]
    for name in PROFILES:
        op=overlays/f'celebrity-{name}.png'
        records.append(celebrity_overlay(s,name,bottle,logo,op))
        paths[name]={'path':str(op)}
    asset={**s['portrait'],'expected_sha256':quality['source_sha256'],'id':'celebrity','source':str((base/s['portrait']['source']).resolve()),'fit':'crop','overlays':paths,'profiles':list(PROFILES)}
    crop_spec=root/'crop-spec.json'
    crop_spec.write_text(json.dumps({'output_dir':str(root/'photos'),'context':s['context'],'assets':[asset]},indent=2)+'\n')
    plan=build_plan(crop_spec);execute(plan)
    (root/'portrait-fit.json').write_text(json.dumps(fit,ensure_ascii=False,indent=2)+'\n')
    (root/'portrait-quality.json').write_text(json.dumps(quality,indent=2)+'\n')
    (root/'celebrity-layouts.json').write_text(json.dumps({'layouts':records,'bottle_sha256':sha(bottle),'logo_sha256':sha(logo),'context':s['context'],'new_model_calls':0},indent=2)+'\n')
    print(f'Created {len(records)} celebrity formats via shared exporter at {root}')
    return root


def compose(spec_path, notes_only=False):
    spec_path=Path(spec_path).resolve();s=json.loads(spec_path.read_text());base=spec_path.parent
    if s.get('scene_contract'):
        from image_set_direction import validate_scene_contract
        validate_scene_contract((base/s['scene_contract']).resolve())
    if s.get('kind')=='celebrity':return compose_celebrity(spec_path,s)
    if s.get('direction_spec'):
        from image_set_direction import validate
        validate((base/s['direction_spec']).resolve())
    notes_spec=json.loads((base/s['notes_spec']).resolve().read_text())
    policy=json.loads((ROOT/'config/workflow.json').read_text()).get('scent_card_policy',{})
    if policy.get('sensory_descriptions_required') and not notes_spec.get('descriptions'):
        raise ValueError('New scent cards require researched sensory descriptions; refresh the notes spec')
    scene=notes_photo(s,base,policy)
    profiles={n:ALL_PROFILES[n] for n in s.get('profiles',list(ALL_PROFILES))}
    root=(base/s['output_dir']).resolve()
    if root.exists():raise ValueError('Output already exists; use a new revision')
    root.mkdir(parents=True)
    logo=(base/s['logo']).resolve();mark=logo_image(logo)
    overlays=root/'overlays';overlays.mkdir()
    asset_specs=[]
    photo_assets=list(s['assets'])
    if not notes_only and policy.get('standalone_photo_exports') and not any(a['id']=='scent-photo' for a in photo_assets):
        if not s.get('notes_subject_box'):raise ValueError('Standalone third photograph needs inspected bottle bounds')
        photo_assets.append({'id':'scent-photo','source':str(scene),'expected_sha256':sha(scene),
            'subject_box':s['notes_subject_box'],'protected_box':s['notes_subject_box'],
            'allow_peripheral_crop':True,'fit':'crop','logo_color':notes_spec.get('palette',{}).get('logo_color','#000000')})
    for asset in ([] if notes_only else photo_assets):
        if not asset.get('subject_box'):
            raise ValueError('Photo exports require inspected bottle subject_box for centered crops')
        overlay_paths={}
        mark=logo_image(logo,asset.get('logo_color'))
        anchor=asset.get('logo_anchor','top-left')
        if anchor not in {'top-left','top-right'}:
            raise ValueError('Unsupported photo logo anchor')
        for name,profile in profiles.items():
            w,h=profile['size'];layer=Image.new('RGBA',(w,h));margin=round(min(w,h)*.055)
            y=round(h*.14) if name=='story' else margin
            logo_width=round(min(w,h)*.16)
            x=margin if anchor=='top-left' else w-margin-logo_width
            paste_logo(layer,mark,x,y,logo_width)
            op=overlays/f'{asset["id"]}-{name}.png';layer.save(op);overlay_paths[name]={'path':str(op)}
        asset_specs.append({'allow_peripheral_crop':True,**asset,'source':str((base/asset['source']).resolve()),'overlays':overlay_paths,'profiles':list(profiles)})
    crop_spec=root/'crop-spec.json';crop_spec.write_text(json.dumps({'output_dir':str(root/'photos'),'context':s['context'],'assets':asset_specs},indent=2)+'\n')
    plan={'exports':[]}
    if asset_specs:
        plan=build_plan(crop_spec);execute(plan)
    notes=root/'notes';notes.mkdir()
    records=[]
    for name,profile in profiles.items():
        path=notes/f'notes-{name}.png'
        record=scent_card(scene,logo,notes_spec['layers'],profile['size'],path,s.get('identity_name',notes_spec['title']),s.get('identity_label',s['subtitle']),notes_spec.get('palette'),s.get('notes_subject_box'),notes_spec.get('descriptions'))
        record.update({'profile':name,'path':str(path),'context':s['context']});records.append(record)
    (root/'notes-layouts.json').write_text(json.dumps(records,ensure_ascii=False,indent=2)+'\n')
    print(f'Created {len(plan["exports"])} branded photo crops and {len(records)} complete scent-card layouts at {root}')
    return root


def compose_pairings(spec_path):
    """Render three card families from explicitly bound current clean photos."""
    spec_path=Path(spec_path).resolve();base=spec_path.parent
    s=json.loads(spec_path.read_text());root=(base/s['output_dir']).resolve()
    if root.exists():raise ValueError('Output already exists; use a new revision')
    bindings=s.get('paired_photo_bindings',{})
    if set(bindings)!={'context','studio'}:raise ValueError('Bind both current context and studio sources')
    root.mkdir(parents=True)
    # Preserve spec-relative inputs when writing child specs.
    for key in ['notes_spec','logo','notes_source','studio_source','scene_contract']:
        if s.get(key):s[key]=str((base/s[key]).resolve())
    s['paired_photo_sources']=[str((base/p).resolve()) for p in s.get('paired_photo_sources',[])]
    s['assets']=[]
    s['paired_photo_bindings']={k:{**v,'path':str((base/v['path']).resolve())} for k,v in bindings.items()}
    for variant in ['scent-photo','context','studio']:
        child={**s,'output_dir':str(root/variant)}
        if variant!='scent-photo':
            b=s['paired_photo_bindings'][variant]
            child.update(notes_photo_variant=variant,notes_source=b['path'],notes_source_sha256=b['sha256'],notes_subject_box=b['subject_box'])
        else:child.pop('notes_photo_variant',None)
        path=root/(variant+'-spec.json');path.write_text(json.dumps(child,indent=2,ensure_ascii=False)+'\n')
        compose(path,True)
    return root


if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('spec');m=p.add_mutually_exclusive_group();m.add_argument('--notes-only',action='store_true');m.add_argument('--notes-pairings',action='store_true');args=p.parse_args()
    compose_pairings(args.spec) if args.notes_pairings else compose(args.spec,args.notes_only)

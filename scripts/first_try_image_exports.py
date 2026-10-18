#!/usr/bin/env python3
"""Existing-source first-try image exports. Technical provenance, never a visual pass.
Strict production renderers remain unchanged. Crops contain source pixels only.
"""
import argparse, hashlib, json, math
from datetime import datetime, timezone
from pathlib import Path
from PIL import Image, ImageDraw, ImageFilter, ImageOps
import compose_image_set as c
from export_media import image_crop_frame
from fixed_logo_slots import select_photo_logo
from image_request import verify_chain
from primary_object_generation import BOXED
ROOT=Path(__file__).resolve().parents[1]
REVISION='first-try-image-exports-r1'
DESIGNS={'square-blur-r1','square-surround-r1'}
def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def save(p,x):Path(p).write_text(json.dumps(x,ensure_ascii=False,indent=2)+'\n')
def require(ok,msg):
    if not ok:raise ValueError('First-try image export: '+msg)
def pinned(d):
    require(isinstance(d,dict) and 'path' in d and 'sha256' in d,'pinned descriptor required')
    p=(ROOT/d['path']).resolve();require(p.is_file() and sha(p)==d['sha256'],'input missing or changed: '+str(p));return p
def descriptor(p):
    p=Path(p).resolve();return {'path':str(p.relative_to(ROOT)) if p.is_relative_to(ROOT) else str(p),'sha256':sha(p),'bytes':p.stat().st_size}
def bounds(b,size):
    require(len(b)==4 and all(type(v) in (int,float) and math.isfinite(v) for v in b) and 0<=b[0]<b[2]<=size[0] and 0<=b[1]<b[3]<=size[1],'real native measurement required');return list(b)
def loss(crop,b):return dict(zip(('left','top','right','bottom'),(max(0,crop[0]-b[0]),max(0,crop[1]-b[1]),max(0,b[2]-crop[2]),max(0,b[3]-crop[3])))) if b else None
MEASUREMENT='primary-contact-separate-r1'
def measured_bounds(measure,size,advisories):
    """Actual primary_box and primary_contact_box measured independently; protect is their union.
    A contact-only rectangle never stands in for the primary object. A malformed primary_box beside a valid contact
    (formerly ignored) is an advisory, never a new gate; alone it still fails as before."""
    contact=bounds(measure['primary_contact_box'],size) if measure.get('primary_contact_box') else None;primary=None
    if measure.get('primary_box'):
        try:primary=bounds(measure['primary_box'],size)
        except (ValueError,TypeError) as exc:  # TypeError: scalar primary_box (e.g. 42, true) has no len()
            if contact is None:raise
            advisories.append('Malformed primary_box ignored beside a valid primary_contact_box ('+str(exc)+'); primary-object clipping is unverified.')
    protect=[min(primary[0],contact[0]),min(primary[1],contact[1]),max(primary[2],contact[2]),max(primary[3],contact[3])] if primary and contact else primary or contact
    return primary,contact,protect
def separate_losses(crop,primary,contact,protect):
    basis='primary_contact_union' if primary and contact else 'contact_only_primary_unknown' if contact else 'primary_only_contact_unknown' if primary else 'none'
    return {'primary_measurement_revision':MEASUREMENT,'measured_primary_edge_loss_pixels':loss(crop,primary),'measured_contact_edge_loss_pixels':loss(crop,contact),'measured_protection_edge_loss_pixels':loss(crop,protect),'protection_box_pixels':protect,'measured_bounds_basis':basis}
def crop_geometry(size,target,primary=None,preferred=None):
    sw,sh=size;tw,th=target
    if preferred is not None:
        box=bounds(preferred,size);require(all(type(v) is int for v in box),'crop pixels must be integers');cw,ch=box[2]-box[0],box[3]-box[1];require(abs(cw/ch-tw/th)<.002,'preferred crop aspect differs')
    else:
        divisor=math.gcd(tw,th);rw,rh=tw//divisor,th//divisor;unit=min(sw//rw,sh//rh);require(unit>0,'source too small for genuine target ratio');cw,ch=rw*unit,rh*unit
        center=[sw/2,sh/2] if primary is None else [(primary[0]+primary[2])/2,(primary[1]+primary[3])/2]
        x=min(max(0,round(center[0]-cw/2)),sw-cw);y=min(max(0,round(center[1]-ch/2)),sh-ch);box=[x,y,x+cw,y+ch]
    return {'fit':'crop','crop_box_pixels':box,'output_size':list(target),'scaled_content_size':list(target),'native_content_size':[cw,ch],'offset':[0,0],'upscaled':tw>cw or th>ch,'measured_primary_edge_loss_pixels':loss(box,primary),'protection_basis':'Actual recorded bounds used; clipping is advisory, no fabricated containment.'}
def boxed_crop(size,target,primary,group,defects):
    """AGENTS r121 marked boxed studio: centre the measured bottle+closed-box group, shift minimally to keep primary/contact, clamp to the source; advisory, never a gate."""
    if group is None:
        geom=crop_geometry(size,target,primary);geom['group_centering']={'revision':BOXED,'status':'complete_group_box_missing','group_center_claimed':False,'quality_pass_claimed':False}
        defects.append('No measured complete_group_box (bottle + closed box); crop centres primary/contact and group centring is unverified.');return geom
    cw,ch=crop_geometry(size,target,primary)['native_content_size'];center=[(group[0]+group[2])/2,(group[1]+group[3])/2];origin=[];constraints=[]
    for axis,length in ((0,cw),(1,ch)):
        start=round(center[axis]-length/2)
        if primary:
            lo,hi=math.ceil(primary[axis+2]-length),math.floor(primary[axis])
            if lo>hi:constraints.append('primary_contact_exceeds_crop_'+'xy'[axis])
            elif not lo<=start<=hi:start=min(max(start,lo),hi);constraints.append('primary_contact_'+'xy'[axis])
        clamped=min(max(0,start),size[axis]-length)
        if clamped!=start:constraints.append('source_edge_'+'xy'[axis])
        origin.append(clamped)
    geom=crop_geometry(size,target,primary,[origin[0],origin[1],origin[0]+cw,origin[1]+ch])
    residual=[origin[0]+cw/2-center[0],origin[1]+ch/2-center[1]];centered=abs(residual[0])<=max(.5,cw*.01) and abs(residual[1])<=max(.5,ch*.01)
    geom['group_centering']={'revision':BOXED,'status':'group_centered' if centered else 'group_center_constrained','complete_group_box_pixels':group,'group_center_pixels':center,'residual_pixels':residual,'constraints':constraints,'centered_within_tolerance':centered,'group_contact_defines_center':False,'quality_pass_claimed':False}
    if not centered:defects.append('Measured bottle+box group centre misses crop centre by [%.1f, %.1f] px (%s).'%(*residual,', '.join(constraints) or 'none'))
    return geom
def mapped(b,crop,target):
    if b is None:return None
    return [(b[i]-crop[i%2])*target[i%2]/(crop[i%2+2]-crop[i%2]) for i in range(4)]
def implicit_card_crop(size,measure,primary,member,defects):
    """Planned crop for a card without an explicit crop; appends advisories to defects, never gates."""
    import card_crop_planner as planner
    centering=None
    if primary is None:
        # Never plan from absent bounds; the legacy whole-source centred crop applies.
        if member=='square-blur-r1':centering={'revision':planner.HALF_CARD_REVISION,'design':member,'status':'all_bounds_missing','bottle_center_claimed':False,'basis':'No primary_box or primary_contact_box; legacy whole-source centred crop, half-card centring unverified.','quality_pass_claimed':False}
        return None,centering
    try:
        if member=='square-blur-r1' and isinstance(measure.get('primary_box'),(list,tuple)) and measure['primary_box']:
            # Bottle centre targets the clear left half; contact is containment only.
            contact=measure.get('primary_contact_box');crop,centering=planner.half_card(size,bounds(measure['primary_box'],size),bounds(contact,size) if contact else None);defects.extend(half_card_defects(centering));return crop,centering
        if member=='square-blur-r1':
            centering={'revision':planner.HALF_CARD_REVISION,'design':member,'status':'primary_box_missing','bottle_center_claimed':False,'basis':'Legacy '+planner.POLICY+' planning on primary_contact_box; no bottle centre measured or targeted.','quality_pass_claimed':False}
            defects.append('No measured primary_box (bottle); half-card crop uses legacy contact-based planning and bottle centring is unverified.')
        return planner.choose(size,measure.get('primary_box') or primary,primary,member),centering
    except ValueError as exc:defects.append(str(exc));return None,centering
def half_card_defects(r):
    issues=[]
    if r['contact_box_pixels'] is None:issues.append('No measured primary_contact_box; necessary contact containment is unverified.')
    if r['tier'] not in ('bottle_contact_clear','bottle_clear'):issues.append('Half-card advisory crop tier: '+r['tier']+' (no genuine square meets every measured bottle/contact/blur constraint).')
    if r['bottle_blur_overlap_pixels']:issues.append('Measured bottle extends %d px past the actual fixed blur ramp start (43%%).'%r['bottle_blur_overlap_pixels'])
    if not r['centered_within_tolerance']:issues.append('Measured bottle centre misses clear-half target (25%%,50%%) by [%.1f, %.1f] px.'%tuple(r['residual_pixels']))
    if any(r['bottle_edge_loss_pixels'].values()):issues.append('Actual measured bottle clipped: '+json.dumps(r['bottle_edge_loss_pixels'],sort_keys=True))
    return issues
def blur_background(scene):
    # Same photographic progressive Gaussian ramp as scent_card_blur; fixed split.
    start=round(scene.width*.43);end=round(scene.width*.515);radius=scene.width*.025
    levels=[scene]+[scene.filter(ImageFilter.GaussianBlur(radius*i/64)) for i in range(1,65)];out=levels[-1].copy();out.paste(scene.crop((0,0,start,scene.height)),(0,0))
    for x in range(start,end):
        t=(x-start)/(end-start);level=64*t*t*(3-2*t);lo=int(level);hi=min(64,lo+1);bb=(x,0,x+1,scene.height);out.paste(Image.blend(levels[lo].crop(bb),levels[hi].crop(bb),level-lo),(x,0))
    return out

def surround(scene,logo,notes,primary):
    import scent_card_surround as s
    from scent_card_blur import UniformCardInk, _reflection
    from fixed_card_logo import place_card_logo
    plan,_,zones=s.plan_layout(notes['layers'],scene.size,primary or [0,0,0,0],edge_padding_ratio=.065,layout_template='fixed-r67',native_exclusion_box=primary,allow_advisory_card_geometry=True)
    canvas=scene.resize((1440,1440),Image.Resampling.LANCZOS).convert('RGBA');painter=UniformCardInk(notes.get('palette',{}).get('logo_color'));positions=[];issues=[]
    protected=mapped(primary,[0,0,scene.width,scene.height],[1440,1440])
    def text(value,cx,y,width,fs,dense=False):
        draw=ImageDraw.Draw(canvas);font=c.font(fs*4,serif=True);mask=Image.new('L',canvas.size);md=ImageDraw.Draw(mask);boxes=[]
        for line in (s._dense_wrap(draw,value,font,width*4) if dense else c.wrap(draw,value,font,width*4)):
            bb=draw.textbbox((0,0),line,font=font,anchor='lt');xy=(round(cx*4-(bb[2]-bb[0])/2-bb[0]),round(y*4));box=list(draw.textbbox(xy,line,font=font,anchor='lt'));md.text(xy,line,font=font,fill=255,anchor='lt');boxes.append(box);y+=max(fs*1.12,(box[3]-box[1])/4+1)
            if protected and s.intersects(box,protected):issues.append('Text overlaps measured primary: '+value)
        painter.add(mask);return boxes,y
    for section in plan:
        if section.get('geometry_advisory'):issues.append(section['geometry_advisory'])
        if section['show_heading']:
            _,end=text(section['label'],section['heading_center'],section['heading_y'],section['heading_width'],section['heading_size']);mask=Image.new('L',canvas.size);cx=section['heading_center'];ImageDraw.Draw(mask).line((round((cx-10)*4),round((end+1)*4),round((cx+10)*4),round((end+1)*4)),fill=255,width=2);painter.add(mask,threshold=3)
        for item in section['items']:
            note=item['note'];icon=s._scaled_icon(note,item['width'],item['height']);x=round(item['center']*4-icon.width/2);bottom=round(item['baseline']*4);y=bottom-icon.height;reflection=_reflection(icon);box=[x,y,x+icon.width,bottom];rb=[x,bottom,x+reflection.width,bottom+reflection.height]
            canvas.alpha_composite(icon,(x,y));canvas.alpha_composite(reflection,(x,bottom));boxes,_=text(note['label'],item['center'],item.get('label_y',item['baseline']+2),item['width'],item['font_size'],item.get('advisory_overlap',False))
            if protected and (s.intersects(box,protected) or s.intersects(rb,protected)):issues.append('Note art overlaps measured primary: '+note['id'])
            positions.append({'id':note['id'],'label':note['label'],'icon_box':box,'reflection_box':rb,'text_bounds':boxes})
    mark=c.logo_image(logo,'#000000');mark.thumbnail((216,216),Image.Resampling.LANCZOS);placement,_,_,_=place_card_logo(canvas,painter,mark,protected_boxes=[protected] if protected else [],art_boxes=[b for p in positions for b in [p['icon_box'],p['reflection_box']]],edge_padding_ratio=.065);ink=painter.paint(canvas)
    return canvas,{'notes':positions,'complete_list':True,'layout_template':'fixed-r67','zones_at_360':zones,'logo_placement':placement,'uniform_ink':ink,'advisory_geometry_issues':issues}

def card(scene,logo,notes,design,local):
    import scent_card_blur as b
    b._validate_copy(notes['layers'],notes['descriptions'])
    if design=='square-surround-r1':return surround(scene,logo,notes,local)
    icons={n['id']:Image.open(ROOT/n['png']).convert('RGBA') for layer in notes['layers'] for n in layer['notes']};background=blur_background(scene).resize((1440,1440),Image.Resampling.LANCZOS);protected=mapped(local,[0,0,scene.width,scene.height],[1440,1440]);failures=[]
    note_count=sum(len(layer['notes']) for layer in notes['layers'])
    # Labels stay below their art on every strict candidate; drawing labels over
    # their own art (advisory_dense) is only the last resort when none fits.
    candidates=[(columns,height,label,False) for columns,height in b.strict_layouts(.065,note_count) for label in b.label_sizes(columns,height)]+[(4,20,8,True)]
    for columns,height,label,dense in candidates:
        try:
            result,canvas=b._layout(c,background,logo,notes['layers'],notes.get('title',''),notes.get('subtitle',''),notes['descriptions'],icons,187.2,None,label,0,columns=columns,icon_height=height,protected_box=protected,edge_padding_ratio=.065,layout_template='fixed-r67',logo_placement_revision='six-fixed-slots-r1',allow_advisory_card_geometry=True,advisory_dense=dense)
            result={k:v for k,v in result.items() if not k.startswith('_')};result['rejected_layout_candidates']=len(failures)
            result['advisory_geometry_issues']=['Strict list fit exhausted after %d candidates; ingredient labels overlap their own intact artwork to retain every named note.'%len(failures)] if dense else []
            if local and local[2]>round(scene.width*.43):result['advisory_geometry_issues'].append('Measured primary/contact extends past the actual fixed blur ramp start (43%); blurred/overlaid portion may lose identity detail.')
            return canvas,result
        except ValueError as exc:failures.append(str(exc))
    raise ValueError('Technical card text layout failed: '+'; '.join(failures))

def story_alias(hero_entry,job=None,asset_id=None):
    """Pure: the standalone still-story delivery entry aliasing one exact hero story export entry.
    Deep-copies, never mutates input; keeps every hero pin (source, binding, export manifest/spec, layout, file bytes) and records no new receipt."""
    import copy
    require(isinstance(hero_entry,dict) and isinstance(hero_entry.get('asset'),dict),'hero story entry with asset required')
    e,a=hero_entry,hero_entry['asset'];job=job or e.get('job')
    require(isinstance(job,str) and job and e.get('job')==job,'hero entry job differs')
    require(e.get('role')=='hero' and a.get('role')=='hero' and e.get('slot')=='hero:story','source must be the ordinary hero entry')
    require(e.get('export_profile')=='story' and a.get('export_profile')=='story' and 'story' in (a.get('required_export_profiles') or []),'source must be the hero story profile')
    require(not {'scent_card_design','card_kind','card_design','notes_spec','video_format'}&(set(e)|set(a)) and str(e.get('path','')).endswith('.png'),'cards and videos never alias a still story')
    require(e.get('source_photo_role') in (None,'hero') and a.get('source_photo_role') in (None,'hero') and 'alias_of' not in a,'source already aliased or names another photo role')
    hid=a.get('id');require(isinstance(hid,str) and hid.startswith(job+'-') and e.get('asset_id')==hid,'hero asset identity differs')
    # Presence/shape only (no I/O): absent pins must never compare equal as None==None.
    path_ok=lambda v:isinstance(v,str) and bool(v.strip())
    hex_ok=lambda v:isinstance(v,str) and len(v)==64 and all(ch in '0123456789abcdef' for ch in v)
    for key in ('source','generation_binding','export_manifest','export_spec'):
        d=e.get(key);require(isinstance(d,dict) and path_ok(d.get('path')) and hex_ok(d.get('sha256')),'hero '+key+' descriptor requires a path and lowercase sha256')
    require(path_ok(a.get('master_path')) and hex_ok(a.get('master_sha256')) and path_ok(a.get('generation_binding')) and path_ok(a.get('export_manifest')) and hex_ok(a.get('export_manifest_sha256')),'hero asset provenance pins required')
    require(path_ok(e.get('path')) and hex_ok(e.get('sha256')) and type(e.get('bytes')) is int and e['bytes']>0,'hero file identity required')
    pin=lambda d:d.get('path') if isinstance(d,dict) else None
    require(e.get('path')==a.get('path') and e.get('sha256')==a.get('sha256') and isinstance(e.get('sha256'),str),'hero file pins conflict')
    require(pin(e.get('source'))==a.get('master_path') and (e.get('source') or {}).get('sha256')==a.get('master_sha256'),'hero source pins conflict')
    require(pin(e.get('generation_binding'))==a.get('generation_binding'),'hero generation binding pins conflict')
    require(pin(e.get('export_manifest'))==a.get('export_manifest') and (e.get('export_manifest') or {}).get('sha256')==a.get('export_manifest_sha256') and a.get('export_manifest'),'hero export manifest pins conflict')
    require(e.get('quality_pass_claimed') is False and a.get('quality_pass_claimed') is False,'first-try alias never carries a quality pass')
    sid=asset_id or f'{job}-still-story-firsttry-r1';require(isinstance(sid,str) and sid.startswith(job+'-') and sid!=hid,'alias asset id must be new and job-scoped')
    alias=copy.deepcopy(e);alias.update(asset_id=sid,role='story',slot='story:story',source_photo_role='hero')
    alias['asset'].update(id=sid,role='story',format_family=None,format_variant=False,required_export_profiles=['story'],source_photo_role='hero',alias_of=hid)
    return alias

def run(spec_path):
    spec_path=Path(spec_path).resolve();spec=json.loads(spec_path.read_text())
    # Current ordinary scope is read before any output write, never inferred from history.
    from production_scope import load_effective
    scope,_=load_effective(ROOT);require(scope is not None,'readable current production scope required');require(spec['job'] in {j['id'] for j in scope['ordinary']},'job outside effective ordinary scope')
    derived=spec.get('cloud_derived_half_card');resolved=None;ordinary=spec.get('cloud_derived_ordinary');bridged={}
    if ordinary is not None:
        # Opt-in in-place re-crop of an existing branded ordinary export: source pixels, plus one authentic logo only where a crop wholly excludes the baked logo; never verify_chain.
        import cloud_derived_ordinary as ordinary_source
        require(derived is None and spec.get('product_type')=='perfume' and spec.get('role') in ordinary_source.PHOTO_ROLES and spec.get('profiles') and not spec.get('card_designs'),'cloud-derived ordinary source re-crops only perfume studio_alt formats, never cards')
        require(not {'generation_binding','contract','master_sha256','notes_spec'}&set(spec),'cloud-derived ordinary source must not claim generation/master or notes')
        source=pinned(spec['source']);bridged={m:ordinary_source.resolve(ROOT,ordinary,spec['job'],spec['role'],ordinary_source.slot(spec['role'],m)) for m in spec['profiles']}
        require(all(source==Path(r['source']['path']) and spec['source']['sha256']==r['source']['sha256'] for r in bridged.values()),'spec source is not the resolved cloud-derived source')
    elif derived is None:
        source=pinned(spec['source']);binding=pinned(spec['generation_binding']);contract=pinned(spec['contract']);logo=pinned(spec['logo']);chain=verify_chain(binding,root=ROOT,master_path=source,expected_master_sha256=spec['source']['sha256']);require(chain['job']==spec['job'] and chain['role']==spec['role'] and chain['contract_sha256']==sha(contract),'generation provenance differs')
        # AGENTS r140: a print-marked master exports only with its passing identity gate; unmarked history is unchanged.
        import identity_gate;identity_gate.require_for_export(ROOT,json.loads(contract.read_text()),chain,spec.get('identity_gate'))
    else:
        # Opt-in Layout 1 replacement from a current cloud-verified ordinary export; never an original master or verify_chain.
        import cloud_derived_half_card as derived_source
        require(spec.get('product_type')=='perfume' and spec.get('card_designs')==[derived_source.DESIGN] and 'profiles' not in spec,'cloud-derived source renders only the perfume square-blur-r1 card')
        require(not {'generation_binding','contract','master_sha256'}&set(spec),'cloud-derived source must not claim generation binding/contract/master')
        resolved=derived_source.resolve(ROOT,derived,spec['job'],spec['role']);source=pinned(spec['source']);logo=pinned(spec['logo'])
        require(source==Path(resolved['source']['path']) and spec['source']['sha256']==resolved['source']['sha256'],'spec source is not the resolved cloud-derived source')
    profiles=json.loads((ROOT/'config/export-profiles.json').read_text())['profiles'];requested=spec.get('profiles',[]);designs=spec.get('card_designs',[]);require(len(set(requested))==len(requested) and set(requested)<=set(profiles),'unknown/duplicate profile');require(len(set(designs))==len(designs) and set(designs)<=DESIGNS,'unknown/duplicate card design');require(requested or designs,'no requested outputs');require(not designs or spec.get('product_type')=='perfume','cards perfume-only')
    with Image.open(source) as im:size=ImageOps.exif_transpose(im).size
    # Actual primary and contact stay separate; their union is protected, centred and excluded from overlays.
    measure=spec.get('measurements') or {};measurement_advisories=[];primary,contact,protect=measured_bounds(measure,size,measurement_advisories)
    # AGENTS r121: marked boxed studios centre ordinary crops on the measured bottle+box group, never on invented bounds.
    boxed=derived is None and ordinary is None and json.loads(contract.read_text()).get('boxed_group_centering_revision')==BOXED;group=bounds(measure['complete_group_box'],size) if boxed and measure.get('complete_group_box') and any((spec.get('crops') or {}).get(m) is None for m in requested) else None
    if bridged:
        # group_box only centres crops, measures group residuals and places logo exclusions; the measured primary/contact above is never replaced by it.
        group=bounds(measure['group_box'],size) if measure.get('group_box') else None;basis=measure.get('group_box_basis')
        require(all(list(size)==r['source']['dimensions'] for r in bridged.values()) and (group is not None or all((spec.get('crops') or {}).get(m) is not None for m in requested)),'decoded source dimensions and a measured group_box or explicit crop per format are required')
        require(basis is None or (isinstance(basis,str) and basis.strip() and group is not None and measure.get('complete_group_box') is None),'group_box_basis must describe a measured visible-source group_box; a complete group is never invented')
    notes_path=pinned(spec['notes_spec']) if designs else None;notes=json.loads(notes_path.read_text()) if notes_path else None
    artwork={n['id']:descriptor(ROOT/n['png']) for layer in (notes or {}).get('layers',[]) for n in layer['notes']}
    # Reserve native/mobile/layout names together, before any output write.
    names=['manifest.json']
    for member in requested+designs:
        filename=(spec.get('naming') or {}).get(member,member+'.png');require(Path(filename).name==filename and filename.endswith('.png'),'safe PNG filename required')
        names.extend([filename,Path(filename).stem+'-360.png',Path(filename).stem+'-layout.json'])
        if (spec.get('crops') or {}).get(member) is not None:crop_geometry(size,profiles[member]['size'] if member in profiles else [1440,1440],protect,spec['crops'][member])
    require(len(names)==len(set(names)),'native/mobile/layout filenames collide')
    # Baked logo (root authority): a crop wholly retaining the measured burned-in logo keeps source pixels; one wholly excluding it
    # gets exactly one authentic pinned-logo overlay; partial clipping fails here, before any output write.
    marks={}
    if bridged:
        baked=measure.get('baked_logo_box');require(baked is not None,'measured baked_logo_box required for cloud-derived ordinary crops');baked=bounds(baked,size)
        marks={m:ordinary_source.baked_logo(crop_geometry(size,profiles[m]['size'],group,(spec.get('crops') or {}).get(m))['crop_box_pixels'],baked) for m in requested}
        overlay_needed='excluded_authentic_overlay' in marks.values();require(bool(spec.get('logo'))==overlay_needed and (overlay_needed or 'logo_color' not in spec),'a hash-pinned logo is required exactly when a crop wholly excludes the baked logo')
        logo=pinned(spec['logo']) if overlay_needed else None
    output=(ROOT/spec['output_dir']).resolve();require(output.is_relative_to(ROOT/'outputs') and output!=ROOT/'outputs','output must be a new repository outputs subdirectory');require(not output.exists(),'use fresh immutable output directory');output.mkdir(parents=True)
    save(output/'manifest.json',{'revision':REVISION,'status':'in_progress_not_deliverable','spec':descriptor(spec_path),'exports':[],'quality_pass_claimed':False})
    exports=[]
    for member in requested+designs:
        target=profiles[member]['size'] if member in profiles else [1440,1440];defects=list(spec.get('known_defects',[]))+(resolved['inherited_defects'] if resolved else [])+(bridged[member]['inherited_defects'] if bridged else [])+measurement_advisories;preferred=(spec.get('crops') or {}).get(member);centering=None
        if preferred is None and member in DESIGNS:preferred,centering=implicit_card_crop(size,measure,protect,member,defects)
        geom=boxed_crop(size,target,protect,group,defects) if boxed and member in profiles and preferred is None else crop_geometry(size,target,group if bridged else protect,preferred);crop=geom['crop_box_pixels']
        geom.update(separate_losses(crop,primary,contact,protect))
        if centering:geom['half_card_centering']=centering
        if bridged:geom['baked_logo']={'box':baked,'classification':marks[member]};geom['group_centering'],advisories=ordinary_source.advisory(size,geom,group,basis);defects.extend(advisories)
        for key,label in (('measured_primary_edge_loss_pixels','primary_box'),('measured_contact_edge_loss_pixels','primary_contact_box')):
            edge=geom[key]
            if edge and any(edge.values()):defects.append('Actual measured '+label+' clipped: '+json.dumps(edge,sort_keys=True))
        unknown=('No measured primary_box; primary-object clipping is unverified (primary_contact_box is contact-only evidence, never the full object).' if contact else
                 'No measured primary_contact_box; necessary contact containment is unverified.' if primary else
                 'No measured primary_box or primary_contact_box; actual primary/contact clipping is unverified and no group_box is substituted.' if bridged else 'No available primary measurement; genuine centered crop unreviewed.')
        if (primary is None or contact is None) and unknown not in defects:defects.append(unknown)
        if member in profiles:
            frame=image_crop_frame(source,geom)
            # Cloud-derived ordinary: a wholly retained baked logo keeps source pixels; only a wholly excluded one gets one authentic overlay.
            if bridged and marks[member]=='retained_source_pixels':layout={'logo_reapplied':False,'baked_logo':geom['baked_logo'],'basis':'Crop/resize of an already-branded delivered export; measured baked logo wholly retained, source pixels only.'}
            else:
                zone=group if bridged else protect;boxes=[mapped(zone,crop,target)] if zone else [];overlay,layout=select_photo_logo(frame,c.logo_image(logo,spec.get('logo_color','#000000')),member,anchor='auto',color=spec.get('logo_color','#000000'),edge_padding_ratio=.065,exclusion_boxes=boxes);frame.alpha_composite(overlay)
                if bridged:layout={**layout,'logo_reapplied':True,'baked_logo':geom['baked_logo']}
        else:
            with Image.open(source) as im:scene=ImageOps.exif_transpose(im).convert('RGB').crop(tuple(crop))
            local=[protect[i]-crop[i%2] for i in range(4)] if protect else None;frame,layout=card(scene,logo,notes,member,local);defects.extend(layout.get('advisory_geometry_issues',[]))
        filename=(spec.get('naming') or {}).get(member,member+'.png');require(Path(filename).name==filename and filename.endswith('.png'),'safe PNG filename required');path=output/filename;require(not path.exists(),'duplicate output filename');frame.convert('RGB').save(path);mobile=path.with_name(path.stem+'-360.png');require(not mobile.exists(),'mobile sidecar collision');frame.convert('RGB').resize((360,round(360*target[1]/target[0])),Image.Resampling.LANCZOS).save(mobile)
        layout_path=path.with_name(path.stem+'-layout.json');require(not layout_path.exists(),'layout sidecar collision');save(layout_path,layout)
        exports.append({'asset_id':(spec.get('asset_ids') or {}).get(member,f"{spec['job']}-{spec['role']}-firsttry-{member}"),'job':spec['job'],'role':spec['role'],'profile':member if member in profiles else 'square','card_design':member if member in DESIGNS else None,'member':member,'native':{**descriptor(path),'dimensions':target},'mobile':{**descriptor(mobile),'dimensions':[360,round(360*target[1]/target[0])]},'layout':descriptor(layout_path),'geometry':geom,'source_asset_id':spec.get('source_asset_id'),'source':spec['source'],**({'cloud_derived_half_card':derived,'cloud_derived_provenance':resolved} if resolved else {'cloud_derived_ordinary':ordinary,'cloud_derived_provenance':bridged[member]} if bridged else {'generation_binding':spec['generation_binding'],'contract':spec['contract'],**({'identity_gate':spec['identity_gate']} if spec.get('identity_gate') else {})}),'known_defects':defects,'quality_status':'known_defects_or_unreviewed','quality_pass_claimed':False,'visual_review_performed':False})
    for d in [spec['source'],*([derived] if resolved else [ordinary] if bridged else [spec['generation_binding'],spec['contract']]),*([spec['logo']] if spec.get('logo') else []),*artwork.values(),*([spec['notes_spec']] if notes else [])]:pinned(d)
    if resolved:require(derived_source.resolve(ROOT,derived,spec['job'],spec['role'])==resolved,'cloud-derived source/target changed during export')
    if bridged:require(all(ordinary_source.resolve(ROOT,ordinary,spec['job'],spec['role'],ordinary_source.slot(spec['role'],m))==r for m,r in bridged.items()),'cloud-derived ordinary source/targets changed during export')
    result={'revision':REVISION,'status':'complete_technical_advisory','job':spec['job'],'role':spec['role'],'created_at':datetime.now(timezone.utc).isoformat(),'spec':descriptor(spec_path),'renderer':descriptor(__file__),'profile_config':descriptor(ROOT/'config/export-profiles.json'),'logo':spec.get('logo'),'notes_spec':spec.get('notes_spec'),'exports':exports,'note_artwork':artwork,'renderer_dependencies':{name:descriptor(ROOT/'scripts'/name) for name in ['card_crop_planner.py','export_media.py','compose_image_set.py','scent_card_blur.py','scent_card_surround.py','fixed_card_logo.py','fixed_logo_slots.py']+(['cloud_derived_half_card.py'] if resolved else [])+(['cloud_derived_half_card.py','cloud_derived_ordinary.py'] if bridged else [])},'new_model_calls':0,'shared_state_mutations':False,'quality_pass_claimed':False,'visual_review_performed':False,'delivery_status':'Not uploaded by adapter'};save(output/'manifest.json',result);return result
if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('spec');a=p.parse_args();r=run(a.spec);print(json.dumps({'revision':REVISION,'exports':len(r['exports'])}))

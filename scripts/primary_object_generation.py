"""New primary-object guide/compiler branch; historical profile bytes are untouched."""
import json
from pathlib import Path
from primary_object_framing import REVISION,GUIDE_REVISION,COMPILER,require

PROFILES=('framing-direct-reference-r4-necklace-loop','framing-direct-reference-r5-role-palette')
# AGENTS r117 opt-in: the creative original inspires light, materials and scene idea; layout/support adapt to this product.
ADAPTATION='creative-adaptation-r1'
ADAPT=': inspiration, not copy; use its light, materials, rich scene idea; adapt layout/support to this product; replace products/branding.'
ADAPT_CREATIVE=' Adapt its props; no scent-note decor.'
# AGENTS r119 future default: perfumes show exactly one authentic bottle and a real-world hero; other categories compile as r1.
ADAPTATION_R2='creative-adaptation-r2'
ADAPT_R2=': inspiration, not copy; use its light, materials, rich scene/decor; adapt layout/support; remove all its bags/products/branding; exactly one authentic bottle.'
HERO_R2='- Hero: genuine real-world location, never a constructed studio.'
# r2 only: compact boilerplate so the clearer clause still fits 150 words.
TAIL_R2=('- Photorealistic4:3; attachments connected; never omit/invent; no padding/filler/added text/logos.','- Never render guide markings.')
def adaptation(d):
    """Returns the revision; absent marker keeps historical prompts, request bodies and ids byte-identical."""
    if 'creative_adaptation_revision' not in d:return False
    require(d['creative_adaptation_revision'] in (ADAPTATION,ADAPTATION_R2),'unsupported creative_adaptation_revision')
    require('scene_reference_revision' not in d,'creative adaptation cannot stack copy-fidelity scene_reference_revision')
    return d['creative_adaptation_revision']

# AGENTS r124 future default: each photograph's chosen light replaces the creative original's; the palette colours the set, never the light.
LIGHTING='lighting-choice-r1'
ADAPT_LIT=': inspiration, not copy; use its rich scene/decor/materials; adapt layout/support/light to this product; replace products/branding.'
ADAPT_R2_LIT=': inspiration, not copy; use its rich scene/decor/materials; adapt layout/support/light; remove all its bags/products/branding; exactly one authentic bottle.'
LIGHT_LINE='- Light: {}, {}; backdrop/surfaces/props palette: {}; preserve product/ingredient colors.'
# One compact tail keeps the boxed worst case within 150 words.
TAIL_LIT='- Photorealistic4:3; attachments connected; never omit/invent; no padding/filler/added text/logos/guide markings.'
def lighting(d):
    """Returns (setup, key colour); absent marker keeps historical prompts, request bodies and ids byte-identical."""
    if 'lighting_choice_revision' not in d:return None
    require(d['lighting_choice_revision']==LIGHTING,'unsupported lighting_choice_revision')
    require(bool(adaptation(d)),'lighting choice requires creative adaptation')
    from image_set_direction import VOCABULARY
    light=d.get('lighting') if isinstance(d.get('lighting'),dict) else {}
    setup,sources=light.get('light_setup'),light.get('sources')
    colour=sources[0].get('colour') if isinstance(sources,list) and sources and isinstance(sources[0],dict) else None
    require(isinstance(setup,str) and setup in VOCABULARY['light_setup'],'lighting.light_setup must use the typed vocabulary')
    require(isinstance(colour,str) and colour.isprintable() and colour==colour.strip() and not colour.startswith('-') and bool(colour.rstrip('.')),'lighting.sources[0].colour: one plain phrase for the key source, listed first')
    return setup.replace('_',' '),colour.rstrip('.')

# AGENTS r133 opt-in: recognizable decor with breathing room; same words as r124's rich clause, four fewer than r116 clusters.
RESTRAINT='creative-restraint-r1'
CALM_LIT=': inspiration, not copy; use its scene/materials, uncluttered/spacious; adapt layout/support/light to this product; replace products/branding.'
CALM_R2_LIT=': inspiration, not copy; use its scene/materials, uncluttered/spacious; adapt layout/support/light; remove all its bags/products/branding; exactly one authentic bottle.'
CALM_NOTES=' Restrained recognizable accents: {}; open space; avoid added scattered petals.'
CALM_CREATIVE=' Few adapted props; no scent-note decor.'
def restraint(d):
    """True only for marked contracts; absent marker keeps prompts, request bodies and ids byte-identical."""
    if 'creative_restraint_revision' not in d:return False
    require(d['creative_restraint_revision']==RESTRAINT,'unsupported creative_restraint_revision')
    require(lighting(d) is not None,'creative restraint requires lighting choice')
    require('studio_ingredient_style' not in d,'creative restraint replaces studio-ingredient-clusters-r1; omit studio_ingredient_style')
    return True

# AGENTS r121 opt-in: marked boxed perfume studios center the bottle and closed box as one group.
BOXED='boxed-group-centering-r1'
BOXED_LINE='- Final guide: natural focal scale; center bottle and box as one group; intact whole bottle, cap, base and label and contact inside its region.'
BOXED_GUIDANCE='Center the intact bottle and its closed matching box together as one compact group in this shared actual-format region at natural focal scale; the bottle and necessary contact stay inside it. Rich original scenery and decor may extend beyond it. Never render guide markings.'
def boxed_group(d):
    """True only for marked boxed perfume studios; absent marker keeps prompts, guides, bodies and ids byte-identical."""
    if 'boxed_group_centering_revision' not in d:return False
    require(d['boxed_group_centering_revision']==BOXED,'unsupported boxed_group_centering_revision')
    require(d.get('product_type','perfume')=='perfume' and d.get('role')!='hero' and d.get('packaging_visible') is True,'boxed group centering applies only to perfume studios showing the closed box')
    require(adaptation(d)==ADAPTATION_R2,'boxed group centering requires creative-adaptation-r2')
    return True

# Source-presentation opt-in: the sourced perfume shows an exposed atomizer, so the protected primary names it instead of a cap.
CLOSURE='exposed-atomizer-framing-r1'
CAP_PRIMARY,ATOMIZER_PRIMARY='whole bottle, cap, base and label','whole bottle, exposed atomizer, base and label'
def closure(d):
    """True only for marked new perfumes; never inferred from free text; absent marker keeps bytes and ids."""
    if 'primary_closure_revision' not in d:return False
    require(d['primary_closure_revision']==CLOSURE,'unsupported primary_closure_revision')
    require(d.get('product_type','perfume')=='perfume','exposed-atomizer framing is perfume-only')
    require(adaptation(d)==ADAPTATION_R2,'exposed-atomizer framing requires creative-adaptation-r2')
    return True

# Opt-in: typed composition pose/viewpoint plus one authored location/action phrase reach the prompt.
PHYSICAL='physical-direction-r1'
PHYSICAL_WORDS=15
# The physical line replaces the role line, keeping its meaning so the budget stays near 150.
ROLE_LINES=(HERO_R2,'- Genuine context hero.','- Deliberately constructed studio set; no lifestyle context.')
PHYSICAL_ROLE={HERO_R2:'- Real-world location, never a studio: ','- Genuine context hero.':'- Genuine context hero: ',ROLE_LINES[2]:'- Constructed studio set: '}
def physical(d):
    """Returns (phrase, typed pose/view words); absent marker keeps prompts, bodies and ids byte-identical."""
    if 'physical_direction_revision' not in d:
        require('physical_direction' not in d,'physical_direction requires physical_direction_revision');return None
    require(d['physical_direction_revision']==PHYSICAL,'unsupported physical_direction_revision')
    require(bool(adaptation(d)),'physical direction requires creative adaptation')
    from image_set_direction import VOCABULARY
    comp=d.get('composition') if isinstance(d.get('composition'),dict) else {}
    pose,view=comp.get('pose'),comp.get('viewpoint')
    require(pose in VOCABULARY['pose'] and view in VOCABULARY['viewpoint'],'physical direction needs typed composition pose and viewpoint')
    text=d.get('physical_direction')
    require(isinstance(text,str) and text.isprintable() and text==text.strip() and not text.startswith('-') and bool(text.rstrip('.')),'physical_direction: one plain authored phrase')
    require(len(text.split())<=PHYSICAL_WORDS,'physical_direction exceeds15words')
    # Typed tokens verbatim, like r124's light setup; the authored phrase carries the readable detail.
    typed=pose.replace('_',' ')+('' if pose=='upright' else ', never upright')+', '+view.replace('_',' ')+' view'
    return text.rstrip('.'),typed

# AGENTS r138 opt-in: a product posed off upright keeps its printed logo/text fixed to its own body, turning with it;
# generators otherwise re-level the print for the viewer. Absent marker or upright pose keeps prompt bytes.
PRINT='print-orientation-r1'
PRINT_NOUN={'perfume':'bottle','handbag':'bag','jewelry':'piece'}
PRINT_CLAUSE='; logo/text rotate with {}, never straightened'
def print_orientation(d):
    """True only for marked contracts; absent marker keeps prompts, request bodies and ids byte-identical."""
    if 'print_orientation_revision' not in d:
        require('print_orientation_reference' not in d,'print_orientation_reference requires print-orientation-r2');return False
    require(d['print_orientation_revision'] in (PRINT,PRINT_R2),'unsupported print_orientation_revision')
    require(physical(d) is not None,'print orientation requires physical direction')
    if d['print_orientation_revision']==PRINT_R2:
        require((d.get('composition') or {}).get('pose') in TURNED_POSES,'a turned reference is for a product turned in the frame (lying_on_side or rotated_in_plane)')
        require(not any(k in d for k in ('variant_group','row_product_group','input_sheets')),'a turned reference is for single-identity contracts')
        require(isinstance(d.get('print_orientation_reference'),dict),'print-orientation-r2 needs print_orientation_reference')
    else:
        require('print_orientation_reference' not in d,'print_orientation_reference requires print-orientation-r2')
    return True

# AGENTS r140 opt-in: the generator copies print direction from what it sees. print-orientation-r2 adds an exact
# 90-degree rotation of one authentic original, turned to the requested pose, as an identity input right after the
# originals; the pose line then points to it. The copy is re-derived pixel-for-pixel on every build and replay.
PRINT_R2='print-orientation-r2'
TURN_DERIVATION='exact-rotation-r1'
TURNED_POSES=('lying_on_side','rotated_in_plane')
PRINT_CLAUSE_R2='; logo/text exactly as original {}'
def print_reference(d,contract_path,root):
    """The verified turned-original model input of a print-orientation-r2 contract, else None."""
    if not print_orientation(d) or d['print_orientation_revision']!=PRINT_R2:return None
    from PIL import Image
    import hashlib
    rotations={'clockwise_90':Image.Transpose.ROTATE_270,'counterclockwise_90':Image.Transpose.ROTATE_90}
    ref=d['print_orientation_reference']
    require(set(ref)=={'path','sha256','source_sha256','rotation'} and ref['rotation'] in rotations,'print_orientation_reference: path, sha256, source_sha256 and rotation clockwise_90|counterclockwise_90')
    sources=[x for x in d['product_inputs'] if x.get('model_input') and x.get('sha256')==ref['source_sha256']]
    require(len(sources)==1,'the turned reference must rotate exactly one authentic model-input original')
    base,root=Path(contract_path).resolve().parent,Path(root).resolve()
    digest=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
    src,out=(base/sources[0]['path']).resolve(),(base/ref['path']).resolve()
    require(out.is_file() and out.is_relative_to(root) and digest(out)==ref['sha256'] and digest(src)==ref['source_sha256'],'turned reference or its original changed')
    with Image.open(src) as a,Image.open(out) as b:
        require(a.mode in ('RGB','RGBA','L','LA','P'),'unsupported colour mode for an exact turned reference')
        require((a.getexif().get(0x0112) or 1)==1 and (b.getexif().get(0x0112) or 1)==1,'an EXIF orientation on the original or the turned copy would display other pixels than the stored ones')
        turned=a.transpose(rotations[ref['rotation']])
        # Pixels alone are palette indices for P images: palette, transparency and colour profile must match too.
        require(turned.mode==b.mode and turned.size==b.size and turned.tobytes()==b.tobytes() and turned.getpalette()==b.getpalette()
                and a.info.get('transparency')==b.info.get('transparency') and a.info.get('icc_profile')==b.info.get('icc_profile'),
                'turned reference must be the exact pixel rotation of its original, with the same palette, transparency and colour profile')
    return {'path':str(out.relative_to(root)),'sha256':ref['sha256'],'use':'identity_material_only','derived':TURN_DERIVATION,
            'rotated_from_sha256':ref['source_sha256'],'rotation':ref['rotation']}


# jewelry-components-hidden-clasp-r1: only when a shown identity's fastening is truthfully unknown;
# otherwise prompt bytes and request ids are unchanged.
HIDDEN_FASTENING_LINE='- Where originals never show a fastening, keep it out of view; never invent or copy one from another variant.'
def hidden_fastening(d):
    if d.get('product_type')!='jewelry':return False
    from product_types import HIDDEN_CLASP_REVISION
    from variant_group import validate as variant_group,shown
    import row_product_group
    g=variant_group(d);row=row_product_group.validate(d)
    identities=[v['identity'] for v in shown(d,g)] if g else [m['identity'] for m in row['members']] if row else [d.get('jewelry_identity') or {}]
    return any((i.get('jewelry_configuration') or {}).get('revision')==HIDDEN_CLASP_REVISION for i in identities)

# Opt-in bracelet-body-components-r1: a sourced bracelet's protected item names no chain or other part;
# absent marker keeps the historical bracelet line, prompts, request bodies and ids byte-identical.
BRACELET='bracelet-body-components-r1'
BRACELET_PRIMARY='complete bracelet body and authentic components'
def bracelet_primary(d):
    if 'bracelet_primary_revision' not in d:return False
    require(d['bracelet_primary_revision']==BRACELET,'unsupported bracelet_primary_revision')
    cfg=(d.get('jewelry_identity') or {}).get('jewelry_configuration') or {}
    require(d.get('product_type')=='jewelry' and cfg.get('kind')=='bracelet','bracelet primary wording applies only to sourced bracelet jewelry')
    require(bool(adaptation(d)),'bracelet primary wording requires creative adaptation')
    return True

def validate_contract(d):
    require(d.get('framing_policy_revision')==REVISION,'unsupported generation policy marker')
    require(d.get('prompt_profile') in PROFILES,'primary generation uses supported r4/r5 direct profile')
    require(not any(k in d for k in ('framing_repair_revision','edit_source','necklace_loop_layout_revision')),'new primary guide cannot stack historical edit/layout pilots')
    from photo_set import workflow_fields
    require(bool(workflow_fields(d)),'primary generation requires five-photo enrollment')
    kind=d.get('product_type','perfume')
    if kind=='jewelry':
        from product_types import validate_jewelry_configuration
        cfg=validate_jewelry_configuration((d.get('jewelry_identity') or {}).get('jewelry_configuration'),hidden_clasp=True)
        if cfg['kind'] in ('necklace','pendant'):
            require(d['prompt_profile']==PROFILES[0] and all(cfg['components'][k]['included'] for k in ('chain','clasp','pendant')),'necklace retains sourced chain/clasp/pendant identity')
    adaptation(d);boxed_group(d);lighting(d);closure(d);physical(d);bracelet_primary(d)
    restraint(d);print_orientation(d)
    from variant_group import validate as variant_group
    variant_group(d)
    import row_product_group  # AGENTS r136: absent key keeps every byte; present key validates every member
    row=row_product_group.validate(d)
    if row and kind=='jewelry':
        from product_types import validate_jewelry_configuration
        for m in row['members'][1:]:  # the lead is checked above; every other member meets the same sourced rule
            cfg=validate_jewelry_configuration(m['identity'].get('jewelry_configuration'),hidden_clasp=True)
            if cfg['kind'] in ('necklace','pendant'):
                require(all(cfg['components'][k]['included'] for k in ('chain','clasp','pendant')),'necklace member '+m['id']+' retains sourced chain/clasp/pendant identity')
    return kind

def guide_metadata(width,height,kind,jewelry_configuration=None,boxed=False,restrained=False):
    meta=plain_guide_metadata(width,height,kind,jewelry_configuration)
    if boxed:
        require(kind=='perfume','boxed group guide is perfume-only')
        meta.update(boxed_group_centering=BOXED,guidance=BOXED_GUIDANCE)
    # AGENTS r133 opt-in: neutral scenery wording, boxed instructions kept; absent marker keeps historical metadata and pixels.
    if restrained:meta.update(creative_restraint_revision=RESTRAINT,guidance=meta['guidance'].replace('Rich original scenery','Original scenery'))
    return meta

def plain_guide_metadata(width,height,kind,jewelry_configuration=None):
    from image_crop_guide import build,sha,ROOT
    from target_framing import metadata
    # Same real output-format intersection; scale pertains to the primary only,
    # never the full extent of scenery or optional peripheral components.
    probe=metadata(width,height,kind,{'width_fraction':.01,'height_fraction':.01},ROOT)
    region=probe['protected_region'];cx,cy=width/2,height/2
    footprint=[cx-(region[2]-region[0])*.4,cy-(region[3]-region[1])*.4,cx+(region[2]-region[0])*.4,cy+(region[3]-region[1])*.4]
    if kind=='jewelry':
        from product_types import validate_jewelry_configuration
        require(jewelry_configuration is not None,'primary jewelry guide needs sourced configuration')
        jewelry_configuration=validate_jewelry_configuration(jewelry_configuration,hidden_clasp=True)
    return {'revision':GUIDE_REVISION,'framing_policy_revision':REVISION,'product_type':kind,'master_size':[width,height],'crop_boxes':probe['crop_boxes'],'card_crops':probe['card_crops'],'export_profiles_sha256':probe['export_profiles_sha256'],'protected_region':region,'protected_region_normalized':[v/(width if i%2==0 else height) for i,v in enumerate(region)],'intended_primary_footprint':footprint,'primary_scale_target':'natural focal object; intended footprint advisory, actual primary identity/format fit decides','jewelry_configuration':jewelry_configuration,'guidance':'Keep the intact primary object and necessary contact inside this shared actual-format region at natural focal scale. Rich original scenery, secondary packaging and decor may extend beyond it. Authentic attachments stay connected; reviewed peripheral tails may cross derivative edges. Never render guide markings.'}

def draw(meta):
    from PIL import Image,ImageDraw,ImageFont
    w,h=meta['master_size'];im=Image.new('RGB',(w,h),'#f2f0eb');d=ImageDraw.Draw(im);font=ImageFont.truetype('/System/Library/Fonts/Supplemental/Arial.ttf',max(12,round(w/70)))
    d.rectangle(meta['protected_region'],outline='#8f9996',width=2);d.rectangle(meta['intended_primary_footprint'],fill='#d7ede3',outline='#087d4c',width=max(4,w//220))
    label='BOTTLE + CLOSED BOX: CENTER AS ONE GROUP\nRICH DECOR MAY EXTEND PAST CROPS' if meta.get('boxed_group_centering') else 'RICH DECOR / SECONDARY BOX MAY EXTEND PAST CROPS'
    if meta.get('creative_restraint_revision'):label=label.replace('RICH DECOR','SCENERY')
    d.multiline_text((w*.03,h*.03),'PRIMARY OBJECT: WHOLE IN EVERY FORMAT\nNATURAL FOCAL SCALE; TARGET IS ADVISORY\n'+label+'\nIDENTITY AND ATTACHMENTS REMAIN AUTHENTIC\nPLANNING ONLY: NEVER RENDER MARKINGS',font=font,fill='#253d33',spacing=6)
    return im

def validate_guide(d,contract_path,root):
    from PIL import Image
    from image_crop_guide import metadata,sha
    kind=validate_contract(d);binding=d.get('framing_guidance') or {};size=binding.get('master_size')
    require(binding.get('revision')==GUIDE_REVISION and binding.get('product_type')==kind,'primary policy requires matching new guide')
    require(isinstance(size,list) and len(size)==2,'native guide dimensions required')
    cfg=(d.get('jewelry_identity') or {}).get('jewelry_configuration')
    expected=metadata(*size,kind,revision=GUIDE_REVISION,jewelry_configuration=cfg,boxed_group=boxed_group(d),restrained_decor=restraint(d))
    records=d.get('crop_guide');require(isinstance(records,list) and len(records)==1,'one final primary guide required')
    record=records[0];base=Path(contract_path).resolve().parent;root=Path(root).resolve()
    def pin(desc):
        require(isinstance(desc,dict) and isinstance(desc.get('path'),str),'guide descriptor missing')
        p=(base/desc['path']).resolve();require(p.is_file() and p.is_relative_to(root) and sha(p)==desc.get('sha256'),'guide bytes changed or outside project');return p
    image=pin(record);meta=pin(record.get('metadata'));require(image.suffix.lower()=='.png' and meta==image.with_suffix('.json'),'adjacent PNG/JSON guide required')
    expected['sha256']=record['sha256'];require(json.loads(meta.read_text())==expected,'primary guide metadata differs')
    with Image.open(image) as im:require(im.format=='PNG' and im.mode=='RGB' and im.size==tuple(size) and im.tobytes()==draw(expected).tobytes(),'primary guide pixels differ')
    return {'path':str(image.relative_to(root)),'sha256':record['sha256'],'use':'composition_guide_only','identity_authority':False},expected['guidance']+'\n',expected

def prompt(d,name,inputs,framing):
    kind=validate_contract(d);require(framing and framing[2]['revision']==GUIDE_REVISION,'primary prompt requires primary guide')
    boxed=boxed_group(d);require(framing[2].get('boxed_group_centering')==(BOXED if boxed else None),'boxed studio prompt and guide must match')
    calm=restraint(d);require(framing[2].get('creative_restraint_revision')==(RESTRAINT if calm else None),'restrained prompt and guide must match')
    require(not any(x['use'] not in ('identity_material_only','creative_style_only','composition_guide_only') for x in inputs),'primary prompt requires only direct originals and guide')
    order=[{'identity_material_only':0,'creative_style_only':1,'composition_guide_only':2}[x['use']]for x in inputs]
    require(order==sorted(order) and order[-1]==2 and order.count(2)==1,'authentic originals first, creative next, guide last')
    identity=','.join(str(x['index'])for x in inputs if x['use']=='identity_material_only');creative=','.join(str(x['index'])for x in inputs if x['use']=='creative_style_only');require(bool(identity) and bool(creative),'direct authentic and creative originals required')
    from studio_set import validate,required,VARIETY,CREATIVE,STYLE,CLUSTERS
    notes=validate(d)
    if required(d):require(notes is not None,'perfume studio requires verified ingredient-set metadata')
    primary={'perfume':ATOMIZER_PRIMARY if closure(d) else CAP_PRIMARY,'handbag':'bag body, defining shape and hardware','jewelry':'defining jewelry design and authentic connections'}[kind]
    cfg=(d.get('jewelry_identity') or {}).get('jewelry_configuration') or {}
    if kind=='jewelry' and cfg.get('kind')=='bracelet':primary=BRACELET_PRIMARY if bracelet_primary(d) else 'complete bracelet body and defining chain'
    if kind=='jewelry' and cfg.get('kind') in ('necklace','pendant'):primary='central pendant/design; chain stays authentic and connected'
    # jewelry-earrings-r1: both earrings of the sourced pair; an asymmetric pair is never mirrored.
    if kind=='jewelry' and cfg.get('kind')=='earrings':
        primary='earring pair, '+('each its own sourced design, never mirrored' if cfg['pair']['symmetry']=='asymmetric' else 'both matching')+', with authentic fastenings'
    # AGENTS r118 opt-in: grouped roles protect every declared variant; focus roles keep their bytes.
    from variant_group import clause as variant_clause
    from input_sheets import clause as sheet_clause  # AGENTS r120: marked sheets map image.tile
    # AGENTS r136: a joint row shows every distinct named product in every role; never called variants.
    import row_product_group
    row=row_product_group.validate(d)
    group=sheet_clause(d,inputs) or (row_product_group.clause(d,inputs) if row else variant_clause(d,inputs))
    if group:primary=("each product's " if row else "every variant's ")+primary
    packaging=''
    if kind=='perfume':
        packaging=' Show its authentic fully closed matching box.' if d.get('packaging_visible') else ' No packaging.'
    adapted=adaptation(d);r2=adapted==ADAPTATION_R2 and kind=='perfume';lit=lighting(d)
    clause=(ADAPT_R2 if r2 else ADAPT) if adapted else ': keep its rich set, surfaces, layers, props/light; ignore its product size/placement; replace depicted products/branding.'
    if lit:clause=ADAPT_R2_LIT if r2 else ADAPT_LIT
    if calm:clause=CALM_R2_LIT if r2 else CALM_LIT
    lines=['- Final guide: natural focal scale; intact '+primary+' and visible contact inside its region. Secondary scenery may cross crop edges.', '- '+name+': originals '+identity+' alone govern identity/proportions.', '- Creative '+creative+clause+packaging]
    if boxed:lines[0]=BOXED_LINE.replace(CAP_PRIMARY,ATOMIZER_PRIMARY) if closure(d) else BOXED_LINE
    if notes:lines[-1]+=CALM_NOTES.format(notes) if calm else CLUSTERS.format(notes) if d.get('studio_ingredient_style')==STYLE else ' Ingredient props: '+notes+'.'
    elif d.get('studio_set_revision')==VARIETY:lines[-1]+=(CALM_CREATIVE if calm else ADAPT_CREATIVE) if adapted else CREATIVE
    if group:lines.append(group)
    if hidden_fastening(d):lines.append(HIDDEN_FASTENING_LINE)
    # Opt-in exact sheet-brief props (source-brief-props-r1); absent keeps bytes.
    from source_brief_props import clause as brief_props
    lines+=brief_props(d)
    lines+=['- Palette: '+', '.join(d['palette'])+' for set only; preserve product/ingredient colors.','- Genuine context hero.' if d['role']=='hero' else '- Deliberately constructed studio set; no lifestyle context.','- Authentic attachments connected; never omit/invent. Photorealistic4:3; no padding/filler/added text/logos.','- Last image is planning only; never render markings.']
    if r2:lines[-3:]=[HERO_R2 if d['role']=='hero' else lines[-3],*TAIL_R2]
    # r124: the chosen light shares the palette line, which colours the set only; one compact tail for every category.
    if lit:lines[-4]=LIGHT_LINE.format(*lit,', '.join(d['palette']));lines[-2:]=[TAIL_LIT]
    # physical-direction-r1: the role line moves up, right after the creative clause, carrying pose, view and action.
    phys=physical(d)
    if phys:
        role=[x for x in lines if x in ROLE_LINES];require(len(role)==1,'physical direction needs one role line')
        # r138: off-upright poses lock the print to the product; several shown items each keep their own.
        turned=[x['index'] for x in inputs if x.get('derived')==TURN_DERIVATION]
        require(len(turned)==(1 if print_orientation(d) and d['print_orientation_revision']==PRINT_R2 else 0),'print-orientation-r2 sends exactly one turned original')
        turn=(PRINT_CLAUSE_R2.format(turned[0]) if turned else PRINT_CLAUSE.format(('each ' if group else '')+PRINT_NOUN[kind])) if print_orientation(d) and d['composition']['pose']!='upright' else ''
        lines.remove(role[0]);lines.insert(3,PHYSICAL_ROLE[role[0]]+phys[0]+'; '+phys[1]+turn+'.')
    from image_request import append_source_constraints
    append_source_constraints(lines,d)
    result='\n'.join(lines)+'\n';require(len(result.split())<=150,'prompt exceeds150words; shorten metadata, never truncate')
    return result

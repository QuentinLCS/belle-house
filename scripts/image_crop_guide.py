#!/usr/bin/env python3
"""Draw deterministic planning-only crop maps; never finished artwork."""
import argparse, hashlib, json, math, textwrap
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont
ROOT=Path(__file__).resolve().parents[1]
LEGACY_REVISION='full-product-framing-r1'
REVISION='full-product-framing-r2'
CATEGORY_REVISION='full-product-framing-r3-perfume-only-cards'
PRIMARY_REVISION='full-product-framing-r4-primary'
JEWELRY_REVISION='full-jewelry-framing-r1-components'
NECKLACE_REVISION='full-jewelry-framing-r2-necklace-loop'
NECKLACE_FLAT_REVISION='full-jewelry-framing-r3-flat-loop'
SUPPORTED_REVISIONS={NECKLACE_FLAT_REVISION,NECKLACE_REVISION,JEWELRY_REVISION,LEGACY_REVISION,REVISION,CATEGORY_REVISION,PRIMARY_REVISION}
TARGET_REVISION='full-product-framing-r5-target-footprint'
SUPPORTED_REVISIONS.add(TARGET_REVISION)
AUTHENTIC_LAYOUT_REVISION='full-product-framing-r6-authentic-layout'
SUPPORTED_REVISIONS.add(AUTHENTIC_LAYOUT_REVISION)
COMPLETE_GROUP_REVISION='full-product-framing-r7-authentic-complete-group'
SUPPORTED_REVISIONS.add(COMPLETE_GROUP_REVISION)
OBJECT_REVISION='full-product-framing-r8-primary-object'
SUPPORTED_REVISIONS.add(OBJECT_REVISION)
PRODUCTS={'perfume':'ENTIRE BOTTLE + CAP + BASE', 'handbag':'ENTIRE BAG + HANDLES + ATTACHED STRAPS', 'jewelry':'ENTIRE JEWELRY + CHAIN + CLASP'}
def sha(path):return hashlib.sha256(Path(path).read_bytes()).hexdigest()
def build(width=1536,height=1152):
    profiles=json.loads((ROOT/'config/export-profiles.json').read_text())['profiles']
    boxes={}
    for name,p in profiles.items():
        a,b=map(int,p['ratio'].split(':'));ratio=a/b
        w,h=(height*ratio,height) if width/height>ratio else (width,width/ratio)
        boxes[name]=[(width-w)/2,(height-h)/2,(width+w)/2,(height+h)/2]
    core=[max(b[0] for b in boxes.values()),max(b[1] for b in boxes.values()),min(b[2] for b in boxes.values()),min(b[3] for b in boxes.values())]
    return {'master_size':[width,height],'crop_boxes':boxes,'shared_core':core,'note':'Planning only. Omit every guide, frame, swatch and word from generated photograph. Actual measured subject crops must still pass QA.'}
def required_revision(product_type, jewelry_configuration=None):
    return JEWELRY_REVISION if product_type=='jewelry' and jewelry_configuration is not None else PRIMARY_REVISION

def metadata(width=1536,height=1152,product_type='perfume',revision=None,jewelry_configuration=None,necklace_loop_width_fraction=None,target_footprint=None,layout_source=None,complete_group=None,boxed_group=False,restrained_decor=False):
    if product_type not in PRODUCTS:raise ValueError('Unsupported planning product type')
    revision=revision or required_revision(product_type,jewelry_configuration)
    if type(width) is not int or type(height) is not int or width<256 or height<256 or width*3!=height*4:
        raise ValueError('Still planning guide requires an exact 4:3 master, minimum256px')
    if revision not in SUPPORTED_REVISIONS:raise ValueError('Unsupported planning guide revision')
    if revision == OBJECT_REVISION:
        from primary_object_generation import guide_metadata
        return guide_metadata(width,height,product_type,jewelry_configuration,boxed_group,restrained_decor)
    if boxed_group:raise ValueError('Boxed group centering requires the primary-object guide')
    if restrained_decor:raise ValueError('Restrained decor requires the primary-object guide')
    if revision == COMPLETE_GROUP_REVISION:
        from complete_group_layout import metadata as group_metadata
        return group_metadata(width,height,product_type,target_footprint,layout_source,complete_group,ROOT)
    if revision == AUTHENTIC_LAYOUT_REVISION:
        from authentic_layout import metadata as layout_metadata
        return layout_metadata(width,height,product_type,target_footprint,layout_source,ROOT)
    if revision == TARGET_REVISION:
        from target_framing import metadata as target_metadata
        return target_metadata(width,height,product_type,target_footprint,ROOT)
    if revision == NECKLACE_FLAT_REVISION:
        data=metadata(width,height,product_type,revision=NECKLACE_REVISION,jewelry_configuration=jewelry_configuration)
        target=necklace_loop_width_fraction
        if type(target) not in (int,float) or not .05<=target<=data['maximum_union_fraction'][0]:
            raise ValueError('Flat necklace loop target must fit the actual safe area')
        data.update(revision=NECKLACE_FLAT_REVISION,necklace_loop_width_fraction=target,
                    planning_silhouette='flat-closed-loop-clasp-pendant-r1',component_label='FLAT COMPLETE LOOP + EXPOSED CLASP + PENDANT')
        data['guidance']+=' Lay every chain section flat on a real visible surface; no upright/floating chain or parts behind props. Diagram scale equals the target; schematic only, authentic inputs define geometry.'
        return data
    if revision == NECKLACE_REVISION:
        from product_types import validate_jewelry_configuration
        cfg=validate_jewelry_configuration(jewelry_configuration)
        if product_type!='jewelry' or cfg['kind'] not in ('pendant','necklace') or not all(cfg['components'][k]['included'] for k in ('chain','clasp','pendant')):
            raise ValueError('Loop guide requires a sourced necklace or pendant with chain and clasp')
        data=metadata(width,height,product_type,revision=JEWELRY_REVISION,jewelry_configuration=cfg)
        data.update(revision=NECKLACE_REVISION,component_label='COMPLETE VISIBLE LOOP + CLASP + PENDANT',planning_silhouette='closed-loop-clasp-pendant-r1')
        data['guidance']+=' Arrange the entire chain as a compact closed visible loop; clasp and pendant exposed inside frame. Never continue chain beyond edges or behind props. Planning silhouette is not authentic geometry.'
        return data
    if revision == JEWELRY_REVISION:
        from product_types import validate_jewelry_configuration
        if product_type!='jewelry': raise ValueError('Jewelry components guide requires jewelry category')
        cfg=validate_jewelry_configuration(jewelry_configuration)
        data=metadata(width,height,product_type,revision=PRIMARY_REVISION)
        included=[k for k,v in cfg['components'].items() if v['included']]
        data.update(revision=JEWELRY_REVISION,jewelry_configuration=cfg,
                    component_label='COMPLETE '+cfg['kind'].upper()+' + '+', '.join(included).upper())
        data['guidance']=data['guidance'].replace('entire jewelry, chain, clasp','complete '+cfg['kind']+' and only its sourced included components: '+', '.join(included))
        data['guidance']+=' Never add excluded components; no invented chain or clasp.'
        return data
    if revision == PRIMARY_REVISION:
        legacy = metadata(width, height, product_type,
                          revision=REVISION if product_type == 'perfume' else CATEGORY_REVISION)
        candidates = [legacy['full_item_safe_box']]
        if product_type == 'perfume': candidates.append(legacy['card_item_safe_box'])
        margin = max(6, height * .01)
        reserve = [max(box[0] for box in candidates) + margin,
                   max(box[1] for box in candidates) + margin,
                   min(box[2] for box in candidates) - margin,
                   min(box[3] for box in candidates) - margin]
        normalized = [v / axis for v, axis in zip(reserve, [width, height, width, height])]
        legacy.update(revision=PRIMARY_REVISION, protected_region=reserve,
                      protected_region_normalized=normalized, planning_margin_px=margin,
                      maximum_union_fraction=[normalized[2]-normalized[0], normalized[3]-normalized[1]],
                      framing_priority='whole_product_containment_before_prominence',
                      guidance=primary_prompt(normalized, product_type))
        return legacy
    data=build(width,height);x,y,r,b=data['shared_core'];mx=(r-x)*.065;my=(b-y)*.065
    if revision==CATEGORY_REVISION and product_type!='perfume':
        data.update(revision=revision,product_type=product_type,export_profiles_sha256=sha(ROOT/'config/export-profiles.json'),
            full_item_safe_box=[x+mx,y+my,r-mx,b-my],
            guidance='Keep every item and essential support/contact inside the shared ordinary-crop intersection with margin; preserve authentic proportions and prominent body. Never clip handles/attached straps, chain/clasp or other authentic parts. Never render this guide.')
        return data
    # Width reserves the fixed half-photo card panel and surrounding labels.
    cx=(x+r)/2;half=(r-x)*.30
    if revision in {REVISION,CATEGORY_REVISION}:
        from scent_card_geometry import SIDE_LIST_LEFT
        # The blur card uses the furthest-right full-height square. Its integer
        # transition must still clear the entire protected union by 2%.
        blur_right=math.floor(round(height*(SIDE_LIST_LEFT-.005))-height*.02)-1
        margin=max(height*.01,6)
        half=min(width-height+blur_right-cx,height*.19)-margin
    data.update(revision=revision,product_type=product_type,export_profiles_sha256=sha(ROOT/'config/export-profiles.json'),
        full_item_safe_box=[x+mx,y+my,r-mx,b-my],card_item_safe_box=[cx-half,y+my,cx+half,b-my],
        guidance='Keep every item and essential support/contact inside the shared crop intersection with margin. Keep the full product union inside the narrower card reserve; preserve authentic proportions and prominent body. Never clip cap/base, handles/straps, chain/clasp or packaging. Never render this guide.')
    return data
def primary_prompt(box, product_type, aspect='4:3'):
    left, top, right, bottom = [v * 100 for v in box]
    whole = PRODUCTS[product_type].replace(' + ', ', ').lower()
    return (f'PRIMARY FRAMING REQUIREMENT. Output a {aspect} photograph. '
            f'The ENTIRE {whole}, every attached part, packaging when required, discrete support and local contact '
            f'must remain inside x {left:.2f}–{right:.2f} percent and y {top:.2f}–{bottom:.2f} percent '
            f'of the TOTAL image. Maximum complete-group width {right-left:.2f} percent and height {bottom-top:.2f} percent. '
            'This whole physical union, never the body alone, determines scale. '
            'Step the camera farther back to expose a broad continuous real scene until the whole group fits this rectangle. '
            'The surrounding real scene must occupy the rest of the frame; do not zoom in or use a close-up. '
            'Keep authentic proportions, physical support and readable identity within these primary bounds. '
            'Containment takes priority over a prominence target; never enlarge beyond the bounds, remove parts, '
            'invent measurements, stretch geometry, pad the image or add filler. '
            'The actual final guide image is composition-only, never product identity or scenery. '
            'Never render guide lines, words, borders or colored panels.')

def planning_image(data):
    if data['revision']==OBJECT_REVISION:
        from primary_object_generation import draw
        return draw(data)
    if data['revision']==COMPLETE_GROUP_REVISION:
        from complete_group_layout import draw
        return draw(data,ROOT)
    if data['revision']==AUTHENTIC_LAYOUT_REVISION:
        from authentic_layout import draw
        return draw(data,ROOT)
    if data['revision'] == TARGET_REVISION:
        from target_framing import draw
        return draw(data)
    width,height=data['master_size'];im=Image.new('RGB',(width,height),'#f2f0eb');d=ImageDraw.Draw(im)
    f=ImageFont.truetype('/System/Library/Fonts/Supplemental/Arial.ttf',max(12,round(width/70)))
    if data['revision'] in (PRIMARY_REVISION,JEWELRY_REVISION,NECKLACE_REVISION,NECKLACE_FLAT_REVISION):
        # One dominant whole-union rectangle, not competing nested crop outlines.
        box = data['protected_region']
        d.rectangle(box, fill='#d7ede3', outline='#087d4c', width=max(5, width//180))
        x, y, right, bottom = box
        label = data.get('component_label', 'WHOLE PRODUCT GROUP\nALL ATTACHED PARTS\nPACKAGING + SUPPORT\nFIT INSIDE THIS BOX')
        d.multiline_text((x+10,y+10), label, fill='#064a2e', font=f, spacing=6)
        bounds = data['protected_region_normalized']
        caption = (f'PRIMARY SAFE AREA: x {bounds[0]*100:.2f}-{bounds[2]*100:.2f}% '
                   f'y {bounds[1]*100:.2f}-{bounds[3]*100:.2f}%\n'
                   'WIDE REAL SCENE OUTSIDE THE BOX\nPLANNING ONLY: NEVER RENDER GUIDE OR FILLER')
        d.multiline_text((max(10,width*.04),height*.04), caption, fill='#253d33', font=f, spacing=6)
        if data['revision'] in (NECKLACE_REVISION,NECKLACE_FLAT_REVISION):
            # Positive schematic layout, not an item reconstruction or extra image product.
            cx=(x+right)/2; cy=(y+bottom)/2
            rx=width*data['necklace_loop_width_fraction']/2 if data['revision']==NECKLACE_FLAT_REVISION else width*.135
            ry=rx*.9 if data['revision']==NECKLACE_FLAT_REVISION else height*.18
            ink='#426b5b'; stroke=max(4,width//260)
            d.ellipse((cx-rx,cy-ry,cx+rx,cy+ry),outline=ink,width=stroke)
            cr=width*.008
            d.ellipse((cx-cr,cy-ry-cr,cx+cr,cy-ry+cr),fill='#f2f0eb',outline=ink,width=stroke)
            pr=width*.015; py=cy+ry
            d.polygon([(cx,py-pr*.4),(cx-pr,py-pr),(cx-pr*1.2,py+pr*.2),(cx,py+pr*1.5),(cx+pr*1.2,py+pr*.2),(cx+pr,py-pr)],fill=ink)
            d.text((cx+cr*2,cy-ry-cr),'CLASP VISIBLE',fill=ink,font=f)
            d.text((cx+pr*1.5,py),'PENDANT',fill=ink,font=f)
            if data['revision']==NECKLACE_FLAT_REVISION:
                d.text((x+10,bottom-2*round(width/60)),'FLAT ON SURFACE — SCHEMATIC ONLY',fill=ink,font=f)
        return im
    colors=['#315dad','#ca573f','#6d408c','#08736d','#976117','#3c4b5e','#a63278']
    for i,((name,box),color) in enumerate(zip(data['crop_boxes'].items(),colors)):
        d.rectangle(box,outline=color,width=3);d.text((box[0]+7,box[1]+8+i*round(width/60)),name,fill=color,font=f)
    d.rectangle(data['full_item_safe_box'],outline='#098555',width=5)
    if 'card_item_safe_box' not in data:
        x,y,_,_=data['full_item_safe_box'];d.text((x+8,y+8),'\n'.join(textwrap.wrap(PRODUCTS[data['product_type']],28))+'\n+ ESSENTIAL SUPPORT\nWhole-item reserve\nDo not render guides',fill='#098555',font=f)
        return im
    d.rectangle(data['card_item_safe_box'],outline='#125044',width=3)
    x,y,_,_=data['card_item_safe_box'];d.text((x+8,y+8),'\n'.join(textwrap.wrap(PRODUCTS[data['product_type']],28))+'\n+ ESSENTIAL SUPPORT\nCard-fit reserve\nDo not render guides',fill='#125044',font=f)
    return im
def render(output,width=1536,height=1152,product_type='perfume',jewelry_configuration=None,revision=None,necklace_loop_width_fraction=None,target_footprint=None,layout_source=None,complete_group=None,boxed_group=False,restrained_decor=False):
    data=metadata(width,height,product_type,revision=revision or required_revision(product_type,jewelry_configuration),jewelry_configuration=jewelry_configuration,necklace_loop_width_fraction=necklace_loop_width_fraction,target_footprint=target_footprint,layout_source=layout_source,complete_group=complete_group,boxed_group=boxed_group,restrained_decor=restrained_decor);output=Path(output);output.parent.mkdir(parents=True,exist_ok=True)
    planning_image(data).save(output,format='PNG');data['sha256']=sha(output)
    output.with_suffix('.json').write_text(json.dumps(data,indent=2)+'\n');return data
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('output');p.add_argument('--width',type=int,default=1536);p.add_argument('--height',type=int,default=1152);p.add_argument('--product-type',choices=PRODUCTS,default='perfume');p.add_argument('--jewelry-configuration');p.add_argument('--revision');p.add_argument('--boxed-group',action='store_true');p.add_argument('--restrained-decor',action='store_true');a=p.parse_args();cfg=json.loads(Path(a.jewelry_configuration).read_text()) if a.jewelry_configuration else None;render(a.output,a.width,a.height,a.product_type,cfg,revision=a.revision,boxed_group=a.boxed_group,restrained_decor=a.restrained_decor)


def square_card_metadata(side, protected_box, source_rectangle, design, product_type='perfume'):
    """Output-canvas geometry, never 4:3-master coordinates or a product redesign."""
    from scent_card_geometry import side_geometry, surround_zones, SIDE_LIST_LEFT
    if design == 'square-blur-r1':
        side_geometry(side, protected_box)
        end = round(side * (SIDE_LIST_LEFT - .005))
        allowed = [0, 0, (math.floor(end-side*.02)-1)/side, 1]
    elif design == 'square-surround-r1':
        surround_zones(side, protected_box)
        allowed = [.31, 1/6, .69, 49/60]
    else:
        raise ValueError('Unsupported fixed card design')
    if not all(math.isfinite(v) for v in protected_box + source_rectangle):
        raise ValueError('Card planning geometry must be finite')
    return dict(revision=PRIMARY_REVISION, product_type=product_type, master_size=[side,side],
                protected_region=[v*side for v in allowed], protected_region_normalized=allowed,
                actual_protected_box=protected_box, original_source_rectangle=source_rectangle,
                maximum_union_fraction=[allowed[2]-allowed[0],allowed[3]-allowed[1]],
                planning_margin_px=0, layout_design=design,
                guidance=('PRIMARY SQUARE SOURCE-PRESERVATION REQUIREMENT. Output a 1:1 square. '
                          f'Keep the exact original pixels at rectangle {source_rectangle} on the {side} x {side} canvas. '
                          f'The complete measured protected group {protected_box} stays unchanged within '
                          f'x {allowed[0]*100:.2f}–{allowed[2]*100:.2f} percent and '
                          f'y {allowed[1]*100:.2f}–{allowed[3]*100:.2f} percent of the TOTAL square. '
                          'Generate only genuinely missing scenery outside the original rectangle. '
                          'Never move, enlarge, shrink, redraw, crop or blur the original product, packaging, attached parts or contact. '
                          'The actual final square guide is composition-only; never render its lines or words.'))

"""Opt-in footprint planning. Envelopes are composition targets, never identity measurements."""
import json, math
from pathlib import Path

REVISION = 'full-product-framing-r5-target-footprint'
PROFILE = 'framing-direct-reference-r6-target-footprint'


def metadata(width, height, kind, target, root):
    from image_crop_guide import sha
    from export_media import geometry
    from complete_card_family import choose_crop
    from scent_card_geometry import side_geometry, surround_zones, SIDE_LIST_LEFT
    if (not isinstance(target, dict) or set(target) != {'width_fraction', 'height_fraction'}
            or any(type(v) not in (int, float) or not math.isfinite(v) or not 0 < v < 1 for v in target.values())):
        raise ValueError('Footprint requires finite positive width_fraction and height_fraction below one')
    profiles_path = Path(root)/'config/export-profiles.json'
    profiles = json.loads(profiles_path.read_text())['profiles']
    probe = [.499, .499, .501, .501]
    crops = {name: geometry((width,height), p['size'], protected=probe, subject_box=probe, mode='crop')['crop_box_pixels']
             for name,p in profiles.items()}
    region = [max(c[0] for c in crops.values()), max(c[1] for c in crops.values()),
              min(c[2] for c in crops.values()), min(c[3] for c in crops.values())]
    card_crops = {}
    if kind == 'perfume':
        pixel_probe = [v*a for v,a in zip(probe,[width,height,width,height])]
        for design in ('square-blur-r1','square-surround-r1'):
            card_crops[design] = choose_crop((width,height),pixel_probe,pixel_probe,design)
        left = card_crops['square-blur-r1'][0]
        right = left + math.floor(round(height*(SIDE_LIST_LEFT-.005))-height*.02)-1
        surround_left = card_crops['square-surround-r1'][0]
        region = [max(region[0],surround_left+.31*height), max(region[1],height/6),
                  min(region[2],right,surround_left+.69*height), min(region[3],height*49/60)]
    # One explicit rounding guard, rather than compounding old planning margins.
    half_w = min(width/2-region[0],region[2]-width/2)-1
    half_h = min(height/2-region[1],region[3]-height/2)-1
    region = [width/2-half_w,height/2-half_h,width/2+half_w,height/2+half_h]
    tw, th = target['width_fraction']*width, target['height_fraction']*height
    footprint = [width/2-tw/2,height/2-th/2,width/2+tw/2,height/2+th/2]
    if not (region[0] <= footprint[0] < footprint[2] <= region[2] and region[1] <= footprint[1] < footprint[3] <= region[3]):
        raise ValueError('Target footprint exceeds feasible layout region')
    normalized = [v/a for v,a in zip(footprint,[width,height,width,height])]
    # Verify the chosen target using actual strict production helpers, not a second renderer.
    for p in profiles.values():
        geometry((width,height),p['size'],protected=normalized,subject_box=normalized,mode='crop')
    if kind == 'perfume':
        for design,check in [('square-blur-r1',side_geometry),('square-surround-r1',surround_zones)]:
            crop = choose_crop((width,height),footprint,footprint,design)
            check(height,[v-crop[i%2] for i,v in enumerate(footprint)])
    bounds = [v/a for v,a in zip(region,[width,height,width,height])]
    return dict(revision=REVISION,product_type=kind,master_size=[width,height],crop_boxes=crops,
                card_crop_policy='complete_card_family.choose_crop-full-height-r1' if kind=='perfume' else None,
                card_crops=card_crops,export_profiles_sha256=sha(profiles_path),
                protected_region=region,protected_region_normalized=bounds,
                maximum_union_fraction=[2*half_w/width,2*half_h/height],planning_margin_px=1,
                target_footprint=dict(target),target_footprint_box=footprint,
                target_footprint_normalized=normalized,envelope_pixel_aspect_ratio=tw/th,
                footprint_authority='configured maximum composition envelope; not measured product shape',
                crop_assumption='product body and complete union horizontally centered; measured source requires actual crop checks',
                source_qa_policy='target deviation advisory; actual strict crops and identity decide source suitability',
                body_prominence='unestablished by union envelope; inspect measured product body independently',
                guidance='Match the final guide footprint size and position; continuous real scenery fills the remaining frame. Never render guide markings or alter authentic proportions.')


def draw(data):
    from PIL import Image, ImageDraw, ImageFont
    width,height=data['master_size'];im=Image.new('RGB',(width,height),'#f2f0eb');d=ImageDraw.Draw(im)
    font=ImageFont.truetype('/System/Library/Fonts/Supplemental/Arial.ttf',max(12,round(width/70)))
    d.rectangle(data['protected_region'],outline='#8f9996',width=2)
    d.rectangle(data['target_footprint_box'],outline='#087d4c',width=max(4,width//220))
    t=data['target_footprint']
    d.multiline_text((width*.04,height*.04),f"4:3 FRAME — REAL SCENE FILLS REMAINDER\nTARGET ENVELOPE {t['width_fraction']*100:.2f}% WIDTH x {t['height_fraction']*100:.2f}% HEIGHT\nOUTLINE IS SCALE/POSITION ONLY, NOT PRODUCT SHAPE\nCOMPLETE ITEM + ATTACHED PARTS + REQUIRED PACKAGING/CONTACT\nPLANNING ONLY: NEVER RENDER LINES OR WORDS",font=font,fill='#253d33',spacing=6)
    return im

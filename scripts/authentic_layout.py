"""Single-bottle planning thumbnails from untouched authenticated originals; not identity authority."""
import hashlib, math, statistics
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont, ImageOps

REVISION='full-product-framing-r6-authentic-layout'
PROFILE='framing-direct-reference-r7-authentic-layout'
FIELDS={'path','sha256','complete_product_box','review_status','whole_product_attestation'}


def contract_source(d,contract_path,root):
    source=d.get('framing_layout_source')
    if not isinstance(source,dict) or set(source)!=FIELDS:
        raise ValueError('Authentic layout requires exact sourced crop descriptor')
    base=Path(contract_path).resolve().parent;root=Path(root).resolve()
    path=(base/source['path']).resolve()
    originals=[x for x in d.get('product_inputs',[]) if x.get('model_input') is True and x.get('use')=='identity_material_only']
    if not originals or path!=(base/originals[0]['path']).resolve() or source['sha256']!=originals[0]['sha256']:
        raise ValueError('Layout source must match first sent authentic identity original')
    if not path.is_relative_to(root):raise ValueError('Layout source must remain in project')
    return {**source,'path':str(path.relative_to(root))}


def crop_source(source,root):
    from image_crop_guide import sha
    if not isinstance(source,dict) or set(source)!=FIELDS:
        raise ValueError('Authentic layout requires exact sourced crop descriptor')
    if source.get('review_status')!='visually_reviewed' or not isinstance(source.get('whole_product_attestation'),str) or len(source['whole_product_attestation'].strip())<40:
        raise ValueError('Layout crop needs independent whole-product inspection attestation')
    path=(Path(root)/source['path']).resolve()
    if not path.is_relative_to(Path(root).resolve()) or not path.is_file() or sha(path)!=source.get('sha256'):
        raise ValueError('Authentic layout source missing or hash changed')
    with Image.open(path) as original:
        if original.getexif().get(274,1)!=1:raise ValueError('Layout crop requires native orientation')
        size=list(original.size);rgb=original.convert('RGB')
    box=source.get('complete_product_box')
    if not isinstance(box,list) or len(box)!=4 or any(type(v) is not int for v in box) or not (0<=box[0]<box[2]<=size[0] and 0<=box[1]<box[3]<=size[1]):
        raise ValueError('Whole-product crop must be integer bounds within authentic original')
    crop=rgb.crop(box);w,h=crop.size
    ring=[]
    for y in range(h):
        xs=range(w) if y<3 or y>=h-3 else (*range(min(3,w)),*range(max(3,w-3),w))
        ring.extend(crop.getpixel((x,y)) for x in xs)
    background=[round(statistics.median(v[k] for v in ring)) for k in range(3)]
    deviation=max(max(abs(v[k]-background[k]) for k in range(3)) for v in ring)
    if min(background)<220 or max(background)-min(background)>15 or deviation>24:
        raise ValueError('Pilot layout requires clear light-neutral crop margins; inspect complete product')
    return crop,size,background,deviation


def metadata(width,height,kind,target,source,root):
    from target_framing import metadata as target_metadata
    if kind!='perfume':raise ValueError('Authentic layout pilot supports single perfume bottle only')
    data=target_metadata(width,height,kind,target,root)
    crop,size,bg,deviation=crop_source(source,root)
    max_size=(math.floor(target['width_fraction']*width),math.floor(target['height_fraction']*height))
    if min(max_size)<1 or crop.width<max_size[0] or crop.height<max_size[1]:
        raise ValueError('Layout thumbnail must not upscale authentic crop')
    thumbnail=ImageOps.contain(crop,max_size,Image.Resampling.LANCZOS)
    x=(width-thumbnail.width)//2;y=(height-thumbnail.height)//2
    placed=[x,y,x+thumbnail.width,y+thumbnail.height]
    # Actual placed thumbnail is independently checked by the same strict format helpers.
    from export_media import geometry
    from complete_card_family import choose_crop
    from scent_card_geometry import side_geometry,surround_zones
    import json
    for p in json.loads((Path(root)/'config/export-profiles.json').read_text())['profiles'].values():
        geometry((width,height),p['size'],protected=[v/a for v,a in zip(placed,[width,height,width,height])],subject_box=[v/a for v,a in zip(placed,[width,height,width,height])],mode='crop')
    for design,check in [('square-blur-r1',side_geometry),('square-surround-r1',surround_zones)]:
        rect=choose_crop((width,height),placed,placed,design);check(height,[v-rect[i%2] for i,v in enumerate(placed)])
    data.update(revision=REVISION,layout_source=dict(source),source_native_size=size,source_crop_size=list(crop.size),
                source_crop_rgb_sha256=hashlib.sha256(crop.tobytes()).hexdigest(),thumbnail_size=list(thumbnail.size),
                thumbnail_rgb_sha256=hashlib.sha256(thumbnail.tobytes()).hexdigest(),placed_rectangle=placed,
                placed_rectangle_normalized=[v/a for v,a in zip(placed,[width,height,width,height])],
                resample_filter='Pillow.Image.Resampling.LANCZOS',resize_policy='ImageOps.contain; integer envelope floor; centered integer paste floor',
                proportional_scale=[thumbnail.width/crop.width,thumbnail.height/crop.height],
                scale_quantization='aspect preserved within one raster pixel; no stretching beyond contain resize',
                diagram_background_rgb=bg,crop_margin_screen={'ring_px':3,'max_channel_deviation':deviation,'tolerance':24},
                layout_authority='size and position only; first authentic original remains sole identity authority',
                guidance='Use the final sourced diagram as the base layout; keep shown subject size/location, replace only planning scenery with creative scene and relight naturally. Never render guide annotations.')
    return data


def draw(data,root):
    crop,size,bg,deviation=crop_source(data['layout_source'],root)
    thumbnail=ImageOps.contain(crop,tuple(data['thumbnail_size']),Image.Resampling.LANCZOS)
    if hashlib.sha256(thumbnail.tobytes()).hexdigest()!=data['thumbnail_rgb_sha256']:
        raise ValueError('Authentic layout thumbnail derivation changed')
    im=Image.new('RGB',tuple(data['master_size']),tuple(data['diagram_background_rgb']))
    im.paste(thumbnail,tuple(data['placed_rectangle'][:2]))
    width,height=im.size;draw=ImageDraw.Draw(im);font=ImageFont.truetype('/System/Library/Fonts/Supplemental/Arial.ttf',max(12,round(width/70)))
    b=data['placed_rectangle_normalized']
    draw.multiline_text((width*.04,height*.04),f"PLANNING LAYOUT: KEEP SHOWN SUBJECT SIZE AND POSITION\nTHUMBNAIL {(b[2]-b[0])*100:.2f}% WIDTH x {(b[3]-b[1])*100:.2f}% HEIGHT\nREPLACE NEUTRAL BACKGROUND WITH CREATIVE SCENE; RELIGHT\nSOURCE ORIGINAL GOVERNS IDENTITY. NEVER RENDER GUIDE ANNOTATIONS.",font=font,fill='#353535',spacing=6)
    return im

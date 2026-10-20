"""Alternative square collection: left artwork, right six-perfume list.

Uses existing reviewed assets only. Examples never consume production exposure.
"""
from pathlib import Path
import json
from PIL import Image, ImageDraw, ImageOps
import numpy as np

KIND = 'artwork-left-perfume-list-brand-first-r2'
# Opt-in per plan. Unmarked plans render, bind and validate exactly as before.
LOGO_SLOT_REVISION = 'split-list-stacked-lockup-r1'
LOGO_REF = (290, 30)      # the common logo slot whose ink target every row shares
WORDMARK_FLOOR = 12       # native px for a stacked lockup's widest ink band (3 px at 360)
NAME_GAP = 11             # logo bottom to name top, as in the common slot


def validate(export):
    w, h = export['size']
    if w != h or export.get('layout_kind') not in {KIND,'artwork-left-perfume-list-r1'} or len(export['bounds']) != 6:
        raise ValueError('Split collections require a square and six perfumes')
    art = export['artwork_panel']
    title = export['theme_title']
    if not title.get('text') or not export.get('headline', {}).get('text'):
        raise ValueError('Both question and theme title are required')
    def inside(a,b):
        return a[0]>=b[0]-1 and a[1]>=b[1]-1 and a[2]<=b[2]+1 and a[3]<=b[3]+1
    if not inside(title['bounds'],art) or title['bounds'][1] < art[1]+(art[3]-art[1])*.7:
        raise ValueError('Theme title must sit at the bottom of the artwork')
    if export['title_gradient']['minimum_text_contrast']<4.5:
        raise ValueError('Title gradient contrast is insufficient')
    prior=None
    for i,b in enumerate(export['bounds']):
        if b['row']!=i or b['column']!=1 or b['cell'][0]-art[2]<32:
            raise ValueError('Perfume list needs ordered rows and a column gutter')
        if not inside(b['cell'],[0,0,w,h]):raise ValueError('List outside canvas')
        if prior and b['cell'][1]-prior['cell'][3]<8:raise ValueError('List rows collide')
        if abs((b['bottle'][0]+b['bottle'][2])/2-b['column_center'])>1:
            raise ValueError('Bottles must share their column axis')
        if any(not inside(box,b['cell']) for box in [b['bottle'],*b['text_boxes']]):
            raise ValueError('List content overflows its row')
        if b['bottle'][2]+24>b['text_boxes'][0][0]:raise ValueError('Bottle and name collide')
        if b['cell'][1] <= export['headline']['bounds'][3]:raise ValueError('Question overlaps list')
        slot=b.get('logo_slot')
        if export.get('logo_slot_revision')==LOGO_SLOT_REVISION:
            if not slot or slot.get('revision')!=LOGO_SLOT_REVISION:raise ValueError('Logo slot receipt required in every row')
            logo=b['brand_logo']['bounds']
            if slot['extended'] and (b['text_boxes'][0][1]<logo[3]+NAME_GAP-1 or logo[1]!=b['cell'][1]+12):
                raise ValueError('Extended brand logo collides with the perfume name')
        elif slot:raise ValueError('Unmarked split exports cannot carry logo slot receipts')
        prior=b


def wordmark_band(brand, root):
    """Measure ink bands of the authentic mark; read-only, never alters artwork.

    A stacked lockup has rows of transparent pixels (at least 3% of its height)
    between emblem and wordmark. The widest band stands for the wordmark.
    """
    import brand_logos
    b=brand_logos.resolve(brand,root)
    with Image.open(Path(root)/b['variants']['black']['path']) as source:
        alpha=source.convert('RGBA').getchannel('A')
    alpha=alpha.crop(alpha.getbbox());ink=np.asarray(alpha)>=8;rows=ink.any(1)
    bands=[];start=None
    for i,v in enumerate([*rows,False]):
        if v and start is None:start=i
        elif not v and start is not None:
            if bands and start-bands[-1][1]<.03*alpha.height:bands[-1]=(bands[-1][0],i)
            else:bands.append((start,i))
            start=None
    widest=max(bands,key=lambda r:int(ink[r[0]:r[1]].any(0).sum()))
    return {'bands':len(bands),'band_height':widest[1]-widest[0],'height':alpha.height}


def logo_slot(draw, brand, root, lines, sub, sf):
    """Stacked lockups whose wordmark falls under the floor in the common slot may use
    the row's free height. The ink target stays the common slot's, so the mark only
    reaches the optical weight of the other rows; it is never stretched or cropped."""
    import brand_logos
    band=wordmark_band(brand,root);layer=Image.new('RGBA',LOGO_REF)
    common=brand_logos.paste(layer,brand,(0,0,*LOGO_REF),'black',root)
    rendered=common['bounds'][3]-common['bounds'][1]
    wordmark=band['band_height']*rendered/band['height']
    text=len(lines)*44+6+draw.textbbox((0,0),sub,font=sf,anchor='lt')[3]
    room=172-12-NAME_GAP-text-1
    extended=(band['bands']>1 and wordmark<WORDMARK_FLOOR and common['sizing']['limited_by_bounds']
              and room>LOGO_REF[1])
    return {'revision':LOGO_SLOT_REVISION,'extended':extended,'reference_box':list(LOGO_REF),
            'fit_height':room if extended else LOGO_REF[1],'wordmark_floor':WORDMARK_FLOOR,
            'ink_bands':band['bands'],'common_wordmark_px':round(wordmark,1)}


def left_logo(canvas, brand, box, root, target_box=None):
    import brand_logos
    x,y,w,h=map(round,box)
    layer=Image.new('RGBA',(w,h))
    receipt=brand_logos.paste(layer,brand,(0,0,w,h),'black',root,target_box=target_box)
    bounds=receipt['bounds'];tile=layer.crop(bounds)
    canvas.alpha_composite(tile,(x,y))
    receipt['bounds']=[x,y,x+tile.width,y+tile.height]
    return receipt


def render(category_id, products, cfg, root, plan=None):
    import scent_categories as sc
    from collection_style import display_font,gradient_background
    from compose_image_set import font,logo_image,wrap
    from compose_video_ending import contrast
    if len(products)!=6 or len({p['id'] for p in products})!=6:
        raise ValueError('Exactly six different perfumes required')
    category=cfg['categories'][category_id]
    revision=(plan or {}).get('logo_slot_revision')
    if revision not in (None,LOGO_SLOT_REVISION):raise ValueError('Unknown split-list logo slot revision')
    plan=plan or {'id':category_id+'--split-list','demo_only':True,'category':category_id,
                  'center_mode':category.get('center_mode','collage'),'mood_images':category.get('mood_images',[])}
    demo=plan.get('demo_only') is True
    moods=sc.checked_moods(plan,root)
    for p in products:sc.bottle_ready(p,cfg,root)
    w=h=1440;image=gradient_background((w,h),category,cfg);draw=ImageDraw.Draw(image)
    question=sc.question_text(cfg,category_id);qfont=display_font(62,cfg,root)
    qb=list(draw.textbbox((720,85),question,font=qfont,anchor='mm'))
    if qb[0]<40 or qb[2]>1400:raise ValueError('Question exceeds square')
    draw.text((720,85),question,font=qfont,fill='#171717',anchor='mm')
    art=[40,180,660,1320];aw,ah=art[2]-art[0],art[3]-art[1]
    panel=Image.new('RGBA',(aw,ah));mood_bounds=[]
    for j,mood in enumerate(moods):
        box=(0,0,aw,ah) if len(moods)==1 else ((j%2)*aw//2,(j//2)*ah//2,(j%2+1)*aw//2,(j//2+1)*ah//2)
        with Image.open(root/mood['path']) as source:
            tile=ImageOps.fit(source.convert('RGBA'),(box[2]-box[0],box[3]-box[1]),Image.Resampling.LANCZOS,
                             centering=tuple(mood.get('crop_center',[.5,.5])))
        panel.alpha_composite(tile,box[:2]);mood_bounds.append([box[0]+art[0],box[1]+art[1],box[2]+art[0],box[3]+art[1]])
    # A continuous local scrim, never a flat title rectangle.
    yy=np.linspace(0,1,ah);alpha=np.clip((yy-.51)/.40,0,1)
    alpha=(alpha*alpha*(3-2*alpha)*230).astype('uint8')
    mask=Image.fromarray(np.repeat(alpha[:,None],aw,axis=1))
    shade=Image.new('RGBA',(aw,ah),'black');shade.putalpha(mask);panel=Image.alpha_composite(panel,shade)
    radius=cfg.get('layout_variants',{}).get('split_list',{}).get('artwork_corner_radius',32)
    # Supersampled alpha keeps rounded corners clean at export and thumbnail sizes.
    edge=Image.new('L',(aw*4,ah*4),0)
    ImageDraw.Draw(edge).rounded_rectangle((0,0,aw*4-1,ah*4-1),radius=radius*4,fill=255)
    panel.putalpha(edge.resize((aw,ah),Image.Resampling.LANCZOS))
    image.alpha_composite(panel,tuple(art[:2]));draw=ImageDraw.Draw(image)
    title=category['title_vi'];ts=84
    while ts>=42:
        tf=display_font(ts,cfg,root,600)
        if draw.textlength(title,font=tf)<=aw-60:break
        ts-=2
    tb=list(draw.textbbox(((art[0]+art[2])/2,art[3]-70),title,font=tf,anchor='mm'))
    sample=np.asarray(image.convert('RGB'))[int(tb[1]):int(tb[3])+1,int(tb[0]):int(tb[2])+1]
    # Worst background luminance under the exact title box before drawing.
    colors=np.unique(sample.reshape(-1,3),axis=0)
    ratio=min(contrast('#FFFFFF','#%02x%02x%02x'%tuple(c)) for c in colors)
    draw.text(((art[0]+art[2])/2,art[3]-70),title,font=tf,fill='white',anchor='mm')
    bounds=[]
    for i,p in enumerate(products):
        y=180+i*190;cell=[700,y,1400,y+172];cx=779;baseline=y+162
        with Image.open(root/p['cutout']['path']) as src:
            bottle=src.convert('RGBA');bottle=bottle.crop(sc.visible_bottle_box(bottle))
        scale=min(138/bottle.width,156/bottle.height,1)
        bottle=bottle.resize((round(bottle.width*scale),round(bottle.height*scale)),Image.Resampling.LANCZOS)
        bx=round(cx-bottle.width/2);by=baseline-bottle.height
        image.alpha_composite(bottle,(bx,by));tx=883;nf=display_font(42,cfg,root,600)
        lines=wrap(draw,p['name'],nf,505)
        if len(lines)>2:raise ValueError('Perfume name exceeds two lines')
        sub=p.get('subtitle','');sf=font(25)
        if draw.textlength(sub,font=sf)>505:sub=sub.replace('Eau de Toilette','EDT').replace('Eau de Parfum','EDP')
        logo_y=y+12;name_y=y+53;slot=None;logo=None
        if revision:
            slot=logo_slot(draw,p['brand'],root,lines,sub,sf)
            if slot['extended']:
                logo=left_logo(image,p['brand'],(tx,logo_y,LOGO_REF[0],slot['fit_height']),root,target_box=LOGO_REF)
                name_y=logo['bounds'][3]+NAME_GAP
        boxes=[]
        for n,line in enumerate(lines):
            pos=(tx,name_y+n*44);boxes.append(list(draw.textbbox(pos,line,font=nf,anchor='lt')))
            draw.text(pos,line,font=nf,fill='#171717',anchor='lt')
        if logo is None:logo=left_logo(image,p['brand'],(tx,logo_y,290,30),root)
        boxes.append(logo['bounds'])
        pos=(tx,name_y+len(lines)*44+6);boxes.append(list(draw.textbbox(pos,sub,font=sf,anchor='lt')))
        draw.text(pos,sub,font=sf,fill='#4B403B',anchor='lt')
        bounds.append({'product_id':p['id'],'row':i,'column':1,'column_center':cx,
                       'bottle':[bx,by,bx+bottle.width,baseline],'bottle_baseline':baseline,
                       'cell':cell,'text_boxes':boxes,'brand_logo':logo,**({'logo_slot':slot} if slot else {})})
        if i<5:draw.line((883,y+181,1395,y+181),fill=(70,60,50,35),width=1)
    logo=logo_image(root/'assets/brand/belle-house-logo-black-transparent.png','#000000')
    logo.thumbnail((155,68),Image.Resampling.LANCZOS);image.alpha_composite(logo,((w-logo.width)//2,1362))
    if demo:
        draw.rectangle((0,0,w,25),fill='#252421')
        draw.text((720,12),'LAYOUT EXAMPLE · SAMPLE PERFUMES',font=font(15),anchor='mm',fill='white')
    bound={'products':products,'category':category,'layout':KIND,'artwork_corner_radius':radius,'moods':moods,'demo':demo,'design':sc.design_binding(cfg,category_id,'split_list')}
    if revision:bound['logo_slot']=revision  # new content-addressed folder; earlier renders stay
    binding=sc.digest(bound)
    out=root/('outputs/category-tests' if demo else 'outputs/category-roundups')/plan['id']/binding[:12];out.mkdir(parents=True,exist_ok=True)
    path=out/f'selection-{category_id}-split-list-square.png';image.convert('RGB').save(path)
    export={'profile':'square','path':str(path.relative_to(root)),'sha256':sc.sha(path),'size':[w,h],
            'layout_kind':KIND,'bounds':bounds,'demo_only':demo,'mood_bounds':mood_bounds,
            'artwork_panel':art,'artwork_corner_radius':radius,'center_mode':plan.get('center_mode','collage'),'headline':{'text':question,'bounds':qb,'font_size':62},
            'theme_title':{'text':title,'bounds':tb,'font_size':ts},
            'title_gradient':{'mode':'continuous_black_scrim','alpha_bottom':230,'minimum_text_contrast':round(ratio,2)},
            'source_binding':binding,'mood_images':moods,**({'logo_slot_revision':revision} if revision else {})}
    validate(export)
    sc.write_json(out/'receipt.json',export)
    return export


def examples(root):
    import scent_categories as sc
    cfg,catalog,ledger=sc.load(root);by={p['id']:p for p in catalog['products']}
    report_path=root/'outputs/category-tests/report.json';report=json.loads(report_path.read_text())
    keys=['element-metal','element-wood','element-water','element-fire','element-earth','zodiac-aries','chinese-dragon']
    generated=[]
    for key in keys:
        existing=next((p for p in ledger['plans'] if p['category']==key and p.get('explicit_batch')),None)
        if existing:products=[by[pid] for pid in existing['product_ids'][:6]]
        else:
            # Explicitly labelled design fixtures, not researched zodiac matches.
            source=next(c for c in report['categories'] if c['id']==key)
            products=[by[b['product_id']] for b in source['exports'][0]['bounds'][:6]]
        e=render(key,products,cfg,root)
        c=cfg['categories'][key]
        item={**c,'id':key+'--split-list','label':c['label']+' · Artwork + list',
              'exports':[e],'layout_kind':KIND,'checks':'Six fixed list rows; original ring layout preserved'}
        generated.append(item)
    ids={x['id'] for x in generated};report['categories']=[x for x in report['categories'] if x['id'] not in ids]+generated
    report['rendered_files']=sum(len(x['exports']) for x in report['categories'])
    sc.write_json(report_path,report)
    sc.write_json(root/'outputs/category-tests/split-list-examples.json',{'layout_kind':KIND,'examples':generated})
    print(json.dumps({'examples':len(generated),'uploaded':False,'qa':'pending actual visual inspection'}))


if __name__=='__main__':
    examples(Path(__file__).resolve().parents[1])

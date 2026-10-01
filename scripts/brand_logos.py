"""Source-bound perfume-brand artwork, shared by deterministic renderers.

Never draw a replacement wordmark with a font. Unknown brands require intake.
"""
import hashlib,json,re,unicodedata
from pathlib import Path
from PIL import Image, ImageStat
ROOT=Path(__file__).resolve().parents[1]
MANIFEST='data/state/brand-logos.json'
def sha(path):return hashlib.sha256(Path(path).read_bytes()).hexdigest()
def key(value):return re.sub(r'[^a-z0-9]','',unicodedata.normalize('NFKD',value).casefold())
def load(root=ROOT):return json.loads((Path(root)/MANIFEST).read_text())
def resolve(brand,root=ROOT):
    matches=[b for b in load(root)['brands'] if key(brand) in {key(a) for a in [b['brand'],*b.get('aliases',[])]}]
    if len(matches)!=1:raise ValueError('Verified brand logo required: '+brand)
    b=matches[0]
    if b.get('qa',{}).get('status')!='passed' or b['qa'].get('variants')!=b['variants']:raise ValueError('Brand logo requires current visual QA: '+brand)
    if sha(Path(root)/b['path']) != b['source_sha256']:raise ValueError('Original brand artwork changed: '+brand)
    for v in b['variants'].values():
        path=(Path(root)/v['path']).resolve()
        if not path.is_relative_to((Path(root)/'assets/brand-logos').resolve()) or sha(path)!=v['sha256']:raise ValueError('Brand logo changed: '+brand)
    return b

def paste(canvas,brand,box,color='black',root=ROOT,align='center'):
    if align not in {'left','center','right'}:raise ValueError('Invalid logo alignment')
    b=resolve(brand,root);variant='white' if str(color).lower() in ('white','#ffffff','#fff') else 'black';v=b['variants'][variant]
    with Image.open(Path(root)/v['path']) as source:im=source.convert('RGBA');im=im.crop(im.getchannel('A').getbbox())
    x,y,w,h=map(round,box)
    if min(w,h)<=0:raise ValueError('Empty logo bounds')
    if w>im.width and h>im.height:raise ValueError('Brand logo lacks native pixels')
    # Match visible ink area rather than filling each logo's bounding box.
    # Stacked emblems may use the full height; wide/bold marks are restrained.
    ink_area=ImageStat.Stat(im.getchannel('A')).sum[0]/255
    target_area=w*h*.14*float(b.get("optical_scale",1))**2
    optical_scale=(target_area/max(1,ink_area))**.5
    fit_scale=min(w/im.width,h/im.height,1)
    factor=min(optical_scale,fit_scale)
    im=im.resize((max(1,round(im.width*factor)),max(1,round(im.height*factor))),Image.Resampling.LANCZOS)
    left=x+({'left':0,'center':(w-im.width)//2,'right':w-im.width}[align]);top=y+(h-im.height)//2
    im=im.convert('RGBA')
    if canvas.mode=='RGBA':canvas.alpha_composite(im,(left,top))  # paste(im,pos,im) would apply alpha twice
    else:canvas.paste(im,(left,top),im)
    return {'id':b['id'],'brand':b['brand'],'sha256':v['sha256'],'path':v['path'],'variant':variant,'bounds':[left,top,left+im.width,top+im.height],'source_url':b['source_url'],'sizing':{'mode':'visible-ink-area-r1','target_ink_area':round(target_area,2),'actual_ink_area':round(ImageStat.Stat(im.getchannel('A')).sum[0]/255,2),'limited_by_bounds':fit_scale<optical_scale}}

def split_label(label,root=ROOT):
    """Resolve only a full known brand or explicit leading brand + separator."""
    choices=sorted([(a,b['brand']) for b in load(root)['brands'] for a in [b['brand'],*b.get('aliases',[])]],key=lambda x:-len(x[0]))
    for alias,brand in choices:
        if label.casefold()==alias.casefold():return brand,''
        for sep in (' · ',' • ',' - ',' – ',' — '):
            prefix=alias+sep
            if label.casefold().startswith(prefix.casefold()):return brand,label[len(prefix):]
    raise ValueError('Separate a verified brand from the scent-card subtitle: '+label)

def subtitle_row(canvas,label,xy,height,max_width,font,ink,root=ROOT):
    from PIL import Image, ImageDraw
    brand,rest=split_label(label,root);x,y=xy;b=resolve(brand,root);v=b['variants']['black'];ratio=v['size'][0]/v['size'][1]
    # Wide wordmarks need enough width; concentration stays distinct alongside.
    width=min(max_width*.5,height*ratio);receipt=paste(canvas,brand,(x,y,width,height),ink,root)
    if rest:
        d=ImageDraw.Draw(canvas);tx=x+width+height*.55
        if d.textlength(rest,font=font)>max_width-(tx-x):raise ValueError('Brand logo + subtitle row exceeds available width')
        d.text((tx,y+height/2),rest,font=font,fill=ink,anchor='lm')
    return receipt

def sync(store,config,dry_run=False):
    """Called by the existing desktop worker; no separate scheduler or connector writes."""
    import category_delivery as cd,celebrity_library as cl,desktop_delivery as desktop,drive_delivery as dd
    policy=config.get('brand_logo_policy',{})
    if not policy.get('enabled') or not cd.enabled(store):return {'status':'disabled'}
    root,_=desktop.config_paths(config);folder=cl.ensure_folder(store,root,dd.ROOT_ID,policy['folder'],dry_run)
    if not folder:return {'status':'waiting_for_folder_identity'}
    manifest=load(store.root);plans=[]
    for b in manifest['brands']:
        current=resolve(b['brand'],store.root)
        for variant,v in current['variants'].items():
            name=cl.component(b['brand']+' - '+variant+' - transparent.png')
            body=cd.plan_file(store,'brand-logo:'+b['id'],'library:brand-logo:'+variant,store.root/v['path'],*folder,name,dd.digest(current))
            if body:plans.append(body)
    if plans and not dry_run:
        cd.notify(store,config,plans,'Reusable perfume brand logos')
        for body in plans:
            fresh_config=store.inputs()[1]
            if not cd.enabled(store) or fresh_config.get('brand_logo_policy')!=policy:raise ValueError('Brand-logo delivery policy changed')
            b=next(x for x in load(store.root)['brands'] if 'brand-logo:'+x['id']==body['job']);resolve(b['brand'],store.root)
            if dd.digest(b)!=body['signature'] or desktop.drive_id(folder[0])!=folder[1]:raise ValueError('Brand-logo source/destination changed')
            desktop.write_file(store,body)
    return {'status':'planned' if dry_run else 'handed_to_drive','changed_files':len(plans),'brands':len(manifest['brands']),'folder_id':folder[1]}

if __name__=='__main__':
    import argparse
    p=argparse.ArgumentParser();p.add_argument('brand',nargs='?');a=p.parse_args()
    print(json.dumps(resolve(a.brand) if a.brand else {'brands':[b['brand'] for b in load()['brands']]},ensure_ascii=False,indent=2))

def verify_receipt(receipt,root=ROOT):
    b=resolve(receipt['brand'],root);v=b['variants'][receipt['variant']]
    if receipt['id']!=b['id'] or receipt['sha256']!=v['sha256'] or receipt['path']!=v['path']:
        raise ValueError('Rendered brand logo no longer matches the library')

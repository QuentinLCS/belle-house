#!/usr/bin/env python3
"""Deterministic planning reference for portrait video and all centered exports."""
import argparse, hashlib, json
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont
from image_crop_guide import build
from video_request_contract import SAFE_BOX
LEGACY_REVISION='video-four-formats-r4-margin'
REVISION='video-four-formats-r5-primary'
def render(output, product_type='perfume', revision=REVISION):
    if revision not in {LEGACY_REVISION,REVISION}: raise ValueError('Unsupported video guide revision')
    if product_type not in {'perfume','handbag'}: raise ValueError('Unsupported video product type')
    output=Path(output); output.parent.mkdir(parents=True,exist_ok=True)
    data=build(720,1280); data['revision']=revision
    profiles=['story','feed','feed-4x5','square']
    data['crop_boxes']={k:data['crop_boxes'][k] for k in profiles}
    boxes=list(data['crop_boxes'].values())
    data['shared_core']=[max(b[0] for b in boxes),max(b[1] for b in boxes),min(b[2] for b in boxes),min(b[3] for b in boxes)]
    safe=[round(v*s) for v,s in zip(SAFE_BOX,[720,1280,720,1280])]
    data['product_safe_box']=safe
    if revision == REVISION:
        core=data['shared_core']
        if not (core[0] <= safe[0] < safe[2] <= core[2] and core[1] <= safe[1] < safe[3] <= core[3]):
            raise ValueError('Video protected area exceeds the current ordinary crop intersection')
        from image_crop_guide import PRIMARY_REVISION, primary_prompt, planning_image
        data.update(product_type=product_type, protected_region=safe,
                    protected_region_normalized=list(SAFE_BOX),
                    maximum_union_fraction=[SAFE_BOX[2]-SAFE_BOX[0],SAFE_BOX[3]-SAFE_BOX[1]],
                    planning_margin_px=0)
        drawing={**data,'revision':PRIMARY_REVISION}
        planning_image(drawing).save(output,format='PNG')
        data['sha256']=hashlib.sha256(output.read_bytes()).hexdigest()
        data['prompt']=(primary_prompt(SAFE_BOX,product_type,aspect='9:16').replace('photograph', 'video') +
                       ' Keep the WHOLE protected union and its action inside this area in EVERY reveal or product-visible frame. '
                       'Maintain fixed apparent product size and no forward dolly or zoom-in. Readable final second stays within these bounds. '
                       'Product-free shots remain genuinely product-free; scripted identity ending is added separately.')
        output.with_suffix('.json').write_text(json.dumps(data,indent=2)+'\n')
        return data
    im=Image.new('RGB',(720,1280),'#f0eee8');d=ImageDraw.Draw(im)
    f=ImageFont.truetype('/System/Library/Fonts/Supplemental/Arial.ttf',20)
    colors=['#596bb0','#ae6541','#7c55a4','#36775f','#b12f45','#2b7288']
    for (name,b),c in zip(data['crop_boxes'].items(),colors):
        d.rectangle(b,outline=c,width=3);d.text((8,b[1]+4),name,fill=c,font=f)
    d.rectangle(safe,outline='#16834d',width=5)
    d.text((155,570),('WHOLE HANDBAG\ninclude handles and straps\nkeep body prominent' if product_type=='handbag' else 'WHOLE BOTTLE\nmaximum 40% frame height\nkeep size fixed'),fill='#145336',font=f)
    d.text((65,100),'PLANNING GUIDE ONLY\nNever render lines or words',fill='#333333',font=f)
    im.save(output);data['sha256']=hashlib.sha256(output.read_bytes()).hexdigest()
    data['prompt']='Use the final reference image ONLY as a non-rendering composition guide, never as scenery or a first frame. Portrait master 9:16; centered story 9:16, feed 3:4, feed 4:5 and square 1:1 crops will follow. Keep the ENTIRE bottle, cap, base and key action inside x20–80%, y30–70% for EVERY product-visible frame, including reveals and camera movement. Maximum bottle height 40% of frame; target 35%. Keep apparent size fixed, with scenery above and below. No zoom-in or forward camera movement. Product-free shots remain genuinely product-free. Extend real scenery to every edge. Never render the guide, borders, colored boxes, lettering or empty filler. Scripted ending is added separately after each crop.'
    if product_type=='handbag':
        data['product_type']='handbag'
        data['prompt']='Use the final reference only as a non-rendering composition guide. Portrait 9:16 with centered story, 3:4, 4:5 and square crops. Keep the whole handbag, handles, attached straps and key action within x20–80%, y30–70% in every product-visible frame. Keep the bag body independently prominent; never remove straps or shrink the body to satisfy crop geometry. Keep authentic branding readable before the scripted ending. Actual motion and every crop require independent full-product/body prominence review. Product-free shots stay product-free. Extend real scenery to every edge; never render guide lines, words, borders or empty filler.'
    output.with_suffix('.json').write_text(json.dumps(data,indent=2)+'\n');return data
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('output');print(json.dumps(render(p.parse_args().output)))

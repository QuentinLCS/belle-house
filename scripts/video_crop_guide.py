#!/usr/bin/env python3
"""Deterministic planning reference for portrait video and all centered exports."""
import argparse, hashlib, json
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont
from image_crop_guide import build
from video_request_contract import SAFE_BOX
REVISION='video-four-formats-r4-margin'
def render(output):
    output=Path(output); output.parent.mkdir(parents=True,exist_ok=True)
    data=build(720,1280); data['revision']=REVISION
    profiles=['story','feed','feed-4x5','square']
    data['crop_boxes']={k:data['crop_boxes'][k] for k in profiles}
    boxes=list(data['crop_boxes'].values())
    data['shared_core']=[max(b[0] for b in boxes),max(b[1] for b in boxes),min(b[2] for b in boxes),min(b[3] for b in boxes)]
    safe=[round(v*s) for v,s in zip(SAFE_BOX,[720,1280,720,1280])]
    data['product_safe_box']=safe
    im=Image.new('RGB',(720,1280),'#f0eee8');d=ImageDraw.Draw(im)
    f=ImageFont.truetype('/System/Library/Fonts/Supplemental/Arial.ttf',20)
    colors=['#596bb0','#ae6541','#7c55a4','#36775f','#b12f45','#2b7288']
    for (name,b),c in zip(data['crop_boxes'].items(),colors):
        d.rectangle(b,outline=c,width=3);d.text((8,b[1]+4),name,fill=c,font=f)
    d.rectangle(safe,outline='#16834d',width=5)
    d.text((155,570),'WHOLE BOTTLE\nmaximum 40% frame height\nkeep size fixed',fill='#145336',font=f)
    d.text((65,100),'PLANNING GUIDE ONLY\nNever render lines or words',fill='#333333',font=f)
    im.save(output);data['sha256']=hashlib.sha256(output.read_bytes()).hexdigest()
    data['prompt']='Use the final reference image ONLY as a non-rendering composition guide, never as scenery or a first frame. Portrait master 9:16; centered story 9:16, feed 3:4, feed 4:5 and square 1:1 crops will follow. Keep the ENTIRE bottle, cap, base and key action inside x20–80%, y30–70% for EVERY product-visible frame, including reveals and camera movement. Maximum bottle height 40% of frame; target 35%. Keep apparent size fixed, with scenery above and below. No zoom-in or forward camera movement. Product-free shots remain genuinely product-free. Extend real scenery to every edge. Never render the guide, borders, colored boxes, lettering or empty filler. Scripted ending is added separately after each crop.'
    output.with_suffix('.json').write_text(json.dumps(data,indent=2)+'\n');return data
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('output');print(json.dumps(render(p.parse_args().output)))

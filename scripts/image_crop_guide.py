#!/usr/bin/env python3
"""Draw a planning-only crop map; never composite it into a finished image."""
import argparse,json
from pathlib import Path
from PIL import Image,ImageDraw,ImageFont
ROOT=Path(__file__).resolve().parents[1]
def build(width=1536,height=1024):
    profiles=json.loads((ROOT/'config/export-profiles.json').read_text())['profiles']
    boxes={}
    for name,p in profiles.items():
        a,b=map(int,p['ratio'].split(':'));ratio=a/b
        w,h=(height*ratio,height) if width/height>ratio else (width,width/ratio)
        boxes[name]=[(width-w)/2,(height-h)/2,(width+w)/2,(height+h)/2]
    core=[max(b[0] for b in boxes.values()),max(b[1] for b in boxes.values()),min(b[2] for b in boxes.values()),min(b[3] for b in boxes.values())]
    return {'master_size':[width,height],'crop_boxes':boxes,'shared_core':core,'note':'Planning only. Omit every guide, frame, swatch and word from generated photograph. Actual measured subject crops must still pass QA.'}
def render(output,width=1536,height=1024):
    data=build(width,height);im=Image.new('RGB',(width,height),'#f2f0eb');d=ImageDraw.Draw(im)
    f=ImageFont.truetype('/System/Library/Fonts/Supplemental/Arial.ttf',22)
    colors=['#315dad','#ca573f','#6d408c','#08736d','#976117','#3c4b5e','#a63278']
    for (name,box),color in zip(data['crop_boxes'].items(),colors):
        d.rectangle(box,outline=color,width=3);d.text((box[0]+7,box[1]+8+list(data['crop_boxes']).index(name)*26),name,fill=color,font=f)
    x,y,r,b=data['shared_core'];d.rectangle((x+12,y+12,r-12,b-12),outline='#098555',width=7)
    d.line((width/2,y,width/2,b),fill='#777777',width=2)
    d.text((x+28,height/2),'BOTTLE + KEY CUES\nKeep here\nDo not render guides',fill='#125044',font=f)
    output=Path(output);output.parent.mkdir(parents=True,exist_ok=True);im.save(output);output.with_suffix('.json').write_text(json.dumps(data,indent=2)+'\n');return data
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('output');p.add_argument('--width',type=int,default=1536);p.add_argument('--height',type=int,default=1024);a=p.parse_args();render(a.output,a.width,a.height)

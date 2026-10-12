#!/usr/bin/env python3
"""Deterministic photographic scent-card layout. No generation, source writes or review actions."""
import brand_logos
import argparse,json,math
from pathlib import Path
from PIL import Image,ImageDraw,ImageFont,ImageOps
from compose_image_set import logo_image
ROOT=Path(__file__).resolve().parents[1]
def compose(spec_path):
    spec=json.loads(Path(spec_path).read_text())
    from product_types import require_perfume_list_cards
    require_perfume_list_cards(spec)
    if spec.get('card_kind')=='product_details':
        from scent_card_variants import compose_dual_variants
        return compose_dual_variants(ROOT/spec['variant_manifest'],ROOT/spec['base_spec'],ROOT/spec['output_dir'])
    t=json.loads((ROOT/spec['template']).read_text())
    w,h=t['canvas'];scene=Image.open(ROOT/spec['scene']);im=ImageOps.fit(scene.convert('RGB'),(w,h),Image.Resampling.LANCZOS)  # crop, never stretch;d=ImageDraw.Draw(im)
    fonts=Path('/System/Library/Fonts/Supplemental');ink=spec.get('ink','#302637');muted=spec.get('muted','#625769')
    def font(n,b=False):return ImageFont.truetype(str(fonts/('Arial Bold.ttf' if b else 'Arial.ttf')),n)
    def text(s,x,y,n=25,b=False,fill=ink,anchor='lt'):
        d.text((x,y),s,font=font(n,b),fill=fill,anchor=anchor)
    logo=logo_image(ROOT/spec['logo'],spec.get('logo_color','#000000'));logo.thumbnail((225,100),Image.Resampling.LANCZOS);im.paste(logo,((w-logo.width)//2,45),logo)
    x0=t['columns'][0];x1=t['right_edge'];cx=(x0+x1)//2
    d.text((cx,177),spec['title'],font=ImageFont.truetype(str(fonts/'Georgia.ttf'),43),fill=ink,anchor='mt')
    brand_receipt=brand_logos.subtitle_row(im,spec['subtitle'],(x0,238),26,x1-x0,font(18),ink)
    total_rows=sum(math.ceil(len(layer['notes'])/len(t['columns'])) for layer in spec['layers'])
    start_y=t['first_heading_y']+spec.get('list_offset_y',0)
    end=start_y+len(spec['layers'])*t['heading_height']+total_rows*t['row_height']+(len(spec['layers'])-1)*t['section_gap']
    if end>t['list_bottom_limit']:raise ValueError('Full note list exceeds readable layout; adapt layout explicitly, never omit notes.')
    y=start_y;placed=[]
    for layer in spec['layers']:
        text(layer['label'],x0,y,24,True);text(layer['english'],x1,y+3,16,fill=muted,anchor='rt');d.line((x0,y+36,x1,y+36),fill='#AB9EA8',width=1)
        for i,n in enumerate(layer['notes']):
            x=t['columns'][i%len(t['columns'])];iy=y+t['heading_height']+(i//len(t['columns']))*t['row_height']
            tile=Image.open(ROOT/n['png']).convert('RGBA');tile.thumbnail(tuple(t['icon_box']),Image.Resampling.LANCZOS)
            im.paste(tile,(x,round(iy+(t['icon_box'][1]-tile.height)/2)),tile)
            # Fixed label sizing across this template; long labels fail rather than silently shrink.
            if d.textlength(n['label'],font=font(t['label_size'],True))>t['column_width']:raise ValueError('Label needs deliberate wrapping: '+n['label'])
            if d.textlength(n['english'],font=font(t['secondary_label_size']))>t['column_width']:raise ValueError('Secondary label too wide: '+n['english'])
            text(n['label'],x,iy+t['icon_box'][1]+12,t['label_size'],True)
            text(n['english'],x,iy+t['icon_box'][1]+45,t['secondary_label_size'],fill=muted)
            placed.append({'id':n['id'],'left':x,'icon_top':iy,'tier':layer['english']})
        y+=t['heading_height']+math.ceil(len(layer['notes'])/len(t['columns']))*t['row_height']+t['section_gap']
    if spec.get('attribution'):text(spec['attribution'],x0,1325,21,fill='#FFF6EA')
    if spec.get('symbol_note'):text(spec['symbol_note'],x0,1360,17,fill='#FFF6EA')
    out=ROOT/spec['output'];im.save(out)
    (ROOT/spec['layout_output']).write_text(json.dumps({'template':t['id'],'spec':str(spec_path),'canvas':[w,h],'native_scene':list(scene.size),'brand_logo':brand_receipt,'alignment':'left','placed':placed,'new_model_calls':0},ensure_ascii=False,indent=2)+'\n')
    print(f'Saved {out.name}: {len(placed)} notes, left aligned; no generation call.')
if __name__=='__main__':
    a=argparse.ArgumentParser();a.add_argument('spec');compose(a.parse_args().spec)

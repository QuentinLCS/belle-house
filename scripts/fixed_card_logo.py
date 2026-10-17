"""Opt-in six-slot card overlay; preserves all content and a single global ink."""
from PIL import Image
from fixed_logo_slots import select_photo_logo, candidate_rank
from scent_card_blur import _luminance
REVISION='six-fixed-slots-r1'


def place_card_logo(canvas,painter,mark,*,protected_boxes=(),art_boxes=(),edge_padding_ratio=.065,anchor='auto'):
    reserved=[list(mask.getbbox()) for mask,_,_ in painter.marks]
    reserved.extend(list(b) for b in (*protected_boxes,*art_boxes) if b is not None)
    content=[list(mask.getbbox()) for mask,_,_ in painter.marks]+[list(b) for b in art_boxes if b is not None]
    variants=[]
    for color in ([painter.forced_ink] if painter.forced_ink else ['#000000','#FFFFFF']):
        foreground=0 if color=='#000000' else 1
        preview=canvas.copy()
        for mask,_,_ in painter.marks:
            layer=Image.new('RGBA',canvas.size,color);layer.putalpha(mask);preview.alpha_composite(layer)
        colored=Image.new('RGBA',mark.size,color);colored.putalpha(mark.getchannel('A'))
        overlay,receipt=select_photo_logo(preview,colored,'square',anchor=anchor,color=color,
            edge_padding_ratio=edge_padding_ratio,exclusion_boxes=reserved,preserve_exact_size=True,content_boxes=content)
        scores=[]
        for mask,threshold,_ in [*painter.marks,(overlay.getchannel('A'),3,{})]:
            bb=mask.getbbox();pixels=canvas.convert('RGB').crop(bb).getdata();alphas=mask.crop(bb).getdata();levels=[_luminance(p) for p,a in zip(pixels,alphas) if a>=128]
            if not levels:raise ValueError('Card ink has no substantial pixels')
            ratios=[(max(foreground,l)+.05)/(min(foreground,l)+.05) for l in levels];scores.append(sum(r>=threshold for r in ratios)/len(ratios))
        variants.append({'ink':color,'overlay':overlay,'preview':preview,'mark':colored,'receipt':receipt,'scores':scores})
    chosen=max(variants,key=lambda r:(min(r['scores']),sum(r['scores'])/len(r['scores']),tuple(-float(x) for x in candidate_rank(r['receipt']))))
    painter.forced_ink=chosen['ink'];check=painter.add(chosen['overlay'].getchannel('A'),threshold=3)
    receipt={**chosen['receipt'],'card_logo_revision':REVISION,'reserved_content_boxes':reserved,
        'global_ink_selection':'One color for all text/rules/logo; maximize worst-mark then mean glyph coverage, then fixed-slot rank. Black wins remaining ties.',
        'global_ink_candidates':[{'ink':r['ink'],'per_mark_coverage':r['scores'],'selected_anchor':r['receipt']['anchor']} for r in variants]}
    return receipt,check,chosen['preview'],chosen['mark']

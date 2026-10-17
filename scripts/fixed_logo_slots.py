"""Six fixed safe-inset logo slots with observable, unweighted ranking.

No grid search or free coordinates. An explicit slot is retained if it passes;
otherwise all six slots are screened. Auto ranks all slots. A screening result
is never independent visual approval. Ink and mark geometry are caller-owned.
"""
import math
from PIL import Image, ImageStat, ImageFilter, ImageDraw
from layout_spacing import EDGE_INSET_RATIO, safe_bounds

ANCHORS=('top-left','top-right','bottom-left','bottom-right','top-center','bottom-center')
RANKING=['screen_passed','no_exclusion_intersection','contrast_checks_passed','quiet_region',
         'higher_minimum_native_mobile_contrast','lower_region_stddev','lower_edge_fraction',
         'greater_distance_from_exclusions','stable_anchor_order']


def photo_logo_overlay(mark,size,profile,anchor='top-left',edge_padding_ratio=EDGE_INSET_RATIO,preserve_exact_size=False):
    w,h=size
    if type(preserve_exact_size) is not bool:raise ValueError('preserve_exact_size must be boolean')
    if anchor not in ANCHORS:raise ValueError('Unsupported fixed logo anchor')
    if edge_padding_ratio is None:
        margin=round(min(size)*.055);safe=[margin,round(h*.14) if profile=='story' else margin,w-margin,h-margin]
    else:safe=safe_bounds(size,story=profile=='story',ratio=edge_padding_ratio)
    logo=mark.copy();bbox=logo.getchannel('A').getbbox()
    if not bbox:raise ValueError('Empty supplied logo')
    logo=logo.crop(bbox)
    if not preserve_exact_size:logo.thumbnail((round(min(size)*.16),round(min(size)*.16)),Image.Resampling.LANCZOS)
    visible=logo.getchannel('A').getbbox();vw=visible[2]-visible[0];vh=visible[3]-visible[1]
    horizontal=anchor.split('-')[1]
    vx=safe[0] if horizontal=='left' else safe[2]-vw if horizontal=='right' else round((safe[0]+safe[2]-vw)/2)
    vy=safe[1] if anchor.startswith('top-') else safe[3]-vh
    if vx<safe[0] or vy<safe[1] or vx+vw>safe[2] or vy+vh>safe[3]:raise ValueError('Authentic mark does not fit fixed safe slot')
    layer=Image.new('RGBA',size);layer.alpha_composite(logo,(vx-visible[0],vy-visible[1]))
    return layer,{'anchor':anchor,'visible_bounds':[vx,vy,vx+vw,vy+vh],'safe_bounds':safe,
        'edge_padding_ratio':edge_padding_ratio or .055,'measurement':'Actual nonzero alpha bounds after resizing',
        'photograph_full_bleed':True,'preserve_exact_size':preserve_exact_size}


def _contrast(background,color,mark,position):
    from scent_card_blur import _mark_contrast
    try:return _mark_contrast(background,color,mark,position)
    except ValueError as exc:
        if 'no substantial ink pixels' not in str(exc):raise
        return {'ink':color,'passed':False,'minimum_ratio':0,'status':'unavailable',
                'error':str(exc),'method':'Actual alpha >=128 ink sample unavailable; no fabricated contrast pass'}


def _distance(a,b):
    return math.hypot(max(a[0]-b[2],b[0]-a[2],0),max(a[1]-b[3],b[1]-a[3],0))


def candidate_rank(r):
    return (not r['screen_passed'],bool(r['exclusion_intersections']),
            not(r['contrast_native']['passed'] and r['contrast_360']['passed']),
            not r['background_noise']['passed'],-r['minimum_native_mobile_contrast'],
            r['background_noise']['normalized_stddev'],r['background_noise']['edge_fraction'],
            -r['clearance_pixels'],ANCHORS.index(r['anchor']))


def select_photo_logo(background,mark,profile,*,anchor='auto',color='#000000',
                      edge_padding_ratio=EDGE_INSET_RATIO,exclusion_boxes=(),preserve_exact_size=False,content_boxes=()):
    if anchor!='auto' and anchor not in ANCHORS:raise ValueError('Unsupported fixed logo anchor')
    w,h=background.size
    for box in exclusion_boxes:
        if len(box)!=4 or any(not math.isfinite(v) for v in box) or box[0]>=box[2] or box[1]>=box[3]:
            raise ValueError('Logo exclusion needs finite output-pixel bounds')
    candidates=[]
    order=ANCHORS if anchor=='auto' else (anchor,*[a for a in ANCHORS if a!=anchor])
    for slot in order:
        layer,spacing=photo_logo_overlay(mark,background.size,profile,slot,edge_padding_ratio,preserve_exact_size)
        bounds=spacing['visible_bounds'];x0,y0,x1,y1=bounds;pad=math.ceil(min(w,h)*.012)
        region=[max(0,x0-pad),max(0,y0-pad),min(w,x1+pad),min(h,y1+pad)]
        intersections=[list(b) for b in exclusion_boxes if region[0]<b[2] and b[0]<region[2] and region[1]<b[3] and b[1]<region[3]]
        native=_contrast(background,color,layer.crop(bounds),(x0,y0));mobile_size=(360,max(1,round(h*360/w)));small=layer.resize(mobile_size,Image.Resampling.LANCZOS);mb=small.getchannel('A').getbbox()
        mobile=({'ink':color,'passed':False,'minimum_ratio':0,'status':'unavailable','error':'All mobile logo alpha vanished','method':'Actual resized alpha contains no ink; no fabricated pass'} if mb is None else
                _contrast(background.resize(mobile_size,Image.Resampling.LANCZOS),color,small.crop(mb),(mb[0],mb[1])))
        patch=background.crop(region).convert('L').resize((160,80),Image.Resampling.LANCZOS);deviation=ImageStat.Stat(patch).stddev[0]/255;edges=patch.filter(ImageFilter.FIND_EDGES).crop((1,1,159,79));edge_fraction=sum(edges.histogram()[32:])/(edges.width*edges.height);quiet=deviation<=.16 and edge_fraction<=.06
        r={**spacing,'ink':color,'contrast_native':native,'contrast_360':mobile,'clear_space_bounds':region,
            'exclusion_intersections':intersections,'clearance_pixels':round(min((_distance(region,b) for b in exclusion_boxes),default=math.hypot(w,h)),6),
            'minimum_native_mobile_contrast':min(native['minimum_ratio'],mobile['minimum_ratio']),
            'background_noise':{'normalized_stddev':round(deviation,6),'edge_fraction':round(edge_fraction,6),'maximum_stddev':.16,'maximum_edge_fraction':.06,'passed':quiet},
            'screen_passed':native['passed'] and mobile['passed'] and quiet and not intersections}
        candidates.append((layer,r))
    explicit=next((pair for pair in candidates if pair[1]['anchor']==anchor and pair[1]['screen_passed']),None)
    # content_boxes (scripted card text/art, also in exclusion_boxes): when no slot is clear,
    # never let the mark cross our own typography or ingredient art if another slot avoids it.
    covers=lambda r:any(r['clear_space_bounds'][0]<c[2] and c[0]<r['clear_space_bounds'][2] and r['clear_space_bounds'][1]<c[3] and c[1]<r['clear_space_bounds'][3] for c in content_boxes)
    chosen=explicit or min(candidates,key=lambda pair:(covers(pair[1]),*candidate_rank(pair[1])))
    return chosen[0],{'revision':'photo-logo-six-slots-r1',**chosen[1],
        'status':'screen_passed_pending_visual_qa' if chosen[1]['screen_passed'] else 'needs_rework',
        'requested_anchor':anchor,'explicit_anchor_fallback':anchor!='auto' and chosen[1]['anchor']!=anchor,
        'candidates':[r for _,r in candidates],'ranking_objective':RANKING,'stable_tie_order':list(ANCHORS),
        'selected_rank':list(candidate_rank(chosen[1])),**({'content_overlap_priority':{'rule':'Slots whose clear space crosses scripted card text or ingredient art rank after every slot that does not, before ranking_objective','selected_covers_content':covers(chosen[1])}} if content_boxes else {}),'measurement_quantization':'Region stddev, edge fraction and clearance rounded to6 decimals before ranking; measured contrast precision retained.','visual_review_required':True,
        'limitations':'Fixed-slot contrast/texture and supplied real exclusions only; inspect every actual native/mobile image. All-failed candidates remain advisory rework.'}


def write_slot_review(background,mark,profile,receipt,path):
    """Diagnostic only: six labeled actual-crop previews, never a delivered image."""
    from pathlib import Path
    panels=[]
    for slot in ANCHORS:
        candidate=next(r for r in receipt['candidates'] if r['anchor']==slot)
        overlay,_=photo_logo_overlay(mark,background.size,profile,slot,receipt['edge_padding_ratio'],receipt.get('preserve_exact_size',False))
        preview=background.convert('RGBA');preview.alpha_composite(overlay);preview=preview.convert('RGB');preview.thumbnail((320,440),Image.Resampling.LANCZOS)
        tile=Image.new('RGB',(360,550),'#eeeeee');tile.paste(preview,((360-preview.width)//2,48));d=ImageDraw.Draw(tile)
        d.text((12,8),slot+((' SELECTED' if receipt['screen_passed'] else ' BEST CANDIDATE - REWORK') if slot==receipt['anchor'] else ''),fill='black')
        reasons=[]
        if candidate['exclusion_intersections']:reasons.append('subject/art exclusion')
        if not candidate['contrast_native']['passed']:reasons.append('native ink contrast')
        if not candidate['contrast_360']['passed']:reasons.append('mobile ink contrast unavailable/low')
        if not candidate['background_noise']['passed']:reasons.append('busy background')
        d.text((12,492),'PASS SCREEN' if candidate['screen_passed'] else 'FAIL SCREEN',fill='black')
        d.text((12,506),'Contrast min '+str(candidate['minimum_native_mobile_contrast']),fill='black')
        d.text((12,520),'; '.join(reasons)[:53] or 'Visual review still required',fill='black');panels.append(tile)
    sheet=Image.new('RGB',(1080,1100),'white')
    for i,tile in enumerate(panels):sheet.paste(tile,((i%3)*360,(i//3)*550))
    path=Path(path);sheet.save(path,quality=92)
    return path

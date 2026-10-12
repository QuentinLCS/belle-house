"""Opt-in strict real-square card crops; no image processing or layout changes."""
import math
POLICY='contained-square-r1'

def choose(size,subject,protected,design,full_height=None):
    from card_availability import validate_bounds
    from scent_card_geometry import side_geometry,surround_zones,ImageRegenerationRequired
    from scent_card_variants import DESIGN,SURROUND
    if design not in (DESIGN,SURROUND):raise ValueError('Unsupported contained-square card design')
    if len(size)!=2 or any(type(v) is not int or v<=0 for v in size):raise ValueError('Integer native source dimensions required')
    w,h=size
    validate_bounds(subject,size,'subject_box');validate_bounds(protected,size,'protected_box')
    union=[min(subject[0],protected[0]),min(subject[1],protected[1]),max(subject[2],protected[2]),max(subject[3],protected[3])]
    def valid(crop):
        x,y,r,b=crop;s=r-x
        if not(0<=x<r<=w and 0<=y<b<=h and s==b-y and x<=union[0] and y<=union[1] and union[2]<=r and union[3]<=b):return False
        local=[v-crop[i%2] for i,v in enumerate(union)]
        try:
            if design==DESIGN:side_geometry(s,local)
            else:
                surround_zones(s,local)
                if abs((subject[0]+subject[2])/2-x-s/2)>s*.01:return False
        except ImageRegenerationRequired:return False
        return True
    if full_height is not None and valid(full_height):return full_height
    cx=(full_height[0]+full_height[2])/2 if full_height else (subject[0]+subject[2])/2
    cy=h/2
    def nearest(lo,hi,wanted):
        # Half-integer ties choose smaller coordinates deterministically.
        return min(hi,max(lo,math.ceil(wanted-.5)))
    for s in range(min(w,h),0,-1):
        xl=max(0,math.ceil(union[2]-s));xh=min(w-s,math.floor(union[0]))
        yl=max(0,math.ceil(union[3]-s));yh=min(h-s,math.floor(union[1]))
        if design==DESIGN:
            limit=math.floor(round(s*.515)-s*.02)-1
            xl=max(xl,math.ceil(union[2]-limit))
        else:
            xl=max(xl,math.ceil(union[2]-.69*s));xh=min(xh,math.floor(union[0]-.31*s))
            yl=max(yl,math.ceil(union[3]-49/60*s));yh=min(yh,math.floor(union[1]-s/6))
            center=(subject[0]+subject[2])/2
            xl=max(xl,math.ceil(center-.51*s));xh=min(xh,math.floor(center-.49*s))
        if xl>xh or yl>yh:continue
        x=nearest(xl,xh,cx-s/2);y=nearest(yl,yh,cy-s/2)
        crop=[x,y,x+s,y+s]
        if valid(crop):return crop
    raise ValueError('No genuine contained square fits complete item/contact and fixed '+design+' geometry')

# Implicit first-try square-blur crops only; explicit crops, surround and choose() are unchanged.
HALF_CARD_REVISION='half-card-bottle-centering-r1'
HALF_CARD_BLUR_START=.43  # first_try_image_exports.blur_background ramp start
HALF_CARD_BLUR_END=.515
HALF_CARD_TARGET=(.25,.5)  # centre of the clear left half
HALF_CARD_TOLERANCE=.01

def half_card(size,bottle,contact=None):
    """Centre the measured bottle at (25%,50%) of a genuine integer in-source square.
    Contact is containment only. Impossible cases return the best advisory square; never raises for valid bounds."""
    from card_availability import validate_bounds
    if len(size)!=2 or any(type(v) is not int or v<=0 for v in size):raise ValueError('Integer native source dimensions required')
    w,h=size;validate_bounds(bottle,size,'primary_box')
    if contact is not None:validate_bounds(contact,size,'primary_contact_box')
    cx=(bottle[0]+bottle[2])/2;cy=(bottle[1]+bottle[3])/2;bw=bottle[2]-bottle[0]
    def nearest(lo,hi,wanted):return min(hi,max(lo,math.ceil(wanted-.5)))
    def window(s,boxes,clear):
        # Analytic per-side bounds; no per-pixel search.
        xl,xh,yl,yh=0,w-s,0,h-s
        for b in boxes:xl=max(xl,math.ceil(b[2]-s));xh=min(xh,math.floor(b[0]));yl=max(yl,math.ceil(b[3]-s));yh=min(yh,math.floor(b[1]))
        if clear:xl=max(xl,math.ceil(bottle[2]-round(s*HALF_CARD_BLUR_START)))
        return (xl,xh,yl,yh) if xl<=xh and yl<=yh else None
    def residual(s,x,y):return cx-x-HALF_CARD_TARGET[0]*s,cy-y-HALF_CARD_TARGET[1]*s
    # Intact bottle+contact outranks sharpness; contact clips only when no square contains both.
    tiers=[('bottle_contact_clear',[bottle,contact],True),('bottle_contact_blurred',[bottle,contact],False),('bottle_clear_contact_clipped',[bottle],True),('bottle_blurred',[bottle],False)]
    if contact is None:tiers=[('bottle_clear',[bottle],True),('bottle_blurred',[bottle],False)]
    for name,boxes,clear in tiers:
        best=None
        for s in range(min(w,h),0,-1):
            bounds=window(s,boxes,clear)
            if bounds is None:continue
            xl,xh,yl,yh=bounds
            # Clear tiers: nearest the target. Blurred tiers: least bottle under the ramp, then nearest vertically.
            x=nearest(xl,xh,cx-HALF_CARD_TARGET[0]*s) if clear else xh;y=nearest(yl,yh,cy-HALF_CARD_TARGET[1]*s)
            dx,dy=residual(s,x,y);off=math.hypot(dx,dy)/s;tol=max(.5,HALF_CARD_TOLERANCE*s)
            if not clear:key=(round((bottle[2]-max(bottle[0],x+round(s*HALF_CARD_BLUR_START)))/bw,9),round(off,9),-s)
            # Largest side whose bottle centre is on target; otherwise least normalized residual, then largest side.
            elif abs(dx)<=tol and abs(dy)<=tol:key=(0,-s,round(off,9))
            else:key=(1,round(off,9),-s)
            if best is None or key<best[0]:best=(key,[x,y,x+s,y+s])
        if best:return best[1],half_card_report(size,best[1],bottle,contact,name)
    s=min(w,h);x=nearest(0,w-s,cx-HALF_CARD_TARGET[0]*s);y=nearest(0,h-s,cy-HALF_CARD_TARGET[1]*s)
    return [x,y,x+s,y+s],half_card_report(size,[x,y,x+s,y+s],bottle,contact,'bottle_clipped_best_effort')

def half_card_report(size,crop,bottle,contact,tier):
    """Measured placement only; never a quality pass."""
    x,y,r,b=crop;s=r-x;start=round(s*HALF_CARD_BLUR_START)
    def local(box):return None if box is None else [box[0]-x,box[1]-y,box[2]-x,box[3]-y]
    def loss(box):return None if box is None else dict(zip(('left','top','right','bottom'),(max(0,x-box[0]),max(0,y-box[1]),max(0,box[2]-r),max(0,box[3]-b))))
    def blurred(box):return None if box is None else max(0,min(box[2]-x,s)-max(box[0]-x,start))
    lb=local(bottle);actual=[(lb[0]+lb[2])/2,(lb[1]+lb[3])/2];target=[HALF_CARD_TARGET[0]*s,HALF_CARD_TARGET[1]*s];res=[actual[0]-target[0],actual[1]-target[1]];tol=max(.5,HALF_CARD_TOLERANCE*s)
    clear=max(0,min(lb[2],start)-max(lb[0],0))/(lb[2]-lb[0])
    return {'revision':HALF_CARD_REVISION,'design':'square-blur-r1','tier':tier,'source_size':list(size),'crop_box_pixels':list(crop),'side_pixels':s,
            'bottle_box_pixels':list(bottle),'contact_box_pixels':list(contact) if contact is not None else None,'contact_status':'measured' if contact is not None else 'unavailable',
            'target_center_local':target,'target_center_normalized':list(HALF_CARD_TARGET),'actual_center_local':actual,'actual_center_normalized':[v/s for v in actual],
            'residual_pixels':res,'residual_normalized':[v/s for v in res],'tolerance_normalized':HALF_CARD_TOLERANCE,'centered_within_tolerance':abs(res[0])<=tol and abs(res[1])<=tol,
            'blur_start_x_local':start,'blur_end_x_local':round(s*HALF_CARD_BLUR_END),'clear_region_local':[0,0,start,s],'bottle_clear_region_width_fraction':clear,
            'bottle_blur_overlap_pixels':blurred(bottle),'contact_blur_overlap_pixels':blurred(contact),'bottle_edge_loss_pixels':loss(bottle),'contact_edge_loss_pixels':loss(contact),
            'basis':'Genuine integer in-source square; bottle centre targets the clear left half; contact is containment only'+('' if contact is not None else ' (no contact measured; contact containment not claimed)')+'; secondary items may crop.','quality_pass_claimed':False}

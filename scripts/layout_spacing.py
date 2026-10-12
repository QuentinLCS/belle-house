"""Shared artwork content padding; photographs remain full bleed."""
import math

EDGE_INSET_RATIO = .065


def safe_inset(size, story=False, ratio=EDGE_INSET_RATIO):
    """Return the short-edge inset in pixels; story affects top-safe bounds only."""
    if len(size)!=2 or any(not isinstance(v,(int,float)) or not math.isfinite(v) or v<=0 for v in size):
        raise ValueError('Positive finite canvas dimensions required')
    if not isinstance(ratio,(int,float)) or not math.isfinite(ratio) or not .05 <= ratio <= .15:
        raise ValueError("Content padding ratio must be between 0.05 and 0.15")
    return math.ceil(min(size)*ratio)


def safe_bounds(size, story=False, ratio=EDGE_INSET_RATIO):
    inset=safe_inset(size, ratio=ratio)
    return [inset,max(inset,math.ceil(size[1]*.145)) if story else inset,size[0]-inset,size[1]-inset]

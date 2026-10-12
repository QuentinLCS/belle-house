"""Context-local observation of deterministic card ink; never alters rendering."""
from contextlib import contextmanager
from contextvars import ContextVar
from PIL import Image

_observer = ContextVar('scent_card_logo_observer', default=None)


def observer():
    return _observer.get()


@contextmanager
def capture(bounds, sink):
    def observe(painter, before, rendered, ink):
        matches=[(i,mask) for i,(mask,threshold,_) in enumerate(painter.marks)
                 if threshold==3 and list(mask.getbbox() or ())==list(bounds)]
        if len(matches)!=1:return
        index,mask=matches[0]
        clean=before.copy()
        for i,(other,_,_) in enumerate(painter.marks):
            if i==index:continue
            glyph=Image.new('RGBA',clean.size,ink);glyph.putalpha(other)
            clean.alpha_composite(glyph)
        logo=Image.new('RGBA',clean.size,ink);logo.putalpha(mask)
        sink.append({'clean':clean,'logo':logo,'original':rendered.copy(),'ink':ink})
    token=_observer.set(observe)
    try:yield
    finally:_observer.reset(token)

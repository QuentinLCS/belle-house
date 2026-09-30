"""Deterministic collection typography and backgrounds; no model calls."""
from pathlib import Path
from PIL import Image, ImageColor, ImageFont
import numpy as np


def square_geometry(size):
    """Keep fixed bottle axes while reserving real gutters around all nine cells."""
    w, h = size
    scale = min(w, h) / 1440
    side = round(.28 * w)
    left, top = round((w - side) / 2), round(.395 * h)
    band_height = round(60 * scale)
    return {
        'column_centres': (.145 * w, .50 * w, .855 * w),
        'row_baselines': (.242 * h, .58 * h, .861 * h),
        'cell_width': .255 * w,
        'minimum_cell_gap': round(32 * scale),
        'center_bounds': [left, top - band_height, left + side, top + side],
        'artwork_bounds': [left, top, left + side, top + side],
        'theme_band': [left, top - band_height, left + side, top],
        'headline_size': round(62 * scale),
    }


def cell_clearance(first, second):
    """Empty horizontal or vertical gutter between two rectangular grid cells."""
    return max(first[0] - second[2], second[0] - first[2],
               first[1] - second[3], second[1] - first[3])


def display_font(size, cfg, root, weight=500):
    import scent_categories as sc
    spec = cfg.get('display_font')
    if not spec:
        from compose_image_set import font
        return font(size, serif=True)
    path = Path(root) / spec['path']
    if sc.sha(path) != spec['sha256']:
        raise ValueError('Collection display font changed')
    font = ImageFont.truetype(str(path), round(size))
    font.set_variation_by_axes([weight])
    return font


def gradient_background(size, category, cfg):
    """Visible ivory-to-theme gradient, continuous behind the entire layout."""
    w, h = size
    spec = cfg.get('background', {})
    if spec.get('mode') != 'soft_theme_gradient':
        return Image.new('RGBA', size, 'white')
    base = np.array(ImageColor.getrgb(spec.get('base', '#FFFCF6')), dtype=float)
    colour = category.get('gradient_colour', category.get('header_colour', '#E4DED3'))
    tint = np.array(ImageColor.getrgb(colour), dtype=float)
    # Pastel swatches are too close to ivory to read as a gradient. Deepen their
    # existing hue by a fixed contrast floor, without changing the palette.
    delta = np.maximum(base - tint, 0)
    distance = float(np.max(delta))
    target = float(spec.get('minimum_channel_transition', 82))
    if distance < target:
        delta = delta * (target / distance) if distance > 1 else np.full(3, target)
        tint = np.clip(base - delta, 135, 250)
    y, x = np.mgrid[0:h, 0:w]
    xn, yn = x / max(1,w-1), y / max(1,h-1)
    # Nearly ivory at upper left; noticeably coloured lower/right perimeter.
    # Smoothstep avoids visible bands or abrupt blocks of colour.
    t = np.clip(.22*xn + .78*yn, 0, 1)
    amount = t*t*(3-2*t)
    pixels = np.clip(base[None,None,:]*(1-amount[:,:,None])+tint[None,None,:]*amount[:,:,None],0,255).astype('uint8')
    return Image.fromarray(pixels).convert('RGBA')


def theme_band_style(image, box, category):
    """Dark theme-related title band; contrast against both text and actual gradient."""
    from compose_video_ending import contrast
    x,y,r,b=map(round,box)
    rgb=np.array(ImageColor.getrgb(category.get('header_colour','#E4DED3')),dtype=float)
    neighbours=[image.getpixel((max(0,x-2),max(0,y))),image.getpixel((min(image.width-1,r+2),min(image.height-1,b))) ]
    samples=['#%02x%02x%02x'%tuple(p[:3]) for p in neighbours]
    for factor in (.35,.30,.25,.20,.15):
        fill='#%02x%02x%02x'%tuple((rgb*factor).astype(int))
        text_ratio=contrast('#FFFFFF',fill);edge_ratio=min(contrast(fill,c) for c in samples)
        if text_ratio>=4.5 and edge_ratio>=3:break
    if text_ratio<4.5 or edge_ratio<3:raise ValueError('Theme title band lacks contrast')
    return {'fill':fill,'ink':'#FFFFFF','text_contrast':round(text_ratio,2),'gradient_contrast':round(edge_ratio,2),'mode':'deep-theme-white-title-r1'}

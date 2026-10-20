"""Adaptive "B" text panels for source-bound carousels (source-carousel-panel-theme-b-r1).

Quentin approved this treatment on 19 October 2026 from the adaptive B board
(outputs/text-panel-directions-20261019/adaptive-board.html): opaque cards with scooped corners, a concentric
inner trim and edge diamonds, coloured per scene (light scenes: light tint and dark ink; dark scenes: deep tone and
light ink), product brand logos inside the cards, and the Belle House mark unframed on the photograph.

It is a display layer only. `source_carousel.render(..., panel_theme=<pin>)` calls `render_adaptive`, which reuses
the verified chain, the same genuine 4:5 crop, the same pinned fonts and the same authentic logos. Chains, bindings,
requests and masters are never re-hashed or touched. Without a theme pin, `render` is unchanged.

The theme file is a root-adopted, pinned JSON record. Its palettes are art-directed per scene, not sampled. Its
Belle House placements come from each slide's delivered render receipt, and its product boxes are hand-read from
the masters (an attestation, not a pixel measurement). Anything outside the schema fails closed.
"""
import json
import math
import re
from pathlib import Path

import source_carousel as sc
from source_editorial import BELLE_HOUSE, SANS, SERIF, _font, _font_pin, canonical, sha_file

PANEL_THEME_REVISION = 'source-carousel-panel-theme-b-r1'
DISPLAY_REVISION = 'source-carousel-display-r3-adaptive-b'
# r2 (19 Oct 2026, Quentin: "can we have it fixed at the bottom center?"): one fixed bottom-centre Belle House mark
# on every slide of the layout, at the approved 173x79 visible size and 26 px bottom inset; never moved for contrast
# or texture (black/white only). Persona cards are compact so the mark and the bottle both keep their room.
PANEL_THEME_REVISION_R2 = 'source-carousel-panel-theme-b-r2'
DISPLAY_REVISION_R2 = 'source-carousel-display-r4-adaptive-b-fixed-mark'
FIXED_MARK = {'anchor': 'bottom-center', 'visible_bounds': [454, 1245, 627, 1324]}
# r3 (19 Oct 2026, Quentin: these thematic carousel slides must be square): 1080x1080, same B cards, palettes,
# Vietnamese headings and the same fixed bottom-centre mark (173x79, 26 px bottom inset). The square crop's vertical
# offset is chosen per slide from hand-read per-item boxes so no cap, base or label is covered; a slide that cannot
# fit is reported as infeasible, never squeezed by shrinking text below its floor or covering a bottle.
PANEL_THEME_REVISION_R3 = 'source-carousel-panel-theme-b-r3'
DISPLAY_REVISION_R3 = 'source-carousel-display-r5-adaptive-b-square'
SQUARE_SIZE = (1080, 1080)
SQUARE_PROFILE = 'carousel-1x1'
FIXED_MARK_SQUARE = {'anchor': 'bottom-center', 'visible_bounds': [454, 975, 627, 1054]}
SQUARE_CROP_REVISION = 'source-carousel-square-offset-crop-r1'
HEADER_ANCHORS = ('center', 'left', 'right')
# AGENTS r147 proposal, uniform square layout (Quentin: titles "always top-centered", labels "always the same height
# and eventually same width ... consistent"): opt-in r4. Every section slide has the same top-centred header box and
# three identical 334x158 product cards at fixed positions; names at their 41.04 px floor in balanced <= 2 lines. The
# Belle House mark is fixed lower and 12% smaller on every slide. r1-r3 constants and receipts are untouched.
PANEL_THEME_REVISION_R4 = 'source-carousel-panel-theme-b-r4'
DISPLAY_REVISION_R4 = 'source-carousel-display-r6-adaptive-b-square-uniform'
FIXED_MARK_SQUARE_R4 = {'anchor': 'bottom-center', 'visible_bounds': [464, 1002, 616, 1070]}
UNIFORM_R4 = {'header_top': 26, 'header_h': 127, 'card_w': 334, 'card_h': 158, 'gap': 12, 'inner_pad': 17,
              'pad_t': 9, 'pad_b': 9, 'brand_h': 26, 'name_gap': 6, 'mark_gap': 8, 'name_px': 41.04}
# AGENTS r147 proposal, shared product label (Quentin: "Labels ... consistent component all across layouts using them";
# Tuesday's layout "saved for single item per page carousel default"): opt-in r5. Every product label, Monday's three
# cards and the single-item panel alike, is the same component (optional heading row, the authentic brand logo centred
# ABOVE the product name, the name centred below), with Monday's r4 type contract. Section slides keep r4's geometry.
PANEL_THEME_REVISION_R5 = 'source-carousel-panel-theme-b-r5'
DISPLAY_REVISION_R5 = 'source-carousel-display-r7-shared-product-label'
LABEL_R5 = {'pad_t': 9, 'pad_b': 9, 'brand_h': 26, 'name_gap': 6, 'name_px': 41.04, 'heading_h': 44, 'heading_gap': 6,
            'name_area': {1: 46, 2: None}, 'panel_w': 640}  # name_area[2] is r4's card name area (derived below)
SQUARE_THEME_REVISIONS = (PANEL_THEME_REVISION_R3, PANEL_THEME_REVISION_R4, PANEL_THEME_REVISION_R5)
UNIFORM_THEME_REVISIONS = (PANEL_THEME_REVISION_R4, PANEL_THEME_REVISION_R5)
DISPLAYS = {PANEL_THEME_REVISION: DISPLAY_REVISION, PANEL_THEME_REVISION_R2: DISPLAY_REVISION_R2,
            PANEL_THEME_REVISION_R3: DISPLAY_REVISION_R3, PANEL_THEME_REVISION_R4: DISPLAY_REVISION_R4,
            PANEL_THEME_REVISION_R5: DISPLAY_REVISION_R5}
MARK_SLOTS = {PANEL_THEME_REVISION_R3: FIXED_MARK_SQUARE, PANEL_THEME_REVISION_R4: FIXED_MARK_SQUARE_R4,
              PANEL_THEME_REVISION_R5: FIXED_MARK_SQUARE_R4}
# Approved B geometry, as fractions of the post width (the board's cqw units / 100).
FRAME = {'corner_radius': 0.024, 'trim_inset': 0.0075, 'trim_width': 0.003, 'diamond': 0.013}
THEME_KEYS = frozenset({'revision', 'frame', 'approval', 'jobs'})
APPROVAL_KEYS = frozenset({'quote', 'source', 'board'})
JOB_KEYS = frozenset({'binding_sha256', 'members'})
MEMBER_KEYS = frozenset({'mood', 'card', 'ink', 'trim', 'belle_house', 'product_box', 'master_sha256'})
MARK_KEYS = frozenset({'anchor', 'ink', 'visible_bounds', 'basis'})
ANCHORS = frozenset({'top-left', 'top-right', 'top-center', 'bottom-left', 'bottom-right', 'bottom-center'})
HEX = re.compile(r'#[0-9A-F]{6}')
MIN_TEXT_CONTRAST = 7.0
SUPERSAMPLE = 4
CLEARANCE = 12  # px kept between a card and the declared product box
# Type, as fractions of the post width; floors keep names >= 13.6 px on a 360 px phone.
TYPE = {'section': (0.062, 0.050), 'name': (0.044, 0.038), 'persona': (0.046, 0.038), 'persona_name': (0.062, 0.048),
        'title': (0.071, 0.055), 'subtitle': (0.026, 0.022)}


def _lum(hexcol):
    def ch(c):
        c /= 255
        return c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4
    r, g, b = (int(hexcol[i:i + 2], 16) for i in (1, 3, 5))
    return 0.2126 * ch(r) + 0.7152 * ch(g) + 0.0722 * ch(b)


def contrast(a, b):
    la, lb = sorted((_lum(a), _lum(b)), reverse=True)
    return round((la + 0.05) / (lb + 0.05), 2)


def _rgb(hexcol):
    return tuple(int(hexcol[i:i + 2], 16) for i in (1, 3, 5))


def check_translations(translations, heading_lines, what):
    """r2 Vietnamese display layer: exactly one record per heading role (never an item/product name); each keeps
    the exact sheet quote it translates. Display text is NFC so the pinned serif's precomposed glyphs are used."""
    import unicodedata
    req = sc.require
    req(isinstance(translations, dict) and set(translations) == set(heading_lines),
        what + ': translations must cover exactly the heading roles ' + ', '.join(sorted(heading_lines)))
    for role, t in translations.items():
        req(isinstance(t, dict) and set(t) == {'source', 'display'}, what + f': translation {role} needs source and display')
        req(t['source'] == heading_lines[role]['text'], what + f': translation {role} source is not the exact sheet quote')
        req(isinstance(t['display'], str) and t['display'].strip() == t['display'] and t['display']
            and unicodedata.normalize('NFC', t['display']) == t['display'], what + f': translation {role} display must be trimmed NFC text')


def validate_member_entry(entry, what, revision=PANEL_THEME_REVISION):
    req = sc.require
    if revision in SQUARE_THEME_REVISIONS:
        keys = (MEMBER_KEYS - {'product_box'}) | {'translations', 'item_boxes', 'crop_offset_y', 'header_anchor'}
        if revision == PANEL_THEME_REVISION_R3 and isinstance(entry, dict) and 'label_density' in entry:  # optional, one of LABEL_DENSITIES
            keys = keys | {'label_density'}
            req(entry['label_density'] in LABEL_DENSITIES, what + ': label_density must be one of ' + ', '.join(LABEL_DENSITIES))
        if revision == PANEL_THEME_REVISION_R5 and isinstance(entry, dict) and 'label_name_lines' in entry:
            keys = keys | {'label_name_lines'}  # single-item panels: the series' shared name-area height (1 or 2 lines)
            req(entry['label_name_lines'] in (1, 2), what + ': label_name_lines must be 1 or 2')
    else:
        keys = MEMBER_KEYS | ({'translations'} if revision == PANEL_THEME_REVISION_R2 else set())
    req(isinstance(entry, dict) and set(entry) == keys, what + ': panel member needs exactly ' + ', '.join(sorted(keys)))
    if revision in SQUARE_THEME_REVISIONS:
        boxes = entry['item_boxes']
        req(isinstance(boxes, list) and all(isinstance(b, list) and len(b) == 4 and all(type(v) is int for v in b)
                                            and 0 <= b[0] < b[2] and 0 <= b[1] < b[3] for b in boxes),
            what + ': item_boxes are integer master-pixel [x0, cap, x1, base] boxes, one per depicted item')
        req(type(entry['crop_offset_y']) is int and entry['crop_offset_y'] >= 0, what + ': crop_offset_y must be a non-negative int')
        req(entry['header_anchor'] in HEADER_ANCHORS + (None,), what + ': header_anchor must be center, left, right or null')
        req(revision not in UNIFORM_THEME_REVISIONS or entry['header_anchor'] in ('center', None),
            what + ': r4 headers are always top-centred (center, or null for persona and cover)')
    if revision in (PANEL_THEME_REVISION_R2, *SQUARE_THEME_REVISIONS):
        req(isinstance(entry['translations'], dict) and all(r in ('section', 'persona', 'title') for r in entry['translations']),
            what + ': translations are for section, persona or title headings only')
    req(entry['mood'] in ('light', 'dark'), what + ': mood must be light or dark')
    req(isinstance(entry['master_sha256'], str) and sc.SHA.fullmatch(entry['master_sha256']),
        what + ': master_sha256 pins the image the placements were read from')
    for k in ('card', 'ink', 'trim'):
        req(isinstance(entry[k], str) and HEX.fullmatch(entry[k]), what + f': {k} must be #RRGGBB (uppercase)')
    dark = entry['mood'] == 'dark'
    req((_lum(entry['card']) < 0.18) == dark, what + ': card tone does not match its mood')
    req(contrast(entry['ink'], entry['card']) >= MIN_TEXT_CONTRAST, what + ': text contrast below 7:1')
    logo = '#FFFFFF' if dark else '#000000'
    req(contrast(logo, entry['card']) >= MIN_TEXT_CONTRAST, what + ': brand logo contrast below 7:1')
    mark = entry['belle_house']
    req(isinstance(mark, dict) and set(mark) == MARK_KEYS and mark['anchor'] in ANCHORS
        and mark['ink'] in ('black', 'white') and isinstance(mark['basis'], str) and mark['basis'].strip(),
        what + ': belle_house needs anchor, ink (black|white), visible_bounds and a basis')
    vb = mark['visible_bounds']
    req(isinstance(vb, list) and len(vb) == 4 and all(type(v) is int for v in vb)
        and 0 <= vb[0] < vb[2] <= sc.SIZE[0] and 0 <= vb[1] < vb[3] <= sc.SIZE[1],
        what + ': visible_bounds must be integer [x0, y0, x1, y1] inside 1080x1350')
    box = entry.get('product_box')
    req(revision in SQUARE_THEME_REVISIONS or box is None or (isinstance(box, list) and len(box) == 4 and all(type(v) is int for v in box)
                        and 0 <= box[0] < box[2] <= sc.SIZE[0] and 0 <= box[1] < box[3] <= sc.SIZE[1]),
        what + ': product_box must be null or integer [x0, y0, x1, y1] inside 1080x1350')


def load(root, descriptor, job_id, binding_sha256, member_id):
    """Pinned theme -> (pin, member entry). Strict schema; the job's binding must be the verified live one."""
    req = sc.require
    path = sc.pin(root, descriptor, 'panel theme')
    theme = json.loads(path.read_text())
    req(isinstance(theme, dict) and set(theme) == THEME_KEYS and theme['revision'] in DISPLAYS,
        'panel theme needs exactly ' + ', '.join(sorted(THEME_KEYS)) + ' at ' + ' or '.join(DISPLAYS))
    req(theme['frame'] == FRAME, 'panel theme frame differs from the approved B geometry')
    ap = theme['approval']
    req(isinstance(ap, dict) and set(ap) == APPROVAL_KEYS and all(isinstance(ap[k], str) and ap[k].strip()
                                                                  for k in ('quote', 'source')),
        'panel theme approval needs the quoted user approval, its source and the approved board pin')
    sc.pin(root, ap['board'], 'approved panel board')
    jobs = theme['jobs']
    req(isinstance(jobs, dict) and job_id in jobs, 'panel theme has no entry for ' + job_id)
    job = jobs[job_id]
    req(isinstance(job, dict) and set(job) == JOB_KEYS and job['binding_sha256'] == binding_sha256,
        'panel theme was made for another carousel binding of ' + job_id)
    req(isinstance(job['members'], dict) and member_id in job['members'], 'panel theme has no member ' + member_id)
    entry = job['members'][member_id]
    validate_member_entry(entry, f'{job_id}/{member_id}', theme['revision'])
    if theme['revision'] in (PANEL_THEME_REVISION_R2, *SQUARE_THEME_REVISIONS):
        slot = MARK_SLOTS.get(theme['revision'], FIXED_MARK)
        mark = entry['belle_house']
        req(mark['anchor'] == slot['anchor'] and mark['visible_bounds'] == slot['visible_bounds'],
            f'{job_id}/{member_id}: the Belle House mark stays fixed at bottom centre ' + str(slot['visible_bounds']))
    return {'path': descriptor['path'], 'sha256': descriptor['sha256']}, entry, theme['revision']


# ---------- drawing ----------

def _shape_mask(w, h, r, inset, ss):
    """B shape at `inset`: rectangle inset on every side minus quarter discs centred on the OUTER corners (radius
    r + inset), so the inner trim runs concentric with the scooped edge."""
    from PIL import Image, ImageDraw
    m = Image.new('L', (w * ss, h * ss), 0)
    d = ImageDraw.Draw(m)
    t = inset * ss
    d.rectangle([t, t, w * ss - t - 1, h * ss - t - 1], fill=255)
    k = (r + inset) * ss
    for cx, cy in ((0, 0), (w * ss, 0), (0, h * ss), (w * ss, h * ss)):
        d.ellipse([cx - k, cy - k, cx + k, cy + k], fill=0)
    return m


def draw_card(canvas, box, entry):
    """Opaque B card on `canvas` (RGBA) at integer box [x0, y0, x1, y1]; returns the card, trim and diamond boxes."""
    from PIL import Image, ImageChops, ImageDraw
    W = canvas.size[0]
    x0, y0, x1, y1 = box
    w, h = x1 - x0, y1 - y0
    ss = SUPERSAMPLE
    r, d, tw, dia = (FRAME[k] * W for k in ('corner_radius', 'trim_inset', 'trim_width', 'diamond'))
    big = Image.new('RGBA', (w * ss, h * ss), (0, 0, 0, 0))
    fill = _shape_mask(w, h, r, 0, ss)
    big.paste(Image.new('RGBA', big.size, _rgb(entry['card']) + (255,)), (0, 0), fill)
    ring = ImageChops.subtract(_shape_mask(w, h, r, d, ss), _shape_mask(w, h, r, d + tw, ss))
    trim = Image.new('RGBA', big.size, _rgb(entry['trim']) + (255,))
    big.paste(trim, (0, 0), ring)
    dd = ImageDraw.Draw(big)
    half = dia * ss / 2 ** 0.5
    cx = w * ss / 2
    diamonds = []
    for cy in ((d + tw / 2) * ss, (h - d - tw / 2) * ss):
        dd.polygon([(cx, cy - half), (cx + half, cy), (cx, cy + half), (cx - half, cy)], fill=_rgb(entry['trim']) + (255,))
        diamonds.append([x0 + (cx - half) / ss, y0 + (cy - half) / ss, x0 + (cx + half) / ss, y0 + (cy + half) / ss])
    card = big.resize((w, h), Image.Resampling.LANCZOS)
    canvas.alpha_composite(card, (x0, y0))
    inner = d + tw
    return {'box': list(box), 'reading_area': [x0 + inner, y0 + inner, x1 - inner, y1 - inner],
            'diamonds': [[round(v, 2) for v in b] for b in diamonds]}


def _lines_fit(draw, text, path, start, floor, width, max_lines):
    """Largest size from start to floor whose greedy wrap fits width in max_lines; else floor with every word kept
    whole (a word wider than the width stays on its own line and is reported)."""
    size = start
    while size >= floor - 1e-9:
        font = _font(path, size, True)
        lines = sc._wrap(draw, text, font, width)
        if lines is not None and len(lines) <= max_lines:
            return font, size, lines, False
        size *= .97
    font = _font(path, floor, True)
    lines = sc._force_wrap(draw, text, font, width)
    return font, floor, lines, any(draw.textlength(x, font=font) > width for x in lines)


def _metrics(font):
    ascent, descent = font.getmetrics()
    return ascent, descent


def _block_height(font, n, leading=1.06):
    ascent, descent = _metrics(font)
    return ascent + descent + (n - 1) * round(font.size * leading)


def _draw_lines(draw, lines, font, cx, y, fill, leading=1.06):
    bounds = []
    for k, line in enumerate(lines):
        yy = y + k * round(font.size * leading)
        draw.text((cx, yy), line, font=font, fill=fill, anchor='ma')
        bounds.append([round(v, 2) for v in draw.textbbox((cx, yy), line, font=font, anchor='ma')])
    return bounds


def _ink_block(draw, lines, font, leading=1.06):
    """Measured ink extent of centred lines drawn on baselines `leading` apart: (height, top offset)."""
    step = round(font.size * leading)
    tops, bottoms = [], []
    for k, line in enumerate(lines):
        b = draw.textbbox((0, k * step), line, font=font, anchor='ms')
        tops.append(b[1])
        bottoms.append(b[3])
    return max(bottoms) - min(tops), -min(tops)


def _draw_ink_block(draw, lines, font, cx, top, fill, leading=1.06):
    """Draw lines so the block's measured ink starts exactly at `top`; returns per-line ink boxes."""
    step = round(font.size * leading)
    _, offset = _ink_block(draw, lines, font, leading)
    bounds = []
    for k, line in enumerate(lines):
        base = top + offset + k * step
        draw.text((cx, base), line, font=font, fill=fill, anchor='ms')
        bounds.append([round(v, 2) for v in draw.textbbox((cx, base), line, font=font, anchor='ms')])
    return bounds


# r2 compact persona card (fractions of the post width): kicker, brand logo row, name; spacing from measured ink.
PERSONA_R2 = {'kicker': (0.040, 0.036), 'name': (0.055, 0.046), 'logo': (0.034, 0.052), 'pad': 0.010, 'gap': 0.007}


MARK_TOLERANCE = 1  # px per edge between the fixed slot and the composited mark's visible ink (alpha >= 128)


def _ink128(im):
    return im.getchannel('A').point(lambda a: 255 if a >= 128 else 0).getbbox()


def _fixed_mark(mark_im, target):
    """Scale and place the Belle House mark so its visible ink (alpha >= 128, as delivered receipts measure it)
    lands on `target` [x0, y0, x1, y1]. Deterministic: a few width-ratio refinements, then an exact offset."""
    from PIL import Image
    tw = target[2] - target[0]
    src = _ink128(mark_im)
    scale = tw / (src[2] - src[0])
    best = None
    for _ in range(4):
        size = (max(1, round(mark_im.width * scale)), max(1, round(mark_im.height * scale)))
        scaled = mark_im.resize(size, Image.Resampling.LANCZOS)
        ink = _ink128(scaled)
        err = abs((ink[2] - ink[0]) - tw) + abs((ink[3] - ink[1]) - (target[3] - target[1]))
        if best is None or err < best[0]:
            best = (err, scaled, ink)
        if ink[2] - ink[0] == tw:
            break
        scale *= tw / (ink[2] - ink[0])
    _, scaled, ink = best
    x, y = target[0] - ink[0], target[1] - ink[1]
    return scaled, (x, y), [x + ink[0], y + ink[1], x + ink[2], y + ink[3]]


def _union(boxes):
    return [min(b[0] for b in boxes), min(b[1] for b in boxes), max(b[2] for b in boxes), max(b[3] for b in boxes)]


def _overlap(a, b):
    return a[0] < b[2] and b[0] < a[2] and a[1] < b[3] and b[1] < a[3]


def render_adaptive(root, job_id, chain_descriptor, out_dir, panel_theme):
    """Deterministic 1080x1350 slide with adaptive B cards; same verified chain, crop, fonts and authentic logos."""
    from PIL import Image, ImageDraw, ImageOps
    import brand_logos
    import export_media
    req = sc.require
    root = Path(root)
    chain = json.loads(sc.pin(root, chain_descriptor, 'carousel chain').read_text())
    verified = sc.verify_chain(chain_descriptor, root=root, expected_master_sha256=chain['master']['sha256'])
    req(verified['job'] == job_id, 'chain belongs to another job')
    member, binding = verified['member'], verified['binding']
    req(member['kind'] in ('section', 'persona', 'cover'), 'adaptive B panels cover section, persona and cover slides')
    theme_pin, entry, revision = load(root, panel_theme, job_id, verified['binding_sha256'], member['id'])
    if revision in SQUARE_THEME_REVISIONS:
        return render_square(root, job_id, chain_descriptor, out_dir, verified, theme_pin, entry, revision)
    fixed = revision == PANEL_THEME_REVISION_R2
    req(entry['master_sha256'] == verified['master_sha256'], 'panel theme placements were read from another master')
    kind, (W, H) = member['kind'], sc.SIZE
    out_dir = Path(out_dir)
    output = out_dir / f"{member['index']:02d}-{member['slug']}-{sc.PROFILE}.png"
    receipt_path = out_dir / 'render-receipt.json'
    req(not output.exists() and not receipt_path.exists(), 'render output is written to a fresh path only')
    master = root / verified['master_path']
    with Image.open(master) as im:
        im.load()
        native = ImageOps.exif_transpose(im).size
    g = sc.crop_geometry(native)
    export_media.require_full_frame(g, native, 'image')
    canvas = export_media.image_crop_frame(master, g).convert('RGBA')
    req(canvas.size == sc.SIZE, 'carousel export must be exactly 1080x1350')
    defects = []
    trimmed = g['trimmed_pixels']
    if max(trimmed['left'] + trimmed['right'], trimmed['top'] + trimmed['bottom']) > 4:
        defects.append('source_not_4x5_centered_genuine_crop_primary_bounds_unmeasured')
    if g['upscaled']:
        defects.append('source_crop_upscaled_to_1080x1350')
    serif_path, serif_pin = _font_pin(root, SERIF)
    sans_path, sans_pin = _font_pin(root, SANS)
    draw = ImageDraw.Draw(canvas)
    cq = W / 100
    ink = _rgb(entry['ink']) + (255,)
    logo_variant = 'white' if entry['mood'] == 'dark' else 'black'
    items = sc.member_items(binding, member)
    lines = {x['role']: x for x in member['text_lines'] if x['role'] != 'item'}
    translations = entry.get('translations') or {}
    if fixed:
        check_translations(translations, lines, f"{job_id}/{member['id']}")

    def heading(role):
        """Visible heading: the recorded Vietnamese display text (r2), else the exact sheet quote."""
        return translations[role]['display'] if role in translations else lines[role]['text']

    def translated(role):
        return {'translation': {'language': 'vi', 'source': lines[role]['text'], 'display': translations[role]['display']}} \
            if role in translations else {}
    item_lines = [x for x in member['text_lines'] if x['role'] == 'item']
    mark = entry['belle_house']
    mvb = mark['visible_bounds']
    placed, brands, cards = [], [], []

    def record(line, shown, font, size, wrapped, bounds, overflow, extra=None):
        if overflow:
            defects.append(f"text_wider_than_card_at_floor:{line['role']}:{line['text']}")
        placed.append({'role': line['role'], 'text': line['text'], 'basis': line['basis'], 'display_text': shown,
                       **(extra or {}), 'lines': wrapped, 'bounds': _union(bounds) if bounds else None,
                       'font_size': round(size, 2), 'mobile_px_at_360': round(size * sc.MOBILE_WIDTH / W, 2)})

    def display_name(item, line):
        names = sc.brand_names(root, item['brand'])
        rest, prefix = sc.strip_brand_prefix(line['text'], names)
        if prefix is None and any(sc._norm(n) in sc._norm(line['text']) for n in names):
            defects.append('item_name_contains_brand_not_as_exact_prefix_retained:' + item['id'])
        subtitle = verified['identities'][item['id']]['subtitle']
        shown = rest if prefix else line['text']
        if subtitle and sc._norm(subtitle) in sc._norm(shown):
            subtitle = None
        return shown, prefix, subtitle

    def logo(brand, x0, y, w, h):
        receipt = brand_logos.paste(canvas, brand, (round(x0), round(y), round(w), round(h)), logo_variant, root,
                                    align='center')
        brands.append({k: receipt[k] for k in ('id', 'brand', 'sha256', 'path', 'variant', 'bounds')})
        return receipt['bounds']

    def bottom_limit():
        """Lowest y a lower card may reach: above a bottom-anchored mark, else the safe bottom edge."""
        if mark['anchor'].startswith('bottom'):
            return mvb[1] - round(1.2 * cq)
        return H - round(2.2 * cq)

    if kind == 'section':
        # Header: one line, centred at the top.
        title = lines['section']
        start, floor = TYPE['section']
        hf, hs, hl, hov = _lines_fit(draw, heading('section'), serif_path, start * W, floor * W, W - 2 * (6.4 + 4) * cq, 1)
        tw = max(draw.textlength(x, font=hf) for x in hl)
        pad_v, pad_h = round(3 * cq), round(6.4 * cq)
        hw = round(tw + 2 * pad_h)
        hx0 = round((W - hw) / 2)
        if fixed:  # r2: header sized by measured ink, so tall caps keep their clearance
            hy0 = round(2.4 * cq)
            hk, _ = _ink_block(draw, hl, hf)
            hh = round(pad_v * 2 + hk)
            cards.append(dict(draw_card(canvas, [hx0, hy0, hx0 + hw, hy0 + hh], entry), role='header'))
            hb = _draw_ink_block(draw, hl, hf, W / 2, hy0 + pad_v, ink)
        else:
            hy0 = round(3.6 * cq)
            hh = pad_v * 2 + _block_height(hf, len(hl))
            cards.append(dict(draw_card(canvas, [hx0, hy0, hx0 + hw, hy0 + hh], entry), role='header'))
            hb = _draw_lines(draw, hl, hf, W / 2, hy0 + pad_v, ink)
        record(title, heading('section'), hf, hs, hl, hb, hov, extra=translated('section'))
        # Three equal labels.
        gap, side = 2.2 * cq, 4 * cq
        col_w = (W - 2 * side - 2 * gap) / 3
        inner_w = col_w - 2 * 2.5 * cq
        start, floor = TYPE['name']
        fits = []
        for item, line in zip(items, item_lines):
            shown, prefix, subtitle = display_name(item, line)
            fits.append((item, line, shown, prefix, subtitle,
                         _lines_fit(draw, shown, serif_path, start * W, floor * W, inner_w, 2)))
        size = min(f[5][1] for f in fits)  # one shared name size per slide
        font = _font(serif_path, size, True)
        wrapped = [sc._wrap(draw, f[2], font, inner_w) or sc._force_wrap(draw, f[2], font, inner_w) for f in fits]
        n = max(len(x) for x in wrapped)
        sub_font = _font(sans_path, TYPE['subtitle'][0] * W, False)
        sub_h = max((_block_height(sub_font, 1) + round(0.6 * cq)) if f[4] else 0 for f in fits)
        logo_h = 5.6 * cq
        pad_t, pad_b = round(2.6 * cq), round(2.8 * cq)
        lh = round(pad_t + logo_h + 1.2 * cq + _block_height(font, n) + sub_h + pad_b)
        top = round(0.74 * H)
        if top + lh > bottom_limit():
            top = bottom_limit() - lh
            defects.append('label_row_raised_above_74pct_to_fit')
        for k, ((item, line, shown, prefix, subtitle, fit), wl) in enumerate(zip(fits, wrapped)):
            x0 = round(side + k * (col_w + gap))
            x1 = round(side + k * (col_w + gap) + col_w)
            cards.append(dict(draw_card(canvas, [x0, top, x1, top + lh], entry), role='label', item=item['id']))
            logo(item['brand'], x0 + (x1 - x0 - min(21 * cq, inner_w)) / 2, top + pad_t, min(21 * cq, inner_w), logo_h)
            y = top + pad_t + logo_h + 1.2 * cq
            over = any(draw.textlength(x, font=font) > inner_w + 0.5 for x in wl)
            b = _draw_lines(draw, wl, font, (x0 + x1) / 2, y, ink)
            record(line, shown, font, size, wl, b, over, extra={'brand_prefix_removed': prefix})
            if subtitle:
                y2 = y + _block_height(font, len(wl)) + round(0.6 * cq)
                sb = _draw_lines(draw, [subtitle], sub_font, (x0 + x1) / 2, y2, ink)
                record({'role': 'subtitle', 'text': subtitle, 'basis': {'kind': 'review_subtitle',
                        'review_sha256': item['identity']['review']['sha256']}}, subtitle, sub_font,
                       TYPE['subtitle'][0] * W, [subtitle], sb, False)
    elif kind == 'persona' and fixed:
        item, line = items[0], item_lines[0]
        shown, prefix, subtitle = display_name(item, line)
        x0, x1 = round(7 * cq), round(W - 7 * cq)
        inner_w = (x1 - x0) - 2 * 4 * cq
        P = PERSONA_R2
        kf, ks, kl, kov = _lines_fit(draw, heading('persona'), serif_path, P['kicker'][0] * W, P['kicker'][1] * W, inner_w, 1)
        nf, ns, nl, nov = _lines_fit(draw, shown, serif_path, P['name'][0] * W, P['name'][1] * W, inner_w, 2)
        sub_font = _font(sans_path, TYPE['subtitle'][0] * W, False)
        kh, _ = _ink_block(draw, kl, kf)
        nh, _ = _ink_block(draw, nl, nf)
        sh = (_ink_block(draw, [subtitle], sub_font)[0] + P['gap'] * W) if subtitle else 0
        pad, gap = P['pad'] * W + FRAME['trim_inset'] * W + FRAME['trim_width'] * W, P['gap'] * W
        bottom = bottom_limit()
        rest = 2 * pad + kh + gap + gap + nh + sh
        # Logo row: as tall as this slide's bottle clearance allows, between the floor and the cap of the range.
        room = bottom - (entry['product_box'][3] + CLEARANCE) - rest if entry['product_box'] else P['logo'][1] * W
        logo_h = max(P['logo'][0] * W, min(P['logo'][1] * W, room))
        ch = round(rest + logo_h)
        top = bottom - ch
        cards.append(dict(draw_card(canvas, [x0, top, x1, bottom], entry), role='persona'))
        cx = W / 2
        y = top + pad
        record(lines['persona'], heading('persona'), kf, ks, kl, _draw_ink_block(draw, kl, kf, cx, y, ink), kov,
               extra=translated('persona'))
        y += kh + gap
        logo(item['brand'], cx - min(36 * cq, inner_w) / 2, y, min(36 * cq, inner_w), logo_h)
        y += logo_h + gap
        record(line, shown, nf, ns, nl, _draw_ink_block(draw, nl, nf, cx, y, ink), nov,
               extra={'brand_prefix_removed': prefix})
        if subtitle:
            sb = _draw_ink_block(draw, [subtitle], sub_font, cx, y + nh + gap, ink)
            record({'role': 'subtitle', 'text': subtitle, 'basis': {'kind': 'review_subtitle',
                    'review_sha256': item['identity']['review']['sha256']}}, subtitle, sub_font,
                   TYPE['subtitle'][0] * W, [subtitle], sb, False)
    elif kind == 'persona':
        item, line = items[0], item_lines[0]
        shown, prefix, subtitle = display_name(item, line)
        x0, x1 = round(7 * cq), round(W - 7 * cq)
        inner_w = (x1 - x0) - 2 * 4 * cq
        kf, ks, kl, kov = _lines_fit(draw, lines['persona']['text'], serif_path, TYPE['persona'][0] * W,
                                     TYPE['persona'][1] * W, inner_w, 1)
        nf, ns, nl, nov = _lines_fit(draw, shown, serif_path, TYPE['persona_name'][0] * W, TYPE['persona_name'][1] * W,
                                     inner_w, 2)
        sub_font = _font(sans_path, TYPE['subtitle'][0] * W, False)
        logo_h = 6 * cq
        pad = round(2.0 * cq)
        sub_h = (_block_height(sub_font, 1) + round(0.6 * cq)) if subtitle else 0
        ch = round(pad + _block_height(kf, len(kl)) + .8 * cq + logo_h + .8 * cq + _block_height(nf, len(nl)) + sub_h + pad)
        bottom = bottom_limit()
        top = bottom - ch
        cards.append(dict(draw_card(canvas, [x0, top, x1, bottom], entry), role='persona'))
        cx = W / 2
        y = top + pad
        record(lines['persona'], lines['persona']['text'], kf, ks, kl, _draw_lines(draw, kl, kf, cx, y, ink), kov)
        y += _block_height(kf, len(kl)) + .8 * cq
        logo(item['brand'], cx - min(36 * cq, inner_w) / 2, y, min(36 * cq, inner_w), logo_h)
        y += logo_h + .8 * cq
        record(line, shown, nf, ns, nl, _draw_lines(draw, nl, nf, cx, y, ink), nov,
               extra={'brand_prefix_removed': prefix})
        if subtitle:
            y2 = y + _block_height(nf, len(nl)) + round(0.6 * cq)
            sb = _draw_lines(draw, [subtitle], sub_font, cx, y2, ink)
            record({'role': 'subtitle', 'text': subtitle, 'basis': {'kind': 'review_subtitle',
                    'review_sha256': item['identity']['review']['sha256']}}, subtitle, sub_font,
                   TYPE['subtitle'][0] * W, [subtitle], sb, False)
    else:  # cover
        title = lines['title']
        x0, x1 = round(7 * cq), round(W - 7 * cq)
        inner_w = (x1 - x0) - 2 * 4 * cq
        tf, ts, tl, tov = _lines_fit(draw, heading('title'), serif_path, TYPE['title'][0] * W, TYPE['title'][1] * W,
                                     inner_w, 3)
        pad = round(3.4 * cq)
        ch = round(2 * pad + _block_height(tf, len(tl), 1.08))
        bottom = round(H - 6 * cq) if not mark['anchor'].startswith('bottom') else bottom_limit()
        top = bottom - ch
        cards.append(dict(draw_card(canvas, [x0, top, x1, bottom], entry), role='cover'))
        record(title, heading('title'), tf, ts, tl, _draw_lines(draw, tl, tf, W / 2, top + pad, ink, 1.08), tov,
               extra=translated('title'))
    # Unframed Belle House mark: delivered anchor and visible-ink bounds, black or white as the theme states.
    mark_rel = BELLE_HOUSE[mark['ink']]
    with Image.open(root / mark_rel) as m:
        mark_im = m.convert('RGBA')
    ink_box = mark_im.getchannel('A').getbbox()
    vis_w, vis_h = mvb[2] - mvb[0], mvb[3] - mvb[1]
    if fixed:
        mark_scaled, (mx, my), mark_bounds = _fixed_mark(mark_im, mvb)
        if max(abs(a - b) for a, b in zip(mark_bounds, mvb)) > MARK_TOLERANCE:
            defects.append('belle_house_visible_bounds_differ_from_fixed_slot')
    else:
        scale = vis_w / (ink_box[2] - ink_box[0])
        size = (round(mark_im.width * scale), round(mark_im.height * scale))
        mark_scaled = mark_im.resize(size, Image.Resampling.LANCZOS)
        mx, my = round(mvb[0] - ink_box[0] * scale), round(mvb[1] - ink_box[1] * scale)
        actual_mark = mark_scaled.getchannel('A').point(lambda a: 255 if a >= 128 else 0).getbbox()  # as delivered receipts
        mark_bounds = [mx + actual_mark[0], my + actual_mark[1], mx + actual_mark[2], my + actual_mark[3]]
        if abs((mark_bounds[3] - mark_bounds[1]) - vis_h) > 3:
            defects.append('belle_house_visible_height_differs_from_theme')
    canvas.alpha_composite(mark_scaled, (mx, my))
    # Honest geometry checks (advisory; never a hold).
    card_boxes = [c['box'] for c in cards]
    for i, a in enumerate(card_boxes):
        if a[0] < 0 or a[1] < 0 or a[2] > W or a[3] > H:
            defects.append('panel_outside_canvas')
        if _overlap(a, mark_bounds):
            defects.append('panel_overlaps_belle_house_mark')
        for b in card_boxes[i + 1:]:
            if _overlap(a, b):
                defects.append('panels_overlap')
        pb = entry['product_box']
        if pb and _overlap([a[0], a[1] - CLEARANCE, a[2], a[3] + CLEARANCE], pb):
            defects.append('panel_within_clearance_of_declared_product_box:' + str(cards[i].get('role')))
    if entry['product_box'] and _overlap(mark_bounds, entry['product_box']):
        defects.append('belle_house_mark_overlaps_declared_product_box')
    for c in cards:
        ra = c['reading_area']
        inside = [p for p in placed if p['bounds']] + [{'bounds': b['bounds']} for b in brands]
        for p in inside:
            bb = p['bounds']
            if _overlap(bb, c['box']) and not (bb[0] >= ra[0] - .5 and bb[1] >= ra[1] - .5
                                               and bb[2] <= ra[2] + .5 and bb[3] <= ra[3] + .5):
                defects.append('text_or_logo_crosses_card_trim')
        for dbox in c['diamonds']:
            if any(_overlap(p['bounds'], dbox) for p in inside):
                defects.append('trim_diamond_under_text_or_logo')
    out_dir.mkdir(parents=True, exist_ok=True)
    canvas.convert('RGB').save(output, format='PNG')
    receipt = {'revision': sc.RENDER_REVISION, 'job': job_id, 'member_id': member['id'], 'member_index': member['index'],
               'binding_sha256': verified['binding_sha256'], 'chain': dict(chain_descriptor),
               'master_sha256': verified['master_sha256'], 'request': verified['request'], 'inputs': verified['inputs'],
               'native_size': list(native), 'geometry': g,
               'output': {'path': str(output.relative_to(root)), 'size': list(sc.SIZE)},
               'output_sha256': sha_file(output), 'ink': logo_variant, 'type_regions': card_boxes,
               'display_revision': DISPLAYS[revision],
               'panel_theme': {'revision': revision, **theme_pin, 'member': entry,
                               'contrast': {'text': contrast(entry['ink'], entry['card']),
                                            'brand_logo': contrast('#FFFFFF' if logo_variant == 'white' else '#000000',
                                                                   entry['card'])},
                               'cards': cards},
               'lines': placed, 'mobile_min_px_at_360': min(x['mobile_px_at_360'] for x in placed),
               'logos': {'brands': brands, 'belle_house': {'path': mark_rel, 'sha256': sha_file(root / mark_rel),
                                                            'placement': {'anchor': mark['anchor'], 'basis': mark['basis'],
                                                                          'visible_bounds': mark_bounds}}},
               'fonts': [serif_pin, sans_pin], 'quality_pass_claimed': False, 'known_defects': sorted(set(defects)),
               'visual_review_required': True}
    receipt_path.write_bytes(canonical(receipt))
    return {'path': str(receipt_path.relative_to(root)), 'sha256': sha_file(receipt_path)}


# ---------- r3: square slides ----------

# Square type and spacing, as fractions of the post width.
SQ = {'section': (0.056, 0.050), 'name': (0.042, 0.038), 'logo': 0.044, 'label_pad_t': 0.022, 'label_pad_b': 0.024,
      'name_gap': 0.010, 'kicker': (0.040, 0.036), 'pname': (0.052, 0.044), 'plogo': 0.042, 'ppad': 0.010,
      'pgap': 0.008, 'title': (0.062, 0.050), 'header_top': 0.024, 'header_pad_v': 0.030, 'header_pad_h': 0.064}
SQUARE_EDGE_MARGIN = 6  # px of photograph kept above the highest cap
# AGENTS r147 proposal: optional per-slide section label density for square-composed masters whose bottles sit low.
# compact: tighter card padding and logo row, product names at their 0.038 W floor (41.04 px, 13.68 px at 360).
# compact-split: compact, with a wider middle card whose name stays on one line; it alone ends above the fixed mark,
# and the outer cards (clear of the mark horizontally) align to its top and may run below it, never past the edge inset.
LABEL_DENSITIES = ('compact', 'compact-split')
SQ_DENSITY = {'compact': {'label_pad_t': 0.012, 'label_pad_b': 0.014, 'logo': 0.036, 'name_gap': 0.010},
              'compact-split': {'label_pad_t': 0.012, 'label_pad_b': 0.014, 'logo': 0.032, 'name_gap': 0.008}}
SQUARE_BOTTOM_INSET = 26  # px; no card runs closer to the bottom edge than the fixed mark does
MIN_DENSE_INNER = 160  # px of text width every dense label card keeps; narrower is refused, never squeezed


def square_geometry(native, offset_y):
    """Genuine full-width square crop at a chosen vertical offset, scaled uniformly to 1080x1080 (no padding)."""
    w, h = (int(v) for v in native)
    side = min(w, h)
    x = (w - side) // 2
    sc.require(0 <= offset_y <= h - side, 'square crop offset outside the source')
    return {'fit': 'crop', 'method': SQUARE_CROP_REVISION, 'source_size': [w, h],
            'crop_box_pixels': [x, offset_y, x + side, offset_y + side], 'native_content_size': [side, side],
            'scaled_content_size': list(SQUARE_SIZE), 'output_size': list(SQUARE_SIZE), 'offset': [0, 0],
            'scale': SQUARE_SIZE[0] / side, 'upscaled': SQUARE_SIZE[0] > side,
            'trimmed_pixels': {'left': x, 'top': offset_y, 'right': w - x - side, 'bottom': h - offset_y - side},
            'layout_review_required': False, 'primary_object_bounds': None,
            'primary_bounds_status': 'hand_read_item_boxes_attested_not_measured'}


def _to_canvas(box, g):
    x0, y0 = g['crop_box_pixels'][:2]
    k = g['scale']
    return [round((box[0] - x0) * k), round((box[1] - y0) * k), round((box[2] - x0) * k), round((box[3] - y0) * k)]


def square_layout(draw, kind, texts, serif_path, sans_path, W=1080, density=None, uniform=False, single_label=None):
    """Measured card geometry that depends only on text and fonts (not on the crop): used by the builder's solver
    and by render, so both agree. texts: {'heading': str, 'names': [str], 'subtitles': [str|None]}.
    density: None or one of LABEL_DENSITIES (section slides only). uniform: the r4 layout (UNIFORM_R4)."""
    if uniform:
        sc.require(density is None, 'r4 uniform cards take no label_density')
        if single_label is not None and kind == 'persona':  # r5: the shared product label on a single-item panel
            return _single_label_layout(draw, texts, serif_path, sans_path, W, single_label)
        return _uniform_layout(draw, kind, texts, serif_path, sans_path, W)
    sc.require(density is None or (density in LABEL_DENSITIES and kind == 'section'),
               'label_density is a section-slide option: ' + str(density))
    if density is not None:
        return _dense_section_layout(draw, texts, serif_path, sans_path, W, density)
    cq = W / 100
    bottom = FIXED_MARK_SQUARE['visible_bounds'][1] - round(1.2 * cq)
    out = {'bottom': bottom}
    if kind == 'section':
        hf, hs, hl, hov = _lines_fit(draw, texts['heading'], serif_path, SQ['section'][0] * W, SQ['section'][1] * W,
                                     W - 2 * (SQ['header_pad_h'] * W + 4 * cq), 1)
        hk, _ = _ink_block(draw, hl, hf)
        hw = round(max(draw.textlength(x, font=hf) for x in hl) + 2 * SQ['header_pad_h'] * W)
        hy0 = round(SQ['header_top'] * W)
        hh = round(2 * SQ['header_pad_v'] * W + hk)
        gap, side = 2.2 * cq, 4 * cq
        col_w = (W - 2 * side - 2 * gap) / 3
        inner_w = col_w - 2 * 2.5 * cq
        fits = [_lines_fit(draw, n, serif_path, SQ['name'][0] * W, SQ['name'][1] * W, inner_w, 2) for n in texts['names']]
        size = min(f[1] for f in fits)
        font = _font(serif_path, size, True)
        wrapped = [sc._wrap(draw, n, font, inner_w) or sc._force_wrap(draw, n, font, inner_w) for n in texts['names']]
        nh = max(_ink_block(draw, w_, font)[0] for w_ in wrapped)
        sub_font = _font(sans_path, TYPE['subtitle'][0] * W, False)
        sh = max(((_ink_block(draw, [t], sub_font)[0] + SQ['name_gap'] * W) if t else 0) for t in texts['subtitles'])
        trim = (FRAME['trim_inset'] + FRAME['trim_width']) * W
        lh = round(SQ['label_pad_t'] * W + trim + SQ['logo'] * W + SQ['name_gap'] * W + nh + sh + SQ['label_pad_b'] * W + trim)
        top = bottom - lh
        cards = [[round(side + k * (col_w + gap)), top, round(side + k * (col_w + gap) + col_w), top + lh] for k in range(3)]
        out.update({'header': {'font': hf, 'size': hs, 'lines': hl, 'overflow': hov, 'width': hw, 'height': hh, 'top': hy0},
                    'labels': {'font': font, 'size': size, 'wrapped': wrapped, 'height': lh, 'top': top,
                               'col_w': col_w, 'gap': gap, 'side': side, 'inner_w': inner_w, 'name_h': nh,
                               'sub_font': sub_font, 'trim': trim, 'cards': cards, 'inner_ws': [inner_w] * 3, 'name_hs': [nh] * 3,
                               'pad_t': SQ['label_pad_t'] * W, 'logo_h': SQ['logo'] * W, 'name_gap': SQ['name_gap'] * W}})
    elif kind == 'persona':
        x0, x1 = round(7 * cq), round(W - 7 * cq)
        inner_w = (x1 - x0) - 2 * 4 * cq
        kf, ks, kl, kov = _lines_fit(draw, texts['heading'], serif_path, SQ['kicker'][0] * W, SQ['kicker'][1] * W, inner_w, 1)
        logo_w_max = 0.30 * W
        nf, ns, nl, nov = _lines_fit(draw, texts['names'][0], serif_path, SQ['pname'][0] * W, SQ['pname'][1] * W,
                                     inner_w - logo_w_max - 2 * cq, 1)
        kh, _ = _ink_block(draw, kl, kf)
        nh, _ = _ink_block(draw, nl, nf)
        trim = (FRAME['trim_inset'] + FRAME['trim_width']) * W
        row2 = max(SQ['plogo'] * W, nh)
        sub = texts['subtitles'][0] if texts.get('subtitles') else None
        sub_font = _font(sans_path, TYPE['subtitle'][0] * W, False)
        sub_h = (_ink_block(draw, [sub], sub_font)[0] + SQ['pgap'] * W) if sub else 0  # a review subtitle is never dropped
        ph = round(2 * (SQ['ppad'] * W + trim) + kh + SQ['pgap'] * W + row2 + sub_h)
        out.update({'card': {'x0': x0, 'x1': x1, 'inner_w': inner_w, 'height': ph, 'top': bottom - ph, 'row2': row2,
                             'trim': trim, 'logo_w_max': logo_w_max, 'sub_font': sub_font, 'sub_h': sub_h},
                    'kicker': {'font': kf, 'size': ks, 'lines': kl, 'overflow': kov, 'height': kh},
                    'name': {'font': nf, 'size': ns, 'lines': nl, 'overflow': nov, 'height': nh}})
    else:
        x0, x1 = round(7 * cq), round(W - 7 * cq)
        inner_w = (x1 - x0) - 2 * 4 * cq
        tf, ts, tl, tov = _lines_fit(draw, texts['heading'], serif_path, SQ['title'][0] * W, SQ['title'][1] * W, inner_w, 3)
        pad = round(3.4 * cq)
        ch = round(2 * pad + _ink_block(draw, tl, tf, 1.08)[0])
        out.update({'card': {'x0': x0, 'x1': x1, 'height': ch, 'top': bottom - ch, 'pad': pad},
                    'title': {'font': tf, 'size': ts, 'lines': tl, 'overflow': tov}})
    return out


def _dense_section_layout(draw, texts, serif_path, sans_path, W, density):
    """Section label row for label_density compact / compact-split (see LABEL_DENSITIES); header as standard."""
    cq = W / 100
    q = {**SQ, **SQ_DENSITY[density]}
    bottom = FIXED_MARK_SQUARE['visible_bounds'][1] - round(1.2 * cq)
    out = square_layout(draw, 'section', texts, serif_path, sans_path, W)  # header and standard columns
    lb = out['labels']
    floor = SQ['name'][1] * W
    font = _font(serif_path, floor, True)  # names at their floor; never smaller
    trim, gap, side, pad = lb['trim'], lb['gap'], lb['side'], 2 * 2.5 * cq
    if density == 'compact':
        widths = [lb['col_w']] * 3
    else:
        mid = max(lb['col_w'], math.ceil(draw.textlength(texts['names'][1], font=font)) + pad + 2)
        outer = (W - 2 * side - 2 * gap - mid) / 2
        widths = [outer, mid, outer]
    inner_ws = [w_ - pad for w_ in widths]
    sc.require(all(iw >= MIN_DENSE_INNER for iw in inner_ws),
               'label_density %s leaves a card narrower than %d px of text; refused, never squeezed' % (density, MIN_DENSE_INNER))
    wrapped = [sc._wrap(draw, n, font, iw) or sc._force_wrap(draw, n, font, iw) for n, iw in zip(texts['names'], inner_ws)]
    sub_font = lb['sub_font']
    sh = max(((_ink_block(draw, [t], sub_font)[0] + q['name_gap'] * W) if t else 0) for t in texts['subtitles'])

    def height(names):
        nh_ = max(_ink_block(draw, w_, font)[0] for w_ in names)
        return nh_, round(q['label_pad_t'] * W + trim + q['logo'] * W + q['name_gap'] * W + nh_ + sh + q['label_pad_b'] * W + trim)
    xs, x = [], side
    for w_ in widths:
        xs.append((round(x), round(x + w_)))
        x += w_ + gap
    if density == 'compact':
        nh, lh = height(wrapped)
        top = bottom - lh
        cards = [[x0, top, x1, top + lh] for x0, x1 in xs]
        name_hs = [nh] * 3
    else:
        sc.require(len(wrapped[1]) == 1, 'compact-split keeps the middle name on one line: ' + texts['names'][1])
        mid_nh, mid_h = height([wrapped[1]])
        nh, lh = height([wrapped[0], wrapped[2]])
        name_hs = [nh, mid_nh, nh]
        top = bottom - mid_h
        cards = [[xs[0][0], top, xs[0][1], top + lh], [xs[1][0], top, xs[1][1], bottom], [xs[2][0], top, xs[2][1], top + lh]]
    out['labels'] = {**lb, 'font': font, 'size': floor, 'wrapped': wrapped, 'height': lh, 'top': top, 'name_h': nh,
                     'cards': cards, 'inner_ws': inner_ws, 'name_hs': name_hs, 'inner_w': min(inner_ws), 'pad_t': q['label_pad_t'] * W,
                     'logo_h': q['logo'] * W, 'name_gap': q['name_gap'] * W, 'density': density}
    return out


def balanced_wrap(draw, text, font, width):
    """One line when it fits; else a two-line split at a space with both lines within width, preferring a break before
    '&' (as the bottles print it, e.g. 'Nectarine Blossom / & Honey'), then the narrowest longer line; else the
    ordinary wrap (which may need more lines and is then reported)."""
    if draw.textlength(text, font=font) <= width:
        return [text]
    words = text.split(' ')
    splits = [(' '.join(words[:i]), ' '.join(words[i:])) for i in range(1, len(words))]
    fits = [s_ for s_ in splits if all(draw.textlength(x, font=font) <= width for x in s_)]
    if fits:
        return list(min(fits, key=lambda s_: (not s_[1].startswith('&'), max(draw.textlength(x, font=font) for x in s_),
                                              -draw.textlength(s_[0], font=font))))
    return sc._wrap(draw, text, font, width) or sc._force_wrap(draw, text, font, width)


def _uniform_layout(draw, kind, texts, serif_path, sans_path, W):
    """r4: fixed header box and identical fixed product cards on every section slide; persona and cover keep the r3
    design and end mark_gap above the r4 mark."""
    u = UNIFORM_R4
    bottom = FIXED_MARK_SQUARE_R4['visible_bounds'][1] - u['mark_gap']
    if kind != 'section':
        out = square_layout(draw, kind, texts, serif_path, sans_path, W)
        shift = bottom - out['bottom']
        out['card'] = {**out['card'], 'top': out['card']['top'] + shift}
        out['bottom'] = bottom
        return out
    cq = W / 100
    hf, hs, hl, hov = _lines_fit(draw, texts['heading'], serif_path, SQ['section'][0] * W, SQ['section'][1] * W,
                                 W - 2 * (SQ['header_pad_h'] * W + 4 * cq), 1)
    hk, _ = _ink_block(draw, hl, hf)
    hw = round(max(draw.textlength(x, font=hf) for x in hl) + 2 * SQ['header_pad_h'] * W)
    font = _font(serif_path, u['name_px'], True)
    inner = u['card_w'] - 2 * u['inner_pad']
    wrapped = [balanced_wrap(draw, n, font, inner) for n in texts['names']]
    trim = (FRAME['trim_inset'] + FRAME['trim_width']) * W
    name_area = u['card_h'] - 2 * trim - u['pad_t'] - u['brand_h'] - u['name_gap'] - u['pad_b']
    sub_font = _font(sans_path, TYPE['subtitle'][0] * W, False)
    name_inks = [_ink_block(draw, w_, font)[0] for w_ in wrapped]
    # a reviewed subtitle shares the fixed name area (never grows the card); a block that does not fit is reported
    name_hs = [ink + ((_ink_block(draw, [sub], sub_font)[0] + u['name_gap']) if sub else 0)
               for ink, sub in zip(name_inks, texts['subtitles'])]
    side = (W - 3 * u['card_w'] - 2 * u['gap']) / 2
    top = bottom - u['card_h']
    cards = [[round(side + k * (u['card_w'] + u['gap'])), top, round(side + k * (u['card_w'] + u['gap'])) + u['card_w'], bottom]
             for k in range(3)]
    return {'bottom': bottom,
            'header': {'font': hf, 'size': hs, 'lines': hl, 'overflow': hov or hk > u['header_h'] - 2 * trim - 2,
                       'width': hw, 'height': u['header_h'], 'top': u['header_top'],
                       'text_top': u['header_top'] + (u['header_h'] - hk) / 2},
            'labels': {'font': font, 'size': u['name_px'], 'wrapped': wrapped, 'height': u['card_h'], 'top': top,
                       'col_w': u['card_w'], 'gap': u['gap'], 'side': side, 'inner_w': inner, 'name_h': max(name_inks),
                       'name_inks': name_inks, 'sub_font': sub_font, 'trim': trim, 'cards': cards,
                       'inner_ws': [inner] * 3, 'name_hs': name_hs, 'pad_t': u['pad_t'], 'logo_h': u['brand_h'],
                       'name_gap': u['name_gap'], 'name_area': name_area, 'uniform': True}}


SINGLE_ITEM_KIND = 'single_item_carousel'  # catalogue kind: a cover (no item) and slides of exactly one item each


def single_item_carousel(binding):
    """True for a single-item-per-page carousel: one cover with no item and one or more persona slides of exactly one
    item each. Three-item section carousels and exact-view (handbag) carousels are not; ordinary unlabelled photo
    families are not carousels at all."""
    if not isinstance(binding, dict) or 'view_profile' in binding:
        return False
    members = binding.get('members')
    if not isinstance(members, list) or not members or not all(isinstance(m, dict) for m in members):
        return False
    if not all(isinstance(m.get('item_ids') or [], list) for m in members):
        return False
    kinds = [m.get('kind') for m in members]
    covers = [m for m in members if m.get('kind') == 'cover']
    personas = [m for m in members if m.get('kind') == 'persona']
    return bool(set(kinds) <= {'cover', 'persona'} and len(covers) <= 1 and personas
                and all(not m.get('item_ids') for m in covers) and all(len(m.get('item_ids') or []) == 1 for m in personas))


def default_single_item_theme(binding, root=None):
    """The catalogued default for a NEW single-item-per-page carousel theme: the layout the catalogue names as the
    single_item_carousel default and the panel theme revision it records. Read by new preparation (a theme builder);
    historical renders and receipts never consult it."""
    import theme_layouts
    sc.require(single_item_carousel(binding), 'not a single-item-per-page carousel (cover plus one-item slides only)')
    kw = {'root': root} if root is not None else {}
    layout_id = theme_layouts.default_for(SINGLE_ITEM_KIND, **kw)
    layout = theme_layouts.require_usable(layout_id, SINGLE_ITEM_KIND, **kw)
    revision = layout.get('panel_theme_revision')
    sc.require(revision == PANEL_THEME_REVISION_R5 and (layout.get('format') or {}).get('profile') == SQUARE_PROFILE,
               'the single-item default must record the r5 panel theme and the carousel-1x1 format')
    return {'layout': layout_id, 'revision': revision, 'display_revision': DISPLAYS[revision],
            'mark': dict(MARK_SLOTS[revision]), 'label': dict(LABEL_R5)}


def label_name_area(lines, W=1080):
    """Height of the shared label's name area: one line (46 px) or two (r4's card name area, ~85 px)."""
    if lines == 2:
        u = UNIFORM_R4
        return u['card_h'] - 2 * (FRAME['trim_inset'] + FRAME['trim_width']) * W - u['pad_t'] - u['brand_h'] - u['name_gap'] - u['pad_b']
    return LABEL_R5['name_area'][1]


def _single_label_layout(draw, texts, serif_path, sans_path, W, name_lines):
    """r5 single-item panel: the shared product label (optional heading row, brand above name) centred above the r4
    mark, one width for every panel of the series and one height from the series' name lines."""
    L = LABEL_R5
    cq = W / 100
    bottom = FIXED_MARK_SQUARE_R4['visible_bounds'][1] - UNIFORM_R4['mark_gap']
    trim = (FRAME['trim_inset'] + FRAME['trim_width']) * W
    x0 = round((W - L['panel_w']) / 2)
    x1 = x0 + L['panel_w']
    inner = L['panel_w'] - 2 * UNIFORM_R4['inner_pad']
    heading = None
    if texts.get('heading'):
        kf, ks, kl, kov = _lines_fit(draw, texts['heading'], serif_path, SQ['kicker'][0] * W, SQ['kicker'][1] * W, inner, 1)
        heading = {'font': kf, 'size': ks, 'lines': kl, 'overflow': kov, 'ink': _ink_block(draw, kl, kf)[0],
                   'row_h': L['heading_h'], 'gap': L['heading_gap']}
    font = _font(serif_path, L['name_px'], True)
    wrapped = [balanced_wrap(draw, texts['names'][0], font, inner)]
    sub_font = _font(sans_path, TYPE['subtitle'][0] * W, False)
    ink_ = _ink_block(draw, wrapped[0], font)[0]
    sub = texts['subtitles'][0] if texts.get('subtitles') else None
    name_h = ink_ + ((_ink_block(draw, [sub], sub_font)[0] + L['name_gap']) if sub else 0)
    area = label_name_area(name_lines, W)
    h = round(2 * trim + L['pad_t'] + ((L['heading_h'] + L['heading_gap']) if heading else 0) + L['brand_h']
              + L['name_gap'] + area + L['pad_b'])
    top = bottom - h
    return {'bottom': bottom, 'card': {'x0': x0, 'x1': x1, 'top': top, 'height': h, 'trim': trim, 'inner_w': inner},
            'heading': heading,
            'labels': {'font': font, 'size': L['name_px'], 'wrapped': wrapped, 'height': h, 'top': top, 'name_h': ink_,
                       'name_inks': [ink_], 'name_hs': [name_h], 'sub_font': sub_font, 'trim': trim,
                       'cards': [[x0, top, x1, bottom]], 'inner_ws': [inner], 'pad_t': L['pad_t'], 'logo_h': L['brand_h'],
                       'name_gap': L['name_gap'], 'name_area': area, 'uniform': True, 'single_label': name_lines}}


def _draw_product_label(draw, logo, record, defects, ink, lb, k_, box, iw, item, line, shown, prefix, sub, wl, cq, W,
                        heading=None):
    """THE product label component (r4 sections, r5 sections and single-item panels): optional heading row, the authentic
    brand logo centred above the name, the name block centred in its name area, an optional reviewed subtitle."""
    x0, top, x1, _ = box
    y = top + lb['pad_t'] + lb['trim']
    if heading is not None:
        if heading['ink'] > heading['row_h'] + 0.5:
            defects.append('heading_exceeds_label_heading_row')
        heading['record'](_draw_ink_block(draw, heading['lines'], heading['font'], (x0 + x1) / 2,
                                          y + max(0, (heading['row_h'] - heading['ink']) / 2), ink))
        y += heading['row_h'] + heading['gap']
    lw = min(21 * cq, iw)
    logo(item['brand'], x0 + (x1 - x0 - lw) / 2, y, lw, lb['logo_h'])
    y += lb['logo_h'] + lb['name_gap']
    if lb.get('uniform'):  # r4: the name block is centred in the fixed name area, which never grows
        if lb['name_hs'][k_] > lb['name_area'] + 0.5:
            defects.append('name_exceeds_uniform_name_area:' + line['text'])
        y += max(0, (lb['name_area'] - lb['name_hs'][k_]) / 2)
    over = any(draw.textlength(x, font=lb['font']) > iw + 0.5 for x in wl)
    if (lb.get('density') or lb.get('uniform')) and len(wl) > 2:  # dense rows keep names to two lines; more is reported, never hidden
        defects.append('name_wraps_past_two_lines_in_dense_row:' + line['text'])
    b = _draw_ink_block(draw, wl, lb['font'], (x0 + x1) / 2, y, ink)
    record(line, shown, lb['font'], lb['size'], wl, b, over, extra={'brand_prefix_removed': prefix})
    if sub:
        sub_y = y + (lb['name_inks'][k_] if lb.get('uniform') else lb['name_hs'][k_]) + lb['name_gap']
        sb = _draw_ink_block(draw, [sub], lb['sub_font'], (x0 + x1) / 2, sub_y, ink)
        record({'role': 'subtitle', 'text': sub, 'basis': {'kind': 'review_subtitle',
                'review_sha256': item['identity']['review']['sha256']}}, sub, lb['sub_font'],
               TYPE['subtitle'][0] * W, [sub], sb, False)


def _header_span(anchor, width, W=1080):
    side = round(4 * W / 100)
    if anchor == 'left':
        return side, side + width
    if anchor == 'right':
        return W - side - width, W - side
    x0 = round((W - width) / 2)
    return x0, x0 + width


def solve_square(kind, layout, item_boxes, native, anchors=None):
    """Feasible vertical crop offsets (master px) for each header anchor, from per-item boxes.

    Constraints (canvas px, scale k): every cap stays >= SQUARE_EDGE_MARGIN inside the top edge; any item whose
    columns meet the header keeps CLEARANCE below it; every base keeps CLEARANCE above the lower cards. Returns
    {'feasible': bool, 'offset_y', 'header_anchor', 'slack', 'candidates': [...]} without moving anything else."""
    w, h = native
    side = min(w, h)
    k = SQUARE_SIZE[0] / side
    x0c = (w - side) // 2
    lo_bound, hi_bound = 0, h - side
    # Every declared item lies inside the master, and inside the square's columns (the crop only moves vertically).
    contained = all(0 <= b[0] < b[2] <= w and 0 <= b[1] < b[3] <= h and x0c <= b[0] and b[2] <= x0c + side
                    for b in item_boxes)
    lower_top = layout['labels']['top'] if kind == 'section' else layout['card']['top']
    anchors = (anchors or HEADER_ANCHORS) if kind == 'section' else (None,)
    cands = []
    for anchor in anchors:
        lo, hi = lo_bound, hi_bound
        for b in item_boxes:
            cx0, cx1 = (b[0] - x0c) * k, (b[2] - x0c) * k
            hi = min(hi, b[1] - SQUARE_EDGE_MARGIN / k)
            if anchor is not None:
                hx0, hx1 = _header_span(anchor, layout['header']['width'])
                if cx0 < hx1 + CLEARANCE and hx0 - CLEARANCE < cx1:
                    hdr_bottom = layout['header']['top'] + layout['header']['height']
                    hi = min(hi, b[1] - (hdr_bottom + CLEARANCE) / k)
            lo = max(lo, b[3] - (lower_top - CLEARANCE) / k)
        cands.append({'header_anchor': anchor, 'lo': lo, 'hi': hi, 'slack': hi - lo})
    order = {a: i for i, a in enumerate(HEADER_ANCHORS + (None,))}
    for c in cands:  # an offset is a whole master pixel: the interval must hold one
        c['lo_int'], c['hi_int'] = math.ceil(c['lo'] - 1e-9), math.floor(c['hi'] + 1e-9)
    best = max(cands, key=lambda c: (c['hi_int'] >= c['lo_int'], c['slack'], -order[c['header_anchor']]))
    if not item_boxes:  # cover: centred crop
        return {'feasible': True, 'offset_y': hi_bound // 2, 'header_anchor': None, 'slack': None, 'candidates': cands}
    feasible = contained and best['hi_int'] >= best['lo_int']
    off = (best['lo_int'] + best['hi_int']) // 2 if feasible else round(min(max((best['lo'] + best['hi']) / 2, lo_bound), hi_bound))
    return {'feasible': feasible, 'offset_y': int(off), 'header_anchor': best['header_anchor'],
            'slack': round(best['slack'], 1), 'items_contained': contained,
            'candidates': [{**c, 'lo': round(c['lo'], 1), 'hi': round(c['hi'], 1), 'slack': round(c['slack'], 1)} for c in cands]}


def square_texts(root, verified, member, entry):
    items = sc.member_items(verified['binding'], member)
    item_lines = [x for x in member['text_lines'] if x['role'] == 'item']
    heading_role = {'section': 'section', 'persona': 'persona', 'cover': 'title'}[member['kind']]
    names, subs, prefixes = [], [], []
    for item, line in zip(items, item_lines):
        bn = sc.brand_names(root, item['brand'])
        rest, prefix = sc.strip_brand_prefix(line['text'], bn)
        shown = rest if prefix else line['text']
        sub = verified['identities'][item['id']]['subtitle']
        names.append(shown)
        subs.append(None if (not sub or sc._norm(sub) in sc._norm(shown)) else sub)
        prefixes.append(prefix)
    return {'heading': entry['translations'][heading_role]['display'], 'names': names, 'subtitles': subs,
            'prefixes': prefixes, 'items': items, 'item_lines': item_lines, 'heading_role': heading_role}


def render_square(root, job_id, chain_descriptor, out_dir, verified, theme_pin, entry, revision=PANEL_THEME_REVISION_R3):
    """r3/r4: deterministic 1080x1080 slide; same verified chain, fonts and authentic logos as the portrait routes."""
    from PIL import Image, ImageDraw, ImageOps
    import brand_logos
    import export_media
    req = sc.require
    member, binding = verified['member'], verified['binding']
    req(entry['master_sha256'] == verified['master_sha256'], 'panel theme placements were read from another master')
    lines = {x['role']: x for x in member['text_lines'] if x['role'] != 'item'}
    check_translations(entry['translations'], lines, f"{job_id}/{member['id']}")
    items = sc.member_items(binding, member)
    req(len(entry['item_boxes']) == len(items), 'square theme needs exactly one item box per depicted item')
    W, H = SQUARE_SIZE
    out_dir = Path(out_dir)
    output = out_dir / f"{member['index']:02d}-{member['slug']}-{SQUARE_PROFILE}.png"
    receipt_path = out_dir / 'render-receipt.json'
    req(not output.exists() and not receipt_path.exists(), 'render output is written to a fresh path only')
    master = root / verified['master_path']
    with Image.open(master) as im:
        im.load()
        native = ImageOps.exif_transpose(im).size
    g = square_geometry(native, entry['crop_offset_y'])
    export_media.require_full_frame(g, native, 'image')
    canvas = export_media.image_crop_frame(master, g).convert('RGBA')
    req(canvas.size == SQUARE_SIZE, 'square carousel export must be exactly 1080x1080')
    defects = []
    if g['upscaled']:
        defects.append('source_crop_upscaled_to_1080x1080')
    serif_path, serif_pin = _font_pin(root, SERIF)
    sans_path, sans_pin = _font_pin(root, SANS)
    draw = ImageDraw.Draw(canvas)
    cq = W / 100
    ink = _rgb(entry['ink']) + (255,)
    logo_variant = 'white' if entry['mood'] == 'dark' else 'black'
    t = square_texts(root, verified, member, entry)
    uniform = revision in UNIFORM_THEME_REVISIONS
    sc.require(revision in SQUARE_THEME_REVISIONS, 'square render needs a square panel theme revision')
    single = None
    if revision == PANEL_THEME_REVISION_R5:
        sc.require(('label_name_lines' in entry) == (member['kind'] == 'persona'),
                   'r5: label_name_lines is set on single-item (persona) panels only')
        single = entry.get('label_name_lines')
    layout = square_layout(draw, member['kind'], t, serif_path, sans_path, density=entry.get('label_density'), uniform=uniform,
                           single_label=single)
    solved = solve_square(member['kind'], layout, entry['item_boxes'], native, anchors=('center',) if uniform else None)
    if not solved['feasible']:
        defects.append('square_layout_infeasible_without_covering_a_product')
    if member['kind'] == 'section' and entry['header_anchor'] != solved['header_anchor']:
        defects.append('square_header_anchor_differs_from_solver:' + str(solved['header_anchor']))
    if entry['item_boxes']:  # the pinned offset must itself be a feasible whole pixel for the pinned header anchor
        mine = [c for c in solved['candidates'] if c['header_anchor'] == (entry['header_anchor'] if member['kind'] == 'section' else None)]
        if not (mine and mine[0]['lo_int'] <= entry['crop_offset_y'] <= mine[0]['hi_int'] and solved['items_contained']):
            defects.append('square_crop_offset_outside_feasible_interval')
    placed, brands, cards = [], [], []

    def record(line, shown, font, size, wrapped, bounds, overflow, extra=None):
        if overflow:
            defects.append(f"text_wider_than_card_at_floor:{line['role']}:{line['text']}")
        placed.append({'role': line['role'], 'text': line['text'], 'basis': line['basis'], 'display_text': shown,
                       **(extra or {}), 'lines': wrapped, 'bounds': _union(bounds) if bounds else None,
                       'font_size': round(size, 2), 'mobile_px_at_360': round(size * sc.MOBILE_WIDTH / W, 2)})

    def translated(role):
        return {'translation': {'language': 'vi', 'source': lines[role]['text'], 'display': entry['translations'][role]['display']}}

    def logo(brand, x0, y, w, h, align='center'):
        receipt = brand_logos.paste(canvas, brand, (round(x0), round(y), round(w), round(h)), logo_variant, root, align=align)
        brands.append({k: receipt[k] for k in ('id', 'brand', 'sha256', 'path', 'variant', 'bounds')})
        return receipt['bounds']

    role = t['heading_role']
    if member['kind'] == 'section':
        hd, lb = layout['header'], layout['labels']
        hx0, hx1 = _header_span(entry['header_anchor'] or 'center', hd['width'])
        cards.append(dict(draw_card(canvas, [hx0, hd['top'], hx1, hd['top'] + hd['height']], entry), role='header'))
        hb = _draw_ink_block(draw, hd['lines'], hd['font'], (hx0 + hx1) / 2, hd.get('text_top', hd['top'] + SQ['header_pad_v'] * W), ink)
        record(lines['section'], t['heading'], hd['font'], hd['size'], hd['lines'], hb, hd['overflow'], extra=translated(role))
        for k_, (item, line, shown, prefix, sub, wl) in enumerate(zip(t['items'], t['item_lines'], t['names'], t['prefixes'],
                                                                     t['subtitles'], lb['wrapped'])):
            x0, top, x1, bottom_ = lb['cards'][k_]
            iw = lb['inner_ws'][k_]
            cards.append(dict(draw_card(canvas, [x0, top, x1, bottom_], entry), role='label', item=item['id']))
            _draw_product_label(draw, logo, record, defects, ink, lb, k_, lb['cards'][k_], iw, item, line, shown, prefix,
                                sub, wl, cq, W)
    elif member['kind'] == 'persona' and (layout.get('labels') or {}).get('single_label'):
        # r5: the single-item panel is the shared product label with the persona line as its optional heading row
        cd, lb = layout['card'], layout['labels']
        item, line = t['items'][0], t['item_lines'][0]
        cards.append(dict(draw_card(canvas, lb['cards'][0], entry), role='persona'))
        heading = None
        if layout['heading'] is not None:
            hd = layout['heading']
            heading = {**hd, 'record': lambda b: record(lines['persona'], t['heading'], hd['font'], hd['size'], hd['lines'], b,
                                                        hd['overflow'], extra=translated(role))}
        _draw_product_label(draw, logo, record, defects, ink, lb, 0, lb['cards'][0], lb['inner_ws'][0], item, line,
                            t['names'][0], t['prefixes'][0], t['subtitles'][0], lb['wrapped'][0], cq, W, heading=heading)
    elif member['kind'] == 'persona':
        cd, kk, nn = layout['card'], layout['kicker'], layout['name']
        item, line = t['items'][0], t['item_lines'][0]
        top = cd['top']
        cards.append(dict(draw_card(canvas, [cd['x0'], top, cd['x1'], layout['bottom']], entry), role='persona'))
        y = top + SQ['ppad'] * W + cd['trim']
        record(lines['persona'], t['heading'], kk['font'], kk['size'], kk['lines'],
               _draw_ink_block(draw, kk['lines'], kk['font'], W / 2, y, ink), kk['overflow'], extra=translated(role))
        y += kk['height'] + SQ['pgap'] * W
        # Row 2: authentic brand logo beside the name, centred as one group.
        name_w = max(draw.textlength(x, font=nn['font']) for x in nn['lines'])
        probe = brand_logos.resolve(item['brand'], root)
        with Image.open(root / probe['variants'][logo_variant]['path']) as lim:
            aspect = lim.width / lim.height
        lh = SQ['plogo'] * W
        lw = min(cd['logo_w_max'], lh * aspect)
        gapx = 2.2 * cq
        gx0 = W / 2 - (lw + gapx + name_w) / 2
        lb_ = logo(item['brand'], gx0, y + (cd['row2'] - lh) / 2, lw, lh)
        ny = y + (cd['row2'] - nn['height']) / 2
        nb = _draw_ink_block(draw, nn['lines'], nn['font'], gx0 + lw + gapx + name_w / 2, ny, ink)
        record(line, t['names'][0], nn['font'], nn['size'], nn['lines'], nb, nn['overflow'],
               extra={'brand_prefix_removed': t['prefixes'][0]})
        del lb_
        sub = t['subtitles'][0]
        if sub:
            sy = y + cd['row2'] + SQ['pgap'] * W
            over = draw.textlength(sub, font=cd['sub_font']) > cd['inner_w'] + 0.5
            sb = _draw_ink_block(draw, [sub], cd['sub_font'], W / 2, sy, ink)
            record({'role': 'subtitle', 'text': sub, 'basis': {'kind': 'review_subtitle',
                    'review_sha256': item['identity']['review']['sha256']}}, sub, cd['sub_font'],
                   TYPE['subtitle'][0] * W, [sub], sb, over)
    else:
        cd, tt = layout['card'], layout['title']
        top = cd['top']
        cards.append(dict(draw_card(canvas, [cd['x0'], top, cd['x1'], layout['bottom']], entry), role='cover'))
        record(lines['title'], t['heading'], tt['font'], tt['size'], tt['lines'],
               _draw_ink_block(draw, tt['lines'], tt['font'], W / 2, top + cd['pad'], ink, 1.08), tt['overflow'],
               extra=translated(role))
    # Fixed bottom-centre mark (never moved).
    mvb = entry['belle_house']['visible_bounds']
    mark_rel = BELLE_HOUSE[entry['belle_house']['ink']]
    with Image.open(root / mark_rel) as m:
        mark_im = m.convert('RGBA')
    mark_scaled, (mx, my), mark_bounds = _fixed_mark(mark_im, mvb)
    if max(abs(a - b) for a, b in zip(mark_bounds, mvb)) > MARK_TOLERANCE:
        defects.append('belle_house_visible_bounds_differ_from_fixed_slot')
    canvas.alpha_composite(mark_scaled, (mx, my))
    # Honest geometry checks against every item's own box (advisory; never a hold).
    item_canvas = [_to_canvas(b, g) for b in entry['item_boxes']]
    card_boxes = [c['box'] for c in cards]
    for i, a in enumerate(card_boxes):
        if a[0] < 0 or a[1] < 0 or a[2] > W or a[3] > H:
            defects.append('panel_outside_canvas')
        elif a[3] > H - SQUARE_BOTTOM_INSET:
            defects.append('panel_below_bottom_inset')
        if _overlap(a, mark_bounds):
            defects.append('panel_overlaps_belle_house_mark')
        for b in card_boxes[i + 1:]:
            if _overlap(a, b):
                defects.append('panels_overlap')
        for ib in item_canvas:
            if _overlap([a[0] - CLEARANCE, a[1] - CLEARANCE, a[2] + CLEARANCE, a[3] + CLEARANCE], ib):
                defects.append('panel_within_clearance_of_declared_item_box:' + str(cards[i].get('role')))
    for ib in item_canvas:
        if ib[1] < SQUARE_EDGE_MARGIN - 1 or ib[3] > H or ib[0] < 0 or ib[2] > W:
            defects.append('declared_item_box_cut_by_square_crop')
        if _overlap(mark_bounds, ib):
            defects.append('belle_house_mark_overlaps_declared_item_box')
    for c in cards:
        ra = c['reading_area']
        inside = [p for p in placed if p['bounds']] + [{'bounds': b['bounds']} for b in brands]
        for p in inside:
            bb = p['bounds']
            if _overlap(bb, c['box']) and not (bb[0] >= ra[0] - .5 and bb[1] >= ra[1] - .5
                                               and bb[2] <= ra[2] + .5 and bb[3] <= ra[3] + .5):
                defects.append('text_or_logo_crosses_card_trim')
        for dbox in c['diamonds']:
            if any(_overlap(p['bounds'], dbox) for p in inside):
                defects.append('trim_diamond_under_text_or_logo')
    out_dir.mkdir(parents=True, exist_ok=True)
    canvas.convert('RGB').save(output, format='PNG')
    receipt = {'revision': sc.RENDER_REVISION, 'job': job_id, 'member_id': member['id'], 'member_index': member['index'],
               'binding_sha256': verified['binding_sha256'], 'chain': dict(chain_descriptor),
               'master_sha256': verified['master_sha256'], 'request': verified['request'], 'inputs': verified['inputs'],
               'native_size': list(native), 'geometry': g, 'export_profile': SQUARE_PROFILE,
               'output': {'path': str(output.relative_to(root)), 'size': list(SQUARE_SIZE)},
               'output_sha256': sha_file(output), 'ink': logo_variant, 'type_regions': card_boxes,
               'display_revision': DISPLAYS[revision],
               'panel_theme': {'revision': revision, **theme_pin, 'member': entry,
                               'contrast': {'text': contrast(entry['ink'], entry['card']),
                                            'brand_logo': contrast('#FFFFFF' if logo_variant == 'white' else '#000000',
                                                                   entry['card'])},
                               'cards': cards, 'item_boxes_canvas': item_canvas, 'solver': solved},
               'lines': placed, 'mobile_min_px_at_360': min(x['mobile_px_at_360'] for x in placed),
               'logos': {'brands': brands, 'belle_house': {'path': mark_rel, 'sha256': sha_file(root / mark_rel),
                                                            'placement': {'anchor': FIXED_MARK_SQUARE['anchor'],
                                                                          'basis': entry['belle_house']['basis'],
                                                                          'visible_bounds': mark_bounds}}},
               'fonts': [serif_pin, sans_pin], 'quality_pass_claimed': False, 'known_defects': sorted(set(defects)),
               'visual_review_required': True}
    receipt_path.write_bytes(canonical(receipt))
    return {'path': str(receipt_path.relative_to(root)), 'sha256': sha_file(receipt_path)}


def _verify_square_receipt(root, job_id, member_id, receipt, entry):
    """r3: the whole square geometry re-derived from the chain's authenticated master and the pinned offset, the decoded
    output really 1080x1080, and every product name line exactly the bound member's deterministic text recipe."""
    from PIL import Image, ImageOps
    from production_scope import require_carousel
    req = sc.require
    chain = json.loads(sc.pin(root, receipt.get('chain'), 'chain').read_text())
    master = Path(root) / chain['master']['path']
    req(chain['master']['sha256'] == receipt.get('master_sha256') == entry['master_sha256'] and sha_file(master) == entry['master_sha256'],
        'square receipt master differs from its chain')
    with Image.open(master) as im:
        native = list(ImageOps.exif_transpose(im).size)
    req(receipt.get('native_size') == native and receipt.get('geometry') == square_geometry(native, entry['crop_offset_y']),
        'square receipt geometry differs from the pinned theme')
    out = receipt.get('output') or {}
    import delivered_bytes
    req(isinstance(out.get('path'), str) and isinstance(receipt.get('output_sha256'), str), 'square output needs an exact pin')
    try:  # local, or a removed delivered copy's verified Drive bytes
        out_path = delivered_bytes.verified(root, out['path'], receipt['output_sha256'])
    except delivered_bytes.Unavailable as exc:
        raise ValueError('square output missing or changed: ' + str(exc)) from exc
    with Image.open(out_path) as im:
        req(im.format == 'PNG' and im.size == SQUARE_SIZE, 'square output is not a decoded 1080x1080 PNG')
    req(out.get('size') == list(SQUARE_SIZE) and receipt.get('export_profile') == SQUARE_PROFILE
        and Path(out['path']).name.endswith('-' + SQUARE_PROFILE + '.png'), 'square receipt profile differs')
    binding = require_carousel(root, job_id, purpose='carousel delivery')['binding']
    member = sc.member_of(binding, member_id)
    items = sc.member_items(binding, member)
    bound = [x for x in member['text_lines'] if x['role'] == 'item']
    lines = receipt.get('lines') or []
    rendered = [x for x in lines if x.get('role') == 'item']
    req(len(rendered) == len(bound) == len(items), 'square receipt product name lines differ from the bound member')
    for item, b, r in zip(items, bound, rendered):
        rest, prefix = sc.strip_brand_prefix(b['text'], sc.brand_names(root, item['brand']))
        shown = rest if prefix else b['text']
        req(r.get('text') == b['text'] and r.get('basis') == b['basis'] and r.get('display_text') == shown
            and r.get('brand_prefix_removed') == prefix and isinstance(r.get('lines'), list) and r['lines']
            and ' '.join(r['lines']) == shown, 'square receipt product name lines differ from the bound member')
    # Exactly the subtitles the renderer draws: each item's verified review subtitle, unless the shown name contains it.
    expected = []
    for item, b in zip(items, bound):
        rest, prefix = sc.strip_brand_prefix(b['text'], sc.brand_names(root, item['brand']))
        shown = rest if prefix else b['text']
        sub = sc.verify_identity(root, item)['subtitle']
        if sub and sc._norm(sub) not in sc._norm(shown):
            expected.append((sub, item['identity']['review']['sha256']))
    subs = [x for x in lines if x.get('role') == 'subtitle']
    req([(x.get('text'), (x.get('basis') or {}).get('review_sha256')) for x in subs] == expected
        and all(x.get('basis', {}).get('kind') == 'review_subtitle' and x.get('lines') == [x.get('text')]
                and x.get('display_text') == x.get('text') for x in subs),
        'square receipt subtitle lines differ from the reviewed identities')


def verify_receipt_theme(root, job_id, binding_sha256, member_id, receipt):
    """Delivery-gate check for a receipt rendered with a panel theme (no-op for receipts without one)."""
    pt = receipt.get('panel_theme')
    if pt is None:
        sc.require(receipt.get('display_revision') not in DISPLAYS.values(), 'adaptive B receipt lost its panel theme pin')
        return None
    sc.require(isinstance(pt, dict) and pt.get('revision') in DISPLAYS
               and receipt.get('display_revision') == DISPLAYS[pt['revision']], 'panel theme receipt revision differs')
    _, entry, revision = load(root, {'path': pt.get('path'), 'sha256': pt.get('sha256')}, job_id, binding_sha256, member_id)
    sc.require(revision == pt['revision'], 'panel theme file revision differs from the receipt')
    if revision in (PANEL_THEME_REVISION_R2, *SQUARE_THEME_REVISIONS):  # Vietnamese headings, exactly once each
        from production_scope import require_carousel
        member = sc.member_of(require_carousel(root, job_id, purpose='carousel delivery')['binding'], member_id)
        headings = {x['role']: x for x in member['text_lines'] if x['role'] != 'item'}
        check_translations(entry['translations'], headings, f'{job_id}/{member_id}')  # coverage, exact quotes, NFC
        lines = receipt.get('lines') or []
        sc.require(all(isinstance(x, dict) and x.get('role') in ('title', 'persona', 'section', 'item', 'subtitle')
                       for x in lines), 'render receipt lines differ')
        rendered = sorted(x['role'] for x in lines if x['role'] in ('title', 'persona', 'section'))
        sc.require(rendered == sorted(headings), 'rendered headings differ from the pinned Vietnamese translations')
        for role, t in entry['translations'].items():
            hits = [x for x in lines if x.get('role') == role]
            sc.require(len(hits) == 1 and hits[0].get('text') == t['source'] and hits[0].get('display_text') == t['display']
                       and hits[0].get('translation') == {'language': 'vi', **t},
                       'rendered headings differ from the pinned Vietnamese translations')
        sc.require(not [x for x in lines if (x.get('role') in ('title', 'persona', 'section') or 'translation' in x)
                        and x.get('role') not in entry['translations']],
                   'rendered headings differ from the pinned Vietnamese translations')
    if revision in (PANEL_THEME_REVISION_R2, *SQUARE_THEME_REVISIONS):  # the rendered mark sits on the fixed slot
        slot = MARK_SLOTS.get(revision, FIXED_MARK)
        placed = ((receipt.get('logos') or {}).get('belle_house') or {}).get('placement') or {}
        vb = placed.get('visible_bounds')
        sc.require(placed.get('anchor') == slot['anchor'] and isinstance(vb, list) and len(vb) == 4
                   and max(abs(a - b) for a, b in zip(vb, slot['visible_bounds'])) <= MARK_TOLERANCE,
                   'rendered Belle House mark is not on the fixed bottom-centre slot')
    if revision in SQUARE_THEME_REVISIONS:
        _verify_square_receipt(root, job_id, member_id, receipt, entry)
    sc.require(pt.get('member') == entry, 'render receipt panel entry differs from the pinned theme')
    sc.require(entry['master_sha256'] == receipt.get('master_sha256'), 'panel theme was read from another master')
    sc.require((receipt.get('logos') or {}).get('belle_house', {}).get('path') == BELLE_HOUSE[entry['belle_house']['ink']],
               'Belle House mark ink differs from the pinned theme')
    return entry

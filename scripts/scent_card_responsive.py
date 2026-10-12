"""Versioned scent cards measured at a 360px display width.

This renderer does not rewrite copy or confer visual approval. If verified copy cannot
fit above the stated type floors, it raises before writing the destination.
"""
import math
from pathlib import Path
from PIL import Image, ImageDraw, ImageColor

VERSION = 'responsive-r1'


def _allocations(groups, columns):
    """Contiguous positive column allocations preserve the supplied group order."""
    if groups == 1:
        if columns >= 1:
            yield (columns,)
        return
    for first in range(1, columns - groups + 2):
        for rest in _allocations(groups - 1, columns - first):
            yield (first, *rest)



def render(scene_path, logo_path, layers, size, output, title, subtitle,
           palette=None, subject_box=None, descriptions=None):
    # Late import keeps the shared font, authentic-logo and whole-bottle crop owners.
    import compose_image_set as c
    notes = [n for layer in layers for n in layer.get('notes', [])]
    ids = [n.get('id') for n in notes]
    if not notes or len(set(ids)) != len(ids) or not all(ids):
        raise ValueError('responsive-r1 requires a nonempty list of uniquely identified notes')
    if not layers or any(not layer.get('label') or not layer.get('notes') for layer in layers):
        raise ValueError('Every sourced note group needs its label and notes; do not invent tiers')
    if not isinstance(descriptions, dict) or not isinstance(descriptions.get('notes'), dict) or set(descriptions['notes']) != set(ids):
        raise ValueError('responsive-r1 requires exact complete sourced sensory descriptions')
    for item in [descriptions.get('summary', {}), *descriptions['notes'].values()]:
        if not isinstance(item, dict) or not item.get('text') or not item.get('source_url') or item.get('basis') not in {'brand_product', 'general_note'}:
            raise ValueError('Sensory descriptions require text, source URL and evidence basis')
    if not subject_box or len(subject_box) != 4 or not (0 <= subject_box[0] < subject_box[2] <= 1 and 0 <= subject_box[1] < subject_box[3] <= 1):
        raise ValueError('responsive-r1 requires measured whole-bottle normalized subject bounds')
    W, H = size
    if W <= 0 or H <= 0:
        raise ValueError('Positive canvas dimensions required')
    unit = W / 360
    height = H / unit
    wide = height < 270
    story = H / W > 1.65
    palette = palette or {}
    background = palette.get('background', '#F2EEEB')
    ink, muted = palette.get('ink', '#332B36'), palette.get('muted', '#68596B')
    logo_ink = '#FFFFFF' if sum(ImageColor.getrgb(ink)) > 384 else '#000000'
    with Image.open(scene_path) as opened:
        scene = opened.convert('RGB')
    icon_images = {}
    for note in notes:
        with Image.open(c.ROOT / note['png']) as icon:
            icon = icon.convert('RGBA')
            bounds = icon.getbbox()
            if not bounds:
                raise ValueError(f"Empty scent icon: {note['id']}")
            icon_images[note['id']] = icon.crop(bounds)
    # Dense headers spend space on readable notes; sparse cards keep a larger photograph.
    modes = ['compact'] if len(notes) > 9 else (['side', 'compact'] if wide else ['top', 'side', 'compact'])
    failures = []
    for mode in modes:
        try:
            result, canvas = _layout(c, scene, logo_path, layers, size, title, subtitle,
                                     subject_box, descriptions, icon_images, mode,
                                     background, ink, muted, logo_ink, wide, story)
            if output is not None:
                output = Path(output)
                canvas.convert('RGB').save(output)
                result.update(path=str(output), sha256=c.sha(output))
            result.update(layout_version=VERSION, rejected_candidates=failures, renderer_sha256=c.sha(__file__),
                          scene_sha256=c.sha(scene_path), logo_sha256=c.sha(logo_path),
                          icon_sha256={n['id']: c.sha(c.ROOT / n['png']) for n in notes},
                          sensory_descriptions=descriptions, review_required=True,
                          approved_for_delivery=False,
                          limitations=['Measured fit and nominal display font sizes are not visual QA.',
                                       'Inspect native output and 360px preview, including small product/brand details.'])
            return result
        except ValueError as exc:
            failures.append(f'{mode}: {exc}')
    raise ValueError('responsive-r1 cannot fit complete copy above its type floors; provide source-verified concise copy or revise layout. ' + '; '.join(failures))


def _union(boxes):
    return [min(b[0] for b in boxes),min(b[1] for b in boxes),max(b[2] for b in boxes),max(b[3] for b in boxes)] if boxes else None


def _layout(c, scene, logo_path, layers, size, title, subtitle, box, descriptions,
            icons, mode, background, ink, muted, logo_ink, wide, story):
    W, H = size
    u, hh = W / 360, H * 360 / W
    count = sum(len(l['notes']) for l in layers)
    canvas = Image.new('RGBA', size, background)
    draw = ImageDraw.Draw(canvas)
    all_text = []

    def text(value, x, y, sz, width, bold=False, serif=False, paint=True):
        if width <= 0:
            raise ValueError('No text column width')
        font = c.font(sz * u, bold, serif)
        bounds = []
        for line in c.wrap(draw, value, font, width * u):
            xy = (round(x * u), round(y * u))
            b = list(draw.textbbox(xy, line, font=font, anchor='lt'))
            if b[0] < -1 or b[2] > (x + width) * u + 1 or b[3] > H + 1:
                raise ValueError(f'Text overflow: {value}')
            if paint:
                draw.text(xy, line, font=font, fill=ink if bold or serif else muted, anchor='lt')
                all_text.append(b)
            bounds.append(b)
            # Real ink height protects accents; nominal line pitch protects consistent spacing.
            y += max(sz * 1.15, (b[3] - b[1]) / u + 1)
        return y, bounds

    if mode == 'compact':
        pw, ph = (66, 38) if wide else (150, 104)
        # A wider/taller compact panel can be necessary for an unusual full-bottle pose.
        ph = max(ph, pw * (box[3] - box[1]) * scene.height / (2 * min((box[0] + box[2]) / 2 * scene.width, scene.width - (box[0] + box[2]) / 2 * scene.width)) + 2)
        photo, geometry = c.photo_panel(scene, (round(pw * u), round(ph * u)), box)
        canvas.paste(photo, (0, 0))
        hx, hy, hw = pw + 6, 2 if wide else 8, 354 - pw - 6
        left, right = 8, 354
    elif mode == 'side':
        pw = max(100 if wide else 132, math.ceil(hh * (box[2] - box[0]) * scene.width / scene.height) + 3)
        if pw > 190:
            raise ValueError('Whole bottle leaves too little side-panel text width')
        photo, geometry = c.photo_panel(scene, (round(pw * u), H), box)
        canvas.paste(photo, (0, 0))
        hx, hy, hw = pw + 7, 5 if wide else 8, 354 - pw - 6
        left, right = hx, 354
        ph = 0
    else:
        cx = (box[0] + box[2]) / 2 * scene.width
        ph = max(145 if hh <= 360 else 168, math.ceil(360 * (box[3] - box[1]) * scene.height / (2 * min(cx, scene.width - cx))) + 3)
        photo, geometry = c.photo_panel(scene, (W, round(ph * u)), box)
        canvas.paste(photo, (0, 0))
        hx, hy, hw = 12, ph + 5, 336
        left, right = 12, 348
    if story:
        hy = max(hy, hh * .145)
    # Display sizes are explicit per profile; never shrink to force an overflow through.
    dense_wide = wide and count > 9
    bh = 7 if wide else 12
    brand, variant = c.brand_logos.split_label(subtitle)
    br = c.brand_logos.paste(canvas, brand, (hx * u, hy * u, min(85, hw - 35) * u, bh * u), logo_ink, align='left')
    belle = c.paste_logo(canvas, c.logo_image(logo_path, logo_ink), (hx + hw - 27) * u, hy * u, 27 * u)
    y, name_bounds = text(title, hx, hy + bh + (1 if wide else 2), (16 if count <= 5 else 12) if wide else 18, hw - 29, serif=True)
    subtitle_bounds = []
    if variant:
        y, subtitle_bounds = text(variant, hx, y + 1, 7 if wide else 9, hw)
    y, summary_bounds = text(descriptions['summary']['text'], hx, y + (1 if wide else 2), 7 if dense_wide else ((9 if count <= 5 else 8) if wide else 9.5), hw, True)
    start = max(ph + (4 if wide else 8), y + (3 if wide else 4)) if mode == 'compact' else y + 5
    bottom = hh * .8 if story else hh - 5
    label_size = (10 if count <= 5 else 8.5) if wide else (10 if count > 9 else 11)
    desc_size = (9 if count <= 5 else 7.5) if wide else (9 if count > 9 else 9.5)
    head_size, icon_size = ((8, 12) if count <= 5 else (7, 8)) if wide else (8.5, 16 if count <= 9 else 12)
    # Try balanced group lanes. Each group retains its own heading; note ordering is unchanged.
    choices = []
    for columns in range(max(1, len(layers)), min(6, count) + 1):
        cw = (right - left) / columns
        for allocation in _allocations(len(layers), columns):
            measured, offset, max_bottom = [], 0, start
            try:
                for layer, cols in zip(layers, allocation):
                    gx = left + offset * cw
                    head_end, _ = text(layer['label'], gx, start, head_size, cw * cols - 4, True, paint=False)
                    note_top = head_end + (2 if wide else 4)
                    cells = []
                    for note in layer['notes']:
                        end, _ = text(note['label'], 0, 0, label_size, cw - icon_size - 6, True, paint=False)
                        end, _ = text(descriptions['notes'][note['id']]['text'], 0, max(end, icon_size) + 1, desc_size, cw - 4, paint=False)
                        cells.append(end)
                    row = max(cells) + (0 if wide else 5)
                    end = note_top + math.ceil(len(layer['notes']) / cols) * row
                    max_bottom = max(max_bottom, end)
                    measured.append((layer, gx, cols, cw, note_top, row))
                    offset += cols
                if max_bottom <= bottom + 1:
                    # Prefer fewer columns/wider text once complete readable content fits.
                    choices.append((columns, max_bottom, measured))
            except ValueError:
                continue
    if not choices:
        raise ValueError(f'{count} notes / {len(layers)} groups exceed {bottom-start:.1f}px at {label_size}/{desc_size}px display type')
    _, _, lanes = min(choices, key=lambda x: (x[0], x[1]))
    positions, headings = [], []
    for layer, gx, cols, cw, note_top, row in lanes:
        _, hb = text(layer['label'], gx, start, head_size, cw * cols - 4, True)
        headings.append({'label':layer['label'], 'bounds':hb})
        for index, note in enumerate(layer['notes']):
            x, yy = gx + (index % cols) * cw, note_top + (index // cols) * row
            tile = icons[note['id']].copy()
            tile.thumbnail((round(icon_size*u), round(icon_size*u)), Image.Resampling.LANCZOS)
            canvas.alpha_composite(tile, (round(x*u), round(yy*u)))
            end, lb = text(note['label'], x + icon_size + 2, yy, label_size, cw - icon_size - 6, True)
            end, db = text(descriptions['notes'][note['id']]['text'], x, max(end, yy + icon_size) + 1, desc_size, cw - 4)
            if end > bottom + 1:
                raise ValueError('Measured note escapes content area')
            positions.append({'id':note['id'], 'tier':layer['label'], 'description':descriptions['notes'][note['id']]['text'],
                              'icon_box':[round(x*u),round(yy*u),round(x*u)+tile.width,round(yy*u)+tile.height],
                              'text_bounds':lb+db})
    expected = [n['id'] for l in layers for n in l['notes']]
    if [n['id'] for n in positions] != expected:
        raise ValueError('Missing or reordered scent notes')
    return {'canvas':list(size), 'notes':positions, 'note_count':count, 'complete_list':True,
            'identity_layout':{'order':['brand','name','subtitle'], 'brand_bounds':br['bounds'],
                               'name_bounds':_union(name_bounds), 'subtitle_bounds':_union(subtitle_bounds), 'name':title, 'subtitle':variant},
            'brand_logo':br, 'belle_house_bounds':belle, 'group_headings':headings,
            'sensory_bounds':summary_bounds, 'photo_geometry':geometry, 'footer':None,
            'spacing':{'mode':'measured_group_lanes', 'layout':mode}, 'candidate':mode,
            'type_floors_at_360':{'label':8.5 if wide else 10, 'description':7.5 if wide else 9},
            'mobile_type_px_at_360':{'label':label_size,'description':desc_size,'group':head_size,
                'name':((16 if count <= 5 else 12) if wide else 18), 'subtitle':7 if wide else 9,
                'summary':7 if dense_wide else ((9 if count <= 5 else 8) if wide else 9.5)},
            'story_safe_bottom_px':bottom*u, 'text_bounds':all_text}, canvas

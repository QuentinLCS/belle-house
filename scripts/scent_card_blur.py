"""Square scent cards over an authenticated right-side scene extension.

The source photograph remains authoritative. Blur and typography are deterministic
card treatments; neither an extension nor this renderer changes its provenance.
"""
from pathlib import Path
from PIL import Image, ImageDraw, ImageFilter, ImageColor

VERSION = 'square-blur-r1'


def _luminance(rgb):
    values = [v / 255 for v in rgb[:3]]
    values = [v / 12.92 if v <= .04045 else ((v + .055) / 1.055) ** 2.4 for v in values]
    return sum(v * weight for v, weight in zip(values, (.2126, .7152, .0722)))


def _contrast(background, color, bounds, threshold=4.5):
    """Conservative full ink-box sample, including the spaces between glyphs."""
    x0, y0, x1, y1 = [int(v) for v in bounds]
    box = background.crop((x0, y0, x1, y1)).convert('RGB')
    if not box.width or not box.height:
        raise ValueError('Empty contrast sample')
    fg = _luminance(ImageColor.getrgb(color))
    low = min((max(fg, _luminance(p)) + .05) / (min(fg, _luminance(p)) + .05)
              for p in box.getdata())
    return {'bounds': list(bounds), 'ink': color, 'minimum_ratio': round(low, 3),
            'threshold': threshold, 'passed': low >= threshold,
            'method': 'every pixel in actual rendered ink bounding box'}


def _mark_contrast(background, color, mark, xy):
    """Transparent holes in a real brand mark are not foreground ink."""
    fg=_luminance(ImageColor.getrgb(color))
    x,y=xy
    sample=background.crop((x,y,x+mark.width,y+mark.height)).convert('RGB')
    ratios=[(max(fg,_luminance(pixel))+.05)/(min(fg,_luminance(pixel))+.05)
            for pixel,alpha in zip(sample.getdata(),mark.getchannel('A').getdata()) if alpha>=128]
    if not ratios:raise ValueError('Brand mark contains no substantial ink pixels')
    low=min(ratios)
    return {'bounds':[x,y,x+mark.width,y+mark.height],'ink':color,'minimum_ratio':round(low,3),
            'threshold':3,'passed':low>=3,'method':'actual brand mark ink pixels with alpha >= 128'}


def _paint_supported_ink(canvas, mask, ink, unit, threshold=4.5):
    """Paint plain ink and report raw contrast; retain the historical API name."""
    bounds=mask.getbbox()
    if not bounds:raise ValueError('Empty foreground ink mask')
    if ink is None:
        import statistics
        source=canvas.convert('RGB').crop(bounds).getdata();alphas=mask.crop(bounds).getdata()
        median=statistics.median(_luminance(p) for p,a in zip(source,alphas) if a>=128)
        ink='#FFFFFF' if median<.179 else '#000000'
    fg=_luminance(ImageColor.getrgb(ink))
    def measure(image):
        pixels=image.convert('RGB').crop(bounds).getdata()
        alpha=mask.crop(bounds).getdata()
        ratios=[(max(fg,_luminance(p))+.05)/(min(fg,_luminance(p))+.05)
                for p,a in zip(pixels,alpha) if a>=128]
        if not ratios:raise ValueError('Ink mask has no substantial pixels')
        return min(ratios)
    raw=measure(canvas)
    support=None
    # Quentin restored the previous content treatment: plain authentic ink,
    # without added shadows, outlines or backing around logos and typography.
    supported=raw
    glyph=Image.new('RGBA',canvas.size,ink);glyph.putalpha(mask);canvas.alpha_composite(glyph)
    return {'bounds':list(bounds),'ink':ink,'minimum_ratio':round(supported,3),
            'threshold':threshold,'passed':supported>=threshold,
            'raw':{'minimum_ratio':round(raw,3),'passed':raw>=threshold},
            'support':support,'method':'foreground luminance against actual underlying composed pixels at glyph alpha >= 128, before foreground compositing',
            'requires_visual_readability_review':supported<threshold}


class UniformCardInk:
    """Defer every scripted mark until the photographic artwork is complete."""
    def __init__(self, forced_ink=None):
        self.marks = []
        if forced_ink not in (None, '#000000', '#FFFFFF'):
            raise ValueError('Uniform card ink requires pure black or white')
        self.forced_ink = forced_ink

    def add(self, mask, threshold=4.5):
        if not mask.getbbox():
            raise ValueError('Empty uniform-card ink mask')
        record = {}
        self.marks.append((mask, threshold, record))
        return record

    def paint(self, canvas):
        from scent_card_logo_capture import observer
        observe = observer()
        before = canvas.copy() if observe is not None else None
        # Score actual substantial glyph pixels, including the final ingredient
        # reflections underneath labels. Each mark contributes equally so the
        # large logo cannot outweigh the complete ingredient names.
        scores = {'#000000': [], '#FFFFFF': []}
        for mask, threshold, _ in self.marks:
            bounds = mask.getbbox()
            pixels = canvas.convert('RGB').crop(bounds).getdata()
            alphas = mask.crop(bounds).getdata()
            levels = [_luminance(p) for p, a in zip(pixels, alphas) if a >= 128]
            if not levels:
                raise ValueError('Uniform ink mask has no substantial pixels')
            for color, foreground in (('#000000', 0), ('#FFFFFF', 1)):
                ratios = [(max(foreground, level)+.05)/(min(foreground, level)+.05) for level in levels]
                scores[color].append(sum(r >= threshold for r in ratios)/len(ratios))
        if not self.marks:
            raise ValueError('No scripted card ink')
        ink = self.forced_ink or max(scores, key=lambda color: (min(scores[color]), sum(scores[color])/len(scores[color])))
        # Measure every mark against the same untouched artwork before any ink
        # is applied, then paint once. No mixed local overrides or extra support.
        for mask, threshold, record in self.marks:
            trial = canvas.copy()
            record.update(_paint_supported_ink(trial, mask, ink, 1, threshold))
        for mask, _, _ in self.marks:
            glyph = Image.new('RGBA', canvas.size, ink)
            glyph.putalpha(mask)
            canvas.alpha_composite(glyph)
        if observe is not None:
            observe(self, before, canvas, ink)
        return {'mode': 'one_color_per_card', 'ink': ink,
                'selection': 'explicit whole-card ink' if self.forced_ink else 'maximum worst-mark then mean substantial-glyph contrast coverage on complete photographic artwork; black wins exact ties',
                'per_mark_contrast_coverage': scores,
                'contrast_coverage': {color: round(sum(values)/len(values), 6) for color, values in scores.items()},
                'local_ink_overrides_superseded': True}


def _uniform_forced_ink(overrides, palette_ink=None):
    values = set()
    for key, value in (overrides or {}).items():
        values.update(value.values() if isinstance(value, dict) else [value])
    if len(values) > 1:
        raise ValueError('Current scent cards require one uniform ink; mixed local overrides must be retired in a new manifest')
    if values:
        selected = next(iter(values))
        if palette_ink in ('#000000', '#FFFFFF') and selected != palette_ink:
            raise ValueError('Uniform card override conflicts with selected palette ink')
        return selected
    return palette_ink if palette_ink in ('#000000', '#FFFFFF') else None


def _validate_ink_overrides(value, layers):
    if value is None:return {}
    if value == {}:raise ValueError('Empty ink overrides are not a production change')
    if not isinstance(value,dict) or set(value)-{'headings','notes','logo'}:
        raise ValueError('Unknown scent-card ink override fields')
    allowed={'headings':{layer['label'] for layer in layers},
             'notes':{note['id'] for layer in layers for note in layer['notes']}}
    for key,selectors in allowed.items():
        mapping=value.get(key,{})
        if not isinstance(mapping,dict) or set(mapping)-selectors:
            raise ValueError('Unknown sourced ink override selector: '+key)
        if key in value and not mapping:raise ValueError('Empty ink override selector map')
        source_values=[layer['label'] for layer in layers] if key=='headings' else [note['id'] for layer in layers for note in layer['notes']]
        if any(source_values.count(selector)!=1 for selector in mapping):
            raise ValueError('Ambiguous sourced ink override selector: '+key)
        if any(color not in ('#000000','#FFFFFF') for color in mapping.values()):
            raise ValueError('Scent-card ink overrides require pure black or white')
    if 'logo' in value and value['logo'] not in ('#000000','#FFFFFF'):
        raise ValueError('Logo ink override requires pure black or white')
    return {key:dict(item) if isinstance(item,dict) else item for key,item in value.items()}


def _reflection(icon):
    """Mirror at unchanged scale; trim its faded tail instead of flattening it."""
    from PIL import ImageChops
    height=max(1,round(icon.height*.60))
    reflection=icon.transpose(Image.Transpose.FLIP_TOP_BOTTOM).crop((0,0,icon.width,height))
    fade=Image.new('L',(1,height))
    fade.putdata([round(255*.48*(1-y/max(1,height-1))**1.5) for y in range(height)])
    reflection.putalpha(ImageChops.multiply(reflection.getchannel('A'),fade.resize(reflection.size)))
    return reflection


def _validate_copy(layers, descriptions):
    if descriptions and descriptions.get('card_kind') == 'product_details':
        from product_details import validate_renderer
        from compose_image_set import ROOT
        validate_renderer(layers, descriptions, ROOT)
        return [n for layer in layers for n in layer['notes']]
    notes = [n for layer in layers for n in layer.get('notes', [])]
    ids = [n.get('id') for n in notes]
    if not notes or not all(ids) or len(set(ids)) != len(ids):
        raise ValueError('Square blur cards require uniquely identified complete notes')
    if any(not layer.get('label') or not layer.get('notes') for layer in layers):
        raise ValueError('Every supplied note group needs its label and notes')
    if not isinstance(descriptions, dict) or set(descriptions.get('notes', {})) != set(ids):
        raise ValueError('Exact complete sourced sensory descriptions required')
    for item in [descriptions.get('summary', {}), *descriptions['notes'].values()]:
        if not item.get('text') or not item.get('source_url') or item.get('basis') not in {'brand_product', 'general_note'}:
            raise ValueError('Every sensory description requires its evidence basis and source')
    return notes


def _background(scene_path, extension_path, size, subject_box, blur_strength=.025, layout_template=None, allow_advisory_card_geometry=False):
    # Extension ownership and its schema live separately from product-photo bindings.
    from scent_card_extension import load_extension
    from card_availability import authorized
    advisory = authorized({'allow_advisory_card_geometry':allow_advisory_card_geometry})
    original, receipt = load_extension(extension_path, scene_path)
    strict_item = bool(receipt.get('source_containment_revision') or receipt.get('preparation_revision') or receipt.get('source_crop_revision')=='contained-square-r1')
    if advisory and receipt.get('allow_advisory_card_geometry') is not True:
        raise ValueError('Advisory renderer requires explicitly opted-in source receipt')
    advisory_issues=[]
    with Image.open(scene_path) as source:
        expected_box = [subject_box[i] * (source.width if i % 2 == 0 else source.height) for i in range(4)] if subject_box else []
    if len(expected_box) != 4 or any(abs(a-b) > 1 for a,b in zip(expected_box, receipt['source']['subject_box'])):
        raise ValueError('Card bottle bounds differ from the inspected extension source')
    geometry=receipt.get('card_geometry') or {}
    if layout_template:
        from scent_card_geometry import side_geometry
        crop=receipt['source']['crop']
        native=receipt['source']['protected_box']
        try:
            geometry=side_geometry(original.width,[native[i]-crop[i%2] for i in range(4)])
        except __import__('scent_card_geometry').ImageRegenerationRequired as exc:
            if strict_item or not advisory: raise
            advisory_issues.append(str(exc))
            geometry={'blur_start_x':round(original.width*.43),'blur_end_x':round(original.width*.515),'content_left_x':original.width*.52}
    settings = {'start_x': geometry.get('blur_start_x',round(original.width * (452 / 1086))),
                'end_x': geometry.get('blur_end_x',round(original.width * (552 / 1086))),
                'radius_px': original.width * blur_strength}
    start, end, radius = settings['start_x'], settings['end_x'], settings['radius_px']
    content = geometry.get('content_left_x',original.width * (564 / 1086))
    if not 0 <= start < end < content < original.width:
        raise ValueError('Blur must reach full strength strictly before content')
    if end - start > original.width * .16:
        raise ValueError('Blur transition exceeds the sixteen-percent maximum')
    if not .018 <= blur_strength <= .045:
        raise ValueError('Photographic blur strength must stay within .018–.045')
    # Increase the Gaussian radius through the short ramp. Blending only sharp and
    # fully blurred endpoints leaves a sharp ghost through most of the transition.
    levels = [original] + [original.filter(ImageFilter.GaussianBlur(radius * i / 64)) for i in range(1, 65)]
    background = levels[-1].copy()
    background.paste(original.crop((0, 0, start, original.height)), (0, 0))
    for x in range(start, end):
        t = (x - start) / (end - start)
        level = 64 * t * t * (3 - 2 * t)
        lower = int(level)
        upper = min(64, lower + 1)
        bounds = (x, 0, x+1, original.height)
        column = Image.blend(levels[lower].crop(bounds), levels[upper].crop(bounds), level-lower)
        background.paste(column, (x, 0))
    # Before export resampling, the source strip must still be exactly identical.
    protected = (0, 0, receipt['protected_left_width'], original.height)
    sharp = (0, 0, min(start, receipt['protected_left_width']), original.height)
    crop = receipt['source']['crop']
    for key in ('subject_box', 'protected_box'):
        bounds = receipt['source'][key]
        if bounds[2] - crop[0] >= start:
            if strict_item or not advisory: raise ValueError('Blur reaches the original bottle or essential support: ' + key)
            advisory_issues.append('Blur overlaps actual '+key)
    if background.crop(sharp).tobytes() != original.crop(sharp).tobytes():
        raise ValueError('Blur modified the protected original photograph')
    settings['method'] = 'progressive Gaussian radius, smoothstep, 64 neighboring radius levels'
    receipt = {**receipt, 'allow_advisory_card_geometry':advisory, 'advisory_geometry_issues':advisory_issues, 'blur': settings, 'content_left_x': content, 'source_placement': list(protected),
               'sharp_source_region': list(sharp)}
    return background.resize(size, Image.Resampling.LANCZOS), receipt, content / original.width * 360


def strict_layouts(edge_padding_ratio, note_count):
    """Strict (labels below their art) candidates, most generous first."""
    # Favor generous ingredients over the smallest blur: a readable two-column
    # layout at stronger blur is preferable to a cramped four-column shortcut.
    layouts=[(2,44),(2,40),(3,44),(3,40),(3,36),(3,32),(3,30),(3,24),(3,22),(4,26),(4,24),(4,20)]
    if edge_padding_ratio is not None:
        layouts=[pair for pair in layouts[:layouts.index((4,26))] if pair not in [(3,24),(3,22)]]+[(4,32),(4,30),(4,28),(3,28),(3,26),(3,24)]+layouts[layouts.index((4,26)):]
    return [(columns,icon_height) for columns,icon_height in layouts
            if not (columns==3 and icon_height<=24 and note_count<=12 and edge_padding_ratio is None)]


def label_sizes(columns, icon_height):
    return [10,9.5,9,8.5,8] if columns==4 or (columns==3 and icon_height<=24) else [10,9.5,9]


def render(scene_path, logo_path, layers, size, output, title, subtitle,
           palette=None, subject_box=None, descriptions=None, extension_path=None, edge_padding_ratio=None, ink_overrides=None, ink_binding=None, layout_template=None, logo_placement_revision=None, allow_advisory_card_geometry=False):
    if logo_placement_revision not in (None,'six-fixed-slots-r1'):raise ValueError('Unknown card logo placement revision')
    import compose_image_set as c
    from scent_card_geometry import validate_template
    validate_template(layout_template, edge_padding_ratio)
    if layout_template: edge_padding_ratio=.065
    if len(size) != 2 or size[0] != size[1] or size[0] <= 0:
        raise ValueError('square-blur-r1 only supports square scent cards')
    if not extension_path:
        raise ValueError('square-blur-r1 requires an authenticated card-stage extension')
    ink_overrides = _validate_ink_overrides(ink_overrides, layers)
    if ink_overrides:
        from scent_card_variants import validate_renderer_ink
        bound=validate_renderer_ink(ink_overrides, ink_binding, output is None, 'square-blur-r1')
        if bound is not None:
            from scent_card_variants import read_ink_json
            pinned=read_ink_json(bound['notes_spec'])
            if (Path(scene_path).resolve()!=Path(bound['notes_source']).resolve() or layers!=pinned['layers'] or
                    Path(logo_path).resolve()!=Path(bound['logo']).resolve() or
                    Path(extension_path).resolve()!=Path(bound['notes_extension_receipt']).resolve() or
                    palette!=pinned.get('palette') or descriptions!=pinned.get('descriptions') or
                    subject_box!=bound.get('notes_subject_box') or edge_padding_ratio!=bound.get('edge_padding_ratio') or
                    layout_template!=bound.get('scent_card_layout_template') or logo_placement_revision!=bound.get('logo_placement_revision') or
                    allow_advisory_card_geometry!=bound.get('allow_advisory_card_geometry',False) or
                    title!=bound.get('identity_name',pinned['title']) or
                    subtitle!=bound.get('identity_label',bound['subtitle']) or
                    tuple(size)!=tuple(c.ALL_PROFILES['square']['size'])):
                raise ValueError('Direct renderer inputs differ from ink-bound spec')
    notes = _validate_copy(layers, descriptions)
    icons = {}
    for note in notes:
        with Image.open(c.ROOT / note['png']) as opened:
            icon = opened.convert('RGBA')
            if not icon.getbbox() and note.get('illustration_kind') != 'text_only':
                raise ValueError('Empty note icon: ' + note['id'])
            icons[note['id']] = icon if note.get('illustration_kind') == 'text_only' else icon.crop(icon.getbbox())
    failures = []
    candidates = []
    backgrounds = {}
    logo_cache = {}
    for columns,icon_height in strict_layouts(edge_padding_ratio,len(notes)):
        for strength in [.025,.035,.045]:
            if strength not in backgrounds:
                backgrounds[strength]=_background(scene_path,extension_path,tuple(size),subject_box,blur_strength=strength,layout_template=layout_template,allow_advisory_card_geometry=allow_advisory_card_geometry)
                if descriptions.get('card_kind') == 'product_details':
                    from product_details import validate_source_identity
                    validate_source_identity(descriptions, backgrounds[strength][1], scene_path, c.ROOT)
            background,extension,left=backgrounds[strength]
            crop=extension['source']['crop'];native_box=extension['source']['protected_box']
            scale=size[0]/extension['scene']['size'][0]
            protected_box=[(native_box[i]-crop[i%2])*scale for i in range(4)]
            current_failures=[]
            for label_size in label_sizes(columns,icon_height):
                for ink in [None]:
                    try:
                        result,canvas=_layout(c,background,logo_path,layers,title,subtitle,
                            descriptions,icons,left,ink,label_size,0,columns=columns,icon_height=icon_height,
                            protected_box=protected_box,logo_cache=logo_cache,edge_padding_ratio=edge_padding_ratio,
                            requested_logo_ink=ink_overrides.get('logo',(palette or {}).get('logo_color')),ink_overrides=ink_overrides,layout_template=layout_template,logo_placement_revision=logo_placement_revision,allow_advisory_card_geometry=allow_advisory_card_geometry)
                        candidates.append((result,canvas))
                    except ValueError as exc:
                        current_failures.append(f'blur {strength} / {columns} columns / {icon_height}px icons / {label_size}px labels {ink}: {exc}')
                if candidates:break
            failures.extend(current_failures)
            if candidates:break
            if not any('text contrast' in failure for failure in current_failures):break
        if candidates:break
    if not candidates and allow_advisory_card_geometry:
        # Preserve every illustration/reflection and the 8px label floor. In
        # this explicit best-available fallback labels can overlap their own
        # ingredient art; actual overlap remains advisory for independent QA.
        background,extension,left=backgrounds[.025]
        crop=extension['source']['crop'];native_box=extension['source']['protected_box']
        scale=size[0]/extension['scene']['size'][0]
        protected_box=[(native_box[i]-crop[i%2])*scale for i in range(4)]
        try:
            result,canvas=_layout(c,background,logo_path,layers,title,subtitle,descriptions,icons,left,None,8,0,
                columns=4,icon_height=20,protected_box=protected_box,logo_cache=logo_cache,edge_padding_ratio=edge_padding_ratio,
                requested_logo_ink=ink_overrides.get('logo',(palette or {}).get('logo_color')),ink_overrides=ink_overrides,
                layout_template=layout_template,logo_placement_revision=logo_placement_revision,
                allow_advisory_card_geometry=True,advisory_dense=True)
            result['advisory_dense']={'status':'needs_rework','reason':'Strict list fit exhausted; ingredient labels overlap their own intact artwork to retain every named note',
                'strict_failed_candidates':len(failures),'nominal_icon_height_at_360':20,'label_floor_at_360':8,'source_unchanged':True}
            candidates.append((result,canvas))
        except ValueError as exc:failures.append('advisory dense same-art label overlap: '+str(exc))
    if not candidates:
        raise ValueError(f'Square blur card layout or contrast failed after {len(failures)} candidates: ' + '; '.join(failures[-12:]))
    result, canvas = max(candidates, key=lambda pair: min(r['minimum_ratio'] for r in pair[0]['contrast_checks']))
    if ink_overrides:result.update(scent_card_ink_overrides=ink_overrides,ink_binding=ink_binding)
    result.update(allow_advisory_card_geometry=allow_advisory_card_geometry,advisory_geometry_issues=extension.get("advisory_geometry_issues",[]),layout_template=layout_template,panel_split_normalized=.5 if layout_template else None,list_zone_normalized=[left/360,(360-(result.get('safe_inset_px') or 0)/size[0]*360)/360],layout_version=VERSION,design_revision='r67-fixed-template' if layout_template else 'r66-uniform-text', renderer_sha256=c.sha(__file__),
                  scene_sha256=c.sha(scene_path), logo_sha256=c.sha(logo_path),
                  card_scene_sha256=extension['card_scene_sha256'],
                  extension_receipt=extension, extension_receipt_path=str(Path(extension_path).resolve()),
                  extension_receipt_sha256=c.sha(extension_path),
                  icon_sha256={n['id']: c.sha(c.ROOT / n['png']) for n in notes},
                  sensory_descriptions=descriptions, rejected_candidates=failures,
                  review_required=True, approved_for_delivery=False,
                  limitations=['Contrast and measured fit do not replace native and 360px visual QA.',
                               'Generated extension seam and scene continuity require independent review.'])
    if descriptions.get('card_kind') == 'product_details':
        from product_details import FIELDS
        result.update({k:descriptions[k] for k in FIELDS})
        result['product_detail_facts']=result.pop('sensory_descriptions')
        result['visual_content']=['belle_house_logo','verified_detail_groups','authorized_detail_crops_or_text','product_detail_labels']
    logo_preview=result.pop('_logo_preview',None);logo_mark=result.pop('_logo_mark',None)
    if logo_placement_revision:result['design_revision']='r81-six-fixed-slots'
    if output is not None:
        output = Path(output)
        if logo_preview is not None:
            from fixed_logo_slots import write_slot_review
            preview=write_slot_review(logo_preview,logo_mark,'square',result['logo_placement'],output.with_name(output.stem+'-logo-six-slots.jpg'))
            result['logo_placement']['review_artifact']={'path':str(preview),'sha256':c.sha(preview),'purpose':'Diagnostic only, not delivery artwork'}
            result['design_revision']='r81-six-fixed-slots'
        canvas.convert('RGB').save(output)
        result.update(path=str(output), sha256=c.sha(output))
    return result


def _layout(c, background, logo_path, layers, title, subtitle, descriptions, icons,
            left, ink, label_size, description_size, columns=2, icon_height=44,protected_box=None,logo_cache=None,edge_padding_ratio=None,requested_logo_ink=None,ink_overrides=None,layout_template=None,logo_placement_revision=None,allow_advisory_card_geometry=False,advisory_dense=False):
    if advisory_dense and not allow_advisory_card_geometry:
        raise ValueError('Dense overlap requires explicit advisory card authorization')
    canvas = background.convert('RGBA')
    u = canvas.width / 360
    draw = ImageDraw.Draw(canvas)
    compact = columns==3 and icon_height<=24 and sum(len(layer['notes']) for layer in layers)>12
    from layout_spacing import safe_inset
    inset=safe_inset(canvas.size,ratio=edge_padding_ratio)/u if edge_padding_ratio is not None else 0
    if edge_padding_ratio is not None and edge_padding_ratio >= .10:
        if (protected_box is None or protected_box[0] < inset*u) and not allow_advisory_card_geometry:
            raise ValueError('Layout1 bottle/contact must clear the requested left inset')
    left=max(left,inset)
    right=360-inset if inset else (357 if compact else 352)
    bottom=360-inset if inset else 354
    width = right - left
    text_boxes, checks = [], []
    uniform_ink = UniformCardInk(_uniform_forced_ink(ink_overrides, requested_logo_ink))

    ink_overrides=ink_overrides or {}
    def text(value, x, y, size, available, bold=False, serif=False, centered=False, override_ink=None):
        font = c.font(size*u, bold=bold, serif=serif)
        boxes=[]
        wrapped_value=value
        if (centered or not layout_template) and columns==4 and icon_height<=20:
            # Dense verified lists may contain Latin ingredient words wider than
            # a cell. Typographic line-end hyphens preserve the complete word.
            words=[]
            for word in value.split():
                while draw.textlength(word,font=font)>available*u:
                    cuts=[i for i in range(3,len(word)-2) if draw.textlength(word[:i]+'-',font=font)<=available*u]
                    if not cuts:raise ValueError('Unbreakable label too wide: '+value)
                    cut=max(cuts);words.append(word[:cut]+'-');word=word[cut:]
                words.append(word)
            wrapped_value=' '.join(words)
        glyph_mask=Image.new('L',canvas.size)
        glyph_draw=ImageDraw.Draw(glyph_mask)
        for line in c.wrap(draw,wrapped_value,font,available*u):
            line_box=draw.textbbox((0,0),line,font=font,anchor='lt')
            line_width=line_box[2]-line_box[0]
            tx=x*u+(available*u-line_width)/2-line_box[0] if centered else x*u
            xy=(round(tx),round(y*u))
            bounds=list(draw.textbbox(xy,line,font=font,anchor='lt'))
            if bounds[2]>(x+available)*u+1 or bounds[3]>bottom*u:
                raise ValueError('Content overflows square: '+value)
            glyph_draw.text(xy,line,font=font,fill=255,anchor='lt')
            text_boxes.append(bounds);boxes.append(bounds)
            y+=max(size*1.15,(bounds[3]-bounds[1])/u+1)
        check=uniform_ink.add(glyph_mask)
        checks.append(check)
        return y,boxes

    six_slots=logo_placement_revision=='six-fixed-slots-r1'
    logo_placement=None
    if not six_slots:
        # Fixed corner placement is part of the user design. Shrink at this same
        # anchor only when needed to avoid a photographed bottle; never move inward.
        logo_candidates=[]
        for logo_width in [.15,.13,.11,.09,.075,.06]:
            xy=(round(inset*u) if inset else round(.035*canvas.width),round(inset*u) if inset else round(.035*canvas.height))
            mark=c.logo_image(logo_path,'#000000')
            mark.thumbnail((round(logo_width*canvas.width),round(logo_width*canvas.width)),Image.Resampling.LANCZOS)
            bounds=[*xy,xy[0]+mark.width,xy[1]+mark.height]
            if protected_box and max(bounds[0],protected_box[0])<min(bounds[2],protected_box[2]) and max(bounds[1],protected_box[1])<min(bounds[3],protected_box[3]):continue
            mask=Image.new('L',canvas.size);mask.paste(mark.getchannel('A'),xy)
            logo_candidates.append((bounds,mask))
            break
        if not logo_candidates:raise ValueError('Fixed top-left Belle House logo overlaps protected bottle')
        belle,logo_mask=logo_candidates[0]
        logo_check=uniform_ink.add(logo_mask,threshold=3)
        checks.append(logo_check)
    headings,positions=[],[]
    y=max(12,inset)
    column_width=width/columns
    cell_gap=1 if columns==4 or compact else (4 if columns==3 else 8)
    dense=sum(len(layer['notes']) for layer in layers)>8
    for layer in layers:
        # Balance partial rows instead of reserving an unused narrow column.
        # Inset layouts retain large wide illustrations (e.g. pepper) this way.
        import math
        layer_columns=math.ceil(len(layer['notes'])/math.ceil(len(layer['notes'])/columns)) if inset else columns
        column_width=width/layer_columns
        category_top=y
        y,heading=text(layer['label'],left,y,10,width-22,serif=True,override_ink=ink_overrides.get('headings',{}).get(layer['label']))
        heading_check=checks[-1]
        heading_right=max(bounds[2] for bounds in heading)/u
        rule_y=(category_top+(y-category_top)/2)*u
        rule=[round((heading_right+6)*u),round(rule_y),round((right if inset else 352)*u),round(rule_y)]
        if rule[0]>=rule[2]:raise ValueError('Category heading leaves no forward rule space')
        rule_mask=Image.new('L',canvas.size)
        ImageDraw.Draw(rule_mask).line(tuple(rule),fill=255,width=max(1,round(u/2)))
        checks.append(uniform_ink.add(rule_mask,threshold=3))
        headings.append({'label':layer['label'],'bounds':heading,'rule_bounds':rule,'font':'serif'})
        y+=2 if compact or inset else 5
        for offset in range(0,len(layer['notes']),layer_columns):
            row_bottom=y
            for column,note in enumerate(layer['notes'][offset:offset+layer_columns]):
                x=left+column*column_width
                if note.get('illustration_kind') == 'text_only' and descriptions.get('card_kind') == 'product_details':
                    end,label=text(note['label'],x,y,label_size,column_width-cell_gap,serif=True,centered=True,override_ink=ink_overrides.get('notes',{}).get(note['id']))
                    row_bottom=max(row_bottom,end)
                    positions.append({'id':note['id'],'label':note['label'],'tier':layer['label'],'illustration_kind':'text_only','icon_box':None,'reflection_box':None,'text_bounds':label,'description':descriptions['notes'][note['id']]['text'],'description_rendered':False})
                    continue
                icon=icons[note['id']].copy()
                icon.thumbnail((round((column_width-cell_gap)*u),round(icon_height*u)),Image.Resampling.LANCZOS)
                scaled_size=list(icon.size)
                visible_bounds=icon.getchannel('A').point(lambda alpha:255 if alpha>20 else 0).getbbox()
                if not visible_bounds:raise ValueError('Ingredient has no visible alpha support: '+note['id'])
                icon=icon.crop(visible_bounds)
                ix=round((x+(column_width-cell_gap-icon.width/u)/2)*u)
                iy=round((y+icon_height-icon.height/u)*u)
                icon_box=[ix,iy,ix+icon.width,iy+icon.height]
                canvas.alpha_composite(icon,(ix,iy))
                reflection=_reflection(icon)
                rh=reflection.height
                reflection_y=iy+icon.height
                if reflection_y+reflection.height>bottom*u:raise ValueError('Ingredient reflection overflows square')
                canvas.alpha_composite(reflection,(ix,reflection_y))
                end,label=text(note['label'],x,(y+2 if advisory_dense else (iy+icon.height)/u+2),label_size,column_width-cell_gap,serif=True,centered=True,override_ink=ink_overrides.get('notes',{}).get(note['id']))
                row_bottom=max(row_bottom,end,(reflection_y+(reflection.height if inset else round(scaled_size[1]*.60)))/u)
                positions.append({'id':note['id'],'label':note['label'],'tier':layer['label'],
                    'description':descriptions['notes'][note['id']]['text'],'description_rendered':False,
                    'icon_box':icon_box,'visible_alpha_threshold':20,'scaled_icon_size_before_visible_trim':scaled_size,'visible_alpha_crop':list(visible_bounds),'reflection_box':[ix,reflection_y,ix+reflection.width,reflection_y+reflection.height],
                    'label_overlaps_ingredient_art':advisory_dense,'reflection_opacity_max':.48,'reflection_method':'uncompressed vertical flip, 60-percent crop, progressive alpha fade, zero-gap contact','text_bounds':label})
            y=row_bottom+(1 if inset and dense else (4 if dense else 6))
        y+=8 if inset else 12
    if six_slots:
        from fixed_card_logo import place_card_logo
        mark=c.logo_image(logo_path,'#000000');mark.thumbnail((round(.15*canvas.width),round(.15*canvas.width)),Image.Resampling.LANCZOS)
        art=[box for item in positions for box in (item.get('icon_box'),item.get('reflection_box')) if box]
        logo_placement,logo_check,logo_preview,logo_mark=place_card_logo(canvas,uniform_ink,mark,
            protected_boxes=[protected_box] if protected_box else [],art_boxes=art,edge_padding_ratio=edge_padding_ratio or .065)
        belle=logo_placement['visible_bounds'];checks.append(logo_check)
    uniform_receipt=uniform_ink.paint(canvas)
    logo_ink=uniform_receipt['ink']
    for heading in headings:heading['ink']=logo_ink
    return {'canvas':list(canvas.size),'edge_padding_ratio':edge_padding_ratio,'safe_inset_px':round(inset*u) if inset else None,'notes':positions,'note_count':len(positions),'complete_list':True,
        'identity_layout':{'rendered':False,'order':[],'name_bounds':None,'subtitle_bounds':None,'brand_bounds':None},
        'identity_metadata':{'name':title,'brand_and_variant':subtitle},
        'brand_logo':None,'belle_house_bounds':belle,'belle_house_ink':logo_ink,
        'group_headings':headings,'sensory_bounds':[],'text_bounds':text_boxes,
        'visual_content':['belle_house_logo','verified_group_headings','ingredient_illustrations','ingredient_reflections','note_names'],
        'omitted_visual_content':['perfume_brand_logo','perfume_name','variant','summary','note_descriptions'],
        'spacing':{'mode':'reference_ingredient_grid','layout':'square-continuous-photo','columns':columns,'category_gap_at_360':8 if inset else 12,'label_alignment':'center',
                   'ingredient_order':['illustration','reflection','label'],'icon_height_at_360':icon_height},
        'type_floors_at_360':{'label':8 if columns==4 or compact else 9},'type_floor_basis':'User-directed image-first ingredient grid; descriptors retained in metadata only; dense four-column lists retain all names at 8px minimum.',
        'mobile_type_px_at_360':{'label':label_size,'description':None,'group':10,'name':None,'subtitle':None,'summary':None},
        **({'logo_placement':logo_placement,'_logo_preview':logo_preview,'_logo_mark':logo_mark} if six_slots else {}),
        'contrast_checks':checks,'text_ink':logo_ink,'uniform_ink':uniform_receipt,'tint':None,'footer':None},canvas

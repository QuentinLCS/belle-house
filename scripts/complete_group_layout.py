"""Opt-in planning thumbnails of complete groups already present in one authentic original."""
import hashlib, json, math
from pathlib import Path
from PIL import Image, ImageOps
from authentic_layout import contract_source as original_source, crop_source, draw

REVISION = 'full-product-framing-r7-authentic-complete-group'
PROFILE = 'framing-direct-reference-r8-authentic-complete-group'
PARTS = {'complete_handbag': ['body', 'all_attached_handles_and_straps', 'contact'],
         'bottle_closed_box': ['bottle', 'closed_matching_box', 'contact']}


def contract_source(d, contract_path, root):
    from image_crop_guide import sha
    from fourth_packaging_fallback import requested
    root = Path(root).resolve()
    source = original_source(d, contract_path, root)
    group = d.get('framing_complete_group')
    if not isinstance(group, dict) or set(group) != {'kind', 'review'} or group['kind'] not in PARTS:
        raise ValueError('Complete-group pilot requires explicit group kind and independent crop review')
    kind = group['kind']
    if kind == 'complete_handbag':
        if d.get('product_type') != 'handbag' or d.get('packaging_visible') is not False:
            raise ValueError('Complete handbag group requires an unboxed handbag')
    else:
        if (d.get('product_type', 'perfume') != 'perfume' or d.get('role') != 'studio_alt'
                or requested(d) or d.get('packaging_visible') is not True):
            raise ValueError('Bottle-box group requires authentic closed-box fourth')
        packaging = d.get('packaging_evidence') or {}
        if packaging.get('packaging_state') != 'closed_assembled' or packaging.get('bottle_position') != 'outside_beside':
            raise ValueError('Bottle must be outside beside authentic fully closed packaging')
        from fourth_closed_box_qa import validate_references, _file
        report = json.loads(_file(Path(root), packaging.get('closed_reference_review')).read_text())
        refs = validate_references(Path(root), {'contract': d, 'contract_path': str(contract_path)}, report)
        if source['sha256'] not in [x['reference']['sha256'] for x in refs]:
            raise ValueError('Complete-group original must be an authenticated closed-box review reference')
    review = group['review']; base = Path(contract_path).resolve().parent
    if not isinstance(review, dict) or set(review) != {'path', 'sha256'}:
        raise ValueError('Complete-group review requires exact path and hash')
    path = (base / review['path']).resolve()
    if not path.is_relative_to(Path(root).resolve()) or not path.is_file() or sha(path) != review['sha256']:
        raise ValueError('Complete-group review missing, outside project or changed')
    report = json.loads(path.read_text())
    if (report.get('revision') != 'authentic-complete-group-review-r1' or report.get('outcome') != 'pass'
            or report.get('native_inspected') is not True or report.get('whole_group_visible') is not True
            or report.get('original_margin_visible') is not True
            or report.get('source_sha256') != source['sha256']
            or report.get('crop_box_pixels') != source['complete_product_box']
            or report.get('included_parts') != PARTS[kind]
            or not isinstance(report.get('observation'), str) or len(report['observation'].strip()) < 40):
        raise ValueError('Independent review must bind complete authentic group, exact crop and original margins')
    return source, dict(group, review={'path': str(path.relative_to(root)), 'sha256': review['sha256']})


def metadata(width, height, kind, target, source, group, root):
    from target_framing import metadata as target_metadata
    if not isinstance(group, dict) or group.get('kind') not in PARTS:
        raise ValueError('Unsupported authentic complete group')
    if (kind == 'handbag') != (group['kind'] == 'complete_handbag') or kind not in ('handbag', 'perfume'):
        raise ValueError('Authentic group and product category differ')
    # Ordinary region first; perfume card feasibility is checked on the actual thumbnail
    # with r106 genuine contained squares, never the historical full-height assumption.
    data = target_metadata(width, height, 'handbag', target, root)
    with Image.open(Path(root) / source['path']) as original:
        if 'A' in original.getbands() or 'transparency' in original.info:
            raise ValueError('Complete-group pilot requires opaque authentic original pixels')
    crop, size, bg, deviation = crop_source(source, root)
    envelope = (math.floor(target['width_fraction'] * width), math.floor(target['height_fraction'] * height))
    if min(envelope) < 1 or crop.width < envelope[0] or crop.height < envelope[1]:
        raise ValueError('Complete-group thumbnail must not upscale authentic original crop')
    thumb = ImageOps.contain(crop, envelope, Image.Resampling.LANCZOS)
    x = (width - thumb.width) // 2; y = (height - thumb.height) // 2
    placed = [x, y, x + thumb.width, y + thumb.height]
    norm = [v / a for v, a in zip(placed, [width, height, width, height])]
    from export_media import geometry
    for profile in json.loads((Path(root) / 'config/export-profiles.json').read_text())['profiles'].values():
        geometry((width, height), profile['size'], protected=norm, subject_box=norm, mode='crop')
    cards = {}
    if kind == 'perfume':
        from complete_card_family import choose_crop
        from scent_card_geometry import side_geometry, surround_zones
        for design, check in [('square-blur-r1', side_geometry), ('square-surround-r1', surround_zones)]:
            rect = choose_crop((width, height), placed, placed, design, policy='contained-square-r1')
            side = rect[2] - rect[0]
            check(side, [v - rect[i % 2] for i, v in enumerate(placed)])
            cards[design] = rect
    data.update(revision=REVISION, product_type=kind, layout_source=dict(source), complete_group=dict(group),
                source_native_size=size, source_crop_size=list(crop.size),
                source_crop_rgb_sha256=hashlib.sha256(crop.tobytes()).hexdigest(), thumbnail_size=list(thumb.size),
                thumbnail_rgb_sha256=hashlib.sha256(thumb.tobytes()).hexdigest(), placed_rectangle=placed,
                placed_rectangle_normalized=norm, resample_filter='Pillow.Image.Resampling.LANCZOS',
                resize_policy='ImageOps.contain; integer envelope floor; centered integer paste floor',
                proportional_scale=[thumb.width/crop.width, thumb.height/crop.height],
                scale_quantization='aspect preserved within one raster pixel; no stretching beyond contain resize',
                diagram_background_rgb=bg, crop_margin_screen={'ring_px': 3, 'max_channel_deviation': deviation, 'tolerance': 24},
                card_crop_policy='contained-square-r1' if kind == 'perfume' else None, card_crops=cards,
                layout_authority='planning size and position only; full authentic original remains identity authority',
                guidance='Use the sourced complete-group diagram as base layout; retain shown size/location, replace planning background with creative scene and relight. Never render annotations.')
    return data

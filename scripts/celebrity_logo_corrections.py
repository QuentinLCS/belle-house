"""Exact logo-only repair of an already delivered celebrity composition.

Preserves historical portrait approval; grants no new whole-card or usage QA.
Called only by the desktop historical replacement path, never an uploader.
"""
from copy import deepcopy
from datetime import datetime
from pathlib import Path
from PIL import Image, ImageChops

PROOF_KIND = 'celebrity-logo-only-r77'
ATTESTATION_REVISION = 'independent-celebrity-logo-attestation-r77'


def _one(rows, key, value):
    found = [r for r in rows if r.get(key) == value]
    if len(found) != 1:
        raise ValueError('Celebrity evidence must identify exactly one ' + key)
    return found[0]


def _image(path):
    with Image.open(path) as im:
        return im.convert('RGBA')


def _bounds(value, size):
    if (not isinstance(value, list) or len(value) != 4 or any(type(x) is not int for x in value)
            or not 0 <= value[0] < value[2] <= size[0]
            or not 0 <= value[1] < value[3] <= size[1]):
        raise ValueError('Celebrity logo requires exact integer visible bounds')
    return value


def validate_pixels(store, e):
    from historical_logo_corrections import pinned, read, _export, _same
    from export_media import image_crop_frame, require_full_frame
    from layout_spacing import safe_bounds
    root = store.root; old = e['old']; proof = e['celebrity_proof']
    before_manifest = read(root, e['old_manifest']); after_manifest = read(root, e['new_manifest'])
    before = _export(before_manifest, old['sha256']); after = _export(after_manifest, e['output']['sha256'])
    source = pinned(root, e['source']); source_sha = e['source']['sha256']
    if (before.get('asset_id') != 'celebrity' or after.get('asset_id') != 'celebrity'
            or before['source_sha256'] != source_sha or after['source_sha256'] != source_sha
            or (root/Path(before['source'])).resolve() != source or (root/Path(after['source'])).resolve() != source
            or any(before.get(k) != after.get(k) for k in ('geometry', 'profile', 'source_info', 'background', 'context'))):
        raise ValueError('Celebrity correction changed portrait source, crop or composition context')
    archive = read(root, e['archive_review']); asset = _one(archive.get('assets', []), 'id', old['asset_id'])
    slot = old['slot'].removeprefix('library:')
    if (asset.get('role') != 'celebrity' or slot != 'celebrity:'+before['profile']
            or asset.get('export_profile') != before['profile'] or asset.get('sha256') != old['sha256']
            or asset.get('master_sha256') != source_sha
            or (root/asset.get('export_manifest', '')).resolve() != pinned(root, e['old_manifest'])):
        raise ValueError('Archived celebrity asset does not authenticate original source/export identity')
    import delivered_bytes
    original_content = delivered_bytes.verified(root, asset['path'], old['sha256'])  # a removed delivered copy reads from Drive
    original = (root/asset['path']).resolve()  # the recorded path: what every receipt below binds
    # The corrected card itself may be a removed delivered copy too: keep its recorded path, read its content.
    output_content = delivered_bytes.verified(root, e['output'].get('path', ''), e['output'].get('sha256'))
    output = (root/e['output']['path']).resolve()
    if (output.suffix.lower() != '.png' or not output.is_relative_to((root/'outputs').resolve())
            or before.get('filename') != Path(asset['path']).name or after.get('filename') != output.name):
        raise ValueError('Celebrity replacement must be the exact named local finished PNG')
    old_layout = read(root, proof['old_layout']); new_layout = read(root, proof['new_layout'])
    before_layout = _one(old_layout.get('layouts', []), 'profile', before['profile'])
    after_layout = _one(new_layout.get('layouts', []), 'profile', before['profile'])
    if any(old_layout.get(k) != new_layout.get(k) for k in ('bottle_sha256', 'logo_sha256', 'context')):
        raise ValueError('Celebrity identity layers or context changed')
    archive_layout = asset.get('celebrity_layout_receipt') or asset.get('layout_receipt')
    if not archive_layout or (root/archive_layout).resolve() != pinned(root, proof['old_layout']):
        raise ValueError('Celebrity original layout is not bound to archived asset')
    relocation = after_layout.get('logo_relocation', {})
    for field, descriptor in [('original_layout_receipt', proof['old_layout']),
                              ('source_replay_proof', proof['original_replay_proof']),
                              ('portrait_quality_receipt', proof['original_portrait_quality']),
                              ('portrait_fit_receipt', proof['original_portrait_fit'])]:
        if (relocation.get(field+'_sha256') != descriptor['sha256']
                or (root/relocation.get(field, '')).resolve() != pinned(root, descriptor)):
            raise ValueError('Celebrity relocation evidence binding changed: '+field)
    if (relocation.get('revision') != PROOF_KIND or relocation.get('original_source_sha256') != old['sha256']
            or (root/relocation.get('original_source', '')).resolve() != original):
        raise ValueError('Celebrity relocation does not bind original composed bytes')
    # Copy historical portrait gates exactly; this does not create fresh fit QA.
    for kind in ('quality', 'fit'):
        descriptor = proof['original_portrait_'+kind]
        historical = read(root, descriptor); read(root, proof['new_portrait_'+kind])
        visual = historical.get('visual_review', historical)
        if (proof['new_portrait_'+kind]['sha256'] != descriptor['sha256']
                or historical.get('status') != 'passed' or visual.get('status') != 'passed'
                or visual.get('source_sha256') != source_sha):
            raise ValueError('Historical portrait '+kind+' changed or lacks passed source binding')
        archive_receipt = asset.get('portrait_'+kind+'_receipt')
        if archive_receipt:
            if (root/archive_receipt).resolve() != pinned(root, descriptor):
                raise ValueError('Portrait '+kind+' receipt differs from archived asset')
        elif asset.get('portrait_'+kind) != visual:
            raise ValueError('Portrait '+kind+' observations differ from archived asset')
        if kind == 'quality' and historical.get('crops', {}).get(before['profile']) != before['geometry']:
            raise ValueError('Historical portrait quality does not cover exact original crop')
    original_replay = read(root, proof['original_replay_proof'])
    if (original_replay.get('source_sha256') != old['sha256']
            or original_replay.get('manifest_sha256') != e['old_manifest']['sha256']
            or (root/original_replay.get('source', '')).resolve() != original
            or (root/original_replay.get('manifest', '')).resolve() != pinned(root, e['old_manifest'])
            or original_replay.get('profile') != before['profile']
            or original_replay.get('files', {}).get('logo.png') != proof['original_logo']):
        raise ValueError('Celebrity original replay proof is stale or mismatched')
    old_overlay = _image(pinned(root, before['overlay'])); new_overlay = _image(pinned(root, after['overlay']))
    clean = _image(pinned(root, proof['clean_overlay'])); logo = _image(pinned(root, proof['original_logo']))
    attestation = read(root, proof['original_logo_attestation'])
    if (attestation.get('revision') != ATTESTATION_REVISION or attestation.get('independent') is not True
            or not attestation.get('reviewer') or attestation.get('status') != 'passed'
            or attestation.get('logo_only') is not True or attestation.get('authentic_belle_house_mark') is not True
            or attestation.get('source_based_logo_removal') is not True
            or attestation.get('old_sha256') != old['sha256']
            or attestation.get('old_overlay_sha256') != before['overlay']['sha256']
            or any(attestation.get(k) != proof[k] for k in ('original_logo', 'clean_overlay', 'original_replay_proof'))):
        raise ValueError('Independent authentic celebrity logo/removal attestation missing or stale')
    canonical = pinned(root, attestation['canonical_logo'])
    if (canonical != (root/'assets/brand/belle-house-logo-black-transparent.png').resolve()
            or attestation['canonical_logo']['sha256'] != old_layout.get('logo_sha256')):
        raise ValueError('Celebrity logo attestation uses a different canonical source')
    with Image.open(source) as im:
        require_full_frame(before['geometry'], im.size, media_kind='image')
    frame = image_crop_frame(source, before['geometry'])
    if any(im.size != frame.size for im in (old_overlay, new_overlay, clean, logo)):
        raise ValueError('Celebrity overlay dimensions differ from original crop')
    old_bounds = logo.getchannel('A').getbbox()
    if not old_bounds or list(old_bounds) != relocation.get('old_logo_bounds') or list(old_bounds) != original_replay.get('logo_bounds'):
        raise ValueError('Celebrity original logo bounds mismatch')
    mark = logo.crop(old_bounds)
    ink = {p[:3] for p in mark.get_flattened_data() if p[3]}
    if len(ink) != 1 or not ink.issubset({(0, 0, 0), (255, 255, 255)}):
        raise ValueError('Celebrity mark must preserve plain original black/white ink')
    new_bounds = _bounds(relocation.get('new_logo_bounds'), frame.size)
    if (new_bounds[2]-new_bounds[0], new_bounds[3]-new_bounds[1]) != mark.size:
        raise ValueError('Celebrity original logo dimensions changed')
    safe = safe_bounds(frame.size, story=before['profile'] == 'story')
    if new_bounds[0] < safe[0] or new_bounds[1] < safe[1] or new_bounds[2] > safe[2] or new_bounds[3] > safe[3]:
        raise ValueError('Celebrity relocated mark violates safe bounds')
    # Historical receipts without an anchor retain their exact reviewed-bounds path.
    # Explicit fixed-slot receipts must match the shared geometry, not free coordinates.
    placement = after.get('logo_placement')
    if placement is not None:
        from fixed_logo_slots import ANCHORS, photo_logo_overlay
        if not isinstance(placement, dict) or placement.get('anchor') not in ANCHORS:
            raise ValueError('Celebrity fixed placement requires a canonical anchor')
        _, fixed = photo_logo_overlay(mark, frame.size, before['profile'],
                                      anchor=placement['anchor'], preserve_exact_size=True)
        if (new_bounds != fixed['visible_bounds'] or
                placement.get('visible_bounds', new_bounds) != new_bounds):
            raise ValueError('Celebrity fixed placement differs from exact canonical bounds')
    moved = Image.new('RGBA', frame.size); moved.paste(mark, tuple(new_bounds[:2]))
    if not _same(old_overlay, Image.alpha_composite(clean, logo)) or not _same(new_overlay, Image.alpha_composite(clean, moved)):
        raise ValueError('Celebrity full overlay replay changed authentic logo or nonlogo artwork')
    expected_layout = deepcopy(before_layout)
    expected_layout.update(bounds={**before_layout['bounds'], 'logo': new_bounds}, overlay_sha256=after['overlay']['sha256'],
        approved_for_delivery=False, bottle_alignment='original_bottle_frozen_logo_relocated', shared_bottom_px=None,
        original_bottle_alignment=before_layout.get('bottle_alignment'), original_shared_bottom_px=before_layout.get('shared_bottom_px'),
        logo_relocation=relocation)
    if after_layout != expected_layout or before_layout.get('overlay_sha256') != before['overlay']['sha256']:
        raise ValueError('Celebrity nonlogo layout, blur or bounds changed')
    actual_old = _image(original_content).convert('RGB'); actual_new = _image(output_content).convert('RGB')
    if (not _same(actual_old, Image.alpha_composite(frame, old_overlay).convert('RGB'))
            or not _same(actual_new, Image.alpha_composite(frame, new_overlay).convert('RGB'))):
        raise ValueError('Celebrity actual source/export pixel replay failed')
    mask = ImageChops.lighter(logo.getchannel('A'), moved.getchannel('A')).point(lambda x: 255 if x else 0)
    diff = ImageChops.difference(actual_old, actual_new)
    if (not diff.getbbox() or ImageChops.multiply(diff, Image.merge('RGB', (ImageChops.invert(mask),)*3)).getbbox()):
        raise ValueError('Celebrity correction must change only old/new logo alpha pixels')
    export_proof = read(root, proof['export_proof'])
    if (export_proof.get('old_sha256') != old['sha256'] or export_proof.get('sha256') != e['output']['sha256']
            or export_proof.get('portrait_source_sha256') != source_sha
            or (root/export_proof.get('portrait_source', '')).resolve() != source
            or export_proof.get('geometry') != before['geometry']
            or export_proof.get('export_manifest_sha256') != e['new_manifest']['sha256']
            or export_proof.get('layout_receipt_sha256') != proof['new_layout']['sha256']
            or export_proof.get('new_overlay_sha256') != after['overlay']['sha256']):
        raise ValueError('Celebrity final source-export proof is stale')
    review = read(root, e['independent_review'])
    if (review.get('scope') != 'logo_only' or review.get('independent') is not True
            or not review.get('reviewer') or review.get('status') != 'passed'
            or review.get('old_sha256') != old['sha256'] or review.get('new_sha256') != e['output']['sha256']
            or review.get('source_sha256') != source_sha
            or review.get('new_manifest_sha256') != e['new_manifest']['sha256']
            or review.get('placement') != {'visible_bounds': new_bounds}
            or review.get('evidence', {}).get('actual_export_proof') != proof['export_proof']
            or any(review.get(k) is not True for k in ('source_and_crop_unchanged', 'outside_logo_pixels_unchanged',
                'authentic_logo_size_ink_preserved', 'native_inspected', 'mobile_inspected',
                'logo_clear_of_product', 'logo_clear_space_passed'))
            or review.get('mobile_width_px') != 360 or len(review.get('observation', '').strip()) < 30
            or review.get('whole_card_qa_passed') is not False or review.get('delivery_approval') is not False):
        raise ValueError('Independent exact celebrity native/mobile logo-only QA missing or stale')
    if datetime.fromisoformat(review.get('checked_at', '')).tzinfo is None:
        raise ValueError('Celebrity independent QA time must be timezone aware')
    return output

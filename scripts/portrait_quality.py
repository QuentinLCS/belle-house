"""Source/crop quality gate. Pixel counts never substitute for visual inspection."""
from pathlib import Path
import json
from PIL import Image, ImageOps
from export_media import geometry, sha, profile_target

CHECKS=('native_face_detail','no_compression_damage','no_motion_blur','no_artificial_upscale','all_crops_inspected')

def crops_digest(crops):
    """Identity of the exact crops a reviewer inspected (box and output size per profile)."""
    import hashlib
    value={n:[g['crop_box_pixels'],g['output_size']] for n,g in sorted(crops.items())}
    return hashlib.sha256(json.dumps(value,sort_keys=True).encode()).hexdigest()


def asset_matches(root, asset, source_hash, crops=None):
    try:
        receipt=json.loads((Path(root)/asset['export_manifest']).read_text())
        entries=[e for e in receipt['exports'] if e.get('output_sha256')==asset['file']['sha256']]
        if not (len(entries)==1 and entries[0].get('source_sha256')==source_hash and not entries[0]['geometry'].get('upscaled')):return False
        profile=entries[0].get('profile',asset.get('export_profile'))
        # When the inspected crop for this profile is known, the export must use exactly it.
        if crops and profile in crops and entries[0]['geometry'].get('crop_box_pixels')!=crops[profile]['crop_box_pixels']:return False
        return True
    except (OSError,ValueError,KeyError,TypeError):return False


def fit_receipt(root, asset):
    """portrait-fit.json written next to a composition (newer cards), or None for older ones."""
    try:manifest=(Path(root)/asset['export_manifest']).resolve()
    except (KeyError,TypeError):return None
    for folder in list(manifest.parents)[:3]:
        candidate=folder/'portrait-fit.json'
        if candidate.is_file():
            try:return json.loads(candidate.read_text())
            except ValueError:return {'status':'blocked','issues':['Unreadable portrait-fit receipt.']}
    return None

def assess(source, portrait, review, profiles, require_crop_binding=False):
    # `reasons` are structured codes for callers; `issues` stay human-readable.
    source=Path(source);issues=[];crops={};reasons=[]
    if not source.is_file():return {'status':'blocked','issues':['Original portrait is missing.'],'reasons':['missing_source']}
    digest=sha(source)
    with Image.open(source) as im:size=list(ImageOps.exif_transpose(im).size)
    selected=portrait.get('profiles',[n for n,p in profiles.items() if not p.get('optional')])
    if not selected or any(n not in profiles for n in selected):
        return {'status':'blocked','issues':['Invalid portrait export profiles.'],'reasons':['invalid_profiles']}
    for name in selected:
        profile=profiles[name]
        try:
            target=profile_target(portrait,name,profiles)
            g=geometry(size,target,portrait.get('protected_box',[0,0,1,1]),portrait.get('focal_point',[.5,.5]),'crop')
            crops[name]=g
            # Report the requested (possibly reduced) target, not the default canvas.
            if g['upscaled']:issues.append(f'{name}: native crop {g["native_content_size"]} cannot fill {target} without enlargement.');reasons.append('crop_too_small')
        except ValueError as exc:issues.append(f'{name}: {exc}');reasons.append('invalid_profiles')
    review=review or {}
    current=crops_digest(crops) if len(crops)==len(selected) else None
    if review.get('crops_digest') and review['crops_digest']!=current:
        issues.append('Crops changed since inspection (focal point, bounds, size or profiles); inspect the new crops.');reasons.append('crops_changed')
    elif require_crop_binding and not review.get('crops_digest'):
        issues.append('Record crops_digest of the inspected crops (from this check) in the portrait review.');reasons.append('inspection_pending')
    if review.get('source_sha256')!=digest:issues.append('Visual inspection must bind this exact original file.');reasons.append('inspection_pending')
    if review.get('status')!='passed' or not review.get('checked_at') or not review.get('notes') or not all(review.get(k) is True for k in CHECKS):
        issues.append('Inspect face detail, compression, blur, authenticity of native detail and every intended crop before use.');reasons.append('inspection_pending')
    return {'status':'passed' if not issues else 'blocked','source_sha256':digest,'native_size':size,'crops':crops,'crops_digest':current,'issues':issues,'reasons':sorted(set(reasons)),'visual_review':review}


FIT_FIELDS=('palette','wardrobe_expression','setting','lighting','perfume_mood')

def assess_fit(source_hash, context, review):
    """Require a recorded visual judgment, not a resolution-only selection."""
    review=review or {};issues=[]
    if review.get('source_sha256')!=source_hash:
        issues.append('Portrait fit must bind the exact source photograph.')
    # Revisions are stored as numbers in some files and strings in others; compare their text.
    if context.get('assessment_revision') in (None,'') or str(review.get('assessment_revision'))!=str(context.get('assessment_revision')):
        issues.append('Portrait fit must bind the current scent assessment revision.')
    if review.get('status')!='passed' or not review.get('checked_at'):
        issues.append('Record completed visual portrait-fit inspection.')
    if any(not isinstance(review.get(k),str) or not review[k].strip() for k in FIT_FIELDS):
        issues.append('Explain palette, wardrobe/expression, setting, lighting and perfume mood fit.')
    return {'status':'blocked' if issues else 'passed','issues':issues,'visual_review':review}

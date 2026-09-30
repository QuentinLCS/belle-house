"""Source/crop quality gate. Pixel counts never substitute for visual inspection."""
from pathlib import Path
import json
from PIL import Image, ImageOps
from export_media import geometry, sha, profile_target

CHECKS=('native_face_detail','no_compression_damage','no_motion_blur','no_artificial_upscale','all_crops_inspected')

def asset_matches(root, asset, source_hash):
    try:
        receipt=json.loads((Path(root)/asset['export_manifest']).read_text())
        entries=[e for e in receipt['exports'] if e.get('output_sha256')==asset['file']['sha256']]
        return len(entries)==1 and entries[0].get('source_sha256')==source_hash and not entries[0]['geometry'].get('upscaled')
    except (OSError,ValueError,KeyError,TypeError):return False

def assess(source, portrait, review, profiles):
    source=Path(source);issues=[];crops={}
    if not source.is_file():return {'status':'blocked','issues':['Original portrait is missing.']}
    digest=sha(source)
    with Image.open(source) as im:size=list(ImageOps.exif_transpose(im).size)
    selected=portrait.get('profiles',[n for n,p in profiles.items() if not p.get('optional')])
    if not selected or any(n not in profiles for n in selected):
        return {'status':'blocked','issues':['Invalid portrait export profiles.']}
    for name in selected:
        profile=profiles[name]
        try:
            target=profile_target(portrait,name,profiles)
            g=geometry(size,target,portrait.get('protected_box',[0,0,1,1]),portrait.get('focal_point',[.5,.5]),'crop')
            crops[name]=g
            if g['upscaled']:issues.append(f'{name}: native crop {g["native_content_size"]} cannot fill {profile["size"]} without enlargement.')
        except ValueError as exc:issues.append(f'{name}: {exc}')
    review=review or {}
    if review.get('source_sha256')!=digest:issues.append('Visual inspection must bind this exact original file.')
    if review.get('status')!='passed' or not review.get('checked_at') or not review.get('notes') or not all(review.get(k) is True for k in CHECKS):
        issues.append('Inspect face detail, compression, blur, authenticity of native detail and every intended crop before use.')
    return {'status':'passed' if not issues else 'blocked','source_sha256':digest,'native_size':size,'crops':crops,'issues':issues,'visual_review':review}


FIT_FIELDS=('palette','wardrobe_expression','setting','lighting','perfume_mood')

def assess_fit(source_hash, context, review):
    """Require a recorded visual judgment, not a resolution-only selection."""
    review=review or {};issues=[]
    if review.get('source_sha256')!=source_hash:
        issues.append('Portrait fit must bind the exact source photograph.')
    if not context.get('assessment_revision') or review.get('assessment_revision')!=context.get('assessment_revision'):
        issues.append('Portrait fit must bind the current scent assessment revision.')
    if review.get('status')!='passed' or not review.get('checked_at'):
        issues.append('Record completed visual portrait-fit inspection.')
    if any(not isinstance(review.get(k),str) or not review[k].strip() for k in FIT_FIELDS):
        issues.append('Explain palette, wardrobe/expression, setting, lighting and perfume mood fit.')
    return {'status':'blocked' if issues else 'passed','issues':issues,'visual_review':review}

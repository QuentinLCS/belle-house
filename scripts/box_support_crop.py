"""Explicit ordinary-photo support cropping with an authenticated intact bottle/box."""
import hashlib,json,math
from datetime import datetime
from pathlib import Path

REVISION='box-support-crop-r1'

def validate(item, chain, source, meta, root):
    from media_qa import advisory_enabled
    from export_media import require_box_centering_source
    root=Path(root).resolve();source=Path(source).resolve()
    if (meta.get('kind')!='image' or item.get('campaign_image_role')!='studio_alt'
            or item.get('allow_peripheral_crop') is not True or item.get('center_protected_union') is not True
            or item.get('allow_subject_crop_advisory') or not item.get('bottle_scale_policy')):
        raise ValueError('Box support cropping requires ordinary measured bottle-and-box prominence and strict product containment')
    if not advisory_enabled(json.loads((root/'config/workflow.json').read_text())):
        raise ValueError('Box support cropping requires live advisory authorization')
    require_box_centering_source(chain)
    evidence=item.get('box_support_crop') or {}
    descriptor=evidence.get('measurement_report') or {}
    path=(root/descriptor.get('path','')).resolve()
    if (evidence.get('revision')!=REVISION or not path.is_relative_to(root) or not path.is_file()
            or hashlib.sha256(path.read_bytes()).hexdigest()!=descriptor.get('sha256')):
        raise ValueError('Box support cropping needs exact independently published measurement bytes')
    report=json.loads(path.read_text());size=list(meta['size'])
    if (report.get('independent_review') is not True or not report.get('reviewer')
            or report.get('job')!=chain.get('job') or report.get('role')!='studio_alt'
            or (root/report.get('master','')).resolve()!=source
            or report.get('master_sha256')!=hashlib.sha256(source.read_bytes()).hexdigest()
            or report.get('source_size')!=size):
        raise ValueError('Box support measurement source scope differs')
    try:
        if not datetime.fromisoformat(report['checked_at']).tzinfo:raise ValueError()
    except (KeyError,TypeError,ValueError):raise ValueError('Box support measurement requires an independent timestamp')
    bottle=report.get('subject_box_native');box=report.get('packaging_box_native');support=report.get('protected_box_native')
    for b in (bottle,box,support):
        if (not isinstance(b,list) or len(b)!=4 or any(type(v) not in (int,float) or not math.isfinite(v) for v in b)
                or not (0<=b[0]<b[2]<=size[0] and 0<=b[1]<b[3]<=size[1])):
            raise ValueError('Actual complete bottle, carton and full visible support measurements required')
    union=[min(bottle[0],box[0]),min(bottle[1],box[1]),max(bottle[2],box[2]),max(bottle[3],box[3])]
    if not(support[0]<=union[0] and support[1]<=union[1] and support[2]>=union[2] and support[3]>=union[3]):
        raise ValueError('Original measured support union excludes bottle or carton')
    norm=lambda b:[v/size[i%2] for i,v in enumerate(b)]
    if item.get('subject_box')!=norm(bottle) or item.get('protected_box')!=norm(support):
        raise ValueError('Export changed independently measured bottle or original support bounds')
    return norm(union)

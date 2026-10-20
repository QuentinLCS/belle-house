#!/usr/bin/env python3
"""Local multi-format image/video exports. No model, network or review-state writes."""
import argparse
import hashlib
import json
import math
import re
import shutil
import subprocess
import tempfile
from pathlib import Path
from PIL import Image, ImageOps

ROOT = Path(__file__).resolve().parents[1]
PROFILES = ROOT / 'config/export-profiles.json'


def sha(path):
    h = hashlib.sha256()
    with Path(path).open('rb') as f:
        for block in iter(lambda: f.read(1024 * 1024), b''):
            h.update(block)
    return h.hexdigest()


def _image_probe(path):
    with Image.open(path) as im:
        if getattr(im, 'n_frames', 1) > 1:
            raise ValueError('Animated images need an explicit video conversion first')
        return {'kind': 'image', 'size': list(ImageOps.exif_transpose(im).size)}


def probe(path):
    try:
        # Pure native measurement only; eligibility and actual source SHA checks
        # remain with each caller. Videos and unknown suffixes retain cold probes.
        if Path(path).suffix.lower() not in {'.png','.jpg','.jpeg','.webp','.tif','.tiff','.bmp','.gif'}:
            return _image_probe(path)
        from scene_proof_cache import verified_replay, fresh_sha
        from PIL import __version__ as pillow_version, _imaging
        actual = Path(path).resolve()
        def dependencies():
            return {str(p.resolve()): fresh_sha(p) for p in
                    (actual, Path(__file__), Path(ImageOps.__file__),
                     Path(Image.__file__), Path(_imaging.__file__))}
        return verified_replay({'native_image_probe':str(actual), 'pillow':pillow_version},
                               dependencies, lambda: _image_probe(actual))
    except (OSError, SyntaxError):
        pass
    r = subprocess.run(['ffprobe', '-v', 'error', '-show_streams', '-show_format', '-of', 'json', str(path)], capture_output=True, text=True, check=True)
    data = json.loads(r.stdout)
    v = next(s for s in data['streams'] if s['codec_type'] == 'video')
    rotation = int(v.get('tags', {}).get('rotate', 0))
    for side in v.get('side_data_list', []):
        rotation = int(side.get('rotation', rotation))
    if rotation % 360 or v.get('sample_aspect_ratio', '1:1') not in ('1:1', '0:1', 'N/A'):
        raise ValueError('Normalize video rotation/non-square pixels before exporting')
    return {'kind': 'video', 'size': [v['width'], v['height']],
            'duration': float(v.get('duration') or data['format']['duration']),
            'audio': any(s['codec_type'] == 'audio' for s in data['streams'])}


def advisory_crop_enabled():
    from media_qa import advisory_enabled
    return advisory_enabled(json.loads((ROOT/'config/workflow.json').read_text()))


def photo_scale_receipt(source_size, subject_box, geom, policy, *, allow_advisory=False):
    """Retain real visual scale failures only under explicit live crop authorization."""
    from bottle_scale_qa import require_prominence, VisualScaleDefect
    try:
        return require_prominence(source_size, subject_box, geom, policy)
    except VisualScaleDefect as exc:
        if allow_advisory is not True or not advisory_crop_enabled():
            raise
        require_full_frame(geom, source_size, media_kind='image')
        # inspect_geometry validates every field before raising VisualScaleDefect.
        sw, sh = source_size
        measured = [v * (sw if i % 2 == 0 else sh) for i, v in enumerate(subject_box)]
        x, y, r, b = geom['crop_box_pixels']
        width = (measured[2] - measured[0]) / (r - x)
        height = (measured[3] - measured[1]) / (b - y)
        return {'revision': policy['revision'], 'passed': False,
                'advisory_visual_failure': True, 'error': str(exc),
                'source_size': list(source_size), 'source_box_pixels': measured,
                'crop_box_pixels': list(geom['crop_box_pixels']),
                'output_size': list(geom['output_size']),
                'width_fraction': width, 'height_fraction': height,
                'prominence_fraction': max(width, height),
                'minimum_fraction': .30 if geom['output_size'][0] / geom['output_size'][1] > 1.25 else .40,
                'basis': 'Measured visual failure retained; independent native/mobile QA required'}


def clipped_subject_edges(crop, subject):
    return [name for name, clipped in zip(('left','top','right','bottom'),
            (subject[0]<crop[0],subject[1]<crop[1],subject[2]>crop[2],subject[3]>crop[3])) if clipped]


def require_box_centering_source(chain):
    """Union framing is for exact-reference perfume packaging, never generic fourth roles."""
    from product_types import product_type
    contract=(chain or {}).get('contract') or {}
    packaging=contract.get('packaging_evidence') or {}
    ref=packaging.get('reference') or {}
    legacy = (packaging.get('required') is True
              and packaging.get('role') in {'matching_closed_retail_box','matching_retail_box','matching_reference_supported_split_cylinder_package'}
              and packaging.get('independent_actual_box_and_bottle_review_required') is True)
    from fourth_packaging_fallback import requested as fallback_requested
    from packaging_arrangement import supported_position
    r5 = (contract.get('revision') == 'scene-contract-r5'
          and contract.get('role') == 'studio_alt'
          and not fallback_requested(contract)
          and contract.get('packaging_visible') is True
          and packaging.get('packaging_state') == 'closed_assembled'
          and supported_position(contract)
          and type(packaging.get('required_packages')) is int
          and packaging.get('required_packages') == 1
          and isinstance(packaging.get('closed_reference_review'), dict))
    if not chain or chain.get('role') != 'studio_alt' or product_type(contract) != 'perfume' or not (legacy or r5):
        raise ValueError('Protected union centering requires an authenticated bottle-and-box studio photo')
    if contract.get('revision') == 'scene-contract-r5' and not r5:
        raise ValueError('Immutable r5 closed-box semantics required')
    if r5:
        from fourth_closed_box_qa import validate_preparation
        validate_preparation(ROOT, ROOT/chain['contract_path'], contract,
                             {'enforce': True, 'revision': 'fourth-closed-box-r1'})
    path=(ROOT/ref.get('path','')).resolve()
    parent=(ROOT/chain.get('contract_path','')).resolve().parent
    if (not path.is_relative_to(ROOT.resolve()) or not path.is_file() or sha(path)!=ref.get('sha256')
            or not ref.get('creator') or not ref.get('permitted_use') or not (ref.get('source_url') or ref.get('url'))
            or not any(x.get('model_input') is True and x.get('sha256')==ref.get('sha256')
                       and (parent/x.get('path','')).resolve()==path for x in contract.get('product_inputs',[]))):
        raise ValueError('Protected union centering requires exact packaging reference bytes as model input')


def validate_r5_union_source_qa(entry, chain, size):
    """Pin actual independent source bounds; never turn advisory prominence into crop permission."""
    descriptor = entry.get('independent_union_source_qa') or {}
    raw = Path(descriptor.get('path', ''))
    path = raw.resolve()
    evidence = (Path.home()/'.codex/task-evidence').resolve()
    if (not path.is_file() or raw.is_symlink() or not (path.is_relative_to(ROOT.resolve()) or path.is_relative_to(evidence))
            or sha(path) != descriptor.get('sha256')):
        raise ValueError('Exact independent union source QA required')
    q = json.loads(path.read_text())
    row = q.get('row') or {}
    verification = row.get('verification') or {}
    reviewer = q.get('reviewer') or ''
    if (not ((isinstance(reviewer, dict) and reviewer.get('independent_of_creator') is True) or (q.get('independent_review') is True and isinstance(reviewer, str) and reviewer.strip()))
            or q.get('master_sha256') != chain.get('master_sha256')
            or q.get('request_sha256') != chain.get('request_sha256')
            or q.get('binding_sha256') != entry['protected_union_binding']['sha256']
            or row.get('job') != chain.get('job') or row.get('role') != 'studio_alt'
            or verification.get('contract_sha256') != chain.get('contract_sha256')
            or verification.get('request_id') != chain.get('request_id')):
        raise ValueError('Independent union QA belongs to another exact source chain')
    inspection = q.get('inspection') or {}
    if not (inspection.get('native_master_opened') is True or (q.get('independent_review') is True and isinstance(q.get('native_mobile_visual_review'), str) and len(q['native_mobile_visual_review']) > 60)):
        raise ValueError('Actual native source inspection required')
    # Both admitted receipt schemas explicitly record actual native/source observations.
    if not (q.get('native_observations') or q.get('identity_observation')):
        raise ValueError('Actual source visual observation required')
    measurement = q.get('measurement') or {}
    box = measurement.get('protected_box')
    subject = measurement.get('subject_box')
    union = measurement.get('whole_product_union')
    tolerance = measurement.get('uncertainty_px', 5)
    if (not isinstance(box, list) or len(box) != 4 or not isinstance(subject, list) or len(subject) != 4
            or not isinstance(union, list) or len(union) != 4
            or type(tolerance) not in (int, float) or tolerance < 0
            or not all(type(v) in (int,float) and math.isfinite(v) for v in box+subject+union)
            or not (0 <= box[0] <= subject[0] < subject[2] <= box[2] <= size[0]
                    and 0 <= box[1] <= subject[1] < subject[3] <= box[3] <= size[1])
            or not (box[0] <= union[0] <= subject[0] < subject[2] <= union[2] <= box[2]
                    and box[1] <= union[1] <= subject[1] < subject[3] <= union[3] <= box[3])):
        raise ValueError('Independent whole union measurement invalid')
    expanded = [box[0]-tolerance, box[1]-tolerance, box[2]+tolerance, box[3]+tolerance]
    crop = entry['geometry']['crop_box_pixels']
    actual_subject = entry['geometry']['subject_centering']['source_box_pixels']
    centering = entry['geometry']['subject_centering'].get('centering_box_pixels')
    if (not isinstance(actual_subject, list) or len(actual_subject) != 4
            or not isinstance(centering, list) or len(centering) != 4
            or not isinstance(crop, list) or len(crop) != 4
            or any(abs(a-b) > 1e-6 for a,b in zip(actual_subject, subject))
            or not centering or any(abs(a-b) > 1e-6 for a,b in zip(centering, expanded))
            or not (crop[0] <= expanded[0] and crop[1] <= expanded[1]
                    and crop[2] >= expanded[2] and crop[3] >= expanded[3])
            or entry['geometry'].get('subject_crop_advisory')
            or entry['geometry'].get('peripheral_crop')):
        raise ValueError('Strict entire measured product/carton/support containment required')
    return expanded


def geometry(size, target, protected=(0, 0, 1, 1), focal=(.5, .5), mode='auto', subject_box=None, allow_peripheral_crop=False, allow_subject_crop_advisory=False, center_protected_union=False, essential_box=None):
    sw, sh = size
    tw, th = target
    if len(protected) != 4 or not all(math.isfinite(x) and 0 <= x <= 1 for x in protected):
        raise ValueError('protected_box must be normalized [left, top, right, bottom]')
    if protected[0] >= protected[2] or protected[1] >= protected[3]:
        raise ValueError('protected_box has no area')
    if len(focal) != 2 or not all(math.isfinite(x) and 0 <= x <= 1 for x in focal):
        raise ValueError('focal_point must be normalized [x, y]')
    if mode not in ('auto', 'crop'):
        raise ValueError('Media must fill the frame: use crop, never a padded canvas')
    if subject_box is not None:
        if (len(subject_box)!=4 or not all(math.isfinite(v) and 0<=v<=1 for v in subject_box) or
                subject_box[0]>=subject_box[2] or subject_box[1]>=subject_box[3]):
            raise ValueError('subject_box must describe the inspected bottle bounds')
        # Center the bottle itself, not the combined asymmetrical prop arrangement.
        focal=((subject_box[0]+subject_box[2])/2, focal[1])
    if allow_peripheral_crop and subject_box is None:
        raise ValueError('Peripheral cropping requires inspected bottle bounds')
    if type(center_protected_union) is not bool or (center_protected_union and (subject_box is None or (allow_peripheral_crop and essential_box is None) or allow_subject_crop_advisory)):
        raise ValueError("Protected union centering requires strict measured bottle and union bounds")
    requested_protected=protected
    if essential_box is not None:
        if (not center_protected_union or not allow_peripheral_crop or allow_subject_crop_advisory
                or not isinstance(essential_box,list) or len(essential_box)!=4
                or any(type(v) not in (int,float) or not math.isfinite(v) for v in essential_box)
                or not (protected[0]<=essential_box[0]<=subject_box[0]<subject_box[2]<=essential_box[2]<=protected[2]
                        and protected[1]<=essential_box[1]<=subject_box[1]<subject_box[3]<=essential_box[3]<=protected[3])):
            raise ValueError('Support crop must retain the complete measured product union within original bounds')
        protected=essential_box
    centering_box = protected if center_protected_union else subject_box
    if center_protected_union:
        if not (protected[0]<=subject_box[0] and protected[1]<=subject_box[1] and protected[2]>=subject_box[2] and protected[3]>=subject_box[3]):
            raise ValueError("Protected union excludes measured bottle")
        focal=((protected[0]+protected[2])/2, focal[1])
    if allow_peripheral_crop and essential_box is None:
        protected=subject_box  # Keep the bottle; decorative edges may leave the frame.
    # Exact target ratio, even native crop dimensions for H.264 chroma alignment.
    g = math.gcd(tw, th)
    rx, ry = tw // g, th // g
    max_width = sw
    if subject_box is not None:
        # A slightly off-centre source can still yield a centred full-frame
        # crop by trimming its longer side. Never clamp and shift the bottle.
        center = focal[0] * sw
        max_width = 2 * min(center, sw-center)
    k = int(min(max_width / rx, sh / ry)) // 2 * 2
    if k < 2:
        raise ValueError('Source too small for this aspect ratio')
    cw, ch = rx * k, ry * k
    x = min(max(round(focal[0] * sw - cw / 2), 0), sw - cw) // 2 * 2
    y = min(max(round(focal[1] * sh - ch / 2), 0), sh - ch) // 2 * 2
    # Preserve the whole protected subject when an otherwise valid crop only
    # needs a vertical adjustment. Horizontal bottle centering stays strict.
    low=max(0, math.ceil((protected[3]*sh-ch)/2)*2)
    high=min(sh-ch, math.floor(protected[1]*sh/2)*2)
    if low<=high:y=min(max(y,low),high)
    safe = (protected[0] * sw >= x and protected[1] * sh >= y and
            protected[2] * sw <= x + cw and protected[3] * sh <= y + ch)
    if subject_box is not None:
        safe = safe and (subject_box[0]*sw >= x and subject_box[1]*sh >= y and
                         subject_box[2]*sw <= x+cw and subject_box[3]*sh <= y+ch)
    tolerance_fallback=False
    if not safe and subject_box is not None:
        # Exact centering may trim just enough width to clip a tall bottle in a
        # wide format. Only then use the existing +/-1% allowance, keeping the
        # widest feasible even crop and the original inspected bounds intact.
        left=min(protected[0],subject_box[0])*sw
        top=min(protected[1],subject_box[1])*sh
        right=max(protected[2],subject_box[2])*sw
        bottom=max(protected[3],subject_box[3])*sh
        center=(centering_box[0]+centering_box[2])*sw/2
        for candidate_k in range(int(min(sw/rx,sh/ry))//2*2, 1, -2):
            width,height=rx*candidate_k,ry*candidate_k
            if width < right-left or height < bottom-top:
                break  # Smaller crops cannot contain the same measured bounds.
            xmin=math.ceil(max(0,right-width,center-.51*width)/2)*2
            xmax=math.floor(min(sw-width,left,center-.49*width)/2)*2
            ymin=math.ceil(max(0,bottom-height)/2)*2
            ymax=math.floor(min(sh-height,top)/2)*2
            if xmin>xmax or ymin>ymax:
                continue
            candidate_x=min(max(round((center-width/2)/2)*2,xmin),xmax)
            candidate_y=min(max(round((focal[1]*sh-height/2)/2)*2,ymin),ymax)
            if abs((center-candidate_x)/width-.5)>.01:
                continue
            x,y,cw,ch=candidate_x,candidate_y,width,height
            safe=True
            tolerance_fallback=True
            break
    # The legacy flag still permits advisory prominence reports downstream;
    # it never authorizes removing parts of the measured product.
    if not safe:
        raise ValueError('Crop would remove protected content; reframe the source or compose a dedicated layout')
    crop = [x, y, x + cw, y + ch]
    result = {'fit': 'crop', 'crop_box_pixels': crop, 'native_content_size': [cw, ch],
            'scaled_content_size': list(target), 'output_size': list(target),
            'offset': [0, 0], 'upscaled': tw / cw > 1.000001,
            'layout_review_required': False,
            'protection_basis': 'Supplied content bounds; no automatic object or text detection'}
    if allow_peripheral_crop:
        result['peripheral_crop']={'allowed':True,'original_arrangement_box':list(requested_protected),
            'arrangement_trimmed':not (requested_protected[0]*sw>=x and requested_protected[1]*sh>=y and
                                      requested_protected[2]*sw<=x+cw and requested_protected[3]*sh<=y+ch)}
    if essential_box is not None:
        result['peripheral_crop']['product_packaging_union_pixels']=[v*(sw if i%2==0 else sh) for i,v in enumerate(essential_box)]
        result['peripheral_crop']['clipped_support_edges']=clipped_subject_edges(crop,[v*(sw if i%2==0 else sh) for i,v in enumerate(requested_protected)])
    if subject_box is not None:
        result['subject_centering']={'source_box_pixels':[subject_box[0]*sw,subject_box[1]*sh,subject_box[2]*sw,subject_box[3]*sh],
                                     'horizontal_target':.5,'tolerance':.01}
        if center_protected_union:
            result['subject_centering'].update(centering_mode='protected_union', centering_box_pixels=[v*(sw if i%2==0 else sh) for i,v in enumerate(protected)])
        if tolerance_fallback and not center_protected_union:
            result['subject_centering'].update(centering_mode='tolerance_fallback',
                horizontal_actual=((subject_box[0]+subject_box[2])*sw/2-x)/cw)
        require_full_frame(result, size, media_kind='image')
    return result


def require_full_frame(g, source_size=None, media_kind=None):
    """Also reject saved legacy/tampered plans before rendering or delivery."""
    if (g.get('fit') != 'crop' or g.get('offset') != [0, 0] or
            g.get('scaled_content_size') != g.get('output_size')):
        raise ValueError('Padded media is forbidden; reframe for an edge-to-edge crop')
    box = g.get('crop_box_pixels', [])
    if len(box) != 4:
        raise ValueError('Missing crop geometry')
    cw, ch = box[2]-box[0], box[3]-box[1]
    if source_size and not (0 <= box[0] < box[2] <= source_size[0] and
                            0 <= box[1] < box[3] <= source_size[1]):
        raise ValueError('Crop extends outside the source; blank edges are forbidden')
    tw, th = g['output_size']
    if min(cw, ch, tw, th) <= 0 or cw * th != ch * tw:
        raise ValueError('Crop ratio does not match output; stretching is forbidden')
    primary=g.get('primary_object_framing')
    if primary is not None:
        from primary_object_framing import REVISION,contains
        if (media_kind not in (None,'image') or primary.get('revision')!=REVISION
                or not contains(box,primary.get('primary_box_pixels',[]))
                or not contains(box,primary.get('primary_contact_box_pixels',[]))
                or g.get('subject_crop_advisory')):
            raise ValueError('Primary object/contact must remain intact under exact reviewed policy')
        anchor=g.get('subject_centering') or {}
        if (anchor.get('centering_mode')!='primary_object_group_focal'
                or anchor.get('source_box_pixels')!=primary['primary_box_pixels']
                or anchor.get('contact_box_pixels')!=primary['primary_contact_box_pixels']
                or anchor.get('centering_box_pixels')!=primary['complete_group_box_pixels']):
            raise ValueError('Primary object and original group measurements differ')
        return
    anchor=g.get('subject_centering')
    if g.get('subject_crop_advisory') is not None and not anchor:
        raise ValueError('Advisory crop requires the original measured subject bounds')
    if anchor:
        subject=anchor['source_box_pixels']
        clipped=clipped_subject_edges(box,subject)
        advisory=g.get('subject_crop_advisory')
        if advisory is not None or clipped:
            raise ValueError('Crop cuts the complete product; use a dedicated composition. Advisory delivery cannot waive containment')
        centered=subject
        if anchor.get('centering_mode')=='protected_union':
            centered=anchor.get('centering_box_pixels',[])
            if (media_kind!='image' or advisory is not None or len(centered)!=4 or not source_size
                    or not all(math.isfinite(v) for v in centered)
                    or not (0<=centered[0]<=subject[0]<subject[2]<=centered[2]<=source_size[0]
                            and 0<=centered[1]<=subject[1]<subject[3]<=centered[3]<=source_size[1])
                    or clipped_subject_edges(box,centered)):
                raise ValueError('Invalid or clipped protected union centering')
        position=((centered[0]+centered[2])/2-box[0])/cw
        if abs(position-.5)>.01:
            raise ValueError('Bottle cannot stay centered in this crop; recompose the source')


def profile_target(item, name, profiles):
    default=profiles[name]['size'];target=item.get('profile_sizes',{}).get(name,default)
    if (len(target)!=2 or any(not isinstance(v,int) or v<=0 for v in target)
        or any(v>d for v,d in zip(target,default)) or abs(target[0]/target[1]-default[0]/default[1])>.001):
        raise ValueError('Explicit profile size must preserve ratio and not exceed the standard canvas')
    if target!=default and min(target)<1080:raise ValueError('Reduced still export must retain at least 1080 pixels on its short side')
    return list(target)

def build_plan(spec_path):
    spec_path = Path(spec_path).resolve()
    spec = json.loads(spec_path.read_text())
    base = spec_path.parent
    profiles = json.loads(PROFILES.read_text())['profiles']
    output = (base / spec['output_dir']).resolve()
    if output.exists():
        raise ValueError('Output directory already exists; choose a new revision')
    plans, ids = [], set()
    for item in spec['assets']:
        asset_id = item['id']
        if not re.fullmatch(r'[a-zA-Z0-9_-]+', asset_id) or asset_id in ids:
            raise ValueError('Asset IDs must be unique safe filenames')
        ids.add(asset_id)
        source = (base / item['source']).resolve()
        meta = probe(source)
        source_hash = sha(source)
        if item.get('expected_sha256') and item['expected_sha256'] != source_hash:
            raise ValueError('Source changed: ' + asset_id)
        import identity_gate  # AGENTS r140: the generic renderer carries no identity gate, bound or not
        identity_gate.refuse_marked_master(source_hash, 'the generic export_media renderer', ROOT)
        from product_types import product_type
        declared_category = product_type(item)
        chain = None
        handbag_chain = None
        handbag_video_source = None
        if meta['kind'] == 'video' and declared_category == 'jewelry':
            raise ValueError('Jewelry video explicitly pending: authenticated jewelry video contract is not implemented')
        if meta['kind'] == 'video' and (declared_category == 'handbag' or item.get('video_source_plan') or item.get('video_source_master')):
            if item.get('generation_binding'):
                raise ValueError('Handbag video requires a video plan, not an image generation binding')
            if item.get('product_type') is not None and declared_category != 'handbag':
                raise ValueError('Export category differs from authenticated video plan')
            def pinned_video(descriptor):
                if not isinstance(descriptor, dict) or not isinstance(descriptor.get('path'), str):
                    raise ValueError('Handbag video requires pinned plan and source master')
                path = (ROOT/descriptor['path']).resolve()
                if not path.is_relative_to(ROOT.resolve()) or not path.is_file() or sha(path) != descriptor.get('sha256'):
                    raise ValueError('Handbag video evidence changed or is outside project')
                return path
            plan_path = pinned_video(item.get('video_source_plan'))
            master_path = pinned_video(item.get('video_source_master'))
            video_plan = json.loads(plan_path.read_text())
            if (video_plan.get('product_type') != 'handbag' or not item.get('job', spec.get('job'))
                    or video_plan.get('job_id') != item.get('job', spec.get('job'))
                    or master_path != source or item['video_source_master']['sha256'] != source_hash):
                raise ValueError('Handbag video plan or master differs from export source scope')
            from handbag_video import compile_contract as validate_handbag_video_plan
            validate_handbag_video_plan(video_plan, json.loads((ROOT/'config/workflow.json').read_text()), ROOT)
            from handbag_video_inputs import export_replay  # opt-in: replay the submitted composition first
            replay = export_replay(plan_path, video_plan)
            if abs(meta['duration'] - video_plan['parameters']['duration']) > .05:
                raise ValueError('Handbag video source duration differs from plan')
            handbag_video_source = {'product_type': 'handbag', 'video_source_plan': item['video_source_plan'],
                                    'video_source_master': item['video_source_master'], **replay}
        elif item.get('generation_binding'):
            from image_request import verify_chain
            chain = verify_chain((base/item['generation_binding']).resolve(), root=ROOT,
                                 master_path=source, expected_master_sha256=source_hash)
            import identity_gate  # AGENTS r140: the generic renderer carries no identity gate
            identity_gate.refuse_ungated_route(chain['contract'], 'the generic export_media renderer')
            category = product_type(chain['contract'])
            if item.get('product_type') is not None and declared_category != category:
                raise ValueError('Export category differs from authenticated generation contract')
            if category in ('handbag', 'jewelry'):
                handbag_chain = chain
        elif declared_category in ('handbag', 'jewelry'):
            raise ValueError('Handbag export requires authenticated generation binding')
        primary_report=None
        if 'framing_policy_revision' in item and (item['framing_policy_revision']!='primary-object-framing-r1' or not item.get('primary_object_framing')):
            raise ValueError('Primary framing marker requires matching pinned report')
        if item.get('primary_object_framing'):
            from primary_object_framing import load,normalized
            if (meta['kind']!='image' or chain is None or any(item.get(k) for k in ('center_protected_union','box_support_crop','allow_subject_crop_advisory','allow_peripheral_crop'))):
                raise ValueError('Primary framing requires bound image and cannot stack legacy crop overrides')
            primary_report=load(item['primary_object_framing'],chain,meta['size'],ROOT)
            if (item.get('subject_box')!=normalized(primary_report['complete_group_box'],meta['size']) or item.get('protected_box')!=normalized(primary_report['complete_group_contact_box'],meta['size'])):
                raise ValueError('Primary framing must retain original full-group export measurements')
        center_union=item.get('center_protected_union',False)
        if type(center_union) is not bool or (center_union and (meta['kind']!='image'
                or item.get('campaign_image_role')!='studio_alt' or chain is None
                or chain['role']!='studio_alt' or (chain['contract'].get('packaging_evidence') or {}).get('required') is not True)):
            raise ValueError('Protected union centering requires an authenticated bottle-and-box studio photo')
        if center_union:require_box_centering_source(chain)
        essential_box=None
        if item.get('box_support_crop'):
            from box_support_crop import validate as validate_box_support_crop
            essential_box=validate_box_support_crop(item,chain,source,meta,ROOT)
        bg = item.get('background', '#F3F0E9')
        if not re.fullmatch(r'#[0-9a-fA-F]{6}', bg):
            raise ValueError('background must be a six-digit hex colour')
        defaults = ([n for n,p in profiles.items() if not p.get('optional') or n == 'collage-left'])
        if meta['kind']=='video':
            defaults=json.loads((ROOT/'config/workflow.json').read_text())['video_source_policy']['default_export_profiles']
        selected = item.get('profiles', spec.get('profiles', defaults))
        if not selected or len(selected) != len(set(selected)):
            raise ValueError('Profiles must be nonempty and unique')
        for name in selected:
            target = profile_target(item,name,profiles)
            mode = item.get('fit', 'auto')
            if meta['kind'] == 'video':
                if mode not in ('auto', 'crop'):
                    raise ValueError('Video must fill the frame: use crop, never a padded canvas')
                mode = 'crop'  # Unsafe framing stops; never silently shrink onto a canvas.
            if item.get('allow_peripheral_crop') and meta['kind']!='image':
                raise ValueError('Peripheral prop cropping is an image policy; video action bounds stay protected')
            advisory=item.get('allow_subject_crop_advisory',False)
            if type(advisory) is not bool or (advisory and meta['kind']!='image'):
                raise ValueError('Subject crop advisory is an explicit image-only boolean')
            if advisory and item.get('campaign_image_role') not in {'hero','detail','extra','studio_alt','studio_fifth','story'}:
                raise ValueError('Subject crop advisory is restricted to campaign image roles')
            if primary_report is not None:
                from primary_object_framing import ordinary_crop
                if mode not in ('auto','crop'):raise ValueError('Primary framing requires genuine source crop')
                geom=ordinary_crop(meta['size'],target,primary_report,item.get('focal_point',[.5,.5]),name)
            else:
                geom = geometry(meta['size'], target, item.get('protected_box', [0, 0, 1, 1]),
                                item.get('focal_point', [.5, .5]), mode, item.get('subject_box'), item.get('allow_peripheral_crop', False), advisory, center_union, essential_box)
            scale_policy = item.get('bottle_scale_policy', spec.get('bottle_scale_policy'))
            scale_receipt = None
            if scale_policy is not None:
                if meta['kind'] != 'image' or item.get('campaign_image_role') not in {'hero','detail','extra','studio_alt','studio_fifth','story'}:
                    raise ValueError('Bottle scale policy is restricted to campaign photographs')
                from bottle_scale_qa import require_prominence
                scale_receipt = photo_scale_receipt(meta['size'], normalized(primary_report['primary_box'],meta['size']) if primary_report is not None else item.get('subject_box'), geom, scale_policy, allow_advisory=advisory)
            requested_target = list(target)
            if meta['kind'] == 'video' and geom['upscaled']:
                # Preserve the inspected crop. A larger delivery canvas cannot
                # recover lettering/detail discarded by a landscape crop.
                target = list(geom['native_content_size'])
                geom.update(scaled_content_size=target, output_size=target,
                            offset=[0, 0], upscaled=False)
            if meta['kind'] == 'video':
                if any(v % 2 for v in target):
                    raise ValueError(f'{name}: video output {target} must have even dimensions for H.264')
                geom['requested_output_size'] = requested_target
                geom['resolution_policy'] = 'no_upscale_after_crop'
            entry = {'asset_id': asset_id, 'profile': name, 'source': str(source),
                     'source_sha256': source_hash, 'source_info': meta, 'geometry': geom,
                     'background': bg, 'context': item.get('context', spec.get('context', {})),
                     'filename': asset_id + '-' + name + ('.png' if meta['kind'] == 'image' else '.mp4'),
                     'approved_for_delivery': False, 'review_required': True}
            if advisory or scale_receipt or center_union:entry['campaign_image_role']=item['campaign_image_role']
            if center_union:
                bp=(base/item['generation_binding']).resolve()
                entry['protected_union_binding']={'path':str(bp),'sha256':sha(bp)}
            if essential_box is not None:
                entry['box_support_crop_spec']={k:item[k] for k in ('box_support_crop','subject_box','protected_box','allow_peripheral_crop','center_protected_union','bottle_scale_policy','campaign_image_role')}
                entry['box_support_crop_spec'].update(fit=mode,focal_point=item.get('focal_point',[.5,.5]))
            if primary_report is not None:
                entry['primary_object_framing_spec']={'report':item['primary_object_framing'],'generation_binding':{'path':str((ROOT/chain['binding_path']).resolve()),'sha256':chain['binding_sha256']},'focal_point':item.get('focal_point',[.5,.5])}
            if chain is not None:
                from photo_set import workflow_fields
                entry.update(workflow_fields(chain['contract']))
            if handbag_chain is not None:
                entry.update(product_type=handbag_chain['contract']['product_type'], generation_binding=handbag_chain['binding_path'],
                             generation_binding_sha256=handbag_chain['binding_sha256'])
            if handbag_video_source is not None:
                entry.update(handbag_video_source)
            if scale_receipt:
                entry['bottle_scale_policy'] = scale_policy
                entry['bottle_scale_measurement'] = scale_receipt
                entry['allow_subject_crop_advisory'] = advisory
            # Optional already composed, transparent full-canvas branding per aspect.
            overlay = item.get('overlays', {}).get(name)
            if overlay:
                op = (base / overlay['path']).resolve()
                with Image.open(op) as im:
                    if list(im.size) != target or im.mode != 'RGBA':
                        raise ValueError('Overlay must be exact-sized RGBA for ' + name)
                    if meta['kind'] == 'video':
                        opaque = sum(im.getchannel('A').histogram()[240:]) / (im.width * im.height)
                        if opaque > .25:
                            raise ValueError('Video branding must be transparent lettering/logo, not an opaque end card')
                start = float(overlay.get('start_seconds', 0))
                end = float(overlay.get('end_seconds', meta.get('duration', 0)))
                if meta['kind'] == 'video' and not (0 <= start < end <= meta['duration'] + .001):
                    raise ValueError('Overlay timing must be inside source runtime')
                entry['overlay'] = {'path': str(op), 'sha256': sha(op), 'start_seconds': start, 'end_seconds': end}
            plans.append(entry)
    if not plans:
        raise ValueError('No assets')
    return {'schema_version': 1, 'spec_sha256': sha(spec_path), 'profile_config_sha256': sha(PROFILES),
            'output_dir': str(output), 'new_model_calls': 0, 'delivery_approval': False,
            'exports': plans}


def image_crop_frame(source, geometry):
    """Shared exact pixel preparation for still exports and photographic overlays."""
    with Image.open(source) as image:
        return ImageOps.exif_transpose(image).convert('RGBA').crop(tuple(geometry['crop_box_pixels'])).resize(
            tuple(geometry['scaled_content_size']), Image.Resampling.LANCZOS)


def render(entry, dest):
    source = Path(entry['source'])
    if sha(source) != entry['source_sha256']:
        raise ValueError('Source changed during export')
    import identity_gate  # saved plans are re-checked at render time (AGENTS r140)
    identity_gate.refuse_marked_master(entry['source_sha256'], 'the generic export_media renderer', ROOT)
    g = entry['geometry']
    if g.get('subject_crop_advisory') and entry.get('campaign_image_role') not in {'hero','detail','extra','studio_alt','studio_fifth','story'}:
        raise ValueError('Advisory crop is restricted to campaign photographs')
    current_meta=probe(source)
    if entry.get('product_type') == 'handbag' and entry.get('video_source_plan'):  # saved video plans replay again
        from handbag_video_inputs import export_replay
        descriptor = entry['video_source_plan']; plan_path = (ROOT/descriptor['path']).resolve()
        if not plan_path.is_relative_to(ROOT.resolve()) or not plan_path.is_file() or sha(plan_path) != descriptor.get('sha256'):
            raise ValueError('Handbag video evidence changed or is outside project')
        video_plan = json.loads(plan_path.read_text())
        from handbag_video_inputs import KEY as selected_inputs_key
        if selected_inputs_key in video_plan:  # opt-in: re-authenticate every canonical original before encoding
            from handbag_video import compile_contract as validate_handbag_video_plan
            validate_handbag_video_plan(video_plan, json.loads((ROOT/'config/workflow.json').read_text()), ROOT)
        recorded = {k: entry[k] for k in ('submitted_composition_sha256',) if k in entry}
        if export_replay(plan_path, video_plan) != recorded:
            raise ValueError('Submitted composition changed during export')
    if g.get('primary_object_framing') or entry.get('primary_object_framing_spec'):
        from primary_object_framing import load,ordinary_crop
        from image_request import verify_chain
        spec=entry.get('primary_object_framing_spec') or {};binding=spec.get('generation_binding') or {}
        bp=(ROOT/binding.get('path','')).resolve()
        if current_meta['kind']!='image' or not bp.is_file() or sha(bp)!=binding.get('sha256'):raise ValueError('Primary export binding changed')
        chain=verify_chain(bp,root=ROOT,master_path=source,expected_master_sha256=entry['source_sha256'])
        q=load(spec.get('report'),chain,current_meta['size'],ROOT)
        expected=ordinary_crop(current_meta['size'],g['output_size'],q,spec['focal_point'],entry['profile'])
        if expected!=g:raise ValueError('Primary crop recipe differs from exact reviewed source')

    if g.get('subject_centering',{}).get('centering_mode')=='protected_union' or entry.get('protected_union_binding'):
        from image_request import verify_chain
        descriptor=entry.get('protected_union_binding') or {}
        bp=Path(descriptor.get('path',''))
        if (current_meta['kind']!='image' or entry.get('campaign_image_role')!='studio_alt'
                or g.get('subject_centering',{}).get('centering_mode')!='protected_union'
                or not bp.is_file() or sha(bp)!=descriptor.get('sha256')):
            raise ValueError('Protected union export requires exact authenticated box binding')
        chain=verify_chain(bp,root=ROOT,master_path=source,expected_master_sha256=entry['source_sha256'])
        require_box_centering_source(chain)
        pe=(chain.get('contract') or {}).get('packaging_evidence') or {}
        if (chain.get('contract') or {}).get('revision') == 'scene-contract-r5':
            validate_r5_union_source_qa(entry, chain, current_meta['size'])
    if entry.get('box_support_crop_spec') or (g.get('peripheral_crop') or {}).get('product_packaging_union_pixels'):
        from box_support_crop import validate as validate_box_support_crop
        item=entry.get('box_support_crop_spec') or {}
        if not entry.get('protected_union_binding'):raise ValueError('Box support replay requires exact packaging binding')
        essential=validate_box_support_crop(item,chain,source,current_meta,ROOT)
        expected=geometry(current_meta['size'],g['output_size'],item['protected_box'],item['focal_point'],item['fit'],item['subject_box'],True,False,True,essential)
        if expected!=g:raise ValueError('Box support geometry changed after independent measurement')
    require_full_frame(g, current_meta['size'],media_kind=current_meta['kind'])
    if 'bottle_scale_policy' in entry:
        from bottle_scale_qa import require_prominence
        if current_meta['kind'] != 'image' or entry.get('campaign_image_role') not in {'hero','detail','extra','studio_alt','studio_fifth','story'}:
            raise ValueError('Bottle scale policy is restricted to campaign photographs')
        measured = g.get('subject_centering', {}).get('source_box_pixels')
        if not measured or len(measured) != 4:
            raise ValueError('Bottle scale requires measured source bounds')
        sw, sh = current_meta['size']
        normalized = [measured[0]/sw, measured[1]/sh, measured[2]/sw, measured[3]/sh]
        receipt = photo_scale_receipt(current_meta['size'], normalized, g, entry['bottle_scale_policy'], allow_advisory=entry.get('allow_subject_crop_advisory', False))
        if receipt != entry.get('bottle_scale_measurement'):
            raise ValueError('Bottle scale measurement changed; rebuild export plan')
    overlay = entry.get('overlay')
    if overlay and sha(overlay['path']) != overlay['sha256']:
        raise ValueError('Overlay changed during export')
    if entry['source_info']['kind'] == 'image':
        canvas = image_crop_frame(source, g)
        if overlay:
            with Image.open(overlay['path']) as layer:
                canvas.alpha_composite(layer)
        canvas.convert('RGB').save(dest)
    else:
        box = g['crop_box_pixels']; native = (box[2] - box[0], box[3] - box[1])
        # Measure the real crop: recorded native size/upscaled flags are not trusted.
        if g['upscaled'] or any(o > n for o, n in zip(g['output_size'], native)):
            raise ValueError('Video upscaling is disabled; rebuild the export plan at native crop resolution')
        if any(v % 2 for v in g['output_size']):
            raise ValueError('Video output dimensions must be even for H.264')
        x, y, right, bottom = g['crop_box_pixels']
        rw, rh = g['scaled_content_size']; tw, th = g['output_size']; px, py = g['offset']
        vf = f'crop={right-x}:{bottom-y}:{x}:{y},scale={rw}:{rh}:flags=lanczos,setsar=1'
        cmd = ['ffmpeg', '-hide_banner', '-loglevel', 'error', '-nostdin', '-n', '-i', str(source)]
        if overlay:
            cmd += ['-i', overlay['path'], '-filter_complex',
                    f'[0:v:0]{vf}[base];[base][1:v:0]overlay=0:0:eof_action=repeat:enable=\'between(t,{overlay["start_seconds"]},{overlay["end_seconds"]})\'[out]',
                    '-map', '[out]']
        else:
            cmd += ['-vf', vf, '-map', '0:v:0']
        cmd += ['-map', '0:a:0?', '-c:v', 'libx264', '-preset', 'medium', '-crf', '18',
                '-pix_fmt', 'yuv420p', '-r', '24', '-fps_mode', 'cfr', '-c:a', 'aac',
                '-b:a', '192k', '-map_metadata', '-1', '-movflags', '+faststart', str(dest)]
        subprocess.run(cmd, check=True, capture_output=True, text=True)
    actual = probe(dest)
    if actual['size'] != g['output_size']:
        raise ValueError('Export dimensions failed verification')
    if actual['kind'] == 'video' and abs(actual['duration'] - entry['source_info']['duration']) > .1:
        raise ValueError('Export duration drifted beyond tolerance')
    entry['output_info'] = actual
    entry['output_sha256'] = sha(dest)


def execute(plan):
    output = Path(plan['output_dir'])
    output.parent.mkdir(parents=True, exist_ok=True)
    stage = Path(tempfile.mkdtemp(prefix='.media-export-', dir=output.parent))
    try:
        for entry in plan['exports']:
            render(entry, stage / entry['filename'])
        (stage / 'manifest.json').write_text(json.dumps(plan, ensure_ascii=False, indent=2) + '\n')
        if output.exists():
            raise ValueError('Output directory appeared during export; refusing overwrite')
        stage.rename(output)
    except Exception:
        shutil.rmtree(stage)
        raise
    return output


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('spec', help='JSON spec; paths relative to its directory')
    parser.add_argument('--plan', action='store_true', help='Inspect crop geometry without rendering')
    args = parser.parse_args()
    try:
        plan = build_plan(args.spec)
        if args.plan:
            print(json.dumps(plan, ensure_ascii=False, indent=2))
        else:
            output = execute(plan)
            print(f'{len(plan["exports"])} local exports saved to {output}; review required; zero model calls.')
    except (ValueError, KeyError, OSError, subprocess.CalledProcessError) as exc:
        parser.exit(1, f'Export stopped: {exc}\n')


if __name__ == '__main__':
    main()

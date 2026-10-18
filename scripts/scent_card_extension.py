#!/usr/bin/env python3
"""Immutable card-only right-outpaint requests and pixel-preserving scene receipts."""
import argparse
import hashlib
import json
import shutil
from io import BytesIO, TextIOWrapper
from pathlib import Path
from PIL import Image
from scene_proof_cache import recorded_bytes,record_hash

REVISION = 'scent-card-extension-r1'
SOURCE_ONLY_REVISION = 'scent-card-source-only-r1'
REFRAME_REVISION = 'scent-card-reframe-r1'
PREPARATION_REVISION = 'card-inspiration-framing-r1'
PRIMARY_PREPARATION_REVISION = 'card-inspiration-framing-r2-primary'
ROOT = Path(__file__).resolve().parents[1]

def sha(path):
    value = hashlib.sha256(Path(path).read_bytes()).hexdigest()
    record_hash(path,value)
    return value

def _read_text(path):
    payload = recorded_bytes(path)
    if payload is None:
        return Path(path).read_text()
    with TextIOWrapper(BytesIO(payload)) as stream:
        return stream.read()

def _open_image(path):
    payload = recorded_bytes(path)
    return Image.open(path if payload is None else BytesIO(payload))

def _write(path, value):
    path = Path(path)
    with path.open('x') as stream:
        stream.write(json.dumps(value, ensure_ascii=False, indent=2) + '\n')

def _path(value, base):
    return (Path(base) / value).resolve()

def _pixels(image):
    return hashlib.sha256(image.convert('RGB').tobytes()).hexdigest()

def _verified(record, base):
    if not isinstance(record,dict) or not record.get('path') or not record.get('sha256'):
        raise ValueError('Evidence path and exact hash required')
    path = _path(record['path'], base)
    if not path.is_file() or sha(path) != record['sha256']:
        raise ValueError('Missing or changed evidence: ' + str(path))
    return path

def _original_binding(record, base):
    """The pinned original binding; AGENTS r140: a print-marked master is carded only by the gated first-try exporter."""
    path = _verified(record, base)
    import identity_gate
    identity_gate.refuse_marked_binding(path, 'the scent-card extension builders', __import__('compose_image_set').ROOT)
    return path

def _card_geometry(data, side):
    """Optional native-pixel card placement; historical receipts use renderer defaults."""
    if 'card_geometry' not in data:
        return
    geometry = data['card_geometry']
    keys = ('blur_start_x', 'blur_end_x', 'content_left_x')
    if not isinstance(geometry, dict) or set(geometry) != set(keys) or any(type(geometry[k]) is not int for k in keys):
        raise ValueError('Card geometry requires integer blur_start_x, blur_end_x and content_left_x')
    start, end, content = (geometry[k] for k in keys)
    if not 0 < start < end < content < side:
        raise ValueError('Card geometry must finish the blur before content inside the square')
    from card_availability import authorized
    if data['source']['protected_box'][2] - data['source']['crop'][0] >= start and (data.get('source_crop_revision')=='contained-square-r1' or not authorized(data)):
        raise ValueError('Card geometry blur must start after the complete protected bottle/support')


def _preparation_review(spec, spec_path, *, preparing):
    """Fresh requirements for new paid card requests; no provider call occurs here."""
    from drive_reference_review import validate as validate_drive, prompt_section as drive_prompt
    from inspiration_selection import prompt_section as selection_prompt
    from generation_framing import validate as validate_framing
    contract_path = _verified(spec.get('inspiration_review_contract'), spec_path.parent)
    d = json.loads(_read_text(contract_path))
    if d.get('job') != spec['job'] or not isinstance(d.get('role'), str) or not d['role'].strip():
        raise ValueError('Card inspiration must bind this job and a distinct generation role')
    if d.get('product_type') not in ('perfume', 'handbag', 'jewelry') or not d.get('inspiration_selection'):
        raise ValueError('Card inspiration requires explicit product type and per-generation selection')
    refs = validate_drive(d, contract_path, preparing=preparing, root=ROOT, run_id=d['drive_reference_review']['run_id'])
    guide, framing_prompt, _ = validate_framing(d, contract_path, ROOT, require=preparing)
    from image_crop_guide import PRIMARY_REVISION, square_card_metadata, planning_image
    if d.get('framing_guidance', {}).get('revision') == PRIMARY_REVISION:
        if d['product_type'] != 'perfume':
            raise ValueError('Future list-card generation is perfume-only')
        source = _verified(spec['source'], spec_path.parent)
        with _open_image(source) as original:
            width, height = original.size
        if 'crop' in spec['source']:
            x0,y0,x1,y1 = spec['source']['crop']; side = y1-y0
            if not (all(type(z) is int for z in (x0,y0,x1,y1)) and 0 <= x0 < x1 <= width and y0==0 and y1==height and 0 < x1-x0 < side):
                raise ValueError('AI card source must be a full-height left strip with real right scenery missing')
            rectangle = [0,0,x1-x0,side]
            box = [spec['source']['protected_box'][0]-x0, spec['source']['protected_box'][1]-y0,
                   spec['source']['protected_box'][2]-x0, spec['source']['protected_box'][3]-y0]
            design = 'square-blur-r1'
        else:
            size = spec.get('canvas_size', [width,width])
            if len(size)!=2 or size[0]!=size[1]: raise ValueError('Square card guide requires square canvas')
            side = size[0]; x,y = spec.get('placement',[0,0]); rectangle=[x,y,x+width,y+height]
            box=[v+offset for v,offset in zip(spec['source']['protected_box'],[x,y,x,y])]
            design = 'square-surround-r1'
        if not (0 <= rectangle[0] < rectangle[2] <= side and 0 <= rectangle[1] < rectangle[3] <= side):
            raise ValueError('Original rectangle must fit square without resizing')
        if not (rectangle[0] <= box[0] < box[2] <= rectangle[2] and rectangle[1] <= box[1] < box[3] <= rectangle[3]):
            raise ValueError('Whole measured group must fit unchanged original rectangle')
        metadata = square_card_metadata(side, box, rectangle, design)
        event = d['inspiration_selection']['manifest_sha256']
        digest = hashlib.sha256(json.dumps(metadata,sort_keys=True).encode()+event.encode()).hexdigest()[:20]
        square_guide = ROOT/'assets/planning'/('card-primary-'+digest+'.png')
        square_meta = square_guide.with_suffix('.json')
        expected = planning_image(metadata)
        if preparing:
            square_guide.parent.mkdir(parents=True,exist_ok=True)
            if not square_guide.exists(): expected.save(square_guide,format='PNG')
        if not square_guide.is_file(): raise ValueError('Missing actual square composition guide')
        with _open_image(square_guide) as actual:
            if actual.mode!='RGB' or actual.size!=expected.size or actual.tobytes()!=expected.tobytes():
                raise ValueError('Square composition guide pixels differ')
        metadata['sha256']=sha(square_guide)
        if preparing and not square_meta.exists(): square_meta.write_text(json.dumps(metadata,indent=2)+'\n')
        if not square_meta.is_file() or json.loads(_read_text(square_meta))!=metadata:
            raise ValueError('Square guide metadata changed')
        guide={'index':2,'path':str(square_guide),'sha256':sha(square_guide),
               'use':'composition_guide_only','identity_authority':False}
        inventory_path=(contract_path.parent/d['drive_reference_review']['inventory_path']).resolve()
        from inspiration_selection import validate_generation_selection
        selection=validate_generation_selection(d,contract_path,json.loads(_read_text(inventory_path)),preparing=False,root=ROOT)
        prompt=metadata['guidance']+'\n'+drive_prompt(refs)+selection_prompt(d,contract_path)
        fields={'preparation_revision':PRIMARY_PREPARATION_REVISION,
                'inspiration_review_contract':{'path':str(contract_path),'sha256':sha(contract_path)},
                'inspiration_selection':selection,'role':d['role'],
                'square_guide_metadata':{'path':str(square_meta),'sha256':sha(square_meta)}}
        return fields,guide,prompt
    # The guide plans the original photograph and panel fit, never the extension output ratio.
    import re
    framing_prompt, removed = re.subn(r'Compose an exact\s*4:3 master \d+x\d+\. ', '', framing_prompt)
    if removed != 1: raise ValueError('Card source framing prompt requires explicit square adaptation')
    guide['path'] = str(ROOT / guide['path'])
    guide['index'] = 2
    inventory_path = (contract_path.parent / d['drive_reference_review']['inventory_path']).resolve()
    from inspiration_selection import validate_generation_selection
    selection = validate_generation_selection(d, contract_path, json.loads(_read_text(inventory_path)), preparing=False, root=ROOT)
    prompt = drive_prompt(refs) + selection_prompt(d, contract_path) + framing_prompt + (
        'CARD OUTPAINT LIMIT: output the existing requested SQUARE card scene. '
        'Adapt inspiration only within the permitted missing scenery; preserve the original source pixels, '
        'authentic identity, palette, item size and proportions. Never redesign, crop or move the original product, '
        'its cap/base, handles/straps, chain/clasp or essential support. The final guide is planning only, not scenery.\n')
    return {'preparation_revision': PREPARATION_REVISION,
            'inspiration_review_contract': {'path':str(contract_path),'sha256':sha(contract_path)},
            'inspiration_selection':selection, 'role':d['role']}, guide, prompt

def _validate_preparation_request(request, path):
    """Historical one-input requests bypass new preparation-only requirements."""
    if 'preparation_revision' not in request:
        if len(request.get('model_inputs', [])) != 1:
            raise ValueError('Card extension requires exactly one original crop input')
        return
    if request['preparation_revision'] not in (PREPARATION_REVISION,PRIMARY_PREPARATION_REVISION):
        raise ValueError('Unsupported card preparation revision')
    fields, guide, prompt = _preparation_review(request, path, preparing=False)
    if any(request.get(k) != v for k,v in fields.items()) or len(request.get('model_inputs',[])) != 2:
        raise ValueError('Card preparation evidence changed')
    primary = request['preparation_revision'] == PRIMARY_PREPARATION_REVISION
    if request['model_inputs'][1] != guide or not (request['prompt'].startswith(prompt) if primary else request['prompt'].endswith(prompt)):
        raise ValueError('Card final guide input or inspiration prompt differs')

def preflight(request_path, loader=None):
    """Read-only gate immediately before external card AI submission; historical bind stays unchanged."""
    path = Path(request_path).resolve()
    request, *_ = (loader or _request)(path)
    if request.get('preparation_revision') != PRIMARY_PREPARATION_REVISION:
        raise ValueError('New card AI submission requires the current primary square guide')
    _validate_preparation_request(request, path)
    contract_path = _verified(request['inspiration_review_contract'], path.parent)
    contract = json.loads(_read_text(contract_path))
    from drive_reference_review import validate as validate_drive
    from generation_framing import validate as validate_framing
    validate_drive(contract, contract_path, preparing=True, root=ROOT,
                   run_id=contract['drive_reference_review']['run_id'], replay_path=path)
    validate_framing(contract, contract_path, ROOT, require=True)
    return path


def prepare(spec_path):
    from inspiration_selection import preparation_lock
    spec_path = Path(spec_path).resolve()
    with preparation_lock(ROOT):
        spec = json.loads(_read_text(spec_path))
        review = _preparation_review(spec, spec_path, preparing=True)
        request_path = _prepare(spec_path, review)
        from inspiration_selection import write_usage
        write_usage(ROOT, review[0]['inspiration_selection'], spec['job'], review[0]['role'], contract=review[0]['inspiration_review_contract'])
        return request_path


def _prepare(spec_path, review=None):
    spec_path = Path(spec_path).resolve()
    spec = json.loads(_read_text(spec_path))
    source = _path(spec['source']['path'], spec_path.parent)
    if sha(source) != spec['source']['sha256']:
        raise ValueError('Source photograph changed')
    import identity_gate  # AGENTS r140: refused before anything is written, with or without a binding
    identity_gate.refuse_marked_master(spec['source']['sha256'], 'the scent-card extension builders', __import__('compose_image_set').ROOT)
    binding = _original_binding(spec['original_binding'], spec_path.parent) if spec.get('original_binding') else None
    with _open_image(source) as opened:
        image = opened.convert('RGB')
    crop = spec['source']['crop']
    if len(crop) != 4 or any(type(v) is not int for v in crop):
        raise ValueError('Integer source crop required')
    x0, y0, x1, y1 = crop
    if not (0 <= x0 < x1 <= image.width and y0 == 0 and y1 == image.height):
        raise ValueError('Card source must be a full-height crop inside the original')
    side = image.height
    if not 0 < x1-x0 < side:
        raise ValueError('Source strip must leave room for right extension')
    for key in ('subject_box', 'protected_box'):
        bounds = spec['source'].get(key)
        if not bounds or len(bounds) != 4 or not (x0 <= bounds[0] < bounds[2] <= x1 and y0 <= bounds[1] < bounds[3] <= y1):
            raise ValueError('Inspected complete bottle/support bounds must fit source crop: ' + key)
    _card_geometry(spec, side)
    root = _path(spec['output_dir'], spec_path.parent)
    root.mkdir(parents=True, exist_ok=False)
    strip = image.crop(crop)
    strip_path = root/'source-strip.png'
    strip.save(strip_path)
    # The model receives the unaltered photograph crop. Only right-side scenery is requested.
    prompt = spec.get('prompt') or (
        f'Extend this existing photograph only to the RIGHT into a continuous square photograph. '
        f'The supplied full-height left strip occupies the left {x1-x0}/{side} of the final square. '
        'Preserve its product, camera perspective, surface, lighting, depth and scene exactly. '
        'Continue the same physical surface and background naturally across the right side. '
        'Keep that continuation quiet and low contrast, with no new bottle, no duplicated product, '
        'no new ingredients, no text, no graphics, no blank panel and no blur. '
        'The right side will later carry a scent list and deterministic blur. '
        'Do not zoom, move or redesign the original photograph. Output the complete square scene.'
    )
    if review is not None:
        prompt = review[2] + '\n' + prompt if review[0]['preparation_revision']==PRIMARY_PREPARATION_REVISION else prompt + '\n' + review[2]
    (root/'prompt.txt').write_text(prompt+'\n')
    request = {'revision': REVISION, 'job': spec['job'], 'variant': spec['variant'],
               'source_asset_id': spec['source_asset_id'], 'source_role': spec['source_role'],
               'source': {**spec['source'], 'path': str(source)},
               'source_crop_sha256': _pixels(strip), 'canvas_size': [side, side],
               'protected_left_width': strip.width, 'prompt': prompt,
               'prompt_file': {'path': str(root/'prompt.txt'), 'sha256': sha(root/'prompt.txt')},
               'model_inputs': [{'index': 1, 'path': str(strip_path), 'sha256': sha(strip_path)}],
               'original_binding': spec.get('original_binding'),
               'feedback_revision': spec.get('feedback_revision')}
    if review is not None:
        request.update(review[0]); request['model_inputs'].append(review[1])
    if 'card_geometry' in spec:
        request['card_geometry'] = spec['card_geometry']
    if request['original_binding']:
        request['original_binding']['path'] = str(binding)
    _write(root/'request.json', request)
    return root/'request.json'

def _request(path):
    path = Path(path).resolve()
    request = json.loads(_read_text(path))
    if request.get('revision') != REVISION:
        raise ValueError('Unsupported extension revision')
    source = _verified(request['source'], path.parent)
    prompt_path = _verified(request['prompt_file'], path.parent)
    if _read_text(prompt_path) != request['prompt']+'\n':
        raise ValueError('Compiled prompt differs')
    _validate_preparation_request(request, path)
    for index, item in enumerate(request['model_inputs'], 1):
        if item['index'] != index:
            raise ValueError('Model input order changed')
        _verified(item, path.parent)
    if request.get('original_binding'):
        _original_binding(request['original_binding'], path.parent)
    with _open_image(source) as im:
        strip = im.convert('RGB').crop(request['source']['crop'])
    if _pixels(strip) != request['source_crop_sha256']:
        raise ValueError('Protected crop changed')
    if request['canvas_size'] != [strip.height,strip.height] or request['protected_left_width'] != strip.width:
        raise ValueError('Protected crop geometry changed')
    _card_geometry(request, strip.height)
    with _open_image(_verified(request['model_inputs'][0],path.parent)) as supplied:
        if supplied.size != strip.size or _pixels(supplied) != _pixels(strip):
            raise ValueError('Model input is not the exact original source crop')
    return request, source, strip

def bind(request_path, raw_path, tool, attestation):
    request_path = Path(request_path).resolve()
    request, source, strip = _request(request_path)
    import identity_gate  # AGENTS r140: saved requests are refused too, before anything is written
    identity_gate.refuse_marked_master(sha(source), 'the scent-card extension builders', __import__('compose_image_set').ROOT)
    raw_path = Path(raw_path).resolve()
    if not tool or len(attestation.strip()) < 20:
        raise ValueError('Explicit tool and exact-input attestation required')
    receipt_path = request_path.parent/'extension-receipt.json'
    scene_path = request_path.parent/'card-scene.png'
    if receipt_path.exists() or scene_path.exists():
        raise ValueError('Binding already exists; prepare a new revision')
    with _open_image(raw_path) as im:
        raw_size = list(im.size)
        if abs(im.width/im.height-1) > .01:
            raise ValueError('Outpaint must be square; never distort a non-square result')
        scene = im.convert('RGB').resize(tuple(request['canvas_size']), Image.Resampling.LANCZOS)
    if raw_path.parent != request_path.parent:
        retained = request_path.parent/('raw-extension'+raw_path.suffix)
        if retained.exists():
            raise ValueError('Retained raw output already exists')
        shutil.copyfile(raw_path,retained)
        raw_path=retained
    scene.paste(strip, (0, 0))
    scene.save(scene_path)
    receipt = {**{k:request[k] for k in ('revision','job','variant','source_asset_id','source_role','source','source_crop_sha256','protected_left_width','original_binding')},
               'request': {'path': str(request_path), 'sha256': sha(request_path)},
               'raw_extension': {'path': str(raw_path), 'sha256': sha(raw_path), 'size': raw_size},
               'scene': {'path': str(scene_path), 'sha256': sha(scene_path), 'size': list(scene.size)},
               'tool': tool, 'attestation': attestation, 'proof_level': 'operator_attestation',
               'source_preservation': 'Original RGB crop restored deterministically; model pixel preservation not claimed',
               'qa_status': 'pending',
               'normalization': {'method':'RGB conversion then LANCZOS resize', 'input_size':raw_size,
                                 'output_size':list(scene.size), 'paste_original_crop_at':[0,0]}}
    if 'preparation_revision' in request:
        receipt['preparation_revision'] = request['preparation_revision']
    if 'card_geometry' in request:
        receipt['card_geometry'] = request['card_geometry']
    _write(receipt_path, receipt)
    load_extension(receipt_path, source)
    return receipt_path

def _source_only_spec(spec, base, *, creating=False):
    if spec.get('source_containment_revision') not in (None, 'full-product-framing-r1'):
        raise ValueError('Unsupported source-only containment revision')
    creating = creating or spec.get('source_containment_revision') == 'full-product-framing-r1'
    crop_revision=spec.get('source_crop_revision')
    if crop_revision not in (None,'contained-square-r1'):
        raise ValueError('Unsupported source-only crop revision')
    contained_square=crop_revision=='contained-square-r1'
    from card_availability import authorized, validate_bounds
    advisory = authorized(spec)
    source = _verified(spec['source'], base)
    with _open_image(source) as opened:
        image = opened.convert('RGB')
    if spec.get('primary_object_framing'):
        from primary_object_framing import validate_card_source
        policy_root=__import__('compose_image_set').ROOT
        for key in ('primary_object_framing','original_binding'):
            descriptor=dict(spec[key]);raw=Path(descriptor['path'])
            candidates={(base/raw).resolve(),(policy_root/raw).resolve()}
            existing=[p for p in candidates if p.is_file()]
            if len(existing)!=1:raise ValueError('Primary card evidence path missing or ambiguous; use an absolute path')
            descriptor['path']=str(existing[0]);spec[key]=descriptor
        q=validate_card_source(spec,image.size,spec['source']['sha256'],policy_root,'square-blur-r1')
        spec['secondary_crop_observations']=q['secondary_crop_observations']
    crop = spec['source']['crop']
    if (len(crop) != 4 or any(type(v) is not int for v in crop)
            or not (0 <= crop[0] < crop[2] <= image.width
                    and 0 <= crop[1] < crop[3] <= image.height
                    and crop[2] - crop[0] == crop[3] - crop[1]
                    and (contained_square or (crop[1] == 0 and crop[3] == image.height)))):
        raise ValueError('Source-only scene requires an exact '+('contained square' if contained_square else 'full-height square')+' original crop')
    for key in ('subject_box', 'protected_box'):
        bounds = spec['source'].get(key)
        validate_bounds(bounds, image.size, key)
        if not (crop[0] <= bounds[0] < bounds[2] <= crop[2] and crop[1] <= bounds[1] < bounds[3] <= crop[3]) and (creating or contained_square or not advisory):
            raise ValueError('Complete source-only bottle/support must fit crop: ' + key)
    _card_geometry(spec, crop[2]-crop[0])
    if spec.get('original_binding'):
        _original_binding(spec['original_binding'], base)
    for evidence in spec.get('source_evidence', []):
        _verified(evidence, base)
    return source, image.crop(crop)


def source_only(spec_path):
    """Create a new source-only card with strict complete-item containment."""
    return _source_only(spec_path, creating=True)

def _source_only(spec_path, *, creating=False):
    """Internal historical fixture builder; new public creation is always strict."""
    spec_path = Path(spec_path).resolve()
    spec = json.loads(_read_text(spec_path))
    if creating:
        spec['source_containment_revision'] = 'full-product-framing-r1'
    source, scene = _source_only_spec(spec, spec_path.parent, creating=creating)
    import identity_gate  # AGENTS r140: creation only; replays of existing cards are checked at delivery
    identity_gate.refuse_marked_master(spec['source']['sha256'], 'the scent-card extension builders', __import__('compose_image_set').ROOT)
    spec['source']['path'] = str(source)
    for record in [spec.get('original_binding'), *spec.get('source_evidence', [])]:
        if record:
            record['path'] = str(_path(record['path'], spec_path.parent))
    root = _path(spec['output_dir'], spec_path.parent)
    root.mkdir(parents=True, exist_ok=False)
    retained_spec = root/'source-only-spec.json'
    _write(retained_spec, spec)
    scene_path = root/'card-scene.png'
    scene.save(scene_path)
    receipt = {k: spec[k] for k in ('job', 'variant', 'source_asset_id', 'source_role', 'source')}
    for key in ('original_binding', 'source_evidence', 'feedback_revision', 'card_geometry', 'allow_advisory_card_geometry', 'source_containment_revision', 'source_crop_revision', 'primary_object_framing', 'secondary_crop_observations'):
        if key in spec:
            receipt[key] = spec[key]
    receipt.update(revision=SOURCE_ONLY_REVISION, mode='source_only',
                   specification={'path': str(retained_spec), 'sha256': sha(retained_spec)},
                   source_crop_sha256=_pixels(scene), protected_left_width=scene.width,
                   scene={'path': str(scene_path), 'sha256': sha(scene_path), 'size': list(scene.size)},
                   proof_level='deterministic_source_crop', new_model_calls=0,
                   source_preservation='Exact original RGB '+('contained square' if spec.get('source_crop_revision') else 'full-height square')+' crop; no generated pixels',
                   qa_status='pending')
    from card_availability import diagnostics
    receipt['advisory_geometry'] = diagnostics(spec['source'])
    receipt_path = root/'extension-receipt.json'
    _write(receipt_path, receipt)
    load_extension(receipt_path, source)
    return receipt_path


def _load_source_only(receipt, receipt_path, source_path):
    if (receipt.get('mode') != 'source_only' or receipt.get('new_model_calls') != 0
            or receipt.get('proof_level') != 'deterministic_source_crop'
            or any(key in receipt for key in ('request', 'raw_extension', 'tool', 'attestation'))):
        raise ValueError('Invalid source-only evidence claims')
    spec_path = _verified(receipt['specification'], receipt_path.parent)
    spec = json.loads(_read_text(spec_path))
    source, expected = _source_only_spec(spec, spec_path.parent)
    if Path(source_path).resolve() != source:
        raise ValueError('Source-only scene belongs to a different original')
    for key in ('job', 'variant', 'source_asset_id', 'source_role', 'source',
                'original_binding', 'source_evidence', 'feedback_revision', 'card_geometry', 'allow_advisory_card_geometry', 'source_containment_revision', 'source_crop_revision', 'primary_object_framing', 'secondary_crop_observations'):
        if receipt.get(key) != spec.get(key):
            raise ValueError('Source-only receipt differs from specification: ' + key)
    from card_availability import diagnostics
    if (spec.get('allow_advisory_card_geometry') or 'advisory_geometry' in receipt) and receipt.get('advisory_geometry') != diagnostics(spec['source']):
        raise ValueError('Source-only advisory diagnostics differ from actual source')
    scene_path = _verified(receipt['scene'], receipt_path.parent)
    with _open_image(scene_path) as opened:
        scene = opened.convert('RGB')
    if (scene.size != expected.size or receipt['scene']['size'] != list(expected.size)
            or receipt['protected_left_width'] != expected.width
            or receipt['source_crop_sha256'] != _pixels(expected)
            or _pixels(scene) != _pixels(expected)):
        raise ValueError('Source-only scene differs from exact original crop')
    return scene, {**receipt, 'receipt_path': str(receipt_path), 'receipt_sha256': sha(receipt_path),
                   'master_sha256': sha(source), 'card_scene_sha256': sha(scene_path)}


def _reframed_pixels(parent, evidence, source_path, shift):
    if type(shift) is not int or shift < 0:
        raise ValueError('Reframe requires a nonnegative integer right shift')
    old_crop=evidence['source']['crop'];crop=list(old_crop);crop[0]-=shift
    crop[2]=min(crop[2],crop[0]+parent.width)
    if crop[0]<0 or crop[1]!=0 or crop[3]!=parent.height:
        raise ValueError('Original photograph lacks the requested left scenery')
    for key in ('subject_box','protected_box'):
        box=evidence['source'][key]
        if not crop[0]<=box[0]<box[2]<=crop[2]:
            raise ValueError('Reframe would clip the bottle or its contact')
    with _open_image(source_path) as opened:
        strip=opened.convert('RGB').crop(crop)
    scene=parent.copy()
    if shift:
        if shift>=parent.width:raise ValueError('Right shift exceeds the card canvas')
        scene.paste(parent.crop((0,0,parent.width-shift,parent.height)),(shift,0))
    scene.paste(strip,(0,0))
    return scene,strip,crop


def reframe(parent_path, source_path, right_shift_px, card_geometry, output_dir):
    """Move the card photograph right using existing original left scenery only."""
    parent_path=Path(parent_path).resolve();source_path=Path(source_path).resolve()
    import identity_gate  # AGENTS r140: a new scene of a print-marked master is never built here
    identity_gate.refuse_marked_master(sha(source_path),'the scent-card extension builders',__import__('compose_image_set').ROOT)
    parent_record=json.loads(_read_text(parent_path))
    if parent_record.get('revision') not in (REVISION,SOURCE_ONLY_REVISION):
        raise ValueError('Reframe requires a direct authenticated source receipt')
    parent,evidence=load_extension(parent_path,source_path)
    scene,strip,crop=_reframed_pixels(parent,evidence,source_path,right_shift_px)
    source={**evidence['source'],'crop':crop}
    _card_geometry({'source':source,'card_geometry':card_geometry},scene.width)
    output=Path(output_dir).resolve();output.mkdir(parents=True,exist_ok=False)
    scene_path=output/'card-scene.png';scene.save(scene_path)
    receipt={'revision':REFRAME_REVISION,'mode':'deterministic_reframe',
             **{k:evidence[k] for k in ('job','variant','source_asset_id','source_role')},
             'source':source,'source_crop_sha256':_pixels(strip),
             'protected_left_width':strip.width,'original_binding':evidence.get('original_binding'),
             'parent_receipt':{'path':str(parent_path),'sha256':sha(parent_path)},
             'right_shift_px':right_shift_px,'card_geometry':card_geometry,
             'scene':{'path':str(scene_path),'sha256':sha(scene_path),'size':list(scene.size)},
             'new_model_calls':0,'proof_level':'deterministic_reframe_of_bound_scene',
             'source_preservation':'Expanded original RGB crop restored exactly; remaining pixels translated from verified parent scene',
             'qa_status':'pending'}
    path=output/'extension-receipt.json';_write(path,receipt)
    load_extension(path,source_path)
    return path


def _load_reframe(receipt, receipt_path, source_path):
    if (receipt.get('mode')!='deterministic_reframe' or receipt.get('new_model_calls')!=0
            or receipt.get('proof_level')!='deterministic_reframe_of_bound_scene'
            or any(k in receipt for k in ('request','raw_extension','tool','attestation'))):
        raise ValueError('Invalid deterministic reframe claims')
    parent_path=_verified(receipt['parent_receipt'],receipt_path.parent)
    parent_record=json.loads(_read_text(parent_path))
    if parent_record.get('revision') not in (REVISION,SOURCE_ONLY_REVISION):
        raise ValueError('Reframe requires a direct authenticated source receipt')
    parent,evidence=load_extension(parent_path,source_path)
    expected,strip,crop=_reframed_pixels(parent,evidence,source_path,receipt['right_shift_px'])
    for key in ('job','variant','source_asset_id','source_role','original_binding'):
        if receipt.get(key)!=evidence.get(key):raise ValueError('Reframe identity differs: '+key)
    if receipt['source']!={**evidence['source'],'crop':crop}:
        raise ValueError('Reframe source geometry differs')
    _card_geometry(receipt,expected.width)
    if receipt['source_crop_sha256']!=_pixels(strip) or receipt['protected_left_width']!=strip.width:
        raise ValueError('Reframe original pixels differ')
    scene_path=_verified(receipt['scene'],receipt_path.parent)
    with _open_image(scene_path) as opened:scene=opened.convert('RGB')
    if receipt['scene']['size']!=list(expected.size) or scene.size!=expected.size or _pixels(scene)!=_pixels(expected):
        raise ValueError('Reframed scene is not the exact deterministic composite')
    return scene,{**receipt,'receipt_path':str(receipt_path),'receipt_sha256':sha(receipt_path),
                  'master_sha256':sha(source_path),'card_scene_sha256':sha(scene_path)}


def load_extension(receipt_path, source_path):
    receipt_path = Path(receipt_path).resolve()
    receipt = json.loads(_read_text(receipt_path))
    if receipt.get('revision') == REFRAME_REVISION:
        return _load_reframe(receipt,receipt_path,source_path)
    if receipt.get('revision') == SOURCE_ONLY_REVISION:
        return _load_source_only(receipt, receipt_path, source_path)
    if receipt.get('revision') != REVISION:
        raise ValueError('Unsupported extension receipt')
    request_path = _verified(receipt['request'], receipt_path.parent)
    request, source, strip = _request(request_path)
    if Path(source_path).resolve() != source:
        raise ValueError('Extension belongs to a different source')
    for key in ('job','variant','source_asset_id','source_role','source','source_crop_sha256','protected_left_width','original_binding','card_geometry','preparation_revision'):
        if receipt.get(key) != request.get(key):
            raise ValueError('Extension receipt differs from request: ' + key)
    normalization=receipt.get('normalization')
    if normalization is not None and normalization != {'method':'RGB conversion then LANCZOS resize',
            'input_size':receipt['raw_extension']['size'],'output_size':request['canvas_size'],'paste_original_crop_at':[0,0]}:
        raise ValueError('Unknown raw extension normalization')
    raw_path = _verified(receipt['raw_extension'], receipt_path.parent)
    scene_path = _verified(receipt['scene'], receipt_path.parent)
    with _open_image(scene_path) as im:
        scene = im.convert('RGB')
    if list(scene.size) != request['canvas_size'] or list(scene.size) != receipt['scene']['size']:
        raise ValueError('Card scene dimensions changed')
    if _pixels(scene.crop((0,0,strip.width,strip.height))) != _pixels(strip):
        raise ValueError('Original photograph crop was modified')
    with _open_image(raw_path) as im:
        if list(im.size) != receipt['raw_extension']['size']:
            raise ValueError('Raw extension dimensions changed')
        expected = im.convert('RGB').resize(scene.size, Image.Resampling.LANCZOS)
    expected.paste(strip, (0,0))
    if _pixels(expected) != _pixels(scene):
        raise ValueError('Scene is not the recorded deterministic composite')
    return scene, {**receipt, 'receipt_path':str(receipt_path), 'receipt_sha256':sha(receipt_path),
                   'master_sha256':sha(source), 'card_scene_sha256':sha(scene_path)}

if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    sub = parser.add_subparsers(dest='command', required=True)
    prep = sub.add_parser('prepare'); prep.add_argument('spec')
    check = sub.add_parser('preflight'); check.add_argument('request')
    original = sub.add_parser('source-only'); original.add_argument('spec')
    binding = sub.add_parser('bind'); binding.add_argument('request'); binding.add_argument('raw')
    binding.add_argument('--tool', required=True); binding.add_argument('--attestation', required=True)
    args = parser.parse_args()
    if args.command == 'preflight':
        print(preflight(args.request))
    elif args.command == 'source-only':
        print(source_only(args.spec))
    else:
        print(prepare(args.spec) if args.command == 'prepare' else bind(args.request,args.raw,args.tool,args.attestation))

#!/usr/bin/env python3
"""Separate full-photo surround outpaint provenance; originals never rescale."""
import argparse
import json
import math
import shutil
from pathlib import Path

from PIL import Image
from scent_card_extension import sha, _write, _verified, _original_binding, _pixels, _preparation_review, _validate_preparation_request, PRIMARY_PREPARATION_REVISION, preflight as card_preflight
ROOT = Path(__file__).resolve().parents[1]

REVISION = 'scent-card-surround-extension-r1'
NORMALIZATION = 'Raw RGB LANCZOS to square canvas, then exact full original RGB paste'
BOUND = ('revision', 'job', 'variant', 'source_asset_id', 'source_role', 'source',
         'canvas_size', 'placement', 'original_binding', 'feedback_revision')


def _geometry(data, image):
    size, placement = data['canvas_size'], data['placement']
    if (len(size) != 2 or any(type(v) is not int for v in size)
            or size[0] != size[1] or size[0] <= 0):
        raise ValueError('Positive integer square canvas required')
    if len(placement) != 2 or any(type(v) is not int for v in placement):
        raise ValueError('Integer original-photo placement required')
    x, y = placement
    if min(x, y) < 0 or x + image.width > size[0] or y + image.height > size[1]:
        raise ValueError('Complete original photograph must fit without resizing')
    if image.size == tuple(size):
        raise ValueError('Canvas must contain a genuinely missing outpaint region')
    if data['source']['size'] != list(image.size):
        raise ValueError('Original source dimensions changed')
    for key in ('subject_box', 'protected_box'):
        b = data['source'].get(key)
        if (not isinstance(b, list) or len(b) != 4
                or any(type(v) not in (int, float) or not math.isfinite(v) for v in b)
                or not (0 <= b[0] < b[2] <= image.width and 0 <= b[1] < b[3] <= image.height)):
            raise ValueError('Inspected original bounds required: ' + key)
    s, p = data['source']['subject_box'], data['source']['protected_box']
    if not (p[0] <= s[0] and p[1] <= s[1] and p[2] >= s[2] and p[3] >= s[3]):
        raise ValueError('Protected support bounds must include complete subject')


def prepare(spec_path):
    from inspiration_selection import preparation_lock
    spec_path = Path(spec_path).resolve()
    with preparation_lock(ROOT):
        spec = json.loads(spec_path.read_text())
        review = _preparation_review(spec, spec_path, preparing=True)
        request_path = _prepare(spec_path, review)
        from inspiration_selection import write_usage
        write_usage(ROOT, review[0]['inspiration_selection'], spec['job'], review[0]['role'], contract=review[0]['inspiration_review_contract'])
        return request_path

def _prepare(spec_path, review=None):
    spec_path = Path(spec_path).resolve()
    spec = json.loads(spec_path.read_text())
    source = _verified(spec['source'], spec_path.parent)
    import identity_gate  # AGENTS r140: a print-marked master is carded only by the gated first-try exporter
    identity_gate.refuse_marked_master(spec['source']['sha256'], 'the scent-card extension builders', __import__('compose_image_set').ROOT)
    with Image.open(source) as im:
        original = im.convert('RGB')
    request = {key: spec[key] for key in ('job', 'variant', 'source_asset_id', 'source_role')}
    request.update(revision=REVISION,
                   source={**spec['source'], 'path': str(source), 'size': list(original.size)},
                   canvas_size=spec.get('canvas_size', [original.width, original.width]),
                   placement=spec.get('placement', [0, 0]),
                   original_binding=spec.get('original_binding'),
                   feedback_revision=spec.get('feedback_revision'))
    _geometry(request, original)
    if request['original_binding']:
        request['original_binding'] = {**request['original_binding'], 'path': str(
            _original_binding(request['original_binding'], spec_path.parent))}
    side = request['canvas_size'][0]
    x, y = request['placement']
    prompt = spec.get('prompt') or (
        f'Extend this original photograph into a {side} x {side} square. '
        f'Keep the complete {original.width} x {original.height} original unchanged at '
        f'pixel position ({x}, {y}); generate only outside that rectangle. '
        'Continue the existing physical scene, surfaces, perspective and lighting naturally. '
        'No additional bottles, products, props, ingredients, text, logos, tint or blur. '
        'Do not move, crop, resize or redraw the original. Output the complete square; '
        'the original photograph will be restored pixel-for-pixel afterward.')
    if not isinstance(prompt, str) or len(prompt.strip()) < 20:
        raise ValueError('Explicit photographic continuation prompt required')
    root = (spec_path.parent / spec['output_dir']).resolve()
    root.mkdir(parents=True, exist_ok=False)
    supplied = root / ('original-source' + source.suffix)
    shutil.copyfile(source, supplied)
    if review is not None:
        prompt = review[2] + '\n' + prompt if review[0]['preparation_revision']==PRIMARY_PREPARATION_REVISION else prompt + '\n' + review[2]
    prompt_path = root / 'prompt.txt'
    prompt_path.write_text(prompt + '\n')
    request.update(prompt=prompt, prompt_file={'path': str(prompt_path), 'sha256': sha(prompt_path)},
                   source_pixels_sha256=_pixels(original),
                   model_inputs=[{'index': 1, 'path': str(supplied), 'sha256': sha(supplied)}])
    if review is not None:
        request.update(review[0]); request['model_inputs'].append(review[1])
    path = root / 'request.json'
    _write(path, request)
    return path


def _request(path):
    path = Path(path).resolve()
    request = json.loads(path.read_text())
    if request.get('revision') != REVISION:
        raise ValueError('Unsupported surround extension revision')
    source = _verified(request['source'], path.parent)
    with Image.open(source) as im:
        original = im.convert('RGB')
    _geometry(request, original)
    if _pixels(original) != request['source_pixels_sha256']:
        raise ValueError('Original photo pixels changed')
    prompt = _verified(request['prompt_file'], path.parent)
    if prompt.read_text() != request['prompt'] + '\n':
        raise ValueError('Bound prompt differs')
    inputs = request.get('model_inputs', [])
    _validate_preparation_request(request, path)
    if inputs[0]['index'] != 1:
        raise ValueError('Exactly one original-photo input required')
    for index, item in enumerate(inputs, 1):
        if item['index'] != index: raise ValueError('Model input order changed')
        _verified(item, path.parent)
    supplied = _verified(inputs[0], path.parent)
    if sha(supplied) != sha(source):
        raise ValueError('Model input is not exact original source bytes')
    if request['original_binding']:
        _original_binding(request['original_binding'], path.parent)
    return request, source, original


def _composite(raw, request, original):
    with Image.open(raw) as im:
        if im.width != im.height:
            raise ValueError('Generated surround must be square; distortion is forbidden')
        scene = im.convert('RGB').resize(tuple(request['canvas_size']), Image.Resampling.LANCZOS)
    scene.paste(original, tuple(request['placement']))
    return scene


def bind(request_path, raw_path, tool, attestation):
    request_path, raw_path = Path(request_path).resolve(), Path(raw_path).resolve()
    request, source, original = _request(request_path)
    import identity_gate  # AGENTS r140: saved requests are refused too, before anything is written
    identity_gate.refuse_marked_master(sha(source), 'the scent-card extension builders', __import__('compose_image_set').ROOT)
    if not tool or len(attestation.strip()) < 20:
        raise ValueError('Explicit tool and exact-input operator attestation required')
    root = request_path.parent
    receipt_path, scene_path = root / 'surround-extension-receipt.json', root / 'card-scene.png'
    if receipt_path.exists() or scene_path.exists():
        raise ValueError('Already bound; prepare a new request for another attempt')
    scene = _composite(raw_path, request, original)
    with Image.open(raw_path) as im:
        raw_size = list(im.size)
    retained = root / ('raw-extension' + raw_path.suffix)
    if retained != raw_path:
        if retained.exists():
            raise ValueError('Retained raw attempt already exists')
        shutil.copyfile(raw_path, retained)
    scene.save(scene_path)
    receipt = {key: request[key] for key in BOUND}
    if 'preparation_revision' in request: receipt['preparation_revision'] = request['preparation_revision']
    receipt.update(request={'path': str(request_path), 'sha256': sha(request_path)},
                   raw_extension={'path': str(retained), 'sha256': sha(retained), 'size': raw_size},
                   scene={'path': str(scene_path), 'sha256': sha(scene_path), 'size': list(scene.size)},
                   tool=tool, attestation=attestation, proof_level='operator_attestation', qa_status='pending',
                   source_preservation='Complete original RGB pixels pasted without scaling; no model preservation claim',
                   normalization=NORMALIZATION)
    _write(receipt_path, receipt)
    load_extension(receipt_path, source)
    return receipt_path


def load_extension(receipt_path, source_path):
    receipt_path = Path(receipt_path).resolve()
    receipt = json.loads(receipt_path.read_text())
    if receipt.get('revision') != REVISION:
        raise ValueError('Unsupported surround extension revision')
    if receipt.get('normalization') != NORMALIZATION:
        raise ValueError('Unknown surround normalization')
    request_path = _verified(receipt['request'], receipt_path.parent)
    request, source, original = _request(request_path)
    if Path(source_path).resolve() != source:
        raise ValueError('Surround extension belongs to a different source')
    for key in (*BOUND, 'preparation_revision'):
        if receipt.get(key) != request.get(key):
            raise ValueError('Receipt differs from bound request: ' + key)
    raw = _verified(receipt['raw_extension'], receipt_path.parent)
    scene_path = _verified(receipt['scene'], receipt_path.parent)
    with Image.open(raw) as im:
        if list(im.size) != receipt['raw_extension']['size']:
            raise ValueError('Raw dimensions changed')
    with Image.open(scene_path) as im:
        scene = im.convert('RGB')
    if list(scene.size) != request['canvas_size'] or list(scene.size) != receipt['scene']['size']:
        raise ValueError('Scene dimensions changed')
    if _pixels(scene) != _pixels(_composite(raw, request, original)):
        raise ValueError('Scene is not the recorded deterministic composite')
    x, y = request['placement']
    evidence = {**receipt, 'receipt_path': str(receipt_path), 'receipt_sha256': sha(receipt_path),
                'master_sha256': sha(source), 'card_scene_sha256': sha(scene_path)}
    for kind in ('subject', 'protected'):
        evidence['native_' + kind + '_box'] = [
            value + (x if i % 2 == 0 else y)
            for i, value in enumerate(request['source'][kind + '_box'])]
    return scene, evidence


load_surround_extension = load_extension

if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    sub = parser.add_subparsers(dest='command', required=True)
    prep = sub.add_parser('prepare'); prep.add_argument('spec')
    check = sub.add_parser('preflight'); check.add_argument('request')
    binding = sub.add_parser('bind'); binding.add_argument('request'); binding.add_argument('raw')
    binding.add_argument('--tool', required=True); binding.add_argument('--attestation', required=True)
    args = parser.parse_args()
    print(card_preflight(args.request, loader=_request) if args.command == 'preflight' else prepare(args.spec) if args.command == 'prepare'
          else bind(args.request, args.raw, args.tool, args.attestation))

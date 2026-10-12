"""Opt-in authentic input sheets for grouped bag/jewellery roles (AGENTS r120).

For marked grouped roles only, r120 supersedes r118's direct-originals and no-mosaic clause and
authorizes no retry (docs/proposals/authentic-input-sheets-r1.md). Absent `input_sheets`, contracts, prompts, request
bodies and ids stay byte-identical. `stage` is the only writer; validation and request replay
only read and re-render in memory. Each sheet copies every original's decoded RGBA pixels,
alpha included, unchanged onto a neutral canvas: no resize, crop, recolour, rotation, mask,
text or overlay on an authentic rectangle.
"""
import argparse
import hashlib
import io
import json
import math
import os
from pathlib import Path

from PIL import Image

import variant_group

REVISION = 'authentic-input-sheets-r1'
SCHEMA = 'authentic-input-sheets-manifest-r1'
MAX_INPUTS = 5  # built-in imagegen referenced_image_paths limit
MAX_SHEETS = 3  # the creative original and the final guide stay separate direct inputs
LAYOUT = {'max_sheets': MAX_SHEETS, 'margin': 32, 'gap': 32, 'background': [128, 128, 128, 255], 'mode': 'RGBA', 'format': 'PNG'}
MODES = ('1', 'L', 'LA', 'P', 'RGB', 'RGBA')  # decode to RGBA without colour conversion
SHOW = "- Show all {} variants once each, unblended (image.tile): {}; own originals' colors/details override palette; sheet margins aren't scene."
LIMIT = ('{} model inputs exceed the image tool limit of 5; never drop or truncate one. A grouped bag/jewellery role '
         'may stage authentic sheets (scripts/input_sheets.py stage <contract>) and add the printed input_sheets marker '
         '(AGENTS r120); a rejected call is still never retried automatically.')


def _sha(data):
    return hashlib.sha256(data).hexdigest()


def require_count(inputs):
    """Fresh preparation and unbound preflight only; verified bound history is exempt."""
    if len(inputs) > MAX_INPUTS:
        raise ValueError(LIMIT.format(len(inputs)))


def _originals(d, root):
    """Shown variants' (path, sha256) originals in variant order, de-duplicated like variant_group.check_sources."""
    g = variant_group.validate(d)
    if g is None or d.get('role') not in g['grouped_roles']:
        raise ValueError('input_sheets applies only to grouped bag/jewellery roles')
    pairs = []
    for v in variant_group.shown(d, g):
        for ref in v['identity']['references']:
            key = ((root / ref['path']).resolve(), ref['sha256'])
            if key not in pairs:
                pairs.append(key)
    return g, pairs


def _decode(path, sha):
    """One original's decoded RGBA pixels exactly as stored, its mode and ICC profile."""
    data = path.read_bytes() if path.is_file() else b''
    if _sha(data) != sha:
        raise ValueError(f'Authentic original bytes changed or missing: {path}')
    with Image.open(io.BytesIO(data)) as im:
        if getattr(im, 'n_frames', 1) != 1 or im.mode not in MODES:
            raise ValueError(f'{path}: only single-frame {"/".join(MODES)} originals copy without recolouring; send it directly')
        if im.getexif().get(0x0112, 1) != 1:
            raise ValueError(f'{path}: EXIF orientation would rotate the original; send it directly')
        return im.mode, im.info.get('icc_profile'), im.convert('RGBA')


def _partition(profiles):
    """Contiguous chunks in variant order, at most MAX_SHEETS, never across an ICC profile change.

    Each same-profile run gets a sheet; a spare sheet splits the earliest largest run only while
    that shrinks the largest sheet. Runs split as evenly as possible, earlier chunks larger, so a
    single profile keeps the historical min(3, n) split.
    """
    runs = []
    for i, icc in enumerate(profiles):
        if runs and profiles[runs[-1][0]] == icc:
            runs[-1].append(i)
        else:
            runs.append([i])
    if len(runs) > MAX_SHEETS:
        raise ValueError(f'{len(runs)} contiguous colour-profile runs exceed {MAX_SHEETS} sheets; sheets never '
                         'convert or resample, so this group cannot be staged')
    counts = [1] * len(runs)
    largest = lambda: max(math.ceil(len(run) / k) for run, k in zip(runs, counts))
    while sum(counts) < MAX_SHEETS:
        top = largest()
        r = next(i for i, (run, k) in enumerate(zip(runs, counts)) if math.ceil(len(run) / k) == top)
        counts[r] += 1
        if largest() == top:
            counts[r] -= 1
            break
    chunks = []
    for run, k in zip(runs, counts):
        sizes = [len(run) // k + (i < len(run) % k) for i in range(k)]
        chunks += [run[sum(sizes[:i]):sum(sizes[:i + 1])] for i in range(k)]
    return chunks


def _grid(sizes):
    """Row-major near-square grid; each original at its cell's top-left at native size."""
    margin, gap = LAYOUT['margin'], LAYOUT['gap']
    cols = math.ceil(math.sqrt(len(sizes)))
    rows = math.ceil(len(sizes) / cols)
    widths = [max(w for w, _ in sizes[c::cols]) for c in range(cols)]
    heights = [max(h for _, h in sizes[r * cols:(r + 1) * cols]) for r in range(rows)]
    boxes = []
    for i, (w, h) in enumerate(sizes):
        r, c = divmod(i, cols)
        x, y = margin + sum(widths[:c]) + gap * c, margin + sum(heights[:r]) + gap * r
        boxes.append([x, y, x + w, y + h])
    return [2 * margin + sum(widths) + gap * (cols - 1), 2 * margin + sum(heights) + gap * (rows - 1)], boxes


def _expected(d, root):
    """Deterministic manifest (sheet sha256 unset) and in-memory canvases from the complete ordered originals."""
    root = Path(root).resolve()
    g, pairs = _originals(d, root)
    extra = len((d.get('drive_reference_review') or {}).get('selected_file_ids') or []) + 1  # creative(s) + guide
    if len(pairs) + extra <= MAX_INPUTS:
        raise ValueError('Direct originals already fit the image tool limit; send them directly without sheets')
    originals, images, profiles = [], [], []
    for path, sha in pairs:
        if not path.is_relative_to(root):
            raise ValueError(f'Authentic original outside project: {path}')
        mode, icc, image = _decode(path, sha)
        originals.append({'path': str(path.relative_to(root)), 'sha256': sha, 'size': list(image.size), 'mode': mode,
                          'icc_sha256': _sha(icc) if icc else None})
        images.append(image)
        profiles.append(icc)
    chunks = _partition(profiles)
    if len(chunks) + extra > MAX_INPUTS:
        raise ValueError('Sheets plus creative and guide inputs would still exceed the image tool limit')
    sheets, canvases = [], []
    for number, chunk in enumerate(chunks, 1):
        size, boxes = _grid([images[i].size for i in chunk])
        canvas = Image.new('RGBA', tuple(size), tuple(LAYOUT['background']))
        for i, box in zip(chunk, boxes):
            canvas.paste(images[i], tuple(box[:2]))  # no mask: exact RGBA copy, alpha included
        sheets.append({'index': number, 'path': f'sheet-{number}.png', 'sha256': None, 'size': size,
                       'tiles': [{'tile': t, 'original': i, 'sha256': pairs[i][1], 'box': box}
                                 for t, (i, box) in enumerate(zip(chunk, boxes), 1)]})
        canvases.append((canvas, profiles[chunk[0]]))
    group = json.dumps(g, sort_keys=True, ensure_ascii=False, separators=(',', ':')).encode()
    return {'schema': SCHEMA, 'revision': REVISION, 'job': d['job'], 'role': d['role'],
            'variant_group_sha256': _sha(group), 'layout': LAYOUT, 'originals': originals, 'sheets': sheets}, canvases


def stage(contract_path, root, out=None):
    """The only writer: render sheets and manifest into a new folder once; returns the contract marker."""
    contract_path, root = Path(contract_path).resolve(), Path(root).resolve()
    d = json.loads(contract_path.read_text())
    variant_group.check_sources(d, contract_path, root)  # authentic identities and direct product_inputs first
    manifest, canvases = _expected(d, root)
    folder = (Path(out).resolve() if out else contract_path.parent / 'input-sheets'
              / f"{d['job']}-{d['role']}-{manifest['variant_group_sha256'][:12]}")
    if not folder.is_relative_to(root) or folder.exists():
        raise ValueError(f'{folder} exists or is outside the project; staged input sheets are immutable')
    folder.mkdir(parents=True)
    for sheet, (canvas, icc) in zip(manifest['sheets'], canvases):
        buffer = io.BytesIO()
        canvas.save(buffer, format='PNG', **({'icc_profile': icc} if icc else {}))
        (folder / sheet['path']).write_bytes(buffer.getvalue())
        sheet['sha256'] = _sha(buffer.getvalue())
    data = (json.dumps(manifest, ensure_ascii=False, indent=2) + '\n').encode()
    (folder / 'manifest.json').write_bytes(data)
    return {'revision': REVISION, 'manifest': {'path': os.path.relpath(folder / 'manifest.json', contract_path.parent),
                                               'sha256': _sha(data)}}


def model_inputs(d, contract_path, root):
    """Read-only: verify the pinned manifest and every sheet's full canvas; None when unmarked."""
    if 'input_sheets' not in d:
        return None
    marker, root = d['input_sheets'], Path(root).resolve()
    pin = marker.get('manifest') if isinstance(marker, dict) else None
    if (set(marker if isinstance(marker, dict) else ()) != {'revision', 'manifest'} or marker['revision'] != REVISION
            or not isinstance(pin, dict) or set(pin) != {'path', 'sha256'} or not isinstance(pin['path'], str)):
        raise ValueError('input_sheets requires {revision: ' + REVISION + ', manifest: {path, sha256}}')
    path = (Path(contract_path).resolve().parent / pin['path']).resolve()
    data = path.read_bytes() if path.is_file() and path.is_relative_to(root) else b''
    if _sha(data) != pin['sha256']:
        raise ValueError('input_sheets manifest bytes changed, missing or outside project')
    manifest, canvases = _expected(d, root)
    inputs = []
    for sheet, (canvas, icc) in zip(manifest['sheets'], canvases):
        file = path.parent / sheet['path']
        if not file.is_file():
            raise ValueError(f'Input sheet {sheet["index"]} missing')
        raw = file.read_bytes()
        sheet['sha256'] = _sha(raw)
        with Image.open(io.BytesIO(raw)) as im:  # full canvas: every tile, margin and gap, alpha included
            same = (im.format == 'PNG' and im.mode == 'RGBA' and im.size == canvas.size
                    and im.info.get('icc_profile') == icc and im.tobytes() == canvas.tobytes())
        if not same:
            raise ValueError(f'Input sheet {sheet["index"]} pixels differ from its authentic originals')
        inputs.append({'path': str(file.relative_to(root)), 'sha256': sheet['sha256'], 'use': 'identity_material_only',
                       'input_sheet': sheet['index'], 'tiles': [{k: t[k] for k in ('tile', 'sha256', 'box')} for t in sheet['tiles']]})
    if json.loads(data) != manifest:
        raise ValueError('input_sheets manifest differs from the deterministic layout of the complete ordered originals')
    return inputs


def clause(d, inputs):
    """Marked grouped roles: per-variant image.tile groups in variant order; None when unmarked."""
    if 'input_sheets' not in d:
        return None
    positions = {}
    for x in inputs:
        for t in x.get('tiles', ()):
            positions.setdefault(t['sha256'], []).append(f"{x['index']}.{t['tile']}")
    g, groups = variant_group.validate(d), []
    for v in g['variants']:
        found = list(dict.fromkeys(p for r in v['identity']['references'] for p in positions.get(r['sha256'], [])))
        if not found:
            raise ValueError('Variant ' + v['id'] + ' has no input sheet tile')
        groups.append(','.join(found))
    return SHOW.format(len(g['variants']), '|'.join(groups))


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest='command', required=True)
    s = sub.add_parser('stage', help='write sheets and manifest once; print the contract marker')
    s.add_argument('contract')
    s.add_argument('--out')
    v = sub.add_parser('verify', help='read-only check of a marked contract; prints its sheet model inputs')
    v.add_argument('contract')
    args = p.parse_args()
    root = Path(__file__).resolve().parents[1]
    if args.command == 'stage':
        print(json.dumps({'input_sheets': stage(args.contract, root, args.out)}, indent=2))
    else:
        path = Path(args.contract).resolve()
        print(json.dumps(model_inputs(json.loads(path.read_text()), path, root), indent=2))


if __name__ == '__main__':
    main()

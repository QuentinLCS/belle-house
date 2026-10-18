"""Opt-in authentic input sheets for variant_group bag/jewellery roles (AGENTS r120).

For marked roles only, r120 supersedes r118's direct-originals and no-mosaic clause and
authorizes no retry (docs/proposals/authentic-input-sheets-r1.md). Grouped roles pack every
variant's originals; focus roles pack only the focus variant's own originals. Absent
`input_sheets`, contracts, prompts, request bodies and ids stay byte-identical. `stage` is the
only writer; validation and request replay only read and re-render in memory. Each sheet copies
every original's decoded RGBA pixels, alpha included, unchanged onto a neutral canvas: no
resize, crop, recolour, rotation, mask, text or overlay on an authentic rectangle.

A contract without a variant_group may instead opt in with IDENTITY_REVISION: the same sheets pack
every reference of its one existing jewelry_identity/handbag_identity, in reference order, and its
model-input product_inputs must be exactly those originals. The grouped r1 path is unchanged.

COPY_REVISION is a separate, explicitly authorized opt-in for grouped roles whose native originals
cannot fit MAX_SHEETS lossless sheets (docs/proposals/smaller-input-copies-r1.md). Each original gets a
smaller AI-input copy (LANCZOS in its own mode, ICC bytes unchanged, never upscaled, cropped or
recoloured) that the sheets then copy losslessly. These are not lossless original pixels; the native
originals stay unchanged and remain the source authority. Only `stage-copies` writes them; r1 and
identity-r1 never fall back to it.

NORMALIZED_REVISION is a further, separately authorized opt-in for a grouped role whose originals carry
more ICC profiles than MAX_SHEETS can keep apart (docs/proposals/normalized-input-copies-r1.md). Each copy's
RGB channels are converted from its embedded profile to one pinned sRGB target (profileless RGB is
recorded as assumed sRGB); alpha is never colour-transformed. Copies are resized like COPY_REVISION. Only
`stage-normalized` writes them; no other route converts profiles or falls back to it.

AUTO_REVISION is the standing-policy route for grouped roles (docs/proposals/automatic-input-copies-r1.md):
`stage-auto`, under the one root-adopted policy receipt at POLICY_PATH, decides by arithmetic on header-probed
native sizes and profiles alone, without allocating any candidate canvas: direct originals when they fit (no
marker), else native lossless sheets when every sheet is within AUTO_SHEET_PIXELS, else the same ICC-preserving
smaller copies as COPY_REVISION at the largest integer max_edge in AUTO_EDGE that fits, else, only when distinct
profiles exceed the sheet budget, the same sRGB copies as NORMALIZED_REVISION. Only capacity arithmetic moves to
the next strategy; every integrity, identity, mode, profile or policy failure stops preparation. The scoped
routes above, their receipts and their manifests are unchanged and never route here.

AUTO_ROW_REVISION (AGENTS r136) runs the same engine for row_product_group contracts (every role, every member's
originals) under its own receipt at POLICY_PATH_R2, only through image_request prepare. Its manifests name members and
the row group; r1 manifests, receipt and scope are untouched, and no other route accepts a row group.

AUTO_ADDITIONAL_REVISION (r3) runs the same engine, only through image_request prepare, for exactly the five
additional-generation roles listed in AUTO_ADDITIONAL_ROLES, under its own receipt at POLICY_PATH_R3: grouped roles, plus
the two approved focus-alone roles in AUTO_ADDITIONAL_FOCUS_ROLES, which pack only the focus variant's originals and pin
their job's adopted variant-group-revision receipt. Its derived
name and manifest exclude the authority pin, and preview() renders the same sheets into a hashing sink so request-id
prints the exact id prepare produces without staging. It grants no attempt; r1/r2 are unchanged.
"""
import argparse
import hashlib
import io
import json
import math
import os
from pathlib import Path

from PIL import Image

import row_product_group
import variant_group

REVISION = 'authentic-input-sheets-r1'
# One existing bag/jewellery identity whose required originals alone exceed the tool limit.
IDENTITY_REVISION = 'authentic-input-sheets-identity-r1'
IDENTITY_KEYS = {'jewelry': 'jewelry_identity', 'handbag': 'handbag_identity'}
SCHEMA = 'authentic-input-sheets-manifest-r1'
MAX_INPUTS = 5  # built-in imagegen referenced_image_paths limit
MAX_SHEETS = 3  # the creative original and the final guide stay separate direct inputs
LAYOUT = {'max_sheets': MAX_SHEETS, 'margin': 32, 'gap': 32, 'background': [128, 128, 128, 255], 'mode': 'RGBA', 'format': 'PNG'}
MODES = ('1', 'L', 'LA', 'P', 'RGB', 'RGBA')  # decode to RGBA without colour conversion
# Recorded only when more than MAX_SHEETS contiguous runs force sheets to gather each colour
# profile's originals; tiles keep their logical original index, so historical manifests are unchanged.
PROFILE_PACKING = 'colour-profile-groups-r1'
SHOW = "- Show all {} variants once each, unblended (image.tile): {}; own originals' colors/details override palette; sheet margins aren't scene."
ROW_SHOW = "- Show all {} distinct products together, once each, unblended (image.tile): {}; own originals' construction/colors override palette; sheet margins aren't scene."
LIMIT = ('{} model inputs exceed the image tool limit of 5; never drop or truncate one. A variant_group bag/jewellery role '
         'may stage authentic sheets (scripts/input_sheets.py stage <contract>) and add the printed input_sheets marker '
         '(AGENTS r120); a rejected call is still never retried automatically.')
# smaller-input-copies-r1: explicit, receipt-pinned grouped roles only; never an automatic fallback.
COPY_REVISION = 'smaller-input-copies-r1'
COPY_SCHEMA = 'smaller-input-copies-manifest-r1'
COPY_MODES = ('L', 'LA', 'RGB', 'RGBA')  # resampled in their own mode: no palette, bit-depth or colour conversion
COPY_EDGE = (256, 2048)  # allowed explicit max_edge
COPY_SHEET_PIXELS = 40_000_000  # refuse, never shrink further, above this per sheet
AUTHORIZATION_SCHEMA = 'scoped-user-instruction-receipt-r1'
COPY_POLICY = {'resample': 'PIL.Image.Resampling.LANCZOS', 'reducing_gap': None,
               'size': 'long edge = max_edge; short edge = round half up of native short * max_edge / native long, '
                       'at least 1; originals already within max_edge are copied unresampled, never upscaled',
               'colour': 'resampled in the native mode; ICC bytes copied unchanged; no profile conversion',
               'format': 'PNG'}
COPY_NOTE = ('Smaller AI-input copies of the authentic originals, not lossless original pixels. The native originals '
             'are unchanged and remain the source authority; provider handling of these dimensions is untested.')
# normalized-input-copies-r1: explicit, receipt-pinned grouped roles only; never an automatic fallback.
NORMALIZED_REVISION = 'normalized-input-copies-r1'
NORMALIZED_SCHEMA = 'normalized-input-copies-manifest-r1'
NORMALIZED_MODES = ('RGB', 'RGBA')
NORMALIZED_COLOUR = 'sRGB'
NORMALIZED_POLICY = {
    'resample': COPY_POLICY['resample'], 'reducing_gap': None, 'size': COPY_POLICY['size'],
    'colour': ('RGB channels converted from the embedded ICC profile to the pinned sRGB target with LittleCMS '
               '(PIL.ImageCms), relative colorimetric intent, before resizing; profileless RGB is assumed sRGB and not '
               'transformed; unreadable or non-RGB profiles are refused, never stripped'),
    'alpha': 'never colour-transformed; carried unchanged and resampled with the image only when the copy is smaller',
    'target_profile': "LittleCMS createProfile('sRGB') with ICC header creation date and profile ID zeroed",
    'format': 'PNG with the target profile embedded'}
NORMALIZED_NOTE = ('Smaller sRGB-normalized AI-input copies of the authentic originals, not lossless original pixels or '
                   'colours. The native originals are unchanged and remain the source authority; provider handling of '
                   'these dimensions is untested.')


def _sha(data):
    return hashlib.sha256(data).hexdigest()


def require_count(inputs):
    """Fresh preparation and unbound preflight only; verified bound history is exempt."""
    if len(inputs) > MAX_INPUTS:
        raise ValueError(LIMIT.format(len(inputs)))


def _source(d, revision=None):
    """('group', group) for variant_group contracts, ('identity', (field, identity)) for one bag/jewellery
    identity opted in with IDENTITY_REVISION (the marker, or stage's explicit request); anything else
    keeps the historical refusal."""
    marker = d.get('input_sheets')
    revision = revision or (marker.get('revision') if isinstance(marker, dict) else None)
    row = row_product_group.validate(d)
    if row is not None:
        # AGENTS r136: a joint row's inputs come only from AUTO_ROW_REVISION through image_request prepare.
        if revision != AUTO_ROW_REVISION:
            raise ValueError('row_product_group inputs use only ' + AUTO_ROW_REVISION
                             + ' through image_request prepare; no manual or other input-sheet route')
        return 'row', row
    if revision == AUTO_ROW_REVISION:
        raise ValueError(AUTO_ROW_REVISION + ' covers only row_product_group contracts')
    g = variant_group.validate(d)
    if g is not None:
        if revision == IDENTITY_REVISION:
            raise ValueError(IDENTITY_REVISION + ' applies only to a single identity without variant_group; grouped roles use ' + REVISION)
        return 'group', g
    if revision != IDENTITY_REVISION:
        raise ValueError('input_sheets applies only to variant_group bag/jewellery roles')
    field = IDENTITY_KEYS.get(d.get('product_type'))
    identity = d.get(field) if field else None
    if not isinstance(identity, dict) or not isinstance(identity.get('references'), list) or not identity['references']:
        raise ValueError(IDENTITY_REVISION + ' requires an explicit jewelry or handbag contract with its referenced identity')
    return 'identity', (field, identity)


def _revision(kind):
    return REVISION if kind == 'group' else IDENTITY_REVISION


def _canonical_sha(value):
    return _sha(json.dumps(value, sort_keys=True, ensure_ascii=False, separators=(',', ':')).encode())


def _originals(d, root, contract_path=None, revision=None):
    """Shown variants' (path, sha256) originals in variant order, de-duplicated like variant_group.check_sources.

    Grouped roles show every variant; focus roles only the focus variant, so an unshown
    variant's originals never reach a focus sheet. A marked single identity packs every one of
    its references in order, and its model-input product_inputs must be exactly those originals."""
    kind, source = _source(d, revision)
    refs = ([r for v in variant_group.shown(d, source) for r in v['identity']['references']] if kind == 'group'
            else row_product_group.references(source) if kind == 'row' else source[1]['references'])
    if kind == 'identity' and any(not isinstance(r, dict) or not isinstance(r.get('path'), str)
                                  or not isinstance(r.get('sha256'), str) for r in refs):
        raise ValueError('Identity references need path and sha256')
    pairs = []
    for ref in refs:
        key = ((root / ref['path']).resolve(), ref['sha256'])
        if key not in pairs:
            pairs.append(key)
    if kind == 'identity':
        if contract_path is None:
            raise ValueError('Single-identity sheets need the contract path to check its product_inputs')
        base = Path(contract_path).resolve().parent
        actual = [((base / x['path']).resolve(), x.get('sha256')) for x in d.get('product_inputs', [])
                  if isinstance(x, dict) and x.get('model_input') and isinstance(x.get('path'), str)]
        if actual != pairs:
            raise ValueError('Model inputs must be exactly the identity authentic originals, in reference order')
    return kind, source, pairs


def _orientation(im, path, refusal, unspecified_ok=False):
    """EXIF orientation absent or 1 is native. Only automatic-input-copies-r2 (unspecified_ok) also reads 0, an
    out-of-range 'unspecified' value that Pillow and viewers never transform; 2-8 and any other value stay refused."""
    value = im.getexif().get(0x0112, 1)
    if value != 1 and not (unspecified_ok and type(value) is int and value == 0):
        raise ValueError(f'{path}: EXIF orientation would rotate the original; {refusal}')


def _decode(path, sha, unspecified_ok=False):
    """One original's decoded RGBA pixels exactly as stored, its mode and ICC profile."""
    data = path.read_bytes() if path.is_file() else b''
    if _sha(data) != sha:
        raise ValueError(f'Authentic original bytes changed or missing: {path}')
    with Image.open(io.BytesIO(data)) as im:
        if getattr(im, 'n_frames', 1) != 1 or im.mode not in MODES:
            raise ValueError(f'{path}: only single-frame {"/".join(MODES)} originals copy without recolouring; send it directly')
        _orientation(im, path, 'send it directly', unspecified_ok)
        return im.mode, im.info.get('icc_profile'), im.convert('RGBA')


def _partition(profiles, limit=MAX_SHEETS):
    """Chunks of original indices, at most limit (MAX_SHEETS unless AUTO_REVISION's budget is smaller),
    never mixing two ICC profiles.

    Up to MAX_SHEETS contiguous same-profile runs keep the historical contiguous split. More runs
    gather each profile's originals (profiles in first-appearance order, originals in variant
    order within it); tiles keep their logical original index, so nothing is reordered for the
    prompt. More than MAX_SHEETS distinct profiles cannot be staged. A spare sheet splits the
    earliest largest group only while that shrinks the largest sheet, as evenly as possible,
    earlier chunks larger, so a single profile keeps the historical min(3, n) split.
    """
    runs = []
    for i, icc in enumerate(profiles):
        if runs and profiles[runs[-1][0]] == icc:
            runs[-1].append(i)
        else:
            runs.append([i])
    if len(runs) > limit:
        groups = {}
        for i, icc in enumerate(profiles):
            groups.setdefault(icc, []).append(i)
        if len(groups) > limit:
            raise ValueError(f'{len(groups)} distinct colour profiles exceed {limit} sheets; sheets never '
                             'convert or resample, so this group cannot be staged')
        runs = list(groups.values())
    counts = [1] * len(runs)
    largest = lambda: max(math.ceil(len(run) / k) for run, k in zip(runs, counts))
    while sum(counts) < limit:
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


def _expected(d, root, contract_path=None, revision=None):
    """Deterministic manifest (sheet sha256 unset) and in-memory canvases from the complete ordered originals."""
    root = Path(root).resolve()
    kind, g, pairs = _originals(d, root, contract_path, revision)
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
    require_rgba_sheet_profile([o['mode'] for o in originals], profiles)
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
    if kind == 'group':
        group = json.dumps(g, sort_keys=True, ensure_ascii=False, separators=(',', ':')).encode()
        manifest = {'schema': SCHEMA, 'revision': REVISION, 'job': d['job'], 'role': d['role'],
                    'variant_group_sha256': _sha(group), 'layout': LAYOUT, 'originals': originals, 'sheets': sheets}
    else:
        field, identity = g
        manifest = {'schema': SCHEMA, 'revision': IDENTITY_REVISION, 'job': d['job'], 'role': d['role'],
                    'identity_field': field, 'identity_sha256': _canonical_sha(identity), 'layout': LAYOUT,
                    'originals': originals, 'sheets': sheets}
    if sum(chunks, []) != list(range(len(pairs))):
        manifest['packing'] = PROFILE_PACKING
    return manifest, canvases


def _manual(d):
    """Writers only: an exactly listed additional-generation role is prepared only by automatic-input-copies-r3."""
    if _additional(d):
        raise ValueError('automatic-input-copies-r3 roles are prepared only through image_request prepare; '
                         'no manual stage route')


def stage(contract_path, root, out=None, identity=False):
    """The only writer: render sheets and manifest into a new folder once; returns the contract marker.

    identity=True opts one bag/jewellery identity without variant_group into IDENTITY_REVISION."""
    contract_path, root = Path(contract_path).resolve(), Path(root).resolve()
    d = json.loads(contract_path.read_text())
    _manual(d)
    requested = IDENTITY_REVISION if identity else None
    kind, source = _source(d, requested)
    if kind == 'group':
        variant_group.check_sources(d, contract_path, root)  # authentic identities and direct product_inputs first
    else:
        from product_types import validate_product_identity
        views = d.get(source[0].replace('_identity', '_views')) or ('front',)
        validate_product_identity(source[1], root, required_views=views)  # real source/hash checks first
    manifest, canvases = _expected(d, root, contract_path, requested)
    pin = manifest['variant_group_sha256'] if kind == 'group' else manifest['identity_sha256']
    folder = (Path(out).resolve() if out else contract_path.parent / 'input-sheets'
              / f"{d['job']}-{d['role']}-{pin[:12]}")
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
    return {'revision': _revision(kind), 'manifest': {'path': os.path.relpath(folder / 'manifest.json', contract_path.parent),
                                                      'sha256': _sha(data)}}


def _pinned(pin, base, root, what):
    """(path, bytes) of a {path, sha256} pin relative to base, inside the project and unchanged."""
    if (not isinstance(pin, dict) or set(pin) != {'path', 'sha256'} or not isinstance(pin['path'], str)
            or not isinstance(pin['sha256'], str)):
        raise ValueError(what + ' requires {path, sha256}')
    path = (Path(base) / pin['path']).resolve()
    data = path.read_bytes() if path.is_file() and path.is_relative_to(root) else b''
    if _sha(data) != pin['sha256']:
        raise ValueError(what + ' bytes changed, missing or outside project')
    return path, data


def _copy_scope(d, contract_path, root, authorization, max_edge):
    """Group, ordered originals and project-relative authorization pin; refuses anything but an explicitly
    authorized grouped role of this exact job, role, variant count and original count."""
    kind, g = _source(d, COPY_REVISION)
    if d['role'] not in g['grouped_roles']:
        raise ValueError(COPY_REVISION + ' applies only to grouped roles; focus roles keep ' + REVISION)
    if type(max_edge) is not int or not COPY_EDGE[0] <= max_edge <= COPY_EDGE[1]:
        raise ValueError(f'{COPY_REVISION} needs an explicit integer max_edge within {COPY_EDGE[0]}..{COPY_EDGE[1]}')
    _, _, pairs = _originals(d, root, contract_path, COPY_REVISION)
    path, data = _pinned(authorization, Path(contract_path).resolve().parent, root, COPY_REVISION + ' authorization')
    try:
        receipt = json.loads(data)
    except ValueError as error:
        raise ValueError(COPY_REVISION + ' authorization is not JSON') from error
    scope = receipt.get('scope') if isinstance(receipt, dict) else None
    reply = receipt.get('exact_user_reply') if isinstance(receipt, dict) else None
    if (not isinstance(receipt, dict) or receipt.get('schema') != AUTHORIZATION_SCHEMA
            or not isinstance(reply, str) or not reply.strip()
            or not isinstance(scope, dict) or scope.get('job') != d['job'] or not isinstance(scope.get('roles'), list)
            or d['role'] not in scope['roles'] or type(scope.get('variants')) is not int
            or scope['variants'] != len(g['variants']) or type(scope.get('authentic_originals')) is not int
            or scope['authentic_originals'] != len(pairs)):
        raise ValueError(COPY_REVISION + ' authorization does not explicitly cover this job, role, variant count and original count')
    return g, pairs, {'path': str(path.relative_to(root)), 'sha256': authorization['sha256']}


def _native(path, sha, unspecified_ok=False):
    """One original decoded in its own mode, unchanged on disk, with its ICC profile."""
    data = path.read_bytes() if path.is_file() else b''
    if _sha(data) != sha:
        raise ValueError(f'Authentic original bytes changed or missing: {path}')
    with Image.open(io.BytesIO(data)) as im:
        if getattr(im, 'n_frames', 1) != 1 or im.mode not in COPY_MODES:
            raise ValueError(f'{path}: only single-frame {"/".join(COPY_MODES)} originals resample without conversion; refused')
        _orientation(im, path, 'refused', unspecified_ok)
        im.load()
        return im.mode, im.info.get('icc_profile'), im.copy()


def copy_size(size, max_edge):
    """Native aspect, long edge max_edge, short edge rounded half up; never larger than native."""
    w, h = size
    long = max(w, h)
    if long <= max_edge:
        return w, h
    short = max(1, (2 * min(w, h) * max_edge + long) // (2 * long))
    return (max_edge, short) if w >= h else (short, max_edge)


def _expected_copies(d, root, contract_path, max_edge, authorization):
    """Deterministic manifest (file sha256 unset), smaller copies and canvases from the complete ordered originals."""
    root = Path(root).resolve()
    g, pairs, auth = _copy_scope(d, contract_path, root, authorization, max_edge)
    extra = len((d.get('drive_reference_review') or {}).get('selected_file_ids') or []) + 1  # creative(s) + guide
    if len(pairs) + extra <= MAX_INPUTS:
        raise ValueError('Direct originals already fit the image tool limit; send them directly without sheets')
    owner = {}
    for v in g['variants']:
        for ref in v['identity']['references']:
            owner.setdefault(((root / ref['path']).resolve(), ref['sha256']), (v['id'], ref.get('id')))
    originals, copies, smalls, profiles = [], [], [], []
    for n, (path, sha) in enumerate(pairs):
        if not path.is_relative_to(root):
            raise ValueError(f'Authentic original outside project: {path}')
        mode, icc, image = _native(path, sha)
        size = copy_size(image.size, max_edge)
        small = image if size == image.size else image.resize(size, Image.Resampling.LANCZOS)
        icc_sha = _sha(icc) if icc else None
        originals.append({'path': str(path.relative_to(root)), 'sha256': sha, 'size': list(image.size), 'mode': mode,
                          'icc_sha256': icc_sha, 'variant': owner[(path, sha)][0], 'ref_id': owner[(path, sha)][1]})
        copies.append({'original': n, 'path': f'copies/copy-{n + 1:02d}.png', 'sha256': None, 'size': list(size),
                       'mode': mode, 'icc_sha256': icc_sha, 'resampled': size != image.size})
        smalls.append((small, icc))
        profiles.append(icc)
        del image  # one native decode at a time
    require_rgba_sheet_profile([o['mode'] for o in originals], profiles)  # copies keep it; their sheets are RGBA
    chunks = _partition(profiles)
    if len(chunks) + extra > MAX_INPUTS:
        raise ValueError('Sheets plus creative and guide inputs would still exceed the image tool limit')
    sheets, canvases = [], []
    for number, chunk in enumerate(chunks, 1):
        size, boxes = _grid([smalls[i][0].size for i in chunk])
        if size[0] * size[1] > COPY_SHEET_PIXELS:
            raise ValueError(f'Copy sheet {number} has {size[0] * size[1]} pixels, above {COPY_SHEET_PIXELS}; '
                             'choose an explicitly smaller max_edge')
        canvas = Image.new('RGBA', tuple(size), tuple(LAYOUT['background']))
        for i, box in zip(chunk, boxes):
            canvas.paste(smalls[i][0].convert('RGBA'), tuple(box[:2]))  # no mask: exact copy pixels, alpha included
        sheets.append({'index': number, 'path': f'sheet-{number}.png', 'sha256': None, 'size': size,
                       'tiles': [{'tile': t, 'original': i, 'sha256': pairs[i][1], 'copy_sha256': None, 'box': box}
                                 for t, (i, box) in enumerate(zip(chunk, boxes), 1)]})
        canvases.append((canvas, profiles[chunk[0]]))
    index = {pair: n for n, pair in enumerate(pairs)}
    variants = [{'id': v['id'], 'identity_sha256': _canonical_sha(v['identity']),
                 'originals': list(dict.fromkeys(index[((root / r['path']).resolve(), r['sha256'])]
                                                 for r in v['identity']['references']))} for v in g['variants']]
    group = json.dumps(g, sort_keys=True, ensure_ascii=False, separators=(',', ':')).encode()
    manifest = {'schema': COPY_SCHEMA, 'revision': COPY_REVISION, 'job': d['job'], 'role': d['role'],
                'description': COPY_NOTE, 'variant_group_sha256': _sha(group), 'authorization': auth,
                'copy_policy': {'max_edge': max_edge, **COPY_POLICY}, 'layout': LAYOUT,
                'sheet_max_pixels': COPY_SHEET_PIXELS, 'variants': variants, 'originals': originals,
                'copies': copies, 'sheets': sheets}
    if sum(chunks, []) != list(range(len(pairs))):
        manifest['packing'] = PROFILE_PACKING
    return manifest, smalls, canvases


def _png(image, icc):
    buffer = io.BytesIO()
    image.save(buffer, format='PNG', **({'icc_profile': icc} if icc else {}))
    return buffer.getvalue()


def _fill_copy_shas(manifest):
    shas = [c['sha256'] for c in manifest['copies']]
    for sheet in manifest['sheets']:
        for tile in sheet['tiles']:
            tile['copy_sha256'] = shas[tile['original']]


def stage_copies(contract_path, root, authorization, max_edge, out=None):
    """The only copy writer, run explicitly: smaller copies, lossless sheets of them and the manifest, once,
    into a new folder; returns the contract marker. Native originals are only read."""
    contract_path, root = Path(contract_path).resolve(), Path(root).resolve()
    d = json.loads(contract_path.read_text())
    receipt = Path(authorization).resolve()
    if not receipt.is_file() or not receipt.is_relative_to(root):
        raise ValueError(COPY_REVISION + ' authorization missing or outside project')
    pin = {'path': os.path.relpath(receipt, contract_path.parent), 'sha256': _sha(receipt.read_bytes())}
    _manual(d)
    _source(d, COPY_REVISION)
    variant_group.check_sources(d, contract_path, root)  # authentic identities and direct product_inputs first
    manifest, smalls, canvases = _expected_copies(d, root, contract_path, max_edge, pin)
    folder = (Path(out).resolve() if out else contract_path.parent / 'input-copies'
              / f"{d['job']}-{d['role']}-{manifest['variant_group_sha256'][:12]}")
    if not folder.is_relative_to(root) or folder.exists():
        raise ValueError(f'{folder} exists or is outside the project; staged input copies are immutable')
    (folder / 'copies').mkdir(parents=True)
    for copy, (image, icc) in zip(manifest['copies'], smalls):
        data = _png(image, icc)
        (folder / copy['path']).write_bytes(data)
        copy['sha256'] = _sha(data)
    _fill_copy_shas(manifest)
    for sheet, (canvas, icc) in zip(manifest['sheets'], canvases):
        data = _png(canvas, icc)
        (folder / sheet['path']).write_bytes(data)
        sheet['sha256'] = _sha(data)
    data = (json.dumps(manifest, ensure_ascii=False, indent=2) + '\n').encode()
    (folder / 'manifest.json').write_bytes(data)
    return {'revision': COPY_REVISION, 'copies': {'max_edge': max_edge}, 'authorization': pin,
            'manifest': {'path': os.path.relpath(folder / 'manifest.json', contract_path.parent), 'sha256': _sha(data)}}


def _copy_inputs(d, contract_path, root, marker):
    """Read-only replay of COPY_REVISION: every copy and sheet re-derived from the native originals and compared."""
    if (set(marker) != {'revision', 'copies', 'authorization', 'manifest'} or not isinstance(marker['copies'], dict)
            or set(marker['copies']) != {'max_edge'}):
        raise ValueError('input_sheets ' + COPY_REVISION + ' requires {revision, copies: {max_edge}, '
                         'authorization: {path, sha256}, manifest: {path, sha256}}')
    path, data = _pinned(marker['manifest'], Path(contract_path).resolve().parent, root, 'input_sheets manifest')
    manifest, smalls, canvases = _expected_copies(d, root, contract_path, marker['copies']['max_edge'],
                                                  marker['authorization'])
    for copy, (image, icc) in zip(manifest['copies'], smalls):
        file = path.parent / copy['path']
        if not file.is_file():
            raise ValueError(f'Input copy {copy["original"] + 1} missing')
        raw = file.read_bytes()
        copy['sha256'] = _sha(raw)
        with Image.open(io.BytesIO(raw)) as im:
            same = (im.format == 'PNG' and im.mode == image.mode and im.size == image.size
                    and im.info.get('icc_profile') == icc and im.tobytes() == image.tobytes())
        if not same:
            raise ValueError(f'Input copy {copy["original"] + 1} pixels differ from its deterministic smaller copy')
    _fill_copy_shas(manifest)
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
            raise ValueError(f'Input sheet {sheet["index"]} pixels differ from its smaller copies')
        inputs.append({'path': str(file.relative_to(root)), 'sha256': sheet['sha256'], 'use': 'identity_material_only',
                       'input_sheet': sheet['index'], 'input_copies': COPY_REVISION,
                       'tiles': [{k: t[k] for k in ('tile', 'sha256', 'copy_sha256', 'box')} for t in sheet['tiles']]})
    if json.loads(data) != manifest:
        raise ValueError('input_sheets manifest differs from the deterministic smaller copies of the complete ordered originals')
    return inputs


def srgb_profile():
    """The pinned sRGB target: LittleCMS bytes with the header creation date and profile ID zeroed, so the
    same Pillow/LittleCMS build always yields the same bytes (a different build fails replay honestly)."""
    from PIL import ImageCms
    data = bytearray(ImageCms.ImageCmsProfile(ImageCms.createProfile('sRGB')).tobytes())
    if len(data) < 128 or bytes(data[36:40]) != b'acsp':
        raise ValueError('LittleCMS did not produce a valid sRGB ICC profile')
    data[24:36] = bytes(12)  # creation date/time
    data[84:100] = bytes(16)  # profile ID; zero means "not computed"
    return bytes(data)


def _runtime():
    import PIL
    from PIL import features
    return {'pillow': PIL.__version__, 'littlecms': features.version('littlecms2')}


def _intent():
    from PIL import ImageCms
    intent = getattr(ImageCms, 'Intent', None)
    return intent.RELATIVE_COLORIMETRIC if intent else ImageCms.INTENT_RELATIVE_COLORIMETRIC


def _normalized_copy(path, sha, max_edge, target, transforms, unspecified_ok=False):
    """(mode, source ICC, profile basis, native size, copy) for one original; refuses rather than strips."""
    data = path.read_bytes() if path.is_file() else b''
    if _sha(data) != sha:
        raise ValueError(f'Authentic original bytes changed or missing: {path}')
    with Image.open(io.BytesIO(data)) as im:
        if getattr(im, 'n_frames', 1) != 1 or im.mode not in NORMALIZED_MODES:
            raise ValueError(f'{path}: only single-frame RGB/RGBA originals are normalized; mode {im.mode} refused')
        _orientation(im, path, 'refused', unspecified_ok)
        im.load()
        mode, icc, image = im.mode, im.info.get('icc_profile'), im.copy()
    rgb = image.convert('RGB')  # RGBA: drops alpha without compositing; the native alpha is re-attached below
    if icc:
        from PIL import ImageCms
        key = _sha(icc)
        if key not in transforms:
            try:
                source = ImageCms.ImageCmsProfile(io.BytesIO(icc))
            except Exception as error:
                raise ValueError(f'{path}: embedded ICC profile is unreadable; refused, never stripped') from error
            if source.profile.xcolor_space.strip() != 'RGB':
                raise ValueError(f'{path}: embedded ICC profile is not an RGB colour space; refused')
            try:
                transforms[key] = ImageCms.buildTransform(source, ImageCms.ImageCmsProfile(io.BytesIO(target)),
                                                          'RGB', 'RGB', renderingIntent=_intent())
            except Exception as error:
                raise ValueError(f'{path}: cannot build an sRGB transform from its ICC profile; refused') from error
        rgb = ImageCms.applyTransform(rgb, transforms[key])
        basis = 'embedded'
    else:
        basis = 'assumed_srgb_profileless'
    out = Image.merge('RGBA', (*rgb.split(), image.getchannel('A'))) if mode == 'RGBA' else rgb
    size = copy_size(image.size, max_edge)
    return mode, icc, basis, image.size, (out if size == out.size else out.resize(size, Image.Resampling.LANCZOS))


def _normalized_scope(d, contract_path, root, authorization, max_edge):
    """Group, ordered originals and project-relative authorization pin; refuses anything but an explicitly
    authorized grouped role of this exact job, role, variant count, original count, max_edge and sRGB."""
    kind, g = _source(d, NORMALIZED_REVISION)
    if d['role'] not in g['grouped_roles']:
        raise ValueError(NORMALIZED_REVISION + ' applies only to grouped roles; focus roles keep ' + REVISION)
    if type(max_edge) is not int or not COPY_EDGE[0] <= max_edge <= COPY_EDGE[1]:
        raise ValueError(f'{NORMALIZED_REVISION} needs an explicit integer max_edge within {COPY_EDGE[0]}..{COPY_EDGE[1]}')
    _, _, pairs = _originals(d, root, contract_path, NORMALIZED_REVISION)
    path, data = _pinned(authorization, Path(contract_path).resolve().parent, root, NORMALIZED_REVISION + ' authorization')
    try:
        receipt = json.loads(data)
    except ValueError as error:
        raise ValueError(NORMALIZED_REVISION + ' authorization is not JSON') from error
    scope = receipt.get('scope') if isinstance(receipt, dict) else None
    reply = receipt.get('exact_user_reply') if isinstance(receipt, dict) else None
    if (not isinstance(receipt, dict) or receipt.get('schema') != AUTHORIZATION_SCHEMA
            or not isinstance(reply, str) or not reply.strip()
            or not isinstance(scope, dict) or scope.get('job') != d['job'] or not isinstance(scope.get('roles'), list)
            or d['role'] not in scope['roles'] or type(scope.get('variants')) is not int
            or scope['variants'] != len(g['variants']) or type(scope.get('authentic_originals')) is not int
            or scope['authentic_originals'] != len(pairs) or type(scope.get('max_edge')) is not int
            or scope['max_edge'] != max_edge or scope.get('colour_normalization') != NORMALIZED_COLOUR
            or scope.get('model_input_only') is not True or scope.get('native_originals_preserved') is not True):
        raise ValueError(NORMALIZED_REVISION + ' authorization does not explicitly cover this job, role, variant count, '
                         'original count, max_edge and sRGB normalization')
    return g, pairs, {'path': str(path.relative_to(root)), 'sha256': authorization['sha256']}


def _expected_normalized(d, root, contract_path, max_edge, authorization):
    """Deterministic manifest (file sha256 unset), sRGB copies and canvases from the complete ordered originals."""
    root = Path(root).resolve()
    g, pairs, auth = _normalized_scope(d, contract_path, root, authorization, max_edge)
    extra = len((d.get('drive_reference_review') or {}).get('selected_file_ids') or []) + 1  # creative(s) + guide
    if len(pairs) + extra <= MAX_INPUTS:
        raise ValueError('Direct originals already fit the image tool limit; send them directly without sheets')
    target = srgb_profile()
    target_sha = _sha(target)
    owner = {}
    for v in g['variants']:
        for ref in v['identity']['references']:
            owner.setdefault(((root / ref['path']).resolve(), ref['sha256']), (v['id'], ref.get('id')))
    originals, copies, smalls, transforms = [], [], [], {}
    for n, (path, sha) in enumerate(pairs):
        if not path.is_relative_to(root):
            raise ValueError(f'Authentic original outside project: {path}')
        mode, icc, basis, native, small = _normalized_copy(path, sha, max_edge, target, transforms)
        originals.append({'path': str(path.relative_to(root)), 'sha256': sha, 'size': list(native), 'mode': mode,
                          'icc_sha256': _sha(icc) if icc else None, 'source_profile': basis,
                          'variant': owner[(path, sha)][0], 'ref_id': owner[(path, sha)][1]})
        copies.append({'original': n, 'path': f'copies/copy-{n + 1:03d}.png', 'sha256': None, 'size': list(small.size),
                       'mode': small.mode, 'icc_sha256': target_sha, 'pixel_sha256': _sha(small.tobytes()),
                       'resampled': tuple(small.size) != tuple(native), 'colour_transformed': basis == 'embedded'})
        smalls.append((small, target))
    chunks = _partition([target] * len(pairs))
    if len(chunks) + extra > MAX_INPUTS:
        raise ValueError('Sheets plus creative and guide inputs would still exceed the image tool limit')
    sheets, canvases = [], []
    for number, chunk in enumerate(chunks, 1):
        size, boxes = _grid([smalls[i][0].size for i in chunk])
        if size[0] * size[1] > COPY_SHEET_PIXELS:
            raise ValueError(f'Normalized sheet {number} has {size[0] * size[1]} pixels, above {COPY_SHEET_PIXELS}; '
                             'never shrunk automatically: a smaller max_edge needs a new explicit authorization')
        canvas = Image.new('RGBA', tuple(size), tuple(LAYOUT['background']))
        for i, box in zip(chunk, boxes):
            canvas.paste(smalls[i][0].convert('RGBA'), tuple(box[:2]))  # no mask: exact copy pixels, alpha included
        sheets.append({'index': number, 'path': f'sheet-{number}.png', 'sha256': None, 'size': size,
                       'tiles': [{'tile': t, 'original': i, 'sha256': pairs[i][1], 'copy_sha256': None, 'box': box}
                                 for t, (i, box) in enumerate(zip(chunk, boxes), 1)]})
        canvases.append((canvas, target))
    index = {pair: n for n, pair in enumerate(pairs)}
    variants = [{'id': v['id'], 'identity_sha256': _canonical_sha(v['identity']),
                 'originals': list(dict.fromkeys(index[((root / r['path']).resolve(), r['sha256'])]
                                                 for r in v['identity']['references']))} for v in g['variants']]
    group = json.dumps(g, sort_keys=True, ensure_ascii=False, separators=(',', ':')).encode()
    manifest = {'schema': NORMALIZED_SCHEMA, 'revision': NORMALIZED_REVISION, 'job': d['job'], 'role': d['role'],
                'description': NORMALIZED_NOTE, 'variant_group_sha256': _sha(group), 'authorization': auth,
                'copy_policy': {'max_edge': max_edge, 'colour': NORMALIZED_COLOUR, 'target_icc_sha256': target_sha,
                                'rendering_intent': 'relative_colorimetric', **NORMALIZED_POLICY},
                'runtime': _runtime(), 'layout': LAYOUT, 'sheet_max_pixels': COPY_SHEET_PIXELS,
                'variants': variants, 'originals': originals, 'copies': copies, 'sheets': sheets}
    return manifest, smalls, canvases, target


def stage_normalized(contract_path, root, authorization, max_edge, out=None):
    """The only normalized writer, run explicitly: sRGB copies, lossless sheets of them and the manifest, once,
    into a new folder; returns the contract marker. Native originals are only read."""
    contract_path, root = Path(contract_path).resolve(), Path(root).resolve()
    d = json.loads(contract_path.read_text())
    receipt = Path(authorization).resolve()
    if not receipt.is_file() or not receipt.is_relative_to(root):
        raise ValueError(NORMALIZED_REVISION + ' authorization missing or outside project')
    pin = {'path': os.path.relpath(receipt, contract_path.parent), 'sha256': _sha(receipt.read_bytes())}
    _manual(d)
    _source(d, NORMALIZED_REVISION)
    variant_group.check_sources(d, contract_path, root)  # authentic identities and direct product_inputs first
    manifest, smalls, canvases, _ = _expected_normalized(d, root, contract_path, max_edge, pin)
    folder = (Path(out).resolve() if out else contract_path.parent / 'input-normalized'
              / f"{d['job']}-{d['role']}-{manifest['variant_group_sha256'][:12]}")
    if not folder.is_relative_to(root) or folder.exists():
        raise ValueError(f'{folder} exists or is outside the project; staged normalized copies are immutable')
    (folder / 'copies').mkdir(parents=True)
    for copy, (image, icc) in zip(manifest['copies'], smalls):
        data = _png(image, icc)
        (folder / copy['path']).write_bytes(data)
        copy['sha256'] = _sha(data)
    _fill_copy_shas(manifest)
    for sheet, (canvas, icc) in zip(manifest['sheets'], canvases):
        data = _png(canvas, icc)
        (folder / sheet['path']).write_bytes(data)
        sheet['sha256'] = _sha(data)
    data = (json.dumps(manifest, ensure_ascii=False, indent=2) + '\n').encode()
    (folder / 'manifest.json').write_bytes(data)
    return {'revision': NORMALIZED_REVISION, 'copies': {'max_edge': max_edge, 'colour': NORMALIZED_COLOUR},
            'authorization': pin,
            'manifest': {'path': os.path.relpath(folder / 'manifest.json', contract_path.parent), 'sha256': _sha(data)}}


def _normalized_inputs(d, contract_path, root, marker):
    """Read-only replay of NORMALIZED_REVISION: every copy and sheet re-derived from the native originals and compared."""
    if (set(marker) != {'revision', 'copies', 'authorization', 'manifest'} or not isinstance(marker['copies'], dict)
            or set(marker['copies']) != {'max_edge', 'colour'} or marker['copies']['colour'] != NORMALIZED_COLOUR):
        raise ValueError('input_sheets ' + NORMALIZED_REVISION + ' requires {revision, copies: {max_edge, colour: sRGB}, '
                         'authorization: {path, sha256}, manifest: {path, sha256}}')
    path, data = _pinned(marker['manifest'], Path(contract_path).resolve().parent, root, 'input_sheets manifest')
    manifest, smalls, canvases, target = _expected_normalized(d, root, contract_path, marker['copies']['max_edge'],
                                                              marker['authorization'])
    for copy, (image, icc) in zip(manifest['copies'], smalls):
        file = path.parent / copy['path']
        if not file.is_file():
            raise ValueError(f'Normalized copy {copy["original"] + 1} missing')
        raw = file.read_bytes()
        copy['sha256'] = _sha(raw)
        with Image.open(io.BytesIO(raw)) as im:
            same = (im.format == 'PNG' and im.mode == image.mode and im.size == image.size
                    and im.info.get('icc_profile') == target and im.tobytes() == image.tobytes())
        if not same:
            raise ValueError(f'Normalized copy {copy["original"] + 1} pixels or profile differ from its deterministic sRGB copy')
    _fill_copy_shas(manifest)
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
            raise ValueError(f'Input sheet {sheet["index"]} pixels differ from its normalized copies')
        inputs.append({'path': str(file.relative_to(root)), 'sha256': sheet['sha256'], 'use': 'identity_material_only',
                       'input_sheet': sheet['index'], 'input_copies': NORMALIZED_REVISION,
                       'tiles': [{k: t[k] for k in ('tile', 'sha256', 'copy_sha256', 'box')} for t in sheet['tiles']]})
    if json.loads(data) != manifest:
        raise ValueError('input_sheets manifest differs from the deterministic normalized copies of the complete ordered originals')
    return inputs


# automatic-input-copies-r1: one standing root-adopted policy for grouped roles, decided by arithmetic only.
AUTO_REVISION = 'automatic-input-copies-r1'
AUTO_SCHEMA = 'automatic-input-copies-manifest-r1'
POLICY_SCHEMA = 'standing-user-policy-receipt-r1'
POLICY_PATH = 'data/state/authorizations/automatic-input-copies-r1.json'  # durable, root-adopted, immutable
AUTO_SHEET_PIXELS = COPY_SHEET_PIXELS  # native sheets are capped too
AUTO_EDGE = (256, 1024)  # integer max_edge search, largest fitting edge first
AUTO_STRATEGIES = ('native', 'copies', 'normalized')
AUTO_SCOPE = {
    'contracts': 'variant_group grouped roles of explicit handbag or jewelry contracts; focus roles and single identities excluded',
    'strategies': list(AUTO_STRATEGIES), 'direct_when_fits': True, 'max_inputs': MAX_INPUTS, 'max_sheets': MAX_SHEETS,
    'sheet_max_pixels': AUTO_SHEET_PIXELS, 'max_edge_search': list(AUTO_EDGE),
    'colour_normalization': 'sRGB only when distinct ICC profiles exceed the sheet budget',
    'model_input_only': True, 'native_originals_preserved': True, 'automatic_model_call_retry': False}
AUTO_NOTES = {'native': 'Lossless native authentic sheets chosen automatically under the standing policy.',
              'copies': COPY_NOTE, 'normalized': NORMALIZED_NOTE}
# automatic-input-copies-r2 (AGENTS r136): the same engine and arithmetic under a separate root-adopted receipt for
# row_product_group contracts (every role); the r1 receipt, scope, manifests and scoped contracts are unchanged.
AUTO_ROW_REVISION = 'automatic-input-copies-r2'
AUTO_ROW_SCHEMA = 'automatic-input-copies-manifest-r2'
POLICY_PATH_R2 = 'data/state/authorizations/automatic-input-copies-r2.json'  # durable, root-adopted, immutable
AUTO_ROW_SCOPE = {**AUTO_SCOPE, 'contracts': 'row_product_group roles (all five) of explicit handbag or jewelry joint row '
                                             'contracts; variant_group roles and single identities excluded'}
# automatic-input-copies-r3 (feedback replacements 2026-10-15): the same engine for exactly five one-off additional-generation
# grouped roles. Their authority names the request id, so r3 names and manifests exclude the authority pin and request-id
# previews the exact id in memory (preview). Grants no attempt; r1/r2 receipts, scopes, names and manifests are unchanged.
AUTO_ADDITIONAL_REVISION = 'automatic-input-copies-r3'
AUTO_ADDITIONAL_SCHEMA = 'automatic-input-copies-manifest-r3'
ADDITIONAL_POLICY_SCHEMA = 'scoped-user-policy-receipt-r1'
POLICY_PATH_R3 = 'data/state/authorizations/automatic-input-copies-r3.json'  # root-adopted, immutable
ADDITIONAL_FIELD, ADDITIONAL_IDENTITY = 'additional_generation_request_identity', 'authority-excluded-request-id-r1'
ADDITIONAL_AUTHORITY = 'additional_generation_authorization'
AUTO_ADDITIONAL_ROLES = (('2026-10-19-midday', 'studio_fifth'), ('2026-10-22-midday', 'studio'),
                         ('2026-10-22-midday', 'studio_fifth'), ('2026-10-24-midday', 'studio_alt'),
                         ('2026-10-24-midday', 'studio_fifth'))
# The two approved focus-alone replacements (r137): only these listed roles may be focus roles under r3, and only while
# their job's adopted variant-group-revision receipt lists the exact contract. They pack only the focus variant's originals.
AUTO_ADDITIONAL_FOCUS_ROLES = (('2026-10-22-midday', 'studio_fifth'), ('2026-10-24-midday', 'studio_fifth'))
AUTO_ADDITIONAL_SCOPE = {
    **AUTO_SCOPE,
    'contracts': ('variant_group roles of explicit handbag or jewelry additional-generation contracts '
                  '(authority-excluded-request-id-r1) for exactly the listed job/roles: grouped roles pack every shown '
                  "variant's originals; the listed focus_roles pack only the focus variant's own originals, bound to the "
                  "job's adopted variant-group-revision-r1 receipt listing that exact contract; every other focus role, "
                  'single identities, row groups and every other job or role excluded'),
    'roles': [{'job': job, 'role': role} for job, role in AUTO_ADDITIONAL_ROLES],
    'focus_roles': [{'job': job, 'role': role} for job, role in AUTO_ADDITIONAL_FOCUS_ROLES],
    'replacement_approval': {'exact_user_reply': 'go',
                             'approved': 'the 18 replacements in outputs/feedback-replacements-20261015/opus-feed.json'},
    'one_off': True, 'grants_generation_attempts': False}
POLICIES = {AUTO_REVISION: (POLICY_PATH, AUTO_SCOPE), AUTO_ROW_REVISION: (POLICY_PATH_R2, AUTO_ROW_SCOPE),
            AUTO_ADDITIONAL_REVISION: (POLICY_PATH_R3, AUTO_ADDITIONAL_SCOPE)}
POLICY_SCHEMAS = {AUTO_ADDITIONAL_REVISION: ADDITIONAL_POLICY_SCHEMA}  # r1/r2 keep POLICY_SCHEMA


def _additional(d):
    """r3 candidates: an additional-generation contract of one of the exact listed job/roles, without a row group."""
    return (d.get(ADDITIONAL_FIELD) == ADDITIONAL_IDENTITY and row_product_group.KEY not in d
            and (d.get('job'), d.get('role')) in AUTO_ADDITIONAL_ROLES)


def _auto_revision(d):
    """Which route a contract belongs to: r2 for a row group, r3 for an exactly listed additional role, else r1."""
    if row_product_group.KEY in d:
        return AUTO_ROW_REVISION
    return AUTO_ADDITIONAL_REVISION if _additional(d) else AUTO_REVISION


def _authority_excluded_sha(d):
    """Canonical contract identity without the authority pin and any input_sheets marker (source == derived)."""
    return _canonical_sha({k: v for k, v in d.items() if k not in (ADDITIONAL_AUTHORITY, 'input_sheets')})


class Infeasible(ValueError):
    """Capacity arithmetic only (sheet pixels, profile count against the sheet budget). Never raised for
    integrity, identity, mode, profile or policy failures, which always stop preparation."""


def _policy(root, revision=AUTO_REVISION):
    """The standing receipt of revision at its fixed path, validated field by field; returns its project-relative pin."""
    root = Path(root).resolve()
    policy_path, scope = POLICIES[revision]
    path = (root / policy_path).resolve()
    data = path.read_bytes() if path.is_file() and path.is_relative_to(root) else b''
    try:
        receipt = json.loads(data)
    except ValueError as error:
        raise ValueError(revision + ' standing policy missing or not JSON at ' + policy_path) from error
    reply, since = (receipt.get('exact_user_reply'), receipt.get('effective_from')) if isinstance(receipt, dict) else (None, None)
    if (not isinstance(receipt, dict) or set(receipt) != {'schema', 'policy', 'exact_user_reply', 'effective_from', 'scope'}
            or receipt['schema'] != POLICY_SCHEMAS.get(revision, POLICY_SCHEMA) or receipt['policy'] != revision
            or not isinstance(reply, str) or not reply.strip() or not isinstance(since, str) or len(since) != 10
            or json.dumps(receipt['scope'], sort_keys=True) != json.dumps(scope, sort_keys=True)):  # 1 is not true
        raise ValueError(revision + ' standing policy does not match the exact adopted schema, policy, quote and scope')
    return {'path': policy_path, 'sha256': _sha(data)}


def _non_product(d):
    """Conservative count of the non-product inputs image_request may append: every selected creative
    original, the framing guide and an edit source when present."""
    return {'creative': len((d.get('drive_reference_review') or {}).get('selected_file_ids') or []),
            'guide': 1, 'edit_source': int('edit_source' in d)}


def _auto_scope(d, contract_path, root):
    """Group and ordered originals of a grouped role; anything else is refused with the reason."""
    if _auto_revision(d) == AUTO_ROW_REVISION:
        g = row_product_group.validate(d)  # every role of a joint row shows every member
        _, _, pairs = _originals(d, root, contract_path, AUTO_ROW_REVISION)
        for path, _ in pairs:
            if not path.is_relative_to(root):
                raise ValueError(f'Authentic original outside project: {path}')
        return g, pairs
    revision = _auto_revision(d)
    if revision == AUTO_ADDITIONAL_REVISION and d.get('first_try_workflow_revision') != 'first-try-workflow-r1':
        raise ValueError(revision + ' covers only first-try-workflow-r1 additional-generation contracts')
    g = variant_group.validate(d)
    if g is None:
        raise ValueError(revision + ' covers only variant_group grouped roles; single identities keep '
                         + IDENTITY_REVISION + ' or direct originals')
    if d['role'] not in g['grouped_roles']:
        if revision != AUTO_ADDITIONAL_REVISION or (d['job'], d['role']) not in AUTO_ADDITIONAL_FOCUS_ROLES:
            raise ValueError(revision + ' covers only grouped roles; focus role ' + d['role'] + ' keeps ' + REVISION)
        _focus_revision(d, g, contract_path, root)  # the approved focus-alone replacement under its adopted group receipt
    _, _, pairs = _originals(d, root, contract_path, AUTO_REVISION)  # focus roles: only the focus variant's originals
    for path, _ in pairs:
        if not path.is_relative_to(root):
            raise ValueError(f'Authentic original outside project: {path}')
    return g, pairs


def _focus_revision(d, g, contract_path, root):
    """An r3 focus role's binding: {path, sha256} of its job's adopted variant-group-revision-r1 receipt, which must list
    this exact contract (source, or its own r3 derivation) as the approved focus role of the full revised group."""
    if contract_path is None:
        raise ValueError(AUTO_ADDITIONAL_REVISION + ' focus roles need the contract path to bind the group revision')
    receipt = variant_group.revision_change(d, g, root, contract_path)
    if receipt is None:
        raise ValueError(f"{AUTO_ADDITIONAL_REVISION} packs focus role {d['role']} only under the adopted "
                         f"{variant_group.revision_receipt_path(d['job'])} listing this contract; nothing is staged")
    if variant_group.REVISION_ROLES[d['job']]['focus'] != d['role']:
        raise ValueError(f"{d['role']} is not the approved focus-alone role of {d['job']}")
    path = Path(root).resolve() / variant_group.revision_receipt_path(d['job'])
    return {'path': variant_group.revision_receipt_path(d['job']), 'sha256': _sha(path.read_bytes())}


def _unspecified_ok(revision):
    """EXIF orientation 0 reads as native only for automatic-input-copies-r2 row groups; r1 and the rest are unchanged."""
    return {'unspecified_ok': True} if revision == AUTO_ROW_REVISION else {}


def _probe(path, sha, unspecified_ok=False):
    """Header facts of one original (size, mode, ICC), with every integrity refusal; no canvas is allocated.

    Pillow's decompression-bomb limits stay at their defaults and stop preparation."""
    data = path.read_bytes() if path.is_file() else b''
    if _sha(data) != sha:
        raise ValueError(f'Authentic original bytes changed or missing: {path}')
    with Image.open(io.BytesIO(data)) as im:
        if getattr(im, 'n_frames', 1) != 1 or im.mode not in MODES:
            raise ValueError(f'{path}: only single-frame {"/".join(MODES)} originals are prepared; refused')
        _orientation(im, path, 'refused', unspecified_ok)
        icc = im.info.get('icc_profile')
        if icc:
            _check_profile(path, icc, im.mode)
        return tuple(im.size), im.mode, icc


PROFILE_SPACES = {'1': 'GRAY', 'L': 'GRAY', 'LA': 'GRAY', 'P': 'RGB', 'RGB': 'RGB', 'RGBA': 'RGB'}


def require_rgba_sheet_profile(modes, profiles):
    """Sheets are RGBA and keep their originals' profile: a greyscale original's embedded GRAY profile would be
    attached to RGB(A) pixels, which no colour engine can transform. Refused before staging, never converted."""
    gray = sorted({m for m, icc in zip(modes, profiles) if icc and PROFILE_SPACES.get(m) == 'GRAY'})
    if gray:
        raise ValueError(f'{"/".join(gray)} originals with an embedded GRAY profile cannot keep it on an RGBA sheet; '
                         'refused, never converted')


def _check_profile(path, icc, mode):
    """Every strategy: an embedded profile must parse and describe the original's own colour space. Only read;
    the bytes are never converted, rewritten or stripped, and a failure stops preparation before any canvas."""
    from PIL import ImageCms
    try:
        space = ImageCms.ImageCmsProfile(io.BytesIO(icc)).profile.xcolor_space.strip()
    except Exception as error:
        raise ValueError(f'{path}: embedded ICC profile is unreadable; refused, never stripped') from error
    if space != PROFILE_SPACES[mode]:
        raise ValueError(f'{path}: embedded ICC profile colour space {space} does not match mode {mode}; '
                         'refused, never converted')


def _area(sizes):
    w, h = _grid(sizes)[0]
    return w * h


def _fit(sizes, chunks, edge):
    """Per-sheet pixels of chunks of copies at edge (edge None: native)."""
    return [_area([sizes[i] if edge is None else copy_size(sizes[i], edge) for i in chunk]) for chunk in chunks]


def _decide(sizes, modes, profiles, budget):
    """(strategy, max_edge, chunks, decision) by arithmetic only; Infeasible when no edge fits."""
    distinct = len(set(profiles))
    decision = {'sheet_budget': budget, 'distinct_profiles': distinct, 'native_sheet_pixels': None}
    if distinct <= budget:
        require_rgba_sheet_profile(modes, profiles)  # native and copies keep each original's own profile
        chunks = _partition(profiles, budget)
        native = _fit(sizes, chunks, None)
        decision['native_sheet_pixels'] = native
        if max(native) <= AUTO_SHEET_PIXELS:
            return 'native', None, chunks, {**decision, 'strategy': 'native', 'max_edge': None, 'sheet_pixels': native}
        strategy, allowed = 'copies', COPY_MODES
    else:
        chunks = _partition(['sRGB'] * len(profiles), budget)  # one shared target profile
        strategy, allowed = 'normalized', NORMALIZED_MODES
    refused = sorted({m for m in modes if m not in allowed})
    if refused:
        raise ValueError(f'{AUTO_REVISION} {strategy} copies accept only {"/".join(allowed)}; mode {"/".join(refused)} '
                         'is refused, never converted')
    larger = None
    for edge in range(AUTO_EDGE[1], AUTO_EDGE[0] - 1, -1):
        pixels = _fit(sizes, chunks, edge)
        if max(pixels) <= AUTO_SHEET_PIXELS:
            return strategy, edge, chunks, {**decision, 'strategy': strategy, 'max_edge': edge, 'sheet_pixels': pixels,
                                            'next_larger_edge_sheet_pixels': larger}
        larger = pixels
    raise Infeasible(f'{AUTO_REVISION}: no max_edge in {AUTO_EDGE[0]}..{AUTO_EDGE[1]} keeps every {strategy} sheet within '
                     f'{AUTO_SHEET_PIXELS} pixels (smallest edge gives {max(larger)}); refused, nothing dropped')


def _plan(d, contract_path, root):
    """Deterministic decision from contract, policy and header probes; None when direct originals fit."""
    root = Path(root).resolve()
    revision = _auto_revision(d)
    policy = _policy(root, revision)
    g, pairs = _auto_scope(d, contract_path, root)
    extra = _non_product(d)
    if len(pairs) + sum(extra.values()) <= MAX_INPUTS:
        return None
    budget = min(MAX_SHEETS, MAX_INPUTS - sum(extra.values()))
    if budget < 1:
        raise ValueError(f'{sum(extra.values())} non-product inputs leave no room for any input sheet')
    probes = [_probe(path, sha, **_unspecified_ok(revision)) for path, sha in pairs]  # header facts only
    sizes, modes, profiles = [p[0] for p in probes], [p[1] for p in probes], [p[2] for p in probes]
    strategy, edge, chunks, decision = _decide(sizes, modes, profiles, budget)
    decision['non_product_inputs'] = extra
    plan = {'revision': revision, 'policy': policy, 'group': g, 'pairs': pairs, 'sizes': sizes, 'modes': modes,
            'profiles': profiles, 'strategy': strategy, 'max_edge': edge, 'chunks': chunks, 'decision': decision}
    if revision == AUTO_ADDITIONAL_REVISION and d['role'] not in g['grouped_roles']:
        plan['group_revision'] = _focus_revision(d, g, contract_path, root)  # r3 focus: pinned in its manifest
    return plan


def _auto_render(plan, root, sink):
    """Stream sheet by sheet, original by original: decode one, derive its tile, hand any copy to sink, paste,
    release; returns (copies, sheets) records with sink hashes. Nothing but the current canvas is held."""
    strategy, edge, pairs, sizes = plan['strategy'], plan['max_edge'], plan['pairs'], plan['sizes']
    target = srgb_profile() if strategy == 'normalized' else None
    transforms, copies, sheets = {}, {}, []
    kw = _unspecified_ok(plan['revision'])
    for number, chunk in enumerate(plan['chunks'], 1):
        size, boxes = _grid([sizes[i] if edge is None else copy_size(sizes[i], edge) for i in chunk])
        if size[0] * size[1] > AUTO_SHEET_PIXELS:
            raise ValueError(f'Sheet {number} would exceed {AUTO_SHEET_PIXELS} pixels')  # arithmetic already proved otherwise
        canvas = Image.new('RGBA', tuple(size), tuple(LAYOUT['background']))
        tiles = []
        for t, (i, box) in enumerate(zip(chunk, boxes), 1):
            path, sha = pairs[i]
            if strategy == 'native':
                mode, icc, tile = _decode(path, sha, **kw)
                out_icc = icc
            elif strategy == 'copies':
                mode, icc, image = _native(path, sha, **kw)
                want = copy_size(image.size, edge)
                tile = image if want == image.size else image.resize(want, Image.Resampling.LANCZOS)
                if tile is not image:
                    image.close()
                out_icc = icc
            else:
                mode, icc, _, _, tile = _normalized_copy(path, sha, edge, target, transforms, **kw)
                out_icc = target
            if (mode, icc) != (plan['modes'][i], plan['profiles'][i]) or list(tile.size) != [box[2] - box[0], box[3] - box[1]]:
                raise ValueError(f'{path}: decoded original differs from its probed header; refused')
            entry = {'tile': t, 'original': i, 'sha256': sha, 'box': box}
            if strategy != 'native':
                copies[i] = {'original': i, 'path': f'copies/copy-{i + 1:03d}.png', 'sha256': None, 'size': list(tile.size),
                             'mode': tile.mode, 'icc_sha256': _sha(out_icc) if out_icc else None,
                             'resampled': tuple(tile.size) != tuple(sizes[i])}
                if strategy == 'normalized':
                    copies[i]['colour_transformed'] = icc is not None
                copies[i]['sha256'] = sink('copy', copies[i]['path'], tile, out_icc)
                entry['copy_sha256'] = copies[i]['sha256']
            canvas.paste(tile if tile.mode == 'RGBA' else tile.convert('RGBA'), tuple(box[:2]))  # no mask: exact pixels
            tile.close()
            tiles.append(entry)
        sheet_icc = target if strategy == 'normalized' else plan['profiles'][chunk[0]]
        sheets.append({'index': number, 'path': f'sheet-{number}.png', 'size': size, 'tiles': tiles,
                       'sha256': sink('sheet', f'sheet-{number}.png', canvas, sheet_icc)})
        canvas.close()
    return [copies[i] for i in sorted(copies)], sheets


def _auto_manifest(d, root, plan, copies, sheets):
    root = Path(root).resolve()
    g, pairs, strategy = plan['group'], plan['pairs'], plan['strategy']
    row = plan['revision'] == AUTO_ROW_REVISION
    focus = 'group_revision' in plan  # r3 focus role: only the focus variant is shown and packed
    items = g['members'] if row else variant_group.shown(d, g) if focus else g['variants']
    owner = {}
    for v in items:
        for ref in v['identity']['references']:
            owner.setdefault(((root / ref['path']).resolve(), ref['sha256']), (v['id'], ref.get('id')))
    originals = []
    for i, (path, sha) in enumerate(pairs):
        icc = plan['profiles'][i]
        o = {'path': str(path.relative_to(root)), 'sha256': sha, 'size': list(plan['sizes'][i]), 'mode': plan['modes'][i],
             'icc_sha256': _sha(icc) if icc else None, ('member' if row else 'variant'): owner[(path, sha)][0],
             'ref_id': owner[(path, sha)][1]}
        if strategy == 'normalized':
            o['source_profile'] = 'embedded' if icc else 'assumed_srgb_profileless'
        originals.append(o)
    index = {pair: n for n, pair in enumerate(pairs)}
    variants = [{'id': v['id'], 'identity_sha256': _canonical_sha(v['identity']),
                 'originals': list(dict.fromkeys(index[((root / r['path']).resolve(), r['sha256'])]
                                                 for r in v['identity']['references']))} for v in items]
    if strategy == 'native':
        copy_policy = None
    elif strategy == 'copies':
        copy_policy = {'max_edge': plan['max_edge'], **COPY_POLICY}
    else:
        copy_policy = {'max_edge': plan['max_edge'], 'colour': NORMALIZED_COLOUR, 'target_icc_sha256': _sha(srgb_profile()),
                       'rendering_intent': 'relative_colorimetric', **NORMALIZED_POLICY}
    group = json.dumps(g, sort_keys=True, ensure_ascii=False, separators=(',', ':')).encode()
    if row:  # r2 names its group and members honestly; r1 manifests keep their exact keys and bytes
        manifest = {'schema': AUTO_ROW_SCHEMA, 'revision': AUTO_ROW_REVISION, 'job': d['job'], 'role': d['role'],
                    'description': AUTO_NOTES[strategy], 'row_product_group_sha256': _sha(group), 'policy': plan['policy'],
                    'decision': plan['decision'], 'copy_policy': copy_policy, 'runtime': _runtime(), 'layout': LAYOUT,
                    'sheet_max_pixels': AUTO_SHEET_PIXELS, 'members': variants, 'originals': originals,
                    'copies': copies, 'sheets': sheets}
    elif plan['revision'] == AUTO_ADDITIONAL_REVISION:  # r3: nothing authority-dependent, so the request id is stable
        manifest = {'schema': AUTO_ADDITIONAL_SCHEMA, 'revision': AUTO_ADDITIONAL_REVISION, 'job': d['job'], 'role': d['role'],
                    'description': AUTO_NOTES[strategy], 'variant_group_sha256': _sha(group),
                    'source_contract_authority_excluded_sha256': _authority_excluded_sha(d), 'policy': plan['policy'],
                    'decision': plan['decision'], 'copy_policy': copy_policy, 'runtime': _runtime(), 'layout': LAYOUT,
                    'sheet_max_pixels': AUTO_SHEET_PIXELS, 'variants': variants, 'originals': originals,
                    'copies': copies, 'sheets': sheets}
        if focus:  # binds the full revised group (variant_group_sha256) and its adopted receipt; packs the focus alone
            manifest.update(shown='focus', focus=g['focus'], group_revision=plan['group_revision'])
    else:
        manifest = {'schema': AUTO_SCHEMA, 'revision': AUTO_REVISION, 'job': d['job'], 'role': d['role'],
                    'description': AUTO_NOTES[strategy], 'variant_group_sha256': _sha(group), 'policy': plan['policy'],
                    'decision': plan['decision'], 'copy_policy': copy_policy, 'runtime': _runtime(), 'layout': LAYOUT,
                    'sheet_max_pixels': AUTO_SHEET_PIXELS, 'variants': variants, 'originals': originals,
                    'copies': copies, 'sheets': sheets}
    if sum(plan['chunks'], []) != list(range(len(pairs))):
        manifest['packing'] = PROFILE_PACKING
    return manifest


def _choice(plan):
    return {'strategy': plan['strategy'], 'max_edge': plan['max_edge']}


def stage_auto(contract_path, root, out=None):
    """Standalone automatic writer: under the standing policy, choose deterministically and stage once into a new
    folder, atomically; returns the contract marker, or None when direct originals already fit (nothing written).
    Native originals are only read; the contract and shared state are never written. Ordinary preparation uses
    auto_contract instead, which also derives the marked contract."""
    contract_path, root = Path(contract_path).resolve(), Path(root).resolve()
    d = json.loads(contract_path.read_text())
    if 'input_sheets' in d:
        raise ValueError(AUTO_REVISION + ' never restages a contract that already carries an input_sheets marker')
    if row_product_group.KEY in d:
        raise ValueError(AUTO_ROW_REVISION + ' stages only through image_request prepare; no standalone stage-auto route')
    if ADDITIONAL_FIELD in d or ADDITIONAL_AUTHORITY in d:
        raise ValueError('Additional-generation contracts stage only through image_request prepare ('
                         + AUTO_ADDITIONAL_REVISION + ' for its exact listed roles); no standalone stage-auto route')
    _policy(root)
    _auto_scope(d, contract_path, root)
    variant_group.check_sources(d, contract_path, root)  # authentic identities and direct product_inputs first
    plan = _plan(d, contract_path, root)
    if plan is None:
        return None
    pin = _sha(json.dumps(plan['group'], sort_keys=True, ensure_ascii=False, separators=(',', ':')).encode())
    folder = (Path(out).resolve() if out else contract_path.parent / 'input-auto' / f"{d['job']}-{d['role']}-{pin[:12]}")
    return _publish_auto(d, contract_path, root, plan, folder)


def _publish_auto(d, contract_path, root, plan, folder, extra=None):
    """Render into a temporary sibling under an exclusive claim, let extra(staging, marker) add files, then rename
    into place once; nothing is published on any failure. Returns the contract marker."""
    import shutil
    import tempfile
    if not folder.is_relative_to(root) or folder.exists():
        raise ValueError(f'{folder} exists or is outside the project; staged automatic inputs are immutable')
    folder.parent.mkdir(parents=True, exist_ok=True)
    claim = folder.parent / (folder.name + '.staging-lock')
    try:  # exclusive claim: a concurrent stage of the same destination fails instead of racing the rename
        os.close(os.open(claim, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600))
    except FileExistsError as error:
        raise ValueError(f'{claim} exists: another stage holds this destination, or a crashed one needs '
                         'reconciliation; nothing is overwritten') from error
    staging = None
    try:
        staging = Path(tempfile.mkdtemp(prefix='.' + folder.name + '.', dir=folder.parent))
        (staging / 'copies').mkdir()

        def write(_, rel, image, icc):
            data = _png(image, icc)
            (staging / rel).write_bytes(data)
            return _sha(data)

        copies, sheets = _auto_render(plan, root, write)
        if not copies:
            (staging / 'copies').rmdir()
        data, marker = _manifest_marker(d, contract_path, root, plan, folder, copies, sheets)
        (staging / 'manifest.json').write_bytes(data)
        if extra is not None:
            extra(staging, marker)
        _rename_noreplace(staging, folder)  # exclusive: an outsider's destination, even an empty one, is never replaced
    except BaseException:
        if staging is not None:
            shutil.rmtree(staging, ignore_errors=True)  # only this operation's own temporary folder
        raise
    finally:
        claim.unlink()
    return marker


def _manifest_marker(d, contract_path, root, plan, folder, copies, sheets):
    """(manifest bytes, contract marker) for rendered records; shared by staging and the r3 in-memory preview."""
    data = (json.dumps(_auto_manifest(d, root, plan, copies, sheets), ensure_ascii=False, indent=2) + '\n').encode()
    return data, {'revision': plan['revision'], 'policy': plan['policy'], 'choice': _choice(plan),
                  'manifest': {'path': os.path.relpath(folder / 'manifest.json', contract_path.parent), 'sha256': _sha(data)}}


def _rename_noreplace(source, destination):
    """Atomic rename that fails instead of replacing anything at destination (POSIX rename replaces an empty
    directory). macOS renamex_np(RENAME_EXCL) or Linux renameat2(RENAME_NOREPLACE); elsewhere, or on a filesystem
    that rejects the flag, nothing is published."""
    import ctypes
    import errno
    import sys
    try:
        libc = ctypes.CDLL(None, use_errno=True)
    except OSError:
        libc = None
    src, dst = os.fsencode(source), os.fsencode(destination)
    if sys.platform == 'darwin' and hasattr(libc, 'renamex_np'):
        call = libc.renamex_np
        call.argtypes, call.restype = [ctypes.c_char_p, ctypes.c_char_p, ctypes.c_uint], ctypes.c_int
        result = call(src, dst, 0x00000004)  # RENAME_EXCL
    elif sys.platform.startswith('linux') and hasattr(libc, 'renameat2'):
        call = libc.renameat2
        call.argtypes = [ctypes.c_int, ctypes.c_char_p, ctypes.c_int, ctypes.c_char_p, ctypes.c_uint]
        call.restype = ctypes.c_int
        result = call(-100, src, -100, dst, 1)  # AT_FDCWD, RENAME_NOREPLACE
    else:
        raise ValueError('No exclusive no-replace rename on this platform; staged automatic inputs are not published')
    if result != 0:
        code = ctypes.get_errno()
        if code in (errno.EEXIST, errno.ENOTEMPTY):
            raise ValueError(f'{destination} appeared while staging; it is left untouched and nothing is overwritten')
        if code in (errno.EINVAL, errno.ENOSYS, errno.ENOTSUP, getattr(errno, 'EOPNOTSUPP', errno.ENOTSUP)):
            raise ValueError('This filesystem does not support an exclusive rename; staged automatic inputs are not published')
        raise OSError(code, os.strerror(code), str(destination))


# Ordinary fresh preparation (image_request._prepare): derive a marked sibling contract once, automatically.
DERIVATION_SCHEMA = 'automatic-input-copies-derivation-r1'
DERIVATION_FILE = 'derivation.json'  # inside the staged folder, so no extra sibling JSON sits beside contracts


def _identity(path):
    st = os.lstat(path)
    return st.st_dev, st.st_ino


def _derived_bytes(d, marker):
    return (json.dumps({**d, 'input_sheets': marker}, ensure_ascii=False, indent=2) + '\n').encode()


def _consumed(root, contract_rel):
    """The first immutable request or durable usage receipt that pins this contract path, if any."""
    from inspiration_selection import _usage_records
    for path in _usage_records(root):
        try:
            record = json.loads(path.read_text())
        except ValueError as error:
            raise ValueError(f'Unreadable immutable record {path}; reconcile before automatic preparation') from error
        contract = record.get('contract') if isinstance(record, dict) else None
        if isinstance(contract, dict) and isinstance(contract.get('path'), str) \
                and os.path.normpath(contract['path']) == contract_rel:
            return path
    return None


def _names(contract_path, data, revision=AUTO_REVISION):
    """Controlled, source-bound names: the derived contract beside its source (all contract-relative paths keep
    their meaning) and the staged folder holding sheets, copies, manifest and derivation receipt."""
    # r3 only: the tag excludes the authority pin, so the derived path (and so the request id) cannot depend on the
    # authority that names that id; r1/r2 keep their exact historical byte tag.
    tag = (_authority_excluded_sha(json.loads(data)) if revision == AUTO_ADDITIONAL_REVISION else _sha(data))[:12]
    stem = contract_path.stem
    return (contract_path.with_name(f'{stem}.{revision}-{tag}.json'),
            contract_path.parent / 'input-auto' / f'{stem}-{tag}')


def _verify_derivation(d, data, contract_path, derived, folder, root):
    """An existing bundle is reused only when complete and exact: receipt pins, source-plus-marker-only bytes and a
    read-only replay of every copy and sheet. Anything else holds for root reconciliation; nothing is overwritten."""
    hold = (f'Automatic derivation bundle {derived.name} / {folder.name} is incomplete or inconsistent; '
            'root reconciles, nothing is overwritten or removed')
    receipt_path = folder / DERIVATION_FILE
    if not (derived.is_file() and not derived.is_symlink() and folder.is_dir() and not folder.is_symlink()
            and receipt_path.is_file()):
        raise ValueError(hold)
    try:
        receipt = json.loads(receipt_path.read_text())
        raw = derived.read_bytes()
        marked = json.loads(raw)
    except ValueError as error:
        raise ValueError(hold) from error
    marker = receipt.get('marker') if isinstance(receipt, dict) else None
    source = receipt.get('source') if isinstance(receipt, dict) else None
    if (_auto_revision(d) == AUTO_ADDITIONAL_REVISION and isinstance(source, dict)
            and source.get('path') == str(contract_path.relative_to(root)) and source.get('sha256') != _sha(data)):
        raise ValueError(hold + ': the source changed after staging (for example another authority pin); the staged '
                         'bundle is never reused or overwritten for a different source')
    if (not isinstance(receipt, dict) or receipt.get('schema') != DERIVATION_SCHEMA or receipt.get('revision') != _auto_revision(d)
            or receipt.get('source') != {'path': str(contract_path.relative_to(root)), 'sha256': _sha(data)}
            or receipt.get('derived') != {'path': str(derived.relative_to(root)), 'sha256': _sha(raw)}
            or raw != _derived_bytes(d, marker) or marked.get('input_sheets') != marker):
        raise ValueError(hold)
    model_inputs(marked, derived, root)  # read-only full replay: policy, choice, copies, sheets, manifest
    return derived


def _auto_eligible(contract_path, root):
    """Read-only: (d, data, plan, derived, folder, source_rel) when preparation derives or reuses an automatic contract,
    else None. Shared by auto_contract and auto_preview so the two can never disagree."""
    data = contract_path.read_bytes()
    d = json.loads(data)
    revision = _auto_revision(d)
    if revision == AUTO_ADDITIONAL_REVISION and _gate_regeneration(d, root):
        return None  # AGENTS r140: never packed; over five inputs the count fails and root holds the slot
    if revision == AUTO_ROW_REVISION:
        covered = row_product_group.validate(d) is not None  # AGENTS r136: every role of a joint row
    else:
        g = variant_group.validate(d)
        covered = g is not None and (d.get('role') in g['grouped_roles'] or (
            revision == AUTO_ADDITIONAL_REVISION and (d.get('job'), d.get('role')) in AUTO_ADDITIONAL_FOCUS_ROLES))
    if (not covered or 'input_sheets' in d or not contract_path.is_relative_to(root)
            or not (root / POLICIES[revision][0]).exists()):
        return None  # not covered, already routed, or policy not adopted: historical behaviour
    source_rel = str(contract_path.relative_to(root))
    if _consumed(root, source_rel):
        return None  # already used by an immutable request: its bytes and route stay as they are
    variant_group.check_sources(d, contract_path, root)
    row_product_group.check_sources(d, contract_path, root)
    plan = _plan(d, contract_path, root)  # validates the adopted policy; terminal when invalid
    if plan is None:
        return None
    if revision != AUTO_ADDITIONAL_REVISION and (ADDITIONAL_FIELD in d or ADDITIONAL_AUTHORITY in d):
        raise ValueError(revision + ' does not derive additional-generation contracts: the authority names a '
                         'request id that the derived path would change; root reconciles')
    derived, folder = _names(contract_path, data, revision)
    if revision == AUTO_ADDITIONAL_REVISION:
        _one_per_role(d, root, str(derived.relative_to(root)))
    return d, data, plan, derived, folder, source_rel


def _gate_regeneration(d, root):
    """Whether the contract's pinned authority is an identity-gate regeneration (AGENTS r140), which r3 never packs."""
    descriptor = d.get(ADDITIONAL_AUTHORITY)
    if not descriptor:
        return False
    from first_try_delivery import pin
    return json.loads(pin(root, descriptor).read_text()).get('revision') == 'identity-gate-regeneration-r1'


def _one_per_role(d, root, derived_rel):
    """r3 is one-off: once any immutable r3 request exists for this job/role, only that same derived contract may
    reach preparation again (where request immutability then refuses); another source never gets a second bundle."""
    import re
    derived_name = re.compile(r'\.' + re.escape(AUTO_ADDITIONAL_REVISION) + r'-[0-9a-f]{12}\.json$')
    records = list(_r3_records(root))  # one walk of the project for both kinds of evidence
    for path in (p for p in records if p.name != DERIVATION_FILE):
        try:
            record = json.loads(path.read_text())
        except ValueError as error:
            raise ValueError(f'Unreadable immutable record {path}; reconcile before automatic preparation') from error
        if not isinstance(record, dict):
            continue
        contract = record.get('contract')
        pinned = contract.get('path') if isinstance(contract, dict) else None
        pinned = os.path.normpath(pinned) if isinstance(pinned, str) else None
        if path.name == 'request.json':
            marker = record.get('input_sheets')
            r3 = isinstance(marker, dict) and marker.get('revision') == AUTO_ADDITIONAL_REVISION
        else:  # the durable usage receipt outlives request cleanup; the derived contract's controlled name proves r3
            r3 = pinned is not None and derived_name.search(pinned) is not None
        if r3 and (record.get('job'), record.get('role')) == (d['job'], d['role']) and pinned != derived_rel:
            raise ValueError(f'{AUTO_ADDITIONAL_REVISION} already prepared {path} for {d["job"]} {d["role"]}; '
                             'it is one-off and never prepares another source for the same role')
    for path in (p for p in records if p.name == DERIVATION_FILE):  # staged before an interruption, no request yet
        try:
            receipt = json.loads(path.read_text())
        except ValueError as error:
            raise ValueError(f'Unreadable derivation receipt {path}; reconcile before automatic preparation') from error
        derived = receipt.get('derived') if isinstance(receipt, dict) else None
        staged = derived.get('path') if isinstance(derived, dict) else None
        if (isinstance(receipt, dict) and receipt.get('revision') == AUTO_ADDITIONAL_REVISION
                and (receipt.get('job'), receipt.get('role')) == (d['job'], d['role'])
                and not (isinstance(staged, str) and os.path.normpath(staged) == derived_rel)):
            raise ValueError(f'{AUTO_ADDITIONAL_REVISION} already staged {path.parent} for {d["job"]} {d["role"]}; '
                             'it is one-off and never prepares another source for the same role')


def _r3_records(root):
    """In one walk: every immutable request.json and durable inspiration-usage.json (the directories
    inspiration_selection._usage_records skips are skipped here too) and every published automatic derivation
    receipt (input-auto/<bundle>/derivation.json)."""
    excluded = {'node_modules', '.venv', 'venv', '.git', '__pycache__', '.cache', 'validation-snapshots'}
    for base, dirs, filenames in os.walk(root):
        dirs[:] = [name for name in dirs if name not in excluded]
        for name in ('request.json', 'inspiration-usage.json'):
            if name in filenames:
                yield Path(base) / name
        if DERIVATION_FILE in filenames and Path(base).parent.name == 'input-auto':
            yield Path(base) / DERIVATION_FILE


def _staged_receipts(root):
    """Every published automatic derivation receipt under root."""
    return (p for p in _r3_records(root) if p.name == DERIVATION_FILE)


def auto_preview(contract_path, root):
    """Read-only: the derived contract path ordinary preparation would use for this source, or None when preparation
    compiles the source itself. An existing bundle is verified (read-only replay); an inconsistent one raises."""
    contract_path, root = Path(contract_path).resolve(), Path(root).resolve()
    found = _auto_eligible(contract_path, root)
    if found is None:
        return None
    d, data, _, derived, folder, _ = found
    if derived.exists() or folder.exists() or (folder.parent / (folder.name + '.staging-lock')).exists():
        _verify_derivation(d, data, contract_path, derived, folder, root)
    return derived


def preview(contract_path, root):
    """Read-only automatic-input-copies-r3 preview for request-id and prepare; None for every other contract.

    {'path': derived} when the exact bundle already exists (verified by full replay), else {'path', 'bytes', 'inputs'}:
    the derived contract bytes and sheet model inputs prepare would stage, rendered by the same _auto_render and
    manifest code into a hashing sink of the exact PNG bytes. Nothing is written."""
    contract_path, root = Path(contract_path).resolve(), Path(root).resolve()
    if not _additional(json.loads(contract_path.read_bytes())):
        return None  # r1/r2 and historical routes: nothing extra is read or decided here
    found = _auto_eligible(contract_path, root)
    if found is None or found[2]['revision'] != AUTO_ADDITIONAL_REVISION:
        return None
    d, data, plan, derived, folder, _ = found
    if derived.exists() or folder.exists() or (folder.parent / (folder.name + '.staging-lock')).exists():
        return {'path': _verify_derivation(d, data, contract_path, derived, folder, root)}
    copies, sheets = _auto_render(plan, root, lambda _, rel, image, icc: _sha(_png(image, icc)))
    _, marker = _manifest_marker(d, contract_path, root, plan, folder, copies, sheets)
    return {'path': derived, 'source': contract_path, 'bytes': _derived_bytes(d, marker),
            'inputs': _input_records(plan, folder, sheets, root)}


def auto_contract(contract_path, root):
    """(effective contract path, artifacts created by this call) for ordinary fresh preparation.

    Unchanged (source path, nothing written) unless the standing policy file exists and the source is an unmarked
    grouped role, never pinned by an immutable request or usage receipt, whose direct inputs exceed MAX_INPUTS.
    Then, once: every copy and sheet is staged atomically with its derivation receipt, and a marked sibling
    contract (source plus input_sheets only) is published without clobbering. The source bytes are never written.
    Policy, identity, integrity and capacity failures are terminal; no strategy falls back to dropping inputs."""
    contract_path, root = Path(contract_path).resolve(), Path(root).resolve()
    found = _auto_eligible(contract_path, root)
    if found is None:
        return contract_path, []
    d, data, plan, derived, folder, source_rel = found
    if derived.exists() or folder.exists() or (folder.parent / (folder.name + '.staging-lock')).exists():
        return _verify_derivation(d, data, contract_path, derived, folder, root), []

    def receipt(staging, marker):
        body = {'schema': DERIVATION_SCHEMA, 'revision': plan['revision'], 'job': d['job'], 'role': d['role'],
                'source': {'path': source_rel, 'sha256': _sha(data)},
                'derived': {'path': str(derived.relative_to(root)), 'sha256': _sha(_derived_bytes(d, marker))},
                'policy': plan['policy'], 'marker': marker,
                'note': 'Derived for ordinary fresh preparation; the source contract bytes are unchanged.'}
        if plan['revision'] == AUTO_ADDITIONAL_REVISION:  # traceability only; the manifest and names exclude the authority
            body.update(source_authority_excluded_sha256=_authority_excluded_sha(d), authorization=d.get(ADDITIONAL_AUTHORITY))
        (staging / DERIVATION_FILE).write_bytes((json.dumps(body, ensure_ascii=False, indent=2) + '\n').encode())

    marker = _publish_auto(d, contract_path, root, plan, folder, extra=receipt)
    created = [(folder, _identity(folder))]
    try:
        temporary = derived.with_name(f'.{derived.name}.{os.getpid()}.tmp')
        try:
            temporary.write_bytes(_derived_bytes(d, marker))
            os.link(temporary, derived)  # atomic and no-clobber: an existing name fails instead of being replaced
        finally:
            temporary.unlink(missing_ok=True)
        created.append((derived, _identity(derived)))
    except BaseException:
        rollback(created)
        raise
    return derived, created


def rollback(created):
    """Remove exactly what auto_contract created, newest first, only while each path is still that same file
    system object; a replaced, linked or pre-existing path is left for reconciliation."""
    import shutil
    for path, ident in reversed(created):
        try:
            if _identity(path) != ident:
                continue
        except FileNotFoundError:
            continue
        if path.is_dir() and not path.is_symlink():
            shutil.rmtree(path)
        else:
            path.unlink()


def _auto_inputs(d, contract_path, root, marker):
    """Read-only replay of AUTO_REVISION: re-decide from the policy and header probes, re-derive every copy and
    sheet one at a time and compare decoded pixels, mode, size and ICC, then the whole manifest."""
    if (set(marker) != {'revision', 'policy', 'choice', 'manifest'} or not isinstance(marker['choice'], dict)
            or set(marker['choice']) != {'strategy', 'max_edge'}):
        raise ValueError('input_sheets ' + str(marker.get('revision')) + ' requires {revision, policy: {path, sha256}, '
                         'choice: {strategy, max_edge}, manifest: {path, sha256}}')
    path, data = _pinned(marker['manifest'], Path(contract_path).resolve().parent, root, 'input_sheets manifest')
    if marker['revision'] != _auto_revision(d):
        raise ValueError('input_sheets ' + marker['revision'] + ' does not cover this contract group')
    plan = _plan(d, contract_path, root)
    if plan is None:
        raise ValueError(AUTO_REVISION + ': direct originals now fit; the marker no longer matches the deterministic choice')
    if marker['policy'] != plan['policy']:
        raise ValueError(AUTO_REVISION + ' standing policy pin differs from the adopted receipt')
    if marker['choice'] != _choice(plan):
        raise ValueError(AUTO_REVISION + ' marker choice differs from the deterministic choice ' + json.dumps(_choice(plan)))

    def compare(kind, rel, image, icc):
        file = path.parent / rel
        if not file.is_file() or file.is_symlink() or not file.resolve().is_relative_to(root):
            raise ValueError(f'Automatic input {rel} missing, a link or outside project')
        raw = file.read_bytes()
        with Image.open(io.BytesIO(raw)) as im:  # full canvas or copy: every tile, margin and gap, alpha included
            same = (im.format == 'PNG' and im.mode == image.mode and im.size == image.size
                    and im.info.get('icc_profile') == icc and im.tobytes() == image.tobytes())
        if not same:
            raise ValueError(f'Automatic input {rel} pixels or profile differ from its deterministic derivation')
        return _sha(raw)

    copies, sheets = _auto_render(plan, root, compare)
    manifest = _auto_manifest(d, root, plan, copies, sheets)
    if json.loads(data) != manifest:
        raise ValueError('input_sheets manifest differs from the deterministic automatic preparation of the complete ordered originals')
    return _input_records(plan, path.parent, sheets, root)


def _input_records(plan, folder, sheets, root):
    """Sheet model inputs in index order; shared by replay and the r3 in-memory preview."""
    keys = ('tile', 'sha256', 'box') if plan['strategy'] == 'native' else ('tile', 'sha256', 'copy_sha256', 'box')
    return [{'path': str((folder / s['path']).relative_to(root)), 'sha256': s['sha256'], 'use': 'identity_material_only',
             'input_sheet': s['index'], 'input_copies': plan['revision'], 'input_strategy': plan['strategy'],
             'tiles': [{k: t[k] for k in keys} for t in s['tiles']]} for s in sheets]


def model_inputs(d, contract_path, root):
    """Read-only: verify the pinned manifest and every sheet's full canvas; None when unmarked."""
    if 'input_sheets' not in d:
        return None
    marker, root = d['input_sheets'], Path(root).resolve()
    if row_product_group.validate(d) is not None:
        _source(d)  # AGENTS r136: a joint row replays only its automatic-input-copies-r2 marker
    if isinstance(marker, dict) and marker.get('revision') in (AUTO_REVISION, AUTO_ROW_REVISION, AUTO_ADDITIONAL_REVISION):
        return _auto_inputs(d, contract_path, root, marker)
    if isinstance(marker, dict) and marker.get('revision') == NORMALIZED_REVISION:
        return _normalized_inputs(d, contract_path, root, marker)
    if isinstance(marker, dict) and marker.get('revision') == COPY_REVISION:
        return _copy_inputs(d, contract_path, root, marker)
    pin = marker.get('manifest') if isinstance(marker, dict) else None
    if (set(marker if isinstance(marker, dict) else ()) != {'revision', 'manifest'}
            or marker['revision'] not in (REVISION, IDENTITY_REVISION)
            or not isinstance(pin, dict) or set(pin) != {'path', 'sha256'} or not isinstance(pin['path'], str)):
        raise ValueError('input_sheets requires {revision: ' + REVISION + ', manifest: {path, sha256}}')
    path = (Path(contract_path).resolve().parent / pin['path']).resolve()
    data = path.read_bytes() if path.is_file() and path.is_relative_to(root) else b''
    if _sha(data) != pin['sha256']:
        raise ValueError('input_sheets manifest bytes changed, missing or outside project')
    manifest, canvases = _expected(d, root, contract_path)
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
    """Marked grouped roles: per-variant image.tile groups in variant order; None when unmarked.

    A marked focus role's sheets hold only its own variant's originals, already named as the
    sole identity authority, so its prompt adds no line and never mentions unshown variants."""
    if 'input_sheets' not in d:
        return None
    kind, g = _source(d)
    groups = []
    if kind == 'identity':
        return None  # the sheets hold only this identity's originals, already named the sole identity authority
    if kind == 'row':
        items, show = g['members'], ROW_SHOW  # AGENTS r136: every member, every role
    elif d['role'] not in g['grouped_roles']:
        return None
    else:
        items, show = g['variants'], SHOW
    positions = {}
    for x in inputs:
        for t in x.get('tiles', ()):
            positions.setdefault(t['sha256'], []).append(f"{x['index']}.{t['tile']}")
    for v in items:
        found = list(dict.fromkeys(p for r in v['identity']['references'] for p in positions.get(r['sha256'], [])))
        if not found:
            raise ValueError(('Member ' if kind == 'row' else 'Variant ') + v['id'] + ' has no input sheet tile')
        groups.append(','.join(found))
    return show.format(len(items), '|'.join(groups))


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest='command', required=True)
    s = sub.add_parser('stage', help='write sheets and manifest once; print the contract marker')
    s.add_argument('contract')
    s.add_argument('--out')
    s.add_argument('--identity', action='store_true',
                   help='opt one jewelry/handbag identity without variant_group into ' + IDENTITY_REVISION)
    c = sub.add_parser('stage-copies', help=f'explicitly authorized {COPY_REVISION}: write smaller copies, '
                                            'sheets and manifest once; print the contract marker')
    c.add_argument('contract')
    c.add_argument('--authorization', required=True, help='scoped user authorization receipt naming this job and role')
    c.add_argument('--max-edge', type=int, required=True, help=f'copy long edge in pixels, {COPY_EDGE[0]}..{COPY_EDGE[1]}')
    c.add_argument('--out')
    n = sub.add_parser('stage-normalized', help=f'explicitly authorized {NORMALIZED_REVISION}: write sRGB-normalized '
                                                'smaller copies, sheets and manifest once; print the contract marker')
    n.add_argument('contract')
    n.add_argument('--authorization', required=True, help='scoped user receipt naming this job, role, counts, max_edge and sRGB')
    n.add_argument('--max-edge', type=int, required=True, help=f'copy long edge in pixels, {COPY_EDGE[0]}..{COPY_EDGE[1]}')
    n.add_argument('--out')
    a = sub.add_parser('stage-auto', help=f'standing-policy {AUTO_REVISION}: choose direct, native sheets, smaller copies or '
                                          'sRGB copies by arithmetic, stage once; print the contract marker')
    a.add_argument('contract')
    a.add_argument('--out')
    v = sub.add_parser('verify', help='read-only check of a marked contract; prints its sheet model inputs')
    v.add_argument('contract')
    args = p.parse_args()
    root = Path(__file__).resolve().parents[1]
    if args.command == 'stage-auto':
        marker = stage_auto(args.contract, root, args.out)
        print(json.dumps({'input_sheets': marker} if marker else
                         {'input_sheets': None, 'strategy': 'direct', 'note': 'direct originals fit; add no marker'}, indent=2))
    elif args.command == 'stage-normalized':
        print(json.dumps({'input_sheets': stage_normalized(args.contract, root, args.authorization, args.max_edge, args.out)},
                         indent=2))
    elif args.command == 'stage-copies':
        print(json.dumps({'input_sheets': stage_copies(args.contract, root, args.authorization, args.max_edge, args.out)},
                         indent=2))
    elif args.command == 'stage':
        print(json.dumps({'input_sheets': stage(args.contract, root, args.out, identity=args.identity)}, indent=2))
    else:
        path = Path(args.contract).resolve()
        print(json.dumps(model_inputs(json.loads(path.read_text()), path, root), indent=2))


if __name__ == '__main__':
    main()

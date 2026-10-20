"""Source-bound editorial graphic (AGENTS r126): one root-bound symbolic square graphic.

Narrow route for one exact source row (Bvlgari row 104). The scene depicts no
authentic product, so there is no product identity or SKU here: a symbolic image,
sheet-quoted collection names and pinned facts only. The CTA stays in the caption.
Validation and preparation write nothing to shared state; root registers the single
first-try dispatch, binds the folder route and enrolls delivery. No network or Drive.
"""
import hashlib
import json
import re
from pathlib import Path

REVISION = 'source-editorial-graphic-r1'
KIND = 'source_editorial_graphic'
ROLE = 'editorial-scene'
MEMBER_ROLE = 'editorial'
PROFILE = 'square'
SLOT = MEMBER_ROLE + ':' + PROFILE
SIDE = 1440
CHAIN_REVISION = 'source-editorial-chain-r1'
RENDER_REVISION = 'source-editorial-render-r1'
GUIDE_REVISION = 'source-editorial-square-guide-r1'
FIRST_TRY = 'first-try-workflow-r1'
# Ordinary generation and delivery roles can never be substituted for the scene role.
ORDINARY_ROLES = frozenset({'hero', 'studio', 'extra', 'studio_alt', 'studio_fifth', 'detail', 'video',
                            'notes', 'celebrity', 'story', 'seasonal'})
HOLD_REASON = 'two_collection_names_no_exact_jewelry_form_or_SKUs_stale_key_instruction'
KEYS = frozenset({'kind', 'revision', 'status', 'source_row', 'brief_revision', 'source_file_id', 'source_tab',
                  'source_sha256', 'assignment', 'instruction_receipt', 'supersedes_hold_reason',
                  'format_decision', 'depicts', 'lines', 'brands', 'slug'})
SOURCE_FIELDS = ('source_row', 'brief_revision', 'source_file_id', 'source_tab', 'source_sha256')
FORMAT = {'kind': 'root_editorial_choice', 'option': 'graphic',
          'source_quote': 'Keep the existing graphic/carousel format.',
          'profiles': ['square'], 'recovered_history': False}
DEPICTS = {'kind': 'symbolic', 'items': []}
LINE_ROLES = ('collection', 'styling')  # never `cta`: calls to action belong to the caption
SHEET_COLUMNS = ('Product / Topic', 'Graphic Designer Task')
FORBIDDEN_MEMBER_KEYS = ('generation_binding', 'cloud_derived_half_card', 'cloud_derived_ordinary')
SLUG = re.compile(r'[a-z0-9]+(?:-[a-z0-9]+)*')
SHA = re.compile(r'[a-f0-9]{64}')
PROMPT_LIMIT = 150
GUIDE_SIZE = (1024, 1024)
# Normalized guide regions shared by the prompt, guide and renderer.
KEY_REGION = (0.10, 0.30, 0.54, 0.80)
TYPE_REGION = (0.58, 0.10, 0.935, 0.90)
SERIF = 'assets/fonts/collection-serif/CormorantGaramond[wght].ttf'
SANS = '/System/Library/Fonts/Supplemental/Arial.ttf'
BELLE_HOUSE = {'black': 'assets/brand/belle-house-logo-black-transparent.png',
               'white': 'assets/brand/belle-house-logo-white-transparent.png'}


def require(condition, message):
    if not condition:
        raise ValueError('AGENTS r126: ' + message)


def canonical(value):
    return json.dumps(value, sort_keys=True, separators=(',', ':'), ensure_ascii=False).encode()


def digest(value):
    return hashlib.sha256(canonical(value)).hexdigest()


def sha_file(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def _rel(value):
    return (isinstance(value, str) and bool(value) and not value.startswith('/')
            and '..' not in value.split('/'))


def _pin_shape(value):
    return (isinstance(value, dict) and set(value) == {'path', 'sha256'} and _rel(value['path'])
            and isinstance(value['sha256'], str) and bool(SHA.fullmatch(value['sha256'])))


def pin(root, descriptor, what):
    require(_pin_shape(descriptor), what + ' needs an exact relative {path, sha256} pin')
    path = Path(root) / descriptor['path']
    require(not path.is_symlink() and path.is_file() and sha_file(path) == descriptor['sha256'],
            what + ' missing or changed: ' + descriptor['path'])
    return path


def leaf_name(job):
    """Deterministic editorial leaf from the sheet topic; never the jewellery product branch."""
    from folder_names import perfume_folder_name
    return perfume_folder_name(job, job.get('product'))


def _assignment(job):
    a = job.get('source_assignment')
    raw = a.get('raw_assignment') if isinstance(a, dict) else None
    return raw.strip() if isinstance(raw, str) else None


def validate_binding(job_raw, entry, live_row=None, root=None):
    """Exact binding checks; return its canonical sha256.

    Without `live_row`/`root` (the pure production-scope projection) only queue-level
    checks run. require_editorial passes both, so every gate re-reads the live row and
    the pinned receipt and fact bytes.
    """
    require(isinstance(job_raw, dict) and isinstance(job_raw.get('id'), str), 'exact queue job required')
    require('##' not in job_raw['id'] and not job_raw.get('parent_job_id'),
            'source editorial binds one standalone source row only')
    require(isinstance(entry, dict) and set(entry) == KEYS, 'binding keys differ from the exact schema')
    require(entry['kind'] == KIND and entry['revision'] == REVISION and entry['status'] == 'approved',
            'binding kind/revision/status differ')
    for field in SOURCE_FIELDS:
        require(entry[field] == job_raw.get(field), 'binding ' + field + ' differs from the queue job')
    require(type(entry['source_row']) is int, 'source_row must be an integer')
    require(entry['assignment'] == 'Quentin' and _assignment(job_raw) == 'Quentin',
            'assignment must be exactly Quentin')
    require(job_raw.get('production_mode') != 'real_original_footage', 'real/original footage is not our work')
    require(entry['supersedes_hold_reason'] == HOLD_REASON, 'binding supersedes only the exact Bvlgari hold')
    hold = job_raw.get('production_hold')
    require(not hold or (isinstance(hold, dict) and hold.get('reason') == HOLD_REASON),
            'another production hold applies')
    require(_pin_shape(entry['instruction_receipt']), 'instruction receipt pin required')
    require(entry['format_decision'] == FORMAT, 'format must be the root square graphic choice, not recovered history')
    require(entry['depicts'] == DEPICTS, 'symbolic imagery only; no depicted item or SKU')
    require(entry['brands'] == ['Bvlgari'], 'brands must be exactly Bvlgari')
    require(isinstance(entry['slug'], str) and bool(SLUG.fullmatch(entry['slug'])), 'slug must be kebab-case')
    source = (live_row if live_row is not None else job_raw).get('source') or {}
    lines = entry['lines']
    require(isinstance(lines, list) and lines, 'lines required')
    seen = set()
    for line in lines:
        require(isinstance(line, dict) and set(line) == {'role', 'text', 'basis'}, 'line needs exactly role, text, basis')
        require(line['role'] in LINE_ROLES, 'line role must be collection or styling (CTA stays in the caption)')
        text = line['text']
        require(isinstance(text, str) and text.strip() == text and text and '\n' not in text and text not in seen,
                'line text must be one unique trimmed line')
        seen.add(text)
        basis = line['basis']
        if line['role'] == 'collection':
            require(isinstance(basis, dict) and set(basis) == {'kind', 'column'} and basis['kind'] == 'sheet_quote'
                    and basis['column'] in SHEET_COLUMNS, 'collection line needs a sheet_quote basis')
            value = source.get(basis['column'])
            require(isinstance(value, str) and text in value, 'sheet_quote is not an exact substring of ' + basis['column'])
        else:
            require(isinstance(basis, dict) and set(basis) == {'kind', 'url', 'path', 'sha256', 'excerpt'}
                    and basis['kind'] == 'pinned_fact' and isinstance(basis['url'], str)
                    and basis['url'].startswith('https://') and isinstance(basis['excerpt'], str)
                    and _pin_shape({'path': basis['path'], 'sha256': basis['sha256']}),
                    'styling line needs a pinned_fact basis')
            require(text in basis['excerpt'], 'pinned excerpt lacks the styling text')
            if root is not None:
                fact = pin(root, {'path': basis['path'], 'sha256': basis['sha256']}, 'pinned fact')
                require(basis['excerpt'] in fact.read_text(errors='replace'), 'pinned fact lacks the excerpt')
    require(sum(1 for x in lines if x['role'] == 'collection') >= 1, 'at least one sheet-quoted collection line')
    require(sum(1 for x in lines if x['role'] == 'styling') <= 2, 'at most two styling lines')
    if live_row is not None:
        require(live_row.get('id') == job_raw['id'], 'live row id differs')
        for field in SOURCE_FIELDS:
            require(entry[field] == live_row.get(field), 'binding ' + field + ' differs from the live row')
        require(isinstance(live_row.get('raw_assignment'), str) and live_row['raw_assignment'].strip() == 'Quentin',
                'live assignment is not Quentin')
    if root is not None:
        receipt = json.loads(pin(root, entry['instruction_receipt'], 'instruction receipt').read_text())
        expected = {'id': job_raw['id'], **{k: entry[k] for k in SOURCE_FIELDS}}
        require(receipt.get('source_binding') == expected, 'instruction receipt source_binding differs')
    return digest(entry)


# ---------------------------------------------------------------- preparation and dispatch

def compile_prompt(entry):
    """Deterministic scene prompt from the binding; fails rather than truncating."""
    require(entry.get('depicts') == DEPICTS, 'symbolic imagery only')
    text = ('Photorealistic close-up of one generic antique decorative key resting on a dark surface, '
            'against a subtle moonlit shadow; quiet Halloween mystery mood. Square composition. '
            'Keep the key compact in the left region marked on the final guide image and leave the right side '
            'calm, dark and empty for typography added later. The first image is a creative original: take only '
            'its light, materials and atmosphere, and adapt its layout to this single key. '
            'No jewellery, rings, bracelets, necklaces or pendants. No brand marks, logos, text, letters or numbers '
            'anywhere. The final image is a planning guide only; never render its lines or shapes.')
    words = len(text.split())
    require(words <= PROMPT_LIMIT, 'prompt exceeds 150 words')
    return text


def guide_bytes():
    """Deterministic square planning guide: key region and quiet type region outlines, no text."""
    import io
    from PIL import Image, ImageDraw
    w, h = GUIDE_SIZE
    im = Image.new('RGB', GUIDE_SIZE, (128, 128, 128))
    d = ImageDraw.Draw(im)
    box = lambda r: [round(r[0] * w), round(r[1] * h), round(r[2] * w), round(r[3] * h)]
    d.rectangle(box(KEY_REGION), outline=(255, 255, 255), width=6)
    d.rectangle(box(TYPE_REGION), outline=(32, 32, 32), width=6)
    out = io.BytesIO()
    im.save(out, format='PNG', optimize=False)
    return out.getvalue()


def write_guide(path):
    path = Path(path)
    data = guide_bytes()
    if path.exists():
        require(path.read_bytes() == data, 'existing guide differs from the deterministic guide')
    else:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
    return {'sha256': hashlib.sha256(data).hexdigest()}


def _check_inputs(root, creative, guide, selection, inventory, *, fresh=False):
    """Exact pins always. fresh (new preparation and unattempted dispatch, never chain replay): the whole r83
    inventory check against the active workflow run, as source_carousel does."""
    pin(root, creative, 'creative original')
    guide_path = pin(root, guide, 'guide')
    require(guide_path.read_bytes() == guide_bytes(), 'guide differs from the deterministic regeneration')
    m = json.loads(pin(root, selection, 'selection manifest').read_text())
    snapshot = pin(root, inventory, 'r83 inventory')
    inv = json.loads(snapshot.read_text())
    if fresh:
        from drive_reference_review import validate_active_run_inventory
        validate_active_run_inventory(inv, snapshot, root)
    selected = m.get('selected') if isinstance(m, dict) else None
    require(isinstance(m, dict) and m.get('revision') == 'inspiration-selection-r1' and isinstance(selected, dict)
            and selected.get('original_sha256') == creative['sha256'],
            'selection manifest must select exactly this creative original')
    reviews = inv.get('visual_reviews') if isinstance(inv, dict) else None
    require(isinstance(reviews, list) and any(isinstance(r, dict) and r.get('file_id') == selected.get('file_id')
                                              and r.get('sha256') == creative['sha256'] for r in reviews),
            'creative original is not a visually reviewed inventory file')


def _request_body(root, job_id, ed, creative, guide, selection, inventory):
    b = ed['binding']
    return {'revision': REVISION, 'first_try_workflow_revision': FIRST_TRY, 'job': job_id, 'role': ROLE,
            'binding_sha256': ed['binding_sha256'], **{k: b[k] for k in SOURCE_FIELDS},
            'instruction_receipt_sha256': b['instruction_receipt']['sha256'],
            'prompt': compile_prompt(b), 'guide_revision': GUIDE_REVISION,
            'inputs': [{'kind': 'creative_original', **creative}, {'kind': 'guide', **guide}],
            'creative_sha256': creative['sha256'], 'guide_sha256': guide['sha256'],
            'selection_manifest': dict(selection), 'selection_manifest_sha256': selection['sha256'],
            'inventory': dict(inventory), 'inventory_sha256': inventory['sha256'],
            'automatic_retry': False}


def _out_dir(root, job_id, out_dir):
    return Path(out_dir) if out_dir else Path(root) / 'outputs/source-editorial' / job_id


def prepare(root, job_id, *, creative, guide, selection_manifest, inventory, out_dir=None):
    """Idempotent: identical inputs return the same request; other inputs for this job fail.

    Writes only the immutable request file. Never touches the attempt registry.
    """
    from production_scope import require_editorial
    ed = require_editorial(root, job_id, purpose='editorial scene preparation')
    _check_inputs(root, creative, guide, selection_manifest, inventory, fresh=True)
    body = _request_body(root, job_id, ed, creative, guide, selection_manifest, inventory)
    request_id = digest(body)
    folder = _out_dir(root, job_id, out_dir)
    path = folder / f'request-{request_id}.json'
    data = canonical({'request_id': request_id, 'body': body})
    others = [p for p in folder.glob('request-*.json') if p != path] if folder.is_dir() else []
    require(not others, 'editorial scene request already prepared with other inputs')
    if path.exists():
        require(path.read_bytes() == data, 'prepared request bytes changed')
    else:
        folder.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
    return {'request_id': request_id, 'path': str(path), 'sha256': hashlib.sha256(data).hexdigest()}


def read_request(path):
    data = Path(path).read_bytes()
    d = json.loads(data)
    require(isinstance(d, dict) and set(d) == {'request_id', 'body'} and isinstance(d['body'], dict),
            'editorial request shape differs')
    require(d['request_id'] == digest(d['body']) and data == canonical(d), 'request edited after preparation')
    body = d['body']
    require(body.get('role') == ROLE and body.get('role') not in ORDINARY_ROLES and body.get('revision') == REVISION,
            'only the editorial-scene role is accepted')
    require(isinstance(body.get('job'), str) and '##' not in body['job'], 'exact editorial job required')
    return d['request_id'], body


def preflight_dispatch(root, request_path):
    """Read-only, immediately before root's registered dispatch; nothing is written."""
    request_id, body = read_request(request_path)
    from production_scope import require_editorial
    ed = require_editorial(root, body['job'], purpose='editorial dispatch')
    require(body['binding_sha256'] == ed['binding_sha256'], 'live editorial binding changed since preparation')
    b = ed['binding']
    for field in SOURCE_FIELDS:
        require(body.get(field) == b[field] == ed['live_row'].get(field), 'source ' + field + ' changed')
    require(body.get('instruction_receipt_sha256') == b['instruction_receipt']['sha256'], 'instruction receipt changed')
    pin(root, b['instruction_receipt'], 'instruction receipt')
    pins = _rederive(root, body, ed, fresh=True)  # unattempted dispatch: r83 again
    import first_try_generation
    first_try_generation.require_new(body, root, request_id)
    return {'request_id': request_id, 'binding_sha256': ed['binding_sha256'], 'automatic_retry': False,
            'input_hashes': {k: v['sha256'] for k, v in pins.items()}}


def _rederive(root, body, ed, *, fresh=False):
    """Re-pin every input against its current bytes and re-derive the whole body from the live binding."""
    inputs = body.get('inputs')
    require(isinstance(inputs, list) and len(inputs) == 2 and all(isinstance(x, dict) for x in inputs)
            and [x.get('kind') for x in inputs] == ['creative_original', 'guide'],
            'exactly the creative original first and the guide last')
    creative = {k: inputs[0].get(k) for k in ('path', 'sha256')}
    guide = {k: inputs[1].get(k) for k in ('path', 'sha256')}
    selection, inventory = body.get('selection_manifest'), body.get('inventory')
    require(_pin_shape(selection) and _pin_shape(inventory), 'selection manifest and inventory need exact pins')
    require(creative['sha256'] == body.get('creative_sha256') and guide['sha256'] == body.get('guide_sha256')
            and selection['sha256'] == body.get('selection_manifest_sha256')
            and inventory['sha256'] == body.get('inventory_sha256'), 'request input pins disagree')
    _check_inputs(root, creative, guide, selection, inventory, fresh=fresh)
    require(body == _request_body(root, body['job'], ed, creative, guide, selection, inventory),
            'request no longer re-derives from the current binding and inputs')
    return {'creative': creative, 'guide': guide, 'selection_manifest': dict(selection), 'inventory': dict(inventory)}


# ---------------------------------------------------------------- chain, render, delivery member

def bind(root, request_path, master_path, *, attestation):
    """Immutable chain from the exact request to the actual master; written once."""
    require(isinstance(attestation, str) and len(attestation.strip()) >= 20, 'worker attestation required')
    root = Path(root)
    request_path = Path(request_path).resolve()
    master_path = Path(master_path).resolve()
    request_id, body = read_request(request_path)
    from PIL import Image
    with Image.open(master_path) as im:
        im.load()
        size = list(im.size)
    chain = {'revision': CHAIN_REVISION, 'job': body['job'], 'role': ROLE, 'request_id': request_id,
             'binding_sha256': body['binding_sha256'],
             'request': {'path': str(request_path.relative_to(root)), 'sha256': sha_file(request_path)},
             'master': {'path': str(master_path.relative_to(root)), 'sha256': sha_file(master_path), 'size': size},
             'attestation': attestation.strip()}
    path = request_path.parent / f'chain-{request_id}.json'
    data = canonical(chain)
    if path.exists():
        require(path.read_bytes() == data, 'editorial chain already bound to another master')
    else:
        path.write_bytes(data)
    return {'path': str(path.relative_to(root)), 'sha256': hashlib.sha256(data).hexdigest()}


def verify_chain(chain_descriptor, *, root, expected_master_sha256):
    """Fully re-derive the immutable request body from the current binding and exact input pins.

    The creative original, guide, selection manifest and r83 inventory are each re-pinned against
    their current bytes. Never image_request.verify_chain.
    """
    chain = json.loads(pin(root, chain_descriptor, 'editorial chain').read_text())
    require(isinstance(chain, dict) and chain.get('revision') == CHAIN_REVISION and chain.get('role') == ROLE,
            'editorial chain revision/role differ')
    request = pin(root, chain['request'], 'editorial request')
    request_id, body = read_request(request)
    require(chain['request_id'] == request_id and chain['job'] == body['job']
            and chain['binding_sha256'] == body['binding_sha256'], 'chain differs from its request')
    master = chain.get('master') or {}
    require(master.get('sha256') == expected_master_sha256, 'chain master differs')
    pin(root, {'path': master['path'], 'sha256': master['sha256']}, 'editorial master')
    from production_scope import require_editorial
    ed = require_editorial(root, body['job'], purpose='editorial chain verification')
    require(body['binding_sha256'] == ed['binding_sha256'], 'editorial binding changed after the master was bound')
    for field in SOURCE_FIELDS:
        require(body.get(field) == ed['binding'][field] == ed['live_row'].get(field), 'source ' + field + ' changed')
    pins = _rederive(root, body, ed)
    return {'job': body['job'], 'role': ROLE, 'request_id': request_id, 'binding_sha256': ed['binding_sha256'],
            'master_sha256': master['sha256'], 'master_path': master['path'], 'binding': ed['binding'],
            'request': dict(chain['request']), 'inputs': pins}


def _font(path, size, serif):
    from PIL import ImageFont
    font = ImageFont.truetype(str(path), round(size))
    if serif:
        font.set_variation_by_axes([600])
    return font


def _font_pin(root, rel):
    path = Path(rel) if rel.startswith('/') else Path(root) / rel
    return path, {'path': rel, 'sha256': sha_file(path)}


def render(root, job_id, chain_descriptor, out_dir):
    """Deterministic square: full-frame crop, sheet-quoted/pinned lines, BVLGARI and Belle House logos."""
    from PIL import Image, ImageDraw, ImageOps, ImageStat
    import brand_logos
    import export_media
    import fixed_logo_slots
    from layout_spacing import safe_bounds
    root = Path(root)
    chain = json.loads(pin(root, chain_descriptor, 'editorial chain').read_text())
    verified = verify_chain(chain_descriptor, root=root, expected_master_sha256=chain['master']['sha256'])
    require(verified['job'] == job_id, 'chain belongs to another job')
    b = verified['binding']
    master = root / verified['master_path']
    out_dir = Path(out_dir)
    output = out_dir / f"01-{b['slug']}-square.png"
    receipt_path = out_dir / 'render-receipt.json'
    require(not output.exists() and not receipt_path.exists(), 'render output is written to a fresh path only')
    with Image.open(master) as im:
        native = ImageOps.exif_transpose(im).size  # measured as image_crop_frame crops it: after EXIF orientation
    g = export_media.geometry(native, (SIDE, SIDE))
    export_media.require_full_frame(g, native, 'image')
    canvas = export_media.image_crop_frame(master, g)
    require(canvas.size == (SIDE, SIDE), 'square export must be exactly 1440x1440')
    safe = safe_bounds((SIDE, SIDE), story=False)
    column = [max(safe[0], round(TYPE_REGION[0] * SIDE)), safe[1], safe[2], safe[3]]
    luminance = ImageStat.Stat(canvas.convert('L').crop(tuple(column))).mean[0]
    ink = 'white' if luminance < 128 else 'black'
    fill = (255, 255, 255, 255) if ink == 'white' else (0, 0, 0, 255)
    width = column[2] - column[0]
    brand = brand_logos.paste(canvas, 'Bvlgari', (column[0], column[1], width, round(SIDE * .07)), ink, root, align='left')
    serif_path, serif_pin = _font_pin(root, SERIF)
    sans_path, sans_pin = _font_pin(root, SANS)
    draw = ImageDraw.Draw(canvas)
    y = brand['bounds'][3] + round(SIDE * .05)
    placed = []
    for line in b['lines']:
        serif = line['role'] == 'collection'
        size = SIDE * (.062 if serif else .026)
        font = _font(serif_path if serif else sans_path, size, serif)
        while draw.textlength(line['text'], font=font) > width and size > SIDE * .018:
            size *= .94
            font = _font(serif_path if serif else sans_path, size, serif)
        require(draw.textlength(line['text'], font=font) <= width, 'line does not fit the type column: ' + line['text'])
        draw.text((column[0], y), line['text'], font=font, fill=fill)
        box = list(draw.textbbox((column[0], y), line['text'], font=font))
        require(box[3] <= column[3], 'lines overflow the type column')
        placed.append({**line, 'bounds': box, 'font_size': round(size, 2)})
        y = box[3] + round(SIDE * (.03 if serif else .018))
    text_box = [column[0], brand['bounds'][1], column[2], y]
    key_box = [round(KEY_REGION[0] * SIDE), round(KEY_REGION[1] * SIDE), round(KEY_REGION[2] * SIDE), round(KEY_REGION[3] * SIDE)]
    mark_rel = BELLE_HOUSE[ink]
    with Image.open(root / mark_rel) as m:
        mark = m.convert('RGBA')
    background = canvas.copy()
    layer, slot = fixed_logo_slots.select_photo_logo(background, mark, PROFILE, color='#ffffff' if ink == 'white' else '#000000',
                                                     exclusion_boxes=[text_box, key_box, brand['bounds']])
    canvas.alpha_composite(layer)
    out_dir.mkdir(parents=True, exist_ok=True)
    canvas.convert('RGB').save(output, format='PNG')
    defects = []
    if slot['status'] != 'screen_passed_pending_visual_qa':
        defects.append('belle_house_logo_best_fixed_slot_needs_rework')
    receipt = {'revision': RENDER_REVISION, 'job': job_id, 'binding_sha256': verified['binding_sha256'],
               'chain': dict(chain_descriptor), 'master_sha256': verified['master_sha256'],
               'request': verified['request'], 'inputs': verified['inputs'],
               'native_size': list(native), 'geometry': g,
               'output': {'path': str(output.relative_to(root)), 'size': [SIDE, SIDE]},
               'output_sha256': sha_file(output), 'ink': ink, 'type_column': column,
               'type_column_mean_luminance': round(luminance, 3), 'lines': placed,
               'logos': {'brand': {k: brand[k] for k in ('id', 'brand', 'sha256', 'path', 'variant', 'bounds')},
                         'belle_house': {'path': mark_rel, 'sha256': sha_file(root / mark_rel), 'slot': slot}},
               'fonts': [serif_pin, sans_pin], 'quality_pass_claimed': False, 'known_defects': defects,
               'visual_review_required': True}
    receipt_path.write_bytes(canonical(receipt))
    return {'path': str(receipt_path.relative_to(root)), 'sha256': sha_file(receipt_path)}


def member_record(root, job_id, receipt_descriptor, *, asset_id):
    """Exact first-try manifest member for root enrollment; verify_member accepts only this shape."""
    receipt = json.loads(pin(root, receipt_descriptor, 'render receipt').read_text())
    chain = json.loads(pin(root, receipt['chain'], 'editorial chain').read_text())
    out = pin(root, {'path': receipt['output']['path'], 'sha256': receipt['output_sha256']}, 'editorial output')
    from production_scope import require_editorial
    slug = require_editorial(root, job_id, purpose='editorial enrollment')['binding']['slug']
    return {'job': job_id, 'asset_id': asset_id, 'slot': SLOT, 'role': MEMBER_ROLE, 'export_profile': PROFILE,
            'slug': slug, 'path': receipt['output']['path'], 'sha256': receipt['output_sha256'],
            'bytes': out.stat().st_size,
            'source': {'path': chain['master']['path'], 'sha256': chain['master']['sha256']},
            'quality_pass_claimed': False, 'known_defects': list(receipt['known_defects']),
            'source_editorial': {'revision': REVISION, 'binding_sha256': receipt['binding_sha256'],
                                 'render_receipt': dict(receipt_descriptor), 'editorial_chain': dict(receipt['chain'])}}


def verify_member(root, job_id, member):
    """Exact manifest member re-verification shared by asset, plan, write, authority and recovery."""
    require(isinstance(member, dict), 'editorial member required')
    present = [k for k in FORBIDDEN_MEMBER_KEYS if k in member]
    require(not present, 'editorial member must not carry ' + ', '.join(present))
    require(member.get('role') == MEMBER_ROLE and member.get('export_profile') == PROFILE and member.get('slot') == SLOT,
            'editorial member must be role editorial, profile square, slot editorial:square')
    require(member.get('quality_pass_claimed') is False and isinstance(member.get('known_defects'), list),
            'honest advisory required; no quality pass is claimed')
    marker = member.get('source_editorial')
    require(isinstance(marker, dict) and set(marker) == {'revision', 'binding_sha256', 'render_receipt', 'editorial_chain'}
            and marker['revision'] == REVISION, 'source_editorial provenance required')
    from production_scope import require_editorial
    ed = require_editorial(root, job_id, purpose='editorial delivery')
    require(marker['binding_sha256'] == ed['binding_sha256'], 'live editorial binding changed')
    require(member.get('slug') == ed['binding']['slug'], 'editorial slug differs from the binding')
    receipt = json.loads(pin(root, marker['render_receipt'], 'render receipt').read_text())
    require(receipt.get('revision') == RENDER_REVISION and receipt.get('job') == job_id
            and receipt.get('binding_sha256') == ed['binding_sha256'], 'render receipt job/binding differs')
    require(receipt.get('chain') == marker['editorial_chain'], 'render receipt chain differs')
    recorded = receipt.get('known_defects')
    require(isinstance(recorded, list) and all(d in member['known_defects'] for d in recorded),
            'member must retain every known defect recorded by the render receipt')
    require(receipt.get('output_sha256') == member.get('sha256') and receipt.get('output', {}).get('path') == member.get('path'),
            'render receipt output differs from the member')
    import delivered_bytes
    try:  # local, or a removed delivered copy's verified Drive bytes
        delivered_bytes.verified(root, member['path'], member['sha256'])
    except delivered_bytes.Unavailable as exc:
        raise ValueError('editorial output missing or changed: ' + str(exc)) from exc
    chain = json.loads(pin(root, marker['editorial_chain'], 'editorial chain').read_text())
    require(member.get('source') == {'path': (chain.get('master') or {}).get('path'), 'sha256': receipt.get('master_sha256')},
            'member source is not the bound master')
    verified = verify_chain(marker['editorial_chain'], root=root, expected_master_sha256=receipt['master_sha256'])
    require(receipt.get('request') == verified['request'] and receipt.get('inputs') == verified['inputs'],
            'render receipt request/input pins differ from the verified chain')
    import brand_logos
    logo = receipt['logos']['brand']
    brand_logos.verify_receipt(logo, root)
    pin(root, {'path': logo['path'], 'sha256': logo['sha256']}, 'BVLGARI logo')
    bh = receipt['logos']['belle_house']
    pin(root, {'path': bh['path'], 'sha256': bh['sha256']}, 'Belle House logo')
    for font in receipt['fonts']:
        path = Path(font['path']) if font['path'].startswith('/') else Path(root) / font['path']
        require(path.is_file() and sha_file(path) == font['sha256'], 'font changed: ' + font['path'])
    require(receipt.get('quality_pass_claimed') is False, 'render receipt claims a quality pass')
    return {'job': job_id, 'binding_sha256': ed['binding_sha256'], 'master_sha256': verified['master_sha256'],
            'receipt_sha256': marker['render_receipt']['sha256']}

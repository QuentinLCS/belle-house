"""Row-86 seasonal master, explicit first-try route; additive to desktop_generated_master.

One explicitly authorized regenerated master replaces the seven current generated-master
files in place (same Drive IDs). The bound r4 existing_master descriptor is only the exact
scope-binding fingerprint; its bytes are never read. Under r113 no QA pass is required or
claimed: every member is an unreviewed advisory derivative. The pinned creator receipt,
ordered inputs, prompt, explicit authority, root attempt registry and renderer manifest
deliberately replace the per-file source-use audit for this route.
"""
import io
import json
import os
from pathlib import Path
from PIL import Image, ImageOps
import drive_delivery as dd
import desktop_delivery as desktop
import desktop_seasonal_graphic as seasonal
import desktop_generated_master as gm
from desktop_prepared_delivery import require

REVISION = gm.FIRST_TRY
ENROLLMENT = 'seasonal-master-first-try-enrollment-r1'
MANIFEST = 'seasonal-master-first-try-manifest-r1'
INPUTS = 'seasonal-master-input-manifest-r1'
CREATOR = 'seasonal-master-creator-receipt-r1'
EXPORTS = 'seasonal-master-first-try-exports-r1'
AUTHORITY = 'explicit-additional-generation-r1'
REGISTRY = 'data/state/first-try-generation-attempts.json'
RENDERER = 'scripts/seasonal_first_try_exports.py'
LOGO = 'assets/brand/belle-house-logo-black-transparent.png'
PROFILES = 'config/export-profiles.json'
PROVENANCE = ('master', 'input_manifest', 'prompt', 'creator_receipt', 'additional_authority')
MANIFEST_KEYS = {'revision', 'draft_job', 'request_id', 'scope_binding', 'group_source', 'destination', 'feedback_digest',
                 *PROVENANCE, 'export_manifest', 'renderer', 'current_receipts'}
BOARD='authentic-reference-board-r1'
INPUT_ROLES=('authentic_board','user_sketch','creative_original','guide')
INPUT_KEYS={'authentic_board':{'provenance'},'user_sketch':{'original_attachment'},'creative_original':{'drive_file_id'},'guide':set()}
CREATOR_KEYS = {'revision', 'draft_job', 'request_id', 'role', 'creator', 'generated_at', 'generation_attempts',
                'executed_prompt_sha256', 'input_sha256s', 'output_master_sha256', 'attestation'}
RECEIPT_KEYS = {'transfer_id', 'sha256', 'remote_id', 'body_digest'}
EXPORT_KEYS = {'profile', 'asset_id', 'native', 'mobile', 'layout', 'geometry', 'logo_anchor', 'known_defects',
               'quality_status', 'quality_pass_claimed', 'visual_review_performed'}


def receipt_digest(body):
    """Receipt identity without the repeatable cloud-readback annotation."""
    return dd.digest({k: v for k, v in body.items() if k != 'cloud_readback'})


def pinned(root, record):
    """Renderer descriptor: exact repository bytes, byte count and declared dimensions."""
    require(isinstance(record, dict) and set(record) == {'path', 'sha256', 'bytes', 'dimensions'}, 'Exact export descriptor required')
    if os.path.lexists(Path(root) / record['path']):
        data = seasonal.bytes_at(root, {'path': record['path'], 'sha256': record['sha256']})
    else:  # a delivered native export cleanup removed: its verified exact Drive copy
        import delivered_bytes
        data = delivered_bytes.read_bytes(root, record['path'], record['sha256'])
    require(len(data) == record['bytes'], 'Pinned byte count changed: ' + record['path'])
    return data


def pin_of(d):return {'path':d['path'],'sha256':d['sha256']}
def rgb(data):return Image.open(io.BytesIO(data)).convert('RGB')

def check_board(root,item,depicted):
    """Reference packaging integrity only: native originals tiled unchanged. Not visual QA."""
    p=seasonal.read_pin(root,item['provenance'])
    require(isinstance(p,dict) and {'revision','board','originals'}<=set(p) and p['revision']==BOARD,'Board provenance revision required')
    require(p['board']==pin_of(item),'Board provenance must describe the actual board input')
    board=rgb(seasonal.bytes_at(root,pin_of(item)));rects=[]
    origs=p['originals'];require(isinstance(origs,list) and len(origs)==4,'Board needs exactly four originals')
    jobs = [i['job'] for i in origs]
    require(len(set(jobs)) == 4 and set(jobs) == set(depicted), 'One authentic original per depicted perfume required')
    for o in origs:
        require(isinstance(o,dict) and set(o)=={'job','path','sha256','pixel_rect'},'Exact board original entry required')
        img=rgb(seasonal.bytes_at(root,pin_of(o)));r=o['pixel_rect']
        require(isinstance(r,list) and len(r)==4 and all(type(v) is int for v in r),'Integer pixel rect required')
        x0,y0,x1,y1=r
        require(0<=x0 and 0<=y0 and x1<=board.width and y1<=board.height and (x1-x0,y1-y0)==img.size,'Rect must be native size inside board')
        require(all(x1<=a[0] or a[2]<=x0 or y1<=a[1] or a[3]<=y0 for a in rects),'Board rects overlap')
        require(board.crop(tuple(r)).tobytes()==img.tobytes(),'Board region differs from authentic original')
        rects.append(r)



def first_try_authority(root, draft, request_id, pins, depicted):
    """Shared read-only master provenance for exporter and delivery: one explicit attempt, exact inputs."""
    require(isinstance(request_id, str) and request_id.strip() and isinstance(pins, dict)
            and all(isinstance(pins.get(k), dict) for k in PROVENANCE), 'Seasonal first-try provenance pins required')
    master = seasonal.bytes_at(root, pins['master'])
    m = seasonal.read_pin(root, pins['input_manifest'])
    inputs = m.get('inputs') if isinstance(m, dict) else None
    require(isinstance(m, dict) and set(m) == {'revision', 'draft_job', 'request_id', 'inputs'} and m['revision'] == INPUTS
            and m['draft_job'] == draft and m['request_id'] == request_id and isinstance(inputs, list)
            and [i.get('role') if isinstance(i, dict) else None for i in inputs] == list(INPUT_ROLES)
            and all(set(i) == {'role', 'path', 'sha256'} | INPUT_KEYS[i['role']] for i in inputs),
            'Exactly four ordered inputs required')
    for i in inputs: seasonal.bytes_at(root, {'path': i['path'], 'sha256': i['sha256']})
    check_board(root, inputs[0], depicted)
    sketch, creative = inputs[1], inputs[2]; attachment = sketch['original_attachment']
    require(isinstance(attachment, dict) and set(attachment) == {'path', 'sha256'} and isinstance(attachment['path'], str)
            and attachment['path'].startswith('/') and attachment['sha256'] == sketch['sha256'] and sketch['path'].startswith('outputs/'),
            'User sketch must be the verbatim repository copy of the pinned attachment')
    require(isinstance(creative['drive_file_id'], str) and creative['drive_file_id'].strip(), 'Drive creative original identity required')
    prompt = seasonal.bytes_at(root, pins['prompt']).decode('utf-8')
    require(0 < len(prompt.split()) <= 150, 'Executed prompt must be 1-150 words')
    r = seasonal.read_pin(root, pins['creator_receipt'])
    require(isinstance(r, dict) and set(r) == CREATOR_KEYS and r['revision'] == CREATOR and r['draft_job'] == draft
            and r['request_id'] == request_id and r['role'] == gm.ROLE and r['generation_attempts'] == 1
            and r['executed_prompt_sha256'] == pins['prompt']['sha256'] and r['input_sha256s'] == [i['sha256'] for i in inputs]
            and r['output_master_sha256'] == pins['master']['sha256']
            and all(isinstance(r[k], str) and r[k].strip() for k in ('creator', 'generated_at', 'attestation')),
            'Creator receipt does not attest this prompt, ordered inputs and master')
    a = seasonal.read_pin(root, pins['additional_authority'])
    require(isinstance(a, dict) and a.get('revision') == AUTHORITY and a.get('job') == draft and a.get('role') == gm.ROLE
            and a.get('explicit_user_request') is True and a.get('additional_attempts') == 1 and a.get('request_id') == request_id
            and str(a.get('authorization_basis', '')).strip(), 'Exact one-request explicit user authority required')
    path = root / REGISTRY
    registry = json.loads(path.read_text()) if path.is_file() else {}
    require(registry.get('revision') == 'first-try-generation-attempts-r1' and isinstance(registry.get('attempts'), list),
            'Retained attempt registry required')
    rows = [x for x in registry['attempts'] if isinstance(x, dict) and x.get('job') == draft and x.get('role') == gm.ROLE]
    ids = [x.get('request_id') for x in rows]; hits = [x for x in rows if x.get('request_id') == request_id]
    require(all(ids) and len(ids) == len(set(ids)) and len(hits) == 1 and hits[0].get('status') == 'completed'
            and hits[0].get('additional_generation_authorization') == pins['additional_authority']
            and hits[0].get('master_sha256') == pins['master']['sha256']
            and not any(x.get('additional_generation_authorization') == pins['additional_authority'] for x in rows if x is not hits[0]),
            'Root attempt registry must record exactly this completed request')
    return {'master': master, 'inputs': inputs, 'receipt': r}


def exports(root, recipe, master, *, upfront=False):
    """The renderer's own manifest: exact pins, seven profiles, recomputed genuine centered crops."""
    from first_try_image_exports import crop_geometry
    em = seasonal.read_pin(root, recipe['export_manifest'])
    require(isinstance(em, dict) and em.get('revision') == EXPORTS and em.get('status') == 'complete_technical_advisory'
            and em.get('draft_job') == recipe['draft_job'] and em.get('request_id') == recipe['request_id']
            and all(em.get(k) == recipe[k] for k in PROVENANCE) and em.get('renderer') == recipe['renderer']
            and (recipe['renderer'] or {}).get('path') == RENDERER and (em.get('logo') or {}).get('path') == LOGO
            and (em.get('profile_config') or {}).get('path') == PROFILES and em.get('logo_color') in ('#000000', '#FFFFFF')
            and em.get('quality_pass_claimed') is False and em.get('visual_review_performed') is False
            and em.get('new_model_calls') == 0, 'Export manifest does not belong to this master route')
    for record in (em['renderer'], em['logo'], em['profile_config']): seasonal.bytes_at(root, record)
    sizes = json.loads(seasonal.bytes_at(root, em['profile_config']))['profiles']
    with Image.open(io.BytesIO(master)) as im: size = ImageOps.exif_transpose(im).size
    rows = em.get('exports')
    require(isinstance(rows, list) and [e.get('profile') if isinstance(e, dict) else None for e in rows] == list(gm.FORMATS),
            'Exactly the seven master formats required')
    assets = []
    for e in rows:
        p = e['profile']; w, h = sizes[p]['size']; mobile_size = [360, round(360 * h / w)]
        require(set(e) == EXPORT_KEYS and isinstance(e['asset_id'], str) and e['asset_id'].strip()
                and e['quality_status'] == 'unreviewed' and e['quality_pass_claimed'] is False and e['visual_review_performed'] is False
                and isinstance(e['known_defects'], list) and e['known_defects'] and all(isinstance(x, str) and x.strip() for x in e['known_defects'])
                and isinstance(e['native'], dict) and isinstance(e['mobile'], dict)
                and e['native'].get('dimensions') == [w, h] and e['mobile'].get('dimensions') == mobile_size
                and str(e['native'].get('path')).startswith('outputs/') and str(e['native'].get('path')).endswith('.png')
                and e['geometry'] == crop_geometry(size, [w, h]), 'Export is not the genuine centered crop of this master: ' + p)
        native, mobile = pinned(root, e['native']), pinned(root, e['mobile']); seasonal.bytes_at(root, e['layout'])
        with Image.open(io.BytesIO(native)) as a, Image.open(io.BytesIO(mobile)) as b:
            require(a.size == (w, h) and list(b.size) == mobile_size, 'Native/mobile dimensions differ: ' + p)
            if upfront: a.load(); b.load()
        assets.append({'asset_id': e['asset_id'], 'role': gm.ROLE, 'export_profile': p, 'path': e['native']['path'],
                       'file': {'sha256': e['native']['sha256'], 'width': w, 'height': h}, 'known_defects': list(e['known_defects'])})
    require(len({a['asset_id'] for a in assets}) == len(gm.FORMATS), 'Export identities must be distinct')
    return assets


def current(c, draft, asset, pin, request):
    """Pinned cloud-verified receipt, or this request's own exact in-place successor of it."""
    from desktop_name_migration import effective_receipt
    profile = asset['export_profile']; slot = gm.SLOT + profile
    require(isinstance(pin, dict) and set(pin) == RECEIPT_KEYS, 'Exact current receipt pin required: ' + profile)
    row = c.execute('SELECT * FROM desktop_transfers WHERE id=?', (pin['transfer_id'],)).fetchone()
    body = json.loads(row['body']) if row else {}
    require(row and row['status'] == 'cloud_verified' and row['job'] == draft and row['slot'] == slot
            and row['sha256'] == pin['sha256'] and receipt_digest(body) == pin['body_digest'], 'Pinned current receipt changed: ' + profile)
    body = effective_receipt(c, row['id'], body)
    require(body.get('remote_id') == pin['remote_id'] and body.get('parent_id') == gm.OLD_PARENT
            and body.get('destination_name') == gm.filename(profile) and (profile != 'square' or pin['remote_id'] == gm.OLD_REMOTE),
            'Pinned current receipt route changed: ' + profile)
    owner = c.execute('SELECT transfer_id FROM desktop_slots WHERE job=? AND slot=?', (draft, slot)).fetchone()
    require(owner, 'Current generated-master slots missing or foreign: ' + profile)
    if owner[0] == pin['transfer_id']: return
    # Partial publish: a replaced slot is valid only when this exact request wrote it over the pin.
    nxt = c.execute('SELECT * FROM desktop_transfers WHERE id=?', (owner[0],)).fetchone()
    b = json.loads(nxt['body']) if nxt else {}
    require(nxt and nxt['status'] in ('handed_to_drive', 'cloud_verified') and nxt['job'] == draft and nxt['slot'] == slot
            and nxt['sha256'] == asset['file']['sha256'] and b.get('generated_master') == request
            and b.get('generated_master_current') == pin['transfer_id'] and b.get('generated_master_predecessor') is None
            and b.get('asset_id') == asset['asset_id'] and b.get('remote_id') == pin['remote_id'],
            'Foreign successor owns generated-master slot: ' + profile)


def build(store, request, *, live=False, upfront=False):
    require(isinstance(request, dict) and set(request) == {'revision', 'manifest', 'config_sha256'} and request['revision'] == REVISION,
            'Exact seasonal first-try request required')
    queue, cfg = store.inputs(); p = cfg.get('desktop_delivery', {}).get('seasonal_master_first_try')
    require(isinstance(p, dict) and set(p) == {'revision', 'enabled', 'basis', 'manifest'} and p['revision'] == ENROLLMENT
            and p['enabled'] is True and isinstance(p['basis'], str) and p['basis'].strip() and p['manifest'] == request['manifest'],
            'Seasonal first-try enrollment absent or changed')
    root = store.root; recipe = seasonal.read_pin(root, request['manifest'])
    require(isinstance(recipe, dict) and set(recipe) == MANIFEST_KEYS and recipe['revision'] == MANIFEST, 'Invalid seasonal first-try manifest')
    group = seasonal.group_for(queue, recipe['group_source']); s = group['source_job']
    chain = seasonal.parent_chain(root, cfg, group)
    binding = ((cfg.get('production_scope') or {}).get('exceptions') or {}).get(gm.PARENT); draft = recipe['draft_job']
    require(isinstance(binding, dict) and binding == recipe['scope_binding'] and binding.get('draft_job') == draft
            and isinstance(draft, str) and draft.startswith(gm.PARENT + '##') and draft != seasonal.JOB, 'Root exception binding changed')
    authority = first_try_authority(root, draft, recipe['request_id'], recipe, binding.get('depicted_job_ids') or [])
    # The bound r4 existing_master is an exact scope fingerprint only: compared, never read.
    fingerprint = binding.get('existing_master')
    require(isinstance(fingerprint, dict) and fingerprint.get('sha256') != recipe['master']['sha256'],
            'New master must differ from the bound r4 fingerprint')
    from production_scope import effective_production
    scope = effective_production(queue, cfg)
    drafts = [d for d in scope['exception_drafts'] if d.get('id') == draft]
    require(len(drafts) == 1, 'Effective production does not release this single-master draft')
    d = drafts[0]
    require(d.get('kind') == 'single_master_draft' and d.get('parent_job_id') == gm.PARENT and d.get('source_row') == s['source_row'] == 86
            and d.get('brief_revision') == s['brief_revision'] and d.get('date') == s['date'] and d.get('slot') == s['slot']
            and d.get('depicted_job_ids') == binding.get('depicted_job_ids') and set(d['depicted_job_ids']) == set(group['child_job_ids'])
            and d.get('route') == binding.get('route') and d.get('existing_master') == fingerprint
            and d.get('status') == 'master_exists_format_exports_only', 'Effective single-master draft changed')
    held = [h for h in scope['held'] if h.get('group') == gm.PARENT or h.get('job') == draft]
    require(all(h.get('reason') == 'exception_member_single_master_only' for h in held)
            and {h['job'] for h in held} == set(group['child_job_ids']), 'Exception slot hold state changed')
    routes = json.loads((root / 'data/state/folder-routes.json').read_text())['routes']
    require(draft not in routes and draft not in cfg['desktop_delivery'].get('verified_chains', {})
            and draft not in cfg.get('product_selections', {}), 'Draft namespace collides')
    dest = recipe['destination']
    require(isinstance(dest, dict) and set(dest) == {'chain', 'route'} and len(dest['chain']) == 5 and dest['chain'][:4] == chain
            and dest['chain'][4]['name'] == seasonal.LEAF and dest['chain'][4]['id'] == gm.OLD_PARENT
            and dest['route'].get('level') == 'scheduled_editorial' and dest['route'].get('id') == gm.OLD_PARENT
            and dest['route'].get('parent_id') == chain[3]['id'] and dest['route'].get('source_revision') == s['brief_revision']
            and dest['route'].get('verified_at') and dest['route'].get('verification_basis'), 'Exact authenticated row-86 leaf required')
    assets = exports(root, recipe, authority['master'], upfront=upfront)
    gm.feedback(store, recipe, [gm.PARENT, seasonal.JOB, draft] + group['child_job_ids'])
    if live: seasonal.live_source(root, cfg, group)
    signature = dd.digest([REVISION, request['manifest'], dest, p['basis']])
    job = {'id': draft, 'kind': 'single_master_draft', 'date': s['date'], 'slot': s['slot'], 'product': 'Four Seasons',
           'source_row': 86, 'source': s['source'], 'brief_revision': s['brief_revision'], 'route': dest['route'],
           'review_signature': signature, 'review_context': dd.digest([recipe['master'], request['manifest']])}
    receipts = recipe['current_receipts']
    require(isinstance(receipts, dict) and set(receipts) == set(gm.FORMATS), 'All seven current receipts must be pinned')
    with store.connect() as c:
        for table in ('drive_scopes', 'drive_deliveries', 'desktop_slots'):
            require(not c.execute(f'SELECT 1 FROM {table} WHERE job=?', (gm.PARENT,)).fetchone(), 'Normal parent has foreign delivery ownership')
        require(not c.execute('SELECT 1 FROM drive_deliveries WHERE job=?', (draft,)).fetchone()
                and {r['slot'] for r in c.execute('SELECT slot FROM desktop_slots WHERE job=?', (draft,))} == {gm.SLOT + f for f in gm.FORMATS},
                'Current generated-master slots missing or foreign')
        for a in assets: current(c, draft, a, receipts[a['export_profile']], request)
    # Last: root writes the exact-signature timing grant into config before sealing this hash.
    require(request['config_sha256'] == desktop.sha(root / 'config/workflow.json'), 'Seasonal first-try config changed')
    report = {'qa_status': 'unreviewed', 'quality_pass_claimed': False,
              'advisory_findings': [{'profile': a['export_profile'], 'asset_id': a['asset_id'], 'known_defects': a['known_defects']} for a in assets]}
    return {'request': request, 'job': job, 'assets': assets, 'cfg': cfg, 'basis': p['basis'], 'report': report,
            'recipe': {'destination': dest, 'group_source': group, 'predecessor': None}}

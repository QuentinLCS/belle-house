"""Root-bound row-86 single generated master: exact seven-format desktop delivery.

The rejected four-photo collage (desktop_seasonal_graphic) stays history with its
recipe and receipts unchanged; only its source group, parent chain, leaf, live
source and timing checks are reused. Its square file is replaced in place (same
Drive ID); the six other formats are new files in the same authenticated leaf.
"""
import copy
import io
import json
import os
from datetime import datetime
from pathlib import Path
from PIL import Image
import drive_delivery as dd
import delivered_bytes
import desktop_delivery as desktop
import desktop_seasonal_graphic as seasonal
from desktop_prepared_delivery import require, require_lock, global_preflight

REVISION = 'generated-master-format-exports-r1'
FIRST_TRY = 'seasonal-master-first-try-request-r1'  # explicit first-try master route: desktop_seasonal_master_first_try
QA_REVISION = 'independent-upfront-generated-master-qa-r1'
QA_CHECKS = ('native_visual_inspection', 'mobile_visual_inspection', 'all_depicted_perfumes_complete')
PARENT = seasonal.PARENT
FORMATS = ('square', 'feed', 'feed-4x5', 'story', 'landscape', 'collage-left', 'collage-wide')
ROLE = 'generated-master'
SLOT = ROLE + ':'
SOURCE = 'root_generated_master_exports'
OLD_SLOT = 'seasonal:square'
OLD_REMOTE = '1_ipgVUTkQiA3FH8rLeNLkhfOi-HBCN4t'
OLD_PARENT = '1xOyKds7YdCRvYobIgun7m9p1ND19FMtK'
RECIPE_KEYS = {'revision', 'scope_binding', 'group_source', 'master', 'creator_evidence', 'input_manifest',
               'renderer', 'exports', 'independent_qa', 'destination', 'predecessor', 'feedback_digest'}
PRED_KEYS = {'transfer_id', 'job', 'slot', 'sha256', 'remote_id', 'parent_id', 'destination_name',
             'historical_body_digest', 'effective_receipt_digest'}
PLAN_FIELDS = ('job', 'asset_id', 'slot', 'sha256', 'signature', 'context', 'source', 'destination',
               'destination_name', 'rename_from', 'parent_id', 'remote_id', 'previous', 'bytes',
               'generated_master_current', 'generated_master_predecessor')
MARKERS = ('prepared_delivery', 'retained_final_replacement', 'retained_aborted_successor',
           'historical_logo_correction', 'transfer_successor', 'seasonal_graphic')
_ACTIVE = None


def filename(profile):
    return '01-four-seasons - ' + desktop.format_label(profile) + '.png'


def own_digest(assets):
    return dd.digest([{'id': a['asset_id'], 'sha256': a['file']['sha256']} for a in assets])


def projection(store, ids):
    out = {}
    with store.connect() as c:
        for table in seasonal.TABLES:
            where = ''
            if table in ('decisions', 'events'):
                where = ' WHERE job IN (' + ','.join('?' for _ in ids) + ') OR job IS NULL OR job=""'
            rows = c.execute('SELECT * FROM ' + table + where, ids if where else []).fetchall()
            out[table] = sorted([dict(r) for r in rows], key=lambda r: json.dumps(r, sort_keys=True))
    return dd.digest(out)


def feedback(store, recipe, ids):
    require(projection(store, ids) == recipe['feedback_digest'], 'Generated-master approval or feedback changed')
    with store.connect() as c:
        placeholders = ','.join('?' for _ in ids)
        require(not c.execute(f'SELECT 1 FROM events WHERE handled IS NULL AND (job IN ({placeholders}) OR job IS NULL OR job="")', ids).fetchone(),
                'Generated-master feedback pending')
        for jid in ids:
            d = store.decision(c, jid)
            require(not d.get('draft_comments') and not any((r or {}).get('choice') in ('reject', 'clear') or (r or {}).get('comments')
                                                             for r in d.get('draft_reviews', {}).values()), 'Generated-master feedback veto')


def predecessor_pin(pred):
    require(isinstance(pred, dict) and set(pred) == PRED_KEYS and pred['job'] == seasonal.JOB and pred['slot'] == OLD_SLOT
            and pred['remote_id'] == OLD_REMOTE and pred['parent_id'] == OLD_PARENT
            and pred['destination_name'] == seasonal.FILENAME, 'Exact old square predecessor pin required')


def predecessor(c, pred):
    """Current old square owner, proven against its pinned cloud-verified receipt."""
    from desktop_name_migration import effective_receipt, require_current_identity_owner
    predecessor_pin(pred)
    owner = c.execute('SELECT transfer_id FROM desktop_slots WHERE job=? AND slot=?', (pred['job'], pred['slot'])).fetchone()
    require(owner and owner[0] == pred['transfer_id'], 'Old square slot owner changed')
    row = c.execute('SELECT * FROM desktop_transfers WHERE id=?', (pred['transfer_id'],)).fetchone()
    require(row and row['status'] == 'cloud_verified' and row['job'] == pred['job'] and row['slot'] == pred['slot']
            and row['sha256'] == pred['sha256'], 'Old square receipt must stay cloud verified')
    old = json.loads(row['body'])
    require(dd.digest(old) == pred['historical_body_digest'], 'Old square receipt changed')
    effective = effective_receipt(c, row['id'], old)
    require(dd.digest(effective) == pred['effective_receipt_digest']
            and all(effective.get(k) == pred[k] for k in ('job', 'slot', 'sha256', 'remote_id', 'parent_id', 'destination_name')),
            'Old square effective receipt changed')
    require_current_identity_owner(c, row['id'], pred['remote_id'])
    return effective


def build(store, request, *, live=False, upfront=False):
    if isinstance(request, dict) and request.get('revision') == FIRST_TRY:
        import desktop_seasonal_master_first_try as first_try
        return first_try.build(store, request, live=live, upfront=upfront)
    require(isinstance(request, dict) and set(request) == {'recipe', 'signature', 'config_sha256'}, 'Exact generated-master request required')
    queue, cfg = store.inputs(); p = cfg.get('desktop_delivery', {}).get('generated_master_exports')
    require(isinstance(p, dict) and set(p) == {'revision', 'enabled', 'basis', 'recipes'} and p['revision'] == REVISION
            and p['enabled'] is True and isinstance(p['basis'], str) and p['basis'].strip()
            and isinstance(p['recipes'], dict) and set(p['recipes']) == {PARENT}
            and p['recipes'][PARENT] == request['recipe'], 'Generated-master enrollment absent or changed')
    require(request['config_sha256'] == desktop.sha(store.root / 'config/workflow.json'), 'Generated-master config changed')
    root = store.root; recipe = seasonal.read_pin(root, request['recipe'])
    require(isinstance(recipe, dict) and set(recipe) == RECIPE_KEYS and recipe['revision'] == REVISION, 'Invalid generated-master recipe')
    predecessor_pin(recipe['predecessor'])
    group = seasonal.group_for(queue, recipe['group_source']); s = group['source_job']
    chain = seasonal.parent_chain(root, cfg, group)
    # The exact root-applied exception binding and its released draft; never the old collage.
    binding = ((cfg.get('production_scope') or {}).get('exceptions') or {}).get(PARENT)
    require(isinstance(binding, dict) and binding == recipe['scope_binding']
            and binding.get('existing_master') == recipe['master'], 'Root exception binding changed')
    draft = binding.get('draft_job')
    require(isinstance(draft, str) and draft.startswith(PARENT + '##') and draft != seasonal.JOB, 'Exception draft identity invalid')
    from production_scope import effective_production
    scope = effective_production(queue, cfg)
    drafts = [d for d in scope['exception_drafts'] if d.get('id') == draft]
    require(len(drafts) == 1, 'Effective production does not release this single-master draft')
    d = drafts[0]
    require(d.get('kind') == 'single_master_draft' and d.get('parent_job_id') == PARENT and d.get('source_row') == s['source_row'] == 86
            and d.get('brief_revision') == s['brief_revision'] and d.get('date') == s['date'] and d.get('slot') == s['slot']
            and d.get('depicted_job_ids') == binding.get('depicted_job_ids') and set(d['depicted_job_ids']) == set(group['child_job_ids'])
            and d.get('route') == binding.get('route') and d.get('existing_master') == recipe['master']
            and d.get('status') == 'master_exists_format_exports_only', 'Effective single-master draft changed')
    held = [h for h in scope['held'] if h.get('group') == PARENT or h.get('job') == draft]
    require(all(h.get('reason') == 'exception_member_single_master_only' for h in held)
            and {h['job'] for h in held} == set(group['child_job_ids']), 'Exception slot hold state changed')
    routes = json.loads((root / 'data/state/folder-routes.json').read_text())['routes']
    require(draft not in routes and draft not in cfg['desktop_delivery'].get('verified_chains', {})
            and draft not in cfg.get('product_selections', {}), 'Draft namespace collides')
    dest = recipe['destination']
    require(isinstance(dest, dict) and set(dest) == {'chain', 'route'} and len(dest['chain']) == 5 and dest['chain'][:4] == chain
            and dest['chain'][4]['name'] == seasonal.LEAF and dest['chain'][4]['id'] == OLD_PARENT
            and dest['route'].get('level') == 'scheduled_editorial' and dest['route'].get('id') == OLD_PARENT
            and dest['route'].get('parent_id') == chain[3]['id'] and dest['route'].get('source_revision') == s['brief_revision']
            and dest['route'].get('verified_at') and dest['route'].get('verification_basis'), 'Exact authenticated row-86 leaf required')
    # Pinned bytes only: master, creator/direct-reference evidence, renderer code and inputs.
    seasonal.bytes_at(root, recipe['master'])
    evidence, renderer = recipe['creator_evidence'], recipe['renderer']
    require(isinstance(evidence, list) and evidence and isinstance(renderer, dict)
            and set(renderer) == {'code', 'export_profiles', 'inputs'} and isinstance(renderer['code'], list) and renderer['code']
            and isinstance(renderer['inputs'], list) and recipe['master'] in renderer['inputs'], 'Generated-master provenance pins required')
    for record in evidence + [recipe['input_manifest']] + renderer['code'] + renderer['inputs']:
        seasonal.bytes_at(root, record)
    sizes = json.loads(seasonal.bytes_at(root, renderer['export_profiles']))['profiles']
    require(renderer['export_profiles']['path'] == 'config/export-profiles.json', 'Export profile pin must be the live config')
    exports = recipe['exports']
    require(isinstance(exports, list) and [e.get('profile') for e in exports] == list(FORMATS), 'Exactly the seven master formats required')
    from file_cache import read_json
    audits_path = root / 'data/state/source-use-audits.json'
    audits = read_json(audits_path) if audits_path.is_file() else {}
    assets = []
    for e in exports:
        require(set(e) == {'profile', 'asset_id', 'native', 'mobile', 'source_use_audit_digest'}
                and isinstance(e['asset_id'], str) and e['asset_id'].strip(), 'Invalid export record')
        native = (seasonal.bytes_at(root, e['native']) if os.path.lexists(Path(root) / e['native']['path'])
                  else delivered_bytes.read_bytes(root, e['native']['path'], e['native']['sha256']))  # removed: Drive copy
        mobile = seasonal.bytes_at(root, e['mobile'])
        require(e['native']['path'].startswith('outputs/') and e['native']['path'].endswith('.png'), 'Exports must be finished PNG outputs')
        w, h = sizes[e['profile']]['size']
        if upfront:
            with Image.open(io.BytesIO(native)) as a, Image.open(io.BytesIO(mobile)) as b:
                require(a.size == (w, h) and b.size[0] == 360 and abs(b.size[1] * w - 360 * h) <= w and max(b.size) < max(w, h),
                        'Native/mobile dimensions differ: ' + e['profile'])
        asset = {'asset_id': e['asset_id'], 'role': ROLE, 'export_profile': e['profile'], 'path': e['native']['path'],
                 'file': {'sha256': e['native']['sha256'], 'width': w, 'height': h}}
        require(dd.source_cleared(store, asset) and dd.digest(audits.get(e['native']['sha256'])) == e['source_use_audit_digest'],
                'Source-use audit not cleared or changed: ' + e['profile'])
        assets.append(asset)
    require(len({a['asset_id'] for a in assets}) == len(FORMATS), 'Export identities must be distinct')
    report = seasonal.read_pin(root, recipe['independent_qa'])
    expected = [{k: e[k] for k in ('profile', 'native', 'mobile')} for e in exports]
    require(isinstance(report, dict) and report.get('revision') == QA_REVISION and report.get('master') == recipe['master']
            and report.get('artifacts') == expected and report.get('critical_findings') == []
            and isinstance(report.get('advisory_findings'), list)
            and (report.get('verdict') == 'approved' or (report.get('verdict') == 'usable_advisory' and report['advisory_findings']))
            and all((report.get('checks') or {}).get(k) is True for k in QA_CHECKS)
            and isinstance(report.get('reviewer'), str) and report['reviewer'].strip()
            and isinstance(report.get('creator'), str) and report['creator'].strip() and report['reviewer'] != report['creator']
            and isinstance(report.get('checked_at'), str) and datetime.fromisoformat(report['checked_at']),
            'Independent upfront native/mobile QA of the exact exports required')
    ids = [PARENT, seasonal.JOB, draft] + group['child_job_ids']
    feedback(store, recipe, ids)
    if live: seasonal.live_source(root, cfg, group)
    signature = dd.digest([REVISION, request['recipe'], dest, p['basis']])
    require(request['signature'] == signature, 'Generated-master signature changed')
    job = {'id': draft, 'kind': 'single_master_draft', 'date': s['date'], 'slot': s['slot'], 'product': 'Four Seasons',
           'source_row': 86, 'source': s['source'], 'brief_revision': s['brief_revision'], 'route': dest['route'],
           'review_signature': signature, 'review_context': dd.digest([recipe['master'], recipe['independent_qa']])}
    with store.connect() as c:
        for table in ('drive_scopes', 'drive_deliveries', 'desktop_slots'):
            require(not c.execute(f'SELECT 1 FROM {table} WHERE job=?', (PARENT,)).fetchone(), 'Normal parent has foreign delivery ownership')
        require(not c.execute('SELECT 1 FROM drive_deliveries WHERE job=?', (draft,)).fetchone()
                and all(r['slot'] in {SLOT + f for f in FORMATS} for r in c.execute('SELECT slot FROM desktop_slots WHERE job=?', (draft,))),
                'Draft has foreign delivery ownership')
    return {'request': request, 'job': job, 'assets': assets, 'recipe': recipe, 'cfg': cfg, 'basis': p['basis'], 'report': report}


def timing(job, cfg):
    seasonal.timing(job, cfg)
    require(not any(isinstance(g, dict) and g.get('scope') == 'all_revisions' and job['id'] in g.get('jobs', [])
                    for g in cfg['desktop_delivery'].get('immediate_exceptions', [])), 'Exact-signature timing grant only')


def check_authority(store, body=None):
    require(_ACTIVE is not None, 'Generated-master authority inactive')
    ctx = build(store, _ACTIVE['request'], live=True); job, cfg = ctx['job'], ctx['cfg']
    require(desktop.uploads_enabled(cfg), 'Uploads disabled'); timing(job, cfg)
    dest = seasonal.destination(store, job, ctx['recipe'], cfg)
    with store.connect() as c:
        scope = c.execute('SELECT * FROM drive_scopes WHERE job=?', (job['id'],)).fetchone()
        require(scope and scope['source'] == SOURCE and scope['signature'] == job['review_signature']
                and scope['files_digest'] == own_digest(ctx['assets']) and scope['basis'] == ctx['basis'], 'Exact generated-master scope absent or changed')
        if body is not None:
            owner = c.execute('SELECT transfer_id FROM desktop_slots WHERE job=? AND slot=?', (job['id'], body.get('slot'))).fetchone()
            require((owner[0] if owner else None) == body.get('generated_master_current'), 'Generated-master slot owner changed')
            if body.get('generated_master_predecessor') is not None:
                predecessor(c, body['generated_master_predecessor'])
    if body is not None:
        plan = _ACTIVE['plans'].get(body.get('slot'))
        asset = [a for a in ctx['assets'] if SLOT + a['export_profile'] == body.get('slot')]
        require(plan and len(asset) == 1 and all(body.get(k) == plan.get(k) for k in PLAN_FIELDS), 'Generated-master plan bytes or preimage changed')
        profile = asset[0]['export_profile']
        pred = body.get('generated_master_predecessor')
        require(body.get('generated_master') == _ACTIVE['request'] and body['job'] == job['id']
                and body['signature'] == job['review_signature'] and body['asset_id'] == asset[0]['asset_id']
                and body['sha256'] == asset[0]['file']['sha256'] and body['destination_name'] == filename(profile)
                and Path(body['destination']) == dest / filename(profile) and body['parent_id'] == job['route']['id']
                and not body.get('rename_from') and (pred is None or (profile == 'square' and pred == ctx['recipe']['predecessor'])),
                'Generated-master planned authority changed')
        if _ACTIVE['request'].get('revision') == FIRST_TRY:
            require(body.get('quality_pass_claimed') is False and body.get('qa_status') == 'unreviewed'
                    and body.get('known_defects') == asset[0]['known_defects'], 'First-try advisory record changed')
    return ctx, dest


def guard_write(store, body):
    job = str(body.get('job', ''))
    marked = (body.get('generated_master') is not None or str(body.get('slot', '')).startswith(SLOT)
              or body.get('generated_master_predecessor') is not None or (job.startswith(PARENT + '##') and job != seasonal.JOB))
    if not marked: return
    require(body.get('generated_master') and not any(body.get(k) for k in MARKERS), 'Mixed generated-master transfer protocols forbidden')
    check_authority(store, body)


def authorize_write(store, body): guard_write(store, body)


def recheck_before_write(store, body):
    guard_write(store, body)
    target = Path(body['destination'])
    require(not target.parent.is_symlink() and desktop.drive_id(target.parent) == body['parent_id'], 'Generated-master leaf identity changed')
    if body['previous']:
        require(not target.is_symlink() and target.is_file() and desktop.drive_id(target) == body['remote_id']
                and desktop.sha(target) == body['previous']['sha256'], 'Generated-master target changed immediately before write')
    else:
        require(not target.exists() and not target.is_symlink(), 'Unknown file appeared at generated-master destination')


def reserve(store, body, c):
    """Reservation boundary: live authority plus the pinned cross-job predecessor on this connection."""
    guard_write(store, body)
    if body.get('generated_master_predecessor') is not None:
        predecessor(c, body['generated_master_predecessor'])


def plan_one(store, c, ctx, asset, dest):
    from desktop_name_migration import effective_receipt, require_current_identity_owner
    from weekly_drive_retention import deny_path
    from campaign_file_holds import require_allowed
    from obsolete_schedule_archive import deny_archived_target
    from historical_logo_corrections import deny_superseded
    job, cfg, profile = ctx['job'], ctx['cfg'], asset['export_profile']
    slot, name, sha = SLOT + profile, filename(profile), asset['file']['sha256']; path = dest / name
    deny_path(cfg, path); require_allowed(store.root, cfg, job['id'], sha); deny_archived_target(store.root, path)
    source = (store.root / asset['path']).resolve()
    kept = None if os.path.lexists(source) else delivered_bytes.record(store.root, source)  # removed after delivery
    require(source.is_relative_to((store.root / 'outputs').resolve()) and source.suffix == '.png'
            and (((kept.get('member') or {}).get('sha256') == sha) if kept else desktop.sha(source) == sha),
            'Generated-master export changed or left outputs')
    row = c.execute('SELECT t.* FROM desktop_slots s JOIN desktop_transfers t ON t.id=s.transfer_id WHERE s.job=? AND s.slot=?', (job['id'], slot)).fetchone()
    old_owner = c.execute('SELECT 1 FROM desktop_slots WHERE job=? AND slot=?', (seasonal.JOB, OLD_SLOT)).fetchone()
    pred = None
    if row:
        require(row['status'] in ('handed_to_drive', 'cloud_verified') and not (profile == 'square' and old_owner),
                'Generated-master slot needs reconciliation')
        previous, owner = effective_receipt(c, row['id'], json.loads(row['body'])), row['id']
        require(previous.get('job') == job['id'] and previous.get('slot') == slot and previous.get('destination_name') == name
                and previous.get('parent_id') == job['route']['id'] and Path(previous.get('destination', '')) == path
                and previous.get('remote_id') and (profile != 'square' or previous['remote_id'] == OLD_REMOTE),
                'Generated-master receipt route changed')
    elif profile == 'square':
        # Cross-job supersession of the old collage square: same file, same Drive ID.
        pred = copy.deepcopy(ctx['recipe']['predecessor']); previous, owner = predecessor(c, pred), pred['transfer_id']
        require(Path(previous['destination']) == path and previous['sha256'] != sha, 'Old square route differs or already holds these bytes')
    else:
        require(not path.exists() and not path.is_symlink(), 'Unrecorded destination file exists; reconcile instead of duplicating')
        previous = owner = None
    if previous:
        require(not path.is_symlink() and path.is_file() and desktop.drive_id(path) == previous['remote_id']
                and desktop.sha(path) == previous['sha256'], 'Delivered file identity or bytes changed outside this workflow')
        require_current_identity_owner(c, owner, previous['remote_id'])
        if previous['sha256'] == sha: return None
    require(kept is None, 'Generated-master export was removed locally; restore it (cleanup_restore.py) before a new write')
    deny_superseded(c, previous['remote_id'] if previous else None, sha)
    body = {'job': job['id'], 'asset_id': asset['asset_id'], 'slot': slot, 'sha256': sha, 'signature': job['review_signature'],
            'context': job['review_context'], 'source': str(source), 'destination': str(path), 'destination_name': name,
            'rename_from': None, 'parent_id': job['route']['id'], 'remote_id': previous['remote_id'] if previous else None,
            'previous': previous, 'bytes': source.stat().st_size, 'generated_master_current': row['id'] if row else None,
            'generated_master_predecessor': pred, 'generated_master': copy.deepcopy(ctx['request'])}
    if ctx['request'].get('revision') == FIRST_TRY:
        body.update(quality_pass_claimed=False, qa_status='unreviewed', known_defects=copy.deepcopy(asset['known_defects']))
    return body


def record_handoff(c, body, token):
    """Only at a successful handoff: the new job owns the slot; old receipts stay unchanged."""
    current = c.execute('SELECT transfer_id FROM desktop_slots WHERE job=? AND slot=?', (body['job'], body['slot'])).fetchone()
    require((current[0] if current else None) == body.get('generated_master_current'), 'Generated-master slot owner changed during handoff')
    pred = body.get('generated_master_predecessor')
    if pred is None: return
    require(body['slot'] == SLOT + 'square' and current is None, 'Cross-job predecessor is square-only')
    predecessor(c, pred)
    removed = c.execute('DELETE FROM desktop_slots WHERE job=? AND slot=? AND transfer_id=?', (pred['job'], pred['slot'], pred['transfer_id']))
    require(removed.rowcount == 1, 'Old square pointer changed during handoff')


def run(store, request, *, desktop_lock):
    global _ACTIVE
    require_lock(store, desktop_lock); require(_ACTIVE is None, 'Nested generated-master delivery forbidden')
    global_preflight(store, {})
    ctx = build(store, request, live=True, upfront=True); job, cfg = ctx['job'], ctx['cfg']
    timing(job, cfg); require(desktop.uploads_enabled(cfg), 'Uploads disabled')
    dest = seasonal.destination(store, job, ctx['recipe'], cfg)
    with store.connect() as c:
        old = c.execute('SELECT * FROM drive_scopes WHERE job=?', (job['id'],)).fetchone()
        require(not old or old['source'] == SOURCE, 'Generated-master scope identity collision')
        c.execute('INSERT OR REPLACE INTO drive_scopes VALUES(?,?,?,?,?,?)', (job['id'], job['review_signature'], own_digest(ctx['assets']), SOURCE, ctx['basis'], dd.stamp()))
    _ACTIVE = {'request': copy.deepcopy(request), 'plans': {}}
    try:
        # Every availability/preimage check for all seven formats precedes the first write.
        with store.connect() as c: plans = [plan_one(store, c, ctx, a, dest) for a in ctx['assets']]
        for plan in filter(None, plans): _ACTIVE['plans'][plan['slot']] = {k: copy.deepcopy(plan.get(k)) for k in PLAN_FIELDS}
        transfers = []
        for plan in filter(None, plans):
            check_authority(store, plan); transfers.append(desktop.write_file(store, plan))
        return {'status': 'handed_to_drive' if transfers else 'already_handed', 'job': job['id'], 'source_parent': PARENT,
                'transfers': transfers, 'already_current': [SLOT + a['export_profile'] for a, p in zip(ctx['assets'], plans) if p is None],
                'advisory': ctx['report']['advisory_findings'], 'remote_readback_pending': True}
    finally:
        _ACTIVE = None

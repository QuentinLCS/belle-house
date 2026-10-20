"""Exact, attended logo relocation on already-delivered historical PNG photos.

This is not campaign acceptance or source-schedule reconciliation. The desktop
worker alone calls run; every entry authenticates the old delivery and replays the
same photograph with the identical original logo pixels at a new safe corner.
"""
import json
import re
from datetime import datetime, timezone
from pathlib import Path
from PIL import Image, ImageChops
import drive_delivery as dd

REVISION = 'historical-logo-overlay-r1'
PHOTO_ROLES = {'hero', 'detail', 'extra', 'studio_alt', 'story'}
ATTESTATION_SCOPE = 'Exact original overlay contains only the authentic Belle House mark; no other typography or artwork'


def init(c):
    c.execute('''CREATE TABLE IF NOT EXISTS desktop_logo_supersessions(
        remote_id TEXT, old_sha256 TEXT, new_sha256 TEXT, transfer_id TEXT,
        PRIMARY KEY(remote_id,old_sha256))''')


def pinned(root, descriptor):
    from desktop_delivery import sha
    if (not isinstance(descriptor, dict) or not isinstance(descriptor.get('path'), str)
            or not re.fullmatch('[a-f0-9]{64}', descriptor.get('sha256', ''))):
        raise ValueError('Exact local evidence descriptor required')
    raw = Path(root) / descriptor['path']
    path = raw.resolve()
    if (raw.is_symlink() or not path.is_file() or not
            (path.is_relative_to(Path(root).resolve()) or
             path.is_relative_to((Path.home()/'.codex/task-evidence').resolve()))
            or sha(path) != descriptor['sha256']):
        raise ValueError('Pinned logo evidence missing, changed or outside allowed storage')
    return path


def read(root, descriptor):
    return json.loads(pinned(root, descriptor).read_text())


def policy(store, cfg, at=None):
    p = cfg.get('desktop_delivery', {}).get('historical_logo_corrections') or {}
    if p.get('enabled') is not True:
        return None, []
    at = at or datetime.now(timezone.utc)
    try:
        expiry = datetime.fromisoformat(p.get('expires_at', ''))
    except (ValueError, TypeError):
        raise ValueError('Historical logo grant requires an aware expiry')
    if (expiry.tzinfo is None or not p.get('id') or not isinstance(p.get('basis'), str)
            or not p['basis'].strip()):
        raise ValueError('Historical logo grant requires id, actual user instruction and aware expiry')
    if at >= expiry:
        return None, []
    manifest = read(store.root, p.get('manifest'))
    entries = manifest.get('entries')
    if manifest.get('revision') != REVISION or not isinstance(entries, list) or not entries:
        raise ValueError('Historical logo manifest revision/entries invalid')
    seen = set()
    for e in entries:
        old = e.get('old', {})
        for key in ('transfer_id', 'job', 'slot', 'asset_id', 'sha256', 'remote_id',
                    'parent_id', 'destination_name', 'destination'):
            if not isinstance(old.get(key), str) or not old[key]:
                raise ValueError('Missing exact historical target ' + key)
        if old['remote_id'] in seen:
            raise ValueError('Duplicate historical remote target')
        seen.add(old['remote_id'])
        kind = e.get('proof_kind', 'ordinary-photo-logo-r77')
        valid_slot = (old['slot'].split(':')[0] in PHOTO_ROLES if kind == 'ordinary-photo-logo-r77' else
                      bool(re.fullmatch(r'(?:library:)?celebrity:[a-z0-9-]+', old['slot']))
                      if kind == 'celebrity-logo-only-r77' else False)
        if not valid_slot or not old['destination_name'].endswith('.png'):
            raise ValueError('Historical correction requires an explicit supported PNG proof kind/slot')
    return p, entries


def deny_superseded(c, remote_id, sha256):
    if not remote_id:
        return
    # Older isolated test stores and pre-migration read-only stores can lack it.
    if not c.execute("SELECT 1 FROM sqlite_master WHERE name='desktop_logo_supersessions'").fetchone():
        return
    if c.execute('SELECT 1 FROM desktop_logo_supersessions WHERE remote_id=? AND old_sha256=?',
                 (remote_id, sha256)).fetchone():
        raise ValueError('Superseded logo bytes cannot be reintroduced')


def _export(data, sha256):
    rows = [r for r in data.get('exports', []) if r.get('output_sha256') == sha256]
    if len(rows) != 1:
        raise ValueError('Manifest must identify exactly one historical/new export')
    return rows[0]


def _same(a, b):
    return a.mode == b.mode and a.size == b.size and a.tobytes() == b.tobytes()


def validate_pixels(store, e):
    if e.get('proof_kind') == 'celebrity-logo-only-r77':
        from celebrity_logo_corrections import validate_pixels as validate_celebrity
        return validate_celebrity(store, e)
    if e.get('proof_kind', 'ordinary-photo-logo-r77') != 'ordinary-photo-logo-r77':
        raise ValueError('Unsupported historical logo proof kind')
    from export_media import image_crop_frame, require_full_frame
    from layout_spacing import safe_bounds
    old = e['old']; root = store.root
    before_manifest = read(root, e['old_manifest'])
    after_manifest = read(root, e['new_manifest'])
    before = _export(before_manifest, old['sha256'])
    after = _export(after_manifest, e['output']['sha256'])
    source = pinned(root, e['source'])
    if (before['source_sha256'] != e['source']['sha256'] or
            after['source_sha256'] != before['source_sha256'] or
            (root/Path(before['source'])).resolve() != source or
            (root/Path(after['source'])).resolve() != source or
            before['geometry'] != after['geometry'] or before['profile'] != after['profile']):
        raise ValueError('Historical logo correction changed photograph or geometry')
    archive = read(root, e['archive_review'])
    matches = [a for a in archive.get('assets', []) if a.get('id') == old['asset_id']]
    if (len(matches) != 1 or matches[0].get('role') not in PHOTO_ROLES or
            matches[0].get('master_sha256') != e['source']['sha256'] or
            dd.asset_slot(matches[0]) != old['slot'] or
            (root/matches[0].get('export_manifest', '')).resolve() != pinned(root, e['old_manifest'])):
        raise ValueError('Archived asset does not authenticate original source/export identity')
    import delivered_bytes
    original = delivered_bytes.verified(root, matches[0]['path'], old['sha256'])  # a removed delivered copy reads from Drive
    output = pinned(root, e['output'])
    if output.suffix.lower() != '.png' or not output.is_relative_to((root/'outputs').resolve()):
        raise ValueError('New historical logo output must be a local finished PNG')
    old_overlay = pinned(root, before['overlay'])
    new_overlay = pinned(root, after['overlay'])
    attestation = read(root, e['logo_only_attestation'])
    index = before_manifest['exports'].index(before)
    if (attestation.get('revision') != 'independent-logo-only-attestation-r77'
            or attestation.get('independent') is not True or not attestation.get('reviewer')
            or attestation.get('status') != 'passed' or attestation.get('scope') != ATTESTATION_SCOPE
            or attestation.get('logo_only') is not True or attestation.get('authentic_belle_house_mark') is not True
            or attestation.get('manifest_sha256') != e['old_manifest']['sha256']
            or attestation.get('entry_index') != index
            or attestation.get('overlay_sha256') != before['overlay']['sha256']
            or attestation.get('current_sha256') != old['sha256']
            or attestation.get('source_sha256') != e['source']['sha256']):
        raise ValueError('Independent exact original logo-only attestation missing/stale')
    canonical = pinned(root, {'path': attestation.get('canonical_logo_path'),
                             'sha256': attestation.get('canonical_logo_sha256')})
    if canonical != (root/'assets/brand/belle-house-logo-master.jpg').resolve():
        raise ValueError('Attestation must use the authentic supplied Belle House logo')
    with Image.open(source) as im:
        require_full_frame(before['geometry'], im.size, media_kind='image')
    frame = image_crop_frame(source, before['geometry'])
    with Image.open(old_overlay) as im: old_layer = im.convert('RGBA')
    with Image.open(new_overlay) as im: new_layer = im.convert('RGBA')
    if old_layer.size != frame.size or new_layer.size != frame.size:
        raise ValueError('Logo overlay dimensions changed')
    box = old_layer.getchannel('A').getbbox()
    if not box:
        raise ValueError('Original logo is empty')
    mark = old_layer.crop(box)
    ink = {rgb[:3] for rgb in mark.get_flattened_data() if rgb[3]}
    if len(ink) != 1 or not ink.issubset({(0, 0, 0), (255, 255, 255)}):
        raise ValueError('Logo must remain one plain black/white ink')
    placement = after.get('logo_placement', {})
    anchor = placement.get('anchor')
    safe = safe_bounds(frame.size, story=before['profile'] == 'story')
    from fixed_logo_slots import ANCHORS, photo_logo_overlay
    if anchor in ANCHORS:
        _, fixed = photo_logo_overlay(mark, frame.size, before['profile'],
                                                anchor=anchor, preserve_exact_size=True)
        if placement.get('visible_bounds', fixed['visible_bounds']) != fixed['visible_bounds']:
            raise ValueError('Ordinary fixed placement differs from exact canonical bounds')
        xy = tuple(fixed['visible_bounds'][:2])
    elif isinstance(anchor, str) and re.fullmatch(r'manual:[A-Za-z0-9 _-]{1,80}', anchor):
        bounds = placement.get('visible_bounds')
        if (not isinstance(bounds, list) or len(bounds) != 4 or any(type(v) is not int for v in bounds)
                or bounds[2]-bounds[0] != mark.width or bounds[3]-bounds[1] != mark.height):
            raise ValueError('Named manual placement requires exact original-size integer bounds')
        xy = tuple(bounds[:2])
    else:
        raise ValueError('New ordinary logo requires a canonical fixed anchor or named reviewed manual position')
    if xy[0] < safe[0] or xy[1] < safe[1] or xy[0]+mark.width > safe[2] or xy[1]+mark.height > safe[3]:
        raise ValueError('Preserved logo does not fit current safe bounds')
    expected = Image.new('RGBA', frame.size)
    expected.paste(mark, xy)
    if not _same(new_layer, expected):
        raise ValueError('New overlay changes original logo pixels/size/ink or adds artwork')
    actual_bounds = list(new_layer.getchannel('A').getbbox())
    if placement.get('visible_bounds') is not None and placement['visible_bounds'] != actual_bounds:
        raise ValueError('Manifest placement differs from actual logo ink bounds')
    old_frame = frame.copy(); old_frame.alpha_composite(old_layer)
    new_frame = frame.copy(); new_frame.alpha_composite(new_layer)
    with Image.open(original) as im: actual_old = im.convert('RGB')
    with Image.open(output) as im: actual_new = im.convert('RGB')
    if not _same(actual_old, old_frame.convert('RGB')) or not _same(actual_new, new_frame.convert('RGB')):
        raise ValueError('Exact old/new photo replay failed; non-logo content changed')
    mask = ImageChops.lighter(old_layer.getchannel('A'), new_layer.getchannel('A')).point(lambda p: 255 if p else 0)
    diff = ImageChops.difference(actual_old, actual_new)
    outside = ImageChops.multiply(diff, Image.merge('RGB', (ImageChops.invert(mask),)*3))
    if outside.getbbox() or not diff.getbbox():
        raise ValueError('Correction must change logo pixels only')
    review = read(root, e['independent_review'])
    if (review.get('revision') != REVISION or review.get('independent_review') is not True
            or not review.get('reviewer') or review.get('outcome') != 'pass'
            or review.get('old_sha256') != old['sha256'] or review.get('new_sha256') != e['output']['sha256']
            or review.get('master_sha256') != e['source']['sha256']
            or review.get('new_manifest_sha256') != e['new_manifest']['sha256']
            or (anchor.startswith('manual:') and review.get('placement') != {'anchor': anchor, 'visible_bounds': actual_bounds})
            or review.get('native_inspected') is not True or review.get('mobile_inspected') is not True
            or review.get('logo_clear_space_passed') is not True
            or any(not isinstance(review.get(k), str) or len(review[k].strip()) < 30
                   for k in ('native_observation', 'mobile_observation'))):
        raise ValueError('Independent exact native/mobile logo review missing/stale')
    if datetime.fromisoformat(review.get('checked_at', '')).tzinfo is None:
        raise ValueError('Independent logo review time must be timezone aware')
    return output


def validate_target(store, cfg, e):
    from obsolete_schedule_archive import deny_archived_target
    deny_archived_target(store.root, e['old']['destination'])
    from desktop_delivery import drive_id, sha
    old = e['old']; settings = cfg['desktop_delivery']
    account = Path(settings['account_root']).resolve(); root = Path(settings['delivery_root'])
    if account.name != 'GoogleDrive-'+dd.EMAIL or not root.resolve().is_relative_to(account) or drive_id(root) != dd.ROOT_ID:
        raise ValueError('Wrong personal Drive mount/root for historical logo correction')
    here = root
    chain = e.get('destination_chain')
    if not isinstance(chain, list) or not chain:
        raise ValueError('Historical folder chain required')
    if old['slot'].startswith('library:') and (len(chain) != 1 or chain[0].get('name') != 'Celebrities'):
        raise ValueError('Celebrity library correction requires the exact flat library parent')
    for part in chain:
        name = part.get('name', '')
        if not name or Path(name).name != name or name in ('.', '..'):
            raise ValueError('Unsafe historical folder name')
        here = here/name
        if here.is_symlink() or not here.is_dir() or not here.resolve().is_relative_to(root.resolve()) or drive_id(here) != part.get('id'):
            raise ValueError('Historical folder moved, renamed or identity changed')
    dest = here/old['destination_name']
    if (Path(old['destination_name']).name != old['destination_name'] or str(dest) != old['destination']
            or chain[-1]['id'] != old['parent_id'] or dest.is_symlink() or not dest.is_file()
            or drive_id(dest) != old['remote_id'] or sha(dest) != old['sha256']):
        raise ValueError('Historical target name, parent, ID or bytes changed')
    with store.connect() as c:
        row = c.execute('SELECT * FROM desktop_transfers WHERE id=?', (old['transfer_id'],)).fetchone()
        if not row or row['status'] not in ('handed_to_drive', 'cloud_verified'):
            raise ValueError('Historical target lacks a completed original desktop transfer')
        body = json.loads(row['body'])
        if any(body.get(k) != old[k] for k in old if k != 'transfer_id'):
            raise ValueError('Historical target differs from original desktop receipt')
        deny_superseded(c, old['remote_id'], old['sha256'])
        if c.execute("SELECT 1 FROM desktop_transfers WHERE job=? AND status IN ('reserved','needs_attention')", (old['job'],)).fetchone():
            raise ValueError('Historical job has an unresolved transfer')
        if c.execute("SELECT 1 FROM sqlite_master WHERE name='scent_card_retirements'").fetchone():
            for r in c.execute('SELECT body FROM scent_card_retirements'):
                if old['remote_id'] in json.loads(r[0]).get('entry', {}).values():
                    raise ValueError('Historical target has retirement history')
    # Current selected deliveries must use ordinary nomination/QA/source gates.
    queue, _ = store.inputs()
    jobs = [j for j in queue['jobs'] if j['id'] == old['job']]
    if jobs:
        import dashboard
        routes = json.loads((store.root/'data/state/folder-routes.json').read_text())['routes']
        route = dashboard.resolve_route(routes, jobs[0], cfg)
        if route and route['id'] == old['parent_id']:
            with store.connect() as c:
                current = store.decorate(c, jobs[0], cfg, routes)
            # A held current nominee is still current. An incomplete family's
            # absent delivery_files must never open this historical path.
            candidates = list(dd.delivery_files(current)) + current.get('delivery_assets', [])
            candidates += [a for a in store.evidence(old['job']).get('assets', [])
                           if a.get('stage') != 'historical' and
                           (a.get('production_candidate') is True or a.get('stage') == 'final')]
            if any(dd.asset_slot(a) == old['slot'] for a in candidates):
                raise ValueError('Current selected target must use normal delivery readiness')
    return body


def plan(store, cfg, p, e):
    from desktop_delivery import sha
    old_body = validate_target(store, cfg, e)
    output = validate_pixels(store, e)
    old = e['old']
    return {'job': old['job'], 'asset_id': old['asset_id'], 'slot': old['slot'],
            'sha256': sha(output), 'source': str(output), 'bytes': output.stat().st_size,
            'signature': dd.digest({'grant': p, 'entry': e}), 'context': old_body.get('context'),
            'destination': old['destination'], 'destination_name': old['destination_name'],
            'parent_id': old['parent_id'], 'remote_id': old['remote_id'], 'rename_from': None,
            'previous': old_body,
            'historical_logo_correction': {'grant_id': p['id'], 'manifest': p['manifest'],
                'entry': e, 'basis': p['basis'], 'expires_at': p['expires_at'],
                'scope': 'Overlay-only historical correction; no current campaign or full visual QA acceptance'}}


def authorize_write(store, body):
    marker = body['historical_logo_correction']
    cfg = store.inputs()[1]; p, entries = policy(store, cfg)
    if (not p or p['id'] != marker['grant_id'] or p['manifest'] != marker['manifest']
            or marker['entry'] not in entries):
        raise ValueError('Historical correction grant changed/expired')
    expected = plan(store, cfg, p, marker['entry'])
    if any(body.get(k) != v for k, v in expected.items()):
        raise ValueError('Historical correction write differs from authenticated plan')


def check_authority(store, body):
    """Re-read the exact grant immediately at the write boundary."""
    from desktop_delivery import uploads_enabled
    marker = body['historical_logo_correction']
    cfg = store.inputs()[1]
    if not uploads_enabled(cfg):
        raise ValueError('Upload master switch turned off before historical write')
    p, entries = policy(store, cfg)
    if (not p or p['id'] != marker['grant_id'] or p['manifest'] != marker['manifest']
            or p['basis'] != marker['basis'] or p['expires_at'] != marker['expires_at']
            or marker['entry'] not in entries):
        raise ValueError('Historical correction grant changed/expired before write')


def recheck_before_write(store, body):
    """Final authority/destination check; writer also checks its opened descriptor."""
    from desktop_delivery import drive_id, sha
    check_authority(store, body)
    target = Path(body['destination'])
    if (target.parent.is_symlink() or drive_id(target.parent) != body['parent_id']
            or target.is_symlink() or drive_id(target) != body['remote_id']
            or sha(target) != body['previous']['sha256']):
        raise ValueError('Historical target changed immediately before write')


def record_completed(c, body, token):
    old = body['historical_logo_correction']['entry']['old']
    # Preserve a current slot belonging to another product/destination. Detached
    # historical transfers remain historical; never recreate their old slot.
    c.execute('UPDATE desktop_slots SET transfer_id=? WHERE job=? AND slot=? AND transfer_id=?',
              (token, body['job'], body['slot'], old['transfer_id']))
    c.execute('INSERT INTO desktop_logo_supersessions VALUES(?,?,?,?)',
              (body['remote_id'], old['sha256'], body['sha256'], token))


def run(store, cfg, dry_run=False):
    from desktop_delivery import uploads_enabled, write_file
    p, entries = policy(store, cfg)
    if not p:
        return {'status': 'inactive'}
    if not uploads_enabled(cfg) and not dry_run:
        return {'status': 'disabled'}
    results = []
    for e in entries:
        try:
            with store.connect() as c:
                prior = c.execute('SELECT * FROM desktop_logo_supersessions WHERE remote_id=? AND old_sha256=?',
                                  (e['old']['remote_id'], e['old']['sha256'])).fetchone()
                if prior:
                    if prior['new_sha256'] != e['output']['sha256']:
                        raise ValueError('Historical target already has a different correction')
                    results.append({'remote_id': e['old']['remote_id'], 'status': 'already_handed', 'transfer_id': prior['transfer_id']})
                    continue
            body = plan(store, cfg, p, e)
            token = None if dry_run else write_file(store, body)
            results.append({'remote_id': e['old']['remote_id'], 'status': 'planned' if dry_run else 'handed_to_drive', 'transfer_id': token})
        except (ValueError, OSError, KeyError, TypeError) as exc:
            results.append({'remote_id': e['old']['remote_id'], 'status': 'held', 'reason': str(exc)})
    return {'status': 'dry_run' if dry_run else 'processed', 'grant_id': p['id'], 'entries': results,
            'verification': 'Local handoff only; exact cloud readback remains separate'}

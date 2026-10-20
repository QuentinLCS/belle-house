#!/usr/bin/env python3
"""Exact-byte Theme Collections copies of delivered thematic carousels (theme-library-r1).

Root opts in with `category_roundups.theme_library` and an adopted manifest that pins
each series and every member's current, cloud-verified first-try receipt. A copy is
the dated original's exact bytes read from the Drive mount after re-authenticating
that receipt; it goes through desktop_delivery.write_file, the sole uploader, as a new
file in `Theme Collections / <series folder>`. Copies keep the original's known
defects and quality_pass_claimed=false. Nothing is generated, re-rendered, replaced,
deleted or counted toward roundup appearances; an original that later ages out leaves
its copy untouched. Local handoff is not cloud verification.
"""
import argparse
import copy
import hashlib
import json
import re
import sqlite3
from contextlib import closing
from pathlib import Path

import celebrity_library
import desktop_delivery as desktop
import drive_delivery as dd
import theme_layouts

REVISION = 'theme-library-r1'
MANIFEST_REVISION = 'theme-library-manifest-r1'
JOB_PREFIX = 'theme-library:'
KIND = 'thematic_carousel'
SLUG = re.compile(r'[a-z0-9][a-z0-9-]{0,80}')
HEX = re.compile(r'[0-9a-f]{64}')
ORIGINAL_SLOT = re.compile(r'carousel-(\d{2}):carousel-4x5')  # the stable slot key, whatever the slide's actual format
# AGENTS r147 proposal: a square edition copies square originals (carousel-1x1, 1080x1080) under the same stable slots. A
# series without source_profile is a portrait edition, so e1-e3 manifests replay byte for byte.
DEFAULT_PROFILE = 'carousel-4x5'
PROFILES = {'carousel-4x5': ('Portrait 4x5', (1080, 1350)), 'carousel-1x1': ('Square 1x1', (1080, 1080))}
FOREIGN_MARKERS = ('first_try_delivery', 'source_carousel', 'source_editorial', 'celebrity_only_scope', 'prepared_delivery',
                   'retained_final_replacement', 'retained_aborted_successor', 'historical_logo_correction',
                   'transfer_successor', 'seasonal_graphic', 'generated_master', 'rename_from')


def require(value, message):
    if not value:
        raise ValueError(message)


def read_config(root):
    return json.loads((Path(root) / 'config/workflow.json').read_text())


def policy(cfg):
    return ((cfg.get('category_roundups') or {}).get('theme_library') or {})


def enabled(cfg):
    p = policy(cfg)
    basis = p.get('authorization_basis')
    return (desktop.uploads_enabled(cfg) and (cfg.get('category_roundups') or {}).get('enabled') is True
            and p.get('enabled') is True and p.get('revision') == REVISION
            and isinstance(basis, str) and basis.strip() != '' and 'ROOT_FILL' not in basis)


def library_job(series):
    return JOB_PREFIX + series['id']


def library_slot(member):
    return 'theme:%02d' % member['index']


def source_profile(series):
    profile = series.get('source_profile', DEFAULT_PROFILE)
    require(profile in PROFILES and ('source_profile' not in series or profile != DEFAULT_PROFILE),
            'Theme series source profile unsupported (a portrait series omits it)')
    return profile


def library_name(series, member, total):
    """Date, series, layout and edition make each layout version of the same job and member a distinct file."""
    return celebrity_library.component(
        f"{series['date']} - {series['carousel_slug']} - {series['layout']} {series['edition']} - "
        f"{member['index']:02d} of {total:02d} - {member['member_id']} - {PROFILES[source_profile(series)][0]}.png")


def defects_digest(defects):
    return dd.digest(list(defects))


# ---- manifest ---------------------------------------------------------------------------------

def manifest_path(root, cfg):
    rel = policy(cfg).get('manifest')
    require(isinstance(rel, str) and rel, 'Theme library manifest path is not configured')
    base = (Path(root) / 'data/state').resolve()
    path = Path(root) / rel
    require(not path.is_symlink() and path.resolve().is_relative_to(base) and path.is_file(),
            'Theme library manifest must be a regular file under data/state')
    return path


def load_manifest(root, cfg):
    path = manifest_path(root, cfg)
    raw = path.read_bytes()
    data = json.loads(raw)
    validate_manifest(data, root)
    return data, hashlib.sha256(raw).hexdigest()


def validate_manifest(data, root=theme_layouts.ROOT):
    require(isinstance(data, dict) and data.get('revision') == MANIFEST_REVISION, 'Theme library manifest revision differs')
    series_list = data.get('series')
    require(isinstance(series_list, list) and series_list, 'Theme library manifest has no series')
    layouts = theme_layouts.load(root)
    seen_ids, seen_names = set(), set()
    for series in series_list:
        require(isinstance(series, dict), 'Invalid theme series')
        sid = series.get('id')
        require(isinstance(sid, str) and SLUG.fullmatch(sid) and sid not in seen_ids, 'Theme series id missing, unsafe or duplicated')
        seen_ids.add(sid)
        job = series.get('job')
        require(isinstance(job, str) and re.fullmatch(r'\d{4}-\d{2}-\d{2}-(morning|midday|evening)', job),
                'Theme series must name one exact scheduled carousel job')
        require(series.get('date') == job[:10], 'Theme series date must equal its job date')
        require(isinstance(series.get('carousel_slug'), str) and SLUG.fullmatch(series['carousel_slug']), 'Theme series slug invalid')
        require(isinstance(series.get('edition'), str) and re.fullmatch(r'e[1-9][0-9]{0,3}', series['edition']), 'Theme series edition token invalid')
        layout = theme_layouts.require_usable(series.get('layout'), KIND, data=layouts)
        profile = source_profile(series)
        require((layout.get('format') or {}).get('profile', DEFAULT_PROFILE) == profile
                and tuple(layout['format']['size']) == PROFILES[profile][1], 'Theme series format differs from its layout')
        subject = series.get('subject')
        require(isinstance(subject, dict) and isinstance(subject.get('kind'), str) and SLUG.fullmatch(subject['kind'])
                and isinstance(subject.get('id'), str) and SLUG.fullmatch(subject['id']), 'Theme series subject must be declared separately')
        # Several series and layout editions may share one subject/question folder (an existing bound reservation);
        # only the examples folder is reserved. Collisions are detected on the actual filenames below.
        folder = celebrity_library.component(series.get('folder'))
        require(folder == series['folder'] and folder.casefold() != 'examples', 'Theme series folder unsafe or reserved')
        require(isinstance(series.get('binding_sha256'), str) and HEX.fullmatch(series['binding_sha256'])
                and isinstance(series.get('binding_digest'), str) and HEX.fullmatch(series['binding_digest']),
                'Theme series must pin its carousel binding')
        members = series.get('members')
        require(isinstance(members, list) and members, 'Theme series has no members')
        seen_slots = set()
        for position, member in enumerate(members, 1):
            require(isinstance(member, dict) and member.get('index') == position, 'Theme members must be numbered 1..N in order')
            match = ORIGINAL_SLOT.fullmatch(str(member.get('slot')))
            require(match and int(match.group(1)) == position, 'Theme member must pin its own carousel slot')
            require((job, member['slot']) not in seen_slots, 'Theme member pinned twice')
            seen_slots.add((job, member['slot']))
            require(isinstance(member.get('member_id'), str) and SLUG.fullmatch(member['member_id']), 'Theme member id invalid')
            require(member.get('member_kind') in layout.get('member_kinds', []), 'Theme member kind does not belong to its layout')
            for key in ('transfer_id', 'sha256', 'source_carousel_digest', 'known_defects_sha256', 'master_sha256'):
                require(isinstance(member.get(key), str) and HEX.fullmatch(member[key]), f'Theme member {key} must be pinned')
            for key in ('remote_id', 'parent_id', 'destination_name'):
                require(isinstance(member.get(key), str) and member[key], f'Theme member {key} must be pinned')
            name = (folder.casefold(), library_name(series, member, len(members)).casefold())
            require(name not in seen_names, 'Two theme members would share one library filename')
            seen_names.add(name)
    return data


def find_member(manifest, series_id, index):
    series = next((s for s in manifest['series'] if s['id'] == series_id), None)
    require(series, 'Theme series is no longer enrolled')
    member = next((m for m in series['members'] if m['index'] == index), None)
    require(member, 'Theme member is no longer enrolled')
    return series, member


# ---- original authority -----------------------------------------------------------------------

def check_binding(cfg, series):
    """The root-bound carousel stays exactly as enrolled; exact view carousels never qualify."""
    binding = ((cfg.get('production_scope') or {}).get('carousels') or {}).get(series['job'])
    require(isinstance(binding, dict), 'Source carousel binding retired or missing')
    require(binding.get('kind') == 'source_product_carousel' and 'view_profile' not in binding,
            'Only thematic source carousels may enter the Theme Collections library')
    require(binding.get('slug') == series['carousel_slug'], 'Source carousel slug differs')
    require(dd.digest(binding) == series['binding_digest'], 'Source carousel binding changed since enrollment')
    members = binding.get('members') or []
    require([m.get('id') for m in members] == [m['member_id'] for m in series['members']]
            and [m.get('kind') for m in members] == [m['member_kind'] for m in series['members']],
            'Theme series must enroll the complete carousel family in order')
    return binding


def pinned_json(root, pin, label):
    """A receipt-pinned local JSON file: inside the repository, not a symlink, exact bytes, then parsed."""
    require(isinstance(pin, dict) and isinstance(pin.get('path'), str) and isinstance(pin.get('sha256'), str), label + ' pin missing')
    root = Path(root).resolve()
    raw = Path(pin['path']) if Path(pin['path']).is_absolute() else root / pin['path']
    require(not raw.is_symlink() and raw.resolve().is_relative_to(root) and raw.is_file(), label + ' missing or outside the repository')
    data = raw.read_bytes()
    require(hashlib.sha256(data).hexdigest() == pin['sha256'], label + ' bytes differ from the receipt pin')
    return json.loads(data)


def pinned_provenance(root, body, series, member):
    """Replay the original receipt's own pins (no QA replay): first-try manifest and authorization, carousel chain and
    render receipt, all hash-checked before parsing and linked to these exact bytes and master."""
    first_try = body.get('first_try_delivery')
    marker = body.get('source_carousel')
    require(isinstance(first_try, dict) and first_try.get('revision') == 'first-try-delivery-manifest-r1' and isinstance(marker, dict),
            'Original first-try carousel pins missing')
    manifest = pinned_json(root, first_try.get('manifest'), 'First-try manifest')
    require(manifest.get('authorization') == first_try.get('authorization'), 'First-try manifest authorization differs')
    pinned_json(root, first_try.get('authorization'), 'First-try authorization')
    role = member['slot'].split(':', 1)[0]
    hits = [e for e in manifest.get('exports') or [] if isinstance(e, dict) and e.get('job') == series['job']
            and e.get('sha256') == member['sha256'] and e.get('role') == role]
    require(len(hits) == 1 and hits[0].get('source_carousel') == marker and hits[0].get('quality_pass_claimed') is False,
            'Original bytes are not exactly one member of their pinned first-try manifest')
    chain = pinned_json(root, marker.get('carousel_chain'), 'Carousel chain')
    require(chain.get('job') == series['job'] and chain.get('member_id') == member['member_id']
            and chain.get('binding_sha256') == series['binding_sha256']
            and (chain.get('master') or {}).get('sha256') == member['master_sha256'], 'Carousel chain does not bind the enrolled master')
    render = pinned_json(root, marker.get('render_receipt'), 'Carousel render receipt')
    require(render.get('chain') == marker.get('carousel_chain') and render.get('output_sha256') == member['sha256']
            and render.get('master_sha256') == member['master_sha256'] and render.get('member_id') == member['member_id']
            and render.get('job') == series['job'] and render.get('binding_sha256') == series['binding_sha256'],
            'Carousel render receipt does not bind these exact bytes')
    return chain


def original_authority(store, cfg, series, member):
    """Re-authenticate the current cloud-verified original receipt and its exact bytes on the mount."""
    from desktop_name_migration import effective_receipt
    from campaign_file_holds import require_allowed
    from weekly_drive_retention import deny_path
    import identity_gate
    check_binding(cfg, series)
    job, slot = series['job'], member['slot']
    with closing(store.connect()) as c:
        current = c.execute('SELECT transfer_id FROM desktop_slots WHERE job=? AND slot=?', (job, slot)).fetchone()
        require(current and current['transfer_id'] == member['transfer_id'], 'Original slot superseded or retired')
        require(not c.execute("SELECT 1 FROM desktop_transfers WHERE job=? AND status IN ('reserved','needs_attention')",
                              (job,)).fetchone(), 'Original job has an uncertain transfer; reconcile first')
        row = c.execute('SELECT * FROM desktop_transfers WHERE id=?', (member['transfer_id'],)).fetchone()
        require(row and row['status'] == 'cloud_verified', 'Original receipt is not cloud verified')
        require(row['job'] == job and row['slot'] == slot and row['sha256'] == member['sha256'], 'Original receipt differs')
        body = json.loads(row['body'])
        receipt = effective_receipt(c, member['transfer_id'], body)
    marker = body.get('source_carousel')
    require(body.get('first_try_delivery') and isinstance(marker, dict), 'Original is not a first-try source carousel delivery')
    require(dd.digest(marker) == member['source_carousel_digest'] and marker.get('member_id') == member['member_id']
            and marker.get('binding_sha256') == series['binding_sha256'], 'Original carousel provenance differs')
    require(body.get('quality_pass_claimed') is False and isinstance(body.get('known_defects'), list)
            and defects_digest(body['known_defects']) == member['known_defects_sha256'],
            'Original quality record differs from enrollment')
    require(receipt.get('sha256') == member['sha256'] and receipt.get('remote_id') == member['remote_id']
            and receipt.get('parent_id') == member['parent_id'] and receipt.get('destination_name') == member['destination_name'],
            'Original receipt identity differs from enrollment')
    pinned_provenance(store.root, body, series, member)
    require(not identity_gate.master_marked(member['master_sha256'], store.root), 'Print-marked master refused')
    require_allowed(store.root, cfg, job, member['sha256'])
    path = Path(receipt['destination'])
    deny_path(cfg, path)  # a retired week holds; already mirrored copies are never touched
    delivery_root = Path(cfg['desktop_delivery']['delivery_root']).resolve()
    require(path.name == member['destination_name'] and not path.is_symlink() and path.is_file()
            and path.resolve().is_relative_to(delivery_root), 'Original file missing or outside the delivery root')
    require(desktop.drive_id(path) == member['remote_id'] and desktop.drive_id(path.parent) == member['parent_id'],
            'Original Drive identity changed')
    # The original must still live in its job's current verified five-level route, not merely at its old pins.
    chain = (cfg['desktop_delivery'].get('verified_chains') or {}).get(series['job'])
    require(isinstance(chain, list) and len(chain) == 5 and chain[-1].get('id') == member['parent_id'],
            'Original route chain changed or is not bound')
    here = Path(cfg['desktop_delivery']['delivery_root'])
    for level in chain:
        here = here / level['name']
        require(not here.is_symlink() and here.is_dir() and desktop.drive_id(here) == level['id'], 'Original route folder moved or renamed')
    require(here == path.parent, 'Original file is not in its current verified route')
    require(desktop.sha(path) == member['sha256'], 'Original bytes changed on the mount')
    from PIL import Image
    with Image.open(path) as image:
        size = PROFILES[source_profile(series)][1]
        require(image.format == 'PNG' and image.size == size, 'Original is not a native %dx%d PNG' % size)
    return {'source': str(path), 'bytes': path.stat().st_size, 'known_defects': list(body['known_defects'])}


def build_marker(manifest_sha, series, member, target):
    return {'revision': REVISION, 'manifest_sha256': manifest_sha, 'series_id': series['id'],
            'destination': {'library_root_id': target['library_root_id'], 'folder_id': target['folder_id'],
                            'path': str(target['folder'] / library_name(series, member, len(series['members'])))},
            'layout': series['layout'], 'subject': dict(series['subject']), 'folder': series['folder'],
            'index': member['index'], 'total': len(series['members']),
            'original': {'job': series['job'], 'binding_sha256': series['binding_sha256'],
                         'binding_digest': series['binding_digest'],
                         **{k: member[k] for k in ('slot', 'member_id', 'member_kind', 'transfer_id', 'sha256', 'remote_id',
                                                   'parent_id', 'destination_name', 'source_carousel_digest',
                                                   'known_defects_sha256', 'master_sha256')}}}


def build_body(manifest_sha, series, member, auth, target):
    folder_path, folder_id = target['folder'], target['folder_id']
    marker = build_marker(manifest_sha, series, member, target)
    name = library_name(series, member, len(series['members']))
    slot = library_slot(member)
    signature = dd.digest(marker)
    return {'job': library_job(series), 'asset_id': slot, 'slot': slot, 'sha256': member['sha256'],
            'signature': signature, 'context': {'theme_library': signature}, 'source': auth['source'],
            'destination': str(folder_path / name), 'destination_name': name, 'rename_from': None,
            'parent_id': folder_id, 'remote_id': None, 'previous': None, 'bytes': auth['bytes'],
            'theme_library': marker, 'quality_pass_claimed': False, 'known_defects': auth['known_defects']}


# ---- destination ------------------------------------------------------------------------------

def library_root(store, cfg, dry_run):
    root, _ = desktop.config_paths(cfg)
    if dry_run:
        with closing(store.connect()) as c:
            if not c.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='celebrity_library_folders'").fetchone():
                return None  # no reservations yet; a dry run never creates the table
    return celebrity_library.ensure_folder(store, root, dd.ROOT_ID, cfg['category_roundups']['roundup_folder'], dry_run)


def canonical_target(store, cfg, series):
    """Read-only: the reserved Theme Collections folder and series folder, from config and their bound reservations."""
    root, _ = desktop.config_paths(cfg)
    library = root / celebrity_library.component(cfg['category_roundups']['roundup_folder'])
    folder = library / celebrity_library.component(series['folder'])
    with closing(store.connect()) as c:
        def bound(path, parent_id):
            row = c.execute('SELECT * FROM celebrity_library_folders WHERE path=?', (str(path),)).fetchone()
            require(row and row['status'] == 'bound' and row['parent_id'] == parent_id and row['remote_id'],
                    'Theme library folder is not a bound reservation: ' + path.name)
            require(not path.is_symlink() and path.is_dir() and path.stat().st_ino == row['inode']
                    and desktop.drive_id(path) == row['remote_id'], 'Theme library folder missing, moved or replaced')
            return row['remote_id']
        library_id = bound(library, dd.ROOT_ID)
        folder_id = bound(folder, library_id)
    return {'library_root_id': library_id, 'folder': folder, 'folder_id': folder_id}


def existing_copy(store, series, member, target):
    """Already mirrored exact bytes need no original: aging out never touches the copy."""
    with closing(store.connect()) as c:
        row = c.execute('SELECT t.* FROM desktop_slots s JOIN desktop_transfers t ON t.id=s.transfer_id WHERE s.job=? AND s.slot=?',
                        (library_job(series), library_slot(member))).fetchone()
    if not row:
        return None
    body = json.loads(row['body'])
    require(row['status'] in ('handed_to_drive', 'cloud_verified'), 'Library copy transfer is not a completed handoff')
    require(body.get('theme_library', {}).get('original', {}).get('sha256') == member['sha256'] and row['sha256'] == member['sha256'],
            'Library copy holds different bytes; theme-library-r1 never replaces a copy, reconcile first')
    require(target is not None, 'Library series folder identity unavailable for a recorded copy')
    marker = body.get('theme_library') or {}
    # A recorded copy counts only for the exact series, layout, edition and member that would write it now.
    require(marker.get('series_id') == series['id'] and marker.get('layout') == series['layout']
            and marker.get('index') == member['index'] and marker.get('original', {}).get('member_id') == member['member_id']
            and body.get('destination_name') == library_name(series, member, len(series['members'])),
            'Recorded library copy belongs to another layout, edition or member; enroll a new series id instead')
    path = Path(body['destination'])
    require(body['parent_id'] == target['folder_id'] and path.parent == target['folder'], 'Library copy destination moved; reconcile first')
    with closing(store.connect()) as c:
        marker = desktop.content_marker(c, row['id'])
    # Never downloads an online-only copy: its last exact-byte check vouches for it, or the series holds.
    require(body.get('remote_id') and desktop.delivered_copy_present(body, marker),
            'Library copy missing or changed; reconcile, never re-sent')
    return {'status': row['status'], 'transfer_id': row['id']}


# ---- write guards (called by desktop_delivery.write_file and recover) --------------------------

def _fresh_authority(store, body, live):
    marker = body.get('theme_library')
    require(isinstance(marker, dict) and marker.get('revision') == REVISION, 'Theme library marker missing')
    require(not any(body.get(k) for k in FOREIGN_MARKERS), 'Mixed theme library transfer protocols forbidden')
    cfg = read_config(store.root)
    require(enabled(cfg), 'Theme library or upload switch is off; nothing written')
    manifest, manifest_sha = load_manifest(store.root, cfg)
    require(manifest_sha == marker['manifest_sha256'], 'Theme library manifest changed before write')
    series, member = find_member(manifest, marker['series_id'], marker['index'])
    if live:
        from production_scope import require_carousel
        current = require_carousel(store.root, series['job'], purpose='theme library mirror')
        require(current['binding_sha256'] == series['binding_sha256'], 'Live carousel binding differs from enrollment')
    auth = original_authority(store, cfg, series, member)
    target = canonical_target(store, cfg, series)
    expected = build_body(manifest_sha, series, member, auth, target)
    # The canonical folder, path and parent come from config and bound reservations, never from the submitted body.
    require(expected == {k: body.get(k) for k in expected}, 'Theme library body differs from fresh canonical authority')
    return Path(expected['destination'])


def recheck_before_write(store, body, live=True):
    """Before reservation and again before the new file is opened: fresh canonical authority, destination still absent."""
    dest = _fresh_authority(store, body, live)
    require(not dest.exists() and not dest.is_symlink(), 'Theme library destination appeared before write')
    return True


def check_authority(store, body, fd):
    """Immediately before the copy: the exclusively created, still empty file is the canonical destination."""
    import os
    dest = _fresh_authority(store, body, True)  # live row and binding once more at the final boundary
    opened, named = os.fstat(fd), os.stat(dest, follow_symlinks=False)
    require(not dest.is_symlink() and (opened.st_dev, opened.st_ino) == (named.st_dev, named.st_ino) and opened.st_size == 0,
            'Theme library destination no longer identifies the newly created file')
    require(desktop.drive_id(dest.parent) == body['parent_id'], 'Theme library folder identity changed before copy')
    return True


def recover_check(store, body):
    """Read-only journal consistency before interrupted-transfer recovery acts."""
    marker = body.get('theme_library')
    require(isinstance(marker, dict) and marker.get('revision') == REVISION, 'Theme library marker missing')
    require(body.get('job') == JOB_PREFIX + str(marker.get('series_id')) and body.get('slot') == 'theme:%02d' % marker.get('index', -1),
            'Theme library job or slot differs from its marker')
    require(body.get('signature') == dd.digest(marker) and body.get('quality_pass_claimed') is False
            and isinstance(body.get('known_defects'), list)
            and defects_digest(body['known_defects']) == marker['original']['known_defects_sha256']
            and body.get('sha256') == marker['original']['sha256'] and body.get('previous') is None,
            'Theme library journal is inconsistent')


# ---- sync -------------------------------------------------------------------------------------

def notify(store, cfg, plans, label):
    import delivery_notifications
    delivery_notifications.notify_once(store, cfg, 'theme-library-upload:' + dd.digest([[p['job'], p['slot'], p['sha256']] for p in plans]),
                                      'Belle House · Upload starting', label + f' · {len(plans)} files. Google Drive will sync them.')


def sync_series(store, cfg, manifest_sha, series, dry_run):
    job = library_job(series)
    with closing(store.connect()) as c:
        require(not c.execute("SELECT 1 FROM desktop_transfers WHERE job=? AND status IN ('reserved','needs_attention')",
                              (job,)).fetchone(), 'Uncertain theme library transfer requires reconciliation')
        recorded = {r['slot'] for r in c.execute('SELECT slot FROM desktop_slots WHERE job=?', (job,))}
    pending = [m for m in series['members'] if library_slot(m) not in recorded]
    authorities = {}
    if pending:
        # Complete family: every unmirrored member and the live carousel row pass before any folder or file is made.
        from production_scope import require_carousel
        live = require_carousel(store.root, series['job'], purpose='theme library mirror')
        require(live['binding_sha256'] == series['binding_sha256'], 'Live carousel binding differs from enrollment')
        for member in pending:
            authorities[member['index']] = original_authority(store, cfg, series, member)
    parent = library_root(store, cfg, dry_run)
    folder = celebrity_library.ensure_folder(store, *parent, series['folder'], dry_run) if parent else None
    target = canonical_target(store, cfg, series) if folder else None
    require(not folder or (target['folder'], target['folder_id']) == tuple(folder), 'Theme library folder reservation differs')
    mirrored = {m['index']: existing_copy(store, series, m, target) for m in series['members'] if library_slot(m) in recorded}
    if not pending:
        return {'status': 'mirrored', 'files': len(mirrored), 'changed_files': 0}
    if target is None:
        require(dry_run, 'Theme library folder identity is not ready')
        return {'status': 'planned', 'changed_files': len(pending), 'folder': 'to_create'}
    bodies = [build_body(manifest_sha, series, m, authorities[m['index']], target) for m in pending]
    for body in bodies:
        require(not Path(body['destination']).exists() and not Path(body['destination']).is_symlink(),
                'Unrecorded theme library destination exists; reconcile first')
    if dry_run:
        return {'status': 'planned', 'changed_files': len(bodies), 'already_mirrored': len(mirrored)}
    notify(store, cfg, bodies, 'Theme Collections library')
    done = [desktop.write_file(store, body) for body in bodies]  # write_file re-derives the full authority per file
    return {'status': 'handed_to_drive', 'changed_files': len(done), 'transfers': done, 'already_mirrored': len(mirrored)}


def reconcile_library_ids(store):
    """desktop.reconcile_ids restricted to theme-library handoffs: other routes' receipts are never touched."""
    with closing(store.connect()) as c:
        rows = c.execute("SELECT * FROM desktop_transfers WHERE status='handed_to_drive' AND job LIKE ?", (JOB_PREFIX + '%',)).fetchall()
    for row in rows:
        body = json.loads(row['body'])
        if body.get('remote_id') or not body.get('theme_library'):
            continue
        path = Path(body['destination'])
        try:
            if path.is_symlink() or not path.is_file() or desktop.sha(path) != body['sha256']:
                continue
            body['remote_id'] = desktop.drive_id(path)
        except OSError:
            continue  # Drive has not assigned an ID yet; the copy stays unbound and its series holds
        with closing(store.connect()) as c, c:
            c.execute('UPDATE desktop_transfers SET body=?,updated=? WHERE id=? AND status=?',
                      (json.dumps(body), dd.stamp(), row['id'], 'handed_to_drive'))


def sync(store, dry_run=False):
    """Caller holds the desktop delivery lock. No Store.state(), QA replay, generation or deletion."""
    cfg = read_config(store.root)
    if not policy(cfg).get('enabled'):
        return {'status': 'disabled'}
    if not enabled(cfg):
        return {'status': 'switch_off'}
    with closing(store.connect()) as c:
        if c.execute("SELECT 1 FROM desktop_transfers WHERE status='reserved'").fetchone():
            return {'status': 'held', 'reason': 'An interrupted transfer awaits worker recovery'}
    manifest, manifest_sha = load_manifest(store.root, cfg)
    if not dry_run:
        reconcile_library_ids(store)  # event modes skip _tick's reconcile_ids; bind only this route's own handoffs
    results = {}
    for series in manifest['series']:
        try:
            results[series['id']] = sync_series(store, cfg, manifest_sha, series, dry_run)
        except (ValueError, OSError, KeyError, TypeError, sqlite3.Error) as exc:
            results[series['id']] = {'status': 'held', 'reason': str(exc) or type(exc).__name__}
    return {'status': 'planned' if dry_run else 'checked', 'revision': REVISION, 'manifest_sha256': manifest_sha,
            'series': results, 'quality_pass_claimed': False,
            'cloud_verification': 'Local handoff only; cloud readback is separate'}


# ---- proposal (read-only) ---------------------------------------------------------------------

def propose(store, cfg, specs, keep=None):
    """Pin the current slots of the named series from the live database; writes nothing.

    `keep` is the adopted manifest: its series are carried over byte-for-byte (they stay pinned to the
    originals they were copied from, even after those slots are replaced), and the new series are appended.
    """
    kept = []
    if keep is not None:
        validate_manifest(keep, store.root)
        kept = [copy.deepcopy(series) for series in keep['series']]
    kept_ids = {series['id'] for series in kept}
    require(len({spec['id'] for spec in specs}) == len(specs) and not kept_ids & {spec['id'] for spec in specs},
            'A new edition needs a new series id; adopted series are kept as they are')
    series_out = []
    with closing(store.connect()) as c:
        for spec in specs:
            job = spec['job']
            binding = cfg['production_scope']['carousels'][job]
            require('view_profile' not in binding, f'{job} is an exact view carousel, never a theme series')
            members = []
            for index, entry in enumerate(binding['members'], 1):
                slot = 'carousel-%02d:carousel-4x5' % index
                current = c.execute('SELECT t.* FROM desktop_slots s JOIN desktop_transfers t ON t.id=s.transfer_id WHERE s.job=? AND s.slot=?',
                                    (job, slot)).fetchone()
                require(current and current['status'] == 'cloud_verified', f'{job} {slot} has no cloud-verified current slot')
                from desktop_name_migration import effective_receipt
                body = json.loads(current['body'])
                receipt = effective_receipt(c, current['id'], body)  # pin the authenticated current name, not an obsolete one
                marker = body['source_carousel']
                require(marker.get('member_id') == entry['id'], f'{job} {slot} member differs')
                chain = pinned_json(store.root, marker.get('carousel_chain'), 'Carousel chain')
                members.append({'index': index, 'member_id': entry['id'], 'member_kind': entry['kind'], 'slot': slot,
                                'transfer_id': current['id'], 'sha256': current['sha256'], 'remote_id': receipt['remote_id'],
                                'parent_id': receipt['parent_id'], 'destination_name': receipt['destination_name'],
                                'source_carousel_digest': dd.digest(marker),
                                'known_defects_sha256': defects_digest(body['known_defects']),
                                'master_sha256': chain['master']['sha256']})
                pinned_provenance(store.root, body, {'job': job, 'binding_sha256': marker['binding_sha256']}, members[-1])
            bindings = {json.loads(c.execute('SELECT body FROM desktop_transfers WHERE id=?', (m['transfer_id'],)).fetchone()['body'])
                        ['source_carousel']['binding_sha256'] for m in members}
            require(len(bindings) == 1, f'{job} members carry different carousel bindings')
            profile = (theme_layouts.require_usable(spec['layout'], KIND, root=store.root).get('format') or {}).get('profile', DEFAULT_PROFILE)
            series_out.append({'id': spec['id'], 'job': job, 'date': job[:10], 'carousel_slug': binding['slug'],
                               'layout': spec['layout'], 'edition': spec['edition'], 'subject': spec['subject'], 'folder': spec['folder'],
                               **({'source_profile': profile} if profile != DEFAULT_PROFILE else {}),
                               'binding_sha256': bindings.pop(), 'binding_digest': dd.digest(binding), 'members': members})
    manifest = {'revision': MANIFEST_REVISION, 'series': kept + series_out}
    validate_manifest(manifest, store.root)
    return manifest


def main():
    from dashboard import Store
    parser = argparse.ArgumentParser(description='Read-only theme library helpers; delivery runs only through desktop_delivery.py theme-library')
    sub = parser.add_subparsers(dest='command', required=True)
    p = sub.add_parser('propose', help='Pin current slots of the series in a spec file; prints the manifest')
    p.add_argument('--spec', required=True)
    p.add_argument('--keep', help='Adopted manifest whose series are kept verbatim; the spec adds new series (editions)')
    sub.add_parser('validate', help='Validate the configured manifest')
    args = parser.parse_args()
    store = Store()
    cfg = read_config(store.root)
    if args.command == 'propose':
        keep = json.loads(Path(args.keep).read_text()) if args.keep else None
        print(json.dumps(propose(store, cfg, json.loads(Path(args.spec).read_text())['series'], keep=keep), indent=2, ensure_ascii=False))
    else:
        manifest, sha = load_manifest(store.root, cfg)
        print(json.dumps({'status': 'valid', 'manifest_sha256': sha, 'series': [s['id'] for s in manifest['series']]}))


if __name__ == '__main__':
    main()

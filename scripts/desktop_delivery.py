#!/usr/bin/env python3
"""Deterministic delivery through the signed-in Google Drive desktop app.

Workflow completion publishes explicitly enrolled posting dates today..today+7
(local date, any hour); each later date gets one saved event and one LaunchOnlyOnce
launchd wake at posting_date-7 09:00. No polling, generation, retry or connector upload.
Local handoff is NOT a claim of remote upload verification.
"""
import argparse
import fcntl
import hashlib
import json
import os
import plistlib
import re
import secrets
import shutil
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path
import automation_policy
import drive_delivery as dd
import delivery_schedule
import delivery_notifications
from folder_names import folder_names, perfume_folder_name, product_folder_name

ITEM_ID='com.google.drivefs.item-id#S'
LABEL='com.quentin.belle-house-delivery'


def sha(path):
    h=hashlib.sha256()
    with Path(path).open('rb') as f:
        for block in iter(lambda:f.read(1024*1024),b''):h.update(block)
    return h.hexdigest()


def drive_id(path):
    try:
        return subprocess.check_output(['/usr/bin/xattr','-p',ITEM_ID,str(path)],stderr=subprocess.DEVNULL,timeout=15).decode().strip('\x00\n')
    except (subprocess.CalledProcessError,subprocess.TimeoutExpired) as exc:
        raise OSError('Google Drive file identity unavailable: '+str(path)) from exc


def uploads_enabled(cfg):
    """Both the global master switch and the worker switch must be on."""
    return cfg.get('automatic_upload_enabled') is True and bool(cfg.get('desktop_delivery',{}).get('enabled'))


def init(c):
    delivery_schedule.init(c)
    from desktop_name_migration import init as init_names
    init_names(c)
    from historical_logo_corrections import init as init_logo_corrections
    init_logo_corrections(c)
    c.executescript('''CREATE TABLE IF NOT EXISTS desktop_transfers(
      id TEXT PRIMARY KEY,job TEXT,slot TEXT,sha256 TEXT,signature TEXT,status TEXT,body TEXT,updated TEXT);
      CREATE TABLE IF NOT EXISTS desktop_slots(job TEXT,slot TEXT,transfer_id TEXT,PRIMARY KEY(job,slot));
      CREATE TABLE IF NOT EXISTS desktop_content_markers(transfer_id TEXT PRIMARY KEY,sha256 TEXT,mtime REAL,verified_at TEXT,basis TEXT);''')


def save_status(root,body):
    p=root/'data/state/desktop-delivery-status.json';p.parent.mkdir(parents=True,exist_ok=True)
    tmp=p.with_suffix('.tmp');tmp.write_text(json.dumps({'checked_at':dd.stamp(),**body},indent=2));tmp.replace(p)


def config_paths(cfg):
    d=cfg['desktop_delivery'];account=Path(d['account_root'])
    if account.name!='GoogleDrive-'+dd.EMAIL:raise ValueError('Personal Google Drive desktop account required')
    root=Path(d['delivery_root']);source=Path(d['source_workbook'])
    for p in (root,source):
        if not p.resolve().is_relative_to(account.resolve()):raise ValueError('Path leaves the personal Drive mount')
    if drive_id(root)!=dd.ROOT_ID:raise ValueError('Delivery root ID does not match Belle House')
    if drive_id(source)!=cfg['source_file_id']:raise ValueError('Source workbook ID changed')
    return root,source


def destination(job,cfg,id_reader=drive_id):
    from weekly_drive_retention import deny_job
    deny_job(cfg, job)
    d=cfg['desktop_delivery'];root=Path(d['delivery_root']);account=Path(d['account_root']).resolve()
    if not root.resolve().is_relative_to(account) or id_reader(root)!=dd.ROOT_ID:
        raise ValueError('Wrong Drive mount/root')
    route=job.get('route') or {}
    if route.get('level')=='source_editorial':
        # AGENTS r126: exact job, the binding current_job validated and the deterministic topic leaf.
        from source_editorial import leaf_name
        if (route.get('job')!=job['id'] or not job.get('editorial_binding_sha256')
                or route.get('binding_sha256')!=job['editorial_binding_sha256']):
            raise ValueError('Source editorial route is bound to another job or binding')
        leaf=leaf_name(job)
        if route.get('folder_name')!=leaf:raise ValueError('Source editorial leaf name differs')
        names=folder_names(datetime.fromisoformat(job['date']).date())+[leaf]
    elif route.get('level')=='source_carousel':
        # source-product-carousel-r1: exact job, the binding current_job validated and the deterministic topic leaf.
        from source_carousel import leaf_name as carousel_leaf
        if (route.get('job')!=job['id'] or not job.get('carousel_binding_sha256')
                or route.get('binding_sha256')!=job['carousel_binding_sha256']):
            raise ValueError('Source carousel route is bound to another job or binding')
        leaf=carousel_leaf(job,companion='carousel_route_key' in job)  # r144 proposal: companion leaf name
        if route.get('folder_name')!=leaf:raise ValueError('Source carousel leaf name differs')
        names=folder_names(datetime.fromisoformat(job['date']).date())+[leaf]
    else:
        if job.get('product_type') in ('handbag', 'jewelry'):
            if route.get('level') != 'product' or route.get('product_type') != job['product_type']:
                raise ValueError('Verified handbag product folder route is required')
        elif route.get('level')!='perfume':raise ValueError('Perfume folder route is required')
        names=folder_names(datetime.fromisoformat(job['date']).date())+[product_folder_name(job,route.get('product_name'))]
    # r144 proposal: a companion carousel's chain lives under its own route key, beside the job's product chain.
    chain=d.get('verified_chains',{}).get(job['carousel_route_key'] if route.get('level')=='source_carousel' and 'carousel_route_key' in job else job['id'])
    if not chain or len(chain)!=5:raise ValueError('Five-level destination chain is not bound; prepare this route first')
    here=root
    for name,expected in zip(names,chain):
        if expected['name']!=name:raise ValueError('Destination name differs from the saved route')
        here=here/name
        if here.is_symlink() or not here.resolve().is_relative_to(root.resolve()) or not here.is_dir() or id_reader(here)!=expected['id']:
            raise ValueError(f'Destination missing, moved or renamed: {here}')
    if chain[-1]['id']!=route['id'] or chain[-2]['id']!=route['parent_id']:raise ValueError('Destination route changed')
    return here


def accepted(store,job):
    if job.get('output_archive'):return False  # historical delivery, restore before rework
    cfg=store.inputs()[1]
    with store.connect() as c:
        return dd.scope_current(c,job) and ((bool(dd.fallback_grant(job,cfg)) and dd.fallback_scope_current(c,job)) or
            (dd.qa_ready(job) and (automation_policy.current(c,cfg,job) or job.get('approval_current') or dd.chat_authorized(c,job))))



def bulk_correction_grant(job, cfg, at=None):
    """One attended batch exception, exact signatures only; timing remains independent."""
    at = at or datetime.now(timezone.utc)
    for grant in (cfg.get('desktop_delivery') or {}).get('bulk_correction_exceptions', []):
        if not isinstance(grant, dict):continue
        try:expires = datetime.fromisoformat(grant.get('expires_at', ''))
        except (ValueError, TypeError):continue
        if (expires.tzinfo is not None and at < expires and grant.get('id')
                and isinstance(grant.get('basis'), str) and grant['basis'].strip()
                and isinstance(grant.get('review_signatures'), dict)
                and grant['review_signatures'].get(job['id']) == job['review_signature']):
            return grant
    return None


def historical_same_category_replacement(store, job, evidence, snapshot, old, transfer_id):
    """Bind a distinct sourced product to the exact discarded predecessor context."""
    from contextlib import closing
    from product_types import product_type, validate_product_identity
    try:
        with closing(store.connect()) as c:
            row = c.execute('SELECT t.*,s.slot AS current_slot FROM desktop_transfers t '
                            'JOIN desktop_slots s ON s.transfer_id=t.id AND s.job=t.job '
                            'WHERE t.id=? AND t.job=?', (transfer_id, job['id'])).fetchone()
        if (not row or row['status'] != 'cloud_verified' or json.loads(row['body']) != old
                or row['job'] != old.get('job') or row['slot'] != old.get('slot')
                or row['sha256'] != old.get('sha256') or row['current_slot'] != old.get('slot')):
            return False
        replacement = evidence.get('historical_product_replacement')
        descriptor = replacement.get('review') if isinstance(replacement, dict) else None
        if not isinstance(descriptor, dict) or set(descriptor) != {'path', 'sha256'}:
            return False
        path = store.root / descriptor['path']
        if (path.is_symlink() or not path.resolve().is_relative_to(store.root.resolve())
                or not path.is_file() or sha(path) != descriptor['sha256']):
            return False
        previous = json.loads(path.read_text())
        category = product_type(evidence)
        source = evidence['source_binding']; prior_source = previous['source_binding']
        if (product_type(previous) != category or prior_source.get('job') != snapshot.get('id')
                or snapshot.get('id') != job['id']
                or prior_source.get('source_row') != snapshot.get('source_row')
                or source.get('source_row') != prior_source.get('source_row')
                or job.get('source_row') != source.get('source_row')
                or prior_source.get('brief_revision') != snapshot.get('brief_revision')
                or prior_source.get('source_sha256') != snapshot.get('source_snapshot_sha256')
                or source.get('source_sha256') == prior_source.get('source_sha256')
                or source.get('source_file_id') != prior_source.get('source_file_id')
                or previous.get('product_name') != snapshot.get('selected_product')
                or not previous.get('product_name')):
            return False
        normalize = lambda value: ' '.join(value.split()).casefold()
        old_identity = previous[category + '_identity']; new_identity = evidence[category + '_identity']
        validate_product_identity(old_identity, store.root)
        validate_product_identity(new_identity, store.root)
        signature = lambda identity: tuple(normalize(identity['identity'][key]['value'])
                                           for key in ('brand', 'model', 'variant'))
        if (normalize(previous['product_name']) == normalize(evidence['product_name'])
                or signature(old_identity) == signature(new_identity)
                or store.draft_context(snapshot, previous) != old.get('context')):
            return False
        return True
    except (ValueError, OSError, KeyError, TypeError):
        return False


def authenticated_product_replacement(store, job, asset, old, transfer_id):
    """A new scheduled product leaf never inherits an old product's file ID."""
    import image_request
    import output_archive
    from product_types import product_type
    evidence = store.evidence(job['id'])
    route = job.get('route') or {}
    source = evidence.get('source_binding') or {}
    category = product_type(evidence)
    if (category not in ('handbag', 'jewelry') or job.get('product_type') != category or route.get('level') != 'product'
            or route.get('product_type') != category or route.get('product_name') != evidence.get('product_name')
            or not route.get('verified_at') or not route.get('verification_basis') or not route.get('parent_id')
            or not route.get('id') or route['id'] == old.get('parent_id')
            or not job.get('brief_revision') or route.get('source_revision') != job['brief_revision']
            or source.get('job') != job['id'] or source.get('brief_revision') != job['brief_revision']
            or not source.get('source_sha256') or not source.get('source_file_id') or not source.get('source_row')):
        return False
    historical = output_archive.record(store, job['id']) or {}
    snapshot = historical.get('snapshot') or {}
    if (historical.get('mode') != 'final_outputs_only' or historical.get('status') != 'removed'
            or transfer_id not in historical.get('final_transfer_ids', [])
            or snapshot.get('brief_revision') == job['brief_revision']
            or snapshot.get('product') == evidence.get('product_name')):
        return False
    if (product_type(snapshot) == category
            and not historical_same_category_replacement(store, job, evidence, snapshot, old, transfer_id)):
        return False
    current = next((a for a in evidence.get('assets', []) if a.get('asset_id') == asset.get('asset_id')
                    and a.get('path') == asset.get('path')), None)
    if (not current or current.get('sha256') != asset['file']['sha256']
            or not current.get('generation_binding') or not current.get('master_sha256')):
        return False
    chain = image_request.verify_chain(current.get('generation_binding'), root=store.root,
                                       expected_master_sha256=current.get('master_sha256'))
    contract = chain['contract']
    return (chain['job'] == job['id'] and product_type(contract) == category
            and contract.get('product') == evidence.get('product_name')
            and contract.get(category + '_identity') == evidence.get(category + '_identity')
            and (contract.get('source_binding') or contract.get('source_schedule_binding')) == source)


def old_slot(c,job,asset,library=False,store=None):
    from scent_card_retirement import retired_slot
    alias=dd.legacy_notes_delivery(asset)
    if alias and library:raise ValueError('Legacy scent-card alias cannot target a library')
    slot=('library:' if library else '')+dd.asset_slot(asset)
    row=c.execute('SELECT t.* FROM desktop_slots s JOIN desktop_transfers t ON t.id=s.transfer_id WHERE s.job=? AND s.slot=?',(job['id'],slot)).fetchone()
    if row:
        if row['status'] not in ('handed_to_drive','cloud_verified'):raise ValueError('Prior desktop transfer needs reconciliation')
        body=json.loads(row['body'])
        if not library and body.get('parent_id') != job.get('route', {}).get('id'):
            if not alias and store and authenticated_product_replacement(store, job, asset, body, row['id']):
                return None
            raise ValueError('Scheduled product route changed; prior file identity requires reconciliation')
    # A proven new product leaf has no legacy perfume file to retire or reuse.
    # Every ordinary same-parent/connector path retains its retirement checks.
    retired = retired_slot(c,job,asset) if not library else False
    if row:
        if alias:
            from desktop_name_migration import alias_name_matches
            if (any(body.get(k)!=alias[k] for k in ('slot','asset_id','remote_id','parent_id'))
                    or not alias_name_matches(c,body,alias)):
                raise ValueError('Legacy scent-card alias does not match the existing desktop receipt')
            if body.get('job')!=job['id'] or alias['parent_id']!=job.get('route',{}).get('id'):
                raise ValueError('Legacy scent-card alias destination changed')
            competing=c.execute('SELECT 1 FROM desktop_slots WHERE job=? AND slot=?',
                (job['id'],'notes:square:with-scent-photo')).fetchone()
            if competing:raise ValueError('Competing scent-photo delivery slot requires reconciliation')
        from desktop_name_migration import effective_receipt
        return effective_receipt(c,row['id'],body)
    if retired:return None # Never revive a retired connector receipt or old file ID.
    if alias:raise ValueError('Legacy scent-card alias requires an existing desktop receipt')
    if library:return None # Never reuse the scheduled copy's receipt or file ID.
    previous=dd.replacement_for(c,job['id'],asset,job['route']['id'])
    if previous:
        body=previous[1]
        return {'destination_name':body['filename'],'sha256':body['sha256'],'remote_id':body['remote_id'],'legacy_transfer_id':previous[0]}
    return None



def readable_filename(asset, suffix):
    if asset.get('role')=='editorial':
        # AGENTS r126: the one source-bound square graphic.
        slug=asset.get('slug')
        if (asset.get('export_profile')!='square' or suffix.lower()!='.png' or not isinstance(slug,str)
                or not re.fullmatch(r'[a-z0-9]+(?:-[a-z0-9]+)*',slug)):
            raise ValueError('Invalid source editorial filename')
        return '01-'+slug+' - '+format_label('square')+'.png'
    if isinstance(asset.get('role'),str) and asset['role'].startswith('carousel-'):
        # source-product-carousel-r1: one numbered 1080x1350 slide per member; the AGENTS r147 proposal square
        # re-render (carousel-1x1, 1080x1080) is named for its actual format under the same stable slot.
        slug=asset.get('slug');labels={'carousel-4x5':'Portrait - 4x5','carousel-1x1':'Square - 1x1'}
        if (not re.fullmatch(r'carousel-(0[1-9]|10)',asset['role']) or asset.get('export_profile') not in labels
                or suffix.lower()!='.png' or not isinstance(slug,str) or not re.fullmatch(r'[a-z0-9]+(?:-[a-z0-9]+)*',slug)):
            raise ValueError('Invalid source carousel filename')
        return asset['role'][len('carousel-'):]+'-'+slug+' - '+labels[asset['export_profile']]+'.png'
    alias=dd.legacy_notes_delivery(asset)
    if alias and asset.get('delivery_naming_revision') != 'five-photos-r1':
        if suffix.lower()!='.png':raise ValueError('Legacy scent-card alias requires PNG output')
        return alias['destination_name']
    roles={'hero':'01-context','detail':'02-scent-studio','extra':'03-scent-photo','studio_alt':'03b-studio-alternative',
           'notes':'04-scent-list','celebrity':'05-celebrity','video':'06-video','story':'07-still-story'}
    if asset.get('delivery_naming_revision') == 'five-photos-r1':
        from photo_set import workflow_fields
        if asset.get('product_type') in ('handbag', 'jewelry') and not workflow_fields(asset):
            raise ValueError('Five-photo naming applies only to perfumes unless enrolled in the next all-item workflow')
        roles.update(hero='01-context', detail='02-studio', extra='03-studio',
                     studio_alt='04-studio-with-box', studio_fifth='05-studio-no-box',
                     notes='06-scent-list', celebrity='07-celebrity', video='08-video', story='09-still-story')
        fourth_gate=asset.get('fourth_closed_box_gate') or {}
        if (asset.get('role')=='studio_alt' and fourth_gate.get('ok') is True
                and fourth_gate.get('packaging_mode')=='box_free_fallback'):
            roles['studio_alt']='04-studio-no-box'
    if asset.get('product_type') in ('handbag', 'jewelry'):
        roles.update(detail='02-product-studio', extra='03-product-photo', notes='04-product-details')
        if asset.get('role') == 'notes' and asset.get('card_kind') != 'product_details':
            raise ValueError('Handbag notes role requires verified product-details content')
    from photo_set import workflow_fields
    if workflow_fields(asset):
        roles.update(hero='01-context', detail='02-studio', extra='03-studio',
                     studio_alt='04-studio', studio_fifth='05-studio',
                     notes='06-scent-list', celebrity='07-celebrity', video='08-video', story='09-still-story')
        # First-try exports keep generation role `studio`; it names the same 02 slot as `detail`.
        roles['studio']=roles['detail']
        if asset.get('product_type') in ('handbag', 'jewelry'):
            if asset['role']=='notes':raise ValueError('List cards remain perfume-only')
            roles.update(celebrity='06-celebrity', video='07-video', story='08-still-story')
    from collection_reuse import ELEMENTS
    roles.update({'collection-'+name:f'{i+1:02d}-element-'+name for i,name in enumerate(ELEMENTS)})
    role=asset['role'];profile=asset.get('export_profile',role)
    if role not in roles or not re.fullmatch(r'[a-z0-9-]+',profile):raise ValueError('Invalid role/format filename')
    dd.asset_slot(asset)  # Validate variant before it becomes a path component.
    variant='-with-'+asset['photo_variant'] if asset.get('photo_variant') else ''
    if asset.get('scent_card_design') == dd.SURROUND:
        variant=' - Layout 2'+variant
    if asset.get('notes_product'):variant='-'+asset['notes_product']+variant
    if asset.get('card_kind') == 'product_details' and asset.get('product_key'):
        variant='-'+asset['product_key']+variant
    return roles[role]+variant+' - '+format_label(profile)+suffix.lower()

def format_label(profile):
    labels={'collage-left':'Facebook - Collage left - 2x3','collage-wide':'Facebook - Collage top - 2x1','square':'Square - 1x1','feed':'Portrait - 3x4','feed-4x5':'Portrait - 4x5','story':'Story - 9x16','landscape':'Landscape - 16x9'}
    return labels.get(profile,profile)


def plan_file(store,j,a,dest,library=False,parent_id=None,filename=None,seasonal_authority=None,first_try_authority=None):
    if a.get('role')=='seasonal' or j['id']=='2026-10-16-evening##seasonal-graphic' or seasonal_authority is not None:
        from desktop_seasonal_graphic import authorize_plan
        filename=authorize_plan(store,j,a,dest,seasonal_authority)
    from weekly_drive_retention import deny_path
    deny_path(store.inputs()[1], dest)
    from campaign_file_holds import require_allowed
    require_allowed(store.root,store.inputs()[1],j['id'],a['file']['sha256'])
    from obsolete_schedule_archive import deny_archived_target
    deny_archived_target(store.root, dest)
    if first_try_authority:
        from first_try_delivery import authorize_plan
        authorize_plan(store,j,a,first_try_authority)
        if 'source_editorial' in a and ('cloud_derived_half_card' in a or 'cloud_derived_ordinary' in a):
            raise ValueError('Editorial transfer must not carry cloud-derived markers')
        if 'source_carousel' in a and any(k in a for k in ('cloud_derived_half_card','cloud_derived_ordinary','source_editorial')):
            raise ValueError('Carousel transfer must not carry cloud-derived or editorial markers')
    if dd.is_square_card(a) and not first_try_authority:
        from scent_card_variants import verify_card_asset
        verify_card_asset(store.root,a,job_id=j['id'])
    if library and (a['role']!='celebrity' or not parent_id):raise ValueError('Invalid celebrity library target')
    if filename and seasonal_authority is None and (not library or Path(filename).name!=filename or '/' in filename or '\\' in filename):raise ValueError('Invalid library filename')
    slot=('library:' if library else '')+dd.asset_slot(a)
    with store.connect() as c:
        old=old_slot(c,j,a,library=library,store=store)
        pending=c.execute("SELECT id FROM desktop_transfers WHERE job=? AND status IN ('reserved','needs_attention')",(j['id'],)).fetchone()
        if pending:raise ValueError('Unfinished local transfer; inspect it before continuing')
    source=(store.root/a['path']).resolve()
    if not source.is_relative_to((store.root/'outputs').resolve()) or source.suffix.lower() not in ('.png','.jpg','.jpeg','.mp4'):
        raise ValueError('Only current finished image/video exports may leave the project')
    # A delivered export cleanup removed locally may only be a no-op here: its record must name exactly these bytes, the
    # unchanged Drive destination below proves them, and any write that would need the source still requires it locally.
    removed=not os.path.lexists(source)
    if removed:
        import delivered_bytes
        kept=delivered_bytes.record(store.root,source)
        if kept is None or (kept.get('member') or {}).get('sha256')!=a['file']['sha256']:raise ValueError('Source export missing')
    elif sha(source)!=a['file']['sha256']:raise ValueError('Source export changed')
    naming=store.inputs()[1].get('desktop_delivery',{}).get('readable_filenames',False)
    naming_asset={**a,'delivery_naming_revision':old['delivery_naming_revision']} if old and old.get('delivery_naming_revision') else a
    desired=filename or (readable_filename(naming_asset,source.suffix) if naming else None)
    rename_from=None
    if old:
        if library and (old.get('parent_id')!=parent_id or Path(old['destination']).parent!=dest):
            raise ValueError('Celebrity library route changed')
        path=dest/old['destination_name']
        if path.is_symlink() or not path.is_file():raise ValueError('Previously delivered file missing; no duplicate will be created')
        remote=drive_id(path)
        if old.get('remote_id') and remote!=old['remote_id']:raise ValueError('Existing file ID changed')
        if not old.get('remote_id'):raise ValueError('Prior new file has no recorded Drive ID yet')
        if sha(path)!=old['sha256']:raise ValueError('Existing Drive bytes changed outside this workflow')
        name=desired or old['destination_name']
        if old['sha256']==a['file']['sha256'] and name==old['destination_name']:return None
        if removed:raise ValueError('Delivered export was removed locally; restore it (cleanup_restore.py) before any rename or rewrite')
        if name!=old['destination_name']:
            rename_from=str(path);path=dest/name
            if path.exists():raise ValueError('Readable filename already exists; do not overwrite or duplicate')
    else:
        if removed:raise ValueError('Delivered export was removed locally; restore it (cleanup_restore.py) before a new write')
        slug=re.sub(r'[^a-z0-9]+','-',j['product'].lower()).strip('-')
        name=desired or f"{j['date']}_{j['slot']}_{slug}_{a['role']}_{a.get('export_profile',a['role'])}{source.suffix.lower()}"
        path=dest/name;remote=None
        if path.exists():raise ValueError('Unrecorded destination file exists; reconcile instead of duplicating')
    from historical_logo_corrections import deny_superseded
    with store.connect() as c:deny_superseded(c,remote,a['file']['sha256'])
    fallback=dd.fallback_grant(j,store.inputs()[1])
    # A partial batch records what it is NOT: the roles still pending and excluded candidates.
    partial={'partial_release':{**({'scope':j['delivery_partial_scope'],'policy_revision':j.get('delivery_partial_revision'),'coverage':j.get('delivery_coverage')} if j.get('delivery_partial_scope') else {}),'pending_roles':j.get('delivery_pending_roles',[]),
        'excluded':[{k:x.get(k) for k in ('asset_id','sha256','reasons')} for x in j.get('delivery_excluded',[])]}} if j.get('delivery_partial') else {}
    return {'job':j['id'],'asset_id':a['asset_id'],'slot':slot,'sha256':a['file']['sha256'],**partial,
        **({'first_try_delivery':first_try_authority,'quality_pass_claimed':False,'known_defects':a.get('known_defects',[])} if first_try_authority else {}),
        **({'cloud_derived_half_card':a['cloud_derived_half_card']} if first_try_authority and a.get('cloud_derived_half_card') else {}),
        **({'cloud_derived_ordinary':a['cloud_derived_ordinary']} if first_try_authority and a.get('cloud_derived_ordinary') else {}),
        **({'source_editorial':a['source_editorial']} if first_try_authority and a.get('source_editorial') is not None else {}),
        **({'source_carousel':a['source_carousel']} if first_try_authority and a.get('source_carousel') is not None else {}),
        **({'delivery_naming_revision':naming_asset['delivery_naming_revision']} if naming_asset.get('delivery_naming_revision') else {}),
        **({'name_migration_id':old['name_migration_id']} if old and old.get('name_migration_id') else {}),
        'palette_qa':a.get('palette_qa_gate') if a.get('palette_qa_required') else None,
        'bottle_scale_qa':a.get('bottle_scale_qa_gate') if a.get('bottle_scale_qa_required') else None,
        'visual_qa_advisory':({'authorization_basis':a['visual_qa_advisory']['authorization_basis'], 'qa_status':a.get('qa',{}).get('status','missing'), 'qa':a.get('qa'), 'observed_gate':a.get('image_qa_gate')} if a.get('visual_qa_advisory') else None),
        'fallback_acceptance':({'grant':fallback['id'],'basis':fallback['basis'],'known_defects':a.get('qa',{}).get('known_defects',[])} if fallback else None),
        'signature':j['review_signature'],'context':j['review_context'],'source':str(source),'destination':str(path),
        'destination_name':name,'rename_from':rename_from,'parent_id':parent_id if library else j['route']['id'],'remote_id':remote,'previous':old,'bytes':source.stat().st_size,
        # first-try only: the schedule version this delivery was made from (verified row moves); other routes freeze
        # and compare their plan bodies exactly, so their shape stays unchanged
        **({'source_sha256':j.get('source_sha256')} if first_try_authority else {})}


def set_phase(store,token,body,phase,**extra):
    """Persist progress before each destination change so an interrupted run can be recovered."""
    body.update(phase=phase,**extra)
    with store.connect() as c:
        c.execute('UPDATE desktop_transfers SET body=?,updated=? WHERE id=?',(json.dumps(body),dd.stamp(),token))


def recover(store,token):
    """Inspect an interrupted or failed transfer without retrying it.

    A torn in-place replacement is restored from the verified backup into the same
    file (same inode and Drive ID). Every outcome stays needs_attention for review;
    Drive may already have synced intermediate bytes.
    """
    with store.connect() as c:
        row=c.execute('SELECT * FROM desktop_transfers WHERE id=?',(token,)).fetchone()
    if not row or row['status'] not in ('reserved','needs_attention'):return None
    body=json.loads(row['body'])
    if body.get('recovery'):return body['recovery']
    # AGENTS r126: an editorial transfer's exact provenance is checked before any phase logic;
    # on failure nothing is restored. Ordinary bodies never reach this check.
    # source-product-carousel-r1: a carousel transfer (marker or carousel- slot) gets its own exact check first.
    carousel='source_carousel' in body or str(body.get('slot') or '').startswith('carousel-')
    editorial=not carousel and ('source_editorial' in body or body.get('slot')=='editorial:square')
    editorial_error=None
    scope_error=None
    theme_error=None
    if 'theme_library' in body or str(body.get('job') or '').startswith('theme-library:'):
        # theme-library-r1: an inconsistent journal restores nothing and is left for review.
        try:
            from theme_library import recover_check as theme_recover_check
            theme_recover_check(store,body)
        except (OSError,ValueError,KeyError,TypeError) as exc:
            theme_error=str(exc) or type(exc).__name__
    if 'celebrity_only_scope' in body:
        # current-celebrity-only-r1: an inconsistent journal marker restores nothing and is left for review.
        try:
            from celebrity_delivery_scope import recover_check
            recover_check(store,body)
        except (OSError,ValueError,KeyError,TypeError) as exc:
            scope_error=str(exc) or type(exc).__name__
    if carousel:
        try:
            from first_try_delivery import recover_carousel_check
            recover_carousel_check(store,body)
        except (OSError,ValueError,KeyError,TypeError) as exc:
            editorial_error='carousel: '+(str(exc) or type(exc).__name__)
    if editorial:
        try:
            from first_try_delivery import recover_editorial_check
            recover_editorial_check(store,body)
        except (OSError,ValueError,KeyError,TypeError) as exc:
            editorial_error=str(exc) or type(exc).__name__
    dest=Path(body['destination']);phase=body.get('phase','reserved');previous=body.get('previous')
    backup=store.root/'data/state/desktop-staging'/token/'previous-content'
    result={'checked_at':dd.stamp(),'phase':phase}
    try:
        if scope_error is not None:
            result.update(outcome='celebrity_scope_provenance_failed_left_for_review',error=scope_error)
        elif theme_error is not None:
            result.update(outcome='theme_library_provenance_failed_left_for_review',error=theme_error)
        elif editorial_error is not None:
            result.update(outcome=('carousel_provenance_failed_left_for_review' if carousel else
                                   'editorial_provenance_failed_left_for_review'),error=editorial_error)
        elif phase=='reserved':
            result['outcome']='no_destination_change'
        elif phase in ('renaming','renamed'):
            result['outcome']='rename_interrupted_needs_review'
        elif dest.is_symlink() or not dest.is_file():
            result['outcome']='destination_missing'
        else:
            current=sha(dest)
            if current==body['sha256']:
                result['outcome']='write_completed_receipt_missing'
            elif previous and current==previous['sha256']:
                result['outcome']='destination_unchanged'
            elif not previous:
                result['outcome']='partial_new_file_left_for_review'
            elif (body.get('dest_inode')!=dest.stat().st_ino or drive_id(dest)!=body['remote_id']
                  or not backup.is_file() or sha(backup)!=previous['sha256']):
                result['outcome']='torn_file_identity_or_backup_mismatch_not_restored'
            elif not uploads_enabled(store.inputs()[1]):
                result['outcome']='upload_switch_off_not_restored'
            else:
                from weekly_drive_retention import deny_path
                deny_path(store.inputs()[1], dest)
                old_bytes=backup.read_bytes()
                if hashlib.sha256(old_bytes).hexdigest()!=previous['sha256']:raise ValueError('Backup changed')
                # Open once; prove identity and the torn content through this descriptor, then
                # restore through the same descriptor, so nothing unverified is overwritten.
                with os.fdopen(os.open(dest,os.O_RDWR|os.O_NOFOLLOW),'r+b') as f:
                    st=os.fstat(f.fileno())
                    if st.st_ino!=body['dest_inode'] or os.stat(dest).st_ino!=st.st_ino or drive_id(dest)!=body['remote_id']:
                        result['outcome']='torn_file_identity_or_backup_mismatch_not_restored'
                    else:
                        seen=f.read()
                        if not torn_by_this_write(seen,snapshot_bytes(store,token,body),old_bytes):
                            # Unexpected bytes our interrupted write cannot explain (e.g. a manual edit).
                            result['outcome']='unexplained_destination_bytes_left_for_review'
                        elif not uploads_enabled(store.inputs()[1]):
                            result['outcome']='upload_switch_off_not_restored'
                        elif (os.fstat(f.fileno()).st_mtime_ns,os.fstat(f.fileno()).st_size)!=(st.st_mtime_ns,st.st_size):
                            # Last check before writing: any change since the bytes were read wins.
                            result['outcome']='destination_changed_during_check_left_for_review'
                        else:
                            f.seek(0);f.write(old_bytes);f.truncate();f.flush();os.fsync(f.fileno())
                            result['outcome']='restored_previous'
                if result['outcome']=='restored_previous' and sha(dest)!=previous['sha256']:result['outcome']='restore_failed'
    except (OSError,ValueError) as exc:
        result.update(outcome='recovery_error',error=str(exc))
    body['recovery']=result
    with store.connect() as c:
        c.execute("UPDATE desktop_transfers SET status='needs_attention',body=?,updated=? WHERE id=?",(json.dumps(body),dd.stamp(),token))
    return result


def snapshot_bytes(store,token,body):
    frozen=store.root/'data/state/desktop-staging'/token/'content'
    data=frozen.read_bytes() if frozen.is_file() else None
    return data if data is not None and hashlib.sha256(data).hexdigest()==body['sha256'] else None


def torn_by_this_write(current,new,old):
    """True only if `current` is exactly what an interrupted in-place copy of `new` over `old` leaves.

    The copy writes sequentially without truncating first, so a torn file is new[:k] + old[k:].
    """
    if new is None:return False
    k=0;limit=min(len(current),len(new))
    while k<limit and current[k]==new[k]:k+=1
    return k>0 and current==new[:k]+old[k:]


def recover_interrupted(store):
    """Called at tick start under the delivery lock: any reserved row belongs to a dead run."""
    with store.connect() as c:
        tokens=[r['id'] for r in c.execute("SELECT id FROM desktop_transfers WHERE status='reserved'").fetchall()]
    return {t:recover(store,t) for t in tokens}


def write_file(store,body):
    if body.get('first_try_delivery'):
        from first_try_delivery import recheck_before_write
        recheck_before_write(store,body)
    if 'celebrity_only_scope' in body:
        # current-celebrity-only-r1: the exact five-card scope re-derives from fresh state, or nothing is written.
        from celebrity_delivery_scope import recheck_before_write as recheck_celebrity_scope
        recheck_celebrity_scope(store,body)
    if 'theme_library' in body or str(body.get('job') or '').startswith('theme-library:'):
        # theme-library-r1: fresh manifest, original receipt and mount bytes, or nothing is written.
        from theme_library import recheck_before_write as recheck_theme_library
        recheck_theme_library(store,body)
    from desktop_seasonal_graphic import guard_write
    guard_write(store,body)
    from desktop_generated_master import guard_write as guard_generated
    guard_generated(store,body)
    if body.get('retained_final_replacement'):
        from desktop_retained_final_replacements import authorize_write as authorize_retained
        authorize_retained(store,body)
    from campaign_file_holds import require_allowed
    current_cfg=store.inputs()[1]
    from weekly_drive_retention import deny_path
    deny_path(current_cfg, body['destination'])
    if body.get('rename_from'):deny_path(current_cfg, body['rename_from'])
    require_allowed(store.root,current_cfg,body['job'],body['sha256'])
    # Fresh master-switch check for every family (schedule, celebrity, category, brand logos).
    if not uploads_enabled(current_cfg):raise ValueError('Upload master switch is off; nothing written')
    from desktop_transfer_identity import write_transfer_token
    with store.connect() as c:
        token=write_transfer_token(store,body,c)
        if c.execute('SELECT 1 FROM desktop_transfers WHERE id=?',(token,)).fetchone():raise ValueError('Transfer already exists; never retry a write blindly')
    staging=store.root/'data/state/desktop-staging'/token;staging.mkdir(parents=True,exist_ok=True)
    frozen=staging/'content';shutil.copyfile(body['source'],frozen)
    if sha(frozen)!=body['sha256']:raise ValueError('Source changed during snapshot')
    dest=Path(body['destination'])
    previous_path=Path(body.get('rename_from') or dest)
    if body['previous']:
        shutil.copyfile(previous_path,staging/'previous-content')
        if sha(staging/'previous-content')!=body['previous']['sha256']:raise ValueError('Destination changed during backup')
        if body.get('remote_id'):  # bytes about to be overwritten that cleanup removed locally go back first (provenance)
            import delivered_bytes
            delivered_bytes.restore_before_overwrite(store.root,body['remote_id'],body['previous']['sha256'],staging/'previous-content')
    from historical_logo_corrections import authorize_write, deny_superseded
    with store.connect() as c:deny_superseded(c,body.get('remote_id'),body['sha256'])
    if body.get('historical_logo_correction'):
        authorize_write(store,body)
    elif body.get('prepared_delivery'):
        from desktop_prepared_delivery import authorize_write as authorize_prepared
        authorize_prepared(store,body)
    elif body.get('retained_final_replacement'):
        authorize_retained(store,body)
    if body.get('seasonal_graphic'):
        from desktop_seasonal_graphic import authorize_write as authorize_seasonal
        authorize_seasonal(store,body)
    if body.get('generated_master'):
        from desktop_generated_master import authorize_write as authorize_generated
        authorize_generated(store,body)
    body['phase']='reserved'
    with store.connect() as c:
        c.execute('BEGIN IMMEDIATE')
        if write_transfer_token(store,body,c)!=token:raise ValueError('Transfer identity changed before reservation')
        if c.execute('SELECT 1 FROM desktop_transfers WHERE id=?',(token,)).fetchone():raise ValueError('Transfer already exists; never retry a write blindly')
        c.execute('INSERT INTO desktop_transfers VALUES(?,?,?,?,?,?,?,?)',(token,body['job'],body['slot'],body['sha256'],body['signature'],'reserved',json.dumps(body),dd.stamp()))
    try:
        if body.get('rename_from'):
            if dest.exists() or previous_path.is_symlink() or drive_id(previous_path)!=body['remote_id'] or sha(previous_path)!=body['previous']['sha256']:
                raise ValueError('Rename precondition changed; stop for reconciliation')
            if not uploads_enabled(store.inputs()[1]):raise ValueError('Upload master switch turned off before rename; nothing changed')
            set_phase(store,token,body,'renaming')
            # macOS renamex_np RENAME_EXCL rejects collisions atomically and
            # preserves the original File Provider inode and identity.
            import ctypes
            libc=ctypes.CDLL(None,use_errno=True)
            if libc.renamex_np(os.fsencode(previous_path),os.fsencode(dest),4)!=0:
                raise OSError(ctypes.get_errno(),'Exclusive delivery rename failed')
            if drive_id(dest)!=body['remote_id']:raise ValueError('Drive identity changed during rename')
            set_phase(store,token,body,'renamed',renamed_at=dd.stamp())
        if not uploads_enabled(store.inputs()[1]):raise ValueError('Upload master switch turned off before write; nothing changed')
        require_allowed(store.root,store.inputs()[1],body['job'],body['sha256'])
        if body.get('historical_logo_correction'):
            from historical_logo_corrections import recheck_before_write
            recheck_before_write(store,body)
        elif body.get('prepared_delivery'):
            from desktop_prepared_delivery import recheck_before_write
            recheck_before_write(store,body)
        elif body.get('retained_final_replacement'):
            from desktop_retained_final_replacements import recheck_before_write
            recheck_before_write(store,body)
        if body.get('seasonal_graphic'):
            from desktop_seasonal_graphic import recheck_before_write as recheck_seasonal
            recheck_seasonal(store,body)
        if body.get('generated_master'):
            from desktop_generated_master import recheck_before_write as recheck_generated
            recheck_generated(store,body)
        if 'celebrity_only_scope' in body:
            from celebrity_delivery_scope import recheck_before_write as recheck_celebrity_scope
            recheck_celebrity_scope(store,body)
        if 'theme_library' in body:
            from theme_library import recheck_before_write as recheck_theme_library
            recheck_theme_library(store,body)
        if body['previous']:
            # Open first, then prove the opened descriptor is the verified Drive file: the path must
            # still resolve to the descriptor's inode AND carry the expected Drive ID. Writes then go
            # to that descriptor, so a later path swap cannot redirect them.
            fd=os.open(dest,(os.O_RDWR if body.get('historical_logo_correction') or body.get('prepared_delivery') or body.get('retained_final_replacement') or body.get('seasonal_graphic') or body.get('generated_master') or body.get('first_try_delivery') else os.O_WRONLY)|os.O_NOFOLLOW)
            try:
                inode=os.fstat(fd).st_ino
                if dest.is_symlink() or os.stat(dest).st_ino!=inode or drive_id(dest)!=body['remote_id']:
                    raise ValueError('Drive file identity changed before write')
            except BaseException:
                os.close(fd);raise
            set_phase(store,token,body,'writing',dest_inode=inode)
        else:
            set_phase(store,token,body,'writing')
            fd=os.open(dest,os.O_WRONLY|os.O_NOFOLLOW|os.O_CREAT|os.O_EXCL,0o600)
        with os.fdopen(fd,'wb') as out, frozen.open('rb') as src:
            # Retain the existing file inode and Google Drive ID; no atomic replacement.
            if body.get('historical_logo_correction') or ((body.get('prepared_delivery') or body.get('retained_final_replacement') or body.get('seasonal_graphic') or body.get('generated_master') or body.get('first_try_delivery')) and body['previous']):
                if body.get('historical_logo_correction'):
                    from historical_logo_corrections import recheck_before_write, check_authority
                elif body.get('prepared_delivery'):
                    from desktop_prepared_delivery import recheck_before_write, check_authority
                elif body.get('seasonal_graphic'):
                    from desktop_seasonal_graphic import recheck_before_write, check_authority
                elif body.get('first_try_delivery'):
                    from first_try_delivery import recheck_before_write, check_authority
                elif body.get('generated_master'):
                    from desktop_generated_master import recheck_before_write, check_authority
                else:
                    from desktop_retained_final_replacements import recheck_before_write, check_authority
                recheck_before_write(store,body)
                before=os.fstat(out.fileno());seen=hashlib.sha256()
                while block:=os.read(out.fileno(),1024*1024):seen.update(block)
                after=os.fstat(out.fileno())
                if (seen.hexdigest()!=body['previous']['sha256'] or
                        (before.st_mtime_ns,before.st_size)!=(after.st_mtime_ns,after.st_size)):
                    raise ValueError('Historical destination bytes changed on opened descriptor')
                os.lseek(out.fileno(),0,os.SEEK_SET)
                path_stat=os.stat(dest)
                if (dest.is_symlink() or (path_stat.st_dev,path_stat.st_ino)!=(after.st_dev,after.st_ino)
                        or drive_id(dest)!=body['remote_id']):
                    raise ValueError('Historical path no longer identifies opened destination')
                check_authority(store,body)
                latest=os.fstat(out.fileno())
                if (latest.st_mtime_ns,latest.st_size)!=(after.st_mtime_ns,after.st_size):
                    raise ValueError('Historical destination changed after descriptor verification')
            elif body.get('prepared_delivery') or body.get('seasonal_graphic') or body.get('generated_master') or body.get('first_try_delivery'):
                if body.get('first_try_delivery'):
                    from first_try_delivery import check_authority
                elif body.get('seasonal_graphic'):
                    from desktop_seasonal_graphic import check_authority
                elif body.get('generated_master'):
                    from desktop_generated_master import check_authority
                else:
                    from desktop_prepared_delivery import check_authority
                check_authority(store,body)
                opened=os.fstat(out.fileno());current=os.stat(dest)
                if (dest.is_symlink() or (opened.st_dev,opened.st_ino)!=(current.st_dev,current.st_ino)
                        or drive_id(dest.parent)!=body['parent_id']):
                    raise ValueError('New prepared destination no longer identifies opened file')
            if 'theme_library' in body:
                # theme-library-r1: the opened new file is the canonical destination; fresh authority once more.
                from theme_library import check_authority as check_theme_library
                check_theme_library(store,body,out.fileno())
            shutil.copyfileobj(src,out);out.truncate();out.flush();os.fsync(out.fileno())
        if sha(dest)!=body['sha256']:raise ValueError('Destination readback differs')
        try:current_id=drive_id(dest)
        except OSError:current_id=None
        if body['remote_id'] and current_id!=body['remote_id']:raise ValueError('Drive file ID changed during replacement')
        body.update(phase='handed',remote_id=current_id,handed_at=dd.stamp(),verification='Local exact-byte readback only; Google Drive desktop manages cloud synchronization')
        with store.connect() as c:
            c.execute('UPDATE desktop_transfers SET status=?,body=?,updated=? WHERE id=?',('handed_to_drive',json.dumps(body),dd.stamp(),token))
            try:record_marker(c,token,dest,body['sha256'],'exact-byte readback at handoff')
            except OSError:pass  # no marker: a later local byte check or verify-delivered-copies provides it
            if body.get('historical_logo_correction'):
                from historical_logo_corrections import record_completed
                record_completed(c,body,token)
            else:
                if body.get('generated_master'):
                    from desktop_generated_master import record_handoff
                    record_handoff(c,body,token)
                c.execute('INSERT OR REPLACE INTO desktop_slots VALUES(?,?,?)',(body['job'],body['slot'],token))
        # Exact bytes now live at the destination and in outputs/; drop the duplicate snapshot.
        # previous-content (the replaced Drive bytes) is kept for the retention window.
        frozen.unlink(missing_ok=True)
        return token
    except Exception:
        recover(store,token)
        raise


def reconcile_ids(store):
    with store.connect() as c:
        for row in c.execute("SELECT * FROM desktop_transfers WHERE status='handed_to_drive'").fetchall():
            body=json.loads(row['body'])
            if body.get('remote_id'):continue
            p=Path(body['destination'])
            try:remote=drive_id(p)
            except OSError:continue
            if sha(p)!=body['sha256']:continue
            body['remote_id']=remote
            c.execute('UPDATE desktop_transfers SET body=?,updated=? WHERE id=?',(json.dumps(body),dd.stamp(),row['id']))


def source_matches(store,job,live):
    if live.get('brief_revision')==job['brief_revision']:return True
    # Child selections bind the complete raw row and exact perfume. Re-select and
    # re-review changed inputs; legacy parent reconciliations cannot waive them.
    if job.get('parent_job_id') or live.get('parent_job_id'):return False
    path=store.root/'data/state/delivery-source-reconciliations.json'
    records=json.loads(path.read_text()) if path.exists() else []
    return any(r.get('job')==job['id'] and r.get('old_revision')==job['brief_revision']
        and r.get('live_revision')==live.get('brief_revision') and r.get('signature')==job['review_signature']
        and r.get('basis') for r in records)


def tick(store,dry_run=False):
    from scene_proof_cache import proof_session
    queue,cfg=store.inputs()
    with proof_session(dd.digest(cfg)):
        final_cleanup=None
        if cfg.get('desktop_delivery',{}).get('output_archive',{}).get('mode')=='final_outputs_only':
            # This branch returns before _tick, so recover dead-run reservations here, under the caller's lock.
            if not dry_run:
                recovered=recover_interrupted(store)
                if recovered:
                    return {'status':'blocked','reason':'Interrupted transfer recovered; reconcile before further delivery','recovered':recovered}
            # theme-library-r1 copies read the dated Drive originals, before any local cleanup runs.
            theme_library=theme_library_maintenance(store,dry_run)
            import output_archive
            from first_try_cleanup import ENROLLMENT, REVISION as completion_revision
            enrollment=store.root/ENROLLMENT
            if enrollment.exists():
                if enrollment.is_symlink():raise ValueError('Symlinked first-try completion enrollment')
                completion=json.loads(enrollment.read_text())
                if completion.get('revision')!=completion_revision or not isinstance(completion.get('jobs'),dict):
                    raise ValueError('Invalid first-try completion enrollment')
                enrolled={job for job,record in completion['jobs'].items() if isinstance(record,dict)
                    and record.get('root_registered') is True and record.get('no_active_production') is True
                    and record.get('quality_pass_claimed') is False}
                cohort=[raw for raw in queue['jobs'] if raw['id'] in enrolled]
                def technical_removed(raw):
                    archived=output_archive.archived_view(store,raw)
                    return bool(archived and (archived.get('technical_availability_complete') is True
                        or archived.get('photo_set_complete') is True)
                        and archived.get('output_archive',{}).get('status')=='removed'
                        and archived.get('output_archive',{}).get('restore_required') is False)
                cleanup_cohort=[raw for raw in cohort if not technical_removed(raw)]
                # [] means all historical transfers to output_archive. Never use it
                # for an empty first-try cohort; preserve unenrolled/active work.
                final_cleanup=(output_archive.run(store,cleanup_cohort,cfg,dry_run=dry_run) if cleanup_cohort else
                    {'status':'no_pending_enrolled_cleanup','jobs':[]})
                availability={}
                for raw in cohort:
                    complete=technical_removed(raw)
                    availability[raw['id']]={'status':'technical_complete_outputs_removed' if complete else 'enrolled_completion_cleanup_pending',
                        'quality_pass_claimed':False}
                # First-try manifests are dispatched before tick by the locked CLI.
                # Old failed QA is not a reason to replay Store.state(), renderers,
                # notifications or production. Explicit broad cleanup stays available.
                return {'status':'first_try_completion_checkpoint','jobs':availability,'output_cleanup':final_cleanup,'theme_library':theme_library,
                    'unenrolled_jobs_preserved':len(queue['jobs'])-len(cohort),'quality_pass_claimed':False,
                    'next_action':'Reconcile pending cleanup or enroll an explicit first-try manifest; no automatic visual retry.'}
            final_cleanup={'status':'no_enrolled_cleanup','jobs':[]}
            return {'status':'first_try_completion_enrollment_required','output_cleanup':final_cleanup,'theme_library':theme_library,
                'next_action':'Enroll exact completed jobs or a first-try publish manifest; no historical QA replay.'}
        result=_tick(store,dry_run=dry_run)
        if final_cleanup is not None:result['output_cleanup']=final_cleanup
        if final_cleanup is None and result.get('status') in ('running','dry_run'):
            import output_archive
            try:result['output_archive']=output_archive.run(store,store.state()['jobs'],cfg,dry_run=dry_run)
            except (ValueError,OSError,KeyError,TypeError) as exc:
                result['output_archive']={'status':'held','reason':str(exc)}
        return result


def _tick(store,dry_run=False):
    queue,cfg=store.inputs();d=cfg.get('desktop_delivery',{})
    if not uploads_enabled(cfg) and not dry_run:return {'status':'disabled'}
    if not shutil.which('ffprobe'):
        return {'status':'blocked','reason':'Video inspection tool ffprobe is unavailable to the background worker; reinstall its LaunchAgent'}
    migration = store.root / 'data/state/folder-order-migration.json'
    if migration.exists() and json.loads(migration.read_text()).get('status') != 'completed':
        return {'status':'blocked','reason':'Folder naming migration needs completion or reconciliation'}
    month_migration = store.root / 'data/state/facebook-month-migration.json'
    if month_migration.exists() and json.loads(month_migration.read_text()).get('status') != 'completed':
        return {'status':'blocked','reason':'Facebook Posts month migration needs completion or reconciliation'}
    if not dry_run and not subprocess.run(['pgrep','-f','/Google Drive.app/Contents/MacOS/Google Drive'],capture_output=True).returncode==0:
        return {'status':'blocked','reason':'Google Drive desktop is not running'}
    if not dry_run:
        recovered=recover_interrupted(store)
        if recovered:
            return {'status':'blocked','reason':'Interrupted transfer recovered; reconcile before further delivery','recovered':recovered}
    from desktop_name_migration import run as migrate_names
    try:name_migration=migrate_names(store,dry_run=dry_run)
    except (ValueError,OSError,KeyError,TypeError) as exc:return {'status':'held_name_migration','reason':str(exc)}
    if name_migration['status'] not in ('disabled','cloud_verified','no_changes'):
        return {'status':'name_migration','migration':name_migration}
    from obsolete_schedule_archive import run as archive_obsolete_folders
    try: folder_archive=archive_obsolete_folders(store,cfg,dry_run=dry_run)
    except (ValueError,OSError,KeyError,TypeError) as exc:
        return {'status':'held_obsolete_folder_archive','reason':str(exc)}
    from historical_logo_corrections import run as correct_historical_logos
    try:historical_logos=correct_historical_logos(store,cfg,dry_run=dry_run)
    except (ValueError,OSError,KeyError,TypeError) as exc:historical_logos={'status':'held','reason':str(exc)}
    root,source=config_paths(cfg)
    from assignment_delivery_source import snapshot, owner_matches
    try:
        source_snapshot=snapshot(source,cfg,queue['jobs'])
        live={'jobs':list(source_snapshot['expected'].values()),'groups':[]}
    except OSError as exc:
        # A File Provider hydration failure must hold date-bound campaigns,
        # not unrelated, independently verified reusable library assets.
        # Never fall back to a stale workbook for scheduled delivery.
        reconcile_ids(store)
        from category_delivery import sync as sync_categories
        try:category_library=sync_categories(store,cfg,dry_run=dry_run)
        except (ValueError,OSError) as library_error:category_library={'held':str(library_error)}
        return {'status':'partial','schedule':{'status':'read_failed','reason':str(exc)},
                'obsolete_schedule_archive':folder_archive,'historical_logo_corrections':historical_logos,
                'jobs':{'status':'held_schedule_unavailable'},
                'celebrity_library':{'status':'held_schedule_unavailable'},
                'category_library':category_library,
                'cloud_verification':'Local handoff only; see Google Drive desktop for sync completion'}
    expected={j['id']:j for j in live['jobs']}
    raw_jobs={j['id']:j for j in queue['jobs']}
    with store.connect() as c:
        c.execute('BEGIN IMMEDIATE')
        routes=json.loads((store.root/'data/state/folder-routes.json').read_text())['routes']
        for raw in queue['jobs']:
            j=store.decorate(c,raw,cfg,routes)
            current=expected.get(j['id'],{})
            if j['date'] in source_snapshot['held_dates'] or not owner_matches(raw,current) or not source_matches(store,j,current):
                continue
            r=automation_policy.evaluate(c,cfg,j)
            if r['accepted']:
                dd.authorize_scope(c,j,'policy_accepted_advisory_visual_qa' if r['status']=='policy_accepted_advisory_visual_qa' else 'policy_acceptance',cfg['desktop_delivery']['advisory_visual_qa']['authorization_basis'] if r['status']=='policy_accepted_advisory_visual_qa' else cfg['automation_policy']['authorization_basis']);dd.enqueue(c,j)
    reconcile_ids(store)
    from normal_delivery_quality import capture, conclude, current as current_quality
    quality_authority=capture(store,[raw['id'] for raw in queue['jobs']])
    jobs=store.state()['jobs'];results={};chosen_day=None
    for j in sorted(jobs,key=lambda x:(x['date'],x['id'])):
        from weekly_drive_retention import deny_job
        try:deny_job(cfg, j)
        except ValueError as exc:
            results[j['id']]={'status':'retired_week','reason':str(exc)};continue
        if j['date'] in source_snapshot['held_dates']:
            results[j['id']]={'status':'held_source_date','reason':source_snapshot['held_dates'][j['date']]};continue
        if not owner_matches(raw_jobs.get(j['id'],{}),expected.get(j['id'],{})):
            results[j['id']]={'status':'source_assignment_or_row_changed'};continue
        quality_accepted=accepted(store,j)
        if not quality_accepted:continue
        try:quality=conclude(store,quality_authority,j,quality_accepted)
        except (ValueError,OSError) as exc:
            results[j['id']]={'status':'held_quality_preflight','reason':str(exc)}
            continue
        if not source_matches(store,j,expected.get(j['id'],{})):
            results[j['id']]={'status':'source_changed'};continue
        with store.connect() as c:when=delivery_schedule.eligibility(c,j,queue,cfg)
        if when['status']!='due':results[j['id']]=when;continue
        bulk = bulk_correction_grant(j,cfg)
        if chosen_day and chosen_day!=j['date'] and not bulk:continue # ordinary release stays one day
        try:
            dest=destination(j,cfg)
            # Plan the entire set before any write. A malformed format cannot partially release a set.
            from campaign_file_holds import partition
            allowed_files,held_files=partition(store.root,cfg,j['id'],dd.delivery_files(j))
            plans=[plan_file(store,j,a,dest) for a in allowed_files]
            for body in plans:
                if body and held_files:body['persistent_file_exclusions']=held_files
            plans=[p for p in plans if p]
        except (ValueError, OSError) as exc:
            # No writes have occurred: hold this set without starving unrelated days.
            results[j['id']]={'status':'held_preflight','reason':str(exc)}
            continue
        # An already delivered day must not consume this tick's daily batch.
        # Otherwise a still-valid onboarding exception starves every later day.
        if plans and not bulk:chosen_day=j['date']
        if bulk:
            for body in plans:body['bulk_correction_exception'] = {'id':bulk['id'], 'basis':bulk['basis'], 'expires_at':bulk['expires_at']}
        done=[]
        for body in plans:
            if dry_run:continue
            fresh=current_quality(store,quality,j['id']);current_queue,current_cfg=store.inputs()
            if not uploads_enabled(current_cfg) or fresh['review_signature']!=body['signature']:
                raise ValueError('Acceptance or feedback changed before delivery')
            if body.get('bulk_correction_exception'):
                current_bulk = bulk_correction_grant(fresh,current_cfg)
                if not current_bulk or current_bulk['id'] != body['bulk_correction_exception']['id']:
                    raise ValueError('Bulk correction exception changed before delivery')
            with store.connect() as c:
                if delivery_schedule.eligibility(c,fresh,store.inputs()[0],current_cfg)['status']!='due':raise ValueError('Delivery window closed')
            destination(fresh,current_cfg)
            _,current_source_path=config_paths(current_cfg)
            current_raw=next((row for row in current_queue['jobs'] if row['id']==fresh['id']),{})
            current_source=snapshot(current_source_path,current_cfg,[current_raw])
            current_row=current_source['expected'].get(fresh['id'],{})
            if current_source['held_dates'] or not owner_matches(current_raw,current_row) or not source_matches(store,fresh,current_row):
                raise ValueError('Source assignment, row or brief changed before delivery')
            if not done:
                delivery_notifications.notify_once(store,current_cfg,
                    'upload-start:'+dd.digest([[p['job'],p['slot'],p['sha256'],p['parent_id']] for p in plans]),
                    'Belle House · Upload starting',
                    f"{j.get('evidence',{}).get('product_name') or j['product']} · {len(plans)} files"
                    +(f" (partial set; still pending: {', '.join(j.get('delivery_pending_roles',[]))})" if j.get('delivery_partial') else '')
                    +(f" ({len(held_files)} exact files held for logo rework)" if held_files else "")
                    +". Google Drive will sync them to the shared folder.")
            done.append(write_file(store,body))
        results[j['id']]={'status':('planned_partial' if dry_run else 'partial_handoff') if held_files and plans else 'held_files' if held_files else 'planned' if dry_run else 'handed_to_drive','changed_files':len(plans),'transfers':done,'timing':when,'persistent_file_exclusions':held_files,'partial_due_to_file_holds':bool(held_files)}
    library,category_library,retirement=_maintenance(store,cfg,queue['jobs'],source,dry_run)  # after the scheduled loop
    theme_library=theme_library_maintenance(store,dry_run)
    staging=prune_staging(store,d.get('staging_retention_days',14)) if not dry_run else None
    return {'status':'dry_run' if dry_run else 'running','jobs':results,'groups':live.get('groups',[]),'source_validation':source_snapshot,'celebrity_library':library,'category_library':category_library,'theme_library':theme_library,'obsolete_schedule_archive':folder_archive,'historical_logo_corrections':historical_logos,'scent_card_retirement':retirement,'staging':staging,'cloud_verification':'Local handoff only; see Google Drive desktop for sync completion'}


def theme_library_maintenance(store,dry_run):
    """theme-library-r1, isolated: a hold or error here never changes any other delivery result."""
    try:
        import theme_library
        return theme_library.sync(store,dry_run=dry_run)
    except Exception as exc:  # pragma: no cover - reported, never raised into the worker
        return {'status':'held','reason':str(exc) or type(exc).__name__}


def _maintenance(store,cfg,jobs,source,dry_run):
    """Library sync, category library and scent-card retirement, after the tick's scheduled loop.
    AGENTS r128: they get the date-scoped exact-Quentin rows read here, fresh (a row may have changed while other jobs
    were delivered), never the tick-start copy. A row this read does not hold (another assignment, a held date) is
    absent, so those steps hold that job; they never delete by absence. A failed read holds both source-bound steps."""
    from assignment_delivery_source import snapshot, WORKBOOK_ERRORS
    from celebrity_library import sync_library
    try:
        expected=snapshot(source,cfg,jobs)['expected'];error=None
    except (ValueError,OSError,KeyError,TypeError,*WORKBOOK_ERRORS) as exc:
        expected=None;error=str(exc)
    held={'status':'held','reason':'Full source membership unavailable: '+str(error)}
    library=sync_library(store,cfg,expected,dry_run=dry_run) if expected is not None else held
    from category_delivery import sync as sync_categories
    try:category_library=sync_categories(store,cfg,dry_run=dry_run)
    except (ValueError,OSError) as exc:category_library={'held':str(exc)}
    from scent_card_retirement import run as retire_old_scent_cards
    try:retirement=retire_old_scent_cards(store,cfg,expected,dry_run=dry_run) if expected is not None else held
    except (ValueError,OSError) as exc:retirement={'status':'held','reason':str(exc)}
    return library,category_library,retirement


def retire_scent_cards(store, dry_run=False):
    """Attended maintenance through this worker's lock and ordinary source/destination gates."""
    cfg = store.inputs()[1]
    if not uploads_enabled(cfg):return {'status':'disabled'}
    for name in ('folder-order-migration.json','facebook-month-migration.json'):
        path = store.root/'data/state'/name
        if path.exists() and json.loads(path.read_text()).get('status') != 'completed':
            return {'status':'blocked','reason':'Folder migration needs completion or reconciliation'}
    if not shutil.which('ffprobe'):
        return {'status':'blocked','reason':'Video inspection tool ffprobe is unavailable'}
    if not dry_run and subprocess.run(['pgrep','-f','/Google Drive.app/Contents/MacOS/Google Drive'],capture_output=True).returncode != 0:
        return {'status':'blocked','reason':'Google Drive desktop is not running'}
    with store.connect() as c:
        if c.execute("SELECT 1 FROM desktop_transfers WHERE status='reserved'").fetchone():
            return {'status':'blocked','reason':'Interrupted upload must be reconciled by a normal worker tick first'}
    _,source = config_paths(cfg)
    from assignment_delivery_source import snapshot
    live = snapshot(source,cfg,store.inputs()[0]['jobs'])  # the date-scoped exact-Quentin intake of a worker tick (r128)
    reconcile_ids(store)
    from scent_card_retirement import run
    return run(store,cfg,live['expected'],dry_run=dry_run)


def prune_staging(store,days,now=None,opened=None):
    """Bound local staging. Unresolved transfers are never touched.

    The frozen upload snapshot is removed after handoff (the same bytes are in Drive and
    outputs/). Replacement backups are discarded once the replacement is cloud
    verified; unresolved handoffs retain their existing bounded window.
    """
    base=store.root/'data/state/desktop-staging'
    if not base.is_dir():return {'removed_dirs':0,'removed_snapshots':0}
    if opened is None:
        from output_archive import active_files
        opened=active_files()
    now=now or datetime.now(timezone.utc);limit=days*86400
    with store.connect() as c:
        rows={r['id']:(r['status'],json.loads(r['body'])) for r in c.execute('SELECT id,status,body FROM desktop_transfers').fetchall()}
        current_verified={json.loads(r['body']).get('remote_id') for r in c.execute("SELECT t.body FROM desktop_slots s JOIN desktop_transfers t ON t.id=s.transfer_id WHERE t.status='cloud_verified'")}
        current_verified.discard(None)
        job_statuses={}
        for r in c.execute('SELECT t.job,t.status FROM desktop_slots s JOIN desktop_transfers t ON t.id=s.transfer_id'):
            job_statuses.setdefault(r['job'],set()).add(r['status'])
        completed_jobs={job for job,statuses in job_statuses.items() if statuses=={'cloud_verified'}}
        completed_jobs-={r['job'] for r in c.execute("SELECT job FROM desktop_transfers WHERE status='reserved'")}
        retired=set()
        if c.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='scent_card_retirements'").fetchone():
            retired={json.loads(r['body']).get('entry',{}).get('transfer_id') for r in c.execute("SELECT body FROM scent_card_retirements WHERE status='cloud_absent_from_parent_verified'")}
    removed_dirs=removed_snapshots=0
    for folder in base.iterdir():
        if folder.is_symlink() or not folder.is_dir():continue
        if any(x==str(folder) or x.startswith(str(folder)+'/') for x in opened):continue
        status,body=rows.get(folder.name,(None,{}))
        if status is None:
            # A snapshot abandoned before its reservation row existed; nothing was written.
            if now.timestamp()-folder.stat().st_mtime>limit:shutil.rmtree(folder);removed_dirs+=1
            continue
        if status=='cloud_verified' or (status in ('handed_to_drive','retired_from_drive') and body.get('job') in completed_jobs) or (status=='handed_to_drive' and body.get('remote_id') in current_verified) or (status=='retired_from_drive' and folder.name in retired):
            shutil.rmtree(folder);removed_dirs+=1;continue
        if status not in ('handed_to_drive','cloud_verified'):continue
        handed=body.get('handed_at')
        if handed and (now-datetime.fromisoformat(handed)).total_seconds()>limit:
            shutil.rmtree(folder);removed_dirs+=1;continue
        snapshot=folder/'content'
        if snapshot.is_file():snapshot.unlink();removed_snapshots+=1
    return {'removed_dirs':removed_dirs,'removed_snapshots':removed_snapshots,'retention_days':days}


PROBE_LABEL=LABEL+'.access-probe'


def service_absent(target,checks=20):
    """launchctl bootout returns before the job is gone; only a failing `launchctl print` proves absence."""
    import time
    for _ in range(checks):
        if subprocess.run(['launchctl','print',target],capture_output=True).returncode!=0:return True
        time.sleep(.5)
    return False


def launchd_reload(domain,label,path,attempts=3):
    """Unload then load an agent. launchctl bootout returns before the job is gone, so
    wait for it to disappear and retry a transient bootstrap failure (e.g. error 5)."""
    import time
    subprocess.run(['launchctl','bootout',f'{domain}/{label}'],capture_output=True)
    for _ in range(20):
        if subprocess.run(['launchctl','print',f'{domain}/{label}'],capture_output=True).returncode!=0:break
        time.sleep(.5)
    for attempt in range(attempts):
        result=subprocess.run(['launchctl','bootstrap',domain,str(path)],capture_output=True,text=True)
        if result.returncode==0 or attempt==attempts-1:return result
        time.sleep(1+attempt)


def probe_access(store,nonce):
    """Run under launchd by install(): can THIS interpreter read the Drive mount identities?"""
    out=store.root/'data/state/runtime-access-probe.json'
    result={'nonce':nonce,'python':sys.executable,'checked_at':dd.stamp()}
    try:
        # Prove what the worker really needs: identities, folder listing and file content.
        root,source=config_paths(store.inputs()[1])
        result['delivery_root_entries']=len(os.listdir(root))
        with source.open('rb') as f:result['workbook_bytes_read']=len(f.read(4096))
        if not result['workbook_bytes_read']:raise OSError('Source workbook is empty or unreadable')
        result['ok']=True
    except (OSError,ValueError) as exc:
        result.update(ok=False,error=str(exc))
    tmp=out.with_suffix('.tmp');tmp.write_text(json.dumps(result,indent=2));tmp.replace(out)
    return result


def run_access_probe(store,python,worker_path,timeout=120):
    """Verify Drive access for `python` in launchd's context without touching the live worker."""
    import time
    nonce=secrets.token_hex(8);out=store.root/'data/state/runtime-access-probe.json'
    path=Path.home()/'Library/LaunchAgents'/f'{PROBE_LABEL}.plist';domain=f'gui/{os.getuid()}'
    log=worker_log()
    payload={'Label':PROBE_LABEL,'ProgramArguments':[str(python),str(store.root/'scripts/desktop_delivery.py'),'probe-access','--nonce',nonce],
        'WorkingDirectory':str(store.root),'RunAtLoad':True,'ProcessType':'Background',
        'StandardOutPath':str(log),'StandardErrorPath':str(log),'EnvironmentVariables':{'PYTHONUNBUFFERED':'1','PATH':worker_path}}
    subprocess.run(['launchctl','bootout',f'{domain}/{PROBE_LABEL}'],capture_output=True)
    try:
        path.parent.mkdir(parents=True,exist_ok=True)
        path.write_bytes(plistlib.dumps(payload));os.chmod(path,0o600)
        started=subprocess.run(['launchctl','bootstrap',domain,str(path)],capture_output=True,text=True)
        if started.returncode!=0:return {'ok':False,'error':'probe bootstrap failed: '+started.stderr.strip()[-200:]}
        deadline=time.monotonic()+timeout
        while time.monotonic()<deadline:
            time.sleep(2)
            try:result=json.loads(out.read_text())
            except (OSError,ValueError):continue
            if result.get('nonce')==nonce:return result
        return {'ok':False,'error':'probe did not report within %ds'%timeout}
    finally:
        try:subprocess.run(['launchctl','bootout',f'{domain}/{PROBE_LABEL}'],capture_output=True)
        finally:path.unlink(missing_ok=True)


def install(store,python=None,wait_seconds=180,probe=run_access_probe):
    """Record the delivery runtime once it has proven, under launchd, that it can read Google Drive.
    Never installs a recurring worker; a leftover polling agent is removed under the free delivery lock."""
    import time
    probe_bin=shutil.which('ffprobe')
    if not probe_bin:raise ValueError('Install ffprobe before enabling background delivery')
    # Keep the venv path unresolved: resolving its symlink would bypass the venv packages.
    python=Path(python or sys.executable).absolute()
    warnings=[]
    if python.is_relative_to(Path.home()/'.cache'):
        warnings.append('Cache-managed runtime: an update or cache cleanup can stop the worker. Prefer the project .venv once macOS grants it Google Drive access (see README).')
    check=subprocess.run([str(python),'-c','import PIL,openpyxl,numpy'],capture_output=True,text=True)
    if check.returncode!=0:raise ValueError('Worker runtime lacks project dependencies: '+check.stderr.strip()[-300:])
    worker_path=os.pathsep.join(dict.fromkeys([str(Path(probe_bin).resolve().parent),str(Path(probe_bin).parent),'/usr/bin','/bin','/usr/sbin','/sbin']))
    access=probe(store,python,worker_path)
    if not access.get('ok'):
        raise ValueError('New runtime cannot read Google Drive under launchd; the current worker was left untouched. '
                         'Grant it access in System Settings › Privacy & Security, then retry. Detail: '+str(access.get('error'))[:300])
    path=Path.home()/'Library/LaunchAgents'/f'{LABEL}.plist';rt=store.root/'data/state/delivery-runtime.json'
    domain=f'gui/{os.getuid()}'
    with (store.root/'data/state/desktop-delivery.lock').open('a') as lock:
        # Only with the delivery lock free and no reserved transfer may a leftover polling agent go.
        deadline=time.monotonic()+wait_seconds
        while True:
            try:fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB);break
            except BlockingIOError:
                if time.monotonic()>deadline:raise ValueError('Delivery worker stayed busy; try again later')
                time.sleep(2)
        with store.connect() as c:
            init(c)
            if c.execute("SELECT 1 FROM desktop_transfers WHERE status='reserved'").fetchone():
                raise ValueError('An interrupted transfer exists; let the worker recover it before reinstalling')
        target=f'{domain}/{LABEL}';had=path.exists()
        unloaded=subprocess.run(['launchctl','bootout',target],capture_output=True).returncode==0
        if not service_absent(target):raise ValueError('Leftover polling agent still loaded after bootout; runtime not recorded, plist kept')
        path.unlink(missing_ok=True)
        polling=('unloaded_and_removed' if unloaded else 'plist_removed_was_not_loaded') if had else ('unloaded_without_plist' if unloaded else 'absent')
        tmp=rt.with_suffix('.tmp');tmp.write_text(json.dumps({'python':str(python),'path':worker_path,'verified_at':dd.stamp()},indent=2));tmp.replace(rt)
    return {'runtime':str(rt),'python':str(python),'drive_access':'verified_under_launchd','polling_agent':polling,'warnings':warnings}


def replan_day(store,day,basis):
    queue,cfg=store.inputs()
    jobs=[j for j in queue['jobs'] if j['date']==day]
    if not jobs:raise ValueError('No scheduled jobs on '+day)
    with (store.root/'data/state/desktop-delivery.lock').open('a') as lock:
        fcntl.flock(lock,fcntl.LOCK_EX)
        with store.connect() as c:
            c.execute('BEGIN IMMEDIATE')
            return delivery_schedule.replan(c,jobs,cfg['delivery_policy'],basis)


def event_mode_hold(store):
    """Event modes (AGENTS r125/r132): an enrolled first-try manifest never publishes through tick."""
    mode=store.inputs()[1].get('delivery_policy',{}).get('mode')
    if mode in delivery_schedule.EVENT_MODES and __import__('first_try_delivery').pending_manifest(store.root):
        return {'status':'held','reason':mode+': the first-try enrollment publishes only through workflow-finished or its saved release event'}
    return None


def main():
    from dashboard import Store
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('command',choices=['tick','check','install','status','replan-day','probe-access','retire-scent-cards','provision-folders','rename-files','verify-name-migration','reconcile-name-migration','prepared-delivery','replace-retained','deliver-required','deliver-seasonal','deliver-generated-master','cleanup-outputs','verify-output-archive','restore-output-job','first-try-delivery','workflow-finished','release-event','release-week','verify-delivered-copies','theme-library'])
    parser.add_argument('--request',help='provision-folders: exact local JSON request')
    parser.add_argument('--dry-run',action='store_true',help='retire-scent-cards: validate without removing files')
    parser.add_argument('--python',help='install: worker interpreter (default: the current one)')
    parser.add_argument('--nonce',help=argparse.SUPPRESS)
    parser.add_argument('--job',help='archive/restore: exact job ID')
    parser.add_argument('--day',help='replan-day/release-event: posting date YYYY-MM-DD; verify-delivered-copies: first job date (default today)');parser.add_argument('--basis',help='replan-day: why the schedule changed')
    parser.add_argument('--week',help='release-week: Monday YYYY-MM-DD of the posting week')
    args=parser.parse_args();s=Store()
    if args.command=='release-event' and not re.fullmatch(r'\d{4}-\d{2}-\d{2}',args.day or ''):parser.error('release-event requires --day YYYY-MM-DD')
    if args.command=='release-week' and not re.fullmatch(r'\d{4}-\d{2}-\d{2}',args.week or ''):parser.error('release-week requires --week YYYY-MM-DD')
    # Only this desktop-owned Store uses selected-delivery QA. Website defaults
    # still evaluate every historical candidate; per-file get_job inherits this.
    s.delivery_view=args.command in {'tick','check','retire-scent-cards','deliver-required','cleanup-outputs','workflow-finished','release-event','release-week'}
    with s.connect() as c:init(c)
    if args.command=='install':print(json.dumps(install(s,args.python)));return
    if args.command=='probe-access':print(json.dumps(probe_access(s,args.nonce or '')));return
    if args.command=='replan-day':print(json.dumps(replan_day(s,args.day,args.basis or '')));return
    if args.command=='status':print((s.root/'data/state/desktop-delivery-status.json').read_text());return
    with (s.root/'data/state/desktop-delivery.lock').open('a') as lock:
        try:fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        except BlockingIOError:
            if args.command=='release-event':
                import delivery_events;print(json.dumps(delivery_events.busy(args.day)))
            elif args.command=='release-week':
                import weekly_delivery_events;print(json.dumps(weekly_delivery_events.busy(args.week)))
            elif args.command in {'retire-scent-cards','provision-folders','rename-files','verify-name-migration','reconcile-name-migration','prepared-delivery','replace-retained','deliver-required','deliver-seasonal','deliver-generated-master','cleanup-outputs','verify-output-archive','restore-output-job','workflow-finished','verify-delivered-copies','theme-library'}:print(json.dumps({'status':'worker_busy','reason':'The desktop worker owns the delivery lock'}))
            return
        status_path=s.root/'data/state/desktop-delivery-status.json'
        try:previous=json.loads(status_path.read_text()) if status_path.exists() else {}
        except ValueError:previous={}
        rotate_log(worker_log())
        try:
            save_status(s.root,{'status':'checking' if args.command=='check' else 'running','trigger':'attended_scent_card_retirement' if args.command=='retire-scent-cards' else 'read_only_check' if args.command=='check' else 'local_scheduled_worker'})
            if args.command in {'cleanup-outputs','verify-output-archive','restore-output-job'}:
                import output_archive
                if args.command=='restore-output-job':
                    if not args.job:raise ValueError('Exact archived job ID required')
                    if args.dry_run:raise ValueError('Restore is explicit; dry-run is not supported')
                    result=output_archive.concise(output_archive.restore(s,args.job))
                elif args.command=='verify-output-archive':
                    if not args.request:raise ValueError('Exact archive cloud readback request required')
                    if args.dry_run:raise ValueError('Verification does not support dry-run')
                    request=json.loads(Path(args.request).read_text())
                    result=output_archive.verify_request(s,request)
                    # Same lock, exact fresh byte proof: cleanup can follow immediately.
                    result=output_archive.concise(output_archive.cleanup(s,request['job']))
                else:
                    jobs=s.inputs()[0]['jobs'] if s.inputs()[1].get('desktop_delivery',{}).get('output_archive',{}).get('mode')=='final_outputs_only' else s.state()['jobs']
                    if args.job:jobs=[j for j in jobs if j['id']==args.job]
                    if not jobs and args.job:raise ValueError('Unknown posting job')
                    result=output_archive.run(s,jobs,s.inputs()[1],dry_run=args.dry_run)
            elif args.command=='deliver-seasonal':
                if args.dry_run:raise ValueError('deliver-seasonal has no dry-run')
                import desktop_seasonal_graphic
                if not args.request:raise ValueError('Exact source-bound editorial request required')
                result=desktop_seasonal_graphic.run(s,json.loads(Path(args.request).read_text()),desktop_lock=lock)
            elif args.command=='deliver-generated-master':
                if args.dry_run:raise ValueError('deliver-generated-master has no dry-run')
                import desktop_generated_master
                if not args.request:raise ValueError('Exact root-sealed generated-master request required')
                result=desktop_generated_master.run(s,json.loads(Path(args.request).read_text()),desktop_lock=lock)
            elif args.command=='deliver-required':
                import desktop_required_delivery
                if not args.request:raise ValueError('Exact required-deliverable request required')
                result=desktop_required_delivery.run(s,json.loads(Path(args.request).read_text()),desktop_lock=lock)
            elif args.command=='prepared-delivery':
                import desktop_prepared_delivery
                if not args.request:raise ValueError('Exact prepared worker request required')
                result=desktop_prepared_delivery.run(s,json.loads(Path(args.request).read_text()),desktop_lock=lock)
            elif args.command=='replace-retained':
                import desktop_retained_final_replacements
                from scene_proof_cache import proof_session
                if not args.request:raise ValueError('Exact retained-family replacement request required')
                retained_request=json.loads(Path(args.request).read_text())
                with proof_session(dd.digest(s.inputs()[1])):
                    result=(desktop_retained_final_replacements.validate_request(s,retained_request,desktop_lock=lock)
                            if args.dry_run else desktop_retained_final_replacements.run(s,retained_request,desktop_lock=lock))
            elif args.command in {'rename-files','verify-name-migration','reconcile-name-migration'}:
                import desktop_name_migration
                if args.command=='rename-files':result=desktop_name_migration.run(s,dry_run=args.dry_run)
                else:
                    if not args.request:raise ValueError('Exact rename readback or reconciliation JSON required')
                    request=json.loads(Path(args.request).read_text())
                    result=(desktop_name_migration.verify_cloud(s,request['id'],request['readback']) if args.command=='verify-name-migration' else desktop_name_migration.reconcile(s,request['id']))
            elif args.command=='provision-folders':
                import desktop_folder_provision
                if not args.request:raise ValueError('Exact provisioning request is required')
                result=desktop_folder_provision.provision(s.root,s.inputs()[1],json.loads(Path(args.request).read_text()),dry_run=args.dry_run)
            elif args.command=='verify-delivered-copies':  # attended remedy: downloads online-only copies to prove them
                result=verify_delivered_copies(s,lock,args.day or datetime.now().date().isoformat())
            elif args.command=='first-try-delivery':
                import first_try_delivery
                if not args.request:raise ValueError('Pinned first-try manifest required')
                result=first_try_delivery.validate_manifest(s,args.request) if args.dry_run else first_try_delivery.publish(s,args.request,desktop_lock=lock)
            elif args.command=='workflow-finished' and s.inputs()[1].get('delivery_policy',{}).get('mode')=='weekly_horizon':
                import weekly_delivery_events
                result=weekly_delivery_events.workflow_finished(s,desktop_lock=lock)
            elif args.command=='workflow-finished':
                import delivery_events
                result=delivery_events.workflow_finished(s,desktop_lock=lock)
            elif args.command=='release-event':
                import delivery_events
                result=delivery_events.release_event(s,args.day,desktop_lock=lock)
            elif args.command=='release-week':
                import weekly_delivery_events
                result=weekly_delivery_events.release_week(s,args.week,desktop_lock=lock)
            elif args.command=='theme-library':
                # theme-library-r1 attended sync under this lock; no Store.state() or QA replay.
                import theme_library
                result=theme_library.sync(s,dry_run=args.dry_run)
            elif args.command=='tick' and (held:=event_mode_hold(s)):
                # The enrolled first-try manifest never publishes through tick; library copies of delivered work may.
                result={**held,'theme_library':theme_library_maintenance(s,dry_run=args.dry_run)}
            elif args.command in {'tick','check'} and __import__('first_try_delivery').pending_manifest(s.root):
                import first_try_delivery
                manifest=first_try_delivery.pending_manifest(s.root)
                result=first_try_delivery.validate_manifest(s,manifest) if args.command=='check' else first_try_delivery.publish(s,manifest,desktop_lock=lock)
                if isinstance(result,dict):  # never after a blocked or recovered publish (same rule as the event boundaries)
                    result['theme_library']=({'status':'held_after_blocked_publish'} if result.get('status')=='blocked' else
                                             theme_library_maintenance(s,dry_run=args.command=='check' or args.dry_run))
            elif args.command in {'tick','check'} and __import__('completed_artifact_cleanup').pending(s.root):
                import completed_artifact_cleanup
                # theme-library-r1 first: its pins replay local receipts that this cleanup may remove.
                dry=args.command=='check' or args.dry_run  # one effective flag for the library, cleanup and fallback tick
                theme_library=theme_library_maintenance(s,dry_run=dry)
                try:
                    result=completed_artifact_cleanup.run_pending(s,lock,dry_run=dry)
                except (ValueError,OSError,KeyError,TypeError) as exc:
                    result={'status':'local_cleanup_held','reason':str(exc),'files_preserved':True}
                if result is None:result=tick(s,dry_run=dry)
                if isinstance(result,dict):result.setdefault('theme_library',theme_library)
            else:
                result=retire_scent_cards(s,dry_run=args.dry_run) if args.command=='retire-scent-cards' else tick(s,dry_run=args.command=='check')
        except Exception as exc:
            import traceback
            traceback.print_exc()  # Local worker log: identify the failed read without exposing file contents.
            result={'status':'blocked','reason':str(exc)}
        if (args.command=='tick' and result.get('status')=='blocked') or (args.command in ('release-event','release-week') and result.get('status') not in ('released','no_pending')):
            delivery_notifications.notify_once(s,s.inputs()[1],
                'upload-blocked:'+dd.digest(result.get('reason','')),
                'Belle House · Upload needs attention',
                'Delivery is paused by a check. Open the local studio for details.')
        save_status(s.root,result)
        # Log only meaningful changes; the status file keeps the per-minute heartbeat.
        if args.command=='check' or log_signature(result)!=log_signature(previous):print(json.dumps(result))



def log_signature(value):
    """Digest of a result without volatile timestamps, so unchanged ticks are not re-logged."""
    def strip(v):
        if isinstance(v,dict):return {k:strip(x) for k,x in v.items() if not (k.endswith('_at') or k in ('checked','updated'))}
        if isinstance(v,list):return [strip(x) for x in v]
        return v
    return dd.digest(strip(value))


def delivered_copy_present(body,marker=None):
    """Proof that a recorded delivery is still exactly the file in Drive, without ever downloading it.
    A copy Drive keeps on this Mac is hashed against the recorded sha256. An online-only copy needs the content marker of
    its last exact-byte check (desktop_content_markers), and exactly that checked modification time (Drive moves it on any edit). A missing
    file or another Drive ID or size is not delivered; an unreachable folder, a copy without an ID or evidence, or an
    online-only copy changed since its last byte check raises, so a run holds instead of guessing."""
    path=Path(body.get('destination') or '')
    if not path.parent.is_dir():raise OSError('Drive destination unavailable: '+str(path.parent))
    if path.is_symlink() or not path.is_file():return False
    current=drive_id(path)  # raises while Drive has not assigned an ID to a fresh upload: unverifiable for now
    if body.get('remote_id') and current!=body['remote_id']:return False
    st=path.stat()
    if body.get('bytes') is not None and st.st_size!=body['bytes']:return False
    if not _dataless(path):
        return bool(body.get('sha256')) and sha(path)==body['sha256']
    if not body.get('remote_id'):raise OSError('Unbound delivered copy is online-only; not downloaded to verify it: '+str(path))
    if st.st_mtime==_content_version_limit(body,marker):return True
    # Not the checked version's time (an edit, a restored older time, or Drive's own time update after the upload
    # settled): never "delivered",
    # never blindly re-sent: unverifiable until verify-delivered-copies re-proves the bytes.
    raise OSError('Online-only delivered copy changed time since its last byte check: '+str(path))


def _dataless(path):
    """An online-only cloud placeholder (macOS SF_DATALESS): reading it would download it."""
    return bool(os.stat(path).st_flags & 0x40000000)


def stable_digest(path):
    """(sha256, mtime) of one unchanged instance of path: hashed through an open descriptor, with its identity, size,
    modification and change times equal before and after and the path still naming it. Raises when it changed. An
    online-only placeholder is downloaded first (that changes its ctime), then proven on the downloaded instance."""
    if _dataless(path):_hydrate(path)
    fd=os.open(path,os.O_RDONLY|os.O_NOFOLLOW)
    try:
        before=os.fstat(fd);h=hashlib.sha256()
        with os.fdopen(os.dup(fd),'rb') as f:
            for block in iter(lambda:f.read(1024*1024),b''):h.update(block)
        after=os.fstat(fd);named=os.stat(path)
    finally:
        os.close(fd)
    key=lambda st:(st.st_dev,st.st_ino,st.st_size,st.st_mtime_ns,st.st_ctime_ns)
    if key(before)!=key(after) or key(named)!=key(after):raise OSError('Delivered copy changed while it was hashed: '+str(path))
    return h.hexdigest(),after.st_mtime


def _hydrate(path):
    """Make Drive download an online-only placeholder (reading it does; its ctime changes, its mtime does not)."""
    with open(path,'rb') as f:
        while f.read(1024*1024):pass


def record_marker(c,transfer_id,path,expected,basis):
    """Store content-version evidence for a delivered copy, outside its (identity-pinned) transfer receipt: the time of
    an unchanged instance proven to hold the expected bytes. Returns whether it was recorded."""
    if not expected:return False
    c.execute('CREATE TABLE IF NOT EXISTS desktop_content_markers(transfer_id TEXT PRIMARY KEY,sha256 TEXT,mtime REAL,verified_at TEXT,basis TEXT)')
    digest,mtime=stable_digest(path)
    if digest!=expected:  # these bytes are not the delivery: no older marker may keep vouching for it
        c.execute('DELETE FROM desktop_content_markers WHERE transfer_id=?',(transfer_id,));return False
    c.execute('INSERT OR REPLACE INTO desktop_content_markers VALUES(?,?,?,?,?)',(transfer_id,digest,mtime,dd.stamp(),basis))
    return True


def drop_content_marker(c,transfer_id):
    """A local check disproved the delivered bytes: no older marker may keep vouching for this transfer."""
    if c.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='desktop_content_markers'").fetchone():
        c.execute('DELETE FROM desktop_content_markers WHERE transfer_id=?',(transfer_id,))


def content_marker(c,transfer_id):
    row=c.execute('SELECT sha256,mtime FROM desktop_content_markers WHERE transfer_id=?',(transfer_id,)).fetchone() if c.execute(
        "SELECT 1 FROM sqlite_master WHERE type='table' AND name='desktop_content_markers'").fetchone() else None
    return {'sha256':row[0],'mtime':row[1]} if row else None


def _content_version_limit(body,marker):
    """Modification time of the delivered content for an online-only copy: the marker of the last exact-byte check of
    these bytes. Drive's readback (ID, name, parent, size) never vouches for content."""
    if body.get('sha256') and isinstance(marker,dict) and isinstance(marker.get('mtime'),(int,float)) and marker.get('sha256')==body['sha256']:
        return marker['mtime']
    raise OSError('Online-only delivered copy has no content-version evidence: '+str(body.get('destination')))


def refresh_content_marker(c,transfer_id,body,path):
    """While Drive keeps the copy on this Mac, re-prove its bytes and move its marker to its current time (Drive moves a
    fresh upload's time once its sync settles). Best effort: never fails the run that proved the copy."""
    try:
        path=Path(path)
        if not path.is_file() or _dataless(path) or not body.get('sha256'):return False
        marker=content_marker(c,transfer_id)
        if marker and marker['sha256']==body['sha256'] and marker['mtime']==os.stat(path).st_mtime:return False
        return record_marker(c,transfer_id,path,body['sha256'],'exact-byte check of the local Drive copy')
    except OSError:
        return False


def verify_delivered_copies(store,desktop_lock,since):
    """Operator remedy: read every delivered copy dated since `since` at its current (rename-aware) path - downloading
    online-only copies once - and record a content marker for each whose bytes equal the recorded sha256."""
    from desktop_prepared_delivery import require_lock
    from desktop_name_migration import effective_receipt
    require_lock(store,desktop_lock);out={'checked':0,'marked':0,'missing':0,'differ':[],'changed_while_hashed':0,'unresolved':0}
    with store.connect() as c:
        rows=c.execute("SELECT t.id,t.body FROM desktop_slots s JOIN desktop_transfers t ON t.id=s.transfer_id "
                       "WHERE t.status IN ('handed_to_drive','cloud_verified') AND s.job>=?",(since,)).fetchall()
        for row in rows:
            out['checked']+=1;body=json.loads(row['body'])
            try:path=Path(effective_receipt(c,row['id'],body)['destination'])
            except ValueError:out['unresolved']+=1;continue
            if not path.is_file():out['missing']+=1;drop_content_marker(c,row['id']);continue
            try:marked=record_marker(c,row['id'],path,body.get('sha256'),'exact-byte check of the Drive copy (verify-delivered-copies)')
            except OSError:out['changed_while_hashed']+=1;continue  # an online-only copy is downloaded once here
            if marked:out['marked']+=1
            else:out['differ'].append(str(path))
            c.commit()  # keep every marker already proven if a later copy fails
    return out


def worker_log():
    # launchd cannot open a log on an external volume (EX_CONFIG: the job never starts), so worker logs stay on the internal disk.
    path=Path.home()/'Library/Logs/Belle House/desktop-worker.log';path.parent.mkdir(parents=True,exist_ok=True);return path


def rotate_log(path,max_bytes=5*1024*1024):
    # launchd reopens StandardOutPath for every run, so a rename takes effect next tick.
    if path.exists() and path.stat().st_size>max_bytes:path.replace(path.with_name(path.name+'.1'))


def delivery_summary(c,j):
    """Local staging is displayed separately from remote verification."""
    if not c.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='desktop_transfers'").fetchone():return {}
    rows=[]
    for a in dd.delivery_files(j):
        try:slot=dd.asset_slot(a)
        except ValueError:continue  # Invalid candidates remain held by expansion/preflight.
        r=c.execute('SELECT t.* FROM desktop_slots s JOIN desktop_transfers t ON t.id=s.transfer_id WHERE s.job=? AND s.slot=?',(j['id'],slot)).fetchone()
        if r and a.get('file') and r['sha256']==a['file']['sha256']:
            from desktop_name_migration import effective_receipt
            entry=dict(r)
            try:entry['body']=json.dumps(effective_receipt(c,r['id'],json.loads(r['body'])))
            except ValueError:entry['status']='name_migration_pending'
            rows.append(entry)
    if not rows:return {}
    return {'handed_to_drive':sum(r['status'] in ('handed_to_drive','cloud_verified') for r in rows),
        'cloud_verified':sum(r['status']=='cloud_verified' for r in rows),'status':'drive_sync',
        'files':[{'id':json.loads(r['body'])['remote_id'],'name':json.loads(r['body'])['destination_name']}
                 for r in rows if r['status']=='cloud_verified'],
        'note':'Released locally to Google Drive desktop; sync is handled by Google, without an AI run.',
        **({'partial':True,'pending_roles':j.get('delivery_pending_roles',[]),'scope':j.get('delivery_partial_scope','partial_base_set'),**({'coverage':j['delivery_coverage'],'policy_revision':j.get('delivery_partial_revision')} if j.get('delivery_coverage') else {})} if j.get('delivery_partial') else {})}


def verify_cloud(store,token,metadata):
    """Optional remote readback audit. Never called to perform a transfer."""
    m=metadata.get('structuredContent',metadata)
    with store.connect() as c:
        row=c.execute('SELECT * FROM desktop_transfers WHERE id=?',(token,)).fetchone()
        if not row or row['status'] not in ('handed_to_drive','cloud_verified'):raise ValueError('No completed desktop handoff')
        b=json.loads(row['body'])
        from desktop_name_migration import effective_receipt
        effective=effective_receipt(c,token,b)
        if not effective.get('remote_id') or m.get('id')!=effective['remote_id'] or m.get('trashed') or m.get('title',m.get('name'))!=effective['destination_name'] or m.get('parent_ids',m.get('parents'))!=[effective['parent_id']] or int(m.get('size') or 0)!=effective['bytes']:
            raise ValueError('Cloud file metadata differs from handed-off file')
        b['cloud_readback']={'checked_at':dd.stamp(),'metadata':metadata,'basis':'Remote metadata ID/name/parent/size; local SHA256 is not claimed as a remote checksum'}
        c.execute("UPDATE desktop_transfers SET status='cloud_verified',body=?,updated=? WHERE id=?",(json.dumps(b),dd.stamp(),token))
        refresh_content_marker(c,token,b,effective['destination'])  # Drive's time has settled by now

if __name__=='__main__':main()

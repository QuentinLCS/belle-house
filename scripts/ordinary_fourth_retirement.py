"""Narrow r74 cleanup of missing fourth-photo formats; no standalone writes."""
import json
import re
from pathlib import Path
import drive_delivery as dd

KIND = 'superseded_studio_alt_missing_profile_r1'
# User-confirmed unchanged products only. Changed source-row folders are history.
UNCHANGED_JOBS = frozenset('''2026-10-03-morning 2026-10-03-midday 2026-10-03-evening
2026-10-04-morning 2026-10-04-midday 2026-10-04-evening 2026-10-07-evening
2026-10-08-morning 2026-10-08-midday 2026-10-08-evening 2026-10-09-morning
2026-10-09-midday 2026-10-09-evening 2026-10-10-morning 2026-10-10-midday
2026-10-10-evening 2026-10-11-morning 2026-10-11-midday 2026-10-11-evening'''.split())


def check_entry(entry):
    from desktop_delivery import readable_filename
    from ordinary_photo_missing import PROFILES
    slot = entry['slot'].split(':')
    naming = entry.get('name_migration')
    naming_valid = not naming or (isinstance(naming,dict) and set(naming)=={'id','original_destination_name'} and isinstance(naming['id'],str) and bool(naming['id']) and len(slot)==2 and naming['original_destination_name']==readable_filename({'role':'studio_alt','export_profile':slot[1]},'.png'))
    naming_args = {'delivery_naming_revision':'five-photos-r1'} if naming else {}
    if (entry.get('kind') != KIND or entry['job'] not in UNCHANGED_JOBS
            or len(slot) != 2 or slot[0] != 'studio_alt' or slot[1] not in PROFILES
            or not naming_valid or entry['destination_name'] != readable_filename({'role':'studio_alt','export_profile':slot[1],**naming_args}, '.png')
            or entry.get('allow_missing_replacement') is not True
            or not isinstance(entry.get('missing_replacement_basis'), str)
            or not entry['missing_replacement_basis'].strip()):
        raise ValueError('Only exact missing ordinary fourth formats in unchanged r74 jobs may retire')
    descriptor = entry.get('missing_profile_receipt')
    if (not isinstance(descriptor, dict) or set(descriptor) != {'path','sha256'}
            or not isinstance(descriptor['path'], str) or not descriptor['path']
            or Path(descriptor['path']).is_absolute() or '..' in Path(descriptor['path']).parts
            or not re.fullmatch('[a-f0-9]{64}', descriptor.get('sha256',''))):
        raise ValueError('Exact current missing-profile receipt required')


def current_fourths(job):
    from fourth_closed_box_qa import release_ready
    files = [a for a in dd.delivery_files(job) if a.get('role') == 'studio_alt']
    if not files or len({a.get('master_sha256') for a in files}) != 1:
        raise ValueError('One current fourth master with delivered replacement exports required')
    for asset in files:
        if (asset.get('fourth_closed_box_required') is not True
                or not release_ready(asset, job.get('review_context'))):
            raise ValueError('Current fourth requires authenticated closed-box QA')
    return files


def validate_missing(store, job, entry):
    from ordinary_photo_missing import validate
    from desktop_delivery import sha
    check_entry(entry)
    files = current_fourths(job)
    descriptor = entry['missing_profile_receipt']
    path = store.root / descriptor['path']
    if (path.is_symlink() or not path.resolve().is_relative_to(store.root.resolve())
            or not path.is_file() or sha(path) != descriptor['sha256']):
        raise ValueError('Current missing-profile receipt changed')
    for a in files:
        if (a.get('ordinary_photo_missing_receipt') != descriptor['path']
                or a.get('ordinary_photo_missing_receipt_sha256') != descriptor['sha256']):
            raise ValueError('Missing receipt does not bind every current fourth export')
    receipt = json.loads(path.read_text())
    if receipt.get('job') != job['id'] or receipt.get('source',{}).get('sha256') != files[0].get('master_sha256'):
        raise ValueError('Missing receipt current job/master differs')
    profiles = {a.get('export_profile') for a in files}
    missing = validate(files[0], files, profiles, store.root)
    if entry['slot'].split(':')[1] not in missing:
        raise ValueError('Retirement target is not a genuinely missing current fourth profile')
    return files


def fresh_selected_replacement(job, asset, retired):
    """Tombstones forbid old bytes; only an authenticated current member may refill."""
    if any((asset.get('file') or {}).get('sha256') == e['sha256'] for e in retired):
        return False
    for selected in current_fourths(job):
        if (dd.asset_slot(selected) == dd.asset_slot(asset)
                and all(selected.get(k) == asset.get(k) for k in
                        ('asset_id','master_sha256','generation_binding','generation_binding_sha256','export_manifest'))
                and selected.get('file') == asset.get('file')):
            return True
    return False

"""Exact missing square retirement for superseded fourth photographs only."""
import json
import re
from pathlib import Path
import drive_delivery as dd
from ordinary_fourth_retirement import UNCHANGED_JOBS, current_fourths

KIND = 'superseded_studio_alt_missing_square_r1'


def descriptor(root, value):
    from desktop_delivery import sha
    if (not isinstance(value, dict) or set(value) != {'path', 'sha256'}
            or not isinstance(value['path'], str) or Path(value['path']).is_absolute()
            or '..' in Path(value['path']).parts
            or not re.fullmatch('[a-f0-9]{64}', str(value['sha256']))):
        raise ValueError('Exact local retirement evidence descriptor required')
    path = Path(root) / value['path']
    if path.is_symlink() or not path.resolve().is_relative_to(Path(root).resolve()) or not path.is_file() or sha(path) != value['sha256']:
        raise ValueError('Retirement evidence bytes changed')
    return path


def check_entry(e):
    if (e.get('kind') != KIND or e.get('job') not in UNCHANGED_JOBS
            or e.get('allow_missing_replacement') is not True
            or not isinstance(e.get('missing_replacement_basis'), str) or not e['missing_replacement_basis'].strip()
            or not isinstance(e.get('missing_card_asset_id'), str) or not e['missing_card_asset_id']):
        raise ValueError('Only exact superseded fourth square cards in unchanged jobs may retire')
    for key in ('historical_asset', 'missing_card_manifest'):
        value = e.get(key)
        if (not isinstance(value,dict) or set(value) != {'path','sha256'}
                or not isinstance(value['path'],str) or not value['path']
                or Path(value['path']).is_absolute() or '..' in Path(value['path']).parts
                or not re.fullmatch('[a-f0-9]{64}',str(value['sha256']))):
            raise ValueError('Exact '+key+' binding required')


def normalized(raw):
    return {**raw, 'asset_id': raw.get('asset_id',raw.get('id'))}


def validate_missing(store, job, e):
    from desktop_delivery import readable_filename, sha
    from scent_card_variants import verify_card_asset, selected_photo_coverage, card_key, variant_design
    import image_request
    check_entry(e)
    if e['job'] != job['id']:raise ValueError('Retirement job differs')
    old = normalized(json.loads(descriptor(store.root,e['historical_asset']).read_text()))
    old_path = Path(store.root) / old.get('path','')
    if (old.get('role') != 'notes' or old.get('source_photo_role') != 'studio_alt'
            or old.get('export_profile') != 'square' or old.get('sha256') != e['sha256']
            or old_path.is_symlink() or not old_path.resolve().is_relative_to(Path(store.root).resolve())
            or not old_path.is_file() or sha(old_path) != e['sha256']
            or dd.asset_slot(old) != e['slot'] or readable_filename(old,'.png') != e['destination_name']):
        raise ValueError('Historical fourth card output or canonical slot differs')
    verify_card_asset(store.root,old,job['id'])
    chain = image_request.verify_chain(old.get('generation_binding'),root=store.root,expected_master_sha256=old.get('master_sha256'))
    if chain['job'] != job['id'] or chain['role'] != 'studio_alt':
        raise ValueError('Historical card does not derive from authenticated fourth source')
    fourths = current_fourths(job)
    master = fourths[0]['master_sha256']
    if old['master_sha256'] == master:
        raise ValueError('Current fourth source cannot retire')
    path = descriptor(store.root,e['missing_card_manifest'])
    primaries = job.get('delivery_assets',[])
    notes = [a for a in primaries if a.get('role') == 'notes']
    if len(notes) != 1 or notes[0].get('variant_manifest') != e['missing_card_manifest']['path'] or notes[0].get('variant_manifest_sha256') != e['missing_card_manifest']['sha256']:
        raise ValueError('Missing manifest is not the current selected card family')
    current = verify_card_asset(store.root,notes[0],job['id'])
    manifest = current['manifest']
    missing = selected_photo_coverage(manifest,primaries,store.root)
    matches = [v for v in missing if v['asset_id'] == e['missing_card_asset_id']]
    if len(matches) != 1:raise ValueError('Exact current missing fourth card required')
    v = matches[0]; failure = v.get('failure_evidence') or {}
    if (v.get('source_photo_role') != 'studio_alt' or v.get('master_sha256') != master
            or v.get('status') != 'blocked' or v.get('path') or v.get('sha256')
            or card_key(v) != old.get('scent_key') or v.get('notes_product') != old.get('notes_product')
            or variant_design(manifest,v) != old.get('scent_card_design')
            or v.get('variant') != old.get('photo_variant')
            or not isinstance(failure.get('error_type'),str) or not failure['error_type'].strip()
            or not isinstance(failure.get('traceback'),str) or not failure['traceback'].strip()
            or any(failure.get(k) != v.get(k) for k in ('error','master_sha256','source_photo_role','layout_design','scent_key','notes_spec','notes_spec_sha256'))):
        raise ValueError('Current missing fourth failure scope differs')
    if not any(a.get('source_photo_role') == 'studio_alt' and a.get('master_sha256') == master and dd.asset_slot(a) == e['slot'] for a in dd.delivery_files(job)):
        return {'old':old,'missing':v,'manifest':str(path),'fourths':fourths}
    raise ValueError('Rendered current fourth card cannot retire')


def fresh_selected_replacement(job, asset, retired, root):
    from scent_card_variants import verify_card_asset
    if asset.get('source_photo_role') != 'studio_alt' or any((asset.get('file') or {}).get('sha256') == e['sha256'] for e in retired):return False
    master = current_fourths(job)[0]['master_sha256']
    for selected in dd.delivery_files(job):
        if (selected.get('source_photo_role') == 'studio_alt' and selected.get('master_sha256') == master
                and dd.asset_slot(selected) == dd.asset_slot(asset) and selected.get('file') == asset.get('file')
                and all(selected.get(k) == asset.get(k) for k in ('asset_id','variant_manifest','variant_manifest_sha256','master_sha256'))):
            verify_card_asset(root,asset,job['id'])
            return True
    return False

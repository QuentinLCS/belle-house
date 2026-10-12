"""Bounded creative replacement: new photographs for exact audited REDO roles of one set.

Retained KEEP photographs are neither regenerated nor redesigned, so pairs of retained
photographs and their upright count are exempt. Every planned REDO role still needs two
typed differences against every other role. Retained typed axes classify the audit's
reasons; they are not pixel review, and nothing here implies a quality pass.
"""
import hashlib
import json
import re
from pathlib import Path

from photo_set import FIFTH_SOURCE_ROLES

REVISION = 'creative-replacement-r1'
# The single user-authorized 10 October 2026 batch: 16 REDO replacements beside 69 KEEP photographs.
AUTHORIZED_REPORT_SHA256 = '40e6972da41dd995cf93407d1603f94f2ada94f39cf1a6ff0a394d63c37e553d'
AUTHORIZED_COUNTS = {'ordinary_photographs': 85, 'creative_KEEP': 69, 'creative_REDO': 16}
RETAINED_AXES_BASIS = 'classified_from_audit_reason_not_pixel_qa'
NUMBER_ROLE = dict(zip(('01', '02', '03', '04', '05'), FIFTH_SOURCE_ROLES))
MARKER_KEYS = {'revision', 'report', 'job', 'quality_pass_claimed', 'retained_axes_basis', 'photos'}
PHOTO_KEYS = {'number', 'decision', 'reason', 'cloud_id'}
TARGET_KEYS = {'addresses_redo', 'replaced_receipts'}
# Generic opt-in: each contract pins its own sparse-scent studio audit; generation also needs the
# existing one-request additional generation authority on the same contract.
REVISION_R2 = 'creative-replacement-r2'
AUDIT_REVISION = 'sparse-scent-studio-audit-r1'
R2_KEYS = {'revision', 'report', 'job', 'quality_pass_claimed', 'retained_axes_basis', 'allocation', 'replacements'}
R2_PHOTO_KEYS = {'photo_prefix', 'remote_id', 'sha256', 'transfer_ids', 'recommended_note_ids'}
# Exact user-requested photograph replacements of any role or category, without counts or note
# allocation; each request still needs its own one-request additional generation authority.
REVISION_R3 = 'creative-replacement-r3'
EXACT_AUDIT_REVISION = 'exact-photo-replacement-audit-r1'
R3_KEYS = {'revision', 'report', 'job', 'quality_pass_claimed', 'retained_axes_basis', 'replacements'}
R3_PHOTO_KEYS = {'photo_prefix', 'remote_id', 'sha256', 'transfer_ids', 'decision_reason'}
R3_AUDIT_KEYS = {'revision', 'quality_pass_claimed', 'replacement_count', 'affected_products', 'replacements'}
R3_ROW_KEYS = {'job', 'role', 'photo_prefix', 'remote_id', 'current_native_square_sha256', 'decision_reason',
               'receipt_match', 'receipts'}
R3_RECEIPT_KEYS = {'transfer_id', 'slot', 'sha256', 'status', 'remote_id'}


def _copied(value, minimum):
    return isinstance(value, str) and len(value.strip()) >= minimum


def _claims_pass(value):
    if isinstance(value, dict):
        return any((k == 'quality_pass_claimed' and v is not False) or _claims_pass(v) for k, v in value.items())
    return isinstance(value, list) and any(_claims_pass(v) for v in value)


def validate(contract, contract_path, require_report=True, root=None):
    """Return retained/planned roles. The report is required at preparation; a replay after
    completion cleanup relies on the request's contract hash pin for the copied audit fields."""
    from image_set_direction import _palette_only
    m = contract.get('creative_replacement')
    if isinstance(m, dict) and m.get('revision') == REVISION_R2:
        return _validate_r2(contract, m, contract_path, require_report, root)
    if isinstance(m, dict) and m.get('revision') == REVISION_R3:
        return _validate_r3(contract, m, contract_path, require_report, root)
    if not isinstance(m, dict) or set(m) != MARKER_KEYS or m['revision'] != REVISION:
        raise ValueError(f'creative_replacement needs exactly {sorted(MARKER_KEYS)} with revision {REVISION}')
    job = contract.get('job')
    if (contract.get('revision') != 'scene-contract-r5' or m['job'] != job
            or str(contract.get('posting_date', ''))[:10] != str(job)[:10]):
        raise ValueError('Replacement marker job, posting date or contract revision differs')
    if m['quality_pass_claimed'] is not False or m['retained_axes_basis'] != RETAINED_AXES_BASIS:
        raise ValueError('Retained axes classify audit reasons; a replacement never claims a quality pass')
    report = m['report']
    if not isinstance(report, dict) or set(report) != {'path', 'sha256'} or report['sha256'] != AUTHORIZED_REPORT_SHA256:
        raise ValueError('Replacement must bind the exact authorized audit report')
    photos, target = m['photos'], contract.get('role')
    numbers = {r: n for n, r in NUMBER_ROLE.items()}
    if not isinstance(photos, dict) or set(photos) != set(FIFTH_SOURCE_ROLES):
        raise ValueError('Replacement must map all five roles to their audited photographs')
    for role, p in photos.items():
        allowed = PHOTO_KEYS | (TARGET_KEYS if role == target else set())
        if (not isinstance(p, dict) or not PHOTO_KEYS <= set(p) <= allowed or p['number'] != numbers[role]
                or p['decision'] not in ('KEEP', 'REDO') or not _copied(p['reason'], 20) or not _copied(p['cloud_id'], 10)):
            raise ValueError(f'Replacement {role}: copy the audit number, decision, reason and cloud_id')
    t = photos[target]
    if t['decision'] != 'REDO' or not _copied(t.get('addresses_redo'), 40) or _palette_only(t['addresses_redo']):
        raise ValueError('Replacement target must be an audited REDO and say physically how it answers the audit reason')
    receipts = t.get('replaced_receipts', [])
    if not isinstance(receipts, list) or any(not isinstance(x, dict) or set(x) != {'remote_id', 'sha256'}
                                             or not re.fullmatch(r'[0-9a-f]{64}', str(x['sha256'])) for x in receipts):
        raise ValueError('replaced_receipts: remote_id and current sha256 of each existing cloud copy')
    path = (Path(contract_path).parent / str(report['path'])).resolve()
    if path.is_file():
        data = path.read_bytes()
        if hashlib.sha256(data).hexdigest() != report['sha256']:
            raise ValueError('Replacement audit report bytes changed')
        _check_report(json.loads(data), m, target)
    elif require_report:
        raise ValueError('Replacement audit report missing; preparation needs its exact bytes')
    return {'retained_roles': {r for r, p in photos.items() if p['decision'] == 'KEEP'},
            'planned_roles': {r for r, p in photos.items() if p['decision'] == 'REDO'}}


def _check_report(report, m, target):
    if _claims_pass(report):
        raise ValueError('Replacement audit report claims a quality pass')
    every = [p for s in report.get('sets', []) for p in s.get('photos', [])]
    tally = {'ordinary_photographs': len(every), 'creative_KEEP': sum(p.get('decision') == 'KEEP' for p in every),
             'creative_REDO': sum(p.get('decision') == 'REDO' for p in every)}
    if tally != AUTHORIZED_COUNTS or any((report.get('counts') or {}).get(k) != v for k, v in AUTHORIZED_COUNTS.items()):
        raise ValueError('Replacement audit report counts differ from the authorized KEEP/REDO batch')
    sets = [s for s in report.get('sets', []) if s.get('job') == m['job']]
    audited = {p.get('number'): p for p in (sets[0].get('photos', []) if len(sets) == 1 else [])}
    if (len(sets) != 1 or len(audited) != len(sets[0].get('photos', []))
            or set(audited) != {p['number'] for p in m['photos'].values()}):
        raise ValueError('Replacement roles differ from the audited photographs of this job')
    for p in m['photos'].values():
        if any(audited[p['number']].get(k) != p[k] for k in PHOTO_KEYS):
            raise ValueError(f"Replacement photo {p['number']} differs from the audit decision, reason or cloud ID")
    redo = audited[m['photos'][target]['number']]
    known = set(redo.get('ordinary_ids', [])) | set(redo.get('card_ids', []))
    if any(x['remote_id'] not in known for x in m['photos'][target].get('replaced_receipts', [])):
        raise ValueError('replaced_receipts name a cloud file outside the audited REDO photograph')


def _validate_r2(contract, m, contract_path, require_report, root):
    """Sparse-scent studio audit: this job's audited replacements are planned, every other role is
    retained with its current observed axes. Nothing here re-reviews pixels or claims a pass."""
    from image_set_direction import _palette_only
    import first_try_generation as ftg
    if set(m) != R2_KEYS:
        raise ValueError(f'creative_replacement needs exactly {sorted(R2_KEYS)} with revision {REVISION_R2}')
    job, target, photos, allocation, report = (contract.get('job'), contract.get('role'), m['replacements'],
                                               m['allocation'], m['report'])
    if (contract.get('revision') != 'scene-contract-r5' or m['job'] != job
            or str(contract.get('posting_date', ''))[:10] != str(job)[:10]):
        raise ValueError('Replacement marker job, posting date or contract revision differs')
    if m['quality_pass_claimed'] is not False or m['retained_axes_basis'] != RETAINED_AXES_BASIS:
        raise ValueError('Retained axes classify audit reasons; a replacement never claims a quality pass')
    if (not isinstance(report, dict) or set(report) != {'path', 'sha256'}
            or not re.fullmatch(r'[0-9a-f]{64}', str(report['sha256']))):
        raise ValueError('Replacement must pin its exact audit report path and sha256')
    if (not isinstance(photos, dict) or target not in photos or not isinstance(allocation, list)
            or allocation != contract.get('studio_ingredient_roles') or not set(photos) <= set(allocation)):
        raise ValueError('Replacement target and audited replacements must be ingredient roles of this product allocation')
    numbers = {r: n for n, r in NUMBER_ROLE.items()}
    for role, p in photos.items():
        keys = R2_PHOTO_KEYS | ({'addresses_finding'} if role == target else set())
        if (not isinstance(p, dict) or set(p) != keys or p['photo_prefix'] != numbers.get(role)
                or not _copied(p['remote_id'], 10) or not re.fullmatch(r'[0-9a-f]{64}', str(p['sha256']))
                or not isinstance(p['transfer_ids'], list) or not p['transfer_ids']
                or not isinstance(p['recommended_note_ids'], list) or not p['recommended_note_ids']):
            raise ValueError(f'Replacement {role}: copy the audit prefix, remote ID, current sha256, transfer IDs and note IDs')
    finding = photos[target]['addresses_finding']
    if not _copied(finding, 40) or _palette_only(finding):
        raise ValueError('Replacement target must say physically how it answers the sparse-ingredient finding')
    if contract.get(ftg.IDENTITY_FIELD) != ftg.IDENTITY_REVISION:
        raise ValueError(f'{REVISION_R2} requires {ftg.IDENTITY_FIELD} {ftg.IDENTITY_REVISION}')
    if require_report:  # Replay relies on the contract pin; unbound preflight re-checks via first_try_generation.
        ftg.additional_authority(root, contract.get('additional_generation_authorization'), contract)
    path = (Path(contract_path).parent / str(report['path'])).resolve()
    if path.is_file():
        data = path.read_bytes()
        if hashlib.sha256(data).hexdigest() != report['sha256']:
            raise ValueError('Replacement audit report bytes changed')
        _check_audit(json.loads(data), m)
    elif require_report:
        raise ValueError('Replacement audit report missing; preparation needs its exact bytes')
    return {'retained_roles': set(FIFTH_SOURCE_ROLES) - set(photos), 'planned_roles': set(photos)}


def _check_audit(audit, m):
    rows, allocations = audit.get('replacements'), audit.get('allocations')
    if (audit.get('revision') != AUDIT_REVISION or audit.get('quality_pass_claimed') is not False or _claims_pass(audit)
            or not isinstance(rows, list) or not isinstance(allocations, dict)
            or audit.get('replacement_count') != len(rows) or audit.get('affected_products') != len(allocations)):
        raise ValueError(f'Replacement audit report is not a consistent {AUDIT_REVISION} without a quality pass')
    mine = {r.get('role'): r for r in rows if r.get('job') == m['job']}
    if len(mine) != sum(r.get('job') == m['job'] for r in rows) or set(mine) != set(m['replacements']):
        raise ValueError('Replacement roles differ from the audited replacements of this job')
    if allocations.get(m['job']) != m['allocation']:
        raise ValueError('Replacement allocation differs from the audit')
    for role, p in m['replacements'].items():
        a, receipts = mine[role], mine[role].get('receipts') or []
        copied = {'photo_prefix': a.get('photo_prefix'), 'remote_id': a.get('remote_id'),
                  'sha256': a.get('current_native_square_sha256'),
                  'transfer_ids': [x.get('transfer_id') for x in receipts],
                  'recommended_note_ids': [n.get('id') for n in a.get('recommended_notes') or []]}
        if (any(p[k] != v for k, v in copied.items()) or a.get('receipt_match') is not True
                or a.get('classification') != 'replace_once_richer_physical_notes'
                or a.get('proposed_product_ingredient_roles') != m['allocation']
                or any(x.get('status') != 'cloud_verified' or x.get('remote_id') != p['remote_id']
                       or x.get('sha256') != p['sha256'] for x in receipts)):
            raise ValueError(f'Replacement {role} differs from the audit photograph, receipts or notes')


def _validate_r3(contract, m, contract_path, require_report, root):
    """Exact user-requested photograph replacements of any role or category: this job's audited
    photographs are planned, every other role keeps its observed history. No count, note allocation,
    pixel review or quality pass."""
    from image_set_direction import _palette_only
    import first_try_generation as ftg
    if set(m) != R3_KEYS:
        raise ValueError(f'creative_replacement needs exactly {sorted(R3_KEYS)} with revision {REVISION_R3}')
    job, target, photos, report = contract.get('job'), contract.get('role'), m['replacements'], m['report']
    if (contract.get('revision') != 'scene-contract-r5' or m['job'] != job
            or str(contract.get('posting_date', ''))[:10] != str(job)[:10]):
        raise ValueError('Replacement marker job, posting date or contract revision differs')
    if m['quality_pass_claimed'] is not False or m['retained_axes_basis'] != RETAINED_AXES_BASIS:
        raise ValueError('Retained axes classify audit reasons; a replacement never claims a quality pass')
    if (not isinstance(report, dict) or set(report) != {'path', 'sha256'}
            or not re.fullmatch(r'[0-9a-f]{64}', str(report['sha256']))):
        raise ValueError('Replacement must pin its exact audit report path and sha256')
    if not isinstance(photos, dict) or target not in photos or not set(photos) <= set(FIFTH_SOURCE_ROLES):
        raise ValueError('Replacement target must be one of the audited exact-photo replacements of this job')
    numbers = {r: n for n, r in NUMBER_ROLE.items()}
    for role, p in photos.items():
        keys = R3_PHOTO_KEYS | ({'addresses_finding'} if role == target else set())
        ids = p.get('transfer_ids') if isinstance(p, dict) else None
        if (not isinstance(p, dict) or set(p) != keys or p['photo_prefix'] != numbers[role]
                or not _copied(p['remote_id'], 10) or not re.fullmatch(r'[0-9a-f]{64}', str(p['sha256']))
                or not isinstance(ids, list) or not ids or not all(_copied(x, 1) for x in ids)
                or len(set(ids)) != len(ids) or not _copied(p['decision_reason'], 20)):
            raise ValueError(f'Replacement {role}: copy the audit prefix, remote ID, current sha256, transfer IDs and decision reason')
    finding = photos[target]['addresses_finding']
    if not _copied(finding, 40) or _palette_only(finding):
        raise ValueError('Replacement target must say physically how it answers the audited finding')
    if (contract.get('first_try_workflow_revision') != ftg.REVISION
            or contract.get(ftg.IDENTITY_FIELD) != ftg.IDENTITY_REVISION):
        raise ValueError(f'{REVISION_R3} requires {ftg.REVISION} and {ftg.IDENTITY_FIELD} {ftg.IDENTITY_REVISION}')
    if require_report:  # Replay relies on the contract pin; unbound preflight re-checks via first_try_generation.
        ftg.additional_authority(root, contract.get('additional_generation_authorization'), contract)
    path = (Path(contract_path).parent / str(report['path'])).resolve()
    if path.is_file():
        data = path.read_bytes()
        if hashlib.sha256(data).hexdigest() != report['sha256']:
            raise ValueError('Replacement audit report bytes changed')
        _check_exact_audit(json.loads(data), m)
    elif require_report:
        raise ValueError('Replacement audit report missing; preparation needs its exact bytes')
    return {'retained_roles': set(FIFTH_SOURCE_ROLES) - set(photos), 'planned_roles': set(photos)}


def _exact_row(r):
    receipts = r.get('receipts') if isinstance(r, dict) else None
    return (isinstance(receipts, list) and bool(receipts) and set(r) == R3_ROW_KEYS
            and isinstance(r['job'], str) and isinstance(r['photo_prefix'], str)
            and r['photo_prefix'] in NUMBER_ROLE and NUMBER_ROLE[r['photo_prefix']] == r['role'] and _copied(r['remote_id'], 10)
            and re.fullmatch(r'[0-9a-f]{64}', str(r['current_native_square_sha256'])) is not None
            and _copied(r['decision_reason'], 20) and r['receipt_match'] is True
            and all(isinstance(x, dict) and set(x) == R3_RECEIPT_KEYS and _copied(x['transfer_id'], 1)
                    and _copied(x['slot'], 1) and x['status'] == 'cloud_verified'
                    and x['remote_id'] == r['remote_id'] and x['sha256'] == r['current_native_square_sha256']
                    for x in receipts))


def _check_exact_audit(audit, m):
    rows = audit.get('replacements') if isinstance(audit, dict) else None
    if (not isinstance(rows, list) or set(audit) != R3_AUDIT_KEYS or audit['revision'] != EXACT_AUDIT_REVISION
            or audit['quality_pass_claimed'] is not False or _claims_pass(audit)):
        raise ValueError(f'Replacement audit report is not an exact {EXACT_AUDIT_REVISION} without a quality pass')
    for i, r in enumerate(rows):
        if not _exact_row(r):
            raise ValueError(f'Replacement audit row {i}: known role/prefix, copied reason and cloud-verified receipts of its current bytes')
    keys = [(r['job'], r['role']) for r in rows]
    remotes = [r['remote_id'] for r in rows]
    transfers = [x['transfer_id'] for r in rows for x in r['receipts']]
    if any(len(set(v)) != len(v) for v in (keys, remotes, transfers)):
        raise ValueError('Replacement audit report repeats a job/role, remote ID or transfer ID')
    if (not rows or type(audit['replacement_count']) is not int or audit['replacement_count'] != len(rows)
            or type(audit['affected_products']) is not int or audit['affected_products'] != len({r['job'] for r in rows})):
        raise ValueError('Replacement audit counts differ from its rows')
    mine = {r['role']: r for r in rows if r['job'] == m['job']}
    if set(mine) != set(m['replacements']):
        raise ValueError('Replacement roles differ from the audited replacements of this job')
    for role, p in m['replacements'].items():
        a = mine[role]
        copied = {'photo_prefix': a['photo_prefix'], 'remote_id': a['remote_id'],
                  'sha256': a['current_native_square_sha256'],
                  'transfer_ids': [x['transfer_id'] for x in a['receipts']], 'decision_reason': a['decision_reason']}
        if any(p[k] != v for k, v in copied.items()):
            raise ValueError(f'Replacement {role} differs from the audit photograph, receipts or decision reason')

"""Truthful absent-current-layout deferral for the fourteen pre-r70 photo sets.

This authenticates missing outputs only. Existing source, feedback, palette and
release gates remain responsible for every photograph actually delivered.
"""
import hashlib
import json
from pathlib import Path
from legacy_layout_retirement import JOBS, DESIGNS
from historical_logo_corrections import pinned, read

FIELD = 'legacy_missing_current_squares'
REVISION = 'legacy-three-photo-current-squares-missing-r77'
ROLES = frozenset(('hero', 'detail', 'extra'))
PHOTO_KEYS = ('id', 'role', 'path', 'sha256', 'master_sha256', 'export_manifest',
              'format_family', 'assessment_revision', 'generation_binding')


def digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True).encode()).hexdigest()


def identity(asset):
    return {k: asset.get(k) for k in PHOTO_KEYS}


def validate(root, job, selected, review, cfg):
    from media_qa import advisory_enabled
    root = Path(root)
    if not advisory_enabled(cfg) or job.get('id') not in JOBS:
        raise ValueError('Legacy missing-square deferral requires scoped advisory authorization')
    proof = read(root, review.get(FIELD))
    if (proof.get('revision') != REVISION or proof.get('job') != job['id']
            or not job.get('brief_revision') or proof.get('brief_revision') != job['brief_revision']
            or proof.get('assessment_sha256') != digest(review.get('scent_assessment'))
            or proof.get('approved_designs') != sorted(DESIGNS)
            or proof.get('current_square_asset_ids') != []
            or not isinstance(proof.get('observation'), str) or len(proof['observation']) < 30):
        raise ValueError('Legacy absence proof source, assessment or scope changed')
    assets = review.get('assets', [])
    if any(a.get('scent_card_design') in DESIGNS for a in assets):
        raise ValueError('Current square exists; absence deferral forbidden')
    notes = [a for a in assets if a.get('role') == 'notes']
    if (not notes or any(a.get('stage') != 'historical' or a.get('production_candidate') is not False for a in notes)
            or any(a.get('role') == 'notes' for a in selected)):
        raise ValueError('All obsolete notes must remain explicitly historical and unselected')
    original = read(root, proof.get('original_review'))
    old_notes = [a for a in original.get('assets', []) if a.get('role') == 'notes']
    expected = [{**a, 'stage': 'historical', 'production_candidate': False} for a in old_notes]
    if notes != expected or any(a.get('scent_card_design') for a in notes):
        raise ValueError('Legacy note history or original identities changed')
    photos = [a for a in selected if a.get('role') in ROLES | {'studio_alt'}]
    bindings = proof.get('photos', [])
    if (len(photos) != 3 or {a['role'] for a in photos} != ROLES or len(bindings) != 3
            or {b.get('asset', {}).get('role') for b in bindings} != ROLES):
        raise ValueError('Exactly the original three selected photograph roles are required')
    for a in photos:
        matches = [b for b in bindings if b['asset']['role'] == a['role']]
        b = matches[0]
        if identity(a) != b['asset']:
            raise ValueError('Selected photograph identity differs from absence proof')
        actual = [x for x in assets if x.get('id') == a.get('id')]
        if len(actual) != 1 or identity(actual[0]) != b['asset']:
            raise ValueError('Selected photograph missing from current review')
        source = pinned(root, b['master'])
        if b['master']['sha256'] != a['master_sha256']:
            raise ValueError('Selected photograph master differs')
        manifest = read(root, b['manifest'])
        if (root/a['export_manifest']).resolve() != pinned(root, b['manifest']):
            raise ValueError('Selected export manifest differs')
        exports = [x for x in manifest.get('exports', []) if x.get('output_sha256') == a['sha256']]
        if (len(exports) != 1 or exports[0].get('source_sha256') != b['master']['sha256']
                or (root/exports[0]['source']).resolve() != source):
            raise ValueError('Actual export does not bind the selected master')
        import delivered_bytes
        delivered_bytes.verified(root, a['path'], a['sha256'])  # local, or a removed delivered copy's Drive bytes
    pending = proof.get('missing_variants')
    expected_pending = [{'source_asset_id': b['asset']['id'], 'source_photo_role': b['asset']['role'],
                         'master_sha256': b['master']['sha256'], 'layout_design': design,
                         'status': 'not_produced'} for b in bindings for design in sorted(DESIGNS)]
    if pending != expected_pending:
        raise ValueError('Both genuinely absent layouts of every photograph must remain explicit')
    return {'descriptor': review[FIELD], 'missing_variants': pending,
            'reasons': [v['source_asset_id'] + ': ' + v['layout_design'] + ' not produced; obsolete layout retained locally as history.' for v in pending]}

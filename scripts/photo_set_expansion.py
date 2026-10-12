"""Immutable additive plans for retaining three photographs and adding a fourth."""
import hashlib
import json
from datetime import datetime
from pathlib import Path

from photo_set import LEGACY_ASSET_ROLES, SOURCE_ROLES, ASSET_ROLES, FIFTH_SOURCE_ROLES

REVISION = 'photo-set-expansion-r1'


def _file(root, value, digest):
    if not isinstance(value, str) or not value:
        raise ValueError('Expansion evidence path required')
    path = (Path(root) / value).resolve()
    if not path.is_relative_to(Path(root).resolve()) or not path.is_file():
        raise ValueError('Expansion evidence must be an existing repository file')
    if hashlib.sha256(path.read_bytes()).hexdigest() != digest:
        raise ValueError('Expansion evidence bytes changed')
    return path


def validate(contract, contract_path, root, selected=None):
    """Validate a pinned additive plan without rewriting historical contracts.

    Each retained master needs either its original r3 generation chain or exact
    root-pinned legacy registry authorization. Planned composition descriptions
    also carry independent observations of those retained bytes.
    """
    descriptor = contract.get('photo_set_expansion')
    if not isinstance(descriptor, dict) or set(descriptor) != {'path', 'sha256'}:
        raise ValueError('Additive fourth photo needs an exact expansion-plan descriptor')
    fifth = contract.get('revision') == 'scene-contract-r5'
    new_role = 'studio_fifth' if fifth else 'studio_alt'
    retained_roles = ASSET_ROLES if fifth else LEGACY_ASSET_ROLES
    source_roles = FIFTH_SOURCE_ROLES if fifth else SOURCE_ROLES
    if contract.get('revision') not in {'scene-contract-r4', 'scene-contract-r5'} or contract.get('role') != new_role:
        raise ValueError('Expansion plan belongs only to a new r4 studio_alt photograph')
    path = _file(root, str((Path(contract_path).parent / descriptor['path']).resolve()), descriptor['sha256'])
    plan = json.loads(path.read_text())
    if (plan.get('revision') != ('photo-set-expansion-r2' if fifth else REVISION) or plan.get('job') != contract.get('job')
            or plan.get('new_role') != new_role):
        raise ValueError('Expansion plan revision, job or new role differs')
    if plan.get('palette') != contract.get('palette') or plan.get('set_variety') != contract.get('set_variety'):
        raise ValueError('Expansion plan must bind the same shared palette and four-role composition plan')
    if set(plan.get('set_variety') or {}) != set(source_roles):
        raise ValueError('Expansion plan must describe all four source roles')
    retained = plan.get('existing_masters')
    if not isinstance(retained, dict) or set(retained) != set(retained_roles):
        raise ValueError('Expansion plan must bind exactly the three retained masters')
    cards = plan.get('retained_card_manifest') or {}
    cards_path = _file(root, cards.get('path'), cards.get('sha256'))
    manifest = json.loads(cards_path.read_text())
    if manifest.get('job') != plan['job'] or manifest.get('revision') != 'scent-card-variants-r2':
        raise ValueError('Expansion needs the exact retained dual-card manifest for this job')
    entries = [*manifest.get('variants', []), *manifest.get('missing_variants', [])]
    scents = {v.get('scent_key') for v in entries}
    if not scents or any(not isinstance(s, str) or not s for s in scents):
        raise ValueError('Retained card manifest must bind explicit scent identities')
    coverage = {}
    for v in entries:
        source_role = v.get('source_photo_role')
        asset_role = 'detail' if source_role == 'studio' else source_role
        key = (v.get('scent_key'), source_role, v.get('layout_design'))
        if asset_role not in retained or v.get('master_sha256') != retained[asset_role].get('sha256') or key in coverage:
            raise ValueError('Retained card manifest source identities differ from the expansion masters')
        coverage[key] = v['master_sha256']
    expected = {(s, r, layout) for s in scents for r in source_roles[:-1]
                for layout in ('square-blur-r1','square-surround-r1')}
    if set(coverage) != expected:
        raise ValueError('Retained card manifest must account for both layouts of all three masters per scent')
    # Computed from the immutable historical manifest, never from proposed new cards.
    plan = {**plan, 'required_scent_keys': sorted(scents)}
    import image_request
    import image_qa
    cfg = json.loads((Path(root) / 'config/workflow.json').read_text())
    masters = []
    for role, record in retained.items():
        source_role = 'studio' if role == 'detail' else role
        if not isinstance(record, dict):
            raise ValueError('Expansion retained master record required')
        master = _file(root, record.get('path'), record.get('sha256'))
        masters.append(record['sha256'])
        if selected is not None:
            assets = selected.get(role) or []
            if len(assets) != 1 or assets[0].get('master_sha256') != record['sha256']:
                raise ValueError('Expansion retained selected master changed: ' + role)
        observation = record.get('observed') or {}
        try:
            timestamp = datetime.fromisoformat(observation.get('checked_at', ''))
        except (TypeError, ValueError):
            raise ValueError('Expansion retained observation timestamp required')
        if (not timestamp.tzinfo or not observation.get('reviewer') or observation.get('independent_review') is not True
                or not isinstance(observation.get('description'), str) or len(observation['description'].strip()) < 30
                or observation.get('composition') != plan['set_variety'][source_role]):
            raise ValueError('Expansion needs independent observations of each retained composition')
        proof = record.get('provenance') or {}
        if proof.get('kind') == 'generation_binding':
            binding = _file(root, proof.get('path'), proof.get('sha256'))
            chain = image_request.verify_chain(binding, root=root, master_path=master,
                                               expected_master_sha256=record['sha256'])
            if chain['job'] != plan['job'] or chain['role'] != source_role or chain['contract_revision'] not in ({'scene-contract-r3', 'scene-contract-r4'} if fifth else {'scene-contract-r3'}):
                raise ValueError('Expansion retained generation chain belongs to a different job, role or revision')
        elif proof.get('kind') == 'legacy_registry':
            policy = cfg.get('image_qa_policy') or {}
            registry = _file(root, proof.get('path'), proof.get('sha256'))
            expected = (Path(root) / policy.get('legacy_registry', '')).resolve()
            if registry != expected or proof['sha256'] != policy.get('legacy_registry_sha256'):
                raise ValueError('Expansion legacy registry is not the current root-pinned registry')
            entries, error = image_qa.load_legacy(root, policy)
            if error or (plan['job'], record['sha256'], source_role) not in image_qa.legacy_master_sources(entries.values()):
                raise ValueError('Expansion legacy master lacks exact job/source authorization')
        else:
            raise ValueError('Expansion retained master needs authenticated provenance')
    if len(set(masters)) != len(retained_roles):
        raise ValueError('Expansion must retain three distinct master photographs')
    return plan

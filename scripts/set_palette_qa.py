"""Observed palette cohesion for the three selected perfume photographs.

This criterion is mandatory independently of ordinary advisory visual QA. A written
generation palette is not evidence: the root records an independent review of the
actual hero/detail/extra masters in job evidence under ``palette_review``.
"""
import re
import copy
import json
from datetime import datetime
from pathlib import Path

import image_qa
from photo_set import ASSET_ROLES, FIFTH_ASSET_ROLES, required_roles

REVISION = 'set-palette-r1'
ROLES = ('hero', 'detail', 'extra')
SOURCE_TO_SET_ROLE = {'hero': 'hero', 'studio': 'detail', 'extra': 'extra', 'studio_alt': 'studio_alt', 'studio_fifth': 'studio_fifth'}


def enforced(policy):
    return isinstance(policy, dict) and policy.get('enforce') is True


def master_issues(root, finals, roles=None):
    """Hash actual selected source photographs, including legacy masters."""
    issues = []
    selected_contracts = {}
    expansion = None
    new_role = 'studio_fifth' if 'studio_fifth' in finals else 'studio_alt'
    fourth = finals.get(new_role) or []
    if len(fourth) == 1 and fourth[0].get('generation_binding'):
        try:
            import image_request
            fourth_chain = image_request.verify_chain(fourth[0]['generation_binding'], root=root,
                expected_master_sha256=fourth[0].get('master_sha256'))
            if 'photo_set_expansion' in fourth_chain['contract']:
                from photo_set_expansion import validate as validate_expansion
                expansion = validate_expansion(fourth_chain['contract'], Path(root)/fourth_chain['contract_path'], root, selected=finals)
        except (ValueError, OSError, KeyError, TypeError):
            issues.append('Additive fourth-photo expansion evidence is missing, stale or inconsistent')
    roles = roles or (FIFTH_ASSET_ROLES if 'studio_fifth' in finals else ASSET_ROLES if 'studio_alt' in finals else ROLES)
    for role in roles:
        selected = finals.get(role) or []
        if len(selected) != 1:
            issues.append(f'Palette {role}: select exactly one photograph')
            continue
        asset = selected[0]
        try:
            master = image_qa._inside(root, asset.get('master_path'))
            # Historical assets keep the exact native path on their retained
            # scene-contract descriptor rather than at the asset's top level.
            descriptor = asset.get('scene_contract') or {}
            if not master and isinstance(descriptor, dict) and descriptor.get('master_sha256') == asset.get('master_sha256'):
                contract = image_qa._inside(root, descriptor.get('path'))
                if contract and image_qa._sha(contract) == descriptor.get('sha256'):
                    master = image_qa._inside(root, descriptor.get('master_path'))
            # Export manifests also retain a source path tied to this exact file
            # and native hash. Resolve only its matching record, never by search.
            if not master:
                manifest = image_qa._inside(root, asset.get('export_manifest'))
                if manifest:
                    data = json.loads(manifest.read_text())
                    records = data.get('exports', []) if isinstance(data, dict) else []
                    matches = [r for r in records if isinstance(r, dict)
                               and r.get('output_sha256') == (asset.get('file') or {}).get('sha256')
                               and r.get('source_sha256') == asset.get('master_sha256')]
                    if len(matches) == 1:
                        master = image_qa._inside(root, matches[0].get('source'))
            if not master and asset.get('generation_binding'):
                import image_request
                chain = image_request.verify_chain(asset['generation_binding'], root=root,
                                                  expected_master_sha256=asset.get('master_sha256'))
                master = image_qa._inside(root, chain['master_path'])
            if 'studio_alt' in roles and (expansion is None or role == new_role):
                import image_request
                chain = image_request.verify_chain(asset.get('generation_binding'), root=root, expected_master_sha256=asset.get('master_sha256'))
                expected = 'studio' if role == 'detail' else role
                if chain['role'] != expected or chain['contract_revision'] != ('scene-contract-r5' if 'studio_fifth' in roles else 'scene-contract-r4'):
                    issues.append(f'Palette {role}: four-photo sets require the matching r4 request')
                selected_contracts[role] = chain['contract']
            if not master or image_qa._sha(master) != asset.get('master_sha256'):
                issues.append(f'Palette {role}: actual master file missing or hash changed')
        except (ValueError, OSError, KeyError, TypeError):
            issues.append(f'Palette {role}: actual master identity could not be verified')
    if 'studio_alt' in roles:
        masters = [(finals.get(r) or [{}])[0].get('master_sha256') for r in roles]
        if len(set(masters)) != len(roles):
            issues.append('Four-photo set must use four distinct photograph masters')
        if selected_contracts and expansion is None:
            first = next(iter(selected_contracts.values()))
            mismatch = any(c.get('set_variety') != first.get('set_variety') or c.get('palette') != first.get('palette')
                           or c.get('job') != first.get('job') for c in selected_contracts.values())
            has_repair = any(a.get('photo_set_repair') for rows in finals.values() for a in rows)
            if has_repair:
                try:
                    from photo_set_repair import validate
                    validate(root, finals)
                except (ValueError, OSError, KeyError, TypeError) as exc:
                    issues.append('Four-photo repair lineage invalid: ' + str(exc))
            elif mismatch:
                issues.append('Four-photo contracts must share the same job, palette and complete composition plan')
    return issues


def evaluate(job, asset, context, policy, set_masters, review, source_issues=(), root=None):
    """Return a computed exact-file gate; no legacy or fallback exemptions."""
    gate = {'ok': False, 'sha256': (asset.get('file') or {}).get('sha256'),
            'context': context, 'revision': policy.get('revision', REVISION),
            'masters': dict(set_masters), 'issues': []}
    issues = gate['issues']
    issues.extend(source_issues)
    if root is not None:
        issue = image_qa.derivation_issue(root, asset)
        if issue:
            issues.append('Palette derivative identity: ' + issue)
    roles = required_roles(job, selected=set_masters)
    if set(set_masters) != set(roles) or any(
            not isinstance(set_masters.get(r), str)
            or not re.fullmatch(r'[0-9a-f]{64}', set_masters[r]) for r in roles):
        issues.append('Palette review needs one current master each: ' + ', '.join(roles))
    source_role = SOURCE_TO_SET_ROLE.get(image_qa.source_photo_role(asset))
    if not source_role or asset.get('master_sha256') != set_masters.get(source_role):
        issues.append('Photograph derivative uses a master outside the reviewed selected set')
    if not isinstance(review, dict):
        issues.append('Observed complete-set palette review missing')
        return gate
    gate['review'] = copy.deepcopy(review)
    if review.get('revision') != gate['revision'] or review.get('job') != job['id']:
        issues.append('Palette review belongs to a different job or revision')
    if review.get('context') != context:
        issues.append('Palette review belongs to a different product/brief context')
    if review.get('masters') != set_masters:
        issues.append('Palette review is stale: selected photograph master hashes changed')
    if not isinstance(review.get('reviewer'), str) or not review['reviewer'].strip():
        issues.append('Palette reviewer identity missing')
    try:
        checked = datetime.fromisoformat(review.get('checked_at', ''))
        if checked.tzinfo is None:
            raise ValueError('timezone missing')
    except (TypeError, ValueError):
        issues.append('Palette review timestamp with timezone required')
    observed = review.get('observed')
    for section in (*roles, 'comparison'):
        value = observed.get(section) if isinstance(observed, dict) else None
        if not isinstance(value, str) or len(value.strip()) < image_qa.MIN_OBSERVATION:
            issues.append(f'Palette {section}: describe actual observed colors and cohesion')
    if review.get('outcome') != 'pass':
        issues.append('Observed palette cohesion failed or is unreviewed; regenerate before delivery')
    if not isinstance(review.get('diagnosis'), str) or not review['diagnosis'].strip():
        issues.append('Palette diagnosis missing')
    gate['ok'] = not issues
    return gate


def release_ready(asset, context):
    """Run before advisory, manual and fallback release paths."""
    if not asset.get('palette_qa_required'):
        return True
    gate = asset.get('palette_qa_gate') or {}
    return (gate.get('ok') is True and bool((asset.get('file') or {}).get('sha256'))
            and gate.get('sha256') == asset['file']['sha256'] and gate.get('context') == context)

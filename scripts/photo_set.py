"""Versioned photo-role membership; exact grandfathering preserves produced sets."""
LEGACY_SOURCE_ROLES = ('hero', 'studio', 'extra')
SOURCE_ROLES = (*LEGACY_SOURCE_ROLES, 'studio_alt')
LEGACY_ASSET_ROLES = ('hero', 'detail', 'extra')
ASSET_ROLES = (*LEGACY_ASSET_ROLES, 'studio_alt')
REVISION = 'four-photos-r1'
FIFTH_REVISION = 'five-photos-r1'
FIFTH_SOURCE_ROLES = (*SOURCE_ROLES, 'studio_fifth')
FIFTH_ASSET_ROLES = (*ASSET_ROLES, 'studio_fifth')


# Applied only to explicitly enrolled work from the next reference run. Historical
# jobs/contracts retain their original four/five-role and naming interpretation.
ALL_ITEMS_WORKFLOW = 'all-items-five-r1'
ALL_ITEMS_FIRST_DATE = '2026-10-12'  # User froze October 5-11; no current-week expansion.


def workflow_fields(record):
    if record.get('photo_workflow_revision') != ALL_ITEMS_WORKFLOW:
        return {}
    return {'photo_workflow_revision': ALL_ITEMS_WORKFLOW,
            'photo_set_revision': FIFTH_REVISION, 'delivery_naming_revision': FIFTH_REVISION}


def validate_enrollment(record, posting_date):
    fields = workflow_fields(record)
    if fields:
        from datetime import date
        if date.fromisoformat(str(posting_date)) < date.fromisoformat(ALL_ITEMS_FIRST_DATE):
            raise ValueError('Current week is frozen; all-item five-photo enrollment starts 2026-10-12')
    return fields


def validate_all_items_contract(d):
    if not workflow_fields(d):
        return False
    if (d.get('revision') != 'scene-contract-r5'
            or d.get('posting_date', '') < ALL_ITEMS_FIRST_DATE
            or any(d.get(k) != v for k,v in workflow_fields(d).items())):
        raise ValueError('Next-run five-photo contract needs r5, sequential naming and posting date 2026-10-12 onward')
    return True


def require_next_run_contract(d, root, run_id):
    from pathlib import Path
    import json
    path = Path(root) / 'data/state/active-reference-run.json'
    active = json.loads(path.read_text()) if path.exists() else {}
    if workflow_fields(active):
        if run_id != active.get('run_id') or not validate_all_items_contract(d):
            raise ValueError('Next workflow run requires five photographs for every item and sequential naming')
    elif workflow_fields(d):
        validate_all_items_contract(d)


def required_roles(job, evidence=None, config=None, selected=None):
    # Ambiguous intake rows remain visible while dashboard blocks their entire
    # release set. Do not infer a category or validate them as finished products.
    if job.get('product_type') == 'unresolved':
        return LEGACY_ASSET_ROLES
    evidence = evidence or {}
    policy = (config or {}).get('photo_set_policy') or {}
    if workflow_fields(job) or workflow_fields(evidence):
        validate_enrollment(job if workflow_fields(job) else evidence,
                            job.get('posting_date') or job.get('date') or evidence.get('posting_date'))
        return FIFTH_ASSET_ROLES
    explicit = job.get('photo_set_revision', evidence.get('photo_set_revision'))
    fifth_policy = (config or {}).get('fifth_photo_policy') or {}
    from product_types import product_type
    if product_type(job) == 'jewelry':
        if explicit == FIFTH_REVISION or 'studio_fifth' in (selected or {}):
            raise ValueError('Jewelry requires exactly four photographs')
        return ASSET_ROLES
    eligible = (product_type(job) == 'perfume' and
                str(job.get('posting_date') or job.get('date') or '')[:10] >= '2026-10-05')
    if ('studio_fifth' in (selected or {}) or explicit == FIFTH_REVISION) and not eligible:
        raise ValueError('Five-photo sets require a perfume dated 2026-10-05 onward')
    if ('studio_fifth' in (selected or {}) or explicit == FIFTH_REVISION or
            (eligible and fifth_policy.get('enabled') is True and
             fifth_policy.get('revision') == FIFTH_REVISION)):
        return FIFTH_ASSET_ROLES
    fourth = (explicit == REVISION or 'studio_alt' in (selected or {}) or
              (policy.get('enabled') is True and policy.get('revision') == REVISION
               and job.get('id') not in policy.get('legacy_job_ids', [])))
    return ASSET_ROLES if fourth else LEGACY_ASSET_ROLES


def contract_roles(revision):
    if revision == 'scene-contract-r5':
        return FIFTH_SOURCE_ROLES
    return SOURCE_ROLES if revision == 'scene-contract-r4' else LEGACY_SOURCE_ROLES


def accepts_contract(policy, revision):
    allowed = policy.get('accepted_scene_contract_revisions')
    if allowed is not None:
        return isinstance(allowed, list) and revision in allowed
    return not policy.get('scene_contract_revision') or revision == policy['scene_contract_revision']

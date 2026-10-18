"""Exact-master observed QA for product photographs and the cards derived from them.

Active only when the root sets config image_qa_policy.enforce. Then every product-photo
deliverable (hero, detail, extra, notes, still story) needs either:

  * a legacy registry entry for its exact asset id, role, job, file sha256 and master
    sha256 (root-generated, compatibility only; it never certifies the new standard), or
  * a new deterministic derivative (crop, card reflow) of a historical master that the
    pinned registry authorizes for the same job and source photograph, with a derivation
    receipt for the exact new file and fresh observed QA. No generation request is
    invented for the historical master; the gate records mode legacy_master_derivative, or
  * a derivation receipt tying the file to its master, a bound r3 generation request
    for that master, and an independent QA record with `image_qa_revision` and an
    `observed` block that describes what the actual master shows.

The gate checks evidence identity and completeness. It cannot judge beauty or realism;
the reviewer's written observations and outcome are that judgment. Celebrity cards,
collections and video are outside this gate.
"""
import hashlib
import json
import re
from pathlib import Path

PHOTO_ROLES = {'hero', 'detail', 'extra', 'studio_alt', 'studio_fifth', 'notes', 'story'}
SET_ROLES = ('hero', 'detail', 'extra')
OBSERVED_SECTIONS = ('lighting', 'background_realism', 'scene_transmission', 'crop_context', 'set_comparison', 'week_comparison')
OUTCOMES = {'pass', 'fail'}
# Which generated photograph each deliverable role is derived from. Notes cards follow their
# photo_variant (the original card uses the distinct third photograph).
SOURCE_PHOTO_ROLE = {'hero': 'hero', 'story': 'hero', 'detail': 'studio', 'extra': 'extra', 'studio_alt': 'studio_alt', 'studio_fifth': 'studio_fifth'}
NOTES_VARIANT_ROLE = {None: 'extra', 'scent-photo': 'extra', 'context': 'hero', 'studio': 'studio'}
BLUR_DESIGN = 'square-blur-r1'
SURROUND_DESIGN = 'square-surround-r1'


def is_square_card(asset):
    return asset.get('scent_card_design') in {BLUR_DESIGN, SURROUND_DESIGN}


def is_blur_card(asset):
    return asset.get('scent_card_design') == BLUR_DESIGN


def source_photo_role(asset):
    from story_byte_reuse import claimed, source_role
    if claimed(asset):
        return source_role(asset)
    if asset.get('role') == 'notes':
        if is_square_card(asset):
            return asset.get('source_photo_role')
        return NOTES_VARIANT_ROLE.get(asset.get('photo_variant'))
    return SOURCE_PHOTO_ROLE.get(asset.get('role'))
MIN_OBSERVATION = 30


def _sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def _inside(root, rel):
    if not rel:
        return None
    p = (Path(root) / rel).resolve()
    return p if p.is_relative_to(Path(root).resolve()) and p.is_file() else None


def enforced(policy):
    return bool(policy and policy.get('enforce'))


def load_legacy(root, policy):
    """Exact legacy entries keyed by (job, asset id); a changed registry grants nothing.

    Asset ids recur across jobs when a set is reused on another date, so the job is part
    of the key.
    """
    path = _inside(root, policy.get('legacy_registry'))
    if not path:
        return {}, None
    if policy.get('legacy_registry_sha256') and _sha(path) != policy['legacy_registry_sha256']:
        return {}, 'Legacy registry changed since the root activated it'
    data = json.loads(path.read_text())
    return {(e.get('job'), e['asset_id']): e for e in data.get('entries', []) if e.get('asset_id')}, None


def legacy_master_sources(entries):
    """(job, master sha256, source photograph) triples the pinned registry authorizes.

    Only entries whose source photograph is unambiguous count: hero/story/detail/extra by
    role, notes only when the entry records its photo_variant.
    """
    out = set()
    for e in entries:
        if e.get('role') == 'notes' and 'photo_variant' not in e:
            continue
        source = source_photo_role(e)
        if source and e.get('job') and e.get('master_sha256'):
            out.add((e['job'], e['master_sha256'], source))
    return out


def derivation_issue(root, asset):
    """The delivered file must be a recorded derivative of the asset's declared master."""
    if is_square_card(asset):
        try:
            from scent_card_variants import verify_card_asset
            verify_card_asset(root, asset, job_id=None)
        except (ValueError, OSError, KeyError, TypeError, json.JSONDecodeError) as exc:
            return 'square card derivation evidence: ' + str(exc)
        return None
    sha256, master = (asset.get('file') or {}).get('sha256'), asset.get('master_sha256')
    if not isinstance(sha256, str) or not sha256 or not isinstance(master, str) or not master:
        return 'file and master sha256 are required for derivation evidence'
    for field in ('export_manifest', 'layout_receipt'):
        if asset.get(field) is not None and not isinstance(asset[field], str):
            return f'{field} must be a path string'
    manifest = _inside(root, asset.get('export_manifest'))
    if manifest:
        try:
            data = json.loads(manifest.read_text())
        except (OSError, ValueError):
            return 'export manifest is unreadable or invalid JSON'
        exports = data.get('exports', []) if isinstance(data, dict) else data
        if not isinstance(exports, list) or any(not isinstance(e, dict) for e in exports):
            return 'export manifest must contain a list of record objects'
        # Historical card assets stored their list-form layout receipt under
        # export_manifest. Accept its exact file/scene pair, not a guessed master.
        hits = [(e, 'source_sha256') for e in exports if e.get('output_sha256') == sha256]
        if isinstance(data, list):
            hits += [(e, 'scene_sha256') for e in exports if e.get('sha256') == sha256]
        if not hits:
            return 'export manifest does not record this exact file'
        if len(hits) != 1:
            return 'export manifest ambiguously records this exact file'
        hit, source_key = hits[0]
        return None if hit.get(source_key) == master else 'file was derived from a different master'
    receipt = _inside(root, asset.get('layout_receipt'))
    if receipt:
        try:
            records = json.loads(receipt.read_text())
        except (OSError, ValueError):
            return 'layout receipt is unreadable or invalid JSON'
        if not isinstance(records, list) or any(not isinstance(r, dict) for r in records):
            return 'layout receipt must contain a list of record objects'
        hits = [r for r in records if r.get('sha256') == sha256]
        if not hits:
            return 'layout receipt does not record this exact card'
        if len(hits) != 1:
            return 'layout receipt ambiguously records this exact card'
        return None if hits[0].get('scene_sha256') == master else 'card panel came from a different master'
    return 'no export manifest or layout receipt binds this file to its master'


def _observation(section, minimum=MIN_OBSERVATION):
    return isinstance(section, dict) and section.get('outcome') in OUTCOMES and \
        isinstance(section.get('observation'), str) and len(section['observation'].strip()) >= minimum


def observed_issues(asset, chain, observed, set_masters, ledger, week, job, checked_at, profiles):
    """Planned-vs-actual record for one exact master. Returns a list of issues."""
    issues = []
    if not isinstance(observed, dict):
        return ['observed QA block missing']
    if observed.get('master_sha256') != asset.get('master_sha256'):
        issues.append('observations are for a different master')
    if is_square_card(asset):
        if observed.get('card_scene_sha256') != asset.get('card_scene_sha256') or not asset.get('card_scene_sha256'):
            issues.append('square card observations are for a different composited scene')
        layout_observation = 'blur_transition' if is_blur_card(asset) else 'surround_layout'
        for name in (layout_observation, 'text_readability'):
            if not _observation(observed.get(name)):
                issues.append(f'{name}: observation and pass/fail outcome required')
            elif observed[name]['outcome'] != 'pass':
                issues.append(f'{name}: reviewer recorded a failure')
        transition = observed.get(layout_observation) or {}
        if transition.get('bottle_and_contact_clear') is not True:
            issues.append(layout_observation + ': confirm the bottle and its supporting contact remain clear')
        if is_blur_card(asset):
            if transition.get('full_blur_before_content') is not True:
                issues.append('blur_transition: confirm the transition finishes before the content')
        else:
            for key in ('no_added_blur', 'logo_top_center', 'sourced_group_placement', 'ingredients_clear_of_product'):
                if transition.get(key) is not True:
                    issues.append('surround_layout: confirm ' + key)
        if (observed.get('text_readability') or {}).get('mobile_width_px') != 360:
            issues.append('text_readability: inspect the square card at 360 px width')
    if chain is None:
        # Historical master: there is no request/contract to quote, and none may be claimed.
        if observed.get('legacy_master') is not True or observed.get('request_id') or observed.get('scene_contract_sha256'):
            issues.append('observations of a historical master must say legacy_master: true and claim no request/contract')
    elif observed.get('request_id') != chain['request_id'] or observed.get('scene_contract_sha256') != chain['contract_sha256']:
        issues.append('observations are not bound to the current request/contract')
    for name in OBSERVED_SECTIONS:
        if not _observation(observed.get(name)):
            issues.append(f'{name}: observation and pass/fail outcome required')
        elif observed[name]['outcome'] != 'pass':
            issues.append(f'{name}: reviewer recorded a failure')
    contract = chain['contract'] if chain else None
    from product_types import product_type
    if contract and product_type(contract) == 'handbag':
        from handbag_photo import observed_identity_issues
        issues += observed_identity_issues(observed, contract)
    if contract and product_type(contract) == 'jewelry':
        from jewelry_photo import observed_identity_issues as jewelry_issues
        issues += jewelry_issues(observed, contract)
    light = observed.get('lighting') or {}
    planned = [contract['lighting']['dominant_effect'], *contract['lighting']['visible_consequences']] if contract else []
    if contract and light.get('intended') != contract['lighting']['dominant_effect']:
        issues.append('lighting.intended must quote the contract dominant_effect')
    # Quoting the plan to confirm it is fine; the observation must still add what the image shows.
    own = ' '.join(str(light.get('observation', '')).lower().split())
    for p in planned:
        own = own.replace(' '.join(p.lower().split()), ' ')
    if len(re.sub(r'[^a-z0-9]+', '', own)) < MIN_OBSERVATION * 2 // 3:
        issues.append('lighting observation repeats the plan; describe what the actual image shows')
    transmission = observed.get('scene_transmission') or {}
    if contract and contract['materials']['transmitting_regions'].strip().lower() == 'none' and transmission.get('outcome') == 'pass' \
            and transmission.get('opaque_confirmed') is not True and 'opaque' not in str(transmission.get('observation', '')).lower():
        issues.append('scene_transmission: confirm (opaque_confirmed: true) that the opaque bottle shows no transmission')
    crop = observed.get('crop_context') or {}
    if not set(profiles) <= set(crop.get('profiles_inspected') or []):
        issues.append('crop_context: inspect every required export profile')
    current = {r: m for r, m in set_masters.items() if m}
    if (observed.get('set_comparison') or {}).get('masters') != current:
        issues.append('set comparison is stale: compare the current hero/detail/extra masters')
    wc = observed.get('week_comparison') or {}
    compared = set(wc.get('compared') or [])
    # A master may be reused by several jobs. Retiring one use must not hide
    # another still-current use, and a later row cannot overwrite that evidence.
    current_entries = [e for e in ledger.get('entries', []) if e.get('master_sha256')
                       and e.get('recorded_at', '') <= checked_at
                       and not (e.get('superseded_at') and e['superseded_at'] <= checked_at)]
    current_hashes = {e['master_sha256'] for e in current_entries}
    stale = compared - current_hashes
    if stale:
        issues.append('week comparison is stale: compared masters were not current at review time')
    due = {e['master_sha256'] for e in current_entries if e.get('iso_week') == week and e.get('job') != job}
    if due - compared:
        issues.append(f'week comparison is missing {len(due - compared)} current master(s) of {week}')
    nearest = wc.get('nearest') or {}
    if due and (nearest.get('master_sha256') not in compared or not isinstance(nearest.get('difference'), str)
                or len(nearest['difference'].strip()) < MIN_OBSERVATION):
        issues.append('week comparison: name the nearest master and the observed difference')
    if observed.get('outcome') != 'pass':
        issues.append('reviewer outcome is not pass')
    if not isinstance(observed.get('diagnosis'), str) or not observed['diagnosis'].strip():
        issues.append('diagnosis required (what is wrong, or why nothing is)')
    return issues


def evaluate(root, job, asset, context, policy, set_masters, ledger, legacy, legacy_error=None):
    """Gate record for one decorated asset; release_ready trusts only ok + exact sha/context."""
    gate = _evaluate(root, job, asset, context, policy, set_masters, ledger, legacy, legacy_error)
    if gate['issues'] and gate.get('legacy_note'):
        gate['issues'].insert(0, gate['legacy_note'])
    return gate


def provenance_ready(root, job, asset, context, policy, legacy, legacy_error=None):
    """Identity/provenance only. Never marks the observed QA record as passed."""
    return _evaluate(root, job, asset, context, policy, {}, [], legacy, legacy_error, advisory=True)


def _evaluate(root, job, asset, context, policy, set_masters, ledger, legacy, legacy_error=None, advisory=False):
    import image_request
    from image_set_direction import iso_week
    file = asset.get('file') or {}
    gate = {'ok': False, 'mode': 'observed', 'sha256': file.get('sha256'), 'context': context,
            'policy_revision': policy.get('revision'), 'issues': []}
    from product_types import product_type
    try:
        handbag_job = product_type(job) == 'handbag'
        jewelry_job = product_type(job) == 'jewelry'
    except ValueError as exc:
        gate['issues'].append(str(exc))
        return gate
    if handbag_job and (not asset.get('generation_binding') or not job.get('handbag_identity')):
        gate['issues'].append('Handbag requires current source identity and authenticated generation binding')
        return gate
    if jewelry_job and (not asset.get('generation_binding') or not job.get('jewelry_identity')):
        gate['issues'].append('Jewelry requires current source identity and authenticated generation binding')
        return gate
    import identity_gate  # AGENTS r140: marked bytes never pass this route, whatever evidence the asset declares
    try:
        identity_gate.refuse_marked_master(asset.get('master_sha256'), 'normal, required or prepared delivery', root)
    except ValueError as exc:
        gate['issues'].append(str(exc))
        return gate
    if legacy_error:
        gate['issues'].append(legacy_error)
    from story_byte_reuse import claimed
    if claimed(asset) and not asset.get('generation_binding'):
        gate['issues'].append('Story byte reuse requires authenticated generation evidence')
        return gate
    entry = legacy.get((job['id'], asset.get('asset_id')))
    if entry and not claimed(asset) and not is_square_card(asset) and not legacy_error and not handbag_job and not jewelry_job:
        if (entry.get('job'), entry.get('role'), entry.get('sha256'), entry.get('master_sha256')) == \
                (job['id'], asset.get('role'), file.get('sha256'), asset.get('master_sha256')):
            return {**gate, 'ok': True, 'mode': 'legacy_compatibility', 'legacy_basis': entry.get('basis')}
        else:
            # Informational: changed bytes may still pass under the observed standard below.
            gate['legacy_note'] = 'legacy entry does not match these exact bytes/master; new QA standard applies'
    qa = asset.get('qa') or {}
    if is_square_card(asset):
        try:
            from scent_card_variants import verify_card_asset
            verify_card_asset(root, asset, job_id=job['id'])
        except (ValueError, OSError, KeyError, TypeError, json.JSONDecodeError) as exc:
            gate['issues'].append('square card identity evidence: ' + str(exc))
    if not advisory and qa.get('image_qa_revision') != policy.get('revision'):
        gate['issues'].append(f"QA record lacks image_qa_revision {policy.get('revision')}")
    if not asset.get('master_sha256'):
        gate['issues'].append('declared master_sha256 missing')
        return gate
    issue = derivation_issue(root, asset)
    if issue:
        gate['issues'].append(issue)
    profiles = [asset['export_profile']] if asset.get('export_profile') else []
    week, checked_at = iso_week(job['date']), qa.get('checked_at') or ''
    if not asset.get('generation_binding'):
        # A new deterministic derivative of a retained historical master. Only a master the
        # pinned registry authorizes for this job and this source photograph qualifies.
        if (job['id'], asset['master_sha256'], source_photo_role(asset)) not in legacy_master_sources(legacy.values()):
            gate['issues'].append('generation evidence: no bound request, and the legacy registry does not authorize '
                                  f"this master for {job['id']}/{source_photo_role(asset)} photograph")
            return gate
        gate['mode'] = 'legacy_master_derivative'
        if not advisory:
            gate['issues'] += observed_issues(asset, None, qa.get('observed'), set_masters, ledger, week,
                                              job['id'], checked_at, profiles)
        gate['ok'] = not gate['issues']
        return gate
    try:
        chain = image_request.verify_chain(asset.get('generation_binding') or '', root=root,
                                           expected_master_sha256=asset['master_sha256'])
    except (ValueError, OSError, KeyError, TypeError, json.JSONDecodeError) as exc:
        gate['issues'].append('generation evidence: ' + str(exc))
        return gate
    import identity_gate  # AGENTS r140: this route carries no identity gate
    try:
        identity_gate.refuse_ungated_route(chain.get('contract') or {}, 'normal, required or prepared delivery')
    except ValueError as exc:
        gate['issues'].append(str(exc))
        gate['ok'] = False
        return gate
    from photo_set import accepts_contract
    from product_types import product_type
    try:
        category = product_type(chain['contract'])
        if category == 'handbag' and (not handbag_job or chain['contract'].get('handbag_identity') != job.get('handbag_identity')):
            gate['issues'].append('Handbag generation identity differs from current selected product')
        if category == 'jewelry' and (not jewelry_job or chain['contract'].get('jewelry_identity') != job.get('jewelry_identity')):
            gate['issues'].append('Jewelry generation identity differs from current selected product')
        for record in (job, asset):
            if record.get('product_type') is not None and product_type(record) != category:
                gate['issues'].append('Product category differs from authenticated generation contract')
    except ValueError as exc:
        gate['issues'].append(str(exc))
    if not accepts_contract(policy, chain['contract_revision']):
        gate['issues'].append('scene contract revision is not current')
    if chain['job'] != job['id']:
        gate['issues'].append(f"generation request belongs to job {chain['job']}, not {job['id']}")
    from story_byte_reuse import claimed, verify as verify_story_reuse
    if claimed(asset):
        try:
            verify_story_reuse(root, job, asset, chain, context)
        except (ValueError, OSError, KeyError, TypeError, json.JSONDecodeError) as exc:
            gate['issues'].append(str(exc))
    if chain['role'] != source_photo_role(asset):
        gate['issues'].append(f"generation request is for the {chain['role']} photograph; this {asset.get('role')} "
                              f"derives from the {source_photo_role(asset)} photograph")
    if not advisory:
        gate['issues'] += observed_issues(asset, chain, qa.get('observed'), set_masters, ledger, week,
                                          job['id'], checked_at, profiles)
    gate['request_id'] = chain['request_id']
    gate['ok'] = not gate['issues']
    return gate

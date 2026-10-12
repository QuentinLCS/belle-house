"""Pinned, role-scoped lineage for immutable four-photo composition-plan repairs.

This proves local evidence consistency, not provider execution or visual approval.
All palette, observed QA, identity and crop gates continue independently.
"""
import hashlib
import json
from pathlib import Path

ROLES = ('hero', 'studio', 'extra', 'studio_alt')
ASSET_ROLE = {'hero': 'hero', 'studio': 'detail', 'extra': 'extra', 'studio_alt': 'studio_alt'}
REVISION = 'photo-set-repair-r1'
CLOSED_TRANSITION = 'limmensite-100ml-closed-case-r75-r1'


def _closed_reference_transition(root, original, selected, original_path, selected_path, repair):
    """One audited r75 replacement, not a general reference-substitution permission."""
    _require(repair.get('closed_reference_transition') == CLOSED_TRANSITION and
             repair.get('mode') == 'regenerated', 'unknown closed-reference transition')
    _require(selected.get('generation_contract_revision') == '2026-10-04-closed-retail-case-correction-r75',
             'closed-reference transition requires exact r75 generation revision')
    _require(original.get('job') == selected.get('job') == '2026-10-05-evening' and
             original.get('role') == selected.get('role') == 'studio_alt' and
             original.get('product') == selected.get('product') ==
             'Louis Vuitton L’Immensité Eau de Parfum 100 ml', 'closed-reference product scope differs')
    a, b = _identity(original), _identity(selected)
    a.pop('product_intake_binding'); b.pop('product_intake_binding')
    _require(a == b, 'closed-reference transition changed product, source or palette')
    expected = (
        '5212b2ee43a845f1c5a15a4a94353c1d8c50f06d4f078f4dba6ece78147893aa',
        'ee43a65ed2296f1f59a3e01f3c0bf021ce6a046cfc9d6a70e5d4fac58297f91f',
        '0c07699cc4bb5c13cc480156f82489609d59e0df625f8bbb6697ee8bc6b24a71')
    old, new = original.get('product_inputs', []), selected.get('product_inputs', [])
    _require(len(old) == len(new) == 2 and old[0] == new[0], 'original bottle reference changed')
    _require([r.get('sha256') for r in old] == list(expected[:2]) and
             [r.get('sha256') for r in new] == [expected[0], expected[2]] and
             all(r.get('model_input') is True and r.get('use') == 'identity_material_only'
                 for r in old + new), 'closed-reference inputs differ from audited transition')
    # Resolve relative input/intake paths in their own immutable contract directories.
    for contract, path in ((original, original_path), (selected, selected_path)):
        for ref in contract['product_inputs']:
            _pin(root, {'path': str((path.parent / ref['path']).resolve()), 'sha256': ref['sha256']})
    intake = []
    for contract, path, expected_hash in (
            (original, original_path, '6507cf2eca097265d8e9c8e264e88c6e11cd08afb95c465b1c6db4968a4fbc93'),
            (selected, selected_path, '4b0c0965e821f10ac25aad7083b7bb976a0878356af4f715d64aece651b20667')):
        ref = contract.get('product_intake_binding') or {}
        _require(ref.get('sha256') == expected_hash, 'unaudited intake supplement')
        p = _pin(root, {'path': str((path.parent / ref['path']).resolve()), 'sha256': expected_hash})
        intake.append(json.loads(p.read_text()))
    _require(set(intake[1]) == {'set'} and set(intake[1]['set']) == {'bottle_references'},
             'closed intake changed other product facts')
    before, after = (x['set']['bottle_references'] for x in intake)
    allowed = {'views', 'supported_shots', 'closed_packaging_supplement'}
    _require({k:v for k,v in before.items() if k not in allowed} ==
             {k:v for k,v in after.items() if k not in allowed} and
             after['views'][:-1] == before['views'] and
             after['supported_shots'][:len(before['supported_shots'])] == before['supported_shots'],
             'intake is not append-only packaging evidence')
    package = selected.get('packaging_evidence') or {}
    ref = package.get('reference') or {}
    _require(package.get('packaging_state') == 'closed_assembled' and
             package.get('bottle_position') == 'outside_beside' and
             ref == after['views'][-1] and ref.get('sha256') == expected[2],
             'closed package/intake reference mismatch')
    proof = package.get('closed_reference_review') or {}
    _require(proof.get('sha256') == '11960484e38e81b49f6ed6651ac490b9f902eb234e5eec08889d5c5454a6a10b',
             'independent closed-reference approval changed')
    report = json.loads(_pin(root, proof).read_text())
    rows = [r for r in report.get('records', []) if r.get('job') == selected['job']]
    _require(report.get('independent_review') is True and len(rows) == 1,
             'independent closed-reference approval missing')
    row = rows[0]
    _require(row.get('outcome') == 'closed_package_reference_supported' and
             row.get('product') == 'Louis Vuitton L’Immensité' and row.get('size') == '100 ml' and
             row.get('concentration') == 'Eau de Parfum' and row.get('sku') == 'LP0052' and
             row['references'][0].get('sha256') == expected[2] and
             row['references'][0].get('purpose') == 'closed_cylinder_model_reference' and
             row['references'][0].get('visually_inspected_native') is True and
             row['references'][0].get('original_url') == ref.get('source_url'),
             'closed-reference review does not authenticate selected input')
    _require(after['closed_packaging_supplement'].get('independent_review') == proof,
             'intake approval differs from contract')
    return [proof, {'path': str((selected_path.parent / selected['product_intake_binding']['path']).resolve().relative_to(root)),
                    'sha256': selected['product_intake_binding']['sha256']}]


def _require(ok, message):
    if not ok:
        raise ValueError('Photo-set repair: ' + message)


def _pin(root, record):
    _require(isinstance(record, dict), 'missing evidence pin')
    p = (root / record['path']).resolve()
    _require(p.is_relative_to(root) and p.is_file(), 'evidence outside project or missing')
    _require(hashlib.sha256(p.read_bytes()).hexdigest() == record['sha256'], 'evidence hash changed')
    return p


def _identity(contract):
    result = {k: contract.get(k) for k in ('job', 'product', 'product_type', 'handbag_identity',
            'palette', 'source_schedule_binding', 'product_intake_binding')}
    if contract.get('product_type') == 'jewelry':
        result['jewelry_identity'] = contract.get('jewelry_identity')
    return result


def validate(root, finals):
    """Validate identical descriptor on all four selected primaries; return evidence."""
    import image_request
    root = Path(root).resolve()
    assets = {}
    for role in ROLES:
        rows = finals.get(ASSET_ROLE[role]) or []
        _require(len(rows) == 1, 'exactly four selected primaries required')
        assets[role] = rows[0]
    descriptor = assets['hero'].get('photo_set_repair')
    _require(descriptor and all(a.get('photo_set_repair') == descriptor for a in assets.values()),
             'all selected primaries must share the exact bridge pin')
    path = _pin(root, descriptor)
    data = json.loads(path.read_text())
    _require(data.get('revision') == REVISION, 'unsupported revision')
    originals, selected, repairs = data['original_requests'], data['selected_bindings'], data['repairs']
    _require(set(originals) == set(selected) == set(ROLES), 'complete original and selected roles required')
    _require(isinstance(repairs, dict) and 0 < len(repairs) < 4 and set(repairs) <= set(ROLES),
             'repairs must name a strict subset of roles')
    evidence = [descriptor]
    original_contracts, selected_contracts = {}, {}
    for role in ROLES:
        request_path = _pin(root, originals[role])
        request, contract = image_request.verify_request(request_path, root=root)
        _require(request['job'] == data['job'] and request['role'] == role and
                 contract.get('revision') == 'scene-contract-r4', 'wrong original job/role/revision')
        original_contracts[role] = contract
        binding_path = _pin(root, selected[role])
        _require((root / assets[role]['generation_binding']).resolve() == binding_path,
                 'selected binding differs from current asset')
        chain = image_request.verify_chain(binding_path, root=root,
                    expected_master_sha256=assets[role]['master_sha256'])
        _require(chain['job'] == data['job'] and chain['role'] == role and
                 chain['contract_revision'] == 'scene-contract-r4', 'wrong selected job/role/revision')
        selected_contracts[role] = chain['contract']
        transition = (repairs.get(role) or {}).get('closed_reference_transition')
        if transition is not None:
            _require(set(repairs) == {'studio_alt'}, 'closed-reference transition must retain all three siblings')
            evidence.extend(_closed_reference_transition(root, contract, chain['contract'],
                (root / request['contract']['path']).resolve(), (root / chain['contract_path']).resolve(), repairs[role]))
        else:
            _require(_identity(contract) == _identity(chain['contract']), 'repair changed product, source or palette')
        # Exact model-input product references cannot be dropped or substituted by a repair.
        original_inputs = {(r['sha256'], r.get('model_input'), r.get('use')) for r in contract.get('product_inputs', [])}
        selected_inputs = {(r['sha256'], r.get('model_input'), r.get('use')) for r in chain['contract'].get('product_inputs', [])}
        if transition is None:
            _require(original_inputs == selected_inputs, 'repair changed product identity reference inputs')
        evidence.extend([originals[role], selected[role]])
        if role not in repairs:
            _require(chain['request_sha256'] == originals[role]['sha256'], 'unscoped role was replaced')
        else:
            repair = repairs[role]
            _require(len(str(repair.get('reason', '')).strip()) >= 30, 'repair reason missing')
            _require(chain['request_sha256'] != originals[role]['sha256'], 'repair must select a different request')
            if repair.get('mode') == 'regenerated':
                old_path = _pin(root, repair['original_binding'])
                old = image_request.verify_chain(old_path, root=root)
                _require(old['job'] == data['job'] and old['role'] == role and
                         old['request_sha256'] == originals[role]['sha256'], 'original master not bound to anchor')
                _require(old['master_sha256'] != chain['master_sha256'], 'regeneration reused original master')
                evidence.append(repair['original_binding'])
            else:
                _require(repair.get('mode') == 'pre_generation_revision' and
                         repair.get('original_binding') is None,
                         'unknown repair mode or fabricated prior master')
                _require(not (request_path.parent / 'binding.json').exists(),
                         'pre-generation revision conceals an existing original binding')
    anchor = original_contracts['hero']['set_variety']
    _require(set(anchor) == set(ROLES), 'incomplete original composition plan')
    identity = _identity(original_contracts['hero'])
    for role, contract in original_contracts.items():
        _require(_identity(contract) == identity and contract['set_variety'] == anchor and
                 contract['composition'] == anchor[role], 'original requests lack one coherent plan')
    for role, contract in selected_contracts.items():
        plan = contract['set_variety']
        _require(set(plan) == set(ROLES) and plan[role] == contract['composition'],
                 'selected role differs from its own authenticated plan')
        for other in ROLES:
            allowed = [anchor[other]]
            if other in repairs:
                allowed.append(selected_contracts[other]['composition'])
            _require(plan[other] in allowed, 'unscoped or unrelated composition-plan revision')
    from itertools import combinations
    from image_set_direction import COMPOSITION_AXES, load_ledger
    compositions = {r: c['composition'] for r, c in selected_contracts.items()}
    for left, right in combinations(ROLES, 2):
        _require(sum(compositions[left][a] != compositions[right][a] for a in COMPOSITION_AXES) >= 2,
                 'repaired final set lacks two composition differences')
    _, _, policy = load_ledger(root)
    _require(sum(c['pose'] == 'upright' for c in compositions.values()) <=
             policy.get('max_standing_upright_photos', 1), 'repaired final set exceeds upright limit')
    return {'revision': REVISION, 'job': data['job'], 'repairs': list(repairs), 'evidence': evidence,
            'visual_approval_claimed': False}

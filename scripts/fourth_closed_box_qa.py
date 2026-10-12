"""Exact native/reference evidence for perfume fourth photographs only."""
import hashlib
import json
from datetime import datetime
from pathlib import Path
import image_qa
import image_request
from product_types import product_type

REVISION = 'fourth-closed-box-r1'


def required(policy, job, asset):
    return bool(policy.get('enforce') is True and product_type(job) == 'perfume'
                and image_qa.source_photo_role(asset) == 'studio_alt')


def _file(root, descriptor):
    if not isinstance(descriptor, dict):
        raise ValueError('Pinned closed-box evidence missing')
    raw_path = root / descriptor.get('path', '')
    if raw_path.is_symlink():
        raise ValueError('Closed-box evidence cannot be a symlink')
    path = raw_path.resolve()
    allowed = path.is_relative_to(root.resolve()) or path.is_relative_to((Path.home()/'.codex/task-evidence').resolve())
    if not allowed or not path.is_file() or path.is_symlink():
        raise ValueError('Closed-box evidence path invalid')
    if hashlib.sha256(path.read_bytes()).hexdigest() != descriptor.get('sha256'):
        raise ValueError('Closed-box evidence bytes changed')
    return path


def _observation(record):
    if (not isinstance(record, dict) or record.get('independent_review') is not True
            or not isinstance(record.get('reviewer'), str) or not record['reviewer'].strip()):
        raise ValueError('Independent closed-box observation required')
    if datetime.fromisoformat(record.get('checked_at', '')).tzinfo is None:
        raise ValueError('Closed-box observation requires aware time')
    if not isinstance(record.get('observation'), str) or len(record['observation'].strip()) < 30:
        raise ValueError('Describe actual observed packaging, not prompt intention')


def validate_references(root, chain, report, native=False):
    packaging = chain['contract'].get('packaging_evidence') or {}
    if not isinstance(packaging, dict):
        raise ValueError('Packaging authority must be an object')
    originals = [packaging.get('reference')]
    if packaging.get('additional_reference'):
        originals.append(packaging['additional_reference'])
    count = packaging.get('required_packages', 1)
    sources = report.get('closed_reference_reviews')
    if type(count) is not int or count < 1 or count > 2:
        raise ValueError('Invalid exact package count')
    products = report.get('products') if native else [{} for _ in range(count)]
    if (type(count) is not int or count < 1 or len(originals) != count
            or not isinstance(sources, list) or len(sources) != count
            or not isinstance(products, list) or len(products) != count):
        raise ValueError('Every exact bottle/package pair needs its own closed reference and native observation')
    used = set()
    for source, product in zip(sources, products):
        _observation(source)
        if native:
            _observation(product)
        if source.get('outcome', 'pass') != 'pass':
            raise ValueError('Closed reference review is not passed')
        if (source.get('packaging_state') != 'closed_assembled' or source.get('actual_reference_inspected') is not True
                or source.get('closure_inferred_from_split') is not False
                or source.get('set_product') != chain['contract'].get('product')
                or not all(isinstance(source.get(k), str) and source[k].strip() for k in
                           ('product','size','concentration','edition','source_url','creator','permitted_use'))):
            raise ValueError('Actual exact-product closed reference required; split references cannot establish closure')
        ref = _file(root, source.get('reference'))
        digest = source['reference']['sha256']
        match = [x for x in originals if isinstance(x, dict) and x.get('sha256') == digest
                 and (root/x.get('path','')).resolve() == ref]
        if len(match) != 1 or digest in used:
            raise ValueError('Closed reference must match each original packaging authority exactly once')
        authority = match[0]
        if (source['source_url'] != authority.get('source_url', authority.get('url'))
                or source['creator'] != authority.get('creator')
                or source['permitted_use'] != authority.get('permitted_use')):
            raise ValueError('Closed reference provenance differs from authenticated original authority')
        for key in ('product','size','concentration','edition'):
            if authority.get(key) and source[key] != authority[key]:
                raise ValueError('Closed reference product facts differ from authenticated source: '+key)
        parent = (root/chain['contract_path']).parent
        if not any(x.get('model_input') is True and x.get('sha256') == digest
                   and (parent/x.get('path','')).resolve() == ref
                   for x in chain['contract'].get('product_inputs', [])):
            raise ValueError('Closed reference is not an authenticated original model input')
        if native and (product.get('reference_sha256') != digest or product.get('product') != source['product']
                or product.get('bottle_outside_package') is not True
                or product.get('packaging_fully_closed') is not True
                or product.get('recognizable_matching_package') is not True):
            raise ValueError('Each actual bottle must be outside its recognizable fully closed matching package')
        used.add(digest)
    return sources


def evaluate(root, job, asset, context, policy, selected_master, proof):
    root = Path(root)
    gate = {'ok': False, 'revision': REVISION, 'sha256': (asset.get('file') or {}).get('sha256'),
            'context': context, 'master_sha256': asset.get('master_sha256'), 'issues': []}
    try:
        if policy.get('revision') != REVISION:
            raise ValueError('Unknown fourth closed-box policy revision')
        if not selected_master or asset.get('master_sha256') != selected_master:
            raise ValueError('Closed-box proof must bind current selected fourth master')
        issue = image_qa.derivation_issue(root, asset)
        if issue:
            raise ValueError(issue)
        chain = image_request.verify_chain(asset.get('generation_binding'), root=root,
                                           expected_master_sha256=selected_master)
        if product_type(chain['contract']) != 'perfume':
            raise ValueError('Perfume fourth source cannot substitute another product category')
        if chain['job'] != job['id'] or chain['role'] != 'studio_alt':
            raise ValueError('Closed-box source chain belongs to another job or role')
        report = json.loads(_file(root, proof).read_text())
        _observation(report)
        if (report.get('revision') != REVISION or report.get('job') != job['id']
                or report.get('context') != context or report.get('master_sha256') != selected_master
                or report.get('generation_binding_sha256') != hashlib.sha256((root/asset['generation_binding']).read_bytes()).hexdigest()):
            raise ValueError('Closed-box native observation is stale or belongs to another source/context')
        from fourth_packaging_fallback import requested,validate as validate_fallback
        if requested(chain['contract']):
            fallback=validate_fallback(root,root/chain['contract_path'],chain['contract'],policy)
            if (report.get('outcome')!='pass' or report.get('native_inspected') is not True or report.get('mobile_inspected') is not True
                or report.get('packaging_absent') is not True or report.get('whole_bottle') is not True
                or report.get('packaging_research')!=fallback['research']):
                raise ValueError('Fresh native/mobile box-free whole-bottle observation required')
            for k in ('native_observation','mobile_observation'):
                if not isinstance(report.get(k),str) or len(report[k].strip())<30:raise ValueError('Actual box-free observations required')
            if report['native_observation'].strip()==report['mobile_observation'].strip():raise ValueError('Native/mobile observations must differ')
            gate.update(ok=True,proof=dict(proof),packaging_mode='box_free_fallback',**fallback)
            return gate
        if (report.get('outcome') != 'pass' or report.get('native_inspected') is not True
                or report.get('mobile_inspected') is not True or report.get('bottle_outside_package') is not True
                or report.get('packaging_fully_closed') is not True or report.get('recognizable_matching_package') is not True):
            raise ValueError('Fourth photograph must show bottle outside beside fully closed matching retail packaging')
        from packaging_arrangement import requested as arrangement_requested, validate_native
        if arrangement_requested(chain['contract']):
            # Opt-in sourced stack: re-pin its proof, then require the actual stack attestation.
            validate_preparation(root, root/chain['contract_path'], chain['contract'], policy)
            validate_native(chain['contract'], report)
        sources = validate_references(root, chain, report, native=True)
        for key in ('native_observation','mobile_observation'):
            if not isinstance(report.get(key), str) or len(report[key].strip()) < 30:
                raise ValueError('Actual native and mobile observations both required')
        if report['native_observation'].strip() == report['mobile_observation'].strip():
            raise ValueError('Native and mobile observations must describe their respective inspected views')
        gate.update(ok=True, proof=dict(proof), references=[dict(x['reference']) for x in sources])
    except (ValueError, TypeError, KeyError, OSError, json.JSONDecodeError) as exc:
        gate['issues'].append(str(exc))
    return gate


def release_ready(asset, context):
    if not asset.get('fourth_closed_box_required'):
        return True
    gate = asset.get('fourth_closed_box_gate') or {}
    return bool(gate.get('ok') and gate.get('revision') == REVISION and gate.get('context') == context
                and gate.get('master_sha256') == asset.get('master_sha256')
                and gate.get('sha256') == (asset.get('file') or {}).get('sha256'))


def validate_preparation(root, contract_path, contract, policy):
    """New prepares only; executed historical requests remain reproducible."""
    from packaging_arrangement import supported_position, validate as validate_arrangement
    # Typed sourced stack only; returns at once for contracts without packaging_evidence.arrangement.
    validate_arrangement(root, contract_path, contract, policy)
    if not required(policy, contract, {'role': contract.get('role')}):
        return
    if policy.get('revision') != REVISION:
        raise ValueError('Unknown fourth closed-box policy revision')
    from fourth_packaging_fallback import requested,validate as validate_fallback
    if requested(contract):
        validate_fallback(root,contract_path,contract,policy)
        return
    packaging = contract.get('packaging_evidence')
    if not isinstance(packaging, dict):
        raise ValueError('Fourth needs original closed packaging evidence')
    if packaging.get('packaging_state') != 'closed_assembled' or not supported_position(contract):
        raise ValueError('New fourth direction must place bottle outside beside assembled closed retail packaging')
    proof = packaging.get('closed_reference_review')
    report = json.loads(_file(Path(root), proof).read_text())
    _observation(report)
    if report.get('outcome') != 'pass':
        raise ValueError('Closed reference preparation review must pass')
    if report.get('revision') != REVISION or report.get('job') != contract.get('job'):
        raise ValueError('Closed reference review belongs to another job/revision')
    validate_references(Path(root), {'contract': contract, 'contract_path': str(contract_path)}, report)

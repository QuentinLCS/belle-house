"""Opt-in sourced closed-box stack for new perfume fourths (sourced-closed-box-arrangement-r1).

Only a typed packaging_evidence.arrangement on a new October 12+ five-photo perfume studio_alt
using the r6 target-footprint profile and the r109 studio set marker may stand the authentic
bottle upright on its fully closed horizontal matching box. The complete authentic pair original
is the first identity input and the subject of a hash-pinned independent arrangement proof.
Contracts without the marker keep their beside-box prompt bytes and gates.
"""
import hashlib
import json
from datetime import date, datetime
from pathlib import Path

REVISION = 'sourced-closed-box-arrangement-r1'
KIND = 'bottle_on_closed_horizontal_box'
POSITION = 'outside_on_closed_box'
PROFILE = 'framing-direct-reference-r6-target-footprint'
GUIDE = 'full-product-framing-r5-target-footprint'
FIRST_DATE = date(2026, 10, 12)
POLICY = 'fourth-closed-box-r1'
ORIGIN_OUTCOME = 'pass_supported_exact100ml_closed_giftbox_pair'
# Generated native/mobile QA attests these besides the existing closed-box fields.
NATIVE = ('bottle_upright_on_closed_lid', 'whole_closed_box_and_ribbon', 'box_grounded')
# direct_prompt_v6's legacy packaging sentence; only it changes, after the r109 studio set clause.
LEGACY = ' Bottle beside fully closed matching retail box.'
STACK = (' Original 1 governs compact stack: bottle upright on fully closed horizontal matching box;'
         ' box grounded; whole box/ribbon/contacts visible.')
INPUT_ORDER = ['identity_material_only', 'identity_material_only', 'creative_style_only', 'composition_guide_only']
# Marked r6 framing edit (image_request.validate_framing_edit): one generated scene after the pair, before the creative.
EDIT = 'composition_framing_edit_only'
EDIT_ORDER = INPUT_ORDER[:2] + [EDIT] + INPUT_ORDER[2:]


def requested(contract):
    packaging = contract.get('packaging_evidence')
    return isinstance(packaging, dict) and 'arrangement' in packaging


def check(contract):
    """Contract-only gate: False without the marker or on-box position, else validated (raises)."""
    packaging = contract.get('packaging_evidence')
    if not isinstance(packaging, dict) or ('arrangement' not in packaging and packaging.get('bottle_position') != POSITION):
        return False
    return supported_position(contract)


def supported_position(contract):
    """Legacy beside or a valid typed stack; an untyped on-box position or malformed stack raises."""
    packaging = contract.get('packaging_evidence')
    if not isinstance(packaging, dict):
        return False
    if 'arrangement' not in packaging:
        if packaging.get('bottle_position') == POSITION:
            raise ValueError('On-box position requires the typed sourced arrangement')
        return packaging.get('bottle_position') == 'outside_beside'
    _contract(contract, packaging)
    return True


def _contract(contract, packaging):
    from studio_set import REVISION as STUDIO_SET, VARIETY
    arrangement = packaging['arrangement']
    if (not isinstance(arrangement, dict) or set(arrangement) != {'revision', 'kind', 'review'}
            or arrangement['revision'] != REVISION or arrangement['kind'] != KIND
            or not isinstance(arrangement['review'], dict)):
        raise ValueError('Unsupported sourced closed-box arrangement marker')
    if contract.get('studio_set_revision') == VARIETY:
        # r2 compiles only through primary-object generation, which has no on-box stack clause.
        raise ValueError('Sourced arrangement does not support ' + VARIETY + '; keep the beside-box fourth')
    try:
        day = date.fromisoformat(contract.get('posting_date'))
    except (TypeError, ValueError):
        day = None
    if (contract.get('photo_workflow_revision') != 'all-items-five-r1'
            or contract.get('photo_set_revision') != 'five-photos-r1'
            or contract.get('delivery_naming_revision') != 'five-photos-r1'
            or day is None or day < FIRST_DATE):
        raise ValueError('Sourced arrangement requires new October 12+ five-photo enrollment')
    guide = contract.get('framing_guidance')
    if (contract.get('revision') != 'scene-contract-r5' or contract.get('product_type') != 'perfume'
            or contract.get('role') != 'studio_alt' or contract.get('prompt_profile') != PROFILE
            or not isinstance(guide, dict) or guide.get('revision') != GUIDE
            or 'scene_reference_revision' in contract):
        raise ValueError('Sourced arrangement applies to new perfume studio_alt r6 target-footprint only')
    if contract.get('studio_set_revision') != STUDIO_SET:
        raise ValueError('Sourced arrangement requires the r109 studio set marker')
    reference = packaging.get('reference')
    if (contract.get('packaging_visible') is not True or packaging.get('required') is not True
            or packaging.get('packaging_state') != 'closed_assembled' or packaging.get('bottle_position') != POSITION
            or type(packaging.get('required_packages')) is not int or packaging['required_packages'] != 1
            or 'additional_reference' in packaging or not isinstance(reference, dict)):
        raise ValueError('Sourced arrangement requires one required closed box and the on-box position')
    inputs = contract.get('product_inputs')
    if not isinstance(inputs, list) or any(not isinstance(x, dict) for x in inputs):
        raise ValueError('Sourced arrangement requires typed product inputs')
    model = [x for x in inputs if x.get('model_input') is True]
    if (len(model) != 2 or any(x.get('use') != 'identity_material_only' or not isinstance(x.get('path'), str)
                               or not isinstance(x.get('sha256'), str) for x in model)
            or model[0]['sha256'] != reference.get('sha256') or model[1]['sha256'] == model[0]['sha256']):
        raise ValueError('Complete authentic pair must be the first and official bottle the second identity input')


def apply_prompt(lines, inputs, framing_edit=False):
    """After the r109 studio set clause and source limits: swap only the legacy beside sentence.
    Only a validated marked framing edit admits its one generated scene, as image 3."""
    order = EDIT_ORDER if framing_edit else INPUT_ORDER
    if ([x.get('index') for x in inputs] != list(range(1, len(inputs) + 1))
            or [x.get('use') for x in inputs] != order):
        raise ValueError('Sourced arrangement inputs: complete pair, official bottle, '
                         + ('one generated scene, ' if framing_edit else '') + 'creative original, final guide')
    packaging = [i for i, line in enumerate(lines) if line.endswith(LEGACY)]
    studio = [line for line in lines if line.startswith('- Creative ')
              and ' studio set: keep its composition/backdrop/surfaces/layers/props/light; ' in line
              and ' with one authentic bottle and closed box; ' in line]
    if len(packaging) != 1 or len(studio) != 1:
        raise ValueError('Sourced arrangement requires the r109 whole-set clause and canonical packaging sentence')
    lines[packaging[0]] = lines[packaging[0]][:-len(LEGACY)] + STACK
    if any(word in line.casefold() for line in lines for word in ('beside', 'outside')):
        raise ValueError('Sourced arrangement prompt must not also place the bottle beside the box')


def pins(contract):
    """Exact authentic pair, official bottle and arrangement proof pins/pose of a validated stack contract."""
    packaging = contract['packaging_evidence']
    return ([x['sha256'] for x in contract['product_inputs'] if x.get('model_input') is True],
            {k: packaging['reference'].get(k) for k in ('path', 'sha256')}, packaging['arrangement'],
            [packaging.get(k) for k in ('packaging_state', 'bottle_position', 'required_packages')])


def _text(value):
    return isinstance(value, str) and bool(value.strip())


def _pin(root, descriptor):
    if (not isinstance(descriptor, dict) or set(descriptor) != {'path', 'sha256'}
            or not _text(descriptor['path']) or not isinstance(descriptor['sha256'], str)
            or len(descriptor['sha256']) != 64):
        raise ValueError('Pinned arrangement evidence required')
    raw = Path(root) / descriptor['path']
    path = raw.resolve()
    if (raw.is_symlink() or not path.is_relative_to(Path(root).resolve()) or not path.is_file()
            or hashlib.sha256(path.read_bytes()).hexdigest() != descriptor['sha256']):
        raise ValueError('Arrangement evidence path or bytes changed')
    return path


def _record(root, descriptor):
    data = json.loads(_pin(root, descriptor).read_text())
    if not isinstance(data, dict):
        raise ValueError('Arrangement evidence must be a JSON object')
    return data


def _same(root, descriptor, source, digest):
    path = descriptor.get('path') if isinstance(descriptor, dict) else None
    return _text(path) and descriptor.get('sha256') == digest and (Path(root) / path).resolve() == source


def _image_size(path):
    from PIL import Image
    try:
        with Image.open(path) as im:
            return list(im.size)
    except OSError as error:
        raise ValueError('Arrangement original is not a readable image') from error


def validate(root, contract_path, contract, policy):
    """Prepare, preflight and native QA recheck: hash-pinned independent proof of the exact complete pair."""
    if not requested(contract):
        return None
    supported_position(contract)
    if not isinstance(policy, dict) or policy.get('enforce') is not True or policy.get('revision') != POLICY:
        raise ValueError('Sourced arrangement requires the enforced closed-box policy')
    root = Path(root)
    packaging = contract['packaging_evidence']
    proof = _record(root, packaging['arrangement']['review'])
    reviewed = proof.get('reviewed_at')
    try:
        aware = isinstance(reviewed, str) and datetime.fromisoformat(reviewed).tzinfo is not None
    except ValueError:
        aware = False
    if (proof.get('revision') != 'authentic-closed-box-arrangement-review-r1'
            or proof.get('job') != contract.get('job') or proof.get('outcome') != 'pass'
            or proof.get('arrangement_kind') != KIND or proof.get('native_inspected') is not True
            or any(proof.get(k) is not True for k in NATIVE + ('original_margin_visible',))
            or not _text(proof.get('reviewer')) or not aware
            or not isinstance(proof.get('observation'), str) or len(proof['observation'].strip()) < 40):
        raise ValueError('Independent exact arrangement observation required')
    digest = proof.get('source_sha256')
    source = _pin(root, {'path': proof.get('source_path'), 'sha256': digest})
    first = [x for x in contract['product_inputs'] if x.get('model_input') is True][0]
    if (Path(contract_path).parent / first['path']).resolve() != source or first['sha256'] != digest:
        raise ValueError('Complete pair must be the first direct authentic input')
    if not _same(root, packaging['reference'], source, digest):
        raise ValueError('Arrangement and closed-box authority must be the same complete pair')
    group = _record(root, proof.get('complete_group_review'))
    if (group.get('revision') != 'authentic-complete-group-review-r1' or group.get('outcome') != 'pass'
            or group.get('native_inspected') is not True
            or not _same(root, {'path': group.get('source_path'), 'sha256': group.get('source_sha256')}, source, digest)
            or group.get('included_parts') != ['bottle', 'closed_matching_box', 'contact']
            or group.get('whole_group_visible') is not True or group.get('original_margin_visible') is not True
            or group.get('packaging_review') != proof.get('origin_review')):
        raise ValueError('Exact complete pair/contact review required')
    full = [0, 0, *_image_size(source)]
    if proof.get('crop_box_pixels') != full or group.get('crop_box_pixels') != full:
        raise ValueError('Arrangement must bind the complete original, not a crop')
    origin = _record(root, proof.get('origin_review'))
    media = origin.get('media') if isinstance(origin.get('media'), list) else []
    matched = [x for x in media if _same(root, x, source, digest) and x.get('native_inspected') is True
               and x.get('use') == 'complete_group_direct_original']
    if (origin.get('revision') != 'independent-packaging-original-review-r1' or origin.get('job') != contract.get('job')
            or origin.get('outcome') != ORIGIN_OUTCOME or len(matched) != 1
            or origin.get('reviewer') != proof['reviewer'] or origin.get('reviewed_at') != reviewed):
        raise ValueError('Arrangement normalization must retain the actual independent origin review')
    closed = _record(root, packaging.get('closed_reference_review'))
    refs = closed.get('closed_reference_reviews')
    if (not isinstance(refs, list) or len(refs) != 1 or not isinstance(refs[0], dict)
            or not _same(root, refs[0].get('reference'), source, digest)):
        raise ValueError('Closed-reference review must pin the same complete pair')
    return proof


def validate_native(contract, report):
    """Generated native/mobile QA of an opted-in fourth must attest the actual stack."""
    if not requested(contract):
        return
    supported_position(contract)
    if (not isinstance(report, dict) or report.get('arrangement_observed') != KIND
            or any(report.get(k) is not True for k in NATIVE)):
        raise ValueError('Generated native/mobile on-box arrangement not confirmed')

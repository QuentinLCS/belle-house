"""Measured prominence for new campaign photos; historical master hashes stay replayable.

Geometry cannot detect a bottle. Release requires independent, exact-master observed
bounds in addition to the renderer's bounds. No stored success is trusted as geometry.
"""
import hashlib
import json
import math
from pathlib import Path

REVISION = 'bottle-scale-r1'
PHOTO_ROLES = {'hero', 'detail', 'extra', 'studio_alt', 'studio_fifth', 'story'}
TARGET = [0.50, 0.65]

class VisualScaleDefect(ValueError):
    """Authenticated geometry can fail visually without becoming a provenance pass."""



def _numbers(values, length, label):
    if (not isinstance(values, (list, tuple)) or len(values) != length or
            any(isinstance(v, bool) or not isinstance(v, (int, float)) or not math.isfinite(v) for v in values)):
        raise ValueError(label + ' must contain finite numbers')
    return list(values)


def inspect_geometry(source_size, subject_box, geometry, policy=None):
    policy = policy or {'revision': REVISION}
    if policy.get('revision') != REVISION:
        raise ValueError('Unknown bottle scale policy revision')
    if any(k in policy for k in ('minimum_fraction', 'target_fraction', 'minimum_by_profile')):
        raise ValueError('Bottle scale thresholds are revision constants, not caller overrides')
    sw, sh = _numbers(source_size, 2, 'source size')
    if min(sw, sh) <= 0:
        raise ValueError('Source dimensions must be positive')
    left, top, right, bottom = _numbers(subject_box, 4, 'measured bottle box')
    if not (0 <= left < right <= 1 and 0 <= top < bottom <= 1):
        raise ValueError('Measured bottle box must be normalized and have area')
    x, y, r, b = _numbers(geometry.get('crop_box_pixels'), 4, 'crop')
    tw, th = _numbers(geometry.get('output_size'), 2, 'output size')
    if not (0 <= x < r <= sw and 0 <= y < b <= sh and min(tw, th) > 0):
        raise ValueError('Crop and output must have positive dimensions inside source')
    if (geometry.get('fit') != 'crop' or geometry.get('offset') != [0, 0] or
            geometry.get('scaled_content_size') != geometry.get('output_size') or
            not math.isclose((r-x)*th, (b-y)*tw, rel_tol=1e-9)):
        raise ValueError('Bottle scale requires an undistorted full-frame crop')
    measured = [left*sw, top*sh, right*sw, bottom*sh]
    if measured[0] < x-1e-7 or measured[1] < y-1e-7 or measured[2] > r+1e-7 or measured[3] > b+1e-7:
        raise VisualScaleDefect('Bottle scale requires the whole measured bottle; advisory clipping cannot bypass it')
    width, height = (measured[2]-measured[0])/(r-x), (measured[3]-measured[1])/(b-y)
    fraction = max(width, height)
    # Wide crops have more context by construction. A horizontal bottle must also
    # fit the shared narrow story crop; demanding 40% wide would force its pose.
    minimum = 0.30 if tw/th > 1.25 else 0.40
    return {'revision': REVISION, 'passed': fraction + 1e-9 >= minimum,
            'source_size': [sw, sh], 'source_box_pixels': measured,
            'crop_box_pixels': [x, y, r, b], 'output_size': [tw, th],
            'width_fraction': width, 'height_fraction': height,
            'prominence_fraction': fraction, 'minimum_fraction': minimum,
            'target_fraction': TARGET[:], 'metric': 'max_actual_crop_axis_fraction',
            'basis': 'Independent measured bounds required at release; geometry is not object detection'}


def require_prominence(source_size, subject_box, geometry, policy=None):
    result = inspect_geometry(source_size, subject_box, geometry, policy)
    if not result['passed']:
        raise VisualScaleDefect(f"Bottle too small in actual crop: {result['prominence_fraction']:.1%}; minimum {result['minimum_fraction']:.0%}")
    return result


def required(policy, job, asset):
    return bool(policy.get('enforce') and asset.get('role') in PHOTO_ROLES and
                (job.get('product_type') in ('handbag','jewelry') or asset.get('product_type') in ('handbag','jewelry') or
                 asset.get('master_sha256') not in policy.get('legacy_master_sha256s', [])))


def handbag_measurement(observation, box, size, geometry, policy, identity):
    """Full bag containment and separate body prominence prevent a long-strap shortcut."""
    if observation.get('product_type') != 'handbag' or observation.get('includes_visible_handles_and_straps') is not True:
        raise ValueError('Handbag measurement must include all visible handles and straps')
    body = _numbers(observation.get('body_box_pixels'), 4, 'handbag body bounds')
    components = observation.get('component_boxes_pixels')
    if not isinstance(components, dict) or set(components) != {'body', 'handles', 'straps'} or components['body'] != body:
        raise ValueError('Handbag measurement needs body, handles and straps component bounds')
    all_boxes = [body]
    for name in ('handles', 'straps'):
        value = components[name]
        if value is None:
            reason = (observation.get('not_visible') or {}).get(name)
            if not isinstance(reason, str) or len(reason.strip()) < 30:
                raise ValueError('Nonvisible handbag components need an independent explanation')
            evidence = (observation.get('visibility_evidence') or {}).get(name) or {}
            fact = identity['identity'][name]
            if (evidence.get('basis') != 'not_visible_in_reviewed_pose'
                    or evidence.get('reference_ids') != fact['reference_ids']
                    or (fact.get('status') == 'unknown' and evidence.get('unknown_not_invented') is not True)):
                raise ValueError('Nonvisible component explanation must bind identity evidence and reviewed pose')
        else:
            all_boxes.append(_numbers(value, 4, name + ' bounds'))
    for b in all_boxes:
        if not (box[0] <= b[0] < b[2] <= box[2] and box[1] <= b[1] < b[3] <= box[3]):
            raise ValueError('Handbag component falls outside measured complete-product bounds')
    union = [min(b[0] for b in all_boxes), min(b[1] for b in all_boxes),
             max(b[2] for b in all_boxes), max(b[3] for b in all_boxes)]
    if any(abs(a-b) > 1 for a,b in zip(union, box)):
        raise ValueError('Complete handbag bounds differ from visible component union')
    return require_prominence(size, [v/size[i % 2] for i,v in enumerate(body)], geometry, policy)


def jewelry_measurement(observation, identity):
    configuration=identity.get('jewelry_configuration')
    if configuration is not None:
        from product_types import validate_jewelry_configuration
        validate_jewelry_configuration(configuration,[r['id'] for r in identity['references']],hidden_clasp=True)
        # A hidden-clasp part has no included value: it is never measured and never visible.
        included=sorted(k for k,v in configuration['components'].items() if v.get('included') is True)
        if (observation.get('product_type')!='jewelry' or observation.get('includes_complete_jewelry') is not True
            or observation.get('jewelry_configuration')!=configuration or observation.get('included_components_measured')!=included):
            raise ValueError('Measurement must bind the complete exact jewelry kind and every included component')
    elif observation.get('product_type') != 'jewelry' or observation.get('includes_complete_bracelet') is not True:
        raise ValueError('Jewelry measurement must include the complete authentic bracelet silhouette')
    closure = observation.get('closure_visibility') or {}
    if configuration is not None and configuration['components']['clasp'].get('included') is not True and closure.get('visible') is not False:
        raise ValueError('Excluded jewelry clasp/closure must not be depicted as visible')
    fact = identity['identity']['closure']
    if (closure.get('reference_ids') != fact['reference_ids']
            or closure.get('visible') not in (True, False)
            or not isinstance(closure.get('observation'), str)
            or len(closure['observation'].strip()) < 30
            or (fact.get('status') == 'unknown' and (closure.get('visible') is not False or closure.get('unknown_not_invented') is not True))):
        raise ValueError('Jewelry closure visibility must bind authentic evidence without invented unknown parts')
    return True


def _inside(root, value):
    if not isinstance(value, str) or not value:
        raise ValueError('Missing source or export evidence path')
    path = (Path(root)/value).resolve()
    if not path.is_relative_to(Path(root).resolve()) or not path.is_file():
        raise ValueError('Source or export evidence is outside project or missing')
    return path


def evaluate(root, job, asset, context, policy):
    gate = {'ok': False, 'sha256': (asset.get('file') or {}).get('sha256'),
            'context': context, 'policy_revision': policy.get('revision'),
            'mode': 'measured_prominence', 'issues': []}
    if not required(policy, job, asset):
        return {**gate, 'ok': True, 'mode': 'historical_or_out_of_scope'}
    try:
        if policy.get('revision') != REVISION:
            raise ValueError('Unknown bottle scale policy revision')
        manifest = _inside(root, asset.get('export_manifest'))
        manifest_bytes = manifest.read_bytes()
        data = json.loads(manifest_bytes)
        entries = data.get('exports', []) if isinstance(data, dict) else []
        hits = [e for e in entries if e.get('output_sha256') == gate['sha256']]
        if len(hits) != 1 or not gate['sha256']:
            raise ValueError('Export evidence must uniquely bind the exact output')
        entry = hits[0]
        master = asset.get('master_sha256')
        if not master or entry.get('source_sha256') != master:
            raise ValueError('Export evidence names another master')
        source = _inside(root, entry.get('source'))
        if hashlib.sha256(source.read_bytes()).hexdigest() != master:
            raise ValueError('Actual master bytes changed')
        from export_media import probe
        meta = probe(source)
        if meta['kind'] != 'image' or meta['size'] != entry.get('source_info', {}).get('size'):
            raise ValueError('Export evidence source dimensions differ from actual image')
        from story_byte_reuse import claimed, verify as verify_story_reuse
        if claimed(asset):
            from image_request import verify_chain
            chain = verify_chain(asset.get('generation_binding') or '', root=root, expected_master_sha256=master)
            from product_types import product_type
            category = product_type(chain['contract'])
            if any(record.get('product_type') is not None and product_type(record) != category for record in (job, asset)):
                raise ValueError('Story product category differs from authenticated source')
            if category == 'handbag' and chain['contract'].get('handbag_identity') != job.get('handbag_identity'):
                raise ValueError('Story handbag identity differs from current selected product')
            if category == 'jewelry' and chain['contract'].get('jewelry_identity') != job.get('jewelry_identity'):
                raise ValueError('Story jewelry identity differs from current selected product')
            proof = verify_story_reuse(root, job, asset, chain, context)
            return {**gate, 'ok': True, 'mode': 'independent_exact_byte_story_reuse', 'reuse_proof': proof}
        observation = (asset.get('qa') or {}).get('observed', {}).get('bottle_scale', {})
        if (observation.get('master_sha256') != master or observation.get('source_size') != meta['size'] or
                not isinstance(observation.get('reviewer'), str) or not observation['reviewer'].strip() or
                not observation.get('checked_at') or observation.get('independent_review') is not True):
            raise ValueError('Independent exact-master bottle scale measurement is missing')
        if observation.get('export_manifest_sha256') != hashlib.sha256(manifest_bytes).hexdigest():
            raise ValueError('Independent bottle measurement does not bind this exact export geometry')
        box = _numbers(observation.get('source_box_pixels'), 4, 'independent bottle bounds')
        geometry = entry.get('geometry', {})
        claimed = _numbers(geometry.get('subject_centering', {}).get('source_box_pixels'), 4, 'renderer bottle bounds')
        if any(abs(a-b) > 1 for a,b in zip(box, claimed)):
            raise ValueError('Renderer bottle bounds disagree with independent measurement')
        sw, sh = meta['size']
        normalized = [box[0]/sw, box[1]/sh, box[2]/sw, box[3]/sh]
        # Category comes from the authenticated source chain, not a mutable asset label.
        from product_types import product_type
        category = product_type(asset)
        if 'product_type' in job:
            declared_job_category = product_type(job)
            if asset.get('product_type') is not None and declared_job_category != category:
                raise ValueError('Product category differs between job and asset')
        if (job.get('product_type') in ('handbag','jewelry') or asset.get('product_type') in ('handbag','jewelry')) and not asset.get('generation_binding'):
            raise ValueError('Handbag prominence requires authenticated generation evidence')
        if asset.get('generation_binding'):
            from image_request import verify_chain
            chain = verify_chain(asset['generation_binding'], root=root, expected_master_sha256=master)
            category = product_type(chain['contract'])
            for record in (job, asset):
                if record.get('product_type') is not None and product_type(record) != category:
                    raise ValueError('Product category differs from authenticated source')
        if category == 'jewelry':
            if not asset.get('generation_binding'):
                raise ValueError('Jewelry prominence requires authenticated generation evidence')
            jewelry_measurement(observation, chain['contract']['jewelry_identity'])
        if category == 'handbag':
            if not asset.get('generation_binding'):
                raise ValueError('Handbag prominence requires authenticated generation evidence')
            gate['measurement'] = require_prominence(meta['size'], normalized, geometry, policy)
            gate['body_measurement'] = handbag_measurement(observation, box, meta['size'], geometry, policy, chain['contract']['handbag_identity'])
        else:
            try:
                gate['measurement'] = require_prominence(meta['size'], normalized, geometry, policy)
            except VisualScaleDefect as exc:
                # Retain the strict failure. Only a technically valid ordinary
                # image crop, including its explicit crop opt-in if clipped,
                # may be delivered through the existing advisory policy.
                from export_media import require_full_frame
                require_full_frame(geometry, meta['size'], media_kind='image')
                if asset.get('role') not in PHOTO_ROLES:
                    raise ValueError('Scale advisory applies only to ordinary photographs')
                gate['issues'].append(str(exc))
                gate['advisory_visual_failure'] = True
                gate['independent_measurement_verified'] = True
                gate['observed_source_box_pixels'] = box
                gate['observed_crop_geometry'] = geometry
                return gate
        gate['ok'] = True
    except (ValueError, OSError, TypeError, KeyError, AttributeError) as exc:
        gate['issues'].append(str(exc))
    return gate


def release_ready(asset, context):
    if not asset.get('bottle_scale_qa_required'):
        return True
    gate = asset.get('bottle_scale_qa_gate') or {}
    bound = bool(gate.get('sha256') == (asset.get('file') or {}).get('sha256')
                 and gate.get('context') == context and gate.get('policy_revision') == REVISION)
    advisory = asset.get('visual_qa_advisory') or {}
    visual_only = (asset.get('role') in PHOTO_ROLES and asset.get('product_type') != 'handbag'
                   and advisory.get('enabled') is True
                   and isinstance(advisory.get('authorization_basis'), str)
                   and bool(advisory['authorization_basis'].strip())
                   and gate.get('advisory_visual_failure') is True
                   and gate.get('independent_measurement_verified') is True)
    return bool(bound and (gate.get('ok') is True or visual_only))

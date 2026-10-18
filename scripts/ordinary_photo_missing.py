"""Exact evidence for omitted, physically unsafe ordinary photograph crops."""
import copy
import hashlib
import json
from pathlib import Path

PROFILES = {'square', 'feed', 'feed-4x5', 'story', 'landscape', 'collage-wide', 'collage-left'}
STRICT_ERROR = 'Crop would remove protected content; reframe the source or compose a dedicated layout'


def pinned(root, descriptor):
    if not isinstance(descriptor, dict) or not descriptor.get('path') or not descriptor.get('sha256'):
        raise ValueError('Missing exact evidence descriptor')
    path = (root / descriptor['path']).resolve()
    if hashlib.sha256(path.read_bytes()).hexdigest() != descriptor['sha256']:
        raise ValueError('Partial photo evidence bytes changed: ' + str(path))
    return path


def validate(primary, group, profiles, root):
    from primary_object_framing import reject_unsupported
    reject_unsupported(primary,'ordinary_photo_missing')
    """Return truthful missing profiles, or raise; never reduce required profiles."""
    from media_qa import advisory_enabled
    import export_media as export
    from image_request import verify_chain
    root = Path(root)
    if not advisory_enabled(json.loads((root / 'config/workflow.json').read_text())):
        raise ValueError('Partial photo delivery requires live advisory policy')
    if primary.get('role') not in {'hero', 'detail', 'extra', 'studio_alt', 'studio_fifth'}:
        raise ValueError('Partial receipt applies only to ordinary photographs')
    # Delivery calls the scent-studio photo `detail`; its authenticated source
    # contract, export specification and independent measurement remain `studio`.
    source_role = 'studio' if primary['role'] == 'detail' else primary['role']
    descriptor = {'path': primary.get('ordinary_photo_missing_receipt'),
                  'sha256': primary.get('ordinary_photo_missing_receipt_sha256')}
    receipt = json.loads(pinned(root, descriptor).read_text())
    if receipt.get('revision') != 'ordinary-photo-missing-r1' or receipt.get('role') != source_role:
        raise ValueError('Invalid partial photo receipt scope')
    required = receipt.get('required_profiles', [])
    rendered = receipt.get('rendered_profiles', [])
    if (len(required) != 7 or set(required) != PROFILES or len(rendered) != len(set(rendered))
            or set(rendered) != profiles or not profiles or not profiles < PROFILES):
        raise ValueError('Partial receipt must retain all seven required profiles')
    source = pinned(root, receipt['source'])
    binding = pinned(root, receipt['generation_binding'])
    chain = verify_chain(binding, root=root, master_path=source,
                         expected_master_sha256=receipt['source']['sha256'])
    import identity_gate  # AGENTS r140: a print-marked master is released only through the gated first-try route
    identity_gate.refuse_ungated_route(chain.get('contract') or {}, 'partial ordinary-photo delivery')
    if chain['job'] != receipt['job'] or chain['role'] != source_role:
        raise ValueError('Partial receipt generation scope differs')
    if primary.get('job', receipt['job']) != receipt['job']:
        raise ValueError('Partial receipt selected job differs')
    spec_path = pinned(root, receipt['full_export_spec'])
    spec = json.loads(spec_path.read_text())
    if len(spec.get('assets', [])) != 1:
        raise ValueError('Partial receipt requires one exact photograph source')
    item = spec['assets'][0]
    if (len(item.get('profiles', [])) != 7 or set(item['profiles']) != PROFILES
            or item.get('allow_subject_crop_advisory', False)
            or item.get('campaign_image_role') != primary['role']
            or (spec_path.parent / item['source']).resolve() != source
            or item.get('expected_sha256') != receipt['source']['sha256']
            or (spec_path.parent / item['generation_binding']).resolve() != binding):
        raise ValueError('Partial receipt export spec source or scope differs')
    if item.get('center_protected_union'):
        if item.get('center_protected_union') is not True or primary['role']!='studio_alt':
            raise ValueError('Partial protected union scope differs')
        export.require_box_centering_source(chain)
    meta = export.probe(source)
    if meta['kind'] != 'image':
        raise ValueError('Partial receipt requires a still image')
    essential_box=None
    if item.get('box_support_crop'):
        from box_support_crop import validate as validate_box_support_crop
        essential_box=validate_box_support_crop(item,chain,source,meta,root)
    measurement = receipt['measurement']
    report = json.loads(pinned(root, receipt['measurement_report']).read_text())
    # The fresh reviewer publishes this exact measurement, not a caller-authored claim.
    observed = {key: report.get(key) for key in ('subject_box_native', 'protected_box_native',
                                               'reviewer', 'checked_at', 'independent_review')}
    observed.update(source_sha256=report.get('master_sha256'), size=report.get('source_size'))
    if (measurement != observed or measurement.get('independent_review') is not True
            or report.get('job') != receipt['job'] or report.get('role') != source_role
            or (root / report.get('master', '')).resolve() != source):
        raise ValueError('Missing independently published exact bounds')
    if (not measurement.get('reviewer') or not measurement.get('checked_at')
            or measurement.get('source_sha256') != receipt['source']['sha256']
            or measurement.get('size') != list(meta['size'])):
        raise ValueError('Measured source identity differs')
    for key, native in [('subject_box', 'subject_box_native'), ('protected_box', 'protected_box_native')]:
        box = measurement[native]
        if len(box) != 4:
            raise ValueError('Missing actual measured bounds')
        normalized = [v / meta['size'][i % 2] for i, v in enumerate(box)]
        if item.get(key) != normalized:
            raise ValueError('Export bounds differ from independent measurement')
    manifest_path = pinned(root, receipt['export_manifest'])
    manifest = json.loads(manifest_path.read_text())
    missing = PROFILES - profiles
    if (manifest.get('partial_export') is not True or set(manifest.get('missing_profiles', [])) != missing
            or manifest.get('spec_sha256') != receipt['full_export_spec']['sha256']):
        raise ValueError('Aggregate manifest does not report exact missing family')
    entries = manifest['exports']
    if len(entries) != len(profiles) or {e['profile'] for e in entries} != profiles:
        raise ValueError('Aggregate manifest profiles differ')
    for asset in group:
        if (asset.get('role') != primary['role']
                or asset.get('required_export_profiles') is None or set(asset['required_export_profiles']) != PROFILES
                or len(asset['required_export_profiles']) != 7
                or asset.get('ordinary_photo_missing_receipt') != descriptor['path']
                or asset.get('ordinary_photo_missing_receipt_sha256') != descriptor['sha256']
                or asset.get('master_sha256') != receipt['source']['sha256']
                or (root / asset.get('generation_binding', '')).resolve() != binding
                or asset.get('generation_binding_sha256', receipt['generation_binding']['sha256']) != receipt['generation_binding']['sha256']
                or (root / asset.get('export_manifest', '')).resolve() != manifest_path):
            raise ValueError('Family member partial evidence differs')
        matching = [e for e in entries if e['profile'] == asset['export_profile']
                    and e['output_sha256'] == asset['file']['sha256']]
        if len(matching) != 1 or matching[0]['geometry'].get('subject_crop_advisory'):
            raise ValueError('Partial family contains unsafe or mismatched rendered member')
    attempts = receipt['profile_attempts']
    if len(attempts) != 7 or {a['profile'] for a in attempts} != PROFILES:
        raise ValueError('Partial family must attempt all seven profiles')
    definitions = json.loads(export.PROFILES.read_text())['profiles']
    for attempt in attempts:
        name = attempt['profile']
        attempt_path = pinned(root, attempt['spec'])
        attempted = json.loads(attempt_path.read_text())
        expected = copy.deepcopy(spec)
        expected['assets'][0]['profiles'] = [name]
        if attempted != expected:
            raise ValueError('Attempt altered more than the selected profile')
        if ((attempt_path.parent / attempted['assets'][0]['source']).resolve() != source
                or (attempt_path.parent / attempted['assets'][0]['generation_binding']).resolve() != binding
                or (attempt_path.parent / attempted['output_dir']).resolve()
                != (spec_path.parent / spec['output_dir']).resolve()):
            raise ValueError('Attempt resolved source or output destination differs')
        try:
            geometry = export.geometry(meta['size'], export.profile_target(item, name, definitions),
                                       item['protected_box'], item.get('focal_point', [.5, .5]),
                                       item.get('fit', 'auto'), item['subject_box'],
                                       item.get('allow_peripheral_crop', False), False, item.get('center_protected_union',False), essential_box)
            export.require_full_frame(geometry, meta['size'], media_kind='image')
        except ValueError as exc:
            if (name not in missing or str(exc) != STRICT_ERROR or attempt.get('status') != 'blocked'
                    or attempt.get('error') != {'type': 'ValueError', 'message': str(exc)}):
                raise ValueError('Recorded missing crop failure cannot be reproduced') from exc
        else:
            if name in missing or attempt.get('status') != 'rendered' or attempt.get('error'):
                raise ValueError('A renderable profile cannot be omitted')
            entry = next(e for e in entries if e['profile'] == name)
            if entry['geometry'] != geometry or entry.get('source_sha256') != receipt['source']['sha256']:
                raise ValueError('Rendered geometry differs from strict safe recomputation')
            policy = item.get('bottle_scale_policy', spec.get('bottle_scale_policy'))
            if policy:
                from bottle_scale_qa import require_prominence
                require_prominence(meta['size'], item['subject_box'], geometry, policy)
    return sorted(missing)

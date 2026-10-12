"""Exact-file release QA; never equate automated checks with human listening."""
import math
import re

AUTOMATED_VIDEO_CHECKS = (
    'video_decode_complete', 'audio_decode_complete', 'audio_present',
    'audio_non_silent', 'audio_no_clipping', 'geometry_and_duration',
    'native_resolution', 'crop_and_ending_visual', 'product_frames_visual',
)
PERCEPTUAL_ADVISORIES = {'audio_listening', 'normal_speed_playback'}

VIDEO_VISUAL_ADVISORY_REVISION = 'video-visual-advisory-r1'
_ADVISORY_REQUIRED_CHECKS = AUTOMATED_VIDEO_CHECKS + ('front_label_payoff_visual',)
_SHA256 = re.compile(r'[0-9a-f]{64}')


def _text(value):
    return isinstance(value, str) and bool(value.strip())


def _sha(value):
    return isinstance(value, str) and _SHA256.fullmatch(value) is not None


def _relative_path(value):
    return (_text(value) and value == value.strip() and '\\' not in value
            and not value.startswith(('/', '~')) and '..' not in value.split('/'))


def _descriptor(value):
    return (isinstance(value, dict) and set(value) == {'path', 'sha256'}
            and _relative_path(value['path']) and _sha(value['sha256']))


def _seconds(value):
    # bool is excluded by exact type; ints skip isfinite (huge JSON ints would overflow).
    return ((type(value) is int or (type(value) is float and math.isfinite(value)))
            and value >= 1.0)


def video_visual_advisory(asset, context, policy):
    """Exact root marker keeps listed visual-only perfume video defects advisory; never a pass.

    Malformed policy, marker or QA shapes fail closed instead of raising."""
    if not (isinstance(asset, dict) and isinstance(policy, dict)):
        return False
    rule = policy.get('visual_advisory_defects')
    marker = asset.get('video_visual_advisory')
    qa = asset.get('qa')
    file = asset.get('file')
    if not all(isinstance(x, dict) for x in (rule, marker, qa, file)):
        return False
    review = marker.get('independent_review')
    payoff = qa.get('product_payoff')
    checks = qa.get('checks')
    if not all(isinstance(x, dict) for x in (review, payoff, checks)):
        return False
    digest = file.get('sha256')
    defects = qa.get('known_defects')
    # Untyped historical rows are perfumes (product_types.product_type); the root marker
    # must still attest the category explicitly.
    perfume = (asset.get('product_type', 'perfume') == 'perfume'
               and marker.get('product_type') == 'perfume'
               and not asset.get('handbag_video_required') and not asset.get('handbag_video_gate')
               and not asset.get('jewelry_video_pending'))
    return bool(
        asset.get('role') == 'video' and perfume
        and rule.get('enabled') is True and rule.get('revision') == VIDEO_VISUAL_ADVISORY_REVISION
        and _text(rule.get('authorization_basis'))
        and marker.get('revision') == VIDEO_VISUAL_ADVISORY_REVISION
        and marker.get('decision') == 'release_with_advisory_visual_defects'
        and _text(marker.get('authorization_basis'))
        and _sha(digest) and marker.get('sha256') == digest == qa.get('sha256')
        and _text(context) and marker.get('context') == context == qa.get('context')
        and qa.get('status') == 'passed_automated' and marker.get('qa_status') == 'passed_automated'
        and _descriptor(asset.get('independent_upfront_qa'))
        and marker.get('independent_upfront_qa') == asset['independent_upfront_qa']
        and _descriptor(review.get('evidence'))
        and review['evidence'] == qa.get('upfront_output_qa')
        and review['evidence'] == {'path': qa.get('report'), 'sha256': qa.get('report_sha256')}
        and _text(review.get('reviewer')) and review['reviewer'] == qa.get('reviewer')
        and isinstance(defects, list) and bool(defects) and all(_text(d) for d in defects)
        and marker.get('visual_only_defects') == defects
        and marker.get('critical_findings') == [] and qa.get('critical_findings', []) == []
        and all(checks.get(k) is True for k in _ADVISORY_REQUIRED_CHECKS)
        and all(v is True for v in checks.values())
        and payoff.get('label_facing_camera') is True and payoff.get('ends_before_outro') is True
        and _seconds(payoff.get('continuous_seconds'))
        and _text(payoff.get('evidence')))


def advisory_enabled(cfg):
    policy = (cfg.get("desktop_delivery") or {}).get("advisory_visual_qa") or {}
    return (policy.get("enabled") is True and isinstance(policy.get("authorization_basis"), str)
            and bool(policy["authorization_basis"].strip()))


def availability_enabled(cfg):
    policy = (cfg.get('desktop_delivery') or {}).get('required_deliverable_availability') or {}
    return policy.get('enabled') is True and advisory_enabled(cfg)


def availability_ready(asset, context):
    marker = asset.get('required_deliverable_availability') or {}
    gate = asset.get('image_provenance_gate') or {}
    digest = (asset.get('file') or {}).get('sha256')
    return bool(asset.get('role') in {'hero','detail','extra','studio_alt','studio_fifth','notes','story'}
                and marker.get('enabled') is True and marker.get('ok') is True
                and digest and marker.get('sha256') == digest and marker.get('context') == context
                and gate.get('ok') is True and gate.get('sha256') == digest and gate.get('context') == context)


def availability_gate(root, job, asset, context, cfg, selected_master, closed_reference_proof=None):
    """Live authorization; authenticate source truths before advising on visuals."""
    gate = {'enabled': availability_enabled(cfg), 'ok': False,
            'sha256': (asset.get('file') or {}).get('sha256'), 'context': context, 'issues': []}
    if not gate['enabled']:
        return gate
    provenance = asset.get('image_provenance_gate') or {}
    if not (gate['sha256'] and provenance.get('ok') is True
            and provenance.get('sha256') == gate['sha256'] and provenance.get('context') == context):
        gate['issues'].append('Current exact-file image provenance required')
        return gate
    try:
        if not selected_master or selected_master != asset.get('master_sha256'):
            raise ValueError('Availability source differs from current selected photograph')
        if asset.get('fourth_closed_box_required'):
            import image_request, fourth_closed_box_qa
            chain = image_request.verify_chain(asset.get('generation_binding'), root=root,
                                               expected_master_sha256=selected_master)
            if chain['job'] != job['id'] or chain['role'] != 'studio_alt':
                raise ValueError('Closed packaging source belongs to another job or role')
            from fourth_packaging_fallback import requested,validate as validate_fallback
            if requested(chain['contract']):
                from pathlib import Path
                import json, hashlib
                fallback=validate_fallback(root,Path(root)/chain['contract_path'],chain['contract'],cfg.get('fourth_closed_box_policy') or {})
                report=json.loads(fourth_closed_box_qa._file(Path(root),closed_reference_proof).read_text())
                fourth_closed_box_qa._observation(report)
                if (report.get('revision')!=fourth_closed_box_qa.REVISION or report.get('job')!=job['id']
                    or report.get('context')!=context or report.get('master_sha256')!=selected_master
                    or report.get('generation_binding_sha256')!=hashlib.sha256((Path(root)/asset['generation_binding']).read_bytes()).hexdigest()
                    or report.get('packaging_research')!=fallback['research']
                    or report.get('native_inspected') is not True or report.get('mobile_inspected') is not True
                    or report.get('packaging_absent') is not True or report.get('outcome')!='pass'):
                    raise ValueError('Fallback availability requires exact independent native/mobile packaging-absent proof')
                for k in ('native_observation','mobile_observation'):
                    if not isinstance(report.get(k),str) or len(report[k].strip())<30:raise ValueError('Actual box-free observations required')
                if report['native_observation'].strip()==report['mobile_observation'].strip():raise ValueError('Native/mobile observations must differ')
                gate.update(ok=True,packaging_mode='box_free_fallback',proof=closed_reference_proof,**fallback)
                return gate
            # Historical executed scene intent is not a new preparation. Authenticate
            # original closed-box facts separately from generated-image observations.
            import json, hashlib
            from pathlib import Path
            root = Path(root)
            descriptor = closed_reference_proof or (chain['contract'].get('packaging_evidence') or {}).get('closed_reference_review')
            report = json.loads(fourth_closed_box_qa._file(root, descriptor).read_text())
            if report.get('revision') != fourth_closed_box_qa.REVISION or report.get('job') != job['id']:
                raise ValueError('Closed original-reference review belongs to another job/revision')
            if closed_reference_proof and (report.get('master_sha256') != selected_master
                    or report.get('generation_binding_sha256') != hashlib.sha256((root/asset['generation_binding']).read_bytes()).hexdigest()):
                raise ValueError('Closed reference report belongs to another authenticated master/chain')
            fourth_closed_box_qa.validate_references(root, chain, report, native=False)
            gate['closed_reference_proof'] = dict(descriptor)
    except (ValueError, TypeError, KeyError, OSError) as exc:
        gate['issues'].append(str(exc))
    gate['ok'] = not gate['issues']
    return gate



ADVISORY_VIDEO_PROFILES = frozenset(['story', 'feed', 'feed-4x5', 'square'])


def validate_advisory_video_family(members, context, policy):
    """Exactly 4 advisory video profiles with matching markers and release QA."""
    if not isinstance(members, list) or not members:
        return ['Advisory video family is empty']
    issues = []
    expected = sorted(ADVISORY_VIDEO_PROFILES)
    profiles = set()
    for m in members:
        profile = m.get('export_profile', '?')
        req = m.get('required_export_profiles')
        if not isinstance(req, list) or len(req) != len(ADVISORY_VIDEO_PROFILES) or set(req) != ADVISORY_VIDEO_PROFILES:
            issues.append(f'{profile}: required_export_profiles must be {expected}')
        profiles.add(profile)
        f = m.get('file') or {}
        if not f.get('sha256'):
            issues.append(f'{profile}: missing file')
            continue
        marker = m.get('video_visual_advisory')
        if not isinstance(marker, dict):
            issues.append(f'{profile}: missing advisory marker')
            continue
        if marker.get('sha256') != f['sha256']:
            issues.append(f'{profile}: stale advisory marker (sha256 mismatch)')
        if marker.get('context') != context:
            issues.append(f'{profile}: stale advisory marker (context mismatch)')
        if not video_visual_advisory(m, context, policy) or not release_ready(m, context, policy):
            issues.append(f'{profile}: release QA not ready')
    missing = sorted(ADVISORY_VIDEO_PROFILES - profiles)
    if missing:
        issues.append(f'Missing advisory video profiles: {missing}')
    if len(members) != len(ADVISORY_VIDEO_PROFILES):
        issues.append(f'Expected {len(ADVISORY_VIDEO_PROFILES)} advisory video members, got {len(members)}')
    return issues


def advisory_video_metadata(asset, context, policy):
    """Derive visual_qa_advisory from a valid video_visual_advisory marker.

    Only valid for perfume videos; consumes updated handbag/jewelry flags."""
    if not isinstance(asset, dict) or asset.get('role') != 'video':
        return None
    marker = asset.get('video_visual_advisory')
    if not isinstance(marker, dict):
        return None
    if (asset.get('product_type', 'perfume') != 'perfume'
            or marker.get('product_type') != 'perfume'
            or asset.get('handbag_video_required')
            or asset.get('handbag_video_gate')
            or asset.get('jewelry_video_pending')):
        return None
    if marker.get('critical_findings') != []:
        return None
    if not video_visual_advisory(asset, context, policy) or not release_ready(asset, context, policy):
        return None
    return {
        'enabled': True,
        'authorization_basis': marker['authorization_basis'],
    }

def release_ready(asset, context, policy=None):
    if asset.get('role') == 'video' and (asset.get('product_type') == 'jewelry' or asset.get('jewelry_video_pending')):
        return False
    if availability_ready(asset, context):
        return True
    from set_palette_qa import release_ready as palette_ready
    from bottle_scale_qa import release_ready as scale_ready
    from fourth_closed_box_qa import release_ready as closed_box_ready
    from fifth_photo_qa import release_ready as fifth_ready
    if not fifth_ready(asset, context):
        return False
    if not palette_ready(asset, context) or not scale_ready(asset, context) or not closed_box_ready(asset, context):
        return False
    if asset.get('role') == 'celebrity':
        from celebrity_advisory import release_ready as celebrity_advisory_ready
        if celebrity_advisory_ready(asset,context):return True
    qa = asset.get('qa', {})
    file = asset.get('file') or {}
    advisory = asset.get('visual_qa_advisory') or {}
    if (asset.get('role') in {'hero', 'detail', 'extra', 'studio_alt', 'studio_fifth', 'notes', 'story'}
            and advisory.get('enabled') is True and advisory.get('authorization_basis')
            and file.get('sha256')):
        gate = asset.get('image_provenance_gate') or {}
        return (gate.get('ok') is True and gate.get('sha256') == file['sha256']
                and gate.get('context') == context)
    visual_advisory = video_visual_advisory(asset, context, policy)
    if (not file.get('sha256') or qa.get('sha256') != file['sha256']
            or qa.get('context') != context or (qa.get('known_defects') and not visual_advisory)):
        return False
    # The dashboard marks product photos once the root enforces observed image QA; every
    # caller sees the same decorated asset, so the gate cannot be skipped by a caller.
    if asset.get('image_qa_required'):
        gate = asset.get('image_qa_gate') or {}
        if gate.get('ok') is not True or gate.get('sha256') != file['sha256'] or gate.get('context') != context:
            return False
    video_gate=asset.get('handbag_video_gate') or {}
    handbag_video=asset.get('role')=='video' and (asset.get('handbag_video_required') is True or asset.get('product_type')=='handbag' or video_gate.get('product_type')=='handbag')
    if handbag_video and (video_gate.get('ok') is not True or video_gate.get('sha256')!=file['sha256'] or video_gate.get('context')!=context):
        return False
    video_revision=video_gate.get('shot_contract_revision') if handbag_video else asset.get('shot_contract_revision')
    if asset.get('role') == 'video' and (handbag_video or video_revision in {'video-shot-contract-r2','video-shot-contract-r3'}):
        payoff = qa.get('product_payoff', {})
        handbag = handbag_video
        if handbag:
            from handbag_video import measured_framing_passes
            observed = qa.get('handbag_framing', {})
            if (qa.get('checks', {}).get('whole_handbag_crop_visual') is not True
                    or qa.get('checks', {}).get('body_prominence_visual') is not True
                    or observed.get('independent_review') is not True
                    or not observed.get('reviewer') or not observed.get('evidence')
                    or not observed.get('temporal_coverage')
                    or observed.get('whole_product_contained') is not True
                    or observed.get('body_prominent') is not True
                    or not measured_framing_passes(observed,video_gate)):
                return False
        if handbag:
            interval=payoff.get('interval')
            if (not isinstance(interval,list) or len(interval)!=2
                    or any(type(t) not in (int,float) or not __import__('math').isfinite(t) for t in interval)
                    or not 0<=interval[0]<interval[1]<=video_gate['binding']['outro_start']
                    or interval[1]-interval[0]<1
                    or video_gate['binding']['outro_start']-interval[1]>1/video_gate['binding']['fps']+.0001
                    or interval[0]>video_gate['binding']['outro_start']-1
                    or not any(x['presence']=='visible' and x['start']<=interval[0] and interval[1]<=x['end'] for x in observed['product_presence_timeline'])):
                return False
        if (qa.get('checks', {}).get('branding_payoff_visual' if handbag else 'front_label_payoff_visual') is not True
                or payoff.get('branding_facing_camera' if handbag else 'label_facing_camera') is not True
                or payoff.get('continuous_seconds', 0) < (1.0 if video_revision == 'video-shot-contract-r3' else 1.5)
                or not payoff.get('ends_before_outro') or not payoff.get('evidence')):
            return False
    if qa.get('status') == 'passed':
        return True
    policy = policy or {}
    if (asset.get('role') != 'video' or qa.get('status') != 'passed_automated'
            or policy.get('unavailable_perceptual_checks') != 'advisory'
            or not policy.get('authorization_basis')):
        return False
    advisories = qa.get('advisories')
    return (isinstance(advisories, list) and bool(advisories)
            and all(x in PERCEPTUAL_ADVISORIES for x in advisories)
            and (qa.get('known_defects') == [] or visual_advisory)
            and bool(qa.get('report')) and bool(qa.get('report_sha256'))
            and all(qa.get('checks', {}).get(k) is True for k in AUTOMATED_VIDEO_CHECKS))

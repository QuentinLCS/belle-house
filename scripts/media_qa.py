"""Exact-file release QA; never equate automated checks with human listening."""

AUTOMATED_VIDEO_CHECKS = (
    'video_decode_complete', 'audio_decode_complete', 'audio_present',
    'audio_non_silent', 'audio_no_clipping', 'geometry_and_duration',
    'native_resolution', 'crop_and_ending_visual', 'product_frames_visual',
)
PERCEPTUAL_ADVISORIES = {'audio_listening', 'normal_speed_playback'}


def release_ready(asset, context, policy=None):
    qa = asset.get('qa', {})
    file = asset.get('file') or {}
    if (not file.get('sha256') or qa.get('sha256') != file['sha256']
            or qa.get('context') != context or qa.get('known_defects')):
        return False
    if asset.get('role') == 'video' and asset.get('shot_contract_revision') in {'video-shot-contract-r2','video-shot-contract-r3'}:
        payoff = qa.get('product_payoff', {})
        if (qa.get('checks', {}).get('front_label_payoff_visual') is not True
                or payoff.get('label_facing_camera') is not True
                or payoff.get('continuous_seconds', 0) < (1.0 if asset.get('shot_contract_revision') == 'video-shot-contract-r3' else 1.5)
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
            and qa.get('known_defects') == []
            and bool(qa.get('report')) and bool(qa.get('report_sha256'))
            and all(qa.get('checks', {}).get(k) is True for k in AUTOMATED_VIDEO_CHECKS))

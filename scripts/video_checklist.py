"""Future opt-in concise perfume video text; existing structured gates stay authoritative."""
import math
from product_types import product_type
from video_request_contract import SAFE_BOX, ending_window
from video_crop_guide import REVISION as GUIDE_REVISION

REVISION = 'framing-direct-video-checklist-r1'


def opted_in(plan):
    if 'video_prompt_revision' not in plan:
        return False
    if plan['video_prompt_revision'] != REVISION:
        raise ValueError('Unsupported video prompt revision')
    if product_type(plan) != 'perfume':
        raise ValueError('Concise direct video checklist supports perfume plans only')
    if plan.get('inspiration_input_revision') != 'direct-drive-original-r1':
        raise ValueError('Concise video text requires the direct original creative input')
    return True


def plain(value, label, max_words):
    if (not isinstance(value, str) or not value.strip() or '\n' in value or '\r' in value
            or '\u200b' in value or '\ufeff' in value or len(value.split()) > max_words):
        raise ValueError(f'Concise video {label} requires one plain line of at most {max_words} words')
    return ' '.join(value.split())


def compile_checklist(plan, config, guide, review, source_contract):
    """Called only after full shot, identity, studio and actual guide validation."""
    if not opted_in(plan):
        raise ValueError('Concise video compiler requires explicit opt-in')
    bounds = guide.get('protected_region_normalized')
    maxima = guide.get('maximum_union_fraction')
    if (guide.get('revision') != GUIDE_REVISION or not isinstance(bounds, list) or len(bounds) != 4
            or not isinstance(maxima, list) or len(maxima) != 2
            or any(type(v) not in (int, float) or not math.isfinite(v) for v in bounds + maxima)
            or not all(math.isclose(v, expected, abs_tol=1e-9) for v, expected in zip(bounds, SAFE_BOX))
            or not all(math.isclose(v, expected, abs_tol=1e-9) for v, expected in
                       zip(maxima, [bounds[2]-bounds[0], bounds[3]-bounds[1]]))):
        raise ValueError('Concise video requires the actual current guide geometry')
    identity = plain(review.get('product_name'), 'reviewed identity', 25)
    palette = source_contract.get('palette')
    if not isinstance(palette, list) or not palette or any(not isinstance(c, str) for c in palette):
        raise ValueError('Concise video requires the validated studio contract palette')
    colors = plain(', '.join(plain(c, 'palette color', 4) for c in palette), 'studio palette', 8)
    audio = plain(plan.get('checklist_audio'), 'audio direction', 15)
    if audio.casefold() in {'none', 'silent', 'no audio'}:
        raise ValueError('Concise video requires an explicit audible direction')
    shots = plan['shot_contract']['shots']
    if len(shots) > 3:
        raise ValueError('Concise video supports at most three structured shots')
    timeline = []
    for shot in shots:
        action = plain(shot.get('action'), 'structured shot action', 12)
        state = shot['product_presence'].upper()
        if shot.get('label_facing_camera') is True:
            state += ',label-front'
        line = f"{shot['start']:g}–{shot['end']:g}s {state}: {action}."
        if shot['product_presence'] == 'reveal':
            line += ' Reveal: ' + plain(shot.get('reveal_mechanism'), 'physical reveal', 10) + '.'
        timeline.append(line)
    cutoff, total = ending_window(plan, config)
    if not math.isfinite(cutoff) or cutoff < 1:
        raise ValueError('Concise video readable window is invalid')
    count = len(plan['references'])
    refs = ','.join(str(i) for i in range(1, count+1))
    text = (f'Wide portrait 9:16: complete cap, bottle, base and contact inside '
            f'x{bounds[0]*100:.0f}–{bounds[2]*100:.0f}%, y{bounds[1]*100:.0f}–{bounds[3]*100:.0f}% every visible frame; '
            f'maximum {maxima[0]*100:.0f}% width and {maxima[1]*100:.0f}% height. '
            'Fixed apparent size; no forward dolly or zoom-in.\n'
            f'Images {refs}: exact {identity}; retain authentic labels/colors. '
            f'Image {count+1} primary studio scene/pose/palette/motion; image {count+2} secondary compatible light/texture only, '
            f'never product/branding/scale; image {count+3} guide only, never render.\n'
            f'Palette: {colors}.\n' + '\n'.join(timeline) + '\n'
            f'Readable front label {cutoff-1:g}–{cutoff:g}s; editor dissolve {cutoff:g}s; continue scene to {plan["parameters"]["duration"]:g}s.\n'
            f'Audio: {audio}.\nPhotorealistic; no clipping, padding, morphing, added text/logos or guide marks.')
    if any(s['product_presence'] == 'absent' for s in shots):
        text += ' ABSENT means no item/fragments/reflections.'
    if len(text.split()) > 150:
        raise ValueError('Complete executed video checklist exceeds 150 words; shorten structured actions/audio')
    return text + '\n'

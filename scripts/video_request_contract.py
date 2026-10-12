"""Validate shot timing before paid submission; compile one authoritative framing block."""
import math

REVISION = 'video-shot-contract-r3'
SAFE_BOX = [.20, .30, .80, .70]

def ending_window(plan, config):
    """Authoritative live-action cutoff shared by full and concise perfume text."""
    duration = plan['parameters']['duration']
    ending = config['video_format_policy']['ending']
    feature = plan.get('video_format') == 'feature'
    total = duration + ending['extension_seconds']
    return total - ending['feature_hold_seconds' if feature else 'short_hold_seconds'], total

def compile_contract(plan, config, root=None, framing_primary=False):
    from product_types import product_type
    if product_type(plan) == 'jewelry':
        raise ValueError('Jewelry video explicitly pending: authenticated jewelry motion contract is not implemented')
    if product_type(plan) == 'handbag':
        if root is None:
            raise ValueError('Handbag video identity requires a project root')
        from handbag_video import compile_contract as compile_handbag
        return compile_handbag(plan, config, root, framing_primary=framing_primary)
    contract = plan.get('shot_contract', {})
    if contract.get('revision') != REVISION:
        raise ValueError('Prepare the current structured video shot contract before spending')
    shots = contract.get('shots', [])
    duration = plan['parameters']['duration']
    feature = plan.get('video_format') == 'feature'
    cutoff, total = ending_window(plan, config)
    if not feature and not 4 <= total <= 8:
        raise ValueError('Final short including outro must be 4–8 seconds')
    previous = 0
    visible = []
    lines = []
    for shot in shots:
        start, end = shot.get('start'), shot.get('end')
        if any(type(v) not in (int, float) or not math.isfinite(v) for v in (start, end)):
            raise ValueError('Shot boundaries must be finite seconds')
        if abs(start - previous) > .001 or not start < end <= duration:
            raise ValueError('Shot timeline must be contiguous and cover the generated duration')
        presence = shot.get('product_presence')
        if presence not in ('absent', 'reveal', 'visible') or not shot.get('action'):
            raise ValueError('Each shot needs product presence and a concrete action')
        if presence == 'reveal' and not shot.get('reveal_mechanism'):
            raise ValueError('Specify the physical reveal mechanism; never morph into a bottle')
        if presence == 'visible' and shot.get('label_facing_camera') is True:
            visible.append(max(0, min(end, cutoff) - start))
        lines.append(f'{start:g}–{end:g}s | {presence.upper()}: {shot["action"]}' +
                     (f' Reveal mechanism: {shot["reveal_mechanism"]}.' if presence == 'reveal' else ''))
        previous = end
    if not shots or abs(previous - duration) > .001:
        raise ValueError('Shot timeline must cover the complete generation')
    final = shots[-1]
    if (final.get('product_presence') != 'visible' or final.get('label_facing_camera') is not True
           
            or min(final['end'], cutoff) - final['start'] < 1.0):
        raise ValueError('Reserve at least 1s continuous readable label-facing product before the scripted ending begins')
    result = ('AUTHORITATIVE SHOT AND FRAMING CONTRACT — prioritize these over decorative detail.\n'
        'Use an environmental medium-wide composition, not a bottle close-up. In EVERY product-visible frame, '
        'the entire bottle including cap and base fits in the CENTRAL 60% width and CENTRAL 40% height '
        '(x20–80%, y30–70%). Aim for bottle height 35% of the portrait, never more than 40%. '
        'Leave generous visible scenery above AND below the bottle. Keep the product centered; '
        'smooth motion is allowed while the label remains sharp, readable and within crop-safe framing. '
        'Follow the camera, product and environmental movement specified in the shot timeline. '
        'Lateral camera travel and parallax may continue without enlarging the bottle; '
        'do not substitute moving foliage for a requested camera move. '
        'No forward dolly, zoom-in or bottle-scale growth during the readable final second. '
        'The safe rectangle is a planning aid, not visible artwork.\n'
        + '\n'.join(lines) +
        f'\nThe editor starts the identity dissolve at {cutoff:g}s. Complete the reveal early enough for the '
        'specified readable product payoff BEFORE that time. The final live-action beat must show the front label facing the lens, fully unobstructed, sharp and consistently legible for the final one second before the outro. Keep the specified smooth motion flowing; no mandatory static hold. Avoid rotation away, rack focus, motion blur or foliage over the label during this readable final second. Do not generate the identity card or overlay text. '
        'Continue the last physical scene to the end of the requested generation.\n'
        'ABSENT means no bottle, cap, fragments, packaging, silhouettes or product-like reflections. '
        'Original product references govern geometry, authentic lettering and materials ONLY in reveal/visible shots. '
        'No morphing, guide lines, borders, blank panels or artificially blurred label.\n')

    if framing_primary:
        from image_crop_guide import primary_prompt
        result = primary_prompt(SAFE_BOX,'perfume',aspect='9:16').replace('photograph', 'video') + '\n' + result
        result = result.replace('Aim for bottle height 35% of the portrait, never more than 40%. ',
                                'Maximum entire protected union height is 40 percent of the TOTAL portrait. ')
    return result

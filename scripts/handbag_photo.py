"""Handbag-only generation and observed-QA contract; perfume bytes are untouched."""
from pathlib import Path

from product_types import IDENTITY_FIELDS, product_type, validate_handbag_identity

COMPILER_REVISION = 'image-prompt-compiler-handbag-r1'


def validate_contract(d, path, root):
    if product_type(d) != 'handbag':
        return
    from photo_set import validate_all_items_contract
    five = validate_all_items_contract(d)
    if d.get('revision') != 'scene-contract-r4' and not five:
        raise ValueError('Handbags require the four-photo scene-contract-r4')
    views = d.get('handbag_views')
    if not isinstance(views, list) or not views or any(v not in {'front', 'back', 'side', 'detail', 'interior', 'top', 'bottom'} for v in views):
        raise ValueError('Handbag contract needs explicit supported handbag_views')
    product = validate_handbag_identity(d.get('handbag_identity') or {}, root, required_views=views)
    if any(d.get(k) for k in ('scent_notes', 'scent_assessment', 'note_tiers')):
        raise ValueError('Handbag scenes use verified product facts, never scent tiers')
    inputs = {(str((Path(path).parent / r['path']).resolve()), r.get('sha256'))
              for r in d.get('product_inputs', []) if r.get('model_input') is True}
    for ref in product['references']:
        if (str((Path(root) / ref['path']).resolve()), ref['sha256']) not in inputs:
            raise ValueError('Every handbag identity reference must be an exact bound model input')


def compile_prompt(d, name, inputs):
    # Import helpers without changing the old perfume compiler or its output.
    from image_request import POSE_WORDS, SUPPORT_WORDS, VIEW_WORDS, _source
    c, light, scene, space, materials = (d[k] for k in ('composition', 'lighting', 'scene', 'space', 'materials'))
    from image_crop_guide import PRIMARY_REVISION
    primary = d.get('framing_guidance', {}).get('revision') == PRIMARY_REVISION
    roles = {
        'hero': 'photo 1 of 4, the full handbag in a recognizable context or situation',
        'studio': 'photo 2 of 4, a controlled studio photograph emphasizing verified material and construction details while retaining the whole handbag',
        'extra': 'photo 3 of 4, a distinct controlled studio construction with a different support, pose and viewpoint',
        'studio_alt': 'photo 4 of 4, another distinct controlled studio photograph differing from both earlier studio photographs',
    }
    from photo_set import workflow_fields
    five = bool(workflow_fields(d))
    if five:
        roles = {k:v.replace('of 4', 'of 5') for k,v in roles.items()}
        roles['studio_fifth'] = 'photo 5 of 5, a further distinct box-free controlled studio photograph of the complete authentic item'
    facts = d['handbag_identity']['identity']
    lines = [
        'One photorealistic photograph, 4:3 landscape, a single real camera exposure. No added text, graphics, logos, borders, panels or collage.',
        'ROLE: ' + roles[d['role']] + '.',
        f'PRODUCT: the exact {name}. Authentic identity references: ' + ', '.join(f'image {i["index"]}' for i in inputs) + '.',
        'IDENTITY: ' + '; '.join(f'{k}: {facts[k]["value"]}' for k in IDENTITY_FIELDS if facts[k].get('status') != 'unknown') + '.',
        'SUPPORTED VIEWS: ' + ', '.join(d['handbag_views']) + '. Do not reveal a view absent from these authenticated references.',
        'UNKNOWN FEATURES: ' + ', '.join(k for k in IDENTITY_FIELDS if facts[k].get('status') == 'unknown')
        + '. Do not invent, expose or assert an unseen construction detail for an unknown feature; compose using only reference-visible evidence.',
        'Preserve exact model proportions, panel construction, stitching, grain or weave, color, hardware shape and finish, closures, authentic branding, handles and straps. References supply identity and material, never copied lighting or scenery. Do not invent detachable parts or hardware.',
        f'SITUATION: {scene["situation"]} {scene["action"]} Anchors: ' + '; '.join(scene['anchors']) + '.',
        f'COMPOSITION: the handbag {POSE_WORDS[c["pose"]]}, {SUPPORT_WORDS[c["support"]]}, '
        + (VIEW_WORDS[c['viewpoint']].replace('close frontal camera','camera facing the front') if primary else VIEW_WORDS[c['viewpoint']]).replace("bottle's", "handbag's") + f'. Planned product scale: {"the complete physical union fits primary guide geometry" if primary else c["subject_scale"]}.',
        ('Keep the entire bag, handles, attached straps, hardware and local contact within primary geometry; keep real proportions and readable branding inside that whole-union limit. Never enlarge the body past the safe area. Crop plan: ' if primary else 'Keep the entire visible handbag, body, handles and all visible straps inside every planned crop, with real breathing room. Keep the bag body itself prominent; long straps must not make a tiny bag appear to meet the scale requirement. Preserve the selected physical pose and never remove straps to fit. Horizontally center the complete product. Crop plan: ') + ('the exact protected-union limits are in the primary framing block' if primary else str(d['crop_plan'])) + '.',
        f'LIGHT: {light["dominant_effect"]} Visible consequences: ' + '; '.join(light['visible_consequences'])
        + '. Sources: ' + '; '.join(_source(x) for x in light['sources']) + f'. Fill: {light["fill_limit"]}. Atmosphere: {light["atmosphere"]}.',
        'SPACE: ' + '; '.join(f'{k}: {v}' for k, v in space.items()) + '.',
        f'MATERIAL: opaque regions: {materials["opaque_regions"]}; transmitting regions: {materials["transmitting_regions"]}. '
        'Leather and fabric retain realistic grain, seams, folds and thickness; metal hardware reflects this scene without glowing. '
        + ('Transmission: ' + materials.get('through_glass', '') if materials['transmitting_regions'].strip().lower() != 'none' else 'Opaque body material never transmits the background.'),
        'PALETTE: ' + ', '.join(d['palette']) + ('. All five photographs share this palette.' if five else '. All four photographs share this palette.'),
        'AVOID: invented scent ingredients or scent tiers; altered branding; missing or fused handles; disconnected straps; incorrect hardware; reference lighting copied into this scene; glowing outlines or HDR halos; ' + '; '.join(d.get('avoid', [])) + '.',
    ]
    return '\n'.join(lines) + '\n'


def observed_identity_issues(observed, contract):
    section = observed.get('handbag_identity') or {}
    issues = []
    views = section.get('views') or {}
    if (views.get('outcome') != 'pass' or views.get('observed_views') != contract['handbag_views']
            or not isinstance(views.get('observation'), str) or len(views['observation'].strip()) < 30):
        issues.append('handbag_identity.views: inspect exact supported views without invented unseen surfaces')
    for field in IDENTITY_FIELDS:
        item = section.get(field) or {}
        if (not isinstance(item.get('observation'), str) or len(item['observation'].strip()) < 30
                or item.get('outcome') != 'pass'):
            issues.append('handbag_identity.' + field + ': independent observed identity comparison must pass')
        if contract['handbag_identity']['identity'][field].get('status') == 'unknown' and item.get('unknown_not_invented') is not True:
            issues.append('handbag_identity.' + field + ': confirm unknown feature was not invented')
    return issues

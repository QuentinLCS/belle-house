"""Jewelry-only generation and observed-QA contract; perfume bytes are untouched."""
from pathlib import Path

from product_types import JEWELRY_IDENTITY_FIELDS, product_type, validate_jewelry_identity

COMPILER_REVISION = 'image-prompt-compiler-jewelry-r1'


def validate_contract(d, path, root):
    if product_type(d) != 'jewelry':
        return
    from photo_set import validate_all_items_contract
    five = validate_all_items_contract(d)
    if d.get('revision') != 'scene-contract-r4' and not five:
        raise ValueError('Jewelry requires the four-photo scene-contract-r4')
    views = d.get('jewelry_views')
    if not isinstance(views, list) or not views or any(v not in {'front', 'back', 'side', 'detail', 'top', 'bottom'} for v in views):
        raise ValueError('Jewelry contract needs explicit supported jewelry_views')
    product = validate_jewelry_identity(d.get('jewelry_identity') or {}, root, required_views=views)
    cfg=product.get('jewelry_configuration')
    if cfg is None and not any(word in product['identity']['model']['value'].casefold() for word in ('bracelet','vòng tay')):
        raise ValueError('Nonbracelet jewelry requires sourced kind/component configuration')
    if any(k in d for k in ('scent_notes', 'scent_assessment', 'note_tiers', 'concentration', 'handbag_identity')):
        raise ValueError('Jewelry scenes use verified product facts, never scent tiers')
    inputs = {(str((Path(path).parent / r['path']).resolve()), r.get('sha256'))
              for r in d.get('product_inputs', []) if r.get('model_input') is True}
    for ref in product['references']:
        if (str((Path(root) / ref['path']).resolve()), ref['sha256']) not in inputs:
            raise ValueError('Every jewelry identity reference must be an exact bound model input')


def compile_prompt(d, name, inputs):
    # Import helpers without changing the old perfume compiler or its output.
    from image_request import POSE_WORDS, SUPPORT_WORDS, VIEW_WORDS, _source
    c, light, scene, space, materials = (d[k] for k in ('composition', 'lighting', 'scene', 'space', 'materials'))
    from image_crop_guide import PRIMARY_REVISION
    primary = d.get('framing_guidance', {}).get('revision') == PRIMARY_REVISION
    roles = {
        'hero': 'photo 1 of 4, the complete bracelet in a recognizable context or situation',
        'studio': 'photo 2 of 4, a controlled studio photograph emphasizing verified material and construction details while retaining the complete bracelet',
        'extra': 'photo 3 of 4, a distinct controlled studio construction with a different support, pose and viewpoint',
        'studio_alt': 'photo 4 of 4, another distinct controlled studio photograph differing from both earlier studio photographs',
    }
    from photo_set import workflow_fields
    five = bool(workflow_fields(d))
    if five:
        roles = {k:v.replace('of 4', 'of 5') for k,v in roles.items()}
        roles['studio_fifth'] = 'photo 5 of 5, a further distinct box-free controlled studio photograph of the complete authentic item'
    facts = d['jewelry_identity']['identity']
    lines = [
        'One photorealistic photograph, 4:3 landscape, a single real camera exposure. No added text, graphics, logos, borders, panels or collage.',
        'ROLE: ' + roles[d['role']] + '.',
        f'PRODUCT: the exact {name}. Authentic identity references: ' + ', '.join(f'image {i["index"]}' for i in inputs) + '.',
        'IDENTITY: ' + '; '.join(f'{k}: {facts[k]["value"]}' for k in JEWELRY_IDENTITY_FIELDS if facts[k].get('status') != 'unknown') + '.',
        'SUPPORTED VIEWS: ' + ', '.join(d['jewelry_views']) + '. Do not reveal a view absent from these authenticated references.',
        'UNKNOWN FEATURES: ' + ', '.join(k for k in JEWELRY_IDENTITY_FIELDS if facts[k].get('status') == 'unknown')
        + '. Do not invent, expose or assert an unseen construction detail for an unknown feature; compose using only reference-visible evidence.',
        'Preserve exact bracelet silhouette, linked or rigid construction, material, metal finish, stones, closure and authentic branding. References supply identity and material, never copied lighting or scenery. Do not invent unseen clasps, stones or settings.',
        f'SITUATION: {scene["situation"]} {scene["action"]} Anchors: ' + '; '.join(scene['anchors']) + '.',
        f'COMPOSITION: the bracelet {POSE_WORDS[c["pose"]]}, {SUPPORT_WORDS[c["support"]]}, '
        + (VIEW_WORDS[c['viewpoint']].replace('close frontal camera','camera facing the front') if primary else VIEW_WORDS[c['viewpoint']]).replace("bottle's", "bracelet's") + f'. Planned product scale: {"the complete physical union fits primary guide geometry" if primary else c["subject_scale"]}.',
        ('Keep the full jewelry, every link, chain, clasp, stone and essential contact inside primary geometry, with authentic proportions and readable identity; never enlarge beyond that whole-union limit. Crop plan: ' if primary else 'Keep the entire bracelet silhouette and all visible links, stones and closure inside every planned crop, with real breathing room. Keep the complete bracelet prominent. Preserve the selected physical pose and never remove links or hide authentic parts to fit. Horizontally center the complete product. Crop plan: ') + ('the exact protected-union limits are in the primary framing block' if primary else str(d['crop_plan'])) + '.',
        f'LIGHT: {light["dominant_effect"]} Visible consequences: ' + '; '.join(light['visible_consequences'])
        + '. Sources: ' + '; '.join(_source(x) for x in light['sources']) + f'. Fill: {light["fill_limit"]}. Atmosphere: {light["atmosphere"]}.',
        'SPACE: ' + '; '.join(f'{k}: {v}' for k, v in space.items()) + '.',
        f'MATERIAL: opaque regions: {materials["opaque_regions"]}; transmitting regions: {materials["transmitting_regions"]}. '
        'Metal retains authentic finish, reflection and thickness; stones retain source-correct color and optical behavior without glowing. '
        + ('Transmission: ' + materials.get('through_glass', '') if materials['transmitting_regions'].strip().lower() != 'none' else 'Opaque metal never transmits the background.'),
        'PALETTE: ' + ', '.join(d['palette']) + ('. All five photographs share this palette.' if five else '. All four photographs share this palette.'),
        'AVOID: invented scent ingredients or scent tiers; altered branding; missing or fused links; invented stones or clasps; altered metal finish; reference lighting copied into this scene; glowing outlines or HDR halos; ' + '; '.join(d.get('avoid', [])) + '.',
    ]
    return '\n'.join(lines) + '\n'


def observed_identity_issues(observed, contract):
    section = observed.get('jewelry_identity') or {}
    issues = []
    configuration=contract['jewelry_identity'].get('jewelry_configuration')
    if configuration is not None and section.get('jewelry_configuration') != configuration:
        issues.append('jewelry_identity.configuration: observed exact kind/components must match originals')
    views = section.get('views') or {}
    if (views.get('outcome') != 'pass' or views.get('observed_views') != contract['jewelry_views']
            or not isinstance(views.get('observation'), str) or len(views['observation'].strip()) < 30):
        issues.append('jewelry_identity.views: inspect exact supported views without invented unseen surfaces')
    for field in JEWELRY_IDENTITY_FIELDS:
        item = section.get(field) or {}
        if (not isinstance(item.get('observation'), str) or len(item['observation'].strip()) < 30
                or item.get('outcome') != 'pass'):
            issues.append('jewelry_identity.' + field + ': independent observed identity comparison must pass')
        if contract['jewelry_identity']['identity'][field].get('status') == 'unknown' and item.get('unknown_not_invented') is not True:
            issues.append('jewelry_identity.' + field + ': confirm unknown feature was not invented')
    return issues

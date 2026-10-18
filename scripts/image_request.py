#!/usr/bin/env python3
"""Prepare and bind product-photo generation requests. Never calls an image provider.

  prepare <scene-contract-r3.json>
      Validates the contract (including the week comparison), compiles the prompt in
      a fixed priority order and writes an immutable request record next to the
      contract: requests/<request_id>/{request.json,prompt.txt}.
  bind <request.json> <master.png> --tool NAME --attestation TEXT
      After the operator ran the image tool with exactly that prompt and those input
      files in that order, binds the actual master (sha256, native size) to the request.
  verify <binding.json> [--master PATH]
      Re-checks master -> binding -> request -> contract -> inputs.
  request-id <scene-contract.json> [--product-name NAME]
      Read-only: prints the id prepare assigns; an additional-generation authority names it.

What this proves: the master, the prompt text, the model inputs and the contract are
mutually consistent and unchanged. What it cannot prove: that the tool was actually
invoked with them. The binding records an operator attestation, labelled
`attested_not_cryptographic`. Nothing here is visual QA.
"""
from contextvars import ContextVar

_EDIT_DEPTH = ContextVar("image_request_edit_depth", default=0)

import argparse
import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path

from PIL import Image

import image_set_direction as direction

ROOT = Path(__file__).resolve().parents[1]
REQUEST_SCHEMA = 'image-request-r1'
BINDING_SCHEMA = 'image-request-binding-r1'
COMPILER_REVISION = 'image-prompt-compiler-r2'


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def rel(path, root):
    path = Path(path).resolve()
    try:
        return str(path.relative_to(Path(root).resolve()))
    except ValueError:
        return str(path)


def resolve(path, root):
    p = Path(path)
    return (p if p.is_absolute() else Path(root) / p).resolve()


def canonical(data):
    return json.dumps(data, sort_keys=True, ensure_ascii=False, separators=(',', ':')).encode()


def request_identity(body, contract_path, data=None):
    """Hashed request identity. Unmarked (all historical) requests hash the body unchanged.

    A marked additional-generation contract pins the user authority that must name this id,
    so the identity hashes the canonical contract without that single pin; the retained
    body still pins the full contract bytes."""
    if 'additional_generation_request_identity' not in body:
        return body
    from first_try_generation import IDENTITY_REVISION
    data = Path(contract_path).read_bytes() if data is None else data  # data: an r3 preview's in-memory derived bytes
    raw = json.loads(data)
    if (hashlib.sha256(data).hexdigest() != body['contract']['sha256']
            or body['additional_generation_request_identity'] != IDENTITY_REVISION
            or raw.get('additional_generation_request_identity') != IDENTITY_REVISION):
        raise ValueError('Additional generation request identity does not match its contract')
    raw.pop('additional_generation_authorization', None)
    contract = {k: v for k, v in body['contract'].items() if k != 'sha256'}
    return {**body, 'contract': {**contract, 'authority_excluded_sha256': hashlib.sha256(canonical(raw)).hexdigest()}}


POSE_WORDS = {
    'upright': 'standing upright', 'inclined': 'leaning at a clear angle', 'lying_label_up': 'lying with the label facing up',
    'lying_on_side': 'lying on its side', 'rotated_in_plane': 'rotated in the picture plane',
}
SUPPORT_WORDS = {
    'standing_on_surface': 'standing on a surface', 'lying_on_surface': 'resting directly on a surface',
    'propped_or_inclined': 'propped against a visible support', 'cradled_in_material': 'cradled in a soft material',
    'suspended': 'suspended by a visible support', 'held_by_hand': 'held by a hand', 'partially_immersed': 'partly in liquid',
    'submerged': 'fully under water', 'embedded_in_material': 'set into a material',
}
VIEW_WORDS = {
    'eye_level': 'camera at the bottle\'s height', 'low_angle': 'camera low, looking slightly up',
    'high_oblique': 'camera high, looking down at an angle', 'overhead': 'camera directly overhead',
    'close_frontal': 'close frontal camera',
}
SCALE_WORDS = {
    'small_environmental': 'the bottle small in a readable environment', 'medium': 'the bottle at medium scale',
    'close_detail': 'a close view with little surrounding scene',
}


def _source(x):
    return f'{x["dominance"].strip()} {x["colour"].strip()} light at {x["position"].strip()} ({x["visibility"].strip()})'


def _sentence(text):
    text = text.strip()
    return text if text.endswith(('.', '!', '?')) else text + '.'


# Feedback r46: photos 2 and 3 are studio photographs by design. The compiler states the
# role so the model builds a controlled studio set for them instead of a real-world location.
ROLE_WORDS = {
    'hero': 'ROLE: photo 1 of 3, the context photograph: the bottle in a recognisable place or situation.',
    'studio': 'ROLE: photo 2 of 3, the scent studio photograph: a deliberately constructed, controlled studio set '
              'arranging the bottle with its verified scent elements. A studio set, not a real-world location or landscape.',
    'extra': 'ROLE: photo 3 of 3, a distinct studio photograph: a deliberately constructed, controlled studio set with its own '
             'construction, support and light. A studio set, not a real-world location or landscape.',
}
STUDIO_ROLES = {'studio', 'extra', 'studio_alt', 'studio_fifth'}


def compiler_revision(revision):
    return {'scene-contract-r4': 'image-prompt-compiler-r3',
            'scene-contract-r5': 'image-prompt-compiler-r4'}.get(revision, COMPILER_REVISION)


def setting_kind(d):
    """'studio' or 'location'. Studio and extra are always studio work; the hero may be either."""
    kind = (d.get('scene') or {}).get('setting_kind')
    return kind or ('studio' if d.get('role') in STUDIO_ROLES else 'location')


def compile_prompt(d, product_name, inputs):
    """Prioritised, concrete prompt: role -> identity -> situation -> composition -> one light -> space -> material -> avoid.

    Each section states a physical arrangement or an observable consequence. Only one
    lighting setup is described; no adjective lists.
    """
    from product_types import product_type
    if product_type(d) == 'jewelry':
        from jewelry_photo import compile_prompt as compile_jewelry
        return compile_jewelry(d, product_name, inputs)
    if product_type(d) == 'handbag':
        from handbag_photo import compile_prompt as compile_handbag
        return compile_handbag(d, product_name, inputs)
    c, light, space, mat, scene = d['composition'], d['lighting'], d['space'], d['materials'], d['scene']
    from image_crop_guide import PRIMARY_REVISION
    primary = d.get('framing_guidance', {}).get('revision') == PRIMARY_REVISION
    studio = setting_kind(d) == 'studio'
    transmits = mat['transmitting_regions'].strip().lower() != 'none'
    refs = ', '.join(f'image {i + 1}' for i in range(len(inputs)))
    plan = d['crop_plan']
    crop = (plan.get('subject') or '; '.join(f'{k}: {v}' for k, v in plan.items())) if isinstance(plan, dict) else str(plan)
    if primary:
        crop = 'the complete protected union follows the exact primary framing block; scene geometry remains authentic'
    role = (ROLE_WORDS.get(d['role']) or
            'ROLE: photo 4 of 4, another distinct studio photograph: a deliberately constructed controlled studio set, with a different construction, support, pose and viewpoint from both earlier studio photographs.')
    if d['role'] == 'hero' and studio:
        role = 'ROLE: photo 1 of 3, the context photograph, staged as a constructed set that reads as a clear situation.'
    if d.get('revision') == 'scene-contract-r4':
        role = role.replace('of 3', 'of 4')
    if d.get('revision') == 'scene-contract-r5':
        role = role.replace('of 3', 'of 5').replace('of 4', 'of 5')
        if d['role'] == 'studio_fifth':
            role = ('ROLE: photo 5 of 5, a distinct box-free controlled studio photograph. '
                    'The bottle is the prominent subject. No retail box, packaging, lid or tray anywhere in frame.')
    from fourth_packaging_fallback import requested as box_free_fourth
    if d.get('role')=='studio_alt' and box_free_fourth(d):
        role += ' Explicit authorized box-free fourth photograph: no retail box, packaging, lid, tray or packaging cylinder anywhere in frame. Preserve exact complete prominent bottle.'
    if primary:
        role = role.replace('prominent subject', 'complete readable subject').replace('prominent bottle', 'bottle within primary geometry')
    lines = [
        'One photorealistic photograph, 4:3 landscape, a single real camera exposure. '
        'No added text, graphics, logos, borders, panels or collage.',
        role,
        f'PRODUCT ({refs}): the exact {product_name}. The references establish identity and material only: copy its shape, '
        'proportions, cap, printed label lettering and layout, coatings and liquid colour. Do not copy their backdrop, '
        'lighting or highlights. Parts that are genuinely opaque (listed below as opaque) keep their real colour, including '
        'white or ivory. Light the bottle only with this scene\'s light.',
        f'SITUATION: {scene["situation"].strip()} {scene["action"].strip()} '
        f'{"Set elements" if studio else "Recognisable anchors"}: {"; ".join(scene["anchors"])}.',
        f'COMPOSITION: the bottle {POSE_WORDS[c["pose"]]}, {SUPPORT_WORDS[c["support"]]}, {VIEW_WORDS[c["viewpoint"]].replace('close frontal camera', 'camera facing the front') if primary else VIEW_WORDS[c["viewpoint"]]}, '
        f'{"a complete product within primary framing geometry" if primary else SCALE_WORDS[c["subject_scale"]]}. Whole bottle, cap and base inside the central crop-safe area '
        f'({crop}), horizontally centred; the {"set" if studio else "real scene"} continues to every edge.',
        f'LIGHT: {light["dominant_effect"].strip()} It must visibly produce: {"; ".join(light["visible_consequences"])}. '
        f'Sources: {"; ".join(_source(x) for x in light["sources"])}. '
        f'Fill: {light["fill_limit"].strip()} Keep real shadow so this effect stays visible. Atmosphere: {light["atmosphere"]}.',
        f'SPACE: foreground {space["foreground"]}; midground {space["midground"]}; background {space["background"]}. '
        f'True-scale anchors: {"; ".join(space["scale_anchors"])}. '
        f'{"Surface character" if studio else "Natural irregularity"}: {_sentence(space["irregularity"])} '
        f'Focus: {_sentence(space["focus_falloff"])}',
    ]
    if not transmits:
        lines.append(f'MATERIAL: the bottle is opaque ({mat["opaque_regions"]}); it never glows or shows the scene through it.')
    else:
        lines.append(f'MATERIAL: these regions transmit this scene ({mat["transmitting_regions"]}): {_sentence(mat["through_glass"])} '
                     f'These stay opaque: {_sentence(mat["opaque_regions"])}')
    lines.append(f'PALETTE: {", ".join(d["palette"])}.')
    avoid = list(d.get('avoid', []))
    if transmits:
        avoid.append('a fixed pale interior copied from the reference that hides this scene behind the clear regions '
                     '(bounded reflections and refraction are fine)')
    avoid += ['reference lighting copied without adapting it to this scene', 'glowing outlines or HDR halos']
    if studio:
        lines.append('STUDIO FOCUS: a clean controlled backdrop and deliberate deep focus are valid; '
                     'follow the chosen set construction and focus plan.')
    else:
        avoid.append('painted-looking distant scenery or distant detail inconsistent with the chosen focus plan')
    lines.append('AVOID: ' + '; '.join(avoid) + '.')
    return '\n'.join(lines) + '\n'


def edit_source_input(d, contract_path, root):
    """Validate a generated composition source without promoting it to product truth.

    This optional extension leaves ordinary r2 requests and prompts byte-identical.
    The source's complete prior chain remains live evidence, not a QA exemption.
    """
    framing_edit = validate_framing_edit(d)
    if 'edit_source' not in d:
        return None
    edit = d['edit_source']
    use = FRAMING_EDIT_USE if framing_edit else 'composition_outpaint_only'
    if not isinstance(edit, dict) or edit.get('use') != use:
        raise ValueError('edit_source requires use ' + use)
    if edit.get('identity_authority') is not False:
        raise ValueError('edit_source identity_authority must be false')
    # The framing edit's operation is compiled, never free text that could preserve the old set.
    fields = ('path', 'sha256', 'generation_binding', 'generation_binding_sha256')
    fields += () if framing_edit else ('preserve', 'operation')
    if framing_edit and set(edit) != {'use', 'identity_authority', *fields}:
        raise ValueError('Framing edit_source has a fixed operation; omit preserve/operation')
    for field in fields:
        if not isinstance(edit.get(field), str) or not edit[field].strip():
            raise ValueError(f'edit_source requires {field}')
    source = (contract_path.parent / edit['path']).resolve()
    binding = (contract_path.parent / edit['generation_binding']).resolve()
    if not source.is_file() or sha(source) != edit['sha256']:
        raise ValueError('edit_source master changed or missing')
    if not binding.is_file() or sha(binding) != edit['generation_binding_sha256']:
        raise ValueError('edit_source binding changed or missing')
    # A hash-bound previous chain cannot reference its own future bytes. Limit
    # nesting nonetheless so malformed/deep untrusted chains fail predictably.
    depth = _EDIT_DEPTH.get()
    if depth >= 1:
        raise ValueError('edit_source permits one outpaint only; chained edits are not supported')
    previous = json.loads(binding.read_text())
    if resolve(previous.get('master', {}).get('path', ''), root) != source:
        raise ValueError('edit_source path must match the prior binding master path')
    if any(r.get('sha256') == edit['sha256'] for r in d['product_inputs']):
        raise ValueError('edit_source cannot also be a product identity reference')
    if framing_edit and any(r.get('sha256') == edit['sha256'] for r in d.get('research_references', [])):
        raise ValueError('Framing edit_source cannot replace the fresh direct creative original')
    if not framing_edit and any(len(edit[k].strip()) < 20 for k in ('preserve', 'operation')):
        raise ValueError('edit_source preserve and operation require specific instructions')
    token = _EDIT_DEPTH.set(depth + 1)
    try:
        chain = verify_chain(binding, root=root, master_path=source, expected_master_sha256=edit['sha256'])
    finally:
        _EDIT_DEPTH.reset(token)
    if (chain['job'], chain['role']) != (d['job'], d['role']):
        raise ValueError('edit_source must belong to the same job and role')
    if chain['contract'].get('product') != d.get('product'):
        raise ValueError('edit_source must depict the same exact product')
    from product_types import product_type
    if product_type(chain['contract']) != product_type(d):
        raise ValueError('edit_source product category differs')
    if product_type(d) == 'jewelry' and chain['contract'].get('jewelry_identity') != d.get('jewelry_identity'):
        raise ValueError('edit_source jewelry identity differs')
    if product_type(d) == 'handbag' and chain['contract'].get('handbag_identity') != d.get('handbag_identity'):
        raise ValueError('edit_source handbag identity differs')
    if framing_edit and d.get('prompt_profile') == DIRECT_PROFILE_V6:
        # r6: the prior scene must itself be the same typed sourced stack, never a beside-box source.
        from packaging_arrangement import check as arrangement_check, pins
        prior = chain['contract']
        if (prior.get('prompt_profile') != DIRECT_PROFILE_V6 or 'framing_repair_revision' in prior
                or not arrangement_check(prior) or pins(prior) != pins(d)):
            raise ValueError('r6 framing edit_source must be the same typed sourced stack, pair and proof pins')
    result = {'path': rel(source, root), 'sha256': edit['sha256'], 'use': edit['use'],
              'identity_authority': False,
              'generation_binding': {'path': rel(binding, root), 'sha256': edit['generation_binding_sha256']},
              'prior_request_id': chain['request_id']}
    if not framing_edit:
        result.update(preserve=edit['preserve'].strip(), operation=edit['operation'].strip())
    return result


CONCISE_PROFILE = 'framing-concise-r1'
CONCISE_COMPILER = 'image-prompt-compiler-framing-concise-r1'

def concise_prompt(d, name, identity_inputs, edit, framing):
    """Explicit new contracts only; never recompile a historical profile through this path."""
    from image_crop_guide import PRIMARY_REVISION
    if not framing or framing[2]['revision'] != PRIMARY_REVISION:
        raise ValueError('Concise framing requires the actual current primary guide')
    if edit is None:
        raise ValueError('Controlled concise framing requires composition_outpaint_only edit source')
    direction = d.get('concise_direction')
    if not isinstance(direction, dict) or set(direction) != {'scene', 'light', 'palette', 'target_union_width_fraction'}:
        raise ValueError('Concise direction requires scene, light, palette and target_union_width_fraction')
    for key in ('scene', 'light', 'palette'):
        if not isinstance(direction[key], str) or not 10 <= len(direction[key].strip()) <= 500:
            raise ValueError('Concise direction text must be specific and bounded')
    target = direction['target_union_width_fraction']
    maximum = framing[2]['maximum_union_fraction'][0]
    if type(target) not in (float, int) or not .1 <= target <= min(.30, maximum):
        raise ValueError('Concise whole-group width must fit the primary guide and not exceed30percent')
    lines = [framing[1].strip(),
        f'CAMERA OPERATION: widen the real camera field until the COMPLETE product, attached straps and essential support union occupies {target*100:.1f} percent of TOTAL image width. Center that union inside the guide. Surrounding continuous photographed scenery occupies the remaining field. Keep authentic proportions; do not crop, remove parts or add padding, borders, repeated pixels or blurred filler.',
        f'IDENTITY: exact {name}. Images ' + ', '.join(str(x['index']) for x in identity_inputs) + ' are the sole authentic identity authority. Preserve their exact model, monogram, materials, colors, hardware, handles and attached strap geometry. Show only authenticated visible views.',
        f'EDIT SOURCE: image {len(identity_inputs)+1} supplies composition and palette only, never identity truth. Preserve: {edit["preserve"]} Operation: {edit["operation"]}',
        'SCENE: '+direction['scene'].strip(), 'LIGHT: '+direction['light'].strip(), 'PALETTE: '+direction['palette'].strip(),
        'One photorealistic4:3 camera exposure. No added campaign text or logos. Final input is the composition guide only; never render its lines or words.']
    result='\n'.join(lines)+'\n'
    if len(result.split()) > 450:
        raise ValueError('Concise prompt exceeds450words; shorten explicit direction rather than truncate')
    return result


CHECKLIST_PROFILE = 'framing-checklist-r1'
CHECKLIST_COMPILER = 'image-prompt-compiler-framing-checklist-r1'

def checklist_prompt(d, name, identity_inputs, edit, framing):
    from image_crop_guide import PRIMARY_REVISION
    if not framing or framing[2]['revision'] != PRIMARY_REVISION:
        raise ValueError('Checklist requires the actual primary guide')
    meta=framing[2]; bounds=meta['protected_region_normalized']; maximum=meta['maximum_union_fraction']
    target=d.get('checklist_target_union_width_fraction',maximum[0]*.9)
    if type(target) not in (int,float) or not .05 <= target <= maximum[0]:
        raise ValueError('Checklist target must fit the exact guide')
    selected=d['drive_reference_review']['selected_file_ids']
    refs=[r for r in d['research_references'] if r.get('drive_file_id') in selected]
    if len(refs)!=1 or not isinstance(refs[0].get('application'),str) or not refs[0]['application'].strip():
        raise ValueError('Checklist needs one selected Drive visual adaptation')
    lines=[
        f'- Product: exact {name}; authentic identity only from images '+','.join(str(x['index']) for x in identity_inputs)+'.',
        '- Scene/light: '+refs[0]['application'].strip(),
        '- Palette: '+', '.join(d['palette'])+'.',
        f'- Wide camera: whole-group width {target*100:.1f}% of frame; centered within x{bounds[0]*100:.1f}–{bounds[2]*100:.1f}%, y{bounds[1]*100:.1f}–{bounds[3]*100:.1f}%; maximum width/height {maximum[0]*100:.1f}%/{maximum[1]*100:.1f}%.',
        '- Preserve complete authentic product, packaging when required, attached parts and essential support; real proportions.']
    from product_types import product_type
    from fourth_packaging_fallback import requested as box_free_fourth
    if product_type(d) == 'perfume':
        if d.get('role') == 'studio_fifth' or (d.get('role') == 'studio_alt' and box_free_fourth(d)):
            lines.append('- Packaging: none; no box, lid or tray.')
        elif d.get('role') == 'studio_alt':
            lines.append('- Packaging: bottle outside beside its authentic fully closed matching retail box.')
    if edit:
        lines.append(f'- Image{len(identity_inputs)+1}: composition-only source; preserve arrangement/palette, widen continuous real scenery; originals govern identity.')
    lines.extend(['- Photorealistic4:3 exposure; no padding, filler, added text or campaign logos.',
                  '- Final image: planning guide only; obey safe area, never render guide markings.'])
    result='\n'.join(lines)+'\n'
    if len(result.split())>150:
        raise ValueError('Checklist exceeds150words; shorten selected application/palette, never truncate')
    return result


DIRECT_PROFILE = 'framing-direct-reference-r1'
DIRECT_COMPILER = 'image-prompt-compiler-framing-direct-reference-r1'

def direct_prompt(d, name, inputs, framing):
    from image_crop_guide import PRIMARY_REVISION,JEWELRY_REVISION
    if not framing or framing[2]['revision'] not in (PRIMARY_REVISION,JEWELRY_REVISION):
        raise ValueError('Direct references require the actual primary guide')
    meta=framing[2]; b=meta['protected_region_normalized']; m=meta['maximum_union_fraction']
    target=d.get('checklist_target_union_width_fraction',m[0]*.9)
    if type(target) not in (int,float) or not .05 <= target <= m[0]:
        raise ValueError('Whole-group target must fit guide')
    identity=[str(x['index']) for x in inputs if x['use']=='identity_material_only']
    creative=[str(x['index']) for x in inputs if x['use']=='creative_style_only']
    edits=[str(x['index']) for x in inputs if x['use']=='composition_outpaint_only']
    from product_types import product_type
    packaging=''
    if product_type(d)=='perfume':
        from fourth_packaging_fallback import requested
        if d.get('role')=='studio_fifth' or requested(d):
            packaging=' No box, tray, lid or packaging.'
        elif d.get('role')=='studio_alt':
            packaging=' Bottle outside beside its authentic fully closed assembled retail box.'
    lines=[f'- Exact {name}: images '+','.join(identity)+' alone govern product identity.',
           '- Images '+','.join(creative)+': creative scene and lighting direction only; do not copy their product or branding.',
           '- Palette: '+', '.join(d['palette'])+'.',
           f'- Wide camera: complete group {target*100:.1f}% frame width; inside x{b[0]*100:.1f}–{b[2]*100:.1f}%, y{b[1]*100:.1f}–{b[3]*100:.1f}%; maximum width/height {m[0]*100:.1f}%/{m[1]*100:.1f}%.',
           '- Preserve authentic proportions, complete product, attached parts and essential contact/support.'+packaging]
    if edits: lines.append('- Image '+','.join(edits)+': composition only; preserve arrangement, widen continuous real scenery.')
    lines.extend(['- Photorealistic4:3; no padding, filler or added campaign text/logos.',
                  '- Final image is the framing guide: obey bounds; never render guide markings.'])
    result='\n'.join(lines)+'\n'
    if len(result.split())>150: raise ValueError('Direct prompt exceeds150words; shorten palette/product name')
    return result


DIRECT_PROFILE_V2 = 'framing-direct-reference-r2'
DIRECT_COMPILER_V2 = 'image-prompt-compiler-framing-direct-reference-r2'

def direct_prompt_v2(d, name, inputs, framing):
    # Preserve the prior compiler verbatim; reorder only a separately versioned new profile.
    prior=direct_prompt(d,name,inputs,framing).splitlines()
    geometry=next(line for line in prior if line.startswith('- Wide camera:'))
    identity=prior[0]
    creative=[str(x['index']) for x in inputs if x['use']=='creative_style_only']
    palette=next(line for line in prior if line.startswith('- Palette:'))
    parts=next(line for line in prior if line.startswith('- Preserve'))
    configuration=(d.get('jewelry_identity') or {}).get('jewelry_configuration')
    if configuration is not None:
        included=', '.join(k for k,v in configuration['components'].items() if v['included'])
        parts+=' Exact '+configuration['kind']+' with '+included+' only; do not invent excluded components.'
    edits=[line for line in prior if line.startswith('- Image ')]
    lines=[geometry.replace('- Wide camera:', '- FRAMING FIRST: wide view, small centered complete group. Move camera farther back;'),
           identity,
           '- Use image '+','.join(creative)+' to guide the scene composition and lighting. Replace its depicted product with the exact authentic item; never borrow its product or branding.',
           palette,parts,*edits,
           '- Photorealistic4:3; photograph the whole scene continuously. No crop, padding, filler or added campaign text/logos.',
           '- Final image is the framing guide: obey its safe area; never render guide markings.']
    result='\n'.join(lines)+'\n'
    if len(result.split())>150: raise ValueError('Direct r2 prompt exceeds150words; shorten pure-color palette/product name')
    return result


DIRECT_PROFILE_V3 = 'framing-direct-reference-r3'
DIRECT_COMPILER_V3 = 'image-prompt-compiler-framing-direct-reference-r3'

def direct_prompt_v3(d, name, inputs, framing):
    lines=direct_prompt_v2(d,name,inputs,framing).splitlines()
    creative=','.join(str(x['index']) for x in inputs if x['use']=='creative_style_only')
    identity=','.join(str(x['index']) for x in inputs if x['use']=='identity_material_only')
    lines=[('- Use image '+creative+' for scene and lighting only. Remove every depicted product; show exactly one authentic item from images '+identity+'. No other jewelry/products or copied branding.')
           if line.startswith('- Use image ') else line for line in lines]
    result='\n'.join(lines)+'\n'
    if len(result.split())>150: raise ValueError('Direct r3 prompt exceeds150words; shorten pure-color palette/product name')
    return result



DIRECT_PROFILE_V4 = 'framing-direct-reference-r4-necklace-loop'
DIRECT_COMPILER_V4 = 'image-prompt-compiler-framing-direct-reference-r4-necklace-loop'
NECKLACE_ROLE_PALETTE_REVISION = 'necklace-role-palette-r1'
SCENE_REFERENCE_REVISION = 'physical-support-pose-viewpoint-r1'

def validate_scene_reference(d):
    if 'scene_reference_revision' not in d:
        return False
    from photo_set import validate_all_items_contract
    if (d['scene_reference_revision'] not in (SCENE_REFERENCE_REVISION, 'physical-support-pose-viewpoint-r2-scale')
            or d.get('prompt_profile') not in (DIRECT_PROFILE_V4,DIRECT_PROFILE_V5,DIRECT_PROFILE_V6,DIRECT_PROFILE_V7,DIRECT_PROFILE_V8)
            or (d.get('prompt_profile') in (DIRECT_PROFILE_V7,DIRECT_PROFILE_V8) and d['scene_reference_revision'] != 'physical-support-pose-viewpoint-r2-scale')):
        raise ValueError('Unsupported scene reference revision or profile')
    if not validate_all_items_contract(d):
        raise ValueError('Scene reference fidelity requires next-run five-photo enrollment')
    if d.get('prompt_profile') == DIRECT_PROFILE_V4 and not validate_necklace_role_palette(d):
        raise ValueError('Necklace scene fidelity requires explicit role/palette revision')
    return True

def apply_scene_reference(lines, d, inputs):
    if not validate_scene_reference(d):
        return
    creative=','.join(str(x['index']) for x in inputs if x['use']=='creative_style_only')
    if not creative:
        raise ValueError('Scene fidelity requires direct creative inputs')
    if d['scene_reference_revision']=='physical-support-pose-viewpoint-r2-scale' and d.get('role')=='hero':
        for index,line in enumerate(lines):
            if line.startswith('- Hero:'):
                lines[index]='- Hero: genuine outdoor location with visible environmental context.'
    for index,line in enumerate(lines):
        if (line.startswith('- Use image ') or line.startswith('- Creative ') or line.startswith('- Creative:')
                or (line.startswith('- Image ') and ': scene/light only;' in line)):
            suffix=line.split('item.',1)[1] if 'item.' in line else ''
            fidelity=(' Keep creative support/pose/viewpoint; ignore its product size/placement. Authentic printed labels stay unchanged; guide governs framing.'
                if d['scene_reference_revision']=='physical-support-pose-viewpoint-r2-scale' else
                ' Keep the creative image’s physical support, product pose and viewpoint; fit the framing guide.')
            lines[index]=('- Creative '+creative+': remove depicted products/branding; show one authentic item.'+suffix+fidelity)
            return
    raise ValueError('Scene fidelity requires a canonical creative clause')

def validate_necklace_role_palette(d):
    if 'role_palette_revision' not in d:
        return False
    from photo_set import validate_all_items_contract
    if (d['role_palette_revision'] not in (NECKLACE_ROLE_PALETTE_REVISION, 'necklace-role-palette-r2-compact')
            or d.get('prompt_profile') != DIRECT_PROFILE_V4):
        raise ValueError('Unsupported necklace role/palette revision or profile')
    if not validate_all_items_contract(d):
        raise ValueError('Necklace role/palette requires next-run five-photo enrollment')
    if d.get('role') not in ('hero','studio','extra','studio_alt','studio_fifth'):
        raise ValueError('Unsupported necklace photo role')
    return True

def append_source_constraints(lines, d):
    """Opt-in sourced identity limits; absent keeps historical prompts byte-exact."""
    if 'source_constraints' not in d:
        return
    from photo_set import workflow_fields
    if not workflow_fields(d):
        raise ValueError('Source constraints require next-run five-photo enrollment')
    values = d['source_constraints']
    if (not isinstance(values, list) or not 1 <= len(values) <= 3
            or any(not isinstance(value, str) or not value or value != value.strip()
                   or value.startswith('-') or any(ord(c) < 32 or ord(c) == 127 for c in value)
                   for value in values)):
        raise ValueError('Source constraints require one to three nonempty strings')
    limits = ' '.join(' '.join(value.split()) for value in values)
    if len(limits.split()) > 25:
        raise ValueError('Source constraints exceed25words')
    lines.insert(-1, '- Source limits: ' + limits)

def apply_studio_set(lines, d, inputs):
    """Opt-in r109 perfume studio set clause; absent marker keeps historical prompts byte-exact."""
    from studio_set import apply
    apply(lines, d, inputs)

FRAMING_EDIT_REVISION = 'source-scene-framing-edit-r1'
FRAMING_EDIT_USE = 'composition_framing_edit_only'
FRAMING_EDIT_COMPILER = 'image-prompt-compiler-framing-direct-reference-r5-source-scene-framing-edit-r1'
# r6 typed sourced-stack edits compile separately; the r5 id above is unchanged.
FRAMING_EDIT_COMPILER_V6 = 'image-prompt-compiler-framing-direct-reference-r6-target-footprint-source-scene-framing-edit-r1'
STACK_EDIT_SCENE = ' Scene fills remaining frame.'

def validate_framing_edit(d):
    """Opt-in camera-distance edit of a bound generated r5 perfume studio_alt scene, or of an r6
    one whose contract is the typed sourced closed-box stack (packaging_arrangement).

    Unlike composition_outpaint_only it preserves no arrangement: the fresh direct creative
    stays the whole-set authority (r109), the authentic originals the sole product/box authority."""
    if 'framing_repair_revision' not in d:
        return False
    if d['framing_repair_revision'] != FRAMING_EDIT_REVISION:
        raise ValueError('Unsupported framing_repair_revision')
    from product_types import product_type
    from fourth_packaging_fallback import requested
    from studio_set import validate as validate_studio_set
    from packaging_arrangement import check as arrangement_check
    profile = d.get('prompt_profile')
    if (profile not in (DIRECT_PROFILE_V5, DIRECT_PROFILE_V6) or d.get('role') != 'studio_alt'
            or product_type(d) != 'perfume' or requested(d) or validate_studio_set(d) is None
            or arrangement_check(d) != (profile == DIRECT_PROFILE_V6)):
        raise ValueError('Framing edit requires a boxed r109 perfume studio_alt r5 contract or typed sourced r6 stack')
    edit = d.get('edit_source')
    if not isinstance(edit, dict) or edit.get('use') != FRAMING_EDIT_USE:
        raise ValueError('Framing edit requires edit_source use ' + FRAMING_EDIT_USE)
    return True

def apply_framing_edit(lines, d, inputs):
    """Opt-in framing edit line; absent marker keeps historical prompts byte-exact. True when marked."""
    edits = [str(x['index']) for x in inputs if x['use'] == FRAMING_EDIT_USE]
    if not validate_framing_edit(d):
        if edits:
            raise ValueError(FRAMING_EDIT_USE + ' requires framing_repair_revision ' + FRAMING_EDIT_REVISION)
        return False
    rank = {'identity_material_only': 0, FRAMING_EDIT_USE: 1, 'creative_style_only': 2, 'composition_guide_only': 3}
    order = [rank.get(x['use'], -1) for x in inputs]
    if len(edits) != 1 or -1 in order or order != sorted(order) or not {0, 2} <= set(order):
        raise ValueError('Framing edit requires originals, one generated scene, the fresh creative, then the guide')
    if d['prompt_profile'] == DIRECT_PROFILE_V6:
        # Typed stack: packaging_arrangement.apply_prompt then pins the exact five-input order.
        head = lines[0]
        if not head.startswith('- FRAMING FIRST: match final guide envelope ') or not head.endswith(STACK_EDIT_SCENE):
            raise ValueError('Framing edit requires the canonical r6 framing line')
        # Numeric envelope stays first; the fixed zoom-out line replaces the generic scene words.
        lines[0] = head[:-len(STACK_EDIT_SCENE)]
        lines.insert(1, '- EDIT image ' + edits[0] + ': double camera distance; roughly halve whole-group '
                     'dimensions to fit guide. No resizing/padding; not identity/set authority.')
        return True
    head, wide, back = lines[0], ' wide camera;', ' Move camera back.'
    if not head.startswith('- FRAMING FIRST:' + wide) or not head.endswith(back):
        raise ValueError('Framing edit requires the canonical r5 framing line')
    # The explicit zoom-out line replaces the generic camera words; guide numbers stay first.
    lines[0] = head.replace(wide, '', 1)[:-len(back)]
    lines.insert(1, '- EDIT image ' + edits[0] + ': zoom real camera out until complete '
                 'bottle/closed-box/contact fits guide. Not identity/set authority.')
    return True

def direct_prompt_v4(d, name, inputs, framing):
    role_palette = validate_necklace_role_palette(d)
    from image_crop_guide import NECKLACE_REVISION, NECKLACE_FLAT_REVISION, JEWELRY_REVISION
    layout=d.get('necklace_loop_layout_revision')
    if layout not in (None,'flat-visible-loop-r1'): raise ValueError('Unsupported necklace loop layout')
    expected_guide=NECKLACE_FLAT_REVISION if layout else NECKLACE_REVISION
    cfg=(d.get('jewelry_identity') or {}).get('jewelry_configuration') or {}
    if (d.get('product_type')!='jewelry' or cfg.get('kind') not in ('pendant','necklace') or
        not all(cfg.get('components',{}).get(k,{}).get('included') for k in ('chain','clasp','pendant')) or
        not framing or framing[2]['revision']!=expected_guide):
        raise ValueError('Necklace loop profile requires sourced complete chain/clasp and positive loop guide')
    facts=d['jewelry_identity']['identity']
    display=facts['brand']['value']+' '+facts['model']['value']
    if d.get('role_palette_revision') == 'necklace-role-palette-r2-compact':
        if (not any(x['use']=='identity_material_only' for x in inputs) or
                not any(x['use']=='creative_style_only' for x in inputs) or
                any(x['use']=='composition_outpaint_only' for x in inputs)):
            raise ValueError('Compact necklace requires authentic identity and direct creative inputs, without composition edits')
        meta=framing[2]; b=meta['protected_region_normalized']; m=meta['maximum_union_fraction']
        target=d.get('checklist_target_union_width_fraction',m[0]*.9)
        if type(target) not in (int,float) or not .05<=target<=m[0]:
            raise ValueError('Whole-group target must fit guide')
        if layout and meta.get('necklace_loop_width_fraction') != target:
            raise ValueError('Flat loop guide and outgoing target must agree')
        identity=','.join(str(x['index']) for x in inputs if x['use']=='identity_material_only')
        creative=','.join(str(x['index']) for x in inputs if x['use']=='creative_style_only')
        lines=[f'- FRAMING FIRST: wide4:3; whole item/contact {target*100:.1f}% width; x{b[0]*100:.1f}–{b[2]*100:.1f}%, y{b[1]*100:.1f}–{b[3]*100:.1f}%; maximum {m[0]*100:.1f}% width/{m[1]*100:.1f}% height. Move camera back.',
               '- Exact '+display+': images '+identity+' alone govern identity.',
               '- Hero: context only.' if d['role']=='hero' else '- Studio only; no lifestyle context.',
               '- Image '+creative+': scene/light only; remove depicted products/branding. Show one authentic item.',
               '- Palette: '+', '.join(d['palette'])+'; override creative colors, preserve authentic item colors.',
               '- Entire chain: compact closed visible loop; clasp/pendant exposed, authentic attachment/proportions/contact. No hidden/off-frame parts, padding, filler or campaign text/logos.',
               '- Final image: framing guide only; obey safe area, never render markings.']
        if layout:
            lines[-2]='- Entire chain flat: compact closed visible loop; clasp/pendant exposed, authentic attachment/proportions/surface contact. No floating/hidden/off-frame parts, padding, filler or campaign text/logos.'
        apply_scene_reference(lines,d,inputs)
        append_source_constraints(lines,d)
        result='\n'.join(lines)+'\n'
        if len(result.split())>150: raise ValueError('Necklace loop prompt exceeds150words')
        return result
    # Full variant/SKU remains bound in the immutable contract and request product.
    legacy_meta=dict(framing[2],revision=JEWELRY_REVISION)
    lines=direct_prompt_v3(d,display,inputs,(framing[0],framing[1],legacy_meta)).splitlines()
    lines=[('- Arrange the entire chain as a compact closed visible loop, pendant and clasp exposed inside frame. No chain beyond edges or behind props. Preserve authentic proportions and attachment.')
           if line.startswith('- Preserve') else line for line in lines]
    if layout:
        if framing[2].get('necklace_loop_width_fraction')!=d.get('checklist_target_union_width_fraction'):
            raise ValueError('Flat loop guide and outgoing target must agree')
        lines=[('- Lay the entire chain flat as a compact closed visible loop, clasp and pendant exposed with real surface contact. No upright/floating chain, off-frame continuation or hidden parts. Preserve authentic proportions.')
               if line.startswith('- Arrange') else line for line in lines]
    if role_palette:
        lines.insert(2, '- Hero: context only.' if d['role']=='hero' else '- Studio only; no lifestyle context.')
        lines=[('- Palette: '+', '.join(d['palette'])+'; override creative colors, preserve authentic item colors.')
               if line.startswith('- Palette:') else line for line in lines]
    apply_scene_reference(lines, d, inputs)
    append_source_constraints(lines, d)
    result='\n'.join(lines)+'\n'
    if len(result.split())>150: raise ValueError('Necklace loop prompt exceeds150words')
    return result


DIRECT_PROFILE_V5 = 'framing-direct-reference-r5-role-palette'
DIRECT_COMPILER_V5 = 'image-prompt-compiler-framing-direct-reference-r5-role-palette'

def direct_prompt_v5(d, name, inputs, framing):
    # New opt-in only: no historical compiler or product-name override changes.
    cfg=(d.get('jewelry_identity') or {}).get('jewelry_configuration')
    if cfg and cfg.get('kind') in ('pendant','necklace'):
        raise ValueError('Necklace/pendant requires the sourced positive-loop r4 profile')
    if not framing: raise ValueError('Direct r5 requires an actual framing guide')
    meta=framing[2]; b=meta['protected_region_normalized']; m=meta['maximum_union_fraction']
    target=d.get('checklist_target_union_width_fraction',m[0]*.9)
    if type(target) not in (int,float) or not .05<=target<=m[0]: raise ValueError('Whole-group target must fit guide')
    role=d.get('role')
    if role not in ('hero','studio','detail','extra','studio_alt','studio_fifth'): raise ValueError('Unsupported direct r5 photo role')
    identity=','.join(str(x['index']) for x in inputs if x['use']=='identity_material_only')
    creative=','.join(str(x['index']) for x in inputs if x['use']=='creative_style_only')
    from product_types import product_type
    from fourth_packaging_fallback import requested
    packaging=''
    if product_type(d)=='perfume':
        if role=='studio_fifth' or requested(d): packaging=' No box, tray, lid or packaging.'
        elif role=='studio_alt': packaging=' Bottle outside beside its authentic fully closed assembled retail box.'
    from photo_set import workflow_fields
    if workflow_fields(d) and role=='studio_fifth':packaging=' No box, tray, lid or packaging.'
    lines=[f'- FRAMING FIRST: wide camera; entire item/contact {target*100:.1f}% width; x{b[0]*100:.1f}–{b[2]*100:.1f}%, y{b[1]*100:.1f}–{b[3]*100:.1f}%; maximum {m[0]*100:.1f}% width/{m[1]*100:.1f}% height. Move camera back.',
           '- Exact '+name+': images '+identity+' alone govern identity.',
           '- Hero: context only.' if role=='hero' else '- Studio photograph only; no lifestyle context.',
           '- Image '+creative+': scene/light only; remove depicted products/branding. Show one authentic item.'+packaging,
           '- Shared set palette: '+', '.join(d['palette'])+'; overrides creative colors. Preserve authentic product and packaging colors.',
           '- Preserve proportions, complete attached parts and real contact. Photorealistic4:3; no crop, padding, filler or campaign text/logos.',
           '- Final image: framing guide only; obey safe area, never render markings.']
    cfg=(d.get('jewelry_identity') or {}).get('jewelry_configuration')
    if cfg:
        included=','.join(k for k,v in cfg['components'].items() if v['included'])
        lines[-2]='- Complete '+cfg['kind']+' with '+included+' only; preserve proportions and grounded contact. Photorealistic4:3; no crop, padding, filler or campaign text/logos.'
    edits=','.join(str(x['index']) for x in inputs if x['use']=='composition_outpaint_only')
    if edits:lines.insert(-1,'- Image '+edits+': composition only; preserve arrangement, widen continuous real scenery.')
    apply_scene_reference(lines, d, inputs)
    apply_studio_set(lines, d, inputs)
    apply_framing_edit(lines, d, inputs)
    append_source_constraints(lines, d)
    result='\n'.join(lines)+'\n'
    if len(result.split())>150: raise ValueError('Direct r5 exceeds150words; retain essential identity constraints')
    return result


DIRECT_PROFILE_V6 = 'framing-direct-reference-r6-target-footprint'
DIRECT_COMPILER_V6 = 'image-prompt-compiler-framing-direct-reference-r6-target-footprint'

def direct_prompt_v6(d, name, inputs, framing):
    from image_crop_guide import TARGET_REVISION
    from packaging_arrangement import check as arrangement_check
    arranged = arrangement_check(d)  # typed sourced stack only; legacy contracts unaffected
    if not framing or framing[2]['revision'] != TARGET_REVISION:
        raise ValueError('Target profile requires target-footprint guide')
    if any(x['use']=='composition_outpaint_only' for x in inputs):
        raise ValueError('Target profile does not permit composition-preserving edit inputs')
    cfg=(d.get('jewelry_identity') or {}).get('jewelry_configuration')
    if cfg and cfg.get('kind') in ('pendant','necklace'):
        raise ValueError('Necklace retains sourced positive-loop profile')
    meta = framing[2]
    if meta['target_footprint'] != d.get('framing_target'):
        raise ValueError('Target footprint and outgoing prompt must agree')
    identity = ','.join(str(x['index']) for x in inputs if x['use']=='identity_material_only')
    creative = ','.join(str(x['index']) for x in inputs if x['use']=='creative_style_only')
    t = meta['target_footprint']; b = meta['target_footprint_normalized']
    if not identity or not creative:
        raise ValueError('Target profile requires authentic and direct creative inputs')
    role = d.get('role'); packaging = ''
    if role not in ('hero','studio','detail','extra','studio_alt','studio_fifth'):
        raise ValueError('Unsupported target photo role')
    from product_types import product_type
    kind=product_type(d)
    from fourth_packaging_fallback import requested
    if role=='studio_fifth' or (kind=='perfume' and requested(d)):
        packaging = ' No packaging.'
    elif kind=='perfume' and role=='studio_alt':
        packaging = ' Bottle beside fully closed matching retail box.'
    lines = [f"- FRAMING FIRST: match final guide envelope {t['width_fraction']*100:.2f}% width/{t['height_fraction']*100:.2f}% height, x{b[0]*100:.2f}–{b[2]*100:.2f}%, y{b[1]*100:.2f}–{b[3]*100:.2f}%. Scene fills remaining frame.",
             '- '+name+': originals '+identity+' govern appearance/geometry only. IGNORE their subject size/crop.',
             '- Creative '+creative+': scene/light only; IGNORE product size/placement; remove depicted products/branding. Show exactly one authentic item.',
             '- Hero: context only.' if role=='hero' else '- Studio only; no lifestyle context.',
             '- Palette: '+', '.join(d['palette'])+'; overrides creative colors; preserve authentic item/packaging colors.',
             '- Center product body and complete union. Preserve proportions, attached parts, required packaging/support/contact.'+packaging,
             '- Photorealistic4:3; no padding/filler/added text/logos.',
             '- Final guide controls footprint size/position only, never item shape. Never render markings.']
    if cfg:
        included=','.join(k for k,v in cfg['components'].items() if v['included'])
        lines[5]='- Center complete '+cfg['kind']+' with '+included+' only; preserve authentic proportions, sourced attachments and contact.'
    apply_scene_reference(lines, d, inputs)
    apply_studio_set(lines, d, inputs)
    edited = apply_framing_edit(lines, d, inputs)  # typed-stack opt-in only; unmarked bytes unchanged
    append_source_constraints(lines, d)
    if arranged:
        # After the unchanged r109 whole-set clause: only the packaging pose sentence changes.
        from packaging_arrangement import apply_prompt
        apply_prompt(lines, inputs, framing_edit=edited)
    result = '\n'.join(lines)+'\n'
    if len(result.split())>150:raise ValueError('Target prompt exceeds150words; shorten identity/palette/limits')
    return result


DIRECT_PROFILE_V7 = 'framing-direct-reference-r7-authentic-layout'
DIRECT_COMPILER_V7 = 'image-prompt-compiler-framing-direct-reference-r7-authentic-layout'
DIRECT_PROFILE_V8 = 'framing-direct-reference-r8-authentic-complete-group'
DIRECT_COMPILER_V8 = 'image-prompt-compiler-framing-direct-reference-r8-authentic-complete-group'

def direct_prompt_v8(d, name, inputs, framing):
    from image_crop_guide import COMPLETE_GROUP_REVISION
    if not framing or framing[2]['revision'] != COMPLETE_GROUP_REVISION:
        raise ValueError('Complete-group layout requires matching guide')
    if any(x['use']=='composition_outpaint_only' for x in inputs):
        raise ValueError('Complete-group layout does not permit generated edit inputs')
    identity=','.join(str(x['index']) for x in inputs if x['use']=='identity_material_only')
    creative=','.join(str(x['index']) for x in inputs if x['use']=='creative_style_only')
    if not identity or not creative or d.get('role') not in ('hero','studio','detail','extra','studio_alt','studio_fifth'):
        raise ValueError('Complete-group layout requires supported role and direct original inputs')
    b=framing[2]['placed_rectangle_normalized'];kind=framing[2]['complete_group']['kind']
    parts='Complete bag, connected handles/straps and contact; no packaging.' if kind=='complete_handbag' else 'Complete bottle beside fully closed matching box and contact.'
    lines=[
        '- Use FINAL IMAGE as BASE LAYOUT: retain displayed complete-group size/location; replace planning background with creative scene. Never render annotations.',
        '- '+name+': originals '+identity+' alone govern identity/proportions; IGNORE their subject size/crop.',
        '- Creative '+creative+': scene/light only; remove depicted products/branding.',
        '- Hero: context only.' if d['role']=='hero' else '- Studio only; no lifestyle context.',
        '- Palette: '+', '.join(d['palette'])+'; overrides creative colors; preserve authentic item/packaging colors.',
        '- '+parts+' Photorealistic4:3; no padding/filler/added text/logos.',
        f"- Diagram controls size/location only: {(b[2]-b[0])*100:.2f}% width/{(b[3]-b[1])*100:.2f}% height. Scene fills remainder."
    ]
    apply_scene_reference(lines,d,inputs)
    apply_studio_set(lines,d,inputs)
    if kind=='bottle_closed_box':
        lines=[line.replace('show one authentic item.', 'show only the authentic bottle and its matching box.') for line in lines]
    append_source_constraints(lines,d)
    result='\n'.join(lines)+'\n'
    if len(result.split())>150:raise ValueError('Complete-group prompt exceeds150words')
    return result

def direct_prompt_v7(d, name, inputs, framing):
    from image_crop_guide import AUTHENTIC_LAYOUT_REVISION
    if not framing or framing[2]['revision'] != AUTHENTIC_LAYOUT_REVISION:
        raise ValueError('Authentic layout requires matching guide')
    if any(x['use']=='composition_outpaint_only' for x in inputs):
        raise ValueError('Authentic layout does not permit output repair inputs')
    identity=','.join(str(x['index']) for x in inputs if x['use']=='identity_material_only')
    creative=','.join(str(x['index']) for x in inputs if x['use']=='creative_style_only')
    if not identity or not creative:raise ValueError('Authentic layout requires direct identity and creative originals')
    if d.get('role') not in ('hero','studio','detail','extra','studio_fifth'):
        raise ValueError('Unsupported single-bottle layout role')
    b=framing[2]['placed_rectangle_normalized']
    lines=[
        '- Use FINAL IMAGE as BASE LAYOUT: keep displayed product size/location; replace planning background with scene/light from creative '+creative+'. Never render guide annotations.',
        '- '+name+': originals '+identity+' are sole identity truth; preserve appearance/proportions, IGNORE their subject size/crop.',
        '- Creative: scene/light only; remove depicted products/branding. Show exactly one authentic item.',
        '- Hero: context only.' if d['role']=='hero' else '- Studio only; no lifestyle context.',
        '- Palette: '+', '.join(d['palette'])+'; overrides creative colors; preserve authentic item/packaging colors.',
        '- Complete cap/glass/base and contact. No packaging. Photorealistic4:3; no padding/filler/added text/logos.',
        f"- Diagram is size/location authority only: displayed crop {(b[2]-b[0])*100:.2f}% width/{(b[3]-b[1])*100:.2f}% height, centered. Scene fills remaining frame."
    ]
    apply_scene_reference(lines,d,inputs)
    apply_studio_set(lines,d,inputs)
    append_source_constraints(lines,d)
    result='\n'.join(lines)+'\n'
    if len(result.split())>150:raise ValueError('Authentic layout prompt exceeds150words')
    return result


def validate_new_direct_profile(d, *, require_primary=True):
    """New prepare/POST gate only; historical verification is unchanged."""
    from inspiration_selection import PRODUCT_POLICY, VARIETY_POLICY
    from packaging_arrangement import check as arrangement_check
    arrangement_check(d)  # sourced stack marker or on-box position must be the typed opt-in
    if d.get('inspiration_usage_policy') not in (PRODUCT_POLICY, VARIETY_POLICY):
        raise ValueError('New still requires product-scoped inspiration policy')
    from primary_object_generation import validate_contract as validate_primary_contract
    if require_primary or 'framing_policy_revision' in d:validate_primary_contract(d)
    cfg=(d.get('jewelry_identity') or {}).get('jewelry_configuration')
    necklace=d.get('product_type')=='jewelry' and cfg and cfg.get('kind') in ('pendant','necklace')
    if necklace:
        if d.get('prompt_profile')!=DIRECT_PROFILE_V4 or not all((cfg.get('components',{}).get(k) or {}).get('included') is True for k in ('chain','clasp','pendant')):
            raise ValueError('New necklace requires sourced chain/clasp/pendant and positive-loop r4')
    elif d.get('prompt_profile') not in (DIRECT_PROFILE_V5,DIRECT_PROFILE_V6,DIRECT_PROFILE_V7,DIRECT_PROFILE_V8):
        raise ValueError('New ordinary still requires role/palette r5')


def build_request(contract_path, root=ROOT, product_name=None, check_week=True, overlay=None):
    """Canonical request body and prompt, derived only from the contract and its inputs.

    overlay (automatic-input-copies-r3 preview only, input_sheets.preview): the not yet staged derived contract
    {path, source, bytes, inputs}. The source is validated on disk; the derived bytes must be exactly that source plus
    input_sheets, and their in-memory sheet inputs stand in for the replay. Prepare re-derives from disk and compares."""
    contract_path = Path(contract_path).resolve()
    d = direction.validate_scene_contract_r3(contract_path, root=root, check_week=check_week)
    contract_bytes = None
    if overlay is not None:
        if Path(overlay['source']).resolve() != contract_path:
            raise ValueError('Preview overlay belongs to another source contract')
        marked = json.loads(overlay['bytes'])
        if {k: v for k, v in marked.items() if k != 'input_sheets'} != d or 'input_sheets' not in marked:
            raise ValueError('Preview overlay is not exactly its source contract plus input_sheets')
        contract_path, contract_bytes, d = Path(overlay['path']).resolve(), overlay['bytes'], marked
    validate_necklace_role_palette(d)
    validate_scene_reference(d)
    from studio_set import validate as validate_studio_set
    validate_studio_set(d)
    from packaging_arrangement import check as arrangement_check
    arrangement_check(d)
    if 'creative_adaptation_revision' in d and 'framing_policy_revision' not in d:
        raise ValueError('creative_adaptation_revision compiles only through primary-object generation')
    if 'variant_group' in d and 'framing_policy_revision' not in d:
        raise ValueError('variant_group compiles only through primary-object generation')
    if 'row_product_group' in d and 'framing_policy_revision' not in d:
        raise ValueError('row_product_group compiles only through primary-object generation')
    if 'source_brief_props' in d and 'framing_policy_revision' not in d:
        raise ValueError('source_brief_props compiles only through primary-object generation')
    if 'boxed_group_centering_revision' in d and 'framing_policy_revision' not in d:
        raise ValueError('boxed_group_centering_revision compiles only through primary-object generation')
    if 'lighting_choice_revision' in d and 'framing_policy_revision' not in d:
        raise ValueError('lighting_choice_revision compiles only through primary-object generation')
    if 'primary_closure_revision' in d and 'framing_policy_revision' not in d:
        raise ValueError('primary_closure_revision compiles only through primary-object generation')
    if ('physical_direction_revision' in d or 'physical_direction' in d) and 'framing_policy_revision' not in d:
        raise ValueError('physical_direction_revision compiles only through primary-object generation')
    if 'bracelet_primary_revision' in d and 'framing_policy_revision' not in d:
        raise ValueError('bracelet_primary_revision compiles only through primary-object generation')
    if 'creative_restraint_revision' in d and 'framing_policy_revision' not in d:
        raise ValueError('creative_restraint_revision compiles only through primary-object generation')
    if ('print_orientation_revision' in d or 'print_orientation_reference' in d) and 'framing_policy_revision' not in d:
        raise ValueError('print_orientation_revision compiles only through primary-object generation')
    from variant_group import check_sources as check_variant_group
    check_variant_group(d, contract_path, root)
    from row_product_group import check_sources as check_row_group
    check_row_group(d, contract_path, root)
    inputs = [{'index': i + 1, 'path': rel((contract_path.parent / r['path']).resolve(), root), 'sha256': r['sha256'],
               'use': r['use']} for i, r in enumerate(x for x in d['product_inputs'] if x.get('model_input'))]
    # AGENTS r120 (exception to r118): a marked grouped role sends its verified authentic
    # sheets in place of the direct originals; absent marker keeps bytes and ids.
    from input_sheets import model_inputs as sheet_inputs
    sheets = sheet_inputs(d, contract_path, root) if overlay is None else overlay['inputs']
    if sheets is not None:
        inputs = [{'index': i + 1, **x} for i, x in enumerate(sheets)]
    # AGENTS r140: an exact turned copy of one authentic original follows the originals; absent marker keeps bytes and ids.
    from primary_object_generation import print_reference
    turned = print_reference(d, contract_path, root)
    if turned is not None:
        inputs.append({'index': len(inputs) + 1, **turned})
    name = product_name or d.get('product') or d['job']
    # Compile PRODUCT against authentic inputs only. Never number the generated
    # scene as another identity/material source.
    prompt = compile_prompt(d, name, inputs)
    from drive_reference_review import validate as validate_drive_review, prompt_section
    prompt += prompt_section(validate_drive_review(d, contract_path))
    from inspiration_selection import prompt_section as selection_prompt
    prompt += selection_prompt(d, contract_path)
    edit = edit_source_input(d, contract_path, root)
    if edit is not None and edit['use'] == FRAMING_EDIT_USE:
        # r5 recompiles the whole prompt; no outpaint staging text or free-text preserve.
        inputs.append({'index': len(inputs) + 1, 'path': edit['path'], 'sha256': edit['sha256'], 'use': edit['use']})
    elif edit is not None:
        number = len(inputs) + 1
        inputs.append({'index': number, 'path': edit['path'], 'sha256': edit['sha256'],
                       'use': edit['use']})
        prompt += (f"EDIT SOURCE (image {number}): a previously generated photograph, supplied ONLY for "
                   "composition-preserving outpainting, never as product identity or material truth. "
                   "Earlier PRODUCT references remain the sole identity authority: retain the depicted bottle only "
                   "where it agrees with those originals; never copy an identity discrepancy. Preserve the existing "
                   "photograph rather than recreate its bottle or redesign its scene. "
                   f"PRESERVE: {edit['preserve']} OPERATION: {edit['operation']}\n")
        if d.get('product_type') == 'handbag':
            # This branch affects only newly explicit handbag contracts.
            prompt = prompt.replace('depicted bottle', 'depicted handbag').replace('its bottle', 'its handbag')
        elif d.get('product_type') == 'jewelry':
            prompt = prompt.replace('depicted bottle', 'depicted bracelet').replace('its bottle', 'its bracelet')
    if d.get('prompt_profile') in (DIRECT_PROFILE,DIRECT_PROFILE_V2,DIRECT_PROFILE_V3,DIRECT_PROFILE_V4,DIRECT_PROFILE_V5,DIRECT_PROFILE_V6,DIRECT_PROFILE_V7,DIRECT_PROFILE_V8):
        selected=d['drive_reference_review']['selected_file_ids']
        for fid in selected:
            reference=next(x for x in d['research_references'] if x.get('drive_file_id')==fid)
            inputs.append({'index':len(inputs)+1, 'path':rel((contract_path.parent/reference['path']).resolve(),root),
                           'sha256':reference['sha256'], 'use':'creative_style_only', 'identity_authority':False, 'drive_file_id':fid})
    from generation_framing import validate as validate_framing
    framing = validate_framing(d, contract_path, root)
    if framing:
        descriptor, guidance, guide_metadata = framing
        inputs.append({'index': len(inputs) + 1, **descriptor})
        from image_crop_guide import PRIMARY_REVISION
        if guide_metadata['revision'] == PRIMARY_REVISION:
            prompt = guidance + prompt
        else:
            prompt += guidance
    if 'framing_policy_revision' in d:
        from primary_object_generation import prompt as primary_prompt
        prompt=primary_prompt(d,name,inputs,framing)
    elif d.get('prompt_profile') == CONCISE_PROFILE:
        prompt = concise_prompt(d, name, [x for x in inputs if x.get('use') not in {'composition_outpaint_only', 'composition_guide_only'}], edit, framing)
    elif d.get('prompt_profile') == CHECKLIST_PROFILE:
        prompt = checklist_prompt(d, name, [x for x in inputs if x.get('use') not in {'composition_outpaint_only','composition_guide_only'}], edit, framing)
    elif d.get('prompt_profile') == DIRECT_PROFILE:
        prompt = direct_prompt(d, name, inputs, framing)
    elif d.get('prompt_profile') == DIRECT_PROFILE_V2:
        prompt = direct_prompt_v2(d,name,inputs,framing)
    elif d.get('prompt_profile') == DIRECT_PROFILE_V3:
        prompt = direct_prompt_v3(d,name,inputs,framing)
    elif d.get('prompt_profile') == DIRECT_PROFILE_V4:
        prompt = direct_prompt_v4(d,name,inputs,framing)
    elif d.get('prompt_profile') == DIRECT_PROFILE_V5:
        prompt = direct_prompt_v5(d,name,inputs,framing)
    elif d.get('prompt_profile') == DIRECT_PROFILE_V6:
        prompt = direct_prompt_v6(d,name,inputs,framing)
    elif d.get('prompt_profile') == DIRECT_PROFILE_V7:
        prompt = direct_prompt_v7(d,name,inputs,framing)
    elif d.get('prompt_profile') == DIRECT_PROFILE_V8:
        prompt = direct_prompt_v8(d,name,inputs,framing)
    elif 'prompt_profile' in d:
        raise ValueError('Unsupported explicit prompt profile')
    body = {
        'schema': REQUEST_SCHEMA, 'job': d['job'], 'role': d['role'], 'product': name,
        'contract': {'path': rel(contract_path, root),
                     'sha256': sha(contract_path) if contract_bytes is None else hashlib.sha256(contract_bytes).hexdigest(),
                     'revision': d['revision']},
        'feedback_revision': d['feedback_revision'], 'generation_contract_revision': d['generation_contract_revision'],
        'compiler_revision': compiler_revision(d['revision']), 'prompt_sha256': hashlib.sha256(prompt.encode()).hexdigest(),
        'model_inputs': inputs,
        'research_only': [r['sha256'] for r in d['research_references']],
        'tool_invocation': 'external: run the image tool with exactly prompt.txt and model_inputs in index order',
    }
    if edit is not None:
        body['edit_source'] = edit
    if framing:
        body['framing_guidance'] = guide_metadata
        body['tool_invocation'] = 'external: immediately run image_request.py preflight on this immutable request, then send exactly prompt.txt and every model_input in index order, including the final composition guide'
    if d.get('inspiration_selection'):
        from inspiration_selection import validate_generation_selection
        review = d['drive_reference_review']
        inventory = json.loads((contract_path.parent / review['inventory_path']).resolve().read_text())
        body['inspiration_selection'] = validate_generation_selection(d, contract_path, inventory)
    if d.get('product_type') == 'handbag':
        from handbag_photo import COMPILER_REVISION as handbag_compiler
        body.update(product_type='handbag', compiler_revision=handbag_compiler)
    if d.get('product_type') == 'jewelry':
        from jewelry_photo import COMPILER_REVISION as jewelry_compiler
        body.update(product_type='jewelry', compiler_revision=jewelry_compiler)

    from image_crop_guide import PRIMARY_REVISION
    if d.get('framing_guidance', {}).get('revision') == PRIMARY_REVISION:
        body['compiler_revision'] = 'image-prompt-compiler-framing-primary-r1'
    if d.get('prompt_profile') == CONCISE_PROFILE:
        body['prompt_profile'] = CONCISE_PROFILE
        body['compiler_revision'] = CONCISE_COMPILER
    if d.get('prompt_profile') == CHECKLIST_PROFILE:
        body['prompt_profile'] = CHECKLIST_PROFILE
        body['compiler_revision'] = CHECKLIST_COMPILER
    if d.get('prompt_profile') == DIRECT_PROFILE:
        body['prompt_profile'] = DIRECT_PROFILE
        body['compiler_revision'] = DIRECT_COMPILER
        body['research_only'] = [r['sha256'] for r in d['research_references'] if not r.get('model_input')]
    if d.get('prompt_profile') == DIRECT_PROFILE_V2:
        body['prompt_profile'] = DIRECT_PROFILE_V2
        body['compiler_revision'] = DIRECT_COMPILER_V2
        body['research_only'] = [r['sha256'] for r in d['research_references'] if not r.get('model_input')]
    if d.get('prompt_profile') == DIRECT_PROFILE_V3:
        body['prompt_profile'] = DIRECT_PROFILE_V3
        body['compiler_revision'] = DIRECT_COMPILER_V3
        body['research_only'] = [r['sha256'] for r in d['research_references'] if not r.get('model_input')]
    if d.get('prompt_profile') == DIRECT_PROFILE_V4:
        body['prompt_profile'] = DIRECT_PROFILE_V4
        body['compiler_revision'] = DIRECT_COMPILER_V4
        body['research_only'] = [r['sha256'] for r in d['research_references'] if not r.get('model_input')]
    if d.get('prompt_profile') == DIRECT_PROFILE_V5:
        body.update(prompt_profile=DIRECT_PROFILE_V5,compiler_revision=DIRECT_COMPILER_V5)
        body['research_only']=[r['sha256'] for r in d['research_references'] if not r.get('model_input')]
    if d.get('prompt_profile') == DIRECT_PROFILE_V6:
        body.update(prompt_profile=DIRECT_PROFILE_V6,compiler_revision=DIRECT_COMPILER_V6)
        body['research_only']=[r['sha256'] for r in d['research_references'] if not r.get('model_input')]
    if d.get('prompt_profile') == DIRECT_PROFILE_V8:
        body.update(prompt_profile=DIRECT_PROFILE_V8,compiler_revision=DIRECT_COMPILER_V8)
        body['research_only']=[r['sha256'] for r in d['research_references'] if not r.get('model_input')]
    if d.get('prompt_profile') == DIRECT_PROFILE_V7:
        body.update(prompt_profile=DIRECT_PROFILE_V7,compiler_revision=DIRECT_COMPILER_V7)
        body['research_only']=[r['sha256'] for r in d['research_references'] if not r.get('model_input')]
    if 'framing_repair_revision' in d:
        body['compiler_revision']=(FRAMING_EDIT_COMPILER_V6 if d.get('prompt_profile')==DIRECT_PROFILE_V6
                                   else FRAMING_EDIT_COMPILER)
    for marker in ('role_palette_revision','scene_reference_revision','studio_set_revision','studio_ingredients','studio_set_kind','studio_ingredient_roles','studio_ingredient_style','creative_adaptation_revision','framing_repair_revision','scene_exclusions','variant_group','row_product_group','input_sheets','boxed_group_centering_revision','primary_closure_revision','physical_direction_revision','physical_direction','creative_restraint_revision','print_orientation_revision','print_orientation_reference'):
        if marker in d:
            body[marker]=d[marker]
    if 'framing_policy_revision' in d:
        from primary_object_generation import validate_contract,COMPILER
        validate_contract(d)
        body.update(framing_policy_revision=d['framing_policy_revision'],compiler_revision=COMPILER)
    if 'additional_generation_request_identity' in d:
        body['additional_generation_request_identity'] = d['additional_generation_request_identity']
    if 'source_brief_props' in d:
        body['source_brief_props'] = d['source_brief_props']
    request_id = f"img-{d['job']}-{d['role']}-{hashlib.sha256(canonical(request_identity(body, contract_path, contract_bytes))).hexdigest()[:12]}"
    return body, prompt, request_id, d


def prepare(contract_path, root=ROOT, product_name=None, reference_run=None):
    from inspiration_selection import preparation_lock
    with preparation_lock(root):
        return _prepare(contract_path, root, product_name, reference_run)


def _prepare(contract_path, root=ROOT, product_name=None, reference_run=None):
    contract_path = Path(contract_path).resolve()
    from first_try_generation import require_new as require_first_try
    require_first_try(json.loads(contract_path.read_text()), root)
    # AGENTS r110: held, excess, exception-member and exception-draft jobs get no new ordinary request.
    from production_scope import require_new_production
    require_new_production(root, json.loads(contract_path.read_text()).get('job'), purpose='image preparation')
    # source-identity-completion-r1: a fresh ordinary contract carries a complete current source binding.
    from source_identity_completion import require_fresh as require_source_identity
    require_source_identity(json.loads(contract_path.read_text()), root)
    # AGENTS r136: a joint row child carries exactly its queued and reviewed members; a single item carries none.
    from row_product_group import require_current as require_row_group
    require_row_group(json.loads(contract_path.read_text()), root)
    from generation_framing import validate as validate_framing
    from photo_set import require_next_run_contract
    require_next_run_contract(json.loads(contract_path.read_text()), root, reference_run)
    validate_new_direct_profile(json.loads(contract_path.read_text()))
    from source_brief_props import require_current as require_source_brief
    require_source_brief(json.loads(contract_path.read_text()), root)
    from studio_set import require_new as require_studio_set
    require_studio_set(json.loads(contract_path.read_text()), root, contract_path)
    validate_framing(json.loads(contract_path.read_text()), contract_path, root, require=True)
    # automatic-input-copies-r1: once root has adopted the standing policy, a fresh unmarked grouped role whose
    # direct originals exceed the tool limit is staged and derived here, once; otherwise this is the source path.
    from input_sheets import auto_contract, rollback, require_count, preview
    # automatic-input-copies-r3: the in-memory preview id (what request-id printed and the authority names) must be
    # exactly the id of what is staged and replayed from disk below; otherwise nothing is published.
    overlay = preview(contract_path, root)
    expected = (build_request(contract_path, root, product_name, overlay=overlay)[2]
                if overlay is not None and 'bytes' in overlay else None)
    contract_path, created = auto_contract(contract_path, root)
    try:
        body, prompt, request_id, d = build_request(contract_path, root, product_name)
        if expected is not None and request_id != expected:
            raise ValueError(f'Staged automatic-input-copies-r3 request {request_id} differs from its read-only preview '
                             f'{expected}; nothing is published, root reconciles')
        require_count(body['model_inputs'])  # never truncate or drop an input
        from variant_group import check_siblings
        check_siblings(d, root, contract_path)
        from row_product_group import check_siblings as check_row_siblings
        check_row_siblings(d, root, contract_path)
        # The exact id is now known: an additional authority must name it before any request is written.
        require_first_try(d, root, request_id=request_id, preparing=True)
        from drive_reference_review import validate as validate_drive_review
        validate_drive_review(d, contract_path, preparing=True, run_id=reference_run, root=root)
        from fourth_closed_box_qa import validate_preparation
        config_path = Path(root) / 'config/workflow.json'
        config = json.loads(config_path.read_text()) if config_path.is_file() else {}
        validate_preparation(root, contract_path, d, config.get('fourth_closed_box_policy') or {})
        folder = contract_path.parent / 'requests' / request_id
        if folder.exists():
            raise ValueError(f'Request {request_id} already exists; requests are immutable')
    except BaseException:
        rollback(created)  # only what this call staged; a reused or historical bundle stays
        raise
    folder.mkdir(parents=True)
    (folder / 'prompt.txt').write_text(prompt)
    record = {**body, 'request_id': request_id, 'prompt_path': rel(folder / 'prompt.txt', root),
              'prepared_at': datetime.now(timezone.utc).isoformat()}
    (folder / 'request.json').write_text(json.dumps(record, ensure_ascii=False, indent=2) + '\n')
    from inspiration_selection import write_usage
    write_usage(root, body['inspiration_selection'], d['job'], d['role'], contract=body['contract'])
    return folder / 'request.json'


def _strict_verify_request(request_path, root=ROOT):
    """Re-derive the request from its contract: any edit to the prompt, inputs, order,
    revisions or id after prepare is detected (consistency, not proof of tool invocation)."""
    request_path = Path(request_path).resolve()
    r = json.loads(request_path.read_text())
    if r.get('schema') != REQUEST_SCHEMA:
        raise ValueError('Not an image request record')
    compiler = compiler_revision((r.get('contract') or {}).get('revision'))
    if r.get('product_type') == 'handbag':
        from handbag_photo import COMPILER_REVISION as compiler
    if r.get('product_type') == 'jewelry':
        from jewelry_photo import COMPILER_REVISION as compiler
    from image_crop_guide import PRIMARY_REVISION
    if r.get('framing_guidance', {}).get('revision') == PRIMARY_REVISION:
        compiler = 'image-prompt-compiler-framing-primary-r1'
    if r.get('prompt_profile') == CONCISE_PROFILE:
        compiler = CONCISE_COMPILER
    if r.get('prompt_profile') == CHECKLIST_PROFILE:
        compiler = CHECKLIST_COMPILER
    if r.get('prompt_profile') == DIRECT_PROFILE:
        compiler = DIRECT_COMPILER
    if r.get('prompt_profile') == DIRECT_PROFILE_V2:
        compiler = DIRECT_COMPILER_V2
    if r.get('prompt_profile') == DIRECT_PROFILE_V3:
        compiler = DIRECT_COMPILER_V3
    if r.get('prompt_profile') == DIRECT_PROFILE_V4:
        compiler = DIRECT_COMPILER_V4
    if r.get('prompt_profile') == DIRECT_PROFILE_V5:
        compiler = DIRECT_COMPILER_V5
    if r.get('prompt_profile') == DIRECT_PROFILE_V6:
        compiler = DIRECT_COMPILER_V6
    if r.get('prompt_profile') == DIRECT_PROFILE_V7:
        compiler = DIRECT_COMPILER_V7
    if r.get('prompt_profile') == DIRECT_PROFILE_V8:
        compiler = DIRECT_COMPILER_V8
    if r.get('framing_repair_revision') == FRAMING_EDIT_REVISION:
        compiler = (FRAMING_EDIT_COMPILER_V6 if r.get('prompt_profile') == DIRECT_PROFILE_V6
                    else FRAMING_EDIT_COMPILER)
    if 'framing_policy_revision' in r:
        from primary_object_framing import REVISION,COMPILER
        if r['framing_policy_revision']!=REVISION:raise ValueError('Unsupported primary framing policy')
        compiler=COMPILER
    if r.get('compiler_revision') != compiler:
        raise ValueError(f"Request was compiled by {r.get('compiler_revision')}; prepare a new request with {compiler}")
    prompt = resolve(r['prompt_path'], root)
    if not prompt.is_file() or sha(prompt) != r['prompt_sha256']:
        raise ValueError('Request prompt changed or missing')
    contract = resolve(r['contract']['path'], root)
    if not contract.is_file() or sha(contract) != r['contract']['sha256']:
        raise ValueError('Scene contract changed after the request was prepared')
    for i in r['model_inputs']:
        p = resolve(i['path'], root)
        if not p.is_file() or sha(p) != i['sha256']:
            raise ValueError(f'Model input changed or missing: {i["path"]}')
    body, text, request_id, d = build_request(contract, root, r.get('product'), check_week=False)
    if (d['job'], d['role']) != (r['job'], r['role']):
        raise ValueError('Request does not match its contract job/role')
    if any(r.get(k) != v for k, v in body.items()) or r.get('request_id') != request_id or prompt.read_text() != text:
        raise ValueError('Request record differs from the one its contract compiles to (edited after prepare)')
    return r, d


def verify_request(request_path,root=ROOT):
    from request_verification_memo import boundary_verified_request
    return boundary_verified_request(request_path,root,__file__,lambda:_strict_verify_request(request_path,root))


def preflight(request_path, root=ROOT):
    """Freshness and exclusive usage immediately before an external generation call."""
    from inspiration_selection import preparation_lock
    from drive_reference_review import validate as validate_drive
    from generation_framing import validate as validate_framing
    with preparation_lock(root):
        r, d = verify_request(request_path, root)
        from studio_set import required as studio_set_required
        studio = studio_set_required(d)
        binding = Path(request_path).resolve().parent / 'binding.json'
        bound = False
        if binding.exists():
            # Bound history only when the chain verifies for this exact request; a binding
            # file alone never proves an authenticated prior execution.
            try:
                chain = verify_chain(binding, root)
            except (ValueError, KeyError, TypeError, AttributeError) as error:
                if studio:  # AGENTS r109: reconcile, never fall through to a new call.
                    raise ValueError(f'Invalid binding for {r["request_id"]}: {error}; reconcile before any generation') from error
            else:
                bound = chain.get('request_id') == r['request_id'] and chain.get('request_sha256') == sha(request_path)
                if studio and not bound:
                    raise ValueError(f'Binding does not belong to {r["request_id"]}; reconcile before any generation')
        if not bound:
            from input_sheets import require_count
            require_count(r['model_inputs'])  # verified bound history keeps no count gate
            from first_try_generation import require_new as require_first_try
            require_first_try(d, root, request_id=r['request_id'])
            # AGENTS r110: every role and category, before any other readiness check; held,
            # excess and exception jobs never reach a new call. Verified bound history replays.
            from production_scope import require_new_production
            require_new_production(root, r['job'], purpose='image generation')
            from source_identity_completion import require_fresh as require_source_identity
            require_source_identity(d, root)
            from source_brief_props import require_current as require_source_brief
            require_source_brief(d, root)
        from photo_set import require_next_run_contract
        require_next_run_contract(d, root, d.get('drive_reference_review', {}).get('run_id'))
        validate_new_direct_profile(d,require_primary=not bound)
        if studio and not bound:
            # AGENTS r109: an unmarked unbound perfume studio request is stale; reconcile, never auto-replace.
            from studio_set import require_unbound
            require_unbound(d, root, resolve(r['contract']['path'], root))
        contract = resolve(r['contract']['path'], root)
        if not bound:
            from variant_group import check_siblings
            check_siblings(d, root, contract)
            from row_product_group import check_siblings as check_row_siblings, require_current as require_row_group
            check_row_siblings(d, root, contract)
            require_row_group(d, root)  # AGENTS r136: all current queued and reviewed members, never a lead only
        from packaging_arrangement import requested as arrangement_requested
        if arrangement_requested(d):
            # Opt-in only: re-pin the sourced pair proof and closed-box review before any call.
            from fourth_closed_box_qa import validate_preparation
            config_path = Path(root) / 'config/workflow.json'
            config = json.loads(config_path.read_text()) if config_path.is_file() else {}
            validate_preparation(root, contract, d, config.get('fourth_closed_box_policy') or {})
        validate_framing(d, contract, root, require=True)
        validate_drive(d, contract, preparing=True,
                       run_id=d.get('drive_reference_review', {}).get('run_id'),
                       root=root, replay_path=request_path)
    return {'request_id': r['request_id'], 'status': 'ready', 'model_inputs': r['model_inputs']}


def bind(request_path, master_path, tool, attestation, root=ROOT):
    request_path = Path(request_path).resolve()
    r, _ = verify_request(request_path, root)
    if not tool or not attestation or len(attestation.strip()) < 20:
        raise ValueError('Name the tool and attest what was sent to it')
    master_path = Path(master_path).resolve()
    with Image.open(master_path) as im:
        size = list(im.size)
    if abs(size[0] / size[1] - 4 / 3) > 0.02:
        raise ValueError(f'Master is {size[0]}x{size[1]}, not a 4:3 landscape master')
    out = request_path.parent / 'binding.json'
    from fresh_row_visuals import binding_lock, require_fresh
    with binding_lock(root):
        if out.exists():
            raise ValueError('Request already bound; prepare a new request for another attempt')
        require_fresh(root, r['job'], sha(master_path))
        binding = {
            'schema': BINDING_SCHEMA, 'request_id': r['request_id'],
            'request': {'path': rel(request_path, root), 'sha256': sha(request_path)},
            'master': {'path': rel(master_path, root), 'sha256': sha(master_path), 'native_size': size},
            'tool': tool, 'attestation': {'kind': 'operator_attested_tool_input', 'statement': attestation.strip()},
            'proof_level': 'attested_not_cryptographic', 'bound_at': datetime.now(timezone.utc).isoformat(),
        }
        if 'print_orientation_revision' in r:  # AGENTS r140: the marker first, so a bound marked master always has one
            import identity_gate
            identity_gate.mark_master(root, binding)
        out.write_text(json.dumps(binding, ensure_ascii=False, indent=2) + '\n')
    return out


def verify_chain(binding_path, root=ROOT, master_path=None, expected_master_sha256=None):
    """master -> binding -> request -> contract -> inputs. Raises ValueError on any break."""
    binding_path = resolve(binding_path, root)
    if not binding_path.is_file():
        raise ValueError(f'Generation binding missing: {binding_path}')
    b = json.loads(binding_path.read_text())
    if b.get('schema') != BINDING_SCHEMA or b.get('proof_level') != 'attested_not_cryptographic':
        raise ValueError('Not an image request binding')
    request = resolve(b['request']['path'], root)
    if not request.is_file() or sha(request) != b['request']['sha256']:
        raise ValueError('Request record changed after binding')
    r, d = verify_request(request, root)
    if r['request_id'] != b['request_id']:
        raise ValueError('Binding names a different request')
    master = Path(master_path).resolve() if master_path else resolve(b['master']['path'], root)
    actual = sha(master) if master.is_file() else None
    if actual != b['master']['sha256'] or (expected_master_sha256 and expected_master_sha256 != actual):
        raise ValueError('Master bytes differ from the bound generation result')
    result = {'request_id': r['request_id'], 'job': r['job'], 'role': r['role'], 'master_sha256': actual,
            'master_path': rel(master, root), 'binding_path': rel(binding_path, root), 'binding_sha256': sha(binding_path),
            'request_sha256': b['request']['sha256'], 'contract_path': r['contract']['path'],
            'contract_sha256': r['contract']['sha256'], 'contract_revision': r['contract']['revision'],
            'feedback_revision': r['feedback_revision'], 'native_size': b['master']['native_size'],
            'proof_level': b['proof_level'], 'contract': d}
    if 'edit_source' in r:
        result['edit_source'] = r['edit_source']
    return result


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest='command', required=True)
    a = sub.add_parser('prepare'); a.add_argument('contract'); a.add_argument('--product-name'); a.add_argument('--reference-run', required=True)
    b = sub.add_parser('bind'); b.add_argument('request'); b.add_argument('master')
    b.add_argument('--tool', required=True); b.add_argument('--attestation', required=True)
    v = sub.add_parser('verify'); v.add_argument('binding'); v.add_argument('--master')
    f = sub.add_parser('preflight'); f.add_argument('request')
    i = sub.add_parser('request-id'); i.add_argument('contract'); i.add_argument('--product-name')
    args = p.parse_args()
    if args.command == 'prepare':
        path = prepare(args.contract, product_name=args.product_name, reference_run=args.reference_run)
        print(f'Prepared {path}\nRun preflight immediately before generation. Send prompt.txt and every model_input in index order, including the final guide; then run bind.')
    elif args.command == 'bind':
        print(f'Bound {bind(args.request, args.master, args.tool, args.attestation)} (attested, not cryptographic proof)')
    elif args.command == 'preflight':
        print(json.dumps(preflight(args.request), ensure_ascii=False, indent=2))
    elif args.command == 'request-id':
        # Read-only. Preparation may compile an automatic derived contract instead of this source; never print an id
        # that prepare would not produce. The request prepare writes, and its contract pin, are authoritative.
        from input_sheets import auto_preview, preview
        overlay = preview(args.contract, ROOT)
        if overlay is not None:  # automatic-input-copies-r3: the exact id prepare will produce, staging nothing
            source = json.loads(Path(args.contract).read_text())
            if 'additional_generation_authorization' in source:
                from first_try_generation import require_new as require_first_try
                require_first_try(source, ROOT)  # a consumed or foreign authority is refused here too
            print(build_request(args.contract, product_name=args.product_name, overlay=overlay)[2] if 'bytes' in overlay
                  else build_request(overlay['path'], product_name=args.product_name)[2])
            return
        derived = auto_preview(args.contract, ROOT)
        if derived is not None:
            raise SystemExit(f'prepare compiles the automatic derived contract {rel(derived, ROOT)}, not this source; '
                             'its request id is the one prepare prints (request-id on that derived contract once it exists)')
        print(build_request(args.contract, product_name=args.product_name)[2])
    else:
        chain = verify_chain(args.binding, master_path=args.master)
        chain.pop('contract')
        print(json.dumps(chain, ensure_ascii=False, indent=2))


if __name__ == '__main__':
    main()

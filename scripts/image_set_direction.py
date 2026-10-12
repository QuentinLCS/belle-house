"""Validate the declared creative variety before rendering a new perfume set.
These declarations do not replace visual inspection of generated results.
"""
import json
import hashlib
import re
from datetime import date, datetime, timezone
from pathlib import Path
from photo_set import contract_roles, SOURCE_ROLES, LEGACY_SOURCE_ROLES

ROOT = Path(__file__).resolve().parents[1]
SCENE_CONTRACT_R3 = 'scene-contract-r3'

def validate_set_variety(shots):
    """Reject declared near-duplicate compositions; visual comparison remains required."""
    if set(shots) != {'hero', 'studio', 'extra'}:
        raise ValueError('Compare all three photo masters, including retained images')
    axes = ('setting', 'pose', 'viewpoint', 'framing')
    for role, shot in shots.items():
        if any(not isinstance(shot.get(k), str) or not shot[k].strip() for k in axes):
            raise ValueError(f'{role}: describe setting, pose, viewpoint and framing')
    from itertools import combinations
    for left, right in combinations(shots, 2):
        differences = [k for k in axes if shots[left][k].strip().lower() != shots[right][k].strip().lower()]
        if len(differences) < 2:
            raise ValueError(f'{left}/{right}: need two substantial composition differences; palette or lighting alone does not count')
    return shots

def validate_scene_contract(path, root=None, check_week=True):
    """Bind new/changed scenes to real inputs; declarations still need visual QA.

    scene-contract-r3 is validated by validate_scene_contract_r3. Older revisions keep
    their original checks so historical contracts stay verifiable.
    """
    path = Path(path).resolve()
    d = json.loads(path.read_text())
    if d.get('revision') in {SCENE_CONTRACT_R3, 'scene-contract-r4', 'scene-contract-r5'}:
        return validate_scene_contract_r3(path, root=root, check_week=check_week)
    if d.get('revision') == 'scene-contract-r2' or 'set_variety' in d:
        validate_set_variety(d.get('set_variety', {}))
    def complete(value):
        return bool(value) and not any(word in str(value).upper() for word in ('REQUIRED', 'TODO', 'TBD'))
    for field in ('palette', 'scene', 'lighting', 'materials', 'crop_plan', 'recent_set_comparison'):
        if not complete(d.get(field)):
            raise ValueError(f'Incomplete scene contract: {field}')
    light = d['lighting']
    for field in ('key_direction', 'hardness', 'fill', 'colour', 'atmosphere', 'reflection', 'sources'):
        if not complete(light.get(field)):
            raise ValueError(f'Incomplete lighting: {field}')
    if light.get('airborne_beams') and light['atmosphere'].lower() in ('none', 'clear air'):
        raise ValueError('Airborne beams require scattering')
    for source in light['sources']:
        if any(not complete(source.get(k)) for k in ('position', 'visibility', 'colour', 'dominance')):
            raise ValueError('Describe each light source')
    for group in ('product_inputs', 'research_references', 'prompt', 'crop_guide'):
        records = d.get(group, [])
        if not records:
            raise ValueError(f'Missing {group}')
        for r in records:
            p = (path.parent / r['path']).resolve()
            if not p.is_file() or hashlib.sha256(p.read_bytes()).hexdigest() != r.get('sha256'):
                raise ValueError(f'Stale or missing {group}: {p}')
            if group == 'research_references' and (not r.get('lesson') or r.get('review_status') != 'visually_reviewed'):
                raise ValueError('Research must be inspected and have a scene-specific lesson')
    return d

def validate(path):
    d=json.loads(Path(path).read_text())
    if not d.get('palette') or not d.get('context_family') or not d.get('context_rationale'):
        raise ValueError('Set needs a shared palette and justified context family')
    scenes=d.get('scenes',[])
    roles = SOURCE_ROLES if d.get('revision') == 'image-direction-r3' else LEGACY_SOURCE_ROLES
    if len(scenes)!=len(roles) or {s[0] for s in scenes}!=set(roles):
        raise ValueError('Declare every required photo role')
    if len({s[2] for s in scenes})!=len(roles):
        raise ValueError('Photo roles must declare distinct poses/viewpoints')
    if sum('upright' in s[2].lower() for s in scenes)>1:
        raise ValueError('Only one standing-upright composition per set')
    if not d.get('reference_inventory') or not d.get('user_examples'):
        raise ValueError('Bind current reference research')
    if d.get("lighting_plan"):
        validate_lighting(d["lighting_plan"], roles)
    if d.get("revision") in {"image-direction-r2", "image-direction-r3"} and not d.get("lighting_plan"):
        raise ValueError("New image-direction-r2 briefs require a lighting plan")
    return d


def validate_lighting(plan, roles=LEGACY_SOURCE_ROLES):
    """Check declarations, never substitute for actual visual QA."""
    if set(plan.get('shots', {})) != set(roles):
        raise ValueError('Lighting plan must cover hero, studio and extra')
    fields = ('setup', 'key_direction', 'hardness', 'fill', 'colour', 'atmosphere', 'reflection', 'realism_checks')
    for role, shot in plan['shots'].items():
        if any(not shot.get(field) for field in fields):
            raise ValueError(f'{role}: incomplete lighting and realism plan')
        if shot.get('airborne_beams') and shot['atmosphere'] in ('none', 'clear air'):
            raise ValueError(f'{role}: airborne beams require a scattering medium')
    if len({shot['setup'] for shot in plan['shots'].values()}) == 1 and not plan.get('repetition_reason'):
        raise ValueError('Repeated lighting needs an intentional reason')
    if not plan.get('recent_set_comparison'):
        raise ValueError('Compare lighting with recent sets')
    return plan



# --- scene-contract-r3: typed composition, physical light intent, week comparison ----------
# Typed axes make repetition visible across a week. They describe declared intent; the
# observed-QA gate (scripts/image_qa.py) records what the actual master shows.
VOCABULARY = {
    'support': {'standing_on_surface', 'lying_on_surface', 'propped_or_inclined', 'cradled_in_material',
                'suspended', 'held_by_hand', 'partially_immersed', 'submerged', 'embedded_in_material'},
    'pose': {'upright', 'inclined', 'lying_label_up', 'lying_on_side', 'rotated_in_plane'},
    'viewpoint': {'eye_level', 'low_angle', 'high_oblique', 'overhead', 'close_frontal'},
    'subject_scale': {'small_environmental', 'medium', 'close_detail'},
    'light_setup': {'broad_soft', 'window_daylight', 'open_shade_overcast', 'hard_directional_sun', 'hard_raking',
                    'projected_pattern', 'overhead_pool', 'backlight_rim', 'low_key_selective', 'practical_mixed',
                    'coloured_source', 'water_caustic', 'silhouette', 'high_key'},
}
COMPOSITION_AXES = ('setting_family', 'support', 'pose', 'viewpoint', 'subject_scale')
RECIPE_AXES = ('support', 'pose', 'viewpoint')
REPETITION_BASES = {'user_request', 'brand_campaign_evidence', 'product_geometry_constraint', 'intentional_series',
                    # Studio roles only: a coarse typed collision whose actual set construction, materials,
                    # interaction, depth or shadow design differ (feedback r46). The reason must cite them.
                    'studio_construction_variation',
                    # Any role: the typed axes collide, but the actual photographs differ in concrete,
                    # named physical respects. Requires `changes` (see EXECUTION_ASPECTS); the reviewer's
                    # observed week comparison still judges the result.
                    'distinct_photographic_execution'}
# What a distinct_photographic_execution reason may cite. Palette is deliberately absent.
EXECUTION_ASPECTS = {'construction_or_context', 'physical_interaction', 'depth_and_scale', 'light_and_shadow',
                     'optics_and_material'}
MIN_EXECUTION_CHANGES = 2
# Words that only restate colour; a repetition reason built from them is a palette synonym.
PALETTE_WORDS = {'palette', 'colour', 'color', 'colours', 'colors', 'tone', 'tones', 'hue', 'hues', 'warm', 'cool',
                 'pink', 'blue', 'green', 'red', 'gold', 'golden', 'silver', 'ivory', 'cream', 'lilac', 'lavender',
                 'purple', 'violet', 'plum', 'amber', 'orange', 'yellow', 'peach', 'rose', 'blush', 'navy', 'teal',
                 'aqua', 'cyan', 'black', 'white', 'grey', 'gray', 'brown', 'taupe', 'beige', 'pastel', 'different',
                 'differs', 'new', 'another', 'other', 'and', 'with', 'the', 'a', 'an', 'of', 'in', 'is', 'but',
                 'instead', 'not', 'same', 'shade', 'shades', 'darker', 'lighter', 'mood', 'vibe'}
# A setting_family names one physical situation or one studio set construction. A bare class
# word ("studio", "flat-lay") would make every studio photograph collide in the week check,
# and shared studio classification is not repetition (feedback r46).
GENERIC_SETTING_WORDS = {'studio', 'set', 'tabletop', 'table', 'seamless', 'backdrop', 'flat', 'lay', 'flatlay', 'still',
                         'life', 'product', 'packshot', 'shot', 'scene', 'plain', 'simple', 'basic', 'generic',
                         'constructed', 'controlled', 'photo', 'location', 'outdoor', 'indoor', 'interior'}
SETTING_KINDS = {'studio', 'location'}
STUDIO_ROLES = {'studio', 'extra', 'studio_alt', 'studio_fifth'}
ASSET_CONTRACT_ROLE = {'hero': 'hero', 'studio': 'studio', 'detail': 'studio', 'extra': 'extra',
                       'scent-photo': 'extra', 'context': 'hero', 'studio_alt': 'studio_alt', 'studio_fifth': 'studio_fifth'}


def _text(value, minimum=1):
    return (isinstance(value, str) and len(value.strip()) >= minimum
            and not any(word in value.upper() for word in ('REQUIRED', 'TODO', 'TBD')))


def iso_week(day):
    y, w, _ = date.fromisoformat(str(day)[:10]).isocalendar()
    return f'{y}-W{w:02d}'


def _composition(value, where):
    if not isinstance(value, dict):
        raise ValueError(f'{where}: typed composition required')
    if not re.fullmatch(r'[a-z0-9]+(?:[-_][a-z0-9]+)*', str(value.get('setting_family', ''))):
        raise ValueError(f'{where}: setting_family must be a short kebab/snake slug (one physical situation)')
    if set(re.split(r'[-_]', value['setting_family'])) <= GENERIC_SETTING_WORDS:
        raise ValueError(f'{where}: setting_family names a class, not this set; describe the construction '
                         '(e.g. folded-card-cutout, travertine-step-plinth)')
    for axis in COMPOSITION_AXES[1:]:
        if value.get(axis) not in VOCABULARY[axis]:
            raise ValueError(f'{where}: {axis} must be one of {sorted(VOCABULARY[axis])}')
    return value


def _execution_changes(r):
    """A typed collision is excused only by concrete, named physical differences, never palette."""
    changes = r.get('changes')
    if not isinstance(changes, dict) or not set(changes) <= EXECUTION_ASPECTS:
        raise ValueError(f'distinct_photographic_execution needs changes keyed by {sorted(EXECUTION_ASPECTS)}')
    concrete = {k: v for k, v in changes.items() if _text(v, 20) and not _palette_only(v)}
    if len(concrete) < MIN_EXECUTION_CHANGES:
        raise ValueError(f'distinct_photographic_execution: describe at least {MIN_EXECUTION_CHANGES} concrete '
                         'non-palette changes (construction/context, interaction, depth, light/shadow, optics)')
    texts = [' '.join(v.lower().split()) for v in concrete.values()]
    if len(set(texts)) != len(texts):
        raise ValueError('distinct_photographic_execution: each change must say something different')


def _palette_only(reason):
    words = re.findall(r'[a-z]+', reason.lower())
    return not [w for w in words if w not in PALETTE_WORDS]


def _lesson_key(record):
    return (record.get('sha256'), ' '.join(str(record.get('lesson', '')).lower().split()))


def load_ledger(root=None):
    root = Path(root or ROOT)
    policy = json.loads((root / 'config/workflow.json').read_text()).get('image_set_direction_policy', {}) \
        if (root / 'config/workflow.json').is_file() else {}
    path = root / policy.get('context_ledger', 'data/state/image-context-history.json')
    data = json.loads(path.read_text()) if path.is_file() else {'entries': []}
    return path, data, policy


def week_entries(ledger, week, exclude_job=None, at=None):
    """Typed master entries of an ISO week that were current at `at` (default: now)."""
    out = []
    for e in ledger.get('entries', []):
        if not e.get('master_sha256') or e.get('iso_week') != week or e.get('job') == exclude_job:
            continue
        if at is not None:
            if e.get('recorded_at', '') > at or (e.get('superseded_at') and e['superseded_at'] <= at):
                continue
        elif e.get('status') != 'current':
            continue
        out.append(e)
    return out


def validate_week_comparison(d, root=None, contract_path=None, additive_verified=False):
    """The contract must compare against every current typed master of its ISO week.

    Missing or stale entries fail. A repeated physical recipe or setting needs a typed,
    non-palette reason. Hashes prove which images were compared, never that they differ well.
    """
    _, ledger, _ = load_ledger(root)
    week = iso_week(d['posting_date'])
    wc = d.get('week_comparison') or {}
    if wc.get('iso_week') != week:
        raise ValueError(f'week_comparison.iso_week must be {week}')
    current = {e['master_sha256']: e for e in week_entries(ledger, week, exclude_job=d['job'])}
    compared = {c.get('master_sha256') for c in wc.get('compared', []) if isinstance(c, dict)}
    unknown = compared - set(current)
    if unknown:
        raise ValueError('Stale week comparison: not a current master of this week: ' + ', '.join(sorted(x[:12] for x in unknown if x)))
    missing = set(current) - compared
    if missing:
        raise ValueError('Week comparison is missing current masters: ' + ', '.join(
            f"{current[m]['job']}/{current[m]['role']}" for m in sorted(missing)))
    for e in current.values():
        if not isinstance(e.get('composition'), dict) or not e.get('light_setup'):
            raise ValueError(f"Ledger entry {e['job']}/{e['role']} lacks a typed composition; classify it before comparing")
    reasons = {}
    for r in wc.get('repetition_reasons', []):
        if not isinstance(r, dict) or r.get('basis') not in REPETITION_BASES or not _text(r.get('reason'), 40):
            raise ValueError(f'Repetition reasons need a basis in {sorted(REPETITION_BASES)} and a specific reason')
        if _palette_only(r['reason']):
            raise ValueError('A palette or colour change is not a reason to repeat a physical recipe')
        if r['basis'] == 'studio_construction_variation' and d['role'] not in STUDIO_ROLES:
            raise ValueError('studio_construction_variation applies to the studio and extra photographs only')
        if r['basis'] == 'distinct_photographic_execution':
            _execution_changes(r)
        reasons[r.get('target')] = r
    own = d['composition']
    own_recipe = tuple(own[a] for a in RECIPE_AXES) + (d['lighting']['light_setup'],)
    for sha256, e in current.items():
        theirs = tuple(e['composition'].get(a) for a in RECIPE_AXES) + (e['light_setup'],)
        if (theirs == own_recipe or e['composition'].get('setting_family') == own['setting_family']) and sha256 not in reasons:
            raise ValueError(f"Repeats {e['job']}/{e['role']} (recipe or setting); add a typed repetition reason for it")
    # Set-level rhythm: the same role -> support/pose/viewpoint sequence as another set.
    mine = {r: tuple(v[a] for a in RECIPE_AXES) for r, v in d['set_variety'].items()}
    by_job = {}
    for e in current.values():
        by_job.setdefault(e['job'], {})[e['role']] = tuple(e['composition'].get(a) for a in RECIPE_AXES)
    for job, roles in by_job.items():
        shared = set(roles) & set(mine)
        repeated = (set(roles) == set(mine) and roles == mine)
        if d.get('revision') == 'scene-contract-r4' and set(LEGACY_SOURCE_ROLES) <= shared:
            repeated = all(roles[r] == mine[r] for r in shared)
        if additive_verified and d['role'] not in shared:
            repeated = False  # Adding one photo does not redesign the frozen historical rhythm.
        if repeated and f'set:{job}' not in reasons:
            raise ValueError(f'Repeats the role-by-role pose sequence of {job}; vary which role is upright/overhead/supported')
    # A research lesson copied verbatim from another set this week is boilerplate, not research.
    own_lessons = {_lesson_key(r) for r in d['research_references']}
    for e in current.values():
        other = (Path(root or ROOT) / e['contract_path']) if e.get('contract_path') else None
        if other and other.is_file() and hashlib.sha256(other.read_bytes()).hexdigest() == e.get('contract_sha256'):
            if contract_path and other.resolve() == Path(contract_path).resolve():
                continue
            theirs = {_lesson_key(r) for r in json.loads(other.read_text()).get('research_references', [])}
            if own_lessons & theirs:
                raise ValueError(f"Research lesson copied verbatim from {e['job']}/{e['role']}; state what this reference teaches this scene")
    return {'iso_week': week, 'compared': sorted(compared)}


def validate_scene_contract_r3(path, root=None, check_week=True):
    """Pre-generation contract for new product photographs.

    Validates structure, typed axes, bound evidence and (when check_week) the week
    comparison. It cannot judge beauty or realism: the reviewer's observed QA does.
    """
    path = Path(path).resolve()
    d = json.loads(path.read_text())
    if d.get('revision') not in {SCENE_CONTRACT_R3, 'scene-contract-r4', 'scene-contract-r5'}:
        raise ValueError('Expected scene-contract-r3 or scene-contract-r4')
    from handbag_photo import validate_contract as validate_handbag_contract
    validate_handbag_contract(d, path, root or ROOT)
    from jewelry_photo import validate_contract as validate_jewelry_contract
    validate_jewelry_contract(d, path, root or ROOT)
    roles = contract_roles(d['revision'])
    if d['revision'] == 'scene-contract-r5':
        from product_types import product_type
        from photo_set import validate_all_items_contract
        if not validate_all_items_contract(d) and (product_type(d) != 'perfume' or d.get('posting_date', '') < '2026-10-05'):
            raise ValueError('Fifth photographs apply only to perfumes from 2026-10-05')
        if d['role'] == 'studio_fifth' and d.get('packaging_visible') is not False:
            raise ValueError('studio_fifth requires packaging_visible=false')
    if d.get('role') not in roles:
        raise ValueError('role must be one of ' + ', '.join(roles))
    for field in ('job', 'product', 'feedback_revision', 'generation_contract_revision', 'posting_date'):
        if not _text(d.get(field)):
            raise ValueError(f'Missing {field}')
    iso_week(d['posting_date'])
    if not isinstance(d.get('palette'), list) or not d['palette']:
        raise ValueError('Bind a shared palette')
    scene = d.get('scene') or {}
    kind = scene.get('setting_kind')
    if kind is not None and kind not in SETTING_KINDS:
        raise ValueError(f'scene.setting_kind must be one of {sorted(SETTING_KINDS)}')
    if d['role'] in STUDIO_ROLES and kind == 'location':
        raise ValueError(f"{d['role']}: photos 2 and 3 are studio photographs by design (feedback r46); "
                         'vary the studio set, not the setting kind')
    if not _text(scene.get('situation'), 30) or not _text(scene.get('action'), 15) or not scene.get('anchors'):
        raise ValueError('scene needs a concrete physical situation or studio set, the bottle action/support and its anchors/set elements')
    _composition(d.get('composition'), 'composition')
    shots = d.get('set_variety')
    if not isinstance(shots, dict) or set(shots) != set(roles):
        raise ValueError('set_variety must type every required role: ' + ', '.join(roles))
    for role, shot in shots.items():
        _composition(shot, f'set_variety.{role}')
    if shots[d['role']] != d['composition']:
        raise ValueError('composition must equal this role in set_variety')
    additive = 'photo_set_expansion' in d
    retained = set()
    if 'creative_replacement' in d:
        if additive:
            raise ValueError('Use photo_set_expansion or creative_replacement, not both')
        from creative_replacement import validate as validate_replacement
        # Preparation (check_week) needs the exact report; replay after cleanup relies on the contract pin.
        retained = validate_replacement(d, path, require_report=check_week, root=root or ROOT)['retained_roles']
    if additive:
        from photo_set_expansion import validate as validate_expansion
        validate_expansion(d, path, root or ROOT)
    from itertools import combinations
    for left, right in combinations(shots, 2):
        if additive and d['role'] not in (left, right):
            continue  # Historical observations remain truthful; only the new composition changes.
        if left in retained and right in retained:
            continue  # Retained KEEP photographs are not redesigned; planned roles still need two differences.
        if sum(shots[left][a] != shots[right][a] for a in COMPOSITION_AXES) < 2:
            raise ValueError(f'{left}/{right}: need two typed composition differences; light or palette alone does not count')
    _, _, policy = load_ledger(root)
    upright_limit = policy.get('max_standing_upright_photos', 1)
    upright = sum(s['pose'] == 'upright' for r, s in shots.items() if r not in retained)
    if upright > upright_limit and (not additive or shots[d['role']]['pose'] == 'upright'):
        raise ValueError('Too many upright photographs in this set')
    light = d.get('lighting') or {}
    if light.get('light_setup') not in VOCABULARY['light_setup']:
        raise ValueError(f"lighting.light_setup must be one of {sorted(VOCABULARY['light_setup'])}")
    consequences = light.get('visible_consequences')
    if not _text(light.get('dominant_effect'), 20):
        raise ValueError('lighting.dominant_effect: describe the one effect that shapes this photograph')
    if not isinstance(consequences, list) or not 2 <= len(consequences) <= 4 or not all(_text(c, 15) for c in consequences):
        raise ValueError('lighting.visible_consequences: 2-4 concrete things a viewer will see (shadow, rim, reflection, falloff)')
    if not _text(light.get('fill_limit'), 10):
        raise ValueError('lighting.fill_limit: say how much fill is allowed so the effect is not washed out')
    if not _text(light.get('atmosphere')) or not light.get('sources'):
        raise ValueError('Describe atmosphere and light sources')
    if light.get('airborne_beams') and light['atmosphere'].lower() in ('none', 'clear air'):
        raise ValueError('Airborne beams require scattering')
    for source in light['sources']:
        if any(not _text(source.get(k)) for k in ('position', 'visibility', 'colour', 'dominance')):
            raise ValueError('Describe each light source')
    space = d.get('space') or {}
    if not all(_text(space.get(k), 10) for k in ('foreground', 'midground', 'background', 'irregularity', 'focus_falloff')) \
            or not space.get('scale_anchors'):
        raise ValueError('space: foreground/midground/background, real-scale anchors, natural irregularity and focus falloff')
    materials = d.get('materials') or {}
    if materials.get('packshot_lighting_excluded') is not True:
        raise ValueError('materials.packshot_lighting_excluded must be true: the product reference supplies identity, not lighting')
    if not _text(materials.get('opaque_regions')) or not _text(materials.get('transmitting_regions')):
        raise ValueError('materials: name opaque and transmitting regions ("none" when the bottle is opaque)')
    if materials['transmitting_regions'].strip().lower() != 'none' and not _text(materials.get('through_glass'), 15):
        raise ValueError('materials.through_glass: what of this scene shows through the clear regions')
    if not d.get('crop_plan'):
        raise ValueError('Incomplete scene contract: crop_plan')
    for group in ('product_inputs', 'research_references', 'crop_guide'):
        records = d.get(group, [])
        if not records:
            raise ValueError(f'Missing {group}')
        for r in records:
            p = (path.parent / r['path']).resolve()
            if not p.is_file() or hashlib.sha256(p.read_bytes()).hexdigest() != r.get('sha256'):
                raise ValueError(f'Stale or missing {group}: {p}')
            if group == 'product_inputs' and r.get('use') != 'identity_material_only':
                raise ValueError('Product inputs are identity/material references only (use: identity_material_only)')
            if group == 'research_references':
                if not _text(r.get('lesson'), 25) or r.get('review_status') != 'visually_reviewed':
                    raise ValueError('Research must be inspected and have a scene-specific lesson')
                direct=d.get('prompt_profile') in ('framing-direct-reference-r1','framing-direct-reference-r2','framing-direct-reference-r3','framing-direct-reference-r4-necklace-loop','framing-direct-reference-r5-role-palette','framing-direct-reference-r6-target-footprint','framing-direct-reference-r7-authentic-layout','framing-direct-reference-r8-authentic-complete-group')
                selected=r.get('drive_file_id') in d.get('drive_reference_review',{}).get('selected_file_ids',[])
                if direct and selected:
                    if r.get('model_input') is not True or r.get('use') != 'creative_style_only' or r.get('identity_authority') is not False:
                        raise ValueError('Selected creative original must be an explicit nonidentity style input')
                elif r.get('model_input'):
                    raise ValueError('Research references are not model inputs outside selected direct creative originals')
    lessons = [_lesson_key(r)[1] for r in d['research_references']]
    if len(set(lessons)) != len(lessons):
        raise ValueError('Each research reference needs its own lesson')
    if not any(r.get('model_input') for r in d['product_inputs']):
        raise ValueError('At least one original product reference must be a model input')
    if check_week:
        validate_week_comparison(d, root=root, contract_path=path, additive_verified=additive)
    return d


def ledger_record(binding_path, root=None, at=None, basis=''):
    """Orchestrator only: record a reviewed, nominated master in the shared context ledger.

    Call it for the master that QA accepted and the set nominates, never for a failed or
    abandoned attempt: it supersedes the previous current entry for the same job/role.
    Reads the request binding, so the entry is tied to an actual master hash, and writes
    through scripts/state_patch.py (lock, stale-write check, backup and journal).
    """
    import image_request
    import state_patch
    root = Path(root or ROOT)
    if not str(basis).strip():
        raise ValueError('Record a basis: which QA-accepted nomination this master is')
    chain = image_request.verify_chain(binding_path, root=root)
    c = chain['contract']
    path, _, _ = load_ledger(root)
    at = at or datetime.now(timezone.utc).isoformat()
    before = path.read_bytes() if path.is_file() else b'{}'
    data = json.loads(before) if path.is_file() else {}
    entries = [dict(e) for e in data.get('entries', [])]
    if any(e.get('master_sha256') == chain['master_sha256'] and e.get('status') == 'current' for e in entries):
        raise ValueError('Master already recorded')
    for e in entries:
        if e.get('job') == c['job'] and e.get('role') == c['role'] and e.get('status') == 'current':
            e.update(status='superseded', superseded_at=at)
    entry = {'job': c['job'], 'role': c['role'], 'posting_date': c['posting_date'],
             'iso_week': iso_week(c['posting_date']), 'master_sha256': chain['master_sha256'],
             'master_path': chain['master_path'], 'contract_path': chain['contract_path'],
             'contract_sha256': chain['contract_sha256'], 'binding_path': chain['binding_path'],
             'composition': c['composition'], 'light_setup': c['lighting']['light_setup'],
             'context_family': c['composition']['setting_family'],
             'setting_kind': image_request.setting_kind(c), 'status': 'current',
             'recorded_at': at, 'source': c['revision']}
    entries.append(entry)
    state_patch.apply(path, 'orchestrator', {'set': {'revision': data.get('revision', 'image-context-ledger-r2'), 'entries': entries}},
                      root=root, expect_sha256=hashlib.sha256(before).hexdigest(), basis=basis)
    return entry

if __name__ == '__main__':
    import argparse
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('path', help='direction spec, scene contract, or (with --ledger-record) a request binding.json')
    parser.add_argument('--scene-contract', action='store_true')
    parser.add_argument('--ledger-record', action='store_true', help='orchestrator only: record a QA-accepted, nominated master in the context ledger')
    parser.add_argument('--basis', default='', help='with --ledger-record: the QA-accepted nomination this master is')
    args = parser.parse_args()
    if args.ledger_record:
        print(json.dumps(ledger_record(args.path, basis=args.basis), ensure_ascii=False, indent=2))
    else:
        (validate_scene_contract if args.scene_contract else validate)(args.path)
        print('Declaration and evidence validation passed; visual QA is still required.')

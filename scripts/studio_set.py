"""Perfume studio set fidelity (AGENTS r109).

A perfume studio photograph is a deliberately constructed set. New perfume studio
roles keep the selected original Drive image's whole set (composition, backdrop,
surfaces, layers, props, light) and turn its ingredient props into sourced notes of
the current perfume; the set palette colors only backdrop, surfaces and light.
Absent the marker, historical prompts, request bodies and ids stay byte-identical.
Opt-in studio-set-variety-r2 (AGENTS r116) gives sourced ingredients to one or two studio
roles per set; the other studios keep the original's creative props without scent decor.

  python scripts/studio_set.py <job>   prints the assessment pin and candidate notes
"""
import hashlib
import json
import re
from pathlib import Path

REVISION = 'studio-set-ingredients-r1'
# AGENTS r116: opt-in per-set allocation; creative studios carry no studio_ingredients.
VARIETY = 'studio-set-variety-r2'
KINDS = ('ingredients', 'creative')
ROLES = ('studio', 'detail', 'extra', 'studio_alt', 'studio_fifth')
PROFILES = ('framing-direct-reference-r5-role-palette', 'framing-direct-reference-r6-target-footprint',
            'framing-direct-reference-r7-authentic-layout', 'framing-direct-reference-r8-authentic-complete-group')
FIELDS = ('studio_set_revision', 'studio_ingredients', 'studio_set_kind', 'studio_ingredient_roles', 'studio_ingredient_style')
MAX_NOTES = 4
MAX_WORDS = 8
# r5 states required packaging on its creative line; keep it verbatim.
PACKAGING = (' No box, tray, lid or packaging.', ' Bottle outside beside its authentic fully closed assembled retail box.')
# Marked palette colors the set only, never the bottle, box or ingredient props.
PALETTE = ' for backdrop/surfaces/light; keep product/packaging and natural ingredient colors.'
# r2 creative studios keep the original's props and add no scent-note decor.
CREATIVE = ' Keep its creative props; no scent-note decor.'
# Future opt-in for r2 ingredient studios only: substantial recognizable clusters of the named notes, not one sparse prop.
STYLE = 'studio-ingredient-clusters-r1'
CLUSTERS = ' Ingredient decor: visibly substantial, varied clusters of {}, each recognizable; no other scent objects.'
# The marked creative clause names the studio set, so the separate studio line folds into it.
STUDIO = ('- Studio photograph only; no lifestyle context.', '- Studio only; no lifestyle context.')

SCENE_EXCLUSION_LINES = {'lunar_scenery': '- Studio only; no lunar scenery.'}


def digest(value):
    """Canonical scent_assessment pin, as in legacy_missing_scent_cards.digest."""
    return hashlib.sha256(json.dumps(value, sort_keys=True).encode()).hexdigest()


def _norm(text):
    return ' '.join(str(text or '').casefold().split())


def _variant(text):
    """Normalized product variant; only case, spacing and '50ml'/'50 ml' may differ."""
    return re.sub(r'(\d) ?ml\b', r'\1 ml', _norm(text))


def _plain(value):
    return (isinstance(value, str) and bool(value) and value == value.strip() and not value.startswith('-')
            and not any(ord(c) < 32 or ord(c) == 127 for c in value))


def _job(d):
    job = d.get('job')
    if not _plain(job) or '/' in job or job.startswith('.'):
        raise ValueError('Studio ingredients require a plain job id')
    return job


def required(d):
    from product_types import product_type
    return product_type(d) == 'perfume' and d.get('role') in ROLES


def _allocation(d):
    """r2: one or two of the four r5 contract studio roles, identical across the set, carry ingredients;
    returns this role's kind. Asset role 'detail' is never a contract role here."""
    from primary_object_framing import REVISION as PRIMARY
    from photo_set import ALL_ITEMS_WORKFLOW, FIFTH_SOURCE_ROLES
    studio_roles = tuple(r for r in FIFTH_SOURCE_ROLES if r != 'hero')
    if d.get('framing_policy_revision') != PRIMARY or 'scene_exclusions' in d:
        raise ValueError(VARIETY + ' requires primary-object framing without scene_exclusions')
    if d.get('revision') != 'scene-contract-r5' or d.get('photo_workflow_revision') != ALL_ITEMS_WORKFLOW:
        raise ValueError(VARIETY + ' requires a scene-contract-r5 all-items-five-r1 contract')
    if d.get('role') not in studio_roles:
        raise ValueError(VARIETY + ' applies to the four r5 contract studio roles only')
    roles, kind = d.get('studio_ingredient_roles'), d.get('studio_set_kind')
    if (not isinstance(roles, list) or not 1 <= len(roles) <= 2 or any(r not in studio_roles for r in roles)
            or roles != sorted(set(roles), key=studio_roles.index)):
        raise ValueError('studio_ingredient_roles requires one or two distinct studio roles in canonical order')
    if kind not in KINDS:
        raise ValueError('studio_set_kind must be ingredients or creative')
    if (kind == 'ingredients') != (d['role'] in roles):
        raise ValueError('studio_set_kind must match this role in studio_ingredient_roles')
    if kind == 'creative' and 'studio_ingredients' in d:
        raise ValueError('Creative studio set forbids studio_ingredients')
    return kind


def validate(d):
    """Contract-only shape check; returns prompt names, '' for a marked r2 creative set,
    or None when not opted in (callers test `is None`, never falsiness, for the marker).

    Deterministic from the hash-pinned contract, so verifying a bound request never
    depends on mutable review state."""
    if not any(k in d for k in FIELDS):
        if 'scene_exclusions' in d:
            raise ValueError('scene_exclusions requires active studio set fidelity')
        return None
    if d.get('studio_set_revision') not in (REVISION, VARIETY):
        raise ValueError('Unsupported studio_set_revision')
    if not required(d):
        raise ValueError('Studio set fidelity applies to perfume studio roles only')
    if d.get('prompt_profile') not in PROFILES:
        raise ValueError('Studio set fidelity requires a direct-reference r5-r8 profile')
    if 'studio_ingredient_style' in d and (d['studio_ingredient_style'] != STYLE or d.get('studio_set_kind') != 'ingredients'):
        raise ValueError('studio_ingredient_style requires ' + STYLE + ' on a ' + VARIETY + ' ingredient studio')
    if d['studio_set_revision'] == REVISION and any(k in d for k in FIELDS[2:]):
        raise ValueError('studio_set_kind and studio_ingredient_roles require ' + VARIETY)
    if d['studio_set_revision'] == VARIETY and _allocation(d) == 'creative':
        return ''
    spec = d.get('studio_ingredients')
    if not isinstance(spec, dict) or set(spec) != {'assessment_revision', 'assessment_sha256', 'notes'}:
        raise ValueError('studio_ingredients requires assessment_revision, assessment_sha256 and notes')
    pin = spec['assessment_sha256']
    if (not _plain(spec['assessment_revision']) or not isinstance(pin, str) or len(pin) != 64
            or any(c not in '0123456789abcdef' for c in pin)):
        raise ValueError('studio_ingredients requires the scent assessment revision and sha256')
    notes = spec['notes']
    if (not isinstance(notes, list) or not 1 <= len(notes) <= MAX_NOTES
            or any(not isinstance(n, dict) or set(n) != {'id', 'name'} or not _plain(n['id']) or not _plain(n['name'])
                   for n in notes)):
        raise ValueError('studio_ingredients notes require one to four {id, name} entries')
    if len({n['id'] for n in notes}) != len(notes) or len({_norm(n['name']) for n in notes}) != len(notes):
        raise ValueError('studio_ingredients notes must be distinct')
    names = ', '.join(' '.join(n['name'].split()) for n in notes)
    if len(names.split()) > MAX_WORDS:
        raise ValueError('Studio ingredient names exceed8words')
    return names


def validate_scene_exclusions(d):
    """Opt-in scene exclusions; absent key preserves historical prompts byte-exact."""
    if 'scene_exclusions' not in d:
        return None
    if d.get('studio_set_revision') != REVISION:
        raise ValueError('scene_exclusions requires active studio set fidelity')
    if not required(d):
        raise ValueError('scene_exclusions applies to perfume studio roles only')
    values = d['scene_exclusions']
    if values is None:
        raise ValueError('scene_exclusions must not be None; omit the key to preserve historical behavior')
    if not isinstance(values, list):
        raise ValueError('scene_exclusions must be a list')
    if not values:
        raise ValueError('scene_exclusions must not be empty')
    for v in values:
        if not isinstance(v, str):
            raise ValueError('scene_exclusions elements must be strings')
        if not v or v != v.strip():
            raise ValueError('scene_exclusions elements must be non-empty trimmed strings')
    if len(set(values)) != len(values):
        raise ValueError('scene_exclusions must not contain duplicates')
    unknown = set(values) - set(SCENE_EXCLUSION_LINES)
    if unknown:
        raise ValueError(f'Unknown scene_exclusions: {sorted(unknown)}')
    return values


def apply(lines, d, inputs):
    """Marked prompts: the whole-set creative clause, a set-only palette, no separate studio line."""
    names = validate(d)
    if names is None:
        return
    if d['studio_set_revision'] == VARIETY:
        raise ValueError(VARIETY + ' compiles only through primary-object generation')
    if any(x['use'] == 'composition_outpaint_only' for x in inputs):
        # An r5 outpaint edit line preserves its own arrangement, contradicting the whole-set rebuild.
        raise ValueError('Studio set fidelity rejects composition_outpaint_only inputs')
    creative = ','.join(str(x['index']) for x in inputs if x['use'] == 'creative_style_only')
    if not creative:
        raise ValueError('Studio set fidelity requires the direct creative original')
    index = next((i for i, line in enumerate(lines)
                  if line.startswith('- Creative:') or (line.startswith('- Image ') and ': scene/light only;' in line)
                  or (line.startswith('- Creative ') and 'remove depicted products/branding' in line)), None)
    if index is None:
        raise ValueError('Studio set fidelity requires a canonical creative clause')
    palette = next((i for i, line in enumerate(lines) if line.startswith(('- Palette:', '- Shared set palette:'))), None)
    if palette is None:
        raise ValueError('Studio set fidelity requires a canonical palette clause')
    packaging = next((p for p in PACKAGING if p in lines[index]), '')
    exclusions = validate_scene_exclusions(d)
    if packaging == PACKAGING[1] and exclusions is not None:
        packaging = ' Bottle beside fully closed box.'
    # The authentic bottle, plus its closed box only where the role requires one; no other product.
    item = 'one authentic bottle and closed box' if any('fully closed' in line for line in lines) else 'one authentic bottle'
    lines[index] = ('- Creative ' + creative + ' studio set: keep its composition/backdrop/surfaces/layers/props/light; '
                    'ignore its product size/placement. Replace all products/branding with ' + item
                    + '; ingredients become ' + names + '.' + packaging)
    lines[palette] = '- Palette: ' + ', '.join(d['palette']) + PALETTE
    lines[:] = [line for line in lines if line not in STUDIO]
    if exclusions is not None:
        for exc in exclusions:
            lines.insert(-1, SCENE_EXCLUSION_LINES[exc])


def check_allocation(d, root, contract_path):
    """r2: sibling contracts and every prepared request of this job carry one allocation."""
    if contract_path is None:
        raise ValueError(VARIETY + ' needs its contract path to compare the set allocation')
    from inspiration_selection import _usage_records
    for path in [*sorted(Path(contract_path).resolve().parent.glob('*.json')), *_usage_records(Path(root))]:
        other = json.loads(path.read_text())
        if (isinstance(other, dict) and other.get('job') == d.get('job')
                and other.get('studio_set_revision') == VARIETY
                and other.get('studio_ingredient_roles') != d['studio_ingredient_roles']):
            raise ValueError(f'studio_ingredient_roles differs from {path}; one allocation per product set')


def check_sources(d, root, contract_path=None):
    """Live source evidence; new preparation and unbound preflight only."""
    names = validate(d)
    if names is None:
        return
    if d['studio_set_revision'] == VARIETY:
        check_allocation(d, root, contract_path)
        if d['studio_set_kind'] == 'creative':
            return
    path = Path(root) / 'data/state/reviews' / f'{_job(d)}.json'
    if not path.is_file():
        raise ValueError('Studio ingredients require the job review scent assessment')
    review = json.loads(path.read_text())
    from product_types import product_type
    a = review.get('scent_assessment')
    if product_type(review) != 'perfume' or not isinstance(a, dict):
        raise ValueError('Studio ingredients require a perfume scent assessment')
    spec = d['studio_ingredients']
    if a.get('revision') != spec['assessment_revision'] or digest(a) != spec['assessment_sha256']:
        raise ValueError('Scent assessment changed; prepare a fresh studio request')
    product = a.get('product') if isinstance(a.get('product'), dict) else {}
    name, concentration, size = (_variant(product.get(k)) for k in ('product_name', 'concentration', 'size'))
    # Exact variant: name, concentration (unless the name already ends with it) and size; never a prefix.
    variant = (name if name.endswith(' ' + concentration) else name + ' ' + concentration) + ' ' + size
    if (not (name and concentration and size) or name != _variant(review.get('product_name'))
            or _variant(d.get('product')) != variant):
        raise ValueError('Scent assessment product differs from the contract product')
    selected_id = a.get('selected_source_id')
    selected = next((s for s in a.get('sources', []) if isinstance(s, dict) and s.get('id') == selected_id), {})
    if not selected_id or not selected.get('url'):
        raise ValueError('Scent assessment lacks its selected cited source')
    facts = {n.get('id'): n for n in a.get('notes', []) if isinstance(n, dict)}
    for note in spec['notes']:
        fact = facts.get(note['id'])
        if fact is None or fact.get('name') != note['name']:
            raise ValueError(f"Studio ingredient {note['id']} is not a verified note of this perfume")
        if fact.get('source_id') != selected_id or fact.get('source_url') != selected['url']:
            raise ValueError(f"Studio ingredient {note['id']} lacks the selected cited source")


def require_new(d, root, contract_path=None):
    """New preparation: perfume studio roles cannot omit the marker."""
    if required(d) and d.get('studio_set_revision') not in (REVISION, VARIETY):
        raise ValueError('New perfume studio request requires studio_set_revision ' + REVISION
                         + ' with sourced studio_ingredients (AGENTS r109)')
    check_sources(d, root, contract_path)


def require_unbound(d, root, contract_path=None):
    """Unbound preflight: an unmarked request is stale, yet a missing binding never proves it was unsent."""
    if required(d) and d.get('studio_set_revision') not in (REVISION, VARIETY):
        raise ValueError('Unbound perfume studio request requires studio_set_revision ' + REVISION
                         + ' (AGENTS r109); do not send it: reconcile tool history and attempts for this request'
                         ' before any fresh preparation; this authorizes no new call')
    check_sources(d, root, contract_path)


if __name__ == '__main__':
    import sys
    job = _job({'job': sys.argv[1]})
    a = json.loads((Path(__file__).resolve().parents[1] / 'data/state/reviews' / f'{job}.json').read_text())['scent_assessment']
    print(json.dumps({'assessment_revision': a['revision'], 'assessment_sha256': digest(a),
                      'notes': [{'id': n['id'], 'name': n['name']} for n in a.get('notes', [])]},
                     ensure_ascii=False, indent=2))

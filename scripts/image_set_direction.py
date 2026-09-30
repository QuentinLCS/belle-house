"""Validate the declared creative variety before rendering a new perfume set.
These declarations do not replace visual inspection of generated results.
"""
import json
import hashlib
from pathlib import Path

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

def validate_scene_contract(path):
    """Bind new/changed scenes to real inputs; declarations still need visual QA."""
    path = Path(path).resolve()
    d = json.loads(path.read_text())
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
    if len(scenes)!=3 or {s[0] for s in scenes}!={'hero','studio','extra'}:
        raise ValueError('Declare all three photo roles')
    if len({s[2] for s in scenes})!=3:
        raise ValueError('Photo roles must declare distinct poses/viewpoints')
    if sum('upright' in s[2].lower() for s in scenes)>1:
        raise ValueError('Only one standing-upright composition per set')
    if not d.get('reference_inventory') or not d.get('user_examples'):
        raise ValueError('Bind current reference research')
    if d.get("lighting_plan"):
        validate_lighting(d["lighting_plan"])
    if d.get("revision") == "image-direction-r2" and not d.get("lighting_plan"):
        raise ValueError("New image-direction-r2 briefs require a lighting plan")
    return d


def validate_lighting(plan):
    """Check declarations, never substitute for actual visual QA."""
    if set(plan.get('shots', {})) != {'hero', 'studio', 'extra'}:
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


if __name__ == '__main__':
    import argparse
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('path')
    parser.add_argument('--scene-contract', action='store_true')
    args = parser.parse_args()
    (validate_scene_contract if args.scene_contract else validate)(args.path)
    print('Declaration and evidence validation passed; visual QA is still required.')

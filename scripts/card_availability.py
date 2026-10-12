"""Explicit, live-policy authorization for truthful advisory card geometry."""
import json
import math
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]


def authorized(spec, root=None):
    flag = spec.get('allow_advisory_card_geometry', False)
    if type(flag) is not bool:
        raise ValueError('allow_advisory_card_geometry must be a boolean')
    if not flag:
        return False
    policy = json.loads(((Path(root) if root else ROOT) / 'config/workflow.json').read_text())['desktop_delivery']
    qa = policy.get('advisory_visual_qa', {})
    if (qa.get('enabled') is not True or not isinstance(qa.get('authorization_basis'), str)
            or not qa['authorization_basis'].strip()
            or policy.get('required_deliverable_availability', {}).get('enabled') is not True):
        raise ValueError('Advisory card geometry requires live authorized deliverable availability policy')
    return True


def validate_bounds(bounds, size, name):
    if (not isinstance(bounds, (list, tuple)) or len(bounds) != 4
            or any(type(v) not in (int, float) or not math.isfinite(v) for v in bounds)
            or not (0 <= bounds[0] < bounds[2] <= size[0] and 0 <= bounds[1] < bounds[3] <= size[1])):
        raise ValueError('Malformed or out-of-source actual bounds: ' + name)


def diagnostics(source):
    crop = source['crop']
    result = {}
    for key in ('subject_box', 'protected_box'):
        box = source[key]
        result[key] = {'actual_source_bounds': list(box), 'actual_crop_bounds': [box[i]-crop[i%2] for i in range(4)],
                       'source_clipped': not (crop[0] <= box[0] < box[2] <= crop[2] and crop[1] <= box[1] < box[3] <= crop[3])}
    return result


def fixed_surround_zones():
    return {'left':[23.4,60,111.6,294], 'right':[248.4,60,336.6,294], 'bottom':[23.4,302.4,336.6,336.6]}

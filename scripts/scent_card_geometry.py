"""Explicit fixed card templates; photographs must fit the template."""
import json
import math

FIXED_TEMPLATE = 'fixed-r67'
SIDE_PANEL_SPLIT = .5  # User-required equal photograph and scent-list panels.
SIDE_LIST_LEFT = SIDE_PANEL_SPLIT + .02  # Consistent inner gutter.
INSET = .065


class ImageRegenerationRequired(ValueError):
    def __init__(self, design, reason, actual_bounds, required_geometry):
        self.request = {'status': 'image_regeneration_required', 'layout_template': FIXED_TEMPLATE,
                        'layout_design': design, 'reason': reason,
                        'actual_bounds_normalized': actual_bounds,
                        'required_geometry_normalized': required_geometry}
        super().__init__('Image regeneration required: ' + json.dumps(self.request, sort_keys=True))


def validate_template(template, edge_padding_ratio=None):
    if template not in (None, FIXED_TEMPLATE):
        raise ValueError('Unknown scent-card layout template: ' + str(template))
    if template and edge_padding_ratio not in (None, INSET):
        raise ValueError('Fixed scent-card template requires the consistent 6.5% inset')


def overlaps(a, b):
    return max(a[0], b[0]) < min(a[2], b[2]) and max(a[1], b[1]) < min(a[3], b[3])


def side_geometry(side, protected_box):
    box = [v / side for v in protected_box]
    # Photo-specific transition preserves the actual bottle; text starts at the
    # same position for every card. Reserve at least 2% for a real smooth ramp.
    start = max(round(side * .43), math.ceil(protected_box[2] + 1))
    end = round(side * (SIDE_LIST_LEFT - .005))
    geometry = {'blur_start_x': start, 'blur_end_x': end,
                'content_left_x': side * SIDE_LIST_LEFT}
    if end - start < side * .02:
        raise ImageRegenerationRequired('square-blur-r1', 'Bottle or essential support reaches the fixed blur boundary',
                                        box, {'protected_right_max': (math.floor(end-side*.02)-1)/side, 'panel_split': SIDE_PANEL_SPLIT,
                                              'list_left': SIDE_LIST_LEFT, 'list_right': 1-INSET})
    return geometry


def surround_zones(side, protected_box):
    box = [v / side for v in protected_box]
    normalized = {'left': [INSET, 1/6, .31, 49/60],
                  'right': [.69, 1/6, 1-INSET, 49/60],
                  'bottom': [INSET, .84, 1-INSET, 1-INSET]}
    if box[0] < .31 or box[2] > .69 or box[1] < 1/6 or box[3] > 49/60:
        raise ImageRegenerationRequired('square-surround-r1', 'Bottle or essential support does not fit the fixed center region',
                                        box, {'protected_region': [.31, 1/6, .69, 49/60], 'zones': normalized})
    return {name: [v * 360 for v in rect] for name, rect in normalized.items()}

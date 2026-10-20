"""Reusable theme layout catalogue (theme-layouts-r1).

A layout is a visual family; a subject (scent category, persona, season, element...)
is declared separately by each series. The catalogue renders and delivers nothing.
Defaults change only by an explicit edit of config/theme-layouts.json.
"""
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
REVISION = 'theme-layouts-r1'
STATUSES = {'default', 'retained', 'available', 'selected_direction_pending_renderer', 'pending_design_approval'}
USABLE = {'default', 'retained', 'available'}


def load(root=ROOT):
    data = json.loads((Path(root) / 'config/theme-layouts.json').read_text())
    validate(data)
    return data


def validate(data):
    if not isinstance(data, dict) or data.get('revision') != REVISION:
        raise ValueError('Theme layout catalogue revision differs')
    layouts = data.get('layouts')
    if not isinstance(layouts, dict) or not layouts:
        raise ValueError('Theme layout catalogue has no layouts')
    for layout_id, layout in layouts.items():
        if not isinstance(layout, dict) or layout.get('status') not in STATUSES:
            raise ValueError(f'Theme layout {layout_id} has an unknown status')
        kinds = layout.get('kinds')
        size = (layout.get('format') or {}).get('size')
        if not isinstance(kinds, list) or not kinds or not (isinstance(size, list) and len(size) == 2
                                                             and all(isinstance(v, int) and v > 0 for v in size)):
            raise ValueError(f'Theme layout {layout_id} needs kinds and a native size')
    defaults = data.get('defaults') or {}
    for kind, layout_id in defaults.items():
        layout = layouts.get(layout_id)
        if not layout or layout['status'] != 'default' or kind not in layout['kinds']:
            raise ValueError(f'Default for {kind} must name a layout whose status is default')
    for layout_id, layout in layouts.items():
        if layout['status'] == 'default' and not any(defaults.get(k) == layout_id for k in layout['kinds']):
            raise ValueError(f'Layout {layout_id} claims default status without an explicit default entry')
    return data


def check_against_runtime(root=ROOT):
    """The catalogue mirrors, never overrides, the settings the renderers read."""
    data = load(root)
    cfg = json.loads((Path(root) / 'config/workflow.json').read_text())
    plan_default = (cfg.get('category_roundups') or {}).get('default_layout', 'ring')
    square = data['layouts'][data['defaults']['real_square_collection']]
    if square.get('plan_layout') != plan_default:
        raise ValueError('Catalogue default differs from category_roundups.default_layout')
    import source_carousel
    for layout in data['layouts'].values():
        if 'thematic_carousel' in layout['kinds']:
            items = layout.get('items') or {}
            if (items.get('min'), items.get('max')) != tuple(source_carousel.MEMBER_LIMITS):
                raise ValueError('Carousel member bounds differ from source_carousel.MEMBER_LIMITS')
    return True


def default_for(kind, root=ROOT):
    layout_id = load(root).get('defaults', {}).get(kind)
    if not layout_id:
        raise ValueError(f'No explicit default layout for {kind}')
    return layout_id


def require_usable(layout_id, kind, root=ROOT, data=None):
    """The layout exists, serves this kind and is approved for use; pending candidates never pass."""
    data = validate(data) if data is not None else load(root)
    layout = data['layouts'].get(layout_id)
    if not layout:
        raise ValueError(f'Unknown theme layout {layout_id}')
    if layout['status'] not in USABLE:
        raise ValueError(f'Theme layout {layout_id} is {layout["status"]}; not usable')
    if kind not in layout['kinds']:
        raise ValueError(f'Theme layout {layout_id} does not serve {kind}')
    return layout

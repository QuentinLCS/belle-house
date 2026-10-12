"""Grouped same-model handbag/jewelry variants (AGENTS r118): opt-in, primary-object stills only.

Absent `variant_group`, contracts, prompts, request bodies and ids stay byte-identical. Each
variant holds a complete existing handbag/jewelry identity bound to its own authentic originals;
the executed prompt carries only compact image-index groups, so many variants and long names
stay within 150 words without truncating facts. Focus roles keep their prompt bytes.
"""
import hashlib
import json
from pathlib import Path

REVISION = 'variant-group-r1'
FIELDS = {'revision', 'availability', 'grouped_roles', 'variants', 'focus'}
KEYS = {'handbag': ('handbag_identity', 'handbag_views'), 'jewelry': ('jewelry_identity', 'jewelry_views')}
# Variants share brand and model; together these sourced facts must differ between any two.
DISTINCT = {'handbag': ('variant', 'size', 'material', 'color', 'hardware'),
            'jewelry': ('variant', 'size', 'material', 'color', 'stones')}
ROLES = ('hero', 'studio', 'extra', 'studio_alt', 'studio_fifth')
SHOW = "- Show all {} variants once each, unblended: {}; own originals' colors/details override palette."


def _norm(text):
    return ' '.join(str(text or '').casefold().split())


def _plain(value):
    return (isinstance(value, str) and bool(value) and value == value.strip() and not value.startswith('-')
            and not any(ord(c) < 32 or ord(c) == 127 for c in value))


def _pin(value, label):
    if (not isinstance(value, dict) or set(value) != {'path', 'sha256', 'origin', 'observation'}
            or not _plain(value['path']) or not isinstance(value['sha256'], str) or len(value['sha256']) != 64
            or any(c not in '0123456789abcdef' for c in value['sha256'])
            or not _plain(value['origin']) or not value['origin'].startswith(('https://', 'drive:'))
            or not isinstance(value['observation'], str) or len(value['observation'].strip()) < 20):
        raise ValueError(label + ' requires a pinned {path, sha256, origin, observation} source')


def _fact(identity, field):
    try:
        return _norm(identity['identity'][field]['value'])
    except (KeyError, TypeError) as exc:
        raise ValueError('Variant identity lacks ' + field) from exc


def _kind(identity):
    cfg = identity.get('jewelry_configuration')
    return cfg.get('kind') if isinstance(cfg, dict) else None


def validate(d):
    """Contract-only shape; returns the group, or None when not opted in."""
    if 'variant_group' not in d:
        return None
    kind = d.get('product_type')
    if kind not in KEYS:
        raise ValueError('variant_group applies to explicit handbag or jewelry contracts only')
    g = d['variant_group']
    if not isinstance(g, dict) or set(g) != FIELDS or g['revision'] != REVISION:
        raise ValueError('variant_group requires ' + REVISION + ' with availability, grouped_roles, variants and focus')
    a = g['availability']
    basis = a.get('basis') if isinstance(a, dict) else None
    if basis not in ('stock', 'brand_verified') or set(a) != ({'basis', 'source'} if basis == 'stock' else {'basis', 'source', 'stock_check'}):
        raise ValueError('availability is stock {basis, source} or brand_verified {basis, source, stock_check}')
    for name in ('source', 'stock_check'):
        if name in a:
            _pin(a[name], 'availability.' + name)
    roles = g['grouped_roles']
    if (not isinstance(roles, list) or not 1 <= len(roles) <= 2 or any(not isinstance(r, str) or r not in ROLES for r in roles)
            or roles != sorted(set(roles), key=ROLES.index)):
        raise ValueError('grouped_roles requires one or two distinct photo roles in canonical order')
    variants = g['variants']
    if (not isinstance(variants, list) or len(variants) < 2
            or any(not isinstance(v, dict) or set(v) != {'id', 'identity'} or not _plain(v['id'])
                   or not isinstance(v['identity'], dict) for v in variants)):
        raise ValueError('variant_group requires two or more {id, identity} variants')
    if len({v['id'] for v in variants}) != len(variants):
        raise ValueError('Variant ids must be unique')
    for field in ('brand', 'model'):
        if len({_fact(v['identity'], field) for v in variants}) != 1:
            raise ValueError('Variants must share one brand and model; foreign ' + field + ' rejected')
    if len({tuple(_fact(v['identity'], f) for f in DISTINCT[kind]) for v in variants}) != len(variants):
        raise ValueError('Each variant needs distinct sourced ' + '/'.join(DISTINCT[kind]) + ' facts')
    if kind == 'jewelry' and len({_kind(v['identity']) for v in variants}) != 1:
        raise ValueError('Jewelry variants must share one sourced kind')
    focus = next((v for v in variants if v['id'] == g['focus']), None)
    if focus is None or d.get(KEYS[kind][0]) != focus['identity']:
        raise ValueError('focus must name the variant equal to this contract ' + KEYS[kind][0])
    return g


def shown(d, g):
    """Grouped roles show every variant; other roles only the focus variant."""
    return g['variants'] if d['role'] in g['grouped_roles'] else [v for v in g['variants'] if v['id'] == g['focus']]


def check_sources(d, contract_path, root):
    """Re-authenticate every variant identity and availability pin against local bytes; model
    inputs are exactly the shown variants' originals in variant order (direct, never a board)."""
    g = validate(d)
    if g is None:
        return None
    from product_types import validate_product_identity
    kind, root = d['product_type'], Path(root).resolve()
    for name in ('source', 'stock_check'):
        pin = g['availability'].get(name)
        if pin is None:
            continue
        path = (root / pin['path']).resolve()
        if not path.is_relative_to(root) or not path.is_file() or hashlib.sha256(path.read_bytes()).hexdigest() != pin['sha256']:
            raise ValueError('availability.' + name + ' bytes changed or outside project')
    for v in g['variants']:
        if v['identity'].get('product_type') != kind:
            raise ValueError('Variant ' + v['id'] + ' identity must be explicit ' + kind)
        validate_product_identity(v['identity'], root, required_views=d.get(KEYS[kind][1]) or ('front',))
    expected = []
    for v in shown(d, g):
        for ref in v['identity']['references']:
            key = (str((root / ref['path']).resolve()), ref['sha256'])
            if key not in expected:
                expected.append(key)
    base = Path(contract_path).resolve().parent
    actual = [(str((base / x['path']).resolve()), x.get('sha256')) for x in d.get('product_inputs', []) if x.get('model_input')]
    if actual != expected:
        raise ValueError("Model inputs must be exactly the shown variants' authentic originals, in variant order")
    return g


def clause(d, inputs):
    """Grouped roles only: one compact line of per-variant direct image-index groups."""
    g = validate(d)
    if g is None or d['role'] not in g['grouped_roles']:
        return None
    ids = [x for x in inputs if x['use'] == 'identity_material_only']
    groups, owned = [], set()
    for v in g['variants']:
        shas = {r.get('sha256') for r in v['identity'].get('references') or [] if isinstance(r, dict)}
        found = [x['index'] for x in ids if x.get('sha256') in shas]
        if not found:
            raise ValueError('Variant ' + v['id'] + ' has no direct authentic original')
        groups.append(','.join(map(str, found))); owned.update(found)
    if owned != {x['index'] for x in ids}:
        raise ValueError('Every authentic original must belong to a declared variant')
    return SHOW.format(len(g['variants']), '|'.join(groups))


def check_siblings(d, root, contract_path):
    """New preparation and unbound preflight: every marked contract/request of this job carries one
    identical group. Unmarked historical single-variant siblings are not compared."""
    g = validate(d)
    if g is None:
        return
    from inspiration_selection import _usage_records
    for path in [*sorted(Path(contract_path).resolve().parent.glob('*.json')), *_usage_records(Path(root))]:
        other = json.loads(path.read_text())
        if (isinstance(other, dict) and other.get('job') == d.get('job') and 'variant_group' in other
                and other['variant_group'] != g):
            raise ValueError(f'variant_group differs from {path}; one group per product set')

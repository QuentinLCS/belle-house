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
    inputs are exactly the shown variants' originals in variant order (direct, never a board).

    The role's requested views must be covered by every shown variant. An unshown variant is
    authenticated in full against its own baseline front view; it is never required to cover,
    or treated as covering, a view only the shown variant's photograph needs."""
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
    shown_ids = {v['id'] for v in shown(d, g)}
    for v in g['variants']:
        if v['identity'].get('product_type') != kind:
            raise ValueError('Variant ' + v['id'] + ' identity must be explicit ' + kind)
        views = (d.get(KEYS[kind][1]) or ('front',)) if v['id'] in shown_ids else ('front',)
        validate_product_identity(v['identity'], root, required_views=views)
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
    identical group. Unmarked historical single-variant siblings are not compared.

    One exception, never global: a root-adopted group revision receipt (revision_change) lets the exact listed
    replacement contracts of a REVISION_JOBS job carry a revised group while immutable historical records keep
    the exact original group. Every other difference still fails."""
    g = validate(d)
    if g is None:
        return
    from inspiration_selection import _usage_records
    contracts = sorted(Path(contract_path).resolve().parent.glob('*.json'))
    history = set(_usage_records(Path(root)))
    change = None
    for path in [*contracts, *sorted(history)]:
        other = json.loads(path.read_text())
        if (isinstance(other, dict) and other.get('job') == d.get('job') and 'variant_group' in other
                and other['variant_group'] != g):
            if change is None:
                change = revision_change(d, g, root, contract_path) or False
            if not (change and path in history and path.name == 'request.json'
                    and _original_of(other['variant_group'], g, change)):
                raise ValueError(f'variant_group differs from {path}; one group per product set')


# variant-group-revision-r1 (feedback replacements 2026-10-15): the user approved fewer bag variants for exactly these
# replacement sets. A per-job receipt that root adopts after the prompt drafts exist binds the change; none is implied.
GROUP_REVISION = 'variant-group-revision-r1'
GROUP_REVISION_SCHEMA = 'variant-group-revision-receipt-r1'
REVISION_JOBS = ('2026-10-22-midday', '2026-10-24-midday')
# The exact approved pair per job: the one grouped replacement role (the revised group's only grouped role) and the
# focus-alone replacement role. A receipt lists exactly these two contracts.
REVISION_ROLES = {'2026-10-22-midday': {'grouped': 'studio', 'focus': 'studio_fifth'},
                  '2026-10-24-midday': {'grouped': 'studio_alt', 'focus': 'studio_fifth'}}
GROUP_REVISION_KEYS = {'schema', 'revision', 'job', 'exact_user_reply', 'basis', 'effective_from', 'original_group_sha256',
                       'new_group_sha256', 'focus', 'availability_sha256', 'variant_identity_sha256', 'contracts'}
DERIVED = 'automatic-input-copies-r3'  # input_sheets.AUTO_ADDITIONAL_REVISION: an r3 derived sibling of a listed source


def revision_receipt_path(job):
    return f'data/state/authorizations/variant-group-revision-{job}.json'


def _canonical_sha(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, ensure_ascii=False, separators=(',', ':')).encode()).hexdigest()


def content_sha(d):
    """Contract identity without its authority pin and input_sheets marker: equal for a source and its r3 derivation,
    and never circular with the authority that names the request id."""
    return _canonical_sha({k: v for k, v in d.items() if k not in ('additional_generation_authorization', 'input_sheets')})


def revision_change(d, g, root, contract_path):
    """The validated receipt when this exact contract is a listed replacement under its job's adopted group revision;
    None when no receipt applies (the strict check stands). A present but inconsistent receipt raises."""
    job = d.get('job')
    if job not in REVISION_JOBS:
        return None
    root = Path(root).resolve()
    path = root / revision_receipt_path(job)
    if not path.is_file() or path.is_symlink():
        return None
    r = json.loads(path.read_text())
    entries = r.get('contracts') if isinstance(r, dict) else None
    if (not isinstance(r, dict) or set(r) != GROUP_REVISION_KEYS or r['schema'] != GROUP_REVISION_SCHEMA
            or r['revision'] != GROUP_REVISION or r['job'] != job or not _plain(r['exact_user_reply'])
            or not isinstance(r['basis'], str) or len(r['basis'].strip()) < 20
            or not isinstance(r['effective_from'], str) or len(r['effective_from']) != 10
            or not isinstance(entries, list) or not entries
            or any(not isinstance(e, dict) or set(e) != {'role', 'path', 'content_sha256'} for e in entries)
            or len({e['role'] for e in entries}) != len(entries)):
        raise ValueError(f'{revision_receipt_path(job)} is not an exact {GROUP_REVISION_SCHEMA}')
    pair = REVISION_ROLES[job]
    if sorted(e['role'] for e in entries) != sorted(pair.values()):
        raise ValueError(f'{revision_receipt_path(job)} must list exactly the approved {pair["grouped"]} and '
                         f'{pair["focus"]} replacement contracts')
    if r['original_group_sha256'] == r['new_group_sha256'] or _canonical_sha(g) != r['new_group_sha256']:
        raise ValueError(f'variant_group is not the new group adopted in {revision_receipt_path(job)}')
    if g['grouped_roles'] != [pair['grouped']]:
        raise ValueError(f'The revised group keeps {pair["grouped"]} as its only grouped role; {pair["focus"]} stays '
                         'the approved focus-alone photograph')
    if (g['focus'] != r['focus'] or _canonical_sha(g['availability']) != r['availability_sha256']
            or {v['id']: _canonical_sha(v['identity']) for v in g['variants']} != r['variant_identity_sha256']
            or not 2 <= len(g['variants']) <= 3):
        raise ValueError('Revised variant_group must keep the adopted focus, full availability and 2-3 exact listed variants')
    contract_path = Path(contract_path).resolve()
    for e in entries:
        source = (root / e['path']).resolve()
        if (e['role'] == d.get('role') and content_sha(d) == e['content_sha256']
                and (contract_path == source or _derived_from(d, contract_path, source, root))):
            return r
    raise ValueError(f'{contract_path.name} is not a contract listed in {revision_receipt_path(job)}')


def _derived_from(d, contract_path, source, root):
    """True only for the r3 derivation of source: its sibling name, and the derivation receipt in its own staged bundle
    (reached through its input_sheets manifest pin) naming exactly this source path and bytes and this derived path and
    bytes. A name prefix alone, or a missing, foreign or stale receipt, is not a listed contract."""
    if not (contract_path.parent == source.parent and contract_path.name.startswith(f'{source.stem}.{DERIVED}-')
            and contract_path.suffix == '.json' and contract_path.is_relative_to(root) and source.is_relative_to(root)
            and contract_path.is_file() and source.is_file()):
        return False
    marker = d.get('input_sheets')
    pin = marker.get('manifest') if isinstance(marker, dict) and marker.get('revision') == DERIVED else None
    if not isinstance(pin, dict) or not isinstance(pin.get('path'), str):
        return False
    receipt_path = (contract_path.parent / pin['path']).resolve().parent / 'derivation.json'
    if not receipt_path.is_relative_to(root) or not receipt_path.is_file() or receipt_path.is_symlink():
        return False
    try:
        receipt = json.loads(receipt_path.read_text())
    except ValueError:
        return False
    digest = lambda p: hashlib.sha256(p.read_bytes()).hexdigest()
    return (isinstance(receipt, dict) and receipt.get('schema') == 'automatic-input-copies-derivation-r1'
            and receipt.get('revision') == DERIVED and receipt.get('job') == d.get('job') and receipt.get('role') == d.get('role')
            and receipt.get('source') == {'path': str(source.relative_to(root)), 'sha256': digest(source)}
            and receipt.get('derived') == {'path': str(contract_path.relative_to(root)), 'sha256': digest(contract_path)})


def _original_of(old, new, change):
    """True when old is exactly the receipt's original group and new a subset of it: same availability listing and
    focus, every kept variant's identity unchanged."""
    return (isinstance(old, dict) and _canonical_sha(old) == change['original_group_sha256']
            and old.get('availability') == new['availability'] and old.get('focus') == new['focus']
            and all(v in (old.get('variants') or []) for v in new['variants']))

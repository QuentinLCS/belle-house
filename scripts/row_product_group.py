"""One source row, several named items, one shared photo family (AGENTS r135/r136): opt-in, primary-object stills only.

`row_product_group` is not a same-model `variant_group`: its members are distinct products the
source row names, each with its own complete existing handbag/jewelry identity bound to its own
authentic originals. Every one of the five roles shows every member together; there is no focus
role, availability block or same-model check. v1 supports one brand and one product type, and
for jewelry one sourced kind; anything else fails here rather than splitting or showing a lead only.

Absent the key, contracts, prompts, request bodies and ids stay byte-identical, and every
existing `variant_group` behaviour is unchanged. The first member is the lead: the contract's
own handbag_identity/jewelry_identity equals its identity, so the existing single-identity guide,
compiler and delivery checks keep working. Facts are never merged between members.
"""
import json
import re
from pathlib import Path

import variant_group

REVISION = 'row-product-group-r1'
KEY = 'row_product_group'
FIELDS = {'revision', 'parent_job', 'members'}
KEYS = variant_group.KEYS
ROLES = variant_group.ROLES
SLUG = r'[a-z0-9]+(?:-[a-z0-9]+)*'
PARENT = re.compile(r'\d{4}-\d{2}-\d{2}-(?:morning|midday|evening)')
# Distinct products: their sourced model/variant facts together must differ between any two.
DISTINCT = {kind: ('model', *facts) for kind, facts in variant_group.DISTINCT.items()}
SHOW = "- Show all {} distinct products together, once each, unblended: {}; own originals' construction/colors override palette."
UNSUPPORTED = 'Joint row-product video is not supported in v1; no lead-only or per-member video is submitted'


def _norm(text):
    return ' '.join(str(text or '').casefold().split())


def validate(d):
    """Contract-only shape; returns the group, or None when not opted in."""
    if KEY not in d:
        return None
    kind = d.get('product_type')
    if kind not in KEYS:
        raise ValueError('row_product_group v1 applies to explicit handbag or jewelry contracts only')
    if 'variant_group' in d:
        raise ValueError('row_product_group and variant_group are distinct groups; a contract carries at most one')
    g = d[KEY]
    if not isinstance(g, dict) or set(g) != FIELDS or g['revision'] != REVISION:
        raise ValueError('row_product_group requires ' + REVISION + ' with parent_job and members')
    parent, job = g['parent_job'], d.get('job')
    if (not isinstance(parent, str) or not PARENT.fullmatch(parent) or not isinstance(job, str)
            or not re.fullmatch(re.escape(parent) + '--' + SLUG, job)):
        raise ValueError('row_product_group parent_job must be the source row job this joint child expands')
    members = g['members']
    if (not isinstance(members, list) or len(members) < 2
            or any(not isinstance(m, dict) or set(m) != {'id', 'product', 'identity'} for m in members)):
        raise ValueError('row_product_group requires two or more {id, product, identity} members')
    for m in members:
        if not isinstance(m['id'], str) or not re.fullmatch(SLUG, m['id']):
            raise ValueError('Member id must be a lowercase slug')
        if (not isinstance(m['product'], str) or not m['product'] or m['product'] != ' '.join(m['product'].split())
                or any(c in m['product'] for c in '/\\\x00')):
            raise ValueError('Member ' + m['id'] + ' product must be one normalized exact product name')
        if not isinstance(m['identity'], dict) or m['identity'].get('product_type') != kind:
            raise ValueError('Member ' + m['id'] + ' identity must be explicit ' + kind)
    if len({m['id'] for m in members}) != len(members):
        raise ValueError('Member ids must be unique')
    if len({_norm(m['product']) for m in members}) != len(members):
        raise ValueError('Member products must be distinct')
    if len({variant_group._fact(m['identity'], 'brand') for m in members}) != 1:
        raise ValueError('row_product_group v1 supports one brand; a mixed-brand row is held for root')
    if len({tuple(variant_group._fact(m['identity'], f) for f in DISTINCT[kind]) for m in members}) != len(members):
        raise ValueError('Members must be distinct products; identical sourced model/variant facts conflate them')
    if kind == 'jewelry' and len({variant_group._kind(m['identity']) for m in members}) != 1:
        raise ValueError('row_product_group v1 supports one jewelry kind; a mixed-kind row is held for root')
    if d.get(KEYS[kind][0]) != members[0]['identity']:
        raise ValueError('The contract ' + KEYS[kind][0] + ' must equal the lead (first) member identity')
    return g


def references(g):
    """Every member's references, member order; each member keeps its own originals."""
    return [r for m in g['members'] for r in m['identity']['references']]


def check_sources(d, contract_path, root):
    """Re-authenticate every member identity against its own local bytes; model inputs are exactly
    every member's originals in member order (direct, never a board). No original is shared."""
    g = validate(d)
    if g is None:
        return None
    from product_types import validate_product_identity
    kind, root = d['product_type'], Path(root).resolve()
    views = d.get(KEYS[kind][1]) or ('front',)
    owner = {}
    for m in g['members']:
        validate_product_identity(m['identity'], root, required_views=views)
        for ref in m['identity']['references']:
            for key in (('sha', ref['sha256']), ('path', str((root / ref['path']).resolve()))):
                if owner.setdefault(key, m['id']) != m['id']:
                    raise ValueError('Member ' + m['id'] + ' shares an authentic original with ' + owner[key]
                                     + '; each member needs its own originals')
    expected = []
    for ref in references(g):
        key = (str((root / ref['path']).resolve()), ref['sha256'])
        if key not in expected:
            expected.append(key)
    base = Path(contract_path).resolve().parent
    actual = [(str((base / x['path']).resolve()), x.get('sha256')) for x in d.get('product_inputs', []) if x.get('model_input')]
    if actual != expected:
        raise ValueError("Model inputs must be exactly every member's authentic originals, in member order")
    return g


def clause(d, inputs):
    """One compact line of per-member direct image-index groups; every role shows every member."""
    g = validate(d)
    if g is None:
        return None
    ids = [x for x in inputs if x['use'] == 'identity_material_only']
    groups, owned = [], set()
    for m in g['members']:
        shas = {r.get('sha256') for r in m['identity'].get('references') or [] if isinstance(r, dict)}
        found = [x['index'] for x in ids if x.get('sha256') in shas]
        if not found:
            raise ValueError('Member ' + m['id'] + ' has no direct authentic original')
        groups.append(','.join(map(str, found))); owned.update(found)
    if owned != {x['index'] for x in ids}:
        raise ValueError('Every authentic original must belong to a declared member')
    return SHOW.format(len(g['members']), '|'.join(groups))


def check_siblings(d, root, contract_path):
    """New preparation and unbound preflight: every contract/request of this job carries one identical group."""
    g = validate(d)
    if g is None:
        return
    from inspiration_selection import _usage_records
    for path in [*sorted(Path(contract_path).resolve().parent.glob('*.json')), *_usage_records(Path(root))]:
        other = json.loads(path.read_text())
        # Contracts (product_inputs) and requests (model_inputs) of this job; usage receipts carry neither.
        photo = isinstance(other, dict) and ('product_inputs' in other or 'model_inputs' in other or KEY in other)
        if photo and other.get('job') == d.get('job') and other.get(KEY) != g:
            raise ValueError(f'row_product_group differs or is missing in {path}; one shared group per row')


def selection_members(job):
    """The queued joint child's pinned [(id, product)], or None for an ordinary single-item job."""
    selection = job.get('product_selection') if isinstance(job, dict) else None
    members = selection.get('members') if isinstance(selection, dict) else None
    if members is None:
        return None
    if not isinstance(members, list) or any(not isinstance(m, dict) for m in members):
        raise ValueError('Queued joint selection members are malformed')
    return [(m.get('slug'), m.get('product')) for m in members]


def require_job(d, job, evidence=None):
    """Contract against the queued job (and, when given, its current review evidence).

    A joint child needs the exact group of all its queued members; a single-item job never carries one.
    Delivery and fresh preparation share this, so neither accepts a lead-only or stale member set."""
    queued = selection_members(job)
    g = validate(d)
    if queued is None:
        if g is not None:
            raise ValueError('row_product_group on a job that is not a queued joint row child')
        return None
    if g is None:
        raise ValueError('Joint row child ' + str(job.get('id')) + ' needs its row_product_group; '
                         'never a lead-only contract')
    if [(m['id'], m['product']) for m in g['members']] != queued:
        raise ValueError('row_product_group members differ from the queued product selection')
    if g['parent_job'] != job.get('parent_job_id') or d.get('job') != job.get('id'):
        raise ValueError('row_product_group parent/job differs from the queued source row')
    if job.get('product_type') != d.get('product_type') or job.get('product') != d.get('product'):
        raise ValueError('Joint contract product/type differs from the queued joint selection')
    if evidence is not None:
        if evidence.get(KEY) != g:
            raise ValueError('row_product_group differs from the current reviewed members')
        if evidence.get('product_name') != d.get('product'):
            raise ValueError('Joint contract product differs from the current review product_name')
    return g


def require_current(d, root):
    """Fresh preparation and unbound preflight only, never bound replay: the contract's group (or its
    absence) agrees with the live effective queue job and its current review."""
    from production_scope import load_effective, classify
    scope, _ = load_effective(root)
    if scope is None:
        if KEY in d:
            raise ValueError('row_product_group needs current queue evidence')
        return None
    bucket, job = classify(scope, d.get('job'))
    if bucket != 'ordinary':
        return None  # require_new_production already refuses every non-ordinary job
    review = Path(root) / 'data/state/reviews' / f"{d.get('job')}.json"
    evidence = json.loads(review.read_text()) if review.is_file() else {}
    return require_job(d, job, evidence if selection_members(job) is not None else None)

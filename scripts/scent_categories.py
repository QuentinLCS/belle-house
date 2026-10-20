#!/usr/bin/env python3
"""Source-bound cutout catalog, fair persisted selection and responsive roundups.

No model calls or social publishing. Desktop delivery is in category_delivery.py.
"""
import brand_logos
import argparse
from collections import Counter
from contextlib import contextmanager
from datetime import date, datetime, timedelta
import fcntl
import hashlib
import json
from pathlib import Path
import random
import re
import secrets
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parents[1]
CHECKS = ('native_detail', 'label_fidelity', 'clean_edges', 'glass_on_light_dark_colour')
ELEMENT_IDS = ('element-metal', 'element-wood', 'element-water', 'element-fire', 'element-earth')
ELEMENT_BATCH_AUTHORIZATION = 'quentin-2026-09-29-real-five-element-library-batch'
ELEMENT_BATCH_CADENCE = 'explicit_one_time_element_batch'


def digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, ensure_ascii=False).encode()).hexdigest()


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def write_json(path, value):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_suffix('.tmp')
    temp.write_text(json.dumps(value, ensure_ascii=False, indent=2) + '\n')
    temp.replace(path)


@contextmanager
def locked(root=ROOT):
    path = root / 'data/state/category-roundups.lock'
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open('a') as f:
        fcntl.flock(f, fcntl.LOCK_EX)
        yield


def load(root=ROOT):
    cfg = json.loads((root / 'config/workflow.json').read_text())['category_roundups']
    return cfg, json.loads((root / cfg['catalog']).read_text()), json.loads((root / cfg['ledger']).read_text())


def bottle_ready(product, cfg, root=ROOT):
    """Validate evidence/QA binding, not infer visual quality from PNG alpha."""
    from PIL import Image
    from product_types import product_type
    if product_type(product) != 'perfume':
        raise ValueError('Scent/bottle library requires perfume product_type')
    if not product.get('active') or not all(product.get(k) for k in ('id', 'name', 'brand', 'source_url', 'source_revision')):
        raise ValueError('Exact active product identity and source revision required')
    cutout = product.get('cutout', {})
    if not cutout.get('source_reference_ids') or not cutout.get('source_hashes') or not cutout.get('material_assessment_revision'):
        raise ValueError('Cutout needs original-reference hashes and a material-assessment revision')
    path = (root / cutout.get('path', '')).resolve()
    if not path.is_relative_to((root / 'assets').resolve()) or path.suffix.lower() != '.png' or not path.is_file():
        raise ValueError('Cutout must be a local PNG in assets')
    if cutout.get('sha256') != sha(path):
        raise ValueError('Cutout bytes changed')
    for original in cutout.get('source_assets', []):
        source = (root / original['path']).resolve()
        if not source.is_relative_to((root / 'assets').resolve()) or sha(source) != original['sha256']:
            raise ValueError('Original bottle reference changed')
    if cutout.get('material_assessment_path'):
        material = (root / cutout['material_assessment_path']).resolve()
        if not material.is_relative_to((root / 'assets').resolve()) or sha(material) != cutout.get('material_assessment_sha256'):
            raise ValueError('Bottle material assessment changed')
    qa = cutout.get('qa', {})
    if qa.get('sha256') != cutout['sha256'] or qa.get('status') != 'passed' or not qa.get('observations') or not all(qa.get(k) is True for k in CHECKS):
        raise ValueError('Actual cutout visual/material inspection is missing or stale')
    with Image.open(path) as image:
        # Some encoders quantize opaque pixels to 254 (99.6%); this is not
        # evidence of a see-through coating. Visual material QA remains required.
        if image.mode != 'RGBA' or image.getchannel('A').getextrema()[0] != 0 or image.getchannel('A').getextrema()[1] < 254:
            raise ValueError('PNG requires genuine exterior transparency and opaque product regions')
        if not image.getchannel('A').getbbox():
            raise ValueError('Empty cutout')
    if product.get('rejected'):
        raise ValueError('Product/cutout has unresolved rejection')
    return path


def eligible(product, cfg, root=ROOT):
    path = bottle_ready(product, cfg, root)
    memberships = product.get('categories', {})
    if not memberships or any(k not in cfg['categories'] or not v.get('source_url') or not v.get('rationale') for k, v in memberships.items()):
        raise ValueError('Every category requires a known key, exact-product source and rationale')
    if any(cfg['categories'][k].get('kind') in ('editorial_theme', 'western_zodiac', 'five_elements', 'chinese_zodiac', 'vietnamese_zodiac') and v.get('basis') != 'editorial_fit' for k, v in memberships.items()):
        raise ValueError('Theme membership must explicitly identify its editorial-fit basis')
    return path


def inventory(catalog, cfg, root=ROOT):
    good, pending = [], []
    ids = [p.get('id') for p in catalog['products']]
    if len(ids) != len(set(ids)):
        raise ValueError('Duplicate exact-product catalog IDs')
    from bottle_library import identity
    keys = [identity(p) for p in catalog['products']]
    if len(keys) != len(set(keys)):
        raise ValueError('Duplicate exact bottle presentations')
    for product in catalog['products']:
        try:
            eligible(product, cfg, root)
            good.append(product)
        except (ValueError, OSError) as exc:
            pending.append({'id': product.get('id'), 'reason': str(exc)})
    return good, pending


def layout_name(plan, cfg):
    layout = plan.get('layout', cfg.get('default_layout', 'ring'))
    if layout not in ('ring', 'split_list'):
        raise ValueError('Unknown collection layout')
    return layout


def product_count(plan, cfg):
    return 6 if layout_name(plan, cfg) == 'split_list' else 8


def validate_selection_revision(plan, original_ids):
    """A user-requested eight-to-six revision keeps the original release history."""
    if plan.get('product_ids') == original_ids:
        return
    revision = plan.get('layout_selection_revision', {})
    if (plan.get('layout') != 'split_list' or len(plan.get('product_ids', [])) != 6
            or len(set(plan['product_ids'])) != 6
            or revision.get('authorization') != 'quentin-2026-09-29-adopt-six-split-default'
            or revision.get('original_product_ids') != original_ids
            or revision.get('selected_product_ids') != plan['product_ids']
            or plan['product_ids'] != original_ids[:6]
            or not set(plan['product_ids']) <= set(original_ids)
            or not any(h.get('product_ids') == original_ids and h.get('released_at')
                       for h in plan.get('revision_history', []))):
        raise ValueError('Collection selection revision is not bound to the original release')


def select(products, plans, cfg, seed):
    """Use delivered + reserved appearances; randomness only breaks fair ties."""
    n = product_count({}, cfg)
    if (cfg['min_products'], cfg['target_products'], cfg.get('max_products', n)) != (n, n, n):
        raise ValueError('Category count must match the selected layout')
    rng = random.Random(seed)
    active = [p for p in plans if p['status'] != 'cancelled']
    counts = Counter(pid for p in active for pid in p.get('counted_product_ids', p['product_ids']))
    categories = Counter(p['category'] for p in active)
    candidates = []
    for category in cfg['categories']:
        pool = [p for p in products if category in p['categories']]
        # Different bottle sizes of one perfume cannot fill two places.
        unique = {}
        for p in sorted(pool, key=lambda p: (counts[p['id']], p['id'])):
            key = fragrance_identity(p)
            unique.setdefault(key, p)
        pool = list(unique.values())
        if len(pool) < cfg['min_products']:
            continue
        pool.sort(key=lambda p: (counts[p['id']], rng.random()))
        chosen = pool[:n]
        previous = {frozenset(p['product_ids']) for p in active if p['category'] == category}
        if frozenset(p['id'] for p in chosen) in previous and len(pool) > n:
            # Choose the least-used alternative; never replace a less-used item
            # with a heavily repeated item merely for visual novelty.
            def swap():
                # Most-used slots first, so fairness never gets worse.
                for slot in sorted(range(n), key=lambda i: -counts[chosen[i]['id']]):
                    for replacement in pool[n:]:
                        proposed = chosen[:slot] + [replacement] + chosen[slot+1:]
                        if counts[replacement['id']] <= counts[chosen[slot]['id']] and frozenset(p['id'] for p in proposed) not in previous:
                            return proposed
                return chosen
            chosen = swap()
        score = (sum(counts[p['id']] for p in chosen) / n, categories[category], -cfg['categories'][category].get('observed_likes_approx', 0), rng.random())
        candidates.append((score, category, chosen))
    if not candidates:
        return None
    _, category, chosen = min(candidates, key=lambda value: value[0])
    rng.shuffle(chosen)
    previous_orders = {tuple(p['product_ids']) for p in active if p['category'] == category}
    for _ in range(64):
        if tuple(p['id'] for p in chosen) not in previous_orders:
            break
        rng.shuffle(chosen)
    else:
        return None  # Never duplicate an exact ordered composition to fill a quota.
    return category, chosen


def fragrance_identity(product):
    """Different sizes of the same perfume cannot occupy two collection slots."""
    return product.get('fragrance_key') or ('|'.join(str(product.get(k, '')).casefold()
            for k in ('brand', 'name', 'subtitle')) if product.get('name') else product['id'])


def create_plan(posting_date, root=ROOT):
    cfg, catalog, ledger = load(root)
    if not cfg.get('enabled'):
        return {'status': 'disabled'}
    day = date.fromisoformat(posting_date)
    week = (day - timedelta(days=day.weekday())).isoformat()
    weekly = []
    for plan in ledger['plans']:
        if plan.get('cadence_scope') == ELEMENT_BATCH_CADENCE:
            validate_element_batch_plan(plan, ledger, cfg, root)
        else:
            weekly.append(plan)
    existing = [p for p in weekly if p['week'] == week and p['status'] != 'cancelled']
    if existing:
        return existing[0]
    good, pending = inventory(catalog, cfg, root)
    if cfg.get('require_drive_library_for_planning'):
        from bottle_library import planning_inventory
        live = planning_inventory(root)
        if live.get('status') != 'checked' or live.get('issues') or live.get('missing_catalog_jobs'):
            return {'status': 'waiting_for_library_reconciliation', 'inventory': live}
        available = {e['product_id'] for e in live['files'] if e['status'] == 'current'}
        good = [p for p in good if p['id'] in available]
    seed = secrets.token_hex(16)
    selected = select(good, ledger['plans'], cfg, seed)
    if not selected:
        return {'status': 'waiting_for_catalog', 'minimum': cfg['min_products'], 'eligible_products': len(good), 'pending': pending}
    category, products = selected
    # Unknown post time: midnight is the conservative seven-full-day cutoff.
    deadline = datetime.combine(day, datetime.min.time(), ZoneInfo('Asia/Ho_Chi_Minh')) - timedelta(days=7)
    release = deadline - timedelta(days=1) + timedelta(hours=9, minutes=random.Random(seed).randrange(120))
    attempt = 1 + sum(p['week'] == week for p in weekly)
    plan = {'id': 'category-' + week + '-r' + str(attempt), 'week': week, 'posting_date': posting_date, 'category': category,
            'layout': layout_name({}, cfg), 'seed': seed, 'question': question_text(cfg, category), 'status': 'planned', 'design_binding': design_binding(cfg, category),
            'center_mode': cfg['categories'][category].get('center_mode', 'collage'),
            'mood_images': cfg['categories'][category].get('mood_images', []), 'product_ids': [p['id'] for p in products],
            'products': products, 'catalog_binding': digest(products), 'profiles': cfg['profiles'],
            'release_at': release.isoformat(), 'deadline': deadline.isoformat(),
            'selection_basis': 'least total appearances including reservations; randomized ties', 'cadence_scope': 'weekly', 'exports': []}
    ledger['plans'].append(plan)
    write_json(root / cfg['ledger'], ledger)
    return plan


def _evidence_path(spec, root):
    if not isinstance(spec.get('path'), str):
        raise ValueError('A hash-bound local candidate review path is required')
    path = (root / spec['path']).resolve()
    if (not any(path.is_relative_to((root / folder).resolve()) for folder in ('data', 'tmp', 'references'))
            or not path.is_file() or sha(path) != spec.get('sha256')):
        raise ValueError('Full-sheet candidate review evidence changed or is unavailable')
    return path


def element_batch_candidate_ids(spec, root=ROOT):
    review = json.loads(_evidence_path(spec.get('candidate_review', {}), root).read_text())
    candidates = review.get('candidates', [])
    if (review.get('scope') != 'all_google_sheet_products' or not review.get('source_url') or not candidates
            or any(not isinstance(entry.get('product_id'), str) or not entry['product_id'] for entry in candidates)):
        raise ValueError('A full-Sheet candidate review with resolved exact-product IDs is required')
    if review.get('research_path') or review.get('research_sha256'):
        _evidence_path({'path':review.get('research_path', ''), 'sha256':review.get('research_sha256')}, root)
    return {entry['product_id'] for entry in candidates}


def checked_element_batch_spec(spec, cfg, root=ROOT):
    """One explicit five-theme request; never an automatic cadence exception."""
    if spec.get('type') != 'explicit_five_element_library_batch' or spec.get('purpose') != 'library_use_only' or 'posting_date' in spec:
        raise ValueError('This batch creates library visuals, not scheduled Sheet posts')
    if not re.fullmatch(r'[a-z0-9][a-z0-9-]{0,63}', str(spec.get('batch_id', ''))):
        raise ValueError('A stable safe batch ID is required')
    selections = spec.get('selections', {})
    if (not isinstance(selections, dict) or set(selections) != set(ELEMENT_IDS)
            or any(not isinstance(ids, list) or len(ids) != 8 or any(not isinstance(pid, str) or not pid for pid in ids)
                   or len(set(ids)) != 8 for ids in selections.values())):
        raise ValueError('The explicit batch must contain all five elements with eight distinct perfume IDs each')
    authorization = spec.get('authorization', {})
    scope = authorization.get('scope', [])
    if (authorization.get('id') != ELEMENT_BATCH_AUTHORIZATION or authorization.get('source') != 'Quentin explicit current chat'
            or not str(authorization.get('instruction', '')).strip() or authorization.get('early_upload') is not True
            or len(scope) != 5 or set(scope) != set(ELEMENT_IDS)):
        raise ValueError('Exact five-element batch and early library release need the explicit user instruction')
    if cfg.get('profiles') != ['square'] or any(cfg['categories'].get(key, {}).get('kind') != 'five_elements' for key in ELEMENT_IDS):
        raise ValueError('Five configured square element themes are required')
    questions = {question_text(cfg, key) for key in ELEMENT_IDS}
    if questions != {'Mùi hương nào phù hợp với bản mệnh của bạn?'}:
        raise ValueError('All five real elements must use the supplied shared question')
    try:
        start, deadline = (datetime.fromisoformat(spec[key]) for key in ('release_at', 'release_deadline'))
    except (KeyError, TypeError, ValueError) as exc:
        raise ValueError('Explicit release_at and release_deadline timestamps are required') from exc
    if start.tzinfo is None or deadline.tzinfo is None or not timedelta(0) < deadline-start <= timedelta(days=7):
        raise ValueError('Early library release requires a finite aware window of at most seven days')
    if spec.get('source_scope') != 'all_google_sheet_products':
        raise ValueError('Element matching must review all Google Sheet perfumes')
    candidate_ids = element_batch_candidate_ids(spec, root)
    selected_ids = {pid for ids in selections.values() for pid in ids}
    if not selected_ids <= candidate_ids:
        raise ValueError('Every selection must be bound to the full-sheet candidate review')
    return digest(spec)


def batch_library_ready(live, product_ids):
    """Preserve the full-sheet reconciliation gate, including unselected jobs."""
    if live.get('status') != 'checked' or live.get('issues') or live.get('missing_catalog_jobs'):
        return False
    available = {entry['product_id'] for entry in live.get('files', []) if entry.get('status') == 'current'}
    return set(product_ids) <= available


def _element_early_authorization(spec, binding):
    authorization = spec['authorization']
    return {'source':authorization['source'], 'instruction':authorization['instruction'],
            'scope':'This explicit five-element library batch only', 'authorization_id':authorization['id'],
            'batch_binding':binding, 'release_at':spec['release_at'], 'deadline':spec['release_deadline'],
            'note':'Available for library use after exact-file QA; no Sheet posting date or Facebook publication is assigned.'}


def create_element_batch(spec, root=ROOT, now=None):
    """Persist all five source-bound plans atomically; never render or upload here."""
    import copy
    cfg, catalog, ledger = load(root)
    if not cfg.get('enabled'):
        return {'status':'disabled'}
    binding = checked_element_batch_spec(spec, cfg, root)
    batches = ledger.get('explicit_element_batches', [])
    if batches:
        if len(batches) != 1 or batches[0]['id'] != spec['batch_id'] or batches[0]['binding'] != binding:
            raise ValueError('This one-time five-element request already has a persisted batch; reconcile it rather than creating another')
        plans = [p for p in ledger['plans'] if p.get('explicit_batch', {}).get('id') == spec['batch_id']]
        for plan in plans: validate_element_batch_plan(plan, ledger, cfg, root)
        return {'status':'existing', 'batch_id':spec['batch_id'], 'plans':plans}
    good, pending = inventory(catalog, cfg, root)
    by_id = {product['id']:product for product in good}
    selections = spec['selections']
    selected_ids = {pid for ids in selections.values() for pid in ids}
    if not selected_ids <= set(by_id):
        return {'status':'waiting_for_catalog', 'missing_product_ids':sorted(selected_ids-set(by_id)), 'pending':pending}
    for element, ids in selections.items():
        products = [by_id[pid] for pid in ids]
        if any(element not in product['categories'] for product in products):
            raise ValueError('Every selected perfume needs sourced editorial-fit membership for '+element)
        if len({fragrance_identity(product) for product in products}) != 8:
            raise ValueError('Eight distinct perfumes required; bottle sizes cannot fill multiple slots')
        checked_moods({'category':element, 'center_mode':cfg['categories'][element].get('center_mode', 'collage'),
                       'mood_images':cfg['categories'][element].get('mood_images', [])}, root)
    import bottle_library
    candidate_ids = element_batch_candidate_ids(spec, root)
    ready_bottles, pending_bottles = bottle_library.inventory(catalog, cfg, root)
    missing_bottles = candidate_ids-{product['id'] for product in ready_bottles}
    if missing_bottles:
        return {'status':'waiting_for_all_sheet_bottles', 'missing_product_ids':sorted(missing_bottles), 'pending':pending_bottles}
    live = bottle_library.planning_inventory(root)
    if not batch_library_ready(live, candidate_ids):
        return {'status':'waiting_for_library_reconciliation', 'inventory':live,
                'missing_current_product_ids':sorted(candidate_ids-{e.get('product_id') for e in live.get('files', []) if e.get('status') == 'current'})}
    now = now or datetime.now(ZoneInfo('Asia/Ho_Chi_Minh'))
    if now > datetime.fromisoformat(spec['release_deadline']):
        raise ValueError('Explicit library release window has expired')
    created_on = now.astimezone(ZoneInfo('Asia/Ho_Chi_Minh')).date()
    week = (created_on-timedelta(days=created_on.weekday())).isoformat()
    plan_ids = [spec['batch_id']+'-'+element for element in ELEMENT_IDS]
    if any(plan['id'] in plan_ids for plan in ledger['plans']):
        raise ValueError('An unbound batch plan ID already exists')
    plans = []
    for element, plan_id in zip(ELEMENT_IDS, plan_ids):
        products = [by_id[pid] for pid in selections[element]]
        plan = {'id':plan_id, 'week':week, 'created_on':created_on.isoformat(), 'created_at':now.isoformat(),
                'layout':'ring', 'purpose':'library_use_only', 'posting_date_status':'not_scheduled', 'category':element,
                'cadence_scope':ELEMENT_BATCH_CADENCE, 'quota_basis':'one explicitly requested batch; excluded from weekly/monthly scheduled production quotas',
                'question':question_text(cfg, element), 'status':'planned', 'design_binding':design_binding(cfg, element, 'ring'),
                'center_mode':cfg['categories'][element].get('center_mode', 'collage'), 'mood_images':cfg['categories'][element].get('mood_images', []),
                'product_ids':selections[element], 'products':products, 'catalog_binding':digest(products), 'profiles':['square'],
                'release_at':spec['release_at'], 'deadline':spec['release_deadline'],
                'selection_basis':'Exact source-backed selections after reviewing all Google Sheet perfumes; no availability-only candidate restriction',
                'explicit_batch':{'id':spec['batch_id'], 'binding':binding},
                'early_release_authorization':_element_early_authorization(spec, binding), 'exports':[]}
        plans.append(copy.deepcopy(plan))
    ledger.setdefault('explicit_element_batches', []).append({'id':spec['batch_id'], 'binding':binding,
            'spec':copy.deepcopy(spec), 'plan_ids':plan_ids, 'created_on':created_on.isoformat(), 'created_at':now.isoformat()})
    ledger['plans'].extend(plans)
    write_json(root/cfg['ledger'], ledger)
    return {'status':'planned', 'batch_id':spec['batch_id'], 'plans':plans}


def validate_element_batch_plan(plan, ledger, cfg, root=ROOT):
    """Recheck exact batch scope, selection, evidence and early-release authorization."""
    marker = plan.get('explicit_batch', {})
    batches = ledger.get('explicit_element_batches', [])
    if len(batches) != 1 or batches[0].get('id') != marker.get('id'):
        raise ValueError('One persisted explicit five-element batch is required')
    batch = batches[0]; spec = batch['spec']
    binding = checked_element_batch_spec(spec, cfg, root)
    expected_ids = [spec['batch_id']+'-'+element for element in ELEMENT_IDS]
    members = [p for p in ledger['plans'] if p.get('explicit_batch', {}).get('id') == batch['id']]
    if (batch.get('binding') != binding or marker.get('binding') != binding or batch.get('plan_ids') != expected_ids
            or plan.get('id') not in expected_ids or len(members) != 5 or {p['id'] for p in members} != set(expected_ids)):
        raise ValueError('The exact five-element batch scope or binding changed')
    for member in [*members, plan]:
        element = member['category']
        validate_selection_revision(member, spec['selections'].get(element, []))
        if (element not in ELEMENT_IDS or member['id'] != spec['batch_id']+'-'+element
                or member.get('status') == 'cancelled'
                or member.get('explicit_batch') != {'id':batch['id'], 'binding':binding}
                or member.get('cadence_scope') != ELEMENT_BATCH_CADENCE or member.get('purpose') != 'library_use_only'
                or member.get('posting_date_status') != 'not_scheduled' or 'posting_date' in member
                or member.get('created_on') != batch.get('created_on') or member.get('question') != question_text(cfg, element)
                or member.get('release_at') != spec['release_at'] or member.get('deadline') != spec['release_deadline']
                or member.get('early_release_authorization') != _element_early_authorization(spec, binding)):
            raise ValueError('Batch selection, library purpose or release authorization changed')
    return binding


def current_products(plan, catalog, cfg, root=ROOT):
    count = product_count(plan, cfg)
    if plan.get('demo_only') or len(plan['product_ids']) != count or len(set(plan['product_ids'])) != count:
        raise ValueError('Production requires the exact distinct perfume count for its layout; demo plans cannot deliver')
    if plan.get('design_binding') != design_binding(cfg, plan['category'], layout_name(plan, cfg)):
        raise ValueError('Category layout or theme changed; replan and inspect')
    by_id = {p['id']: p for p in catalog['products']}
    products = [by_id[pid] for pid in plan['product_ids']]
    if digest(products) != plan['catalog_binding']:
        raise ValueError('Selected products changed; refresh the brief and QA before proceeding')
    for product in products:
        eligible(product, cfg, root)
        if plan['category'] not in product['categories']:
            raise ValueError('Selected perfume lacks the planned theme membership')
    return products


def question_text(cfg, category):
    return cfg.get('categories', {}).get(category, {}).get('question') or cfg.get('headline')


def design_binding(cfg, category, layout=None):
    layout = layout or layout_name({}, cfg)
    return digest({'layout': cfg['layout_revision'], 'layout_kind':layout, 'layout_options':cfg.get('layout_variants', {}).get(layout, {}), 'headline': question_text(cfg, category), 'category': cfg['categories'][category], 'font': cfg.get('display_font'), 'background': cfg.get('background'), 'count': product_count({'layout':layout}, cfg), 'profiles': cfg['profiles']})


def checked_moods(plan, root=ROOT):
    moods = plan.get('mood_images', [])
    mode = plan.get('center_mode', 'collage')
    if mode not in ('collage', 'single_photo', 'symbol'):
        raise ValueError('Unknown collection centre mode')
    count = 4 if mode == 'collage' else 1
    if len(moods) != count or len({m.get('sha256') for m in moods}) != count:
        raise ValueError('Centre mode requires exactly ' + str(count) + ' distinct assets')
    for m in moods:
        centre = m.get('crop_center', [0.5, 0.5])
        if len(centre) != 2 or any(not isinstance(v, (int, float)) or not 0 <= v <= 1 for v in centre):
            raise ValueError('Photograph crop centre must contain two values between zero and one')
        path = (root / m['path']).resolve()
        if not any(path.is_relative_to((root / d).resolve()) for d in ('assets', 'outputs')) or not path.is_file() or sha(path) != m['sha256']:
            raise ValueError('Mood photograph changed or unavailable')
        if not plan.get('demo_only') and (m.get('usage_status') not in ('owned', 'licensed', 'authorized') or not m.get('source_url') or not m.get('fit_rationale')):
            raise ValueError('Production mood photographs need source, permitted use and theme-fit rationale')
    return moods


def visible_bottle_box(image):
    """Measure visible cutout content, excluding near-invisible encoder speckles.

    This only measures layout bounds; original PNG alpha and pixels stay intact.
    Eight out of 255 is a 3% opacity floor, not a glass-opacity conversion.
    """
    box=image.getchannel('A').point(lambda alpha: 255 if alpha>=8 else 0).getbbox()
    if not box:
        raise ValueError('Cutout has no visible bottle content')
    return box


def render(plan, products, cfg, root=ROOT):
    if layout_name(plan, cfg) == 'split_list':
        from collection_split import render as render_split
        if plan.get('profiles') != ['square'] or cfg.get('profiles') != ['square']:
            raise ValueError('Theme collections use square only')
        export = render_split(plan['category'], products, cfg, root, plan=plan)
        return {'exports':[export], 'logo_sha256':sha(root/'assets/brand/belle-house-logo-black-transparent.png'),
                'mood_binding':digest(checked_moods(plan, root)),
                'design_binding':design_binding(cfg, plan['category'], 'split_list'),
                'status':'demo_only' if plan.get('demo_only') else 'rendered_pending_visual_qa'}
    return render_ring(plan, products, cfg, root)


def render_ring(plan, products, cfg, root=ROOT):
    plan = {**plan, 'layout':'ring'}
    from PIL import Image, ImageDraw, ImageOps
    from compose_image_set import font, logo_image, wrap
    from collection_style import display_font, gradient_background, theme_band_style, square_geometry, cell_clearance
    if len(products) != 8 or len({p['id'] for p in products}) != 8:
        raise ValueError('Exactly eight distinct perfumes required')
    moods = checked_moods(plan, root)
    demo = plan.get('demo_only') is True
    if plan.get('profiles') != ['square'] or cfg.get('profiles') != ['square']:
        raise ValueError('Theme collections use the square format only')
    profiles = json.loads((root / 'config/export-profiles.json').read_text())['profiles']
    output = root / ('outputs/category-tests' if demo else 'outputs/category-roundups') / plan['id'] / (plan['catalog_binding'][:12] + '-' + design_binding(cfg, plan['category'], layout_name(plan, cfg))[:8])
    output.mkdir(parents=True, exist_ok=True)
    logo_path = root / 'assets/brand/belle-house-logo-black-transparent.png'
    logo = logo_image(logo_path, '#000000')
    category = cfg['categories'][plan['category']]
    exports = []
    for profile in plan['profiles']:
        w, h = profiles[profile]['size']
        image = gradient_background((w,h), category, cfg)
        draw = ImageDraw.Draw(image)
        scale = min(w, h) / 1440
        # Eight around a centre: 3 top, 2 sides, 3 bottom. Never crop the grid.
        geometry = square_geometry((w, h))
        column_centres = geometry['column_centres']
        row_baselines = geometry['row_baselines']
        cell_gap = geometry['minimum_cell_gap']
        positions = [(0,0),(0,1),(0,2),(1,0),(1,2),(2,0),(2,1),(2,2)]
        name_font, brand_font, subtitle_font = display_font(34*scale, cfg, root, 600), font(36*scale), font(22*scale)
        headline = question_text(cfg, plan['category']) or 'Bạn muốn tỏa hương như thế nào?'
        headline_font = display_font(geometry['headline_size'], cfg, root)
        headline_box = list(draw.textbbox((w/2, 75*scale), headline, font=headline_font, anchor='mm'))
        if headline_box[0] < .04*w or headline_box[2] > .96*w:
            raise ValueError('Collection headline exceeds safe width')
        draw.text((w/2, 75*scale), headline, font=headline_font, fill='#171717', anchor='mm')
        prepared=[]
        for product,(row,col) in zip(products,positions):
            cw=geometry['cell_width']
            name_lines=wrap(draw,product['name'],name_font,cw*.94)
            brand_lines=[product['brand']]  # authentic logo occupies one fixed brand row
            subtitle=product.get('subtitle','')
            subtitle_lines=wrap(draw,subtitle,subtitle_font,cw*.94) if subtitle else []
            if len(subtitle_lines)>1:
                # Standard concentration abbreviations retain the full variant
                # while avoiding unnecessary multi-line labels in compact grids.
                compact=subtitle.replace('Eau de Toilette','EDT').replace('Eau de Parfum','EDP')
                subtitle_lines=wrap(draw,compact,subtitle_font,cw*.94)
            prepared.append((product,row,col,cw,name_lines,brand_lines,subtitle_lines))
        row_name_lines={row:max(len(p[4]) for p in prepared if p[1]==row) for row in range(3)}
        row_brand_lines={row:max(len(p[5]) for p in prepared if p[1]==row) for row in range(3)}
        mx, my = geometry['artwork_bounds'][:2]
        side = geometry['artwork_bounds'][2] - mx
        cx = w / 2
        band = geometry['theme_band']
        band_h = band[3] - band[1]
        band_style=theme_band_style(image,band,category)
        draw.rectangle(band, fill=band_style['fill'])
        title = category['title_vi']
        title_font = display_font(40*scale, cfg, root, 600)
        while draw.textlength(title, font=title_font) > side*.94 and title_font.size > 10*scale:
            title_font = display_font(title_font.size-1, cfg, root, 600)
        if draw.textlength(title, font=title_font) > side*.94: raise ValueError('Theme title overflows band')
        draw.text((cx,my-band_h/2),title,font=title_font,fill=band_style['ink'],anchor='mm')
        mood_bounds=[]
        for n, mood in enumerate(moods):
            mode=plan.get('center_mode','collage')
            left=mx+(n%2)*side//2 if mode=='collage' else mx
            top=my+(n//2)*side//2 if mode=='collage' else my
            right=mx+((n%2)+1)*side//2 if mode=='collage' else mx+side
            bottom=my+((n//2)+1)*side//2 if mode=='collage' else my+side
            with Image.open(root/mood['path']) as source:
                if mode=='symbol':
                    tile=source.convert('RGBA')
                    tile=tile.crop(tile.getchannel('A').getbbox())
                    tile.thumbnail((round(side*.65),round(side*.65)),Image.Resampling.LANCZOS)
                    # One cached silhouette, recoloured consistently; never a model call.
                    ink=Image.new('RGBA',tile.size,category.get('symbol_colour','#463B36'))
                    ink.putalpha(tile.getchannel('A'));tile=ink
                else:
                    tile=ImageOps.fit(source.convert('RGBA'),(right-left,bottom-top),method=Image.Resampling.LANCZOS,centering=tuple(mood.get('crop_center',[.5,.5])))
            image.alpha_composite(tile,(left+(right-left-tile.width)//2,top+(bottom-top-tile.height)//2));mood_bounds.append([left,top,right,bottom])
        bounds = []
        for product,row,col,cw,name_lines,brand_lines,subtitle_lines in prepared:
            cx=column_centres[col];baseline=round(row_baselines[row])
            photo_h=h*.15
            with Image.open(root/product['cutout']['path']) as source:
                cutout=source.convert('RGBA');cutout=cutout.crop(visible_bottle_box(cutout))
            factor=min(w*.205/cutout.width,photo_h/cutout.height)
            if factor>1 and not demo: raise ValueError('Cutout lacks native pixels: '+product['id'])
            cutout=cutout.resize((max(1,round(cutout.width*factor)),max(1,round(cutout.height*factor))),Image.Resampling.LANCZOS)
            x,py=round(cx-cutout.width/2),baseline-cutout.height
            image.alpha_composite(cutout,(x,py))
            brand_y=baseline+10*scale
            name_y=brand_y+row_brand_lines[row]*brand_font.size*1.22
            subtitle_y=name_y+row_name_lines[row]*name_font.size*1.22
            text_boxes=[];ty=name_y
            for lines,f,colour,top in [(name_lines,name_font,'#151515',name_y),(subtitle_lines,subtitle_font,'#826045',subtitle_y)]:
                for n,line in enumerate(lines):
                    y=top+n*f.size*1.22
                    box=draw.textbbox((cx,y),line,font=f,anchor='mt');text_boxes.append(list(box))
                    if box[0]<cx-cw/2 or box[2]>cx+cw/2:raise ValueError('Text exceeds cell width')
                    draw.text((cx,y),line,font=f,fill=colour,anchor='mt');ty=max(ty,y+f.size*1.22)
            brand_receipt=brand_logos.paste(image,product['brand'],(cx-cw*.43,brand_y,cw*.86,brand_font.size*1.05),'black',root)
            text_boxes.append(brand_receipt['bounds'])
            ty=max(ty,brand_y+brand_font.size*1.22)
            cell_bottom=[band[1]-cell_gap,round(row_baselines[2])-round(h*.15)-cell_gap,.964*h][row]
            if ty>cell_bottom:raise ValueError('Text exceeds fixed row; shorten verified display strings or adjust typography globally')
            bounds.append({'brand_logo':brand_receipt,'product_id':product['id'],'row':row,'column':col,'column_center':cx,'bottle_baseline':baseline,
                           'target_height':round(photo_h),'max_width':round(w*.205),'scale_mode':'uniform-height-width-limited',
                           'bottle':[x,py,x+cutout.width,baseline],'text_boxes':text_boxes,
                           'name_y':name_y,'brand_y':brand_y,'subtitle_y':subtitle_y,
                           'cell':[cx-cw/2,baseline-photo_h,cx+cw/2,cell_bottom],
                           'text_bottom':ty,'cell_bottom':cell_bottom})
        mark=logo.copy();mark.thumbnail((round(w*.10),round(h*.04)),Image.Resampling.LANCZOS)
        image.alpha_composite(mark,(round((w-mark.width)/2),round(h*.974-mark.height/2)))
        if demo:
            draw.rectangle((0,0,w,round(25*scale)),fill='#211F1D')
            draw.text((w/2,12*scale),'LAYOUT TEST · RANDOM BOTTLES · NOT A SCENT RECOMMENDATION',font=font(15*scale),fill='white',anchor='mm')
        path=output/('selection-'+plan['category']+'-'+profile+'.png');image.convert('RGB').save(path)
        cells = [b['cell'] for b in bounds] + [geometry['center_bounds']]
        measured_gap = min(cell_clearance(a, b) for i, a in enumerate(cells) for b in cells[i+1:])
        exports.append({'profile':profile,'path':str(path.relative_to(root)),'sha256':sha(path),'size':[w,h],
                        'bounds':bounds,'mood_bounds':mood_bounds,'theme_band':band,'theme_band_style':band_style,'demo_only':demo,
                        'headline': {'text':headline,'bounds':headline_box,'font_size':headline_font.size},
                        'spacing': {'minimum_cell_gap':cell_gap,'measured_cell_gap':measured_gap,'center_bounds':geometry['center_bounds']},
                        'center_mode':plan.get('center_mode','collage'), 'display_font':cfg.get('display_font'), 'background':cfg.get('background'),
                        'typography': {'name':name_font.size,'brand':brand_font.size,'subtitle':subtitle_font.size,'theme':title_font.size}})
    for export in exports:
        validate_layout(export)
    return {'exports':exports,'logo_sha256':sha(logo_path),'mood_binding':digest(moods),
            'design_binding':design_binding(cfg,plan['category'],layout_name(plan,cfg)),'status':'demo_only' if demo else 'rendered_pending_visual_qa'}


def validate_layout(export):
    """Check fixed row/column geometry; visual QA still checks real bottle pixels."""
    if export.get('layout_kind') in {'artwork-left-perfume-list-r1','artwork-left-perfume-list-brand-first-r2'}:
        from collection_split import validate
        return validate(export)
    from collection_style import square_geometry, cell_clearance
    bounds=export['bounds'];w,h=export['size']
    heading=export.get('headline',{})
    if not heading.get('text') or not heading.get('bounds'):
        raise ValueError('Top collection headline required separately from central theme')
    if heading['bounds'][3] >= min(b['bottle'][1] for b in bounds if b['row']==0):
        raise ValueError('Headline overlaps top bottles')
    if len(bounds)!=8 or {(b['row'],b['column']) for b in bounds}!={(0,0),(0,1),(0,2),(1,0),(1,2),(2,0),(2,1),(2,2)}:
        raise ValueError('Eight-slot ring geometry required')
    for row in range(3):
        items=[b for b in bounds if b['row']==row]
        if any(len({b[k] for b in items})!=1 for k in ('bottle_baseline','name_y','brand_y')):
            raise ValueError('Bottle bottoms or label rows are misaligned')
    for b in bounds:
        x,y,right,bottom=b['bottle']
        if abs((x+right)/2-(.145,.50,.855)[b['column']]*w)>1 or bottom!=b['bottle_baseline']:
            raise ValueError('Bottle centre or bottom differs from fixed grid')
        if abs((bottom-y)-h*.15)>1 and abs((right-x)-w*.205)>1:
            raise ValueError('Bottle size differs from shared visual scale')
        if not (0<=x<right<=w and 0<=y<bottom<=h and b['text_bottom']<=b['cell_bottom']):
            raise ValueError('Bottle or text exceeds layout bounds')
        cell = b['cell']
        if any(box[0] < cell[0]-1 or box[1] < cell[1]-1 or
               box[2] > cell[2]+1 or box[3] > cell[3]+1
               for box in [b['bottle'], *b['text_boxes']]):
            raise ValueError('Bottle or labels exceed their reserved grid cell')
    geometry = square_geometry((w, h))
    spacing = export.get('spacing', {})
    centre_parts = [export['theme_band'], *export['mood_bounds']]
    centre = [min(p[0] for p in centre_parts), min(p[1] for p in centre_parts),
              max(p[2] for p in centre_parts), max(p[3] for p in centre_parts)]
    if spacing.get('minimum_cell_gap') != geometry['minimum_cell_gap'] or spacing.get('center_bounds') != centre:
        raise ValueError('Current collection spacing receipt required')
    cells = [b['cell'] for b in bounds] + [centre]
    measured_gap = min(cell_clearance(a, b) for i, a in enumerate(cells) for b in cells[i+1:])
    if measured_gap < geometry['minimum_cell_gap'] or spacing.get('measured_cell_gap') != measured_gap:
        raise ValueError('Grid cells lack the required empty gutter')


def revise_released(plan, products, cfg, reason, root=ROOT):
    """Explicit layout revision, retaining identity, release history and exposure count."""
    import copy
    if plan.get('status') != 'released' or not plan.get('released_at') or not reason.strip():
        raise ValueError('Only a released collection with an explicit revision reason can be revised')
    if [p['id'] for p in products] != plan['product_ids']:
        raise ValueError('Layout revisions cannot change perfume selection')
    if plan.get('question') != question_text(cfg, plan['category']):
        raise ValueError('A question/destination change requires separate route reconciliation')
    previous = {k:copy.deepcopy(v) for k,v in plan.items() if k != 'revision_history'}
    # The same presentations may acquire new source/membership evidence. Bind
    # the revision to that current evidence and require new QA below.
    plan.update(products=copy.deepcopy(products), catalog_binding=digest(products))
    result = render(plan, products, cfg, root)
    plan.setdefault('revision_history', []).append(previous)
    plan.update(result, revision_of_release=previous['released_at'], revision_authorization='explicit_user_revision', revision_reason=reason)
    plan.pop('qa', None)
    return plan


def adopt_split(plan, catalog, cfg, reason, root=ROOT):
    """Explicitly migrate a released ring to six, preserving IDs and exposure."""
    import copy
    if plan.get('layout') == 'split_list':
        return plan
    if plan.get('status') != 'released' or not plan.get('released_at') or not reason.strip():
        raise ValueError('Adoption requires a released collection and explicit revision reason')
    if len(plan['product_ids']) != 8:
        raise ValueError('Only an eight-perfume original may use this migration')
    if plan.get('question') != question_text(cfg, plan['category']):
        raise ValueError('Question destination must remain unchanged')
    previous = {k:copy.deepcopy(v) for k,v in plan.items() if k != 'revision_history'}
    original = list(plan['product_ids'])
    # Preserve the established ordering and six source-backed selections. Never
    # fill from convenient new bottles or change prior release/exposure history.
    selected = original[:6]
    by_id = {p['id']:p for p in catalog['products']}
    products = [by_id[pid] for pid in selected]
    for product in products:
        eligible(product, cfg, root)
        if plan['category'] not in product['categories']:
            raise ValueError('Selected perfume lacks the source-backed theme match')
    candidate=copy.deepcopy(plan)
    candidate.setdefault('revision_history', []).append(previous)
    candidate.update(layout='split_list',product_ids=selected,products=copy.deepcopy(products),
            catalog_binding=digest(products),counted_product_ids=plan.get('counted_product_ids',original),
            layout_selection_revision={'authorization':'quentin-2026-09-29-adopt-six-split-default',
                'original_product_ids':original,'selected_product_ids':selected,
                'basis':'Keep first six in existing source-backed order; preserve all original exposure counts.'})
    # A single original scene is better suited to the tall art column than the
    # old four-quadrant floral collage. All original assets remain in history.
    if candidate.get('center_mode','collage') == 'collage':
        candidate.update(center_mode='single_photo',mood_images=candidate['mood_images'][:1])
    result=render(candidate,products,cfg,root)
    candidate.update(result,revision_of_release=previous['released_at'],
            revision_authorization='explicit_user_revision',revision_reason=reason)
    candidate.pop('qa',None)
    validate_selection_revision(candidate,original)
    plan.clear();plan.update(candidate)
    return plan


def adopt_logo_slot(plan, revision, cfg):
    """Mark an unreleased split plan for the stacked-lockup logo slot before rerendering.

    Selection, seed, moods and release timing stay; the superseded render and its QA
    verdict move to render_history, and the new render gets its own folder.
    """
    from collection_split import LOGO_SLOT_REVISION
    if revision != LOGO_SLOT_REVISION or layout_name(plan, cfg) != 'split_list':
        raise ValueError('The logo slot revision applies to split-list collections only')
    if plan.get('status') == 'released' or plan.get('released_at'):
        raise ValueError('Preserve delivered history; do not rerender a released plan')
    if plan.get('logo_slot_revision') not in (None, revision):
        raise ValueError('Plan already carries a different logo slot revision')
    if plan.get('logo_slot_revision') != revision:
        plan.setdefault('render_history', []).append({k: plan[k] for k in
            ('status', 'exports', 'logo_sha256', 'mood_binding', 'design_binding', 'qa') if k in plan})
        plan['logo_slot_revision'] = revision
    return plan


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest='command', required=True)
    sub.add_parser('inventory')
    p = sub.add_parser('plan'); p.add_argument('--posting-date', required=True)
    p = sub.add_parser('plan-elements'); p.add_argument('--spec', required=True)
    p = sub.add_parser('render'); p.add_argument('id')
    p.add_argument('--logo-slot-revision', choices=['split-list-stacked-lockup-r1'],
                   help='Opt this unreleased split plan into the stacked-lockup logo slot; keeps the prior render in render_history')
    p = sub.add_parser('moods'); p.add_argument('id'); p.add_argument('--spec', required=True)
    p = sub.add_parser('cancel'); p.add_argument('id'); p.add_argument('--reason', required=True)
    p = sub.add_parser('adopt-split'); p.add_argument('--reason', required=True)
    p = sub.add_parser('revise'); p.add_argument('id'); p.add_argument('--reason', required=True)
    args = parser.parse_args()
    with locked():
        cfg, catalog, ledger = load()
        if args.command == 'inventory':
            good, pending = inventory(catalog, cfg)
            result = {'eligible': [p['id'] for p in good], 'pending': pending, 'categories': {c: sum(c in p['categories'] for p in good) for c in cfg['categories']}}
        elif args.command == 'plan':
            result = create_plan(args.posting_date)
        elif args.command == 'adopt-split':
            for plan in ledger['plans']:
                if plan.get('status') == 'released': adopt_split(plan,catalog,cfg,args.reason)
            write_json(ROOT/cfg['ledger'],ledger)
            result={'migrated':[p['id'] for p in ledger['plans'] if p.get('layout')=='split_list'], 'qa':'pending visual inspection'}
        elif args.command == 'plan-elements':
            result = create_element_batch(json.loads(Path(args.spec).read_text()))
        else:
            plan = next(p for p in ledger['plans'] if p['id'] == args.id)
            if args.command == 'revise':
                products = [next(p for p in catalog['products'] if p['id']==pid) for pid in plan['product_ids']]
                for product in products: eligible(product, cfg)
                revise_released(plan, products, cfg, args.reason)
                write_json(ROOT / cfg['ledger'], ledger)
                print(json.dumps(plan, ensure_ascii=False, indent=2))
                return
            if plan['status'] == 'released':
                raise ValueError('Preserve delivered history; do not cancel or overwrite a released plan')
            from dashboard import Store
            with Store().connect() as c:
                if c.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='desktop_transfers'").fetchone():
                    if c.execute('SELECT 1 FROM desktop_transfers WHERE job=?', (plan['id'],)).fetchone():
                        raise ValueError('Roundup has transfer history; reconcile partial delivery before cancellation or rerendering')
            if args.command == 'cancel':
                plan.update(status='cancelled', cancellation_reason=args.reason)
            elif args.command == 'moods':
                current_products(plan, catalog, cfg)
                candidate = {**plan, 'mood_images': json.loads(Path(args.spec).read_text())}
                checked_moods(candidate)
                plan.update(mood_images=candidate['mood_images'], status='planned', exports=[])
                plan.pop('qa', None)
                plan.pop('mood_binding', None)
            else:
                products = current_products(plan, catalog, cfg)
                if args.logo_slot_revision:
                    adopt_logo_slot(plan, args.logo_slot_revision, cfg)
                plan.update(render(plan, products, cfg))
                plan.pop('qa', None)
            write_json(ROOT / cfg['ledger'], ledger)
            result = plan
        print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == '__main__':
    main()

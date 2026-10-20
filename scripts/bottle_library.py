"""Inventory the reusable bottle library without model calls or connector writes.

Unknown Drive files are research candidates, never automatic product truth.
"""
import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import unicodedata
import scent_categories as sc
from product_types import product_type


def identity(product):
    if product_type(product) == 'handbag':
        facts = product.get('identity', {})
        if not isinstance(facts, dict) or any(not isinstance(facts.get(k), dict) for k in ('brand', 'model', 'variant', 'size', 'material', 'color', 'hardware', 'straps', 'handles')):
            raise ValueError('Exact structured handbag identity required')
        return 'handbag|' + '|'.join(' '.join(unicodedata.normalize('NFKC', str(facts[k].get('value', ''))).casefold().split()) for k in ('brand', 'model', 'variant', 'size', 'material', 'color', 'hardware', 'straps', 'handles'))
    if product_type(product) == 'jewelry':
        from product_types import JEWELRY_IDENTITY_FIELDS
        facts = product.get('identity', {})
        if not isinstance(facts, dict) or any(not isinstance(facts.get(k), dict) for k in JEWELRY_IDENTITY_FIELDS):
            raise ValueError('Exact structured jewelry identity required')
        return 'jewelry|' + '|'.join(' '.join(unicodedata.normalize('NFKC', str(facts[k].get('value', ''))).casefold().split()) for k in JEWELRY_IDENTITY_FIELDS)
    # Explicit presentation keys prevent aliases of the same bottle being delivered twice.
    value = product.get('presentation_key') or '|'.join(str(product.get(k, '')) for k in ('brand', 'name', 'subtitle', 'size'))
    return ' '.join(unicodedata.normalize('NFKC', value).casefold().split())


def inventory(catalog, cfg, root=sc.ROOT):
    seen, ids, ready, pending = {}, set(), [], []
    for p in catalog['products']:
        if product_type(p) in ('handbag', 'jewelry'):
            continue
        key = identity(p)
        if p['id'] in ids or key in seen:
            raise ValueError('Duplicate exact bottle presentation: ' + p['id'])
        ids.add(p['id']); seen[key] = p['id']
        try:
            sc.bottle_ready(p, cfg, root)
            ready.append(p)
        except (OSError, ValueError) as exc:
            pending.append({'id': p['id'], 'reason': str(exc)})
    return ready, pending


def filename(product):
    from celebrity_library import component
    return component(' - '.join(str(product[k]) for k in ('brand', 'name', 'subtitle', 'size') if product.get(k))) + '.png'


def coverage(catalog, root=sc.ROOT, intake=None):
    """Jobs/intake entries without an exact catalog presentation.

    `intake` overrides the saved full-schedule intake (in-memory adoption checks)."""
    covered = {j for p in catalog['products'] for j in p.get('production_jobs', [])}
    missing = []
    for path in sorted((root / 'data/state/reviews').glob('*.json')):
        d = json.loads(path.read_text())
        # A scheduled collection reuses catalog bottles; it is not a new perfume.
        assets=d.get('assets', [])
        if d.get('product_type') in ('handbag', 'jewelry'):
            continue
        if d.get('collection_reuse', {}).get('kind')=='five-elements' and assets and all(a.get('role','').startswith('collection-') for a in assets):
            continue
        if any(a.get('production_candidate') for a in d.get('assets', [])) and path.stem not in covered:
            missing.append({'job': path.stem, 'product': d.get('product_name'), 'source_url': d.get('official_url'), 'action': 'Match an existing exact presentation or prepare and inspect a new cutout before intake is complete'})
    historical = root / 'data/state/past-perfumes-schedule-intake.json'
    if historical.exists():
        known_missing = {entry['job'] for entry in missing}
        for job in json.loads(historical.read_text()).get('jobs', []):
            if job['id'] not in covered and job['id'] not in known_missing:
                missing.append({'job': job['id'], 'product': job.get('product'),
                                'action': 'Historical Posting Schedule entry still needs an exact reusable bottle or a persisted editorial resolution'})
    # Coverage is per exact product, not only per posting job: a single row can
    # mention several perfumes. Future dates are part of the reusable library.
    full = root / 'data/state/full-perfumes-schedule-intake.json'
    if intake is None and full.exists():
        intake = json.loads(full.read_text())
    if intake is not None:
        products = {p['id']: p for p in catalog['products']}
        # Adopted source supplements add current-source products without refreshing
        # the global inventory; they are checked exactly like its own products.
        supplemented = [p for s in intake.get('source_supplements', []) for p in s.get('products', [])]
        for entry in [*intake.get('products', []), *supplemented]:
            product_id = entry.get('resolved_product_id') or entry.get('existing_match_id')
            if product_id not in products:
                missing.append({'job': 'intake:' + entry['intake_key'],
                                'product': entry.get('name'),
                                'source_references': entry.get('source_references', []),
                                'action': 'Full Posting Schedule perfume needs its exact resolved catalog presentation'})
        for entry in intake.get('unresolved_source_entries', []):
            if entry.get('resolved_product_id') not in products:
                missing.append({'job': 'unresolved:' + str(entry.get('source_row', entry.get('raw_product_topic', 'unknown'))),
                                'product': entry,
                                'action': 'Persist a source-bound editorial resolution for the ambiguous schedule label'})
    return missing


def drive_inventory(store, config, target, catalog, persist=True):
    """Read every direct child via Drive desktop; bind actual IDs, hashes and receipts."""
    import desktop_delivery as desktop
    folder, folder_id = target
    entries, issues, known = [], [], {}
    current_hashes = {p['id']: p.get('cutout', {}).get('sha256') for p in catalog['products']}
    with store.connect() as c:
        for row in c.execute("SELECT t.body FROM desktop_slots s JOIN desktop_transfers t ON t.id=s.transfer_id WHERE s.slot='library:bottle'"):
            body = json.loads(row['body']); known[body['destination']] = body
    for path in sorted(folder.iterdir()):
        if path.name.startswith('.'):
            continue
        if path.is_symlink() or not path.is_file() or path.suffix.lower() != '.png':
            issues.append({'name': path.name, 'status': 'unrecognized_entry'}); continue
        digest = desktop.sha(path)
        try: remote_id = desktop.drive_id(path)
        except OSError: remote_id = None
        previous = known.get(str(path))
        product_id = previous['job'].removeprefix('cutout:') if previous else None
        status = ('current' if previous and previous['sha256'] == digest and previous.get('remote_id') == remote_id and remote_id else 'pending_reconciliation')
        if status == 'current' and current_hashes.get(product_id) != digest:
            status = 'awaiting_current_revision'
        entry = {'name': path.name, 'id': remote_id, 'sha256': digest, 'bytes': path.stat().st_size, 'status': status, 'product_id': previous['job'].removeprefix('cutout:') if previous else None}
        entries.append(entry)
        if status == 'pending_reconciliation': issues.append(entry)
    result = {'checked_at': datetime.now(timezone.utc).isoformat(), 'folder_id': folder_id, 'files': entries, 'issues': issues, 'missing_catalog_jobs': coverage(catalog, store.root), 'status': 'checked', 'source': 'personal Google Drive desktop inventory; not remote content readback'}
    if persist:
        sc.write_json(store.root / 'data/state/bottle-library-inventory.json', result)
    return result


def main():
    parser = argparse.ArgumentParser(); parser.add_argument('command', choices=['inventory'])
    parser.parse_args()
    from dashboard import Store
    import celebrity_library
    import desktop_delivery as desktop
    import drive_delivery as dd
    store = Store(sc.ROOT)
    config = store.inputs()[1]
    cfg, catalog, ledger = sc.load()
    good, pending = inventory(catalog, cfg)
    result = {'ready': [p['id'] for p in good], 'pending': pending, 'missing_catalog_jobs': coverage(catalog)}
    root, _ = desktop.config_paths(config)
    try:
        target = celebrity_library.ensure_folder(store, root, dd.ROOT_ID, cfg['library_folder'], dry_run=True)
        result['drive'] = drive_inventory(store, config, target, catalog) if target else {'status': 'waiting_for_folder_identity'}
    except (OSError, ValueError) as exc:
        result['drive'] = {'status': 'read_failed_last_good_preserved', 'reason': str(exc)}
    result['category_readiness'] = {key: sum(key in p.get('categories', {}) for p in good) for key in cfg['categories']}
    result['eligible_categories'] = [k for k, n in result['category_readiness'].items() if n >= 8]
    print(json.dumps(result, ensure_ascii=False, indent=2))


def planning_inventory(root=sc.ROOT):
    from dashboard import Store
    import celebrity_library
    import desktop_delivery as desktop
    import drive_delivery as dd
    store = Store(root); config = store.inputs()[1]
    cfg, catalog, _ = sc.load(root)
    base, _ = desktop.config_paths(config)
    try:
        target = celebrity_library.ensure_folder(store, base, dd.ROOT_ID, cfg['library_folder'], dry_run=True)
        return drive_inventory(store, config, target, catalog) if target else {'status': 'waiting_for_folder_identity'}
    except (ValueError, OSError) as exc:
        return {'status': 'read_failed_last_good_preserved', 'reason': str(exc)}


if __name__ == '__main__': main()

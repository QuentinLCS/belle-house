#!/usr/bin/env python3
"""Read-only exact product inventory; handbag research readiness is not image approval."""
import argparse
import json
from pathlib import Path
from product_types import product_type, validate_product_identity
from bottle_library import identity


def inventory(catalog, root):
    seen, ids, ready, pending = set(), set(), [], []
    for product in catalog['products']:
        if product_type(product) not in ('handbag', 'jewelry'):
            continue
        try:
            validate_product_identity(product, root)
            key = identity(product)
        except (OSError, ValueError) as exc:
            pending.append({'id': product.get('id'), 'reason': str(exc)})
            continue
        if not product.get('id') or product['id'] in ids or key in seen:
            raise ValueError('Duplicate or missing exact handbag catalog identity')
        ids.add(product['id']); seen.add(key)
        try:
            validate_product_identity(product, root)
            ready.append(product)
        except (OSError, ValueError) as exc:
            pending.append({'id': product['id'], 'reason': str(exc)})
    return ready, pending


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('catalog', type=Path)
    parser.add_argument('--root', type=Path, default=Path(__file__).resolve().parents[1])
    args = parser.parse_args()
    catalog = json.loads(args.catalog.read_text())
    ready, pending = inventory(catalog, args.root)
    categories = sorted({product_type(p) for p in catalog['products']} & {'handbag','jewelry'})
    category = categories[0] if len(categories) == 1 else ('mixed_products' if categories else 'handbag')
    print(json.dumps({'product_type': category, 'reference_ready': [p['id'] for p in ready],
                      'pending': pending, 'delivery_approved': False}, indent=2))


if __name__ == '__main__':
    main()

"""Bind scheduled copies to current released collections; never count a new release."""
from pathlib import Path
import hashlib  # noqa: F401
import delivered_bytes

ELEMENTS = ('metal', 'wood', 'water', 'fire', 'earth')
LABELS = dict(zip(ELEMENTS, ('KIM', 'MỘC', 'THỦY', 'HỎA', 'THỔ')))
ROLES = {'collection-' + name: LABELS[name] for name in ELEMENTS}


def validate(root, job, evidence):
    import scent_categories
    import category_delivery
    spec = evidence.get('collection_reuse', {})
    if spec.get('source_revision') != job['brief_revision']:
        raise ValueError('Collection schedule source changed')
    if spec.get('kind') != 'five-elements' or set(spec.get('plans', {})) != set(ELEMENTS):
        raise ValueError('Five exact element plans required')
    cfg, catalog, ledger = scent_categories.load(root)
    for element in ELEMENTS:
        binding = spec['plans'][element]
        matches = [p for p in ledger['plans'] if p['id'] == binding.get('id')]
        if len(matches) != 1 or matches[0].get('status') != 'released':
            raise ValueError('Reuse requires an already released production collection')
        plan = matches[0]
        if plan['category'] != 'element-' + element:
            raise ValueError('Element and collection differ')
        category_delivery.family_ready(plan, catalog, cfg, root)
        exports = plan.get('exports', [])
        if len(exports) != 1 or exports[0].get('profile') != 'square':
            raise ValueError('Exactly one current square per element required')
        export = exports[0]
        assets = [a for a in evidence.get('assets', []) if a.get('role') == 'collection-' + element]
        if len(assets) != 1 or any(assets[0].get(k) != export.get(k) for k in ('path', 'sha256')):
            raise ValueError('Scheduled copy differs from the current collection')
        if binding.get('sha256') != export['sha256'] or delivered_bytes.sha256(root, Path(root)/export['path']) != export['sha256']:
            raise ValueError('Collection bytes changed')
    return list(ROLES)

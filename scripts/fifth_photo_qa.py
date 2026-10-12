"""Observed exact-byte box-free fifth-photo review; no historical four-photo changes."""
from datetime import datetime
import image_qa

REVISION = 'fifth-box-free-r1'


def required(asset):
    return image_qa.source_photo_role(asset) == 'studio_fifth'


def evaluate(job, asset, context, master_sha256, review):
    gate = {'ok': False, 'sha256': (asset.get('file') or {}).get('sha256'),
            'context': context, 'master_sha256': master_sha256, 'issues': []}
    try:
        if not master_sha256 or asset.get('master_sha256') != master_sha256:
            raise ValueError('Fifth derivative master differs from the selected fifth')
        if not isinstance(review, dict) or any(review.get(k) != v for k,v in
            {'revision': REVISION, 'job': job['id'], 'context': context,
             'master_sha256': master_sha256, 'independent_review': True,
             'outcome': 'pass', 'packaging_visible': False}.items()):
            raise ValueError('Current independent box-free fifth review required')
        if not review.get('reviewer') or datetime.fromisoformat(review.get('checked_at','')).tzinfo is None:
            raise ValueError('Fifth reviewer identity and aware timestamp required')
        observed = review.get('observed') or {}
        for key in ('native', 'mobile', 'studio_diversity'):
            if not isinstance(observed.get(key),str) or len(observed[key].strip()) < 30:
                raise ValueError('Describe observed fifth '+key)
    except (ValueError, TypeError, KeyError) as exc:
        gate['issues'].append(str(exc))
    gate['ok'] = not gate['issues']
    return gate


def release_ready(asset, context):
    if not required(asset):
        return True
    gate = asset.get('fifth_photo_gate') or {}
    return (gate.get('ok') is True and gate.get('context') == context
            and bool((asset.get('file') or {}).get('sha256'))
            and gate.get('sha256') == asset['file']['sha256']
            and gate.get('master_sha256') == asset.get('master_sha256'))

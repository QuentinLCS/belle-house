"""Pure approved-name planner: creates no folders and performs no network operations."""
from datetime import date, timedelta
import json
import sys
MONTHS = ('January February March April May June July August September October November December').split()
DAYS = 'Monday Tuesday Wednesday Thursday Friday Saturday Sunday'.split()
SLOTS = ('morning', 'midday', 'evening')
def perfume_folder_name(job, product_name):
    slot=str(job.get('slot','')).lower()
    if slot not in {'morning','midday','evening'}:
        raise ValueError('Verified morning/midday/evening posting slot required')
    name=' '.join(str(product_name or '').split())
    if not name or any(c in name for c in '/\\\x00'):
        raise ValueError('Resolved perfume name required without path separators')
    day=date.fromisoformat(job['date'])
    return f'{SLOTS.index(slot)+1:02d} - {slot.title()} - {name} - {day:%d-%m-%Y}'

def resolve_route(routes, job, cfg, *, editorial=None, carousel=None):
    if carousel is not None:
        # source-product-carousel-r1: only after require_carousel; exact job key and binding, never a fallback.
        # A companion carousel (r144 proposal) reads its own route key; the job's product route stays untouched.
        route=routes.get(carousel.get('route_key',job['id']))
        ok=(editorial is None and isinstance(route,dict) and route.get('level')=='source_carousel'
            and route.get('job')==job['id']==carousel.get('job')
            and isinstance(carousel.get('binding_sha256'),str)
            and route.get('binding_sha256')==carousel['binding_sha256'])
        return route if ok else None
    if editorial is not None:
        # AGENTS r126: only after require_editorial; exact job key and binding, never a fallback.
        route=routes.get(job['id'])
        ok=(isinstance(route,dict) and route.get('level')=='source_editorial'
            and route.get('job')==job['id']==editorial.get('job')
            and isinstance(editorial.get('binding_sha256'),str)
            and route.get('binding_sha256')==editorial['binding_sha256'])
        return route if ok else None
    route=routes.get(job['id'])
    if job.get('product_type') in ('handbag', 'jewelry'):
        return route if route and route.get('level') == 'product' and route.get('product_type') == job['product_type'] else None
    if job.get('parent_job_id') or cfg.get('folder_policy',{}).get('per_perfume'):
        return route if route and route.get('level')=='perfume' else None
    candidate=route or routes.get(job['date'])
    return None if isinstance(candidate,dict) and candidate.get('level') in ('source_editorial','source_carousel') else candidate

def product_folder_name(job, product_name):
    """Category leaf display only; canonical identity remains unchanged."""
    if job.get('product_type') not in ('handbag','jewelry'):
        return perfume_folder_name(job, product_name)
    name=' '.join(str(product_name or '').split())
    if not name or '\x00' in name:raise ValueError('Resolved product name required')
    name=' '.join(name.replace('/', ' - ').replace('\\', ' - ').split())
    if job.get('slot')=='extra-reel':
        day=date.fromisoformat(job['date'])
        return f'04 - Extra Reel - {name} - {day:%d-%m-%Y}'
    return perfume_folder_name(job,name)

def folder_names(day):
    monday = day - timedelta(days=day.weekday())
    sunday = monday + timedelta(days=6)
    return ['Facebook Posts', f'{monday.year}-{monday.month:02d} - {MONTHS[monday.month-1]} {monday.year}',
            f'{monday:%d-%m-%Y} to {sunday:%d-%m-%Y}', f'{day.weekday()+1:02d} - {DAYS[day.weekday()]} {day:%d-%m-%Y}']

def match_day_folder(day, parent_id, folders, known_id=None):
    """Match current Drive metadata under a verified week ID, without aliases.

    Caller must verify the week belongs to the requested Monday's month/year.
    A known folder with a different name needs reconciliation, not a duplicate.
    Missing/ambiguous folders are errors; this helper never creates or renames.
    """
    if not parent_id:
        raise ValueError('Verified week folder ID required')
    expected = folder_names(day)[-1]
    def valid(item):
        return (item.get('name', item.get('title')) == expected
                and item.get('mimeType', item.get('mime_type')) == 'application/vnd.google-apps.folder'
                and parent_id in (item.get('parents', item.get('parent_ids')) or [])
                and not item.get('trashed'))
    if known_id:
        known = [item for item in folders if item.get('id') == known_id]
        if len(known) != 1 or not valid(known[0]):
            raise ValueError('Saved folder must be reconciled with the current exact name and parent; do not create a duplicate')
    matches = [item for item in folders if valid(item)]
    if len(matches) != 1:
        raise ValueError(f'Expected one folder named {expected!r} under the verified week; found {len(matches)}')
    return matches[0]
if __name__ == '__main__':
    print(json.dumps(folder_names(date.fromisoformat(sys.argv[1])), indent=2))

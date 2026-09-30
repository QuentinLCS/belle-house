"""Calendar policy only; no network operations or spending."""
from datetime import date, timedelta


def target_week(as_of: date) -> date:
    """First Monday at least seven calendar days after the local planning date."""
    earliest = as_of + timedelta(days=7)
    return earliest + timedelta(days=(-earliest.weekday()) % 7)


def batch_key(file_id: str, monday: date) -> str:
    if monday.weekday() != 0:
        raise ValueError('Production week must start on Monday')
    return f'{file_id}:{monday.isoformat()}'


def selected_week(as_of: date, exceptions=()):
    """Explicit, date-bounded user exceptions affect intake timing only."""
    active = []
    for exception in exceptions:
        if exception.get('status') != 'approved' or exception.get('scope') != 'planning_buffer_only':
            continue
        start = date.fromisoformat(exception['week_start'])
        if start.weekday() != 0 or not exception.get('authorization'):
            raise ValueError('Exception requires Monday and explicit user authorization')
        approved = date.fromisoformat(exception['approved_on'])
        expires = date.fromisoformat(exception['expires_on'])
        if expires != start + timedelta(days=6):
            raise ValueError('Exception must expire at the end of its named week')
        if approved <= as_of <= expires:
            active.append((start, exception['id']))
    if len(active) > 1:
        raise ValueError('Multiple active exceptions: choose an explicit batch')
    return active[0] if active else (target_week(as_of), None)


def select_daily_videos(candidates, allowance_usd, saved=()):
    """Pure intake planner: one perfume/day, stable saved choices, no spending.

    Candidates carry source_revision, source_ready, motion_useful, estimate_usd,
    format and source-backed explicit_priority/boosted booleans. Missing evidence
    leaves a still story. Caller persists results locally; this is not a worker.
    """
    from decimal import Decimal
    budget = Decimal(str(allowance_usd))
    if not budget.is_finite() or budget < 0:
        raise ValueError('A finite non-negative remaining planned allowance is required')
    by_id = {x['id']: x for x in candidates}
    if len(by_id) != len(candidates):
        raise ValueError('Duplicate posting slot')
    result = {x['id']: {'id': x['id'], 'date': x['date'], 'source_revision': x['source_revision'],
                        'format': 'still', 'reason': 'Still story; no video allocation'} for x in candidates}
    occupied = set()

    def allocate(x, reason):
        nonlocal budget
        day = date.fromisoformat(x['date'])
        if day in occupied:
            raise ValueError('More than one selected perfume on a posting day')
        cost = Decimal(str(x['estimate_usd']))
        if not cost.is_finite() or cost <= 0:
            raise ValueError('A finite positive full-request estimate is required')
        if x.get('format') not in {'short', 'feature'}:
            raise ValueError('Explicit short or feature format required')
        if cost > budget:
            return False
        budget -= cost
        occupied.add(day)
        result[x['id']].update(format=x['format'], estimate_usd=float(cost), reason=reason)
        return True

    for old in saved:
        if old['format'] == 'still':
            continue
        x = by_id.get(old['id'])
        if not x or any(old.get(k) != x.get(k) for k in ['date', 'source_revision', 'format']):
            raise ValueError('Saved selection changed; replan explicitly rather than silently switching')
        if not x.get('source_ready') or not x.get('motion_useful'):
            raise ValueError('Saved selection lost readiness; hold for review')
        if not allocate(x, 'Preserved saved daily choice'):
            raise ValueError('Saved selection exceeds remaining planned allowance')

    ranked = sorted(candidates, key=lambda x: (not x.get('explicit_priority', False),
                    not x.get('boosted', False), x['date'], x['id']))
    for x in ranked:
        if date.fromisoformat(x['date']) in occupied or not x.get('source_ready') or not x.get('motion_useful'):
            continue
        allocate(x, 'Verified priority/boost, useful motion and ready sources within plan')
    for x in candidates:
        r=result[x['id']]
        selected=next((y['id'] for y in result.values() if y['date']==x['date'] and y['format']!='still'),None)
        if r['format']!='still': reason=r['reason']; status='selected'
        elif not x.get('source_ready'): reason='Bottle/scent evidence pending'; status='held_sources'
        elif not x.get('motion_useful'): reason='A useful motion concept is pending'; status='held_concept'
        elif selected:
            reason='Daily slot allocated to '+selected
            chosen=by_id[selected]
            # Preserve already saved work, but never silently sacrifice a boost
            # to an older lower-priority pilot allocation.
            status='replan_required' if x.get('boosted') and not chosen.get('boosted') and not chosen.get('explicit_priority') else 'deferred_daily_cap'
        else: reason='Insufficient remaining planned allowance; retain a still story and protected buffer'; status='deferred_budget'
        r['reason']=reason
        r['allocation']={'revision':'boost-audit-v2','source_revision':x['source_revision'],
                         'boosted':bool(x.get('boosted')),'status':status,'reason':reason,'selected_job':selected}
    return list(result.values())


def daily_video_exception(policy, day, selected):
    """Explicit exact-job/date exception; never a global cap bypass."""
    for e in policy.get('daily_exceptions',[]):
        if (e.get('date')==day and e.get('authorization') and e.get('status')=='approved'
            and set(e.get('jobs',[]))=={x[0] for x in selected}
            and all(e.get('source_revisions',{}).get(x[0])==x[1] for x in selected)):
            return e['id']
    return None

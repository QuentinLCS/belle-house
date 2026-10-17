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


BATCH_STATUSES = ('active', 'completed', 'cancelled')


def _monday(value, what):
    try:
        start = date.fromisoformat(value)
    except (TypeError, ValueError):
        raise ValueError(f'{what} needs an ISO week_start') from None
    if start.isoformat() != value or start.weekday() != 0:
        raise ValueError(f'{what} must start on a canonical Monday')
    return start


def planning_weeks(as_of: date, exceptions=(), active_batches=()):
    """Rolling scheduled-production weeks (AGENTS r123); production scope only, never release timing.

    The normal buffered target, every active authorized planning exception and every
    root-enrolled active batch, one entry per Monday with combined provenance. Past weeks
    and days before as_of are never caught up; malformed exceptions/batches fail closed.
    """
    weeks = {}

    def add(start, source):
        if start + timedelta(days=6) < as_of:
            return
        entry = weeks.setdefault(start, {'week_start': start.isoformat(), 'exception_id': None,
                                         'sources': [], 'remaining_from': max(start, as_of).isoformat()})
        if source['kind'] == 'exception' and entry['exception_id'] is None:
            entry['exception_id'] = source['id']
        entry['sources'].append(source)

    add(target_week(as_of), {'kind': 'normal_target', 'id': None})
    for exception in exceptions:
        if exception.get('status') != 'approved' or exception.get('scope') != 'planning_buffer_only':
            continue
        start = _monday(exception.get('week_start'), 'Exception')
        if not exception.get('authorization') or not exception.get('id'):
            raise ValueError('Exception requires an id and explicit user authorization')
        approved = date.fromisoformat(exception['approved_on'])
        expires = date.fromisoformat(exception['expires_on'])
        if expires != start + timedelta(days=6):
            raise ValueError('Exception must expire at the end of its named week')
        if approved <= as_of <= expires:
            add(start, {'kind': 'exception', 'id': exception['id']})
    seen = set()
    for batch in active_batches:
        if not isinstance(batch, dict):
            raise ValueError('Production batch must be an object')
        ident, authorization = batch.get('id'), batch.get('authorization')
        if not isinstance(ident, str) or not ident.strip() or ident in seen:
            raise ValueError('Production batch needs a unique nonempty id')
        if not isinstance(authorization, str) or not authorization.strip():
            raise ValueError(f'Production batch {ident} needs explicit authorization')
        if batch.get('status') not in BATCH_STATUSES:
            raise ValueError(f'Production batch {ident} status must be one of {BATCH_STATUSES}')
        start = _monday(batch.get('week_start'), f'Production batch {ident}')
        seen.add(ident)
        if batch['status'] == 'active':
            add(start, {'kind': 'active_batch', 'id': ident})
    return [weeks[k] for k in sorted(weeks)]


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
        elif not x.get('source_ready'): reason=('Jewelry identity/reference evidence pending' if x.get('product_type') == 'jewelry' else 'Handbag identity/reference evidence pending' if x.get('product_type') == 'handbag' else 'Bottle/scent evidence pending'); status='held_sources'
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


def new_plan_campaign(posting_date, *, as_of, product_type, already_planned=False):
    """Campaign input for new day-plan entries only; never mutate saved work.

    Both dates are Asia/Ho_Chi_Minh calendar dates, not UTC timestamps. Caller
    must pass already_planned=True for any existing brief, contract or assets.
    """
    from annual_campaigns import campaign_for_date
    if type(posting_date) is not date or type(as_of) is not date:
        raise TypeError('Vietnam local calendar dates are required')
    if type(already_planned) is not bool:
        raise TypeError('already_planned must explicitly be a boolean')
    if already_planned:
        return {'status': 'preserved_existing', 'changes': {}}
    if posting_date < as_of:
        return {'status': 'past_posting_date', 'changes': {}}
    if product_type not in {'perfume', 'handbag', 'jewelry'}:
        raise ValueError('Resolve perfume or handbag identity before campaign planning')
    return {'status': 'new_plan', 'product_type': product_type,
            'annual_campaign': campaign_for_date(posting_date)}


def build_new_day_plan(posting_date, jobs, *, as_of, scope, existing_plan=None,
                       existing_job_ids=(), video_job=None, video_reason=''):
    """Build an output-only new day plan; saved plans are returned unchanged.

    Orchestrator checks storage and supplies existing_job_ids for any prior
    brief/contract/assets even if no saved day plan exists. No persistence here.

    AGENTS r110: scope is production_scope.effective_production() of the current
    expanded queue and is always required for a new plan. Only its ordinary jobs
    become new entries or the video job; held, excluded, exception-member,
    exception-draft and unknown entries are reported, never planned.
    """
    from copy import deepcopy
    if existing_plan is not None:
        return deepcopy(existing_plan)
    if type(posting_date) is not date or type(as_of) is not date:
        raise TypeError('Vietnam local calendar dates are required')
    if posting_date < as_of:
        raise ValueError('Cannot create a campaign day plan for a past posting date')
    from production_scope import REVISION, classify
    if not isinstance(scope, dict) or scope.get('revision') != REVISION:
        raise ValueError('AGENTS r110 effective production scope is required for a new day plan')
    if video_job is not None and classify(scope, video_job)[0] != 'ordinary':
        raise ValueError(f'AGENTS r110: {video_job} is not ordinary new production; no new video')
    from row_product_group import selection_members, UNSUPPORTED
    if video_job is not None and selection_members(classify(scope, video_job)[1]) is not None:
        raise ValueError(f'AGENTS r136: {video_job}: ' + UNSUPPORTED)
    result = {'date': posting_date.isoformat(), 'video_job': video_job,
              'video_reason': video_reason, 'jobs': {},
              'production_scope': {'revision': REVISION, 'held_jobs': {}, 'history_only': [],
                  'exception_drafts': [d for d in scope['exception_drafts'] if d['date'] == posting_date.isoformat()],
                  'notices': [n for n in scope['notices'] if n['date'] == posting_date.isoformat()]}}
    summary = result['production_scope']
    for job_id, entry in jobs.items():
        kind, info = classify(scope, job_id)
        if job_id in existing_job_ids:
            # Saved work stays history; preserving it authorizes no new work.
            result['jobs'][job_id] = deepcopy(entry)
            if kind != 'ordinary':
                summary['history_only'].append(job_id)
            continue
        if kind != 'ordinary':
            summary['held_jobs'][job_id] = ((info or {}).get('reason')
                or ('exception_draft_uses_root_managed_route' if kind == 'exception_drafts'
                    else 'editorial_uses_root_managed_route' if kind == 'editorial_drafts'
                    else 'carousel_uses_root_managed_route' if kind == 'carousel_drafts'
                    else 'not_in_effective_production_scope'))
            continue
        result['jobs'][job_id] = deepcopy(entry)
        campaign = new_plan_campaign(posting_date, as_of=as_of,
                    product_type=entry.get('product_type'))
        if campaign['status'] == 'new_plan':
            result['jobs'][job_id]['annual_campaign'] = campaign['annual_campaign']
    return result

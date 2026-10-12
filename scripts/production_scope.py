"""AGENTS r110: one perfume per posting slot for new production.

effective_production() is a pure, additive projection over the already expanded
queue. It never rewrites queue jobs, multi_perfume groups, child IDs or statuses
pinned by historical validators (desktop_seasonal_graphic.group_for/live_source,
image_request.verify_request/verify_chain, delivery). New-production consumers
read it before any mutation: planning.build_new_day_plan, image_request prepare
and unbound preflight, and seedance.submit. Notices go to the root report only.
"""
import copy
import json
import re
from pathlib import Path

REVISION = 'one-perfume-per-slot-r1'
EXCEPTION_KIND = 'one_cohesive_master'
DRAFT_SCOPE = {'masters': 1, 'derivatives': 'format_exports_only',
               'excluded': ['five_photo_family', 'scent_cards', 'celebrity', 'video', 'story']}
SLUG = r'[a-z0-9]+(?:-[a-z0-9]+)*'
SHA256 = re.compile(r'[a-f0-9]{64}')


def _type(job):
    from product_types import product_type
    try:
        return product_type(job)
    except ValueError:
        return 'unresolved'


def _source_bound(entry, group):
    """Exact root-applied binding to one source row and brief revision; never inferred."""
    source = group.get('source_job') or {}
    return (isinstance(entry, dict) and entry.get('status') == 'approved'
            and isinstance(entry.get('authorization'), str) and bool(entry['authorization'].strip())
            and type(entry.get('source_row')) is int and entry['source_row'] == source.get('source_row')
            and isinstance(entry.get('brief_revision'), str)
            and entry['brief_revision'] == source.get('brief_revision'))


def _pin(value):
    return (isinstance(value, dict) and set(value) == {'path', 'sha256'}
            and isinstance(value['path'], str) and bool(value['path'])
            and not value['path'].startswith('/') and '..' not in value['path'].split('/')
            and isinstance(value['sha256'], str) and bool(SHA256.fullmatch(value['sha256'])))


def effective_production(queue, config):
    """Ordinary jobs, single-master exception drafts, held jobs, exclusions and root notices."""
    policy = (config or {}).get('production_scope') or {}
    exceptions = policy.get('exceptions', {}) if isinstance(policy, dict) else None
    primaries = policy.get('primaries', {}) if isinstance(policy, dict) else None
    if not isinstance(exceptions, dict) or not isinstance(primaries, dict):
        raise ValueError('production_scope exceptions and primaries must be objects')
    jobs = queue.get('jobs', [])
    groups = {g['id']: g for g in queue.get('groups', []) if g.get('kind') == 'multi_perfume'}
    known = {j['id'] for j in jobs} | set(groups)
    bindings = set(exceptions) | set(primaries)
    # Existing scoped policy: Simon and real/original-footage rows are never counted.
    skipped = {r['source_row']: r.get('reason') for r in
               queue.get('skipped_assignments', []) + queue.get('skipped_production_modes', [])
               if r.get('source_row') is not None}
    out = {'revision': REVISION, 'ordinary': [], 'exception_drafts': [], 'held': [],
           'excluded': [], 'notices': []}
    ordinary, members, drafts = set(), {}, []

    def hold(job, reason, group=None):
        out['held'].append({'job': job['id'], 'reason': reason, 'group': group,
                            'date': job.get('date'), 'slot': job.get('slot')})

    def notice(severity, reason, date, job_ids, message, group=None):
        out['notices'].append({'revision': REVISION, 'channel': 'root_report', 'severity': severity,
                               'reason': reason, 'group': group, 'date': date,
                               'job_ids': sorted(job_ids), 'message': message})

    for job in jobs:
        assignment = job.get('source_assignment')
        raw = assignment.get('raw_assignment') if isinstance(assignment, dict) else None
        if isinstance(raw, str) and raw.strip() == 'Simon':
            out['excluded'].append({'job': job['id'], 'reason': 'explicit_user_instruction_skip_Simon_continue_Quentin'})
        elif job.get('source_row') in skipped:
            out['excluded'].append({'job': job['id'], 'reason': skipped[job['source_row']]})
        elif job.get('parent_job_id'):
            members.setdefault(job['parent_job_id'], []).append(job)
        elif job['id'] in bindings:
            # A single-product row is never automatically an editorial or a cap choice.
            hold(job, 'binding_requires_expanded_source_group')
            notice('hold', 'binding_requires_expanded_source_group', job.get('date'), [job['id']],
                   f"{job['id']}: production_scope binding names a single-product row; held for root review")
        elif _type(job) == 'unresolved':
            # A standalone row of unresolved category is never silently ordinary.
            hold(job, 'product_type_unresolved')
            notice('hold', 'product_type_unresolved', job.get('date'), [job['id']],
                   f"{job['id']}: unresolved product type; held for root review")
        else:
            ordinary.add(job['id'])
    for key in sorted(bindings - known):
        notice('hold', 'binding_without_source_row', None, [],
               f'{key}: production_scope binding has no current source row; nothing is created')
    for parent in sorted(set(members) - set(groups)):
        for job in members[parent]:
            hold(job, 'missing_source_group', parent)
    for gid in sorted(groups):
        group, children, date = groups[gid], members.get(gid, []), groups[gid].get('date')
        if group.get('status') != 'expanded':
            # Held groups have no children; expansion already reports their reason.
            if gid in bindings:
                notice('hold', 'binding_on_held_group', date, [],
                       f"{gid}: source group is held ({group.get('reason')}); binding inactive", gid)
            continue
        perfumes = [j for j in children if _type(j) == 'perfume']
        others = [j for j in children if _type(j) in ('handbag', 'jewelry')]
        unknown = [j for j in children if _type(j) == 'unresolved']
        ids = [j['id'] for j in perfumes]
        if gid in exceptions and gid in primaries:
            for job in children:
                hold(job, 'conflicting_exception_and_primary', gid)
            notice('hold', 'conflicting_exception_and_primary', date, [j['id'] for j in children],
                   f'{gid}: both an exception and a primary are bound; slot held', gid)
            continue
        if gid in exceptions:
            entry = exceptions[gid]
            depicted = entry.get('depicted_job_ids') if isinstance(entry, dict) else None
            draft = entry.get('draft_job') if isinstance(entry, dict) else None
            if not (_source_bound(entry, group) and entry.get('kind') == EXCEPTION_KIND
                    and isinstance(depicted, list) and len(depicted) >= 2
                    and len(set(depicted)) == len(depicted) and set(depicted) == set(ids) and not unknown
                    and isinstance(draft, str) and re.fullmatch(re.escape(gid) + '##' + SLUG, draft)
                    and draft not in known
                    and ('existing_master' not in entry or _pin(entry['existing_master']))):
                for job in children:
                    hold(job, 'exception_binding_mismatch', gid)
                notice('hold', 'exception_binding_mismatch', date, [j['id'] for j in children],
                       f'{gid}: exception binding does not match the exact source row, brief revision '
                       'and depicted perfumes; slot held, not routed', gid)
                continue
            for job in perfumes:
                hold(job, 'exception_member_single_master_only', gid)
            for job in others:
                hold(job, 'same_slot_ambiguous_with_exception', gid)
            if others:
                notice('hold', 'same_slot_ambiguous_with_exception', date, [j['id'] for j in others],
                       f'{gid}: non-perfume product beside a single-master exception; held for root review', gid)
                continue
            # Released only after the cross-record slot check below.
            drafts.append({
                'id': draft, 'kind': 'single_master_draft', 'revision': REVISION, 'parent_job_id': gid,
                'date': date, 'slot': group.get('slot'), 'source_row': entry['source_row'],
                'brief_revision': entry['brief_revision'], 'depicted_job_ids': list(depicted),
                'scope': copy.deepcopy(DRAFT_SCOPE), 'route': entry.get('route'),
                'existing_master': copy.deepcopy(entry.get('existing_master')),
                'status': ('master_exists_format_exports_only' if entry.get('existing_master')
                           else 'draft_master_pending_root_route')})
            continue
        if unknown:
            for job in children:
                hold(job, 'product_type_unresolved', gid)
            notice('hold', 'product_type_unresolved', date, [j['id'] for j in children],
                   f'{gid}: unresolved product type in a grouped slot; all children held', gid)
            continue
        ordinary.update(j['id'] for j in others)
        primary = None
        if gid in primaries:
            entry = primaries[gid]
            if not (_source_bound(entry, group) and entry.get('job') in ids):
                for job in perfumes:
                    hold(job, 'primary_binding_mismatch', gid)
                notice('hold', 'primary_binding_mismatch', date, ids,
                       f'{gid}: primary binding does not match the exact source row, brief revision '
                       'and perfumes; held', gid)
                continue
            primary = entry['job']
        elif len(perfumes) == 1 and not unknown:
            primary = ids[0]
        excess = [i for i in ids if i != primary]
        reason = 'excess_perfume_in_slot' if primary else 'ambiguous_primary_perfume'
        for job in perfumes:
            if job['id'] == primary:
                ordinary.add(job['id'])
            else:
                hold(job, reason, gid)
        if excess:
            notice('hold', reason, date, excess, f'{gid}: one perfume per slot; ' + (
                f'{primary} proceeds and {len(excess)} extra held' if primary else
                f'{len(excess)} perfumes held until root binds one primary or an exception'), gid)
    # One perfume per actual (date, slot) across every supplied record, not only inside a group:
    # direct duplicate records or different groups sharing a slot are all held; none is chosen.
    excluded_ids = {e['job'] for e in out['excluded']}
    sources = {}
    for job in jobs:
        if job['id'] not in excluded_ids and _type(job) in ('perfume', 'unresolved'):
            sources.setdefault((job.get('date'), job.get('slot')), set()).add(job.get('parent_job_id') or job['id'])
    for draft in drafts:
        sources.setdefault((draft['date'], draft['slot']), set()).add(draft['parent_job_id'])
    conflicted = {key for key, found in sources.items() if None not in key and len(found) > 1}
    for date, slot in sorted(conflicted):
        involved = []
        for job in jobs:
            if ((job.get('date'), job.get('slot')) == (date, slot) and job['id'] in ordinary
                    and _type(job) == 'perfume'):
                ordinary.discard(job['id'])
                hold(job, 'duplicate_perfume_in_slot', job.get('parent_job_id'))
                involved.append(job['id'])
        for draft in drafts:
            if (draft['date'], draft['slot']) == (date, slot):
                hold(draft, 'duplicate_perfume_in_slot', draft['parent_job_id'])
                involved.append(draft['id'])
        records = sorted(sources[(date, slot)])
        notice('hold', 'duplicate_perfume_in_slot', date, involved,
               f"{date} {slot}: {len(records)} source records share one posting slot ({', '.join(records)}); "
               'all held, none chosen')
    drafted = {(d['date'], d['slot']) for d in drafts}
    draft_blocked = set()
    for job in jobs:
        if (job['id'] not in excluded_ids and _type(job) in ('handbag', 'jewelry')
                and (job.get('date'), job.get('slot')) in drafted):
            draft_blocked.add((job.get('date'), job.get('slot')))
            if job['id'] in ordinary:
                ordinary.discard(job['id'])
                hold(job, 'same_slot_ambiguous_with_exception', job.get('parent_job_id'))
                notice('hold', 'same_slot_ambiguous_with_exception', job.get('date'), [job['id']],
                       f"{job['id']}: non-perfume product shares a slot with a single-master exception; held")
    for draft in drafts:
        key = (draft['date'], draft['slot'])
        if key in conflicted or key in draft_blocked:
            if key in draft_blocked and key not in conflicted:
                hold(draft, 'same_slot_ambiguous_with_exception', draft['parent_job_id'])
            continue
        out['exception_drafts'].append(draft)
        notice('info', 'exception_single_master_draft', draft['date'], draft['depicted_job_ids'],
               f"{draft['parent_job_id']}: {len(draft['depicted_job_ids'])} perfumes depicted in one master "
               f"{draft['id']}; format exports only, no per-perfume photographs, scent cards, celebrity, "
               'video or story', draft['parent_job_id'])
    out['ordinary'] = [copy.deepcopy(j) for j in jobs if j['id'] in ordinary]
    return out


def classify(scope, job_id):
    """Return (bucket, entry) for one job id; (None, None) when it is not production work."""
    for bucket, key in (('ordinary', 'id'), ('exception_drafts', 'id'), ('held', 'job'), ('excluded', 'job')):
        for entry in scope[bucket]:
            if entry[key] == job_id:
                return bucket, entry
    return None, None


def load_effective(root):
    """Same expanded queue Store.inputs uses; scope is None when this root has no queue."""
    root = Path(root)
    cfg_path, queue_path = root / 'config/workflow.json', root / 'data/queue.json'
    cfg = json.loads(cfg_path.read_text()) if cfg_path.is_file() else {}
    if not queue_path.is_file():
        return None, cfg
    try:
        raw = json.loads(queue_path.read_text())
    except ValueError as error:
        raise ValueError(f'AGENTS r110: data/queue.json is unreadable ({error}); no current queue evidence') from error
    if not isinstance(raw, dict) or not isinstance(raw.get('jobs'), list):
        raise ValueError('AGENTS r110: data/queue.json has no jobs list; no current queue evidence')
    from read_schedule import expand_multi_perfume_jobs
    routes_path = root / 'data/state/folder-routes.json'
    routes = (json.loads(routes_path.read_text()).get('routes', cfg.get('folder_routes', {}))
              if routes_path.is_file() else cfg.get('folder_routes', {}))
    queue = expand_multi_perfume_jobs(raw, {**cfg, 'folder_routes': routes})
    return effective_production(queue, cfg), cfg


def require_new_production(root, job_id, *, purpose):
    """Raise before any mutation unless job_id is ordinary new production (AGENTS r110).

    Only new preparation, unbound preflight and paid submission call this. Historical
    verification, bound replays and delivery never do. A refusal authorizes no retry.
    """
    if not isinstance(job_id, str) or not job_id:
        raise ValueError(f'AGENTS r110: {purpose} requires an exact job id')
    if '##' in job_id:
        raise ValueError(f'AGENTS r110: {job_id} is an exception draft; it uses its root-managed '
                         f'one-master route, never ordinary {purpose}')
    scope, _ = load_effective(root)
    if scope is None:
        # Fail closed: without current queue evidence no job can be proven ordinary or within the cap.
        raise ValueError(f'AGENTS r110: {job_id} has no current queue evidence (data/queue.json missing); '
                         f'held, no new {purpose}. History and bound requests stay unchanged; not a retry authorization.')
    bucket, entry = classify(scope, job_id)
    if bucket == 'ordinary':
        return {'job': job_id, 'status': 'ordinary', 'revision': REVISION}
    reason = (entry or {}).get('reason') or 'not_in_effective_production_scope'
    raise ValueError(f'AGENTS r110: {job_id} is not ordinary new production ({reason}); no new {purpose}. '
                     'Root reports the notice; history and bound requests stay unchanged; not a retry authorization.')

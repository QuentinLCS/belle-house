"""AGENTS r110: one perfume per posting slot for new production.

effective_production() is a pure, additive projection over the already expanded
queue. It never rewrites queue jobs, multi_perfume groups, child IDs or statuses
pinned by historical validators (desktop_seasonal_graphic.group_for/live_source,
image_request.verify_request/verify_chain, delivery). New-production consumers
read it before any mutation: planning.build_new_day_plan, image_request prepare
and unbound preflight, and seedance.submit. Notices go to the root report only.
"""
import copy
import hashlib
import json
import re
from pathlib import Path
from assignment_delivery_source import WORKBOOK_ERRORS as _WORKBOOK_ERRORS  # unreadable or half-synced workbook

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


def _recorded_assignment_exclusion(job):
    """AGENTS r128 on recorded evidence: None when absent or exactly Quentin, else the skip reason."""
    if 'source_assignment' not in job:
        return None
    assignment = job['source_assignment']
    if not isinstance(assignment, dict) or 'raw_assignment' not in assignment:
        return 'r128_source_assignment_invalid'
    from read_schedule import graphic_task_exclusion_reason
    return graphic_task_exclusion_reason(assignment['raw_assignment'])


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


HOLD_KEYS = frozenset({'source_row', 'brief_revision', 'source_sha256', 'reason'})


def _source_bound_editorial(job, editorials, source_holds, bindings, drafts, hold, notice):
    """AGENTS r126: exact source holds first, then exact editorial bindings; never ordinary."""
    named = [n for n, scope in (('editorials', editorials), ('source_holds', source_holds),
                                ('exceptions/primaries', bindings)) if job['id'] in scope]
    if len(named) > 1:
        hold(job, 'scope_binding_conflict')
        notice('hold', 'scope_binding_conflict', job.get('date'), [job['id']],
               f"{job['id']}: named in {', '.join(named)}; held for root review")
        return
    if job['id'] in source_holds:
        entry = source_holds[job['id']]
        exact = (isinstance(entry, dict) and set(entry) == HOLD_KEYS and isinstance(entry['reason'], str)
                 and entry['reason'].strip() and type(entry['source_row']) is int
                 and all(entry[k] == job.get(k) for k in ('source_row', 'brief_revision', 'source_sha256')))
        if exact:
            hold(job, 'source_bound_editorial_pending')
        else:
            hold(job, 'source_hold_stale')
            notice('hold', 'source_hold_stale', job.get('date'), [job['id']],
                   f"{job['id']}: source hold no longer matches the exact row/brief/source; held for root re-audit")
        return
    import source_editorial
    try:
        sha = source_editorial.validate_binding(job, editorials[job['id']])
    except ValueError as error:
        hold(job, 'editorial_binding_mismatch')
        notice('hold', 'editorial_binding_mismatch', job.get('date'), [job['id']], f"{job['id']}: {error}")
        return
    drafts.append({'id': job['id'], 'kind': source_editorial.KIND, 'revision': source_editorial.REVISION,
                   'binding_sha256': sha, 'date': job.get('date'), 'slot': job.get('slot'),
                   'source_row': job.get('source_row'), 'brief_revision': job.get('brief_revision')})


CAROUSEL_CONTINUITY = 'carousel-source-continuity-r1'


def _carousel_binding_view(queue, job, binding):
    """Queue-level view of a carousel job at its binding's pinned workbook (pure; no file read).

    A carousel binding pins the row and workbook it was approved on, and every request body pins the same, so
    bindings and bodies never change. When an enrolled source-row-movement-r1 hop later moved the job's queue row,
    the adoption recorded the superseded queue job in `scoped_source_history`. This view is the current job with that
    exact superseded row, workbook and assignment, only when its date, slot, product and brief are unchanged.
    Otherwise it returns the job itself and validate_binding fails with its own message. require_carousel re-proves
    every hop from the pinned workbooks (source_row_movement.project_job) before any gate passes.
    """
    if not isinstance(binding, dict) or all(binding.get(k) == job.get(k) for k in ('source_row', 'source_sha256')):
        return job
    hops = ((queue or {}).get('source_row_movements') or {}).get('hops') or []
    hits = [old for h in (queue or {}).get('scoped_source_history') or []
            if isinstance(h, dict) and h.get('source_row_movement') in hops
            for old in h.get('superseded_queue_jobs') or []
            if isinstance(old, dict) and old.get('id') == job.get('id')
            and old.get('source_sha256') == binding.get('source_sha256')]
    if len(hits) != 1 or any(hits[0].get(k) != job.get(k) for k in ('date', 'slot', 'product', 'brief_revision')):
        return job
    old = hits[0]
    return {**job, 'source_row': old.get('source_row'), 'source_sha256': old.get('source_sha256'),
            'source_assignment': old.get('source_assignment')}


# AGENTS r149: a carousel depicting one product never replaces a row's normal family. The r142 route stays as code
# (companion carousels share its view machinery) and its own tests switch this off to exercise it.
REFUSE_REPLACEMENT_VIEW_CAROUSELS = True


def _source_bound_carousel(job, carousels, editorials, source_holds, bindings, drafts, hold, notice, queue=None):
    """source-product-carousel-r1: an exact carousel binding; never ordinary, never beside another binding."""
    named = [n for n, scope in (('carousels', carousels), ('editorials', editorials), ('source_holds', source_holds),
                                ('exceptions/primaries', bindings)) if job['id'] in scope]
    if len(named) > 1:
        hold(job, 'scope_binding_conflict')
        notice('hold', 'scope_binding_conflict', job.get('date'), [job['id']],
               f"{job['id']}: named in {', '.join(named)}; held for root review")
        return
    import source_carousel
    entry = carousels[job['id']]
    items = entry.get('items') if isinstance(entry, dict) else None
    if REFUSE_REPLACEMENT_VIEW_CAROUSELS and isinstance(items, list) and len(items) <= 1:
        # AGENTS r149: a row naming one product keeps its normal family; a carousel of that one product (view slides,
        # a cover plus one slide, any format) may only accompany it (r144 companion), never replace it.
        hold(job, 'single_product_carousel_replaces_family')
        notice('hold', 'single_product_carousel_replaces_family', job.get('date'), [job['id']],
               f"{job['id']}: one product keeps its normal five-photo family; a view carousel may only be a companion")
        return
    try:
        sha = source_carousel.validate_binding(_carousel_binding_view(queue, job, carousels[job['id']]),
                                               carousels[job['id']])
    except ValueError as error:
        hold(job, 'carousel_binding_mismatch')
        notice('hold', 'carousel_binding_mismatch', job.get('date'), [job['id']], f"{job['id']}: {error}")
        return
    drafts.append({'id': job['id'], 'kind': source_carousel.KIND, 'revision': source_carousel.REVISION,
                   'binding_sha256': sha, 'date': job.get('date'), 'slot': job.get('slot'),
                   'source_row': job.get('source_row'), 'brief_revision': job.get('brief_revision'),
                   'members': len(carousels[job['id']]['members'])})


def _companion(binding, job_id=None):
    """r144 proposal: a carousel binding that accompanies an ordinary job instead of replacing it."""
    import source_carousel
    return isinstance(binding, dict) and ('ordinary_companion' in binding
                                         or source_carousel.companion_required(job_id, binding))


def _companion_carousels(jobs, carousels, ordinary, carousel_drafts, notice, queue=None):
    """Companion carousel drafts for jobs that are ordinary at this point. The job itself stays ordinary: its
    delivered family, video, product route and receipts never move. A companion beside a job that is not ordinary,
    or an invalid companion binding, adds a notice and no draft, never a hold on the ordinary job."""
    import source_carousel
    for job in jobs:
        binding = carousels.get(job['id'])
        if not _companion(binding, job['id']):
            continue
        if job['id'] not in ordinary:
            notice('hold', 'carousel_companion_without_ordinary', job.get('date'), [job['id']],
                   f"{job['id']}: companion carousel needs an ordinary job; no carousel draft")
            continue
        try:
            sha = source_carousel.validate_binding(_carousel_binding_view(queue, job, binding), binding)
        except ValueError as error:
            notice('hold', 'carousel_binding_mismatch', job.get('date'), [job['id']], f"{job['id']}: {error}")
            continue
        carousel_drafts.append({'id': job['id'], 'kind': source_carousel.KIND, 'revision': source_carousel.REVISION,
                                'binding_sha256': sha, 'date': job.get('date'), 'slot': job.get('slot'),
                                'source_row': job.get('source_row'), 'brief_revision': job.get('brief_revision'),
                                'members': len(binding['members']), 'companion': True,
                                'route_key': source_carousel.route_key(job['id'], binding)})


def effective_production(queue, config):
    """Ordinary jobs, single-master exception drafts, held jobs, exclusions and root notices."""
    policy = (config or {}).get('production_scope') or {}
    exceptions = policy.get('exceptions', {}) if isinstance(policy, dict) else None
    primaries = policy.get('primaries', {}) if isinstance(policy, dict) else None
    if not isinstance(exceptions, dict) or not isinstance(primaries, dict):
        raise ValueError('production_scope exceptions and primaries must be objects')
    # AGENTS r126: exact root-bound source editorials and source holds. Absent keys keep
    # today's projection byte-identical (no editorial_drafts bucket is emitted).
    editorials = policy.get('editorials', {}) if isinstance(policy, dict) else {}
    source_holds = policy.get('source_holds', {}) if isinstance(policy, dict) else {}
    if not isinstance(editorials, dict) or not isinstance(source_holds, dict):
        raise ValueError('production_scope editorials and source_holds must be objects')
    scoped = isinstance(policy, dict) and ('editorials' in policy or 'source_holds' in policy)
    # source-product-carousel-r1: exact root-bound carousels; an absent key emits no carousel_drafts bucket.
    carousels = policy.get('carousels', {}) if isinstance(policy, dict) else {}
    if not isinstance(carousels, dict):
        raise ValueError('production_scope carousels must be an object')
    carousel_scoped = isinstance(policy, dict) and 'carousels' in policy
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
    if scoped:
        out['editorial_drafts'] = []
    if carousel_scoped:
        out['carousel_drafts'] = []
    ordinary, members, drafts, editorial_drafts = set(), {}, [], []
    carousel_drafts = []

    def hold(job, reason, group=None):
        out['held'].append({'job': job['id'], 'reason': reason, 'group': group,
                            'date': job.get('date'), 'slot': job.get('slot')})

    def notice(severity, reason, date, job_ids, message, group=None):
        out['notices'].append({'revision': REVISION, 'channel': 'root_report', 'severity': severity,
                               'reason': reason, 'group': group, 'date': date,
                               'job_ids': sorted(job_ids), 'message': message})

    for job in jobs:
        # AGENTS r128: a recorded assignment must be exactly Quentin. A job without recorded
        # evidence (pre-column queue) is classified here and gated by the live row elsewhere.
        reason = _recorded_assignment_exclusion(job)
        if reason == 'explicit_user_instruction_skip_Simon_continue_Quentin':
            out['excluded'].append({'job': job['id'], 'reason': reason})
        elif reason is not None:
            out['excluded'].append({'job': job['id'], 'reason': reason, 'source_row': job.get('source_row'),
                                    'raw_assignment': job['source_assignment'].get('raw_assignment')
                                    if isinstance(job['source_assignment'], dict) else None})
        elif job.get('source_row') in skipped:
            out['excluded'].append({'job': job['id'], 'reason': skipped[job['source_row']]})
        elif job['id'] in carousels and not _companion(carousels[job['id']], job['id']):
            _source_bound_carousel(job, carousels, editorials, source_holds, bindings, carousel_drafts, hold, notice,
                                   queue)
        elif job['id'] in editorials or job['id'] in source_holds:
            _source_bound_editorial(job, editorials, source_holds, bindings, editorial_drafts, hold, notice)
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
    for key in sorted((set(editorials) | set(source_holds)) - {j['id'] for j in jobs}):
        notice('hold', 'binding_without_source_row', None, [],
               f'{key}: source editorial/hold names no current source row; nothing is created')
    for key in sorted(set(carousels) - {j['id'] for j in jobs}):
        notice('hold', 'binding_without_source_row', None, [],
               f'{key}: source carousel names no current source row; nothing is created')
    for parent in sorted(set(members) - set(groups)):
        for job in members[parent]:
            hold(job, 'missing_source_group', parent)
    for gid in sorted(groups):
        group, children, date = groups[gid], members.get(gid, []), groups[gid].get('date')
        if (_recorded_assignment_exclusion(group.get('source_job') or {}) is not None
                or (group.get('source_job') or {}).get('source_row') in skipped):
            # AGENTS r128: an excluded parent row excludes the whole slot: no child, primary or draft.
            if gid in bindings:
                notice('hold', 'binding_on_excluded_source_row', date, [],
                       f'{gid}: source row is excluded by its Graphic Task assignment; binding inactive', gid)
            continue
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
    if carousel_scoped:  # r144 proposal: companions of jobs that are ordinary so far
        _companion_carousels(jobs, carousels, ordinary, carousel_drafts, notice, queue)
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
    # AGENTS r126: an editorial draft shares no (date, slot); every record there is held, none chosen.
    editorial_blocked = set()
    for draft in editorial_drafts:
        key = (draft['date'], draft['slot'])
        others = [j for j in jobs if j['id'] != draft['id'] and j['id'] not in excluded_ids
                  and (j.get('date'), j.get('slot')) == key]
        rivals = [d for d in drafts if (d['date'], d['slot']) == key]
        if not others and not rivals:
            out['editorial_drafts'].append(draft)
            continue
        editorial_blocked.add(key)
        hold(draft, 'editorial_slot_conflict')
        for job in others:
            if job['id'] in ordinary:
                ordinary.discard(job['id'])
                hold(job, 'editorial_slot_conflict', job.get('parent_job_id'))
        notice('hold', 'editorial_slot_conflict', draft['date'], [draft['id']] + [j['id'] for j in others]
               + [d['id'] for d in rivals], f"{draft['date']} {draft['slot']}: a source editorial shares its "
               'posting slot with another record; all held, none chosen')
    # source-product-carousel-r1: a carousel draft shares no (date, slot) either; every record there is held.
    carousel_blocked = set()
    for draft in carousel_drafts:
        key = (draft['date'], draft['slot'])
        others = [j for j in jobs if j['id'] != draft['id'] and j['id'] not in excluded_ids
                  and (j.get('date'), j.get('slot')) == key]
        rivals = [d for d in drafts if (d['date'], d['slot']) == key]
        if not others and not rivals:
            out['carousel_drafts'].append(draft)
            continue
        carousel_blocked.add(key)
        hold(draft, 'carousel_slot_conflict')
        for job in others:
            if job['id'] in ordinary:
                ordinary.discard(job['id'])
                hold(job, 'carousel_slot_conflict', job.get('parent_job_id'))
        notice('hold', 'carousel_slot_conflict', draft['date'], [draft['id']] + [j['id'] for j in others]
               + [d['id'] for d in rivals], f"{draft['date']} {draft['slot']}: a source carousel shares its "
               'posting slot with another record; all held, none chosen')
    for draft in drafts:
        key = (draft['date'], draft['slot'])
        if key in carousel_blocked:
            hold(draft, 'carousel_slot_conflict', draft['parent_job_id'])
            continue
        if key in editorial_blocked:
            hold(draft, 'editorial_slot_conflict', draft['parent_job_id'])
            continue
        if key in conflicted or key in draft_blocked:
            if key in draft_blocked and key not in conflicted:
                hold(draft, 'same_slot_ambiguous_with_exception', draft['parent_job_id'])
            continue
        out['exception_drafts'].append(draft)
        notice('info', 'exception_single_master_draft', draft['date'], draft['depicted_job_ids'],
               f"{draft['parent_job_id']}: {len(draft['depicted_job_ids'])} perfumes depicted in one master "
               f"{draft['id']}; format exports only, no per-perfume photographs, scent cards, celebrity, "
               'video or story', draft['parent_job_id'])
    if carousel_scoped:  # a companion never outlives its ordinary job (a later slot hold removed it)
        for draft in [d for d in out['carousel_drafts'] if d.get('companion') and d['id'] not in ordinary]:
            out['carousel_drafts'].remove(draft)
            notice('hold', 'carousel_companion_without_ordinary', draft['date'], [draft['id']],
                   f"{draft['id']}: companion carousel needs an ordinary job; no carousel draft")
    out['ordinary'] = [copy.deepcopy(j) for j in jobs if j['id'] in ordinary]
    return out


def classify(scope, job_id):
    """Return (bucket, entry) for one job id; (None, None) when it is not production work."""
    for bucket, key in (('ordinary', 'id'), ('exception_drafts', 'id'), ('editorial_drafts', 'id'),
                        ('carousel_drafts', 'id'), ('held', 'job'), ('excluded', 'job')):
        for entry in scope.get(bucket, []):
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
    queue = _expand(root, raw, cfg)
    scope = effective_production(queue, cfg)
    # AGENTS r128: expansion rebuilds children from the parent row, so a stored child can never
    # bypass its parent's assignment. A stored child whose recorded assignment differs from the
    # parent's (or is not exactly Quentin) is held, never ordinary; the parent decides the rest.
    saved = {g['id']: g for g in raw.get('groups', []) if isinstance(g, dict) and g.get('kind') == 'multi_perfume'}
    for child in raw['jobs']:
        gid = child.get('parent_job_id') if isinstance(child, dict) else None
        if not gid:
            continue
        parent = (saved.get(gid) or {}).get('source_job') or {}
        if (child.get('source_assignment') == parent.get('source_assignment')
                and _recorded_assignment_exclusion(child) is None):
            continue
        if classify(scope, child['id'])[0] != 'ordinary':
            continue
        scope['ordinary'] = [j for j in scope['ordinary'] if j['id'] != child['id']]
        scope['held'].append({'job': child['id'], 'reason': 'r128_child_assignment_differs_from_parent',
                              'group': gid, 'date': child.get('date'), 'slot': child.get('slot')})
        scope['notices'].append({'revision': REVISION, 'channel': 'root_report', 'severity': 'hold',
                                 'reason': 'r128_child_assignment_differs_from_parent', 'group': gid,
                                 'date': child.get('date'), 'job_ids': [child['id']],
                                 'message': f"{child['id']}: stored Graphic Task assignment differs from its "
                                            f"source group {gid} or is not exactly Quentin; held"})
    return scope, cfg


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
    scope, cfg = load_effective(root)
    if scope is None:
        # Fail closed: without current queue evidence no job can be proven ordinary or within the cap.
        raise ValueError(f'AGENTS r110: {job_id} has no current queue evidence (data/queue.json missing); '
                         f'held, no new {purpose}. History and bound requests stay unchanged; not a retry authorization.')
    bucket, entry = classify(scope, job_id)
    if bucket == 'ordinary' and _companion(((cfg.get('production_scope') or {}).get('carousels') or {}).get(job_id), job_id):
        # r144 proposal: the bound source carousel supersedes ordinary preparation only; history stays.
        raise ValueError(f'AGENTS r110: {job_id} is not ordinary new production '
                         f'(ordinary_preparation_superseded_by_source_carousel); no new {purpose}. '
                         'Delivered history stays unchanged; not a retry authorization.')
    if bucket == 'ordinary':
        # AGENTS r128: the saved queue alone never proves assignment. The fresh live row must
        # exist under the exact-Quentin parser policy; a missing column, workbook or row holds.
        try:
            live = _live_row(cfg, _queue_job(root, job_id))
        except (ValueError, KeyError, TypeError, OSError, *_WORKBOOK_ERRORS) as error:  # a half-synced workbook holds too
            raise ValueError(f'AGENTS r128: {job_id} has no current live Quentin assignment evidence ({error}); '
                             f'held, no new {purpose}. Not a retry authorization.') from error
        if live['raw_assignment'].strip() != 'Quentin':
            raise ValueError(f'AGENTS r128: {job_id} live Graphic Task is not exactly Quentin; no new {purpose}')
        return {'job': job_id, 'status': 'ordinary', 'revision': REVISION}
    reason = (entry or {}).get('reason') or 'not_in_effective_production_scope'
    raise ValueError(f'AGENTS r110: {job_id} is not ordinary new production ({reason}); no new {purpose}. '
                     'Root reports the notice; history and bound requests stay unchanged; not a retry authorization.')


def _expand(root, raw, cfg):
    """The expanded queue Store.inputs uses: joint and multi-perfume children exist only after this."""
    from read_schedule import expand_multi_perfume_jobs
    routes_path = Path(root) / 'data/state/folder-routes.json'
    routes = (json.loads(routes_path.read_text()).get('routes', cfg.get('folder_routes', {}))
              if routes_path.is_file() else cfg.get('folder_routes', {}))
    return expand_multi_perfume_jobs(raw, {**cfg, 'folder_routes': routes})


def _queue_job(root, job_id):
    """The job as the effective scope classified it: from the expanded queue, so a child that exists
    only after selection expansion reaches its live-row check instead of being refused as missing."""
    root = Path(root)
    cfg_path = root / 'config/workflow.json'
    cfg = json.loads(cfg_path.read_text()) if cfg_path.is_file() else {}
    jobs = _expand(root, json.loads((root / 'data/queue.json').read_text()), cfg).get('jobs', [])
    hits = [j for j in jobs if isinstance(j, dict) and j.get('id') == job_id]
    if len(hits) != 1:
        raise ValueError(f'AGENTS r126: {job_id} is missing or ambiguous in the current queue')
    return hits[0]


def _live_row(cfg, raw, *, with_snapshot=False):
    """Fresh scoped live row through the same date-cohort snapshot first-try delivery uses."""
    import desktop_delivery as desktop
    from assignment_delivery_source import snapshot, owner_matches
    _, source = desktop.config_paths(cfg)
    live = snapshot(source, cfg, [raw])
    if with_snapshot:
        return _live_row_from(cfg, raw, live), live, source
    return _live_row_from(cfg, raw, live)


def _live_row_from(cfg, raw, live):
    from assignment_delivery_source import owner_matches
    row = live['expected'].get(raw['id'])
    if live['held_dates'] or not owner_matches(raw, row) or row.get('brief_revision') != raw.get('brief_revision'):
        raise ValueError(f"AGENTS r126: {raw['id']} live row/assignment/brief differs; held")
    projection = (live['dates'].get(raw['date']) or {}).get('delivery_header_projection') or {}
    values = [v for v in projection.get('assignment_values') or []
              if isinstance(v, dict) and v.get('source_row') == raw.get('source_row')]
    if len(values) != 1 or not isinstance(values[0].get('raw_assignment'), str):
        raise ValueError(f"AGENTS r126: {raw['id']} live assignment evidence missing; held")
    return {**copy.deepcopy(row), 'source_sha256': live['source_sha256'], 'source_file_id': cfg.get('source_file_id'),
            'source_tab': cfg.get('source_tab'), 'raw_assignment': values[0]['raw_assignment']}


def require_editorial(root, job_id, *, purpose):
    """Twin of require_new_production for the one root-bound source editorial (AGENTS r126).

    Passes only for editorial_drafts, re-reading the live row and the pinned receipt and
    facts every time; returns the validated objects so callers compare the same values.
    Never authorizes a retry, ordinary production or a write.
    """
    if not isinstance(job_id, str) or not job_id:
        raise ValueError(f'AGENTS r126: {purpose} requires an exact job id')
    if '##' in job_id:
        raise ValueError(f'AGENTS r126: {job_id} is an exception draft, never a source editorial')
    scope, cfg = load_effective(root)
    if scope is None:
        raise ValueError(f'AGENTS r126: {job_id} has no current queue evidence; held, no {purpose}')
    bucket, entry = classify(scope, job_id)
    if bucket != 'editorial_drafts':
        reason = (entry or {}).get('reason') or bucket or 'not_in_effective_production_scope'
        raise ValueError(f'AGENTS r126: {job_id} is not a bound source editorial ({reason}); no {purpose}')
    raw = _queue_job(root, job_id)
    binding = ((cfg.get('production_scope') or {}).get('editorials') or {}).get(job_id)
    live_row = _live_row(cfg, raw)
    import source_editorial
    sha = source_editorial.validate_binding(raw, binding, live_row, Path(root))
    if sha != entry['binding_sha256']:
        raise ValueError(f'AGENTS r126: {job_id} editorial binding changed during {purpose}')
    return {'binding': copy.deepcopy(binding), 'binding_sha256': sha, 'live_row': live_row, 'raw_job': copy.deepcopy(raw)}


def require_carousel(root, job_id, *, purpose, generation=False):
    """Twin of require_editorial for a root-bound source carousel (source-product-carousel-r1).

    Passes only for carousel_drafts, re-reading the live row and the pinned receipt every time.
    Never authorizes a retry, ordinary production or a write.

    Row movement (AGENTS r147 proposal): when an enrolled source-row-movement-r1 hop moved the job's queue row since
    the binding's pinned workbook, every call re-proves the hops from their pinned workbooks (project_job back to the
    binding's workbook must land on the binding's row) and runs the hop's strict live_check: same row, byte-equal raw
    cells and assignment, same header and date exclusions. `live_row` is then the job's live row viewed at the
    binding's row and workbook, so bindings, request bodies and chains compare exactly as before; `raw_job` stays the
    current queue job and `current_live_row` the live row as read. The hop proves provenance only. generation=True
    (fresh preparation and dispatch) also requires the live workbook bytes to equal the last hop's pinned successor,
    and returns `source_continuity`, which a request must carry and which only an explicit additional-generation
    authority can admit (source_carousel).
    """
    if not isinstance(job_id, str) or not job_id:
        raise ValueError(f'source-product-carousel-r1: {purpose} requires an exact job id')
    if not isinstance(generation, bool):
        raise ValueError('source-product-carousel-r1: generation must be a boolean')
    if '##' in job_id:
        raise ValueError(f'source-product-carousel-r1: {job_id} is an exception draft, never a source carousel')
    scope, cfg = load_effective(root)
    if scope is None:
        raise ValueError(f'source-product-carousel-r1: {job_id} has no current queue evidence; held, no {purpose}')
    bucket, entry = classify(scope, job_id)
    # A companion's job is ordinary first (classify); its carousel draft is looked up directly (r144 proposal).
    draft = next((d for d in scope.get('carousel_drafts', []) if d['id'] == job_id), None)
    if draft is not None:
        bucket, entry = 'carousel_drafts', draft
    if bucket != 'carousel_drafts':
        reason = (entry or {}).get('reason') or bucket or 'not_in_effective_production_scope'
        raise ValueError(f'source-product-carousel-r1: {job_id} is not a bound source carousel ({reason}); no {purpose}')
    raw = _queue_job(root, job_id)
    binding = ((cfg.get('production_scope') or {}).get('carousels') or {}).get(job_id)
    queue = json.loads((Path(root) / 'data/queue.json').read_text())
    view = _carousel_binding_view(queue, raw, binding)
    current, live, source = _live_row(cfg, raw, with_snapshot=True)
    live_row, movement = current, None
    if view is not raw:
        movement = _carousel_movement(root, queue, cfg, raw, binding, view, current, live, source, purpose)
        live_row = {**current, 'source_row': view['source_row'], 'source_sha256': view['source_sha256']}
    import source_carousel
    sha = source_carousel.validate_binding(view, binding, live_row, Path(root))
    if sha != entry['binding_sha256']:
        raise ValueError(f'source-product-carousel-r1: {job_id} carousel binding changed during {purpose}')
    continuity = None
    if movement is not None and generation:
        if live['source_sha256'] != movement['successor_sha256']:
            raise ValueError(f'source-product-carousel-r1: {job_id} live workbook differs from the adopted hop successor; '
                             f'root must adopt a new verified hop before {purpose}')
        continuity = {k: movement[k] for k in ('revision', 'hops', 'from_row', 'to_row', 'successor_sha256',
                                              'raw_assignment', 'raw_cells_sha256')}
    return {'binding': copy.deepcopy(binding), 'binding_sha256': sha, 'live_row': live_row, 'raw_job': copy.deepcopy(raw),
            'route_key': source_carousel.route_key(job_id, binding),
            **({'current_live_row': current, 'source_movement': movement} if movement is not None else {}),
            **({'source_continuity': continuity} if generation else {})}


def _hop_path(root, queue, cfg, job_id, from_sha, to_sha):
    """The enrolled hops from workbook `from_sha` to `to_sha` (never past it: a later hop of other dates is not this
    job's), each re-verified from its pinned workbooks. Matches project_job, which stops at the job's anchored node."""
    import source_row_movement as srm
    hops, nodes = srm.chain(Path(root).resolve(), queue)
    if from_sha not in nodes or to_sha not in nodes or nodes.index(from_sha) >= nodes.index(to_sha):
        raise ValueError(f'source-product-carousel-r1: {job_id} binding and anchored workbooks are not an enrolled '
                         f'hop path')
    out = []
    for descriptor, _ in hops[nodes.index(from_sha):nodes.index(to_sha)]:
        proof = srm.verify_hop(Path(root).resolve(), cfg, descriptor)
        srm._same_source(cfg, proof)
        out.append((descriptor, proof, srm._row(proof, job_id)))
    if not out:
        raise ValueError(f'source-product-carousel-r1: {job_id} has no enrolled hop after its binding workbook')
    return out


def _carousel_movement(root, queue, cfg, raw, binding, view, current, live, source, purpose):
    """Re-prove a moved carousel row: verified projection back to the binding, then the strict live check."""
    import source_row_movement as srm
    job_id = raw['id']
    projected = srm.project_job(Path(root).resolve(), queue, cfg, raw, binding['source_sha256'], allow_carousel=True)
    if (projected is raw or projected.get('source_row') != view['source_row']
            or projected.get('source_sha256') != view['source_sha256']
            or projected.get('source_assignment') != view.get('source_assignment')):
        raise ValueError(f'source-product-carousel-r1: {job_id} queue history differs from the verified hop chain; '
                         f'no {purpose}')
    if srm.live_check(Path(root).resolve(), queue, cfg, raw, source, live) is None:
        raise ValueError(f'source-product-carousel-r1: {job_id} row moved without an adopting hop; no {purpose}')
    path = _hop_path(root, queue, cfg, job_id, binding['source_sha256'], raw.get('source_sha256'))
    rows = [r for _, _, r in path]
    if (rows[0]['from_row'] != binding['source_row'] or rows[-1]['to_row'] != raw.get('source_row')
            or any(a['to_row'] != b['from_row'] for a, b in zip(rows, rows[1:]))
            or path[-1][1]['successor']['workbook']['sha256'] != raw.get('source_sha256')
            or current.get('raw_assignment') != rows[-1]['raw_assignment']):
        raise ValueError(f'source-product-carousel-r1: {job_id} hop rows do not join the binding to the live row; '
                         f'no {purpose}')
    cells = json.dumps(rows[-1]['raw_cells'], sort_keys=True, ensure_ascii=False, separators=(',', ':'))
    return {'revision': CAROUSEL_CONTINUITY, 'hops': [dict(d) for d, _, _ in path],
            'from_row': binding['source_row'], 'to_row': raw['source_row'],
            'successor_sha256': raw['source_sha256'], 'raw_assignment': rows[-1]['raw_assignment'],
            'raw_cells_sha256': hashlib.sha256(cells.encode()).hexdigest(), 'live_source_sha256': live['source_sha256']}


def validate_carousel_continuity(root, job_id, binding, record):
    """Replay of an executed request carrying `source_continuity`: its hops are still enrolled and re-verify from
    their pinned workbooks and join the binding's row to the recorded row. Live bytes are not compared, so a
    chain replays after later moves; generation gates compare the record with require_carousel instead."""
    keys = {'revision', 'hops', 'from_row', 'to_row', 'successor_sha256', 'raw_assignment', 'raw_cells_sha256'}
    if not (isinstance(record, dict) and set(record) == keys and record['revision'] == CAROUSEL_CONTINUITY
            and isinstance(record['hops'], list) and record['hops']):
        raise ValueError(f'source-product-carousel-r1: {job_id} source continuity shape differs')
    root = Path(root)
    cfg = json.loads((root / 'config/workflow.json').read_text())
    queue = json.loads((root / 'data/queue.json').read_text())
    path = _hop_path(root, queue, cfg, job_id, binding['source_sha256'], record['successor_sha256'])
    rows = [r for _, _, r in path]
    cells = json.dumps(rows[-1]['raw_cells'], sort_keys=True, ensure_ascii=False, separators=(',', ':'))
    if ([dict(d) for d, _, _ in path] != record['hops'] or rows[0]['from_row'] != binding['source_row']
            or record['from_row'] != binding['source_row'] or rows[-1]['to_row'] != record['to_row']
            or any(a['to_row'] != b['from_row'] for a, b in zip(rows, rows[1:]))
            or path[-1][1]['successor']['workbook']['sha256'] != record['successor_sha256']
            or rows[-1]['raw_assignment'] != record['raw_assignment']
            or hashlib.sha256(cells.encode()).hexdigest() != record['raw_cells_sha256']):
        raise ValueError(f'source-product-carousel-r1: {job_id} source continuity differs from the verified hop chain')
    return record

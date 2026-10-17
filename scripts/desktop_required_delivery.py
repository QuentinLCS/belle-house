"""Attended exact-file backfill through the existing locked desktop worker."""
import json
import re
import subprocess
from pathlib import Path

import automation_policy
import delivery_schedule
import drive_delivery as dd
import desktop_delivery as desktop
import normal_delivery_quality as quality



def _reviewed_photo_family(job, cfg, store=None):
    """Consume only the fresh Store's scoped partial, never a caller override."""
    import photo_family_partial as families
    coverage = job.get('delivery_coverage')
    missing = job.get('missing_scent_card_variants')
    if (job.get('delivery_partial') is not True or
            job.get('delivery_batch_ready') is not True or job.get('delivery_ready') is not False or
            job.get('delivery_partial_scope') != families.SCOPE or
            job.get('delivery_partial_revision') != families.REVISION or
            not families.policy_for(job, cfg, job.get('review_context')) or
            not isinstance(coverage, dict) or not isinstance(missing, list) or not 1 <= len(missing) <= 10 or
            coverage.get('missing_card_slots') != missing or
            'notes' not in (job.get('delivery_pending_roles') or [])):
        return False
    n = coverage.get('released_photographs')
    if (type(n) is not int or not 0 <= n <= 5 or
            coverage.get('required_photographs') != 5 or coverage.get('required_ordinary_files') != 35 or
            coverage.get('required_cards') != 10):
        return False
    member_policy=coverage.get('ordinary_member_policy_revision')
    if member_policy:
        if member_policy!='primary-object-framing-r1':return False
        if type(coverage.get('released_ordinary_files')) is not int or type(coverage.get('partially_released_photographs')) is not int:return False
        roles=coverage.get('ordinary_role_coverage')
        if not isinstance(roles,dict) or set(roles)!=set(families.ROLES):return False
        complete=partial=count=0
        files=dd.delivery_files(job)
        for role,row in roles.items():
            if not isinstance(row,dict):return False
            released=row.get('released_profiles');absent=row.get('missing_profiles')
            if (not isinstance(released,list) or not isinstance(absent,list) or len(released)!=len(set(released)) or len(absent)!=len(set(absent))
                or set(released)&set(absent) or set(released)|set(absent)!=families.PROFILES):return False
            actual=[a for a in files if a.get('role')==role]
            if len(actual)!=len(released) or {a.get('export_profile') for a in actual}!=set(released):return False
            if actual and any(a.get('master_sha256')!=row.get('master_sha256') or a.get('format_family')!=row.get('format_family')
                or set(a.get('required_export_profiles') or [])!=families.PROFILES for a in actual):return False
            if absent and role not in (job.get('delivery_pending_roles') or []):return False
            count+=len(released);complete+=not absent;partial+=bool(released and absent)
        if complete!=n or count!=coverage.get('released_ordinary_files') or partial!=coverage.get('partially_released_photographs'):return False
    elif coverage.get('released_ordinary_files')!=7*n:return False
    keys = {'asset_id', 'error', 'source_photo_role', 'scent_card_design', 'reason'}
    valid_missing = all(isinstance(m, dict) and set(m) == keys and
               m['source_photo_role'] in ('hero','studio','extra','studio_alt','studio_fifth') and m['scent_card_design'] in families.DESIGNS and
               m['asset_id'] == f"{job['id']}-pending-{'detail' if m['source_photo_role']=='studio' else m['source_photo_role']}-{m['scent_card_design']}"
               for m in missing)
    if not valid_missing:return False
    if n == 0 and not member_policy:
        files = dd.delivery_files(job)
        if (store is None or coverage.get('released_cards') != 0 or len(missing) != 10 or
                len({m['asset_id'] for m in missing}) != 10 or
                not set(families.ROLES) <= set(job.get('delivery_pending_roles') or []) or
                not re.fullmatch(r'[a-f0-9]{64}', str(job.get('review_signature') or '')) or
                not files or any(a.get('role') not in {'video','celebrity'} for a in files) or
                not dd.qa_ready(job) or
                not all(a.get('reuse_cleared') is True or dd.source_cleared(store,a) for a in files)):
            return False
    return True


def run(store, request, desktop_lock=None):
    from campaign_file_holds import require_allowed
    from read_schedule import read_schedule
    from scene_proof_cache import proof_session
    # current-celebrity-only-r1: the one optional key; its exact shape is checked by celebrity_delivery_scope.
    if (not isinstance(request, dict) or set(request) - {'scope'} != {'job', 'signature', 'config_sha256', 'files'} or
            not isinstance(request.get('job'), str) or not request['job'] or
            any(not isinstance(request.get(k), str) or not re.fullmatch(r'[a-f0-9]{64}', request[k])
                for k in ('signature', 'config_sha256')) or
            not isinstance(request.get('files'), list) or not 1 <= len(request['files']) <= 100):
        raise ValueError('Exact bounded backfill request required')
    for item in request['files']:
        if (not isinstance(item, dict) or set(item) != {'asset_id', 'sha256'} or
                not isinstance(item.get('asset_id'), str) or not item['asset_id'] or
                not isinstance(item.get('sha256'), str) or not re.fullmatch(r'[a-f0-9]{64}', item['sha256'])):
            raise ValueError('Exact backfill file identity required')
    queue, cfg = store.inputs()
    if not desktop.uploads_enabled(cfg):
        raise ValueError('Desktop uploads are disabled')
    availability = cfg.get('desktop_delivery', {}).get('required_deliverable_availability', {})
    if availability.get('enabled') is not True:
        raise ValueError('Required deliverable backfill is not enabled')
    for name in ('folder-order-migration.json', 'facebook-month-migration.json'):
        path = store.root / 'data/state' / name
        if path.exists() and json.loads(path.read_text()).get('status') != 'completed':
            raise ValueError('Folder migration needs reconciliation before backfill')
    if subprocess.run(['pgrep', '-f', '/Google Drive.app/Contents/MacOS/Google Drive'],
                      capture_output=True).returncode != 0:
        raise ValueError('Google Drive desktop is not running')
    ids = [item['asset_id'] for item in request['files']]
    if not ids or len(ids) != len(set(ids)):
        raise ValueError('Unique exact files required')
    if request.get('config_sha256') != desktop.sha(store.root / 'config/workflow.json'):
        raise ValueError('Backfill configuration changed')
    import celebrity_delivery_scope as celebrity_scope
    scoped = celebrity_scope.requested(request)
    if scoped and request.get('scope') != {'revision': celebrity_scope.REVISION}:
        raise ValueError('Exact celebrity-only scope request required')
    with proof_session(dd.digest(cfg)):
        job = dd.get_job(store, request['job'])
        if job['review_signature'] != request['signature']:
            raise ValueError('Backfill selection changed')
        _, source = desktop.config_paths(cfg)
        live = read_schedule(source, cfg, posting_dates={job['date']}, excluded_graphic_tasks={'Simon'},required_graphic_task='Quentin',
                             excluded_production_modes={'real_original_footage'})
        expected = next((j for j in live['jobs'] if j['id'] == job['id']), {})
        if not desktop.source_matches(store, job, expected):
            raise ValueError('Backfill schedule source changed')
        candidates = {a['asset_id']: a for a in dd.delivery_files(job)}
        if any(item['asset_id'] not in candidates or
               candidates[item['asset_id']]['file']['sha256'] != item['sha256']
               for item in request['files']):
            raise ValueError('Backfill files differ from current delivery family')
        if not scoped and job.get('missing_scent_card_variants') and not _reviewed_photo_family(job, cfg, store):
            raise ValueError('Complete required card family before backfill delivery')
        scope = None
        if scoped:
            # A scoped request never evaluates, authorizes or enqueues whole-job acceptance.
            scope = celebrity_scope.authorize(store, job, request, cfg)
        else:
            with store.connect() as connection:
                result = automation_policy.evaluate(connection, cfg, job)
                if not result['accepted']:
                    raise ValueError('Backfill acceptance: ' + json.dumps(result))
                advisory = result['status'] == 'policy_accepted_advisory_visual_qa'
                basis = (cfg['desktop_delivery']['advisory_visual_qa']['authorization_basis']
                         if advisory else cfg['automation_policy']['authorization_basis'])
                dd.authorize_scope(connection, job,
                                   'policy_accepted_advisory_visual_qa' if advisory else 'policy_acceptance', basis)
                dd.enqueue(connection, job)
                if delivery_schedule.eligibility(connection, job, queue, cfg)['status'] != 'due':
                    raise ValueError('Backfill delivery is not due')
        # Authority writes above must commit before sealing; then decorate again
        # inside the seal so a pre-capture change cannot bless a stale job.
        extra = quality.dependency_paths(store, job, cfg, source)
        source_alias = Path(source) if Path(source).is_absolute() else store.root / source
        seal = quality.capture(store, [job['id']], extra_paths={job['id']: extra},
                               allowed_aliases={source_alias})
        job2 = dd.get_job(store, job['id'])
        if job2['review_signature'] != request['signature']:
            raise ValueError('Backfill selection changed before quality conclusion')
        candidates2 = {a['asset_id']: a for a in dd.delivery_files(job2)}
        if (set(candidates2) != set(candidates) or
                any(candidates2[k]['file']['sha256'] != candidates[k]['file']['sha256'] for k in candidates) or
                any(item['asset_id'] not in candidates2 or candidates2[item['asset_id']]['file']['sha256'] != item['sha256'] for item in request['files'])):
            raise ValueError('Backfill files changed before quality conclusion')
        if not scoped and job2.get('missing_scent_card_variants') and not _reviewed_photo_family(job2, cfg, store):
            raise ValueError('Backfill partial scope changed before quality conclusion')
        if quality.dependency_paths(store, job2, cfg, source) != extra:
            raise ValueError('Backfill input scope changed before quality conclusion')
        if scoped:
            # Same sealed inputs, but the authority is the typed five-card scope, never job acceptance.
            quality.verify(store, seal, job2['id'])
            if celebrity_scope.authorize(store, job2, request, cfg)['digest'] != scope['digest']:
                raise ValueError('Celebrity-only authority changed before planning')
            conclusion = None
        else:
            conclusion = quality.conclude(store, seal, job2, desktop.accepted(store, job2))
        job, candidates = job2, candidates2
        destination = desktop.destination(job, cfg)
        if scoped:
            # Only the exact requested dated slots' current owners; never the global journal reconcile.
            celebrity_scope.reconcile_exact(store, scope)
        else:
            desktop.reconcile_ids(store)
        plans = []
        for item in request['files']:
            require_allowed(store.root, cfg, job['id'], item['sha256'])
            plan = desktop.plan_file(store, job, candidates[item['asset_id']], destination)
            if plan:
                if scoped:
                    # Journal marker, rechecked by write_file and recovery; never a job-wide acceptance.
                    plan['celebrity_only_scope'] = celebrity_scope.marker(scope, request['config_sha256'])
                plans.append(plan)
        # celebrity-library-obligations-r1: committed before any dated write.
        celebrity = [(dd.asset_slot(candidates[item['asset_id']]), item['sha256']) for item in request['files']
                     if candidates[item['asset_id']].get('role') == 'celebrity']
        obligations = None
        if celebrity and cfg.get('desktop_delivery', {}).get('celebrity_library', {}).get('enabled'):
            import celebrity_library
            obligations = celebrity_library.record_obligations(store, job['id'], celebrity)
        transfers = []
        for plan in plans:
            if scoped:
                quality.verify(store, seal, job['id'])
                fresh = dd.get_job(store, job['id'])  # write_file re-derives the scoped authority itself
            else:
                fresh = quality.current(store, conclusion, job['id'])
            current = store.inputs()[1]
            if (fresh['review_signature'] != request['signature'] or
                    desktop.sha(store.root / 'config/workflow.json') != request['config_sha256'] or
                    not desktop.uploads_enabled(current) or
                    (not scoped and fresh.get('missing_scent_card_variants') and not _reviewed_photo_family(fresh, current, store))):
                raise ValueError('Backfill authority changed before write')
            with store.connect() as connection:
                if delivery_schedule.eligibility(connection, fresh, store.inputs()[0], current)['status'] != 'due':
                    raise ValueError('Backfill delivery window changed')
            live = read_schedule(source, current, posting_dates={fresh['date']}, excluded_graphic_tasks={'Simon'},required_graphic_task='Quentin',
                                 excluded_production_modes={'real_original_footage'})
            expected = next((j for j in live['jobs'] if j['id'] == fresh['id']), {})
            if not desktop.source_matches(store, fresh, expected):
                raise ValueError('Backfill source changed before write')
            require_allowed(store.root, current, fresh['id'], plan['sha256'])
            current_destination = desktop.destination(fresh, current)
            if (Path(plan['destination']).parent != current_destination or
                    plan['parent_id'] != fresh['route']['id']):
                raise ValueError('Backfill destination changed before write')
            transfers.append(desktop.write_file(store, plan))
        result = {'status': 'handed_to_drive', 'job': job['id'],
                'requested_files': len(ids), 'changed_files': len(plans), 'transfers': transfers,
                'partial': bool(job.get('delivery_partial')),
                'pending_roles': job.get('delivery_pending_roles', []),
                'partial_scope': job.get('delivery_partial_scope'),
                'coverage': job.get('delivery_coverage'),
                'deferred': job.get('delivery_deferred', {}),
                **({'celebrity_only_scope': scope} if scoped else {}),
                'cloud_verification': 'Local exact-byte handoff only; remote readback remains required'}
    # Reported separately: a waiting, held or blocked library mirror never changes the dated handoff. Every locked
    # handoff is a boundary that revalidates the open obligations, not only one that records new ones.
    library = {'obligations': obligations} if obligations is not None else None
    if desktop_lock is not None and (library is not None or result.get('status') == 'handed_to_drive'):
        import celebrity_library
        library = library or {}
        try:
            boundary = celebrity_library.consume_obligations(store, desktop_lock)
        except (ValueError, OSError, KeyError, TypeError) as exc:
            boundary = {'status': 'held', 'reason': str(exc)}
        if boundary.get('status') != 'no_obligations' or obligations is not None:  # an ordinary handoff stays silent
            library['boundary'] = boundary
    if library:
        result['celebrity_library'] = library
    return result

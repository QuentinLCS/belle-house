"""Additional celebrity copies, released only after their scheduled originals.

Called by the existing desktop worker. No model calls or connector writes.
Folder reservations and independent library slots protect against duplicates.
"""
import hashlib
import json
import re
from datetime import datetime
from pathlib import Path
import desktop_delivery as desktop
import drive_delivery as dd
import delivery_notifications
from media_qa import release_ready


def qa_passed(j,a):
    """Only cards whose own exact-file QA passed may enter the reusable library."""
    strict=dict(a)
    strict.pop('celebrity_advisory_gate',None)
    return release_ready(strict,j.get('review_context'),j.get('video_qa_policy'))


# celebrity-library-advisory-r1: a separate, opt-in library authority for future
# cards whose full finished-card QA failed only on visible visual defects. The
# strict default above is unchanged; this never relabels a card as passed.
ADVISORY_REVISION='celebrity-library-advisory-r1'
ADVISORY_EFFECTIVE_FROM='2026-10-14T00:00:00+07:00'
ADVISORY_SCOPE='full_card_native_mobile'


def _instant(text):
    value=datetime.fromisoformat(str(text))
    if value.tzinfo is None:raise ValueError('Timezone-aware timestamp required')
    return value


def advisory_authority(cfg):
    """Exact opt-in config, or None. Truthy look-alikes and earlier dates grant nothing."""
    p=(((cfg or {}).get('desktop_delivery') or {}).get('celebrity_library') or {}).get('advisory')
    if not isinstance(p,dict) or p.get('enabled') is not True or p.get('revision')!=ADVISORY_REVISION:return None
    basis=p.get('authorization_basis')
    if not isinstance(basis,str) or not basis.strip():return None
    try:
        if _instant(p.get('effective_from'))!=_instant(ADVISORY_EFFECTIVE_FROM):return None
    except (ValueError,TypeError):return None
    authority={'revision':ADVISORY_REVISION,'authorization_basis':basis,'effective_from':p['effective_from']}
    return {**authority,'signature':dd.digest(authority)}


def current_assignment(store,j,cfg):
    """Fresh scoped source proof: trimmed Quentin on the queued and live row, same owner."""
    from assignment_delivery_source import snapshot,owner_matches
    queue=store.inputs()[0]
    hits=[x for x in queue.get('jobs',[]) if x.get('id')==j['id']]
    if len(hits)!=1:raise ValueError('Current queued job missing or ambiguous')
    raw=hits[0]
    if str((raw.get('source_assignment') or {}).get('raw_assignment') or '').strip()!='Quentin':
        raise ValueError('Library advisory requires a current Quentin assignment')
    if raw.get('production_mode')=='real_original_footage':raise ValueError('Real-footage rows are excluded')
    if raw.get('source_row')!=j.get('source_row'):raise ValueError('Queued source row differs')
    _,source=desktop.config_paths(cfg)
    live=snapshot(source,cfg,[raw]);row=live['expected'].get(j['id'])
    if live['held_dates'] or not owner_matches(raw,row):raise ValueError('Live source row, date, slot or product differs')
    if row.get('production_mode')=='real_original_footage':raise ValueError('Real-footage rows are excluded')
    projection=((live['dates'].get(raw['date']) or {}).get('delivery_header_projection') or {})
    values=[v for v in projection.get('assignment_values') or [] if v.get('source_row')==raw['source_row']]
    if len(values)!=1 or str(values[0].get('raw_assignment') or '').strip()!='Quentin':
        raise ValueError('Live Graphic Task is not exactly Quentin')
    if not desktop.source_matches(store,j,row):raise ValueError('Live brief changed')
    return {'source_row':raw['source_row'],'raw_assignment':'Quentin','brief_revision':row.get('brief_revision'),
            'source_sha256':live['source_sha256']}


def _critical_review(store,qa,digest,context,effective):
    ref=qa.get('independent_critical_review')
    if not isinstance(ref,dict) or not ref.get('path') or not ref.get('sha256') or not ref.get('checked_at'):
        raise ValueError('Pinned independent full-card critical review required')
    if _instant(ref['checked_at'])<effective:raise ValueError('Critical review predates the library advisory authority')
    root=store.root.resolve();path=(store.root/ref['path']).resolve()
    if not path.is_relative_to(root) or not path.is_file() or hashlib.sha256(path.read_bytes()).hexdigest()!=ref['sha256']:
        raise ValueError('Critical review bytes changed or missing')
    review=json.loads(path.read_text())
    entries=[o for o in review.get('outputs',[]) if (o.get('file') or {}).get('sha256')==digest]
    if (review.get('scope')!=ADVISORY_SCOPE or review.get('context')!=context or review.get('quality_pass_claimed') is True
            or len(entries)!=1 or entries[0].get('scope')!=ADVISORY_SCOPE or entries[0].get('critical_findings')!=[]
            or not isinstance(entries[0].get('critical_findings'),list)):
        raise ValueError('Critical review does not clear this exact full card')
    return {'path':ref['path'],'sha256':ref['sha256'],'checked_at':ref['checked_at']}


def full_card_advisory(store,j,a,cfg,authority):
    """r130 full-card advisory evidence for one exact celebrity card, QA passed or failed; raises with the hold reason."""
    import celebrity_advisory
    from set_palette_qa import release_ready as palette_ready
    from bottle_scale_qa import release_ready as scale_ready
    from fourth_closed_box_qa import release_ready as closed_box_ready
    from fifth_photo_qa import release_ready as fifth_ready
    context=j.get('review_context');digest=(a.get('file') or {}).get('sha256')
    effective=_instant(authority['effective_from'])
    if a.get('role')!='celebrity' or not digest:raise ValueError('Exact celebrity card required')
    if dd.fallback_grant(j,cfg):raise ValueError('Fallback-released celebrity cards stay out of the library')
    if not all(gate(a,context) for gate in (palette_ready,scale_ready,closed_box_ready,fifth_ready)):
        raise ValueError('Non-card release gate failed')
    qa=a.get('qa') or {}
    if qa.get('status') not in {'passed','failed'} or qa.get('sha256')!=digest or qa.get('context')!=context:
        raise ValueError('Recorded current exact-file card QA required')
    if qa.get('scope')=='logo_only_with_unchanged_source_evidence' or qa.get('inspection_scope')!=ADVISORY_SCOPE:
        raise ValueError('Fresh full-card native/mobile QA required, not logo-only review')
    if not isinstance(qa.get('critical_findings'),list) or qa['critical_findings']!=[]:
        raise ValueError('Explicit empty critical_findings required')
    if not qa.get('checked_at') or _instant(qa['checked_at'])<effective:
        raise ValueError('Card QA predates the library advisory authority')
    review=_critical_review(store,qa,digest,context,effective)
    # Re-run source proof live; a stored gate is never trusted as library authority.
    gate=celebrity_advisory.evaluate(store,j,a,context,cfg)
    if gate.get('ok') is not True:raise ValueError('Source proof failed: '+'; '.join(gate.get('issues') or ['unknown']))
    celeb=store.evidence(j['id']).get('celebrity_assessment') or {}
    profiles=json.loads((store.root/'config/export-profiles.json').read_text())['profiles']
    required=sorted(n for n,p in profiles.items() if not p.get('optional'))
    selected=(celeb.get('portrait_source') or {}).get('profiles',required)
    if sorted(selected)!=required or len(selected)!=len(set(selected)):
        raise ValueError('Portrait inspection must cover all five card crops')
    if not (celeb.get('portrait_quality') or {}).get('crops_digest'):raise ValueError('Portrait crops_digest required')
    return {'mode':'advisory','revision':authority['revision'],'authorization_basis':authority['authorization_basis'],
            'effective_from':authority['effective_from'],'authority_signature':authority['signature'],
            'qa_status_preserved':qa['status'],'known_defects_preserved':list(qa.get('known_defects') or []),
            'critical_findings':[],'inspection_scope':ADVISORY_SCOPE,'qa_checked_at':qa['checked_at'],
            'independent_critical_review':review,'source_gate_revision':gate.get('revision'),
            'assignment':current_assignment(store,j,cfg),'quality_pass_claimed':False}


def library_eligibility(store,j,a,cfg,advisory=False):
    """Strict QA pass first; else, only for explicitly scoped current-run jobs, the opt-in
    advisory authority. None: not eligible (strict default). Raises ValueError when the
    advisory authority holds the card."""
    if qa_passed(j,a):return {'mode':'qa_passed'}
    authority=advisory_authority(cfg) if advisory else None
    if not authority:return None
    return full_card_advisory(store,j,a,cfg,authority)


def init(c):
    c.execute('''CREATE TABLE IF NOT EXISTS celebrity_library_folders(
        path TEXT PRIMARY KEY,parent_id TEXT NOT NULL,status TEXT NOT NULL,
        inode INTEGER,remote_id TEXT)''')

def summary(c,j,cfg=None):
    assets=[a for a in dd.delivery_files(j) if a['role']=='celebrity']
    if 'celebrity' in j.get('delivery_pending_roles',[]):
        return {'required':0,'handed_to_drive':0,'status':'celebrity_pending'}
    strict=all(qa_passed(j,a) for a in assets)
    if assets and not strict and not advisory_authority(cfg):
        # e.g. an explicit fallback release: dated folder only, never the library.
        return {'required':0,'handed_to_drive':0,'status':'not_eligible_qa_not_passed'}
    handed=advisory=0
    tables_ready=c.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='desktop_slots'").fetchone()
    for a in assets if tables_ready else []:
        row=c.execute('SELECT t.sha256,t.status,t.body FROM desktop_slots s JOIN desktop_transfers t ON t.id=s.transfer_id WHERE s.job=? AND s.slot=?',
                      (j['id'],'library:'+dd.asset_slot(a))).fetchone()
        if row and row['status'] in ('handed_to_drive','cloud_verified') and a.get('file') and row['sha256']==a['file']['sha256']:
            handed+=1
            if (json.loads(row['body'] or '{}').get('library_advisory') or {}).get('revision')==ADVISORY_REVISION:advisory+=1
    if not strict:
        # The dashboard cannot re-run live source proof; it only reports advisory
        # receipts and never shows these copies as QA-passed.
        return {'required':len(assets),'handed_to_drive':handed,'advisory':advisory,'quality_pass_claimed':False,
                'status':'advisory_handed_to_drive' if handed==len(assets)==advisory else 'advisory_pending'}
    return {'required':len(assets),'handed_to_drive':handed,
            'status':'not_required' if not assets else 'handed_to_drive' if handed==len(assets) else 'pending'}


def component(text):
    value=re.sub(r'[/\\\x00-\x1f]', '-', str(text or '')).strip(' .')
    if not value or len(value.encode())>230:raise ValueError('Missing or oversized celebrity library folder name')
    return value


def ensure_folder(store,parent,parent_id,name,dry_run=False):
    """Bind new directories after Drive assigns IDs; never adopt unknown ones."""
    path=parent/component(name)
    if path.is_symlink() or path.parent!=parent or not path.resolve().is_relative_to(parent.resolve()):
        raise ValueError('Unsafe celebrity library path')
    if desktop.drive_id(parent)!=parent_id:raise ValueError('Celebrity library parent identity changed')
    with store.connect() as c:
        init(c)
        row=c.execute('SELECT * FROM celebrity_library_folders WHERE path=?',(str(path),)).fetchone()
        if row:
            if row['parent_id']!=parent_id or row['status']=='reserved':
                raise ValueError('Celebrity folder reservation needs reconciliation')
            if not path.is_dir() or path.stat().st_ino!=row['inode']:
                raise ValueError('Celebrity folder missing or replaced')
            try:remote=desktop.drive_id(path)
            except OSError:return None
            if row['remote_id'] and remote!=row['remote_id']:raise ValueError('Celebrity folder Drive ID changed')
            if not dry_run:c.execute("UPDATE celebrity_library_folders SET status='bound',remote_id=? WHERE path=?",(remote,str(path)))
            return path,remote
        if path.exists():raise ValueError('Unrecorded celebrity folder exists; reconcile before using it')
        if dry_run:return None
        c.execute('INSERT INTO celebrity_library_folders VALUES(?,?,?,?,?)',(str(path),parent_id,'reserved',None,None))
    path.mkdir() # Exclusive; interrupted reservations never silently retry.
    with store.connect() as c:
        c.execute("UPDATE celebrity_library_folders SET status='created',inode=? WHERE path=?",(path.stat().st_ino,str(path)))
    return ensure_folder(store,parent,parent_id,name)


def library_destination(store,j,cfg,dry_run=False):
    root,_=desktop.config_paths(cfg)
    info=j.get('celebrity',{})
    # This is a second destination for already accepted, released cards, not
    # a separate editorial approval. In particular, campaign associations and
    # advisory evidence policies must not pass the day route but fail here.
    # sync_library rechecks acceptance, current source and original exact bytes.
    component(info.get('person'))
    component(j.get('evidence',{}).get('product_name'))
    return ensure_folder(store,root,dd.ROOT_ID,'Celebrities',dry_run)


def filename(j,a):
    person=component(j.get('celebrity',{}).get('person'))
    product=component(j.get('evidence',{}).get('product_name'))
    profile=a.get('export_profile','')
    if not re.fullmatch('[a-z0-9-]+',profile):raise ValueError('Invalid celebrity format')
    suffix=Path(a['path']).suffix.lower()
    if suffix not in ('.png','.jpg','.jpeg'):raise ValueError('Celebrity library requires a finished image')
    return component(f"{person} - {product} - {j['date']} - {j['slot'].title()} - {desktop.format_label(profile)}{suffix}")


def original_released(store,j,a,cfg):
    dest=desktop.destination(j,cfg)
    with store.connect() as c:old=desktop.old_slot(c,j,a)
    if not old or old.get('sha256')!=a['file']['sha256'] or not old.get('remote_id'):return False
    path=dest/old['destination_name']
    if path.is_symlink() or not path.is_file():raise ValueError('Scheduled celebrity file is missing')
    if desktop.drive_id(path)!=old['remote_id'] or desktop.sha(path)!=old['sha256']:
        raise ValueError('Scheduled celebrity copy changed; library update held')
    return True


def _accepted(store,j,scoped):
    """Whole-job acceptance, or (scoped current-run mirrors only) the exact current-celebrity-only-r1
    dated handoff proof re-derived from fresh state; never a job-wide acceptance."""
    if desktop.accepted(store,j):return True
    if not scoped:return False
    from celebrity_delivery_scope import dated_proof
    return dated_proof(store,j)


def sync_library(store,cfg,expected,dry_run=False,job_ids=None):
    """job_ids None: the worker's existing strict, all-jobs pass. An explicit job_ids set
    scopes the pass to those current-run jobs and alone enables the advisory authority."""
    if not cfg.get('desktop_delivery',{}).get('celebrity_library',{}).get('enabled'):return {'status':'disabled'}
    results={};scoped=job_ids is not None
    jobs=store.state()['jobs']
    if scoped:
        jobs=[j for j in jobs if j['id'] in job_ids]
        results.update({x:{'status':'unknown_job'} for x in sorted(set(job_ids)-{j['id'] for j in jobs})})
    for j in jobs:
        assets=[a for a in dd.delivery_files(j) if a['role']=='celebrity']
        if not assets:continue
        if not _accepted(store,j,scoped):
            if scoped:results[j['id']]={'status':'not_accepted'}
            continue
        modes,failed,held=[],[],{}
        for a in assets:
            try:mode=library_eligibility(store,j,a,cfg,advisory=scoped)
            except (ValueError,TypeError,KeyError,OSError) as exc:mode=None;held[a.get('export_profile')]=str(exc)
            else:
                if mode is None:failed.append(a.get('export_profile'))
            modes.append(mode)
        if failed:
            # A fallback-released card keeps its failed QA; it stays out of the library.
            results[j['id']]={'status':'skipped_qa_not_passed','formats':failed,
                'reason':'Celebrity card did not pass exact-file QA; only its dated fallback copy may be released.'}
            continue
        if held:
            results[j['id']]={'status':'held_library_advisory','formats':held,
                'reason':'Opt-in library advisory proof is incomplete; the dated copy is unaffected.'}
            continue
        try:
            if not desktop.source_matches(store,j,expected.get(j['id'],{})):
                results[j['id']]={'status':'source_changed'};continue
            # No advance release or catch-up exception: mirror only exact files
            # already released through the normal dated route and timing gate.
            if not all(original_released(store,j,a,cfg) for a in assets):
                results[j['id']]={'status':'waiting_for_scheduled_delivery'};continue
            target=library_destination(store,j,cfg,dry_run)
            if not target:
                results[j['id']]={'status':'waiting_for_folder_identity'};continue
            dest,parent_id=target
            plans=[]
            for a,mode in zip(assets,modes):
                body=desktop.plan_file(store,j,a,dest,library=True,parent_id=parent_id,filename=filename(j,a))
                if not body:continue
                body['library_eligibility']=mode
                if mode['mode']=='advisory':body.update(library_advisory=mode,quality_pass_claimed=False)
                plans.append(body)
            done=[]
            for body in plans:
                if dry_run:continue
                fresh=dd.get_job(store,j['id']);current_cfg=store.inputs()[1]
                if (not desktop.uploads_enabled(current_cfg)
                    or not current_cfg['desktop_delivery'].get('celebrity_library',{}).get('enabled')
                    or not _accepted(store,fresh,scoped) or fresh['review_signature']!=body['signature']):
                    raise ValueError('Acceptance or feedback changed before celebrity library delivery')
                current_assets={a['asset_id']:a for a in dd.delivery_files(fresh)}
                a=current_assets[body['asset_id']]
                planned=body.pop('library_eligibility')
                if dd.digest(library_eligibility(store,fresh,a,current_cfg,advisory=scoped))!=dd.digest(planned):
                    raise ValueError('Celebrity card QA or library advisory authority changed')
                if not original_released(store,fresh,a,current_cfg):raise ValueError('Scheduled original no longer current')
                if library_destination(store,fresh,current_cfg)!=(dest,parent_id):raise ValueError('Library destination changed')
                if not done:
                    delivery_notifications.notify_once(store,current_cfg,
                        'celebrity-library:'+dd.digest([[p['job'],p['slot'],p['sha256'],p['parent_id']] for p in plans]),
                        'Belle House · Upload starting',f"Celebrity library · {fresh['celebrity']['person']} · {len(plans)} files. Google Drive will sync them.")
                done.append(desktop.write_file(store,body))
            advisory={a.get('export_profile'):{k:m[k] for k in ('qa_status_preserved','known_defects_preserved','revision')}
                      for a,m in zip(assets,modes) if m['mode']=='advisory'}
            status='planned' if dry_run else 'handed_to_drive'
            results[j['id']]={'status':status+'_advisory' if advisory else status,'changed_files':len(plans),'transfers':done,'folder':str(dest),'parent_id':parent_id,
                **({'library_advisory':advisory,'quality_pass_claimed':False} if advisory else {})}
        except (ValueError,OSError) as exc:
            results[j['id']]={'status':'blocked','reason':str(exc)}
            if not dry_run:
                delivery_notifications.notify_once(store,cfg,'celebrity-library-blocked:'+dd.digest([j['id'],str(exc)]),
                    'Belle House · Celebrity library needs attention','A library copy was held. The dated originals are unchanged.')
    return results


def mirror_processed(store,job_ids,dry_run=False,exact=None):
    """Mirror only the explicit current-run jobs; never scans the queue or the transfer journal.
    `exact` (optional (job, dated slot, sha256) descriptors) binds only those exact current dated
    transfers' Drive IDs first. The dated originals must already be released; a held mirror never
    affects them."""
    from zoneinfo import ZoneInfo
    from datetime import date
    from assignment_delivery_source import snapshot,owner_matches
    ids=frozenset(x for x in job_ids or () if isinstance(x,str) and x)
    if not ids:return {'status':'no_processed_jobs'}
    queue,cfg=store.inputs()
    if not cfg.get('desktop_delivery',{}).get('celebrity_library',{}).get('enabled'):return {'status':'disabled'}
    zone=ZoneInfo(cfg.get('delivery_policy',{}).get('timezone','Asia/Ho_Chi_Minh'))
    today=datetime.now(zone).date()
    raw=[x for x in queue['jobs'] if x['id'] in ids]
    past={x['id'] for x in raw if date.fromisoformat(x['date'])<today}
    raw=[x for x in raw if x['id'] not in past]
    if not raw:return {'status':'no_current_jobs','past_date_not_mirrored':sorted(past)}
    _,source=desktop.config_paths(cfg)
    live=snapshot(source,cfg,raw)
    expected={x['id']:live['expected'][x['id']] for x in raw
              if x['date'] not in live['held_dates'] and owner_matches(x,live['expected'].get(x['id']))}
    current=frozenset(x['id'] for x in raw)
    if exact and not dry_run:
        for job,slot,sha in exact:
            if job in current:bind_exact_id(store,job,slot,sha)  # never past-dated or out-of-scope jobs
    jobs=sync_library(store,cfg,expected,dry_run=dry_run,job_ids=current)
    return {'status':'checked','jobs':jobs,'past_date_not_mirrored':sorted(past),'quality_pass_claimed':False}


# celebrity-library-obligations-r1 (r3 repair): a durable, exact (job, slot, sha256) mirror obligation
# recorded before a required dated celebrity write. Each locked run revalidates every open obligation
# against the current dated slot owner, binds only that exact transfer's Drive ID, mirrors a job once
# when all of its obligations verify now, and consumes only on proof that each exact sha owns its
# library slot. No global reconcile, polling, queue/journal scan or automatic retry; dry runs never write.
OBLIGATION_OPEN=('pending','activated','mirroring')


def _table(c):
    return bool(c.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='celebrity_library_obligations'").fetchone())


def init_obligations(c):
    c.execute('''CREATE TABLE IF NOT EXISTS celebrity_library_obligations(
        job TEXT NOT NULL,slot TEXT NOT NULL,sha256 TEXT NOT NULL,status TEXT NOT NULL,
        transfer_id TEXT,recorded_at TEXT NOT NULL,updated TEXT NOT NULL,result TEXT,
        PRIMARY KEY(job,slot,sha256))''')


def record_obligations(store,job,files):
    """Commit before the dated write so a crash after the handoff cannot lose the mirror."""
    with store.connect() as c:
        init_obligations(c);now=dd.stamp();out=[]
        for slot,sha in files:
            if slot.startswith('library:'):raise ValueError('Obligations bind dated slots only')
            c.execute("UPDATE celebrity_library_obligations SET status='superseded',updated=?,result=? WHERE job=? AND slot=? AND sha256!=? AND status IN ('pending','activated')",
                      (now,json.dumps({'reason':'newer bytes recorded for this dated slot'}),job,slot,sha))
            c.execute("INSERT OR IGNORE INTO celebrity_library_obligations VALUES(?,?,?,'pending',NULL,?,?,NULL)",(job,slot,sha,now,now))
            out.append(dict(c.execute('SELECT job,slot,sha256,status FROM celebrity_library_obligations WHERE job=? AND slot=? AND sha256=?',(job,slot,sha)).fetchone()))
    return out


def _owner(c,job,slot):
    """The one transfer currently owning this exact dated slot (a single keyed lookup, never a scan)."""
    return c.execute('SELECT t.id,t.job,t.slot,t.sha256,t.status,t.body FROM desktop_slots s JOIN desktop_transfers t ON t.id=s.transfer_id WHERE s.job=? AND s.slot=?',(job,slot)).fetchone()


def verify_exact(c,job,slot,sha):
    """Read-only proof for one exact obligation. Returns (state, transfer_id, detail):
    ready (owned, same bytes locally, recorded Drive ID unchanged), unbound (owned, same bytes, no ID yet),
    waiting (no owner or ID unreadable), superseded (owner holds other bytes) or held (changed copy)."""
    if slot.startswith('library:'):return 'held',None,'library slots are never obligations'
    row=_owner(c,job,slot)
    if not row:return 'waiting',None,'no dated transfer owns this slot yet'
    body=json.loads(row['body'] or '{}')
    if row['job']!=job or row['slot']!=slot or body.get('job',job)!=job or body.get('slot',slot)!=slot:return 'held',row['id'],'slot owner identity differs'
    if row['sha256']!=sha or body.get('sha256',sha)!=sha:return 'superseded',row['id'],'dated slot now holds different bytes'
    if row['status'] not in ('handed_to_drive','cloud_verified'):return 'waiting',row['id'],'dated transfer not yet handed'
    from desktop_name_migration import effective_receipt
    try:body=effective_receipt(c,row['id'],body)  # an authenticated same-ID rename names the current file
    except ValueError as exc:return 'held',row['id'],'filename migration unresolved: '+str(exc)
    path=Path(body.get('destination') or '')
    try:
        if not body.get('destination') or path.is_symlink() or not path.is_file():return 'held',row['id'],'dated copy missing'
        if desktop.sha(path)!=sha:return 'held',row['id'],'dated copy bytes changed'
        if not body.get('remote_id'):return 'unbound',row['id'],'Drive ID not bound yet'
        if desktop.drive_id(path)!=body['remote_id']:return 'held',row['id'],'dated copy Drive ID changed'
    except OSError as exc:return 'waiting',row['id'],'Drive identity unreadable: '+str(exc)
    return 'ready',row['id'],'exact dated copy bound'


def bind_exact_id(store,job,slot,sha):
    """Bind the Drive ID of exactly one current dated transfer (never another row). Returns the verify state."""
    with store.connect() as c:
        state,token,detail=verify_exact(c,job,slot,sha)
        if state!='unbound':return state,token,detail
        row=_owner(c,job,slot);body=json.loads(row['body'])
        try:remote=desktop.drive_id(Path(body['destination']))
        except OSError as exc:return 'waiting',token,'Drive has not assigned an ID: '+str(exc)
        updated=dict(body,remote_id=remote)
        c.execute('UPDATE desktop_transfers SET body=?,updated=? WHERE id=? AND body=?',(json.dumps(updated),dd.stamp(),token,row['body']))
        if c.execute('SELECT changes()').fetchone()[0]!=1:return 'waiting',token,'transfer changed during bind'
    with store.connect() as c:return verify_exact(c,job,slot,sha)


def _library_proof(c,o):
    row=c.execute('SELECT t.sha256,t.status FROM desktop_slots s JOIN desktop_transfers t ON t.id=s.transfer_id WHERE s.job=? AND s.slot=?',(o['job'],'library:'+o['slot'])).fetchone()
    return bool(row and row['sha256']==o['sha256'] and row['status'] in ('handed_to_drive','cloud_verified'))


def consume_obligations(store,desktop_lock,dry_run=False):
    """Locked boundary. Revalidates every open obligation now; a dry run reports would-be outcomes and writes nothing."""
    from desktop_prepared_delivery import require_lock
    require_lock(store,desktop_lock)
    with store.connect() as c:  # read-only when nothing was ever recorded
        if not _table(c) or not c.execute("SELECT 1 FROM celebrity_library_obligations WHERE status IN ('pending','activated','mirroring')").fetchone():
            return {'status':'no_obligations'}
        rows=[dict(r) for r in c.execute("SELECT * FROM celebrity_library_obligations WHERE status IN ('pending','activated','mirroring') ORDER BY job,slot,sha256")]
    def mark(o,status,result=None,token=None):
        if dry_run:return
        with store.connect() as c:
            c.execute('UPDATE celebrity_library_obligations SET status=?,updated=?,result=COALESCE(?,result),transfer_id=COALESCE(?,transfer_id) WHERE job=? AND slot=? AND sha256=? AND status=?',
                      (status,dd.stamp(),json.dumps(result,default=str) if result is not None else None,token,o['job'],o['slot'],o['sha256'],o['status']))
    results={};jobs={}
    for o in rows:jobs.setdefault(o['job'],[]).append(o)
    for job,items in sorted(jobs.items()):
        if any(o['status']=='mirroring' for o in items):
            # An interrupted earlier mirror is never retried automatically.
            for o in items:mark(o,'held',{'status':'interrupted_mirror','reason':'Reconcile the library slot before any new mirror'})
            results[job]={'status':'would_hold' if dry_run else 'held','reason':'interrupted_mirror'};continue
        states={}
        for o in items:
            if dry_run:
                with store.connect() as c:state,token,detail=verify_exact(c,o['job'],o['slot'],o['sha256'])
            else:state,token,detail=bind_exact_id(store,o['job'],o['slot'],o['sha256'])
            if o['status']=='activated' and token!=o['transfer_id']:state,detail='superseded','activated transfer no longer owns the dated slot'
            states[(o['slot'],o['sha256'])]=(state,token,detail)
            if state=='superseded':mark(o,'superseded',{'reason':detail},token)
            elif state=='held':mark(o,'held',{'reason':detail},token)
            elif state=='ready':
                if o['status']=='pending':mark(o,'activated',None,token)
            elif o['status']=='activated':mark(o,'pending',{'reason':'revalidation: '+detail})  # never stays activated unverified
        bad={k[0]:{'state':v[0],'reason':v[2]} for k,v in states.items() if v[0] in ('superseded','held')}
        if bad:
            # A replaced or changed format stops this run's mirror; valid siblings stay open and are
            # revalidated afresh at the next locked boundary (never consumed on this run's state).
            results[job]={'status':'would_hold' if dry_run else 'invalidated','formats':bad};continue
        waiting=sorted(k[0] for k,v in states.items() if v[0]!='ready')
        if waiting:
            results[job]={'status':'waiting_for_drive_id','pending_slots':waiting};continue
        if dry_run:results[job]={'status':'ready'};continue
        with store.connect() as c:
            c.execute("UPDATE celebrity_library_obligations SET status='mirroring',updated=? WHERE job=? AND status='activated'",(dd.stamp(),job))
        exact=[(o['job'],o['slot'],o['sha256']) for o in items]
        try:
            outcome=mirror_processed(store,[job],exact=exact)
            job_result=(outcome.get('jobs') or {}).get(job) or outcome
        except (ValueError,OSError,KeyError,TypeError) as exc:
            job_result={'status':'blocked','reason':str(exc)}
        with store.connect() as c:
            proven=all(_library_proof(c,o) for o in items)
            # Re-verify the dated copies too: a slot replaced during the mirror cannot be consumed.
            still=all(verify_exact(c,o['job'],o['slot'],o['sha256'])[0]=='ready' for o in items)
        ok=job_result.get('status') in ('handed_to_drive','handed_to_drive_advisory') and proven and still
        final='consumed' if ok else 'held'
        record=job_result if ok else {**job_result,'exact_library_proof':proven,'dated_still_exact':still}
        with store.connect() as c:
            c.execute("UPDATE celebrity_library_obligations SET status=?,updated=?,result=? WHERE job=? AND status='mirroring'",(final,dd.stamp(),json.dumps(record,default=str),job))
        results[job]={'status':final,'mirror':record}
    return {'status':'checked','dry_run':bool(dry_run),'jobs':results,'quality_pass_claimed':False}

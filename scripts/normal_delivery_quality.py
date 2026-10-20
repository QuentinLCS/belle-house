"""One genuine normal-job quality conclusion per tick; no across-tick reuse."""
import copy
import hashlib
import stat
from datetime import datetime, timezone
from pathlib import Path
from desktop_prepared_delivery import live_projection, STATIC_TABLES, AUTH_TABLES


def _sha(path):
    with path.open('rb') as f:
        return hashlib.file_digest(f,'sha256').hexdigest()


def _paths(store,job):
    root=store.root
    paths={root/p for p in ('config/workflow.json','data/queue.json','data/state/folder-routes.json',
        'data/state/source-use-audits.json','data/state/delivery-source-reconciliations.json')}
    paths.add(root/'data/state/reviews'/f'{job}.json')
    evidence=store.evidence(job)
    if evidence.get('reference_path'):paths.add(root/evidence['reference_path'])
    refs=list((evidence.get('bottle_references') or {}).get('views',[]))
    for kind in ('handbag_identity','jewelry_identity'):
        refs.extend((evidence.get(kind) or {}).get('references',[]))
    for ref in refs:
        raw=Path(ref['path']);paths.add(raw if raw.is_absolute() else root/raw)
    # This live gate's own code and accepted/source/timing decisions remain current.
    paths.update(root/'scripts'/name for name in ('normal_delivery_quality.py','desktop_delivery.py',
        'drive_delivery.py','automation_policy.py','assignment_delivery_source.py','read_schedule.py',
        'delivery_schedule.py','campaign_file_holds.py','desktop_transfer_identity.py','product_types.py'))
    return paths


def _record(path, allow_symlinks=False):
    # Permit legitimate aliases, but bind every link and its canonical target.
    def binding():
        links=[];cursor=path
        while cursor!=cursor.parent:
            if cursor.is_symlink():
                if not allow_symlinks:raise ValueError('Normal delivery authority symlink')
                st=cursor.lstat()
                links.append((str(cursor),str(cursor.readlink()),st.st_dev,st.st_ino,st.st_mtime_ns))
            cursor=cursor.parent
        return str(path.resolve()),links
    before_binding=binding();resolved=Path(before_binding[0])
    if not resolved.exists():
        if binding()!=before_binding:raise ValueError('Normal delivery authority changed during read')
        return {'sha256':None,'resolved':str(resolved),'links':before_binding[1],'allow_symlinks':allow_symlinks}
    before=resolved.stat()
    if not stat.S_ISREG(before.st_mode):raise ValueError('Normal delivery authority not regular')
    digest=_sha(resolved);after=resolved.stat()
    if (binding()!=before_binding or
            (before.st_dev,before.st_ino,before.st_size,before.st_mtime_ns)!=(after.st_dev,after.st_ino,after.st_size,after.st_mtime_ns)):
        raise ValueError('Normal delivery authority changed during read')
    return {'sha256':digest,'resolved':str(resolved),'inode':[after.st_dev,after.st_ino],'links':before_binding[1],'allow_symlinks':allow_symlinks}


def dependency_paths(store, job, cfg, source=None):
    """Pin released assets and selected inputs, never expand catalogue/review history."""
    import json
    import drive_delivery as dd
    paths={store.root/'data/state/output-archives'/(dd.digest(job['id'])+'.json'),
           store.root/'config/export-profiles.json',
           store.root/cfg.get('image_set_direction_policy',{}).get('context_ledger','data/state/image-context-history.json')}
    if source:paths.add(Path(source) if Path(source).is_absolute() else store.root/source)
    legacy=(cfg.get('image_qa_policy') or {}).get('legacy_registry')
    if legacy:paths.add(store.root/legacy)
    # Metadata proof files are sealed but only active execution documents expand.
    expand={'recipe','recipe_path','composition_spec','input','request','generation_binding',
            'scene_contract','contract_path','notes_spec'}
    leaf={'path','source_path','master_path','export_manifest','receipt_path','portrait_source_path',
          'portrait_quality_receipt','portrait_fit_receipt','celebrity_layout_receipt','layout_receipt','inventory_path'}
    stop={'assets','candidates','versions','visual_reviews','folder_listings','inventory',
          'research_references','bottle_references','handbag_identity','jewelry_identity'}
    documents=[];seen=set()
    def add(raw,base,descend=False):
        if not isinstance(raw,str) or not raw or '://' in raw:return
        raw=Path(raw);p=raw if raw.is_absolute() else store.root/raw
        if not p.exists() and (base/raw).exists():p=base/raw
        if not p.exists():
            # A delivered copy cleanup removed: seal its removal record and Drive proof once its exact Drive copy verifies.
            import delivered_bytes
            if delivered_bytes.record(store.root,p) is not None:
                try:delivered_bytes.resolve(store.root,p)
                except delivered_bytes.Unavailable as exc:raise ValueError('Active backfill input unavailable: '+str(exc)) from exc
                import output_archive
                rel=delivered_bytes._rel(store.root,p)
                paths.add(output_archive.cloud_copy_mapping_path(store.root,rel));paths.add(delivered_bytes._proof_path(store.root,rel))
                return
        if not p.is_file():raise ValueError('Active backfill input missing: '+str(p))
        paths.add(p)
        if descend and p.suffix=='.json':documents.append(p)
    def walk(value,base):
        if isinstance(value,dict):
            for key,item in value.items():
                if key in stop:continue
                if key=='source':
                    # Provenance prose is not a filesystem descriptor. Recipes
                    # use a typed {path, sha256} source, or an explicit file path.
                    if isinstance(item,dict):walk(item,base)
                    elif isinstance(item,str) and '://' not in item:
                        suffix=Path(item).suffix
                        if ('/' in item or (suffix and not any(c.isspace() for c in suffix)) or
                                (store.root/item).exists() or (base/item).exists()):add(item,base)
                    continue
                if key in leaf or key in expand:
                    if isinstance(item,str):add(item,base,key in expand)
                    elif isinstance(item,dict) and 'path' in item:add(item['path'],base,key in expand)
                    else:walk(item,base)
                else:walk(item,base)
        elif isinstance(value,list):
            for item in value:walk(item,base)
    released=dd.delivery_files(job)
    # Raw metadata is matched by id; rejected or historical assets stay out.
    ids={a['asset_id'] for a in released}
    for a in released:walk(a,store.root)
    for a in job.get('assets') or []:
        if a.get('id',a.get('asset_id')) in ids:walk(a,store.root)
    while documents:
        p=documents.pop()
        if p in seen:continue
        seen.add(p);walk(json.loads(p.read_text()),p.parent)
    paths.update(store.root/'scripts'/n for n in ('desktop_required_delivery.py','photo_family_partial.py','dashboard.py','output_archive.py'))
    return paths


def capture(store,jobs,extra_paths=None,allowed_aliases=None):
    return {'authority':live_projection(store,STATIC_TABLES+AUTH_TABLES),
            'files':{job:{str(p):_record(p, p in set(allowed_aliases or ())) for p in (_paths(store,job) | set((extra_paths or {}).get(job,())))} for job in jobs}}


def verify(store,seal,job):
    if live_projection(store,STATIC_TABLES+AUTH_TABLES)!=seal['authority']:raise ValueError('Normal delivery approval or feedback changed')
    for name,expected in seal['files'][job].items():
        if _record(Path(name), expected.get('allow_symlinks',False))!=expected:raise ValueError('Normal delivery source/identity/approval authority changed')


def conclude(store,seal,job,accepted):
    verify(store,seal,job['id'])
    if not accepted:raise ValueError('Normal job is not accepted')
    evidence=job.get('evidence') or {};refs=[]
    if evidence.get('reference_path') and not job.get('reference'):raise ValueError('Normal job authentic reference missing')
    if job.get('reference'):refs.append(job['reference'])
    refs.extend((evidence.get('bottle_references') or {}).get('views',[]))
    for kind in ('handbag_identity','jewelry_identity'):refs.extend((evidence.get(kind) or {}).get('references',[]))
    for ref in refs:
        path=Path(ref['path']);path=path if path.is_absolute() else store.root/path
        if seal['files'][job['id']].get(str(path),{}).get('sha256')!=ref.get('sha256'):raise ValueError('Actual authentic identity bytes differ from concluded job')
    import drive_delivery as dd
    return {'job':copy.deepcopy(job),'authority':seal,'accepted':True,'normal_quality_ready':dd.qa_ready(job)}



def live_authorized(store,job,quality_ready):
    # Quality was concluded once. Recheck only real approval bindings and time.
    import drive_delivery as dd
    import automation_policy as policy
    cfg=store.inputs()[1];at=datetime.now(timezone.utc)
    with store.connect() as c:
        if not dd.scope_current(c,job):return False
        if quality_ready and job.get('approval_current'):return True  # exact decision body is pinned above
        settings=policy.settings(c,cfg)
        row=c.execute('SELECT * FROM automation_reviews WHERE job=?',(job['id'],)).fetchone()
        status='policy_accepted_advisory_visual_qa' if policy.advisory_enabled(cfg) else 'policy_accepted'
        if quality_ready and settings['enabled'] and settings['workflow_approved'] and (settings['acceptance_only'] or settings['worker_available']) and row and row['status']==status and (row['signature'],row['decision_version'],row['settings_version'])==(job['review_signature'],job['decision']['version'],settings['version']):return True
        row=c.execute('SELECT * FROM drive_chat_authorizations WHERE job=?',(job['id'],)).fetchone()
        if quality_ready and row and row['signature']==job['review_signature'] and row['files_digest']==dd.scope_digest(job) and row['decision_version']==job['decision']['version'] and at<datetime.fromisoformat(row['expires_at']):return True
        if dd.fallback_scope_current(c,job):
            for grant in cfg.get('desktop_delivery',{}).get('fallback_exceptions',[]):
                try:expires=datetime.fromisoformat(grant.get('expires_at',''))
                except (TypeError,ValueError):continue
                if expires.tzinfo is not None and at<expires and grant.get('id') and grant.get('basis') and grant.get('job')==job['id'] and grant.get('signature')==job['review_signature'] and grant.get('context')==job['review_context'] and grant.get('files_digest')==dd.scope_digest(job) and grant.get('qa_digest')==dd.fallback_qa_digest(job) and grant.get('decision_version')==job['decision']['version']:return True
    return False

def current(store,conclusion,job_id):
    if conclusion.get('accepted') is not True or conclusion['job']['id']!=job_id:raise ValueError('Normal tick quality scope changed')
    verify(store,conclusion['authority'],job_id)
    if not live_authorized(store,conclusion['job'],conclusion['normal_quality_ready']):raise ValueError('Normal delivery authorization expired or revoked')
    return copy.deepcopy(conclusion['job'])

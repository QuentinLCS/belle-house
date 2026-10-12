"""Attended, exact-request folder creation by desktop_delivery only.

Creates leaf directories beneath already authenticated day parents. Does not
change routes, the source workbook, or existing directories. Pending Drive IDs
remain pending; local mkdir is not remote verification.
"""
import json
from datetime import date
from pathlib import Path
from folder_names import folder_names, perfume_folder_name, product_folder_name


def save(path, value):
    tmp = path.with_suffix('.tmp')
    tmp.write_text(json.dumps(value, indent=2, ensure_ascii=False) + '\n')
    tmp.replace(path)


def provision(root, cfg, request, *, dry_run=False, id_reader=None):
    if request.get('revision') == 'desktop-seasonal-folder-provision-r1':
        return provision_seasonal(root,cfg,request,dry_run=dry_run,id_reader=id_reader)
    if request.get('revision') == 'desktop-parent-folder-provision-r1':
        return provision_parents(root,cfg,request,dry_run=dry_run,id_reader=id_reader)
    import desktop_delivery as desktop
    import drive_delivery as dd
    id_reader = id_reader or desktop.drive_id
    if not desktop.uploads_enabled(cfg):
        raise ValueError('Desktop upload switches must be enabled')
    mount, source = desktop.config_paths(cfg)
    if request.get('revision') != 'desktop-folder-provision-r1' or not request.get('basis'):
        raise ValueError('Explicit folder provisioning request and basis required')
    if request.get('source_file_id') != cfg['source_file_id'] or request.get('source_sha256') != desktop.sha(source):
        raise ValueError('Provisioning source binding changed')
    entries = request.get('jobs')
    if not isinstance(entries, list) or not entries or len({x['job'] for x in entries}) != len(entries):
        raise ValueError('Unique explicit job scope required')
    queue = {x['id']: x for x in json.loads((root/'data/queue.json').read_text())['jobs']}
    from weekly_drive_retention import deny_job
    for entry in entries:deny_job(cfg, queue[entry['job']])
    token = dd.digest(request)
    journal = root/'data/state/folder-provisioning'/f'{token}.json'
    receipt = json.loads(journal.read_text()) if journal.exists() else {'request_digest':token, 'jobs':{}}
    plans = []
    targets = set()
    for entry in entries:
        job = queue.get(entry['job'])
        if not job or job.get('brief_revision') != entry.get('brief_revision'):
            raise ValueError('Current source row changed: '+entry['job'])
        review = json.loads((root/'data/state/reviews'/f"{job['id']}.json").read_text())
        if review.get('product_name') != entry.get('product_name') or not entry.get('product_name'):
            raise ValueError('Resolved product changed: '+job['id'])
        from product_types import product_type, validate_product_identity
        category = product_type(job)
        if category in ('handbag','jewelry'):
            identity = review.get(category + '_identity') or {}
            if (entry.get('product_type') != category or review.get('product_type') != category
                    or entry.get('product_identity_sha256') != dd.digest(identity)):
                raise ValueError('Provisioning exact product category/identity binding changed: ' + job['id'])
            validate_product_identity(identity, root)
        chain = entry.get('parent_chain')
        names = folder_names(date.fromisoformat(job['date']))
        if not isinstance(chain,list) or len(chain)!=4 or [x['name'] for x in chain]!=names:
            raise ValueError('Exact four-level parent chain required')
        existing = cfg['desktop_delivery'].get('verified_chains',{}).values()
        if not any(x[:4] == chain for x in existing):
            raise ValueError('Parent chain has not been authenticated in current config')
        parent = mount
        for expected in chain:
            parent = parent/expected['name']
            if parent.is_symlink() or not parent.is_dir() or not parent.resolve().is_relative_to(mount.resolve()) or id_reader(parent)!=expected['id']:
                raise ValueError('Parent missing, moved or renamed: '+str(parent))
        name = product_folder_name(job,entry['product_name'])
        if name != entry.get('folder_name'):
            raise ValueError('Requested leaf name differs from approved convention')
        target = parent/name
        if str(target) in targets:
            raise ValueError('Multiple requested jobs collide on the same leaf destination')
        targets.add(str(target))
        prior = receipt['jobs'].get(job['id'])
        if prior and prior.get('created') is True and not target.exists():
            raise ValueError('Previously provisioned folder disappeared; reconcile its identity before retry: '+str(target))
        if target.exists() and (not prior or prior.get('created') is not True):
            raise ValueError('Unowned existing folder collision: '+str(target))
        if target.is_symlink() or (target.exists() and not target.is_dir()):
            raise ValueError('Unsafe leaf destination')
        plans.append((job,entry,target,prior))
    if dry_run:
        return {'status':'validated','request_digest':token,'jobs':[{'job':j['id'],'path':str(p)} for j,e,p,r in plans]}
    journal.parent.mkdir(parents=True,exist_ok=True)
    for job,entry,target,prior in plans:
        if prior is None:
            receipt['jobs'][job['id']]={'path':str(target),'created':False,'status':'creating'}
            save(journal,receipt)
            target.mkdir()  # Never exist_ok; no adoption or renaming of old product folders.
            receipt['jobs'][job['id']].update(created=True,status='awaiting_drive_identity')
            save(journal,receipt)
        result=receipt['jobs'][job['id']]
        try:
            remote_id=id_reader(target)
        except OSError:
            # Preserve the bound ID privately for later identity comparison, but
            # never expose a usable route while the current identity is unknown.
            if result.get('id'):
                result['previously_bound_id']=result['id']
            for key in ('id','route','verified_chain'):
                result.pop(key,None)
            result['status']='awaiting_drive_identity'
        else:
            if not remote_id or ((result.get('id') or result.get('previously_bound_id')) and (result.get('id') or result.get('previously_bound_id'))!=remote_id):
                raise ValueError('Provisioned folder identity changed')
            route={'id':remote_id,'parent_id':entry['parent_chain'][-1]['id'],'level':'perfume','product_name':entry['product_name']}
            if job.get('product_type') in ('handbag','jewelry'):
                route.update(level='product',product_type=job['product_type'])
            result.update(status='local_identity_bound',id=remote_id,
                route=route,
                verified_chain=entry['parent_chain']+[{'name':entry['folder_name'],'id':remote_id}])
        save(journal,receipt)
    return {'status':'local_folder_provisioning','receipt':str(journal),**receipt,
            'cloud_verification':'Remote ID/name/parent readback remains required before root applies routes.'}

def provision_parents(root, cfg, request, *, dry_run=False, id_reader=None):
    """Create only missing canonical week/day parents under authenticated month."""
    import desktop_delivery as desktop
    import drive_delivery as dd
    from read_schedule import read_schedule
    from product_types import validate_product_identity
    id_reader = id_reader or desktop.drive_id
    if not desktop.uploads_enabled(cfg):
        raise ValueError('Desktop upload switches must be enabled')
    mount, source = desktop.config_paths(cfg)
    if set(request) != {'revision','basis','source_file_id','source_sha256','parent_chain','jobs'} or not request.get('basis'):
        raise ValueError('Exact attended parent provisioning request required')
    if request['source_file_id'] != cfg['source_file_id'] or request['source_sha256'] != desktop.sha(source):
        raise ValueError('Parent provisioning source changed')
    entries = request['jobs']
    if not isinstance(entries,list) or not entries or len(entries)>10 or len({e['job'] for e in entries})!=len(entries):
        raise ValueError('Unique bounded parent provisioning jobs required')
    queue = {j['id']:j for j in json.loads((root/'data/queue.json').read_text())['jobs']}
    from weekly_drive_retention import deny_job
    for entry in entries:deny_job(cfg, queue[entry['job']])
    dates = {queue[e['job']]['date'] for e in entries}
    live = read_schedule(source,cfg,posting_dates=dates,excluded_graphic_tasks={'Simon'},
                         excluded_production_modes={'real_original_footage'})
    rows = {j['id']:j for j in live['jobs']}
    parent_chain = request['parent_chain']
    if not isinstance(parent_chain,list) or len(parent_chain)!=2 or not any(chain[:2]==parent_chain for chain in cfg['desktop_delivery'].get('verified_chains',{}).values()):
        raise ValueError('Existing authenticated Facebook/month parent chain required')
    parent = mount
    for expected in parent_chain:
        if set(expected)!={'name','id'}:raise ValueError('Exact parent name/ID required')
        parent = parent/expected['name']
        if parent.is_symlink() or not parent.is_dir() or not parent.resolve().is_relative_to(mount.resolve()) or id_reader(parent)!=expected['id']:
            raise ValueError('Authenticated parent moved or changed')
    token = dd.digest(request)
    journal = root/'data/state/folder-provisioning'/('parents-'+token+'.json')
    receipt = json.loads(journal.read_text()) if journal.exists() else {'request_digest':token,'folders':{},'jobs':{}}
    authenticated_existing = {}
    for chain in cfg['desktop_delivery'].get('verified_chains',{}).values():
        if chain[:2] != parent_chain:continue
        here = parent
        for record in chain[2:4]:
            here = here/record['name'];key = str(here)
            if key in authenticated_existing and authenticated_existing[key] != record['id']:raise ValueError('Authenticated existing parent ID conflict')
            authenticated_existing[key] = record['id']
    targets = {};plans = []
    for entry in entries:
        if set(entry)!={'job','brief_revision','product_name','product_type','product_identity_sha256'}:
            raise ValueError('Exact row/product provisioning scope required')
        job=queue.get(entry['job']);current=rows.get(entry['job'])
        keys=('id','source_row','date','slot','product','brief_revision','source')
        if not job or not current or {k:job.get(k) for k in keys}!={k:current.get(k) for k in keys} or job['brief_revision']!=entry['brief_revision']:
            raise ValueError('Live row changed or assignment excluded')
        review=json.loads((root/'data/state/reviews'/f"{job['id']}.json").read_text())
        category=job.get('product_type');identity=review.get(str(category)+'_identity')
        if category not in ('handbag','jewelry') or review.get('product_type')!=category or entry['product_type']!=category or entry['product_name']!=review.get('product_name') or entry['product_identity_sha256']!=dd.digest(identity):
            raise ValueError('Current exact product identity changed')
        validate_product_identity(identity,root)
        names=folder_names(date.fromisoformat(job['date']))
        if names[:2]!=[e['name'] for e in parent_chain]:raise ValueError('Job uses another month/category parent')
        here=parent
        for name in names[2:]:
            here=here/name;key=str(here)
            if here.is_symlink() or not here.resolve().is_relative_to(mount.resolve()) or (here.exists() and not here.is_dir()):raise ValueError('Unsafe parent destination')
            prior=receipt['folders'].get(key)
            authenticated_id=authenticated_existing.get(key)
            if here.exists() and authenticated_id:
                if prior and (prior.get('id') or prior.get('previously_bound_id')) not in (None,authenticated_id):raise ValueError('Prior parent receipt identity differs from authenticated existing prefix')
                if id_reader(here)!=authenticated_id:raise ValueError('Authenticated existing parent identity changed')
            elif here.exists() and (not prior or not prior.get('created')):raise ValueError('Unowned existing parent collision')
            if prior and (prior.get('created') or prior.get('authenticated_existing')) and not here.exists():raise ValueError('Previously bound parent disappeared')
            if authenticated_id and not here.exists():raise ValueError('Authenticated existing parent disappeared')
            targets[key]=here
        plans.append((job,names,here))
    if dry_run:return {'status':'validated_parent_provision','request_digest':token,'folders':sorted(targets)}
    journal.parent.mkdir(parents=True,exist_ok=True)
    for key,target in sorted(targets.items(),key=lambda x:len(x[1].parts)):
        prior=receipt['folders'].get(key)
        if key in authenticated_existing:
            if not target.is_dir() or target.is_symlink() or id_reader(target)!=authenticated_existing[key]:raise ValueError('Authenticated parent changed before provisioning')
            receipt['folders'][key]={'path':key,'created':False,'authenticated_existing':True,'status':'local_identity_bound','id':authenticated_existing[key]};save(journal,receipt)
            continue
        if prior is None:
            receipt['folders'][key]={'path':key,'created':False,'status':'creating'};save(journal,receipt)
            target.mkdir()
            receipt['folders'][key].update(created=True,status='awaiting_drive_identity');save(journal,receipt)
        result=receipt['folders'][key]
        try:remote_id=id_reader(target)
        except OSError:
            if result.get('id'):result['previously_bound_id']=result.pop('id')
            result['status']='awaiting_drive_identity'
        else:
            if not remote_id or (result.get('id') or result.get('previously_bound_id')) not in (None,remote_id):raise ValueError('Created parent Drive identity changed')
            result.update(id=remote_id,status='local_identity_bound')
        save(journal,receipt)
    for job,names,target in plans:
        chain=list(parent_chain);here=parent;pending=False
        for name in names[2:]:
            here=here/name;record=receipt['folders'][str(here)]
            if record.get('status')!='local_identity_bound':pending=True;break
            chain.append({'name':name,'id':record['id']})
        receipt['jobs'][job['id']]={'status':'awaiting_drive_identity' if pending else 'local_parent_identity_bound','parent_chain':None if pending else chain,'path':str(target)}
    save(journal,receipt)
    return {'status':'local_parent_folder_provisioning','receipt':str(journal),**receipt,'cloud_verification':'Fresh remote ID/name/parent verification required before root registers parent chains. No product leaves or files created.'}


def provision_seasonal(root,cfg,request,*,dry_run=False,id_reader=None):
    """Exactly the source-row-86 editorial leaf; never a normal perfume identity."""
    import desktop_delivery as desktop
    import drive_delivery as dd
    import desktop_seasonal_graphic as seasonal
    from weekly_drive_retention import deny_job,deny_path
    id_reader=id_reader or desktop.drive_id
    keys={'revision','basis','source_file_id','source_sha256','group_source','parent_chain','folder_name'}
    seasonal.require(isinstance(request,dict) and set(request)==keys and isinstance(request['basis'],str) and request['basis'].strip()
                     and request['revision']=='desktop-seasonal-folder-provision-r1' and request['folder_name']==seasonal.LEAF,
                     'Exact seasonal leaf provisioning required')
    seasonal.require(desktop.uploads_enabled(cfg), 'Desktop uploads disabled')
    queue=json.loads((root/'data/queue.json').read_text());group=seasonal.group_for(queue,request['group_source'])
    seasonal.require(request['source_file_id']==cfg['source_file_id'] and request['source_sha256']==group['source_job']['source_sha256'], 'Seasonal provision source differs')
    seasonal.live_source(root,cfg,group)
    chain=seasonal.parent_chain(root,cfg,group)
    seasonal.require(request['parent_chain']==chain, 'Seasonal authenticated parent chain changed')
    deny_job(cfg,group['source_job']);mount,_=desktop.config_paths(cfg);parent=mount
    for expected in chain:
        parent=parent/expected['name']
        seasonal.require(not parent.is_symlink() and parent.is_dir() and parent.resolve().is_relative_to(mount.resolve()) and id_reader(parent)==expected['id'], 'Seasonal parent moved or changed')
    target=parent/seasonal.LEAF;deny_path(cfg,target)
    from obsolete_schedule_archive import deny_archived_target
    deny_archived_target(root,target)
    token=dd.digest(request);journal=root/'data/state/folder-provisioning'/f'{token}.json'
    receipt=json.loads(journal.read_text()) if journal.exists() else {'request_digest':token,'jobs':{}}
    prior=receipt['jobs'].get(seasonal.JOB)
    seasonal.require(not target.is_symlink() and (not target.exists() or target.is_dir()), 'Unsafe seasonal leaf')
    seasonal.require(not target.exists() or (prior and prior.get('created') is True), 'Unowned seasonal folder collision')
    seasonal.require(not (prior and prior.get('created') is True and not target.exists()), 'Previously provisioned seasonal leaf disappeared')
    if dry_run:return {'status':'validated','request_digest':token,'jobs':[{'job':seasonal.JOB,'path':str(target)}]}
    journal.parent.mkdir(parents=True,exist_ok=True)
    if prior is None:
        receipt['jobs'][seasonal.JOB]={'path':str(target),'created':False,'status':'creating','source_parent':seasonal.PARENT}
        save(journal,receipt);target.mkdir();receipt['jobs'][seasonal.JOB].update(created=True,status='awaiting_drive_identity');save(journal,receipt)
    result=receipt['jobs'][seasonal.JOB]
    try:remote=id_reader(target)
    except OSError:remote=None
    if not remote:
        if result.get('id'):result['previously_bound_id']=result.pop('id')
        result.pop('route',None);result.pop('verified_chain',None);result['status']='awaiting_drive_identity'
    if remote:
        seasonal.require((result.get('id') or result.get('previously_bound_id')) in (None,remote), 'Seasonal leaf Drive ID changed')
        result.update(id=remote,status='local_identity_bound',route={'id':remote,'parent_id':chain[-1]['id'],'level':'scheduled_editorial','source_revision':group['source_job']['brief_revision']},verified_chain=chain+[{'name':seasonal.LEAF,'id':remote}])
    save(journal,receipt)
    return {'status':'local_folder_provisioning','receipt':str(journal),**receipt,'cloud_verification':'Remote name/parent/ID readback required before editorial enrollment.'}

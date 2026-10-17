"""current-celebrity-only-r1: a root-requested dated delivery of exactly the five current celebrity
card profiles of one job, independent of whole-job acceptance.

Basis: the standing "every required deliverable gets an uploaded version" instruction (AGENTS r86),
the active r81 current-celebrity advisory and r130 library advisory authorities, and an explicit
root deliver-required request naming this scope. It never accepts the job, never picks base roles,
never clears feedback and never relabels QA: failed QA and known defects travel unchanged. Plan,
every write and the library mirror re-derive the same authority from fresh state.
"""
import json
import re
import drive_delivery as dd

REVISION='current-celebrity-only-r1'
PROFILES=('feed','feed-4x5','landscape','square','story')
BASE_KEYS={'job','signature','config_sha256','files'}


def require(value,message):
    if not value:raise ValueError(message)


def requested(request):
    return isinstance(request,dict) and 'scope' in request


def family(job):
    """The one current nominated celebrity format family, all five profiles, nothing else."""
    files=[a for a in dd.delivery_files(job) if a.get('role')=='celebrity']
    nominated=[a for a in job.get('delivery_assets') or [] if a.get('role')=='celebrity']
    require(len(nominated)==1,'Exactly one nominated current celebrity card family required')
    lead=nominated[0];keys=('format_family','export_manifest','export_manifest_sha256')
    require(all(lead.get(k) for k in keys),'Nominated celebrity family identity missing')
    require(sorted(a.get('export_profile') for a in files)==list(PROFILES),'Exactly the five current celebrity profiles required')
    require(len({a.get('asset_id') for a in files})==len(PROFILES),'Duplicate celebrity card')
    require(all(all(a.get(k)==lead.get(k) for k in keys) for a in files),'Celebrity profiles are not one current nominated family')
    return sorted(files,key=lambda a:a['export_profile'])


def authorize(store,job,request,cfg,at=None):
    """Typed scope for exactly this request, or ValueError. Never a whole-job acceptance."""
    import celebrity_advisory
    import celebrity_library
    import delivery_schedule
    require(isinstance(request,dict) and set(request)==BASE_KEYS|{'scope'} and request.get('scope')=={'revision':REVISION},
            'Exact celebrity-only scope request required')
    require(request['job']==job['id'] and request['signature']==job.get('review_signature'),'Celebrity-only request differs from the current job')
    require(not job.get('output_archive'),'Archived job')
    require(not job.get('pending_events'),'Feedback is pending for this job')
    require(celebrity_advisory.enabled(cfg),'Current celebrity advisory (r81) is not active')
    library=celebrity_library.advisory_authority(cfg)
    require(library,'Celebrity library advisory authority (r130) is not active')
    files=family(job)
    wanted=sorted((x.get('asset_id'),x.get('sha256')) for x in request['files'])
    require(wanted==sorted((a['asset_id'],(a.get('file') or {}).get('sha256')) for a in files),
            'Request must name exactly the five current celebrity files')
    with store.connect() as c:
        when=delivery_schedule.eligibility(c,job,store.inputs()[0],cfg,at)
    require(when.get('status')=='due','Celebrity-only delivery is not due: '+str(when.get('status')))
    members=[];qa={};assignment=None
    for a in files:
        require(not a.get('comments') and (a.get('review') or {}).get('choice') not in {'reject','clear'},'Celebrity feedback remains blocking')
        gate=celebrity_advisory.evaluate(store,job,a,job.get('review_context'),cfg)  # live, never a stored gate
        require(gate.get('ok') is True,'Current celebrity source proof failed: '+'; '.join(gate.get('issues') or ['unknown']))
        # r130 for this scope: full-card native/mobile QA and a pinned independent critical review for every card,
        # passed ones too (library_eligibility's strict QA-passed shortcut is only for the ordinary library path).
        mode=celebrity_library._advisory(store,job,a,cfg,library)  # raises with the hold reason
        require(mode is not None,'Celebrity card is not eligible')
        if mode.get('assignment'):assignment=mode['assignment']
        members.append({'asset_id':a['asset_id'],'profile':a['export_profile'],'slot':dd.asset_slot(a),'sha256':a['file']['sha256']})
        q=a.get('qa') or {}
        qa[a['export_profile']]={'status':q.get('status'),'known_defects':list(q.get('known_defects') or []),'mode':mode['mode']}
    assignment=assignment or celebrity_library.current_assignment(store,job,cfg)
    scope={'revision':REVISION,'job':job['id'],'signature':job['review_signature'],'review_context':job.get('review_context'),
           'family':{k:files[0][k] for k in ('format_family','export_manifest','export_manifest_sha256')},'files':members,
           'authorities':{'current_celebrity_advisory':celebrity_advisory.REVISION,'library_advisory':library['signature']},
           'assignment':{k:assignment.get(k) for k in ('source_row','raw_assignment','brief_revision')},
           'qa_preserved':qa,'quality_pass_claimed':False,'whole_job_accepted':False}
    return {**scope,'digest':dd.digest(scope)}


def reconcile_exact(store,scope):
    """Bind a missing Drive ID only for the transfer currently owning each exact requested dated slot
    (the preimage plan_file must replace), through the installed exact-owner binder. A slot with no
    owner needs nothing. No other transfer is selected, read or updated."""
    import celebrity_library
    out={}
    for f in scope['files']:
        with store.connect() as c:
            row=celebrity_library._owner(c,scope['job'],f['slot'])
        if not row or json.loads(row['body'] or '{}').get('remote_id'):
            out[f['slot']]='no_owner' if not row else 'bound'
            continue
        out[f['slot']]=celebrity_library.bind_exact_id(store,scope['job'],f['slot'],row['sha256'])[0]
    return out


def marker(scope,config_sha256):
    return {**scope,'config_sha256':config_sha256}


def request_from(mark):
    return {'job':mark['job'],'signature':mark['signature'],'config_sha256':mark['config_sha256'],
            'files':[{'asset_id':f['asset_id'],'sha256':f['sha256']} for f in mark['files']],'scope':{'revision':REVISION}}


def consistent(mark,body=None):
    """Structural, self-contained proof of a journal marker (no live state)."""
    require(isinstance(mark,dict) and mark.get('revision')==REVISION and mark.get('whole_job_accepted') is False
            and mark.get('quality_pass_claimed') is False,'Invalid celebrity-only marker')
    require(isinstance(mark.get('config_sha256'),str) and re.fullmatch(r'[a-f0-9]{64}',mark['config_sha256']),'Invalid celebrity-only marker')
    files=mark.get('files')
    require(isinstance(files,list) and sorted(f.get('profile') for f in files)==list(PROFILES)
            and all(str(f.get('slot','')).startswith('celebrity:') for f in files),'Celebrity-only marker files invalid')
    core={k:v for k,v in mark.items() if k not in ('digest','config_sha256')}
    require(mark.get('digest')==dd.digest(core),'Celebrity-only marker digest does not match its content')
    if body is not None:
        require(body.get('job')==mark['job'] and not str(body.get('slot','')).startswith('library:')
                and any(f['slot']==body.get('slot') and f['sha256']==body.get('sha256') for f in files),
                'Transfer is outside its celebrity-only scope')
    return mark


def recheck_before_write(store,body):
    """Fresh authority for exactly this transfer; any change since planning holds the write."""
    import desktop_delivery as desktop
    mark=consistent(body.get('celebrity_only_scope'),body)
    require(desktop.sha(store.root/'config/workflow.json')==mark['config_sha256'],'Configuration changed since the celebrity-only plan')
    fresh=dd.get_job(store,mark['job'])
    scope=authorize(store,fresh,request_from(mark),store.inputs()[1])
    require(scope['digest']==mark['digest'],'Celebrity-only authority changed before write')
    return scope


def recover_check(store,body):
    """Recovery restores nothing for an inconsistent marker; the live authority is reported, not required."""
    consistent(body.get('celebrity_only_scope'),body)


def dated_proof(store,job):
    """Library proof: all five current dated slots are owned by exact celebrity-only transfers whose
    authority still re-derives unchanged now. Rooted in the dated handoff, never in job acceptance."""
    try:
        files=family(job);marks=[]
        with store.connect() as c:
            for a in files:
                row=c.execute('SELECT t.sha256,t.status,t.body FROM desktop_slots s JOIN desktop_transfers t ON t.id=s.transfer_id WHERE s.job=? AND s.slot=?',
                              (job['id'],dd.asset_slot(a))).fetchone()
                if not row or row['status'] not in ('handed_to_drive','cloud_verified') or row['sha256']!=a['file']['sha256']:return False
                body=json.loads(row['body'] or '{}')
                marks.append(consistent(body.get('celebrity_only_scope'),body))
        if any(m['digest']!=marks[0]['digest'] for m in marks):return False
        return authorize(store,job,request_from(marks[0]),store.inputs()[1])['digest']==marks[0]['digest']
    except (ValueError,KeyError,TypeError,OSError):
        return False

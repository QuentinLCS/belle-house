"""Pure historical request verification inside existing ephemeral proof sessions."""
import importlib,json,ast
from datetime import datetime,timezone
from pathlib import Path
import scene_proof_cache as cache

CONTRACT_FIELDS={'avoid','composition','crop_guide','crop_plan','drive_reference_review','feedback_revision',
 'framing_guidance','generation_contract_revision','inspiration_selection','job','lighting','materials',
 'packaging_evidence','packaging_visible','palette','posting_date','product','product_inputs','product_type',
 'research_references','revision','role','scene','set_variety','source_binding','space',
 'targeted_composition_repair','week_comparison','handbag_identity','handbag_views','jewelry_identity','jewelry_views',
 'packaging_fallback_identity','production_worker_model'}
REQUEST_FIELDS={'schema','job','role','product','contract','feedback_revision','generation_contract_revision',
 'compiler_revision','prompt_sha256','model_inputs','research_only','tool_invocation','framing_guidance',
 'inspiration_selection','product_type','request_id','prompt_path','prepared_at'}
CODE_MODULES=('image_request','image_set_direction','handbag_photo','jewelry_photo','product_types',
 'drive_reference_review','inspiration_selection','generation_framing','image_crop_guide','fourth_packaging_fallback','scent_card_geometry','photo_set','fourth_closed_box_qa')
PIL_MODULES=('PIL.Image','PIL.ImageDraw','PIL.ImageFont','PIL.ImageFile','PIL.JpegImagePlugin','PIL.PngImagePlugin',
 'PIL._imaging','PIL._imagingft')

def local_import_paths(root,seeds,reader=None):
    pending=list(seeds);seen=set();paths=set();root=Path(root)
    while pending:
        name=pending.pop().split('.')[0]
        if name in seen:continue
        seen.add(name);source=root/'scripts'/(name+'.py');paths.add(source)
        if not source.is_file():continue
        if reader is not None:source=reader(source)
        for node in ast.walk(ast.parse(source.read_text())):
            if isinstance(node,ast.Import):names=[x.name for x in node.names]
            elif isinstance(node,ast.ImportFrom):names=[node.module] if node.module else []
            else:continue
            pending.extend(names)
    return paths

def dependencies(request_path,root,compiler_path,guard_paths=None):
    def tracked_resolve(path):
        lexical=Path(path)
        if not lexical.is_absolute():lexical=Path.cwd()/lexical
        resolved=lexical.resolve()
        if guard_paths is not None:
            for value in (lexical,resolved):guard_paths.add(value);guard_paths.update(value.parents)
        return resolved
    root=tracked_resolve(root);request_path=tracked_resolve(request_path);hashes={}
    def file(path,optional=False):
        path=tracked_resolve(path);key=str(path)
        if optional and not path.exists():hashes[key]='absent';return path
        if key not in hashes:hashes[key]=cache.fresh_sha(path)
        return path
    def read(path):return json.loads(file(path).read_text())
    def resolve(value,base):return tracked_resolve(Path(base)/value)
    r=read(request_path)
    if not isinstance(r,dict) or set(r)-REQUEST_FIELDS or r.get('schema')!='image-request-r1':raise ValueError('Uncacheable request schema')
    contract=file(resolve(r['contract']['path'],root));d=read(contract)
    if (not isinstance(d,dict) or set(d)-CONTRACT_FIELDS or d.get('revision') not in {'scene-contract-r4','scene-contract-r5'}):
        raise ValueError('Uncacheable compiler branch')
    # Outpainting, additive expansion and unknown future branches always run strict.
    file(resolve(r['prompt_path'],root))
    for entry in r['model_inputs']:file(resolve(entry['path'],root))
    for key in ('product_inputs','research_references','crop_guide'):
        for entry in d[key]:
            file(resolve(entry['path'],contract.parent))
            if entry.get('metadata'):file(resolve(entry['metadata']['path'],contract.parent))
    for key in ('handbag_identity','jewelry_identity'):
        for entry in (d.get(key) or {}).get('references',[]):file(resolve(entry['path'],root))
    review=d.get('drive_reference_review')
    if review:
        inventory_path=file(resolve(review['inventory_path'],contract.parent));inventory=read(inventory_path)
        for page in inventory['folder_listings']:
            file(resolve(page['path'],inventory_path.parent))
            for part in page.get('continuations') or []:file(resolve(part['path'],inventory_path.parent))
        for evidence in (inventory.get('drive_api_account') or {}).values():
            if isinstance(evidence,dict):file(resolve(evidence['path'],inventory_path.parent))
        for entry in inventory['visual_reviews']:
            file(resolve(entry['path'],inventory_path.parent))
            file(resolve(entry['download_receipt']['path'],inventory_path.parent))
        # preparing=False still checks selected observation against the actual clock.
        from drive_reference_review import _date
        now=datetime.now(timezone.utc)
        for entry in d['research_references']:
            if entry.get('drive_file_id') in review['selected_file_ids'] and _date(entry['reviewed_at'])>now:
                raise ValueError('Reference observation is in the future')
    if d.get('inspiration_selection'):file(resolve(d['inspiration_selection']['manifest_path'],contract.parent))
    config_path=file(root/'config/workflow.json',optional=True)
    config=read(config_path) if config_path.is_file() else {}
    file(root/config.get('image_set_direction_policy',{}).get('context_ledger','data/state/image-context-history.json'),optional=True)
    import image_crop_guide
    file(image_crop_guide.ROOT/'config/export-profiles.json')
    file(__file__);file(compiler_path)
    for name in CODE_MODULES+PIL_MODULES:file(importlib.import_module(name).__file__)
    # Static transitive local-import closure also covers already-imported modules
    # invisible to a cold-open audit. Overapproximate optional/dead branches.
    for candidate in local_import_paths(root,CODE_MODULES,reader=file):file(candidate,optional=True)
    file('/System/Library/Fonts/Supplemental/Arial.ttf')
    # Pillow native decoder/font engines link these bundled libraries. Pin every
    # regular bundled dylib and guard directory membership against new libraries.
    directory=Path(importlib.import_module('PIL._imaging').__file__).parent/'.dylibs'
    tracked_resolve(directory)
    for library in sorted(directory.iterdir()):
        if library.is_file():file(library)
    if guard_paths is not None:guard_paths.add(directory)
    # Historical replay reads NO usage registry or week-comparison glob.
    # Unsupported additive/edit branches are excluded by finite CONTRACT_FIELDS.

    return hashes

def verified_request(request_path,root,compiler_path,strict):
    if cache._active.get() is None:return strict()
    return cache.verified_replay({'kind':'pure_image_request_verification_r1',
        'request':str(Path(request_path).resolve()),'root':str(Path(root).resolve())},
        lambda:dependencies(request_path,root,compiler_path),strict)

# Experimental alternative: complete SHA proof at EACH validation boundary.
from contextvars import ContextVar
from contextlib import contextmanager
from copy import deepcopy
import stat
_boundary=ContextVar('pure_request_validation_boundary',default=None)

def _identity(path):
    try:
        st=Path(path).lstat()
        if stat.S_ISDIR(st.st_mode):return (st.st_dev,st.st_ino,st.st_mode,tuple(sorted(x.name for x in Path(path).iterdir())) if Path(path).name=='.dylibs' else None)
        return (st.st_dev,st.st_ino,st.st_size,st.st_mtime_ns,st.st_ctime_ns,st.st_mode)
    except FileNotFoundError:return None

def _identities(paths):
    return {str(p):_identity(p) for p in paths}

def _guard_paths(hashes):
    paths=set()
    for name in hashes:
        p=Path(name);paths.add(p);paths.update(p.parents)
    return paths

def _clock(state):
    now=datetime.now(timezone.utc)
    if now<state['clock']:raise ValueError('Clock regressed during request verification boundary')
    if state['deadline'] is not None and now>=state['deadline']:raise ValueError('Request verification boundary expired')
    state['clock']=now

@contextmanager
def verification_boundary(deadline=None):
    """Speculative pure proofs; final fresh SHA closure precedes any permission."""
    state={'entries':{},'clock':datetime.now(timezone.utc),
        'deadline':datetime.fromisoformat(deadline) if deadline else None,'hits':0,'misses':0,'unsupported_reads':[]}
    token=_boundary.set(state)
    try:
        yield state
        _clock(state)
        union={}
        for entry in state['entries'].values():
            if _identities(entry['guards'])!=entry['identities']:
                raise ValueError('Request dependency metadata/path changed during validation boundary')
            for name,expected in entry['hashes'].items():
                if name in union and union[name]!=expected:
                    raise ValueError('Conflicting request dependency hashes in one boundary')
                union[name]=expected
        actual={name:(cache.fresh_sha(name) if expected!='absent' else ('absent' if not Path(name).exists() else 'appeared'))
                for name,expected in union.items()}
        if actual!=union:raise ValueError('Request dependency bytes/path changed during validation boundary')
        for entry in state['entries'].values():
            if _identities(entry['guards'])!=entry['identities']:
                raise ValueError('Request dependency metadata/path changed during validation boundary')
        state['closure_paths']=len(union)
        state['closure_bytes']=sum(Path(name).stat().st_size for name,value in union.items() if value!='absent')
        _clock(state)
    finally:
        state['entries'].clear();_boundary.reset(token)

def boundary_verified_request(request_path,root,compiler_path,strict):
    state=_boundary.get()
    if state is None:return strict()
    _clock(state)
    key=(str(Path(request_path).resolve()),str(Path(root).resolve()),str(Path(compiler_path).resolve()))
    entry=state['entries'].get(key)
    if entry is not None:
        if _identities(entry['guards'])!=entry['identities']:
            raise ValueError('Request dependency metadata/path changed during validation boundary')
        state['hits']+=1
        return deepcopy(entry['result'])
    try:
        guards=set();before=dependencies(request_path,root,compiler_path,guard_paths=guards)
        guards.update(_guard_paths(before));identities=_identities(guards)
    except Exception:
        return strict()  # Unsupported schemas never cache or alter strict behavior.
    state['misses']+=1
    observed=set();audit_token=_readset.set(observed)
    try:result=strict()  # Failed proofs never enter the memo.
    finally:_readset.reset(audit_token)
    unknown=observed-set(before)
    if unknown:
        state['unsupported_reads'].extend(sorted(unknown));return result

    after=dependencies(request_path,root,compiler_path)
    if before!=after or identities!=_identities(guards):
        raise ValueError('Request dependencies changed while compiling')
    state['entries'][key]={'hashes':before,'guards':guards,'identities':identities,'result':deepcopy(result)}
    return result

# Supplementary cold-read closure audit. Native font/Pillow libraries are explicit
# dependencies above; Python audit is not claimed to observe C library I/O.
import sys,os
_readset=ContextVar('request_compiler_readset',default=None)
def _audit(event,args):
    observed=_readset.get()
    if observed is None:return
    if event=='open':
        value,mode,flags=args
        if not isinstance(value,(str,bytes,os.PathLike)):
            observed.add('<untracked-file-descriptor>');return
        if flags & (os.O_WRONLY|os.O_RDWR|os.O_CREAT|os.O_TRUNC):
            observed.add('<unexpected-write>');return
        observed.add(str(Path(os.fsdecode(value)).resolve()))
sys.addaudithook(_audit)

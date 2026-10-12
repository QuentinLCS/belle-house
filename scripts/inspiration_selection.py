"""Per-generation inspection and versioned inspiration variety, without rewriting history."""
import hashlib
import json
import os
import re
import fcntl
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path

REVISION = 'inspiration-selection-r1'

PRODUCT_POLICY = 'product-reference-uniqueness-r1'
VARIETY_POLICY = 'product-reference-variety-r1'
# AGENTS r111 comparison axes; palette is never a physical difference.
AXES = ('construction_support', 'pose_interaction', 'viewpoint_depth', 'lighting')
# AGENTS r117: where a recent same-category scene was inspected.
SCENE_SOURCES = ('request', 'visual_library', 'cloud')

def product_scope(d):
    """Conservative source-contract projection; never trust a caller scope label."""
    kind=d.get('product_type','perfume')
    name=' '.join(str(d.get('product','')).casefold().split())
    if not name or kind not in ('perfume','handbag','jewelry'): raise ValueError('Unknown product inspiration scope')
    typed=d.get(kind+'_identity') or {}
    facts=typed.get('identity') or {}
    identity={k:' '.join(str(facts[k].get('value','')).casefold().split()) for k in ('brand','model','variant','size') if isinstance(facts.get(k),dict)}
    refs=sorted(x['sha256'] for x in d.get('product_inputs',[]) if isinstance(x,dict) and isinstance(x.get('sha256'),str))
    return {'product_type':kind,'product':name,'identity':identity,'authentic_reference_sha256':refs}

def same_product(a,b):
    if a['product_type']!=b['product_type']:return False
    return (a['product']==b['product'] or
            bool(a['identity']) and a['identity']==b['identity'] or
            bool(set(a['authentic_reference_sha256']) & set(b['authentic_reference_sha256'])))


def _physical(axes):
    return (isinstance(axes, dict) and len(axes) >= 2 and set(axes) <= set(AXES) and
            all(isinstance(v, str) and len(v.strip()) >= 20 for v in axes.values()))


def _recent_scenes(m, category, adapted):
    """AGENTS r117: an inspected declaration pinned by the manifest hash; neither pixel proof
    nor a history scan. Initial preparation only; replay/preflight never re-check it."""
    recent = m.get('recent_category_scenes')
    if not adapted:
        raise ValueError('recent_category_scenes requires creative_adaptation_revision')
    if (not isinstance(recent, dict) or not isinstance(recent.get('inspected'), list)
            or set(recent) - {'inspected', 'physical_differences', 'none_reason'}):
        raise ValueError('Creative adaptation needs recent_category_scenes with inspected current/previous-week scenes')
    keys = {'week', 'product', 'product_type', 'role', 'source', 'source_id', 'observation'}
    for x in recent['inspected']:
        if (not isinstance(x, dict) or set(x) != keys or x['week'] not in ('current', 'previous')
                or x['source'] not in SCENE_SOURCES
                or any(not isinstance(x[k], str) or not x[k].strip() for k in ('product', 'role', 'source_id'))
                or not isinstance(x['observation'], str) or len(x['observation'].strip()) < 25):
            raise ValueError('Each recent scene needs week, product, product_type, role, source, source_id and a concrete observation')
        if x['product_type'] != category:
            raise ValueError('recent_category_scenes must be actual same-category scenes')
    if len({(x['source'], x['source_id']) for x in recent['inspected']}) != len(recent['inspected']):
        raise ValueError('recent_category_scenes entries must be distinct')
    if recent['inspected']:
        if 'none_reason' in recent or not _physical(recent.get('physical_differences')):
            raise ValueError('Recent scenes need at least two concrete non-palette physical differences')
    elif 'physical_differences' in recent or len(str(recent.get('none_reason', '')).strip()) < 25:
        raise ValueError('An empty recent scene list needs a concrete none_reason')


def _hash(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


@contextmanager
def preparation_lock(root):
    """Root entrypoints hold this across validation and immutable artifact creation."""
    lock = Path(root) / 'data/state/reference-selection.lock'
    lock.parent.mkdir(parents=True, exist_ok=True)
    with lock.open('a') as stream:
        fcntl.flock(stream.fileno(), fcntl.LOCK_EX)
        try:
            yield
        finally:
            fcntl.flock(stream.fileno(), fcntl.LOCK_UN)


def _usage_records(root):
    excluded = {'node_modules', '.venv', 'venv', '.git', '__pycache__', '.cache',
                'validation-snapshots'}
    for base, dirs, filenames in os.walk(root):
        dirs[:] = [name for name in dirs if name not in excluded]
        for name in ('request.json', 'inspiration-usage.json'):
            if name in filenames:
                yield Path(base) / name


def write_usage(root, metadata, job, role, *, contract=None, creative_input=None):
    """Append one durable receipt under the caller-held preparation lock.

    Root preparation entrypoints call this; no mutable shared usage ledger and
    no production-output cleanup can erase the event's consumed inspiration.
    """
    event = metadata.get('generation_event_id')
    if not isinstance(event, str) or len(event.strip()) < 12:
        raise ValueError('Durable usage needs a generation event ID')
    folder = Path(root) / 'data/state/reference-usage' / hashlib.sha256(event.encode()).hexdigest()
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / 'inspiration-usage.json'
    record = {'job': job, 'role': role, 'inspiration_selection': metadata}
    if contract is not None:
        record['contract'] = contract
    if creative_input is not None:
        record['creative_input'] = creative_input
    if path.exists():
        existing = json.loads(path.read_text())
        compare = {k: v for k, v in existing.items() if k != 'prepared_at'}
        if compare != record:
            raise ValueError('Immutable generation usage receipt already exists with different bindings')
        return path
    record['prepared_at'] = datetime.now(timezone.utc).isoformat()
    # O_EXCL also protects an accidental caller that omitted the flock.
    with path.open('x') as stream:
        stream.write(json.dumps(record, ensure_ascii=False, indent=2) + '\n')
    return path


def validate_generation_selection(d, contract_path, inventory, *, preparing=False, now=None, root=None, replay_path=None):
    from drive_reference_review import _date
    now = now or datetime.now(timezone.utc)
    binding = d.get('inspiration_selection')
    if not binding:
        if preparing:
            raise ValueError('New preparation requires a fresh per-generation inspiration selection')
        return None
    path = (Path(contract_path).parent / binding['manifest_path']).resolve()
    if _hash(path) != binding.get('manifest_sha256'):
        raise ValueError('Inspiration selection manifest changed')
    m = json.loads(path.read_text())
    if m.get('revision') != REVISION:
        raise ValueError('Unsupported inspiration selection revision')
    run = d['drive_reference_review']['run_id']
    if m.get('run_id') != run or not m.get('batch_id') or (m.get('job'), m.get('role')) != (d['job'], d['role']):
        raise ValueError('Selection must bind this generation, run and batch')
    event = m.get('generation_event_id')
    if not isinstance(event, str) or len(event.strip()) < 12:
        raise ValueError('Selection requires a unique generation_event_id')
    files = {f['id']: f for f in inventory['files']}
    folders = m.get('category_folder_ids') or []
    if not folders or len(set(folders)) != len(folders) or any(files.get(f, {}).get('mime_type') != 'application/vnd.google-apps.folder' for f in folders):
        raise ValueError('Bind the relevant category folders')
    category = d.get('product_type')
    patterns = {'perfume': r'\b(perfumes?|fragrances?|parfums?)\b|nước hoa',
                'handbag': r'\b(handbags?|bags?)\b|túi xách',
                'jewelry': r'\b(jewelry|jewellery|bracelets?)\b|vòng tay|trang sức'}
    if preparing and (category not in patterns or any(not re.search(patterns[category], str(files[f].get('title', '')).casefold()) for f in folders)):
        raise ValueError('New selection requires an explicit known product_type and matching category folders')
    # Parent membership is derived from original raw folder listings, never a
    # caller-supplied filtered candidate list.
    children = {}
    for page in inventory['folder_listings']:
        raw = json.loads((Path(contract_path).parent / d['drive_reference_review']['inventory_path']).resolve().parent.joinpath(page['path']).read_text())
        payload = raw.get('structuredContent', raw)
        payload = json.loads(payload['content']) if isinstance(payload.get('content'), str) else payload
        children[page['folder_id']] = payload['files']
    visited, candidates = set(), set()
    def visit(folder):
        if folder in visited:
            return
        visited.add(folder)
        for f in children.get(folder, []):
            if f.get('mime_type') == 'application/vnd.google-apps.folder':
                visit(f['id'])
            elif f.get('mime_type', '').startswith('image/'):
                candidates.add(f['id'])
    for folder in folders:
        visit(folder)
    cross = m.get('cross_category_selection')
    cross_metadata = None
    if cross is not None:
        if not isinstance(cross,dict) or cross.get('revision')!='cross-category-creative-r1':
            raise ValueError('Unsupported cross-category creative policy')
        if category not in patterns or any(not re.search(patterns[category],str(files[f].get('title','')).casefold()) for f in folders):
            raise ValueError('Cross-category selection must still consider the actual own-category folders')
        selected = m.get('selected') or {}
        foreign_id = selected.get('file_id')
        foreign_folder = cross.get('selected_folder_id')
        if (foreign_id in candidates or foreign_folder in visited or
            files.get(foreign_folder,{}).get('mime_type')!='application/vnd.google-apps.folder' or
            not any(f.get('id')==foreign_id and f.get('mime_type','').startswith('image/') for f in children.get(foreign_folder,[]))):
            raise ValueError('Cross-category original must retain its true current raw folder membership')
        if selected.get('source_file_id',foreign_id)!=foreign_id:
            raise ValueError('Cross-category selection uses the actual original, not a derivative lineage')
        direct=d.get('prompt_profile') in ('framing-direct-reference-r1','framing-direct-reference-r2','framing-direct-reference-r3','framing-direct-reference-r4-necklace-loop','framing-direct-reference-r5-role-palette','framing-direct-reference-r6-target-footprint','framing-direct-reference-r7-authentic-layout','framing-direct-reference-r8-authentic-complete-group') or (d.get('role') == 'video' and d.get('inspiration_input_revision') == 'direct-drive-original-r1')
        ref=next((r for r in d.get('research_references',[]) if r.get('drive_file_id')==foreign_id),{})
        if not direct or ref.get('model_input') is not True or ref.get('use')!='creative_style_only' or ref.get('identity_authority') is not False:
            raise ValueError('Cross-category image is direct creative direction only, never identity')
        for key in ('selection_reason','physical_application'):
            if not isinstance(cross.get(key),str) or len(cross[key].strip())<40:
                raise ValueError('Cross-category selection needs concrete '+key)
        # Own-category candidates remain mandatory; only this inspected foreign
        # original is added. Its actual category is never renamed or inferred.
        candidates.add(foreign_id)
        cross_metadata=dict(revision=cross['revision'],selected_folder_id=foreign_folder,
                            selection_reason=cross['selection_reason'],physical_application=cross['physical_application'])
    reviews = m.get('candidate_reviews') or []
    if not candidates or len(reviews) != len(candidates) or {r.get('file_id') for r in reviews} != candidates:
        raise ValueError('Reinspect every relevant category image for this generation')
    listed = _date(inventory['checked_at'])
    reviewed = _date(m['reviewed_at'])
    if not listed < reviewed or (preparing and reviewed > now):
        raise ValueError('Generation selection review must follow current listing')
    originals = {r['file_id']: r for r in inventory['visual_reviews']}
    for r in reviews:
        if not listed < _date(r['reviewed_at']) <= reviewed or r.get('sha256') != originals[r['file_id']]['sha256']:
            raise ValueError('Candidate inspection must bind current original bytes and fresh timestamps')
        if len(str(r.get('observation', '')).strip()) < 25:
            raise ValueError('Record specific new candidate visual observations')
    selected = m.get('selected') or {}
    fid = selected.get('file_id')
    if fid not in candidates or d['drive_reference_review']['selected_file_ids'] != [fid]:
        raise ValueError('Choose exactly one relevant Drive inspiration image per generation')
    digest = originals[fid]['sha256']
    source_id = selected.get('source_file_id', fid)
    source_digest = originals.get(source_id, {}).get('sha256')
    if selected.get('original_sha256') != digest or source_id not in candidates or selected.get('source_sha256') != source_digest:
        raise ValueError('Selection must bind original image bytes and inspected source lineage')
    if source_id != fid and len(str(selected.get('source_relation', '')).strip()) < 25:
        raise ValueError('A derivative needs its inspected original source relationship')
    for key in ('selection_reason', 'scene', 'light', 'support_viewpoint', 'palette_preservation', 'identity_preservation'):
        if len(str(m.get(key, '')).strip()) < 20:
            raise ValueError(f'Selection needs concrete {key}')
    planned = m.get('planned_generations') or []
    comparisons = m.get('comparisons') or []
    current = (d['job'], d['role'])
    peers = {(p['job'], p['role']) for p in planned}
    if len(peers) != len(planned) or current not in peers:
        raise ValueError('List distinct planned generations including this generation')
    other = peers - {current}
    if len(comparisons) != len(other) or {(p['job'], p['role']) for p in comparisons} != other:
        raise ValueError('Compare inspiration and physical scene variety against every other planned generation')
    for p in comparisons:
        if not _physical(p.get('physical_differences')) or len(str(p.get('palette_coherence', '')).strip()) < 20:
            raise ValueError('Comparisons need at least two concrete physical axes and palette coherence')
    policy=d.get('inspiration_usage_policy')
    if policy not in (None,PRODUCT_POLICY,VARIETY_POLICY):raise ValueError('Unsupported inspiration usage policy')
    scope=product_scope(d) if policy else None
    if policy and category=='jewelry' and cross is not None:
        raise ValueError('New jewelry selections require actual jewelry-category originals')
    result = dict(run_id=run, batch_id=m['batch_id'], file_id=fid, original_sha256=digest,
                  source_file_id=source_id, source_sha256=source_digest, manifest_sha256=binding['manifest_sha256'],
                  generation_event_id=event, reviewed_at=m['reviewed_at'])
    if policy:
        result.update(usage_policy=policy,product_scope=scope)
    if cross_metadata is not None:
        result['cross_category_selection']=cross_metadata
    if policy == VARIETY_POLICY:
        if m.get('usage_policy') != policy:
            raise ValueError('Variety manifest must bind its usage policy')
        for review in reviews:
            if not isinstance(review.get('suitable'), bool):
                raise ValueError('Variety selection needs explicit candidate suitability')
            if not review['suitable'] and len(str(review.get('unsuitable_reason', '')).strip()) < 25:
                raise ValueError('Unsuitable candidate needs a concrete exclusion reason')
        if not next(r for r in reviews if r['file_id'] == fid)['suitable']:
            raise ValueError('Selected original must be suitable')
        if not isinstance(m.get('reuse'), dict):
            raise ValueError('Variety selection needs explicit reuse preference evidence')
    adapted = 'creative_adaptation_revision' in d
    if adapted and 'framing_policy_revision' not in d:
        raise ValueError('creative_adaptation_revision compiles only through primary-object generation')
    if preparing and replay_path is None and (adapted or 'recent_category_scenes' in m):
        _recent_scenes(m, category, adapted)
    if preparing:
        variety_events = {}
        variety_uses = {candidate: set() for candidate in candidates}
        if replay_path is not None:
            replay = json.loads(Path(replay_path).read_text())
            if replay.get('inspiration_selection') != result or (replay.get('job'), replay.get('role')) != current:
                raise ValueError('Immutable inspiration replay does not match this generation')
        for request in _usage_records(Path(root)):
            try:
                r = json.loads(request.read_text())
            except (OSError, ValueError) as exc:
                raise ValueError(f'Cannot inspect immutable inspiration usage: {request}') from exc
            if not isinstance(r, dict):
                raise ValueError(f'Malformed immutable inspiration usage: {request}')
            used = r.get('inspiration_selection')
            if used is not None and not isinstance(used, dict):
                raise ValueError(f'Malformed immutable inspiration selection: {request}')
            if replay_path is not None and used == result and (r.get('job'), r.get('role')) == current:
                # Request artifact and durable receipt are two immutable records
                # of one event, not two inspiration consumptions.
                continue
            if policy == VARIETY_POLICY and used:
                prior_event = used.get('generation_event_id')
                if prior_event:
                    if prior_event in variety_events and variety_events[prior_event] != used:
                        raise ValueError('Conflicting immutable records for one generation event')
                    variety_events[prior_event] = used
            if policy:
                # Scope equality is source-derived, including old untyped usage.
                contract=r.get('contract') or {};cp=Path(root)/contract.get('path','')
                old_scope=None
                if cp.is_file() and _hash(cp)==contract.get('sha256'):
                    old_scope=product_scope(json.loads(cp.read_text()))
                elif used and used.get('usage_policy') in (PRODUCT_POLICY,VARIETY_POLICY):
                    old_scope=used.get('product_scope')
                old_ids=set();old_hashes=set()
                if used:
                    old_ids={used.get('file_id'),used.get('source_file_id')}
                    old_hashes={used.get('original_sha256'),used.get('source_sha256')}
                    if used.get('generation_event_id')==event or used.get('manifest_sha256')==binding['manifest_sha256']:
                        raise ValueError('Generation event or selection manifest already consumed')
                elif cp.is_file() and _hash(cp)==contract.get('sha256'):
                    old=json.loads(cp.read_text());old_ids=set((old.get('drive_reference_review') or {}).get('selected_file_ids',[]));old_hashes={x.get('sha256') for x in old.get('research_references',[]) if x.get('drive_file_id') in old_ids}
                collision=bool({fid,source_id}&old_ids or {digest,source_digest}&old_hashes)
                if policy == VARIETY_POLICY and (old_scope is None or same_product(scope,old_scope)):
                    consumption = (used or {}).get('generation_event_id') or contract.get('sha256') or str(request)
                    for candidate in candidates:
                        ids = {candidate}
                        hashes = {originals[candidate]['sha256']}
                        if candidate == fid:
                            ids.add(source_id); hashes.add(source_digest)
                        if ids & old_ids or hashes & old_hashes:
                            variety_uses[candidate].add(consumption)
                if policy==PRODUCT_POLICY and collision and (old_scope is None or same_product(scope,old_scope)):
                    raise ValueError('Same product needs a fresh original for every role and repair')
                if used and (old_scope is None or same_product(scope,old_scope)) and (used.get('run_id')==run or used.get('batch_id')==m['batch_id']) and (r.get('job'),r.get('role')) not in peers:
                    raise ValueError('Compare selection with every existing generation in this run/batch')
                continue
            if not used:
                # Earlier r83 requests still consume their selected originals.
                contract = r.get('contract', {})
                cp = Path(root) / contract.get('path', '')
                if not cp.is_file() or _hash(cp) != contract.get('sha256'):
                    continue
                old = json.loads(cp.read_text())
                old_review = old.get('drive_reference_review', {})
                if old_review.get('run_id') == run:
                    old_ids = set(old_review.get('selected_file_ids', []))
                    old_hashes = {x.get('sha256') for x in old.get('research_references', []) if x.get('drive_file_id') in old_ids}
                    if {fid, source_id} & old_ids or {digest, source_digest} & old_hashes:
                        raise ValueError('Inspiration already consumed by an immutable prepared request')
                continue
            if used.get('run_id') == run or used.get('batch_id') == m['batch_id']:
                if used.get('generation_event_id') == event or used.get('manifest_sha256') == binding['manifest_sha256']:
                    raise ValueError('Generation event or selection manifest already consumed')
                if ({fid, source_id} & {used.get('file_id'), used.get('source_file_id')} or
                        {digest, source_digest} & {used.get('original_sha256'), used.get('source_sha256')}):
                    raise ValueError('Inspiration already consumed by an immutable prepared request')
                if (r.get('job'), r.get('role')) not in peers:
                    raise ValueError('Compare selection with every existing generation in this run/batch')
        if policy == VARIETY_POLICY and replay_path is None:
            suitable = [r['file_id'] for r in reviews if r['suitable']]
            counts = {candidate: len(variety_uses[candidate]) for candidate in suitable}
            # Usage is a preference, never an exhaustion limit. A specific
            # role/set-variety reason can outweigh the least-used original.
            if (counts[fid] != min(counts.values()) and
                    len(str(m['reuse'].get('preference_reason', '')).strip()) < 40):
                raise ValueError('Record why role or set variety outweighs a less-used suitable original')
    return result


def prompt_section(d, contract_path):
    """Only new opt-in contracts gain this explicit executed direction."""
    binding = d.get('inspiration_selection')
    if not binding:
        return ''
    path = (Path(contract_path).parent / binding['manifest_path']).resolve()
    if _hash(path) != binding.get('manifest_sha256'):
        raise ValueError('Inspiration selection manifest changed')
    m = json.loads(path.read_text())
    return ('PER-GENERATION INSPIRATION ADAPTATION (creative direction only):\n' +
            '\n'.join(f'{key.upper()}: {m[key]}' for key in
                      ('scene', 'light', 'support_viewpoint', 'palette_preservation', 'identity_preservation')) + '\n')

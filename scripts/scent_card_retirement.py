"""Exact legacy scent-card retirement through the desktop worker, never connector writes."""
import json
import re
import shutil
import stat
from datetime import datetime, timezone
from pathlib import Path
import drive_delivery as dd

RETIRED_STATES=('local_retired','cloud_trashed','cloud_absent_from_parent_verified')


def init(c):
    c.execute('''CREATE TABLE IF NOT EXISTS scent_card_retirements(
        id TEXT PRIMARY KEY, status TEXT NOT NULL, body TEXT NOT NULL, updated TEXT NOT NULL)''')


def scope(cfg, at=None):
    p = (cfg.get('desktop_delivery') or {}).get('scent_card_retirement') or {}
    if p.get('enabled') is not True:return None
    at = at or datetime.now(timezone.utc)
    try:expiry = datetime.fromisoformat(p.get('expires_at', ''))
    except (TypeError, ValueError):raise ValueError('Retirement expiry must be timezone-aware')
    if (expiry.tzinfo is None or not isinstance(p.get('id'), str) or not p['id'].strip()
            or not isinstance(p.get('basis'), str) or not p['basis'].strip()):
        raise ValueError('Exact retirement id, instruction and aware expiry required')
    if at >= expiry:return None
    entries = p.get('entries')
    if not isinstance(entries, list) or not entries:raise ValueError('Exact retirement entries required')
    seen = set(); seen_slots = set(); seen_transfers = set()
    for e in entries:
        if not isinstance(e, dict):raise ValueError('Invalid retirement entry')
        for key in ('job','slot','transfer_id','remote_id','parent_id','destination_name','sha256','replacement_signature'):
            if not isinstance(e.get(key), str) or not e[key].strip():raise ValueError('Missing retirement '+key)
        if not re.fullmatch('[a-f0-9]{64}', e['sha256']):raise ValueError('Invalid retirement file hash')
        from ordinary_fourth_retirement import KIND, check_entry
        from fourth_card_retirement import KIND as CARD_KIND, check_entry as check_card_entry
        from legacy_layout_retirement import KIND as LEGACY_KIND, check_entry as check_legacy_entry
        legacy_missing = e.get('kind') == LEGACY_KIND
        ordinary = e.get('kind') == KIND
        fourth_card = e.get('kind') == CARD_KIND
        if legacy_missing:check_legacy_entry(e)
        elif fourth_card:check_card_entry(e)
        elif ordinary:check_entry(e)
        elif e.get('kind') is not None:raise ValueError('Unknown retirement kind')
        if not ordinary and not fourth_card and ':layout-' in e['slot'] and (e.get('superseded_current_square') is not True
                or not re.fullmatch(r'notes:square:with-[a-z0-9]+(?:-[a-z0-9]+)*:layout-'+re.escape(dd.SURROUND),e['slot'])):
            raise ValueError('Superseded square layout requires an exact managed variant and explicit instruction')
        if not ordinary and not fourth_card and (not e['slot'].startswith('notes:') or e['slot'].split(':')[1] not in {'feed','feed-4x5','story','landscape','collage-wide','collage-left','square'}
                or Path(e['destination_name']).name != e['destination_name'] or '\\' in e['destination_name']
                or not e['destination_name'].startswith('04-scent-list') or not e['destination_name'].endswith('.png')):
            raise ValueError('Only legacy scent-card notes are eligible for retirement')
        if not ordinary and not fourth_card and e['slot'].split(':')[1] == 'square' and not (e.get('allow_missing_replacement') is True
                and isinstance(e.get('missing_replacement_basis'), str) and e['missing_replacement_basis'].strip()):
            raise ValueError('An old square without its replacement needs the explicit missing-output instruction')
        if (e['remote_id'] in seen or (e['job'],e['slot']) in seen_slots or e['transfer_id'] in seen_transfers):raise ValueError('Duplicate retirement remote ID')
        seen.add(e['remote_id']);seen_slots.add((e['job'],e['slot']));seen_transfers.add(e['transfer_id'])
    return p


def token_for(p, e):
    return dd.digest({'grant':p['id'], 'entry':e})


def replacement_ready(store, j, ordinary=False, fourth_card=False):
    """Every nominated current card must already have exact local handoff and a Drive ID."""
    from scent_card_variants import is_square_card
    from desktop_delivery import sha, drive_id
    if ordinary or fourth_card:
        from ordinary_fourth_retirement import current_fourths
        files = current_fourths(j)
        if fourth_card:files += [a for a in dd.delivery_files(j) if is_square_card(a)]
    else:files = [a for a in dd.delivery_files(j) if is_square_card(a)]
    if not files:raise ValueError('Current replacement scent cards are missing')
    ids = set()
    with store.connect() as c:
        for a in files:
            slot = dd.asset_slot(a)
            row = c.execute('SELECT t.* FROM desktop_slots s JOIN desktop_transfers t ON t.id=s.transfer_id WHERE s.job=? AND s.slot=?',(j['id'],slot)).fetchone()
            if not row or row['status'] not in ('handed_to_drive','cloud_verified') or row['sha256'] != a['file']['sha256']:
                raise ValueError('Replacement scent-card handoff is incomplete')
            from desktop_name_migration import effective_receipt
            import delivered_bytes  # a replacement card cleanup removed locally is proven from its Drive copy
            b = effective_receipt(c,row['id'],json.loads(row['body']))
            if (not b.get('remote_id') or b.get('parent_id') != j['route']['id']
                    or delivered_bytes.sha256(store.root, store.root / a['file']['path']) != a['file']['sha256']):
                raise ValueError('Replacement scent-card identity is incomplete')
            dest = Path(b.get('destination',''))
            if (dest.is_symlink() or not dest.is_file() or drive_id(dest) != b['remote_id']
                    or sha(dest) != a['file']['sha256']):
                raise ValueError('Replacement Drive bytes or ID changed')
            ids.add(b['remote_id'])
    # Protect every current family, including ordinary media and non-square notes.
    for a in dd.delivery_files(j):
        with store.connect() as c:
            row = c.execute('SELECT t.body FROM desktop_slots s JOIN desktop_transfers t ON t.id=s.transfer_id WHERE s.job=? AND s.slot=?',(j['id'],dd.asset_slot(a))).fetchone()
        if row:
            remote = json.loads(row['body']).get('remote_id')
            if remote:ids.add(remote)
    return ids, {dd.asset_slot(a) for a in dd.delivery_files(j)}


def validated_job(store, job, cache):
    """Reuse a full validation only while every shared input and feedback binding is unchanged."""
    from desktop_delivery import sha
    from file_cache import identity
    if cache is None:return dd.get_job(store,job)
    def automation_state(c):
        if not c.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='automation_settings'").fetchone():return None
        row=c.execute('SELECT version,enabled FROM automation_settings WHERE id=1').fetchone()
        return tuple(row) if row else None
    hit = cache.get(job)
    if hit:
        for path, expected in hit['pins'].items():
            p = Path(path)
            actual = sha(p) if p.is_file() else None
            if actual != expected:raise ValueError('Retirement validation input changed: '+path)
        for path, expected in hit['identities'].items():
            p = Path(path)
            if not p.is_file() or identity(p.stat()) != expected:
                raise ValueError('Retirement provenance input changed: '+path)
        with store.connect() as c:
            decision = store.decision(c,job)
            pending = c.execute('SELECT COUNT(*) FROM events WHERE job=? AND handled IS NULL',(job,)).fetchone()[0]
            if automation_state(c) != hit['automation_settings']:
                raise ValueError('Retirement automation settings changed')
        if decision['version'] != hit['job']['decision']['version'] or pending:
            raise ValueError('Retirement feedback changed')
        return hit['job']
    j = dd.get_job(store,job)
    # Snapshot shared state and all paths referenced by this already verified evidence graph.
    pin_paths = [store.root / p for p in ('config/workflow.json','data/queue.json',
        'data/state/reviews/'+job+'.json','data/state/folder-routes.json','memory/feedback-rules.json')]
    pins = {str(p):sha(p) if p.is_file() else None for p in pin_paths}
    paths = set(store.root.glob('scripts/*.py'))
    # The retirement journal lives in the dashboard DB and changes after every
    # removal. Its feedback semantics are checked above, not by file identity.
    # Exclude only this exact runtime database and its SQLite companions; an
    # unrelated SQLite evidence file must still remain in the provenance graph.
    runtime_db = getattr(store, 'db', None)
    runtime_paths = set()
    if runtime_db is not None:
        runtime_db = Path(runtime_db).resolve()
        runtime_paths = {runtime_db, *(Path(str(runtime_db)+suffix) for suffix in ('-wal','-shm','-journal'))}
    seen_json = set()
    def collect(value):
        if isinstance(value,dict):
            for item in value.values():collect(item)
        elif isinstance(value,list):
            for item in value:collect(item)
        elif isinstance(value,str) and len(value)<1000:
            try:
                p = (store.root / value).resolve()
                exists = p.is_relative_to(store.root.resolve()) and p.is_file()
            except (OSError,ValueError):return
            if exists and p not in runtime_paths:
                paths.add(p)
                if p.suffix == '.json' and p not in seen_json:
                    seen_json.add(p)
                    try:collect(json.loads(p.read_text()))
                    except (ValueError,OSError):pass # Accepted validation has already judged required JSON.
    collect(j.get('evidence',{}));collect(store.inputs()[1])
    paths.update(store.root / p for p in ('data/state/source-use-audits.json','data/state/image-context-history.json'))
    identities = {str(p):identity(p.stat()) for p in paths if p.is_file()}
    with store.connect() as c:settings_state=automation_state(c)
    cache[job] = {'job':j,'pins':pins,'identities':identities,'automation_settings':settings_state}
    return j


def plan(store, p, e, live, cache=None):
    from desktop_delivery import accepted, destination, drive_id, sha, source_matches, uploads_enabled
    cfg = store.inputs()[1]
    current = scope(cfg)
    if not uploads_enabled(cfg) or current != p:raise ValueError('Retirement scope or upload switches changed')
    j = validated_job(store,e['job'],cache)
    if j['review_signature'] != e['replacement_signature'] or not accepted(store,j):
        raise ValueError('Replacement acceptance changed')
    if not source_matches(store,j,live.get(j['id'],{})):raise ValueError('Source schedule changed')
    folder = destination(j,cfg)
    from ordinary_fourth_retirement import KIND, validate_missing
    ordinary = e.get('kind') == KIND
    from fourth_card_retirement import KIND as CARD_KIND, validate_missing as validate_card_missing
    fourth_card = e.get('kind') == CARD_KIND
    from legacy_layout_retirement import KIND as LEGACY_KIND, protection as legacy_protection
    legacy_missing=e.get('kind')==LEGACY_KIND
    if ordinary:validate_missing(store,j,e)
    elif fourth_card:validate_card_missing(store,j,e)
    protected, slots = (legacy_protection(store,j,e) if legacy_missing else
                        replacement_ready(store,j,ordinary=ordinary,fourth_card=fourth_card))
    if e['remote_id'] in protected or e['slot'] in slots:raise ValueError('Current replacement cannot be retired')
    with store.connect() as c:
        if c.execute('SELECT 1 FROM desktop_slots WHERE transfer_id=? AND (job!=? OR slot!=?)',(e['transfer_id'],e['job'],e['slot'])).fetchone():
            raise ValueError('Legacy transfer is shared by another active slot')
        row = c.execute('SELECT t.* FROM desktop_slots s JOIN desktop_transfers t ON t.id=s.transfer_id WHERE s.job=? AND s.slot=?',(e['job'],e['slot'])).fetchone()
        from desktop_name_migration import effective_receipt
        b = effective_receipt(c,row['id'],json.loads(row['body'])) if row else None
    if not row or row['id'] != e['transfer_id'] or row['status'] not in ('handed_to_drive','cloud_verified'):
        raise ValueError('Legacy receipt is no longer the active slot')
    if b.get('name_migration_id'):
        if e.get('name_migration') != {'id':b['name_migration_id'],'original_destination_name':json.loads(row['body'])['destination_name']}:
            raise ValueError('Retirement must explicitly bind verified filename migration lineage')
    elif e.get('name_migration'):
        raise ValueError('Retirement claims absent filename migration')
    if any(b.get(k) != e[k] for k in ('job','slot','remote_id','parent_id','destination_name','sha256')):
        raise ValueError('Legacy receipt differs from exact retirement inventory')
    path = folder / e['destination_name']
    if (e['parent_id'] != j['route']['id'] or Path(b['destination']) != path
            or path.is_symlink() or not path.is_file() or drive_id(path) != e['remote_id'] or sha(path) != e['sha256']):
        raise ValueError('Legacy Drive file changed, moved or disappeared')
    return {'grant':p['id'],'basis':p['basis'],'expires_at':p['expires_at'],'entry':e,
            'destination':str(path),'source':b.get('source'),'replacement_signature':j['review_signature']}


def mark_local(store, token, body):
    e = body['entry']
    with store.connect() as c:
        c.execute('BEGIN IMMEDIATE')
        c.execute("UPDATE scent_card_retirements SET status='local_retired',body=?,updated=? WHERE id=?",(json.dumps(body),dd.stamp(),token))
        c.execute('DELETE FROM desktop_slots WHERE job=? AND slot=? AND transfer_id=?',(e['job'],e['slot'],e['transfer_id']))
        c.execute("UPDATE desktop_transfers SET status='retired_from_drive',updated=? WHERE id=?",(dd.stamp(),e['transfer_id']))


def recover(store):
    """A missing path confirms local handoff; a present reserved path is never blindly retried."""
    with store.connect() as c:
        rows = c.execute("SELECT * FROM scent_card_retirements WHERE status='reserved'").fetchall()
    result = []
    for row in rows:
        b = json.loads(row['body']);path = Path(b['destination'])
        from desktop_delivery import drive_id
        try:parent_ok = path.parent.is_dir() and not path.parent.is_symlink() and drive_id(path.parent)==b['entry']['parent_id']
        except OSError:parent_ok = False
        if parent_ok and not path.exists() and not path.is_symlink():
            b['recovered_at'] = dd.stamp();mark_local(store,row['id'],b)
            result.append({'id':row['id'],'status':'local_retired'})
        else:
            with store.connect() as c:
                c.execute("UPDATE scent_card_retirements SET status='needs_attention',updated=? WHERE id=?",(dd.stamp(),row['id']))
            result.append({'id':row['id'],'status':'needs_attention'})
    return result


def run(store, cfg, live, dry_run=False):
    from desktop_delivery import drive_id, sha
    p = scope(cfg)
    if not p:return {'status':'off_or_expired','files':[]}
    with store.connect() as c:init(c)
    recovered = [] if dry_run else recover(store)
    result = []
    cache = {} if hasattr(store,'decision') else None
    for e in p['entries']:
        token = token_for(p,e)
        with store.connect() as c:existing = c.execute('SELECT status FROM scent_card_retirements WHERE id=?',(token,)).fetchone()
        if existing:
            result.append({'id':token,'status':existing['status']});continue
        try:
            b = plan(store,p,e,live,cache)
            if dry_run:
                result.append({'id':token,'status':'planned'});continue
            path = Path(b['destination']);st = path.lstat()
            source = Path(b['source']) if b.get('source') else None
            if source and source.resolve().is_relative_to(store.root.resolve()) and source.is_file() and sha(source) == e['sha256']:
                b['retained_source'] = str(source)
            else:
                backup = Path.home()/'.codex/task-evidence/belle-house-scent-card-retirement'/token/'historical.png'
                backup.parent.mkdir(parents=True,exist_ok=True)
                if backup.is_symlink() or backup.exists():
                    if backup.is_symlink() or sha(backup) != e['sha256']:raise ValueError('Existing retirement backup hash differs')
                else:shutil.copyfile(path,backup)
                if sha(backup) != e['sha256']:raise ValueError('Retirement backup hash differs')
                b['retained_source'] = str(backup)
            # Revalidate scope, feedback, replacement and original bytes after retaining history.
            plan(store,p,e,live,cache)
            with store.connect() as c:
                c.execute('BEGIN IMMEDIATE')
                c.execute('INSERT INTO scent_card_retirements VALUES(?,?,?,?)',(token,'reserved',json.dumps(b),dd.stamp()))
            latest = path.lstat()
            if stat.S_ISLNK(latest.st_mode) or (latest.st_dev,latest.st_ino) != (st.st_dev,st.st_ino) or drive_id(path) != e['remote_id'] or sha(path) != e['sha256']:
                raise ValueError('Retirement file changed immediately before removal')
            path.unlink()
            b['local_retired_at'] = dd.stamp();mark_local(store,token,b)
            result.append({'id':token,'status':'local_retired'})
        except (ValueError,OSError,KeyError,TypeError) as exc:
            result.append({'id':token,'status':'held','reason':str(exc)})
    return {'status':'dry_run' if dry_run else 'local_retirement','files':result,'recovered':recovered,
            'cloud_verification':'Local removal is not proof of remote trash; use metadata readback.'}


def verify_cloud(store, token, metadata):
    m = metadata.get('structuredContent',metadata)
    with store.connect() as c:
        row = c.execute('SELECT * FROM scent_card_retirements WHERE id=?',(token,)).fetchone()
        if not row or row['status'] not in RETIRED_STATES:raise ValueError('No local retirement handoff')
        b = json.loads(row['body'])
        if m.get('id') != b['entry']['remote_id'] or m.get('trashed') is not True:
            raise ValueError('Remote trash metadata does not match retirement')
        b['cloud_readback'] = {'checked_at':dd.stamp(),'metadata':metadata}
        c.execute("UPDATE scent_card_retirements SET status='cloud_trashed',body=?,updated=? WHERE id=?",(json.dumps(b),dd.stamp(),token))


def assert_migration_safe(c):
    if c.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='scent_card_retirements'").fetchone():
        if c.execute("SELECT 1 FROM scent_card_retirements WHERE status IN ('reserved','needs_attention')").fetchone():
            raise ValueError('Resolve uncertain scent-card retirements before moving folders')


def retired_slot(c, job, asset, root=None):
    """A retired old layout cannot reappear; a different current square may fill its missing slot."""
    if not c.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='scent_card_retirements'").fetchone():return False
    rows = c.execute('SELECT body FROM scent_card_retirements WHERE status IN (?,?,?)',RETIRED_STATES).fetchall()
    slot = dd.asset_slot(asset)
    entries = [json.loads(r['body'])['entry'] for r in rows]
    from legacy_layout_retirement import KIND as LEGACY_KIND
    legacy = [e for e in entries if e['job']==job['id'] and e.get('kind')==LEGACY_KIND]
    output_sha=(asset.get('file') or {}).get('sha256',asset.get('sha256'))
    if any(output_sha==e['sha256'] for e in legacy):
        raise ValueError('Retired obsolete scent-card bytes cannot reappear in any slot')
    retired = [e for e in entries if e['job']==job['id'] and e['slot']==slot]
    if not retired:return False
    from fourth_card_retirement import KIND as CARD_KIND, fresh_selected_replacement as fresh_card
    if any(e.get('kind') == CARD_KIND for e in retired):
        if not all(e.get('kind') == CARD_KIND for e in retired):raise ValueError('Mixed retirement kinds for one slot')
        if root is None:
            from compose_image_set import ROOT
            root = ROOT
        if not fresh_card(job,asset,retired,root):raise ValueError('Only authenticated current fourth cards may refill retired slots')
        return True
    from ordinary_fourth_retirement import KIND, fresh_selected_replacement
    if all(e.get('kind') == KIND for e in retired):
        if not fresh_selected_replacement(job,asset,retired):
            raise ValueError('This old fourth-photo slot was retired; only a fresh authenticated selected fourth may replace it')
        return True
    from scent_card_variants import is_square_card
    if (not is_square_card(asset) or not (asset.get('file') or {}).get('sha256')
            or any((asset.get('file') or {}).get('sha256')==e['sha256'] for e in retired)
            or asset.get('legacy_notes_delivery')):
        raise ValueError('This old scent-card slot was retired; only a fresh current square without the retired alias may replace it')
    return True


def verify_cloud_search(store, tokens, query, response):
    """Record actual trash-search membership when the metadata connector strips trashed."""
    data = response.get('structuredContent',response)
    if isinstance(data,dict):
        files = next((data[k] for k in ('files','items','results') if isinstance(data.get(k),list)),None)
    elif isinstance(data,list):files = data
    else:files = None
    if files is None:raise ValueError('Trash search response has no actual file result list')
    by_id = {f.get('id'):f for f in files if isinstance(f,dict) and f.get('id')}
    checked=[]
    with store.connect() as c:
        c.execute('BEGIN IMMEDIATE')
        for token in tokens:
            row=c.execute('SELECT * FROM scent_card_retirements WHERE id=?',(token,)).fetchone()
            if not row or row['status'] not in RETIRED_STATES:
                raise ValueError('No local retirement handoff')
            b=json.loads(row['body']);e=b['entry']
            if query != "trashed = true and '"+e['parent_id']+"' in parents":
                raise ValueError('Trash search must bind the exact retired-file parent')
            f=by_id.get(e['remote_id'])
            if not f or f.get('title',f.get('name')) != e['destination_name']:
                raise ValueError('Retired ID/name absent from actual trash search results')
            b['cloud_readback']={'checked_at':dd.stamp(),'query':query,'response':response,
                'basis':'Exact ID/name returned by a parent-bound trashed=true Drive search; no invented metadata field'}
            c.execute("UPDATE scent_card_retirements SET status='cloud_trashed',body=?,updated=? WHERE id=?",(json.dumps(b),dd.stamp(),token));checked.append(token)
    return {'cloud_trashed':len(checked),'tokens':checked}


def verify_cloud_absent(store,tokens,request,response):
    """Prove absence in a complete active-parent page, never infer Trash/deletion.

    The connector's actual bounded single-page response is supported. Any token,
    cap-sized page or partial/error marker is rejected rather than guessed complete.
    Image-filtered queries additionally bind actual retained PNG bytes and record
    that narrower proof scope. Current replacement receipts are frozen in the audit.
    """
    from desktop_delivery import accepted,destination,sha
    from scent_card_variants import is_square_card
    from PIL import Image
    if not tokens or len(set(tokens))!=len(tokens):raise ValueError('Exact distinct retirement tokens required')
    if not isinstance(request,dict) or set(request)-{'link_id','topn','special_filter_query_str','item_type'}:
        raise ValueError('Active-parent request must have no additional narrowing filters')
    if not isinstance(response,dict):raise ValueError('Actual connector response required')
    data=response.get('structuredContent')
    if response.get('isError') or not isinstance(data,dict) or not isinstance(data.get('results'),list):
        raise ValueError('Actual successful active-parent search response required')
    cap=request.get('topn')
    if type(cap) is not int or not 1<=cap<=100 or len(data['results'])>=cap:
        raise ValueError('Active-parent search completeness is unproven')
    for obj in (request,response,data):
        if any(obj.get(k) for k in ('page_token','next_page_token','nextPageToken','has_more','hasMore','truncated','incomplete','incompleteSearch','pagination_token','continuation_token','cursor','partial','error','errors','warnings')):
            raise ValueError('Paginated or incomplete active-parent proof is unsupported')
    files=data['results'];by_id={}
    for f in files:
        if not isinstance(f,dict) or not f.get('id') or f['id'] in by_id:raise ValueError('Invalid or duplicate active search file')
        by_id[f['id']]=f
    with store.connect() as c:
        rows=[c.execute('SELECT * FROM scent_card_retirements WHERE id=?',(token,)).fetchone() for token in tokens]
    if any(not row or row['status'] not in RETIRED_STATES for row in rows):raise ValueError('No local retirement handoff')
    bodies=[json.loads(row['body']) for row in rows]
    parents={b['entry']['parent_id'] for b in bodies};jobs={b['entry']['job'] for b in bodies}
    if len(parents)!=1 or len(jobs)!=1:raise ValueError('One exact parent and job required per readback')
    parent=next(iter(parents))
    if (not request.get('link_id') or request.get('special_filter_query_str')!="trashed = false and '"+parent+"' in parents"
            or request.get('item_type') not in (None,'image')):
        raise ValueError('Active search must bind exact parent and supported item scope')
    if any(f.get('parent_ids')!=[parent] for f in files):raise ValueError('Active search result has a different parent')
    for b in bodies:
        if b['entry']['remote_id'] in by_id:raise ValueError('Retired ID remains active in bound parent')
        if request.get('item_type')=='image':
            source=Path(b.get('retained_source',''))
            if source.is_symlink() or not source.is_file() or sha(source)!=b['entry']['sha256']:raise ValueError('Image-filter proof lacks exact retained PNG')
            try:
                with Image.open(source) as im:
                    if im.format!='PNG':raise ValueError('Image-filter proof requires actual PNG target bytes')
                    im.verify()
            except (OSError,SyntaxError,ValueError) as exc:raise ValueError('Image-filter proof requires actual PNG target bytes') from exc
    job=dd.get_job(store,next(iter(jobs)));cfg=store.inputs()[1]
    if job['route']['id']!=parent or not accepted(store,job):raise ValueError('Current replacement acceptance/parent changed')
    from ordinary_fourth_retirement import KIND
    from fourth_card_retirement import KIND as CARD_KIND
    kinds = {b['entry'].get('kind') for b in bodies}
    if len(kinds) != 1:raise ValueError('Mixed ordinary-fourth and scent-card readback scopes are unsupported')
    from legacy_layout_retirement import KIND as LEGACY_KIND, validate_missing as validate_legacy_missing
    kind = kinds.pop();ordinary = kind == KIND;fourth_card = kind == CARD_KIND
    legacy_missing = kind == LEGACY_KIND
    destination(job,cfg)
    if legacy_missing:
        for body in bodies:validate_legacy_missing(store,job,body['entry'])
    else:replacement_ready(store,job,ordinary=ordinary,fourth_card=fourth_card)
    replacements=[]
    with store.connect() as c:
        for a in dd.delivery_files(job):
            if not ((a.get('role') == 'studio_alt' or is_square_card(a)) if fourth_card else (a.get('role') == 'studio_alt' if ordinary else is_square_card(a))):continue
            row=c.execute('SELECT t.id,t.body FROM desktop_slots s JOIN desktop_transfers t ON t.id=s.transfer_id WHERE s.job=? AND s.slot=?',(job['id'],dd.asset_slot(a))).fetchone()
            if not row:raise ValueError('Current replacement receipt missing')
            from desktop_name_migration import effective_receipt
            receipt=effective_receipt(c,row['id'],json.loads(row['body']));f=by_id.get(receipt['remote_id'])
            try:size=int(f.get('size')) if f else None
            except (TypeError,ValueError):size=None
            if (not f or f.get('title')!=receipt['destination_name'] or size!=__import__('delivered_bytes').physical(store.root,a['file']['path'],a['file']['sha256']).stat().st_size
                    or (request.get('item_type')=='image' and f.get('mime_type')!='image/png')):
                raise ValueError('Current replacement ID/name/size missing from active search')
            replacements.append({'asset_id':a['asset_id'],'slot':dd.asset_slot(a),'remote_id':receipt['remote_id'],
                'parent_id':parent,'destination_name':receipt['destination_name'],'sha256':a['file']['sha256'],'bytes':size})
    proof={'checked_at':dd.stamp(),'request':request,'response':response,'replacement_signature':job['review_signature'],
        'replacements':replacements,'scope':'active image files in bound parent' if request.get('item_type')=='image' else 'active files in bound parent',
        'basis':('Exact obsolete legacy IDs absent from complete bounded active-parent listing; pinned missing-current-square proof revalidated. No Trash or permanent-deletion claim.' if legacy_missing else
                 'Exact retired IDs absent from complete bounded active-parent listing; current '+('fourth-photo and square-card' if fourth_card else ('fourth-photo' if ordinary else 'square-card'))+' replacements present. No Trash or permanent-deletion claim.')}
    with store.connect() as c:
        c.execute('BEGIN IMMEDIATE')
        for token,row,b in zip(tokens,rows,bodies):
            current=c.execute('SELECT status,body FROM scent_card_retirements WHERE id=?',(token,)).fetchone()
            if not current or tuple(current)!=(row['status'],row['body']):raise ValueError('Retirement audit changed during verification')
            b.setdefault('cloud_absence_history',[]).append(proof)
            b['cloud_absence_readback']=proof
            status='cloud_trashed' if row['status']=='cloud_trashed' else 'cloud_absent_from_parent_verified'
            c.execute('UPDATE scent_card_retirements SET status=?,body=?,updated=? WHERE id=?',(status,json.dumps(b),dd.stamp(),token))
    return {'cloud_absent_from_parent_verified':len(tokens),'tokens':tokens,'scope':proof['scope']}

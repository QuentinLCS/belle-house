"""Future request preparation requires inspected Drive inspiration; old chains stay valid."""
import hashlib
import json
from datetime import datetime, timezone, timedelta
from pathlib import Path

import drive_api

FOLDER_ID = '1J2zefJCtaf_O1jr1JAgKJb4HliewVQEf'


def _date(value):
    d = datetime.fromisoformat(str(value).replace('Z', '+00:00'))
    if d.tzinfo is None:
        raise ValueError('Drive review timestamps need a timezone')
    return d


def _pinned(snapshot, desc, message, raw=False):
    path = (snapshot.parent / str(desc.get('path', ''))).resolve()
    if not desc.get('path') or not path.is_file() or hashlib.sha256(path.read_bytes()).hexdigest() != desc.get('sha256'):
        raise ValueError(message)
    return path.read_bytes() if raw else json.loads(path.read_text())


def listing_children(page, snapshot):
    """Children of one raw folder listing, normalized for either route (connector list_folder/fetch or
    Drive API files.list); the full evidence checks stay in validate_inventory."""
    if page.get('method') == drive_api.LIST_METHOD:
        return drive_api.page_children(page, lambda desc: _pinned(snapshot, desc, 'Raw Drive listing changed'))
    raw = json.loads((snapshot.parent / page['path']).resolve().read_text())
    payload = raw.get('structuredContent', raw)
    payload = json.loads(payload['content']) if isinstance(payload.get('content'), str) else payload
    return payload['files']


def validate_inventory(inventory, snapshot, *, preparing=False, now=None, run_id=None, root=None, review_run=None):
    """r83 inventory checks shared by every route: complete recursive listing from raw connector results, 24-hour
    freshness and active-run membership when preparing, and a fresh visual review of every file in this run.
    review_run: the contract review's run_id (image contracts); None binds the inventory's own run.
    Returns (files by id, visual reviews, checked_at)."""
    if inventory.get('complete') is not True or inventory.get('folder_id') != FOLDER_ID:
        raise ValueError('Complete recursive Drive inventory required')
    checked = _date(inventory['checked_at'])
    if preparing and not timedelta(0) <= (now or datetime.now(timezone.utc)) - checked <= timedelta(hours=24):
        raise ValueError('Refresh Drive reference listing before new generation (24-hour batch freshness)')
    if preparing:
        from reference_run import ACTIVE
        active = json.loads((Path(root) / ACTIVE).read_text())
        if active.get('status') != 'active' or active.get('run_id') != run_id:
            raise ValueError('Reference receipt does not belong to the active workflow entry')
        started = _date(active['started_at'])
        if not started <= _date(inventory['drive_connected_at']) <= checked <= (now or datetime.now(timezone.utc)):
            raise ValueError('This workflow must freshly connect and list Drive after its actual run start')
    expected = inventory.get('run_id') if review_run is None else review_run
    if not expected or expected != inventory.get('run_id'):
        raise ValueError('Reference review and current inventory must bind the same workflow run')
    if preparing and (not run_id or run_id != expected):
        raise ValueError('Pass the current workflow run ID; an earlier run review cannot satisfy this run')
    if not inventory.get('drive_connected_at') or _date(inventory['drive_connected_at']) > checked:
        raise ValueError('Fresh Drive connection and complete listing are required for this run')
    # Raw connector results establish the recursive membership, not caller-written files alone.
    pages = inventory.get('folder_listings') or []
    derived = {}
    listed = set()
    discovered = {FOLDER_ID}
    # AGENTS r139: one evidence route per inventory, so an API inventory can never fall back to weaker receipts.
    api = any(page.get('method') == drive_api.LIST_METHOD for page in pages)
    if api and any(page.get('method') != drive_api.LIST_METHOD for page in pages):
        raise ValueError('An inventory uses one Drive evidence route; mixed connector and Drive API listings are refused')
    for page in pages:
        folder = page['folder_id']
        if folder in listed or folder not in discovered:
            raise ValueError('Duplicate or disconnected folder listing')
        if page.get('method') == drive_api.LIST_METHOD:
            # AGENTS r139: raw Drive API pages read through gws, bound to the read account below.
            children = drive_api.page_children(page, lambda desc: _pinned(snapshot, desc, 'Raw Drive listing changed'))
            if not _date(inventory['drive_connected_at']) <= _date(page['fetched_at']) <= checked:
                raise ValueError('Folder listing must be fetched during this run')
            listed.add(folder)
            for child in children:
                if child['id'] in derived:
                    raise ValueError('Duplicate Drive file identity in recursive listing')
                derived[child['id']] = child
                if child.get('mime_type') == 'application/vnd.google-apps.folder':
                    discovered.add(child['id'])
            continue
        raw_path = (snapshot.parent / page['path']).resolve()
        if hashlib.sha256(raw_path.read_bytes()).hexdigest() != page.get('sha256'):
            raise ValueError('Raw Drive listing changed')
        raw = json.loads(raw_path.read_text())
        payload = raw.get('structuredContent', raw)
        if page.get('method', 'fetch') == 'list_folder':
            # list_folder scans all MIME types up to explicit top_k; a shorter
            # response is exhaustive. This is not typed search pagination.
            args = page.get('request') or {}
            allowed = {'link_id', 'url', 'top_k'}
            limit = args.get('top_k')
            if (set(args) != allowed or args.get('link_id') != 'link_6ab806675a8c8191be91b6baf6bfa899' or
                    args.get('url') != 'https://drive.google.com/drive/folders/' + folder or
                    type(limit) is not int or limit < 1):
                raise ValueError('Bind the exact Personal Drive list_folder request and scan limit')
        elif page.get('method', 'fetch') == 'fetch':
            if payload.get('id') != folder:
                raise ValueError('Raw connector folder identity differs from claimed folder')
            limit = 100  # fetch's documented direct-child cap
        else:
            raise ValueError('Unsupported folder listing method; never infer generic completeness from typed search')
        payload = json.loads(payload['content']) if isinstance(payload.get('content'), str) else payload
        children = payload.get('files')
        if (not isinstance(children, list) or len(children) >= limit or
                payload.get('next_page_token') or payload.get('nextPageToken') or
                payload.get('truncated') or payload.get('partial')):
            raise ValueError('Incomplete/capped folder listing; call list_folder with a larger top_k')
        if not _date(inventory['drive_connected_at']) <= _date(page['fetched_at']) <= checked:
            raise ValueError('Folder listing must be fetched during this run')
        listed.add(folder)
        for child in children:
            if child['id'] in derived:
                raise ValueError('Duplicate Drive file identity in recursive listing')
            derived[child['id']] = child
            if child.get('mime_type') == 'application/vnd.google-apps.folder':
                discovered.add(child['id'])
    if listed != discovered:
        raise ValueError('Every discovered Drive folder must have a complete current listing')
    if api:
        account = inventory.get('drive_api_account') or {}
        drive_api.check_account(_pinned(snapshot, account.get('about') or {}, 'Drive API account evidence changed', raw=True))
        drive_api.check_scopes(_pinned(snapshot, account.get('auth_status') or {}, 'Drive API scope evidence changed', raw=True))
        if not _date(inventory['drive_connected_at']) <= _date(account['fetched_at']) <= checked:
            raise ValueError('Drive API account proof must be fetched during this run')
    files = {f['id']: f for f in inventory['files']}
    if len(files) != len(inventory['files']) or set(files) != set(derived):
        raise ValueError('Inventory must include exactly all files from the raw recursive listing')
    for fid, f in files.items():
        if any(f.get(k) != derived[fid].get(k) for k in ('title', 'mime_type', 'modified_time', 'size')):
            raise ValueError('Inventory metadata differs from raw Drive results')
    all_reviews = inventory.get('visual_reviews', [])
    media = {i: f for i, f in files.items() if f.get('mime_type') != 'application/vnd.google-apps.folder'}
    if len(all_reviews) != len(media) or {x.get('file_id') for x in all_reviews} != set(media):
        raise ValueError('This run must inspect every file, including all descendant folders')
    for item in all_reviews:
        source = media[item['file_id']]
        if item.get('run_id') != expected or item.get('status') != 'visually_reviewed':
            raise ValueError('Every reference needs a new visual review in this run; missing/blocked items remain pending')
        if not checked <= _date(item['fetched_at']) <= _date(item['reviewed_at']) <= (now or datetime.now(timezone.utc)):
            raise ValueError('Old fetch/review timestamps cannot satisfy a fresh workflow run')
        if not isinstance(item.get('observation'), str) or len(item['observation'].strip()) < 25:
            raise ValueError('Every reference needs its own observed visual features')
        receipt = item['download_receipt']
        if api != (receipt.get('method') == drive_api.GET_METHOD) or receipt.get('method') not in (None, drive_api.GET_METHOD):
            raise ValueError('Download receipt route differs from the inventory route; Drive API inventories need files.get receipts')
        if api:
            drive_api.check_receipt(receipt, _pinned(snapshot, receipt, 'Raw download receipt changed'), item['file_id'],
                                    source, item.get('sha256'))
        else:
            receipt_path = (snapshot.parent / receipt['path']).resolve()
            if hashlib.sha256(receipt_path.read_bytes()).hexdigest() != receipt.get('sha256'):
                raise ValueError('Raw download receipt changed')
            fetched = json.loads(receipt_path.read_text())
            fetched = fetched.get('structuredContent', fetched)
            if (fetched.get('id') != item['file_id'] or fetched.get('modified_time') != source.get('modified_time') or
                    str(fetched.get('file_size_bytes')) != str(source.get('size'))):
                raise ValueError('Download receipt does not match current Drive identity/revision')
        original = (snapshot.parent / item['path']).resolve()
        if (hashlib.sha256(original.read_bytes()).hexdigest() != item.get('sha256') or
                str(original.stat().st_size) != str(source.get('size')) or
                item.get('modified_time') != source.get('modified_time')):
            raise ValueError('Freshly inspected bytes/revision do not match inventory')
    return files, all_reviews, checked


def validate_active_run_inventory(inventory, snapshot, root):
    """Fresh preparation or unattempted dispatch on a route without a contract review (source carousel, source
    editorial): the whole r83 inventory check against the active workflow run."""
    from reference_run import ACTIVE
    path = Path(root) / ACTIVE
    if not path.is_file():
        raise ValueError('No active workflow run: run scripts/reference_run.py begin, then list and review Drive again')
    validate_inventory(inventory, snapshot, preparing=True, run_id=json.loads(path.read_text()).get('run_id'), root=root)


def validate(d, contract_path, *, preparing=False, now=None, run_id=None, root=None, replay_path=None):
    review = d.get('drive_reference_review')
    if not review:
        if preparing:
            raise ValueError('Before new generation, inspect the Belle House Drive reference folder and bind drive_reference_review')
        return []  # Historical contracts and request verification are unchanged.
    if review.get('folder_id') != FOLDER_ID:
        raise ValueError('Wrong Drive inspiration folder')
    snapshot = (Path(contract_path).parent / review['inventory_path']).resolve()
    if hashlib.sha256(snapshot.read_bytes()).hexdigest() != review.get('inventory_sha256'):
        raise ValueError('Drive reference inventory changed')
    inventory = json.loads(snapshot.read_text())
    files, all_reviews, checked = validate_inventory(inventory, snapshot, preparing=preparing, now=now, run_id=run_id,
                                                     root=root, review_run=review.get('run_id') or '')
    selected = review.get('selected_file_ids') or []
    if not selected or len(set(selected)) != len(selected):
        raise ValueError('Select distinct suitable Drive inspiration images')
    refs = {r.get('drive_file_id'): r for r in d.get('research_references', []) if r.get('drive_file_id')}
    result = []
    for file_id in selected:
        source, r = files.get(file_id), refs.get(file_id)
        if not source or not r or not source.get('mime_type', '').startswith('image/'):
            raise ValueError('Selected Drive image must belong to this inventory and research_references')
        p = (Path(contract_path).parent / r['path']).resolve()
        if hashlib.sha256(p.read_bytes()).hexdigest() != r.get('sha256'):
            raise ValueError('Inspected reference bytes changed')
        if r.get('drive_modified_time') != source.get('modified_time') or str(p.stat().st_size) != str(source.get('size')):
            raise ValueError('Inspected Drive revision does not match current inventory')
        direct=d.get('prompt_profile') in ('framing-direct-reference-r1','framing-direct-reference-r2','framing-direct-reference-r3','framing-direct-reference-r4-necklace-loop','framing-direct-reference-r5-role-palette','framing-direct-reference-r6-target-footprint','framing-direct-reference-r7-authentic-layout','framing-direct-reference-r8-authentic-complete-group') or (d.get('role') == 'video' and d.get('inspiration_input_revision') == 'direct-drive-original-r1')
        if r.get('review_status') != 'visually_reviewed' or (r.get('model_input') and not direct):
            raise ValueError('Drive inspiration must be inspected; direct creative inputs need the explicit profile')
        if direct and (r.get('model_input') is not True or r.get('use') != 'creative_style_only' or r.get('identity_authority') is not False):
            raise ValueError('Direct creative original must be explicitly nonidentity')
        if not checked <= _date(r.get('reviewed_at')) <= (now or datetime.now(timezone.utc)):
            raise ValueError('Selected observation must be recorded during this run')
        for key in ('observation', 'application', 'selection_reason', 'permitted_use'):
            if not isinstance(r.get(key), str) or len(r[key].strip()) < 15:
                raise ValueError(f'Drive reference needs concrete {key}')
        actual = next(x for x in all_reviews if x['file_id'] == file_id)
        if (r['sha256'] != actual['sha256'] or r['reviewed_at'] != actual['reviewed_at'] or
                r['observation'] != actual['observation']):
            raise ValueError('Selected reference differs from the image reviewed this run')
        if direct and p != (snapshot.parent / actual['path']).resolve():
            raise ValueError('Direct creative input must be the exact inspected inventory original path')
        result.append(r)
    from inspiration_selection import validate_generation_selection
    validate_generation_selection(d, contract_path, inventory, preparing=preparing,
                                  now=now or datetime.now(timezone.utc), root=root, replay_path=replay_path)
    return result


def prompt_section(refs):
    if not refs:
        return ''
    return ('INSPIRATION DIRECTION: Apply the following adapted visual ideas to this original scene. '
            'These are creative direction only; the authenticated product inputs remain the identity authority. '
            'Do not reproduce reference branding, typography or finished advertising artwork.\n' +
            '\n'.join(f'- {r["application"].strip()}' for r in refs) + '\n')

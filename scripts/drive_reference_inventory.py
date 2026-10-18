"""r83 Drive reference inventory through the read-only Drive API route (AGENTS r139), for runs launched from T3 Code.

  collect --out DIR             after `reference_run.py begin`: account and scope proof, the complete recursive
                                listing (every page kept raw), then, after `checked_at`, a raw files.get receipt
                                and the original bytes of every file, checked against Drive's own SHA-256, plus
                                readable contact sheets. Writes DIR/collection.json; nothing is reviewed yet.
  seal --dir DIR --reviews F    attach the reviewer's own observation for every file (F: {"reviews": {file_id:
                                {"observation", "reviewed_at", "inspection_method", ...}}}), write DIR/inventory.json
                                and validate it as the active run's inventory. Visual review is never automated.

Writes only under DIR; never shared state. Run with .venv/bin/python from the repository root.
"""
import argparse
import hashlib
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
import drive_api  # noqa: E402
from drive_reference_review import FOLDER_ID, validate_inventory  # noqa: E402
from reference_run import ACTIVE  # noqa: E402

ROUTE = 'drive-api-read-r1'


def now():
    return datetime.now(timezone.utc).isoformat()


def sha(data):
    return hashlib.sha256(data).hexdigest()


def active_run(root):
    run = json.loads((root / ACTIVE).read_text())
    if run.get('status') != 'active':
        raise ValueError('No active workflow run: run scripts/reference_run.py begin first')
    return run


def collect(out, root=ROOT, runner=None):
    kw = {'runner': runner} if runner else {}
    out = Path(out).resolve()
    if out.exists() and any(out.iterdir()):
        raise ValueError(f'{out} is not empty; every collection starts fresh')
    out.mkdir(parents=True, exist_ok=True)
    run = active_run(root)

    def keep(rel, data):
        p = out / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        with p.open('xb') as f:
            f.write(data)
        return {'path': rel, 'sha256': sha(data)}

    connected = now()
    about = keep('account/about.json', drive_api.about(**kw))
    status = keep('account/auth-status.json', drive_api.auth_status(**kw))
    account = {'about': about, 'auth_status': status, 'fetched_at': now(), 'account': drive_api.READ_ACCOUNT}
    # Phase 1: the whole recursive listing, every page raw.
    pages, files, queue, n = [], [], [FOLDER_ID], 0
    while queue:
        folder = queue.pop(0)
        fetched, parts, token = now(), [], None
        while True:
            request = drive_api.list_request(folder, token)
            raw = drive_api.call(['files', 'list'], request, **kw)
            part = {**keep(f'folder-{n}' + (f'-p{len(parts) + 1}' if parts else '') + '.json', raw), 'request': request}
            parts.append(part)
            token = json.loads(raw).get('nextPageToken')
            if not token:
                break
        page = {'folder_id': folder, 'fetched_at': fetched, 'method': drive_api.LIST_METHOD, **parts[0]}
        if parts[1:]:
            page['continuations'] = parts[1:]
        pages.append(page)
        n += 1
        for child in drive_api.page_children(page, lambda d: json.loads((out / d['path']).read_text())):
            files.append({**child, 'parent_folder_id': folder})
            if child['mime_type'] == drive_api.FOLDER_MIME:
                queue.append(child['id'])
    checked = now()
    # Phase 2: only after checked_at, every file's receipt and original bytes.
    downloads = {}
    for f in files:
        if f['mime_type'] == drive_api.FOLDER_MIME:
            continue
        fetched = now()
        request = drive_api.get_request(f['id'])
        receipt = {**keep(f'downloads/{f["id"]}.json', drive_api.call(['files', 'get'], request, **kw)),
                   'method': drive_api.GET_METHOD, 'request': request}
        body = json.loads((out / receipt['path']).read_text())
        ext = Path(f['title']).suffix.lower() or '.bin'
        media = out / 'media' / (f['id'] + ext)
        media.parent.mkdir(exist_ok=True)
        if media.exists():
            raise ValueError(f'{media} already exists')
        drive_api.call(['files', 'get'], drive_api.media_request(f['id']), output=media, **kw)
        digest = sha(media.read_bytes())
        drive_api.check_receipt(receipt, body, f['id'], f, digest)
        downloads[f['id']] = {'path': str(media.relative_to(out)), 'sha256': digest, 'fetched_at': fetched,
                              'download_receipt': receipt}
    sheets = contact_sheets(out, [f for f in files if f['id'] in downloads and f['mime_type'].startswith('image/')], downloads)
    collection = {'route': ROUTE, 'complete': False, 'folder_id': FOLDER_ID, 'run_id': run['run_id'],
                  'drive_connected_at': connected, 'checked_at': checked, 'drive_api_account': account,
                  'folder_listings': pages, 'files': files, 'downloads': downloads, 'contact_sheets': sheets,
                  'collected_at': now()}
    (out / 'collection.json').write_text(json.dumps(collection, ensure_ascii=False, indent=2) + '\n')
    return collection


def contact_sheets(out, media, downloads):
    from PIL import Image, ImageDraw
    sheets = []
    (out / 'contacts').mkdir(exist_ok=True)
    for start in range(0, len(media), 8):
        canvas = Image.new('RGB', (1600, 1740), '#eeeeee')
        draw = ImageDraw.Draw(canvas)
        members = []
        for k, f in enumerate(media[start:start + 8]):
            with Image.open(out / downloads[f['id']]['path']) as im:
                im = im.convert('RGB')
                im.thumbnail((780, 390))
                x, y = (k % 2) * 800 + (800 - im.width) // 2, (k // 2) * 435 + 28
                canvas.paste(im, (x, y))
            draw.text(((k % 2) * 800 + 8, (k // 2) * 435 + 6), f'{start + k + 1} {f["id"]}', fill='black')
            members.append({'index': start + k + 1, 'file_id': f['id']})
        name = f'contacts/page-{start // 8 + 1:02}.jpg'
        canvas.save(out / name, quality=92)
        sheets.append({'path': name, 'members': members})
    return sheets


def seal(directory, reviews_path, root=ROOT):
    directory = Path(directory).resolve()
    target = directory / 'inventory.json'
    if target.exists():
        raise ValueError(f'{target} already exists; an inventory is sealed once')
    c = json.loads((directory / 'collection.json').read_text())
    run = active_run(root)
    if c.get('run_id') != run['run_id'] or c.get('route') != ROUTE:
        raise ValueError('Collection does not belong to the active run')
    given = json.loads(Path(reviews_path).read_text())['reviews']
    media = [f for f in c['files'] if f['mime_type'] != drive_api.FOLDER_MIME]
    missing = [f['id'] for f in media if f['id'] not in given]
    if missing or set(given) - {f['id'] for f in media}:
        raise ValueError(f'Every collected file needs exactly one review; missing {missing}')
    visual = []
    for f in media:
        r, d = given[f['id']], c['downloads'][f['id']]
        visual.append({'file_id': f['id'], 'run_id': c['run_id'], 'status': 'visually_reviewed', 'fetched_at': d['fetched_at'],
                       'reviewed_at': r['reviewed_at'], 'path': d['path'], 'sha256': d['sha256'],
                       'modified_time': f['modified_time'], 'observation': r['observation'],
                       **{k: r[k] for k in ('inspection_method', 'contact_sheet', 'contact_index') if k in r},
                       'download_receipt': d['download_receipt']})
    inventory = {'complete': True, 'route': ROUTE, 'folder_id': c['folder_id'], 'run_id': c['run_id'],
                 'drive_connected_at': c['drive_connected_at'], 'checked_at': c['checked_at'],
                 'drive_api_account': c['drive_api_account'], 'folder_listings': c['folder_listings'], 'files': c['files'],
                 'visual_reviews': visual, 'review_completed_at': max(v['reviewed_at'] for v in visual),
                 'inspection_status': 'complete', 'reviewer': json.loads(Path(reviews_path).read_text()).get('reviewer')}
    data = (json.dumps(inventory, ensure_ascii=False, indent=2) + '\n').encode()
    validate_inventory(json.loads(data), target, preparing=True, run_id=run['run_id'], root=root)
    with target.open('xb') as f:
        f.write(data)
    return target, sha(data)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest='cmd', required=True)
    c = sub.add_parser('collect')
    c.add_argument('--out', required=True)
    s = sub.add_parser('seal')
    s.add_argument('--dir', required=True)
    s.add_argument('--reviews', required=True)
    a = ap.parse_args()
    if a.cmd == 'collect':
        r = collect(a.out)
        print(json.dumps({'files': len(r['files']), 'downloads': len(r['downloads']), 'contact_sheets': len(r['contact_sheets']),
                          'checked_at': r['checked_at']}, indent=2))
    else:
        path, digest = seal(a.dir, a.reviews)
        print(json.dumps({'inventory': str(path), 'sha256': digest}, indent=2))


if __name__ == '__main__':
    main()

#!/usr/bin/env python3
"""Manual Google Drive API test. Never schedule; ask Quentin anew before every run.

No-op by default. --live requires an interactive confirmation and a separately
configured OAuth token. It does NOT extract credentials from the Codex connector.
"""
import argparse
import json
import os
from pathlib import Path
import sys
from urllib.error import HTTPError
from urllib.parse import urlencode, quote
from urllib.request import Request, urlopen

FILE_ID = '1cvvy4POePI5UeG5tXUuCADE63tl-1bd3'
EXPECTED_EMAIL = 'quentin.lechasles@gmail.com'
STATE = Path(__file__).resolve().parents[1] / 'data/state/manual-comment-test.json'


class DriveAPI:
    def __init__(self, token):
        self.token = token

    def call(self, method, path, params=None, body=None):
        url = 'https://www.googleapis.com/drive/v3/' + path
        if params:
            url += '?' + urlencode(params)
        data = json.dumps(body).encode() if body is not None else None
        req = Request(url, data=data, method=method, headers={
            'Authorization': 'Bearer ' + self.token, 'Content-Type': 'application/json'})
        # No automatic retries: POST timeouts may already have created a comment.
        with urlopen(req, timeout=20) as response:
            raw = response.read()
            return json.loads(raw) if raw else {}


def save(state):
    STATE.parent.mkdir(parents=True, exist_ok=True)
    STATE.write_text(json.dumps(state, indent=2) + '\n')


def execute(api, save_state):
    profile = api.call('GET', 'about', {'fields':'user(emailAddress)'})
    if profile.get('user', {}).get('emailAddress') != EXPECTED_EMAIL:
        raise RuntimeError('Wrong Google account; no comment created')
    base = f'files/{FILE_ID}'
    meta = api.call('GET', base, {'fields':'id,mimeType,capabilities(canComment)'})
    if meta.get('id') != FILE_ID or not meta.get('capabilities', {}).get('canComment'):
        raise RuntimeError('Target/comment capability not verified; no comment created')
    # Read every page before the single test. Any error prevents creation.
    page = None
    while True:
        params = {'fields':'nextPageToken,comments(id)', 'pageSize':100}
        if page: params['pageToken'] = page
        listing = api.call('GET', base + '/comments', params)
        page = listing.get('nextPageToken')
        if not page: break
    save_state({'status':'create_pending_unknown_outcome', 'file_id':FILE_ID})
    created = api.call('POST', base + '/comments', {'fields':'id,content'}, {'content':'test'})
    comment_id = created.get('id')
    if not comment_id:
        raise RuntimeError('Create outcome unknown. Do not retry; inspect comments manually by API')
    path = base + '/comments/' + quote(comment_id, safe='')
    # Delete immediately, before any optional content readback or other network call.
    try:
        save_state({'status':'cleanup_required','file_id':FILE_ID,'comment_id':comment_id})
    finally:
        try:
            api.call('DELETE', path)
        except Exception:
            print(f'Cleanup failed. Delete only test comment {comment_id}; do not rerun creation.', file=sys.stderr)
            raise
    check = api.call('GET', path, {'fields':'id,deleted', 'includeDeleted':'true'})
    if not check.get('deleted'):
        raise RuntimeError('Deletion not confirmed; inspect the saved test ID before another test')
    save_state({'status':'deleted_verified','file_id':FILE_ID,'comment_id':comment_id})
    return comment_id


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--live', action='store_true')
    args = parser.parse_args()
    if not args.live:
        print('No network requests. Live testing requires fresh user permission, --live and interactive confirmation.')
        return 0
    if not sys.stdin.isatty():
        parser.error('Unattended testing is prohibited')
    if STATE.exists() and json.loads(STATE.read_text()).get('status') != 'deleted_verified':
        parser.error('Previous test needs investigation/cleanup; do not create another')
    token = os.environ.get('BELLE_HOUSE_GOOGLE_ACCESS_TOKEN')
    if not token:
        parser.error('No separately configured OAuth token. Connector credentials are not accessible here.')
    print(f'One comment exactly "test" will be created and deleted on {FILE_ID}.')
    print('This may trigger a notification even if deleted. Permission is required for this run only.')
    if input('Quentin: type POST AND DELETE test to approve this run: ') != 'POST AND DELETE test':
        print('Cancelled; no network requests.')
        return 1
    try:
        execute(DriveAPI(token), save)
    except HTTPError as error:
        print(f'Google API HTTP {error.code}. Inspect the local test state before retrying.', file=sys.stderr)
        return 1
    except Exception as error:
        print(f'Test incomplete ({type(error).__name__}); inspect local state. Never blindly retry.', file=sys.stderr)
        return 1
    print('Single test comment deleted and deletion verified. No workbook contents changed.')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())

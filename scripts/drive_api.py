"""Read-only Google Drive API v3 evidence through the gws CLI (AGENTS r139).

Runs launched from T3 Code have no Codex Desktop Google Drive connector, and the personal account's
Advanced Protection blocks unverified API clients. The Belle House reference folder is shared with
quentin@behavy.org, so this route reads it as that account: every call returns gws's exact stdout
bytes, which callers keep unchanged as evidence, and an inventory binds an about.get account proof
plus the locally granted OAuth scopes. Read-only: nothing here deletes, uploads or writes shared state.
"""
import json
import os
import shutil
import subprocess
import tempfile
from pathlib import Path

REVISION = 'gws-drive-api-read-r1'
READ_ACCOUNT = 'quentin@behavy.org'
READ_SCOPES = ('https://www.googleapis.com/auth/drive', 'https://www.googleapis.com/auth/drive.readonly')
CONFIG_DIR = '~/.config/gws'
FOLDER_MIME = 'application/vnd.google-apps.folder'
LIST_METHOD = 'drive_api_files_list'
GET_METHOD = 'drive_api_files_get'
ABOUT_FIELDS = 'user(emailAddress,permissionId)'
LIST_FIELDS = 'nextPageToken,incompleteSearch,files(id,name,mimeType,modifiedTime,size,sha256Checksum)'
GET_FIELDS = 'id,name,mimeType,modifiedTime,size,sha256Checksum'
PAGE_SIZE = 1000
# Variables that would let gws use another identity or client than its stored credentials.
OVERRIDES = ('GOOGLE_WORKSPACE_CLI_TOKEN', 'GOOGLE_WORKSPACE_CLI_CREDENTIALS_FILE', 'GOOGLE_WORKSPACE_CLI_CLIENT_ID',
             'GOOGLE_WORKSPACE_CLI_CLIENT_SECRET', 'GOOGLE_WORKSPACE_PROJECT_ID', 'GOOGLE_APPLICATION_CREDENTIALS')


class DriveApiError(ValueError):
    def __init__(self, message, status=None, raw=b''):
        super().__init__(message)
        self.status = status
        self.raw = raw


def env():
    e = {k: v for k, v in os.environ.items() if k not in OVERRIDES}
    e['GOOGLE_WORKSPACE_CLI_CONFIG_DIR'] = str(Path(CONFIG_DIR).expanduser())
    return e


def run(args, runner=subprocess.run, output=None):
    """gws in an isolated environment and an empty working directory (gws reads .env from its cwd). gws only
    writes --output inside its cwd, so a download lands there first and moves to `output` after success."""
    with tempfile.TemporaryDirectory(prefix='belle-gws-') as cwd:
        done = runner(['gws', *args, *(['--output', 'download.bin'] if output is not None else [])],
                      env=env(), cwd=cwd, capture_output=True, timeout=300)
        if output is not None and done.returncode == 0:
            staged = Path(cwd) / 'download.bin'
            if not staged.is_file():
                raise DriveApiError('gws reported success without the downloaded file')
            promote(staged, Path(output))
        return done


def promote(staged, target):
    """Publish a complete download only: copy beside the destination, fsync, then hard-link it into place, which
    never replaces an existing file. Any failure leaves the destination absent (or untouched) and no temp file."""
    fd, tmp = tempfile.mkstemp(prefix='.' + target.name + '.', suffix='.part', dir=target.parent)
    try:
        with os.fdopen(fd, 'wb') as out, staged.open('rb') as src:
            shutil.copyfileobj(src, out)
            out.flush()
            os.fsync(out.fileno())
        try:
            os.link(tmp, target)
        except FileExistsError:
            raise DriveApiError(f'{target} already exists') from None
    finally:
        Path(tmp).unlink(missing_ok=True)


def call(path, params, output=None, runner=subprocess.run):
    """Exact gws stdout bytes for `gws drive <path...> --params <json>`. Any non-zero exit raises; it is
    never read as an empty or absent result."""
    args = ['drive', *path, '--params', json.dumps(params, sort_keys=True)]
    done = run(args, runner, output)
    if done.returncode != 0:
        status = None
        try:
            status = json.loads(done.stdout or b'{}').get('error', {}).get('code')
        except ValueError:
            pass
        raise DriveApiError(f'gws drive {" ".join(path)} failed (exit {done.returncode}, HTTP {status})', status, done.stdout)
    return done.stdout


def auth_status(runner=subprocess.run):
    """`gws auth status` bytes: the stored credential's granted scopes (no secrets)."""
    done = run(['auth', 'status'], runner)
    if done.returncode != 0:
        raise DriveApiError('gws auth status failed')
    check_scopes(done.stdout)
    return done.stdout


def check_scopes(raw):
    scopes = json.loads(raw).get('scopes')
    if not isinstance(scopes, list) or not all(isinstance(s, str) for s in scopes) or not set(READ_SCOPES) & set(scopes):
        raise ValueError('Drive API inventory needs a full Drive or Drive read-only grant; a narrower scope can hide files')


def check_account(raw):
    if (json.loads(raw).get('user') or {}).get('emailAddress') != READ_ACCOUNT:
        raise ValueError('Drive API reference evidence must come from ' + READ_ACCOUNT)


def about(runner=subprocess.run):
    raw = call(['about', 'get'], {'fields': ABOUT_FIELDS}, runner=runner)
    check_account(raw)
    return raw


def list_request(folder, page_token=None):
    r = {'q': f"'{folder}' in parents and trashed = false", 'pageSize': PAGE_SIZE, 'fields': LIST_FIELDS,
         'supportsAllDrives': True, 'includeItemsFromAllDrives': True}
    if page_token is not None:
        r['pageToken'] = page_token
    return r


def get_request(file_id):
    return {'fileId': file_id, 'fields': GET_FIELDS, 'supportsAllDrives': True}


def media_request(file_id):
    return {'fileId': file_id, 'alt': 'media', 'supportsAllDrives': True}


def normalized(child):
    """The connector-shaped record every inventory check compares (title, mime_type, modified_time, size)."""
    out = {'id': child['id'], 'title': child['name'], 'mime_type': child['mimeType'],
           'modified_time': child.get('modifiedTime'), 'size': None if child.get('size') is None else str(child['size'])}
    return out


def page_children(page, load):
    """Normalized children of one folder's files.list chain: the first page in page['path'], each later page in
    page['continuations'] with the previous nextPageToken. load(desc) returns a pinned raw JSON body."""
    folder = page['folder_id']
    chain = [page, *(page.get('continuations') or [])]
    children, token = [], None
    for i, part in enumerate(chain):
        if part.get('request') != list_request(folder, token):
            raise ValueError('Bind the exact Drive API files.list request for this folder and page')
        body = load(part)
        files = body.get('files')
        if not isinstance(files, list) or body.get('incompleteSearch') is not False or len(files) > PAGE_SIZE:
            raise ValueError('Incomplete Drive API listing')
        token = body.get('nextPageToken')
        if token and i == len(chain) - 1:
            raise ValueError('Drive API listing has an unfetched page; follow nextPageToken')
        if not token and i != len(chain) - 1:
            raise ValueError('Drive API listing continues past its last page')
        children += [normalized(f) for f in files]
    return children


def check_receipt(receipt, body, file_id, source, original_sha256):
    """A files.get receipt: exact request, the inventory's id/revision/size, and Drive's own SHA-256 of the
    stored bytes equal to the downloaded original's."""
    if receipt.get('request') != get_request(file_id):
        raise ValueError('Bind the exact Drive API files.get request')
    if (body.get('id') != file_id or body.get('modifiedTime') != source.get('modified_time')
            or str(body.get('size')) != str(source.get('size'))):
        raise ValueError('Download receipt does not match current Drive identity/revision')
    if not body.get('sha256Checksum'):
        raise ValueError('Drive did not report a SHA-256 for this file; hold it rather than trust unverified bytes')
    if body['sha256Checksum'] != original_sha256:
        raise ValueError('Downloaded bytes differ from Drive SHA-256')

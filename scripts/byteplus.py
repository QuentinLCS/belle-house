#!/usr/bin/env python3
"""Read-only BytePlus setup and connectivity checks. Never submits generation jobs."""
import argparse
import getpass
import json
import os
import re
import stat
import ssl
from datetime import datetime, timezone
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, build_opener, HTTPRedirectHandler, HTTPSHandler

ROOT = Path(__file__).resolve().parents[1]
BASE = 'https://ark.ap-southeast.bytepluses.com/api/v3'
MODEL = 'dreamina-seedance-2-0-260128'
KEY_FILE = ROOT / 'data/state/secrets/byteplus-api-key'

class SetupError(ValueError):
    pass

class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        # Do not forward credentials to a redirect destination.
        return None

def opener():
    """HTTPS opener that refuses redirects and verifies certificates against the macOS
    system trust store (truststore) when installed: python.org builds otherwise lack the
    keychain roots and fail verification. Verification is never disabled."""
    try:
        import truststore
        return build_opener(NoRedirect(), HTTPSHandler(context=truststore.SSLContext(ssl.PROTOCOL_TLS_CLIENT)))
    except ImportError:
        return build_opener(NoRedirect())


def load_key(path=KEY_FILE):
    key = os.environ.get('BELLE_HOUSE_ARK_API_KEY')
    if not key:
        path = Path(path)
        if path.is_symlink():
            raise SetupError('Credential file must not be a symlink')
        if not path.is_file():
            raise SetupError('API key not configured; run configure-key in a private terminal')
        info = path.stat()
        if stat.S_IMODE(info.st_mode) & 0o077 or info.st_uid != os.getuid():
            raise SetupError('Credential file must be owned by you with mode 600')
        key = path.read_text().strip()
    if not key or not re.fullmatch(r'[A-Za-z0-9_.-]{16,512}', key):
        raise SetupError('Invalid API key format')
    return key

def configure_key(path=KEY_FILE):
    # Never take a credential as a CLI argument, echo it, or write it to the review UI.
    key = getpass.getpass('BytePlus API key (hidden): ').strip()
    if not re.fullmatch(r'[A-Za-z0-9_.-]{16,512}', key):
        raise SetupError('Invalid API key format')
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, 'w') as f:
        f.write(key + '\n')
    return {'configured': True, 'generation_enabled': False}

def check_connection(key, opener=None):
    query = urlencode({'page_size':1, 'filter.model':MODEL})
    req = Request(BASE + '/contents/generations/tasks?' + query,
                  headers={'Authorization':'Bearer ' + key, 'Accept':'application/json'}, method='GET')
    opener = opener or globals()['opener']()
    try:
        with opener.open(req, timeout=20) as response:
            payload = json.loads(response.read(1024 * 1024))
    except HTTPError as e:
        # Provider error bodies and request objects may contain sensitive data.
        raise SetupError(f'BytePlus returned HTTP {e.code}; no generation was submitted') from None
    except URLError as e:
        if isinstance(e.reason, ssl.SSLCertVerificationError):
            raise SetupError('TLS certificate verification failed in this Python runtime; use the documented project runtime. Never disable verification. No generation was submitted') from None
        raise SetupError('BytePlus connection failed; no generation was submitted') from None
    except (TimeoutError, OSError, ValueError):
        raise SetupError('BytePlus connection failed; no generation was submitted') from None
    if not isinstance(payload, dict) or not isinstance(payload.get('items'), list):
        raise SetupError('Unexpected BytePlus response; access is not confirmed')
    return {'api_authentication_verified':True, 'model':MODEL,
            'generation_access_verified':False, 'paid_generation_enabled':False,
            'checked_at':datetime.now(timezone.utc).isoformat(),
            'note':'Task-list access verifies the key, not model activation, quota or billing coverage.'}

def status(root=ROOT):
    root = Path(root)
    account = root/'data/state/byteplus-account.json'
    try:
        load_key(root/'data/state/secrets/byteplus-api-key'); key_present=True
    except SetupError:
        key_present=False
    return {'provider':'BytePlus ModelArk', 'model':MODEL, 'api_key_configured':key_present,
            'paid_generation_enabled':False,
            'account':json.loads(account.read_text()) if account.exists() else {'status':'unverified'}}

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('command',choices=['status','configure-key','check'])
    args=parser.parse_args()
    try:
        if args.command=='configure-key':result=configure_key()
        elif args.command=='check':
            result=check_connection(load_key())
            out=ROOT/'data/state/byteplus-connection.json'
            out.parent.mkdir(parents=True,exist_ok=True)
            out.write_text(json.dumps(result,indent=2)+'\n')
        else:result=status()
        print(json.dumps(result,indent=2))
    except (SetupError,FileExistsError) as e:
        parser.exit(1, ('Credential already exists; replacement requires explicit rotation.\n' if isinstance(e,FileExistsError) else str(e)+'\n'))

if __name__=='__main__':main()

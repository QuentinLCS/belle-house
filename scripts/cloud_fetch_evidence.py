"""Pinned raw Drive fetch + downloaded bytes + normal-parent membership proof.

This alternative never invents MD5 or trash flags omitted by the connector.
It authenticates observed identity/name/parent/bytes from retained tool evidence;
it is not a cryptographic attestation of the remote service itself.
"""
import hashlib
import json
from datetime import datetime, timezone, timedelta
from urllib.parse import urlsplit


def checked(value, minimum=None):
    try:result=datetime.fromisoformat(value)
    except (TypeError,ValueError):raise ValueError('Fetch evidence needs an actual observation time')
    if result.tzinfo is None or result>datetime.now(timezone.utc) or (minimum and result<minimum):
        raise ValueError('Fetch evidence observation is stale or in the future')
    return result


def verify(root, proof, *, remote_id, parent_id, name, sha256, size=None, minimum=None):
    from desktop_name_migration import pinned
    # Pre-rename observations expire after 24 hours; post-rename observations
    # additionally must follow the exact local handoff. Neither floor is optional.
    floor=datetime.now(timezone.utc)-timedelta(hours=24)
    minimum=max(floor,minimum) if minimum is not None else floor
    if root is None or not isinstance(proof,dict):raise ValueError('Pinned raw fetch evidence requires an explicit storage root')
    if proof.get('revision')!='drive-raw-fetch-proof-r1':raise ValueError('Unknown raw fetch proof revision')
    tool_path=pinned(root,proof.get('tool_receipt') or {});tool=json.loads(tool_path.read_text())
    request=tool.get('request') or {};result=tool.get('result') or {};payload=result.get('structuredContent') or {}
    observed=checked(tool.get('observed_at'),minimum)
    url=urlsplit(request.get('url',''))
    if (tool.get('tool')!='google_drive_fetch' or request.get('download_raw_file') is not True
            or request.get('include_base64') is not False or not request.get('link_id')
            or result.get('isError') is not False or url.scheme!='https' or url.hostname!='drive.google.com'
            or url.path!=f'/file/d/{remote_id}/view' or url.query or url.fragment):
        raise ValueError('Exact authenticated raw-file fetch receipt required')
    if (payload.get('id')!=remote_id or payload.get('parent_ids')!=[parent_id]
            or payload.get('file_name')!=name or payload.get('title')!=name
            or type(payload.get('file_size_bytes')) is not int or payload['file_size_bytes']<1):
        raise ValueError('Fetch identity, filename, parent or byte count differ')
    uri=payload.get('file_uri') or {};download_url=urlsplit(uri.get('download_url',''))
    if (download_url.scheme!='https' or not download_url.hostname or not uri.get('file_id')
            or uri.get('file_name')!=name):raise ValueError('Raw fetch file URI is absent or mismatched')
    nested=payload.get('structuredContent') or {}
    for key in ('id','parent_ids','file_name','file_size_bytes','title','mime_type'):
        if key in nested and nested[key]!=payload.get(key):raise ValueError('Contradictory nested fetch identity')
    if 'file_uri' in nested:
        for key in ('download_url','file_id','file_name'):
            if nested['file_uri'].get(key)!=uri.get(key):raise ValueError('Contradictory raw fetch file URI')
    ep=pinned(root,proof.get('download_evidence') or {});e=json.loads(ep.read_text())
    if (pinned(root,{'path':e.get('tool_receipt_path',''),'sha256':e.get('tool_receipt_sha256')})!=tool_path or e.get('tool_receipt_sha256')!=proof['tool_receipt']['sha256']
            or e.get('remote_id')!=remote_id or e.get('sha256')!=sha256
            or checked(e.get('observed_at'),minimum)!=observed):
        raise ValueError('Downloaded bytes do not bind the exact raw fetch receipt')
    download=pinned(root,e);data=download.read_bytes()
    if (hashlib.sha256(data).hexdigest()!=sha256 or len(data)!=e.get('bytes')
            or len(data)!=payload['file_size_bytes'] or (size is not None and len(data)!=size)):
        raise ValueError('Fresh downloaded bytes or size differ')
    dom_path=pinned(root,proof.get('normal_parent') or {});dom=json.loads(dom_path.read_text())
    checked(dom.get('checked_at'),minimum);u=urlsplit(dom.get('url',''))
    if (u.scheme!='https' or u.hostname!='drive.google.com' or u.path!=f'/drive/folders/{parent_id}'
            or u.query or u.fragment or dom.get('dom_ids',[]).count(remote_id)!=1):
        raise ValueError('Exact live normal-parent membership evidence required')
    matches=[r for r in dom.get('records',[]) if r.get('id')==remote_id]
    if (len(matches)!=1 or matches[0].get('parent_ids')!=[parent_id]
            or matches[0].get('name')!=name or matches[0].get('size')!=len(data)):
        raise ValueError('Normal-parent observed file metadata differs')
    md5=hashlib.md5(data).hexdigest()
    for observed_metadata in (payload,nested,matches[0]):
        if ('trashed' in observed_metadata and observed_metadata['trashed'] is not False
                or 'md5Checksum' in observed_metadata and observed_metadata['md5Checksum']!=md5
                or 'sha256Checksum' in observed_metadata and observed_metadata['sha256Checksum']!=sha256):
            raise ValueError('Present raw fetch or membership status/checksum contradicts downloaded bytes')
    return {'observed_download_md5':md5,'id':remote_id,'parents':[parent_id],'name':name,'size':len(data),
            'sha256':sha256,'checked_at':tool['observed_at'],'download_path':str(download),
            'proof_revision':proof['revision'],'membership_basis':'observed in exact live normal parent; no inferred trashed flag'}

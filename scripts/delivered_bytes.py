"""Read a delivered copy that cleanup removed locally from its exact Drive copy (cloud-copy-mapping-r1).

Quentin, 20 October 2026: once a deliverable is verified on Google Drive nothing is kept locally for it, and verifiers
that re-read delivered files read the Drive copy instead of failing. Only a path with a per-file removal record
(output_archive.cloud_copy_mapping_path, written by cleanup before its unlink) is ever resolved, and only while:

- the record's transfer is cloud_verified with the same sha256;
- its effective destination (desktop_name_migration.effective_receipt follows a verified same-ID rename) is a regular,
  non-symlink file inside the Drive delivery root, with the receipt's Drive ID and size;
- an unchanged instance of that file hashes to exactly the recorded bytes. A proof is cached against the file's
  (device, inode, size, mtime_ns, ctime_ns) and the receipt, and any change re-hashes it (Drive downloads an online-only
  copy into its own cache to do so; Quentin allowed that).

Anything else raises ValueError and the caller holds. Callers keep the recorded project path for every comparison and
use the returned Drive path only to read content. Upload sources, staging, preimages, recovery and evidence of fresh
downloads never use this module.
"""
import hashlib
import json
import os
import sqlite3
from contextlib import closing
from pathlib import Path

REVISION = 'cloud-copy-mapping-r1'
PROOF = 'cloud-copy-proof-r1'


class Unavailable(ValueError):
    pass


def _rel(root, path):
    root = Path(root).resolve()
    p = Path(path)
    p = p if p.is_absolute() else root / p
    rel = os.path.relpath(os.path.realpath(str(p)), str(root))  # same spelling as the resolved root (/var vs /private/var)
    if rel.startswith('..') or os.path.isabs(rel):
        raise Unavailable('Removed copies live inside the project: ' + str(path))
    return rel


def record(root, path):
    """The removal record of path, or None: only while path is absent locally."""
    import output_archive
    root = Path(root).resolve()
    rel = _rel(root, path)
    if os.path.lexists(root / rel):
        return None
    p = output_archive.cloud_copy_mapping_path(root, rel)
    if not p.is_file() or p.is_symlink():
        return None
    data = json.loads(p.read_text())
    if data.get('revision') != REVISION or data.get('path') != rel:
        return None
    return data


def _proof_path(root, rel):
    return Path(root) / 'data/state/output-archives/cloud-copies/proofs' / (hashlib.sha256(rel.encode()).hexdigest()[:32] + '.json')


def _key(st):
    return [st.st_dev, st.st_ino, st.st_size, st.st_mtime_ns, st.st_ctime_ns]


def _hash_instance(path):
    """(sha256, identity) of one unchanged instance of path: hydrate an online-only copy first, then hash through an
    O_NOFOLLOW descriptor whose identity (incl. ctime) is equal before and after and still named by path."""
    import desktop_delivery as desktop
    if desktop._dataless(path):
        desktop._hydrate(path)
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW)
    try:
        before = os.fstat(fd)
        h = hashlib.sha256()
        with os.fdopen(os.dup(fd), 'rb') as f:
            for block in iter(lambda: f.read(1024 * 1024), b''):
                h.update(block)
        after = os.fstat(fd)
        named = os.stat(path)
    finally:
        os.close(fd)
    if _key(before) != _key(after) or _key(named) != _key(after):
        raise Unavailable('Drive copy changed while it was hashed: ' + str(path))
    return h.hexdigest(), _key(after)


def _write_proof(path, data):
    """Atomic proof write with a unique temporary file (dashboard requests may refresh the same proof concurrently)."""
    import tempfile
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=path.parent, prefix='.proof-')
    try:
        with os.fdopen(fd, 'wb') as f:
            f.write(data)
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp, path)
    except BaseException:
        if os.path.exists(tmp):
            os.unlink(tmp)
        raise


def _delivery_root(root):
    cfg = json.loads((Path(root) / 'config/workflow.json').read_text())
    return Path(cfg['desktop_delivery']['delivery_root']).resolve()


def verify_transfer_copy(root, transfer_id, digest, size, proof_rel, cache=True, fresh=False):
    """The Drive path of transfer_id's effective destination when it holds exactly digest/size now; raises Unavailable.
    The proof is cached under proof_rel against the identity of the instance actually hashed and the receipt; cache=False
    neither reads nor writes it (dry runs), fresh=True always re-hashes (destructive boundaries)."""
    import desktop_delivery as desktop
    import desktop_name_migration
    root = Path(root).resolve()
    with closing(sqlite3.connect(f'file:{root / "data/state/dashboard.sqlite3"}?mode=ro', uri=True)) as c:
        c.row_factory = sqlite3.Row
        row = c.execute('SELECT * FROM desktop_transfers WHERE id=?', (transfer_id,)).fetchone()
        if row is None or row['status'] != 'cloud_verified' or row['sha256'] != digest:
            raise Unavailable('No verified transfer of these bytes: ' + str(transfer_id))
        try:
            body = desktop_name_migration.effective_receipt(c, row['id'], json.loads(row['body']))
        except ValueError as exc:
            raise Unavailable('Delivered destination unresolved: ' + str(exc)) from exc
    dest = Path(body.get('destination') or '')
    if body.get('sha256') != digest or not body.get('remote_id'):
        raise Unavailable('Transfer receipt is incomplete: ' + str(transfer_id))
    if not dest.is_absolute() or dest.is_symlink() or not dest.is_file():
        raise Unavailable('Delivered copy missing on the Drive mount: ' + str(dest))
    if not dest.resolve().is_relative_to(_delivery_root(root)):
        raise Unavailable('Delivered copy is outside the Drive delivery root: ' + str(dest))
    try:
        if desktop.drive_id(dest) != body['remote_id']:
            raise Unavailable('Drive copy has another Drive ID: ' + str(dest))
    except OSError as exc:
        raise Unavailable(str(exc)) from exc
    st = os.stat(dest)
    if st.st_size != size:
        raise Unavailable('Drive copy has another size: ' + str(dest))
    proof_path = _proof_path(root, proof_rel)
    binding = {'revision': PROOF, 'path': proof_rel, 'transfer_id': row['id'], 'remote_id': body['remote_id'],
               'destination': str(dest), 'sha256': digest}
    try:
        proof = json.loads(proof_path.read_text()) if proof_path.is_file() else None
    except (ValueError, OSError):
        proof = None
    cached = (cache and not fresh and isinstance(proof, dict) and {k: proof.get(k) for k in binding} == binding
              and proof.get('identity') == _key(st))
    if not cached:
        try:
            got, identity = _hash_instance(dest)
        except OSError as exc:
            raise Unavailable(str(exc)) from exc
        if got != digest:
            raise Unavailable('Drive copy now holds other bytes: ' + str(dest))
        if cache:
            _write_proof(proof_path, (json.dumps({**binding, 'identity': identity}, sort_keys=True) + '\n').encode())
    return dest


def resolve(root, path, expected_sha256=None):
    """(Drive path, sha256, bytes) of a removed copy's verified exact Drive copy; raises Unavailable otherwise."""
    root = Path(root).resolve()
    rel = _rel(root, path)
    data = record(root, rel)
    if data is None:
        raise Unavailable('No removed-copy record for ' + rel)
    member = data.get('member') or {}
    digest, size = member.get('sha256'), member.get('bytes')
    if expected_sha256 is not None and digest != expected_sha256:
        raise Unavailable('Removed copy holds other bytes than expected: ' + rel)
    dest = verify_transfer_copy(root, data.get('transfer_id'), digest, size, rel)
    import desktop_delivery as desktop
    if desktop.drive_id(dest) != member.get('remote_id'):
        raise Unavailable('Removed copy record names another Drive item: ' + rel)
    return dest, digest, size


def physical(root, path, expected_sha256=None):
    """The file to open for path's content: the local file when present, else its verified Drive copy."""
    root = Path(root).resolve()
    p = Path(path) if Path(path).is_absolute() else root / path
    if os.path.lexists(p):
        return p
    return resolve(root, p, expected_sha256)[0]


def verified(root, path, expected_sha256):
    """The file to read for path after proving it holds exactly expected_sha256: the local regular non-symlink file, or
    a removed copy's verified Drive copy. Raises Unavailable otherwise."""
    root = Path(root).resolve()
    p = Path(path) if Path(path).is_absolute() else root / path
    _rel(root, p)  # inside the project
    if not os.path.realpath(p).startswith(str(root) + os.sep):
        raise Unavailable('Pinned file resolves outside the project: ' + str(p))
    if os.path.lexists(p):
        if p.is_symlink() or not p.is_file() or sha256(root, p) != expected_sha256:
            raise Unavailable('Missing/changed pinned file: ' + str(p))
        return p
    return resolve(root, p, expected_sha256)[0]


def read_bytes(root, path, expected_sha256=None):
    """path's bytes (local, or its verified Drive copy), hash-checked against expected_sha256 when given."""
    data = physical(root, path, expected_sha256).read_bytes()
    if expected_sha256 is not None and hashlib.sha256(data).hexdigest() != expected_sha256:
        raise Unavailable('Content changed while reading: ' + str(path))
    return data


def sha256(root, path):
    """sha256 of path: the local file's, or a removed copy's verified Drive bytes."""
    root = Path(root).resolve()
    p = Path(path) if Path(path).is_absolute() else root / path
    if os.path.lexists(p):
        h = hashlib.sha256()
        with open(p, 'rb') as f:
            for block in iter(lambda: f.read(1024 * 1024), b''):
                h.update(block)
        return h.hexdigest()
    return resolve(root, p)[1]


def available(root, path):
    """Whether path exists locally or is a removed copy whose Drive copy verifies."""
    try:
        physical(root, path)
        return True
    except Unavailable:
        return False


def mappings_for_remote(root, remote_id):
    """(record path, record) of removed copies whose bytes sit in Drive item remote_id."""
    folder = Path(root) / 'data/state/output-archives/cloud-copies'
    out = []
    for p in sorted(folder.glob('*.json')) if folder.is_dir() else []:
        try:
            data = json.loads(p.read_text())
        except (ValueError, OSError):
            continue
        if data.get('revision') == REVISION and (data.get('member') or {}).get('remote_id') == remote_id:
            out.append((p, data))
    return out


def restore_before_overwrite(root, remote_id, previous_sha256, backup):
    """Before a delivery overwrites Drive item remote_id: put back every removed copy whose recorded bytes are the ones
    being overwritten, from the delivery's own verified backup, and drop its record, so provenance that pins the old
    bytes keeps them locally. Never overwrites an existing local file. Returns the restored paths."""
    import tempfile
    root = Path(root).resolve()
    restored = []
    for record_path, data in mappings_for_remote(root, remote_id):
        if (data.get('member') or {}).get('sha256') != previous_sha256:
            continue
        target = root / data['path']
        if os.path.lexists(target):
            # Recreated meanwhile: only the exact old bytes let the record go; anything else holds the overwrite.
            if target.is_symlink() or not target.is_file() or sha256(root, target) != previous_sha256:
                raise Unavailable('A removed copy was recreated with other bytes; reconcile before overwriting: ' + data['path'])
        else:
            target.parent.mkdir(parents=True, exist_ok=True)
            fd, tmp = tempfile.mkstemp(dir=target.parent, prefix='.restore-')
            try:
                with os.fdopen(fd, 'wb') as out, open(backup, 'rb') as src:
                    for block in iter(lambda: src.read(1024 * 1024), b''):
                        out.write(block)
                    out.flush()
                    os.fsync(out.fileno())
                if sha256(root, tmp) != previous_sha256:
                    raise Unavailable('Backup bytes differ from the removed copy: ' + data['path'])
                os.link(tmp, target)
            finally:
                os.unlink(tmp)
        restored.append(data['path'])
        record_path.unlink()
        proof = _proof_path(root, data['path'])
        if proof.exists():
            proof.unlink()
    return restored

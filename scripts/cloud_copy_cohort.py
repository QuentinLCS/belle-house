"""Stage an exact cloud-copy leaf cohort for completed_artifact_cleanup; read-only.

Walks named strict subdirectories of outputs/ (never following symlinks) and lists
only regular files whose exact bytes have a complete cloud_verified receipt
(completed_artifact_cleanup.receipt). Masters, proofs, intermediates and anything
not delivered byte-for-byte are never members. Reusable library inputs, theme-
library replay pins and every path named by an excluded active directory are left
out. A review or plan keeps a copy only when it belongs to a job other than the one
whose verified transfer holds those exact bytes (r2): a job's own delivered export
is its output, not an input. Cards whose celebrity library mirror is still owed
stay. Apply holds while any first-try publish is live (completed_artifact_cleanup.
live_publish), so root retires a fully delivered enrollment first. Writes a
proposal only; root pins, enrolls and applies it under the desktop lock.
"""
import argparse
import json
import os
import sqlite3
import stat
import sys
from contextlib import closing
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import completed_artifact_cleanup as cleanup  # noqa: E402

REVISION = cleanup.OWN_DELIVERY_COHORT
BUILDER = 'cloud-copy-cohort-builder-r2'
CLEANUP_LISTS = cleanup.COHORTS | cleanup.OBSOLETE | {cleanup.JOB_COHORT}


def active_references(root, directories):
    refs = set()
    for d in directories:
        for parent, _, files in os.walk(d, followlinks=False):
            for name in files:
                if name.endswith('.json'):
                    try:
                        payload = json.loads((Path(parent) / name).read_text())
                    except (ValueError, UnicodeError, OSError):
                        continue
                    # A staged deletion cohort lists what may go; it is not a use of those files.
                    if isinstance(payload, dict) and payload.get('revision') in CLEANUP_LISTS:
                        continue
                    cleanup.add_document_paths(root, Path(parent) / name, payload, refs)
    return refs


def candidate_rows(connection):
    rows = {}
    for row in connection.execute("SELECT * FROM desktop_transfers WHERE status='cloud_verified'"):
        rows.setdefault(row['sha256'], []).append(row)
    return rows


def build(root, roots, excluded=(), *, db=None, cleaning=(), active_plans=(), store=None):
    import reusable_inputs
    root = Path(root).resolve()
    outputs = root / 'outputs'
    cleanup.require(not outputs.is_symlink(), 'Symlinked outputs root')
    walk_roots = []
    for rel in roots:
        r = (root / rel)
        cleanup.require(r.parent == outputs and r.is_dir() and not r.is_symlink(), 'Root must be a direct outputs/<dir>: ' + rel)
        walk_roots.append(r)
    excluded_dirs = [(root / rel) for rel in excluded]
    for d in excluded_dirs:
        cleanup.require(d.is_relative_to(outputs), 'Excluded directory must be inside outputs: ' + str(d))
    live_publish = cleanup.live_publish(root)
    active = active_references(root, [d for d in excluded_dirs if d.is_dir()])
    declared = reusable_inputs.discover(root, store=store)
    library_ids = reusable_inputs.identities(root, declared)
    members, skipped = [], {'excluded_active_dir': 0, 'theme_library_pin': 0, 'review_original': 0, 'active_consumer': 0, 'active_reference': 0,
                            'reusable_input': 0, 'not_regular': 0, 'not_cloud_delivered': 0, 'cloud_proof_incomplete': 0,
                            'library_mirror_owed': 0, 'celebrity_mirror_pending': 0, 'drive_copy_unverified': 0}
    store_db = db or root / 'data/state/dashboard.sqlite3'
    with closing(sqlite3.connect(f'file:{store_db}?mode=ro', uri=True)) as c:
        c.row_factory = sqlite3.Row
        rows = candidate_rows(c)
        protected = cleanup.theme_library_pins(root, c)
        originals, original_ids = cleanup.review_originals(root)
        users = cleanup.consumer_jobs(root, cleaning, active_plans)
        owed = cleanup.open_library_obligations(c)
        for start in walk_roots:
            for parent, dirs, files in os.walk(start, followlinks=False):
                here = Path(parent)
                if any(here == d or here.is_relative_to(d) for d in excluded_dirs):
                    skipped['excluded_active_dir'] += len(files); dirs[:] = []; continue
                dirs[:] = [n for n in dirs if not (here / n).is_symlink()]
                for name in sorted(files):
                    p = here / name
                    st = p.lstat()
                    if not stat.S_ISREG(st.st_mode):
                        skipped['not_regular'] += 1; continue
                    key = os.path.normpath(str(p))
                    if key in protected or os.path.normpath(os.path.realpath(key)) in protected:
                        skipped['theme_library_pin'] += 1; continue
                    if key in originals or os.path.realpath(key) in originals or (st.st_dev, st.st_ino) in original_ids:
                        skipped['review_original'] += 1; continue
                    if key in active:
                        skipped['active_reference'] += 1; continue
                    if (st.st_dev, st.st_ino) in library_ids:
                        skipped['reusable_input'] += 1; continue
                    digest = cleanup.sha(p)
                    if cleanup.identity(p.lstat()) != cleanup.identity(st):
                        raise ValueError('File changed while hashing: ' + key)
                    matches = rows.get(digest, [])
                    if not matches:
                        skipped['not_cloud_delivered'] += 1; continue
                    member = {'path': key, 'device': st.st_dev, 'inode': st.st_ino, 'size': st.st_size,
                              'mtime_ns': st.st_mtime_ns, 'ctime_ns': st.st_ctime_ns, 'sha256': digest,
                              'allocated_bytes': st.st_blocks * 512}
                    basis = []
                    for row in matches:
                        try:
                            cleanup.receipt(c, {**member, 'receipt_basis': [{'transfer_id': row['id'], 'job': row['job'], 'slot': row['slot']}]})
                        except (ValueError, KeyError, TypeError, AttributeError):
                            continue
                        basis.append({'transfer_id': row['id'], 'job': row['job'], 'slot': row['slot']})
                    if not basis:
                        skipped['cloud_proof_incomplete'] += 1; continue
                    if cleanup.own_delivery_users(key, users, [b['job'] for b in basis]):
                        skipped['active_consumer'] += 1; continue
                    if digest in owed:
                        skipped['library_mirror_owed'] += 1; continue
                    if cleanup.celebrity_mirror_pending(c, basis, digest):
                        skipped['celebrity_mirror_pending'] += 1; continue
                    # The receipt alone never proves the remote bytes: a current Drive copy must hold them exactly now.
                    drive = cleanup.verified_drive_transfer(root, basis, digest, st.st_size, key)
                    if drive is None:
                        skipped['drive_copy_unverified'] += 1; continue
                    members.append({**member, 'receipt_basis': basis, 'drive_transfer_id': drive})
    by_root = {}
    for m in members:
        top = Path(m['path']).relative_to(outputs).parts[0]
        agg = by_root.setdefault('outputs/' + top, {'files': 0, 'logical_bytes': 0, 'allocated_bytes': 0})
        agg['files'] += 1; agg['logical_bytes'] += m['size']; agg['allocated_bytes'] += m['allocated_bytes']
    return {'revision': REVISION, 'builder': BUILDER, 'no_deletions': True,
            'live_publish_at_build': live_publish,
            'basis': 'exact local copies of cloud_verified bytes, kept only while another job or listed plan uses them; '
                     'AGENTS r114 and Delivered output cleanup',
            'registered_roots': sorted(str(root / r) for r in by_root),
            'excluded_directories': [str(d) for d in excluded_dirs], 'skipped': skipped, 'by_root': by_root,
            'logical_bytes': sum(m['size'] for m in members), 'allocated_bytes': sum(m['allocated_bytes'] for m in members),
            'active_plans': list(active_plans), 'quality_pass_claimed': False, 'count': len(members), 'members': members}


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--root', default=str(Path(__file__).resolve().parents[1]))
    ap.add_argument('--out', required=True)
    ap.add_argument('--exclude', action='append', default=[], help='outputs/<dir> kept active (its JSON references are kept too)')
    ap.add_argument('roots', nargs='+', help='direct outputs/<dir> folders to scan')
    a = ap.parse_args(argv)
    result = build(a.root, a.roots, a.exclude)
    out = Path(a.out)
    cleanup.require(not out.exists(), 'Refusing to overwrite a staged manifest')
    out.write_text(json.dumps(result, indent=1, sort_keys=True) + '\n')
    print(json.dumps({k: result[k] for k in ('count', 'logical_bytes', 'allocated_bytes', 'skipped', 'by_root')}, indent=1))


if __name__ == '__main__':
    main()

"""Put back local copies that an exact cloud-copy cleanup deleted; dry run unless --apply.

Reads one cleanup journal (data/state/cleanup-retained-receipts/*.jsonl). For each
file it unlinked on a cloud-verified basis, it copies the delivered file back from
the Google Drive desktop mount: the transfer's recorded destination, only while
that file still carries the recorded Drive ID and exactly the deleted sha256. A
slot replaced on Drive since then no longer holds those bytes and is reported,
never substituted. It never overwrites an existing file and never contacts any
other service. Read-only on project state.
"""
import argparse
import json
import os
import sqlite3
import sys
import tempfile
from contextlib import closing
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import desktop_delivery as desktop  # noqa: E402
import desktop_name_migration  # noqa: E402

RECEIPTS = 'data/state/cleanup-retained-receipts'


def plan(root, journal, only=()):
    root = Path(root).resolve()
    journal = Path(journal).resolve()
    if journal.parent != root / RECEIPTS or journal.is_symlink():
        raise ValueError('Journal must be in ' + RECEIPTS)
    wanted = {os.path.normpath(str(Path(p).resolve() if os.path.isabs(p) else root / p)) for p in only}
    entries = [json.loads(line) for line in journal.read_text().splitlines() if line]
    out = []
    latest = {}   # a resumed run journals the same path again: one restore per path, from its last intent
    for e in entries:
        if e.get('phase') == 'unlink_intent' and e.get('completion_basis') == 'cloud-verified-file':
            latest[os.path.normpath(e['path'])] = e
    with closing(sqlite3.connect(f'file:{root / "data/state/dashboard.sqlite3"}?mode=ro', uri=True)) as c:
        c.row_factory = sqlite3.Row
        for path, e in sorted(latest.items()):
            if wanted and path not in wanted:
                continue
            item = {'path': path, 'sha256': e['sha256']}
            if os.path.lexists(path):
                out.append({**item, 'status': 'present'}); continue
            reasons = []
            for proof in e.get('receipts') or []:
                row = c.execute('SELECT body FROM desktop_transfers WHERE id=?', (proof.get('transfer_id'),)).fetchone()
                if row is None:
                    reasons.append(proof.get('transfer_id', '?') + ': transfer missing'); continue
                try:
                    # A verified same-ID filename migration moved the delivered file to its new name.
                    source = desktop_name_migration.effective_receipt(c, proof['transfer_id'], json.loads(row['body'])).get('destination')
                except ValueError as exc:
                    reasons.append(proof['transfer_id'] + ': ' + str(exc)); continue
                try:
                    if not source or not os.path.isfile(source) or os.path.islink(source):
                        raise OSError('delivered file not found on the Drive mount')
                    if desktop.drive_id(source) != proof.get('remote_id'):
                        raise OSError('Drive ID differs from the deleted copy\'s receipt')
                    if desktop.sha(source) != e['sha256']:
                        raise OSError('Drive now holds other bytes for this slot')
                except OSError as exc:
                    reasons.append(proof.get('transfer_id', '?') + ': ' + str(exc)); continue
                out.append({**item, 'status': 'restorable', 'source': source, 'transfer_id': proof['transfer_id'],
                            'remote_id': proof['remote_id']})
                break
            else:
                out.append({**item, 'status': 'not_restorable', 'reasons': reasons})
    return out


def restore(item):
    """Copy, verify, then link into place: an existing file is never replaced."""
    target = Path(item['path'])
    if os.path.lexists(target):
        return {**item, 'status': 'present'}
    target.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=target.parent, prefix='.restore-')
    try:
        with os.fdopen(fd, 'wb') as out, open(item['source'], 'rb') as src:
            for block in iter(lambda: src.read(1024 * 1024), b''):
                out.write(block)
            out.flush()
            os.fsync(out.fileno())
        if desktop.sha(tmp) != item['sha256']:
            raise OSError('Copied bytes differ: ' + item['path'])
        try:
            os.link(tmp, target)   # fails if the path appeared meanwhile: never overwrite it
        except FileExistsError:
            return {**item, 'status': 'present'}
    finally:
        os.unlink(tmp)
    return {**item, 'status': 'restored'}


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--root', default=str(Path(__file__).resolve().parents[1]))
    ap.add_argument('--journal', required=True)
    ap.add_argument('--path', action='append', default=[], help='restore only this deleted path (repeatable)')
    ap.add_argument('--apply', action='store_true')
    a = ap.parse_args(argv)
    items = plan(a.root, a.journal, a.path)
    if a.apply:
        items = [restore(i) if i['status'] == 'restorable' else i for i in items]
    counts = {}
    for i in items:
        counts[i['status']] = counts.get(i['status'], 0) + 1
    print(json.dumps({'apply': a.apply, 'counts': counts, 'files': items}, indent=1))
    return 0 if not counts.get('not_restorable') else 1


if __name__ == '__main__':
    sys.exit(main())

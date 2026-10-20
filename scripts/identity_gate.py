"""Identity gate between a generated master and its exports (AGENTS r140).

Quentin: "we prefer having insurance that elements are correctly generated and those type of generation issues
are not going through". For every print-marked contract (print_orientation_revision), a master is exported only
with a passing gate record pinned to that exact verified master: the deterministic print-direction check
(scripts/print_direction.py) did not fail, and an independent visual identity check (a reviewer selected through the
organization workflow who did not create the image) passed it with the print following the product. A failed gate leaves the
master unexported; root may regenerate it under identity-gate-regeneration-r1 (scripts/first_try_generation.py).

  check <binding>                          print the deterministic check for a reviewer (read-only)
  record <binding> --visual V --out OUT    write the gate record (refuses to overwrite)
  mark-existing                            one-time: marker for every print-marked binding made before markers

Routes that cannot carry a gate record refuse print-marked masters. A route given only a path and hash cannot read
the marker from a contract, so image_request.bind leaves a marker named after the master's bytes
(data/state/print-marked-masters/<sha256>.json) before it writes the binding, and those routes refuse any marked bytes.
"""
import hashlib
import json
import re
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
REVISION = 'identity-gate-r1'
PRINT_REVISIONS = ('print-orientation-r1', 'print-orientation-r2')
MARKERS = 'data/state/print-marked-masters'
MARKER_REVISION = 'print-marked-master-r1'
VISUAL_KEYS = {'reviewer', 'model', 'reasoning_effort', 'reviewed_at', 'master_sha256', 'verdict', 'print_direction', 'findings'}
PRINT_VERDICTS = ('follows_product', 're_levelled', 'not_applicable', 'uncertain')


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def required(contract):
    """Every newly prepared print-marked contract; unmarked history exports as before."""
    return 'print_orientation_revision' in contract


def _visual(visual, master_sha256):
    if not isinstance(visual, dict) or set(visual) != VISUAL_KEYS:
        raise ValueError('Visual identity check needs exactly: ' + ', '.join(sorted(VISUAL_KEYS)))
    # Record actual review provenance; selection and eligibility belong to the organization workflow.
    if any(not isinstance(visual[key], str) or not visual[key].strip()
           for key in ('reviewer', 'model', 'reasoning_effort')):
        raise ValueError('The visual identity check needs reviewer, actual model and effort provenance')
    if visual['master_sha256'] != master_sha256:
        raise ValueError('Visual identity check names another master')
    if visual['verdict'] not in ('pass', 'fail') or visual['print_direction'] not in PRINT_VERDICTS:
        raise ValueError('verdict pass|fail and print_direction ' + '|'.join(PRINT_VERDICTS) + ' required')
    if not isinstance(visual['findings'], list) or not all(isinstance(f, str) and f.strip() for f in visual['findings']):
        raise ValueError('findings: a list of concrete observations')
    if visual['verdict'] == 'fail' and not visual['findings']:
        raise ValueError('A failed visual identity check names its defect')
    datetime.fromisoformat(str(visual['reviewed_at']).replace('Z', '+00:00'))
    return visual


def status(print_direction, visual):
    """Pass needs both: the deterministic check did not fail, and the visual check passed with the print following."""
    ok = (print_direction['status'] != 'fail' and visual['verdict'] == 'pass'
          and visual['print_direction'] in ('follows_product', 'not_applicable'))
    return 'pass' if ok else 'fail'


def build(binding_path, visual, root=ROOT, runner=None):
    from image_request import verify_chain
    import print_direction
    chain = verify_chain(Path(binding_path), root=root)
    master = Path(root) / chain['master_path']
    check = print_direction.measure(chain['contract'], master, **({'runner': runner} if runner else {}))
    visual = _visual(visual, chain['master_sha256'])
    return {'revision': REVISION, 'job': chain['job'], 'role': chain['role'], 'request_id': chain['request_id'],
            'request_sha256': chain['request_sha256'], 'binding': {'path': chain['binding_path'], 'sha256': chain['binding_sha256']},
            'master_sha256': chain['master_sha256'], 'contract_sha256': chain['contract_sha256'],
            'print_direction': check, 'visual_identity': visual, 'status': status(check, visual),
            'checked_at': datetime.now(timezone.utc).isoformat()}


def load(record_descriptor, root=ROOT):
    """A pinned gate record whose status is consistent with its own evidence."""
    if not isinstance(record_descriptor, dict) or not record_descriptor.get('path') or not record_descriptor.get('sha256'):
        raise ValueError('Identity gate record pin {path, sha256} required')
    path = (Path(root) / record_descriptor['path']).resolve()
    if not path.is_file() or sha(path) != record_descriptor['sha256']:
        raise ValueError('Identity gate record changed or missing')
    record = json.loads(path.read_text())
    if record.get('revision') != REVISION:
        raise ValueError('Unsupported identity gate record')
    visual = _visual(record.get('visual_identity'), record.get('master_sha256'))
    if record.get('print_direction', {}).get('master_sha256') != record['master_sha256'] or record.get('status') != status(record['print_direction'], visual):
        raise ValueError('Identity gate record is inconsistent with its own evidence')
    return record


def refuse_ungated_route(contract, route):
    """Routes that cannot carry a gate record (normal/required/prepared delivery, retained replacements, the generic
    export_media renderer) refuse print-marked masters; unmarked history is unchanged."""
    if required(contract):
        raise ValueError(f'AGENTS r140: a print-marked master is exported and delivered only through the first-try route '
                         f'with its passing identity gate, never through {route}')


def bound_request_marked(binding_path, root=ROOT):
    """Whether a binding's pinned request is print-marked, read without full chain verification so legacy card
    sources keep working. A binding without a request pin predates request bindings and cannot be marked; a request
    pin whose file is missing, unreadable or changed holds, since a marked request could no longer be told apart."""
    b = json.loads(Path(binding_path).read_text())
    pin = b.get('request') if isinstance(b, dict) else None
    if pin is None:
        return False
    if not isinstance(pin, dict) or not pin.get('path') or not pin.get('sha256'):
        raise ValueError(f'Malformed request pin in {binding_path}')
    from image_request import resolve
    request = resolve(pin['path'], root)
    try:
        body = request.read_bytes()
    except OSError:
        raise ValueError(f'AGENTS r140: pinned request {request} is unavailable, so its print marking cannot be established')
    if hashlib.sha256(body).hexdigest() != pin['sha256']:
        raise ValueError(f'Bound request changed: {request}')
    return 'print_orientation_revision' in json.loads(body)


def refuse_marked_binding(binding_path, route, root=ROOT):
    """Card builders that pin only an original binding file refuse a print-marked request."""
    if bound_request_marked(binding_path, root):
        refuse_ungated_route({'print_orientation_revision': True}, route)


def _marker(root, master_sha256):
    value = str(master_sha256 or '')
    return Path(root) / MARKERS / f'{value}.json' if re.fullmatch(r'[0-9a-f]{64}', value) else None


def mark_master(root, binding):
    """Leave the marker of a print-marked request's master; image_request.bind calls it before writing the binding,
    so no master is bound print-marked without one. Idempotent: a marker is never rewritten."""
    path = _marker(root, binding['master']['sha256'])
    if path is None:
        raise ValueError('A master sha256 is required to mark it')
    path.parent.mkdir(parents=True, exist_ok=True)
    record = {'revision': MARKER_REVISION, 'master_sha256': binding['master']['sha256'],
              'request_id': binding['request_id'], 'request': binding['request']}
    try:
        with path.open('x') as f:
            f.write(json.dumps(record, ensure_ascii=False, indent=2) + '\n')
    except FileExistsError:
        pass
    return path


def master_marked(master_sha256, root=ROOT):
    """Whether these exact bytes were bound to a print-marked request."""
    path = _marker(root, master_sha256)
    return path is not None and path.is_file()


def refuse_marked_master(master_sha256, route, root=ROOT):
    """Routes given a master by path and hash, with or without an optional binding, refuse print-marked bytes."""
    if master_marked(master_sha256, root):
        refuse_ungated_route({'print_orientation_revision': True}, route)


def mark_existing(root=ROOT):
    """One-time backfill for bindings made before markers existed. A binding whose pinned request is unavailable or
    changed is reported, never guessed: print marking began on 18 October and such bindings predate it."""
    root = Path(root)
    marked, unknown = [], []
    for top in ('outputs', 'data', 'assets'):
        for path in sorted((root / top).rglob('binding.json')):
            try:
                binding = json.loads(path.read_text())
                if not isinstance(binding, dict) or not isinstance(binding.get('master'), dict):
                    continue
                if bound_request_marked(path, root):
                    marked.append(str(mark_master(root, binding).relative_to(root)))
            except (OSError, ValueError, KeyError, TypeError) as error:
                unknown.append({'binding': str(path.relative_to(root)), 'reason': str(error)})
    return {'marked': marked, 'unknown': unknown}


def require_for_export(root, contract, chain, descriptor):
    """Exports of a print-marked master need its passing gate; unmarked history is unchanged."""
    if not required(contract):
        return None
    if descriptor is None:
        raise ValueError('AGENTS r140: a print-marked master needs a passing identity gate record before export')
    record = load(descriptor, root)
    if (record['master_sha256'], record['request_id'], record['job'], record['role']) != (
            chain['master_sha256'], chain['request_id'], chain['job'], chain['role']):
        raise ValueError('Identity gate record belongs to another master or request')
    if record['status'] != 'pass':
        raise ValueError('AGENTS r140: this master failed its identity gate and is never exported; regenerate it instead')
    return record


def main():
    import argparse
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest='cmd', required=True)
    c = sub.add_parser('check')
    c.add_argument('binding')
    r = sub.add_parser('record')
    r.add_argument('binding')
    r.add_argument('--visual', required=True)
    r.add_argument('--out', required=True)
    sub.add_parser('mark-existing')
    a = ap.parse_args()
    if a.cmd == 'mark-existing':
        print(json.dumps(mark_existing(ROOT), ensure_ascii=False, indent=2))
        return
    if a.cmd == 'check':
        from image_request import verify_chain
        import print_direction
        chain = verify_chain(Path(a.binding), root=ROOT)
        print(json.dumps(print_direction.measure(chain['contract'], ROOT / chain['master_path']), ensure_ascii=False, indent=2))
        return
    record = build(a.binding, json.loads(Path(a.visual).read_text()))
    out = Path(a.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    with out.open('x') as f:
        f.write(json.dumps(record, ensure_ascii=False, indent=2) + '\n')
    print(json.dumps({'record': str(out), 'sha256': sha(out), 'status': record['status']}, indent=2))


if __name__ == '__main__':
    main()

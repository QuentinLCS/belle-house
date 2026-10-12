#!/usr/bin/env python3
"""Draft the legacy image-QA compatibility registry for the root to review.

Read-only over data/state/reviews: lists product-photo deliverables whose CURRENT bytes
carry a passed QA record bound to those bytes and a declared master. Writes only the
proposal path you give (default under outputs/). It never writes shared state; the root
reviews the draft, removes anything it does not accept, copies it to
data/state/image-qa-legacy.json and pins its sha256 in config image_qa_policy.

A registry entry means "these exact bytes carry a passed exact-file QA record from before
image-observed-qa-r1", never "passed the observed standard" and never "was delivered": the
generator reads QA records, not delivery receipts. Masters named by --exclude-master or
not passed in --exclude-report (diagnostic audit JSON) are left out, together with every
file derived from them, so known defects are not certified. The root may deliberately
re-include an audit-flagged master with --include-master SHA256=REASON (e.g. an
inconclusive concern it decided to accept); the entry then records that decision.

Entries also authorize their master for new deterministic derivatives of the same job and
source photograph (image_qa.legacy_master_sources). Notes entries record photo_variant so
their source photograph is unambiguous.
"""
import argparse
import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PHOTO_ROLES = {'hero', 'detail', 'extra', 'notes', 'story'}


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def failed_masters(report):
    """Masters a diagnostic audit did not pass, including inconclusive concerns
    (e.g. outputs/week-*/lv-versace-report.json). The root may re-include one deliberately."""
    out = {}
    def walk(node):
        if isinstance(node, dict):
            master = node.get('master') if isinstance(node.get('master'), dict) else None
            status = node.get('diagnostic_status')
            if master and status and status not in {'passed', 'pass'} and master.get('sha256'):
                out[master['sha256']] = f"{status}: " + node.get('observation', 'diagnostic audit')[:300]
            for v in node.values():
                walk(v)
        elif isinstance(node, list):
            for v in node:
                walk(v)
    walk(json.loads(Path(report).read_text()))
    return out


def propose(root=ROOT, since=None, exclude=None, include=None):
    from fresh_row_visuals import conflicts
    config_path = root / 'config/workflow.json'
    config = json.loads(config_path.read_text()) if config_path.is_file() else {}
    registry_path = root / config.get('image_qa_policy', {}).get('legacy_registry', 'data/state/image-qa-legacy.json')
    existing = json.loads(registry_path.read_text()).get('entries', []) if registry_path.is_file() else []
    grandfathered = {(e.get('job'), e.get('asset_id'), e.get('sha256'), e.get('master_sha256')) for e in existing}
    include = dict(include or {})
    exclude = {m: r for m, r in (exclude or {}).items() if m not in include}
    entries, skipped = [], []
    for review in sorted((root / 'data/state/reviews').glob('*.json')):
        job = review.stem
        if since and job[:10] < since:
            continue
        for a in json.loads(review.read_text()).get('assets', []):
            if a.get('role') not in PHOTO_ROLES:
                continue
            path = (root / a.get('path', '')).resolve()
            qa = a.get('qa') or {}
            reason = None
            if not path.is_file():
                reason = 'file missing'
            elif qa.get('status') != 'passed' or qa.get('known_defects'):
                reason = f"qa {qa.get('status') or 'missing'}"
            elif qa.get('sha256') != sha(path):
                reason = 'qa not bound to current bytes'
            elif not a.get('master_sha256'):
                reason = 'no declared master'
            elif a['master_sha256'] in exclude:
                reason = 'excluded master: ' + exclude[a['master_sha256']]
            elif (job, a.get('id'), qa.get('sha256'), a['master_sha256']) not in grandfathered:
                previous = conflicts(root, job, a['master_sha256'])
                if previous:
                    reason = 'new cross-row legacy registration forbidden: ' + ', '.join(previous)
            if reason:
                skipped.append({'job': job, 'asset_id': a.get('id'), 'role': a.get('role'), 'reason': reason})
                continue
            entry = {'job': job, 'asset_id': a['id'], 'role': a['role'], 'sha256': qa['sha256'],
                     'master_sha256': a['master_sha256'], 'qa_checked_at': qa.get('checked_at'),
                     'qa_report_sha256': qa.get('report_sha256'),
                     'basis': 'Historically passed exact-file QA (pre image-observed-qa-r1) bound to these bytes; '
                              'legacy compatibility, not the observed image-QA standard and not evidence of delivery'}
            if a['role'] == 'notes':
                entry['photo_variant'] = a.get('photo_variant')
            if a['master_sha256'] in include:
                entry['root_reincluded'] = include[a['master_sha256']]
            entries.append(entry)
    return {'schema': 'image-qa-legacy-r1', 'status': 'proposal_for_root_review',
            'generated_at': datetime.now(timezone.utc).isoformat(), 'generator': 'scripts/image_qa_legacy.py',
            'meaning': 'Exact asset id + role + job + file sha256 + master sha256. Changed bytes, a new master or a '
                       'different role fall outside the registry and need observed image QA.',
            'excluded_masters': exclude, 'root_reincluded_masters': include, 'entries': entries, 'skipped': skipped}


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument('--out', default=str(ROOT / 'outputs/workflow-quality-fix/image-qa-legacy-proposal.json'))
    p.add_argument('--since', help='first posting date (YYYY-MM-DD) to include')
    p.add_argument('--exclude-master', action='append', default=[])
    p.add_argument('--exclude-report', action='append', default=[], help='diagnostic audit JSON with failed masters')
    p.add_argument('--include-master', action='append', default=[], metavar='SHA256=REASON',
                   help='root decision: re-include an audit-flagged master, with the reason')
    a = p.parse_args()
    out = Path(a.out).resolve()
    if out.is_relative_to((ROOT / 'data').resolve()) or out.is_relative_to((ROOT / 'config').resolve()):
        raise SystemExit('Write the proposal outside shared state; the root installs it after review')
    exclude = {m: 'named by --exclude-master' for m in a.exclude_master}
    for report in a.exclude_report:
        exclude.update(failed_masters(report))
    include = {}
    for item in a.include_master:
        master, _, reason = item.partition('=')
        if len(master) != 64 or len(reason.strip()) < 20:
            raise SystemExit('--include-master needs SHA256=REASON with a specific reason')
        include[master] = reason.strip()
    data = propose(since=a.since, exclude=exclude, include=include)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(data, ensure_ascii=False, indent=1) + '\n')
    print(f'{len(data["entries"])} entries, {len(data["skipped"])} skipped -> {out}')


if __name__ == '__main__':
    main()

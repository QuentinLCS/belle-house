#!/usr/bin/env python3
"""Read an XLSM snapshot, without macros or network writes; build a local review queue."""
import argparse
import hashlib
import json
from datetime import date, datetime, timedelta
from pathlib import Path
import openpyxl
from zoneinfo import ZoneInfo
from planning import target_week, selected_week
from folder_names import folder_names

ROOT = Path(__file__).resolve().parents[1]
HEADERS = ['Date', 'Day', 'Post Slot', 'Product / Topic', 'Content Type',
           'Marketer Action', 'Graphic Designer Task', 'Boost?', 'Post Time',
           'Primary Goal', 'Status', 'Notes', 'VND Price(s)', '5% Promo Price(s)']


def fingerprint(value):
    return hashlib.sha256(json.dumps(value, ensure_ascii=False, sort_keys=True).encode()).hexdigest()


def normalize(value):
    if isinstance(value, (datetime, date)):
        return value.isoformat()
    return value


def read_schedule(path, config):
    before = hashlib.sha256(path.read_bytes()).hexdigest()
    workbook = openpyxl.load_workbook(path, read_only=True, data_only=True, keep_links=False)
    try:
        sheet = workbook[config['source_tab']]
        rows = sheet.iter_rows(values_only=True)
        for _ in range(3):
            next(rows)
        headers = list(next(rows))[:len(HEADERS)]
        if headers != HEADERS:
            raise ValueError('Source columns changed. Inspect the header before importing.')
        jobs, seen = [], set()
        for row_number, row in enumerate(rows, 5):
            if not row or row[0] is None:
                continue
            values = list(row[:len(HEADERS)])
            values += [None] * (len(HEADERS) - len(values))
            raw = dict(zip(HEADERS, map(normalize, values)))
            if not isinstance(row[0], (date, datetime)):
                raise ValueError(f'Row {row_number}: expected an Excel date')
            day = row[0].date() if isinstance(row[0], datetime) else row[0]
            slot = str(raw['Post Slot']).strip().lower()
            if slot not in ('morning', 'midday', 'evening'):
                raise ValueError(f'Row {row_number}: unexpected slot {slot}')
            key = f'{day.isoformat()}-{slot}'
            if key in seen:
                raise ValueError(f'Duplicate posting slot: {key}')
            seen.add(key)
            monday = day - timedelta(days=day.weekday())
            sunday = monday + timedelta(days=6)
            product = str(raw['Product / Topic'] or '').strip()
            issues = []
            if raw['Day'] != day.strftime('%A'):
                issues.append('weekday_mismatch')
            if not raw['Post Time']:
                issues.append('post_time_missing')
            if not config['product_mappings'].get(product):
                issues.append('product_identity_and_packshot_unverified')
            route = config['folder_routes'].get(day.isoformat())
            if not route:
                issues.append('drive_destination_unverified')
            if not config['formats_approved']:
                issues.append('export_formats_unapproved')
            if '5%' in str(raw.get('Notes')) or raw.get('5% Promo Price(s)'):
                issues.append('promotion_status_unknown_omit_discount')
            jobs.append({
                'id': key, 'source_row': row_number, 'date': day.isoformat(), 'slot': slot,
                'product': product, 'brief_revision': fingerprint(raw),
                'source': raw, 'issues': issues,
                'drive_route': route,
                'routing_hint': {'week_start': monday.isoformat(), 'week_end': sunday.isoformat(),
                                 'approved_names': folder_names(day),
                                 'status': 'hint_only_not_authorized_destination'},
                'production_status': 'brief_pending',
            })
    finally:
        workbook.close()
    after = hashlib.sha256(path.read_bytes()).hexdigest()
    if before != after:
        raise RuntimeError('Source changed during inspection; discard this snapshot')
    return {'source_sha256': before, 'source_tab': config['source_tab'],
            'source_file_id': config['source_file_id'], 'jobs': jobs}


def compare(old, new):
    previous = {j['id']: j['brief_revision'] for j in old.get('jobs', [])}
    current = {j['id']: j['brief_revision'] for j in new['jobs']}
    return {'added': sorted(current.keys() - previous.keys()),
            'changed': sorted(k for k in current.keys() & previous.keys() if current[k] != previous[k]),
            'removed': sorted(previous.keys() - current.keys())}


def report(queue, start, days):
    end = start + timedelta(days=days)
    chosen = [j for j in queue['jobs'] if start.isoformat() <= j['date'] < end.isoformat()]
    lines = ['# Belle House review queue', '',
             f'Read-only snapshot. {len(queue["jobs"])} schedule entries; {len(chosen)} in this window.',
             'No images generated, no approval implied, and no Drive upload performed.', '',
             '| Date | Slot / time | Product | Designer task | Source row |',
             '| --- | --- | --- | --- | --- |']
    def cell(v):
        return str(v or '').replace('|', '\\|').replace('\n', '<br>')
    for j in chosen:
        s = j['source']
        lines.append('| ' + ' | '.join(map(cell, [j['date'], f'{j["slot"]} / {s["Post Time"]}',
                     j['product'], s['Graphic Designer Task'], j['source_row']])) + ' |')
    lines += ['', '## Review requirements', '',
              '- Confirm product variant and bottle asset before generation.',
              '- Review visual direction once; review finished set before uploading.',
              '- Verify the actual folder IDs and parentage before first delivery.',
              '- Omit promotional wording unless its current validity is confirmed.',
              '- Source revisions invalidate prior brief approvals; deleted rows must leave the production queue.', '']
    return '\n'.join(lines)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('snapshot', type=Path)
    parser.add_argument('--as-of', type=date.fromisoformat,
                        default=datetime.now(ZoneInfo('Asia/Ho_Chi_Minh')).date())
    parser.add_argument('--start', type=date.fromisoformat,
                        help='Inspection-only override; cannot authorize production')
    parser.add_argument('--days', type=int, default=7)
    parser.add_argument('--normal-week', action='store_true', help='Plan the normal buffered week alongside an active exception')
    parser.add_argument('--output', type=Path, default=ROOT / 'data/queue.json')
    parser.add_argument('--report', type=Path, default=ROOT / 'data/review-queue.md')
    args = parser.parse_args()
    if args.days < 1:
        parser.error('--days must be positive')
    paths = [args.snapshot.resolve(), args.output.resolve(), args.report.resolve()]
    if len(set(paths)) != 3:
        parser.error('Source and output paths must all differ')
    config = json.loads((ROOT / 'config/workflow.json').read_text())
    # Live route IDs are client state, not committed configuration.
    route_file = ROOT / 'data/state/folder-routes.json'
    if route_file.exists():
        config['folder_routes'] = json.loads(route_file.read_text()).get('routes', {})
    queue = read_schedule(args.snapshot, config)
    selected, exception_id = selected_week(args.as_of, config.get('planning', {}).get('exceptions', []))
    if args.normal_week:
        selected, exception_id = target_week(args.as_of), None
    queue['planning'] = {'as_of': args.as_of.isoformat(),
                         'selected_week_start': selected.isoformat(),
                         'exception_id': exception_id,
                         'target_week_start': target_week(args.as_of).isoformat(),
                         'inspection_only': args.start is not None}
    previous = json.loads(args.output.read_text()) if args.output.exists() else {}
    delta = compare(previous, queue)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.report.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(queue, indent=2, ensure_ascii=False) + '\n')
    args.report.write_text(report(queue, args.start or selected, args.days))
    print(json.dumps({'entries': len(queue['jobs']), 'planning': queue['planning'], 'delta': delta,
                      'source_unchanged': True, 'queue': str(args.output)}, indent=2))

if __name__ == '__main__':
    main()

"""Read-only annual campaign calendar; dates are local posting dates in Vietnam.

This module does not select colors, rewrite existing plans, or authorize production.
"""
from datetime import date, timedelta

REVISION = 'annual-campaigns-r1'
TET_DATES = {2026: '2026-02-17', 2027: '2027-02-06'}
TET_SOURCES = {
    2026: 'https://baochinhphu.vn/ron-rang-don-xuan-binh-ngo-2026-khap-chau-a-102260217080045416.htm',
    2027: 'https://www.timeanddate.com/holidays/vietnam/2027',
}


def annual_windows(year):
    """Six selected events, including explicit unresolved lunar-year evidence."""
    records = []

    def add(event, start, end, source):
        records.append({'id': event, 'status': 'resolved', 'start': start.isoformat(),
                        'end': end.isoformat(), 'inclusive_days': (end-start).days+1,
                        'date_source': source})

    if year in TET_DATES:
        end = date.fromisoformat(TET_DATES[year])
        add('tet', end-timedelta(days=13), end, TET_SOURCES[year])
    else:
        records.append({'id': 'tet', 'status': 'unresolved', 'year': year,
                        'reason': 'Vietnamese Tet day 1 requires verified annual evidence; no inferred date.'})
    end = date(year, 3, 8)
    add('international-womens-day', end-timedelta(days=13), end,
        'https://www.un.org/en/observances/womens-day/background')
    for event, start, end, source in (
        ('vietnam-national-day', (8, 20), (9, 2), 'https://vietnam.travel/vi/things-to-do/festival-event/80th-anniversary-national-day-vietnam'),
        ('vietnamese-womens-day', (10, 7), (10, 20), 'https://vwu.vn/tin-chi-tiet/-/chi-tiet/vietnamese-women-brighten-landscape-of-vietnam-13252-602.html'),
        ('halloween', (10, 21), (10, 31), 'https://www.timeanddate.com/holidays/vietnam/2027'),
        ('christmas', (12, 12), (12, 25), 'https://www.timeanddate.com/holidays/vietnam/2027'),
    ):
        add(event, date(year, *start), date(year, *end), source)
    return records


def campaign_for_date(posting_date):
    """Resolve at most one event; unknown Tet years remain visible separately."""
    if type(posting_date) is not date:
        raise TypeError('Use a Vietnam local posting date, not a timestamp')
    windows = annual_windows(posting_date.year)
    active = [row for row in windows if row['status'] == 'resolved'
              and row['start'] <= posting_date.isoformat() <= row['end']]
    if len(active) > 1:
        raise ValueError('Overlapping annual campaigns require explicit resolution')
    return {'revision': REVISION, 'timezone': 'Asia/Ho_Chi_Minh',
            'posting_date': posting_date.isoformat(), 'active_event': active[0] if active else None,
            'unresolved_events': [row for row in windows if row['status'] == 'unresolved']}


if __name__ == '__main__':
    import argparse
    import json
    from planning import new_plan_campaign
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('posting_date', type=date.fromisoformat)
    parser.add_argument('--as-of', required=True, type=date.fromisoformat)
    parser.add_argument('--product-type', required=True, choices=['perfume', 'handbag'])
    parser.add_argument('--already-planned', action='store_true')
    args = parser.parse_args()
    print(json.dumps(new_plan_campaign(args.posting_date, as_of=args.as_of,
                     product_type=args.product_type, already_planned=args.already_planned),
                     ensure_ascii=False, indent=2))

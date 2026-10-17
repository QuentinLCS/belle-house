"""Fresh date-cohort source validation; no queue or historical state mutation."""
import hashlib
from pathlib import Path
from read_schedule import read_schedule


def snapshot(source, cfg, jobs):
    before = hashlib.sha256(Path(source).read_bytes()).hexdigest()
    expected, dates, held = {}, {}, {}
    for day in sorted({j['date'] for j in jobs}):
        try:
            live = read_schedule(source, cfg, posting_dates={day}, excluded_graphic_tasks={'Simon'},required_graphic_task='Quentin',
                                 excluded_production_modes={'real_original_footage'})
            dates[day] = live
            expected.update({j['id']: j for j in live['jobs']})
        except (ValueError, KeyError, TypeError) as exc:
            held[day] = str(exc)
    if hashlib.sha256(Path(source).read_bytes()).hexdigest() != before:
        raise ValueError('Source workbook changed during date-cohort validation')
    return {'expected': expected, 'dates': dates, 'held_dates': held, 'source_sha256': before,
            'full_workbook_import_validated': False}


def owner_matches(job, live):
    # A canonical date/slot ID can belong to a different source row. Never
    # transfer prior acceptance or QA across this collision.
    return bool(live and job.get('source_row') == live.get('source_row')
                and all(job.get(k) == live.get(k) for k in ('id', 'date', 'slot', 'product')))

"""Calendar policy only; no network operations or spending."""
from datetime import date, timedelta


def target_week(as_of: date) -> date:
    """First Monday at least seven calendar days after the local planning date."""
    earliest = as_of + timedelta(days=7)
    return earliest + timedelta(days=(-earliest.weekday()) % 7)


def batch_key(file_id: str, monday: date) -> str:
    if monday.weekday() != 0:
        raise ValueError('Production week must start on Monday')
    return f'{file_id}:{monday.isoformat()}'


def selected_week(as_of: date, exceptions=()):
    """Explicit, date-bounded user exceptions affect intake timing only."""
    active = []
    for exception in exceptions:
        if exception.get('status') != 'approved' or exception.get('scope') != 'planning_buffer_only':
            continue
        start = date.fromisoformat(exception['week_start'])
        if start.weekday() != 0 or not exception.get('authorization'):
            raise ValueError('Exception requires Monday and explicit user authorization')
        approved = date.fromisoformat(exception['approved_on'])
        expires = date.fromisoformat(exception['expires_on'])
        if expires != start + timedelta(days=6):
            raise ValueError('Exception must expire at the end of its named week')
        if approved <= as_of <= expires:
            active.append((start, exception['id']))
    if len(active) > 1:
        raise ValueError('Multiple active exceptions: choose an explicit batch')
    return active[0] if active else (target_week(as_of), None)

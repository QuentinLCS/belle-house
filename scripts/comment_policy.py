"""Weekly clarification drafts and send guards. No network calls."""
import hashlib
import re
from datetime import date


def normalize(text):
    return re.sub(r'\s+', ' ', text.strip()).casefold()


def clarification_key(file_id, product, missing_field):
    """Cross-week product identity, also used to suppress existing questions."""
    value = '\0'.join((file_id, normalize(product), normalize(missing_field)))
    return hashlib.sha256(value.encode()).hexdigest()


def weekly_key(file_id, week_start):
    monday = date.fromisoformat(week_start)
    if monday.weekday() != 0:
        raise ValueError('Expected a Monday')
    return f'{file_id}:{week_start}'


def group_gaps(file_id, gaps, already_answered_or_asked=()):
    """Retain exact source names/cells; omit known answers and open questions."""
    grouped = {}
    for gap in gaps:
        key = clarification_key(file_id, gap['product'], gap['missing_field'])
        if key in already_answered_or_asked:
            continue
        item = grouped.setdefault(key, {'key': key, 'product': gap['product'].strip(),
                                       'missing_field': gap['missing_field'], 'cells': []})
        if gap['cell'] not in item['cells']:
            item['cells'].append(gap['cell'])
    return list(grouped.values())


def batch_text(items, opening='Could you share the exact names or bottle photos for these?'):
    """Opening composed once in the planning pass; persist returned text before send.

    No per-item templates, random retry variation or extra generation model.
    """
    if not items:
        return None
    opening = opening.strip()
    if not opening or len(opening) > 180 or '\n' in opening:
        raise ValueError('Use one short opening line')
    lines = [opening, 'Posting Schedule:']
    for item in items:
        lines.append(f"• {item['product']} ({', '.join(item['cells'])})")
    return '\n'.join(lines)


def can_send(connected_email, expected_email, known_keys, key, write_verified,
             comments_read_verified=False, cell_anchor_verified=False, enabled=False):
    return bool(enabled and write_verified and comments_read_verified and cell_anchor_verified
                and normalize(connected_email) == normalize(expected_email)
                and key not in known_keys)

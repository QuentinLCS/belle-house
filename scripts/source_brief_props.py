"""Opt-in exact Google Sheet brief props for new primary-object stills (source-brief-props-r1).

`props` is a short phrase copied from a verbatim `quote` of the bound sheet brief, never a
classifier output or free creative text. Absent field keeps prompts, bodies and ids byte-identical."""
import re
from primary_object_framing import require

REVISION = 'source-brief-props-r1'
FIELDS = {'revision', 'source_row', 'brief_revision', 'quote', 'props'}
PROPS = re.compile(r"[A-Za-z0-9][A-Za-z0-9 ,/&'-]*")
WORDS = re.compile(r'[a-z0-9]+')
SHA256 = re.compile(r'[a-f0-9]{64}')
MAX_WORDS, MAX_CHARS, QUOTE_CHARS = 10, 80, 300


def _plain(value):
    return (isinstance(value, str) and bool(value) and value == ' '.join(value.split())
            and not any(ord(c) < 32 or ord(c) == 127 for c in value))


def validate(d):
    """Contract-only shape check; returns the props phrase, or None when not opted in."""
    if 'source_brief_props' not in d:
        return None
    v = d['source_brief_props']
    require(isinstance(v, dict) and set(v) == FIELDS and v['revision'] == REVISION,
            'source_brief_props needs exactly revision ' + REVISION + ', source_row, brief_revision, quote, props')
    require('creative_adaptation_revision' in d, 'source_brief_props applies only to new creative-adaptation primary-object stills')
    require(type(v['source_row']) is int and v['source_row'] > 0
            and isinstance(v['brief_revision'], str) and bool(SHA256.fullmatch(v['brief_revision'])),
            'source_brief_props pins the exact source_row and brief_revision')
    binding = d.get('source_binding') or d.get('source_schedule_binding')
    if binding is not None:
        require(isinstance(binding, dict) and binding.get('source_row') == v['source_row']
                and binding.get('brief_revision') == v['brief_revision'],
                'source_brief_props differs from the contract source binding')
    quote, props = v['quote'], v['props']
    require(_plain(quote) and len(quote) <= QUOTE_CHARS, 'source_brief_props.quote is one plain verbatim brief excerpt')
    require(_plain(props) and bool(PROPS.fullmatch(props)) and len(props) <= MAX_CHARS
            and len(props.split()) <= MAX_WORDS,
            f'source_brief_props.props is a plain phrase of at most {MAX_WORDS} words/{MAX_CHARS} characters; never truncated')
    require(set(WORDS.findall(props.casefold())) <= set(WORDS.findall(quote.casefold())),
            'source_brief_props.props uses only words of its brief quote; never invent props')
    return props


def clause(d):
    """Prompt lines to append; empty when absent so historical bytes stay unchanged."""
    props = validate(d)
    return [] if props is None else ['- Brief props: ' + props + '; modest, recognizable decor.']


def require_current(d, root):
    """New preparation and unbound preflight only: the pin matches the current expanded queue
    row that production_scope reads. No workbook rescan, queue write or new QA gate."""
    if validate(d) is None:
        return
    from production_scope import load_effective, classify
    from read_schedule import fingerprint
    v = d['source_brief_props']
    scope, _ = load_effective(root)
    require(scope is not None, 'source_brief_props needs current queue evidence')
    bucket, job = classify(scope, d.get('job'))
    source = job.get('source') if bucket == 'ordinary' else None
    require(isinstance(source, dict) and job.get('source_row') == v['source_row']
            and job.get('brief_revision') == v['brief_revision']
            and fingerprint(source) == job.get('parent_source_revision', job.get('brief_revision')),
            'source_brief_props pin differs from the current source row/brief_revision')
    require(any(isinstance(x, str) and v['quote'] in x for x in source.values()),
            'source_brief_props.quote is not verbatim in the current sheet brief')

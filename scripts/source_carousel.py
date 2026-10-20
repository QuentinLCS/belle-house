"""Source-bound product carousel (source-product-carousel-r1): a root-bound multi-slide 4:5 carousel.

A separate successor route beside the r126 Bvlgari editorial; source_editorial r1 is never broadened.
One exact source row becomes N numbered 1080x1350 slides (a cover, persona or section members). Every
text line is an exact sheet quote. Product slides show authentic perfumes from their pinned original
references (never a generated master or a catalog cutout); a cover depicts no product. The caption
stays metadata only. Each member is one first-try generation: authentic originals first, the creative
original next and the deterministic 4:5 guide last, at most five inputs and 150 prompt words.

An item whose identity is not yet pinned (null) stays declared; only the members that depict it are
held, honestly. Validation and preparation never write shared state: root registers each attempt,
binds the leaf route and enrolls available members. No network, Drive or model call happens here.
"""
import hashlib
import io
import json
import os
import re
import stat
from pathlib import Path

from source_editorial import BELLE_HOUSE, SANS, SERIF, _font, _font_pin, _pin_shape, canonical, digest, sha_file

REVISION = 'source-product-carousel-r1'
KIND = 'source_product_carousel'
MARKER = 'source_carousel'
ROUTE_LEVEL = 'source_carousel'
BUCKET = 'carousel_drafts'
ROLE_PREFIX = 'carousel-'
SCENE_PREFIX = 'carousel-scene-'
PROFILE = 'carousel-4x5'
# AGENTS r147 proposal: Quentin's square correction. A receipt rendered with the square panel theme
# (carousel_panel_theme r3) is exported 1080x1080 and its member says export_profile carousel-1x1. The slot key
# carousel-NN:carousel-4x5 stays the member's stable historical identity (an opaque suffix, never the actual format),
# so the same Drive file is replaced in place. Every other receipt keeps carousel-4x5.
SQUARE_PROFILE = 'carousel-1x1'
SQUARE_EXPORT_SIZE = (1080, 1080)
SIZE = (1080, 1350)
GUIDE_SIZE = (1024, 1280)
CHAIN_REVISION = 'source-carousel-chain-r1'
RENDER_REVISION = 'source-carousel-render-r1'
GUIDE_REVISION = 'source-carousel-4x5-guide-r1'
SHEET_REVISION = 'source-carousel-lossless-sheet-r2'  # r2: exact per-item ICC profile kept; mixed profiles refused
COVERAGE_REVISION = 'source-carousel-coverage-r1'
FIRST_TRY = 'first-try-workflow-r1'
PROMPT_LIMIT = 150
MAX_INPUTS = 5
MAX_DIRECT = MAX_INPUTS - 2  # the creative original and the guide stay separate direct inputs
SECTION_ITEMS = 3
MEMBER_LIMITS = (2, 10)
MAX_DECOR = 6
KEYS = frozenset({'kind', 'revision', 'status', 'source_row', 'brief_revision', 'source_file_id', 'source_tab',
                  'source_sha256', 'assignment', 'instruction_receipt', 'supersedes_hold_reason', 'format_decision',
                  'sections', 'items', 'members', 'caption_claims', 'slug', 'scene_theme'})
# Optional source-bound scene theme (e.g. the row-127 sheet's "Halloween"); null adds no theme word to any prompt.
MAX_THEME_WORDS = 3
# Optional binding key: a marked binding compiles product scenes with compact boilerplate (full decor quotes, labels
# and chosen light kept; the section headline, overlaid later by the renderer, is not repeated in the scene prompt).
# An unmarked binding keeps its legacy prompt, request body and id byte-identical. Any other value fails.
PROMPT_PROFILE_KEY = 'prompt_profile'
COMPACT_PROFILE = 'source-carousel-compact-r1'
# AGENTS r145: compact r1 asked for the exact label and then forbade all "text, letters, numbers, logos", and three of
# the eight 26 October section masters came back with blank or partial labels. compact-r2 states the bottle's own
# print as identity and forbids only added text; r1 prompts, request bodies and ids stay byte-identical.
COMPACT_LABEL_PROFILE = 'source-carousel-compact-r2'
PROMPT_PROFILES = (COMPACT_PROFILE, COMPACT_LABEL_PROFILE)
# AGENTS r145 repair route: one more attempt of one already-attempted compact persona/section member, prepared with the
# compact-r2 wording without changing its binding (the members' other chains stay valid). The body carries this marker,
# first_try_generation's authority-excluded request identity and, once root writes it, the exact
# explicit-additional-generation-r1 authority naming that id. Nothing here registers, dispatches or retries.
LABEL_REPAIR_KEY = 'label_repair_revision'
LABEL_REPAIR = 'source-carousel-label-repair-r1'
AUTHORITY_KEY = 'additional_generation_authorization'
# AGENTS r147 (proposal): Quentin rejected the repaired lemon-citrus master, three panels split by white separators, and
# asked for one continuous scene with the three exact bottles together, square for the square slides. A label repair
# may add this scene revision: one shared surface, backdrop, perspective and light, square 1:1, bands kept calm for the
# heading, the three cards and the bottom-centre mark. There is no guide input, since the 4:5 section guide's three-way
# dividers plausibly invited panels. The sheet decor quotes stay in the binding as metadata; the prompt names only
# `scene_props`, each an exact fragment of one of this member's decor quotes, so no quoted background or light
# becomes one of three backdrops. Label wording, authority, registry and one-attempt rules are the label repair's.
SCENE_REPAIR_KEY = 'scene_repair_revision'
SCENE_PROPS_KEY = 'scene_props'
CONTINUOUS_SQUARE = 'source-carousel-continuous-square-r1'
MAX_SCENE_PROPS = 12


def scene_props(member, props):
    """Exact, unique fragments of this member's sheet decor quotes, in the given order; never paraphrased."""
    quotes = [d['text'] for d in member['decor']]
    require(isinstance(props, list) and 1 <= len(props) <= MAX_SCENE_PROPS
            and all(isinstance(x, str) and x == x.strip() and x and any(x in q for q in quotes) for x in props)
            and len(set(props)) == len(props),
            'scene props must be 1-12 unique exact fragments of this member\'s decor quotes')
    return list(props)
# Optional binding key (AGENTS r142): a marked binding shows ONE exact handbag in distinct sourced views. Every member
# is kind 'view' with an exact sheet-quoted view, in sheet order, depicting that same one item. A view is runnable only
# when a pinned authentic original carries that exact tag in the adopted review; otherwise the member is held, never
# inferred. Unmarked bindings, prompts, request bodies and ids stay byte-identical. Any other value fails.
VIEW_PROFILE_KEY = 'view_profile'
HANDBAG_VIEWS = 'handbag-exact-views-r1'
# The exact ordered views and their exact sheet words ("Bag front, chain detail and side profile"). A member whose
# kind and quote disagree, or a reordered, missing or extra view, fails. An unsourced view holds; it is never dropped.
VIEW_SEQUENCE = (('front', 'Bag front'), ('chain_detail', 'chain detail'), ('side', 'side profile'))
# Exact adopted reference tags per view; three-quarter, oblique, overview or attachment tags never count.
VIEW_TOKENS = {'front': ('front',), 'chain_detail': ('chain_detail',), 'side': ('side', 'side_profile')}
VIEW_FRAMING = {'front': 'Front view: whole bag body and attached chain inside the marked product region',
                'side': 'Side profile: whole bag body and attached chain inside the marked product region',
                'chain_detail': ('Close chain detail: authentic chain at its bag attachment, links intact and '
                                 'connected, inside the marked product region')}
HANDBAG_IDENTITY_KEYS = frozenset({'brand', 'product_name', 'product_type', 'colour', 'review', 'originals'})
# AGENTS r144 (proposal): one more exact sheet sequence for the same single-handbag view route. Row 129 reads "Bag
# front, strap and interior." Each profile is one fixed sheet phrase: the format basis quotes it, the cell must end
# the list right after it (phrase + '.'), and every view quote must sit inside that phrase, so a longer or different
# list never matches. There is no generic parser and no inferred wording ("strap detail" is not written, so it is
# not a view). r1 keeps its constants, prompt bytes, request bodies and ids.
HANDBAG_STRAP_INTERIOR = 'handbag-exact-views-front-strap-interior-r1'
VIEW_PROFILES = {
    HANDBAG_VIEWS: {'phrase': None, 'sequence': VIEW_SEQUENCE, 'tokens': VIEW_TOKENS, 'framing': VIEW_FRAMING,
                    'parts': 'chain'},
    HANDBAG_STRAP_INTERIOR: {
        'phrase': 'Bag front, strap and interior',
        'sequence': (('front', 'Bag front'), ('strap', 'strap'), ('interior', 'interior')),
        'tokens': {'front': ('front',), 'strap': ('strap',), 'interior': ('interior',)},
        'framing': {
            'front': ('Front view: whole closed bag body and top handle inside the marked product region; '
                      'strap as in the originals'),
            'strap': ('Close strap detail: authentic strap, clip and ring still connected to the bag, inside the '
                      'marked product region; whole bag not required'),
            'interior': ('Open interior detail as in that image: only its sourced lining, label and closure; '
                         'nothing inside, no other pockets, inside the marked product region')},
        'parts': 'handle, strap'}}
# Optional binding key (r144 proposal): a view carousel for a row whose ordinary family already exists. The job stays
# ordinary (its delivered photographs, video, product leaf, route and receipts are untouched); the carousel is a
# companion with its own deterministic leaf under its own route key. Only view bindings may carry it.
# Its value is {revision, user_grant: pin}. Under r113 a job with completed ordinary attempts gets new images only on
# an explicit user request, so every rooted gate reads the pinned grant record (COMPANION_GRANT_KEYS): this exact job,
# row and brief, exactly the bound member ids in order, one first try each. The grant records the user's own words and
# where they were said (a procedural attestation, not proof); root writes it only after that request. Without it no
# member prepares, dispatches, renders or delivers.
COMPANION_KEY = 'ordinary_companion'
COMPANION_REVISION = 'ordinary-companion-carousel-r1'
COMPANION_GRANT_REVISION = 'companion-carousel-user-grant-r1'
COMPANION_GRANT_KEYS = frozenset({'revision', 'job', 'source_row', 'brief_revision', 'members', 'attempts_per_member',
                                  'user_quote', 'message_reference', 'granted_at', 'recorded_by', 'scope_note'})
COMPANION_SUFFIX = '#source-carousel'
COMPANION_LEAF_LABEL = 'Carousel'
# This v1 extension serves an already-executed ordinary job. Neither deleting its optional binding marker nor
# selecting an older profile can turn that canonical job into a fresh standalone carousel authorization.
COMPANION_REQUIRED_JOBS = frozenset({'2026-10-28-midday'})
# Optional independent visual QA (r113): its verdicts are recorded as known defects and never hold a slide; a slide
# enrolled without one carries VIEW_QA_MISSING.
VIEW_QA_REVISION = 'handbag-view-qa-r1'
VIEW_QA_MISSING = 'visual_qa_missing_unreviewed'
VIEW_QA_KEYS = frozenset({'revision', 'job', 'member_id', 'view', 'output', 'master_sha256', 'reviewer', 'creator',
                          'inspected', 'identity', 'view_matches', 'people_present', 'invented_parts', 'findings',
                          'reviewed_at'})
CROP_REVISION = 'source-carousel-centered-4x5-crop-r1'
DISPLAY_REVISION = 'source-carousel-display-r2'
SOURCE_FIELDS = ('source_row', 'brief_revision', 'source_file_id', 'source_tab', 'source_sha256')
FORMAT_KEYS = frozenset({'kind', 'size', 'profile', 'member_count', 'item_count', 'basis', 'recovered_history'})
ITEM_KEYS = frozenset({'id', 'section', 'sheet_name', 'brand', 'identity'})
IDENTITY_KEYS = frozenset({'brand', 'product_name', 'concentration', 'size', 'review', 'originals'})
MEMBER_KEYS = frozenset({'id', 'index', 'kind', 'section', 'slug', 'item_ids', 'text_lines', 'decor', 'lighting'})
# AGENTS r124 mirrored route-locally: every generated scene states its own chosen light (key source first);
# the palette colours backdrop, surfaces and props only; authentic bottle and natural decor colours never change.
LIGHTING = 'lighting-choice-r1'
LIGHTING_KEYS = frozenset({'lighting_choice_revision', 'light_setup', 'sources', 'palette'})
SOURCE_ROLES = ('key', 'fill', 'rim', 'practical', 'accent')
MAX_SOURCES = 3
MAX_PALETTE = 4
QUOTE_COLUMNS = ('Product / Topic', 'Graphic Designer Task')
CAPTION_COLUMNS = ('Marketer Action',)
LINE_ROLES = {'cover': ('title',), 'persona': ('persona', 'item'), 'section': ('section', 'item'), 'view': ('item',)}
HEADLINE = {'cover': 'title', 'persona': 'persona', 'section': 'section', 'view': 'item'}
FORBIDDEN_MEMBER_KEYS = ('generation_binding', 'cloud_derived_half_card', 'cloud_derived_ordinary', 'source_editorial')
ORDINARY_ROLES = frozenset({'hero', 'studio', 'extra', 'studio_alt', 'studio_fifth', 'detail', 'video', 'notes',
                            'celebrity', 'story', 'seasonal', 'editorial', 'editorial-scene'})
SLUG = re.compile(r'[a-z0-9]+(?:-[a-z0-9]+)*')
SHA = re.compile(r'[a-f0-9]{64}')
# Normalized regions shared by the prompt, the guide and the renderer.
PRODUCT_REGION = {'cover': (0.12, 0.10, 0.88, 0.64), 'persona': (0.24, 0.10, 0.76, 0.62),
                  'section': (0.05, 0.23, 0.95, 0.65), 'view': (0.10, 0.07, 0.90, 0.69)}
TYPE_REGIONS = {'cover': ((0.08, 0.70, 0.92, 0.92),), 'persona': ((0.08, 0.66, 0.92, 0.95),),
                'section': ((0.18, 0.04, 0.82, 0.21), (0.03, 0.67, 0.97, 0.96)),
                'view': ((0.08, 0.73, 0.92, 0.95),)}
# Type sizes as fractions of the 1350 px height: (start, floor). Floors keep every line at least ~10.8 px on a
# 360 px-wide phone for names (35 px native) and ~8 px for subtitles; text never shrinks below them.
TYPE = {'title': (.070, .030), 'persona': (.052, .030), 'section': (.055, .032), 'name': (.038, .026),
        'subtitle': (.024, .018)}
LOGO = {'persona': .042, 'section': .034, 'view': .046}
MOBILE_WIDTH = 360
SHEET_LAYOUT = {'margin': 32, 'gap': 32, 'background': (128, 128, 128, 255)}
# A pinned factual review may later gain only these top-level operational keys (root adds a motion brief and video
# assets). Only then, and only for data/state/reviews/<job>.json, the one root-installed exact preimage keyed by the
# full pinned sha256 may vouch for the pin. Nothing is searched, cached or written; backups and outputs never count.
REVIEW_PATH = re.compile(r'data/state/reviews/[A-Za-z0-9][A-Za-z0-9._#-]*\.json')
RETAINED_REVIEWS = 'data/state/retained-review-preimages'
REVIEW_METADATA_KEYS = frozenset({'motion_brief', 'assets'})


def require(condition, message):
    if not condition:
        raise ValueError('source-product-carousel-r1: ' + message)


def pin(root, descriptor, what):
    require(_pin_shape(descriptor), what + ' needs an exact relative {path, sha256} pin')
    path = Path(root) / descriptor['path']
    require(not path.is_symlink() and path.is_file() and sha_file(path) == descriptor['sha256'],
            what + ' missing or changed: ' + descriptor['path'])
    return path


def role(index):
    return f'{ROLE_PREFIX}{index:02d}'


def scene_role(index):
    return f'{SCENE_PREFIX}{index:02d}'


def slot(index):
    return role(index) + ':' + PROFILE


def leaf_name(job, companion=False):
    """Deterministic carousel leaf from the sheet topic; never a product branch.

    A companion carousel (r144 proposal) adds ' - Carousel' after the topic, so it never shares a name with the job's
    own product leaf ('NN - Slot - <product> - DD-MM-YYYY'), whatever spelling either uses.
    """
    from folder_names import perfume_folder_name
    topic = job.get('product')
    return perfume_folder_name(job, f'{topic} - {COMPANION_LEAF_LABEL}' if companion else topic)


def is_companion(binding):
    """True only for a binding carrying the r144 companion marker (shape checked by validate_binding)."""
    return isinstance(binding, dict) and COMPANION_KEY in binding


def companion_required(job_id, binding):
    """Canonical job authority, independent of optional markers. The new profile is companion-only as well."""
    return job_id in COMPANION_REQUIRED_JOBS or (
        isinstance(binding, dict) and binding.get(VIEW_PROFILE_KEY) == HANDBAG_STRAP_INTERIOR)


def route_key(job_id, binding):
    """folder-routes / verified_chains key of the carousel leaf: the job id, or its companion key so the job's own
    ordinary product route stays exactly where it is."""
    return job_id + COMPANION_SUFFIX if is_companion(binding) else job_id


def _companion_shape(entry):
    value = entry[COMPANION_KEY]
    require(isinstance(value, dict) and set(value) == {'revision', 'user_grant'}
            and value['revision'] == COMPANION_REVISION and _pin_shape(value['user_grant']),
            COMPANION_KEY + ' needs exactly {revision: ' + COMPANION_REVISION + ', user_grant: <exact pin>}')


def verify_companion_grant(root, job_id, entry):
    """r113: the explicit user request for these new carousel images, pinned and exactly scoped. Never a retry
    authority for any ordinary photograph, never more than one first try per bound member."""
    grant = json.loads(pin(root, entry[COMPANION_KEY]['user_grant'], 'companion carousel user grant').read_text())
    require(isinstance(grant, dict) and set(grant) == COMPANION_GRANT_KEYS
            and grant['revision'] == COMPANION_GRANT_REVISION,
            'companion carousel needs an explicit user grant record (' + COMPANION_GRANT_REVISION + ')')
    require(grant['job'] == job_id and grant['source_row'] == entry['source_row']
            and grant['brief_revision'] == entry['brief_revision'],
            'companion carousel user grant names another job, row or brief')
    require(grant['members'] == [m['id'] for m in entry['members']],
            'companion carousel user grant must name exactly the bound members, in order')
    require(type(grant['attempts_per_member']) is int and grant['attempts_per_member'] == 1,
            'companion carousel user grant allows exactly one first try per member')
    for key in ('user_quote', 'message_reference', 'granted_at', 'recorded_by', 'scope_note'):
        require(_text(grant[key]), 'companion carousel user grant ' + key + ' must be one trimmed line')
    return grant


def _assignment(job):
    a = job.get('source_assignment')
    raw = a.get('raw_assignment') if isinstance(a, dict) else None
    return raw.strip() if isinstance(raw, str) else None


def _norm(text):
    return ' '.join(str(text or '').casefold().split())


def _variant(text):
    return re.sub(r'(\d) ?ml\b', r'\1 ml', _norm(text))


def _text(value):
    return isinstance(value, str) and bool(value) and value.strip() == value and '\n' not in value


def _quote(source, value, columns, what, keys=('text', 'basis')):
    """Exact sheet quote; returns (column, position) for ordering checks."""
    require(isinstance(value, dict) and set(value) == set(keys), what + ' needs exactly ' + ', '.join(keys))
    require(_text(value['text']), what + ' text must be one trimmed line')
    basis = value['basis']
    require(isinstance(basis, dict) and set(basis) == {'kind', 'column'} and basis['kind'] == 'sheet_quote'
            and basis['column'] in columns, what + ' needs a sheet_quote basis in ' + ', '.join(columns))
    cell = source.get(basis['column'])
    require(isinstance(cell, str) and value['text'] in cell,
            what + ' is not an exact substring of ' + basis['column'] + ': ' + value['text'])
    return basis['column'], cell.index(value['text'])


def _identity_shape(item, handbag=False):
    ident = item['identity']
    if ident is None:
        return
    if handbag:  # r142: exact handbag identity, never perfume concentration/size
        require(isinstance(ident, dict) and set(ident) == HANDBAG_IDENTITY_KEYS and ident['product_type'] == 'handbag',
                'handbag identity keys differ: ' + item['id'])
        texts = ('brand', 'product_name', 'colour')
    else:
        require(isinstance(ident, dict) and set(ident) == IDENTITY_KEYS, 'item identity keys differ: ' + item['id'])
        texts = ('brand', 'product_name', 'concentration', 'size')
    for key in texts:
        require(_text(ident[key]), 'item identity ' + key + ' required: ' + item['id'])
    require(ident['brand'] == item['brand'], 'item identity brand differs from the item brand: ' + item['id'])
    require(_pin_shape(ident['review']), 'item identity review needs an exact pin: ' + item['id'])
    originals = ident['originals']
    require(isinstance(originals, list) and originals and all(_pin_shape(o) for o in originals)
            and len({o['sha256'] for o in originals}) == len(originals),
            'item identity needs one or more unique authentic original pins: ' + item['id'])


def _phrase(value):
    return (_text(value) and value.isprintable() and not value.startswith('-') and bool(value.rstrip('.'))
            and len(value.split()) <= 6)


def _lighting_shape(member):
    """r124 chosen light: typed setup, key source listed first, palette for the set only. No default, no quota."""
    from image_set_direction import VOCABULARY
    light, mid = member['lighting'], member['id']
    require(isinstance(light, dict) and set(light) == LIGHTING_KEYS and light['lighting_choice_revision'] == LIGHTING,
            'member lighting needs exactly the lighting-choice-r1 fields: ' + mid)
    require(isinstance(light['light_setup'], str) and light['light_setup'] in VOCABULARY['light_setup'],
            'lighting.light_setup must use the typed vocabulary: ' + mid)
    sources = light['sources']
    require(isinstance(sources, list) and 1 <= len(sources) <= MAX_SOURCES
            and all(isinstance(s, dict) and set(s) == {'role', 'colour'} and s['role'] in SOURCE_ROLES
                    and _phrase(s['colour']) for s in sources),
            'lighting.sources need one to three {role, colour} plain phrases: ' + mid)
    require(sources[0]['role'] == 'key' and sum(s['role'] == 'key' for s in sources) == 1,
            'the key source is listed first and only once: ' + mid)
    palette = light['palette']
    require(isinstance(palette, list) and 1 <= len(palette) <= MAX_PALETTE and all(_phrase(p) for p in palette)
            and len(set(palette)) == len(palette), 'lighting.palette needs one to four unique plain phrases: ' + mid)


def validate_binding(job_raw, entry, live_row=None, root=None):
    """Exact binding checks; return its canonical sha256.

    Without `live_row`/`root` (the pure production-scope projection) only queue-level checks run.
    require_carousel passes both, so every gate re-reads the live row and the pinned receipt. Item
    identities are verified per member (verify_identity), so one item's missing or drifted intake
    holds only the members that depict it.
    """
    require(isinstance(job_raw, dict) and isinstance(job_raw.get('id'), str), 'exact queue job required')
    require('##' not in job_raw['id'] and not job_raw.get('parent_job_id'), 'a carousel binds one standalone source row only')
    require(isinstance(entry, dict) and set(entry) in (KEYS, KEYS | {PROMPT_PROFILE_KEY}, KEYS | {VIEW_PROFILE_KEY},
                                                       KEYS | {VIEW_PROFILE_KEY, COMPANION_KEY}),
            'binding keys differ from the exact schema')
    prompt_profile(entry)
    views = view_profile(entry)
    require(not views or job_raw.get('product_type') == 'handbag', 'a handbag view carousel needs a handbag queue row')
    require(not companion_required(job_raw['id'], entry) or is_companion(entry),
            'This existing ordinary job requires a companion carousel and an explicit user grant')
    if is_companion(entry):
        _companion_shape(entry)
    profile = VIEW_PROFILES[views] if views else None
    require(entry['kind'] == KIND and entry['revision'] == REVISION and entry['status'] == 'approved',
            'binding kind/revision/status differ')
    for field in SOURCE_FIELDS:
        require(entry[field] == job_raw.get(field), 'binding ' + field + ' differs from the queue job')
    require(type(entry['source_row']) is int, 'source_row must be an integer')
    require(entry['assignment'] == 'Quentin' and _assignment(job_raw) == 'Quentin', 'assignment must be exactly Quentin')
    require(job_raw.get('production_mode') != 'real_original_footage', 'real/original footage is not our work')
    supersedes = entry['supersedes_hold_reason']
    require(supersedes is None or _text(supersedes), 'supersedes_hold_reason must be null or one trimmed line')
    hold = job_raw.get('production_hold')
    require(not hold or (isinstance(hold, dict) and supersedes is not None and hold.get('reason') == supersedes),
            'another production hold applies')
    require(_pin_shape(entry['instruction_receipt']), 'instruction receipt pin required')
    require(isinstance(entry['slug'], str) and bool(SLUG.fullmatch(entry['slug'])), 'slug must be kebab-case')
    source = (live_row if live_row is not None else job_raw).get('source') or {}

    fmt = entry['format_decision']
    require(isinstance(fmt, dict) and set(fmt) == FORMAT_KEYS and fmt['kind'] == 'root_carousel_choice'
            and fmt['size'] == list(SIZE) and fmt['profile'] == PROFILE and fmt['recovered_history'] is False,
            'format must be the root 1080x1350 carousel choice, not recovered history')
    count = fmt['member_count']
    require(type(count) is int and MEMBER_LIMITS[0] <= count <= MEMBER_LIMITS[1], 'member_count out of range')
    require(type(fmt['item_count']) is int and fmt['item_count'] >= 0, 'item_count must be an integer')
    basis = fmt['basis']
    phrase_span = None
    if isinstance(basis, dict) and basis.get('kind') == 'sheet_quote':
        _quote(source, {'text': basis.get('text'), 'basis': {'kind': 'sheet_quote', 'column': basis.get('column')}},
               QUOTE_COLUMNS, 'format basis')
        require(set(basis) == {'kind', 'column', 'text'}, 'format sheet_quote basis keys differ')
        if profile and profile['phrase']:  # r144: the profile's exact phrase, and the sheet list ends right after it
            cell = source.get(basis['column'])
            require(basis['text'] == profile['phrase'] and (profile['phrase'] + '.') in cell,
                    'view profile ' + views + ' needs the exact sheet list "' + profile['phrase'] + '." in its basis cell')
            start = cell.index(profile['phrase'] + '.')
            phrase_span = (basis['column'], start, start + len(profile['phrase']))
    else:
        require(not (profile and profile['phrase']), 'view profile ' + str(views) + ' needs its exact sheet_quote basis')
        require(isinstance(basis, dict) and set(basis) == {'kind', 'note'} and basis['kind'] == 'root_choice'
                and _text(basis['note']), 'format basis must be a sheet_quote or an explicit root_choice')

    sections = entry['sections']
    require(isinstance(sections, list) and not (views and sections), 'sections must be a list (none for views)')
    for i, section in enumerate(sections, 1):
        require(isinstance(section, dict) and set(section) == {'index', 'title'} and section['index'] == i,
                'sections need contiguous indexes and a title')
        _quote(source, section['title'], QUOTE_COLUMNS, f'section {i} title')
    section_ids = {s['index'] for s in sections}

    items = entry['items']
    require(isinstance(items, list) and len(items) == fmt['item_count'], 'items differ from the declared item_count')
    require(not views or len(items) == 1, 'a view carousel binds exactly one exact item, never variants or products')
    seen_ids, seen_names, last = set(), set(), {}
    for item in items:
        require(isinstance(item, dict) and set(item) == ITEM_KEYS, 'item keys differ')
        require(isinstance(item['id'], str) and SLUG.fullmatch(item['id']) and item['id'] not in seen_ids,
                'item id must be a unique slug')
        seen_ids.add(item['id'])
        require(item['section'] is None or item['section'] in section_ids, 'item section unknown: ' + item['id'])
        column, position = _quote(source, item['sheet_name'], QUOTE_COLUMNS, 'item ' + item['id'] + ' sheet name')
        require(item['sheet_name']['text'] not in seen_names, 'item sheet names must be unique')
        seen_names.add(item['sheet_name']['text'])
        require(position > last.get(column, -1), 'items must follow the sheet order: ' + item['id'])
        last[column] = position
        require(_text(item['brand']), 'item brand required: ' + item['id'])
        require(not views or item['section'] is None, 'a view carousel item has no section')
        _identity_shape(item, handbag=bool(views))
    by_id = {item['id']: item for item in items}

    members = entry['members']
    require(isinstance(members, list) and len(members) == count, 'members differ from member_count')
    sequence = profile['sequence'] if profile else ()
    require(not views or count == len(sequence),
            'a handbag view carousel has exactly the sheet views ' + ', '.join(t for _, t in sequence))
    used, member_ids, slugs, used_sections = [], set(), set(), set()
    view_columns, last_view = set(), -1
    for i, member in enumerate(members, 1):
        require(isinstance(member, dict) and set(member) == (MEMBER_KEYS | {'view'} if views else MEMBER_KEYS),
                'member keys differ')
        mid = member['id']
        require(isinstance(mid, str) and SLUG.fullmatch(mid) and mid not in member_ids, 'member id must be a unique slug')
        member_ids.add(mid)
        require(member['index'] == i, 'member indexes must be contiguous from 1: ' + mid)
        require(isinstance(member['slug'], str) and SLUG.fullmatch(member['slug']) and member['slug'] not in slugs,
                'member slug must be a unique kebab-case slug: ' + mid)
        slugs.add(member['slug'])
        kind = member['kind']
        if views:
            require(kind == 'view', 'every member of a view carousel is a view: ' + mid)
        else:
            require(kind in ('cover', 'persona', 'section'), 'member kind must be cover, persona or section: ' + mid)
        ids = member['item_ids']
        require(isinstance(ids, list) and all(x in by_id for x in ids) and len(set(ids)) == len(ids),
                'member item_ids must name declared items: ' + mid)
        if kind == 'cover':
            require(i == 1 and not ids and member['section'] is None, 'the cover is member 1 and depicts no product')
        elif kind == 'persona':
            require(len(ids) == 1 and member['section'] is None and by_id[ids[0]]['section'] is None,
                    'a persona member depicts exactly one unsectioned item: ' + mid)
        elif kind == 'view':
            require(ids == [items[0]['id']] and member['section'] is None,
                    'a view member depicts exactly the one bound item: ' + mid)
            require(member['decor'] == [], 'a view member adds no decor: ' + mid)
            column, position = _quote(source, member['view'], QUOTE_COLUMNS, 'member ' + mid + ' view',
                                      keys=('kind', 'text', 'basis'))
            require((member['view']['kind'], member['view']['text']) == sequence[i - 1],
                    f'view {i} must be exactly kind {sequence[i - 1][0]} quoting "{sequence[i - 1][1]}": ' + mid)
            view_columns.add(column)
            require(len(view_columns) == 1 and position > last_view, 'views quote one cell in sheet order: ' + mid)
            require(phrase_span is None or (column == phrase_span[0] and phrase_span[1] <= position
                                            and position + len(member['view']['text']) <= phrase_span[2]),
                    'view quote must come from the exact sheet list of its profile: ' + mid)
            last_view = position
        else:
            require(member['section'] in section_ids and member['section'] not in used_sections,
                    'a section member owns one declared section: ' + mid)
            used_sections.add(member['section'])
            expected = [x['id'] for x in items if x['section'] == member['section']]
            require(ids == expected and len(ids) == SECTION_ITEMS,
                    f'a section member depicts exactly its {SECTION_ITEMS} items in sheet order: ' + mid)
        used.extend(ids)
        lines = member['text_lines']
        require(isinstance(lines, list) and lines, 'text_lines required: ' + mid)
        texts = set()
        for line in lines:
            require(isinstance(line, dict) and set(line) == {'role', 'text', 'basis'} and line['role'] in LINE_ROLES[kind],
                    'line role not allowed for a ' + kind + ' member: ' + mid)
            _quote(source, line, QUOTE_COLUMNS, 'member ' + mid + ' line', keys=('role', 'text', 'basis'))
            require(line['text'] not in texts, 'line text must be unique within a member: ' + mid)
            texts.add(line['text'])
        heads = [x for x in lines if x['role'] == HEADLINE[kind]]
        require(len(heads) == 1 and lines[0] is heads[0], 'exactly one leading ' + HEADLINE[kind] + ' line: ' + mid)
        if kind == 'section':
            title = next(s['title']['text'] for s in sections if s['index'] == member['section'])
            require(heads[0]['text'] == title, 'section line must quote the section title: ' + mid)
        require([x['text'] for x in lines if x['role'] == 'item'] == [by_id[x]['sheet_name']['text'] for x in ids],
                'item lines must name every depicted item exactly, in order: ' + mid)
        decor = member['decor']
        require(isinstance(decor, list) and len(decor) <= MAX_DECOR, 'decor must be a list of at most six quotes')
        for d in decor:
            _quote(source, d, QUOTE_COLUMNS, 'member ' + mid + ' decor')
        _lighting_shape(member)
    # Sequence, not set: swapping two members (and renumbering them) would otherwise reorder the numbered slides.
    if views:  # one exact item, shown once per distinct sourced view
        require(used == [items[0]['id']] * count, 'every view member depicts the one bound item')
    else:
        require(used == [item['id'] for item in items], 'members depict every declared item exactly once, in sheet order')
    require(used_sections == section_ids, 'every declared section has its member')

    theme = entry['scene_theme']
    if theme is not None:
        _quote(source, theme, QUOTE_COLUMNS, 'scene theme')
        require(len(theme['text'].split()) <= MAX_THEME_WORDS, 'scene theme must be a short sheet quote')

    claims = entry['caption_claims']
    require(isinstance(claims, list), 'caption_claims must be a list (metadata only)')
    for c in claims:
        _quote(source, c, CAPTION_COLUMNS, 'caption claim')

    if live_row is not None:
        require(live_row.get('id') == job_raw['id'], 'live row id differs')
        for field in SOURCE_FIELDS:
            require(entry[field] == live_row.get(field), 'binding ' + field + ' differs from the live row')
        require(isinstance(live_row.get('raw_assignment'), str) and live_row['raw_assignment'].strip() == 'Quentin',
                'live assignment is not Quentin')
    if root is not None:
        receipt = json.loads(pin(root, entry['instruction_receipt'], 'instruction receipt').read_text())
        expected = {'id': job_raw['id'], **{k: entry[k] for k in SOURCE_FIELDS}}
        require(receipt.get('source_binding') == expected, 'instruction receipt source_binding differs')
        if is_companion(entry):  # r113: every rooted gate re-reads the explicit user grant
            verify_companion_grant(root, job_raw['id'], entry)
    return digest(entry)


def member_of(binding, member_id):
    hits = [m for m in binding['members'] if m['id'] == member_id]
    require(len(hits) == 1, 'unknown carousel member: ' + str(member_id))
    return hits[0]


def member_items(binding, member):
    by_id = {x['id']: x for x in binding['items']}
    return [by_id[x] for x in member['item_ids']]


def _brand_key(value):
    """Same canonical key as brand_logos.key, kept local so validation needs no image stack."""
    import unicodedata
    return re.sub(r'[^a-z0-9]', '', unicodedata.normalize('NFKD', value).casefold())


def brand_names(root, brand):
    """The declared brand plus only the aliases of its QA-passed brand-logo registry entry; never new aliases."""
    names = {brand}
    try:
        registry = json.loads((Path(root) / 'data/state/brand-logos.json').read_text())
    except (OSError, ValueError):
        registry = {}
    for entry in registry.get('brands') or [] if isinstance(registry, dict) else []:
        if not isinstance(entry, dict) or (entry.get('qa') or {}).get('status') != 'passed':
            continue
        spellings = [x for x in [entry.get('brand'), *(entry.get('aliases') or [])] if isinstance(x, str) and x.strip()]
        if _brand_key(brand) in {_brand_key(x) for x in spellings}:
            names.update(spellings)
    return sorted(names, key=lambda s: (-len(s.split()), -len(s), s))


def strip_brand_prefix(text, names):
    """(remainder, prefix) when the text begins with an exact verified spelling (case-insensitive, whole words)."""
    words = text.split()
    for name in names:  # longest spelling first, so a shorter alias never splits a longer verified brand
        prefix = name.split()
        if len(words) >= len(prefix) and [w.casefold() for w in words[:len(prefix)]] == [w.casefold() for w in prefix]:
            if len(words) == len(prefix):
                return None, None  # the text is only the brand: nothing would remain, keep it whole
            return ' '.join(words[len(prefix):]), name
    return None, None


def _strict_bytes(root, rel, what):
    """One read of a regular file reached through no symlinked component under root; None when absent."""
    here, parts = Path(root), rel.split('/')
    try:
        for part in parts[:-1]:
            here = here / part
            require(stat.S_ISDIR(os.lstat(here).st_mode), what + ' must be reached without symlinks: ' + rel)
        require(stat.S_ISREG(os.lstat(here / parts[-1]).st_mode), what + ' must be a regular file: ' + rel)
        fd = os.open(here / parts[-1], os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    except FileNotFoundError:
        return None
    except OSError:
        require(False, what + ' must be a regular file reached without symlinks: ' + rel)
    with os.fdopen(fd, 'rb') as handle:
        require(stat.S_ISREG(os.fstat(handle.fileno()).st_mode), what + ' must be a regular file: ' + rel)
        return handle.read()


def _strict_json(data, what):
    def unique(pairs):
        require(len({k for k, _ in pairs}) == len(pairs), what + ' has a duplicate key')
        return dict(pairs)
    try:
        value = json.loads(data, object_pairs_hook=unique)
    except (UnicodeDecodeError, json.JSONDecodeError):
        value = None
    require(isinstance(value, dict), what + ' must be a JSON object')
    return value


def _pinned_review(root, item):
    """The exact pinned review; else, for a metadata-only update, its one retained exact preimage."""
    descriptor, what = item['identity']['review'], 'factual review ' + item['id']
    path = Path(root) / descriptor['path']
    if not REVIEW_PATH.fullmatch(descriptor['path']) or (
            not path.is_symlink() and path.is_file() and sha_file(path) == descriptor['sha256']):
        return json.loads(pin(root, descriptor, what).read_text())  # the exact pin, unchanged
    live_bytes = _strict_bytes(root, descriptor['path'], what)
    require(live_bytes is not None, what + ' missing or changed: ' + descriptor['path'])
    retained = 'retained factual review preimage ' + item['id']
    preimage = _strict_bytes(root, RETAINED_REVIEWS + '/' + descriptor['sha256'] + '.json', retained)
    require(preimage is not None, what + ' missing or changed: ' + descriptor['path'] + ' (no retained preimage)')
    require(hashlib.sha256(preimage).hexdigest() == descriptor['sha256'], retained + ' differs from its pin')
    pinned, live = _strict_json(preimage, retained), _strict_json(live_bytes, what)
    factual = lambda review: canonical({k: v for k, v in review.items() if k not in REVIEW_METADATA_KEYS})
    require(factual(live) == factual(pinned),
            what + ' changed beyond ' + '/'.join(sorted(REVIEW_METADATA_KEYS)) + ': ' + descriptor['path'])
    return pinned


NOT_THE_PRODUCT = {'scent_reference', 'editorial_material'}


def _volume(text):
    match = re.fullmatch(r'\s*(\d+(?:[.,]\d+)?)\s*ml\s*', str(text or ''), re.IGNORECASE)
    return float(match.group(1).replace(',', '.')) if match else None


def _presentation_consistent(view, ident, item_id):
    """A selected reference must not contradict the exact presentation: an explicit non-match, another stated volume
    or an object that is not the product holds the member. Unstated, unverified or descriptive evidence is unchanged."""
    match = view.get('exact_product_match')
    require(match is not False and not (isinstance(match, str) and match.strip().lower() in ('false', 'no')),
            'reference_presentation_mismatch: ' + item_id + ' ' + str(view.get('path')) + ' is marked as not the exact product')
    stated, expected = _volume(view.get('size')), _volume(ident.get('size'))
    require(stated is None or expected is None or stated == expected,
            'reference_presentation_mismatch: ' + item_id + ' ' + str(view.get('path')) + ' shows ' + str(view.get('size'))
            + ', not ' + str(ident.get('size')))
    require(view.get('object') not in NOT_THE_PRODUCT,
            'reference_presentation_mismatch: ' + item_id + ' ' + str(view.get('path')) + ' is a ' + str(view.get('object'))
            + ', not the product')


def verify_identity(root, item):
    """Exact source-backed identity from its pinned review and original references, never a generated master."""
    ident = item['identity']
    require(ident is not None, 'identity_missing: ' + item['id'] + ' has no pinned factual intake; member held')
    if isinstance(ident, dict) and 'product_type' in ident:
        return _verify_handbag_identity(root, item)
    _identity_shape(item)
    review = _pinned_review(root, item)
    require(isinstance(review, dict), 'factual review must be an object: ' + item['id'])
    for key in ('product_name', 'concentration', 'size'):
        require(_variant(review.get(key)) == _variant(ident[key]),
                'identity_variant_mismatch: ' + item['id'] + ' ' + key + ' differs from its factual review')
    # The declared brand must be the review's own: its explicit brand field, else the exact brand/alias prefix
    # of its sourced product name. A matching name or size never vouches for a foreign or unseen brand.
    names = brand_names(root, item['brand'])
    if 'brand' in review:
        require(isinstance(review['brand'], str) and _brand_key(review['brand']) in {_brand_key(n) for n in names},
                'identity_brand_mismatch: ' + item['id'] + ' review brand differs from the declared brand')
        brand_basis = 'review_brand_field'
    else:
        require(strip_brand_prefix(str(review.get('product_name') or ''), names)[0] is not None,
                'identity_brand_unsupported: ' + item['id'] + ' review names no brand and its product name does not '
                'begin with the declared brand; held rather than inferred')
        brand_basis = 'review_product_name_prefix'
    subtitle = review.get('subtitle') if isinstance(review.get('subtitle'), str) and _text(review['subtitle']) else None
    views = (review.get('bottle_references') or {}).get('views') if isinstance(review.get('bottle_references'), dict) else None
    listed = {(v.get('path'), v.get('sha256')): v for v in views or [] if isinstance(v, dict)}
    for original in ident['originals']:
        require((original['path'], original['sha256']) in listed,
                'authentic original is not an inspected reference of the factual review: ' + original['path'])
        _presentation_consistent(listed[(original['path'], original['sha256'])], ident, item['id'])
        pin(root, original, 'authentic original ' + item['id'])
    # The prompt preserves the exact bottle: at least one selected original must show it (a stated object naming a
    # bottle, or none stated); packaging-only or label-only selections hold the member.
    require(any(not isinstance(listed[(o['path'], o['sha256'])].get('object'), str)
                or 'bottle' in listed[(o['path'], o['sha256'])]['object'].lower() for o in ident['originals']),
            'reference_presentation_mismatch: ' + item['id'] + ' has no selected original showing the bottle')
    return {'review': dict(ident['review']), 'originals': [dict(o) for o in ident['originals']],
            'brand_basis': brand_basis, 'subtitle': subtitle}


def _verify_handbag_identity(root, item):
    """r142: one exact handbag from its pinned review's adopted handbag_identity and references, never a master."""
    ident = item['identity']
    _identity_shape(item, handbag=True)
    review = _pinned_review(root, item)
    hb = review.get('handbag_identity')
    require(review.get('product_type') == 'handbag' and isinstance(hb, dict) and hb.get('product_type') == 'handbag'
            and isinstance(hb.get('identity'), dict) and isinstance(hb.get('references'), list),
            'identity_category_mismatch: ' + item['id'] + ' review has no adopted handbag_identity')
    facts = hb['identity']

    def value(key):
        fact = facts.get(key)
        return fact.get('value') if isinstance(fact, dict) else None

    # A handbag_identity without its own product_name (row 129's adopted identity) is named by its review; a present
    # product_name must still agree (r144 proposal; r142 identities carry one and are unchanged).
    hb_name = hb['product_name'] if 'product_name' in hb else review.get('product_name')
    require(_norm(hb_name) == _norm(review.get('product_name')) == _norm(ident['product_name']),
            'identity_variant_mismatch: ' + item['id'] + ' product_name differs from its factual review')
    require(_norm(value('color')) == _norm(ident['colour']),
            'identity_variant_mismatch: ' + item['id'] + ' colour differs from its factual review')
    names = brand_names(root, item['brand'])
    require(isinstance(value('brand'), str) and _brand_key(value('brand')) in {_brand_key(n) for n in names},
            'identity_brand_mismatch: ' + item['id'] + ' review brand differs from the declared brand')
    require(all(isinstance(r, dict) for r in hb['references']), 'canonical original ' + item['id'] + ' is not a reference')
    listed = {(r.get('path'), r.get('sha256')): r for r in hb['references']}
    for ref in hb['references']:  # every canonical original stays authenticated, sent to the model or not
        pin(root, {'path': ref.get('path'), 'sha256': ref.get('sha256')}, 'canonical original ' + item['id'])
    views = []
    for original in ident['originals']:
        ref = listed.get((original['path'], original['sha256']))
        require(ref is not None, 'authentic original is not an inspected reference of the factual review: '
                + original['path'])
        match = ref.get('exact_product_match')
        require(match is not False and not (isinstance(match, str) and match.strip().lower() in ('false', 'no')),
                'reference_presentation_mismatch: ' + item['id'] + ' ' + original['path'] + ' is marked as not the exact product')
        pin(root, original, 'authentic original ' + item['id'])
        tags = ref.get('views') if isinstance(ref.get('views'), list) else []
        views.append({'sha256': original['sha256'], 'views': sorted({t for t in tags if isinstance(t, str)})})
    return {'review': dict(ident['review']), 'originals': [dict(o) for o in ident['originals']],
            'brand_basis': 'review_handbag_identity_brand', 'subtitle': None, 'reference_views': views}


def verify_view(member, identity, profile=HANDBAG_VIEWS):
    """r142: sha256s of pinned originals whose adopted review tags this member's exact view; none holds the member."""
    kind = member['view']['kind']
    tokens = VIEW_PROFILES[profile]['tokens'][kind]
    supporting = [r['sha256'] for r in identity['reference_views'] if set(r['views']) & set(tokens)]
    require(supporting, 'view_unsupported: ' + member['id'] + ' needs a pinned authentic original that the adopted '
            'review tags ' + '/'.join(tokens) + '; held, never inferred or synthesized')
    return supporting


def _member_identities(root, binding, member):
    identities = {x['id']: verify_identity(root, x) for x in member_items(binding, member)}
    if member.get('kind') == 'view':
        verify_view(member, identities[member['item_ids'][0]], view_profile(binding))
    return identities


def member_status(root, binding, member):
    """('runnable', None) or ('held', reason) for one member; reads only pinned bytes."""
    try:
        _member_identities(root, binding, member)
    except (ValueError, OSError) as error:
        return 'held', str(error)
    return 'runnable', None


# ---------------------------------------------------------------- prompt, guide and inputs

def _product_label(item):
    ident = item['identity']
    name = ident['product_name']
    if _norm(item['brand']) not in _norm(name):
        name = item['brand'] + ' ' + name
    if not _norm(name).endswith(_norm(ident['concentration'])):
        name += ' ' + ident['concentration']
    return name + ' ' + ident['size']


def light_line(member):
    """r124: the chosen setup and key colour (sources[0]) replace the creative original's light; palette colours the set only."""
    _lighting_shape(member)
    light = member['lighting']
    extra = ''.join(f'; {s["role"]} {s["colour"].rstrip(".")}' for s in light['sources'][1:])
    keep = ('authentic bottle and natural decor colours never change' if member['kind'] != 'cover'
            else 'natural decor colours never change')
    return (f'Light: {light["light_setup"].replace("_", " ")}, key {light["sources"][0]["colour"].rstrip(".")}{extra}; '
            f'palette {", ".join(light["palette"])} colours backdrop, surfaces and props only; {keep}. ')


def refuse_print_marked(root, master_sha256):
    """r142: this route cannot carry an r140 identity gate record, so a view carousel refuses print-marked master
    bytes, recognized by content (the marker named after their sha256), whatever bindings are supplied or omitted."""
    import identity_gate
    identity_gate.refuse_marked_master(master_sha256, 'the source carousel handbag view route', Path(root))


def view_profile(binding):
    """None when unmarked; the exact r142 handbag view profile otherwise. Unknown values fail, never fall back."""
    if VIEW_PROFILE_KEY not in binding:
        return None
    value = binding[VIEW_PROFILE_KEY]
    require(value in VIEW_PROFILES, 'unknown view_profile: ' + repr(value))
    return value


def _view_prompt(binding, member, item, authentic, identity):
    """r142 view scene: one exact handbag, its sourced view, no people, no added text; fails rather than inferring."""
    view, ident = member['view'], item['identity']
    name = ident['product_name'] if _norm(item['brand']) in _norm(ident['product_name']) else (
        item['brand'] + ' ' + ident['product_name'])
    profile = VIEW_PROFILES[view_profile(binding)]
    support = set(verify_view(member, identity, view_profile(binding)))
    n = len(authentic)
    if authentic and authentic[0]['kind'] == 'authentic_sheet':
        refs = f'Image 1: lossless sheet of its authentic originals, including the {view["text"]}'
    else:
        shown = [str(i) for i, x in enumerate(authentic, 1) if x['sha256'] in support]
        refs = ('Image 1 is its authentic original' if n == 1 else f'Images 1-{n} are its authentic originals') + (
            f'; image {shown[0]} shows the {view["text"]}' if len(shown) == 1
            else f'; images {", ".join(shown[:-1])} and {shown[-1]} show the {view["text"]}')
    light = member['lighting']
    _lighting_shape(member)
    extra = ''.join(f'; {s["role"]} {s["colour"].rstrip(".")}' for s in light['sources'][1:])
    setting = f'Set: {binding["scene_theme"]["text"]}. ' if binding.get('scene_theme') else ''
    return (f'Photorealistic 4:5 product photograph of exactly one handbag, {name}, {ident["colour"]}. {refs}. Sole '
            f'identity authority: keep exact shape, proportions, colours, hardware, {profile["parts"]} and lettering; '
            f'invent no parts. {profile["framing"][view["kind"]]}. ' + setting +
            f'Light: {light["light_setup"].replace("_", " ")}, key {light["sources"][0]["colour"].rstrip(".")}{extra}; '
            f'palette {", ".join(light["palette"])} colours backdrop and surfaces only; authentic bag colours never change. '
            'Next image: creative original for materials and atmosphere only, not its light; adapt its layout. '
            'Marked type region stays calm. No people, faces, hands or bodies; no other bags, products, packaging or '
            "brands. Last image: planning guide only; never render its lines. No added text, letters, numbers or logos "
            "beyond the bag's own lettering.")


def prompt_profile(binding):
    """None when unmarked (legacy prompt); the exact optional profile otherwise. Unknown values fail, never fall back."""
    if PROMPT_PROFILE_KEY not in binding:
        return None
    value = binding[PROMPT_PROFILE_KEY]
    require(isinstance(value, str) and value in PROMPT_PROFILES, 'unknown prompt_profile: ' + repr(value))
    return value


def compact_light_line(member):
    """r124 in compact words: the same setup, key colour first and every secondary source; palette for the set only.

    Authentic bottle colours are kept by the identity clause ("keep exact shape, cap, colours, label").
    """
    _lighting_shape(member)
    light = member['lighting']
    extra = ''.join(f'; {s["role"]} {s["colour"].rstrip(".")}' for s in light['sources'][1:])
    return (f'Light: {light["light_setup"].replace("_", " ")}, key {light["sources"][0]["colour"].rstrip(".")}{extra}; '
            f'palette {", ".join(light["palette"])}: backdrop, surfaces, props only; natural decor colours unchanged. ')


def _compact_product_prompt(member, items, authentic, theme, label=False):
    """source-carousel-compact-r1 persona/section scene: every legacy constraint, synonymous boilerplate merged.

    label (compact-r2 or the r145 repair): the closing line forbids only added brands and text and keeps each bottle's
    own printed logo, name and numbers (r1 forbade all "text, letters, numbers, logos" after asking for the exact
    label). Six more words, within the unchanged 150-word limit; r1 bytes are unchanged.
    """
    kind = member['kind']
    sheets = bool(authentic) and authentic[0]['kind'] == 'authentic_sheet'
    n = len(authentic)
    labels = '; '.join(_product_label(x) for x in items)
    decor = '; '.join(d['text'] for d in member['decor'])
    if kind == 'persona':
        ref = ('Image 1 is a sheet of its authentic originals' if sheets else
               'Image 1 is its authentic original' if n == 1 else f'Images 1-{n} are its authentic originals')
        head = (f'Photorealistic 4:5 {theme}scene for "{member["text_lines"][0]["text"]}": exactly one '
                f'perfume bottle, {labels}. {ref}; keep exact shape, cap, colours, label. ')
        region = 'Whole bottle inside marked product region; type regions calm. '
    else:
        # The section headline is a sheet quote the renderer overlays later; it is not a scene constraint here.
        head = (f'Photorealistic 4:5 {theme}scene. Images 1-{n}: authentic original{" sheets" if sheets else "s"} of '
                f'exactly three perfume bottles, left to right: {labels}. Keep exact shape, cap, colours, label. ')
        region = 'Whole bottles inside marked product region; type regions calm. '
    # Full sheet decor quotes, unaltered: shown as decor, never read as ingredient or scent claims.
    return (head + (f'Decor only, not ingredient/scent claims: {decor}. ' if decor else '') + compact_light_line(member) +
            "Next: creative original's materials, atmosphere, adapted layout; not its light. " + region +
            ("Last: guide only. Add no guide lines, other products, packaging or added brands/text; keep each bottle's "
             'own printed logo, name, numbers.' if label else
             'Last: guide only. Add no guide lines, other products, packaging, brands, text, letters, numbers, logos.'))


def _continuous_square_prompt(member, items, authentic, props):
    """r147 proposal: one continuous square scene of the section's three exact bottles; no guide input."""
    require(member['kind'] == 'section' and len(items) == SECTION_ITEMS and len(authentic) == SECTION_ITEMS
            and all(x['kind'] == 'authentic_original' for x in authentic),
            'a continuous square scene needs a section member with one direct authentic original per bottle')
    decor = ', '.join(scene_props(member, props))
    labels = '; '.join(_product_label(x) for x in items)
    _lighting_shape(member)
    light = member['lighting']
    extra = ''.join(f'; {s["role"]} {s["colour"].rstrip(".")}' for s in light['sources'][1:])
    return ('Photorealistic square 1:1 continuous scene. Exactly three bottles, once each, left to right: '
            f'{labels}. Images 1-3: their authentic originals; keep exact shape, cap, colours, each bottle\'s own '
            "printed logo, name, numbers. One shared surface, backdrop, perspective and light; "
            'no panels, dividers, borders, frames, montage or collage. '
            f'Decor props only, not ingredient/scent claims: {decor}. ' +
            f'Light: {light["light_setup"].replace("_", " ")}, key {light["sources"][0]["colour"].rstrip(".")}{extra}; '
            f'palette {", ".join(light["palette"])}: that one backdrop, surface, props only. '
            "Image 4: creative original's materials, atmosphere; adapt its layout, not its light. "
            'Whole bottles, caps included, within 20-65% height; quiet upper fifth, lower third. No other products, '
            'packaging, brands, added text.')


def compile_prompt(binding, member, inputs, identities=None, label_repair=False, scene_repair=None, props=None):
    """Deterministic scene prompt; fails rather than truncating. label_repair: the r145 repair wording (compact only);
    scene_repair: the r147-proposal continuous square scene (compact section label repairs only)."""
    profile = prompt_profile(binding)
    require(not label_repair or (profile in PROMPT_PROFILES and member['kind'] in ('persona', 'section')),
            'a label repair applies only to a compact persona or section member')
    require(scene_repair in (None, CONTINUOUS_SQUARE) and (scene_repair is None or label_repair),
            'a scene repair is the continuous square revision of a label repair')
    kind = member['kind']
    light = light_line(member)
    decor = '; '.join(d['text'] for d in member['decor'])
    headline = member['text_lines'][0]['text']
    items = member_items(binding, member)
    authentic = [x for x in inputs if x['kind'] in ('authentic_original', 'authentic_sheet')]
    tail = 'Final image: planning guide only; never render its lines. No added text, letters, numbers or logos.'
    decor_line = (f'Decorative objects only, never ingredients or scent claims: {decor}. ' if decor else '')
    # Only an exact sheet-quoted binding theme is named; an unthemed source row gets no seasonal word.
    theme = binding['scene_theme']['text'] + ' ' if binding.get('scene_theme') else ''
    if kind == 'cover':
        text = (f'Photorealistic 4:5 portrait {theme}scene for a carousel cover titled "{headline}". '
                'Show no perfume, bottle, packaging, product, person or brand. ' + decor_line + light +
                'First image: creative original for materials and atmosphere only, not its light; adapt its layout. '
                'Keep the visual focus inside the marked region and leave the marked lower region '
                'calm for a title added later. ' + tail)
    elif kind == 'view':
        require(view_profile(binding) in VIEW_PROFILES and isinstance(identities, dict),
                'a view member needs the marked handbag view profile and its verified identity')
        text = _view_prompt(binding, member, items[0], authentic, identities[items[0]['id']])
    elif scene_repair == CONTINUOUS_SQUARE:
        text = _continuous_square_prompt(member, items, authentic, props)
    elif profile in PROMPT_PROFILES:
        text = _compact_product_prompt(member, items, authentic, theme,
                                       label=label_repair or profile == COMPACT_LABEL_PROFILE)
    else:
        sheets = bool(authentic) and authentic[0]['kind'] == 'authentic_sheet'
        n = len(authentic)
        if kind == 'persona':
            subject = f'exactly one authentic perfume bottle: {_product_label(items[0])}'
            refs = ('The first image is a sheet of its authentic originals' if sheets else
                    'The first image is its authentic original' if n == 1 else
                    f'The first {n} images are its authentic originals')
        else:
            subject = ('exactly three authentic perfume bottles side by side, left to right: '
                       + '; '.join(_product_label(x) for x in items))
            refs = ("First three images: each bottle's authentic originals sheet, in order" if sheets
                    else 'First three images: their authentic originals, in order')
        text = (f'Photorealistic 4:5 portrait {theme}scene for "{headline}". Show {subject}. '
                f'{refs}, the only identity authority: keep exact shape, cap, colours and label. ' + decor_line + light +
                'Next image: creative original for materials and atmosphere only, not its light; adapt its layout. '
                'Keep every bottle whole in the marked product region; marked type regions stay calm. '
                'No other bottles, products, packaging or brands. ' + tail)
    require(len(text.split()) <= PROMPT_LIMIT, f'prompt exceeds {PROMPT_LIMIT} words for member ' + member['id'])
    return text


def _box(region, size):
    w, h = size
    return [round(region[0] * w), round(region[1] * h), round(region[2] * w), round(region[3] * h)]


def guide_bytes(kind):
    """Deterministic 4:5 planning guide: product region (white) and type regions (dark); no text."""
    from PIL import Image, ImageDraw
    require(kind in PRODUCT_REGION, 'unknown guide kind')
    im = Image.new('RGB', GUIDE_SIZE, (128, 128, 128))
    d = ImageDraw.Draw(im)
    product = _box(PRODUCT_REGION[kind], GUIDE_SIZE)
    d.rectangle(product, outline=(255, 255, 255), width=6)
    if kind == 'section':
        third = (product[2] - product[0]) / SECTION_ITEMS
        for k in range(1, SECTION_ITEMS):
            x = round(product[0] + k * third)
            d.line([x, product[1], x, product[3]], fill=(255, 255, 255), width=3)
    for region in TYPE_REGIONS[kind]:
        d.rectangle(_box(region, GUIDE_SIZE), outline=(32, 32, 32), width=6)
    out = io.BytesIO()
    im.save(out, format='PNG', optimize=False)
    return out.getvalue()


def write_guide(path, kind):
    path = Path(path)
    data = guide_bytes(kind)
    if path.exists():
        require(path.read_bytes() == data, 'existing guide differs from the deterministic guide')
    else:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
    return {'sha256': hashlib.sha256(data).hexdigest()}


def sheet_bytes(root, originals):
    """Lossless sheet: each original's decoded RGBA pixels copied unchanged, its exact ICC profile kept.

    Reuses input_sheets' r120 decoding (exact bytes, single frame, supported modes, no EXIF rotation) and its
    profile-preserving PNG writer. One sheet carries one profile: originals with different ICC profiles (or a
    profile beside none) are never converted onto a shared sheet; preparation fails honestly instead.
    Returns (png_bytes, rectangles, icc_sha256 or None).
    """
    import input_sheets
    from PIL import Image
    images, profiles, modes = [], [], []
    for original in originals:
        mode, icc, image = input_sheets._decode(pin(root, original, 'authentic original'), original['sha256'])
        images.append(image)
        profiles.append(icc or None)
        modes.append(mode)
    input_sheets.require_rgba_sheet_profile(modes, profiles)
    require(len(set(profiles)) == 1, 'authentic originals of one item carry different ICC colour profiles; a lossless '
                                     'sheet never converts colour, so they cannot share one sheet')
    icc = profiles[0]
    icc_sha = hashlib.sha256(icc).hexdigest() if icc else None
    m, g = SHEET_LAYOUT['margin'], SHEET_LAYOUT['gap']
    width = sum(im.width for im in images) + g * (len(images) - 1) + 2 * m
    height = max(im.height for im in images) + 2 * m
    canvas = Image.new('RGBA', (width, height), SHEET_LAYOUT['background'])
    rectangles, x = [], m
    for original, im in zip(originals, images):
        canvas.paste(im, (x, m))  # no mask: pixels and alpha copied unchanged
        rectangles.append({'sha256': original['sha256'], 'box': [x, m, x + im.width, m + im.height],
                           'icc_sha256': icc_sha})
        x += im.width + g
    data = input_sheets._png(canvas, icc)
    with Image.open(io.BytesIO(data)) as written:  # verify the encoded sheet, not only the in-memory canvas
        written.load()
        require((written.info.get('icc_profile') or None) == icc, 'sheet ICC profile differs from its originals')
        decoded = written.convert('RGBA')
    for rect, im in zip(rectangles, images):
        require(decoded.crop(tuple(rect['box'])).tobytes() == im.tobytes(), 'sheet rectangle is not lossless')
    return data, rectangles, icc_sha


def _authentic_inputs(root, items, identities, member_dir):
    """Direct originals when at most three; otherwise one lossless sheet per item. Returns (entries, writes)."""
    total = sum(len(identities[x['id']]['originals']) for x in items)
    if total <= MAX_DIRECT:
        return [{'kind': 'authentic_original', 'item': x['id'], **o} for x in items
                for o in identities[x['id']]['originals']], {}
    require(len(items) <= MAX_DIRECT, 'authentic originals cannot fit three lossless sheets; never dropped')
    entries, writes = [], {}
    for x in items:
        data, rectangles, icc_sha = sheet_bytes(root, identities[x['id']]['originals'])
        rel = member_dir + '/sheet-' + x['id'] + '.png'
        entries.append({'kind': 'authentic_sheet', 'revision': SHEET_REVISION, 'item': x['id'], 'path': rel,
                        'sha256': hashlib.sha256(data).hexdigest(), 'icc_sha256': icc_sha, 'rectangles': rectangles})
        writes[rel] = data
    return entries, writes


def _check_inputs(root, creative, guide, kind, selection, inventory, *, fresh=False):
    """Exact pins always. fresh (new preparation and unattempted dispatch, never replay of an existing chain): the
    inventory must also pass r83 as a whole - complete recursive listing, 24-hour freshness, the active workflow run
    and a visual review of every file in that run."""
    pin(root, creative, 'creative original')
    if guide is not None:  # the r147-proposal continuous square scene sends no guide
        require(pin(root, guide, 'guide').read_bytes() == guide_bytes(kind),
                'guide differs from the deterministic regeneration')
    m = json.loads(pin(root, selection, 'selection manifest').read_text())
    snapshot = pin(root, inventory, 'r83 inventory')
    inv = json.loads(snapshot.read_text())
    if fresh:
        from drive_reference_review import validate_active_run_inventory
        validate_active_run_inventory(inv, snapshot, root)
    selected = m.get('selected') if isinstance(m, dict) else None
    require(isinstance(m, dict) and m.get('revision') == 'inspiration-selection-r1' and isinstance(selected, dict)
            and selected.get('original_sha256') == creative['sha256'],
            'selection manifest must select exactly this creative original')
    reviews = inv.get('visual_reviews') if isinstance(inv, dict) else None
    require(isinstance(reviews, list) and any(isinstance(r, dict) and r.get('file_id') == selected.get('file_id')
                                              and r.get('sha256') == creative['sha256'] for r in reviews),
            'creative original is not a visually reviewed inventory file')


def _repair_fields(repair):
    """r145: None for an ordinary first try; otherwise the marker, the authority-excluded identity and the authority."""
    if repair is None:
        return {}
    import first_try_generation as ftg
    require(isinstance(repair, dict) and set(repair) in ({'authority'}, {'authority', 'scene', 'props'})
            and (repair['authority'] is None or _pin_shape(repair['authority']))
            and repair.get('scene', CONTINUOUS_SQUARE) == CONTINUOUS_SQUARE,
            'a label repair needs exactly {authority: pin or null} (plus scene and props for the continuous square)')
    return {LABEL_REPAIR_KEY: LABEL_REPAIR, ftg.IDENTITY_FIELD: ftg.IDENTITY_REVISION,
            **({SCENE_REPAIR_KEY: CONTINUOUS_SQUARE, SCENE_PROPS_KEY: list(repair['props'])} if 'scene' in repair else {}),
            **({AUTHORITY_KEY: dict(repair['authority'])} if repair['authority'] else {})}


def request_identity(body):
    """Request id: the canonical body digest; a marked additional generation hashes it without its own authority pin
    (first_try_generation authority-excluded-request-id-r1), so that authority can name the exact id."""
    import first_try_generation as ftg
    if ftg.IDENTITY_FIELD in body:
        require(body[ftg.IDENTITY_FIELD] == ftg.IDENTITY_REVISION and body.get(LABEL_REPAIR_KEY) == LABEL_REPAIR,
                'unsupported carousel additional generation identity')
        return digest({k: v for k, v in body.items() if k != AUTHORITY_KEY})
    require(LABEL_REPAIR_KEY not in body and AUTHORITY_KEY not in body, 'a carousel repair needs its request identity')
    return digest(body)


def _request_body(job_id, cd, member, identities, authentic, creative, guide, selection, inventory, member_dir,
                  repair=None, continuity=None):
    b = cd['binding']
    scene = (repair or {}).get('scene')
    require((guide is None) == (scene == CONTINUOUS_SQUARE), 'only the continuous square scene sends no guide')
    inputs = [*authentic, {'kind': 'creative_original', **creative}, *([{'kind': 'guide', **guide}] if guide else [])]
    require(len(inputs) <= MAX_INPUTS, 'more than five model inputs; never dropped or truncated')
    return {'revision': REVISION, 'first_try_workflow_revision': FIRST_TRY, 'job': job_id,
            'role': scene_role(member['index']), 'member_id': member['id'], 'member_index': member['index'],
            'member_kind': member['kind'], 'member_dir': member_dir, 'binding_sha256': cd['binding_sha256'],
            **{k: b[k] for k in SOURCE_FIELDS}, 'instruction_receipt_sha256': b['instruction_receipt']['sha256'],
            'prompt': compile_prompt(b, member, inputs, identities, label_repair=repair is not None,
                                     scene_repair=scene, props=(repair or {}).get('props')),
            'guide_revision': GUIDE_REVISION if guide else None,
            'lighting_choice_revision': LIGHTING, 'lighting': json.loads(canonical(member['lighting'])),
            'identities': identities, 'inputs': inputs,
            'creative_sha256': creative['sha256'], 'guide_sha256': guide['sha256'] if guide else None,
            'selection_manifest': dict(selection), 'selection_manifest_sha256': selection['sha256'],
            'inventory': dict(inventory), 'inventory_sha256': inventory['sha256'], 'automatic_retry': False,
            # Only a marked binding adds the key; unmarked bodies and request ids stay byte-identical.
            **({PROMPT_PROFILE_KEY: prompt_profile(b)} if prompt_profile(b) else {}),
            # r142: only a marked view binding adds these keys; every other body stays byte-identical.
            **({VIEW_PROFILE_KEY: view_profile(b), 'view': member['view']['kind']} if view_profile(b) else {}),
            # r145: only a label repair adds these keys; first tries stay byte-identical.
            **_repair_fields(repair),
            # r147 proposal: only a request prepared after an adopted row movement pins the verified source continuity.
            **({'source_continuity': json.loads(canonical(continuity))} if continuity else {})}


def _rel_dir(root, folder):
    folder = Path(folder).resolve()
    require(folder.is_relative_to(Path(root).resolve() / 'outputs'), 'carousel work stays under outputs/')
    return str(folder.relative_to(Path(root).resolve()))


def prepare(root, job_id, member_id, *, creative, guide, selection_manifest, inventory, out_dir=None,
            label_repair=None):
    """Idempotent per member: identical inputs return the same request; other inputs for this member fail.

    Writes only the immutable request file (and its lossless sheets). Never touches the attempt registry.
    label_repair (AGENTS r145): {'authority': None} only computes and returns the repair request id, writing nothing;
    {'authority': pin} validates root's exact one-request authority for that id and writes the repair request beside
    the member's earlier request(s). At most one repair request per member folder.
    label_repair may add scene: CONTINUOUS_SQUARE and props (exact decor-quote fragments; r147 proposal), with
    guide=None.
    """
    from production_scope import require_carousel
    cd = require_carousel(root, job_id, purpose='carousel scene preparation', generation=True)
    continuity = cd.get('source_continuity')
    require(continuity is None or label_repair is not None,
            'after a row movement only an explicitly authorized additional generation may be prepared')
    member = member_of(cd['binding'], member_id)
    items = member_items(cd['binding'], member)
    identities = _member_identities(root, cd['binding'], member)
    _check_inputs(root, creative, guide, member['kind'], selection_manifest, inventory, fresh=True)
    folder = (Path(out_dir) if out_dir else Path(root) / 'outputs/source-carousel' / job_id) / member_id
    member_dir = _rel_dir(root, folder)
    authentic, writes = _authentic_inputs(root, items, identities, member_dir)
    body = _request_body(job_id, cd, member, identities, authentic, creative, guide, selection_manifest, inventory,
                         member_dir, repair=label_repair, continuity=continuity)
    request_id = request_identity(body)
    if label_repair is not None and label_repair['authority'] is None:
        return {'request_id': request_id, 'member_id': member_id, 'role': body['role'], 'written': False}
    path = folder / f'request-{request_id}.json'
    data = canonical({'request_id': request_id, 'body': body})
    others = [p for p in folder.glob('request-*.json') if p != path] if folder.is_dir() else []
    if label_repair is None:
        require(not others, 'carousel member request already prepared with other inputs: ' + member_id)
    else:
        require(not any(LABEL_REPAIR_KEY in read_request(p)[1] for p in others),
                'a label repair request is already prepared for member: ' + member_id)
        import first_try_generation
        first_try_generation.require_new(body, root, request_id, preparing=True)
    for rel, sheet in writes.items():
        target = Path(root) / rel
        if target.exists():
            require(target.read_bytes() == sheet, 'existing lossless sheet differs: ' + rel)
        else:
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(sheet)
    if path.exists():
        require(path.read_bytes() == data, 'prepared request bytes changed')
    else:
        folder.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
    return {'request_id': request_id, 'path': str(path), 'sha256': hashlib.sha256(data).hexdigest(),
            'member_id': member_id, 'role': body['role']}


def read_request(path):
    data = Path(path).read_bytes()
    d = json.loads(data)
    require(isinstance(d, dict) and set(d) == {'request_id', 'body'} and isinstance(d['body'], dict),
            'carousel request shape differs')
    require(d['request_id'] == request_identity(d['body']) and data == canonical(d), 'request edited after preparation')
    body = d['body']
    require(isinstance(body.get('role'), str) and body['role'].startswith(SCENE_PREFIX)
            and body['role'] not in ORDINARY_ROLES and body.get('revision') == REVISION,
            'only a carousel-scene role is accepted')
    require(isinstance(body.get('job'), str) and '##' not in body['job'], 'exact carousel job required')
    return d['request_id'], body


def _rederive(root, body, cd, *, fresh=False):
    """Re-verify identities, re-pin every input and re-derive the whole body from the live binding."""
    member = member_of(cd['binding'], body.get('member_id'))
    require(body.get('role') == scene_role(member['index']), 'scene role differs from the member index')
    items = member_items(cd['binding'], member)
    identities = _member_identities(root, cd['binding'], member)
    inputs = body.get('inputs')
    scene = body.get(SCENE_REPAIR_KEY)
    tail = ['creative_original'] if scene == CONTINUOUS_SQUARE else ['creative_original', 'guide']
    require(isinstance(inputs, list) and len(inputs) >= len(tail) and all(isinstance(x, dict) for x in inputs)
            and [x.get('kind') for x in inputs[-len(tail):]] == tail,
            'authentic originals first, the creative original next and the guide last (no guide: continuous square)')
    creative = {k: inputs[-len(tail)].get(k) for k in ('path', 'sha256')}
    guide = {k: inputs[-1].get(k) for k in ('path', 'sha256')} if len(tail) == 2 else None
    selection, inventory = body.get('selection_manifest'), body.get('inventory')
    require(_pin_shape(selection) and _pin_shape(inventory), 'selection manifest and inventory need exact pins')
    _check_inputs(root, creative, guide, member['kind'], selection, inventory, fresh=fresh)
    member_dir = body.get('member_dir')
    require(isinstance(member_dir, str) and member_dir.startswith('outputs/') and '..' not in member_dir.split('/'),
            'member directory pin differs')
    authentic, writes = _authentic_inputs(root, items, identities, member_dir)
    for rel, data in writes.items():
        p = Path(root) / rel
        require(not p.is_symlink() and p.is_file() and p.read_bytes() == data, 'lossless sheet missing or changed: ' + rel)
    if fresh:  # generation: the continuity require_carousel derived from the live source now
        continuity = cd.get('source_continuity')
        require(continuity is None or LABEL_REPAIR_KEY in body,
                'after a row movement only an explicitly authorized additional generation may be dispatched')
    else:  # replay: the executed request's own continuity, re-proved from the enrolled hops
        continuity = body.get('source_continuity')
        if continuity is not None:
            from production_scope import validate_carousel_continuity
            validate_carousel_continuity(root, body['job'], cd['binding'], continuity)
    repair = ({'authority': body.get(AUTHORITY_KEY),
               **({'scene': scene, 'props': body.get(SCENE_PROPS_KEY)} if SCENE_REPAIR_KEY in body else {})}
              if LABEL_REPAIR_KEY in body else None)
    require(body == _request_body(body['job'], cd, member, identities, authentic, creative, guide, selection,
                                  inventory, member_dir, repair=repair, continuity=continuity),
            'request no longer re-derives from the current binding, identities and inputs')
    return {'member': member, 'identities': identities, 'authentic': authentic, 'creative': creative,
            'guide': guide, 'selection_manifest': dict(selection), 'inventory': dict(inventory)}


def _live(root, body, purpose, generation=False):
    from production_scope import require_carousel
    cd = require_carousel(root, body['job'], purpose=purpose, generation=generation)
    require(body['binding_sha256'] == cd['binding_sha256'], 'live carousel binding changed since preparation')
    b = cd['binding']
    for field in SOURCE_FIELDS:
        require(body.get(field) == b[field] == cd['live_row'].get(field), 'source ' + field + ' changed')
    require(body.get('instruction_receipt_sha256') == b['instruction_receipt']['sha256'], 'instruction receipt changed')
    return cd


def _registered_authority(root, body, request_id):
    """r145: the id excludes the authority pin, so an edited body could carry another valid authority for the same id.
    Root's one registered row for this request pins the exact authority; dispatch requires that same pin."""
    registry = json.loads((Path(root) / 'data/state/first-try-generation-attempts.json').read_text())
    rows = [a for a in registry.get('attempts', []) if a.get('job') == body['job'] and a.get('role') == body['role']
            and a.get('request_id') == request_id]
    require(len(rows) == 1 and rows[0].get('authority') == body.get(AUTHORITY_KEY),
            'the registered repair attempt must pin exactly this request\'s authority')


def preflight_dispatch(root, request_path):
    """Read-only, immediately before root's registered dispatch; nothing is written."""
    request_id, body = read_request(request_path)
    cd = _live(root, body, 'carousel dispatch', generation=True)
    pins = _rederive(root, body, cd, fresh=True)  # unattempted dispatch: r83 again
    import first_try_generation
    first_try_generation.require_new(body, root, request_id)
    if LABEL_REPAIR_KEY in body:
        _registered_authority(root, body, request_id)
    return {'request_id': request_id, 'role': body['role'], 'member_id': body['member_id'],
            'binding_sha256': cd['binding_sha256'], 'automatic_retry': False,
            'input_hashes': [x['sha256'] for x in body['inputs']],
            'identities': {k: v['review']['sha256'] for k, v in pins['identities'].items()}}


# ---------------------------------------------------------------- chain, render, delivery member

def bind(root, request_path, master_path, *, attestation):
    """Immutable chain from the exact request to the actual master; written once."""
    require(isinstance(attestation, str) and len(attestation.strip()) >= 20, 'worker attestation required')
    root = Path(root)
    request_path = Path(request_path).resolve()
    master_path = Path(master_path).resolve()
    request_id, body = read_request(request_path)
    if body.get(VIEW_PROFILE_KEY) in VIEW_PROFILES:  # r142/r144: checked before the chain is written
        refuse_print_marked(root, sha_file(master_path))
    from PIL import Image
    with Image.open(master_path) as im:
        im.load()
        size = list(im.size)
    if companion_required(body['job'], body):
        # Re-authenticate source, grant, identity and every input immediately before recording the chain. This is
        # replay of an executed request: no new-generation freshness or attempt check is appropriate here.
        cd = _live(root, body, 'carousel binding')
        _rederive(root, body, cd)
    chain = {'revision': CHAIN_REVISION, 'job': body['job'], 'role': body['role'], 'member_id': body['member_id'],
             'request_id': request_id, 'binding_sha256': body['binding_sha256'],
             'request': {'path': str(request_path.relative_to(root)), 'sha256': sha_file(request_path)},
             'master': {'path': str(master_path.relative_to(root)), 'sha256': sha_file(master_path), 'size': size},
             'attestation': attestation.strip()}
    path = request_path.parent / f'chain-{request_id}.json'
    data = canonical(chain)
    if path.exists():
        require(path.read_bytes() == data, 'carousel chain already bound to another master')
    else:
        path.write_bytes(data)
    return {'path': str(path.relative_to(root)), 'sha256': hashlib.sha256(data).hexdigest()}


def verify_chain(chain_descriptor, *, root, expected_master_sha256):
    """Fully re-derive the immutable request body from the live binding and exact identity/input pins."""
    chain = json.loads(pin(root, chain_descriptor, 'carousel chain').read_text())
    require(isinstance(chain, dict) and chain.get('revision') == CHAIN_REVISION, 'carousel chain revision differs')
    request = pin(root, chain['request'], 'carousel request')
    request_id, body = read_request(request)
    require(chain['request_id'] == request_id and chain['job'] == body['job'] and chain['role'] == body['role']
            and chain['member_id'] == body['member_id'] and chain['binding_sha256'] == body['binding_sha256'],
            'chain differs from its request')
    master = chain.get('master') or {}
    require(master.get('sha256') == expected_master_sha256, 'chain master differs')
    pin(root, {'path': master['path'], 'sha256': master['sha256']}, 'carousel master')
    cd = _live(root, body, 'carousel chain verification')
    if view_profile(cd['binding']):  # r142: render, enrollment and every delivery gate pass here; a later marker holds
        refuse_print_marked(root, master['sha256'])
    pins = _rederive(root, body, cd)
    return {'job': body['job'], 'role': body['role'], 'member_id': body['member_id'], 'request_id': request_id,
            'binding_sha256': cd['binding_sha256'], 'master_sha256': master['sha256'], 'master_path': master['path'],
            'binding': cd['binding'], 'member': pins['member'], 'request': dict(chain['request']),
            'inputs': [dict(x) for x in body['inputs']], 'identities': pins['identities']}


def _wrap(draw, text, font, width):
    lines, current = [], ''
    for word in text.split(' '):
        trial = (current + ' ' + word).strip()
        if draw.textlength(trial, font=font) <= width:
            current = trial
            continue
        if not current or draw.textlength(word, font=font) > width:
            return None
        lines.append(current)
        current = word
    return lines + [current]


def _step(font):
    return round(font.size * 1.18)


def _force_wrap(draw, text, font, width):
    """Floor-size fallback: every word kept whole, an over-wide word on its own line; nothing is dropped."""
    lines, current = [], ''
    for word in text.split(' '):
        trial = (current + ' ' + word).strip()
        if current and draw.textlength(trial, font=font) > width:
            lines.append(current)
            current = word
        else:
            current = trial
    return lines + [current]


def _fit(draw, text, path, serif, width, height, start, floor, max_lines):
    """Largest size from `start` (never below floor) fitting width, height and max_lines.

    Returns (font, size, lines, overflow). When even the floor cannot fit, the complete text is still set at
    the floor size and overflow is reported as an advisory: no truncation, no smaller unreadable type, no hold.
    """
    size = start
    while size >= floor:
        font = _font(path, size, serif)
        lines = _wrap(draw, text, font, width)
        if lines is not None and len(lines) <= max_lines and len(lines) * _step(font) <= height:
            return font, size, lines, False
        size *= .94
    font = _font(path, floor, serif)
    return font, floor, _force_wrap(draw, text, font, width), True


def crop_geometry(native):
    """Genuine edge-to-edge crop of any decodable ratio: the largest centred exact-4:5 box, scaled uniformly.

    No padding, stretching or invented pixels. The primary object's bounds are not measured here, so an intact
    product is never claimed; trimming and upscaling are recorded as advisories (r113 first-try delivery).
    """
    w, h = (int(v) for v in native)
    k = min(w // 4, h // 5)
    require(k >= 1, 'source too small for a genuine 4:5 crop')
    cw, ch = 4 * k, 5 * k
    x, y = (w - cw) // 2, (h - ch) // 2
    return {'fit': 'crop', 'method': CROP_REVISION, 'source_size': [w, h], 'crop_box_pixels': [x, y, x + cw, y + ch],
            'native_content_size': [cw, ch], 'scaled_content_size': list(SIZE), 'output_size': list(SIZE),
            'offset': [0, 0], 'scale': SIZE[0] / cw, 'upscaled': SIZE[0] > cw,
            'trimmed_pixels': {'left': x, 'top': y, 'right': w - x - cw, 'bottom': h - y - ch},
            'layout_review_required': False, 'primary_object_bounds': None,
            'primary_bounds_status': 'unmeasured_advisory_intact_product_not_claimed'}


def _draw_block(draw, lines, font, box, y, fill):
    """Centered lines from y; returns bounds."""
    top = y
    step = _step(font)
    for line in lines:
        x = box[0] + (box[2] - box[0] - draw.textlength(line, font=font)) / 2
        draw.text((x, y), line, font=font, fill=fill)
        y += step
    return [box[0], top, box[2], y]


def render(root, job_id, chain_descriptor, out_dir, panel_theme=None):
    """Deterministic 1080x1350 slide: full-frame crop, sheet-quoted lines, authentic brand and Belle House logos.

    panel_theme: optional pin of a root-adopted source-carousel-panel-theme-b-r1 record; the slide then gets the
    approved adaptive B cards (carousel_panel_theme). Without it this function is unchanged.
    """
    if panel_theme is not None:
        import carousel_panel_theme
        return carousel_panel_theme.render_adaptive(root, job_id, chain_descriptor, out_dir, panel_theme)
    from PIL import Image, ImageDraw, ImageOps, ImageStat
    import brand_logos
    import export_media
    import fixed_logo_slots
    root = Path(root)
    chain = json.loads(pin(root, chain_descriptor, 'carousel chain').read_text())
    verified = verify_chain(chain_descriptor, root=root, expected_master_sha256=chain['master']['sha256'])
    require(verified['job'] == job_id, 'chain belongs to another job')
    member, binding = verified['member'], verified['binding']
    kind, (W, H) = member['kind'], SIZE
    out_dir = Path(out_dir)
    output = out_dir / f"{member['index']:02d}-{member['slug']}-{PROFILE}.png"
    receipt_path = out_dir / 'render-receipt.json'
    require(not output.exists() and not receipt_path.exists(), 'render output is written to a fresh path only')
    master = root / verified['master_path']
    with Image.open(master) as im:
        im.load()  # undecodable media fails here, honestly
        native = ImageOps.exif_transpose(im).size  # measured as image_crop_frame crops it: after EXIF orientation
    g = crop_geometry(native)
    export_media.require_full_frame(g, native, 'image')  # shared no-padding/no-stretch/inside-source check
    canvas = export_media.image_crop_frame(master, g)
    require(canvas.size == SIZE, 'carousel export must be exactly 1080x1350')
    defects = []
    trimmed = g['trimmed_pixels']
    if max(trimmed['left'] + trimmed['right'], trimmed['top'] + trimmed['bottom']) > 4:
        defects.append('source_not_4x5_centered_genuine_crop_primary_bounds_unmeasured')
    if g['upscaled']:
        defects.append('source_crop_upscaled_to_1080x1350')
    regions = [_box(r, SIZE) for r in TYPE_REGIONS[kind]]
    luminance = sum(ImageStat.Stat(canvas.convert('L').crop(tuple(r))).mean[0] for r in regions) / len(regions)
    ink = 'white' if luminance < 128 else 'black'
    fill = (255, 255, 255, 255) if ink == 'white' else (0, 0, 0, 255)
    serif_path, serif_pin = _font_pin(root, SERIF)
    sans_path, sans_pin = _font_pin(root, SANS)
    draw = ImageDraw.Draw(canvas)
    items = member_items(binding, member)
    lines = {x['role']: x for x in member['text_lines'] if x['role'] != 'item'}
    placed, brands, boxes = [], [], [list(r) for r in regions]

    def text(line, box, y, serif, kind_of_type, max_lines, display=None, extra=None):
        start, floor = TYPE[kind_of_type]
        shown = display if display is not None else line['text']
        font, size, wrapped, overflow = _fit(draw, shown, serif_path if serif else sans_path, serif,
                                             box[2] - box[0], box[3] - y, H * start, H * floor, max_lines)
        bounds = _draw_block(draw, wrapped, font, box, y, fill)
        if overflow or bounds[3] > box[3]:
            defects.append(f"text_overflows_region_at_floor:{line['role']}:{line['text']}")
        if bounds[3] > H:
            defects.append(f"text_extends_past_canvas:{line['role']}:{line['text']}")
        placed.append({'role': line['role'], 'text': line['text'], 'basis': line['basis'], 'display_text': shown,
                       **(extra or {}), 'lines': wrapped, 'bounds': bounds, 'font_size': round(size, 2),
                       'mobile_px_at_360': round(size * MOBILE_WIDTH / W, 2)})
        return bounds[3]

    def logo(brand, box, y, height):
        receipt = brand_logos.paste(canvas, brand, (box[0], y, box[2] - box[0], round(H * height)), ink, root,
                                    align='center')
        brands.append({k: receipt[k] for k in ('id', 'brand', 'sha256', 'path', 'variant', 'bounds')})
        return receipt['bounds'][3]

    def product_block(item, line, box, y):
        """Hierarchy: authentic brand logo, product name (serif), optional sourced subtitle (sans, smaller)."""
        names = brand_names(root, item['brand'])
        rest, prefix = strip_brand_prefix(line['text'], names)
        if prefix is None and any(_norm(n) in _norm(line['text']) for n in names):
            defects.append('item_name_contains_brand_not_as_exact_prefix_retained:' + item['id'])
        y = logo(item['brand'], box, y, LOGO[kind]) + round(H * .012)
        y = text(line, box, y, True, 'name', 3, display=rest if prefix else line['text'],
                 extra={'brand_prefix_removed': prefix}) + round(H * .006)
        subtitle = verified['identities'][item['id']]['subtitle']
        if subtitle and _norm(subtitle) not in _norm(rest or line['text']):
            text({'role': 'subtitle', 'text': subtitle,
                  'basis': {'kind': 'review_subtitle', 'review_sha256': item['identity']['review']['sha256']}},
                 box, y, False, 'subtitle', 2)

    if kind == 'cover':
        box = regions[0]
        text(lines['title'], box, box[1], True, 'title', 3)
    elif kind == 'persona':
        box = regions[0]
        y = text(lines['persona'], box, box[1], True, 'persona', 2) + round(H * .012)
        product_block(items[0], next(x for x in member['text_lines'] if x['role'] == 'item'), box, y)
    elif kind == 'view':  # r142: authentic brand logo and the sheet product name, both scripted; never a CTA
        box = regions[0]
        product_block(items[0], next(x for x in member['text_lines'] if x['role'] == 'item'), box, box[1])
    else:
        top, bottom = regions
        text(lines['section'], top, top[1], True, 'section', 2)
        width = (bottom[2] - bottom[0]) / SECTION_ITEMS
        item_lines = [x for x in member['text_lines'] if x['role'] == 'item']
        for k, (item, line) in enumerate(zip(items, item_lines)):
            column = [round(bottom[0] + k * width) + 6, bottom[1], round(bottom[0] + (k + 1) * width) - 6, bottom[3]]
            product_block(item, line, column, column[1])
    product = _box(PRODUCT_REGION[kind], SIZE)
    mark_rel = BELLE_HOUSE[ink]
    with Image.open(root / mark_rel) as m:
        mark = m.convert('RGBA')
    background = canvas.copy()
    layer, logo_slot = fixed_logo_slots.select_photo_logo(
        background, mark, PROFILE, color='#ffffff' if ink == 'white' else '#000000',
        exclusion_boxes=[*boxes, product, *[b['bounds'] for b in brands]])
    canvas.alpha_composite(layer)
    out_dir.mkdir(parents=True, exist_ok=True)
    canvas.convert('RGB').save(output, format='PNG')
    if logo_slot['status'] != 'screen_passed_pending_visual_qa':
        defects.append('belle_house_logo_best_fixed_slot_needs_rework')
    receipt = {'revision': RENDER_REVISION, 'job': job_id, 'member_id': member['id'], 'member_index': member['index'],
               'binding_sha256': verified['binding_sha256'], 'chain': dict(chain_descriptor),
               'master_sha256': verified['master_sha256'], 'request': verified['request'], 'inputs': verified['inputs'],
               'native_size': list(native), 'geometry': g,
               'output': {'path': str(output.relative_to(root)), 'size': list(SIZE)},
               'output_sha256': sha_file(output), 'ink': ink, 'type_regions': boxes,
               'type_region_mean_luminance': round(luminance, 3), 'display_revision': DISPLAY_REVISION,
               'lines': placed, 'mobile_min_px_at_360': min(x['mobile_px_at_360'] for x in placed),
               'logos': {'brands': brands, 'belle_house': {'path': mark_rel, 'sha256': sha_file(root / mark_rel),
                                                            'slot': logo_slot}},
               'fonts': [serif_pin, sans_pin], 'quality_pass_claimed': False, 'known_defects': defects,
               'visual_review_required': True}
    receipt_path.write_bytes(canonical(receipt))
    return {'path': str(receipt_path.relative_to(root)), 'sha256': sha_file(receipt_path)}


def view_qa_defects(root, job_id, member, receipt, descriptor):
    """r142 (r113): known defects from this slide's optional independent visual QA; never a delivery hold.

    No record: the slide stays deliverable as unreviewed (VIEW_QA_MISSING). A supplied record must be the complete,
    independent record of this exact slide and master (provenance, not visual success). Its verdicts are recorded
    truthfully: failed identity, wrong view, people, invented parts or an incomplete inspection become known defects,
    with quality_pass_claimed false, and nothing is retried automatically. Names are a procedural attestation.
    """
    if descriptor is None:
        return [VIEW_QA_MISSING]
    qa = json.loads(pin(root, descriptor, 'view visual QA').read_text())
    require(isinstance(qa, dict) and set(qa) == VIEW_QA_KEYS and qa['revision'] == VIEW_QA_REVISION,
            'view visual QA needs exactly the ' + VIEW_QA_REVISION + ' fields')
    require(qa['job'] == job_id and qa['member_id'] == member['id'] and qa['view'] == member['view']['kind']
            and qa['output'] == {'path': receipt['output']['path'], 'sha256': receipt['output_sha256']}
            and qa['master_sha256'] == receipt['master_sha256'],
            'view visual QA is not pinned to this exact slide and master: ' + member['id'])
    require(_text(qa['reviewer']) and _text(qa['creator']) and _norm(qa['reviewer']) != _norm(qa['creator'])
            and _text(qa['reviewed_at']), 'view visual QA needs a reviewer other than the creator')
    inspected = qa['inspected']
    require(isinstance(inspected, dict) and set(inspected) == {'native', 'mobile_360'}
            and all(type(v) is bool for v in inspected.values()), 'view visual QA inspected fields differ')
    require(qa['identity'] in ('passed', 'failed')
            and all(type(qa[k]) is bool for k in ('view_matches', 'people_present', 'invented_parts')),
            'view visual QA verdict fields differ')
    require(isinstance(qa['findings'], list) and all(_text(f) for f in qa['findings']), 'findings must be trimmed lines')
    verdicts = [('identity_failed', qa['identity'] != 'passed'), ('view_mismatch', not qa['view_matches']),
                ('people_present', qa['people_present']), ('invented_parts', qa['invented_parts']),
                ('native_not_inspected', not inspected['native']),
                ('mobile_360_not_inspected', not inspected['mobile_360'])]
    return ['visual_qa_failed:' + name for name, hit in verdicts if hit] + ['visual_qa:' + f for f in qa['findings']]


def export_profile(receipt):
    """The actual output profile, from the receipt's pinned panel-theme revision, never from the asset's own claim."""
    import carousel_panel_theme
    pt = receipt.get('panel_theme') if isinstance(receipt, dict) else None
    output = (receipt.get('output') or {}) if isinstance(receipt, dict) else {}
    if isinstance(pt, dict) and pt.get('revision') in carousel_panel_theme.SQUARE_THEME_REVISIONS:  # r3, r4 (uniform)
        require(receipt.get('export_profile') == SQUARE_PROFILE and output.get('size') == list(SQUARE_EXPORT_SIZE),
                'square receipt must record carousel-1x1 at 1080x1080')
        return SQUARE_PROFILE
    require(receipt.get('export_profile', PROFILE) == PROFILE and output.get('size', list(SIZE)) == list(SIZE),
            'a non-square receipt stays carousel-4x5 at 1080x1350')
    return PROFILE


def _output_size(path):
    from PIL import Image
    with Image.open(path) as im:
        return list(im.size)


def member_record(root, job_id, receipt_descriptor, *, asset_id, visual_qa=None):
    """Exact first-try manifest member for root enrollment; verify_member accepts only this shape."""
    receipt = json.loads(pin(root, receipt_descriptor, 'render receipt').read_text())
    chain = json.loads(pin(root, receipt['chain'], 'carousel chain').read_text())
    out = pin(root, {'path': receipt['output']['path'], 'sha256': receipt['output_sha256']}, 'carousel output')
    from production_scope import require_carousel
    binding = require_carousel(root, job_id, purpose='carousel enrollment')['binding']
    member = member_of(binding, receipt['member_id'])
    views = view_profile(binding)
    require(views or visual_qa is None, 'only a view member carries visual QA')
    if views:
        refuse_print_marked(root, chain['master']['sha256'])
    advisory = view_qa_defects(root, job_id, member, receipt, visual_qa) if views else []
    return {'job': job_id, 'asset_id': asset_id, 'slot': slot(member['index']), 'role': role(member['index']),
            'export_profile': export_profile(receipt), 'member_id': member['id'], 'member_index': member['index'],
            'slug': member['slug'], 'path': receipt['output']['path'], 'sha256': receipt['output_sha256'],
            'bytes': out.stat().st_size,
            'source': {'path': chain['master']['path'], 'sha256': chain['master']['sha256']},
            'quality_pass_claimed': False, 'known_defects': list(receipt['known_defects']) + advisory,
            MARKER: {'revision': REVISION, 'binding_sha256': receipt['binding_sha256'], 'member_id': member['id'],
                     'render_receipt': dict(receipt_descriptor), 'carousel_chain': dict(receipt['chain']),
                     **({'visual_qa': dict(visual_qa)} if visual_qa is not None else {})}}


def expected_brand_logos(root, items):
    """Ordered (id, canonical brand) of each item's one verified registry entry, as render's paste resolved it.

    Uses only the existing brand_logos.resolve (its declared aliases included); a missing or ambiguous entry fails.
    """
    import brand_logos
    expected = []
    for item in items:
        try:
            entry = brand_logos.resolve(item['brand'], root)
        except ValueError as error:
            require(False, 'rendered brand logo has no single verified registry entry: ' + str(error))
        expected.append((entry['id'], entry['brand']))
    return expected


def verify_member(root, job_id, member):
    """Exact manifest member re-verification shared by asset, plan, write, authority and recovery."""
    require(isinstance(member, dict), 'carousel member required')
    present = [k for k in FORBIDDEN_MEMBER_KEYS if k in member]
    require(not present, 'carousel member must not carry ' + ', '.join(present))
    marker = member.get(MARKER)
    require(isinstance(marker, dict) and set(marker) - {'visual_qa'} == {'revision', 'binding_sha256', 'member_id',
                                                                         'render_receipt', 'carousel_chain'}
            and marker['revision'] == REVISION, 'source_carousel provenance required')
    from production_scope import require_carousel
    cd = require_carousel(root, job_id, purpose='carousel delivery')
    views = view_profile(cd['binding'])
    require('visual_qa' not in marker or views, 'source_carousel provenance required')  # r142 optional view QA pin
    require(marker['binding_sha256'] == cd['binding_sha256'], 'live carousel binding changed')
    bm = member_of(cd['binding'], marker['member_id'])
    index = bm['index']
    require(member.get('role') == role(index) and member.get('export_profile') in (PROFILE, SQUARE_PROFILE)
            and member.get('slot') == slot(index) and member.get('member_id') == bm['id']
            and member.get('member_index') == index and member.get('slug') == bm['slug'],
            'carousel member role/profile/slot/slug differ from its binding member')
    require(member.get('quality_pass_claimed') is False and isinstance(member.get('known_defects'), list),
            'honest advisory required; no quality pass is claimed')
    receipt = json.loads(pin(root, marker['render_receipt'], 'render receipt').read_text())
    require(receipt.get('revision') == RENDER_REVISION and receipt.get('job') == job_id
            and receipt.get('binding_sha256') == cd['binding_sha256'] and receipt.get('member_id') == bm['id']
            and receipt.get('member_index') == index, 'render receipt job/binding/member differs')
    require(receipt.get('chain') == marker['carousel_chain'], 'render receipt chain differs')
    recorded = receipt.get('known_defects')
    if views:  # r142: the optional QA pin is re-checked at every gate; its advisory defects stay recorded
        recorded = (recorded if isinstance(recorded, list) else [None]) + view_qa_defects(
            root, job_id, bm, receipt, marker.get('visual_qa'))
    require(isinstance(recorded, list) and all(d in member['known_defects'] for d in recorded),
            'member must retain every known defect recorded by the render receipt')
    require(receipt.get('output_sha256') == member.get('sha256') and receipt.get('output', {}).get('path') == member.get('path'),
            'render receipt output differs from the member')
    import delivered_bytes
    try:  # local, or a removed delivered copy's verified Drive bytes
        output = delivered_bytes.verified(root, member['path'], member['sha256'])
    except delivered_bytes.Unavailable as exc:
        raise ValueError('carousel output missing or changed: ' + str(exc)) from exc
    # r147 proposal: the actual profile follows the receipt's pinned theme, and the actual pixels match it.
    profile = export_profile(receipt)
    require(member.get('export_profile') == profile, 'member export profile differs from its render receipt')
    require(_output_size(output) == (list(SQUARE_EXPORT_SIZE) if profile == SQUARE_PROFILE else list(SIZE)),
            'carousel output pixels differ from its export profile')
    chain = json.loads(pin(root, marker['carousel_chain'], 'carousel chain').read_text())
    require(member.get('source') == {'path': (chain.get('master') or {}).get('path'), 'sha256': receipt.get('master_sha256')},
            'member source is not the bound master')
    verified = verify_chain(marker['carousel_chain'], root=root, expected_master_sha256=receipt['master_sha256'])
    require(verified['member_id'] == bm['id'] and verified['role'] == scene_role(index), 'chain belongs to another member')
    require(receipt.get('request') == verified['request'] and receipt.get('inputs') == verified['inputs'],
            'render receipt request/input pins differ from the verified chain')
    import brand_logos
    logos = receipt.get('logos') or {}
    require([(b.get('id'), b.get('brand')) for b in logos.get('brands') or []]
            == expected_brand_logos(root, member_items(cd['binding'], bm)),
            'rendered brand logos differ from the depicted items')
    for logo in logos['brands']:
        brand_logos.verify_receipt(logo, root)
        pin(root, {'path': logo['path'], 'sha256': logo['sha256']}, 'brand logo')
    bh = logos.get('belle_house') or {}
    pin(root, {'path': bh.get('path'), 'sha256': bh.get('sha256')}, 'Belle House logo')
    for font in receipt['fonts']:
        path = Path(font['path']) if font['path'].startswith('/') else Path(root) / font['path']
        require(path.is_file() and sha_file(path) == font['sha256'], 'font changed: ' + font['path'])
    require(receipt.get('quality_pass_claimed') is False, 'render receipt claims a quality pass')
    import carousel_panel_theme  # adaptive B receipts: the pinned theme entry is re-checked at every gate
    carousel_panel_theme.verify_receipt_theme(root, job_id, cd['binding_sha256'], bm['id'], receipt)
    return {'job': job_id, 'member_id': bm['id'], 'binding_sha256': cd['binding_sha256'],
            'master_sha256': verified['master_sha256'], 'receipt_sha256': marker['render_receipt']['sha256']}


def coverage(root, job_id, records):
    """Honest required/present/missing coverage for root enrollment (r113 partial advisory); writes nothing.

    Every record offered for this job must verify; members without a verified record stay missing
    with their reason, and no present member is held for another member's absence.
    """
    from production_scope import require_carousel
    cd = require_carousel(root, job_id, purpose='carousel coverage')
    binding = cd['binding']
    present = {}
    for record in records:
        if isinstance(record, dict) and record.get('job') == job_id:
            verified = verify_member(root, job_id, record)
            require(verified['member_id'] not in present, 'duplicate record for member ' + verified['member_id'])
            present[verified['member_id']] = record['asset_id']
    missing = []
    for m in binding['members']:
        if m['id'] in present:
            continue
        status, reason = member_status(root, binding, m)
        missing.append({'id': m['id'], 'index': m['index'], 'role': role(m['index']),
                        'reason': reason if status == 'held' else 'not_rendered_or_not_enrolled'})
    return {'revision': COVERAGE_REVISION, 'job': job_id, 'binding_sha256': cd['binding_sha256'],
            'required_members': [{'id': m['id'], 'index': m['index'], 'role': role(m['index'])} for m in binding['members']],
            'items_declared': len(binding['items']),
            'items_missing_identity': [x['id'] for x in binding['items'] if x['identity'] is None],
            'present': [{'id': k, 'asset_id': v} for k, v in sorted(present.items())],
            'missing': missing, 'partial': bool(missing), 'quality_pass_claimed': False,
            'caption': 'metadata only; never rendered, published or sent'}

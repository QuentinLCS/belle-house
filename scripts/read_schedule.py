#!/usr/bin/env python3
"""Read an XLSM snapshot, without macros or network writes; build a local review queue."""
import argparse
import hashlib
import json
import copy
import re
import unicodedata
from datetime import date, datetime, time, timedelta
from pathlib import Path
import openpyxl
from zoneinfo import ZoneInfo
from planning import target_week, selected_week, planning_weeks
from folder_names import folder_names
from product_types import classify_schedule_product, product_type

ROOT = Path(__file__).resolve().parents[1]
HEADERS = ['Date', 'Day', 'Post Slot', 'Product / Topic', 'Content Type',
           'Marketer Action', 'Graphic Designer Task', 'Boost?', 'Post Time',
           'Primary Goal', 'Status', 'Notes', 'VND Price(s)', '5% Promo Price(s)']


def schedule_headers(values):
    headers=list(values)
    while headers and headers[-1] is None:
        headers.pop()
    categories=[i for i,h in enumerate(headers) if h in ('Product Type','Category')]
    if len(categories)>1:
        raise ValueError('Multiple product category columns are ambiguous')
    category=categories[0] if categories else None
    data=headers[:-1] if category is not None and category==len(headers)-1 else headers
    optional=data[11:]
    if (data[:11]!=HEADERS[:11] or category is not None and category!=len(headers)-1
            or any(h not in HEADERS[11:] for h in optional)
            or len(set(optional))!=len(optional)
            or optional!=[h for h in HEADERS[11:] if h in optional]):
        raise ValueError('Source columns changed. Inspect the header before importing.')
    return data,category,len(headers)


def fingerprint(value):
    return hashlib.sha256(json.dumps(value, ensure_ascii=False, sort_keys=True).encode()).hexdigest()


def normalize(value):
    if isinstance(value, (datetime, date, time)):
        return value.isoformat()
    return value


ROW_EXCLUSION_REVISION = 'source-row-exclusion-r1'
ROW_EXCLUSION_KEYS = {'revision', 'source_file_id', 'source_tab', 'source_row', 'posting_date', 'slot',
                      'source_sha256_at_authorization', 'raw_header_sha256', 'raw_row_sha256',
                      'raw_header', 'raw_row', 'authorization', 'reason'}


def raw_cells(values):
    """Normalized raw sheet cells before any projection; trailing empty cells trimmed."""
    cells = [normalize(v) for v in values]
    while cells and cells[-1] is None:
        cells.pop()
    return cells


def source_row_exclusions(config):
    """Validated exact user-authorized row exclusions keyed by source row (docs/source-row-exclusions.md)."""
    records = config.get('source_row_exclusions')
    if records is None:
        return {}
    if not isinstance(records, list):
        raise ValueError('source_row_exclusions must be a list')
    result = {}
    for record in records:
        def bad(why):
            raise ValueError(f'Invalid source row exclusion: {why}')
        if not isinstance(record, dict) or not ROW_EXCLUSION_KEYS <= set(record) <= ROW_EXCLUSION_KEYS | {'scope'}:
            bad('unexpected or missing keys')
        if record['revision'] != ROW_EXCLUSION_REVISION:
            bad('unsupported revision')
        for key in ('source_file_id', 'source_tab', 'authorization', 'reason') + (('scope',) if 'scope' in record else ()):
            if not isinstance(record[key], str) or not record[key].strip():
                bad(f'{key} must be a nonempty string')
        row = record['source_row']
        if type(row) is not int or row < 5:
            bad('source_row must be a sheet row integer of at least 5')
        day = record['posting_date']
        if (not isinstance(day, str) or not re.fullmatch(r'\d{4}-\d{2}-\d{2}', day)
                or date.fromisoformat(day).isoformat() != day):
            bad('posting_date must be a canonical ISO date')
        if record['slot'] not in ('morning', 'midday', 'evening', 'extra-reel'):
            bad('unsupported slot')
        for key in ('source_sha256_at_authorization', 'raw_header_sha256', 'raw_row_sha256'):
            if not isinstance(record[key], str) or not re.fullmatch(r'[0-9a-f]{64}', record[key]):
                bad(f'{key} must be a sha256 hex digest')
        header, cells = record['raw_header'], record['raw_row']
        for key, value in (('raw_header', header), ('raw_row', cells)):
            if (not isinstance(value, list) or not value or value[-1] is None
                    or any(v is not None and not isinstance(v, (str, int, float)) for v in value)):
                bad(f'{key} must be a trimmed list of normalized cells')
        if fingerprint(header) != record['raw_header_sha256'] or fingerprint(cells) != record['raw_row_sha256']:
            bad('raw_header/raw_row do not match their fingerprints')
        if header[0] != 'Date' or not isinstance(cells[0], str) or cells[0] not in (day, day + 'T00:00:00'):
            bad('raw_row date does not equal posting_date')
        slot_column = header.index('Post Slot') if 'Post Slot' in header else None
        raw_slot = cells[slot_column] if slot_column is not None and len(cells) > slot_column else None
        raw_slot = str(raw_slot).strip().lower()
        if (('extra-reel' if raw_slot in ('extra reel', 'extra-reel') else raw_slot) != record['slot']):
            bad('raw_row slot does not equal slot')
        if row in result:
            bad(f'duplicate exclusion for source row {row}')
        result[row] = copy.deepcopy(record)
    return result


JOINT_REVISION = 'row-joint-selection-r1'
# v1: one shared family for same-type handbag or jewelry members; perfumes and mixed types are held.
JOINT_TYPES = ('handbag', 'jewelry')


def _joint_reason(joint, products):
    """None for a valid opt-in joint selection, else the explicit hold reason (never a split)."""
    if (not isinstance(joint, dict) or set(joint) != {'slug', 'product', 'product_type'}
            or not isinstance(joint['slug'], str) or not re.fullmatch(r'[a-z0-9]+(?:-[a-z0-9]+)*', joint['slug'])
            or joint['slug'] in {p['slug'] for p in products}
            or not isinstance(joint['product'], str) or not joint['product'].strip()
            or any(c in joint['product'] for c in '/\\\x00')):
        return 'invalid_joint_selection'
    types = {p.get('product_type') for p in products}
    if joint['product_type'] not in JOINT_TYPES or types != {joint['product_type']}:
        return 'joint_product_type_unsupported'
    return None


def expand_multi_perfume_jobs(queue, config):
    """Pure, source-bound expansion. Group parents never enter production/delivery."""
    legacy_selections = config.get('multi_perfume_selections', {})
    product_selections = config.get('product_selections', {})
    if not isinstance(legacy_selections, dict) or not isinstance(product_selections, dict):
        raise ValueError('Product selections must be objects')
    selections = {**legacy_selections, **product_selections}
    groups = queue.get('groups', [])
    saved = {g['id']: g for g in groups if g.get('kind') == 'multi_perfume'}
    if not selections and not saved:
        return queue
    if not isinstance(selections, dict):
        raise ValueError('multi_perfume_selections must be an object')
    parents = {}
    for job in queue['jobs']:
        if job.get('parent_job_id'):
            if job['parent_job_id'] not in saved:
                raise ValueError('Expanded child is missing its preserved source group')
            continue
        parents[job['id']] = job
    for key, group in saved.items():
        parents.setdefault(key, group['source_job'])
    result, result_groups = [], [copy.deepcopy(g) for g in groups if g.get('kind') != 'multi_perfume']
    for key, parent in sorted(parents.items(), key=lambda pair: (pair[1].get('source_row', 0), pair[0])):
        if key not in selections and key not in saved:
            result.append(copy.deepcopy(parent))
            continue
        selection = selections.get(key)
        reason = None
        products = selection.get('products') if isinstance(selection, dict) else None
        if not selection:
            reason = 'selection_removed'
        elif not isinstance(selection, dict):
            reason = 'invalid_product_selection'
        elif not re.fullmatch(r'\d{4}-\d{2}-\d{2}-(?:morning|midday|evening)', key):
            reason = 'invalid_parent_job_id'
        elif parent.get('brief_revision') != fingerprint(parent.get('source')) or selection.get('source_revision') != parent['brief_revision']:
            reason = 'source_changed_reselect_products'
        elif not isinstance(products, list) or len(products) < 2:
            reason = 'selection_requires_multiple_products'
        else:
            slugs, names = set(), set()
            for item in products:
                slug = item.get('slug') if isinstance(item, dict) else None
                name = item.get('product') if isinstance(item, dict) else None
                if (not isinstance(slug, str) or not re.fullmatch(r'[a-z0-9]+(?:-[a-z0-9]+)*', slug)
                        or slug in slugs or not isinstance(name, str) or not name.strip()
                        or any(c in name for c in '/\\\x00') or ' '.join(name.split()).casefold() in names):
                    reason = 'invalid_or_duplicate_product_selection'
                    break
                slugs.add(slug); names.add(' '.join(name.split()).casefold())
            if not reason and 'joint' in selection:
                # AGENTS r136: opt-in, one shared family for every named item of the row.
                reason = _joint_reason(selection['joint'], products)
        group = {'id': key, 'kind': 'multi_perfume', 'date': parent['date'], 'slot': parent['slot'],
                 'product': parent['product'], 'source_job': copy.deepcopy(parent),
                 'deliverable': False, 'status': 'held' if reason else 'expanded',
                 'reason': reason, 'child_job_ids': []}
        if not reason and 'joint' in selection:
            joint = selection['joint']
            chosen = {'slug': joint['slug'], 'product': ' '.join(joint['product'].split()),
                      'product_type': joint['product_type'], 'joint_revision': JOINT_REVISION,
                      'members': [{'slug': i['slug'], 'product': ' '.join(i['product'].split()),
                                   'product_type': i['product_type']} for i in products]}
            products = [None]  # one joint child; members are pinned, never split into their own families
        if not reason:
            for item in products:
                if item is not None:
                    chosen = {'slug': item['slug'], 'product': ' '.join(item['product'].split())}
                if item is None:
                    pass
                elif 'product_type' in item:
                    chosen['product_type'] = item['product_type']
                elif key in config.get('product_selections', {}):
                    chosen['product_type'] = classify_schedule_product(chosen['product']) or 'unresolved'
                child = copy.deepcopy(parent)
                child.update(id=key + '--' + chosen['slug'], product=chosen['product'],
                             parent_job_id=key, parent_source_revision=parent['brief_revision'],
                             product_selection=chosen, production_status='brief_pending',
                             brief_revision=fingerprint({'parent_job_id': key,
                                 'parent_source_revision': parent['brief_revision'], 'selection': chosen}))
                # Never inherit the parent/day destination or its identity resolution.
                if 'product_type' in chosen:
                    child['product_type'] = chosen['product_type']
                    if chosen['product_type'] not in ('perfume', 'handbag', 'jewelry'):
                        child['issues'].append('product_type_unresolved')
                child['drive_route'] = config.get('folder_routes', {}).get(child['id'])
                child['issues'] = [i for i in child.get('issues', []) if i not in
                                   {'drive_destination_unverified', 'product_identity_and_packshot_unverified'}]
                route = child['drive_route'] or {}
                kind=child.get('product_type')
                route_valid = (route.get('level') == 'product' and route.get('product_type') == kind) if kind in ('handbag','jewelry') else route.get('level') == 'perfume'
                if not route_valid:
                    child['drive_route'] = None
                    child['issues'].append('drive_destination_unverified')
                if not config.get('product_mappings', {}).get(child['product']):
                    child['issues'].append('product_identity_and_packshot_unverified')
                result.append(child)
                group['child_job_ids'].append(child['id'])
        result_groups.append(group)
    if len({j['id'] for j in result}) != len(result):
        raise ValueError('Duplicate expanded posting job id')
    return {**queue, 'jobs': result, 'groups': result_groups}


def footage_markers(source, production_mode=None):
    """Conservative affirmative production directives, never realism/reference words."""
    phrase = r'(?:real|original|actual|real/original)(?: product)? footage'
    directive = re.compile(r'(?:use|shoot|capture|film|record|require|requires)(?: only)? '
                           + phrase + r'(?: only| required)?', re.I)
    markers, review, generation_requested, alternatives = [], False, False, False
    for field in ('Graphic Designer Task', 'Marketer Action', 'Notes', 'Content Type'):
        value = source.get(field)
        if not isinstance(value, str):
            continue
        # Conflicting/conditional/reference instructions must remain visible for review.
        value_for_matching = re.sub(r'\bA\s*\.\s*I\s*\.', 'AI', value, flags=re.I)
        for segment in re.split(r'[.!;\n]', value_for_matching):
            normalized = unicodedata.normalize('NFKC', segment)
            normalized = ' '.join(''.join(c for c in normalized if unicodedata.category(c) != 'Cf').strip().split())
            normalized = re.sub(r'^(?:designer|production):\s*', '', normalized, flags=re.I)
            if (re.search(r'\b(?:if|unless|otherwise|optional|instead|fallback|alternatively|else|either)\b', normalized, re.I)
                    or re.match(r'^or\b', normalized, re.I)):
                alternatives = True
            explicit_marker = re.fullmatch(phrase, normalized, re.I)
            content_marker = field == 'Content Type' and re.fullmatch(
                r'(?:reel|video|photo|photograph|carousel)\s*[:/]\s*' + phrase, normalized, re.I)
            if directive.fullmatch(normalized) or explicit_marker or content_marker:
                markers.append({'field': field, 'raw_value': value, 'directive': normalized})
            elif re.search(r'\b' + phrase + r'\b', normalized, re.I):
                review = True
            elif re.search(r'\b(?:real|original|actual|authentic)\s+(?:product\s+)?(?:video|clips?|b-roll|footage)\b'
                           r'|\b(?:shoot|film|record|capture)\s+(?:the\s+)?(?:real|original|actual) product\b'
                           r'|\b(?:real|original|actual)(?:product)?footage\b', normalized, re.I):
                review = True
            generation_text = re.sub(r'\b(?:no|without|never|avoid|do not use|don\'t use)\s+AI\b', '', normalized, flags=re.I)
            if (re.search(r'\b(?:AI|rendered|renders?|Midjourney|Seedance|Seedream|CGI)\b'
                                 r'|\bartificial intelligence\b', generation_text, re.I)):
                generation_requested = True
    if production_mode is not None and str(production_mode).strip():
        mode = ' '.join(str(production_mode).strip().split()).casefold()
        if re.fullmatch(phrase, mode):
            markers.append({'field': 'Production Mode', 'raw_value': normalize(production_mode),
                            'directive': mode})
        elif mode not in ('generation', 'ai generation', 'generated'):
            review = True
        elif markers:
            review = True
    if (generation_requested or alternatives) and markers:
        review = True
    return markers, review


REQUIRED_GRAPHIC_TASK_REVISION = 'graphic-task-exactly-quentin-r1'


def graphic_task_exclusion_reason(value):
    """AGENTS r128: None when the cell is exactly Quentin after str.strip(); otherwise the skip reason.

    Simon keeps the historical reason byte-for-byte so pinned exclusion hashes stay valid.
    """
    if isinstance(value, str):
        value = value.strip()
        if value == 'Quentin':
            return None
        if value == 'Simon':
            return 'explicit_user_instruction_skip_Simon_continue_Quentin'
        if value == '':
            return 'r128_graphic_task_blank'
        if value == 'None':
            return 'r128_graphic_task_literal_None'
        return 'r128_graphic_task_other_assignee'
    return 'r128_graphic_task_blank' if value is None else 'r128_graphic_task_not_string'


def read_schedule(path, config, *, posting_dates=None, excluded_graphic_tasks=None,
                  excluded_production_modes=None, required_graphic_task=None):
    """required_graphic_task='Quentin' is the r128 production/live policy: it needs the Simon
    exclusion and a date scope, fails closed without a Graphic Task column and skips every
    other assignment before slot/product validation. Without it, the legacy Simon-only mode
    stays for verifying pinned historical workbooks (including header-less predecessors)."""
    if posting_dates is not None:
        if not isinstance(posting_dates,(set,frozenset)) or not posting_dates:
            raise ValueError('Posting date scope must be a nonempty set of ISO dates')
        for value in posting_dates:
            if not isinstance(value,str) or not re.fullmatch(r'\d{4}-\d{2}-\d{2}',value):
                raise ValueError('Posting date scope must contain ISO date strings')
            if date.fromisoformat(value).isoformat() != value:
                raise ValueError('Noncanonical posting date scope')
        posting_dates = frozenset(posting_dates)
    if excluded_graphic_tasks is not None:
        if (posting_dates is None or not isinstance(excluded_graphic_tasks,(set,frozenset))
                or excluded_graphic_tasks != {'Simon'}):
            raise ValueError('Only explicit date-scoped user-directed Simon exclusion is supported')
        excluded_graphic_tasks = frozenset(excluded_graphic_tasks)
    if required_graphic_task is not None and (required_graphic_task != 'Quentin'
                                              or excluded_graphic_tasks != {'Simon'}):
        raise ValueError("AGENTS r128: only required_graphic_task='Quentin' with the date-scoped Simon exclusion is supported")
    if excluded_production_modes is not None:
        if (posting_dates is None or not isinstance(excluded_production_modes, (set, frozenset))
                or excluded_production_modes != {'real_original_footage'}):
            raise ValueError('Only explicit date-scoped real_original_footage exclusion is supported')
        excluded_production_modes = frozenset(excluded_production_modes)
    row_exclusions = {row: record for row, record in source_row_exclusions(config).items()
                      if posting_dates is None or record['posting_date'] in posting_dates}
    skipped_source_rows = []
    skipped_production_modes, mode_values = [], []
    mode_column = None
    skipped_assignments = []
    out_of_scope, observed_dates = [], set()
    assignment_projection = None
    assignment_values = []
    before = hashlib.sha256(path.read_bytes()).hexdigest()
    workbook = openpyxl.load_workbook(path, read_only=True, data_only=True, keep_links=False)
    try:
        sheet = workbook[config['source_tab']]
        rows = sheet.iter_rows(values_only=True)
        for _ in range(3):
            next(rows)
        all_headers = list(next(rows))
        raw_header = raw_cells(all_headers)
        for record in row_exclusions.values():
            if (record['source_file_id'] != config.get('source_file_id')
                    or record['source_tab'] != config['source_tab']):
                raise ValueError(f"Row {record['source_row']}: source row exclusion is stale (source identity changed)")
            if fingerprint(raw_header) != record['raw_header_sha256']:
                raise ValueError(f"Row {record['source_row']}: source row exclusion is stale (header changed)")
        if (posting_dates is not None and len(all_headers)>3
                and isinstance(all_headers[3],str) and all_headers[3].strip() == 'Graphic Task'):
            assignment_projection = {'revision':'delivery-graphic-task-column-projection-r1',
                'column':4,'raw_header':all_headers[3],
                'usage':'Recorded assignment metadata only; not identity, creative content or permission'}
            all_headers = all_headers[:3] + all_headers[4:]
        if required_graphic_task is not None and assignment_projection is None:
            raise ValueError('AGENTS r128: Graphic Task column missing; production and live checks fail closed')
        if excluded_production_modes is not None:
            while all_headers and all_headers[-1] is None:
                all_headers.pop()
            # Only this explicit scoped policy permits the dedicated trailing marker.
            if all_headers and all_headers[-1] == 'Production Mode':
                mode_column = len(all_headers) - 1
                all_headers.pop()
        headers,type_column,header_count=schedule_headers(all_headers)
        jobs, seen = [], set()
        for row_number, row in enumerate(rows, 5):
            raw_source_row = list(row)
            excluded = row_exclusions.get(row_number)
            if excluded is not None:
                # Exact user-authorized row: matched before date/assignment/category/slot checks.
                cells = raw_cells(raw_source_row)
                if fingerprint(cells) != excluded['raw_row_sha256']:
                    raise ValueError(f'Row {row_number}: source row exclusion is stale (row changed or moved)')
                if posting_dates is not None:
                    observed_dates.add(excluded['posting_date'])
                skipped_source_rows.append({'revision': excluded['revision'], 'source_row': row_number,
                    'date': excluded['posting_date'], 'slot': excluded['slot'],
                    'source_file_id': excluded['source_file_id'], 'source_tab': excluded['source_tab'],
                    'source_sha256': before,
                    'source_sha256_at_authorization': excluded['source_sha256_at_authorization'],
                    'raw_header': raw_header, 'raw_header_sha256': fingerprint(raw_header),
                    'raw_row': cells, 'raw_row_sha256': fingerprint(cells),
                    'authorization': excluded['authorization'], 'reason': excluded['reason'],
                    'match': 'exact_source_identity_header_and_row', 'mapped_job': False})
                continue
            raw_row_nonempty = bool(row) and any(v is not None for v in row)
            if posting_dates is not None and raw_row_nonempty and row[0] is None:
                raise ValueError(f'Row {row_number}: nonempty row lacks a parseable date')
            assignment = None
            if assignment_projection is not None:
                assignment = row[3] if len(row)>3 else None
                if any(v is not None for v in row):
                    assignment_values.append({'source_row':row_number,'raw_date':normalize(row[0]),
                        'raw_assignment':normalize(assignment)})
                row = row[:3] + row[4:]
            production_mode = None
            if mode_column is not None:
                production_mode = row[mode_column] if len(row) > mode_column else None
                row = row[:mode_column] + row[mode_column + 1:]
                if raw_row_nonempty:
                    mode_values.append({'source_row': row_number, 'raw_value': normalize(production_mode)})
            if not row or row[0] is None:
                if posting_dates is not None and row and any(v is not None for v in row):
                    raise ValueError(f'Row {row_number}: nonempty row lacks a parseable date')
                continue
            if posting_dates is not None:
                if not isinstance(row[0],(date,datetime)):
                    raise ValueError(f'Row {row_number}: expected an Excel date')
                scoped_day = row[0].date() if isinstance(row[0],datetime) else row[0]
                if scoped_day.isoformat() not in posting_dates:
                    raw_slot = row[2] if len(row)>2 else None
                    slot_value = str(raw_slot).strip().lower()
                    issues = []
                    if slot_value not in ('morning','midday','evening','extra reel','extra-reel'):
                        issues.append('unsupported_post_slot')
                    if any(v is not None for v in row[header_count:]):
                        issues.append('nonempty_unheaded_source_columns')
                    out_of_scope.append({'source_row':row_number,'date':scoped_day.isoformat(),
                        'raw_date':normalize(row[0]),'raw_slot':normalize(raw_slot),
                        'reason':'outside_explicit_delivery_posting_dates','issues':issues,
                        'mapped_job':False})
                    continue
                observed_dates.add(scoped_day.isoformat())
                if required_graphic_task is not None:
                    # AGENTS r128: only exactly Quentin is produced; everything else is recorded as excluded.
                    skip_reason = graphic_task_exclusion_reason(assignment)
                    if skip_reason is not None:
                        issues = []
                        if str(row[2] if len(row) > 2 else None).strip().lower() not in ('morning','midday','evening','extra reel','extra-reel'):
                            issues.append('unsupported_post_slot')
                        if any(v is not None for v in row[header_count:]):
                            issues.append('nonempty_unheaded_source_columns')
                        skipped_assignments.append({'source_row':row_number,'raw_date':normalize(raw_source_row[0]),
                            'date':scoped_day.isoformat(),'raw_assignment':normalize(assignment),
                            'raw_slot':normalize(row[2] if len(row) > 2 else None),
                            'raw_row':[normalize(v) for v in raw_source_row],
                            'reason':skip_reason,'issues':issues,'mapped_job':False})
                        continue
                elif excluded_graphic_tasks is not None:
                    named_assignment = assignment.strip() if isinstance(assignment,str) else assignment
                    if named_assignment in excluded_graphic_tasks:
                        issues = []
                        if str(row[2]).strip().lower() not in ('morning','midday','evening','extra reel','extra-reel'):
                            issues.append('unsupported_post_slot')
                        if any(v is not None for v in row[header_count:]):
                            issues.append('nonempty_unheaded_source_columns')
                        skipped_assignments.append({'source_row':row_number,'raw_date':normalize(raw_source_row[0]),
                            'date':scoped_day.isoformat(),'raw_assignment':normalize(assignment),
                            'raw_slot':normalize(row[2]),'raw_row':[normalize(v) for v in raw_source_row],
                            'reason':'explicit_user_instruction_skip_Simon_continue_Quentin',
                            'issues':issues,'mapped_job':False})
                        continue
                    if named_assignment not in (None,'','Quentin'):
                        raise ValueError(f'Row {row_number}: named Graphic Task assignment needs explicit review')
                elif excluded_production_modes is not None:
                    named_assignment = assignment.strip() if isinstance(assignment, str) else assignment
                    if named_assignment not in (None, '', 'Quentin'):
                        raise ValueError(f'Row {row_number}: named Graphic Task assignment needs explicit review')

            if any(v is not None for v in row[header_count:]):
                raise ValueError(f'Row {row_number}: nonempty unheaded source columns')
            values = list(row[:len(headers)])
            values += [None] * (len(headers) - len(values))
            raw = dict(zip(headers, map(normalize, values)))
            explicit_type = row[type_column] if type_column is not None and len(row)>type_column else None
            if explicit_type is not None and str(explicit_type).strip():
                raw[all_headers[type_column]] = normalize(explicit_type)
            if not isinstance(row[0], (date, datetime)):
                raise ValueError(f'Row {row_number}: expected an Excel date')
            day = row[0].date() if isinstance(row[0], datetime) else row[0]
            slot = str(raw['Post Slot']).strip().lower()
            extra_reel = slot in ('extra reel', 'extra-reel')
            if extra_reel:
                slot = 'extra-reel'
            if slot not in ('morning', 'midday', 'evening', 'extra-reel'):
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
            route = None if extra_reel else config['folder_routes'].get(day.isoformat())
            if not route:
                issues.append('drive_destination_unverified')
            if not config['formats_approved']:
                issues.append('export_formats_unapproved')
            if '5%' in str(raw.get('Notes')) or raw.get('5% Promo Price(s)'):
                issues.append('promotion_status_unknown_omit_discount')
            classification = classify_schedule_product(product, explicit_type, config['product_mappings'].get(product))
            if posting_dates is not None and explicit_type is not None and str(explicit_type).strip() and classification is None:
                raise ValueError(f'Row {row_number}: unresolved explicit product category')
            if excluded_production_modes is not None:
                markers, needs_review = footage_markers(raw, production_mode)
                if needs_review:
                    issues.append('production_mode_requires_explicit_review')
                elif markers:
                    skipped_production_modes.append({'source_row': row_number, 'date': day.isoformat(),
                        'raw_date': normalize(raw_source_row[0]), 'raw_slot': normalize(raw['Post Slot']),
                        'raw_assignment': normalize(assignment),
                        'raw_row': [normalize(v) for v in raw_source_row], 'markers': markers,
                        'reason': 'explicit_user_instruction_generations_only_skip_real_original_footage',
                        'production_mode': 'real_original_footage', 'issues': issues, 'mapped_job': False})
                    continue
            type_fields = {}
            if extra_reel:
                type_fields.update(product_type=classification or 'unresolved', source_ready=False,
                    production_hold={'reason':'extra_reel_requires_explicit_slot_and_daily_video_plan',
                                     'automatic_generation':False,'automatic_delivery':False})
                issues.append('extra_reel_requires_explicit_slot_and_daily_video_plan')
                if classification is None:
                    issues.append('product_type_unresolved')
            if classification in ('handbag','jewelry') or explicit_type is not None and str(explicit_type).strip():
                type_fields['product_type'] = classification or 'unresolved'
                if classification is None:
                    issues.append('product_type_unresolved')
            jobs.append({
                **type_fields,
                'id': key, 'source_row': row_number, 'date': day.isoformat(), 'slot': slot,
                'product': product, 'brief_revision': fingerprint(raw),
                'source': raw, 'issues': issues,
                'drive_route': route,
                'routing_hint': {'week_start': monday.isoformat(), 'week_end': sunday.isoformat(),
                                 'approved_names': folder_names(day),
                                 'status': 'hint_only_not_authorized_destination'},
                'production_status': 'held_schedule_mapping' if extra_reel else 'brief_pending',
            })
    finally:
        workbook.close()
    after = hashlib.sha256(path.read_bytes()).hexdigest()
    if before != after:
        raise RuntimeError('Source changed during inspection; discard this snapshot')
    missing = sorted(set(row_exclusions) - {x['source_row'] for x in skipped_source_rows})
    if missing:
        raise ValueError(f'Row {missing[0]}: source row exclusion is stale (row deleted)')
    if posting_dates is not None and observed_dates != posting_dates:
        raise ValueError('Scoped posting date has no current source rows')
    result = expand_multi_perfume_jobs({'source_sha256': before, 'source_tab': config['source_tab'],
            'source_file_id': config['source_file_id'], 'jobs': jobs}, config)
    if row_exclusions:
        result['skipped_source_rows'] = skipped_source_rows
    if posting_dates is not None:
        result.update(posting_dates=sorted(posting_dates),out_of_scope=out_of_scope,
                      full_workbook_import_validated=False)
        if excluded_graphic_tasks is not None:
            result.update(excluded_graphic_tasks=sorted(excluded_graphic_tasks),
                          skipped_assignments=skipped_assignments)
        if required_graphic_task is not None:
            result['required_graphic_task'] = {'revision': REQUIRED_GRAPHIC_TASK_REVISION,
                                               'value': required_graphic_task, 'comparison': 'str.strip() exact'}
        if assignment_projection is not None:
            result['delivery_header_projection'] = {**assignment_projection,'assignment_values':assignment_values}
        if excluded_production_modes is not None:
            result.update(excluded_production_modes=sorted(excluded_production_modes),
                          skipped_production_modes=skipped_production_modes)
            if mode_column is not None:
                result['production_header_projection'] = {'revision': 'scoped-production-mode-r1',
                    'raw_header': 'Production Mode', 'raw_values': mode_values,
                    'usage': 'Production exclusion metadata only; outside retained brief fingerprint'}
    return result


def compare(old, new):
    previous = {j['id']: j['brief_revision'] for j in old.get('jobs', [])}
    current = {j['id']: j['brief_revision'] for j in new['jobs']}
    return {'added': sorted(current.keys() - previous.keys()),
            'changed': sorted(k for k in current.keys() & previous.keys() if current[k] != previous[k]),
            'removed': sorted(previous.keys() - current.keys())}


def report(queue, start, days, scope=None):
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
    for group in queue.get('groups', []):
        if start.isoformat() <= group['date'] < end.isoformat():
            lines.append(f"\nGrouped slot {group['id']}: {group['status']} — "
                         + (group.get('reason') or ', '.join(group['child_job_ids'])))
    lines += ['', '## Review requirements', '',
              '- Confirm product variant and bottle asset before generation.',
              '- Review visual direction once; review finished set before uploading.',
              '- Verify the actual folder IDs and parentage before first delivery.',
              '- Omit promotional wording unless its current validity is confirmed.',
              '- Source revisions invalidate prior brief approvals; deleted rows must leave the production queue.', '']
    if scope is not None:
        # AGENTS r110: excess, ambiguous and exception slots are reported to root, not produced.
        lines += ['## Production scope notices (AGENTS r110)', '']
        notices = [n for n in scope['notices']
                   if n['date'] is None or start.isoformat() <= n['date'] < end.isoformat()]
        lines += [f"- {n['severity']}: {n['message']}" for n in notices] or ['- None']
        lines.append('')
    return '\n'.join(lines)


def load_production_batches(path):
    """Root-managed registry (AGENTS r123); read only here, validated by planning_weeks."""
    if not path.exists():
        return []
    registry = json.loads(path.read_text())
    if not isinstance(registry, dict) or not isinstance(registry.get('batches'), list):
        raise ValueError('production-batches.json must be an object with a batches list')
    return registry['batches']


def source_dates(path, config):
    """Read-only (source sha256, ISO dates) of the configured tab's dated rows, before any column projection.

    Used only to scope the production parse (AGENTS r123/r128); validation stays in read_schedule.
    """
    before = hashlib.sha256(path.read_bytes()).hexdigest()
    workbook = openpyxl.load_workbook(path, read_only=True, data_only=True, keep_links=False)
    try:
        rows = workbook[config['source_tab']].iter_rows(min_row=5, max_col=1, values_only=True)
        dates = {(row[0].date() if isinstance(row[0], datetime) else row[0]).isoformat()
                 for row in rows if row and isinstance(row[0], (date, datetime))}
    finally:
        workbook.close()
    if hashlib.sha256(path.read_bytes()).hexdigest() != before:
        raise RuntimeError('Source changed during inspection; discard this snapshot')
    return before, dates


def week_source_dates(present, week):
    """Dates from remaining_from to Sunday that actually have source rows; never invented."""
    start = date.fromisoformat(week['remaining_from'])
    end = date.fromisoformat(week['week_start']) + timedelta(days=6)
    days = [(start + timedelta(days=i)).isoformat() for i in range((end - start).days + 1)]
    return {'posting_dates': [d for d in days if d in present],
            'missing_dates': [d for d in days if d not in present]}


def planning_report(queue, weeks, scope):
    """One seven-day section per planning week; undated scope notices appear once."""
    def cell(v):
        return str(v or '').replace('|', '\\|').replace('\n', '<br>')
    lines = ['# Belle House review queue', '',
             f'Read-only snapshot. {len(queue["jobs"])} schedule entries; {len(weeks)} planning week(s) (AGENTS r123).',
             'No images generated, no approval implied, and no Drive upload performed.', '']
    for week in weeks:
        start, end = week['remaining_from'], (date.fromisoformat(week['week_start']) + timedelta(days=7)).isoformat()
        sources = ', '.join(s['kind'] + (f" {s['id']}" if s['id'] else '') for s in week['sources'])
        lines += [f"## Week of {week['week_start']} (sources: {sources})", '']
        if start != week['week_start']:
            lines.append(f'Remaining from {start}; earlier days are not caught up.')
        lines.append('Missing source dates (reported, never invented): '
                     + (', '.join(week['missing_dates']) or 'none'))
        lines += ['', '| Date | Slot / time | Product | Designer task | Source row |',
                  '| --- | --- | --- | --- | --- |']
        for j in (j for j in queue['jobs'] if start <= j['date'] < end):
            s = j['source']
            lines.append('| ' + ' | '.join(map(cell, [j['date'], f'{j["slot"]} / {s["Post Time"]}',
                         j['product'], s['Graphic Designer Task'], j['source_row']])) + ' |')
        for group in queue.get('groups', []):
            if start <= group['date'] < end:
                lines.append(f"\nGrouped slot {group['id']}: {group['status']} — "
                             + (group.get('reason') or ', '.join(group['child_job_ids'])))
        notices = [n for n in scope['notices'] if n['date'] is not None and start <= n['date'] < end]
        lines += ['', '### Production scope notices (AGENTS r110)', '']
        lines += [f"- {n['severity']}: {n['message']}" for n in notices] or ['- None']
        lines.append('')
    lines += ['## Review requirements', '',
              '- Confirm product variant and bottle asset before generation.',
              '- Review visual direction once; review finished set before uploading.',
              '- Verify the actual folder IDs and parentage before first delivery.',
              '- Omit promotional wording unless its current validity is confirmed.',
              '- Source revisions invalidate prior brief approvals; deleted rows must leave the production queue.', '',
              '## Undated production scope notices (AGENTS r110)', '']
    lines += [f"- {n['severity']}: {n['message']}" for n in scope['notices'] if n['date'] is None] or ['- None']
    lines.append('')
    return '\n'.join(lines)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('snapshot', type=Path)
    parser.add_argument('--as-of', type=date.fromisoformat,
                        default=datetime.now(ZoneInfo('Asia/Ho_Chi_Minh')).date())
    parser.add_argument('--start', type=date.fromisoformat,
                        help='Inspection-only override; cannot authorize production')
    parser.add_argument('--days', type=int, default=7, help='Inspection window length; only with --start')
    parser.add_argument('--normal-week', action='store_true', help='Plan only the normal buffered week')
    # AGENTS r128: the CLI writes a proposal only; root alone reconciles it into shared state (state_patch.py).
    parser.add_argument('--label', help='Optional run label for the default proposal directory')
    parser.add_argument('--output', type=Path, help='Proposal JSON (default outputs/schedule-proposals/<as-of>[-label]/)')
    parser.add_argument('--report', type=Path, help='Proposal report (default beside the proposal JSON)')
    args = parser.parse_args()
    if args.days < 1:
        parser.error('--days must be positive')
    if args.days != 7 and args.start is None:
        parser.error('Planning weeks are standard seven-day weeks; --days needs --start')
    if args.label is not None and not re.fullmatch(r'[a-z0-9]+(?:-[a-z0-9]+)*', args.label):
        parser.error('--label must be a lowercase slug')
    proposals = ROOT / 'outputs/schedule-proposals' / (args.as_of.isoformat() + (f'-{args.label}' if args.label else ''))
    args.output = args.output or proposals / 'queue.proposal.json'
    args.report = args.report or proposals / 'review-queue.proposal.md'
    # Never shared root state, even explicitly or through a symlinked alias: checked before any read or write.
    protected = [(ROOT / name).resolve() for name in ('data', 'config')]
    for path in (args.output, args.report):
        target = path.resolve()
        if path.is_symlink() or any(target == p or target.is_relative_to(p) for p in protected):
            parser.error(f'Refusing shared-state output {path}: the CLI writes proposals only; root applies state')
    paths = [args.snapshot.resolve(), args.output.resolve(), args.report.resolve()]
    if len(set(paths)) != 3:
        parser.error('Source and output paths must all differ')
    config = json.loads((ROOT / 'config/workflow.json').read_text())
    # Live route IDs are client state, not committed configuration.
    route_file = ROOT / 'data/state/folder-routes.json'
    if route_file.exists():
        config['folder_routes'] = json.loads(route_file.read_text()).get('routes', {})
    exceptions = config.get('planning', {}).get('exceptions', [])
    batches = load_production_batches(ROOT / 'data/state/production-batches.json')
    # AGENTS r123: inspection never plans; --normal-week plans only the buffered target.
    # Weeks are derived first; selected_week_start/exception_id are legacy display
    # metadata only and never drop a week or authorize work.
    basis = None
    if args.start is not None:
        weeks = []
        selected, exception_id = selected_week(args.as_of, exceptions)
    elif args.normal_week:
        weeks = planning_weeks(args.as_of)
        selected, exception_id = target_week(args.as_of), None
    else:
        weeks = planning_weeks(args.as_of, exceptions, batches)
        active = [(date.fromisoformat(w['week_start']), s['id'])
                  for w in weeks for s in w['sources'] if s['kind'] == 'exception']
        if len(active) > 1:
            (selected, exception_id), basis = active[0], 'earliest_active_exception_display_only'
        else:
            selected, exception_id = selected_week(args.as_of, exceptions)
    # AGENTS r123/r128: never an unscoped legacy parse. A fresh read-only date index of the configured
    # tab finds the dates with source rows; each planning week (or the inspection window) is then read
    # separately on exactly those dates under the Simon/real-footage/exactly-Quentin policy.
    source_sha256, present = source_dates(args.snapshot, config)
    weeks = [{**w, **week_source_dates(present, w)} for w in weeks]
    if args.start is not None:
        window = sorted(present & {(args.start + timedelta(days=i)).isoformat() for i in range(args.days)})
        units = [{'inspection_start': args.start.isoformat(), 'days': args.days, 'posting_dates': window}]
    else:
        units = [{k: w[k] for k in ('week_start', 'remaining_from', 'posting_dates', 'missing_dates')} for w in weeks]
    imports, jobs, groups = [], [], []
    for unit in units:
        if not unit['posting_dates']:
            # No source rows: no scoped import and no fabricated posts; its dates stay reported missing.
            imports.append({**unit, 'status': 'no_source_rows', 'reason': None})
            continue
        try:
            parsed = read_schedule(args.snapshot, config, posting_dates=set(unit['posting_dates']),
                                   excluded_graphic_tasks={'Simon'}, excluded_production_modes={'real_original_footage'},
                                   required_graphic_task='Quentin')
        except (ValueError, KeyError, TypeError) as error:
            # One week's source defect holds that week only, with its actual reason; other weeks continue.
            imports.append({**unit, 'status': 'held', 'reason': f'{type(error).__name__}: {error}'})
            continue
        if parsed['source_sha256'] != source_sha256:
            raise RuntimeError('Source changed between the date index and a week import; discard this snapshot')
        imports.append({**unit, 'status': 'imported', 'reason': None, 'import': parsed})
        jobs += parsed['jobs']
        groups += parsed.get('groups', [])
    if hashlib.sha256(args.snapshot.read_bytes()).hexdigest() != source_sha256:
        raise RuntimeError('Source changed during inspection; discard this snapshot')
    planning = {'as_of': args.as_of.isoformat(), 'selected_week_start': selected.isoformat(),
                'exception_id': exception_id, 'target_week_start': target_week(args.as_of).isoformat(),
                'inspection_only': args.start is not None, 'weeks': weeks}
    if basis:
        planning['selected_week_basis'] = basis
    proposal = {'revision': 'schedule-proposal-r1', 'proposal_only': True,
                'apply': 'root reconciles each exact week import through scripts/state_patch.py; never merged automatically',
                'source_sha256': source_sha256, 'source_tab': config['source_tab'],
                'source_file_id': config['source_file_id'], 'planning': planning, 'week_imports': imports}
    # Display-only view of the imported weeks for the report; the proposal keeps each import separate.
    view = {'jobs': jobs, 'groups': groups}
    canonical = ROOT / 'data/queue.json'
    delta = compare(json.loads(canonical.read_text()) if canonical.exists() else {}, view)
    from production_scope import effective_production
    scope = effective_production(view, config)
    text = (report(view, args.start, args.days, scope) if args.start is not None
            else planning_report(view, weeks, scope) + '\n## Week imports (proposal only; root applies)\n\n'
            + '\n'.join(f"- {i['week_start']}: {i['status']}" + (f" ({i['reason']})" if i['reason'] else '')
                        for i in imports) + '\n')
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.report.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(proposal, indent=2, ensure_ascii=False) + '\n')
    args.report.write_text(text)
    print(json.dumps({'entries': len(jobs), 'planning': planning, 'delta_vs_canonical_queue': delta,
                      'source_unchanged': True, 'proposal': str(args.output), 'proposal_only': True,
                      'week_imports': [{k: i.get(k) for k in ('week_start', 'inspection_start', 'status', 'reason')}
                                       for i in imports],
                      'production_scope': {k: len(scope[k]) for k in
                                           ('ordinary', 'exception_drafts', 'editorial_drafts', 'carousel_drafts',
                                            'held', 'excluded', 'notices')
                                           if k in scope}}, indent=2))

if __name__ == '__main__':
    main()

#!/usr/bin/env python3
"""Root-only additive adoption of the row-88 seasonal catalog associations.

Single-use route for the reviewed 19 October 2026 proposals: three inactive
candidate-hold catalog presentations (Dior Sakura, Louis Vuitton Afternoon Swim,
Nishane ANI), one historical production_jobs append on the existing inactive
Hermès Ambre Narguilé entry, and one four-product current-source supplement in
the full schedule intake. It clears historical association coverage only: no
product becomes active, categorised, cutout-ready or collection-eligible, and the
global intake inventory (checked_at, source, summary, products) is not refreshed.

Both writes go through state_patch.apply (orchestrator role, expected SHA-256,
lock, journal intent/applied, before-image backup, atomic replace) while holding
the category-roundups lock that every collection reader takes. The catalog is
written first; an interrupted run is recognised only when the catalog is exactly
the computed addition over the pinned bytes and the intake is still pinned, and
then completes. Any other mixed state holds. Proposal, evidence, review, original
and workbook pins are re-proved on every run, including replays.

    dry-run  validate everything in memory and report; writes nothing
    apply    root only: write catalog, then intake, read both back, then write
             the immutable receipt under data/state/catalog-association-adoptions/

Exit codes: 0 done; 2 held before this run changed any document or receipt (a
state_patch journal intent or backup may exist); 3 partial: this run changed a
document and then failed, the actual bytes are reported, and rerunning the same
apply resumes from them or holds.
"""
import argparse
import copy
import hashlib
import json
import os
import stat
import sys
import tempfile
from urllib.parse import urlsplit
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import scent_categories as sc

ROOT = Path(__file__).resolve().parents[1]
SCENT_CATALOG = 'data/state/scent-category-catalog.json'
FULL_INTAKE = 'data/state/full-perfumes-schedule-intake.json'
RECEIPTS = 'data/state/catalog-association-adoptions'
# Exact reviewed inputs; any other byte holds. A revised proposal needs a reviewed code change.
PINS = {
    # R2 (19 Oct 2026): catalog proposal and evidence re-attribute the Afternoon Swim Reddit/postimg
    # seller photograph (afternoon-swim-lv-forum-1) to an unknown forum photographer, not the brand.
    'catalog_proposal': 'f52b7558f6c8130d443bcaf5c4944d25d1141ea48311b913b7bb5b0c3f45d737',
    'intake_proposal': 'cbba25ff98bb77ef56b7b23f5a2d984c31b731d25e28c94508eaca63ea67403c',
    'evidence': '08bc6cbd317c8e98b838536165144c69afd7761a3f28e78ed743e97b8c76a28b',
    'workbook': 'b36a2126c91efc565a5fc57f462844885a95012507e9148097045c7b51a4a1d7',
}
CATALOG_SCHEMA = 'seasonal-catalog-associations-additive-r1'
INTAKE_SCHEMA = 'seasonal-source-intake-supplement-r1'
EVIDENCE_SCHEMA = 'seasonal-authentic-source-evidence-r1'
RECEIPT_SCHEMA = 'catalog-association-adoption-receipt-r1'
ASSIGNEE = 'Quentin'  # AGENTS r128
# Forum, marketplace and anonymous image hosts: media from them is never brand-official.
NON_OFFICIAL_HOSTS = ('reddit.com', 'redd.it', 'postimg.cc', 'imgur.com', 'ebay.com', 'ebayimg.com')
NEW_PRODUCT_KEYS = {'id', 'presentation_key', 'active', 'brand', 'name', 'subtitle', 'size', 'source_url',
                    'source_revision', 'production_jobs', 'categories', 'proposal_status', 'stock_status',
                    'bottle_references', 'identity_note', 'cutout', 'source_association_evidence'}
SUPPLEMENT_PRODUCT_KEYS = {'intake_key', 'resolved_product_id', 'existing_match_id', 'status', 'brand', 'name',
                           'subtitle', 'size', 'source_url', 'source_revision', 'source_references',
                           'historical_review', 'historical_source_binding', 'readiness', 'stock_status',
                           'category_candidate'}
PENDING_READINESS = {'catalog_association': 'proposed', 'active': False, 'reusable_cutout': 'not_ready',
                     'generation_or_delivery_authority': False}
LIMITS = [
    'Association coverage only: the three new presentations and Hermès Ambre Narguilé stay active:false, '
    'categories empty and cutout candidate_hold; none becomes collection-eligible or ready for rendering.',
    'No full-schedule refresh: intake checked_at, source, summary and products are unchanged; the supplement '
    'pins one current row (88) for four products only.',
    'Historical 2026-10-16 child associations authorize no campaign, restoration, generation, upload, '
    'stock claim or paid call.',
    'Collection layout/count, require_drive_library_for_planning and full-coverage planning checks are unchanged.',
]


class AdoptionHold(ValueError):
    """Refused before any write of this run; the catalog, intake and receipt are unchanged."""


class AdoptionPartial(RuntimeError):
    """Failed after this run changed a document; the bytes on disk are reported for reconciliation."""

    def __init__(self, reason, documents):
        super().__init__(reason)
        self.documents = documents


def hold(condition, reason):
    if not condition:
        raise AdoptionHold(reason)


def sha(data):
    return hashlib.sha256(data).hexdigest()


def serialize(doc):
    # Byte-identical to state_patch.apply, so computed after-hashes match the write.
    return (json.dumps(doc, ensure_ascii=False, indent=2) + '\n').encode()


def safe_path(root, rel):
    hold(isinstance(rel, str) and rel and not Path(rel).is_absolute(), f'Relative repository path required: {rel!r}')
    current = root
    for part in Path(rel).parts:
        hold(part not in ('..', '.', ''), f'Unsafe path: {rel}')
        current = current / part
        hold(not current.is_symlink(), f'Refusing symlinked path: {rel}')
    return current


def pinned_bytes(root, rel, digest, label):
    path = safe_path(root, rel)
    hold(path.is_file(), f'{label} missing: {rel}')
    data = path.read_bytes()
    hold(sha(data) == digest, f'{label} changed: {rel}')
    return data


def _non_official_host(url):
    host = (urlsplit(url).hostname or '').casefold() if isinstance(url, str) else ''
    return any(host == h or host.endswith('.' + h) for h in NON_OFFICIAL_HOSTS)


def _check_attribution(view, label):
    creator = view.get('creator')
    hold(isinstance(creator, str) and creator.strip(), f'{label}: {view.get("id")} has no creator attribution')
    if creator.strip().casefold() == 'brand official':
        hold(not any(_non_official_host(view.get(k)) for k in ('source_url', 'original_media_url')),
             f'{label}: {view.get("id")} is forum/seller media but is attributed to the brand')


# ---- per-file additive operations (also called by state_patch.merge under its lock) ----

def _pending_catalog_product(p):
    hold(isinstance(p, dict) and set(p) == NEW_PRODUCT_KEYS, 'New catalog entry has unexpected or missing fields')
    hold(isinstance(p['id'], str) and p['id'] and p['presentation_key'] == p['id'], 'New entry needs id == presentation_key')
    hold(p['active'] is False, f'{p["id"]}: new entry must stay active:false')
    hold(p['categories'] == {}, f'{p["id"]}: new entry must not claim category membership')
    hold(p['proposal_status'] == 'candidate_hold' and p['stock_status'] == 'not_verified', f'{p["id"]}: candidate_hold / not_verified required')
    jobs = p['production_jobs']
    hold(isinstance(jobs, list) and jobs and all(isinstance(j, str) and j for j in jobs) and len(set(jobs)) == len(jobs),
         f'{p["id"]}: production_jobs must be unique job ids')
    cutout = p['cutout']
    hold(isinstance(cutout, dict) and cutout.get('status') == 'candidate_hold' and cutout.get('release_ready') is False
         and cutout.get('candidate_cutout_path') is None and not {'path', 'sha256'} & set(cutout)
         and cutout.get('qa') == {'status': 'not_performed_no_cutout'} and cutout.get('generation_attempts') == 0,
         f'{p["id"]}: no cutout path, hash, release or QA claim allowed')


def _pending_supplement_product(p):
    hold(isinstance(p, dict) and set(p) == SUPPLEMENT_PRODUCT_KEYS, 'Supplement product has unexpected or missing fields')
    hold(isinstance(p['intake_key'], str) and p['intake_key'] and p['intake_key'] == p['resolved_product_id'] == p['existing_match_id'],
         'Supplement product must resolve to its own catalog id')
    hold(p['status'] == 'source_identity_candidate_cutout_pending' and p['readiness'] == PENDING_READINESS
         and p['stock_status'] == 'not_verified', f'{p["intake_key"]}: must stay cutout-pending without authority')
    hold(isinstance(p['category_candidate'], dict) and p['category_candidate'].get('status') == 'factual_candidate_not_new_active_membership',
         f'{p["intake_key"]}: category candidate cannot be active membership')


def _perfume_identities(products):
    from bottle_library import identity
    from product_types import product_type
    return {identity(p) for p in products if product_type(p) == 'perfume'}


def append_catalog(current, op):
    hold(isinstance(op, dict) and set(op) == {'adoption_id', 'new_products', 'append_production_jobs'}, 'Malformed catalog association operation')
    products = current.get('products')
    hold(isinstance(products, list), 'Catalog has no products list')
    ids = [p.get('id') for p in products]
    hold(len(ids) == len(set(ids)), 'Catalog already has duplicate ids')
    owner = {}
    for p in products:
        for job in p.get('production_jobs', []):
            owner.setdefault(job, p['id'])
    result = list(products)
    index = {pid: i for i, pid in enumerate(ids)}
    appends = op['append_production_jobs']
    hold(isinstance(appends, list) and len({a.get('product_id') for a in appends}) == len(appends), 'Malformed job appends')
    for change in appends:
        hold(isinstance(change, dict) and set(change) == {'product_id', 'expected_product_sha256', 'jobs'}, 'Malformed job append')
        i = index.get(change['product_id'])
        hold(i is not None, f'Unknown catalog product: {change["product_id"]}')
        hold(sc.digest(products[i]) == change['expected_product_sha256'], f'{change["product_id"]} changed since the proposal')
        jobs = change['jobs']
        hold(isinstance(jobs, list) and jobs and all(isinstance(j, str) and j for j in jobs) and len(set(jobs)) == len(jobs), 'Malformed appended jobs')
        for job in jobs:
            hold(job not in owner, f'Job already associated with {owner.get(job)}: {job}')
            owner[job] = change['product_id']
        result[i] = {**products[i], 'production_jobs': [*products[i].get('production_jobs', []), *jobs]}
    seen = _perfume_identities(products)
    from bottle_library import identity
    new = op['new_products']
    hold(isinstance(new, list) and new, 'No new products')
    for p in new:
        _pending_catalog_product(p)
        hold(p['id'] not in index, f'Catalog id already exists: {p["id"]}')
        key = identity(p)
        hold(key not in seen, f'Exact presentation already exists: {p["id"]}')
        seen.add(key); index[p['id']] = len(result)
        for job in p['production_jobs']:
            hold(job not in owner, f'Job already associated with {owner.get(job)}: {job}')
            owner[job] = p['id']
        result.append(p)
    return {**current, 'products': result}


def append_supplement(current, op):
    hold(isinstance(op, dict) and set(op) == {'adoption_id', 'supplement'}, 'Malformed source supplement operation')
    supplement = op['supplement']
    hold(isinstance(supplement, dict) and set(supplement) == {'id', 'schema', 'proposal', 'current_source', 'products'}
         and supplement['id'] == op['adoption_id'], 'Malformed source supplement')
    existing = current.get('source_supplements', [])
    hold(isinstance(existing, list) and all(s.get('id') != supplement['id'] for s in existing), 'Supplement already present')
    keys = {p.get('intake_key') for group in ('products', 'missing_products') for p in current.get(group, [])}
    keys |= {p.get('intake_key') for s in existing for p in s.get('products', [])}
    hold(isinstance(supplement['products'], list) and supplement['products'], 'Supplement has no products')
    for p in supplement['products']:
        _pending_supplement_product(p)
        hold(p['intake_key'] not in keys, f'Intake key already present: {p["intake_key"]}')
        keys.add(p['intake_key'])
    return {**current, 'source_supplements': [*existing, supplement]}


# ---- cross-document proof ----

def _source_row(root, source):
    data = pinned_bytes(root, source['workbook']['path'], PINS['workbook'], 'Workbook snapshot')
    hold(source['workbook']['sha256'] == PINS['workbook'] == sha(data), 'Workbook pin mismatch')
    row = source['source_row']
    hold(isinstance(row, int) and source['assignment_cell'] == f'D{row}' and source['source_cell'] == f'E{row}',
         'Assignment/product cells must be D/E of the pinned row')
    import openpyxl
    from read_schedule import raw_cells
    workbook = openpyxl.load_workbook(safe_path(root, source['workbook']['path']), read_only=True, data_only=True, keep_links=False)
    try:
        hold(source['source_tab'] in workbook.sheetnames, 'Source tab missing')
        values = next(workbook[source['source_tab']].iter_rows(min_row=row, max_row=row, values_only=True), ())
        cells = raw_cells(values)
    finally:
        workbook.close()
    hold(cells == source['raw_row'], f'Workbook row {row} differs from the pinned raw row')
    hold(len(cells) > 4 and cells[3] == source['raw_assignment'] and str(cells[3]).strip() == ASSIGNEE,
         f'Row {row} is not assigned to {ASSIGNEE}')
    hold(cells[4] == source['raw_product_topic'], f'Row {row} product cell differs')
    hold(str(cells[0])[:10] == source['date'] and str(cells[2]).casefold() == source['slot']
         and source['job_id'] == f'{source["date"]}-{source["slot"]}', 'Row date/slot/job mismatch')


def _check(root, config, cp, ip, ev):
    source = cp['source']
    hold(ip['current_source'] == source and ev['source'] == source, 'Proposals and evidence pin different source rows')
    hold(config.get('source_file_id') == source['source_file_id'], 'Source file id is not the configured workbook')
    _source_row(root, source)
    cfg = config['category_roundups']
    hold(cfg.get('catalog') == SCENT_CATALOG and cfg.get('full_schedule_intake') == FULL_INTAKE, 'Configured catalog/intake paths changed')
    hold(cp.get('preserve_existing_product_bytes_semantically') is True and cp.get('no_activation_or_asset_registration') is True
         and ip.get('global_source_and_freshness_unchanged') is True and ip.get('four_pending_cutouts_explicit') is True
         and ip.get('no_full_sheet_refresh_claim') is True, 'Proposal scope flags missing')
    hold(all(a.get('preserve_all_other_fields') is True for a in cp['append_production_jobs']), 'Append must preserve other fields')
    ref = {k: v for k, v in source.items() if k != 'raw_row'}
    new = {p['id']: p for p in cp['new_products']}
    appended = {a['product_id']: a['jobs'] for a in cp['append_production_jobs']}
    supplement = {p['intake_key']: p for p in ip['append_products']}
    presentations = {p['id']: p for p in ev['presentations']}
    hold(len(supplement) == len(ip['append_products']) == 4 and set(supplement) == set(new) | set(appended) == set(presentations)
         and not set(new) & set(appended), 'Exactly four distinct presentations must be mapped across proposals and evidence')
    fragments, jobs = [], []
    for pid, sp in supplement.items():
        refs = sp['source_references']
        hold(len(refs) == 1 and {k: v for k, v in refs[0].items() if k != 'source_product_fragment'} == ref,
             f'{pid}: source reference must be the pinned current row')
        fragment = refs[0]['source_product_fragment']
        hold(isinstance(fragment, str) and fragment and fragment in source['raw_product_topic'], f'{pid}: fragment not in the source cell')
        fragments.append(fragment)
        binding = sp['historical_source_binding']
        job = binding['job']
        hold(binding['parent_job_id'] == source['job_id'] and job == f'{source["job_id"]}--{binding["product_selection"]["slug"]}',
             f'{pid}: historical child is not of the pinned row')
        review_ref = sp['historical_review']
        review = json.loads(pinned_bytes(root, review_ref['path'], review_ref['sha256'], f'{pid} review'))
        hold(review_ref['path'] == f'data/state/reviews/{job}.json' and review.get('source_binding') == binding
             and review.get('product_type', 'perfume') == 'perfume', f'{pid}: review binding differs')
        evidence = presentations[pid]
        hold(evidence['job'] == job and evidence['review'] == review_ref, f'{pid}: evidence binds another job/review')
        for view in evidence['authentic_views']:
            pinned_bytes(root, view['path'], view['sha256'], f'{pid} original')
            _check_attribution(view, f'{pid} original')
        evidence_views = {view['id']: view for view in evidence['authentic_views']}
        catalog_jobs = new[pid]['production_jobs'] if pid in new else appended[pid]
        hold(catalog_jobs == [job], f'{pid}: catalog association must be exactly its historical child job')
        jobs.append(job)
        if pid in new:
            p = new[pid]
            hold(p['source_association_evidence'] == {'review': review_ref, 'current_source': {**ref, 'source_product_fragment': fragment}},
                 f'{pid}: catalog source evidence differs from the supplement')
            references = p['bottle_references']
            for view in references.get('views', []):
                pinned_bytes(root, view['path'], view['sha256'], f'{pid} reference view')
                _check_attribution(view, f'{pid} reference view')
                twin = evidence_views.get(view.get('id'), {})
                hold(all(twin.get(k) == view.get(k) for k in ('path', 'sha256', 'creator', 'source_url', 'original_media_url')),
                     f'{pid}: reference view {view.get("id")} differs from the evidence (path, hash or attribution)')
            for asset in p['cutout']['source_assets']:
                pinned_bytes(root, asset['path'], asset['sha256'], f'{pid} cutout source')
            hold(set(p['cutout']['source_hashes']) == {a['sha256'] for a in p['cutout']['source_assets']}, f'{pid}: source hashes unbound')
            packaging = references.get('packaging_research') or {}
            if packaging.get('report_path'):
                pinned_bytes(root, packaging['report_path'], packaging['report_sha256'], f'{pid} packaging report')
    hold(len(set(fragments)) == 4 and len(set(jobs)) == 4, 'Four distinct source mentions and child jobs required')
    return jobs


def _validate(root, cfg, jobs, ids, cat_before, cat_after, int_before, int_after):
    import bottle_library as bl
    before = [m['job'] for m in bl.coverage(cat_before, root, intake=int_before)]
    after = [m['job'] for m in bl.coverage(cat_after, root, intake=int_after)]
    hold(all(job in before for job in jobs), 'The four historical jobs are not missing before adoption')
    remaining = [job for job in before if job not in jobs]
    hold(sorted(after) == sorted(remaining), 'Adoption must clear exactly the four jobs and add no coverage gap')
    good_before, _ = sc.inventory(cat_before, cfg, root)
    good_after, pending_after = sc.inventory(cat_after, cfg, root)
    eligible = [p['id'] for p in good_before]
    hold([p['id'] for p in good_after] == eligible, 'Collection-eligible products changed')
    pending = {p['id'] for p in pending_after}
    hold(set(ids) <= pending, 'An adopted presentation became eligible')
    bl.inventory(cat_after, cfg, root)  # duplicate exact presentations raise
    return {'cleared_jobs': jobs, 'missing_before': len(before), 'missing_after': len(after),
            'eligible_count': len(eligible), 'eligible_ids_sha256': sc.digest(eligible), 'eligible_ids_unchanged': True}


def _classify(data, pin, op, merge, strip):
    """'before' when pinned, 'after' when exactly the computed addition over the pinned bytes."""
    if sha(data) == pin:
        doc = json.loads(data)
        hold(serialize(doc) == data, 'Pinned document is not in canonical form; adoption would rewrite unrelated bytes')
        return 'before', doc
    try:
        doc = json.loads(data)
        base = strip(copy.deepcopy(doc), op)
    except (AdoptionHold, KeyError, TypeError, ValueError, IndexError):
        return 'other', None
    if base is None or sha(serialize(base)) != pin or serialize(merge(base, op)) != data:
        return 'other', None
    return 'after', base


def _strip_catalog(doc, op):
    n = len(op['new_products'])
    products = doc['products']
    if products[-n:] != op['new_products']:
        return None
    products = products[:-n]
    for change in op['append_production_jobs']:
        p = next(p for p in products if p['id'] == change['product_id'])
        k = len(change['jobs'])
        if p['production_jobs'][-k:] != change['jobs']:
            return None
        p['production_jobs'] = p['production_jobs'][:-k]
    doc['products'] = products
    return doc


def _strip_intake(doc, op):
    supplements = doc.get('source_supplements')
    if not supplements or supplements[-1] != op['supplement']:
        return None
    if len(supplements) == 1:
        del doc['source_supplements']
    else:
        doc['source_supplements'] = supplements[:-1]
    return doc


def _load(root, catalog_proposal, intake_proposal, evidence):
    docs = {}
    for label, (rel, digest) in {'catalog_proposal': catalog_proposal, 'intake_proposal': intake_proposal, 'evidence': evidence}.items():
        hold(digest == PINS[label], f'{label} is not the reviewed proposal')
        docs[label] = json.loads(pinned_bytes(root, rel, digest, label))
    cp, ip, ev = docs['catalog_proposal'], docs['intake_proposal'], docs['evidence']
    hold(cp.get('schema') == CATALOG_SCHEMA and ip.get('schema') == INTAKE_SCHEMA and ev.get('schema') == EVIDENCE_SCHEMA, 'Unexpected proposal schema')
    return cp, ip, ev


def plan(root, catalog_proposal, intake_proposal, evidence, expect_catalog, expect_intake):
    root = Path(root).resolve()
    cp, ip, ev = _load(root, catalog_proposal, intake_proposal, evidence)
    hold(cp['expected_catalog'] == {'path': SCENT_CATALOG, 'sha256': expect_catalog}
         and cp['expected_intake'] == ip['expected_intake'] == {'path': FULL_INTAKE, 'sha256': expect_intake},
         'Expected catalog/intake pins differ from the proposals')
    config = json.loads(safe_path(root, 'config/workflow.json').read_text())
    jobs = _check(root, config, cp, ip, ev)
    adoption_id = f'catalog-associations-{catalog_proposal[1][:12]}-{intake_proposal[1][:12]}'
    catalog_op = {'adoption_id': adoption_id, 'new_products': cp['new_products'],
                  'append_production_jobs': [{k: a[k] for k in ('product_id', 'expected_product_sha256', 'jobs')} for a in cp['append_production_jobs']]}
    intake_op = {'adoption_id': adoption_id, 'supplement': {
        'id': adoption_id, 'schema': INTAKE_SCHEMA,
        'proposal': {'path': intake_proposal[0], 'sha256': intake_proposal[1]},
        'current_source': ip['current_source'], 'products': ip['append_products']}}
    cat_state, cat_before = _classify(pinned_or_read(root, SCENT_CATALOG), expect_catalog, catalog_op, append_catalog, _strip_catalog)
    int_state, int_before = _classify(pinned_or_read(root, FULL_INTAKE), expect_intake, intake_op, append_supplement, _strip_intake)
    state = {('before', 'before'): 'fresh', ('after', 'before'): 'resume', ('after', 'after'): 'adopted'}.get((cat_state, int_state))
    hold(state, f'Catalog is {cat_state} and intake is {int_state}; mixed or unrelated state needs reconciliation')
    cat_after, int_after = append_catalog(cat_before, catalog_op), append_supplement(int_before, intake_op)
    ids = [p['id'] for p in cp['new_products']] + [a['product_id'] for a in cp['append_production_jobs']]
    validation = _validate(root, config['category_roundups'], jobs, ids, cat_before, cat_after, int_before, int_after)
    return {'state': state, 'adoption_id': adoption_id, 'catalog_op': catalog_op, 'intake_op': intake_op,
            'core': {'schema': RECEIPT_SCHEMA, 'adoption_id': adoption_id,
                     'proposals': {'catalog': {'path': catalog_proposal[0], 'sha256': catalog_proposal[1]},
                                   'intake': {'path': intake_proposal[0], 'sha256': intake_proposal[1]},
                                   'evidence': {'path': evidence[0], 'sha256': evidence[1]}},
                     'source': {k: cp['source'][k] for k in ('workbook', 'source_file_id', 'source_tab', 'source_row', 'source_cell',
                                                             'assignment_cell', 'raw_assignment', 'job_id')},
                     'catalog': {'path': SCENT_CATALOG, 'before_sha256': expect_catalog, 'after_sha256': sha(serialize(cat_after))},
                     'intake': {'path': FULL_INTAKE, 'before_sha256': expect_intake, 'after_sha256': sha(serialize(int_after))},
                     'added_inactive_products': [p['id'] for p in cp['new_products']],
                     'appended_production_jobs': catalog_op['append_production_jobs'],
                     'supplement_products': [p['intake_key'] for p in ip['append_products']],
                     'validation': validation, 'limits': LIMITS}}


def pinned_or_read(root, rel):
    path = safe_path(root, rel)
    hold(path.is_file(), f'Missing {rel}')
    return path.read_bytes()


def _receipt_rel(core):
    return f'{RECEIPTS}/{core["adoption_id"]}.json'


def _existing_receipt(root, core):
    """None when absent; the matching saved receipt otherwise. Anything else holds.

    The full final path is checked component by component (no symlink anywhere, a dangling
    one included) and the leaf must be a regular file with a single link, opened without
    following links, so a moved or aliased receipt can never be replayed as this adoption.
    """
    rel = _receipt_rel(core)
    final = safe_path(root, rel)
    if not os.path.lexists(final):
        return None
    try:
        fd = os.open(final, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)  # never block on a FIFO
    except OSError as exc:
        raise AdoptionHold(f'Receipt is not a readable regular file: {rel}') from exc
    info = os.fstat(fd)
    if not (stat.S_ISREG(info.st_mode) and info.st_nlink == 1):
        os.close(fd)
        raise AdoptionHold(f'Receipt is not a single-link regular file: {rel}')
    with os.fdopen(fd, 'rb') as f:
        data = f.read()
    try:
        saved = json.loads(data)
    except ValueError as exc:
        raise AdoptionHold(f'Receipt is not valid JSON: {rel}') from exc
    # Validation counts may move with later unrelated reviews; identity and hashes may not.
    ignored = ('adopted_at', 'basis', 'validation')
    hold(isinstance(saved, dict) and {k: v for k, v in saved.items() if k not in ignored} == {k: v for k, v in core.items() if k not in ignored},
         f'Existing receipt differs from this adoption: {rel}')
    return saved


def _receipt(root, core, basis):
    if _existing_receipt(root, core) is not None:
        return 'existing', _receipt_rel(core)
    folder = safe_path(root, RECEIPTS)
    folder.mkdir(parents=True, exist_ok=True)
    final = safe_path(root, _receipt_rel(core))
    data = serialize({**core, 'basis': basis, 'adopted_at': datetime.now(timezone.utc).isoformat()})
    fd, tmp = tempfile.mkstemp(prefix='.' + final.name + '.', dir=folder)
    try:
        with os.fdopen(fd, 'wb') as f:
            f.write(data); f.flush(); os.fsync(f.fileno())
        os.link(tmp, final)  # exclusive: never replaces an existing receipt
    finally:
        Path(tmp).unlink(missing_ok=True)
    return 'written', _receipt_rel(core)


def _preflight_receipt(root, core, state):
    """Before any write: a fresh run may not find a receipt; a resume or replay may find only this one."""
    saved = _existing_receipt(root, core)
    hold(saved is None or state == 'adopted',
         f'A receipt exists but the documents are {state}; reconcile before adopting: {_receipt_rel(core)}')
    return 'existing' if saved is not None else 'absent'


def _document_states(root, core):
    """Actual bytes now: 'pinned' (before), 'adopted' (computed after), 'other' or 'unreadable'."""
    states = {}
    for label, rel in (('catalog', SCENT_CATALOG), ('intake', FULL_INTAKE)):
        try:
            digest = sha(pinned_or_read(root, rel))
        except (AdoptionHold, OSError):
            states[label] = {'path': rel, 'state': 'unreadable', 'sha256': None}
            continue
        state = {core[label]['before_sha256']: 'pinned', core[label]['after_sha256']: 'adopted'}.get(digest, 'other')
        states[label] = {'path': rel, 'state': state, 'sha256': digest}
    final = root / _receipt_rel(core)
    states['receipt'] = {'path': _receipt_rel(core), 'present': os.path.lexists(final)}
    return states


def run(root, catalog_proposal, intake_proposal, evidence, expect_catalog, expect_intake, apply=False, basis=''):
    root = Path(root).resolve()
    if not apply:
        result = plan(root, catalog_proposal, intake_proposal, evidence, expect_catalog, expect_intake)
        receipt = _preflight_receipt(root, result['core'], result['state'])
        return {'status': 'dry_run', 'state': result['state'], 'receipt_preflight': receipt, **result['core']}
    hold(basis.strip(), 'Record a basis (why this adoption is made)')
    import state_patch
    with sc.locked(root):  # every collection reader holds this lock
        result = plan(root, catalog_proposal, intake_proposal, evidence, expect_catalog, expect_intake)
        core, state = result['core'], result['state']
        _preflight_receipt(root, core, state)
        # Everything above is validation: a failure there is an AdoptionHold with nothing written.
        start = _document_states(root, core)
        writes = []
        try:
            if state == 'fresh':
                state_patch.apply(root / SCENT_CATALOG, 'orchestrator', {'append_catalog_associations': result['catalog_op']},
                                  root, expect_sha256=expect_catalog, basis=basis)
                writes.append(SCENT_CATALOG)
            hold(sha(pinned_or_read(root, SCENT_CATALOG)) == core['catalog']['after_sha256'], 'Catalog readback differs')
            if state in ('fresh', 'resume'):
                state_patch.apply(root / FULL_INTAKE, 'orchestrator', {'append_source_supplement': result['intake_op']},
                                  root, expect_sha256=expect_intake, basis=basis)
                writes.append(FULL_INTAKE)
            hold(sha(pinned_or_read(root, FULL_INTAKE)) == core['intake']['after_sha256'], 'Intake readback differs')
            receipt, path = _receipt(root, core, basis)
        except Exception as exc:
            now = _document_states(root, core)
            if now == start:  # state_patch refused before replacing anything (stale pin, lock timeout, ...)
                raise AdoptionHold(f'{exc} (no document or receipt changed by this run)') from exc
            raise AdoptionPartial(f'{type(exc).__name__}: {exc}', now) from exc
    return {'status': 'adopted' if writes else 'already_adopted', 'state': state, 'writes': writes,
            'receipt': {'status': receipt, 'path': path}, **core}


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('command', choices=['dry-run', 'apply'])
    parser.add_argument('--root', default=str(ROOT))
    parser.add_argument('--catalog-proposal', required=True)
    parser.add_argument('--catalog-proposal-sha256', required=True)
    parser.add_argument('--intake-proposal', required=True)
    parser.add_argument('--intake-proposal-sha256', required=True)
    parser.add_argument('--evidence', required=True)
    parser.add_argument('--evidence-sha256', required=True)
    parser.add_argument('--expect-catalog-sha256', required=True)
    parser.add_argument('--expect-intake-sha256', required=True)
    parser.add_argument('--basis', default='')
    a = parser.parse_args()
    try:
        result = run(a.root, (a.catalog_proposal, a.catalog_proposal_sha256), (a.intake_proposal, a.intake_proposal_sha256),
                     (a.evidence, a.evidence_sha256), a.expect_catalog_sha256, a.expect_intake_sha256,
                     apply=a.command == 'apply', basis=a.basis)
    except AdoptionPartial as exc:
        # Exit 3: this run changed at least one document. Do not edit files by hand: rerun the same
        # apply, which classifies the bytes (resume after the catalog, already_adopted after both)
        # and completes or holds; a document reported 'other' needs root reconciliation first.
        print(json.dumps({'status': 'partial', 'reason': str(exc), 'documents': exc.documents,
                          'recovery': 'Rerun the same apply command; it resumes from the actual bytes or holds.'},
                         ensure_ascii=False, indent=2)); sys.exit(3)
    except (ValueError, OSError) as exc:
        # Exit 2: refused before this run changed the catalog, intake or receipt (validation, stale
        # pins, lock timeout). state_patch may have left a journal intent line or before-image backup.
        print(json.dumps({'status': 'held', 'reason': str(exc), 'documents_changed_by_this_run': False},
                         ensure_ascii=False, indent=2)); sys.exit(2)
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == '__main__':
    main()

"""Opt-in cloud-derived source for re-cropping existing ordinary (non-card) format exports in place.

Same evidence model as cloud_derived_half_card, whose pin/current/lineage/target-body/completed
helpers are reused: the source is a CURRENT same-job, same-photo cloud_verified ordinary export
plus locally downloaded bytes with that exact hash. It is a branded derivative, never an original
master: no verify_chain, no binding claim, no quality pass. The exporter classifies every crop against
the measured baked_logo_box: wholly retained => source pixels only; wholly excluded => exactly one
authentic pinned-logo overlay; partially clipped => refused before any write. Cards, notes and video are never targets.

Descriptor (immutable JSON pinned by {path, sha256}):
  revision            'cloud-derived-ordinary-r1'
  job, photo_role     photo_role 'studio_alt' (box + perfume) only for now
  source              as the half card source, plus REQUIRED raw_download {id, sha256, bytes, evidence}:
                      id/sha256/bytes equal source remote_id/sha256/bytes; evidence {path, sha256} pins root's
                      raw-download audit LIST; exactly one record whose metadata.id is the source remote ID must
                      match file/folder/parent IDs, file_size_bytes, local path, sha256 and decoded size
  targets             non-empty list of the photo's existing ordinary files: slot (<role>:<format>),
                      transfer_id, remote_id, parent_id, sha256, bytes, destination_name, receipt_digest
  original_lineage    as the half card
  inherited_defects   {source: [...], targets: {slot: [...]}}; must include every defect the journal records
  quality_pass_claimed false
Cohort source rule: the source slot's owner must be the pinned cloud_verified transfer. Only when the
source slot is itself a listed target already replaced through this descriptor may the owner be that
exact in-place successor (same remote ID/parent, previous == pinned receipt, target body == pinned source
target, bytes == the unique first-try manifest member for this descriptor under verified first-try authority),
and the pinned receipt must still be the retained immutable cloud_verified row. Any other owner fails closed.
"""
import json, os, sqlite3
from contextlib import closing
from pathlib import Path
from PIL import Image
import cloud_derived_half_card as half
from cloud_derived_half_card import check_target_body, journal_defects, lineage, pin, receipt_digest

REVISION = 'cloud-derived-ordinary-r1'
KEY = 'cloud_derived_ordinary'
PHOTO_ROLES = {'studio_alt': 'studio_alt'}
KEYS = {'': {'revision', 'job', 'photo_role', 'source', 'targets', 'original_lineage', 'inherited_defects', 'quality_pass_claimed'},
        'source': half.KEYS['source'] | {'raw_download'}, 'original_lineage': half.KEYS['original_lineage']}


def require(ok, msg):
    if not ok: raise ValueError('Cloud-derived ordinary source: ' + msg)


def slot(photo_role, fmt): return f'{PHOTO_ROLES[photo_role]}:{fmt}'


def source_receipt(root, c, job, s, targets, pinned_descriptor):
    """Pinned current owner, or this descriptor's exact in-place successor when the source slot is a listed target."""
    from desktop_name_migration import require_current_identity_owner
    rows = c.execute('SELECT t.* FROM desktop_slots s JOIN desktop_transfers t ON t.id=s.transfer_id WHERE s.job=? AND s.slot=?', (job, s['slot'])).fetchall()
    if s['slot'] not in targets or (len(rows) == 1 and rows[0]['id'] == s['transfer_id']): return half.current(c, job, s, 'source')
    effective = half.current(c, job, s, 'source', owned=False)
    require(len(rows) == 1 and rows[0]['status'] in ('handed_to_drive', 'cloud_verified'), 'source slot owner changed')
    row = rows[0]; body = json.loads(row['body']); proof = body.get(KEY) or {}; t = proof.get('target') or {}
    require(proof.get('revision') == REVISION and proof.get('descriptor') == {'path': pinned_descriptor['path'], 'sha256': pinned_descriptor['sha256']} and proof.get('generation_chain_verified') is False
            and t.get('slot') == s['slot'] and t.get('transfer_id') == s['transfer_id'] and t.get('receipt_digest') == s['receipt_digest'], "source slot owner is not this descriptor's successor")
    require(row['job'] == job and row['slot'] == s['slot'] and body.get('job') == job and body.get('slot') == s['slot'] and body.get('sha256') == row['sha256'] and body.get('phase') == 'handed'
            and body.get('remote_id') == s['remote_id'] and body.get('parent_id') == s['parent_id'] and isinstance(body.get('previous'), dict) and receipt_digest(body['previous']) == s['receipt_digest'],
            'source successor did not replace the pinned source in place')
    require_current_identity_owner(c, row['id'], s['remote_id'])
    # Successor bytes must be the unique first-try manifest member authorized for this descriptor, and the body must
    # replace the pinned source file itself (name/destination/preimage) per the pinned source target.
    import first_try_delivery as ftd
    marker = body.get('first_try_delivery') or {}
    require(marker.get('revision') == ftd.REVISION, 'source successor lacks first-try delivery authority')
    ftd.authority(root, marker.get('authorization') or {}); m = json.loads(ftd.pin(root, marker.get('manifest')).read_text())
    hits = [x for x in m.get('exports', []) if isinstance(x, dict) and x.get('job') == job and x.get('asset_id') == body.get('asset_id') and x.get('slot') == s['slot']]
    require(len(hits) == 1 and isinstance(hits[0].get(KEY), dict) and {k: hits[0][KEY].get(k) for k in ('path', 'sha256')} == proof['descriptor']
            and hits[0].get('sha256') == body['sha256'] and hits[0].get('bytes') == body.get('bytes'), 'source successor bytes are not the authorized manifest member for this descriptor')
    out, out_content = ftd.delivered_pin(root, {'path': hits[0]['path'], 'sha256': hits[0]['sha256']})
    require(out == Path(str(body.get('source'))).resolve() and out_content.stat().st_size == body['bytes'], 'source successor path/bytes differ from the authorized member')
    require(t == {**targets[s['slot']], 'destination': effective['destination']}, 'source successor target differs from the pinned source target')
    check_target_body(proof, body)
    return effective


def raw_audit(root, raw, s, path, dims):
    """Root's pinned raw-download audit (JSON list): exactly one record for the source ID, matching folder/parent/bytes/path/hash/size."""
    audit = json.loads(pin(root, raw['evidence']).read_text()); g = lambda d, k: d.get(k) if isinstance(d, dict) else None
    hits = [x for x in audit if g(g(x, 'metadata'), 'id') == s['remote_id']] if isinstance(audit, list) else []
    require(len(hits) == 1, 'raw download audit must hold exactly one record for the source remote ID')
    x = hits[0]; m = x['metadata']; local = x.get('path')
    require(g(g(x, 'file'), 'id') == s['remote_id'] and g(g(x, 'folder'), 'id') == s['parent_id'] and m.get('parent_ids') == [s['parent_id']]
            and m.get('file_size_bytes') == s['bytes'] and x.get('sha256') == s['sha256'] and x.get('size') == dims
            and isinstance(local, str) and (Path(root) / local).resolve() == Path(path).resolve(), 'raw download audit differs from the pinned source ID/folder/bytes/hash/path/dimensions')


def baked_logo(crop, logo):
    """Measured burned-in logo wholly inside the crop => keep source pixels; wholly outside => one authentic overlay; partial => refuse."""
    inside = crop[0] <= logo[0] and crop[1] <= logo[1] and logo[2] <= crop[2] and logo[3] <= crop[3]
    disjoint = logo[2] <= crop[0] or logo[0] >= crop[2] or logo[3] <= crop[1] or logo[1] >= crop[3]
    require(inside or disjoint, 'crop %s partially clips the measured baked logo %s; no synthetic erasure' % (list(crop), list(logo)))
    return 'retained_source_pixels' if inside else 'excluded_authentic_overlay'


def resolve(root, pinned_descriptor, job, photo_role, target_slot):
    root = Path(root)
    d = json.loads(pin(root, pinned_descriptor).read_text())
    require(isinstance(d, dict) and all(isinstance(d.get(k) if k else d, dict) for k in KEYS) and isinstance(d.get('targets'), list) and d['targets'], 'malformed descriptor')
    for k, keys in KEYS.items():
        require(set(d.get(k) if k else d) == keys, 'malformed descriptor section %r' % (k or 'root'))
    require(d['revision'] == REVISION and d['quality_pass_claimed'] is False, 'revision/quality claim differs')
    require(d['job'] == job and d['photo_role'] == photo_role and photo_role in PHOTO_ROLES, 'job/photo role differs')
    s, role = d['source'], PHOTO_ROLES[photo_role]
    ordinary = lambda v: isinstance(v, str) and v.partition(':')[0] == role and v.partition(':')[2] in half.FORMATS
    targets = {}
    for x in d['targets']:
        require(isinstance(x, dict) and set(x) == half.KEYS['target'] and ordinary(x['slot']) and x['slot'] not in targets, 'targets must be distinct same-photo ordinary formats (cards/notes/video excluded)')
        targets[x['slot']] = x
    require(ordinary(s['slot']) and target_slot in targets, 'source/target must be pinned same-photo ordinary formats')
    for x in targets.values():
        same = x['slot'] == s['slot']
        require(x['parent_id'] == s['parent_id'] and (x['transfer_id'] == s['transfer_id']) == same and (x['remote_id'] == s['remote_id']) == same
                and (not same or all(x[k] == s[k] for k in ('sha256', 'bytes', 'receipt_digest'))), 'targets must be distinct from the source in one folder, or exactly the pinned source slot')
    require(len({x['remote_id'] for x in targets.values()}) == len(targets), 'target remote IDs must be distinct')
    defects, listed = d['inherited_defects'], lambda v: isinstance(v, list) and all(isinstance(i, str) and i for i in v)
    require(isinstance(defects, dict) and set(defects) == {'source', 'targets'} and listed(defects['source']) and isinstance(defects['targets'], dict)
            and set(defects['targets']) == set(targets) and all(listed(v) for v in defects['targets'].values()), 'inherited defects malformed')
    raw = s['raw_download']
    require(isinstance(raw, dict) and set(raw) == {'id', 'sha256', 'bytes', 'evidence'} and [raw['id'], raw['sha256'], raw['bytes']] == [s['remote_id'], s['sha256'], s['bytes']], 'raw download proof differs from the pinned source')
    # Local downloaded bytes are exactly the journal's recorded export (or, once cleanup removed that copy, its exact
    # Drive copy; the separately pinned raw readback stays the proof of what Drive held).
    import delivered_bytes
    recorded = Path(s['path']) if Path(s['path']).is_absolute() else root / s['path']
    if os.path.lexists(recorded):
        path = content = pin(root, s)
    else:  # recorded path for the audit and descriptors; content only for reads
        try:
            content = delivered_bytes.verified(root, s['path'], s['sha256'])
        except delivered_bytes.Unavailable as exc:
            raise ValueError('pinned file missing or symlinked: ' + str(exc)) from exc
        path = recorded.resolve()
    require(content.stat().st_size == s['bytes'], 'source byte count differs')
    sizes = json.loads((root / 'config/export-profiles.json').read_text())['profiles']
    require(tuple(sorted(sizes)) == tuple(sorted(half.FORMATS)), 'export profiles differ from the seven ordinary formats')
    with Image.open(content) as im: im.load(); dims = list(im.size)
    require(dims == list(s['dimensions']) == list(sizes[s['slot'].partition(':')[2]]['size']), 'source dimensions differ')
    raw_audit(root, raw, s, path, dims)
    db = root / 'data/state/dashboard.sqlite3'; require(db.is_file() and not db.is_symlink(), 'journal database missing')
    with closing(sqlite3.connect(db.resolve().as_uri() + '?mode=ro', uri=True)) as c:
        c.row_factory = sqlite3.Row
        t = targets[target_slot]; src = source_receipt(root, c, job, s, targets, pinned_descriptor); old = half.current(c, job, t, 'target')
    require(old.get('destination_name') == t['destination_name'], 'target filename differs')
    for kind, body, allowed in (('source', src, defects['source']), ('target', old, defects['targets'][target_slot])):
        require(set(journal_defects(body)) <= set(allowed), kind + ' descriptor omits recorded journal defects')
    return {'revision': REVISION, 'status': 'cloud_derived_ordinary_source_not_original_master', 'descriptor': {'path': pinned_descriptor['path'], 'sha256': pinned_descriptor['sha256']},
            'job': job, 'photo_role': photo_role,
            'source': {'kind': 'cloud_verified_ordinary_export', 'path': str(path), 'sha256': s['sha256'], 'bytes': s['bytes'], 'dimensions': dims, 'slot': s['slot'], 'transfer_id': s['transfer_id'],
                       'remote_id': s['remote_id'], 'parent_id': s['parent_id'], 'receipt_digest': s['receipt_digest'], 'raw_download': raw, 'branded': True, 'is_original_master': False},
            'target': {'slot': target_slot, 'transfer_id': t['transfer_id'], 'remote_id': t['remote_id'], 'parent_id': t['parent_id'], 'sha256': t['sha256'], 'bytes': t['bytes'],
                       'destination': old['destination'], 'destination_name': t['destination_name'], 'receipt_digest': t['receipt_digest']},
            'original_lineage': lineage(root, d['original_lineage'], job, photo_role),
            'inherited_defects': ['Inherited from cloud-derived ordinary source: ' + x for x in defects['source']] + ['Inherited from replaced export: ' + x for x in defects['targets'][target_slot]],
            'original_master': False, 'generation_chain_verified': False, 'quality_pass_claimed': False}


def advisory(size, geom, group, basis=None):
    """Recorded facts about the genuine crop; appended as defects, never a gate or a pass.
    A group_box_basis marks a visible-source group proxy: the complete box+bottle group is recorded unknown, never invented."""
    crop, out = geom['crop_box_pixels'], geom['output_size']; defects = []
    if geom['upscaled']: defects.append('Upscaled from native crop %dx%d of a delivered derivative (not the original master).' % tuple(geom['native_content_size']))
    if group is None: return None, defects
    residual = [round(((group[i] + group[i + 2]) / 2 - crop[i]) * out[i] / (crop[i + 2] - crop[i]) - out[i] / 2, 1) for i in (0, 1)]
    ok = all(abs(residual[i]) <= max(2, out[i] * .01) for i in (0, 1))
    label = 'box+bottle group' if basis is None else 'visible-source group proxy'
    if not ok: defects.append('Measured %s centre misses the frame centre by [%.1f, %.1f] output px; the crop is clamped to source pixels, none fabricated.' % (label, *residual))
    record = {'group_box': list(group), 'residual_output_pixels': residual, 'centered_within_tolerance': ok, 'tolerance': 'max(2 px, 1% of output dimension)', 'quality_pass_claimed': False}
    if basis is not None: record.update(group_box_basis=basis, complete_group_box_pixels=None, complete_group_claimed=False)
    return record, defects


def completed(root, body, pinned_descriptor):
    """Post-handoff authority: the exact current cloud_verified successor replaced the pinned target in place."""
    return half.completed(root, body, pinned_descriptor, KEY, REVISION)

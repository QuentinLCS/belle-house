"""Opt-in cloud-derived source for replacing existing square-blur-r1 (Layout 1) cards.

The source is a CURRENT same-job, same-photo ordinary export whose cloud_verified
desktop transfer still owns its slot, plus locally downloaded bytes with that exact
hash. It is a branded derivative, never an original master: no verify_chain, no
binding claim, no quality pass. The original generation lineage is carried only as
a retained compact attestation (generation_chain_verified: false).

Descriptor (immutable JSON pinned by {path, sha256}; see
docs/cloud-derived-half-card-r1.example.json):
  revision            'cloud-derived-half-card-r1'
  job, photo_role     photo_role is the generation role: hero|studio|extra|studio_alt|studio_fifth
  card_design         'square-blur-r1'
  source              path, sha256, bytes, dimensions, transfer_id, slot (<ordinary role>:<format>),
                      remote_id, parent_id, receipt_digest; optional cloud_readback {id, sha256, bytes}
  target              existing card: slot, transfer_id, remote_id, parent_id, sha256, bytes,
                      destination_name, receipt_digest
  original_lineage    evidence {path, sha256} of retained compact JSON, collection (list key), request_id
                      (null when the record has none); exactly one same job/role entry is required
  inherited_defects   {source: [...], target: [...]}; must include every defect the journal records
  quality_pass_claimed false
receipt_digest = sha256(json.dumps(effective_body, sort_keys=True)) (default separators, the
drive_delivery.digest convention of the retained receipt snapshots' effective_receipt_digest) over
the name-migration overlaid receipt; any drift fails closed.
"""
import hashlib, json, os, sqlite3
from contextlib import closing
from pathlib import Path
from PIL import Image

REVISION = 'cloud-derived-half-card-r1'
DESIGN = 'square-blur-r1'
# Generation photo role -> ordinary delivery role (creator 'studio' is ordinary 'detail').
PHOTO_ROLES = {'hero': 'hero', 'studio': 'detail', 'extra': 'extra', 'studio_alt': 'studio_alt', 'studio_fifth': 'studio_fifth'}
FORMATS = ('square', 'feed', 'feed-4x5', 'story', 'landscape', 'collage-wide', 'collage-left')
REF_KEYS = ('request', 'master', 'binding', 'generation_binding', 'contract', 'creator_receipt')
KEYS = {'': {'revision', 'job', 'photo_role', 'card_design', 'source', 'target', 'original_lineage', 'inherited_defects', 'quality_pass_claimed'},
        'source': {'path', 'sha256', 'bytes', 'dimensions', 'transfer_id', 'slot', 'remote_id', 'parent_id', 'receipt_digest'},
        'target': {'slot', 'transfer_id', 'remote_id', 'parent_id', 'sha256', 'bytes', 'destination_name', 'receipt_digest'},
        'original_lineage': {'evidence', 'collection', 'request_id'}}


def require(ok, msg):
    if not ok: raise ValueError('Cloud-derived half card: ' + msg)


def digest(value): return hashlib.sha256(json.dumps(value, sort_keys=True).encode()).hexdigest()


def receipt_digest(effective): return digest(effective)


def sha(p): return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def pin(root, d):
    """Exact non-symlinked file inside the repository or approved task evidence."""
    require(isinstance(d, dict) and isinstance(d.get('path'), str) and isinstance(d.get('sha256'), str), 'exact {path, sha256} pin required')
    p = Path(d['path']); p = p if p.is_absolute() else Path(root) / p
    require(not p.is_symlink() and p.is_file(), 'pinned file missing or symlinked: ' + str(p))
    p = p.resolve()
    require(p.is_relative_to(Path(root).resolve()) or p.is_relative_to((Path.home() / '.codex/task-evidence').resolve()), 'pinned file leaves approved storage')
    require(sha(p) == d['sha256'], 'pinned file bytes changed: ' + str(p))
    return p


def target_slot(photo_role):
    import drive_delivery as dd
    return dd.asset_slot({'role': 'notes', 'export_profile': 'square', 'product_type': 'perfume', 'scent_card_design': DESIGN, 'photo_variant': photo_role.replace('_', '-')})


def normalize_defects(items):
    """Strings stay byte-identical; structured defects become canonical JSON strings (lossless)."""
    return [x if isinstance(x, str) else json.dumps(x, sort_keys=True, separators=(',', ':')) for x in items]


def journal_defects(body):
    out = list(body.get('known_defects') or [])
    for k in ('visual_qa_advisory', 'fallback_acceptance'):
        x = body.get(k) or {}; out += list(x.get('known_defects') or []) + list((x.get('qa') or {}).get('known_defects') or [])
    return normalize_defects(out)


def current(c, job, p, kind, owned=True):
    """The slot's current owner must be exactly the pinned cloud_verified transfer.
    owned=False verifies only that retained immutable row by ID; the caller must prove the slot's successor."""
    from desktop_name_migration import effective_receipt, require_current_identity_owner
    if owned:
        rows = c.execute('SELECT t.* FROM desktop_slots s JOIN desktop_transfers t ON t.id=s.transfer_id WHERE s.job=? AND s.slot=?', (job, p['slot'])).fetchall()
        require(len(rows) == 1 and rows[0]['id'] == p['transfer_id'], kind + ' slot owner changed')
    else:
        rows = c.execute('SELECT * FROM desktop_transfers WHERE id=?', (p['transfer_id'],)).fetchall()
        require(len(rows) == 1, kind + ' retained receipt missing')
    row = rows[0]; body = json.loads(row['body'])
    require(row['status'] == 'cloud_verified' and row['job'] == job and row['slot'] == p['slot'] and row['sha256'] == p['sha256'], kind + ' transfer is not the pinned cloud_verified row')
    require(body.get('job') == job and body.get('slot') == p['slot'] and body.get('sha256') == p['sha256'] and body.get('bytes') == p['bytes'] and body.get('phase') == 'handed', kind + ' receipt body differs from row/pin')
    effective = effective_receipt(c, row['id'], body)
    require(effective.get('remote_id') == p['remote_id'] and effective.get('parent_id') == p['parent_id'], kind + ' remote/parent identity differs')
    if owned: require_current_identity_owner(c, row['id'], p['remote_id'])
    m = (effective.get('cloud_readback') or {}).get('metadata') or {}; m = m.get('structuredContent', m)
    require(m.get('id') == p['remote_id'] and int(m.get('size') or -1) == p['bytes'] and m.get('parent_ids', m.get('parents')) == [p['parent_id']] and not m.get('trashed'), kind + ' cloud readback fields differ')
    require(receipt_digest(effective) == p['receipt_digest'], kind + ' effective receipt drifted; reconcile')
    return effective


def lineage(root, d, job, photo_role):
    data = json.loads(pin(root, d['evidence']).read_text()); entries = data.get(d['collection']) if isinstance(data, dict) else None
    require(isinstance(entries, list), 'lineage collection missing')
    hits = [e for e in entries if isinstance(e, dict) and e.get('job', data.get('job')) == job and e.get('role') == photo_role and (d['request_id'] is None or e.get('request_id') == d['request_id'])]
    require(len(hits) == 1, 'lineage needs exactly one matching job/role entry')
    # Preserve what the compact record holds, nulls included; absent originals are not a gate.
    e = hits[0]; refs = {k: e[k] for k in REF_KEYS + ('master_sha256', 'contract_sha256', 'current_square_transfer_id', 'current_square_sha256', 'status') if k in e}
    master = (e.get('master') or {}).get('sha256') if isinstance(e.get('master'), dict) else e.get('master_sha256')
    return {'evidence': d['evidence'], 'collection': d['collection'], 'request_id': d['request_id'], 'entry_digest': digest(e), 'refs': refs,
            'status': 'retained_master_identity_attestation' if master else 'retained_record_original_master_identity_unavailable', 'generation_chain_verified': False,
            'basis': 'Compact retained identifiers only; original files may be absent and were not verified; no master correspondence is inferred from job/role.'}


def resolve(root, pinned_descriptor, job, photo_role, target_slot_expected=None):
    root = Path(root)
    d = json.loads(pin(root, pinned_descriptor).read_text())
    require(isinstance(d, dict) and all(isinstance(d.get(k) if k else d, dict) for k in KEYS), 'malformed descriptor')
    for k, keys in KEYS.items():
        x = d.get(k) if k else d; extra = set(x) - keys - ({'cloud_readback'} if k == 'source' else set())
        require(keys <= set(x) and not extra, 'malformed descriptor section %r' % (k or 'root'))
    s, t = d['source'], d['target']
    require(d['revision'] == REVISION and d['card_design'] == DESIGN and d['quality_pass_claimed'] is False, 'revision/design/quality claim differs')
    require(d['job'] == job and d['photo_role'] == photo_role and photo_role in PHOTO_ROLES, 'job/photo role differs')
    canonical = target_slot(photo_role)
    require(t['slot'] == canonical and target_slot_expected in (None, canonical), 'target is not the existing Layout 1 card slot for this photo')
    role, _, fmt = s['slot'].partition(':')
    require(role == PHOTO_ROLES[photo_role] and fmt in FORMATS, 'source must be an ordinary same-photo format')
    require(s['transfer_id'] != t['transfer_id'] and s['remote_id'] != t['remote_id'] and s['parent_id'] == t['parent_id'], 'source/target identities must be distinct in one folder')
    defects = d['inherited_defects']
    require(isinstance(defects, dict) and set(defects) == {'source', 'target'} and all(isinstance(v, list) and all(isinstance(i, str) and i for i in v) for v in defects.values()), 'inherited defects malformed')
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
    require(tuple(sorted(sizes)) == tuple(sorted(FORMATS)), 'export profiles differ from the seven ordinary formats')
    with Image.open(content) as im: im.load(); dims = list(im.size)
    require(dims == list(s['dimensions']) == list(sizes[fmt]['size']), 'source dimensions differ')
    readback = s.get('cloud_readback')
    if readback is not None:
        require(isinstance(readback, dict) and readback == {'id': s['remote_id'], 'sha256': s['sha256'], 'bytes': s['bytes']}, 'pinned cloud readback differs')
    db = root / 'data/state/dashboard.sqlite3'; require(db.is_file() and not db.is_symlink(), 'journal database missing')
    with closing(sqlite3.connect(db.resolve().as_uri() + '?mode=ro', uri=True)) as c:
        c.row_factory = sqlite3.Row
        src = current(c, job, s, 'source'); old = current(c, job, t, 'target')
    require(old.get('destination_name') == t['destination_name'], 'target filename differs')
    for kind, body in (('source', src), ('target', old)):
        require(set(journal_defects(body)) <= set(defects[kind]), kind + ' descriptor omits recorded journal defects')
    return {'revision': REVISION, 'status': 'cloud_derived_ordinary_source_not_original_master', 'descriptor': {'path': pinned_descriptor['path'], 'sha256': pinned_descriptor['sha256']},
            'job': job, 'photo_role': photo_role, 'card_design': DESIGN,
            'source': {'kind': 'cloud_verified_ordinary_export', 'path': str(path), 'sha256': s['sha256'], 'bytes': s['bytes'], 'dimensions': dims, 'slot': s['slot'],
                       'transfer_id': s['transfer_id'], 'remote_id': s['remote_id'], 'parent_id': s['parent_id'], 'receipt_digest': s['receipt_digest'], 'is_original_master': False},
            'target': {'slot': canonical, 'transfer_id': t['transfer_id'], 'remote_id': t['remote_id'], 'parent_id': t['parent_id'], 'sha256': t['sha256'], 'bytes': t['bytes'],
                       'destination': old['destination'], 'destination_name': t['destination_name'], 'receipt_digest': t['receipt_digest']},
            'original_lineage': lineage(root, d['original_lineage'], job, photo_role),
            'inherited_defects': ['Inherited from cloud-derived ordinary source: ' + x for x in defects['source']] + ['Inherited from replaced card: ' + x for x in defects['target']],
            'generation_chain_verified': False, 'quality_pass_claimed': False}


def check_target_body(resolved, body):
    """Publisher body must replace exactly the pinned card in place: same ID, parent, name, preimage."""
    t = resolved['target']
    require(body.get('slot') == t['slot'] and body.get('remote_id') == t['remote_id'] and body.get('parent_id') == t['parent_id'], 'transfer target identity differs')
    require(body.get('destination') == t['destination'] and body.get('destination_name') == t['destination_name'] and not body.get('rename_from'), 'transfer would rename or create a new file')
    require(isinstance(body.get('previous'), dict) and receipt_digest(body['previous']) == t['receipt_digest'], 'transfer preimage differs from pinned effective receipt')


def completed(root, body, pinned_descriptor, key='cloud_derived_half_card', revision=REVISION):
    """Post-handoff authority (e.g. completion cleanup): the exact current cloud_verified
    successor replaced the pinned card in place. Never used while planning or writing."""
    from desktop_name_migration import effective_receipt, require_current_identity_owner
    proof = body.get(key) or {}; pin(Path(root), pinned_descriptor)
    require(proof.get('revision') == revision and proof.get('descriptor') == {'path': pinned_descriptor['path'], 'sha256': pinned_descriptor['sha256']} and proof.get('generation_chain_verified') is False, 'successor provenance differs')
    t = proof['target']
    require(body.get('slot') == t['slot'] and body.get('remote_id') == t['remote_id'] and body.get('parent_id') == t['parent_id'] and isinstance(body.get('previous'), dict) and receipt_digest(body['previous']) == t['receipt_digest'], 'successor did not replace the pinned card in place')
    db = Path(root) / 'data/state/dashboard.sqlite3'
    with closing(sqlite3.connect(db.resolve().as_uri() + '?mode=ro', uri=True)) as c:
        c.row_factory = sqlite3.Row
        rows = c.execute('SELECT t.* FROM desktop_slots s JOIN desktop_transfers t ON t.id=s.transfer_id WHERE s.job=? AND s.slot=?', (body['job'], body['slot'])).fetchall()
        require(len(rows) == 1 and rows[0]['status'] == 'cloud_verified' and rows[0]['sha256'] == body['sha256'], 'no exact cloud_verified successor owns the card slot')
        require(effective_receipt(c, rows[0]['id'], json.loads(rows[0]['body'])) == body, 'successor receipt differs')
        require_current_identity_owner(c, rows[0]['id'], body['remote_id'])
    return True

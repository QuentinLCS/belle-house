"""Scoped removal of obsolete historical scent cards when both current squares are absent.

The outer retirement worker retains its current source, acceptance, signature,
active-transfer, destination and byte checks. This exception authenticates only
14 historical jobs and only exact original legacy note cards; it never authorizes
ordinary photographs or either approved square design.
"""
import json
import re
from pathlib import Path
import drive_delivery as dd
from fourth_card_retirement import descriptor, normalized

KIND = 'obsolete_legacy_notes_missing_current_squares_r1'
REVISION = 'missing-current-square-layouts-r77'
JOBS = frozenset('''2026-09-28-morning 2026-09-28-midday 2026-09-28-evening
2026-09-29-morning 2026-09-29-midday 2026-09-29-evening
2026-09-30-morning 2026-09-30-evening
2026-10-01-morning 2026-10-01-midday 2026-10-01-evening
2026-10-02-morning 2026-10-02-midday 2026-10-02-evening'''.split())
DESIGNS = frozenset(('square-blur-r1','square-surround-r1'))
PROFILES = frozenset(('square','feed','feed-4x5','story','landscape','collage-wide','collage-left'))


def check_entry(e):
    if (e.get('kind') != KIND or e.get('job') not in JOBS
            or not re.fullmatch(r'notes:(square|feed|feed-4x5|story|landscape|collage-wide|collage-left)(:with-(context|studio|scent-photo))?', str(e.get('slot','')))
            or e.get('allow_missing_replacement') is not True
            or not isinstance(e.get('missing_replacement_basis'),str) or not e['missing_replacement_basis'].strip()
            or not isinstance(e.get('historical_asset_id'),str) or not e['historical_asset_id']):
        raise ValueError('Only exact obsolete legacy notes in the scoped fourteen jobs may retire')
    for key in ('historical_asset','legacy_layout','original_scene','missing_current_squares'):
        v=e.get(key)
        if (not isinstance(v,dict) or set(v)!={'path','sha256'} or not isinstance(v['path'],str)
                or not v['path'] or Path(v['path']).is_absolute() or '..' in Path(v['path']).parts
                or not re.fullmatch('[a-f0-9]{64}',str(v['sha256']))):
            raise ValueError('Exact '+key+' descriptor required')


def validate_missing(store, job, e):
    from desktop_delivery import readable_filename, sha
    check_entry(e)
    if job['id'] != e['job']:raise ValueError('Legacy retirement job differs')
    old = normalized(json.loads(descriptor(store.root,e['historical_asset']).read_text()))
    if (old.get('role')!='notes' or old.get('scent_card_design') in DESIGNS
            or old.get('scent_card_design') or old.get('export_profile') not in PROFILES
            or old.get('asset_id')!=e['historical_asset_id'] or old.get('sha256')!=e['sha256']
            or dd.asset_slot(old)!=e['slot'] or readable_filename(old,'.png')!=e['destination_name']):
        raise ValueError('Historical original is not this exact obsolete legacy note card')
    output = descriptor(store.root,{'path':old.get('path'),'sha256':old.get('sha256')})
    records=json.loads(descriptor(store.root,e['legacy_layout']).read_text())
    if not isinstance(records,list):raise ValueError('Original legacy layout must be a list')
    matches=[r for r in records if r.get('sha256')==e['sha256'] and (Path(store.root)/r.get('path','')).resolve()==output.resolve()]
    if len(matches)!=1:raise ValueError('Missing unique original legacy layout record')
    r=matches[0]
    if (r.get('layout_version') or r.get('scene_sha256')!=old.get('master_sha256')
            or r.get('scene_sha256')!=e['original_scene']['sha256']
            or r.get('profile')!=old.get('export_profile') or not r.get('photo_geometry')
            or not isinstance(r.get('notes'),list) or not r.get('notes')):
        raise ValueError('Original legacy recipe or master identity differs')
    scene=descriptor(store.root,e['original_scene'])
    proof=json.loads(descriptor(store.root,e['missing_current_squares']).read_text())
    if (proof.get('revision')!=REVISION or proof.get('job')!=job['id']
            or proof.get('approved_designs')!=sorted(DESIGNS)
            or proof.get('current_square_asset_ids')!=[]
            or not isinstance(proof.get('observation'),str) or len(proof['observation'].strip())<30
            or not isinstance(proof.get('checked_at'),str) or not proof['checked_at']):
        raise ValueError('Genuine missing-current-square observation required')
    review_path=descriptor(store.root,proof.get('review'))
    if review_path.resolve()!=(Path(store.root)/'data/state/reviews'/f"{job['id']}.json").resolve():
        raise ValueError('Missing-square proof is not the current job review')
    review=json.loads(review_path.read_text())
    if any(a.get('scent_card_design') in DESIGNS for a in review.get('assets',[])):
        raise ValueError('Current approved square design exists; missing-replacement exception does not apply')
    immutable=('role','path','sha256','master_sha256','export_profile','photo_variant','format_family','assessment_revision')
    originals=[a for a in review.get('assets',[]) if a.get('asset_id',a.get('id'))==old['asset_id']]
    if len(originals)!=1 or any(originals[0].get(k)!=old.get(k) for k in immutable):
        raise ValueError('Historical original identity differs from actual current review')
    for a in dd.delivery_files(job):
        if a.get('role')=='notes' and a.get('scent_card_design') in DESIGNS:
            raise ValueError('Current approved square delivery cannot use missing-replacement exception')
        if dd.asset_slot(a)==e['slot'] and ((a.get('file') or {}).get('sha256',a.get('sha256'))!=e['sha256']
                or a.get('role')!='notes' or a.get('scent_card_design')):
            raise ValueError('Retirement slot now contains a different or protected current output')
    return {'old':old,'layout':r,'scene':str(scene),'missing':proof}


def protection(store, job, e):
    """Exclude only this authenticated old slot; retain every other current output."""
    validate_missing(store,job,e)
    ids=set();slots=set()
    with store.connect() as c:
        for a in dd.delivery_files(job):
            slot=dd.asset_slot(a)
            if slot==e['slot']:
                row=c.execute('SELECT t.id,t.body FROM desktop_slots s JOIN desktop_transfers t ON t.id=s.transfer_id WHERE s.job=? AND s.slot=?',(job['id'],slot)).fetchone()
                if not row or row['id']!=e['transfer_id']:raise ValueError('Obsolete selected slot transfer changed')
                body=json.loads(row['body'])
                if body.get('remote_id')!=e['remote_id'] or body.get('sha256')!=e['sha256']:raise ValueError('Obsolete selected slot bytes or remote ID changed')
                continue
            slots.add(slot)
            row=c.execute('SELECT t.body FROM desktop_slots s JOIN desktop_transfers t ON t.id=s.transfer_id WHERE s.job=? AND s.slot=?',(job['id'],slot)).fetchone()
            if row:
                remote=json.loads(row['body']).get('remote_id')
                if remote:ids.add(remote)
    return ids,slots

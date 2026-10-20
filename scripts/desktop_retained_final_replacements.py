"""Exact same-product repairs against a complete authenticated retained family.

This is a separate proof path, not a full-job QA override. Root seals the complete
remote baseline and actual new-file QA under the desktop lock. The worker never
accepts a caller's ready/accepted flag and never reconstructs discarded masters.
"""
import copy
import os
import stat
import json
from contextlib import closing
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlparse

import delivery_schedule
import drive_delivery as dd
import delivered_bytes
import desktop_delivery as desktop
from desktop_prepared_delivery import (require, require_lock, pinned, pin, read,
    save_new, live_projection, STATIC_TABLES, AUTH_TABLES)

SELECTED_REVISION = 'retained-selected-photo-roles-r1'
REVISION = 'retained-final-replacement-r1'
LV_REVISION = 'retained-handbag-ordinary-r1'
CONTINUATION_REVISION = 'retained-final-continuation-r1'
LV_CONTINUATION_REVISION = 'retained-handbag-continuation-r1'
CONTINUATION_REVISIONS = {CONTINUATION_REVISION,LV_CONTINUATION_REVISION}
LV_BRANCH = 'same-handbag-ordinary-partial-r1'
PERFUME_ORDINARY_REVISION = 'retained-perfume-ordinary-r1'
PERFUME_ORDINARY_JOBS = {'2026-10-08-evening','2026-10-09-evening','2026-10-10-evening','2026-10-11-morning','2026-10-11-evening'}
PROFILES = {'square','feed','feed-4x5','story','landscape','collage-left','collage-wide'}
PHOTO_ROLES = {'hero','detail','extra','studio_alt','studio_fifth'}
DESIGNS = {'square-blur-r1','square-surround-r1'}
CODE_PATHS = {'scripts/desktop_retained_final_replacements.py','scripts/desktop_delivery.py',
              'scripts/desktop_prepared_delivery.py','scripts/desktop_name_migration.py',
              'scripts/desktop_transfer_identity.py','scripts/dashboard.py','scripts/drive_delivery.py',
              'scripts/delivery_schedule.py','scripts/campaign_file_holds.py','scripts/image_request.py',
              'scripts/request_verification_memo.py','scripts/packaging_arrangement.py','scripts/fourth_closed_box_qa.py','scripts/fourth_packaging_fallback.py',
              'scripts/image_qa.py','scripts/media_qa.py','scripts/scent_card_variants.py','scripts/product_types.py'}
_ACTIVE = None


def is_selected(group):
    return group.get('repair_branch') == SELECTED_REVISION


def manifest_revision(manifest, group):
    if is_selected(group): return SELECTED_REVISION
    return ((LV_CONTINUATION_REVISION if manifest.get('continuation') else LV_REVISION) if is_lv(group) else (PERFUME_ORDINARY_REVISION if is_perfume_ordinary(group) else CONTINUATION_REVISION if manifest.get('continuation') else REVISION))


def selected_category(group):
    category=group.get('selected_product_type','handbag' if is_lv(group) else 'perfume')
    require(category in {'perfume','handbag','jewelry'},'Unsupported selected product category')
    return category


def selected_partition(group, assets=None):
    roles=group.get('selected_photo_roles')
    require(isinstance(roles,list) and roles and len(roles)==len(set(roles)) and set(roles)<=PHOTO_ROLES, 'Explicit unique selected photograph roles required')
    expected={f'{role}:{profile}' for role in roles for profile in PROFILES}
    perfume=selected_category(group)=='perfume'
    if perfume:
        expected|={e['slot'] for e in group['baseline'] if e['semantic']['role']=='notes' and e['semantic'].get('source_photo_role') in {'studio' if r=='detail' else r for r in roles}}
        cards=[e for e in group['baseline'] if e['slot'] in expected and e['semantic']['role']=='notes']
        require(len(cards)==2*len(roles) and all({e['semantic']['scent_card_design'] for e in cards if e['semantic'].get('source_photo_role')==('studio' if role=='detail' else role)}==DESIGNS for role in roles), 'Every selected perfume photograph requires both exact card slots')
    slots=[e['slot'] for e in group['replacements']]
    require(len(slots)==len(expected) and set(slots)==expected and not group.get('retained_pending'), 'Exact complete selected role slots required')
    require(set(slots)<={e['slot'] for e in group['baseline']}, 'Selected target missing from current inventory')
    variants={'hero':'context','studio':'studio','extra':'scent-photo','studio_alt':'studio-alt','studio_fifth':'studio-fifth'}
    for entry in group['baseline']:
        if entry['slot'] not in expected:continue
        semantic=entry['semantic'];role=semantic['role']
        if role=='notes':
            source=semantic.get('source_photo_role');design=semantic.get('scent_card_design')
            canonical='notes:square' if source=='extra' and design=='square-blur-r1' else 'notes:square:with-'+variants.get(source,'INVALID')
            if design=='square-surround-r1':canonical+=':layout-square-surround-r1'
            require(semantic.get('export_profile')=='square' and entry['slot']==canonical,'Selected card semantic differs from canonical current slot')
        else:require(entry['slot']==role+':'+semantic.get('export_profile',''),'Selected ordinary semantic differs from current slot')
    if assets is None:return
    require(len(assets)==len(expected) and {dd.asset_slot(a) for a in assets}==expected, 'Selected assets differ from sealed slots')
    for role in roles:
        ordinary=[a for a in assets if a['role']==role]
        require(len(ordinary)==7 and {a['export_profile'] for a in ordinary}==PROFILES and len({(a['master_sha256'],a['generation_binding']) for a in ordinary})==1, 'Selected ordinary cohort must share one complete master/binding')
        paired=[a for a in assets if a['role']=='notes' and a.get('source_photo_role')==('studio' if role=='detail' else role)]
        require((not paired if not perfume else len(paired)==2 and {a['scent_card_design'] for a in paired}==DESIGNS and all((a['master_sha256'],a['generation_binding'])==(ordinary[0]['master_sha256'],ordinary[0]['generation_binding']) for a in paired)), 'Selected cards must pair with the exact selected master')


def selected_identity(store,group,job):
    ev=store.evidence(job['id']);bridge=read(pinned(group['identity_bridge']))
    require(pinned(group['current_identity_evidence']).resolve()==(store.root/'data/state/reviews'/f"{job['id']}.json").resolve() and read(pinned(group['current_identity_evidence']))==ev, 'Exact current authenticated product assessment changed')
    require(ev.get('source_binding')==group['source_binding'] and group['source_binding'].get('job')==job['id'] and group['source_binding'].get('brief_revision')==job['brief_revision'], 'Selected current source binding changed')
    require(bridge.get('revision')=='current-selected-product-identity-r1' and bridge.get('job')==job['id'] and bridge.get('current_identity_evidence')==group['current_identity_evidence'] and bridge.get('original_reference')==group['identity_reference'], 'Selected current identity authority missing')
    require((store.root/ev['reference_path']).resolve()==pinned(group['identity_reference']).resolve(), 'Selected authentic primary original differs')
    category=selected_category(group)
    require(job.get('product_type','perfume')==ev.get('product_type','perfume')==category,'Selected actual product category changed')
    if category=='jewelry':
        from product_types import validate_jewelry_identity
        validate_jewelry_identity(ev['jewelry_identity'],store.root,required_views=('front',))
    elif category=='handbag':
        from product_types import validate_handbag_identity
        require(job.get('product_type')==ev.get('product_type')=='handbag', 'Selected typed handbag category changed')
        validate_handbag_identity(ev['handbag_identity'],store.root,required_views=('front','side'))
    else:
        require(job.get('product_type','perfume')==ev.get('product_type','perfume')=='perfume' and bridge.get('exact_variant')=={k:ev.get(k) for k in ('product_name','concentration','size')} and all(bridge['exact_variant'].values()), 'Selected exact perfume variant unresolved')
    require(bridge.get('source_evidence'), 'Current source identity evidence required')
    for descriptor in bridge['source_evidence']:pinned(descriptor)


def selected_baseline(store,group,expected=None):
    selected_partition(group)
    entries=group['baseline'];slots=[e['slot'] for e in entries];ids=[e['transfer_id'] for e in entries]
    require(len(slots)==len(set(slots)) and len(ids)==len(set(ids)), 'Duplicate selected initial inventory identity')
    current,historical,live=_baseline_receipts(store,group['job'],entries)
    require(all(current[e['slot']]['id']==e['transfer_id']==(expected or {}).get(e['slot'],e['transfer_id']) for e in entries), 'Initial current inventory owner changed')
    require(all(row['status']=='cloud_verified' for row in current.values()),'Initial current owner is not cloud verified')
    remote_ids=set()
    requested={e['slot'] for e in group['replacements']}
    for entry in entries:
        body=live[entry['slot']];require(body['remote_id'] not in remote_ids,'Duplicate selected inventory remote owner');remote_ids.add(body['remote_id'])
        require(read(pinned(entry['original_transfer']))==historical[entry['transfer_id']][0], 'Current owner receipt pin changed')
        path=Path(body['destination'])
        require(not path.is_symlink() and not path.parent.is_symlink() and path.is_file() and path.name==body['destination_name'] and desktop.drive_id(path)==body['remote_id'] and desktop.drive_id(path.parent)==body['parent_id'] and path.stat().st_size==body['bytes'] and desktop.sha(path)==body['sha256'], 'Initial exact current destination/preimage unavailable')
        if entry['slot'] in requested:remote_proof(entry,body)
    return None,current


def is_perfume_ordinary(group):
    return group.get('repair_branch') == PERFUME_ORDINARY_REVISION


def perfume_ordinary_partition(group):
    require(group['job'] in PERFUME_ORDINARY_JOBS, 'Perfume ordinary repair job outside explicit scope')
    entries = {e['slot']:e for e in group['baseline']}
    requested = group['replacements']; pending = group['retained_pending']
    expected = {e['slot'] for e in entries.values() if e['semantic']['role'] == 'studio_alt' and e['semantic']['export_profile'] in PROFILES}
    cards = [e for e in entries.values() if e['semantic']['role'] == 'notes' and e['semantic'].get('source_photo_role') == 'studio_alt']
    require(len(expected) == 7 and len(requested) == 7 and {e['slot'] for e in requested} == expected, 'Exactly seven boxed-fourth ordinary slots required')
    require(len(cards) == 2 and {e['semantic']['scent_card_design'] for e in cards} == DESIGNS and len(pending) == 2 and {e['slot'] for e in pending} == {e['slot'] for e in cards}, 'Exact two historical boxed-fourth layouts must remain pending')
    require(all(e == entries[e['slot']] for e in pending), 'Pending historical card metadata must remain unchanged')


def historical_snapshot_pair(entry, archive):
    require(entry['slot'] == 'notes:square:with-scent-photo:layout-square-surround-r1' and archive.get('job') == '2026-10-11-morning', 'Historical snapshot pair outside exact preserved Hacivat slot')
    require(set(entry['mapping']) == {'snapshot_pair'}, 'Historical pair cannot combine selectors')
    pair = entry['mapping']['snapshot_pair']
    require(isinstance(pair,dict) and set(pair) == {'archive','typed_index','wrapper_index'} and type(pair['typed_index']) is int and type(pair['wrapper_index']) is int and pair['typed_index'] == 45 and pair['wrapper_index'] == 24, 'Exact immutable historical pair indices required')
    require(read(pinned(pair['archive'])) == archive, 'Historical pair belongs to another archive')
    typed = archive['snapshot']['assets'][pair['typed_index']]
    wrapper = archive['snapshot']['delivery_assets'][pair['wrapper_index']]
    file = wrapper.get('file') or {}; member = archive['members'].get(wrapper.get('path')) or {}
    require(wrapper.get('asset_id') == entry['slot'] and typed.get('role') == 'notes' and typed.get('source_photo_role') == 'extra' and typed.get('scent_card_design') == 'square-surround-r1' and typed.get('export_profile') == 'square' and typed.get('master_sha256'), 'Exact recorded historical card semantics required')
    require(typed.get('sha256') == file.get('sha256') == member.get('sha256') and type(file.get('bytes')) is int and type(member.get('bytes')) is int and file.get('bytes') == member.get('bytes') and member.get('bytes',0) > 0 and member.get('probe') == {'width':1440,'height':1440} and file.get('width') == file.get('height') == 1440, 'Historical wrapper/member exact bytes and probe differ')
    require(typed.get('file') is None and not (archive['members'].get(typed.get('path')) or {}).get('sha256') and not (archive['members'].get(typed.get('path')) or {}).get('probe'), 'Pair does not describe missing unretained typed path')
    return typed, wrapper, member



def effective(store, jid):
    with closing(store.connect()) as c:
        rows = c.execute('SELECT t.* FROM desktop_slots s JOIN desktop_transfers t '
                         'ON t.id=s.transfer_id WHERE s.job=? ORDER BY s.slot',(jid,)).fetchall()
    return {r['slot']: dict(r) for r in rows}


def receipt(row):
    b = json.loads(row['body'])
    require(all(row[k] == b[k] for k in ('job','slot','sha256','signature')),
            'Transfer row/body disagree')
    require(b.get('phase') == 'handed' and b.get('remote_id') and b.get('parent_id'),
            'Incomplete retained transfer identity')
    return b


def effective_body(store, row, *, owned=True):
    from desktop_name_migration import effective_receipt, require_current_identity_owner
    with closing(store.connect()) as c:
        body = effective_receipt(c,row['id'],receipt(row))
        if owned: require_current_identity_owner(c,row['id'],body['remote_id'])
    return body


def _baseline_receipts(store, jid, entries):
    """Fresh all-slot ownership proof in one read snapshot, never reused by writes."""
    from desktop_name_migration import effective_receipt
    with closing(store.connect()) as c:
        c.execute('BEGIN')
        owners = {}
        for row in c.execute('SELECT s.transfer_id,t.body FROM desktop_slots s '
                             'JOIN desktop_transfers t ON t.id=s.transfer_id'):
            body = json.loads(row['body'])
            require(isinstance(body,dict), 'Current owner receipt must be an object')
            remote_id = body.get('remote_id')
            require(remote_id is None or isinstance(remote_id,str), 'Current owner remote ID must be a string')
            owners.setdefault(remote_id,set()).add(row['transfer_id'])
        rows = c.execute('SELECT t.* FROM desktop_slots s JOIN desktop_transfers t '
                         'ON t.id=s.transfer_id WHERE s.job=? ORDER BY s.slot',(jid,)).fetchall()
        current = {r['slot']:dict(r) for r in rows}
        require(set(current)=={e['slot'] for e in entries}, 'Full effective slot inventory changed or incomplete')
        live = {}
        for slot,row in current.items():
            body = effective_receipt(c,row['id'],receipt(row))
            require(not (owners.get(body['remote_id'],set()) - {row['id']}),
                    'A newer current receipt owns this remote ID; bind that exact receipt instead')
            live[slot] = body
        historical = {}
        for entry in entries:
            row = c.execute('SELECT * FROM desktop_transfers WHERE id=?',(entry['transfer_id'],)).fetchone()
            require(row and row['status']=='cloud_verified' and row['job']==jid,
                    'Authentic historical receipt absent')
            original = receipt(row)
            historical[entry['transfer_id']] = (original,effective_receipt(c,row['id'],original))
    return current, historical, live


def asset_record(entry, archive):
    """Read genuine snapshot metadata, or a pinned original supplemental review."""
    mapping = entry['mapping']
    if 'snapshot_pair' in mapping:
        return historical_snapshot_pair(entry,archive)[0]
    if {'snapshot_list','snapshot_index'} <= set(mapping):
        require(set(mapping) <= {'snapshot_list','snapshot_index','source_member_alias'}, 'Unsupported snapshot alias proof')
        require(mapping['snapshot_list'] in {'delivery_files','delivery_assets','assets'},
                'Unsupported snapshot list')
        return archive['snapshot'][mapping['snapshot_list']][mapping['snapshot_index']]
    if {'original_nomination','nomination_index'} <= set(mapping):
        require(set(mapping) <= {'original_nomination','nomination_index','source_member_alias'},
                'Unsupported immutable nomination selector')
        nomination = read(pinned(mapping['original_nomination']))['nominations'][mapping['nomination_index']]
        require(nomination.get('route') == 'historical_library_exact_file_only'
                and nomination['historical_identity']['job'] == archive['job']
                and nomination['historical_identity']['slot'] == entry['slot'], 'Nomination belongs to another historical slot')
        return nomination['proposal_asset']
    if 'history_index' in mapping:
        require(set(mapping) <= {'original_review','asset_id','history_index','source_member_pair'}
                and {'original_review','asset_id','history_index'} <= set(mapping),
                'Unsupported original asset-history selector')
        index = mapping['history_index']
        require(type(index) is int and index >= 0, 'Invalid original asset-history index')
        original = read(pinned(mapping['original_review']))
        history = original.get('asset_revision_history')
        require(isinstance(history,list) and index < len(history), 'Original asset-history entry missing')
        item = history[index]
        require(isinstance(item,dict) and isinstance(item.get('asset'),dict),
                'Original asset-history record missing')
        asset = item['asset']
        require(mapping['asset_id'] in {asset.get('id'),asset.get('asset_id')},
                'Original asset-history identity differs')
        return asset
    require(set(mapping) == {'original_review','asset_id'}, 'Explicit original mapping required')
    original = read(pinned(mapping['original_review']))
    matches = [a for a in original.get('assets',[]) if a.get('id',a.get('asset_id')) == mapping['asset_id']]
    require(len(matches) == 1, 'Original supplemental asset not unique')
    return matches[0]


def semantics(entry, old_asset, old_body, archive=None):
    """Alias mappings are receipt-backed, never inferred from names or counts."""
    require(entry['slot'] == old_body['slot'], 'Canonical slot differs from original receipt')
    ids = {old_asset.get('id'),old_asset.get('asset_id')}
    require(old_body['asset_id'] in ids or old_asset.get('asset_id') == old_body['slot'],
            'Snapshot asset does not bind original transfer')
    digest = (old_asset.get('file') or {}).get('sha256') or old_asset.get('sha256')
    require(digest == old_body['sha256'], 'Original asset bytes differ from transfer')
    if entry['mapping'].get('original_nomination'):
        nomination = read(pinned(entry['mapping']['original_nomination']))['nominations'][entry['mapping']['nomination_index']]
        require(all(nomination['historical_identity'][k] == old_body[k] for k in ('job','slot','remote_id','parent_id')),
                'Original nomination exact destination identity differs')
    source = Path(old_body['source']); asset_path = Path(old_asset['path']) if old_asset.get('path') else None
    path_matches = asset_path is not None and (source == asset_path if asset_path.is_absolute()
                                               else source.as_posix().endswith('/'+asset_path.as_posix()))
    if not path_matches and 'snapshot_pair' in entry['mapping']:
        typed, wrapper, member = historical_snapshot_pair(entry,archive)
        require(typed == old_asset and typed.get('id') == old_body['asset_id'] and wrapper['asset_id'] == old_body['slot'] and wrapper['file']['sha256'] == old_body['sha256'] and wrapper['file']['bytes'] == old_body['bytes'] and source.as_posix().endswith('/'+wrapper['path']), 'Historical pair does not bind exact old transfer/source bytes')
        path_matches = True  # Typed path stays unretained; only actual wrapper path is authenticated.
    if not path_matches:
        pair = entry['mapping'].get('source_member_pair')
        if pair is not None:
            require('history_index' in entry['mapping'] and old_asset.get('role') == 'notes'
                    and set(pair) == {'archive','transfer_path','asset_path'},
                    'Two-path proof requires exact historical card selector')
            historical = read(pinned(pair['archive']))
            require(historical.get('job') == old_body['job']
                    and historical.get('revision') in {'output-archive-r1','delivered-output-cleanup-r1'},
                    'Two-path archive belongs to another historical job')
            transfer_path, semantic_path = pair['transfer_path'], pair['asset_path']
            for path in (transfer_path,semantic_path):
                require(isinstance(path,str) and not Path(path).is_absolute()
                        and bool(Path(path).parts) and '..' not in Path(path).parts
                        and Path(path).parts[0] == 'outputs',
                        'Two-path archive member must be project-relative output')
            require(source.as_posix().endswith('/'+transfer_path)
                    and asset_path is not None
                    and (asset_path.as_posix().endswith('/'+semantic_path) if asset_path.is_absolute()
                         else asset_path.as_posix() == semantic_path),
                    'Two-path proof does not bind exact transfer and asset paths')
            members = historical.get('members') or {}
            first, second = members.get(transfer_path), members.get(semantic_path)
            require(isinstance(first,dict) and isinstance(second,dict)
                    and first.get('sha256') == second.get('sha256') == old_body['sha256']
                    and type(first.get('bytes')) is int and first['bytes'] > 0
                    and type(second.get('bytes')) is int
                    and first['bytes'] == second['bytes'] == old_body['bytes']
                    and first.get('probe') == second.get('probe')
                    and first.get('probe') == {'width':1440,'height':1440},
                    'Two-path archive does not prove identical exact square-card bytes')
            path_matches = True
    if not path_matches:
        alias = entry['mapping'].get('source_member_alias') or {}
        require(entry['slot'].startswith('library:celebrity:') and old_asset.get('role') == 'celebrity'
                and archive and set(alias) == {'path','sha256'}
                and alias['sha256'] == old_body['sha256']
                and Path(old_body['source']).as_posix().endswith('/'+alias['path'])
                and (archive.get('members',{}).get(alias['path']) or {}).get('sha256') == old_body['sha256'],
                'Historical asset source path lacks immutable archive-member alias proof')
    s = entry['semantic']
    for k in ('role','export_profile'):
        require(s[k] == old_asset.get(k,old_asset.get('role') if k == 'export_profile' else None),
                'Historical semantic mapping differs: '+k)
    if s['role'] == 'notes':
        for k in ('source_photo_role','scent_card_design','master_sha256'):
            require(s.get(k) and s[k] == old_asset.get(k), 'Missing exact historical card pairing: '+k)
        require(s['scent_card_design'] in DESIGNS, 'Unsupported retained card layout')
    if s.get('master_sha256'):
        require(s['master_sha256'] == old_asset.get('master_sha256'), 'Historical master semantic differs')
    return s


def family_semantics(entries):
    ordinary = set()
    hero_masters = {e['semantic'].get('master_sha256') for e in entries if e['semantic']['role'] == 'hero'} - {None}
    for e in entries:
        s=e['semantic']; role=s['role']
        if e['slot'] == 'hero:story' and role == 'story' and s['export_profile'] == 'story':
            require(s.get('master_sha256') in hero_masters, 'Historical hero-story alias lacks same-master proof')
            role='hero'  # Canonical receipt projection only; historical metadata unchanged.
        if not e['slot'].startswith('library:') and role in PHOTO_ROLES:
            ordinary.add((role,s['export_profile']))
    require(ordinary == {(r,p) for r in PHOTO_ROLES for p in PROFILES},
            'Retained five-photograph ordinary family incomplete')
    cards = [(e['semantic'].get('source_photo_role'),e['semantic'].get('scent_card_design'))
             for e in entries if e['semantic']['role'] == 'notes']
    required = {(r,d) for r in {'hero','studio','extra','studio_alt','studio_fifth'} for d in DESIGNS}
    require(len(cards) == 10 and set(cards) == required, 'Complete exact card pairing required')


def remote_proof(entry, body):
    proof = read(pinned(entry['cloud_proof']))
    require(proof.get('revision') == 'exact-cloud-byte-readback-r1', 'Exact cloud-byte proof required')
    require(proof.get('method') == 'exact_id_download', 'Hydrated desktop bytes are not remote readback')
    for k in ('remote_id','parent_id','destination_name','sha256','bytes'):
        require(proof.get(k) == body.get(k), 'Cloud proof differs: '+k)
    original = pinned(proof['original'])
    require(original.stat().st_size == body['bytes'] and desktop.sha(original) == body['sha256'],
            'Downloaded remote bytes differ')
    response = read(pinned(proof['download_receipt']))
    # The root adapter records raw connector/browser response evidence separately.
    require(response.get('file_id') == body['remote_id'] and response.get('parent_id') == body['parent_id']
            and response.get('name') == body['destination_name'] and response.get('fetched_at') == proof.get('fetched_at')
            and response.get('original_sha256') == body['sha256'] and response.get('source_response'),
            'Exact-ID original download response binding missing')
    raw = read(pinned(response['source_response']))
    request = raw.get('request') or {}; curl = raw.get('curl') or {}
    requested = 'https://drive.google.com/uc?export=download&id='+body['remote_id']
    require(request == {'method':'GET','url':requested,'tls_verification':True}
            and raw.get('returncode') == 0 and curl.get('exitcode') == 0
            and curl.get('http_code') == 200 and curl.get('ssl_verify_result') == 0
            and curl.get('proxy_ssl_verify_result') == 0 and curl.get('url') == requested
            and curl.get('method') == 'GET' and raw.get('fetched_at') == proof['fetched_at'],
            'Actual exact-ID verified-TLS download response differs')
    require(urlparse(curl.get('url_effective','')).scheme == 'https'
            and int(curl.get('size_download',-1)) == body['bytes']
            and Path(curl.get('filename_effective','')).resolve() == original.resolve(),
            'Actual download response does not bind original body')
    headers = pinned(raw['headers']).read_text()
    require('HTTP/' in headers and any(line.startswith('HTTP/') and ' 200' in line for line in headers.splitlines()),
            'Successful actual download headers missing')
    age = datetime.now(timezone.utc) - datetime.fromisoformat(proof['fetched_at'])
    require(0 <= age.total_seconds() <= 86400, 'Remote byte proof expired')


def cloud_members(inventory):
    """Derive membership from actual exhaustive typed connector/DOM responses."""
    result = {}; folders = set()
    for descriptor in inventory['raw_folder_responses']:
        raw = read(pinned(descriptor))
        if set(raw) == {'request','fetched_at','response'}:
            request = raw['request']; response = raw['response']; structured = response.get('structuredContent',{})
            require(set(request) == {'link_id','url','top_k'} and request['link_id']
                    and type(request['top_k']) is int and request['top_k'] > 0
                    and response.get('isError') is False and isinstance(structured.get('files'),list),
                    'Raw connector folder request/response invalid')
            flags = ('next_page_token','nextPageToken','continuation_token','next_cursor','has_more','hasMore','partial','truncated')
            require(not any(o.get(k) for o in (raw,response,structured) for k in flags),
                    'Raw connector folder pagination/truncation unresolved')
            require(len(structured['files']) < request['top_k'], 'Raw folder listing hit requested bound')
            value = {'url':request['url'],'checked_at':raw['fetched_at']}
            rows = [{'id':f.get('id'),'name':f.get('title')} for f in structured['files']]
        else:
            require(raw.get('isError') is False, 'Folder tool response failed')
            value = raw.get('structuredContent',{}).get('value',{})
            require(value.get('method') == 'public-drive-dom-exhaustive-row-inventory', 'Unsupported raw folder inventory method')
            rows = value['rows']; counts = value['counts']
            # Public Drive DOM may silently cap both rows and aria count at50.
            # Never treat a saturated50-row DOM as exhaustive membership proof.
            require(len(rows) < 50 and counts and all(str(n).isdigit() and int(n) == len(rows) for n in counts),
                    'Raw DOM row count is incomplete or potentially capped')
        url = urlparse(value['url']); parts = url.path.strip('/').split('/')
        require(url.scheme == 'https' and url.netloc == 'drive.google.com'
                and len(parts) == 3 and parts[:2] == ['drive','folders'] and not url.query,
                'Raw folder response does not bind exact parent')
        parent = parts[-1]; require(parent not in folders, 'Duplicate folder response')
        folders.add(parent)
        require(len({r.get('id') for r in rows}) == len(rows)
                and all(isinstance(r.get('id'),str) and r['id'] and isinstance(r.get('name'),str) and r['name'] for r in rows),
                'Raw DOM row count/membership incomplete')
        age = datetime.now(timezone.utc) - datetime.fromisoformat(value['checked_at'])
        require(0 <= age.total_seconds() <= 86400, 'Actual raw folder enumeration expired')
        for row in rows:
            require(row['id'] not in result, 'Remote ID listed under multiple parents')
            result[row['id']] = {'remote_id':row['id'],'parent_id':parent,'destination_name':row['name']}
    require(result, 'Fresh actual cloud folder enumeration empty')
    return result


def _perfume_baseline(store, group, expected=None):
    archive = read(pinned(group['cleanup_record']))
    require(archive.get('mode') == 'final_outputs_only' and archive.get('status') == 'removed'
            and archive.get('job') == group['job'], 'Completed final-only cleanup record required')
    entries = group['baseline']; slots = [e['slot'] for e in entries]
    ids = [e['transfer_id'] for e in entries]
    require(len(slots) == len(set(slots)) and len(ids) == len(set(ids)), 'Duplicate baseline identities')
    require(set(ids) == set(archive['final_transfer_ids']), 'Cleanup historical receipt inventory differs')
    for e in entries:
        if 'snapshot_pair' in e['mapping']:
            require(is_perfume_ordinary(group) and e['slot'] not in {x['slot'] for x in group['replacements']}, 'Historical pair supports unchanged preservation only')
    current, historical_bodies, live_bodies = _baseline_receipts(store,group['job'],entries)
    require(set(current) == set(slots), 'Full effective slot inventory changed or incomplete')
    remote_ids = []
    for e in entries:
        historical, b = historical_bodies[e['transfer_id']]
        remote_ids.append(b['remote_id'])
        semantics(e,asset_record(e,archive),historical,archive); remote_proof(e,b)
        wanted = (expected or {}).get(e['slot'],e['transfer_id'])
        require(current[e['slot']]['id'] == wanted, 'Effective file owner changed')
        live = live_bodies[e['slot']]
        require(all(live[k] == b[k] for k in ('remote_id','parent_id','destination','destination_name')),
                'Effective destination identity changed')
        path = Path(live['destination'])
        require(not path.is_symlink() and path.is_file() and not path.parent.is_symlink()
                and desktop.drive_id(path) == live['remote_id'] and desktop.drive_id(path.parent) == live['parent_id']
                and desktop.sha(path) == live['sha256'], 'Retained exact desktop identity/bytes changed')
    require(len(remote_ids) == len(set(remote_ids)), 'Duplicate baseline remote IDs')
    inventory = read(pinned(group['cloud_inventory']))
    require(inventory.get('revision') == 'exact-current-family-enumeration-r1'
            and inventory.get('complete') is True and inventory.get('job') == group['job'],
            'Independent complete cloud family enumeration missing')
    age = datetime.now(timezone.utc) - datetime.fromisoformat(inventory['checked_at'])
    require(0 <= age.total_seconds() <= 86400, 'Cloud enumeration expired')
    enumerated = inventory.get('files',[])
    require(len(enumerated) == len(entries) and {x['slot'] for x in enumerated} == set(slots)
            and {x['remote_id'] for x in enumerated} == set(remote_ids), 'Cloud family inventory differs')
    derived = cloud_members(inventory)
    for e in entries:
        target = next(x for x in enumerated if x['slot'] == e['slot'])
        proof = read(pinned(e['cloud_proof']))
        require(all(target.get(k) == proof[k] for k in ('remote_id','parent_id','destination_name')),
                'Enumerated exact destination differs')
        require(derived.get(target['remote_id']) == {k:target[k] for k in ('remote_id','parent_id','destination_name')},
                'Adapter membership/metadata differ from actual raw folder response')
    family_semantics(entries)
    return archive, current


def _lv_baseline(store, group, expected=None):
    archive = read(pinned(group['cleanup_record']))
    require(archive.get('mode') == 'final_outputs_only' and archive.get('status') == 'removed'
            and archive.get('job') == group['job'], 'Completed final-only cleanup record required')
    lv_partition(group); entries = all_entries(group); slots = [e['slot'] for e in entries]
    ids = [e['transfer_id'] for e in entries]
    require(len(slots) == len(set(slots)) and len(ids) == len(set(ids)), 'Duplicate baseline identities')
    require({e['transfer_id'] for e in group['baseline']} == set(archive['final_transfer_ids']), 'Exact archived handbag cohort differs')
    for e in group['preserved_other_entries']: preserved_other_identity(store,group,e)
    current, historical_bodies, live_bodies = _baseline_receipts(store,group['job'],entries)
    require(set(current) == set(slots), 'Full effective slot inventory changed or incomplete')
    remote_ids = []
    for e in entries:
        historical, b = historical_bodies[e['transfer_id']]
        remote_ids.append(b['remote_id'])
        entry_archive = archive if e in group['baseline'] else read(pinned(e['cleanup_record']))
        if e in group['baseline']: semantics(e,asset_record(e,entry_archive),historical,entry_archive)
        else: preserved_source(e,asset_record(e,entry_archive),historical)
        remote_proof(e,b)
        wanted = (expected or {}).get(e['slot'],e['transfer_id'])
        require(current[e['slot']]['id'] == wanted, 'Effective file owner changed')
        live = live_bodies[e['slot']]
        require(all(live[k] == b[k] for k in ('remote_id','parent_id','destination','destination_name')),
                'Effective destination identity changed')
        path = Path(live['destination'])
        require(not path.is_symlink() and path.is_file() and not path.parent.is_symlink()
                and desktop.drive_id(path) == live['remote_id'] and desktop.drive_id(path.parent) == live['parent_id']
                and desktop.sha(path) == live['sha256'], 'Retained exact desktop identity/bytes changed')
    require(len(remote_ids) == len(set(remote_ids)), 'Duplicate baseline remote IDs')
    inventory = read(pinned(group['cloud_inventory']))
    require(inventory.get('revision') == 'exact-current-family-enumeration-r1'
            and inventory.get('complete') is True and inventory.get('job') == group['job'],
            'Independent complete cloud family enumeration missing')
    age = datetime.now(timezone.utc) - datetime.fromisoformat(inventory['checked_at'])
    require(0 <= age.total_seconds() <= 86400, 'Cloud enumeration expired')
    enumerated = inventory.get('files',[])
    require(len(enumerated) == len(entries) and {x['slot'] for x in enumerated} == set(slots)
            and {x['remote_id'] for x in enumerated} == set(remote_ids), 'Cloud family inventory differs')
    derived = cloud_members(inventory)
    for e in entries:
        target = next(x for x in enumerated if x['slot'] == e['slot'])
        proof = read(pinned(e['cloud_proof']))
        require(all(target.get(k) == proof[k] for k in ('remote_id','parent_id','destination_name')),
                'Enumerated exact destination differs')
        require(derived.get(target['remote_id']) == {k:target[k] for k in ('remote_id','parent_id','destination_name')},
                'Adapter membership/metadata differ from actual raw folder response')
    lv_family_semantics(group['baseline'])
    return archive, current


def _perfume_identity(store, group, job):
    old = read(pinned(group['original_identity_review']))
    new = store.evidence(group['job'])
    keys = ('product_name','concentration','size')
    old_identity = {k:old.get(k) for k in keys}; new_identity = {k:new.get(k) for k in keys}
    reference = pinned(group['identity_reference'])
    require((store.root/old['reference_path']).resolve() == reference.resolve()
            and (store.root/new['reference_path']).resolve() == reference.resolve(),
            'Historical/current authentic identity reference differs')
    archive = read(pinned(group['cleanup_record']))
    audit_path = pinned(group['historical_source_audits'])
    require(audit_path.resolve() == (store.root/'data/state/source-use-audits.json').resolve(),
            'Historical audit must be the preserved workflow provenance registry')
    audits = read(audit_path)
    linked = False
    for entry in group['baseline']:
        asset = asset_record(entry,archive)
        if asset.get('role') not in PHOTO_ROLES: continue
        with closing(store.connect()) as c:
            row = c.execute('SELECT * FROM desktop_transfers WHERE id=?',(entry['transfer_id'],)).fetchone()
        require(row is not None,'Original identity transfer missing')
        body = receipt(row); audit = audits.get(body['sha256']) or {}
        evidence = audit.get('evidence') or []
        ref = {'path':old['reference_path'],'sha256':group['identity_reference']['sha256']}
        if (audit.get('asset_id') == body['asset_id'] and audit.get('status') == 'generated_output_provenance_checked'
                and ref in evidence and asset.get('master_sha256')
                and any(e.get('sha256') == asset['master_sha256'] for e in evidence)
                and asset.get('generation_binding')
                and any(e.get('path') == asset['generation_binding'] and e.get('sha256') for e in evidence)):
            linked = True; break
    require(linked, 'Authentic historical executed identity/reference provenance missing')
    bridge = read(pinned(group['identity_bridge']))
    require(bridge.get('revision') == 'same-product-variant-bridge-r1'
                and bridge.get('job') == group['job'] and bridge.get('old') == old_identity
                and bridge.get('new') == new_identity, 'Exact sourced variant bridge missing')
    require(old.get('concentration') and old.get('concentration') == new.get('concentration')
                and old.get('size') and old.get('size') == new.get('size'),
                'Name expansion cannot waive concentration/size conflict')
    require(bridge['original_reference'] == group['identity_reference'],
                'Variant bridge must bind the same authentic original identity photograph')
    require(bridge.get('exact_variant') and bridge.get('source_evidence')
                and bridge.get('same_variant_confirmed') is True, 'Sourced exact-variant facts required')
    for source in bridge['source_evidence']: pinned(source)
    require(all(old_identity.values()), 'Exact historical/current product variant unproved')
    require(job.get('product_type','perfume') == 'perfume' and not old.get('product_type') in {'handbag','jewelry'},
            'Only same-product perfume retained repairs supported')
    require(new.get('source_binding') == group['source_binding'], 'Current original source binding changed')
    require(group['source_binding'].get('job') == job['id']
            and group['source_binding'].get('brief_revision') == job['brief_revision'], 'Current brief binding differs')
    require(archive['snapshot'].get('selected_product') == old['product_name']
            and archive['snapshot'].get('source_row') == job.get('source_row'),
            'Historical scheduled product/row changed; do not reuse its retained family')


def new_assets(store, group, job):
    from media_qa import release_ready
    from scent_card_variants import verify_card_asset
    # At function entry: both closed-box branches below use it (a later local import leaves it unbound).
    from packaging_arrangement import supported_position
    import image_request
    current = {a['asset_id']:a for a in job['assets']}
    entries = {e['slot']:e for e in group['baseline']}
    assets = []; seen = set()
    for requested in group['replacements']:
        a = current.get(requested['asset_id'])
        require(a and a.get('file') and a['file']['sha256'] == requested['sha256'], 'Current exact new asset absent')
        slot = dd.asset_slot(a)
        require(slot == requested['slot'] and slot in entries and slot not in seen, 'Exact replacement target differs')
        seen.add(slot)
        require(not a.get('comments') and (a.get('review') or {}).get('choice') != 'reject'
                and release_ready(a,job['review_context'],job.get('video_qa_policy')),
                'Current exact new-file QA or feedback gate failed')
        require(dd.source_cleared(store,a), 'New source-use clearance missing')
        chain = image_request.verify_chain(a['generation_binding'],root=store.root,
                                           expected_master_sha256=a['master_sha256'])
        import identity_gate  # AGENTS r140: retained replacements carry no identity gate
        identity_gate.refuse_ungated_route(chain.get('contract') or {}, 'retained replacement delivery')
        require(chain['job'] == job['id'] and chain['contract'].get('source_binding',chain['contract'].get('source_schedule_binding'))
                == group['source_binding'], 'New generation source belongs to another current product row')
        if is_selected(group) and selected_category(group)=='perfume' and chain['role']=='studio_alt':
            from fourth_closed_box_qa import validate_preparation
            from fourth_packaging_fallback import requested as fallback_requested
            policy=store.inputs()[1].get('fourth_closed_box_policy') or {}
            require(policy.get('enforce') is True,'Selected fourth authentication policy required')
            if not fallback_requested(chain['contract']):
                packaging=chain['contract'].get('packaging_evidence') or {}
                require(chain['contract'].get('packaging_visible') is True and packaging.get('packaging_state')=='closed_assembled' and supported_position(chain['contract']) and packaging.get('required_packages',1)==1,'Selected fourth requires one authentic closed matching box')
            validate_preparation(store.root,store.root/chain['contract_path'],chain['contract'],policy)
        if is_perfume_ordinary(group):
            require(chain['contract'].get('product_type','perfume') == 'perfume' and chain['contract'].get('packaging_visible') is True, 'Current authentic closed-box contract required')
            packaging = chain['contract'].get('packaging_evidence') or {}
            require(packaging.get('packaging_state') == 'closed_assembled' and supported_position(chain['contract']) and packaging.get('required_packages',1) == 1, 'Exactly one assembled closed matching carton outside beside bottle required')
            from fourth_closed_box_qa import validate_preparation
            policy = store.inputs()[1].get('fourth_closed_box_policy') or {}
            require(policy.get('enforce') is True, 'Current closed-box authentication policy required')
            validate_preparation(store.root,store.root/chain['contract_path'],chain['contract'],policy)
        source_role = a.get('source_photo_role') if a['role'] == 'notes' else ('studio' if a['role'] == 'detail' else a['role'])
        require(chain['role'] == source_role, 'New generation source photograph role differs')
        bridge = read(pinned(group['identity_bridge']))
        exact = bridge.get('exact_variant') or {}
        ev = store.evidence(job['id'])
        if is_selected(group) and selected_category(group)=='jewelry':
            require(a.get('product_type')=='jewelry' and a['role'] in {'hero','detail','extra','studio_alt'},'Selected jewelry requests ordinary photographs only')
            require(chain['contract'].get('product_type')=='jewelry' and chain['contract'].get('product')==ev['product_name'] and chain['contract'].get('jewelry_identity')==ev['jewelry_identity'],'Executed contract lacks current exact jewelry identity')
            contract_dir=(store.root/chain['contract_path']).parent
            for ref in ev['jewelry_identity']['references']:
                require(any(identity_material_matches(store.root,contract_dir,i,{'path':str(store.root/ref['path']),'sha256':ref['sha256']}) for i in chain['contract'].get('product_inputs',[])),'Missing authentic supported jewelry identity reference')
        elif is_lv(group):
            require(a.get('product_type') == 'handbag' and a['role'] in {'hero','detail','extra','studio_alt'}, 'LV requests ordinary handbag files only')
            require(chain['contract'].get('product_type') == 'handbag' and chain['contract'].get('product') == ev['product_name'], 'Current typed handbag contract differs')
            require(chain['contract'].get('handbag_identity') == ev['handbag_identity'], 'Executed contract lacks exact full handbag identity')
            contract_dir = (store.root/chain['contract_path']).parent
            for ref in ev['handbag_identity']['references']:
                require(any(identity_material_matches(store.root,contract_dir,i,{'path':str(store.root/ref['path']),'sha256':ref['sha256']}) for i in chain['contract'].get('product_inputs',[])), 'Missing exact supported handbag identity view')
        else:
            require(exact.get('concentration') == ev.get('concentration') and exact.get('size') == ev.get('size')
                    and chain['contract'].get('product') == exact.get('product_name'),
                    'New executed contract differs from authenticated exact variant')
        reference = pinned(group['identity_reference'])
        contract_dir = (store.root/chain['contract_path']).parent
        require(any(identity_material_matches(store.root,contract_dir,i,group['identity_reference'])
                    for i in chain['contract'].get('product_inputs',[])),
                'New executed request lacks the current authentic identity original')
        if a['role'] == 'notes': verify_card_asset(store.root,a,job_id=job['id'])
        qa = a.get('qa') or {}
        require(qa.get('image_qa_revision') == 'image-observed-qa-r1' and qa.get('observed')
                and qa.get('sha256') == a['file']['sha256'] and qa.get('context') == job['review_context']
                and (qa.get('checks') or {}).get('full_frame_crop') is True,
                'Actual independent observed new-file QA missing')
        observed = qa['observed']
        require(observed.get('master_sha256') == a['master_sha256']
                and observed.get('request_id') == chain['request_id']
                and observed.get('scene_contract_sha256') == chain['contract_sha256'],
                'Observed QA belongs to another master/request/contract')
        proof = read(pinned(requested['independent_qa']))
        require(proof.get('revision') == 'retained-replacement-file-qa-r1'
                and proof.get('job') == job['id'] and proof.get('asset_id') == a['asset_id']
                and proof.get('sha256') == a['file']['sha256'] and proof.get('context') == job['review_context']
                and proof.get('master_sha256') == a['master_sha256']
                and proof.get('request_id') == chain['request_id'] and proof.get('scene_contract_sha256') == chain['contract_sha256']
                and proof.get('independent_review') is True
                and isinstance(proof.get('reviewer_model'),str) and proof['reviewer_model'].strip()
                and proof.get('reviewer') and proof.get('native_inspected') is True and proof.get('mobile_inspected') is True
                and proof.get('whole_product_contained') is True and proof.get('source_report'),
                'Exact independent whole-item native/mobile file proof missing')
        pinned(proof['source_report'])
        require(desktop.sha(pinned(proof['native'])) == a['file']['sha256'], 'Independent native review bytes differ')
        pinned(proof['mobile'])
        if a['role'] == 'notes':
            require(a.get('card_scene_sha256') and observed.get('card_scene_sha256') == a['card_scene_sha256']
                    and proof.get('card_scene_sha256') == a['card_scene_sha256'],
                    'Independent card QA belongs to another composited scene')
        assets.append(a)
    require(assets and len(assets) == len(group['replacements']), 'Unique nonempty replacements required')
    if is_selected(group):
        selected_partition(group,assets)
        return assets
    if is_lv(group):
        validate_lv_new_partition(group,assets)
        validate_pending_sources(store,group,job,assets)
        return assets
    if is_perfume_ordinary(group):
        perfume_ordinary_partition(group)
        require(job.get('product_type','perfume') == 'perfume' and all(a.get('product_type','perfume') == 'perfume' and a['role'] == 'studio_alt' for a in assets), 'Only current perfume boxed-fourth exports allowed')
        require(len(assets) == 7 and {a['export_profile'] for a in assets} == PROFILES and len({(a['master_sha256'],a['generation_binding']) for a in assets}) == 1, 'Exact single-master seven-profile ordinary repair required')
        return assets
    masters = {a['master_sha256'] for a in assets}
    for master in masters:
        cohort = [a for a in assets if a['master_sha256'] == master]
        ordinary = [a for a in cohort if a['role'] in PHOTO_ROLES]
        cards = [a for a in cohort if a['role'] == 'notes']
        require(len(ordinary) == 7 and {a['export_profile'] for a in ordinary} == PROFILES
                and len({a['role'] for a in ordinary}) == 1 and len(cards) == 2
                and {a['scent_card_design'] for a in cards} == DESIGNS,
                'Every affected photograph needs all seven exports and both exact cards')
        role = ordinary[0]['role']; source_role = 'studio' if role == 'detail' else role
        require(all(a.get('source_photo_role') == source_role for a in cards), 'New card photograph pairing differs')
    return assets


def ordinary_owner_lineage(store, manifest):
    """Exact two historical cohorts; never reuse their expired live approvals."""
    require(manifest.get('revision') == PERFUME_ORDINARY_REVISION, 'Ordinary lineage category differs')
    proof = manifest.get('owner_lineage')
    require(isinstance(proof,dict) and set(proof) == {'cohorts','terminal_cloud'} and len(proof['cohorts']) == 2, 'Exactly two authenticated historical cohorts required')
    initial = {}; seen_tokens = set(); cohorts = []
    for index, descriptor in enumerate(proof['cohorts']):
        require(set(descriptor) == {'request','result'}, 'Narrow historical cohort proof required')
        request = read(pinned(descriptor['request'])); prior = read(pinned(request['manifest']))
        accepted = registered_acceptance(store,request)
        require(accepted.get('manifest') == request['manifest'] and accepted.get('revision') == prior['revision'] and accepted.get('authority_projection') == prior['authority_projection'], 'Historical registered seal differs')
        require(pinned(descriptor['result']).resolve() == Path(request['result_path']).resolve(), 'Historical result is not sealed worker result')
        result = read(pinned(descriptor['result']))
        require(result.get('revision') == prior['revision'] and result.get('finished_at'), 'Historical result incomplete')
        if index == 0:
            require(prior['revision'] == REVISION and result.get('status') == 'partial_or_blocked' and len(result.get('transfers',[])) == 18, 'Exact original completed18 journal required')
            groups = {g['job']:g for g in prior['jobs']}
            require(len(groups) == 7 and sum(len(g['replacements']) for g in prior['jobs']) == 81, 'Exact original seven-job81 cohort required')
            initial = {g['job']:{e['slot']:e['transfer_id'] for e in g['baseline']} for g in prior['jobs']}
            original = copy.deepcopy(initial)
            journal = result['transfers']
        else:
            require(prior['revision'] == CONTINUATION_REVISION and result.get('status') == 'handed_to_drive' and result.get('selected_scope_complete') is True and result.get('whole_batch_complete') is True and not result.get('pending_original_jobs'), 'Actual completed full63 continuation required')
            require(prior['continuation']['prior_request'] == proof['cohorts'][0]['request'] and prior['continuation']['prior_result'] == proof['cohorts'][0]['result'], 'Continuation lineage names another predecessor')
            require(accepted.get('continuation',{}).get('proof') == prior['continuation'] and accepted['continuation'].get('initial_expected') == initial and accepted['continuation'].get('completed_transfers') == cohorts[0]['journal'], 'Registered continuation initial owners differ')
            _continuation_groups_equal(prior,cohorts[0]['manifest'])
            journal = result.get('new_transfers')
            require(isinstance(journal,list) and len(journal) == 63 and result.get('transfers') == journal and result.get('previous_transfers') == cohorts[0]['journal'] and result.get('cumulative_transfers') == cohorts[0]['journal'] + journal, 'No forged cumulative or duplicate original journal allowed')
        requested = {(g['job'],r['slot']):(g,r) for g in prior['jobs'] for r in g['replacements']}
        require(len(requested) == sum(len(g['replacements']) for g in prior['jobs']), 'Historical requested slots duplicate')
        ordered = [(g['job'],r['slot']) for g in prior['jobs'] for r in g['replacements']]
        if index == 1: ordered = [k for k in ordered if k not in {(x['job'],x['slot']) for x in cohorts[0]['journal']}]
        require((index == 0 or len(ordered) == 63) and [(x['job'],x['slot']) for x in journal] == ordered[:len(journal)], 'Historical journal order or membership differs')
        marker = {'manifest':request['manifest'],'acceptance':request['acceptance']}
        with closing(store.connect()) as c:
            rows = {r['id']:dict(r) for r in c.execute("SELECT * FROM desktop_transfers WHERE json_extract(body,'$.retained_final_replacement.manifest.sha256')=?",(request['manifest']['sha256'],))}
        tokens = set()
        for transfer in journal:
            key = (transfer['job'],transfer['slot']); token = transfer['transfer_id']
            require(key in requested and token not in seen_tokens and token in rows, 'Historical transfer duplicate or unlisted')
            seen_tokens.add(token); tokens.add(token); row = rows[token]; body = receipt(row); g,r = requested[key]
            require(row['status'] == 'cloud_verified' and body.get('retained_final_replacement') == marker and all(body[k] == transfer[k] for k in ('job','slot','sha256')) and all(body[k] == r[k] for k in ('asset_id','sha256')) and body['signature'] == g['review_signature'], 'Historical actual receipt differs from sealed requested file')
            qa = read(pinned(r['independent_qa']))
            require(qa.get('revision') == 'retained-replacement-file-qa-r1' and qa.get('job') == body['job'] and qa.get('asset_id') == body['asset_id'] and qa.get('sha256') == body['sha256'] and qa.get('context') == body['context'] and (qa.get('native') or {}).get('sha256') == body['sha256'] and Path(qa['native']['path']).resolve() == Path(body['source']).resolve(), 'Historical exact QA/context belongs to another source file')
            with closing(store.connect()) as c: before = c.execute('SELECT * FROM desktop_transfers WHERE id=?',(initial[key[0]][key[1]],)).fetchone()
            require(before is not None, 'Historical predecessor missing')
            predecessor = effective_body(store,before,owned=False)
            require(body['previous'] == predecessor and all(body[k] == predecessor[k] for k in ('job','slot','remote_id','parent_id','destination','destination_name')), 'Historical previous owner or exact destination differs')
            initial[key[0]][key[1]] = token
        cohorts.append({'request':request,'manifest':prior,'journal':journal,'rows':rows,'tokens':tokens})
    # Only aborts already proven and sealed by the actual continuation may explain extra original rows.
    reconciled = {_reconciled_prior_row(store,e,cohorts[0]['request'],cohorts[0]['rows'],original) for e in cohorts[1]['manifest']['continuation']['reconciliations']}
    require(set(cohorts[0]['rows']) == cohorts[0]['tokens'] | reconciled and set(cohorts[1]['rows']) == cohorts[1]['tokens'], 'Unlisted/ambiguous historical marker rows')
    output = {}; changed = {}
    for group in manifest['jobs']:
        base = {e['slot']:e['transfer_id'] for e in group['baseline']}
        if group['job'] in original: require(base == original[group['job']], 'Original cleanup owner membership rebased')
        output[group['job']] = initial.get(group['job'],base)
        changed[group['job']] = {slot:token for slot,token in output[group['job']].items() if token != base[slot]}
    require(set(proof['terminal_cloud']) == set(output), 'Terminal cloud proof job scope differs')
    for jid, slots in changed.items():
        require(set(proof['terminal_cloud'][jid]) == set(slots), 'Every changed final owner exact cloud proof required')
        for slot, token in slots.items():
            with closing(store.connect()) as c: row = c.execute('SELECT * FROM desktop_transfers WHERE id=?',(token,)).fetchone()
            body = effective_body(store,row,owned=False)
            terminal = proof['terminal_cloud'][jid][slot]
            require(set(terminal) == {'transfer_id','cloud_proof'} and terminal['transfer_id'] == token, 'Final cloud proof belongs to another owner')
            p = read(pinned(terminal['cloud_proof']))
            age = datetime.now(timezone.utc) - datetime.fromisoformat(p['fetched_at'])
            require(0 <= age.total_seconds() <= 86400, 'Final changed owner cloud bytes expired')
            remote_proof(terminal,body)
    return output


def _current_checks(store, manifest, group, *, expected=None):
    require(datetime.now(timezone.utc) < datetime.fromisoformat(manifest['expires_at']), 'Retained replacement expired')
    require(desktop.sha(store.root/'config/workflow.json') == manifest['config_sha256'], 'Configuration changed')
    require(CODE_PATHS <= set(manifest['worker_code']), 'Worker proof code closure incomplete')
    for rel, descriptor in manifest['worker_code'].items():
        require(Path(rel).parts[0] == 'scripts' and Path(rel).suffix == '.py'
                and pinned(descriptor).resolve() == (store.root/rel).resolve(), 'Worker code pin points elsewhere')
    require(live_projection(store,STATIC_TABLES+AUTH_TABLES) == manifest['authority_projection'],
            'Full decisions/feedback/acceptance/timing authority changed')
    job = dd.get_job(store,group['job'])  # Genuine full job; never filtered or made ready.
    require(not job.get('pending_events') and not job.get('daily_video_conflict'), 'Current full-job feedback/video conflict')
    require(job['review_signature'] == group['review_signature'], 'Current full-job signature changed')
    cfg = store.inputs()[1]; require(desktop.uploads_enabled(cfg), 'Desktop uploads disabled')
    raw = next((j for j in store.inputs()[0]['jobs'] if j['id'] == group['job']),None)
    require(raw == group['raw_job'], 'Full current raw job selection changed')
    require(manifest.get('revision') == manifest_revision(manifest,group), 'Category branch differs from sealed manifest revision')
    if manifest['revision'] in CONTINUATION_REVISIONS:
        progress = continuation_state(store,manifest)
        if expected is None: expected = progress['initial_expected'][group['job']]
        validate_continuation_source(store,manifest,cfg)
    if is_perfume_ordinary(group):
        initial = ordinary_owner_lineage(store,manifest)
        if expected is None: expected = initial[group['job']]
    identity(store,group,job)
    from read_schedule import read_schedule
    _, workbook = desktop.config_paths(cfg)
    inspected = read_schedule(workbook,cfg,posting_dates={job['date']},excluded_graphic_tasks={'Simon'},required_graphic_task='Quentin',
                              excluded_production_modes={'real_original_footage'})
    live = next((x for x in inspected['jobs'] if x['id'] == job['id']),{})
    exact_source=(inspected['source_file_id'] == cfg['source_file_id']
            and all(live.get(k) == raw.get(k) for k in ('source_row','date','slot','source','brief_revision'))
            and ('product_type' not in live or live['product_type'] == raw.get('product_type','perfume')))
    require(exact_source or editorial_source_matches(store,manifest,group,job,live,inspected), 'Exact date-scoped current source row or category changed')
    require(desktop.source_matches(store,job,live), 'Live scheduled source changed')
    with closing(store.connect()) as c:
        require(delivery_schedule.eligibility(c,job,store.inputs()[0],cfg)['status'] == 'due', 'Delivery timing not due')
    require(desktop.bulk_correction_grant(job,cfg), 'Exact bounded correction grant missing')
    dest = desktop.destination(job,cfg)
    _, owners = baseline(store,group,expected)
    assets = new_assets(store,group,job)
    from campaign_file_holds import require_allowed
    for a in assets: require_allowed(store.root,cfg,job['id'],a['file']['sha256'])
    # baseline just proved every current owner in this locked validation boundary.
    # Re-read migration-effective route, without repeating the global owner scan.
    require(all(Path(effective_body(store,owners[dd.asset_slot(a)],owned=False)['destination']).parent == dest for a in assets),
            'Requested replacement route differs')
    return job, assets, owners


def current_checks(store,manifest,group,*,expected=None):
    from request_verification_memo import verification_boundary
    # Exit-time fresh SHA closure must finish BEFORE caller receives authority.
    with verification_boundary(manifest['expires_at']):
        result=_current_checks(store,manifest,group,expected=expected)
    return result


def load(request):
    require(set(request) <= {'manifest','acceptance','result_path'} and 'manifest' in request, 'Narrow retained request required')
    manifest = read(pinned(request['manifest']))
    require(manifest.get('revision') in {REVISION,LV_REVISION,CONTINUATION_REVISION,LV_CONTINUATION_REVISION,PERFUME_ORDINARY_REVISION,SELECTED_REVISION} and manifest.get('jobs'), 'Complete retained-family manifest required')
    require(all(is_selected(g) if manifest['revision']==SELECTED_REVISION else not is_selected(g) and is_lv(g) == (manifest['revision'] in {LV_REVISION,LV_CONTINUATION_REVISION}) for g in manifest['jobs']), 'Default perfume manifest cannot enter partial handbag branch')
    require(('continuation' in manifest) == (manifest['revision'] in CONTINUATION_REVISIONS), 'Explicit continuation revision and proof required')
    require(all(is_perfume_ordinary(g) == (manifest['revision'] == PERFUME_ORDINARY_REVISION) for g in manifest['jobs']), 'Perfume ordinary branch differs from sealed revision')
    for g in manifest['jobs']:
        if is_selected(g): selected_partition(g)
        elif is_perfume_ordinary(g): perfume_ordinary_partition(g)
    if manifest['revision']==SELECTED_REVISION:require(manifest.get('execution_guard_revision')==BATCH_EXECUTION_REVISION,'Selected roles require upfront sealed batch execution')
    ids = [g['job'] for g in manifest['jobs']]
    require(len(ids) == len(set(ids)) and len(ids) <= 10, 'Unique bounded full jobs required')
    return manifest


def validate_request(store, request, *, desktop_lock):
    """Read-only proof probe; never registers acceptance or writes Drive bytes."""
    require_lock(store,desktop_lock); manifest = load(request)
    for g in manifest['jobs']: current_checks(store,manifest,g)
    return {'revision':manifest['revision'],'status':'validated_not_accepted','drive_writes':False,
            'jobs':[{'job':g['job'],'retained_family_slots':len(g['baseline']),
                     'replacement_files':len(g['replacements'])} for g in manifest['jobs']]}


def prepare_acceptance(store, request, output, *, desktop_lock):
    """Root-only proof sealing. No ordinary acceptance flags/scopes are modified."""
    require_lock(store,desktop_lock); manifest = load(request)
    execution={}
    for g in manifest['jobs']:
        snapshot=batch_authority_snapshot(store,g) if manifest.get('execution_guard_revision')==BATCH_EXECUTION_REVISION else None
        job,assets,owners=current_checks(store,manifest,g)
        if snapshot is not None: verify_execution_authority(snapshot)
        if manifest.get('execution_guard_revision')==BATCH_EXECUTION_REVISION:
            execution[g['job']]={'job':job,'assets':assets,'owners':{slot:{'transfer_id':row['id'],'body':effective_body(store,row)} for slot,row in owners.items()},'authority_snapshot':snapshot}
    acceptance = {'revision':manifest['revision'],'manifest':request['manifest'],
                  'authority_projection':manifest['authority_projection'],
                  'accepted_at':dd.stamp(),'basis':manifest['authorization_basis'],
                  'proof':'Complete retained remote family plus current exact independently reviewed replacements',
                  'drive_writes':False}
    require(isinstance(acceptance['basis'],str) and acceptance['basis'].strip(), 'Explicit production basis required')
    if manifest['revision'] in CONTINUATION_REVISIONS:
        progress=continuation_state(store,manifest)
        acceptance['continuation']={'proof':manifest['continuation'],'completed_transfers':progress['completed_transfers'],'initial_expected':progress['initial_expected']}
    if manifest['revision'] == PERFUME_ORDINARY_REVISION:
        acceptance['ordinary_initial_expected'] = ordinary_owner_lineage(store,manifest)
    if manifest.get('execution_guard_revision')==BATCH_EXECUTION_REVISION:
        acceptance['execution_guard_revision']=BATCH_EXECUTION_REVISION
        acceptance['approved_execution']=execution
    save_new(output,acceptance)
    # Registered by root preparation, never by the read/write command. A caller's
    # fabricated acceptance JSON cannot create a registry entry merely by loading.
    with closing(store.connect()) as c:
        with c:
            c.execute('CREATE TABLE IF NOT EXISTS retained_final_acceptances '
                      '(manifest_sha256 TEXT PRIMARY KEY, receipt_sha256 TEXT, receipt_path TEXT, body TEXT)')
            c.execute('INSERT INTO retained_final_acceptances VALUES(?,?,?,?)',
                      (request['manifest']['sha256'],desktop.sha(output),str(Path(output).resolve()),json.dumps(acceptance)))
    return pin(output)


def registered_acceptance(store, request):
    acceptance = read(pinned(request['acceptance']))
    with closing(store.connect()) as c:
        exists = c.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='retained_final_acceptances'").fetchone()
        row = c.execute('SELECT * FROM retained_final_acceptances WHERE manifest_sha256=?',
                        (request['manifest']['sha256'],)).fetchone() if exists else None
    require(row and row['receipt_sha256'] == request['acceptance']['sha256']
            and row['receipt_path'] == request['acceptance']['path'] and json.loads(row['body']) == acceptance,
            'Root-registered retained acceptance missing or changed')
    return acceptance


def current_phase_checks(store,manifest,group,job,assets,*,expected=None):
    require(datetime.now(timezone.utc) < datetime.fromisoformat(manifest['expires_at']), 'Retained replacement expired')
    require(desktop.sha(store.root/'config/workflow.json') == manifest['config_sha256'], 'Configuration changed')
    require(CODE_PATHS <= set(manifest['worker_code']), 'Worker proof code closure incomplete')
    for rel, descriptor in manifest['worker_code'].items():
        require(Path(rel).parts[0] == 'scripts' and Path(rel).suffix == '.py'
                and pinned(descriptor).resolve() == (store.root/rel).resolve(), 'Worker code pin points elsewhere')
    require(live_projection(store,STATIC_TABLES+AUTH_TABLES) == manifest['authority_projection'],
            'Full decisions/feedback/acceptance/timing authority changed')
    require(not job.get('pending_events') and not job.get('daily_video_conflict'), 'Current full-job feedback/video conflict')
    require(job['review_signature'] == group['review_signature'], 'Current full-job signature changed')
    cfg = store.inputs()[1]; require(desktop.uploads_enabled(cfg), 'Desktop uploads disabled')
    raw = next((j for j in store.inputs()[0]['jobs'] if j['id'] == group['job']),None)
    require(raw == group['raw_job'], 'Full current raw job selection changed')
    require(manifest.get('revision') == manifest_revision(manifest,group), 'Category branch differs from sealed manifest revision')
    if manifest['revision'] in CONTINUATION_REVISIONS:
        progress = continuation_state(store,manifest)
        if expected is None: expected = progress['initial_expected'][group['job']]
        validate_continuation_source(store,manifest,cfg)
    if is_perfume_ordinary(group):
        initial = ordinary_owner_lineage(store,manifest)
        if expected is None: expected = initial[group['job']]
    from read_schedule import read_schedule
    _, workbook = desktop.config_paths(cfg)
    inspected = read_schedule(workbook,cfg,posting_dates={job['date']},excluded_graphic_tasks={'Simon'},required_graphic_task='Quentin',
                              excluded_production_modes={'real_original_footage'})
    live = next((x for x in inspected['jobs'] if x['id'] == job['id']),{})
    exact_source=(inspected['source_file_id'] == cfg['source_file_id']
            and all(live.get(k) == raw.get(k) for k in ('source_row','date','slot','source','brief_revision'))
            and ('product_type' not in live or live['product_type'] == raw.get('product_type','perfume')))
    require(exact_source or editorial_source_matches(store,manifest,group,job,live,inspected), 'Exact date-scoped current source row or category changed')
    require(desktop.source_matches(store,job,live), 'Live scheduled source changed')
    with closing(store.connect()) as c:
        require(delivery_schedule.eligibility(c,job,store.inputs()[0],cfg)['status'] == 'due', 'Delivery timing not due')
    require(desktop.bulk_correction_grant(job,cfg), 'Exact bounded correction grant missing')
    dest = desktop.destination(job,cfg)
    _, owners = baseline(store,group,expected)
    from campaign_file_holds import require_allowed
    for a in assets: require_allowed(store.root,cfg,job['id'],a['file']['sha256'])
    # baseline just proved every current owner in this locked validation boundary.
    # Re-read migration-effective route, without repeating the global owner scan.
    require(all(Path(effective_body(store,owners[dd.asset_slot(a)],owned=False)['destination']).parent == dest for a in assets),
            'Requested replacement route differs')
    return job, assets, owners


def batch_phase_checks(store,manifest,group,job,assets,*,expected=None):
    require(datetime.now(timezone.utc) < datetime.fromisoformat(manifest['expires_at']), 'Retained replacement expired')
    require(desktop.sha(store.root/'config/workflow.json') == manifest['config_sha256'], 'Configuration changed')
    require(CODE_PATHS <= set(manifest['worker_code']), 'Worker proof code closure incomplete')
    for rel, descriptor in manifest['worker_code'].items():
        require(Path(rel).parts[0] == 'scripts' and Path(rel).suffix == '.py'
                and pinned(descriptor).resolve() == (store.root/rel).resolve(), 'Worker code pin points elsewhere')
    require(live_projection(store,STATIC_TABLES+AUTH_TABLES) == manifest['authority_projection'],
            'Full decisions/feedback/acceptance/timing authority changed')
    require(not job.get('pending_events') and not job.get('daily_video_conflict'), 'Current full-job feedback/video conflict')
    require(job['review_signature'] == group['review_signature'], 'Current full-job signature changed')
    cfg = store.inputs()[1]; require(desktop.uploads_enabled(cfg), 'Desktop uploads disabled')
    raw = next((j for j in store.inputs()[0]['jobs'] if j['id'] == group['job']),None)
    require(raw == group['raw_job'], 'Full current raw job selection changed')
    require(manifest.get('revision') == manifest_revision(manifest,group), 'Category branch differs from sealed manifest revision')
    from read_schedule import read_schedule
    _, workbook = desktop.config_paths(cfg)
    inspected = read_schedule(workbook,cfg,posting_dates={job['date']},excluded_graphic_tasks={'Simon'},required_graphic_task='Quentin',
                              excluded_production_modes={'real_original_footage'})
    live = next((x for x in inspected['jobs'] if x['id'] == job['id']),{})
    exact_source=(inspected['source_file_id'] == cfg['source_file_id']
            and all(live.get(k) == raw.get(k) for k in ('source_row','date','slot','source','brief_revision'))
            and ('product_type' not in live or live['product_type'] == raw.get('product_type','perfume')))
    require(exact_source or editorial_source_matches(store,manifest,group,job,live,inspected), 'Exact date-scoped current source row or category changed')
    require(desktop.source_matches(store,job,live), 'Live scheduled source changed')
    with closing(store.connect()) as c:
        require(delivery_schedule.eligibility(c,job,store.inputs()[0],cfg)['status'] == 'due', 'Delivery timing not due')
    require(desktop.bulk_correction_grant(job,cfg), 'Exact bounded correction grant missing')
    dest = desktop.destination(job,cfg)
    owners = batch_target_owner(store,job,expected)
    from campaign_file_holds import require_allowed
    for a in assets: require_allowed(store.root,cfg,job['id'],a['file']['sha256'])
    # Exact current target owner/preimage was just checked; no family replay.
    require(all(Path(effective_body(store,owners[dd.asset_slot(a)],owned=False)['destination']).parent == dest for a in assets),
            'Requested replacement route differs')
    return job, assets, owners


def batch_authority_snapshot(store,group):
    # Live approval and identity authority only. Creative history/QA verdicts were
    # established once by prepare_acceptance and are carried by the registered seal.
    paths={store.root/p for p in ('config/workflow.json','data/queue.json',
        'data/state/folder-routes.json','data/state/source-use-audits.json',
        'data/state/delivery-source-reconciliations.json')}
    paths.add(store.root/'data/state/reviews'/f"{group['job']}.json")
    evidence=store.evidence(group['job'])
    if evidence.get('reference_path'): paths.add(store.root/evidence['reference_path'])
    refs=list((evidence.get('bottle_references') or {}).get('views',[]))
    for kind in ('handbag_identity','jewelry_identity'):
        refs.extend((evidence.get(kind) or {}).get('references',[]))
    refs.append(group['identity_reference'])
    refs.append(group['identity_bridge'])  # Current identity authorization; historical source-evidence bytes are concluded.
    for desc in refs:
        path=Path(desc['path']);path=path if path.is_absolute() else store.root/path
        require(path.is_file() and desktop.sha(path)==desc['sha256'],'Live authentic identity reference changed')
        paths.add(path)
    result={}
    for path in paths:
        path=Path(path);cursor=path
        while cursor!=cursor.parent:
            require(not cursor.is_symlink(),'Live authority symlink');cursor=cursor.parent
        if path.exists():
            before=path.stat();require(stat.S_ISREG(before.st_mode),'Live authority not regular')
            digest=desktop.sha(path);after=path.stat()
            require((before.st_dev,before.st_ino,before.st_size,before.st_mtime_ns)==(after.st_dev,after.st_ino,after.st_size,after.st_mtime_ns),'Live authority changed during capture')
            result[str(path)]={'sha256':digest,'resolved':str(path.resolve()),'identity':[after.st_dev,after.st_ino]}
        else:result[str(path)]={'sha256':None,'resolved':str(path.resolve()),'identity':None}
    return result


def batch_target_owner(store,job,expected):
    body=_ACTIVE['body'];slot=body['slot']
    with closing(store.connect()) as c:
        row=c.execute('SELECT t.* FROM desktop_slots s JOIN desktop_transfers t ON t.id=s.transfer_id WHERE s.job=? AND s.slot=?',(job['id'],slot)).fetchone()
        pending=c.execute("SELECT * FROM desktop_transfers WHERE status IN ('reserved','needs_attention','unknown')").fetchall()
    for candidate in pending: validate_active_reserved_transfer(store,dict(candidate))
    require(row and row['id']==expected[slot],'Exact target current owner changed')
    old=effective_body(store,dict(row))
    require(old==body['previous'],'Exact target effective receipt changed')
    path=Path(old['destination'])
    require(not path.is_symlink() and path.is_file() and path.name==old['destination_name'] and desktop.drive_id(path)==old['remote_id'] and desktop.drive_id(path.parent)==old['parent_id'],'Exact target destination identity changed')
    before=path.stat()
    require(before.st_size==old['bytes'] and desktop.sha(path)==old['sha256'],'Exact target preimage bytes changed')
    after=path.stat();require((before.st_dev,before.st_ino,before.st_size,before.st_mtime_ns)==(after.st_dev,after.st_ino,after.st_size,after.st_mtime_ns),'Target changed during transport check')
    return {slot:dict(row)}


def batch_file_authority(store,body):
    conclusion=_ACTIVE.get('execution_conclusion')
    require(conclusion and conclusion['revision']==BATCH_EXECUTION_REVISION and _ACTIVE['manifest'].get('execution_guard_revision')==BATCH_EXECUTION_REVISION,'No registered upfront batch quality conclusion')
    require(conclusion['body']==_ACTIVE['body'] and conclusion['expected']==_ACTIVE['expected'],'Batch execution target changed')
    verify_execution_authority(conclusion['authority_snapshot'])
    verify_file_write_bytes(store,body)
    batch_phase_checks(store,_ACTIVE['manifest'],_ACTIVE['group'],conclusion['job'],conclusion['assets'],expected=_ACTIVE['expected'])
    verify_file_write_bytes(store,body)
    verify_execution_authority(conclusion['authority_snapshot'])


EXECUTION_GUARD_REVISION='retained-file-local-execution-r1'
BATCH_EXECUTION_REVISION='retained-batch-sealed-artifacts-r1'

def execution_authority_snapshot(store,group):
    # Current approval/identity documents; historical creative/request inputs are
    # an executed conclusion, not live authority during this single write.
    paths={store.root/p for p in ('config/workflow.json','data/queue.json',
        'data/state/folder-routes.json','data/state/source-use-audits.json',
        'data/state/delivery-source-reconciliations.json')}
    paths.add(store.root/'data/state/reviews'/f"{group['job']}.json")
    evidence=store.evidence(group['job']);descriptors=[group['identity_reference'],group['identity_bridge']]
    if evidence.get('reference_path'):paths.add(store.root/evidence['reference_path'])
    descriptors.extend((evidence.get('bottle_references') or {}).get('views',[]))
    for kind in ('handbag_identity','jewelry_identity'):
        descriptors.extend((evidence.get(kind) or {}).get('references',[]))
    bridge=read(pinned(group['identity_bridge']));descriptors.extend(bridge.get('source_evidence',[]))
    for entry in group['replacements']:
        descriptors.append(entry['independent_qa']);qa=read(pinned(entry['independent_qa']))
        for field in ('source_report','native','mobile'):
            require(isinstance(qa.get(field),dict),'Current exact independent QA descriptor missing')
            descriptors.append(qa[field])
    for desc in descriptors:
        require(isinstance(desc,dict) and desc.get('path') and desc.get('sha256'),'Current authority descriptor missing')
        path=Path(desc['path']);path=path if path.is_absolute() else store.root/path
        require(not path.is_symlink() and path.is_file() and desktop.sha(path)==desc['sha256'],'Current authority evidence changed')
        paths.add(path)
    snapshots={}
    for path in paths:
        raw=Path(path);resolved=raw.resolve()
        require(not raw.is_symlink(),'Authority path is a symlink')
        parents=[];cursor=raw
        while cursor!=cursor.parent:
            require(not cursor.is_symlink(),'Authority path component is a symlink');cursor=cursor.parent
        if raw.exists():
            before=raw.stat();require(stat.S_ISREG(before.st_mode),'Authority input is not regular')
            digest=desktop.sha(raw);after=raw.stat()
            require((before.st_dev,before.st_ino,before.st_mtime_ns,before.st_size)==(after.st_dev,after.st_ino,after.st_mtime_ns,after.st_size),'Authority evidence changed during capture')
            snapshots[str(raw)]={'sha256':digest,'resolved':str(resolved),'identity':[after.st_dev,after.st_ino]}
        else:snapshots[str(raw)]={'sha256':None,'resolved':str(resolved),'identity':None}
    return snapshots

def verify_execution_authority(snapshot):
    for name,record in snapshot.items():
        path=Path(name);cursor=path
        while cursor!=cursor.parent:
            require(not cursor.is_symlink(),'Current authority path component changed');cursor=cursor.parent
        require(str(path.resolve())==record['resolved'],'Current authority path resolution changed')
        if record['sha256'] is None:
            require(not path.exists(),'Absent current authority input appeared');continue
        require(path.is_file(),'Current authority input disappeared')
        before=path.stat();require([before.st_dev,before.st_ino]==record['identity'],'Current authority input inode changed')
        require(desktop.sha(path)==record['sha256'],'Current authority bytes changed')
        after=path.stat();require((before.st_dev,before.st_ino,before.st_mtime_ns,before.st_size)==(after.st_dev,after.st_ino,after.st_mtime_ns,after.st_size),'Current authority changed during verification')

def verify_file_write_bytes(store,body):
    # Fresh source and frozen upload truth; historical master/request edits cannot
    # change these reviewed bytes. Legacy file-local mode reruns full proof next file; batch mode uses its registered upfront conclusion.
    source=Path(body['source']);require(source.is_file() and not source.is_symlink() and source.stat().st_size==body['bytes'] and desktop.sha(source)==body['sha256'],'Reviewed output bytes changed')
    from desktop_transfer_identity import planned_transfer_token
    frozen=store.root/'data/state/desktop-staging'/planned_transfer_token(body)/'content'
    if frozen.exists() or body.get('phase') in {'reserved','writing'}:
        require(frozen.is_file() and not frozen.is_symlink() and not frozen.parent.is_symlink() and frozen.stat().st_size==body['bytes'] and desktop.sha(frozen)==body['sha256'],'Frozen exact upload bytes changed')

def file_local_authority(store,body):
    conclusion=_ACTIVE.get('execution_conclusion')
    require(conclusion and conclusion['revision']==EXECUTION_GUARD_REVISION and _ACTIVE['manifest'].get('execution_guard_revision')==EXECUTION_GUARD_REVISION,'No sealed file-local validated execution conclusion')
    require(conclusion['body']==_ACTIVE['body'] and conclusion['expected']==_ACTIVE['expected'],'File-local execution scope/owners changed')
    verify_execution_authority(conclusion['authority_snapshot'])
    verify_file_write_bytes(store,body)
    current_phase_checks(store,_ACTIVE['manifest'],_ACTIVE['group'],conclusion['job'],conclusion['assets'],expected=_ACTIVE['expected'])
    verify_file_write_bytes(store,body)
    verify_execution_authority(conclusion['authority_snapshot'])


def check_authority(store, body):
    require(_ACTIVE is not None and _ACTIVE['store'] is store, 'No locked retained worker authority')
    require(body.get('retained_final_replacement') == _ACTIVE['marker']
            and all(body.get(k) == _ACTIVE['body'].get(k) for k in ('job','slot','asset_id','sha256','source','destination',
                'destination_name','remote_id','parent_id','signature','context','previous','bytes','rename_from')),
            'Retained write differs from sealed worker plan')
    pinned(_ACTIVE['request']['manifest']); registered_acceptance(store,_ACTIVE['request'])
    if _ACTIVE['manifest'].get('execution_guard_revision')==BATCH_EXECUTION_REVISION:batch_file_authority(store,body)
    elif _ACTIVE.get('execution_conclusion'):file_local_authority(store,body)
    else:current_checks(store,_ACTIVE['manifest'],_ACTIVE['group'],expected=_ACTIVE['expected'])


authorize_write = check_authority
recheck_before_write = check_authority


def run(store, request, *, desktop_lock):
    global _ACTIVE
    require_lock(store,desktop_lock); require(_ACTIVE is None,'Nested retained worker forbidden')
    manifest = load(request); acceptance = registered_acceptance(store,request)
    require(acceptance.get('revision') == manifest['revision'] and acceptance.get('manifest') == request['manifest']
            and acceptance.get('authority_projection') == manifest['authority_projection'], 'Root acceptance seal differs')
    output = Path(request['result_path']); require(output.is_absolute() and not output.exists(),'Fresh result path required')
    save_new(output.with_name(output.name+'.started'),{'manifest':request['manifest'],'started_at':dd.stamp()})
    result = {'revision':manifest['revision'],'status':'running','transfers':[],'cloud_verified':False}
    expected = {g['job']:{e['slot']:e['transfer_id'] for e in all_entries(g)} for g in manifest['jobs']}
    sealed_batch=manifest.get('execution_guard_revision')==BATCH_EXECUTION_REVISION
    if sealed_batch:
        require(acceptance.get('execution_guard_revision')==BATCH_EXECUTION_REVISION and set(acceptance.get('approved_execution',{}))=={g['job'] for g in manifest['jobs']},'Upfront registered batch execution missing')
        expected={jid:{slot:e['transfer_id'] for slot,e in packet['owners'].items()} for jid,packet in acceptance['approved_execution'].items()}
    if manifest['revision'] == PERFUME_ORDINARY_REVISION:
        if not sealed_batch: expected = ordinary_owner_lineage(store,manifest)
        require(acceptance.get('ordinary_initial_expected') == expected, 'Registered ordinary initial owners changed')
    prior_done=set()
    if manifest['revision'] in CONTINUATION_REVISIONS:
        progress=acceptance['continuation'] if sealed_batch else continuation_state(store,manifest)
        require(acceptance.get('continuation')=={'proof':manifest['continuation'],'completed_transfers':progress['completed_transfers'],'initial_expected':progress['initial_expected']}, 'Registered continuation skip/owner derivation changed')
        expected=copy.deepcopy(progress['initial_expected']);prior_done={(x['job'],x['slot']) for x in progress['completed_transfers']}
        result['previous_transfers']=progress['completed_transfers'];result['prior_request']=manifest['continuation']['prior_request'];result['prior_result']=manifest['continuation']['prior_result']
    try:
        with closing(store.connect()) as c:
            require(not c.execute("SELECT 1 FROM desktop_transfers WHERE status IN ('reserved','needs_attention')").fetchone(),
                    'Interrupted transfers require attended recovery')
        if not sealed_batch:
            for g in manifest['jobs']: current_checks(store,manifest,g,expected=expected[g['job']])
        for g in manifest['jobs']:
            if sealed_batch:
                packet=acceptance['approved_execution'][g['job']]
                job,assets=copy.deepcopy(packet['job']),copy.deepcopy(packet['assets'])
                verify_execution_authority(packet['authority_snapshot'])
            else: job, assets, owners = current_checks(store,manifest,g,expected=expected[g['job']])
            for a in assets:
                if (g['job'],dd.asset_slot(a)) in prior_done: continue
                authority_snapshot=execution_authority_snapshot(store,g) if manifest.get('execution_guard_revision')==EXECUTION_GUARD_REVISION else None
                if sealed_batch:
                    checked_job,checked_assets=job,[a]
                    authority_snapshot=packet['authority_snapshot']
                    slot=dd.asset_slot(a);old=packet['owners'][slot]['body']
                else:
                    checked_job,checked_assets,owners=current_checks(store,manifest,g,expected=expected[g['job']])
                    slot=dd.asset_slot(a);old=effective_body(store,owners[slot])
                if authority_snapshot is not None:verify_execution_authority(authority_snapshot)
                source = (store.root/a['path']).resolve()
                require(source.is_relative_to((store.root/'outputs').resolve()) and not (store.root/a['path']).is_symlink()
                        and desktop.sha(source) == a['file']['sha256'], 'Finished source changed')
                marker = {'manifest':request['manifest'],'acceptance':request['acceptance']}
                body = {'job':job['id'],'asset_id':a['asset_id'],'slot':slot,'sha256':a['file']['sha256'],
                        'signature':job['review_signature'],'context':job['review_context'],'source':str(source),
                        **{k:old[k] for k in ('destination','destination_name','parent_id','remote_id')},
                        'previous':old,'bytes':source.stat().st_size,'rename_from':None,'retained_final_replacement':marker}
                _ACTIVE = {'store':store,'request':request,'manifest':manifest,'group':g,'expected':expected[g['job']],
                           'body':copy.deepcopy(body),'marker':marker}
                if authority_snapshot is not None:
                    _ACTIVE['execution_conclusion']={'revision':BATCH_EXECUTION_REVISION if sealed_batch else EXECUTION_GUARD_REVISION,'body':copy.deepcopy(body),'expected':copy.deepcopy(expected[g['job']]),'job':copy.deepcopy(checked_job),'assets':copy.deepcopy(checked_assets),'authority_snapshot':authority_snapshot}
                try:token=desktop.write_file(store,body)
                finally:_ACTIVE=None
                expected[g['job']][slot] = token
                result['transfers'].append({'job':job['id'],'slot':slot,'transfer_id':token,'sha256':body['sha256']})
        result['status'] = 'handed_to_drive_pending_repairs' if manifest['revision'] in {LV_REVISION,LV_CONTINUATION_REVISION} else 'handed_to_drive'
        if manifest['revision'] == PERFUME_ORDINARY_REVISION:
            result['status'] = 'handed_to_drive_pending_cards'
        if manifest['revision'] in {LV_REVISION,LV_CONTINUATION_REVISION,PERFUME_ORDINARY_REVISION}:
            result['pending_slots'] = {g['job']:[e['slot'] for e in g['retained_pending']] for g in manifest['jobs']}
            result['new_family_complete'] = False
            result['cleanup_allowed'] = False
    except BaseException as exc:
        result['status'] = 'partial_or_blocked'; result['error'] = str(exc); raise
    finally:
        _ACTIVE = None
        if manifest['revision'] in CONTINUATION_REVISIONS:
            result['new_transfers']=copy.deepcopy(result['transfers']);result['cumulative_transfers']=result.get('previous_transfers',[])+result['new_transfers']
            result['cumulative_planned_files']=sum(len(g['replacements']) for g in manifest['jobs'])
            result['original_planned_files']=sum(len(g['replacements']) for g in read(pinned(read(pinned(manifest['continuation']['prior_request']))['manifest']))['jobs'])
            result['pending_original_jobs']=copy.deepcopy(manifest['continuation']['excluded_original_jobs'])
            result['selected_scope_complete']=result['status'] in {'handed_to_drive','handed_to_drive_pending_repairs'} and len(result['cumulative_transfers'])==result['cumulative_planned_files']
            result['whole_batch_complete']=result['selected_scope_complete'] and not result['pending_original_jobs'] and manifest['revision']!=LV_CONTINUATION_REVISION
            result['cleanup_allowed']=False
        result['finished_at'] = dd.stamp(); save_new(output,result)
    return result


def is_lv(group):
    return group.get('category_branch') == LV_BRANCH


def all_entries(group):
    if is_selected(group):return group['baseline']
    return group['baseline'] + group.get('preserved_other_entries',[]) if is_lv(group) else group['baseline']


def lv_family_semantics(entries):
    ordinary=[e for e in entries if e['semantic']['role'] in {'hero','detail','extra','studio_alt'}]
    require(len(ordinary)==28 and {(e['semantic']['role'],e['semantic']['export_profile']) for e in ordinary} == {(r,p) for r in {'hero','detail','extra','studio_alt'} for p in PROFILES}, 'Complete four-photo handbag ordinary family required')
    cards=[e for e in entries if e['semantic']['role']=='notes']
    require(len(entries)==36 and len(cards)==8 and {(e['semantic']['source_photo_role'],e['semantic']['scent_card_design']) for e in cards} == {(r,d) for r in {'hero','studio','extra','studio_alt'} for d in DESIGNS}, 'Eight authentic historical handbag detail cards required')


def lv_partition(group):
    require(is_lv(group), 'Explicit sealed handbag branch required')
    entries=all_entries(group);slots=[e['slot'] for e in entries];ids=[e['transfer_id'] for e in entries]
    require(len(entries)==53 and len(group['baseline'])==36 and len(group['preserved_other_entries'])==17 and len(set(slots))==53 and len(set(ids))==53, 'Full disjoint 53-slot current inventory required')
    lv_family_semantics(group['baseline'])
    requested={e['slot'] for e in group['replacements']};pending={e['slot'] for e in group['retained_pending']}
    cards={e['slot'] for e in group['baseline'] if e['semantic']['role']=='notes'}
    ordinary={e['slot'] for e in group['baseline'] if e['semantic']['role']!='notes'}
    require(len(requested)==len(group['replacements'])==26 and pending=={'hero:story','extra:story'} and len(group['retained_pending'])==2 and requested.isdisjoint(pending|cards) and requested|pending == ordinary, 'Exact 26 requested plus two failed story slots and eight retained cards required')


def canonical_handbag(record):
    # Keep ALL typed factual fields; normalize only reference ordering, not facts.
    refs=record['references']; facts=record['identity']
    return {'product_type':record.get('product_type'),'name':record.get('name'),'product_key':record.get('product_key'),'identity':facts,'references':sorted([{k:r.get(k) for k in ('id','path','sha256','views','url','creator','permitted_use','rights_evidence')} for r in refs],key=lambda r:r['id'])}


def preserved_other_identity(store,group,entry):
    archive=read(pinned(entry['cleanup_record']))
    require(archive.get('job')==group['job'] and archive.get('mode')=='final_outputs_only' and archive.get('status')=='removed' and entry['transfer_id'] in archive.get('final_transfer_ids',[]), 'Older preserved slot needs real immutable cleanup membership')
    require(entry.get('historical_full_review_status') in {'unavailable_preserved_only','not_reused_preserved_only'} and archive['snapshot'].get('selected_product')==entry.get('historical_selected_product') and archive['snapshot'].get('selected_product') and archive['snapshot']['selected_product'] != read(pinned(group['original_identity_review']))['product_name'], 'Older preserved historical identity/unknown-fullreview status differs')
    with closing(store.connect()) as c: row=c.execute('SELECT * FROM desktop_transfers WHERE id=?',(entry['transfer_id'],)).fetchone()
    body=receipt(row)
    require(read(pinned(entry['original_transfer']))==body and isinstance(body.get('context'),str) and len(body['context'])==64, 'Immutable original historical transfer/context differs')
    require(body['parent_id'] != group['handbag_parent_id'] and body['job']==group['job'] and body['slot']==entry['slot'], 'Older perfume cannot alias current handbag leaf/slot')
    preserved_source(entry,asset_record(entry,archive),body)


def preserved_source(entry,asset,body):
    ids={asset.get('id'),asset.get('asset_id')}
    require(body['asset_id'] in ids or asset.get('asset_id')==body['slot'], 'Preserved original snapshot asset identity differs')
    require(((asset.get('file') or {}).get('sha256') or asset.get('sha256'))==body['sha256'], 'Preserved historical snapshot bytes differ')
    source=Path(body['source']);path=Path(asset.get('path',''))
    require(source==path if path.is_absolute() else source.as_posix().endswith('/'+path.as_posix()), 'Preserved historical source path differs')


def baseline(store,group,expected=None):
    if is_selected(group):return selected_baseline(store,group,expected)
    return _lv_baseline(store,group,expected) if is_lv(group) else _perfume_baseline(store,group,expected)


def identity(store,group,job):
    if is_selected(group):return selected_identity(store,group,job)
    if not is_lv(group): return _perfume_identity(store,group,job)
    from product_types import validate_handbag_identity
    old=read(pinned(group['original_identity_review']));new=store.evidence(group['job']);archive=read(pinned(group['cleanup_record']))
    require(old.get('product_type')==new.get('product_type')==job.get('product_type')=='handbag', 'Exact authenticated handbag category required')
    oldbag=validate_handbag_identity(old['handbag_identity'],store.root,required_views=('front','side'))
    newbag=validate_handbag_identity(new['handbag_identity'],store.root,required_views=('front','side'))
    require(canonical_handbag(oldbag)==canonical_handbag(newbag) and old['product_name']==new['product_name']==archive['snapshot']['selected_product'], 'Same full authenticated handbag facts/reference views required')
    require(old['reference_path']==new['reference_path'] and (store.root/old['reference_path']).resolve()==pinned(group['identity_reference']).resolve(), 'Authentic handbag primary reference differs')
    original_context=store.draft_context(archive['snapshot'],old)
    for entry in group['baseline']:
        with closing(store.connect()) as c: row=c.execute('SELECT * FROM desktop_transfers WHERE id=?',(entry['transfer_id'],)).fetchone()
        body=receipt(row)
        require(body['context']==original_context and body['parent_id']==group['handbag_parent_id'], 'Original executed handbag identity context/leaf differs')
    require(new.get('source_binding')==group['source_binding'] and group['source_binding']['job']==job['id'] and group['source_binding']['brief_revision']==job['brief_revision'] and group['source_binding']['source_row']==archive['snapshot']['source_row']==job['source_row'], 'Current same-row handbag source differs')
    bridge=read(pinned(group['identity_bridge']))
    require(bridge.get('revision')=='same-handbag-identity-bridge-r1' and bridge.get('job')==job['id'] and bridge.get('old')==canonical_handbag(oldbag) and bridge.get('new')==canonical_handbag(newbag) and bridge.get('original_reference')==group['identity_reference'] and bridge.get('source_evidence'), 'Exact sourced full typed handbag bridge missing')
    for source in bridge['source_evidence']: pinned(source)


def validate_lv_new_partition(group,assets):
    lv_partition(group)
    require(len(assets)==26 and all(a.get('product_type')=='handbag' and a['role'] in {'hero','detail','extra','studio_alt'} for a in assets), 'Handbag partial accepts only exact ordinary files')
    for role in {'hero','detail','extra','studio_alt'}:
        cohort=[a for a in assets if a['role']==role];missing={'story'} if role in {'hero','extra'} else set()
        require(len(cohort)==len(PROFILES-missing) and {a['export_profile'] for a in cohort}==PROFILES-missing and len({(a['master_sha256'],a['generation_binding']) for a in cohort})==1, 'Exact current handbag role/profile/master partition differs')


def validate_pending_sources(store,group,job,assets):
    import image_request
    for entry in group['retained_pending']:
        proof=read(pinned(entry['independent_failed_crop']))
        role=entry['slot'].split(':')[0];cohort=[a for a in assets if a['role']==role];master=cohort[0]['master_sha256']
        require((store.root/cohort[0]['generation_binding']).resolve()==pinned(proof['binding']).resolve(), 'Failed crop binding differs from actual requested role cohort')
        require(proof.get('revision')=='retained-pending-file-qa-r1' and proof.get('job')==job['id'] and proof.get('slot')==entry['slot'] and proof.get('context')==job['review_context'] and proof.get('master_sha256')==master and proof.get('independent_review') is True and isinstance(proof.get('reviewer_model'),str) and proof['reviewer_model'].strip() and proof.get('reviewer') and proof.get('native_inspected') is True and proof.get('mobile_inspected') is True and proof.get('whole_product_contained') is False and proof.get('failure_reason') and proof.get('authorized_attempt'), 'Genuine inspected failed story crop and attempted master required')
        native=pinned(proof['native']);pinned(proof['mobile']);pinned(proof['source_report']);pinned(proof['authorized_attempt'])
        require(desktop.sha(native)==proof['sha256'], 'Pending failed crop bytes changed')
        chain=image_request.verify_chain(pinned(proof['binding']),root=store.root,expected_master_sha256=master)
        require(chain['job']==job['id'] and chain['role']==role and chain['request_id']==proof['request_id'] and chain['contract_sha256']==proof['scene_contract_sha256'] and chain['contract'].get('source_binding')==group['source_binding'], 'Failed crop belongs to another attempted chain')
        validate_authorized_attempt(store,proof,chain,role)


def validate_authorized_attempt(store,proof,chain,role):
    path=pinned(proof['authorized_attempt'])
    expected=store.root/'data/references/crop-regeneration-oct8-11-20261007/production-run-r2.json'
    require(path.resolve()==expected.resolve(), 'Attempt authorization is not actual preserved production ledger')
    ledger=read(path)
    require(ledger.get('revision')=='crop-regeneration-oct8-11-r2' and isinstance(ledger.get('authorization'),str) and ledger['authorization'].strip() and isinstance(ledger.get('resume_authorization'),str) and ledger['resume_authorization'].strip(), 'Actual authorized production scope missing')
    ti=proof.get('authorized_target_index');ai=proof.get('authorized_attempt_index');number=proof.get('attempt_number')
    require(type(ti) is int and type(ai) is int and type(number) is int and ti>=0 and ai>=0 and number==ai+1, 'Exact typed authorized attempt selector missing')
    require(ti<len(ledger['targets']), 'Attempt target index outside actual ledger')
    target=ledger['targets'][ti]
    require(target.get('job')==chain['job'] and target.get('role')==role and ai<len(target.get('attempts',[])), 'Authorized attempt belongs to another job/role')
    attempt=target['attempts'][ai]
    binding=pinned(proof['binding']);request=read(binding)['request']['path']
    require((store.root/attempt.get('binding_path','')).resolve()==binding.resolve() and (store.root/attempt.get('request_path','')).resolve()==(store.root/request).resolve() and (store.root/attempt.get('master_path','')).resolve()==(store.root/chain['master_path']).resolve(), 'Actual ledger attempt does not bind current request/master/binding')
    require(not attempt.get('request_id') or attempt['request_id']==chain['request_id'], 'Actual ledger request ID differs')
    if role=='hero' and number==4:
        auth=ledger.get('lv_hero_additional_repair_authorization') or {}
        require(auth.get('additional_rounds')==1 and auth.get('statement')=='Allow one additional LV hero repair' and auth.get('authorized_at'), 'Fourth LV hero attempt lacks explicit actual additional authorization')
    else:
        require(role in {'hero','extra'} and number<=3, 'Attempt exceeds actual authorized cap')


def _regular_project_original(root,path):
    root=Path(root).resolve();raw=Path(path)
    if not raw.is_absolute(): raw=root/raw
    # Check both lexical containment and actual resolved containment. Inspect
    # every raw component before resolution so a symlink/.. cannot disappear.
    lexical=Path(os.path.abspath(raw))
    if not lexical.is_relative_to(root) or not raw.resolve().is_relative_to(root): return False
    cursor=Path(raw.anchor)
    for part in raw.parts[1:]:
        cursor=cursor/part
        if cursor.is_symlink(): return False
    try: return stat.S_ISREG(raw.lstat().st_mode)
    except OSError: return False


def identity_material_matches(root,contract_dir,item,original):
    if not (isinstance(item,dict) and item.get('model_input') is True and item.get('use')=='identity_material_only' and item.get('sha256')==original.get('sha256') and isinstance(item.get('path'),str) and item['path']): return False
    authority=Path(original.get('path',''))
    if not authority.is_absolute(): authority=Path(root)/authority
    candidate=Path(contract_dir)/item['path']
    if not _regular_project_original(root,authority) or not _regular_project_original(root,candidate): return False
    # Descriptor remains independently pinned, and both files are freshly hashed.
    pinned(original)
    return desktop.sha(authority)==original['sha256']==desktop.sha(candidate)


def _continuation_groups_equal(current,prior):
    if current['revision']==LV_CONTINUATION_REVISION:
        require(prior['revision']==LV_REVISION and len(prior['jobs'])==1 and prior['jobs'][0]['job']=='2026-10-09-midday' and len(prior['jobs'][0]['replacements'])==26 and len(all_entries(prior['jobs'][0]))==53, 'Exact original LV53/26 cohort required')
        require(current['jobs']==prior['jobs'] and current['continuation']['selected_original_job_ids']==['2026-10-09-midday'] and current['continuation']['excluded_original_jobs']==[], 'LV continuation cannot alter source/identity/QA/slots/pending scope')
        return
    original=[g['job'] for g in prior['jobs']]
    selected=current['continuation']['selected_original_job_ids']
    allowed_subset=[job for job in original if job!='2026-10-11-evening']
    require(len(original)==7 and sum(len(g['replacements']) for g in prior['jobs'])==81, 'Exact original seven-job/81-file cohort required')
    require(selected==original or (len(allowed_subset)==6 and selected==allowed_subset), 'Only full original cohort or exact Queen exclusion permitted')
    require([g['job'] for g in current['jobs']]==selected, 'Selected original job scope/order differs')
    old_groups={g['job']:g for g in prior['jobs']}
    for new in current['jobs']:
        old=old_groups[new['job']]
        allowed={'cloud_inventory'}
        require({k:v for k,v in new.items() if k not in allowed}=={k:v for k,v in old.items() if k not in allowed}, 'Continuation changed immutable full source/identity/QA/baseline scope')
        require(not is_lv(new), 'Perfume continuation cannot authorize handbag partial scope')
    excluded=current['continuation']['excluded_original_jobs']
    if selected==original:
        require(excluded==[], 'Full original selection cannot claim excluded jobs')
    else:
        require(len(excluded)==1 and excluded[0].get('job')=='2026-10-11-evening' and excluded[0].get('status')=='pending_source_conflict', 'Only explicit Queen source conflict exclusion allowed')
        evidence=read(pinned(excluded[0]['source_conflict']))
        require(evidence.get('revision')=='latest-authentic-workbook-row-audit-r5', 'Actual duplicate Sunday audit required')
        workbook=pinned(evidence['authentic_drive_original'])
        auth=read(pinned(evidence['authentic_download_proof']))
        require(auth.get('original')==evidence['authentic_drive_original'] and auth.get('sha256')==desktop.sha(workbook), 'Conflict workbook must be actual pinned authentic original')
        from openpyxl import load_workbook
        w=load_workbook(workbook,read_only=True,data_only=True)
        try:
            sheet=w['Posting Schedule']; observed=[]
            for rownum in (67,68):
                values=[v.isoformat() if isinstance(v,datetime) else v for v in next(sheet.iter_rows(min_row=rownum,max_row=rownum,values_only=True))]
                require(values[0]=='2026-10-11T00:00:00' and str(values[2]).strip()=='Evening', 'Pinned workbook does not contain actual duplicate Sunday slots')
                observed.append({'source_row':rownum,'raw_values':values})
            require([r for r in evidence['actual_sunday_rows'] if r['source_row'] in (67,68)]==observed and str(observed[0]['raw_values'][4]).strip()=='Creed', 'Conflict raw source rows differ from authentic original')
        finally: w.close()
        require(excluded[0].get('pending_slots')==[e['slot'] for e in old_groups['2026-10-11-evening']['replacements']], 'All nine Queen replacements remain explicitly pending')


def validate_continuation_source(store,manifest,cfg):
    from read_schedule import read_schedule
    evidence=read(pinned(manifest['continuation']['source_revalidation']))
    validate_workbook_provenance(evidence,cfg)
    _,workbook=desktop.config_paths(cfg)
    require(evidence.get('revision')=='retained-source-row-revalidation-r1' and evidence.get('mounted_source_path')==str(Path(workbook).resolve()) and evidence.get('source_file_id')==cfg['source_file_id'], 'Exact current workbook provenance missing')
    dates={g['raw_job']['date'] for g in manifest['jobs']}
    observed=read_schedule(workbook,cfg,posting_dates=dates,excluded_graphic_tasks={'Simon'},required_graphic_task='Quentin',
                           excluded_production_modes={'real_original_footage'})
    require(observed.get('source_sha256') and observed['source_file_id']==evidence['source_file_id'] and observed.get('full_workbook_import_validated') is False, 'Fresh current workbook/partial inspection binding differs')
    current={j['id']:j for j in observed['jobs']}
    records=evidence.get('row_projections') or {};require(set(records)=={g['job'] for g in manifest['jobs']}, 'Every exact continuation source row required')
    for group in manifest['jobs']:
        raw=group['raw_job'];live=current.get(group['job'],{})
        projection={k:raw.get(k) for k in ('id','source_row','date','slot','product','brief_revision','source')};projection['product_type']=raw.get('product_type','perfume')
        observed_projection={k:live.get(k) for k in projection};observed_projection['product_type']=live.get('product_type','perfume')
        require(records[group['job']]==projection and group['source_binding']['source_file_id']==observed['source_file_id'] and (projection==observed_projection or editorial_source_matches(store,manifest,group,{'id':group['job'],'brief_revision':raw['brief_revision'],'review_signature':group['review_signature']},live,observed)), 'Selected scheduled row/brief/category changed; executed source cannot be rebound')


def _reconciled_prior_row(store,entry,prior_request,rows,initial):
    require(set(entry)=={'receipt','cloud_proof'}, 'Typed reconciliation and actual old-byte transport proof required')
    descriptor=entry['receipt'];proof=read(pinned(descriptor));require(proof.get('revision')=='attended-prewrite-abort-r1' and proof.get('status')=='aborted_unchanged' and proof.get('basis') and proof.get('checked_at'), 'Attended prior prewrite reconciliation required')
    before=read(pinned(proof['old_transfer']));token=proof['transfer_id'];require(before['id']==token and token in rows, 'Reconciled original transfer absent')
    row=rows[token];body=json.loads(row['body']);old=json.loads(before['body'])
    require(row['status']=='aborted_unchanged' and body.get('phase')=='reserved' and body.get('recovery',{}).get('outcome')=='no_destination_change' and body.get('attended_reconciliation')==descriptor, 'Prior interrupted transfer still ambiguous or mutated')
    require({k:v for k,v in body.items() if k!='attended_reconciliation'}==old and all(row[k]==before[k] for k in ('id','job','slot','sha256','signature')), 'Reconciliation altered original execution/body')
    require(old['retained_final_replacement']=={'manifest':prior_request['manifest'],'acceptance':prior_request['acceptance']}, 'Reconciled row belongs to another historical run')
    require(initial[old['job']][old['slot']]==proof['previous_owner'], 'Reconciled original slot owner differs')
    with closing(store.connect()) as c: previous=c.execute('SELECT * FROM desktop_transfers WHERE id=?',(proof['previous_owner'],)).fetchone()
    previous_body=effective_body(store,previous,owned=False);require(previous_body==old['previous'], 'Reconciled exact original preimage differs')
    cloud=read(pinned(proof['cloud_unchanged_proof']))
    require(cloud.get('revision')=='reserved-prewrite-unchanged-cloud-byte-check-r1' and cloud.get('transfer_id')==token and cloud.get('disposition')=='unchanged_previous_bytes_on_prewrite_target_not_new_delivery' and all(cloud.get(k)==previous_body[k] for k in ('job','slot','remote_id','parent_id','destination_name')) and cloud.get('actual_sha256')==cloud.get('expected_previous_sha256')==proof['destination_sha256']==previous_body['sha256'] and cloud.get('actual_bytes')==cloud.get('expected_previous_bytes')==proof['destination_bytes']==previous_body['bytes'], 'Reconciled remote preimage proof differs')
    require(proof['destination_identity']=={k:previous_body[k] for k in ('remote_id','parent_id','destination_name')}, 'Reconciled original destination identity differs')
    require(desktop.sha(pinned(cloud['original']))==previous_body['sha256'], 'Reconciled original readback bytes differ')
    remote_proof({'cloud_proof':entry['cloud_proof']},previous_body)
    derived=cloud_members({'raw_folder_responses':[cloud['folder_listing']]})
    require(derived.get(previous_body['remote_id'])=={k:previous_body[k] for k in ('remote_id','parent_id','destination_name')}, 'Reconciled actual folder membership differs')
    require(descriptor.get('path')==body['attended_reconciliation']['path'], 'Reconciliation descriptor changed')
    return token


def continuation_state(store,manifest):
    require(manifest.get('revision') in CONTINUATION_REVISIONS, 'Explicit continuation revision required')
    with closing(store.connect()) as c:
        unknown=c.execute("SELECT * FROM desktop_transfers WHERE status IN ('reserved','needs_attention','unknown')").fetchall()
    if unknown:
        require(len(unknown)==1, 'Global interrupted/unknown transfers require root reconciliation')
        validate_active_reserved_transfer(store,dict(unknown[0]))
    cproof=manifest['continuation'];expected_fields={'prior_request','prior_result','completed_cloud_readback','completed_cloud_adapters','reconciliations','source_revalidation','selected_original_job_ids','excluded_original_jobs'}
    if manifest['revision']==LV_CONTINUATION_REVISION:expected_fields|={'editorial_registry','editorial_entry','editorial_source_snapshot'}
    require(set(cproof)==expected_fields, 'Narrow audited continuation proof schema required')
    prior_request=read(pinned(cproof['prior_request']));prior=read(pinned(prior_request['manifest']));accepted=registered_acceptance(store,prior_request)
    prior_revision=LV_REVISION if manifest['revision']==LV_CONTINUATION_REVISION else REVISION
    require(prior.get('revision')==prior_revision and accepted.get('revision')==prior_revision and accepted.get('manifest')==prior_request['manifest'] and accepted.get('authority_projection')==prior['authority_projection'], 'Prior root registered approval does not authenticate original run')
    result_path=pinned(cproof['prior_result']);require(result_path.resolve()==Path(prior_request['result_path']).resolve(), 'Prior result is not actual sealed worker result')
    result=read(result_path);require(result.get('revision')==prior_revision and result.get('status')=='partial_or_blocked' and result.get('finished_at') and result.get('transfers'), 'Actual partial prior result required')
    _continuation_groups_equal(manifest,prior)
    groups={g['job']:g for g in prior['jobs']};initial={g['job']:{e['slot']:e['transfer_id'] for e in all_entries(g)} for g in prior['jobs']};requested={(g['job'],e['slot']):e for g in prior['jobs'] for e in g['replacements']}
    require(len(requested)==sum(len(g['replacements']) for g in prior['jobs']), 'Original full plan has duplicate slots')
    summary=read(pinned(cproof['completed_cloud_readback']));require(summary.get('manifest')==prior_request['manifest'] and summary.get('worker_result')==cproof['prior_result'] and summary.get('status')==('partial7_new_LV_replacements' if manifest['revision']==LV_CONTINUATION_REVISION else 'partial_progress_new_manifest_only'), 'Completed fresh remote proof belongs to another prior run')
    cloud_entries=summary.get('entries') or [];cloud_by_id={e['transfer_id']:e for e in cloud_entries};require(len(cloud_by_id)==len(cloud_entries)==len(result['transfers']), 'Every completed transfer fresh readback exactly once required')
    adapters=read(pinned(cproof['completed_cloud_adapters']))
    require(set(adapters)==set(cloud_by_id), 'Typed completed cloud adapters must cover exact original completed journal')
    marker={'manifest':prior_request['manifest'],'acceptance':prior_request['acceptance']}
    with closing(store.connect()) as c:
        rows={}
        for row in c.execute('SELECT * FROM desktop_transfers'):
            body=json.loads(row['body']);require(isinstance(body,dict), 'Malformed actual transfer receipt')
            if body.get('retained_final_replacement')==marker: rows[row['id']]=dict(row)
    done=[];seen=set();remote_ids=set();original_expected=copy.deepcopy(initial)
    ordered=[(g['job'],e['slot']) for g in prior['jobs'] for e in g['replacements']]
    require([(e['job'],e['slot']) for e in result['transfers']]==ordered[:len(result['transfers'])], 'Prior result must be actual ordered completed prefix')
    require(all(e['job'] in cproof['selected_original_job_ids'] for e in result['transfers']), 'Excluded original job has prior completed writes')
    for entry in result['transfers']:
        key=(entry['job'],entry['slot']);token=entry['transfer_id'];require(key in requested and key not in seen and token in rows and token in cloud_by_id, 'Prior completed transfer is duplicate/unlisted/outside original exact scope')
        seen.add(key);row=rows[token];require(row['status']=='cloud_verified', 'Prior completed transfer requires actual registered cloud verification');body=receipt(row);group=groups[key[0]];request=requested[key]
        require(all(body[k]==request[k] for k in ('asset_id','sha256')) and body['signature']==group['review_signature'] and entry['sha256']==request['sha256'], 'Prior actual transfer differs from immutable requested asset/signature')
        evidence=store.evidence(key[0]);matches=[a for a in evidence['assets'] if a.get('id',a.get('asset_id'))==request['asset_id']];require(len(matches)==1, 'Current full review lost exact completed asset');asset=matches[0]
        require(body['context']==store.draft_context(group['raw_job'],evidence) and Path(body['source']).resolve()==(store.root/asset['path']).resolve() and body['sha256']==asset['sha256'] and delivered_bytes.sha256(store.root,Path(body['source']))==body['sha256'], 'Completed asset/context/current native bytes differ')
        with closing(store.connect()) as c: before=c.execute('SELECT * FROM desktop_transfers WHERE id=?',(initial[key[0]][key[1]],)).fetchone()
        original=effective_body(store,before,owned=False);require(body['previous']==original and all(body[k]==original[k] for k in ('job','slot','remote_id','parent_id','destination','destination_name')), 'Completed transfer does not advance exact original owner/preimage/destination')
        current=effective(store,key[0]);require(current[key[1]]['id']==token, 'Completed current owner changed');live=effective_body(store,current[key[1]])
        require(live['sha256']==request['sha256'] and live['remote_id'] not in remote_ids and desktop.sha(Path(live['destination']))==live['sha256'] and desktop.drive_id(Path(live['destination']))==live['remote_id'] and desktop.drive_id(Path(live['destination']).parent)==live['parent_id'], 'Completed desktop bytes/identity/cross-slot uniqueness differ')
        remote_ids.add(live['remote_id']);cloud=cloud_by_id[token]
        require(all(cloud.get(k)==body[k] for k in ('job','slot','remote_id','sha256','bytes')) and cloud.get('status')=='verified_original_bytes', 'Actual completed fresh cloud adapter differs')
        original_proof=read(pinned(cloud['cloud_proof']));normalized=read(pinned(adapters[token]))
        require({k:v for k,v in normalized.items() if k!='download_receipt'}=={k:v for k,v in original_proof.items() if k!='download_receipt'}, 'Typed completed adapter changed original cloud proof')
        transport=read(pinned(normalized['download_receipt']))
        require(transport.get('source_response')==original_proof['download_receipt'], 'Typed completed adapter substituted original raw download transport')
        remote_proof({'cloud_proof':adapters[token]},body)
        initial[key[0]][key[1]]=token;done.append(copy.deepcopy(entry))
    reconcile_ids=[]
    for descriptor in cproof['reconciliations']: reconcile_ids.append(_reconciled_prior_row(store,descriptor,prior_request,rows,original_expected))
    require(len(reconcile_ids)==len(set(reconcile_ids)) and set(rows)=={e['transfer_id'] for e in done}|set(reconcile_ids), 'Prior marker has unlisted completed/ambiguous/reserved transfer rows')
    for excluded in cproof['excluded_original_jobs']:
        # Preserve every actual historical slot/owner/byte/remote identity while
        # its schedule conflict remains pending; no new Queen QA is reused.
        baseline(store,groups[excluded['job']],original_expected[excluded['job']])
    return {'initial_expected':{job:initial[job] for job in cproof['selected_original_job_ids']},'completed_transfers':done}


def validate_workbook_provenance(evidence,cfg):
    proof=read(pinned(evidence['authentic_workbook_provenance']))
    require(proof.get('revision')=='fresh-authentic-workbook-original-read-r1' and proof.get('drive_file_id')==cfg['source_file_id']==evidence.get('source_file_id'), 'Genuine current source Drive identity provenance missing')
    raw=read(pinned(proof['raw_connector_fetch']));request=raw['request'];value=raw['response']['structuredContent'];nested=value.get('structuredContent') or {}
    url='https://drive.google.com/file/d/'+cfg['source_file_id']+'/view'
    require(request.get('url')==url and request.get('download_raw_file') is True and value.get('id')==cfg['source_file_id'] and value.get('url')==url and value.get('title')==proof['title'] and value.get('modified_time')==proof['modified_time'], 'Actual raw source connector record differs')
    original=pinned(proof['original']);require(desktop.sha(original)==proof['sha256'] and original.stat().st_size==proof['bytes']==value.get('file_size_bytes'), 'Authentic fetched workbook bytes differ')
    response=read(pinned(proof['download_response']));curl=response['curl'];requested=response['request']
    require(requested.get('method')=='GET' and requested.get('tls_verification') is True and requested.get('url')==nested.get('download_url') and response.get('returncode')==0 and not response.get('error') and curl.get('exitcode')==0 and curl.get('http_code')==200 and curl.get('ssl_verify_result')==0 and int(curl.get('size_download',-1))==proof['bytes'] and Path(curl.get('filename_effective','')).resolve()==original.resolve(), 'Actual authentic workbook download transport differs')
    pinned(response['headers'])
    age=datetime.now(timezone.utc)-datetime.fromisoformat(proof['checked_at']);require(0<=age.total_seconds()<=86400,'Authenticated source Drive provenance expired')
    # The synced mount ID is independently verified by config_paths every boundary.
    # The complete bytes may change through unrelated user edits; only the actual
    # scoped raw rows/briefs must remain equal, with before/after parse SHA checks.


def editorial_source_matches(store,manifest,group,job,live,inspected):
    if manifest.get('revision')!=LV_CONTINUATION_REVISION:return False
    from read_schedule import fingerprint
    cproof=manifest['continuation'];registry=pinned(cproof['editorial_registry'])
    require(registry.resolve()==(store.root/'data/state/delivery-source-reconciliations.json').resolve(), 'Editorial bridge must be actual current root registry')
    entry=read(pinned(cproof['editorial_entry']));records=read(registry)
    snapshot=pinned(cproof['editorial_source_snapshot']);require(desktop.sha(snapshot)==entry.get('live_source_sha256'), 'Editorial registry source SHA does not bind actual immutable source snapshot')
    require(isinstance(records,list) and sum(r==entry for r in records)==1, 'Exact editorial bridge missing/duplicated in current root registry')
    raw=group['raw_job'];old=raw.get('source');current=live.get('source')
    require(raw.get('product_type')=='handbag' and ('product_type' not in live or live['product_type']=='handbag') and is_lv(group), 'Editorial bridge cannot change category')
    require(all(raw.get(k)==live.get(k) for k in ('id','source_row','date','slot','product')) and inspected['source_file_id']==group['source_binding']['source_file_id'], 'Editorial bridge cannot change row/product/date/slot/file identity')
    require(isinstance(old,dict) and isinstance(current,dict) and set(old)==set(current), 'Editorial bridge cannot add/remove source fields')
    require({k for k in old if old[k]!=current[k]}=={'Marketer Action'}, 'Only exact Marketer Action copy delta is permitted')
    from openpyxl import load_workbook
    workbook=load_workbook(snapshot,read_only=True,data_only=True)
    try:
        sheet=workbook['Posting Schedule'];headers=[str(v).strip() for v in next(sheet.iter_rows(min_row=4,max_row=4,values_only=True))]
        require(len(headers)==len(set(headers)) and set(current)<=set(headers), 'Editorial snapshot has ambiguous/missing source headers')
        values=next(sheet.iter_rows(min_row=raw['source_row'],max_row=raw['source_row'],values_only=True))
        actual={key:(values[headers.index(key)].isoformat() if isinstance(values[headers.index(key)],datetime) else values[headers.index(key)]) for key in current}
        require(actual==current, 'Editorial snapshot does not contain exact observed current source row')
    finally:workbook.close()
    require(fingerprint(old)==raw['brief_revision']==job['brief_revision'] and fingerprint(current)==live['brief_revision'], 'Editorial brief digests do not match actual raw rows')
    require(entry.get('job')==job['id']==group['job'] and entry.get('old_revision')==raw['brief_revision'] and entry.get('live_revision')==live['brief_revision'] and entry.get('signature')==job['review_signature']==group['review_signature'] and entry.get('changed_fields')==['Marketer Action'] and entry.get('basis') and entry.get('checked_at') and entry.get('live_source_sha256'), 'Root editorial bridge does not bind exact old/live row/signature/delta')
    # QA remains explicitly bound to the original executed context. This is a
    # registered marketing-copy reconciliation, never a rewritten scene/source.
    require(desktop.source_matches(store,job,live), 'Existing root source reconciliation did not authorize this exact bridge')
    return True


def aborted_prewrite_descriptor(store,body,historical,current_id):
    from desktop_transfer_identity import ABORTED_REVISION,ABORTED_BASE_TOKEN,aborted_plan_digest
    require(_ACTIVE is not None and _ACTIVE['store'] is store and _ACTIVE['manifest'].get('revision')==CONTINUATION_REVISION, 'Only the explicit original perfume continuation can succeed this abort')
    check_authority(store,body)  # Full current source, QA, registered seal, owners and cloud proof.
    cproof=_ACTIVE['manifest']['continuation'];matches=[]
    for entry in cproof['reconciliations']:
        descriptor=entry['receipt'];proof=read(pinned(descriptor))
        if proof.get('transfer_id')==historical['id']:matches.append((descriptor,proof))
    require(historical['id']==ABORTED_BASE_TOKEN and len(matches)==1,'The exact original attended reconciliation must be sealed once')
    descriptor,proof=matches[0];old=json.loads(historical['body'])
    require(proof.get('status')=='aborted_unchanged' and proof.get('revision')=='attended-prewrite-abort-r1' and proof.get('previous_owner')==current_id and old.get('attended_reconciliation')==descriptor,'Original root abort proof/current owner changed')
    marker=body['retained_final_replacement']
    require(old.get('retained_final_replacement')!=marker and marker==_ACTIVE['marker'], 'Fresh registered continuation seal required')
    return {'revision':ABORTED_REVISION,'base_token':historical['id'],'historical_body_digest':dd.digest(old),'current_transfer_id':current_id,'current_receipt_digest':dd.digest(body['previous']),'manifest_sha256':marker['manifest']['sha256'],'acceptance_sha256':marker['acceptance']['sha256'],'reconciliation':descriptor,'plan_digest':aborted_plan_digest(body)}


def validate_active_reserved_transfer(store,row):
    """Only this live write may remain reserved during the real descriptor lifecycle."""
    from desktop_transfer_identity import planned_transfer_token
    require(_ACTIVE is not None and _ACTIVE['store'] is store, 'Global interrupted/unknown transfer requires root reconciliation before continuation seal/write')
    pending=json.loads(row['body'])
    require(row['status']=='reserved' and pending.get('phase') in {'reserved','writing'}, 'Failed/unknown/unrecognized transfer phase requires attended reconciliation')
    require(pending.get('retained_final_replacement')==_ACTIVE['marker'] and all(pending.get(k)==_ACTIVE['body'].get(k) for k in ('job','slot','asset_id','sha256','source','destination','destination_name','remote_id','parent_id','signature','context','previous','bytes','rename_from')), 'Foreign or stale reserved transfer requires reconciliation')
    require(all(row.get(k)==pending.get(k) for k in ('job','slot','sha256','signature')) and row['id']==planned_transfer_token(pending), 'Active reserved row/body/token differs')
    if pending['phase']=='reserved':
        require('dest_inode' not in pending, 'Reserved phase cannot inherit a writing descriptor')
        return
    path=Path(pending['destination']);previous=pending.get('previous') or {};inode=pending.get('dest_inode')
    require(type(inode) is int and inode>0 and not path.is_symlink() and path.is_file(), 'Writing phase requires exact verified regular destination descriptor')
    before=path.stat()
    require(before.st_ino==inode and stat.S_ISREG(before.st_mode) and desktop.drive_id(path)==pending['remote_id'] and desktop.drive_id(path.parent)==pending['parent_id'], 'Writing destination inode/Drive identity differs')
    require(previous.get('sha256') and before.st_size==previous.get('bytes') and desktop.sha(path)==previous['sha256'], 'Writing destination must still contain exact old preimage before copy')
    after=path.stat()
    require(not path.is_symlink() and (before.st_dev,before.st_ino,before.st_mtime_ns,before.st_size)==(after.st_dev,after.st_ino,after.st_mtime_ns,after.st_size), 'Writing destination changed during active preimage verification')

"""Durable Drive connector queue. No credentials, browser automation or hidden uploads.

The local UI enqueues; an active Codex run executes the returned connector command,
then records upload and metadata receipts. An uncertain POST is never repeated.
"""
import argparse
import hashlib
import json
import mimetypes
import os
import re
import automation_policy
from media_qa import release_ready
from datetime import datetime, timezone
from pathlib import Path
from scent_card_variants import is_square_card, SURROUND, variant_design
from folder_names import folder_names, perfume_folder_name, product_folder_name

PERSONAL = 'link_6ab806675a8c8191be91b6baf6bfa899'
EMAIL = 'quentin.lechasles@gmail.com'
ROOT_ID = '1WLJzQRwxq2w7FCY8HsXDjRIMOriXJVCY'

def stamp(): return datetime.now(timezone.utc).isoformat()
def digest(value): return hashlib.sha256(json.dumps(value, sort_keys=True).encode()).hexdigest()

def legacy_notes_delivery(asset):
    """One receipt-bound compatibility case, never a general slot override."""
    if 'legacy_notes_delivery' not in asset:
        return None
    alias = asset['legacy_notes_delivery']
    required = {'slot', 'asset_id', 'remote_id', 'destination_name', 'parent_id'}
    if (not isinstance(alias, dict) or set(alias) != required
            or any(not isinstance(alias[k], str) or not alias[k].strip() for k in required)
            or alias['slot'] != 'notes:square'
            or alias['asset_id'] != asset.get('asset_id', asset.get('id'))
            or alias['destination_name'] != '04-scent-list - Square - 1x1.png'
            or asset.get('role') != 'notes' or asset.get('export_profile') != 'square'
            or asset.get('required_export_profiles') != ['square']
            or asset.get('scent_card_design') != 'square-blur-r1'
            or asset.get('photo_variant') != 'scent-photo'
            or asset.get('source_photo_role') != 'extra' or asset.get('notes_product')
            or not isinstance(asset.get('variant_manifest'), str) or not asset['variant_manifest']
            or not isinstance(asset.get('variant_manifest_sha256'), str)
            or not re.fullmatch(r'[a-f0-9]{64}', asset['variant_manifest_sha256'])):
        raise ValueError('Invalid receipt-bound legacy scent-card delivery alias')
    return alias


def asset_slot(asset):
    if asset.get('product_type') in ('handbag', 'jewelry') and asset.get('role') == 'notes':
        if asset.get('card_kind') != 'product_details' or asset.get('notes_product') or asset.get('legacy_notes_delivery'):
            raise ValueError('Handbag cards require product-details identity without perfume aliases')
    alias=legacy_notes_delivery(asset)
    if alias:return alias['slot']
    if (isinstance(asset.get('role'),str) and re.fullmatch(r'carousel-(0[1-9]|10)',asset['role'])
            and asset.get('export_profile')=='carousel-1x1'):
        # AGENTS r147 proposal: carousel-NN:carousel-4x5 is the slide's stable historical slot identity, an opaque key
        # independent of its actual format, so a square re-render replaces the same Drive file in place.
        # source_carousel.verify_member derives the carousel-1x1 profile from the verified render receipt.
        return asset['role']+':carousel-4x5'
    slot=asset['role']+':'+asset.get('export_profile',asset['role'])
    variant=asset.get('photo_variant')
    if variant:
        blur=is_square_card(asset)
        valid_variant=isinstance(variant,str) and (bool(re.fullmatch(r'[a-z0-9]+(?:-[a-z0-9]+)*',variant)) if blur else variant in {'context','studio','scent-photo'})
        # Syntax only; verify_card_asset still proves exact opted-in spec/source/replay.
        if blur and variant=='studio_alt' and asset.get('source_photo_role')=='studio_alt':
            pin=asset.get('logo_placement_spec')
            valid_variant=isinstance(pin,dict) and set(pin)=={'path','sha256'} and all(isinstance(pin[k],str) and pin[k] for k in pin)
        if asset['role']!='notes' or not valid_variant:
            raise ValueError('Unsupported scent-card photo variant')
        slot+=':with-'+variant
    product=asset.get('product_key') if asset.get('card_kind') == 'product_details' else asset.get('notes_product')
    if product:
        if asset['role']!='notes' or not re.fullmatch(r'[a-z0-9]+(?:-[a-z0-9]+)*',product):
            raise ValueError('Invalid comparison scent-card product')
        slot+=':product-'+product
    if asset.get('scent_card_design') == SURROUND:
        if asset.get('role') != 'notes' or asset.get('export_profile') != 'square' or not variant:
            raise ValueError('Surround delivery requires an explicit square photo variant')
        slot += ':layout-' + SURROUND
    return slot

def expand_formats(selected,assets,root=None,*,job=None,ordinary_only=False,video_qa_policy=None):
    """Expand only the chosen creative families, never historical attempts."""
    from product_types import list_cards_required
    # Callers with a current job supply its authoritative category. Untyped
    # historical calls retain perfume behavior; asset mixtures never infer it.
    try:cards = list_cards_required(job or {})
    except ValueError as exc:return [],[str(exc)]
    if ordinary_only:
        if any(a.get('role') not in {'hero','detail','extra','studio_alt','studio_fifth'} for a in selected):
            return [],['Ordinary subset accepts photograph roles only']
        cards=False
    selected = [a for a in selected if cards or a.get('role') != 'notes']
    result=[];issues=[]
    ratios={'square':1,'feed':3/4,'feed-4x5':4/5,'story':9/16,'landscape':16/9,'collage-wide':2,'collage-left':2/3}
    required=set(ratios)-{'collage-wide','collage-left'}
    expanded=list(selected)
    if cards and any(a.get('role')=='studio_alt' for a in selected):
        notes=[a for a in selected if a.get('role')=='notes']
        if not notes:
            try:
                from scent_card_variants import missing_card_coverage
                missing_manifest=missing_card_coverage(selected,root)
                for a in selected:
                    if a.get('missing_scent_cards_manifest'):
                        a['missing_scent_card_variants']=missing_manifest['missing_variants']
            except (OSError,ValueError,KeyError,TypeError) as exc:
                issues.append('Four-photo sets require a current square scent-card primary covering both layouts: '+str(exc))
        elif any(not is_square_card(a) for a in notes):
            issues.append('Four-photo sets require a current square scent-card primary covering both layouts')
    for primary in selected:
        if is_square_card(primary):
            try:
                if root is None:
                    raise ValueError('root is required to verify the bound variant manifest')
                if 'card_coverage_manifest' in primary:
                    from card_coverage import expand as expand_card_coverage
                    coverage=expand_card_coverage(root,primary,assets,selected)
                    primary['missing_scent_card_variants']=coverage['missing']
                    for candidate in coverage['assets']:
                        if not any(a['asset_id']==candidate['asset_id'] for a in expanded):expanded.append(candidate)
                    continue
                from scent_card_variants import verify_card_asset, selected_photo_coverage
                evidence=verify_card_asset(root,primary,job_id=None)
                primary['missing_scent_card_variants']=selected_photo_coverage(evidence['manifest'],selected,root)
                variants=evidence['manifest']['variants']
                expected_companions={v['format_family'] for v in variants if v['asset_id']!=primary['asset_id']}
                if set(primary.get('companion_format_families',[]))!=expected_companions:
                    raise ValueError('primary companions do not match the complete bound variant manifest')
                for variant in variants:
                    candidates=[a for a in assets if a.get('asset_id')==variant['asset_id']]
                    if len(candidates)!=1:
                        raise ValueError('missing or ambiguous square variant: '+variant['asset_id'])
                    candidate=candidates[0]
                    if any(candidate.get(k)!=primary.get(k) for k in ('variant_manifest','variant_manifest_sha256')):
                        raise ValueError('square variants do not share the same pinned manifest')
                    if candidate.get('scent_card_design') != variant_design(evidence['manifest'], variant):
                        raise ValueError('candidate design differs from its nominated layout')
                    verify_card_asset(root,candidate,job_id=evidence['manifest']['job'])
                    if candidate['asset_id']!=primary['asset_id']:
                        if candidate.get('companion_of')!=primary.get('format_family'):
                            raise ValueError('square variant is not a companion of the selected primary')
                        if not any(a['asset_id']==candidate['asset_id'] for a in expanded):expanded.append(candidate)
            except (OSError,ValueError,KeyError,TypeError) as exc:
                issues.append('Square card variants: '+str(exc))
            continue
        for companion in primary.get('companion_format_families',[]) if cards else []:
            candidates=[a for a in assets if a.get('format_family')==companion
                        and a.get('role')=='notes' and a.get('export_profile')=='square'
                        and a.get('companion_of')==primary.get('format_family')
                        and a.get('photo_variant') in {'context','studio','scent-photo'}]
            if primary.get('role')!='notes' or len(candidates)!=1:
                issues.append('Missing or ambiguous scent-card photo companion: '+companion)
            else:expanded.append(candidates[0])
    slots=set()
    for primary in expanded:
        if primary.get('alias_of'):
            continue
        family=primary.get('format_family')
        siblings=[a for a in assets if family and a.get('format_family')==family and a.get('role')==primary['role'] and a['asset_id']!=primary['asset_id'] and a.get('stage')!='historical']
        group=[primary]+siblings;profiles=set()
        for a in group:
            if is_square_card(a):
                if a.get('role')!='notes' or a.get('export_profile')!='square' or a.get('required_export_profiles')!=['square']:
                    issues.append('Square scent cards require exactly the square profile')
            try:
                slot=asset_slot(a)
                if slot in slots:issues.append('Duplicate delivery slot: '+slot)
                slots.add(slot)
            except ValueError as exc:issues.append(str(exc))
            label=f"{a['role']} / {a.get('export_profile','primary')}"
            if not a.get('file'):
                issues.append(label+': missing export');continue
            if a.get('layout_review_required'):
                issues.append(label+': framing needs correction')
            manifest=a.get('export_manifest')
            if root and manifest:
                try:
                    from export_media import require_full_frame
                    receipt=json.loads((Path(root)/manifest).read_text())
                    entries=receipt.get('exports',[]) if isinstance(receipt,dict) else receipt
                    if not isinstance(entries,list) or any(not isinstance(entry,dict) for entry in entries):
                        raise ValueError('Export receipt must contain a list of record objects')
                    if isinstance(receipt,list):
                        # Historical card layout lists have their own exact scene
                        # binding; list-form crop records still need framing QA.
                        entries=[entry for entry in entries if 'output_sha256' in entry]
                    if entries:
                        matching=[entry for entry in entries if entry.get('output_sha256')==a['file']['sha256']]
                        if len(matching)!=1:
                            raise ValueError('Export receipt does not bind the current file')
                        if not isinstance(matching[0].get('geometry'),dict) or not isinstance(matching[0].get('source_info',{}),dict):
                            raise ValueError('Export geometry and source_info must be record objects')
                        kind=matching[0].get('source_info',{}).get('kind') if a['role'] in {'hero','detail','extra','studio_alt','studio_fifth','story'} else None
                        require_full_frame(matching[0]['geometry'],matching[0].get('source_info',{}).get('size'),media_kind=kind)
                        if a['role']=='celebrity' and matching[0]['geometry'].get('upscaled'):
                            raise ValueError('Celebrity portrait has insufficient native crop resolution')
                except (OSError,ValueError,KeyError,TypeError) as exc:
                    issues.append(label+': export framing evidence invalid ('+str(exc)+')')
            if family:
                profile=a.get('export_profile');f=a['file']
                if profile in {'collage-wide','collage-left'} and a['role'] not in {'hero','detail','notes','extra','studio_alt','studio_fifth'}:issues.append(label+': unsupported role for collage crop')
                if profile not in ratios or profile in profiles or not f.get('height') or abs(f.get('width',0)/f['height']-ratios.get(profile,0))>.005:
                    issues.append(label+': invalid or duplicate format')
                profiles.add(profile)
                for k in ['assessment_revision','creative_revision','generation_contract_revision','celebrity_revision','master_sha256','photo_variant','notes_product','scent_key','notes_spec_sha256','companion_of','scent_card_design','source_asset_id','source_photo_role','card_scene_sha256','variant_manifest','variant_manifest_sha256']:
                    if a.get(k)!=primary.get(k):issues.append(label+': different creative/source revision')
                if a.get('sha256')!=f['sha256']:issues.append(label+': export bytes changed')
                if a.get('stage') not in {'draft','final'}:issues.append(label+': not a current export')
                if (a.get('review') or {}).get('choice')=='reject':issues.append(label+': explicitly rejected')
                if a['role']=='video' and (not f.get('audio') or abs(f.get('duration',0)-primary['file'].get('duration',0))>.1):
                    issues.append(label+': audio/duration differs')
            result.append(a)
        if family and primary.get('ordinary_photo_missing_receipt'):
            if root:
                try:
                    from ordinary_photo_missing import validate as validate_missing_photo_profiles
                    validate_missing_photo_profiles(primary, group, profiles, root)
                except (OSError, ValueError, KeyError, TypeError, IndexError) as exc:
                    issues.append(primary['role']+': incomplete required image format family ('+str(exc)+')')
            else:
                issues.append(primary['role']+': incomplete required image format family')
        elif family and primary['role']!='video' and not set(primary.get('required_export_profiles',required)).issubset(profiles):
            issues.append(primary['role']+': incomplete required image format family')
        if is_square_card(primary) and (not family or profiles!={'square'}):
            issues.append('Square scent-card family must contain exactly one square export')
    for alias in [a for a in selected if a.get('alias_of')]:
        matches=[a for a in result if a['asset_id']==alias['alias_of']]
        if len(matches)!=1 or not alias.get('file') or any(
            matches[0]['file'].get(k)!=alias['file'].get(k) for k in ['path','sha256','width','height']):
            issues.append(alias['role']+': story alias must match an included export exactly')
    advisory_video = [a for a in result if a.get('role') == 'video' and a.get('video_visual_advisory')]
    if advisory_video:
        primary = next((a for a in advisory_video if a.get('production_candidate')), advisory_video[0])
        ctx = (primary.get('qa') or {}).get('context')
        if ctx:
            from media_qa import validate_advisory_video_family
            issues.extend(validate_advisory_video_family(advisory_video, ctx, video_qa_policy or {}))
        else:
            issues.append('Advisory video: primary has no QA context')
    return result,issues

def delivery_files(j):
    from product_types import list_cards_required
    files=j.get('delivery_files',j.get('delivery_assets',[]))
    try:cards=list_cards_required(j)
    except ValueError:return []
    return files if cards else [a for a in files if a.get('role')!='notes']
def scope_digest(j):return digest([{'id':a['asset_id'],'sha256':a['file']['sha256'] if a.get('file') else None} for a in delivery_files(j)])
def authorize_scope(c,j,source,basis):
    if not basis:raise ValueError('Explicit authorization basis required')
    c.execute('INSERT OR REPLACE INTO drive_scopes VALUES(?,?,?,?,?,?)',
              (j['id'],j['review_signature'],scope_digest(j),source,basis,stamp()))

def scope_current(c,j):
    if len(delivery_files(j))==len(j['delivery_assets']):return True
    r=c.execute('SELECT * FROM drive_scopes WHERE job=?',(j['id'],)).fetchone()
    return bool(r and r['signature']==j['review_signature'] and r['files_digest']==scope_digest(j))

def source_cleared(store,asset):
    path=store.root/'data/state/source-use-audits.json'
    if not path.exists() or not asset.get('file'):return False
    from file_cache import read_json
    audit=read_json(path).get(asset['file']['sha256'],{})
    if audit.get('status')!='generated_output_provenance_checked' or audit.get('asset_id') not in {asset['asset_id'],asset.get('alias_of')}:return False
    if not audit.get('evidence') or not audit.get('basis'):return False
    for record in audit['evidence']:
        p=(store.root/record['path']).resolve()
        if not p.is_relative_to(store.root.resolve()):return False
        if not os.path.lexists(p):  # evidence that is a removed delivered copy: its exact Drive copy
            import delivered_bytes
            try:delivered_bytes.verified(store.root,p,record['sha256'])
            except delivered_bytes.Unavailable:return False
            continue
        if not p.is_file():return False
        files=getattr(store,'files',None)
        if (files.sha256(p) if files else hashlib.sha256(p.read_bytes()).hexdigest())!=record['sha256']:return False
    return True

def init(c):
    c.executescript('''CREATE TABLE IF NOT EXISTS drive_deliveries(
      id TEXT PRIMARY KEY, job TEXT NOT NULL, signature TEXT NOT NULL,
      status TEXT NOT NULL, created TEXT NOT NULL, updated TEXT NOT NULL, body TEXT NOT NULL);
      CREATE TABLE IF NOT EXISTS drive_transfers(
      id TEXT PRIMARY KEY, delivery_id TEXT NOT NULL, status TEXT NOT NULL,
      updated TEXT NOT NULL, body TEXT NOT NULL);
      CREATE TABLE IF NOT EXISTS drive_scopes(job TEXT PRIMARY KEY,signature TEXT NOT NULL,
      files_digest TEXT NOT NULL,source TEXT NOT NULL,basis TEXT NOT NULL,created TEXT NOT NULL);''')
    c.execute('''CREATE TABLE IF NOT EXISTS drive_chat_authorizations(
      job TEXT PRIMARY KEY, signature TEXT NOT NULL, files_digest TEXT NOT NULL,
      decision_version INTEGER NOT NULL, basis TEXT NOT NULL, expires_at TEXT NOT NULL, created TEXT NOT NULL)''')

def qa_ready(j):
    if not j.get('delivery_batch_ready',j.get('delivery_ready')) or j.get('pending_events'):
        return False
    return bool(delivery_files(j)) and all(a.get('file') and not a.get('comments')
        and (a.get('review') or {}).get('choice')!='reject'
        and release_ready(a,j['review_context'],j.get('video_qa_policy')) for a in delivery_files(j))

def fallback_qa_digest(j):
    return digest([{'id':a['asset_id'],'qa':a.get('qa')} for a in delivery_files(j)])

def fallback_scope_current(c,j):
    r=c.execute('SELECT * FROM drive_scopes WHERE job=?',(j['id'],)).fetchone()
    return bool(r and r['source']=='explicit_fallback_known_defects'
        and r['signature']==j['review_signature'] and r['files_digest']==scope_digest(j))

def fallback_grant(j,cfg,at=None):
    """Explicit exact-file image fallback; failed QA remains failed.

    Partial (deferred-role) batches are deliberately unsupported here.
    """
    at=at or datetime.now(timezone.utc)
    if not j.get('delivery_ready') or j.get('delivery_partial') or j.get('pending_events'):return None
    files=delivery_files(j)
    if not files:return None
    portrait=(j.get('celebrity') or {}).get('quality_check') or {}
    for a in files:
        from set_palette_qa import release_ready as palette_ready
        from bottle_scale_qa import release_ready as scale_ready
        from fourth_closed_box_qa import release_ready as closed_box_ready
        from fifth_photo_qa import release_ready as fifth_ready
        if not palette_ready(a,j['review_context']) or not scale_ready(a,j['review_context']) or not closed_box_ready(a,j['review_context']) or not fifth_ready(a,j['review_context']):return None
        q=a.get('qa',{});f=a.get('file') or {}
        # A celebrity card may use a fallback only when its SOURCE portrait passed
        # quality, its export is bound to that portrait's native crops and its
        # current fit passed. Only the composed card's own QA may have failed.
        if a.get('role')=='celebrity' and not (a.get('portrait_quality_ok') is True
                and (a.get('portrait_fit') or {}).get('status')=='passed'
                and portrait.get('status')=='passed'):return None
        if (a.get('role')=='video' or not f.get('sha256') or a.get('comments')
            or (a.get('review') or {}).get('choice')=='reject'
            or q.get('sha256')!=f['sha256'] or q.get('context')!=j['review_context']):return None
        if q.get('status')=='passed':
            if not release_ready(a,j['review_context'],j.get('video_qa_policy')):return None
        elif q.get('status')!='failed' or not q.get('known_defects') or not q.get('checks') or not q.get('notes'):return None
    for g in cfg.get('desktop_delivery',{}).get('fallback_exceptions',[]):
        if not isinstance(g,dict):continue
        try:expires=datetime.fromisoformat(g.get('expires_at',''))
        except (TypeError,ValueError):continue
        if (expires.tzinfo is not None and at<expires and g.get('id') and isinstance(g.get('basis'),str) and g['basis'].strip()
            and g.get('job')==j['id'] and g.get('signature')==j['review_signature']
            and g.get('context')==j['review_context'] and g.get('files_digest')==scope_digest(j)
            and g.get('qa_digest')==fallback_qa_digest(j)
            and g.get('decision_version')==j['decision']['version']):return g
    return None

def authorize_fallback(store,job):
    j=get_job(store,job);g=fallback_grant(j,store.inputs()[1])
    if not g:raise ValueError('Current explicit exact-file fallback grant required')
    with store.connect() as c:
        c.execute('BEGIN IMMEDIATE')
        authorize_scope(c,j,'explicit_fallback_known_defects',g['basis'])
        return {'delivery_id':enqueue(c,j),'files':len(delivery_files(j)),'authorization':'explicit_fallback_known_defects','grant':g['id']}

def chat_authorized(c,j,at=None):
    at=at or datetime.now(timezone.utc)
    r=c.execute('SELECT * FROM drive_chat_authorizations WHERE job=?',(j['id'],)).fetchone()
    return bool(r and r['signature']==j['review_signature'] and r['files_digest']==scope_digest(j)
        and r['decision_version']==j['decision']['version'] and at<datetime.fromisoformat(r['expires_at'])
        and qa_ready(j))

def authorize_after_qa(store,job):
    """Record an existing explicit chat instruction, never synthesize website votes."""
    j=get_job(store,job);cfg=store.inputs()[1]
    grant=cfg.get('drive_delivery',{}).get('qa_batch_authorization',{})
    if job not in grant.get('jobs',[]) or not grant.get('basis'):
        raise ValueError('No explicit chat authorization for this job')
    if datetime.now(timezone.utc)>=datetime.fromisoformat(grant['expires_at']):
        raise ValueError('Chat batch authorization expired')
    if not qa_ready(j):raise ValueError('Current complete exact-file QA required')
    with store.connect() as c:
        c.execute('BEGIN IMMEDIATE')
        c.execute('INSERT OR REPLACE INTO drive_chat_authorizations VALUES(?,?,?,?,?,?,?)',
            (job,j['review_signature'],scope_digest(j),j['decision']['version'],grant['basis'],grant['expires_at'],stamp()))
        authorize_scope(c,j,'explicit_chat_after_assistant_qa',grant['basis'])
        return {'delivery_id':enqueue(c,j),'files':len(delivery_files(j)),'authorization':'explicit_chat_after_assistant_qa'}

def enqueue(c, j):
    key=digest([j['id'],j['review_signature']])
    c.execute('INSERT OR IGNORE INTO drive_deliveries VALUES(?,?,?,?,?,?,?)',
              (key,j['id'],j['review_signature'],'queued',stamp(),stamp(),json.dumps({'route':j['route']})))
    return key

def summary(c,j):
    row=c.execute('SELECT * FROM drive_deliveries WHERE job=? AND signature=?',
                  (j['id'],j['review_signature'])).fetchone()
    candidates=delivery_files(j)
    # A partial batch stays labelled partial at every status, including uploaded.
    partial={'partial':True,'pending_roles':j.get('delivery_pending_roles',[]),'scope':j.get('delivery_partial_scope','partial_base_set'),**({'coverage':j['delivery_coverage'],'policy_revision':j.get('delivery_partial_revision')} if j.get('delivery_coverage') else {})} if j.get('delivery_partial') else {}
    if not row:return {'status':'not_queued','uploaded':0,'total':len(candidates),**partial}
    files=[]
    for a in candidates:
        if not a.get('file'):continue
        transfer=verified_transfer(c,j,a)
        if transfer:files.append(transfer)
    status=row['status']
    if status=='uploaded' and len(files)!=len(candidates):status='queued'
    elif status=='uploaded' and j.get('delivery_partial_scope')=='reviewed_photo_families':status='partial_uploaded'
    scope=c.execute('SELECT * FROM drive_scopes WHERE job=?',(j['id'],)).fetchone()
    source=scope['source'] if scope and scope['signature']==j['review_signature'] and scope['files_digest']==scope_digest(j) else None
    return {'id':row['id'],'status':status,'uploaded':len(files),'total':len(candidates),'scope_authorized':scope_current(c,j),
            'authorization_source':source,
            'files':[{'name':f['filename'],'id':f['remote_id']} for f in files],**partial}

def verified_transfer(c,j,a):
    if c.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='desktop_slots'").fetchone():
        try:slot=asset_slot(a)
        except ValueError:return None
        if c.execute('SELECT 1 FROM desktop_slots WHERE job=? AND slot=?',(j['id'],slot)).fetchone():return None
    matches=[]
    for row in c.execute("SELECT body FROM drive_transfers WHERE status='verified'"):
        b=json.loads(row['body'])
        if (b.get('job')==j['id'] and b.get('asset_id')==a['asset_id']
            and b.get('sha256')==a['file']['sha256'] and b.get('parent_id')==j['route']['id']):
            matches.append(b)
    if len(matches)>1:raise ValueError('Ambiguous verified receipts for this exact file')
    return matches[0] if matches else None

def assert_live(j,evidence,at=None):
    at=at or datetime.now(timezone.utc)
    checked=datetime.fromisoformat(evidence['checked_at'])
    if checked.tzinfo is None or not 0 <= (at-checked).total_seconds() <= 600:
        raise ValueError('Refresh Drive identity and folder metadata (maximum age 10 minutes)')
    if evidence.get('email')!=EMAIL or evidence.get('link_id')!=PERSONAL:
        raise ValueError('Personal Drive connection required')
    names=folder_names(datetime.fromisoformat(j['date']).date())
    if j['route'].get('level')=='perfume' or (j.get('product_type') in ('handbag','jewelry') and j['route'].get('level')=='product' and j['route'].get('product_type')==j['product_type']):
        names.append(product_folder_name(j,j['route'].get('product_name')))
    chain=evidence.get('chain',[])
    if len(chain)!=len(names):raise ValueError('Verify complete year/month/week/day/perfume destination metadata')
    parent=ROOT_ID
    for item,name in zip(chain,names):
        if (item.get('title',item.get('name'))!=name or
            item.get('mime_type',item.get('mimeType'))!='application/vnd.google-apps.folder' or
            item.get('parent_ids',item.get('parents'))!=[parent] or item.get('trashed')):
            raise ValueError('Drive destination name/type/parent changed')
        parent=item['id']
    if chain[-1]['id']!=j['route']['id'] or chain[-2]['id']!=j['route']['parent_id']:
        raise ValueError('Drive destination differs from approved route')
    if evidence.get('listing_parent_id')!=parent or not evidence.get('listing_complete'):
        raise ValueError('Complete destination listing required for duplicate checks')

def assert_ready(j,cfg,at=None,chat_ok=False,policy_ok=False):
    if not j['approval_current'] and not chat_ok and not policy_ok:raise ValueError('Current exact-file delivery approval required')
    if not j['delivery_ready']:raise ValueError('; '.join(j['delivery_blockers']+j['delivery_holds']))
    # This first attended integration is deliberately limited to the authorized pilot.
    # General timed release will use a separate, tested scheduler, not approval time.
    pilot=cfg.get('drive_delivery',{}).get('attended_pilot',{})
    at=at or datetime.now(timezone.utc)
    if chat_ok:
        grant=cfg.get('drive_delivery',{}).get('qa_batch_authorization',{})
        if j['id'] in grant.get('jobs',[]) and grant.get('basis') and at<datetime.fromisoformat(grant['expires_at']):
            return
        raise ValueError('Explicit chat batch authorization is no longer active')
    if (pilot.get('job')!=j['id'] or not pilot.get('authorized') or
        not pilot.get('authorization') or at>=datetime.fromisoformat(pilot['expires_at'])):
        raise ValueError('Queued for scheduled delivery; automatic release worker is not enabled')

def get_job(store,job):
    # Revalidate this exact set before each file without probing every unrelated
    # historical image/video in the entire schedule on every write.
    queue,cfg=store.inputs()
    raw=next(j for j in queue['jobs'] if j['id']==job)
    routes=json.loads((store.root/'data/state/folder-routes.json').read_text())['routes']
    with store.connect() as c:return store.decorate(c,raw,cfg,routes)

def transfer_slot(body):
    """Logical deliverable identity survives a new candidate ID or file revision."""
    if body.get('role') and body.get('export_profile'):
        return body['role'], body['export_profile']
    # Narrow migration for filenames emitted by this uploader before slot fields.
    match=re.search(r'_\d{2}-(hero|detail|notes|extra|studio_alt|studio_fifth|celebrity|video|story)_([a-z0-9-]+)_[0-9a-f]{12}\.(png|jpg|jpeg|mp4)$',body.get('filename',''))
    return (match[1],match[2]) if match else None


def replacement_for(c, job, asset, parent):
    if asset.get("photo_variant"):return None  # These slots have only desktop receipts; never replace the original card.
    slot=(asset['role'],asset.get('export_profile',asset['role']))
    matches=[]
    for row in c.execute('SELECT id,status,body FROM drive_transfers'):
        body=json.loads(row['body'])
        if body.get('job')!=job:continue
        # A changed asset ID/hash must never bypass an uncertain earlier write.
        if row['status'] in {'reserved','submitted','uncertain'}:
            raise ValueError('Drive write already reserved/submitted; reconcile its outcome before another revision')
        if row['status']=='verified':
            old_slot=transfer_slot(body)
            if old_slot is None:
                raise ValueError('Existing receipt has no reliable role/format; reconcile before delivery')
            if old_slot==slot:matches.append((row['id'],body))
    if len(matches)>1:raise ValueError('Ambiguous existing Drive slot; reconcile duplicate receipts')
    if matches and matches[0][1]['parent_id']!=parent:
        raise ValueError('Existing file belongs to another destination; reconcile routing before replacement')
    return matches[0] if matches else None


def replacement_metadata(previous,evidence):
    """No blind overwrite when the remote file was moved, removed or changed."""
    remote=previous['remote_id']
    if not any(f.get('id')==remote for f in evidence['files']):
        raise ValueError('Previously uploaded file is missing from the destination; reconcile instead of creating a duplicate')
    record=evidence.get('file_metadata',{}).get(remote)
    if not record:
        return {'status':'needs_metadata','tool':'google_drive_get_file_metadata','arguments':{
            'link_id':PERSONAL,'fileId':remote,'fields':'id,name,mimeType,size,parents,trashed,modifiedTime'}}
    # Each metadata read needs its own time; refreshing a folder listing alone is insufficient.
    checked=datetime.fromisoformat(record['checked_at'])
    if checked.tzinfo is None or not 0 <= (datetime.now(timezone.utc)-checked).total_seconds() <= 600:
        raise ValueError('Refresh replacement file metadata (maximum age 10 minutes)')
    m=record['metadata'].get('structuredContent',record['metadata'])
    if (m.get('id')!=remote or m.get('trashed') or
        m.get('parent_ids',m.get('parents'))!=[previous['parent_id']] or
        m.get('title',m.get('name'))!=previous['filename'] or
        int(m.get('size') or 0)!=previous['bytes'] or
        m.get('mime_type',m.get('mimeType'))!=previous['mime_type']):
        raise ValueError('Remote file changed since delivery; reconcile before replacing it')
    old=previous.get('metadata_receipt',{});old=old.get('structuredContent',old)
    old_time=old.get('modified_time',old.get('modifiedTime'))
    if old_time and m.get('modified_time',m.get('modifiedTime'))!=old_time:
        raise ValueError('Remote file modification time changed; reconcile before replacing it')
    return None


def reserve_next(store,job,evidence):
    j=get_job(store,job);cfg=store.inputs()[1]
    if cfg.get('desktop_delivery',{}).get('enabled'):
        raise ValueError('Google Drive desktop worker owns delivery; do not duplicate transfers through the connector')
    with store.connect() as guard:
        if guard.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='desktop_slots'").fetchone() and guard.execute('SELECT 1 FROM desktop_slots WHERE job=?',(job,)).fetchone():
            raise ValueError('Desktop delivery history exists; reconcile before changing upload transport')
    with store.connect() as c:
        c.execute('BEGIN IMMEDIATE')
        if cfg.get('folder_policy',{}).get('per_perfume') and not ((j.get('route') or {}).get('level')=='perfume' if j.get('product_type') not in ('handbag','jewelry') else ((j.get('route') or {}).get('level')=='product' and (j.get('route') or {}).get('product_type')==j['product_type'])):
            raise ValueError('Verified perfume subfolder required; day-folder delivery is disabled')
        assert_ready(j,cfg,chat_ok=chat_authorized(c,j),policy_ok=automation_policy.current(c,cfg,j));assert_live(j,evidence)
        key=enqueue(c,j)
        if not scope_current(c,j):raise ValueError('Expanded formats require explicit delivery authorization')
        for pending in c.execute("SELECT body FROM drive_transfers WHERE status IN ('reserved','submitted','uncertain')"):
            if json.loads(pending['body']).get('job')==job:
                raise ValueError('Drive write already reserved/submitted; reconcile its outcome before continuing')
        roles=list(dict.fromkeys(a['role'] for a in j['delivery_assets']))
        for a in delivery_files(j):
            index=roles.index(a['role'])+1
            if verified_transfer(c,j,a):continue
            token=digest([j['route']['id'],a['asset_id'],a['file']['sha256']])
            old=c.execute('SELECT * FROM drive_transfers WHERE id=?',(token,)).fetchone()
            if old:
                if old['status']=='verified':continue
                raise ValueError('Upload already reserved/submitted; reconcile its outcome without repeating POST')
            previous=replacement_for(c,job,a,j['route']['id'])
            if previous:
                read_command=replacement_metadata(previous[1],evidence)
                if read_command:return read_command
            path=(store.root/a['path']).resolve()
            if hashlib.sha256(path.read_bytes()).hexdigest()!=a['file']['sha256']:
                raise ValueError('File changed before upload')
            slug=re.sub(r'[^a-z0-9]+','-',j['product'].lower()).strip('-')
            profile=re.sub(r'[^a-z0-9-]+','-',a.get('export_profile',a['role']))
            filename=f"{j['date']}_{j['slot']}_{slug}_{index:02d}-{a['role']}_{profile}_{a['file']['sha256'][:12]}{path.suffix.lower()}"
            if any(x.get('title',x.get('name'))==filename for x in evidence.get('files',[])):
                raise ValueError('A matching remote filename already exists without a verified receipt; reconcile, do not duplicate')
            # Snapshot protects the connector from concurrent edits of the source file.
            staging=store.root/'data/state/drive-staging'/token
            staging.mkdir(parents=True,exist_ok=True);frozen=staging/filename
            frozen.write_bytes(path.read_bytes())
            if hashlib.sha256(frozen.read_bytes()).hexdigest()!=a['file']['sha256']:
                raise ValueError('Source changed while preparing immutable upload bytes')
            body={'job':job,'asset_id':a['asset_id'],'path':a['path'],'sha256':a['file']['sha256'],
                  'bytes':a['file']['bytes'],'filename':filename,'parent_id':j['route']['id'],
                  'mime_type':mimetypes.guess_type(filename)[0],'snapshot_path':str(frozen),
                  'approval_signature':j['review_signature'],'reserved_at':stamp(),
                  'role':a['role'],'export_profile':a.get('export_profile',a['role']),
                  'operation':'replace_bytes_in_place' if previous else 'create'}
            if previous:
                body.update(replaces_transfer=previous[0],expected_remote_id=previous[1]['remote_id'],
                            pre_update_metadata=evidence['file_metadata'][previous[1]['remote_id']])
            c.execute('INSERT INTO drive_transfers VALUES(?,?,?,?,?)',(token,key,'reserved',stamp(),json.dumps(body)))
            c.execute("UPDATE drive_deliveries SET status='uploading',updated=? WHERE id=?",(stamp(),key))
            if previous:
                return {'transfer_id':token,'tool':'google_drive_update_file','arguments':{
                    'link_id':PERSONAL,'fileId':body['expected_remote_id'],'file_uri':str(frozen),
                    'name':filename,'mime_type':body['mime_type']}}
            return {'transfer_id':token,'tool':'google_drive_upload_file','arguments':{
                'link_id':PERSONAL,'file_uri':str(frozen),'file_name':filename,
                'parent_folder_id':body['parent_id'],'mime_type':body['mime_type']}}
        c.execute("UPDATE drive_deliveries SET status='uploaded',updated=? WHERE id=?",(stamp(),key))
        return {'status':'uploaded','delivery_id':key}

def submitted(store,token,result):
    with store.connect() as c:
        c.execute('BEGIN IMMEDIATE')
        row=c.execute('SELECT * FROM drive_transfers WHERE id=?',(token,)).fetchone()
        if not row or row['status']!='reserved':raise ValueError('Expected a reserved upload')
        body=json.loads(row['body']);body['upload_result']=result
        data=result.get('structuredContent',result)
        remote=data.get('id',data.get('file_id')) if isinstance(data,dict) else None
        if not remote and isinstance(data,dict) and isinstance(data.get('file'),dict):remote=data['file'].get('id')
        state='submitted' if (remote and not result.get('isError') and
                             (not body.get('expected_remote_id') or remote==body['expected_remote_id'])) else 'uncertain'
        body.update(remote_id=remote,submitted_at=stamp())
        c.execute('UPDATE drive_transfers SET status=?,updated=?,body=? WHERE id=?',(state,stamp(),json.dumps(body),token))
        if state=='uncertain':c.execute("UPDATE drive_deliveries SET status='needs_attention',updated=? WHERE id=?",(stamp(),row['delivery_id']))
    return {'status':state,'remote_id':remote}

def verify(store,token,metadata):
    with store.connect() as c:
        c.execute('BEGIN IMMEDIATE');row=c.execute('SELECT * FROM drive_transfers WHERE id=?',(token,)).fetchone()
        if not row or row['status']!='submitted':raise ValueError('Expected uploaded file awaiting readback')
        body=json.loads(row['body']);m=metadata.get('structuredContent',metadata)
        if (m.get('id')!=body['remote_id'] or m.get('trashed') or
            (body.get('expected_remote_id') and m.get('id')!=body['expected_remote_id']) or m.get('title',m.get('name'))!=body['filename'] or
            m.get('parent_ids',m.get('parents'))!=[body['parent_id']] or
            int(m.get('size') or 0)!=body['bytes'] or m.get('mime_type',m.get('mimeType'))!=body['mime_type']):
            raise ValueError('Uploaded file metadata does not match the planned destination/name/size/type')
        if body.get('replaces_transfer'):
            old=c.execute('SELECT status,body FROM drive_transfers WHERE id=?',(body['replaces_transfer'],)).fetchone()
            if not old or old['status']!='verified':raise ValueError('Replacement predecessor is no longer current')
            prior=json.loads(old['body'])
            if prior['remote_id']!=body['remote_id']:raise ValueError('Replacement changed the Drive file ID')
            prior.update(superseded_by=token,superseded_at=stamp())
            c.execute("UPDATE drive_transfers SET status='superseded',updated=?,body=? WHERE id=?",
                      (stamp(),json.dumps(prior),body['replaces_transfer']))
        body.update(metadata_receipt=metadata,verified_at=stamp(),verification='Drive metadata readback: ID, name, parent, size, MIME; local SHA-256 binds uploaded snapshot, not a remote checksum claim')
        c.execute("UPDATE drive_transfers SET status='verified',updated=?,body=? WHERE id=?",(stamp(),json.dumps(body),token))
    return {'status':'verified','remote_id':body['remote_id']}

def main():
    from dashboard import Store
    p=argparse.ArgumentParser(description=__doc__);sub=p.add_subparsers(dest='command',required=True)
    n=sub.add_parser('next');n.add_argument('job');n.add_argument('--evidence',required=True)
    for command in ['submitted','verify']:
        n=sub.add_parser(command);n.add_argument('transfer');n.add_argument('--receipt',required=True)
    n=sub.add_parser('enqueue');n.add_argument('job')
    n=sub.add_parser('authorize-after-qa');n.add_argument('job')
    n=sub.add_parser('authorize-fallback');n.add_argument('job')
    n=sub.add_parser('authorize-formats');n.add_argument('job');n.add_argument('--basis',required=True)
    args=p.parse_args();s=Store()
    if args.command=='authorize-after-qa':result=authorize_after_qa(s,args.job)
    elif args.command=='authorize-fallback':result=authorize_fallback(s,args.job)
    elif args.command=='next':result=reserve_next(s,args.job,json.loads(Path(args.evidence).read_text()))
    elif args.command in {'enqueue','authorize-formats'}:
        j=get_job(s,args.job)
        if not j['approval_current']:raise ValueError('Current approval required')
        with s.connect() as c:
            if args.command=='authorize-formats':authorize_scope(c,j,'explicit_user_chat',args.basis)
            result={'delivery_id':enqueue(c,j),'files':len(delivery_files(j))}
    else:result=globals()[args.command](s,args.transfer,json.loads(Path(args.receipt).read_text()))
    print(json.dumps(result,ensure_ascii=False))

if __name__=='__main__':main()

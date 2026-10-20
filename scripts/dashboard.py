#!/usr/bin/env python3
"""Local Belle House review dashboard. Approvals queue connector delivery; no direct Google calls."""
import argparse
import hashlib
import json
import mimetypes
import secrets
import sqlite3
import sys
import subprocess
from PIL import Image
from datetime import datetime, timezone, date, timedelta
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlparse, parse_qs, quote

import photo_set
import automation_policy
import delivery_schedule
from file_cache import FileCache
import celebrity
import collection_reuse
import portrait_quality
import drive_delivery
import desktop_delivery
from folder_names import resolve_route

ROOT = Path(__file__).resolve().parents[1]

def budget_month():
    from zoneinfo import ZoneInfo
    return datetime.now(ZoneInfo('Asia/Ho_Chi_Minh')).strftime('%Y-%m')

def now():
    return datetime.now(timezone.utc).isoformat()

def digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, ensure_ascii=False).encode()).hexdigest()

def read(path, default):
    return json.loads(path.read_text()) if path.exists() else default

class Conflict(ValueError): pass
class WorkerCoverageChanged(ValueError): pass

def probe_media(p):
    """Technical probe the dashboard validates formats with (also kept for a removed exact cloud copy)."""
    if p.suffix.lower() in {'.mp4','.mov'}:
        try:
            r=subprocess.run(['ffprobe','-v','error','-show_entries','stream=codec_type,width,height,duration:format=duration','-of','json',str(p)],capture_output=True,text=True,timeout=15,check=True)
            m=json.loads(r.stdout);s=next(x for x in m['streams'] if x.get('codec_type')=='video')
            return {'width':s['width'],'height':s['height'],'duration':float(s.get('duration',m.get('format',{}).get('duration',0))),
                    'audio':any(x.get('codec_type')=='audio' for x in m['streams'])}
        except (OSError,subprocess.SubprocessError,ValueError,KeyError,IndexError,StopIteration): return {}
    try:
        with Image.open(p) as im: return {'width':im.width,'height':im.height}
    except (OSError,ValueError): return {}


class Store:
    def __init__(self, root=ROOT, db=None):
        self.root = Path(root)
        self.db = Path(db) if db else self.root / 'data/state/dashboard.sqlite3'
        self.db.parent.mkdir(parents=True, exist_ok=True)
        self.files = FileCache(self.db.parent / 'file-cache.sqlite3')
        with self.connect() as c:
            c.executescript('''CREATE TABLE IF NOT EXISTS decisions(job TEXT PRIMARY KEY, version INTEGER NOT NULL, body TEXT NOT NULL);
                CREATE TABLE IF NOT EXISTS events(id INTEGER PRIMARY KEY AUTOINCREMENT, job TEXT NOT NULL, action TEXT NOT NULL, payload TEXT NOT NULL, created TEXT NOT NULL, handled TEXT);
                CREATE TABLE IF NOT EXISTS worker(job TEXT PRIMARY KEY, body TEXT NOT NULL);
                CREATE TABLE IF NOT EXISTS reference_feedback(id TEXT PRIMARY KEY, version INTEGER NOT NULL, body TEXT NOT NULL);''')
            automation_policy.init(c)
            drive_delivery.init(c)
    def connect(self):
        c = sqlite3.connect(self.db, timeout=10)
        c.row_factory = sqlite3.Row
        return c
    def inputs(self):
        from read_schedule import expand_multi_perfume_jobs
        cfg=read(self.root/'config/workflow.json', {})
        routes=read(self.root/'data/state/folder-routes.json',{}).get('routes',cfg.get('folder_routes',{}))
        return expand_multi_perfume_jobs(read(self.root/'data/queue.json', {'jobs': []}),
                                        {**cfg,'folder_routes':routes}), cfg
    def evidence(self, job):
        return read(self.root/f'data/state/reviews/{job}.json', {})
    def decision(self, c, job):
        r = c.execute('SELECT * FROM decisions WHERE job=?', (job,)).fetchone()
        return ({**json.loads(r['body']), 'version': r['version']} if r else {'version':0,'draft_reviews':{},'draft_comments':[],'extra':True,'video':True})
    def probe(self, p):
        return probe_media(p)
    @staticmethod
    def valid_format(role, info, video_format='short'):
        if not info or not info.get('height'): return False
        ratio=info['width']/info['height']
        target={'hero':3/4,'notes':1,'detail':1,'extra':1,'studio_alt':1,'studio_fifth':1,'story':9/16,'celebrity':3/4,'video':9/16}.get(role)
        if role in collection_reuse.ROLES: target=1
        if target is None or abs(ratio-target)>.005:return False
        if role!='video': return not info.get('duration')
        duration=info.get('duration',0)
        if video_format=='short': return 4<=duration<=8
        if video_format=='feature': return 10<=duration<=30
        return False
    def valid_asset_format(self, role, asset, assets, video_format='short'):
        """A partial ordinary family may nominate its actual authenticated profile."""
        if role != 'studio_alt' or not asset.get('ordinary_photo_missing_receipt'):
            return self.valid_format(role, asset.get('file'), video_format)
        try:
            import ordinary_photo_missing
            import delivered_bytes
            if asset.get('role') != role:
                return False
            family=asset.get('format_family')
            if not family:return False
            group=[a for a in assets if a.get('format_family')==family and a.get('stage')!='historical']
            profiles={a.get('export_profile') for a in group}
            if not group or len(group)!=len(profiles):return False
            ordinary_photo_missing.validate(asset,group,profiles,self.root)
            manifest_path=ordinary_photo_missing.pinned(self.root,{
                'path':asset.get('export_manifest'),'sha256':asset.get('export_manifest_sha256')})
            manifest=json.loads(manifest_path.read_text())
            info=asset.get('file') or {}
            matches=[e for e in manifest['exports'] if e['profile']==asset.get('export_profile')
                     and e['output_sha256']==info.get('sha256')]
            if len(matches)!=1:return False
            entry=matches[0]
            actual=(self.root/asset['path']).resolve()
            recorded=Path(manifest['output_dir'])/entry['filename']
            if not recorded.is_absolute():recorded=self.root/recorded
            return bool(recorded.resolve()==actual
                        and delivered_bytes.sha256(self.root,actual)==info.get('sha256')  # local, or its verified Drive copy
                        and entry.get('source_sha256')==asset.get('master_sha256')
                        and entry['geometry']['output_size']==[info.get('width'),info.get('height')]
                        and not info.get('duration'))
        except (ValueError,TypeError,KeyError,OSError):
            return False
    def asset_identity(self, rel):
        if not rel: return None
        p=(self.root/rel).resolve()
        allowed=any(p.is_relative_to((self.root/d).resolve()) for d in ['assets','outputs'])
        if not allowed: return None
        if p.suffix.lower() not in {'.jpg','.jpeg','.png','.webp','.mp4','.mov'}: return None
        if not p.is_file():
            import output_archive
            try: info=output_archive.asset(self,rel)
            except ValueError: return None
            return {k:info[k] for k in ('path','url','sha256','bytes')} if info else None
        return {'path':rel,'url':'/media?path='+quote(rel),'sha256':self.files.sha256(p),'bytes':p.stat().st_size}
    def asset(self, rel):
        info=self.asset_identity(rel)
        # Every asset view retains fresh technical probes; signature needs only SHA.
        if info and not (self.root/rel).is_file():
            import output_archive
            return output_archive.asset(self,rel)
        return {**info,**self.probe((self.root/rel).resolve())} if info else None
    def signature(self, job, evidence, d, route):
        assets=[]
        for a in evidence.get('assets',[]):
            info=self.asset_identity(a.get('path'))
            assets.append({**a, 'current_sha256':info['sha256'] if info else None})
        return digest({'brief':job['brief_revision'],'evidence':evidence,'assets':assets,'route':route,
                       'creative':{k:d.get(k) for k in ['product','direction','notes','extra','video']}})
    def draft_context(self, job, evidence):
        # Candidate additions do not invalidate an unchanged pick; source/product changes do.
        if job.get('product_type') == 'jewelry' or evidence.get('product_type') == 'jewelry':
            return digest({'brief':job['brief_revision'], 'product_type':'jewelry',
                           'product_name':evidence.get('product_name'),
                           'jewelry_identity':evidence.get('jewelry_identity'),
                           'product_details_assessment':evidence.get('product_details_assessment'),
                           'reference':self.asset(evidence.get('reference_path'))})
        if job.get('product_type') == 'handbag' or evidence.get('product_type') == 'handbag':
            return digest({'brief':job['brief_revision'], 'product_type':'handbag',
                           'product_name':evidence.get('product_name'),
                           'handbag_identity':evidence.get('handbag_identity'),
                           'product_details_assessment':evidence.get('product_details_assessment'),
                           'reference':self.asset(evidence.get('reference_path'))})
        return digest({'brief':job['brief_revision'], 'product':{k:evidence.get(k) for k in
                      ['product_name','concentration','size','official_url','reference_path']},
                      'reference':self.asset(evidence.get('reference_path')),
                      'scent_assessment':evidence.get('scent_assessment')})
    def assessment(self, evidence):
        if evidence.get('product_type') == 'jewelry':
            from product_types import validate_jewelry_identity
            try:
                identity=validate_jewelry_identity(evidence.get('jewelry_identity') or {}, self.root)
            except (ValueError, OSError, KeyError, TypeError) as exc:
                return {'status':'pending','kind':'product_details','reason':str(exc)}
            return {**(evidence.get('product_details_assessment') or {}),
                    'status':'available','kind':'product_details','identity':identity}
        if evidence.get('product_type') == 'handbag':
            from product_types import validate_handbag_identity
            try:
                identity=validate_handbag_identity(evidence.get('handbag_identity') or {}, self.root)
            except (ValueError, OSError, KeyError, TypeError) as exc:
                return {'status':'pending','kind':'product_details','reason':str(exc)}
            return {**(evidence.get('product_details_assessment') or {}),
                    'status':'available','kind':'product_details','identity':identity}
        a=evidence.get('scent_assessment')
        if not a: return {'status':'pending'}
        keys=['product_name','concentration','size','official_url']
        if not a.get('product') or any(a['product'].get(k)!=evidence.get(k) for k in keys):
            return {'status':'stale','reason':'The selected product changed. Its scent assessment needs a new source check.'}
        # Normalize legacy display shapes without rewriting source/approval context.
        display={**a,'status':'available'}
        if isinstance(display.get('character'),str):display['character']=[display['character']]
        if isinstance(display.get('quick_view'),dict):
            quick=display['quick_view']
            display['quick_view']={**quick,'palette':[
                {**item,'color':item.get('color',item.get('hex'))}
                for item in quick.get('palette',[])]}
        return display
    def draft_binding(self, a, context):
        return {'asset_id':a.get('id') or a.get('path'), 'path':a.get('path'),
                'sha256':a['file']['sha256'], 'context':context,
                **({'celebrity_revision':a.get('celebrity_revision'),'celebrity_context':a.get('celebrity_context')} if a.get('role')=='celebrity' else {}),
                'role':a.get('role'), 'medium':'videos' if a.get('role')=='video' else 'images'}
    def decorate(self, c, j, cfg, routes, full_gates=False):
        import output_archive
        archived=output_archive.archived_view(self,j)
        if archived:return archived
        from media_qa import release_ready
        d=self.decision(c,j['id']); ev=self.evidence(j['id']); route=resolve_route(routes,j,cfg)
        from photo_set import workflow_fields, validate_enrollment
        if workflow_fields(ev):j={**j, **validate_enrollment(ev, j.get('posting_date') or j.get('date'))}
        sig=self.signature(j,ev,d,route)
        # Gate fields are computed here only; values saved in evidence are never trusted.
        assets=[{**{k:v for k,v in a.items() if k not in ('image_qa_gate','image_qa_required','image_provenance_gate','visual_qa_advisory','required_deliverable_availability','palette_qa_required','palette_qa_gate','bottle_scale_qa_required','bottle_scale_qa_gate','fourth_closed_box_required','fourth_closed_box_gate','fifth_photo_gate','missing_scent_card_variants','handbag_video_required','handbag_video_gate','celebrity_advisory_gate')},'file':self.asset(a.get('path'))} for a in ev.get('assets',[])]
        context=self.draft_context(j,ev)
        for a in assets:
            # Job enrollment controls required roles; only an asset's own
            # provenance controls its naming. Expanding a delivered set must
            # leave its historical assets and receipt filenames unchanged.
            a.update(workflow_fields(a))
            a['release_qa_ok']=release_ready(a,context,cfg.get('video_qa_policy'))
            if a.get('role')=='celebrity': a['celebrity_context']=digest(ev.get('celebrity_assessment',{}))
            a['asset_id']=a.get('id') or a.get('path')
            saved=d.get('draft_reviews',{}).get(a['asset_id'])
            binding=self.draft_binding(a,context) if a['file'] else None
            a['review']=saved if saved and binding and all(saved.get(k)==v for k,v in binding.items()) else None
            a['comments']=[x for x in d.get('draft_comments',[]) if binding and all(x.get(k)==v for k,v in binding.items())]
        celebrity_info=celebrity.assess(ev.get('celebrity_assessment'),j)
        celebrity_advisory=cfg.get('celebrity_policy',{}).get('usage_evidence_gate')=='advisory'
        celebrity_info['usage_evidence_advisory']=celebrity_advisory
        quality_required=cfg.get('celebrity_policy',{}).get('portrait_quality_required',False)
        # Text-only research may record portrait_source: null; that is an absent portrait, not a pass.
        portrait=celebrity_info.get('portrait_source')
        if not isinstance(portrait,dict):portrait={}
        quality=portrait_quality.assess(self.root/portrait.get('source',''),portrait,celebrity_info.get('portrait_quality'),read(self.root/'config/export-profiles.json',{}).get('profiles',{})) if quality_required and celebrity_info.get('person') else None
        if quality:celebrity_info['quality_check']=quality
        quality_ok=not quality_required or bool(quality and quality['status']=='passed' and quality.get('crops'))
        for a in assets:
            if a.get('role')=='celebrity':
                a['portrait_quality_ok']=not quality_required or bool(quality_ok and portrait_quality.asset_matches(self.root,a,quality['source_sha256'],quality.get('crops')))
                fit=portrait_quality.fit_receipt(self.root,a) if quality_required else None
                if fit is not None:
                    # Newer compositions carry fit evidence: it must still bind this portrait and the current assessment.
                    a['portrait_fit']=portrait_quality.assess_fit(quality and quality.get('source_sha256'),{'assessment_revision':(ev.get('scent_assessment') or {}).get('revision')},fit.get('visual_review'))
                    a['portrait_quality_ok']=a['portrait_quality_ok'] and a['portrait_fit']['status']=='passed'
                elif quality_required:
                    a['portrait_fit']={'status':'not_recorded','note':'Composed before portrait-fit evidence was required (29 Sep 2026); advisory.'}
        story_format=ev.get('story_plan',{}).get('format',ev.get('motion_brief',{}).get('format',cfg.get('video_format_policy',{}).get('default_story_format','short')))
        story_role='story' if story_format=='still' else 'video'
        def chosen(role):
            # A current exact-file pick is already reviewed. No manual stage promotion.
            picked=[a for a in assets if a.get('role')==role and a.get('stage') in {'draft','final'} and (a.get('review') or {}).get('choice')=='pick']
            if picked: return picked
            machine_mode=(automation_policy.settings(c,cfg)['enabled'] or
                j['id'] in cfg.get('drive_delivery',{}).get('qa_batch_authorization',{}).get('jobs',[]))
            if machine_mode:
                nominated=[a for a in assets if a.get('role')==role and a.get('production_candidate')
                    and a.get('stage')=='draft' and not a.get('comments')
                    and (a.get('review') or {}).get('choice') not in {'reject','clear'}]
                if nominated:return nominated
            return [a for a in assets if a.get('role')==role and a.get('stage')=='final'
                    and a['asset_id'] not in d.get('draft_reviews',{})]
        from product_types import list_cards_required
        cards_required = j.get('product_type') != 'unresolved' and list_cards_required(j)
        required=['hero','detail']+(['notes'] if cards_required else [])+[story_role]+(['extra'] if cfg.get('scent_card_policy',{}).get('standalone_photo_exports') or (d.get('extra') and chosen('extra')) else [])
        photo_roles=photo_set.required_roles(j,ev,cfg,{r:True for r in ('studio_alt','studio_fifth') if chosen(r)})
        if 'studio_alt' in photo_roles:
            required=list(dict.fromkeys(required+list(photo_roles)))
        # A verified match creates work immediately; portrait rights gate production,
        # not whether this required addition is counted in completion.
        if celebrity_info['claim_verified'] or any(a.get('role')=='celebrity' for a in assets): required.append('celebrity')
        collection_error=None
        if ev.get('collection_reuse'):
            required=list(collection_reuse.ROLES)
            try: collection_reuse.validate(self.root,j,ev)
            except (ValueError,OSError,KeyError,TypeError) as exc: collection_error=str(exc)
        finals={role:chosen(role) for role in required}
        delivery_assets=[a for items in finals.values() for a in items]
        gate_members=None
        gate_expansion=None
        if getattr(self,'delivery_view',False) and not full_gates:
            gate_expansion=drive_delivery.expand_formats(delivery_assets,assets,self.root,job=j,video_qa_policy=cfg.get('video_qa_policy'))
            expanded,_=gate_expansion
            # Membership comes from the real expander, never a second family rule.
            gate_members={id(a) for a in delivery_assets+expanded}
        self.image_gates(j,assets,finals,context,cfg,gate_members)
        if j.get('product_type', 'perfume') == 'perfume':
            from media_qa import advisory_video_metadata
            for a in assets:
                if a.get('role') != 'video':
                    continue
                meta = advisory_video_metadata(a, context, cfg.get('video_qa_policy', {}))
                if meta:
                    a['visual_qa_advisory'] = meta
        sig=digest({'set':sig,'required_roles':required,'delivery_selection':[{'id':a['asset_id'],'sha256':a['file']['sha256'] if a['file'] else None} for a in delivery_assets]})
        selected_count=sum(any(a.get('role')==role and a.get('stage') in {'draft','final'} and (a.get('review') or {}).get('choice')=='pick' for a in assets) for role in required)
        selection_progress={'selected':selected_count,'total':len(required),'percent':round(100*selected_count/len(required))}
        celebrity_pending=('Create and pick the additional celebrity image.' if celebrity_advisory else
                           'Verify the celebrity’s connection to this exact perfume.' if not celebrity_info['claim_verified'] else
                           'Find a portrait cleared for reuse, then create and review the celebrity image.' if not celebrity_info['production_eligible'] else
                           'Create and pick the additional celebrity image.')
        celebrity_pending_reason=None
        if quality and not quality_ok:
            # Distinguish "nothing found" from "found but too small" from "not inspected yet".
            codes=set(quality.get('reasons',[]))
            researched=[x for x in (celebrity_info.get('portrait_research') or {}).get('candidates',[]) if isinstance(x,dict)]
            if not portrait.get('source') and researched:
                # Candidates were examined but none is selected; this says nothing about
                # whether a suitable photograph exists beyond the recorded search.
                failed=[x for x in researched if (x.get('quality_geometry') or {}).get('status')=='blocked']
                small=sorted({n for x in failed for n,g in ((x.get('quality_geometry') or {}).get('crops') or {}).items() if isinstance(g,dict) and g.get('upscaled')})
                if len(failed)==len(researched):
                    celebrity_pending_reason='recorded_candidates_failed'
                    celebrity_pending=(f'{len(researched)} researched portrait candidate(s) recorded; none selected because their recorded size checks failed'
                        +(f' (too small for: {", ".join(small)})' if small else '')
                        +'. This covers only the search so far, not proof that no suitable original exists; look for larger originals or other photographs.')
                else:
                    celebrity_pending_reason='candidate_selection_pending'
                    celebrity_pending=f'{len(researched)} researched portrait candidate(s) recorded; select one as the portrait source and run its quality check.'
            elif not portrait.get('source') or 'missing_source' in codes:
                celebrity_pending_reason='no_candidate'
                celebrity_pending='No portrait candidate has been researched or recorded yet. Research an authentic high-resolution original of this person.'
            elif codes&{'crop_too_small','invalid_profiles'}:
                small=[n for n,g in quality.get('crops',{}).items() if g.get('upscaled')]
                celebrity_pending_reason='crop_failed'
                celebrity_pending=('The recorded portrait is too small for: '+', '.join(small)+'. Find a larger original; never upscale.') if small else 'The recorded portrait cannot produce every required crop. Find a different original.'
            else:
                celebrity_pending_reason='inspection_pending'
                celebrity_pending='A portrait candidate is recorded; inspect face detail and every exact crop, then record the review.'
        elif quality and quality_ok and not any(a.get('role')=='celebrity' for a in assets):
            celebrity_pending_reason='awaiting_composition'
            celebrity_pending='The portrait passed source quality checks. Compose the celebrity card, then run its QA.'
        video_format=story_format
        plan=ev.get('story_plan',{})
        allocation=plan.get('allocation',{})
        boost_pending=(cfg.get('video_format_policy',{}).get('require_boost_allocation_audit',False)
            and str(j.get('source',{}).get('Boost?','')).strip().upper()=='YES'
            and (allocation.get('revision')!='boost-audit-v2'
                 or allocation.get('source_revision')!=j.get('brief_revision')
                 or not allocation.get('reason')
                 or allocation.get('status') not in {'selected','deferred_daily_cap','deferred_by_user','deferred_budget'}
                 or (allocation.get('status')=='selected') != (story_role=='video')))
        plan_current=(not plan.get('source_revision') or plan['source_revision']==j.get('brief_revision')) and (not plan.get('date') or plan['date']==j['date'])
        format_agrees=story_role!='video' or not ev.get('motion_brief') or ev['motion_brief'].get('format','short')==video_format
        if cfg.get('video_format_policy',{}).get('default_story_format'):
            sig=digest({'set':sig,'story_format':story_format,'audio_required':cfg.get('video_audio_policy',{}).get('required')})
        ready=plan_current and format_agrees and not boost_pending and all(len(items)==1
                  and (role!='celebrity' or ((celebrity_advisory or celebrity_info['production_eligible']) and items[0].get('celebrity_revision')==celebrity_info.get('revision')))
                  and (role!='video' or items[0].get('video_format','short')==video_format)
                  and self.valid_asset_format(role,items[0],assets,video_format)
                  and (role!='video' or not cfg.get('video_audio_policy',{}).get('required')
                       or items[0]['file'].get('audio') is True)
                  for role,items in finals.items())
        daily_conflict=False
        if story_role=='video' and cfg.get('video_format_policy',{}).get('max_video_perfumes_per_posting_day')==1:
            queue,_=self.inputs()
            selected=[]
            for other in queue['jobs']:
                if other['date']!=j['date']: continue
                oe=self.evidence(other['id'])
                fmt=oe.get('story_plan',{}).get('format',oe.get('motion_brief',{}).get('format','still'))
                if fmt in {'short','feature'}: selected.append((other['id'],other.get('brief_revision'),fmt))
            from planning import daily_video_exception
            exception=daily_video_exception(cfg['video_format_policy'],j['date'],selected)
            daily_conflict=len(selected)>1 and not exception
            sig=digest({'set':sig,'daily_selection':selected})
        ready=ready and not daily_conflict and ('celebrity' not in required or quality_ok and all(a.get('portrait_quality_ok') for a in finals.get('celebrity',[])))
        # Each blocker/hold carries the role it belongs to (None = whole set), so
        # partial release decisions never depend on matching message text.
        blockers=[]; delivery_holds=[]; blocker_roles=[]; hold_roles=[]; hold_records=[]
        def block(text,role=None):blockers.append(text);blocker_roles.append(role)
        def hold(text,role=None,kind=None,asset=None):
            delivery_holds.append(text);hold_roles.append(role)
            hold_records.append({'kind':kind,'asset_id':(asset or {}).get('asset_id'),'sha256':((asset or {}).get('file') or {}).get('sha256')})
        if 'product_type' in j and j['product_type'] not in ('perfume', 'handbag', 'jewelry'):
            block('Resolve the product category from the read-only schedule before production.');ready=False
        if j.get('product_type') == 'handbag':
            assessment=self.assessment(ev)
            if ev.get('product_type') != 'handbag' or assessment.get('status') != 'available':
                block('Handbag identity and authenticated reference evidence are required.');ready=False
            if ev.get('scent_assessment'):
                block('Handbag evidence cannot contain a perfume scent assessment.');ready=False
            if any(a.get('product_type') != 'handbag' for a in delivery_assets):
                block('Every selected handbag asset must retain its product category.');ready=False
            if any(a.get('card_kind') != 'product_details' for a in finals.get('notes', [])):
                block('Handbag cards require verified product details.','notes');ready=False
        if j.get('product_type') == 'jewelry':
            assessment=self.assessment(ev)
            if ev.get('product_type') != 'jewelry' or assessment.get('status') != 'available':
                block('Jewelry identity and authenticated reference evidence are required.');ready=False
            if ev.get('scent_assessment'):
                block('Jewelry evidence cannot contain a perfume scent assessment.');ready=False
            if any(a.get('product_type') != 'jewelry' for a in delivery_assets):
                block('Every selected jewelry asset must retain its product category.');ready=False
            if any(a.get('card_kind') != 'product_details' for a in finals.get('notes', [])):
                block('Jewelry cards require verified product details.','notes');ready=False
        if collection_error:
            block('Collection reuse: '+collection_error);ready=False
        if boost_pending:block('Boosted perfume: video allocation is unresolved; select video or record a current explained deferral.','video')
        # Without a single chosen card, the role loop below reports the same pending reason.
        if 'celebrity' in required and not quality_ok and len(finals.get('celebrity',[]))==1:block('Celebrity image: '+celebrity_pending,'celebrity')
        if any(not a.get('portrait_quality_ok') for a in finals.get('celebrity',[])):block('Celebrity image: export is not bound to a passed original portrait and native-resolution crop.','celebrity')
        labels={'hero':'Context hero','detail':'Scent studio','notes':'Scent notes','video':'Story video','story':'Still story','extra':'Third scent photograph','studio_alt':'Fourth studio photograph','studio_fifth':'Fifth box-free studio photograph','celebrity':'Celebrity image'}
        if j.get('product_type') in ('handbag', 'jewelry'):
            labels.update(detail='Product studio', notes='Product details', extra='Third studio photograph')
        for role,items in finals.items():
            label=labels.get(role,collection_reuse.ROLES.get(role,role))
            if len(items)!=1:
                block(f'{label}: {celebrity_pending}' if role=='celebrity' else f'{label}: choose one current file.',role); continue
            a=items[0]
            if not a['file']: block(f'{label}: file is missing.',role)
            elif not self.valid_asset_format(role,a,assets,video_format): block(f'{label}: format or duration needs correction.',role)
            source_audit=drive_delivery.source_cleared(self,a)
            if a.get('reuse_cleared') is not True and not source_audit and not (role=='celebrity' and celebrity_advisory): hold(f'{label}: source-use check is pending; your approval will not bypass it.',role,'source_use',a)
            if role=='celebrity':
                if not celebrity_advisory and not celebrity_info['production_eligible']: block('Celebrity image: current usage evidence and portrait permission are required.',role)
                if a.get('celebrity_revision')!=celebrity_info.get('revision'): block('Celebrity image: selected file belongs to an older creative revision.',role)
            if role=='video':
                if j.get('product_type') == 'jewelry':
                    block('Jewelry video explicitly pending: authenticated motion contract is not implemented.',role)
                if a.get('video_format','short')!=video_format: block('Story video: selected format differs from the plan.',role)
                if cfg.get('video_audio_policy',{}).get('required') and not (a.get('file') or {}).get('audio'): block('Story video: sound is missing.',role)
                if a.get('qa',{}).get('status')=='pending' and a['qa'].get('reason'):
                    hold('Video QA: '+a['qa']['reason'],role)
        if not plan_current or not format_agrees: block('The story plan needs updating for this posting date.')
        if daily_conflict: block('More than one perfume has video selected for this posting day.')
        if not route: block('The Drive destination needs verification.')
        # Expansion reads file/source/review metadata, never computed image gates.
        # Reuse that same real validation instead of decoding every card twice.
        delivery_files,format_issues=gate_expansion if gate_expansion is not None else drive_delivery.expand_formats(delivery_assets,assets,self.root,job=j,video_qa_policy=cfg.get('video_qa_policy'))
        if gate_members is not None and any(id(a) not in gate_members for a in delivery_files):
            return self.decorate(c,j,cfg,routes,full_gates=True)
        for a in delivery_files:
            if j.get('product_type') in ('handbag','jewelry') and (a.get('product_type') != j['product_type']
                    or (a.get('role') == 'notes' and a.get('card_kind') != 'product_details')):
                hold('Every handbag export must retain authenticated product category and card kind.');ready=False
            from media_qa import availability_ready
            availability = availability_ready(a,context)
            closed=a.get('fourth_closed_box_gate') or {}
            if a.get('fourth_closed_box_required') and not closed.get('ok') and not availability:
                hold('Fourth photo requires bottle beside closed retail box: '+str((closed.get('issues') or ['proof missing'])[0]),a['role'],'fourth_closed_box',a)
                ready=False
            scale=a.get('bottle_scale_qa_gate') or {}
            from bottle_scale_qa import release_ready as scale_release_ready
            if a.get('bottle_scale_qa_required') and not scale_release_ready(a,context) and not availability:
                hold(f"{labels.get(a['role'],a['role'])} / {a.get('export_profile','primary')}: bottle prominence requires correction ({(scale.get('issues') or ['gate failed'])[0]}).",a['role'],'bottle_scale',a)
                ready=False
            palette=a.get('palette_qa_gate') or {}
            if a.get('palette_qa_required') and not palette.get('ok') and not availability:
                hold(f"{labels.get(a['role'],a['role'])} / {a.get('export_profile','primary')}: palette cohesion requires correction ({(palette.get('issues') or ['gate failed'])[0]}).",a['role'],'palette',a)
                ready=False
            gate=a.get('image_qa_gate')
            if a.get('image_qa_required') and gate and not gate.get('ok') and (a.get('qa') or {}).get('status')=='passed' and not a.get('visual_qa_advisory'):
                hold(f"{labels.get(a['role'],a['role'])} / {a.get('export_profile','primary')}: observed image QA incomplete ({(gate.get('issues') or ['gate failed'])[0]}).",a['role'])
        if quality_required:
            for a in delivery_files:
                if a['role']=='celebrity' and not a.get('portrait_quality_ok'):
                    format_issues.append('Celebrity / '+a.get('export_profile','primary')+': original portrait quality or export binding needs correction.')
        # Format issues are re-derived per subset for partial release (below).
        for issue in format_issues:block(issue,'formats')
        ready=ready and not format_issues
        for a in delivery_files:
            if a in delivery_assets:continue
            if a.get('reuse_cleared') is not True and not drive_delivery.source_cleared(self,a) and not (a['role']=='celebrity' and celebrity_advisory):
                hold(f"{a['role']} / {a.get('export_profile')}: source-use check is pending.",a['role'],'source_use',a)
        w=c.execute('SELECT body FROM worker WHERE job=?',(j['id'],)).fetchone()
        pending=c.execute('SELECT COUNT(*) FROM events WHERE job=? AND handled IS NULL',(j['id'],)).fetchone()[0]
        try:
            partial=self.partial_release(c,j,cfg,d,context,sig,required,finals,assets,story_role,route,pending,ready,
                blockers,blocker_roles,delivery_holds,hold_roles,delivery_files,format_issues,celebrity_pending,celebrity_info,gate_members,hold_records)
        except WorkerCoverageChanged:
            return self.decorate(c,j,cfg,routes,full_gates=True)
        if partial:
            sig=partial['signature']
            delivery_assets=partial['assets'];delivery_files=partial['files']
        result={**j,'decision':d,'evidence':ev,'assessment':self.assessment(ev),'assets':assets,'route':route,'required_roles':required,'review_signature':sig,
                'delivery_assets':delivery_assets,'delivery_files':delivery_files,'delivery_blockers':blockers,'delivery_holds':delivery_holds,
                'selection_progress':selection_progress,'celebrity_pending':celebrity_pending,'celebrity_pending_reason':celebrity_pending_reason,'video_qa_policy':cfg.get('video_qa_policy',{}),
                # A partial batch never makes the whole set ready.
                'delivery_ready':bool(ready and route and not delivery_holds and not partial),
                'celebrity':celebrity_info,'story_format':story_format,'daily_video_conflict':daily_conflict,'review_context':context,'approval_current':d.get('approved_signature')==sig,'can_approve':bool(ready and route),'pending_events':pending,
                'worker':json.loads(w[0]) if w else {},'reference':self.asset(ev.get('reference_path')),
                'screenshot':self.asset(ev.get('screenshot_path'))}
        missing_cards={v['asset_id']:v for a in delivery_assets for v in a.get('missing_scent_card_variants',[])}
        result['missing_scent_card_variants']=list(missing_cards.values())
        result['photo_set_complete']=not missing_cards and not format_issues and all(finals.get(r) for r in photo_roles) and not (partial and (partial.get('closed_box_partial') or partial.get('photo_family_partial')))
        result['visual_qa_advisory'] = bool(any(a.get('visual_qa_advisory') for a in delivery_files))
        result['visual_rework_queue'] = [{'asset_id':a['asset_id'], 'sha256':(a.get('file') or {}).get('sha256'),
            'qa_status':(a.get('qa') or {}).get('status','missing'), 'known_defects':(a.get('qa') or {}).get('known_defects',[]),
            'observed_issues':(a.get('image_qa_gate') or {}).get('issues',[]),
            'palette_issues':(a.get('palette_qa_gate') or {}).get('issues',[]),
            'scale_issues':(a.get('bottle_scale_qa_gate') or {}).get('issues',[]),
            'closed_box_issues':(a.get('fourth_closed_box_gate') or {}).get('issues',[]),
            'fifth_photo_issues':(a.get('fifth_photo_gate') or {}).get('issues',[]),
            'availability_source_issues':(a.get('required_deliverable_availability') or {}).get('issues',[]),
            'regenerate_before_delivery':bool(a.get('palette_qa_required') and not (a.get('palette_qa_gate') or {}).get('ok') and not __import__('media_qa').availability_ready(a,context))} for a in delivery_files
            if any((a.get(k) or {}).get('issues') for k in ('bottle_scale_qa_gate','fourth_closed_box_gate','fifth_photo_gate','required_deliverable_availability'))
                or (a.get('palette_qa_required') and not (a.get('palette_qa_gate') or {}).get('ok'))
                or (a.get('visual_qa_advisory') and ((a.get('qa') or {}).get('status')!='passed'
                or (a.get('qa') or {}).get('known_defects') or not (a.get('image_qa_gate') or {}).get('ok')))]
        result['delivery_batch_ready']=result['delivery_ready'] or bool(partial)
        result['delivery_partial']=bool(partial)
        result['delivery_pending_roles']=partial['pending_roles'] if partial else []
        result['delivery_deferred']=partial['deferred'] if partial else {}
        result['delivery_excluded']=partial['excluded'] if partial else []
        if partial and partial.get('full_set'):result['full_set']=partial['full_set']
        if partial and partial.get('photo_family_partial'):
            result['delivery_partial_scope']=partial['scope']
            result['delivery_partial_revision']=partial['policy_revision']
            result['delivery_coverage']=partial['coverage']
            result['missing_scent_card_variants']=partial['missing_cards']
        result['delivery']=drive_delivery.summary(c,result)
        if partial:result['delivery'].update(partial=True,pending_roles=result['delivery_pending_roles'],scope=result.get('delivery_partial_scope','partial_base_set'))
        result['delivery']['desktop']=desktop_delivery.delivery_summary(c,result)
        from celebrity_library import summary as celebrity_archive_summary
        result['delivery']['celebrity_archive']=celebrity_archive_summary(c,result,cfg)
        desktop=result['delivery']['desktop']
        if desktop.get('cloud_verified'):
            files={f['id']:f for f in result['delivery'].get('files',[])}
            files.update({f['id']:f for f in desktop['files']})
            result['delivery']['files']=list(files.values())
            result['delivery']['uploaded']=len(files)
            if result['delivery']['uploaded']>=result['delivery']['total']:
                # For a partial batch this means only the active subset is uploaded.
                result['delivery']['status']='partial_uploaded' if partial and partial.get('photo_family_partial') else 'uploaded'
        result['chat_delivery_authorized']=drive_delivery.chat_authorized(c,result)
        result['policy_accepted']=automation_policy.current(c,cfg,result)
        return result
    def image_gates(self,j,assets,finals,context,cfg,gate_members=None):
        """Exact-master observed QA for product photos once the root enforces it (image_qa.py)."""
        if j.get('product_type') == 'unresolved':
            for a in assets:
                a['image_qa_required']=True
                a['image_qa_gate']={'ok':False,'issues':['Product category unresolved; identity QA pending']}
                a['image_provenance_gate']={'ok':False,'issues':['Product category unresolved; identity QA pending']}
                a['release_qa_ok']=False
            return
        from product_types import list_cards_required
        if not list_cards_required(j):
            # Historical cards remain in the displayed evidence, but neither
            # their broken files nor old QA create current ordinary-photo work.
            assets=[a for a in assets if a.get('role')!='notes']
        import celebrity_advisory
        if celebrity_advisory.enabled(cfg):
            for a in assets:
                if a.get('role')!='celebrity':continue
                a['celebrity_advisory_gate']=(celebrity_advisory.evaluate(self,j,a,context,cfg)
                    if gate_members is None or id(a) in gate_members else
                    {'ok':False,'issues':['Unselected celebrity not evaluated']})
        import image_qa
        import set_palette_qa
        import bottle_scale_qa
        import fourth_closed_box_qa
        import fifth_photo_qa
        from media_qa import release_ready
        if j.get('product_type') == 'jewelry':
            evidence=self.evidence(j['id'])
            j={**j,'jewelry_identity':evidence.get('jewelry_identity')}
            for a in assets:
                if a.get('role') == 'video':
                    a['release_qa_ok']=False
                    a['jewelry_video_pending']=True
        if j.get('product_type') == 'handbag':
            evidence=self.evidence(j['id'])
            j={**j,**{key:evidence.get(key) for key in ('handbag_identity','product_details_assessment','video_generation_plan','video_source_master')}}
            import handbag_video
            for a in assets:
                if a.get('role') != 'video':continue
                a['handbag_video_required']=True
                if gate_members is not None and id(a) not in gate_members:
                    a['handbag_video_gate']={'ok':False,'issues':['Unselected video not evaluated in delivery view']}
                else:
                    a['handbag_video_gate']=handbag_video.gate(self.root,j,a,context)
                a['release_qa_ok']=release_ready(a,context,cfg.get('video_qa_policy'))
        policy=cfg.get('image_qa_policy') or {}
        palette_policy=cfg.get('palette_qa_policy') or {}
        scale_policy=cfg.get('bottle_scale_policy') or {}
        closed_policy=cfg.get('fourth_closed_box_policy') or {}
        closed_proof=self.evidence(j['id']).get('closed_box_review')
        # Collections use collection-specific roles and source review; this gate
        # compares the three photographs of an individual perfume only.
        palette_required=set_palette_qa.enforced(palette_policy) and not self.evidence(j['id']).get('collection_reuse')
        from media_qa import advisory_enabled
        advisory = advisory_enabled(cfg)
        image_required=image_qa.enforced(policy) or advisory
        if not image_required and not palette_required and not scale_policy.get('enforce') and not closed_policy.get('enforce') and not any(fifth_photo_qa.required(a) for a in assets):return
        legacy,legacy_error=image_qa.load_legacy(self.root,policy)
        ledger=read(self.root/cfg.get('image_set_direction_policy',{}).get('context_ledger','data/state/image-context-history.json'),{})
        set_masters={r:(finals.get(r) or [{}])[0].get('master_sha256') if len(finals.get(r) or [])==1 else None for r in photo_set.required_roles(j,self.evidence(j['id']),cfg,finals)}
        palette_review=self.evidence(j['id']).get('palette_review') if palette_required else None
        palette_sources=set_palette_qa.master_issues(self.root,finals,tuple(set_masters)) if palette_required else []
        for a in assets:
            if a.get('role') not in image_qa.PHOTO_ROLES:continue
            if fifth_photo_qa.required(a):
                a['fifth_photo_gate']=fifth_photo_qa.evaluate(j,a,context,set_masters.get('studio_fifth'),self.evidence(j['id']).get('fifth_photo_review')) if gate_members is None or id(a) in gate_members else {'ok':False,'issues':['Unselected fifth not evaluated']}
            if fourth_closed_box_qa.required(closed_policy,j,a):
                a['fourth_closed_box_required']=True
                a['fourth_closed_box_gate']=fourth_closed_box_qa.evaluate(self.root,j,a,context,closed_policy,set_masters.get('studio_alt'),closed_proof) if gate_members is None or id(a) in gate_members else {'ok':False,'issues':['Unselected fourth not evaluated']}
            if gate_members is not None and id(a) not in gate_members:
                # Worker-only historical assets cannot be delivered. Mark them
                # fail-closed before any derivative/request/card evidence IO.
                skipped={'ok':False,'status':'not_evaluated_worker_only','issues':['Unselected historical/draft asset not evaluated in delivery view']}
                if bottle_scale_qa.required(scale_policy,j,a):
                    a['bottle_scale_qa_required']=True
                    a['bottle_scale_qa_gate']=dict(skipped)
                if palette_required:
                    a['palette_qa_required']=True
                    a['palette_qa_gate']=dict(skipped)
                if image_required:
                    a['image_qa_required']=True
                    a['image_qa_gate']=dict(skipped)
                    if advisory:a['image_provenance_gate']=dict(skipped)
                a['release_qa_ok']=False
                continue
            if bottle_scale_qa.required(scale_policy,j,a):
                a['bottle_scale_qa_required']=True
                a['bottle_scale_qa_gate']=bottle_scale_qa.evaluate(self.root,j,a,context,scale_policy)
            if palette_required:
                a['palette_qa_required']=True
                a['palette_qa_gate']=set_palette_qa.evaluate(j,a,context,palette_policy,set_masters,palette_review,palette_sources,self.root)
            if not image_required:
                a['release_qa_ok']=release_ready(a,context,cfg.get('video_qa_policy'))
                continue
            a['image_qa_required']=True
            a['image_qa_gate']=image_qa.evaluate(self.root,j,a,context,policy,set_masters,ledger,legacy,legacy_error) if a.get('file') else {'ok':False,'issues':['file missing']}
            if advisory:
                a['visual_qa_advisory'] = cfg['desktop_delivery']['advisory_visual_qa'].copy()
                a['image_provenance_gate'] = image_qa.provenance_ready(self.root,j,a,context,policy,legacy,legacy_error) if a.get('file') else {'ok':False,'issues':['file missing']}
            from media_qa import availability_gate
            a['required_deliverable_availability']=availability_gate(self.root,j,a,context,cfg,set_masters.get('detail' if image_qa.source_photo_role(a)=='studio' else image_qa.source_photo_role(a)),closed_proof)
            a['release_qa_ok']=release_ready(a,context,cfg.get('video_qa_policy'))
    def partial_release(self,c,j,cfg,d,context,sig,required,finals,assets,story_role,route,pending,ready,
                        blockers,blocker_roles,holds,hold_roles,full_files,format_issues,celebrity_pending,celebrity_info,gate_members=None,hold_records=None):
        """Opt-in release of a complete checked base set while video and/or celebrity is pending.

        Returns None unless every non-deferred role passes all of its own checks.
        Full-set readiness and every blocker stay visible to the caller. Only an
        active celebrity deferral changes the signature, so normal and video-only
        signatures (and grants bound to them) are unchanged.
        """
        if 'product_type' in j and j['product_type'] not in ('perfume', 'handbag', 'jewelry'):
            return None
        import photo_family_partial
        if (photo_family_partial.policy_for(j,cfg,context) and ready and route
                and not pending and not blockers and not holds and not format_issues):
            return None  # Preserve an already-ready complete normal delivery.
        from media_qa import release_ready
        policy=cfg.get('desktop_delivery',{});qa_policy=cfg.get('video_qa_policy')
        def clean(a):
            return (bool(a.get('file')) and not a.get('comments') and (a.get('review') or {}).get('choice')!='reject'
                    and release_ready(a,context,qa_policy))
        from closed_box_partial import partial as closed_box_partial
        box_partial=closed_box_partial(j,cfg,context,sig,required,finals,route,pending,blockers,holds,hold_records,full_files,format_issues,clean)
        if box_partial:return box_partial
        try:
            family_partial=photo_family_partial.partial(self,j,cfg,context,sig,required,finals,assets,route,pending,
                blockers,blocker_roles,holds,hold_roles,hold_records,clean,gate_members)
        except photo_family_partial.CoverageChanged:
            raise WorkerCoverageChanged()
        if photo_family_partial.policy_for(j,cfg,context):return family_partial
        deferred={}
        legacy_missing_descriptor=None
        from media_qa import advisory_enabled
        if (advisory_enabled(cfg) and not finals.get('notes') and 'notes' in required
                and not any(a.get('role')=='notes' and a.get('stage') in {'draft','final'} for a in assets)):
            try:
                from scent_card_variants import missing_card_coverage
                manifest=missing_card_coverage([a for group in finals.values() for a in group],self.root)
                deferred['notes']=[v['asset_id']+': '+v['error'] for v in manifest['missing_variants']]
            except (OSError,ValueError,KeyError,TypeError):
                # Historical three-photo jobs have no genuine four-photo render
                # failure receipt. Authenticate their separate actual absence.
                try:
                    from legacy_missing_scent_cards import validate
                    missing=validate(self.root,j,[a for group in finals.values() for a in group],self.evidence(j['id']),cfg)
                    deferred['notes']=missing['reasons']
                    legacy_missing_descriptor=missing['descriptor']
                except (OSError,ValueError,KeyError,TypeError):
                    pass  # Missing evidence never waives a required role.
        # Never drop an existing unready video: only an absent one may be deferred.
        if policy.get('release_images_while_video_pending') and story_role=='video' and not finals.get('video'):
            deferred['video']=['No current story video file yet.']
        # Complete category ordinary photographs can release while a dedicated
        # still story is absent; keep the missing story explicit, never drop a
        # current unready story/video candidate or change its actual format.
        if (policy.get('release_images_while_video_pending') and story_role=='story'
                and j.get('product_type') in ('handbag','jewelry')
                and not any(a.get('role') in ('story','video') and a.get('stage') in {'draft','final'} for a in assets)):
            deferred['story']=['No current dedicated still-story file yet; approved ordinary story crops remain in the photo family.']
        celebrity_files,celebrity_issues=[],[]
        if policy.get('release_images_while_celebrity_pending') and 'celebrity' in required:
            # Current feedback on a celebrity candidate holds the set even after its event is
            # handled. chosen() drops commented/rejected drafts, so look at the candidates
            # themselves. A chosen newer revision supersedes feedback on older/archived ones.
            relevant=finals.get('celebrity') or [a for a in assets if a.get('role')=='celebrity'
                and a.get('stage') in {'draft','final'} and (a.get('stage')=='final' or a.get('production_candidate')
                    or (a.get('review') or {}).get('choice') in {'pick','reject'})]
            if any(a.get('comments') or (a.get('review') or {}).get('choice')=='reject' for a in relevant):
                return None
            celebrity_files,celebrity_issues=drive_delivery.expand_formats(finals.get('celebrity',[]),assets,self.root,job=j)
            if gate_members is not None and any(id(a) not in gate_members for a in celebrity_files):raise WorkerCoverageChanged()
            own=[t for t,r in zip(blockers,blocker_roles) if r=='celebrity']+[t for t,r in zip(holds,hold_roles) if r=='celebrity']
            unready=(len(finals.get('celebrity',[]))!=1 or own or celebrity_issues
                     or any(not a.get('portrait_quality_ok',True) or not clean(a) for a in celebrity_files))
            if unready:
                # The same decorated context the worker sees, including celebrity.quality_check.
                full={'id':j['id'],'review_signature':sig,'review_context':context,'decision':d,'pending_events':pending,
                      'celebrity':celebrity_info,'video_qa_policy':qa_policy,
                      'delivery_ready':bool(ready and route and not holds),'delivery_partial':False,'delivery_files':full_files,'delivery_assets':full_files}
                # An explicit exact fallback grant for the whole set takes precedence over deferral.
                if not drive_delivery.fallback_grant(full,cfg):
                    deferred['celebrity']=list(dict.fromkeys([celebrity_pending] if not finals.get('celebrity') else own+celebrity_issues)) or ['Celebrity card has not passed exact-file QA.']
        if not deferred:return None
        base_roles=[r for r in required if r not in deferred]
        subset=[a for r in base_roles for a in finals.get(r,[])]
        if 'celebrity' in deferred or 'notes' in deferred:files,issues=drive_delivery.expand_formats(subset,assets,self.root,job=j,video_qa_policy=qa_policy)
        else:files,issues=full_files,format_issues
        if gate_members is not None and any(id(a) not in gate_members for a in files):raise WorkerCoverageChanged()
        if not (route and not pending and not issues and files
                and all(r in deferred for r in blocker_roles if r!='formats')
                and all(r in deferred for r in hold_roles)
                and all(len(finals.get(r,[]))==1 for r in base_roles)
                and all(a['role'] not in deferred and clean(a) for a in files)):
            return None
        pending_roles=[r for r in ('video','story','celebrity','notes') if r in deferred]
        result={'assets':subset,'files':files,'signature':sig,'pending_roles':pending_roles,'deferred':deferred,'excluded':[]}
        if 'celebrity' in deferred:
            def reasons(a):
                q=a.get('qa',{});out=[]
                if not a.get('file'):out.append('file_missing')
                if q.get('status')!='passed' or not release_ready(a,context,qa_policy):out.append('qa_'+str(q.get('status') or 'missing'))
                if q.get('known_defects'):out.append('known_defects')
                if a.get('comments'):out.append('feedback_comments')
                if (a.get('review') or {}).get('choice')=='reject':out.append('feedback_rejected')
                if not a.get('portrait_quality_ok',True):out.append('portrait_not_bound')
                return out or ['celebrity_set_pending']
            result['excluded']=[{'asset_id':a['asset_id'],'role':a['role'],'export_profile':a.get('export_profile'),
                'sha256':(a.get('file') or {}).get('sha256'),'reasons':reasons(a)} for a in celebrity_files]
            # Bind the exact active subset and every excluded candidate; a later
            # revision of either changes the signature and invalidates acceptance.
            # Whole-set identity, for an explicit exact fallback grant (which then disables deferral).
            whole={'delivery_files':full_files,'delivery_assets':full_files}
            result['full_set']={'review_signature':sig,'files_digest':drive_delivery.scope_digest(whole),'qa_digest':drive_delivery.fallback_qa_digest(whole)}
            result['signature']=digest({'set':sig,'celebrity_deferral':{'pending_roles':pending_roles,
                'active':[{'id':a['asset_id'],'sha256':a['file']['sha256']} for a in files],
                'excluded':[{k:x[k] for k in ('asset_id','sha256','reasons')} for x in result['excluded']]}})
        if 'notes' in deferred:
            descriptors=[a['missing_scent_cards_manifest'] for a in subset if a.get('missing_scent_cards_manifest')]
            if legacy_missing_descriptor:descriptors.append(legacy_missing_descriptor)
            result['signature']=digest({'set':result['signature'],'missing_cards_deferral':descriptors,
                'active':[{'id':a['asset_id'],'sha256':a['file']['sha256']} for a in files]})
        return result
    def state(self):
        queue,cfg=self.inputs();routes=read(self.root/'data/state/folder-routes.json',{}).get('routes',{})
        with self.connect() as c:
            jobs=[self.decorate(c,j,cfg,routes) for j in queue['jobs']]
            recent=[dict(r) for r in c.execute('SELECT id,job,action,created,handled FROM events ORDER BY id DESC LIMIT 12')]
            recommendations=[] if getattr(self,'delivery_view',False) else self.recommendations(c)
            automatic=automation_policy.settings(c,cfg)
        spend_db=self.root/'data/state/video-spend.sqlite3'
        spend=None
        if spend_db.exists():
            with sqlite3.connect(f'file:{spend_db}?mode=ro',uri=True) as b:
                from seedance import budget_month as month_of
                rows=[r for r in b.execute('SELECT created,actual_usd,reserved_usd FROM requests').fetchall()
                      if month_of(datetime.fromisoformat(r[0]))==budget_month()]
                spend={'usage_usd':sum(r[1] or 0 for r in rows),'reserved_usd':sum(r[2] or 0 for r in rows if r[1] is None),'basis':'prepaid usage equivalent, not new purchases'}
        return {'spend':spend,'automation':automatic,'jobs':jobs,'groups':queue.get('groups',[]),'recent':recent,'recommendations':recommendations,'config':{k:cfg.get(k) for k in ['monthly_generation_cap_usd','paid_generation_enabled','post_set','pilot_slot']},
                'delivery_worker':read(self.root/'data/state/desktop-delivery-status.json',{}),
                'gates':{'automatic_upload_enabled':cfg.get('automatic_upload_enabled') is True,
                         'desktop_delivery_enabled':bool(cfg.get('desktop_delivery',{}).get('enabled')),
                         'paid_generation_enabled':cfg.get('paid_generation_enabled') is True,
                         'pilot_video_authorization_enabled':bool(cfg.get('pilot_video_authorization',{}).get('enabled')),
                         'video_automation_enabled':(cfg.get('video_automation') or {}).get('enabled') is True},
                'timing_exceptions':delivery_schedule.active_grants(cfg),
                'source_reconciliations':read(self.root/'data/state/delivery-source-reconciliations.json',[]),
                'logo':self.asset('assets/brand/belle-house-logo-master.jpg'),'schedule':'Daily at 09:00 · Vietnam','saved_at':now()}
    def recommendations(self, c):
        result=[]
        analyses=read(self.root/'data/state/reference-analyses.json',{})
        for ref in read(self.root/'data/state/recommendations.json',[]):
            if ref.get('medium') not in {'images','videos'}: continue
            fingerprint=digest(ref)
            row=c.execute('SELECT * FROM reference_feedback WHERE id=?',(ref['id'],)).fetchone()
            saved=json.loads(row['body']) if row else {}
            current=saved if saved.get('fingerprint')==fingerprint else {}
            analysis=analyses.get(ref['id'],{})
            if analysis.get('reference_fingerprint')!=fingerprint: analysis={}
            result.append({**ref,'fingerprint':fingerprint,'version':row['version'] if row else 0,
                           'choice':current.get('choice'),'comments':current.get('comments',[]),
                           'temporal_assessment':analysis if ref.get('medium')=='videos' else {}})
        return result
    def act(self, job_id, action, data, expected_version, expected_signature):
        queue,cfg=self.inputs();job=next((j for j in queue['jobs'] if j['id']==job_id),None)
        if not job: raise ValueError('Unknown posting slot')
        if action not in {'review_reference','comment_reference','review_draft','comment_draft','approve_delivery','revoke_approval'}: raise ValueError('Unknown action')
        routes=read(self.root/'data/state/folder-routes.json',{}).get('routes',{})
        with self.connect() as c:
            c.execute('BEGIN IMMEDIATE')
            d=self.decision(c,job_id)
            if d['version']!=expected_version: raise Conflict('This review changed. Refresh before saving.')
            current=self.decorate(c,job,cfg,routes)
            if expected_signature != current['review_signature']: raise Conflict('Source, evidence or files changed. Refresh and review the latest version.')
            def text(key, limit=4000):
                v=data.get(key,'')
                if not isinstance(v,str) or len(v)>limit: raise ValueError('Invalid '+key)
                return v.strip()
            if action in {'review_reference','comment_reference'}:
                matches=[r for r in self.recommendations(c) if r['id']==text('reference_id',200)]
                if len(matches)!=1: raise ValueError('Choose an available recommendation')
                ref=matches[0]
                if ref['version']!=data.get('reference_version') or ref['fingerprint']!=data.get('fingerprint'):
                    raise Conflict('This recommendation changed. Refresh before saving.')
                record={'reference_id':ref['id'],'fingerprint':ref['fingerprint'],'medium':ref['medium'],
                        'source_url':ref['source_url'],'media_url':ref['media_url'],'title':ref['title'],'at':now()}
                saved={**record,'choice':ref['choice'],'comments':ref['comments']}
                if action=='review_reference':
                    choice=text('choice',20)
                    if choice not in {'like','dislike','clear'}: raise ValueError('Invalid reference choice')
                    saved['choice']=record['choice']=choice
                else:
                    message=text('text')
                    if not message: raise ValueError('Enter a comment')
                    record['text']=message
                    saved['comments']=[*saved['comments'],record]
                c.execute('INSERT OR REPLACE INTO reference_feedback VALUES(?,?,?)',
                          (ref['id'],ref['version']+1,json.dumps(saved,ensure_ascii=False)))
                data=record
                # Inspiration feedback never selects a deliverable or changes its approval.
            elif action in {'review_draft','comment_draft'}:
                asset_id=text('asset_id',1024)
                matches=[a for a in current['assets'] if a['asset_id']==asset_id and a.get('stage')=='draft' and a['file']]
                if len(matches)!=1: raise ValueError('Choose an available draft')
                asset=matches[0]
                if asset.get('role') not in {'hero','notes','detail','extra','studio_alt','studio_fifth','video','story','celebrity'}: raise ValueError('Invalid draft role')
                binding=self.draft_binding(asset,self.draft_context(job,current['evidence']))
                record={**binding,'at':now()}
                if action=='review_draft':
                    choice=text('choice',20)
                    if choice not in {'pick','reject','clear'}: raise ValueError('Invalid draft choice')
                    if choice=='pick' and asset.get('role')=='celebrity' and not asset.get('portrait_quality_ok',True):
                        raise ValueError('This portrait has not passed the source quality check. A sharper original is required before it can be used.')
                    reviews=d.setdefault('draft_reviews',{})
                    if choice=='pick':
                        for previous in reviews.values():
                            if previous.get('role')==asset['role'] and previous.get('choice')=='pick':
                                previous.update(choice='clear',at=now())
                    record['choice']=choice;reviews[asset_id]=record
                else:
                    message=text('text')
                    if not message: raise ValueError('Enter a comment')
                    record['text']=message;d.setdefault('draft_comments',[]).append(record)
                data=record
                d.pop('approved_signature',None)
            elif action=='approve_delivery':
                if not current['can_approve']: raise ValueError(' '.join(current['delivery_blockers']) or 'The selected files and destination must be ready first')
                d['approved_signature']=current['review_signature'];d['approved_at']=now()
                data={'signature':current['review_signature'],'route':current['route'],'files':[{'asset_id':a['asset_id'],'role':a['role'],'path':a['path'],'sha256':a['file']['sha256']} for a in current['delivery_files']]}
                drive_delivery.authorize_scope(c,current,'website_approval','User approved the displayed complete format set')
                data['delivery_queue_id']=drive_delivery.enqueue(c,current)
            elif action=='revoke_approval':
                d.pop('approved_signature',None)
            d['version']+=1;d['updated_at']=now()
            c.execute('INSERT OR REPLACE INTO decisions VALUES(?,?,?)',(job_id,d['version'],json.dumps(d,ensure_ascii=False)))
            c.execute('INSERT INTO events(job,action,payload,created) VALUES(?,?,?,?)',(job_id,action,json.dumps(data,ensure_ascii=False),now()))
        return {'ok':True,'version':d['version']}
    def events(self, pending=False):
        with self.connect() as c:
            rows=c.execute('SELECT * FROM events'+(' WHERE handled IS NULL' if pending else '')+' ORDER BY id').fetchall()
            return [{**dict(r),'payload':json.loads(r['payload'])} for r in rows]
    def worker_update(self, job, status, note):
        if status not in {'planned','researching','awaiting_review','provider_setup_needed','completed','blocked'}: raise ValueError('Invalid work status')
        if not any(j['id']==job for j in self.inputs()[0]['jobs']): raise ValueError('Unknown job')
        with self.connect() as c: c.execute('INSERT OR REPLACE INTO worker VALUES(?,?)',(job,json.dumps({'status':status,'note':note,'updated_at':now()})))

def serve(store, port):
    token=secrets.token_urlsafe(32)
    import threading,time
    media_lock=threading.Lock();media={'at':0.0,'paths':frozenset()}
    def known_media(force=False):
        with media_lock:
            if force or time.monotonic()-media['at']>30:
                st=store.state();known={a['path'] for j in st['jobs'] for a in j['assets'] if a.get('path')}
                known.update(x['path'] for j in st['jobs'] for x in [j['reference'],j['screenshot']] if x)
                known.update(v['path'] for j in st['jobs']
                             for v in j['evidence'].get('bottle_references',{}).get('views',[]) if v.get('path'))
                known.update(n['preview_path'] for j in st['jobs']
                             if j.get('assessment',{}).get('status')=='available'
                             for n in j['assessment'].get('notes',[]) if n.get('preview_path'))
                known.update(r[k] for r in st['recommendations']
                             for k in ['media_path','poster_path'] if r.get(k))
                if st['logo']: known.add(st['logo']['path'])
                media.update(at=time.monotonic(),paths=frozenset(known))
            return media['paths']
    origins={f'http://127.0.0.1:{port}',f'http://localhost:{port}'}
    class Handler(BaseHTTPRequestHandler):
        def log_message(self,*args): pass
        def reply(self,status,raw,kind='application/json'):
            self.send_response(status);self.send_header('Content-Type',kind);self.send_header('Content-Length',str(len(raw)))
            self.send_header('Cache-Control','no-store');self.send_header('X-Content-Type-Options','nosniff')
            self.send_header('Content-Security-Policy',"default-src 'self'; img-src 'self' data: https://company.paris https://claudialegge.com https://images.squarespace-cdn.com; media-src 'self' https://claudialegge.com; style-src 'self'; script-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'self'")
            self.end_headers();self.wfile.write(raw)
        def json(self,status,value): self.reply(status,json.dumps(value,ensure_ascii=False).encode())
        def valid_host(self): return self.headers.get('Host') in {f'127.0.0.1:{port}',f'localhost:{port}'}
        def do_GET(self):
            if not self.valid_host(): return self.json(403,{'error':'Local host required'})
            path=urlparse(self.path).path
            if path=='/api/state': return self.json(200,{**store.state(),'token':token})
            if path=='/api/category-lab':
                f=store.root/'outputs/category-tests/report.json'
                if not f.exists(): return self.json(404,{'error':'Demo not rendered'})
                import scent_categories
                cfg,catalog,ledger=scent_categories.load(store.root)
                report=json.loads(f.read_text())
                report['bottle_count']=len(catalog['products'])
                matches=store.root/'data/state/element-matches.json'
                if matches.exists():
                    report['matched_candidate_count']=len(json.loads(matches.read_text()).get('products',[]))
                report['collections']=[{'id':p['id'],'label':cfg['categories'][p['category']]['label'],
                    'title_vi':cfg['categories'][p['category']]['title_vi'],'question':p.get('question',cfg.get('headline')),
                    'status':p['status'],'exports':p['exports'],'kind':'production',
                    'explicit_batch':bool(p.get('explicit_batch')), 'mood_images':p.get('mood_images',[])}
                    for p in ledger['plans'] if p.get('exports') and p['status']!='cancelled']
                return self.json(200,report)
            if path=='/category-preview':
                rel=parse_qs(urlparse(self.path).query).get('file',[''])[0]
                f=(store.root/rel).resolve()
                roots=[(store.root/'outputs'/d).resolve() for d in ('category-tests','category-roundups')]
                if not any(f.is_relative_to(r) for r in roots) or not f.is_file() or f.suffix!='.png':
                    return self.json(404,{'error':'Test image not found'})
                return self.reply(200,f.read_bytes(),'image/png')
            files={'/category-lab':'category-lab.html','/category-lab.js':'category-lab.js','/category-lab.css':'category-lab.css','/':'index.html','/bois-dargent-source-review.html':'index.html','/app.js':'app.js','/style.css':'style.css','/video-crop-guide.svg':'video-crop-guide.svg'}
            if path in files:
                f=store.root/'web'/files[path];return self.reply(200,f.read_bytes(),mimetypes.guess_type(str(f))[0]+'; charset=utf-8')
            if path=='/media':
                rel=parse_qs(urlparse(self.path).query).get('path',[''])[0]
                known=known_media()
                if rel not in known:known=known_media(force=True)  # newly registered draft
                a=store.asset(rel)  # still enforces assets/ or outputs/ containment and file type
                if rel not in known or not a: return self.json(404,{'error':'Asset not found'})
                f=(store.root/rel).resolve()
                try:
                    if f.is_file():data=f.read_bytes()
                    else:
                        import output_archive
                        data=output_archive.media(store,rel)
                except (ValueError,OSError):return self.json(409,{'error':'Archived preview unavailable; restore this job for rework'})
                return self.reply(200,data,mimetypes.guess_type(str(f))[0] or 'application/octet-stream')
            self.json(404,{'error':'Not found'})
        def do_POST(self):
            if not self.valid_host() or self.headers.get('Origin') not in origins or self.headers.get('X-Belle-Token')!=token:
                return self.json(403,{'error':'Open the local dashboard to save decisions'})
            if self.path not in {'/api/action','/api/automation'}: return self.json(404,{'error':'Not found'})
            try:
                n=int(self.headers.get('Content-Length','0'))
                if not 0<n<=65536: raise ValueError('Invalid request size')
                body=json.loads(self.rfile.read(n))
                if self.path=='/api/automation':
                    with store.connect() as c: result=automation_policy.set_enabled(c,store.inputs()[1],body['enabled'],body['version'])
                else: result=store.act(body['job'],body['action'],body.get('data',{}),body['version'],body['signature'])
                self.json(200,result)
            except Conflict as e:self.json(409,{'error':str(e)})
            except (ValueError,KeyError,TypeError) as e:self.json(400,{'error':str(e)})
    print(f'Belle House studio: http://127.0.0.1:{port}',flush=True)
    ThreadingHTTPServer(('127.0.0.1',port),Handler).serve_forever()

def main():
    p=argparse.ArgumentParser(description=__doc__);sub=p.add_subparsers(dest='command',required=True)
    s=sub.add_parser('serve');s.add_argument('--port',type=int,default=8767)
    sub.add_parser('automation-tick');sub.add_parser('state');e=sub.add_parser('events');e.add_argument('--pending',action='store_true')
    a=sub.add_parser('ack');a.add_argument('ids',nargs='+',type=int)
    w=sub.add_parser('work');w.add_argument('job');w.add_argument('status');w.add_argument('note')
    args=p.parse_args();store=Store()
    if args.command=='serve':serve(store,args.port)
    elif args.command=='automation-tick':
        with store.connect() as c:
            c.execute('BEGIN IMMEDIATE')
            queue,cfg=store.inputs();routes=read(store.root/'data/state/folder-routes.json',{}).get('routes',{})
            result={}
            for job in queue['jobs']:
                j=store.decorate(c,job,cfg,routes)
                result[j['id']]=automation_policy.evaluate(c,cfg,j)
                if result[j['id']]['accepted']:
                    drive_delivery.authorize_scope(c,j,'policy_accepted_advisory_visual_qa' if result[j['id']]['status']=='policy_accepted_advisory_visual_qa' else 'policy_acceptance',cfg['desktop_delivery']['advisory_visual_qa']['authorization_basis'] if result[j['id']]['status']=='policy_accepted_advisory_visual_qa' else cfg['automation_policy'].get('authorization_basis','Explicitly enabled acceptance policy'))
                    result[j['id']]['delivery_id']=drive_delivery.enqueue(c,j)
        print(json.dumps(result,indent=2))
    elif args.command=='state':print(json.dumps(store.state(),ensure_ascii=False,indent=2))
    elif args.command=='events':print(json.dumps(store.events(args.pending),ensure_ascii=False,indent=2))
    elif args.command=='ack':
        with store.connect() as c:
            for eid in args.ids:c.execute('UPDATE events SET handled=? WHERE id=? AND handled IS NULL',(now(),eid))
    elif args.command=='work':store.worker_update(args.job,args.status,args.note)
if __name__=='__main__':main()

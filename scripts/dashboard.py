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
        return read(self.root/'data/queue.json', {'jobs': []}), read(self.root/'config/workflow.json', {})
    def evidence(self, job):
        return read(self.root/f'data/state/reviews/{job}.json', {})
    def decision(self, c, job):
        r = c.execute('SELECT * FROM decisions WHERE job=?', (job,)).fetchone()
        return ({**json.loads(r['body']), 'version': r['version']} if r else {'version':0,'draft_reviews':{},'draft_comments':[],'extra':True,'video':True})
    def probe(self, p):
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
    @staticmethod
    def valid_format(role, info, video_format='short'):
        if not info or not info.get('height'): return False
        ratio=info['width']/info['height']
        target={'hero':3/4,'notes':1,'detail':1,'extra':1,'story':9/16,'celebrity':3/4,'video':9/16}.get(role)
        if role in collection_reuse.ROLES: target=1
        if target is None or abs(ratio-target)>.005:return False
        if role!='video': return not info.get('duration')
        duration=info.get('duration',0)
        if video_format=='short': return 4<=duration<=8
        if video_format=='feature': return 10<=duration<=30
        return False
    def asset(self, rel):
        if not rel: return None
        p=(self.root/rel).resolve()
        allowed=any(p.is_relative_to((self.root/d).resolve()) for d in ['assets','outputs'])
        if not allowed or not p.is_file(): return None
        if p.suffix.lower() not in {'.jpg','.jpeg','.png','.webp','.mp4','.mov'}: return None
        # Hash is cached by file identity; the cheap probe always runs fresh.
        return {'path':rel,'url':'/media?path='+quote(rel),'sha256':self.files.sha256(p),'bytes':p.stat().st_size,**self.probe(p)}
    def signature(self, job, evidence, d, route):
        assets=[]
        for a in evidence.get('assets',[]):
            info=self.asset(a.get('path'))
            assets.append({**a, 'current_sha256':info['sha256'] if info else None})
        return digest({'brief':job['brief_revision'],'evidence':evidence,'assets':assets,'route':route,
                       'creative':{k:d.get(k) for k in ['product','direction','notes','extra','video']}})
    def draft_context(self, job, evidence):
        # Candidate additions do not invalidate an unchanged pick; source/product changes do.
        return digest({'brief':job['brief_revision'], 'product':{k:evidence.get(k) for k in
                      ['product_name','concentration','size','official_url','reference_path']},
                      'reference':self.asset(evidence.get('reference_path')),
                      'scent_assessment':evidence.get('scent_assessment')})
    def assessment(self, evidence):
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
    def decorate(self, c, j, cfg, routes):
        from media_qa import release_ready
        d=self.decision(c,j['id']); ev=self.evidence(j['id']); route=resolve_route(routes,j,cfg)
        sig=self.signature(j,ev,d,route)
        assets=[{**a,'file':self.asset(a.get('path'))} for a in ev.get('assets',[])]
        context=self.draft_context(j,ev)
        for a in assets:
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
        portrait=celebrity_info.get('portrait_source',{})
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
        required=['hero','detail','notes',story_role]+(['extra'] if cfg.get('scent_card_policy',{}).get('standalone_photo_exports') or (d.get('extra') and chosen('extra')) else [])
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
        sig=digest({'set':sig,'required_roles':required,'delivery_selection':[{'id':a['asset_id'],'sha256':a['file']['sha256'] if a['file'] else None} for a in delivery_assets]})
        selected_count=sum(any(a.get('role')==role and a.get('stage') in {'draft','final'} and (a.get('review') or {}).get('choice')=='pick' for a in assets) for role in required)
        selection_progress={'selected':selected_count,'total':len(required),'percent':round(100*selected_count/len(required))}
        celebrity_pending=('Create and pick the additional celebrity image.' if celebrity_advisory else
                           'Verify the celebrity’s connection to this exact perfume.' if not celebrity_info['claim_verified'] else
                           'Find a portrait cleared for reuse, then create and review the celebrity image.' if not celebrity_info['production_eligible'] else
                           'Create and pick the additional celebrity image.')
        if not quality_ok:celebrity_pending='Find and inspect a sharper original portrait; current portrait quality is insufficient or unchecked.'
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
                  and self.valid_format(role,items[0]['file'],video_format)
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
        blockers=[]; delivery_holds=[]
        if collection_error:
            blockers.append('Collection reuse: '+collection_error);ready=False
        if boost_pending:blockers.append('Boosted perfume: video allocation is unresolved; select video or record a current explained deferral.')
        if 'celebrity' in required and not quality_ok:blockers.append('Celebrity image: portrait quality check failed or is pending; a high-quality original is required.')
        if any(not a.get('portrait_quality_ok') for a in finals.get('celebrity',[])):blockers.append('Celebrity image: export is not bound to a passed original portrait and native-resolution crop.')
        labels={'hero':'Context hero','detail':'Scent studio','notes':'Scent notes','video':'Story video','story':'Still story','extra':'Third scent photograph','celebrity':'Celebrity image'}
        for role,items in finals.items():
            label=labels.get(role,collection_reuse.ROLES.get(role,role))
            if len(items)!=1:
                blockers.append(f'{label}: {celebrity_pending}' if role=='celebrity' else f'{label}: choose one current file.'); continue
            a=items[0]
            if not a['file']: blockers.append(f'{label}: file is missing.')
            elif not self.valid_format(role,a['file'],video_format): blockers.append(f'{label}: format or duration needs correction.')
            source_audit=drive_delivery.source_cleared(self,a)
            if a.get('reuse_cleared') is not True and not source_audit and not (role=='celebrity' and celebrity_advisory): delivery_holds.append(f'{label}: source-use check is pending; your approval will not bypass it.')
            if role=='celebrity':
                if not celebrity_advisory and not celebrity_info['production_eligible']: blockers.append('Celebrity image: current usage evidence and portrait permission are required.')
                if a.get('celebrity_revision')!=celebrity_info.get('revision'): blockers.append('Celebrity image: selected file belongs to an older creative revision.')
            if role=='video':
                if a.get('video_format','short')!=video_format: blockers.append('Story video: selected format differs from the plan.')
                if cfg.get('video_audio_policy',{}).get('required') and not (a.get('file') or {}).get('audio'): blockers.append('Story video: sound is missing.')
                if a.get('qa',{}).get('status')=='pending' and a['qa'].get('reason'):
                    delivery_holds.append('Video QA: '+a['qa']['reason'])
        if not plan_current or not format_agrees: blockers.append('The story plan needs updating for this posting date.')
        if daily_conflict: blockers.append('More than one perfume has video selected for this posting day.')
        if not route: blockers.append('The Drive destination needs verification.')
        delivery_files,format_issues=drive_delivery.expand_formats(delivery_assets,assets,self.root)
        if quality_required:
            for a in delivery_files:
                if a['role']=='celebrity' and not a.get('portrait_quality_ok'):
                    format_issues.append('Celebrity / '+a.get('export_profile','primary')+': original portrait quality or export binding needs correction.')
        blockers.extend(format_issues)
        ready=ready and not format_issues
        for a in delivery_files:
            if a in delivery_assets:continue
            if a.get('reuse_cleared') is not True and not drive_delivery.source_cleared(self,a) and not (a['role']=='celebrity' and celebrity_advisory):
                delivery_holds.append(f"{a['role']} / {a.get('export_profile')}: source-use check is pending.")
        w=c.execute('SELECT body FROM worker WHERE job=?',(j['id'],)).fetchone()
        pending=c.execute('SELECT COUNT(*) FROM events WHERE job=? AND handled IS NULL',(j['id'],)).fetchone()[0]
        result={**j,'decision':d,'evidence':ev,'assessment':self.assessment(ev),'assets':assets,'route':route,'required_roles':required,'review_signature':sig,
                'delivery_assets':delivery_assets,'delivery_files':delivery_files,'delivery_blockers':blockers,'delivery_holds':delivery_holds,
                'selection_progress':selection_progress,'celebrity_pending':celebrity_pending,'video_qa_policy':cfg.get('video_qa_policy',{}),
                'delivery_ready':bool(ready and route and not delivery_holds),
                'celebrity':celebrity_info,'story_format':story_format,'daily_video_conflict':daily_conflict,'review_context':context,'approval_current':d.get('approved_signature')==sig,'can_approve':bool(ready and route),'pending_events':pending,
                'worker':json.loads(w[0]) if w else {},'reference':self.asset(ev.get('reference_path')),
                'screenshot':self.asset(ev.get('screenshot_path'))}
        # A missing video must not withhold a complete, checked photo set.
        # Keep full-set readiness false and its blockers visible. The worker
        # accepts only this exact image scope; adding video changes the signature.
        staged_images=bool(cfg.get('desktop_delivery',{}).get('release_images_while_video_pending')
            and story_role=='video' and not finals.get('video') and route
            and not delivery_holds and not pending and not format_issues
            and all(len(items)==1 for role,items in finals.items() if role!='video')
            and blockers and all(b in {
                'Story video: choose one current file.',
                'Boosted perfume: video allocation is unresolved; select video or record a current explained deferral.'
            } for b in blockers)
            and delivery_files and all(a['role']!='video' and not a.get('comments')
                and (a.get('review') or {}).get('choice')!='reject'
                and release_ready(a,context,cfg.get('video_qa_policy')) for a in delivery_files))
        result['delivery_batch_ready']=result['delivery_ready'] or staged_images
        result['delivery_partial']=staged_images
        result['delivery_pending_roles']=['video'] if staged_images else []
        result['delivery']=drive_delivery.summary(c,result)
        result['delivery']['desktop']=desktop_delivery.delivery_summary(c,result)
        from celebrity_library import summary as celebrity_archive_summary
        result['delivery']['celebrity_archive']=celebrity_archive_summary(c,result)
        desktop=result['delivery']['desktop']
        if desktop.get('cloud_verified'):
            files={f['id']:f for f in result['delivery'].get('files',[])}
            files.update({f['id']:f for f in desktop['files']})
            result['delivery']['files']=list(files.values())
            result['delivery']['uploaded']=len(files)
            if result['delivery']['uploaded']>=result['delivery']['total']:
                result['delivery']['status']='uploaded'
        result['chat_delivery_authorized']=drive_delivery.chat_authorized(c,result)
        result['policy_accepted']=automation_policy.current(c,cfg,result)
        return result
    def state(self):
        queue,cfg=self.inputs();routes=read(self.root/'data/state/folder-routes.json',{}).get('routes',{})
        with self.connect() as c:
            jobs=[self.decorate(c,j,cfg,routes) for j in queue['jobs']]
            recent=[dict(r) for r in c.execute('SELECT id,job,action,created,handled FROM events ORDER BY id DESC LIMIT 12')]
            recommendations=self.recommendations(c)
            automatic=automation_policy.settings(c,cfg)
        spend_db=self.root/'data/state/video-spend.sqlite3'
        spend=None
        if spend_db.exists():
            with sqlite3.connect(f'file:{spend_db}?mode=ro',uri=True) as b:
                from seedance import budget_month as month_of
                rows=[r for r in b.execute('SELECT created,actual_usd,reserved_usd FROM requests').fetchall()
                      if month_of(datetime.fromisoformat(r[0]))==budget_month()]
                spend={'usage_usd':sum(r[1] or 0 for r in rows),'reserved_usd':sum(r[2] or 0 for r in rows if r[1] is None),'basis':'prepaid usage equivalent, not new purchases'}
        return {'spend':spend,'automation':automatic,'jobs':jobs,'recent':recent,'recommendations':recommendations,'config':{k:cfg.get(k) for k in ['monthly_generation_cap_usd','paid_generation_enabled','post_set','pilot_slot']},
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
                if asset.get('role') not in {'hero','notes','detail','extra','video','story','celebrity'}: raise ValueError('Invalid draft role')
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
                f=(store.root/rel).resolve();return self.reply(200,f.read_bytes(),mimetypes.guess_type(str(f))[0] or 'application/octet-stream')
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
                    drive_delivery.authorize_scope(c,j,'policy_acceptance',cfg['automation_policy'].get('authorization_basis','Explicitly enabled acceptance policy'))
                    result[j['id']]['delivery_id']=drive_delivery.enqueue(c,j)
        print(json.dumps(result,indent=2))
    elif args.command=='state':print(json.dumps(store.state(),ensure_ascii=False,indent=2))
    elif args.command=='events':print(json.dumps(store.events(args.pending),ensure_ascii=False,indent=2))
    elif args.command=='ack':
        with store.connect() as c:
            for eid in args.ids:c.execute('UPDATE events SET handled=? WHERE id=? AND handled IS NULL',(now(),eid))
    elif args.command=='work':store.worker_update(args.job,args.status,args.note)
if __name__=='__main__':main()

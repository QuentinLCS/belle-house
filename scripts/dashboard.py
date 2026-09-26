#!/usr/bin/env python3
"""Local Belle House review dashboard. No generation, Google writes or uploads."""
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

ROOT = Path(__file__).resolve().parents[1]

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
        with self.connect() as c:
            c.executescript('''CREATE TABLE IF NOT EXISTS decisions(job TEXT PRIMARY KEY, version INTEGER NOT NULL, body TEXT NOT NULL);
                CREATE TABLE IF NOT EXISTS events(id INTEGER PRIMARY KEY AUTOINCREMENT, job TEXT NOT NULL, action TEXT NOT NULL, payload TEXT NOT NULL, created TEXT NOT NULL, handled TEXT);
                CREATE TABLE IF NOT EXISTS worker(job TEXT PRIMARY KEY, body TEXT NOT NULL);
                CREATE TABLE IF NOT EXISTS reference_feedback(id TEXT PRIMARY KEY, version INTEGER NOT NULL, body TEXT NOT NULL);''')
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
                r=subprocess.run(['ffprobe','-v','error','-select_streams','v:0','-show_entries','stream=width,height,duration:format=duration','-of','json',str(p)],capture_output=True,text=True,timeout=15,check=True)
                m=json.loads(r.stdout);s=m['streams'][0]
                return {'width':s['width'],'height':s['height'],'duration':float(s.get('duration',m.get('format',{}).get('duration',0)))}
            except (OSError,subprocess.SubprocessError,ValueError,KeyError,IndexError): return {}
        try:
            with Image.open(p) as im: return {'width':im.width,'height':im.height}
        except (OSError,ValueError): return {}
    @staticmethod
    def valid_format(role, info):
        if not info or not info.get('height'): return False
        ratio=info['width']/info['height']
        target={'hero':3/4,'notes':1,'detail':1,'extra':1,'video':9/16}.get(role)
        if target is None or abs(ratio-target)>.005:return False
        return role!='video' or 0<info.get('duration',0)<5
    def asset(self, rel):
        if not rel: return None
        p=(self.root/rel).resolve()
        allowed=any(p.is_relative_to((self.root/d).resolve()) for d in ['assets','outputs'])
        if not allowed or not p.is_file(): return None
        if p.suffix.lower() not in {'.jpg','.jpeg','.png','.webp','.mp4','.mov'}: return None
        return {'path':rel,'url':'/media?path='+quote(rel),'sha256':hashlib.sha256(p.read_bytes()).hexdigest(),'bytes':p.stat().st_size,**self.probe(p)}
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
        return {**a,'status':'available'}
    def draft_binding(self, a, context):
        return {'asset_id':a.get('id') or a.get('path'), 'path':a.get('path'),
                'sha256':a['file']['sha256'], 'context':context,
                'role':a.get('role'), 'medium':'videos' if a.get('role')=='video' else 'images'}
    def decorate(self, c, j, cfg, routes):
        d=self.decision(c,j['id']); ev=self.evidence(j['id']); route=routes.get(j['date'])
        sig=self.signature(j,ev,d,route)
        assets=[{**a,'file':self.asset(a.get('path'))} for a in ev.get('assets',[])]
        context=self.draft_context(j,ev)
        for a in assets:
            a['asset_id']=a.get('id') or a.get('path')
            saved=d.get('draft_reviews',{}).get(a['asset_id'])
            binding=self.draft_binding(a,context) if a['file'] else None
            a['review']=saved if saved and binding and all(saved.get(k)==v for k,v in binding.items()) else None
            a['comments']=[x for x in d.get('draft_comments',[]) if binding and all(x.get(k)==v for k,v in binding.items())]
        required=['hero','notes','detail','video']+(['extra'] if d.get('extra') and any(a.get('role')=='extra' and a.get('stage')=='final' for a in assets) else [])
        finals={role:[a for a in assets if a.get('role')==role and a.get('stage')=='final'] for role in required}
        ready=all(len(items)==1 and items[0].get('reuse_cleared') is True and self.valid_format(role,items[0]['file']) for role,items in finals.items())
        w=c.execute('SELECT body FROM worker WHERE job=?',(j['id'],)).fetchone()
        pending=c.execute('SELECT COUNT(*) FROM events WHERE job=? AND handled IS NULL',(j['id'],)).fetchone()[0]
        return {**j,'decision':d,'evidence':ev,'assessment':self.assessment(ev),'assets':assets,'route':route,'required_roles':required,'review_signature':sig,
                'approval_current':d.get('approved_signature')==sig,'can_approve':bool(ready and route),'pending_events':pending,
                'worker':json.loads(w[0]) if w else {},'reference':self.asset(ev.get('reference_path')),
                'screenshot':self.asset(ev.get('screenshot_path'))}
    def state(self):
        queue,cfg=self.inputs();routes=read(self.root/'data/state/folder-routes.json',{}).get('routes',{})
        with self.connect() as c:
            jobs=[self.decorate(c,j,cfg,routes) for j in queue['jobs']]
            recent=[dict(r) for r in c.execute('SELECT id,job,action,created,handled FROM events ORDER BY id DESC LIMIT 12')]
            recommendations=self.recommendations(c)
        return {'jobs':jobs,'recent':recent,'recommendations':recommendations,'config':{k:cfg.get(k) for k in ['monthly_generation_cap_usd','paid_generation_enabled','post_set','pilot_slot']},
                'logo':self.asset('assets/brand/belle-house-logo-master.jpg'),'schedule':'Daily at 09:00 · Vietnam','saved_at':now()}
    def recommendations(self, c):
        result=[]
        for ref in read(self.root/'data/state/recommendations.json',[]):
            if ref.get('medium') not in {'images','videos'}: continue
            fingerprint=digest(ref)
            row=c.execute('SELECT * FROM reference_feedback WHERE id=?',(ref['id'],)).fetchone()
            saved=json.loads(row['body']) if row else {}
            current=saved if saved.get('fingerprint')==fingerprint else {}
            result.append({**ref,'fingerprint':fingerprint,'version':row['version'] if row else 0,
                           'choice':current.get('choice'),'comments':current.get('comments',[])})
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
                if asset.get('role') not in {'hero','notes','detail','extra','video'}: raise ValueError('Invalid draft role')
                binding=self.draft_binding(asset,self.draft_context(job,current['evidence']))
                record={**binding,'at':now()}
                if action=='review_draft':
                    choice=text('choice',20)
                    if choice not in {'pick','reject','clear'}: raise ValueError('Invalid draft choice')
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
                if not current['can_approve']: raise ValueError('The required final files and destination must be ready first')
                d['approved_signature']=current['review_signature'];d['approved_at']=now()
                data={'signature':current['review_signature'],'route':current['route'],'files':[{'path':a['path'],'sha256':a['file']['sha256']} for a in current['assets'] if a.get('stage')=='final' and a.get('role') in current['required_roles'] and a['file']]}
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
            files={'/':'index.html','/bois-dargent-source-review.html':'index.html','/app.js':'app.js','/style.css':'style.css'}
            if path in files:
                f=store.root/'web'/files[path];return self.reply(200,f.read_bytes(),mimetypes.guess_type(str(f))[0]+'; charset=utf-8')
            if path=='/media':
                rel=parse_qs(urlparse(self.path).query).get('path',[''])[0]
                st=store.state();known={a['path'] for j in st['jobs'] for a in j['assets'] if a.get('path')}
                known.update(x['path'] for j in st['jobs'] for x in [j['reference'],j['screenshot']] if x)
                if st['logo']: known.add(st['logo']['path'])
                a=store.asset(rel)
                if rel not in known or not a: return self.json(404,{'error':'Asset not found'})
                f=(store.root/rel).resolve();return self.reply(200,f.read_bytes(),mimetypes.guess_type(str(f))[0])
            self.json(404,{'error':'Not found'})
        def do_POST(self):
            if not self.valid_host() or self.headers.get('Origin') not in origins or self.headers.get('X-Belle-Token')!=token:
                return self.json(403,{'error':'Open the local dashboard to save decisions'})
            if self.path!='/api/action': return self.json(404,{'error':'Not found'})
            try:
                n=int(self.headers.get('Content-Length','0'))
                if not 0<n<=65536: raise ValueError('Invalid request size')
                body=json.loads(self.rfile.read(n));result=store.act(body['job'],body['action'],body.get('data',{}),body['version'],body['signature'])
                self.json(200,result)
            except Conflict as e:self.json(409,{'error':str(e)})
            except (ValueError,KeyError,TypeError) as e:self.json(400,{'error':str(e)})
    print(f'Belle House studio: http://127.0.0.1:{port}',flush=True)
    ThreadingHTTPServer(('127.0.0.1',port),Handler).serve_forever()

def main():
    p=argparse.ArgumentParser(description=__doc__);sub=p.add_subparsers(dest='command',required=True)
    s=sub.add_parser('serve');s.add_argument('--port',type=int,default=8767)
    sub.add_parser('state');e=sub.add_parser('events');e.add_argument('--pending',action='store_true')
    a=sub.add_parser('ack');a.add_argument('ids',nargs='+',type=int)
    w=sub.add_parser('work');w.add_argument('job');w.add_argument('status');w.add_argument('note')
    args=p.parse_args();store=Store()
    if args.command=='serve':serve(store,args.port)
    elif args.command=='state':print(json.dumps(store.state(),ensure_ascii=False,indent=2))
    elif args.command=='events':print(json.dumps(store.events(args.pending),ensure_ascii=False,indent=2))
    elif args.command=='ack':
        with store.connect() as c:
            for eid in args.ids:c.execute('UPDATE events SET handled=? WHERE id=? AND handled IS NULL',(now(),eid))
    elif args.command=='work':store.worker_update(args.job,args.status,args.note)
if __name__=='__main__':main()

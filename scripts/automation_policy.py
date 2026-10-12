"""Opt-out review policy. No generation/upload side effects and no forged user votes."""
import json
from media_qa import release_ready, advisory_enabled
from datetime import datetime, timezone, timedelta

def init(c):
 c.executescript('''CREATE TABLE IF NOT EXISTS automation_settings(id INTEGER PRIMARY KEY CHECK(id=1),version INTEGER,enabled INTEGER);
 CREATE TABLE IF NOT EXISTS automation_reviews(job TEXT PRIMARY KEY,signature TEXT,decision_version INTEGER,settings_version INTEGER,started TEXT,deadline TEXT,status TEXT);
 CREATE TABLE IF NOT EXISTS automation_audit(id INTEGER PRIMARY KEY,created TEXT,action TEXT,body TEXT);''')

def settings(c,cfg):
 r=c.execute('SELECT version,enabled FROM automation_settings WHERE id=1').fetchone()
 policy=cfg.get('automation_policy',{})
 immediate=policy.get('mode')=='auto_accept_after_qa'
 return {'version':r[0] if r else 0,'enabled':bool(r and r[1]),'workflow_approved':policy.get('workflow_approved',False),'review_window_hours':0 if immediate else max(24,policy.get('review_window_hours',24)), 'worker_available':policy.get('worker_ready',False),'acceptance_only':immediate}

def set_enabled(c,cfg,enabled,version):
 if type(enabled) is not bool:raise ValueError('Choose on or off')
 c.execute('BEGIN IMMEDIATE');s=settings(c,cfg)
 if version!=s['version']:raise ValueError('Automation setting changed; refresh first')
 if enabled and not s['workflow_approved']:raise ValueError('Finish and approve the pilot workflow before enabling automation')
 # Policy readiness is distinct from adapters. Keep disabled until deployment is real.
 if enabled and not s['acceptance_only'] and not cfg.get('automation_policy',{}).get('worker_ready',False):raise ValueError('Production and delivery workers must be verified before enabling automation')
 c.execute('INSERT OR REPLACE INTO automation_settings VALUES(1,?,?)',(version+1,int(enabled)))
 c.execute("UPDATE automation_reviews SET status='invalidated'")
 c.execute('INSERT INTO automation_audit(created,action,body) VALUES(?,?,?)',(datetime.now(timezone.utc).isoformat(),'enabled' if enabled else 'disabled',json.dumps({'version':version+1})))
 return {'ok':True}

def evaluate(c,cfg,j,at=None):
 """Persist a review timer only for an unchanged QA-passed finished set."""
 if j.get('output_archive'):
  return {'status':'archived_restore_required' if j['output_archive'].get('restore_required') else 'archived_delivered','accepted':False}
 at=at or datetime.now(timezone.utc);s=settings(c,cfg)
 reason=None
 if not s['enabled'] or not s['workflow_approved'] or not (s['acceptance_only'] or cfg.get('automation_policy',{}).get('worker_ready')):reason='off'
 elif not j.get('delivery_batch_ready',j.get('delivery_ready',j.get('can_approve'))):reason='not_ready'
 elif j.get('pending_events'):reason='feedback_pending'
 else:
  candidates=j.get('delivery_files',j.get('delivery_assets',[a for a in j['assets'] if a.get('stage')=='final']))
  if not candidates:reason='not_ready'
  for a in candidates:
   if a.get('review',{} ) and a['review'].get('choice')=='reject' or a.get('comments'):reason='feedback_hold';break
   qa=a.get('qa',{})
   if not release_ready(a,j.get('review_context'),cfg.get('video_qa_policy')):reason='qa_pending';break
 if reason:
  c.execute('DELETE FROM automation_reviews WHERE job=?',(j['id'],))
  return {'status':reason,'accepted':False}
 row=c.execute('SELECT * FROM automation_reviews WHERE job=?',(j['id'],)).fetchone()
 bind=(j['review_signature'],j['decision']['version'],s['version'])
 if not row or (row['signature'],row['decision_version'],row['settings_version'])!=bind or row['status']=='invalidated':
  deadline=at+timedelta(hours=s['review_window_hours'])
  c.execute('INSERT OR REPLACE INTO automation_reviews VALUES(?,?,?,?,?,?,?)',(j['id'],*bind,at.isoformat(),deadline.isoformat(),'waiting'))
  if s['review_window_hours']:
   return {'status':'waiting','accepted':False,'deadline':deadline.isoformat()}
  row=c.execute('SELECT * FROM automation_reviews WHERE job=?',(j['id'],)).fetchone()
 accepted=at>=datetime.fromisoformat(row['deadline'])
 status='policy_accepted_advisory_visual_qa' if advisory_enabled(cfg) else 'policy_accepted'
 if accepted and row['status']!=status:
  c.execute("UPDATE automation_reviews SET status=? WHERE job=?",(status,j['id']))
  c.execute('INSERT INTO automation_audit(created,action,body) VALUES(?,?,?)',(at.isoformat(),status,json.dumps({'job':j['id'],'signature':bind[0],'decision_version':bind[1], 'visual_rework_queue':j.get('visual_rework_queue',[])})))
 return {'status':status if accepted else 'waiting','accepted':accepted,'deadline':row['deadline'],'signature':bind[0]}

def current(c,cfg,j):
 """Read-only validity check; never accept merely by loading the website."""
 s=settings(c,cfg);row=c.execute('SELECT * FROM automation_reviews WHERE job=?',(j['id'],)).fetchone()
 if not s['enabled'] or not s['workflow_approved'] or not (s['acceptance_only'] or s['worker_available']):return False
 expected='policy_accepted_advisory_visual_qa' if advisory_enabled(cfg) else 'policy_accepted'
 if not row or row['status']!=expected or (row['signature'],row['decision_version'],row['settings_version'])!=(j['review_signature'],j['decision']['version'],s['version']):return False
 if not j.get('delivery_batch_ready',j.get('delivery_ready',j.get('can_approve'))) or j.get('pending_events'):return False
 candidates=j.get('delivery_files',j.get('delivery_assets',j.get('assets',[])))
 return bool(candidates) and all(not a.get('comments') and (a.get('review') or {}).get('choice')!='reject' and release_ready(a,j.get('review_context'),cfg.get('video_qa_policy')) for a in candidates)

"""Current campaign celebrity eligibility with visual defects preserved, never portrait waiver."""
import hashlib,json
from pathlib import Path
from media_qa import advisory_enabled
REVISION='current-celebrity-advisory-r81'
def enabled(cfg):
 p=(cfg.get('desktop_delivery') or {}).get('current_celebrity_advisory') or {}
 return advisory_enabled(cfg) and p.get('enabled') is True and p.get('revision')==REVISION

def evaluate(store,job,asset,context,cfg):
 from drive_delivery import source_cleared
 from historical_logo_corrections import read,pinned
 import portrait_quality
 gate={'ok':False,'revision':REVISION,'context':context,'sha256':(asset.get('file')or{}).get('sha256'),'issues':[],'visual_qa_passed':False}
 try:
  if not enabled(cfg) or asset.get('role')!='celebrity' or asset.get('stage') not in {'draft','final'}:raise ValueError('Current celebrity advisory policy/asset required')
  if asset.get('comments') or (asset.get('review')or{}).get('choice')in {'reject','clear'}:raise ValueError('Celebrity feedback remains blocking')
  if asset.get('portrait_quality_ok') is not True:raise ValueError('Passed exact portrait/crop required')
  evidence=store.evidence(job['id']);celeb=evidence.get('celebrity_assessment')or{};portrait=celeb.get('portrait_source')or{}
  profiles=json.loads((store.root/'config/export-profiles.json').read_text())['profiles']
  quality=portrait_quality.assess(store.root/portrait.get('source',''),portrait,celeb.get('portrait_quality'),profiles,require_crop_binding=True)
  if quality['status']!='passed' or not portrait_quality.asset_matches(store.root,asset,quality['source_sha256'],quality['crops']):raise ValueError('Authentic portrait and inspected export crop must still match')
  export_manifest=json.loads((store.root/asset['export_manifest']).read_text())
  exports=[x for x in export_manifest.get('exports',[]) if x.get('output_sha256')==gate['sha256']]
  if len(exports)!=1:raise ValueError('Exactly one authenticated portrait export required')
  ex=exports[0];profile=ex.get('profile');observed=quality['crops'].get(profile)
  if (not observed or profile!=asset.get('export_profile') or ex.get('source_sha256')!=quality['source_sha256']
      or (ex.get('geometry')or{}).get('crop_box_pixels')!=observed['crop_box_pixels']
      or (ex.get('geometry')or{}).get('output_size')!=observed['output_size']
      or (ex.get('geometry')or{}).get('upscaled') is not False):
   raise ValueError('Exact inspected portrait profile, crop and output dimensions required')
  fit=portrait_quality.fit_receipt(store.root,asset)
  if asset.get('portrait_fit_receipt'):
   fp=store.root/asset['portrait_fit_receipt'];fh=hashlib.sha256(fp.read_bytes()).hexdigest()
   if asset.get('portrait_fit_receipt_sha256') and asset['portrait_fit_receipt_sha256']!=fh:raise ValueError('Explicit portrait fit bytes changed')
   fit=json.loads(pinned(store.root,{'path':asset['portrait_fit_receipt'],'sha256':fh}).read_text())
  if not fit or portrait_quality.assess_fit(quality['source_sha256'],{'assessment_revision':(evidence.get('scent_assessment')or{}).get('revision')},fit.get('visual_review'))['status']!='passed':raise ValueError('Current source-bound portrait fit missing')
  qa=asset.get('qa')or{};digest=gate['sha256']
  if not digest or qa.get('sha256')!=digest:raise ValueError('Exact finished card QA hash required')
  import delivered_bytes
  if not isinstance(asset.get('path'),str):raise ValueError('Exact card path required')
  delivered_bytes.verified(store.root,asset['path'],digest)  # local, or a removed delivered copy's Drive bytes
  output=(store.root/asset['path']).resolve()
  if not output.is_relative_to((store.root/'outputs').resolve()) or not source_cleared(store,asset):raise ValueError('Exact campaign export source-use provenance required')
  manifest=Path(store.root/asset['export_manifest']);mh=hashlib.sha256(manifest.read_bytes()).hexdigest()
  if asset.get('export_manifest_sha256') and mh!=asset['export_manifest_sha256']:raise ValueError('Export manifest changed')
  if qa.get('scope')=='logo_only_with_unchanged_source_evidence':
   index=read(store.root,cfg['desktop_delivery']['current_celebrity_advisory'].get('logo_corrections'))
   matches=[e for e in index.get('entries',[])if e.get('old',{}).get('job')==job['id'] and not e['old']['slot'].startswith('library:') and e['old']['asset_id']==asset['asset_id'] and e.get('output',{}).get('sha256')==digest]
   if len(matches)!=1:raise ValueError('Exact current celebrity correction not nominated')
   entry=matches[0]
   recorded=entry['output'].get('path','') if isinstance(entry.get('output'),dict) else ''
   if (store.root/recorded).resolve()!=output or pinned(store.root,entry['new_manifest'])!=manifest.resolve():raise ValueError('Correction output/manifest differs')
   archive=read(store.root,entry['archive_review']);old=[a for a in archive['assets']if a['id']==entry['old']['asset_id']]
   if len(old)!=1 or qa.get('source_export_review')!=old[0].get('qa'):raise ValueError('Original composed-card QA not preserved exactly')
   review=read(store.root,entry['independent_review'])
   if qa.get('logo_only_review')!=review or qa.get('report_sha256')!=entry['independent_review']['sha256'] or (store.root/qa.get('report','')).resolve()!=pinned(store.root,entry['independent_review']):raise ValueError('Independent logo-only receipt differs')
   from celebrity_logo_corrections import validate_pixels
   if validate_pixels(store,entry)!=output:raise ValueError('Authenticated logo-only source replay failed')
  elif qa.get('status')not in {'passed','failed'} or qa.get('context')!=context or not qa.get('checked_at') or not (qa.get('basis')or qa.get('notes')):
   raise ValueError('Recorded current-context card QA required; no fabricated pending approval')
  gate.update(ok=True,current_fit_authenticated=True,qa_status_preserved=qa.get('status'),known_defects_preserved=qa.get('known_defects',[]),basis=cfg['desktop_delivery']['advisory_visual_qa']['authorization_basis'],scope='Current scheduled celebrity image only; portrait/source/crop/fit authenticated, card visual QA remains advisory. No library eligibility or fresh full-card QA.')
 except (ValueError,TypeError,KeyError,OSError) as e:gate['issues'].append(str(e))
 return gate

def release_ready(asset,context):
 g=asset.get('celebrity_advisory_gate')or{}
 return bool(asset.get('role')=='celebrity' and g.get('ok') is True and g.get('revision')==REVISION and g.get('context')==context and g.get('sha256')==(asset.get('file')or{}).get('sha256') and asset.get('portrait_quality_ok') is True and g.get('current_fit_authenticated') is True and not asset.get('comments') and (asset.get('review')or{}).get('choice')not in {'reject','clear'})

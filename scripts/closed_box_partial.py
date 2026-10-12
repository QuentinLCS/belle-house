"""Narrow exact-file Bois sibling release; closed-box production remains pending."""
from collections import Counter
import hashlib,json
REVISION='bois-closed-box-partial-r1'
JOB='2026-10-09-morning'
def partial(j,cfg,context,sig,required,finals,route,pending,blockers,holds,hold_records,full_files,format_issues,clean):
 p=cfg.get('desktop_delivery',{}).get('closed_box_partial_release')
 if not p or p.get('job')!=j['id']:return None
 if p.get('revision')=='bois-closed-box-partial-r2':
  return partial_r2(j,cfg,context,sig,required,finals,route,pending,blockers,holds,hold_records,full_files,format_issues,clean)
 if (j['id']!=JOB or p.get('revision')!=REVISION or p.get('context')!=context
     or not isinstance(p.get('authorization_basis'),str) or not p['authorization_basis'].strip()):return None
 rows=p.get('excluded')
 if not isinstance(rows,list) or len(rows)!=7 or any(not isinstance(x,dict) or set(x)!= {'asset_id','sha256'} for x in rows):return None
 expected={(x['asset_id'],x['sha256']) for x in rows}
 if len(expected)!=7:return None
 key=lambda a:(a.get('asset_id'),(a.get('file') or {}).get('sha256'))
 if (not route or pending or blockers or format_issues or len(full_files)!=48
     or 'studio_alt' not in required or any(len(finals.get(r,[]))!=1 for r in required)
     or len(holds)!=7 or not isinstance(hold_records,list) or len(hold_records)!=7):return None
 # Every actual hold is machine-classified by the canonical decorator. A
 # source/feedback/palette/video/celebrity hold never becomes a box deferral.
 if any(x.get('kind')!='fourth_closed_box' for x in hold_records):return None
 if Counter((x.get('asset_id'),x.get('sha256')) for x in hold_records)!=Counter(expected):return None
 excluded=[a for a in full_files if key(a) in expected];files=[a for a in full_files if key(a) not in expected]
 if len(excluded)!=7 or len(files)!=41 or Counter(key(a) for a in excluded)!=Counter(expected):return None
 if Counter(a['role'] for a in excluded)!=Counter({'studio_alt':6,'notes':1}):return None
 if any(a.get('comments') or (a.get('review') or {}).get('choice')=='reject' for a in full_files):return None
 masters=set()
 for a in excluded:
  g=a.get('fourth_closed_box_gate') or {}
  if (not a.get('fourth_closed_box_required') or g.get('ok') is not False
      or g.get('context')!=context or g.get('sha256')!=a['file']['sha256'] or not g.get('master_sha256')):return None
  masters.add(g['master_sha256'])
 if len(masters)!=1:return None
 if any(a.get('role')=='studio_alt' or not clean(a) for a in files):return None
 assets=[a for r in required for a in finals[r] if key(a) not in expected]
 if any(a.get('role')=='studio_alt' for a in assets):return None
 exclusions=[{'asset_id':a['asset_id'],'sha256':a['file']['sha256'],'role':a['role'],'export_profile':a.get('export_profile'),'reasons':['fourth_closed_box_pending']} for a in excluded]
 binding={'set':sig,'closed_box_partial':p,'active':[{'asset_id':a['asset_id'],'sha256':a['file']['sha256']} for a in files]}
 signature=hashlib.sha256(json.dumps(binding,sort_keys=True,separators=(',',':')).encode()).hexdigest()
 return {'assets':assets,'files':files,'signature':signature,'pending_roles':['studio_alt'],'deferred':{'studio_alt':['Exact fourth-photo family remains excluded: authentic closed-box proof is pending.']},'excluded':exclusions,'closed_box_partial':True}


def partial_r2(j,cfg,context,sig,required,finals,route,pending,blockers,holds,hold_records,full_files,format_issues,clean):
 """Exact current Dior subset; an unavailable fourth source never becomes approved."""
 from image_qa import source_photo_role,PHOTO_ROLES
 from media_qa import availability_enabled
 p=cfg.get('desktop_delivery',{}).get('closed_box_partial_release') or {}
 if (j.get('id')!=JOB or p.get('revision')!='bois-closed-box-partial-r2' or not availability_enabled(cfg) or p.get('job')!=JOB
     or p.get('context')!=context or p.get('enabled') is not True
     or not isinstance(p.get('authorization_basis'),str) or not p['authorization_basis'].strip()
     or set(p)!= {'revision','enabled','job','context','authorization_basis','master_sha256','active','excluded'}):return None
 def pins(rows):
  import re
  if not isinstance(rows,list) or not rows:return None
  if any(not isinstance(x,dict) or set(x)!= {'asset_id','sha256'} or not isinstance(x['asset_id'],str) or not x['asset_id']
         or not isinstance(x['sha256'],str) or not re.fullmatch('[a-f0-9]{64}',x['sha256']) for x in rows):return None
  pairs={(x['asset_id'],x['sha256']) for x in rows}
  return pairs if len(pairs)==len(rows) and len({x['asset_id'] for x in rows})==len(rows) else None
 active=pins(p.get('active'));excluded=pins(p.get('excluded'))
 key=lambda a:(a.get('asset_id'),(a.get('file') or {}).get('sha256'))
 if (not active or not excluded or active & excluded or not route or pending or blockers or format_issues
     or not isinstance(hold_records,list) or len(hold_records)!=len(holds)
     or 'studio_alt' not in required or any(len(finals.get(r,[]))!=1 for r in required)):return None
 fourth=finals['studio_alt'][0];master=fourth.get('master_sha256')
 if not master or master!=p['master_sha256']:return None
 if len({a.get('asset_id') for a in full_files})!=len(full_files) or {key(a) for a in full_files}!=active|excluded:return None
 # Independently authenticated source role, not an asset-name substring.
 dependent=[a for a in full_files if source_photo_role(a)=='studio_alt']
 if ({key(a) for a in dependent}!=excluded or len(dependent)!=9
     or Counter(a.get('role') for a in dependent)!=Counter({'studio_alt':7,'notes':2})
     or {a.get('scent_card_design') for a in dependent if a.get('role')=='notes'}!= {'square-blur-r1','square-surround-r1'}):return None
 if any(a.get('comments') or (a.get('review') or {}).get('choice')=='reject' for a in full_files):return None
 for a in full_files:
  if a.get('role') not in PHOTO_ROLES:
   if key(a) not in active or a.get('role') not in {'video','celebrity'}:return None
   if a.get('role')=='celebrity' and a.get('portrait_quality_ok') is not True:return None
   continue
  provenance=a.get('image_provenance_gate') or {}
  if (provenance.get('ok') is not True or provenance.get('sha256')!=key(a)[1] or provenance.get('context')!=context):return None
 for a in dependent:
  g=a.get('fourth_closed_box_gate') or {}
  if (a.get('master_sha256')!=master or not a.get('fourth_closed_box_required') or g.get('ok') is not False
      or g.get('context')!=context or g.get('sha256')!=key(a)[1] or g.get('master_sha256')!=master):return None
 allowed={'fourth_closed_box','source_use','bottle_scale','palette'}
 if not hold_records or any(x.get('kind') not in allowed or (x.get('asset_id'),x.get('sha256')) not in excluded for x in hold_records):return None
 if not excluded <= {(x.get('asset_id'),x.get('sha256')) for x in hold_records if x.get('kind')=='fourth_closed_box'}:return None
 files=[a for a in full_files if key(a) in active]
 if len(files)!=41 or any(not clean(a) for a in files):return None
 assets=[a for r in required for a in finals[r] if key(a) in active]
 exclusions=[{'asset_id':a['asset_id'],'sha256':key(a)[1],'role':a['role'],'export_profile':a.get('export_profile'),
              'reasons':['fourth_closed_box_source_pending']} for a in dependent]
 binding={'set':sig,'closed_box_partial':p,'active':sorted(active),'excluded':sorted(excluded),'holds':hold_records}
 signature=hashlib.sha256(json.dumps(binding,sort_keys=True,separators=(',',':')).encode()).hexdigest()
 return {'assets':assets,'files':files,'signature':signature,'pending_roles':['studio_alt'],
         'deferred':{'studio_alt':['Authentic exact closed-box source pending; fourth exports and both dependent cards excluded.']},
         'excluded':exclusions,'closed_box_partial':True}

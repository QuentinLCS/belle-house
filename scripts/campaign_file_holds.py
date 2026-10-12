"""Persistent exact-byte r81 exclusions. No expiry, state writes or visual-pass claim."""
import hashlib,json
from pathlib import Path
REVISION='known-free-logo-candidates-r81'
def exclusions(root,cfg):
 p=cfg.get('desktop_delivery',{}).get('fixed_logo_release_holds')
 if p is None:return {}
 if not isinstance(p,dict) or p.get('revision')!=REVISION or not isinstance(p.get('basis'),str) or not p['basis'].strip():raise ValueError('Malformed persistent logo hold policy')
 d=p.get('audit')
 if not isinstance(d,dict) or not isinstance(d.get('path'),str) or not d['path'] or not isinstance(d.get('sha256'),str):raise ValueError('Persistent logo audit descriptor malformed')
 raw=Path(root)/d['path'];path=raw.resolve()
 if raw.is_symlink() or not path.is_file() or not (path.is_relative_to(Path(root).resolve()) or path.is_relative_to((Path.home()/'.codex/task-evidence').resolve())) or hashlib.sha256(path.read_bytes()).hexdigest()!=d.get('sha256'):raise ValueError('Persistent logo hold audit changed or missing')
 audit=json.loads(path.read_text())
 if not isinstance(audit,dict):raise ValueError('Persistent logo audit must be an object')
 rows=audit.get('results');result={}
 if not isinstance(rows,list) or not rows:raise ValueError('Persistent logo audit has no rows')
 for r in rows:
  if not isinstance(r,dict):raise ValueError('Persistent logo audit row must be an object')
  if r.get('status') not in ('free_coordinates','matches_six_anchor'):raise ValueError('Unexpected fixed-logo audit status')
  if r['status']!='free_coordinates':continue
  j,h=r.get('job'),r.get('new_sha256')
  if not isinstance(j,str) or not j or not isinstance(h,str) or len(h)!=64 or any(c not in '0123456789abcdef' for c in h):raise ValueError('Persistent logo hold identity malformed')
  result[j,h]={'job':j,'sha256':h,'basis':p['basis'],'reason':'Known historical r77 free-coordinate logo; excluded from new uploads until different exact corrected bytes are nominated. Existing remote image is preserved.','audit':d,'inventory_index':r.get('inventory_index')}
 return result

def held(root,cfg,job,sha256):return exclusions(root,cfg).get((job,sha256))
def require_allowed(root,cfg,job,sha256):
 if held(root,cfg,job,sha256):raise ValueError('Persistent r81 file hold: old free-coordinate candidate cannot be uploaded')
def partition(root,cfg,job,assets):
 holds=exclusions(root,cfg);allowed=[];excluded=[]
 for a in assets:
  h=(a.get('file') or {}).get('sha256',a.get('sha256'));entry=holds.get((job,h))
  if entry:excluded.append({**entry,'asset_id':a.get('asset_id',a.get('id')),'scope':'Exact byte upload hold only; visual rework remains unresolved'})
  else:allowed.append(a)
 return allowed,excluded

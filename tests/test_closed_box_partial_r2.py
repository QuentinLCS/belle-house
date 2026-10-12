import copy
import sys
from pathlib import Path
import unittest
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
from closed_box_partial import partial

def make_case():
 context='context';master='f'*64;files=[]
 for i in range(50):
  excluded=i<9;role='studio_alt' if i<7 else 'notes' if i<9 else 'hero'
  a={'asset_id':str(i),'role':role,'file':{'sha256':f'{i:064x}'},'master_sha256':master if excluded else 'a'*64,
     'image_provenance_gate':{'ok':True,'context':context,'sha256':f'{i:064x}'}}
  if excluded:a.update(fourth_closed_box_required=True,fourth_closed_box_gate={'ok':False,'context':context,'sha256':f'{i:064x}','master_sha256':master})
  if role=='notes':a.update(source_photo_role='studio_alt',scent_card_design='square-blur-r1' if i==7 else 'square-surround-r1')
  files.append(a)
 pins=lambda rows:[{'asset_id':a['asset_id'],'sha256':a['file']['sha256']} for a in rows]
 policy={'revision':'bois-closed-box-partial-r2','enabled':True,'job':'2026-10-09-morning','context':context,'authorization_basis':'Explicit valid sibling release','master_sha256':master,'active':pins(files[9:]),'excluded':pins(files[:9])}
 cfg={'desktop_delivery':{'closed_box_partial_release':policy,'required_deliverable_availability':{'enabled':True},'advisory_visual_qa':{'enabled':True,'authorization_basis':'Authorized'}}}
 records=[{'kind':'fourth_closed_box','asset_id':a['asset_id'],'sha256':a['file']['sha256']} for a in files[:9]]
 return {'j':{'id':policy['job']},'cfg':cfg,'context':context,'sig':'set','required':['studio_alt','hero'],'finals':{'studio_alt':[files[0]],'hero':[files[9]]},'route':{'id':'folder'},'pending':0,'blockers':[],'holds':['hold']*9,'hold_records':records,'full_files':files,'format_issues':[],'clean':lambda a:True}

def check_exact_partial_and_signature(case):
 r=partial(**case);assert r and len(r['files'])==41 and len(r['excluded'])==9
 assert r['pending_roles']==['studio_alt'] and r['closed_box_partial']
 before=r['signature'];case['cfg']['desktop_delivery']['closed_box_partial_release']['authorization_basis']+=' updated'
 assert partial(**case)['signature']!=before

MUTATIONS=[
 lambda x:x['j'].update(id='other'),
 lambda x:x['cfg']['desktop_delivery']['required_deliverable_availability'].update(enabled=False),
 lambda x:x['cfg']['desktop_delivery']['advisory_visual_qa'].update(authorization_basis=''),
 lambda x:x.update(pending=1),lambda x:x.update(blockers=['unrelated']),
 lambda x:x['hold_records'][0].update(kind='unknown'),
 lambda x:x['hold_records'][0].update(asset_id='9'),
 lambda x:x['full_files'][9].update(comments=['feedback']),
 lambda x:x['full_files'][0]['image_provenance_gate'].update(ok=False),
 lambda x:x['full_files'][9]['image_provenance_gate'].update(context='stale'),
 lambda x:x['full_files'][7].update(source_photo_role='studio_fifth'),
 lambda x:x['full_files'][7].update(master_sha256='wrong'),
 lambda x:x['full_files'][0]['fourth_closed_box_gate'].update(context='stale'),
 lambda x:x['cfg']['desktop_delivery']['closed_box_partial_release']['active'].pop(),
 lambda x:x['cfg']['desktop_delivery']['closed_box_partial_release'].update(extra=True),
 lambda x:x.update(clean=lambda a:False),
]
def check_fail_closed(case,mutation):
 mutation(case);assert partial(**case) is None

def check_only_excluded_typed_secondary_holds(case):
 case['hold_records'].append({'kind':'source_use','asset_id':'0','sha256':case['full_files'][0]['file']['sha256']});case['holds'].append('source pending')
 assert partial(**case)
 case['hold_records'][-1]['asset_id']='9';assert partial(**case) is None

class PartialTests(unittest.TestCase):
 def test_exact_partial_and_signature(self):check_exact_partial_and_signature(make_case())
 def test_only_excluded_typed_secondary_holds(self):check_only_excluded_typed_secondary_holds(make_case())
 def test_video_uses_normal_release_gate(self):
  x=make_case()
  for a in x['full_files'][-5:]:
   a['role']='video';a.pop('image_provenance_gate');a['source_valid']=True;a['technical_valid']=True
  x['clean']=lambda a:a.get('source_valid',True) and a.get('technical_valid',True)
  assert partial(**x)
  x['full_files'][-1]['source_valid']=False;assert partial(**x) is None
  x['full_files'][-1]['source_valid']=True;x['full_files'][-1]['technical_valid']=False;assert partial(**x) is None
 def test_celebrity_uses_portrait_and_normal_release_gates(self):
  x=make_case()
  for a in x['full_files'][-5:]:
   a['role']='celebrity';a.pop('image_provenance_gate');a['portrait_quality_ok']=True;a['source_valid']=True
  x['clean']=lambda a:a.get('source_valid',True)
  assert partial(**x)
  x['full_files'][-1].pop('portrait_quality_ok');assert partial(**x) is None
  x['full_files'][-1]['portrait_quality_ok']=False;assert partial(**x) is None
  x['full_files'][-1]['portrait_quality_ok']=True;x['full_files'][-1]['source_valid']=False;assert partial(**x) is None
  x['full_files'][-1]['source_valid']=True;x['hold_records'].append({'kind':'source_use','asset_id':x['full_files'][-1]['asset_id'],'sha256':x['full_files'][-1]['file']['sha256']});x['holds'].append('celebrity source hold');assert partial(**x) is None
 def test_unknown_nonimage_role_denied(self):
  x=make_case();x['full_files'][-1]['role']='unknown';assert partial(**x) is None
 def test_direct_r2_wrong_revision_denied(self):
  from closed_box_partial import partial_r2
  x=make_case();x['cfg']['desktop_delivery']['closed_box_partial_release']['revision']='other';assert partial_r2(**x) is None
 def test_legacy_r1_preserved(self):
  x=make_case();x['full_files']=[a for a in x['full_files'] if a['asset_id'] not in {'6','8'}]
  x['hold_records']=[h for h in x['hold_records'] if h['asset_id'] not in {'6','8'}];x['holds']=['hold']*7
  p=x['cfg']['desktop_delivery']['closed_box_partial_release'];p['revision']='bois-closed-box-partial-r1';p['excluded']=[v for v in p['excluded'] if v['asset_id'] not in {'6','8'}]
  assert partial(**x) and len(partial(**x)['files'])==41
 def test_fail_closed(self):
  for i,mutation in enumerate(MUTATIONS):
   with self.subTest(mutation=i):check_fail_closed(make_case(),mutation)
if __name__=='__main__':unittest.main()

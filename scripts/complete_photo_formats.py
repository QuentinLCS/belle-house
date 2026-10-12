"""Complete current r86 photo formats without altering prior exports or state."""
import argparse,copy,json,sys
from pathlib import Path
from PIL import Image
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'scripts'))
import export_media as em
from fixed_logo_slots import select_photo_logo,write_slot_review

def authorize_source(root, job, asset, measured, cfg):
 from image_qa import load_legacy,legacy_master_sources,source_photo_role
 if asset.get('generation_binding'):
  from image_request import verify_chain
  chain=verify_chain(root/asset['generation_binding'],root=root,master_path=root/measured['source'],expected_master_sha256=measured['sha256'])
  if chain['job']!=job or chain['role']!=('studio' if asset['role']=='detail' else asset['role']):raise ValueError('Generation scope differs from requested job/role')
  return {'mode':'generation_chain','binding':asset['generation_binding']}
 policy=cfg.get('image_qa_policy') or {}
 if not policy.get('legacy_registry_sha256'):raise ValueError('Legacy source requires pinned registry')
 registry,error=load_legacy(root,policy)
 if error or (job,measured['sha256'],source_photo_role(asset)) not in legacy_master_sources(registry.values()):raise ValueError(error or 'Legacy registry does not authorize exact job/master/role')
 return {'mode':'legacy_master_derivative','registry':policy['legacy_registry'],'registry_sha256':policy['legacy_registry_sha256']}

def exact_prior_entry(root,asset):
 path=root/asset['export_manifest']
 if em.sha(path)!=asset['export_manifest_sha256']:raise ValueError('Existing manifest changed')
 manifest=json.loads(path.read_text())
 matches=[e for e in manifest['exports'] if e.get('profile')==asset['export_profile'] and e.get('output_sha256')==asset['sha256'] and e.get('source_sha256')==asset['master_sha256']]
 if len(matches)!=1:raise ValueError('Prior export must uniquely bind profile/output/master')
 return copy.deepcopy(matches[0])


def main():
 parser=argparse.ArgumentParser(description=__doc__)
 parser.add_argument('--job',required=True);parser.add_argument('--review',type=Path,required=True);parser.add_argument('--measurements',type=Path,required=True);parser.add_argument('--output-dir',type=Path,required=True)
 args=parser.parse_args();job=args.job
 out=args.output_dir.resolve()
 if not out.is_relative_to(ROOT/'outputs'):raise ValueError('Output must stay in project outputs')
 out.mkdir(parents=True,exist_ok=False)
 review=json.loads(args.review.read_text())
 measurements=json.loads(args.measurements.read_text())
 profiles=['square','feed','feed-4x5','story','landscape','collage-wide','collage-left']
 patch={'revision':'required-photo-formats-r86-r1','replace_assets_by_id':{},'append_assets':[],'delete_fields_by_id':{},'preserved_existing_bytes':[],'new_outputs':[]}
 for role in ['hero','detail','extra','studio_alt','studio_fifth']:
  measured=measurements.get(role) or measurements.get('studio' if role=='detail' else role)
  if measured:
   from primary_object_framing import reject_unsupported
   reject_unsupported(measured,'complete_photo_formats')
  if not measured:continue
  candidates=[a for a in review['assets'] if a['role']==role and a.get('stage')!='historical' and a.get('master_sha256')==measured['sha256'] and a.get('export_profile') in profiles]
  if not candidates:continue
  family=measured.get('format_family')
  if not family:
   families={a.get('format_family') for a in candidates}
   if len(families)!=1:raise ValueError('Supply exact selected format_family for '+role)
   family=next(iter(families))
  registered=[a for a in candidates if a.get('format_family')==family]
  if not registered:continue
  if len({a['export_profile'] for a in registered})!=len(registered):raise ValueError('Ambiguous current role family: '+role)
  missing=[p for p in profiles if p not in {a['export_profile'] for a in registered}]
  raw_ids={a.get('id') for a in review['assets']}
  id_by_profile={}
  for profile in missing:
   proposed=job+'-'+role.replace('_','-')+'-'+profile
   if proposed in raw_ids:proposed+='-required-r86'
   if proposed in raw_ids:raise ValueError('New asset id collision: '+proposed)
   collisions=[a['id'] for a in review['assets'] if a.get('stage')!='historical' and a.get('role')==role and a.get('export_profile')==profile and not a.get('alias_of')]
   if collisions:raise ValueError('Current desktop role/profile slot collision requires root review: '+str(collisions))
   id_by_profile[profile]=proposed
  if not missing:continue
  prior=registered
  template=copy.deepcopy(prior[0])
  if em.sha(ROOT/template['export_manifest'])!=template['export_manifest_sha256']:raise ValueError('Existing manifest changed')
  oldmanifest=json.loads((ROOT/template['export_manifest']).read_text())
  measured=measurements.get(role) or measurements.get('studio' if role=='detail' else role)
  if measured:
   from primary_object_framing import reject_unsupported
   reject_unsupported(measured,'complete_photo_formats')
  if not measured:raise ValueError('Missing audited measurement for '+role)
  spec_path=ROOT/measured['export_spec']['path']
  if em.sha(spec_path)!=measured['export_spec']['sha256']:raise ValueError('Exporter spec changed')
  original_spec=json.loads(spec_path.read_text());spec=copy.deepcopy(original_spec)
  items=[i for i in spec.get('assets',[]) if i.get('expected_sha256')==template['master_sha256'] and (not measured.get('export_asset_id') or i.get('id')==measured['export_asset_id'])]
  if len(items)!=1:raise ValueError('Exporter spec must uniquely bind current master/asset id')
  item=items[0];spec['assets']=[item]
  original_spec['assets']=[copy.deepcopy(item)]
  if measured['sha256']!=template['master_sha256'] or em.sha(ROOT/measured['source'])!=measured['sha256']:raise ValueError('Measurement master differs from selected master')
  report=measured['measurement_report']
  if em.sha(ROOT/report['path'])!=report['sha256']:raise ValueError('Measurement report changed')
  source_authority=authorize_source(ROOT,job,template,measured,json.loads((ROOT/'config/workflow.json').read_text()))
  for key in ['source','generation_binding','scene_contract']:
   if key in item:item[key]=str((spec_path.parent/item[key]).resolve())
  if item['expected_sha256']!=template['master_sha256'] or em.sha(item['source'])!=template['master_sha256']:raise ValueError('Spec does not bind current master')
  if not template.get('generation_binding'):
   item.pop('generation_binding',None);item.pop('scene_contract',None)
  for profile,overlay in original_spec['assets'][0].get('overlays',{}).items():
   if isinstance(overlay,str):overlay={'path':overlay};original_spec['assets'][0]['overlays'][profile]=overlay
   overlay['path']=str((spec_path.parent/overlay['path']).resolve())
  for profile,descriptor in measured.get('overlays',{}).items():
   op=ROOT/descriptor['path']
   if em.sha(op)!=descriptor['sha256']:raise ValueError('Audited current overlay changed')
   original_spec['assets'][0].setdefault('overlays',{})[profile]={'path':str(op)}
  overlay_inventory={p:{'path':o.get('path'),'exists':Path(o.get('path','')).is_file()} for p,o in original_spec['assets'][0].get('overlays',{}).items()}
  missing_overlays=[p for p in missing if not overlay_inventory.get(p,{}).get('exists')]
  (out/(role+'-overlay-inventory.json')).write_text(json.dumps({'job':job,'role':role,'missing_profiles':missing,'overlays':overlay_inventory,'blocked_missing_overlays':missing_overlays},indent=2)+'\n')
  if missing_overlays:raise ValueError('Missing authenticated per-profile overlays: '+str(missing_overlays))
  item['profiles']=missing;item['allow_peripheral_crop']=True;item['allow_subject_crop_advisory']=True;item['center_protected_union']=False
  item.pop('box_support_crop',None);item['overlays']={}
  with Image.open(ROOT/measured['source']) as source:sw,sh=source.size
  for key in ['subject_box','protected_box']:item[key]=[v/(sw if i%2==0 else sh) for i,v in enumerate(measured[key])]
  directory=out/role;directory.mkdir();spec['output_dir']=str(directory/'new')
  sp=directory/'photo-export-spec.json';sp.write_text(json.dumps(spec,indent=2)+'\n')
  initial=em.build_plan(sp)
  # Preserve exact supplied authentic mark pixels, size and ink from this role's old overlays.
  for entry in initial['exports']:
   profile=entry['profile'];oldspec=original_spec
   overlay_path=Path(oldspec['assets'][0]['overlays'][profile]['path'])
   with Image.open(overlay_path) as logo:mark=logo.convert('RGBA');mark=mark.crop(mark.getchannel('A').getbbox())
   background=em.image_crop_frame(entry['source'],entry['geometry'])
   crop=entry['geometry']['crop_box_pixels'];sx=background.width/(crop[2]-crop[0]);sy=background.height/(crop[3]-crop[1])
   # Actual protected arrangement includes observed packaging and support, not guessed boxes.
   exclusions=[]
   for key in ['subject_box','protected_box']:
    b=measured[key];exclusions.append([(b[0]-crop[0])*sx,(b[1]-crop[1])*sy,(b[2]-crop[0])*sx,(b[3]-crop[1])*sy])
   ink_pixels=[p[:3] for p in mark.getdata() if p[3]>=128]
   if not ink_pixels:raise ValueError('Logo has no substantial ink')
   colors=set(ink_pixels)
   if not (colors=={(0,0,0)} or colors=={(255,255,255)}):raise ValueError('Authentic logo overlay must use plain black or white ink')
   color='#000000' if (0,0,0) in colors else '#ffffff'
   selected,receipt=select_photo_logo(background,mark,profile,anchor='auto',color=color,exclusion_boxes=exclusions,preserve_exact_size=True)
   op=directory/(profile+'-overlay.png');selected.save(op)
   rp=directory/(profile+'-logo-selection.json');rp.write_text(json.dumps(receipt,indent=2)+'\n')
   write_slot_review(background,mark,profile,receipt,directory/(profile+'-six-slots.jpg'))
   item['overlays'][profile]={'path':str(op),'spacing':receipt}
  sp.write_text(json.dumps(spec,indent=2)+'\n');plan=em.build_plan(sp)
  for e in plan['exports']:e['logo_placement']=item['overlays'][e['profile']]['spacing'];e['measurement_report']=measured['measurement_report'];e['source_authority']=source_authority
  em.execute(plan)
  newmanifest=json.loads((directory/'new/manifest.json').read_text())
  combined=copy.deepcopy(newmanifest);combined['output_dir']=str(directory);combined['exports']=[]
  for a in prior:
   e=exact_prior_entry(ROOT,a)
   if em.sha(ROOT/a['path'])!=a['sha256'] or a['sha256']!=e['output_sha256']:raise ValueError('Prior export bytes differ')
   e['filename']=str(ROOT/a['path']);e['preserved_export_manifest']={'path':template['export_manifest'],'sha256':template['export_manifest_sha256']}
   combined['exports'].append(e);patch['preserved_existing_bytes'].append({'id':a['id'],'path':a['path'],'sha256':a['sha256']})
  for e in newmanifest['exports']:
   e=copy.deepcopy(e);e['filename']=str(directory/'new'/e['filename']);combined['exports'].append(e)
  combined['exports'].sort(key=lambda e:profiles.index(e['profile']));combined['complete_profiles']=profiles
  mp=directory/'manifest.json';mp.write_text(json.dumps(combined,indent=2)+'\n');mh=em.sha(mp)
  for a in prior:
   a=copy.deepcopy(a);a['export_manifest']=str(mp.relative_to(ROOT));a['export_manifest_sha256']=mh
   a.pop('ordinary_photo_missing_receipt',None);a.pop('ordinary_photo_missing_receipt_sha256',None)
   patch['replace_assets_by_id'][a['id']]=a
   patch['delete_fields_by_id'][a['id']]=['ordinary_photo_missing_receipt','ordinary_photo_missing_receipt_sha256']
  for e in newmanifest['exports']:
   a=copy.deepcopy(template);profile=e['profile'];path=directory/'new'/e['filename']
   a.update(id=id_by_profile[profile],path=str(path.relative_to(ROOT)),sha256=e['output_sha256'],export_profile=profile,production_candidate=False,format_variant=True,export_manifest=str(mp.relative_to(ROOT)),export_manifest_sha256=mh)
   a.pop('ordinary_photo_missing_receipt',None);a.pop('ordinary_photo_missing_receipt_sha256',None)
   for k in ['review','delivery','file','delivery_naming_history']:a.pop(k,None)
   a['qa']={'status':'pending','sha256':a['sha256'],'known_defects':['Independent native/mobile QA pending; measured geometry and logo screen advisories retained in export manifest.']}
   patch['append_assets'].append(a);patch['new_outputs'].append({'id':a['id'],'path':a['path'],'sha256':a['sha256'],'geometry_advisory':e['geometry'].get('subject_crop_advisory'),'logo_screen_status':e['logo_placement']['status']})
 (out/'review.patch.json').write_text(json.dumps(patch,indent=2)+'\n')
 print(json.dumps(patch['new_outputs'],indent=2))
if __name__=='__main__':main()

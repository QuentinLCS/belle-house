"""Deterministic existing-source video exports with explicit first-try advisories.
No generation, visual QA, state mutation or delivery. Existing strict renderers stay strict.
"""
import argparse,hashlib,json,math,sqlite3,subprocess,sys
from datetime import datetime,timezone
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'scripts'))
from export_media import probe
from compose_video_ending import compose
from production_scope import load_effective
REVISION='first-try-video-exports-r1'
SIZES={'story':[720,1280],'feed':[720,960],'feed-4x5':[720,900],'square':[720,720]}
def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def save(p,d):Path(p).write_text(json.dumps(d,indent=2)+'\n')
def require(ok,message):
 if not ok:raise ValueError('First-try video export: '+message)
def crop_geometry(size,target,subject=None):
 """Largest even genuine source crop; measured subject is focal only, never protected."""
 sw,sh=size;tw,th=target;require(all(type(v) is int and v>0 and v%2==0 for v in size+target),'even positive geometry required')
 # These standard native video profiles need no upscale; keep their exact ratio.
 require(sw>=tw and sh>=th,'source cannot supply exact native target')
 scale=min(sw/tw,sh/th);cw=int(tw*scale)//2*2;ch=int(th*scale)//2*2
 require(abs(cw/ch-tw/th)<.00001,'native crop ratio differs')
 center=[sw/2,sh/2]
 if subject is not None:
  require(len(subject)==4 and all(type(v) in (int,float) and math.isfinite(v) for v in subject) and 0<=subject[0]<subject[2]<=sw and 0<=subject[1]<subject[3]<=sh,'real recorded focal bounds invalid')
  center=[(subject[0]+subject[2])/2,(subject[1]+subject[3])/2]
 x=min(max(0,round((center[0]-cw/2)/2)*2),sw-cw);y=min(max(0,round((center[1]-ch/2)/2)*2),sh-ch)
 box=[x,y,x+cw,y+ch]
 loss=None if subject is None else dict(zip(['left','top','right','bottom'],[max(0,x-subject[0]),max(0,y-subject[1]),max(0,subject[2]-box[2]),max(0,subject[3]-box[3])]))
 return {'fit':'crop','crop_box_pixels':box,'native_content_size':[cw,ch],'scaled_content_size':target,'output_size':target,'offset':[0,0],'upscaled':False,'primary_containment':'known_advisory_or_unreviewed','recorded_subject_bounds_focal_only':subject,'measured_subject_edge_loss_pixels':loss,'protection_basis':'No protected bounds fabricated. Existing measured subject guides genuine in-source focal crop only; no containment or visual pass claimed.'}
def render(manifest_path,expected_hash):
 manifest_path=Path(manifest_path).resolve();require(sha(manifest_path)==expected_hash,'target manifest changed');spec=json.loads(manifest_path.read_text());targets=spec['targets'];require(len(targets)==6 and spec.get('revision')=='existing-native-six-video-targets-r1','exact reviewed six-target manifest required')
 scope,_=load_effective(ROOT);require(scope is not None,'readable current scope required');eligible={j['id'] for j in scope['ordinary']};groups={};ids=set()
 c=sqlite3.connect(f'file:{ROOT}/data/state/dashboard.sqlite3?mode=ro',uri=True)
 try:
  # Preflight ALL targets before creating directories or encoding any file.
  for t in targets:
   job=t['job'];profile=t['profile'];require(job in eligible and profile in SIZES and t['native_target_size']==SIZES[profile],'current job/native standard profile differs');require((job,profile) not in ids,'duplicate target slot');ids.add((job,profile))
   current=c.execute('select t.status from desktop_slots s join desktop_transfers t on s.transfer_id=t.id where s.job=? and s.slot=?',(job,'video:'+profile)).fetchone();require(not current or current[0]!='cloud_verified','existing cloud format must stay untouched')
   review=json.loads((ROOT/'data/state/reviews'/f'{job}.json').read_text());require(review['story_plan']['format']=='short','current short allocation differs')
   source=(ROOT/t['source']['path']).resolve();binding=(ROOT/t['source_binding']['path']).resolve();target=(ROOT/t['target_path']).resolve();clean=(ROOT/t['clean_crop_target']).resolve();require(source.is_relative_to(ROOT) and source.is_file() and sha(source)==t['source']['sha256'],'native source changed');require(sha(binding)==t['source_binding']['sha256'],'binding changed');b=json.loads(binding.read_text());require(b['job']==job and b['master']=={'path':t['source']['path'],'sha256':t['source']['sha256'],'native_info':t['source_native_info']} and b['task_id']==t['provider_task_id'],'exact source binding differs')
   qa_path=(ROOT/t['source_qa']['path']).resolve();require(sha(qa_path)==t['source_qa']['sha256'],'recorded source QA changed');q=json.loads(qa_path.read_text());require(q['master']['sha256']==t['source']['sha256'] and q['measured_bounds']==t['source_measured_bounds'] and q['critical_findings']==t['recorded_defects'],'real bounds/recorded defects differ')
   expected_base=ROOT/'outputs/next-week-20261009'/job/'video-firsttry-advisory-r1';require(target.parent==expected_base/'branded-ending' and clean.parent==expected_base/'clean-crops' and target.name==clean.name=='video-'+profile+'.mp4','output scope differs');require(not expected_base.exists(),'output revision already exists; reconcile, never repeat')
   require(sha(ROOT/t['logo']['path'])==t['logo']['sha256'],'supplied logo changed')
   meta=probe(source);require(meta==t['source_native_info'],'actual native stream metadata changed');geometry=crop_geometry(meta['size'],SIZES[profile],q['measured_bounds']['subject_box'])
   groups.setdefault(job,[]).append((t,source,clean,target,meta,geometry))
 finally:c.close()
 output=[]
 for job,plans in groups.items():
  base=plans[0][2].parent.parent;base.mkdir(parents=True);clean_dir=base/'clean-crops';clean_dir.mkdir();clean_entries=[]
  for t,source,clean,target,meta,g in plans:
   x,y,r,b=g['crop_box_pixels'];tw,th=g['output_size'];vf=f'crop={r-x}:{b-y}:{x}:{y}'
   if [r-x,b-y]!=[tw,th]:vf+=f',scale={tw}:{th}'
   command=['ffmpeg','-v','error','-nostdin','-n','-i',str(source),'-vf',vf,'-map','0:v:0','-map','0:a:0?','-c:v','libx264','-preset','medium','-crf','18','-pix_fmt','yuv420p','-r','24','-c:a','copy','-movflags','+faststart',str(clean)]
   subprocess.run(command,check=True);actual=probe(clean);require(actual['size']==SIZES[t['profile']] and actual['audio']==meta['audio'] and abs(actual['duration']-meta['duration'])<.05,'technical clean stream metadata differs')
   clean_entries.append({'asset_id':t['asset_id'],'job':job,'profile':t['profile'],'source':str(source),'source_sha256':t['source']['sha256'],'source_info':meta,'geometry':g,'filename':clean.name,'output_sha256':sha(clean),'output_info':actual,'first_try_advisory_revision':REVISION,'known_defects':t['recorded_defects'],'recorded_advisories':t['recorded_advisories'],'approved_for_delivery':False,'quality_pass_claimed':False})
  clean_manifest=clean_dir/'manifest.json';save(clean_manifest,{'revision':REVISION,'exports':clean_entries,'new_model_calls':0,'visual_qa_repeated':False})
  ending=plans[0][0]['ending'];require(all(t['ending']==ending and t['logo']==plans[0][0]['logo'] for t,*_ in plans),'one exact existing ending recipe required per job')
  compose(clean_manifest,base/'branded-ending',ending['name'],ending['brand'],ROOT/plans[0][0]['logo']['path'],background=ending['background'],hold=ending['hold'],transition=ending['transition'],extend=ending['extend'],video_format='short')
  finished=json.loads((base/'branded-ending/manifest.json').read_text())
  for entry in finished['exports']:
   t=next(t for t,*_ in plans if t['profile']==entry['profile']);path=ROOT/t['target_path'];meta=probe(path);require(sha(path)==entry['output_sha256'] and meta['size']==SIZES[t['profile']] and meta['audio'] is True and abs(meta['duration']-t['expected_total_duration_seconds'])<.05,'technical final metadata differs')
   output.append({'job':job,'asset_id':t['asset_id'],'role':'video','slot':'video:'+t['profile'],'export_profile':t['profile'],'path':t['target_path'],'sha256':sha(path),'bytes':path.stat().st_size,'dimensions':meta['size'],'duration_seconds':meta['duration'],'audio':meta['audio'],'source':t['source'],'source_binding':t['source_binding'],'provider_task_id':t['provider_task_id'],'source_native_info':t['source_native_info'],'source_qa':t['source_qa'],'geometry':entry['geometry'],'ending':entry['ending'],'ending_manifest':{'path':str((base/'branded-ending/manifest.json').relative_to(ROOT)),'sha256':sha(base/'branded-ending/manifest.json')},'clean_export_manifest':{'path':str(clean_manifest.relative_to(ROOT)),'sha256':sha(clean_manifest)},'known_defects':t['recorded_defects'],'recorded_advisories':t['recorded_advisories'],'primary_containment':'known_advisory_or_unreviewed','quality_pass_claimed':False,'visual_qa_repeated':False,'new_model_calls':0})
  save(base/'first-try-byte-manifest.json',{'revision':REVISION,'exports':[e for e in output if e['job']==job],'source_target_manifest':{'path':str(manifest_path),'sha256':expected_hash},'renderer':{'path':'scripts/first_try_video_exports.py','sha256':sha(__file__)},'compose_video_ending':{'path':'scripts/compose_video_ending.py','sha256':sha(ROOT/'scripts/compose_video_ending.py')},'new_model_calls':0,'technical_only':True,'no_quality_pass_claim':True})
 receipt={'revision':REVISION,'completed_at':datetime.now(timezone.utc).isoformat(),'source_target_manifest':{'path':str(manifest_path),'sha256':expected_hash},'exports':output,'new_model_calls':0,'visual_qa_repeated':False,'technical_only':True,'source_speed':'unchanged; normal deterministic identity ending/audio fade/silent extension','no_automatic_retry':True}
 save(manifest_path.parent/'video-six-final-byte-manifest.json',receipt);return receipt
if __name__=='__main__':
 ap=argparse.ArgumentParser(description=__doc__);ap.add_argument('manifest',type=Path);ap.add_argument('--manifest-sha256',required=True);args=ap.parse_args();result=render(args.manifest,args.manifest_sha256);print(json.dumps({'revision':REVISION,'exports':len(result['exports']),'new_model_calls':0}))

"""Exact root-enrolled schedule source succession for two executed bound originals (r1) and five retained
allowlisted studio_fifth masters (r2); delivery compatibility only."""
import hashlib
import json
from pathlib import Path

REVISION='schedule-source-succession-r1'
POLICY='delivery-compatibility-only-no-preflight-or-retry'
PREDECESSOR={'source_file_id':'1K8D0ueQWN1WY_ZV1ZSI1z_Q7DEeyhwSk','source_tab':'Posting Schedule','sha256':'c1bd94f9589d51ac5f656a26f901b7cc714c143877fed56d358ea34bc341efa5'}
SUCCESSOR={'source_file_id':'1UdXglbEYSvwaWBtGNWxq43bkP6d4CY_N','source_tab':'Posting Schedule Sep+Oct 26','sha256':'77219b88c1a2c7ca61c88cabaa8360d42b0eb0493716cc48afc74ec149973581'}
# Root-reviewed executed repetition-fix extras only; no general succession fallback.
GENERATIONS={'2172c40032d2edff0558e9253afe2945b1cb420df70e21fe59d0f405f628703a':{'job':'2026-10-17-morning','role':'extra','request_id':'img-2026-10-17-morning-extra-210b3d8c39a1','request_sha256':'7418450d74abdc821c207800bf2752495504c39c8989fc08c22eed632efa27f4','contract_sha256':'4adb8e1b3998f4cdfd5c2176835dafd87efd0c5a05015bb1926856b6e4e67990','binding_sha256':'ca701e5e676c29076ade761579f9b70fb35bcdc3ef0a75121fb2c14eaa9e2dbc','master_sha256':'2172c40032d2edff0558e9253afe2945b1cb420df70e21fe59d0f405f628703a','rows':(87,88)},
 '55ff2b22603b5da1e5e672c25a2c7adeb4242e972d79e67c63071a76eccca820':{'job':'2026-10-18-evening','role':'extra','request_id':'img-2026-10-18-evening-extra-bc7268b304b7','request_sha256':'3d8792b4c79a0b51fe13248b3ce6513a2f99119f2f419209ded9bf49659c5581','contract_sha256':'c4821c116305c90af50b79d46346039c96c68cb9fb1662082b0dcbf8c36096a9','binding_sha256':'51b30d11ad2cc4874d78e1dd2c94e59545f784b2e5e8e7740fe75b0cea76ffae','master_sha256':'55ff2b22603b5da1e5e672c25a2c7adeb4242e972d79e67c63071a76eccca820','rows':(93,94)}}
_parsed={}

def require(ok,message):
    if not ok:raise ValueError('Schedule source succession: '+message)

def _pinned(root,d,sha):
    require(isinstance(d,dict) and set(d)=={'path','sha256'} and d['sha256']==sha,'workbook pin differs')
    p=root/d['path'];require(not p.is_symlink() and p.resolve().is_relative_to(root) and p.is_file(),'workbook missing or outside project')
    require(hashlib.sha256(p.read_bytes()).hexdigest()==sha,'workbook bytes changed');return p.resolve()

def _scoped_row(path,cfg,ident,job,day):
    key=(ident['sha256'],ident['source_tab'],day)
    if key not in _parsed:
        from read_schedule import read_schedule
        _parsed[key]=read_schedule(path,{**cfg,'source_file_id':ident['source_file_id'],'source_tab':ident['source_tab']},posting_dates={day},excluded_graphic_tasks={'Simon'},excluded_production_modes={'real_original_footage'})
    live=_parsed[key];require(live['source_sha256']==ident['sha256'],'scoped parse bytes differ')
    hits=[x for x in live['jobs'] if x['id']==job];require(len(hits)==1,'scoped row missing or ambiguous')
    values=[v for v in (live.get('delivery_header_projection') or {}).get('assignment_values',[]) if v['source_row']==hits[0]['source_row']]
    require(len(values)==1,'scoped assignment missing');return hits[0],values[0]['raw_assignment']

def verify(store,j,cfg,chain):
    root=Path(store.root).resolve();contract=chain['contract'];evidence=j['evidence']
    spec=GENERATIONS.get(chain['master_sha256']);generation={k:chain[k] for k in ('job','role','request_id','request_sha256','contract_sha256','binding_sha256','master_sha256')}
    require(spec is not None and {k:spec[k] for k in generation}==generation and j['id']==chain['job'],'outside exact reviewed succession')
    require('source_binding' not in contract and isinstance(contract.get('source_schedule_binding'),dict),'exactly one historical schedule binding required')
    descriptor=(evidence.get('current_schedule_successions') or {}).get(chain['master_sha256'])
    require(isinstance(descriptor,dict) and set(descriptor)=={'path','sha256'},'explicit root enrollment missing')
    p=root/descriptor['path'];require(not p.is_symlink() and p.resolve().is_relative_to(root) and p.is_file(),'proof missing or outside project')
    require(hashlib.sha256(p.read_bytes()).hexdigest()==descriptor['sha256'],'proof bytes changed');proof=json.loads(p.read_text())
    require(set(proof)=={'revision','generation','predecessor','successor','authorization'} and proof['revision']==REVISION and proof['generation']==generation,'unsupported proof or changed generation')
    old,new=proof['predecessor'],proof['successor'];ob,nb=old.get('binding'),new.get('binding')
    require(set(old)==set(new)=={'source_file_id','source_tab','workbook','binding','raw_assignment'} and all(side[k]==ident[k] for side,ident in ((old,PREDECESSOR),(new,SUCCESSOR)) for k in ('source_file_id','source_tab')),'source identity differs')
    require(ob==contract['source_schedule_binding'] and ob.get('source_file_id')==PREDECESSOR['source_file_id'] and ob.get('source_sha256')==ob.get('workbook_sha256')==PREDECESSOR['sha256'],'historical binding differs')
    require(isinstance(nb,dict) and set(nb)=={'job','source_row','brief_revision','source_sha256','source_file_id'} and nb['source_file_id']==SUCCESSOR['source_file_id'] and nb['source_sha256']==SUCCESSOR['sha256'],'successor binding differs')
    require((ob['source_row'],nb['source_row'])==spec['rows'] and ob['job']==nb['job']==j['id'] and ob['brief_revision']==nb['brief_revision'],'row/brief succession differs')
    seen=[]
    for side,ident in ((old,PREDECESSOR),(new,SUCCESSOR)):
        row,assignment=_scoped_row(_pinned(root,side['workbook'],ident['sha256']),cfg,ident,j['id'],j['date'])
        require(row['source_row']==side['binding']['source_row'] and row['brief_revision']==side['binding']['brief_revision'] and assignment==side['raw_assignment'] and str(assignment).strip()=='Quentin','scoped parser output differs')
        seen.append({k:row[k] for k in ('id','date','slot','product','brief_revision')})
    require(seen[0]==seen[1] and all(seen[1][k]==j.get(k) for k in ('date','slot','product','brief_revision')),'date/slot/product/brief changed')
    require(nb==evidence.get('source_binding') and all(nb[k]==j.get(k) for k in ('source_row','brief_revision','source_sha256')),'current reviewed/queue binding differs')
    require(cfg.get('source_file_id')==SUCCESSOR['source_file_id'] and cfg.get('source_tab')==SUCCESSOR['source_tab'],'current config source differs')
    sa=j.get('source_assignment') or {};require(sa.get('source_row')==nb['source_row'] and sa.get('raw_assignment')==new['raw_assignment'],'current assignment differs')
    auth=proof['authorization'];require(isinstance(auth,dict) and set(auth)=={'basis','policy'} and isinstance(auth['basis'],str) and bool(auth['basis'].strip()) and auth['policy']==POLICY,'succession authority missing')
    return nb,descriptor

# r2: exact allowlisted single-master successions across one whitelisted header change; r1 above is unchanged.
REVISION_R2='schedule-source-succession-r2'
R2_PREDECESSOR={'source_file_id':'1K8D0ueQWN1WY_ZV1ZSI1z_Q7DEeyhwSk','source_tab':'Posting Schedule','sha256':'2751f89c6c14a764b687a014dc6299e8861570a6e553581b20189a8900c7acc3'}
SHARED_FIELDS=('Date','Day','Post Slot','Product / Topic','Content Type','Marketer Action','Graphic Designer Task','Boost?','Post Time','Primary Goal','Status')
GENERATION_KEYS=('job','role','request_id','request_sha256','contract_sha256','binding_sha256','master_sha256')
SNAPSHOT_KEYS=('id','source_row','date','slot','product','brief_revision','source')
ADVISORY_R2='Retained existing first-try studio_fifth: its pale warm-neutral daytime studio does not fulfil the unchanged Halloween evening or gifting angle. Advisory known defect under r113; not a creative pass and not retry permission.'
R2_GENERATIONS={'722a51a54231bd6f8a4a34b81f84b4ef932728f2559c6fc25b139cfdc5b78f3a':{'job':'2026-10-19-morning','role':'studio_fifth','request_id':'img-2026-10-19-morning-studio_fifth-4e5a31dd0083','request_sha256':'235273f3ea7942b31ad888b8c84983a6288230f994169484e53eeabd14cbaa25','contract_sha256':'0826767b6f702a08fd42649cccd4beb48ff88f72bfe73d4048bac41a4e31f2da','binding_sha256':'ca6520a58c5c69b785a097cd30aef3cc0826311fd6b03eafd0cf08acea4ba1c1','master_sha256':'722a51a54231bd6f8a4a34b81f84b4ef932728f2559c6fc25b139cfdc5b78f3a',
 'rows':(92,95),'briefs':('d11797a89699b638969db18759b2fc1729f532810b753bbc0fe72c087eb82d10','1dc69a0efbdc177ef2079e59746e97260af68183e790e26c2a06ac4308589e2f'),
 'removed_fields':('Notes','VND Price(s)','5% Promo Price(s)'),'added_raw_headers':('Graphic Task ',),
 'scheduled_product':'Kayali Déjà Vu White Flower | 57 (100 ml)','legacy_product':'KAYALI Déjà Vu White Flower | 57 100 ml',
 'product_intake':{'path':'outputs/fifth-studio-r80/future-intake/allowlisted-r2/2026-10-19-morning-intake-r2.json','sha256':'84adf744b38f4b8f61544489f2b9ba60ab1c75613f0973afb01e2b9021edbe70'},
 'product_input_sha256':'1dae20b2947edbbbe52c87418b7ed7564c1187b3d3b257e43d6f1ccf8c9e2a63','advisory':ADVISORY_R2,
 'contract_path':'outputs/fifth-studio-r80/2026-10-19-morning/scene-contracts/studio-fifth-contract-r1.json'}}
# Root-reviewed retained current studio_fifth masters under the same whitelisted header delta; exact pins only.
ADVISORY_R2_RETAINED='Retained existing first-try studio_fifth under current source. Historical QA and actual framing/palette/support limitations remain advisory. No visual-quality pass or additional generation attempt is claimed.'
ADVISORY_R2_UTOPIA='Retained existing first-try studio_fifth under current source; recorded advisory defects support_plate_clipped_at_master_top and mobile_bottle_label_low_contrast remain. No visual-quality pass or additional generation attempt is claimed.'
def _retained(job,request_id,request_sha,contract_sha,binding_sha,master,rows,briefs,scheduled,legacy,intake_sha,input_sha,contract,advisory=ADVISORY_R2_RETAINED):
    return master,{'job':job,'role':'studio_fifth','request_id':request_id,'request_sha256':request_sha,'contract_sha256':contract_sha,'binding_sha256':binding_sha,'master_sha256':master,
        'rows':rows,'briefs':briefs,'removed_fields':('Notes','VND Price(s)','5% Promo Price(s)'),'added_raw_headers':('Graphic Task ',),
        'scheduled_product':scheduled,'legacy_product':legacy,
        'product_intake':{'path':'outputs/fifth-studio-r80/future-intake/allowlisted-r2/'+job+'-intake-r2.json','sha256':intake_sha},
        'product_input_sha256':input_sha,'advisory':advisory,'contract_path':'outputs/fifth-studio-r80/'+job+'/scene-contracts/'+contract}
R2_GENERATIONS.update(dict((
 _retained('2026-10-19-evening','img-2026-10-19-evening-studio_fifth-5b1039276b43','4c96c035fc223ed6c750d7f7dfa2703701eb9814803a49518d457077770677f5','8af2161f82b02e057f2bbfe0be018f16370338804e57ddceffc3d29f926a05ff','6776c56ee50c39880c2a77cb0982676bec41a237cc3a1d495fe66f423697ac41','5301353b8ceb482cab5d200a8b138b4574c68d2dc9c0c12aaf05dd31488a0672',
  (94,98),('a881503b3916f076f26d85caeb5e4dcbba09d34854e8600709d497b2b5f74874','e1a80a64954230734be2d6780dab1e0f54dd90e66ca09ea1443f48224dc5df2e'),'Kayali Eden Juicy Apple | 01 (100 ml)','KAYALI Eden Juicy Apple | 01 100 ml',
  '223e92c6cacac6ce99768352859a342e6d324aeba0f4862fd3ac7f0828a7ffc6','4d32094cdd7f31fb16d0ce53781bd4ff0e68221fb56dc4831ca463f824393afc','studio-fifth-contract-r2.json'),
 _retained('2026-10-20-morning','img-2026-10-20-morning-studio_fifth-b9b4d5df142c','25471f9532aa03841e829b6c8441dd61fca8dc3e2c2323d3f08351cfa6fbd955','a92dea52c1b4024a7633a01fe256f91480284ae101cb6c4fec4be0a2492ad8c8','bddb24088b55e940df2bf17879ef2b8263ca07459f57e8a4f7ea19d88436eb1b','75007e02ae7b6dc33ce04bf49a5ad5cab7e2d051baa2570734e873357ca52e79',
  (95,99),('7f860ca9412a97ace580e5e67103c513659ddc3a6b751446bf04d28cc33c6e49','074ab5dd1054b7d8177ed9efb790acf51b21b2ef54ac4542c20e942b989e829c'),'Kayali Eden Sparkling Lychee | 39 (100 ml)','KAYALI Eden Sparkling Lychee | 39 100 ml',
  '8efe446780da7ae6992bc24a49407a8ac545d3c0a561a6a47ea2a2b2bd54971e','8cdf28e8d9fddcf503b798899478f1ccd8619bcf83d18548ec643db09aa97119','studio-fifth-contract-r2.json'),
 _retained('2026-10-20-evening','img-2026-10-20-evening-studio_fifth-c6018c965cd9','fd1cdcbe03e3129afc65a6b38726c95e3a95569b9e09448642db96f35f7adb72','a0e56db026dbfde99553df94e0fe96d0dde3d7d43520a7f1258413d56a5fcff3','3be9e9c5d5264a8eb08dc7a75f7803f68be3b7359137e071473fdc168e5a1421','c32f99803fbb1b76b1b6d62d83b8cc3d8be3bd3cbfb746f2a39edb495949b15a',
  (98,102),('f9c90945471cb779df9b5a5ab3f4af26c527e48686359542a2eab3fd56ca4a9c','0b91c94742c80dd27ad131389064ed4bb6a977645a0f15d646db213b051aebce'),'Kayali Eden Plush Pear|23 (100 ml)','KAYALI Eden Plush Pear | 23 100 ml',
  'f23060b4d7af7b7808e9c94b2100a745acf8b33af441208c0e197f3adac330bf','48c2b6802868f860b4c607af47489a45ff10e648288487368970c56869e35cb7','studio-fifth-contract-r1.json'),
 _retained('2026-10-21-morning','img-2026-10-21-morning-studio_fifth-e3e8b7e020e1','4fe7a9205ca76544f6bea25c4e267345443e25c8999c7daded6cb03dc32d5633','07f2bee816e8796fcd36c5a9f78606096651c71fdf7a4b917347ed5c7ae2811a','bb89f5c92010cf92768a8207d01bdb9c8ad4fb9b087a84e81ea5a1ee7b2ffe28','56ae1ba67f7a5d2f7d041d9358897262dba13eec4180abf9098b4002ae792edc',
  (99,103),('707b0212b9dd13b86c3cbbd77008c899d0b7957c6c28eab4fc789cf75318c6a2','eea53e3ab1115ebe984e501d8f55400a2d882931f27f973432a210a0c36b2d85'),'Kayali Utopia Vanilla Coco | 21 (100 ml)','KAYALI Utopia Vanilla Coco | 21 100 ml',
  'deff54d717929101283aabe307e9250f68a3ad14ede50862215c40ede9127c5d','e65aa2da7fd71715b489f422bf2c59829d8a18f542f79f6688c555669d789617','studio-fifth-contract-r1.json',ADVISORY_R2_UTOPIA))))

def _norm_product(text):
    import re
    return re.sub(r'(\d) ?ml\b',r'\1 ml',' '.join(str(text or '').casefold().split()))

def _raw_cells(path,tab,row):
    """Header-to-cell map of one raw sheet row (headers on row 4), read without macros."""
    import openpyxl
    from itertools import zip_longest
    from read_schedule import normalize
    wb=openpyxl.load_workbook(path,read_only=True,data_only=True,keep_links=False)
    try:rows=list(wb[tab].iter_rows(min_row=4,max_row=row,values_only=True))
    finally:wb.close()
    require(len(rows)==row-3,'raw row missing')
    out={}
    for h,v in zip_longest(rows[0],rows[-1]):
        if h is None:require(v is None,'raw value under a missing header');continue
        require(h not in out,'duplicate raw header');out[h]=normalize(v)
    return out

def _scoped_r2(path,cfg,ident,job,day):
    key=(ident['sha256'],ident['source_tab'],day)
    if key not in _parsed:
        from read_schedule import read_schedule
        _parsed[key]=read_schedule(path,{**cfg,'source_file_id':ident['source_file_id'],'source_tab':ident['source_tab']},posting_dates={day},excluded_graphic_tasks={'Simon'},excluded_production_modes={'real_original_footage'})
    live=_parsed[key];require(live['source_sha256']==ident['sha256'],'scoped parse bytes differ')
    hits=[x for x in live['jobs'] if x['id']==job];require(len(hits)==1,'scoped row missing or ambiguous')
    projection=live.get('delivery_header_projection')
    if projection is None:return hits[0],None,None
    values=[v for v in projection.get('assignment_values',[]) if v['source_row']==hits[0]['source_row']]
    require(len(values)==1,'scoped assignment missing');return hits[0],values[0]['raw_assignment'],projection['raw_header']

def _pinned_file(root,d,message):
    """Bytes of a project-relative regular file whose every component under root is a real directory/file
    (no absolute path, '..' or symlink anywhere, including in-root ancestors) and whose hash matches."""
    require(isinstance(d,dict) and set(d)>={'path','sha256'} and isinstance(d['path'],str) and d['path'],message)
    rel=Path(d['path']);require(not rel.is_absolute() and '..' not in rel.parts,message)
    p=root
    for part in rel.parts:p=p/part;require(not p.is_symlink(),message)
    require(p.resolve()==p and p.is_file(),message)
    data=p.read_bytes();require(hashlib.sha256(data).hexdigest()==d['sha256'],message)
    return data

REVIEW_LINK_KEYS=('source_url','creator','edition')
# A closed box photographed with its bottle is typed truthfully; both pass only the same exact closed review.
CLOSED_BOX_OBJECTS=('packaging','bottle_and_packaging')

def _view_review(review,v,intake,j,message):
    """The single closed_reference_reviews entry for exactly this view's bytes, passed for this product."""
    require(isinstance(review,dict) and review.get('job')==j['id'] and review.get('outcome')=='pass' and review.get('independent_review') is True,message+': appended view not independently passed')
    entries=[e for e in review.get('closed_reference_reviews') or [] if isinstance(e,dict) and e.get('reference')=={'path':v['path'],'sha256':v['sha256']}]
    require(len(entries)==1,message+': review does not cover this exact view')
    e=entries[0]
    require(e.get('outcome')=='pass' and e.get('independent_review') is True and e.get('packaging_state')=='closed_assembled' and e.get('actual_reference_inspected') is True and e.get('closure_inferred_from_split') is False,message+': view review not an inspected closed pass')
    require(all(isinstance(intake.get(k),str) and e.get(r)==intake[k] for r,k in (('product','product_name'),('concentration','concentration'),('size','size'))) and e.get('set_product')==' '.join(intake[k] for k in ('product_name','concentration','size')),message+': view review identity differs from verified intake')
    require(all(isinstance(v.get(k),str) and v[k].strip() and e.get(k)==v[k] for k in REVIEW_LINK_KEYS),message+': view review provenance differs')

def _verify_additive_references(root,current,intake_refs,intake,j):
    """Current references equal the pinned intake, or extend it only by appended, independently reviewed
    closed-box packaging views and appended missing-view notes. Original views, identity, materials and
    supported shots stay byte-identical; nothing is removed, reordered or resolved."""
    if current==intake_refs:return
    differ='current bottle references differ from verified intake'
    require(isinstance(current,dict) and isinstance(intake_refs,dict) and set(current)==set(intake_refs),differ)
    require(all(current[k]==intake_refs[k] for k in current if k not in ('views','missing_views')),differ)
    ov,cv=intake_refs.get('views') or [],current.get('views')
    om,cm=intake_refs.get('missing_views') or [],current.get('missing_views')
    require(isinstance(cv,list) and cv[:len(ov)]==ov and isinstance(cm,list) and cm[:len(om)]==om,differ+': original views changed')
    ids={v.get('id') for v in ov};hashes={v.get('sha256') for v in ov}
    for v in cv[len(ov):]:
        require(isinstance(v,dict) and v.get('object') in CLOSED_BOX_OBJECTS and v.get('packaging_state')=='closed_assembled' and v.get('use')=='reference_only_no_republication_permission' and v.get('size')==intake.get('size'),differ+': appended view is not exact closed packaging')
        require(isinstance(v.get('id'),str) and v['id'] not in ids and v.get('sha256') not in hashes,differ+': appended view duplicates a reference')
        ids.add(v['id']);hashes.add(v['sha256'])
        _pinned_file(root,v,differ+': appended view bytes differ')
        review=json.loads(_pinned_file(root,v.get('closed_reference_review'),differ+': appended view review missing'))
        _view_review(review,v,intake,j,differ)
    added=cm[len(om):]
    require(all(isinstance(m,str) and m.strip() for m in added) and len(set(cm))==len(cm),differ+': appended missing views invalid')

def _verify_identity_r2(root,spec,proof_identity,contract,evidence,j,ob):
    require(isinstance(proof_identity,dict) and set(proof_identity)=={'product_intake','product_name','concentration','size','legacy_contract_product','product_input_sha256'},'identity snapshot shape differs')
    pi=proof_identity['product_intake']
    require(isinstance(pi,dict) and set(pi)=={'path','sha256'} and pi['sha256']==spec['product_intake']['sha256'] and isinstance(pi['path'],str) and (root/pi['path']).resolve()==(root/spec['product_intake']['path']).resolve() and proof_identity['legacy_contract_product']==spec['legacy_product'] and proof_identity['product_input_sha256']==spec['product_input_sha256'],'identity pins differ')
    pb=contract.get('product_intake_binding');require(isinstance(pb,dict) and pb.get('sha256')==spec['product_intake']['sha256'] and isinstance(pb.get('path'),str),'contract product intake pin differs')
    require((root/pb['path']).resolve()==(root/spec['product_intake']['path']).resolve(),'contract product intake path differs')
    intake=json.loads(_pinned(root,spec['product_intake'],spec['product_intake']['sha256']).read_text())
    require(intake.get('job')==j['id'] and intake.get('source_binding')=={'source_row':ob['source_row'],'source_revision':ob['brief_revision'],'scheduled_product':spec['scheduled_product'],'source_file_id':R2_PREDECESSOR['source_file_id'],'source_sha256':R2_PREDECESSOR['sha256'],'source_tab':R2_PREDECESSOR['source_tab']},'product intake source differs')
    for k in ('product_name','concentration','size'):
        require(isinstance(intake.get(k),str) and intake[k].strip() and intake[k]==evidence.get(k)==proof_identity[k],'current '+k+' differs from verified intake')
    _verify_additive_references(root,evidence.get('bottle_references'),intake.get('bottle_references'),intake,j)
    inputs=[x for x in contract.get('product_inputs') or [] if x.get('model_input')]
    views=(intake.get('bottle_references') or {}).get('views') or []
    require(len(inputs)==1 and inputs[0].get('sha256')==spec['product_input_sha256'] and any(v.get('sha256')==spec['product_input_sha256'] and v.get('path')==intake.get('reference_path') for v in views),'product input pin differs')
    # The legacy contract string may omit only the concentration; nothing else about the identity may differ.
    require(contract.get('product')==spec['legacy_product'] and _norm_product(spec['legacy_product'])==_norm_product(intake['product_name']+' '+intake['size']),'legacy product string differs')

def verify_r2(store,j,cfg,chain):
    root=Path(store.root).resolve();contract=chain['contract'];evidence=j['evidence']
    spec=R2_GENERATIONS.get(chain['master_sha256']);generation={k:chain[k] for k in GENERATION_KEYS}
    require(spec is not None and {k:spec[k] for k in GENERATION_KEYS}==generation and j['id']==chain['job'],'outside exact reviewed r2 succession')
    require('source_binding' not in contract and isinstance(contract.get('source_schedule_binding'),dict),'exactly one historical schedule binding required')
    descriptor=(evidence.get('current_schedule_successions') or {}).get(chain['master_sha256'])
    require(isinstance(descriptor,dict) and set(descriptor)=={'path','sha256'},'explicit root enrollment missing')
    p=root/descriptor['path'];require(not p.is_symlink() and p.resolve().is_relative_to(root) and p.is_file(),'proof missing or outside project')
    require(hashlib.sha256(p.read_bytes()).hexdigest()==descriptor['sha256'],'proof bytes changed');proof=json.loads(p.read_text())
    require(set(proof)=={'revision','generation','predecessor','successor','identity','delta','creative_advisory','authorization'} and proof['revision']==REVISION_R2 and proof['generation']==generation,'unsupported proof or changed generation')
    old,new=proof['predecessor'],proof['successor'];ob,nb=old.get('binding'),new.get('binding')
    require(set(old)==set(new)=={'source_file_id','source_tab','workbook','binding','raw_assignment','row_snapshot','raw_cells'} and all(side[k]==ident[k] for side,ident in ((old,R2_PREDECESSOR),(new,SUCCESSOR)) for k in ('source_file_id','source_tab')),'source identity differs')
    require(ob==contract['source_schedule_binding'] and set(ob)=={'job','brief_revision','source_row','scheduled_product','source_file_id','workbook_sha256'} and ob['source_file_id']==R2_PREDECESSOR['source_file_id'] and ob['workbook_sha256']==R2_PREDECESSOR['sha256'] and ob['scheduled_product']==spec['scheduled_product'],'historical binding differs')
    require(isinstance(nb,dict) and set(nb)=={'job','source_row','brief_revision','source_sha256','source_file_id'} and nb['source_file_id']==SUCCESSOR['source_file_id'] and nb['source_sha256']==SUCCESSOR['sha256'],'successor binding differs')
    require((ob['source_row'],nb['source_row'])==spec['rows'] and (ob['brief_revision'],nb['brief_revision'])==spec['briefs'] and ob['job']==nb['job']==j['id'],'row/brief succession differs')
    live=[]
    for side,ident in ((old,R2_PREDECESSOR),(new,SUCCESSOR)):
        path=_pinned(root,side['workbook'],ident['sha256']);row,assignment,header=_scoped_r2(path,cfg,ident,j['id'],j['date'])
        raw=_raw_cells(path,ident['source_tab'],row['source_row'])
        require({k:row[k] for k in SNAPSHOT_KEYS}==side['row_snapshot'] and raw==side['raw_cells'] and assignment==side['raw_assignment'] and row['source_row']==side['binding']['source_row'] and row['brief_revision']==side['binding']['brief_revision'],'scoped parser output differs from pinned snapshot')
        live.append((row,raw,assignment,header))
    (orow,oraw,oasg,ohdr),(nrow,nraw,nasg,nhdr)=live
    require(ohdr is None and oasg is None and not any(str(k).strip()=='Graphic Task' for k in oraw),'predecessor assignment must be absent (r90)')
    require(nhdr in spec['added_raw_headers'] and nasg==nraw.get(nhdr) and str(nasg).strip()=='Quentin','successor assignment differs')
    shared,removed,added=set(SHARED_FIELDS),set(spec['removed_fields']),set(spec['added_raw_headers'])
    require(set(oraw)==shared|removed and set(nraw)==shared|added,'raw header delta outside whitelist')
    require(set(orow['source'])==shared|removed and set(nrow['source'])==shared,'parsed field delta outside whitelist')
    require(all(oraw[k]==nraw[k]==orow['source'][k]==nrow['source'][k] for k in SHARED_FIELDS),'shared source field changed')
    require(proof['delta']=={'shared_fields':list(SHARED_FIELDS),'removed_fields':list(spec['removed_fields']),'added_raw_headers':list(spec['added_raw_headers'])},'declared delta differs')
    require(all(orow[k]==nrow[k] for k in ('id','date','slot','product')) and orow['product']==spec['scheduled_product'] and all(nrow[k]==j.get(k) for k in ('date','slot','product','brief_revision','source_row')),'date/slot/product/brief changed')
    require(nb==evidence.get('source_binding') and all(nb[k]==j.get(k) for k in ('source_row','brief_revision','source_sha256')),'current reviewed/queue binding differs')
    require(cfg.get('source_file_id')==SUCCESSOR['source_file_id'] and cfg.get('source_tab')==SUCCESSOR['source_tab'],'current config source differs')
    sa=j.get('source_assignment') or {};require(sa.get('source_row')==nb['source_row'] and sa.get('raw_assignment')==new['raw_assignment'],'current assignment differs')
    _verify_identity_r2(root,spec,proof['identity'],contract,evidence,j,ob)
    require(proof['creative_advisory']=={'decision':'retain_existing_first_try','known_defect':spec['advisory'],'quality_pass_claimed':False,'retry_authorized':False},'retained-source advisory differs')
    auth=proof['authorization'];require(isinstance(auth,dict) and set(auth)=={'basis','policy'} and isinstance(auth['basis'],str) and bool(auth['basis'].strip()) and auth['policy']==POLICY,'succession authority missing')
    return nb,descriptor,spec['advisory']

def propose_r2(root,cfg,master,predecessor,successor,basis):
    """Build (not write) the r2 proof from the live scoped parses of the pinned workbook copies."""
    root=Path(root).resolve();spec=R2_GENERATIONS[master];job=spec['job'];day=job[:10]
    sides={}
    for name,d,ident in (('predecessor',predecessor,R2_PREDECESSOR),('successor',successor,SUCCESSOR)):
        path=_pinned(root,d,ident['sha256']);row,assignment,_=_scoped_r2(path,cfg,ident,job,day)
        sides[name]={'source_file_id':ident['source_file_id'],'source_tab':ident['source_tab'],'workbook':d,'raw_assignment':assignment,'row_snapshot':{k:row[k] for k in SNAPSHOT_KEYS},'raw_cells':_raw_cells(path,ident['source_tab'],row['source_row'])}
    contract=json.loads(_pinned_file(root,{'path':spec['contract_path'],'sha256':spec['contract_sha256']},'contract bytes changed'))
    srow=sides['successor']['row_snapshot']
    sides['predecessor']['binding']=contract['source_schedule_binding']
    sides['successor']['binding']={'job':job,'source_row':srow['source_row'],'brief_revision':srow['brief_revision'],'source_sha256':SUCCESSOR['sha256'],'source_file_id':SUCCESSOR['source_file_id']}
    intake=json.loads(_pinned(root,spec['product_intake'],spec['product_intake']['sha256']).read_text())
    return {'revision':REVISION_R2,'generation':{k:spec[k] for k in GENERATION_KEYS},**sides,
        'identity':{'product_intake':spec['product_intake'],**{k:intake[k] for k in ('product_name','concentration','size')},'legacy_contract_product':spec['legacy_product'],'product_input_sha256':spec['product_input_sha256']},
        'delta':{'shared_fields':list(SHARED_FIELDS),'removed_fields':list(spec['removed_fields']),'added_raw_headers':list(spec['added_raw_headers'])},
        'creative_advisory':{'decision':'retain_existing_first_try','known_defect':spec['advisory'],'quality_pass_claimed':False,'retry_authorized':False},
        'authorization':{'basis':basis,'policy':POLICY}}

# r3: the four exact retained Cartier Trinity B6068115 masters (hero/studio/extra/studio_alt), historical row 95 of the
# predecessor workbook to current row 96 with equal brief and source columns. Their immutable contracts keep the
# historical source_binding, product string and identity; the current identity may only append official references.
# r1/r2 above are unchanged.
REVISION_R3='schedule-source-succession-r3-jewelry-retained'
R3_PREDECESSOR={'source_file_id':'1K8D0ueQWN1WY_ZV1ZSI1z_Q7DEeyhwSk','source_tab':'Posting Schedule','sha256':'d3c6d90d755f2f181ce55b53603e5325a029db30ad0becf70a7877a25d423cc2'}
R3_JOB='2026-10-19-midday'
R3_ROWS=(95,96)
R3_BRIEF='7c2150df1531ab698312e3fe667abbaeb546199fad1bcac675a73d6642f479ff'
R3_SCHEDULED_PRODUCT='Cartier Trinity Bracelet (On Chain)'
R3_MODEL_CODE='B6068115'
R3_VARIANT='B6068115, plain gold, no gemstones'
R3_REVIEW_PRODUCT='Cartier Trinity bracelet, on chain B6068115'
R3_OFFICIAL_URL='https://www.cartier.com/en-fr/jewellery/bracelets/trinity/trinity-bracelet-on-chain--CRB6068115'
ASSIGNMENT_HEADER='Graphic Task'
R3_IDENTITY_KEYS=('model_code','historical_product','current_product_name','historical_identity_sha256','current_identity_sha256','appended_reference_ids')
ADVISORY_R3='Retained existing first-try Cartier Trinity B6068115 master under current source row 96; its historical row 95 contract, product string and identity stay unchanged. Historical QA and known defects remain advisory. No visual-quality pass or additional generation attempt is claimed.'
_R3_HERO_PRODUCT='Cartier Trinity bracelet, on chain B6068115; entire compact visible bracelet loop, clasp and attached motif exposed'
_R3_REPAIR_PRODUCT='Cartier Trinity B6068115; complete compact bracelet loop lying flat, chain/clasp/motif exposed, no concealment or floating'
def _retained_r3(role,request_id,request_sha,contract_sha,binding_sha,master,product,contract_path):
    return master,{'job':R3_JOB,'role':role,'request_id':request_id,'request_sha256':request_sha,'contract_sha256':contract_sha,'binding_sha256':binding_sha,'master_sha256':master,
        'historical_product':product,'contract_path':contract_path}
_R3_REPAIR='data/references/bags-jewelry-20261008/trinity-bracelet-targeted-repair-r1/'
R3_GENERATIONS=dict((
 _retained_r3('hero','img-2026-10-19-midday-hero-abdae0aab162','85b72c88621944c0b4f25840eba2b2cd2fbaf771a0519a29fd85197b9b55bbd6','0e4f4ece9516affb59fe84f03b30418e15df9835da68d547b1697734c801fe2d','bb5f7d9741d5f25995737a6583898dc458aaa6b281fd8c8dbce3c48a42f2a738','e52b984e3306b5b6213e60fbcb23ac1df78ebe11bbe9b0b1ab0a0092204f01b4',
  _R3_HERO_PRODUCT,'data/references/bags-jewelry-20261008/future-jewelry-fourteen-r1/2026-10-19-midday/hero/scene-contract.json'),
 _retained_r3('studio','img-2026-10-19-midday-studio-25f013b3d3c2','7dd081dede72c135b925c220502c7aa15a8d017a67ef519228ca152c9aa66379','fcc8fe252139778deae29b1983033bc39e656b04cd0d304ced92a07bb82d3bbe','8bfd2770780b09b25e789990378bf09a866cd4e668d880c546adc6c628982e82','6cabb334487ef2896476c73407dd7fce08acde3e86dc779be22a00e8ba08ca65',
  _R3_REPAIR_PRODUCT,_R3_REPAIR+'studio.scene-contract.json'),
 _retained_r3('extra','img-2026-10-19-midday-extra-93f4dbab995c','a6c6cd1d1ce533ab2cfafa823a4983e75ffa24b2c69d9fe9292e011a47fd3d53','8e686294a7f7ea3f7c6e4e76305e35bec4a05ccb8d288e9e14f102105c846ae6','b59ed96fdf54197ff55dc5b16cd78d52b510978cc95ba2009a9356a5c16d53f9','c2c5e4729d6f0ab79c455e4ee0e86cb6258a25eb49fe81a8c5b4609f5168b7b9',
  _R3_REPAIR_PRODUCT,_R3_REPAIR+'extra.scene-contract.json'),
 _retained_r3('studio_alt','img-2026-10-19-midday-studio_alt-2548a7e46bd1','0bab9cd90d90dafecc8e65547373af3833f846c5eb168bd0c5de6bb439280e5d','3b73c4e4640a2aa59dcae253cfde4d152322eba722ac5e23c680959e4c50479c','4a95a0cf847e9cf4650e5d70b0567c7e3458e070b0fe7f90e2078f9b5c8d2d4e','cc0590622f71d6cbadff3732d96f33952a30070ffeec21e8c31ff00caffad3ff',
  _R3_REPAIR_PRODUCT,_R3_REPAIR+'studio_alt.scene-contract.json')))

def _canonical_sha(value):
    return hashlib.sha256(json.dumps(value,sort_keys=True,ensure_ascii=False,separators=(',',':')).encode()).hexdigest()

def _identity_r3(contract,evidence):
    """Computed identity snapshot; verify_r3 recomputes it, so a proof cannot assert it."""
    old,new=contract.get('jewelry_identity'),evidence.get('jewelry_identity')
    n=len((old or {}).get('references') or [])
    return {'model_code':R3_MODEL_CODE,'historical_product':contract.get('product'),'current_product_name':evidence.get('product_name'),
        'historical_identity_sha256':_canonical_sha(old),'current_identity_sha256':_canonical_sha(new),
        'appended_reference_ids':[r.get('id') if isinstance(r,dict) else None for r in ((new or {}).get('references') or [])[n:]]}

def _verify_identity_r3(root,spec,proof_identity,contract,evidence,j):
    require(isinstance(proof_identity,dict) and set(proof_identity)==set(R3_IDENTITY_KEYS),'identity snapshot shape differs')
    require(contract.get('product')==spec['historical_product'],'historical product string differs')
    require(evidence.get('product_name')==R3_REVIEW_PRODUCT and contract.get('product_type')==evidence.get('product_type')==j.get('product_type')=='jewelry','current jewelry product differs')
    old,new=contract.get('jewelry_identity'),evidence.get('jewelry_identity')
    keys={'product_type','identity','references','jewelry_configuration'}
    require(isinstance(old,dict) and isinstance(new,dict) and set(old)==set(new)==keys and all(old[k]==new[k] for k in keys-{'references'}),'current jewelry identity differs from historical')
    ident=old['identity']
    require(isinstance(ident,dict) and (ident.get('brand') or {}).get('value')=='Cartier' and (ident.get('variant') or {}).get('value')==R3_VARIANT,'historical identity is not exact '+R3_MODEL_CODE)
    orefs,nrefs=old['references'],new['references']
    require(isinstance(orefs,list) and orefs and isinstance(nrefs,list) and nrefs[:len(orefs)]==orefs,'historical references changed')
    require(all(isinstance(r,dict) and r.get('url')==R3_OFFICIAL_URL for r in orefs),'historical references are not the exact '+R3_MODEL_CODE+' page')
    ids={r.get('id') for r in orefs};hashes={r.get('sha256') for r in orefs}
    for r in nrefs[len(orefs):]:
        # Appended evidence only: a new official reference of the same exact model, never a changed fact.
        require(isinstance(r,dict) and isinstance(r.get('id'),str) and r['id'] not in ids and r.get('sha256') not in hashes and r.get('url')==R3_OFFICIAL_URL and r.get('creator')=='Cartier' and r.get('permitted_use')=='reference_only','appended reference is not an exact official '+R3_MODEL_CODE+' reference')
        ids.add(r['id']);hashes.add(r['sha256'])
        _pinned_file(root,r,'appended reference bytes differ')
    require(proof_identity==_identity_r3(contract,evidence),'identity pins differ')

def verify_r3(store,j,cfg,chain):
    root=Path(store.root).resolve();contract=chain['contract'];evidence=j['evidence']
    spec=R3_GENERATIONS.get(chain['master_sha256']);generation={k:chain[k] for k in GENERATION_KEYS}
    require(spec is not None and {k:spec[k] for k in GENERATION_KEYS}==generation and j['id']==chain['job']==R3_JOB,'outside exact reviewed r3 succession')
    require('source_schedule_binding' not in contract and isinstance(contract.get('source_binding'),dict),'exactly one historical source binding required')
    descriptor=(evidence.get('current_schedule_successions') or {}).get(chain['master_sha256'])
    require(isinstance(descriptor,dict) and set(descriptor)=={'path','sha256'},'explicit root enrollment missing')
    proof=json.loads(_pinned_file(root,descriptor,'proof missing, outside project or bytes changed'))
    require(isinstance(proof,dict) and set(proof)=={'revision','generation','predecessor','successor','identity','delta','creative_advisory','authorization'} and proof['revision']==REVISION_R3 and proof['generation']==generation,'unsupported proof or changed generation')
    old,new=proof['predecessor'],proof['successor'];ob,nb=old.get('binding'),new.get('binding')
    require(set(old)==set(new)=={'source_file_id','source_tab','workbook','binding','raw_assignment','row_snapshot','raw_cells'} and all(side[k]==ident[k] for side,ident in ((old,R3_PREDECESSOR),(new,SUCCESSOR)) for k in ('source_file_id','source_tab')),'source identity differs')
    require(ob==contract['source_binding'] and set(ob)=={'job','source_row','brief_revision','source_sha256','source_file_id'} and ob['source_file_id']==R3_PREDECESSOR['source_file_id'] and ob['source_sha256']==R3_PREDECESSOR['sha256'],'historical binding differs')
    require(isinstance(nb,dict) and set(nb)=={'job','source_row','brief_revision','source_sha256','source_file_id'} and nb['source_file_id']==SUCCESSOR['source_file_id'] and nb['source_sha256']==SUCCESSOR['sha256'],'successor binding differs')
    require((ob['source_row'],nb['source_row'])==R3_ROWS and ob['brief_revision']==nb['brief_revision']==R3_BRIEF and ob['job']==nb['job']==j['id'],'row/brief succession differs')
    live=[]
    for side,ident in ((old,R3_PREDECESSOR),(new,SUCCESSOR)):
        path=_pinned(root,side['workbook'],ident['sha256']);row,assignment,header=_scoped_r2(path,cfg,ident,j['id'],j['date'])
        raw=_raw_cells(path,ident['source_tab'],row['source_row'])
        require({k:row[k] for k in SNAPSHOT_KEYS}==side['row_snapshot'] and raw==side['raw_cells'] and assignment==side['raw_assignment'] and row['source_row']==side['binding']['source_row'] and row['brief_revision']==side['binding']['brief_revision'],'scoped parser output differs from pinned snapshot')
        extra=sorted(k for k in raw if k not in SHARED_FIELDS)
        # Only the assignment column may sit outside the shared source columns; no other header delta.
        require(len(extra)<=1 and all(str(k).strip()==ASSIGNMENT_HEADER for k in extra),'raw header delta outside assignment column')
        require((assignment is None and header is None and not extra) or (extra==[header] and assignment==raw[header] and str(assignment).strip()=='Quentin'),'scoped assignment differs')
        live.append((row,raw,extra))
    (orow,oraw,oextra),(nrow,nraw,nextra)=live
    require(nextra and str(new['raw_assignment']).strip()=='Quentin','successor assignment differs')
    require(set(orow['source'])==set(nrow['source'])==set(SHARED_FIELDS) and orow['source']==nrow['source'],'parsed source columns differ')
    require(all(oraw[k]==nraw[k]==orow['source'][k] for k in SHARED_FIELDS),'shared source field changed')
    require(proof['delta']=={'shared_fields':list(SHARED_FIELDS),'predecessor_extra_headers':oextra,'successor_extra_headers':nextra},'declared delta differs')
    require(all(orow[k]==nrow[k] for k in ('id','date','slot','product','brief_revision')) and orow['product']==R3_SCHEDULED_PRODUCT and all(nrow[k]==j.get(k) for k in ('date','slot','product','brief_revision','source_row')),'date/slot/product/brief changed')
    require(nb==evidence.get('source_binding') and all(nb[k]==j.get(k) for k in ('source_row','brief_revision','source_sha256')),'current reviewed/queue binding differs')
    require(cfg.get('source_file_id')==SUCCESSOR['source_file_id'] and cfg.get('source_tab')==SUCCESSOR['source_tab'],'current config source differs')
    sa=j.get('source_assignment') or {};require(sa.get('source_row')==nb['source_row'] and sa.get('raw_assignment')==new['raw_assignment'],'current assignment differs')
    _verify_identity_r3(root,spec,proof['identity'],contract,evidence,j)
    require(proof['creative_advisory']=={'decision':'retain_existing_first_try','known_defect':ADVISORY_R3,'quality_pass_claimed':False,'retry_authorized':False},'retained-source advisory differs')
    auth=proof['authorization'];require(isinstance(auth,dict) and set(auth)=={'basis','policy'} and isinstance(auth['basis'],str) and bool(auth['basis'].strip()) and auth['policy']==POLICY,'succession authority missing')
    return nb,descriptor,ADVISORY_R3

def propose_r3(root,cfg,master,predecessor,successor,evidence,basis):
    """Build (not write) the r3 proof from live scoped parses of the pinned workbook copies and the exact
    pinned contract; `evidence` is the current review as root will enroll it. verify_r3 still checks everything."""
    root=Path(root).resolve();spec=R3_GENERATIONS[master];job=spec['job'];day=job[:10]
    sides={}
    for name,d,ident in (('predecessor',predecessor,R3_PREDECESSOR),('successor',successor,SUCCESSOR)):
        path=_pinned(root,d,ident['sha256']);row,assignment,_=_scoped_r2(path,cfg,ident,job,day)
        sides[name]={'source_file_id':ident['source_file_id'],'source_tab':ident['source_tab'],'workbook':d,'raw_assignment':assignment,'row_snapshot':{k:row[k] for k in SNAPSHOT_KEYS},'raw_cells':_raw_cells(path,ident['source_tab'],row['source_row'])}
    contract=json.loads(_pinned_file(root,{'path':spec['contract_path'],'sha256':spec['contract_sha256']},'contract bytes changed'))
    srow=sides['successor']['row_snapshot']
    sides['predecessor']['binding']=contract['source_binding']
    sides['successor']['binding']={'job':job,'source_row':srow['source_row'],'brief_revision':srow['brief_revision'],'source_sha256':SUCCESSOR['sha256'],'source_file_id':SUCCESSOR['source_file_id']}
    extra=lambda side:sorted(k for k in sides[side]['raw_cells'] if k not in SHARED_FIELDS)
    return {'revision':REVISION_R3,'generation':{k:spec[k] for k in GENERATION_KEYS},**sides,
        'identity':_identity_r3(contract,evidence),
        'delta':{'shared_fields':list(SHARED_FIELDS),'predecessor_extra_headers':extra('predecessor'),'successor_extra_headers':extra('successor')},
        'creative_advisory':{'decision':'retain_existing_first_try','known_defect':ADVISORY_R3,'quality_pass_claimed':False,'retry_authorized':False},
        'authorization':{'basis':basis,'policy':POLICY}}

"""Exact reviewed current-schedule reuse enrollments; executed contracts stay unchanged."""
import hashlib
import json
from pathlib import Path

JOB='2026-10-12-morning'
MASTER='cf570db093213526176853fa26376448616d321d555f46918e08ec88b03e44b7'
BINDING='3b87c4aeb613d998d6115a68b88ffdfb8802ee98a340bb0062287cc2bd5a543a'
REVISION='current-schedule-master-adoption-r1'
REPAIR_REVISION='current-schedule-master-adoption-r2'
# Root-reviewed Bright r111 repairs only; no general enrollment fallback.
REPAIRS={'hero': {'request_id': 'img-2026-10-12-morning-hero-8909bc6124f8',
          'request_sha256': '261522d217d6aab98a0d3ccf64446231664438eaf25b670dea76d805dee39d57',
          'contract_sha256': '8b73822923ca94a1821802e1c6a7e147a85276ab240d3699a92640f8fb7fb193',
          'binding_sha256': '1de39837307343c8414b5eccbaba03201332be94a3e6f07785a17ee7094c86b8',
          'master_sha256': 'b921c6324c937b2e5faea3fb2ad6e5efb6958dfda9a19e989e8fa30cc3851320'},
 'extra': {'request_id': 'img-2026-10-12-morning-extra-fa39ac54aaf1',
           'request_sha256': 'aa9009afaa8cba8fc4954f06c62ebc9578cfe3d0af5650df90fc6b6ac7d9945d',
           'contract_sha256': 'b2aead8dbe209c14915bef185767508737a50f7be8b83b12b1b9fdad7c61dd5d',
           'binding_sha256': '563a68dfe98ce54d437bbc6a2f016334311212365559811af4246b9576d5fcea',
           'master_sha256': '870056abc80194bf4dbc95e8bf96f6a42b346a9cd7acf928cd48d6d72f400a6f'},
 'studio_fifth': {'request_id': 'img-2026-10-12-morning-studio_fifth-1917ae294656',
                  'request_sha256': '05431f2e3071e6b1f459c4fe60d4379ec0bb93e015f6dde6ceab8f00b32d0cb9',
                  'contract_sha256': '087f3001c7eea0d115c17202e9cbcb193a82ff30608ebf323114db82b613929a',
                  'binding_sha256': '595f84ab7ad92b5e3e70cf0da57aa74386155906f0edabfeb263d761722e818f',
                  'master_sha256': '8cfac329c63f81f51577950498c8fcbc522751017e0601498ab83a6178187498'},
 'studio_alt': {'request_id': 'img-2026-10-12-morning-studio_alt-16c523596275', 'request_sha256': '5530d6ec43a79c47fe31a2a3ebbe9addabe53b64e96fddd40cfa77ce2d02436d', 'contract_sha256': '5fb57711be673711a69ad4bb878f1627ae0896ea21b4249c5a61f571ae1846d0', 'binding_sha256': '6bee11e5acf59ede8f45c99fd36478d0f71368162a74dd18bee9cda64710b441', 'master_sha256': '10a619add8376fddfca754b27f6d90ab6f8eb83dc23acba2678ffd5fba9b2578'}}
CURRENT={'job':JOB,'source_row':69,'brief_revision':'0ff539bcd11c0dee202c32a3a1485255010b431f80dc29b1a3d6cb1bffaf59cd','source_sha256':'fcb67713408d8a0d1beb3bebdeb5524a6de408946dc18e310e3878db17fffd0b','source_file_id':'1K8D0ueQWN1WY_ZV1ZSI1z_Q7DEeyhwSk'}
MARKERS={'photo_workflow_revision':'all-items-five-r1','photo_set_revision':'five-photos-r1','delivery_naming_revision':'five-photos-r1'}
IDENTITY={'product_type':'perfume','product_name':'Versace Bright Crystal','concentration':'Eau de Toilette','size':'90 ml','official_url':'https://www.versace.com/ec/en/women/accessories/fragrances-body-care/bright-crystal/bright-crystal-edt-90-ml/R510032-R090MLS_RNUL.html','reference_path':'assets/products/future-r80/2026-10-12-morning/official-front.jpg','reference_sha256':'b8848132fa9256ac6f9f7047f048cfa624df86e9d701a82ccc269985a5eaccc3'}

def require(ok,message):
    if not ok:raise ValueError('Current schedule adoption: '+message)

def verify(store,j,cfg,chain):
    root=Path(store.root).resolve();contract=chain['contract']
    require('source_schedule_binding' not in contract and 'source_binding' not in contract,'present historical binding cannot be overridden')
    generation={k:chain[k] for k in ('request_id','request_sha256','contract_sha256','binding_sha256','master_sha256')}
    pilot=chain['role']=='studio' and chain['master_sha256']==MASTER and chain['binding_sha256']==BINDING
    repair=REPAIRS.get(chain['role'])==generation
    require(j['id']==chain['job']==JOB and (pilot or repair),'outside exact reviewed pilot source or repair')
    revision=REVISION if pilot else REPAIR_REVISION
    evidence=store.evidence(JOB);descriptor=(evidence.get('current_schedule_adoptions') or {}).get(chain['master_sha256'])
    require(isinstance(descriptor,dict) and set(descriptor)=={'path','sha256'},'explicit root enrollment missing')
    p=(root/descriptor['path']).resolve();require(p.is_relative_to(root) and p.is_file(),'proof missing or outside project')
    require(hashlib.sha256(p.read_bytes()).hexdigest()==descriptor['sha256'],'proof bytes changed');proof=json.loads(p.read_text())
    require(set(proof)=={'revision','current_binding','source_assignment','identity','generation','workflow','authorization','historical_contract_has_no_schedule_binding'},'unsupported proof fields')
    require(proof['revision']==revision and proof['historical_contract_has_no_schedule_binding'] is True,'unsupported adoption revision')
    binding=proof['current_binding'];require(set(binding)=={'job','source_row','brief_revision','source_sha256','source_file_id'},'exact current binding required')
    require(binding==CURRENT and binding==evidence.get('source_binding') and binding['job']==j['id'] and all(binding[k]==j.get(k) for k in ('source_row','brief_revision','source_sha256')) and binding['source_file_id']==cfg.get('source_file_id'),'current schedule changed')
    require(proof['source_assignment']==j.get('source_assignment') and str((j.get('source_assignment') or {}).get('raw_assignment') or '').strip()=='Quentin','assignment changed')
    require(proof['workflow']==MARKERS and all(record.get(k)==v for record in (j,evidence,contract) for k,v in MARKERS.items()),'five-photo enrollment changed')
    require(proof['generation']==generation,'immutable generation changed')
    require(proof['identity']==IDENTITY and all(evidence.get(k,'perfume' if k=='product_type' else None)==v for k,v in IDENTITY.items() if k!='reference_sha256'),'current authentic variant changed')
    require(contract.get('product')=='Versace Bright Crystal Eau de Toilette 90 ml' and contract.get('product_type')=='perfume','historical variant differs')
    reference=(root/IDENTITY['reference_path']).resolve();require(hashlib.sha256(reference.read_bytes()).hexdigest()==IDENTITY['reference_sha256'],'authentic original bytes changed')
    inputs=contract.get('product_inputs') or []
    exact_alt=repair and chain['role']=='studio_alt'
    require(len(inputs)==(2 if exact_alt else 1),'unexpected identity inputs')
    if exact_alt:
        box=(root/'data/references/next-week-20261009/perfume-evidence/brightcrystal-retail.jpg').resolve()
        box_sha='3d863a335a5f2f6c83b6906a2d3b3f67ec005f5406daabc1a735e2d39b487459'
        actual_box=(root/Path(chain['contract_path']).parent/inputs[1]['path']).resolve()
        require(actual_box==box and inputs[1].get('sha256')==box_sha and inputs[1].get('model_input') is True and inputs[1].get('use')=='identity_material_only' and hashlib.sha256(box.read_bytes()).hexdigest()==box_sha,'historical exact alternate packaging input differs')
    actual=(root/Path(chain['contract_path']).parent/inputs[0]['path']).resolve()
    require(actual==reference and inputs[0].get('sha256')==IDENTITY['reference_sha256'] and inputs[0].get('model_input') is True and inputs[0].get('use')=='identity_material_only','historical authentic input differs')
    auth=proof['authorization'];enrollment=evidence.get('next_workflow_enrollment') or {}
    policy='r105-r107-current-workflow-exact-source-reuse' if pilot else 'r105-r111-current-workflow-exact-source-reuse'
    claim='No schedule binding was present in the executed contract; this is a current root-enrolled reuse adoption.' if pilot else 'No schedule binding was present in the executed repair contract; this exact r111 generation is root-enrolled for current reuse without changing historical request metadata.'
    require(set(auth)=={'basis','run_id','policy','historical_metadata_claim'} and isinstance(auth['basis'],str) and bool(auth['basis'].strip()) and auth['run_id']==enrollment.get('run_id') and auth['policy']==policy and auth['historical_metadata_claim']==claim,'reuse authority missing')
    return binding,descriptor

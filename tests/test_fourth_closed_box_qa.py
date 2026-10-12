import copy
import hashlib
import json
import sys
import unittest
import tempfile
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/'scripts'))
import fourth_closed_box_qa as gate


def digest(p):return hashlib.sha256(p.read_bytes()).hexdigest()

def fixture(tmp_path, paired=False):
    binding=tmp_path/'binding.json';binding.write_text('{}')
    contract={'product':'Exact perfume set','product_inputs':[],'packaging_evidence':{'required_packages':2 if paired else 1}}
    common={'reviewer':'independent fixture reviewer','checked_at':'2026-10-04T01:00:00+00:00','independent_review':True,'observation':'Actual fixture observation of the bottle and closed matching package.'}
    sources=[];products=[]
    for i in range(2 if paired else 1):
        ref=tmp_path/f'original{i}.png';ref.write_bytes(b'original'+str(i).encode());desc={'path':ref.name,'sha256':digest(ref)}
        authority={**desc,'source_url':f'https://brand.example/original{i}','creator':'Original brand','permitted_use':'reference_only','product':f'Perfume {i}','size':'100 ml','concentration':'EDP','edition':'current pictured edition'}
        contract['packaging_evidence']['reference' if i==0 else 'additional_reference']=authority
        contract['product_inputs'].append({**desc,'model_input':True,'use':'identity_material_only'})
        sources.append({**common,**{k:authority[k] for k in ['source_url','creator','permitted_use','product','size','concentration','edition']},'reference':desc,'set_product':contract['product'],'packaging_state':'closed_assembled','actual_reference_inspected':True,'closure_inferred_from_split':False})
        products.append({**common,'product':authority['product'],'reference_sha256':desc['sha256'],'bottle_outside_package':True,'packaging_fully_closed':True,'recognizable_matching_package':True})
    report={**common,'revision':gate.REVISION,'job':'job','context':'context','master_sha256':'master','generation_binding_sha256':digest(binding),'outcome':'pass','native_inspected':True,'mobile_inspected':True,'bottle_outside_package':True,'packaging_fully_closed':True,'recognizable_matching_package':True,'native_observation':'Native image shows each complete bottle outside its fully closed matching carton.','mobile_observation':'Mobile view keeps the closed carton recognizable beside the separate bottle.','closed_reference_reviews':sources,'products':products}
    asset={'role':'studio_alt','master_sha256':'master','generation_binding':'binding.json','file':{'sha256':'export'}}
    chain={'job':'job','role':'studio_alt','contract':contract,'contract_path':'contract.json'}
    return report,asset,chain


def evaluate(tmp_path,report,asset,chain):
    p=tmp_path/'report.json';p.write_text(json.dumps(report));proof={'path':p.name,'sha256':digest(p)}
    with patch.object(gate.image_request,'verify_chain',return_value=chain),patch.object(gate.image_qa,'derivation_issue',return_value=None):
        return gate.evaluate(tmp_path,{'id':'job'},asset,'context',{'enforce':True,'revision':gate.REVISION},'master',proof)


class ClosedBoxTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)

    def test_exact_and_pair_coverage(self):
        tmp_path = self.root
        r,a,c=fixture(tmp_path,True);assert evaluate(tmp_path,r,a,c)['ok']
        r['closed_reference_reviews'].pop();assert not evaluate(tmp_path,r,a,c)['ok']


    def test_duplicate_reference_cannot_replace_second_product(self):
        tmp_path = self.root
        r,a,c=fixture(tmp_path,True);r['closed_reference_reviews'][1]=copy.deepcopy(r['closed_reference_reviews'][0]);r['products'][1]=copy.deepcopy(r['products'][0]);assert not evaluate(tmp_path,r,a,c)['ok']


    def test_split_or_inferred_closure_fails(self):
        tmp_path = self.root
        r,a,c=fixture(tmp_path);r['closed_reference_reviews'][0]['packaging_state']='split';assert not evaluate(tmp_path,r,a,c)['ok']
        r['closed_reference_reviews'][0]['packaging_state']='closed_assembled';r['closed_reference_reviews'][0]['closure_inferred_from_split']=True;assert not evaluate(tmp_path,r,a,c)['ok']


    def test_exact_native_binding_and_observation_required(self):
        tmp_path = self.root
        r,a,c=fixture(tmp_path)
        for key,value in [('context','stale'),('master_sha256','other'),('generation_binding_sha256','other'),('mobile_inspected',False),('bottle_outside_package',False),('native_observation','short')]:
            changed=copy.deepcopy(r);changed[key]=value;assert not evaluate(tmp_path,changed,a,c)['ok']


    def test_original_reference_bytes_and_authority_required(self):
        tmp_path = self.root
        r,a,c=fixture(tmp_path);c['contract']['packaging_evidence']['reference']['sha256']='other';assert not evaluate(tmp_path,r,a,c)['ok']
        r,a,c=fixture(tmp_path);(tmp_path/'original0.png').write_bytes(b'changed');assert not evaluate(tmp_path,r,a,c)['ok']


    def test_category_role_scope_and_contract_mismatch(self):
        tmp_path = self.root
        policy={'enforce':True};assert gate.required(policy,{}, {'role':'studio_alt','product_type':'handbag'})
        assert not gate.required(policy,{'product_type':'handbag'},{'role':'studio_alt'})
        for role in ['hero','detail','extra','celebrity','video']:assert not gate.required(policy,{}, {'role':role})
        assert gate.required(policy,{}, {'role':'notes','source_photo_role':'studio_alt','scent_card_design':'square-blur-r1'})
        r,a,c=fixture(tmp_path);c['contract']['product_type']='handbag';assert not evaluate(tmp_path,r,a,c)['ok']


    def test_hard_gate_precedes_advisory_release(self):
        from media_qa import release_ready
        a={'role':'studio_alt','master_sha256':'m','file':{'sha256':'e'},'fourth_closed_box_required':True,'fourth_closed_box_gate':{'ok':False},'visual_qa_advisory':{'enabled':True,'authorization_basis':'fixture'},'image_provenance_gate':{'ok':True}}
        assert not release_ready(a,'c')


    def test_malformed_authority(self):
        r,a,c=fixture(self.root);c["contract"]["packaging_evidence"]="invalid";assert not evaluate(self.root,r,a,c)["ok"]

    def test_future_prepare_exact_source_only_and_history_scope(self):
        r,a,c=fixture(self.root,True)
        c['contract'].update(job='job',role='studio_alt')
        c['contract']['packaging_evidence'].update(packaging_state='closed_assembled',bottle_position='outside_beside')
        proof=self.root/'source-review.json';proof.write_text(json.dumps(r))
        c['contract']['packaging_evidence']['closed_reference_review']={'path':proof.name,'sha256':digest(proof)}
        policy={'enforce':True,'revision':gate.REVISION}
        gate.validate_preparation(self.root,self.root/'contract.json',c['contract'],policy)
        r['outcome']='failed';proof.write_text(json.dumps(r))
        c['contract']['packaging_evidence']['closed_reference_review']['sha256']=digest(proof)
        with self.assertRaises(ValueError):gate.validate_preparation(self.root,self.root/'contract.json',c['contract'],policy)
        r['outcome']='pass'
        r['closed_reference_reviews'].pop();proof.write_text(json.dumps(r))
        c['contract']['packaging_evidence']['closed_reference_review']['sha256']=digest(proof)
        with self.assertRaises(ValueError):gate.validate_preparation(self.root,self.root/'contract.json',c['contract'],policy)
        for role in ['hero','studio','extra']:
            c['contract']['role']=role
            gate.validate_preparation(self.root,self.root/'contract.json',c['contract'],policy)
        c['contract'].update(role='studio_alt',product_type='handbag')
        gate.validate_preparation(self.root,self.root/'contract.json',c['contract'],policy)

    def test_nonliteral_booleans_and_symlinks_fail(self):
        r,a,c=fixture(self.root)
        r['packaging_fully_closed']=1
        self.assertFalse(evaluate(self.root,r,a,c)['ok'])
        r,a,c=fixture(self.root)
        p=self.root/'original0.png';content=p.read_bytes();p.unlink();target=self.root/'real.png';target.write_bytes(content);p.symlink_to(target)
        self.assertFalse(evaluate(self.root,r,a,c)['ok'])

    def test_store_enforces_closed_gate_with_visual_policy_disabled(self):
        from dashboard import Store
        store=Store.__new__(Store);store.root=self.root;store.evidence=lambda job: {}
        asset={'role':'studio_alt','master_sha256':'master','file':{'sha256':'export'}}
        cfg={'fourth_closed_box_policy':{'enforce':True,'revision':gate.REVISION}}
        with patch('photo_set.required_roles',return_value=['studio_alt']):
            store.image_gates({'id':'job'},[asset],{'studio_alt':[asset]},'context',cfg)
        self.assertTrue(asset['fourth_closed_box_required'])
        self.assertFalse(asset['fourth_closed_box_gate']['ok'])
        self.assertFalse(asset['release_qa_ok'])

if __name__ == "__main__":
    unittest.main()

import hashlib,json,sys,tempfile,unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
import first_try_generation as ftg
from image_request import canonical,request_identity

def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()
OLD='img-j1-studio_fifth-old'

class AdditionalGenerationIdentity(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.root=Path(self.tmp.name)
        (self.root/'data/state').mkdir(parents=True);self.contract=self.root/'contract.json'
    def tearDown(self):self.tmp.cleanup()
    def write(self,name,value):
        p=self.root/name;p.write_text(json.dumps(value));return {'path':name,'sha256':sha(p)}
    def contract_with(self,**extra):
        d={'revision':'scene-contract-r5','job':'j1','role':'studio_fifth','palette':['ivory'],
           'first_try_workflow_revision':ftg.REVISION,ftg.IDENTITY_FIELD:ftg.IDENTITY_REVISION,**extra}
        self.contract.write_text(json.dumps(d));return d
    def body(self,d):
        b={'schema':'image-request-r1','job':'j1','role':'studio_fifth',
           'contract':{'path':'contract.json','sha256':sha(self.contract),'revision':'scene-contract-r5'}}
        if ftg.IDENTITY_FIELD in d:b[ftg.IDENTITY_FIELD]=d[ftg.IDENTITY_FIELD]
        return b
    def rid(self,d):return 'img-j1-studio_fifth-'+hashlib.sha256(canonical(request_identity(self.body(d),self.contract))).hexdigest()[:12]
    def authority(self,request_id):
        return self.write('authority.json',{'revision':'explicit-additional-generation-r1','job':'j1','role':'studio_fifth',
            'explicit_user_request':True,'additional_attempts':1,'request_id':request_id,
            'authorization_basis':'User Go: one additional generation per audited photograph'})
    def registry(self,*rows):
        self.write('data/state/first-try-generation-attempts.json',{'revision':'first-try-generation-attempts-r1',
            'attempts':[{'job':'j1','role':'studio_fifth',**r} for r in rows]})

    def test_authority_names_exact_id_of_contract_that_pins_it(self):
        rid=self.rid(self.contract_with())
        unpinned=sha(self.contract)
        d=self.contract_with(additional_generation_authorization=self.authority(rid))
        self.assertEqual(self.rid(d),rid)
        self.assertNotEqual(self.body(d)['contract']['sha256'],unpinned)  # full bytes stay pinned
        self.assertNotEqual(self.rid(self.contract_with(palette=['black'],additional_generation_authorization=self.authority(rid))),rid)

    def test_unmarked_identity_is_historical_body(self):
        self.contract.write_text(json.dumps({'revision':'scene-contract-r5','job':'j1','role':'studio_fifth'}))
        b=self.body({});self.assertIs(request_identity(b,self.contract),b)

    def test_marked_identity_rejects_drifted_contract(self):
        d=self.contract_with();b=self.body(d);self.contract_with(palette=['black'])
        with self.assertRaises(ValueError):request_identity(b,self.contract)

    def test_one_exact_registered_dispatch(self):
        rid=self.rid(self.contract_with())
        d=self.contract_with(additional_generation_authorization=self.authority(rid))
        self.registry({'request_id':OLD,'status':'attempted'})
        ftg.require_new(d,self.root)
        ftg.require_new(d,self.root,request_id=rid,preparing=True)
        with self.assertRaises(ValueError):ftg.require_new(d,self.root,request_id=rid)
        self.registry({'request_id':OLD,'status':'attempted'},{'request_id':rid,'status':'authorized'})
        ftg.require_new(d,self.root,request_id=rid)
        self.registry({'request_id':OLD,'status':'attempted'},{'request_id':rid,'status':'attempted'})
        for preparing in (False,True):
            with self.assertRaises(ValueError):ftg.require_new(d,self.root,request_id=rid,preparing=preparing)
        with self.assertRaises(ValueError):ftg.require_new(d,self.root)

    def test_rejects_other_id_consumed_unmarked_or_missing_authority(self):
        self.registry({'request_id':OLD,'status':'uncertain'})
        rid=self.rid(self.contract_with())
        d=self.contract_with(additional_generation_authorization=self.authority(rid))
        with self.assertRaises(ValueError):ftg.require_new(d,self.root,request_id='img-j1-studio_fifth-other',preparing=True)
        d=self.contract_with(additional_generation_authorization=self.authority(OLD))
        with self.assertRaises(ValueError):ftg.require_new(d,self.root)
        d=self.contract_with(additional_generation_authorization=self.authority(rid));d.pop(ftg.IDENTITY_FIELD)
        with self.assertRaises(ValueError):ftg.require_new(d,self.root)
        with self.assertRaises(ValueError):ftg.require_new(self.contract_with(),self.root)
        with self.assertRaises(ValueError):ftg.require_new(self.contract_with(**{ftg.IDENTITY_FIELD:'other'}),self.root)

if __name__=='__main__':unittest.main()

import copy,json,sys,tempfile,unittest
from pathlib import Path
from unittest.mock import patch
from PIL import Image
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
import product_details as d
from product_types import IDENTITY_FIELDS

class AttributionTests(unittest.TestCase):
 def setUp(self):
  self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup);self.root=Path(self.tmp.name).resolve()
  for name in ('front','rear'):Image.new('RGB',(20,20),name=='front' and 'red' or 'blue').save(self.root/(name+'.png'))
  self.album={'album_time':'12:49','archive_sha256':'original-album','files':[{'path':n+'.png','sha256':d.sha(self.root/(n+'.png'))} for n in ('front','rear')]};self.write('album.json',self.album)
  receipt={'path':'album.json','sha256':d.sha(self.root/'album.json')}
  self.front={'id':'front','url':'https://example.com/original','creator':'Original owner','permitted_use':'reference_only','path':'front.png','sha256':d.sha(self.root/'front.png'),'views':['front'],'download_receipt':receipt}
  self.rear={**self.front,'id':'rear','path':'rear.png','sha256':d.sha(self.root/'rear.png'),'views':['back'],'reviewed_at':'today','observation':'Curved pocket opening on back'}
  self.product={'product_type':'handbag','references':[self.front],'identity':{k:{'value':'Verified '+k,'reference_ids':['front']} for k in IDENTITY_FIELDS}}
  f=self.product['identity']['construction'];f.update(value='Square body; curved rear slip pocket; no interior evidence',value_vi='Thân vuông; túi sau cong; chưa có ảnh nội thất');f['translation_review']={'source_value':f['value'],'value_vi':f['value_vi'],'independent_review':True,'reviewer':'translator','checked_at':'today'}
  self.write('product.json',self.product);base={'path':'product.json','sha256':d.sha(self.root/'product.json')}
  self.source={'job':'job','brief_revision':'brief','source_row':1,'source_sha256':'workbook','source_file_id':'drive'}
  self.proof={'revision':'product-detail-attribution-r1','product_type':'handbag','product_key':'bag','product':base,'fact_id':'construction','identity_field':'construction','source_value':f['value'],'value_vi':f['value_vi'],'translation_review':f['translation_review'],'base_reference_ids':['front'],'additional_reference_ids':['rear'],'supported_clause':'curved rear slip pocket','references':[self.rear],'source_binding':self.source,'independent_review':{'approved':True,'reviewer':'independent','checked_at':'today','observation':'Rear pocket visible; front sources cover other clauses'}}
  self.spec={'revision':d.REVISION,'card_kind':'product_details','product_type':'handbag','product_key':'bag','product':base,'groups':[{'label_vi':'THIẾT KẾ','facts':[{'id':'construction','identity_field':'construction','label_vi':f['value_vi'],'reference_ids':['front','rear']}]}]};self.freeze()
 def write(self,name,value):(self.root/name).write_text(json.dumps(value,ensure_ascii=False))
 def freeze(self):
  self.write('proof.json',self.proof);self.spec['supplemental_fact_evidence']={'path':'proof.json','sha256':d.sha(self.root/'proof.json')};self.write('spec.json',self.spec)
 def test_exact_attribution_compile_keeps_generation_identity_and_binds_proof(self):
  path=d.compile_spec(self.root/'spec.json',self.root/'compiled',self.root);compiled=json.loads(path.read_text());_,product,refs=d.load_spec(self.root/'spec.json',self.root)
  self.assertEqual(product,self.product);self.assertIn('rear',refs);self.assertEqual(compiled['descriptions']['supplemental_fact_evidence'],self.spec['supplemental_fact_evidence']);self.assertEqual(compiled['descriptions']['notes']['construction']['reference_ids'],['front','rear']);d.validate_renderer(compiled['layers'],compiled['descriptions'],self.root)
 def test_substitution_claim_and_unknown_upgrade_fail_closed(self):
  original=copy.deepcopy(self.proof)
  for field,value in [('source_value','new claim'),('value_vi','new Vietnamese'),('product_key','other'),('identity_field','material'),('base_reference_ids',[]),('supported_clause','invented interior'),('independent_review',{'approved':False})]:
   with self.subTest(field=field):
    self.proof={**copy.deepcopy(original),field:value};self.freeze()
    with self.assertRaises(ValueError):d.load_spec(self.root/'spec.json',self.root)
 def test_foreign_album_duplicate_ref_tamper_or_missing_rear_fails(self):
  original=copy.deepcopy(self.proof)
  for fault in ('album','duplicate','bytes','missing'):
   with self.subTest(fault=fault):
    self.proof=copy.deepcopy(original)
    if fault=='album':self.proof['references'][0]['download_receipt']={'path':'other.json','sha256':'other'}
    if fault=='duplicate':self.proof['references'][0]['id']='front';self.proof['additional_reference_ids']=['front']
    if fault=='bytes':self.proof['references'][0]['sha256']='wrong'
    if fault=='missing':self.proof['references'][0]['path']='missing.png'
    self.freeze()
    with self.assertRaises((ValueError,OSError)):d.load_spec(self.root/'spec.json',self.root)
 def test_source_binding_must_exactly_match_immutable_generation_chain(self):
  self.write('binding.json',{});binding={'path':'binding.json','sha256':d.sha(self.root/'binding.json')}
  record=d.metadata(self.root/'spec.json',self.spec,self.root)
  chain={'contract':{'product_type':'handbag','handbag_identity':self.product,'source_binding':self.source}}
  with patch('image_request.verify_chain',return_value=chain):d.validate_source_identity(record,{'original_binding':binding},self.root/'front.png',self.root)
  chain['contract']['source_binding']={**self.source,'brief_revision':'foreign'}
  with patch('image_request.verify_chain',return_value=chain):
   with self.assertRaisesRegex(ValueError,'different source'):d.validate_source_identity(record,{'original_binding':binding},self.root/'front.png',self.root)
 def test_changed_proof_invalidates_existing_compiled_cards(self):
  path=d.compile_spec(self.root/'spec.json',self.root/'compiled',self.root);compiled=json.loads(path.read_text());self.write('proof.json',{'changed':True})
  with self.assertRaisesRegex(ValueError,'changed'):d.validate_renderer(compiled['layers'],compiled['descriptions'],self.root)
 def test_unknown_identity_cannot_be_upgraded_by_supplement(self):
  product=copy.deepcopy(self.product);product['identity']['construction'].update(status='unknown',value='unknown',reference_ids=[])
  self.write('product.json',product);self.spec['product']['sha256']=d.sha(self.root/'product.json');self.proof['product']=copy.deepcopy(self.spec['product']);self.freeze()
  with self.assertRaisesRegex(ValueError,'exact existing'):d.load_spec(self.root/'spec.json',self.root)
 def test_symlinked_rear_original_cannot_bypass_original_provenance(self):
  (self.root/'rear-link.png').symlink_to(self.root/'rear.png');self.proof['references'][0]['path']='rear-link.png';self.freeze()
  with self.assertRaisesRegex(ValueError,'Symlinked'):d.load_spec(self.root/'spec.json',self.root)

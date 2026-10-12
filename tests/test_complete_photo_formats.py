import hashlib,json,sys,tempfile,unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
from complete_photo_formats import authorize_source,exact_prior_entry
class SourceGates(unittest.TestCase):
 def test_legacy_requires_pinned_exact_job_master_role(self):
  with tempfile.TemporaryDirectory() as td:
   root=Path(td);p=root/'registry.json';p.write_text(json.dumps({'entries':[{'job':'job-a','asset_id':'old','role':'extra','master_sha256':'abc'}]}));cfg={'image_qa_policy':{'legacy_registry':'registry.json','legacy_registry_sha256':hashlib.sha256(p.read_bytes()).hexdigest()}}
   self.assertEqual(authorize_source(root,'job-a',{'role':'extra'},{'sha256':'abc'},cfg)['mode'],'legacy_master_derivative')
   for job,role,master in [('job-b','extra','abc'),('job-a','detail','abc'),('job-a','extra','other')]:
    with self.assertRaises(ValueError):authorize_source(root,job,{'role':role},{'sha256':master},cfg)
   p.write_text('{}')
   with self.assertRaises(ValueError):authorize_source(root,'job-a',{'role':'extra'},{'sha256':'abc'},cfg)
 def test_prior_multi_role_manifest_uses_exact_output_and_master(self):
  with tempfile.TemporaryDirectory() as td:
   root=Path(td);p=root/'manifest.json';entries=[{'profile':'square','output_sha256':'other','source_sha256':'wrong'},{'profile':'square','output_sha256':'wanted','source_sha256':'master'}];p.write_text(json.dumps({'exports':entries}));a={'export_manifest':'manifest.json','export_manifest_sha256':hashlib.sha256(p.read_bytes()).hexdigest(),'export_profile':'square','sha256':'wanted','master_sha256':'master'}
   self.assertEqual(exact_prior_entry(root,a),entries[1])
   a['master_sha256']='wrong'
   with self.assertRaises(ValueError):exact_prior_entry(root,a)
if __name__=='__main__':unittest.main()

"""The exact Tiffany primary enrollment must fail before reading unrelated QA."""
import copy,sys,unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
import story_byte_reuse as reuse
class PrimaryStoryEnrollment(unittest.TestCase):
 def test_tiffany_rejects_absent_policy_changed_source_or_report(self):
  original={'role':'story','story_byte_reuse_revision':reuse.REVISION,'primary_object_framing':copy.deepcopy(reuse.TIFFANY_PRIMARY_REPORT)}
  for mutate in [lambda a:a.pop('primary_object_framing'),lambda a:a['primary_object_framing'].update(sha256='0'*64)]:
   asset=copy.deepcopy(original);mutate(asset)
   with self.assertRaisesRegex(ValueError,'exact primary policy report'):reuse.verify(Path.cwd(),{'id':reuse.TIFFANY_PRIMARY_JOB},asset,reuse.TIFFANY_PRIMARY_CHAIN,'unused')
  bad=copy.deepcopy(reuse.TIFFANY_PRIMARY_CHAIN);bad['master_sha256']='0'*64
  with self.assertRaisesRegex(ValueError,'source lineage differs'):reuse.verify(Path.cwd(),{'id':reuse.TIFFANY_PRIMARY_JOB},original,bad,'unused')
 def test_primary_policy_remains_rejected_for_other_story_jobs(self):
  asset={'primary_object_framing':copy.deepcopy(reuse.TIFFANY_PRIMARY_REPORT)}
  with self.assertRaisesRegex(ValueError,'does not yet carry'):reuse.verify(Path.cwd(),{'id':'2026-10-17-midday'},asset,{},'unused')
if __name__=='__main__':unittest.main()

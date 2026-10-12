import sys,unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
from desktop_delivery import readable_filename
class FilenameTests(unittest.TestCase):
 def asset(self):return {'role':'studio_alt','export_profile':'square','delivery_naming_revision':'five-photos-r1'}
 def test_authenticated_fallback_name(self):
  a=self.asset();a['fourth_closed_box_gate']={'ok':True,'packaging_mode':'box_free_fallback'}
  self.assertEqual(readable_filename(a,'.PNG'),'04-studio-no-box - Square - 1x1.png')
 def test_unproven_or_failed_preserve_boxed(self):
  for g in [{},{'ok':False,'packaging_mode':'box_free_fallback'},{'ok':True},{'ok':True,'packaging_mode':'closed_box'}]:
   a=self.asset();a['fourth_closed_box_gate']=g;self.assertTrue(readable_filename(a,'.png').startswith('04-studio-with-box'))
 def test_other_roles_and_old_revision_unchanged(self):
  a=self.asset();a['role']='studio_fifth';a['fourth_closed_box_gate']={'ok':True,'packaging_mode':'box_free_fallback'}
  self.assertTrue(readable_filename(a,'.png').startswith('05-studio-no-box'))
  a['role']='studio_alt';a.pop('delivery_naming_revision');self.assertTrue(readable_filename(a,'.png').startswith('03b-studio-alternative'))
if __name__=='__main__':unittest.main()

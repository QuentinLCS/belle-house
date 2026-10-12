import sys,tempfile,unittest
from pathlib import Path
from unittest.mock import Mock,patch
sys.path[:0]=[str(Path(__file__).resolve().parents[1]/'scripts'),str(Path.cwd()/'scripts')]
import normal_delivery_quality as q
class Tests(unittest.TestCase):
 def test_provenance_prose_and_typed_source(self):
  with tempfile.TemporaryDirectory() as t:
   store=Mock();store.root=Path(t).resolve();master=store.root/'master.png';master.write_bytes(b'master');recipe=store.root/'recipe.json';recipe.write_text('{"source":{"path":"master.png","sha256":"x"},"provenance":{"source":"Current workbook and explicit user confirmation"}}')
   released=[{'asset_id':'active','source':'Current workbook and explicit user confirmation; seasonal group brief','provenance':{'source':'brief v2. final'},'recipe':{'path':'recipe.json'}}]
   with patch('drive_delivery.delivery_files',return_value=released):paths=q.dependency_paths(store,{'id':'job'}, {})
   self.assertIn(master,paths)
   self.assertFalse(any('Current workbook' in str(p) for p in paths))
   master.unlink()
   with patch('drive_delivery.delivery_files',return_value=released),self.assertRaisesRegex(ValueError,'Active backfill input missing'):q.dependency_paths(store,{'id':'job'}, {})
 def test_unlisted_source_extension_is_pinned_and_missing_refused(self):
  with tempfile.TemporaryDirectory() as t:
   store=Mock();store.root=Path(t).resolve();master=store.root/'masters/hero.tif';master.parent.mkdir();master.write_bytes(b'master');released=[{'asset_id':'active','source':'masters/hero.tif'}]
   with patch('drive_delivery.delivery_files',return_value=released):self.assertIn(master,q.dependency_paths(store,{'id':'job'},{}))
   master.unlink()
   with patch('drive_delivery.delivery_files',return_value=released),self.assertRaisesRegex(ValueError,'Active backfill input missing'):q.dependency_paths(store,{'id':'job'}, {})
 def test_alias_and_parent_symlink_bind_rebinding_and_mutation(self):
  with tempfile.TemporaryDirectory() as t:
   root=Path(t).resolve();target=root/'real';target.mkdir();a=target/'code.py';a.write_bytes(b'code');other=root/'other.py';other.write_bytes(b'code');alias=root/'alias';alias.symlink_to(target,target_is_directory=True);p=alias/'code.py';first=q._record(p, allow_symlinks=True);self.assertEqual(first,q._record(p, allow_symlinks=True));self.assertTrue(first['links']);a.write_bytes(b'new');self.assertNotEqual(first,q._record(p, allow_symlinks=True));a.write_bytes(b'code');alias.unlink();alias.symlink_to(root,target_is_directory=True)
   self.assertNotEqual(first,q._record(p, allow_symlinks=True))
 def test_file_alias_equal_bytes_new_target_fails_binding(self):
  with tempfile.TemporaryDirectory() as t:
   root=Path(t).resolve();a=root/'a.py';b=root/'b.py';a.write_bytes(b'same');b.write_bytes(b'same');alias=root/'code.py';alias.symlink_to(a);before=q._record(alias, allow_symlinks=True)
   with self.assertRaisesRegex(ValueError,'authority symlink'):q._record(alias)
   alias.unlink();alias.symlink_to(b);self.assertNotEqual(before,q._record(alias, allow_symlinks=True))
if __name__=='__main__':unittest.main()

import json,sys,unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent));sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
from test_ordinary_fourth_retirement import OrdinaryFourthTests
import desktop_name_migration as migration
import scent_card_retirement as retirement

class NameOverlayTests(unittest.TestCase):
 setUp=OrdinaryFourthTests.setUp
 run_retirement=OrdinaryFourthTests.run_retirement
 def migrate(self,token,status='cloud_verified',mutate=None):
  with self.store.connect() as c:
   migration.init(c);b=json.loads(c.execute('SELECT body FROM desktop_transfers WHERE id=?',(token,)).fetchone()[0]);op={'remote_id':b['remote_id'],'parent_id':b['parent_id'],'sha256':b['sha256'],'job':b['job'],'asset_slot':b['slot'],'old_name':b['destination_name'],'new_name':b['destination_name'].replace('03b-studio-alternative','04-studio-with-box').replace('04-scent-list','06-scent-list')}
   if mutate:op.update(mutate)
   c.execute('INSERT INTO desktop_name_migrations VALUES(?,?,?,?,?,?)',('migration-'+token,'manifest',token,status,json.dumps({'operation':op}),'now'))
  old=Path(b['destination']);new=old.with_name(op['new_name']);old.rename(new)
  if token=='old-transfer':self.old=new;self.e['destination_name']=new.name;self.e['name_migration']={'id':'migration-'+token,'original_destination_name':b['destination_name']}
  else:self.newdest=new
  return b
 def test_verified_target_and_replacement_names_preserve_original_receipts(self):
  before=self.migrate('old-transfer');self.migrate('new-transfer');result=self.run_retirement(True);self.assertEqual(result['files'][0]['status'],'planned')
  with self.store.connect() as c:self.assertEqual(json.loads(c.execute("SELECT body FROM desktop_transfers WHERE id='old-transfer'").fetchone()[0]),before)
 def test_unverified_target_migration_holds(self):
  self.migrate('old-transfer','local_renamed');self.assertEqual(self.run_retirement(True)['files'][0]['status'],'held');self.assertTrue(self.old.exists())
 def test_unverified_replacement_migration_holds(self):
  self.migrate('new-transfer','local_renamed');self.assertEqual(self.run_retirement(True)['files'][0]['status'],'held')
 def test_changed_migration_owner_parent_hash_hold(self):
  for field,value in [('parent_id','other'),('sha256','0'*64),('remote_id','other'),('job','other')]:
   with self.subTest(field=field):
    # Set-up independent fixture per mutation without altering original receipts.
    with self.store.connect() as c:
     migration.init(c);c.execute('DELETE FROM desktop_name_migrations');b=json.loads(c.execute("SELECT body FROM desktop_transfers WHERE id='old-transfer'").fetchone()[0]);op={'remote_id':b['remote_id'],'parent_id':b['parent_id'],'sha256':b['sha256'],'job':b['job'],'asset_slot':b['slot'],'old_name':b['destination_name'],'new_name':'06-new.png'};op[field]=value;c.execute('INSERT INTO desktop_name_migrations VALUES(?,?,?,?,?,?)',('m','manifest','old-transfer','cloud_verified',json.dumps({'operation':op}),'now'))
    self.assertEqual(self.run_retirement(True)['files'][0]['status'],'held')
 def test_unbound_or_wrong_policy_migration_is_rejected(self):
  self.migrate('old-transfer');self.e.pop('name_migration')
  with self.assertRaises(ValueError):self.run_retirement(True)
  self.e['name_migration']={'id':'wrong','original_destination_name':'wrong'}
  with self.assertRaises(ValueError):self.run_retirement(True)
 def test_wrong_policy_migration_id_holds(self):
  self.migrate('old-transfer');self.e['name_migration']['id']='other';self.assertEqual(self.run_retirement(True)['files'][0]['status'],'held')
 def test_stale_pre_rename_policy_name_rejected(self):
  old=self.migrate('old-transfer');self.e['destination_name']=old['destination_name'];
  with self.assertRaises(ValueError):self.run_retirement(True)
 def test_verified_target_removal_uses_new_name_and_keeps_current_card(self):
  self.migrate('old-transfer');self.migrate('new-transfer');self.assertEqual(self.run_retirement()['files'][0]['status'],'local_retired');self.assertFalse(self.old.exists());self.assertTrue(self.newdest.exists())
if __name__=='__main__':unittest.main()

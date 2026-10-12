import unittest,tempfile,pathlib,json,hashlib,sys
from types import SimpleNamespace
from unittest.mock import patch
from contextlib import ExitStack
import sqlite3
sys.path.insert(0,str(pathlib.Path(__file__).resolve().parents[1]/'scripts'))
import campaign_file_holds as holds
import desktop_delivery as desktop
class HoldsTests(unittest.TestCase):
 def setUp(self):
  self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup);self.root=pathlib.Path(self.tmp.name);self.p=self.root/'audit.json';self.h='a'*64;self.other='b'*64;self.p.write_text(json.dumps({'results':[{'job':'j','new_sha256':self.h,'status':'free_coordinates','inventory_index':1},{'job':'j','new_sha256':self.other,'status':'matches_six_anchor'}]}));self.cfg={'desktop_delivery':{'fixed_logo_release_holds':{'revision':holds.REVISION,'basis':'User six fixed anchors, known oldfree candidate','audit':{'path':'audit.json','sha256':hashlib.sha256(self.p.read_bytes()).hexdigest()}}}};self.store=SimpleNamespace(root=self.root,inputs=lambda:({},self.cfg))
 def test_exact_known_bad_hash_only_and_no_expiry(self):
  self.assertIsNotNone(holds.held(self.root,self.cfg,'j',self.h));self.assertIsNone(holds.held(self.root,self.cfg,'other',self.h));self.assertIsNone(holds.held(self.root,self.cfg,'j',self.other));self.assertIsNone(holds.held(self.root,{},'j',self.h))
 def test_valid_sibling_is_retained_and_bad_is_explicit(self):
  assets=[{'asset_id':'bad','file':{'sha256':self.h}},{'asset_id':'good','file':{'sha256':self.other}}];allowed,excluded=holds.partition(self.root,self.cfg,'j',assets);self.assertEqual(allowed,[assets[1]]);self.assertEqual(excluded[0]['asset_id'],'bad');self.assertIn('Existing remote image is preserved',excluded[0]['reason'])
 def test_renamed_asset_identifier_cannot_reintroduce_same_bytes(self):
  allowed,excluded=holds.partition(self.root,self.cfg,'j',[{'asset_id':'new-alias','file':{'sha256':self.h}}]);self.assertFalse(allowed);self.assertEqual(excluded[0]['asset_id'],'new-alias')
 def test_plan_is_blocked_before_source_or_destination_touch(self):
  with self.assertRaisesRegex(ValueError,'Persistent r81'):desktop.plan_file(self.store,{'id':'j'},{'file':{'sha256':self.h}},self.root/'missing')
 def test_write_is_blocked_before_staging_or_db(self):
  with self.assertRaisesRegex(ValueError,'Persistent r81'):desktop.write_file(self.store,{'job':'j','sha256':self.h})
  self.assertFalse((self.root/'data').exists())
 def test_missing_changed_symlink_audit_fail_closed(self):
  self.p.write_text('{}')
  with self.assertRaises(ValueError):holds.partition(self.root,self.cfg,'j',[])
  self.p.unlink()
  with self.assertRaises(ValueError):holds.partition(self.root,self.cfg,'j',[])
 def test_malformed_policy_fails_closed(self):
  self.cfg['desktop_delivery']['fixed_logo_release_holds']['revision']='unknown'
  with self.assertRaises(ValueError):holds.partition(self.root,self.cfg,'j',[])
 def test_malformed_nested_descriptor_and_rows_raise_value_error(self):
  policy=self.cfg['desktop_delivery']['fixed_logo_release_holds'];original=policy['audit']
  for bad in ([], 'bad', {'path':1,'sha256':'x'}):
   policy['audit']=bad
   with self.subTest(bad=bad),self.assertRaises(ValueError):holds.partition(self.root,self.cfg,'j',[])
  policy['audit']=original
  for bad in ([], {'results':[1]}, {'results':['bad']}, {'results':[None]}):
   self.p.write_text(json.dumps(bad));policy['audit']['sha256']=hashlib.sha256(self.p.read_bytes()).hexdigest()
   with self.subTest(bad=bad),self.assertRaises(ValueError):holds.partition(self.root,self.cfg,'j',[])
 def test_later_normal_tick_skips_only_held_file_and_reports_partial(self):
  state=self.root/'data/state';state.mkdir(parents=True);(state/'folder-routes.json').write_text('{"routes":{}}')
  def connect():
   c=sqlite3.connect(self.root/'test.sqlite3');c.row_factory=sqlite3.Row;return c
  good={'asset_id':'good','file':{'sha256':self.other}};bad={'asset_id':'bad','file':{'sha256':self.h}};job={'id':'j','date':'2026-10-05','delivery_assets':[bad,good],'delivery_files':[bad,good]}
  store=SimpleNamespace(root=self.root,inputs=lambda:({'jobs':[]},self.cfg),connect=connect,state=lambda:{'jobs':[job]})
  returns={'desktop_name_migration.run':{'status':'disabled'},'obsolete_schedule_archive.run':{},'historical_logo_corrections.run':{},'read_schedule.read_schedule':{'jobs':[job]},'celebrity_library.sync_library':{},'category_delivery.sync':{},'scent_card_retirement.run':{}}
  with ExitStack() as stack:
   for name,value in returns.items():stack.enter_context(patch(name,return_value=value))
   for name,value in [('config_paths',(self.root,self.root/'source.xlsm')),('accepted',True),('source_matches',True),('destination',self.root),('bulk_correction_grant',None)]:stack.enter_context(patch.object(desktop,name,return_value=value))
   stack.enter_context(patch.object(desktop,'reconcile_ids'));stack.enter_context(patch.object(desktop.shutil,'which',return_value='/bin/ffprobe'));stack.enter_context(patch('delivery_schedule.eligibility',return_value={'status':'due'}))
   planner=stack.enter_context(patch.object(desktop,'plan_file',return_value={'job':'j','slot':'hero:square','sha256':self.other,'parent_id':'parent'}))
   result=desktop._tick(store,dry_run=True)
  self.assertEqual(planner.call_count,1);self.assertEqual(planner.call_args.args[2],good);self.assertEqual(result['jobs']['j']['status'],'planned_partial');self.assertEqual(result['jobs']['j']['persistent_file_exclusions'][0]['asset_id'],'bad')
if __name__=='__main__':unittest.main()

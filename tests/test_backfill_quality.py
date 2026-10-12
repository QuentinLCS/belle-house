import sys,unittest,tempfile,copy
from pathlib import Path
from contextlib import ExitStack
from unittest.mock import Mock,patch,MagicMock
sys.path[:0]=[str(Path(__file__).resolve().parents[1]/'scripts'),str(Path.cwd()/'scripts')]
import desktop_required_delivery as b
import normal_delivery_quality as q
class Tests(unittest.TestCase):
 def harness(self,stack,tmp,second=None,revoked=False):
  s=Mock();s.root=Path(tmp);s.connect.return_value=MagicMock()
  cfg={'desktop_delivery':{'required_deliverable_availability':{'enabled':True}},'automation_policy':{'authorization_basis':'approved'}};s.inputs.return_value=({},cfg)
  j={'id':'job','date':'2026-10-15','review_signature':'a'*64,'route':{'id':'parent'},'assets':[]};files=[{'asset_id':str(n),'file':{'sha256':str(n+1)*64}} for n in range(3)]
  req={'job':'job','signature':'a'*64,'config_sha256':'b'*64,'files':[{'asset_id':f['asset_id'],'sha256':f['file']['sha256']} for f in files]}
  def p(obj,name,**kw):return stack.enter_context(patch.object(obj,name,**kw))
  p(b.desktop,'uploads_enabled',return_value=True);p(b.desktop,'sha',return_value='b'*64);p(b.subprocess,'run',return_value=Mock(returncode=0));get=p(b.dd,'get_job',side_effect=[j,second or j]);p(b.dd,'delivery_files',return_value=files);p(b.desktop,'config_paths',return_value=(None,'source'));stack.enter_context(patch('read_schedule.read_schedule',return_value={'jobs':[j]}));p(b.desktop,'source_matches',return_value=True);p(b.automation_policy,'evaluate',return_value={'accepted':True,'status':'policy_accepted'});p(b.dd,'authorize_scope');p(b.dd,'enqueue');p(b.delivery_schedule,'eligibility',return_value={'status':'due'});accepted=p(b.desktop,'accepted',return_value=True);p(b.desktop,'destination',return_value=Path(tmp));p(b.desktop,'reconcile_ids');plan=p(b.desktop,'plan_file',side_effect=lambda st,j,a,d:{'sha256':a['file']['sha256'],'destination':str(Path(tmp)/a['asset_id']),'parent_id':'parent'});write=p(b.desktop,'write_file',return_value={});stack.enter_context(patch('campaign_file_holds.require_allowed'));p(q,'dependency_paths',return_value=set());p(q,'capture',return_value={});p(q,'conclude',return_value={'job':j});cur=p(q,'current',side_effect=[j,ValueError('revoked')] if revoked else None,return_value=j)
  return s,req,get,accepted,plan,write,cur
 def test_two_decorations_not_one_plus_each_write(self):
  with tempfile.TemporaryDirectory() as tmp,ExitStack() as st:
   s,r,g,a,p,w,c=self.harness(st,tmp);b.run(s,r)
   self.assertEqual((g.call_count,a.call_count,c.call_count,w.call_count),(2,1,3,3))
 def test_precapture_stale_signature_cannot_plan(self):
  with tempfile.TemporaryDirectory() as tmp,ExitStack() as st:
   s,r,g,a,p,w,c=self.harness(st,tmp,second={'id':'job','review_signature':'d'*64})
   with self.assertRaisesRegex(ValueError,'selection changed'):b.run(s,r)
   p.assert_not_called();w.assert_not_called()
 def test_midbatch_revocation_stops_next_write(self):
  with tempfile.TemporaryDirectory() as tmp,ExitStack() as st:
   s,r,g,a,p,w,c=self.harness(st,tmp,revoked=True)
   with self.assertRaisesRegex(ValueError,'revoked'):b.run(s,r)
   self.assertEqual(w.call_count,1)
 def test_owner_real_master_and_review_mutation_fail_closed(self):
  with tempfile.TemporaryDirectory() as tmp:
   s=Mock();s.root=Path(tmp).resolve();s.evidence.return_value={};master=s.root/'master.png';master.write_bytes(b'original');review=s.root/'data/state/reviews/job.json';review.parent.mkdir(parents=True);review.write_text('{}')
   with patch.object(q,'live_projection',return_value={}):
    for target in [master,review]:
     seal=q.capture(s,['job'],extra_paths={'job':[master]});q.verify(s,seal,'job');target.write_bytes(target.read_bytes()+b'changed')
     with self.assertRaisesRegex(ValueError,'authority changed'):q.verify(s,seal,'job')
 def test_dependency_recipe_true_master_is_pinned(self):
  with tempfile.TemporaryDirectory() as tmp:
   s=Mock();s.root=Path(tmp);m=s.root/'master.png';m.write_bytes(b'original');recipe=s.root/'recipe.json';recipe.write_text('{"source":{"path":"master.png"}}');job={'id':'job','delivery_files':[{'asset_id':'active','role':'studio','qa':{'recipe':{'path':'recipe.json'}}}], 'product_type':'perfume'}
   with patch('drive_delivery.delivery_files',return_value=job['delivery_files']):
    self.assertIn(m,q.dependency_paths(s,job,{}))
 def test_inventory_and_rejected_assets_do_not_expand(self):
  with tempfile.TemporaryDirectory() as tmp:
   s=Mock();s.root=Path(tmp);active=s.root/'recipe.json';inventory=s.root/'inventory.json';inventory.write_text('{"visual_reviews":[{"path":"missing-history.png"}]}');active.write_text('{"drive_reference_review":{"inventory_path":"inventory.json"}}')
   job={'id':'job','assets':[{'id':'rejected','master_path':'missing-rejected.png'}]}
   released=[{'asset_id':'active','recipe':{'path':'recipe.json'},'proof':{'path':'inventory.json'}}]
   with patch('drive_delivery.delivery_files',return_value=released):
    paths=q.dependency_paths(s,job,{})
   self.assertIn(active,paths);self.assertIn(inventory,paths);self.assertNotIn(s.root/'missing-history.png',paths);self.assertNotIn(s.root/'missing-rejected.png',paths)
if __name__=='__main__':unittest.main()

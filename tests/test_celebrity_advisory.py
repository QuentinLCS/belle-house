import unittest,sys,copy,tempfile,json,hashlib
from unittest.mock import patch
from pathlib import Path
from types import SimpleNamespace
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
import celebrity_advisory as ca,media_qa,celebrity_library
class TestAdvisory(unittest.TestCase):
 def setUp(self):
  self.cfg={'desktop_delivery':{'advisory_visual_qa':{'enabled':True,'authorization_basis':'User finishedimages'},'current_celebrity_advisory':{'enabled':True,'revision':ca.REVISION}}}
  self.a={'role':'celebrity','stage':'draft','file':{'sha256':'a'*64},'qa':{'status':'failed','sha256':'a'*64,'context':'ctx','known_defects':['text contrast']},'portrait_quality_ok':True,'portrait_fit':{'status':'passed'},'celebrity_advisory_gate':{'ok':True,'revision':ca.REVISION,'context':'ctx','sha256':'a'*64,'current_fit_authenticated':True}}
 def test_existing_policy_and_new_optin_both_required(self):
  self.assertTrue(ca.enabled(self.cfg));self.cfg['desktop_delivery']['advisory_visual_qa']['enabled']=False;self.assertFalse(ca.enabled(self.cfg))
 def test_failed_qa_delivers_advisory_but_remains_failed(self):
  before=copy.deepcopy(self.a);self.assertTrue(media_qa.release_ready(self.a,'ctx'));self.assertEqual(self.a,before)
 def test_pending_logo_wrapper_can_use_authenticated_gate(self):
  self.a['qa']['status']='pending';self.assertTrue(media_qa.release_ready(self.a,'ctx'))
 def test_stale_output_and_context_rejected(self):
  self.assertFalse(media_qa.release_ready(self.a,'new'));self.a['file']['sha256']='b'*64;self.assertFalse(media_qa.release_ready(self.a,'ctx'))
 def test_bad_portrait_and_feedback_rejected(self):
  self.a['portrait_quality_ok']=False;self.assertFalse(media_qa.release_ready(self.a,'ctx'));self.a['portrait_quality_ok']=True;self.a['comments']=['real user rejection'];self.assertFalse(media_qa.release_ready(self.a,'ctx'))
 def test_no_fit_authentication_rejected(self):
  self.a['celebrity_advisory_gate']['current_fit_authenticated']=False;self.assertFalse(media_qa.release_ready(self.a,'ctx'))
 def test_video_cannot_use_celebrity_gate(self):
  self.a['role']='video';self.assertFalse(media_qa.release_ready(self.a,'ctx'))
 def test_failed_or_pending_does_not_enter_library(self):
  j={'review_context':'ctx'};self.assertFalse(celebrity_library.qa_passed(j,self.a));self.a['qa']['status']='pending';self.assertFalse(celebrity_library.qa_passed(j,self.a))
 def test_disabled_or_noncurrent_never_evaluates_source(self):
  store=SimpleNamespace(root=Path('/unused'));self.cfg['desktop_delivery']['current_celebrity_advisory']['enabled']=False;self.assertFalse(ca.evaluate(store,{'id':'j'},self.a,'ctx',self.cfg)['ok'])
 def test_unpassed_portrait_stops_before_source_io(self):
  self.a['portrait_quality_ok']=False;self.assertFalse(ca.evaluate(SimpleNamespace(root=Path('/unused')),{'id':'j'},self.a,'ctx',self.cfg)['ok'])
 def test_evaluate_rejects_uninspected_profile_and_changed_output_size(self):
  with tempfile.TemporaryDirectory() as td:
   root=Path(td);(root/'config').mkdir();(root/'config/export-profiles.json').write_text('{"profiles":{}}')
   quality={'status':'passed','source_sha256':'source','crops':{'square':{'crop_box_pixels':[0,0,100,100],'output_size':[100,100]}}}
   store=SimpleNamespace(root=root,evidence=lambda jid:{'celebrity_assessment':{'portrait_source':{'source':'original.png'}}})
   base={'output_sha256':'a'*64,'source_sha256':'source','profile':'square','geometry':{'crop_box_pixels':[0,0,100,100],'output_size':[100,100],'upscaled':False}}
   for changed in [dict(base,profile='uninspected'),dict(base,geometry={**base['geometry'],'output_size':[200,200]})]:
    (root/'manifest.json').write_text(json.dumps({'exports':[changed]}));asset={**self.a,'export_manifest':'manifest.json','export_profile':changed['profile']}
    with patch('portrait_quality.assess',return_value=quality),patch('portrait_quality.asset_matches',return_value=True):
     gate=ca.evaluate(store,{'id':'j'},asset,'ctx',self.cfg)
    self.assertFalse(gate['ok']);self.assertIn('Exact inspected portrait profile',gate['issues'][0])
 def evaluate_fixture(self,change=None,source_ok=True):
  with tempfile.TemporaryDirectory() as td:
   root=Path(td);(root/'config').mkdir();(root/'outputs').mkdir();(root/'config/export-profiles.json').write_text('{"profiles":{}}')
   output=root/'outputs/card.png';output.write_bytes(b'exact fixture output');digest=hashlib.sha256(output.read_bytes()).hexdigest()
   source='b'*64;quality={'status':'passed','source_sha256':source,'crops':{'square':{'crop_box_pixels':[0,0,100,100],'output_size':[100,100]}}}
   fit={'visual_review':{'status':'passed','source_sha256':source,'assessment_revision':'r1','checked_at':'2026-10-04T00:00:00+00:00',**{k:'Actual prior inspected observation'for k in ['palette','wardrobe_expression','setting','lighting','perfume_mood']}}}
   asset={'role':'celebrity','stage':'draft','asset_id':'card','path':'outputs/card.png','file':{'sha256':digest},'export_profile':'square','export_manifest':'manifest.json','portrait_quality_ok':True,'portrait_fit_receipt':'outputs/fit.json','qa':{'status':'failed','sha256':digest,'context':'ctx','checked_at':'old-inspection-time','notes':'Text contrast failed','known_defects':['contrast']}}
   manifest={'exports':[{'output_sha256':digest,'source_sha256':source,'profile':'square','geometry':{'crop_box_pixels':[0,0,100,100],'output_size':[100,100],'upscaled':False}}]}
   if change:change(asset,fit,quality,manifest)
   (root/'outputs/fit.json').write_text(json.dumps(fit));(root/'manifest.json').write_text(json.dumps(manifest))
   store=SimpleNamespace(root=root,evidence=lambda jid:{'celebrity_assessment':{'portrait_source':{'source':'original.png'}},'scent_assessment':{'revision':'r1'}})
   before=copy.deepcopy(asset)
   with patch('portrait_quality.assess',return_value=quality),patch('portrait_quality.asset_matches',return_value=True),patch('drive_delivery.source_cleared',return_value=source_ok):result=ca.evaluate(store,{'id':'j'},asset,'ctx',self.cfg)
   self.assertEqual(asset,before);return result
 def test_evaluate_success_preserves_failed_card(self):
  g=self.evaluate_fixture();self.assertTrue(g['ok'],g);self.assertFalse(g['visual_qa_passed']);self.assertEqual(g['qa_status_preserved'],'failed')
 def test_evaluate_rejects_source_provenance_false(self):
  self.assertFalse(self.evaluate_fixture(source_ok=False)['ok'])
 def test_evaluate_rejects_stale_fit_revision_and_source(self):
  for field in ['assessment_revision','source_sha256']:
   def change(a,f,q,m):f['visual_review'][field]='stale'
   g=self.evaluate_fixture(change);self.assertFalse(g['ok']);self.assertIn('fit',g['issues'][0])
 def test_evaluate_rejects_missing_inspected_profile(self):
  def change(a,f,q,m):q['crops']={}
  self.assertFalse(self.evaluate_fixture(change)['ok'])
if __name__=='__main__':unittest.main()

import tempfile,unittest
from pathlib import Path
from contextlib import ExitStack
from unittest.mock import patch
from tests.test_desktop_delivery import Store
import desktop_delivery as desktop

class QualityIsolationTests(unittest.TestCase):
 def exercise(self,error,capture=False):
  with tempfile.TemporaryDirectory() as tmp:
   store=Store(Path(tmp));state=store.root/'data/state';state.mkdir(parents=True);(state/'folder-routes.json').write_text('{"routes":{}}')
   jobs=[{'id':str(i),'date':f'2026-10-{12+i:02d}','brief_revision':'r'} for i in range(2)];cfg={'automatic_upload_enabled':True,'desktop_delivery':{'enabled':True}}
   store.inputs=lambda:({'jobs':[]},cfg);store.state=lambda:{'jobs':jobs};planned=[]
   with ExitStack() as stack:
    for target,value in [('desktop_delivery.shutil.which','ffprobe'),('desktop_delivery.config_paths',(store.root,store.root/'schedule.xlsm')),('desktop_name_migration.run',{'status':'disabled'}),('obsolete_schedule_archive.run',{}),('historical_logo_corrections.run',{}),('assignment_delivery_source.snapshot',{'expected':{j['id']:j for j in jobs},'held_dates':{}}),('assignment_delivery_source.owner_matches',True),('desktop_delivery.source_matches',True),('desktop_delivery.reconcile_ids',None),('desktop_delivery.accepted',True),('desktop_delivery.delivery_schedule.eligibility',{'status':'due'}),('desktop_delivery.destination',store.root),('desktop_delivery.dd.delivery_files',[{'id':'photo'}]),('desktop_delivery.bulk_correction_grant',None),('celebrity_library.sync_library',{}),('category_delivery.sync',{}),('normal_delivery_quality.capture',{})]:stack.enter_context(patch(target,return_value=value))
    stack.enter_context(patch('normal_delivery_quality.conclude',side_effect=[error,{}]))
    if capture:stack.enter_context(patch('normal_delivery_quality.capture',side_effect=error))
    plan=stack.enter_context(patch.object(desktop,'plan_file',side_effect=lambda s,j,a,d:planned.append(j['id']) or {'job':j['id']}))
    if capture:
     with self.assertRaises(type(error)):desktop._tick(store,dry_run=True)
     plan.assert_not_called();return
    r=desktop._tick(store,dry_run=True)
   self.assertEqual(planned,['1']);self.assertEqual(r['jobs']['0'],{'status':'held_quality_preflight','reason':str(error)});self.assertEqual(r['jobs']['1']['changed_files'],1)
 def test_bad_quality_holds_only_its_job(self):
  for error in (ValueError('Normal job authentic reference missing'),OSError('Reference unreadable')):
   with self.subTest(error=error):self.exercise(error)
 def test_global_capture_error_still_propagates(self):self.exercise(ValueError('Global authority changed'),capture=True)

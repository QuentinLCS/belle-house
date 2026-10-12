"""Video exports use authenticated video plans, never image request bindings."""
import copy
import json
import subprocess
import unittest
from unittest.mock import patch
from tests import test_handbag_video as video_fixture
import export_media
from seedance import sha


class HandbagVideoExport(unittest.TestCase):
    setUp=video_fixture.HandbagVideo.setUp
    tearDown=video_fixture.HandbagVideo.tearDown
    bag=video_fixture.HandbagVideo.bag
    components=video_fixture.HandbagVideo.components

    def prepared(self):
        plan=self.bag();self.path.write_text(json.dumps(plan))
        self.cfg.setdefault('video_source_policy',{})['default_export_profiles']=['story']
        (self.root/'config/workflow.json').write_text(json.dumps(self.cfg))
        source=self.root/'native.mp4'
        subprocess.run(['ffmpeg','-v','error','-f','lavfi','-i','color=c=gray:s=96x128:r=24:d=4','-c:v','libx264','-pix_fmt','yuv420p',str(source)],check=True)
        item={'id':'bag-video','source':'native.mp4','profiles':['story'],
              'video_source_plan':{'path':'plan.json','sha256':sha(self.path)},
              'video_source_master':{'path':'native.mp4','sha256':sha(source)},
              'protected_box':[.3,.35,.7,.65]}
        spec={'job':plan['job_id'],'output_dir':'rendered','assets':[item]}
        path=self.root/'export-spec.json';path.write_text(json.dumps(spec))
        return path,spec

    def test_authenticated_video_plan_propagates_type_without_image_binding(self):
        path,spec=self.prepared()
        with patch.object(export_media,'ROOT',self.root):
            plan=export_media.build_plan(path)
        entry=plan['exports'][0]
        self.assertEqual(entry['product_type'],'handbag')
        self.assertEqual(entry['video_source_plan'],spec['assets'][0]['video_source_plan'])
        self.assertEqual(entry['video_source_master'],spec['assets'][0]['video_source_master'])
        self.assertNotIn('generation_binding',entry)

    def test_forged_scope_missing_plan_wrong_master_and_downgrade_rejected(self):
        path,spec=self.prepared()
        for change in ('scope','no_plan','master','downgrade','image_binding','stale_plan'):
            bad=copy.deepcopy(spec);item=bad['assets'][0];item['product_type']='handbag'
            if change=='scope':bad['job']='another-job'
            if change=='no_plan':item.pop('video_source_plan')
            if change=='master':item['video_source_master']['sha256']='0'*64
            if change=='downgrade':item['product_type']='perfume'
            if change=='image_binding':item['generation_binding']='fake.json'
            if change=='stale_plan':item['video_source_plan']['sha256']='0'*64
            path.write_text(json.dumps(bad))
            with self.subTest(change=change),patch.object(export_media,'ROOT',self.root),self.assertRaises(ValueError):
                export_media.build_plan(path)

if __name__=='__main__':unittest.main()

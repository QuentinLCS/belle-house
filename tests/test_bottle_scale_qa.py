import copy
import hashlib
import json
from pathlib import Path
import sys
import tempfile
import unittest
from PIL import Image
sys.path.insert(0, str(Path(__file__).resolve().parents[1]/'scripts'))
import bottle_scale_qa as scale
import export_media


def crop(box=(0,0,1000,1000), size=(1000,1000)):
    return {'fit':'crop','crop_box_pixels':list(box),'output_size':list(size),
            'scaled_content_size':list(size),'offset':[0,0]}


class GeometryTests(unittest.TestCase):
    def test_actual_rejected_prada_square(self):
        # Exact r68-r2 Prada manifest measured box and actual square crop.
        box=[620/1448,414/1086,841/1448,689/1086]
        result=scale.inspect_geometry([1448,1086],box,crop((188,0,1274,1086),(1440,1440)))
        self.assertAlmostEqual(result['prominence_fraction'],275/1086)
        self.assertFalse(result['passed'])
        with self.assertRaisesRegex(ValueError,'Bottle too small'):
            scale.require_prominence([1448,1086],box,crop((188,0,1274,1086),(1440,1440)))

    def test_horizontal_bottle_passes_square_story_and_wide(self):
        source=[1448,1086]; box=[.32,.43,.68,.57]
        for target in ([1440,1440],[1440,2560],[2880,1440],[2560,1440]):
            g=export_media.geometry(source,target,box,subject_box=box)
            self.assertTrue(scale.require_prominence(source,box,g)['passed'])

    def test_uses_actual_crop_not_source(self):
        result=scale.require_prominence([2000,1000],[.375,.25,.625,.75],crop((500,0,1500,1000)))
        self.assertEqual(result['width_fraction'],.5)

    def test_clipped_box_advisory_cannot_pass(self):
        g=crop((300,0,700,1000),(400,1000));g['subject_crop_advisory']={'enabled':True}
        with self.assertRaisesRegex(ValueError,'whole measured bottle'):
            scale.require_prominence([1000,1000],[.1,.2,.9,.8],g)

    def test_bad_numbers_bounds_geometry_and_policy(self):
        for box in ([True,.2,.8,.8],[float('nan'),.2,.8,.8],[0,.2,float('inf'),.8],[.8,.2,.2,.8],None):
            with self.subTest(box=box), self.assertRaises(ValueError):
                scale.require_prominence([1000,1000],box,crop())
        for g in (crop((-1,0,999,1000)),crop((0,0,0,1000)),crop(size=(1000,800))):
            with self.assertRaises(ValueError):scale.require_prominence([1000,1000],[.2,.2,.8,.8],g)
        for policy in ({'revision':'unknown'},{'revision':scale.REVISION,'minimum_fraction':.01}):
            with self.assertRaises(ValueError):scale.require_prominence([1000,1000],[.2,.2,.8,.8],crop(),policy)


class GateTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
        self.root=Path(self.tmp.name);self.source=self.root/'source.png'
        Image.new('RGB',(1000,1000),'blue').save(self.source)
        self.master=hashlib.sha256(self.source.read_bytes()).hexdigest()
        self.policy={'revision':scale.REVISION,'enforce':True,'legacy_master_sha256s':[]}
        self.context={'revision':'new'};self.job={'id':'test'}
        self.entry={'source':str(self.source),'source_sha256':self.master,'output_sha256':'output',
                    'source_info':{'size':[1000,1000]},'geometry':crop()}
        self.entry['geometry']['subject_centering']={'source_box_pixels':[250,250,750,750]}
        self.asset={'role':'hero','master_sha256':self.master,'export_manifest':'manifest.json','file':{'sha256':'output'},
                    'qa':{'observed':{'bottle_scale':{'master_sha256':self.master,'source_size':[1000,1000],
                        'source_box_pixels':[250,250,750,750],'reviewer':'independent-agent','checked_at':'2026-10-03T00:00:00Z',
                        'independent_review':True}}}}
        self.save()
    def save(self):
        path=self.root/'manifest.json'
        path.write_text(json.dumps({'exports':[self.entry]}))
        self.asset['qa']['observed']['bottle_scale']['export_manifest_sha256']=hashlib.sha256(path.read_bytes()).hexdigest()
    def gate(self):return scale.evaluate(self.root,self.job,self.asset,self.context,self.policy)
    def test_new_asset_cannot_omit_independent_measurement(self):
        self.assertTrue(self.gate()['ok'])
        self.asset['qa']={}
        self.assertFalse(self.gate()['ok'])
    def test_frozen_master_only_grandfather(self):
        self.policy['legacy_master_sha256s']=[self.master];self.asset['qa']={}
        self.assertFalse(scale.required(self.policy,self.job,self.asset))
        self.asset['master_sha256']='new'
        self.assertTrue(scale.required(self.policy,self.job,self.asset))
        self.assertFalse(self.gate()['ok'])
    def test_inflated_box_fails_independent_comparison(self):
        self.entry['geometry']['subject_centering']['source_box_pixels']=[100,100,900,900];self.save()
        self.assertIn('disagree',self.gate()['issues'][0])
    def test_actual_source_size_and_bytes_checked(self):
        self.entry['source_info']['size']=[2000,2000];self.save()
        self.assertIn('dimensions',self.gate()['issues'][0])
        self.entry['source_info']['size']=[1000,1000];self.save()
        Image.new('RGB',(1000,1000),'red').save(self.source)
        self.assertIn('bytes changed',self.gate()['issues'][0])
    def test_mutated_manifest_needs_new_independent_review(self):
        path=self.root/'manifest.json'
        path.write_text(path.read_text()+' ')
        self.assertIn('exact export geometry',self.gate()['issues'][0])

    def test_changed_crop_is_recomputed(self):
        self.entry['geometry']['crop_box_pixels']=[300,0,1300,1000];self.save()
        self.assertFalse(self.gate()['ok'])
    def test_release_binds_current_file_and_context(self):
        self.asset['bottle_scale_qa_required']=True;self.asset['bottle_scale_qa_gate']=self.gate()
        self.assertTrue(scale.release_ready(self.asset,self.context))
        self.assertFalse(scale.release_ready(self.asset,{'revision':'changed'}))
        self.asset['file']['sha256']='changed'
        self.assertFalse(scale.release_ready(self.asset,self.context))
    def test_optional_export_policy_blocks_small_new_photo_and_allows_historical_replay(self):
        spec={'output_dir':'exports','profiles':['square'],'assets':[{
            'id':'hero','source':'source.png','campaign_image_role':'hero',
            'subject_box':[.4,.4,.6,.6],'protected_box':[.4,.4,.6,.6],
            'bottle_scale_policy':{'revision':scale.REVISION}}]}
        path=self.root/'spec.json';path.write_text(json.dumps(spec))
        with self.assertRaisesRegex(ValueError,'Bottle too small'):
            export_media.build_plan(path)
        del spec['assets'][0]['bottle_scale_policy'];path.write_text(json.dumps(spec))
        self.assertEqual(len(export_media.build_plan(path)['exports']),1)

    def test_valid_policy_plan_renders_and_records_exact_measurement(self):
        spec={'output_dir':'exports','profiles':['square'],'assets':[{
            'id':'hero','source':'source.png','campaign_image_role':'hero',
            'subject_box':[.25,.25,.75,.75],'protected_box':[.25,.25,.75,.75],
            'bottle_scale_policy':{'revision':scale.REVISION}}]}
        path=self.root/'spec.json';path.write_text(json.dumps(spec))
        plan=export_media.build_plan(path)
        export_media.execute(plan)
        self.assertTrue((self.root/'exports/hero-square.png').is_file())
        self.assertEqual(plan['exports'][0]['bottle_scale_measurement']['prominence_fraction'],.5)

    def test_render_recomputes_and_rejects_forged_receipt(self):
        self.entry.update(campaign_image_role='hero',bottle_scale_policy={'revision':scale.REVISION},
                          bottle_scale_measurement={'passed':True},source_info={'kind':'image','size':[1000,1000]})
        with self.assertRaisesRegex(ValueError,'measurement changed'):
            export_media.render(self.entry,self.root/'render.png')
        self.assertFalse((self.root/'render.png').exists())

if __name__=='__main__':unittest.main()

class AdvisoryReleaseTests(GateTests):
    def mark(self):
        self.asset['bottle_scale_qa_required']=True
        self.asset['visual_qa_advisory']={'enabled':True,'authorization_basis':'User asks delivery of finished ordinary crops with truthful defects'}
        self.asset['bottle_scale_qa_gate']=self.gate()
        return self.asset['bottle_scale_qa_gate']
    def test_small_valid_measurement_stays_failed_but_advisory_releases(self):
        self.entry['geometry']['subject_centering']['source_box_pixels']=[400,400,600,600]
        self.asset['qa']['observed']['bottle_scale']['source_box_pixels']=[400,400,600,600];self.save()
        g=self.mark();self.assertFalse(g['ok']);self.assertTrue(g['advisory_visual_failure']);self.assertTrue(scale.release_ready(self.asset,self.context))
        self.asset.pop('visual_qa_advisory');self.assertFalse(scale.release_ready(self.asset,self.context))
    def test_missing_measurement_never_becomes_advisory(self):
        self.asset['qa']={};g=self.mark();self.assertFalse(g['ok']);self.assertNotIn('advisory_visual_failure',g);self.assertFalse(scale.release_ready(self.asset,self.context))
    def test_clipping_needs_actual_explicit_export_optin(self):
        from unittest.mock import patch
        box=[.1,.2,.9,.8]
        self.asset['qa']['observed']['bottle_scale']['source_box_pixels']=[100,200,900,800]
        with patch.object(export_media,'advisory_crop_enabled',return_value=True):
            self.entry['geometry']=export_media.geometry([1000,1000],[400,1000],box,subject_box=box,allow_peripheral_crop=True,allow_subject_crop_advisory=True)
            self.save();g=self.mark();self.assertFalse(g['ok']);self.assertTrue(g['advisory_visual_failure']);self.assertTrue(scale.release_ready(self.asset,self.context))
            self.entry['geometry'].pop('subject_crop_advisory');self.save();g=self.mark();self.assertFalse(scale.release_ready(self.asset,self.context));self.assertNotIn('advisory_visual_failure',g)
    def test_wrong_geometry_or_observation_cannot_be_advisory(self):
        self.entry['geometry']['crop_box_pixels']=[-1,0,999,1000];self.save();self.mark();self.assertFalse(scale.release_ready(self.asset,self.context))
        self.entry['geometry']=crop();self.entry['geometry']['subject_centering']={'source_box_pixels':[100,100,900,900]};self.save();self.mark();self.assertFalse(scale.release_ready(self.asset,self.context))
    def test_advisory_cannot_transfer_to_cards_video_or_handbags(self):
        self.test_small_valid_measurement_stays_failed_but_advisory_releases()
        self.asset['visual_qa_advisory']={'enabled':True,'authorization_basis':'explicit'}
        for role in ('video','notes'):
            self.asset['role']=role;self.assertFalse(scale.release_ready(self.asset,self.context))
        self.asset['role']='hero';self.asset['product_type']='handbag';self.assertFalse(scale.release_ready(self.asset,self.context))
    def test_advisory_still_binds_exact_sha_context_policy(self):
        self.test_small_valid_measurement_stays_failed_but_advisory_releases();self.asset['visual_qa_advisory']={'enabled':True,'authorization_basis':'explicit'}
        self.assertFalse(scale.release_ready(self.asset,{'revision':'different'}))
        self.asset['file']['sha256']='changed';self.assertFalse(scale.release_ready(self.asset,self.context))

class JobHandbagRegression(AdvisoryReleaseTests):
    def test_job_handbag_cannot_use_missing_asset_type_to_gain_advisory(self):
        self.job['product_type']='handbag'
        self.entry['geometry']['subject_centering']['source_box_pixels']=[400,400,600,600]
        self.asset['qa']['observed']['bottle_scale']['source_box_pixels']=[400,400,600,600];self.save()
        g=self.mark();self.assertFalse(g['ok']);self.assertNotIn('advisory_visual_failure',g);self.assertFalse(scale.release_ready(self.asset,self.context))

    def test_invalid_job_category_stays_hard_error(self):
        self.job['product_type']='unknown-thing';g=self.mark();self.assertFalse(g['ok']);self.assertNotIn('advisory_visual_failure',g)
    def test_explicit_job_asset_disagreement_stays_hard_error(self):
        self.job['product_type']='perfume';self.asset['product_type']='handbag';g=self.mark();self.assertFalse(g['ok']);self.assertNotIn('advisory_visual_failure',g)

    def test_explicit_null_job_category_stays_hard_error(self):
        self.job['product_type']=None;g=self.mark();self.assertFalse(g['ok']);self.assertNotIn('advisory_visual_failure',g)

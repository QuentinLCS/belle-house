"""Read-only integration fixtures from the actual reviewed Bright/YSL story files."""
import copy
import json
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

ROOT=Path('/Users/quentin/Projects/Github/Belle House')
STAGED=Path(__file__).resolve().parents[1]/'scripts'
sys.path.insert(0,str(ROOT/'scripts'));sys.path.insert(0,str(STAGED))
import story_byte_reuse as reuse
import image_request
import image_qa
import bottle_scale_qa


def case(job_id):
    review=json.loads((ROOT/'data/state/reviews'/f'{job_id}.json').read_text())
    a=copy.deepcopy(next(x for x in review['assets'] if x['id']==job_id+'-dedicated-still-story-r1'))
    path=ROOT/'data/references/next-week-20261009/story-alias-metadata-r1'/f'{job_id}-story-asset-patch-r1.json'
    if not path.exists():path=ROOT/'outputs/next-week-20261009/story-alias-source-role-r1'/f'{job_id}-qa-provenance-patch.json'
    patch=json.loads(path.read_text())['assets'][0]
    a['story_byte_reuse_revision']=reuse.REVISION
    a.update(copy.deepcopy(patch))
    if job_id in ('2026-10-18-morning','2026-10-16-evening--hermes-ambre-narguile'):a['source_photo_role']='studio'
    a['asset_id']=a['id'];a['file']={'sha256':a['qa']['sha256']}
    queue=json.loads((ROOT/'data/queue.json').read_text());jobs=queue if isinstance(queue,list) else queue['jobs']
    j=copy.deepcopy(next(x for x in jobs if x['id']==job_id))
    for key in ('handbag_identity','jewelry_identity','photo_workflow_revision','photo_set_revision','delivery_naming_revision'):
        if review.get(key) is not None:j[key]=copy.deepcopy(review[key])
    c=image_request.verify_chain(a['generation_binding'],root=ROOT,expected_master_sha256=a['master_sha256'])
    return j,a,c,a['qa']['context']

class StoryReuse(unittest.TestCase):
    def test_actual_bright_and_ysl_complete_output_proofs(self):
        for job_id,role in [('2026-10-12-morning','studio'),('2026-10-12-midday','studio_fifth')]:
            with self.subTest(job=job_id):
                j,a,c,ctx=case(job_id)
                proof=reuse.verify(ROOT,j,a,c,ctx)
                self.assertEqual(proof['source_photo_role'],role)
                self.assertEqual(image_qa.source_photo_role(a),role)
                policy=json.loads((ROOT/'config/workflow.json').read_text())['image_qa_policy']
                provenance=image_qa.provenance_ready(ROOT,j,a,ctx,policy,{})
                self.assertTrue(provenance['ok'],provenance['issues'])
                gate=bottle_scale_qa.evaluate(ROOT,j,a,ctx,{'enforce':True,'revision':'bottle-scale-r1'})
                self.assertTrue(gate['ok'],gate['issues']);self.assertEqual(gate['mode'],'independent_exact_byte_story_reuse')
                if role=='studio_fifth':self.assertNotIn('body_box_pixels',a['qa']['observed']['bottle_scale'])
    def test_actual_hermes_and_anise_source_shapes(self):
        for job in ('2026-10-18-morning','2026-10-16-evening--hermes-ambre-narguile'):
            with self.subTest(job=job):
                j,a,c,ctx=case(job);proof=reuse.verify(ROOT,j,a,c,ctx)
                self.assertEqual(proof['source_photo_role'],'studio')
                policy=json.loads((ROOT/'config/workflow.json').read_text())['image_qa_policy']
                provenance=image_qa.provenance_ready(ROOT,j,a,ctx,policy,{})
                self.assertTrue(provenance['ok'],provenance['issues'])
                gate=bottle_scale_qa.evaluate(ROOT,j,a,ctx,{'enforce':True,'revision':'bottle-scale-r1'})
                self.assertTrue(gate['ok'],gate['issues'])
                bad=copy.deepcopy(a);bad['qa']['source_qa']['sha256']='0'*64
                with self.assertRaises(ValueError):reuse.verify(ROOT,j,bad,c,ctx)
    def test_compatible_shapes_reject_wrong_union_or_request_binding(self):
        original_document=reuse.document
        for job in ('2026-10-18-morning','2026-10-16-evening--hermes-ambre-narguile'):
            j,a,c,ctx=case(job)
            def changed(root,pin):
                doc=original_document(root,pin)
                if job=='2026-10-18-morning' and doc.get('master_sha256')==a['master_sha256'] and 'protected_box' in doc and 'ordinary' in doc:doc['protected_box']=[0,0,10,10]
                if job.startswith('2026-10-16') and pin==a['qa']['source_qa']:doc['binding']['sha256']='0'*64
                return doc
            with patch.object(reuse,'document',side_effect=changed):
                with self.assertRaises(ValueError):reuse.verify(ROOT,j,a,c,ctx)
    def test_changed_output_master_role_or_source_id_rejected(self):
        j,a,c,ctx=case('2026-10-12-midday')
        for mutate in [lambda x:x['file'].update(sha256='0'*64),lambda x:x.update(master_sha256='0'*64),lambda x:x.update(source_photo_role='hero'),lambda x:x.update(byte_reuse_source_asset='unrelated')]:
            altered=copy.deepcopy(a);mutate(altered)
            with self.assertRaises(ValueError):reuse.verify(ROOT,j,altered,c,ctx)
    def test_missing_critical_check_context_or_markers_rejected(self):
        j,a,c,ctx=case('2026-10-12-midday')
        for mutate in [lambda x:x['qa']['checks'].update(full_frame_crop=False),lambda x:x['qa'].update(critical_findings=['clipped chain']),lambda x:x['qa'].update(context='stale'),lambda x:x.pop('photo_set_revision')]:
            altered=copy.deepcopy(a);mutate(altered)
            with self.assertRaises(ValueError):reuse.verify(ROOT,j,altered,c,ctx)
    def test_changed_original_pin_and_non_standalone_profile_rejected(self):
        j,a,c,ctx=case('2026-10-12-morning')
        for mutate in [lambda x:x['qa']['byte_reuse_evidence']['original_visual_qa_patch'].update(sha256='0'*64),lambda x:x.update(required_export_profiles=['square','story'])]:
            altered=copy.deepcopy(a);mutate(altered)
            with self.assertRaises(ValueError):reuse.verify(ROOT,j,altered,c,ctx)
    def test_legacy_hero_byte_alias_does_not_enter_new_gate(self):
        legacy={'role':'story','source_photo_role':'hero','byte_reuse_source_asset':'existing-hero-story','qa':{'byte_reuse_evidence':{'source_asset_id':'existing-hero-story'}}}
        self.assertFalse(reuse.claimed(legacy))
        self.assertEqual(image_qa.source_photo_role(legacy),'hero')
        unknown=copy.deepcopy(legacy);unknown['story_byte_reuse_revision']='unknown'
        self.assertFalse(reuse.claimed(unknown))
    def test_legacy_story_default_and_unbound_alias_fail_closed(self):
        self.assertEqual(image_qa.source_photo_role({'role':'story'}),'hero')
        j,a,c,ctx=case('2026-10-12-morning');a.pop('generation_binding')
        gate=image_qa.provenance_ready(ROOT,j,a,ctx,{'revision':'image-observed-qa-r1'}, {})
        self.assertFalse(gate['ok']);self.assertIn('Story byte reuse requires authenticated generation evidence',gate['issues'])
    def test_scale_alias_invalid_proof_does_not_fall_back(self):
        j,a,c,ctx=case('2026-10-12-midday');a['source_photo_role']='hero'
        gate=bottle_scale_qa.evaluate(ROOT,j,a,ctx,{'enforce':True,'revision':'bottle-scale-r1'})
        self.assertFalse(gate['ok']);self.assertTrue(any('source role/job differs' in e for e in gate['issues']))

if __name__=='__main__':unittest.main()

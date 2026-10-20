"""First-try handbag video delivery replays the r143 source gate (handbag_video.gate), source only.

Manifest validation (first_try_delivery.asset) and the before-write recheck refuse a handbag video whose canonical
originals (sent or not), plan, composition, review identity/assessment or provider-to-working frames changed. Failed
or missing visual QA stays advisory (r113): no visual pass is required or claimed.
"""
import copy
import json
import subprocess
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/'scripts'))
sys.path.insert(0, str(Path(__file__).resolve().parent))
from PIL import Image
import test_handbag_video_inputs as base_tests  # module import: its own test class is not collected twice
import first_try_delivery as ftd
import handbag_video
import handbag_video_inputs as selected_inputs
from seedance import sha

DEFECTS = ['Independent final-output QA failed: strap leaves the planned safe box; no quality pass claimed.']


def ffmpeg(*args):
    subprocess.run(['ffmpeg', '-v', 'error', '-y', *map(str, args)], check=True)


class FirstTryHandbagVideoSourceGate(unittest.TestCase):
    _base = base_tests.SelectedHandbagInputs
    tearDown = _base.tearDown

    def setUp(self):
        self._base.setUp(self); self.root = self.root.resolve(); self.path = self.path.resolve()  # first-try pins resolved paths
    original = _base.original; identity = _base.identity; bag_plan = _base.bag_plan; composition = _base.composition

    def pinned(self, path):
        return {'path': str(Path(path).relative_to(self.root)), 'sha256': sha(path)}

    def build(self, working_colour=None):
        """The selected-input plan, its submitted composition, a provider master, its normalized working master,
        one exported story member, the binding, the review and the first-try record."""
        p = self.bag_plan(); self.path.write_text(json.dumps(p))
        (self.root/'submitted-composition.json').write_text(json.dumps(self.composition(p)))
        out = self.root/'outputs/v'; out.mkdir(parents=True, exist_ok=True)
        raw, working, story = out/'raw.mp4', out/'work.mp4', out/'story.mp4'
        frames = round(p['parameters']['duration']*24)
        ffmpeg('-f', 'lavfi', '-i', f'testsrc=s=96x128:r=24:d={(frames+1)/24}', '-f', 'lavfi', '-i', 'sine=d=5',
               '-shortest', '-c:v', 'libx264', '-qp', '0', '-pix_fmt', 'yuv420p', '-c:a', 'aac', raw)
        source = ['-i', raw] if working_colour is None else ['-f', 'lavfi', '-i', f'color=c={working_colour}:s=96x128:r=24:d={frames/24}', '-i', raw]
        ffmpeg(*source, '-map', '0:v:0', '-map', f'{0 if working_colour is None else 1}:a:0', '-frames:v', frames,
               '-c:v', 'libx264', '-qp', '0', '-pix_fmt', 'yuv420p', '-c:a', 'aac', '-t', frames/24, working)
        ffmpeg('-i', working, '-f', 'lavfi', '-i', 'sine=d=5', '-map', '0:v:0', '-map', '1:a:0', '-t', 4.8,
               '-c:v', 'libx264', '-pix_fmt', 'yuv420p', '-c:a', 'aac', story)
        from export_media import probe
        self.manifest = out/'manifest.json'
        self.manifest.write_text(json.dumps({'exports': [{'profile': 'story', 'filename': 'story.mp4', 'source': str(working),
            'source_sha256': sha(working), 'output_sha256': sha(story), 'output_info': probe(story),
            'geometry': {'fit': 'crop', 'source_box': [0, 0, 96, 128]}, 'ending': {'fade_start_seconds': 2.4},
            'submitted_composition_sha256': sha(self.root/'submitted-composition.json')}]}))
        (out/'submission.json').write_text(json.dumps({'task_id': 'task-bag'}))
        (out/'receipt.json').write_text(json.dumps({'id': 'task-bag', 'status': 'succeeded'}))
        (out/'normalization.json').write_text(json.dumps({'provider_master': self.pinned(raw), 'render_source_master': self.pinned(working),
                                                          'working_frames': frames}))
        self.binding = out/'binding.json'
        self.write_binding({'revision': 'provider-video-source-binding-r1', 'job': p['job_id'], 'task_id': 'task-bag',
            'master': self.pinned(raw), 'plan': self.pinned(self.path), 'submission': self.pinned(out/'submission.json'),
            'provider_receipt': self.pinned(out/'receipt.json'), 'submitted_composition': self.pinned(self.root/'submitted-composition.json'),
            'render_source_master': self.pinned(working), 'normalization': self.pinned(out/'normalization.json')})
        (self.root/'assessment.json').write_text(json.dumps({'revision': '15', 'facts': 'reviewed'}))
        self.review = {'product_type': 'handbag', 'handbag_identity': p['handbag_identity'],
                       'product_details_assessment': {**self.pinned(self.root/'assessment.json'), 'revision': '15'},
                       'video_generation_plan': self.pinned(self.path), 'video_source_master': self.pinned(working)}
        self.j = {'id': p['job_id'], 'product_type': 'handbag', 'evidence': self.review}
        self.record = {'job': p['job_id'], 'asset_id': 'bag-video-story', 'role': 'video', 'slot': 'video:story',
            'export_profile': 'story', 'path': 'outputs/v/story.mp4', 'sha256': sha(story), 'bytes': story.stat().st_size,
            'source': self.pinned(raw), 'source_binding': self.pinned(self.binding), 'provider_task_id': 'task-bag',
            'known_defects': list(DEFECTS), 'quality_pass_claimed': False, 'qa_status': 'failed',
            'asset': {'id': 'bag-video-story', 'role': 'video', 'export_profile': 'story', 'product_type': 'handbag',
                      'video_export_manifest': self.pinned(self.manifest), 'video_source_plan': self.pinned(self.path),
                      'video_source_master': self.pinned(working), 'source_master_sha256': sha(working),
                      'qa_status': 'failed', 'quality_pass_claimed': False, 'known_defects': list(DEFECTS)}}
        return p

    def write_binding(self, b):
        self.binding.write_text(json.dumps(b)); self.b = b
        if hasattr(self, 'record'):self.record['source_binding'] = self.pinned(self.binding)

    def normal_gate(self):
        job = {**self.j, **{k: self.review.get(k) for k in ('handbag_identity', 'product_details_assessment', 'video_generation_plan', 'video_source_master')}}
        return handbag_video.gate(self.root, job, {**self.record['asset'], 'path': self.record['path'],
                                                   'file': {'sha256': self.record['sha256']}}, 'normal')

    def prewrite(self):
        manifest = self.root/'outputs/first-try.json'
        manifest.write_text(json.dumps({'revision': ftd.REVISION, 'exports': [self.record]}))
        body = {'first_try_delivery': {'revision': ftd.REVISION, 'authorization': {}, 'manifest': self.pinned(manifest)},
                'job': self.j['id'], 'asset_id': self.record['asset_id'], 'slot': self.record['slot'], 'sha256': self.record['sha256'],
                'source': str(self.root/self.record['path']), 'signature': 'sig', 'destination': str(self.root/'dest/v.mp4'), 'parent_id': 'parent'}
        job = {**self.j, 'review_signature': 'sig', 'route': {'id': 'parent'}}
        with patch.object(ftd, 'authority'), patch.object(ftd, 'current_job', return_value=(job, {})), \
                patch.object(ftd.desktop, 'destination', return_value=self.root/'dest'), \
                patch.object(ftd.desktop, 'uploads_enabled', return_value=True):
            return ftd.recheck_before_write(type('Store', (), {'root': self.root})(), body, check_release=False)

    def assert_refused(self, pattern):
        with self.assertRaisesRegex(ValueError, pattern):ftd.asset(self.root, self.j, self.record)
        with self.assertRaisesRegex(ValueError, pattern):self.prewrite()

    def test_failed_advisory_qa_delivers_when_the_source_replays(self):
        self.build()
        with patch('media_qa.release_ready', side_effect=AssertionError('no visual release gate on first-try')), \
                patch('media_qa.video_visual_advisory', side_effect=AssertionError('perfume-only advisory')):
            a = ftd.asset(self.root, self.j, self.record)
            self.assertTrue(self.prewrite())
        self.assertTrue(self.normal_gate()['ok'])
        self.assertIs(a['quality_pass_claimed'], False); self.assertEqual(a['qa']['status'], 'failed')
        self.assertEqual(a['known_defects'], DEFECTS)
        self.assertNotIn('handbag_video_gate', a)  # a source check, never recorded as a QA pass

    def test_same_hash_raw_and_working_files_are_both_reauthenticated_before_write(self):
        self.build()
        raw=self.root/'outputs/v/raw.mp4';working=self.root/'outputs/v/work.mp4'
        raw.write_bytes(working.read_bytes())
        self.record['source']=self.pinned(raw)
        self.write_binding({**self.b,'master':self.pinned(raw)})
        self.assertEqual(self.b['master']['sha256'],self.b['render_source_master']['sha256'])
        ftd.asset(self.root,self.j,self.record)
        self.assertTrue(self.prewrite())
        raw.write_bytes(raw.read_bytes()+b'changed after validation')
        self.assert_refused('Missing/changed pinned input')

    def test_record_cannot_name_a_different_provider_master_path(self):
        self.build()
        other=self.root/'outputs/v/other-raw.mp4'
        other.write_bytes((self.root/'outputs/v/raw.mp4').read_bytes())
        self.record['source']=self.pinned(other)
        self.assert_refused('record source differs')

    def test_unsent_or_sent_canonical_original_changed_refuses_like_the_normal_gate(self):
        self.build()
        for name in ('inside', 'front'):  # the unsent canonical original, then a selected one
            saved = (self.root/f'{name}.jpg').read_bytes()
            Image.new('RGB', (400, 600), 'olive').save(self.root/f'{name}.jpg')
            with self.subTest(original=name):
                self.assertFalse(self.normal_gate()['ok'])
                # A sent original is already pinned through the plan's references; the unsent one only by the gate.
                self.assert_refused('Handbag reference bytes changed' if name == 'inside' else 'Handbag reference bytes changed|Missing/changed pinned input')
            (self.root/f'{name}.jpg').write_bytes(saved)
        ftd.asset(self.root, self.j, self.record); self.prewrite()

    def test_mismatched_composition_refuses(self):
        p = self.build(); comp = self.root/'submitted-composition.json'; good = comp.read_text()
        stale = json.loads(good); stale[selected_inputs.IMAGES].insert(2, sha(self.root/'inside.jpg'))
        alt = self.root/'composition-alt.json'; alt.write_text(json.dumps(stale))
        self.write_binding({**self.b, 'submitted_composition': self.pinned(alt)})  # binding names another composition
        self.assert_refused('another submitted composition')
        comp.write_text(json.dumps(stale))  # the composition beside the plan itself, binding re-pinned to it
        self.write_binding({**self.b, 'submitted_composition': self.pinned(comp)})
        self.assertFalse(self.normal_gate()['ok'])
        self.assert_refused('exact selected handbag video inputs')
        comp.write_text(good); self.write_binding({**self.b, 'submitted_composition': self.pinned(comp)})
        ftd.asset(self.root, self.j, self.record); self.prewrite()
        self.assertEqual(p[selected_inputs.KEY]['selected'][0]['id'], 'front')

    def test_omitted_optional_markers_cannot_bypass(self):
        self.build(); saved = (self.root/'inside.jpg').read_bytes()
        Image.new('RGB', (400, 600), 'olive').save(self.root/'inside.jpg')
        self.j.pop('product_type'); self.review.pop('product_type')  # only the pinned plan says handbag
        self.assert_refused('Handbag reference bytes changed')
        (self.root/'inside.jpg').write_bytes(saved)
        self.record.pop('asset')  # no plan/export descriptors on the record
        self.assert_refused('Video must bind the current source plan')

    def test_current_review_identity_assessment_plan_and_master_must_match(self):
        self.build(); original = copy.deepcopy(self.review)
        changes = {'identity': lambda r: r['handbag_identity']['identity']['color'].update(value='Brown'),
                   'assessment_revision': lambda r: r['product_details_assessment'].update(revision='16'),
                   'plan_missing': lambda r: r.pop('video_generation_plan'),
                   'master': lambda r: r.update(video_source_master=self.record['source'])}
        for name, change in changes.items():
            change(self.review)
            with self.subTest(change=name), self.assertRaises(ValueError):ftd.asset(self.root, self.j, self.record)
            with self.subTest(change=name + ' before write'), self.assertRaises(ValueError):self.prewrite()
            self.review.clear(); self.review.update(copy.deepcopy(original))
        (self.root/'assessment.json').write_text(json.dumps({'revision': '15', 'facts': 'edited'}))
        self.assert_refused('Missing/changed pinned input')

    def test_working_master_must_be_the_provider_task_frames(self):
        self.build(working_colour='red')  # consistent pins everywhere, but not the provider task's frames
        self.assertTrue(self.normal_gate()['ok'])
        self.assert_refused('not the provider task output frames')

    def test_binding_without_normalization_link_refuses(self):
        self.build()
        self.write_binding({k: v for k, v in self.b.items() if k != 'render_source_master'})
        self.assert_refused('differs from the provider task output binding')
        self.write_binding({**self.b, 'render_source_master': self.pinned(self.root/'outputs/v/work.mp4')})
        n = self.root/'outputs/v/normalization.json'; d = json.loads(n.read_text()); d['provider_master'] = self.pinned(self.root/'outputs/v/work.mp4')
        n.write_text(json.dumps(d)); self.write_binding({**self.b, 'normalization': self.pinned(n)})
        self.assert_refused('does not link the provider task output')

    def test_change_after_validation_refuses_before_write_and_uploads_nothing(self):
        self.build(); manifest = self.root/'outputs/first-try.json'
        manifest.write_text(json.dumps({'revision': ftd.REVISION, 'authorization': {}, 'exports': [self.record]}))
        job = {**self.j, 'review_signature': 'sig', 'route': {'id': 'parent'}}
        def plan_file(store, j, a, dest, first_try_authority):
            Image.new('RGB', (400, 600), 'olive').save(self.root/'inside.jpg')  # changed between validation and write
            return {'first_try_delivery': first_try_authority, 'job': j['id'], 'asset_id': a['asset_id'], 'slot': 'video:story',
                    'sha256': self.record['sha256'], 'source': str(self.root/self.record['path']), 'signature': 'sig',
                    'destination': str(self.root/'dest/v.mp4'), 'parent_id': 'parent'}
        store = type('Store', (), {'root': self.root})(); run = subprocess.run
        def drive_running(cmd, *args, **kwargs):  # only the Google Drive desktop pgrep is simulated
            return subprocess.CompletedProcess(cmd, 0) if cmd[0] == 'pgrep' else run(cmd, *args, **kwargs)
        with patch.object(ftd, 'authority'), patch.object(ftd, 'current_job', return_value=(job, {})), \
                patch.object(ftd, 'require_lock'), patch.object(ftd.desktop, 'recover_interrupted', return_value=[]), \
                patch.object(ftd.desktop, 'uploads_enabled', return_value=True), \
                patch.object(ftd.desktop, 'destination', return_value=self.root/'dest'), \
                patch.object(ftd.desktop, 'readable_filename', return_value='video-story.mp4'), \
                patch.object(ftd.subprocess, 'run', side_effect=drive_running), \
                patch.object(ftd.desktop, 'plan_file', side_effect=plan_file), \
                patch.object(ftd, '_timing_status', return_value={'status': 'due'}), patch.object(ftd, '_check_eligibility'), \
                patch.object(ftd.desktop, 'write_file') as write:
            with self.assertRaisesRegex(ValueError, 'Handbag reference bytes changed'):
                ftd.publish(store, manifest, desktop_lock=object())
            write.assert_not_called()

    def test_perfume_and_unmarked_videos_never_reach_the_handbag_gate(self):
        root = self.root.resolve(); comp = root/'perfume-composition.json'; comp.write_text(json.dumps({'studio_selection': {}}))
        plan = root/'perfume-plan.json'; plan.write_text(json.dumps({'job_id': 'p', 'references': []}))
        binding = root/'perfume-binding.json'
        binding.write_text(json.dumps({'plan': {'path': plan.name, 'sha256': sha(plan)},
                                       'submitted_composition': {'path': comp.name, 'sha256': sha(comp)}}))
        r = {'role': 'video', 'source_binding': {'path': binding.name, 'sha256': sha(binding)}}
        with patch('handbag_video.gate', side_effect=AssertionError('perfume video must not be handbag-gated')):
            self.assertIsNone(ftd._video_source_gate(root, r, {'id': 'p', 'evidence': {'scent_assessment': {}}}))
            self.assertIsNone(ftd._video_source_gate(root, r))  # historical two-argument call
            binding.write_text(json.dumps({'submitted_composition': {'path': comp.name, 'sha256': sha(comp)}}))
            r['source_binding']['sha256'] = sha(binding)  # a historical binding without a plan pin
            self.assertIsNone(ftd._video_source_gate(root, r, {'review_signature': 'sig', 'route': {'id': 'parent'}}))
            with self.assertRaisesRegex(ValueError, 'must pin its source plan'):
                ftd._video_source_gate(root, r, {'id': 'p', 'product_type': 'handbag', 'evidence': {}})


if __name__ == '__main__':
    unittest.main()

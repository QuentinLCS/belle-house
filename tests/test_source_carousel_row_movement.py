"""AGENTS r147 proposal: a source carousel whose queue row moved through an adopted source-row-movement-r1 hop.

Bindings, request bodies and chains stay pinned to the binding's row and workbook. require_carousel views the moved
job at that row (the hop's provenance only) and generation additionally needs the live workbook to be the hop's
successor plus an explicitly authorized repair that pins the continuity. Shares the throwaway-root fixture of
test_source_carousel; the hop proofs themselves are covered by test_source_row_movement, so here source_row_movement
is replaced by deterministic doubles. No model, provider, network or Drive call happens.
"""
import copy
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_source_carousel as base  # fixture module; only Env and helpers are used below

import production_scope as ps
import source_carousel as sc
import source_row_movement as srm

JOB = base.JOB
NEW = '9' * 64
HOP = {'path': 'data/state/source-row-movements/hop.json', 'sha256': 'e' * 64}


class MovementTests(base.Env):
    def compact_first_try(self):
        self.rebind(prompt_profile=sc.COMPACT_PROFILE)
        self.first = self.prepare('vampire', out_dir=self.root / 'outputs/compact')
        self.register({'vampire': 'completed'}, request_ids={'vampire': self.first['request_id']})

    def move(self):
        """The queue adoption of an enrolled hop: row 127 -> 128 at workbook NEW, history keeps the old job."""
        queue = json.loads((self.root / 'data/queue.json').read_text())
        old = next(j for j in queue['jobs'] if j['id'] == JOB)
        new = {**copy.deepcopy(old), 'source_row': 128, 'source_sha256': NEW,
               'source_assignment': {**old['source_assignment'], 'source_row': 128}}
        queue['jobs'] = [new if j['id'] == JOB else j for j in queue['jobs']]
        queue['source_row_movements'] = {'revision': srm.ENROLLMENT, 'hops': [HOP]}
        queue['scoped_source_history'] = [{'basis': 'test', 'scope': ['2026-10-27'], 'source_file_id': base.FID,
                                           'source_sha256': base.SRC, 'superseded_queue_jobs': [old],
                                           'source_row_movement': HOP}]
        (self.root / 'data/queue.json').write_text(json.dumps(queue))
        self.live[JOB]['source_row'] = 128
        self.live_sha = NEW
        self.cells = 'c' * 64
        movement = lambda *a, **k: {'revision': ps.CAROUSEL_CONTINUITY, 'hops': [HOP], 'from_row': 127, 'to_row': 128,
                                    'successor_sha256': NEW, 'raw_assignment': 'Quentin',
                                    'raw_cells_sha256': self.cells, 'live_source_sha256': self.live_sha}
        self._patch(ps, '_carousel_movement', movement)

        def replay(root, job_id, binding, record):
            sc.require(record == {k: v for k, v in movement().items() if k != 'live_source_sha256'},
                       'source continuity differs from the verified hop chain')
            return record
        self._patch(ps, 'validate_carousel_continuity', replay)

    def authority(self, rid, name='authority.json'):
        p = self.root / 'data/state/authorizations' / name
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(json.dumps({'revision': 'explicit-additional-generation-r1', 'job': JOB,
                                 'role': sc.scene_role(self.index('vampire')), 'explicit_user_request': True,
                                 'additional_attempts': 1, 'request_id': rid,
                                 'authorization_basis': 'User asked for one more attempt of this scene.'}))
        return {'path': str(p.relative_to(self.root)), 'sha256': sc.sha_file(p)}

    def repair(self, authority=None):
        return self.prepare('vampire', out_dir=self.root / 'outputs/compact', label_repair={'authority': authority})

    def test_moved_job_keeps_binding_and_replays_every_chain(self):
        sha = ps.require_carousel(self.root, JOB, purpose='before')['binding_sha256']
        self.move()
        cd = ps.require_carousel(self.root, JOB, purpose='after')
        self.assertEqual(cd['binding_sha256'], sha)
        self.assertEqual((cd['raw_job']['source_row'], cd['live_row']['source_row']), (128, 127))
        self.assertEqual((cd['current_live_row']['source_row'], cd['live_row']['source_sha256']), (128, base.SRC))
        self.assertNotIn('source_continuity', cd)
        self.assertEqual(ps.classify(self.effective(), JOB)[0], 'carousel_drafts')
        for mid in self.BUILT:
            verified = sc.verify_chain(self.chains[mid], root=self.root,
                                       expected_master_sha256=sc.sha_file(self.root / f'outputs/carousel/{mid}/master.png'))
            self.assertEqual(verified['request_id'], self.requests[mid]['request_id'])
            sc.verify_member(self.root, JOB, self.members[mid])

    def test_history_must_match_the_moved_job(self):
        self.move()
        queue = json.loads((self.root / 'data/queue.json').read_text())
        for name, change in (('other hop', lambda q: q['source_row_movements'].update(hops=[{**HOP, 'sha256': 'f' * 64}])),
                             ('changed brief', lambda q: q['scoped_source_history'][0]['superseded_queue_jobs'][0]
                              .update(brief_revision='b' * 64)),
                             ('no history', lambda q: q.pop('scoped_source_history'))):
            with self.subTest(name):
                edited = copy.deepcopy(queue)
                change(edited)
                (self.root / 'data/queue.json').write_text(json.dumps(edited))
                self.assertNotEqual(ps.classify(self.effective(), JOB)[0], 'carousel_drafts')
                with self.assertRaises(ValueError):
                    ps.require_carousel(self.root, JOB, purpose='x')
        (self.root / 'data/queue.json').write_text(json.dumps(queue))
        self.assertEqual(ps.classify(self.effective(), JOB)[0], 'carousel_drafts')

    def test_generation_needs_the_successor_workbook_and_an_explicit_repair(self):
        self.compact_first_try()
        self.move()
        with self.assertRaisesRegex(ValueError, 'only an explicitly authorized additional generation'):
            self.prepare('cover', out_dir=self.root / 'outputs/after-move')
        probe = self.repair()
        pin = self.authority(probe['request_id'])
        written = self.repair(pin)
        body = sc.read_request(written['path'])[1]
        self.assertEqual(body['source_continuity']['to_row'], 128)
        self.assertEqual((body['source_row'], body['source_sha256']), (127, base.SRC))
        role = sc.scene_role(self.index('vampire'))
        (self.root / 'data/state/first-try-generation-attempts.json').write_text(json.dumps(
            {'revision': 'first-try-generation-attempts-r1', 'attempts': [
                {'job': JOB, 'role': role, 'request_id': self.first['request_id'], 'status': 'completed'},
                {'job': JOB, 'role': role, 'request_id': probe['request_id'], 'status': 'authorized', 'authority': pin}]}))
        self.assertEqual(sc.preflight_dispatch(self.root, written['path'])['request_id'], probe['request_id'])
        # an unrelated live edit (another workbook) holds generation until root adopts a new hop
        self.live_sha = '8' * 64
        with self.assertRaisesRegex(ValueError, 'differs from the adopted hop successor'):
            sc.preflight_dispatch(self.root, written['path'])
        self.live_sha = NEW
        # changed raw cells (a new continuity) no longer match the prepared body
        self.cells = 'd' * 64
        with self.assertRaises(ValueError):
            sc.preflight_dispatch(self.root, written['path'])
        self.cells = 'c' * 64
        # the executed repair binds and replays from its own continuity, even after the live workbook moved on
        master = self.root / 'outputs/compact/vampire/master.png'
        base.Image.new('RGB', (1024, 1280), (10, 10, 10)).save(master)
        chain = sc.bind(self.root, written['path'], master, attestation='Worker sent exactly this request once.')
        self.live_sha = '7' * 64
        self.assertEqual(sc.verify_chain(chain, root=self.root, expected_master_sha256=sc.sha_file(master))['request_id'],
                         probe['request_id'])

    def test_generation_flag_is_a_boolean(self):
        with self.assertRaisesRegex(ValueError, 'generation must be a boolean'):
            ps.require_carousel(self.root, JOB, purpose='x', generation='yes')


class HopPathTests(unittest.TestCase):
    """_hop_path stops at the job's anchored workbook: a later hop of other dates never resolves this job."""
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        (self.root / 'config').mkdir()
        self.cfg = {'source_file_id': 'f', 'source_tab': 't'}
        (self.root / 'config/workflow.json').write_text(json.dumps(self.cfg))
        (self.root / 'data').mkdir()
        (self.root / 'data/queue.json').write_text(json.dumps({'jobs': []}))
        A, B, C = 'a' * 64, 'b' * 64, 'c' * 64
        self.binding = {'source_row': 121, 'source_sha256': A}
        cells = ['x', 'Quentin']
        self.proofs = {
            'one': {'source_file_id': 'f', 'source_tab': 't', 'successor': {'workbook': {'sha256': B}},
                    'rows': [{'job': 'j', 'from_row': 121, 'to_row': 122, 'raw_assignment': 'Quentin',
                              'raw_cells': cells}]},
            'two': {'source_file_id': 'f', 'source_tab': 't', 'successor': {'workbook': {'sha256': C}},
                    'rows': [{'job': 'other-date', 'from_row': 40, 'to_row': 41, 'raw_assignment': 'Quentin',
                              'raw_cells': cells}]}}
        hops = [({'path': 'one', 'sha256': '1' * 64}, self.proofs['one']),
                ({'path': 'two', 'sha256': '2' * 64}, self.proofs['two'])]
        for name, value in (('chain', lambda root, queue: (hops, [A, B, C])),
                            ('verify_hop', lambda root, cfg, d: self.proofs[d['path']])):
            p = patch.object(srm, name, value)
            p.start()
            self.addCleanup(p.stop)
        self.record = {'revision': ps.CAROUSEL_CONTINUITY, 'hops': [{'path': 'one', 'sha256': '1' * 64}],
                       'from_row': 121, 'to_row': 122, 'successor_sha256': B, 'raw_assignment': 'Quentin',
                       'raw_cells_sha256': __import__('hashlib').sha256(json.dumps(
                           cells, sort_keys=True, ensure_ascii=False, separators=(',', ':')).encode()).hexdigest()}

    def test_later_hop_without_this_job_is_never_resolved(self):
        path = ps._hop_path(self.root, {}, self.cfg, 'j', 'a' * 64, 'b' * 64)
        self.assertEqual([d['path'] for d, _, _ in path], ['one'])
        self.assertEqual(ps.validate_carousel_continuity(self.root, 'j', self.binding, self.record), self.record)
        with self.assertRaisesRegex(ValueError, 'job missing from hop'):
            ps._hop_path(self.root, {}, self.cfg, 'j', 'a' * 64, 'c' * 64)

    def test_continuity_fields_must_match_the_verified_path(self):
        for name, change in (('hops', {'hops': [{'path': 'two', 'sha256': '2' * 64}]}), ('from', {'from_row': 120}),
                             ('to', {'to_row': 123}), ('cells', {'raw_cells_sha256': '0' * 64}),
                             ('assignment', {'raw_assignment': 'Simon'}), ('successor', {'successor_sha256': 'd' * 64}),
                             ('extra key', {'live_source_sha256': 'b' * 64})):
            with self.subTest(name), self.assertRaises(ValueError):
                ps.validate_carousel_continuity(self.root, 'j', self.binding, {**self.record, **change})


if __name__ == '__main__':
    unittest.main()


class ContinuousSquareEnv(base.SectionEnv):
    """A compact section of three bottles with one direct original each and sheet-quoted decor."""
    def make_binding(self):
        b = super().make_binding()
        for x in b['items']:
            x['identity']['originals'] = x['identity']['originals'][:1]
        b['members'][1]['decor'] = [base.quote('black candles'), base.quote('red velvet')]
        b['prompt_profile'] = sc.COMPACT_PROFILE
        return b


class ContinuousSquareTests(ContinuousSquareEnv):
    PROPS = ['black candles', 'velvet']

    def scene(self, authority=None, props=None, **changes):
        args = dict(guide=None, out_dir=self.root / 'outputs/square',
                    label_repair={'authority': authority, 'scene': sc.CONTINUOUS_SQUARE, 'props': self.PROPS if props is None else props})
        args.update(changes)
        return self.prepare('section-1', **args)

    def authority(self, rid):
        p = self.root / 'data/state/authorizations/square.json'
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(json.dumps({'revision': 'explicit-additional-generation-r1', 'job': JOB,
                                 'role': sc.scene_role(self.index('section-1')), 'explicit_user_request': True,
                                 'additional_attempts': 1, 'request_id': rid,
                                 'authorization_basis': 'User asked for one continuous square scene.'}))
        return {'path': str(p.relative_to(self.root)), 'sha256': sc.sha_file(p)}

    def registry(self, rid, pin, status='authorized'):
        role = sc.scene_role(self.index('section-1'))
        (self.root / 'data/state/first-try-generation-attempts.json').write_text(json.dumps(
            {'revision': 'first-try-generation-attempts-r1', 'attempts': [
                {'job': JOB, 'role': role, 'request_id': self.requests['section-1']['request_id'], 'status': 'completed'},
                {'job': JOB, 'role': role, 'request_id': rid, 'status': status, 'authority': pin}]}))

    def test_four_ordered_inputs_no_guide_props_only_and_replay(self):
        probe = self.scene()
        pin = self.authority(probe['request_id'])
        written = self.scene(pin)
        self.assertEqual(written['request_id'], probe['request_id'])
        body = sc.read_request(written['path'])[1]
        self.assertEqual([x['kind'] for x in body['inputs']], ['authentic_original'] * 3 + ['creative_original'])
        self.assertEqual([x['item'] for x in body['inputs'][:3]], ['alpha', 'beta', 'gamma'])
        self.assertIsNone(body['guide_sha256'])
        self.assertEqual((body[sc.SCENE_REPAIR_KEY], body[sc.SCENE_PROPS_KEY]), (sc.CONTINUOUS_SQUARE, self.PROPS))
        prompt = body['prompt']
        self.assertLessEqual(len(prompt.split()), sc.PROMPT_LIMIT)
        for text in ('square 1:1 continuous scene', 'no panels, dividers, borders, frames, montage or collage',
                     "each bottle's own printed logo, name, numbers", 'within 20-65% height',
                     'Decor props only, not ingredient/scent claims: black candles, velvet.'):
            self.assertIn(text, prompt)
        self.assertNotIn('guide', prompt.lower())
        self.registry(probe['request_id'], pin)
        self.assertEqual(sc.preflight_dispatch(self.root, written['path'])['request_id'], probe['request_id'])
        master = self.root / 'outputs/square/section-1/master.png'
        base.Image.new('RGB', (1024, 1024), (10, 10, 10)).save(master)
        chain = sc.bind(self.root, written['path'], master, attestation='Worker sent exactly this request once.')
        self.assertEqual(sc.verify_chain(chain, root=self.root, expected_master_sha256=sc.sha_file(master))['request_id'],
                         probe['request_id'])

    def test_props_must_be_exact_decor_fragments_and_inputs_exact(self):
        for props in (['candles of black'], ['velvet', 'velvet'], [], ['red velvet ']):
            with self.subTest(props), self.assertRaisesRegex(ValueError, 'scene props'):
                self.scene(props=props)
        with self.assertRaisesRegex(ValueError, 'only the continuous square scene sends no guide'):
            self.scene(guide=self.guides['section'])
        with self.assertRaisesRegex(ValueError, 'only the continuous square scene sends no guide'):
            self.prepare('section-1', guide=None, out_dir=self.root / 'outputs/square',
                         label_repair={'authority': None})
        probe = self.scene()
        pin = self.authority(probe['request_id'])
        written = self.scene(pin)
        self.registry(probe['request_id'], pin)
        original = Path(written['path']).read_bytes()

        def tampered(change):
            # the envelope (request id) check, then the deeper re-derivation with a consistent forged id
            edited = json.loads(original)
            change(edited['body'])
            Path(written['path']).write_bytes(sc.canonical(edited))
            with self.assertRaisesRegex(ValueError, 'edited after preparation'):
                sc.preflight_dispatch(self.root, written['path'])
            forged = {'request_id': sc.request_identity(edited['body']), 'body': edited['body']}
            Path(written['path']).write_bytes(sc.canonical(forged))
            cd = __import__('production_scope').require_carousel(self.root, JOB, purpose='t', generation=True)
            with self.assertRaises(ValueError) as caught:
                sc._rederive(self.root, edited['body'], cd, fresh=True)
            self.assertNotIn('edited after preparation', str(caught.exception))
        tampered(lambda b: b['inputs'].append({'kind': 'guide', **self.guides['section']}))
        tampered(lambda b: b['inputs'].reverse())
        tampered(lambda b: b.update({sc.SCENE_PROPS_KEY: ['black candles']}))
        tampered(lambda b: b.pop(sc.SCENE_REPAIR_KEY))
        tampered(lambda b: b.update(prompt=b['prompt'].replace('no panels', 'panels')))
        Path(written['path']).write_bytes(original)
        self.edit(self.identities['beta']['originals'][0]['path'])
        with self.assertRaises(ValueError):
            sc.preflight_dispatch(self.root, written['path'])

    def test_sheets_are_refused(self):
        self.binding['items'][0]['identity']['originals'] = self.identities['alpha']['originals']
        self.rebind()
        with self.assertRaisesRegex(ValueError, 'one direct authentic original per bottle'):
            self.scene()

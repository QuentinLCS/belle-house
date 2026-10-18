"""AGENTS r140: deterministic print-direction check, identity gate before export, bounded automatic regeneration."""
import copy
import hashlib
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import first_try_generation as ftg  # noqa: E402
import identity_gate as gate  # noqa: E402
import print_direction as pdir  # noqa: E402

CONTRACT = {'product': 'KAYALI Eden Sparkling Lychee | 39 Eau de Parfum 100 ml', 'composition': {'pose': 'lying_on_side'},
            'print_orientation_revision': 'print-orientation-r1', 'job': 'j', 'role': 'studio'}


def line(text, angle, confidence=1.0):
    return {'text': text, 'angle_deg': angle, 'confidence': confidence, 'box': [0, 0, 1, 1]}


def visual(master='m' * 64, verdict='pass', direction='follows_product', findings=()):
    return {'reviewer': 'visual-qa', 'model': 'gpt-6.1-sol', 'reasoning_effort': 'medium', 'reviewed_at': '2026-10-18T12:00:00+00:00',
            'master_sha256': master, 'verdict': verdict, 'print_direction': direction, 'findings': list(findings)}


class PrintDirectionTests(unittest.TestCase):
    def test_measured_kayali_and_jo_malone_cases(self):
        # Angles measured on the real 18 October masters: KAYALI re-levelled, Lime Basil turned with the bottle.
        kayali = [line('EDEN', 5.2), line('SPARKLING LYCHEE | 39', 7.4), line('KAY', 5.4)]
        self.assertEqual(pdir.check(CONTRACT, kayali)['status'], 'fail')
        jo = {**CONTRACT, 'product': 'Jo Malone London Lime Basil & Mandarin Cologne 100 ml'}
        self.assertEqual(pdir.check(jo, [line('LIME BASIL', 80.2), line('& MANDARIN', -79.5), line('LONDON', 100)])['status'], 'pass')

    def test_expectations_by_pose_and_uncertainty(self):
        upright = {**CONTRACT, 'composition': {'pose': 'upright'}}
        self.assertEqual(pdir.check(upright, [line('EDEN', 3)])['status'], 'pass')
        self.assertEqual(pdir.check(upright, [line('EDEN', 88)])['status'], 'fail')
        self.assertEqual(pdir.check({**CONTRACT, 'composition': {'pose': 'inclined'}}, [line('EDEN', 20)])['status'], 'not_applicable')
        self.assertEqual(pdir.check(CONTRACT, [line('BELLE HOUSE', 0), line('EDEN', 2, confidence=0.3)])['status'], 'uncertain')
        self.assertEqual(pdir.check(CONTRACT, [])['status'], 'uncertain')
        self.assertNotIn('eau', pdir.label_tokens(CONTRACT))
        self.assertEqual(pdir.folded(-80), 80)
        self.assertEqual(pdir.folded(170), 10)

    def test_conflicting_label_readings_are_uncertain_never_a_pass(self):
        # GPT r140 review: a level label plus stray turned matches must not pass on a median.
        jo = {**CONTRACT, 'product': 'Jo Malone London Lime Basil & Mandarin Cologne 100 ml'}
        result = pdir.check(jo, [line('LIME BASIL MANDARIN', 3), line('London', 88), line('London', 91)])
        self.assertEqual((result['status'], result['observed']), ('uncertain', 'conflicting'))


class GateRecordTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.chain = {'job': 'j', 'role': 'studio', 'request_id': 'img-j-studio-1', 'request_sha256': 'r' * 64,
                      'binding_path': 'b.json', 'binding_sha256': 'b' * 64, 'master_sha256': 'm' * 64, 'master_path': 'm.png',
                      'contract_sha256': 'c' * 64, 'contract': CONTRACT}

    def build(self, check_status, vis):
        check = {'status': check_status, 'master_sha256': 'm' * 64, 'revision': pdir.REVISION}
        with patch('image_request.verify_chain', return_value=self.chain), patch.object(pdir, 'measure', return_value=check):
            return gate.build(self.root / 'b.json', vis, root=self.root)

    def pin(self, record, name='gate.json'):
        path = self.root / name
        path.write_text(json.dumps(record))
        return {'path': name, 'sha256': hashlib.sha256(path.read_bytes()).hexdigest()}

    def test_status_needs_both_checks(self):
        self.assertEqual(self.build('pass', visual())['status'], 'pass')
        self.assertEqual(self.build('uncertain', visual())['status'], 'pass')
        self.assertEqual(self.build('not_applicable', visual(direction='not_applicable'))['status'], 'pass')
        self.assertEqual(self.build('fail', visual())['status'], 'fail')  # the deterministic check alone can fail a master
        self.assertEqual(self.build('pass', visual(direction='re_levelled'))['status'], 'fail')
        self.assertEqual(self.build('pass', visual(verdict='fail', findings=['wrong cap']))['status'], 'fail')
        self.assertEqual(self.build('pass', visual(direction='uncertain'))['status'], 'fail')

    def test_visual_check_shape(self):
        for bad, message in ((visual(master='x' * 64), 'another master'), ({**visual(), 'model': 'other'}, 'GPT-6.1 Sol Medium'),
                             (visual(verdict='fail'), 'names its defect'), ({**visual(), 'extra': 1}, 'exactly')):
            with self.subTest(message=message), self.assertRaisesRegex(ValueError, message):
                self.build('pass', bad)

    def test_export_requires_a_passing_record_for_this_master(self):
        unmarked = {k: v for k, v in CONTRACT.items() if k != 'print_orientation_revision'}
        self.assertIsNone(gate.require_for_export(self.root, unmarked, self.chain, None))  # history unchanged
        with self.assertRaisesRegex(ValueError, 'needs a passing identity gate'):
            gate.require_for_export(self.root, CONTRACT, self.chain, None)
        passed = self.pin(self.build('pass', visual()))
        self.assertEqual(gate.require_for_export(self.root, CONTRACT, self.chain, passed)['status'], 'pass')
        failed = self.pin(self.build('fail', visual()), 'failed.json')
        with self.assertRaisesRegex(ValueError, 'never exported'):
            gate.require_for_export(self.root, CONTRACT, self.chain, failed)
        with self.assertRaisesRegex(ValueError, 'another master'):
            gate.require_for_export(self.root, CONTRACT, {**self.chain, 'master_sha256': 'z' * 64}, passed)
        forged = self.build('fail', visual())
        forged['status'] = 'pass'
        with self.assertRaisesRegex(ValueError, 'inconsistent'):
            gate.require_for_export(self.root, CONTRACT, self.chain, self.pin(forged, 'forged.json'))
        tampered = dict(passed, sha256='0' * 64)
        with self.assertRaisesRegex(ValueError, 'changed'):
            gate.require_for_export(self.root, CONTRACT, self.chain, tampered)


class RegenerationTests(GateRecordTests):
    def authority(self, attempt=2, previous=None, name='auth.json', failed=None, request_id=None, **extra):
        a = {'revision': ftg.GATE_REGENERATION, 'job': 'j', 'role': 'studio', 'request_id': request_id or f'img-j-studio-{attempt}',
             'failed_gate': failed or self.pin(self.build('fail', visual()), f'gate-for-{name}'),
             'previous_authorization': previous, 'attempt': attempt, 'basis': 'identity gate failed: print re-levelled', **extra}
        return self.pin(a, name), a

    def regenerate(self, descriptor, previous_contract=CONTRACT):
        with patch('image_request.verify_chain', return_value={**self.chain, 'contract': previous_contract}):
            return ftg.additional_authority(self.root, descriptor, {'job': 'j', 'role': 'studio'})

    def test_failed_gate_earns_one_more_attempt_up_to_three(self):
        d, _ = self.authority()
        self.assertEqual(self.regenerate(d)['attempt'], 2)
        # The failed attempt (the chain's request) itself carried `previous`, its own attempt-2 authority.
        previous, _ = self.authority(2, name='a2.json', request_id=self.chain['request_id'])
        third, _ = self.authority(3, previous=previous, name='a3.json')
        self.assertEqual(self.regenerate(third, {**CONTRACT, 'additional_generation_authorization': previous})['attempt'], 3)
        prev3, _ = self.authority(3, previous=previous, name='p3.json', request_id=self.chain['request_id'])
        fourth, _ = self.authority(4, previous=prev3, name='a4.json')
        with self.assertRaisesRegex(ValueError, 'at most 3 attempts'):
            self.regenerate(fourth, {**CONTRACT, 'additional_generation_authorization': prev3})

    def test_regeneration_needs_a_failed_gate_and_the_exact_chain(self):
        passed = self.pin(self.build('pass', visual()), 'passed.json')
        d, _ = self.authority(failed=passed, name='p.json')
        with self.assertRaisesRegex(ValueError, 'failed identity gate'):
            self.regenerate(d)
        d, _ = self.authority(previous={'path': 'x.json', 'sha256': 'y' * 64}, name='w.json')
        with self.assertRaisesRegex(ValueError, "own authority"):
            self.regenerate(d)
        d, _ = self.authority(attempt=3, name='skip.json')
        with self.assertRaisesRegex(ValueError, 'at most 3'):
            self.regenerate(d)
        d, _ = self.authority(name='extra.json', explicit_user_request=True)
        with self.assertRaisesRegex(ValueError, 'needs exactly'):
            self.regenerate(d)

    def test_registry_must_record_the_failed_attempt_completed(self):
        d, a = self.authority()
        contract = {'job': 'j', 'role': 'studio', 'first_try_workflow_revision': ftg.REVISION,
                    ftg.IDENTITY_FIELD: ftg.IDENTITY_REVISION, 'additional_generation_authorization': d}
        state = self.root / 'data/state'
        state.mkdir(parents=True)
        for status, ok in (('attempted', False), ('completed', True)):
            (state / 'first-try-generation-attempts.json').write_text(json.dumps({'revision': 'first-try-generation-attempts-r1', 'attempts': [
                {'job': 'j', 'role': 'studio', 'request_id': self.chain['request_id'], 'status': status}]}))
            with self.subTest(status=status), patch('image_request.verify_chain', return_value=self.chain):
                if ok:
                    ftg.require_new(contract, self.root, request_id=a['request_id'], preparing=True)
                else:
                    with self.assertRaisesRegex(ValueError, 'recorded completed'):
                        ftg.require_new(contract, self.root, request_id=a['request_id'], preparing=True)

    def test_one_open_attempt_or_one_successor_blocks_another_regeneration(self):
        d, a = self.authority()
        contract = {'job': 'j', 'role': 'studio', 'first_try_workflow_revision': ftg.REVISION,
                    ftg.IDENTITY_FIELD: ftg.IDENTITY_REVISION, 'additional_generation_authorization': d}
        state = self.root / 'data/state'
        state.mkdir(parents=True, exist_ok=True)
        failed = {'job': 'j', 'role': 'studio', 'request_id': self.chain['request_id'], 'status': 'completed'}
        sibling_auth, _ = self.authority(name='sibling.json', request_id='img-j-studio-sibling')

        def run(rows, request_id=a['request_id'], preparing=True):
            (state / 'first-try-generation-attempts.json').write_text(json.dumps({'revision': 'first-try-generation-attempts-r1', 'attempts': rows}))
            with patch('image_request.verify_chain', return_value=self.chain):
                return ftg.require_new(contract, self.root, request_id=request_id, preparing=preparing)
        for status in ('authorized', 'attempted'):
            with self.subTest(open=status), self.assertRaisesRegex(ValueError, 'open or uncertain attempt'):
                run([failed, {'job': 'j', 'role': 'studio', 'request_id': 'img-j-studio-other', 'status': status}])
        with self.assertRaisesRegex(ValueError, 'already has its one regeneration'):
            run([failed, {'job': 'j', 'role': 'studio', 'request_id': 'img-j-studio-sibling', 'status': 'completed', 'authority': sibling_auth}])
        run([failed, {'job': 'j', 'role': 'studio', 'request_id': 'img-j-studio-old', 'status': 'cancelled_unattempted'}])
        with self.assertRaisesRegex(ValueError, 'exact authority pin'):
            run([failed, {'job': 'j', 'role': 'studio', 'request_id': a['request_id'], 'status': 'authorized', 'authority': sibling_auth}], preparing=False)
        run([failed, {'job': 'j', 'role': 'studio', 'request_id': a['request_id'], 'status': 'authorized', 'authority': d}], preparing=False)

    def registry(self, rows):
        state = self.root / 'data/state'
        state.mkdir(parents=True, exist_ok=True)
        (state / 'first-try-generation-attempts.json').write_text(json.dumps({'revision': 'first-try-generation-attempts-r1', 'attempts': rows}))

    def test_every_unreconciled_sibling_blocks_regeneration(self):
        # crosscheck review: an uncertain, unreconciled-failed or unknown sibling must block it, not only authorized/attempted.
        d, a = self.authority()
        contract = {'job': 'j', 'role': 'studio', 'first_try_workflow_revision': ftg.REVISION,
                    ftg.IDENTITY_FIELD: ftg.IDENTITY_REVISION, 'additional_generation_authorization': d}
        failed = {'job': 'j', 'role': 'studio', 'request_id': self.chain['request_id'], 'status': 'completed'}
        other = {'job': 'j', 'role': 'studio', 'request_id': 'img-j-studio-other'}
        for sibling, blocks in (({'status': 'uncertain'}, True), ({'status': 'failed'}, True), ({'status': 'mystery'}, True),
                                ({'status': 'failed', 'reconciliation': 'Tool validation rejected the call; no image.'}, False),
                                ({'status': 'cancelled_before_call'}, False), ({'status': 'cancelled_unattempted'}, False),
                                ({'status': 'completed'}, False)):
            self.registry([failed, {**other, **sibling}])
            with self.subTest(sibling=sibling), patch('image_request.verify_chain', return_value=self.chain):
                if blocks:
                    with self.assertRaisesRegex(ValueError, 'open or uncertain attempt'):
                        ftg.require_new(contract, self.root, request_id=a['request_id'], preparing=True)
                else:
                    ftg.require_new(contract, self.root, request_id=a['request_id'], preparing=True)

    def test_preparation_accepts_its_own_registered_row_in_either_order(self):
        # crosscheck review: the early preparation check (no request id yet) must not read the registered row as consumed.
        d, a = self.authority()
        contract = {'job': 'j', 'role': 'studio', 'first_try_workflow_revision': ftg.REVISION,
                    ftg.IDENTITY_FIELD: ftg.IDENTITY_REVISION, 'additional_generation_authorization': d}
        failed = {'job': 'j', 'role': 'studio', 'request_id': self.chain['request_id'], 'status': 'completed'}
        own = {'job': 'j', 'role': 'studio', 'request_id': a['request_id'], 'authority': d}
        with patch('image_request.verify_chain', return_value=self.chain):
            self.registry([failed])  # prepare before registering
            ftg.require_new(contract, self.root)
            ftg.require_new(contract, self.root, request_id=a['request_id'], preparing=True)
            self.registry([failed, {**own, 'status': 'authorized'}])  # register before preparing
            ftg.require_new(contract, self.root)
            ftg.require_new(contract, self.root, request_id=a['request_id'], preparing=True)
            ftg.require_new(contract, self.root, request_id=a['request_id'])  # preflight
            self.registry([failed, {**own, 'status': 'attempted'}])  # once attempted, the authority is consumed
            with self.assertRaisesRegex(ValueError, 'already consumed'):
                ftg.require_new(contract, self.root)
            self.registry([failed, {**own, 'status': 'authorized', 'authority': {'path': 'other.json', 'sha256': 'o' * 64}}])
            with self.assertRaisesRegex(ValueError, 'exact authority pin'):
                ftg.require_new(contract, self.root)


class DeliveryGateTests(GateRecordTests):
    def test_delivery_refuses_a_marked_member_without_a_passing_gate(self):
        import first_try_delivery as ftd
        from PIL import Image
        root = self.root.resolve()  # macOS temp dirs resolve through /private
        out = root / 'outputs' / 'x.png'
        out.parent.mkdir(parents=True)
        Image.new('RGB', (4, 4)).save(out)
        member = {'path': 'outputs/x.png', 'sha256': hashlib.sha256(out.read_bytes()).hexdigest(), 'bytes': out.stat().st_size,
                  'quality_pass_claimed': False, 'known_defects': [], 'source': {'path': 'outputs/x.png', 'sha256': 'unused'},
                  'generation_binding': {'path': 'b.json', 'sha256': 'b' * 64}, 'role': 'studio', 'slot': 'slot-1'}
        job = {'id': 'j', 'evidence': {}}
        passed = self.pin(self.build('pass', visual()))
        failed = self.pin(self.build('fail', visual()), 'failed.json')
        with patch.object(ftd, 'pin', side_effect=lambda r, d: (Path(r) / d['path']).resolve()), \
                patch('image_request.verify_chain', return_value=self.chain), \
                patch('photo_set.workflow_fields', return_value={}), patch.object(ftd.dd, 'asset_slot', return_value='slot-1'):
            for extra, message in (({}, 'needs a passing identity gate'), ({'identity_gate': failed}, 'never exported')):
                with self.subTest(message=message), self.assertRaisesRegex(ValueError, message):
                    ftd.asset(root, job, {**member, **extra}, decode=False)
            accepted = ftd.asset(root, job, {**member, 'identity_gate': passed}, decode=False)
            self.assertEqual((accepted['identity_gate'], accepted['file']['sha256']), (passed, member['sha256']))
            unmarked = {**self.chain, 'contract': {k: v for k, v in CONTRACT.items() if k != 'print_orientation_revision'}}
            with patch('image_request.verify_chain', return_value=unmarked):
                self.assertEqual(ftd.asset(root, job, member, decode=False)['file']['sha256'], member['sha256'])


class UngatedRouteTests(GateRecordTests):
    """GPT r140 round 2: routes that cannot carry a gate record refuse print-marked masters outright."""

    def test_normal_delivery_provenance_refuses_marked_masters(self):
        import image_qa
        job = {'id': 'j', 'date': '2026-10-20', 'product_type': 'perfume'}
        asset = {'asset_id': 'a', 'role': 'studio', 'file': {'sha256': 's' * 64}, 'master_sha256': 'm' * 64,
                 'generation_binding': 'b.json', 'export_profile': 'square'}
        with patch('image_request.verify_chain', return_value=self.chain), patch.object(image_qa, 'derivation_issue', return_value=None):
            gate_ = image_qa.provenance_ready(self.root, job, asset, 'ctx', {'revision': 'x'}, {})
        self.assertFalse(gate_['ok'])
        self.assertTrue(any('first-try route' in i for i in gate_['issues']))
        unmarked = {**self.chain, 'contract': {k: v for k, v in CONTRACT.items() if k != 'print_orientation_revision'}}
        with patch('image_request.verify_chain', return_value=unmarked), patch.object(image_qa, 'derivation_issue', return_value=None), \
                patch.object(gate, 'refuse_ungated_route', wraps=gate.refuse_ungated_route) as guard:
            try:
                image_qa.provenance_ready(self.root, job, asset, 'ctx', {'revision': 'x'}, {})
            except (KeyError, TypeError):
                pass  # later provenance checks need a fuller fixture; only the guard matters here
        guard.assert_called_once()  # ran, and let unmarked history through without raising

    def test_guard_names_the_route_and_spares_unmarked_contracts(self):
        with self.assertRaisesRegex(ValueError, 'never through retained replacement delivery'):
            gate.refuse_ungated_route(CONTRACT, 'retained replacement delivery')
        gate.refuse_ungated_route({k: v for k, v in CONTRACT.items() if k != 'print_orientation_revision'}, 'x')

    def test_retained_and_export_media_routes_call_the_guard(self):
        # Both call sites sit directly after their verify_chain; the guard itself is tested above.
        root = Path(__file__).resolve().parents[1] / 'scripts'
        for name, route in (('desktop_retained_final_replacements.py', 'retained replacement delivery'),
                            ('export_media.py', 'the generic export_media renderer')):
            text = (root / name).read_text()
            self.assertIn(f"refuse_ungated_route(chain", text)
            self.assertIn(route, text)


class CardAndVideoRouteTests(GateRecordTests):
    """GPT r140 round 3: standalone card builders refuse marked masters; video selection animates only a gated one."""

    def binding_file(self):
        path = self.root / 'b.json'
        path.write_text('{}')
        return {'path': 'b.json', 'sha256': hashlib.sha256(path.read_bytes()).hexdigest()}

    def test_standalone_card_builders_refuse_marked_masters(self):
        import primary_object_framing as pof
        spec = {'original_binding': self.binding_file(), 'primary_object_framing': {}}
        with patch('image_request.verify_chain', return_value=self.chain), \
                self.assertRaisesRegex(ValueError, 'never through the standalone primary-object card builders'):
            pof.validate_card_source(spec, (1440, 1440), 'm' * 64, self.root, 'square-blur-r1')
        unmarked = {**self.chain, 'contract': {k: v for k, v in CONTRACT.items() if k != 'print_orientation_revision'}}
        with patch('image_request.verify_chain', return_value=unmarked), \
                patch.object(pof, 'load', side_effect=RuntimeError('past the guard')):
            with self.assertRaisesRegex(RuntimeError, 'past the guard'):
                pof.validate_card_source(spec, (1440, 1440), 'm' * 64, self.root, 'square-blur-r1')

    def test_compose_image_set_refuses_marked_masters(self):
        import compose_image_set as cis
        source = self.root / 'm.png'
        source.write_bytes(b'master')
        with patch('image_request.verify_chain', return_value=self.chain), \
                self.assertRaisesRegex(ValueError, 'never through compose_image_set'):
            cis.photo_provenance(self.root, source, 'studio', binding='b.json', policy={}, job='j')
        unmarked = {**self.chain, 'contract': {k: v for k, v in CONTRACT.items() if k != 'print_orientation_revision'},
                    'contract_path': 'missing.json'}
        with patch('image_request.verify_chain', return_value=unmarked), \
                patch.object(gate, 'refuse_ungated_route', wraps=gate.refuse_ungated_route) as guard:
            try:
                cis.photo_provenance(self.root, source, 'studio', binding='b.json', policy={}, job='j')
            except (KeyError, TypeError, ValueError):
                pass  # later provenance checks need a fuller fixture; only the guard matters here
        guard.assert_called_once()

    def video_fixture(self, contract, identity_gate=None):
        import video_studio_selection as vss
        master = self.root / 'm.png'
        master.write_bytes(b'studio master')
        msha = hashlib.sha256(master.read_bytes()).hexdigest()
        binding = self.binding_file()
        asset = {'role': 'studio', 'master_path': 'm.png', 'master_sha256': msha, 'generation_binding': binding,
                 'assessment_revision': 'scent-1', **({'identity_gate': identity_gate} if identity_gate else {})}
        review = {'product_name': 'KAYALI Eden', 'product_type': 'perfume', 'assets': [asset],
                  'scent_assessment': {'revision': 'scent-1'}}
        reviews = self.root / 'data/state/reviews'
        reviews.mkdir(parents=True, exist_ok=True)
        (reviews / 'j.json').write_text(json.dumps(review))
        scores = {c: 4 for c in vss.CRITERIA}
        plan = {'job_id': 'j', 'references': [{'sha256': 'o' * 64}], 'studio_selection': {
            'revision': 'video-studio-selection-r1', 'source_context_sha256': vss.source_context_sha(review),
            'selected_sha256': msha, 'motion_adaptation': 'Slow lateral drift across the studio set, label stays readable.',
            'candidates': [{'sha256': msha, 'disposition': 'eligible', 'technical_source_pass': True,
                            'full_product_and_label_payoff_feasible': True, 'scores': scores,
                            'observations': {c: 'observed on the actual master' for c in vss.CRITERIA}}]}}
        chain = {**self.chain, 'master_sha256': msha,
                 'contract': {**contract, 'product_inputs': [{'sha256': 'o' * 64, 'model_input': True}]}}
        return vss, plan, chain, msha, review

    def gate_for(self, msha, check_status='pass', vis=None):
        check = {'status': check_status, 'master_sha256': msha, 'revision': pdir.REVISION}
        chain = {**self.chain, 'master_sha256': msha}
        with patch('image_request.verify_chain', return_value=chain), patch.object(pdir, 'measure', return_value=check):
            return self.pin(gate.build(self.root / 'b.json', vis or visual(master=msha), root=self.root), f'gate-{check_status}.json')

    def test_video_selection_animates_a_marked_studio_only_after_its_passing_gate(self):
        vss, plan, chain, msha, _ = self.video_fixture(CONTRACT)
        stub = lambda *a, **k: chain
        with self.assertRaisesRegex(ValueError, 'needs a passing identity gate'):
            vss.validate(plan, self.root, verify_chain=stub)
        failed = self.gate_for(msha, 'fail')
        vss, plan, chain, msha, _ = self.video_fixture(CONTRACT, failed)
        with self.assertRaisesRegex(ValueError, 'never exported'):
            vss.validate(plan, self.root, verify_chain=lambda *a, **k: chain)
        passed = self.gate_for(msha)
        vss, plan, chain, msha, _ = self.video_fixture(CONTRACT, passed)
        selected, path = vss.validate(plan, self.root, verify_chain=lambda *a, **k: chain)
        self.assertEqual((selected['sha256'], selected['identity_gate']), (msha, passed))

    def test_video_selection_leaves_unmarked_history_and_its_context_hash_unchanged(self):
        unmarked = {k: v for k, v in CONTRACT.items() if k != 'print_orientation_revision'}
        vss, plan, chain, msha, review = self.video_fixture(unmarked)
        selected, _ = vss.validate(plan, self.root, verify_chain=lambda *a, **k: chain)
        self.assertEqual(set(selected), {'sha256', 'role', 'path', 'generation_binding', 'assessment_revision'})
        # Pools without a gate keep the exact pre-r140 record, so pinned video contexts still verify.
        legacy = {'candidates': {msha: {'sha256': msha, 'role': 'studio', 'path': 'm.png',
                                        'generation_binding': review['assets'][0]['generation_binding'],
                                        'assessment_revision': 'scent-1'}},
                  'product_name': review.get('product_name'), 'product_type': 'perfume', 'bottle_references': None,
                  'handbag_identity': None, 'scent_assessment_revision': 'scent-1', 'product_details_revision': None}
        self.assertEqual(vss.source_context_sha(review),
                         hashlib.sha256(json.dumps(legacy, sort_keys=True, separators=(',', ':')).encode()).hexdigest())


class MarkedBindingTests(GateRecordTests):
    """Card builders that pin only a binding file read its request's print marker without full chain verification."""

    def bound(self, request_body, name='r'):
        request = self.root / f'{name}-request.json'
        request.write_text(json.dumps(request_body))
        binding = self.root / f'{name}-binding.json'
        binding.write_text(json.dumps({'request': {'path': request.name, 'sha256': hashlib.sha256(request.read_bytes()).hexdigest()}}))
        return binding, request

    def test_marked_requests_are_refused_and_unmarked_or_unreadable_left_to_delivery(self):
        marked, _ = self.bound({'request_id': 'x', 'print_orientation_revision': 'print-orientation-r1'}, 'marked')
        with self.assertRaisesRegex(ValueError, 'never through the surround scent-card builder'):
            gate.refuse_marked_binding(marked, 'the surround scent-card builder', root=self.root)
        unmarked, _ = self.bound({'request_id': 'y'}, 'unmarked')
        gate.refuse_marked_binding(unmarked, 'x', root=self.root)
        legacy = self.root / 'legacy-binding.json'
        legacy.write_text(json.dumps({'master': {}}))
        gate.refuse_marked_binding(legacy, 'x', root=self.root)  # no request pin: predates request bindings, never marked
        for marked_flag in (True, False):  # GPT r140 round 4: a missing pinned request holds, marked or not
            gone, request = self.bound({'request_id': 'z', **({'print_orientation_revision': 'print-orientation-r1'} if marked_flag else {})}, f'gone-{marked_flag}')
            request.unlink()
            with self.subTest(marked=marked_flag), self.assertRaisesRegex(ValueError, 'unavailable'):
                gate.refuse_marked_binding(gone, 'x', root=self.root)
        broken = self.root / 'broken-binding.json'
        broken.write_text(json.dumps({'request': {'path': 'r.json'}}))
        with self.assertRaisesRegex(ValueError, 'Malformed request pin'):
            gate.refuse_marked_binding(broken, 'x', root=self.root)
        tampered, request = self.bound({'request_id': 't'}, 'tampered')
        request.write_text(json.dumps({'request_id': 't', 'print_orientation_revision': 'print-orientation-r1'}))
        with self.assertRaisesRegex(ValueError, 'Bound request changed'):
            gate.refuse_marked_binding(tampered, 'x', root=self.root)

    def test_surround_prepare_refuses_before_writing_when_the_request_is_marked_or_missing(self):
        # GPT r140 round 4: the real public surround entry point, with nothing written on refusal.
        import scent_card_surround as surround
        from PIL import Image
        root = self.root.resolve()
        source = root / 'master.png'
        Image.new('RGB', (400, 300), 'white').save(source)
        for name, body, remove in (('marked', {'print_orientation_revision': 'print-orientation-r1'}, False),
                                   ('missing', {}, True)):
            binding, request = self.bound(body, name)
            if remove:
                request.unlink()
            spec = {'job': 'j', 'variant': 'v', 'source_asset_id': 'a', 'source_role': 'studio',
                    'source': {'path': str(source), 'sha256': hashlib.sha256(source.read_bytes()).hexdigest(),
                               'subject_box': [150, 100, 250, 250], 'protected_box': [140, 90, 260, 260], 'crop': [50, 0, 350, 300]},
                    'original_binding': {'path': str(binding.resolve()), 'sha256': hashlib.sha256(binding.read_bytes()).hexdigest()}}
            out = root / f'out-{name}'
            with self.subTest(name=name), patch('compose_image_set.ROOT', root), \
                    self.assertRaisesRegex(ValueError, 'never through the surround scent-card builder' if not remove else 'unavailable'):
                surround.prepare_source(spec, out)
            self.assertFalse(out.exists())

    def test_card_extension_original_binding_refuses_a_marked_request(self):
        import scent_card_extension as ext
        marked, _ = self.bound({'print_orientation_revision': 'print-orientation-r1'}, 'm')
        record = {'path': str(marked), 'sha256': hashlib.sha256(marked.read_bytes()).hexdigest()}
        with patch('compose_image_set.ROOT', self.root):  # the request resolves against the builders' root
            with self.assertRaisesRegex(ValueError, 'never through the scent-card extension builders'):
                ext._original_binding(record, self.root)
        unmarked, _ = self.bound({}, 'u')
        record = {'path': str(unmarked), 'sha256': hashlib.sha256(unmarked.read_bytes()).hexdigest()}
        with patch('compose_image_set.ROOT', self.root):
            self.assertEqual(ext._original_binding(record, self.root), unmarked.resolve())

    def test_every_binding_only_card_builder_and_partial_release_calls_a_guard(self):
        scripts = Path(__file__).resolve().parents[1] / 'scripts'
        ext = (scripts / 'scent_card_extension.py').read_text()
        self.assertNotRegex(ext, r"_verified\((request|spec)\['original_binding'\]")
        self.assertEqual(ext.count("_original_binding(request['original_binding']") + ext.count("_original_binding(spec['original_binding']"), 3)
        surround_ext = (scripts / 'scent_card_surround_extension.py').read_text()
        self.assertNotRegex(surround_ext, r"_verified\(request\['original_binding'\]")
        self.assertEqual(surround_ext.count("_original_binding(request['original_binding']"), 2)
        self.assertEqual((scripts / 'scent_card_surround.py').read_text().count('refuse_marked_binding('), 2)
        for name, route in (('photo_family_partial.py', 'photo-family partial release'),
                            ('ordinary_photo_missing.py', 'partial ordinary-photo delivery')):
            text = (scripts / name).read_text()
            self.assertIn("refuse_ungated_route(chain.get('contract') or {}", text)
            self.assertIn(route, text)


class VideoDeliveryGateTests(GateRecordTests):
    """GPT r140 round 3: video delivery re-checks the animated studio's gate from the pinned submitted composition."""

    def source(self, marked, identity_gate=None, msha='m' * 64):
        request = self.root / f'request-{marked}.json'
        request.write_text(json.dumps({'request_id': 'x', **({'print_orientation_revision': 'print-orientation-r1'} if marked else {})}))
        binding = self.root / f'binding-{marked}.json'
        binding.write_text(json.dumps({'request': {'path': request.name, 'sha256': hashlib.sha256(request.read_bytes()).hexdigest()}}))
        return {'studio_source': {'sha256': msha, 'role': 'studio', 'path': 'm.png',
                                  'generation_binding': {'path': binding.name, 'sha256': hashlib.sha256(binding.read_bytes()).hexdigest()},
                                  **({'identity_gate': identity_gate} if identity_gate else {})}}

    def test_marked_studio_videos_deliver_only_with_the_passing_gate(self):
        import video_studio_selection as vss
        self.assertIsNone(vss.require_delivered_gate(self.root, {'studio_selection': {}}))  # submitted before r140
        self.assertIsNone(vss.require_delivered_gate(self.root, self.source(False)))
        with self.assertRaisesRegex(ValueError, 'without its passing identity gate'):
            vss.require_delivered_gate(self.root, self.source(True))
        passed = self.pin(self.build('pass', visual()))
        self.assertEqual(vss.require_delivered_gate(self.root, self.source(True, passed))['status'], 'pass')
        failed = self.pin(self.build('fail', visual()), 'failed.json')
        for composition in (self.source(True, failed), self.source(False, failed), self.source(True, passed, msha='z' * 64)):
            with self.subTest(), self.assertRaisesRegex(ValueError, 'failed its identity gate or the gate names another master'):
                vss.require_delivered_gate(self.root, composition)

    def video_member(self, composition):
        root = self.root.resolve()
        comp = root / 'submitted-composition.json'
        comp.write_text(json.dumps(composition))
        binding = root / 'video-binding.json'
        binding.write_text(json.dumps({'submitted_composition': {'path': comp.name, 'sha256': hashlib.sha256(comp.read_bytes()).hexdigest()}}))
        return root, {'role': 'video', 'source_binding': {'path': binding.name, 'sha256': hashlib.sha256(binding.read_bytes()).hexdigest()}}

    def test_video_source_gate_is_read_from_the_pinned_composition(self):
        import first_try_delivery as ftd
        root, r = self.video_member(self.source(True))
        with self.assertRaisesRegex(ValueError, 'without its passing identity gate'):
            ftd._video_source_gate(root, r)
        passed = self.pin(self.build('pass', visual()))
        root, r = self.video_member(self.source(True, passed))
        self.assertEqual(ftd._video_source_gate(root, r)['status'], 'pass')
        (self.root / passed['path']).unlink()  # the gate disappears after acceptance
        with self.assertRaisesRegex(ValueError, 'changed or missing'):
            ftd._video_source_gate(root, r)
        root, r = self.video_member({'studio_selection': {}})  # submitted before r140
        self.assertIsNone(ftd._video_source_gate(root, r))

    def test_before_write_recheck_refuses_a_video_whose_gate_disappeared(self):
        # GPT r140 round 4: the final before-write validator re-reads the video's source gate.
        import first_try_delivery as ftd
        passed = self.pin(self.build('pass', visual()))
        root, r = self.video_member(self.source(True, passed))
        video = root / 'outputs' / 'v.mp4'
        video.parent.mkdir(parents=True, exist_ok=True)
        video.write_bytes(b'video bytes')
        vsha = hashlib.sha256(video.read_bytes()).hexdigest()
        member = {**r, 'job': 'j', 'asset_id': 'a', 'slot': 's', 'sha256': vsha, 'path': 'outputs/v.mp4'}
        manifest = root / 'manifest.json'
        manifest.write_text(json.dumps({'exports': [member]}))
        body = {'first_try_delivery': {'revision': ftd.REVISION, 'authorization': {}, 'manifest': {
                    'path': manifest.name, 'sha256': hashlib.sha256(manifest.read_bytes()).hexdigest()}},
                'job': 'j', 'asset_id': 'a', 'slot': 's', 'sha256': vsha, 'source': str(video), 'signature': 'sig',
                'destination': str(root / 'dest' / 'v.mp4'), 'parent_id': 'parent'}
        store = type('Store', (), {'root': root})()
        job = {'review_signature': 'sig', 'route': {'id': 'parent'}}
        with patch.object(ftd, 'authority'), patch.object(ftd, 'current_job', return_value=(job, {})), \
                patch.object(ftd.desktop, 'destination', return_value=root / 'dest'), \
                patch.object(ftd.desktop, 'uploads_enabled', return_value=True):
            self.assertTrue(ftd.recheck_before_write(store, body, check_release=False))
            (self.root / passed['path']).unlink()
            with self.assertRaisesRegex(ValueError, 'changed or missing'):
                ftd.recheck_before_write(store, body, check_release=False)


if __name__ == '__main__':
    unittest.main()

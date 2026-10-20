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
        for bad, message in ((visual(master='x' * 64), 'another master'), ({**visual(), 'model': ''}, 'provenance'),
                             (visual(verdict='fail'), 'names its defect'), ({**visual(), 'extra': 1}, 'exactly')):
            with self.subTest(message=message), self.assertRaisesRegex(ValueError, message):
                self.build('pass', bad)

    def test_reviewer_routing_is_external_but_provenance_and_identity_still_apply(self):
        review = {**visual(), 'reviewer': 'independent-review-task', 'model': 'claude-opus-5-5',
                  'reasoning_effort': 'high'}
        self.assertEqual(self.build('pass', review)['visual_identity'], review)
        self.assertEqual(self.build('fail', review)['status'], 'fail')
        for key in ('reviewer', 'model', 'reasoning_effort'):
            for invalid in (' ', None, 1):
                with self.subTest(key=key, value=invalid), self.assertRaisesRegex(ValueError, 'provenance'):
                    self.build('pass', {**review, key: invalid})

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
            return ftg.additional_authority(self.root, descriptor, {'job': 'j', 'role': 'studio', 'print_orientation_revision': 'print-orientation-r1'})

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

    def test_regeneration_stays_print_marked_and_follows_only_a_marked_attempt(self):
        # GPT r140 branch review: an unmarked retry would skip its own gate.
        d, _ = self.authority()
        with patch('image_request.verify_chain', return_value={**self.chain, 'contract': CONTRACT}):
            for retry in ({'job': 'j', 'role': 'studio'}, {'job': 'j', 'role': 'studio', 'print_orientation_revision': 'other'}):
                with self.subTest(retry=retry), self.assertRaisesRegex(ValueError, 'stays print-marked'):
                    ftg.additional_authority(self.root, d, retry)
            r2 = {'job': 'j', 'role': 'studio', 'print_orientation_revision': 'print-orientation-r2'}
            self.assertEqual(ftg.additional_authority(self.root, d, r2)['attempt'], 2)
        unmarked = {k: v for k, v in CONTRACT.items() if k != 'print_orientation_revision'}
        with self.assertRaisesRegex(ValueError, 'Only a print-marked attempt'):
            self.regenerate(d, unmarked)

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
        contract = {'job': 'j', 'role': 'studio', 'print_orientation_revision': 'print-orientation-r1', 'first_try_workflow_revision': ftg.REVISION,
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
        contract = {'job': 'j', 'role': 'studio', 'print_orientation_revision': 'print-orientation-r1', 'first_try_workflow_revision': ftg.REVISION,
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
        contract = {'job': 'j', 'role': 'studio', 'print_orientation_revision': 'print-orientation-r1', 'first_try_workflow_revision': ftg.REVISION,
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
        contract = {'job': 'j', 'role': 'studio', 'print_orientation_revision': 'print-orientation-r1', 'first_try_workflow_revision': ftg.REVISION,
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


class MarkerFixture(GateRecordTests):
    """Marked and unmarked master fixtures (no tests of its own)."""

    def master(self, name='m.png', marked=True):
        from PIL import Image
        path = self.root.resolve() / name
        Image.new('RGB', (400, 300), tuple(hashlib.sha256(name.encode()).digest()[:3])).save(path)  # unique bytes per name
        digest = hashlib.sha256(path.read_bytes()).hexdigest()
        if marked:
            gate.mark_master(self.root, {'master': {'sha256': digest}, 'request_id': 'img-j-studio-1',
                                         'request': {'path': 'r.json', 'sha256': '0' * 64}})
        return path, digest

    def spec_file(self, body, name='spec.json'):
        path = self.root.resolve() / name
        path.write_text(json.dumps(body))
        return path


class MarkedMasterTests(MarkerFixture):
    """GPT r140 branch review: routes given a master by path and hash refuse marked bytes even without a binding."""

    def test_bind_marks_a_print_marked_master_before_writing_its_binding(self):
        import image_request
        for marked in (True, False):
            folder = self.root / f'req-{marked}'
            folder.mkdir()
            request = folder / 'request.json'
            body = {'request_id': f'img-{marked}', 'job': 'j', **({'print_orientation_revision': 'print-orientation-r1'} if marked else {})}
            request.write_text(json.dumps(body))
            master, digest = self.master(f'bind-{marked}.png', marked=False)
            original = gate.mark_master

            def first(root, binding):
                self.assertFalse((folder / 'binding.json').exists())  # the marker always comes first
                return original(root, binding)
            with self.subTest(marked=marked), patch.object(image_request, 'verify_request', return_value=(body, {})), \
                    patch.object(gate, 'mark_master', side_effect=first) as mark:
                image_request.bind(request, master, 'imagegen', 'Sent exactly the request model inputs.', root=self.root)
                self.assertEqual(mark.called, marked)
                self.assertEqual(gate.master_marked(digest, self.root), marked)
        self.assertFalse(gate.master_marked('not-a-sha', self.root))

    def test_mark_existing_backfills_marked_bindings_and_reports_unreadable_requests(self):
        def bound(folder, body, remove=False):
            folder = self.root / folder
            folder.mkdir(parents=True)
            request = folder / 'request.json'
            request.write_text(json.dumps(body))
            digest = hashlib.sha256(folder.name.encode()).hexdigest()
            (folder / 'binding.json').write_text(json.dumps({'request_id': 'x', 'master': {'sha256': digest},
                'request': {'path': str(request.relative_to(self.root)), 'sha256': hashlib.sha256(request.read_bytes()).hexdigest()}}))
            if remove:
                request.unlink()
            return digest
        marked = bound('outputs/a', {'print_orientation_revision': 'print-orientation-r1'})
        plain = bound('assets/b', {})
        gone = bound('data/c', {'print_orientation_revision': 'print-orientation-r1'}, remove=True)
        result = gate.mark_existing(self.root)
        self.assertEqual(result['marked'], [f'{gate.MARKERS}/{marked}.json'])
        self.assertEqual([u['binding'] for u in result['unknown']], ['data/c/binding.json'])
        self.assertEqual([gate.master_marked(d, self.root) for d in (marked, plain, gone)], [True, False, False])
        self.assertEqual(gate.mark_existing(self.root)['marked'], [f'{gate.MARKERS}/{marked}.json'])  # idempotent

    def test_generic_export_refuses_marked_bytes_without_a_binding_at_plan_and_render(self):
        import export_media
        source, digest = self.master()
        spec = self.spec_file({'output_dir': 'out', 'assets': [{'id': 'a', 'source': source.name, 'product_type': 'perfume'}]})
        with patch.object(export_media, 'ROOT', self.root):
            with self.assertRaisesRegex(ValueError, 'never through the generic export_media renderer'):
                export_media.build_plan(spec)
            with self.assertRaisesRegex(ValueError, 'never through the generic export_media renderer'):
                export_media.render({'source': str(source), 'source_sha256': digest, 'geometry': {}}, self.root / 'x.png')
            plain, _ = self.master('plain.png', marked=False)
            spec = self.spec_file({'output_dir': 'out', 'assets': [{'id': 'a', 'source': plain.name, 'product_type': 'perfume'}]}, 'plain.json')
            try:
                export_media.build_plan(spec)
            except (ValueError, KeyError, TypeError) as error:
                self.assertNotIn('AGENTS r140', str(error))  # unmarked history is never refused by this guard

    def test_compose_image_set_refuses_marked_bytes_without_a_binding(self):
        import compose_image_set as cis
        source, _ = self.master()
        with patch.object(cis, 'ROOT', self.root), self.assertRaisesRegex(ValueError, 'never through compose_image_set'):
            cis.photo_provenance(self.root, source, 'studio', policy={}, job='j')

    def test_surround_builder_refuses_marked_bytes_in_both_render_branches_and_prepare(self):
        import scent_card_surround as surround
        source, digest = self.master()
        legacy = self.spec_file({'source': {'path': str(source), 'sha256': digest}, 'output_dir': str(self.root / 'legacy')})
        dynamic = self.spec_file({'source': {'path': str(source), 'sha256': digest}, 'source_receipt': 'r.json',
                                  'output_dir': str(self.root / 'dynamic')}, 'dynamic.json')
        prepare = {'job': 'j', 'variant': 'v', 'source_asset_id': 'a', 'source_role': 'studio',
                   'source': {'path': str(source), 'sha256': digest, 'subject_box': [150, 100, 250, 250],
                              'protected_box': [140, 90, 260, 260], 'crop': [50, 0, 350, 300]}}
        with patch('compose_image_set.ROOT', self.root.resolve()):
            for spec in (legacy, dynamic):
                with self.subTest(spec=spec.name), self.assertRaisesRegex(ValueError, 'never through the surround scent-card builder'):
                    surround.render(spec)
            with self.assertRaisesRegex(ValueError, 'never through the surround scent-card builder'):
                surround.prepare_source(prepare, self.root / 'prepared')
        self.assertFalse(any((self.root / name).exists() for name in ('legacy', 'dynamic', 'prepared')))

    def test_extension_builders_refuse_marked_bytes_or_binding_before_writing(self):
        import scent_card_extension as ext
        import scent_card_surround_extension as surround_ext
        source, digest = self.master()
        base = {'job': 'j', 'variant': 'v', 'source_asset_id': 'a', 'source_role': 'studio',
                'source': {'path': str(source), 'sha256': digest, 'crop': [0, 0, 200, 300],
                           'subject_box': [50, 100, 150, 250], 'protected_box': [40, 90, 160, 260]}}
        with patch('compose_image_set.ROOT', self.root.resolve()):
            for name, call in (('extension', ext._prepare), ('surround-extension', surround_ext._prepare)):
                spec = self.spec_file({**base, 'output_dir': str(self.root / name)}, f'{name}.json')
                with self.subTest(name), self.assertRaisesRegex(ValueError, 'never through the scent-card extension builders'):
                    call(spec)
                self.assertFalse((self.root / name).exists())
            only = self.spec_file({**base, 'source': {**base['source'], 'crop': [50, 0, 350, 300],
                                   'subject_box': [150, 100, 250, 250], 'protected_box': [140, 90, 260, 260]},
                                   'output_dir': str(self.root / 'source-only')}, 'source-only.json')
            with self.assertRaisesRegex(ValueError, 'never through the scent-card extension builders'):
                ext.source_only(only)
            self.assertFalse((self.root / 'source-only').exists())
            # An unmarked master with a marked binding is refused before the strip or prompt is written.
            plain, plain_sha = self.master('plain.png', marked=False)
            request = self.root / 'marked-request.json'
            request.write_text(json.dumps({'print_orientation_revision': 'print-orientation-r1'}))
            binding = self.root / 'marked-binding.json'
            binding.write_text(json.dumps({'request': {'path': str(request), 'sha256': hashlib.sha256(request.read_bytes()).hexdigest()}}))
            spec = self.spec_file({**base, 'source': {**base['source'], 'path': str(plain), 'sha256': plain_sha},
                                   'original_binding': {'path': str(binding), 'sha256': hashlib.sha256(binding.read_bytes()).hexdigest()},
                                   'output_dir': str(self.root / 'bound')}, 'bound.json')
            with self.assertRaisesRegex(ValueError, 'never through the scent-card extension builders'):
                ext._prepare(spec)
            self.assertFalse((self.root / 'bound').exists())

    def test_normal_delivery_refuses_marked_bytes_on_the_legacy_branch(self):
        import image_qa
        _, digest = self.master()
        job = {'id': 'j', 'date': '2026-10-20', 'product_type': 'perfume'}
        asset = {'asset_id': 'a', 'role': 'studio', 'file': {'sha256': 's' * 64}, 'master_sha256': digest, 'export_profile': 'square'}
        gate_ = image_qa.provenance_ready(self.root, job, asset, 'ctx', {'revision': 'x'}, {})
        self.assertFalse(gate_['ok'])
        self.assertTrue(any('never through normal, required or prepared delivery' in i for i in gate_['issues']))

    def test_video_delivery_reads_the_marker_when_the_source_has_no_binding(self):
        import video_studio_selection as vss
        _, digest = self.master()
        with self.assertRaisesRegex(ValueError, 'without its passing identity gate'):
            vss.require_delivered_gate(self.root, {'studio_source': {'sha256': digest, 'role': 'studio', 'path': 'm.png'}})
        self.assertIsNone(vss.require_delivered_gate(self.root, {'studio_source': {'sha256': 'f' * 64, 'role': 'studio'}}))

    def test_video_delivery_checks_the_recorded_selection_too(self):
        # GPT r140 branch review: a composition without studio_source still records the selected studio's hash.
        import video_studio_selection as vss
        _, digest = self.master()
        with self.assertRaisesRegex(ValueError, 'without its passing identity gate'):
            vss.require_delivered_gate(self.root, {'studio_selection': {'selected_sha256': digest}})
        self.assertIsNone(vss.require_delivered_gate(self.root, {'studio_selection': {'selected_sha256': 'f' * 64}}))
        with self.assertRaisesRegex(ValueError, 'differs from the selected studio'):
            vss.require_delivered_gate(self.root, {'studio_selection': {'selected_sha256': 'f' * 64},
                                                   'studio_source': {'sha256': digest, 'role': 'studio'}})

    def test_card_proof_cache_depends_on_the_bound_request(self):
        import scene_proof_cache as cache
        root = self.root.resolve()

        def pinned(name, data):
            path = root / name
            path.write_bytes(data)
            return {'path': str(path), 'sha256': hashlib.sha256(data).hexdigest()}
        request = pinned('request.json', json.dumps({'request_id': 'x'}).encode())
        binding = pinned('binding.json', json.dumps({'request': request}).encode())
        source = pinned('source.png', b'master')
        receipt = root / 'receipt.json'
        receipt.write_text(json.dumps({'revision': 'scent-surround-source-r1', 'kind': 'original-square-crop', 'source': source,
                                       'scene': pinned('scene.png', b'scene'), 'original_binding': binding}))
        self.assertIn(request['path'], cache._dependencies(receipt, root / 'source.png'))
        Path(request['path']).unlink()  # a vanished request makes the proof uncacheable, so the validator runs
        with self.assertRaises(ValueError):
            cache._dependencies(receipt, root / 'source.png')


class SavedCardEvidenceTests(MarkerFixture):
    """GPT r140 fix review: evidence saved before a master was marked never builds new output afterwards."""

    def mark(self, path):
        gate.mark_master(self.root, {'master': {'sha256': hashlib.sha256(path.read_bytes()).hexdigest()},
                                     'request_id': 'img-j-studio-1', 'request': {'path': 'r.json', 'sha256': '0' * 64}})

    def base(self, source, **source_fields):
        return {'job': 'j', 'variant': 'v', 'source_asset_id': 'a', 'source_role': 'studio',
                'source': {'path': str(source), 'sha256': hashlib.sha256(source.read_bytes()).hexdigest(), **source_fields}}

    def test_extension_bind_and_reframe_refuse_once_the_master_is_marked(self):
        import scent_card_extension as ext
        import scent_card_surround_extension as surround_ext
        with patch('compose_image_set.ROOT', self.root.resolve()):
            source, _ = self.master('ext.png', marked=False)
            spec = self.spec_file({**self.base(source, crop=[0, 0, 200, 300], subject_box=[50, 100, 150, 250],
                                   protected_box=[40, 90, 160, 260]), 'output_dir': str(self.root / 'ext')}, 'ext.json')
            request = ext._prepare(spec)
            surround_source, _ = self.master('surround.png', marked=False)
            surround_spec = self.spec_file({**self.base(surround_source, subject_box=[150, 100, 250, 250],
                                            protected_box=[140, 90, 260, 260]), 'canvas_size': [400, 400], 'placement': [0, 50],
                                            'output_dir': str(self.root / 'surround')}, 'surround.json')
            surround_request = surround_ext._prepare(surround_spec)
            only_source, _ = self.master('only.png', marked=False)
            only = self.spec_file({**self.base(only_source, crop=[50, 0, 350, 300], subject_box=[150, 100, 250, 250],
                                   protected_box=[140, 90, 260, 260]), 'output_dir': str(self.root / 'only')}, 'only.json')
            parent = ext.source_only(only)
            for path in (source, surround_source, only_source):
                self.mark(path)  # as the one-time backfill does for evidence prepared before markers
            raw = self.root / 'raw.png'
            __import__('PIL.Image').Image.new('RGB', (300, 300), 'white').save(raw)
            attestation = 'Sent exactly the request model inputs.'
            with self.assertRaisesRegex(ValueError, 'never through the scent-card extension builders'):
                ext.bind(request, raw, 'imagegen', attestation)
            self.assertFalse((request.parent / 'card-scene.png').exists())
            with self.assertRaisesRegex(ValueError, 'never through the scent-card extension builders'):
                surround_ext.bind(surround_request, raw, 'imagegen', attestation)
            self.assertFalse((surround_request.parent / 'card-scene.png').exists())
            with self.assertRaisesRegex(ValueError, 'never through the scent-card extension builders'):
                ext.reframe(parent, only_source, 10, None, self.root / 'reframed')
            self.assertFalse((self.root / 'reframed').exists())

    def test_direct_scent_card_render_refuses_marked_bytes_only_when_writing(self):
        import compose_image_set as cis
        source, _ = self.master()
        out = self.root / 'card.png'
        with patch.object(cis, 'ROOT', self.root):
            with self.assertRaisesRegex(ValueError, 'never through compose_image_set'):
                cis.scent_card(source, None, [], (1440, 1440), out, 't', 's', layout_version='square-blur-r1')
            with self.assertRaisesRegex(ValueError, 'authenticated card-stage extension'):  # replay: past the guard
                cis.scent_card(source, None, [], (1440, 1440), None, 't', 's', layout_version='square-blur-r1')
        self.assertFalse(out.exists())

    def test_a_warmed_proof_cache_rechecks_a_vanished_bound_request(self):
        import scene_proof_cache as cache
        root = self.root.resolve()

        def pinned(name, data):
            path = root / name
            path.write_bytes(data)
            return {'path': str(path), 'sha256': hashlib.sha256(data).hexdigest()}
        request = pinned('request.json', json.dumps({'request_id': 'x'}).encode())
        binding = pinned('binding.json', json.dumps({'request': request}).encode())
        source = pinned('source.png', b'master')
        receipt = root / 'receipt.json'
        receipt.write_text(json.dumps({'revision': 'scent-surround-source-r1', 'kind': 'original-square-crop', 'source': source,
                                       'scene': pinned('scene.png', b'scene'), 'original_binding': binding}))
        calls = []

        def loader(receipt_path, source_path):
            calls.append(1)
            cache.recorded_bytes(source_path)  # a recorded read, so a success may be cached
            gate.refuse_marked_binding(binding['path'], 'the surround scent-card builder', root)  # reads the request
            return __import__('PIL.Image').Image.new('RGB', (1, 1)), {'ok': True}
        with cache.proof_session('test'):
            self.assertEqual(cache.verified_evidence(receipt, Path(source['path']), {}, loader), {'ok': True})
            self.assertEqual(cache.verified_evidence(receipt, Path(source['path']), {}, loader), {'ok': True})
            self.assertEqual(len(calls), 1)  # warmed: the second validation came from the cache
            Path(request['path']).unlink()
            with self.assertRaisesRegex(ValueError, 'unavailable'):
                cache.verified_evidence(receipt, Path(source['path']), {}, loader)


if __name__ == '__main__':
    unittest.main()

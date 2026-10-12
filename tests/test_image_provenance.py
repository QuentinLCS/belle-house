"""Scene contract r3, request prepare/bind, and compositor provenance (real compose paths)."""
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import compose_image_set as compose
import image_request
import image_set_direction as direction
import image_fixtures as fx

REAL_CONFIG = json.loads((Path(__file__).resolve().parents[1] / 'config/workflow.json').read_text())
SCENT = REAL_CONFIG['scent_card_policy']
JOB = '2026-10-09-midday'


class Root(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(); self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        fx.config(self.root, scent_card_policy=SCENT); fx.ledger(self.root, [])
        p = patch.object(compose, 'ROOT', self.root); p.start(); self.addCleanup(p.stop)
        import export_media
        p = patch.object(export_media, 'ROOT', self.root); p.start(); self.addCleanup(p.stop)

    def enforce(self, legacy_entries=None, registry_sha=True):
        policy = {'revision': 'image-observed-qa-r1', 'enforce': True, 'scene_contract_revision': 'scene-contract-r3'}
        if legacy_entries is not None:
            reg = fx.write_json(self.root / 'data/state/image-qa-legacy.json', {'entries': legacy_entries})
            policy.update(legacy_registry='data/state/image-qa-legacy.json',
                          legacy_registry_sha256=fx.sha(reg) if registry_sha else 'stale')
        fx.config(self.root, image_qa=policy, scent_card_policy=SCENT)


class CompositorRegressionTests(Root):
    def with_job(self, spec, job=JOB):
        s = json.loads(spec.read_text()); s['job'] = job; spec.write_text(json.dumps(s)); return s

    def test_nested_asset_contract_with_stale_prompt_is_rejected(self):
        # Before the fix compose() validated only a top-level scene_contract, so this
        # spec rendered 3 crops + 1 card although the hero contract's prompt changed.
        spec, *_ = fx.compose_fixture(self.root)
        (self.root / 'contracts/hero-prompt.txt').write_text('edited after binding')
        with self.assertRaisesRegex(ValueError, 'Stale or missing prompt'):
            compose.compose(spec)
        self.assertFalse((self.root / 'render').exists())

    def test_nested_contract_for_another_role_is_rejected(self):
        spec, *_ = fx.compose_fixture(self.root)
        s = json.loads(spec.read_text())
        s['assets'][0]['scene_contract'] = s['assets'][1]['scene_contract']  # studio contract on hero
        spec.write_text(json.dumps(s))
        with self.assertRaisesRegex(ValueError, 'for the studio photograph'):
            compose.compose(spec)

    def test_legacy_spec_still_renders_and_records_provenance(self):
        spec, *_ = fx.compose_fixture(self.root)
        out = compose.compose(spec)
        provenance = json.loads((out / 'provenance.json').read_text())
        self.assertEqual(provenance['hero']['mode'], 'legacy_contract')
        self.assertEqual(provenance['notes_source']['mode'], 'legacy_contract')

    def test_enforced_policy_rejects_unbound_new_master_including_notes_source(self):
        spec, masters, *_ = fx.compose_fixture(self.root, contracts=False)
        self.with_job(spec)
        self.enforce(legacy_entries=[{'job': JOB, 'asset_id': 'x', 'role': 'hero', 'master_sha256': fx.sha(masters['hero'])},
                                     {'job': JOB, 'asset_id': 'y', 'role': 'detail', 'master_sha256': fx.sha(masters['studio'])}])
        # Hero and studio are registered legacy masters; the third/notes master is not.
        with self.assertRaisesRegex(ValueError, 'scent-photo: new product photographs require'):
            compose.compose(spec)

    def test_registered_legacy_masters_render_but_a_changed_registry_does_not(self):
        spec, masters, *_ = fx.compose_fixture(self.root, contracts=False)
        self.with_job(spec)
        roles = {'hero': 'hero', 'studio': 'detail', 'extra': 'extra'}
        entries = [{'job': JOB, 'asset_id': r, 'role': roles[r], 'master_sha256': fx.sha(m)} for r, m in masters.items()]
        self.enforce(legacy_entries=entries, registry_sha=False)
        with self.assertRaisesRegex(ValueError, 'registry is missing or changed'):
            compose.compose(spec)
        self.enforce(legacy_entries=entries)
        out = compose.compose(spec)
        self.assertTrue(json.loads((out / 'provenance.json').read_text())['hero']['legacy_registry_authorized'])

    def test_legacy_master_is_scoped_to_its_job_and_source_photograph(self):
        spec, masters, *_ = fx.compose_fixture(self.root, contracts=False)
        roles = {'hero': 'hero', 'studio': 'detail', 'extra': 'extra'}
        entries = [{'job': JOB, 'asset_id': r, 'role': roles[r], 'master_sha256': fx.sha(m)} for r, m in masters.items()]
        self.enforce(legacy_entries=entries)
        with self.assertRaisesRegex(ValueError, 'name the spec "job"'):
            compose.compose(spec)
        s = self.with_job(spec, '2026-10-06-evening')
        with self.assertRaisesRegex(ValueError, 'hero: new product photographs require'):
            compose.compose(spec)
        self.with_job(spec)
        swapped = [{**e, 'role': 'hero' if e['role'] == 'detail' else e['role']} for e in entries]
        self.enforce(legacy_entries=swapped)  # studio master registered only as a hero photograph
        with self.assertRaisesRegex(ValueError, 'studio: new product photographs require'):
            compose.compose(spec)
        # Notes entries authorize a master only with an unambiguous photo_variant.
        notes_only = [e for e in entries if e['role'] != 'extra'] + [{'job': JOB, 'asset_id': 'n', 'role': 'notes', 'master_sha256': fx.sha(masters['extra'])}]
        self.enforce(legacy_entries=notes_only)
        with self.assertRaisesRegex(ValueError, 'scent-photo: new product photographs require'):
            compose.compose(spec)
        self.enforce(legacy_entries=notes_only[:-1] + [{**notes_only[-1], 'photo_variant': None}])
        compose.compose(spec)


class BoundRequestCompositionTests(Root):
    def bound_spec(self):
        spec, masters, *_ = fx.compose_fixture(self.root, contracts=False)
        bindings = {}
        for role, colour in [('hero', '#556677'), ('studio', '#775566'), ('extra', '#667755')]:
            binding, m = fx.bound_master(self.root, JOB, role, colour)
            bindings[role] = (binding, m)
        s = json.loads(spec.read_text())
        for a, role in zip(s['assets'], ['hero', 'studio', 'extra']):
            binding, m = bindings[role]
            a.update(source=str(m), expected_sha256=fx.sha(m), generation_binding=str(binding))
        s.update(notes_source=str(bindings['extra'][1]), notes_source_sha256=fx.sha(bindings['extra'][1]),
                 paired_photo_sources=[str(bindings['hero'][1]), str(bindings['studio'][1])], job=JOB)
        spec.write_text(json.dumps(s))
        self.enforce()
        return spec, bindings

    def test_bound_chain_renders_and_receipts_name_the_request(self):
        spec, bindings = self.bound_spec()
        out = compose.compose(spec)
        provenance = json.loads((out / 'provenance.json').read_text())
        self.assertEqual({p['mode'] for p in provenance.values()}, {'request_bound'})
        self.assertEqual(provenance['notes_source']['master_sha256'], fx.sha(bindings['extra'][1]))
        card = json.loads((out / 'notes-layouts.json').read_text())[0]
        self.assertEqual(card['notes_provenance']['request_id'], provenance['scent-photo']['request_id'])

    def test_bound_master_of_another_job_or_unnamed_job_is_rejected(self):
        spec, bindings = self.bound_spec()
        s = json.loads(spec.read_text()); s['job'] = '2026-10-06-evening'; spec.write_text(json.dumps(s))
        with self.assertRaisesRegex(ValueError, 'belongs to job 2026-10-09-midday'):
            compose.compose(spec)
        s.pop('job'); s['output_dir'] = str(self.root / 'render-2'); spec.write_text(json.dumps(s))
        with self.assertRaisesRegex(ValueError, 'name the spec "job"'):
            compose.compose(spec)

    def test_binding_of_another_request_master_is_rejected(self):
        spec, bindings = self.bound_spec()
        s = json.loads(spec.read_text())
        s['assets'][1]['generation_binding'] = str(bindings['hero'][0])  # hero request on studio master
        spec.write_text(json.dumps(s))
        with self.assertRaisesRegex(ValueError, 'differ from the bound generation result'):
            compose.compose(spec)

    def test_replaced_master_bytes_and_changed_contract_are_rejected(self):
        spec, bindings = self.bound_spec()
        fx.master(bindings['studio'][1], '#000000')
        s = json.loads(spec.read_text()); s['assets'][1]['expected_sha256'] = fx.sha(bindings['studio'][1]); spec.write_text(json.dumps(s))
        with self.assertRaisesRegex(ValueError, 'differ from the bound generation result'):
            compose.compose(spec)

    def test_contract_edit_after_request_is_rejected(self):
        spec, bindings = self.bound_spec()
        contract = self.root / 'outputs' / JOB / 'scene-contracts/hero-scene-contract-r3.json'
        d = json.loads(contract.read_text()); d['palette'].append('gold'); contract.write_text(json.dumps(d))
        with self.assertRaisesRegex(ValueError, 'Scene contract changed'):
            compose.compose(spec)

    def test_r3_contract_without_binding_is_rejected(self):
        spec, bindings = self.bound_spec()
        s = json.loads(spec.read_text())
        s['assets'][0].pop('generation_binding')
        s['assets'][0]['scene_contract'] = str(self.root / 'outputs' / JOB / 'scene-contracts/hero-scene-contract-r3.json')
        spec.write_text(json.dumps(s))
        with self.assertRaisesRegex(ValueError, 'needs its generation binding'):
            compose.compose(spec)

    def test_pairings_propagate_each_masters_binding(self):
        spec, bindings = self.bound_spec()
        s = json.loads(spec.read_text())
        box = s['notes_subject_box']
        s['paired_photo_bindings'] = {
            'context': {'path': str(bindings['hero'][1]), 'sha256': fx.sha(bindings['hero'][1]), 'subject_box': box,
                        'generation_binding': str(bindings['hero'][0])},
            'studio': {'path': str(bindings['studio'][1]), 'sha256': fx.sha(bindings['studio'][1]), 'subject_box': box}}
        s['output_dir'] = str(self.root / 'pairings'); spec.write_text(json.dumps(s))
        # The studio pairing lacks its master's binding: the card panel would be unbound.
        with self.assertRaisesRegex(ValueError, 'studio: new product photographs require'):
            compose.compose_pairings(spec)
        s['paired_photo_bindings']['studio']['generation_binding'] = str(bindings['studio'][0])
        s['output_dir'] = str(self.root / 'pairings-2'); spec.write_text(json.dumps(s))
        out = compose.compose_pairings(spec)
        for variant, role in [('scent-photo', 'extra'), ('context', 'hero'), ('studio', 'studio')]:
            card = json.loads((out / variant / 'notes-layouts.json').read_text())[0]
            self.assertEqual(card['notes_provenance']['mode'], 'request_bound')
            self.assertEqual(card['notes_provenance']['master_sha256'], fx.sha(bindings[role][1]))


class ContractAndRequestTests(Root):
    def other_set(self, composition=None, light='broad_soft', job='2026-10-06-evening', role='hero'):
        m = fx.master(self.root / f'outputs/{job}/masters/{role}.png', {'hero': '#123456', 'studio': '#223456', 'extra': '#323456'}[role])
        return fx.ledger_entry(job, role, fx.sha(m), composition or fx.SET_VARIETY['studio'], light)

    def test_week_comparison_missing_stale_and_complete(self):
        entry = self.other_set(); fx.ledger(self.root, [entry])
        missing = fx.r3_contract(self.root, JOB, 'hero')
        with self.assertRaisesRegex(ValueError, 'missing current masters: 2026-10-06-evening/hero'):
            fx.historical_request(missing, root=self.root)
        stale = fx.r3_contract(self.root, JOB, 'hero', compared=['0' * 64])
        with self.assertRaisesRegex(ValueError, 'Stale week comparison'):
            fx.historical_request(stale, root=self.root)
        complete = fx.r3_contract(self.root, JOB, 'hero', compared=[entry['master_sha256']])
        self.assertTrue(fx.historical_request(complete, root=self.root).is_file())

    def test_untyped_ledger_entry_must_be_classified(self):
        entry = self.other_set(); entry['composition'] = None; fx.ledger(self.root, [entry])
        c = fx.r3_contract(self.root, JOB, 'hero', compared=[entry['master_sha256']])
        with self.assertRaisesRegex(ValueError, 'lacks a typed composition'):
            fx.historical_request(c, root=self.root)

    def test_repeated_recipe_needs_typed_non_palette_reason(self):
        entry = self.other_set(composition={**fx.SET_VARIETY['hero'], 'setting_family': 'linen-table'}, light='practical_mixed')
        fx.ledger(self.root, [entry])
        bare = fx.r3_contract(self.root, JOB, 'hero', compared=[entry['master_sha256']])
        with self.assertRaisesRegex(ValueError, 'add a typed repetition reason'):
            direction.validate_scene_contract(bare, root=self.root)
        palette = fx.r3_contract(self.root, JOB, 'hero', compared=[entry['master_sha256']], reasons=[
            {'target': entry['master_sha256'], 'basis': 'intentional_series', 'reason': 'Different palette: navy and cyan instead of warm ivory and gold tones'}])
        with self.assertRaisesRegex(ValueError, 'palette or colour change is not a reason'):
            direction.validate_scene_contract(palette, root=self.root)
        typed = fx.r3_contract(self.root, JOB, 'hero', compared=[entry['master_sha256']], reasons=[
            {'target': entry['master_sha256'], 'basis': 'product_geometry_constraint',
             'reason': 'Only the front label face is evidenced, so a label-up overhead pose is the one supported non-upright view'}])
        direction.validate_scene_contract(typed, root=self.root)

    def test_distinct_photographic_execution_excuses_a_hero_collision_with_concrete_changes(self):
        # e.g. an upright close-window tearoom hero typed like another set's upright tailoring hero.
        entry = self.other_set(composition={**fx.SET_VARIETY['hero'], 'setting_family': 'linen-table'}, light='practical_mixed')
        fx.ledger(self.root, [entry])
        def contract(changes):
            return fx.r3_contract(self.root, JOB, 'hero', compared=[entry['master_sha256']], reasons=[
                {'target': entry['master_sha256'], 'basis': 'distinct_photographic_execution',
                 'reason': 'Same coarse typed recipe, but a different physical scene and optics on screen', 'changes': changes}])
        for bad, message in [(None, 'needs changes keyed by'),
                             ({'mood': 'calmer and more romantic than the other image'}, 'needs changes keyed by'),
                             ({'construction_or_context': 'Different palette: navy and cyan tones instead of gold'}, 'at least 2 concrete'),
                             ({'construction_or_context': 'Tearoom window ledge with porcelain cups and steam',
                               'light_and_shadow': 'pink and lilac tones instead of warm gold'}, 'at least 2 concrete')]:
            with self.assertRaisesRegex(ValueError, message):
                direction.validate_scene_contract(contract(bad), root=self.root)
        direction.validate_scene_contract(contract({
            'construction_or_context': 'Tearoom window ledge with porcelain cups and steam instead of a tailoring bench',
            'physical_interaction': 'Bottle stands between saucers on wet marble rather than among pinned cloth',
            'light_and_shadow': 'Hard low window sun casts long cup shadows instead of a soft overhead lamp'}), root=self.root)

    def test_same_role_pose_sequence_as_another_set_needs_reason(self):
        entries = [self.other_set(composition={**fx.SET_VARIETY[r], 'setting_family': f'other-{r}'}, light='hard_raking', role=r)
                   for r in ('hero', 'studio', 'extra')]
        fx.ledger(self.root, entries)
        c = fx.r3_contract(self.root, JOB, 'hero', compared=[e['master_sha256'] for e in entries], light_setup='practical_mixed')
        with self.assertRaisesRegex(ValueError, 'role-by-role pose sequence'):
            direction.validate_scene_contract(c, root=self.root)

    def test_lesson_copied_from_another_set_this_week_is_rejected(self):
        other = fx.r3_contract(self.root, '2026-10-06-evening', 'studio', lesson='Shared boilerplate lesson about soft controlled glass edges')
        ref_sha = json.loads(other.read_text())['research_references'][0]['sha256']
        entry = self.other_set(role='studio'); entry.update(contract_path=str(other.relative_to(self.root)), contract_sha256=fx.sha(other))
        fx.ledger(self.root, [entry])
        c = fx.r3_contract(self.root, JOB, 'hero', compared=[entry['master_sha256']], lesson='Shared boilerplate lesson about soft controlled glass edges')
        d = json.loads(c.read_text()); ref = self.root / 'outputs' / JOB / 'scene-contracts/hero-reference.jpg'
        ref.write_bytes((self.root / 'outputs/2026-10-06-evening/scene-contracts/studio-reference.jpg').read_bytes())
        d['research_references'][0]['sha256'] = ref_sha; c.write_text(json.dumps(d))
        with self.assertRaisesRegex(ValueError, 'copied verbatim'):
            direction.validate_scene_contract(c, root=self.root)

    def test_contract_requires_physical_light_space_and_identity_only_reference(self):
        for override, message in [
            ({'materials': {'transmitting_regions': 'clear glass', 'through_glass': 'navy fabric behind', 'opaque_regions': 'cap', 'packshot_lighting_excluded': False}}, 'packshot_lighting_excluded'),
            ({'lighting': {'light_setup': 'broad_soft', 'dominant_effect': 'soft light', 'visible_consequences': ['x'], 'fill_limit': 'low', 'atmosphere': 'clear', 'sources': []}}, 'dominant_effect'),
            ({'space': {'foreground': 'REQUIRED', 'midground': 'm', 'background': 'b'}}, 'space'),
        ]:
            c = fx.r3_contract(self.root, JOB, 'hero', **override)
            with self.assertRaisesRegex(ValueError, message):
                direction.validate_scene_contract(c, root=self.root)
        c = fx.r3_contract(self.root, JOB, 'hero')
        d = json.loads(c.read_text()); d['product_inputs'][0]['use'] = 'layout_and_lighting'; c.write_text(json.dumps(d))
        with self.assertRaisesRegex(ValueError, 'identity/material references only'):
            direction.validate_scene_contract(c, root=self.root)

    def test_two_upright_poses_in_one_set_are_rejected(self):
        variety = {**fx.SET_VARIETY, 'hero': {**fx.SET_VARIETY['hero'], 'pose': 'upright', 'support': 'standing_on_surface'}}
        c = fx.r3_contract(self.root, JOB, 'hero', variety=variety)
        with self.assertRaisesRegex(ValueError, 'Too many upright'):
            direction.validate_scene_contract(c, root=self.root)

    def test_prompt_is_prioritised_and_request_is_immutable(self):
        c = fx.r3_contract(self.root, JOB, 'hero')
        request = fx.historical_request(c, root=self.root)
        r = json.loads(request.read_text())
        prompt = (request.parent / 'prompt.txt').read_text()
        order = [prompt.index(k) for k in ('PRODUCT', 'SITUATION', 'COMPOSITION', 'LIGHT', 'SPACE', 'MATERIAL', 'AVOID')]
        self.assertEqual(order, sorted(order))
        self.assertIn('Do not copy their backdrop, lighting or highlights', prompt)
        self.assertIn('Sources: key warm 3000K light at camera right (off frame)', prompt)
        self.assertIn('Shadow side at least two stops below', prompt)
        self.assertEqual(len(r['model_inputs']), 1)
        self.assertEqual(r['research_only'], [json.loads(c.read_text())['research_references'][0]['sha256']])
        self.assertNotIn('reference.jpg', json.dumps(r['model_inputs']))
        with self.assertRaisesRegex(ValueError, 'immutable'):
            fx.historical_request(c, root=self.root)

    def test_bind_records_attestation_and_verify_detects_prompt_edits(self):
        binding, m = fx.bound_master(self.root, JOB, 'hero', '#445566')
        b = json.loads(binding.read_text())
        self.assertEqual(b['proof_level'], 'attested_not_cryptographic')
        self.assertEqual(b['master']['native_size'], [1448, 1086])
        chain = image_request.verify_chain(binding, root=self.root)
        self.assertEqual(chain['master_sha256'], fx.sha(m))
        with self.assertRaisesRegex(ValueError, 'already bound'):
            image_request.bind(binding.parent / 'request.json', m, 'tool', 'Sent the recorded prompt and inputs exactly.', root=self.root)
        (binding.parent / 'prompt.txt').write_text('edited')
        with self.assertRaisesRegex(ValueError, 'prompt changed'):
            image_request.verify_chain(binding, root=self.root)

    def test_bind_rejects_non_landscape_master(self):
        c = fx.r3_contract(self.root, JOB, 'hero')
        request = fx.historical_request(c, root=self.root)
        square = self.root / 'square.png'
        from PIL import Image
        Image.new('RGB', (100, 100)).save(square)
        with self.assertRaisesRegex(ValueError, 'not a 4:3'):
            image_request.bind(request, square, 'tool', 'Sent the recorded prompt and inputs exactly.', root=self.root)

    def test_ledger_record_supersedes_previous_master(self):
        binding, m = fx.bound_master(self.root, JOB, 'hero', '#445566')
        first = direction.ledger_record(binding, root=self.root, at='2026-10-01T10:00:00+00:00', basis='QA-accepted hero nomination')
        self.assertEqual(first['composition'], fx.SET_VARIETY['hero'])
        contract = self.root / 'outputs' / JOB / 'scene-contracts/hero-scene-contract-r3.json'
        d = json.loads(contract.read_text()); d['avoid'] = ['second attempt']; contract.write_text(json.dumps(d))
        request = fx.historical_request(contract, root=self.root)
        m2 = fx.master(self.root / 'outputs' / JOB / 'masters/hero-r2.png', '#998877')
        b2 = image_request.bind(request, m2, 'tool', 'Sent the recorded prompt and inputs exactly.', root=self.root)
        direction.ledger_record(b2, root=self.root, at='2026-10-01T11:00:00+00:00', basis='QA-accepted replacement')
        entries = json.loads((self.root / 'data/state/image-context-history.json').read_text())['entries']
        self.assertEqual([e['status'] for e in entries], ['superseded', 'current'])
        self.assertEqual(entries[0]['superseded_at'], '2026-10-01T11:00:00+00:00')
        self.assertEqual(entries[1]['setting_kind'], 'location')
        journal = (self.root / 'data/state/state-patches.jsonl').read_text()
        self.assertIn('image-context-history.json', journal)  # written through state_patch (journal + backup)
        with self.assertRaisesRegex(ValueError, 'basis'):
            direction.ledger_record(b2, root=self.root)

    def test_request_edited_after_prepare_is_rejected_even_with_recomputed_hashes(self):
        import hashlib
        request = fx.historical_request(fx.r3_contract(self.root, JOB, 'hero'), root=self.root)
        prompt = request.parent / 'prompt.txt'
        original, original_prompt = request.read_text(), prompt.read_text()
        image_request.verify_request(request, root=self.root)
        def new_prompt(r):
            prompt.write_text('A different prompt'); r['prompt_sha256'] = hashlib.sha256(b'A different prompt').hexdigest()
        for edit in [lambda r: r.update(model_inputs=[]), lambda r: r.update(feedback_revision='2026-09-01-feedback-r1'), new_prompt]:
            r = json.loads(original); prompt.write_text(original_prompt)
            edit(r); request.write_text(json.dumps(r))
            with self.assertRaisesRegex(ValueError, 'differs from the one its contract compiles to|prompt changed'):
                image_request.verify_request(request, root=self.root)


STUDIO_SCENE = {'situation': 'A constructed studio set: two offset matte peach paper planes stepped at different heights on a seamless sweep.',
                'action': 'The bottle lies horizontally on the upper plane, its base touching the paper edge.',
                'anchors': ['folded paper step edge', 'loose bergamot slice at true size']}


class StudioRoleTests(Root):
    """Feedback r46: photos 2 and 3 are studio work; variety is within the studio."""

    def prompt(self, role, **kw):
        request = fx.historical_request(fx.r3_contract(self.root, JOB, role, **kw), root=self.root)
        return (request.parent / 'prompt.txt').read_text(), json.loads(request.read_text())

    def test_studio_and_extra_compile_as_controlled_studio_sets(self):
        for role, label in [('studio', 'photo 2 of 3'), ('extra', 'photo 3 of 3')]:
            prompt, record = self.prompt(role, scene=STUDIO_SCENE)
            self.assertIn(label, prompt)
            self.assertIn('not a real-world location or landscape', prompt)
            self.assertIn('Set elements:', prompt); self.assertIn('Surface character:', prompt)
            self.assertNotIn('Recognisable anchors', prompt); self.assertNotIn('Natural irregularity', prompt)
            self.assertIn('a clean controlled backdrop and deliberate deep focus are valid', prompt)
            self.assertNotIn('uniformly sharp backgrounds', prompt)
            self.assertNotIn('painted-looking distant scenery', prompt)
            self.assertEqual(record['compiler_revision'], 'image-prompt-compiler-r2')
        prompt, _ = self.prompt('hero')
        self.assertIn('photo 1 of 3, the context photograph: the bottle in a recognisable place', prompt)
        self.assertIn('Recognisable anchors:', prompt)
        self.assertIn('distant detail inconsistent with the chosen focus plan', prompt)
        order = [prompt.index(k) for k in ('ROLE', 'PRODUCT', 'SITUATION', 'COMPOSITION', 'LIGHT', 'SPACE', 'MATERIAL', 'AVOID')]
        self.assertEqual(order, sorted(order))

    def test_studio_roles_cannot_be_turned_into_locations_and_families_must_name_the_set(self):
        c = fx.r3_contract(self.root, JOB, 'studio', scene={**STUDIO_SCENE, 'setting_kind': 'location'})
        with self.assertRaisesRegex(ValueError, 'studio photographs by design'):
            direction.validate_scene_contract(c, root=self.root)
        hero = fx.r3_contract(self.root, JOB, 'hero', scene={**STUDIO_SCENE, 'setting_kind': 'studio'})
        self.assertIn('constructed set', (fx.historical_request(hero, root=self.root).parent / 'prompt.txt').read_text())
        generic = {**fx.SET_VARIETY, 'studio': {**fx.SET_VARIETY['studio'], 'setting_family': 'studio-flat-lay'}}
        c = fx.r3_contract(self.root, JOB, 'studio', variety=generic)
        with self.assertRaisesRegex(ValueError, 'names a class, not this set'):
            direction.validate_scene_contract(c, root=self.root)

    def test_shared_studio_classification_across_the_week_is_not_a_repeat(self):
        m = fx.master(self.root / 'outputs/2026-10-06-evening/masters/detail.png', '#112233')
        other = fx.ledger_entry('2026-10-06-evening', 'studio', fx.sha(m),
                                {**fx.SET_VARIETY['studio'], 'setting_family': 'terracotta-cloth-flat-lay'}, 'broad_soft',
                                setting_kind='studio')
        fx.ledger(self.root, [other])
        c = fx.r3_contract(self.root, JOB, 'studio', scene=STUDIO_SCENE, compared=[other['master_sha256']])
        self.assertTrue(fx.historical_request(c, root=self.root).is_file())
        # The same set construction is still a repeat that needs a typed reason.
        fx.ledger(self.root, [{**other, 'composition': {**other['composition'], 'setting_family': 'smoked-glass-studio'}}])
        with self.assertRaisesRegex(ValueError, 'add a typed repetition reason'):
            direction.validate_scene_contract(c, root=self.root)
        reason = {'target': other['master_sha256'], 'basis': 'studio_construction_variation',
                  'reason': 'Stepped paper planes with a horizontal bottle replace the draped cloth and ingredient ring; hard side shadow instead of soft top light'}
        varied = fx.r3_contract(self.root, JOB, 'studio', scene=STUDIO_SCENE, compared=[other['master_sha256']], reasons=[reason])
        direction.validate_scene_contract(varied, root=self.root)
        hero = fx.r3_contract(self.root, JOB, 'hero', compared=[other['master_sha256']], reasons=[reason])
        with self.assertRaisesRegex(ValueError, 'studio and extra photographs only'):
            direction.validate_scene_contract(hero, root=self.root)

    def test_opaque_white_regions_are_not_banned_by_the_packshot_rule(self):
        opaque = {'transmitting_regions': 'none', 'opaque_regions': 'white lacquered body, ivory cap and gold lettering',
                  'packshot_lighting_excluded': True}
        prompt, _ = self.prompt('studio', scene=STUDIO_SCENE, materials=opaque, crop_plan='whole bottle x35-65%, centred')
        self.assertIn('keep their real colour, including white or ivory', prompt)
        self.assertNotIn('pale or white body', prompt)
        self.assertNotIn('fixed pale interior', prompt)
        self.assertIn('whole bottle x35-65%, centred', prompt)  # string crop plans compile
        clear, _ = self.prompt('extra', scene=STUDIO_SCENE)
        self.assertIn("a fixed pale interior copied from the reference that hides this scene", clear)


if __name__ == '__main__':
    unittest.main()

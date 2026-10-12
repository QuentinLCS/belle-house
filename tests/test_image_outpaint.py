"""Bound generated edit sources keep originals authoritative and old requests stable."""
import copy
import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import image_request as ir
import image_fixtures as fx


class OutpaintRequests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(); self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        fx.config(self.root); fx.ledger(self.root, [])
        self.original = fx.r3_contract(self.root, '2026-10-09-midday', 'extra')
        self.request = fx.historical_request(self.original, root=self.root)
        self.master = fx.master(self.root / 'original-master.png', '#885522')
        self.binding = ir.bind(self.request, self.master, 'fixture', 'Fixture original image prepared from exact ordered inputs.', root=self.root)
        self.contract = self.original.with_name('outpaint-contract.json')
        self.data = json.loads(self.original.read_text())
        self.data['edit_source'] = dict(path=str(self.master), sha256=fx.sha(self.master),
            use='composition_outpaint_only', identity_authority=False,
            generation_binding=str(self.binding), generation_binding_sha256=fx.sha(self.binding),
            preserve='Preserve bottle, label, support, shadows and glass from the existing composition.',
            operation='Extend real orange studio background around the original centre to fit all crops.')
        self.save()

    def save(self):
        fx.write_json(self.contract, self.data)

    def test_original_request_unchanged_and_edit_round_trip(self):
        original_before = self.request.read_bytes()
        old_body, old_prompt, old_id, _ = ir.build_request(self.original, root=self.root)
        request = fx.historical_request(self.contract, root=self.root)
        r, _ = ir.verify_request(request, root=self.root)
        self.assertEqual([i['use'] for i in r['model_inputs']], ['identity_material_only', 'composition_outpaint_only'])
        text = ir.resolve(r['prompt_path'], self.root).read_text()
        self.assertIn('PRODUCT (image 1)', text)
        self.assertNotIn('PRODUCT (image 1, image 2)', text)
        self.assertIn('EDIT SOURCE (image 2)', text)
        self.assertFalse(r['edit_source']['identity_authority'])
        out = fx.master(self.root / 'outpaint-master.png', '#995533')
        bound = ir.bind(request, out, 'fixture', 'Fixture original plus generated scene sent in exact input order.', root=self.root)
        chain = ir.verify_chain(bound, root=self.root)
        self.assertEqual(chain['master_sha256'], fx.sha(out))
        self.assertEqual(chain['edit_source']['sha256'], fx.sha(self.master))
        self.assertEqual(chain['edit_source']['prior_request_id'], json.loads(self.request.read_text())['request_id'])
        self.assertEqual(self.request.read_bytes(), original_before)
        new_body, new_prompt, new_id, _ = ir.build_request(self.original, root=self.root)
        self.assertEqual((old_body, old_prompt, old_id), (new_body, new_prompt, new_id))
        self.assertNotIn('edit_source', new_body)
        ir.verify_request(self.request, root=self.root)

    def test_invalid_edit_declarations_rejected(self):
        original = copy.deepcopy(self.data)
        for field, bad in [('identity_authority', True), ('use', 'identity_material_only'),
                           ('generation_binding_sha256', 'stale'), ('sha256', 'stale'), ('operation', '')]:
            with self.subTest(field=field):
                self.data = copy.deepcopy(original); self.data['edit_source'][field] = bad; self.save()
                with self.assertRaises(ValueError): fx.historical_request(self.contract, root=self.root)
        for value in (None, [], 'source.png'):
            self.data = copy.deepcopy(original); self.data['edit_source'] = value; self.save()
            with self.assertRaises(ValueError): fx.historical_request(self.contract, root=self.root)

    def test_wrong_job_role_or_product_rejected(self):
        original = copy.deepcopy(self.data)
        for field, value in [('job', '2026-10-09-evening'), ('role', 'studio'), ('product', 'Other perfume')]:
            with self.subTest(field=field):
                self.data = copy.deepcopy(original); self.data[field] = value
                if field == 'role': self.data['composition'] = self.data['set_variety'][value]
                self.save()
                with self.assertRaisesRegex(ValueError, 'same (job and role|exact product)'):
                    fx.historical_request(self.contract, root=self.root)

    def test_source_chain_mutation_and_ordering_rejected_after_prepare(self):
        request = fx.historical_request(self.contract, root=self.root)
        before = request.read_bytes(); data = json.loads(before)
        data['model_inputs'].reverse(); fx.write_json(request, data)
        with self.assertRaisesRegex(ValueError, 'differs'): ir.verify_request(request, root=self.root)
        request.write_bytes(before)
        self.master.write_bytes(b'changed')
        with self.assertRaises(ValueError): ir.verify_request(request, root=self.root)

    def test_a_source_of_same_bytes_still_requires_its_complete_prior_chain(self):
        request = fx.historical_request(self.contract, root=self.root)
        original_contract = json.loads(self.original.read_text())
        original_contract['scene']['action'] += ' changed'
        fx.write_json(self.original, original_contract)
        with self.assertRaisesRegex(ValueError, 'Scene contract changed'):
            ir.verify_request(request, root=self.root)

    def test_second_outpaint_is_rejected(self):
        request = fx.historical_request(self.contract, root=self.root)
        out = fx.master(self.root / 'first-edit.png', '#998833')
        binding = ir.bind(request, out, 'fixture', 'Outpaint edit used exact source and original reference.', root=self.root)
        second = copy.deepcopy(self.data)
        second['edit_source'].update(path=str(out), sha256=fx.sha(out),
            generation_binding=str(binding), generation_binding_sha256=fx.sha(binding))
        self.contract = self.contract.with_name('second-outpaint.json'); self.data = second; self.save()
        with self.assertRaisesRegex(ValueError, 'one outpaint only'):
            fx.historical_request(self.contract, root=self.root)

    def test_same_bytes_at_different_source_path_rejected(self):
        alias = self.root / 'duplicate-master.png'; alias.write_bytes(self.master.read_bytes())
        self.data['edit_source']['path'] = str(alias); self.save()
        with self.assertRaisesRegex(ValueError, 'prior binding master path'):
            fx.historical_request(self.contract, root=self.root)

    def test_nested_edit_has_bounded_depth(self):
        token = ir._EDIT_DEPTH.set(1)
        try:
            with self.assertRaisesRegex(ValueError, 'one outpaint only'): fx.historical_request(self.contract, root=self.root)
        finally: ir._EDIT_DEPTH.reset(token)


if __name__ == '__main__': unittest.main()

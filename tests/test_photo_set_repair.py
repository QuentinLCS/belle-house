"""Real prepare/bind chains: scoped repair metadata cannot launder other sources."""
import copy
import json
import tempfile
import unittest
from pathlib import Path
from tests import image_fixtures as fx
from tests.scope_evidence import current_queue
from tests.test_four_photo_sets import VARIETY
import image_request
import photo_set_repair as repair
import set_palette_qa


class RepairTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(); self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name).resolve(); fx.config(self.root); fx.ledger(self.root, [])
        current_queue(self, 'job')
        self.originals = {}; self.selected = {}; self.finals = {}; self.paths = {}
        for i, role in enumerate(repair.ROLES):
            p = fx.r3_contract(self.root, 'job', role, variety=copy.deepcopy(VARIETY), revision='scene-contract-r4')
            request = image_request.prepare(p, root=self.root)
            binding = image_request.bind(request, fx.master(self.root/f'{role}.png', ['blue','red','green','gray'][i]),
                        'isolated-test', 'Synthetic fixture generation, never production QA.', root=self.root)
            self.paths[role] = p; self.originals[role] = self.pin(request); self.selected[role] = self.pin(binding)
            chain = image_request.verify_chain(binding, root=self.root)
            self.finals[repair.ASSET_ROLE[role]] = [{'generation_binding':str(binding.relative_to(self.root)),
                    'master_sha256':chain['master_sha256']}]
        self.old = copy.deepcopy(self.selected)
        self.rebind('studio_alt')
        self.data = {'revision':repair.REVISION,'job':'job','original_requests':self.originals,
                     'selected_bindings':self.selected,'repairs':{'studio_alt':{'mode':'regenerated',
                     'original_binding':self.old['studio_alt'],'reason':'Repair actual containment while preserving all three sibling photographs.'}}}
        self.save()

    def pin(self, p): return {'path':str(p.relative_to(self.root)), 'sha256':fx.sha(p)}

    def rebind(self, role, product=None):
        d=json.loads(self.paths[role].read_text());d['set_variety'][role]['setting_family'] += '-repair'
        d['composition']=copy.deepcopy(d['set_variety'][role])
        if product: d['product']=product
        p=self.paths[role].with_name(role+'-repair.json');fx.write_json(p,d)
        req=image_request.prepare(p,root=self.root)
        b=image_request.bind(req,fx.master(self.root/f'{role}-repair.png','purple'),'isolated-test',
                             'Synthetic fixture generation, never production QA.',root=self.root)
        self.selected[role]=self.pin(b);chain=image_request.verify_chain(b,root=self.root)
        self.finals[repair.ASSET_ROLE[role]][0].update(generation_binding=str(b.relative_to(self.root)),master_sha256=chain['master_sha256'])

    def save(self):
        p=fx.write_json(self.root/'bridge.json',self.data)
        for rows in self.finals.values():rows[0]['photo_set_repair']=self.pin(p)

    def test_authentic_scoped_repair_passes_and_old_prompt_unchanged(self):
        before={p:fx.sha(p) for p in self.root.rglob('prompt.txt')}
        self.assertEqual(repair.validate(self.root,self.finals)['repairs'],['studio_alt'])
        self.assertEqual(set_palette_qa.master_issues(self.root,self.finals),[])
        self.assertEqual(before,{p:fx.sha(p) for p in self.root.rglob('prompt.txt')})

    def test_without_bridge_original_strict_mismatch_still_blocks(self):
        for rows in self.finals.values():rows[0].pop('photo_set_repair')
        self.assertIn('composition plan',' '.join(set_palette_qa.master_issues(self.root,self.finals)))

    def test_pre_generation_revision_does_not_claim_original_master(self):
        (self.root/self.old['studio_alt']['path']).unlink()
        self.data['repairs']['studio_alt'].update(mode='pre_generation_revision',original_binding=None);self.save()
        self.assertFalse(repair.validate(self.root,self.finals)['visual_approval_claimed'])

    def test_pre_generation_mode_cannot_hide_existing_original_binding(self):
        self.data['repairs']['studio_alt'].update(mode='pre_generation_revision',original_binding=None);self.save()
        with self.assertRaisesRegex(ValueError,'conceals'):repair.validate(self.root,self.finals)

    def test_missing_descriptor_on_one_primary_rejected(self):
        self.finals['detail'][0].pop('photo_set_repair')
        with self.assertRaisesRegex(ValueError,'share'):repair.validate(self.root,self.finals)

    def test_stale_bridge_hash_rejected(self):
        (self.root/'bridge.json').write_text('{}')
        with self.assertRaisesRegex(ValueError,'hash'):repair.validate(self.root,self.finals)

    def test_other_product_repair_rejected_even_with_valid_new_chain(self):
        self.rebind('studio_alt',product='Different fragrance');self.save()
        with self.assertRaisesRegex(ValueError,'product'):repair.validate(self.root,self.finals)

    def test_unscoped_second_role_repair_rejected(self):
        self.rebind('hero');self.save()
        with self.assertRaisesRegex(ValueError,'unscoped'):repair.validate(self.root,self.finals)

    def test_two_explicit_repairs_pass_with_two_exact_siblings(self):
        self.rebind('hero');self.data['repairs']['hero']={'mode':'regenerated','original_binding':self.old['hero'],
                   'reason':'Separately scoped hero repair preserves current product identity and palette.'};self.save()
        self.assertEqual(set(repair.validate(self.root,self.finals)['repairs']),{'hero','studio_alt'})

    def test_original_binding_for_another_role_rejected(self):
        self.data['repairs']['studio_alt']['original_binding']=self.old['hero'];self.save()
        with self.assertRaisesRegex(ValueError,'original master'):repair.validate(self.root,self.finals)

    def test_selected_master_bytes_changed_rejected(self):
        (self.root/'studio_alt-repair.png').write_bytes(b'changed')
        with self.assertRaisesRegex(ValueError,'Master bytes'):repair.validate(self.root,self.finals)

    def test_all_roles_cannot_be_scoped_as_repaired(self):
        self.data['repairs']={r:copy.deepcopy(self.data['repairs']['studio_alt']) for r in repair.ROLES};self.save()
        with self.assertRaisesRegex(ValueError,'strict subset'):repair.validate(self.root,self.finals)

    def test_original_request_prompt_tampering_rejected(self):
        req=json.loads((self.root/self.originals['studio_alt']['path']).read_text());(self.root/req['prompt_path']).write_text('altered')
        with self.assertRaisesRegex(ValueError,'prompt'):repair.validate(self.root,self.finals)


class ClosedReferenceTransitionTests(unittest.TestCase):
    """Read-only real intake evidence; no production generation or mutations."""
    def setUp(self):
        self.root=Path(__file__).resolve().parents[1]
        self.base=self.root/'outputs/box-fourth-replacement-r74/new-eight-art/2026-10-05-evening'
        self.op=self.base/'studio_alt-scene-contract-r74.json'
        self.np=self.base/'studio-alt-closed-scene-contract-r75-r2.json'
        if not self.np.is_file():self.skipTest('Local private production evidence unavailable')
        self.old=json.loads(self.op.read_text());self.new=json.loads(self.np.read_text())
        self.change={'mode':'regenerated','closed_reference_transition':repair.CLOSED_TRANSITION}

    def validate(self):
        return repair._closed_reference_transition(self.root,self.old,self.new,self.op,self.np,self.change)

    def test_exact_authenticated_closed_reference_supplement(self):
        self.assertTrue(self.validate())

    def test_identity_palette_revision_and_input_tampering_fail(self):
        changes=[('product','other'),('job','other'),('role','hero'),('palette',['other']),
                 ('generation_contract_revision','scene-contract-r4'),
                 ('product_intake_binding',{'path':'unknown','sha256':'0'*64})]
        for key,value in changes:
            previous=copy.deepcopy(self.new);self.new[key]=value
            with self.subTest(key=key),self.assertRaises(ValueError):self.validate()
            self.new=previous
        for index,key,value in [(0,'path','other.png'),(0,'sha256','0'*64),(1,'sha256',self.old['product_inputs'][1]['sha256']),
                                (1,'model_input',False),(1,'use','composition')]:
            previous=copy.deepcopy(self.new);self.new['product_inputs'][index][key]=value
            with self.subTest(index=index,key=key),self.assertRaises(ValueError):self.validate()
            self.new=previous

    def test_open_package_unapproved_review_and_extra_input_fail(self):
        for key,value in [('packaging_state','open'),('bottle_position','inside'),
                          ('closed_reference_review',{'path':'unknown','sha256':'0'*64})]:
            previous=copy.deepcopy(self.new);self.new['packaging_evidence'][key]=value
            with self.subTest(key=key),self.assertRaises(ValueError):self.validate()
            self.new=previous
        self.new['product_inputs'].append(copy.deepcopy(self.old['product_inputs'][1]))
        with self.assertRaises(ValueError):self.validate()

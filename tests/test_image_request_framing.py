"""Outgoing still requests include the actual guide and preserve legacy compiler bytes."""
import copy,json,sys,tempfile,unittest
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
sys.path.insert(0,str(Path(__file__).resolve().parent))
import image_request as request
import image_fixtures as fx
import image_crop_guide as guide
import test_inspiration_selection as selection_fixture
from scope_evidence import current_queue

class RequestFramingTests(unittest.TestCase):
    def test_legacy_request_body_and_prompt_unchanged(self):
        with tempfile.TemporaryDirectory() as td:
            root=Path(td);fx.config(root);fx.ledger(root,[])
            current_queue(self,'2026-10-09-midday')
            p=fx.r3_contract(root,'2026-10-09-midday','hero')
            body,prompt,_,_=request.build_request(p,root)
            self.assertEqual(len(body['model_inputs']),1)
            self.assertNotIn('framing_guidance',body)
            self.assertNotIn('inspiration_selection',body)
            self.assertNotIn('FRAMING GUIDE',prompt)
            with self.assertRaisesRegex(ValueError,'requires framing_guidance'):request.prepare(p,root)
    def test_actual_guide_last_and_research_not_model_input(self):
        fixture=selection_fixture.SelectionTests();fixture.setUp();self.addCleanup(fixture.doCleanups)
        current_queue(self,'perfume-a')
        root=fixture.root;fixture.validate(False)
        d=copy.deepcopy(fixture.d)
        product=root/'product.png'
        from PIL import Image
        Image.new('RGB',(300,500),'white').save(product)
        d.update(revision='scene-contract-r3',product='Exact product',feedback_revision='r88',
            generation_contract_revision='r88',product_inputs=[{'path':'product.png','sha256':fx.sha(product),'use':'identity_material_only','model_input':True}],research_references=[])
        g=root/'guide.png';guide.render(g)
        d['framing_guidance']={'revision':guide.required_revision('perfume'),'master_size':[1536,1152],'product_type':'perfume'}
        d['crop_guide']=[{'path':'guide.png','sha256':fx.sha(g),'metadata':{'path':'guide.json','sha256':fx.sha(g.with_suffix('.json'))}}]
        fixture.contract.write_text(json.dumps(d));(root/'inventory.json').write_text(json.dumps(fixture.inventory))
        with patch.object(request.direction,'validate_scene_contract_r3',return_value=d),patch.object(request,'compile_prompt',return_value='PRODUCT: image 1 is the sole identity authority.\n'),patch('drive_reference_review.validate',return_value=[]) as drive:
            body,prompt,_,_=request.build_request(fixture.contract,root)
            self.assertEqual(body['model_inputs'][-1],{'index':2,'path':'guide.png','sha256':fx.sha(g),'use':'composition_guide_only','identity_authority':False})
            self.assertEqual(body['inspiration_selection']['file_id'],'a')
            self.assertIn('PER-GENERATION INSPIRATION ADAPTATION',prompt)
            self.assertIn('PRIMARY FRAMING REQUIREMENT',prompt)
            self.assertLess(prompt.index('PRIMARY FRAMING REQUIREMENT'),prompt.index('PRODUCT:'))
            self.assertEqual(body['compiler_revision'],'image-prompt-compiler-framing-primary-r1')
            self.assertEqual(len(body['model_inputs']),2)
            out=request.prepare(fixture.contract,root,reference_run='run')
            self.assertTrue(out.exists())
            self.assertEqual(len(list((root/'data/state/reference-usage').rglob('inspiration-usage.json'))),1)
            original = out.read_bytes()
            self.assertEqual(request.preflight(out,root)['status'],'ready')
            self.assertTrue(drive.call_args.kwargs['preparing'])
            self.assertEqual(drive.call_args.kwargs['run_id'],'run')
            self.assertEqual(drive.call_args.kwargs['replay_path'],out)
            self.assertEqual(out.read_bytes(),original)

if __name__=='__main__':unittest.main()

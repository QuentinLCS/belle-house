"""Additive backfills retain authenticated source bytes without rewriting old requests."""
import copy
import json
import tempfile
import unittest
from pathlib import Path

from tests import image_fixtures as fx
from tests.scope_evidence import current_queue
from tests.test_four_photo_sets import VARIETY
import image_request
import photo_set_expansion
import set_palette_qa


class ExpansionTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
        self.root=Path(self.tmp.name).resolve();fx.config(self.root);fx.ledger(self.root,[])
        self.job='2026-10-07-midday'
        current_queue(self,self.job)

    def prepare(self,legacy=False,variety=None,scents=('test-perfume',)):
        variety=variety or VARIETY
        records={};finals={};self.originals={}
        for role,colour in zip(('hero','studio','extra'),('navy','cyan','silver')):
            asset_role='detail' if role=='studio' else role
            if legacy:
                master=fx.master(self.root/f'{role}.png',colour)
                proof=None
            else:
                binding,master=fx.bound_master(self.root,self.job,role,colour)
                proof={'kind':'generation_binding','path':str(binding.relative_to(self.root)),'sha256':fx.sha(binding)}
                chain=image_request.verify_chain(binding,root=self.root)
                for field in ('binding_path','contract_path'):
                    self.originals[chain[field]]=fx.sha(self.root/chain[field])
            records[asset_role]={'path':str(master.relative_to(self.root)),'sha256':fx.sha(master),'provenance':proof,
                'observed':{'reviewer':'fresh-reviewer','checked_at':'2026-10-03T10:00:00+07:00',
                    'independent_review':True,'composition':copy.deepcopy(variety[role]),
                    'description':'Inspected actual retained photograph: its bottle support and viewpoint match this composition.'}}
            finals[asset_role]=[{'master_path':str(master.relative_to(self.root)),'master_sha256':fx.sha(master),
                                **({'generation_binding':str(binding)} if not legacy else {})}]
        if legacy:
            registry=fx.write_json(self.root/'data/state/legacy.json',{'entries':[
                {'job':self.job,'asset_id':r,'role':r,'master_sha256':v['sha256']} for r,v in records.items()]})
            cfg=json.loads((self.root/'config/workflow.json').read_text());cfg['image_qa_policy']={
                'legacy_registry':'data/state/legacy.json','legacy_registry_sha256':fx.sha(registry)}
            fx.write_json(self.root/'config/workflow.json',cfg)
            for record in records.values():record['provenance']={'kind':'legacy_registry','path':'data/state/legacy.json','sha256':fx.sha(registry)}
        entries=[{'scent_key':scent,'source_photo_role':'studio' if role=='detail' else role,
                  'master_sha256':record['sha256'],'layout_design':layout,'asset_id':scent+role+layout}
                 for scent in scents for role,record in records.items()
                 for layout in ('square-blur-r1','square-surround-r1')]
        cards=fx.write_json(self.root/'retained-cards.json',{'job':self.job,'revision':'scent-card-variants-r2','variants':entries})
        plan=fx.write_json(self.root/'expansion-plan.json',{'revision':photo_set_expansion.REVISION,'job':self.job,
            'new_role':'studio_alt','palette':['navy','cyan','silver'],'set_variety':variety,'existing_masters':records,'retained_card_manifest':{'path':'retained-cards.json','sha256':fx.sha(cards)}})
        contract=fx.r3_contract(self.root,self.job,'studio_alt',revision='scene-contract-r4',variety=variety,
            photo_set_expansion={'path':str(plan),'sha256':fx.sha(plan)})
        request=image_request.prepare(contract,root=self.root)
        fourth=fx.master(self.root/'fourth.png','blue')
        binding=image_request.bind(request,fourth,'test-tool','Exact request and references supplied for test.',root=self.root)
        finals['studio_alt']=[{'master_path':str(fourth.relative_to(self.root)),'master_sha256':fx.sha(fourth),
                              'generation_binding':str(binding)}]
        return plan,contract,binding,finals

    def test_additive_plan_accepts_three_unchanged_r3_and_one_r4(self):
        _,_,_,finals=self.prepare()
        self.assertEqual(set_palette_qa.master_issues(self.root,finals),[])
        for path,digest in self.originals.items():self.assertEqual(fx.sha(self.root/path),digest)

    def test_legacy_sources_require_exact_root_registry(self):
        _,_,_,finals=self.prepare(legacy=True)
        self.assertEqual(set_palette_qa.master_issues(self.root,finals),[])
        cfg=json.loads((self.root/'config/workflow.json').read_text());cfg['image_qa_policy']['legacy_registry_sha256']='0'*64
        fx.write_json(self.root/'config/workflow.json',cfg)
        self.assertTrue(set_palette_qa.master_issues(self.root,finals))

    def test_mixed_revisions_without_expansion_plan_fail(self):
        _,contract,_,finals=self.prepare()
        data=json.loads(contract.read_text());data.pop('photo_set_expansion');contract.write_text(json.dumps(data))
        # Bind a genuinely new request: this still cannot implicitly authorize retained r3.
        request=image_request.prepare(contract,root=self.root)
        master=fx.master(self.root/'unplanned-fourth.png','red')
        binding=image_request.bind(request,master,'test-tool','Exact request and references supplied for test.',root=self.root)
        finals['studio_alt']=[{'master_path':str(master),'master_sha256':fx.sha(master),'generation_binding':str(binding)}]
        self.assertTrue(any('matching r4' in x for x in set_palette_qa.master_issues(self.root,finals)))

    def test_mutated_plan_invalidates_bound_request(self):
        plan,_,binding,_=self.prepare();data=json.loads(plan.read_text());data['job']='wrong-job';plan.write_text(json.dumps(data))
        with self.assertRaisesRegex(ValueError,'Expansion evidence bytes changed'):
            image_request.verify_chain(binding,root=self.root)

    def test_changed_selection_not_authorized_by_expansion(self):
        _,_,_,finals=self.prepare();finals['hero'][0]['master_sha256']='0'*64
        self.assertTrue(any('expansion evidence' in x for x in set_palette_qa.master_issues(self.root,finals)))

    def test_retained_composition_clashes_remain_truthful_but_new_one_must_differ(self):
        variety=copy.deepcopy(VARIETY)
        variety['hero']=copy.deepcopy(variety['studio'])
        _,_,_,finals=self.prepare(variety=variety)
        self.assertEqual(set_palette_qa.master_issues(self.root,finals),[])

    def test_additive_new_upright_cannot_extend_existing_upright_excess(self):
        variety=copy.deepcopy(VARIETY);variety['hero']['pose']='upright';variety['studio_alt']['pose']='upright'
        with self.assertRaisesRegex(ValueError,'Too many upright'):
            self.prepare(variety=variety)

    def test_additive_fourth_cannot_repeat_retained_composition(self):
        variety=copy.deepcopy(VARIETY);variety['studio_alt']=copy.deepcopy(variety['extra'])
        with self.assertRaisesRegex(ValueError,'two typed composition differences'):
            self.prepare(variety=variety)

    def test_cannot_omit_entire_second_scent_from_expanded_cards(self):
        from scent_card_variants import selected_photo_coverage
        _,_,_,finals=self.prepare(scents=('aventus','aventus-for-her'))
        selected=[dict(items[0],role=role) for role,items in finals.items()]
        entries=[{'scent_key':scent,'source_photo_role':'studio' if a['role']=='detail' else a['role'],
                  'master_sha256':a['master_sha256'],'layout_design':layout,'asset_id':scent+a['role']+layout}
                 for scent in ('aventus','aventus-for-her') for a in selected
                 for layout in ('square-blur-r1','square-surround-r1')]
        manifest={'revision':'scent-card-variants-r2','variants':entries}
        self.assertEqual(selected_photo_coverage(manifest,selected,self.root),[])
        manifest['variants']=[v for v in entries if v['scent_key']=='aventus']
        with self.assertRaisesRegex(ValueError,'preserve every scent'):
            selected_photo_coverage(manifest,selected,self.root)

    def test_only_retained_weekly_rhythm_is_exempt_for_authenticated_addition(self):
        _,contract,_,_=self.prepare()
        entries=[fx.ledger_entry('other-job',role,str(i+1)*64,copy.deepcopy(VARIETY[role]))
                 for i,role in enumerate(('hero','studio','extra'))]
        fx.ledger(self.root,entries)
        data=json.loads(contract.read_text())
        data['week_comparison']['compared']=[{'master_sha256':e['master_sha256']} for e in entries]
        contract.write_text(json.dumps(data))
        image_request.prepare(contract,root=self.root)
        data.pop('photo_set_expansion');contract.write_text(json.dumps(data))
        with self.assertRaisesRegex(ValueError,'role-by-role pose sequence'):
            image_request.prepare(contract,root=self.root)

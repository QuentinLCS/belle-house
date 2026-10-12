"""Synthetic, isolated whole handbag pipeline. No model request or production QA claim."""
import copy
import hashlib
import json
import sqlite3
import sys
import unittest
from pathlib import Path
from unittest.mock import patch
from PIL import Image, ImageDraw
sys.path[:0]=[str(Path(__file__).resolve().parents[1]/'scripts'),str(Path(__file__).parent)]
from tests import test_handbag_photo as handbag_fixture
from tests import image_fixtures as fx
import image_request, export_media, product_details, scent_card_variants as variants
import compose_image_set as compositor
import scent_card_extension as extension
import scent_card_surround as surround
from dashboard import Store
import automation_policy, drive_delivery, desktop_delivery


class HandbagPipelineTests(unittest.TestCase):
    setUp = handbag_fixture.HandbagPhotoTests.setUp
    contract = handbag_fixture.HandbagPhotoTests.contract
    # Only fixture builders are reused; all production validators execute normally.
    def test_actual_four_master_store_release_without_list_cards(self):
        self.root=self.root.resolve()
        patcher=patch.object(compositor,'ROOT',self.root);patcher.start();self.addCleanup(patcher.stop)
        export_patch=patch.object(export_media,'ROOT',self.root);export_patch.start();self.addCleanup(export_patch.stop)
        sources={}; assets=[]; master_hashes={}
        for index,role in enumerate(['hero','studio','extra','studio_alt']):
            contract,d=self.contract(role)
            d['handbag_identity'].update(id='fixture-bag',name='Synthetic fixture handbag')
            for field,text in [('material','Da bê'),('handles','Quai da')]:
                fact=d['handbag_identity']['identity'][field]
                fact.update(value_vi=text,translation_review={'source_value':fact['value'],'value_vi':text,'reviewer':'independent-test-fixture','checked_at':'2026-10-03T12:00:00Z','independent_review':True})
            contract.write_text(json.dumps(d));request=fx.historical_request(contract,root=self.root)
            master=self.root/f'master-{role}.png';im=Image.new('RGB',(1448,1086),(225+index,220,210));draw=ImageDraw.Draw(im)
            draw.rounded_rectangle((610,350,838,850),radius=20,fill='#704326');draw.arc((650,205,800,420),180,360,fill='#704326',width=22);im.save(master)
            binding=image_request.bind(request,master,'synthetic-fixture','Synthetic local test shapes only; no AI generation or real product validation.',root=self.root)
            image_request.verify_chain(binding,root=self.root)
            source_id='photo-'+role;public_role='detail' if role=='studio' else role;master_hashes[public_role]=fx.sha(master)
            box=[610,205,838,850];norm=[box[i]/[1448,1086][i%2] for i in range(4)]
            profiles=['square','feed','feed-4x5','story','landscape','collage-wide','collage-left']
            crop_spec=fx.write_json(self.root/f'crop-{role}.json',{'output_dir':f'planned-{role}','assets':[{'id':source_id,'source':str(master),'expected_sha256':fx.sha(master),'generation_binding':str(binding),'product_type':'handbag','profiles':profiles,'subject_box':norm,'protected_box':norm,'allow_peripheral_crop':True,'campaign_image_role':public_role}]})
            plan=export_media.build_plan(crop_spec)
            photo_dir=self.root/'outputs'/source_id;photo_dir.mkdir(parents=True)
            for entry in plan['exports']:
                self.assertEqual(entry['product_type'],'handbag');photo=photo_dir/entry['filename'];export_media.render(entry,photo);entry['output_sha256']=fx.sha(photo)
            manifest=fx.write_json(self.root/f'export-{role}.json',plan)
            for entry in plan['exports']:
                profile=entry['profile'];photo=photo_dir/entry['filename'];primary_profile='feed' if role=='hero' else 'square'
                asset={'id':source_id+'-'+profile,'role':public_role,'product_type':entry['product_type'],'path':str(photo.relative_to(self.root)),'stage':'final' if profile==primary_profile else 'draft','reuse_cleared':True,'sha256':fx.sha(photo),'format_family':source_id,'export_profile':profile,'required_export_profiles':profiles,'master_sha256':fx.sha(master),'generation_binding':str(binding.relative_to(self.root)),'export_manifest':manifest.name,'export_manifest_sha256':fx.sha(manifest)}
                assets.append(asset)
            sources[role]=(master,binding,contract,box,source_id)
        product=d['handbag_identity'];product['id']='fixture-bag';product['name']='Synthetic fixture handbag'
        product_path=fx.write_json(self.root/'product.json',product)
        spec={'revision':'product-details-r1','product_type':'handbag','card_kind':'product_details','product_key':'fixture-bag','product':{'path':'product.json','sha256':fx.sha(product_path)},'palette':{'logo_color':'#000000'},'groups':[{'label_vi':'CHẤT LIỆU','facts':[{'id':'material','identity_field':'material','label_vi':'Da bê','reference_ids':['front']}]},{'label_vi':'THIẾT KẾ','facts':[{'id':'handles','identity_field':'handles','label_vi':'Quai da','reference_ids':['front']}]}]}
        spec_path=fx.write_json(self.root/'details.json',spec);notes=product_details.compile_spec(spec_path,self.root/'compiled',self.root);meta=product_details.metadata(spec_path,spec,self.root)
        logo=self.root/'logo.png';Image.new('RGBA',(100,50),'black').save(logo)
        manifest={'revision':variants.DUAL_REVISION,'design':variants.DUAL_DESIGN,'layouts':[variants.DESIGN,variants.SURROUND],'job':'bag-job','variants':[]}
        for role,(master,binding,contract,box,source_id) in sources.items():
            vname={'hero':'context','studio':'studio','extra':'extra','studio_alt':'studio-alt'}[role]
            shared={'job':'bag-job','variant':vname,'source_asset_id':source_id,'source_role':role,'source':{'path':str(master),'sha256':fx.sha(master),'subject_box':box,'protected_box':box},'original_binding':{'path':str(binding),'sha256':fx.sha(binding)}}
            sr=surround.prepare_source(shared,self.root/('surround-'+role))
            ext=copy.deepcopy(shared);ext['source']['crop']=[500,0,1448,1086];ext['output_dir']=str(self.root/('extension-'+role));ext['feedback_revision']='isolated-fixture'
            req=extension._prepare(fx.write_json(self.root/('extension-'+role+'.json'),ext));raw=self.root/('raw-'+role+'.png');Image.new('RGB',(1086,1086),(225,220,210)).save(raw)
            er=extension.bind(req,raw,'synthetic-fixture','Synthetic background fixture; no model called and no production visual approval.')
            for design,receipt,key in [(variants.DESIGN,er,'extension_receipt'),(variants.SURROUND,sr,'source_receipt')]:
                manifest['variants'].append({**meta,'variant':vname,'asset_id':role+'-'+design,'format_family':role+'-'+design,'source_asset_id':source_id,'source_photo_role':role,'source_path':master.name,'master_sha256':fx.sha(master),'layout_design':design,'notes_spec':str(notes.relative_to(self.root)),'notes_spec_sha256':fx.sha(notes),key:str(receipt.relative_to(self.root)),key+'_sha256':fx.sha(receipt),'notes_generation_binding':str(binding.relative_to(self.root)),'notes_scene_contract':str(contract.relative_to(self.root))})
        manifest_path=fx.write_json(self.root/'variants.json',manifest);base=fx.write_json(self.root/'base.json',{'logo':'logo.png','edge_padding_ratio':.065,'subtitle':'Synthetic fixture handbag','context':{'revision':'synthetic-test'}})
        with self.assertRaisesRegex(ValueError,'perfume-only'):
            variants.compose_dual_variants(manifest_path,base,self.root/'outputs/cards')
        self.assertFalse((self.root/'outputs/cards').exists())
        self.run_store(assets,product,spec_path,master_hashes,sources)
        # A separately valid fact sheet for another bag cannot reuse these photographs.
        changed_product=copy.deepcopy(product);changed_product['identity']['variant']['value']='Another authenticated fixture variant'
        other_product=fx.write_json(self.root/'other-product.json',changed_product)
        other_spec=copy.deepcopy(spec);other_spec['product']={'path':other_product.name,'sha256':fx.sha(other_product)}
        other_spec_path=fx.write_json(self.root/'other-details.json',other_spec)
        other_meta=product_details.metadata(other_spec_path,other_spec,self.root)
        master,binding,_,_,_=sources['hero']
        with self.assertRaisesRegex(ValueError,'identity differs'):
            product_details.validate_source_identity(other_meta,{'original_binding':{'path':str(binding),'sha256':fx.sha(binding)}},master,self.root)


    def run_store(self,assets,product,spec_path,masters,sources):
        hero=next(a for a in assets if a['role']=='hero' and a['export_profile']=='story')
        master,binding,contract,box,_=sources['hero']
        story={**hero,'id':'story','role':'story','stage':'final','alias_of':hero['id']};assets.append(story)
        assets.append({'id':'historical-list-card','role':'notes','product_type':'handbag','stage':'final','path':'outputs/discarded-historical-card.png','card_kind':'product_details'})
        cfg=json.loads((self.root/'config/workflow.json').read_text());cfg.update(celebrity_policy={'usage_evidence_gate':'advisory'},image_qa_policy=self.policy,bottle_scale_policy=self.scale_policy,desktop_delivery={'advisory_visual_qa':{'enabled':True,'authorization_basis':'Isolated test fixture authorization, never production permission.'}},scent_card_policy={'standalone_photo_exports':True},automation_policy={'mode':'auto_accept_after_qa','workflow_approved':True})
        fx.write_json(self.root/'config/workflow.json',cfg)
        job={'id':'bag-job','date':'2026-10-07','slot':'morning','product_type':'handbag','product':'Synthetic fixture bag','brief_revision':'isolated-source','source':{}}
        fx.write_json(self.root/'data/queue.json',{'jobs':[job]});fx.write_json(self.root/'data/state/folder-routes.json',{'routes':{'bag-job':{'level':'product','product_type':'handbag','id':'fixture-destination','product_name':'Synthetic fixture bag'}}})
        ev={'product_type':'handbag','handbag_identity':product,'product_name':'Synthetic fixture bag','product_details_assessment':{'path':str(spec_path.relative_to(self.root)),'sha256':fx.sha(spec_path)},'story_plan':{'format':'still'},'assets':assets}
        review=self.root/'data/state/reviews/bag-job.json';fx.write_json(review,ev);store=Store(self.root);context=store.draft_context(job,ev)
        for a in assets:
            if a['role']=='notes':continue
            chain=image_request.verify_chain(self.root/a['generation_binding'],root=self.root);observation='Synthetic fixture observation only: validates schema and exact provenance, not real handbag visual quality.'
            obs={k:{'observation':observation,'outcome':'pass'} for k in __import__('image_qa').OBSERVED_SECTIONS}
            obs.update(master_sha256=a['master_sha256'],request_id=chain['request_id'],scene_contract_sha256=chain['contract_sha256'],outcome='pass',diagnosis=observation)
            obs['lighting']['intended']=chain['contract']['lighting']['dominant_effect'];obs['scene_transmission']['opaque_confirmed']=True;obs['crop_context']['profiles_inspected']=[a['export_profile']];obs['set_comparison']['masters']=masters;obs['week_comparison']['compared']=[]
            obs['handbag_identity']={k:{'observation':observation,'outcome':'pass'} for k in product['identity']};obs['handbag_identity']['views']={'observed_views':['front'],'observation':observation,'outcome':'pass'}
            if a['role']!='notes':
                obs['bottle_scale']={'master_sha256':a['master_sha256'],'source_size':[1448,1086],'source_box_pixels':[610,205,838,850],'body_box_pixels':[610,350,838,850],'component_boxes_pixels':{'body':[610,350,838,850],'handles':[650,205,800,350],'straps':None},'not_visible':{'straps':'No strap in the synthetic supported front pose.'},'visibility_evidence':{'straps':{'basis':'not_visible_in_reviewed_pose','reference_ids':['front']}},'product_type':'handbag','includes_visible_handles_and_straps':True,'export_manifest_sha256':a['export_manifest_sha256'],'reviewer':'independent-test-fixture','independent_review':True,'checked_at':'2026-10-03T12:00:00Z'}
            a['qa']={'status':'failed','sha256':fx.sha(self.root/a['path']),'context':context,'image_qa_revision':self.policy['revision'],'checked_at':'2026-10-03T12:00:00Z','observed':obs,'known_defects':['Synthetic test shapes are not production photography.'],'notes':observation}
        fx.write_json(review,ev);decorated=store.state()['jobs'][0]
        self.assertTrue(decorated['delivery_ready'],(decorated['delivery_blockers'],decorated['delivery_holds']))
        self.assertTrue(drive_delivery.qa_ready(decorated),[(a['id'],(a.get('image_provenance_gate') or {}).get('issues'),(a.get('bottle_scale_qa_gate') or {}).get('issues')) for a in decorated['delivery_files'] if not a.get('release_qa_ok')])
        self.assertEqual(len(decorated['delivery_files']),28)
        self.assertNotIn('notes',decorated['required_roles'])
        self.assertFalse(decorated['missing_scent_card_variants'])
        self.assertTrue(any(a['id']=='historical-list-card' for a in decorated['assets']))
        self.assertTrue(all(a['role']!='notes' for a in drive_delivery.delivery_files(decorated)))
        self.assertTrue(all(a['qa']['status']=='failed' for a in decorated['delivery_files']))
        with store.connect() as c:
            c.execute('INSERT OR REPLACE INTO automation_settings VALUES(1,1,1)')
            result=automation_policy.evaluate(c,cfg,decorated)
            self.assertEqual(result['status'],'policy_accepted_advisory_visual_qa')
        # Real desktop planner, isolated filesystem folder IDs; no write or sync call.
        import folder_names
        from datetime import date
        account=self.root/'GoogleDrive-quentin.lechasles@gmail.com';delivery_root=account/'Graphic Designs';delivery_root.mkdir(parents=True)
        names=folder_names.folder_names(date.fromisoformat(job['date']))+[folder_names.product_folder_name(job,'Synthetic fixture bag')]
        here=delivery_root;ids={here:drive_delivery.ROOT_ID};chain=[]
        for index,name in enumerate(names):
            here=here/name;here.mkdir();ids[here]='fixture-'+str(index);chain.append({'name':name,'id':ids[here]})
        decorated['route'].update(id=ids[here],parent_id=ids[here.parent])
        cfg['desktop_delivery'].update(delivery_root=str(delivery_root),account_root=str(account),verified_chains={'bag-job':chain},readable_filenames=True)
        fx.write_json(self.root/'config/workflow.json',cfg)
        destination=desktop_delivery.destination(decorated,cfg,id_reader=lambda p:ids[Path(p)])
        with store.connect() as connection:desktop_delivery.init(connection)
        plans=[desktop_delivery.plan_file(store,decorated,a,destination) for a in decorated['delivery_files']]
        self.assertEqual(len(plans),28);self.assertEqual(len({p['destination'] for p in plans}),28)
        self.assertTrue(all(p['visual_qa_advisory']['qa_status']=='failed' for p in plans))
        self.assertEqual(list(destination.iterdir()),[])
        # Negative: ordinary delivery still rejects authenticated source tampering.
        original=master.read_bytes();master.write_bytes(original+b'changed')
        changed=store.state()['jobs'][0];self.assertFalse(drive_delivery.qa_ready(changed));master.write_bytes(original)

    def test_legacy_perfume_request_golden_bytes(self):
        from tests.test_four_photo_sets import VARIETY
        golden={
            'scene-contract-r3':('366e5b0b5497c0a65184cfd5f51b9bd0fca7fc4cb752d707e5c50c5ee569aae9','dd582719b8df4cbc491e704f621a56814792f77a1247a66a1a8c4100bd3b0a24'),
            'scene-contract-r4':('dca7e72640a8599396cf7fc2b9bbe8045a7ee00b79a84c7b79733cce92ea9b4f','0c8a4ac58598c35d2e306407b00a42778cd065a3b579e7cc03002006351cbd54')}
        for revision,(prompt_sha,body_sha) in golden.items():
            path=fx.r3_contract(self.root,'legacy-job','hero',revision=revision,**({'variety':VARIETY} if revision.endswith('r4') else {}))
            body,prompt,request_id,_=image_request.build_request(path,root=self.root)
            self.assertEqual(hashlib.sha256(prompt.encode()).hexdigest(),prompt_sha)
            self.assertEqual(hashlib.sha256(image_request.canonical(body)).hexdigest(),body_sha)
            self.assertEqual(request_id,'img-legacy-job-hero-'+body_sha[:12])
            self.assertNotIn('product_type',body)

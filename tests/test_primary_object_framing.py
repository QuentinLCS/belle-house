import copy,json,hashlib,sys,tempfile,unittest,os
from unittest.mock import patch
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
import primary_object_framing as p
from export_media import geometry,require_full_frame

class PrimaryFraming(unittest.TestCase):
    def fixture(self,kind='perfume'):
        q={'framing_revision':p.REVISION,'independent_review':True,'reviewer':'independent qa','checked_at':'2026-10-09T15:00:00+00:00','primary_identity_intact':True,'all_attached_parts_accounted_for':True,'job':'job','role':'studio_alt','native_size':[1448,1086],'primary_box':[120,250,400,850],'primary_contact_box':[116,246,404,862],'complete_group_box':[120,200,1300,900],'complete_group_contact_box':[116,196,1304,912],'primary_definition':'Whole authentic bottle with attached cap, label, body and base.','secondary_objects':[]}
        c={'job':'job','role':'studio_alt','contract':{'product_type':kind,'packaging_visible':False}}
        for k in ('master_sha256','request_sha256','contract_sha256','binding_sha256','request_id'):q[k]=c[k]=k+'-pin'
        return q,c
    def test_group_focal_avoids_false_near_edge_scale_failure(self):
        q,c=self.fixture();q=p.validate_report(q,c,q['native_size'])
        with self.assertRaises(ValueError):geometry(q['native_size'],[2880,1440],p.normalized(q['primary_contact_box'],q['native_size']),subject_box=p.normalized(q['primary_box'],q['native_size']),mode='crop')
        g=p.ordinary_crop(q['native_size'],[2880,1440],q,profile='collage-wide');require_full_frame(g,q['native_size'],'image')
        self.assertTrue(p.contains(g['crop_box_pixels'],q['primary_contact_box']))
        self.assertEqual(g['primary_object_framing']['complete_group_box_pixels'],q['complete_group_box'])
    def test_minimum_real_crop_shift_preserves_asymmetric_primary(self):
        q,c=self.fixture();q.update(primary_box=[795,356,1065,842],primary_contact_box=[791,352,1069,854],complete_group_box=[273,283,1065,842],complete_group_contact_box=[269,279,1069,854])
        g=p.ordinary_crop(q['native_size'],[1440,2560],q,profile='story');require_full_frame(g,q['native_size'],'image')
        self.assertTrue(p.contains(g['crop_box_pixels'],q['primary_contact_box']))
        self.assertNotEqual(g['primary_object_framing']['group_focal_shift_pixels'][0],0)
    def test_secondary_box_crop_has_no_visibility_gate(self):
        q,c=self.fixture();q.update(primary_box=[600,400,800,750],primary_contact_box=[596,396,804,762]);q['secondary_objects']=[{'kind':'required_closed_box','box':[120,200,300,500],'identity_verdict':'pass'}];c['contract']['packaging_visible']=True
        q=p.validate_report(q,c,q['native_size']);g=p.ordinary_crop(q['native_size'],[1440,2560],q,profile='story');require_full_frame(g,q['native_size'],'image')
        self.assertTrue(any(g['primary_object_framing']['secondary_observations'][0]['clipped_edges_pixels'].values()))
    def test_tampered_crop_cannot_clip_primary_or_contact(self):
        q,c=self.fixture();g=p.ordinary_crop(q['native_size'],[2880,1440],q)
        g['primary_object_framing']['primary_box_pixels']=[0,0,1448,1086]
        with self.assertRaises(ValueError):require_full_frame(g,q['native_size'],'image')
    def test_named_tail_needs_exact_profile_crop_and_loss(self):
        q,c=self.fixture('handbag');q.update(primary_box=[514,337,909,735],primary_contact_box=[510,333,913,747],complete_group_box=[380,337,1005,735],complete_group_contact_box=[376,333,1009,747]);tail={'name':'loose-chain-tail','kind':'chain_tail','box':[380,337,1005,735],'may_clip':True,'reason':'Only peripheral chain loop is secondary; body and hardware remain whole.'};q['secondary_objects']=[tail]
        with self.assertRaises(ValueError):p.ordinary_crop(q['native_size'],[1440,2560],q,profile='story')
        base=copy.deepcopy(q);base['secondary_objects']=[];crop=p.ordinary_crop(q['native_size'],[1440,2560],base,profile='story')['crop_box_pixels']
        q['secondary_edge_crop_reviews']=[{'profile':'story','crop_box_pixels':crop,'name':tail['name'],'clipped_edges_pixels':p.edge_loss(crop,tail['box']),'verdict':'minor_coherent','basis':'Independent actual crop retains bag, hardware and coherent chain contact.'}]
        q=p.validate_report(q,c,q['native_size']);g=p.ordinary_crop(q['native_size'],[1440,2560],q,profile='story');require_full_frame(g,q['native_size'],'image')
        q['secondary_edge_crop_reviews'][0]['profile']='feed'
        with self.assertRaises(ValueError):p.ordinary_crop(q['native_size'],[1440,2560],q,profile='story')
    def test_bracelet_chain_is_not_secondary_tail(self):
        q,c=self.fixture('jewelry');c['contract']['jewelry_identity']={'jewelry_configuration':{'kind':'bracelet'}};q['secondary_objects']=[{'kind':'chain_tail','box':[120,250,400,850],'may_clip':True,'reason':'Attempt to misclassify bracelet chain as a minor secondary tail.'}]
        with self.assertRaises(ValueError):p.validate_report(q,c,q['native_size'])
    def test_decor_outside_authentic_group_is_valid(self):
        q,c=self.fixture();q['secondary_objects']=[{'kind':'decoration','box':[10,10,100,100]}];p.validate_report(q,c,q['native_size'])
    def test_report_pin_and_chain_tamper_fail(self):
        q,c=self.fixture()
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);file=root/'report.json';file.write_text(json.dumps(q));desc={'path':'report.json','sha256':hashlib.sha256(file.read_bytes()).hexdigest()};p.load(desc,c,q['native_size'],root)
            c['master_sha256']='changed'
            with self.assertRaises(ValueError):p.load(desc,c,q['native_size'],root)
            file.write_text(file.read_text()+' ')
            with self.assertRaises(ValueError):p.load(desc,c,q['native_size'],root)
    def test_card_primary_contact_strict_secondary_box_unprotected(self):
        q,c=self.fixture();q.update(primary_box=[462,345,679,756],primary_contact_box=[459,342,682,768]);crop=[362,0,1448,1086]
        p.validate_card_crop(q['native_size'],q,crop,'square-blur-r1')
        q['primary_contact_box']=[459,342,1019,780]
        with self.assertRaises(ValueError):p.validate_card_crop(q['native_size'],q,crop,'square-blur-r1')
    def test_export_replay_survives_other_cwd_and_json_roundtrip(self):
        from PIL import Image
        import export_media as em,image_request
        q,c=self.fixture();q['secondary_objects']=[]
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);source=root/'master.png';Image.new('RGB',(1448,1086),'white').save(source)
            c['master_sha256']=q['master_sha256']=hashlib.sha256(source.read_bytes()).hexdigest()
            binding=root/'binding.json';binding.write_text('{}');c['binding_path']='binding.json';c['binding_sha256']=q['binding_sha256']=hashlib.sha256(binding.read_bytes()).hexdigest()
            report=root/'report.json';report.write_text(json.dumps(q));desc={'path':'report.json','sha256':hashlib.sha256(report.read_bytes()).hexdigest()}
            profiles=root/'profiles.json';profiles.write_text(json.dumps({'profiles':{'story':{'size':[144,256]}}}))
            spec=root/'spec.json';spec.write_text(json.dumps({'output_dir':'out','assets':[{'id':'primary','source':'master.png','product_type':'perfume','generation_binding':'binding.json','primary_object_framing':desc,'subject_box':p.normalized(q['complete_group_box'],q['native_size']),'protected_box':p.normalized(q['complete_group_contact_box'],q['native_size']),'profiles':['story'],'fit':'crop'}]}))
            with patch.object(em,'ROOT',root),patch.object(em,'PROFILES',profiles),patch.object(image_request,'verify_chain',return_value=c):
                plan=em.build_plan(spec);entry=json.loads(json.dumps(plan['exports'][0]));old=Path.cwd()
                try:
                    os.chdir(tempfile.gettempdir());em.render(entry,root/'render.png')
                finally:os.chdir(old)
                self.assertTrue((root/'render.png').is_file())
                entry['geometry']['primary_object_framing']['primary_box_pixels']=[0,0,1448,1086]
                with self.assertRaises(ValueError):em.render(entry,root/'bad.png')
    def test_typed_source_only_spec_relative_evidence_and_loss_receipt(self):
        from PIL import Image
        import compose_image_set as compose,image_request,scent_card_extension as ext
        q,c=self.fixture();q['primary_box']=[462,345,679,756];q['primary_contact_box']=[459,342,682,768]
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);base=root/'nested'/'specdir';base.mkdir(parents=True)
            source=root/'master.png';Image.new('RGB',(1448,1086),'white').save(source)
            c['master_sha256']=q['master_sha256']=hashlib.sha256(source.read_bytes()).hexdigest()
            binding=root/'binding.json';binding.write_text('{}');c['binding_path']=str(binding);c['binding_sha256']=q['binding_sha256']=hashlib.sha256(binding.read_bytes()).hexdigest()
            report=root/'report.json';report.write_text(json.dumps(q))
            s={'job':'job','variant':'photo','source_asset_id':'source','source_role':'studio_alt','source':{'path':str(source),'sha256':q['master_sha256'],'subject_box':q['primary_box'],'protected_box':q['primary_contact_box'],'complete_group_box':q['complete_group_box'],'complete_group_contact_box':q['complete_group_contact_box'],'crop':[362,0,1448,1086]},'original_binding':{'path':'../../binding.json','sha256':c['binding_sha256']},'primary_object_framing':{'path':'../../report.json','sha256':hashlib.sha256(report.read_bytes()).hexdigest()},'allow_advisory_card_geometry':False,'source_crop_revision':'contained-square-r1','output_dir':str(root/'card')}
            spec=base/'spec.json';spec.write_text(json.dumps(s))
            with patch.object(compose,'ROOT',root),patch.object(image_request,'verify_chain',return_value=c):
                receipt=ext.source_only(spec);data=json.loads(receipt.read_text());self.assertIn('secondary_crop_observations',data)
                ext.load_extension(receipt,source)
    def test_legacy_geometry_stays_strict(self):
        g=geometry([1448,1086],[1440,1440],subject_box=[.4,.3,.6,.7],protected=[.4,.3,.6,.7],mode='crop');require_full_frame(g,[1448,1086],'image');self.assertNotIn('primary_object_framing',g)
        with self.assertRaises(ValueError):geometry([1448,1086],[1440,2560],protected=[380/1448,337/1086,1005/1448,735/1086],subject_box=[380/1448,337/1086,1005/1448,735/1086],mode='crop')

if __name__=='__main__':unittest.main()

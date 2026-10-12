import hashlib,json,sys
from pathlib import Path
import unittest
import tempfile
from contextlib import contextmanager

class Raises:
    @staticmethod
    @contextmanager
    def raises(exc,match):
        try:yield
        except exc as error:
            assert match in str(error),str(error)
        else:raise AssertionError("Expected error")
pytest=Raises()
from PIL import Image
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
import generation_framing as framing
import image_crop_guide as guide

def setup(tmp_path,kind='perfume'):
    p=tmp_path/'guide.png';guide.render(p,product_type=kind)
    d={'product_type':kind,'framing_guidance':{'revision':guide.required_revision(kind),'master_size':[1536,1152],'product_type':kind},'crop_guide':[{'path':'guide.png','sha256':guide.sha(p),'metadata':{'path':'guide.json','sha256':guide.sha(p.with_suffix('.json'))}}]}
    return d,p

def test_historical_contract_does_not_change():
    assert framing.validate({},'contract.json','.') is None
    with pytest.raises(ValueError,match='requires framing_guidance'):framing.validate({},'contract.json','.',require=True)

def test_authoritative_full_item_guide(tmp_path,kind):
    d,p=setup(tmp_path,kind);desc,prompt,meta=framing.validate(d,tmp_path/'contract.json',tmp_path,True)
    assert desc['use']=='composition_guide_only' and desc['identity_authority'] is False
    assert len(meta['crop_boxes'])==7 and meta['master_size']==[1536,1152]
    safe=meta['full_item_safe_box']
    for crop in meta['crop_boxes'].values():assert crop[0]<safe[0]<safe[2]<crop[2] and crop[1]<safe[1]<safe[3]<crop[3]
    if kind=='perfume':assert meta['card_item_safe_box'][2]-meta['card_item_safe_box'][0]<safe[2]-safe[0]
    else:
        assert 'card_item_safe_box' not in meta
        assert 'card_item_safe_box' not in meta
    region=meta['protected_region']
    assert meta['revision']==guide.PRIMARY_REVISION
    assert all(crop[0]<region[0]<region[2]<crop[2] and crop[1]<region[1]<region[3]<crop[3] for crop in meta['crop_boxes'].values())
    assert 'Maximum complete-group width' in prompt and 'TOTAL image' in prompt
    assert 'never product identity' in prompt

def test_substituted_png_rejected_even_with_updated_hashes(tmp_path):
    d,p=setup(tmp_path);Image.new('RGB',(1536,1152)).save(p);d['crop_guide'][0]['sha256']=guide.sha(p)
    m=p.with_suffix('.json');data=json.loads(m.read_text());data['sha256']=guide.sha(p);m.write_text(json.dumps(data));d['crop_guide'][0]['metadata']['sha256']=guide.sha(m)
    with pytest.raises(ValueError,match='pixels differ'):framing.validate(d,tmp_path/'contract.json',tmp_path)

def test_stale_profiles_and_aspect_rejected(tmp_path):
    d,p=setup(tmp_path);m=p.with_suffix('.json');data=json.loads(m.read_text());data['export_profiles_sha256']='0'*64;m.write_text(json.dumps(data));d['crop_guide'][0]['metadata']['sha256']=guide.sha(m)
    with pytest.raises(ValueError,match='metadata differs'):framing.validate(d,tmp_path/'contract.json',tmp_path)
    d['framing_guidance']['master_size']=[1536,1024]
    with pytest.raises(ValueError,match='exact 4:3'):framing.validate(d,tmp_path/'contract.json',tmp_path)

def test_stale_descriptor_and_multiple_guides_rejected(tmp_path):
    d,p=setup(tmp_path);d['crop_guide'][0]['sha256']='0'*64
    with pytest.raises(ValueError,match='Stale'):framing.validate(d,tmp_path/'contract.json',tmp_path)
    d['crop_guide']*=2
    with pytest.raises(ValueError,match='Exactly one'):framing.validate(d,tmp_path/'contract.json',tmp_path)

class FramingTests(unittest.TestCase):
    def test_card_reserve_clears_both_actual_templates_with_measurement_margin(self):
        from complete_card_family import choose_crop
        from scent_card_geometry import side_geometry, surround_zones
        for width,height in [(344,258),(1448,1086),(1536,1152),(2048,1536)]:
            for kind in ['perfume']:
                box=guide.metadata(width,height,kind)['card_item_safe_box']
                expanded=[box[0]-5,box[1]-5,box[2]+5,box[3]+5]
                for design,check in [('square-blur-r1',side_geometry),('square-surround-r1',surround_zones)]:
                    crop=choose_crop((width,height),expanded,expanded,design)
                    local=[v-crop[i%2] for i,v in enumerate(expanded)]
                    check(height,local)
    def test_legacy_guide_stays_verifiable_but_cannot_prepare_again(self):
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory);p=root/'guide.png'
            meta=guide.metadata(revision=guide.LEGACY_REVISION)
            guide.planning_image(meta).save(p);meta['sha256']=guide.sha(p)
            p.with_suffix('.json').write_text(json.dumps(meta))
            d={'product_type':'perfume','framing_guidance':{'revision':guide.LEGACY_REVISION,'master_size':[1536,1152],'product_type':'perfume'},'crop_guide':[{'path':'guide.png','sha256':guide.sha(p),'metadata':{'path':'guide.json','sha256':guide.sha(p.with_suffix('.json'))}}]}
            framing.validate(d,root/'contract.json',root)
            with self.assertRaisesRegex(ValueError,'requires corrected framing guide'):
                framing.validate(d,root/'contract.json',root,require=True)
    def test_existing_nonperfume_card_guides_remain_historical_only(self):
        for kind in ('handbag','jewelry'):
            with tempfile.TemporaryDirectory() as directory:
                root=Path(directory);p=root/'guide.png'
                meta=guide.metadata(product_type=kind,revision=guide.REVISION)
                guide.planning_image(meta).save(p);meta['sha256']=guide.sha(p)
                p.with_suffix('.json').write_text(json.dumps(meta))
                d={'product_type':kind,'framing_guidance':{'revision':guide.REVISION,'master_size':[1536,1152],'product_type':kind},'crop_guide':[{'path':'guide.png','sha256':guide.sha(p),'metadata':{'path':'guide.json','sha256':guide.sha(p.with_suffix('.json'))}}]}
                framing.validate(d,root/'contract.json',root)
                with self.assertRaisesRegex(ValueError,'requires corrected framing guide'):
                    framing.validate(d,root/'contract.json',root,require=True)
    def test_historical(self):test_historical_contract_does_not_change()
    def test_products(self):
        for kind in ['perfume','handbag','jewelry']:
            with tempfile.TemporaryDirectory() as directory:test_authoritative_full_item_guide(Path(directory),kind)
    def test_failures(self):
        for test in [test_substituted_png_rejected_even_with_updated_hashes,test_stale_profiles_and_aspect_rejected,test_stale_descriptor_and_multiple_guides_rejected]:
            with tempfile.TemporaryDirectory() as directory:test(Path(directory))

if __name__=='__main__':unittest.main()

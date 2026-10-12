import copy
import hashlib
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from PIL import Image
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
import export_media
import ordinary_photo_missing
from dashboard import Store

class PartialPrimaryFormat(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup);self.root=Path(self.tmp.name)
        self.store=Store.__new__(Store);self.store.root=self.root
        (self.root/'config').mkdir();self.write('config/workflow.json',{'desktop_delivery':{'advisory_visual_qa':{'enabled':True,'authorization_basis':'fixture'}}})
        Image.new('RGB',(1448,1086)).save(self.root/'source.png');self.write('binding.json',{})
        self.chain=patch('image_request.verify_chain',return_value={'job':'job','role':'studio_alt'});self.chain.start();self.addCleanup(self.chain.stop)
    def write(self,p,d):(self.root/p).write_text(json.dumps(d))
    def pin(self,p):return {'path':p,'sha256':hashlib.sha256((self.root/p).read_bytes()).hexdigest()}
    def family(self,box):
        source=self.pin('source.png');normalized=[v/[1448,1086][i%2] for i,v in enumerate(box)]
        item={'profiles':sorted(ordinary_photo_missing.PROFILES),'source':'source.png','expected_sha256':source['sha256'],'generation_binding':'binding.json','campaign_image_role':'studio_alt','fit':'crop','subject_box':normalized,'protected_box':normalized}
        spec={'assets':[item],'output_dir':'photos'};self.write('spec.json',spec)
        measured={'source_sha256':source['sha256'],'size':[1448,1086],'subject_box_native':box,'protected_box_native':box,'reviewer':'independent fixture','checked_at':'2026-10-04T00:00:00Z','independent_review':True}
        report={**measured,'job':'job','role':'studio_alt','master':'source.png','master_sha256':source['sha256'],'source_size':[1448,1086]};self.write('measurement.json',report)
        attempts=[];entries=[];profiles=json.loads(export_media.PROFILES.read_text())['profiles']
        for name in sorted(ordinary_photo_missing.PROFILES):
            one=copy.deepcopy(spec);one['assets'][0]['profiles']=[name];self.write(name+'.json',one);attempt={'profile':name,'spec':self.pin(name+'.json')}
            try:g=export_media.geometry([1448,1086],profiles[name]['size'],normalized,[.5,.5],'crop',subject_box=normalized)
            except ValueError as e:attempt.update(status='blocked',error={'type':'ValueError','message':str(e)})
            else:
                p=name+'.png';Image.new('RGB',tuple(g['output_size']),'#123456').save(self.root/p)
                entries.append({'profile':name,'geometry':g,'source_sha256':source['sha256'],'filename':p,'output_sha256':self.pin(p)['sha256']});attempt['status']='rendered'
            attempts.append(attempt)
        rendered={e['profile'] for e in entries};manifest={'output_dir':str(self.root),'partial_export':True,'missing_profiles':sorted(ordinary_photo_missing.PROFILES-rendered),'spec_sha256':self.pin('spec.json')['sha256'],'exports':entries};self.write('manifest.json',manifest)
        receipt={'revision':'ordinary-photo-missing-r1','job':'job','role':'studio_alt','source':source,'generation_binding':self.pin('binding.json'),'full_export_spec':self.pin('spec.json'),'measurement_report':self.pin('measurement.json'),'measurement':measured,'required_profiles':sorted(ordinary_photo_missing.PROFILES),'rendered_profiles':sorted(rendered),'profile_attempts':attempts,'export_manifest':self.pin('manifest.json')};self.write('receipt.json',receipt)
        return [{'role':'studio_alt','format_family':'fixture','path':e['profile']+'.png','export_profile':e['profile'],'required_export_profiles':sorted(ordinary_photo_missing.PROFILES),'ordinary_photo_missing_receipt':'receipt.json','ordinary_photo_missing_receipt_sha256':self.pin('receipt.json')['sha256'],'generation_binding':'binding.json','export_manifest':'manifest.json','export_manifest_sha256':self.pin('manifest.json')['sha256'],'master_sha256':source['sha256'],'file':{'sha256':e['output_sha256'],'width':e['geometry']['output_size'][0],'height':e['geometry']['output_size'][1]}} for e in entries]
    def test_safe_landscape_primary_and_all_seven_retained(self):
        group=self.family([70,300,1380,850]);a=next(x for x in group if x['export_profile']=='landscape')
        self.assertFalse(self.store.valid_format('studio_alt',a['file']))
        self.assertTrue(self.store.valid_asset_format('studio_alt',a,group));self.assertEqual(len(a['required_export_profiles']),7)
        old=copy.deepcopy(a);old.update(stage='historical',export_profile='square',master_sha256='old')
        self.assertTrue(self.store.valid_asset_format('studio_alt',a,group+[old]))
    def test_safe_collage_left_primary(self):
        group=self.family([550,70,900,1010]);a=next(x for x in group if x['export_profile']=='collage-left');self.assertTrue(self.store.valid_asset_format('studio_alt',a,group))
    def test_wrong_ratio_profile_or_unproven_receipt_rejected(self):
        group=self.family([70,300,1380,850]);a=next(x for x in group if x['export_profile']=='landscape')
        for mutate in [lambda x:x['file'].update(height=999),lambda x:x.update(export_profile='square'),lambda x:x.update(ordinary_photo_missing_receipt_sha256='wrong'),lambda x:x.update(required_export_profiles=['landscape'])]:
            bad=copy.deepcopy(a);mutate(bad);gg=[bad if x is a else x for x in group];self.assertFalse(self.store.valid_asset_format('studio_alt',bad,gg))
        bad=copy.deepcopy(a);bad.pop('ordinary_photo_missing_receipt');self.assertFalse(self.store.valid_asset_format('studio_alt',bad,group))
    def test_changed_output_path_bytes_or_manifest_rejected(self):
        group=self.family([70,300,1380,850]);a=next(x for x in group if x['export_profile']=='landscape')
        bad=copy.deepcopy(a);bad['path']='source.png';self.assertFalse(self.store.valid_asset_format('studio_alt',bad,[bad if x is a else x for x in group]))
        (self.root/a['path']).write_bytes(b'changed');self.assertFalse(self.store.valid_asset_format('studio_alt',a,group))
    def test_card_and_unrelated_role_never_gain_partial_exception(self):
        group=self.family([70,300,1380,850]);a=next(x for x in group if x['export_profile']=='landscape')
        self.assertFalse(self.store.valid_asset_format('notes',a,group));self.assertFalse(self.store.valid_asset_format('celebrity',a,group))

if __name__=='__main__':unittest.main()

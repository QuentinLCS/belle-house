"""Synthetic celebrity fixtures; never production source approval."""
import json
from copy import deepcopy
from pathlib import Path
from datetime import datetime, timezone
from PIL import Image
import unittest
import test_historical_logo_corrections as ordinary
import desktop_delivery as desktop
import historical_logo_corrections as historical
import celebrity_logo_corrections as celebrity


class CelebrityLogoTests(unittest.TestCase):
    pin = ordinary.HistoricalLogoTests.pin
    write = ordinary.HistoricalLogoTests.write
    repin_policy = ordinary.HistoricalLogoTests.repin_policy
    # Reuse fixture construction without inheriting ordinary behavior tests.
    def setUp(self):
        ordinary.HistoricalLogoTests.setUp(self)
        parent = self.dest.parent; renamed = parent.with_name('Celebrities'); parent.rename(renamed)
        self.dest = renamed/self.dest.name
        self.ids = {str(renamed.parent): historical.dd.ROOT_ID, str(renamed): 'parent', str(self.dest): 'remote'}
        canonical = self.root/'assets/brand/belle-house-logo-black-transparent.png'
        Image.new('RGBA', (60, 25), (0, 0, 0, 255)).save(canonical)
        old_mark_path = self.out/'old-logo-only.png'; old_mark_path.write_bytes((self.out/'old-layer.png').read_bytes())
        clean = Image.new('RGBA', (400, 400)); clean.paste((255, 0, 0, 255), (350, 350, 390, 380))
        clean_path = self.out/'clean-overlay.png'; clean.save(clean_path)
        for layer_name, image_name in [('old-layer.png', 'old.png'), ('new-layer.png', 'new.png')]:
            layer = Image.alpha_composite(clean, Image.open(self.out/layer_name).convert('RGBA')); layer.save(self.out/layer_name)
            Image.alpha_composite(Image.open(self.e['source']['path']).convert('RGBA'), layer).convert('RGB').save(self.out/image_name)
        self.dest.write_bytes((self.out/'old.png').read_bytes())
        old = self.e['old']; old.update(slot='library:celebrity:square',sha256=desktop.sha(self.dest),destination=str(self.dest))
        self.e['output'] = self.pin(self.out/'new.png')
        for key, file, layer in [('old_manifest','old.png','old-layer.png'),('new_manifest','new.png','new-layer.png')]:
            p=Path(self.e[key]['path']);m=json.loads(p.read_text());x=m['exports'][0]
            x.update(asset_id='celebrity',filename=file,output_sha256=desktop.sha(self.out/file),overlay=self.pin(self.out/layer))
            p.write_text(json.dumps(m));self.e[key]=self.pin(p)
        before=json.loads(Path(self.e['old_manifest']['path']).read_text())['exports'][0]
        after=json.loads(Path(self.e['new_manifest']['path']).read_text())['exports'][0]
        old_bounds=[5,5,65,30];new_bounds=[314,26,374,51]
        before_layout={'profile':'square','bounds':{'logo':old_bounds,'person':[350,350,390,380]},'size':[400,400],
                      'overlay_sha256':before['overlay']['sha256'],'bottle_alignment':'old','shared_bottom_px':380,'approved_for_delivery':False}
        top={'bottle_sha256':'synthetic-bottle','logo_sha256':desktop.sha(canonical),'context':{}}
        old_layout=self.write('old-layout.json',{**top,'layouts':[before_layout]})
        quality=self.write('quality.json',{'status':'passed','source_sha256':self.e['source']['sha256'],'crops':{'square':before['geometry']}})
        fit=self.write('fit.json',{'status':'passed','source_sha256':self.e['source']['sha256']})
        replay=self.write('replay.json',{'source':str(self.out/'old.png'),'source_sha256':old['sha256'],
            'manifest':self.e['old_manifest']['path'],'manifest_sha256':self.e['old_manifest']['sha256'],
            'profile':'square','logo_bounds':old_bounds,'files':{'logo.png':self.pin(old_mark_path)}})
        relocation={'revision':celebrity.PROOF_KIND,'original_source':str(self.out/'old.png'),'original_source_sha256':old['sha256'],
                    'old_logo_bounds':old_bounds,'new_logo_bounds':new_bounds}
        for k,p in [('original_layout_receipt',old_layout),('source_replay_proof',replay),('portrait_quality_receipt',quality),('portrait_fit_receipt',fit)]:
            relocation[k]=str(p);relocation[k+'_sha256']=desktop.sha(p)
        after_layout=deepcopy(before_layout);after_layout.update(bounds={**before_layout['bounds'],'logo':new_bounds},
            overlay_sha256=after['overlay']['sha256'],bottle_alignment='original_bottle_frozen_logo_relocated',shared_bottom_px=None,
            original_bottle_alignment='old',original_shared_bottom_px=380,logo_relocation=relocation)
        new_layout=self.write('new-layout.json',{**top,'layouts':[after_layout]})
        proof={'old_layout':self.pin(old_layout),'new_layout':self.pin(new_layout),'original_replay_proof':self.pin(replay),
               'original_logo':self.pin(old_mark_path),'clean_overlay':self.pin(clean_path),
               'original_portrait_quality':self.pin(quality),'new_portrait_quality':self.pin(quality),
               'original_portrait_fit':self.pin(fit),'new_portrait_fit':self.pin(fit)}
        att=self.write('celebrity-attestation.json',{'revision':celebrity.ATTESTATION_REVISION,'independent':True,
            'reviewer':'synthetic fixture only','status':'passed','logo_only':True,'authentic_belle_house_mark':True,
            'source_based_logo_removal':True,'canonical_logo':self.pin(canonical),'old_sha256':old['sha256'],
            'old_overlay_sha256':before['overlay']['sha256'],
            **{k:proof[k] for k in ('original_logo','clean_overlay','original_replay_proof')}})
        proof['original_logo_attestation']=self.pin(att)
        export=self.write('export-proof.json',{'old_sha256':old['sha256'],'sha256':self.e['output']['sha256'],
            'portrait_source':self.e['source']['path'],'portrait_source_sha256':self.e['source']['sha256'],
            'geometry':before['geometry'],'export_manifest_sha256':self.e['new_manifest']['sha256'],
            'layout_receipt_sha256':proof['new_layout']['sha256'],'new_overlay_sha256':after['overlay']['sha256']})
        proof['export_proof']=self.pin(export)
        review=self.write('celebrity-review.json',{'scope':'logo_only','independent':True,'reviewer':'synthetic fixture only',
            'status':'passed','old_sha256':old['sha256'],'new_sha256':self.e['output']['sha256'],
            'source_sha256':self.e['source']['sha256'],'evidence':{'actual_export_proof':proof['export_proof']},
            'source_and_crop_unchanged':True,'outside_logo_pixels_unchanged':True,'authentic_logo_size_ink_preserved':True,
            'native_inspected':True,'mobile_inspected':True,'logo_clear_of_product':True,'logo_clear_space_passed':True,
            'new_manifest_sha256':self.e['new_manifest']['sha256'],'placement':{'visible_bounds':new_bounds},
            'mobile_width_px':360,'observation':'Synthetic native and 360px clear-space fixture, not real visual approval.',
            'whole_card_qa_passed':False,'delivery_approval':False,'checked_at':datetime.now(timezone.utc).isoformat()})
        archive=self.write('celebrity-archive.json',{'assets':[{'id':old['asset_id'],'role':'celebrity','export_profile':'square',
            'sha256':old['sha256'],'master_sha256':self.e['source']['sha256'],'path':str(self.out/'old.png'),
            'export_manifest':self.e['old_manifest']['path'],'celebrity_layout_receipt':str(old_layout),
            'portrait_quality_receipt':str(quality),'portrait_fit_receipt':str(fit)}]})
        self.e.update(proof_kind=celebrity.PROOF_KIND,celebrity_proof=proof,independent_review=self.pin(review),archive_review=self.pin(archive),
                      destination_chain=[{'name':'Celebrities','id':'parent'}])
        receipt={k:v for k,v in old.items() if k!='transfer_id'};receipt.update(context='historical-context',source=str(self.out/'old.png'))
        with self.store.connect() as c:
            c.execute('UPDATE desktop_transfers SET slot=?,sha256=?,body=? WHERE id="original"',(old['slot'],old['sha256'],json.dumps(receipt)))
            c.execute('UPDATE desktop_slots SET slot=?',(old['slot'],))
        self.repin_policy()

    def test_celebrity_exact_library_replay_and_replacement(self):
        self.assertEqual(historical.validate_pixels(self.store,self.e),Path(self.e['output']['path']).resolve())
        result=historical.run(self.store,self.cfg)
        self.assertEqual(result['entries'][0]['status'],'handed_to_drive',result)
        with self.store.connect() as c:
            body=json.loads(c.execute('SELECT body FROM desktop_transfers WHERE id=?',(result['entries'][0]['transfer_id'],)).fetchone()[0])
        self.assertIn('no current campaign or full visual QA acceptance',body['historical_logo_correction']['scope'])
        self.assertEqual(desktop.sha(self.dest),self.e['output']['sha256'])

    def test_celebrity_missing_attestation_and_wrong_kind_fail(self):
        self.e['celebrity_proof']['original_logo_attestation']['sha256']='0'*64
        with self.assertRaisesRegex(ValueError,'Pinned'):historical.validate_pixels(self.store,self.e)
        self.e['proof_kind']='unsupported';self.repin_policy()
        with self.assertRaisesRegex(ValueError,'proof kind'):historical.policy(self.store,self.cfg)

    def test_celebrity_nonlogo_art_and_source_mutation_fail(self):
        p=Path(self.e['new_manifest']['path']);m=json.loads(p.read_text());op=Path(m['exports'][0]['overlay']['path'])
        im=Image.open(op);im.putpixel((200,200),(255,0,255,255));im.save(op);m['exports'][0]['overlay']=self.pin(op)
        p.write_text(json.dumps(m));self.e['new_manifest']=self.pin(p)
        with self.assertRaisesRegex(ValueError,'full overlay replay'):historical.validate_pixels(self.store,self.e)
        m['exports'][0]['source_sha256']='0'*64;p.write_text(json.dumps(m));self.e['new_manifest']=self.pin(p)
        with self.assertRaisesRegex(ValueError,'portrait source'):historical.validate_pixels(self.store,self.e)

    def test_celebrity_frozen_quality_and_nonlogo_layout_fail(self):
        proof=self.e['celebrity_proof'];proof['new_portrait_fit']=self.pin(self.write('changed-fit.json',{'status':'passed'}))
        with self.assertRaisesRegex(ValueError,'portrait fit'):historical.validate_pixels(self.store,self.e)
        proof['new_portrait_fit']=proof['original_portrait_fit'];p=Path(proof['new_layout']['path']);j=json.loads(p.read_text())
        j['layouts'][0]['bounds']['person']=[0,0,1,1];p.write_text(json.dumps(j));proof['new_layout']=self.pin(p)
        with self.assertRaisesRegex(ValueError,'nonlogo layout'):historical.validate_pixels(self.store,self.e)

    def test_celebrity_changed_logo_size_rejected(self):
        proof=self.e['celebrity_proof'];p=Path(proof['new_layout']['path']);j=json.loads(p.read_text());j['layouts'][0]['logo_relocation']['new_logo_bounds'][2]+=1
        p.write_text(json.dumps(j));proof['new_layout']=self.pin(p)
        with self.assertRaisesRegex(ValueError,'logo dimensions'):historical.validate_pixels(self.store,self.e)

    def test_celebrity_wrong_library_parent_and_stale_qa_rejected(self):
        self.e['destination_chain'][0]['name']='Historical'
        with self.assertRaisesRegex(ValueError,'flat library'):historical.validate_target(self.store,self.cfg,self.e)
        self.e['destination_chain'][0]['name']='Celebrities';p=Path(self.e['independent_review']['path']);r=json.loads(p.read_text());r['new_sha256']='0'*64
        p.write_text(json.dumps(r));self.e['independent_review']=self.pin(p)
        with self.assertRaisesRegex(ValueError,'logo-only QA'):historical.validate_pixels(self.store,self.e)

    def test_celebrity_requires_actual_mobile_clear_space_and_exact_qa_binding(self):
        p = Path(self.e['independent_review']['path'])
        original = json.loads(p.read_text())
        for key, value in [('mobile_inspected', False), ('logo_clear_space_passed', False),
                           ('new_manifest_sha256', '0'*64),
                           ('placement', {'visible_bounds': [0, 0, 60, 25]})]:
            with self.subTest(key=key):
                p.write_text(json.dumps({**original, key: value}))
                self.e['independent_review'] = self.pin(p)
                with self.assertRaisesRegex(ValueError, 'logo-only QA'):
                    historical.validate_pixels(self.store, self.e)

import sys
from pathlib import Path
import unittest
import tempfile
import json
from unittest.mock import patch
sys.path.insert(0, str(Path(__file__).resolve().parents[1]/'scripts'))
from complete_card_family import choose_crop, complete, pin, family_revision, card_identity, select_primary, fresh_variant_identity


class CropTests(unittest.TestCase):
    def test_blur_preserves_support_when_possible_and_moves_product_left(self):
        self.assertEqual(choose_crop((1448,1086),[479,230,987,815],[463,230,1002,839],'square-blur-r1'),[362,0,1448,1086])

    def test_surround_uses_bottle_center_and_entire_source_height(self):
        self.assertEqual(choose_crop((1448,1086),[479,230,987,815],[463,230,1002,839],'square-surround-r1'),[190,0,1276,1086])

    def test_impossible_support_retains_real_bottle_and_crop(self):
        self.assertEqual(choose_crop((1448,1086),[442,193,981,795],[0,193,1448,1056],'square-blur-r1'),[362,0,1448,1086])

    def test_outside_measured_bounds_rejected(self):
        with self.assertRaises(ValueError):
            choose_crop((1448,1086),[442,193,1500,795],[0,193,1448,1056],'square-blur-r1')

    def test_four_photo_revision_is_inferred_only_from_actual_four_sources(self):
        manifest={'variants':[{'source_photo_role':r} for r in ('hero','studio','extra','studio_alt')]}
        self.assertEqual(family_revision(manifest),'four-photos-r1')
        self.assertNotIn('photo_set_revision',manifest)
        manifest['variants'].pop()
        self.assertEqual(family_revision(manifest),'three-photos-legacy-r1')
        manifest['variants'].pop()
        with self.assertRaisesRegex(ValueError,'all actual source roles'):
            family_revision(manifest)

    def test_five_photo_revision_cannot_claim_a_missing_fifth_source(self):
        manifest={'photo_set_revision':'five-photos-r1','variants':[{'source_photo_role':r} for r in ('hero','studio','extra','studio_alt')]}
        with self.assertRaisesRegex(ValueError,'differs from actual'):
            family_revision(manifest)
        manifest['missing_variants']=[{'source_photo_role':'studio_fifth'}]
        self.assertEqual(family_revision(manifest),'five-photos-r1')

    def test_current_four_and_five_source_hashes_are_required(self):
        from scent_card_variants import selected_photo_coverage
        for extra in ([],['studio_fifth']):
            selected=[{'role':r,'master_sha256':r+'-current'} for r in ['hero','detail','extra','studio_alt']+extra]
            variants=[{'scent_key':'exact-product','source_photo_role':'studio' if a['role']=='detail' else a['role'],
                'master_sha256':a['master_sha256'],'layout_design':design} for a in selected for design in ('square-blur-r1','square-surround-r1')]
            manifest={'revision':'scent-card-variants-r2','variants':variants,'missing_variants':[]}
            self.assertEqual(selected_photo_coverage(manifest,selected),[])
            variants[0]['master_sha256']='historical-other-product'
            with self.assertRaisesRegex(ValueError,'every selected master'):
                selected_photo_coverage(manifest,selected)

    def test_companion_products_keep_separate_exact_identity(self):
        product={'product_name':'Creed Aventus & Aventus for Her','concentration':'Eau de Parfum'}
        for title in ('Aventus','Aventus for Her'):
            identity=card_identity({'title':title,'product':product,'visible_product_attribution':{'product':title}})
            self.assertEqual(identity['identity_name'],title)
            self.assertEqual(identity['identity_label'],'Eau de Parfum')
        with self.assertRaisesRegex(ValueError,'concentration'):
            card_identity({'title':'Aventus for Her'})

    def test_fallback_concentration_requires_same_official_single_product(self):
        notes={'title':'BLACK SAFFRON','descriptions':{'summary':{'source_url':'https://brand.test/exact-black-saffron'}}}
        assessment={'product':{'product_name':'Byredo Black Saffron','official_url':'https://brand.test/exact-black-saffron','concentration':'EDP'}}
        self.assertEqual(card_identity(notes,assessment)['identity_label'],'EDP')
        assessment['product']['product_name']='Creed Aventus & Aventus for Her'
        with self.assertRaisesRegex(ValueError,'same exact official product'):card_identity(notes,assessment)
        assessment['product']['product_name']='Byredo Black Saffron'
        assessment['product']['official_url']='https://brand.test/different-edition'
        with self.assertRaisesRegex(ValueError,'same exact official product'):card_identity(notes,assessment)

    def test_legacy_three_cards_bind_current_sources_without_claiming_requests(self):
        from card_coverage import verify_legacy_coverage
        selected=[{'role':r,'master_sha256':r+'-legacy-authorized'} for r in ('hero','detail','extra')]
        variants=[{'scent_key':'exact-product','source_photo_role':'studio' if a['role']=='detail' else a['role'],
          'master_sha256':a['master_sha256'],'layout_design':d} for a in selected for d in ('square-blur-r1','square-surround-r1')]
        m={'revision':'scent-card-variants-r2','variants':variants}
        verify_legacy_coverage(m,selected)
        variants[0]['master_sha256']='different-product'
        with self.assertRaisesRegex(ValueError,'exact current selected master'):
            verify_legacy_coverage(m,selected)

    def test_five_reader_reconciles_current_schedule_before_acceptance(self):
        from card_coverage import expand
        from complete_card_family import sha
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory)
            for folder in ('data/state/reviews','config'):(root/folder).mkdir(parents=True,exist_ok=True)
            (root/'data/queue.json').write_text(json.dumps({'jobs':[{'id':'old-job','date':'2026-09-30','product_type':'perfume'}]}))
            (root/'data/state/reviews/old-job.json').write_text('{}')
            (root/'config/workflow.json').write_text('{}')
            path=root/'manifest.json';path.write_text('{}')
            manifest={'job':'old-job','revision':'scent-card-variants-r2','photo_set_revision':'five-photos-r1'}
            primary={'card_coverage_manifest':{'path':'manifest.json','sha256':sha(path)}}
            selected=[{'role':r,'generation_binding':'not-used'} for r in ('hero','detail','extra','studio_alt','studio_fifth')]
            with patch('scent_card_variants.load_manifest',return_value=manifest):
                with self.assertRaisesRegex(ValueError,'Five-photo sets require'):
                    expand(root,primary,[],selected)

    def test_all_missing_loader_uses_explicit_role_and_scent_membership(self):
        from scent_card_variants import load_manifest,sha
        with tempfile.TemporaryDirectory() as directory:
            source=Path(directory)/'source';source.write_bytes(b'current')
            notes=Path(directory)/'notes';notes.write_text('{}')
            for revision,roles,scents in [('three-photos-legacy-r1',('hero','studio','extra'),['product']),('four-photos-r1',('hero','studio','extra','studio_alt'),['product']),('five-photos-r1',('hero','studio','extra','studio_alt','studio_fifth'),['product']),('three-photos-legacy-r1',('hero','studio','extra'),['aventus','aventus-for-her'])]:
                missing=[{'asset_id':s+'-'+r+'-'+d,'format_family':s+'-'+r+'-'+d,'variant':r.replace('_','-'),'source_asset_id':r,'source_photo_role':r,'master_sha256':sha(source),'source_path':'source','notes_spec':'notes','notes_spec_sha256':sha(notes),'scent_key':s,'notes_product':None,'layout_design':d,'status':'blocked','error':'Required output absent'} for s in scents for r in roles for d in ('square-blur-r1','square-surround-r1')]
                m={'revision':'scent-card-variants-r2','design':'square-layouts-r1','layouts':['square-blur-r1','square-surround-r1'],'job':'exact-job','photo_set_revision':revision,'variants':[],'missing_variants':missing,'all_scent_cards_missing':True,'advisory_existing_outputs':True}
                path=Path(directory)/'manifest';path.write_text(json.dumps(m))
                with patch('scent_card_variants.inside_file',side_effect=lambda root,value:source if value=='source' else notes):
                    self.assertEqual(len(load_manifest(path)['missing_variants']),len(roles)*2*len(scents))
                    if len(missing)==6:
                        m.pop('photo_set_revision');path.write_text(json.dumps(m))
                        with self.assertRaisesRegex(ValueError,'exact explicit source/layout membership'):load_manifest(path)

    def test_new_primary_requires_an_explicit_absent_variant(self):
        with tempfile.TemporaryDirectory() as directory:
            notes=Path(directory)/'notes';notes.write_text(json.dumps({'title':'Exact fragrance','product':{'concentration':'EDP'},'assessment_revision':'exact-current'}))
            v={'asset_id':'new-primary','format_family':'new-family','notes_spec':str(notes)}
            m={'variants':[],'missing_variants':[v]}
            selected=select_primary([],m,Path(directory)/'manifest',{},'new-primary')
            self.assertEqual(selected['id'],'new-primary')
            self.assertEqual(selected['assessment_revision'],'exact-current')
            with self.assertRaisesRegex(ValueError,'absent required variant'):
                select_primary([],m,Path(directory)/'manifest',{},'not-required')

    def test_fresh_missing_ids_preserve_equal_byte_historical_records(self):
        variant={'asset_id':'original','format_family':'family','master_sha256':'current-master'}
        old={'id':'original','format_family':'family','sha256':'same-output','stage':'historical','qa':{'status':'passed','source':'retained'}}
        fresh=fresh_variant_identity(variant,[old])
        self.assertEqual(fresh['asset_id'],'original-missing-r86')
        self.assertEqual(fresh['format_family'],'family-missing-r86')
        self.assertEqual(variant,{'asset_id':'original','format_family':'family','master_sha256':'current-master'})
        self.assertEqual(old['qa'],{'status':'passed','source':'retained'})
        again=fresh_variant_identity(variant,[old,{'id':'original-missing-r86','format_family':'family-missing-r86'}])
        self.assertEqual(again['asset_id'],'original-missing-r86-2')

    def test_existing_output_cannot_be_reused_or_overwritten(self):
        with tempfile.TemporaryDirectory() as directory:
            marker=Path(directory)/'retained.json'; marker.write_text('history')
            with self.assertRaisesRegex(ValueError, 'Output already exists'):
                complete('unused','unused','unused','unused',directory)
            self.assertEqual(marker.read_text(),'history')

    def test_changed_measurement_pin_rejected(self):
        with tempfile.TemporaryDirectory() as directory:
            report=Path(directory)/'measurement.json';report.write_text('{}')
            with self.assertRaisesRegex(ValueError, 'Changed measured evidence'):
                pin({'path':str(report),'sha256':'0'*64})

    def test_portrait_master_has_no_full_height_square(self):
        with self.assertRaises(ValueError):
            choose_crop((100,200),[10,10,90,190],[10,10,90,190],'square-blur-r1')

if __name__ == '__main__': unittest.main()

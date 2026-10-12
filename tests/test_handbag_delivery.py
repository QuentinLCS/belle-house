import copy
import unittest
from datetime import date
from pathlib import Path
import sys

sys.path[:0] = [str(Path(__file__).resolve().parents[1]/'scripts'), str(Path(__file__).parent)]
from test_product_types import ProductTypesTests
from dashboard import Store, digest
import desktop_delivery as desktop
import drive_delivery as drive
import folder_names
import state_patch


class HandbagDeliveryTests(unittest.TestCase):
    def setUp(self):
        ProductTypesTests.setUp(self)

    def test_existing_perfume_names_and_slots_unchanged(self):
        for role, prefix in [('detail','02-scent-studio'),('extra','03-scent-photo'),('notes','04-scent-list')]:
            asset={'role':role,'export_profile':'square'}
            self.assertEqual(desktop.readable_filename(asset,'.png'), prefix+' - Square - 1x1.png')
            self.assertEqual(drive.asset_slot(asset),role+':square')

    def test_details_names_and_variant_identity_are_product_specific(self):
        asset={'role':'notes','export_profile':'square','product_type':'handbag',
               'card_kind':'product_details','product_key':'bag-a','photo_variant':'studio',
               'scent_card_design':'square-surround-r1'}
        self.assertIn('04-product-details-bag-a',desktop.readable_filename(asset,'.png'))
        self.assertIn(':product-bag-a',drive.asset_slot(asset))
        self.assertNotEqual(drive.asset_slot(asset),drive.asset_slot(dict(asset,product_key='bag-b')))
        for change in [{'product_key':'../escape'},{'card_kind':'scent'},{'notes_product':'rose'}]:
            with self.assertRaises(ValueError):drive.asset_slot(dict(asset,**change))

    def test_handbag_route_never_falls_back_to_day_or_perfume(self):
        job={'id':'bag','product_type':'handbag','date':'2026-10-12','slot':'morning'}
        route={'level':'product','product_type':'handbag','id':'bag-folder'}
        self.assertEqual(folder_names.resolve_route({'bag':route},job,{}),route)
        for invalid in [{},dict(route,level='perfume'),dict(route,product_type='perfume')]:
            self.assertIsNone(folder_names.resolve_route({'bag':invalid,job['date']:{'id':'day'}},job,{}))

    def test_desktop_verifies_full_typed_handbag_chain(self):
        account=self.root/'GoogleDrive-quentin.lechasles@gmail.com';root=account/'Graphic Designs';root.mkdir(parents=True)
        job={'id':'bag','product_type':'handbag','date':'2026-10-12','slot':'morning',
             'route':{'level':'product','product_type':'handbag','id':'level4','parent_id':'level3','product_name':'Brand Exact Bag'}}
        names=folder_names.folder_names(date(2026,10,12))+[folder_names.product_folder_name(job,'Brand Exact Bag')]
        ids={root:drive.ROOT_ID};chain=[];here=root
        for i,name in enumerate(names):
            here=here/name;here.mkdir();ids[here]='level'+str(i);chain.append({'name':name,'id':ids[here]})
        cfg={'desktop_delivery':{'delivery_root':str(root),'account_root':str(account),'verified_chains':{'bag':chain}}}
        self.assertEqual(desktop.destination(job,cfg,id_reader=lambda p:ids[Path(p)]),here)
        changed=copy.deepcopy(job);changed['route']['product_type']='perfume'
        with self.assertRaises(ValueError):desktop.destination(changed,cfg,id_reader=lambda p:ids[Path(p)])
        ids[here]='unexpected-id'
        with self.assertRaises(ValueError):desktop.destination(job,cfg,id_reader=lambda p:ids[Path(p)])

    def test_handbag_context_binds_facts_while_legacy_context_is_exact(self):
        store=Store.__new__(Store);store.root=self.root;store.asset=lambda _:None
        job={'brief_revision':'source-rev'};ev={'product_name':'Old Perfume'}
        expected=digest({'brief':'source-rev','product':{k:ev.get(k) for k in ['product_name','concentration','size','official_url','reference_path']},'reference':None,'scent_assessment':None})
        self.assertEqual(store.draft_context(job,ev),expected)
        bag={'product_type':'handbag','product_name':'Bag','handbag_identity':self.product}
        before=store.draft_context(dict(job,product_type='handbag'),bag)
        self.product['identity']['color']['value']='different verified color'
        self.assertNotEqual(before,store.draft_context(dict(job,product_type='handbag'),bag))
        self.assertEqual(store.assessment(bag)['kind'],'product_details')
        (self.root/'ref.png').write_bytes(b'changed')
        self.assertEqual(store.assessment(bag)['status'],'pending')

    def test_intake_and_details_roles_are_scoped(self):
        state_patch.check('product-intake','review',{'set':{'product_type':'handbag','handbag_identity':self.product}})
        state_patch.check('product-details-assessor','review',{'set':{'product_details_assessment':{}}})
        with self.assertRaises(ValueError):state_patch.check('product-details-assessor','review',{'set':{'handbag_identity':self.product}})


if __name__ == '__main__':unittest.main()

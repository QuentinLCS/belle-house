"""Product-leaf provisioning preserves source, parent, collision and remote-ID guards."""
import json
from PIL import Image
from tests import test_desktop_folder_provision as fixture
import product_types
import drive_delivery
import desktop_delivery


class JewelryFolderProvisionTests(fixture.FolderProvisionTests):
    category='jewelry'
    def setUp(self):
        super().setUp()
        self.job['product_type']=self.category
        fields=product_types.JEWELRY_IDENTITY_FIELDS if self.category=='jewelry' else product_types.IDENTITY_FIELDS
        Image.new('RGB',(20,20),'gold').save(self.root/'authentic.png')
        self.identity={'product_type':self.category,'identity':{k:{'value':'Verified '+k,'reference_ids':['original']} for k in fields},
                       'references':[{'id':'original','url':'https://official.example/variant','creator':'Official fixture','permitted_use':'reference_only','path':'authentic.png','sha256':desktop_delivery.sha(self.root/'authentic.png'),'views':['front']}]}
        (self.root/'data/queue.json').write_text(json.dumps({'jobs':[self.job]}))
        (self.root/'data/state/reviews'/f"{self.job['id']}.json").write_text(json.dumps({'product_name':'New Product','product_type':self.category,self.category+'_identity':self.identity}))
        self.entry.update(product_type=self.category,product_identity_sha256=drive_delivery.digest(self.identity))
    def test_explicit_category_route_and_changed_identity_fail(self):
        self.run_request(dry_run=True)
        self.entry['product_identity_sha256']='wrong'
        with self.assertRaisesRegex(ValueError,'identity binding changed'):self.run_request()
        self.assertFalse(self.target.exists())
        self.entry['product_identity_sha256']=drive_delivery.digest(self.identity)
        item=self.run_request()['jobs'][self.job['id']]
        self.assertEqual(item['route']['level'],'product');self.assertEqual(item['route']['product_type'],self.category)
    def test_category_downgrade_and_source_bytes_fail_before_mkdir(self):
        self.entry['product_type']='perfume'
        with self.assertRaisesRegex(ValueError,'category/identity'):self.run_request()
        self.entry['product_type']=self.category
        (self.root/'authentic.png').write_bytes(b'changed original')
        with self.assertRaisesRegex(ValueError,'bytes changed'):self.run_request()
        self.assertFalse(self.target.exists())


class HandbagFolderProvisionTests(JewelryFolderProvisionTests):
    category='handbag'

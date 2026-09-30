import sys,unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
from reference_inventory import merge

class InventoryTests(unittest.TestCase):
    def test_changes_reopen_visual_review_but_unchanged_keep_it(self):
        listing={'complete':True,'folder_id':'f','files':[{'id':'a','modified_time':'one','size':12}]}
        first=merge({},listing,'f');first['files'][0]['visual_review']='reviewed'
        same=merge(first,listing,'f');self.assertEqual(same['changes']['added'],[])
        self.assertEqual(same['files'][0]['visual_review'],'reviewed')
        listing['files'][0]['modified_time']='two'
        changed=merge(same,listing,'f');self.assertEqual(changed['changes']['changed'],['a'])
        self.assertEqual(changed['files'][0]['visual_review'],'pending')
    def test_incomplete_or_wrong_folder_cannot_replace_good_cache(self):
        for l in [{'complete':False,'folder_id':'f'},{'complete':True,'folder_id':'other'}]:
            with self.assertRaises(ValueError):merge({'files':[{'id':'a'}]},l,'f')

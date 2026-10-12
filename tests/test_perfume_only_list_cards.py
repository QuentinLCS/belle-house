import json,tempfile,unittest
from pathlib import Path
from unittest.mock import patch
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
import product_types as category
import drive_delivery as delivery
import scent_card_variants as variants
import compose_image_set as compositor

class PerfumeOnlyCardsTests(unittest.TestCase):
    def test_authoritative_category_and_historical_default(self):
        self.assertTrue(category.list_cards_required({}))
        self.assertTrue(category.list_cards_required({'product_type':'perfume'}))
        for kind in ('handbag','jewelry'):
            job={'product_type':kind}
            bad={'role':'notes','asset_id':'old','comments':['old bad card'],'file':None}
            self.assertEqual(delivery.delivery_files({**job,'delivery_files':[bad]}),[])
            result,issues=delivery.expand_formats([bad],[bad],job=job)
            self.assertEqual((result,issues),([],[]))
        self.assertEqual(delivery.delivery_files({'delivery_files':[bad]}),[bad])
        with self.assertRaises(ValueError):category.list_cards_required({'product_type':'unknown'})
        files,issues=delivery.expand_formats([],[],job={'product_type':'unresolved'})
        self.assertEqual(files,[]);self.assertTrue(issues)
        self.assertEqual(delivery.delivery_files({'product_type':'unresolved','delivery_files':[bad]}),[])

    def test_both_layouts_reject_authenticated_nonperfume_source_before_output(self):
        for kind in ('handbag','jewelry'):
            for design in (variants.DESIGN,variants.SURROUND):
                with self.subTest(kind=kind,design=design),tempfile.TemporaryDirectory() as directory:
                    root=Path(directory).resolve()
                    for name in ('source.png','notes.json','binding.json'): (root/name).write_bytes(b'fixture')
                    common=root/'base.json';common.write_text(json.dumps({'logo':'logo.png'}))
                    variant={'source_path':'source.png','notes_spec':'notes.json',
                        'master_sha256':variants.sha(root/'source.png'),'notes_spec_sha256':variants.sha(root/'notes.json'),
                        'source_photo_role':'studio','notes_generation_binding':'binding.json','layout_design':design}
                    manifest={'revision':variants.DUAL_REVISION,'job':'current','variants':[variant]}
                    output=root/'new-output'
                    with patch.object(variants,'load_manifest',return_value=manifest),patch.object(compositor,'ROOT',root),patch.object(compositor,'photo_provenance',return_value={'product_type':kind}) as proof:
                        with self.assertRaisesRegex(ValueError,'perfume-only'):
                            variants.compose_dual_variants(root/'manifest.json',common,output)
                    self.assertEqual(proof.call_count,1)
                    self.assertFalse(output.exists())

if __name__=='__main__':unittest.main()

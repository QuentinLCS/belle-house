import hashlib
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch
from PIL import Image
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
import compose_image_set as c

FIXTURES=json.loads((Path(__file__).parent/'fixtures/responsive-scent-cards.json').read_text())

class ResponsiveCards(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.root=Path(self.tmp.name)
        Image.new('RGB',(1448,1086),'#998877').save(self.root/'scene.png')
        Image.new('RGBA',(64,80),'green').save(self.root/'icon.png')
        Image.new('RGBA',(64,32),'black').save(self.root/'logo.png')
        self.patch=patch.object(c,'ROOT',self.root);self.patch.start()
    def tearDown(self):
        self.patch.stop();self.tmp.cleanup()
    def render(self, fixture, profile, version='responsive-r1', name='out.png'):
        return c.scent_card(self.root/'scene.png',self.root/'logo.png',fixture['layers'],
            c.ALL_PROFILES[profile]['size'],self.root/name,fixture['title'],fixture['subtitle'],
            fixture['palette'],fixture['subject_box'],fixture['descriptions'],version)
    def test_actual_sparse_dense_tiered_copy_in_all_seven_profiles(self):
        for f in FIXTURES:
            for profile in c.ALL_PROFILES:
                with self.subTest(case=f['case'],profile=profile):
                    r=self.render(f,profile)
                    expected=[(n['id'],l['label']) for l in f['layers'] for n in l['notes']]
                    self.assertEqual([(n['id'],n['tier']) for n in r['notes']],expected)
                    for n in r['notes']:
                        self.assertEqual(n['description'],f['descriptions']['notes'][n['id']]['text'])
                        for b in n['text_bounds']:
                            self.assertLessEqual(b[2],r['canvas'][0]+1)
                            self.assertLessEqual(b[3],r['story_safe_bottom_px']+1)
                    self.assertGreaterEqual(r['mobile_type_px_at_360']['label'],8.5)
                    self.assertGreaterEqual(r['mobile_type_px_at_360']['description'],7.5)
                    self.assertEqual(r['layout_version'],'responsive-r1')
    def test_miss_dior_one_pixel_legacy_overflow_is_repaired(self):
        f=next(f for f in FIXTURES if f['case']=='tiered6')
        with self.assertRaisesRegex(ValueError,r'fixed spacing.*available \d+'):
            self.render(f,'square',None,'legacy-failed.png')
        self.assertFalse((self.root/'legacy-failed.png').exists())
        self.assertEqual(self.render(f,'square')['note_count'],6)

    def test_legacy_dispatch_stays_byte_identical(self):
        f=FIXTURES[0]
        self.render(f,'square',None,'legacy-omitted.png');self.render(f,'square','legacy','legacy-explicit.png')
        self.assertEqual((self.root/'legacy-omitted.png').read_bytes(),(self.root/'legacy-explicit.png').read_bytes())
    def test_unknown_version_and_overflow_write_nothing(self):
        with self.assertRaisesRegex(ValueError,'Unknown'):
            self.render(FIXTURES[0],'square','responsive-r999')
        self.assertFalse((self.root/'out.png').exists())
        f=json.loads(json.dumps(FIXTURES[-1]))
        for v in f['descriptions']['notes'].values():v['text']='Unreasonably long verified description. '*30
        with self.assertRaisesRegex(ValueError,'cannot fit'):
            self.render(f,'collage-wide')
        self.assertFalse((self.root/'out.png').exists())
    def test_preflight_overflow_and_unknown_version_create_no_output_directory(self):
        import image_fixtures as fx
        fx.config(self.root, scent_card_policy={'sensory_descriptions_required':True})
        spec, *_ = fx.compose_fixture(self.root, contracts=False)
        value=json.loads(spec.read_text())
        value['scent_card_layout_version']='responsive-r1'
        note_path=(spec.parent/value['notes_spec']).resolve()
        n=json.loads(note_path.read_text())
        for v in n['descriptions']['notes'].values():v['text']='Unreasonably long description. '*100
        note_path.write_text(json.dumps(n));spec.write_text(json.dumps(value))
        with self.assertRaisesRegex(ValueError,'cannot fit'):
            c.compose(spec)
        self.assertFalse((self.root/'render').exists())
        value['scent_card_layout_version']='unknown-r999';spec.write_text(json.dumps(value))
        with self.assertRaisesRegex(ValueError,'Unknown'):
            c.compose(spec)
        self.assertFalse((self.root/'render').exists())

    def test_eighteen_disclosed_notes_have_no_artificial_cap(self):
        f=json.loads(json.dumps(FIXTURES[0]));n=f['layers'][0]['notes'][0]
        f['layers']=[{'label':tier,'notes':[dict(n,id=tier+str(i),label='Aroma') for i in range(6)]} for tier in ['TOP','HEART','BASE']]
        cue={'text':'Soft floral','source_url':'https://example.test/notes','basis':'general_note'}
        f['descriptions']['notes']={n['id']:cue for l in f['layers'] for n in l['notes']}
        for profile in c.ALL_PROFILES:
            self.assertEqual(self.render(f,profile)['note_count'],18)

    def test_malformed_description_is_a_clean_validation_error(self):
        f=json.loads(json.dumps(FIXTURES[0]));f['descriptions']['notes'][f['layers'][0]['notes'][0]['id']]=None
        with self.assertRaisesRegex(ValueError,'Sensory descriptions'):
            self.render(f,'square')
        self.assertFalse((self.root/'out.png').exists())

    def test_mixed_bound_and_legacy_pairings_pin_one_layout_version(self):
        import image_fixtures as fx
        fx.config(self.root, scent_card_policy={'sensory_descriptions_required':True,'photo_pairing_choices':['context','studio','scent-photo']})
        fx.ledger(self.root,[])
        spec, masters, *_=fx.compose_fixture(self.root,contracts=False)
        binding, master=fx.bound_master(self.root,'2026-10-09-midday','hero','#556677')
        s=json.loads(spec.read_text());box=s['notes_subject_box']
        s.update(job='2026-10-09-midday',output_dir=str(self.root/'pairings'))
        s['assets'][0].update(source=str(master),generation_binding=str(binding))
        s['paired_photo_bindings']={
            'context':{'path':str(master),'sha256':fx.sha(master),'subject_box':box,'generation_binding':str(binding)},
            'studio':{'path':str(masters['studio']),'sha256':fx.sha(masters['studio']),'subject_box':box}}
        spec.write_text(json.dumps(s))
        out=c.compose_pairings(spec)
        for variant in ['scent-photo','context','studio']:
            records=json.loads((out/variant/'notes-layouts.json').read_text())
            self.assertEqual({r['layout_version'] for r in records},{'responsive-r1'})

    def test_new_request_dispatch_and_explicit_legacy(self):
        self.assertEqual(c.card_layout_version({'notes_generation_binding':'binding.json'}),'responsive-r1')
        self.assertEqual(c.card_layout_version({'assets':[{'generation_binding':'binding.json'}]}),'responsive-r1')
        self.assertEqual(c.card_layout_version({'notes_generation_binding':'binding.json','scent_card_layout_version':'legacy'}),'legacy')
        self.assertIsNone(c.card_layout_version({}))

if __name__=='__main__':unittest.main()

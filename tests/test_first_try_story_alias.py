import copy, json, sys, unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]/'scripts'))
import desktop_delivery as desktop
from first_try_image_exports import story_alias

ROOT = Path(__file__).resolve().parents[1]
FIELDS = {'photo_workflow_revision':'all-items-five-r1','photo_set_revision':'five-photos-r1','delivery_naming_revision':'five-photos-r1'}
PROFILES = ['square','feed','feed-4x5','story','landscape','collage-wide','collage-left']
V2 = {'2026-10-25-morning':'first-try-delivery-current36-alias-v2.PROPOSAL.json',
      '2026-10-27-morning':'first-try-delivery-current46-alias-v2.PROPOSAL.json'}
JOB = '2026-10-30-morning'


def pin(path, sha='0'*64):
    return {'path':path, 'sha256':sha, 'bytes':1}


def hero(product_type='perfume'):
    out = f'outputs/x/{JOB}/exports/hero'
    asset = {'id':f'{JOB}-hero-firsttry-story', 'role':'hero', 'path':out+'/story.png', 'sha256':'a'*64,
             'export_profile':'story', 'format_family':f'{JOB}-hero-firsttry-r1', 'format_variant':True,
             'required_export_profiles':list(PROFILES), 'export_manifest':out+'/manifest.json', 'export_manifest_sha256':'b'*64,
             'layout_receipt':out+'/story-layout.json', 'master_path':f'outputs/x/{JOB}/masters/hero.png', 'master_sha256':'c'*64,
             'generation_binding':f'outputs/x/{JOB}/binding.json', **FIELDS, 'product_type':product_type, 'stage':'draft',
             'qa_status':'known_defects_or_unreviewed', 'quality_pass_claimed':False, 'known_defects':['warm light despite neutral brief']}
    return {'asset_id':asset['id'], 'job':JOB, 'role':'hero', 'export_profile':'story', 'slot':'hero:story', 'path':asset['path'],
            'sha256':asset['sha256'], 'bytes':5, 'dimensions':[1440,2560], 'source':pin(asset['master_path'],'c'*64),
            'generation_binding':pin(asset['generation_binding'],'d'*64), 'known_defects':list(asset['known_defects']),
            'qa_status':'known_defects_or_unreviewed', 'quality_pass_claimed':False, 'asset':asset,
            'export_manifest':pin(asset['export_manifest'],'b'*64), 'export_spec':pin(f'outputs/x/{JOB}/exports/hero-spec.json','e'*64)}


class StoryAliasTests(unittest.TestCase):
    def test_alias_preserves_pins_and_does_not_mutate_source(self):
        src = hero(); before = copy.deepcopy(src)
        alias = story_alias(src, JOB)
        self.assertEqual(src, before)
        self.assertIsNot(alias['asset'], src['asset'])
        for k in ('path','sha256','bytes','dimensions','source','generation_binding','export_manifest','export_spec','known_defects','qa_status','quality_pass_claimed'):
            self.assertEqual(alias[k], src[k], k)
        for k in ('path','sha256','export_manifest','export_manifest_sha256','layout_receipt','master_path','master_sha256','generation_binding',
                  'product_type','stage','qa_status','known_defects',*FIELDS):
            self.assertEqual(alias['asset'][k], src['asset'][k], k)
        self.assertIs(alias['quality_pass_claimed'], False); self.assertIs(alias['asset']['quality_pass_claimed'], False)
        self.assertEqual((alias['asset_id'], alias['role'], alias['slot'], alias['source_photo_role']),
                         (f'{JOB}-still-story-firsttry-r1', 'story', 'story:story', 'hero'))
        a = alias['asset']
        self.assertEqual((a['id'], a['role'], a['format_family'], a['format_variant'], a['required_export_profiles'], a['source_photo_role'], a['alias_of']),
                         (alias['asset_id'], 'story', None, False, ['story'], 'hero', src['asset_id']))
        self.assertEqual(set(alias)-set(src), {'source_photo_role'})
        self.assertEqual(set(a)-set(src['asset']), {'source_photo_role','alias_of'})

    def test_invalid_sources_refuse(self):
        def bad(change):
            src = hero(); change(src); return src
        cases = {
            'job': lambda s: s.update(job='2026-10-31-morning'),
            'role': lambda s: s.update(role='studio'),
            'asset role': lambda s: s['asset'].update(role='studio'),
            'slot': lambda s: s.update(slot='hero:square'),
            'profile': lambda s: (s.update(export_profile='square'), s['asset'].update(export_profile='square')),
            'card': lambda s: s['asset'].update(scent_card_design='square-blur-r1', card_kind='scent'),
            'video': lambda s: s.update(path=s['path'][:-4]+'.mp4'),
            'file sha': lambda s: s['asset'].update(sha256='f'*64),
            'file path': lambda s: s['asset'].update(path='outputs/x/other.png'),
            'source sha': lambda s: s['source'].update(sha256='f'*64),
            'binding': lambda s: s['generation_binding'].update(path='outputs/x/other-binding.json'),
            'manifest sha': lambda s: s['export_manifest'].update(sha256='f'*64),
            'asset id': lambda s: s.update(asset_id=f'{JOB}-hero-firsttry-square'),
            'foreign id': lambda s: (s.update(asset_id='other-hero'), s['asset'].update(id='other-hero')),
            'already alias': lambda s: s['asset'].update(alias_of='x'),
            'other photo role': lambda s: s.update(source_photo_role='studio'),
            'false pass': lambda s: s.update(quality_pass_claimed=True),
        }
        for name, change in cases.items():
            with self.subTest(name), self.assertRaises(ValueError):
                story_alias(bad(change), JOB)
        with self.assertRaises(ValueError):
            story_alias(hero(), JOB, asset_id=f'{JOB}-hero-firsttry-story')

    def test_mutually_missing_provenance_refuses(self):
        # Observed case: entry and asset pins removed together compare equal as None==None.
        def strip(s):
            for k in ('source','generation_binding'): s.pop(k)
            for k in ('master_path','master_sha256','generation_binding'): s['asset'].pop(k)
        def strip_manifest(s):
            s.pop('export_manifest'); s['asset'].pop('export_manifest'); s['asset'].pop('export_manifest_sha256')
        cases = {
            'source and binding': strip,
            'source only': lambda s: (s.pop('source'), s['asset'].pop('master_path'), s['asset'].pop('master_sha256')),
            'binding only': lambda s: (s.pop('generation_binding'), s['asset'].pop('generation_binding')),
            'manifest': strip_manifest,
            'export spec': lambda s: s.pop('export_spec'),
            'file pins': lambda s: (s.pop('path'), s.pop('sha256'), s['asset'].pop('path'), s['asset'].pop('sha256')),
            'file bytes': lambda s: s.pop('bytes'),
        }
        for name, change in cases.items():
            src = hero(); change(src); before = copy.deepcopy(src)
            with self.subTest(name), self.assertRaises(ValueError):
                story_alias(src, JOB)
            self.assertEqual(src, before)

    def test_malformed_pins_refuse(self):
        def both(key, akey, value):
            return lambda s: (s[key].update(sha256=value), s['asset'].update({akey: value}))
        cases = {
            'upper source sha': both('source', 'master_sha256', 'C'*64),
            'short source sha': both('source', 'master_sha256', 'c'*63),
            'empty source path': lambda s: (s['source'].update(path=''), s['asset'].update(master_path='')),
            'bool source path': lambda s: (s['source'].update(path=True), s['asset'].update(master_path=True)),
            'binding sha': lambda s: s['generation_binding'].update(sha256='x'*64),
            'binding not descriptor': lambda s: s.update(generation_binding=s['asset']['generation_binding']),
            'empty binding path': lambda s: (s['generation_binding'].update(path=' '), s['asset'].update(generation_binding=' ')),
            'manifest sha': both('export_manifest', 'export_manifest_sha256', 'B'*64),
            'spec sha': lambda s: s['export_spec'].update(sha256=None),
            'spec path': lambda s: s['export_spec'].update(path=''),
            'file sha': lambda s: (s.update(sha256='A'*64), s['asset'].update(sha256='A'*64)),
            'empty file path': lambda s: (s.update(path=''), s['asset'].update(path='')),
            'bool bytes': lambda s: s.update(bytes=True),
            'zero bytes': lambda s: s.update(bytes=0),
        }
        for name, change in cases.items():
            with self.subTest(name), self.assertRaises(ValueError):
                src = hero(); change(src); story_alias(src, JOB)

    def test_public_names_follow_existing_prefix_rules(self):
        perfume = story_alias(hero('perfume'), JOB)['asset']
        self.assertEqual(desktop.readable_filename(perfume, '.png'), '09-still-story - Story - 9x16.png')
        for kind in ('handbag', 'jewelry'):
            with self.subTest(kind):
                self.assertEqual(desktop.readable_filename(story_alias(hero(kind), JOB)['asset'], '.png'), '08-still-story - Story - 9x16.png')

    def test_actual_alias_v2_manifests_agree(self):
        for job, name in V2.items():
            path = ROOT/'outputs/rolling-20261013'/job/'exports'/name
            if not path.is_file():
                continue
            with self.subTest(job):
                raw = path.read_bytes(); entries = json.loads(raw)['exports']
                src = next(e for e in entries if e['slot']=='hero:story'); expected = next(e for e in entries if e['slot']=='story:story')
                self.assertEqual(story_alias(src, job), expected)
                self.assertEqual(path.read_bytes(), raw)


if __name__ == '__main__':
    unittest.main()

import json, sys, tempfile, unittest
from pathlib import Path
from unittest import mock
sys.path.insert(0, str(Path(__file__).resolve().parents[1]/'scripts'))
import desktop_delivery as desktop
import first_try_delivery as ftd

ROOT = Path(__file__).resolve().parents[1]
MANIFEST = ROOT/'data/state/first-try-manifests/rolling-oct13-first138-r5.json'
FIELDS = {'photo_workflow_revision':'all-items-five-r1','photo_set_revision':'five-photos-r1','delivery_naming_revision':'five-photos-r1'}
PROFILES = ('collage-left','collage-wide','feed','feed-4x5','landscape','square','story')


class StudioAliasTests(unittest.TestCase):
    def test_first_try_studio_uses_current_studio_name_in_every_format(self):
        for profile in PROFILES:
            studio = desktop.readable_filename({'role':'studio','export_profile':profile,'product_type':'perfume',**FIELDS}, '.png')
            detail = desktop.readable_filename({'role':'detail','export_profile':profile,'product_type':'perfume',**FIELDS}, '.png')
            self.assertEqual(studio, detail)
            self.assertTrue(studio.startswith('02-studio - '))

    def test_studio_alias_is_scoped_to_current_all_items_revision(self):
        for extra in ({}, {'delivery_naming_revision':'five-photos-r1'}):
            with self.assertRaisesRegex(ValueError, 'Invalid role/format filename'):
                desktop.readable_filename({'role':'studio','export_profile':'square',**extra}, '.png')

    def test_historical_detail_names_unchanged(self):
        self.assertEqual(desktop.readable_filename({'role':'detail','export_profile':'square'}, '.png'), '02-scent-studio - Square - 1x1.png')
        self.assertEqual(desktop.readable_filename({'role':'detail','export_profile':'square','delivery_naming_revision':'five-photos-r1'}, '.png'), '02-studio - Square - 1x1.png')

    @unittest.skipUnless(MANIFEST.is_file(), 'enrolled manifest absent')
    def test_actual_enrolled_manifest_names_resolve_uniquely(self):
        exports = json.loads(MANIFEST.read_text())['exports']
        names = {}
        for r in exports:
            a = {**r.get('asset', {}), **r, 'product_type':'perfume', **FIELDS}
            name = desktop.readable_filename(a, Path(r['path']).suffix)
            self.assertNotIn(name, names.setdefault(r['job'], set()), (r['job'], name))
            names[r['job']].add(name)
        self.assertEqual(sum(map(len, names.values())), len(exports))


class ManifestFilenameValidationTests(unittest.TestCase):
    def run_validate(self, records, readable=True):
        manifest = {'revision':ftd.REVISION, 'authorization':{'path':'x','sha256':'y'}, 'exports':records}
        cfg = {'desktop_delivery':{'readable_filenames':readable}}
        store = mock.Mock(root=ROOT)
        def fake_asset(root, j, r, **kw):
            return {**r, 'product_type':'perfume', **FIELDS}
        tmp = tempfile.TemporaryDirectory(); self.addCleanup(tmp.cleanup)
        path = Path(tmp.name)/'m.json'; path.write_text(json.dumps(manifest))
        with mock.patch.object(ftd, 'authority'), \
             mock.patch.object(ftd, 'current_job', side_effect=lambda s, job: ({'id':job}, cfg)), \
             mock.patch.object(ftd, 'asset', side_effect=fake_asset), \
             mock.patch.object(desktop, 'uploads_enabled', return_value=True), \
             mock.patch.object(desktop, 'destination', side_effect=lambda j, c: Path('/dest')/j['id']):
            return ftd.validate_manifest(store, path)

    def rec(self, job, role, profile, path='x.png'):
        return {'job':job, 'role':role, 'export_profile':profile, 'slot':role+':'+profile, 'path':path}

    def test_studio_formats_validate(self):
        out = self.run_validate([self.rec('j', 'studio', p) for p in PROFILES])
        self.assertEqual(len(out['members']), len(PROFILES))

    def test_cross_role_alias_collision_refused(self):
        with self.assertRaisesRegex(ValueError, 'Duplicate destination filename'):
            self.run_validate([self.rec('j', 'studio', 'square'), self.rec('j', 'detail', 'square')])

    def test_same_name_in_different_jobs_allowed(self):
        self.run_validate([self.rec('a', 'studio', 'square'), self.rec('b', 'studio', 'square')])

    def test_invalid_role_or_profile_caught_before_publish(self):
        for record in (self.rec('j', 'mystery', 'square'), self.rec('j', 'hero', 'Bad Profile')):
            with self.assertRaisesRegex(ValueError, 'Invalid role/format filename'):
                self.run_validate([record])


if __name__ == '__main__':
    unittest.main()

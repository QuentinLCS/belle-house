"""AGENTS r139: the read-only Drive API reference route (gws as quentin@behavy.org) and the weekly retention gate."""
import copy
import hashlib
import json
import sys
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import drive_api  # noqa: E402
import drive_reference_inventory as collector  # noqa: E402
import drive_reference_review as review  # noqa: E402

ROOT_FOLDER = review.FOLDER_ID
PERFUME = 'perfume-folder'
def image(i):
    import io
    from PIL import Image
    buf = io.BytesIO()
    Image.new('RGB', (8, 6), (40 * i % 256, 90, 140)).save(buf, 'PNG')
    return buf.getvalue()


class FakeDrive:
    """Answers gws calls like the real CLI: stdout JSON bytes, non-zero exit on errors."""

    def __init__(self, page_size=None):
        self.account = drive_api.READ_ACCOUNT
        self.scopes = ['email', 'https://www.googleapis.com/auth/drive']
        self.tree = {ROOT_FOLDER: [{'id': PERFUME, 'name': 'Perfume References', 'mimeType': drive_api.FOLDER_MIME,
                                    'modifiedTime': '2026-10-05T08:24:35.549Z'},
                                   {'id': 'top', 'name': 'top.png', 'mimeType': 'image/png', 'modifiedTime': '2026-10-01T00:00:00.000Z',
                                    'size': str(len(image(0)))}],
                     PERFUME: [{'id': f'p{i}', 'name': f'p{i}.png', 'mimeType': 'image/png', 'modifiedTime': '2026-10-02T00:00:00.000Z',
                                'size': str(len(image(i)))} for i in range(1, 4)]}
        self.bytes = {'top': image(0), **{f'p{i}': image(i) for i in range(1, 4)}}
        self.page_size = page_size  # simulate pagination with a smaller page
        self.checksum = {k: hashlib.sha256(v).hexdigest() for k, v in self.bytes.items()}
        self.incomplete = False

    def __call__(self, args, env=None, cwd=None, capture_output=True, timeout=None):
        if args[1:3] == ['auth', 'status']:
            return self.ok({'scopes': self.scopes})
        params = json.loads(args[args.index('--params') + 1])
        if args[2:4] == ['about', 'get']:
            return self.ok({'user': {'emailAddress': self.account, 'permissionId': '1'}})
        if args[2:4] == ['files', 'list']:
            folder = params['q'].split("'")[1]
            items = self.tree[folder]
            size = self.page_size or len(items) + 1
            start = int(params.get('pageToken', '0'))
            body = {'files': items[start:start + size], 'incompleteSearch': self.incomplete}
            if start + size < len(items):
                body['nextPageToken'] = str(start + size)
            return self.ok(body)
        if args[2:4] == ['files', 'get'] and params.get('alt') == 'media':
            target = Path(cwd) / args[args.index('--output') + 1]
            assert target.resolve().is_relative_to(Path(cwd).resolve()), 'gws only writes inside its cwd'
            target.write_bytes(self.bytes[params['fileId']])
            return self.ok({'status': 'success'})
        if args[2:4] == ['files', 'get']:
            f = next(x for items in self.tree.values() for x in items if x['id'] == params['fileId'])
            body = {k: f[k] for k in ('id', 'name', 'mimeType', 'modifiedTime', 'size')}
            if self.checksum.get(f['id']):
                body['sha256Checksum'] = self.checksum[f['id']]
            return self.ok(body)
        raise AssertionError(args)

    @staticmethod
    def ok(body):
        return SimpleNamespace(returncode=0, stdout=json.dumps(body).encode(), stderr=b'')


class RouteTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.run_id = 'run-139'
        state = self.root / 'data/state'
        state.mkdir(parents=True)
        started = (datetime.now(timezone.utc) - timedelta(minutes=1)).isoformat()
        (state / 'active-reference-run.json').write_text(json.dumps({'run_id': self.run_id, 'status': 'active', 'started_at': started}))
        self.out = self.root / 'refs'

    def collect(self, drive):
        return collector.collect(self.out, root=self.root, runner=drive)

    def reviews(self, collection):
        later = datetime.now(timezone.utc).isoformat()
        path = self.root / 'reviews.json'
        path.write_text(json.dumps({'reviewer': 'test', 'reviews': {
            f['id']: {'observation': f'Actually seen: {f["title"]} with a pale backdrop and soft light.', 'reviewed_at': later}
            for f in collection['files'] if f['mime_type'] != drive_api.FOLDER_MIME}}))
        return path

    def sealed(self, drive=None):
        c = self.collect(drive or FakeDrive())
        path, _ = collector.seal(self.out, self.reviews(c), root=self.root)
        return path, json.loads(path.read_text())

    def validate(self, inventory, path):
        return review.validate_inventory(inventory, path, preparing=True, run_id=self.run_id, root=self.root)

    def test_collect_seal_validates_and_children_are_normalized(self):
        path, inv = self.sealed()
        files, reviews, _ = self.validate(inv, path)
        self.assertEqual(sorted(files), sorted(['top', PERFUME, 'p1', 'p2', 'p3']))
        self.assertEqual(len(reviews), 4)
        page = next(p for p in inv['folder_listings'] if p['folder_id'] == PERFUME)
        self.assertEqual({c['mime_type'] for c in review.listing_children(page, path)}, {'image/png'})
        self.assertTrue(all(c.get('title') for c in review.listing_children(inv['folder_listings'][0], path)))

    def test_pagination_chain_is_followed_and_validated(self):
        path, inv = self.sealed(FakeDrive(page_size=2))
        page = next(p for p in inv['folder_listings'] if p['folder_id'] == PERFUME)
        self.assertEqual(len(page['continuations']), 1)
        self.validate(inv, path)
        broken = copy.deepcopy(inv)
        next(p for p in broken['folder_listings'] if p['folder_id'] == PERFUME).pop('continuations')
        with self.assertRaisesRegex(ValueError, 'unfetched page'):
            self.validate(broken, path)
        wrong = copy.deepcopy(inv)
        next(p for p in wrong['folder_listings'] if p['folder_id'] == PERFUME)['continuations'][0]['request']['pageToken'] = '9'
        with self.assertRaisesRegex(ValueError, 'exact Drive API files.list'):
            self.validate(wrong, path)

    def test_wrong_account_or_narrow_scope_never_collects(self):
        d = FakeDrive()
        d.account = 'quentin.lechasles@gmail.com'
        with self.assertRaisesRegex(ValueError, 'must come from'):
            self.collect(d)
        d = FakeDrive()
        d.scopes = ['https://www.googleapis.com/auth/drive.file']
        self.out = self.root / 'refs2'
        with self.assertRaisesRegex(ValueError, 'narrower scope'):
            self.collect(d)

    def test_incomplete_listing_is_refused(self):
        d = FakeDrive()
        d.incomplete = True
        with self.assertRaisesRegex(ValueError, 'Incomplete Drive API listing'):
            self.collect(d)

    def test_checksum_mismatch_or_absence_holds(self):
        d = FakeDrive()
        d.checksum['p2'] = '0' * 64
        with self.assertRaisesRegex(ValueError, 'differ from Drive SHA-256'):
            self.collect(d)
        d = FakeDrive()
        d.checksum.pop('p2')
        self.out = self.root / 'refs2'
        with self.assertRaisesRegex(ValueError, 'did not report a SHA-256'):
            self.collect(d)

    def test_tampered_evidence_and_account_are_refused(self):
        path, inv = self.sealed()
        listing = self.out / inv['folder_listings'][1]['path']
        listing.write_bytes(listing.read_bytes() + b' ')
        with self.assertRaisesRegex(ValueError, 'Raw Drive listing changed'):
            self.validate(inv, path)
        no_account = copy.deepcopy(inv)
        no_account.pop('drive_api_account')
        listing.write_bytes(listing.read_bytes()[:-1])
        with self.assertRaises(ValueError):
            self.validate(no_account, path)

    def test_seal_needs_every_review_and_never_overwrites(self):
        c = self.collect(FakeDrive())
        reviews = self.reviews(c)
        partial = json.loads(reviews.read_text())
        partial['reviews'].pop('p3')
        short = self.root / 'short.json'
        short.write_text(json.dumps(partial))
        with self.assertRaisesRegex(ValueError, 'exactly one review'):
            collector.seal(self.out, short, root=self.root)
        collector.seal(self.out, reviews, root=self.root)
        with self.assertRaisesRegex(ValueError, 'sealed once'):
            collector.seal(self.out, reviews, root=self.root)

    def test_api_inventory_never_falls_back_to_connector_receipts_or_mixed_routes(self):
        path, inv = self.sealed()
        # Downgrade: the same bytes under a connector-shaped receipt would skip Drive's SHA-256 check.
        receipt = inv['visual_reviews'][0]['download_receipt']
        connector = self.out / 'downloads' / 'connector-shaped.json'
        f = next(x for x in inv['files'] if x['id'] == inv['visual_reviews'][0]['file_id'])
        connector.write_text(json.dumps({'structuredContent': {'id': f['id'], 'modified_time': f['modified_time'],
                                                                'file_size_bytes': int(f['size'])}}))
        downgraded = copy.deepcopy(inv)
        downgraded['visual_reviews'][0]['download_receipt'] = {
            'path': str(connector.relative_to(self.out)), 'sha256': hashlib.sha256(connector.read_bytes()).hexdigest()}
        with self.assertRaisesRegex(ValueError, 'receipt route differs'):
            self.validate(downgraded, path)
        unknown = copy.deepcopy(inv)
        unknown['visual_reviews'][0]['download_receipt'] = {**receipt, 'method': 'something_else'}
        with self.assertRaisesRegex(ValueError, 'receipt route differs'):
            self.validate(unknown, path)
        mixed = copy.deepcopy(inv)
        mixed['folder_listings'][1]['method'] = 'list_folder'
        with self.assertRaisesRegex(ValueError, 'mixed connector and Drive API'):
            self.validate(mixed, path)

    def test_scope_proof_needs_an_exact_scope_list(self):
        for raw in ({'scopes': 'https://www.googleapis.com/auth/drive.file'}, {'scopes': 'https://www.googleapis.com/auth/drive'},
                    {'scopes': ['https://www.googleapis.com/auth/drive.file']}, {'scopes': [['https://www.googleapis.com/auth/drive']]}, {}):
            with self.subTest(raw=raw), self.assertRaisesRegex(ValueError, 'narrower scope'):
                drive_api.check_scopes(json.dumps(raw))
        drive_api.check_scopes(json.dumps({'scopes': ['email', 'https://www.googleapis.com/auth/drive.readonly']}))

    def test_gws_runs_isolated(self):
        seen = {}

        def runner(args, env=None, cwd=None, **kw):
            seen.update(env=env, cwd=cwd)
            return FakeDrive.ok({'user': {'emailAddress': drive_api.READ_ACCOUNT}})
        import os
        os.environ['GOOGLE_WORKSPACE_CLI_TOKEN'] = 'leak'
        try:
            drive_api.about(runner=runner)
        finally:
            os.environ.pop('GOOGLE_WORKSPACE_CLI_TOKEN')
        self.assertNotIn('GOOGLE_WORKSPACE_CLI_TOKEN', seen['env'])
        self.assertTrue(seen['env']['GOOGLE_WORKSPACE_CLI_CONFIG_DIR'].endswith('.config/gws'))
        self.assertNotEqual(Path(seen['cwd']).resolve(), Path.cwd().resolve())

    def test_download_promotion_is_complete_or_absent(self):
        staged = self.root / 'staged.bin'
        staged.write_bytes(b'complete bytes')
        target = self.root / 'out.bin'
        real = drive_api.shutil.copyfileobj

        def interrupted(src, dst, *a):
            dst.write(src.read(4))
            raise OSError(28, 'No space left on device')
        drive_api.shutil.copyfileobj = interrupted
        try:
            with self.assertRaises(OSError):
                drive_api.promote(staged, target)
        finally:
            drive_api.shutil.copyfileobj = real
        self.assertFalse(target.exists())
        self.assertEqual([p.name for p in self.root.iterdir() if p.name.endswith('.part')], [])
        target.write_bytes(b'existing')
        with self.assertRaisesRegex(drive_api.DriveApiError, 'already exists'):
            drive_api.promote(staged, target)
        self.assertEqual(target.read_bytes(), b'existing')
        target.unlink()
        drive_api.promote(staged, target)
        self.assertEqual(target.read_bytes(), b'complete bytes')
        self.assertEqual([p.name for p in self.root.iterdir() if p.name.endswith('.part')], [])

    def test_failed_download_or_missing_file_never_publishes(self):
        target = self.root / 'never.bin'

        def failing(args, cwd=None, **kw):
            (Path(cwd) / 'download.bin').write_bytes(b'part')
            return SimpleNamespace(returncode=1, stdout=b'{"error": {"code": 500}}', stderr=b'')
        with self.assertRaises(drive_api.DriveApiError):
            drive_api.call(['files', 'get'], drive_api.media_request('x'), output=target, runner=failing)
        self.assertFalse(target.exists())
        with self.assertRaisesRegex(drive_api.DriveApiError, 'without the downloaded file'):
            drive_api.call(['files', 'get'], drive_api.media_request('x'), output=target,
                           runner=lambda args, **kw: SimpleNamespace(returncode=0, stdout=b'{}', stderr=b''))
        self.assertFalse(target.exists())

    def test_failed_call_is_an_error_never_an_empty_result(self):
        def runner(args, **kw):
            return SimpleNamespace(returncode=1, stdout=json.dumps({'error': {'code': 404}}).encode(), stderr=b'')
        with self.assertRaises(drive_api.DriveApiError) as caught:
            drive_api.call(['files', 'get'], drive_api.get_request('x'), runner=runner)
        self.assertEqual(caught.exception.status, 404)


if __name__ == '__main__':
    unittest.main()

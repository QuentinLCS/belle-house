import copy
import hashlib
import json
import sys
import tempfile
import unittest
from datetime import date, datetime, timedelta
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
from read_schedule import expand_multi_perfume_jobs, fingerprint
from production_scope import REVISION, effective_production, require_new_production

FRIDAY = '2026-10-16-evening'
SLUGS = ('louis-vuitton-afternoon-swim', 'nishane-ani', 'dior-sakura', 'hermes-ambre-narguile')
NAMES = ('Louis Vuitton Afternoon Swim (100 ml)', 'Nishane ANI (100 ml)', 'Dior Sakura (100 ml)',
         'Hermès Ambre Narguilé (100 ml)')
CHILDREN = [FRIDAY + '--' + slug for slug in SLUGS]
# Quentin's latest row-86 exception: one directly generated cohesive photograph, kept separate from
# the historical seasonal-combined-r1 collage (FRIDAY##seasonal-graphic), which stays history.
DRAFT = FRIDAY + '##seasonal-generated-draft-r2'
ROUTE = 'root-managed-generated-master-format-exports-r2'
MASTER = {'path': 'outputs/next-week-20261009/seasonal-generated-draft-r4/master.png',  # the approved master config pins
          'sha256': '2ed1cdcd28e7d62544ab12f34054c99883dd89ed1d6fddc5a98551ea0de29964'}


def row(job_id, source_row, product, **extra):
    raw = {'Product / Topic': product, 'Post Slot': job_id[11:].title()}
    return {'id': job_id, 'source_row': source_row, 'date': job_id[:10], 'slot': job_id[11:],
            'product': product, 'source': raw, 'brief_revision': fingerprint(raw), 'issues': [],
            'drive_route': None, **extra}


def week_queue():
    """17 ordinary rows plus row 86's four-perfume Friday evening: 21 expanded jobs."""
    days = [(date(2026, 10, 12) + timedelta(days=d)).isoformat() for d in range(7)]
    slots = [f'{d}-{s}' for d in days for s in ('morning', 'midday', 'evening') if f'{d}-{s}' != FRIDAY]
    plain = [row(job_id, 10 + i, f'Perfume {i}') for i, job_id in enumerate(slots[:17])]
    parent = row(FRIDAY, 86, 'LV Afternoon Swim, Nishane Ani, Dior Sakura, Hermès Ambre Narguilé',
                 source_assignment={'source_row': 86, 'raw_assignment': 'Quentin'})
    cfg = {'product_selections': {FRIDAY: {'source_revision': parent['brief_revision'], 'products': [
        {'slug': slug, 'product': name, 'product_type': 'perfume'} for slug, name in zip(SLUGS, NAMES)]}}}
    return expand_multi_perfume_jobs({'jobs': plain + [parent]}, cfg), cfg, parent


def exception(parent, **changes):
    entry = {'kind': 'one_cohesive_master', 'status': 'approved',
             'authorization': 'Quentin 2026-10-09: one generated photograph showing all four perfumes',
             'source_row': 86, 'brief_revision': parent['brief_revision'],
             'depicted_job_ids': [CHILDREN[2], CHILDREN[0], CHILDREN[3], CHILDREN[1]],
             'draft_job': DRAFT, 'route': ROUTE, 'existing_master': dict(MASTER)}
    entry.update(changes)
    return {'production_scope': {'revision': REVISION, 'exceptions': {FRIDAY: entry}, 'primaries': {}}}


def ids(entries, key='id'):
    return {entry[key] for entry in entries}


class ProjectionTests(unittest.TestCase):
    def setUp(self):
        self.queue, self.cfg, self.parent = week_queue()

    def test_friday_exception_is_one_draft_beside_seventeen_ordinary_jobs(self):
        self.assertEqual(len(self.queue['jobs']), 21)
        before = copy.deepcopy(self.queue)
        scope = effective_production(self.queue, {**self.cfg, **exception(self.parent)})
        self.assertEqual(self.queue, before)
        self.assertEqual(len(scope['ordinary']), 17)
        self.assertFalse(set(CHILDREN) & ids(scope['ordinary']))
        [draft] = scope['exception_drafts']
        self.assertEqual((draft['id'], draft['source_row'], draft['scope']['masters']), (DRAFT, 86, 1))
        self.assertEqual((draft['kind'], draft['route'], draft['existing_master']), ('single_master_draft', ROUTE, MASTER))
        self.assertEqual(draft['scope']['derivatives'], 'format_exports_only')
        self.assertEqual(set(draft['scope']['excluded']),
                         {'five_photo_family', 'scent_cards', 'celebrity', 'video', 'story'})
        self.assertEqual(draft['status'], 'master_exists_format_exports_only')
        self.assertEqual({h['job']: h['reason'] for h in scope['held']},
                         dict.fromkeys(CHILDREN, 'exception_member_single_master_only'))
        group = next(g for g in self.queue['groups'] if g['id'] == FRIDAY)
        self.assertEqual((group['status'], group['child_job_ids']), ('expanded', CHILDREN))

    def test_default_cap_holds_all_perfumes_instead_of_choosing_the_first(self):
        scope = effective_production(self.queue, self.cfg)
        self.assertEqual(len(scope['ordinary']), 17)
        self.assertEqual(scope['exception_drafts'], [])
        self.assertEqual({h['job']: h['reason'] for h in scope['held']},
                         dict.fromkeys(CHILDREN, 'ambiguous_primary_perfume'))
        [notice] = scope['notices']
        self.assertEqual((notice['severity'], notice['channel'], notice['date']), ('hold', 'root_report', '2026-10-16'))

    def test_bound_primary_proceeds_and_siblings_are_reported(self):
        primary = {'status': 'approved', 'authorization': 'Quentin chose Nishane', 'source_row': 86,
                   'brief_revision': self.parent['brief_revision'], 'job': CHILDREN[1]}
        scope = effective_production(self.queue, {**self.cfg, 'production_scope': {'primaries': {FRIDAY: primary}}})
        self.assertEqual(len(scope['ordinary']), 18)
        self.assertIn(CHILDREN[1], ids(scope['ordinary']))
        self.assertEqual({h['job']: h['reason'] for h in scope['held']},
                         dict.fromkeys(set(CHILDREN) - {CHILDREN[1]}, 'excess_perfume_in_slot'))
        for stale in (dict(brief_revision='0' * 64), dict(source_row=87), dict(job=FRIDAY + '--other')):
            with self.subTest(stale=stale):
                scope = effective_production(self.queue, {**self.cfg, 'production_scope': {'primaries': {FRIDAY: {**primary, **stale}}}})
                self.assertEqual(len(scope['ordinary']), 17)
                self.assertEqual({h['reason'] for h in scope['held']}, {'primary_binding_mismatch'})

    def test_stale_or_guessed_exception_bindings_hold_the_slot(self):
        for change in (dict(brief_revision='0' * 64), dict(source_row=87), dict(depicted_job_ids=CHILDREN[:3]),
                       dict(status='proposed'), dict(authorization=' '), dict(kind='five_photo_family'),
                       dict(draft_job=FRIDAY + '##../x'), dict(draft_job=CHILDREN[0]),
                       dict(existing_master={'path': '/abs.png', 'sha256': '0' * 64})):
            with self.subTest(change=change):
                scope = effective_production(self.queue, {**self.cfg, **exception(self.parent, **change)})
                self.assertEqual(scope['exception_drafts'], [])
                self.assertEqual(len(scope['ordinary']), 17)
                self.assertEqual({h['reason'] for h in scope['held']}, {'exception_binding_mismatch'})

    def test_bags_stay_ordinary_unresolved_and_exception_neighbours_hold(self):
        parent = row('2026-10-13-midday', 40, 'Perfume A, Bag B, Perfume C')
        products = [{'slug': 'perfume-a', 'product': 'Perfume A', 'product_type': 'perfume'},
                    {'slug': 'bag-b', 'product': 'Bag B', 'product_type': 'handbag'}]
        cfg = {'product_selections': {parent['id']: {'source_revision': parent['brief_revision'], 'products': products}}}
        a, b, c = (parent['id'] + '--' + slug for slug in ('perfume-a', 'bag-b', 'perfume-c'))

        def project(extra=None):
            return effective_production(expand_multi_perfume_jobs({'jobs': [parent]}, cfg), {**cfg, **(extra or {})})

        self.assertEqual(ids(project()['ordinary']), {a, b})
        products.append({'slug': 'perfume-c', 'product': 'Perfume C', 'product_type': 'unresolved'})
        scope = project()
        self.assertEqual(ids(scope['ordinary']), set())
        self.assertEqual({h['job']: h['reason'] for h in scope['held']},
                         dict.fromkeys((a, b, c), 'product_type_unresolved'))
        products[2]['product_type'] = 'perfume'
        self.assertEqual(ids(project()['ordinary']), {b})
        binding = {'kind': 'one_cohesive_master', 'status': 'approved', 'authorization': 'Quentin pair brief',
                   'source_row': 40, 'brief_revision': parent['brief_revision'],
                   'depicted_job_ids': [a, c], 'draft_job': parent['id'] + '##pair'}
        scope = project({'production_scope': {'exceptions': {parent['id']: binding}}})
        self.assertEqual(scope['ordinary'], [])
        self.assertEqual(scope['exception_drafts'], [])
        self.assertEqual({h['job']: h['reason'] for h in scope['held']},
                         {a: 'exception_member_single_master_only', c: 'exception_member_single_master_only',
                          b: 'same_slot_ambiguous_with_exception'})

    def test_exclusions_are_not_counted_and_empty_slots_are_never_filled(self):
        simon = row('2026-10-19-morning', 90, 'Simon row', source_assignment={'raw_assignment': ' Simon '})
        footage = row('2026-10-19-midday', 91, 'Footage row')
        single = row('2026-10-19-evening', 92, 'Single perfume')
        queue = {'jobs': [simon, footage, single], 'skipped_production_modes': [
            {'source_row': 91, 'reason': 'explicit_user_instruction_generations_only_skip_real_original_footage'}]}
        _, _, parent = week_queue()
        binding = exception(parent)['production_scope']['exceptions'][FRIDAY]
        scope = effective_production(queue, {'production_scope': {'exceptions': {
            single['id']: binding, '2026-10-20-morning': binding}}})
        self.assertEqual(scope['ordinary'], [])
        self.assertEqual(scope['exception_drafts'], [])
        self.assertEqual(ids(scope['excluded'], 'job'), {simon['id'], footage['id']})
        self.assertEqual({h['job']: h['reason'] for h in scope['held']},
                         {single['id']: 'binding_requires_expanded_source_group'})
        self.assertEqual({n['reason'] for n in scope['notices']},
                         {'binding_requires_expanded_source_group', 'binding_without_source_row'})

    def test_historical_seasonal_group_validator_is_unchanged(self):
        import desktop_seasonal_graphic as seasonal
        group = copy.deepcopy(seasonal.group_for(self.queue))
        self.assertEqual(set(seasonal.MAPPING.values()), set(CHILDREN))
        effective_production(self.queue, self.cfg)
        effective_production(self.queue, {**self.cfg, **exception(self.parent)})
        self.assertEqual(seasonal.group_for(self.queue, expected=group), group)

    def test_one_perfume_per_actual_slot_across_records_and_groups(self):
        slot = '2026-10-13-morning'
        first = row(slot, 20, 'Perfume A')
        copied = {**row(slot, 21, 'Perfume B'), 'id': slot + '-copy'}
        bag = {**row(slot, 22, 'Bag C', product_type='handbag'), 'id': slot + '-bag'}
        simon = {**row(slot, 23, 'Perfume D', source_assignment={'raw_assignment': 'Simon'}),
                 'id': slot + '-simon'}
        # Simon and real-footage rows are excluded before counting.
        self.assertEqual(ids(effective_production({'jobs': [simon, first]}, {})['ordinary']), {first['id']})
        scope = effective_production({'jobs': [simon, first, copied, bag]}, {})
        self.assertEqual(ids(scope['ordinary']), {bag['id']})
        self.assertEqual({h['job']: h['reason'] for h in scope['held']},
                         dict.fromkeys((first['id'], copied['id']), 'duplicate_perfume_in_slot'))
        [notice] = scope['notices']
        self.assertEqual((notice['reason'], notice['job_ids']),
                         ('duplicate_perfume_in_slot', [first['id'], copied['id']]))
        stray = {**row(FRIDAY, 99, 'Stray perfume'), 'id': FRIDAY + '-stray'}
        jewel = {**row(FRIDAY, 98, 'Stray bracelet', product_type='jewelry'), 'id': FRIDAY + '-jewel'}
        queue = copy.deepcopy(self.queue)
        queue['jobs'] += [stray, jewel]
        scope = effective_production(queue, {**self.cfg, **exception(self.parent)})
        held = {h['job']: h['reason'] for h in scope['held']}
        self.assertEqual((scope['exception_drafts'], len(scope['ordinary'])), ([], 17))
        self.assertEqual((held[stray['id']], held[DRAFT], held[jewel['id']]),
                         ('duplicate_perfume_in_slot', 'duplicate_perfume_in_slot', 'same_slot_ambiguous_with_exception'))
        self.assertNotIn('exception_single_master_draft', {n['reason'] for n in scope['notices']})
        primary = {'status': 'approved', 'authorization': 'Quentin chose Nishane', 'source_row': 86,
                   'brief_revision': self.parent['brief_revision'], 'job': CHILDREN[1]}
        queue['jobs'].remove(jewel)
        scope = effective_production(queue, {**self.cfg, 'production_scope': {'primaries': {FRIDAY: primary}}})
        held = {h['job']: h['reason'] for h in scope['held']}
        self.assertEqual(len(scope['ordinary']), 17)
        self.assertEqual((held[CHILDREN[1]], held[stray['id']]), ('duplicate_perfume_in_slot',) * 2)

    def test_standalone_unresolved_type_is_held_not_ordinary(self):
        for kind in ('unresolved', None, 'candle'):
            with self.subTest(kind=kind):
                odd = row('2026-10-19-morning', 30, 'Mystery item', product_type=kind)
                scope = effective_production({'jobs': [odd]}, {})
                self.assertEqual(scope['ordinary'], [])
                self.assertEqual([(h['job'], h['reason']) for h in scope['held']],
                                 [(odd['id'], 'product_type_unresolved')])

    def test_row86_config_binds_the_generated_master_not_the_historical_collage(self):
        import desktop_seasonal_graphic as seasonal
        root = Path(__file__).resolve().parents[1]
        cfg = json.loads((root / 'config/workflow.json').read_text())
        entry = cfg['production_scope']['exceptions'][FRIDAY]
        self.assertEqual(cfg['production_scope']['primaries'], {})
        self.assertEqual((entry['kind'], entry['status'], entry['source_row']), ('one_cohesive_master', 'approved', 86))
        self.assertEqual(entry['brief_revision'], cfg['product_selections'][FRIDAY]['source_revision'])
        self.assertEqual(sorted(entry['depicted_job_ids']), sorted(CHILDREN))
        self.assertEqual((entry['draft_job'], entry['route'], entry['existing_master']), (DRAFT, ROUTE, MASTER))
        self.assertNotEqual(entry['draft_job'], seasonal.JOB)
        self.assertNotIn('seasonal-combined-r1', entry['existing_master']['path'])
        master = root / MASTER['path']
        if master.is_file():  # private output: check the pin wherever its bytes exist
            self.assertEqual(hashlib.sha256(master.read_bytes()).hexdigest(), MASTER['sha256'])


class GateTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        queue, cfg, parent = week_queue()
        (self.root / 'config').mkdir()
        (self.root / 'data').mkdir()
        # AGENTS r128: ordinary admission re-reads the live row, so the ordinary job comes from a real
        # workbook row assigned exactly to Quentin; only the Drive-mount path lookup is redirected.
        import openpyxl
        import desktop_delivery
        from read_schedule import read_schedule
        cfg = {**cfg, 'source_tab': 'Posting Schedule Sep+Oct 26', 'source_file_id': 'workbook-file-id',
               'product_mappings': {}, 'folder_routes': {}, 'formats_approved': True}
        source = self.root / 'source.xlsx'
        book = openpyxl.Workbook()
        sheet = book.active
        sheet.title = cfg['source_tab']
        for c, value in enumerate(['Date', 'Day', 'Post Slot', 'Graphic Task ', 'Product / Topic', 'Content Type',
                                   'Marketer Action', 'Graphic Designer Task', 'Boost?', 'Post Time',
                                   'Primary Goal', 'Status'], 1):
            sheet.cell(4, c, value)
        for c, value in enumerate([datetime(2026, 10, 12), 'Monday', 'Morning', 'Quentin', 'Perfume 0',
                                   'New perfume', 'Publish.', 'Create.', 'NO', '9:00 AM', 'Awareness', 'Planned'], 1):
            sheet.cell(10, c, value)
        book.save(source)
        book.close()
        live = read_schedule(source, cfg, posting_dates={'2026-10-12'}, excluded_graphic_tasks={'Simon'},
                             excluded_production_modes={'real_original_footage'}, required_graphic_task='Quentin')
        self.assertEqual(queue['jobs'][0]['id'], live['jobs'][0]['id'])
        queue['jobs'][0] = live['jobs'][0]
        paths = patch.object(desktop_delivery, 'config_paths', lambda _cfg: (self.root, source))
        paths.start()
        self.addCleanup(paths.stop)
        (self.root / 'config/workflow.json').write_text(json.dumps(
            {**cfg, **exception(parent), 'paid_generation_enabled': True}))
        (self.root / 'data/queue.json').write_text(json.dumps(queue))
        self.ordinary = queue['jobs'][0]['id']

    def files(self):
        return sorted(str(p.relative_to(self.root)) for p in self.root.rglob('*'))

    def test_gate_admits_only_ordinary_jobs(self):
        self.assertEqual(require_new_production(self.root, self.ordinary, purpose='test')['status'], 'ordinary')
        for job in (CHILDREN[0], DRAFT, FRIDAY + '##seasonal-graphic', FRIDAY, '2026-10-20-morning', None):
            with self.subTest(job=job), self.assertRaisesRegex(ValueError, 'AGENTS r110'):
                require_new_production(self.root, job, purpose='test')

    def test_image_prepare_refuses_exception_member_before_any_write(self):
        import image_request
        contract = self.root / 'contract.json'
        contract.write_text(json.dumps({'job': CHILDREN[0], 'role': 'studio'}))
        before = self.files()
        with patch('photo_set.require_next_run_contract', side_effect=AssertionError('r110 gate runs first')):
            with self.assertRaisesRegex(ValueError, 'exception_member_single_master_only'):
                image_request._prepare(contract, root=self.root)
        self.assertEqual(self.files(), before)

    def preflight_request(self, job, role):
        """A prepared request record and perfume contract; later readiness stages are isolated."""
        rid = f'img-{role}-{job}'
        request = self.root / 'requests' / rid / 'request.json'
        request.parent.mkdir(parents=True)
        request.write_text('{}')
        return request, ({'request_id': rid, 'job': job, 'role': role, 'model_inputs': [],
                          'contract': {'path': 'contract.json'}},
                         {'job': job, 'role': role, 'product_type': 'perfume'})

    def test_unbound_preflight_holds_every_role_and_only_verified_chains_replay(self):
        import image_request
        for stage in (patch('generation_framing.validate'), patch('drive_reference_review.validate'),
                      patch('photo_set.require_next_run_contract'),
                      patch.object(image_request, 'validate_new_direct_profile')):
            stage.start()
            self.addCleanup(stage.stop)
        for job, role in ((CHILDREN[0], 'hero'), (CHILDREN[1], 'studio')):
            request, record = self.preflight_request(job, role)
            studio = role == 'studio'
            with self.subTest(role=role), patch.object(image_request, 'verify_request', return_value=record), \
                    patch('studio_set.require_unbound', side_effect=AssertionError('r110 gate runs first')):
                with self.assertRaisesRegex(ValueError, 'AGENTS r110.*exception_member_single_master_only'):
                    image_request.preflight(request, root=self.root)
                # A binding file alone is not authenticated prior execution.
                (request.parent / 'binding.json').write_text('{}')
                with patch.object(image_request, 'verify_chain', side_effect=ValueError('fixture chain')), \
                        self.assertRaisesRegex(ValueError, 'Invalid binding' if studio else 'AGENTS r110'):
                    image_request.preflight(request, root=self.root)
                other = {'request_id': 'img-other', 'request_sha256': image_request.sha(request)}
                with patch.object(image_request, 'verify_chain', return_value=other), \
                        self.assertRaisesRegex(ValueError, 'does not belong' if studio else 'AGENTS r110'):
                    image_request.preflight(request, root=self.root)
                bound = {'request_id': record[0]['request_id'], 'request_sha256': image_request.sha(request)}
                with patch.object(image_request, 'verify_chain', return_value=bound), \
                        patch('production_scope.require_new_production',
                              side_effect=AssertionError('verified bound history is not new production')):
                    self.assertEqual(image_request.preflight(request, root=self.root)['status'], 'ready')
        # Ordinary unbound work still reaches readiness.
        request, record = self.preflight_request(self.ordinary, 'hero')
        with patch.object(image_request, 'verify_request', return_value=record):
            self.assertEqual(image_request.preflight(request, root=self.root)['status'], 'ready')

    def test_video_submit_refuses_exception_member_before_guide_usage_or_budget(self):
        import seedance
        plan = self.root / 'video/plan.json'
        plan.parent.mkdir()
        plan.write_text(json.dumps({'job_id': CHILDREN[2]}))
        before = self.files()
        with patch('seedance.api', side_effect=AssertionError('no POST')), \
                patch('seedance.reserve', side_effect=AssertionError('no budget')):
            with self.assertRaisesRegex(ValueError, 'AGENTS r110'):
                seedance.submit(plan, 'auto-' + CHILDREN[2], self.root, self.root / 'video.sqlite3')
        self.assertEqual(self.files(), before)

    def test_missing_or_unreadable_queue_refuses_all_new_production(self):
        queue = self.root / 'data/queue.json'
        queue.unlink()
        for text in (None, '{', '[]', '{"jobs": {}}'):
            if text is not None:
                queue.write_text(text)
            for job in (self.ordinary, CHILDREN[0], FRIDAY):
                with self.subTest(text=text, job=job), self.assertRaisesRegex(ValueError, 'no current queue evidence'):
                    require_new_production(self.root, job, purpose='test')

    def test_day_plan_admits_only_ordinary_work_and_preserves_history(self):
        from planning import build_new_day_plan
        queue, cfg, parent = week_queue()
        scope = effective_production(queue, {**cfg, **exception(parent)})
        jobs = {'2026-10-16-morning': {'product_type': 'perfume'}, CHILDREN[0]: {'product_type': 'perfume'},
                CHILDREN[1]: {'product': 'Delivered history'}, DRAFT: {}, '2026-10-16-unknown': {}}
        args = dict(as_of=date(2026, 10, 9), scope=scope)
        plan = build_new_day_plan(date(2026, 10, 16), jobs, existing_job_ids=(CHILDREN[1],), **args)
        self.assertEqual(set(plan['jobs']), {'2026-10-16-morning', CHILDREN[1]})
        self.assertEqual(plan['jobs'][CHILDREN[1]], jobs[CHILDREN[1]])
        self.assertIn('annual_campaign', plan['jobs']['2026-10-16-morning'])
        self.assertEqual(plan['production_scope']['history_only'], [CHILDREN[1]])
        self.assertEqual(plan['production_scope']['held_jobs'], {
            CHILDREN[0]: 'exception_member_single_master_only', DRAFT: 'exception_draft_uses_root_managed_route',
            '2026-10-16-unknown': 'not_in_effective_production_scope'})
        self.assertEqual([d['id'] for d in plan['production_scope']['exception_drafts']], [DRAFT])
        for video in (CHILDREN[0], DRAFT):
            with self.subTest(video=video), self.assertRaisesRegex(ValueError, 'no new video'):
                build_new_day_plan(date(2026, 10, 16), jobs, video_job=video, **args)
        with self.assertRaisesRegex(ValueError, 'scope is required'):
            build_new_day_plan(date(2026, 10, 16), jobs, as_of=date(2026, 10, 9), scope=None)


if __name__ == '__main__':
    unittest.main()

"""AGENTS r145: compact-r2 label wording and the bounded label-repair route of a source carousel member.

Shares the throwaway-root fixture of test_source_carousel; no model, provider, network or Drive call happens.
"""
import json
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_source_carousel as base  # fixture module; only Env and helpers are used below

import source_carousel as sc

JOB = base.JOB
R1_TAIL = 'Last: guide only. Add no guide lines, other products, packaging, brands, text, letters, numbers, logos.'
R2_TAIL = ("Last: guide only. Add no guide lines, other products, packaging or added brands/text; keep each bottle's "
           'own printed logo, name, numbers.')


class LabelRepairTests(base.Env):
    def compact(self, profile=sc.COMPACT_PROFILE):
        self.rebind(prompt_profile=profile)
        self.first = self.prepare('vampire', out_dir=self.root / 'outputs/compact')
        self.register({'vampire': 'completed'}, request_ids={'vampire': self.first['request_id']})

    def authority(self, rid, name='authority.json', **change):
        body = {'revision': 'explicit-additional-generation-r1', 'job': JOB, 'role': sc.scene_role(self.index('vampire')),
                'explicit_user_request': True, 'additional_attempts': 1, 'request_id': rid,
                'authorization_basis': 'User asked to fix the generated bottles that lost their labels.', **change}
        p = self.root / 'data/state/authorizations' / name
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(json.dumps(body))
        return {'path': str(p.relative_to(self.root)), 'sha256': sc.sha_file(p)}

    def repair(self, authority=None, **changes):
        return self.prepare('vampire', out_dir=self.root / 'outputs/compact', label_repair={'authority': authority},
                            **changes)

    def test_compact_r1_bytes_unchanged_and_r2_scopes_the_ban_to_added_text(self):
        self.compact()
        r1 = sc.read_request(self.first['path'])[1]['prompt']
        self.assertTrue(r1.endswith(R1_TAIL))
        self.assertIn('keep exact shape, cap, colours, label.', r1)
        cd = __import__('production_scope').require_carousel(self.root, JOB, purpose='test')
        member = sc.member_of(cd['binding'], 'vampire')
        inputs = sc.read_request(self.first['path'])[1]['inputs']
        repaired = sc.compile_prompt(cd['binding'], member, inputs, label_repair=True)
        self.assertEqual(repaired, r1[:-len(R1_TAIL)] + R2_TAIL)
        self.assertNotIn('letters, numbers', repaired)
        self.rebind(prompt_profile=sc.COMPACT_LABEL_PROFILE)
        cd = __import__('production_scope').require_carousel(self.root, JOB, purpose='test')
        self.assertEqual(sc.compile_prompt(cd['binding'], member, inputs), repaired)
        r2 = self.prepare('vampire', out_dir=self.root / 'outputs/compact-r2')
        body = sc.read_request(r2['path'])[1]
        self.assertEqual(body['prompt_profile'], sc.COMPACT_LABEL_PROFILE)
        self.assertNotIn(sc.LABEL_REPAIR_KEY, body)

    def test_repair_id_excludes_its_authority_and_prepares_beside_the_first_try(self):
        self.compact()
        folder = self.root / 'outputs/compact/vampire'
        before = sorted(folder.iterdir())
        probe = self.repair()
        self.assertFalse(probe['written'])
        self.assertEqual(sorted(folder.iterdir()), before)
        self.assertNotEqual(probe['request_id'], self.first['request_id'])
        written = self.repair(self.authority(probe['request_id']))
        self.assertEqual(written['request_id'], probe['request_id'])
        request_id, body = sc.read_request(written['path'])
        self.assertEqual(request_id, probe['request_id'])
        self.assertEqual(body[sc.LABEL_REPAIR_KEY], sc.LABEL_REPAIR)
        self.assertEqual(body['additional_generation_request_identity'], 'authority-excluded-request-id-r1')
        self.assertTrue(body['prompt'].endswith(R2_TAIL))
        self.assertIs(body['automatic_retry'], False)
        # idempotent; the first try stays byte-identical beside it
        self.assertEqual(self.repair(self.authority(probe['request_id'])), written)
        self.assertEqual(sc.read_request(self.first['path'])[0], self.first['request_id'])
        # one repair per member: another authority (or other inputs) for the same member refuses
        with self.assertRaisesRegex(ValueError, 'bytes changed'):
            self.repair(self.authority(probe['request_id'], name='other.json', authorization_basis='Another reason here.'))
        # an ordinary first-try preparation never runs beside it
        with self.assertRaisesRegex(ValueError, 'already prepared'):
            self.prepare('vampire', out_dir=self.root / 'outputs/compact')

    def test_authority_must_name_this_exact_request_job_and_role(self):
        self.compact()
        probe = self.repair()
        for name, change in (('other id', {'request_id': '0' * 64}), ('other role', {'role': 'carousel-scene-09'}),
                             ('not explicit', {'explicit_user_request': False}), ('two attempts', {'additional_attempts': 2}),
                             ('other revision', {'revision': 'identity-gate-regeneration-r1'})):
            with self.subTest(name), self.assertRaises(ValueError):
                self.repair(self.authority(probe['request_id'], name=name.replace(' ', '-') + '.json', **change))
        self.assertEqual(sorted(p.name for p in (self.root / 'outputs/compact/vampire').glob('request-*')),
                         ['request-' + self.first['request_id'] + '.json'])

    def test_dispatch_needs_the_registered_unattempted_row_and_never_replays(self):
        self.compact()
        probe = self.repair()
        pin = self.authority(probe['request_id'])
        written = self.repair(pin)
        role = sc.scene_role(self.index('vampire'))
        registry = self.root / 'data/state/first-try-generation-attempts.json'

        def rows(*extra):
            registry.write_text(json.dumps({'revision': 'first-try-generation-attempts-r1', 'attempts': [
                {'job': JOB, 'role': role, 'request_id': self.first['request_id'], 'status': 'completed'}, *extra]}))
        rows()
        with self.assertRaisesRegex(ValueError, 'Root must register'):
            sc.preflight_dispatch(self.root, written['path'])
        rows({'job': JOB, 'role': role, 'request_id': probe['request_id'], 'status': 'authorized'})
        with self.assertRaisesRegex(ValueError, 'pin exactly this request'):
            sc.preflight_dispatch(self.root, written['path'])
        rows({'job': JOB, 'role': role, 'request_id': probe['request_id'], 'status': 'authorized', 'authority': pin})
        self.assertEqual(sc.preflight_dispatch(self.root, written['path'])['request_id'], probe['request_id'])
        for status in ('attempted', 'uncertain', 'completed'):
            with self.subTest(status):
                rows({'job': JOB, 'role': role, 'request_id': probe['request_id'], 'status': status, 'authority': pin})
                with self.assertRaises(ValueError):
                    sc.preflight_dispatch(self.root, written['path'])
        # the executed repair binds and replays through the ordinary chain verification
        master = self.root / 'outputs/compact/vampire/master.png'
        base.Image.new('RGB', (1024, 1280), (10, 10, 10)).save(master)
        chain = sc.bind(self.root, written['path'], master, attestation='Worker sent exactly this request once.')
        verified = sc.verify_chain(chain, root=self.root, expected_master_sha256=sc.sha_file(master))
        self.assertEqual(verified['request_id'], probe['request_id'])

    def test_tampering_and_unsupported_members_refuse(self):
        self.compact()
        probe = self.repair()
        pin = self.authority(probe['request_id'])
        written = self.repair(pin)
        role = sc.scene_role(self.index('vampire'))
        (self.root / 'data/state/first-try-generation-attempts.json').write_text(json.dumps(
            {'revision': 'first-try-generation-attempts-r1', 'attempts': [
                {'job': JOB, 'role': role, 'request_id': self.first['request_id'], 'status': 'completed'},
                {'job': JOB, 'role': role, 'request_id': probe['request_id'], 'status': 'authorized',
                 'authority': pin}]}))
        original = Path(written['path']).read_bytes()
        self.assertEqual(sc.preflight_dispatch(self.root, written['path'])['request_id'], probe['request_id'])

        def tampered(change):
            edited = json.loads(original)
            change(edited['body'])
            Path(written['path']).write_bytes(sc.canonical(edited))
            with self.assertRaises(ValueError):
                sc.preflight_dispatch(self.root, written['path'])
        # an authority naming another request (the id excludes the pin, so only the authority's content can differ)
        tampered(lambda b: b.update({sc.AUTHORITY_KEY: self.authority('1' * 64, name='swap.json')}))
        # another equally valid authority for this same id: the registered row pins the adopted one
        swap = self.authority(probe['request_id'], name='valid-swap.json', authorization_basis='Same id, other file.')
        edited = json.loads(original)
        edited['body'][sc.AUTHORITY_KEY] = swap
        Path(written['path']).write_bytes(sc.canonical(edited))
        with self.assertRaisesRegex(ValueError, 'pin exactly this request'):
            sc.preflight_dispatch(self.root, written['path'])
        tampered(lambda b: b.pop(sc.AUTHORITY_KEY))
        tampered(lambda b: b.pop(sc.LABEL_REPAIR_KEY))
        tampered(lambda b: b.pop('additional_generation_request_identity'))
        tampered(lambda b: b.update(prompt=b['prompt'].replace("keep each bottle's own printed", 'add no')))
        Path(written['path']).write_bytes(original)
        self.assertEqual(sc.preflight_dispatch(self.root, written['path'])['request_id'], probe['request_id'])
        with self.assertRaisesRegex(ValueError, 'compact persona or section'):
            self.prepare('cover', out_dir=self.root / 'outputs/compact', label_repair={'authority': None})
        with self.assertRaisesRegex(ValueError, 'authority: pin or null'):
            self.prepare('vampire', out_dir=self.root / 'outputs/shape', label_repair={'authority': 'x'})
        self.binding.pop('prompt_profile')
        self.rebind()
        with self.assertRaisesRegex(ValueError, 'compact persona or section'):
            self.prepare('vampire', out_dir=self.root / 'outputs/unmarked', label_repair={'authority': None})


if __name__ == '__main__':
    unittest.main()

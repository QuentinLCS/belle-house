"""reusable_inputs.declared_only_within: a cleanup keeps declarations it would otherwise delete with their declarer."""
import json, os, sys, tempfile, unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import reusable_inputs


class OutsideDeclarationTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(); self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        for rel in ('outputs/A/spec.json', 'outputs/D/spec.json', 'outputs/A/inside.png', 'outputs/B/art.png', 'outputs/C/shared.png'):
            (self.root / rel).parent.mkdir(parents=True, exist_ok=True); (self.root / rel).write_bytes(rel.encode())
        p = lambda rel: os.path.normpath(str(self.root / rel))
        by = lambda *specs: [{'source': p(s), 'field': 'notes_spec'} for s in specs]
        self.declared = {
            p('outputs/B/art.png'): {'sha256': {reusable_inputs._sha(p('outputs/B/art.png'))}, 'declared_by': by('outputs/A/spec.json')},
            p('outputs/C/shared.png'): {'sha256': set(), 'declared_by': by('outputs/A/spec.json', 'outputs/D/spec.json')},
            p('outputs/A/inside.png'): {'sha256': set(), 'declared_by': by('outputs/A/spec.json')},
        }

    def test_only_outside_inputs_declared_solely_from_the_deleted_roots(self):
        out = reusable_inputs.declared_only_within(self.root, ['outputs/A'], self.declared)
        self.assertEqual(sorted(out), ['outputs/B/art.png'])  # C keeps D's declaration; A's own files are protected_within's job
        self.assertEqual(out['outputs/B/art.png']['sha256'], reusable_inputs._sha(str(self.root / 'outputs/B/art.png')))

    def test_recorded_declaration_survives_the_deletion(self):
        out = reusable_inputs.declared_only_within(self.root, ['outputs/A'], self.declared)
        archives = self.root / 'data/state/output-archives'; archives.mkdir(parents=True)
        (archives / 'cleanup-A.json').write_text(json.dumps({'retained_library_inputs': list(out.values())}))
        for f in (self.root / 'outputs/A').iterdir():
            f.unlink()
        durable = {}
        reusable_inputs._durable(durable, str(self.root))
        self.assertIn(os.path.normpath(str(self.root / 'outputs/B/art.png')), durable)


if __name__ == '__main__':
    unittest.main()

import sys,tempfile,unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
from scene_proof_cache import proof_session,verified_replay,fresh_sha

class NativeReplayCacheTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup);self.root=Path(self.temp.name)
        self.files=[]
        for name in ('source','scene','icon','logo','notes','spec','receipt','output','helper','config'):
            path=self.root/name;path.write_text(name);self.files.append(path)
        self.calls=0
    def deps(self):return {str(p):fresh_sha(p) for p in self.files}
    def replay(self):self.calls+=1;return {'exact_replay':True,'nested':[1]}
    def call(self,context=None):return verified_replay(context or {'variant':'studio'},self.deps,self.replay)
    def test_only_inside_session_and_success_isolated(self):
        self.call();self.call();self.assertEqual(self.calls,2)
        with proof_session('live'):
            result=self.call();result['nested'].append(2);self.assertEqual(self.call()['nested'],[1]);self.assertEqual(self.calls,3)
        with proof_session('live'):self.call()
        self.assertEqual(self.calls,4)
    def test_every_dependency_and_context_freshly_invalidates(self):
        with proof_session('live'):
            self.call();self.call();self.assertEqual(self.calls,1)
            for i,path in enumerate(self.files):
                path.write_text(path.name+' changed');self.call();self.call();self.assertEqual(self.calls,i+2)
            self.call({'variant':'context'});self.assertEqual(self.calls,12)
    def test_unknown_dependencies_and_failed_proof_never_cached(self):
        def unknown():raise ValueError('Unknown schema')
        with proof_session('live'):
            verified_replay({},unknown,self.replay);verified_replay({},unknown,self.replay)
            self.assertEqual(self.calls,2)
            def fail():self.calls+=1;raise ValueError('Source reconstruction failed')
            for _ in range(2):
                with self.assertRaises(ValueError):verified_replay({},self.deps,fail)
            self.assertEqual(self.calls,4)
    def test_change_during_native_proof_prevents_storage(self):
        def mutating():
            result=self.replay();self.files[0].write_text(str(self.calls));return result
        with proof_session('live'):
            verified_replay({},self.deps,mutating);verified_replay({},self.deps,mutating)
        self.assertEqual(self.calls,2)

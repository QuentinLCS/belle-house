"""Attended retained delivery proof reuse ends with each locked command."""
from contextlib import contextmanager
import json
from pathlib import Path
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
import desktop_delivery as desktop
import desktop_retained_final_replacements as retained
import scene_proof_cache as cache


class RetainedCommandSessionTests(unittest.TestCase):
 def test_dry_and_write_commands_have_fresh_sessions_and_exception_clears_them(self):
  with tempfile.TemporaryDirectory() as temporary:
   root=Path(temporary);(root/'data/state').mkdir(parents=True)
   request=root/'request.json';request.write_text('{}')
   @contextmanager
   def connect():yield None
   cfg={'actual':'policy'};store=SimpleNamespace(root=root,connect=connect,inputs=lambda:({},cfg))
   states=[];calls=[]
   def checked(*args,**kwargs):
    state=cache._active.get();self.assertIsNotNone(state)
    self.assertEqual(state['namespace'],desktop.dd.digest(cfg));states.append(state)
    for _ in range(2):cache.verified_replay({},lambda:{'native':'bytes'},lambda:calls.append(1) or {'exact':True})
    return {'status':'validated'}
   with patch('dashboard.Store',return_value=store),patch.object(desktop,'init'),patch.object(desktop,'save_status'),patch.object(desktop,'rotate_log'),patch('builtins.print'):
    for dry in (True,False):
     argv=['worker','replace-retained','--request',str(request)]+(['--dry-run'] if dry else [])
     target='validate_request' if dry else 'run'
     with patch.object(sys,'argv',argv),patch.object(retained,target,side_effect=checked):desktop.main()
     self.assertIsNone(cache._active.get());self.assertFalse(states[-1]['entries'])
    self.assertEqual(len(calls),2);self.assertIsNot(states[0],states[1])
    def failing(*args,**kwargs):checked();raise ValueError('authority drift')
    with patch.object(sys,'argv',['worker','replace-retained','--request',str(request),'--dry-run']),patch.object(retained,'validate_request',side_effect=failing),patch('traceback.print_exc'):desktop.main()
    self.assertIsNone(cache._active.get());self.assertFalse(states[-1]['entries'])


if __name__=='__main__':unittest.main()

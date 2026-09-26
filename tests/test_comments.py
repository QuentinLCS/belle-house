import importlib.util
from pathlib import Path
import unittest
spec=importlib.util.spec_from_file_location('comments',Path(__file__).resolve().parents[1]/'scripts/comment_policy.py')
m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m)
class CommentPolicyTests(unittest.TestCase):
 def test_duplicate_key_survives_whitespace_and_case(self):
  self.assertEqual(m.clarification_key('file','Gucci Flora ','Version'),m.clarification_key('file','gucci   flora','version'))
 def test_rejects_wrong_account_and_duplicate(self):
  self.assertFalse(m.can_send('work@example.com','personal@example.com',set(),'a',True))
  self.assertFalse(m.can_send('personal@example.com','personal@example.com',{'a'},'a',True))
  self.assertFalse(m.can_send('personal@example.com','personal@example.com',set(),'a',False))
  self.assertTrue(m.can_send('personal@example.com','personal@example.com',set(),'a',True))
 def test_short_stable_grounded_wording(self):
  key=m.clarification_key('file','Gucci Flora','version')
  result=m.comment_text('Gucci Flora','Posting Schedule!D34',key)
  self.assertEqual(result,m.comment_text('Gucci Flora','Posting Schedule!D34',key))
  self.assertTrue(result.startswith('Posting Schedule!D34 — '))
  self.assertLess(len(result),160)

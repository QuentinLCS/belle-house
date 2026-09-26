import sys
from pathlib import Path
import unittest
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import comment_policy as m

class CommentPolicyTests(unittest.TestCase):
    def test_one_weekly_key_independent_of_gap_list(self):
        self.assertEqual(m.weekly_key('file','2026-10-05'),'file:2026-10-05')
        with self.assertRaises(ValueError):
            m.weekly_key('file','2026-10-06')
    def test_groups_repeats_and_omits_known_questions(self):
        gaps=[{'product':p,'missing_field':'identity','cell':c} for p,c in
              [('Gucci Flora','D34'),('gucci   flora ','D62'),('Givenchy','D27')]]
        known={m.clarification_key('file','Givenchy','identity')}
        items=m.group_gaps('file',gaps,known)
        self.assertEqual(len(items),1)
        self.assertEqual(items[0]['cells'],['D34','D62'])
        self.assertEqual(m.batch_text(items).count('?'),1)
        self.assertIn('Gucci Flora (D34, D62)',m.batch_text(items))
        self.assertIsNone(m.batch_text([]))
    def test_wrong_account_duplicate_or_invisible_comments_block(self):
        args=['personal','personal',set(),'week',True,True,True,True]
        self.assertTrue(m.can_send(*args))
        for index,value in [(0,'business'),(2,{'week'}),(4,False),(5,False),(6,False),(7,False)]:
            changed=args.copy();changed[index]=value
            self.assertFalse(m.can_send(*changed))
    def test_free_wording_is_stable_without_another_model(self):
        items=m.group_gaps('file',[{'product':'MFK','missing_field':'identity','cell':'D56'}])
        opening='A quick name or bottle photo for this one would help, thanks!'
        self.assertEqual(m.batch_text(items,opening),m.batch_text(items,opening))
        self.assertTrue(m.batch_text(items,opening).startswith(opening))

    def test_cancelled_comments_are_disabled_by_default(self):
        self.assertFalse(m.can_send('personal','personal',set(),'week',True,True,True))

"""The CI runner's selection rules."""
import types
import unittest

import run_tests


def case(module):
    cls = type('Case', (unittest.TestCase,), {'test_it': lambda self: None, '__module__': module})
    return cls('test_it')


class SelectionTests(unittest.TestCase):
    def test_a_known_failing_class_is_skipped_however_it_is_imported(self):
        listed = {'test_product_details'}
        suite = unittest.TestSuite([case('test_product_details'), case('tests.test_product_details'), case('test_other')])
        self.assertEqual([type(t).__module__ for t in run_tests.select([suite], listed)], ['test_other'])

    def test_a_single_class_can_be_listed(self):
        def named(module, name):
            cls = type(name, (unittest.TestCase,), {'test_it': lambda self: None, '__module__': module})
            return cls('test_it')
        suite = unittest.TestSuite([named('test_a', 'Replay'), named('tests.test_a', 'Replay'), named('test_a', 'Root')])
        kept = run_tests.select([suite], {'test_a.Replay'})
        self.assertEqual([type(t).__name__ for t in kept], ['Root'])

    def test_a_renamed_class_entry_is_reported(self):
        tests = [case('test_a')]  # its class is Case
        self.assertEqual(run_tests.stale_classes(tests, {'test_a', 'test_a.Case', 'test_a.Gone'}), {'test_a.Gone'})

    def test_nested_suites_are_flattened(self):
        nested = unittest.TestSuite([unittest.TestSuite([case('test_a')]), case('tests.test_b')])
        self.assertEqual(len(run_tests.select([nested], set())), 2)

    def test_comments_and_blank_lines_are_ignored(self):
        self.assertEqual(run_tests.listed_modules('# note\n\ntest_a  # why\n test_b\n'), {'test_a', 'test_b'})


if __name__ == '__main__':
    unittest.main()

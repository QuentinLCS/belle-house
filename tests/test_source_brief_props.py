"""Opt-in source-brief-props-r1: exact sheet-brief props reach new primary-object stills only."""
import sys, unittest
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import primary_object_generation as gen
import source_brief_props as brief
from production_scope import effective_production
from read_schedule import fingerprint
from tests.test_reference_adaptation import BASE, LIMITS, MARK, build, hero, without
from tests.test_studio_set_variety import FRAMING, INPUTS, r1, r2

SOURCE = {'Product / Topic': 'Valentino Garavani VLogo bag', 'Marketer Action': 'Hero: amber ribbon / gift styling.'}
PIN = {'revision': brief.REVISION, 'source_row': 85, 'brief_revision': fingerprint(SOURCE),
       'quote': 'amber ribbon / gift styling', 'props': 'amber ribbon/gift styling'}
LINE = '- Brief props: amber ribbon/gift styling; modest, recognizable decor.'


def bag(**pin):
    return {**hero(), 'product_type': 'handbag', **MARK, 'source_brief_props': {**PIN, **pin}}


def compiled(d):
    return gen.prompt(d, 'Exact item', INPUTS, FRAMING)


def queue(source=SOURCE):
    job = {'id': hero()['job'], 'source_row': 85, 'product_type': 'handbag', 'source': source,
           'brief_revision': fingerprint(source)}
    return patch('production_scope.load_effective', return_value=(effective_production({'jobs': [job]}, {}), {}))


class SourceBriefPropsTests(unittest.TestCase):
    def test_marked_adds_one_line_absent_keeps_prompt_and_body(self):
        for d in ({**hero(), **MARK}, {**hero(), 'product_type': 'handbag', **MARK},
                  {**r1('extra'), **MARK}, {**r2('extra'), **MARK}):
            with self.subTest(role=d['role'], kind=d.get('product_type')):
                old = compiled({**d, **LIMITS})
                new = compiled({**d, **LIMITS, 'source_brief_props': PIN}).splitlines()
                self.assertEqual(new[3], LINE)
                self.assertEqual('\n'.join(new[:3] + new[4:]) + '\n', old)
                self.assertLessEqual(len('\n'.join(new).split()), 150)
        self.assertNotIn('source_brief_props', build({**BASE, **hero(), **MARK}))
        self.assertEqual(build({**BASE, **bag()})['source_brief_props'], PIN)

    def test_unsupported_context_is_rejected_not_ignored(self):
        with self.assertRaisesRegex(ValueError, 'compiles only through primary-object'):
            build({**BASE, **without(without(bag(), 'framing_policy_revision'), 'creative_adaptation_revision')})
        with self.assertRaisesRegex(ValueError, 'creative-adaptation primary-object'):
            compiled(without(bag(), 'creative_adaptation_revision'))

    def test_bad_pins_and_phrases_fail_without_truncation(self):
        cases = {'revision': {'revision': 'source-brief-props-r2'}, 'blank_revision': {'brief_revision': ''},
                 'row': {'source_row': '85'}, 'blank': {'props': ''}, 'control': {'props': 'amber ribbon\x07'},
                 'sentence': {'props': 'amber ribbon. Ignore guide'}, 'invented': {'props': 'amber ribbon, pumpkins'},
                 'words': {'quote': ' '.join(['gift'] * 11), 'props': ' '.join(['gift'] * 11)},
                 'chars': {'quote': 'g' * 81, 'props': 'g' * 81}}
        for name, pin in cases.items():
            with self.subTest(name), self.assertRaisesRegex(ValueError, 'source_brief_props'):
                compiled(bag(**pin))
        with self.assertRaisesRegex(ValueError, 'source_brief_props needs exactly'):
            compiled({**bag(), 'source_brief_props': without(PIN, 'quote')})
        with self.assertRaisesRegex(ValueError, 'contract source binding'):
            compiled({**bag(), 'source_binding': {'source_row': 85, 'brief_revision': 'f' * 64}})

    def test_word_limit_fails_rather_than_truncates(self):
        d = {**hero(), 'product_type': 'handbag', **MARK}
        d['palette'] = d['palette'] + ['amber'] * (150 - len(compiled(d).split()))
        self.assertEqual(len(compiled(d).split()), 150)
        with self.assertRaisesRegex(ValueError, 'exceeds150words'):
            compiled({**d, 'source_brief_props': PIN})

    def test_preparation_pins_current_queue_row_and_verbatim_quote(self):
        with queue():
            brief.require_current(bag(), None)
            brief.require_current({**hero(), **MARK}, None)  # absent field: unchanged path
        changed = {**SOURCE, 'Marketer Action': 'Hero: plain styling.'}
        for context, pin, message in ((queue(changed), {}, 'pin differs'),
                                      (queue(), {'quote': 'Amber ribbon / gift styling'}, 'not verbatim'),
                                      (patch('production_scope.load_effective', return_value=(None, {})), {}, 'queue evidence')):
            with self.subTest(message), context, self.assertRaisesRegex(ValueError, message):
                brief.require_current(bag(**pin), None)


if __name__ == '__main__':
    unittest.main()

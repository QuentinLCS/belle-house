import sys
from pathlib import Path
import unittest
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
from layout_spacing import safe_inset,safe_bounds

class LayoutSpacing(unittest.TestCase):
    def test_short_edge_shared_padding_and_story_safe_zone(self):
        self.assertEqual(safe_inset((1440,1440)),94)
        self.assertEqual(safe_bounds((1440,1440)),[94,94,1346,1346])
        self.assertEqual(safe_inset((1080,1920)),71)
        self.assertGreaterEqual(safe_bounds((1080,1920),story=True)[1],1920*.14)
    def test_reject_invalid_canvas(self):
        for size in [(0,100),(-1,10),(float('nan'),10)]:
            with self.assertRaises(ValueError):safe_inset(size)
    def test_historical_explicit_ratio_keeps_original_geometry(self):
        self.assertEqual(safe_bounds((1440,1440),ratio=.065),[94,94,1346,1346])
        for ratio in [0, .49, float('nan')]:
            with self.assertRaises(ValueError):safe_bounds((1440,1440),ratio=ratio)

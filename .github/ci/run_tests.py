"""CI tests: every tests/test_*.py module except those in known-failing.txt.

Run from the repository root, like the local suite (python -m unittest discover -s tests). Exits non-zero when a test
fails or when known-failing.txt names a module that no longer exists.
"""
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def listed_modules(text):
    return {line.split('#')[0].strip() for line in text.splitlines()} - {''}


def flat(suite):
    for item in suite:
        yield from flat(item) if isinstance(item, unittest.TestSuite) else [item]


def owner(test):
    """The test module defining the test's class, however it was imported (test_x or tests.test_x)."""
    return type(test).__module__.rsplit('.', 1)[-1]


def select(suites, listed):
    """A test belongs to the module defining its class, so a known-failing class imported elsewhere stays skipped."""
    return [t for suite in suites for t in flat(suite) if owner(t) not in listed]


def main():
    sys.path.insert(0, str(ROOT))  # like python -m unittest from the root: tests import each other as tests.<module>
    listed = listed_modules((ROOT / '.github/ci/known-failing.txt').read_text())
    modules = sorted(p.stem for p in (ROOT / 'tests').glob('test_*.py'))
    stale = sorted(listed - set(modules))
    if stale:
        sys.exit('known-failing.txt names modules that do not exist: ' + ', '.join(stale))
    selected = [m for m in modules if m not in listed]
    loader = unittest.TestLoader()
    tests = select((loader.discover(str(ROOT / 'tests'), pattern=m + '.py', top_level_dir=str(ROOT / 'tests'))
                    for m in selected), listed)
    print(f'Running {len(selected)} test modules; {len(listed)} known-failing modules skipped.', flush=True)
    result = unittest.TextTestRunner(verbosity=1).run(unittest.TestSuite(tests))
    sys.exit(0 if result.wasSuccessful() else 1)


if __name__ == '__main__':
    main()

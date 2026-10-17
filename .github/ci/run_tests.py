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
    """A test belongs to the module defining its class, so a known-failing class imported elsewhere stays skipped.
    An entry is a module (test_x) or one class of it (test_x.Class)."""
    return [t for suite in suites for t in flat(suite)
            if owner(t) not in listed and f'{owner(t)}.{type(t).__name__}' not in listed]


def stale_classes(tests, listed):
    """Class entries (test_x.Class) that match no discovered test: renamed or removed classes."""
    present = {f'{owner(t)}.{type(t).__name__}' for t in tests}
    return {entry for entry in listed if '.' in entry} - present


def main():
    sys.path.insert(0, str(ROOT))  # like python -m unittest from the root: tests import each other as tests.<module>
    listed = listed_modules((ROOT / '.github/ci/known-failing.txt').read_text())
    modules = sorted(p.stem for p in (ROOT / 'tests').glob('test_*.py'))
    stale = sorted(entry for entry in listed if entry.split('.')[0] not in modules)
    if stale:
        sys.exit('known-failing.txt names modules that do not exist: ' + ', '.join(stale))
    selected = [m for m in modules if m not in listed]  # a module with only some classes listed still runs
    loader = unittest.TestLoader()
    discovered = [t for m in selected
                  for t in flat(loader.discover(str(ROOT / 'tests'), pattern=m + '.py', top_level_dir=str(ROOT / 'tests')))]
    stale = sorted(stale_classes(discovered, listed))
    if stale:
        sys.exit('known-failing.txt names classes that do not exist: ' + ', '.join(stale))
    tests = select([discovered], listed)
    print(f'Running {len(selected)} test modules; {len(listed)} known-failing entries skipped.', flush=True)
    result = unittest.TextTestRunner(verbosity=1).run(unittest.TestSuite(tests))
    sys.exit(0 if result.wasSuccessful() else 1)


if __name__ == '__main__':
    main()

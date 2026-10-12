"""AGENTS r110 fixture evidence: an explicit minimal current queue for isolated tests.

New image preparation, unbound preflight and video submission refuse without current
queue evidence. Tests that isolate later stages name the exact single-product rows they
use; every other id is still refused by the real projection and gate.
"""
from unittest.mock import patch


def current_queue(test, *job_ids):
    """Admit exactly job_ids as current single-product rows for the rest of this test."""
    from production_scope import effective_production
    queue = {'jobs': [{'id': job, 'source_row': row} for row, job in enumerate(job_ids, 1)]}
    mocked = patch('production_scope.load_effective',
                   side_effect=lambda root: (effective_production(queue, {}), {}))
    mocked.start()
    test.addCleanup(mocked.stop)
    return queue

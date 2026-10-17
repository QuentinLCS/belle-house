"""AGENTS r110 fixture evidence: an explicit minimal current queue for isolated tests.

New image preparation, unbound preflight and video submission refuse without current
queue evidence. Tests that isolate later stages name the exact single-product rows they
use; every other id is still refused by the real projection and gate.

AGENTS r128: the gate also re-reads the live row. For exactly these named rows the fixture
supplies a live row assigned exactly to Quentin; any other id still has no live evidence and
is refused. Real live parsing is covered by tests/test_r128_graphic_task_scope.py.
"""
from unittest.mock import patch


def current_queue(test, *job_ids):
    """Admit exactly job_ids as current single-product Quentin rows for the rest of this test."""
    from production_scope import effective_production
    queue = {'jobs': [{'id': job, 'source_row': row} for row, job in enumerate(job_ids, 1)]}
    by_id = {job['id']: job for job in queue['jobs']}

    def queue_job(root, job_id):
        if job_id not in by_id:
            raise ValueError(f'{job_id} is not a named fixture row')
        return by_id[job_id]

    for target, side_effect in (('production_scope.load_effective', lambda root: (effective_production(queue, {}), {})),
                                ('production_scope._queue_job', queue_job),
                                ('production_scope._live_row', lambda cfg, raw: {**raw, 'raw_assignment': 'Quentin'})):
        mocked = patch(target, side_effect=side_effect)
        mocked.start()
        test.addCleanup(mocked.stop)
    return queue

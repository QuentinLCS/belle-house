"""Start the reference-review phase of each scheduled/interactive production run."""
import argparse
import json
import uuid
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ACTIVE = 'data/state/active-reference-run.json'


def begin(root=ROOT):
    record = {'schema': 'reference-run-r1', 'run_id': str(uuid.uuid4()),
              'started_at': datetime.now(timezone.utc).isoformat(),
              'status': 'active', 'entry': 'agents/orchestrator.md phase 0'}
    from photo_set import ALL_ITEMS_WORKFLOW, workflow_fields
    record.update(workflow_fields({'photo_workflow_revision': ALL_ITEMS_WORKFLOW}))
    import state_patch
    root = Path(root).resolve()
    target = root / ACTIVE
    with state_patch.desktop_transaction(root) as lock:
        from weekly_drive_retention import require_preflight
        require_preflight(root, json.loads((root/'config/workflow.json').read_text()))
        before = target.read_bytes() if target.exists() else b'{}'
        state_patch.apply(target, 'orchestrator', {'set': record},
                          root=root, expect_sha256=state_patch.sha(before),
                          basis='Begin a fresh scheduled or interactive reference-review run under r83',
                          desktop_lock=lock)
    return record


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('command', choices=['begin'])
    parser.parse_args()
    print(json.dumps(begin(), indent=2))

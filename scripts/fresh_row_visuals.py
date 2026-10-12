"""Production-only guard against carrying finished photographs into a new schedule row.

This is not a delivery or historical provenance gate. Existing derivatives and releases
keep their evidence; only new master bindings and new legacy registrations call it.
"""
import json
import fcntl
from contextlib import contextmanager
from pathlib import Path


@contextmanager
def binding_lock(root):
    """Serialize new binding claims across parallel production roles."""
    root = Path(root)
    config = root / 'config/workflow.json'
    policy = json.loads(config.read_text()) if config.is_file() else {}
    if not policy.get('image_production_policy', {}).get('fresh_per_source_row', False):
        yield
        return
    folder = root / 'outputs'
    folder.mkdir(parents=True, exist_ok=True)
    with (folder / '.fresh-row-bind.lock').open('a') as lock:
        fcntl.flock(lock.fileno(), fcntl.LOCK_EX)
        try:
            yield
        finally:
            fcntl.flock(lock.fileno(), fcntl.LOCK_UN)


def conflicts(root, job, master_sha256):
    root = Path(root)
    config = root / 'config/workflow.json'
    policy = json.loads(config.read_text()) if config.is_file() else {}
    if not policy.get('image_production_policy', {}).get('fresh_per_source_row', False):
        return []
    queue_path = root / 'data/queue.json'
    queue = json.loads(queue_path.read_text()) if queue_path.is_file() else {}
    jobs = {j['id']: j for j in queue.get('jobs', [])}

    def identity(job_id):
        # Stable child jobs belong to the same read-only source row as their parent.
        parent = job_id.split('--', 1)[0]
        row = jobs.get(job_id) or jobs.get(parent)
        if row and row.get('source_row') is not None:
            return (queue.get('source_file_id'), queue.get('source_tab'),
                    row['source_row'], row.get('date'), row.get('slot'))
        return ('job', parent)

    records = []
    ledger = root / 'data/state/image-context-history.json'
    if ledger.is_file():
        records.extend(json.loads(ledger.read_text()).get('entries', []))
    registry = root / policy.get('image_qa_policy', {}).get('legacy_registry', 'data/state/image-qa-legacy.json')
    if registry.is_file():
        records.extend(json.loads(registry.read_text()).get('entries', []))
    for path in sorted((root / 'data/state/reviews').glob('*.json')):
        records.extend({**a, 'job': path.stem} for a in json.loads(path.read_text()).get('assets', [])
                       if a.get('role') in {'hero', 'detail', 'studio', 'extra', 'studio_alt', 'notes', 'story'})
    for path in sorted((root/'data/state/output-archives').glob('*.json')):
        archive=json.loads(path.read_text())
        records.extend(archive.get('master_claims',[]))
    # Binding happens before nomination/QA. Include those requests immediately so
    # two successive new rows cannot claim the same finished photograph.
    import image_request
    for path in sorted((root / 'outputs').rglob('binding.json')):
        try:
            binding = json.loads(path.read_text())
            if binding.get('master', {}).get('sha256') != master_sha256:
                continue
            chain = image_request.verify_chain(path, root=root)
        except (ValueError, KeyError, TypeError, OSError):
            # Incomplete, stale or unrelated receipts do not establish ownership.
            continue
        records.append({'job': chain['job'], 'master_sha256': chain['master_sha256']})
    target = identity(job)
    return sorted({r['job'] for r in records
                   if r.get('job') and r.get('master_sha256') == master_sha256
                   and identity(r['job']) != target})


def require_fresh(root, job, master_sha256):
    previous = conflicts(root, job, master_sha256)
    if previous:
        raise ValueError('New schedule row needs fresh photographs; this master was already used by '
                         + ', '.join(previous))

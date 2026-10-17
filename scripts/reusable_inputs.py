"""Reusable library inputs that local cleanup keeps in place, wherever they live.

Only exact schema fields declare an input: selected review note art, current
card illustration bindings, review-pinned planned notes specs, notes-spec
layers/illustration bindings with their pinned linked provenance, and durable
cleanup declarations. Candidates, previews, history, filenames and folders never
do. Active automatic-input-copies-r1, -r2 and -r3 bundles (input-auto/<stem>-<sha12>/ beside their contract, in any scanned
area including data/references) declare their exact pinned dependencies until root retires that exact bundle in
its completed job's first-try cleanup enrollment; a damaged bundle protects all its files. Discovery is read-only; callers index once per cleanup invocation and
refresh() rechecks only changed directories/JSON at the deletion boundary.
Declarations bind to actual file identity (device, inode), so case or link
aliases on any filesystem never bypass protection.
"""
import hashlib
import json
import os
import re
import stat
from pathlib import Path

REVISION = 'reusable-library-inputs-r1'
SPEC_AREAS = ('assets', 'data/plans', 'outputs')
LINKED = ('generation_receipt', 'independent_art_qa', 'artwork_qa')
PINS = ('sha256', 'artwork_sha256', 'art_sha256')
# automatic-input-copies-r1 bundles are also found here; this area is scanned for bundles only, never for specs.
BUNDLE_AREAS = ('data/references',)
AUTO_REVISION = 'automatic-input-copies-r1'
AUTO_ROW_REVISION = 'automatic-input-copies-r2'  # row_product_group bundles: same receipt schema, own derived name
AUTO_ADDITIONAL_REVISION = 'automatic-input-copies-r3'  # five listed additional-generation roles: same receipt schema
AUTO_REVISIONS = (AUTO_REVISION, AUTO_ROW_REVISION, AUTO_ADDITIONAL_REVISION)
AUTO_RECEIPT = 'automatic-input-copies-derivation-r1'
AUTO_FIELD = 'automatic-input-copies.'  # disposable bundle members: released once root's proof retires the bundle
KEPT_FIELD = 'automatic-input-retained.'  # authentic originals, source draft, standing policy: never retire with it
AUTO_BUNDLE = re.compile(r'(.+)-([0-9a-f]{12})')
COMPLETION = 'data/state/first-try-cleanup-completion.json'
COMPLETION_REVISION = 'first-try-cleanup-completion-r1'


def _sha(path):
    h = hashlib.sha256()
    with open(path, 'rb') as f:
        for block in iter(lambda: f.read(1024 * 1024), b''):
            h.update(block)
    return h.hexdigest()


def _list(value):
    return value if isinstance(value, list) else []


def _path(root, value):
    if not isinstance(value, str) or not value:
        return None
    return os.path.normpath(value if os.path.isabs(value) else os.path.join(str(root), value))


def _declare(out, root, value, pin, source, field):
    p = _path(root, value)
    if p is None:
        return
    by = {'source': str(source), 'field': field}
    for here in _here(root, p):  # an absolute path recorded before the project moved also protects its new location
        entry = out.setdefault(os.path.normpath(here), {'sha256': set(), 'declared_by': []})
        if isinstance(pin, str) and len(pin) == 64:
            entry['sha256'].add(pin)
        if by not in entry['declared_by']:
            entry['declared_by'].append(by)


def _current(root, value):
    """The existing file a declared path names now: its recorded location, else where the project move put it."""
    p = _path(root, value)
    return next((h for h in _here(root, p) if os.path.isfile(h)), p) if p else None


def _art(out, root, item, value, source, field):
    _declare(out, root, value, next((item[k] for k in PINS if isinstance(item.get(k), str)), None), source, field)
    # Explicit pinned provenance needed to reuse the art, not only its pixels.
    for key in LINKED:
        link = item.get(key)
        if isinstance(link, dict):
            _declare(out, root, link.get('path'), link.get('sha256'), source, field + '.' + key)


def _spec(out, root, value, source):
    if not isinstance(value, dict):
        return
    for layer in _list(value.get('layers')):
        for note in _list(layer.get('notes')) if isinstance(layer, dict) else []:
            if isinstance(note, dict) and isinstance(note.get('png'), str):
                _art(out, root, note, note['png'], source, 'layers[].notes[].png')
    for item in _list(value.get('illustration_bindings')):
        if not isinstance(item, dict) or 'candidate' in str(item.get('status', '')):
            continue
        art = item.get('path', item.get('png'))
        if isinstance(art, str):
            _art(out, root, item, art, source, 'illustration_bindings[].path')


class Index(dict):
    """Declarations plus the stat snapshot of every scanned directory and JSON file."""
    def __init__(self, *args):
        super().__init__(*args)
        self.dirs = {}
        self.files = {}
        self.specs = {}  # directory -> whether its JSON is read as notes specs (False: bundles only)
        self.bundles = set()  # every automatic bundle directory seen; refresh re-evaluates each one
        self.retired = set()  # receipts whose exact bundle root has retired


def _pin_ok(path, pin):
    return (isinstance(pin, str) and os.path.isfile(path) and not os.path.islink(path) and _sha(path) == pin)


def _load(root, rel):
    path = os.path.join(str(root), rel)
    if os.path.islink(path) or not os.path.isfile(path):
        return None
    return json.loads(Path(path).read_bytes())


def _completion_proof(store, job):
    """The existing store-aware completion proof, read-only: output_archive.current_cleanup_binding over the job's
    current slot transfers, which delegates to first_try_cleanup.binding (authority, complete required membership,
    current row/review/config, no pending production, no unresolved transfer, event or active worker, exact cloud
    receipts). Any failure raises; the caller then keeps protection."""
    from contextlib import closing
    import output_archive
    with closing(store.connect()) as c:
        transfers = [dict(r) for r in c.execute('SELECT t.* FROM desktop_slots s JOIN desktop_transfers t '
                                                'ON t.id=s.transfer_id WHERE s.job=? ORDER BY s.slot', (job,))]
    return output_archive.current_cleanup_binding(store, job, transfers)


def _retirements(root, store=None):
    """{(receipt path, receipt sha, derived path, derived sha, job)} that root has retired AND that the existing
    completion proof clears now. Root lists an exact bundle under its job in the first-try cleanup enrollment with
    the job's own required_slot_plan as completion_plan; the bundle is released only when
    _completion_proof(store, job) returns technical completion for that same plan. Without the caller's Store
    (no proof possible), or on any doubt, nothing is retired."""
    if store is None:
        return set()
    try:
        data = _load(root, COMPLETION)
        jobs = data.get('jobs') if isinstance(data, dict) and data.get('revision') == COMPLETION_REVISION else None
    except (OSError, ValueError, UnicodeError):
        return set()
    out = set()
    for job, record in (jobs.items() if isinstance(jobs, dict) else ()):
        plan = record.get('required_slot_plan') if isinstance(record, dict) else None
        entries = [item for item in _list(record.get('retired_automatic_input_bundles') if isinstance(record, dict) else None)
                   if isinstance(item, dict) and isinstance(plan, dict) and item.get('completion_plan') == plan
                   and all(isinstance(item.get(k), dict) and isinstance(item[k].get('path'), str)
                           and isinstance(item[k].get('sha256'), str) for k in ('receipt', 'derived'))]
        if not entries:
            continue
        try:
            proof = _completion_proof(store, job)
        except Exception:  # unknown, partial, stale or active production: keep protection
            continue
        if not (isinstance(proof, dict) and proof.get('technical_availability_complete') is True
                and proof.get('completion_plan') == plan):
            continue
        for item in entries:
            out.add((_path(root, item['receipt']['path']), item['receipt']['sha256'],
                     _path(root, item['derived']['path']), item['derived']['sha256'], job))
    return out


def _bundle_files(directory):
    for parent, dirs, names in os.walk(directory, followlinks=False):
        dirs[:] = [d for d in dirs if not d.startswith('.')]
        for name in names:
            p = os.path.join(parent, name)
            if not os.path.islink(p):
                yield p


RELOCATIONS = 'data/state/project-relocations.json'  # {"previous_roots": [absolute paths this project lived at]}


_RELOCATION_CACHE = {}


def _previous_roots(root):
    """Recorded previous project roots. No record means the project never moved; a record that cannot be read or
    is malformed raises, so cleanup holds instead of protecting only the old, vanished locations."""
    record = Path(root) / RELOCATIONS
    try:
        st = record.stat()
    except FileNotFoundError:
        return []
    except OSError as exc:
        raise ValueError('Project relocation record unreadable; cleanup held: ' + str(exc)) from exc
    key = (str(record), st.st_mtime_ns, st.st_ctime_ns, st.st_size, st.st_ino)  # ctime: permission changes too
    if key not in _RELOCATION_CACHE:
        _RELOCATION_CACHE.clear()
        _RELOCATION_CACHE[key] = _read_previous_roots(record)
    return _RELOCATION_CACHE[key]


def _read_previous_roots(record):
    try:
        data = record.read_bytes()
    except FileNotFoundError:
        return []
    except OSError as exc:
        raise ValueError('Project relocation record unreadable; cleanup held: ' + str(exc)) from exc
    try:
        roots = json.loads(data).get('previous_roots')
    except (ValueError, UnicodeError, AttributeError) as exc:
        raise ValueError('Project relocation record malformed; cleanup held') from exc
    if not isinstance(roots, list) or not all(isinstance(r, str) and os.path.isabs(r) for r in roots):
        raise ValueError('Project relocation record malformed; cleanup held')
    return [os.path.normpath(r) for r in roots]


def _project_rel(root, path):
    """Path relative to the project, also for records written at an explicitly recorded previous project root."""
    path, root = os.path.normpath(str(path)), os.path.normpath(str(root))
    for base in [root, *_previous_roots(root)]:
        if path.startswith(base + os.sep):
            return os.path.relpath(path, base)
    return None


def _here(root, path):
    """Where a recorded path is now: the path itself, plus its current location when it was recorded under an
    explicitly recorded previous project root. Both are kept, so an ambiguous record only adds protection."""
    if not (isinstance(path, str) and os.path.isabs(path)):
        return [path]
    norm = os.path.normpath(path)
    moved = [os.path.join(os.path.normpath(str(root)), os.path.relpath(norm, base))
             for base in _previous_roots(root) if norm.startswith(base + os.sep)]
    return [path, *moved]


def _dependencies_persisted(root, receipt_path):
    """True when a completed-artifact cleanup journal recorded this bundle's retained dependencies before deleting
    any of its provenance (phase bundle_dependencies_declared, also when that list is empty)."""
    want = _project_rel(root, receipt_path)
    folder = Path(root) / 'data/state/cleanup-retained-receipts'
    for journal in sorted(folder.glob('*.jsonl')) if want and folder.is_dir() else []:
        try:
            data = journal.read_bytes()
        except OSError:
            continue
        if b'bundle_dependencies_declared' not in data:
            continue
        for line in data.splitlines():
            try:
                entry = json.loads(line) if line.strip() else {}
            except ValueError:
                continue
            if entry.get('phase') == 'bundle_dependencies_declared' and _project_rel(root, entry.get('bundle', '')) == want:
                return True
    return False


def _bundle(out, root, directory, retired, index=None):
    """Exact declarations of one automatic bundle directory, or of all its files when it cannot be verified."""
    directory = os.path.normpath(directory)
    match = AUTO_BUNDLE.fullmatch(os.path.basename(directory))
    if os.path.basename(os.path.dirname(directory)) != 'input-auto' or not match or os.path.islink(directory):
        return
    if index is not None:
        index.bundles.add(directory)
    contract_dir = os.path.dirname(os.path.dirname(directory))
    # Exact revision -> derived sibling pairs; an unverified receipt names no trusted path, so each known one is kept.
    siblings = {rev: os.path.join(contract_dir, f'{match.group(1)}.{rev}-{match.group(2)}.json') for rev in AUTO_REVISIONS}
    receipt_path = os.path.join(directory, 'derivation.json')
    field = AUTO_FIELD
    # Root retired this exact bundle (same receipt bytes while it exists), its completion proof clears now, and a
    # cleanup journal records deleting its receipt: that cleanup persisted every declaration it orphaned before
    # deleting, so what it left behind (an empty folder, copies it did not list) is disposable. Anything less holds.
    receipt_gone = not os.path.isfile(receipt_path)
    here = os.path.normpath(receipt_path)
    released = any(here in [os.path.normpath(h) for h in _here(root, r[0])] and (receipt_gone or r[1] == _sha(receipt_path))
                   for r in retired)
    if receipt_gone or not any(True for _ in _bundle_files(directory)):
        if released and _dependencies_persisted(root, receipt_path):
            if index is not None:
                index.retired.add(receipt_path)
            return
        if not any(True for _ in _bundle_files(directory)):
            raise ValueError(f'Automatic bundle provenance is unverifiable; cleanup held: {directory}')
    try:
        receipt = json.loads(Path(receipt_path).read_bytes()) if not os.path.islink(receipt_path) else None
    except (OSError, ValueError, UnicodeError):
        receipt = None
    revision = receipt.get('revision') if isinstance(receipt, dict) else None
    ok = (isinstance(receipt, dict) and receipt.get('schema') == AUTO_RECEIPT and revision in AUTO_REVISIONS
          and all(isinstance(receipt.get(k), dict) for k in ('source', 'derived', 'policy', 'marker')))
    if ok and revision in (AUTO_ROW_REVISION, AUTO_ADDITIONAL_REVISION):  # r2/r3 name their own exact sibling; r1 unchanged
        ok = _path(root, receipt['derived'].get('path')) == siblings[revision]
    if not ok:  # damaged, missing, foreign or mismatched receipt: keep the whole bundle and its sibling contracts
        for p in _bundle_files(directory):
            _declare(out, root, p, None, receipt_path, field + 'unverified_bundle')
        for guessed in siblings.values():
            if os.path.isfile(guessed) and not os.path.islink(guessed):
                _declare(out, root, guessed, None, receipt_path, field + 'unverified_bundle.derived')
        # The receipt no longer vouches for the inputs outside the bundle: recover the source draft beside it and the
        # originals from the bundle's own manifest, and hold cleanup when that evidence is unreadable too.
        source = os.path.join(contract_dir, match.group(1) + '.json')
        if os.path.isfile(source) and not os.path.islink(source):
            _declare(out, root, source, None, receipt_path, KEPT_FIELD + 'unverified_bundle.source')
        manifest = os.path.normpath(os.path.join(directory, 'manifest.json'))
        originals = None
        for guessed in siblings.values():  # the derived contract pins the manifest independently of the receipt
            try:
                pin = json.loads(Path(guessed).read_bytes())['input_sheets']['manifest']
                pinned = os.path.normpath(os.path.join(os.path.dirname(guessed), pin['path']))
                if os.path.islink(guessed) or pinned != manifest or not _pin_ok(manifest, pin['sha256']):
                    continue
                items = json.loads(Path(manifest).read_bytes())['originals']
            except (OSError, ValueError, UnicodeError, KeyError, TypeError):
                continue
            if isinstance(items, list) and all(isinstance(x, dict) and isinstance(x.get('path'), str) and x['path']
                                               and isinstance(x.get('sha256'), str) for x in items):
                originals = items
                break
        if originals is None:
            raise ValueError(f'Automatic bundle provenance is unverifiable; cleanup held: {directory}')
        for x in originals:
            _declare(out, root, x['path'], x['sha256'], manifest, KEPT_FIELD + 'unverified_bundle.original')
        return
    receipt_sha = _sha(receipt_path)
    derived = receipt['derived']
    derived_path = _path(root, derived.get('path'))
    job = receipt.get('job')
    retiring = False
    if derived_path and _pin_ok(derived_path, derived.get('sha256')) and isinstance(job, str):
        try:
            contract_job = json.loads(Path(derived_path).read_bytes()).get('job')
        except (OSError, ValueError, UnicodeError, AttributeError):
            contract_job = None
        retiring = contract_job == job and (receipt_path, receipt_sha, derived_path, derived['sha256'], job) in retired
    for key in ('source', 'policy'):  # independent of retirement
        _declare(out, root, receipt[key].get('path'), receipt[key].get('sha256'), receipt_path, KEPT_FIELD + key)
    pin = receipt['marker'].get('manifest') if isinstance(receipt['marker'].get('manifest'), dict) else {}
    manifest = (os.path.normpath(os.path.join(os.path.dirname(derived_path), pin['path']))
                if derived_path and isinstance(pin.get('path'), str) else os.path.join(directory, 'manifest.json'))
    try:
        data = json.loads(Path(manifest).read_bytes()) if _pin_ok(manifest, pin.get('sha256')) else None
        groups = [(data[k], k) for k in ('originals', 'copies', 'sheets')] if isinstance(data, dict) else None
        if groups is None or any(not isinstance(items, list) or any(
                not isinstance(x, dict) or not isinstance(x.get('path'), str) or not isinstance(x.get('sha256'), str)
                for x in items) for items, _ in groups):
            raise ValueError('unverified manifest')
    except (OSError, ValueError, UnicodeError):
        if (retiring or released) and _dependencies_persisted(root, receipt_path):  # its retirement cleanup recorded them
            if index is not None:
                index.retired.add(receipt_path)
            return
        # Changed, missing or malformed manifest: the originals outside the bundle are unknown, so no cleanup can know
        # what it must keep. Hold every cleanup rather than protect only the files that are still visible.
        raise ValueError(f'Automatic bundle provenance is unverifiable; cleanup held: {directory}')
    base = os.path.dirname(manifest)
    for x in groups[0][0]:  # authentic native originals, independent of retirement
        _declare(out, root, x['path'], x['sha256'], receipt_path, KEPT_FIELD + 'originals')
    if retiring:  # proof-cleared: only the disposable members below are released
        if index is not None:
            index.retired.add(receipt_path)
        return
    _declare(out, root, receipt_path, receipt_sha, receipt_path, field + 'derivation')
    _declare(out, root, derived.get('path'), derived.get('sha256'), receipt_path, field + 'derived')
    _declare(out, root, manifest, pin.get('sha256'), receipt_path, field + 'manifest')
    for items, key in groups[1:]:
        for x in items:
            _declare(out, root, os.path.join(base, x['path']), x['sha256'], receipt_path, field + key)


def _signature(st):
    return (st.st_ino, st.st_size, st.st_mtime_ns, st.st_ctime_ns)


def _read_spec(out, root, p, snapshot=None):  # notes-spec mode only
    try:
        st = os.lstat(p)
        if snapshot is not None:
            snapshot[p] = _signature(st)
        data = Path(p).read_bytes()
    except OSError:
        return
    if b'"layers"' not in data and b'"illustration_bindings"' not in data:
        return
    try:
        _spec(out, root, json.loads(data), p)
    except (ValueError, UnicodeError):
        return


def _scan_specs(out, root, directory, index=None, specs=True, retired=()):
    """Walk once: notes specs (when specs) and automatic bundles (always) below directory."""
    for parent, dirs, files in os.walk(directory, followlinks=False):
        dirs[:] = [d for d in dirs if not d.startswith('.')]
        if index is not None:
            try:
                index.dirs[parent] = _signature(os.lstat(parent))
            except OSError:
                continue
            index.specs[parent] = specs
        if os.path.basename(os.path.dirname(parent)) == 'input-auto':
            _bundle(out, root, parent, retired, index)
        if not specs:
            continue
        for name in files:
            p = os.path.join(parent, name)
            if name.endswith('.json') and not os.path.islink(p):
                _read_spec(out, root, p, None if index is None else index.files)


def _reviews(out, root):
    folder = Path(root) / 'data/state/reviews'
    for p in sorted(folder.glob('*.json')) if folder.is_dir() else []:
        try:
            review = json.loads(p.read_text())
        except (OSError, ValueError, UnicodeError) as exc:
            raise ValueError('Unreadable review blocks reusable-input discovery: ' + p.name) from exc
        sa = review.get('scent_assessment') if isinstance(review, dict) else None
        if not isinstance(sa, dict):
            continue
        for note in _list(sa.get('notes')):
            visual = note.get('visual') if isinstance(note, dict) else None
            if isinstance(visual, dict) and isinstance(visual.get('path'), str):
                _declare(out, root, visual['path'], visual.get('sha256'), p, 'scent_assessment.notes[].visual.path')
        for item in _list(sa.get('current_card_illustration_bindings')):
            if isinstance(item, dict):
                _declare(out, root, item.get('path'), item.get('sha256'), p,
                         'scent_assessment.current_card_illustration_bindings[].path')
        for item in _list(sa.get('planned_notes_specs')):
            p0 = _path(root, item.get('path')) if isinstance(item, dict) else None
            # The candidate (recorded or re-rooted location) holding the pinned bytes; a missing or changed planned spec
            # declares nothing new.
            spec = next((h for h in _here(root, p0) if os.path.isfile(h) and not os.path.islink(h)
                         and _sha(h) == item.get('sha256')), None) if p0 else None
            if not spec or os.path.islink(spec) or not os.path.isfile(spec) or _sha(spec) != item.get('sha256'):
                continue
            _declare(out, root, spec, item['sha256'], p, 'scent_assessment.planned_notes_specs[]')
            try:
                _spec(out, root, json.loads(Path(spec).read_bytes()), spec)
            except (ValueError, UnicodeError):
                continue


def _released(item, retired):
    """A persisted declaration made only by automatic bundles that root has since retired."""
    by = item.get('declared_by') if isinstance(item, dict) else None
    return (isinstance(by, list) and by and all(
        isinstance(d, dict) and str(d.get('field', '')).startswith(AUTO_FIELD)
        and os.path.normpath(str(d.get('source'))) in retired for d in by))


def _durable(out, root, retired=frozenset()):
    state = Path(root) / 'data/state'
    for folder in (state / 'output-archives', state / 'output-archives/history'):
        for p in sorted(folder.glob('*.json')) if folder.is_dir() else []:
            data = p.read_bytes()
            if b'retained_library_inputs' not in data:
                continue
            try:
                record = json.loads(data)
            except (ValueError, UnicodeError) as exc:
                raise ValueError('Unreadable cleanup tombstone: ' + p.name) from exc
            for item in _list(record.get('retained_library_inputs')):
                if isinstance(item, dict) and not _released(item, retired):
                    for here in _here(root, item.get('path')):
                        _declare(out, root, here, item.get('sha256'), p, 'retained_library_inputs[]')
    folder = state / 'cleanup-retained-receipts'
    for p in sorted(folder.glob('*.jsonl')) if folder.is_dir() else []:
        data = p.read_bytes()
        if b'library_inputs_declared' not in data and b'bundle_dependencies_declared' not in data:
            continue
        for line in data.splitlines():
            entry = json.loads(line) if line.strip() else {}
            if entry.get('phase') in ('library_inputs_declared', 'bundle_dependencies_declared'):
                for item in _list(entry.get('inputs')):
                    if not _released(item, retired):
                        for here in _here(root, item.get('path')):
                            _declare(out, root, here, item.get('sha256'), p, entry['phase'])


def discover(root, extra_roots=(), store=None):
    """Index {absolute path: {'sha256': {pins}, 'declared_by': [...]}}; fails closed on unreadable canonical state."""
    out = Index()
    _reviews(out, root)
    retired = _retirements(root, store)  # cleanup callers pass their Store; without it nothing retires
    areas = [Path(root) / area for area in SPEC_AREAS]
    for directory in areas:
        if directory.is_dir() and not directory.is_symlink():
            _scan_specs(out, root, directory, out, retired=retired)
    for area in BUNDLE_AREAS:  # bundles only; a registered root inside it below still gets spec scanning
        directory = Path(root) / area
        if directory.is_dir() and not directory.is_symlink():
            _scan_specs(out, root, directory, out, specs=False, retired=retired)
    for extra in extra_roots:
        if not any(Path(extra).is_relative_to(area) for area in areas):
            _scan_specs(out, root, extra, out, retired=retired)
    _durable(out, root, out.retired)  # after bundles: only exactly retired automatic declarations are released
    return out


def refresh(root, index, store=None):
    """Change-aware boundary recheck over the whole indexed domain.

    Re-reads canonical reviews, then stats every indexed directory and JSON file
    and parses only new or changed JSON (and wholly new subtrees). Declarations
    are only ever added; a removed declarer keeps its earlier protection.
    """
    out = {p: {'sha256': set(v['sha256']), 'declared_by': list(v['declared_by'])} for p, v in index.items()}
    _reviews(out, root)
    retired = _retirements(root, store)
    for directory in sorted(getattr(index, 'bundles', ())):  # receipts, manifests and retirement may change in place
        _bundle(out, root, directory, retired)
    modes = getattr(index, 'specs', {})
    for area, specs in [(a, True) for a in SPEC_AREAS] + [(a, False) for a in BUNDLE_AREAS]:
        directory = os.path.join(str(root), area)  # a supported area created after the index has no indexed parent
        if directory not in getattr(index, 'dirs', {}) and os.path.isdir(directory) and not os.path.islink(directory):
            _scan_specs(out, root, directory, specs=specs, retired=retired)
    for directory, signature in getattr(index, 'dirs', {}).items():
        try:
            if _signature(os.lstat(directory)) == signature:
                continue
            entries = list(os.scandir(directory))
        except OSError:
            continue
        specs = modes.get(directory, True)
        for entry in entries:
            if entry.name.startswith('.') and entry.is_dir(follow_symlinks=False):
                continue
            if entry.is_dir(follow_symlinks=False) and entry.path not in getattr(index, 'dirs', {}):
                _scan_specs(out, root, entry.path, specs=specs, retired=retired)
            elif (specs and entry.name.endswith('.json') and entry.is_file(follow_symlinks=False)
                  and entry.path not in getattr(index, 'files', {})):
                _read_spec(out, root, entry.path)
    for path, signature in getattr(index, 'files', {}).items():
        try:
            if _signature(os.lstat(path)) == signature:
                continue
        except OSError:
            continue
        _read_spec(out, root, path)
    return out


def identity(st):
    return [st.st_dev, st.st_ino, st.st_size, st.st_mtime_ns, st.st_ctime_ns]


def _symlinked(root, path):
    """A link as the declared file, or any linked component inside the project."""
    if os.path.islink(path):
        return True
    p = Path(path)
    if not str(p).startswith(str(root) + os.sep):
        return False
    return any(part.is_symlink() for part in p.parents if str(part).startswith(str(root) + os.sep))


def identities(root, declared):
    """{(device, inode): [(declared path, info, symlinked)]} for declared paths that exist now."""
    result = {}
    for path, info in declared.items():
        try:
            st = os.stat(path)
        except OSError:
            continue
        result.setdefault((st.st_dev, st.st_ino), []).append((path, info, _symlinked(root, path)))
    return result


def _within(root, rel_roots):
    inside = [os.path.normpath(os.path.join(str(root), r)) + os.sep for r in rel_roots]
    return lambda p: any((os.path.normpath(str(p)) + os.sep).startswith(d) for d in inside)


def forget_declarers(declared, root, rel_roots, kept, record):
    """Update an index already in use once a cleanup record is saved: its roots no longer declare anything, and the
    inputs the record carries (retained_library_inputs) are declared by it. A later root of the same run then sees
    the real remaining declarers."""
    within = _within(root, rel_roots)
    for p in list(declared):
        declared[p]['declared_by'] = [d for d in declared[p].get('declared_by', []) if not within(d.get('source', ''))]
    for item in kept:
        _declare(declared, root, item.get('path'), item.get('sha256'), record, 'retained_library_inputs[]')
    for p in [p for p, info in declared.items() if not info['declared_by']]:
        del declared[p]


def declared_only_within(root, rel_roots, declared):
    """Existing inputs OUTSIDE the cleanup roots whose every declaration comes from inside them: once those roots are
    deleted nothing would declare them, so the cleanup record must carry them (as retained_library_inputs) first."""
    root = str(root)
    within = _within(root, rel_roots)
    out = {}
    for p, info in declared.items():
        by = info.get('declared_by') or []
        if within(p) or not by or not os.path.isfile(p) or os.path.islink(p):
            continue
        if all(within(d.get('source', '')) for d in by):
            rel = os.path.relpath(p, root)
            pins = sorted(info.get('sha256') or ())
            out[rel] = {'path': rel, 'sha256': pins[0] if len(pins) == 1 else _sha(p), 'declared_by': by}
    return out


def protected_within(root, rel_roots, declared):
    """Declared inputs inside cleanup roots, keyed by their actual walked relative path.

    Matching uses file identity, so a case or link alias of a declaration still
    protects the real file. A symlinked declaration, a declared directory or bytes
    differing from any declared pin hold; changed bytes are never deleted and never
    silently protected.
    """
    root = str(root)
    ids = identities(root, declared)
    result = {}
    for rel_root in rel_roots:
        for parent, dirs, names in os.walk(os.path.join(root, rel_root), followlinks=False):
            for name in dirs:
                st = os.lstat(os.path.join(parent, name))
                if (st.st_dev, st.st_ino) in ids:
                    raise ValueError('Reusable library input is not a regular file: ' + os.path.join(parent, name))
            for name in names:
                p = os.path.join(parent, name)
                st = os.lstat(p)
                if stat.S_ISLNK(st.st_mode):
                    try:
                        target = os.stat(p)
                    except OSError:
                        continue
                    if (target.st_dev, target.st_ino) in ids:
                        raise ValueError('Symlinked reusable library input: ' + p)
                    continue
                matches = ids.get((st.st_dev, st.st_ino))
                if not matches:
                    continue
                if any(linked for _, _, linked in matches):
                    raise ValueError('Symlinked reusable library input: ' + p)
                digest = _sha(p)
                pins = set().union(*(info['sha256'] for _, info, _ in matches))
                if any(pin != digest for pin in pins) or identity(os.lstat(p)) != identity(st):
                    raise ValueError('Reusable library input differs from its declared pin: ' + p)
                rel = os.path.relpath(p, root)
                aliases = sorted({os.path.relpath(d, root) for d, _, _ in matches} - {rel})
                result[rel] = {'path': rel, 'sha256': digest, 'bytes': st.st_size, 'identity': identity(st),
                               'aliases': aliases,
                               'declared_by': [by for _, info, _ in matches for by in info['declared_by']]}
    return result


def remove_except(directory, protected, root):
    """Leaf-by-leaf removal keeping protected inputs; never a recursive delete."""
    keep = {os.path.normpath(os.path.join(str(root), rel)): v['identity'] for rel, v in protected.items()}
    kept = {tuple(v[:2]) for v in keep.values()}
    directory = str(directory); files = size = 0
    for parent, dirs, names in os.walk(directory, topdown=False, followlinks=False):
        for name in names:
            p = os.path.join(parent, name)
            if p in keep:
                continue
            st = os.lstat(p)
            if not stat.S_ISREG(st.st_mode):
                raise ValueError('Unsafe cleanup member during leaf removal: ' + p)
            if (st.st_dev, st.st_ino) in kept:
                raise ValueError('Protected library input reached through another name: ' + p)
            os.unlink(p); files += 1; size += st.st_size
        for name in dirs:
            d = os.path.join(parent, name)
            if os.path.islink(d):
                raise ValueError('Symlinked directory during leaf removal: ' + d)
            if not os.listdir(d):
                os.rmdir(d)
    if os.path.isdir(directory) and not os.listdir(directory):
        os.rmdir(directory)
    for p, expected in keep.items():
        if p.startswith(directory + os.sep) and identity(os.lstat(p)) != expected:
            raise ValueError('Reusable library input changed during cleanup: ' + p)
    return {'files': files, 'bytes': size}


def has_disposable(root, rel, retained):
    """True when rel holds any file other than the recorded retained inputs."""
    keep = {os.path.normpath(os.path.join(str(root), r)) for r in retained}
    for parent, _, names in os.walk(os.path.join(str(root), rel), followlinks=False):
        if any(os.path.join(parent, name) not in keep for name in names):
            return True
    return False

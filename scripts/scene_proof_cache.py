"""Tick-local blur and original-square surround proofs; reuse hashes every input."""
from collections import OrderedDict
from contextlib import contextmanager
from contextvars import ContextVar
from copy import deepcopy
import hashlib
import json
from pathlib import Path
from threading import RLock

_active = ContextVar('scene_proof_cache', default=None)
_reads = ContextVar('scene_proof_reads', default=None)
_BASE = {'secondary_crop_observations','primary_object_framing','job','variant','source_asset_id','source_role','source','source_crop_sha256',
         'protected_left_width','original_binding','card_geometry','feedback_revision',
         'allow_advisory_card_geometry','advisory_geometry'}
_ALLOWED = {
 'extension': _BASE | {'revision','request','raw_extension','scene','tool','attestation',
     'normalization','proof_level','source_preservation','qa_status',
     # Some retained legacy receipts also copy their request's descriptive fields.
     'canvas_size','prompt','prompt_file','model_inputs'},
 'request': _BASE | {'revision','canvas_size','prompt','prompt_file','model_inputs'},
 'source_only': _BASE | {'revision','mode','new_model_calls','proof_level','specification',
     'source_evidence','scene','source_preservation','qa_status',
     'source_containment_revision','source_crop_revision'},
 # Retained source-only specs contain descriptive inspection attestations. Their
 # bytes are hashed, but these saved observations never establish live eligibility.
 'spec': _BASE | {'output_dir','source_evidence','prompt','inspection',
     'source_containment_revision','source_crop_revision'},
 'surround_original': {'revision','kind','job','variant','source_asset_id','source_role',
     'secondary_crop_observations','primary_object_framing','source','crop','scene','native_subject_box','native_protected_box','original_binding','normalization',
     'allow_advisory_card_geometry','advisory_geometry','specification','source_containment_revision'},
 'reframe': _BASE | {'revision','mode','new_model_calls','proof_level','parent_receipt',
     'right_shift_px','scene','source_preservation','qa_status'},
 'surround_extension': {'revision','job','variant','source_asset_id','source_role','source',
     'canvas_size','placement','original_binding','feedback_revision','request','raw_extension',
     'scene','tool','attestation','proof_level','qa_status','source_preservation','normalization'},
 'surround_extension_request': {'revision','job','variant','source_asset_id','source_role','source',
     'canvas_size','placement','original_binding','feedback_revision','prompt','prompt_file',
     'source_pixels_sha256','model_inputs'},
}


def fresh_sha(path):
    h = hashlib.sha256()
    with Path(path).open('rb') as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b''):
            h.update(block)
    return h.hexdigest()


def record_hash(path, value):
    reads = _reads.get()
    if reads is not None:
        key = str(Path(path).resolve())
        previous = reads.get(key)
        reads[key] = value if previous is None or previous == value else 'changed_during_proof'


def recorded_bytes(path):
    if _reads.get() is None:
        return None
    payload = Path(path).read_bytes()
    record_hash(path,hashlib.sha256(payload).hexdigest())
    return payload


@contextmanager
def proof_session(policy_namespace, capacity=512):
    """One tick, including dry run; no saved proof or eligibility state."""
    state = {'namespace':policy_namespace,'entries':OrderedDict(),'capacity':capacity,'lock':RLock()}
    token = _active.set(state)
    try:
        yield state
    finally:
        _active.reset(token)
        with state['lock']:
            state['entries'].clear()


def _dependencies(receipt_path, source_path):
    hashes = {}
    visiting = set()

    def hashed(path):
        path = Path(path).resolve()
        if not path.is_file():
            raise ValueError('Not a regular proof input')
        key = str(path)
        if key not in hashes:
            hashes[key] = fresh_sha(path)
        return path

    def descriptor(record, base):
        if not isinstance(record,dict) or not record.get('path') or not record.get('sha256'):
            raise ValueError('Uncacheable proof descriptor')
        path = hashed(Path(base) / record['path'])
        if hashes[str(path)] != record['sha256']:
            raise ValueError('Changed proof descriptor')
        return path

    def visit(path, kind=None):
        path = hashed(path)
        if str(path) in visiting or len(hashes)>64:
            raise ValueError('Uncacheable proof chain')
        visiting.add(str(path))
        data = json.loads(path.read_text())
        if kind is None:
            kind = {'scent-card-extension-r1':'extension','scent-card-source-only-r1':'source_only',
                    'scent-card-reframe-r1':'reframe','scent-surround-source-r1':'surround_original',
                    'scent-card-surround-extension-r1':'surround_extension'}.get(data.get('revision'))
        if kind not in _ALLOWED or not isinstance(data,dict) or set(data)-_ALLOWED[kind]:
            raise ValueError('Unknown proof schema')
        if kind == 'surround_original' and data.get('kind') != 'original-square-crop':
            raise ValueError('Unknown surround proof kind')
        if kind in {'surround_extension','surround_extension_request'} and data.get('revision') != 'scent-card-surround-extension-r1':
            raise ValueError('Unknown surround extension revision')
        if data.get('primary_object_framing'):
            policy_root=Path(__file__).resolve().parents[1]
            report_path=descriptor(data['primary_object_framing'],policy_root)
            report=json.loads(report_path.read_text())
            if report.get('supersedes_report'):descriptor(report['supersedes_report'],policy_root)
            binding_path=descriptor(data['original_binding'],policy_root)
            binding=json.loads(binding_path.read_text())
            request_path=descriptor(binding['request'],policy_root)
            request=json.loads(request_path.read_text())
            descriptor(request['contract'],policy_root)
            for original in request.get('model_inputs',[]):descriptor(original,policy_root)
        descriptor(data['source'],path.parent)
        if data.get('original_binding'):
            binding=json.loads(descriptor(data['original_binding'],path.parent).read_text())
            if isinstance(binding,dict) and binding.get('request') is not None:
                # identity_gate.bound_request_marked reads this request (AGENTS r140): a vanished or changed request
                # must reach the validator, never a cached success.
                descriptor(binding['request'],Path(__file__).resolve().parents[1])
        for item in data.get('source_evidence',[]):
            descriptor(item,path.parent)
        if kind == 'surround_extension':
            visit(descriptor(data['request'],path.parent),'surround_extension_request')
            descriptor(data['raw_extension'],path.parent)
            descriptor(data['scene'],path.parent)
        elif kind == 'extension':
            visit(descriptor(data['request'],path.parent),'request')
            descriptor(data['raw_extension'],path.parent)
            descriptor(data['scene'],path.parent)
        elif kind in {'request','surround_extension_request'}:
            descriptor(data['prompt_file'],path.parent)
            for item in data['model_inputs']:
                descriptor(item,path.parent)
        elif kind == 'surround_original':
            descriptor(data['scene'],path.parent)
            if data.get('specification'):visit(descriptor(data['specification'],path.parent),'spec')
        elif kind == 'source_only':
            visit(descriptor(data['specification'],path.parent),'spec')
            descriptor(data['scene'],path.parent)
        elif kind == 'reframe':
            visit(descriptor(data['parent_receipt'],path.parent))
            descriptor(data['scene'],path.parent)
        visiting.remove(str(path))

    visit(receipt_path)
    if any(json.loads(Path(receipt_path).read_text()).get(k) for k in ('allow_advisory_card_geometry',)):
        hashed(Path(__file__).resolve().parents[1]/'config/workflow.json')
    hashed(source_path)  # The actual caller argument matters, especially for a reframe.
    return hashes


def verified_evidence(receipt_path, source_path, context, loader):
    state = _active.get()
    if state is None:
        return loader(receipt_path,source_path)[1]
    try:
        before = _dependencies(receipt_path,source_path)
        key = (state['namespace'],json.dumps(context,sort_keys=True),str(Path(receipt_path).resolve()),
               str(Path(source_path).resolve()),tuple(sorted(before.items())))
    except Exception:
        # Cache discovery never changes the original validator's error behavior.
        return loader(receipt_path,source_path)[1]
    with state['lock']:
        hit = state['entries'].get(key)
        if hit is not None:
            state['entries'].move_to_end(key)
            return deepcopy(hit)
    reads = {}
    token = _reads.set(reads)
    try:
        scene,evidence = loader(receipt_path,source_path)
    finally:
        _reads.reset(token)
    scene.close()
    try:
        after = _dependencies(receipt_path,source_path)
        if before == after and reads and all(before.get(path)==value for path,value in reads.items()):
            with state['lock']:
                state['entries'][key] = deepcopy(evidence)
                while len(state['entries']) > state['capacity']:
                    state['entries'].popitem(last=False)
    except Exception:
        pass  # A changed/unknown dependency prevents storage, never validation.
    return deepcopy(evidence)


def verified_replay(context, dependencies, verifier):
    """Reuse only a successful native replay inside this ephemeral proof session.

    The trusted caller supplies a fresh, exhaustive dependency enumerator. Schema
    discovery errors bypass caching and still run the strict native verifier.
    """
    state = _active.get()
    if state is None:
        return verifier()
    try:
        before = dependencies()
        key = ('native_card_replay', state['namespace'], json.dumps(context,sort_keys=True),
               tuple(sorted(before.items())))
    except Exception:
        return verifier()
    with state['lock']:
        hit=state['entries'].get(key)
        if hit is not None:
            state['entries'].move_to_end(key)
            return deepcopy(hit)
    result=verifier()  # Exceptions never become cache entries.
    try:
        if before == dependencies():
            with state['lock']:
                state['entries'][key]=deepcopy(result)
                while len(state['entries'])>state['capacity']:
                    state['entries'].popitem(last=False)
    except Exception:
        pass
    return result

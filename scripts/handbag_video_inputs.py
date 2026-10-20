"""Opt-in video-only choice of one or two authentic handbag originals as model inputs.

The plan's full ``handbag_identity`` stays the identity authority: it must still equal the adopted
review identity, and every canonical original is still authenticated against its local bytes. This
record only names which of those originals are sent to the video model, and the selected originals
alone must support every depicted view and visible feature. Facts about surfaces the video does not
show (for example a rear pocket or the lining of a closed bag) stay in the identity, unchanged, and
are never depicted. Plans without the record keep the historical all-references rule and bytes.
"""
import base64
import hashlib
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

KEY = 'handbag_video_inputs'
REVISION = 'handbag-selected-authentic-inputs-r1'
FIELDS = {'revision', 'identity_sha256', 'selected', 'visible_views', 'product_state', 'support_attestation'}
STATES = ('closed', 'open')
# Identity facts visible in every product-visible frame: at least one selected original must cite each.
ALWAYS_VISIBLE = ('color', 'material', 'hardware', 'branding')


def identity_sha256(identity):
    return hashlib.sha256(json.dumps(identity, sort_keys=True, ensure_ascii=False,
                                     separators=(',', ':')).encode()).hexdigest()


def record_sha256(record):
    return identity_sha256(record)


def validate(plan, product, views, shots):
    """Check the record against the already-authenticated full identity and the shot plan.

    ``product`` is the result of ``validate_handbag_identity`` (every canonical original verified)."""
    record = plan[KEY]
    if not isinstance(record, dict) or set(record) != FIELDS or record.get('revision') != REVISION:
        raise ValueError('Unknown handbag video input selection record')
    if record['identity_sha256'] != identity_sha256(plan['handbag_identity']):
        raise ValueError('Selected video inputs name another canonical handbag identity')
    canonical = {ref['id']: ref for ref in product['references']}
    selected = record['selected']
    if not isinstance(selected, list) or not 1 <= len(selected) <= 2:
        raise ValueError('Select one or two authentic handbag originals')
    ids = []
    for item in selected:
        if not isinstance(item, dict) or set(item) != {'id', 'path', 'sha256'}:
            raise ValueError('Selected original needs exactly id, path and sha256')
        ref = canonical.get(item['id'])
        if ref is None or item['id'] in ids or (item['path'], item['sha256']) != (ref['path'], ref['sha256']):
            raise ValueError('Selected original must be a distinct exact canonical reference')
        ids.append(item['id'])
    sent = [(r.get('path'), r.get('sha256')) for r in plan.get('references', [])]
    if sent != [(item['path'], item['sha256']) for item in selected]:
        raise ValueError('Video model inputs must be exactly the selected originals, in order')
    if record['visible_views'] != list(views) or len(set(views)) != len(views) or 'front' not in views:
        raise ValueError('Selected inputs must declare the planned views, including the branded front')
    covered = set().union(*(canonical[i]['views'] for i in ids))
    if not set(views) <= covered:
        raise ValueError('Selected originals do not show planned views: ' + ', '.join(sorted(set(views) - covered)))
    state = record['product_state']
    if state not in STATES or (state == 'closed') == ('interior' in views):
        raise ValueError('Product state must be closed without interior views, or open with an interior view')
    if not isinstance(record['support_attestation'], str) or len(record['support_attestation'].strip()) < 40:
        raise ValueError('Record why the selected originals support every depicted view and feature')
    facts = product['identity']
    def supported(field):  # r143: a depicted feature must cite a selected original; an unknown fact cites none
        fact = facts[field]
        return fact.get('status') != 'unknown' and bool(set(fact['reference_ids']) & set(ids))
    for field in ALWAYS_VISIBLE:
        if not supported(field):
            raise ValueError('No selected original shows the visible identity feature: ' + field)
    for shot in shots:
        if shot.get('product_presence') == 'absent':
            continue
        for name in ('handles', 'straps'):
            part = shot['components'][name]
            if part.get('boxes'):
                if not supported(name):
                    raise ValueError('No selected original shows the visible ' + name)
            elif not set(part['reference_ids']) <= set(ids):
                raise ValueError('Declared absence of ' + name + ' must rest on the selected originals')
    return ids


def prompt(record, product):
    """Opt-in text only; unmarked plans never call this."""
    canonical = {ref['id']: ref for ref in product['references']}
    images = '; '.join(f'image {n} = authentic original {item["id"]} ({", ".join(canonical[item["id"]]["views"])})'
                       for n, item in enumerate(record['selected'], 1))
    text = ('AUTHENTIC PRODUCT INPUTS: ' + images + '. These are the only identity images; '
            'every depicted view and part must match them. ')
    if record['product_state'] == 'closed':
        text += ('Keep the bag closed throughout, exactly as its authentic closure shows: never open it or reveal the interior. '
                 'Identity facts about surfaces not shown stay true but are never depicted or invented. ')
    else:
        text += 'Open the bag only as the authentic interior original shows; never invent hidden construction. '
    return text


IMAGES = KEY + '_payload_images'


def _image_sha256(part):
    """sha256 of one data-URL image input, or None for anything that is not exactly one."""
    try:
        if not isinstance(part, dict) or set(part) != {'type', 'image_url', 'role'} or part['type'] != 'image_url' \
                or part['role'] != 'reference_image' or not isinstance(part['image_url'], dict) or set(part['image_url']) != {'url'}:
            return None
        match = re.fullmatch(r'data:image/(?:jpeg|png);base64,([A-Za-z0-9+/=]+)', part['image_url']['url'])
        return hashlib.sha256(base64.b64decode(match.group(1), validate=True)).hexdigest() if match else None
    except (TypeError, ValueError, AttributeError):
        return None


def payload_images(content):
    """The sha256 of every input after the leading text, in order (None where an input is not a plain image)."""
    return [_image_sha256(part) for part in content[1:]]


def expected_images(plan, studio_sha256, creative_sha256, guide_sha256):
    """The whole image sequence: the selected originals, the selected studio, the optional creative original, the guide."""
    return ([item['sha256'] for item in plan[KEY]['selected']] + [studio_sha256]
            + ([creative_sha256] if creative_sha256 else []) + [guide_sha256])


def verify_payload(plan, content, studio_sha256, creative_sha256, guide_sha256):
    """The actual inputs must be one text, then exactly the expected images: no other, missing, extra or reordered input."""
    first = content[0] if isinstance(content, list) and content else None
    if not isinstance(first, dict) or set(first) != {'type', 'text'} or first['type'] != 'text':
        raise ValueError('Payload must start with its single text input')
    expected = expected_images(plan, studio_sha256, creative_sha256, guide_sha256)
    if not all(isinstance(d, str) and len(d) == 64 for d in expected):
        raise ValueError('Expected handbag video input hashes are incomplete')
    if payload_images(content) != expected:
        raise ValueError('Payload inputs must be exactly the selected originals, studio, optional creative original and guide')


def recheck(plan, root, current_identity, content, studio_sha256, creative_sha256, guide_sha256, composition_record):
    """Fresh check before the sole POST: same canonical identity, verified originals, whole input sequence and its record."""
    from product_types import validate_handbag_identity
    if plan.get('handbag_identity') != current_identity:
        raise ValueError('Video plan handbag identity differs from current reviewed identity')
    product = validate_handbag_identity(current_identity or {}, root, required_views=plan['handbag_views'])
    validate(plan, product, plan['handbag_views'], plan['shot_contract']['shots'])
    verify_payload(plan, content, studio_sha256, creative_sha256, guide_sha256)
    require_submitted(plan, composition_record, root)
    if composition_record[IMAGES] != payload_images(content):
        raise ValueError('Submitted composition does not record the actual payload inputs')


def composition(plan, content):
    """Replay record carried in the submitted composition: the record, its hash and the actual image inputs."""
    return {KEY: plan[KEY], KEY + '_sha256': record_sha256(plan[KEY]), IMAGES: payload_images(content)}


def declared_creative_sha256(plan, root):
    """The creative original a direct-input plan (inspiration_input_revision) sent, from its own pinned inspiration
    contract and selection manifest, never from the composition being checked; None when the plan sends none."""
    if not plan.get('inspiration_input_revision'):
        return None
    root = Path(root).resolve()

    def pinned(path, digest):
        path = path.resolve()
        if (not path.is_relative_to(root) or path.is_symlink() or not path.is_file()
                or hashlib.sha256(path.read_bytes()).hexdigest() != digest):
            raise ValueError('Pinned video inspiration contract or selection changed or missing')
        return json.loads(path.read_text())
    descriptor = plan.get('inspiration_review_contract') or {}
    contract_path = root / str(descriptor.get('path', ''))
    contract = pinned(contract_path, descriptor.get('sha256'))
    selection = contract.get('inspiration_selection') or {}
    manifest = pinned(contract_path.parent / str(selection.get('manifest_path', '')), selection.get('manifest_sha256'))
    digest = (manifest.get('selected') or {}).get('original_sha256')
    if not (isinstance(digest, str) and len(digest) == 64):
        raise ValueError('Pinned video inspiration selection names no creative original')
    return digest


def require_submitted(plan, composition_record, root=ROOT):
    """Export and final gate: the submitted composition must carry the same record, the same model inputs and the
    whole recorded image sequence (selected originals, its studio, its optional creative original, its guide)."""
    if not isinstance(composition_record, dict):
        raise ValueError('Submitted composition lacks the exact selected handbag video inputs')
    creative = composition_record.get('creative_input')
    studio = composition_record.get('studio_source')
    selected_studio = (plan.get('studio_selection') or {}).get('selected_sha256')
    if not isinstance(studio, dict) or studio.get('sha256') != selected_studio:
        raise ValueError('Submitted composition studio differs from the pinned plan studio selection')
    # The plan's own pinned selection, not the composition, says which creative original (if any) was sent.
    declared = declared_creative_sha256(plan, root)
    if (creative is not None if declared is None else (not isinstance(creative, dict) or creative.get('sha256') != declared)):
        raise ValueError('Submitted composition creative input differs from the pinned plan')
    expected = expected_images(plan, studio.get('sha256') if isinstance(studio, dict) else None,
                               creative.get('sha256') if isinstance(creative, dict) else None,
                               composition_record.get('guide_sha256'))
    if (composition_record.get(KEY) != plan[KEY]
            or composition_record.get(KEY + '_sha256') != record_sha256(plan[KEY])
            or composition_record.get('product_references') != plan.get('references')
            or (creative is not None and not isinstance(creative, dict))
            or not all(isinstance(d, str) and len(d) == 64 for d in expected)
            or composition_record.get(IMAGES) != expected):
        raise ValueError('Submitted composition lacks the exact selected handbag video inputs')


def load_submitted(plan_path):
    """The submitted composition beside a pinned plan, with its sha256; missing or unreadable holds."""
    path = plan_path.parent / 'submitted-composition.json'
    if not path.is_file():
        raise ValueError('Selected handbag video inputs need the submitted composition beside the plan')
    data = path.read_bytes()
    return json.loads(data), hashlib.sha256(data).hexdigest()


def export_replay(plan_path, plan, root=ROOT):
    """Export (build and render): an opted-in plan renders only against its replayed submitted composition."""
    if KEY not in plan:
        return {}
    composition_record, digest = load_submitted(plan_path)
    require_submitted(plan, composition_record, root)
    return {'submitted_composition_sha256': digest}

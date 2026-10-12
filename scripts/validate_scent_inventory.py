"""Read-only source-inventory continuity check. Not source truth, OCR or visual QA.
Input: pinned assessment/spec, selected source photo descriptors, and each rendered
layout receipt/image/source descriptor or an explicit missing member. Mappings are
reviewed manifest data: never infer synonyms, translate, union sources, or dedupe.
"""
import argparse, hashlib, json, unicodedata
from collections import Counter
from pathlib import Path

def require(ok, message):
    if not ok: raise ValueError(message)

def digest(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()

def read(pin):
    require(set(('path', 'sha256')) <= pin.keys(), 'Artifact requires exact path/hash')
    require(digest(pin['path']) == pin['sha256'], 'Artifact hash drift: ' + pin['path'])
    return json.loads(Path(pin['path']).read_text())

def norm(s):
    return unicodedata.normalize('NFC', s).casefold().strip()

def same(a, b, mappings, kind):
    if norm(a) == norm(b):
        return
    require(any((x.get('kind') == kind and x.get('from') == a and (x.get('to') == b) and x.get('reason') for x in mappings)), f'Unmapped {kind}: {a!r} -> {b!r}')

def validate(manifest):
    a = read(manifest['assessment'])
    a = a.get('patch', {}).get('scent_assessment', a)
    s = read(manifest['spec'])
    maps = manifest.get('mappings', [])
    require(s.get('assessment_revision') == a['revision'], 'Assessment revision mismatch')
    for field in ('product_name', 'concentration', 'size'):
        require(a['product'].get(field) and s['product'].get(field), 'Missing exact variant identity: ' + field)
        same(a['product'][field], s['product'][field], maps, 'product.' + field)
    selected = a['notes']
    if manifest.get('product_selection'):
        selected = [n for n in selected if n.get('product') == manifest['product_selection']]
        require(selected, 'Selected product has no attributed notes')
    ids = [n['id'] for n in selected]
    require(len(ids) == len(set(ids)), 'Ambiguous repeated IDs; use occurrence-specific IDs')
    expected = {n['id']: n for n in selected}
    flat = [(l['label'], n) for l in s['layers'] for n in l['notes']]
    require(Counter((n['id'] for _, n in flat)) == Counter(ids), 'Spec omitted/extra/duplicate note occurrence')
    tiers = {'top': 'HƯƠNG ĐẦU', 'heart': 'HƯƠNG GIỮA', 'base': 'HƯƠNG CUỐI', 'unlayered': 'CÁC NỐT HƯƠNG', 'untiered': 'CÁC NỐT HƯƠNG', 'unspecified': 'CÁC NỐT HƯƠNG', 'additional': 'NỐT HƯƠNG BỔ SUNG'}
    for label, n in flat:
        e = expected[n['id']]
        same(e['name'], n['english'], maps, 'note.name')
        same(e['name_vi'], n['label'], maps, 'note.label')
        same(tiers[e['tier']], label, maps, 'tier.label')
        require(e.get('source_url') and n.get('source_url') == e['source_url'], 'Unattributed or changed source URL')
        require(e.get('source_id') and n.get('source_id') == e['source_id'], 'Unattributed or changed source ID')
    photos = manifest.get('selected_photos', [])
    if photos: require(bool(manifest.get('job')), 'Selected photographs require exact job')
    wanted = {(p['id'], layout) for p in photos for layout in ('square-blur-r1', 'square-surround-r1')}
    byphoto = {p['id']: p for p in photos}
    require(len(byphoto) == len(photos), 'Duplicate photograph identity')
    covered = set()
    missing = []
    for card in manifest.get('cards', []):
        key = (card['photo_id'], card['layout'])
        require(key in wanted and key not in covered, 'Unknown/duplicate photo-layout member')
        covered.add(key)
        require(card['source'] == byphoto[card['photo_id']]['source'], 'Wrong photograph binding')
        require(digest(card['source']['path']) == card['source']['sha256'], 'Source bytes drift')
        if card.get('missing_reason'):
            require(not card.get('image'), 'Missing member cannot also claim image')
            missing.append(key)
            continue
        require(digest(card['image']['path']) == card['image']['sha256'], 'Rendered bytes drift')
        receipts = read(card['receipt'])
        receipts = receipts if isinstance(receipts, list) else [receipts]
        matches = [r for r in receipts if r.get('sha256') == card['image']['sha256'] and Path(r.get('path', '')).resolve() == Path(card['image']['path']).resolve()]
        require(len(matches) == 1, 'Exact rendered image receipt missing or ambiguous')
        r = matches[0]
        require(r.get('layout_version') == card['layout'], 'Rendered layout mismatch')
        require(r.get('profile') == 'square', 'Scent card must be square')
        receipt_prefix = 'source_receipt' if card['layout'] == 'square-surround-r1' else 'extension_receipt'
        source_receipt = read({'path': r[receipt_prefix + '_path'], 'sha256': r[receipt_prefix + '_sha256']})
        photo = byphoto[card['photo_id']]
        require(source_receipt.get('job') == manifest['job'], 'Rendered job mismatch')
        require(source_receipt.get('source_asset_id') == photo['id'], 'Rendered photograph identity mismatch')
        require(source_receipt['source']['sha256'] == photo['source']['sha256'] and Path(source_receipt['source']['path']).resolve() == Path(photo['source']['path']).resolve(), 'Rendered photograph source mismatch')
        if photo.get('role'): require(source_receipt.get('source_role') == photo['role'], 'Rendered photograph role mismatch')
        if r.get('job'): require(r['job'] == manifest['job'], 'Layout receipt job mismatch')
        if r.get('source_asset_id'): require(r['source_asset_id'] == photo['id'], 'Layout receipt photograph identity mismatch')
        if r.get('master_sha256'): require(r['master_sha256'] == photo['source']['sha256'], 'Layout receipt master mismatch')
        require(digest(source_receipt['scene']['path']) == source_receipt['scene']['sha256'], 'Card scene bytes drift')
        require(r.get('card_scene_sha256') == source_receipt['scene']['sha256'], 'Layout card scene mismatch')
        require(r.get('notes_spec_sha256') == manifest['spec']['sha256'], 'Render receipt not bound to selected spec')
        rendered = r['notes']
        require(Counter((n['id'] for n in rendered)) == Counter(ids), 'Rendered omission/extra/duplicate')
        specnotes = {n['id']: (label, n['label']) for label, n in flat}
        for n in rendered:
            require((n['tier'], n['label']) == specnotes[n['id']], 'Rendered label or tier changed')
            require(n.get('text_bounds'), 'No recorded label placement')
    require(covered == wanted, 'Unreported selected photograph/layout member')
    return {'inventory_continuity': 'pass', 'note_occurrences': len(ids), 'rendered_cards': len(covered) - len(missing), 'missing_cards': missing, 'family_complete': bool(photos) and (not missing), 'source_truth_and_native_visual_qa': 'not established by this check'}
if __name__ == '__main__':
    p = argparse.ArgumentParser()
    p.add_argument('manifest')
    args = p.parse_args()
    print(json.dumps(validate(json.loads(Path(args.manifest).read_text())), indent=2))

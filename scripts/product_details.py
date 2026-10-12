"""Source-bound handbag facts adapted to the existing two square card engines."""
import argparse
import copy
import hashlib
import json
import re
from pathlib import Path
from PIL import Image

REVISION = 'product-details-r1'
FIELDS = ('card_kind', 'product_type', 'product_key', 'product_details_spec', 'product_details_spec_sha256')
GROUPS = {'CHẤT LIỆU': {'material', 'color'},
          'THIẾT KẾ': {'handles', 'straps', 'construction'},
          'CHI TIẾT': {'hardware', 'branding', 'brand', 'model', 'variant'},
          'KÍCH THƯỚC': {'size'}}


JEWELRY_GROUPS = {'CHẤT LIỆU': {'material', 'color'},
                  'THIẾT KẾ': {'construction', 'closure'},
                  'CHI TIẾT': {'stones', 'branding', 'brand', 'model', 'variant'},
                  'KÍCH THƯỚC': {'size'}}


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def pinned(root, descriptor):
    root = Path(root).resolve()
    candidate = root / descriptor['path']
    if any(p.is_symlink() for p in (candidate, *candidate.parents) if p.is_relative_to(root)):
        raise ValueError('Symlinked product-detail evidence')
    path = candidate.resolve()
    if not path.is_relative_to(root) or sha(path) != descriptor['sha256']:
        raise ValueError('Product-detail evidence outside project or changed')
    return path


def supplemental_construction(spec, product, root):
    """Add card-only source attribution without rewriting generation identity."""
    descriptor = spec.get('supplemental_fact_evidence')
    if descriptor is None:
        return {}, None
    proof = json.loads(pinned(root, descriptor).read_text())
    allowed = {'revision', 'product_type', 'product_key', 'product', 'fact_id', 'identity_field',
               'source_value', 'value_vi', 'translation_review', 'base_reference_ids',
               'additional_reference_ids', 'supported_clause', 'references', 'source_binding', 'independent_review'}
    if set(proof) != allowed:
        raise ValueError('Unsupported supplemental attribution fields')
    field = product['identity']['construction']
    source = proof.get('source_binding') or {}
    review = proof.get('independent_review') or {}
    if (proof.get('revision') != 'product-detail-attribution-r1' or spec['product_type'] != 'handbag'
            or proof.get('product') != spec['product'] or proof.get('product_key') != spec['product_key']
            or proof.get('product_type') != spec['product_type'] or proof.get('fact_id') != 'construction'
            or proof.get('identity_field') != 'construction' or field.get('status') == 'unknown'
            or proof.get('source_value') != field['value'] or proof.get('value_vi') != field.get('value_vi')
            or proof.get('translation_review') != field.get('translation_review')
            or proof.get('base_reference_ids') != field['reference_ids']
            or not source.get('job') or not source.get('brief_revision') or not source.get('source_row')
            or not source.get('source_sha256') or not source.get('source_file_id')
            or review.get('approved') is not True or not review.get('reviewer') or not review.get('checked_at')
            or not review.get('observation') or proof.get('supported_clause') != 'curved rear slip pocket'
            or 'curved rear slip pocket' not in field['value'].casefold()):
        raise ValueError('Supplement may only correct exact existing construction attribution')
    refs = proof.get('references')
    if not isinstance(refs, list) or len(refs) != 1 or proof.get('additional_reference_ids') != [refs[0].get('id')]:
        raise ValueError('Supplement requires one explicit rear original')
    ref = refs[0]
    if ref.get('id') in {r['id'] for r in product['references']} or ref.get('views') != ['back']:
        raise ValueError('Supplement cannot replace canonical references or introduce other views')
    augmented = copy.deepcopy(product)
    augmented['references'].extend(refs)
    augmented['identity']['construction']['reference_ids'].extend(proof['additional_reference_ids'])
    from product_types import validate_product_identity
    validate_product_identity(augmented, root)
    for original in augmented['references']:
        pinned(root, {'path': original['path'], 'sha256': original['sha256']})
    receipt = ref.get('download_receipt')
    if not receipt or not all(r.get('download_receipt') == receipt for r in product['references']):
        raise ValueError('Supplement rear view must belong to the same original album')
    album = json.loads(pinned(root, receipt).read_text())
    files = {r['path']: r for r in album.get('files', [])}
    if not album.get('album_time') or not album.get('archive_sha256') or any(
            files.get(r['path'], {}).get('sha256') != r['sha256'] for r in augmented['references']):
        raise ValueError('Album receipt does not authenticate every same-variant original')
    if not ref.get('reviewed_at') or not ref.get('observation'):
        raise ValueError('Supplement rear original requires actual visual observation')
    return {ref['id']: ref}, proof


def load_spec(path, root):
    from product_types import validate_product_identity
    path = Path(path).resolve()
    spec = json.loads(path.read_text())
    if (spec.get('revision') != REVISION or spec.get('card_kind') != 'product_details'
            or spec.get('product_type') not in ('handbag', 'jewelry')
            or not re.fullmatch(r'[a-z0-9]+(?:-[a-z0-9]+)*', spec.get('product_key', ''))):
        raise ValueError('Invalid handbag product-details specification')
    product = json.loads(pinned(root, spec['product']).read_text())
    validate_product_identity(product, root)
    if product['product_type'] != spec['product_type']:
        raise ValueError('Detail specification and product category differ')
    groups = JEWELRY_GROUPS if spec['product_type'] == 'jewelry' else GROUPS
    refs = {r['id']: r for r in product['references']}
    supplemental, proof = supplemental_construction(spec, product, root)
    refs.update(supplemental)
    ids = set()
    if not spec.get('groups'):
        raise ValueError('At least one verified detail group is required')
    for group in spec['groups']:
        if group.get('label_vi') not in groups or not group.get('facts'):
            raise ValueError('Detail group needs Vietnamese heading and facts')
        for fact in group['facts']:
            field = product['identity'].get(fact.get('identity_field'))
            if (not field or fact.get('identity_field') not in groups[group['label_vi']]
                    or not fact.get('label_vi') or not re.fullmatch(r'[a-z0-9-]+', fact.get('id', ''))
                    or fact['id'] in ids or not fact.get('reference_ids')
                    or not set(fact['reference_ids']).issubset(field['reference_ids'] +
                        (proof['additional_reference_ids'] if proof and fact.get('id') == 'construction' and fact.get('identity_field') == 'construction' else []))):
                raise ValueError('Unsupported, duplicate or unreferenced product fact')
            if proof and fact.get('id') == 'construction' and fact['reference_ids'] != proof['base_reference_ids'] + proof['additional_reference_ids']:
                raise ValueError('Construction correction must retain original coverage and add rear evidence')
            translation = field.get('translation_review', {})
            if (not field.get('value_vi') or fact['label_vi'] != field['value_vi']
                    or translation.get('source_value') != field['value']
                    or translation.get('value_vi') != field['value_vi']
                    or translation.get('independent_review') is not True
                    or not translation.get('reviewer') or not translation.get('checked_at')):
                raise ValueError('Displayed Vietnamese fact needs exact independently reviewed translation')
            ids.add(fact['id'])
            illustration = fact.get('illustration')
            if illustration:
                ref = refs.get(illustration.get('reference_id'))
                if (not ref or ref['id'] not in fact['reference_ids']
                        or ref['permitted_use'] not in {'licensed_reuse', 'user_supplied'}
                        or not ref.get('rights_evidence')):
                    raise ValueError('Reference-only imagery cannot illustrate product details')
                box = illustration.get('box')
                with Image.open(Path(root) / ref['path']) as im:
                    if (not isinstance(box, list) or len(box) != 4 or any(type(x) is not int for x in box)
                            or not 0 <= box[0] < box[2] <= im.width or not 0 <= box[1] < box[3] <= im.height):
                        raise ValueError('Detail crop must lie within the exact authorized reference')
    if proof and 'construction' not in ids:
        raise ValueError('Supplement must bind an existing rendered construction fact')
    return spec, product, refs


def metadata(spec_path, spec, root):
    return {'card_kind': 'product_details', 'product_type': spec['product_type'], 'product_key': spec['product_key'],
            'product_details_spec': str(Path(spec_path).resolve().relative_to(Path(root).resolve())),
            'product_details_spec_sha256': sha(spec_path),
            **({'supplemental_fact_evidence': spec['supplemental_fact_evidence']} if spec.get('supplemental_fact_evidence') else {})}


def compile_spec(spec_path, output_dir, root):
    root = Path(root).resolve(); spec_path = Path(spec_path).resolve(); output = Path(output_dir).resolve()
    if not output.is_relative_to(root) or output.exists():
        raise ValueError('Use a new project-local immutable details output directory')
    spec, product, refs = load_spec(spec_path, root)
    output.mkdir(parents=True)
    layers = []; descriptions = {**metadata(spec_path, spec, root), 'notes': {}}
    for group in spec['groups']:
        notes = []
        for fact in group['facts']:
            illustration = fact.get('illustration')
            if illustration:
                with Image.open(root / refs[illustration['reference_id']]['path']) as im:
                    icon = im.convert('RGBA').crop(illustration['box'])
            else:
                icon = Image.new('RGBA', (1, 1), (0, 0, 0, 0))
            iconpath = output / (fact['id'] + '.png'); icon.save(iconpath)
            notes.append({'id': fact['id'], 'label': fact['label_vi'], 'png': str(iconpath.relative_to(root)),
                          'illustration_kind': 'reference_crop' if illustration else 'text_only'})
            descriptions['notes'][fact['id']] = {'text': product['identity'][fact['identity_field']]['value'],
                'label_vi': fact['label_vi'], 'source_url': refs[fact['reference_ids'][0]]['url'],
                'basis': 'product_detail', 'identity_field': fact['identity_field'], 'reference_ids': fact['reference_ids']}
        layers.append({'label': group['label_vi'], 'notes': notes})
    compiled = {**metadata(spec_path, spec, root), 'title': 'CHI TIẾT SẢN PHẨM',
                'subtitle': product.get('name', spec['product_key']), 'layers': layers, 'descriptions': descriptions,
                'palette': spec.get('palette', {})}
    destination = output / 'product-details-compiled.json'
    destination.write_text(json.dumps(compiled, ensure_ascii=False, indent=2) + '\n')
    validate_renderer(layers, descriptions, root)
    return destination


def validate_renderer(layers, descriptions, root):
    path = pinned(root, {'path': descriptions['product_details_spec'], 'sha256': descriptions['product_details_spec_sha256']})
    spec, product, refs = load_spec(path, root)
    if any(descriptions.get(k) != v for k, v in metadata(path, spec, root).items()):
        raise ValueError('Product-details category or identity differs')
    if len(layers) != len(spec['groups']):
        raise ValueError('Product-detail groups changed or omitted')
    expected_ids = set()
    for layer, group in zip(layers, spec['groups']):
        if layer['label'] != group['label_vi'] or len(layer['notes']) != len(group['facts']):
            raise ValueError('Product-detail grouping changed')
        for note, fact in zip(layer['notes'], group['facts']):
            expected_ids.add(fact['id']); illustration = fact.get('illustration')
            if note['id'] != fact['id'] or note['label'] != fact['label_vi']:
                raise ValueError('Product-detail copy changed')
            expected = {'text': product['identity'][fact['identity_field']]['value'], 'label_vi': fact['label_vi'],
                        'source_url': refs[fact['reference_ids'][0]]['url'], 'basis': 'product_detail',
                        'identity_field': fact['identity_field'], 'reference_ids': fact['reference_ids']}
            if descriptions['notes'].get(fact['id']) != expected:
                raise ValueError('Product-detail factual evidence changed')
            with Image.open(Path(root) / note['png']) as im:
                actual = im.convert('RGBA')
                if illustration:
                    with Image.open(Path(root) / refs[illustration['reference_id']]['path']) as source:
                        expected_image = source.convert('RGBA').crop(illustration['box'])
                else:
                    expected_image = Image.new('RGBA', (1, 1), (0, 0, 0, 0))
                if (actual.size != expected_image.size or actual.tobytes() != expected_image.tobytes()
                        or note.get('illustration_kind') != ('reference_crop' if illustration else 'text_only')):
                    raise ValueError('Product-detail illustration is not the exact authorized crop')
    if set(descriptions.get('notes', {})) != expected_ids:
        raise ValueError('Product details must retain every verified fact')
    return {k: descriptions[k] for k in FIELDS}


def validate_category(record):
    if not (record.get('product_type') in ('handbag', 'jewelry') or record.get('card_kind')=='product_details' or any(k in record for k in FIELDS[2:])):
        return None
    if record.get('card_kind') != 'product_details' or record.get('product_type') not in ('handbag', 'jewelry'):
        raise ValueError('Unsupported product-details card category')
    if (not re.fullmatch(r'[a-z0-9]+(?:-[a-z0-9]+)*', record.get('product_key', ''))
            or not record.get('product_details_spec')
            or not re.fullmatch(r'[a-f0-9]{64}', record.get('product_details_spec_sha256', ''))):
        raise ValueError('Incomplete product-details metadata')
    return {k: record[k] for k in FIELDS}


def validate_source_identity(record, evidence, source_path, root):
    """A valid Bag B fact sheet cannot decorate an authenticated Bag A photo."""
    if validate_category(record) is None:
        return
    from image_request import verify_chain
    detail_path = pinned(root, {'path': record['product_details_spec'],
                                'sha256': record['product_details_spec_sha256']})
    _, product, _ = load_spec(detail_path, root)
    binding = evidence.get('original_binding')
    if not binding:
        raise ValueError('Handbag details require authenticated original photo binding')
    binding_path = pinned(root, binding)
    chain = verify_chain(binding_path, root=root, master_path=source_path,
                         expected_master_sha256=sha(source_path))
    category = record['product_type']
    original = chain['contract'].get(category + '_identity', {})
    # Optional display id/name are not identity evidence. Every authenticated
    # fact, translation review and reference record must otherwise match exactly.
    keys = ('product_type', 'identity', 'references')
    if (chain['contract'].get('product_type') != category
            or any(original.get(key) != product.get(key) for key in keys)):
        raise ValueError('Product-details identity differs from authenticated source handbag')
    spec = json.loads(detail_path.read_text())
    _, proof = supplemental_construction(spec, product, root)
    if proof and proof['source_binding'] != (chain['contract'].get('source_binding') or chain['contract'].get('source_schedule_binding')):
        raise ValueError('Supplement attribution belongs to a different source revision')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(); parser.add_argument('spec'); parser.add_argument('output_dir')
    parser.add_argument('--root', default=str(Path(__file__).resolve().parents[1]))
    args = parser.parse_args(); print(compile_spec(args.spec, args.output_dir, args.root))

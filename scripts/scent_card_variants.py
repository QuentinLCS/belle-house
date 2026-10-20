#!/usr/bin/env python3
"""Explicit dynamic product-photo selections for square blurred scent cards."""
import hashlib
import json
import re
from pathlib import Path
from scent_card_extension import load_extension
from scene_proof_cache import verified_evidence

REVISION = 'scent-card-variants-r1'
DESIGN = 'square-blur-r1'
SURROUND = 'square-surround-r1'
DESIGNS = {DESIGN, SURROUND}
DUAL_REVISION = 'scent-card-variants-r2'
DUAL_DESIGN = 'square-layouts-r1'


def card_key(record):
    return record.get('product_key') if record.get('card_kind') == 'product_details' else record.get('scent_key')


def card_metadata(record):
    from product_details import validate_category
    return validate_category(record)


def validate_detail_spec(record, root):
    metadata = card_metadata(record)
    if metadata is None:return
    if record.get('scent_key') or record.get('notes_product'):
        raise ValueError('Handbag details must not declare perfume scent identity')
    from product_details import validate_renderer
    path = inside_file(root, record['notes_spec'])
    if sha(path) != record['notes_spec_sha256']:raise ValueError('Product detail specification changed')
    compiled = json.loads(path.read_text())
    actual = validate_renderer(compiled['layers'], compiled['descriptions'], root)
    if metadata != actual or any(compiled.get(k) != v for k,v in metadata.items()):
        raise ValueError('Product detail variant metadata differs from exact facts')


def is_square_card(asset):
    return asset.get('scent_card_design') in DESIGNS


def variant_design(manifest, variant):
    return variant.get('layout_design') if manifest.get('revision') == DUAL_REVISION else manifest['design']

def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()

INK_FIELD = 'scent_card_ink_overrides'
INK_BINDING = 'scent_card_ink_binding'


def read_ink_json(path):
    # Preserve the legacy parser exactly when this optional contract is absent.
    raw=Path(path).read_text();parsed=json.loads(raw)
    def has_ink(value):
        if isinstance(value,dict):return any(key in (INK_FIELD,INK_BINDING) or has_ink(item) for key,item in value.items())
        if isinstance(value,list):return any(has_ink(item) for item in value)
        return False
    if not has_ink(parsed):return parsed
    def unique(pairs):
        result={}
        for key,value in pairs:
            if key in result:raise ValueError('Duplicate JSON key in ink-bound input: '+key)
            result[key]=value
        return result
    return json.loads(raw,object_pairs_hook=unique)


def ink_sha(value):
    return hashlib.sha256(json.dumps(value,sort_keys=True,ensure_ascii=False,separators=(',',':')).encode()).hexdigest()


def reject_common_ink(common):
    if INK_FIELD in common or INK_BINDING in common:
        raise ValueError('Ink overrides belong only to a new dual manifest variant')


def validate_variant_ink(manifest,variant,root):
    value=variant.get(INK_FIELD)
    if INK_FIELD not in variant:return None
    if value is None:raise ValueError('Null ink override is not a production change')
    if manifest.get('revision')!=DUAL_REVISION:raise ValueError('Ink overrides require dual variant manifest')
    from scent_card_blur import _validate_ink_overrides
    notes_path=inside_file(root,variant['notes_spec'])
    if sha(notes_path)!=variant['notes_spec_sha256']:raise ValueError('Ink-bound notes bytes changed')
    notes=read_ink_json(notes_path);value=_validate_ink_overrides(value,notes['layers'])
    forced=notes.get('palette',{}).get('logo_color')
    if 'logo' in value and forced in ('#000000','#FFFFFF') and forced!=value['logo']:
        raise ValueError('Variant logo ink conflicts with forced notes palette')
    return value


def validate_ink_spec(spec,spec_path=None):
    if INK_FIELD not in spec:
        if INK_BINDING in spec:raise ValueError('Stray ink binding without overrides')
        return None
    from compose_image_set import ROOT
    binding=spec.get(INK_BINDING)
    fields={'manifest','manifest_sha256','asset_id','override_sha256'}
    if not isinstance(binding,dict) or set(binding)!=fields:raise ValueError('Unbound ink override spec')
    manifest_path=inside_file(ROOT,binding['manifest'])
    if sha(manifest_path)!=binding['manifest_sha256']:raise ValueError('Ink-bound manifest changed')
    manifest=load_manifest(manifest_path)
    matches=[v for v in manifest['variants'] if v['asset_id']==binding['asset_id']]
    if len(matches)!=1:raise ValueError('Ink-bound asset is not a unique variant')
    variant=matches[0];value=validate_variant_ink(manifest,variant,ROOT)
    if value is None or value!=spec[INK_FIELD] or ink_sha(value)!=binding['override_sha256']:
        raise ValueError('Ink override differs from manifest-owned exact object')
    design=variant_design(manifest,variant)
    actual_design=SURROUND if 'source_receipt' in spec else spec.get('scent_card_layout_version')
    if actual_design!=design or spec.get('job')!=manifest['job']:
        raise ValueError('Ink-bound job or layout differs')
    source_key='source' if design==SURROUND else 'notes_source'
    source=(spec[source_key]['path'] if design==SURROUND else spec[source_key])
    digest=(spec[source_key]['sha256'] if design==SURROUND else spec.get('notes_source_sha256'))
    slug=(spec.get('variant') if design==SURROUND else spec.get('notes_photo_variant'))
    asset=(spec.get('source_asset_id') if design==SURROUND else spec.get('notes_source_asset_id'))
    role=(spec.get('source_role') if design==SURROUND else spec.get('notes_source_photo_role'))
    receipt_key='source_receipt' if design==SURROUND else 'notes_extension_receipt'
    expected_receipt='source_receipt' if design==SURROUND else 'extension_receipt'
    if (Path(source).resolve()!=(ROOT/variant['source_path']).resolve() or digest!=variant['master_sha256'] or
            slug!=variant['variant'] or asset!=variant['source_asset_id'] or role!=variant['source_photo_role'] or
            Path(spec['notes_spec']).resolve()!=(ROOT/variant['notes_spec']).resolve() or
            Path(spec[receipt_key]).resolve()!=(ROOT/variant[expected_receipt]).resolve()):
        raise ValueError('Ink-bound source, notes or receipt identity differs')
    if design==SURROUND and card_key(spec)!=card_key(variant):raise ValueError('Ink-bound scent identity differs')
    if sha(Path(source))!=digest or sha(Path(spec[receipt_key]))!=variant[expected_receipt+'_sha256']:
        raise ValueError('Ink-bound exact source or receipt bytes changed')
    resolved=dict(binding)
    if spec_path is not None:
        if read_ink_json(spec_path)!=spec:raise ValueError('Ink-bound spec differs from exact file')
        resolved.update(spec_path=str(Path(spec_path).resolve()),spec_sha256=sha(spec_path))
    return resolved


def validate_renderer_ink(value,binding,preflight,design):
    if not isinstance(binding,dict):raise ValueError('Renderer ink requires a bound spec')
    if not preflight and not binding.get('spec_path'):raise ValueError('Actual rendering requires exact ink-bound spec file')
    if binding.get('spec_path'):
        path=Path(binding['spec_path'])
        if sha(path)!=binding.get('spec_sha256'):raise ValueError('Renderer ink spec bytes changed')
        spec=read_ink_json(path)
        if spec.get(INK_FIELD)!=value or validate_ink_spec(spec,path)!=binding:raise ValueError('Renderer ink binding differs')
        actual=SURROUND if 'source_receipt' in spec else spec.get('scent_card_layout_version')
        if actual!=design:raise ValueError('Renderer ink bound to wrong layout')
        return spec
    else:
        from compose_image_set import ROOT
        manifest_path=inside_file(ROOT,binding['manifest'])
        if sha(manifest_path)!=binding['manifest_sha256']:raise ValueError('Preflight ink manifest changed')
        manifest=load_manifest(manifest_path)
        matches=[v for v in manifest['variants'] if v['asset_id']==binding['asset_id'] and variant_design(manifest,v)==design]
        if len(matches)!=1 or matches[0].get(INK_FIELD)!=value or ink_sha(value)!=binding['override_sha256']:
            raise ValueError('Preflight ink object differs')


def load_manifest(path):
    data = read_ink_json(path)
    reject_common_ink(data)
    dual = data.get('revision') == DUAL_REVISION
    if not data.get('job') or (not dual and (data.get('revision') != REVISION or data.get('design') != DESIGN)):
        raise ValueError('Invalid square scent-card manifest')
    if dual and (data.get('design') != DUAL_DESIGN or data.get('layouts') != [DESIGN, SURROUND]):
        raise ValueError('Dual manifest must explicitly require both supported layouts')
    advisory = data.get('advisory_existing_outputs', False)
    if not isinstance(advisory, bool): raise ValueError('Advisory existing-output flag must be boolean')
    missing = data.get('missing_variants', [])
    if not isinstance(missing, list): raise ValueError('Missing variants must be an array')
    if missing and not advisory: raise ValueError('Missing variants require explicit advisory release manifest')
    if advisory and (not dual or not isinstance(missing, list) or not missing):
        raise ValueError('Advisory manifest requires explicit missing dual variants')
    variants = data.get('variants')
    missing_all=data.get('all_scent_cards_missing',False)
    from photo_set import LEGACY_SOURCE_ROLES,SOURCE_ROLES,FIFTH_SOURCE_ROLES
    all_roles={'three-photos-legacy-r1':LEGACY_SOURCE_ROLES,'four-photos-r1':SOURCE_ROLES,'five-photos-r1':FIFTH_SOURCE_ROLES}.get(data.get('photo_set_revision'),SOURCE_ROLES)
    all_scents={card_key(v) for v in missing}
    expected_all_count=len(all_roles)*2*len(all_scents) if data.get('photo_set_revision') in {'three-photos-legacy-r1','four-photos-r1','five-photos-r1'} else 8
    if type(missing_all) is not bool or (missing_all and (not dual or not advisory or variants!=[] or len(missing)!=expected_all_count)):
        raise ValueError('All-missing cards require exact explicit source/layout membership and no rendered output')
    if not isinstance(variants, list) or (not variants and not missing_all) or any(not isinstance(v, dict) for v in variants):
        raise ValueError('At least one explicitly selected photograph is required')
    for key in ('asset_id', 'format_family'):
        values = [v.get(key) for v in variants]
        if any(not isinstance(v, str) or not v for v in values) or len(set(values)) != len(values):
            raise ValueError('Missing or duplicate variant field: ' + key)
    from compose_image_set import ROOT
    for item in variants:
        validate_variant_ink(data,item,ROOT)
        validate_detail_spec(item,ROOT)
    # Normalize differing notes paths only for fully pinned r81 pairs. A missing
    # layout with the same literal path retains the historical identity behavior.
    pair_members = {}
    for member in [*variants, *missing]:
        pair_members.setdefault((card_key(member) or '',member.get('source_asset_id')),[]).append(member)
    byte_pairs = {key for key,members in pair_members.items() if len({m.get('notes_spec') for m in members}) > 1 and all(m.get('logo_placement_spec') for m in members)}
    seen_slugs, seen_sources, sources = set(), set(), {}
    for item in variants:
        design = variant_design(data, item)
        if design not in DESIGNS or (not dual and design != DESIGN):
            raise ValueError('Unsupported variant layout design')
        from card_coverage import valid_source_variant
        if not valid_source_variant(ROOT,item):
            raise ValueError('Variant must be a stable filename-safe slug or exact pinned r81 studio_alt source')
        source_id = item.get('source_asset_id')
        if not isinstance(source_id, str) or not source_id:
            raise ValueError('Source asset identity required')
        scent_key = card_key(item) or ''
        if dual:
            if not isinstance(scent_key, str) or not re.fullmatch(r'[a-z0-9]+(?:-[a-z0-9]+)*', scent_key):
                raise ValueError('Dual variants require an explicit stable scent_key')
            if not isinstance(item.get('notes_spec'), str) or not item['notes_spec'] or not isinstance(item.get('notes_spec_sha256'), str) or not re.fullmatch(r'[a-f0-9]{64}', item['notes_spec_sha256']):
                raise ValueError('Dual variants require an exact scent specification binding')
        slug_key, source_key = (design, scent_key, item['variant']), (design, scent_key, source_id)
        if slug_key in seen_slugs or source_key in seen_sources:
            raise ValueError('Missing or duplicate photograph/variant within a layout')
        seen_slugs.add(slug_key); seen_sources.add(source_key)
        if item.get('source_photo_role') not in {'hero', 'studio', 'extra', 'studio_alt', 'studio_fifth'}:
            raise ValueError('Variant must name its source photograph role')
        receipt = 'extension_receipt' if design == DESIGN else 'source_receipt'
        for key in ('master_sha256', receipt + '_sha256'):
            if not isinstance(item.get(key), str) or not re.fullmatch(r'[a-f0-9]{64}', item[key]):
                raise ValueError('Exact evidence hash required: ' + key)
        if not isinstance(item.get('source_path'), str) or not item['source_path'] or not isinstance(item.get(receipt), str) or not item[receipt]:
            raise ValueError('Source and derivation receipt paths required')
        identity = tuple(item[k] for k in ('variant', 'source_path', 'master_sha256', 'source_photo_role'))
        if dual:
            from fixed_card_logo_verify import notes_identity
            identity += (notes_identity(ROOT,item) if (scent_key,source_id) in byte_pairs else item['notes_spec'], item['notes_spec_sha256'], item.get('notes_product'), card_metadata(item))
        prior = sources.setdefault((scent_key, source_id), {'identity': identity, 'designs': set()})
        if prior['identity'] != identity:
            raise ValueError('Paired layouts must use the same original photograph and variant')
        prior['designs'].add(design)
    if advisory:
        all_ids = {v['asset_id'] for v in variants}; all_families = {v['format_family'] for v in variants}
        for item in missing:
            if not isinstance(item, dict) or item.get('status') != 'blocked' or item.get('path') or item.get('sha256'):
                raise ValueError('Missing variant must explicitly have no rendered output')
            if not isinstance(item.get('error'), str) or not item['error'].strip():
                raise ValueError('Missing variant must retain its production failure')
            for key in ('asset_id', 'format_family'):
                value = item.get(key); used = all_ids if key == 'asset_id' else all_families
                if not isinstance(value, str) or not value or value in used: raise ValueError('Missing variant identity overlaps or duplicates')
                used.add(value)
            design = item.get('layout_design'); scent_key = card_key(item); source_id = item.get('source_asset_id')
            if design not in DESIGNS or not isinstance(scent_key, str) or not re.fullmatch(r'[a-z0-9]+(?:-[a-z0-9]+)*', scent_key):
                raise ValueError('Missing variant needs exact layout and scent identity')
            if not isinstance(source_id, str) or not source_id: raise ValueError('Missing variant source identity required')
            from card_coverage import valid_source_variant
            if not valid_source_variant(ROOT,item,variants):
                raise ValueError('Missing variant slug or authenticated rendered source spelling required')
            if item.get('source_photo_role') not in {'hero','studio','extra','studio_alt','studio_fifth'}: raise ValueError('Missing variant source role required')
            for key in ('master_sha256','notes_spec_sha256'):
                if not isinstance(item.get(key), str) or not re.fullmatch(r'[a-f0-9]{64}', item[key]): raise ValueError('Missing variant exact hash required')
            for key in ('source_path','notes_spec'):
                if not isinstance(item.get(key), str) or not item[key]: raise ValueError('Missing variant source path required')
            for field, digest in (('source_path','master_sha256'),('notes_spec','notes_spec_sha256')):
                if sha(inside_file(ROOT,item[field])) != item[digest]: raise ValueError('Missing variant source or notes changed')
            slug_key, source_key = (design,scent_key,item['variant']), (design,scent_key,source_id)
            if slug_key in seen_slugs or source_key in seen_sources: raise ValueError('Missing variant duplicates selected photograph')
            seen_slugs.add(slug_key);seen_sources.add(source_key)
            validate_detail_spec(item,ROOT)
            from fixed_card_logo_verify import notes_identity
            identity = tuple(item[k] for k in ('variant','source_path','master_sha256','source_photo_role')) + (notes_identity(ROOT,item) if (scent_key,source_id) in byte_pairs else item['notes_spec'],item['notes_spec_sha256'],item.get('notes_product'),card_metadata(item))
            prior = sources.setdefault((scent_key,source_id), {'identity':identity,'designs':set()})
            if prior['identity'] != identity: raise ValueError('Missing variant source differs from rendered pair')
            prior['designs'].add(design)
    if dual and any(source['designs'] != DESIGNS for source in sources.values()):
        raise ValueError('Every selected photograph requires both layouts')
    if missing_all and ({(card_key(v),v['source_photo_role'],v['layout_design']) for v in missing} !=
            {(scent,role,design) for scent in all_scents for role in all_roles for design in DESIGNS}):
        raise ValueError('All-missing cards must retain both layouts of every exact scent and photograph role')
    return data


def missing_card_coverage(selected, root):
    """Authenticate absent cards for advisory release of actual four-photo outputs."""
    from media_qa import advisory_enabled
    from photo_set import ASSET_ROLES, FIFTH_ASSET_ROLES
    import image_request
    root=Path(root)
    if not advisory_enabled(json.loads((root/'config/workflow.json').read_text())):
        raise ValueError('Missing-card photo delivery requires live advisory authorization')
    if any(a.get('role')=='notes' for a in selected):
        raise ValueError('Missing-all manifest cannot replace an existing selected card')
    roles = FIFTH_ASSET_ROLES if any(a.get('role') == 'studio_fifth' for a in selected) else ASSET_ROLES
    photos=[a for a in selected if a.get('role') in roles]
    if len(photos)!=len(roles) or {a['role'] for a in photos}!=set(roles):
        raise ValueError('Missing-card delivery requires four selected actual photograph masters')
    descriptor=photos[0].get('missing_scent_cards_manifest')
    if (not isinstance(descriptor,dict) or set(descriptor)!={'path','sha256'}
            or any(a.get('missing_scent_cards_manifest')!=descriptor for a in photos)):
        raise ValueError('All photograph primaries must bind the same exact missing-card manifest')
    path=inside_file(root,descriptor['path'])
    if sha(path)!=descriptor['sha256']:raise ValueError('Missing-card manifest bytes changed')
    manifest=load_manifest(path)
    if manifest.get('all_scent_cards_missing') is not True:
        raise ValueError('Explicit all-missing card manifest required')
    review=json.loads((root/'data/state/reviews'/f"{manifest['job']}.json").read_text())
    queue=json.loads((root/'data/queue.json').read_text())
    current_jobs=[j for j in queue.get('jobs',[]) if j.get('id')==manifest['job']]
    if len(current_jobs)!=1 or not current_jobs[0].get('brief_revision'):
        raise ValueError('Missing-card manifest current source revision unavailable')
    # Handbag compilation binds an exact verified-details spec, not fragrance revisions.
    types={x['product_type'] for x in (review,current_jobs[0]) if 'product_type' in x}
    detail_category = 'jewelry' if 'jewelry' in types else 'handbag'
    handbag=bool(types & {'handbag','jewelry'}) or any(v.get('card_kind')=='product_details' for v in manifest['missing_variants'])
    detail_product=None
    if handbag:
        if types!={detail_category}:raise ValueError('Missing handbag cards require explicit consistent current category')
        from product_details import pinned,load_spec
        assessment=review.get('product_details_assessment') or {}
        if (not isinstance(assessment,dict) or not isinstance(assessment.get('path'),str)
                or not assessment['path'] or not re.fullmatch(r'[a-f0-9]{64}',str(assessment.get('sha256','')))):
            raise ValueError('Missing handbag cards need current exact detail assessment')
        detail_path=pinned(root,assessment)
        _,detail_product,_=load_spec(detail_path,root)
        keys=('product_type','identity','references')
        if any((review.get(detail_category + '_identity') or {}).get(k)!=detail_product.get(k) for k in keys):
            raise ValueError('Missing handbag details differ from current verified identity')
    else:
        assessment=(review.get('scent_assessment') or {}).get('revision')
        if not assessment:raise ValueError('Missing-card manifest needs current source assessment')
    for v in manifest['missing_variants']:
        notes=json.loads(inside_file(root,v['notes_spec']).read_text())
        failure=v.get('failure_evidence') or {}
        if handbag:
            if (v.get('card_kind')!='product_details' or v.get('product_type')!=detail_category
                    or inside_file(root,v.get('product_details_spec',''))!=detail_path
                    or v.get('product_details_spec_sha256')!=assessment.get('sha256')):
                raise ValueError('Missing handbag detail assessment is stale or mismatched')
        if ((not handbag and notes.get('assessment_revision')!=assessment) or not isinstance(failure.get('error_type'),str)
                or not failure['error_type'] or any(failure.get(k)!=v.get(k) for k in ('error','layout_design','source_photo_role','master_sha256','notes_spec','notes_spec_sha256'))):
            raise ValueError('Missing-card failure or notes assessment is stale or unauthenticated')
    for a in photos:
        chain=image_request.verify_chain(a.get('generation_binding'),root=root,expected_master_sha256=a.get('master_sha256'))
        role='studio' if a['role']=='detail' else a['role']
        if (chain['job']!=manifest['job'] or chain['role']!=role or chain['contract_revision'] not in ({'scene-contract-r4','scene-contract-r5'} if 'studio_fifth' in roles else {'scene-contract-r4'})
                or (chain['contract'].get('source_schedule_binding') or {}).get('brief_revision')!=current_jobs[0]['brief_revision']):
            raise ValueError('Missing-card manifest photograph source scope differs')
        if not handbag and chain['contract'].get('product_type') in ('handbag','jewelry'):
            raise ValueError('Handbag photograph cannot use perfume missing-card evidence')
        if handbag and (chain['contract'].get('product_type')!=detail_category or any(
                (chain['contract'].get(detail_category + '_identity') or {}).get(k)!=detail_product.get(k)
                for k in ('product_type','identity','references'))):
            raise ValueError('Missing handbag details differ from authenticated photograph identity')
        entries=[v for v in manifest['missing_variants'] if v['source_photo_role']==role]
        if any(inside_file(root,v['source_path'])!=(root/chain['master_path']).resolve() for v in entries):
            raise ValueError('Missing-card failure uses another native photograph')
    selected_photo_coverage(manifest,photos,root)
    return manifest


def selected_photo_coverage(manifest, selected, root=None):
    """Bind a future four-photo card family to all selected ordinary masters.

    Explicit blocked variants are accounted for but remain missing outputs; an
    omitted source cannot silently reduce the required family to six cards.
    """
    from photo_set import ASSET_ROLES, FIFTH_ASSET_ROLES
    handbag = any(v.get('card_kind') == 'product_details' for v in manifest.get('variants', []))
    if not any(a.get('role') == 'studio_alt' for a in selected) and not handbag:
        return [dict(v) for v in manifest.get('missing_variants', [])]
    entries = [*manifest['variants'], *manifest.get('missing_variants', [])]
    scents = {card_key(entry) for entry in entries}
    if not scents or None in scents or '' in scents:
        raise ValueError('Four-photo card coverage requires explicit selected scent keys')
    fourth = next((a for a in selected if a.get('role') == ('studio_fifth' if any(x.get('role') == 'studio_fifth' for x in selected) else 'studio_alt')), None)
    if fourth is None:raise ValueError('Handbag details require all four selected photographs')
    if root is not None and fourth.get('generation_binding'):
        import image_request
        chain = image_request.verify_chain(fourth['generation_binding'], root=root,
                                          expected_master_sha256=fourth.get('master_sha256'))
        if chain['contract'].get('photo_set_expansion'):
            from photo_set_expansion import validate as validate_expansion
            plan = validate_expansion(chain['contract'], Path(root)/chain['contract_path'], root)
            if scents != set(plan['required_scent_keys']):
                raise ValueError('Expanded cards must preserve every scent from the pinned retained manifest')
    expected = {}
    selected_roles = FIFTH_ASSET_ROLES if any(a.get('role') == 'studio_fifth' for a in selected) else ASSET_ROLES
    for role in selected_roles:
        candidates = [a for a in selected if a.get('role') == role]
        if len(candidates) != 1 or not candidates[0].get('master_sha256'):
            raise ValueError('Four-photo card coverage needs one selected master for ' + role)
        source_role = 'studio' if role == 'detail' else role
        for scent in scents:
            for design in DESIGNS:
                expected[(scent, source_role, design)] = candidates[0]['master_sha256']
    actual = {}
    for entry in entries:
        key = (card_key(entry), entry['source_photo_role'], variant_design(manifest, entry))
        if key in actual:
            raise ValueError('Four-photo card coverage has duplicate scent/source/layout')
        actual[key] = entry['master_sha256']
    if actual != expected:
        raise ValueError('Four-photo card coverage must account for both layouts of every selected master')
    return [dict(v) for v in manifest.get('missing_variants', [])]


def inside_file(root, relative):
    if not isinstance(relative, str) or not relative:
        raise ValueError('Evidence path is required')
    path = (root / relative).resolve()
    if not path.is_relative_to(root) or not path.is_file():
        raise ValueError('Evidence must exist inside the project')
    return path


def delivered_file(root, relative, expected_sha256=None):
    """(recorded path, content path) of a delivered output. The recorded path is what receipts compare; the content
    path is the local file or, once cleanup removed it, its verified exact Drive copy (delivered_bytes)."""
    if not isinstance(relative, str) or not relative:
        raise ValueError('Evidence path is required')
    root = Path(root).resolve()
    path = (root / relative).resolve()
    if not path.is_relative_to(root):
        raise ValueError('Evidence must exist inside the project')
    if path.is_file():
        return path, path
    import delivered_bytes
    return path, delivered_bytes.physical(root, path, expected_sha256)


def verify_card_asset(root, asset, job_id=None):
    if asset.get('logo_relocation_receipt'):
        from scent_card_logo_relocation import verify
        return verify(root, asset, job_id)
    root = Path(root).resolve()
    design = asset.get('scent_card_design')
    if design not in DESIGNS or asset.get('role') != 'notes':
        raise ValueError('Not a supported square scent-card asset')
    if asset.get('export_profile') != 'square' or asset.get('required_export_profiles') != ['square']:
        raise ValueError('Square scent cards require square only')
    manifest_path = inside_file(root, asset['variant_manifest'])
    if sha(manifest_path) != asset.get('variant_manifest_sha256'):
        raise ValueError('Variant manifest changed')
    manifest = load_manifest(manifest_path)
    job_id = manifest['job'] if job_id is None else job_id
    if manifest['job'] != job_id:
        raise ValueError('Variant manifest belongs to a different job')
    matches = [v for v in manifest['variants'] if v['asset_id'] == asset.get('asset_id')]
    if len(matches) != 1:
        raise ValueError('Asset is not a unique nominated variant')
    variant = matches[0]
    if variant_design(manifest, variant) != design:
        raise ValueError('Asset design differs from its manifest variant')
    for key in ('source_asset_id','source_photo_role','master_sha256','format_family'):
        if variant[key] != asset.get(key):
            raise ValueError('Variant binding differs: ' + key)
    if variant['variant'] != asset.get('photo_variant'):
        raise ValueError('Variant slug differs')
    dual = manifest.get('revision') == DUAL_REVISION
    if dual:
        for key in (('product_key' if variant.get('card_kind')=='product_details' else 'scent_key'), 'notes_spec', 'notes_spec_sha256'):
            if variant[key] != asset.get(key):
                raise ValueError('Scent specification binding differs: ' + key)
        if variant.get('notes_product') != asset.get('notes_product'):
            raise ValueError('Scent delivery product binding differs')
        if sha(inside_file(root, variant['notes_spec'])) != variant['notes_spec_sha256']:
            raise ValueError('Scent specification bytes changed')
    receipt_key = 'extension_receipt' if design == DESIGN else 'source_receipt'
    receipt_path = inside_file(root, variant[receipt_key])
    if sha(receipt_path) != variant[receipt_key + '_sha256']:
        raise ValueError('Derivation receipt changed')
    source_path = inside_file(root, variant['source_path'])
    if sha(source_path) != variant['master_sha256']:
        raise ValueError('Original photograph changed')
    if design == DESIGN:
        evidence = verified_evidence(receipt_path, source_path,
            {'job':job_id,'qa_context':(asset.get('qa') or {}).get('context'),'validator':DESIGN},load_extension)
    else:
        from scent_card_surround import verify_source
        evidence = verified_evidence(receipt_path, source_path,
            {'job':job_id,'qa_context':(asset.get('qa') or {}).get('context'),'validator':SURROUND},
            lambda receipt, source: verify_source(root, receipt, source))
    for key, expected in [('job',job_id),('variant',variant['variant']),('source_asset_id',variant['source_asset_id']),('source_role',variant['source_photo_role']),('master_sha256',variant['master_sha256'])]:
        if evidence.get(key) != expected:
            raise ValueError('Derivation binding differs: ' + key)
    if evidence['card_scene_sha256'] != asset.get('card_scene_sha256'):
        raise ValueError('Rendered scene hash differs')
    if card_metadata(variant):
        from product_details import validate_source_identity
        validate_source_identity(variant, evidence, source_path, root)
    layout_path = inside_file(root, asset['layout_receipt'])
    if sha(layout_path) != asset.get('layout_receipt_sha256'):
        raise ValueError('Layout receipt changed')
    records = json.loads(layout_path.read_text())
    if not isinstance(records,list) or any(not isinstance(r,dict) for r in records):
        raise ValueError('Layout receipt must contain records')
    hits = [r for r in records if r.get('sha256') == (asset.get('file') or {}).get('sha256',asset.get('sha256'))]
    if len(hits) != 1:
        raise ValueError('Layout receipt must bind this exact output once')
    record = hits[0]
    detail_meta=card_metadata(variant)
    if card_metadata(asset)!=detail_meta or card_metadata(record)!=detail_meta:
        raise ValueError('Product card category or source facts differ across manifest, asset and layout')
    validate_detail_spec(variant,root)
    if record.get('layout_version') != design or record.get('profile') != 'square':
        raise ValueError('Layout receipt must identify the exact square design')
    if record.get(receipt_key + '_sha256') != variant[receipt_key + '_sha256']:
        raise ValueError('Layout receipt used a different extension receipt')
    if record.get('scene_sha256') != variant['master_sha256'] or record.get('card_scene_sha256') != evidence['card_scene_sha256']:
        raise ValueError('Layout receipt does not bind both original source and extended scene')
    if dual and record.get('notes_spec_sha256') != variant['notes_spec_sha256']:
        raise ValueError('Layout used a different scent specification')
    expected=variant.get(INK_FIELD)
    if expected is None:
        if INK_FIELD in record or 'ink_binding' in record:raise ValueError('Unmanifested rendered ink override')
    else:
        binding=record.get('ink_binding')
        if record.get(INK_FIELD)!=expected or not isinstance(binding,dict):raise ValueError('Applied ink differs from variant manifest')
        expected_binding={'manifest':str(manifest_path),'manifest_sha256':sha(manifest_path),'asset_id':variant['asset_id'],'override_sha256':ink_sha(expected)}
        if any(binding.get(k)!=v for k,v in expected_binding.items()):raise ValueError('Applied ink manifest binding differs')
        validate_renderer_ink(expected,binding,False,design)
    if design == SURROUND:
        if record.get('prototype_only') is not False:
            raise ValueError('Surround receipt must be a production composition')
        for key, expected in [('job', job_id), ('source_asset_id', variant['source_asset_id']),
                              ('source_photo_role', variant['source_photo_role']), ('photo_variant', variant['variant'])]:
            if record.get(key) != expected:
                raise ValueError('Surround layout identity differs: ' + key)
    r81 = record.get('design_revision') == 'r81-six-fixed-slots'
    if r81:
        from fixed_card_logo_verify import verify as verify_fixed_card_logo
        verify_fixed_card_logo(root,asset,record,variant,design,job_id)
    elif 'logo_placement_spec' in asset or 'logo_placement_spec' in variant or record.get('logo_placement',{}).get('card_logo_revision'):
        raise ValueError('R81 specification/placement requires explicit r81 receipt')
    if design == SURROUND and (record.get('background') != {'mode': 'original', 'radius_native': 0, 'opaque_fill': False, 'tint': None} or (not r81 and record.get('logo_anchor') != 'top-center')):
        raise ValueError('Surround cards require original unblurred background and a verified r81 or historical top-center logo')
    return {'manifest':manifest,'variant':variant,'extension':evidence,'layout':record}


def compose_dual_variants(manifest_path, base_spec_path, output_dir):
    """Permanent production entry: compose both layouts for every pinned scent/photo pair."""
    from compose_image_set import compose, ROOT, photo_provenance, preflight_scent_cards, ALL_PROFILES
    from scent_card_surround import render as render_surround, verify_source
    from PIL import Image
    manifest_path, base_spec_path, output_dir = map(lambda p: Path(p).resolve(),
                                                   (manifest_path, base_spec_path, output_dir))
    manifest = load_manifest(manifest_path)
    from product_types import require_perfume_list_cards
    require_perfume_list_cards(manifest,*manifest['variants'])
    if manifest.get('advisory_existing_outputs'): raise ValueError('Advisory existing-output manifests cannot generate')
    if manifest['revision'] != DUAL_REVISION:
        raise ValueError('Dual composition requires a complete r2 manifest')
    if output_dir.exists():
        raise ValueError('Output already exists; use a new immutable revision')
    common = read_ink_json(base_spec_path)
    reject_common_ink(common)
    from layout_spacing import EDGE_INSET_RATIO, safe_inset
    padding_ratio = common.get('edge_padding_ratio', EDGE_INSET_RATIO)
    safe_inset((1440,1440), ratio=padding_ratio)
    logo = (base_spec_path.parent / common['logo']).resolve()
    prepared = []
    for v in manifest['variants']:
        source = inside_file(ROOT, v['source_path'])
        notes = inside_file(ROOT, v['notes_spec'])
        if sha(source) != v['master_sha256'] or sha(notes) != v['notes_spec_sha256']:
            raise ValueError('Pinned original source or scent specification changed')
        # Authenticated native source category applies to both layouts, even when
        # caller metadata omits or mislabels the category.
        if v.get('notes_generation_binding') or v.get('notes_scene_contract'):
            require_perfume_list_cards(photo_provenance(output_dir,source,v['source_photo_role'],
                str(inside_file(ROOT,v['notes_scene_contract'])) if v.get('notes_scene_contract') else None,
                str(inside_file(ROOT,v['notes_generation_binding'])) if v.get('notes_generation_binding') else None,
                job=manifest['job']))
        queue_path=ROOT/'data/queue.json'
        if queue_path.is_file():
            current=[j for j in json.loads(queue_path.read_text()).get('jobs',[]) if j.get('id')==manifest['job']]
            for job in current:require_perfume_list_cards(job)
        design = variant_design(manifest, v)
        receipt_key = 'extension_receipt' if design == DESIGN else 'source_receipt'
        receipt = inside_file(ROOT, v[receipt_key])
        if sha(receipt) != v[receipt_key + '_sha256']:
            raise ValueError('Pinned source receipt changed')
        _, evidence = load_extension(receipt, source) if design == DESIGN else verify_source(ROOT, receipt, source)
        if card_metadata(v):
            from product_details import validate_source_identity
            validate_source_identity(v, evidence, source, ROOT)
        for key, expected in [('job', manifest['job']), ('variant', v['variant']),
                              ('source_asset_id', v['source_asset_id']), ('source_role', v['source_photo_role']),
                              ('master_sha256', v['master_sha256'])]:
            if evidence.get(key) != expected:
                raise ValueError('Source receipt identity differs: ' + key)
        destination = output_dir / card_key(v) / design / v['variant']
        if design == DESIGN:
            child = {k:value for k,value in common.items() if k not in
                     ('scene_contract','direction_spec','notes_scene_contract','notes_generation_binding',
                      'paired_photo_bindings','paired_photo_sources')}
            with Image.open(source) as im: sw, sh = im.size
            box = evidence['source']['subject_box']
            child.update(job=manifest['job'], scent_card_layout_version=DESIGN, profiles=['square'], assets=[],
                         output_dir=str(destination), logo=str(logo), notes_spec=str(notes),
                         notes_source=str(source), notes_source_sha256=v['master_sha256'],
                         notes_subject_box=[box[0]/sw, box[1]/sh, box[2]/sw, box[3]/sh],
                         notes_photo_variant=v['variant'], notes_source_asset_id=v['source_asset_id'],
                         notes_source_photo_role=v['source_photo_role'], notes_extension_receipt=str(receipt),
                         edge_padding_ratio=padding_ratio)
            for field in ('notes_generation_binding','notes_scene_contract'):
                if v.get(field): child[field] = str(inside_file(ROOT, v[field]))
            require_perfume_list_cards(photo_provenance(destination, source, v['source_photo_role'], child.get('notes_scene_contract'),
                             child.get('notes_generation_binding'), job=manifest['job']))
            if card_metadata(v):
                child.update(card_metadata(v));child['scent_card_layout_template']='fixed-r67'
            preflight_scent_cards(child, destination, source, json.loads(notes.read_text()), {'square': ALL_PROFILES['square']})
        else:
            child = {'job':manifest['job'], 'variant':v['variant'], 'source_asset_id':v['source_asset_id'],
                     'source_role':v['source_photo_role'], 'scent_key':card_key(v), 'notes_product':v.get('notes_product'),
                     'source':{'path':str(source),'sha256':v['master_sha256']}, 'source_receipt':str(receipt),
                     'notes_spec':str(notes), 'logo':str(logo), 'output_dir':str(destination),
                     'background_mode':'original','logo_anchor':'top-center','edge_padding_ratio':padding_ratio}
            if v.get('placements') is not None: child['placements'] = v['placements']
        if card_metadata(v):
            child.update(card_metadata(v))
            child.pop('scent_key',None);child.pop('notes_product',None)
            if design==DESIGN:child['scent_card_layout_template']='fixed-r67'
        if INK_FIELD in v:
            child[INK_FIELD]=v[INK_FIELD]
            child[INK_BINDING]={'manifest':str(manifest_path),'manifest_sha256':sha(manifest_path),'asset_id':v['asset_id'],'override_sha256':ink_sha(v[INK_FIELD])}
            validate_ink_spec(child)
        prepared.append((v, child))
    # Every source/spec/identity above is verified before any output is created.
    output_dir.mkdir(parents=True)
    outputs = []
    status_path = output_dir / 'composition-status.json'
    status_path.write_text(json.dumps({'status':'incomplete','expected':len(prepared),'completed':0}) + '\n')
    try:
        for index, (v, child) in enumerate(prepared):
            child_path = output_dir / ('variant-' + str(index) + '-spec.json')
            child_path.write_text(json.dumps(child, ensure_ascii=False, indent=2) + '\n')
            if v['layout_design'] == DESIGN:
                result = compose(child_path, notes_only=True)
                image_path = result / 'notes' / 'notes-square.png'
            else:
                image_path = render_surround(child_path)
                result = image_path.parent.parent
            layout = result / 'notes-layouts.json'
            outputs.append({'variant':v['variant'], **(card_metadata(v) or {'scent_key':card_key(v)}), 'layout_design':v['layout_design'],
                            'asset_id':v['asset_id'], 'path':str(image_path), 'sha256':sha(image_path),
                            'output_dir':str(result), 'layout_receipt':str(layout), 'layout_receipt_sha256':sha(layout)})
    except Exception as exc:
        status_path.write_text(json.dumps({'status':'failed','expected':len(prepared),
            'completed':len(outputs),'error':str(exc),'nomination_created':False}) + '\n')
        raise
    (output_dir / 'variants-rendered.json').write_text(json.dumps({'manifest':str(manifest_path),
        'manifest_sha256':sha(manifest_path), 'outputs':outputs}, ensure_ascii=False, indent=2) + '\n')
    status_path.write_text(json.dumps({'status':'complete','expected':len(prepared),
        'completed':len(outputs),'nomination_created':True}) + '\n')
    return output_dir


def compose_variants(manifest_path, base_spec_path, output_dir):
    """Compose every selected variant; never mutate reviews, acceptance or delivery state."""
    from compose_image_set import compose, ROOT
    from PIL import Image
    manifest_path = Path(manifest_path).resolve()
    manifest = load_manifest(manifest_path)
    from product_types import require_perfume_list_cards
    require_perfume_list_cards(manifest,*manifest['variants'])
    if manifest.get('revision') == DUAL_REVISION:
        return compose_dual_variants(manifest_path, base_spec_path, output_dir)
    base_spec_path = Path(base_spec_path).resolve()
    common = read_ink_json(base_spec_path)
    reject_common_ink(common)
    for key in ('notes_spec','logo'):
        common[key] = str((base_spec_path.parent/common[key]).resolve())
    output_dir = Path(output_dir).resolve()
    if output_dir.exists():
        raise ValueError('Output already exists; use a new revision')
    # Validate every extension before writing child specs or rendering partial sets.
    prepared=[]
    for v in manifest['variants']:
        receipt = ROOT/v['extension_receipt']
        if sha(receipt) != v['extension_receipt_sha256']:
            raise ValueError('Extension receipt changed')
        _, evidence = load_extension(receipt,ROOT/v['source_path'])
        for key, expected in [('job',manifest['job']),('variant',v['variant']),('source_asset_id',v['source_asset_id']),('source_role',v['source_photo_role']),('master_sha256',v['master_sha256'])]:
            if evidence.get(key) != expected:
                raise ValueError('Variant extension mismatch: '+key)
        prepared.append((v,receipt,evidence))
    children=[]
    for v,receipt,evidence in prepared:
        child={k:value for k,value in common.items() if k not in ('scene_contract','direction_spec','notes_scene_contract','notes_generation_binding','notes_photo_variant','paired_photo_bindings','paired_photo_sources')}
        with Image.open(ROOT/v['source_path']) as source_image:
            sw,sh=source_image.size
        pixel_box=evidence['source']['subject_box']
        normalized_box=[pixel_box[0]/sw,pixel_box[1]/sh,pixel_box[2]/sw,pixel_box[3]/sh]
        child.update(job=manifest['job'],scent_card_layout_version=DESIGN,profiles=['square'],assets=[],
                     output_dir=str(output_dir/v['variant']),notes_source=str(ROOT/v['source_path']),
                     notes_source_sha256=v['master_sha256'],notes_subject_box=normalized_box,
                     notes_photo_variant=v['variant'],notes_source_asset_id=v['source_asset_id'],
                     notes_source_photo_role=v['source_photo_role'],notes_extension_receipt=str(receipt))
        for field in ('notes_generation_binding','notes_scene_contract'):
            if v.get(field):child[field]=str(ROOT/v[field])
        children.append((v,child))
    from compose_image_set import preflight_scent_cards, photo_provenance, ALL_PROFILES
    for v,child in children:
        source=Path(child['notes_source'])
        require_perfume_list_cards(photo_provenance(output_dir,source,v['source_photo_role'],child.get('notes_scene_contract'),child.get('notes_generation_binding'),job=manifest['job']))
        note_spec=json.loads(Path(child['notes_spec']).read_text())
        preflight_scent_cards(child,output_dir,source,note_spec,{'square':ALL_PROFILES['square']})
    output_dir.mkdir(parents=True)
    outputs=[]
    for v,child in children:
        child_path=output_dir/(v['variant']+'-spec.json')
        child_path.write_text(json.dumps(child,indent=2,ensure_ascii=False)+'\n')
        result=compose(child_path,notes_only=True)
        outputs.append({'variant':v['variant'],'asset_id':v['asset_id'],'output_dir':str(result),
                        'layout_receipt':str(result/'notes-layouts.json'),'layout_receipt_sha256':sha(result/'notes-layouts.json')})
    (output_dir/'variants-rendered.json').write_text(json.dumps({'manifest':str(manifest_path),'manifest_sha256':sha(manifest_path),'outputs':outputs},indent=2)+'\n')
    return output_dir


if __name__ == '__main__':
    import argparse
    parser=argparse.ArgumentParser()
    parser.add_argument('manifest');parser.add_argument('base_spec');parser.add_argument('output_dir')
    args=parser.parse_args()
    print(compose_variants(args.manifest,args.base_spec,args.output_dir))

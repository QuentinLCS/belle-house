#!/usr/bin/env python3
"""Render missing source-preserving cards and nominate an additive review patch.

No shared state, existing asset, source master, or Drive file is modified.
"""
import argparse
import copy
import json
from pathlib import Path
from PIL import Image
from scent_card_variants import sha, load_manifest, verify_card_asset, DESIGN, SURROUND
from compose_image_set import ROOT


def write(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + '\n')


def relative(path):
    return str(Path(path).resolve().relative_to(Path(ROOT).resolve()))


def pin(value):
    if isinstance(value, str):
        path = (Path(ROOT)/value).resolve()
        return {'path': str(path), 'sha256': sha(path)}
    path = (Path(ROOT)/value['path']).resolve()
    if sha(path) != value['sha256']:
        raise ValueError('Changed measured evidence: ' + str(path))
    return {'path': str(path), 'sha256': value['sha256']}


def choose_crop(size, subject, protected, design, *, policy=None):
    """Historical full-height default; explicit policy plans a strict genuine square."""
    if policy is not None:
        from card_crop_planner import POLICY,choose
        if policy!=POLICY:raise ValueError('Unsupported card source crop policy')
        original=choose_crop(size,subject,protected,design) if size[0]>=size[1] else None
        return choose(size,subject,protected,design,original)
    width, height = size
    if width < height:
        raise ValueError('Full-height source square unavailable')
    from card_availability import validate_bounds
    for name, box in [('subject_box', subject), ('protected_box', protected)]:
        validate_bounds(box, size, name)
    center = (subject[0]+subject[2])/2-height/2
    if design == DESIGN:
        # Move the product left in the crop as far as containment permits.
        # When support cannot fit, preserve bottle containment before support.
        lower = max(0, protected[2]-height)
        upper = min(width-height, protected[0])
        if lower <= upper:
            left = upper
        else:
            lower = max(0, subject[2]-height)
            upper = min(width-height, subject[0])
            left = upper if lower <= upper else max(0, min(width-height, center))
    else:
        left = max(0, min(width-height, center))
    left = round(left)
    return [left, 0, left+height, height]



def crop_source_options(measured,design):
    """Carry explicit strict selection into the frozen receipt and renderer recipe."""
    from primary_object_framing import reject_unsupported
    reject_unsupported(measured,'complete_card_family')
    policy=measured.get('source_crop_policy')
    if policy not in (None,'contained-square-r1'):raise ValueError('Unsupported card source crop policy')
    options={'allow_advisory_card_geometry':policy is None}
    if policy=='contained-square-r1' and design==DESIGN:options['source_crop_revision']=policy
    return options

def fresh_variant_identity(variant,assets,reserved_ids=(),reserved_families=()):
    """Never reuse an existing historical id/family, even for equal bytes."""
    v=copy.deepcopy(variant)
    ids={a.get('asset_id',a.get('id')) for a in assets}|set(reserved_ids)
    families={a.get('format_family') for a in assets}|set(reserved_families)
    if v['asset_id'] in ids or v['format_family'] in families:
        old_id,old_family=v['asset_id'],v['format_family'];suffix='-missing-r86';index=1
        while old_id+suffix in ids or old_family+suffix in families:
            index+=1;suffix='-missing-r86-'+str(index)
        v.update(asset_id=old_id+suffix,format_family=old_family+suffix,
            missing_identity_history={'proposed_asset_id':old_id,'proposed_format_family':old_family,'reason':'Preserve every existing historical/current asset identity; this is a fresh missing-card derivative'})
    return v


def select_primary(assets,manifest,manifest_path,review,new_primary_asset_id=None):
    def same(value):
        return isinstance(value,str) and (Path(ROOT)/value).resolve()==Path(manifest_path).resolve()
    hits=[a for a in assets if (same(a.get('card_coverage_manifest',{}).get('path')) or same(a.get('variant_manifest'))) and not a.get('companion_of')]
    if new_primary_asset_id is not None:
        if hits or manifest.get('variants'):
            raise ValueError('New primary only applies to an explicitly all-missing family')
        candidates=[v for v in manifest.get('missing_variants',[]) if v['asset_id']==new_primary_asset_id]
        if len(candidates)!=1 or any(a.get('asset_id',a.get('id'))==new_primary_asset_id for a in assets):
            raise ValueError('New primary must name one absent required variant')
        v=candidates[0];notes=json.loads((Path(ROOT)/v['notes_spec']).read_text())
        return {'id':new_primary_asset_id,'format_family':v['format_family'],
            'assessment_revision':notes.get('assessment_revision') or review.get('scent_assessment',{}).get('revision'),
            'material_assessment_revision':review.get('material_assessment',{}).get('revision'),
            'source_kind':'Source-preserving deterministic card of authenticated current photograph',
            'reuse_cleared':False,'production_candidate':False,'format_variant':True}
    if len(hits)!=1:
        raise ValueError('One current primary bound to this coverage required; an all-missing family needs explicit --new-primary-asset-id')
    return hits[0]


def card_identity(notes, assessment=None):
    title=notes.get('visible_product_attribution',{}).get('product') or notes.get('title')
    if not isinstance(title,str) or not title.strip():
        raise ValueError('Variant-specific notes title required')
    subtitle=notes.get('subtitle') or notes.get('product',{}).get('concentration')
    if not subtitle and assessment:
        import re,unicodedata
        product=assessment.get('product',{})
        name=product.get('product_name','')
        normalize=lambda text: ''.join(c for c in unicodedata.normalize('NFKD',str(text)).casefold() if c.isalnum())
        source_url=notes.get('descriptions',{}).get('summary',{}).get('source_url')
        if (any(token in name.casefold() for token in ('&',' + ',' and ')) or not normalize(title)
                or normalize(title) not in normalize(name) or not product.get('official_url')
                or source_url!=product['official_url']):
            raise ValueError('Fallback identity requires the same exact official product source and a single matching assessed product')
        subtitle=product.get('concentration')
    if not isinstance(subtitle,str) or not subtitle.strip():
        raise ValueError('Variant-specific concentration/subtitle required')
    return {'identity_name':title,'subtitle':subtitle,'identity_label':subtitle}


def family_revision(manifest):
    from photo_set import SOURCE_ROLES, FIFTH_SOURCE_ROLES, LEGACY_SOURCE_ROLES, REVISION, FIFTH_REVISION
    roles = {v.get('source_photo_role') for v in [*manifest['variants'], *manifest.get('missing_variants', [])]}
    revision = manifest.get('photo_set_revision')
    expected = {'three-photos-legacy-r1':set(LEGACY_SOURCE_ROLES), REVISION: set(SOURCE_ROLES), FIFTH_REVISION: set(FIFTH_SOURCE_ROLES)}
    if revision is not None:
        if revision not in expected or roles != expected[revision]:
            raise ValueError('Manifest revision differs from actual card source roles')
        return revision
    if roles == set(LEGACY_SOURCE_ROLES):
        return 'three-photos-legacy-r1'
    if roles != set(SOURCE_ROLES):
        raise ValueError('Legacy family needs all actual source roles; no implicit expansion')
    return REVISION


def complete(manifest_path, review_path, measurements_path, base_spec_path, output_dir, job=None, new_primary_asset_id=None):
    from scent_card_extension import source_only
    from scent_card_surround import prepare_source, render
    from compose_image_set import compose, photo_provenance
    manifest_path, review_path, measurements_path, base_spec_path, output_dir = [Path(p).resolve() for p in
        (manifest_path, review_path, measurements_path, base_spec_path, output_dir)]
    if output_dir.exists():
        raise ValueError('Output already exists; choose an immutable revision')
    relative(output_dir)
    manifest = load_manifest(manifest_path)
    job = job or manifest['job']
    if manifest['job'] != job:
        raise ValueError('Job differs from coverage manifest')
    review = json.loads(review_path.read_text())
    from product_types import require_perfume_list_cards
    require_perfume_list_cards(review,manifest,*manifest['variants'])
    assets = review['assets']
    measurements = json.loads(measurements_path.read_text())
    common = json.loads(base_spec_path.read_text())
    logo = (base_spec_path.parent/common['logo']).resolve()
    primary = select_primary(assets, manifest, manifest_path, review, new_primary_asset_id)
    primary_id = primary.get('asset_id', primary.get('id'))
    revision = family_revision(manifest)
    prepared = []
    reserved_ids=set();reserved_families=set()
    for variant in manifest['missing_variants']:
        v = fresh_variant_identity(variant,assets,reserved_ids,reserved_families)
        reserved_ids.add(v['asset_id']);reserved_families.add(v['format_family'])
        if new_primary_asset_id and variant['asset_id']==primary_id:
            primary_id=v['asset_id'];primary.update(id=primary_id,format_family=v['format_family'])
        for key in ('status', 'error', 'failure_evidence'):
            v.pop(key, None)
        measured = measurements[v['source_photo_role']]
        source = pin({'path': measured['source'], 'sha256': measured['sha256']})
        if source['sha256'] != v['master_sha256'] or Path(source['path']) != (Path(ROOT)/v['source_path']).resolve():
            raise ValueError('Measured source differs from current variant')
        notes = pin({'path': v['notes_spec'], 'sha256': v['notes_spec_sha256']})
        card_identity(json.loads(Path(notes['path']).read_text()),review.get('scent_assessment'))
        evidence = [pin(measured['measurement_report'])]
        binding = pin(measured['generation_binding']) if measured.get('generation_binding') else None
        contract = pin(measured['scene_contract']) if measured.get('scene_contract') else None
        if binding: evidence.append(binding)
        if contract: evidence.append(contract)
        if not binding:
            from compose_image_set import image_policy, legacy_masters
            policy=image_policy()
            if (job, source['sha256'], v['source_photo_role']) not in legacy_masters(policy):
                raise ValueError('Current pinned registry does not authorize exact legacy source')
            evidence.append(pin({'path':policy['legacy_registry'],'sha256':policy['legacy_registry_sha256']}))
        photo_provenance(output_dir, Path(source['path']), v['source_photo_role'],
            contract['path'] if contract else None, binding['path'] if binding else None, job=job)
        with Image.open(source['path']) as image:
            size = image.size
        crop = choose_crop(size, measured['subject_box'], measured['protected_box'], v['layout_design'], policy=measured.get('source_crop_policy'))
        prepared.append((v, measured, source, notes, evidence, size, crop, binding, contract))
    output_dir.mkdir(parents=True)
    generated, new_assets = [], []
    for index, (v, measured, source, notes, evidence, size, crop, binding, contract) in enumerate(prepared):
        directory = output_dir / ('card-'+str(index))
        source_spec = {'job': job, 'variant': v['variant'], 'source_asset_id': v['source_asset_id'],
            'source_role': v['source_photo_role'], 'source': {**source, 'subject_box': measured['subject_box'],
            'protected_box': measured['protected_box'], 'crop': crop}, 'source_evidence': evidence,
            'original_binding': binding or evidence[-1], **crop_source_options(measured,v['layout_design']),
            'output_dir': str(directory/'source')}
        sp = directory/'source-spec.json'; write(sp, source_spec)
        receipt = source_only(sp) if v['layout_design'] == DESIGN else prepare_source(source_spec, directory/'source')
        rk = 'extension_receipt' if v['layout_design'] == DESIGN else 'source_receipt'
        v[rk] = relative(receipt); v[rk+'_sha256'] = sha(receipt)
        if binding: v['notes_generation_binding'] = relative(binding['path'])
        if contract: v['notes_scene_contract'] = relative(contract['path'])
        child = {'job': job, 'logo': str(logo), 'notes_spec': notes['path'], 'output_dir': str(directory/'render'),
            'edge_padding_ratio': .065, 'logo_placement_revision': 'six-fixed-slots-r1',
            'allow_advisory_card_geometry': crop_source_options(measured,v['layout_design'])['allow_advisory_card_geometry']}
        if v['layout_design'] == DESIGN:
            child.update(card_identity(json.loads(Path(notes['path']).read_text()),review.get('scent_assessment')))
            child['context'] = common.get('context',job)
            child.update(scent_card_layout_version=DESIGN, scent_card_layout_template='fixed-r67', profiles=['square'], assets=[],
                notes_source=source['path'], notes_source_sha256=source['sha256'],
                notes_subject_box=[measured['subject_box'][i]/size[i%2] for i in range(4)],
                notes_photo_variant=v['variant'], notes_source_asset_id=v['source_asset_id'],
                notes_source_photo_role=v['source_photo_role'], notes_extension_receipt=str(receipt),
                notes_generation_binding=binding['path'] if binding else None, notes_scene_contract=contract['path'] if contract else None)
            photo_provenance(directory/'render', Path(source['path']), v['source_photo_role'],
                contract['path'] if contract else None, binding['path'] if binding else None, job=job)
        else:
            # Explicit authenticated box-free fourths have no packaging union.
            protect_packaging = v['source_photo_role']=='studio_alt'
            if contract and json.loads(Path(contract['path']).read_text()).get('packaging_visible') is False:
                protect_packaging = False
            child.update(variant=v['variant'], source_asset_id=v['source_asset_id'], source_role=v['source_photo_role'],
                scent_key=v.get('scent_key'), notes_product=v.get('notes_product'),
                source=source, source_receipt=str(receipt), layout_template='fixed-r67', background_mode='original', protect_packaging=protect_packaging)
        render_spec = directory/'render-spec.json'; write(render_spec, child)
        if v['layout_design'] == DESIGN:
            result = compose(render_spec, notes_only=True); image = result/'notes'/'notes-square.png'
        else:
            image = render(render_spec); result = image.parent.parent
        v['logo_placement_spec'] = {'path': relative(render_spec), 'sha256': sha(render_spec)}
        layout = result/'notes-layouts.json'
        records = json.loads(layout.read_text()); record = next(r for r in records if r['sha256'] == sha(image))
        asset = {'asset_id': v['asset_id'], 'role': 'notes', 'stage': 'draft', 'scent_card_design': v['layout_design'],
            'photo_variant': v['variant'], 'export_profile': 'square', 'required_export_profiles': ['square'],
            'file': {'path': relative(image), 'sha256': sha(image)}, 'layout_receipt': relative(layout),
            'layout_receipt_sha256': sha(layout), 'card_scene_sha256': record['card_scene_sha256'],
            'qa': {'status': 'pending', 'context': common.get('context', job)}, 'companion_of': primary['format_family']}
        for key in ('assessment_revision', 'material_assessment_revision', 'creative_revision', 'feedback_revision', 'source_kind', 'reuse_cleared', 'production_candidate', 'format_variant'):
            if key in primary: asset[key] = copy.deepcopy(primary[key])
        asset.update(production_candidate=False, format_variant=True)
        asset['title'] = str(review.get('product_name', job))+' '+v['variant']+' scent card'
        for key in ('format_family','source_asset_id','source_photo_role','master_sha256','scent_key','notes_spec','notes_spec_sha256','notes_product','logo_placement_spec'):
            if key in v: asset[key] = v[key]
        asset.update(id=v['asset_id'], path=relative(image), sha256=sha(image), master_path=relative(source['path']), source_path=relative(source['path']), delivery_naming_revision=primary.get('delivery_naming_revision', revision), generation_binding=relative(binding['path']) if binding else None, scene_contract=relative(contract['path']) if contract else None, photo_set_revision=revision)
        generated.append(v); new_assets.append(asset)
    completed = copy.deepcopy(manifest)
    completed.update(variants=manifest['variants']+generated, missing_variants=[], photo_set_revision=revision)
    completed.pop('advisory_existing_outputs', None); completed.pop('all_scent_cards_missing', None)
    complete_path = output_dir/'complete-card-coverage.json'; write(complete_path, completed)
    load_manifest(complete_path)
    coverage_pin = {'path': relative(complete_path), 'sha256': sha(complete_path)}
    updates = []
    for v in manifest['variants']:
        hits = [a for a in assets if a.get('asset_id', a.get('id')) == v['asset_id']]
        if len(hits) != 1: raise ValueError('Existing card is missing or ambiguous')
        old = copy.deepcopy(hits[0]); old['card_coverage_manifest'] = coverage_pin
        if old.get('asset_id', old.get('id')) == primary_id:
            old['companion_format_families'] = [x['format_family'] for x in completed['variants'] if x['asset_id'] != primary_id]
        else: old['companion_of'] = primary['format_family']
        updates.append(old)
    from scene_proof_cache import proof_session
    with proof_session(sha(complete_path)):
        for asset in new_assets:
            if new_primary_asset_id and asset['id']==primary_id:
                asset.update(companion_of=None, production_candidate=True, format_variant=False,
                    companion_format_families=[v['format_family'] for v in completed['variants'] if v['asset_id']!=primary_id])
            asset.update(variant_manifest=relative(complete_path), variant_manifest_sha256=sha(complete_path), card_coverage_manifest=coverage_pin)
            verify_card_asset(ROOT, asset, job)
    patch = {'job': job, 'review_base': {'path': str(review_path), 'sha256': sha(review_path)},
        'assets_upsert': updates+new_assets, 'preserve_selected_asset_ids': True,
        'provenance': {'input_manifest': pin(str(manifest_path)), 'measurements': pin(str(measurements_path)),
        'paid_generation_calls': 0}, 'qa_status': 'pending'}
    write(output_dir/'review-patch.json', patch)
    index=[]
    for asset in new_assets:
        mobile=output_dir/'qa-mobile'/(asset['id']+'.png')
        mobile.parent.mkdir(exist_ok=True)
        with Image.open(Path(ROOT)/asset['path']) as opened:
            image=opened.copy();image.thumbnail((360,360));image.save(mobile)
        index.append({'asset_id':asset['id'],'path':asset['path'],'sha256':asset['sha256'],'mobile_path':relative(mobile)})
    write(output_dir/'new-assets-index.json',index)
    return output_dir


def reuse_rendered(manifest_path,review_path,measurements_path,base_spec_path,rendered_dir,output_dir,job=None):
    """Nominate and verify retained complete rendered bytes without composing again."""
    from scene_proof_cache import proof_session
    manifest_path,review_path,measurements_path,base_spec_path,rendered_dir,output_dir=map(lambda p:Path(p).resolve(),
        (manifest_path,review_path,measurements_path,base_spec_path,rendered_dir,output_dir))
    if output_dir.exists():raise ValueError('Output already exists; choose an immutable revision')
    original=load_manifest(manifest_path);completed=load_manifest(rendered_dir/'complete-card-coverage.json')
    job=job or original['job']
    if completed['job']!=job or completed['variants'][:len(original['variants'])]!=original['variants']:
        raise ValueError('Retained rendered coverage differs from current source family')
    review=json.loads(review_path.read_text())
    from product_types import require_perfume_list_cards
    require_perfume_list_cards(review,original,*original['variants'])
    primary=select_primary(review['assets'],original,manifest_path,review)
    primary_id=primary.get('asset_id',primary.get('id'));common=json.loads(base_spec_path.read_text())
    output_dir.mkdir(parents=True);cp=output_dir/'complete-card-coverage.json';write(cp,completed)
    coverage={'path':relative(cp),'sha256':sha(cp)};updates=[];new=[]
    for v in original['variants']:
        hits=[a for a in review['assets'] if a.get('asset_id',a.get('id'))==v['asset_id']]
        if len(hits)!=1:raise ValueError('Existing source card absent or ambiguous')
        a=copy.deepcopy(hits[0]);a['card_coverage_manifest']=coverage
        if v['asset_id']==primary_id:a['companion_format_families']=[x['format_family'] for x in completed['variants'] if x['asset_id']!=primary_id]
        else:a['companion_of']=primary['format_family']
        updates.append(a)
    generated=completed['variants'][len(original['variants']):]
    if len(generated)!=len(original.get('missing_variants',[])):raise ValueError('Retained rendered missing-member count differs')
    missing_by_id={v['asset_id']:v for v in original.get('missing_variants',[])}
    for i,v in enumerate(generated):
        expected=missing_by_id.get(v['asset_id'])
        keys=('asset_id','format_family','variant','source_asset_id','source_photo_role','master_sha256','source_path','scent_key','notes_spec','notes_spec_sha256','notes_product','layout_design')
        if expected is None or any(v.get(k)!=expected.get(k) for k in keys):
            raise ValueError('Retained rendered variant differs from original exact missing member')
        directory=rendered_dir/('card-'+str(i));spec_path=directory/'render-spec.json';spec=json.loads(spec_path.read_text())
        layout=Path(spec['output_dir'])/'notes-layouts.json';records=json.loads(layout.read_text())
        record=next(r for r in records if r.get('profile')=='square');image=Path(record['path'])
        if sha(image)!=record['sha256']:raise ValueError('Retained rendered output changed')
        a={'id':v['asset_id'],'asset_id':v['asset_id'],'role':'notes','stage':'draft','title':str(review.get('product_name',job))+' '+v['variant']+' scent card',
            'path':relative(image),'sha256':sha(image),'file':{'path':relative(image),'sha256':sha(image)},'scent_card_design':v['layout_design'],
            'photo_variant':v['variant'],'export_profile':'square','required_export_profiles':['square'],'layout_receipt':relative(layout),'layout_receipt_sha256':sha(layout),
            'card_scene_sha256':record['card_scene_sha256'],'qa':{'status':'pending','context':common.get('context',job)},'companion_of':primary['format_family'],
            'production_candidate':False,'format_variant':True,'delivery_naming_revision':primary.get('delivery_naming_revision',family_revision(original)),
            'photo_set_revision':family_revision(original),'card_coverage_manifest':coverage,'variant_manifest':relative(cp),'variant_manifest_sha256':sha(cp)}
        for k in ('assessment_revision','material_assessment_revision','creative_revision','feedback_revision','source_kind','reuse_cleared'):
            if k in primary:a[k]=copy.deepcopy(primary[k])
        for k in ('format_family','source_asset_id','source_photo_role','master_sha256','scent_key','notes_spec','notes_spec_sha256','notes_product','logo_placement_spec'):
            if k in v:a[k]=v[k]
        a['generation_binding']=v.get('notes_generation_binding');a['scene_contract']=v.get('notes_scene_contract');new.append(a)
    with proof_session(sha(cp)):
        for a in new:verify_card_asset(ROOT,a,job)
    patch={'job':job,'review_base':{'path':str(review_path),'sha256':sha(review_path)},'assets_upsert':updates+new,'preserve_selected_asset_ids':True,
        'provenance':{'input_manifest':pin(str(manifest_path)),'measurements':pin(str(measurements_path)),'retained_rendered_coverage':pin(str(rendered_dir/'complete-card-coverage.json')),'paid_generation_calls':0},'qa_status':'pending'}
    write(output_dir/'review-patch.json',patch);index=[]
    for a in new:
        mobile=output_dir/'qa-mobile'/(a['id']+'.png');mobile.parent.mkdir(exist_ok=True)
        with Image.open(Path(ROOT)/a['path']) as opened:
            image=opened.copy();image.thumbnail((360,360));image.save(mobile)
        index.append({'asset_id':a['id'],'path':a['path'],'sha256':a['sha256'],'mobile_path':relative(mobile)})
    write(output_dir/'new-assets-index.json',index)
    return output_dir


def renominate_unique(patch_path,review_path,output_dir):
    """Create collision-safe metadata only; preserve retained native/spec bytes."""
    from scene_proof_cache import proof_session
    patch_path,review_path,output_dir=map(lambda p:Path(p).resolve(),(patch_path,review_path,output_dir))
    if output_dir.exists():raise ValueError('Output already exists; choose an immutable revision')
    old=json.loads(patch_path.read_text());review=json.loads(review_path.read_text())
    from product_types import require_perfume_list_cards
    require_perfume_list_cards(review,*old['assets_upsert'])
    if sha(review_path)!=old['review_base']['sha256']:
        raise ValueError('Collision renominations require the unchanged originally reviewed blocked job')
    oldcp=Path(ROOT)/old['assets_upsert'][0]['card_coverage_manifest']['path'];manifest=load_manifest(oldcp)
    index=json.loads((patch_path.parent/'new-assets-index.json').read_text());new_ids={a['asset_id'] for a in index}
    updates=copy.deepcopy(old['assets_upsert']);manifest=copy.deepcopy(manifest);mapping=[];reserved_ids=set();reserved_families=set()
    for v in manifest['variants']:
        if v['asset_id'] not in new_ids:continue
        original_id=v['asset_id'];fresh=fresh_variant_identity(v,review['assets'],reserved_ids,reserved_families)
        reserved_ids.add(fresh['asset_id']);reserved_families.add(fresh['format_family'])
        a=next(a for a in updates if a.get('asset_id',a.get('id'))==original_id)
        if fresh['asset_id']!=original_id:
            mapping.append({'old_proposed_asset_id':original_id,'new_asset_id':fresh['asset_id'],'old_proposed_format_family':v['format_family'],'new_format_family':fresh['format_family'],'sha256':a['sha256'],'path':a['path'],'preserved_existing_asset':next((x for x in review['assets'] if x.get('asset_id',x.get('id'))==original_id),None)})
        v.clear();v.update(fresh);a.update(id=fresh['asset_id'],asset_id=fresh['asset_id'],format_family=fresh['format_family'])
    output_dir.mkdir(parents=True);cp=output_dir/'complete-card-coverage.json';write(cp,manifest);load_manifest(cp)
    coverage={'path':relative(cp),'sha256':sha(cp)}
    primary=next(a for a in updates if not a.get('companion_of'))
    for a in updates:
        a['card_coverage_manifest']=coverage
        if a.get('asset_id',a.get('id'))==primary.get('asset_id',primary.get('id')):
            a['companion_format_families']=[v['format_family'] for v in manifest['variants'] if v['asset_id']!=a.get('asset_id',a.get('id'))]
        elif a.get('asset_id',a.get('id')) in reserved_ids:a['companion_of']=primary['format_family']
        if a.get('asset_id',a.get('id')) in reserved_ids:
            a.update(variant_manifest=relative(cp),variant_manifest_sha256=sha(cp),qa={'status':'pending','context':a.get('qa',{}).get('context')})
    raw_ids={a.get('asset_id',a.get('id')) for a in review['assets']}
    if reserved_ids & raw_ids:raise ValueError('Fresh missing-card IDs collide with retained raw assets')
    with proof_session(sha(cp)):
        for a in updates:
            if a.get('asset_id',a.get('id')) in reserved_ids:verify_card_asset(ROOT,a,old['job'])
    nomination={**old,'review_base':{'path':str(review_path),'sha256':sha(review_path)},'assets_upsert':updates,
        'collision_policy':'All historical/current assets retained whole; fresh missing derivatives get unused ids/families even for equal bytes'}
    write(output_dir/'review-patch.json',nomination);write(output_dir/'collision-mapping.json',mapping);newindex=[]
    for a in updates:
        if a.get('asset_id',a.get('id')) not in reserved_ids:continue
        mobile=output_dir/'qa-mobile'/(a['id']+'.png');mobile.parent.mkdir(exist_ok=True)
        with Image.open(Path(ROOT)/a['path']) as opened:
            image=opened.copy();image.thumbnail((360,360));image.save(mobile)
        newindex.append({'asset_id':a['id'],'path':a['path'],'sha256':a['sha256'],'mobile_path':relative(mobile)})
    write(output_dir/'new-assets-index.json',newindex)
    return output_dir


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ('manifest', 'review', 'measurements', 'base-spec', 'output-dir'):
        parser.add_argument('--'+name, required=True)
    parser.add_argument('--job')
    parser.add_argument('--new-primary-asset-id')
    parser.add_argument('--reuse-rendered')
    args = parser.parse_args()
    if args.reuse_rendered:
        print(reuse_rendered(args.manifest,args.review,args.measurements,args.base_spec,args.reuse_rendered,args.output_dir,args.job))
    else:
        print(complete(args.manifest, args.review, args.measurements, args.base_spec, args.output_dir, args.job, args.new_primary_asset_id))

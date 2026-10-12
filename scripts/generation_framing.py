"""Versioned still-generation framing binding; old contracts remain historical."""
import json
from pathlib import Path
from PIL import Image
from image_crop_guide import REVISION, CATEGORY_REVISION, SUPPORTED_REVISIONS, required_revision, PRIMARY_REVISION, JEWELRY_REVISION, NECKLACE_REVISION, NECKLACE_FLAT_REVISION, metadata, planning_image, sha, TARGET_REVISION, AUTHENTIC_LAYOUT_REVISION, COMPLETE_GROUP_REVISION

def validate(d,contract_path,root,require=False):
    if 'framing_policy_revision' in d:
        from primary_object_generation import validate_guide
        return validate_guide(d,contract_path,root)
    if (d.get('framing_guidance') or {}).get('revision')=='full-product-framing-r8-primary-object':
        raise ValueError('Primary-object guide requires explicit new framing policy')
    binding=d.get('framing_guidance')
    if binding is None:
        if require:raise ValueError('New image preparation requires framing_guidance '+REVISION)
        return None
    if not isinstance(binding,dict) or binding.get('revision') not in SUPPORTED_REVISIONS:
        raise ValueError('Unsupported framing guidance revision')
    kind=d.get('product_type','perfume');size=binding.get('master_size')
    configuration=(d.get('jewelry_identity') or {}).get('jewelry_configuration')
    layout=d.get('necklace_loop_layout_revision')
    if layout is not None and (layout!='flat-visible-loop-r1' or d.get('prompt_profile')!='framing-direct-reference-r4-necklace-loop'):
        raise ValueError('Flat loop layout requires the necklace profile')
    current=NECKLACE_REVISION if d.get('prompt_profile')=='framing-direct-reference-r4-necklace-loop' else required_revision(kind,configuration)
    if layout: current=NECKLACE_FLAT_REVISION
    if d.get('prompt_profile')=='framing-direct-reference-r6-target-footprint':
        from photo_set import workflow_fields
        if not workflow_fields(d):raise ValueError('Target footprint requires next-run five-photo enrollment')
        if configuration and configuration.get('kind') in ('necklace','pendant'):raise ValueError('Necklace retains sourced positive-loop profile')
        basis=d.get('framing_target_basis')
        if not isinstance(basis,str) or len(basis.strip())<25:
            raise ValueError('Target footprint requires sourced composition basis')
        current=TARGET_REVISION
    elif binding['revision']==TARGET_REVISION:
        raise ValueError('Target guide requires target-footprint profile')
    if d.get('prompt_profile')=='framing-direct-reference-r6-target-footprint' and binding['revision']!=TARGET_REVISION:
        raise ValueError('Target profile requires target-footprint guide')
    layout_source=None;complete_group=None
    if d.get('prompt_profile')=='framing-direct-reference-r8-authentic-complete-group':
        from photo_set import workflow_fields
        from complete_group_layout import contract_source
        if not workflow_fields(d) or configuration:
            raise ValueError('Complete-group pilot requires next-run enrollment without jewelry components')
        if d.get('scene_reference_revision')!='physical-support-pose-viewpoint-r2-scale':
            raise ValueError('Complete-group pilot requires creative size-independent scene authority')
        basis=d.get('framing_target_basis')
        if not isinstance(basis,str) or len(basis.strip())<25:
            raise ValueError('Complete-group pilot requires sourced composition basis')
        if binding['revision']!=COMPLETE_GROUP_REVISION:
            raise ValueError('Complete-group profile requires matching guide')
        current=COMPLETE_GROUP_REVISION
        layout_source,complete_group=contract_source(d,contract_path,root)
    elif binding['revision']==COMPLETE_GROUP_REVISION:
        raise ValueError('Complete-group guide requires matching explicit profile')
    if d.get('prompt_profile')=='framing-direct-reference-r7-authentic-layout':
        from photo_set import workflow_fields
        from fourth_packaging_fallback import requested
        from authentic_layout import contract_source
        if not workflow_fields(d):raise ValueError('Authentic layout requires next-run five-photo enrollment')
        if kind!='perfume' or configuration or d.get('role')=='studio_alt' or requested(d) or d.get('packaging_visible') is not False:
            raise ValueError('Authentic layout pilot requires one perfume bottle without packaging/components')
        basis=d.get('framing_target_basis')
        if not isinstance(basis,str) or len(basis.strip())<25:raise ValueError('Authentic layout requires sourced composition basis')
        if binding['revision']!=AUTHENTIC_LAYOUT_REVISION:raise ValueError('Authentic layout profile requires matching guide')
        current=AUTHENTIC_LAYOUT_REVISION
        layout_source=contract_source(d,contract_path,root)
    elif binding['revision']==AUTHENTIC_LAYOUT_REVISION:
        raise ValueError('Authentic layout guide requires matching profile')
    if require and binding['revision']!=current:
        raise ValueError('New image preparation requires corrected framing guide '+current)
    if binding.get('product_type')!=kind or not isinstance(size,list) or len(size)!=2:
        raise ValueError('Framing product type/master size differs')
    expected=metadata(*size,kind,revision=binding['revision'],jewelry_configuration=configuration,necklace_loop_width_fraction=d.get('checklist_target_union_width_fraction') if layout else None,target_footprint=d.get('framing_target'),layout_source=layout_source,complete_group=complete_group)
    records=d.get('crop_guide')
    if not isinstance(records,list) or len(records)!=1:raise ValueError('Exactly one authoritative crop guide required')
    record=records[0];base=Path(contract_path).resolve().parent;root=Path(root).resolve()
    def checked(desc):
        if not isinstance(desc,dict) or not isinstance(desc.get('path'),str):raise ValueError('Missing framing descriptor')
        p=(base/desc['path']).resolve()
        if not p.is_file() or sha(p)!=desc.get('sha256'):raise ValueError('Stale or missing framing guide/metadata')
        return p
    image_path=checked(record);meta_path=checked(record.get('metadata'))
    if image_path.suffix.lower()!='.png' or meta_path!=image_path.with_suffix('.json'):
        raise ValueError('Guide requires PNG and adjacent JSON metadata')
    actual=json.loads(meta_path.read_text());expected['sha256']=record['sha256']
    if actual!=expected:raise ValueError('Guide metadata differs from current aspect/profiles/product framing')
    with Image.open(image_path) as im:
        if im.format!='PNG' or im.mode!='RGB' or im.size!=tuple(size) or im.tobytes()!=planning_image(expected).tobytes():
            raise ValueError('Guide pixels differ from deterministic authoritative planning image')
    try:path=str(image_path.relative_to(root))
    except ValueError:raise ValueError('Framing guide must be retained within project root')
    descriptor={'path':path,'sha256':record['sha256'],'use':'composition_guide_only','identity_authority':False}
    if binding['revision'] in (PRIMARY_REVISION,JEWELRY_REVISION,NECKLACE_REVISION,NECKLACE_FLAT_REVISION,TARGET_REVISION,AUTHENTIC_LAYOUT_REVISION,COMPLETE_GROUP_REVISION):
        prompt = (f'Compose an exact 4:3 master {size[0]}x{size[1]}. ' + expected['guidance'] + '\n')
        return descriptor, prompt, actual
    formats=('All seven ordinary export crops must retain complete items and authentic proportions. '
             if binding['revision']==CATEGORY_REVISION and kind!='perfume' else
             'All seven ordinary export crops and both square card panels must retain complete items and authentic proportions. ')
    prompt=('FRAMING GUIDE (final reference image): use ONLY as a non-rendering composition guide, never product identity or scenery. '
        f'Compose an exact4:3 master {size[0]}x{size[1]}. '+expected['guidance']+' '
        +formats+
        'Keep bottle/bag/jewelry body prominent independently of protruding parts. If containment and prominence conflict, repair the composition; never shrink declared bounds, remove parts or use filler.\n')
    return descriptor,prompt,actual

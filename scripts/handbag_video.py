"""Authenticated handbag video planning; rendered motion still requires independent QA."""
import math
from pathlib import Path
from product_types import IDENTITY_FIELDS, validate_handbag_identity


def component_union(record):
    """Explicit component inventory; absence needs reference-backed explanation."""
    components=record.get('components')
    if not isinstance(components,dict) or set(components)!={'body','handles','straps'}:
        raise ValueError('Explicit body, handles and straps component inventory required')
    boxes=[]
    for name,part in components.items():
        if not isinstance(part,dict): raise ValueError('Invalid component record')
        items=part.get('boxes')
        if not items:
            if (name=='body' or part.get('not_visible') is not True or not isinstance(part.get('reason'),str) or not part['reason'].strip()
                    or not isinstance(part.get('reference_ids'),list) or not part['reference_ids']
                    or any(not isinstance(ref,str) or not ref for ref in part['reference_ids'])):
                raise ValueError('Absent component needs explicit evidence and reference IDs')
            continue
        if not isinstance(items,list):raise ValueError('Component boxes must be a list')
        for box in items:
            if (not isinstance(box,list) or len(box)!=4 or any(type(v) not in (int,float) or not math.isfinite(v) for v in box)
                    or not 0<=box[0]<box[2]<=1 or not 0<=box[1]<box[3]<=1):
                raise ValueError('Invalid normalized component bounds')
            boxes.append(box)
    body=components['body']['boxes']
    if len(body)!=1 or body[0]!=record.get('body_box'):
        raise ValueError('Body bounds must equal the measured body component')
    union=[min(b[0] for b in boxes),min(b[1] for b in boxes),max(b[2] for b in boxes),max(b[3] for b in boxes)]
    if union!=record.get('product_box'):
        raise ValueError('Whole-product bounds must equal body/handles/straps union')
    return union


def compile_contract(plan, config, root, framing_primary=False):
    from video_request_contract import REVISION, SAFE_BOX
    if not plan.get('assessment_revision') or not plan.get('motion_revision'):
        raise ValueError('Handbag video requires current product assessment and motion revisions')
    contract = plan.get('shot_contract', {})
    if contract.get('revision') != REVISION:
        raise ValueError('Prepare the current structured video shot contract before spending')
    shots = contract.get('shots', [])
    views = plan.get('handbag_views')
    allowed = {'front', 'back', 'side', 'detail', 'interior', 'top', 'bottom'}
    if not isinstance(views, list) or not views or any(v not in allowed for v in views):
        raise ValueError('Handbag video requires explicit supported handbag_views')
    product = validate_handbag_identity(plan.get('handbag_identity') or {}, root, required_views=views)
    import handbag_video_inputs as selected_inputs
    selected = selected_inputs.KEY in plan  # opt-in: one or two selected canonical originals (validated below)
    references = {(str((Path(root)/r['path']).resolve()), r.get('sha256')) for r in plan.get('references', [])}
    for ref in product['references'] if not selected else ():
        if (str((Path(root)/ref['path']).resolve()), ref['sha256']) not in references:
            raise ValueError('Every handbag identity reference must be an exact video model input')
    facts = product['identity']
    if facts['branding'].get('status') == 'unknown':
        raise ValueError('Handbag readable branding payoff requires verified branding evidence')
    duration = plan['parameters']['duration']
    ending = config['video_format_policy']['ending']
    feature = plan.get('video_format') == 'feature'
    cutoff = duration + ending['extension_seconds'] - ending['feature_hold_seconds' if feature else 'short_hold_seconds']
    if not feature and not 4 <= duration + ending['extension_seconds'] <= 8:
        raise ValueError('Final short including outro must be 4–8 seconds')
    previous = 0; lines = []
    def box(value):
        if (not isinstance(value, list) or len(value) != 4 or any(type(v) not in (int,float) or not math.isfinite(v) for v in value)
                or not 0 <= value[0] < value[2] <= 1 or not 0 <= value[1] < value[3] <= 1):
            raise ValueError('Handbag framing needs finite normalized full-product and body boxes')
        return value
    for shot in shots:
        start,end = shot.get('start'),shot.get('end')
        if any(type(v) not in (int,float) or not math.isfinite(v) for v in (start,end)):
            raise ValueError('Shot boundaries must be finite seconds')
        if abs(start-previous) > .001 or not start < end <= duration:
            raise ValueError('Shot timeline must be contiguous and cover the generated duration')
        presence = shot.get('product_presence')
        if presence not in ('absent','reveal','visible') or not shot.get('action'):
            raise ValueError('Each shot needs product presence and a concrete action')
        if presence == 'reveal' and not shot.get('reveal_mechanism'):
            raise ValueError('Specify a physical reveal mechanism; never morph into a handbag')
        if presence != 'absent':
            if not isinstance(shot.get('product_views'),list) or not shot['product_views'] or not set(shot['product_views']) <= set(views):
                raise ValueError('Every product-visible shot needs authenticated supported views')
            component_union(shot)
            for name,part in shot['components'].items():
                if not part.get('boxes') and not set(part['reference_ids'])<=set(facts[name]['reference_ids']):
                    raise ValueError('Component absence references must authenticate that identity feature')
            full,body = box(shot.get('product_box')),box(shot.get('body_box'))
            if not (SAFE_BOX[0] <= full[0] <= body[0] < body[2] <= full[2] <= SAFE_BOX[2]
                    and SAFE_BOX[1] <= full[1] <= body[1] < body[3] <= full[3] <= SAFE_BOX[3]):
                raise ValueError('Whole handbag including handles and straps must fit the safe crop, with body inside')
            if max(body[2]-body[0],body[3]-body[1]) < .25:
                raise ValueError('Handbag body must be prominent independently of long straps')
        lines.append(f'{start:g}–{end:g}s | {presence.upper()}: {shot["action"]}' + (f' Reveal mechanism: {shot["reveal_mechanism"]}.' if presence=='reveal' else ''))
        previous=end
    if not shots or abs(previous-duration) > .001:
        raise ValueError('Shot timeline must cover the complete generation')
    final=shots[-1]
    if final.get('product_presence')!='visible' or final.get('branding_facing_camera') is not True or min(final['end'],cutoff)-final['start']<1:
        raise ValueError('Reserve at least 1s continuous readable authentic branding before the scripted ending begins')
    if selected:selected_inputs.validate(plan,product,views,shots)
    identity='; '.join(f'{key}: {facts[key]["value"]}' for key in IDENTITY_FIELDS if facts[key].get('status')!='unknown')
    result = ('AUTHORITATIVE HANDBAG SHOT AND FRAMING CONTRACT.\nIDENTITY: '+identity+'.\n'
        'Preserve exact model proportions, material grain, seams, hardware finish, closures, handles, strap attachments and authentic branding. '
        'Use only authenticated views: '+', '.join(views)+'. Never expose undocumented surfaces or invent unknown construction details. '
        +(selected_inputs.prompt(plan[selected_inputs.KEY],product) if selected else '')+
        'In every product-visible frame, keep the WHOLE handbag including handles and every visible strap inside x20–80%, y30–70%, with breathing room. '
        'Keep the body itself prominent independently of strap extent. Do not remove straps or shrink the body to satisfy framing. '
        'Maintain physical support, gravity, flexible-material motion and attached hardware without fused parts. '
        'Keep smooth camera motion flowing without product-scale growth during the readable final second.\n'
        +'\n'.join(lines)+f'\nThe editor starts the identity dissolve at {cutoff:g}s. '
        'Authentic branding must face the lens, unobstructed, sharp and readable for the final one second before that cutoff. '
        'Do not invent additional lettering or claims. Continue the physical scene to the end; scripted brand/name/Belle House identity is added afterward. '
        'ABSENT means no handbag, parts, packaging, silhouettes or product reflections. Never render planning guides or overlay text. '
        'These boxes are planning constraints only; independently inspect whole-product containment, body prominence and readable branding in the actual moving video and every exported crop.\n')

    if framing_primary:
        from image_crop_guide import primary_prompt
        result = primary_prompt(SAFE_BOX,'handbag',aspect='9:16').replace('photograph', 'video') + '\n' + result
        result = result.replace('Keep the body itself prominent independently of strap extent. Do not remove straps or shrink the body to satisfy framing. ',
                                'Keep readable authentic branding within the whole-product primary safe area. Camera distance may increase; preserve real dimensions and full attached strap length. ')
    return result


def measured_framing_passes(observed, binding=None):
    """Dense measurements supplement a separately attested full native-frame review."""
    try:
        if not binding or not binding.get('ok'):return False
        bound=binding['binding'];duration=bound['actual_duration'];fps=bound['fps'];frames=bound['frame_count']
        if any(observed.get(k)!=bound[k] for k in ('export_sha256','actual_duration','profile','crop_geometry_sha256')):return False
        coverage=observed.get('temporal_coverage',{})
        if (not isinstance(coverage,dict) or coverage.get('method')!='full_native_frame_review'
                or coverage.get('reviewed_frame_ranges')!=[[0,frames-1]]
                or coverage.get('reviewed_intervals')!=[[0,duration]]):return False
        timeline=observed.get('product_presence_timeline');samples=observed.get('measured_samples')
        if not isinstance(timeline,list) or not timeline or not isinstance(samples,list) or not samples:return False
        visible=[];previous=0
        for shot in timeline:
            start,end=shot.get('start'),shot.get('end')
            if (any(type(t) not in (int,float) or not math.isfinite(t) for t in (start,end))
                    or abs(start-previous)>1e-6 or not start<end<=duration
                    or shot.get('presence') not in {'absent','reveal','visible','ending'}):return False
            if shot['presence'] in {'reveal','visible'}:visible.append((start,end))
            previous=end
        if abs(previous-duration)>1e-6 or not visible:return False
        times=[]
        for sample in samples:
            t=sample.get('time_seconds')
            if type(t) not in (int,float) or not math.isfinite(t) or not 0<=t<duration:return False
            if not any(start<=t<end for start,end in visible):return False
            component_union(sample);body=sample['body_box']
            if not isinstance(sample.get('product_views'),list) or not sample['product_views'] or not set(sample['product_views'])<=set(bound['handbag_views']):return False
            for name,part in sample['components'].items():
                if not part.get('boxes') and not set(part['reference_ids'])<=set(bound['identity_reference_ids'][name]):return False
                if not part.get('boxes') and 'selected_reference_ids' in bound and not set(part['reference_ids'])<=set(bound['selected_reference_ids']):return False
            if max(body[2]-body[0],body[3]-body[1])<.25:return False
            times.append(t)
        if times!=sorted(set(times)):return False
        for start,end in visible:
            included=[t for t in times if start<=t<end]
            if (not included or included[0]-start>1/fps+.0001 or end-included[-1]>1/fps+.0001
                    or any(b-a>.2+.0001 for a,b in zip(included,included[1:]))):return False
        return True
    except (ValueError,KeyError,TypeError,ZeroDivisionError):return False


def gate(root,job,asset,context):
    """Derive required handbag contract from current evidence, never optional asset tags."""
    import hashlib,json,subprocess
    from fractions import Fraction
    result={'ok':False,'product_type':'handbag','sha256':(asset.get('file') or {}).get('sha256'),'context':context,'issues':[]}
    root=Path(root).resolve()
    def pin(descriptor):
        path=(root/descriptor['path']).resolve()
        if not path.is_relative_to(root) or hashlib.sha256(path.read_bytes()).hexdigest()!=descriptor['sha256']:
            raise ValueError('Video evidence path or bytes changed')
        return path
    try:
        descriptor=job.get('video_generation_plan')
        if not descriptor or descriptor!=asset.get('video_source_plan'):raise ValueError('Video must bind the current source plan')
        plan=json.loads(pin(descriptor).read_text())
        if plan.get('product_type')!='handbag' or plan.get('job_id')!=job['id'] or plan.get('handbag_identity')!=job.get('handbag_identity'):
            raise ValueError('Video source plan identity/category does not match current job')
        if plan.get('assessment_revision')!=job.get('product_details_assessment',{}).get('revision'):
            raise ValueError('Current product assessment differs from the video plan')
        cfg=json.loads((root/'config/workflow.json').read_text());compile_contract(plan,cfg,root)
        import handbag_video_inputs as selected_inputs
        if selected_inputs.KEY in plan:  # opt-in: the submitted composition must replay the same selected originals
            composition,composition_sha=selected_inputs.load_submitted((root/descriptor['path']).resolve())
            selected_inputs.require_submitted(plan,composition,root)
        manifest_path=pin(asset['video_export_manifest']);manifest=json.loads(manifest_path.read_text())
        matches=[r for r in manifest['exports'] if r.get('profile')==asset.get('export_profile') and r.get('output_sha256')==result['sha256']]
        if len(matches)!=1:raise ValueError('Video export must match one exact manifest member')
        if selected_inputs.KEY in plan and matches[0].get('submitted_composition_sha256')!=composition_sha:
            raise ValueError('Video export was not rendered against this submitted composition')
        import delivered_bytes
        entry=matches[0];export=(root/asset['path']).resolve()
        export_content=delivered_bytes.verified(root,export,result['sha256'])  # local, or a removed delivered copy's Drive bytes
        if export!=(manifest_path.parent/entry['filename']).resolve():raise ValueError('Video export path differs from manifest')
        if entry.get('source_sha256')!=asset.get('source_master_sha256'):raise ValueError('Video source master mismatch')
        source=pin({'path':entry['source'],'sha256':entry['source_sha256']})
        current_master=job.get('video_source_master')
        if not current_master or pin(current_master)!=source or current_master['sha256']!=entry['source_sha256']:
            raise ValueError('Export source differs from current authenticated video master')
        from export_media import probe
        source_info=probe(source)
        if source_info['kind']!='video' or abs(source_info['duration']-plan['parameters']['duration'])>.05:
            raise ValueError('Video master duration/type differs from source plan')
        raw=subprocess.run(['ffprobe','-v','error','-select_streams','v:0','-show_entries','stream=duration,nb_frames,avg_frame_rate,r_frame_rate','-of','json',str(export_content)],capture_output=True,text=True,check=True)
        stream=json.loads(raw.stdout)['streams'][0];duration=float(stream['duration']);fps=float(Fraction(stream['avg_frame_rate']));frames=int(stream['nb_frames'])
        if stream['avg_frame_rate']!=stream['r_frame_rate'] or not math.isfinite(duration) or duration<=0 or fps<=0 or frames<=0:raise ValueError('Video temporal metadata unsupported')
        if abs(duration-entry['output_info']['duration'])>.05:raise ValueError('Actual video duration differs from export evidence')
        fade=entry['ending']['fade_start_seconds']
        if not 0<fade<duration:raise ValueError('Invalid identity ending boundary')
        result.update(ok=True,shot_contract_revision=plan['shot_contract']['revision'],binding={'plan_sha256':descriptor['sha256'],'source_master_sha256':entry['source_sha256'],'export_sha256':result['sha256'],'profile':entry['profile'],'actual_duration':duration,'crop_geometry_sha256':hashlib.sha256(json.dumps(entry['geometry'],sort_keys=True).encode()).hexdigest(),'frame_count':frames,'fps':fps,'outro_start':fade,'handbag_views':plan['handbag_views'],'identity_reference_ids':{name:plan['handbag_identity']['identity'][name]['reference_ids'] for name in ('body','handles','straps') if name!='body'},
            **({'selected_reference_ids':[item['id'] for item in plan[selected_inputs.KEY]['selected']]} if selected_inputs.KEY in plan else {})})
    except (ValueError,KeyError,TypeError,OSError,subprocess.CalledProcessError) as exc:result['issues']=[str(exc)]
    return result

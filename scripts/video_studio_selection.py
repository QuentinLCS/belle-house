"""Choose a reviewed studio photograph for NEW video requests; never product identity truth."""
import hashlib
import json
from pathlib import Path

ROLES = {'studio': 'studio', 'detail': 'studio', 'extra': 'extra',
         'studio_alt': 'studio_alt', 'studio_fifth': 'studio_fifth'}
CRITERIA = ('authentic_identity', 'whole_product', 'prominence', 'readable_payoff',
            'portrait_crop', 'motion_potential', 'physical_coherence')


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def candidate_pool(review):
    """All registered studio masters, deduplicated across exported crops; hero is never a candidate."""
    pool = {}
    for asset in review.get('assets', []):
        role = ROLES.get(asset.get('role'))
        if not role:
            continue
        if not asset.get('master_path') or not asset.get('master_sha256'):
            raise ValueError('Registered studio candidate lacks its actual master path/hash; resolve explicitly before selection')
        key = asset['master_sha256']
        record = {'sha256':key, 'role':role, 'path':asset['master_path'],
                  'generation_binding':asset.get('generation_binding'),
                  'assessment_revision':asset.get('assessment_revision'),
                  # AGENTS r140: only when present, so earlier pools and pinned video contexts hash as before.
                  **({'identity_gate':asset['identity_gate']} if asset.get('identity_gate') else {})}
        if key in pool and pool[key] != record:
            raise ValueError('Conflicting studio master identity across derivative assets')
        pool[key] = record
    return pool


def source_context_sha(review):
    """Pin studio/identity inputs without a circular dependency on the saved video plan."""
    body = {'candidates':candidate_pool(review), 'product_name':review.get('product_name'),
            'product_type':review.get('product_type'), 'bottle_references':review.get('bottle_references'),
            'handbag_identity':review.get('handbag_identity'),
            'scent_assessment_revision':review.get('scent_assessment', {}).get('revision'),
            'product_details_revision':review.get('product_details_assessment', {}).get('revision')}
    if review.get('product_type') == 'jewelry':
        body['jewelry_identity'] = review.get('jewelry_identity')
    return hashlib.sha256(json.dumps(body,sort_keys=True,separators=(',',':')).encode()).hexdigest()


def choose(pool, evaluations):
    if not pool or len(evaluations) != len(pool) or {e.get('sha256') for e in evaluations} != set(pool):
        raise ValueError('Evaluate every current registered studio master, including boxed and fifth studios')
    eligible = []
    for e in evaluations:
        if e.get('disposition') in {'superseded', 'rejected', 'unusable'}:
            if not isinstance(e.get('reason'), str) or len(e['reason'].strip()) < 20:
                raise ValueError('Excluded historical/rejected studio requires its concrete reason')
            continue
        if e.get('disposition') != 'eligible':
            raise ValueError('Studio disposition must be explicit')
        observations = e.get('observations') or {}
        if set(observations) != set(CRITERIA) or any(not isinstance(v, str) or len(v.strip()) < 15 for v in observations.values()):
            raise ValueError('Record actual visual observations for every studio-selection criterion')
        if e.get('technical_source_pass') is not True or e.get('full_product_and_label_payoff_feasible') is not True:
            raise ValueError('An eligible studio must pass source, full-product crop and readable-payoff checks')
        scores = e.get('scores') or {}
        if set(scores) != set(CRITERIA) or any(type(v) is not int or not 1 <= v <= 5 for v in scores.values()):
            raise ValueError('Score every criterion from 1 to 5 after inspecting the actual image')
        eligible.append(e)
    if not eligible:
        raise ValueError('No suitable studio photograph; keep video pending, never fall back to hero')
    # Highest overall observed suitability, then payoff/crop/motion, then stable hash tie-break.
    return sorted(eligible, key=lambda e:(-sum(e['scores'].values()), -e['scores']['readable_payoff'],
                  -e['scores']['portrait_crop'], -e['scores']['motion_potential'], e['sha256']))[0]


def validate(plan, root, verify_chain=None, *, include_contract=False):
    root = Path(root).resolve()
    selection = plan.get('studio_selection') or {}
    if selection.get('revision') != 'video-studio-selection-r1':
        raise ValueError('New video requests require a best-studio selection; hero/context is not allowed')
    job = plan['job_id']
    review_path = (root/'data/state/reviews'/f'{job}.json').resolve()
    if not review_path.is_relative_to(root/'data/state/reviews'):
        raise ValueError('Invalid job review path')
    review = json.loads(review_path.read_text())
    if source_context_sha(review) != selection.get('source_context_sha256'):
        raise ValueError('Current studio/identity context changed; re-evaluate studio candidates')
    pool = candidate_pool(review)
    best = choose(pool, selection.get('candidates') or [])
    if selection.get('selected_sha256') != best['sha256']:
        raise ValueError('Selected image is not the highest-ranked eligible studio')
    selected = pool[best['sha256']]
    path = (root/selected['path']).resolve()
    if not path.is_relative_to(root) or not path.is_file() or sha(path) != selected['sha256']:
        raise ValueError('Selected studio master bytes changed or unavailable')
    binding = selected.get('generation_binding')
    if isinstance(binding, dict):
        if sha(root/binding['path']) != binding.get('sha256'):
            raise ValueError('Studio generation binding changed')
        binding = binding['path']
    if not binding:
        raise ValueError('Selected studio lacks authenticated generation provenance')
    if verify_chain is None:
        from image_request import verify_chain
    chain = verify_chain(root/binding, root=root, master_path=path, expected_master_sha256=selected['sha256'])
    if chain['job'] != job or ROLES.get(chain['role']) != selected['role']:
        raise ValueError('Studio provenance names another job or non-studio role')
    contract = chain['contract']
    import identity_gate  # AGENTS r140: a print-marked studio animates only after its passing identity gate
    identity_gate.require_for_export(root, contract, chain, selected.get('identity_gate'))
    original_hashes = {r.get('sha256') for r in plan.get('references', [])}
    inputs = {r.get('sha256') for r in contract.get('product_inputs', []) if r.get('model_input')}
    if not original_hashes.intersection(inputs):
        raise ValueError('Studio must share authenticated product identity inputs with the video')
    category = 'product_details_assessment' if review.get('product_type') in ('handbag','jewelry') else 'scent_assessment'
    if selected.get('assessment_revision') != review.get(category, {}).get('revision'):
        raise ValueError('Selected studio belongs to an obsolete product assessment')
    if not isinstance(selection.get('motion_adaptation'), str) or len(selection['motion_adaptation'].strip()) < 30:
        raise ValueError('Describe motion adapted to the selected actual studio photograph')
    return (selected, path, contract) if include_contract else (selected, path)


def submitted_source(selected):
    """The animated studio as recorded in the submitted composition, with its identity gate pin when it has one."""
    return {k: selected[k] for k in ('sha256', 'role', 'path', 'generation_binding', 'identity_gate') if k in selected}


def require_delivered_gate(root, composition):
    """Video delivery (AGENTS r140): a video animated from a print-marked studio leaves only with that studio's passing
    identity gate, re-checked from the pinned submitted composition. Videos submitted before r140 recorded no studio
    source; none of them animated a print-marked master."""
    import identity_gate
    root = Path(root)
    source = composition.get('studio_source')
    selected = (composition.get('studio_selection') or {}).get('selected_sha256')
    if source is None:
        if selected and identity_gate.master_marked(selected, root):
            raise ValueError('AGENTS r140: this video animated a print-marked studio without its passing identity gate')
        return None
    if selected is not None and source.get('sha256') != selected:
        raise ValueError('The animated studio source differs from the selected studio')
    binding = source.get('generation_binding')
    binding = binding.get('path') if isinstance(binding, dict) else binding
    marked = (identity_gate.master_marked(source.get('sha256'), root)
              or bool(binding) and identity_gate.bound_request_marked(root/binding, root))
    if not marked and source.get('identity_gate') is None:
        return None
    if source.get('identity_gate') is None:
        raise ValueError('AGENTS r140: this video animated a print-marked studio without its passing identity gate')
    record = identity_gate.load(source['identity_gate'], root)
    if record['master_sha256'] != source.get('sha256') or record['status'] != 'pass':
        raise ValueError('AGENTS r140: the animated studio failed its identity gate or the gate names another master')
    return record


def prompt(selection, index):
    return (f'\nSTUDIO SCENE REFERENCE (image {index}): the selected generated studio photograph, '
            'used only for scene composition, palette, lighting and motion direction. '
            'The earlier authentic original product references remain the sole product identity authority. '
            'Preserve the exact product, believable support and coherent physical lighting; '
            'do not animate an identity error or copy an added campaign logo. '
            'Adapt the landscape studio into the required portrait safe composition without shrinking '
            'or clipping the product; retain a continuous readable final live-action second. '
            + selection['motion_adaptation'].strip() + '\n')

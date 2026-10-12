"""Shared fixtures for product-photo provenance, request and observed-QA tests."""
import hashlib
import json
from pathlib import Path
from PIL import Image, ImageDraw

NOTE_IDS = ['bergamot', 'tea']


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def write_json(path, data):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2))
    return path


def master(path, colour):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    im = Image.new('RGB', (1448, 1086), colour)
    ImageDraw.Draw(im).rectangle((640, 320, 808, 780), fill='white')
    im.save(path)
    return path


def r2_contract(folder, role, product, guide):
    """A scene-contract-r2 shaped like current production (per-asset, relative paths)."""
    folder = Path(folder)
    prompt = folder / f'{role}-prompt.txt'
    prompt.write_text(f'{role} prompt')
    reference = folder / 'reference.jpg'
    if not reference.exists():
        reference.write_bytes(b'research reference')
    record = lambda p, **extra: {'path': str(p), 'sha256': sha(p), **extra}
    shots = {
        'hero': {'setting': 'atelier', 'pose': 'upright', 'viewpoint': 'eye level', 'framing': 'environment'},
        'studio': {'setting': 'paper studio', 'pose': 'lying', 'viewpoint': 'overhead', 'framing': 'arrangement'},
        'extra': {'setting': 'ceramic ledge', 'pose': 'inclined', 'viewpoint': 'low', 'framing': 'minimal'},
    }
    d = {
        'revision': 'scene-contract-r2', 'role': role, 'palette': ['lilac'], 'scene': 'specific scene',
        'set_variety': shots, 'recent_set_comparison': 'differs from Monday sets',
        'lighting': {'key_direction': 'left', 'hardness': 'soft', 'fill': 'weak', 'colour': 'neutral',
                     'atmosphere': 'clear air', 'reflection': 'broad', 'airborne_beams': False,
                     'sources': [{'position': 'left', 'visibility': 'off', 'colour': 'neutral', 'dominance': 'key'}]},
        'materials': 'clear glass', 'crop_plan': {'master': '4:3'},
        'product_inputs': [record(product, model_input=True)],
        'research_references': [record(reference, review_status='visually_reviewed', lesson='Selective light')],
        'prompt': [record(prompt)], 'crop_guide': [record(guide)],
    }
    return write_json(folder / f'{role}-scene-contract.json', d)


def compose_fixture(root, contracts=True):
    """Minimal real compose spec with one master per role and per-asset scene contracts."""
    root = Path(root)
    masters = {r: master(root / f'masters/{r}.png', c) for r, c in
               [('hero', '#556677'), ('studio', '#775566'), ('extra', '#667755')]}
    product = root / 'product.jpg'
    Image.new('RGB', (200, 400), 'white').save(product)
    guide = root / 'contracts/crop-guide.png'
    guide.parent.mkdir(parents=True, exist_ok=True)
    Image.new('RGB', (40, 30), 'black').save(guide)
    logo = root / 'logo.png'
    im = Image.new('RGBA', (100, 60), (0, 0, 0, 0))
    ImageDraw.Draw(im).rectangle((10, 10, 90, 50), fill=(0, 0, 0, 255))
    im.save(logo)
    Image.new('RGBA', (120, 120), (120, 70, 20, 255)).save(root / 'icon.png')
    cue = {'text': 'Tươi mát', 'source_url': 'https://example.com/source', 'basis': 'general_note'}
    notes = write_json(root / 'notes-spec.json', {
        'title': 'TEST', 'palette': {'logo_color': '#000000'},
        'layers': [{'label': 'NOTES', 'notes': [{'id': i, 'label': 'Hương', 'english': i, 'png': str(root / 'icon.png')} for i in NOTE_IDS]}],
        'descriptions': {'summary': {**cue, 'basis': 'brand_product'}, 'notes': {i: cue for i in NOTE_IDS}}})
    box = [0.43, 0.29, 0.57, 0.72]
    roles = {'hero': 'hero', 'studio': 'studio', 'scent-photo': 'extra'}
    assets = []
    for asset_id, role in roles.items():
        a = {'id': asset_id, 'source': str(masters[role]), 'expected_sha256': sha(masters[role]),
             'subject_box': box, 'protected_box': box, 'fit': 'crop', 'allow_peripheral_crop': True,
             'logo_color': '#000000'}
        if contracts:
            a['scene_contract'] = str(r2_contract(root / 'contracts', role, product, guide))
        assets.append(a)
    spec = {
        'output_dir': str(root / 'render'), 'logo': str(logo), 'notes_spec': str(notes),
        'notes_source': str(masters['extra']), 'notes_source_sha256': sha(masters['extra']),
        'notes_subject_box': box, 'paired_photo_sources': [str(masters['hero']), str(masters['studio'])],
        'subtitle': 'Chanel · Eau de Parfum', 'identity_name': 'Test', 'context': {'creative_revision': 'c1'},
        'assets': assets, 'profiles': ['square'],
    }
    return write_json(root / 'compose-spec.json', spec), masters, product, guide


SET_VARIETY = {
    'hero': {'setting_family': 'night-train-berth', 'support': 'lying_on_surface', 'pose': 'lying_label_up',
             'viewpoint': 'overhead', 'subject_scale': 'small_environmental'},
    'studio': {'setting_family': 'smoked-glass-studio', 'support': 'standing_on_surface', 'pose': 'upright',
               'viewpoint': 'eye_level', 'subject_scale': 'medium'},
    'extra': {'setting_family': 'fabric-sling-cyan', 'support': 'suspended', 'pose': 'inclined',
              'viewpoint': 'close_frontal', 'subject_scale': 'close_detail'},
}


def config(root, image_qa=None, scent_card_policy=None):
    cfg = {'image_set_direction_policy': {'max_standing_upright_photos': 1,
                                          'context_ledger': 'data/state/image-context-history.json'}}
    if image_qa is not None:
        cfg['image_qa_policy'] = image_qa
    if scent_card_policy is not None:
        cfg['scent_card_policy'] = scent_card_policy
    return write_json(Path(root) / 'config/workflow.json', cfg)


def ledger(root, entries):
    return write_json(Path(root) / 'data/state/image-context-history.json', {'revision': 'test', 'entries': entries})


def r3_contract(root, job, role, posting_date='2026-10-07', compared=(), reasons=(), variety=None,
                lesson=None, light_setup=None, **overrides):
    """A complete scene-contract-r3 under <root>/outputs/<job>/scene-contracts/."""
    root = Path(root)
    folder = root / 'outputs' / job / 'scene-contracts'
    folder.mkdir(parents=True, exist_ok=True)
    product = root / 'assets/products/test/front.jpg'
    if not product.exists():
        product.parent.mkdir(parents=True, exist_ok=True)
        Image.new('RGB', (200, 400), 'white').save(product)
    guide = folder / 'crop-guide.png'
    if not guide.exists():
        Image.new('RGB', (40, 30), 'black').save(guide)
    ref = folder / f'{role}-reference.jpg'
    ref.write_bytes(f'reference for {job} {role}'.encode())
    variety = variety or SET_VARIETY
    record = lambda p, **extra: {'path': str(Path(p).relative_to(folder) if Path(p).is_relative_to(folder) else '../../../' + str(Path(p).relative_to(root))), 'sha256': sha(p), **extra}
    d = {
        'revision': 'scene-contract-r3', 'role': role, 'job': job, 'product': 'Louis Vuitton Imagination',
        'posting_date': posting_date, 'feedback_revision': '2026-10-01-feedback-r44',
        'generation_contract_revision': '2026-10-01-r11', 'palette': ['navy', 'cyan', 'silver'],
        'scene': {'situation': 'A night-train sleeping berth with a folded navy travel garment on the bunk.',
                  'action': 'The closed bottle rests label-up in the fold of the garment.',
                  'anchors': ['rounded compartment window edge', 'brass luggage latch']},
        'composition': variety[role], 'set_variety': variety,
        'lighting': {'light_setup': light_setup or 'practical_mixed',
                     'dominant_effect': 'Cool blue window ambience fills the berth while a small warm reading lamp from camera right rakes across the garment.',
                     'visible_consequences': ['warm highlight on the right shoulder of the bottle', 'fabric folds cast short soft shadows toward the window'],
                     'fill_limit': 'Shadow side at least two stops below the lamp side.', 'atmosphere': 'clear air', 'airborne_beams': False,
                     'sources': [{'position': 'camera right', 'visibility': 'off frame', 'colour': 'warm 3000K', 'dominance': 'key'}]},
        'space': {'foreground': 'garment fold edge slightly out of focus', 'midground': 'bottle and folded garment',
                  'background': 'compartment wall and window edge falling off into darkness',
                  'scale_anchors': ['luggage latch at true size'], 'irregularity': 'creased fabric, worn latch paint',
                  'focus_falloff': 'background two stops softer, no painted blur'},
        'materials': {'transmitting_regions': 'clear glass body', 'through_glass': 'navy fabric and the dark wall visible through the body',
                      'opaque_regions': 'cap and printed lettering', 'packshot_lighting_excluded': True},
        'crop_plan': {'subject': 'whole bottle x35-65%, y28-72%, centred'},
        'avoid': ['coastal panorama'],
        'product_inputs': [record(product, model_input=True, use='identity_material_only')],
        'research_references': [record(ref, review_status='visually_reviewed', permitted_use='research only',
                                       lesson=lesson or f'{job} {role}: selective warm practical against cool ambient keeps negative space dark')],
        'crop_guide': [record(guide)],
        'week_comparison': {'iso_week': '', 'compared': [{'master_sha256': m} for m in compared], 'repetition_reasons': list(reasons)},
    }
    from image_set_direction import iso_week
    d['week_comparison']['iso_week'] = iso_week(posting_date)
    for key, value in overrides.items():
        d[key] = value
    return write_json(folder / f'{role}-scene-contract-r3.json', d)


def historical_request(contract, root, **unused):
    """Prepare a legacy replay fixture without claiming current production eligibility."""
    import image_request
    # Historical fixture: replay the old compiler, not a newly authorized production preparation.
    body, prompt, rid, _ = image_request.build_request(contract, root=root)
    folder = contract.parent / 'requests' / rid
    if folder.exists():
        raise ValueError("Historical request already exists; requests are immutable")
    folder.mkdir(parents=True)
    (folder / 'prompt.txt').write_text(prompt)
    request = write_json(folder / 'request.json', {**body, 'request_id': rid,
        'prompt_path': str((folder / 'prompt.txt').relative_to(root)), 'prepared_at': '2026-10-01T00:00:00+00:00'})
    return request


def bound_master(root, job, role, colour, **kw):
    """prepare -> (external tool) -> master -> bind. Returns (binding path, master path)."""
    import image_request
    contract = r3_contract(root, job, role, **kw)
    request = historical_request(contract, root=root)
    m = master(Path(root) / 'outputs' / job / 'masters' / f'{role}-r1.png', colour)
    binding = image_request.bind(request, m, 'test image tool', 'Sent prompt.txt and model input 1 exactly as recorded.', root=root)
    return binding, m


def ledger_entry(job, role, master_sha, composition, light_setup='broad_soft', week='2026-W41', recorded_at='2026-10-01T00:00:00+00:00', **extra):
    return {'job': job, 'role': role, 'iso_week': week, 'master_sha256': master_sha, 'composition': composition,
            'light_setup': light_setup, 'status': 'current', 'recorded_at': recorded_at, **extra}

#!/usr/bin/env python3
"""Row-86 seasonal master first-try exports: seven genuine centered crops plus fixed-slot logo.

Technical provenance only. No measured bounds are invented, no QA is performed or claimed;
every member is unreviewed advisory. Output goes to a fresh immutable outputs/ directory.
"""
import argparse
import hashlib
import io
import json
from datetime import datetime, timezone
from pathlib import Path
from PIL import Image, ImageOps
import compose_image_set
import desktop_generated_master as gm
import desktop_seasonal_graphic as seasonal
import desktop_seasonal_master_first_try as first_try
from desktop_prepared_delivery import require
from export_media import image_crop_frame
from first_try_image_exports import crop_geometry
from fixed_logo_slots import select_photo_logo

ROOT = Path(__file__).resolve().parents[1]
SPEC = 'seasonal-first-try-export-spec-r1'
SPEC_KEYS = {'revision', 'draft_job', 'depicted_job_ids', 'request_id', *first_try.PROVENANCE,
             'logo', 'logo_color', 'known_defects', 'output_dir'}
DEPENDENCIES = ('desktop_seasonal_master_first_try.py', 'first_try_image_exports.py', 'export_media.py',
                'fixed_logo_slots.py', 'layout_spacing.py', 'scent_card_blur.py', 'compose_image_set.py')
UNREVIEWED = 'Unreviewed first-try derivative: no native/mobile visual QA performed; quality_pass_claimed false.'
UNMEASURED = 'No measured primary bounds: genuine centered crop of the whole master; depicted perfumes may be clipped (advisory).'


def save(path, value): path.write_text(json.dumps(value, ensure_ascii=False, indent=2) + '\n')


def descriptor(root, path, dimensions):
    return {**seasonal.pin(root, path), 'bytes': path.stat().st_size, 'dimensions': dimensions}


def render(spec_path, root=ROOT):
    root = Path(root).resolve(); spec = json.loads(Path(spec_path).read_text())
    require(isinstance(spec, dict) and set(spec) == SPEC_KEYS and spec['revision'] == SPEC
            and spec['logo_color'] in ('#000000', '#FFFFFF') and isinstance(spec['depicted_job_ids'], list)
            and isinstance(spec['known_defects'], list) and all(isinstance(d, str) and d.strip() for d in spec['known_defects']),
            'Exact seasonal first-try export spec required')
    def check(): return first_try.first_try_authority(root, spec['draft_job'], spec['request_id'], spec, spec['depicted_job_ids'])
    master = check()['master']
    require(isinstance(spec['logo'], dict) and spec['logo'].get('path') == first_try.LOGO, 'Authentic Belle House logo pin required')
    mark = compose_image_set.logo_image(io.BytesIO(seasonal.bytes_at(root, spec['logo'])), spec['logo_color'])
    renderer = seasonal.pin(root, root / first_try.RENDERER)
    require(renderer['sha256'] == hashlib.sha256(Path(__file__).read_bytes()).hexdigest(), 'Pinned renderer is not the executing code')
    profiles = seasonal.pin(root, root / first_try.PROFILES); sizes = json.loads(seasonal.bytes_at(root, profiles))['profiles']
    output = (root / spec['output_dir']).resolve()
    require(output.is_relative_to(root / 'outputs') and output != root / 'outputs' and not output.exists(),
            'Fresh immutable repository outputs directory required')
    with Image.open(io.BytesIO(master)) as im: size = ImageOps.exif_transpose(im).size
    output.mkdir(parents=True)
    head = {'revision': first_try.EXPORTS, 'draft_job': spec['draft_job'], 'request_id': spec['request_id'],
            **{k: spec[k] for k in first_try.PROVENANCE}, 'logo': spec['logo'], 'logo_color': spec['logo_color'],
            'profile_config': profiles, 'renderer': renderer,
            'renderer_dependencies': {n: seasonal.pin(root, root / 'scripts' / n) for n in DEPENDENCIES},
            'new_model_calls': 0, 'shared_state_mutations': False, 'quality_pass_claimed': False, 'visual_review_performed': False}
    save(output / 'manifest.json', {**head, 'status': 'in_progress_not_deliverable', 'exports': []})
    exports = []
    for profile in gm.FORMATS:
        w, h = sizes[profile]['size']; mobile_size = [360, round(360 * h / w)]
        geometry = crop_geometry(size, [w, h])  # whole-master centre; no primary bounds are invented
        frame = image_crop_frame(io.BytesIO(master), geometry)  # exact validated bytes, uniform resize
        overlay, layout = select_photo_logo(frame, mark, profile, anchor='auto', color=spec['logo_color'],
                                            edge_padding_ratio=.065, exclusion_boxes=[])
        frame.alpha_composite(overlay); frame = frame.convert('RGB')
        native, mobile, layout_path = (output / (profile + s) for s in ('.png', '-360.png', '-layout.json'))
        frame.save(native); frame.resize(tuple(mobile_size), Image.Resampling.LANCZOS).save(mobile); save(layout_path, layout)
        defects = [UNREVIEWED, UNMEASURED, *spec['known_defects']]
        if geometry['upscaled']: defects.append(f"Genuine crop {geometry['native_content_size']} upscaled to {w}x{h}; softness unreviewed.")
        if not layout['screen_passed']: defects.append('Best of six fixed logo slots (' + layout['anchor'] + ') failed the automated screen; advisory.')
        exports.append({'profile': profile, 'asset_id': f"{gm.PARENT}-seasonal-master-{spec['request_id']}-{profile}",
                        'native': descriptor(root, native, [w, h]), 'mobile': descriptor(root, mobile, mobile_size),
                        'layout': seasonal.pin(root, layout_path), 'geometry': geometry, 'logo_anchor': layout['anchor'],
                        'known_defects': defects, 'quality_status': 'unreviewed', 'quality_pass_claimed': False,
                        'visual_review_performed': False})
    check()  # every pinned input, registry row and receipt still identical after rendering
    result = {**head, 'status': 'complete_technical_advisory', 'created_at': datetime.now(timezone.utc).isoformat(), 'exports': exports}
    save(output / 'manifest.json', result)
    return result


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__); parser.add_argument('spec'); args = parser.parse_args()
    r = render(args.spec)
    print(json.dumps({'revision': r['revision'], 'exports': len(r['exports']), 'quality_pass_claimed': False}))

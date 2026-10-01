#!/usr/bin/env python3
"""Local multi-format image/video exports. No model, network or review-state writes."""
import argparse
import hashlib
import json
import math
import re
import shutil
import subprocess
import tempfile
from pathlib import Path
from PIL import Image, ImageOps

ROOT = Path(__file__).resolve().parents[1]
PROFILES = ROOT / 'config/export-profiles.json'


def sha(path):
    h = hashlib.sha256()
    with Path(path).open('rb') as f:
        for block in iter(lambda: f.read(1024 * 1024), b''):
            h.update(block)
    return h.hexdigest()


def probe(path):
    try:
        with Image.open(path) as im:
            if getattr(im, 'n_frames', 1) > 1:
                raise ValueError('Animated images need an explicit video conversion first')
            return {'kind': 'image', 'size': list(ImageOps.exif_transpose(im).size)}
    except (OSError, SyntaxError):
        pass
    r = subprocess.run(['ffprobe', '-v', 'error', '-show_streams', '-show_format', '-of', 'json', str(path)], capture_output=True, text=True, check=True)
    data = json.loads(r.stdout)
    v = next(s for s in data['streams'] if s['codec_type'] == 'video')
    rotation = int(v.get('tags', {}).get('rotate', 0))
    for side in v.get('side_data_list', []):
        rotation = int(side.get('rotation', rotation))
    if rotation % 360 or v.get('sample_aspect_ratio', '1:1') not in ('1:1', '0:1', 'N/A'):
        raise ValueError('Normalize video rotation/non-square pixels before exporting')
    return {'kind': 'video', 'size': [v['width'], v['height']],
            'duration': float(v.get('duration') or data['format']['duration']),
            'audio': any(s['codec_type'] == 'audio' for s in data['streams'])}


def geometry(size, target, protected=(0, 0, 1, 1), focal=(.5, .5), mode='auto', subject_box=None, allow_peripheral_crop=False):
    sw, sh = size
    tw, th = target
    if len(protected) != 4 or not all(math.isfinite(x) and 0 <= x <= 1 for x in protected):
        raise ValueError('protected_box must be normalized [left, top, right, bottom]')
    if protected[0] >= protected[2] or protected[1] >= protected[3]:
        raise ValueError('protected_box has no area')
    if len(focal) != 2 or not all(math.isfinite(x) and 0 <= x <= 1 for x in focal):
        raise ValueError('focal_point must be normalized [x, y]')
    if mode not in ('auto', 'crop'):
        raise ValueError('Media must fill the frame: use crop, never a padded canvas')
    if subject_box is not None:
        if (len(subject_box)!=4 or not all(math.isfinite(v) and 0<=v<=1 for v in subject_box) or
                subject_box[0]>=subject_box[2] or subject_box[1]>=subject_box[3]):
            raise ValueError('subject_box must describe the inspected bottle bounds')
        # Center the bottle itself, not the combined asymmetrical prop arrangement.
        focal=((subject_box[0]+subject_box[2])/2, focal[1])
    if allow_peripheral_crop and subject_box is None:
        raise ValueError('Peripheral cropping requires inspected bottle bounds')
    requested_protected=protected
    if allow_peripheral_crop:
        protected=subject_box  # Keep the bottle; decorative edges may leave the frame.
    # Exact target ratio, even native crop dimensions for H.264 chroma alignment.
    g = math.gcd(tw, th)
    rx, ry = tw // g, th // g
    max_width = sw
    if subject_box is not None:
        # A slightly off-centre source can still yield a centred full-frame
        # crop by trimming its longer side. Never clamp and shift the bottle.
        center = focal[0] * sw
        max_width = 2 * min(center, sw-center)
    k = int(min(max_width / rx, sh / ry)) // 2 * 2
    if k < 2:
        raise ValueError('Source too small for this aspect ratio')
    cw, ch = rx * k, ry * k
    x = min(max(round(focal[0] * sw - cw / 2), 0), sw - cw) // 2 * 2
    y = min(max(round(focal[1] * sh - ch / 2), 0), sh - ch) // 2 * 2
    # Preserve the whole protected subject when an otherwise valid crop only
    # needs a vertical adjustment. Horizontal bottle centering stays strict.
    low=max(0, math.ceil((protected[3]*sh-ch)/2)*2)
    high=min(sh-ch, math.floor(protected[1]*sh/2)*2)
    if low<=high:y=min(max(y,low),high)
    safe = (protected[0] * sw >= x and protected[1] * sh >= y and
            protected[2] * sw <= x + cw and protected[3] * sh <= y + ch)
    if not safe:
        raise ValueError('Crop would remove protected content; reframe the source or compose a dedicated layout')
    crop = [x, y, x + cw, y + ch]
    result = {'fit': 'crop', 'crop_box_pixels': crop, 'native_content_size': [cw, ch],
            'scaled_content_size': list(target), 'output_size': list(target),
            'offset': [0, 0], 'upscaled': tw / cw > 1.000001,
            'layout_review_required': False,
            'protection_basis': 'Supplied content bounds; no automatic object or text detection'}
    if allow_peripheral_crop:
        result['peripheral_crop']={'allowed':True,'original_arrangement_box':list(requested_protected),
            'arrangement_trimmed':not (requested_protected[0]*sw>=x and requested_protected[1]*sh>=y and
                                      requested_protected[2]*sw<=x+cw and requested_protected[3]*sh<=y+ch)}
    if subject_box is not None:
        result['subject_centering']={'source_box_pixels':[subject_box[0]*sw,subject_box[1]*sh,subject_box[2]*sw,subject_box[3]*sh],
                                     'horizontal_target':.5,'tolerance':.01}
        require_full_frame(result, size)
    return result


def require_full_frame(g, source_size=None):
    """Also reject saved legacy/tampered plans before rendering or delivery."""
    if (g.get('fit') != 'crop' or g.get('offset') != [0, 0] or
            g.get('scaled_content_size') != g.get('output_size')):
        raise ValueError('Padded media is forbidden; reframe for an edge-to-edge crop')
    box = g.get('crop_box_pixels', [])
    if len(box) != 4:
        raise ValueError('Missing crop geometry')
    cw, ch = box[2]-box[0], box[3]-box[1]
    if source_size and not (0 <= box[0] < box[2] <= source_size[0] and
                            0 <= box[1] < box[3] <= source_size[1]):
        raise ValueError('Crop extends outside the source; blank edges are forbidden')
    tw, th = g['output_size']
    if min(cw, ch, tw, th) <= 0 or cw * th != ch * tw:
        raise ValueError('Crop ratio does not match output; stretching is forbidden')
    anchor=g.get('subject_centering')
    if anchor:
        subject=anchor['source_box_pixels']
        if not (box[0]<=subject[0]<subject[2]<=box[2] and box[1]<=subject[1]<subject[3]<=box[3]):
            raise ValueError('Crop cuts the bottle; use a dedicated composition')
        position=((subject[0]+subject[2])/2-box[0])/cw
        if abs(position-.5)>.01:
            raise ValueError('Bottle cannot stay centered in this crop; recompose the source')


def profile_target(item, name, profiles):
    default=profiles[name]['size'];target=item.get('profile_sizes',{}).get(name,default)
    if (len(target)!=2 or any(not isinstance(v,int) or v<=0 for v in target)
        or any(v>d for v,d in zip(target,default)) or abs(target[0]/target[1]-default[0]/default[1])>.001):
        raise ValueError('Explicit profile size must preserve ratio and not exceed the standard canvas')
    if target!=default and min(target)<1080:raise ValueError('Reduced still export must retain at least 1080 pixels on its short side')
    return list(target)

def build_plan(spec_path):
    spec_path = Path(spec_path).resolve()
    spec = json.loads(spec_path.read_text())
    base = spec_path.parent
    profiles = json.loads(PROFILES.read_text())['profiles']
    output = (base / spec['output_dir']).resolve()
    if output.exists():
        raise ValueError('Output directory already exists; choose a new revision')
    plans, ids = [], set()
    for item in spec['assets']:
        asset_id = item['id']
        if not re.fullmatch(r'[a-zA-Z0-9_-]+', asset_id) or asset_id in ids:
            raise ValueError('Asset IDs must be unique safe filenames')
        ids.add(asset_id)
        source = (base / item['source']).resolve()
        meta = probe(source)
        source_hash = sha(source)
        if item.get('expected_sha256') and item['expected_sha256'] != source_hash:
            raise ValueError('Source changed: ' + asset_id)
        bg = item.get('background', '#F3F0E9')
        if not re.fullmatch(r'#[0-9a-fA-F]{6}', bg):
            raise ValueError('background must be a six-digit hex colour')
        defaults = ([n for n,p in profiles.items() if not p.get('optional') or n == 'collage-left'])
        if meta['kind']=='video':
            defaults=json.loads((ROOT/'config/workflow.json').read_text())['video_source_policy']['default_export_profiles']
        selected = item.get('profiles', spec.get('profiles', defaults))
        if not selected or len(selected) != len(set(selected)):
            raise ValueError('Profiles must be nonempty and unique')
        for name in selected:
            target = profile_target(item,name,profiles)
            mode = item.get('fit', 'auto')
            if meta['kind'] == 'video':
                if mode not in ('auto', 'crop'):
                    raise ValueError('Video must fill the frame: use crop, never a padded canvas')
                mode = 'crop'  # Unsafe framing stops; never silently shrink onto a canvas.
            if item.get('allow_peripheral_crop') and meta['kind']!='image':
                raise ValueError('Peripheral prop cropping is an image policy; video action bounds stay protected')
            geom = geometry(meta['size'], target, item.get('protected_box', [0, 0, 1, 1]),
                            item.get('focal_point', [.5, .5]), mode, item.get('subject_box'), item.get('allow_peripheral_crop', False))
            requested_target = list(target)
            if meta['kind'] == 'video' and geom['upscaled']:
                # Preserve the inspected crop. A larger delivery canvas cannot
                # recover lettering/detail discarded by a landscape crop.
                target = list(geom['native_content_size'])
                geom.update(scaled_content_size=target, output_size=target,
                            offset=[0, 0], upscaled=False)
            if meta['kind'] == 'video':
                if any(v % 2 for v in target):
                    raise ValueError(f'{name}: video output {target} must have even dimensions for H.264')
                geom['requested_output_size'] = requested_target
                geom['resolution_policy'] = 'no_upscale_after_crop'
            entry = {'asset_id': asset_id, 'profile': name, 'source': str(source),
                     'source_sha256': source_hash, 'source_info': meta, 'geometry': geom,
                     'background': bg, 'context': item.get('context', spec.get('context', {})),
                     'filename': asset_id + '-' + name + ('.png' if meta['kind'] == 'image' else '.mp4'),
                     'approved_for_delivery': False, 'review_required': True}
            # Optional already composed, transparent full-canvas branding per aspect.
            overlay = item.get('overlays', {}).get(name)
            if overlay:
                op = (base / overlay['path']).resolve()
                with Image.open(op) as im:
                    if list(im.size) != target or im.mode != 'RGBA':
                        raise ValueError('Overlay must be exact-sized RGBA for ' + name)
                    if meta['kind'] == 'video':
                        opaque = sum(im.getchannel('A').histogram()[240:]) / (im.width * im.height)
                        if opaque > .25:
                            raise ValueError('Video branding must be transparent lettering/logo, not an opaque end card')
                start = float(overlay.get('start_seconds', 0))
                end = float(overlay.get('end_seconds', meta.get('duration', 0)))
                if meta['kind'] == 'video' and not (0 <= start < end <= meta['duration'] + .001):
                    raise ValueError('Overlay timing must be inside source runtime')
                entry['overlay'] = {'path': str(op), 'sha256': sha(op), 'start_seconds': start, 'end_seconds': end}
            plans.append(entry)
    if not plans:
        raise ValueError('No assets')
    return {'schema_version': 1, 'spec_sha256': sha(spec_path), 'profile_config_sha256': sha(PROFILES),
            'output_dir': str(output), 'new_model_calls': 0, 'delivery_approval': False,
            'exports': plans}


def render(entry, dest):
    source = Path(entry['source'])
    if sha(source) != entry['source_sha256']:
        raise ValueError('Source changed during export')
    g = entry['geometry']
    require_full_frame(g, probe(source)['size'])
    overlay = entry.get('overlay')
    if overlay and sha(overlay['path']) != overlay['sha256']:
        raise ValueError('Overlay changed during export')
    if entry['source_info']['kind'] == 'image':
        with Image.open(source) as im:
            im = ImageOps.exif_transpose(im).convert('RGBA').crop(tuple(g['crop_box_pixels']))
            im = im.resize(tuple(g['scaled_content_size']), Image.Resampling.LANCZOS)
            canvas = im
            if overlay:
                with Image.open(overlay['path']) as layer:
                    canvas.alpha_composite(layer)
            canvas.convert('RGB').save(dest)
    else:
        box = g['crop_box_pixels']; native = (box[2] - box[0], box[3] - box[1])
        # Measure the real crop: recorded native size/upscaled flags are not trusted.
        if g['upscaled'] or any(o > n for o, n in zip(g['output_size'], native)):
            raise ValueError('Video upscaling is disabled; rebuild the export plan at native crop resolution')
        if any(v % 2 for v in g['output_size']):
            raise ValueError('Video output dimensions must be even for H.264')
        x, y, right, bottom = g['crop_box_pixels']
        rw, rh = g['scaled_content_size']; tw, th = g['output_size']; px, py = g['offset']
        vf = f'crop={right-x}:{bottom-y}:{x}:{y},scale={rw}:{rh}:flags=lanczos,setsar=1'
        cmd = ['ffmpeg', '-hide_banner', '-loglevel', 'error', '-nostdin', '-n', '-i', str(source)]
        if overlay:
            cmd += ['-i', overlay['path'], '-filter_complex',
                    f'[0:v:0]{vf}[base];[base][1:v:0]overlay=0:0:eof_action=repeat:enable=\'between(t,{overlay["start_seconds"]},{overlay["end_seconds"]})\'[out]',
                    '-map', '[out]']
        else:
            cmd += ['-vf', vf, '-map', '0:v:0']
        cmd += ['-map', '0:a:0?', '-c:v', 'libx264', '-preset', 'medium', '-crf', '18',
                '-pix_fmt', 'yuv420p', '-r', '24', '-fps_mode', 'cfr', '-c:a', 'aac',
                '-b:a', '192k', '-map_metadata', '-1', '-movflags', '+faststart', str(dest)]
        subprocess.run(cmd, check=True, capture_output=True, text=True)
    actual = probe(dest)
    if actual['size'] != g['output_size']:
        raise ValueError('Export dimensions failed verification')
    if actual['kind'] == 'video' and abs(actual['duration'] - entry['source_info']['duration']) > .1:
        raise ValueError('Export duration drifted beyond tolerance')
    entry['output_info'] = actual
    entry['output_sha256'] = sha(dest)


def execute(plan):
    output = Path(plan['output_dir'])
    output.parent.mkdir(parents=True, exist_ok=True)
    stage = Path(tempfile.mkdtemp(prefix='.media-export-', dir=output.parent))
    try:
        for entry in plan['exports']:
            render(entry, stage / entry['filename'])
        (stage / 'manifest.json').write_text(json.dumps(plan, ensure_ascii=False, indent=2) + '\n')
        if output.exists():
            raise ValueError('Output directory appeared during export; refusing overwrite')
        stage.rename(output)
    except Exception:
        shutil.rmtree(stage)
        raise
    return output


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('spec', help='JSON spec; paths relative to its directory')
    parser.add_argument('--plan', action='store_true', help='Inspect crop geometry without rendering')
    args = parser.parse_args()
    try:
        plan = build_plan(args.spec)
        if args.plan:
            print(json.dumps(plan, ensure_ascii=False, indent=2))
        else:
            output = execute(plan)
            print(f'{len(plan["exports"])} local exports saved to {output}; review required; zero model calls.')
    except (ValueError, KeyError, OSError, subprocess.CalledProcessError) as exc:
        parser.exit(1, f'Export stopped: {exc}\n')


if __name__ == '__main__':
    main()

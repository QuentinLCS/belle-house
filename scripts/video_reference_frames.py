#!/usr/bin/env python3
"""Create chronological, timestamped video-review sheets. Never marks media reviewed."""
import argparse
import hashlib
import json
import math
from fractions import Fraction
from pathlib import Path
import subprocess

from PIL import Image, ImageDraw


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('video', type=Path)
    ap.add_argument('output', type=Path, help='New local/ignored directory')
    ap.add_argument('--start', type=float, default=0)
    ap.add_argument('--end', type=float)
    ap.add_argument('--every', type=float, default=1, help='Sampling interval in seconds')
    args = ap.parse_args()
    probe = json.loads(subprocess.check_output([
        'ffprobe', '-v', 'error', '-select_streams', 'v:0',
        '-show_entries', 'stream=avg_frame_rate,r_frame_rate:format=duration',
        '-of', 'json', str(args.video)]))
    stream = probe['streams'][0]
    fps = float(Fraction(stream['avg_frame_rate']))
    if stream['avg_frame_rate'] != stream['r_frame_rate']:
        ap.error('Variable frame rate requires actual per-frame timestamps; unsupported here.')
    duration = float(probe['format']['duration'])
    end = min(args.end if args.end is not None else duration, duration)
    if args.every <= 0 or not 0 <= args.start < end:
        ap.error('Require positive interval and 0 <= start < end.')
    step = max(1, round(args.every * fps))
    first, last = math.ceil(args.start * fps - 1e-8), math.ceil(end * fps - 1e-8) - 1
    args.output.mkdir(parents=True, exist_ok=False)
    pattern = args.output / 'frame-%04d.jpg'
    select = f'select=between(n\\,{first}\\,{last})*not(mod(n-{first}\\,{step})),scale=480:-2'
    subprocess.run(['ffmpeg', '-v', 'error', '-i', str(args.video), '-vf', select,
                    '-fps_mode', 'vfr', '-q:v', '3', str(pattern)], check=True)
    frames = sorted(args.output.glob('frame-*.jpg'))
    timestamps = [(first + i * step) / fps for i in range(len(frames))]
    sheets = []
    for page in range(math.ceil(len(frames) / 24)):
        subset = frames[page * 24:(page + 1) * 24]
        sheet = Image.new('RGB', (1440, math.ceil(len(subset) / 4) * 226), '#ecece8')
        draw = ImageDraw.Draw(sheet)
        for i, frame in enumerate(subset):
            im = Image.open(frame)
            im.thumbnail((356, 200))
            x, y = (i % 4) * 360, (i // 4) * 226
            sheet.paste(im, (x, y))
            draw.text((x + 5, y + 204), f'{timestamps[page * 24 + i]:.2f}s', fill='black')
        path = args.output / f'sheet-{page + 1}.jpg'
        sheet.save(path, quality=90)
        sheets.append(str(path))
    report = {'source': str(args.video), 'source_sha256': hashlib.sha256(args.video.read_bytes()).hexdigest(),
              'duration': duration, 'native_fps': fps, 'start': args.start, 'end': end,
              'sample_interval': step / fps, 'timestamps': timestamps, 'sheets': sheets,
              'status': 'extracted_not_yet_visually_reviewed',
              'limitation': 'Sampling can miss motion between frames; inspect native frames around fast transitions. Audio not assessed.'}
    (args.output / 'manifest.json').write_text(json.dumps(report, indent=2) + '\n')
    print(json.dumps({'frames': len(frames), 'sheets': sheets}))


if __name__ == '__main__':
    main()

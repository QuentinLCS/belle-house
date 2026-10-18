"""Write the exact turned copy of one authentic original for a print-orientation-r2 contract (AGENTS r140).

usage: turned_reference.py <original.png> --rotation clockwise_90|counterclockwise_90 --out <turned.png> --contract <contract.json>

clockwise_90 turns an upright packshot so its cap points to the right of the frame; counterclockwise_90 to the left.
The output is a lossless pixel rotation (no resampling); prints the print_orientation_reference fields, with paths
relative to the contract, ready to pin. Never overwrites.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path

from PIL import Image

ROTATIONS = {'clockwise_90': Image.Transpose.ROTATE_270, 'counterclockwise_90': Image.Transpose.ROTATE_90}


def write(original, rotation, out):
    out = Path(out)
    if out.exists():
        raise ValueError(f'{out} exists; a turned reference is written once')
    out.parent.mkdir(parents=True, exist_ok=True)
    with Image.open(original) as im:
        keep = {k: im.info[k] for k in ('icc_profile', 'transparency') if k in im.info}  # colour meaning travels with the pixels
        im.transpose(ROTATIONS[rotation]).save(out, format='PNG', **keep)
    return out


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('original')
    ap.add_argument('--rotation', required=True, choices=sorted(ROTATIONS))
    ap.add_argument('--out', required=True)
    ap.add_argument('--contract', required=True)
    a = ap.parse_args()
    out = write(a.original, a.rotation, a.out)
    h = lambda p: hashlib.sha256(Path(p).read_bytes()).hexdigest()
    base = Path(a.contract).resolve().parent
    print(json.dumps({'print_orientation_revision': 'print-orientation-r2', 'print_orientation_reference': {
        'path': os.path.relpath(out.resolve(), base), 'sha256': h(out), 'source_sha256': h(a.original), 'rotation': a.rotation}}, indent=2))


if __name__ == '__main__':
    main()

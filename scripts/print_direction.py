"""Deterministic print-direction check of a generated master (AGENTS r140).

Apple Vision reads the master's text lines and their reading direction. The product's own label words
(from the contract's product name) are compared with the direction the typed pose implies: an upright
product reads level, a product lying on its side reads along the frame's vertical axis. Other poses have
no fixed expectation and are left to the independent visual identity check. Read-only; macOS only.
"""
import hashlib
import json
import re
import statistics
import subprocess
from pathlib import Path

REVISION = 'print-direction-r1'
SOURCE = Path(__file__).resolve().parent / 'vision_text.swift'
CACHE = Path(__file__).resolve().parents[1] / 'tmp' / 'vision-text'
MIN_CONFIDENCE = 0.5
TURNED = 45.0  # folded angle at or above which a line reads along the vertical axis
EXPECTATION = {'upright': 'level', 'lying_on_side': 'turned'}


def source_sha256():
    return hashlib.sha256(SOURCE.read_bytes()).hexdigest()


def binary(runner=subprocess.run):
    """The helper compiled once per exact source revision."""
    out = CACHE / source_sha256()[:16] / 'vision_text'
    if not out.is_file():
        out.parent.mkdir(parents=True, exist_ok=True)
        done = runner(['swiftc', '-O', str(SOURCE), '-o', str(out)], capture_output=True, timeout=600)
        if done.returncode != 0 or not out.is_file():
            raise ValueError('Could not build the Vision text helper: ' + done.stderr.decode(errors='replace')[-300:])
    return out


def read_lines(image, runner=subprocess.run):
    done = runner([str(binary(runner)), str(image)], capture_output=True, timeout=300)
    if done.returncode != 0:
        raise ValueError('Vision text reading failed: ' + done.stderr.decode(errors='replace')[-300:])
    return json.loads(done.stdout)


def label_tokens(contract):
    """Words of the exact product name that can appear on the label (3+ letters, case-folded)."""
    words = re.findall(r"[^\W\d_]{3,}", str(contract.get('product', '')), flags=re.UNICODE)
    return sorted({w.casefold() for w in words} - {'eau', 'parfum', 'toilette', 'cologne', 'the', 'and', 'for'})


def folded(angle):
    """0 for a level line, 90 for a line along the vertical axis, whichever way it reads."""
    a = abs(float(angle)) % 180.0
    return 180.0 - a if a > 90.0 else a


def check(contract, lines):
    pose = (contract.get('composition') or {}).get('pose')
    expected = EXPECTATION.get(pose)
    tokens = label_tokens(contract)
    matched = [l for l in lines if l.get('confidence', 0) >= MIN_CONFIDENCE
               and any(t in re.sub(r'\s+', '', str(l.get('text', ''))).casefold() for t in tokens)]
    result = {'revision': REVISION, 'pose': pose, 'expected': expected, 'label_tokens': tokens,
              'matched_lines': matched, 'lines_read': len(lines)}
    if expected is None:
        return {**result, 'status': 'not_applicable', 'reason': 'this pose has no fixed print direction; the visual identity check decides'}
    if not matched:
        return {**result, 'status': 'uncertain', 'reason': 'no label word read with enough confidence; the visual identity check decides'}
    angles = [folded(l['angle_deg']) for l in matched]
    readings = {'turned' if a >= TURNED else 'level' for a in angles}
    result['median_folded_angle_deg'] = round(statistics.median(angles), 1)
    if len(readings) > 1:
        # Conflicting label words (stray lettering, a second surface): never a deterministic pass or fail.
        return {**result, 'observed': 'conflicting', 'status': 'uncertain',
                'reason': 'label words read in different directions; the visual identity check decides'}
    observed = readings.pop()
    return {**result, 'observed': observed, 'status': 'pass' if observed == expected else 'fail'}


def measure(contract, master, runner=subprocess.run):
    return {**check(contract, read_lines(master, runner)), 'tool': {'helper': 'scripts/vision_text.swift', 'source_sha256': source_sha256()},
            'master_sha256': hashlib.sha256(Path(master).read_bytes()).hexdigest()}


if __name__ == '__main__':
    import argparse
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('contract')
    ap.add_argument('master')
    a = ap.parse_args()
    print(json.dumps(measure(json.loads(Path(a.contract).read_text()), a.master), ensure_ascii=False, indent=2))

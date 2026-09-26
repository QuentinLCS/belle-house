#!/usr/bin/env python3
"""Build a self-contained source/generation comparison; never approves or uploads."""
import argparse
import base64
import hashlib
import html
import json
from pathlib import Path
from urllib.parse import urlsplit
from PIL import Image

ROOT = Path(__file__).resolve().parents[1]


def file_info(relative):
    path = (ROOT / relative).resolve()
    if not path.is_relative_to(ROOT):
        raise ValueError('Review assets must live inside this project')
    raw = path.read_bytes()
    with Image.open(path) as im:
        mime = Image.MIME[im.format]
        dimensions = list(im.size)
    return {'data': 'data:' + mime + ';base64,' + base64.b64encode(raw).decode(),
            'sha256': hashlib.sha256(raw).hexdigest(), 'dimensions': dimensions}


def safe_url(url):
    if urlsplit(url).scheme != 'https':
        raise ValueError('Source URLs must use https')
    return html.escape(url, quote=True)


def render(manifest):
    product = manifest['product']
    esc = html.escape
    def panel(label, path, caption):
        asset = file_info(path)
        return f'<article><h2>{esc(label)}</h2><a href="{asset["data"]}" target="_blank"><img src="{asset["data"]}" alt="{esc(label)}"></a><p>{esc(caption)}</p><small>{asset["dimensions"][0]} × {asset["dimensions"][1]} · SHA-256 {asset["sha256"]}</small></article>'
    generated = manifest.get('generated')
    comparison = panel('Official bottle reference', product['reference_path'], 'Manufacturer photograph. Click to inspect at full resolution.')
    if generated:
        comparison += panel('Generated candidate · ' + generated['version'], generated['path'], 'Candidate for human review; no approval or delivery implied.')
    else:
        comparison += '<article class="pending"><h2>Generated candidate</h2><p>No generation yet.</p><p>The image will appear here beside the unchanged reference, with its exact version and file hash.</p></article>'
    checks = ''.join('<li>'+esc(x)+'</li>' for x in manifest['identity_checks'])
    notes = ''.join('<li>'+esc(x)+'</li>' for x in manifest['open_points'])
    source = panel('Official website evidence', product['screenshot_path'], 'Captured ' + manifest['captured_on'] + '; selected size and product title are visible.')
    logo = panel('Belle House logo source', manifest['logo']['path'], manifest['logo'].get('source_label', 'Original brand source. No AI redraw.'))
    logo_link = ('<a href="' + safe_url(manifest['logo']['source_url']) + '" target="_blank" rel="noopener noreferrer">Open logo source ↗</a>') if manifest['logo'].get('source_url') else '<p>Source: user-supplied local file, preserved in the project.</p>'
    return f'''<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"><title>Belle House · {esc(product['name'])} review</title><style>
*{{box-sizing:border-box}}body{{margin:0;background:#f4f2ed;color:#252923;font:16px/1.55 system-ui,sans-serif}}main{{max-width:1320px;margin:auto;padding:40px 24px}}header{{border-bottom:1px solid #c9c8bf;padding-bottom:24px}}h1{{font:42px/1.15 Georgia,serif;margin:8px 0}}h2{{font-size:18px}}.tag{{letter-spacing:.12em;text-transform:uppercase;font-size:12px}}.grid{{display:grid;grid-template-columns:1fr 1fr;gap:24px;margin:24px 0}}article{{background:white;border:1px solid #deddd5;padding:20px;border-radius:12px}}img{{max-width:100%;height:500px;object-fit:contain;display:block;margin:auto}}.wide img{{height:auto;max-height:700px}}small{{display:block;overflow-wrap:anywhere;color:#62675f;font-size:11px}}a{{color:#374f3d}}.pending{{display:flex;flex-direction:column;justify-content:center;background:#eceee8}}.note{{background:#fff6df;padding:20px;border-radius:12px}}@media(max-width:760px){{.grid{{grid-template-columns:1fr}}h1{{font-size:32px}}img{{height:400px}}}}@media print{{main{{padding:10px}}article{{break-inside:avoid}}}}
</style><main><header><span class="tag">Belle House · Source and fidelity review</span><h1>{esc(product['name'])}</h1><p>{esc(product['concentration'])} · {esc(product['size'])} · {esc(manifest['posting_slot'])}</p><p>Source identity: {esc(product['identity_status'])}. Store stock/packaging: {esc(product['stock_match_status'])}.</p><a href="{safe_url(product['official_url'])}" target="_blank" rel="noopener noreferrer">Open the official product page ↗</a></header><section class="grid">{comparison}</section><section class="note"><strong>Points to settle in review</strong><ul>{notes}</ul></section><section><h2>Compare the physical details</h2><ul>{checks}</ul><p>Fragrance name, concentration and size must match before judging visual fidelity. A beautiful image of a different variant is a rejection.</p></section><section class="wide">{source}</section><section class="grid">{logo}<article><h2>Proposed pilot direction</h2><p>{esc(manifest['direction'])}</p><h2>Review decisions</h2><p>Confirm the bottle/packaging, choose the direction, then review finished exports. This page does not grant approval or upload anything.</p>{logo_link}</article></section><footer>Source captures and downloaded originals remain local. Generation, source identity, stock match and final approval are separate records.</footer></main></html>'''


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('manifest', type=Path)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    if args.output.resolve() == args.manifest.resolve():
        parser.error('Output must differ from manifest')
    page = render(json.loads(args.manifest.read_text()))
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(page)
    print(str(args.output.resolve()))

if __name__ == '__main__':
    main()

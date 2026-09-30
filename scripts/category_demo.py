#!/usr/bin/env python3
"""Isolated category renderer exercise. Never creates production plans; sharing requires a separate explicit example nomination."""
import json
from pathlib import Path
import random
from PIL import Image
import scent_categories as sc

ROOT=Path(__file__).resolve().parents[1]

def run(root=ROOT, layout=None):
    cfg=json.loads((root/'config/workflow.json').read_text())['category_roundups']
    if layout:
        cfg['default_layout']=layout
    count=sc.product_count({},cfg)
    out=root/'outputs/category-tests';fixtures=out/'fixtures';fixtures.mkdir(parents=True,exist_ok=True)
    source=root/'assets/references/category-roundups/instagram-20260928/704732212.jpg'
    # Reuse actual transparent library assets, never white-backed research crops.
    # Assignments remain randomized layout tests, not verified theme matches.
    catalog=json.loads((root/cfg['catalog']).read_text())
    pool=[p for p in catalog['products'] if p.get('active')]
    products=random.Random('collection-example-bottles-r3').sample(pool,count)
    for product in products: sc.bottle_ready(product,cfg,root)
    # Four scene crops for a transparent demonstration of the composition mechanics.
    # These research excerpts are NOT approved reusable production assets.
    report={'demo_only':True,'layout_revision':cfg['layout_revision'],'seed':'category-layout-r2','notice':'Random bottle positions and reference-study mood images. Layout test only: no scent recommendations, production QA, exposure counts. Shared examples remain labelled tests.',
            'categories':[],'profiles':cfg['profiles'],'checks':{'production_ledger_untouched':True},'source':'https://www.instagram.com/p/DYrqZzmiPsm/'}
    before={k:(root/cfg[k]).read_bytes() for k in ('catalog','ledger')}
    for key,category in cfg['categories'].items():
        mood_source=root/category.get('reference_preview',str(source.relative_to(root)))
        if category.get('center_mode') in ('symbol', 'single_photo'):
            moods=category['mood_images']
        else:
          with Image.open(mood_source) as im:
            # Central four mood quadrants; avoid the source's central title strip.
            boxes=[(.265,.35,.495,.515),(.505,.35,.735,.515),(.265,.575,.495,.705),(.505,.575,.735,.705)]
            moods=[]
            for n,box in enumerate(boxes):
                p=fixtures/f'{key}-mood-{n}.png'
                im.crop(tuple(round(v*(im.width if i%2==0 else im.height)) for i,v in enumerate(box))).convert('RGB').save(p)
                moods.append({'path':str(p.relative_to(root)),'sha256':sc.sha(p),'usage_status':'research_demo_only','source_url':category.get('source_url',report['source'])})
        shuffled=products.copy();random.Random(report['seed']+key).shuffle(shuffled)
        plan={'layout':sc.layout_name({},cfg),'id':key,'demo_only':True,'category':key,'profiles':cfg['profiles'],'product_ids':[p['id'] for p in shuffled],
              'catalog_binding':sc.digest(shuffled),'mood_images':moods,'center_mode':category.get('center_mode','collage')}
        result=sc.render(plan,shuffled,cfg,root)
        for e in result['exports']:
            assert len(e['bounds'])==count and len(e['mood_bounds'])==len(moods) and e['demo_only']
            sc.validate_layout(e)
        report['categories'].append({'id':key,**category,'exports':result['exports'],'checks':str(count)+' distinct products; declared artwork; square format; fixed bottle axes; all bottle and text bounds validated'})
    assert all((root/cfg[k]).read_bytes()==v for k,v in before.items())
    report['rendered_files']=sum(len(c['exports']) for c in report['categories'])
    sc.write_json(out/('report-ring.json' if layout=='ring' else 'report.json'),report)
    if layout!='ring' and cfg.get('layout_variants',{}).get('split_list',{}).get('examples_enabled'):
        from collection_split import examples
        examples(root)
    print(json.dumps({'categories':len(report['categories']),'rendered_files':report['rendered_files'],'demo_only':True,'production_ledger_untouched':True}))

if __name__=='__main__':
    import argparse
    parser=argparse.ArgumentParser();parser.add_argument('--layout',choices=['ring','split_list'])
    run(layout=parser.parse_args().layout)

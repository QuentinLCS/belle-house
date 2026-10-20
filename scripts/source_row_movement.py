#!/usr/bin/env python3
"""Root-enrolled source-row movement (source-row-movement-r1); delivery compatibility only.

A hop proves that between two authentic pinned copies of the same Drive file and tab, every job of the
chosen posting dates changed only its row index: same header, same ordered cohort (no job added, removed
or reordered), same date/slot/product/brief, byte-equal raw cells (including the Graphic Task assignment,
exactly Quentin on both sides, and Production Mode) and the same Simon/real-footage exclusions. verify_hop
re-parses both workbooks and recomputes everything; a proof cannot assert content on its own.

Root enrolls hops in the queue (`source_row_movements`), in one replace_document write with the re-adopted
rows. project_job views a job at an older workbook of that verified chain for generation-binding checks
only; routes, signatures and destinations keep the current queue job. live_check holds an adopted job when
its own live row, header or date exclusions drift; unrelated sheet edits do not hold it. Nothing here
writes queue, reviews, config, proofs or ledgers, and nothing authorizes generation, retry or upload.

An r1 proof records no source_row_exclusions, so both workbooks are parsed without them; live and current
parsing keep the configured exclusions. propose refuses a scope an exclusion applies to: r1 cannot record it.

Limit: the acquisition receipt attests where the bytes came from (Drive file ID, method, modified time);
the hashes prove only which bytes were compared, not that Drive served them.
"""
import argparse
import copy
import hashlib
import io
import json
import sys
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]
REVISION='source-row-movement-r1'
ENROLLMENT='source-row-movement-enrollment-r1'
POLICY='row-index-only-delivery-compatibility-no-generation-or-retry'
METHODS=('drive_connector_download','drivefs_read')
WORKBOOKS='data/references/'
PROOFS='data/state/source-row-movements/'
RECEIPTS='data/'
OWNER='Quentin'
HEADER_ROW=4
PROOF_KEYS={'revision','source_file_id','source_tab','predecessor','successor','posting_dates','header','exclusions_sha256','rows','authorization'}
CONTENT=('date','slot','product','brief_revision')
MOVED_KEYS={'source_row','source_sha256','source_assignment'}
_verified={}

def require(ok,message):
    if not ok:raise ValueError('Source row movement: '+message)

def _sha(data):
    return hashlib.sha256(data).hexdigest()

def _canonical(value):
    return _sha(json.dumps(value,sort_keys=True,ensure_ascii=False,separators=(',',':')).encode())

def _pinned(root,d,prefix,what):
    """Bytes of a project-relative regular file under prefix: no absolute path, '..' or symlink component."""
    require(isinstance(d,dict) and set(d)=={'path','sha256'} and isinstance(d['path'],str) and d['path'] and isinstance(d['sha256'],str),what+' pin must be exactly {path, sha256}')
    rel=Path(d['path']);require(not rel.is_absolute() and '..' not in rel.parts and d['path'].startswith(prefix),what+' must be a project path under '+prefix)
    p=Path(root).resolve()
    for part in rel.parts:
        p=p/part;require(not p.is_symlink(),what+' path has a symlink')
    require(p.resolve()==p and p.is_file(),what+' missing')
    data=p.read_bytes();require(_sha(data)==d['sha256'],what+' bytes changed')
    return p,data

def _sheet(data,tab):
    """Normalized raw cells of the header row and every later row, from these exact bytes, without macros."""
    import openpyxl
    from read_schedule import normalize
    wb=openpyxl.load_workbook(io.BytesIO(data),read_only=True,data_only=True,keep_links=False)
    try:
        require(tab in wb.sheetnames,'tab missing: '+tab)
        rows={}
        for n,values in enumerate(wb[tab].iter_rows(min_row=HEADER_ROW,values_only=True),HEADER_ROW):
            cells=[normalize(v) for v in values]
            while cells and cells[-1] is None:cells.pop()
            rows[n]=cells
    finally:
        wb.close()
    require(rows.get(HEADER_ROW),'header row missing')
    return rows

def _excluded(x):
    # Source content only: the row index may move and `issues` derive from config, not the sheet.
    return {k:v for k,v in x.items() if k not in ('source_row','issues')}

def _exclusions(parsed,dates):
    out={d:{'simon':[],'footage':[]} for d in dates}
    for key,name in (('skipped_assignments','simon'),('skipped_production_modes','footage')):
        for x in parsed.get(key) or []:
            require(x.get('date') in out,'exclusion outside scoped dates')
            out[x['date']][name].append(_excluded(x))
    return out

def _proof_cfg(cfg,file_id,tab):
    """The r1 parse context: this hop's source, no selections and no source_row_exclusions (r1 records none)."""
    out={**cfg,'source_file_id':file_id,'source_tab':tab,'product_selections':{},'multi_perfume_selections':{}}
    out.pop('source_row_exclusions',None)
    return out

def _scope(path,data,sha,cfg,file_id,tab,dates):
    from read_schedule import read_schedule
    sheet=_sheet(data,tab)
    parsed=read_schedule(path,_proof_cfg(cfg,file_id,tab),
        posting_dates=set(dates),excluded_graphic_tasks={'Simon'},excluded_production_modes={'real_original_footage'})
    require(parsed['source_sha256']==sha,'scoped parse bytes differ')
    projection=parsed.get('delivery_header_projection')
    require(isinstance(projection,dict),'Graphic Task assignment column missing')
    assignments={v['source_row']:v['raw_assignment'] for v in projection['assignment_values']}
    rows={};order=[]
    for j in parsed['jobs']:
        require(j['id'] not in rows and not j.get('parent_job_id'),'duplicate or expanded scoped job: '+j['id'])
        a=assignments.get(j['source_row'])
        require(isinstance(a,str) and a.strip()==OWNER,'assignment is not exactly '+OWNER+': '+j['id'])
        rows[j['id']]={'job':j['id'],**{k:j[k] for k in CONTENT},'row':j['source_row'],'raw_assignment':a,'raw_cells':sheet.get(j['source_row'])}
        order.append((j['source_row'],'job',j['id']))
    for key in ('skipped_assignments','skipped_production_modes'):
        for x in parsed.get(key) or []:
            order.append((x['source_row'],'excluded',_canonical(_excluded(x))))
    return {'header':sheet[HEADER_ROW],'rows':rows,'exclusions':_exclusions(parsed,dates),'order':[t[1:] for t in sorted(order)]}

def _side(root,side,file_id):
    require(isinstance(side,dict) and set(side)=={'workbook','acquisition'},'side must be exactly {workbook, acquisition}')
    path,data=_pinned(root,side['workbook'],WORKBOOKS,'workbook')
    acq=side['acquisition']
    require(isinstance(acq,dict) and set(acq)=={'method','modified_time','receipt'} and acq['method'] in METHODS and isinstance(acq['modified_time'],str) and acq['modified_time'].strip(),'acquisition must be {method, modified_time, receipt}')
    _,raw=_pinned(root,acq['receipt'],RECEIPTS,'acquisition receipt')
    try:receipt=json.loads(raw)
    except ValueError:receipt=None
    ids=[receipt[k] for k in ('source_file_id','file_id') if isinstance(receipt,dict) and k in receipt]
    require(isinstance(receipt,dict) and receipt.get('sha256')==side['workbook']['sha256'] and ids and all(i==file_id for i in ids) and receipt.get('method',acq['method'])==acq['method'],'acquisition receipt does not bind this Drive file ID, method and bytes')
    return path,data

def _derive(root,cfg,file_id,tab,pred,succ,dates):
    require(isinstance(file_id,str) and file_id and isinstance(tab,str) and tab,'source file ID and tab required')
    require(isinstance(dates,list) and dates and all(isinstance(d,str) for d in dates) and dates==sorted(set(dates)),'posting dates must be sorted, unique ISO dates')
    sides=[]
    for side in (pred,succ):
        path,data=_side(root,side,file_id)
        sides.append(_scope(path,data,side['workbook']['sha256'],cfg,file_id,tab,dates))
    require(pred['workbook']['sha256']!=succ['workbook']['sha256'],'identical workbook bytes are not a movement')
    old,new=sides
    require(old['header']==new['header'],'header row changed')
    require(old['exclusions']==new['exclusions'],'Simon/real-footage exclusions changed')
    require(old['order']==new['order'],'scoped jobs added, removed or reordered')
    rows=[]
    for kind,job in old['order']:
        if kind!='job':continue
        a,b=old['rows'][job],new['rows'][job]
        require(all(a[k]==b[k] for k in (*CONTENT,'raw_assignment','raw_cells')),'job source content changed: '+job)
        rows.append({'job':job,**{k:a[k] for k in CONTENT},'from_row':a['row'],'to_row':b['row'],'raw_assignment':a['raw_assignment'],'raw_cells':a['raw_cells']})
    return {'header':old['header'],'exclusions_sha256':{d:_canonical(old['exclusions'][d]) for d in dates},'rows':rows}

def propose(root,cfg,file_id,tab,pred,succ,dates,basis):
    """Build (never write) a hop proof from the two pinned workbooks."""
    require(isinstance(basis,str) and basis.strip(),'authorization basis required')
    from read_schedule import source_row_exclusions
    inside=sorted({r['posting_date'] for r in source_row_exclusions(cfg).values()}&{d for d in dates if isinstance(d,str)}) if isinstance(dates,list) else []
    require(not inside,'an r1 proof cannot record source row exclusions; omit '+', '.join(inside)+' from the hop dates')
    derived=_derive(Path(root).resolve(),cfg,file_id,tab,pred,succ,dates)
    return {'revision':REVISION,'source_file_id':file_id,'source_tab':tab,'predecessor':pred,'successor':succ,'posting_dates':dates,**derived,'authorization':{'basis':basis,'policy':POLICY}}

def _load(root,descriptor):
    _,data=_pinned(root,descriptor,PROOFS,'movement proof')
    proof=json.loads(data)
    require(isinstance(proof,dict) and set(proof)==PROOF_KEYS and proof['revision']==REVISION,'unsupported movement proof')
    auth=proof['authorization']
    require(isinstance(auth,dict) and set(auth)=={'basis','policy'} and isinstance(auth['basis'],str) and auth['basis'].strip() and auth['policy']==POLICY,'movement authority missing')
    return proof

def verify_hop(root,cfg,descriptor):
    """Re-parse both pinned workbooks and require the proof to equal the recomputation (cached per proof hash and parse context)."""
    root=Path(root).resolve();proof=_load(root,descriptor)
    key=(str(root),descriptor['sha256'],_canonical(_proof_cfg(cfg,proof['source_file_id'],proof['source_tab'])))
    if key in _verified:
        for side in ('predecessor','successor'):_side(root,proof[side],proof['source_file_id'])
    else:
        derived=_derive(root,cfg,proof['source_file_id'],proof['source_tab'],proof['predecessor'],proof['successor'],proof['posting_dates'])
        require(all(proof[k]==v for k,v in derived.items()),'proof differs from the recomputed workbooks')
        _verified[key]=True
    return proof

def chain(root,queue):
    """Enrolled hops as [(descriptor, proof)] plus workbook nodes; pins only, one file ID/tab, no gap or repeat."""
    e=queue.get('source_row_movements')
    if e is None:return [],[]
    require(isinstance(e,dict) and set(e)=={'revision','hops'} and e['revision']==ENROLLMENT and isinstance(e['hops'],list) and e['hops'],'enrollment shape differs')
    hops=[(d,_load(root,d)) for d in e['hops']]
    first=hops[0][1];nodes=[first['predecessor']['workbook']['sha256']]
    for _,p in hops:
        require(p['source_file_id']==first['source_file_id'] and p['source_tab']==first['source_tab'],'hops bridge file IDs or tabs')
        require(p['predecessor']['workbook']['sha256']==nodes[-1],'hop chain has a gap')
        nodes.append(p['successor']['workbook']['sha256'])
    require(len(set(nodes))==len(nodes),'hop chain repeats a workbook')
    return hops,nodes

def _same_source(cfg,proof):
    require(cfg.get('source_file_id')==proof['source_file_id'] and cfg.get('source_tab')==proof['source_tab'],'current config source differs from the hop')

def _row(proof,job):
    hits=[r for r in proof['rows'] if r['job']==job]
    require(len(hits)==1,'job missing from hop: '+job)
    return hits[0]

def _queue_matches(j,r,proof,side):
    row,sha=(r['to_row'],proof['successor']['workbook']['sha256']) if side=='successor' else (r['from_row'],proof['predecessor']['workbook']['sha256'])
    require(all(j.get(k)==r[k] for k in CONTENT),'queue job content differs from the hop: '+j['id'])
    require(j.get('source_row')==row and j.get('source_sha256')==sha,'queue job row/workbook differs from the hop '+side+': '+j['id'])
    require(all(j[k]==proof[k] for k in ('source_file_id','source_tab') if k in j),'queue job source identity differs: '+j['id'])
    sa=j.get('source_assignment')
    require(isinstance(sa,dict) and sa.get('source_row')==row and sa.get('raw_assignment')==r['raw_assignment'],'queue job assignment differs from the hop: '+j['id'])

def _adopted(hops,j):
    for i,(_,p) in enumerate(hops):
        if p['successor']['workbook']['sha256']==j.get('source_sha256') and any(r['job']==j.get('id') for r in p['rows']):
            return i
    return None

def adopted(root,queue,j):
    """The enrolled hop that adopted j at its current row, or None (unchanged legacy behaviour)."""
    hops,_=chain(Path(root).resolve(),queue);i=_adopted(hops,j)
    return None if i is None else hops[i][0]

def live_check(root,queue,cfg,raw,source,live):
    """Per-job semantic live equality for an adopted job; None for jobs no hop adopted.

    The live row must be the adopted row with byte-equal raw cells (assignment and Production Mode
    included), the header must be unchanged and the job's date exclusions equal. Other rows may change.
    """
    root=Path(root).resolve();hops,_=chain(root,queue);i=_adopted(hops,raw)
    if i is None:return None
    proof=verify_hop(root,cfg,hops[i][0]);_same_source(cfg,proof)
    r=_row(proof,raw['id']);_queue_matches(raw,r,proof,'successor')
    row=(live.get('expected') or {}).get(raw['id']) or {}
    require(row.get('source_row')==r['to_row'] and all(row.get(k)==r[k] for k in CONTENT),'live row moved or changed; root must adopt a new verified hop: '+raw['id'])
    data=Path(source).read_bytes();require(_sha(data)==live.get('source_sha256'),'live source changed during the check')
    sheet=_sheet(data,proof['source_tab'])
    require(sheet[HEADER_ROW]==proof['header'],'live header changed')
    require(sheet.get(r['to_row'])==r['raw_cells'],'live row content or assignment changed: '+raw['id'])
    parsed=(live.get('dates') or {}).get(r['date'])
    require(isinstance(parsed,dict) and _canonical(_exclusions(parsed,[r['date']])[r['date']])==proof['exclusions_sha256'][r['date']],'live Simon/real-footage exclusions changed: '+r['date'])
    return {'hop':hops[i][0],'job':raw['id'],'source_row':r['to_row']}

def project_job(root,queue,cfg,j,anchor,allow_carousel=False):
    """j as it stood at the older workbook `anchor`, through the verified enrolled chain; read-only.

    Returns j itself when no projection applies (same workbook, no enrollment, anchor not earlier on the
    chain), so existing checks fail with their own messages. Only source_row, source_sha256,
    source_assignment and the review source_binding of the returned copy change.
    allow_carousel: production_scope.require_carousel views a source carousel's queue job at its binding's
    pinned workbook (provenance only; this module still authorizes no generation or retry).
    """
    if anchor==j.get('source_sha256'):return j
    require(not j.get('editorial_binding_sha256'),'editorial members never use row movement')
    require(allow_carousel or not j.get('carousel_binding_sha256'),'carousel members never use row movement')
    root=Path(root).resolve();hops,nodes=chain(root,queue)
    if not hops or anchor not in nodes or j.get('source_sha256') not in nodes:return j
    ia,ij=nodes.index(anchor),nodes.index(j['source_sha256'])
    if ia>=ij:return j
    row=j.get('source_row');rows={nodes[ij]:row};assignment=None
    for d,_ in reversed(hops[ia:ij]):
        proof=verify_hop(root,cfg,d)
        _same_source(cfg,proof)
        r=_row(proof,j['id'])
        require(r['to_row']==row and all(j.get(k)==r[k] for k in CONTENT),'job differs from hop: '+j['id'])
        assignment=assignment or r['raw_assignment']
        row=r['from_row'];rows[proof['predecessor']['workbook']['sha256']]=row
    sa=j.get('source_assignment')
    require(isinstance(sa,dict) and sa.get('source_row')==j['source_row'] and sa.get('raw_assignment')==assignment,'queue job assignment differs from the hop: '+j['id'])
    out={**j,'source_row':row,'source_sha256':anchor,'source_assignment':{**sa,'source_row':row}}
    evidence=j.get('evidence')
    b=evidence.get('source_binding') if isinstance(evidence,dict) else None
    if isinstance(b,dict):
        a,w=b.get('source_sha256'),b.get('workbook_sha256')
        require(not (a and w and a!=w),'Conflicting workbook hash aliases in review source_binding')
        at=a or w
        if at in rows and at!=anchor:
            require(b.get('job')==j['id'] and b.get('source_row')==rows[at] and b.get('brief_revision')==j.get('brief_revision') and b.get('source_file_id',cfg.get('source_file_id'))==cfg.get('source_file_id'),'review source_binding differs from the verified chain')
            out['evidence']={**evidence,'source_binding':{**b,'source_row':row,**{k:anchor for k in ('source_sha256','workbook_sha256') if k in b}}}
    return out

def adopt_queue(root,cfg,queue_bytes,descriptor,basis):
    """Pure: the full adopted queue and a state_patch.py replace_document proposal. Applies nothing."""
    require(isinstance(basis,str) and basis.strip(),'adoption basis required')
    root=Path(root).resolve();queue=json.loads(queue_bytes)
    hops,nodes=chain(root,queue)
    require(all(d!=descriptor and d['path']!=descriptor.get('path') for d,_ in hops),'hop already enrolled')
    proof=verify_hop(root,cfg,descriptor);_same_source(cfg,proof)
    pred,succ=proof['predecessor']['workbook']['sha256'],proof['successor']['workbook']['sha256']
    if hops:
        require(pred==nodes[-1] and proof['source_file_id']==hops[0][1]['source_file_id'] and proof['source_tab']==hops[0][1]['source_tab'],'hop does not extend the enrolled chain head')
        require(succ not in nodes,'hop repeats an enrolled workbook')
    dates=set(proof['posting_dates'])
    require(not [g for g in queue.get('groups') or [] if g.get('date') in dates],'multi-perfume group inside the hop dates needs separate review')
    rows={r['job']:r for r in proof['rows']}
    jobs,moved,superseded=[],[],[]
    for j in queue['jobs']:
        if j.get('date') not in dates:
            jobs.append(j);continue
        require(not j.get('parent_job_id') and j['id'] in rows,'queue job absent from the hop cohort: '+j['id'])
        r=rows[j['id']];_queue_matches(j,r,proof,'predecessor')
        new=copy.deepcopy(j);new['source_row']=r['to_row'];new['source_sha256']=succ;new['source_assignment']['source_row']=r['to_row']
        jobs.append(new);superseded.append(copy.deepcopy(j))
        moved.append({'job':j['id'],'from_row':r['from_row'],'to_row':r['to_row']})
    adopted_queue={**queue,'jobs':jobs}
    adopted_queue['source_row_movements']={'revision':ENROLLMENT,'hops':[d for d,_ in hops]+[dict(descriptor)]}
    history={'basis':basis,'scope':sorted(dates),'source_file_id':proof['source_file_id'],'source_sha256':pred,'superseded_queue_jobs':superseded,'source_row_movement':dict(descriptor)}
    adopted_queue['scoped_source_history']=list(queue.get('scoped_source_history') or [])+[history]
    # Self-check: only the three moved fields of in-scope jobs, the enrollment and appended history change.
    for old,new in zip(queue['jobs'],adopted_queue['jobs']):
        require(old==new if old.get('date') not in dates else {k for k in set(old)|set(new) if old.get(k)!=new.get(k)}<=MOVED_KEYS and set(old)==set(new),'adoption touched unrelated queue content')
    require(all(adopted_queue[k]==queue[k] for k in queue if k not in ('jobs','source_row_movements','scoped_source_history')),'adoption touched unrelated queue metadata')
    return {'revision':'source-row-movement-adoption-proposal-r1','applied':False,
        'queue_expected_sha256':_sha(queue_bytes),'hop':dict(descriptor),'predecessor_sha256':pred,'successor_sha256':succ,
        'moved_jobs':moved,'hop_rows_not_in_queue':sorted(set(rows)-{j['id'] for j in queue['jobs']}),
        'patch':{'replace_document':adopted_queue},
        'apply_api':{'evidence':'scripts/state_patch.py: queue kind accepts only orchestrator {"replace_document": ...} with an exact --expect-sha256; {"set": ...} is rejected for the queue',
            'command':'.venv/bin/python scripts/state_patch.py data/queue.json --role orchestrator --patch <file containing .patch> --expect-sha256 '+_sha(queue_bytes)+' --basis <root basis>'},
        'limits':['Root alone applies this patch under the desktop lock; nothing was written.',
            'Acquisition receipts attest origin; hashes prove only which bytes were compared.',
            'latest_source_sha256, planning and full_workbook_import_validated are unchanged.',
            'Editorial bindings and source_holds pinned to the old rows go stale and hold until root rebinds them (r126).']}

def check(root,queue,cfg,live=None,source=None):
    """Read-only report: every enrolled hop re-verified; each adopted job consistent with its hop (and live)."""
    root=Path(root).resolve();hops,nodes=chain(root,queue);report=[]
    for d,_ in hops:
        proof=verify_hop(root,cfg,d);_same_source(cfg,proof)
    for j in queue['jobs']:
        i=_adopted(hops,j)
        if i is None:continue
        proof=hops[i][1];r=_row(proof,j['id']);_queue_matches(j,r,proof,'successor')
        item={'job':j['id'],'source_row':j['source_row'],'hop':hops[i][0]}
        if live is not None:item['live']=live_check(root,queue,cfg,j,source,live)
        report.append(item)
    return {'revision':REVISION,'hops':[d for d,_ in hops],'nodes':nodes,'adopted_jobs':report,'live_checked':live is not None}

def _descriptor(text):
    path,_,digest=text.rpartition(':')
    require(path and len(digest)==64,'descriptor must be PATH:SHA256')
    return {'path':path,'sha256':digest}

def main(argv=None):
    p=argparse.ArgumentParser(description=__doc__,formatter_class=argparse.RawDescriptionHelpFormatter)
    sub=p.add_subparsers(dest='command',required=True)
    a=sub.add_parser('propose');a.add_argument('--sides',required=True,help='JSON {"predecessor":{workbook,acquisition},"successor":{...}}');a.add_argument('--dates',required=True);a.add_argument('--basis',required=True)
    a=sub.add_parser('verify');a.add_argument('--proof',required=True,help='PATH:SHA256')
    a=sub.add_parser('adopt-queue');a.add_argument('--hop',required=True,help='PATH:SHA256');a.add_argument('--queue-sha256',required=True);a.add_argument('--basis',required=True)
    a=sub.add_parser('check');a.add_argument('--live',action='store_true',help='also read the live DriveFS source (read-only)')
    args=p.parse_args(argv)
    cfg=json.loads((ROOT/'config/workflow.json').read_text())
    if args.command=='propose':
        sides=json.loads(Path(args.sides).read_text())
        out=propose(ROOT,cfg,cfg['source_file_id'],cfg['source_tab'],sides['predecessor'],sides['successor'],sorted(args.dates.split(',')),args.basis)
    elif args.command=='verify':
        proof=verify_hop(ROOT,cfg,_descriptor(args.proof));_same_source(cfg,proof)
        out={'verified':True,'hop':_descriptor(args.proof),'rows':[{k:r[k] for k in ('job','from_row','to_row')} for r in proof['rows']]}
    elif args.command=='adopt-queue':
        data=(ROOT/'data/queue.json').read_bytes();require(_sha(data)==args.queue_sha256,'queue changed; re-read and rebuild')
        out=adopt_queue(ROOT,cfg,data,_descriptor(args.hop),args.basis)
    else:
        queue=json.loads((ROOT/'data/queue.json').read_text());live=source=None
        if args.live:
            import desktop_delivery as desktop
            from assignment_delivery_source import snapshot
            _,source=desktop.config_paths(cfg)
            hops,_=chain(ROOT,queue)
            live=snapshot(source,cfg,[j for j in queue['jobs'] if _adopted(hops,j) is not None])
            require(not live['held_dates'],'live dates held: '+json.dumps(live['held_dates'],ensure_ascii=False))
        out=check(ROOT,queue,cfg,live,source)
    json.dump(out,sys.stdout,ensure_ascii=False,indent=2);sys.stdout.write('\n')

if __name__=='__main__':
    sys.path.insert(0,str(ROOT/'scripts'))
    main()

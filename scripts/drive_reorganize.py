"""Durable, explicitly requested relocation of verified deliveries; never copies bytes."""
import argparse,json
from pathlib import Path
from datetime import datetime,timezone
import drive_delivery as delivery

def init(c):
    c.execute('CREATE TABLE IF NOT EXISTS drive_moves(id TEXT PRIMARY KEY, transfer_id TEXT, status TEXT, body TEXT)')

def metadata(value):return value.get('structuredContent',value)

def matches(m,b,parent):
    return (m.get('id')==b['remote_id'] and not m.get('trashed')
        and m.get('title',m.get('name'))==b['filename']
        and m.get('parent_ids',m.get('parents'))==[parent]
        and int(m.get('size') or 0)==b['bytes']
        and m.get('mime_type',m.get('mimeType'))==b['mime_type'])

def reserve(store,transfer,evidence,before,basis):
    if not basis:raise ValueError('Explicit user move instruction required')
    with store.connect() as c:
        init(c);c.execute('BEGIN IMMEDIATE')
        row=c.execute("SELECT body FROM drive_transfers WHERE id=? AND status='verified'",(transfer,)).fetchone()
        if not row:raise ValueError('Only verified deliveries can be reorganized')
        b=json.loads(row['body']);j=delivery.get_job(store,b['job'])
        if j['route'].get('level')!='perfume':raise ValueError('Expected perfume destination')
        delivery.assert_live(j,evidence)
        source=j['route']['parent_id'];dest=j['route']['id']
        key=delivery.digest([transfer,source,dest])
        old=c.execute('SELECT status FROM drive_moves WHERE id=?',(key,)).fetchone()
        if old:
            if old['status']=='verified':return {'status':'verified','move_id':key}
            raise ValueError('Move already reserved; reconcile remote outcome, never retry blindly')
        age=(datetime.now(timezone.utc)-datetime.fromisoformat(evidence['file_checked_at'])).total_seconds()
        if not 0<=age<=600:raise ValueError('Refresh file metadata')
        if b['parent_id']==source and matches(metadata(before),b,dest):
            body={'transfer_id':transfer,'file':b['remote_id'],'source':source,'destination':dest,'basis':basis,
                  'origin':'observed_existing_move','before':b.get('metadata_receipt'),'after':before,'verified_at':delivery.stamp(),'job':b['job']}
            b.setdefault('relocations',[]).append(body);b['parent_id']=dest;b['metadata_receipt']=before
            c.execute('UPDATE drive_transfers SET body=?,updated=? WHERE id=?',(json.dumps(b),delivery.stamp(),transfer))
            c.execute('INSERT INTO drive_moves VALUES(?,?,?,?)',(key,transfer,'verified',json.dumps(body)))
            return {'status':'verified','move_id':key,'origin':'observed_existing_move'}
        if b['parent_id']!=source or not matches(metadata(before),b,source):
            raise ValueError('Fresh source metadata differs from verified delivered file')
        body={'transfer_id':transfer,'file':b['remote_id'],'source':source,'destination':dest,'basis':basis,'before':before,'reserved_at':delivery.stamp(),'job':b['job']}
        c.execute('INSERT INTO drive_moves VALUES(?,?,?,?)',(key,transfer,'reserved',json.dumps(body)))
        return {'move_id':key,'tool':'google_drive_update_file','arguments':{'fileId':b['remote_id'],'addParents':dest,'removeParents':source,'link_id':delivery.PERSONAL}}

def verify(store,move,after):
    with store.connect() as c:
        init(c);c.execute('BEGIN IMMEDIATE');r=c.execute('SELECT * FROM drive_moves WHERE id=?',(move,)).fetchone()
        if not r or r['status']!='reserved':raise ValueError('Expected reserved move')
        move_body=json.loads(r['body']);tr=c.execute('SELECT body,status FROM drive_transfers WHERE id=?',(r['transfer_id'],)).fetchone();b=json.loads(tr['body'])
        if tr['status']!='verified' or not matches(metadata(after),b,move_body['destination']):raise ValueError('Moved file readback mismatch')
        move_body.update(after=after,verified_at=delivery.stamp())
        b.setdefault('relocations',[]).append(move_body)
        b['parent_id']=move_body['destination'];b['metadata_receipt']=after
        c.execute('UPDATE drive_transfers SET body=?,updated=? WHERE id=?',(json.dumps(b),delivery.stamp(),r['transfer_id']))
        c.execute("UPDATE drive_moves SET status='verified',body=? WHERE id=?",(json.dumps(move_body),move))
        return {'status':'verified','file_id':b['remote_id']}

def reconcile(store,job,basis):
    j=delivery.get_job(store,job)
    if not basis:raise ValueError('Explicit folder organization basis required')
    with store.connect() as c:
        c.execute('BEGIN IMMEDIATE')
        if not delivery.delivery_files(j) or not all(delivery.verified_transfer(c,j,a) for a in delivery.delivery_files(j)):
            raise ValueError('Not all current exports have verified receipts in this destination')
        key=delivery.enqueue(c,j)
        delivery.authorize_scope(c,j,'explicit_folder_organization',basis)
        c.execute("UPDATE drive_deliveries SET status='uploaded',updated=? WHERE id=?",(delivery.stamp(),key))
        return {'status':'uploaded','files':len(delivery.delivery_files(j)),'job':job}

def main():
    from dashboard import Store
    p=argparse.ArgumentParser(description=__doc__);sub=p.add_subparsers(dest='command',required=True)
    r=sub.add_parser('reserve');r.add_argument('transfer');r.add_argument('--evidence',required=True);r.add_argument('--before',required=True);r.add_argument('--basis',required=True)
    r=sub.add_parser('verify');r.add_argument('move');r.add_argument('--after',required=True)
    r=sub.add_parser('reconcile');r.add_argument('job');r.add_argument('--basis',required=True)
    a=p.parse_args();s=Store()
    if a.command=='reserve':result=reserve(s,a.transfer,json.loads(Path(a.evidence).read_text()),json.loads(Path(a.before).read_text()),a.basis)
    elif a.command=='verify':result=verify(s,a.move,json.loads(Path(a.after).read_text()))
    else:result=reconcile(s,a.job,a.basis)
    print(json.dumps(result))
if __name__=='__main__':main()

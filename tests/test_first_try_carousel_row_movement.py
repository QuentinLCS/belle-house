"""AGENTS r147 proposal: a carousel slide delivered before an adopted, verified row movement keeps counting as delivered
(event accounting, completed-receipt checks) only when its exact anchored signature is reproduced through the hop
chain; editorial members still never use row movement. Temporary fixtures only; nothing in the project is written."""
import json,sys,unittest
from pathlib import Path
from unittest.mock import patch
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'scripts'));sys.path.insert(0,str(ROOT/'tests'))
import first_try_delivery as ftd
import desktop_delivery as desktop
from test_first_try_row_movement import CurrentJob,DbStore,Moved,Store,JOB
from test_source_row_movement import base,extra

BINDING='b'*64
SLOT='carousel-01:carousel-4x5'


class CarouselMoved(Moved):
    current=CurrentJob.current

    def jobs(self):
        old,_=self.current(self.plain,base(),'before')
        j,cfg=self.current(self.q,[extra(17)]+base(),'after')
        self.assertNotEqual(j['review_signature'],old['review_signature'])
        return old,{**j,'carousel_binding_sha256':BINDING},cfg

    def test_projection_reproduces_the_anchored_carousel_signature(self):
        old,j,cfg=self.jobs()
        store=Store(self.tmp,self.q)
        self.assertIsNone(ftd.moved_since_reason(store,j,cfg,old['source_sha256'],old['review_signature']))
        self.assertIn('raw row or route',ftd.moved_since_reason(store,j,cfg,old['source_sha256'],'other'))
        self.assertIn('raw row or route',ftd.moved_since_reason(store,{**j,'route':{'id':'route-2'}},cfg,old['source_sha256'],old['review_signature']))
        self.assertIn('recorded no schedule version',ftd.moved_since_reason(store,j,cfg,None,old['review_signature']))
        self.assertIn('unchanged',ftd.moved_since_reason(store,j,cfg,j['source_sha256'],old['review_signature']))
        self.assertIn('editorial members never use row movement',
                      ftd.moved_since_reason(store,{**j,'editorial_binding_sha256':BINDING},cfg,old['source_sha256'],old['review_signature']))
        unenrolled={k:v for k,v in self.q.items() if k!='source_row_movements'}
        self.assertIsNotNone(ftd.moved_since_reason(Store(self.tmp,unenrolled),j,cfg,old['source_sha256'],old['review_signature']))

    def test_event_accounting_counts_a_carousel_slide_delivered_before_the_move(self):
        import delivery_events as events
        old,j,cfg=self.jobs()
        dest=self.tmp/'drive/leaf';dest.mkdir(parents=True);done=dest/'01-cover - Portrait - 4x5.png';done.write_bytes(b'portrait slide')
        h=desktop.sha(done);store=DbStore(self.tmp,self.q)
        def record(**change):
            body={'job':JOB,'slot':SLOT,'sha256':h,'signature':old['review_signature'],'destination':str(done),'destination_name':done.name,
                  'parent_id':'route','remote_id':'file-1','source_sha256':old['source_sha256'],'source_carousel':{'member_id':'cover'},**change}
            with store.connect() as c:
                c.execute('DROP TABLE IF EXISTS desktop_transfers');c.execute('DROP TABLE IF EXISTS desktop_slots')
                c.execute('CREATE TABLE desktop_transfers(id TEXT PRIMARY KEY,job TEXT,slot TEXT,sha256 TEXT,signature TEXT,status TEXT,body TEXT,updated TEXT)')
                c.execute('CREATE TABLE desktop_slots(job TEXT,slot TEXT,transfer_id TEXT)')
                c.execute('INSERT INTO desktop_transfers VALUES(?,?,?,?,?,?,?,?)',('t1',JOB,SLOT,h,body['signature'],'cloud_verified',json.dumps(body),'now'))
                c.execute('INSERT INTO desktop_slots VALUES(?,?,?)',(JOB,SLOT,'t1'))
        def delivered():
            with patch.object(events.ftd,'current_job',return_value=(j,cfg)) as cur,patch.object(events.ftd,'delivery_key',return_value=JOB),\
                 patch.object(events.desktop,'destination',return_value=dest),patch.object(desktop,'drive_id',return_value='file-1'):
                out=events._delivered(store,JOB,SLOT,h,{})
                self.assertEqual(cur.call_args.kwargs,{'carousel_member':True})
                return out
        record();self.assertTrue(delivered())
        record(source_sha256=None);self.assertFalse(delivered())
        record(signature='other');self.assertFalse(delivered())
        record(source_sha256=j['source_sha256']);self.assertFalse(delivered())

    def test_completed_carousel_receipt_is_accepted_and_a_new_write_binds_the_current_row(self):
        old,j,cfg=self.jobs()
        out=self.tmp/'outputs/01-cover.png';out.parent.mkdir(parents=True,exist_ok=True);out.write_bytes(b'portrait slide')
        dest=self.tmp/'drive/leaf';dest.mkdir(parents=True,exist_ok=True);h=desktop.sha(out)
        marker={'member_id':'cover','binding_sha256':BINDING}
        manifest=self.tmp/'manifest.json'
        manifest.write_text(json.dumps({'exports':[{'job':JOB,'asset_id':'cover','slot':SLOT,'sha256':h,'path':'outputs/01-cover.png','role':'carousel-01','source_carousel':marker}]}))
        def receipt(**change):
            return {'job':JOB,'asset_id':'cover','slot':SLOT,'sha256':h,'source':str(out),'signature':old['review_signature'],
                    'destination':str(dest/'01-cover - Portrait - 4x5.png'),'parent_id':'route','phase':'handed','source_sha256':old['source_sha256'],
                    'source_carousel':marker,'first_try_delivery':{'revision':ftd.REVISION,'manifest':{'path':'manifest.json','sha256':desktop.sha(manifest)},'authorization':{}},**change}
        store=Store(self.tmp,self.q)
        def check(body):
            with patch.object(ftd,'authority'),patch.object(ftd,'_carousel_member') as member,patch.object(ftd,'current_job',return_value=(j,cfg)) as cur,\
                 patch.object(ftd.desktop,'destination',return_value=dest),patch.object(ftd.desktop,'uploads_enabled',return_value=True):
                ok=ftd.recheck_before_write(store,body,check_release=False)
                self.assertTrue(member.called)  # the carousel provenance check still runs first
                self.assertEqual(cur.call_args.kwargs,{'carousel_member':True})
                return ok
        self.assertTrue(check(receipt()))
        for change,why in (({'phase':'writing'},'new write always binds'),({'source_sha256':None},'recorded no schedule version'),
                           ({'signature':'other'},'raw row or route')):
            with self.subTest(change=change),self.assertRaisesRegex(ValueError,'Current row/route changed: .*'+why):check(receipt(**change))


if __name__=='__main__':
    unittest.main()

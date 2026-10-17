"""Scoped automatic hook: current-run job IDs only, strict unscoped tick, separate mirror reporting."""
import contextlib
import copy
import hashlib
import json
import sys
import unittest
from datetime import date,timedelta
from pathlib import Path
from unittest.mock import patch
SNAPSHOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(SNAPSHOT/'scripts'))
import celebrity_library as library
import desktop_delivery as desktop
import drive_delivery as dd
from test_celebrity_library_advisory import Fixture,JOB,config,authority


class ScopedSyncTests(Fixture):
    def setUp(self):
        super().setUp()
        self.other={**copy.deepcopy(self.j),'id':'2027-01-05-morning'}
        self.store.state=lambda:{'jobs':[self.j,self.other]}
        self.written=[]
        for name,fn in {'accepted':lambda store,j:True,'uploads_enabled':lambda cfg:True,
                        'plan_file':lambda store,j,a,dest,**kw:{'job':j['id'],'asset_id':a['asset_id'],'slot':'library:x',
                            'sha256':a['file']['sha256'],'parent_id':kw['parent_id'],'signature':j['review_signature']},
                        'write_file':lambda store,body:self.written.append(body) or 't'}.items():
            p=patch.object(desktop,name,side_effect=fn);p.start();self.addCleanup(p.stop)
        for target,name,fn in ((dd,'delivery_files',lambda j:[self.a]),(dd,'get_job',lambda store,jid:self.j),
                               (library,'original_released',lambda *a:True),
                               (library,'library_destination',lambda *a,**k:(self.root/'Celebrities','lib-id'))):
            p=patch.object(target,name,side_effect=fn);p.start();self.addCleanup(p.stop)
        p=patch.object(library.delivery_notifications,'notify_once');p.start();self.addCleanup(p.stop)

    def test_closed_selection_touches_only_named_jobs(self):
        r=library.sync_library(self.store,self.cfg,{JOB:self.live_row},job_ids=frozenset({JOB,'missing-job'}))
        self.assertEqual(set(r),{JOB,'missing-job'});self.assertEqual(r['missing-job'],{'status':'unknown_job'})
        self.assertEqual(r[JOB]['status'],'handed_to_drive_advisory')
        self.assertEqual({b['job'] for b in self.written},{JOB})

    def test_empty_scope_does_nothing(self):
        self.assertEqual(library.sync_library(self.store,self.cfg,{},job_ids=frozenset()),{});self.assertEqual(self.written,[])

    def test_unscoped_worker_tick_keeps_strict_default_even_with_authority(self):
        r=library.sync_library(self.store,self.cfg,{JOB:self.live_row,self.other['id']:self.live_row})
        self.assertEqual({k:v['status'] for k,v in r.items()},{JOB:'skipped_qa_not_passed',self.other['id']:'skipped_qa_not_passed'})
        self.assertEqual(self.written,[]);self.snap.assert_not_called()

    def test_scoped_not_accepted_is_reported(self):
        with patch.object(desktop,'accepted',return_value=False):
            r=library.sync_library(self.store,self.cfg,{},job_ids=frozenset({JOB}))
        self.assertEqual(r,{JOB:{'status':'not_accepted'}})


class MirrorProcessedTests(Fixture):
    def setUp(self):
        super().setUp()
        today=date.today()
        self.future={**self.raw,'id':'future-job','date':(today+timedelta(days=3)).isoformat()}
        self.past={**self.raw,'id':'past-job','date':(today-timedelta(days=2)).isoformat()}
        self.unrelated={**self.raw,'id':'unrelated-job','date':(today+timedelta(days=4)).isoformat()}
        self.store.inputs=lambda:({'jobs':[self.future,self.past,self.unrelated]},self.cfg)

    def test_no_ids_never_scans(self):
        with patch.object(library,'sync_library') as sync:
            self.assertEqual(library.mirror_processed(self.store,[]),{'status':'no_processed_jobs'})
            self.assertEqual(library.mirror_processed(self.store,None),{'status':'no_processed_jobs'})
        sync.assert_not_called();self.snap.assert_not_called()

    def test_only_current_named_jobs_and_no_past_dates(self):
        with patch.object(library,'sync_library',return_value={'future-job':{'status':'waiting_for_scheduled_delivery'}}) as sync, \
             patch.object(desktop,'reconcile_ids') as reconcile, patch.object(library,'bind_exact_id') as bind:
            r=library.mirror_processed(self.store,['future-job','past-job'],exact=[('future-job','celebrity:square','a'*64),('past-job','celebrity:square','b'*64)])
        self.assertEqual(r['past_date_not_mirrored'],['past-job']);self.assertIs(r['quality_pass_claimed'],False)
        self.assertEqual(sync.call_args.kwargs['job_ids'],frozenset({'future-job'}))
        self.assertEqual([x['id'] for x in self.snap.call_args.args[2]],['future-job'])
        reconcile.assert_not_called()  # r3: never the global journal reconcile
        bind.assert_called_once_with(self.store,'future-job','celebrity:square','a'*64)  # past/out-of-scope never bound

    def test_only_past_jobs_do_nothing(self):
        with patch.object(library,'sync_library') as sync:
            r=library.mirror_processed(self.store,['past-job'])
        self.assertEqual(r['status'],'no_current_jobs');sync.assert_not_called()

    def test_owner_mismatch_supplies_no_expected_row(self):
        self.live_row=dict(self.live_row,source_row=999)
        with patch.object(library,'sync_library',return_value={}) as sync, patch.object(desktop,'reconcile_ids'):
            library.mirror_processed(self.store,['future-job'])
        self.assertEqual(sync.call_args.args[2],{})

    def test_library_disabled_does_nothing(self):
        self.cfg['desktop_delivery']['celebrity_library']['enabled']=False
        self.assertEqual(library.mirror_processed(self.store,['future-job']),{'status':'disabled'})


if __name__=='__main__':unittest.main()

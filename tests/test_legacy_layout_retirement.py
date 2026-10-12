"""Scoped missing-square cleanup cannot remove approved layouts or ordinary media."""
import copy,json,sys,unittest
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parent))
import test_scent_card_retirement as fixtures
import legacy_layout_retirement as legacy
import scent_card_retirement as retirement
import desktop_delivery as desktop

class LegacyMissingTests(unittest.TestCase):
    # Reuse setup only, not the unrelated baseline test expectations.
    def setUp(self):
        fixtures.RetirementTests.setUp(self);self.job='2026-09-28-morning';self.j['id']=self.job;self.e['job']=self.job
        self.oldasset={'id':self.job+'-old','role':'notes','path':'historical.png','sha256':desktop.sha(self.source),'master_sha256':desktop.sha(self.new),'export_profile':'feed','assessment_revision':'old'}
        self.selected={**self.oldasset,'asset_id':self.oldasset['id'],'file':{'path':'historical.png','sha256':desktop.sha(self.source)}}
        self.j['delivery_files']=[self.selected,self.a];self.j['delivery_assets']=[self.selected]
        # Ordinary retained asset replaces the unrelated fixture's modern square.
        self.a.update(role='hero',export_profile='square');self.a.pop('scent_card_design');self.a.pop('photo_variant')
        with self.store.connect() as c:
            c.execute('UPDATE desktop_slots SET job=?',(self.job,));c.execute('UPDATE desktop_transfers SET job=?',(self.job,))
            c.execute("UPDATE desktop_slots SET slot='hero:square' WHERE transfer_id='new-transfer'")
            for row in c.execute('SELECT id,body FROM desktop_transfers').fetchall():
                body=json.loads(row['body']);body['job']=self.job
                if row['id']=='new-transfer':body['slot']='hero:square'
                c.execute('UPDATE desktop_transfers SET body=? WHERE id=?',(json.dumps(body),row['id']))
        (self.root/'old.json').write_text(json.dumps(self.oldasset));self.review=self.root/'data/state/reviews'/f'{self.job}.json';self.review.parent.mkdir(parents=True);self.review.write_text(json.dumps({'assets':[self.oldasset]}))
        self.layout=self.root/'layout.json';self.layout.write_text(json.dumps([{'sha256':self.e['sha256'],'path':str(self.source),'scene_sha256':self.oldasset['master_sha256'],'profile':'feed','photo_geometry':{'crop_box_pixels':[0,0,6,8],'output_size':[6,8]},'notes':[{'id':'wood'}]}]))
        self.proof=self.root/'missing.json';self.proof.write_text(json.dumps({'revision':legacy.REVISION,'job':self.job,'review':self.descriptor(self.review),'approved_designs':sorted(legacy.DESIGNS),'current_square_asset_ids':[],'checked_at':'2026-10-04T06:00:00+00:00','observation':'Actual isolated test review contains no approved current square design.'}))
        self.e.update(kind=legacy.KIND,historical_asset_id=self.oldasset['id'],historical_asset=self.descriptor(self.root/'old.json'),legacy_layout=self.descriptor(self.layout),original_scene=self.descriptor(self.new),missing_current_squares=self.descriptor(self.proof),allow_missing_replacement=True,missing_replacement_basis='User3Oct remove old even when current square missing')
    def descriptor(self,p):return {'path':str(p.relative_to(self.root)),'sha256':desktop.sha(p)}
    def run_retirement(self,dry=False):return retirement.run(self.store,self.cfg,{self.job:{}},dry_run=dry)

    def test_scoped_cleanup_only_exact_legacy_slot_and_durable_guard(self):
        self.assertEqual(self.run_retirement(True)['files'][0]['status'],'planned')
        self.assertEqual(self.run_retirement()['files'][0]['status'],'local_retired');self.assertFalse(self.old.exists());self.assertTrue(self.newdest.exists());self.assertTrue(self.source.exists())
        with self.store.connect() as c:
            with self.assertRaises(ValueError):retirement.retired_slot(c,self.j,self.selected,root=self.root)
            changedslot={**self.selected,'export_profile':'story'}
            with self.assertRaises(ValueError):retirement.retired_slot(c,self.j,changedslot,root=self.root)
            newlegacy={**self.selected,'file':{'sha256':'f'*64}}
            with self.assertRaises(ValueError):retirement.retired_slot(c,self.j,newlegacy,root=self.root)

    def test_current_modern_notes_rejected_even_if_proof_rehashed(self):
        self.review.write_text(json.dumps({'assets':[self.oldasset,{'id':'new','role':'notes','scent_card_design':'square-surround-r1'}]}));proof=json.loads(self.proof.read_text());proof['review']=self.descriptor(self.review);self.proof.write_text(json.dumps(proof));self.e['missing_current_squares']=self.descriptor(self.proof)
        self.assertEqual(self.run_retirement()['files'][0]['status'],'held');self.assertTrue(self.old.exists())

    def test_other_roles_changed_proofs_sources_and_signature_refused(self):
        for key,value in [('slot','hero:feed'),('job','2026-10-05-morning')]:
            e=copy.deepcopy(self.e);e[key]=value
            with self.assertRaises(ValueError):legacy.check_entry(e)
        self.proof.write_text('{}');self.assertEqual(self.run_retirement()['files'][0]['status'],'held')
        self.setUp_source_validation()
        with patch('desktop_delivery.accepted',return_value=False):self.assertEqual(self.run_retirement()['files'][0]['status'],'held')
        with patch('desktop_delivery.source_matches',return_value=False):self.assertEqual(self.run_retirement()['files'][0]['status'],'held')
        self.e['replacement_signature']='changed';self.assertEqual(self.run_retirement()['files'][0]['status'],'held')

    def setUp_source_validation(self):
        self.proof.write_text(json.dumps({'revision':legacy.REVISION,'job':self.job,'review':self.descriptor(self.review),'approved_designs':sorted(legacy.DESIGNS),'current_square_asset_ids':[],'checked_at':'2026-10-04T06:00:00+00:00','observation':'Actual isolated test review contains no approved current square design.'}));self.e['missing_current_squares']=self.descriptor(self.proof)

    def test_missing_proof_not_stale_and_source_not_changed(self):
        self.review.write_text(json.dumps({'assets':[]}));self.assertEqual(self.run_retirement()['files'][0]['status'],'held')
        self.review.write_text(json.dumps({'assets':[self.oldasset]}));self.new.write_bytes(b'changed source');self.assertEqual(self.run_retirement()['files'][0]['status'],'held')

    def test_different_current_slot_bytes_and_ordinary_ids_protected(self):
        self.selected['file']['sha256']='f'*64;self.assertEqual(self.run_retirement()['files'][0]['status'],'held');self.selected['file']['sha256']=self.e['sha256']
        with self.store.connect() as c:
            row=c.execute("SELECT body FROM desktop_transfers WHERE id='new-transfer'").fetchone();body=json.loads(row['body']);body['remote_id']='old-id';c.execute("UPDATE desktop_transfers SET body=? WHERE id='new-transfer'",(json.dumps(body),))
        self.assertEqual(self.run_retirement()['files'][0]['status'],'held');self.assertTrue(self.old.exists())

    def test_absent_cloud_listing_uses_real_missing_proof(self):
        self.run_retirement();token=retirement.token_for(self.p,self.e);request={'link_id':'personal','topn':100,'special_filter_query_str':"trashed = false and 'parent' in parents"}
        out=retirement.verify_cloud_absent(self.store,[token],request,{'structuredContent':{'results':[]}});self.assertEqual(out['cloud_absent_from_parent_verified'],1)
        self.proof.write_text('{}')
        with self.assertRaises(ValueError):retirement.verify_cloud_absent(self.store,[token],request,{'structuredContent':{'results':[]}})

if __name__=='__main__':unittest.main()

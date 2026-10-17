"""A celebrity assessment may record portrait_source: null (text-only research).

The dashboard must treat that as an absent portrait: no crash, no pass."""
import hashlib
import json
import sys
import tempfile
import unittest
from pathlib import Path
from PIL import Image
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
from dashboard import Store

JOB='2026-10-20-evening'
# Shape of the live 2026-10-20-evening record: person named, portrait fields null.
ASSESSMENT={'status':'verified','revision':'celeb-r1','source_revision':'one','person':'Person Name',
    'exact_product':'Exact perfume','portrait_source':None,'portrait_quality':None,'portrait_research':None,
    'portrait_rights':{'status':'unknown','commercial_use_cleared':False}}


class NullPortraitSource(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup);self.root=Path(self.tmp.name)
        for d in ['data/state/reviews','config','assets','outputs']:(self.root/d).mkdir(parents=True)
        (self.root/'data/queue.json').write_text(json.dumps({'jobs':[{'id':JOB,'date':'2026-10-20','brief_revision':'one','product':'Perfume','source':{}}]}))
        (self.root/'data/state/folder-routes.json').write_text(json.dumps({'routes':{'2026-10-20':{'id':'folder','name':'Tuesday'}}}))
        (self.root/'config/workflow.json').write_text(json.dumps({'celebrity_policy':{'portrait_quality_required':True,'usage_evidence_gate':'advisory'}}))
        (self.root/'config/export-profiles.json').write_text(json.dumps({'profiles':{'feed':{'size':[1440,1920]}}}))
        self.ev={'assets':[]}
    def state(self,assessment):
        self.ev['celebrity_assessment']=assessment
        (self.root/f'data/state/reviews/{JOB}.json').write_text(json.dumps(self.ev))
        return Store(self.root).state()['jobs'][0]

    def test_null_or_absent_portrait_source_is_missing_not_passed(self):
        for label,assessment in [('null',ASSESSMENT),('absent',{k:v for k,v in ASSESSMENT.items() if k!='portrait_source'})]:
            with self.subTest(portrait_source=label):
                j=self.state(assessment)
                self.assertEqual(j['celebrity']['quality_check']['status'],'blocked')
                self.assertEqual(j['celebrity']['quality_check']['reasons'],['missing_source'])
                self.assertEqual(j['celebrity_pending_reason'],'no_candidate')

    def test_existing_card_with_null_portrait_is_not_quality_ok(self):
        Image.new('RGB',(30,40),'gray').save(self.root/'outputs/celebrity.png')
        self.ev['assets']=[{'id':'celebrity','role':'celebrity','path':'outputs/celebrity.png','stage':'final','reuse_cleared':True}]
        j=self.state(ASSESSMENT)
        card=next(a for a in j['assets'] if a['role']=='celebrity')
        self.assertFalse(card['portrait_quality_ok'])
        self.assertTrue(any('original portrait' in b for b in j['delivery_blockers']))

    def test_valid_portrait_metadata_is_still_assessed(self):
        Image.new('RGB',(600,800),'gray').save(self.root/'assets/small.jpg')
        j=self.state({**ASSESSMENT,'portrait_source':{'source':'assets/small.jpg'}})
        check=j['celebrity']['quality_check']
        self.assertEqual(check['status'],'blocked');self.assertIn('crop_too_small',check['reasons'])
        self.assertEqual(check['source_sha256'],hashlib.sha256((self.root/'assets/small.jpg').read_bytes()).hexdigest())
        self.assertEqual(j['celebrity_pending_reason'],'crop_failed')

if __name__=='__main__':unittest.main()

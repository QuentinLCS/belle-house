import sys
from pathlib import Path
import unittest
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import manual_comment_access_test as m

class FakeAPI:
    def __init__(self, email=m.EXPECTED_EMAIL, failure=None):
        self.email=email;self.failure=failure;self.calls=[]
    def call(self, method, path, params=None, body=None):
        self.calls.append((method,path,body))
        if method==self.failure: raise RuntimeError('simulated failure')
        if path=='about':return {'user':{'emailAddress':self.email}}
        if path.endswith(m.FILE_ID): return {'id':m.FILE_ID,'capabilities':{'canComment':True}}
        if method=='POST': return {'id':'test-id','content':'test'}
        if path.endswith('/test-id') and method=='GET':return {'id':'test-id','deleted':True}
        return {}

class ManualTestSafetyTests(unittest.TestCase):
    def test_wrong_identity_never_posts(self):
        api=FakeAPI('wrong')
        with self.assertRaises(RuntimeError):m.execute(api,lambda x:None)
        self.assertNotIn('POST',[c[0] for c in api.calls])
    def test_single_post_immediate_delete_and_verification(self):
        api=FakeAPI();states=[]
        m.execute(api,states.append)
        methods=[c[0] for c in api.calls];i=methods.index('POST')
        self.assertEqual(methods[i:],['POST','DELETE','GET'])
        self.assertEqual(api.calls[i][2],{'content':'test'})
        self.assertEqual(states[-1]['status'],'deleted_verified')
    def test_timeout_cannot_retry_or_delete_unrelated_comment(self):
        api=FakeAPI(failure='POST');states=[]
        with self.assertRaises(RuntimeError):m.execute(api,states.append)
        self.assertEqual([c[0] for c in api.calls].count('POST'),1)
        self.assertNotIn('DELETE',[c[0] for c in api.calls])
        self.assertEqual(states[-1]['status'],'create_pending_unknown_outcome')
    def test_cleanup_even_if_receipt_write_fails(self):
        api=FakeAPI()
        def save(state):
            if state['status']=='cleanup_required':raise OSError('disk full')
        with self.assertRaises(OSError):m.execute(api,save)
        self.assertEqual(api.calls[-1][0],'DELETE')

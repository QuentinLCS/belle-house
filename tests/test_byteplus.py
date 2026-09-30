import io
import os
import sys
import tempfile
import ssl
import unittest
from pathlib import Path
from unittest.mock import patch
from urllib.error import HTTPError, URLError
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
from byteplus import load_key, check_connection, SetupError, NoRedirect

class BytePlusTests(unittest.TestCase):
    def test_credentials_require_private_permissions(self):
        with tempfile.TemporaryDirectory() as d,patch.dict(os.environ,{},clear=True):
            p=Path(d)/'key';p.write_text('test-key-not-real-12345');p.chmod(0o644)
            with self.assertRaises(SetupError):load_key(p)
            p.chmod(0o600);self.assertEqual(load_key(p),'test-key-not-real-12345')
            link=Path(d)/'link';link.symlink_to(p)
            with self.assertRaises(SetupError):load_key(link)
    def test_check_is_get_only_and_does_not_claim_activation(self):
        class Fake:
            def open(self,req,timeout):
                assert req.get_method()=='GET'
                assert req.data is None
                assert 'filter.model=dreamina-seedance-2-0-260128' in req.full_url
                return io.BytesIO(b'{"items":[],"total":0}')
        result=check_connection('test-key-not-real-12345',Fake())
        self.assertTrue(result['api_authentication_verified'])
        self.assertFalse(result['generation_access_verified'])
    def test_error_does_not_print_provider_body_or_key(self):
        class Fake:
            def open(self,req,timeout):
                raise HTTPError(req.full_url,403,'secret-in-error',{},io.BytesIO(b'secret'))
        with self.assertRaises(SetupError) as e:check_connection('secret',Fake())
        self.assertNotIn('secret',str(e.exception));self.assertIn('403',str(e.exception))
    def test_credentials_cannot_follow_redirect(self):
        self.assertIsNone(NoRedirect().redirect_request(None,None,302,'',{},'https://elsewhere.example'))
    def test_certificate_failure_is_actionable_without_exposing_provider_error(self):
        class Fake:
            def open(self, req, timeout):
                raise URLError(ssl.SSLCertVerificationError('secret-in-error'))
        with self.assertRaises(SetupError) as e:
            check_connection('secret', Fake())
        self.assertIn('project runtime', str(e.exception))
        self.assertIn('Never disable verification', str(e.exception))
        self.assertNotIn('secret', str(e.exception))

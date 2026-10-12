import base64,hashlib,json,sys,unittest
from io import BytesIO
from pathlib import Path
from PIL import Image
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
import authentic_video_encoding as enc
import seedance
from tests import test_seedance_direct_creative as fixtures
class Encoding(unittest.TestCase):
 def source(self,**kwargs):
  buf=BytesIO();Image.new('RGB',(400,400),'green').save(buf,format='WEBP',**kwargs);data=buf.getvalue();return data,{'path':'official.jpg','sha256':hashlib.sha256(data).hexdigest(),'source_kind':'official_product'}
 def test_exact_decoded_pixels_and_profile(self):
  data,ref=self.source(icc_profile=b'profile');out,mime,e=enc.encode(data,ref)
  with Image.open(BytesIO(data)) as a,Image.open(BytesIO(out)) as b:
   self.assertEqual(a.tobytes(),b.tobytes());self.assertEqual(a.mode,b.mode);self.assertEqual(a.size,b.size);self.assertEqual(a.info['icc_profile'],b.info['icc_profile'])
  self.assertTrue(e['icc_present']);self.assertEqual(e['transport_sha256'],hashlib.sha256(out).hexdigest());self.assertEqual(mime,'image/png')
 def test_original_hash_and_static_requirements(self):
  data,ref=self.source();ref['sha256']='wrong'
  with self.assertRaises(ValueError):enc.encode(data,ref)
  exif=Image.Exif();exif[274]=6;data,ref=self.source(exif=exif)
  with self.assertRaises(ValueError):enc.encode(data,ref)
  b=BytesIO();Image.new('RGB',(400,400),'green').save(b,format='WEBP',save_all=True,append_images=[Image.new('RGB',(400,400),'red')]);data=b.getvalue();ref['sha256']=hashlib.sha256(data).hexdigest()
  with self.assertRaises(ValueError):enc.encode(data,ref)
 def test_marker_strict_and_perfume_only(self):
  self.assertFalse(enc.opted_in({}))
  for x in [None,False,'','other']:
   with self.assertRaises(ValueError):enc.opted_in({'product_type':'perfume','authentic_input_encoding_revision':x})
  with self.assertRaises(ValueError):enc.opted_in({'product_type':'handbag','authentic_input_encoding_revision':enc.REVISION})
class Payload(unittest.TestCase):
 sync=fixtures.DirectCreativeTests.sync
 def setUp(self):
  fixtures.DirectCreativeTests.setUp(self);self.plan['product_type']='perfume';self.sync()
 def webp(self):
  Image.new('RGB',(400,400),'green').save(self.root/'source.jpg',format='WEBP');self.plan['references'][0]['sha256']=seedance.sha(self.root/'source.jpg');self.plan['authentic_input_encoding_revision']=enc.REVISION;self.sync()
 def test_transport_source_identity_order_and_receipt(self):
  self.webp();e=[];payload=seedance.prepare_payload(self.plan,self.root,authentic_encoding_evidence=e);png=base64.b64decode(payload['content'][1]['image_url']['url'].split(',',1)[1]);self.assertEqual(hashlib.sha256(png).hexdigest(),e[0]['transport_sha256']);self.assertEqual(e[0]['source_sha256'],self.plan['references'][0]['sha256']);self.assertIsNotNone(seedance.verify_creative_payload(payload,seedance.video_inspiration(self.plan,self.root)))
  with patch('seedance.api',return_value={'id':'offline-encoding'}):seedance.submit(self.path,'one',self.root,self.db)
  c=json.loads((self.path.parent/'submitted-composition.json').read_text());self.assertEqual(c['authentic_input_encoding'],e)
 def test_opt_in_required_and_must_be_used(self):
  self.plan['authentic_input_encoding_revision']=enc.REVISION
  with self.assertRaisesRegex(ValueError,'actual WEBP'):seedance.prepare_payload(self.plan,self.root)
  self.webp();del self.plan['authentic_input_encoding_revision']
  with self.assertRaisesRegex(ValueError,'format unsupported'):seedance.prepare_payload(self.plan,self.root)

import json
from io import BytesIO
import os
from pathlib import Path
import sys
import tempfile
import threading
import unittest
from unittest.mock import patch
from PIL import Image
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
import scene_proof_cache as cache
import scent_card_extension as ext
import scent_card_surround as surround
import scent_card_surround_extension as surround_extension
from fixed_card_logo_verify import pixel_proof_context

class NativePixelMemoTests(unittest.TestCase):
 def test_decorated_gate_changes_do_not_repeat_native_render_or_cache_eligibility(self):
  asset={'path':'card.png','sha256':'pixels','logo_placement_spec':{'path':'spec','sha256':'spec-bytes'}}
  render_calls=[]
  def render():render_calls.append(1);return {'exact_replay':True}
  with cache.proof_session('policy'):
   for gate in [False,True,{'ok':False}, {'ok':True}]:
    decorated={**asset,'image_qa_gate':gate,'review':gate,'delivery_eligible':gate}
    context=pixel_proof_context('/root',decorated,{'logo':'exact'}, {'source':'exact'},'blur','job',{'spec':'exact'})
    result=cache.verified_replay(context,lambda:{'native':'fresh-hash'},render)
    self.assertEqual(result,{'exact_replay':True})
    self.assertNotIn('image_qa_gate',context['asset'])
  self.assertEqual(len(render_calls),1)
 def test_same_native_path_and_source_pins_ignore_nomination_metadata(self):
  raw={'path':'card.png','sha256':'pixels'}
  decorated={'file':{'path':'/root/card.png','sha256':'pixels'},'review':{'choice':'pick'}}
  source={'master_sha256':'source','notes_spec_sha256':'notes'}
  first=pixel_proof_context('/root',raw,{},source,'blur','job',{})
  second=pixel_proof_context('/root',decorated,{}, {**source,'asset_id':'renominated','format_family':'companion'},'blur','job',{})
  self.assertEqual(first,second)
 def test_every_fresh_dependency_change_replays_native_and_scope_is_ephemeral(self):
  calls=[];deps={name:'original' for name in ['output','spec','master','binding','notes','art','font','helper','config']}
  def render():calls.append(1);return {'exact_replay':True}
  with cache.proof_session('policy'):
   cache.verified_replay({},lambda:dict(deps),render)
   for name in deps:
    deps[name]='changed';cache.verified_replay({},lambda:dict(deps),render)
   self.assertEqual(len(calls),10)
  with cache.proof_session('policy'):cache.verified_replay({},lambda:dict(deps),render)
  self.assertEqual(len(calls),11)
 def test_unknown_native_dependency_schema_always_runs_strict_replay(self):
  calls=[]
  def discover():raise ValueError('Unknown proof schema')
  with cache.proof_session('policy') as state:
   for _ in range(2):cache.verified_replay({},discover,lambda:calls.append(1))
   self.assertFalse(state['entries'])
  self.assertEqual(len(calls),2)

class SceneProofTests(unittest.TestCase):
 def setUp(self):
  self.tmp=tempfile.TemporaryDirectory();self.root=Path(self.tmp.name)
  self.source=self.root/'source.png';Image.new('RGB',(160,120),(45,67,89)).save(self.source)
  binding=self.root/'binding.json';binding.write_text('{}')
  note=self.root/'source-evidence.txt';note.write_text('exact fixture evidence')
  source={'path':str(self.source),'sha256':ext.sha(self.source),'crop':[50,0,160,120],
          'subject_box':[60,25,95,95],'protected_box':[55,20,99,110]}
  spec={'job':'job','variant':'context','source_asset_id':'hero-square','source_role':'hero',
        'source':source,'output_dir':str(self.root/'request'),
        'original_binding':{'path':str(binding),'sha256':ext.sha(binding)}}
  path=self.root/'spec.json';path.write_text(json.dumps(spec));request=ext._prepare(path)
  raw=self.root/'raw.png';Image.new('RGB',(128,128),(100,80,60)).save(raw)
  self.direct=ext.bind(request,raw,'image_gen','Test fixture only; no model request was submitted.')
  self.reframe=ext.reframe(self.direct,self.source,5,
      {'blur_start_x':55,'blur_end_x':67,'content_left_x':70},self.root/'reframe')
  spec={**spec,'source':{**source,'crop':[40,0,160,120]},'output_dir':str(self.root/'source-only'),
        'source_evidence':[{'path':str(note),'sha256':ext.sha(note)}]}
  path=self.root/'square-spec.json';path.write_text(json.dumps(spec));self.square=ext._source_only(path)
 def tearDown(self):self.tmp.cleanup()
 def test_known_inspection_metadata_is_hashed_without_reusing_saved_gate(self):
  receipt=json.loads(self.square.read_text());spec_path=Path(receipt['specification']['path'])
  spec=json.loads(spec_path.read_text());spec['inspection']={'legacy_or_current_gate':{'ok':True}}
  spec_path.write_text(json.dumps(spec));receipt['specification']['sha256']=ext.sha(spec_path)
  self.square.write_text(json.dumps(receipt))
  with cache.proof_session('policy') as state:
   self.verify(self.square)
   with patch.object(ext,'_open_image',side_effect=AssertionError('native decoded on warm proof')):self.verify(self.square)
   self.assertTrue(state['entries'])
   spec['inspection']['legacy_or_current_gate']['ok']=False
   spec_path.write_text(json.dumps(spec));receipt['specification']['sha256']=ext.sha(spec_path);self.square.write_text(json.dumps(receipt))
   with patch.object(ext,'_open_image',wraps=ext._open_image) as opened:self.verify(self.square)
   self.assertGreater(opened.call_count,0)
 def test_supported_contained_square_fields_cache_but_invalid_containment_still_fails(self):
  receipt=json.loads(self.square.read_text());spec_path=Path(receipt['specification']['path'])
  spec=json.loads(spec_path.read_text())
  for record in (spec,receipt):
   record.update(source_containment_revision='full-product-framing-r1',source_crop_revision='contained-square-r1')
  spec_path.write_text(json.dumps(spec));receipt['specification']['sha256']=ext.sha(spec_path)
  self.square.write_text(json.dumps(receipt))
  with cache.proof_session('policy') as state:
   self.verify(self.square)
   with patch.object(ext,'_open_image',side_effect=AssertionError('native decoded on warm contained proof')):self.verify(self.square)
   self.assertTrue(state['entries'])
   spec['source']['protected_box']=[0,20,99,110]
   spec_path.write_text(json.dumps(spec));receipt['specification']['sha256']=ext.sha(spec_path)
   self.square.write_text(json.dumps(receipt))
   with self.assertRaisesRegex(ValueError,'Complete source-only bottle/support must fit crop'):
    self.verify(self.square)
 def verify(self,receipt,context='current',loader=None):
  return cache.verified_evidence(receipt,self.source,context,loader or ext.load_extension)
 def test_warm_all_three_schemas_skip_decode_but_rehash_every_actual_input(self):
  for receipt in [self.direct,self.reframe,self.square]:
   with self.subTest(receipt=receipt),cache.proof_session('policy') as state:
    expected=self.verify(receipt);self.assertEqual(len(state['entries']),1)
    deps=cache._dependencies(receipt,self.source)
    with patch.object(ext,'_open_image',side_effect=AssertionError('unexpected PNG decode')),patch.object(cache,'fresh_sha',wraps=cache.fresh_sha) as fresh:
     self.assertEqual(self.verify(receipt),expected)
    self.assertEqual(fresh.call_count,len(deps))
 def test_same_size_mtime_mutations_of_entire_transitive_closure_rejected_identically(self):
  for receipt in [self.direct,self.reframe,self.square]:
   with cache.proof_session('policy'):
    self.verify(receipt)
    for name in cache._dependencies(receipt,self.source):
     target=Path(name);original=target.read_bytes();st=target.stat()
     with self.subTest(receipt=receipt,target=target):
      changed=bytes([original[0]^1])+original[1:];target.write_bytes(changed)
      os.utime(target,ns=(st.st_atime_ns,st.st_mtime_ns))
      try:
       with self.assertRaises(Exception) as baseline:ext.load_extension(receipt,self.source)
       with self.assertRaises(type(baseline.exception)) as actual:self.verify(receipt)
       self.assertEqual(str(actual.exception),str(baseline.exception))
      finally:target.write_bytes(original)
 def test_rehashed_forged_scene_still_runs_pixel_proof(self):
  for receipt in [self.direct,self.reframe,self.square]:
   with cache.proof_session('policy'):
    self.verify(receipt);raw=receipt.read_bytes();data=json.loads(raw);scene=Path(data['scene']['path']);original=scene.read_bytes()
    with Image.open(scene) as opened:image=opened.convert('RGB')
    image.putpixel((119,119),(1,2,3));image.save(scene)
    data['scene']['sha256']=ext.sha(scene);receipt.write_text(json.dumps(data))
    try:
     with self.assertRaises(ValueError) as baseline:ext.load_extension(receipt,self.source)
     with self.assertRaisesRegex(ValueError,str(baseline.exception)):self.verify(receipt)
    finally:receipt.write_bytes(raw);scene.write_bytes(original)
 def test_unknown_schema_and_runtime_dependency_drift_never_cached(self):
  raw=self.direct.read_bytes();data=json.loads(raw);data['future_descriptor']={'path':'future-file'};self.direct.write_text(json.dumps(data))
  with cache.proof_session('policy') as state:
   self.verify(self.direct);self.verify(self.direct);self.assertFalse(state['entries'])
  self.direct.write_bytes(raw)
  extra=self.root/'extra.txt';extra.write_text('future dependency')
  def drift(receipt,source):
   ext._read_text(extra)
   return ext.load_extension(receipt,source)
  with cache.proof_session('policy') as state:
   self.verify(self.direct,loader=drift);self.verify(self.direct,loader=drift);self.assertFalse(state['entries'])
 def test_defensive_copies_context_isolation_and_scope_lifetime(self):
  with cache.proof_session('policy',capacity=1) as outer:
   first=self.verify(self.direct);first['source']['crop'][0]=-1
   self.assertEqual(self.verify(self.direct)['source']['crop'][0],50)
   with patch.object(ext,'_open_image',wraps=ext._open_image) as opened:self.verify(self.direct,context='changed')
   self.assertGreater(opened.call_count,0);self.assertEqual(len(outer['entries']),1)
   with cache.proof_session('different-policy') as inner:
    self.verify(self.direct);self.assertEqual(len(inner['entries']),1)
   self.assertIs(cache._active.get(),outer);self.assertFalse(inner['entries'])
  self.assertIsNone(cache._active.get());self.assertFalse(outer['entries'])
  with patch.object(ext,'_open_image',wraps=ext._open_image) as opened:self.verify(self.direct);self.verify(self.direct)
  self.assertGreater(opened.call_count,4)
 def test_source_argument_symlink_rebinding_isolated(self):
  original=self.source.read_bytes();other=self.root/'other.png';other.write_bytes(original)
  with cache.proof_session('policy'):
   self.verify(self.direct)
   with self.assertRaisesRegex(ValueError,'different source'):
    cache.verified_evidence(self.direct,other,'current',ext.load_extension)
   scene=json.loads(self.direct.read_text())['scene'];actual=Path(scene['path']);saved=actual.read_bytes();actual.unlink();actual.symlink_to(other)
   try:
    with self.assertRaises(ValueError):self.verify(self.direct)
   finally:actual.unlink();actual.write_bytes(saved)
 def test_failed_proofs_not_cached_and_plain_threads_do_not_inherit_scope(self):
  raw=self.direct.read_bytes();self.direct.write_bytes(raw+b'invalid')
  with cache.proof_session('policy') as state:
   with self.assertRaises(json.JSONDecodeError):self.verify(self.direct)
   self.assertFalse(state['entries']);self.direct.write_bytes(raw);self.verify(self.direct)
   results=[]
   with patch.object(ext,'_open_image',wraps=ext._open_image) as opened:
    worker=threading.Thread(target=lambda:results.append(self.verify(self.direct)));worker.start();worker.join()
   self.assertGreater(opened.call_count,0);self.assertEqual(results[0],self.verify(self.direct))
 def test_consumed_payload_hash_prevents_proof_storage_under_other_disk_bytes(self):
  original=self.source.read_bytes();buffer=BytesIO()
  Image.new('RGB',(160,120),(45,67,89)).save(buffer,format='PNG',compress_level=0)
  alternate=buffer.getvalue();self.assertNotEqual(original,alternate)
  actual_open=ext._open_image
  def changed_read(path):
   if Path(path).resolve()==self.source.resolve():
    with patch.object(Path,'read_bytes',return_value=alternate):return actual_open(path)
   return actual_open(path)
  with cache.proof_session('policy') as state:
   with patch.object(ext,'_open_image',side_effect=changed_read):self.verify(self.direct)
   self.assertFalse(state['entries'])
   self.assertEqual(self.source.read_bytes(),original)
   self.verify(self.direct);self.assertEqual(len(state['entries']),1)
 def test_tick_scope_resets_on_early_return_and_exception(self):
  import desktop_delivery as desktop
  from types import SimpleNamespace
  store=SimpleNamespace(inputs=lambda:({}, {'policy':'current'}));seen=[]
  def body(*args,**kwargs):seen.append(cache._active.get());return {'status':'blocked'}
  with patch.object(desktop,'_tick',side_effect=body):self.assertEqual(desktop.tick(store,dry_run=True),{'status':'blocked'})
  self.assertIsNotNone(seen[0]);self.assertIsNone(cache._active.get())
  with patch.object(desktop,'_tick',side_effect=RuntimeError('test interruption')):
   with self.assertRaises(RuntimeError):desktop.tick(store)
  self.assertIsNone(cache._active.get())

class SurroundExtensionNativeMemoTests(unittest.TestCase):
 def setUp(self):
  self.tmp=tempfile.TemporaryDirectory();self.root=Path(self.tmp.name)
  self.source=self.root/'source.png';Image.new('RGB',(160,120),(45,67,89)).save(self.source)
  self.binding=self.root/'binding.json';self.binding.write_text('{}')
  spec={'job':'job','variant':'studio','source_asset_id':'studio-square','source_role':'studio',
        'source':{'path':str(self.source),'sha256':ext.sha(self.source),'subject_box':[40,20,100,100],'protected_box':[30,10,110,110]},
        'original_binding':{'path':str(self.binding),'sha256':ext.sha(self.binding)},
        'output_dir':str(self.root/'out'),'canvas_size':[160,160],'placement':[0,20]}
  path=self.root/'spec.json';path.write_text(json.dumps(spec));self.request=surround_extension._prepare(path)
  raw=self.root/'raw.png';Image.new('RGB',(160,160),(100,80,60)).save(raw)
  self.receipt=surround_extension.bind(self.request,raw,'fixture','Exact test fixture only, no image generation request.')
 def tearDown(self):self.tmp.cleanup()
 def verify(self):
  def strict():
   scene,evidence=surround_extension.load_extension(self.receipt,self.source);scene.close()
   return {'exact_source_replay':True,'scene_sha256':evidence['card_scene_sha256']}
  return cache.verified_replay({'pixel_proof':'fixture'},lambda:cache._dependencies(self.receipt,self.source),strict)
 def test_known_extension_warm_native_proof_skips_reconstruction_rehashing_all_inputs(self):
  with cache.proof_session('policy'):
   expected=self.verify();deps=cache._dependencies(self.receipt,self.source)
   with patch.object(surround_extension,'_composite',side_effect=AssertionError('replayed native pixels')),patch.object(cache,'fresh_sha',wraps=cache.fresh_sha) as fresh:
    self.assertEqual(self.verify(),expected)
   self.assertEqual(fresh.call_count,len(deps))
 def test_every_source_raw_request_prompt_binding_dependency_change_invalidates(self):
  with cache.proof_session('policy'):
   self.verify();deps=cache._dependencies(self.receipt,self.source)
   self.assertIn(str(self.binding.resolve()),deps)
   for name in deps:
    path=Path(name);original=path.read_bytes();st=path.stat()
    with self.subTest(path=path):
     path.write_bytes(bytes([original[0]^1])+original[1:]);os.utime(path,ns=(st.st_atime_ns,st.st_mtime_ns))
     try:
      with self.assertRaises(Exception) as baseline:surround_extension.load_extension(self.receipt,self.source)
      with self.assertRaises(type(baseline.exception)) as actual:self.verify()
      self.assertEqual(str(actual.exception),str(baseline.exception))
     finally:path.write_bytes(original)
 def test_unknown_receipt_or_request_fields_and_revision_never_cached(self):
  for target,key,value in [(self.receipt,'future_descriptor',{}),(self.request,'future_descriptor',{}),
                            (self.request,'revision','scent-card-surround-extension-r2')]:
   original=target.read_bytes();data=json.loads(original);data[key]=value;target.write_text(json.dumps(data))
   receipt_original=self.receipt.read_bytes()
   if target==self.request:
    receipt=json.loads(receipt_original);receipt['request']['sha256']=ext.sha(target);self.receipt.write_text(json.dumps(receipt))
   try:
    with self.subTest(target=target,key=key),cache.proof_session('policy') as state,patch.object(surround_extension,'load_extension',wraps=surround_extension.load_extension) as strict:
     for _ in range(2):
      if key=='revision':
       with self.assertRaises(ValueError):self.verify()
      else:self.verify()
     self.assertEqual(strict.call_count,2);self.assertFalse(state['entries'])
   finally:
    self.receipt.write_bytes(receipt_original);target.write_bytes(original)

class SurroundProofTests(SceneProofTests):
 def setUp(self):
  super().setUp()
  spec=json.loads((self.root/'square-spec.json').read_text())
  self.surround=surround._prepare_source(spec,self.root/'surround')
 def surround_verify(self,receipt=None,context=None,loader=None):
  return cache.verified_evidence(receipt or self.surround,self.source,
    context or {'validator':'square-surround-r1','job':'job'},
    loader or (lambda r,s:surround.verify_source(self.root,r,s)))
 def test_current_containment_receipt_reuses_proof_but_changed_spec_still_rejects(self):
  spec=json.loads((self.root/'square-spec.json').read_text())
  receipt=surround._prepare_source(spec,self.root/'strict-surround',creating=True)
  with cache.proof_session('policy') as state:
   expected=self.surround_verify(receipt);self.assertEqual(len(state['entries']),1)
   with patch.object(surround,'_open_image',side_effect=AssertionError('warm native containment proof decoded')):
    self.assertEqual(self.surround_verify(receipt),expected)
   data=json.loads(receipt.read_text());spec_path=Path(data['specification']['path'])
   changed=json.loads(spec_path.read_text());changed['source_containment_revision']=None
   spec_path.write_text(json.dumps(changed));data['specification']['sha256']=ext.sha(spec_path)
   receipt.write_text(json.dumps(data))
   with self.assertRaisesRegex(ValueError,'Surround containment revision differs'):
    self.surround_verify(receipt)
 def test_surround_warm_proof_rehashes_without_decode_and_direct_render_still_decodes(self):
  with cache.proof_session('policy') as state:
   expected=self.surround_verify();self.assertEqual(len(state['entries']),1)
   dependencies=cache._dependencies(self.surround,self.source)
   with patch.object(surround,'_open_image',side_effect=AssertionError('unexpected decode')),patch.object(cache,'fresh_sha',wraps=cache.fresh_sha) as fresh:
    self.assertEqual(self.surround_verify(),expected)
   self.assertEqual(fresh.call_count,len(dependencies))
   with patch.object(surround,'_open_image',wraps=surround._open_image) as opened:
    scene,evidence=surround.verify_source(self.root,self.surround,self.source)
   self.assertEqual(opened.call_count,2);self.assertEqual(evidence,expected)
   self.assertEqual(scene.size,(120,120));scene.close()
 def test_surround_all_dependency_mutations_and_metadata_failures_match_original(self):
  with cache.proof_session('policy'):
   self.surround_verify()
   for name in cache._dependencies(self.surround,self.source):
    target=Path(name);original=target.read_bytes();st=target.stat()
    with self.subTest(target=target):
     target.write_bytes(bytes([original[0]^1])+original[1:]);os.utime(target,ns=(st.st_atime_ns,st.st_mtime_ns))
     try:
      with self.assertRaises(Exception) as baseline:surround.verify_source(self.root,self.surround,self.source)
      with self.assertRaises(type(baseline.exception)) as actual:self.surround_verify()
      self.assertEqual(str(actual.exception),str(baseline.exception))
     finally:target.write_bytes(original)
   raw=self.surround.read_bytes();data=json.loads(raw)
   mutations=[('normalization','wrong'),('native_subject_box',[1,2,3,4]),('crop',[40,0,159,120]),('job','')]
   for key,value in mutations:
    with self.subTest(key=key):
     self.surround.write_text(json.dumps({**data,key:value}))
     try:
      with self.assertRaises(ValueError) as baseline:surround.verify_source(self.root,self.surround,self.source)
      with self.assertRaises(ValueError) as actual:self.surround_verify()
      self.assertEqual(str(actual.exception),str(baseline.exception))
     finally:self.surround.write_bytes(raw)
 def test_surround_forged_rehashed_pixels_rejected(self):
  with cache.proof_session('policy') as state:
   self.surround_verify();data=json.loads(self.surround.read_text());scene=Path(data['scene']['path'])
   with Image.open(scene) as image:changed=image.convert('RGB')
   changed.putpixel((0,0),(1,2,3));changed.save(scene)
   data['scene']['sha256']=surround.sha(scene);self.surround.write_text(json.dumps(data))
   with self.assertRaisesRegex(ValueError,'not the exact source crop'):self.surround_verify()
   self.assertEqual(len(state['entries']),1)
 def test_surround_unknown_schema_uncached_and_validator_identity_isolated(self):
  with cache.proof_session('policy') as state:
   self.surround_verify()
   with self.assertRaises(ValueError):
    cache.verified_evidence(self.surround,self.source,{'validator':'square-blur-r1','job':'job'},ext.load_extension)
   self.verify(self.square,context={'validator':'square-blur-r1','job':'job'})
   with self.assertRaisesRegex(ValueError,'Unsupported surround source receipt'):
    self.surround_verify(self.square)
  data=json.loads(self.surround.read_text());data['future_descriptor']={'path':'unknown'}
  self.surround.write_text(json.dumps(data))
  with cache.proof_session('policy') as state,patch.object(surround,'_open_image',wraps=surround._open_image) as opened:
   self.surround_verify();self.surround_verify()
   self.assertEqual(opened.call_count,4);self.assertFalse(state['entries'])
 def test_surround_extension_schema_remains_uncached(self):
  data=json.loads(self.surround.read_text());data['revision']=surround.EXTENSION_VERSION
  self.surround.write_text(json.dumps(data))
  with cache.proof_session('policy') as state,patch('scent_card_surround_extension.load_extension',side_effect=lambda *args:(Image.new('RGB',(120,120)),{'extension':'fixture'})) as loader:
   first=self.surround_verify();self.assertEqual(self.surround_verify(),first)
   self.assertEqual(loader.call_count,2);self.assertFalse(state['entries'])
 def test_surround_consumed_payload_mismatch_not_stored(self):
  buffer=BytesIO();Image.new('RGB',(160,120),(45,67,89)).save(buffer,format='PNG',compress_level=0)
  alternate=buffer.getvalue();actual_open=surround._open_image
  def changed_read(path):
   if Path(path).resolve()==self.source.resolve():
    with patch.object(Path,'read_bytes',return_value=alternate):return actual_open(path)
   return actual_open(path)
  with cache.proof_session('policy') as state:
   with patch.object(surround,'_open_image',side_effect=changed_read):self.surround_verify()
   self.assertFalse(state['entries']);self.surround_verify();self.assertEqual(len(state['entries']),1)

if __name__=='__main__':unittest.main()

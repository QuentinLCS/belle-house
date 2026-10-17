"""Exact root-reviewed completion of one missing source_file_id (source-identity-completion-r1).

Ten immutable Bvlgari generations of 2026-10-21-midday ran from contracts whose source_binding
omits source_file_id. Contracts, requests and bindings stay unchanged; only these pinned tuples,
with root's adopted receipt and review enrollment, complete that one key. No generic fallback:
a present key (wrong, null or empty) takes the normal path and is refused there.
"""
import hashlib
import json
from pathlib import Path

REVISION = 'source-identity-completion-r1'
POLICY = 'source-identity-completion-r1-missing-key-only'
CLAIM = ('The executed contracts omit only source_file_id; this receipt completes that key '
         'without changing any contract, request or binding.')
PARENT = '2026-10-21-midday'
SOURCE_ROW = 105
SOURCE_FILE_ID = '1UdXglbEYSvwaWBtGNWxq43bkP6d4CY_N'
SOURCE_SHA256 = 'b36a2126c91efc565a5fc57f462844885a95012507e9148097045c7b51a4a1d7'
PARENT_SOURCE_REVISION = 'c09d75ef969be9a9f2e7093ef3d89c587f0efb9288fd3717f1ffa9dcf377ad6e'
LIVE_IDENTITY = 'data/state/source-identity-completions/bvlgari-20261015/live-workbook-identity.json'
BINDING_KEYS = {'job', 'parent_job', 'source_row', 'brief_revision', 'source_sha256', 'parent_source_revision'}
RECEIPT_KEYS = {'revision', 'job', 'current_binding', 'generations', 'live_identity', 'authorization'}
TUPLE = ('request_id', 'request_sha256', 'contract_sha256', 'binding_sha256', 'master_sha256')
BZ, SV = '2026-10-21-midday--b-zero1-359730', '2026-10-21-midday--serpenti-viper-362421'
BRIEFS = {BZ: 'c8bb248b057e2fcd5e76d6c63ed3a1e6ba876d4842a1a7db0707df2246d8798c', SV: '681d088e04d0099b073701f793144523df915e758483e7826aec8f648db056bc'}
# Root sets each to the sha256 of the receipt bytes it writes; until then every completion refuses.
RECEIPTS = {BZ: 'b050ee808c197461efaecb62b01367442e5bd1237480dc3e3bbec22a282c4e19', SV: '30c21e0694ba37544b762fe148333a7f757f14930c270903ac7665fa79212e47'}
# role: (request_id, request_sha256, contract_sha256, master_sha256); the pinned receipt adds binding_sha256.
GENERATIONS = {
    BZ: {
        'hero': ('img-2026-10-21-midday--b-zero1-359730-hero-a4713fe02c6d', '850c90da7b3165d8d9f054505936d77092a987dfc6a99f75ed774e3eeeb2314d', 'be52a595fc20be19c3b770cff16a6ba42c0c447fb08ab0e5a74b2fa03955a1a8', '28d2149ad0605fa986f91fa898eaa7430eb72f976fd947aa6eb0830ce9fe75ed'),
        'studio': ('img-2026-10-21-midday--b-zero1-359730-studio-c1e7dd626871', 'b33cab65a9bbdfa0caf01ca27592f84cd353cd124385e9a3349fd6c59e20432b', 'c39ac902078f98cb34cad0d89166c585656f3cbf0fa0b06364a2b43cb17b196a', 'cb5f5f895c01d8d30dbb5615f543bad6722049c5be807e3f1922115def598eb8'),
        'extra': ('img-2026-10-21-midday--b-zero1-359730-extra-c7d010602f4c', 'e37a82cda1b194522be671e8c02d80bbb4432db948a1650267489c16841bf67c', 'fe402875231759d3e8200336e4f5bcd4f6037901a5de5220e53ab088630fcc34', 'e64265ec6fac6b182825ba2a4877bf03944cd7019dc05686ad517d6a6b3cd670'),
        'studio_alt': ('img-2026-10-21-midday--b-zero1-359730-studio_alt-4d6b53c5df8f', '30772e9848a93c5324d45f0064449f411ee7b166005f69ca9be604e66471ef19', '2f47ad15b75cdd63b059b6a064e6152a743a4574e47c116fe208d96939eae4d5', '6e7ffda45f246a90aa45c0ad8eee134822207b14904c388363829635e9d97d19'),
        'studio_fifth': ('img-2026-10-21-midday--b-zero1-359730-studio_fifth-546261d80f6d', 'b9d79e7fe59b2acf8e4ddb71b20941d937a27bdd0de0b326541246bb3df7d547', '12730972c9ff693233e6c38e689bc30358da4f69ff4ba20ae3a874826e57cf62', 'edd0602fbc3d3d8c8c75f261c78efb9427e23a5b53342cfc5f504e327b95d6ab'),
    },
    SV: {
        'hero': ('img-2026-10-21-midday--serpenti-viper-362421-hero-1a36016ad0f8', '079bc6907107718cf526002d8e5b62a2b335c37fbf1d741cefd96d746f15d3db', 'ca4b04aad577b6e75e6ec7b4eb98baa4bfc35cb094c71d1e28d839f40bbba403', 'c8748e623d9eaee4e79c89a680e813aa3da31bc0113055e2fa801b18d86053f1'),
        'studio': ('img-2026-10-21-midday--serpenti-viper-362421-studio-45b2b86edbdb', 'bc26c27f87468f922ba68be6bc035526f5ba0da066070e044c8c2320bbe47496', '01574198b97af23707ea6e0cf853cd4b5ab60cb78971f078f150e4b4b0750996', 'd086f2fdaf97d70ce56b4f590c3fea9c6cb575f0028fcce3cd211f7a3f9754b5'),
        'extra': ('img-2026-10-21-midday--serpenti-viper-362421-extra-63b3ef3840a7', '78406a6462e77c077c7adf279e0f6a55fa8061c2ac4f5756b4842cd0c700710c', '9a7cd6fcd91541b008238a0361bc4d7d54e809187bd4e4e7d8a981aae1c49d12', 'a6318bf760868864e98b646e58cfce6dfedf2f33c31b39de0a1e5922bd3755de'),
        'studio_alt': ('img-2026-10-21-midday--serpenti-viper-362421-studio_alt-680843dbc887', 'a432dce955031b0e777bc85e70a8fe47d1293f4ed9416e0b6c557505895f8ea7', '4381509a22e154029cb6ae10852e30675511af8ff3d29e4e899f781fb9421d30', 'e9101fa3290ab6a33738e3f81ab085114083d087a1dff5845f52e388d0347fc9'),
        'studio_fifth': ('img-2026-10-21-midday--serpenti-viper-362421-studio_fifth-d5b8d8b3c3fb', '5ae97c0a0dfe31d381f9cef3df9f17ec68bcfab64917c1f81ad329e860be4f90', '73bba7fada84db35a83689a0548cb959b8885a8a42ccab3e719e2c85530a8d3c', '18be33a2410e8626e43a67b1e59681bb636ac6e0347779c59f366500df9c1612'),
    },
}


def require(ok, message):
    if not ok:
        raise ValueError('Source identity completion: ' + message)


def applies(chain, binding):
    """Trigger only: a source_binding-only contract of the two pinned jobs that lacks the key."""
    return (chain.get('job') in GENERATIONS and isinstance(binding, dict) and 'source_file_id' not in binding
            and 'source_schedule_binding' not in chain['contract'])


def _pinned(root, descriptor, message):
    require(isinstance(descriptor, dict) and set(descriptor) == {'path', 'sha256'}
            and isinstance(descriptor['path'], str) and isinstance(descriptor['sha256'], str), message)
    p = root / descriptor['path']
    require(not p.is_symlink() and p.resolve().is_relative_to(root) and p.is_file()
            and hashlib.sha256(p.read_bytes()).hexdigest() == descriptor['sha256'], message)
    return json.loads(p.read_text())


def complete(store, j, cfg, chain, binding):
    """The executed binding plus the live-proven source_file_id, or ValueError; never a fallback."""
    root = Path(store.root).resolve(); job = chain['job']; role = chain.get('role')
    require(j['id'] == job and role in GENERATIONS.get(job, {}), 'outside the ten pinned generations')
    require(applies(chain, binding) and chain['contract'].get('source_binding') == binding, 'dual, present or replaced source binding')
    require(set(binding) == BINDING_KEYS and binding == {
        'job': job, 'parent_job': PARENT, 'source_row': SOURCE_ROW, 'brief_revision': BRIEFS[job],
        'source_sha256': SOURCE_SHA256, 'parent_source_revision': PARENT_SOURCE_REVISION}, 'executed binding differs')
    require(cfg.get('source_file_id') == SOURCE_FILE_ID and j.get('source_file_id') == SOURCE_FILE_ID, 'config/queue source_file_id differs')
    require(all(j.get(k) == binding[k] for k in ('source_row', 'brief_revision', 'source_sha256', 'parent_source_revision'))
            and j.get('parent_job_id') == PARENT, 'current row, brief, workbook hash or parent revision changed')
    completed = {**binding, 'source_file_id': SOURCE_FILE_ID}
    evidence = store.evidence(job); descriptor = evidence.get('source_identity_completion')
    require(isinstance(RECEIPTS[job], str) and isinstance(descriptor, dict) and descriptor.get('sha256') == RECEIPTS[job], 'adopted receipt descriptor missing or differs')
    receipt = _pinned(root, descriptor, 'receipt missing, outside project or changed')
    require(isinstance(receipt, dict) and set(receipt) == RECEIPT_KEYS and receipt['revision'] == REVISION and receipt['job'] == job, 'unsupported receipt')
    require(receipt['current_binding'] == completed and evidence.get('source_binding') == completed, 'review binding differs')
    generations = receipt['generations']
    require(isinstance(generations, dict) and set(generations) == set(GENERATIONS[job]), 'receipt roles differ')
    for name, pinned in GENERATIONS[job].items():
        g = generations[name]
        require(isinstance(g, dict) and set(g) == set(TUPLE) and isinstance(g['binding_sha256'], str)
                and tuple(g[k] for k in TUPLE if k != 'binding_sha256') == pinned, 'receipt generation differs: ' + name)
    require(generations[role] == {k: chain[k] for k in TUPLE}, 'immutable generation changed')
    live = _pinned(root, receipt['live_identity'], 'live workbook identity missing or changed')
    require(receipt['live_identity']['path'] == LIVE_IDENTITY and live.get('source_file_id') == SOURCE_FILE_ID and live.get('config_source_file_id') == SOURCE_FILE_ID
            and (live.get('workbook') or {}).get('sha256') == SOURCE_SHA256, 'live workbook identity differs')
    auth = receipt['authorization']
    require(isinstance(auth, dict) and set(auth) == {'basis', 'policy', 'historical_metadata_claim'} and isinstance(auth['basis'], str)
            and bool(auth['basis'].strip()) and auth['policy'] == POLICY and auth['historical_metadata_claim'] == CLAIM, 'completion authority missing')
    return completed


def require_fresh(d, root):
    """New preparation and unbound preflight only, never build_request, verification or bound replay:
    a fresh ordinary contract carries a complete source binding equal to the current scope row."""
    from production_scope import load_effective, classify
    scope, cfg = load_effective(root)
    require(scope is not None, 'fresh preparation needs current queue evidence')
    bucket, job = classify(scope, d.get('job'))
    if bucket != 'ordinary':
        return  # require_new_production already refuses every non-ordinary job
    bindings = [d[k] for k in ('source_binding', 'source_schedule_binding') if k in d]
    require(bool(bindings), 'a fresh ordinary contract needs a complete source binding')
    file_id, current = cfg.get('source_file_id'), job.get('source_sha256')
    require(isinstance(file_id, str) and bool(file_id) and job.get('source_file_id', file_id) == file_id
            and isinstance(current, str) and bool(current), 'current config/row has no source identity')
    for b in bindings:
        require(isinstance(b, dict), 'source binding must be a dict')
        a, w = b.get('source_sha256'), b.get('workbook_sha256')
        require(not (a and w and a != w) and (a or w) == current and b.get('job') == job.get('id')
                and b.get('source_row') == job.get('source_row') and b.get('brief_revision') == job.get('brief_revision'),
                'source binding differs from the current row')
        require(b.get('source_file_id') == file_id, 'source binding source_file_id missing or differs')
        if job.get('parent_job_id') is not None:  # a product-selection child also binds its parent row
            require(b.get('parent_job') == job['parent_job_id'] and isinstance(b.get('parent_source_revision'), str)
                    and b['parent_source_revision'] == job.get('parent_source_revision'),
                    'source binding parent_job or parent_source_revision missing or differs')

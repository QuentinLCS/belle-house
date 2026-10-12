"""Explicit product categories and source-bound handbag identity, without legacy mutation."""
import hashlib
import re
from pathlib import Path
from urllib.parse import urlparse

PRODUCT_TYPES = ('perfume', 'handbag', 'jewelry')
JEWELRY_IDENTITY_FIELDS = ('brand', 'model', 'variant', 'size', 'material', 'color',
                           'stones', 'closure', 'branding', 'construction')
IDENTITY_FIELDS = ('brand', 'model', 'variant', 'size', 'material', 'color', 'hardware',
                   'branding', 'straps', 'handles', 'construction')


def product_type(record, legacy_default=True):
    value = record.get('product_type')
    if 'product_type' not in record:
        return 'perfume' if legacy_default else None
    if value not in PRODUCT_TYPES:
        raise ValueError('Unsupported explicit product_type: ' + str(value))
    return value


def list_cards_required(record):
    """List-card layouts belong to perfumes; untyped historical rows stay perfumes."""
    return product_type(record) == 'perfume'


def require_perfume_list_cards(*records):
    """Guard new card production, while historical verification remains available."""
    for record in records:
        if record.get('card_kind') == 'product_details' or not list_cards_required(record):
            raise ValueError('List-card production is perfume-only')


def classify_schedule_product(name, explicit=None, mapping=None):
    """Return None for ambiguous intake; never guess from a shared luxury brand."""
    aliases = {'perfume': 'perfume', 'fragrance': 'perfume', 'nước hoa': 'perfume',
               'handbag': 'handbag', 'handbags': 'handbag', 'bag': 'handbag', 'túi xách': 'handbag',
               'jewelry': 'jewelry', 'jewellery': 'jewelry', 'bracelet': 'jewelry', 'vòng tay': 'jewelry'}
    if explicit is not None and str(explicit).strip():
        return aliases.get(str(explicit).strip().casefold())
    if isinstance(mapping, dict) and 'product_type' in mapping:
        return product_type(mapping, legacy_default=False)
    text = str(name).casefold()
    if re.search(r'\b(bracelets?|jewell?ery|vòng tay)\b', text):
        return 'jewelry'
    if re.search(r'\b(handbags?|shoulder bag|tote bag|crossbody bag|túi xách)\b', text):
        return 'handbag'
    if re.search(r'\b(perfume|fragrance|eau de parfum|eau de toilette|nước hoa)\b', text):
        return 'perfume'
    return None


def validate_handbag_identity(product, root, required_views=('front',)):
    """Authenticate facts and local research references; visual truth still needs QA."""
    if product_type(product, legacy_default=False) != 'handbag':
        raise ValueError('Handbag identity requires explicit product_type=handbag')
    if any(product.get(k) for k in ('scent_assessment', 'scent_notes', 'note_tiers')):
        raise ValueError('Handbag identity cannot contain perfume scent facts')
    refs = product.get('references'); facts = product.get('identity')
    if not isinstance(refs, list) or not refs or not isinstance(facts, dict):
        raise ValueError('Handbag identity and source references required')
    indexed = {}; views = set(); root = Path(root).resolve()
    for ref in refs:
        if not isinstance(ref, dict):
            raise ValueError('Reference must be an object')
        key = ref.get('id')
        if not isinstance(key, str) or not key.strip() or key in indexed:
            raise ValueError('Unique handbag reference IDs required')
        url = urlparse(str(ref.get('url', '')))
        if url.scheme not in ('https', 'http') or not url.netloc or not ref.get('creator'):
            raise ValueError('Reference URL and creator required')
        if ref.get('permitted_use') not in ('reference_only', 'licensed_reuse', 'user_supplied'):
            raise ValueError('Reference permitted_use required')
        if ref['permitted_use'] != 'reference_only' and not ref.get('rights_evidence'):
            raise ValueError('Reusable reference needs explicit rights evidence')
        path = (root / ref.get('path', '')).resolve()
        if not path.is_relative_to(root) or not path.is_file():
            raise ValueError('Reference must be an existing local project file')
        if hashlib.sha256(path.read_bytes()).hexdigest() != ref.get('sha256'):
            raise ValueError('Handbag reference bytes changed')
        from PIL import Image
        try:
            with Image.open(path) as image:
                image.verify()
        except (OSError, ValueError) as exc:
            raise ValueError('Reference must decode as an image') from exc
        if not isinstance(ref.get('views'), list) or not ref['views'] or any(not isinstance(v, str) for v in ref['views']):
            raise ValueError('Reference view coverage required')
        views.update(ref['views']); indexed[key] = ref
    if not set(required_views) <= views:
        raise ValueError('Handbag references do not cover requested views: ' + ', '.join(sorted(set(required_views) - views)))
    for field in IDENTITY_FIELDS:
        fact = facts.get(field)
        if not isinstance(fact, dict) or not isinstance(fact.get('value'), str) or not fact['value'].strip():
            raise ValueError('Missing exact handbag identity field: ' + field)
        if fact.get('status') == 'unknown':
            if field in ('brand', 'model', 'variant', 'material', 'color') or fact['value'].casefold() != 'unknown' or fact.get('reference_ids') != []:
                raise ValueError('Critical identity must be sourced; optional unknown facts must be explicit: ' + field)
            continue
        ids = fact.get('reference_ids')
        if not isinstance(ids, list) or not ids or any(not isinstance(x, str) or x not in indexed for x in ids):
            raise ValueError('Handbag fact needs authenticated references: ' + field)
    return product


def validate_jewelry_identity(product, root, required_views=('front',)):
    """Authenticate facts and local research references; visual truth still needs QA."""
    if product_type(product, legacy_default=False) != 'jewelry':
        raise ValueError('Jewelry identity requires explicit product_type=jewelry')
    if any(k in product for k in ('scent_assessment', 'scent_notes', 'note_tiers', 'concentration', 'perfumer', 'handbag_identity')):
        raise ValueError('Jewelry identity cannot contain perfume scent facts')
    refs = product.get('references'); facts = product.get('identity')
    if not isinstance(refs, list) or not refs or not isinstance(facts, dict):
        raise ValueError('Jewelry identity and source references required')
    if set(facts) - set(JEWELRY_IDENTITY_FIELDS):
        raise ValueError('Unsupported jewelry identity facts: ' + ', '.join(sorted(set(facts) - set(JEWELRY_IDENTITY_FIELDS))))
    indexed = {}; views = set(); root = Path(root).resolve()
    for ref in refs:
        if not isinstance(ref, dict):
            raise ValueError('Reference must be an object')
        key = ref.get('id')
        if not isinstance(key, str) or not key.strip() or key in indexed:
            raise ValueError('Unique jewelry reference IDs required')
        url = urlparse(str(ref.get('url', '')))
        if url.scheme not in ('https', 'http') or not url.netloc or not ref.get('creator'):
            raise ValueError('Reference URL and creator required')
        if ref.get('permitted_use') not in ('reference_only', 'licensed_reuse', 'user_supplied'):
            raise ValueError('Reference permitted_use required')
        if ref['permitted_use'] != 'reference_only' and not ref.get('rights_evidence'):
            raise ValueError('Reusable reference needs explicit rights evidence')
        path = (root / ref.get('path', '')).resolve()
        if not path.is_relative_to(root) or not path.is_file():
            raise ValueError('Reference must be an existing local project file')
        if hashlib.sha256(path.read_bytes()).hexdigest() != ref.get('sha256'):
            raise ValueError('Jewelry reference bytes changed')
        from PIL import Image
        try:
            with Image.open(path) as image:
                image.verify()
        except (OSError, ValueError) as exc:
            raise ValueError('Reference must decode as an image') from exc
        if not isinstance(ref.get('views'), list) or not ref['views'] or any(not isinstance(v, str) for v in ref['views']):
            raise ValueError('Reference view coverage required')
        views.update(ref['views']); indexed[key] = ref
    if not set(required_views) <= views:
        raise ValueError('Jewelry references do not cover requested views: ' + ', '.join(sorted(set(required_views) - views)))
    for field in JEWELRY_IDENTITY_FIELDS:
        fact = facts.get(field)
        if not isinstance(fact, dict) or not isinstance(fact.get('value'), str) or not fact['value'].strip():
            raise ValueError('Missing exact jewelry identity field: ' + field)
        if fact.get('status') == 'unknown':
            if field in ('brand', 'model', 'variant', 'material', 'color') or fact['value'].casefold() != 'unknown' or fact.get('reference_ids') != []:
                raise ValueError('Critical identity must be sourced; optional unknown facts must be explicit: ' + field)
            continue
        if fact.get('status') not in (None, 'verified'):
            raise ValueError('Unsupported jewelry fact status: ' + field)
        ids = fact.get('reference_ids')
        if not isinstance(ids, list) or not ids or any(not isinstance(x, str) or x not in indexed for x in ids):
            raise ValueError('Jewelry fact needs authenticated references: ' + field)
    if 'jewelry_configuration' in product:
        validate_jewelry_configuration(product['jewelry_configuration'],indexed)
    return product


def validate_product_identity(product, root, required_views=('front',)):
    category = product_type(product, legacy_default=False)
    if category == 'jewelry':
        return validate_jewelry_identity(product, root, required_views)
    if category == 'handbag':
        return validate_handbag_identity(product, root, required_views)
    raise ValueError('Verified product details require handbag or jewelry identity')


JEWELRY_CONFIGURATION_REVISION='jewelry-components-r1'
JEWELRY_COMPONENTS={'chain','clasp','band','pendant','bracelet'}
def validate_jewelry_configuration(configuration, reference_ids=None):
    if not isinstance(configuration,dict) or configuration.get('revision')!=JEWELRY_CONFIGURATION_REVISION:
        raise ValueError('Versioned jewelry configuration required')
    kind=configuration.get('kind'); ids=configuration.get('kind_reference_ids')
    if kind not in {'bracelet','ring','pendant','necklace'} or not isinstance(ids,list) or not ids:
        raise ValueError('Exact sourced jewelry kind required')
    components=configuration.get('components')
    if not isinstance(components,dict) or set(components)!=JEWELRY_COMPONENTS:
        raise ValueError('Each jewelry component needs explicit included/excluded evidence')
    all_ids=list(ids)
    for name,part in components.items():
        if (not isinstance(part,dict) or type(part.get('included')) is not bool or
            not isinstance(part.get('reference_ids'),list) or not part['reference_ids'] or
            not isinstance(part.get('observation'),str) or len(part['observation'].strip())<20):
            raise ValueError('Jewelry component applicability must be source observed: '+name)
        all_ids+=part['reference_ids']
    if any(not isinstance(i,str) or not i for i in all_ids) or (reference_ids is not None and not set(all_ids)<=set(reference_ids)):
        raise ValueError('Jewelry configuration references must bind authentic originals')
    mandatory={'bracelet':'bracelet','ring':'band','pendant':'pendant','necklace':'chain'}[kind]
    if not components[mandatory]['included'] or (kind=='ring' and any(components[k]['included'] for k in ['chain','clasp','bracelet','pendant'])):
        raise ValueError('Jewelry kind and included components contradict')
    if kind!='ring' and components['band']['included']:
        raise ValueError('Nonring cannot borrow ring-band applicability')
    if kind!='bracelet' and components['bracelet']['included']:
        raise ValueError('Nonbracelet cannot borrow bracelet applicability')
    return configuration

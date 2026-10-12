"""Evidence gate for optional celebrity editorial cards; never infers endorsement."""
from urllib.parse import urlparse


def assess(record, job):
    result = dict(record or {})
    product_word = 'handbag' if job.get('product_type') == 'handbag' else 'perfume'
    result.setdefault('status', 'not_researched')
    result.setdefault('summary', f'Celebrity-use research has not been completed for this {product_word}.')
    current = not record or record.get('source_revision') == job.get('brief_revision')
    sources = result.get('sources', [])
    proof = any(s.get('kind') == 'first_person_use' and s.get('inspected') is True
                and s.get('exact_product_match') is True and s.get('evidence_excerpt')
                and s.get('published_on') and urlparse(s.get('url','')).scheme == 'https'
                for s in sources)
    verified = bool(current and result.get('status') == 'verified' and result.get('person')
                    and result.get('exact_product') and proof)
    eligible = bool(verified and result.get('portrait_rights',{}).get('commercial_use_cleared') is True
                    and result.get('portrait_rights',{}).get('evidence_url'))
    if not current:
        result.update(status='stale', summary=f'The schedule changed. Recheck this celebrity claim against the exact {product_word}.')
    elif result['status']=='verified' and not verified:
        result.update(status='needs_evidence',summary=f'A direct, dated source for this exact {product_word} is still required.')
    result.update(claim_verified=verified,production_eligible=eligible)
    return result

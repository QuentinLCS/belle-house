"""Stable, short clarification wording. No network access or automatic sends."""
import hashlib
import re

def normalize(text):
    return re.sub(r'\s+', ' ', text.strip()).casefold()

def clarification_key(file_id, product, missing_field):
    value = '\0'.join((file_id, normalize(product), normalize(missing_field)))
    return hashlib.sha256(value.encode()).hexdigest()

def comment_text(product, cell_range, key):
    templates = (
        'Could you confirm which {product} this is? A bottle photo is perfect.',
        'Which version of {product} is this? A quick photo would help.',
        'Could you share the full name or a photo of this {product}?',
    )
    template = templates[int(key[:8],16) % len(templates)]
    return f'{cell_range} — ' + template.format(product=product)

def can_send(connected_email, expected_email, known_keys, key, write_verified):
    return bool(write_verified and normalize(connected_email) == normalize(expected_email)
                and key not in known_keys)

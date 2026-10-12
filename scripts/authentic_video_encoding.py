"""Lossless transport only; original authenticated bytes remain identity authority."""
from io import BytesIO
import hashlib
from PIL import Image

REVISION = 'lossless-png-webp-r1'

def opted_in(plan):
    if 'authentic_input_encoding_revision' not in plan:
        return False
    if plan['authentic_input_encoding_revision'] != REVISION or plan.get('product_type') != 'perfume':
        raise ValueError('Unsupported authentic video encoding revision/category')
    return True

def encode(data, ref):
    if hashlib.sha256(data).hexdigest() != ref['sha256'] or len(data) >= 30*1024*1024:
        raise ValueError('Authentic source bytes changed or too large')
    with Image.open(BytesIO(data)) as im:
        w, h = im.size
        if not (300 <= w <= 6000 and 300 <= h <= 6000 and .4 <= w/h <= 2.5):
            raise ValueError('Reference image dimensions or format unsupported')
        if im.format in {'JPEG', 'PNG'}:
            return data, 'image/jpeg' if im.format == 'JPEG' else 'image/png', None
        if (im.format != 'WEBP' or ref.get('source_kind') != 'official_product'
                or getattr(im, 'n_frames', 1) != 1 or im.mode not in {'RGB', 'RGBA'}
                or im.getexif().get(274, 1) != 1):
            raise ValueError('Only static upright official RGB/RGBA WEBP authentic originals may be encoded')
        icc = im.info.get('icc_profile')
        out = BytesIO()
        im.save(out, format='PNG', **({'icc_profile': icc} if icc else {}))
        encoded = out.getvalue()
        if len(encoded) >= 30*1024*1024:
            raise ValueError('Encoded authentic reference too large')
        return encoded, 'image/png', {'revision': REVISION, 'source_path': ref['path'],
            'source_sha256': ref['sha256'], 'source_format': 'WEBP', 'transport_format': 'PNG',
            'transport_sha256': hashlib.sha256(encoded).hexdigest(), 'dimensions': [w, h],
            'mode': im.mode, 'icc_present': bool(icc), 'pixel_transform': 'none'}

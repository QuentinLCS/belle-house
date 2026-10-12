"""Isolated imports for the sourced closed-box arrangement tests.

Repository modules resolve only from this tree's scripts/. Modules absent from this small copy, and
Pillow, are explicit minimal stubs marked __stub__, so nothing falls back to another checkout.
Run under python -I so PYTHONPATH and user site-packages are ignored.
"""
import contextlib
import struct
import sys
import types
import zlib
from pathlib import Path

SCRIPTS = Path(__file__).resolve().parents[1] / 'scripts'
FIVE = {'photo_workflow_revision': 'all-items-five-r1', 'photo_set_revision': 'five-photos-r1',
        'delivery_naming_revision': 'five-photos-r1'}


class Reached(Exception):
    """Raised by the identity-bridge stub once execution has passed the closed-box gates."""


def _unused(*args, **kwargs):
    raise AssertionError('Stub reached outside its tested path')


def _require(condition, message):
    if not condition:
        raise ValueError(message)


class _Opened:
    """PNG header reader standing in for PIL.Image.open (size only)."""

    def __init__(self, path):
        data = Path(path).read_bytes()
        if data[:8] != b'\x89PNG\r\n\x1a\n':
            raise OSError('test image stub reads PNG only')
        self.size = struct.unpack('>II', data[16:24])

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False


def png(path, width, height):
    """Minimal valid RGB PNG written with the standard library only."""
    def chunk(kind, body):
        return struct.pack('>I', len(body)) + kind + body + struct.pack('>I', zlib.crc32(kind + body) & 0xffffffff)
    rows = b''.join(b'\x00' + b'\x80' * (width * 3) for _ in range(height))
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(b'\x89PNG\r\n\x1a\n' + chunk(b'IHDR', struct.pack('>IIBBBBB', width, height, 8, 2, 0, 0, 0))
                     + chunk(b'IDAT', zlib.compress(rows)) + chunk(b'IEND', b''))
    return path


STUBS = {
    'image_set_direction': dict(validate_scene_contract_r3=_unused),
    'product_types': dict(product_type=lambda record: (record or {}).get('product_type') or 'perfume'),
    'photo_set': dict(workflow_fields=lambda d: all(d.get(k) == v for k, v in FIVE.items()),
                      require_next_run_contract=lambda *args, **kwargs: None),
    'image_qa': dict(source_photo_role=lambda asset: asset.get('role'), derivation_issue=lambda root, asset: None),
    'inspiration_selection': dict(PRODUCT_POLICY='product-reference-uniqueness-r1',
                                VARIETY_POLICY='product-reference-variety-r1',
                                  preparation_lock=lambda root: contextlib.nullcontext()),
    'production_scope': dict(require_new_production=lambda *args, **kwargs: None),
    'generation_framing': dict(validate=lambda *args, **kwargs: None),
    'drive_reference_review': dict(validate=lambda *args, **kwargs: None),
    'delivery_schedule': {},
    'desktop_delivery': {},
    'drive_delivery': dict(asset_slot=lambda asset: asset['slot'], source_cleared=lambda store, asset: True),
    'desktop_prepared_delivery': dict(require=_require, require_lock=_unused, pinned=_unused, pin=_unused,
                                      read=_unused, save_new=_unused, live_projection=_unused,
                                      STATIC_TABLES=(), AUTH_TABLES=()),
    'media_qa': dict(release_ready=lambda *args: True),
    'scent_card_variants': dict(verify_card_asset=_unused),
}


def _module(name, attrs):
    module = types.ModuleType(name)
    module.__stub__ = True
    module.__dict__.update(attrs)
    sys.modules[name] = module
    return module


def install():
    """Idempotent: stub absent modules and Pillow, then resolve repository imports from SCRIPTS only."""
    for name, attrs in STUBS.items():
        if (SCRIPTS / f'{name}.py').exists():
            raise AssertionError(f'{name}.py exists in this copy; import it instead of stubbing')
        if not getattr(sys.modules.get(name), '__stub__', False):
            _module(name, attrs)
    if not getattr(sys.modules.get('PIL'), '__stub__', False):
        image = _module('PIL.Image', dict(open=_Opened))
        parts = {part: _module('PIL.' + part, {}) for part in ('ImageDraw', 'ImageFont', 'ImageOps')}
        _module('PIL', dict(Image=image, **parts))
    if str(SCRIPTS) not in sys.path:
        sys.path.insert(0, str(SCRIPTS))

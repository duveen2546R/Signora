"""Camera metadata phones write into their videos (QuickTime 'mdta' keys).

iPhones store the lens and its 35 mm-equivalent focal length (e.g. "iPhone 15 back dual wide
camera 5.96mm f/1.6", 26). Without it, board-free self-calibration has to estimate the focal length
from the body alone, which the focal-depth ambiguity lets drift: on Hi, Three and Two the two
phones, both on the same 26 mm lens, were fitted at ~900 and ~2,200-3,100 px. Read-only; files
without the keys (Android, re-encoded videos) return None and keep the default.
"""

from __future__ import annotations

import struct
from pathlib import Path

FOCAL_KEY = "com.apple.quicktime.camera.focal_length.35mm_equivalent"
LENS_KEY = "com.apple.quicktime.camera.lens_model"
MODEL_KEY = "com.apple.quicktime.model"
CONTAINERS = (b"moov", b"udta", b"trak", b"mdia", b"minf")


def _atoms(data: bytes, start: int, end: int):
    i = start
    while i + 8 <= end:
        size, kind = struct.unpack(">I4s", data[i:i + 8])
        header = 8
        if size == 1:
            size, header = struct.unpack(">Q", data[i + 8:i + 16])[0], 16
        elif size == 0:
            size = end - i
        if size < header:
            return
        yield kind, i + header, i + size
        i += size


def _metadata(data: bytes, start: int, end: int, out: dict) -> None:
    for kind, a, z in _atoms(data, start, end):
        if kind in CONTAINERS:
            _metadata(data, a, z, out)
        elif kind == b"meta":
            offset = a if data[a + 4:a + 8] in (b"hdlr", b"keys", b"ilst") else a + 4  # QuickTime vs ISO meta
            children = {k: (x, y) for k, x, y in _atoms(data, offset, z)}
            if b"keys" not in children or b"ilst" not in children:
                continue
            ka, _ = children[b"keys"]
            keys, p = [], ka + 8
            for _ in range(struct.unpack(">I", data[ka + 4:ka + 8])[0]):
                size = struct.unpack(">I", data[p:p + 4])[0]
                keys.append(data[p + 8:p + size].decode(errors="ignore"))
                p += size
            la, lz = children[b"ilst"]
            for item, ia, iz in _atoms(data, la, lz):
                index = struct.unpack(">I", item)[0] - 1
                for child, da, dz in _atoms(data, ia, iz):
                    if child != b"data" or not 0 <= index < len(keys):
                        continue
                    kind_code, value = struct.unpack(">I", data[da:da + 4])[0], data[da + 8:dz]
                    if kind_code == 1:
                        out[keys[index]] = value.decode(errors="ignore")
                    elif kind_code == 23 and len(value) == 4:
                        out[keys[index]] = struct.unpack(">f", value)[0]
                    elif kind_code in (21, 22) and len(value) in (1, 2, 4, 8):
                        out[keys[index]] = int.from_bytes(value, "big", signed=kind_code == 21)


def camera_metadata(path: str | Path) -> dict:
    """{'focal_35mm': float | None, 'lens': str | None, 'model': str | None} from a phone video."""
    data = Path(path).read_bytes()
    found: dict = {}
    try:
        _metadata(data, 0, len(data), found)
    except (struct.error, IndexError):
        found = {}
    focal = found.get(FOCAL_KEY)
    try:
        focal = float(focal) if focal is not None else None
    except (TypeError, ValueError):
        focal = None
    return {"focal_35mm": focal if focal and 10 <= focal <= 200 else None,
            "lens": found.get(LENS_KEY), "model": found.get(MODEL_KEY)}

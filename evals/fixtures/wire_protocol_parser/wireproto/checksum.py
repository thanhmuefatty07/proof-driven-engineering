from __future__ import annotations

import zlib


def compute_crc32(data: bytes | bytearray | memoryview) -> int:
    """Return unsigned 32-bit IEEE CRC32 over data."""
    return zlib.crc32(data) & 0xFFFFFFFF

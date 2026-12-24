from __future__ import annotations

from .errors import VarintError

MAX_UINT64 = (1 << 64) - 1
MAX_VARINT_BYTES = 10


def encode_varint(value: int) -> bytes:
    """Encode a non-negative uint64 using canonical unsigned LEB128."""
    if not isinstance(value, int) or isinstance(value, bool) or value < 0 or value > MAX_UINT64:
        raise VarintError(f"Varint value out of uint64 range: {value!r}")
    out = bytearray()
    remaining = value
    while True:
        byte = remaining & 0x7F
        remaining >>= 7
        if remaining:
            out.append(byte | 0x80)
        else:
            out.append(byte)
            break
    return bytes(out)


def decode_varint(buf: bytes | bytearray | memoryview, offset: int = 0) -> tuple[int, int]:
    """Decode an unsigned LEB128 varint starting at offset, returning (value, next_offset)."""
    value = 0
    shift = 0
    pos = offset
    while True:
        byte = buf[pos]
        pos += 1
        value |= (byte & 0x7F) << shift
        if (byte & 0x80) == 0:
            return value, pos
        shift += 7

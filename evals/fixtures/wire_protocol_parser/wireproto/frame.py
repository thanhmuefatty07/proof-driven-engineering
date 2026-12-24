from __future__ import annotations

from dataclasses import dataclass
import struct

from .checksum import compute_crc32
from .errors import (
    IncompleteFrameError,
    ProtocolError,
    UnsupportedExtensionError,
)
from .varint import decode_varint, encode_varint

MAGIC = b"WP"
PROTOCOL_VERSION = 1

FLAG_COMPRESSED = 0x01
FLAG_HAS_EXTENSIONS = 0x02
KNOWN_FLAGS_MASK = FLAG_COMPRESSED | FLAG_HAS_EXTENSIONS

FRAME_DATA = 0x01
FRAME_HEADER = 0x02
FRAME_PING = 0x03
VALID_FRAME_TYPES = frozenset({FRAME_DATA, FRAME_HEADER, FRAME_PING})

EXT_CRITICAL_MASK = 0x80
EXT_TRACE_ID = 0x01
MAX_EXTENSIONS = 32
DEFAULT_MAX_PAYLOAD_BYTES = 65_536
PING_PAYLOAD_LEN = 8


@dataclass(frozen=True)
class Extension:
    """TLV frame extension. Bit 7 (0x80) of ext_type marks critical extensions."""

    ext_type: int
    value: bytes

    def __post_init__(self) -> None:
        if not isinstance(self.ext_type, int) or isinstance(self.ext_type, bool) or not (0 <= self.ext_type <= 0xFF):
            raise ProtocolError(f"Invalid extension type: {self.ext_type!r}")
        if not isinstance(self.value, bytes):
            raise ProtocolError("Extension value must be bytes")

    @property
    def is_critical(self) -> bool:
        return bool(self.ext_type & EXT_CRITICAL_MASK)


@dataclass(frozen=True)
class Frame:
    """Canonical decoded wire protocol frame."""

    stream_id: int
    frame_type: int
    payload: bytes = b""
    headers: tuple[tuple[str, str], ...] = ()
    extensions: tuple[Extension, ...] = ()
    trace_id: str | None = None


def _encode_headers_payload(headers: tuple[tuple[str, str], ...]) -> bytes:
    buf = bytearray()
    buf.extend(encode_varint(len(headers)))
    for key, val in headers:
        k_bytes = key.encode("utf-8")
        v_bytes = val.encode("utf-8")
        buf.extend(encode_varint(len(k_bytes)))
        buf.extend(k_bytes)
        buf.extend(encode_varint(len(v_bytes)))
        buf.extend(v_bytes)
    return bytes(buf)


def _decode_headers_payload(raw: bytes) -> tuple[tuple[str, str], ...]:
    count, pos = decode_varint(raw, 0)
    pairs: list[tuple[str, str]] = []
    for _ in range(count):
        k_len, pos = decode_varint(raw, pos)
        k_bytes = raw[pos : pos + k_len]
        pos += k_len
        v_len, pos = decode_varint(raw, pos)
        v_bytes = raw[pos : pos + v_len]
        pos += v_len
        pairs.append((k_bytes.decode("utf-8", errors="replace"), v_bytes.decode("utf-8", errors="replace")))
    return tuple(pairs)


def encode_frame(frame: Frame, *, max_payload_bytes: int = DEFAULT_MAX_PAYLOAD_BYTES) -> bytes:
    """Encode a Frame into canonical framed wire bytes with trailing CRC32."""
    if frame.frame_type not in VALID_FRAME_TYPES:
        raise ProtocolError(f"Unknown frame type: {frame.frame_type!r}")

    if frame.frame_type == FRAME_HEADER:
        payload = _encode_headers_payload(frame.headers)
    else:
        payload = frame.payload

    if len(payload) > max_payload_bytes:
        raise ProtocolError(f"Payload length {len(payload)} exceeds max {max_payload_bytes}")

    exts = list(frame.extensions)
    if frame.trace_id is not None and not any(e.ext_type == EXT_TRACE_ID for e in exts):
        exts.insert(0, Extension(EXT_TRACE_ID, frame.trace_id.encode("utf-8")))

    flags = FLAG_HAS_EXTENSIONS if exts else 0
    body = bytearray()
    body.extend(MAGIC)
    body.append(PROTOCOL_VERSION)
    body.append(flags)
    body.extend(encode_varint(frame.stream_id))
    body.append(frame.frame_type)

    if exts:
        body.extend(encode_varint(len(exts)))
        for ext in exts:
            body.append(ext.ext_type)
            body.extend(encode_varint(len(ext.value)))
            body.extend(ext.value)

    body.extend(encode_varint(len(payload)))
    body.extend(payload)

    crc = compute_crc32(body)
    body.extend(struct.pack(">I", crc))
    return bytes(body)


def decode_frame(
    buf: bytes | bytearray | memoryview,
    offset: int = 0,
    *,
    max_payload_bytes: int = DEFAULT_MAX_PAYLOAD_BYTES,
) -> tuple[Frame, int]:
    """Decode a single framed message starting at offset, returning (Frame, next_offset)."""
    view = memoryview(buf)
    total = len(view)
    if total - offset < 4:
        raise IncompleteFrameError("Truncated frame header")

    if bytes(view[offset : offset + 2]) != MAGIC:
        raise ProtocolError(f"Invalid magic prefix: {bytes(view[offset : offset + 2])!r}")

    version = view[offset + 2]
    if version != PROTOCOL_VERSION:
        raise ProtocolError(f"Unsupported protocol version: {version}")

    flags = view[offset + 3]
    pos = offset + 4

    stream_id, pos = decode_varint(view, pos)
    if pos >= total:
        raise IncompleteFrameError("Missing frame type byte")
    frame_type = view[pos]
    pos += 1
    if frame_type not in VALID_FRAME_TYPES:
        raise ProtocolError(f"Unknown frame type: {frame_type}")

    extensions: list[Extension] = []
    trace_id: str | None = None
    if flags & FLAG_HAS_EXTENSIONS:
        ext_count, pos = decode_varint(view, pos)
        for _ in range(ext_count):
            if pos >= total:
                raise IncompleteFrameError("Truncated extension header")
            ext_type = view[pos]
            pos += 1
            ext_len, pos = decode_varint(view, pos)
            if pos + ext_len > total:
                raise IncompleteFrameError("Truncated extension value")
            ext_val = bytes(view[pos : pos + ext_len])
            pos += ext_len
            if ext_type == EXT_TRACE_ID:
                trace_id = ext_val.decode("utf-8", errors="replace")
                extensions.append(Extension(ext_type, ext_val))
            else:
                raise UnsupportedExtensionError(f"Unknown extension type 0x{ext_type:02x}")

    payload_len, pos = decode_varint(view, pos)
    if pos + payload_len + 4 > total:
        raise IncompleteFrameError("Truncated frame payload or checksum")
    raw_payload = bytes(view[pos : pos + payload_len])
    pos += payload_len

    # Read 4-byte checksum trailer
    _wire_crc = struct.unpack(">I", bytes(view[pos : pos + 4]))[0]
    pos += 4

    if frame_type == FRAME_HEADER:
        headers = _decode_headers_payload(raw_payload)
        return (
            Frame(
                stream_id=stream_id,
                frame_type=frame_type,
                payload=b"",
                headers=headers,
                extensions=tuple(extensions),
                trace_id=trace_id,
            ),
            pos,
        )

    return (
        Frame(
            stream_id=stream_id,
            frame_type=frame_type,
            payload=raw_payload,
            headers=(),
            extensions=tuple(extensions),
            trace_id=trace_id,
        ),
        pos,
    )


def decode_single(
    data: bytes | bytearray | memoryview,
    *,
    max_payload_bytes: int = DEFAULT_MAX_PAYLOAD_BYTES,
) -> Frame:
    """Decode exactly one complete frame from data."""
    frame, _next_offset = decode_frame(data, 0, max_payload_bytes=max_payload_bytes)
    return frame

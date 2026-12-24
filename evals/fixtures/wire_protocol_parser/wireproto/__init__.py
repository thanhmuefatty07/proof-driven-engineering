from __future__ import annotations

from .checksum import compute_crc32
from .errors import (
    ChecksumError,
    IncompleteFrameError,
    PayloadTooLargeError,
    ProtocolError,
    TrailingBytesError,
    UnsupportedExtensionError,
    VarintError,
)
from .frame import (
    DEFAULT_MAX_PAYLOAD_BYTES,
    EXT_CRITICAL_MASK,
    EXT_TRACE_ID,
    FLAG_COMPRESSED,
    FLAG_HAS_EXTENSIONS,
    FRAME_DATA,
    FRAME_HEADER,
    FRAME_PING,
    MAGIC,
    MAX_EXTENSIONS,
    PROTOCOL_VERSION,
    Extension,
    Frame,
    decode_frame,
    decode_single,
    encode_frame,
)
from .stream import StreamDecoder
from .varint import decode_varint, encode_varint

__all__ = [
    "ChecksumError",
    "DEFAULT_MAX_PAYLOAD_BYTES",
    "EXT_CRITICAL_MASK",
    "EXT_TRACE_ID",
    "Extension",
    "FLAG_COMPRESSED",
    "FLAG_HAS_EXTENSIONS",
    "FRAME_DATA",
    "FRAME_HEADER",
    "FRAME_PING",
    "Frame",
    "IncompleteFrameError",
    "MAGIC",
    "MAX_EXTENSIONS",
    "PROTOCOL_VERSION",
    "PayloadTooLargeError",
    "ProtocolError",
    "StreamDecoder",
    "TrailingBytesError",
    "UnsupportedExtensionError",
    "VarintError",
    "compute_crc32",
    "decode_frame",
    "decode_single",
    "decode_varint",
    "encode_frame",
    "encode_varint",
]

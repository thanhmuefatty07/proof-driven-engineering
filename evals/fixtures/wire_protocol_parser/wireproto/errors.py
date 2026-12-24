from __future__ import annotations


class ProtocolError(ValueError):
    """Base exception for wire protocol decoding or encoding violations."""


class IncompleteFrameError(ProtocolError):
    """Raised when the input buffer ends before a complete frame is available."""


class VarintError(ProtocolError):
    """Raised on invalid, overflowed, or non-canonical varint encodings."""


class ChecksumError(ProtocolError):
    """Raised when a frame CRC32 checksum does not match."""


class PayloadTooLargeError(ProtocolError):
    """Raised when a declared payload length exceeds the configured limit."""


class UnsupportedExtensionError(ProtocolError):
    """Raised when an unknown critical extension or unsupported flag is encountered."""


class TrailingBytesError(ProtocolError):
    """Raised when unexpected trailing bytes appear after a complete frame or record."""

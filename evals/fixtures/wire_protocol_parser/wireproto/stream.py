from __future__ import annotations

from .errors import IncompleteFrameError
from .frame import DEFAULT_MAX_PAYLOAD_BYTES, Frame, decode_frame


class StreamDecoder:
    """Incremental framed stream decoder supporting arbitrary chunk boundaries."""

    def __init__(self, *, max_payload_bytes: int = DEFAULT_MAX_PAYLOAD_BYTES) -> None:
        if max_payload_bytes <= 0:
            raise ValueError("max_payload_bytes must be positive")
        self.max_payload_bytes = max_payload_bytes
        self._buffer = bytearray()

    @property
    def pending_bytes(self) -> int:
        return len(self._buffer)

    def reset(self) -> None:
        self._buffer.clear()

    def feed(self, chunk: bytes | bytearray | memoryview) -> list[Frame]:
        self._buffer.extend(chunk)
        frames: list[Frame] = []
        if not self._buffer:
            return frames
        try:
            frame, consumed = decode_frame(
                self._buffer,
                0,
                max_payload_bytes=self.max_payload_bytes,
            )
            frames.append(frame)
            del self._buffer[:consumed]
        except (IncompleteFrameError, IndexError):
            self._buffer.clear()
        return frames

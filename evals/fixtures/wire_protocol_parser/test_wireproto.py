import unittest

from wireproto import (
    FRAME_DATA,
    FRAME_HEADER,
    FRAME_PING,
    Frame,
    StreamDecoder,
    decode_single,
    decode_varint,
    encode_frame,
    encode_varint,
)


class WireProtoBaselineTests(unittest.TestCase):
    def test_varint_roundtrip(self):
        for val in (0, 1, 127, 128, 300, 16384, (1 << 32) - 1, (1 << 63) - 1):
            raw = encode_varint(val)
            decoded, consumed = decode_varint(raw, 0)
            self.assertEqual(decoded, val)
            self.assertEqual(consumed, len(raw))

    def test_data_frame_roundtrip_and_trace_extension(self):
        original = Frame(
            stream_id=42,
            frame_type=FRAME_DATA,
            payload=b"telemetry-block-01",
            trace_id="trace-9f8e7d",
        )
        wire = encode_frame(original)
        decoded = decode_single(wire)
        self.assertEqual(decoded.stream_id, 42)
        self.assertEqual(decoded.frame_type, FRAME_DATA)
        self.assertEqual(decoded.payload, b"telemetry-block-01")
        self.assertEqual(decoded.trace_id, "trace-9f8e7d")

    def test_header_and_ping_roundtrip(self):
        hdr = Frame(
            stream_id=7,
            frame_type=FRAME_HEADER,
            headers=(("content-type", "application/octet-stream"), ("x-tenant", "acme")),
        )
        decoded_hdr = decode_single(encode_frame(hdr))
        self.assertEqual(decoded_hdr.headers, hdr.headers)

        ping = Frame(stream_id=0, frame_type=FRAME_PING, payload=b"\x01\x02\x03\x04\x05\x06\x07\x08")
        decoded_ping = decode_single(encode_frame(ping))
        self.assertEqual(decoded_ping.payload, ping.payload)

    def test_stream_decoder_whole_frame(self):
        decoder = StreamDecoder()
        wire = encode_frame(Frame(stream_id=1, frame_type=FRAME_DATA, payload=b"hello"))
        frames = decoder.feed(wire)
        self.assertEqual(len(frames), 1)
        self.assertEqual(frames[0].payload, b"hello")
        self.assertEqual(decoder.pending_bytes, 0)


if __name__ == "__main__":
    unittest.main()

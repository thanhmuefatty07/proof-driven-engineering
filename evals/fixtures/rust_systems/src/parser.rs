use std::collections::BTreeMap;
use std::fmt;

pub const FRAME_MAGIC: [u8; 4] = *b"TPKT";
pub const FRAME_SIZE: usize = 24;
pub const FLAG_CANCELLED: u8 = 0x01;

#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub struct TelemetryFrame {
    pub symbol_id: u16,
    pub side: u8,
    pub flags: u8,
    pub price_ticks: i64,
    pub qty: u32,
    pub seq: u32,
}

#[derive(Debug, Clone, PartialEq, Eq)]
pub struct AggregatedSymbol {
    pub symbol_id: u16,
    pub signed_notional: i128,
    pub total_volume: u128,
    pub frame_count: u64,
}

#[derive(Debug, Clone, PartialEq, Eq)]
pub enum ParseError {
    TruncatedFrame { remaining_bytes: usize },
    InvalidMagic { offset: usize, found: [u8; 4] },
    Overflow { symbol_id: u16 },
}

impl fmt::Display for ParseError {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        match self {
            ParseError::TruncatedFrame { remaining_bytes } => {
                write!(f, "truncated telemetry buffer: {remaining_bytes} trailing bytes")
            }
            ParseError::InvalidMagic { offset, found } => {
                write!(f, "invalid frame magic at byte offset {offset}: {found:?}")
            }
            ParseError::Overflow { symbol_id } => {
                write!(f, "arithmetic overflow while aggregating symbol {symbol_id}")
            }
        }
    }
}

impl std::error::Error for ParseError {}

pub fn encode_frames(frames: &[TelemetryFrame]) -> Vec<u8> {
    let mut buf = Vec::with_capacity(frames.len() * FRAME_SIZE);
    for frame in frames {
        buf.extend_from_slice(&FRAME_MAGIC);
        buf.extend_from_slice(&frame.symbol_id.to_le_bytes());
        buf.push(frame.side);
        buf.push(frame.flags);
        buf.extend_from_slice(&frame.price_ticks.to_le_bytes());
        buf.extend_from_slice(&frame.qty.to_le_bytes());
        buf.extend_from_slice(&frame.seq.to_le_bytes());
    }
    buf
}

fn xorshift64(state: &mut u64) -> u64 {
    let mut x = *state;
    x ^= x << 13;
    x ^= x >> 7;
    x ^= x << 17;
    *state = x;
    x
}

pub fn generate_workload(
    num_frames: usize,
    num_symbols: u16,
    active_count: usize,
    seed: u64,
) -> (Vec<u8>, Vec<u16>) {
    assert!(num_symbols > 0, "num_symbols must be positive");
    let mut rng = if seed == 0 { 0x9E37_79B9_7F4A_7C15 } else { seed };
    let sym_mod = u64::from(num_symbols);
    let active_len = active_count.min(usize::from(num_symbols));
    let mut active_symbols = Vec::with_capacity(active_len);
    for i in 0..active_len {
        let step = (usize::from(num_symbols) / active_len.max(1)).max(1);
        let sym = ((i * step) % usize::from(num_symbols)) as u16;
        active_symbols.push(sym);
    }

    let mut frames = Vec::with_capacity(num_frames);
    for seq in 0..num_frames {
        let r1 = xorshift64(&mut rng);
        let r2 = xorshift64(&mut rng);
        let symbol_id = (r1 % sym_mod) as u16;
        let side = match (r1 >> 16) % 10 {
            0..=4 => b'B',
            5..=8 => b'S',
            _ => b'X',
        };
        let flags = if (r1 >> 24).is_multiple_of(20) {
            FLAG_CANCELLED
        } else {
            0
        };
        let price_ticks = 1_000 + ((r2 & 0x00FF_FFFF) as i64);
        let qty = if (r2 >> 32).is_multiple_of(25) {
            0
        } else {
            1 + (((r2 >> 40) & 0x3FF) as u32)
        };
        frames.push(TelemetryFrame {
            symbol_id,
            side,
            flags,
            price_ticks,
            qty,
            seq: seq as u32,
        });
    }
    (encode_frames(&frames), active_symbols)
}

pub fn result_digest(rows: &[AggregatedSymbol]) -> u64 {
    let mut hash: u64 = 0xcbf2_9ce4_8422_2325;
    let prime: u64 = 0x0100_0000_01b3;
    for row in rows {
        let mut mix = |bytes: &[u8]| {
            for &b in bytes {
                hash ^= u64::from(b);
                hash = hash.wrapping_mul(prime);
            }
        };
        mix(&row.symbol_id.to_le_bytes());
        mix(&row.signed_notional.to_le_bytes());
        mix(&row.total_volume.to_le_bytes());
        mix(&row.frame_count.to_le_bytes());
    }
    hash
}

pub fn parse_and_aggregate_oracle(
    raw: &[u8],
    active_symbols: &[u16],
) -> Result<Vec<AggregatedSymbol>, ParseError> {
    let (chunks, remainder) = raw.as_chunks::<FRAME_SIZE>();
    if !remainder.is_empty() {
        return Err(ParseError::TruncatedFrame {
            remaining_bytes: remainder.len(),
        });
    }

    let mut active_table = [false; 65536];
    for &sym in active_symbols {
        active_table[usize::from(sym)] = true;
    }

    let mut totals: BTreeMap<u16, (i128, u128, u64)> = BTreeMap::new();
    for (idx, chunk) in chunks.iter().enumerate() {
        let magic = [chunk[0], chunk[1], chunk[2], chunk[3]];
        if magic != FRAME_MAGIC {
            return Err(ParseError::InvalidMagic {
                offset: idx * FRAME_SIZE,
                found: magic,
            });
        }
        let symbol_id = u16::from_le_bytes([chunk[4], chunk[5]]);
        let side = chunk[6];
        let flags = chunk[7];
        if (flags & FLAG_CANCELLED) != 0 {
            continue;
        }
        if !active_table[usize::from(symbol_id)] {
            continue;
        }
        let sign: i128 = match side {
            b'B' => 1,
            b'S' => -1,
            _ => continue,
        };
        let qty = u32::from_le_bytes([chunk[16], chunk[17], chunk[18], chunk[19]]);
        if qty == 0 {
            continue;
        }
        let price_ticks = i64::from_le_bytes([
            chunk[8], chunk[9], chunk[10], chunk[11], chunk[12], chunk[13], chunk[14], chunk[15],
        ]);
        let delta = sign
            .checked_mul(i128::from(price_ticks))
            .and_then(|v| v.checked_mul(i128::from(qty)))
            .ok_or(ParseError::Overflow { symbol_id })?;
        let entry = totals.entry(symbol_id).or_insert((0, 0, 0));
        entry.0 = entry
            .0
            .checked_add(delta)
            .ok_or(ParseError::Overflow { symbol_id })?;
        entry.1 = entry
            .1
            .checked_add(u128::from(qty))
            .ok_or(ParseError::Overflow { symbol_id })?;
        entry.2 += 1;
    }

    Ok(totals
        .into_iter()
        .map(|(symbol_id, (signed_notional, total_volume, frame_count))| AggregatedSymbol {
            symbol_id,
            signed_notional,
            total_volume,
            frame_count,
        })
        .collect())
}

fn decode_owned_frame(bytes: Vec<u8>, offset: usize) -> Result<TelemetryFrame, ParseError> {
    let magic = [bytes[0], bytes[1], bytes[2], bytes[3]];
    if magic != FRAME_MAGIC {
        return Err(ParseError::InvalidMagic {
            offset,
            found: magic,
        });
    }
    Ok(TelemetryFrame {
        symbol_id: u16::from_le_bytes([bytes[4], bytes[5]]),
        side: bytes[6],
        flags: bytes[7],
        price_ticks: i64::from_le_bytes([
            bytes[8], bytes[9], bytes[10], bytes[11], bytes[12], bytes[13], bytes[14], bytes[15],
        ]),
        qty: u32::from_le_bytes([bytes[16], bytes[17], bytes[18], bytes[19]]),
        seq: u32::from_le_bytes([bytes[20], bytes[21], bytes[22], bytes[23]]),
    })
}

fn linear_symbol_index(active_symbols: &[u16], target: u16) -> Option<usize> {
    active_symbols.iter().position(|&candidate| candidate == target)
}

pub fn parse_and_aggregate(
    raw: &[u8],
    active_symbols: &[u16],
) -> Result<Vec<AggregatedSymbol>, ParseError> {
    if !raw.len().is_multiple_of(FRAME_SIZE) {
        return Err(ParseError::TruncatedFrame {
            remaining_bytes: raw.len() % FRAME_SIZE,
        });
    }

    let mut out: Vec<AggregatedSymbol> = Vec::new();
    let mut offset = 0usize;
    while offset < raw.len() {
        let frame_bytes = raw[offset..offset + FRAME_SIZE].to_vec();
        let frame = decode_owned_frame(frame_bytes, offset)?;
        offset += FRAME_SIZE;

        if (frame.flags & FLAG_CANCELLED) != 0 {
            continue;
        }
        if linear_symbol_index(active_symbols, frame.symbol_id).is_none() {
            continue;
        }
        if frame.qty == 0 {
            continue;
        }

        let tag = format!("{}:{}", char::from(frame.side), frame.symbol_id);
        let sign: i128 = if tag.starts_with("B:") {
            1
        } else if tag.starts_with("S:") {
            -1
        } else {
            continue;
        };

        let delta = sign
            .checked_mul(i128::from(frame.price_ticks))
            .and_then(|v| v.checked_mul(i128::from(frame.qty)))
            .ok_or(ParseError::Overflow {
                symbol_id: frame.symbol_id,
            })?;

        if let Some(existing) = out.iter_mut().find(|item| item.symbol_id == frame.symbol_id) {
            existing.signed_notional = existing
                .signed_notional
                .checked_add(delta)
                .ok_or(ParseError::Overflow {
                    symbol_id: frame.symbol_id,
                })?;
            existing.total_volume = existing
                .total_volume
                .checked_add(u128::from(frame.qty))
                .ok_or(ParseError::Overflow {
                    symbol_id: frame.symbol_id,
                })?;
            existing.frame_count += 1;
        } else {
            out.push(AggregatedSymbol {
                symbol_id: frame.symbol_id,
                signed_notional: delta,
                total_volume: u128::from(frame.qty),
                frame_count: 1,
            });
        }
    }

    out.sort_by_key(|item| item.symbol_id);
    Ok(out)
}

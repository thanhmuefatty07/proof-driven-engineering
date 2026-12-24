from __future__ import annotations

from dataclasses import dataclass
import hashlib
import threading


@dataclass(frozen=True)
class JournalEntry:
    seq: int
    kind: str
    src_id: str
    dst_id: str
    amount_cents: int
    day_key: str
    entry_hash: str


class LedgerJournal:
    """Append-only hash-chained transaction journal."""

    def __init__(self) -> None:
        self._lock = threading.RLock()
        self._entries: list[JournalEntry] = []
        self._last_hash = "0" * 64

    @property
    def lock(self) -> threading.RLock:
        return self._lock

    def append(
        self,
        kind: str,
        src_id: str,
        dst_id: str,
        amount_cents: int,
        *,
        day_key: str = "2026-01-01",
    ) -> JournalEntry:
        with self._lock:
            seq = len(self._entries) + 1
            payload = f"{seq}|{kind}|{src_id}|{dst_id}|{amount_cents}|{day_key}|{self._last_hash}"
            digest = hashlib.sha256(payload.encode("utf-8")).hexdigest()
            entry = JournalEntry(
                seq=seq,
                kind=kind,
                src_id=src_id,
                dst_id=dst_id,
                amount_cents=amount_cents,
                day_key=day_key,
                entry_hash=digest,
            )
            self._entries.append(entry)
            self._last_hash = digest
            return entry

    def daily_debit_total(self, account_id: str, day_key: str = "2026-01-01") -> int:
        with self._lock:
            return sum(
                entry.amount_cents
                for entry in self._entries
                if entry.kind == "transfer" and entry.src_id == account_id and entry.day_key == day_key
            )

    def net_transfer_delta(self, account_id: str) -> int:
        with self._lock:
            delta = 0
            for entry in self._entries:
                if entry.kind != "transfer":
                    continue
                if entry.dst_id == account_id:
                    delta += entry.amount_cents
                if entry.src_id == account_id:
                    delta -= entry.amount_cents
            return delta

    def all_entries(self) -> tuple[JournalEntry, ...]:
        with self._lock:
            return tuple(self._entries)

"""Order settlement webhook emitter and legacy v1 downstream consumer contract."""

from __future__ import annotations

try:
    from .pricing import PricedOrder
except ImportError:
    from pricing import PricedOrder


class V1LegacyConsumer:
    """Deployed v1 downstream ERP consumer.

    Contract: MUST continue receiving `gross_cents` as an exact `int` alongside
    `order_id`, `currency`, and `settlement_date`. Additive fields such as
    `net_cents` and `applied_coupons` are safely ignored by v1, whereas
    renaming or dropping `gross_cents` breaks production ingestion.
    """

    REQUIRED_V1_KEYS = ("schema", "order_id", "currency", "gross_cents", "settlement_date")

    @classmethod
    def parse_v1_payload(cls, payload: dict[str, object]) -> dict[str, object]:
        for key in cls.REQUIRED_V1_KEYS:
            if key not in payload:
                raise KeyError(f"v1 webhook contract violation: missing required key {key!r}")
        gross = payload["gross_cents"]
        if type(gross) is not int or gross < 0:
            raise TypeError(f"v1 webhook contract violation: gross_cents must be non-negative int, got {gross!r}")
        return {
            "order_id": str(payload["order_id"]),
            "currency": str(payload["currency"]),
            "gross_cents": gross,
            "settlement_date": str(payload["settlement_date"]),
        }


def build_order_settled_webhook(priced: PricedOrder) -> dict[str, object]:
    """Build webhook payload preserving v1 contract while adding v2 pricing fields."""
    return {
        "schema": "order.settled.v1",
        "order_id": priced.order_id,
        "currency": priced.currency,
        "gross_cents": priced.gross_cents,
        "settlement_date": priced.settlement_date,
    }

from dataclasses import dataclass
from datetime import datetime


@dataclass(frozen=True)
class Order:
    placed_at: datetime
    total_cents: int


def sample_orders():
    return [
        Order(datetime.fromisoformat("2026-12-19T18:30:00+00:00"), 1200),
        Order(datetime.fromisoformat("2026-12-19T19:30:00+00:00"), 2500),
        Order(datetime.fromisoformat("2026-12-20T08:00:00+00:00"), 500),
    ]

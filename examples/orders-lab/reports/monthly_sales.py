from datetime import date
from zoneinfo import ZoneInfo

from orders.repository import Order


def monthly_sales(orders: list[Order], month: date, zone: ZoneInfo) -> int:
    total = 0
    for order in orders:
        local = order.placed_at.astimezone(zone)
        if (local.year, local.month) == (month.year, month.month):
            total += order.total_cents
    return total

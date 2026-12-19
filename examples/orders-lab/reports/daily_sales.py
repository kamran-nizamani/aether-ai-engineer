from datetime import date
from zoneinfo import ZoneInfo

from core.clock import business_day
from orders.repository import Order


def daily_sales(orders: list[Order], day: date, zone: ZoneInfo) -> int:
    return sum(order.total_cents for order in orders if business_day(order.placed_at, zone) == day)

from datetime import date
from zoneinfo import ZoneInfo

from orders.repository import sample_orders
from reports.daily_sales import daily_sales


def dashboard(day: date):
    zone = ZoneInfo("Asia/Karachi")
    return {"day": day.isoformat(), "sales_cents": daily_sales(sample_orders(), day, zone)}

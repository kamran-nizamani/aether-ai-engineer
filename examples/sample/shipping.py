def shipping_total(weight, price_per_kg):
    """Return the shipping price in the current currency."""
    return int(weight * price_per_kg)

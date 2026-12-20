from services.orders.app import Item, order_total_cents


def test_bulk_order_total() -> None:
    assert order_total_cents([Item(sku="a", qty=100, price_cents=5)]) == 500

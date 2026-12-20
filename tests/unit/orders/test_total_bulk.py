from services.orders.app import Item, total_cents


def test_bulk_order_total() -> None:
    assert total_cents([Item(sku="a", qty=100, price_cents=5)]) == 500

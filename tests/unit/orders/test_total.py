from services.orders.app import Item, order_total_cents


def test_total_multiplies_quantity_by_price() -> None:
    items = [Item(sku="a", qty=2, price_cents=150), Item(sku="b", qty=1, price_cents=99)]

    assert order_total_cents(items) == 399


def test_free_items_do_not_change_the_total() -> None:
    items = [Item(sku="a", qty=3, price_cents=0), Item(sku="b", qty=1, price_cents=10)]

    assert order_total_cents(items) == 10

from django.db import transaction
from django.utils import timezone

from .models import Order, SalesRecord


@transaction.atomic
def synchronize_order_sales(order, previous_status):
    """Keep generated sales aligned with a completed order and its items."""
    order = Order.objects.select_for_update().get(pk=order.pk)

    if order.status != Order.STATUS_COMPLETED:
        SalesRecord.objects.filter(order_item__order=order).delete()
        if order.completed_at is not None:
            order.completed_at = None
            order.save(update_fields=['completed_at', 'updated_at'])
        return

    if previous_status != Order.STATUS_COMPLETED:
        order.completed_at = timezone.localdate()
        order.save(update_fields=['completed_at', 'updated_at'])
    elif order.completed_at is None:
        return

    for item in order.items.select_related('product').all():
        SalesRecord.objects.update_or_create(
            order_item=item,
            defaults={
                'owner': order.owner,
                'product': item.product,
                'product_name': item.product.product_name,
                'category': item.product.category,
                'quantity': item.quantity,
                'unit_price': item.unit_price,
                'unit_cost': (
                    item.unit_cost
                    if item.unit_cost is not None
                    else item.product.cost_price
                ),
                'sale_date': order.completed_at,
            },
        )

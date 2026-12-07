from django.db import migrations


def backfill_completed_orders(apps, schema_editor):
    Order = apps.get_model('dashboard', 'Order')
    SalesRecord = apps.get_model('dashboard', 'SalesRecord')
    database = schema_editor.connection.alias

    completed_orders = (
        Order.objects.using(database)
        .filter(status='Completed')
        .prefetch_related('items__product')
    )
    for order in completed_orders:
        if order.completed_at is None:
            order.completed_at = order.order_date
            order.save(using=database, update_fields=['completed_at'])

        for item in order.items.all():
            if item.unit_cost is None:
                item.unit_cost = item.product.cost_price
                item.save(using=database, update_fields=['unit_cost'])

            SalesRecord.objects.using(database).get_or_create(
                order_item_id=item.pk,
                defaults={
                    'owner_id': order.owner_id,
                    'product_id': item.product_id,
                    'product_name': item.product.product_name,
                    'category': item.product.category,
                    'quantity': item.quantity,
                    'unit_price': item.unit_price,
                    'unit_cost': item.unit_cost,
                    'sale_date': order.completed_at,
                },
            )


class Migration(migrations.Migration):

    dependencies = [
        ('dashboard', '0011_order_completion_sales'),
    ]

    operations = [
        migrations.RunPython(
            backfill_completed_orders,
            reverse_code=migrations.RunPython.noop,
        ),
    ]

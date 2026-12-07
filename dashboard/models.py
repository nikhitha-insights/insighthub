from decimal import Decimal
from django.db import models
from django.db.models import Sum
from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.validators import MinValueValidator
from django.utils import timezone


class SalesRecord(models.Model):
    owner = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="sales_records"
    )

    product = models.ForeignKey(
        'Product',
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='sales_records',
    )
    order_item = models.OneToOneField(
        'OrderItem',
        on_delete=models.CASCADE,
        null=True,
        blank=True,
        related_name='sales_record',
    )
    product_name = models.CharField(max_length=150)
    category = models.CharField(max_length=100)
    quantity = models.IntegerField()

    unit_price = models.DecimalField(
        max_digits=10,
        decimal_places=2
    )

    unit_cost = models.DecimalField(
        max_digits=10,
        decimal_places=2
    )

    sale_date = models.DateField()

    def clean(self):
        super().clean()
        if self.quantity is not None and self.quantity < 1:
            raise ValidationError({'quantity': 'Quantity must be at least 1.'})
        if self.unit_price is not None and self.unit_price < Decimal('0'):
            raise ValidationError({'unit_price': 'Unit price cannot be negative.'})
        if self.unit_cost is not None and self.unit_cost < Decimal('0'):
            raise ValidationError({'unit_cost': 'Unit cost cannot be negative.'})
        if (
            self.owner_id
            and self.product_id
            and self.owner_id != self.product.owner_id
        ):
            raise ValidationError({
                'product': 'The product and sale must belong to the same owner.'
            })
        if self.order_item_id:
            order_item = self.order_item
            if (
                self.owner_id != order_item.order.owner_id
                or self.product_id != order_item.product_id
            ):
                raise ValidationError({
                    'order_item': 'The sale must match its order item and owner.'
                })
            if (
                order_item.order.status != Order.STATUS_COMPLETED
                or order_item.order.completed_at is None
            ):
                raise ValidationError({
                    'order_item': 'Only completed orders can create sales records.'
                })

    def save(self, *args, **kwargs):
        self.clean()
        super().save(*args, **kwargs)

    @property
    def total_sales(self):
        return self.quantity * self.unit_price

    @property
    def profit(self):
        return (self.unit_price - self.unit_cost) * self.quantity

    def __str__(self):
        return self.product_name


class BusinessProfile(models.Model):
    owner = models.OneToOneField(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="business_profile"
    )

    company_name = models.CharField(max_length=200)

    profile_image = models.ImageField(
        upload_to='profile_images/',
        blank=True,
        null=True
    )

    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return self.company_name


class Supplier(models.Model):
    """Supplier or vendor associated with a business owner."""

    owner = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="suppliers"
    )
    supplier_name = models.CharField(max_length=150)
    contact_person = models.CharField(max_length=150, blank=True)
    email = models.EmailField(blank=True)
    phone_number = models.CharField(max_length=30, blank=True)
    address = models.TextField(blank=True)
    company_name = models.CharField(max_length=150, blank=True)
    notes = models.TextField(blank=True)
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['supplier_name', '-id']

    def __str__(self):
        return self.supplier_name


class Product(models.Model):
    """Catalogue product belonging to a specific business owner."""

    LOW_STOCK_THRESHOLD = 10

    owner = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="products"
    )
    supplier = models.ForeignKey(
        Supplier,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="products"
    )
    product_name = models.CharField(max_length=150)
    category = models.CharField(max_length=100)
    description = models.TextField(blank=True)
    unit_price = models.DecimalField(
        max_digits=10,
        decimal_places=2,
        validators=[MinValueValidator(0.01)]
    )
    cost_price = models.DecimalField(
        max_digits=10,
        decimal_places=2,
        validators=[MinValueValidator(0)]
    )
    stock_quantity = models.PositiveIntegerField(default=0)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['-created_at', '-id']

    @property
    def stock_status(self):
        if self.stock_quantity == 0:
            return 'Out of Stock'
        if self.stock_quantity <= self.LOW_STOCK_THRESHOLD:
            return 'Low Stock'
        return 'In Stock'

    @property
    def stock_status_key(self):
        if self.stock_quantity == 0:
            return 'out'
        if self.stock_quantity <= self.LOW_STOCK_THRESHOLD:
            return 'low'
        return 'in'

    @property
    def unit_profit(self):
        return self.unit_price - self.cost_price

    @property
    def profit_margin(self):
        if self.unit_price and self.unit_price > Decimal('0'):
            return round(float((self.unit_profit / self.unit_price) * 100), 1)
        return 0.0

    def clean(self):
        super().clean()
        if (
            self.owner_id
            and self.supplier_id
            and self.owner_id != self.supplier.owner_id
        ):
            raise ValidationError({
                'supplier': 'The supplier and product must belong to the same owner.'
            })

    def __str__(self):
        return self.product_name


class Order(models.Model):
    """Customer order containing one or more OrderItem rows."""

    STATUS_PENDING = 'Pending'
    STATUS_PROCESSING = 'Processing'
    STATUS_COMPLETED = 'Completed'
    STATUS_CANCELLED = 'Cancelled'

    STATUS_CHOICES = [
        (STATUS_PENDING, 'Pending'),
        (STATUS_PROCESSING, 'Processing'),
        (STATUS_COMPLETED, 'Completed'),
        (STATUS_CANCELLED, 'Cancelled'),
    ]

    owner = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='orders',
    )
    customer_name = models.CharField(max_length=150)
    customer_email = models.EmailField(blank=True)
    customer_phone = models.CharField(max_length=30, blank=True)
    order_date = models.DateField(default=timezone.localdate)
    total_amount = models.DecimalField(
        max_digits=12,
        decimal_places=2,
        default=Decimal('0.00'),
    )
    status = models.CharField(
        max_length=20,
        choices=STATUS_CHOICES,
        default=STATUS_PENDING,
    )
    completed_at = models.DateField(null=True, blank=True)
    notes = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['-order_date', '-id']

    @property
    def status_key(self):
        return self.status.lower()

    def recalculate_total(self):
        total = self.items.aggregate(total=Sum('subtotal'))['total'] or Decimal('0.00')
        self.total_amount = total
        self.save(update_fields=['total_amount', 'updated_at'])
        return total

    def __str__(self):
        return f"Order #{self.id} - {self.customer_name}"


class OrderItem(models.Model):
    """Individual line item belonging to an Order."""

    order = models.ForeignKey(
        Order,
        on_delete=models.CASCADE,
        related_name='items',
    )
    product = models.ForeignKey(
        Product,
        on_delete=models.PROTECT,
        related_name='order_items',
    )
    quantity = models.PositiveIntegerField(validators=[MinValueValidator(1)])
    unit_price = models.DecimalField(
        max_digits=10,
        decimal_places=2,
        validators=[MinValueValidator(0.01)],
    )
    unit_cost = models.DecimalField(
        max_digits=10,
        decimal_places=2,
        null=True,
        blank=True,
        validators=[MinValueValidator(0)],
    )
    subtotal = models.DecimalField(
        max_digits=12,
        decimal_places=2,
        default=Decimal('0.00'),
    )

    def clean(self):
        super().clean()
        if (
            self.order_id
            and self.product_id
            and self.order.owner_id != self.product.owner_id
        ):
            raise ValidationError({
                'product': 'The product and order must belong to the same owner.'
            })

    def save(self, *args, **kwargs):
        self.clean()
        if self._state.adding or self.unit_cost is None:
            self.unit_cost = self.product.cost_price
        elif self.pk:
            old_product_id = type(self).objects.filter(pk=self.pk).values_list(
                'product_id', flat=True
            ).first()
            if old_product_id != self.product_id:
                self.unit_cost = self.product.cost_price
        self.subtotal = Decimal(self.quantity) * Decimal(self.unit_price)
        super().save(*args, **kwargs)

    def __str__(self):
        return f"{self.product.product_name} x {self.quantity}"
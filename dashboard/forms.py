import re
from decimal import Decimal
from django import forms
from django.forms import BaseInlineFormSet, inlineformset_factory
from .models import SalesRecord, BusinessProfile, Product, Supplier, Order, OrderItem


def _validate_phone_string(phone):
    """Validate optional phone numbers containing 7 to 15 digits."""
    phone = (phone or '').strip()
    if not phone:
        return ''
    if not re.fullmatch(r'[+\d\s().-]+', phone):
        raise forms.ValidationError("Phone number may only contain digits, spaces, +, -, and parentheses.")
    digits = re.sub(r'\D', '', phone)
    if not (7 <= len(digits) <= 15):
        raise forms.ValidationError("Phone number must contain between 7 and 15 digits.")
    return phone


class SalesRecordForm(forms.ModelForm):

    class Meta:
        model = SalesRecord

        fields = [
            'product_name',
            'category',
            'quantity',
            'unit_price',
            'unit_cost',
            'sale_date'
        ]

    def clean_quantity(self):
        quantity = self.cleaned_data.get('quantity')
        if quantity is not None and quantity < 1:
            raise forms.ValidationError("Quantity must be at least 1.")
        return quantity

    def clean_unit_price(self):
        unit_price = self.cleaned_data.get('unit_price')
        if unit_price is not None and unit_price <= Decimal('0'):
            raise forms.ValidationError("Unit price must be greater than 0.")
        return unit_price

    def clean_unit_cost(self):
        unit_cost = self.cleaned_data.get('unit_cost')
        if unit_cost is not None and unit_cost < Decimal('0'):
            raise forms.ValidationError("Unit cost cannot be negative.")
        return unit_cost


class ProductForm(forms.ModelForm):
    """Form for creating and editing catalogue products."""

    class Meta:
        model = Product
        fields = [
            'product_name',
            'category',
            'supplier',
            'description',
            'unit_price',
            'cost_price',
            'stock_quantity',
        ]
        widgets = {
            'product_name': forms.TextInput(attrs={'placeholder': 'e.g. Handmade Rose Bouquet'}),
            'category': forms.TextInput(attrs={'placeholder': 'e.g. Crochet Flowers'}),
            'description': forms.Textarea(attrs={'rows': 3, 'placeholder': 'Optional product description, materials, or notes...'}),
            'unit_price': forms.NumberInput(attrs={'min': '0.01', 'step': '0.01', 'placeholder': '0.00'}),
            'cost_price': forms.NumberInput(attrs={'min': '0', 'step': '0.01', 'placeholder': '0.00'}),
            'stock_quantity': forms.NumberInput(attrs={'min': '0', 'step': '1', 'placeholder': '0'}),
        }

    def __init__(self, *args, user=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['supplier'].required = False
        self.fields['supplier'].empty_label = 'No supplier (optional)'
        if user is not None:
            self.fields['supplier'].queryset = Supplier.objects.filter(owner=user).order_by('supplier_name')
        else:
            self.fields['supplier'].queryset = Supplier.objects.none()

    def clean_product_name(self):
        name = (self.cleaned_data.get('product_name') or '').strip()
        if not name:
            raise forms.ValidationError("Please enter a product name.")
        return name

    def clean_category(self):
        category = (self.cleaned_data.get('category') or '').strip()
        if not category:
            raise forms.ValidationError("Please enter a category.")
        return category

    def clean_unit_price(self):
        price = self.cleaned_data.get('unit_price')
        if price is None or price <= Decimal('0'):
            raise forms.ValidationError("Unit price must be greater than 0.")
        return price

    def clean_cost_price(self):
        cost = self.cleaned_data.get('cost_price')
        if cost is None or cost < Decimal('0'):
            raise forms.ValidationError("Cost price cannot be negative.")
        return cost

    def clean_stock_quantity(self):
        qty = self.cleaned_data.get('stock_quantity')
        if qty is None or qty < 0:
            raise forms.ValidationError("Stock quantity cannot be negative.")
        return qty


class SupplierForm(forms.ModelForm):
    """Form for creating and editing business suppliers."""

    class Meta:
        model = Supplier
        fields = [
            'supplier_name',
            'contact_person',
            'email',
            'phone_number',
            'company_name',
            'address',
            'notes',
            'is_active',
        ]
        widgets = {
            'supplier_name': forms.TextInput(attrs={'placeholder': 'e.g. GreenLeaf Wholesalers'}),
            'contact_person': forms.TextInput(attrs={'placeholder': 'e.g. Rohan Mehta'}),
            'email': forms.EmailInput(attrs={'placeholder': 'supplier@company.com'}),
            'phone_number': forms.TextInput(attrs={'placeholder': 'e.g. +91 98765 43210'}),
            'company_name': forms.TextInput(attrs={'placeholder': 'Registered business or company name'}),
            'address': forms.Textarea(attrs={'rows': 2, 'placeholder': 'Street, city, state, postal code'}),
            'notes': forms.Textarea(attrs={'rows': 2, 'placeholder': 'Payment terms, lead time, or notes...'}),
        }

    def clean_supplier_name(self):
        name = (self.cleaned_data.get('supplier_name') or '').strip()
        if not name:
            raise forms.ValidationError("Please enter a supplier name.")
        return name

    def clean_email(self):
        return (self.cleaned_data.get('email') or '').strip().lower()

    def clean_phone_number(self):
        return _validate_phone_string(self.cleaned_data.get('phone_number'))


class OrderForm(forms.ModelForm):
    """Form for creating and editing customer orders."""

    class Meta:
        model = Order
        fields = [
            'customer_name',
            'customer_email',
            'customer_phone',
            'order_date',
            'status',
            'notes',
        ]
        widgets = {
            'customer_name': forms.TextInput(attrs={'placeholder': 'e.g. Aarav Patel'}),
            'customer_email': forms.EmailInput(attrs={'placeholder': 'customer@example.com'}),
            'customer_phone': forms.TextInput(attrs={'placeholder': 'e.g. +91 98765 43210'}),
            'order_date': forms.DateInput(attrs={'type': 'date'}),
            'notes': forms.Textarea(attrs={'rows': 2, 'placeholder': 'Delivery instructions or order notes...'}),
        }

    def clean_customer_name(self):
        name = (self.cleaned_data.get('customer_name') or '').strip()
        if not name:
            raise forms.ValidationError("Please enter the customer's name.")
        return name

    def clean_customer_email(self):
        return (self.cleaned_data.get('customer_email') or '').strip().lower()

    def clean_customer_phone(self):
        return _validate_phone_string(self.cleaned_data.get('customer_phone'))


class OrderItemForm(forms.ModelForm):
    """Single product line item form inside an Order."""

    class Meta:
        model = OrderItem
        fields = ['product', 'quantity', 'unit_price']
        widgets = {
            'quantity': forms.NumberInput(attrs={'min': '1', 'step': '1', 'class': 'item-qty'}),
            'unit_price': forms.NumberInput(attrs={'min': '0.01', 'step': '0.01', 'class': 'item-price', 'placeholder': 'Auto from product'}),
        }

    def __init__(self, *args, user=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['unit_price'].required = False
        self.fields['product'].empty_label = 'Select a product...'
        if user is not None:
            self.fields['product'].queryset = Product.objects.filter(owner=user).order_by('product_name')
        else:
            self.fields['product'].queryset = Product.objects.none()

    def clean(self):
        cleaned = super().clean()
        if cleaned.get('DELETE'):
            return cleaned
        product = cleaned.get('product')
        quantity = cleaned.get('quantity')
        unit_price = cleaned.get('unit_price')

        if product and not unit_price:
            cleaned['unit_price'] = product.unit_price
        elif unit_price is not None and unit_price <= Decimal('0'):
            self.add_error('unit_price', "Unit price must be greater than 0.")

        if quantity is not None and quantity < 1:
            self.add_error('quantity', "Quantity must be at least 1.")
        return cleaned


class BaseOrderItemFormSet(BaseInlineFormSet):
    """Ensure every order contains at least one valid product line item."""

    def clean(self):
        super().clean()
        if any(self.errors):
            return
        active_items = 0
        for form in self.forms:
            if not form.cleaned_data or form.cleaned_data.get('DELETE'):
                continue
            if form.cleaned_data.get('product'):
                active_items += 1
        if active_items == 0:
            raise forms.ValidationError("Please add at least one product to the order.")


OrderItemFormSet = inlineformset_factory(
    Order,
    OrderItem,
    form=OrderItemForm,
    formset=BaseOrderItemFormSet,
    extra=1,
    can_delete=True,
)


class ProfileImageForm(forms.ModelForm):

    class Meta:
        model = BusinessProfile
        fields = ['profile_image']

    def clean_profile_image(self):
        image = self.cleaned_data.get('profile_image')

        if image:
            # Validate image extension
            allowed_extensions = ['jpg', 'jpeg', 'png']
            extension = image.name.split('.')[-1].lower()

            if extension not in allowed_extensions:
                raise forms.ValidationError(
                    "Only JPG, JPEG and PNG images are allowed."
                )

            # Validate image size (2 MB)
            max_size = 2 * 1024 * 1024

            if image.size > max_size:
                raise forms.ValidationError(
                    "Image size must not exceed 2 MB."
                )

        return image
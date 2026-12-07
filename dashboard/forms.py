import re
from decimal import Decimal
from django import forms
from django.contrib.auth.models import User
from django.core.validators import validate_email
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
    product = forms.ModelChoiceField(
        queryset=Product.objects.none(),
        required=False,
        empty_label='Select a product...',
    )

    class Meta:
        model = SalesRecord

        fields = [
            'product',
            'product_name',
            'category',
            'quantity',
            'unit_price',
            'unit_cost',
            'sale_date'
        ]
        widgets = {
            'quantity': forms.NumberInput(attrs={'min': '1', 'step': '1'}),
            'unit_price': forms.NumberInput(attrs={'min': '0.01', 'step': '0.01'}),
            'unit_cost': forms.NumberInput(attrs={'min': '0', 'step': '0.01'}),
            'sale_date': forms.DateInput(attrs={'type': 'date'}),
        }

    def __init__(self, *args, user=None, require_product=False, **kwargs):
        super().__init__(*args, **kwargs)
        self.require_product = require_product
        self.fields['product'].required = require_product or bool(
            self.instance.product_id
        )
        snapshot_fields = ('product_name', 'category', 'unit_price', 'unit_cost')
        product_selected = self.is_bound and self.data.get(
            self.add_prefix('product')
        )
        if require_product or self.instance.product_id or product_selected:
            for field_name in snapshot_fields:
                self.fields[field_name].required = False
        if user is not None:
            self.fields['product'].queryset = Product.objects.filter(
                owner=user
            ).order_by('product_name')
        if require_product or self.instance.product_id:
            for field_name in snapshot_fields:
                self.fields[field_name].widget.attrs['readonly'] = True
        if self.instance.product_id and not self.is_bound:
            self.initial['product_name'] = self.instance.product.product_name
            self.initial['category'] = self.instance.product.category

    def clean(self):
        cleaned = super().clean()
        product = cleaned.get('product')

        if self.require_product and not product:
            self.add_error('product', 'Please select a product from your catalogue.')
            return cleaned

        if product:
            if not self.instance.pk or product.pk != self.instance.product_id:
                cleaned['product_name'] = product.product_name
                cleaned['category'] = product.category
                cleaned['unit_price'] = product.unit_price
                cleaned['unit_cost'] = product.cost_price
            else:
                cleaned['product_name'] = product.product_name
                cleaned['category'] = product.category
                cleaned['unit_price'] = self.instance.unit_price
                cleaned['unit_cost'] = self.instance.unit_cost
        return cleaned

    def clean_quantity(self):
        quantity = self.cleaned_data.get('quantity')
        if quantity is not None and quantity < 1:
            raise forms.ValidationError("Quantity must be at least 1.")
        return quantity

    def clean_product_name(self):
        name = (self.cleaned_data.get('product_name') or '').strip()
        if not name and not self.cleaned_data.get('product'):
            raise forms.ValidationError("Please enter a product name.")
        return name

    def clean_category(self):
        category = (self.cleaned_data.get('category') or '').strip()
        if not category and not self.cleaned_data.get('product'):
            raise forms.ValidationError("Please enter a category.")
        return category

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
        self.user = user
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
        if self.user is not None:
            qs = Product.objects.filter(owner=self.user, product_name__iexact=name)
            if self.instance.pk:
                qs = qs.exclude(pk=self.instance.pk)
            if qs.exists():
                raise forms.ValidationError("A product with this name already exists in your catalogue.")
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

    def __init__(self, *args, user=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.user = user

    def clean_supplier_name(self):
        name = (self.cleaned_data.get('supplier_name') or '').strip()
        if not name:
            raise forms.ValidationError("Please enter a supplier name.")
        if self.user is not None:
            qs = Supplier.objects.filter(owner=self.user, supplier_name__iexact=name)
            if self.instance.pk:
                qs = qs.exclude(pk=self.instance.pk)
            if qs.exists():
                raise forms.ValidationError("A supplier with this name already exists in your directory.")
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
            'unit_price': forms.NumberInput(attrs={'min': '0.01', 'step': '0.01', 'class': 'item-price', 'placeholder': 'Auto from product', 'readonly': True}),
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

        if product and (
            not self.instance.pk or product.pk != self.instance.product_id
        ):
            cleaned['unit_price'] = product.unit_price
        elif product and self.instance.pk:
            cleaned['unit_price'] = self.instance.unit_price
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


class ProfileUpdateForm(forms.Form):
    """Form for editing account owner details and company name."""

    full_name = forms.CharField(
        max_length=150,
        widget=forms.TextInput(attrs={'placeholder': 'Your full name'}),
    )
    email = forms.EmailField(
        widget=forms.EmailInput(attrs={'placeholder': 'you@company.com'}),
    )
    company_name = forms.CharField(
        max_length=200,
        widget=forms.TextInput(attrs={'placeholder': 'Your business or company name'}),
    )

    def __init__(self, *args, user=None, profile=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.user = user
        self.profile = profile
        if not self.is_bound and user is not None:
            self.initial['full_name'] = user.get_full_name() or user.first_name or user.username
            self.initial['email'] = user.email or ''
            if profile is not None:
                self.initial['company_name'] = profile.company_name

    def clean_full_name(self):
        name = (self.cleaned_data.get('full_name') or '').strip()
        if not name:
            raise forms.ValidationError("Please enter your full name.")
        return name

    def clean_email(self):
        email = (self.cleaned_data.get('email') or '').strip().lower()
        validate_email(email)
        qs = User.objects.filter(email__iexact=email)
        qs_username = User.objects.filter(username__iexact=email)
        if self.user is not None:
            qs = qs.exclude(pk=self.user.pk)
            qs_username = qs_username.exclude(pk=self.user.pk)
        if qs.exists() or qs_username.exists():
            raise forms.ValidationError("Another account is already using this email address.")
        return email

    def clean_company_name(self):
        company = (self.cleaned_data.get('company_name') or '').strip()
        if not company:
            raise forms.ValidationError("Please enter your business or company name.")
        return company
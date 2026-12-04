from urllib.parse import urlencode
from django.shortcuts import render, redirect, get_object_or_404
from django.contrib.auth import authenticate, login, logout
from django.contrib.auth.models import User
from django.contrib.auth.decorators import login_required
from django.contrib import messages
from django.core.exceptions import ValidationError
from django.core.validators import validate_email
from django.db import transaction, IntegrityError
from django.db.models import Sum, F, Q, Count, DecimalField, ExpressionWrapper, ProtectedError
from django.views.decorators.http import require_POST
from django.contrib.auth.password_validation import validate_password
from .forms import (
    SalesRecordForm,
    ProfileImageForm,
    ProductForm,
    SupplierForm,
    OrderForm,
    OrderItemFormSet,
)
from .models import SalesRecord, BusinessProfile, Product, Supplier, Order, OrderItem
from .analytics import compute_business_analytics
from django.core.paginator import Paginator


def _get_user_profile(user):
    """Return the user's BusinessProfile, creating one safely if missing."""
    profile, _ = BusinessProfile.objects.get_or_create(
        owner=user,
        defaults={'company_name': user.first_name or user.username}
    )
    return profile


def _build_pagination_query(request):
    """Preserve active search/filter query parameters across pagination links."""
    params = request.GET.copy()
    params.pop('page', None)
    encoded = params.urlencode()
    return f"&{encoded}" if encoded else ""


# ==========================================
# 1. PUBLIC HOME PAGE
# ==========================================

def home(request):
    return render(request, 'dashboard/home.html')


# ==========================================
# 2. BUSINESS OVERVIEW
# ==========================================

@login_required(login_url='login')
def business_overview(request):

    # Get the logged-in user's business profile safely
    business_profile = _get_user_profile(request.user)
    analytics = compute_business_analytics(request.user)

    context = {
        'business_profile': business_profile,
        'company_name': business_profile.company_name,
        'active_page': 'overview',
        **analytics,
    }

    return render(
        request,
        'dashboard/business_overview.html',
        context
    )


# ==========================================
# 3. SALES DASHBOARD
# ==========================================
@login_required(login_url='login')
def sales_list(request):
    sales = SalesRecord.objects.filter(owner=request.user).order_by('-sale_date', '-id')

    # Totals across ALL records, not just the current page
    totals = {
        'sales': sum(s.total_sales for s in sales),
        'units': sum(s.quantity for s in sales),
        'profit': sum(s.profit for s in sales),
    }

    paginator = Paginator(sales, 5)

    page_number = request.GET.get('page')
    page_obj = paginator.get_page(page_number)

    page_range = paginator.get_elided_page_range(
        page_obj.number, on_each_side=1, on_ends=1
    )

    return render(
        request,
        'dashboard/sales.html',
        {
            'sales': page_obj,
            'page_obj': page_obj,
            'page_range': page_range,
            'totals': totals,
        }
    )


# ==========================================
# 4. LOGOUT
# ==========================================

@login_required(login_url='login')
@require_POST
def logout_page(request):
    logout(request)
    messages.success(request, 'You have been logged out successfully.')
    return redirect('home')


# ==========================================
# 5. LOGIN
# ==========================================

def login_page(request):

    if request.method == 'POST':

        email = request.POST.get(
            'loginEmail', ''
        ).strip().lower()

        password = request.POST.get(
            'loginPassword', ''
        )

        if not email or not password:

            messages.error(
                request,
                'Please enter your email and password.'
            )

        else:

            user = authenticate(
                request,
                username=email,
                password=password
            )

            if user is not None:

                login(request, user)

                return redirect('business_overview')

            else:

                messages.error(
                    request,
                    'Invalid email or password.'
                )

    return render(request, 'dashboard/login.html')


# ==========================================
# 6. SIGNUP
# ==========================================

def signup_page(request):

    if request.method == 'POST':

        full_name = request.POST.get('fullName', '').strip()
        company_name = request.POST.get('company', '').strip()
        email = request.POST.get('email', '').strip().lower()
        password = request.POST.get('password', '')
        confirm_password = request.POST.get('confirmPassword', '')
        terms = request.POST.get('terms')

        # Check required fields
        if not all([
            full_name,
            company_name,
            email,
            password,
            confirm_password
        ]):

            messages.error(
                request,
                'Please fill in all required fields.'
            )

        # Check terms and conditions
        elif not terms:

            messages.error(
                request,
                'Please accept the Terms & Conditions.'
            )

        else:

            # Validate email
            try:
                validate_email(email)

            except ValidationError:
                messages.error(
                    request,
                    'Please enter a valid email address.'
                )

            else:

                # Check password length
                if len(password) < 8:

                    messages.error(
                        request,
                        'Password must contain at least 8 characters.'
                    )

                # Check password confirmation
                elif password != confirm_password:

                    messages.error(
                        request,
                        'Passwords do not match.'
                    )

                else:

                    # Validate password using Django validators
                    try:
                        validate_password(password)

                    except ValidationError as error:

                        messages.error(
                            request,
                            error.messages[0]
                        )

                    else:

                        # Check existing account
                        if User.objects.filter(username=email).exists():

                            messages.error(
                                request,
                                'An account with this email already exists.'
                            )

                        else:

                            try:

                                with transaction.atomic():

                                    user = User.objects.create_user(
                                        username=email,
                                        email=email,
                                        password=password,
                                        first_name=full_name
                                    )

                                    BusinessProfile.objects.create(
                                        owner=user,
                                        company_name=company_name
                                    )

                                messages.success(
                                    request,
                                    'Account created successfully! Please log in.'
                                )

                                return redirect('login')

                            except IntegrityError:

                                messages.error(
                                    request,
                                    'Unable to create your account. Please try again.'
                                )

    return render(request, 'dashboard/signup.html')

# ==========================================
# 7. ADD SALES RECORD
# ==========================================

@login_required(login_url='login')
def add_sale(request):

    if request.method == 'POST':

        form = SalesRecordForm(request.POST)

        if form.is_valid():

            sale = form.save(commit=False)

            # Assign the logged-in user
            sale.owner = request.user

            sale.save()

            messages.success(
                request,
                'Sales record added successfully.'
            )

            return redirect('sales')

    else:

        form = SalesRecordForm()

    return render(
        request,
        'dashboard/add_sale.html',
        {'form': form}
    )


# ==========================================
# 8. EDIT SALES RECORD
# ==========================================

@login_required(login_url='login')
def edit_sale(request, sale_id):

    sale = get_object_or_404(
        SalesRecord,
        id=sale_id,
        owner=request.user
    )

    if request.method == 'POST':

        form = SalesRecordForm(
            request.POST,
            instance=sale
        )

        if form.is_valid():

            form.save()

            messages.success(
                request,
                'Sales record updated successfully.'
            )

            return redirect('sales')

    else:

        form = SalesRecordForm(instance=sale)

    return render(
        request,
        'dashboard/edit_sale.html',
        {
            'form': form,
            'sale': sale
        }
    )


# ==========================================
# 9. DELETE SALES RECORD
# ==========================================

@login_required(login_url='login')
def delete_sale(request, sale_id):
    sale = get_object_or_404(
        SalesRecord,
        id=sale_id,
        owner=request.user
    )

    if request.method == 'POST':
        sale.delete()
        messages.success(request, 'Sales record deleted successfully.')
        return redirect('sales')

    return render(request, 'dashboard/delete_sale.html', {'sale': sale})



@login_required(login_url='login')
def profile_page(request):

    profile = _get_user_profile(request.user)

    if request.method == 'POST':
        form = ProfileImageForm(
            request.POST,
            request.FILES,
            instance=profile
        )

        if form.is_valid():
            form.save()

            messages.success(
                request,
                'Profile image updated successfully!'
            )

            return redirect('profile')

    else:
        form = ProfileImageForm(instance=profile)

    return render(
        request,
        'dashboard/profile.html',
        {
            'profile': profile,
            'form': form
        }
    )


# ==========================================
# 10. PRODUCTS MANAGEMENT
# ==========================================

@login_required(login_url='login')
def product_list(request):
    business_profile = _get_user_profile(request.user)
    base_products = Product.objects.filter(owner=request.user).select_related('supplier')

    # Summary KPIs across the user's full product catalogue
    total_products = base_products.count()
    total_categories = (
        base_products.values('category').distinct().count()
    )
    products_in_stock = base_products.filter(stock_quantity__gt=0).count()
    low_stock_products = base_products.filter(
        stock_quantity__gte=1,
        stock_quantity__lte=Product.LOW_STOCK_THRESHOLD,
    ).count()

    categories = (
        base_products.values_list('category', flat=True)
        .distinct()
        .order_by('category')
    )

    # Search, category filter, stock filter, and sorting
    search_query = request.GET.get('q', '').strip()
    selected_category = request.GET.get('category', '').strip()
    selected_stock = request.GET.get('stock', '').strip()
    selected_sort = request.GET.get('sort', 'newest').strip()

    products = base_products
    if search_query:
        products = products.filter(
            Q(product_name__icontains=search_query)
            | Q(category__icontains=search_query)
            | Q(description__icontains=search_query)
            | Q(supplier__supplier_name__icontains=search_query)
        )

    if selected_category:
        products = products.filter(category=selected_category)

    if selected_stock == 'in':
        products = products.filter(stock_quantity__gt=Product.LOW_STOCK_THRESHOLD)
    elif selected_stock == 'low':
        products = products.filter(
            stock_quantity__gte=1,
            stock_quantity__lte=Product.LOW_STOCK_THRESHOLD,
        )
    elif selected_stock == 'out':
        products = products.filter(stock_quantity=0)

    sort_map = {
        'price_asc': ('unit_price', '-id'),
        'price_desc': ('-unit_price', '-id'),
        'name': ('product_name', '-id'),
        'newest': ('-created_at', '-id'),
    }
    products = products.order_by(*sort_map.get(selected_sort, ('-created_at', '-id')))

    paginator = Paginator(products, 8)
    page_obj = paginator.get_page(request.GET.get('page'))
    page_range = paginator.get_elided_page_range(
        page_obj.number, on_each_side=1, on_ends=1
    )

    context = {
        'business_profile': business_profile,
        'active_page': 'products',
        'products': page_obj,
        'page_obj': page_obj,
        'page_range': page_range,
        'pagination_query': _build_pagination_query(request),
        'categories': categories,
        'search_query': search_query,
        'selected_category': selected_category,
        'selected_stock': selected_stock,
        'selected_sort': selected_sort,
        'total_products': total_products,
        'total_categories': total_categories,
        'products_in_stock': products_in_stock,
        'low_stock_products': low_stock_products,
    }
    return render(request, 'dashboard/products/product_list.html', context)


@login_required(login_url='login')
def product_detail(request, product_id):
    business_profile = _get_user_profile(request.user)
    product = get_object_or_404(
        Product.objects.select_related('supplier'),
        id=product_id,
        owner=request.user,
    )
    return render(
        request,
        'dashboard/products/product_detail.html',
        {
            'business_profile': business_profile,
            'active_page': 'products',
            'product': product,
        },
    )


@login_required(login_url='login')
def product_create(request):
    business_profile = _get_user_profile(request.user)

    if request.method == 'POST':
        form = ProductForm(request.POST, user=request.user)
        if form.is_valid():
            product = form.save(commit=False)
            product.owner = request.user
            product.save()
            messages.success(request, f'Product "{product.product_name}" added successfully.')
            return redirect('products')
    else:
        form = ProductForm(user=request.user)

    return render(
        request,
        'dashboard/products/product_form.html',
        {
            'business_profile': business_profile,
            'active_page': 'products',
            'form': form,
            'is_edit': False,
        },
    )


@login_required(login_url='login')
def product_edit(request, product_id):
    business_profile = _get_user_profile(request.user)
    product = get_object_or_404(Product, id=product_id, owner=request.user)

    if request.method == 'POST':
        form = ProductForm(request.POST, instance=product, user=request.user)
        if form.is_valid():
            form.save()
            messages.success(request, f'Product "{product.product_name}" updated successfully.')
            return redirect('products')
    else:
        form = ProductForm(instance=product, user=request.user)

    return render(
        request,
        'dashboard/products/product_form.html',
        {
            'business_profile': business_profile,
            'active_page': 'products',
            'form': form,
            'product': product,
            'is_edit': True,
        },
    )


@login_required(login_url='login')
def product_delete(request, product_id):
    business_profile = _get_user_profile(request.user)
    product = get_object_or_404(Product, id=product_id, owner=request.user)

    if request.method == 'POST':
        product_name = product.product_name
        try:
            product.delete()
            messages.success(request, f'Product "{product_name}" deleted successfully.')
        except ProtectedError:
            messages.error(
                request,
                f'Cannot delete "{product_name}" because it is part of existing orders.',
            )
        return redirect('products')

    return render(
        request,
        'dashboard/products/product_confirm_delete.html',
        {
            'business_profile': business_profile,
            'active_page': 'products',
            'product': product,
        },
    )


# ==========================================
# 11. SUPPLIERS MANAGEMENT
# ==========================================

@login_required(login_url='login')
def supplier_list(request):
    business_profile = _get_user_profile(request.user)
    base_suppliers = Supplier.objects.filter(owner=request.user)

    total_suppliers = base_suppliers.count()
    active_suppliers = base_suppliers.filter(is_active=True).count()
    products_supplied = Product.objects.filter(
        owner=request.user,
        supplier__isnull=False,
    ).count()

    search_query = request.GET.get('q', '').strip()
    selected_status = request.GET.get('status', '').strip()

    suppliers = base_suppliers.annotate(product_count=Count('products')).order_by('supplier_name', '-id')
    if search_query:
        suppliers = suppliers.filter(
            Q(supplier_name__icontains=search_query)
            | Q(contact_person__icontains=search_query)
            | Q(email__icontains=search_query)
            | Q(phone_number__icontains=search_query)
            | Q(company_name__icontains=search_query)
        )

    if selected_status == 'active':
        suppliers = suppliers.filter(is_active=True)
    elif selected_status == 'inactive':
        suppliers = suppliers.filter(is_active=False)

    paginator = Paginator(suppliers, 8)
    page_obj = paginator.get_page(request.GET.get('page'))
    page_range = paginator.get_elided_page_range(
        page_obj.number, on_each_side=1, on_ends=1
    )

    context = {
        'business_profile': business_profile,
        'active_page': 'suppliers',
        'suppliers': page_obj,
        'page_obj': page_obj,
        'page_range': page_range,
        'pagination_query': _build_pagination_query(request),
        'search_query': search_query,
        'selected_status': selected_status,
        'total_suppliers': total_suppliers,
        'active_suppliers': active_suppliers,
        'products_supplied': products_supplied,
    }
    return render(request, 'dashboard/suppliers/supplier_list.html', context)


@login_required(login_url='login')
def supplier_detail(request, supplier_id):
    business_profile = _get_user_profile(request.user)
    supplier = get_object_or_404(Supplier, id=supplier_id, owner=request.user)
    supplied_products = supplier.products.filter(owner=request.user).order_by('product_name')

    return render(
        request,
        'dashboard/suppliers/supplier_detail.html',
        {
            'business_profile': business_profile,
            'active_page': 'suppliers',
            'supplier': supplier,
            'supplied_products': supplied_products,
        },
    )


@login_required(login_url='login')
def supplier_create(request):
    business_profile = _get_user_profile(request.user)

    if request.method == 'POST':
        form = SupplierForm(request.POST)
        if form.is_valid():
            supplier = form.save(commit=False)
            supplier.owner = request.user
            supplier.save()
            messages.success(request, f'Supplier "{supplier.supplier_name}" added successfully.')
            return redirect('suppliers')
    else:
        form = SupplierForm()

    return render(
        request,
        'dashboard/suppliers/supplier_form.html',
        {
            'business_profile': business_profile,
            'active_page': 'suppliers',
            'form': form,
            'is_edit': False,
        },
    )


@login_required(login_url='login')
def supplier_edit(request, supplier_id):
    business_profile = _get_user_profile(request.user)
    supplier = get_object_or_404(Supplier, id=supplier_id, owner=request.user)

    if request.method == 'POST':
        form = SupplierForm(request.POST, instance=supplier)
        if form.is_valid():
            form.save()
            messages.success(request, f'Supplier "{supplier.supplier_name}" updated successfully.')
            return redirect('suppliers')
    else:
        form = SupplierForm(instance=supplier)

    return render(
        request,
        'dashboard/suppliers/supplier_form.html',
        {
            'business_profile': business_profile,
            'active_page': 'suppliers',
            'form': form,
            'supplier': supplier,
            'is_edit': True,
        },
    )


@login_required(login_url='login')
def supplier_delete(request, supplier_id):
    business_profile = _get_user_profile(request.user)
    supplier = get_object_or_404(Supplier, id=supplier_id, owner=request.user)

    if request.method == 'POST':
        supplier_name = supplier.supplier_name
        supplier.delete()
        messages.success(request, f'Supplier "{supplier_name}" deleted successfully.')
        return redirect('suppliers')

    return render(
        request,
        'dashboard/suppliers/supplier_confirm_delete.html',
        {
            'business_profile': business_profile,
            'active_page': 'suppliers',
            'supplier': supplier,
        },
    )


# ==========================================
# 12. ORDERS MANAGEMENT
# ==========================================

@login_required(login_url='login')
def order_list(request):
    business_profile = _get_user_profile(request.user)
    base_orders = Order.objects.filter(owner=request.user)

    total_orders = base_orders.count()
    pending_orders = base_orders.filter(status=Order.STATUS_PENDING).count()
    processing_orders = base_orders.filter(status=Order.STATUS_PROCESSING).count()
    completed_orders = base_orders.filter(status=Order.STATUS_COMPLETED).count()

    search_query = request.GET.get('q', '').strip()
    selected_status = request.GET.get('status', '').strip()
    date_from = request.GET.get('date_from', '').strip()
    date_to = request.GET.get('date_to', '').strip()

    orders = base_orders.annotate(item_count=Count('items')).order_by('-order_date', '-id')
    if search_query:
        query_filter = (
            Q(customer_name__icontains=search_query)
            | Q(customer_email__icontains=search_query)
            | Q(customer_phone__icontains=search_query)
            | Q(notes__icontains=search_query)
        )
        numeric_id = search_query.lstrip('#')
        if numeric_id.isdigit():
            query_filter = query_filter | Q(id=int(numeric_id))
        orders = orders.filter(query_filter)

    if selected_status in dict(Order.STATUS_CHOICES):
        orders = orders.filter(status=selected_status)

    if date_from:
        orders = orders.filter(order_date__gte=date_from)
    if date_to:
        orders = orders.filter(order_date__lte=date_to)

    paginator = Paginator(orders, 8)
    page_obj = paginator.get_page(request.GET.get('page'))
    page_range = paginator.get_elided_page_range(
        page_obj.number, on_each_side=1, on_ends=1
    )

    context = {
        'business_profile': business_profile,
        'active_page': 'orders',
        'orders': page_obj,
        'page_obj': page_obj,
        'page_range': page_range,
        'pagination_query': _build_pagination_query(request),
        'status_choices': Order.STATUS_CHOICES,
        'search_query': search_query,
        'selected_status': selected_status,
        'date_from': date_from,
        'date_to': date_to,
        'total_orders': total_orders,
        'pending_orders': pending_orders,
        'processing_orders': processing_orders,
        'completed_orders': completed_orders,
    }
    return render(request, 'dashboard/orders/order_list.html', context)


@login_required(login_url='login')
def order_detail(request, order_id):
    business_profile = _get_user_profile(request.user)
    order = get_object_or_404(Order, id=order_id, owner=request.user)
    items = order.items.select_related('product').all()
    return render(
        request,
        'dashboard/orders/order_detail.html',
        {
            'business_profile': business_profile,
            'active_page': 'orders',
            'order': order,
            'items': items,
            'status_choices': Order.STATUS_CHOICES,
        },
    )


def _product_price_map(user):
    return {
        str(p.id): f"{p.unit_price:.2f}"
        for p in Product.objects.filter(owner=user).only('id', 'unit_price')
    }


@login_required(login_url='login')
def order_create(request):
    business_profile = _get_user_profile(request.user)
    user_products = Product.objects.filter(owner=request.user)

    if request.method == 'POST':
        form = OrderForm(request.POST)
        formset = OrderItemFormSet(
            request.POST,
            form_kwargs={'user': request.user},
        )
        if form.is_valid() and formset.is_valid():
            with transaction.atomic():
                order = form.save(commit=False)
                order.owner = request.user
                order.save()
                formset.instance = order
                formset.save()
                order.recalculate_total()
            messages.success(request, f'Order #{order.id} created successfully.')
            return redirect('order_detail', order_id=order.id)
    else:
        form = OrderForm()
        formset = OrderItemFormSet(form_kwargs={'user': request.user})

    return render(
        request,
        'dashboard/orders/order_form.html',
        {
            'business_profile': business_profile,
            'active_page': 'orders',
            'form': form,
            'formset': formset,
            'is_edit': False,
            'has_products': user_products.exists(),
            'product_prices': _product_price_map(request.user),
        },
    )


@login_required(login_url='login')
def order_edit(request, order_id):
    business_profile = _get_user_profile(request.user)
    order = get_object_or_404(Order, id=order_id, owner=request.user)
    user_products = Product.objects.filter(owner=request.user)

    if request.method == 'POST':
        form = OrderForm(request.POST, instance=order)
        formset = OrderItemFormSet(
            request.POST,
            instance=order,
            form_kwargs={'user': request.user},
        )
        if form.is_valid() and formset.is_valid():
            with transaction.atomic():
                form.save()
                formset.save()
                order.recalculate_total()
            messages.success(request, f'Order #{order.id} updated successfully.')
            return redirect('order_detail', order_id=order.id)
    else:
        form = OrderForm(instance=order)
        formset = OrderItemFormSet(
            instance=order,
            form_kwargs={'user': request.user},
        )

    return render(
        request,
        'dashboard/orders/order_form.html',
        {
            'business_profile': business_profile,
            'active_page': 'orders',
            'form': form,
            'formset': formset,
            'order': order,
            'is_edit': True,
            'has_products': user_products.exists(),
            'product_prices': _product_price_map(request.user),
        },
    )


@login_required(login_url='login')
@require_POST
def order_update_status(request, order_id):
    order = get_object_or_404(Order, id=order_id, owner=request.user)
    new_status = request.POST.get('status', '').strip()
    if new_status in dict(Order.STATUS_CHOICES):
        order.status = new_status
        order.save(update_fields=['status', 'updated_at'])
        messages.success(request, f'Order #{order.id} status updated to {new_status}.')
    else:
        messages.error(request, 'Invalid order status selected.')
    return redirect('order_detail', order_id=order.id)


@login_required(login_url='login')
@require_POST
def order_cancel(request, order_id):
    order = get_object_or_404(Order, id=order_id, owner=request.user)
    if order.status != Order.STATUS_CANCELLED:
        order.status = Order.STATUS_CANCELLED
        order.save(update_fields=['status', 'updated_at'])
        messages.success(request, f'Order #{order.id} has been cancelled.')
    return redirect('order_detail', order_id=order.id)


# ==========================================
# 13. BUSINESS INSIGHTS
# ==========================================

@login_required(login_url='login')
def insights_page(request):
    business_profile = _get_user_profile(request.user)
    analytics = compute_business_analytics(request.user)
    context = {
        'business_profile': business_profile,
        'active_page': 'insights',
        **analytics,
    }
    return render(request, 'dashboard/insights.html', context)
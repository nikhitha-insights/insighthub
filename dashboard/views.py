from urllib.parse import urlencode
from django.shortcuts import render, redirect, get_object_or_404
from django.contrib.auth import authenticate, login, logout, update_session_auth_hash
from django.contrib.auth.forms import PasswordChangeForm
from django.contrib.auth.models import User
from django.contrib.auth.decorators import login_required
from django.contrib import messages
from django.core.exceptions import ValidationError
from django.core.validators import validate_email
from django.db import transaction, IntegrityError
from django.db.models import Sum, F, Q, Count, DecimalField, ExpressionWrapper, ProtectedError
from django.utils.dateparse import parse_date
from django.utils.http import url_has_allowed_host_and_scheme
from django.views.decorators.http import require_POST
from django.contrib.auth.password_validation import validate_password
from .forms import (
    SalesRecordForm,
    ProfileImageForm,
    ProfileUpdateForm,
    ProductForm,
    SupplierForm,
    OrderForm,
    OrderItemFormSet,
)
from .models import SalesRecord, BusinessProfile, Product, Supplier, Order, OrderItem
from .analytics import PROFIT_EXPR, REVENUE_EXPR, compute_business_analytics
from .order_sales import synchronize_order_sales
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


def _sales_product_map(user):
    return {
        str(product.id): {
            'product_name': product.product_name,
            'category': product.category,
            'unit_price': f'{product.unit_price:.2f}',
            'unit_cost': f'{product.cost_price:.2f}',
        }
        for product in Product.objects.filter(owner=user).only(
            'id', 'product_name', 'category', 'unit_price', 'cost_price'
        )
    }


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
    date_range = request.GET.get('range', 'all').strip()
    date_from = request.GET.get('date_from', '').strip()
    date_to = request.GET.get('date_to', '').strip()

    analytics = compute_business_analytics(
        request.user,
        date_range=date_range,
        date_from=date_from,
        date_to=date_to,
    )

    recent_paginator = Paginator(analytics['sales'], 5)
    recent_page_obj = recent_paginator.get_page(request.GET.get('page'))
    recent_page_range = recent_paginator.get_elided_page_range(
        recent_page_obj.number, on_each_side=1, on_ends=1
    )

    context = {
        'business_profile': business_profile,
        'company_name': business_profile.company_name,
        'active_page': 'overview',
        'recent_sales_page': recent_page_obj,
        'recent_page_range': recent_page_range,
        'pagination_query': _build_pagination_query(request),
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
    business_profile = _get_user_profile(request.user)
    base_sales = (
        SalesRecord.objects.filter(owner=request.user)
        .select_related('product', 'order_item__order')
        .order_by('-sale_date', '-id')
    )

    # Overall KPIs across all sales (unaffected by pagination or filters)
    overall_agg = base_sales.aggregate(
        sales=Sum(REVENUE_EXPR),
        units=Sum('quantity'),
        profit=Sum(PROFIT_EXPR),
    )
    overall_totals = {
        'sales': overall_agg['sales'] or 0,
        'units': overall_agg['units'] or 0,
        'profit': overall_agg['profit'] or 0,
        'count': base_sales.count(),
    }

    search_query = request.GET.get('q', '').strip()
    selected_category = request.GET.get('category', '').strip()
    date_from = request.GET.get('date_from', '').strip()
    date_to = request.GET.get('date_to', '').strip()
    parsed_from = parse_date(date_from) if date_from else None
    parsed_to = parse_date(date_to) if date_to else None

    sales = base_sales
    if search_query:
        sales = sales.filter(
            Q(product_name__icontains=search_query)
            | Q(category__icontains=search_query)
            | Q(product__product_name__icontains=search_query)
            | Q(product__category__icontains=search_query)
        )
    if selected_category:
        sales = sales.filter(
            Q(product__category=selected_category)
            | Q(product__isnull=True, category=selected_category)
        )
    if parsed_from:
        sales = sales.filter(sale_date__gte=parsed_from)
    if parsed_to:
        sales = sales.filter(sale_date__lte=parsed_to)

    # Totals across ALL matching records, not just the current page
    aggregate_totals = sales.aggregate(
        sales=Sum(REVENUE_EXPR),
        units=Sum('quantity'),
        profit=Sum(PROFIT_EXPR),
    )
    totals = {
        'sales': aggregate_totals['sales'] or 0,
        'units': aggregate_totals['units'] or 0,
        'profit': aggregate_totals['profit'] or 0,
    }

    categories = sorted(
        {
            (s.product.category if s.product_id else s.category)
            for s in base_sales
            if (s.product.category if s.product_id else s.category)
        }
    )

    analytics = compute_business_analytics(
        request.user,
        date_range='custom' if (parsed_from or parsed_to) else 'all',
        date_from=parsed_from,
        date_to=parsed_to,
    )

    paginator = Paginator(sales, 8)
    page_number = request.GET.get('page')
    page_obj = paginator.get_page(page_number)
    page_range = paginator.get_elided_page_range(
        page_obj.number, on_each_side=1, on_ends=1
    )

    return render(
        request,
        'dashboard/sales.html',
        {
            'business_profile': business_profile,
            'active_page': 'sales',
            'sales': page_obj,
            'page_obj': page_obj,
            'page_range': page_range,
            'pagination_query': _build_pagination_query(request),
            'totals': totals,
            'overall_totals': overall_totals,
            'categories': categories,
            'search_query': search_query,
            'selected_category': selected_category,
            'date_from': parsed_from.isoformat() if parsed_from else '',
            'date_to': parsed_to.isoformat() if parsed_to else '',
            'monthly_data': analytics['monthly_data'],
            'total_sales_transactions': analytics['total_sales_transactions'],
            'profit_margin_pct': analytics['profit_margin_pct'],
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
    if request.user.is_authenticated:
        return redirect('business_overview')

    entered_email = ''
    if request.method == 'POST':

        email = request.POST.get(
            'loginEmail', ''
        ).strip().lower()
        entered_email = email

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
                is_first_login = user.last_login is None
                login(request, user)
                _get_user_profile(user)

                if is_first_login:
                    request.session['show_onboarding'] = True
                    return redirect('onboarding')

                next_url = request.POST.get('next') or request.GET.get('next')
                if next_url and url_has_allowed_host_and_scheme(next_url, allowed_hosts={request.get_host()}):
                    return redirect(next_url)

                return redirect('business_overview')

            else:

                messages.error(
                    request,
                    'Invalid email or password.'
                )

    return render(request, 'dashboard/login.html', {'entered_email': entered_email})


# ==========================================
# 6. SIGNUP
# ==========================================

def signup_page(request):
    if request.user.is_authenticated:
        return redirect('business_overview')

    form_values = {'fullName': '', 'company': '', 'email': ''}

    if request.method == 'POST':

        full_name = request.POST.get('fullName', '').strip()
        company_name = request.POST.get('company', '').strip()
        email = request.POST.get('email', '').strip().lower()
        password = request.POST.get('password', '')
        confirm_password = request.POST.get('confirmPassword', '')
        terms = request.POST.get('terms')
        form_values = {
            'fullName': full_name,
            'company': company_name,
            'email': email,
        }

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

    return render(request, 'dashboard/signup.html', {'form_values': form_values})

# ==========================================
# 7. ADD SALES RECORD
# ==========================================

@login_required(login_url='login')
def add_sale(request):
    business_profile = _get_user_profile(request.user)
    user_products = Product.objects.filter(owner=request.user)

    if request.method == 'POST':

        form = SalesRecordForm(
            request.POST,
            user=request.user,
            require_product=True,
        )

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

        form = SalesRecordForm(user=request.user, require_product=True)

    return render(
        request,
        'dashboard/add_sale.html',
        {
            'business_profile': business_profile,
            'active_page': 'sales',
            'form': form,
            'has_products': user_products.exists(),
            'product_data': _sales_product_map(request.user),
        }
    )


# ==========================================
# 8. EDIT SALES RECORD
# ==========================================

@login_required(login_url='login')
def edit_sale(request, sale_id):
    business_profile = _get_user_profile(request.user)

    sale = get_object_or_404(
        SalesRecord.objects.select_related('order_item__order'),
        id=sale_id,
        owner=request.user
    )

    if sale.order_item_id:
        messages.info(request, 'This sale is generated from an order. Edit the order to change it.')
        return redirect('order_detail', order_id=sale.order_item.order_id)

    if request.method == 'POST':

        form = SalesRecordForm(
            request.POST,
            instance=sale,
            user=request.user,
        )

        if form.is_valid():

            form.save()

            messages.success(
                request,
                'Sales record updated successfully.'
            )

            return redirect('sales')

    else:

        form = SalesRecordForm(instance=sale, user=request.user)

    return render(
        request,
        'dashboard/edit_sale.html',
        {
            'business_profile': business_profile,
            'active_page': 'sales',
            'form': form,
            'sale': sale,
            'product_data': _sales_product_map(request.user),
        }
    )


# ==========================================
# 9. DELETE SALES RECORD
# ==========================================

@login_required(login_url='login')
def delete_sale(request, sale_id):
    business_profile = _get_user_profile(request.user)
    sale = get_object_or_404(
        SalesRecord.objects.select_related('order_item__order'),
        id=sale_id,
        owner=request.user
    )

    if sale.order_item_id:
        messages.info(request, 'This sale is generated from an order. Update the order status to remove it.')
        return redirect('order_detail', order_id=sale.order_item.order_id)

    if request.method == 'POST':
        sale.delete()
        messages.success(request, 'Sales record deleted successfully.')
        return redirect('sales')

    return render(
        request,
        'dashboard/delete_sale.html',
        {
            'business_profile': business_profile,
            'active_page': 'sales',
            'sale': sale,
        },
    )


@login_required(login_url='login')
def onboarding_page(request):
    business_profile = _get_user_profile(request.user)
    if request.method == 'POST' or request.GET.get('complete') == '1':
        request.session.pop('show_onboarding', None)
        return redirect('business_overview')

    request.session.pop('show_onboarding', None)
    return render(
        request,
        'dashboard/onboarding.html',
        {
            'business_profile': business_profile,
            'active_page': 'overview',
        },
    )


@login_required(login_url='login')
def subscription_page(request):
    business_profile = _get_user_profile(request.user)
    if request.method == 'POST':
        messages.info(
            request,
            'InsightHub Pro is coming soon! All current InsightHub features remain completely free with no record limits.',
        )
        return redirect('subscription')

    return render(
        request,
        'dashboard/subscription.html',
        {
            'business_profile': business_profile,
            'active_page': 'subscription',
        },
    )


@login_required(login_url='login')
def profile_page(request):

    profile = _get_user_profile(request.user)
    form = ProfileImageForm(instance=profile)
    profile_form = ProfileUpdateForm(user=request.user, profile=profile)
    password_form = PasswordChangeForm(request.user)

    if request.method == 'POST':
        action = request.POST.get('action', 'update_photo')

        if action == 'update_profile':
            profile_form = ProfileUpdateForm(
                request.POST,
                user=request.user,
                profile=profile,
            )
            if profile_form.is_valid():
                with transaction.atomic():
                    request.user.first_name = profile_form.cleaned_data['full_name']
                    new_email = profile_form.cleaned_data['email']
                    request.user.email = new_email
                    request.user.username = new_email
                    request.user.save(update_fields=['first_name', 'email', 'username'])

                    profile.company_name = profile_form.cleaned_data['company_name']
                    profile.save(update_fields=['company_name'])

                messages.success(request, 'Profile details updated successfully.')
                return redirect('profile')

        elif action == 'change_password':
            password_form = PasswordChangeForm(request.user, request.POST)
            if password_form.is_valid():
                user = password_form.save()
                update_session_auth_hash(request, user)
                messages.success(request, 'Password changed successfully.')
                return redirect('profile')

        else:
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

    return render(
        request,
        'dashboard/profile.html',
        {
            'business_profile': profile,
            'active_page': 'profile',
            'profile': profile,
            'form': form,
            'profile_form': profile_form,
            'password_form': password_form,
        }
    )


# ==========================================
# 10. PRODUCTS MANAGEMENT
# ==========================================

@login_required(login_url='login')
def product_list(request):
    business_profile = _get_user_profile(request.user)
    base_products = (
        Product.objects.filter(owner=request.user)
        .select_related('supplier')
        .annotate(
            units_sold=Sum(
                'sales_records__quantity',
                filter=Q(sales_records__owner=request.user),
            )
        )
    )

    # Summary KPIs across the user's full product catalogue
    total_products = base_products.count()
    total_stock = base_products.aggregate(total=Sum('stock_quantity'))['total'] or 0
    total_categories = (
        base_products.values('category').distinct().count()
    )
    products_in_stock = base_products.filter(stock_quantity__gt=0).count()
    out_of_stock_products = base_products.filter(stock_quantity=0).count()
    low_stock_products = base_products.filter(
        stock_quantity__gte=1,
        stock_quantity__lte=Product.LOW_STOCK_THRESHOLD,
    ).count()

    categories = (
        base_products.values_list('category', flat=True)
        .distinct()
        .order_by('category')
    )
    suppliers = Supplier.objects.filter(owner=request.user).order_by('supplier_name')

    # Search, category filter, supplier filter, stock filter, and sorting
    search_query = request.GET.get('q', '').strip()
    selected_category = request.GET.get('category', '').strip()
    selected_supplier = request.GET.get('supplier', '').strip()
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

    if selected_supplier.isdigit():
        products = products.filter(supplier_id=int(selected_supplier))
    elif selected_supplier == 'none':
        products = products.filter(supplier__isnull=True)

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
        'suppliers': suppliers,
        'search_query': search_query,
        'selected_category': selected_category,
        'selected_supplier': selected_supplier,
        'selected_stock': selected_stock,
        'selected_sort': selected_sort,
        'total_products': total_products,
        'total_stock': total_stock,
        'total_categories': total_categories,
        'products_in_stock': products_in_stock,
        'out_of_stock_products': out_of_stock_products,
        'low_stock_products': low_stock_products,
    }
    return render(request, 'dashboard/products/product_list.html', context)


@login_required(login_url='login')
def product_detail(request, product_id):
    business_profile = _get_user_profile(request.user)
    product = get_object_or_404(
        Product.objects.select_related('supplier').annotate(
            units_sold=Sum(
                'sales_records__quantity',
                filter=Q(sales_records__owner=request.user),
            )
        ),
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
    inactive_suppliers = base_suppliers.filter(is_active=False).count()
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
        'inactive_suppliers': inactive_suppliers,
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
        form = SupplierForm(request.POST, user=request.user)
        if form.is_valid():
            supplier = form.save(commit=False)
            supplier.owner = request.user
            supplier.save()
            messages.success(request, f'Supplier "{supplier.supplier_name}" added successfully.')
            return redirect('suppliers')
    else:
        form = SupplierForm(user=request.user)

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
        form = SupplierForm(request.POST, instance=supplier, user=request.user)
        if form.is_valid():
            form.save()
            messages.success(request, f'Supplier "{supplier.supplier_name}" updated successfully.')
            return redirect('suppliers')
    else:
        form = SupplierForm(instance=supplier, user=request.user)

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
    cancelled_orders = base_orders.filter(status=Order.STATUS_CANCELLED).count()

    search_query = request.GET.get('q', '').strip()
    selected_status = request.GET.get('status', '').strip()
    date_from = request.GET.get('date_from', '').strip()
    date_to = request.GET.get('date_to', '').strip()
    parsed_from = parse_date(date_from) if date_from else None
    parsed_to = parse_date(date_to) if date_to else None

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

    if parsed_from:
        orders = orders.filter(order_date__gte=parsed_from)
    if parsed_to:
        orders = orders.filter(order_date__lte=parsed_to)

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
        'cancelled_orders': cancelled_orders,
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
                synchronize_order_sales(order, previous_status=None)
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
        with transaction.atomic():
            order = Order.objects.select_for_update().get(
                pk=order.pk,
                owner=request.user,
            )
            previous_status = order.status
            form = OrderForm(request.POST, instance=order)
            formset = OrderItemFormSet(
                request.POST,
                instance=order,
                form_kwargs={'user': request.user},
            )
            if form.is_valid() and formset.is_valid():
                form.save()
                formset.save()
                order.recalculate_total()
                synchronize_order_sales(order, previous_status=previous_status)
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
    new_status = request.POST.get('status', '').strip()
    if new_status in dict(Order.STATUS_CHOICES):
        with transaction.atomic():
            order = get_object_or_404(
                Order.objects.select_for_update(),
                id=order_id,
                owner=request.user,
            )
            previous_status = order.status
            order.status = new_status
            order.save(update_fields=['status', 'updated_at'])
            synchronize_order_sales(order, previous_status=previous_status)
        messages.success(request, f'Order #{order.id} status updated to {new_status}.')
    else:
        order = get_object_or_404(Order, id=order_id, owner=request.user)
        messages.error(request, 'Invalid order status selected.')
    return redirect('order_detail', order_id=order.id)


@login_required(login_url='login')
@require_POST
def order_cancel(request, order_id):
    with transaction.atomic():
        order = get_object_or_404(
            Order.objects.select_for_update(),
            id=order_id,
            owner=request.user,
        )
        previous_status = order.status
        if order.status != Order.STATUS_CANCELLED:
            order.status = Order.STATUS_CANCELLED
            order.save(update_fields=['status', 'updated_at'])
        synchronize_order_sales(order, previous_status=previous_status)
        if previous_status != Order.STATUS_CANCELLED:
            messages.success(request, f'Order #{order.id} has been cancelled.')
    return redirect('order_detail', order_id=order.id)


# ==========================================
# 13. BUSINESS INSIGHTS
# ==========================================

@login_required(login_url='login')
def insights_page(request):
    business_profile = _get_user_profile(request.user)
    date_range = request.GET.get('range', 'all').strip()
    date_from = request.GET.get('date_from', '').strip()
    date_to = request.GET.get('date_to', '').strip()
    analytics = compute_business_analytics(
        request.user,
        date_range=date_range,
        date_from=date_from,
        date_to=date_to,
    )
    context = {
        'business_profile': business_profile,
        'active_page': 'insights',
        **analytics,
    }
    return render(request, 'dashboard/insights.html', context)
from django.contrib import admin
from django.contrib.auth import views as auth_views
from django.urls import path
from django.conf import settings
from django.conf.urls.static import static

from dashboard.views import (
    home,
    business_overview,
    sales_list,
    login_page,
    signup_page,
    add_sale,
    edit_sale,
    delete_sale,
    logout_page,
    profile_page,
    onboarding_page,
    subscription_page,
    product_list,
    product_detail,
    product_create,
    product_edit,
    product_delete,
    supplier_list,
    supplier_detail,
    supplier_create,
    supplier_edit,
    supplier_delete,
    order_list,
    order_detail,
    order_create,
    order_edit,
    order_update_status,
    order_cancel,
    insights_page,
)

urlpatterns = [
    path('admin/', admin.site.urls),

    path('', home, name='home'),

    path('dashboard/', business_overview, name='business_overview'),

    path('sales/', sales_list, name='sales'),

    path('sales/add/', add_sale, name='add_sale'),

    path('sales/edit/<int:sale_id>/', edit_sale, name='edit_sale'),

    path('sales/delete/<int:sale_id>/', delete_sale, name='delete_sale'),

    path('products/', product_list, name='products'),

    path('products/add/', product_create, name='add_product'),

    path('products/<int:product_id>/', product_detail, name='product_detail'),

    path('products/<int:product_id>/edit/', product_edit, name='edit_product'),

    path('products/<int:product_id>/delete/', product_delete, name='delete_product'),

    path('suppliers/', supplier_list, name='suppliers'),

    path('suppliers/add/', supplier_create, name='add_supplier'),

    path('suppliers/<int:supplier_id>/', supplier_detail, name='supplier_detail'),

    path('suppliers/<int:supplier_id>/edit/', supplier_edit, name='edit_supplier'),

    path('suppliers/<int:supplier_id>/delete/', supplier_delete, name='delete_supplier'),

    path('orders/', order_list, name='orders'),

    path('orders/add/', order_create, name='add_order'),

    path('orders/<int:order_id>/', order_detail, name='order_detail'),

    path('orders/<int:order_id>/edit/', order_edit, name='edit_order'),

    path('orders/<int:order_id>/status/', order_update_status, name='update_order_status'),

    path('orders/<int:order_id>/cancel/', order_cancel, name='cancel_order'),

    path('insights/', insights_page, name='insights'),

    path('login/', login_page, name='login'),

    path('signup/', signup_page, name='signup'),

    path('logout/', logout_page, name='logout'),

    path('welcome/', onboarding_page, name='onboarding'),

    path('subscription/', subscription_page, name='subscription'),

    path('profile/', profile_page, name='profile'),

    path(
        'password-reset/',
        auth_views.PasswordResetView.as_view(
            template_name='dashboard/auth/password_reset_form.html',
            email_template_name='dashboard/auth/password_reset_email.txt',
            subject_template_name='dashboard/auth/password_reset_subject.txt',
        ),
        name='password_reset',
    ),
    path(
        'password-reset/done/',
        auth_views.PasswordResetDoneView.as_view(
            template_name='dashboard/auth/password_reset_done.html',
        ),
        name='password_reset_done',
    ),
    path(
        'reset/<uidb64>/<token>/',
        auth_views.PasswordResetConfirmView.as_view(
            template_name='dashboard/auth/password_reset_confirm.html',
        ),
        name='password_reset_confirm',
    ),
    path(
        'reset/done/',
        auth_views.PasswordResetCompleteView.as_view(
            template_name='dashboard/auth/password_reset_complete.html',
        ),
        name='password_reset_complete',
    ),
]

if settings.DEBUG:
    urlpatterns += static(
        settings.MEDIA_URL,
        document_root=settings.MEDIA_ROOT
    )
from datetime import date
from decimal import Decimal
from django.contrib.auth.models import User
from django.test import TestCase
from django.urls import reverse

from .models import BusinessProfile, Order, OrderItem, Product, SalesRecord, Supplier


class StageOneProductsAndFixesTests(TestCase):
    def setUp(self):
        self.user_a = User.objects.create_user(
            username='owner_a@example.com',
            email='owner_a@example.com',
            password='StrongPassword123!',
            first_name='Owner A',
        )
        self.profile_a = BusinessProfile.objects.create(
            owner=self.user_a,
            company_name='Alpha Crafts',
        )
        self.user_b = User.objects.create_user(
            username='owner_b@example.com',
            email='owner_b@example.com',
            password='StrongPassword123!',
            first_name='Owner B',
        )
        # Deliberately no BusinessProfile for user_b to test safe fallback.

    def test_products_requires_login(self):
        response = self.client.get(reverse('products'))
        self.assertRedirects(response, f"{reverse('login')}?next={reverse('products')}")

    def test_business_overview_without_existing_profile_does_not_404(self):
        self.client.force_login(self.user_b)
        response = self.client.get(reverse('business_overview'))
        self.assertEqual(response.status_code, 200)
        self.assertTrue(BusinessProfile.objects.filter(owner=self.user_b).exists())

    def test_product_crud_and_stock_status(self):
        self.client.force_login(self.user_a)

        # Create in-stock, low-stock, and out-of-stock products
        res_create = self.client.post(
            reverse('add_product'),
            {
                'product_name': 'Crochet Rose',
                'category': 'Crochet Flowers',
                'description': 'Handcrafted yarn rose',
                'unit_price': '250.00',
                'cost_price': '100.00',
                'stock_quantity': '25',
            },
        )
        self.assertRedirects(res_create, reverse('products'))
        rose = Product.objects.get(owner=self.user_a, product_name='Crochet Rose')
        self.assertEqual(rose.stock_status, 'In Stock')
        self.assertEqual(rose.unit_profit, Decimal('150.00'))

        Product.objects.create(
            owner=self.user_a,
            product_name='Tulip Vase',
            category='Home Decor',
            unit_price=Decimal('500.00'),
            cost_price=Decimal('250.00'),
            stock_quantity=5,
        )
        Product.objects.create(
            owner=self.user_a,
            product_name='Gift Box',
            category='Packaging',
            unit_price=Decimal('90.00'),
            cost_price=Decimal('40.00'),
            stock_quantity=0,
        )

        # List, KPIs, search, category filter, and price sort
        res_list = self.client.get(reverse('products'))
        self.assertEqual(res_list.status_code, 200)
        self.assertEqual(res_list.context['total_products'], 3)
        self.assertEqual(res_list.context['total_categories'], 3)
        self.assertEqual(res_list.context['products_in_stock'], 2)
        self.assertEqual(res_list.context['low_stock_products'], 1)

        res_search = self.client.get(reverse('products'), {'q': 'Rose'})
        self.assertContains(res_search, 'Crochet Rose')
        self.assertNotContains(res_search, 'Tulip Vase')

        res_sorted = self.client.get(reverse('products'), {'sort': 'price_desc'})
        names = [p.product_name for p in res_sorted.context['products']]
        self.assertEqual(names, ['Tulip Vase', 'Crochet Rose', 'Gift Box'])

        # Detail & Edit
        res_detail = self.client.get(reverse('product_detail', args=[rose.id]))
        self.assertEqual(res_detail.status_code, 200)
        self.assertContains(res_detail, 'Handcrafted yarn rose')

        res_edit = self.client.post(
            reverse('edit_product', args=[rose.id]),
            {
                'product_name': 'Crochet Rose Deluxe',
                'category': 'Crochet Flowers',
                'description': 'Updated',
                'unit_price': '300.00',
                'cost_price': '110.00',
                'stock_quantity': '3',
            },
        )
        self.assertRedirects(res_edit, reverse('products'))
        rose.refresh_from_db()
        self.assertEqual(rose.product_name, 'Crochet Rose Deluxe')
        self.assertEqual(rose.stock_status, 'Low Stock')

        # Delete
        res_delete = self.client.post(reverse('delete_product', args=[rose.id]))
        self.assertRedirects(res_delete, reverse('products'))
        self.assertFalse(Product.objects.filter(id=rose.id).exists())

    def test_product_ownership_isolation(self):
        product_a = Product.objects.create(
            owner=self.user_a,
            product_name='Secret Item',
            category='Private',
            unit_price=Decimal('100.00'),
            cost_price=Decimal('50.00'),
            stock_quantity=10,
        )
        self.client.force_login(self.user_b)

        self.assertEqual(
            self.client.get(reverse('product_detail', args=[product_a.id])).status_code,
            404,
        )
        self.assertEqual(
            self.client.get(reverse('edit_product', args=[product_a.id])).status_code,
            404,
        )
        self.assertEqual(
            self.client.post(reverse('delete_product', args=[product_a.id])).status_code,
            404,
        )
        self.assertTrue(Product.objects.filter(id=product_a.id).exists())

    def test_product_form_validation_rejects_invalid_prices(self):
        self.client.force_login(self.user_a)
        response = self.client.post(
            reverse('add_product'),
            {
                'product_name': 'Bad Item',
                'category': 'Test',
                'unit_price': '0',
                'cost_price': '-5',
                'stock_quantity': '-1',
            },
        )
        self.assertEqual(response.status_code, 200)
        self.assertFalse(Product.objects.filter(product_name='Bad Item').exists())

    def test_existing_sales_module_preserved(self):
        self.client.force_login(self.user_a)
        res_add = self.client.post(
            reverse('add_sale'),
            {
                'product_name': 'Notebook',
                'category': 'Stationery',
                'quantity': '2',
                'unit_price': '150.00',
                'unit_cost': '80.00',
                'sale_date': date(2026, 11, 1).isoformat(),
            },
        )
        self.assertRedirects(res_add, reverse('sales'))
        self.assertTrue(SalesRecord.objects.filter(owner=self.user_a, product_name='Notebook').exists())


class StageTwoSuppliersTests(TestCase):
    def setUp(self):
        self.user_a = User.objects.create_user(
            username='sup_a@example.com',
            email='sup_a@example.com',
            password='StrongPassword123!',
        )
        self.user_b = User.objects.create_user(
            username='sup_b@example.com',
            email='sup_b@example.com',
            password='StrongPassword123!',
        )

    def test_supplier_crud_validation_and_product_association(self):
        self.client.force_login(self.user_a)

        # Invalid phone rejected
        bad_res = self.client.post(
            reverse('add_supplier'),
            {
                'supplier_name': 'Yarn Hub',
                'email': 'yarn@example.com',
                'phone_number': 'not-a-phone',
                'is_active': 'on',
            },
        )
        self.assertEqual(bad_res.status_code, 200)
        self.assertFalse(Supplier.objects.filter(supplier_name='Yarn Hub').exists())

        # Valid create
        ok_res = self.client.post(
            reverse('add_supplier'),
            {
                'supplier_name': 'Yarn Hub',
                'contact_person': 'Ananya',
                'email': 'YARN@example.com',
                'phone_number': '+91 98765 43210',
                'company_name': 'Yarn Hub Pvt Ltd',
                'is_active': 'on',
            },
        )
        self.assertRedirects(ok_res, reverse('suppliers'))
        sup = Supplier.objects.get(owner=self.user_a, supplier_name='Yarn Hub')
        self.assertEqual(sup.email, 'yarn@example.com')

        # Associate product with supplier
        prod_res = self.client.post(
            reverse('add_product'),
            {
                'product_name': 'Cotton Yarn Roll',
                'category': 'Supplies',
                'supplier': sup.id,
                'unit_price': '120.00',
                'cost_price': '70.00',
                'stock_quantity': '30',
            },
        )
        self.assertRedirects(prod_res, reverse('products'))
        product = Product.objects.get(owner=self.user_a, product_name='Cotton Yarn Roll')
        self.assertEqual(product.supplier, sup)

        list_res = self.client.get(reverse('suppliers'))
        self.assertEqual(list_res.context['total_suppliers'], 1)
        self.assertEqual(list_res.context['active_suppliers'], 1)
        self.assertEqual(list_res.context['products_supplied'], 1)

        detail_res = self.client.get(reverse('supplier_detail', args=[sup.id]))
        self.assertContains(detail_res, 'Cotton Yarn Roll')

        # Deleting supplier sets product.supplier to NULL without deleting product
        del_res = self.client.post(reverse('delete_supplier', args=[sup.id]))
        self.assertRedirects(del_res, reverse('suppliers'))
        product.refresh_from_db()
        self.assertIsNone(product.supplier)

    def test_supplier_isolation_and_cross_user_product_linking_blocked(self):
        sup_b = Supplier.objects.create(
            owner=self.user_b,
            supplier_name='User B Vendor',
        )
        self.client.force_login(self.user_a)

        self.assertEqual(
            self.client.get(reverse('supplier_detail', args=[sup_b.id])).status_code,
            404,
        )
        self.assertEqual(
            self.client.post(reverse('delete_supplier', args=[sup_b.id])).status_code,
            404,
        )

        # User A cannot link User B's supplier to User A's product
        res = self.client.post(
            reverse('add_product'),
            {
                'product_name': 'Hijack Test',
                'category': 'Test',
                'supplier': sup_b.id,
                'unit_price': '50.00',
                'cost_price': '20.00',
                'stock_quantity': '5',
            },
        )
        self.assertEqual(res.status_code, 200)
        self.assertFalse(Product.objects.filter(product_name='Hijack Test').exists())


class StageThreeOrdersTests(TestCase):
    def setUp(self):
        self.user_a = User.objects.create_user(
            username='ord_a@example.com',
            email='ord_a@example.com',
            password='StrongPassword123!',
        )
        self.user_b = User.objects.create_user(
            username='ord_b@example.com',
            email='ord_b@example.com',
            password='StrongPassword123!',
        )
        self.p1 = Product.objects.create(
            owner=self.user_a,
            product_name='Rose Bouquet',
            category='Flowers',
            unit_price=Decimal('250.00'),
            cost_price=Decimal('100.00'),
            stock_quantity=20,
        )
        self.p2 = Product.objects.create(
            owner=self.user_a,
            product_name='Greeting Card',
            category='Stationery',
            unit_price=Decimal('50.00'),
            cost_price=Decimal('15.00'),
            stock_quantity=50,
        )
        self.p_other = Product.objects.create(
            owner=self.user_b,
            product_name='Other User Product',
            category='Misc',
            unit_price=Decimal('99.00'),
            cost_price=Decimal('30.00'),
            stock_quantity=10,
        )

    def test_create_multi_product_order_calculates_subtotals_and_total(self):
        self.client.force_login(self.user_a)
        response = self.client.post(
            reverse('add_order'),
            {
                'customer_name': 'Neha Verma',
                'customer_email': 'neha@example.com',
                'customer_phone': '+91 99887 76655',
                'order_date': '2026-11-20',
                'status': 'Pending',
                'notes': 'Deliver by evening',
                'items-TOTAL_FORMS': '2',
                'items-INITIAL_FORMS': '0',
                'items-MIN_NUM_FORMS': '0',
                'items-MAX_NUM_FORMS': '1000',
                'items-0-product': self.p1.id,
                'items-0-quantity': '2',
                'items-0-unit_price': '',
                'items-1-product': self.p2.id,
                'items-1-quantity': '3',
                'items-1-unit_price': '45.00',
            },
        )
        order = Order.objects.get(owner=self.user_a, customer_name='Neha Verma')
        self.assertRedirects(response, reverse('order_detail', args=[order.id]))
        self.assertEqual(order.items.count(), 2)
        # 2 * 250.00 (auto from product) + 3 * 45.00 = 500 + 135 = 635.00
        self.assertEqual(order.total_amount, Decimal('635.00'))

        # Status update and cancel
        self.client.post(reverse('update_order_status', args=[order.id]), {'status': 'Processing'})
        order.refresh_from_db()
        self.assertEqual(order.status, 'Processing')

        self.client.post(reverse('cancel_order', args=[order.id]))
        order.refresh_from_db()
        self.assertEqual(order.status, 'Cancelled')

        # Filter & summary counts on list
        list_res = self.client.get(reverse('orders'), {'status': 'Cancelled'})
        self.assertContains(list_res, 'Neha Verma')
        self.assertEqual(list_res.context['total_orders'], 1)

    def test_order_isolation_and_protected_product_delete(self):
        order_a = Order.objects.create(
            owner=self.user_a,
            customer_name='Private Customer',
            order_date=date(2026, 11, 21),
        )
        OrderItem.objects.create(
            order=order_a,
            product=self.p1,
            quantity=1,
            unit_price=Decimal('250.00'),
        )
        order_a.recalculate_total()

        # User B cannot view, edit, update status, or cancel User A's order
        self.client.force_login(self.user_b)
        self.assertEqual(self.client.get(reverse('order_detail', args=[order_a.id])).status_code, 404)
        self.assertEqual(self.client.post(reverse('cancel_order', args=[order_a.id])).status_code, 404)

        # User A cannot delete p1 while referenced by OrderItem (friendly error, no 500)
        self.client.force_login(self.user_a)
        del_res = self.client.post(reverse('delete_product', args=[self.p1.id]), follow=True)
        self.assertEqual(del_res.status_code, 200)
        self.assertTrue(Product.objects.filter(id=self.p1.id).exists())

        # User A cannot add User B's product to an order
        bad_order = self.client.post(
            reverse('add_order'),
            {
                'customer_name': 'Cross Tenant',
                'order_date': '2026-11-22',
                'status': 'Pending',
                'items-TOTAL_FORMS': '1',
                'items-INITIAL_FORMS': '0',
                'items-MIN_NUM_FORMS': '0',
                'items-MAX_NUM_FORMS': '1000',
                'items-0-product': self.p_other.id,
                'items-0-quantity': '1',
                'items-0-unit_price': '99.00',
            },
        )
        self.assertEqual(bad_order.status_code, 200)
        self.assertFalse(Order.objects.filter(customer_name='Cross Tenant').exists())


class StageFourInsightsTests(TestCase):
    def setUp(self):
        self.user_a = User.objects.create_user(
            username='ins_a@example.com',
            email='ins_a@example.com',
            password='StrongPassword123!',
        )
        self.user_b = User.objects.create_user(
            username='ins_b@example.com',
            email='ins_b@example.com',
            password='StrongPassword123!',
        )

    def test_insights_empty_state_handles_insufficient_data_gracefully(self):
        self.client.force_login(self.user_a)
        response = self.client.get(reverse('insights'))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Start Recording Sales')
        self.assertIsNone(response.context['revenue_growth_pct'])

    def test_insights_calculates_real_metrics_and_isolates_users(self):
        SalesRecord.objects.create(
            owner=self.user_a,
            product_name='Rose Bouquet',
            category='Crochet Flowers',
            quantity=4,
            unit_price=Decimal('250.00'),
            unit_cost=Decimal('100.00'),
            sale_date=date(2026, 10, 10),
        )
        SalesRecord.objects.create(
            owner=self.user_a,
            product_name='Lily Stem',
            category='Crochet Flowers',
            quantity=2,
            unit_price=Decimal('750.00'),
            unit_cost=Decimal('400.00'),
            sale_date=date(2026, 11, 15),
        )
        # User B's huge sale must not affect User A's insights
        SalesRecord.objects.create(
            owner=self.user_b,
            product_name='Secret Yacht',
            category='Luxury',
            quantity=1,
            unit_price=Decimal('999999.00'),
            unit_cost=Decimal('500000.00'),
            sale_date=date(2026, 11, 20),
        )

        self.client.force_login(self.user_a)
        response = self.client.get(reverse('insights'))
        self.assertEqual(response.status_code, 200)
        # Oct: 1000.00, Nov: 1500.00 -> +50.0% growth
        self.assertEqual(response.context['total_revenue'], Decimal('2500.00'))
        self.assertEqual(response.context['total_profit'], Decimal('1300.00'))
        self.assertEqual(response.context['revenue_growth_pct'], 50.0)
        self.assertEqual(response.context['best_selling_product']['product_name'], 'Rose Bouquet')
        self.assertEqual(response.context['most_profitable_product']['product_name'], 'Lily Stem')
        self.assertNotContains(response, 'Secret Yacht')


class StageFiveDashboardIntegrationTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(
            username='dash@example.com',
            email='dash@example.com',
            password='StrongPassword123!',
            first_name='DashUser',
        )
        BusinessProfile.objects.create(owner=self.user, company_name='Insight Studio')

    def test_dashboard_empty_state_has_no_fabricated_chart_data(self):
        self.client.force_login(self.user)
        response = self.client.get(reverse('business_overview'))
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.context['total_products'], 0)
        self.assertEqual(response.context['total_orders'], 0)
        self.assertEqual(response.context['monthly_data'], [])
        self.assertContains(response, 'Insufficient data: add sales records')
        self.assertNotContains(response, 'Placeholder layout')

    def test_dashboard_connects_products_orders_sales_and_monthly_charts(self):
        product = Product.objects.create(
            owner=self.user,
            product_name='Handmade Candle',
            category='Home',
            unit_price=Decimal('300.00'),
            cost_price=Decimal('120.00'),
            stock_quantity=15,
        )
        order = Order.objects.create(
            owner=self.user,
            customer_name='Kabir',
            order_date=date(2026, 11, 25),
        )
        OrderItem.objects.create(
            order=order,
            product=product,
            quantity=2,
            unit_price=Decimal('300.00'),
        )
        order.recalculate_total()

        SalesRecord.objects.create(
            owner=self.user,
            product_name='Handmade Candle',
            category='Home',
            quantity=3,
            unit_price=Decimal('300.00'),
            unit_cost=Decimal('120.00'),
            sale_date=date(2026, 10, 5),
        )
        SalesRecord.objects.create(
            owner=self.user,
            product_name='Handmade Candle',
            category='Home',
            quantity=5,
            unit_price=Decimal('300.00'),
            unit_cost=Decimal('120.00'),
            sale_date=date(2026, 11, 15),
        )

        self.client.force_login(self.user)
        response = self.client.get(reverse('business_overview'))
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.context['total_products'], 1)
        self.assertEqual(response.context['total_orders'], 1)
        self.assertEqual(response.context['total_revenue'], Decimal('2400.00'))
        self.assertEqual(response.context['total_profit'], Decimal('1440.00'))
        self.assertEqual(len(response.context['monthly_data']), 2)
        self.assertContains(response, 'Oct 2026')
        self.assertContains(response, 'Nov 2026')
        self.assertContains(response, reverse('products'))
        self.assertContains(response, reverse('suppliers'))
        self.assertContains(response, reverse('orders'))
        self.assertContains(response, reverse('insights'))

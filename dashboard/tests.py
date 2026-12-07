import io
import tempfile
from datetime import date
from decimal import Decimal
from PIL import Image
from django.contrib.auth.models import User
from django.core.exceptions import ValidationError
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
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
        product = Product.objects.create(
            owner=self.user_a,
            product_name='Notebook',
            category='Stationery',
            unit_price=Decimal('150.00'),
            cost_price=Decimal('80.00'),
            stock_quantity=10,
        )
        self.assertEqual(self.client.get(reverse('add_sale')).status_code, 200)
        res_add = self.client.post(
            reverse('add_sale'),
            {
                'product': product.id,
                'quantity': '2',
                'sale_date': date(2026, 11, 1).isoformat(),
            },
        )
        self.assertRedirects(res_add, reverse('sales'))
        sale = SalesRecord.objects.get(owner=self.user_a)
        self.assertEqual(sale.product, product)
        self.assertEqual(sale.product_name, 'Notebook')
        self.assertEqual(sale.category, 'Stationery')
        self.assertEqual(sale.unit_price, Decimal('150.00'))
        self.assertEqual(sale.unit_cost, Decimal('80.00'))

    def test_sales_keep_historical_prices_and_update_product_units_sold(self):
        self.client.force_login(self.user_a)
        product = Product.objects.create(
            owner=self.user_a,
            product_name='Rose Bouquet',
            category='Flowers',
            unit_price=Decimal('250.00'),
            cost_price=Decimal('100.00'),
            stock_quantity=20,
        )
        sale = SalesRecord.objects.create(
            owner=self.user_a,
            product=product,
            product_name=product.product_name,
            category=product.category,
            quantity=3,
            unit_price=product.unit_price,
            unit_cost=product.cost_price,
            sale_date=date(2026, 11, 1),
        )

        product.unit_price = Decimal('300.00')
        product.cost_price = Decimal('120.00')
        product.product_name = 'Rose Bouquet Updated'
        product.category = 'Decor'
        product.save()
        self.assertEqual(
            self.client.get(reverse('edit_sale', args=[sale.id])).status_code,
            200,
        )
        edit_response = self.client.post(
            reverse('edit_sale', args=[sale.id]),
            {
                'product': product.id,
                'product_name': product.product_name,
                'category': product.category,
                'quantity': '4',
                'unit_price': product.unit_price,
                'unit_cost': product.cost_price,
                'sale_date': date(2026, 11, 2).isoformat(),
            },
        )
        self.assertRedirects(edit_response, reverse('sales'))
        sale.refresh_from_db()
        self.assertEqual(sale.unit_price, Decimal('250.00'))
        self.assertEqual(sale.unit_cost, Decimal('100.00'))
        self.assertEqual(sale.product_name, 'Rose Bouquet Updated')
        self.assertEqual(sale.category, 'Decor')

        product_response = self.client.get(reverse('product_detail', args=[product.id]))
        self.assertEqual(product_response.context['product'].units_sold, 4)
        self.assertEqual(product.stock_quantity, 20)
        product_list = self.client.get(reverse('products'))
        listed_product = product_list.context['products'][0]
        self.assertEqual(listed_product.units_sold, 4)
        overview = self.client.get(reverse('business_overview'))
        self.assertEqual(overview.context['total_revenue'], Decimal('1000.00'))
        self.assertEqual(overview.context['total_profit'], Decimal('600.00'))
        self.assertEqual(
            overview.context['best_selling_product']['product_name'],
            'Rose Bouquet Updated',
        )
        self.assertEqual(
            overview.context['category_performance'][0]['category'],
            'Decor',
        )

        delete_response = self.client.post(reverse('delete_sale', args=[sale.id]))
        self.assertRedirects(delete_response, reverse('sales'))
        overview = self.client.get(reverse('business_overview'))
        self.assertEqual(overview.context['total_revenue'], Decimal('0.00'))
        product_response = self.client.get(reverse('product_detail', args=[product.id]))
        self.assertEqual(product_response.context['product'].units_sold, None)

    def test_product_deletion_preserves_linked_sales_history(self):
        self.client.force_login(self.user_a)
        product = Product.objects.create(
            owner=self.user_a,
            product_name='Retired Product',
            category='Archive',
            unit_price=Decimal('25.00'),
            cost_price=Decimal('10.00'),
        )
        sale = SalesRecord.objects.create(
            owner=self.user_a,
            product=product,
            product_name=product.product_name,
            category=product.category,
            quantity=2,
            unit_price=product.unit_price,
            unit_cost=product.cost_price,
            sale_date=date(2026, 11, 1),
        )

        product.delete()
        sale.refresh_from_db()
        self.assertIsNone(sale.product)
        self.assertEqual(sale.product_name, 'Retired Product')
        self.assertEqual(sale.unit_price, Decimal('25.00'))
        overview = self.client.get(reverse('business_overview'))
        self.assertEqual(overview.context['total_revenue'], Decimal('50.00'))

    def test_sales_cannot_reference_another_owners_product(self):
        product = Product.objects.create(
            owner=self.user_b,
            product_name='Private Product',
            category='Private',
            unit_price=Decimal('10.00'),
            cost_price=Decimal('5.00'),
        )
        with self.assertRaises(ValidationError):
            SalesRecord.objects.create(
                owner=self.user_a,
                product=product,
                product_name=product.product_name,
                category=product.category,
                quantity=1,
                unit_price=product.unit_price,
                unit_cost=product.cost_price,
                sale_date=date(2026, 11, 1),
            )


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
        # Prices are always taken from the catalogue: 2 * 250.00 + 3 * 50.00.
        self.assertEqual(order.total_amount, Decimal('650.00'))
        self.p1.refresh_from_db()
        self.assertEqual(self.p1.stock_quantity, 20)
        self.assertEqual(
            list(order.items.order_by('id').values_list('unit_price', flat=True)),
            [Decimal('250.00'), Decimal('50.00')],
        )

        # Status update and cancel
        self.client.post(reverse('update_order_status', args=[order.id]), {'status': 'Processing'})
        order.refresh_from_db()
        self.assertEqual(order.status, 'Processing')

        self.client.post(reverse('cancel_order', args=[order.id]))
        order.refresh_from_db()
        self.assertEqual(order.status, 'Cancelled')
        overview = self.client.get(reverse('business_overview'))
        self.assertEqual(overview.context['cancelled_orders'], 1)
        self.assertEqual(overview.context['pending_orders'], 0)

        # Filter & summary counts on list
        list_res = self.client.get(reverse('orders'), {'status': 'Cancelled'})
        self.assertContains(list_res, 'Neha Verma')
        self.assertEqual(list_res.context['total_orders'], 1)

    def test_completed_order_syncs_sales_once_and_status_reversals_remove_them(self):
        manual_sale = SalesRecord.objects.create(
            owner=self.user_a,
            product=self.p1,
            product_name=self.p1.product_name,
            category=self.p1.category,
            quantity=1,
            unit_price=Decimal('10.00'),
            unit_cost=Decimal('4.00'),
            sale_date=date(2026, 11, 19),
        )
        order = Order.objects.create(
            owner=self.user_a,
            customer_name='Completed Customer',
            order_date=date(2026, 11, 20),
        )
        item_one = OrderItem.objects.create(
            order=order,
            product=self.p1,
            quantity=2,
            unit_price=Decimal('250.00'),
        )
        item_two = OrderItem.objects.create(
            order=order,
            product=self.p2,
            quantity=3,
            unit_price=Decimal('50.00'),
        )
        order.recalculate_total()
        self.p1.cost_price = Decimal('125.00')
        self.p1.save()

        self.client.force_login(self.user_a)
        self.client.post(
            reverse('update_order_status', args=[order.id]),
            {'status': Order.STATUS_PROCESSING},
        )
        self.assertFalse(SalesRecord.objects.filter(order_item__order=order).exists())
        self.client.post(
            reverse('update_order_status', args=[order.id]),
            {'status': Order.STATUS_COMPLETED},
        )

        generated_sales = SalesRecord.objects.filter(order_item__order=order)
        self.assertEqual(generated_sales.count(), 2)
        first_sale = generated_sales.get(order_item=item_one)
        self.assertEqual(first_sale.product_name, self.p1.product_name)
        self.assertEqual(first_sale.category, self.p1.category)
        self.assertEqual(first_sale.quantity, 2)
        self.assertEqual(first_sale.unit_price, Decimal('250.00'))
        self.assertEqual(first_sale.unit_cost, Decimal('100.00'))
        order.refresh_from_db()
        self.assertEqual(first_sale.sale_date, order.completed_at)
        self.assertEqual(item_two.unit_cost, Decimal('15.00'))

        self.client.post(
            reverse('update_order_status', args=[order.id]),
            {'status': Order.STATUS_COMPLETED},
        )
        self.assertEqual(generated_sales.count(), 2)
        overview = self.client.get(reverse('business_overview'))
        self.assertEqual(overview.context['total_revenue'], Decimal('660.00'))
        self.assertEqual(overview.context['total_profit'], Decimal('411.00'))
        self.assertEqual(overview.context['total_units'], 6)

        self.client.post(
            reverse('update_order_status', args=[order.id]),
            {'status': Order.STATUS_PROCESSING},
        )
        self.assertFalse(generated_sales.exists())
        overview = self.client.get(reverse('business_overview'))
        self.assertEqual(overview.context['total_revenue'], Decimal('10.00'))
        self.assertEqual(overview.context['total_profit'], Decimal('6.00'))
        self.assertTrue(SalesRecord.objects.filter(pk=manual_sale.pk).exists())
        self.assertEqual(overview.context['processing_orders'], 1)

        self.client.post(
            reverse('update_order_status', args=[order.id]),
            {'status': Order.STATUS_COMPLETED},
        )
        self.assertEqual(generated_sales.count(), 2)
        self.client.post(reverse('cancel_order', args=[order.id]))
        self.assertFalse(generated_sales.exists())
        overview = self.client.get(reverse('business_overview'))
        self.assertEqual(overview.context['total_revenue'], Decimal('10.00'))
        self.assertEqual(overview.context['cancelled_orders'], 1)

    def test_order_created_as_completed_creates_its_sales(self):
        self.client.force_login(self.user_a)
        response = self.client.post(
            reverse('add_order'),
            {
                'customer_name': 'Completed At Creation',
                'customer_email': '',
                'customer_phone': '',
                'order_date': '2026-11-20',
                'status': Order.STATUS_COMPLETED,
                'notes': '',
                'items-TOTAL_FORMS': '1',
                'items-INITIAL_FORMS': '0',
                'items-MIN_NUM_FORMS': '0',
                'items-MAX_NUM_FORMS': '1000',
                'items-0-product': self.p1.id,
                'items-0-quantity': '2',
                'items-0-unit_price': '1.00',
            },
        )
        order = Order.objects.get(customer_name='Completed At Creation')
        self.assertRedirects(response, reverse('order_detail', args=[order.id]))
        sale = SalesRecord.objects.get(order_item__order=order)
        self.assertEqual(sale.quantity, 2)
        self.assertEqual(sale.unit_price, Decimal('250.00'))
        self.assertEqual(sale.unit_cost, Decimal('100.00'))
        self.assertEqual(order.completed_at, sale.sale_date)

    def test_editing_completed_order_item_updates_linked_sale(self):
        order = Order.objects.create(
            owner=self.user_a,
            customer_name='Edit Completed Customer',
            order_date=date(2026, 11, 20),
        )
        item = OrderItem.objects.create(
            order=order,
            product=self.p1,
            quantity=2,
            unit_price=Decimal('250.00'),
        )
        order.recalculate_total()
        self.client.force_login(self.user_a)
        self.client.post(
            reverse('update_order_status', args=[order.id]),
            {'status': Order.STATUS_COMPLETED},
        )
        sale = SalesRecord.objects.get(order_item=item)

        response = self.client.post(
            reverse('edit_order', args=[order.id]),
            {
                'customer_name': order.customer_name,
                'customer_email': '',
                'customer_phone': '',
                'order_date': order.order_date.isoformat(),
                'status': Order.STATUS_COMPLETED,
                'notes': '',
                'items-TOTAL_FORMS': '1',
                'items-INITIAL_FORMS': '1',
                'items-MIN_NUM_FORMS': '0',
                'items-MAX_NUM_FORMS': '1000',
                'items-0-id': item.id,
                'items-0-product': self.p2.id,
                'items-0-quantity': '4',
                'items-0-unit_price': '999.00',
            },
        )
        self.assertRedirects(response, reverse('order_detail', args=[order.id]))

        item.refresh_from_db()
        sale.refresh_from_db()
        order.refresh_from_db()
        self.assertEqual(sale.pk, SalesRecord.objects.get(order_item=item).pk)
        self.assertEqual(SalesRecord.objects.filter(order_item__order=order).count(), 1)
        self.assertEqual(sale.product, self.p2)
        self.assertEqual(sale.quantity, 4)
        self.assertEqual(sale.unit_price, Decimal('50.00'))
        self.assertEqual(sale.unit_cost, Decimal('15.00'))
        self.assertEqual(order.total_amount, Decimal('200.00'))
        overview = self.client.get(reverse('business_overview'))
        self.assertEqual(overview.context['total_revenue'], Decimal('200.00'))
        self.assertEqual(overview.context['total_profit'], Decimal('140.00'))

    def test_preexisting_completed_order_is_not_backfilled_by_edit(self):
        order = Order.objects.create(
            owner=self.user_a,
            customer_name='Legacy Completed Customer',
            order_date=date(2026, 11, 20),
            status=Order.STATUS_COMPLETED,
        )
        item = OrderItem.objects.create(
            order=order,
            product=self.p1,
            quantity=1,
            unit_price=Decimal('250.00'),
        )
        order.recalculate_total()
        self.client.force_login(self.user_a)

        response = self.client.post(
            reverse('edit_order', args=[order.id]),
            {
                'customer_name': order.customer_name,
                'customer_email': '',
                'customer_phone': '',
                'order_date': order.order_date.isoformat(),
                'status': Order.STATUS_COMPLETED,
                'notes': 'Edited legacy order',
                'items-TOTAL_FORMS': '1',
                'items-INITIAL_FORMS': '1',
                'items-MIN_NUM_FORMS': '0',
                'items-MAX_NUM_FORMS': '1000',
                'items-0-id': item.id,
                'items-0-product': self.p1.id,
                'items-0-quantity': '2',
                'items-0-unit_price': '250.00',
            },
        )
        self.assertRedirects(response, reverse('order_detail', args=[order.id]))
        self.assertFalse(SalesRecord.objects.filter(order_item__order=order).exists())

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
        foreign_order = Order.objects.create(
            owner=self.user_a,
            customer_name='Owner A',
            order_date=date(2026, 11, 23),
        )
        with self.assertRaises(ValidationError):
            OrderItem.objects.create(
                order=foreign_order,
                product=self.p_other,
                quantity=1,
                unit_price=Decimal('99.00'),
            )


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
            product=product,
            product_name='Handmade Candle',
            category='Home',
            quantity=3,
            unit_price=Decimal('300.00'),
            unit_cost=Decimal('120.00'),
            sale_date=date(2026, 10, 5),
        )
        SalesRecord.objects.create(
            owner=self.user,
            product=product,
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
        self.assertEqual(response.context['pending_orders'], 1)
        self.assertEqual(response.context['processing_orders'], 0)
        self.assertEqual(response.context['completed_orders'], 0)
        self.assertEqual(
            [row['count'] for row in response.context['order_status_distribution']],
            [1, 0, 0, 0],
        )
        product_response = self.client.get(reverse('product_detail', args=[product.id]))
        self.assertEqual(product_response.context['product'].units_sold, 8)
        self.assertEqual(product.stock_quantity, 15)
        self.assertEqual(response.context['total_revenue'], Decimal('2400.00'))
        self.assertEqual(response.context['total_profit'], Decimal('1440.00'))
        self.assertEqual(len(response.context['monthly_data']), 2)
        self.assertContains(response, 'Oct 2026')
        self.assertContains(response, 'Nov 2026')
        self.assertContains(response, reverse('products'))
        self.assertContains(response, reverse('suppliers'))
        self.assertContains(response, reverse('orders'))
        self.assertContains(response, reverse('insights'))
        self.assertContains(response, reverse('subscription'))


class StageSixComprehensiveAuditTests(TestCase):
    def setUp(self):
        self.user_a = User.objects.create_user(
            username='audit_a@example.com',
            email='audit_a@example.com',
            password='StrongPassword123!',
            first_name='Audit Owner',
        )
        self.profile_a = BusinessProfile.objects.create(
            owner=self.user_a,
            company_name='Audit Studio',
        )
        self.user_b = User.objects.create_user(
            username='audit_b@example.com',
            email='audit_b@example.com',
            password='StrongPassword123!',
            first_name='Other Owner',
        )
        self.profile_b = BusinessProfile.objects.create(
            owner=self.user_b,
            company_name='Other Studio',
        )

    def test_duplicate_product_and_supplier_blocked_per_owner_only(self):
        self.client.force_login(self.user_a)
        sup_res = self.client.post(reverse('add_supplier'), {
            'supplier_name': 'Flora Supply',
            'email': 'flora@example.com',
            'is_active': 'on',
        })
        self.assertRedirects(sup_res, reverse('suppliers'))

        dup_sup = self.client.post(reverse('add_supplier'), {
            'supplier_name': 'flora supply',
            'email': 'flora2@example.com',
            'is_active': 'on',
        })
        self.assertEqual(dup_sup.status_code, 200)
        self.assertEqual(Supplier.objects.filter(owner=self.user_a).count(), 1)

        sup = Supplier.objects.get(owner=self.user_a)
        prod_res = self.client.post(reverse('add_product'), {
            'product_name': 'Ceramic Vase',
            'category': 'Decor',
            'supplier': sup.id,
            'unit_price': '400.00',
            'cost_price': '180.00',
            'stock_quantity': '12',
        })
        self.assertRedirects(prod_res, reverse('products'))

        dup_prod = self.client.post(reverse('add_product'), {
            'product_name': 'ceramic vase',
            'category': 'Decor',
            'unit_price': '450.00',
            'cost_price': '200.00',
            'stock_quantity': '5',
        })
        self.assertEqual(dup_prod.status_code, 200)
        self.assertEqual(Product.objects.filter(owner=self.user_a).count(), 1)

        # User B can use the same supplier and product names in their own workspace
        self.client.force_login(self.user_b)
        self.assertRedirects(
            self.client.post(reverse('add_supplier'), {'supplier_name': 'Flora Supply', 'is_active': 'on'}),
            reverse('suppliers'),
        )
        self.assertRedirects(
            self.client.post(reverse('add_product'), {
                'product_name': 'Ceramic Vase',
                'category': 'Decor',
                'unit_price': '400.00',
                'cost_price': '180.00',
                'stock_quantity': '10',
            }),
            reverse('products'),
        )

    def test_end_to_end_cross_module_synchronisation_and_historical_price_preservation(self):
        self.client.force_login(self.user_a)

        # 1. Supplier -> Product
        self.client.post(reverse('add_supplier'), {
            'supplier_name': 'Craft Wholesalers',
            'is_active': 'on',
        })
        supplier = Supplier.objects.get(owner=self.user_a)

        self.client.post(reverse('add_product'), {
            'product_name': 'Silk Scarf',
            'category': 'Apparel',
            'supplier': supplier.id,
            'unit_price': '500.00',
            'cost_price': '200.00',
            'stock_quantity': '8',
        })
        self.client.post(reverse('add_product'), {
            'product_name': 'Gift Box',
            'category': 'Packaging',
            'unit_price': '100.00',
            'cost_price': '30.00',
            'stock_quantity': '0',
        }, follow=True)
        scarf = Product.objects.get(owner=self.user_a, product_name='Silk Scarf')
        box = Product.objects.get(owner=self.user_a, product_name='Gift Box')

        # 2. Verify product appears in Sales & Orders forms and supplier filter works
        prod_filtered = self.client.get(reverse('products'), {'supplier': supplier.id})
        self.assertEqual([p.product_name for p in prod_filtered.context['products']], ['Silk Scarf'])
        self.assertContains(prod_filtered, 'Silk Scarf')
        self.assertNotContains(prod_filtered, 'Gift Box')
        self.assertEqual(prod_filtered.context['total_stock'], 8)

        # 3. Create multi-product order (Pending -> Processing -> Completed)
        self.client.post(reverse('add_order'), {
            'customer_name': 'Riya Sen',
            'customer_email': 'riya@example.com',
            'order_date': '2026-10-15',
            'status': Order.STATUS_PENDING,
            'items-TOTAL_FORMS': '2',
            'items-INITIAL_FORMS': '0',
            'items-MIN_NUM_FORMS': '0',
            'items-MAX_NUM_FORMS': '1000',
            'items-0-product': scarf.id,
            'items-0-quantity': '2',
            'items-1-product': box.id,
            'items-1-quantity': '1',
        })
        order = Order.objects.get(owner=self.user_a, customer_name='Riya Sen')
        self.assertEqual(order.total_amount, Decimal('1100.00'))
        self.assertFalse(SalesRecord.objects.filter(owner=self.user_a).exists())

        self.client.post(reverse('update_order_status', args=[order.id]), {'status': Order.STATUS_PROCESSING})
        self.assertFalse(SalesRecord.objects.filter(owner=self.user_a).exists())

        self.client.post(reverse('update_order_status', args=[order.id]), {'status': Order.STATUS_COMPLETED})
        self.assertEqual(SalesRecord.objects.filter(order_item__order=order).count(), 2)

        overview = self.client.get(reverse('business_overview'))
        self.assertEqual(overview.context['total_revenue'], Decimal('1100.00'))
        self.assertEqual(overview.context['total_profit'], Decimal('670.00'))

        # 4. Change product catalogue price & confirm historical order/sales stay unchanged
        self.client.post(reverse('edit_product', args=[scarf.id]), {
            'product_name': 'Silk Scarf',
            'category': 'Apparel',
            'supplier': supplier.id,
            'unit_price': '999.00',
            'cost_price': '400.00',
            'stock_quantity': '8',
        })
        scarf_sale = SalesRecord.objects.get(order_item__order=order, product=scarf)
        self.assertEqual(scarf_sale.unit_price, Decimal('500.00'))
        self.assertEqual(scarf_sale.unit_cost, Decimal('200.00'))

        # 5. Edit completed order quantities -> no duplicate sales, updated revenue
        items = list(order.items.order_by('id'))
        self.client.post(reverse('edit_order', args=[order.id]), {
            'customer_name': 'Riya Sen',
            'order_date': '2026-10-15',
            'status': Order.STATUS_COMPLETED,
            'items-TOTAL_FORMS': '2',
            'items-INITIAL_FORMS': '2',
            'items-MIN_NUM_FORMS': '0',
            'items-MAX_NUM_FORMS': '1000',
            'items-0-id': items[0].id,
            'items-0-product': scarf.id,
            'items-0-quantity': '3',
            'items-1-id': items[1].id,
            'items-1-product': box.id,
            'items-1-quantity': '1',
        })
        self.assertEqual(SalesRecord.objects.filter(order_item__order=order).count(), 2)
        overview = self.client.get(reverse('business_overview'))
        self.assertEqual(overview.context['total_revenue'], Decimal('1600.00'))

        # 6. Cancel order -> revenue excluded
        self.client.post(reverse('cancel_order', args=[order.id]))
        overview = self.client.get(reverse('business_overview'))
        self.assertEqual(overview.context['total_revenue'], Decimal('0.00'))
        self.assertEqual(overview.context['cancelled_orders'], 1)

    def test_sales_search_date_filter_pagination_and_validation(self):
        product = Product.objects.create(
            owner=self.user_a,
            product_name='Handloom Bag',
            category='Bags',
            unit_price=Decimal('200.00'),
            cost_price=Decimal('80.00'),
            stock_quantity=20,
        )
        for day in range(1, 12):
            SalesRecord.objects.create(
                owner=self.user_a,
                product=product,
                product_name=product.product_name,
                category=product.category,
                quantity=1,
                unit_price=Decimal('200.00'),
                unit_cost=Decimal('80.00'),
                sale_date=date(2026, 10, day),
            )
        self.client.force_login(self.user_a)

        # Page 1 & Page 2 preserve full totals
        res_p1 = self.client.get(reverse('sales'))
        res_p2 = self.client.get(reverse('sales'), {'page': 2})
        self.assertEqual(res_p1.context['totals']['sales'], Decimal('2200.00'))
        self.assertEqual(res_p2.context['totals']['sales'], Decimal('2200.00'))
        self.assertEqual(len(res_p1.context['sales']), 8)
        self.assertEqual(len(res_p2.context['sales']), 3)

        # Date filtering & invalid date safety (no 500 error)
        res_filtered = self.client.get(reverse('sales'), {
            'q': 'Handloom',
            'date_from': '2026-10-05',
            'date_to': '2026-10-07',
        })
        self.assertEqual(res_filtered.context['totals']['sales'], Decimal('600.00'))

        res_bad_date = self.client.get(reverse('sales'), {'date_from': 'not-a-date'})
        self.assertEqual(res_bad_date.status_code, 200)
        res_bad_order_date = self.client.get(reverse('orders'), {'date_to': 'invalid'})
        self.assertEqual(res_bad_order_date.status_code, 200)

        # Invalid negative price/cost/quantity rejected on add_sale
        bad_sale = self.client.post(reverse('add_sale'), {
            'product': product.id,
            'quantity': '0',
            'sale_date': '2026-10-12',
        })
        self.assertEqual(bad_sale.status_code, 200)
        self.assertEqual(SalesRecord.objects.filter(owner=self.user_a).count(), 11)

        with self.assertRaises(ValidationError):
            SalesRecord.objects.create(
                owner=self.user_a,
                product_name='Invalid',
                category='Test',
                quantity=1,
                unit_price=Decimal('-10.00'),
                unit_cost=Decimal('5.00'),
                sale_date=date(2026, 10, 12),
            )

    def test_insights_fills_zero_sales_calendar_months_and_filters_by_date(self):
        SalesRecord.objects.create(
            owner=self.user_a,
            product_name='Item Jan',
            category='Cat A',
            quantity=2,
            unit_price=Decimal('500.00'),
            unit_cost=Decimal('200.00'),
            sale_date=date(2026, 1, 10),
        )
        SalesRecord.objects.create(
            owner=self.user_a,
            product_name='Item Mar',
            category='Cat B',
            quantity=1,
            unit_price=Decimal('400.00'),
            unit_cost=Decimal('150.00'),
            sale_date=date(2026, 3, 12),
        )
        self.client.force_login(self.user_a)

        res_all = self.client.get(reverse('insights'))
        labels = [m['label'] for m in res_all.context['monthly_data']]
        self.assertEqual(labels, ['Jan 2026', 'Feb 2026', 'Mar 2026'])
        self.assertEqual(res_all.context['monthly_data'][1]['revenue'], Decimal('0.00'))

        res_custom = self.client.get(reverse('insights'), {
            'range': 'custom',
            'date_from': '2026-03-01',
            'date_to': '2026-03-31',
        })
        self.assertEqual(res_custom.context['total_revenue'], Decimal('400.00'))
        self.assertEqual(len(res_custom.context['monthly_data']), 1)

    def test_onboarding_first_login_only_profile_updates_and_subscription(self):
        # First login -> onboarding
        login_res_1 = self.client.post(reverse('login'), {
            'loginEmail': 'audit_a@example.com',
            'loginPassword': 'StrongPassword123!',
        })
        self.assertRedirects(login_res_1, reverse('onboarding'))

        # Complete onboarding -> overview
        done_res = self.client.post(reverse('onboarding'))
        self.assertRedirects(done_res, reverse('business_overview'))

        # Logout and second login -> goes directly to business_overview
        self.client.post(reverse('logout'))
        login_res_2 = self.client.post(reverse('login'), {
            'loginEmail': 'audit_a@example.com',
            'loginPassword': 'StrongPassword123!',
        })
        self.assertRedirects(login_res_2, reverse('business_overview'))

        # Profile update (name, email, company)
        prof_res = self.client.post(reverse('profile'), {
            'action': 'update_profile',
            'full_name': 'Audit Updated',
            'email': 'audit_new@example.com',
            'company_name': 'Audit Studio Pro',
        })
        self.assertRedirects(prof_res, reverse('profile'))
        self.user_a.refresh_from_db()
        self.profile_a.refresh_from_db()
        self.assertEqual(self.user_a.first_name, 'Audit Updated')
        self.assertEqual(self.user_a.email, 'audit_new@example.com')
        self.assertEqual(self.user_a.username, 'audit_new@example.com')
        self.assertEqual(self.profile_a.company_name, 'Audit Studio Pro')

        # Password change keeps session authenticated
        pw_res = self.client.post(reverse('profile'), {
            'action': 'change_password',
            'old_password': 'StrongPassword123!',
            'new_password1': 'NewStrongPass456!',
            'new_password2': 'NewStrongPass456!',
        })
        self.assertRedirects(pw_res, reverse('profile'))
        self.assertEqual(self.client.get(reverse('business_overview')).status_code, 200)

        # Subscription page & upgrade notice
        sub_get = self.client.get(reverse('subscription'))
        self.assertContains(sub_get, 'InsightHub Free')
        self.assertContains(sub_get, 'Coming Soon')
        sub_post = self.client.post(reverse('subscription'), follow=True)
        self.assertContains(sub_post, 'coming soon')

    @override_settings(MEDIA_ROOT=tempfile.gettempdir())
    def test_profile_image_upload_validation_and_public_password_reset(self):
        self.client.force_login(self.user_a)

        # Reject invalid extension
        bad_file = SimpleUploadedFile('notes.txt', b'not an image', content_type='text/plain')
        bad_res = self.client.post(reverse('profile'), {
            'action': 'update_photo',
            'profile_image': bad_file,
        })
        self.assertEqual(bad_res.status_code, 200)
        self.profile_a.refresh_from_db()
        self.assertFalse(bool(self.profile_a.profile_image))

        # Accept valid PNG
        buf = io.BytesIO()
        Image.new('RGB', (40, 40), color=(37, 99, 235)).save(buf, format='PNG')
        good_file = SimpleUploadedFile('avatar.png', buf.getvalue(), content_type='image/png')
        ok_res = self.client.post(reverse('profile'), {
            'action': 'update_photo',
            'profile_image': good_file,
        })
        self.assertRedirects(ok_res, reverse('profile'))
        self.profile_a.refresh_from_db()
        self.assertTrue(bool(self.profile_a.profile_image))
        self.profile_a.profile_image.delete(save=False)

        # Public landing & password reset pages render cleanly
        self.client.post(reverse('logout'))
        self.assertEqual(self.client.get(reverse('home')).status_code, 200)
        self.assertEqual(self.client.get(reverse('password_reset')).status_code, 200)
        reset_post = self.client.post(reverse('password_reset'), {'email': 'audit_a@example.com'})
        self.assertRedirects(reset_post, reverse('password_reset_done'))
        # Unauthenticated users cannot access protected workspace pages
        self.assertRedirects(
            self.client.get(reverse('subscription')),
            f"{reverse('login')}?next={reverse('subscription')}",
        )

import json

from django.urls import reverse

from apps.inventory.models import Category, Product, PromoterStock
from apps.sales.models import OrderItem, OrderSale
from utils.testing import FlowTestCase


class InventoryPermissionTests(FlowTestCase):
    def setUp(self):
        self.admin = self.make_user('admin', 'admin')
        self.client_user = self.make_user('cliente')
        self.promoter = self.make_user('promotor', 'promoter')
        self.chip = self.make_product(type=Product.Type.CHIP, description='Chip')

    def test_client_cannot_delete_product(self):
        self.login(self.client_user)
        response = self.client.post(
            reverse('inventory:delete_product', args=[self.chip.id]))

        self.assertEqual(response.status_code, 404)
        self.assertTrue(Product.objects.filter(id=self.chip.id).exists())

    def test_client_cannot_create_category(self):
        self.login(self.client_user)
        response = self.client.post(
            reverse('inventory:create_category'),
            json.dumps({'action': 'create', 'name': 'hack'}),
            content_type='application/json',
        )

        self.assertEqual(response.status_code, 404)
        self.assertFalse(Category.objects.exists())

    def test_admin_creates_category(self):
        self.login(self.admin)
        response = self.client.post(
            reverse('inventory:create_category'),
            json.dumps({'action': 'create', 'name': 'Capas'}),
            content_type='application/json',
        )

        self.assertEqual(response.status_code, 201)

    def test_client_cannot_dispatch_stock_to_self(self):
        self.login(self.client_user)
        response = self.client.post(reverse('inventory:create_promoter_inventory'), {
            'product_id': self.chip.id, 'promoter_id': self.client_user.id, 'quantity': 3,
        })

        self.assertEqual(response.status_code, 404)
        self.chip.refresh_from_db()
        self.assertEqual(self.chip.stock_quantity, 10)

    def test_admin_cannot_dispatch_to_client(self):
        self.login(self.admin)
        response = self.client.post(reverse('inventory:create_promoter_inventory'), {
            'product_id': self.chip.id, 'promoter_id': self.client_user.id, 'quantity': 3,
        })

        self.assertEqual(response.status_code, 404)
        self.assertFalse(PromoterStock.objects.exists())

    def test_admin_dispatches_to_promoter(self):
        self.login(self.admin)
        self.client.post(reverse('inventory:create_promoter_inventory'), {
            'product_id': self.chip.id, 'promoter_id': self.promoter.id,
            'quantity': 3, 'sale_price': '20', 'service_fee': '5',
        })

        self.chip.refresh_from_db()
        self.assertEqual(self.chip.stock_quantity, 7)
        self.assertEqual(PromoterStock.objects.get(promoter=self.promoter).quantity, 3)

    def test_client_cannot_check_promoter_prices(self):
        self.login(self.client_user)
        response = self.client.get(reverse('inventory:promoter_inventory_check'), {
            'product_id': self.chip.id, 'promoter_id': self.promoter.id,
        })

        self.assertEqual(response.status_code, 404)


class ReturnToInventoryTests(FlowTestCase):
    def setUp(self):
        self.admin = self.make_user('admin', 'admin')
        self.promoter = self.make_user('promotor', 'promoter')
        self.chip = self.make_product(type=Product.Type.CHIP, description='Chip')
        self.stock = PromoterStock.objects.create(
            promoter=self.promoter, product=self.chip, quantity=5)
        self.login(self.admin)
        self.url = reverse('inventory:return_promoter_inventory')

    def assert_unchanged(self):
        self.stock.refresh_from_db()
        self.chip.refresh_from_db()
        self.assertEqual(self.stock.quantity, 5)
        self.assertEqual(self.chip.stock_quantity, 10)

    def test_returning_more_than_available_is_rejected(self):
        response = self.client.post(self.url, {'stock_id': self.stock.id, 'quantity': 99})

        self.assertRedirects(response, reverse('inventory:promoter_inventory_list'))
        self.assert_unchanged()

    def test_negative_quantity_is_rejected(self):
        response = self.client.post(self.url, {'stock_id': self.stock.id, 'quantity': -3})

        self.assertRedirects(response, reverse('inventory:promoter_inventory_list'))
        self.assert_unchanged()

    def test_valid_return_moves_stock_back(self):
        self.client.post(self.url, {'stock_id': self.stock.id, 'quantity': 2})

        self.stock.refresh_from_db()
        self.chip.refresh_from_db()
        self.assertEqual(self.stock.quantity, 3)
        self.assertEqual(self.chip.stock_quantity, 12)


class DeleteProductTests(FlowTestCase):
    def test_product_used_in_order_is_not_deleted(self):
        admin = self.make_user('admin', 'admin')
        product = self.make_product()
        order = OrderSale.objects.create(client=admin)
        OrderItem.objects.create(order=order, product=product, quantity=1, unit_price=10)
        self.login(admin)

        response = self.client.post(reverse('inventory:delete_product', args=[product.id]))

        self.assertRedirects(response, reverse('inventory:inventory_list'))
        self.assertTrue(Product.objects.filter(id=product.id).exists())


class PromoterInventoryAccessTests(FlowTestCase):
    def test_superuser_without_type_can_open_promoter_inventory(self):
        from django.contrib.auth import get_user_model
        superuser = get_user_model().objects.create_superuser(
            username='root', email='root@example.com', password='x')
        self.login(superuser)

        self.assertEqual(
            self.client.get(reverse('inventory:promoter_inventory_list')).status_code, 200)

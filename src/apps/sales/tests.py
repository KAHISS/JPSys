from django.urls import reverse

from apps.inventory.models import Product, PromoterStock
from apps.sales.models import ChipSale, OrderItem, OrderSale
from apps.users.models import Address
from utils.reporting_metrics import get_orders_sales_metrics
from utils.testing import FlowTestCase


class OrderTestCase(FlowTestCase):
    def setUp(self):
        self.admin = self.make_user('admin', 'admin')
        self.buyer = self.make_user('comprador')
        self.other = self.make_user('outro')
        self.product = self.make_product(stock_quantity=10)
        self.order = OrderSale.objects.create(client=self.buyer)
        # Criar o item baixa 2 unidades do estoque (fica 8).
        self.item = OrderItem.objects.create(
            order=self.order, product=self.product, quantity=2, unit_price=10)

    def refresh(self):
        self.product.refresh_from_db()
        self.order.refresh_from_db()


class OrderAccessTests(OrderTestCase):
    def test_client_cannot_see_other_clients_order(self):
        Address.objects.create(user=self.buyer, address='Rua Secreta')
        self.login(self.other)

        response = self.client.get(reverse('sales:order_resume', args=[self.order.id]))

        self.assertEqual(response.status_code, 404)

    def test_client_sees_own_order(self):
        self.login(self.buyer)

        response = self.client.get(reverse('sales:order_resume', args=[self.order.id]))

        self.assertEqual(response.status_code, 200)


class OrderStockTests(OrderTestCase):
    def setUp(self):
        super().setUp()
        self.login(self.admin)

    def test_cancel_through_edit_form_returns_stock(self):
        self.client.post(reverse('sales:order_resume', args=[self.order.id]), {
            'client': self.buyer.id, 'status': 'canceled', 'payment_method': 'pix',
        })

        self.refresh()
        self.assertEqual(self.order.status, OrderSale.Status.CANCELED)
        self.assertEqual(self.product.stock_quantity, 10)

    def test_cancel_button_returns_stock_once(self):
        url = reverse('sales:cancel_order', args=[self.order.id])
        self.client.post(url)
        self.client.post(url)

        self.refresh()
        self.assertEqual(self.product.stock_quantity, 10)

    def test_editing_item_above_stock_changes_nothing(self):
        self.client.post(reverse('sales:update_order_item', args=[self.item.id]), {
            'quantity': 50,
        })

        self.item.refresh_from_db()
        self.refresh()
        self.assertEqual(self.item.quantity, 2)
        self.assertEqual(self.product.stock_quantity, 8)
        self.assertEqual(self.order.total_value, 20)

    def test_editing_item_updates_stock_and_total(self):
        self.client.post(reverse('sales:update_order_item', args=[self.item.id]), {
            'quantity': 3,
        })

        self.refresh()
        self.assertEqual(self.product.stock_quantity, 7)
        self.assertEqual(self.order.total_quantity, 3)
        self.assertEqual(self.order.total_value, 30)

    def test_zero_quantity_is_rejected(self):
        self.client.post(reverse('sales:update_order_item', args=[self.item.id]), {
            'quantity': 0,
        })

        self.item.refresh_from_db()
        self.assertEqual(self.item.quantity, 2)

    def test_removing_last_item_zeroes_order_and_returns_stock(self):
        self.client.post(reverse('sales:delete_order_item', args=[self.item.id]))

        self.refresh()
        self.assertFalse(self.order.items.exists())
        self.assertEqual(self.order.total_value, 0)
        self.assertEqual(self.order.total_quantity, 0)
        self.assertEqual(self.product.stock_quantity, 10)

    def test_adding_item_above_stock_is_rejected(self):
        other = self.make_product(description='Fone', stock_quantity=1)
        self.client.post(reverse('sales:add_order_item', args=[self.order.id]), {
            'product_id': other.id, 'quantity': 5,
        })

        self.assertFalse(self.order.items.filter(product=other).exists())

    def test_canceled_order_items_are_locked(self):
        self.order.cancel()
        self.client.post(reverse('sales:update_order_item', args=[self.item.id]), {
            'quantity': 1,
        })

        self.item.refresh_from_db()
        self.refresh()
        self.assertEqual(self.item.quantity, 2)
        self.assertEqual(self.product.stock_quantity, 10)

    def test_canceled_count_metric_counts_orders(self):
        for _ in range(3):
            OrderSale.objects.create(client=self.buyer)
        self.order.cancel()

        metrics = get_orders_sales_metrics(OrderSale.objects.all())

        self.assertEqual(metrics['total_canceled_count'], 1)


class ChipSaleTests(FlowTestCase):
    def setUp(self):
        self.admin = self.make_user('admin', 'admin')
        self.promoter = self.make_user('promotor', 'promoter')
        self.other_promoter = self.make_user('promotor2', 'promoter')
        chip = self.make_product(type=Product.Type.CHIP, description='Chip Vivo')
        other_chip = self.make_product(type=Product.Type.CHIP, description='Chip Tim')
        self.stock = PromoterStock.objects.create(
            promoter=self.promoter, product=chip, quantity=5, sale_price=20, service_fee=5)
        self.other_stock = PromoterStock.objects.create(
            promoter=self.promoter, product=other_chip, quantity=5, sale_price=30, service_fee=7)
        self.foreign_stock = PromoterStock.objects.create(
            promoter=self.other_promoter, product=chip, quantity=5, sale_price=20)

    def create_sale(self, iccid='8955000000000000001', service=False):
        self.login(self.promoter)
        data = {'id_product': self.stock.id, 'iccid': iccid}
        if service:
            data['service'] = 'on'
        self.client.post(reverse('sales:create_promoter_sale'), data)
        return ChipSale.objects.get(iccid=iccid)

    def test_promoter_registers_sale_and_stock_drops(self):
        sale = self.create_sale(service=True)

        self.stock.refresh_from_db()
        self.assertEqual(self.stock.quantity, 4)
        self.assertEqual(sale.promoter, self.promoter)
        self.assertEqual(sale.service_fee_sold, 5)

    def test_promoter_cannot_sell_from_other_promoters_stock(self):
        self.login(self.promoter)
        self.client.post(reverse('sales:create_promoter_sale'), {
            'id_product': self.foreign_stock.id, 'iccid': '1',
        })

        self.assertFalse(ChipSale.objects.exists())
        self.foreign_stock.refresh_from_db()
        self.assertEqual(self.foreign_stock.quantity, 5)

    def test_admin_without_stock_gets_form_error(self):
        self.login(self.admin)
        response = self.client.post(reverse('sales:create_promoter_sale'), {
            'id_product': '', 'iccid': '9',
        })

        self.assertEqual(response.status_code, 200)
        self.assertFalse(ChipSale.objects.exists())

    def test_promoter_edits_own_sale_and_stock_moves(self):
        sale = self.create_sale()

        self.client.post(reverse('sales:update_promoter_sale', args=[sale.id]), {
            'id_product': self.other_stock.id, 'iccid': sale.iccid, 'service': 'on',
        })

        sale.refresh_from_db()
        self.stock.refresh_from_db()
        self.other_stock.refresh_from_db()
        self.assertEqual(sale.product, self.other_stock)
        self.assertEqual(sale.price_sold, 30)
        self.assertEqual(sale.service_fee_sold, 7)
        self.assertEqual(self.stock.quantity, 5)
        self.assertEqual(self.other_stock.quantity, 4)

    def test_unchecking_service_clears_fee(self):
        sale = self.create_sale(service=True)

        self.client.post(reverse('sales:update_promoter_sale', args=[sale.id]), {
            'id_product': self.stock.id, 'iccid': sale.iccid,
        })

        sale.refresh_from_db()
        self.stock.refresh_from_db()
        self.assertFalse(sale.service)
        self.assertEqual(sale.service_fee_sold, 0)
        self.assertEqual(self.stock.quantity, 4)

    def test_promoter_cannot_edit_other_promoters_sale(self):
        sale = self.create_sale()
        self.login(self.other_promoter)

        response = self.client.get(reverse('sales:update_promoter_sale', args=[sale.id]))

        self.assertEqual(response.status_code, 404)

    def test_client_cannot_edit_sale(self):
        sale = self.create_sale()
        self.login(self.make_user('cliente'))

        response = self.client.get(reverse('sales:update_promoter_sale', args=[sale.id]))

        self.assertEqual(response.status_code, 404)

    def test_admin_edits_any_sale_keeping_promoter(self):
        sale = self.create_sale()
        self.login(self.admin)

        response = self.client.get(reverse('sales:update_promoter_sale', args=[sale.id]))
        self.assertContains(response, 'Chip Vivo')

        self.client.post(reverse('sales:update_promoter_sale', args=[sale.id]), {
            'id_product': self.stock.id, 'iccid': '8955000000000000999',
        })

        sale.refresh_from_db()
        self.assertEqual(sale.iccid, '8955000000000000999')
        self.assertEqual(sale.promoter, self.promoter)

    def test_list_shows_edit_link_only_for_allowed_users(self):
        sale = self.create_sale()
        edit_url = reverse('sales:update_promoter_sale', args=[sale.id])

        self.assertContains(self.client.get(reverse('sales:promoters_sales_list')), edit_url)

        self.login(self.other_promoter)
        self.assertNotContains(self.client.get(reverse('sales:promoters_sales_list')), edit_url)

    def test_search_works(self):
        self.create_sale()
        self.login(self.admin)

        response = self.client.get(reverse('sales:promoters_sales_list'), {'search': 'Vivo'})

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.context['total_sales_count'], 1)

    def test_admin_deletes_sale_and_stock_returns(self):
        sale = self.create_sale()
        self.login(self.admin)

        self.client.post(reverse('sales:delete_promoter_sale', args=[sale.id]))

        self.stock.refresh_from_db()
        self.assertEqual(self.stock.quantity, 5)
        self.assertFalse(ChipSale.objects.exists())

    def test_superuser_without_type_can_open_chip_sales(self):
        from django.contrib.auth import get_user_model
        superuser = get_user_model().objects.create_superuser(
            username='root', email='root@example.com', password='x')
        self.login(superuser)

        self.assertEqual(
            self.client.get(reverse('sales:promoters_sales_list')).status_code, 200)

    def test_promoter_with_sales_cannot_delete_account(self):
        self.create_sale()

        response = self.client.post(reverse('users:delete_account'), {'confirm': '1'})

        self.assertRedirects(response, reverse('catalog:perfil'))
        self.assertTrue(type(self.promoter).objects.filter(id=self.promoter.id).exists())

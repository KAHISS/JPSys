from django.urls import reverse

from apps.catalog.models import Cart, CartItem
from utils.testing import FlowTestCase


class CartItemDeletionTests(FlowTestCase):
    def setUp(self):
        self.owner = self.make_user('dono')
        self.intruder = self.make_user('intruso')
        cart = Cart.objects.create(user=self.owner)
        self.item = CartItem.objects.create(
            cart=cart, product=self.make_product(), quantity=1)
        self.url = reverse('catalog:delete_cart_item', args=[self.item.id])

    def test_other_user_cannot_delete_item(self):
        self.login(self.intruder)

        response = self.client.post(self.url)

        self.assertEqual(response.status_code, 404)
        self.assertTrue(CartItem.objects.filter(id=self.item.id).exists())

    def test_get_does_not_delete(self):
        self.login(self.owner)

        self.client.get(self.url)

        self.assertTrue(CartItem.objects.filter(id=self.item.id).exists())

    def test_owner_deletes_with_post(self):
        self.login(self.owner)

        self.client.post(self.url)

        self.assertFalse(CartItem.objects.filter(id=self.item.id).exists())


class CheckoutTests(FlowTestCase):
    def test_admin_checkout_with_unknown_client_does_not_crash(self):
        admin = self.make_user('admin', 'admin')
        product = self.make_product()
        cart = Cart.objects.create(user=admin)
        CartItem.objects.create(cart=cart, product=product, quantity=1)
        self.login(admin)

        response = self.client.post(reverse('catalog:checkout'), {
            'payment_method': 'pix', 'client_id': '999999',
        })

        self.assertRedirects(response, reverse('catalog:cart'))
        product.refresh_from_db()
        self.assertEqual(product.stock_quantity, 10)


class CatalogHeaderTests(FlowTestCase):
    def test_logged_user_sees_logout_button(self):
        self.login(self.make_user('cliente'))

        response = self.client.get(reverse('catalog:catalog_list'))

        self.assertContains(response, 'title="Sair"')
        self.assertContains(response, reverse('users:logout'))

    def test_logout_button_logs_out(self):
        user = self.make_user('cliente')
        self.login(user)

        self.client.post(reverse('users:logout'), {'username': user.username})

        self.assertNotIn('_auth_user_id', self.client.session)

    def test_anonymous_user_has_no_logout_button(self):
        response = self.client.get(reverse('catalog:catalog_list'))

        self.assertNotContains(response, 'title="Sair"')

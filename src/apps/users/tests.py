from urllib.parse import urlparse

from django.contrib.auth import get_user_model
from django.core import mail
from django.test import TestCase, override_settings
from django.urls import reverse
from django.utils.encoding import force_bytes
from django.utils.http import urlsafe_base64_encode

from .utils import email_verification_token

User = get_user_model()


@override_settings(EMAIL_BACKEND='django.core.mail.backends.locmem.EmailBackend')
class EmailVerificationTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(
            username='pending-user',
            email='pending@example.com',
            password='Pending-Passphrase-128!',
            type=User.Type.CLIENT,
            is_active=False,
        )

    def verification_url(self, token=None):
        uidb64 = urlsafe_base64_encode(force_bytes(self.user.pk))
        token = token or email_verification_token.make_token(self.user)
        return reverse(
            'users:verify_email',
            kwargs={'uidb64': uidb64, 'token': token},
        )

    def test_valid_verification_activates_account(self):
        response = self.client.get(self.verification_url())

        self.assertRedirects(response, reverse('users:login'))
        self.user.refresh_from_db()
        self.assertTrue(self.user.is_active)

    def test_invalid_verification_does_not_activate_account(self):
        response = self.client.get(self.verification_url('invalid-token'))

        self.assertRedirects(response, reverse('users:login'))
        self.user.refresh_from_db()
        self.assertFalse(self.user.is_active)

    def test_resend_page_is_available_from_login(self):
        login_response = self.client.get(reverse('users:login'))
        resend_url = reverse('users:resend_verification')

        self.assertContains(login_response, resend_url)
        self.assertEqual(self.client.get(resend_url).status_code, 200)

    def test_resend_sends_confirmation_to_pending_account(self):
        response = self.client.post(
            reverse('users:resend_verification'),
            {'email': self.user.email},
            follow=True,
        )

        self.assertContains(response, 'Se o email existir')
        self.assertEqual(len(mail.outbox), 1)
        self.assertEqual(mail.outbox[0].to, [self.user.email])
        verification_path = next(
            urlparse(line.strip()).path
            for line in mail.outbox[0].body.splitlines()
            if '/users/verify-email/' in line
        )

        response = self.client.get(verification_path)

        self.assertRedirects(response, reverse('users:login'))
        self.user.refresh_from_db()
        self.assertTrue(self.user.is_active)

    def test_resend_for_unknown_email_uses_generic_response(self):
        response = self.client.post(
            reverse('users:resend_verification'),
            {'email': 'unknown@example.com'},
            follow=True,
        )

        self.assertContains(response, 'Se o email existir')
        self.assertEqual(len(mail.outbox), 0)


@override_settings(EMAIL_BACKEND='django.core.mail.backends.locmem.EmailBackend')
class PasswordResetTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(
            username='password-reset-user',
            email='password-reset@example.com',
            password='Old-Passphrase-128!',
            type=User.Type.CLIENT,
            is_active=True,
        )

    def test_login_page_links_to_password_reset(self):
        response = self.client.get(reverse('users:login'))

        self.assertContains(response, reverse('password_reset'))

    def test_reset_email_can_change_password(self):
        response = self.client.post(
            reverse('password_reset'),
            {'email': self.user.email},
        )

        self.assertRedirects(response, reverse('password_reset_done'))
        self.assertEqual(len(mail.outbox), 1)
        self.assertIn('Redefinição de senha', mail.outbox[0].subject)

        reset_url = next(
            line.strip()
            for line in mail.outbox[0].body.splitlines()
            if line.startswith('http://testserver')
        )
        reset_page = self.client.get(urlparse(reset_url).path)
        if reset_page.status_code == 302:
            reset_page = self.client.get(reset_page.url)

        self.assertEqual(reset_page.status_code, 200)
        self.assertTrue(reset_page.context['validlink'])

        response = self.client.post(
            reset_page.request['PATH_INFO'],
            {
                'new_password1': 'N3w-Stronger-Password-8241!',
                'new_password2': 'N3w-Stronger-Password-8241!',
            },
        )

        self.assertRedirects(response, reverse('password_reset_complete'))
        self.user.refresh_from_db()
        self.assertTrue(self.user.check_password('N3w-Stronger-Password-8241!'))
        self.assertFalse(self.user.check_password('Old-Passphrase-128!'))

    def test_unknown_email_uses_generic_response_without_sending_email(self):
        response = self.client.post(
            reverse('password_reset'),
            {'email': 'unknown@example.com'},
        )

        self.assertRedirects(response, reverse('password_reset_done'))
        self.assertEqual(len(mail.outbox), 0)

    def test_invalid_reset_link_can_request_another_email(self):
        response = self.client.get(
            reverse(
                'password_reset_confirm',
                kwargs={'uidb64': 'invalid', 'token': 'invalid-token'},
            )
        )

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Link inválido')
        self.assertContains(response, reverse('password_reset'))


# --- Fluxos de perfil, endereço e conta -------------------------------------

from django.contrib.auth import authenticate  # noqa: E402

from apps.inventory.models import PromoterStock  # noqa: E402
from apps.sales.models import ChipSale  # noqa: E402
from apps.users.models import Address  # noqa: E402
from utils.testing import PASSWORD, FlowTestCase  # noqa: E402


class AddressPermissionTests(FlowTestCase):
    def setUp(self):
        self.owner = self.make_user('dono')
        self.intruder = self.make_user('intruso')
        self.address = Address.objects.create(user=self.owner, address='Rua A')

    def test_other_user_cannot_edit_address(self):
        self.login(self.intruder)

        response = self.client.post(
            reverse('users:address_update', args=[self.owner.id, self.address.id]),
            {'address': 'Trocado'},
        )

        self.assertEqual(response.status_code, 404)
        self.address.refresh_from_db()
        self.assertEqual(self.address.address, 'Rua A')

    def test_other_user_cannot_delete_address(self):
        self.login(self.intruder)

        self.client.post(
            reverse('users:address_update', args=[self.owner.id, self.address.id]),
            {'delete': 'true'},
        )

        self.assertTrue(Address.objects.filter(id=self.address.id).exists())

    def test_creating_second_address_updates_the_existing_one(self):
        self.login(self.owner)

        response = self.client.post(
            reverse('users:address_create', args=[self.owner.id]),
            {'address': 'Rua B', 'city': 'Salvador'},
        )

        self.assertRedirects(response, reverse('catalog:perfil'))
        self.assertEqual(Address.objects.filter(user=self.owner).count(), 1)
        self.assertEqual(Address.objects.get(user=self.owner).address, 'Rua B')

    def test_admin_edits_any_address(self):
        self.login(self.make_user('admin', 'admin'))

        self.client.post(
            reverse('users:address_update', args=[self.owner.id, self.address.id]),
            {'address': 'Rua do Admin'},
        )

        self.address.refresh_from_db()
        self.assertEqual(self.address.address, 'Rua do Admin')


@override_settings(EMAIL_BACKEND='django.core.mail.backends.locmem.EmailBackend')
class DisabledAccountTests(FlowTestCase):
    def setUp(self):
        self.user = self.make_user('desativado')
        self.client.post(reverse('users:login_create'), {
            'email': self.user.email, 'password': PASSWORD,
        })
        self.client.logout()
        self.user.refresh_from_db()
        self.user.is_active = False
        self.user.save()

    def test_resend_does_not_send_link(self):
        self.client.post(reverse('users:resend_verification'), {'email': self.user.email})

        self.assertEqual(len(mail.outbox), 0)

    def test_verification_link_does_not_reactivate(self):
        uidb64 = urlsafe_base64_encode(force_bytes(self.user.pk))
        token = email_verification_token.make_token(self.user)

        self.client.get(reverse('users:verify_email', kwargs={
            'uidb64': uidb64, 'token': token}))

        self.user.refresh_from_db()
        self.assertFalse(self.user.is_active)


class ProfileTests(FlowTestCase):
    def setUp(self):
        self.user = self.make_user('perfil')
        self.login(self.user)

    def test_profile_links_to_edit_and_password(self):
        response = self.client.get(reverse('catalog:perfil'))

        self.assertContains(response, reverse('users:profile_edit'))
        self.assertContains(response, reverse('users:password_change'))

    def test_profile_shows_delete_account_once(self):
        response = self.client.get(reverse('catalog:perfil'))

        self.assertContains(response, reverse('users:delete_account'), count=1)

    def test_user_edits_own_data(self):
        response = self.client.post(reverse('users:profile_edit'), {
            'first_name': 'Maria', 'last_name': 'Silva', 'phone': '(77) 99999-1234',
        })

        self.assertRedirects(response, reverse('catalog:perfil'))
        self.user.refresh_from_db()
        self.assertEqual(self.user.first_name, 'Maria')
        self.assertEqual(self.user.phone, '77999991234')

    def test_user_changes_password_and_stays_logged_in(self):
        new_password = 'Outra-Senha-Forte-4471!'
        response = self.client.post(reverse('users:password_change'), {
            'old_password': PASSWORD,
            'new_password1': new_password,
            'new_password2': new_password,
        })

        self.assertRedirects(response, reverse('catalog:perfil'))
        self.assertIsNotNone(authenticate(username='perfil', password=new_password))
        self.assertEqual(self.client.get(reverse('catalog:perfil')).status_code, 200)

    def test_wrong_current_password_is_rejected(self):
        response = self.client.post(reverse('users:password_change'), {
            'old_password': 'errada',
            'new_password1': 'Outra-Senha-Forte-4471!',
            'new_password2': 'Outra-Senha-Forte-4471!',
        })

        self.assertEqual(response.status_code, 200)
        self.assertIsNotNone(authenticate(username='perfil', password=PASSWORD))


class AdminDeletesUserWithSalesTests(FlowTestCase):
    def test_user_with_chip_sales_is_kept(self):
        promoter = self.make_user('promotor', 'promoter')
        chip = self.make_product(type='chip', description='Chip')
        stock = PromoterStock.objects.create(promoter=promoter, product=chip, quantity=1)
        ChipSale.objects.create(promoter=promoter, product=stock, iccid='1', price_sold=10)
        self.login(self.make_user('admin', 'admin'))

        response = self.client.post(
            reverse('users:delete_user', args=[promoter.id]), {'delete': 'true'})

        self.assertRedirects(response, reverse('users:users_list'))
        self.assertTrue(User.objects.filter(id=promoter.id).exists())


class BrokenRouteTests(FlowTestCase):
    def test_accounts_login_redirects_to_system_login(self):
        response = self.client.get('/accounts/login/?next=/perfil/')

        self.assertRedirects(
            response, reverse('users:login') + '?next=/perfil/', fetch_redirect_response=False)

    def test_promoters_page_redirects_to_chip_sales(self):
        self.login(self.make_user('promotor', 'promoter'))

        response = self.client.get('/promoters/')

        self.assertRedirects(response, reverse('sales:promoters_sales_list'))


class LoginByEmailTests(FlowTestCase):
    def setUp(self):
        self.user = self.make_user('cliente')
        self.url = reverse('users:login_create')

    def login_messages(self, email, password=PASSWORD):
        response = self.client.post(self.url, {'email': email, 'password': password}, follow=True)
        return [str(m) for m in response.context['messages']]

    def test_login_page_shows_recovery_links(self):
        self.client.logout()
        response = self.client.get(reverse('users:login'))

        self.assertContains(response, reverse('password_reset'))
        self.assertContains(response, reverse('users:resend_verification'))

    def test_login_with_email(self):
        response = self.client.post(self.url, {'email': 'cliente@example.com', 'password': PASSWORD})

        self.assertRedirects(response, reverse('catalog:catalog_list'))
        self.assertEqual(int(self.client.session['_auth_user_id']), self.user.id)

    def test_admin_goes_to_admin_area(self):
        admin = self.make_user('chefe', 'admin')

        response = self.client.post(self.url, {'email': admin.email, 'password': PASSWORD})

        self.assertRedirects(response, reverse('inventory:inventory_list'))

    def test_promoter_goes_to_chip_sales(self):
        promoter = self.make_user('vendedor', 'promoter')

        response = self.client.post(self.url, {'email': promoter.email, 'password': PASSWORD})

        self.assertRedirects(response, reverse('sales:promoters_sales_list'))

    def test_login_keeps_next_page(self):
        response = self.client.post(self.url, {
            'email': 'cliente@example.com', 'password': PASSWORD, 'next': '/perfil/'})

        self.assertRedirects(response, '/perfil/')

    def test_success_message_shows_on_catalog(self):
        response = self.client.post(
            self.url, {'email': 'cliente@example.com', 'password': PASSWORD}, follow=True)

        self.assertContains(response, 'Login realizado com sucesso!')

    def test_email_is_case_insensitive(self):
        self.client.post(self.url, {'email': 'CLIENTE@Example.com', 'password': PASSWORD})

        self.assertIn('_auth_user_id', self.client.session)

    def test_username_no_longer_logs_in(self):
        messages = self.login_messages('cliente')

        self.assertNotIn('_auth_user_id', self.client.session)
        self.assertIn('Informe um email válido e a senha.', messages)

    def test_wrong_password_is_rejected(self):
        messages = self.login_messages('cliente@example.com', 'errada')

        self.assertNotIn('_auth_user_id', self.client.session)
        self.assertIn('Credenciais inválidas!', messages)

    def test_pending_account_message_only_with_right_password(self):
        self.user.is_active = False
        self.user.save()

        self.assertIn('Credenciais inválidas!', self.login_messages('cliente@example.com', 'errada'))
        self.assertIn('Confirme seu email antes de fazer login.',
                      self.login_messages('cliente@example.com'))

    def test_duplicated_email_does_not_log_in(self):
        User.objects.create_user(
            username='copia', email='Cliente@example.com', password=PASSWORD, type='client')

        self.login_messages('cliente@example.com')

        self.assertNotIn('_auth_user_id', self.client.session)

    def test_admin_site_still_uses_username(self):
        self.make_user('chefe', 'admin')

        response = self.client.post('/admin/login/', {
            'username': 'chefe', 'password': PASSWORD, 'next': '/admin/'})

        self.assertRedirects(response, '/admin/')


class AdminUserFormEmailTests(FlowTestCase):
    def setUp(self):
        self.login(self.make_user('admin', 'admin'))
        self.existing = self.make_user('existente')

    def form_data(self, **extra):
        data = {
            'username': 'novo', 'email': 'novo@example.com', 'first_name': 'Novo',
            'last_name': 'Usuario', 'type': 'client', 'comission': '0',
            'password1': PASSWORD, 'password2': PASSWORD,
        }
        data.update(extra)
        return data

    def test_duplicate_email_is_rejected(self):
        self.client.post(reverse('users:create_user'),
                         self.form_data(email='EXISTENTE@example.com'))

        self.assertFalse(User.objects.filter(username='novo').exists())

    def test_email_is_required(self):
        self.client.post(reverse('users:create_user'), self.form_data(email=''))

        self.assertFalse(User.objects.filter(username='novo').exists())

    def test_editing_user_keeps_own_email(self):
        response = self.client.post(
            reverse('users:update_user', args=[self.existing.id]),
            self.form_data(username='existente', email='existente@example.com'),
        )

        self.assertRedirects(response, reverse('users:users_list'))


class LoginAttemptLimitTests(FlowTestCase):
    def setUp(self):
        self.user = self.make_user('cliente')
        self.url = reverse('users:login_create')

    def attempt(self, password='errada', email='cliente@example.com'):
        response = self.client.post(
            self.url, {'email': email, 'password': password}, follow=True)
        return [str(m) for m in response.context['messages']]

    def is_logged_in(self):
        return '_auth_user_id' in self.client.session

    def test_correct_password_is_blocked_after_five_failures(self):
        for _ in range(5):
            self.attempt()

        messages = self.attempt(PASSWORD)

        self.assertFalse(self.is_logged_in())
        self.assertTrue(any('Muitas tentativas' in m for m in messages))

    def test_fifth_failure_already_warns_about_lock(self):
        for _ in range(4):
            self.assertIn('Credenciais inválidas!', self.attempt())

        self.assertTrue(any('Muitas tentativas' in m for m in self.attempt()))

    def test_email_case_does_not_bypass_limit(self):
        for _ in range(5):
            self.attempt(email='CLIENTE@example.com')

        self.attempt(PASSWORD)

        self.assertFalse(self.is_logged_in())

    def test_successful_login_resets_counter(self):
        for _ in range(4):
            self.attempt()
        self.attempt(PASSWORD)
        self.client.logout()

        for _ in range(4):
            self.attempt()
        self.attempt(PASSWORD)

        self.assertTrue(self.is_logged_in())

    def test_lock_is_per_account(self):
        other = self.make_user('outro')
        for _ in range(5):
            self.attempt()

        self.attempt(PASSWORD, email=other.email)

        self.assertTrue(self.is_logged_in())

    def test_admin_site_login_is_also_limited(self):
        self.make_user('chefe', 'admin')
        for _ in range(5):
            self.client.post('/admin/login/', {'username': 'chefe', 'password': 'errada'})

        self.client.post('/admin/login/', {
            'username': 'chefe', 'password': PASSWORD, 'next': '/admin/'})

        self.assertFalse(self.is_logged_in())

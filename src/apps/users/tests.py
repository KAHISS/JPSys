from urllib.parse import urlparse

from django.contrib.auth import get_user_model
from django.core import mail
from django.test import TestCase, override_settings
from django.urls import reverse

User = get_user_model()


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

from django.contrib.auth import get_user_model
from django.test import TestCase, override_settings
from django.urls import reverse

from .models import DocumentSignature, LegalDocument

User = get_user_model()


class LegalDocumentViewTests(TestCase):
    def test_active_document_is_publicly_viewable(self):
        document = LegalDocument.objects.create(
            title='Termos de Uso',
            document_type=LegalDocument.DocumentType.TERMS_OF_USE,
            content='<p>Conteúdo dos termos</p>',
            version='1.0',
            is_active=True,
        )

        response = self.client.get(
            reverse('documents:detail', args=[document.pk])
        )

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, '<p>Conteúdo dos termos</p>')
        self.assertContains(response, 'Conteúdo dos termos')

    def test_inactive_document_is_not_publicly_viewable(self):
        document = LegalDocument.objects.create(
            title='Termos antigos',
            document_type=LegalDocument.DocumentType.TERMS_OF_USE,
            content='Conteúdo antigo',
            version='0.9',
            is_active=False,
        )

        response = self.client.get(
            reverse('documents:detail', args=[document.pk])
        )

        self.assertEqual(response.status_code, 404)

    def test_saving_document_removes_disallowed_tags_and_attributes(self):
        document = LegalDocument.objects.create(
            title='Termos seguros',
            document_type=LegalDocument.DocumentType.TERMS_OF_USE,
            content=(
                '<h2 onclick="alert(1)">Termos</h2>'
                '<script>alert(2)</script>'
                '<a href="https://example.com">link</a>'
                '<button type="button">botão</button>'
            ),
            version='1.0',
            is_active=True,
        )

        self.assertIn('<h2>Termos</h2>', document.content)
        for disallowed in ('<script', 'alert(', '<a ', 'href=', '<button', 'onclick='):
            self.assertNotIn(disallowed, document.content)

    def test_rendering_sanitizes_legacy_document_content(self):
        document = LegalDocument.objects.create(
            title='Termos antigos',
            document_type=LegalDocument.DocumentType.TERMS_OF_USE,
            content='Conteúdo seguro',
            version='1.0',
            is_active=True,
        )
        LegalDocument.objects.filter(pk=document.pk).update(
            content=(
                '<h2>Termos</h2><script>alert(1)</script>'
                '<a href="https://example.com">link</a>'
                '<button>botão</button>'
            )
        )

        response = self.client.get(
            reverse('documents:detail', args=[document.pk])
        )
        rendered_content = str(response.context['sanitized_content'])

        self.assertIn('<h2>Termos</h2>', rendered_content)
        for disallowed in ('<script', 'alert(', '<a ', 'href=', '<button'):
            self.assertNotIn(disallowed, rendered_content)

    def test_registration_links_active_documents(self):
        document = LegalDocument.objects.create(
            title='Política de Privacidade',
            document_type=LegalDocument.DocumentType.PRIVACY_POLICY,
            content='Conteúdo da política',
            version='1.0',
            is_active=True,
        )

        response = self.client.get(reverse('users:register'))

        self.assertEqual(response.status_code, 200)
        self.assertContains(
            response,
            reverse('documents:detail', args=[document.pk])
        )
        self.assertContains(response, 'Política de Privacidade')

    def test_registration_is_unavailable_without_active_documents(self):
        response = self.client.post(
            reverse('users:register_create'),
            {'terms': 'on'},
        )

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'CADASTRO INDISPONÍVEL')

    @override_settings(EMAIL_BACKEND='django.core.mail.backends.locmem.EmailBackend')
    def test_registration_records_acceptance_for_each_active_document(self):
        documents = [
            LegalDocument.objects.create(
                title=title,
                document_type=document_type,
                content='Conteúdo legal',
                version='1.0',
                is_active=True,
            )
            for title, document_type in (
                ('Termos de Uso', LegalDocument.DocumentType.TERMS_OF_USE),
                ('Política de Privacidade', LegalDocument.DocumentType.PRIVACY_POLICY),
            )
        ]
        data = {
            'username': 'cliente-teste',
            'email': 'cliente@example.com',
            'first_name': 'Cliente',
            'last_name': 'Teste',
            'password1': 'F0rte-Senha-de-Teste-8391!',
            'password2': 'F0rte-Senha-de-Teste-8391!',
            'terms': 'on',
            'legal_document_ids': [str(document.pk) for document in documents],
        }

        response = self.client.post(
            reverse('users:register_create'),
            data,
            REMOTE_ADDR='203.0.113.10',
            HTTP_USER_AGENT='Registration test browser',
        )

        self.assertRedirects(response, reverse('catalog:catalog_list'))
        user = User.objects.get(username='cliente-teste')
        self.assertFalse(user.is_active)
        signatures = DocumentSignature.objects.filter(user=user)
        self.assertEqual(signatures.count(), len(documents))
        self.assertSetEqual(
            set(signatures.values_list('document_id', flat=True)),
            {document.pk for document in documents},
        )
        self.assertTrue(all(signature.accepted_at for signature in signatures))
        self.assertSetEqual(
            set(signatures.values_list('ip_address', flat=True)),
            {'203.0.113.10'},
        )
        self.assertSetEqual(
            set(signatures.values_list('user_agent', flat=True)),
            {'Registration test browser'},
        )

    def test_registration_rejects_stale_document_list(self):
        LegalDocument.objects.create(
            title='Termos de Uso',
            document_type=LegalDocument.DocumentType.TERMS_OF_USE,
            content='Conteúdo legal',
            version='1.0',
            is_active=True,
        )

        response = self.client.post(
            reverse('users:register_create'),
            {'terms': 'on', 'legal_document_ids': []},
        )

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Os documentos legais foram atualizados')
        self.assertFalse(User.objects.filter(username='cliente-teste').exists())


class LegalDocumentAcceptanceMiddlewareTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(
            username='consent-user',
            email='consent@example.com',
            password='F0rte-Senha-de-Teste-8391!',
            type=User.Type.CLIENT,
            is_active=True,
        )
        self.client.force_login(self.user)

    def test_unaccepted_active_document_redirects_to_acceptance(self):
        LegalDocument.objects.create(
            title='Termos atuais',
            document_type=LegalDocument.DocumentType.TERMS_OF_USE,
            content='<p>Leia antes de aceitar.</p>',
            version='2.0',
            is_active=True,
        )

        response = self.client.get(reverse('catalog:catalog_list'))

        self.assertEqual(response.status_code, 302)
        self.assertEqual(
            response.url.split('?')[0],
            reverse('documents:accept'),
        )

    def test_acceptance_records_signature_and_unblocks_user(self):
        document = LegalDocument.objects.create(
            title='Termos atuais',
            document_type=LegalDocument.DocumentType.TERMS_OF_USE,
            content='<p>Leia antes de aceitar.</p>',
            version='2.0',
            is_active=True,
        )
        acceptance_url = reverse('documents:accept')
        response = self.client.get(acceptance_url)
        self.assertEqual(response.status_code, 200)

        response = self.client.post(
            acceptance_url,
            {
                'accept_terms': 'on',
                'legal_document_versions': [
                    f'{document.pk}:{document.updated_at.isoformat()}'
                ],
                'next': reverse('catalog:catalog_list'),
            },
            REMOTE_ADDR='203.0.113.11',
            HTTP_USER_AGENT='Acceptance test browser',
        )

        self.assertRedirects(response, reverse('catalog:catalog_list'))
        signature = DocumentSignature.objects.get(
            user=self.user,
            document=document,
        )
        self.assertFalse(signature.is_revoked)
        self.assertTrue(signature.accepted_at)
        self.assertEqual(signature.ip_address, '203.0.113.11')
        self.assertEqual(signature.user_agent, 'Acceptance test browser')
        self.assertEqual(
            self.client.get(reverse('catalog:catalog_list')).status_code,
            200,
        )

    def test_modified_active_document_does_not_require_acceptance_again(self):
        document = LegalDocument.objects.create(
            title='Termos atuais',
            document_type=LegalDocument.DocumentType.TERMS_OF_USE,
            content='<p>Versão inicial.</p>',
            version='2.0',
            is_active=True,
        )
        DocumentSignature.objects.create(
            user=self.user,
            document=document,
        )

        document.content = '<p>Termos atualizados.</p>'
        document.save()

        response = self.client.get(reverse('catalog:catalog_list'))

        self.assertEqual(response.status_code, 200)

    def test_new_active_document_requires_acceptance(self):
        accepted_document = LegalDocument.objects.create(
            title='Termos anteriores',
            document_type=LegalDocument.DocumentType.TERMS_OF_USE,
            content='<p>Termos aceitos.</p>',
            version='1.0',
            is_active=True,
        )
        DocumentSignature.objects.create(
            user=self.user,
            document=accepted_document,
        )
        LegalDocument.objects.create(
            title='Política de Privacidade',
            document_type=LegalDocument.DocumentType.PRIVACY_POLICY,
            content='<p>Novo documento.</p>',
            version='1.0',
            is_active=True,
        )

        response = self.client.get(reverse('catalog:catalog_list'))

        self.assertEqual(response.status_code, 302)
        self.assertEqual(
            response.url.split('?')[0],
            reverse('documents:accept'),
        )

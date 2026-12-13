"""Fábricas compartilhadas pelos testes dos apps."""
from cryptography.fernet import Fernet
from django.contrib.auth import get_user_model
from django.test import TestCase, override_settings

from apps.inventory.models import Product

User = get_user_model()

PASSWORD = 'Senha-Forte-9182!'

# A chave padrão do settings não é válida; os testes usam uma própria para
# conseguir gravar os campos criptografados (telefone, endereço...).
TEST_ENCRYPTION_KEY = Fernet.generate_key().decode()


@override_settings(FIELD_ENCRYPTION_KEY=TEST_ENCRYPTION_KEY)
class FlowTestCase(TestCase):
    @staticmethod
    def make_user(username, user_type=User.Type.CLIENT, **extra):
        if user_type == User.Type.ADMIN:
            extra.setdefault('is_superuser', True)
            extra.setdefault('is_staff', True)
        return User.objects.create_user(
            username=username,
            email=f'{username}@example.com',
            password=PASSWORD,
            type=user_type,
            **extra,
        )

    @staticmethod
    def make_product(**extra):
        data = {
            'type': Product.Type.ACESSORY,
            'description': 'Capinha',
            'sale_price': 10,
            'wholesale_price': 8,
            'wholesale_min_quantity': 5,
            'average_cost': 5,
            'stock_quantity': 10,
        }
        data.update(extra)
        return Product.objects.create(**data)

    def login(self, user):
        self.client.force_login(user)

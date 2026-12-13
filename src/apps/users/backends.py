from django.contrib.auth import get_user_model
from django.contrib.auth.backends import ModelBackend
from django.core.exceptions import PermissionDenied

from . import login_throttle


class EmailBackend(ModelBackend):
    """Autentica pelo email (sem diferenciar maiúsculas) em vez do usuário.

    Usado pelo login do site. O /admin/ continua entrando pelo nome de
    usuário através do ModelBackend padrão.
    """

    def authenticate(self, request, email=None, password=None, **kwargs):
        if not email or password is None:
            return None

        # PermissionDenied faz o Django parar de tentar os outros backends.
        if login_throttle.is_locked(email):
            raise PermissionDenied

        User = get_user_model()
        users = list(User._default_manager.filter(
            email__iexact=email.strip())[:2])

        # Sem conta ou com email repetido em mais de uma conta: não autentica.
        # Calcular o hash mesmo assim evita revelar, pelo tempo de resposta,
        # se o email existe.
        if len(users) != 1:
            User().set_password(password)
            return None

        user = users[0]
        if user.check_password(password) and self.user_can_authenticate(user):
            return user
        return None


class UsernameBackend(ModelBackend):
    """Login por nome de usuário (usado pelo /admin/), com o mesmo limite de tentativas."""

    def authenticate(self, request, username=None, password=None, **kwargs):
        if username and login_throttle.is_locked(username):
            raise PermissionDenied
        return super().authenticate(request, username=username, password=password, **kwargs)

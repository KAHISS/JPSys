from django.contrib.auth.signals import user_logged_in, user_login_failed
from django.dispatch import receiver

from . import login_throttle


@receiver(user_login_failed)
def count_failed_login(sender, credentials, request=None, **kwargs):
    # O login do site manda "email"; o /admin/ manda "username".
    login_throttle.register_failure(
        credentials.get('email') or credentials.get('username'))


@receiver(user_logged_in)
def clear_failed_logins(sender, request, user, **kwargs):
    login_throttle.reset(user.email, user.username)

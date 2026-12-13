"""Limite de tentativas de login.

Depois de LOGIN_MAX_ATTEMPTS falhas seguidas para o mesmo email (login do
site) ou usuário (/admin/), novas tentativas são bloqueadas por
LOGIN_LOCKOUT_SECONDS. A contagem fica no cache, que em produção é o banco,
para valer igual em todos os processos do gunicorn.
"""
import hashlib

from django.conf import settings
from django.core.cache import cache


def max_attempts():
    return getattr(settings, 'LOGIN_MAX_ATTEMPTS', 5)


def lockout_seconds():
    return getattr(settings, 'LOGIN_LOCKOUT_SECONDS', 15 * 60)


def lockout_minutes():
    return max(1, lockout_seconds() // 60)


def _key(identifier):
    normalized = (identifier or '').strip().lower()
    return 'login-failures:' + hashlib.sha256(normalized.encode()).hexdigest()


def is_locked(identifier):
    if not identifier:
        return False
    return cache.get(_key(identifier), 0) >= max_attempts()


def register_failure(identifier):
    if not identifier:
        return
    key = _key(identifier)
    # O prazo conta a partir da primeira falha da sequência.
    cache.add(key, 0, lockout_seconds())
    try:
        cache.incr(key)
    except ValueError:
        # A chave expirou entre o add e o incr.
        cache.set(key, 1, lockout_seconds())


def reset(*identifiers):
    for identifier in identifiers:
        if identifier:
            cache.delete(_key(identifier))

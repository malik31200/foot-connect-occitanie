"""Carte #50 : blocage temporaire après trop d'échecs de connexion.
Les échecs sont comptés par email ET par IP : un attaquant ne peut bloquer que lui-même."""
from django.core.cache import cache
from rest_framework.throttling import BaseThrottle

MAX_FAILURES = 5
LOCK_SECONDS = 15 * 60


def _key(request, email):
    # Même lecture de l'IP que la limitation DRF (NUM_PROXIES)
    ip = BaseThrottle().get_ident(request)
    return f'login_failures:{email}:{ip}'


def is_locked(request, email):
    return cache.get(_key(request, email), 0) >= MAX_FAILURES


def record_failure(request, email):
    key = _key(request, email)
    cache.set(key, cache.get(key, 0) + 1, LOCK_SECONDS)


def reset_failures(request, email):
    cache.delete(_key(request, email))
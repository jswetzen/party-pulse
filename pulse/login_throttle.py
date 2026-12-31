"""Slows down password guessing on /host/login/ and /admin/login/.

An authentication backend listed first in AUTHENTICATION_BACKENDS covers every
login form at once. Counts live in the process-local cache, which is enough for
the single gunicorn worker this app runs with.
"""

from django.contrib.auth.backends import BaseBackend
from django.contrib.auth.signals import user_login_failed
from django.core.cache import cache
from django.core.exceptions import PermissionDenied
from django.dispatch import receiver

MAX_FAILURES = 10
WINDOW_SECONDS = 15 * 60


def _key(request) -> str:
    # Traefik appends the address it saw, so only the last entry can be trusted.
    forwarded = request.META.get("HTTP_X_FORWARDED_FOR", "").split(",")[-1].strip()
    return f"login-failures:{forwarded or request.META.get('REMOTE_ADDR', '')}"


class LoginThrottleBackend(BaseBackend):
    def authenticate(self, request, **credentials):
        if request is not None and cache.get(_key(request), 0) >= MAX_FAILURES:
            raise PermissionDenied
        return None


@receiver(user_login_failed)
def _count_failure(sender, request=None, **kwargs):
    if request is None:
        return
    key = _key(request)
    # add() then incr() keeps the window counted from the first failure.
    if not cache.add(key, 1, WINDOW_SECONDS):
        cache.incr(key)

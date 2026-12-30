"""Independent fixed-window budgets for account endpoints."""

from time import time

from django.core.cache import cache
from rest_framework.throttling import BaseThrottle


class AccountThrottle(BaseThrottle):
    limit = 5
    period = 60

    def allow_request(self, request, view):
        if request.method != "POST":
            return True
        window, elapsed = divmod(int(time()), self.period)
        self.remaining = self.period - elapsed
        key = f"{self.scope}:{request.META['REMOTE_ADDR']}:{window}"
        # Atomic add/incr on the configured local cache, including simultaneous POSTs.
        cache.add(key, 0, timeout=self.period + 1)
        return cache.incr(key) <= self.limit

    def wait(self):
        return self.remaining


class RegistrationThrottle(AccountThrottle):
    scope = "register"


class LoginThrottle(AccountThrottle):
    scope = "login"

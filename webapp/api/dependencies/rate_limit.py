"""Shared slowapi limiter instance — import this in routers to apply decorators."""
from slowapi import Limiter
from slowapi.util import get_remote_address

limiter = Limiter(key_func=get_remote_address)
